import math
from datetime import datetime
from zoneinfo import ZoneInfo
from services.fundamentals_data import obtener_fundamentales
from services.quotes_data import obtener_cierres
from analysis.valuation import analizar_valoracion

from analysis.trends import (
    calcular_variacion,
    calcular_volatilidad,
    sesiones_consecutivas
)
from services.calendar_data import cargar_calendario, sesiones_xams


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

# AMPLIACIÓN DEL RADAR DE INVERSIÓN

ACTIVOS.update({
    "GOOGL": ("Alphabet", "Accion", "USD"),
    "JPM": ("JPMorgan Chase", "Accion", "USD"),
    "V": ("Visa", "Accion", "USD"),
    "BRK-B": ("Berkshire Hathaway", "Accion", "USD")
})

REFERENCIA = "IWDA.AS"

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

# Plazos en sesiones de Ámsterdam, donde cotiza la referencia. Son los mismos que usa `!act`.
PLAZOS = {"semana": 5, "mes": 20, "trimestre": 60, "anual": 252}
MAX_SESIONES_ANTES = 3


# CLASIFICAR VOLATILIDAD

def clasificar_volatilidad(volatilidad):
    if volatilidad < 15:
        return "Baja"

    elif volatilidad < 30:
        return "Media"

    else:
        return "Alta"


# ELEGIR LA FECHA INICIAL DE CADA PLAZO

def fechas_iniciales(fechas):
    """Última fecha con todos los precios al empezar cada plazo, o None si no la hay cerca.

    Nueva York, Ámsterdam y las divisas no tienen los mismos festivos. Contar solo las fechas
    comunes alargaba los plazos: «Último año» llegaba a empezar casi dos semanas antes.
    """
    sesiones = [
        sesion.date().isoformat()
        for sesion in sesiones_xams(cargar_calendario("XAMS"), fechas[0], fechas[-1])
    ]
    inicios = {}
    for nombre, plazo in PLAZOS.items():
        admitidas = sesiones[max(0, len(sesiones) - plazo - 1 - MAX_SESIONES_ANTES):len(sesiones) - plazo]
        inicios[nombre] = next(
            (fecha for fecha in reversed(fechas) if admitidas and admitidas[0] <= fecha <= admitidas[-1]),
            None
        ) if len(sesiones) > plazo else None
    return inicios


# ANALIZAR UN ACTIVO


def analizar_activo(simbolo, configuracion, referencia, cambios):
    nombre, tipo, divisa = configuracion

    cierres_originales = obtener_cierres(
        simbolo,
        divisa,
        periodo="2y"
    )

    # VALIDAR PRECIOS

    def precio_valido(valor):
        return (
            isinstance(valor, (int, float))
            and not isinstance(valor, bool)
            and math.isfinite(valor)
            and valor > 0
        )

    cierres_originales = {
        fecha: precio
        for fecha, precio in cierres_originales.items()
        if precio_valido(precio)
    }

    if not cierres_originales:
        raise ValueError("Sin precios validos")

    cierres = cierres_originales.copy()

    # CONVERTIR LOS PRECIOS A EUROS

    if divisa == "USD":
        cierres = {
            fecha: precio / cambios[fecha]
            for fecha, precio in cierres.items()
            if precio_valido(cambios.get(fecha))
        }

    # COMPARAR FECHAS EQUIVALENTES

    fechas = sorted(
        fecha
        for fecha in set(cierres) & set(referencia)
        if precio_valido(cierres[fecha])
        and precio_valido(referencia[fecha])
    )

    if not fechas:
        raise ValueError("Historial insuficiente")

    # VALIDAR ACTUALIDAD DE LOS DATOS

    hoy = datetime.now(ZONA_HORARIA).date()

    fecha_final = datetime.fromisoformat(
        fechas[-1]
    ).date()

    if not 0 <= (hoy - fecha_final).days <= 7:
        raise ValueError("Cotizacion desactualizada")

    if (
        sum(f > fechas[-1] for f in referencia) > 2
        or sum(
            f > fechas[-1]
            for f in cierres_originales
        ) > 2
    ):
        raise ValueError(
            "Fechas de comparacion desactualizadas"
        )

    # RENTABILIDADES HISTÓRICAS

    inicios = fechas_iniciales(fechas)
    if any(inicios[plazo] is None for plazo in ("semana", "mes", "trimestre")):
        raise ValueError("Historial insuficiente")

    rendimientos = {
        plazo: calcular_variacion(cierres[inicio], cierres[fechas[-1]]) if inicio else None
        for plazo, inicio in inicios.items()
    }

    # COMPARACIÓN CON EL MSCI WORLD

    rendimiento_referencia = calcular_variacion(
        referencia[inicios["trimestre"]],
        referencia[fechas[-1]]
    )

    rendimiento_relativo = (
        rendimientos["trimestre"]
        - rendimiento_referencia
    )

    # VOLATILIDAD HISTÓRICA

    recientes = fechas[fechas.index(inicios["trimestre"]):]
    volatilidad = calcular_volatilidad(
        [cierres[fecha] for fecha in recientes],
        sesiones_consecutivas(recientes, cargar_calendario("XAMS"))
    )

    if not math.isfinite(volatilidad) or volatilidad < 0:
        raise ValueError("Volatilidad no valida")

    # DETECTAR SEÑALES FAVORABLES

    senal_positiva = (
        rendimientos["mes"] > 0
        and rendimientos["trimestre"] > 0
        and rendimiento_relativo > 0
    )

    # PUNTUACIÓN INTERNA PROVISIONAL

    puntuacion = (
        rendimiento_relativo
        / max(volatilidad, 1)
    )

    # ÚLTIMO PRECIO HISTÓRICO

    fecha_ultimo_precio = max(
        cierres_originales
    )

    if not 0 <= (
        hoy - datetime.fromisoformat(
            fecha_ultimo_precio
        ).date()
    ).days <= 7:
        raise ValueError(
            "Fecha del ultimo precio no valida"
        )

    # RESULTADO FINAL

    return {
        "nombre": nombre,
        "simbolo": simbolo,
        "tipo": tipo,
        "divisa": divisa,
        "ultimo_precio_historico": (
            cierres_originales[fecha_ultimo_precio]
        ),
        "fecha_ultimo_precio": fecha_ultimo_precio,
        **{f"rendimiento_{plazo}": valor for plazo, valor in rendimientos.items()},
        "rendimiento_relativo": rendimiento_relativo,
        "volatilidad": volatilidad,
        "nivel_volatilidad": (
            clasificar_volatilidad(volatilidad)
        ),
        "senal_positiva": senal_positiva,
        "puntuacion": puntuacion,
        "fecha": fechas[-1],
        **{f"fecha_inicio_{plazo}": inicio for plazo, inicio in inicios.items()},
        "divisa_rendimientos": "EUR",
        "limitacion_historico": (
            "Rendimientos en EUR entre fechas con precio del activo, "
            "de la referencia y del cambio de divisa. "
            "El periodo anual equivale a 252 sesiones de Ámsterdam. "
            "El ultimo precio procede de la serie historica "
            "y no es una cotizacion en directo."
        ),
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
        periodo="2y"
    )

    hoy = datetime.now(ZONA_HORARIA).date()

    fecha_referencia = datetime.fromisoformat(
        max(referencia)
    ).date()

    if (hoy - fecha_referencia).days > 7:
        raise ValueError(
            "Referencia del mercado desactualizada"
        )

    # El mismo plazo que los precios: con menos, las acciones en USD se quedan sin rentabilidad anual.
    try:
        cambios = obtener_cierres(
            "EURUSD=X",
            "USD",
            periodo="2y"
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
    # COMPROBAR DISPONIBILIDAD DE DATOS

    if not resultados:
        raise RuntimeError(
            "No se pudo analizar ningun activo del radar"
        )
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

# EVALUAR LA SITUACIÓN FINANCIERA

def evaluar_fundamentales(datos):
    if datos.get("tipo_activo") != "EQUITY":
        return None

    metricas = datos.get("metricas", {})

    necesarias = [
        "crecimiento_ingresos_pct",
        "crecimiento_beneficios_pct",
        "margen_beneficio_pct",
        "per_actual",
        "flujo_caja_libre"
    ]

    if any(
        not isinstance(
            metricas.get(nombre), (int, float)
        )
        or isinstance(metricas.get(nombre), bool)
        or not math.isfinite(metricas[nombre])
        for nombre in necesarias
    ):
        return None
    fecha = datos.get("ultimo_trimestre_declarado")

    if not fecha:
        return None

    hoy = datetime.now(ZONA_HORARIA).date()
    fecha = datetime.fromisoformat(fecha).date()

    antiguedad = (hoy - fecha).days

    if not 0 <= antiguedad <= 180:
        return None

    criterios = {
        "crecimiento_ingresos": (
            metricas["crecimiento_ingresos_pct"] > 0
        ),
        "crecimiento_beneficios": (
            metricas["crecimiento_beneficios_pct"] > 0
        ),
        "margen_positivo": (
            metricas["margen_beneficio_pct"] > 0
        ),
        "flujo_caja_positivo": (
            metricas["flujo_caja_libre"] > 0
        )
    }

    puntuacion = sum(criterios.values())

    cumple = (
        puntuacion >= 3
        and criterios["margen_positivo"]
        and criterios["flujo_caja_positivo"]
        and metricas["per_actual"] > 0
    )

    return {
        "criterios": criterios,
        "puntuacion_fundamental": puntuacion,
        "cumple": cumple,
        "antiguedad_datos": antiguedad
    }


# COMPARAR CANDIDATOS

def buscar_oportunidades_con_fundamentales():
    radar = buscar_oportunidades()

    evaluados = []
    pendientes = []
    sin_datos = []

    for activo in radar["candidatos"]:
        # EVALUACIÓN FUNDAMENTAL EXCLUSIVA DE EMPRESAS

        if activo["tipo"] != "Accion":
            continue
        try:
            datos = obtener_fundamentales(
                activo["simbolo"]
            )

            evaluacion = evaluar_fundamentales(datos)

            # Yahoo no publica todas las cifras de algunas empresas, como el flujo de caja de los bancos.
            # Repetir la consulta no lo arregla: se descartan y se dice, sin invalidar el radar.
            if evaluacion is None:
                sin_datos.append(activo["nombre"])
                continue

            evaluados.append({
                **activo,
                "fundamentales": datos,
                "evaluacion": evaluacion
            })

        except Exception as error:
            pendientes.append({
                "simbolo": activo["simbolo"],
                "motivo": type(error).__name__
            })

    # ANALIZAR VALORACIONES DE LOS CANDIDATOS

    comparables = [
        activo["fundamentales"]
        for activo in evaluados
    ]

    for activo in evaluados:
        datos = activo["fundamentales"]

        datos["valoracion_preliminar"] = (
            analizar_valoracion(
                datos,
                comparables
            )
        )

    candidatos = [
        activo
        for activo in evaluados
        if activo["evaluacion"]["cumple"]
    ]

    candidatos.sort(
        key=lambda activo: (
            activo["evaluacion"]["puntuacion_fundamental"],
            activo["puntuacion"]
        ),
        reverse=True
    )

    if not candidatos and (pendientes or radar["errores"]):
        raise RuntimeError(
            "No se ha podido completar la evaluacion "
            "fundamental de los candidatos"
        )

    destacado = (
        candidatos[0]
        if candidatos else None
    )

    radar["destacado"] = destacado

    radar["fundamentales_destacado"] = (
        destacado["fundamentales"]
        if destacado else None
    )

    radar["candidatos_evaluados"] = evaluados

    radar["evaluaciones_pendientes"] = pendientes

    radar["empresas_sin_datos"] = sin_datos

    radar["total_evaluados"] = len(evaluados)

    radar["tipo_analisis"] = (
        "Seleccion historica y fundamental preliminar"
    )

    return radar
