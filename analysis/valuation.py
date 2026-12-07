
import math
import statistics


# VALIDAR RATIOS FINANCIEROS

def positivo(valor):

    return (
        isinstance(valor, (int, float))
        and math.isfinite(valor)
        and valor > 0
    )


# ANALIZAR VALORACIÓN EMPRESARIAL

def analizar_valoracion(datos, comparables):

    metricas = datos.get("metricas", {})

    per_actual = metricas.get("per_actual")
    per_futuro = metricas.get("per_estimado")

    beneficio = metricas.get("beneficio_por_accion")

    beneficio_futuro = metricas.get(
        "beneficio_por_accion_estimado"
    )

    deuda = metricas.get("deuda_total")
    efectivo = metricas.get("efectivo_total")
    flujo_caja = metricas.get("flujo_caja_libre")

    # RENTABILIDAD DEL BENEFICIO

    rentabilidad_beneficio = None

    if positivo(per_actual):

        rentabilidad_beneficio = 100 / per_actual

    # CRECIMIENTO IMPLÍCITO DEL BENEFICIO

    crecimiento_esperado = None

    if positivo(beneficio) and positivo(beneficio_futuro):

        crecimiento_esperado = (
            (beneficio_futuro / beneficio) - 1
        ) * 100

    # SITUACIÓN FINANCIERA

    deuda_neta = None

    if deuda is not None and efectivo is not None:

        deuda_neta = deuda - efectivo

    # COMPARAR EMPRESAS DE LA MISMA INDUSTRIA

    industria = datos.get("industria")

    empresas_comparables = []

    for otra in comparables:

        if otra["simbolo"] == datos["simbolo"]:
            continue

        if not industria or otra.get("industria") != industria:
            continue

        if (
            otra.get("divisa_financiera")
            != datos.get("divisa_financiera")
        ):
            continue

        per = otra.get("metricas", {}).get(
            "per_actual"
        )

        if positivo(per):

            empresas_comparables.append({
                "simbolo": otra["simbolo"],
                "per": per,
                "fuente": otra["fuente"]
            })

    per_comparables = None
    diferencia_valoracion = None

    # EXIGIR AL MENOS TRES EMPRESAS COMPARABLES

    if len(empresas_comparables) >= 3:

        per_comparables = statistics.median(
            empresa["per"]
            for empresa in empresas_comparables
        )

        if positivo(per_actual):

            diferencia_valoracion = (
                (per_actual / per_comparables) - 1
            ) * 100

    # RESULTADO FINAL

    return {
        "per_actual": per_actual,
        "per_futuro_estimado": per_futuro,

        "rentabilidad_beneficio_pct": (
            rentabilidad_beneficio
        ),

        "crecimiento_beneficio_implicito_pct": (
            crecimiento_esperado
        ),

        "deuda_neta": deuda_neta,
        "flujo_caja_libre": flujo_caja,

        "divisa_financiera": datos.get(
            "divisa_financiera"
        ),

        "per_mediano_comparables": per_comparables,

        "diferencia_per_pct": diferencia_valoracion,

        "total_comparables": len(
            empresas_comparables
        ),

        "empresas_comparables": empresas_comparables,

        "fuente": datos["fuente_valoracion"],

        "limitacion": (
            "Valoracion relativa preliminar. "
            "Las estimaciones pueden cambiar. "
            "Los periodos de beneficios pueden diferir. "
            "No determina el precio justo del activo."
        )
    }
