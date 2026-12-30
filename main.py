import os
import asyncio
import logging

import aiohttp
import discord
from ui.embed_utils import enviar_informe
from discord.ext import commands
from discord.utils import MISSING
from dotenv import load_dotenv

from services.report_service import generar_informe
from database.daily_radar import obtener_radar_diario

from ui.help_embed import crear_paginas_ayuda
from ui.report_embed import crear_informe_mercado
from ui.radar_embed import crear_radar_embed


# CONFIGURACIÓN GENERAL

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")


def leer_owner_id(valor):
    if valor is None or not valor.strip():
        return 0
    valor = valor.strip()
    if not valor.isascii() or not valor.isdecimal() or int(valor) <= 0:
        raise SystemExit("OWNER_ID debe ser un ID numerico positivo de Discord.")
    return int(valor)


OWNER_ID = leer_owner_id(os.getenv("OWNER_ID"))


# REGISTROS DEL PROGRAMA

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("WorldMarketAI")


# CONFIGURACIÓN DE DISCORD

intents = discord.Intents.default()
intents.message_content = True

class _CaseInsensitiveGroup(commands.Group):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("case_insensitive", True)
        super().__init__(*args, **kwargs)

    def group(self, name=MISSING, cls=MISSING, *args, **kwargs):
        if cls is MISSING:
            cls = _CaseInsensitiveGroup
        return super().group(name=name, cls=cls, *args, **kwargs)


class _CaseInsensitiveBot(commands.Bot):
    def group(self, name=MISSING, cls=MISSING, *args, **kwargs):
        if cls is MISSING:
            cls = _CaseInsensitiveGroup
        return super().group(name=name, cls=cls, *args, **kwargs)


bot = _CaseInsensitiveBot(
    command_prefix="!",
    case_insensitive=True,
    intents=intents,
    help_command=None,
    allowed_mentions=discord.AllowedMentions.none()
)


# CONTROL DE CONSULTAS SIMULTÁNEAS

bloqueo_analisis = asyncio.Lock()


def es_propietario(ctx):
    return ctx.author.id == OWNER_ID


# CONEXIÓN DEL BOT

@bot.event
async def on_ready():
    logger.info("Bot conectado: %s", bot.user)

    await bot.change_presence(
        status=discord.Status.online,
        activity=discord.Game(
            name="!act: MSCI World | !intact: Radar de inversión"
        )
    )


# SISTEMA GENERAL DE CONSULTAS

async def ejecutar_consulta(
    ctx,
    funcion,
    diseno,
    mensaje_inicial
):
    # ACCESO EXCLUSIVO DEL PROPIETARIO

    if not es_propietario(ctx):
        return

    if bloqueo_analisis.locked():
        await ctx.send(
            "⏳ Ya hay un análisis en curso."
        )

        return

    async with bloqueo_analisis:
        mensaje = await ctx.send(
            mensaje_inicial
        )

        try:
            async with ctx.typing():
                informe = await asyncio.to_thread(
                    funcion
                )

            presentacion = diseno(informe)

            await enviar_informe(
                ctx,
                mensaje,
                presentacion
            )

            logger.info(
                "Consulta completada: %s",
                ctx.command
            )

        except Exception:
            logger.exception(
                "Error durante la consulta"
            )

            await mensaje.edit(
                content=(
                    "⚠️ No se ha podido completar el análisis. "
                    "Consulta los registros del programa."
                ),
                embed=None
            )


# COMANDO MSCI WORLD

@bot.command(
    name="act",
    brief=(
        "Consulta cómo evoluciona el MSCI World, las noticias relevantes y sus perspectivas "
        "cuando hay evidencia suficiente."
    ),
    extras={"titulo_ayuda": "Análisis del mercado", "icono_ayuda": "📊"}
)
async def actualizar(ctx):
    await ejecutar_consulta(
        ctx,
        generar_informe,
        crear_informe_mercado,
        (
            "🌍 **Analizando el MSCI World...**\n"
            "Consultando mercados y fuentes financieras."
        )
    )


# COMANDO ACTIVO INTERESANTE

@bot.command(
    name="intact",
    brief=(
        "Revisa el radar diario y, cuando hay un activo destacado, consulta su rentabilidad "
        "histórica, sus riesgos y su valoración."
    ),
    extras={"titulo_ayuda": "Radar de inversiones", "icono_ayuda": "🎯"}
)
async def activo_interesante(ctx):
    await ejecutar_consulta(
        ctx,
        obtener_radar_diario,
        crear_radar_embed,
        (
            "🎯 **Consultando el radar diario...**\n"
            "Buscando el análisis de inversión de hoy."
        )
    )


@bot.command(
    name="ayuda",
    aliases=["help"],
    brief="Explora los comandos disponibles y aprende a utilizarlos.",
    extras={"titulo_ayuda": "Centro de ayuda", "icono_ayuda": "📖"}
)
async def mostrar_ayuda(ctx):
    if not es_propietario(ctx):
        return

    paginas = crear_paginas_ayuda(ctx.bot, ctx.prefix)
    try:
        for pagina in paginas:
            await ctx.send(embed=pagina)
    except (discord.HTTPException, aiohttp.ClientError, OSError):
        logger.warning("No se pudo enviar la ayuda en el canal de origen.")


# INICIAR WORLDMARKET AI

if __name__ == "__main__":
    if not TOKEN or OWNER_ID <= 0:
        raise SystemExit(
            "Configura DISCORD_TOKEN y OWNER_ID "
            "en el archivo .env"
        )

    bot.run(TOKEN)
