
import os
from datetime import datetime, timezone

import discord
from discord.ext import commands
from dotenv import load_dotenv

# CONFIGURACIÓN DEL BOT

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID") or "0")

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)


# CONEXIÓN CON DISCORD

@bot.event
async def on_ready():
    print(f"Bot conectado: {bot.user}")

    await bot.change_presence(
        activity=discord.Game(name="!act | MSCI World")
    )


# COMANDO PRINCIPAL

@bot.command(name="act")
async def actualizar(ctx):

    # Solo el propietario puede utilizar el comando
    if ctx.author.id != OWNER_ID:
        return

    # Diseño provisional del informe
    embed = discord.Embed(
        title="🌍 WorldMarket AI",
        description="Fidelity MSCI World Index P EUR Acc",
        color=0x5865F2,
        timestamp=datetime.now(timezone.utc)
    )

    embed.add_field(
        name="📊 Porcentaje de hoy",
        value="Pendiente de conexión con el mercado.",
        inline=True
    )

    embed.add_field(
        name="💰 Último valor oficial",
        value="Pendiente de actualización.",
        inline=True
    )

    embed.add_field(
        name="📈 Tendencia del mercado",
        value=(
            "**Próxima sesión:** Pendiente\n"
            "**Próxima semana:** Pendiente\n"
            "**Próximo mes:** Pendiente\n"
            "**Largo plazo:** Pendiente"
        ),
        inline=False
    )

    embed.add_field(
        name="📰 Información relevante",
        value="Pendiente de análisis mediante IA.",
        inline=False
    )

    embed.add_field(
        name="🔗 Fuentes",
        value="Pendiente de conexión con las fuentes.",
        inline=False
    )

    embed.add_field(
        name="🔎 Oportunidad destacada",
        value=(
            "**Activo:** Pendiente de análisis\n"
            "**Tendencia:** Sin determinar\n"
            "**Volatilidad:** Sin determinar\n"
            "**Fuente:** Pendiente"
        ),
        inline=False
    )

    embed.set_footer(
        text="WorldMarket AI | Versión 0.1 · Desarrollo"
    )

    await ctx.send(embed=embed)


# INICIAR EL BOT

if __name__ == "__main__":

    if not TOKEN or OWNER_ID <= 0:
        raise SystemExit(
            "Configura DISCORD_TOKEN y OWNER_ID en el archivo .env"
        )

    bot.run(TOKEN)
