"""Radar de `!intact`: elige una empresa por su comportamiento en bolsa y por sus cuentas.

Es una selección con datos pasados, no una predicción. Las rentabilidades se miden en euros y se
comparan con la bolsa mundial en las mismas fechas.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from analysis.plazos import fecha_inicial
from analysis.trends import volatilidad_anual
from services import cambio_euro, eodhd, ishares
from services.empresas import EMPRESAS
from services.fundamentals_data import obtener_fundamentales
from services.market_data import obtener_historial_msci
from services.quotes_data import contrastar_precio


ZONA_HORARIA = ZoneInfo("Europe/Madrid")
PLAZOS = {"semana": "semanal", "mes": "mensual", "trimestre": "trimestral", "anual": "anual"}
MAX_DIAS_PRECIO = 7
MAX_DIAS_CUENTAS = 180

logger = logging.getLogger(__name__)


# COMPORTAMIENTO EN BOLSA

def clasificar_volatilidad(volatilidad):
    return "Baja" if volatilidad < 15 else "Media" if volatilidad < 30 else "Alta"


def analizar_activo(empresa, cierres, referencia, cambios, hoy):
    """Rentabilidad en euros de una empresa y su diferencia con la bolsa mundial."""
    en_dolares = {dia: ajustado for dia, (_, ajustado) in cierres.items()}
    en_euros = {dia: en_dolares[dia] / cambio for dia, cambio in cambio_euro.cambios_para(en_dolares, cambios).items()}
    comunes = sorted(en_euros.keys() & referencia.keys())
    if not comunes or (hoy - date.fromisoformat(comunes[-1])).days > MAX_DIAS_PRECIO:
        raise ValueError(f"No hay precios recientes de {empresa.nombre}")

    final = comunes[-1]
    inicios = {nombre: fecha_inicial(comunes, plazo) for nombre, plazo in PLAZOS.items()}
    if any(inicios[nombre] is None for nombre in ("semana", "mes", "trimestre")):
        raise ValueError(f"No hay suficiente histórico de {empresa.nombre}")
    rendimientos = {
        nombre: (en_euros[final] / en_euros[inicio] - 1) * 100 if inicio else None for nombre, inicio in inicios.items()
    }
    relativo = rendimientos["trimestre"] - (referencia[final] / referencia[inicios["trimestre"]] - 1) * 100
    # Las oscilaciones, en la moneda en la que cotiza y con todos sus días de bolsa.
    volatilidad = volatilidad_anual(en_dolares, [dia for dia in en_dolares if inicios["trimestre"] <= dia <= final])

    ultimo = max(cierres)
    return {
        "nombre": empresa.nombre,
        "simbolo": empresa.simbolo,
        "divisa": "USD",
        "ultimo_precio_historico": cierres[ultimo][0],
        "fecha_ultimo_precio": ultimo,
        **{f"rendimiento_{nombre}": valor for nombre, valor in rendimientos.items()},
        **{f"fecha_inicio_{nombre}": inicio for nombre, inicio in inicios.items()},
        "fecha": final,
        "rendimiento_relativo": relativo,
        "volatilidad": volatilidad,
        "nivel_volatilidad": clasificar_volatilidad(volatilidad),
        "senal_positiva": rendimientos["mes"] > 0 and rendimientos["trimestre"] > 0 and relativo > 0,
        # Cuánto más ha rendido que la bolsa por cada punto de oscilación.
        "puntuacion": relativo / max(volatilidad, 1),
        "fuente": eodhd.pagina(f"{empresa.simbolo}.US"),
    }


# CUENTAS

def evaluar_fundamentales(datos, hoy):
    """Comprueba que la empresa crece, gana dinero y lo genera. None si falta alguna cifra."""
    metricas = datos["metricas"]
    ventas, beneficios, margen, caja = (metricas[clave] for clave in (
        "crecimiento_ingresos_pct", "crecimiento_beneficios_pct", "margen_beneficio_pct", "flujo_caja_libre",
    ))
    antiguedad = (hoy - date.fromisoformat(datos["ultimo_trimestre_declarado"])).days
    if None in (ventas, beneficios, margen, caja, metricas["per_actual"]) or not 0 <= antiguedad <= MAX_DIAS_CUENTAS:
        return None
    criterios = {
        "crecimiento_ingresos": ventas > 0,
        "crecimiento_beneficios": beneficios > 0,
        "margen_positivo": margen > 0,
        "flujo_caja_positivo": caja > 0,
    }
    superados = sum(criterios.values())
    return {
        "criterios": criterios,
        "puntuacion_fundamental": superados,
        "cumple": superados >= 3 and criterios["margen_positivo"] and criterios["flujo_caja_positivo"],
    }


# RADAR

def buscar_oportunidades(corte=None):
    """Analiza todas las empresas y destaca la mejor que supere ambas pruebas, si hay alguna."""
    corte = corte or datetime.now(timezone.utc)
    hoy = corte.astimezone(ZONA_HORARIA).date()
    historial, cambios, fondo = obtener_historial_msci(corte), cambio_euro.obtener_cambios(corte), ishares.obtener_fondo(corte)
    referencia = dict(zip(historial["fechas"], historial["precios"]))
    if hoy - date.fromisoformat(max(referencia)) > timedelta(days=MAX_DIAS_PRECIO):
        raise ValueError("Los valores de la bolsa mundial no están al día")

    def estudiar(empresa):
        """El análisis de una empresa y, si despunta en bolsa, el de sus cuentas."""
        try:
            cierres = eodhd.obtener_cierres(empresa.simbolo, corte)
            contrastar_precio(empresa, cierres, fondo)
            activo = analizar_activo(empresa, cierres, referencia, cambios, hoy)
            if activo["senal_positiva"]:
                activo["fundamentales"] = obtener_fundamentales(empresa, cierres, corte)
                activo["evaluacion"] = evaluar_fundamentales(activo["fundamentales"], hoy)
            return activo
        except ValueError as error:
            logger.warning("Empresa sin analizar: %s", error)
            return {"simbolo": empresa.simbolo, "error": str(error)}

    with ThreadPoolExecutor(max_workers=3) as ejecutor:
        estudiadas = list(ejecutor.map(estudiar, EMPRESAS))
    analizadas = [activo for activo in estudiadas if "error" not in activo]
    if not analizadas:
        raise ValueError("No se ha podido analizar ninguna empresa")

    candidatas = [activo for activo in analizadas if activo["senal_positiva"]]
    aptas = [activo for activo in candidatas if activo["evaluacion"] and activo["evaluacion"]["cumple"]]
    destacado = max(
        aptas, key=lambda activo: (activo["evaluacion"]["puntuacion_fundamental"], activo["puntuacion"]), default=None,
    )
    return {
        "destacado": destacado,
        "activos_analizados": len(analizadas),
        "activos_totales": len(EMPRESAS),
        # La SEC no da todas las cifras de algunas, como la inversión de los bancos. Repetir la
        # consulta no lo arregla: se descartan y se dice, sin invalidar el radar.
        "empresas_sin_datos": [activo["nombre"] for activo in candidatas if activo["evaluacion"] is None],
        "resultados": analizadas,
        "errores": [activo for activo in estudiadas if "error" in activo],
    }
