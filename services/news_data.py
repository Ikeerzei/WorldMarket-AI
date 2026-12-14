
import calendar
import asyncio
import html
import ipaddress
import math
import re
import socket
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urljoin, urlsplit

import feedparser
import aiohttp


MAX_FEED_BYTES = 1_000_000
MAX_ENTRADAS_FEED = 100
MAX_TITULO = 300
MAX_RESUMEN = 1_500
MAX_REDIRECCIONES = 3
TIMEOUT_CONSULTA = 20
MAX_TIEMPO_FEED = 20
MAX_TIEMPO_RECOLECCION = 30


class _ResolverPublico(aiohttp.abc.AbstractResolver):
    """Resuelve una vez, valida cada resultado y entrega esas mismas IP a aiohttp."""

    def __init__(self, resolver=None):
        self._resolver = resolver or aiohttp.resolver.DefaultResolver()

    async def resolve(self, host, port=0, family=socket.AF_INET):
        resultados = await self._resolver.resolve(host, port, family)
        if not resultados:
            raise OSError("El hostname no tiene direcciones resolubles")
        # Rechazar la respuesta completa ante cualquier dirección no pública evita
        # selección/fallback posterior hacia una dirección interna.
        for resultado in resultados:
            try:
                direccion = ipaddress.ip_address(resultado["host"])
            except (KeyError, ValueError, TypeError) as error:
                raise OSError("El resolver devolvió una dirección inválida") from error
            if not direccion.is_global:
                raise OSError("El hostname resuelve a una dirección no pública")
        return resultados

    async def close(self):
        await self._resolver.close()


def _crear_resolver_publico():
    return _ResolverPublico()


class _TextoHTMLSeguro(HTMLParser):
    """Extrae texto y descarta por completo los bloques script/style."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.partes = []
        self._ignorar = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style"}:
            self._ignorar += 1
        elif not self._ignorar:
            self.partes.append(" ")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style"} and self._ignorar:
            self._ignorar -= 1
        elif not self._ignorar:
            self.partes.append(" ")

    def handle_data(self, data):
        if not self._ignorar:
            self.partes.append(data)

    def handle_comment(self, data):
        return


def _url_https_publica(url):
    if not isinstance(url, str) or not url or len(url) > 2048 or any(
        caracter.isspace() or ord(caracter) < 32 or ord(caracter) == 127 or caracter in "<>\\"
        for caracter in url
    ):
        return False
    try:
        partes = urlsplit(url)
        host = partes.hostname
        if (
            partes.scheme.lower() != "https"
            or not host
            or "@" in partes.netloc
            or partes.port not in (None, 443)
        ):
            return False
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            pass
        host = host.rstrip(".").lower()
        if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid", ".example")):
            return False
        etiquetas = host.split(".")
        return len(etiquetas) >= 2 and re.search(r"[a-z]", etiquetas[-1]) is not None and all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", etiqueta)
            for etiqueta in etiquetas
        ) and len(host) <= 253
    except ValueError:
        return False


def _parse_fecha_feed(texto, estructurada):
    """Return an aware UTC datetime; a textual naive timestamp is invalid."""
    if isinstance(texto, str) and texto.strip():
        valor = texto.strip()
        try:
            fecha = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            try:
                fecha = parsedate_to_datetime(valor)
            except (TypeError, ValueError, OverflowError):
                return None
        if fecha.tzinfo is None or fecha.utcoffset() is None:
            return None
        return fecha.astimezone(timezone.utc)
    if estructurada:
        try:
            return datetime.fromtimestamp(calendar.timegm(estructurada), tz=timezone.utc)
        except (OverflowError, OSError, TypeError, ValueError):
            return None
    return None


async def _bytes_respuesta(respuesta, deadline):
    longitud = respuesta.headers.get("Content-Length")
    if longitud is not None:
        try:
            if int(longitud) < 0:
                raise ValueError("Longitud del feed inválida")
            if int(longitud) > MAX_FEED_BYTES:
                raise ValueError("El feed supera el tamaño permitido")
        except ValueError as error:
            if str(error) == "El feed supera el tamaño permitido":
                raise
            raise ValueError("Longitud del feed inválida") from None

    contenido = bytearray()
    async for bloque in respuesta.content.iter_chunked(64 * 1024):
        if asyncio.get_running_loop().time() >= deadline:
            raise ValueError("Tiempo total del feed excedido")
        if len(contenido) + len(bloque) > MAX_FEED_BYTES:
            raise ValueError("El feed supera el tamaño permitido")
        contenido.extend(bloque)
    return bytes(contenido)


async def _descargar_feed(session, url, *, deadline):
    if not _url_https_publica(url):
        raise ValueError("URL de feed no permitida")
    host_original = urlsplit(url).hostname.lower().rstrip(".")
    actual = url

    for intento in range(MAX_REDIRECCIONES + 1):
        restante = deadline - asyncio.get_running_loop().time()
        if restante <= 0:
            raise ValueError("Tiempo total del feed excedido")
        timeout = aiohttp.ClientTimeout(total=min(TIMEOUT_CONSULTA, restante), connect=min(5, restante), sock_read=min(5, restante))
        async with session.get(actual, timeout=timeout, allow_redirects=False, headers={"User-Agent": "WorldMarketAI/0.1"}) as respuesta:
            if respuesta.status in {301, 302, 303, 307, 308}:
                destino = urljoin(actual, respuesta.headers.get("Location", ""))
                if intento >= MAX_REDIRECCIONES or not _url_https_publica(destino):
                    raise ValueError("Redirección no permitida")
                if urlsplit(destino).hostname.lower().rstrip(".") != host_original:
                    raise ValueError("Redirección no permitida")
                actual = destino
                continue
            if 300 <= respuesta.status < 400:
                raise ValueError("Redirección no permitida")
            if respuesta.status >= 400:
                raise ValueError(f"Respuesta HTTP no válida ({respuesta.status})")
            return await _bytes_respuesta(respuesta, deadline)
    raise ValueError("Demasiadas redirecciones")

def _error_seguro(error):
    if isinstance(error, (asyncio.TimeoutError, TimeoutError)):
        return "Tiempo de espera agotado al consultar la fuente"
    if isinstance(error, aiohttp.ClientError):
        return "No se pudo consultar la fuente"
    if isinstance(error, ValueError) and str(error) in {
        "URL de feed no permitida", "El feed supera el tamaño permitido",
        "Longitud del feed inválida", "Redirección no permitida",
        "Demasiadas redirecciones", "Tiempo total del feed excedido",
        "Feed vacío o malformado",
    }:
        return str(error)
    if isinstance(error, ValueError) and str(error).startswith("Respuesta HTTP no válida"):
        return str(error)
    return "No se pudo procesar el feed"


# FUENTES DE INFORMACIÓN

FUENTES = {
    "Reserva Federal": {
        "url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "tipo": "Institucional"
    },
    "Banco Central Europeo": {
        "url": "https://www.ecb.europa.eu/rss/press.html",
        "tipo": "Institucional"
    },
    "Blog del BCE": {
        "url": "https://www.ecb.europa.eu/rss/blog.html",
        "tipo": "Analisis institucional"
    },
    "CNBC World": {
        "url": "https://www.cnbc.com/id/100727362/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Economy": {
        "url": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Technology": {
        "url": "https://www.cnbc.com/id/19854910/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Earnings": {
        "url": "https://www.cnbc.com/id/15839135/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Asia": {
        "url": "https://www.cnbc.com/id/19832390/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Europe": {
        "url": "https://www.cnbc.com/id/19794221/device/rss/rss.html",
        "tipo": "Medio financiero"
    },
    "CNBC Investing": {
        "url": "https://www.cnbc.com/id/15839069/device/rss/rss.html",
        "tipo": "Medio financiero"
    }
}

# FUENTES MACROECONÓMICAS ADICIONALES

FUENTES.update({

    "BLS - Inflacion USA": {
        "url": "https://www.bls.gov/feed/cpi.rss",
        "tipo": "Institucional"
    },

    "BLS - Empleo USA": {
        "url": "https://www.bls.gov/feed/empsit.rss",
        "tipo": "Institucional"
    }

})

# FUENTES INTERNACIONALES ADICIONALES

FUENTES.update({

    "Bank of England": {
        "url": "https://www.bankofengland.co.uk/rss/news",
        "tipo": "Institucional"
    },

    "Bank of Japan": {
        "url": "https://www.boj.or.jp/en/rss/whatsnew.xml",
        "tipo": "Institucional"
    },

    "BLS": {
        "url": "https://www.bls.gov/feed/bls_latest.rss",
        "tipo": "Institucional"
    },

    "The Guardian Business": {
        "url": "https://www.theguardian.com/business/rss",
        "tipo": "Medio financiero"
    },

    "Investing Stock Markets": {
        "url": "https://www.investing.com/rss/news_25.rss",
        "tipo": "Medio financiero"
    },

    "Investing Economic Indicators": {
        "url": "https://www.investing.com/rss/news_95.rss",
        "tipo": "Medio financiero"
    },

    "Aswath Damodaran": {
        "url": "https://aswathdamodaran.blogspot.com/feeds/posts/default",
        "tipo": "Analisis independiente"
    }

})


# NUEVAS FUENTES DE INVESTIGACIÓN GLOBAL

FUENTES.update({

    "Bank of Canada": {
        "url": "https://www.bankofcanada.ca/content_type/press-releases/feed/",
        "tipo": "Institucional"
    },

    "Reserve Bank of Australia": {
        "url": "https://www.rba.gov.au/rss/rss-cb-media-releases.xml",
        "tipo": "Institucional"
    },

    "BIS": {
        "url": "https://www.bis.org/doclist/all_pressrels.rss",
        "tipo": "Institucional"
    },

    "A Wealth of Common Sense": {
        "url": "https://awealthofcommonsense.com/feed/",
        "tipo": "Analisis independiente"
    }

})
# FUENTES ESPAÑOLAS DE ANÁLISIS PROFESIONAL

FUENTES.update({

    "Icaria Capital": {
        "url": "https://icariacap.substack.com/feed",
        "tipo": "Analisis independiente"
    },

    "Attitude Small Caps": {
        "url": "https://attitudesmallcaps.substack.com/feed",
        "tipo": "Analisis independiente"
    }

})
# LIMPIAR TEXTOS

def limpiar_texto(texto):
    if not isinstance(texto, str) or not texto:
        return ""
    parser = _TextoHTMLSeguro()
    try:
        parser.feed(texto)
        parser.close()
    except Exception:
        # Un fragmento HTML defectuoso no debe impedir el resto del feed.
        texto = re.sub(
            r"(?is)<\s*(script|style)\b[^>]*>.*?(?:</\s*\1\s*>|$)",
            " ",
            texto,
        )
        return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", texto)).split())
    limpio = "".join(parser.partes)
    limpio = "".join(caracter for caracter in limpio if caracter in "\t\n\r" or ord(caracter) >= 32)
    return " ".join(limpio.split())


# CONSULTAR UNA FUENTE

async def consultar_fuente(session, nombre, configuracion, *, deadline):
    noticias = []
    try:
        contenido = await _descargar_feed(session, configuracion["url"], deadline=deadline)
        canal = feedparser.parse(contenido)
        if canal.get("bozo") or not canal.get("version"):
            raise ValueError("Feed vacío o malformado")
        for entrada in canal.entries[:MAX_ENTRADAS_FEED]:
            entrada_real = dict(entrada)
            publicado = _parse_fecha_feed(entrada_real.get("published"), entrada_real.get("published_parsed"))
            actualizado = _parse_fecha_feed(entrada_real.get("updated"), entrada_real.get("updated_parsed"))
            titulo = limpiar_texto(entrada.get("title", ""))
            resumen = limpiar_texto(entrada.get("summary", ""))
            enlace = entrada.get("link", "")
            if not titulo or len(titulo) > MAX_TITULO or not _url_https_publica(enlace):
                continue
            noticia = {
                "titulo": titulo, "resumen": resumen[:MAX_RESUMEN], "fuente": nombre,
                "tipo_fuente": configuracion["tipo"], "enlace": enlace,
                "fecha_publicacion": publicado.isoformat() if publicado else None,
            }
            if actualizado is not None:
                noticia["fecha_actualizacion"] = actualizado.isoformat()
            noticias.append(noticia)
        return {"fuente": nombre, "estado": "Correcto", "noticias": noticias}
    except asyncio.CancelledError:
        raise
    except Exception as error:
        return {"fuente": nombre, "estado": "Error", "error": _error_seguro(error), "noticias": []}


# RECOPILAR NOTICIAS DE TODAS LAS FUENTES

async def obtener_noticias_async(dias=7, corte=None):
    if isinstance(dias, bool) or not isinstance(dias, (int, float)) or not math.isfinite(dias) or dias < 0:
        raise ValueError("dias debe ser un número no negativo")
    if corte is None:
        corte_utc = datetime.now(timezone.utc)
    elif not isinstance(corte, datetime) or corte.tzinfo is None or corte.utcoffset() is None:
        raise ValueError("corte debe incluir zona horaria")
    else:
        corte_utc = corte.astimezone(timezone.utc)

    noticias = []
    estado_fuentes = []
    enlaces_vistos = set()
    titulos_vistos = set()

    inicio = asyncio.get_running_loop().time()
    deadline_global = inicio + MAX_TIEMPO_RECOLECCION
    connector = aiohttp.TCPConnector(limit=10, resolver=_crear_resolver_publico())
    timeout = aiohttp.ClientTimeout(total=MAX_TIEMPO_RECOLECCION)
    estado_por_fuente = {}
    resultados = []
    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        semaforo = asyncio.Semaphore(10)
        async def obtener(nombre, configuracion):
            async with semaforo:
                inicio_feed = asyncio.get_running_loop().time()
                if inicio_feed >= deadline_global:
                    return {"fuente": nombre, "estado": "Omitida", "error": "Deadline global agotado", "noticias": []}
                # El timeout individual empieza cuando el feed puede usar una
                # plaza de concurrencia; el tiempo en cola solo consume el global.
                deadline_feed = min(deadline_global, inicio_feed + MAX_TIEMPO_FEED)
                return await consultar_fuente(session, nombre, configuracion, deadline=deadline_feed)
        tareas = {asyncio.create_task(obtener(nombre, cfg), name=f"rss:{nombre}"): nombre for nombre, cfg in FUENTES.items()}
        try:
            restantes = max(0, deadline_global - asyncio.get_running_loop().time())
            terminadas, pendientes = await asyncio.wait(tareas, timeout=restantes)
            for tarea in terminadas:
                nombre = tareas[tarea]
                try:
                    estado_por_fuente[nombre] = tarea.result()
                except asyncio.CancelledError:
                    estado_por_fuente[nombre] = {"fuente": nombre, "estado": "Omitida", "error": "Cancelada", "noticias": []}
                except Exception:
                    estado_por_fuente[nombre] = {"fuente": nombre, "estado": "Error", "error": "No se pudo consultar la fuente", "noticias": []}
            for tarea in pendientes:
                tarea.cancel()
            if pendientes:
                await asyncio.gather(*pendientes, return_exceptions=True)
                for tarea in pendientes:
                    nombre = tareas[tarea]
                    estado_por_fuente[nombre] = {"fuente": nombre, "estado": "Omitida", "error": "Deadline global agotado", "noticias": []}
        finally:
            pendientes = [tarea for tarea in tareas if not tarea.done()]
            for tarea in pendientes:
                tarea.cancel()
            if pendientes:
                await asyncio.gather(*pendientes, return_exceptions=True)

    resultados = [estado_por_fuente.get(nombre, {"fuente": nombre, "estado": "Omitida", "error": "Deadline global agotado", "noticias": []}) for nombre in FUENTES]

    for resultado in resultados:

        estado_fuentes.append({
            "fuente": resultado["fuente"],
            "estado": resultado["estado"],
            "noticias_obtenidas": len(
                resultado["noticias"]
            ),
            "error": resultado.get("error")
        })

        for noticia in resultado["noticias"]:
            fecha = noticia["fecha_publicacion"]
            if not fecha:
                continue
            fecha = datetime.fromisoformat(fecha)
            if fecha.tzinfo is None or fecha.utcoffset() is None:
                continue

            # DIFERENCIAR NOTICIAS Y ANÁLISIS PROFESIONALES

            tipo = noticia.get("tipo_fuente", "")

            dias_permitidos = dias

            if tipo in {
                "Analisis independiente",
                "Analisis institucional"
            }:

                dias_permitidos = max(dias, 30)

            limite_publicacion = corte_utc - timedelta(
                days=dias_permitidos
            )

            if fecha < limite_publicacion or fecha > corte_utc:
                continue

            enlace = noticia["enlace"]
            titulo = (
                noticia["fuente"],
                noticia["titulo"].casefold()
            )

            # Evitar noticias duplicadas

            if (
                enlace in enlaces_vistos
                or titulo in titulos_vistos
            ):
                continue

            enlaces_vistos.add(enlace)
            titulos_vistos.add(titulo)

            noticias.append(noticia)

    noticias.sort(
        key=lambda noticia: noticia["fecha_publicacion"],
        reverse=True
    )

    return {
        "noticias": noticias,
        "total_noticias": len(noticias),
        "estado_fuentes": estado_fuentes,
        "corte": corte_utc.isoformat(),
        "ultima_consulta": datetime.now(timezone.utc).isoformat()
    }


def obtener_noticias(dias=7, corte=None):
    """Compatibilidad sincrónica: el informe la ejecuta desde un worker thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(obtener_noticias_async(dias=dias, corte=corte))
    raise RuntimeError("obtener_noticias no puede ejecutarse dentro de un event loop; usa obtener_noticias_async")
