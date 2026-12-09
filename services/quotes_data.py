
import math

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


# IDENTIFICADORES DE EMPRESAS

SIMBOLOS = {
    "US67066G1040": "NVDA",
    "US0378331005": "AAPL",
    "US5949181045": "MSFT",
    "US0231351067": "AMZN",
    "US30303M1027": "META",
    "US11135F1012": "AVGO",
    "US88160R1014": "TSLA"
}

# AMPLIACIÓN DE EMPRESAS

SIMBOLOS.update({
    "US02079K3059": "GOOGL",
    "US02079K1079": "GOOG",
    "US46625H1005": "JPM",
    "US92826C8394": "V",
    "US0846707026": "BRK-B"
})

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# VALIDAR PRECIOS

def validar_precio(valor):

    valor = float(valor)

    if not math.isfinite(valor) or valor <= 0:
        raise ValueError("Precio incorrecto")

    return valor


# OBTENER PRECIOS DIARIOS

def obtener_cierres(simbolo, divisa, periodo="1mo"):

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

    cierres = historial["Close"].dropna().sort_index()

    hoy = datetime.now(ZONA_HORARIA).date()

    datos = {}

    for fecha, precio in cierres.items():

        # Excluir la sesión actual por ser provisional

        if fecha.date() >= hoy:
            continue

        datos[fecha.strftime("%Y-%m-%d")] = (
            validar_precio(precio)
        )

    if len(datos) < 2:
        raise ValueError("Historial insuficiente")

    return datos


# OBTENER TIPO DE CAMBIO DÓLAR-EURO

def obtener_cambio_usd():

    cambios = obtener_cierres(
        "EURUSD=X",
        "USD"
    )

    return {
        fecha: 1 / valor
        for fecha, valor in cambios.items()
    }


# OBTENER COTIZACIÓN DE UNA EMPRESA

def consultar_empresa(empresa, cambios):

    simbolo = SIMBOLOS.get(empresa["isin"])

    try:

        if not simbolo:
            raise ValueError("Simbolo no verificado")

        if empresa["divisa"] != "USD":
            raise ValueError("Divisa no admitida todavia")

        cierres = obtener_cierres(
            simbolo,
            "USD"
        )

        fechas = sorted(cierres.keys())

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
            "clave": clave_posicion(empresa),
            "correcto": True,
            "cotizacion": {
                "simbolo": simbolo,
                "precio_anterior": cierres[fecha_anterior],
                "precio_actual": cierres[fecha_actual],

                "eur_por_divisa_anterior": (
                    cambios[fecha_anterior]
                ),

                "eur_por_divisa_actual": (
                    cambios[fecha_actual]
                ),

                "fecha_anterior": fecha_anterior,
                "fecha_actual": fecha_actual,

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
            "clave": clave_posicion(empresa),
            "correcto": False,
            "empresa": empresa["nombre"],
            "error": str(error)
        }


# RECOPILAR COTIZACIONES

def obtener_cotizaciones(composicion):

    cambios = obtener_cambio_usd()

    empresas = [
        empresa
        for empresa in composicion["empresas"]
        if empresa["isin"] in SIMBOLOS
    ]

    cotizaciones = {}
    errores = []

    with ThreadPoolExecutor(max_workers=3) as executor:

        tareas = [
            executor.submit(
                consultar_empresa,
                empresa,
                cambios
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
        periodos.most_common(1)[0][0]
        if periodos else None
    )

    # CONSERVAR DATOS COMPARABLES

    for resultado in resultados:

        if not resultado["correcto"]:
            errores.append(resultado)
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

        cotizaciones[resultado["clave"]] = cotizacion

    return {
        "cotizaciones": cotizaciones,
        "total_obtenidas": len(cotizaciones),
        "errores": errores,
        "periodo_analizado": periodo_comun,

        "ultima_consulta": datetime.now(
            ZONA_HORARIA
        ).isoformat()
    }


# EJECUTAR ANÁLISIS DE EMPRESAS

def obtener_impacto_empresas():

    composicion = obtener_composicion()

    datos = obtener_cotizaciones(composicion)

    impacto = analizar_impacto(
        composicion,
        datos["cotizaciones"]
    )

    impacto["ultima_consulta"] = (
        datos["ultima_consulta"]
    )

    impacto["periodo_analizado"] = (
        datos["periodo_analizado"]
    )

    impacto["errores_cotizaciones"] = datos["errores"]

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
    # INFORMACIÓN SOBRE LA COMPOSICIÓN UTILIZADA

    impacto["composicion_desde_cache"] = (
        composicion.get("desde_cache", False)
    )

    impacto["antiguedad_composicion_dias"] = (
        composicion.get("antiguedad_composicion_dias")
    )

    impacto["ultima_descarga_composicion"] = (
        composicion.get("ultima_consulta")
    )

    impacto["aviso_composicion"] = (
        composicion.get("aviso_composicion")
    )

    impacto["url_descarga_composicion"] = (
        composicion.get("url_descarga")
    ) 
    return impacto
