
import math

from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit

import discord

from ui.report_embed import (
    formato_porcentaje,
    texto_seguro,
    emoji_variacion
)


# CONFIGURACIÓN GENERAL

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

VERDE = 0x23A55A
ROJO = 0xED4245
AMARILLO = 0xF0B232
GRIS = 0x949BA4


# FORMATEAR FECHAS

def formato_fecha(valor):

    if not valor:
        return "No disponible"

    try:

        return date.fromisoformat(
            str(valor)[:10]
        ).strftime("%d/%m/%Y")

    except (ValueError, TypeError):

        return "No disponible"


# VALIDAR DATOS NUMÉRICOS

def numero_valido(valor):

    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


# FORMATEAR RENDIMIENTOS

def rendimiento_texto(valor):

    if not numero_valido(valor):

        return "No disponible"

    return (
        formato_porcentaje(valor)
        + " "
        + emoji_variacion(valor)
    )


# VALIDAR ENLACES DE LAS FUENTES

def url_valida(url):

    if not isinstance(url, str):

        return False

    try:

        partes = urlsplit(url)

        return (
            partes.scheme in ("http", "https")
            and bool(partes.netloc)
            and len(url) <= 250
            and not any(
                caracter in url
                for caracter in " ()<>\n\r\t"
            )
        )

    except ValueError:

        return False


# CREAR INFORME DEL RADAR DIARIO

def crear_radar_embed(informe):

    radar = informe.get("oportunidades") or {}

    activo = radar.get("destacado")

    ia = informe.get("analisis_ia") or {}

    entrada = ia.get("entrada_activo") or {}

    fecha = date.fromisoformat(
        informe["fecha_radar"]
    )

    siguiente = fecha + timedelta(days=1)

    generacion = datetime.fromisoformat(
        informe["fecha_generacion"]
    ).astimezone(ZONA_HORARIA)

    # PREPARAR EVIDENCIAS

    evidencias = {

        evidencia["id"]: evidencia

        for evidencia in informe.get(
            "evidencias", []
        )
    }

    fuentes = {}

    def registrar_fuentes(identificadores):

        referencias = []

        for identificador in identificadores or []:

            evidencia = evidencias.get(
                identificador
            )

            if not evidencia:

                continue

            datos = evidencia.get("datos") or {}

            if not isinstance(datos, dict):

                datos = {}

            posibles_urls = [

                evidencia.get("enlace"),

                datos.get("fuente"),

                evidencia.get("fuente")
            ]

            url = next(

                (
                    valor
                    for valor in posibles_urls
                    if url_valida(valor)
                ),

                None
            )

            if not url:

                continue

            if url not in fuentes:

                dominio = urlsplit(url).netloc

                medio = evidencia.get("fuente")

                if not medio or url_valida(medio):

                    medio = dominio.removeprefix(
                        "www."
                    )

                titulo = (

                    evidencia.get("titulo")

                    or evidencia.get("nombre")

                    or evidencia.get("tipo")

                    or "Informacion financiera"
                )

                fuentes[url] = {

                    "numero": len(fuentes) + 1,

                    "medio": medio,

                    "titulo": titulo
                }

            referencia = (
                f"[{fuentes[url]['numero']}]"
            )

            if referencia not in referencias:

                referencias.append(referencia)

        return " ".join(referencias)

    # CABECERA

    embed = discord.Embed(

        title="🎯 ACTIVO INTERESANTE DEL DÍA",

        description=fecha.strftime("%d/%m/%Y"),

        color=GRIS,

        timestamp=generacion
    )

    # VALIDAR LA VALORACIÓN DE ENTRADA

    valoracion = entrada.get(
        "valoracion",
        "Evidencia insuficiente"
    )

    confianza = entrada.get(
        "confianza",
        "Insuficiente"
    )

    identificadores = entrada.get("fuentes") or []

    referencias_activas = [

        identificador

        for identificador in identificadores

        if identificador in {
            "RADAR",
            "FUNDAMENTALES_ACTIVO"
        }

        or identificador.startswith(
            "ACTIVO_NOTICIA_"
        )
    ]

    fuentes_activo = registrar_fuentes(
        referencias_activas
    )

    referencias = registrar_fuentes(
        identificadores
    )

    valoracion_valida = (

        activo is not None

        and bool(fuentes_activo)

        and confianza in ("Alta", "Media")

        and valoracion in {

            "Entrada favorable",

            "Mejor esperar",

            "Entrada desfavorable"
        }
    )

    if not valoracion_valida:

        valoracion = "Evidencia insuficiente"

        confianza = "Insuficiente"

    # COLORES SEGÚN VALORACIÓN

    colores = {

        "Entrada favorable": VERDE,

        "Mejor esperar": AMARILLO,

        "Entrada desfavorable": ROJO,

        "Evidencia insuficiente": GRIS
    }

    emojis = {

        "Entrada favorable": "🟢",

        "Mejor esperar": "🟡",

        "Entrada desfavorable": "🔴",

        "Evidencia insuficiente": "⚪"
    }

    embed.color = colores[valoracion]

    # COMPROBAR DISPONIBILIDAD DEL ANÁLISIS

    if not radar or (activo and not ia):

        embed.add_field(

            name="⚠️ Análisis incompleto",

            value=(
                "No se ha podido completar el radar "
                "financiero. No debe interpretarse "
                "como ausencia de oportunidades."
            ),

            inline=False
        )

    elif not activo:

        embed.add_field(

            name="⚪ Sin activo destacado",

            value=(
                "No se ha identificado una oportunidad "
                "suficientemente respaldada entre los "
                "activos analizados."
            ),

            inline=False
        )

    else:

        nombre = texto_seguro(
            activo.get("nombre"), 100
        )

        simbolo = texto_seguro(
            activo.get("simbolo"), 25
        )

        embed.description = (

            f"**{nombre} ({simbolo})**\n"

            f"{emojis[valoracion]} {valoracion}\n"

            f"{fecha.strftime('%d/%m/%Y')}"
        )
        # ÚLTIMO PRECIO HISTÓRICO

        precio = activo.get("ultimo_precio_historico")

        divisa = activo.get("divisa", "")

        if numero_valido(precio) and precio > 0:

            precio_texto = (
                f"{precio:.2f}".replace(".", ",")
            )

            fecha_precio = formato_fecha(
                activo.get("fecha_ultimo_precio")
            )

            referencia_precio = registrar_fuentes(
                ["RADAR"]
            )

            embed.add_field(
                name="💵 Último precio histórico",
                value=(
                    f"**{precio_texto} {divisa}**\n"
                    f"Fecha: {fecha_precio} "
                    f"{referencia_precio}\n"
                    "No es una cotización en directo."
                ),
                inline=False
            )
        # COMPORTAMIENTO HISTÓRICO

        final = formato_fecha(
            activo.get("fecha")
        )

        periodos = [

            (
                "Semanal (5 sesiones)",
                "rendimiento_semana",
                "fecha_inicio_semana"
            ),

            (
                "Mensual (20 sesiones)",
                "rendimiento_mes",
                "fecha_inicio_mes"
            ),

            (
                "Trimestral (60 sesiones)",
                "rendimiento_trimestre",
                "fecha_inicio_trimestre"
            ),

            (
                "Anual (252 sesiones)",
                "rendimiento_anual",
                "fecha_inicio_anual"
            )
        ]

        lineas = []

        for etiqueta, clave, clave_fecha in periodos:

            rendimiento = activo.get(clave)

            if not numero_valido(rendimiento):

                continue

            inicio = formato_fecha(
                activo.get(clave_fecha)
            )

            lineas.append(

                f"**{etiqueta}:** "

                f"{rendimiento_texto(rendimiento)}\n"

                f"{inicio} - {final}"
            )

        if lineas:

            embed.add_field(

                name="📈 Rendimiento histórico en EUR",

                value="\n\n".join(lineas),

                inline=False
            )

        # VOLATILIDAD

        volatilidad = activo.get(
            "volatilidad"
        )

        nivel = activo.get(
            "nivel_volatilidad",
            "No determinado"
        )

        if numero_valido(volatilidad):

            nivel_emojis = {

                "Baja": "🟢",

                "Media": "🟡",

                "Alta": "🔴"
            }

            emoji = nivel_emojis.get(
                nivel, "⚪"
            )

            porcentaje = (
                f"{volatilidad:.1f}"
                .replace(".", ",")
            )

            embed.add_field(

                name="📊 Volatilidad y riesgo",

                value=(

                    f"**{emoji} {nivel}**\n"

                    f"Volatilidad anualizada: "
                    f"{porcentaje} %\n\n"

                    "Mide cuánto ha fluctuado "
                    "históricamente su precio. "

                    "No representa una pérdida máxima "
                    "ni garantiza su comportamiento futuro."
                ),

                inline=False
            )

        # ANÁLISIS FUNDAMENTAL DE LA EMPRESA

        fundamentales = (
            informe.get("fundamentales")
            or activo.get("fundamentales")
            or {}
        )

        metricas = fundamentales.get("metricas") or {}

        divisa_financiera = fundamentales.get(
            "divisa_financiera"
        )

        referencia_fundamental = registrar_fuentes(
            ["FUNDAMENTALES_ACTIVO"]
        )

        lineas_fundamentales = []

        # CRECIMIENTO Y RENTABILIDAD

        indicadores = [

            (
                "Crecimiento de ingresos",
                "crecimiento_ingresos_pct"
            ),

            (
                "Crecimiento de beneficios",
                "crecimiento_beneficios_pct"
            ),

            (
                "Margen de beneficio",
                "margen_beneficio_pct"
            ),

            (
                "Margen operativo",
                "margen_operativo_pct"
            )
        ]

        for etiqueta, clave in indicadores:

            valor = metricas.get(clave)

            if numero_valido(valor):

                lineas_fundamentales.append(

                    f"**{etiqueta}:** "

                    f"{formato_porcentaje(valor)}"
                )

        # MOSTRAR RENTABILIDAD EMPRESARIAL

        if lineas_fundamentales:

            embed.add_field(

                name="🏢 Crecimiento y rentabilidad",

                value=(
                    "\n".join(lineas_fundamentales)
                    + f"\n{referencia_fundamental}"
                ).strip(),

                inline=False
            )

        # VALORACIÓN EMPRESARIAL

        lineas_valoracion = []

        per_actual = metricas.get("per_actual")

        per_estimado = metricas.get("per_estimado")

        if numero_valido(per_actual) and per_actual > 0:

            lineas_valoracion.append(

                f"**PER actual:** {per_actual:.2f}x"
            )

        if numero_valido(per_estimado) and per_estimado > 0:

            lineas_valoracion.append(

                f"**PER estimado:** {per_estimado:.2f}x"
            )

        if lineas_valoracion:

            lineas_valoracion.append(

                "\nEl PER relaciona el precio de la "
                "accion con sus beneficios. "
                "El PER estimado utiliza previsiones."
            )

            embed.add_field(

                name="📐 Valoración empresarial",

                value=(
                    "\n".join(lineas_valoracion)
                    + f"\n{referencia_fundamental}"
                ).strip(),

                inline=False
            )

        # SITUACIÓN FINANCIERA

        lineas_financieras = []

        indicadores_financieros = [

            ("Deuda total", "deuda_total"),

            ("Efectivo disponible", "efectivo_total"),

            ("Flujo de caja libre", "flujo_caja_libre")
        ]

        for etiqueta, clave in indicadores_financieros:

            valor = metricas.get(clave)

            if numero_valido(valor):

                cantidad = (
                    f"{valor / 1000000:,.1f}"
                    .translate(str.maketrans(",.", ".,"))
                )

                divisa_texto = (
                    divisa_financiera
                    or "(divisa sin confirmar)"
                )

                lineas_financieras.append(

                    f"**{etiqueta}:** "

                    f"{cantidad} M {divisa_texto}"
                )

        if lineas_financieras:

            embed.add_field(

                name="💰 Situación financiera",

                value=(
                    "\n".join(lineas_financieras)
                    + f"\n{referencia_fundamental}"
                ).strip(),

                inline=False
            )

        # ACTUALIDAD DE LOS FUNDAMENTALES

        if metricas:

            trimestre = formato_fecha(

                fundamentales.get(
                    "ultimo_trimestre_declarado"
                )
            )

            cobertura = fundamentales.get(
                "cobertura_datos_pct"
            )

            informacion = [

                f"**Último trimestre fiscal:** {trimestre}"
            ]

            if numero_valido(cobertura):

                informacion.append(

                    f"**Cobertura de métricas:** "
                    f"{cobertura:.1f} %"
                )

            informacion.append(

                "Datos de proveedor secundario. "
                "Pendientes de contraste oficial."
            )

            embed.add_field(

                name="📋 Calidad de los datos financieros",

                value="\n".join(informacion),

                inline=False
            )

        # VALORACIÓN DE ENTRADA

        if valoracion_valida:

            motivo = texto_seguro(

                entrada.get("motivo"),

                400
            )

            embed.add_field(

                name="💶 Valoración del momento de entrada",

                value=(

                    f"**{emojis[valoracion]} "
                    f"{valoracion}**\n\n"

                    f"{motivo} {referencias}"
                ),

                inline=False
            )

            # CONDICIONES PARA RECONSIDERAR

            condiciones = []

            campos = [

                (
                    "¿A qué esperamos?",
                    "que_esperar"
                ),

                (
                    "¿Cuándo revisar?",
                    "cuando_revisar"
                ),

                (
                    "¿Qué cambiaría la valoración?",
                    "condicion_cambio"
                )
            ]

            for etiqueta, clave in campos:

                contenido = entrada.get(clave)

                if contenido:

                    condiciones.append(

                        f"**{etiqueta}**\n"

                        f"{texto_seguro(contenido, 200)}"
                    )

            if condiciones:

                embed.add_field(

                    name="🔎 Seguimiento de la oportunidad",

                    value="\n\n".join(condiciones),

                    inline=False
                )

            # RIESGO PRINCIPAL

            embed.add_field(

                name="⚠️ Riesgo principal",

                value=texto_seguro(

                    entrada.get("riesgo"),

                    250
                ),

                inline=False
            )

            # HORIZONTE Y CONFIANZA

            embed.add_field(

                name="🗓️ Horizonte",

                value=texto_seguro(

                    entrada.get("horizonte"),

                    100
                ),

                inline=True
            )

            embed.add_field(

                name="🛡️ Confianza",

                value=confianza,

                inline=True
            )

        else:

            embed.add_field(

                name="⚪ Valoración no concluyente",

                value=(

                    "El activo ha sido seleccionado "

                    "por el radar cuantitativo, pero "

                    "no existen evidencias suficientes "

                    "para respaldar una valoración "

                    "de entrada."
                ),

                inline=False
            )

        # NOTICIAS ESPECÍFICAS DEL ACTIVO

        noticias = []

        for evidencia in evidencias.values():

            identificador = evidencia["id"]

            if not identificador.startswith(
                "ACTIVO_NOTICIA_"
            ):

                continue

            if evidencia.get("uso_evidencia") != (
                "Actualidad financiera"
            ):

                continue

            referencia = registrar_fuentes(
                [identificador]
            )

            if not referencia:

                continue

            titulo = texto_seguro(

                evidencia.get("titulo"),

                130
            )

            resumen = texto_seguro(

                evidencia.get("resumen"),

                180
            )

            fecha_noticia = formato_fecha(
                evidencia.get("fecha")
            )

            noticias.append(

                f"**{titulo}**\n"

                f"{fecha_noticia}\n"

                f"{resumen} {referencia}"
            )

            if len(noticias) >= 3:

                break

        if noticias:

            embed.add_field(

                name="📰 Noticias del activo",

                value="\n\n".join(noticias),

                inline=False
            )

    # FUENTES FINANCIERAS

    bloque = ""

    for url, datos in fuentes.items():

        medio = texto_seguro(
            datos["medio"], 45
        )

        titulo = texto_seguro(
            datos["titulo"], 100
        )

        enlace = (

            f"**[{datos['numero']}] {medio}**\n"

            f"{titulo} · [Consultar fuente]({url})\n\n"
        )

        if bloque and len(bloque) + len(enlace) > 950:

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

    # INFORMACIÓN DE ACTUALIZACIÓN

    estado_cache = (

        "Informe diario almacenado"

        if informe.get("desde_cache")

        else "Consulta generada"
    )

    analizados = radar.get(
        "activos_analizados", "?"
    )

    totales = radar.get(
        "activos_totales", "?"
    )

    embed.add_field(

        name="🕒 Actualización",

        value=(

            f"**Análisis:** "

            f"{generacion.strftime('%d/%m/%Y %H:%M')}\n"

            f"**Próximo análisis diario:** "

            f"{siguiente.strftime('%d/%m/%Y')}, "

            "al solicitarlo.\n"

            f"**Activos analizados:** "

            f"{analizados}/{totales}\n"

            f"**Estado:** {estado_cache}"
        ),

        inline=False
    )

    # AVISOS

    if informe.get("errores"):

        embed.add_field(

            name="⚠️ Avisos",

            value=(

                "Algunos servicios financieros "

                "no han proporcionado datos. "

                "El análisis puede estar incompleto."
            ),

            inline=False
        )

    # PIE DEL INFORME

    embed.set_footer(

        text=(

            "WorldMarket AI | Radar diario | "

            "Confianza no validada estadísticamente | "

            "Previsiones, no certezas"
        )
    )

    return embed
