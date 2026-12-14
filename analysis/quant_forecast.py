"""Deterministic, leakage-aware quantitative forecast evaluation for IWDA."""

from __future__ import annotations

import math
import random
import statistics
from datetime import date


HORIZONS = {"proxima_semana": 5, "proximo_mes": 20}
MIN_TRAIN = 30
MIN_TEST = 30
MIN_PUBLISH_TEST = 100


def _abstencion(motivo, **extra):
    return {"estado": "abstencion", "motivo_abstencion": motivo, **extra}


def _date(value):
    if not isinstance(value, str):
        raise ValueError("Las fechas deben ser ISO YYYY-MM-DD")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Las fechas deben ser ISO YYYY-MM-DD")
    return parsed


def _log_return(start, end):
    return math.log(end / start)


def _metricas(predicciones, observados):
    errores = [p - y for p, y in zip(predicciones, observados)]
    mae = statistics.mean(abs(e) for e in errores)
    rmse = math.sqrt(statistics.mean(e * e for e in errores))
    acierto = 100 * statistics.mean((p > 0) == (y > 0) for p, y in zip(predicciones, observados))
    return {"mae_log_pct": round(mae * 100, 6), "rmse_log_pct": round(rmse * 100, 6), "exactitud_direccional_pct": round(acierto, 2)}


def _block_bootstrap_mae_difference(pred, observed, baseline, *, seed):
    """Paired circular moving-block bootstrap CI for MAE(model)-MAE(baseline)."""
    n = len(observed)
    block = max(2, round(n ** (1 / 3)))
    rng = random.Random(seed)
    differences = []
    for _ in range(500):
        indices = []
        while len(indices) < n:
            start = rng.randrange(n)
            indices.extend((start + offset) % n for offset in range(block))
        indices = indices[:n]
        differences.append(statistics.mean(
            abs(pred[i] - observed[i]) - abs(baseline[i] - observed[i])
            for i in indices
        ))
    differences.sort()
    return [round(differences[12] * 100, 6), round(differences[487] * 100, 6)]


def _walk_forward(prices, horizon):
    split = int(len(prices) * 0.70)
    for origin in range(split, len(prices) - horizon, horizon):
        train = [_log_return(prices[a], prices[a + horizon]) for a in range(0, origin - horizon + 1, horizon)]
        if len(train) >= MIN_TRAIN:
            yield origin, statistics.mean(train), _log_return(prices[origin], prices[origin + horizon]), train


def evaluar_pronostico_iwda(datos, *, sesiones_esperadas=None):
    """Evaluate 5/20-session historical-drift forecasts with expanding walk-forward.

    `sesiones_esperadas`, when supplied, is the canonical XAMS session sequence.
    This function never treats Fidelity NAV or an index level as its price input.
    """
    fechas = datos.get("fechas") or []
    precios = datos.get("precios") or []
    base = {"instrumento": "IWDA.AS", "proxy": "ETF MSCI World, no índice MSCI ni NAV Fidelity", "divisa": "EUR", "ajustado": True, "fuente": datos.get("fuente"), "consulta": datos.get("ultima_consulta"), "corte": datos.get("corte"), "fecha_inicio": fechas[0] if fechas else None, "fecha_fin": fechas[-1] if fechas else None, "tipo_dato": "histórico diario ajustado; retraso del proveedor desconocido", "retraso_proveedor": "desconocido", "modelo": "media expansiva de retornos logarítmicos no solapados; referencia: deriva cero", "calibracion": "no declarada; evaluación diagnóstica Brier y fiabilidad por bandas"}

    if datos.get("ticker") != "IWDA.AS" or datos.get("divisa") != "EUR" or datos.get("ajustado") is not True:
        return {**base, **_abstencion("Identidad, moneda o ajuste del histórico no verificados")}
    if datos.get("estado_identidad") != "confirmada" or datos.get("identificador_contrastado") is not True:
        return {**base, **_abstencion("ISIN e identidad de IWDA no están plenamente contrastados")}
    if len(fechas) != len(precios) or len(precios) < 2:
        return {**base, **_abstencion("Histórico ausente o desalineado")}
    try:
        parsed_dates = [_date(v) for v in fechas]
    except (TypeError, ValueError):
        return {**base, **_abstencion("Fechas inválidas")}
    if any(b <= a for a, b in zip(parsed_dates, parsed_dates[1:])):
        return {**base, **_abstencion("Fechas duplicadas o no crecientes")}
    if datos.get("corte"):
        try:
            corte = date.fromisoformat(datos["corte"][:10])
        except (TypeError, ValueError):
            return {**base, **_abstencion("Corte del informe inválido")}
        if parsed_dates[-1] > corte:
            return {**base, **_abstencion("El histórico contiene datos posteriores al corte")}
        if (corte - parsed_dates[-1]).days > 7:
            return {**base, **_abstencion("La última observación del histórico supera siete días naturales")}
    if any(isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) or p <= 0 for p in precios):
        return {**base, **_abstencion("Precios inválidos")}
    if sesiones_esperadas is not None:
        try:
            expected = [_date(v) for v in sesiones_esperadas]
        except (TypeError, ValueError):
            return {**base, **_abstencion("Calendario XAMS inválido")}
        if expected != parsed_dates:
            faltan = sorted(set(expected) - set(parsed_dates))
            return {**base, **_abstencion("El histórico no cubre todas las sesiones XAMS", sesiones_ausentes=len(faltan), primeras_sesiones_ausentes=[d.isoformat() for d in faltan[:3]])}

    resultados = {}
    for nombre, h in HORIZONS.items():
        # Test starts after the first 70% of observations. Origins and labels
        # use fixed, non-overlapping h-session blocks; no label crosses origin.
        pred, observed, baseline, probabilities, intervals = [], [], [], [], []
        for origin, point, target, train in _walk_forward(precios, h):
            pred.append(point)
            observed.append(target)
            baseline.append(0.0)
            probabilities.append((sum(x > 0 for x in train) + 1) / (len(train) + 2))
            ordered = sorted(train)
            intervals.append((ordered[int((len(ordered) - 1) * .10)], ordered[int((len(ordered) - 1) * .90)]))

        metricas_modelo = _metricas(pred, observed) if observed else None
        metricas_base = _metricas(baseline, observed) if observed else None
        if metricas_base:
            metricas_base["exactitud_direccional_pct"] = None  # deriva cero no asigna dirección
        if observed:
            brier = statistics.mean((p - (y > 0)) ** 2 for p, y in zip(probabilities, observed))
            brier_base = statistics.mean((.5 - (y > 0)) ** 2 for y in observed)
            reliability = []
            for band in range(5):
                selected = [i for i, p in enumerate(probabilities) if band / 5 <= p < (band + 1) / 5 or (band == 4 and p == 1)]
                if selected:
                    reliability.append({"banda": f"{band / 5:.1f}-{(band + 1) / 5:.1f}", "n": len(selected), "probabilidad_media_pct": round(100 * statistics.mean(probabilities[i] for i in selected), 2), "alzas_observadas_pct": round(100 * statistics.mean(observed[i] > 0 for i in selected), 2)})
            coverage = 100 * statistics.mean(lo <= y <= hi for (lo, hi), y in zip(intervals, observed))
            width = 100 * statistics.mean(hi - lo for lo, hi in intervals)
            # Chronological thirds are reported to expose instability.
            n = len(observed)
            thirds = []
            for idx in range(3):
                lo, hi = idx * n // 3, (idx + 1) * n // 3
                if hi > lo:
                    thirds.append({"periodo": idx + 1, **_metricas(pred[lo:hi], observed[lo:hi])})
            mae_difference_ci = _block_bootstrap_mae_difference(pred, observed, baseline, seed=202605 + h)
            tail_threshold = sorted(abs(y) for y in observed)[max(0, math.ceil(.95 * n) - 1)]
            tail_indices = [i for i, y in enumerate(observed) if abs(y) >= tail_threshold]
            tail_model_mae = statistics.mean(abs(pred[i] - observed[i]) for i in tail_indices) * 100
            tail_base_mae = statistics.mean(abs(baseline[i] - observed[i]) for i in tail_indices) * 100
        else:
            brier = brier_base = coverage = width = None
            reliability = []
            thirds = []
            mae_difference_ci = None
            tail_threshold = tail_model_mae = tail_base_mae = None
        estado, motivo = "abstencion", "Muestra fuera de muestra insuficiente para publicar una previsión"
        if len(observed) < MIN_TEST:
            motivo = "Menos de 30 evaluaciones fuera de muestra"
        elif len(observed) < MIN_PUBLISH_TEST:
            motivo = "Menos de 100 evaluaciones fuera de muestra para publicar una previsión"
        current_train = [_log_return(precios[a], precios[a + h]) for a in range(0, len(precios) - h, h)]
        segmentos_mejorados = 0
        if len(observed) >= MIN_PUBLISH_TEST:
            segmentos_mejorados = 0
            for idx in range(3):
                lo, hi = idx * len(observed) // 3, (idx + 1) * len(observed) // 3
                if hi > lo and _metricas(pred[lo:hi], observed[lo:hi])["mae_log_pct"] < _metricas(baseline[lo:hi], observed[lo:hi])["mae_log_pct"]:
                    segmentos_mejorados += 1
            if mae_difference_ci and mae_difference_ci[1] < 0 and segmentos_mejorados >= 2:
                estado, motivo = "validado", None
            else:
                motivo = "La mejora frente a deriva cero no es estable según el intervalo bootstrap por bloques"
        resultados[nombre] = {
            "sesiones": h, "estado": estado, "motivo_abstencion": motivo,
            "muestras_entrenamiento_actual": len(current_train), "muestras_prueba": len(observed),
            "metricas_modelo": metricas_modelo, "referencia_deriva_cero": metricas_base,
            "referencia_siempre_alza_pct": round(100 * statistics.mean(y > 0 for y in observed), 2) if observed else None,
            "diferencia_mae_modelo_menos_referencia_ci95_pct": mae_difference_ci,
            "brier_empirico": round(brier, 6) if brier is not None else None,
            "brier_referencia_50pct": round(brier_base, 6) if brier_base is not None else None,
            "fiabilidad_probabilidad_diagnostica": reliability,
            "cobertura_intervalo_empirico_pct": round(coverage, 2) if coverage is not None else None,
            "anchura_intervalo_media_log_pct": round(width, 6) if width is not None else None,
            "estabilidad_tercios": thirds,
            "segmentos_que_superan_referencia": segmentos_mejorados,
            "mae_extremos_pct": {"umbral_abs_log_pct": round(tail_threshold * 100, 6), "modelo": round(tail_model_mae, 6), "referencia": round(tail_base_mae, 6)} if tail_threshold is not None else None,
            "pronostico_log_pct": round(statistics.mean(current_train) * 100, 6) if estado == "validado" and current_train else None,
            "probabilidad_alza": None,
        }
    return {**base, "estado": "evaluacion_completada", "resultados": resultados,
            "limitacion": "Retornos de IWDA ajustados en EUR son un proxy del MSCI World; rendimiento pasado no garantiza resultados futuros. Ventanas de prueba no solapadas; Brier e intervalos son empíricos y no implican calibración."}
