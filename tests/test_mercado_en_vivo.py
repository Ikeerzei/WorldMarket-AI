"""Estado OPEN o CLOSED de las bolsas y su actualización en Discord."""

import asyncio
import threading
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import discord

from database import live_reports, storage
from services.calendar_data import consultar_bolsas
from ui import mercado_en_vivo
from ui.mercado_en_vivo import CAMPO, MercadoEnVivo, describir_bolsas, describir_perfil


def madrid(texto):
    return datetime.fromisoformat(texto).replace(tzinfo=ZoneInfo("Europe/Madrid"))


def bolsas(abierta, hasta="2027-01-04T15:30"):
    return [{"nombre": "Nueva York", "abierta": abierta, "hasta": madrid(hasta)}]


class PruebasHorario(TestCase):
    def test_sigue_el_horario_los_festivos_y_los_fines_de_semana(self):
        for momento, nueva_york, amsterdam in (
            ("2026-12-30T15:29", "CLOSED · hasta mié 30 dic, 15:30", "OPEN · hasta mié 30 dic, 17:30"),
            ("2026-12-30T15:30", "OPEN · hasta mié 30 dic, 22:00", "OPEN · hasta mié 30 dic, 17:30"),
            ("2026-12-30T22:00", "CLOSED · hasta jue 31 dic, 15:30", "CLOSED · hasta jue 31 dic, 09:00"),
            # Nochevieja: Ámsterdam cierra a las 14:05. Año Nuevo y fin de semana, todo cerrado.
            ("2026-12-31T14:04", "CLOSED · hasta jue 31 dic, 15:30", "OPEN · hasta jue 31 dic, 14:05"),
            ("2026-12-31T14:05", "CLOSED · hasta jue 31 dic, 15:30", "CLOSED · hasta lun 4 ene, 09:00"),
            ("2027-01-02T12:00", "CLOSED · hasta lun 4 ene, 15:30", "CLOSED · hasta lun 4 ene, 09:00"),
            # Dos semanas de marzo en las que Nueva York ya ha cambiado la hora y Europa no.
            ("2027-03-16T14:30", "OPEN · hasta mar 16 mar, 21:00", "OPEN · hasta mar 16 mar, 17:30"),
        ):
            with self.subTest(momento=momento):
                lineas = describir_bolsas(consultar_bolsas(madrid(momento))).split("\n")
                for linea, nombre, esperado in zip(lineas, ("Nueva York", "Ámsterdam"), (nueva_york, amsterdam), strict=True):
                    estado, hasta = esperado.split(" · ")
                    marca = "🟢" if estado == "OPEN" else "🔴"
                    self.assertEqual(linea, f"{marca} **{estado}** · {nombre} · {hasta}")

    def test_el_perfil_resume_ambas_bolsas(self):
        self.assertEqual(
            describir_perfil(consultar_bolsas(madrid("2026-12-31T15:30"))), "🟢 Nueva York OPEN · 🔴 Ámsterdam CLOSED",
        )


class PruebasEnVivo(IsolatedAsyncioTestCase):
    def setUp(self):
        carpeta = TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        for nombre, valor in (("CARPETA_DATOS", Path(carpeta.name)), ("RUTA_DB", Path(carpeta.name) / "t.db")):
            parche = patch.object(storage, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        self.abierta = False
        parche = patch.object(mercado_en_vivo, "consultar_bolsas", side_effect=lambda: bolsas(self.abierta))
        self.consulta = parche.start()
        self.addCleanup(parche.stop)
        self.editar = AsyncMock()
        self.editados = []

    def crear(self):
        def canal(numero):
            return SimpleNamespace(get_partial_message=lambda mensaje: self.editados.append((numero, mensaje)) or SimpleNamespace(edit=self.editar))
        self.bot = SimpleNamespace(change_presence=AsyncMock(), get_partial_messageable=canal)
        return MercadoEnVivo(self.bot)

    async def publicar(self, vivo, comando="act", mensaje=2):
        tarjetas = [discord.Embed(title="Fondo").add_field(name="Evolución", value="x"), discord.Embed(title="IA")]
        await vivo.anadir(tarjetas)
        await vivo.seguir(comando, SimpleNamespace(id=mensaje, channel=SimpleNamespace(id=1)), tarjetas)
        return tarjetas

    async def test_el_informe_lleva_el_estado_antes_que_el_resto_de_apartados(self):
        tarjetas = await self.publicar(self.crear())
        self.assertEqual([campo.name for campo in tarjetas[0].fields], [CAMPO, "Evolución"])
        self.assertIn("🔴 **CLOSED**", tarjetas[0].fields[0].value)

    async def test_edita_el_informe_y_el_perfil_solo_cuando_cambia_el_estado(self):
        vivo = self.crear()
        await self.publicar(vivo)
        await vivo.actualizar()
        await vivo.actualizar()
        self.editar.assert_not_awaited()
        self.assertEqual(self.bot.change_presence.await_count, 1)
        self.abierta = True
        await vivo.actualizar()
        await vivo.actualizar()
        self.editar.assert_awaited_once()
        self.assertEqual(self.editados, [(1, 2)])
        nuevas = self.editar.await_args.kwargs["embeds"]
        self.assertEqual([tarjeta.title for tarjeta in nuevas], ["Fondo", "IA"])
        self.assertIn("🟢 **OPEN**", nuevas[0].fields[0].value)
        self.assertEqual(nuevas[0].fields[1].value, "x")
        self.assertEqual(self.bot.change_presence.await_args.kwargs["activity"].name, "🟢 Nueva York OPEN")

    async def test_tras_reiniciar_pone_al_dia_el_ultimo_informe_de_cada_comando(self):
        vivo = self.crear()
        await self.publicar(vivo, mensaje=2)
        await self.publicar(vivo, mensaje=3)
        await self.publicar(vivo, "intact", mensaje=4)
        self.abierta = True
        await self.crear().actualizar()
        self.assertEqual(self.editados, [(1, 3), (1, 4)])

    async def test_reintenta_si_falla_discord_y_olvida_un_mensaje_borrado(self):
        vivo = self.crear()
        await self.publicar(vivo)
        self.abierta = True
        respuesta = SimpleNamespace(status=500, reason="")
        self.editar.side_effect = discord.HTTPException(respuesta, "")
        with self.assertLogs(mercado_en_vivo.logger, "WARNING"):
            await vivo.actualizar()
        self.editar.side_effect = discord.NotFound(SimpleNamespace(status=404, reason=""), "")
        await vivo.actualizar()
        self.assertEqual(self.editar.await_count, 2)
        await vivo.actualizar()
        self.assertEqual(self.editar.await_count, 2)
        self.assertEqual(live_reports.leer_informes_en_vivo(), {})

    async def test_olvidar_un_mensaje_borrado_no_olvida_el_informe_nuevo(self):
        vivo = self.crear()
        await self.publicar(vivo, mensaje=2)
        self.abierta = True

        async def llega_otro_y_falla(**_):
            await self.publicar(vivo, mensaje=3)
            raise discord.NotFound(SimpleNamespace(status=404, reason=""), "")
        self.editar.side_effect = llega_otro_y_falla
        await vivo.actualizar()
        self.assertEqual(vivo.informes["act"]["mensaje"], 3)
        self.assertEqual(live_reports.leer_informes_en_vivo()["act"]["mensaje"], 3)

    async def test_sin_permiso_para_editar_no_reintenta_sin_fin(self):
        vivo = self.crear()
        await self.publicar(vivo)
        self.abierta = True
        self.editar.side_effect = discord.Forbidden(SimpleNamespace(status=403, reason=""), "")
        await vivo.actualizar()
        await vivo.actualizar()
        self.assertEqual(self.editar.await_count, 1)

    async def test_un_informe_nuevo_durante_la_edicion_no_se_pierde(self):
        vivo = self.crear()
        await self.publicar(vivo, mensaje=2)
        self.abierta = True

        async def llega_otro(**_):
            await self.publicar(vivo, mensaje=3)
        self.editar.side_effect = llega_otro
        await vivo.actualizar()
        self.assertEqual(vivo.informes["act"]["mensaje"], 3)
        self.assertEqual(live_reports.leer_informes_en_vivo()["act"]["mensaje"], 3)

    async def test_memoria_y_base_de_datos_guardan_el_mismo_informe(self):
        """El guardado del informe antiguo es lento y el nuevo llega mientras tanto."""
        vivo = self.crear()
        await self.publicar(vivo, mensaje=2)
        self.abierta = True
        guardar = live_reports.guardar_informe_en_vivo
        nuevo = []

        def guardar_despacio(comando, informe):
            if informe["mensaje"] == 2:
                bucle.call_soon_threadsafe(lambda: nuevo.append(asyncio.ensure_future(self.publicar(vivo, mensaje=3))))
                time.sleep(0.2)
            guardar(comando, informe)

        bucle = asyncio.get_running_loop()
        with patch.object(mercado_en_vivo, "guardar_informe_en_vivo", side_effect=guardar_despacio):
            await vivo.actualizar()
            await nuevo[0]
        self.assertEqual(vivo.informes["act"]["mensaje"], 3)
        self.assertEqual(live_reports.leer_informes_en_vivo()["act"]["mensaje"], 3)

    async def test_cargar_lo_guardado_no_borra_un_informe_recien_enviado(self):
        """Al arrancar, un comando puede llegar mientras aún se lee la base de datos."""
        vivo = self.crear()
        lecturas = [threading.Event(), threading.Event()]
        turnos = iter(lecturas)

        def leer_despacio():
            next(turnos).wait(5)
            return {}

        with patch.object(mercado_en_vivo, "leer_informes_en_vivo", side_effect=leer_despacio):
            carga = asyncio.create_task(vivo._cargar())
            await asyncio.sleep(0.05)
            envio = asyncio.create_task(self.publicar(vivo, mensaje=3))
            await asyncio.sleep(0.05)
            lecturas[1].set()
            await envio
            lecturas[0].set()
            await carga
        self.assertEqual(vivo.informes["act"]["mensaje"], 3)

    async def test_sin_calendario_el_informe_se_envia_igualmente(self):
        self.consulta.side_effect = RuntimeError
        with self.assertLogs(mercado_en_vivo.logger, "ERROR"):
            tarjetas = await self.publicar(self.crear())
        self.assertEqual([campo.name for campo in tarjetas[0].fields], ["Evolución"])
