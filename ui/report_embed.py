
import re

from datetime import datetime
from urllib.parse import urlsplit

import discord


# COLORES DEL INFORME

VERDE = 0x23A55A
ROJO = 0xED4245
GRIS = 0x949BA4
AMARILLO = 0xF0B232


# EMOJIS DINÁMICOS

def emoji_variacion(variacion):

    if variacion > 0:
        return "📈"

    if variacion < 0:
        return "📉"

    return "➖"


def emoji_tendencia(tendencia):

    tendencia = tendencia.casefold()

    if "alcista" in tendencia:
        return "📈"

    if "bajista" in tendencia:
        return "📉"

    if "lateral" in tendencia:
        return "➖"

    return "⚠️"


def obtener_color(mercado):

    if not mercado or not mercado.get("es_hoy"):
        return AMARILLO

    antiguedad = mercado.get("antiguedad_minutos")

    if antiguedad is None or antiguedad > 30 or antiguedad < 0:
        return AMARILLO

    variacion = mercado["variacion"]

    if variacion > 0:
        return VERDE

    if variacion < 0:
        return ROJO

    return GRIS


# FORMATO DE NÚMEROS Y TEXTOS

def formato_porcentaje(valor):

    return f"{valor:+.2f}".replace(".", ",") + " %"


def formato_precio(valor):

    return f"{valor:.4f}".replace(".", ",") + " €"


def texto_seguro(texto, limite=300):

    texto = str(texto or "")

    texto = re.sub(
        r"https?://\S+",
        "",
        texto
    )

    texto = " ".join(texto.split())

    texto = discord.utils.escape_markdown(
        discord.utils.escape_mentions(texto),
        ignore_links=False
    )

    return texto[:limite] or "No disponible."


# CREAR INFORME DEL MSCI WORLD

def crear_embed(informe):

    fidelity = informe.get("fidelity")
    mercado = informe.get("mercado")
    ia = informe.get("analisis_ia")

    evidencias = {
        evidencia["id"]: evidencia
        for evidencia in informe.get("evidencias", [])
    }

    fuentes = {}

    # REGISTRAR FUENTES REALES

    def registrar_fuentes(identificadores):

        referencias = []

        for identificador in identificadores:

            evidencia = evidencias.get(identificador)

            if not evidencia:
                continue

            url = (
                evidencia.get("enlace")
                or evidencia.get("datos", {}).get("fuente")
                or evidencia.get("fuente")
            )

            if not isinstance(url, str):
                continue

            partes = urlsplit(url)

            if (
                partes.scheme not in ("http", "https")
                or not partes.netloc
                or len(url) > 300
                or re.search(r"[\s<>()]", url)
            ):
                continue

            if url not in fuentes:

                fuentes[url] = len(fuentes) + 1

            referencia = f"[{fuentes[url]}]"

            if referencia not in referencias:
                referencias.append(referencia)

            if len(referencias) >= 2:
                break

        return " ".join(referencias)

    # CABECERA

    embed = discord.Embed(

        title="🌍 MSCI WORLD | Market Update",

        description=(
            "**Fidelity MSCI World Index P EUR Acc**\n"
            "Análisis financiero personalizado"
        ),

        color=obtener_color(mercado),

        timestamp=datetime.fromisoformat(
            informe["fecha_generacion"]
        )
    )

    # PORCENTAJE DEL MERCADO

    if mercado:

        variacion = mercado["variacion"]

        nombre = (
            "📊 Referencia de hoy"
            if mercado["es_hoy"]
            else "📊 Última sesión disponible"
        )

        referencias = registrar_fuentes(["MERCADO"])

        valor = (
            f"**{formato_porcentaje(variacion)}** "
            f"{emoji_variacion(variacion)}\n"
            "Referencia mediante ETF\n"
            f"{mercado['fecha']}\n"
            f"{referencias}"
        )

    else:

        nombre = "📊 Evolución del mercado"
        valor = "⚠️ Datos no disponibles."

    embed.add_field(
        name=nombre,
        value=valor,
        inline=True
    )

    # ÚLTIMO VALOR DEL FONDO

    if fidelity:

        variacion = fidelity["variacion"]

        referencias = registrar_fuentes(["FONDO"])

        valor = (
            f"**{formato_precio(fidelity['ultimo_valor'])}**\n"
            f"{formato_porcentaje(variacion)} "
            f"{emoji_variacion(variacion)}\n"
            f"{fidelity['fecha']} · Yahoo Finance\n"
            f"{referencias}"
        )

    else:

        valor = "⚠️ Datos no disponibles."

    embed.add_field(
        name="💶 Último valor disponible",
        value=valor,
        inline=True
    )

    # TENDENCIAS PREVISTAS

    horizontes = {
        "proxima_sesion": "Próxima sesión",
        "proxima_semana": "Próxima semana",
        "proximo_mes": "Próximo mes",
        "largo_plazo": "Largo plazo"
    }

    lineas = []

    if ia:

        for clave, nombre in horizontes.items():

            dato = ia.get(clave)

            if not dato:
                continue

            direccion = dato["direccion"]
            confianza = dato["confianza"]

            referencias = registrar_fuentes(
                dato["fuentes"]
            )

            if not referencias:

                direccion = "Evidencia insuficiente"
                confianza = "Insuficiente"

            emoji = emoji_tendencia(direccion)

            lineas.append(
                f"**{nombre}:** {emoji} {direccion}\n"
                f"Confianza: {confianza} {referencias}"
            )

    if not lineas:

        lineas.append(
            "⚠️ Análisis de IA no disponible."
        )

    embed.add_field(
        name="🔮 Tendencias previstas",
        value="\n\n".join(lineas),
        inline=False
    )

    # VALORACIÓN DEL MOMENTO DE ENTRADA

    emojis_entrada = {
        "Entrada favorable": "🟢",
        "Mejor esperar": "🟡",
        "Entrada desfavorable": "🔴",
        "Evidencia insuficiente": "⚪"
    }

    entrada = ia.get("entrada_fondo") if ia else None

    if entrada:

        referencias = registrar_fuentes(
            entrada["fuentes"]
        )

        if referencias:

            valoracion = entrada["valoracion"]

            emoji = emojis_entrada.get(
                valoracion,
                "⚪"
            )

            motivo = texto_seguro(
                entrada["motivo"],
                180
            )

            riesgo = texto_seguro(
                entrada["riesgo"],
                120
            )

            texto_entrada = (
                f"**{emoji} {valoracion}**\n\n"
                f"**Horizonte:** {entrada['horizonte']}\n"
                f"**Motivo:** {motivo}\n"
                f"**Riesgo:** {riesgo}\n"
                f"**Confianza:** {entrada['confianza']}\n"
                f"{referencias}"
            )

        else:

            texto_entrada = (
                "⚪ Evidencia insuficiente."
            )

    else:

        texto_entrada = (
            "⚠️ Valoración de entrada no disponible."
        )

    embed.add_field(
        name="💶 ¿Es buen momento para invertir?",
        value=texto_entrada,
        inline=False
    )

    # INFORMACIÓN RELEVANTE

    if ia:

        referencias = registrar_fuentes(
            ia["fuentes"]
        )

        if referencias:

            informacion = texto_seguro(
                ia["informacion_relevante"],
                350
            )

            riesgo = texto_seguro(
                ia["riesgo_principal"],
                150
            )

            informacion += (
                f"\n\n**⚠️ Riesgo principal:** {riesgo}"
                f"\n{referencias}"
            )

        else:

            informacion = (
                "⚠️ Resumen sin referencias verificables."
            )

    else:

        informacion = (
            "Análisis de noticias no disponible."
        )

    embed.add_field(
        name="📰 Información relevante",
        value=informacion,
        inline=False
    )

    # FECHAS Y ACTUALIZACIONES

    actualizacion = []

    if mercado:

        hora = mercado.get("hora_dato")

        antiguedad = mercado.get(
            "antiguedad_minutos"
        )

        if hora:

            actualizacion.append(
                f"**Último intervalo:** "
                f"{mercado['fecha']} · {hora}"
            )

        if antiguedad is not None:

            if antiguedad >= 0:

                actualizacion.append(
                    f"**Antigüedad del dato:** "
                    f"{antiguedad:.0f} min"
                )

            else:

                actualizacion.append(
                    "⚠️ Hora del dato incoherente."
                )

        actualizacion.append(
            f"**Consulta ETF:** "
            f"{mercado['ultima_consulta']}"
        )

    if fidelity:

        actualizacion.append(
            f"**Fecha del último valor del fondo:** "
            f"{fidelity['fecha']}"
        )

        actualizacion.append(
            f"**Próximo valor del fondo:** "
            f"{fidelity['proxima_actualizacion']}"
        )

    actualizacion.append(
        "**Zona horaria:** España peninsular"
    )

    embed.add_field(
        name="🕒 Actualización",
        value="\n".join(actualizacion),
        inline=False
    )

    # FUENTES CONSULTABLES

    bloque = ""

    for url, numero in fuentes.items():

        dominio = urlsplit(url).netloc

        enlace = (
            f"[{numero} · {dominio}]({url})\n"
        )

        if len(bloque) + len(enlace) > 900:

            embed.add_field(
                name="🔗 Fuentes",
                value=bloque,
                inline=False
            )

            bloque = ""

        bloque += enlace

    if bloque:

        embed.add_field(
            name="🔗 Fuentes",
            value=bloque,
            inline=False
        )

    # AVISOS SOBRE LA CALIDAD DE LOS DATOS

    avisos = []

    if mercado:

        if not mercado["es_hoy"]:

            avisos.append(
                "La referencia corresponde a una "
                "sesión anterior."
            )

        elif (
            mercado.get("antiguedad_minutos") is not None
            and mercado["antiguedad_minutos"] > 30
        ):

            avisos.append(
                "El último intervalo tiene más de "
                "30 minutos de antigüedad."
            )

    if informe.get("errores"):

        avisos.append(
            "Algunos servicios no han proporcionado datos."
        )

    if any(
        fuente.get("estado") == "Error"
        for fuente in informe.get("estado_fuentes", [])
    ):

        avisos.append(
            "Algunas fuentes de noticias no están disponibles."
        )

    if avisos:

        embed.add_field(
            name="⚠️ Avisos",
            value="\n".join(avisos),
            inline=False
        )

    # PIE DEL INFORME

    embed.set_footer(
        text=(
            "WorldMarket AI | Confianza IA no validada "
            "| Previsiones, no certezas"
        )
    )

    return embed
