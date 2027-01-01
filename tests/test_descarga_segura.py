"""Límites de la descarga de una página externa, comunes a todos los proveedores."""

import json
import tempfile
import threading
import traceback
from contextlib import ExitStack
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from database import respuestas, storage
from services import (
    cambio_euro, central_bank_calendar, descarga_segura, economic_calendar, eodhd, fundamentals_data, ishares,
)
from services.empresas import EMPRESAS
from tests.proveedores import AHORA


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
        elif ruta == "/cabeceras":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(dict(self.headers)).encode())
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
            self.assertRaisesRegex(descarga_segura.DescargaRechazada, "No se pudo conectar") as fallo,
        ):
            descarga_segura.descargar_pagina(url)
        self.assertIn("no pública", str(fallo.exception.__context__.__cause__))
        self.assertEqual(_Servidor.rutas, [])

    def test_un_fallo_de_red_no_muestra_la_direccion(self):
        for error in (OSError, descarga_segura.aiohttp.InvalidURL, descarga_segura.aiohttp.ClientConnectionError):
            with (
                self.subTest(error=error.__name__),
                patch.object(descarga_segura, "descargar", side_effect=error("https://x.example/?api_token=secreta")),
                self.assertRaises(descarga_segura.DescargaRechazada) as fallo,
            ):
                descarga_segura.descargar_pagina(self.base + "/nav")
            self.assertNotIn("secreta", "".join(traceback.format_exception(fallo.exception)))

    def test_corta_una_respuesta_lenta(self):
        with patch.object(descarga_segura, "TIMEOUT_CONSULTA", .2):
            with self.assertRaisesRegex(descarga_segura.DescargaRechazada, "^Tiempo de espera agotado$"):
                descarga_segura.descargar_pagina(self.base + "/lenta")
        with self.assertRaisesRegex(descarga_segura.DescargaRechazada, "^Tiempo de espera agotado$"):
            descarga_segura.descargar_pagina(self.base + "/lenta", tiempo=.2)

    def test_envia_las_cabeceras_y_respeta_el_maximo_de_cada_fuente(self):
        cabeceras = {"User-Agent": "Prueba/1", "Accept": "text/csv"}
        recibidas = json.loads(descarga_segura.descargar_pagina(self.base + "/cabeceras", cabeceras=cabeceras))
        self.assertEqual({clave: recibidas[clave] for clave in cabeceras}, cabeceras)
        tamano = descarga_segura.MAX_BYTES + 1
        self.assertEqual(len(descarga_segura.descargar_pagina(self.base + "/enorme", maximo=tamano)), tamano)
        with self.assertRaisesRegex(descarga_segura.DescargaRechazada, "tamaño"):
            descarga_segura.descargar_pagina(self.base + "/nav", maximo=5)

    def test_todos_los_proveedores_usan_la_descarga_protegida(self):
        limite, otro_sitio = AHORA + timedelta(days=30), self.base + "/otro-sitio"
        consultas = {
            "bancos centrales": lambda: central_bank_calendar.descargar_texto(otro_sitio),
            "ICS": lambda: economic_calendar.descargar_ics("BEA", AHORA, limite),
            "BLS": lambda: economic_calendar.descargar_mes_bls(2024, 6, AHORA, limite),
            "iShares": lambda: ishares.obtener_fondo(AHORA),
            "BCE": lambda: cambio_euro.obtener_cambios(AHORA),
            "EODHD": lambda: eodhd.obtener_cierres("V", AHORA),
            "SEC": lambda: fundamentals_data.obtener_fundamentales(EMPRESAS[0], {"2026-12-30": (1.0, 1.0)}, AHORA),
        }
        with (
            tempfile.TemporaryDirectory() as carpeta,
            patch.object(storage, "CARPETA_DATOS", Path(carpeta)), patch.object(storage, "RUTA_DB", Path(carpeta) / "prueba.db"),
            patch.dict("os.environ", EODHD_API_KEY="clave-de-prueba"),
            patch.dict(economic_calendar.FUENTES_ECONOMICAS["BEA"], url=otro_sitio),
            patch.object(economic_calendar, "descargar_pagina", side_effect=lambda url, **opciones: (
                descarga_segura.descargar_pagina(otro_sitio, **opciones)
            )),
            patch.object(ishares, "DOCUMENTO", otro_sitio), patch.object(cambio_euro, "URL", otro_sitio),
            patch.object(eodhd, "API", otro_sitio), patch.object(fundamentals_data, "API", otro_sitio + "/{}"),
        ):
            for nombre, consultar in consultas.items():
                with self.subTest(fuente=nombre), self.assertRaisesRegex(ValueError, "Redirección") as fallo:
                    consultar()
                self.assertNotIn("clave-de-prueba", "".join(traceback.format_exception(fallo.exception)))

    def test_los_documentos_grandes_tienen_su_propio_limite_y_se_identifican(self):
        casos = (
            (ishares, 15, lambda: ishares.obtener_fondo(AHORA)),
            (fundamentals_data, 30, lambda: fundamentals_data.obtener_fundamentales(EMPRESAS[0], {}, AHORA)),
        )
        for modulo, megas, consultar in casos:
            with (
                self.subTest(modulo=modulo.__name__), patch.object(respuestas, "_leer", return_value=None),
                patch.object(modulo, "descargar_pagina", side_effect=descarga_segura.DescargaRechazada("x")) as descargar,
                self.assertRaises(ValueError),
            ):
                consultar()
            opciones = descargar.call_args.kwargs
            self.assertEqual(opciones["maximo"], megas * 1024 * 1024)
            self.assertLessEqual(opciones["tiempo"], 40)
            self.assertEqual(opciones["cabeceras"]["User-Agent"], "WorldMarketAI/0.5")


class DescargaPublicaTests(TestCase):
    def test_solo_admite_https_publico(self):
        for url in ("http://eodhd.com/", "https://127.0.0.1/", "https://localhost/", "https://u@eodhd.com/"):
            with self.subTest(url=url), self.assertRaises(descarga_segura.DescargaRechazada):
                descarga_segura.descargar_pagina(url)
        for url in (eodhd.API, ishares.DOCUMENTO, cambio_euro.URL, fundamentals_data.API.format(1)):
            self.assertTrue(descarga_segura.url_https_publica(url), url)
