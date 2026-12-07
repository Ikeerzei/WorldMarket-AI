
from datetime import datetime
from zoneinfo import ZoneInfo

from services.quotes_data import obtener_cierres

from analysis.trends import (
    calcular_variacion,
    calcular_volatilidad
)


# ACTIVOS DEL RADAR

ACTIVOS = {
    "NVDA": ("Nvidia", "Accion", "USD"),
    "AAPL": ("Apple", "Accion", "USD"),
    "MSFT": ("Microsoft", "Accion", "USD"),
    "AMZN": ("Amazon", "Accion", "USD"),
    "META": ("Meta", "Accion", "USD"),
    "AVGO": ("Broadcom", "Accion", "USD"),
    "TSLA": ("Tesla", "Accion", "USD"),

    "SXR8.DE": (
        "iShares Core S&P 500",
        "ETF",
        "EUR"
    ),

    "IUSN.DE": (
        "iShares MSCI World Small Cap",
        "ETF",
        "EUR"
    )
}

REFERENCIA = "IWDA.AS"

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# CLASIFICAR VOLATILIDAD

def clasificar_volatilidad(volatilidad):

    if volatilidad < 15:
        return "Baja"

    elif volatilidad < 30:
        return "Media"

    else:
        return "Alta"


# ANALIZAR UN ACTIVO

def analizar_activo(
    simbolo,
    configuracion,
    referencia,
    cambios
):

    nombre, tipo, divisa = configuracion

    cierres = obtener_cierres(
        simbolo,
        divisa,
        periodo="6mo"
    )

    # CONVERTIR LOS PRECIOS A EUROS

    if divisa == "USD":

        cierres = {
            fecha: precio / cambios[fecha]
            for fecha, precio in cierres.items()
            if fecha in cambios
        }

    # COMPARAR FECHAS EQUIVALENTES

    fechas = sorted(
        set(cierres) & set(referencia)
    )

    if len(fechas) < 61:
        raise ValueError("Historial insuficiente")

    if fechas[-1] != max(referencia):
        raise ValueError("Cotizacion desactualizada")

    fechas = fechas[-61:]

    precios = [
        cierres[fecha]
        for fecha in fechas
    ]

    precios_referencia = [
        referencia[fecha]
        for fecha in fechas
    ]

    # RENTABILIDADES HISTÓRICAS

    rendimiento_mes = calcular_variacion(
        precios[-21],
        precios[-1]
    )

    rendimiento_trimestre = calcular_variacion(
        precios[0],
        precios[-1]
    )

    rendimiento_referencia = calcular_variacion(
        precios_referencia[0],
        precios_referencia[-1]
    )

    rendimiento_relativo = (
        rendimiento_trimestre
        - rendimiento_referencia
    )

    # VOLATILIDAD HISTÓRICA

    volatilidad = calcular_volatilidad(precios)

    # DETECTAR SEÑALES FAVORABLES

    senal_positiva = (
        rendimiento_mes > 0
        and rendimiento_trimestre > 0
        and rendimiento_relativo > 0
    )

    # PUNTUACIÓN INTERNA PROVISIONAL

    puntuacion = (
        rendimiento_relativo
        / max(volatilidad, 1)
    )

    return {
        "nombre": nombre,
        "simbolo": simbolo,
        "tipo": tipo,

        "rendimiento_mes": rendimiento_mes,
        "rendimiento_trimestre": rendimiento_trimestre,
        "rendimiento_relativo": rendimiento_relativo,

        "volatilidad": volatilidad,

        "nivel_volatilidad": (
            clasificar_volatilidad(volatilidad)
        ),

        "senal_positiva": senal_positiva,
        "puntuacion": puntuacion,

        "fecha": fechas[-1],
        "fecha_inicio_mes": fechas[-21],
        "fecha_inicio_trimestre": fechas[0],

        "fuente": (
            f"https://finance.yahoo.com/quote/{simbolo}/history/"
        ),

        "fuente_referencia": (
            "https://finance.yahoo.com/quote/IWDA.AS/history/"
        ),

        "fuente_divisa": (
            "https://finance.yahoo.com/quote/EURUSD=X/"
            if divisa == "USD" else None
        )
    }


# BUSCAR ACTIVOS INTERESANTES

def buscar_oportunidades():

    resultados = []
    errores = []

    referencia = obtener_cierres(
        REFERENCIA,
        "EUR",
        periodo="6mo"
    )

    hoy = datetime.now(ZONA_HORARIA).date()

    fecha_referencia = datetime.fromisoformat(
        max(referencia)
    ).date()

    if (hoy - fecha_referencia).days > 7:

        raise ValueError(
            "Referencia del mercado desactualizada"
        )

    try:

        cambios = obtener_cierres(
            "EURUSD=X",
            "USD",
            periodo="6mo"
        )

    except Exception:

        cambios = {}

    for simbolo, configuracion in ACTIVOS.items():

        try:

            resultado = analizar_activo(
                simbolo,
                configuracion,
                referencia,
                cambios
            )

            resultados.append(resultado)

        except Exception as error:

            errores.append({
                "simbolo": simbolo,
                "error": str(error)
            })

    candidatos = [
        activo
        for activo in resultados
        if activo["senal_positiva"]
    ]

    candidatos.sort(
        key=lambda activo: activo["puntuacion"],
        reverse=True
    )

    destacado = (
        candidatos[0]
        if candidatos else None
    )

    return {
        "destacado": destacado,
        "activos_analizados": len(resultados),
        "activos_totales": len(ACTIVOS),
        "candidatos": candidatos,
        "resultados": resultados,
        "errores": errores,

        "ultima_consulta": datetime.now(
            ZONA_HORARIA
        ).isoformat(),

        "tipo_analisis": (
            "Seleccion cuantitativa historica, "
            "no prediccion validada"
        )
    }
