import asyncio
import socket
from datetime import datetime, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from aiohttp import web
from services import descarga_segura, news_data


def _rss(cuerpo):
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>T</title>{cuerpo}</channel></rss>"


FEEDS = {
    # El formato del Banco de Canadá y del BIS: una sola fecha, `dc:date`.
    "rss10": (
        "<?xml version='1.0'?><rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#' "
        "xmlns='http://purl.org/rss/1.0/' xmlns:dc='http://purl.org/dc/elements/1.1/'>"
        "<channel rdf:about='https://publisher.example.org/'><title>T</title></channel>"
        "<item rdf:about='https://publisher.example.org/b'><title>Policy rate</title>"
        "<link>https://publisher.example.org/b</link><dc:date>2024-06-10T09:00:00Z</dc:date></item></rdf:RDF>"
    ),
    # El del Banco de Japón: enlaces sin cifrar a una web que sí admite HTTPS.
    "http": _rss("<item><title>Policy meeting</title><link>http://publisher.example.org/c</link>"
                 "<pubDate>Mon, 10 Jun 2024 10:00:00 +0900</pubDate></item>"),
    # El de Investing.com: no dice en qué zona horaria está la hora.
    "sinzona": _rss("<item><title>Stocks rise</title><link>https://publisher.example.org/d</link>"
                    "<pubDate>2024-06-10 10:00:00</pubDate></item>"),
    "sinnoticias": _rss(""),
}


class RSSAsyncTransportTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.active = 0
        self.seen = []
        app = web.Application()
        app.router.add_get("/{name}", self.handler)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await self.site.start()
        self.port = self.site._server.sockets[0].getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.original_validator = descarga_segura.url_https_publica
        self.validator = patch.object(descarga_segura, "url_https_publica",
            side_effect=lambda url: url.startswith(self.base) or self.original_validator(url))
        self.validator.start()
        self.addAsyncCleanup(self.validator.stop)
        # Solo el fixture HTTP local resuelve loopback; los tests DNS dedicados
        # ejercitan el resolver de producción sin bypass.
        self.resolver_patch = patch.object(news_data, "crear_resolver_publico", news_data.aiohttp.resolver.DefaultResolver)
        self.resolver_patch.start()
        self.addAsyncCleanup(self.resolver_patch.stop)
        self.addAsyncCleanup(self.runner.cleanup)

    async def handler(self, request):
        self.active += 1
        self.seen.append(request.match_info["name"])
        try:
            name = request.match_info["name"]
            if name == "slow":
                await asyncio.sleep(.8)
            if name == "redirect":
                raise web.HTTPFound("https://evil.example/redirected")
            if name == "error":
                return web.Response(status=503, text="unavailable")
            if name == "large":
                response = web.StreamResponse()
                await response.prepare(request)
                await response.write(b"x" * (descarga_segura.MAX_BYTES + 1))
                return response
            if name == "bad":
                return web.Response(body=b"<rss><bad>", content_type="application/xml")
            if name == "empty":
                return web.Response(body=b"", content_type="application/rss+xml")
            if name == "notrss":
                return web.Response(text="not an RSS feed", content_type="text/plain")
            if name in FEEDS:
                return web.Response(text=FEEDS[name], content_type="application/xml")
            body = (b"<?xml version='1.0'?><rss version='2.0'><channel><title>T</title>"
                    b"<item><title>Inflation report</title><link>https://publisher.example.org/a</link>"
                    b"<pubDate>Mon, 10 Jun 2024 10:00:00 GMT</pubDate><description>Summary</description>"
                    b"</item></channel></rss>")
            return web.Response(body=body, content_type="application/rss+xml")
        finally:
            self.active -= 1

    def feeds(self, names):
        return {name: {"url": f"{self.base}/{path}", "tipo": "Institucional"}
                for name, path in names.items()}

    async def test_real_transport_parser_and_parallel_feeds(self):
        with patch.dict(news_data.FUENTES, self.feeds({"A":"one","B":"two"}), clear=True):
            result = await news_data.obtener_noticias_async(7, datetime(2024,6,10,12,tzinfo=timezone.utc))
        self.assertEqual(len(result["noticias"]), 1, result["estado_fuentes"])
        self.assertCountEqual(self.seen, ["one","two"])
        self.assertEqual(self.active, 0)

    async def test_feed_timeout_starts_after_waiting_for_a_concurrency_slot(self):
        feeds = {f"Lento{i}": "one" for i in range(10)}
        feeds["Encolada"] = "good"
        max_feed = news_data.MAX_TIEMPO_FEED
        max_global = news_data.MAX_TIEMPO_RECOLECCION
        semaphore_original = asyncio.Semaphore

        class DelayedQueueSemaphore:
            def __init__(self, value):
                self._semaphore = semaphore_original(value)

            async def __aenter__(self):
                task = asyncio.current_task()
                if task and task.get_name() == "rss:Encolada":
                    await asyncio.sleep(0.5)
                await self._semaphore.acquire()
                return self

            async def __aexit__(self, *_):
                self._semaphore.release()

        news_data.MAX_TIEMPO_FEED = 0.4
        news_data.MAX_TIEMPO_RECOLECCION = 5
        try:
            with (
                patch.dict(news_data.FUENTES, self.feeds(feeds), clear=True),
                patch.object(news_data.asyncio, "Semaphore", DelayedQueueSemaphore),
            ):
                result = await news_data.obtener_noticias_async(
                    7, datetime(2024, 6, 10, 12, tzinfo=timezone.utc)
                )

            estado = next(item for item in result["estado_fuentes"] if item["fuente"] == "Encolada")
            self.assertEqual(estado["estado"], "Correcto", estado)
            self.assertEqual(estado["noticias_obtenidas"], 1)
            self.assertIn("good", self.seen)
        finally:
            news_data.MAX_TIEMPO_FEED = max_feed
            news_data.MAX_TIEMPO_RECOLECCION = max_global

    async def test_global_deadline_cancels_tasks_and_preserves_partial(self):
        old = news_data.MAX_TIEMPO_RECOLECCION
        # Margen amplio: con 0,05 s la fuente rapida no siempre terminaba a tiempo.
        news_data.MAX_TIEMPO_RECOLECCION = .4
        try:
            with patch.dict(news_data.FUENTES, self.feeds({"A":"one","B":"slow"}), clear=True):
                ticked = asyncio.Event()
                async def heartbeat():
                    await asyncio.sleep(.01)
                    ticked.set()
                tick = asyncio.create_task(heartbeat())
                start = asyncio.get_running_loop().time()
                result = await news_data.obtener_noticias_async(7, datetime(2024,6,10,12,tzinfo=timezone.utc))
                elapsed = asyncio.get_running_loop().time() - start
                await tick
            self.assertTrue(ticked.is_set())
            self.assertLess(elapsed, .75)
            self.assertTrue(result["noticias"])
            # El peer local puede terminar su handler remoto tras nuestro cierre.
            await asyncio.sleep(.6)
            self.assertEqual(self.active, 0)
            self.assertFalse([t for t in asyncio.all_tasks() if t is not asyncio.current_task() and t.get_name().startswith("rss:")])
        finally:
            news_data.MAX_TIEMPO_RECOLECCION = old

    async def test_http_errors_and_individual_timeout_are_reported(self):
        old = news_data.MAX_TIEMPO_FEED
        news_data.MAX_TIEMPO_FEED = .05
        try:
            with patch.dict(news_data.FUENTES, self.feeds({"slow":"slow","http":"error"}), clear=True):
                result = await news_data.obtener_noticias_async(7, datetime(2024,6,10,12,tzinfo=timezone.utc))
            self.assertTrue(all(source["estado"] == "Error" for source in result["estado_fuentes"]))
        finally:
            news_data.MAX_TIEMPO_FEED = old

    async def test_redirect_size_and_private_url_rejected(self):
        resolver = _ResolverDNSFalso(["127.0.0.1"])
        connector = news_data.aiohttp.TCPConnector(resolver=descarga_segura.ResolverPublico(resolver))
        async with news_data.aiohttp.ClientSession(connector=connector) as session:
            deadline = asyncio.get_running_loop().time() + 2
            with self.assertRaisesRegex(ValueError, "Redirecci"):
                await descarga_segura.descargar(session,self.base+"/redirect",deadline=deadline)
            # Un redirect a otro hostname se rechaza antes de resolver/conectar.
            self.assertFalse(resolver.consultas)
            with self.assertRaisesRegex(ValueError,"tama"):
                await descarga_segura.descargar(session,self.base+"/large",deadline=deadline)
            with self.assertRaises(ValueError):
                await descarga_segura.descargar(session,"https://127.0.0.1/feed",deadline=deadline)

    async def test_malformed_empty_and_non_rss_feeds_keep_other_valid_results(self):
        with patch.dict(news_data.FUENTES, self.feeds({"XML":"bad", "Vacio":"empty", "Texto":"notrss", "Valida":"good"}), clear=True):
            result = await news_data.obtener_noticias_async(7, datetime(2024,6,10,12,tzinfo=timezone.utc))
        estados = {item["fuente"]: item for item in result["estado_fuentes"]}
        for name in ("XML", "Vacio", "Texto"):
            self.assertEqual(estados[name]["estado"], "Error", estados[name])
            self.assertEqual(estados[name]["error"], "Feed vacío o malformado")
            self.assertFalse(any(n["fuente"] == name for n in result["noticias"]))
        self.assertEqual(estados["Valida"]["estado"], "Correcto")
        self.assertEqual(len(result["noticias"]), 1)
        self.assertEqual(self.active, 0)


    async def test_entiende_los_formatos_de_cada_organismo_y_declara_los_que_no_aportan_nada(self):
        fuentes = self.feeds({"Canada": "rss10", "Japon": "http", "Sin zona": "sinzona", "Sin novedades": "sinnoticias"})
        with patch.dict(news_data.FUENTES, fuentes, clear=True):
            result = await news_data.obtener_noticias_async(7, datetime(2024, 6, 10, 12, tzinfo=timezone.utc))
        self.assertEqual({n["fuente"]: (n["enlace"], n["fecha_publicacion"]) for n in result["noticias"]}, {
            "Canada": ("https://publisher.example.org/b", "2024-06-10T09:00:00+00:00"),
            "Japon": ("https://publisher.example.org/c", "2024-06-10T01:00:00+00:00"),
        })
        estados = {estado["fuente"]: (estado["estado"], estado["error"]) for estado in result["estado_fuentes"]}
        self.assertEqual(estados["Sin zona"], ("Error", "Ninguna noticia con título, enlace y fecha"))
        self.assertEqual(estados["Sin novedades"], ("Correcto", None))


class _ResolverDNSFalso:
    def __init__(self, direcciones, siguiente_respuesta=None):
        self.direcciones = direcciones
        self.siguiente_respuesta = siguiente_respuesta
        self.consultas = []

    async def resolve(self, host, port=0, family=socket.AF_INET):
        self.consultas.append((host, port, family))
        ips = self.direcciones if len(self.consultas) == 1 or self.siguiente_respuesta is None else self.siguiente_respuesta
        return [{"hostname": host, "host": ip, "port": port, "family": socket.AF_INET6 if ":" in ip else socket.AF_INET,
                 "proto": 0, "flags": 0} for ip in ips]

    async def close(self):
        pass


class PublicDNSResolverTests(IsolatedAsyncioTestCase):
    async def test_public_dns_accepted_and_prohibited_or_mixed_rejected(self):
        public = _ResolverDNSFalso(["93.184.216.34"])
        resolved = await descarga_segura.ResolverPublico(public).resolve("news.example.org", 443)
        self.assertEqual(resolved[0]["host"], "93.184.216.34")
        for addresses in (["127.0.0.1"], ["10.1.2.3"], ["169.254.1.1"], ["93.184.216.34", "10.1.2.3"]):
            with self.subTest(addresses=addresses):
                resolver = descarga_segura.ResolverPublico(_ResolverDNSFalso(addresses))
                with self.assertRaises(OSError):
                    await resolver.resolve("news.example.org", 443)

    async def test_transport_rejects_forbidden_dns_before_connecting(self):
        reached = False
        async def handler(_request):
            nonlocal reached
            reached = True
            return web.Response(text="should not be reached")

        app = web.Application()
        app.router.add_get("/", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        # Si hubiese una resoluci?n separada para validar y conectar, la segunda
        # respuesta cambiar?a a p?blica; el transporte debe resolver solo una vez.
        fake = _ResolverDNSFalso(["127.0.0.1"], siguiente_respuesta=["93.184.216.34"])
        connector = news_data.aiohttp.TCPConnector(resolver=descarga_segura.ResolverPublico(fake))
        try:
            async with news_data.aiohttp.ClientSession(connector=connector) as session:
                with patch.object(descarga_segura, "url_https_publica", return_value=True):
                    with self.assertRaises(news_data.aiohttp.ClientError):
                        await descarga_segura.descargar(session, f"https://news.example.org:{port}/", deadline=asyncio.get_running_loop().time()+2)
            self.assertEqual(len(fake.consultas), 1)
            self.assertFalse(reached)
        finally:
            await runner.cleanup()
