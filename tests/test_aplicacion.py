"""La aplicación: encender y apagar el bot, su historial y lo que enseña la ventana."""

import importlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, AsyncMock, Mock, PropertyMock, patch

from app import proceso, puente, ventana
from app.actividad import CATEGORIAS
from services import calendar_data, fidelity_nav


# Un bot mínimo: usa el mismo protocolo que main.py, sin Discord.
BOT = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from app import proceso
proceso.CARPETA = Path(sys.argv[2])
turno = proceso.tomar_turno()
if turno is None:
    raise SystemExit(proceso.YA_ENCENDIDO)
if sys.argv[3] == "falla":
    raise RuntimeError("Improper token has been passed.")
proceso.anotar_estado(conectado=True, usuario="Bot")
while sys.argv[3] == "sordo" or not proceso.parada_pedida():
    time.sleep(0.02)
"""


class ConCarpeta(TestCase):
    def setUp(self):
        carpeta = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        parche = patch.object(proceso, "CARPETA", self.carpeta)
        parche.start()
        self.addCleanup(parche.stop)


class PruebasTurno(ConCarpeta):
    def test_solo_puede_haber_un_bot_y_el_turno_se_libera_al_salir(self):
        self.assertFalse(proceso.en_marcha())
        with proceso.tomar_turno():
            self.assertTrue(proceso.en_marcha())
            self.assertIsNone(proceso.tomar_turno(espera=0))
        self.assertFalse(proceso.en_marcha())

    def test_una_orden_de_apagado_antigua_no_cierra_un_bot_nuevo(self):
        (self.carpeta / "bot.parar").touch()
        with proceso.tomar_turno():
            self.assertFalse(proceso.parada_pedida())
            self.assertIs(proceso.leer_estado()["conectado"], False)

    def test_no_confunde_la_comprobacion_de_la_ventana_con_otro_bot(self):
        ventana = open(self.carpeta / "bot.lock", "a+b")
        proceso._bloquear(ventana)
        threading.Timer(0.2, ventana.close).start()
        with proceso.tomar_turno():
            self.assertTrue(proceso.en_marcha())

    def test_un_bot_lanzado_desde_la_ventana_respeta_una_orden_de_apagado_posterior(self):
        """Dos «Encender» seguidos y un «Apagar»: el segundo bot no debe quedarse encendido."""
        (self.carpeta / "bot.parar").touch()
        with patch.dict(os.environ, {proceso.DESDE_VENTANA: "1"}):
            self.assertIsNone(proceso.tomar_turno())
            self.assertFalse(proceso.en_marcha())
            self.assertTrue(proceso.parada_pedida())
            (self.carpeta / "bot.parar").unlink()
            with proceso.tomar_turno():
                self.assertTrue(proceso.en_marcha())

    def test_arranca_aunque_la_ventana_este_leyendo_el_estado(self):
        (self.carpeta / "bot_estado.json").write_text("{}", encoding="utf-8")
        with open(self.carpeta / "bot_estado.json", encoding="utf-8"), proceso.tomar_turno():
            self.assertEqual(proceso.leer_estado()["pid"], os.getpid())

    def test_cuenta_el_fallo_aunque_se_caiga_mientras_lo_mira(self):
        control = proceso.Control()
        control.proceso = Mock(poll=Mock(return_value=1))
        proceso.ruta_registro().write_text("LoginFailure: Improper token", encoding="utf-8")
        with patch.object(proceso, "en_marcha", side_effect=[True, False]):
            self.assertEqual(control.consultar(), "fallo")
        self.assertIn("token", control.fallo)

    def test_un_estado_ilegible_no_rompe_la_ventana(self):
        for contenido in ("", "{", "[]"):
            (self.carpeta / "bot_estado.json").write_text(contenido, encoding="utf-8")
            self.assertEqual(proceso.leer_estado(), {})

    def test_explica_los_fallos_conocidos(self):
        for ultima, esperado in (
            ("discord.errors.LoginFailure: Improper token has been passed.", "Discord no acepta el token"),
            ("ClientConnectorDNSError: Cannot connect to host discord.com:443", "conexión a internet"),
            ("discord.errors.ConnectionClosed: Shard ID None WebSocket closed with 4004", "ya no acepta el token"),
            ("Configura DISCORD_TOKEN y OWNER_ID en el archivo .env", "Configura DISCORD_TOKEN"),
            ("2026-12-31 00:26:30 | INFO | Bot conectado: Bot", "de forma inesperada"),
            ("discord.errors.LoginFailure: Improper token has been passed.\nUnclosed connector", "Discord no acepta el token"),
            ("", "de forma inesperada"),
        ):
            with self.subTest(ultima=ultima):
                proceso.ruta_registro().write_text(f"Traceback\n{ultima}\n\n" if ultima else "", encoding="utf-8")
                self.assertIn(esperado, proceso.explicar_fallo())


class PruebasControl(ConCarpeta):
    def control(self, modo="normal"):
        guion = self.carpeta / "bot.py"
        guion.write_text(BOT, encoding="utf-8")
        orden = [sys.executable, str(guion), str(proceso.RAIZ), str(self.carpeta), modo]
        parche = patch.object(proceso, "_orden_bot", return_value=orden)
        parche.start()
        self.addCleanup(parche.stop)
        control = proceso.Control()
        self.addCleanup(self.cerrar, control)
        return control

    def cerrar(self, control):
        if control.proceso is not None and control.proceso.poll() is None:
            pid = proceso.leer_estado().get("pid")
            if proceso.en_marcha() and pid:
                os.kill(pid, 15)
            control.proceso.wait(timeout=10)

    def esperar(self, control, estado):
        limite = time.monotonic() + 15
        while (actual := control.consultar()) != estado and time.monotonic() < limite:
            time.sleep(0.02)
        self.assertEqual(actual, estado)

    def test_enciende_una_sola_vez_y_otra_ventana_puede_apagarlo(self):
        control = self.control()
        self.assertEqual(control.consultar(), "apagado")
        control.encender()
        self.assertEqual(control.consultar(), "encendiendo")
        self.esperar(control, "encendido")
        primero = control.proceso
        control.encender()
        self.assertIs(control.proceso, primero)

        otra = proceso.Control()
        self.assertEqual(otra.consultar(), "encendido")
        otra.apagar()
        self.esperar(otra, "apagado")
        primero.wait(timeout=10)
        self.assertEqual(control.consultar(), "apagado")
        self.assertIsNone(otra.limite)

    def test_no_dice_encendido_hasta_que_discord_confirma_la_conexion(self):
        with proceso.tomar_turno():
            self.assertEqual(proceso.Control().consultar(), "conectando")
            proceso.anotar_estado(conectado=True)
            self.assertEqual(proceso.Control().consultar(), "encendido")

    def test_no_culpa_a_un_bot_que_se_enciende_desde_la_terminal(self):
        control = self.control()
        with proceso.tomar_turno():
            with patch.object(proceso, "en_marcha", return_value=False):
                control.encender()
            control.proceso.wait(timeout=10)
            self.assertEqual(control.consultar(), "conectando")
        self.assertEqual(control.consultar(), "apagado")

    def test_explica_por_que_no_se_enciende_y_permite_reintentar(self):
        control = self.control("falla")
        control.encender()
        self.esperar(control, "fallo")
        self.assertIn("no acepta el token", control.fallo)
        self.control().encender()
        self.esperar(control, "encendido")
        self.assertEqual(control.fallo, "")
        control.apagar()
        self.esperar(control, "apagado")

    def test_si_no_atiende_la_orden_se_cierra_a_la_fuerza(self):
        control = self.control("sordo")
        control.encender()
        self.esperar(control, "encendido")
        control.apagar()
        with patch.object(proceso, "SEGUNDOS_PARA_APAGARSE", 0.2):
            self.assertEqual(control.consultar(), "apagando")
            self.esperar(control, "apagado")

    def test_una_ventana_reabierta_termina_el_apagado_que_pidio_la_anterior(self):
        control = self.control("sordo")
        control.encender()
        self.esperar(control, "encendido")
        control.apagar()
        reabierta = proceso.Control()
        with patch.object(proceso, "SEGUNDOS_PARA_APAGARSE", 0.2):
            self.assertEqual(reabierta.consultar(), "apagando")
            self.esperar(reabierta, "apagado")
        control.proceso.wait(timeout=10)
        self.assertEqual(control.consultar(), "apagado")

    def test_no_cierra_un_programa_que_no_puede_ser_el_bot(self):
        control = proceso.Control()
        for pid, es_python, veces in ((4321, False, 0), (4321, True, 1), (os.getpid(), True, 0), ("4321", True, 0), (None, True, 0)):
            with self.subTest(pid=pid, es_python=es_python), patch.object(proceso, "leer_estado", return_value={"pid": pid}), \
                    patch.object(proceso, "_es_python", return_value=es_python), patch.object(proceso.os, "kill") as cerrar:
                (self.carpeta / "historial.jsonl").unlink(missing_ok=True)
                control._forzar()
                self.assertEqual(cerrar.call_count, veces)
                self.assertEqual([evento["evento"] for evento in proceso.leer_historial()], ["forzado"] * veces)

    @unittest.skipUnless(os.name == "nt", "La comprobación usa funciones de Windows")
    def test_reconoce_si_un_proceso_es_python(self):
        self.assertTrue(proceso._es_python(os.getpid()))
        otro = subprocess.Popen(["cmd", "/c", "pause"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        self.addCleanup(otro.communicate)
        self.assertFalse(proceso._es_python(otro.pid))
        self.assertFalse(proceso._es_python(0))

    @unittest.skipUnless(os.name == "nt", "pythonw.exe solo existe en Windows")
    def test_el_bot_usa_el_python_que_puede_escribir_el_registro(self):
        with patch.object(sys, "executable", r"C:\x\.venv\Scripts\pythonw.exe"):
            self.assertEqual(proceso._orden_bot(), [r"C:\x\.venv\Scripts\python.exe", str(proceso.RAIZ / "main.py")])


class PruebasHistorial(ConCarpeta):
    def eventos(self):
        return [(evento["evento"], evento["detalle"]) for evento in proceso.leer_historial()]

    def test_anota_como_empieza_y_como_termina_cada_encendido(self):
        with proceso.tomar_turno():
            proceso.anotar_estado(conectado=True, usuario="Bot#1")
            proceso.anotar_estado(conectado=True, usuario="Bot#1")  # Repetido: no es un cambio.
            proceso.anotar_estado(conectado=False)
        with patch.dict(os.environ, {proceso.DESDE_VENTANA: "1"}), proceso.tomar_turno():
            (self.carpeta / "bot.parar").touch()
        self.assertEqual(self.eventos(), [
            ("encendido", "Desde la terminal"), ("conectado", "Bot#1"), ("desconectado", ""), ("apagado", "Desde la terminal"),
            ("encendido", "Desde la aplicación"), ("apagado", "Con el botón Apagar"),
        ])

    def test_un_fallo_se_explica_sin_copiar_su_texto(self):
        for error, esperado in (
            (RuntimeError("Improper token has been passed."), "Discord no acepta el token"),
            (ValueError("clave-secreta"), "Error inesperado (ValueError)"),
        ):
            with self.subTest(error=error), self.assertRaises(type(error)), proceso.tomar_turno():
                raise error
            evento, detalle = self.eventos()[-1]
            self.assertEqual(evento, "fallo")
            self.assertTrue(detalle.startswith(esperado))
        self.assertFalse(proceso.en_marcha())

    def test_un_cierre_brusco_se_descubre_en_el_siguiente_encendido(self):
        proceso.tomar_turno().close()  # Como si se apagara el ordenador: nadie anota el final.
        proceso.tomar_turno().close()
        self.assertEqual([evento for evento, _ in self.eventos()], ["encendido", "cierre", "encendido"])

    def test_no_crece_sin_limite_y_no_se_rompe_con_lineas_ilegibles(self):
        with patch.object(proceso, "MAX_HISTORIAL", 10):
            for _ in range(11):
                proceso.anotar_evento("apagado")
            with proceso.tomar_turno():
                pass
        self.assertEqual(len(self.eventos()), 7)
        with open(self.carpeta / "historial.jsonl", "a", encoding="utf-8") as archivo:
            archivo.write('{"momento": "ayer", "evento": "x", "detalle": ""}\n[1]\nrota\n{}\n')
        self.assertEqual(len(self.eventos()), 7)

    def test_unos_archivos_danados_no_impiden_arrancar(self):
        hondo = "[" * 200_000
        raro = '{"momento": "2027-01-01T10:00:00+01:00", "evento": "x", "detalle": "\\ud800"}\n'
        (self.carpeta / "historial.jsonl").write_text(hondo + "\n" + raro * 20, encoding="utf-8")
        (self.carpeta / "bot_estado.json").write_text(hondo, encoding="utf-8")
        with patch.object(proceso, "MAX_HISTORIAL", 10), proceso.tomar_turno():
            self.assertFalse(proceso.leer_estado()["conectado"])
        self.assertEqual([evento for evento, _ in self.eventos()][-3:], ["cierre", "encendido", "apagado"])
        self.assertEqual(len(self.eventos()), 7)

    def test_una_reconexion_no_reinicia_el_tiempo_encendido(self):
        with proceso.tomar_turno():
            estado = {**proceso.leer_estado(), "desde": "2027-01-01T10:00:00+01:00"}
            (self.carpeta / "bot_estado.json").write_text(json.dumps(estado), encoding="utf-8")
            for conectado in (True, False, True):
                proceso.anotar_estado(conectado=conectado)
            self.assertEqual(proceso.leer_estado()["desde"], "2027-01-01T10:00:00+01:00")
        with proceso.tomar_turno():
            self.assertNotEqual(proceso.leer_estado()["desde"], "2027-01-01T10:00:00+01:00")

    def test_si_no_se_puede_escribir_el_bot_funciona_igual(self):
        (self.carpeta / "historial.jsonl").mkdir()
        with proceso.tomar_turno():
            self.assertTrue(proceso.en_marcha())
        self.assertEqual(self.eventos(), [])

    def test_agrupa_los_eventos_por_encendido(self):
        def evento(nombre, minuto):
            return {"momento": f"2027-01-01T10:{minuto:02}:00+01:00", "evento": nombre, "detalle": ""}
        grupos = puente.agrupar_encendidos([
            evento("conectado", 1), evento("encendido", 5), evento("apagado", 9), evento("encendido", 10), evento("cierre", 20),
            evento("encendido", 20),
        ])
        self.assertEqual([(g["inicio"][14:16], g["fin"] and g["fin"][14:16], g["final"], len(g["eventos"])) for g in grupos], [
            ("20", None, None, 1), ("10", None, "cierre", 2), ("05", "09", "apagado", 2), ("01", None, None, 1),
        ])


class PruebasPuente(ConCarpeta):
    def puente(self, estado="apagado", **opciones):
        self.control = SimpleNamespace(estado=estado, fallo="Motivo", encender=Mock(), apagar=Mock())
        self.control.consultar = lambda: self.control.estado
        return puente.Puente(control=self.control, **opciones)

    def test_todos_los_estados_tienen_su_vista_y_el_boton_hace_lo_que_dice(self):
        self.assertEqual({estado: accion for estado, (*_, accion) in puente.VISTAS.items()}, {
            "apagado": "encender", "encendiendo": None, "conectando": "apagar", "encendido": "apagar", "apagando": None, "fallo": "encender",
        })
        for estado, (titulo, _, accion) in puente.VISTAS.items():
            for pulsada in ("encender", "apagar"):
                with self.subTest(estado=estado, pulsada=pulsada):
                    datos = self.puente(estado).pulsar(pulsada)
                    self.assertEqual((datos["titulo"], datos["accion"]), (titulo, accion))
                    self.assertEqual(self.control.encender.called, pulsada == accion == "encender")
                    self.assertEqual(self.control.apagar.called, pulsada == accion == "apagar")
        self.assertEqual(self.puente("fallo").inicio()["detalle"], "Motivo")

    def test_solo_cuenta_el_tiempo_si_esta_conectado(self):
        (self.carpeta / "bot_estado.json").write_text('{"desde": "2027-01-01T10:00:00+01:00", "usuario": "Bot#1"}', encoding="utf-8")
        for estado, desde, usuario in (("encendido", True, "Bot#1"), ("conectando", False, "Bot#1"), ("apagado", False, "")):
            datos = self.puente(estado).inicio()
            self.assertEqual((datos["desde"] is not None, datos["usuario"]), (desde, usuario), estado)

    def test_el_valor_del_fondo_lleva_fecha_fuente_y_avisos(self):
        cambio = {"variacion": 0.25, "fecha_base": "2026-12-30", "fecha_final": "2026-12-31"}
        guardado = {
            "ultimo_valor": 14.6927, "fecha_referencia": "2026-12-31", "proveedor": "EODHD", "antiguedad_dias": 1,
            "salto_descartado": False, "identidad_confirmada": True, "caducado": False, "puede_haber_otro": False,
            "variaciones": {"diaria": cambio},
        }
        otro, salto, ajeno, viejo = "Puede haber uno más reciente", "Se ha descartado", "sea de tu fondo", "de hace 20 días"
        for cambios, esperados in (
            ({}, ()), ({"puede_haber_otro": True}, (otro,)), ({"salto_descartado": True, "puede_haber_otro": True}, (salto,)),
            ({"identidad_confirmada": False}, (ajeno,)), ({"caducado": True, "puede_haber_otro": True, "antiguedad_dias": 20}, (viejo,)),
            # Un salto no puede esconder que lo que se ve es de hace semanas.
            ({"salto_descartado": True, "identidad_confirmada": False, "caducado": True, "antiguedad_dias": 20}, (salto, ajeno, viejo)),
        ):
            with self.subTest(cambios=cambios), patch.object(fidelity_nav, "fidelity_guardado", return_value={**guardado, **cambios}):
                dato = self.puente().fondo()
                self.assertEqual((dato["valor"], dato["fecha"], dato["fuente"], dato["diaria"]), (14.6927, "2026-12-31", "EODHD", cambio))
                self.assertEqual(tuple(texto for texto in (salto, ajeno, viejo, otro) if texto in dato["aviso"]), esperados)
                self.assertEqual(bool(dato["aviso"]), bool(esperados))
        del guardado["variaciones"]  # Un valor antiguo no las lleva.
        with patch.object(fidelity_nav, "fidelity_guardado", side_effect=[guardado, None]):
            self.assertIsNone(self.puente().fondo()["diaria"])
            self.assertIsNone(self.puente().fondo())

    def test_las_bolsas_llegan_a_la_pagina_con_la_hora_de_su_proximo_cambio(self):
        festivo = calendar_data.consultar_bolsas(datetime(2027, 1, 1, 12, tzinfo=timezone.utc))
        with patch.object(calendar_data, "consultar_bolsas", return_value=festivo):
            bolsas = json.loads(json.dumps(self.puente().bolsas()))
        self.assertEqual(bolsas, [
            {"nombre": "Nueva York", "abierta": False, "hasta": "2027-01-04T15:30:00+01:00"},
            {"nombre": "Ámsterdam", "abierta": False, "hasta": "2027-01-04T09:00:00+01:00"},
        ])

    def test_la_ventana_se_abre_aunque_falte_un_componente_de_los_datos(self):
        guion = "import sys; sys.modules.update(dict.fromkeys(('aiohttp', 'pandas', 'exchange_calendars'))); import app.ventana"
        subprocess.run([sys.executable, "-c", guion], cwd=proceso.RAIZ, check=True, capture_output=True, timeout=60)

    def test_el_registro_une_las_lineas_de_un_mismo_mensaje(self):
        self.assertEqual(self.puente().registro()["detalle"], [])
        proceso.ruta_registro().write_text(
            "suelta\n2027-01-01 10:00:00,123 | ERROR | Fallo\nTraceback\n  línea\n2027-01-01 10:00:01,000 | INFO | A | B\n", encoding="utf-8",
        )
        detalle = self.puente().registro()["detalle"]
        self.assertEqual([(linea["hora"], linea["nivel"], linea["texto"]) for linea in detalle], [
            ("", "ERROR", "suelta"), ("10:00:00", "ERROR", "Fallo\nTraceback\n  línea"), ("10:00:01", "INFO", "A | B"),
        ])

    def test_la_caida_del_bot_se_ve_aunque_no_pase_por_el_registro(self):
        inicio = "2027-01-01 10:00:00,123 | "
        for anterior in ("INFO | logging in using static token", "WARNING | davey is not installed, voice will NOT be supported"):
            proceso.ruta_registro().write_text(f"{inicio}{anterior}\nTraceback\n  línea\nLoginFailure: token\n", encoding="utf-8")
            normal, caida = self.puente().registro()["detalle"]
            self.assertTrue(normal["tecnico"])
            self.assertEqual((caida["nivel"], caida["tecnico"], caida["claro"]), ("ERROR", False, "Traceback\n  línea\nLoginFailure: token"))
        web = (ventana.PAGINA.parent / "app.js").read_text(encoding="utf-8")
        self.assertIn('"": m => !m.tecnico, tecnico: () => true', web)
        self.assertIn("tecnico ? m.texto : m.claro", web)

    def test_el_registro_se_entiende_y_no_esconde_ningun_problema(self):
        for nivel, texto, claro, tecnico in (
            ("INFO", "Bot conectado: Bot#1", "Conectado a Discord como Bot#1", False),
            ("INFO", "Consulta completada: act", "Respuesta a !act enviada", False),
            ("INFO", "Fidelity completado en 1.45 segundos", None, True),
            ("WARNING", "PyNaCl is not installed, voice will NOT be supported", None, True),
            ("WARNING", "BLS ICS no disponible: HTTP 403. Consultando calendario oficial HTML.", None, True),
            ("WARNING", "Calendario BLS incompleto: TimeoutError", None, False),
            ("WARNING", "otro aviso: PyNaCl is not installed, voice will NOT be supported", None, False),
            ("ERROR", "Error en Fidelity\nTraceback", None, False),
            ("ERROR", "Attempting a reconnect in 2.50s\nTraceback", "Se ha perdido la conexión con Discord. El bot lo reintenta solo\nTraceback", False),
            ("CRITICAL", "algo desconocido", None, False),
        ):
            with self.subTest(texto=texto):
                dato = puente.aclarar({"hora": "", "nivel": nivel, "texto": texto})
                self.assertEqual((dato["claro"], dato["tecnico"], dato["texto"]), (claro or texto, tecnico, texto))
                self.assertEqual(dato["nivel"], "INFO" if nivel == "WARNING" and tecnico else nivel)

    def test_claude_solo_anima_lo_que_ocurre_con_la_ventana_abierta(self):
        accion = SimpleNamespace(agente="principal", categoria="Leer", error=False)
        actividad = SimpleNamespace(sesion=None, resumen=lambda: {"estado": "trabajando"})

        def actualizar():
            actividad.sesion = "una"
            return [SimpleNamespace(fase="inicio", accion=accion)] * 90
        actividad.actualizar = actualizar
        pagina = self.puente(actividad=actividad)
        self.assertEqual(pagina.claude(), {"estado": "trabajando", "novedades": []})
        self.assertEqual(len(pagina.claude()["novedades"]), 40)
        actividad.sesion = "otra"  # Al cambiar de conversación, lo antiguo tampoco se anima.
        self.assertEqual(pagina.claude()["novedades"], [])

    def test_vigila_el_apagado_aunque_nadie_mire_la_ventana(self):
        pagina = self.puente("apagando")
        respuestas = iter([PermissionError("ocupado"), "apagando", "apagado"])

        def consultar():
            respuesta = next(respuestas)
            if isinstance(respuesta, Exception):
                raise respuesta
            if respuesta == "apagado":
                pagina._detener()
            return respuesta
        self.control.consultar = consultar
        pagina._vigilar(cada=0.01)
        self.assertEqual(pagina._estado, "apagado")

    def test_el_registro_no_dice_que_sigue_en_marcha_si_esta_apagado(self):
        proceso.tomar_turno().close()  # Un corte de luz: nadie anota el final.
        pagina = self.puente("encendido")
        encendido = pagina.registro()
        self.assertIsNone(encendido["encendidos"][0]["final"])
        self.control.estado = "apagado"
        apagado = pagina.registro(encendido["huella"])["encendidos"][0]
        self.assertEqual((apagado["final"], apagado["fin"], apagado["eventos"][-1]["evento"]), ("cierre", None, "cierre"))

    def test_las_respuestas_sin_dueno_no_se_acumulan(self):
        pendientes = ventana._Pendientes()
        pendientes["a"], pendientes["b"] = None, len
        self.assertEqual(pendientes, {"b": len})

    def test_la_pagina_solo_puede_pedir_lo_previsto(self):
        publicos = {nombre for nombre in dir(ventana.PuenteVentana) if not nombre.startswith("_")}
        self.assertEqual(publicos, set(ventana.PETICIONES))
        web = (ventana.PAGINA.parent / "app.js").read_text(encoding="utf-8")
        botones = re.search(r"for \(const \[boton, accion\] of (\[\[.*?\]\])\)", web)[1]
        pedidas = set(re.findall(r"api\(\)\.(\w+)", web)) | {accion for _, accion in json.loads(botones)}
        self.assertEqual(pedidas, publicos)

    def test_ignora_peticiones_que_la_aplicacion_no_hace(self):
        pagina = self.puente("apagando")  # En este estado el botón no hace nada.
        for accion in (None, "", "borrar", ["encender"], {"a": 1}):
            pagina.pulsar(accion)
        self.control.encender.assert_not_called()
        self.control.apagar.assert_not_called()
        marco = ventana.PuenteVentana(control=self.control)
        marco._ventana = SimpleNamespace(native=SimpleNamespace(WindowState="Normal", BeginInvoke=Mock()))
        for zona in (None, 17, "centro", ["n"], {}):
            marco.estirar(zona)
        marco._ventana.native.BeginInvoke.assert_not_called()

    def test_solo_estira_mientras_el_raton_sigue_pulsado(self):
        marco = ventana.PuenteVentana(control=SimpleNamespace())
        marco._ventana, marco._en_su_hilo = MagicMock(), lambda tarea: tarea()
        for cambiados, pulsado, veces in ((0, 1, 1), (0, None, 0), (1, 2, 1), (1, 1, 0)):
            with self.subTest(cambiados=cambiados, pulsado=pulsado), patch.object(ventana, "ctypes") as falso, patch.object(ventana, "wintypes") as tipos:
                tipos.POINT.return_value = SimpleNamespace(x=5, y=7)
                usuario = falso.windll.user32
                usuario.GetSystemMetrics.return_value = cambiados
                usuario.GetAsyncKeyState.side_effect = lambda boton: -32768 if boton == pulsado else 0
                marco.estirar("e")
                self.assertEqual(usuario.PostMessageW.call_count, veces)
                if veces:
                    self.assertEqual(usuario.PostMessageW.call_args.args[1:], (0xA1, 11, 7 << 16 | 5))

    def test_sabe_como_esta_la_ventana_aunque_la_cambie_windows(self):
        marco = ventana.PuenteVentana(control=SimpleNamespace())
        for estado, completa, esperado in (
            ("Normal", False, "normal"), ("Maximized", False, "maximizada"), ("Maximized", True, "completa"), ("Normal", True, "normal"),
        ):
            marco._ventana, marco._completa = SimpleNamespace(native=SimpleNamespace(WindowState=estado)), completa
            self.assertEqual(marco.modo(), esperado)

    def test_el_registro_solo_viaja_si_cambia_y_solo_su_final(self):
        pagina = self.puente()
        primero = pagina.registro()
        self.assertIsNone(pagina.registro(primero["huella"]))
        proceso.anotar_evento("encendido")
        self.assertEqual(pagina.registro(primero["huella"])["total"], 1)
        lineas = "".join(f"2027-01-01 10:00:00,000 | INFO | Mensaje {n}\n" for n in range(200))
        proceso.ruta_registro().write_text(lineas, encoding="utf-8")
        with patch.object(puente, "MAX_DETALLE", 500):
            detalle = puente.leer_detalle()
        self.assertLess(len(detalle), 15)
        self.assertEqual({mensaje["nivel"] for mensaje in detalle}, {"INFO"})  # Ninguna línea cortada.
        self.assertEqual(detalle[-1]["texto"], "Mensaje 199")


class _Suceso(list):
    """Como los sucesos de .NET: se apuntan funciones y se llaman todas."""

    def __iadd__(self, funcion):
        self.append(funcion)
        return self

    def __call__(self, *argumentos):
        for funcion in self:
            funcion(None, *argumentos)


class PruebasProteccion(TestCase):
    """La ventana nunca se abre sin sus protecciones."""

    def abrir(self, **estropear):
        self.motor = SimpleNamespace(
            NavigationStarting=_Suceso(), FrameNavigationStarting=_Suceso(), PermissionRequested=_Suceso(),
            Settings=SimpleNamespace(), Navigate=Mock(), **estropear,
        )
        self.vista = SimpleNamespace(CoreWebView2=self.motor, AllowExternalDrop=True, CoreWebView2InitializationCompleted=_Suceso())
        navegador = SimpleNamespace(webview=self.vista, load_url=Mock())
        nativa = SimpleNamespace(browser=navegador, Close=Mock(), ResizeEnd=_Suceso())
        sucesos = SimpleNamespace(**{nombre: _Suceso() for nombre in ("before_show", "minimized", "restored", "maximized", "closed")})
        falsa = SimpleNamespace(native=nativa, events=sucesos, expose=Mock())
        modulo = SimpleNamespace(settings={}, create_window=Mock(return_value=falsa))
        marco = ventana.PuenteVentana(control=SimpleNamespace())
        marco._limites, marco._en_su_hilo = Mock(), lambda tarea: tarea()
        with patch.dict(sys.modules, webview=modulo):
            ventana.crear(marco)
        for funcion in sucesos.before_show:
            funcion()
        return marco, falsa, modulo

    def test_solo_muestra_nuestra_pagina_y_sin_nada_de_mas(self):
        marco, falsa, modulo = self.abrir()
        direccion = ventana.PAGINA.as_uri()
        self.assertEqual(modulo.settings, {"ALLOW_FILE_URLS": False, "OPEN_EXTERNAL_LINKS_IN_BROWSER": False})
        self.assertNotIn("js_api", modulo.create_window.call_args.kwargs)
        self.assertEqual([funcion.__name__ for funcion in falsa.expose.call_args.args], list(ventana.PETICIONES))
        self.motor.Navigate.assert_not_called()
        self.vista.CoreWebView2InitializationCompleted(SimpleNamespace(IsSuccess=True))
        self.motor.Navigate.assert_called_once_with(direccion)
        self.assertIsNone(falsa.native.browser.load_url("https://example.com"))
        self.assertFalse(self.vista.AllowExternalDrop)
        self.assertEqual([nombre for nombre, valor in vars(self.motor.Settings).items() if valor], ["IsNonClientRegionSupportEnabled"])
        self.assertLessEqual(
            {"AreDevToolsEnabled", "AreDefaultContextMenusEnabled", "AreBrowserAcceleratorKeysEnabled", "IsPasswordAutosaveEnabled"},
            set(vars(self.motor.Settings)),
        )
        for suceso in (self.motor.NavigationStarting, self.motor.FrameNavigationStarting):
            for uri, cancelada in ((direccion, False), ("file:///C:/otra.html", True), ("https://example.com", True), (direccion + "?x", True)):
                navegacion = SimpleNamespace(Uri=uri, Cancel=False)
                suceso(navegacion)
                self.assertEqual(navegacion.Cancel, cancelada, uri)
        self.assertEqual(len(self.motor.PermissionRequested), 1)
        self.assertIsNone(marco._fallo)

    def test_si_algo_falla_al_protegerla_se_cierra(self):
        marco, falsa, _ = self.abrir()
        self.vista.CoreWebView2InitializationCompleted(
            SimpleNamespace(IsSuccess=False, InitializationException=SimpleNamespace(Message="sin WebView2")))
        self.assertEqual(str(marco._fallo), "sin WebView2")
        falsa.native.Close.assert_called_once_with()
        self.motor.Navigate.assert_not_called()

        marco, falsa, _ = self.abrir()
        del self.motor.Settings
        self.vista.CoreWebView2InitializationCompleted(SimpleNamespace(IsSuccess=True))
        self.assertIsInstance(marco._fallo, AttributeError)
        falsa.native.Close.assert_called_once_with()
        self.motor.Navigate.assert_not_called()

        with patch.object(ventana, "_proteger", side_effect=RuntimeError("primero")):
            marco, falsa, _ = self.abrir()
        falsa.native.Close.assert_called_once_with()
        marco._abandonar(RuntimeError("después"))
        self.assertEqual(str(marco._fallo), "primero")


class PruebasPagina(TestCase):
    """La página y Python deben usar los mismos nombres, y nada puede venir de internet."""

    @classmethod
    def setUpClass(cls):
        cls.web = {archivo.name: archivo.read_text(encoding="utf-8") for archivo in ventana.PAGINA.parent.iterdir()}
        cls.codigo = cls.web["app.js"] + cls.web["claude.js"]

    def test_cada_elemento_que_busca_el_codigo_existe(self):
        existentes = set(re.findall(r'id="([^"]+)"', self.web["index.html"]))
        self.assertGreater(len(existentes), 30)
        self.assertLessEqual(set(re.findall(r'\$\("([^"]+)"\)', self.codigo)), existentes)
        for icono in (*CATEGORIAS, "tu", "orquestador", "claude", "respuesta"):
            self.assertIn(f"i-{icono}", existentes)

    def test_usa_los_mismos_nombres_que_python(self):
        self.assertIn("const CATEGORIAS = " + json.dumps(list(CATEGORIAS), ensure_ascii=False), self.web["claude.js"])
        for estado in ("trabajando", "pensando", "esperando", "reposo", "sin registros"):
            self.assertIn(f'"{estado}": ', self.web["claude.js"])
        for evento in ("encendido", "conectado", "desconectado", *proceso.FINALES):
            self.assertRegex(self.web["app.js"], rf"\b{evento}: \"")
        self.assertEqual(set(re.findall(r'data-zona="(\w+)"', self.web["index.html"])), set(ventana.ZONAS))
        for modo in ("maximizada", "completa", "normal"):
            self.assertIn(modo, self.codigo + self.web["estilo.css"])
        self.assertIn(f"<h2>{fidelity_nav.NOMBRE}</h2>", self.web["index.html"])
        for dato in ("valor", "fecha", "fuente", "diaria", "aviso"):
            self.assertRegex(self.web["app.js"], rf"\bfondo\??\.{dato}\b")

    def test_las_marcas_de_estado_no_heredan_el_estilo_de_otra_pestana(self):
        # «Respuesta» se deformaba porque su marca se llamaba igual que la lista del Registro.
        cajas = set(re.findall(r'class="([^"]+)"', self.web["index.html"]))
        cajas = {clase for clases in cajas for clase in clases.split()}
        marcas = set(re.findall(r'classList\.toggle\("(\w+)"', self.web["claude.js"]))
        self.assertIn("entregada", marcas)
        self.assertEqual(marcas & cajas, set())

    def test_no_carga_nada_de_internet_ni_interpreta_textos_como_codigo(self):
        politica = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', self.web["index.html"])[1]
        self.assertEqual(politica.split("; "), [
            "default-src 'none'", "script-src 'self' file:", "style-src 'self' file:", "base-uri 'none'", "form-action 'none'",
        ])
        self.assertNotRegex(self.web["index.html"], r"<script(?! src=)|<style|\son\w+=")
        for nombre, contenido in self.web.items():
            with self.subTest(archivo=nombre):
                self.assertEqual(set(re.findall(r"https?://[^\"' )]+", contenido)) - {"http://www.w3.org/2000/svg"}, set())
                self.assertNotRegex(contenido, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(")

    def test_el_lanzador_y_el_icono_existen(self):
        lanzador = (proceso.RAIZ / "WorldMarketAI.cmd").read_text(encoding="ascii")
        self.assertIn("-m app.ventana", lanzador)
        self.assertEqual(ventana.ICONO.read_bytes()[:4], b"\0\0\1\0")


class PruebasBot(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict("os.environ", {"DISCORD_TOKEN": "x", "OWNER_ID": "42"}), patch("dotenv.load_dotenv", return_value=False):
            cls.main = importlib.import_module("main")

    async def test_solo_se_cierra_si_se_lo_piden_y_avisa_del_analisis_cancelado(self):
        mensaje = SimpleNamespace(edit=AsyncMock())
        with patch.object(self.main.bot, "close", AsyncMock()) as cerrar, patch.object(self.main, "mensaje_en_curso", mensaje):
            for pedida, veces in ((False, 0), (True, 1)):
                with patch.object(proceso, "parada_pedida", return_value=pedida):
                    await self.main.vigilar_apagado.coro()
                self.assertEqual((cerrar.await_count, mensaje.edit.await_count), (veces, veces))
            mensaje.edit.side_effect = OSError
            with patch.object(proceso, "parada_pedida", return_value=True):
                await self.main.vigilar_apagado.coro()
            self.assertEqual(cerrar.await_count, 2)

    async def test_un_fallo_al_actualizar_las_bolsas_no_detiene_la_vigilancia(self):
        mercado = SimpleNamespace(actualizar=AsyncMock(side_effect=OSError))
        with patch.object(self.main, "mercado", mercado), patch.object(self.main.bot, "is_ready", return_value=True):
            with self.assertLogs(self.main.logger, "WARNING"):
                await self.main.vigilar_bolsas.coro()
        with patch.object(self.main, "mercado", mercado), patch.object(self.main.bot, "is_ready", return_value=False):
            await self.main.vigilar_bolsas.coro()
        mercado.actualizar.assert_awaited_once()

    def test_el_bot_funciona_dentro_de_su_turno(self):
        # Sin el `with`, el historial no sabría cómo termina cada encendido.
        codigo = (proceso.RAIZ / "main.py").read_text(encoding="utf-8")
        self.assertRegex(codigo, r"with turno:\s+bot\.run\(")

    async def test_al_arrancar_pone_en_marcha_las_dos_tareas(self):
        with patch.object(self.main.vigilar_apagado, "start") as apagado, patch.object(self.main.vigilar_bolsas, "start") as bolsas:
            await self.main.bot.setup_hook()
        apagado.assert_called_once_with()
        bolsas.assert_called_once_with()

    async def test_la_ventana_sabe_si_el_bot_esta_conectado(self):
        with TemporaryDirectory() as carpeta, patch.object(proceso, "CARPETA", Path(carpeta)), \
                patch.object(type(self.main.bot), "user", new_callable=PropertyMock, return_value="Bot#1"), \
                patch.object(self.main.mercado, "perfil", "de la conexión anterior"):
            for evento, conectado in (("on_ready", True), ("on_disconnect", False), ("on_resumed", True)):
                self.main.mercado.perfil = "de antes del corte"
                await getattr(self.main, evento)()
                self.assertEqual(self.main.mercado.perfil is None, conectado, evento)
                self.assertIs(proceso.leer_estado()["conectado"], conectado, evento)
                self.assertEqual(proceso.leer_estado()["pid"], os.getpid())

    def arrancar(self, carpeta, **entorno):
        """Ejecuta el main.py verdadero con sus archivos de control en una carpeta temporal."""
        guion = (
            "import runpy, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from app import proceso; "
            "proceso.CARPETA = Path(sys.argv[2]); runpy.run_path(sys.argv[1] + '/main.py', run_name='__main__')"
        )
        return subprocess.run(
            [sys.executable, "-c", guion, str(proceso.RAIZ), carpeta], capture_output=True, text=True, encoding="utf-8", timeout=60,
            env={**os.environ, "PYTHON_DOTENV_DISABLED": "1", "PYTHONUTF8": "1", "DISCORD_TOKEN": "", "OWNER_ID": "", **entorno},
        )

    def test_sin_configurar_lo_explica_y_no_ocupa_el_turno(self):
        with TemporaryDirectory() as carpeta:
            resultado = self.arrancar(carpeta)
            self.assertEqual(resultado.returncode, 1)
            self.assertIn("Configura DISCORD_TOKEN", resultado.stderr)
            self.assertEqual(list(Path(carpeta).iterdir()), [])

    def test_un_segundo_bot_no_llega_a_conectarse(self):
        with TemporaryDirectory() as carpeta, patch.object(proceso, "CARPETA", Path(carpeta)), proceso.tomar_turno():
            resultado = self.arrancar(carpeta, DISCORD_TOKEN="token-de-prueba", OWNER_ID="42")
        self.assertEqual(resultado.returncode, 1)
        self.assertIn(proceso.YA_ENCENDIDO, resultado.stderr)
