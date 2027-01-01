import os
import asyncio
import logging

import aiohttp
import discord
from ui.embed_utils import enviar_informe
from discord.ext import commands, tasks
from discord.utils import MISSING
from dotenv import load_dotenv

from app import proceso
from services.report_service import generar_informe_mercado
from database.daily_radar import obtener_radar_diario

from ui.help_embed import crear_paginas_ayuda
from ui.mercado_en_vivo import MercadoEnVivo
from ui.report_embed import crear_informe_mercado
from ui.radar_embed import crear_informe_radar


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

    async def setup_hook(self):
        vigilar_apagado.start()
        vigilar_bolsas.start()


bot = _CaseInsensitiveBot(
    command_prefix="!",
    case_insensitive=True,
    intents=intents,
    help_command=None,
    allowed_mentions=discord.AllowedMentions.none()
)

mercado = MercadoEnVivo(bot)


# CONTROL DE CONSULTAS SIMULTÁNEAS

bloqueo_analisis = asyncio.Lock()

mensaje_en_curso = None


def es_propietario(ctx):
    return ctx.author.id == OWNER_ID


# CONEXIÓN DEL BOT

@bot.event
async def on_ready():
    logger.info("Bot conectado: %s", bot.user)
    proceso.anotar_estado(conectado=True, usuario=str(bot.user))
    mercado.perfil = None  # Una conexión nueva empieza sin el estado de las bolsas.


@bot.event
async def on_resumed():
    proceso.anotar_estado(conectado=True, usuario=str(bot.user))
    mercado.perfil = None  # Lo enviado durante el corte pudo perderse sin dar error.


@bot.event
async def on_disconnect():
    proceso.anotar_estado(conectado=False)


# TAREAS CONTINUAS

@tasks.loop(seconds=15)
async def vigilar_bolsas():
    if not bot.is_ready():
        return
    try:
        await mercado.actualizar()
    except Exception as error:
        # Un fallo puntual no debe detener la vigilancia: se reintenta en la siguiente vuelta.
        logger.warning("No se pudo actualizar el estado de las bolsas: %s", type(error).__name__)


@vigilar_bolsas.before_loop
async def esperar_conexion():
    await bot.wait_until_ready()


@tasks.loop(seconds=1)
async def vigilar_apagado():
    if not proceso.parada_pedida():
        return
    logger.info("Apagado pedido desde la aplicación")
    if mensaje_en_curso is not None:
        try:
            await mensaje_en_curso.edit(content="⏹️ Análisis cancelado: el bot se ha apagado.")
        except (discord.HTTPException, aiohttp.ClientError, OSError):
            logger.warning("No se pudo avisar de la cancelación del análisis")
    await bot.close()


# SISTEMA GENERAL DE CONSULTAS

async def ejecutar_consulta(
    ctx,
    funcion,
    diseno,
    mensaje_inicial
):
    global mensaje_en_curso

    # ACCESO EXCLUSIVO DEL PROPIETARIO

    if not es_propietario(ctx):
        return

    if bloqueo_analisis.locked():
        await ctx.send(
            "⏳ Ya hay un análisis en curso."
        )

        return

    async with bloqueo_analisis:
        mensaje = mensaje_en_curso = await ctx.send(
            mensaje_inicial
        )

        try:
            async with ctx.typing():
                informe = await asyncio.to_thread(
                    funcion
                )

            tarjetas = diseno(informe)

            await mercado.anadir(tarjetas)

            # El análisis ha terminado: si ahora se apaga el bot, el informe no se marca como cancelado.
            mensaje_en_curso = None

            enviadas = await enviar_informe(
                ctx,
                mensaje,
                tarjetas
            )

            if enviadas:
                await mercado.seguir(ctx.command.name, mensaje, enviadas)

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

        finally:
            mensaje_en_curso = None


# COMANDO MSCI WORLD

@bot.command(
    name="act",
    brief=(
        "Consulta el valor de tu fondo, cómo va la bolsa mundial, las noticias importantes "
        "y las próximas citas económicas."
    ),
    extras={"titulo_ayuda": "Análisis del mercado", "icono_ayuda": "📊"}
)
async def actualizar(ctx):
    await ejecutar_consulta(
        ctx,
        generar_informe_mercado,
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
        "Busca entre las mayores empresas del mundo la que más destaca hoy y te cuenta cómo va en bolsa, "
        "sus cuentas y sus riesgos."
    ),
    extras={"titulo_ayuda": "Radar de inversiones", "icono_ayuda": "🎯"}
)
async def activo_interesante(ctx):
    await ejecutar_consulta(
        ctx,
        obtener_radar_diario,
        crear_informe_radar,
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

    turno = proceso.tomar_turno()
    if turno is None:
        raise SystemExit(proceso.YA_ENCENDIDO)

    with turno:
        bot.run(TOKEN, log_handler=None)
