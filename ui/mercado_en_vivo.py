"""Estado de las bolsas (OPEN o CLOSED) en los informes y en el perfil del bot.

Cada línea dice hasta cuándo vale. Así, un mensaje que no se ha podido actualizar porque el
bot está apagado sigue siendo cierto.
"""

import asyncio
import logging
from copy import deepcopy

import aiohttp
import discord

from database.live_reports import borrar_informe_en_vivo, guardar_informe_en_vivo, leer_informes_en_vivo
from services.calendar_data import consultar_bolsas
from ui.formato import ZONA_HORARIA, fecha_agenda


CAMPO = "🕒 Bolsas"

logger = logging.getLogger(__name__)


def _estado(bolsa):
    return ("🟢", "OPEN") if bolsa["abierta"] else ("🔴", "CLOSED")


def describir_bolsas(bolsas):
    lineas = []
    for bolsa in bolsas:
        marca, estado = _estado(bolsa)
        hasta = fecha_agenda(bolsa["hasta"].astimezone(ZONA_HORARIA), con_hora=True)
        lineas.append(f"{marca} **{estado}** · {bolsa['nombre']} · hasta {hasta}")
    return "\n".join(lineas)


def describir_perfil(bolsas):
    return " · ".join(f"{_estado(bolsa)[0]} {bolsa['nombre']} {_estado(bolsa)[1]}" for bolsa in bolsas)


def poner_bolsas(tarjeta, texto):
    """Añade o renueva el estado de las bolsas. Devuelve si la tarjeta ha cambiado."""
    for posicion, campo in enumerate(tarjeta.fields):
        if campo.name == CAMPO:
            if campo.value == texto:
                return False
            tarjeta.set_field_at(posicion, name=CAMPO, value=texto, inline=False)
            return True
    tarjeta.insert_field_at(0, name=CAMPO, value=texto, inline=False)
    return True


class MercadoEnVivo:
    """Mantiene al día el perfil del bot y el último informe de cada comando."""

    def __init__(self, bot):
        self.bot = bot
        self.informes = None
        self.perfil = None
        self.guardado = asyncio.Lock()  # Memoria y base de datos cambian juntas.

    async def anadir(self, tarjetas):
        """El informe se envía igualmente si el calendario falla."""
        try:
            bolsas = await asyncio.to_thread(consultar_bolsas)
            poner_bolsas(tarjetas[0], describir_bolsas(bolsas))
        except Exception:
            logger.exception("No se pudo consultar el horario de las bolsas")

    async def seguir(self, comando, mensaje, tarjetas):
        """Desde ahora se actualiza este mensaje y no el anterior del mismo comando."""
        informe = {
            "canal": mensaje.channel.id, "mensaje": mensaje.id, "tarjetas": [tarjeta.to_dict() for tarjeta in tarjetas],
        }
        try:
            await self._cargar()
            async with self.guardado:
                self.informes[comando] = informe
                await asyncio.to_thread(guardar_informe_en_vivo, comando, informe)
        except Exception:
            logger.exception("No se pudo guardar el informe para actualizarlo tras reiniciar")

    async def actualizar(self):
        """Se llama cada pocos segundos: solo escribe en Discord cuando algo ha cambiado."""
        bolsas = await asyncio.to_thread(consultar_bolsas)
        await self._cargar()
        perfil = describir_perfil(bolsas)
        if perfil != self.perfil:
            await self.bot.change_presence(activity=discord.CustomActivity(name=perfil))
            self.perfil = perfil
        texto = describir_bolsas(bolsas)
        for comando, informe in list(self.informes.items()):
            await self._renovar(comando, informe, texto)

    async def _cargar(self):
        if self.informes is None:
            guardados = await asyncio.to_thread(leer_informes_en_vivo)
            if self.informes is None:  # Otra tarea puede haberlos cargado mientras tanto.
                self.informes = guardados

    async def _renovar(self, comando, informe, texto):
        # La copia evita dar por hecho el cambio si Discord falla: from_dict comparte los apartados.
        tarjetas = [discord.Embed.from_dict(tarjeta) for tarjeta in deepcopy(informe["tarjetas"])]
        if not poner_bolsas(tarjetas[0], texto):
            return
        mensaje = self.bot.get_partial_messageable(informe["canal"]).get_partial_message(informe["mensaje"])
        try:
            await mensaje.edit(embeds=tarjetas)
        except (discord.NotFound, discord.Forbidden):
            logger.info("El último informe de !%s ya no se puede editar", comando)
            async with self.guardado:
                if self.informes.get(comando) is informe:
                    del self.informes[comando]
                    await asyncio.to_thread(borrar_informe_en_vivo, comando)
            return
        except (discord.HTTPException, aiohttp.ClientError, OSError) as error:
            logger.warning("Estado de las bolsas sin actualizar, se reintentará: %s", type(error).__name__)
            return
        informe["tarjetas"] = [tarjeta.to_dict() for tarjeta in tarjetas]
        # Durante la edición puede haber llegado un informe nuevo: no lo sustituyas por este.
        async with self.guardado:
            if self.informes.get(comando) is informe:
                await asyncio.to_thread(guardar_informe_en_vivo, comando, informe)
