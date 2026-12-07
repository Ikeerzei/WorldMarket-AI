
import math
from datetime import datetime
from zoneinfo import ZoneInfo

import yfinance as yf


# CONFIGURACIÓN FINANCIERA

FIDELITY_ISIN = "IE00BYX5NX33"
FIDELITY_TICKER = "0P0001CLDK.F"
MSCI_WORLD_ETF = "IWDA.AS"

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# VALIDACIÓN DE PRECIOS

def validar_precio(precio):

    precio = float(precio)

    if not math.isfinite(precio) or precio <= 0:
        raise ValueError("Precio financiero incorrecto")

    return precio


# OBTENCIÓN DE DATOS

def obtener_datos(ticker, intradia=False):

    activo = yf.Ticker(ticker)

    historial = activo.history(
        period="1mo",
        interval="1d",
        auto_adjust=False,
        timeout=15
    )

    if historial.empty:
        raise ValueError(f"No hay datos para {ticker}")

    cierres = historial["Close"].dropna().sort_index()

    if len(cierres) < 2:
        raise ValueError("Historial insuficiente")

    ultimo_valor = validar_precio(cierres.iloc[-1])
    valor_anterior = validar_precio(cierres.iloc[-2])

    fecha_dato = cierres.index[-1]
    fecha_anterior = cierres.index[-2]

    hora_dato = None
    antiguedad_minutos = None

    tipo_dato = "Último valor diario disponible"

    # CONSULTA INTRADÍA DEL ETF

    if intradia:

        historial_intradia = activo.history(
            period="5d",
            interval="5m",
            auto_adjust=False,
            timeout=15
        )

        precios = (
            historial_intradia["Close"]
            .dropna()
            .sort_index()
        )

        if precios.empty:
            raise ValueError("Datos intradía no disponibles")

        fecha_dato = precios.index[-1]

        if fecha_dato.tzinfo is None:
            raise ValueError("Zona horaria desconocida")

        ultimo_valor = validar_precio(precios.iloc[-1])

        anteriores = cierres[
            cierres.index.date < fecha_dato.date()
        ]

        if anteriores.empty:
            raise ValueError("Cierre anterior no disponible")

        valor_anterior = validar_precio(anteriores.iloc[-1])
        fecha_anterior = anteriores.index[-1]

        fecha_local = fecha_dato.tz_convert(ZONA_HORARIA)

        hora_dato = fecha_local.strftime("%H:%M")

        tipo_dato = "Referencia ETF - intervalo de 5 minutos"

    # COMPROBAR DIVISA

    metadata = activo.get_history_metadata()

    if metadata.get("currency") != "EUR":
        raise ValueError("Divisa EUR no confirmada")

    # CALCULAR VARIACIÓN

    variacion = (
        (ultimo_valor - valor_anterior)
        / valor_anterior
    ) * 100

    ahora = datetime.now(ZONA_HORARIA)

    if intradia:
        antiguedad_minutos = round(
            (ahora - fecha_local.to_pydatetime())
            .total_seconds() / 60,
            1
        )

    # COMPROBAR FECHA DE LOS DATOS

    es_hoy = fecha_dato.date() == ahora.date()

    if es_hoy:
        estado = "Dato correspondiente a hoy"
    else:
        estado = "Dato de una sesión anterior"

    # RESULTADO FINAL

    return {
        "ticker": ticker,
        "divisa": "EUR",
        "ultimo_valor": ultimo_valor,
        "valor_anterior": valor_anterior,
        "variacion": variacion,
        "fecha": fecha_dato.strftime("%d/%m/%Y"),
        "fecha_anterior": fecha_anterior.strftime("%d/%m/%Y"),
        "hora_dato": hora_dato,
        "ultima_consulta": ahora.strftime("%d/%m/%Y %H:%M:%S"),
        "antiguedad_minutos": antiguedad_minutos,
        "es_hoy": es_hoy,
        "estado": estado,
        "tipo_dato": tipo_dato,
        "proxima_actualizacion": "Horario exacto no confirmado",
        "fuente": f"https://finance.yahoo.com/quote/{ticker}/history/"
    }


# OBTENER DATOS DEL FONDO FIDELITY

def obtener_fidelity():

    return obtener_datos(
        FIDELITY_TICKER,
        intradia=False
    )


# OBTENER REFERENCIA INTRADÍA DEL MSCI WORLD

def obtener_msci_world():

    return obtener_datos(
        MSCI_WORLD_ETF,
        intradia=True
    )


# OBTENER HISTORIAL DEL MSCI WORLD

def obtener_historial_msci():

    activo = yf.Ticker(MSCI_WORLD_ETF)

    historial = activo.history(
        period="max",
        interval="1d",
        auto_adjust=True,
        timeout=15
    )

    if historial.empty:
        raise ValueError("Historial no disponible")

    if activo.get_history_metadata().get("currency") != "EUR":
        raise ValueError("Divisa EUR no confirmada")

    cierres = historial["Close"].dropna().sort_index()

    # Excluir la sesión de hoy para no utilizar
    # un cierre que todavía puede ser provisional

    hoy = datetime.now(ZONA_HORARIA).date()

    cierres = cierres[cierres.index.date < hoy]

    if len(cierres) < 21:
        raise ValueError("Historial insuficiente")

    return {
        "ticker": MSCI_WORLD_ETF,
        "divisa": "EUR",
        "precios": [
            validar_precio(precio)
            for precio in cierres
        ],
        "fechas": [
            fecha.strftime("%Y-%m-%d")
            for fecha in cierres.index
        ],
        "fecha": cierres.index[-1].strftime("%d/%m/%Y"),
        "fecha_inicio": cierres.index[0].strftime("%d/%m/%Y"),
        "sesiones_disponibles": len(cierres),
        "fuente": (
            "https://finance.yahoo.com/quote/IWDA.AS/history/"
        )
    }

