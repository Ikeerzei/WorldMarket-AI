"""Encendido y apagado del bot: turno único, estado, fallos y parada ordenada."""

import importlib
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

from app import proceso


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

    @unittest.skipUnless(os.name == "nt", "pythonw.exe solo existe en Windows")
    def test_el_bot_usa_el_python_que_puede_escribir_el_registro(self):
        with patch.object(sys, "executable", r"C:\x\.venv\Scripts\pythonw.exe"):
            self.assertEqual(proceso._orden_bot(), [r"C:\x\.venv\Scripts\python.exe", str(proceso.RAIZ / "main.py")])


class PruebasVentana(TestCase):
    def ventana(self):
        try:
            importlib.import_module("tkinter")
        except ImportError as error:
            self.skipTest(f"Este equipo no puede abrir ventanas: {error}")
        return importlib.import_module("app.ventana")  # Cualquier otro fallo al importar es un error nuestro.

    def test_el_boton_hace_lo_que_dice(self):
        ventana = self.ventana()
        for estado, (*_, texto, color) in ventana.VISTAS.items():
            if color is None:
                continue
            with self.subTest(estado=estado):
                control = SimpleNamespace(encender=Mock(), apagar=Mock())
                ventana.Ventana.pulsar(SimpleNamespace(estado=estado, control=control, pintar=Mock()))
                self.assertEqual(control.apagar.called, texto == "Apagar")
                self.assertEqual(control.encender.called, texto != "Apagar")

    def test_todos_los_estados_tienen_su_vista(self):
        ventana = self.ventana()
        self.assertEqual(set(ventana.VISTAS), {"apagado", "encendiendo", "conectando", "encendido", "apagando", "fallo"})
        self.assertRegex(ventana.detalle_encendido({"desde": "2026-01-02T09:05:00+01:00"}), r"desde el 02/01 a las \d\d:05")
        self.assertEqual(ventana.detalle_encendido({}), "Conectado a Discord.")

    def test_el_lanzador_y_el_icono_existen(self):
        lanzador = (proceso.RAIZ / "WorldMarketAI.cmd").read_text(encoding="ascii")
        self.assertIn("-m app.ventana", lanzador)
        self.assertEqual((proceso.RAIZ / "app" / "icono.ico").read_bytes()[:4], b"\0\0\1\0")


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
