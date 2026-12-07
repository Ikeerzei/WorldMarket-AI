
import os
import asyncio
import logging

import discord

from discord.ext import commands
from dotenv import load_dotenv

from services.report_service import generar_informe
from database.daily_radar import obtener_radar_diario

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


# CONEXIÓN DEL BOT

@bot.event
async def on_ready():

    logger.info("Bot conectado: %s", bot.user)

    await bot.change_presence(
        status=discord.Status.online,
        activity=discord.Game(
            name="!act | !intact"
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

    if ctx.author.id != OWNER_ID:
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

            if (
                len(embed) > 6000
                or len(embed.fields) > 25
                or any(
                    len(campo.value) > 1024
                    for campo in embed.fields
                )
            ):

                raise ValueError(
                    "El informe supera los límites de Discord"
                )

            await mensaje.edit(
                content=None,
                embed=embed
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

@bot.command(name="act")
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

@bot.command(name="intact")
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


# INICIAR WORLDMARKET AI

if __name__ == "__main__":

    if not TOKEN or OWNER_ID <= 0:

        raise SystemExit(
            "Configura DISCORD_TOKEN y OWNER_ID "
            "en el archivo .env"
        )

    bot.run(TOKEN)
