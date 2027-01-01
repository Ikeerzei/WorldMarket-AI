"""Evolución de la bolsa mundial, con los valores oficiales del ETF IWDA y el cambio del BCE."""

from datetime import datetime, timedelta, timezone

from services import cambio_euro, ishares
from services.calendar_data import LONDRES, ZONA_LONDRES, sesiones


def obtener_historial_msci(corte=None):
    """Valor de IWDA cada día de bolsa desde 2009, en dólares y en euros.

    IWDA es un ETF que sigue el mismo índice que el fondo de Iker. Su valor se publica en dólares;
    se pasa a euros con el cambio del BCE. No es el precio al que se compra en bolsa.
    """
    corte = corte or datetime.now(timezone.utc)
    if corte.utcoffset() is None:
        raise ValueError("El corte financiero debe incluir zona horaria")
    hoy = corte.astimezone(ZONA_LONDRES).date()
    valores = {dia: valor for dia, valor in ishares.obtener_fondo(corte)["valores"].items() if dia <= hoy.isoformat()}

    # iShares también valora algunos festivos de fin de mes: solo cuentan los días de bolsa.
    previstas = sesiones(LONDRES, min(valores), max(valores))
    en_dolares = {dia: valores[dia] for dia in previstas if dia in valores}
    cambios = cambio_euro.cambios_para(en_dolares, cambio_euro.obtener_cambios(corte))
    fechas = [dia for dia in en_dolares if dia in cambios]
    if not fechas:
        raise ValueError("No hay valores de la bolsa mundial con su cambio a euros")

    # El valor de un día sale al siguiente: a falta de uno solo, el proveedor no va con retraso.
    anteriores = sesiones(LONDRES, hoy - timedelta(days=20), hoy - timedelta(days=1))
    return {
        "instrumento": "iShares Core MSCI World UCITS ETF",
        "isin": ishares.ISIN,
        "corte": corte.isoformat(),
        "fechas": fechas,
        "precios": [en_dolares[dia] / cambios[dia] for dia in fechas],
        "precios_usd": [en_dolares[dia] for dia in fechas],
        "sesiones": [dia for dia in previstas if fechas[0] <= dia <= fechas[-1]],
        "sesion_esperada": anteriores[-2],
        "fuente": ishares.PAGINA,
        "fuente_divisa": cambio_euro.PAGINA,
    }
