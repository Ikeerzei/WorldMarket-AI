
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit

import discord

from ui.report_embed import (
    formato_porcentaje,
    texto_seguro
)


ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# CREAR INFORME DEL RADAR DIARIO

def crear_radar_embed(informe):

    radar = informe["oportunidades"]
    activo = radar.get("destacado")

    ia = informe.get("analisis_ia") or {}
    entrada = ia.get("entrada_activo")

    fecha = date.fromisoformat(
        informe["fecha_radar"]
    )

    siguiente = fecha + timedelta(days=1)

    generacion = datetime.fromisoformat(
        informe["fecha_generacion"]
    ).astimezone(ZONA_HORARIA)

    embed = discord.Embed(
        title="🎯 ACTIVO INTERESANTE DEL DÍA",
        description=fecha.strftime("%d/%m/%Y"),
        color=0x949BA4,
        timestamp=generacion
    )

    # COMPROBAR SI EXISTE UNA ENTRADA FAVORABLE

    favorable = (
        activo is not None
        and entrada is not None
        and entrada["valoracion"] == "Entrada favorable"
        and entrada["confianza"] in ("Alta", "Media")
        and bool(entrada["fuentes"])
    )

    if not favorable:

        embed.color = 0xF0B232

        embed.add_field(
            name="⚪ Sin oportunidad suficientemente respaldada",
            value=(
                "No se ha identificado una entrada "
                "favorable con evidencias suficientes. "
                "No se forzará una recomendación."
            ),
            inline=False
        )

    else:

        embed.color = 0x23A55A

        embed.description = (
            f"**{activo['nombre']} "
            f"({activo['simbolo']})**\n"
            f"🟢 Entrada favorable\n"
            f"{fecha.strftime('%d/%m/%Y')}"
        )

        # COMPORTAMIENTO HISTÓRICO

        mensual = formato_porcentaje(
            activo["rendimiento_mes"]
        )

        trimestral = formato_porcentaje(
            activo["rendimiento_trimestre"]
        )

        inicio_mes = date.fromisoformat(
            activo["fecha_inicio_mes"]
        ).strftime("%d/%m/%Y")

        inicio_trimestre = date.fromisoformat(
            activo["fecha_inicio_trimestre"]
        ).strftime("%d/%m/%Y")

        final = date.fromisoformat(
            activo["fecha"]
        ).strftime("%d/%m/%Y")

        embed.add_field(
            name="📈 Tendencia histórica",
            value=(
                f"**20 sesiones:** {mensual}\n"
                f"{inicio_mes} - {final}\n\n"
                f"**60 sesiones:** {trimestral}\n"
                f"{inicio_trimestre} - {final}"
            ),
            inline=False
        )

        # VOLATILIDAD

        nivel = activo["nivel_volatilidad"]

        volatilidad = (
            f"{activo['volatilidad']:.1f}"
            .replace(".", ",")
        )

        emojis = {
            "Baja": "🟢",
            "Media": "🟡",
            "Alta": "🔴"
        }

        emoji = emojis.get(nivel, "⚪")

        embed.add_field(
            name="📊 Fluctuación del precio",
            value=(
                f"**{emoji} {nivel}** "
                f"({volatilidad} % anualizada)\n"
                "Mide cuánto ha fluctuado su precio, "
                "no cuánto puedes perder."
            ),
            inline=False
        )

        # MOTIVOS DE LA VALORACIÓN

        embed.add_field(
            name="💶 ¿Por qué interesa invertir?",

            value=texto_seguro(
                entrada["motivo"],
                300
            ),

            inline=False
        )

        # RIESGOS

        embed.add_field(
            name="⚠️ Riesgo principal",

            value=texto_seguro(
                entrada["riesgo"],
                180
            ),

            inline=False
        )

        # HORIZONTE Y CONFIANZA

        embed.add_field(
            name="🗓️ Horizonte",
            value=entrada["horizonte"],
            inline=True
        )

        embed.add_field(
            name="🛡️ Confianza",
            value=entrada["confianza"],
            inline=True
        )

        # FUENTES FINANCIERAS

        evidencias = {
            evidencia["id"]: evidencia
            for evidencia in informe["evidencias"]
        }

        enlaces = []

        for identificador in entrada["fuentes"][:4]:

            evidencia = evidencias.get(
                identificador, {}
            )

            url = (
                evidencia.get("enlace")
                or evidencia.get("datos", {}).get("fuente")
            )

            if not isinstance(url, str):
                continue

            partes = urlsplit(url)

            if (
                partes.scheme not in ("http", "https")
                or not partes.netloc
                or len(url) > 250
                or any(c in url for c in " ()<>\n")
            ):
                continue

            enlace = (
                f"[{partes.netloc}]({url})"
            )

            if enlace not in enlaces:
                enlaces.append(enlace)

        if enlaces:

            embed.add_field(
                name="🔗 Fuentes",
                value="\n".join(enlaces)[:1000],
                inline=False
            )

    # INFORMACIÓN DE ACTUALIZACIÓN

    embed.add_field(
        name="🕒 Actualización",
        value=(
            f"**Análisis:** "
            f"{generacion.strftime('%d/%m/%Y %H:%M')}\n"
            f"**Próximo análisis:** "
            f"{siguiente.strftime('%d/%m/%Y')}, "
            "al solicitarlo.\n"
            f"**Activos analizados:** "
            f"{radar['activos_analizados']}/"
            f"{radar['activos_totales']}"
        ),
        inline=False
    )

    embed.set_footer(
        text=(
            "WorldMarket AI | Radar diario | "
            "Confianza no validada estadísticamente"
        )
    )

    return embed
