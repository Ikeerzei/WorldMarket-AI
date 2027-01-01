"""Limites de la descarga de una pagina externa y su efecto en el NAV."""

import threading
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import TestCase
from unittest.mock import patch

from services import descarga_segura, fidelity_nav, market_data
from tests.test_mercado import CORTE_ABIERTO


class _Servidor(BaseHTTPRequestHandler):
    rutas = []

    def do_GET(self):
        ruta = "/" + self.path.split("?")[0].split("/")[1]
        self.rutas.append(ruta)
        if ruta == "/otro-sitio":
            self.send_response(302)
            self.send_header("Location", "https://otro.example.org/nav")
            self.end_headers()
        elif ruta == "/malformada":
            self.send_response(302)
            self.send_header("Location", "https://[TEXTO-EXTERNO]/x")
            self.end_headers()
        elif ruta == "/mismo-sitio":
            self.send_response(302)
            self.send_header("Location", "/nav")
            self.end_headers()
        elif ruta == "/bucle":
            self.send_response(302)
            self.send_header("Location", "/bucle")
            self.end_headers()
        elif ruta == "/caida":
            self.send_response(503)
            self.end_headers()
        elif ruta == "/declarada":
            self.send_response(200)
            self.send_header("Content-Length", str(descarga_segura.MAX_BYTES + 1))
            self.end_headers()
        elif ruta == "/enorme":
            self.send_response(200)
            self.end_headers()
            try:
                self.wfile.write(b"x" * (descarga_segura.MAX_BYTES + 1))
            except OSError:
                pass  # El cliente corta al llegar al limite.
        elif ruta == "/lenta":
            self.server.soltar.wait(5)
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"pagina correcta")

    def log_message(self, *_):
        pass


class DescargaPaginaTests(TestCase):
    def setUp(self):
        _Servidor.rutas = []
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Servidor)
        self.servidor.soltar = threading.Event()
        threading.Thread(target=self.servidor.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.addCleanup(self.servidor.soltar.set)
        self.base = f"http://127.0.0.1:{self.servidor.server_port}"

        # Solo el servidor local se salta la comprobacion de direccion publica.
        original = descarga_segura.url_https_publica
        contexto = self.enterContext(ExitStack())
        contexto.enter_context(patch.object(
            descarga_segura, "url_https_publica",
            side_effect=lambda url: url.startswith(self.base) or original(url),
        ))
        contexto.enter_context(patch.object(
            descarga_segura, "crear_resolver_publico", descarga_segura.aiohttp.resolver.DefaultResolver,
        ))

    def test_descarga_y_sigue_redirecciones_del_mismo_sitio(self):
        self.assertEqual(descarga_segura.descargar_pagina(self.base + "/nav"), b"pagina correcta")
        self.assertEqual(descarga_segura.descargar_pagina(self.base + "/mismo-sitio"), b"pagina correcta")

    def test_rechaza_otro_sitio_bucles_exceso_de_tamano_y_errores_http(self):
        casos = {
            "/otro-sitio": "Redirección", "/malformada": "^Redirección no permitida$",
            "/bucle": "Redirección", "/declarada": "tamaño",
            "/enorme": "tamaño", "/caida": "503",
        }
        for ruta, motivo in casos.items():
            with self.subTest(ruta=ruta):
                with self.assertRaisesRegex(descarga_segura.DescargaRechazada, motivo) as fallo:
                    descarga_segura.descargar_pagina(self.base + ruta)
                self.assertEqual(fallo.exception.estado_http, 503 if ruta == "/caida" else None)
        self.assertEqual(_Servidor.rutas.count("/bucle"), descarga_segura.MAX_REDIRECCIONES + 1)

    def test_no_conecta_si_el_dominio_apunta_a_una_direccion_privada(self):
        class ResolverPrivado:
            async def resolve(self, host, port=0, family=0):
                return [{"hostname": host, "host": "127.0.0.1", "port": port,
                         "family": family, "proto": 0, "flags": 0}]

            async def close(self):
                pass

        url = f"http://nav.example.org:{self.servidor.server_port}/nav"
        with (
            patch.object(descarga_segura, "url_https_publica", return_value=True),
            patch.object(descarga_segura, "crear_resolver_publico",
                         lambda: descarga_segura.ResolverPublico(ResolverPrivado())),
            self.assertRaises(descarga_segura.aiohttp.ClientError) as fallo,
        ):
            descarga_segura.descargar_pagina(url)
        self.assertIn("no pública", str(fallo.exception.__cause__))
        self.assertEqual(_Servidor.rutas, [])

    def test_corta_una_respuesta_lenta(self):
        with patch.object(descarga_segura, "TIMEOUT_CONSULTA", .2):
            with self.assertRaises(TimeoutError):
                descarga_segura.descargar_pagina(self.base + "/lenta")

    def test_nav_usa_la_descarga_protegida_y_recupera_el_ultimo_guardado(self):
        guardado = {"fecha_referencia": "2024-06-07", "ultimo_valor": 100.0, "proveedor": "EODHD"}
        for ruta, motivo in {"/otro-sitio": "Redirección", "/enorme": "tamaño", "/caida": "503", "/nav": "JSON"}.items():
            with (
                self.subTest(ruta=ruta),
                patch.dict("os.environ", EODHD_API_KEY="clave-de-prueba"),
                patch.object(market_data, "EODHD_API", self.base + ruta),
                patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=dict(guardado)),
                self.assertLogs(fidelity_nav.logger, "WARNING") as registro,
            ):
                dato = fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
                self.assertEqual(dato["estado_dato"], "cache_antigua")
                self.assertIsNone(dato["variacion"])
                self.assertIn(motivo, registro.output[0])


class DescargaPublicaTests(TestCase):
    def test_solo_admite_https_publico(self):
        for url in ("http://eodhd.com/", "https://127.0.0.1/", "https://localhost/", "https://u@eodhd.com/"):
            with self.subTest(url=url), self.assertRaises(descarga_segura.DescargaRechazada):
                descarga_segura.descargar_pagina(url)
        self.assertTrue(descarga_segura.url_https_publica(market_data.EODHD_API))
