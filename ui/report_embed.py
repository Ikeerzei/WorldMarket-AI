
import math
import re

from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import discord


# CONFIGURACION VISUAL

VERDE = 0x23A55A
ROJO = 0xED4245
GRIS = 0x949BA4
AMARILLO = 0xF0B232

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# VALIDAR DATOS NUMERICOS

def numero_valido(valor):

    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


# EMOJIS DINAMICOS

def emoji_variacion(variacion):

    if not numero_valido(variacion):
        return "⚪"

    if variacion > 0:
        return "📈"

    if variacion < 0:
        return "📉"

    return "➖"


def emoji_tendencia(tendencia):

    tendencia = str(tendencia or "").casefold()

    if "alcista" in tendencia:
        return "📈"

    if "bajista" in tendencia:
        return "📉"

    if "lateral" in tendencia:
        return "➖"

    return "⚪"


def obtener_color(mercado):

    if not mercado:
        return AMARILLO

    if mercado.get("clase_observacion"):
        if mercado["clase_observacion"] != "intradia":
            return AMARILLO
    elif not mercado.get("es_hoy"):
        return AMARILLO

    variacion = mercado.get("variacion")

    if not numero_valido(variacion):
        return GRIS

    if variacion > 0:
        return VERDE

    if variacion < 0:
        return ROJO

    return GRIS


# FORMATO DE NUMEROS

def formato_porcentaje(valor):

    if not numero_valido(valor):
        return "No disponible"

    return f"{valor:+.2f}".replace(".", ",") + " %"


def formato_precio(valor):

    if not numero_valido(valor):
        return "No disponible"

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

            if len(valor) == 10:
                return fecha.strftime("%d/%m/%Y")

            return valor

        return fecha.astimezone(
            ZONA_HORARIA
        ).strftime("%d/%m/%Y · %H:%M")

    except (ValueError, TypeError, AttributeError):

        return str(valor)


def resumen_cotizacion(datos, referencias, *, es_fondo=False):
    variacion = datos.get("variacion")
    lineas = [
        f"**{formato_precio(datos.get('ultimo_valor'))}**",
    ]
    marca = datos.get("fecha_hora_dato")
    fecha = datos.get("fecha", "Fecha sin verificar")
    if es_fondo:
        lineas.extend([
            f"**Fecha de la serie diaria:** {fecha}",
            "Valoración del emisor sin confirmar · Hora de valoración desconocida.",
        ])
        if datos.get("corte") and not datos.get("es_hoy"):
            lineas.append("Observación de una fecha anterior al corte.")
    else:
        lineas.append(datos.get("tipo_dato") or "Referencia del ETF sin clasificación verificada")
        if marca:
            lineas.append(f"**Marca de barra:** {formato_fecha_hora(marca)} (Europe/Madrid)")
        elif datos.get("hora_dato"):
            lineas.append(f"**Observación:** {fecha} · {datos['hora_dato']}")
        else:
            lineas.append(f"**Fecha del dato:** {fecha} · Hora desconocida")
        if datos.get("estado_sesion"):
            sesion = formato_fecha_hora(datos.get("sesion_esperada"))
            lineas.append(f"**XAMS según calendario al corte:** {datos['estado_sesion']} · Sesión esperada {sesion}")
        if datos.get("estado") and datos.get("corte"):
            lineas.append(datos["estado"])
        if datos.get("motivo_reserva"):
            lineas.append(datos["motivo_reserva"])
        antiguedad = datos.get("antiguedad_minutos")
        if marca and numero_valido(antiguedad) and antiguedad >= 0:
            lineas.append(f"**Antigüedad de la marca al corte:** {antiguedad:.0f} min")

    fecha_base = datos.get("fecha_anterior") or formato_fecha_hora(datos.get("fecha_base"))
    if numero_valido(variacion) and fecha_base != "No disponible":
        etiqueta = datos.get("tipo_variacion") or "Variación frente a la base diaria"
        precio_base = formato_precio(datos.get("valor_anterior"))
        lineas.append(f"**{etiqueta}:** {formato_porcentaje(variacion)} · Base {fecha_base} ({precio_base})")
        if datos.get("clase_observacion") == "intradia" and datos.get("estado_identidad_base") == "parcial":
            lineas.append("Identidad de la base diaria parcialmente contrastada.")
    else:
        motivo = datos.get("variacion_motivo") or "Base comparable sin verificar."
        lineas.append(f"**Variación no disponible.** {motivo}")

    identidad = datos.get("estado_identidad")
    if identidad == "confirmada":
        lineas.append("Identidad contrastada con metadatos de Yahoo Finance.")
    elif identidad == "parcial":
        faltan = ", ".join(datos.get("metadatos_sin_confirmar", []))
        lineas.append(f"Identidad parcialmente contrastada · Sin confirmar: {faltan}.")
    else:
        lineas.append("Identidad de la observación sin verificar.")

    lineas.append(f"**Fuente:** {datos.get('proveedor', 'Yahoo Finance')} {referencias}".rstrip())
    lineas.append(f"**Retraso del proveedor:** {datos.get('retraso_proveedor', 'desconocido')}")
    if datos.get("limitacion"):
        lineas.append(datos["limitacion"])

    return "\n".join(lineas)


# VALIDAR ENLACES

def url_valida(url):

    if not isinstance(url, str):
        return False

    try:

        partes = urlsplit(url)

        return (
            partes.scheme in ("http", "https")
            and bool(partes.netloc)
            and len(url) <= 350
            and not re.search(r"[\s<>()]", url)
            and not partes.username
            and not partes.password
        )

    except ValueError:
        return False


# ESCAPAR FORMATO DE DISCORD

def escapar_texto(texto):

    return discord.utils.escape_markdown(
        discord.utils.escape_mentions(texto),
        ignore_links=False
    )


# PROTEGER Y LIMPIAR TEXTOS

def texto_seguro(texto, limite=300):

    texto = str(texto or "")

    texto = re.sub(
        r"https?://\S+",
        "",
        texto
    )

    texto = re.sub(
        r"\b(?:ACTIVO_)?NOTICIA_\d+\b",
        "la noticia citada",
        texto,
        flags=re.IGNORECASE
    )

    texto = re.sub(
        r"\bEVENTO_\d+\b",
        "el acontecimiento económico",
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

    if len(escapar_texto(texto)) <= limite:

        return escapar_texto(texto)

    # PRIORIZAR FRASES COMPLETAS

    frases = re.split(
        r"(?<=[.!?])\s+",
        texto
    )

    resumen = ""

    for frase in frases:

        candidato = (
            resumen + " " + frase
        ).strip()

        if len(escapar_texto(candidato)) > limite:
            break

        resumen = candidato

    if resumen:
        return escapar_texto(resumen)

    # ULTIMO RECURSO PARA TEXTOS NO GENERADOS POR IA

    palabras = texto.split()

    while palabras:

        candidato = " ".join(palabras) + "…"

        if len(escapar_texto(candidato)) <= limite:

            return escapar_texto(candidato)

        palabras.pop()

    return "…"


# TRADUCIR REFERENCIAS INTERNAS

def sustituir_referencias(texto, evidencias):

    texto = str(texto or "")

    def reemplazar(coincidencia):

        identificador = coincidencia.group(0).upper()

        evidencia = evidencias.get(
            identificador, {}
        )

        if identificador.startswith("EVENTO_"):

            return (
                evidencia.get("nombre")
                or "el acontecimiento económico"
            )

        if identificador.startswith("ACTIVO_NOTICIA_"):

            return "la noticia del activo"

        if identificador.startswith("NOTICIA_"):

            return "la noticia citada"

        return identificador

    texto = re.sub(

        r"\b(?:ACTIVO_NOTICIA|NOTICIA|EVENTO)_\d+\b",

        reemplazar,

        texto,

        flags=re.IGNORECASE
    )

    equivalencias = {

        "FUNDAMENTALES_ACTIVO": "datos fundamentales",
        "ESTADISTICA": "análisis estadístico",
        "BACKTEST": "evaluación histórica del modelo",
        "HISTORICO": "historial financiero",
        "RADAR": "radar de inversión"
    }

    for identificador, nombre in equivalencias.items():

        texto = re.sub(

            rf"\b{identificador}\b",

            nombre,

            texto
        )

    # LAS REFERENCIAS NUMERADAS SE GENERAN EN PYTHON

    texto = re.sub(
        r"\[\d+\]",
        "",
        texto
    )

    return " ".join(texto.split())


# PROTEGER TEXTOS GENERADOS POR IA

def texto_ia(texto, evidencias, limite=400):

    texto = sustituir_referencias(
        texto,
        evidencias
    )

    texto = re.sub(
        r"https?://\S+",
        "",
        texto
    )

    texto = " ".join(texto.split())

    if not texto:
        return None

    # CONTROL CONSERVADOR DE CIFRAS GENERADAS
    #
    # Hasta disponer de validacion numerica especifica,
    # no publicar cifras generadas por el modelo como
    # si hubieran sido verificadas.
    #
    # Los datos calculados por Python no se modifican.

    if re.search(r"\d", texto):

        return None

    protegido = escapar_texto(texto)

    if len(protegido) <= limite:

        return protegido

    # EVITAR PUBLICAR EXPLICACIONES INCOMPLETAS

    frases = re.split(
        r"(?<=[.!?])\s+",
        texto
    )

    completas = []

    for frase in frases:

        if not re.search(r"[.!?]$", frase):
            break

        candidato = " ".join(
            completas + [frase]
        )

        if len(escapar_texto(candidato)) > limite:
            break

        completas.append(frase)

    if completas:

        return escapar_texto(
            " ".join(completas)
        )

    return None


# AGRUPAR CAMPOS SIN CORTAR INFORMACION

def agregar_bloques(
    embed,
    nombre,
    bloques,
    limite=1000
):

    acumulado = ""

    continuacion = False

    for bloque in bloques:

        if not bloque:
            continue

        candidato = (
            acumulado + "\n\n" + bloque
        ).strip()

        if len(candidato) > limite and acumulado:

            embed.add_field(

                name=(
                    nombre + " · continuación"
                    if continuacion
                    else nombre
                ),

                value=acumulado,

                inline=False
            )

            acumulado = bloque

            continuacion = True

        else:

            acumulado = candidato

    if acumulado:

        embed.add_field(

            name=(
                nombre + " · continuación"
                if continuacion
                else nombre
            ),

            value=acumulado,

            inline=False
        )


# CREAR INFORME PRINCIPAL

def crear_embed(informe):

    fidelity = informe.get("fidelity")

    mercado = informe.get("mercado")

    empresas = informe.get("empresas")

    calendario = informe.get("calendario")

    calendario_economico = informe.get(
        "calendario_economico"
    )

    ia = informe.get("analisis_ia") or {}

    evidencias = {

        evidencia["id"]: evidencia

        for evidencia in informe.get("evidencias", [])

        if evidencia.get("id")
    }

    fuentes = {}

    detalles_fuentes = {}

    textos_omitidos = False

    avisos_tendencias = False

    TEXTO_PENDIENTE = (
        "Explicación pendiente de contraste."
    )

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

            if not url_valida(url):
                continue

            if url not in fuentes:

                fuentes[url] = len(fuentes) + 1

                medio = evidencia.get("fuente")

                titulo = evidencia.get("titulo")

                fecha_publicacion = None

                if identificador == "FONDO":

                    medio = "Yahoo Finance"

                    titulo = (
                        "Serie diaria del fondo Fidelity (Yahoo Finance)"
                    )

                elif identificador == "MERCADO":

                    medio = "Yahoo Finance"

                    titulo = (
                        "Serie del ETF de referencia IWDA"
                    )

                elif identificador == "EMPRESAS":

                    medio = "iShares"

                    titulo = (
                        "Composición del ETF de referencia"
                    )

                elif identificador.startswith("EVENTO_"):

                    medio = evidencia.get("organismo")

                    titulo = evidencia.get("nombre")

                elif identificador == "HISTORICO":

                    medio = urlsplit(url).netloc

                    titulo = "Histórico de cotizaciones"

                elif identificador in (
                    "ESTADISTICA",
                    "BACKTEST"
                ):

                    medio = urlsplit(url).netloc

                    titulo = (
                        "Datos utilizados por el modelo estadístico"
                    )

                elif identificador.startswith((
                    "NOTICIA_",
                    "ACTIVO_NOTICIA_"
                )):

                    fecha_publicacion = (

                        evidencia.get("fecha")

                        or evidencia.get("fecha_publicacion")
                    )

                detalles_fuentes[url] = {

                    "medio": (
                        medio or urlsplit(url).netloc
                    ),

                    "titulo": (
                        titulo
                        or evidencia.get("tipo")
                        or "Información financiera"
                    ),

                    "fecha_publicacion": fecha_publicacion
                }

            referencia = f"[{fuentes[url]}]"

            if referencia not in referencias:

                referencias.append(referencia)

            if len(referencias) >= maximo:
                break

        return " ".join(referencias)

    # PROCESAR TEXTOS DE IA Y REGISTRAR OMISIONES

    def lectura_ia(texto, limite=400):

        nonlocal textos_omitidos

        resultado = texto_ia(
            texto,
            evidencias,
            limite
        )

        if resultado is None:

            if texto:
                textos_omitidos = True

            return TEXTO_PENDIENTE

        return resultado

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

    # FONDO Y ETF DE REFERENCIA
    embed.add_field(
        name="💶 Fidelity · Fondo",
        value=resumen_cotizacion(fidelity, registrar_fuentes(["FONDO"], 1), es_fondo=True)
        if fidelity else "⚠️ Observación diaria del fondo no disponible.",
        inline=True
    )

    embed.add_field(
        name="📊 IWDA · ETF de referencia",
        value=resumen_cotizacion(mercado, registrar_fuentes(["MERCADO"], 1))
        if mercado else "⚠️ Observación de IWDA no disponible.",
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

            lineas.append(

                f"**{nombre}:** ⚪ No disponible"
            )

            continue

        identificadores = [

            referencia

            for referencia in dato.get("fuentes", [])

            if referencia in evidencias
        ]

        direccion = dato.get(
            "direccion",
            "Evidencia insuficiente"
        )

        confianza = dato.get(
            "confianza",
            "Insuficiente"
        )

        # COMPROBAR LA CALIDAD DE LAS REFERENCIAS

        tiene_historico = any(

            identificador in {

                "HISTORICO",

                "ESTADISTICA",

                "BACKTEST"
            }

            for identificador in identificadores
        )

        tiene_contexto = any(

            evidencias[identificador].get(
                "uso_evidencia"
            ) == "Contexto estrategico"

            for identificador in identificadores
        )

        tiene_noticias = any(

            evidencias[identificador].get(
                "uso_evidencia"
            ) == "Actualidad financiera"

            for identificador in identificadores
        )

        suficientes = (

            tiene_historico or tiene_noticias
        )

        # NO JUSTIFICAR EL LARGO PLAZO CON NOTICIAS DIARIAS

        if clave == "largo_plazo":

            suficientes = (

                tiene_historico and tiene_contexto
            )

            if confianza == "Media":
                confianza = "Baja"

        if confianza == "Alta":

            confianza = "Media"

        if clave == "largo_plazo" and confianza == "Media":

            confianza = "Baja"

        referencias = ""

        if suficientes:

            referencias = registrar_fuentes(

                identificadores,

                maximo=3
            )

        if (

            not suficientes

            or not referencias

            or direccion == "Evidencia insuficiente"

            or confianza == "Insuficiente"
        ):

            direccion = "Evidencia insuficiente"

            confianza = "Insuficiente"

            referencias = ""

            avisos_tendencias = True

        emoji = emoji_tendencia(direccion)

        lineas.append(

            f"**{nombre}:** {emoji} {direccion}"

            f" · {confianza} {referencias}"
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

    if entrada:

        identificadores = [

            identificador

            for identificador in entrada.get("fuentes", [])

            if identificador in evidencias
        ]

        tiene_evidencias = any(

            identificador in {

                "HISTORICO",
                "ESTADISTICA",
                "BACKTEST",
                "EMPRESAS"
            }

            or evidencias[identificador].get(
                "uso_evidencia"
            ) in {

                "Actualidad financiera",

                "Contexto estrategico"
            }

            for identificador in identificadores
        )

        referencias = registrar_fuentes(

            identificadores,

            maximo=3
        )

        valoracion = entrada.get(

            "valoracion",

            "Evidencia insuficiente"
        )

        confianza = entrada.get(

            "confianza",

            "Insuficiente"
        )

        motivo = lectura_ia(
            entrada.get("motivo"), 450
        )

        if (

            not referencias

            or not tiene_evidencias

            or motivo == TEXTO_PENDIENTE

            or confianza == "Insuficiente"
        ):

            valoracion = "Evidencia insuficiente"

        if valoracion == "Evidencia insuficiente":

            texto_entrada = (

                "⚪ **Evidencia insuficiente**\n"

                "No existe una valoración de entrada "

                "suficientemente respaldada."
            )

        else:

            emoji = emojis_entrada.get(
                valoracion, "⚪"
            )

            if confianza == "Alta":
                confianza = "Media"

            texto_entrada = (

                f"**{emoji} {valoracion}**\n"

                f"**Horizonte:** {entrada.get('horizonte')}\n\n"

                f"**Motivo:** {motivo}\n\n"

                f"**Confianza:** {confianza} {referencias}"
            )

        embed.add_field(

            name="💶 Momento de entrada",

            value=texto_entrada,

            inline=False
        )

        if valoracion != "Evidencia insuficiente":

            detalles_entrada = []

            if valoracion in (

                "Mejor esperar",

                "Entrada desfavorable"
            ):

                esperar = lectura_ia(

                    entrada.get("que_esperar"),

                    350
                )

                detalles_entrada.append(

                    f"**¿A qué esperamos?** {esperar}"
                )

            revisar = lectura_ia(

                entrada.get("cuando_revisar"),

                350
            )

            condicion = lectura_ia(

                entrada.get("condicion_cambio"),

                350
            )

            riesgo = lectura_ia(

                entrada.get("riesgo"),

                250
            )

            detalles_entrada.extend([

                f"**¿Cuándo revisar?** {revisar}",

                f"**¿Qué cambiaría la valoración?** {condicion}",

                f"**Riesgo:** {riesgo}"
            ])

            agregar_bloques(

                embed,

                "🎯 Condiciones de seguimiento",

                detalles_entrada
            )

    else:

        embed.add_field(

            name="💶 Momento de entrada",

            value="⚠️ Valoración no disponible.",

            inline=False
        )

    # ANALISIS PARCIAL DE EMPRESAS

    if empresas:

        cobertura = empresas.get(
            "cobertura_renta_variable"
        )

        contribucion = empresas.get(
            "contribucion_parcial_pp"
        )

        periodo = empresas.get(
            "periodo_analizado"
        )

        analizadas = empresas.get(
            "posiciones_analizadas", 0
        )

        referencias = registrar_fuentes(

            ["EMPRESAS"],

            maximo=1
        )

        lineas_empresas = [

            f"**Empresas analizadas:** {analizadas}"
        ]

        if numero_valido(cobertura):

            cobertura_texto = (

                f"{cobertura:.2f}"

                .replace(".", ",")
            )

            lineas_empresas.append(

                f"**Cobertura de renta variable:** "

                f"{cobertura_texto} %"
            )

        if numero_valido(contribucion):

            contribucion_texto = (

                f"{contribucion:+.3f}"

                .replace(".", ",")
            )

            lineas_empresas.append(

                f"**Contribución parcial estimada:** "

                f"{contribucion_texto} pp "

                f"{emoji_variacion(contribucion)}"
            )

        if isinstance(periodo, (tuple, list)):

            if len(periodo) == 2:

                inicio = formato_fecha_hora(
                    periodo[0]
                )

                final = formato_fecha_hora(
                    periodo[1]
                )

                lineas_empresas.append(

                    f"**Periodo histórico:** {inicio} - {final}"
                )

        lineas_empresas.extend([

            "",

            "Estimación parcial con cierres históricos "

            "y pesos del ETF. No representa su "

            "rentabilidad completa.",

            f"Composición iShares {referencias}. "

            "Cotizaciones: Yahoo Finance."
        ])

        embed.add_field(

            name="🏢 Impacto de las principales empresas",

            value="\n".join(lineas_empresas),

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

            if identificador.startswith("NOTICIA_")

            and evidencias.get(

                identificador, {}

            ).get("uso_evidencia") == "Actualidad financiera"

            and url_valida(

                evidencias[identificador].get("enlace")
            )
        ]

        if not identificadores:
            continue

        referencias = registrar_fuentes(

            identificadores,

            maximo=2
        )

        if not referencias:
            continue

        emoji = emojis_impacto.get(

            clave.get("impacto"),

            "🟡"
        )

        titulo = lectura_ia(
            clave.get("titulo"), 120
        )

        explicacion = lectura_ia(

            clave.get("explicacion"),

            400
        )

        # CONSERVAR EL TITULAR ORIGINAL SI LA IA
        # INCLUYE AFIRMACIONES NUMERICAS NO VALIDADAS

        if (

            titulo == TEXTO_PENDIENTE

            or explicacion == TEXTO_PENDIENTE
        ):

            evidencia = evidencias[
                identificadores[0]
            ]

            titulo = texto_seguro(

                evidencia.get("titulo"),

                180
            )

            claves.append(

                f"**📰 {titulo}**\n"

                "Interpretación de IA pendiente de contraste. "

                f"{referencias}"
            )

        else:

            claves.append(

                f"**{emoji} {titulo}**\n"

                f"{explicacion} {referencias}"
            )

    if claves:

        agregar_bloques(

            embed,

            "📰 Claves del mercado · Interpretación IA",

            claves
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

    # CALENDARIO ECONOMICO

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

            organismo = evento.get("organismo")

            bandera = banderas.get(
                organismo, "🌍"
            )

            nombre = texto_seguro(

                evento.get("nombre"),

                120
            )

            fecha = formato_fecha_hora(
                evento.get("fecha")
            )

            if not evento.get(
                "hora_confirmada", True
            ):

                fecha += " · Hora sin confirmar"

            impacto = (

                "🔴 Alto"

                if evento.get("impacto") == "Alto"

                else "🟡 Medio"
            )

            url = evento.get("fuente")

            enlace = (

                f" · [Fuente]({url})"

                if url_valida(url)

                else ""
            )

            lineas_eventos.append(

                f"**{bandera} {nombre}**\n"

                f"📅 {fecha}\n"

                f"Relevancia: {impacto}{enlace}"
            )

        if lineas_eventos:

            agregar_bloques(

                embed,

                "📅 Calendario económico",

                lineas_eventos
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

    # ACTUALIZACIONES Y ESTADO DEL MERCADO

    actualizacion = []

    if informe.get("corte"):
        corte = formato_fecha_hora(informe["corte"])
        actualizacion.append(f"**Corte del informe:** {corte}")
        generado = formato_fecha_hora(informe.get("fecha_generacion"))
        actualizacion.append(f"**Informe generado:** {generado}")

    if mercado and not mercado.get("corte"):

        hora = mercado.get(
            "hora_dato"
        ) or "Hora no disponible"

        actualizacion.append(

            f"**Última cotización ETF:** "

            f"{mercado.get('fecha')} · {hora}"
        )

        antiguedad = mercado.get(
            "antiguedad_minutos"
        )

        if numero_valido(antiguedad):

            if antiguedad >= 0:

                actualizacion.append(

                    f"**Antigüedad:** "

                    f"{antiguedad:.0f} min"
                )

            else:

                actualizacion.append(

                    "⚠️ Hora de cotización incoherente."
                )

        consulta = formato_fecha_hora(

            mercado.get("ultima_consulta")
        )

        actualizacion.append(

            f"**Consulta ETF:** {consulta}"
        )
    elif mercado:
        consulta = formato_fecha_hora(mercado.get("ultima_consulta"))
        actualizacion.append(f"**Consulta ETF:** {consulta}")

    if calendario:

        abierto = calendario.get("abierto")

        if abierto is True:

            estado = "🟢 Abierto"

        elif abierto is False:

            estado = "🔴 Cerrado"

        else:

            estado = "⚪ Sin verificar"

        actualizacion.append(

            f"**Mercado según calendario al corte:** {estado}"
        )

        if abierto is True:

            cierre = formato_fecha_hora(

                calendario.get("proximo_cierre")
            )

            actualizacion.append(

                f"**Cierre previsto:** {cierre}"
            )

        apertura = formato_fecha_hora(

            calendario.get("proxima_apertura")
        )

        actualizacion.append(

            f"**Próxima apertura ETF:** {apertura}"
        )

        url = calendario.get("fuente")

        if url_valida(url):

            actualizacion.append(

                f"[Calendario bursátil]({url})"
            )

    else:

        actualizacion.extend([

            "**Estado del mercado:** Sin verificar",

            "**Próxima apertura ETF:** Sin verificar"
        ])

    if fidelity:
        consulta = formato_fecha_hora(fidelity.get("ultima_consulta"))
        actualizacion.append(f"**Consulta fondo:** {consulta}")

    actualizacion.append(

        "**Horario:** España peninsular"
    )

    embed.add_field(

        name="🕒 Actualización",

        value="\n".join(actualizacion),

        inline=False
    )

    # FUENTES CONSULTADAS

    bloques_fuentes = []

    for url, numero in fuentes.items():

        detalles = detalles_fuentes[url]

        dominio = urlsplit(url).netloc.removeprefix(
            "www."
        )

        medio = texto_seguro(

            detalles.get("medio") or dominio,

            65
        )

        titulo = texto_seguro(

            detalles.get("titulo"),

            180
        )

        fecha = detalles.get(
            "fecha_publicacion"
        )

        bloque = (

            f"**[{numero}] {medio}**\n"

            f"{titulo}\n"
        )

        if fecha:

            bloque += (

                f"Publicación: "

                f"{formato_fecha_hora(fecha)}\n"
            )

        bloque += f"[Consultar fuente]({url})"

        bloques_fuentes.append(bloque)

    agregar_bloques(

        embed,

        "🔗 Fuentes consultadas",

        bloques_fuentes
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

            "Calendario económico incompleto."
        )

    if empresas:

        if empresas.get("formato_composicion") == "XML":

            avisos.append(

                "Composición XML sin ISIN individual; "

                "identificación mediante equivalencias "

                "controladas y metadatos de cotización."
            )

        aviso = empresas.get(
            "aviso_composicion"
        )

        if aviso:

            aviso_normalizado = aviso.casefold()

            if (

                empresas.get("formato_composicion") != "XML"

                or "no se pudo" in aviso_normalizado

                or "manualmente" in aviso_normalizado
            ):

                avisos.append(

                    texto_seguro(aviso, 650)
                )

        antiguedad = empresas.get(
            "antiguedad_composicion_dias"
        )

        if numero_valido(antiguedad) and antiguedad >= 3:

            avisos.append(

                f"Composición del ETF de hace "

                f"{antiguedad} días."
            )

        if empresas.get("errores_cotizaciones"):

            avisos.append(

                "Algunas cotizaciones de empresas "

                "no pudieron verificarse."
            )

    if mercado and not mercado.get("corte"):

        mercado_cerrado = (

            calendario is not None

            and calendario.get("abierto") is False
        )

        antiguedad = mercado.get(
            "antiguedad_minutos"
        )

        if not mercado.get("es_hoy"):

            avisos.append(

                "La cotización del ETF corresponde "

                "a una sesión anterior."
            )

        elif (

            numero_valido(antiguedad)

            and antiguedad > 30

            and not mercado_cerrado
        ):

            avisos.append(

                "Cotización con más de 30 minutos "

                "de antigüedad."
            )

    if informe.get("errores"):

        servicios = [

            str(error.get("servicio", "Desconocido"))

            for error in informe["errores"]

            if isinstance(error, dict)
        ]

        if servicios:

            avisos.append(

                "Servicios no disponibles: "

                + texto_seguro(

                    ", ".join(dict.fromkeys(servicios)),

                    350
                )
            )

        else:

            avisos.append(

                "Algunos servicios no han proporcionado datos."
            )

    fuentes_fallidas = [

        str(fuente.get("fuente", "Desconocida"))

        for fuente in informe.get("estado_fuentes", [])

        if fuente.get("estado") == "Error"
    ]

    if fuentes_fallidas:

        nombres = ", ".join(

            dict.fromkeys(fuentes_fallidas)
        )

        avisos.append(

            "Fuentes no disponibles: "

            + texto_seguro(nombres, 350)
        )

    if textos_omitidos:

        avisos.append(

            "Se han omitido textos de IA con cifras "

            "pendientes de contraste o formato incompleto."
        )

    if avisos_tendencias:

        avisos.append(

            "Una cotización diaria no basta para justificar "

            "una previsión de medio o largo plazo."
        )

    if not ia:

        avisos.append(

            "Análisis de inteligencia artificial no disponible."
        )

    avisos = list(
        dict.fromkeys(avisos)
    )

    if avisos:

        agregar_bloques(

            embed,

            "⚠️ Avisos",

            avisos
        )

    # PIE DEL INFORME

    embed.set_footer(

        text=(

            "WorldMarket AI | Confianza no validada "

            "| Previsiones, no certezas"
        )
    )

    return embed
