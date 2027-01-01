"""Descarga de paginas externas con limites de red, tamano y tiempo."""

import asyncio
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

import aiohttp


MAX_BYTES = 1_000_000
MAX_REDIRECCIONES = 3
TIMEOUT_CONSULTA = 20
REDIRECCIONES = {301, 302, 303, 307, 308}


class DescargaRechazada(ValueError):
    """Motivo propio, sin datos externos: puede mostrarse tal cual."""

    def __init__(self, motivo, estado_http=None):
        super().__init__(motivo)
        self.estado_http = estado_http


class ResolverPublico(aiohttp.abc.AbstractResolver):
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


def crear_resolver_publico():
    return ResolverPublico()


def url_https_publica(url):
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


async def _bytes_respuesta(respuesta, deadline):
    longitud = respuesta.headers.get("Content-Length")
    if longitud is not None:
        if not longitud.isascii() or not longitud.isdigit():
            raise DescargaRechazada("Longitud de la respuesta inválida")
        if int(longitud) > MAX_BYTES:
            raise DescargaRechazada("La respuesta supera el tamaño permitido")

    contenido = bytearray()
    async for bloque in respuesta.content.iter_chunked(64 * 1024):
        if asyncio.get_running_loop().time() >= deadline:
            raise DescargaRechazada("Tiempo total de la descarga excedido")
        if len(contenido) + len(bloque) > MAX_BYTES:
            raise DescargaRechazada("La respuesta supera el tamaño permitido")
        contenido.extend(bloque)
    return bytes(contenido)


async def descargar(session, url, *, deadline, agente=None):
    """Devuelve los bytes de una URL publica; solo sigue redirecciones del mismo sitio."""
    cabeceras = {"User-Agent": agente} if agente else None
    if not url_https_publica(url):
        raise DescargaRechazada("URL no permitida")
    host_original = urlsplit(url).hostname.lower().rstrip(".")
    actual = url

    for intento in range(MAX_REDIRECCIONES + 1):
        restante = deadline - asyncio.get_running_loop().time()
        if restante <= 0:
            raise DescargaRechazada("Tiempo total de la descarga excedido")
        timeout = aiohttp.ClientTimeout(total=min(TIMEOUT_CONSULTA, restante), connect=min(5, restante), sock_read=min(5, restante))
        async with session.get(actual, timeout=timeout, allow_redirects=False, headers=cabeceras) as respuesta:
            if respuesta.status in REDIRECCIONES:
                try:
                    destino = urljoin(actual, respuesta.headers.get("Location", ""))
                except ValueError:
                    # El error de urljoin repite texto del servidor externo.
                    raise DescargaRechazada("Redirección no permitida") from None
                if intento >= MAX_REDIRECCIONES or not url_https_publica(destino):
                    raise DescargaRechazada("Redirección no permitida")
                if urlsplit(destino).hostname.lower().rstrip(".") != host_original:
                    raise DescargaRechazada("Redirección no permitida")
                actual = destino
                continue
            if 300 <= respuesta.status < 400:
                raise DescargaRechazada("Redirección no permitida")
            if respuesta.status >= 400:
                raise DescargaRechazada(f"Respuesta HTTP no válida ({respuesta.status})", respuesta.status)
            return await _bytes_respuesta(respuesta, deadline)
    raise DescargaRechazada("Demasiadas redirecciones")


async def _descargar_pagina(url):
    conector = aiohttp.TCPConnector(resolver=crear_resolver_publico())
    async with aiohttp.ClientSession(connector=conector) as session:
        deadline = asyncio.get_running_loop().time() + TIMEOUT_CONSULTA
        return await descargar(session, url, deadline=deadline)


def descargar_pagina(url):
    """Version sincronica para una sola pagina; se ejecuta en un hilo sin event loop."""
    return asyncio.run(_descargar_pagina(url))
