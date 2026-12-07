
import math

from datetime import datetime, timezone

import yfinance as yf


# VALIDAR DATOS NUMÉRICOS

def numero_valido(valor):

    if valor is None or isinstance(valor, bool):
        return None

    try:

        valor = float(valor)

        if math.isfinite(valor):
            return valor

    except (ValueError, TypeError, OverflowError):
        pass

    return None


# CONVERTIR RATIOS A PORCENTAJES

def porcentaje(valor):

    valor = numero_valido(valor)

    if valor is None:
        return None

    return valor * 100


# CONVERTIR FECHAS DEL PROVEEDOR

def convertir_fecha(valor):

    valor = numero_valido(valor)

    if valor is None:
        return None

    try:

        return datetime.fromtimestamp(
            valor,
            tz=timezone.utc
        ).strftime("%Y-%m-%d")

    except (ValueError, OverflowError, OSError):
        return None


# OBTENER INFORMACIÓN FUNDAMENTAL

def obtener_fundamentales(simbolo):

    activo = yf.Ticker(simbolo)

    info = activo.get_info()

    if not info:
        raise ValueError("Informacion no disponible")

    if info.get("symbol") != simbolo:
        raise ValueError("Identidad del activo no confirmada")

    tipo = info.get("quoteType")

    resultado = {
        "simbolo": simbolo,
        "nombre": info.get("longName"),
        "tipo_activo": tipo,

        "ultima_consulta": datetime.now(
            timezone.utc
        ).isoformat(),

        "fuente": (
            f"https://finance.yahoo.com/quote/{simbolo}/"
        ),

        "fuente_financiera": (
            f"https://finance.yahoo.com/quote/{simbolo}/financials/"
        ),

        "fuente_balance": (
            f"https://finance.yahoo.com/quote/{simbolo}/balance-sheet/"
        ),

        "fuente_valoracion": (
            f"https://finance.yahoo.com/quote/{simbolo}/key-statistics/"
        ),

        "verificacion": (
            "Datos de proveedor secundario. "
            "Pendientes de contraste con informes oficiales."
        )
    }

    # DIFERENCIAR ETF Y EMPRESAS

    if tipo == "ETF":

        resultado.update({
            "estado": "Analisis fundamental de ETF pendiente",
            "categoria": info.get("category"),
            "gestora": info.get("fundFamily")
        })

        return resultado

    if tipo != "EQUITY":
        raise ValueError("Tipo de activo no admitido")

    # CRECIMIENTO Y RENTABILIDAD

    metricas = {

        "crecimiento_ingresos_pct": porcentaje(
            info.get("revenueGrowth")
        ),

        "crecimiento_beneficios_pct": porcentaje(
            info.get("earningsGrowth")
        ),

        "margen_beneficio_pct": porcentaje(
            info.get("profitMargins")
        ),

        "margen_operativo_pct": porcentaje(
            info.get("operatingMargins")
        ),

        "per_actual": numero_valido(
            info.get("trailingPE")
        ),

        "per_estimado": numero_valido(
            info.get("forwardPE")
        ),

        "deuda_total": numero_valido(
            info.get("totalDebt")
        ),

        "efectivo_total": numero_valido(
            info.get("totalCash")
        ),

        "flujo_caja_libre": numero_valido(
            info.get("freeCashflow")
        ),

        "beneficio_por_accion": numero_valido(
            info.get("trailingEps")
        ),

        "beneficio_por_accion_estimado": numero_valido(
            info.get("forwardEps")
        )
    }

    # CONTROL DE COBERTURA DE LOS DATOS

    disponibles = sum(
        valor is not None
        for valor in metricas.values()
    )

    cobertura = (
        disponibles / len(metricas)
    ) * 100

    resultado.update({

        "estado": "Datos fundamentales preliminares",

        "sector": info.get("sector"),
        "industria": info.get("industry"),

        "divisa_financiera": info.get(
            "financialCurrency"
        ),

        "divisa_cotizacion": info.get("currency"),

        "ultimo_trimestre_declarado": convertir_fecha(
            info.get("mostRecentQuarter")
        ),

        "ultimo_ejercicio_declarado": convertir_fecha(
            info.get("lastFiscalYearEnd")
        ),

        "metricas": metricas,

        "metricas_disponibles": disponibles,

        "metricas_totales": len(metricas),

        "cobertura_datos_pct": round(
            cobertura,
            2
        ),

        "datos_no_disponibles": [
            nombre
            for nombre, valor in metricas.items()
            if valor is None
        ]
    })

    return resultado
