
import re

from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import discord


# CONFIGURACIÓN VISUAL

VERDE = 0x23A55A
ROJO = 0xED4245
GRIS = 0x949BA4
AMARILLO = 0xF0B232

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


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

    return "⚪"


def obtener_color(mercado):

    if not mercado or not mercado.get("es_hoy"):
        return AMARILLO

    variacion = mercado["variacion"]

    if variacion > 0:
        return VERDE

    if variacion < 0:
        return ROJO

    return GRIS


# FORMATO DE NÚMEROS

def formato_porcentaje(valor):

    return f"{valor:+.2f}".replace(".", ",") + " %"


def formato_precio(valor):

    return f"{valor:.4f}".replace(".", ",") + " €"


# FORMATO DE FECHAS

def formato_fecha_hora(valor):

    if not valor:
        return "No disponible"

    try:

        fecha = datetime.fromisoformat(
            valor.replace("Z", "+00:00")
        )

        if fecha.tzinfo is None:
            return valor

        return fecha.astimezone(
            ZONA_HORARIA
        ).strftime("%d/%m/%Y · %H:%M")

    except (ValueError, TypeError, AttributeError):

        return str(valor)


# EVITAR TEXTOS CORTADOS Y FORMATO INCORRECTO

def texto_seguro(texto, limite=300):

    texto = str(texto or "")

    texto = re.sub(
        r"https?://\S+",
        "",
        texto
    )
    # ELIMINAR REFERENCIAS INTERNAS DE LA IA

    texto = re.sub(
        r"\(\s*(?:ACTIVO_)?NOTICIA_\d+\s*\)",
        "",
        texto,
        flags=re.IGNORECASE
    )

    texto = re.sub(
        r"\b(?:ACTIVO_)?NOTICIA_\d+\b",
        "la noticia",
        texto,
        flags=re.IGNORECASE
    )

    texto = re.sub(
        r"\s+([,.;:!?])",
        r"\1",
        texto
    )
    texto = " ".join(texto.split())

    if not texto:
        return "No disponible."

    def escapar(valor):

        return discord.utils.escape_markdown(
            discord.utils.escape_mentions(valor),
            ignore_links=False
        )

    if len(escapar(texto)) <= limite:

        return escapar(texto)

    # CONSERVAR FRASES COMPLETAS

    frases = re.split(
        r"(?<=[.!?])\s+",
        texto
    )

    resumen = ""

    for frase in frases:

        candidato = (
            resumen + " " + frase
        ).strip()

        if len(escapar(candidato)) > limite:
            break

        resumen = candidato

    if resumen:
        return escapar(resumen)

    # ÚLTIMO RECURSO: RECORTAR POR PALABRAS

    palabras = texto.split()

    while palabras:

        candidato = " ".join(palabras) + "…"

        if len(escapar(candidato)) <= limite:

            return escapar(candidato)

        palabras.pop()

    return "…"


# CREAR INFORME PRINCIPAL

def crear_embed(informe):

    fidelity = informe.get("fidelity")
    mercado = informe.get("mercado")
    ia = informe.get("analisis_ia") or {}

    evidencias = {
        evidencia["id"]: evidencia
        for evidencia in informe.get("evidencias", [])
    }

    fuentes = {}
    detalles_fuentes = {}
    # REGISTRAR FUENTES REALES

    def registrar_fuentes(identificadores, maximo=2):

        referencias = []

        for identificador in identificadores or []:

            evidencia = evidencias.get(identificador)

            if not evidencia:
                continue

            datos = evidencia.get("datos") or {}

            url = (
                evidencia.get("enlace")
                or datos.get("fuente")
                or evidencia.get("fuente")
            )

            if not isinstance(url, str):
                continue

            partes = urlsplit(url)

            if (
                partes.scheme not in ("http", "https")
                or not partes.netloc
                or len(url) > 250
                or re.search(r"[\s<>()]", url)
            ):
                continue

            if url not in fuentes:

                fuentes[url] = len(fuentes) + 1

                medio = evidencia.get("fuente")

                titulo = evidencia.get("titulo")

                if identificador == "FONDO":

                    medio = "Yahoo Finance"
                    titulo = "Valor liquidativo del fondo Fidelity"

                elif identificador == "MERCADO":

                    medio = "Yahoo Finance"
                    titulo = "Cotizacion del ETF MSCI World"

                elif identificador == "EMPRESAS":

                    medio = "iShares"
                    titulo = "Composicion del ETF de referencia"

                elif identificador.startswith("EVENTO_"):

                    medio = evidencia.get("organismo")
                    titulo = "Calendario economico oficial"

                detalles_fuentes[url] = {

                    "medio": (
                        medio or partes.netloc
                    ),

                    "titulo": (
                        titulo or evidencia.get("tipo")
                        or "Informacion financiera"
                    )
                }
            referencia = f"[{fuentes[url]}]"

            if referencia not in referencias:

                referencias.append(referencia)

            if len(referencias) >= maximo:
                break

        return " ".join(referencias)

    # CABECERA

    embed = discord.Embed(

        title="🌍 MSCI WORLD | Market Update",

        description=(
            "**Fidelity MSCI World Index P EUR Acc**"
        ),

        color=obtener_color(mercado),

        timestamp=datetime.fromisoformat(
            informe["fecha_generacion"]
        )
    )

    # MERCADO ACTUAL

    if mercado:

        variacion = mercado["variacion"]

        nombre = (
            "📊 Mercado hoy · ETF"
            if mercado["es_hoy"]
            else "📊 Última sesión · ETF"
        )

        referencias = registrar_fuentes(
            ["MERCADO"], 1
        )

        valor = (
            f"**{formato_porcentaje(variacion)}** "
            f"{emoji_variacion(variacion)}\n"
            f"{mercado['fecha']} {referencias}"
        )

    else:

        nombre = "📊 Mercado · ETF"
        valor = "⚠️ Datos no disponibles."

    embed.add_field(
        name=nombre,
        value=valor,
        inline=True
    )

    # VALOR LIQUIDATIVO DEL FONDO

    if fidelity:

        variacion = fidelity["variacion"]

        referencias = registrar_fuentes(
            ["FONDO"], 1
        )

        valor = (
            f"**{formato_precio(fidelity['ultimo_valor'])}**\n"
            f"{formato_porcentaje(variacion)} "
            f"{emoji_variacion(variacion)}\n"
            f"{fidelity['fecha']} {referencias}"
        )

    else:

        valor = "⚠️ Datos no disponibles."

    embed.add_field(
        name="💶 Último valor del fondo",
        value=valor,
        inline=True
    )

    # TENDENCIAS PREVISTAS

    horizontes = {

        "proxima_semana": "Semanal",

        "proximo_mes": "Mensual",

        "largo_plazo": "Largo plazo (1-3 años)"
    }

    lineas = []

    for clave, nombre in horizontes.items():

        dato = ia.get(clave)

        if not dato:
            continue

        direccion = dato["direccion"]
        confianza = dato["confianza"]

        referencias = registrar_fuentes(
            dato.get("fuentes"), 1
        )

        if not referencias:

            direccion = "Evidencia insuficiente"
            confianza = "Insuficiente"

        emoji = emoji_tendencia(direccion)

        lineas.append(
            f"**{nombre}:** {emoji} {direccion}"
            f" · {confianza} {referencias}"
        )

    if not lineas:

        lineas.append(
            "⚠️ Tendencias no disponibles."
        )

    embed.add_field(
        name="🔮 Tendencias previstas",
        value="\n".join(lineas),
        inline=False
    )

    # MOMENTO DE ENTRADA

    entrada = ia.get("entrada_fondo")

    emojis_entrada = {

        "Entrada favorable": "🟢",

        "Mejor esperar": "🟡",

        "Entrada desfavorable": "🔴",

        "Evidencia insuficiente": "⚪"
    }

    texto_entrada = (
        "⚠️ Valoración de entrada no disponible."
    )

    if entrada:

        referencias = registrar_fuentes(
            entrada.get("fuentes"), 2
        )

        valoracion = entrada["valoracion"]

        if (
            not referencias
            or valoracion == "Evidencia insuficiente"
        ):

            texto_entrada = (
                "⚪ **Evidencia insuficiente**\n"
                "No existen datos suficientes para "
                "determinar un momento de entrada."
            )

        else:

            emoji = emojis_entrada.get(
                valoracion, "⚪"
            )

            motivo = texto_seguro(
                entrada.get("motivo"), 220
            )

            riesgo = texto_seguro(
                entrada.get("riesgo"), 100
            )

            texto_entrada = (
                f"**{emoji} {valoracion}**\n"
                f"**Horizonte:** {entrada['horizonte']}\n\n"
                f"**Motivo:** {motivo}\n\n"
            )

            if valoracion in (
                "Mejor esperar",
                "Entrada desfavorable"
            ):

                esperar = texto_seguro(
                    entrada.get("que_esperar"), 130
                )

                texto_entrada += (
                    f"**¿A qué esperamos?** {esperar}\n\n"
                )

            revisar = texto_seguro(
                entrada.get("cuando_revisar"), 110
            )

            condicion = texto_seguro(
                entrada.get("condicion_cambio"), 130
            )

            texto_entrada += (

                f"**¿Cuándo revisar?** {revisar}\n\n"

                f"**¿Qué cambiaría la valoración?** "
                f"{condicion}\n\n"

                f"**Riesgo:** {riesgo}\n"

                f"**Confianza:** {entrada['confianza']} "
                f"{referencias}"
            )

    embed.add_field(
        name="💶 Momento de entrada",
        value=texto_entrada,
        inline=False
    )

    # CLAVES DEL MERCADO

    emojis_impacto = {

        "Positivo": "🟢",

        "Negativo": "🔴",

        "Mixto": "🟡"
    }

    claves = []

    for clave in ia.get("claves_mercado", [])[:4]:

        identificadores = [

            identificador

            for identificador in clave.get("fuentes", [])

            if evidencias.get(
                identificador, {}
            ).get("enlace")

            and not identificador.startswith(
                "ACTIVO_NOTICIA_"
            )
        ]

        referencias = registrar_fuentes(
            identificadores, 1
        )

        if not referencias:
            continue

        emoji = emojis_impacto.get(
            clave.get("impacto"), "🟡"
        )

        titulo = texto_seguro(
            clave.get("titulo"), 65
        )

        explicacion = texto_seguro(
            clave.get("explicacion"), 270
        )

        claves.append(
            f"**{emoji} {titulo}**\n"
            f"{explicacion} {referencias}"
        )

    if claves:

        # SEPARAR BLOQUES PARA RESPETAR
        # LOS LÍMITES DE DISCORD

        bloque = ""

        for clave in claves:

            candidato = (
                bloque + "\n\n" + clave
            ).strip()

            if len(candidato) > 1000:

                embed.add_field(
                    name="📰 Claves del mercado",
                    value=bloque,
                    inline=False
                )

                bloque = clave

            else:

                bloque = candidato

        if bloque:

            embed.add_field(
                name="📰 Claves del mercado",
                value=bloque,
                inline=False
            )

    else:

        embed.add_field(
            name="📰 Claves del mercado",
            value=(
                "No hay noticias suficientemente "
                "respaldadas para destacar."
            ),
            inline=False
        )

    # PRÓXIMOS ACONTECIMIENTOS ECONÓMICOS

    calendario_economico = informe.get(
        "calendario_economico"
    )

    if calendario_economico:

        eventos = calendario_economico.get(
            "eventos", []
        )

        lineas_eventos = []

        banderas = {

            "FED": "🇺🇸",
            "BLS": "🇺🇸",
            "BEA": "🇺🇸",
            "BCE": "🇪🇺"
        }

        for evento in eventos[:5]:

            bandera = banderas.get(
                evento["organismo"], "🌍"
            )

            nombre = texto_seguro(
                evento["nombre"], 100
            )

            if evento.get("hora_confirmada", True):

                fecha = formato_fecha_hora(
                    evento["fecha"]
                )

            else:

                fecha = datetime.fromisoformat(
                    evento["fecha"]
                ).strftime("%d/%m/%Y")

                fecha += " · Hora sin confirmar"

            impacto = (

                "🔴 Alto"

                if evento["impacto"] == "Alto"

                else "🟡 Medio"
            )

            lineas_eventos.append(

                f"**{bandera} {nombre}**\n"

                f"📅 {fecha}\n"

                f"Relevancia: {impacto} · "

                f"[Fuente]({evento['fuente']})"
            )

        if lineas_eventos:

            bloque_eventos = ""

            for linea in lineas_eventos:

                candidato = (
                    bloque_eventos + "\n\n" + linea
                ).strip()

                if len(candidato) > 1000:

                    break

                bloque_eventos = candidato

            embed.add_field(

                name="📅 Calendario económico",

                value=bloque_eventos,

                inline=False
            )

        else:

            embed.add_field(

                name="📅 Calendario económico",

                value=(
                    "No se han obtenido acontecimientos "
                    "relevantes para el periodo consultado."
                ),

                inline=False
            )

    else:

        embed.add_field(

            name="📅 Calendario económico",

            value="⚠️ Calendario no disponible.",

            inline=False
        )

    # FECHAS Y ACTUALIZACIONES

    actualizacion = []

    if mercado:

        hora = mercado.get("hora_dato")

        actualizacion.append(
            f"**Última cotización ETF:** "
            f"{mercado['fecha']} · "
            f"{hora or 'Hora no disponible'}"
        )

        antiguedad = mercado.get(
            "antiguedad_minutos"
        )

        if antiguedad is not None:

            if antiguedad >= 0:

                actualizacion.append(
                    f"**Antigüedad:** "
                    f"{antiguedad:.0f} min"
                )

            else:

                actualizacion.append(
                    "⚠️ Hora de cotización incoherente."
                )

        actualizacion.append(
            f"**Última consulta:** "
            f"{formato_fecha_hora(mercado.get('ultima_consulta'))}"
        )

        # CALENDARIO BURSÁTIL

    calendario = informe.get("calendario")

    if calendario:

        estado = calendario["estado"]

        emoji = (
            "🟢"
            if calendario["abierto"]
            else "🔴"
        )

        actualizacion.append(
            f"**Mercado según calendario:** "
            f"{emoji} {estado}"
        )

        if calendario["abierto"]:

            cierre = formato_fecha_hora(
                calendario["proximo_cierre"]
            )

            actualizacion.append(
                f"**Cierre previsto:** {cierre}"
            )

        apertura = formato_fecha_hora(
            calendario["proxima_apertura"]
        )

        actualizacion.append(
            f"**Próxima apertura ETF:** {apertura}"
        )

        actualizacion.append(
            f"[Calendario bursátil]({calendario['fuente']})"
        )

    else:

        actualizacion.append(
            "**Estado del mercado:** Sin verificar"
        )

        actualizacion.append(
            "**Próxima apertura ETF:** Sin verificar"
        )

    if fidelity:

        proxima = fidelity.get(
            "proxima_actualizacion"
        ) or "Horario sin confirmar"

        actualizacion.append(
            f"**Próximo valor del fondo:** {proxima}"
        )

    actualizacion.append(
        "**Horario:** España peninsular"
    )

    embed.add_field(
        name="🕒 Actualización",
        value="\n".join(actualizacion),
        inline=False
    )


    # FUENTES CONSULTABLES

    bloque = ""

    for url, numero in fuentes.items():

        detalles = detalles_fuentes.get(url, {})

        dominio = urlsplit(url).netloc

        dominio = dominio.removeprefix("www.")

        medio = texto_seguro(
            detalles.get("medio") or dominio,
            45
        )

        titulo = texto_seguro(
            detalles.get("titulo"),
            100
        )

        enlace = (

            f"**[{numero}] {medio}**\n"

            f"{titulo} · [Consultar fuente]({url})\n\n"
        )

        if len(bloque) + len(enlace) > 950:

            embed.add_field(

                name="🔗 Fuentes consultadas",

                value=bloque.strip(),

                inline=False
            )

            bloque = ""

        bloque += enlace

    if bloque:

        embed.add_field(

            name="🔗 Fuentes consultadas",

            value=bloque.strip(),

            inline=False
        )

    # AVISOS IMPORTANTES

    avisos = []

    if calendario_economico and any(

        fuente.get("estado") == "Error"

        for fuente in calendario_economico.get(
            "estado_fuentes", []
        )

    ):

        avisos.append(
            "Calendario económico incompleto: "
            "algunas fuentes no están disponibles."
        )
    empresas = informe.get("empresas")

    if empresas:

        aviso = empresas.get("aviso_composicion")

        if aviso:

            avisos.append(aviso)

        antiguedad = empresas.get(
            "antiguedad_composicion_dias"
        )

        if antiguedad is not None and antiguedad >= 3:

            avisos.append(
                f"Composición del ETF de hace "
                f"{antiguedad} días."
            )
    if mercado:

        if not mercado.get("es_hoy"):

            avisos.append(
                "El ETF corresponde a una sesión anterior."
            )

        elif (
            mercado.get("antiguedad_minutos") is not None
            and mercado["antiguedad_minutos"] > 30
        ):

            avisos.append(
                "Cotización de hace más de 30 minutos; "
                "el mercado podría estar cerrado."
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
            "Algunas fuentes no están disponibles."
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
            "WorldMarket AI | Confianza no validada "
            "| Previsiones, no certezas"
        )
    )

    return embed
