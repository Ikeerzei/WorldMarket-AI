"""Gestion del NAV de Fidelity y recuperacion de la ultima observacion valida."""

import logging
import math
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from database.storage import (
    guardar_fidelity_nav,
    obtener_ultimo_fidelity_nav,
    obtener_historial_fidelity_nav,
)
from services.market_data import (
    FIDELITY_ISIN,
    obtener_fidelity as consultar_proveedor,
)

logger = logging.getLogger(__name__)
ZONA_HORARIA = ZoneInfo("Europe/Madrid")

# El fondo publica un valor al día, a una hora que no se conoce. Repetir la consulta cada
# seis horas lo recoge el mismo día sin acercarse al límite diario del proveedor.
VIGENCIA_CONSULTA = timedelta(hours=6)
_ultima_consulta = None


def _restar_variacion(datos):
    datos["valor_anterior"] = None
    datos["variacion"] = None
    datos["variacion_motivo"] = "No se calcula variacion para un NAV recuperado de cache."
    datos["fecha_anterior"] = None
    datos["fecha_base"] = None
    datos["tipo_variacion"] = None

    for periodo in ("semanal", "mensual"):
        datos[f"variacion_{periodo}"] = None
        datos[f"variacion_{periodo}_fecha_base"] = None
        datos[f"variacion_{periodo}_fecha_final"] = None

    return datos


def _calcular_variaciones_periodo(historial, fecha_final, dias):
    """Calcula una variacion frente a una observacion anterior comparable."""

    objetivo = fecha_final - timedelta(days=dias)

    candidatos = []

    for observacion in historial:
        try:
            fecha = datetime.fromisoformat(
                observacion["fecha_referencia"]
            ).date()
            precio = observacion["ultimo_valor"]
        except (KeyError, TypeError, ValueError):
            continue

        if (
            fecha <= objetivo
            and isinstance(precio, (int, float))
            and not isinstance(precio, bool)
            and precio > 0
        ):
            candidatos.append((fecha, float(precio)))

    if not candidatos:
        return None

    fecha_base, precio_base = max(candidatos, key=lambda item: item[0])

    # Evitar comparaciones con referencias demasiado alejadas del periodo.
    if (objetivo - fecha_base).days > 4:
        return None

    observacion_final = next(
        (
            item for item in historial
            if item.get("fecha_referencia") == fecha_final.isoformat()
        ),
        None,
    )

    if not observacion_final:
        return None

    precio_final = observacion_final.get("ultimo_valor")

    if (
        isinstance(precio_final, bool)
        or not isinstance(precio_final, (int, float))
        or precio_final <= 0
    ):
        return None

    variacion = (float(precio_final) / precio_base - 1) * 100

    if not math.isfinite(variacion):
        return None

    return {
        "variacion": variacion,
        "fecha_base": fecha_base.isoformat(),
        "fecha_final": fecha_final.isoformat(),
    }


def _incorporar_variaciones(datos):
    """Añade variaciones semanal y mensual usando solo el historico Fidelity."""

    if (
        datos.get("estado_dato") != "actual"
        or datos.get("isin_esperado") != FIDELITY_ISIN
        or datos.get("identificador_contrastado") is not True
        or datos.get("alerta_anomalia") is True
    ):
        return datos

    try:
        fecha_final = datetime.fromisoformat(
            datos["fecha_referencia"]
        ).date()

        # Cada proveedor redondea a su manera: solo son comparables los precios del mismo.
        historial = [
            observacion
            for observacion in obtener_historial_fidelity_nav(
                FIDELITY_ISIN,
                fecha_desde=(fecha_final - timedelta(days=40)).isoformat(),
            )
            if observacion.get("proveedor") == datos.get("proveedor")
        ]

    except Exception as error:
        logger.warning(
            "No se pudo consultar el historico NAV de Fidelity: %s",
            type(error).__name__,
        )
        return datos

    for periodo, dias in (("semanal", 7), ("mensual", 28)):
        resultado = _calcular_variaciones_periodo(
            historial,
            fecha_final,
            dias,
        )

        if resultado is None:
            datos[f"variacion_{periodo}"] = None
            datos[f"variacion_{periodo}_fecha_base"] = None
            datos[f"variacion_{periodo}_fecha_final"] = None
            continue

        datos[f"variacion_{periodo}"] = resultado["variacion"]
        datos[f"variacion_{periodo}_fecha_base"] = resultado["fecha_base"]
        datos[f"variacion_{periodo}_fecha_final"] = resultado["fecha_final"]

    return datos


def _guardar_observaciones(datos):
    """Guarda el historico diario y la observacion actual validada."""

    if (
        datos.get("isin_esperado") != FIDELITY_ISIN
        or datos.get("identificador_contrastado") is not True
        or datos.get("estado_dato") != "actual"
        or datos.get("alerta_anomalia") is True
    ):
        return

    observaciones = datos.get("historial_nav") or []

    for observacion in observaciones:
        try:
            guardar_fidelity_nav(observacion)
        except Exception as error:
            logger.warning(
                "No se pudo guardar una observacion historica de Fidelity: %s",
                type(error).__name__,
            )

    try:
        guardar_fidelity_nav(datos)
    except Exception as error:
        logger.error(
            "No se pudo persistir el NAV actual de Fidelity: %s",
            type(error).__name__,
        )


def _hay_guardado_mas_reciente(dato, instante_corte):
    """Evita retroceder si el proveedor va más atrasado que el último NAV guardado."""

    if not dato.get("fecha_referencia"):
        return False

    try:
        guardado = obtener_ultimo_fidelity_nav(FIDELITY_ISIN)
    except Exception as error:
        logger.warning(
            "No se pudo consultar el ultimo NAV guardado: %s",
            type(error).__name__,
        )
        return False

    hoy = instante_corte.astimezone(ZONA_HORARIA).date().isoformat()
    return bool(guardado) and dato["fecha_referencia"] < guardado["fecha_referencia"] <= hoy


def _consultar_o_reutilizar(instante_corte):
    """Reutiliza la última respuesta correcta mientras sea del mismo día y esté vigente."""

    global _ultima_consulta

    if _ultima_consulta is not None:
        instante, dato = _ultima_consulta
        mismo_dia = (
            instante.astimezone(ZONA_HORARIA).date()
            == instante_corte.astimezone(ZONA_HORARIA).date()
        )
        if mismo_dia and timedelta(0) <= instante_corte - instante < VIGENCIA_CONSULTA:
            return deepcopy(dato)

    dato = consultar_proveedor(corte=instante_corte)

    if dato.get("identificador_contrastado") is True and dato.get("alerta_anomalia") is not True:
        _ultima_consulta = (instante_corte, deepcopy(dato))

    return dato


def obtener_fidelity(corte=None):
    """Devuelve un NAV validado o el ultimo dato guardado marcado como antiguo."""

    instante_corte = corte or datetime.now(timezone.utc)

    if instante_corte.utcoffset() is None:
        raise ValueError("El corte financiero debe incluir zona horaria")

    try:
        dato = _consultar_o_reutilizar(instante_corte)

    except Exception as error:
        logger.warning(
            "NAV actual de Fidelity no disponible: %s",
            # Los ValueError del proveedor son motivos nuestros, sin clave ni texto externo.
            error if isinstance(error, ValueError) else type(error).__name__,
        )
        return _obtener_cache(instante_corte)

    if dato.get("alerta_anomalia") is True:
        motivo = (
            "La variacion diaria supera el umbral heuristico del 20 %; "
            "valor pendiente de revision."
        )
        logger.warning(motivo)

        try:
            return _obtener_cache(instante_corte, motivo=motivo)

        except ValueError:
            return {
                "isin_esperado": FIDELITY_ISIN,
                "instrumento": "Fidelity MSCI World Index Fund P EUR Acc",
                "proveedor": dato.get("proveedor"),
                "fuente": dato.get("fuente"),
                "divisa": "EUR",
                "estado_dato": "anomalia_bloqueada",
                "alerta_anomalia": True,
                "tipo_dato": "NAV pendiente de revision por variacion anomala",
                "limitacion": motivo,
            }

    if dato.get("identificador_contrastado") is True:
        _guardar_observaciones(dato)
        if _hay_guardado_mas_reciente(dato, instante_corte):
            return _obtener_cache(instante_corte)
        dato = _incorporar_variaciones(dato)

    return dato


def _obtener_cache(instante_corte, *, motivo=None):
    anterior = obtener_ultimo_fidelity_nav(FIDELITY_ISIN)

    if not anterior:
        raise ValueError(
            "El proveedor no entrego un NAV utilizable y no hay ninguno valido guardado"
        )

    fecha = datetime.fromisoformat(
        anterior["fecha_referencia"]
    ).date()

    hoy = instante_corte.astimezone(ZONA_HORARIA).date()
    antiguedad = (hoy - fecha).days

    if antiguedad < 0:
        raise ValueError(
            "El ultimo NAV guardado es posterior al corte solicitado"
        )

    anterior.update({
        "estado_dato": "cache_antigua",
        "antiguedad_dias": antiguedad,
        "estado": (
            f"Ultimo NAV que supero las validaciones internas; "
            f"fecha del NAV {fecha.isoformat()}, {antiguedad} dias naturales"
        ),
        "tipo_dato": "Ultima observacion validada de Fidelity recuperada de SQLite",
        "fecha_consulta_actual": instante_corte.isoformat(),
        "alerta_anomalia_bloqueada": motivo is not None,
        "motivo_recuperacion": motivo,
        "limitacion": (
            f"{motivo or 'El proveedor actual no entrego una observacion utilizable.'} "
            "Se conserva el ultimo NAV validado, sin presentarlo como actual; "
            "la fecha de valoracion del emisor y el retraso del proveedor original "
            "no estan confirmados."
        ),
    })

    return _restar_variacion(anterior)
