
import math
import logging
import re
import unicodedata

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor

import yfinance as yf

from services.holdings_data import obtener_composicion

from analysis.company_analysis import (
    clave_posicion,
    analizar_impacto
)


# CONFIGURACION GENERAL

logger = logging.getLogger(__name__)

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

MAX_TRABAJADORES = 3


# IDENTIFICADORES DE EMPRESAS MEDIANTE ISIN

SIMBOLOS = {

    "US67066G1040": "NVDA",
    "US0378331005": "AAPL",
    "US5949181045": "MSFT",
    "US0231351067": "AMZN",
    "US30303M1027": "META",
    "US11135F1012": "AVGO",
    "US88160R1014": "TSLA",
    "US02079K3059": "GOOGL",
    "US02079K1079": "GOOG",
    "US46625H1005": "JPM",
    "US92826C8394": "V",
    "US0846707026": "BRK-B"
}


# EQUIVALENCIAS CONTROLADAS PARA EL XML OFICIAL

REGISTRO_XML = {

    "AAPL": {
        "simbolo": "AAPL",
        "nombres": ["APPLE", "APPLE INC"]
    },

    "MSFT": {
        "simbolo": "MSFT",
        "nombres": ["MICROSOFT", "MICROSOFT CORP"]
    },

    "NVDA": {
        "simbolo": "NVDA",
        "nombres": ["NVIDIA", "NVIDIA CORP"]
    },

    "AMZN": {
        "simbolo": "AMZN",
        "nombres": ["AMAZON.COM INC"]
    },

    "GOOGL": {
        "simbolo": "GOOGL",
        "nombres": ["ALPHABET CLASS A", "ALPHABET INC CLASS A"]
    },

    "GOOG": {
        "simbolo": "GOOG",
        "nombres": ["ALPHABET CLASS C", "ALPHABET INC CLASS C"]
    },

    "META": {
        "simbolo": "META",
        "nombres": ["META PLATFORMS CLASS A", "META PLATFORMS INC CLASS A"]
    },

    "AVGO": {
        "simbolo": "AVGO",
        "nombres": ["BROADCOM INC", "BROADCOM"]
    },

    "TSLA": {
        "simbolo": "TSLA",
        "nombres": ["TESLA INC", "TESLA"]
    },

    "JPM": {
        "simbolo": "JPM",
        "nombres": ["JPMORGAN CHASE & CO"]
    },

    "V": {
        "simbolo": "V",
        "nombres": ["VISA CLASS A", "VISA INC CLASS A"]
    },

    "BRK B": {
        "simbolo": "BRK-B",
        "nombres": ["BERKSHIRE HATHAWAY INC CLASS B"]
    },

    "BRK.B": {
        "simbolo": "BRK-B",
        "nombres": ["BERKSHIRE HATHAWAY INC CLASS B"]
    },

    "BRK-B": {
        "simbolo": "BRK-B",
        "nombres": ["BERKSHIRE HATHAWAY INC CLASS B"]
    }
}


# MERCADOS DE COTIZACION ESPERADOS

BOLSAS = {

    "AAPL": "NASDAQ",
    "MSFT": "NASDAQ",
    "NVDA": "NASDAQ",
    "AMZN": "NASDAQ",
    "GOOGL": "NASDAQ",
    "GOOG": "NASDAQ",
    "META": "NASDAQ",
    "AVGO": "NASDAQ",
    "TSLA": "NASDAQ",

    "JPM": "NYSE",
    "V": "NYSE",
    "BRK-B": "NYSE"
}


# IDENTIFICADORES DEL PROVEEDOR FINANCIERO

CODIGOS_BOLSAS = {

    "NASDAQ": {
        "NMS",
        "NGM",
        "NCM",
        "NASDAQ"
    },

    "NYSE": {
        "NYQ",
        "NYSE"
    }
}


# NORMALIZAR NOMBRES

def normalizar_nombre(nombre):

    texto = unicodedata.normalize(
        "NFKD",
        str(nombre or "")
    )

    texto = "".join(
        caracter
        for caracter in texto
        if not unicodedata.combining(caracter)
    )

    texto = re.sub(
        r"[^A-Z0-9]+",
        " ",
        texto.upper()
    )

    return " ".join(texto.split())


# IDENTIFICAR LA EMPRESA

def resolver_simbolo(empresa, permitir_xml=False):

    divisa = str(
        empresa.get("divisa") or ""
    ).strip().upper()

    if divisa != "USD":
        return None

    isin = str(
        empresa.get("isin") or ""
    ).strip().upper()

    # PRIORIZAR IDENTIFICADORES ISIN

    if isin:

        return SIMBOLOS.get(isin)

    # SOLO PERMITIR EQUIVALENCIAS PARA EL XML

    if not permitir_xml:
        return None

    ticker = str(
        empresa.get("ticker") or ""
    ).strip().upper()

    registro = REGISTRO_XML.get(ticker)

    if not registro:
        return None

    nombre = normalizar_nombre(
        empresa.get("nombre")
    )

    nombres_validos = {

        normalizar_nombre(alias)

        for alias in registro["nombres"]
    }

    if nombre not in nombres_validos:
        return None

    return registro["simbolo"]


# PREPARAR UNA COPIA PARA EL ANALISIS

def preparar_composicion(composicion):

    permitir_xml = (
        composicion.get("formato") == "XML"
    )

    empresas = []

    for original in composicion["empresas"]:

        empresa = original.copy()

        simbolo = resolver_simbolo(
            empresa,
            permitir_xml
        )

        if simbolo and permitir_xml:

            bolsa_esperada = BOLSAS.get(simbolo)

            if bolsa_esperada and not empresa.get("bolsa"):

                empresa["bolsa"] = bolsa_esperada

                empresa["origen_bolsa"] = (
                    "Registro interno de equivalencias. "
                    "Pendiente de comprobacion con Yahoo Finance."
                )

        empresas.append(empresa)

    return {

        **composicion,

        "empresas": empresas
    }


# VALIDAR PRECIOS

def validar_precio(valor):

    valor = float(valor)

    if not math.isfinite(valor) or valor <= 0:

        raise ValueError("Precio incorrecto")

    return valor


# OBTENER PRECIOS DIARIOS

def obtener_cierres(
    simbolo,
    divisa,
    periodo="1mo",
    bolsa=None
):

    activo = yf.Ticker(simbolo)

    historial = activo.history(

        period=periodo,

        interval="1d",

        auto_adjust=True,

        timeout=15
    )

    if historial.empty:

        raise ValueError("Historial no disponible")

    metadata = activo.get_history_metadata()

    if metadata.get("currency") != divisa:

        raise ValueError("Divisa no confirmada")

    # VERIFICAR IDENTIDAD DEL ACTIVO

    if bolsa is not None:

        simbolo_proveedor = str(
            metadata.get("symbol") or ""
        ).upper()

        if simbolo_proveedor != simbolo.upper():

            raise ValueError(
                "El proveedor devuelve otro simbolo"
            )

        if metadata.get("instrumentType") != "EQUITY":

            raise ValueError(
                "El instrumento no es una accion"
            )

        mercado = str(
            metadata.get("exchangeName") or ""
        ).upper()

        if mercado not in CODIGOS_BOLSAS.get(
            bolsa, set()
        ):

            raise ValueError(
                "Mercado de cotizacion no confirmado"
            )

    # OBTENER CIERRES VALIDOS

    cierres = (
        historial["Close"]
        .dropna()
        .sort_index()
    )

    hoy = datetime.now(ZONA_HORARIA).date()

    datos = {}

    for fecha, precio in cierres.items():

        # EXCLUIR LA SESION ACTUAL

        if fecha.date() >= hoy:
            continue

        datos[fecha.strftime("%Y-%m-%d")] = (
            validar_precio(precio)
        )

    if len(datos) < 2:

        raise ValueError("Historial insuficiente")

    return datos


# OBTENER TIPO DE CAMBIO DOLAR-EURO

def obtener_cambio_usd():

    cambios = obtener_cierres(
        "EURUSD=X",
        "USD"
    )

    return {

        fecha: 1 / valor

        for fecha, valor in cambios.items()
    }


# OBTENER COTIZACION DE UNA EMPRESA

def consultar_empresa(
    empresa,
    cambios,
    permitir_xml=False
):

    clave = clave_posicion(empresa)

    try:

        simbolo = resolver_simbolo(
            empresa,
            permitir_xml
        )

        if not simbolo:

            raise ValueError(
                "Simbolo no identificado"
            )

        bolsa = BOLSAS.get(simbolo)

        if not bolsa:

            raise ValueError(
                "Mercado esperado desconocido"
            )

        cierres = obtener_cierres(

            simbolo,

            "USD",

            bolsa=bolsa
        )

        fechas = sorted(cierres)

        fecha_anterior = fechas[-2]

        fecha_actual = fechas[-1]

        if (

            fecha_anterior not in cambios

            or fecha_actual not in cambios
        ):

            raise ValueError(
                "Tipos de cambio no disponibles"
            )

        return {

            "clave": clave,

            "correcto": True,

            "cotizacion": {

                "simbolo": simbolo,

                "bolsa": bolsa,

                "divisa": "USD",

                "precio_anterior": (
                    cierres[fecha_anterior]
                ),

                "precio_actual": (
                    cierres[fecha_actual]
                ),

                "eur_por_divisa_anterior": (
                    cambios[fecha_anterior]
                ),

                "eur_por_divisa_actual": (
                    cambios[fecha_actual]
                ),

                "fecha_anterior": fecha_anterior,

                "fecha_actual": fecha_actual,

                "tipo_precio": (
                    "Cierre historico ajustado"
                ),

                "identificacion": (

                    "ISIN y metadatos de cotizacion"

                    if empresa.get("isin")

                    else

                    "Ticker, nombre, divisa y "
                    "metadatos de cotizacion"
                ),

                "fuente": (
                    f"https://finance.yahoo.com/quote/{simbolo}/"
                ),

                "fuente_divisa": (
                    "https://finance.yahoo.com/quote/EURUSD=X/"
                )
            }
        }

    except Exception as error:

        return {

            "clave": clave,

            "correcto": False,

            "empresa": empresa["nombre"],

            "error": str(error)
        }


# RECOPILAR COTIZACIONES

def obtener_cotizaciones(composicion):

    composicion_analisis = preparar_composicion(
        composicion
    )

    permitir_xml = (
        composicion.get("formato") == "XML"
    )

    cambios = obtener_cambio_usd()

    candidatas = []

    for empresa in composicion_analisis["empresas"]:

        simbolo = resolver_simbolo(
            empresa,
            permitir_xml
        )

        if simbolo and all(clave_posicion(empresa)):

            candidatas.append(empresa)

    # EVITAR IDENTIFICADORES DUPLICADOS

    conteo_simbolos = Counter(

        resolver_simbolo(empresa, permitir_xml)

        for empresa in candidatas
    )

    conteo_claves = Counter(

        clave_posicion(empresa)

        for empresa in composicion_analisis["empresas"]
    )

    empresas = []

    errores = []

    for empresa in candidatas:

        simbolo = resolver_simbolo(
            empresa,
            permitir_xml
        )

        clave = clave_posicion(empresa)

        if (

            conteo_simbolos[simbolo] != 1

            or conteo_claves[clave] != 1
        ):

            errores.append({

                "clave": clave,

                "empresa": empresa["nombre"],

                "error": "Identificacion ambigua"
            })

            continue

        empresas.append(empresa)

    peso_identificado = math.fsum(

        empresa["peso"]

        for empresa in empresas
    )

    logger.info(

        "EMPRESAS | Identificadas: %s/%s | "
        "Peso potencial: %.2f %%",

        len(empresas),

        len(composicion_analisis["empresas"]),

        peso_identificado
    )

    if not empresas:

        raise RuntimeError(
            "No se han identificado empresas compatibles"
        )

    cotizaciones = {}

    # CONSULTAR EMPRESAS SIMULTANEAMENTE

    with ThreadPoolExecutor(
        max_workers=MAX_TRABAJADORES
    ) as executor:

        tareas = [

            executor.submit(

                consultar_empresa,

                empresa,

                cambios,

                permitir_xml
            )

            for empresa in empresas
        ]

        resultados = [
            tarea.result()
            for tarea in tareas
        ]

    # IDENTIFICAR PERIODOS COMPARABLES

    periodos = Counter(

        (
            resultado["cotizacion"]["fecha_anterior"],

            resultado["cotizacion"]["fecha_actual"]
        )

        for resultado in resultados

        if resultado["correcto"]
    )

    periodo_comun = (

        max(

            periodos,

            key=lambda periodo: (
                periodos[periodo],
                periodo
            )
        )

        if periodos else None
    )

    # CONSERVAR DATOS COMPARABLES

    for resultado in resultados:

        if not resultado["correcto"]:

            errores.append(resultado)

            logger.warning(

                "Cotizacion descartada: %s | %s",

                resultado.get("empresa"),

                resultado.get("error")
            )

            continue

        cotizacion = resultado["cotizacion"]

        periodo = (

            cotizacion["fecha_anterior"],

            cotizacion["fecha_actual"]
        )

        if periodo != periodo_comun:

            errores.append({

                "clave": resultado["clave"],

                "error": "Fechas no comparables"
            })

            continue

        cotizaciones[resultado["clave"]] = (
            cotizacion
        )

    if not cotizaciones:

        raise RuntimeError(
            "No se han obtenido cotizaciones comparables"
        )

    logger.info(

        "EMPRESAS | Cotizaciones validas: %s/%s | "
        "Periodo: %s",

        len(cotizaciones),

        len(empresas),

        periodo_comun
    )

    return {

        "cotizaciones": cotizaciones,

        "total_obtenidas": len(cotizaciones),

        "total_identificadas": len(empresas),

        "peso_identificado": round(
            peso_identificado,
            4
        ),

        "errores": errores,

        "periodo_analizado": periodo_comun,

        "composicion_analisis": composicion_analisis,

        "ultima_consulta": datetime.now(
            ZONA_HORARIA
        ).isoformat()
    }


# EJECUTAR ANALISIS DE EMPRESAS

def obtener_impacto_empresas():

    composicion = obtener_composicion()

    datos = obtener_cotizaciones(composicion)

    impacto = analizar_impacto(

        datos["composicion_analisis"],

        datos["cotizaciones"]
    )

    impacto["ultima_consulta"] = (
        datos["ultima_consulta"]
    )

    impacto["periodo_analizado"] = (
        datos["periodo_analizado"]
    )

    impacto["errores_cotizaciones"] = (
        datos["errores"]
    )

    impacto["total_identificadas"] = (
        datos["total_identificadas"]
    )

    impacto["peso_identificado"] = (
        datos["peso_identificado"]
    )

    impacto["fuente_composicion"] = (
        composicion["fuente"]
    )

    impacto["fuentes_cotizaciones"] = sorted({

        enlace

        for cotizacion in datos["cotizaciones"].values()

        for enlace in [

            cotizacion["fuente"],

            cotizacion["fuente_divisa"]
        ]
    })

    # INFORMACION DE LA COMPOSICION

    impacto["composicion_desde_cache"] = (
        composicion.get("desde_cache", False)
    )

    impacto["antiguedad_composicion_dias"] = (
        composicion.get("antiguedad_composicion_dias")
    )

    impacto["ultima_descarga_composicion"] = (
        composicion.get("ultima_consulta")
    )

    impacto["formato_composicion"] = (
        composicion.get("formato", "CSV")
    )

    impacto["url_descarga_composicion"] = (
        composicion.get("url_descarga")
    )

    aviso = composicion.get("aviso_composicion")

    if composicion.get("formato") == "XML":

        aviso_adicional = (
            "Identificacion de empresas mediante "
            "equivalencias controladas y metadatos de Yahoo. "
            "No se dispone de ISIN individual en el XML."
        )

        aviso = (

            aviso + " " + aviso_adicional

            if aviso else aviso_adicional
        )

    impacto["aviso_composicion"] = aviso

    impacto["limitacion_analisis"] = (
        "Contribucion historica parcial estimada "
        "con los pesos disponibles del ETF. "
        "No representa el rendimiento completo "
        "del indice ni del fondo Fidelity."
    )

    return impacto
