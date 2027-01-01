"""Plazos de calendario, iguales para el fondo, la bolsa mundial y las empresas.

Cada bolsa y cada fondo tienen sus festivos: contar sesiones haría que «última semana» empezara
en días distintos y las cifras no se pudieran comparar.
"""

from calendar import monthrange
from datetime import date, timedelta


MESES = {"mensual": 1, "trimestral": 3, "anual": 12}
MARGEN = timedelta(days=5)  # Cubre los puentes de Navidad y Semana Santa.


def hace(final, plazo):
    """El mismo día de la semana, del mes o del año anterior."""
    if plazo == "semanal":
        return final - timedelta(days=7)
    ano, mes = divmod(final.year * 12 + final.month - 1 - MESES[plazo], 12)
    return date(ano, mes + 1, min(final.day, monthrange(ano, mes + 1)[1]))


def fecha_inicial(fechas, plazo):
    """Día con el que se compara el último de `fechas`, o None si no hay ninguno cerca.

    Si ese día no hubo dato vale el anterior. En el plazo de un año también vale el siguiente: los
    proveedores gratuitos dan justo un año de histórico y el primer día puede quedar fuera.
    """
    ultima = max(fechas)
    if plazo == "diaria":
        return max((dia for dia in fechas if dia < ultima), default=None)
    objetivo = hace(date.fromisoformat(ultima), plazo)
    anteriores = [dia for dia in fechas if (objetivo - MARGEN).isoformat() <= dia <= objetivo.isoformat()]
    if anteriores:
        return max(anteriores)
    if plazo == "anual":
        return min((dia for dia in fechas if objetivo.isoformat() < dia <= (objetivo + MARGEN).isoformat()), default=None)
    return None


def variaciones(valores, plazos):
    """{plazo: {variacion, fecha_base, fecha_final}} de una serie {fecha: valor}, en porcentaje."""
    final, resultado = max(valores), {}
    for plazo in plazos:
        if base := fecha_inicial(valores, plazo):
            resultado[plazo] = {
                "variacion": (valores[final] / valores[base] - 1) * 100, "fecha_base": base, "fecha_final": final,
            }
    return resultado
