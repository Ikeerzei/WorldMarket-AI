
import os
import asyncio
import logging

import discord
from ui.embed_utils import enviar_informe
from discord.ext import commands
from dotenv import load_dotenv

from services.report_service import generar_informe
from database.daily_radar import obtener_radar_diario

from ui.help_embed import crear_paginas_ayuda
from ui.report_embed import crear_embed
from ui.radar_embed import crear_radar_embed


# CONFIGURACIÓN GENERAL

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID") or "0")


# REGISTROS DEL PROGRAMA

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("WorldMarketAI")


# CONFIGURACIÓN DE DISCORD

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix="!",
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

            embed = diseno(informe)

            await enviar_informe(
                ctx,
                mensaje,
                embed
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
        "Informe del MSCI World con el último valor liquidativo del fondo, la evolución "
        "del ETF de referencia, rentabilidades, contexto económico, noticias, "
        "perspectivas y valoración del momento de entrada según la evidencia disponible."
    ),
    extras={"titulo_ayuda": "🌍 MSCI World"}
)
async def actualizar(ctx):

    await ejecutar_consulta(
        ctx,
        generar_informe,
        crear_embed,
        (
            "🌍 **Analizando el MSCI World...**\n"
            "Consultando mercados y fuentes financieras."
        )
    )


# COMANDO ACTIVO INTERESANTE

@bot.command(
    name="intact",
    brief=(
        "Radar diario de oportunidades de inversión con información financiera, "
        "rentabilidad histórica, riesgos y valoración cuando hay datos suficientes."
    ),
    extras={"titulo_ayuda": "🎯 Radar de oportunidades"}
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
    brief="Lista los comandos disponibles y explica para qué sirve cada uno.",
    extras={"titulo_ayuda": "❔ Centro de ayuda"}
)
async def mostrar_ayuda(ctx):
    if not es_propietario(ctx):
        return

    paginas = crear_paginas_ayuda(ctx.bot, ctx.prefix)
    if ctx.guild is None:
        for pagina in paginas:
            await ctx.send(embed=pagina)
        return

    try:
        for pagina in paginas:
            await ctx.author.send(embed=pagina)
    except discord.Forbidden:
        await ctx.send("No he podido enviarte el mensaje directo.")


# INICIAR WORLDMARKET AI

if __name__ == "__main__":

    if not TOKEN or OWNER_ID <= 0:

        raise SystemExit(
            "Configura DISCORD_TOKEN y OWNER_ID "
            "en el archivo .env"
        )

    bot.run(TOKEN)
