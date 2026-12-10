
import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import yfinance as yf

from services.calendar_data import obtener_calendario_msci


# CONFIGURACIÓN FINANCIERA

FIDELITY_ISIN = "IE00BYX5NX33"
FIDELITY_TICKER = "0P0001CLDK.F"
MSCI_WORLD_ETF = "IWDA.AS"
ISIN_ETF = "IE00B4L5Y983"

ZONA_HORARIA = ZoneInfo("Europe/Madrid")
ZONA_HORARIA_ETF = ZoneInfo("Europe/Amsterdam")
INTERVALO = timedelta(minutes=5)
_CALENDARIO_PENDIENTE = object()
logger = logging.getLogger(__name__)


# VALIDACIÓN DE PRECIOS

def validar_precio(precio):

    if isinstance(precio, bool):
        raise ValueError("Precio financiero incorrecto")

    precio = float(precio)

    if not math.isfinite(precio) or precio <= 0:
        raise ValueError("Precio financiero incorrecto")

    return precio


# VALIDAR LA IDENTIDAD Y LA PROCEDENCIA DE CADA SERIE

def _texto_metadato(metadatos, campo):
    valor = metadatos.get(campo)
    if not isinstance(valor, str):
        return None
    valor = valor.strip().upper()
    return valor if valor not in {"", "-", "N/A", "NONE", "NULL", "UNKNOWN"} else None


def _validar_identidad(ticker, metadatos):
    es_fondo = ticker == FIDELITY_TICKER
    isin_esperado = FIDELITY_ISIN if es_fondo else ISIN_ETF
    tipos_esperados = {"MUTUALFUND", "MUTUAL FUND", "FUND"} if es_fondo else {"ETF"}
    faltan = []

    if _texto_metadato(metadatos, "currency") != "EUR":
        raise ValueError(f"{ticker}: divisa EUR no confirmada")

    for campo, esperados, etiqueta in (
        ("symbol", {ticker}, "símbolo"),
        ("isin", {isin_esperado}, "ISIN"),
    ):
        valor = _texto_metadato(metadatos, campo)
        if valor is None:
            faltan.append(etiqueta)
        elif valor not in esperados:
            raise ValueError(f"{ticker}: {etiqueta} incompatible en Yahoo Finance")

    tipos = {_texto_metadato(metadatos, campo) for campo in ("instrumentType", "quoteType")} - {None}
    if not tipos:
        faltan.append("tipo de instrumento")
    elif not tipos <= tipos_esperados:
        raise ValueError(f"{ticker}: tipo de instrumento incompatible en Yahoo Finance")

    if not es_fondo:
        mercados = {
            _texto_metadato(metadatos, campo) for campo in ("exchangeName", "fullExchangeName")
        } - {None, "EURONEXT"}
        if not mercados:
            faltan.append("mercado de cotización")
        elif not mercados <= {"AMS", "XAMS", "AMSTERDAM", "EURONEXT AMSTERDAM", "AMSTERDAM STOCK EXCHANGE"}:
            raise ValueError(f"{ticker}: mercado incompatible en Yahoo Finance")

    return {
        "instrumento": "Fidelity MSCI World Index Fund P EUR Acc" if es_fondo else "iShares Core MSCI World UCITS ETF",
        "isin_esperado": isin_esperado,
        "identificador_contrastado": "símbolo" not in faltan or "ISIN" not in faltan,
        "estado_identidad": "parcial" if faltan else "confirmada",
        "metadatos_sin_confirmar": faltan,
        "confirmacion_emisor": False,
        "proveedor": "Yahoo Finance",
    }


def _consultar_serie(activo, ticker, periodo, intervalo, *, ajustada=False):
    historial = activo.history(period=periodo, interval=intervalo, auto_adjust=ajustada, timeout=15)
    consulta = datetime.now(ZONA_HORARIA).isoformat()
    if historial.empty:
        raise ValueError(f"{ticker}: serie {intervalo} sin datos")
    metadatos = activo.get_history_metadata()
    identidad = _validar_identidad(ticker, metadatos if metadatos is not None else {})
    identidad["ultima_consulta"] = consulta
    return historial["Close"], identidad


def _serie_opcional(activo, ticker, periodo, intervalo):
    try:
        return _consultar_serie(activo, ticker, periodo, intervalo)
    except Exception as error:
        # Cada respuesta se valida por separado para que un fallo de intradía no invalide el diario.
        logger.warning("Serie %s de %s no utilizable: %s", intervalo, ticker, error)
        return None, None


def _corte_utc(corte):
    if corte is None:
        return datetime.now(timezone.utc)
    if corte.utcoffset() is None:
        raise ValueError("El corte financiero debe incluir zona horaria")
    return corte.astimezone(timezone.utc)


def _observaciones_validas(cierres, clave_fecha):
    observaciones = {}
    conflictos = set()
    if cierres is None:
        return observaciones

    for marca, valor in cierres.items():
        if not isinstance(marca, datetime) or marca != marca:
            continue
        clave = clave_fecha(marca)
        if clave is None or clave in conflictos:
            continue
        try:
            precio = validar_precio(valor)
        except (ValueError, TypeError, OverflowError):
            continue
        if clave in observaciones and observaciones[clave] != precio:
            conflictos.add(clave)
            del observaciones[clave]
        else:
            observaciones[clave] = precio

    return observaciones


def _sello_utc(marca):
    return marca.astimezone(timezone.utc) if marca.utcoffset() is not None else None


def _fecha_diaria(marca, corte):
    sello = _sello_utc(marca)
    return None if sello is not None and sello > corte else marca.date()


@dataclass(frozen=True)
class _Observacion:
    fecha: date
    precio: float
    clase: str
    marca: datetime | None = None


def _resultado(ticker, observacion, identidad, corte, base=None):
    fecha_base, precio_base = base if base is not None else (None, None)
    variacion = None
    motivo = "No hay una observación base comparable."
    if precio_base is not None:
        calculo = (observacion.precio / precio_base - 1) * 100
        if math.isfinite(calculo):
            variacion = calculo
            motivo = None
        else:
            motivo = "La variación calculada no es finita."

    marca = observacion.marca
    marca_local = marca.astimezone(ZONA_HORARIA) if marca is not None else None
    return {
        **identidad,
        "ticker": ticker,
        "divisa": "EUR",
        "ultimo_valor": observacion.precio,
        "valor_anterior": precio_base,
        "variacion": variacion,
        "variacion_motivo": motivo,
        "fecha": observacion.fecha.strftime("%d/%m/%Y"),
        "fecha_referencia": observacion.fecha.isoformat(),
        "fecha_anterior": fecha_base.strftime("%d/%m/%Y") if fecha_base is not None else None,
        "fecha_base": fecha_base.isoformat() if fecha_base is not None else None,
        "fecha_hora_base": None,  # La base procede de una serie diaria sin hora de precio verificada.
        "hora_dato": marca_local.strftime("%H:%M") if marca_local is not None else None,
        "fecha_hora_dato": marca_local.isoformat() if marca_local is not None else None,
        "corte": corte.isoformat(),
        "antiguedad_minutos": round((corte - marca).total_seconds() / 60, 1) if marca is not None else None,
        "es_hoy": observacion.fecha == corte.astimezone(ZONA_HORARIA).date(),
        "clase_observacion": observacion.clase,
        "retraso_proveedor": "desconocido",
        "proxima_actualizacion": "Horario exacto no confirmado",
        "fuente": f"https://finance.yahoo.com/quote/{ticker}/history/",
    }


def _obtener_fondo(ticker, corte):
    serie, identidad = _consultar_serie(yf.Ticker(ticker), ticker, "1mo", "1d")
    dia_corte = corte.astimezone(ZONA_HORARIA).date()
    diarios = _observaciones_validas(serie, lambda marca: _fecha_diaria(marca, corte))
    fechas = sorted(dia for dia in diarios if dia <= dia_corte)
    if not fechas:
        raise ValueError(f"{ticker}: no hay observaciones diarias utilizables")

    ultima = fechas[-1]
    base = (fechas[-2], diarios[fechas[-2]]) if len(fechas) > 1 else None
    resultado = _resultado(ticker, _Observacion(ultima, diarios[ultima], "diaria_fondo"), identidad, corte, base)
    resultado.update({
        "tipo_dato": "Observación diaria del fondo publicada por Yahoo Finance",
        "fecha_valoracion_confirmada": None,
        "estado": (
            "Observación de una fecha anterior al corte"
            if ultima < dia_corte else "Observación fechada el día del corte"
        ),
        "tipo_variacion": "Entre fechas de la serie diaria" if resultado["variacion"] is not None else None,
        "limitacion": (
            "Fecha informada por Yahoo. Sin hora de valoración ni de publicación verificadas. "
            "Si coincide con el día del corte, se desconoce cuándo estuvo disponible."
        ),
    })
    return resultado


def _seleccionar_barra(serie, horarios, corte):
    barras = _observaciones_validas(serie, _sello_utc)
    for marca in sorted(barras, reverse=True):
        dia = marca.astimezone(ZONA_HORARIA_ETF).date()
        if dia not in horarios:
            continue
        apertura, cierre = horarios[dia]
        # Yahoo no confirma si el sello es de inicio o fin. Exigimos que ambas
        # ventanas posibles quepan en la sesión y hayan terminado al corte.
        if apertura <= marca - INTERVALO and marca + INTERVALO <= min(corte, cierre):
            return dia, marca, barras[marca]
    return None


def _obtener_etf(ticker, corte, calendario):
    activo = yf.Ticker(ticker)
    serie_diaria, identidad_diaria = _serie_opcional(activo, ticker, "1mo", "1d")
    horarios = {
        date.fromisoformat(dia): (
            datetime.fromisoformat(horario["apertura"]).astimezone(timezone.utc),
            datetime.fromisoformat(horario["cierre"]).astimezone(timezone.utc),
        )
        for dia, horario in (calendario or {}).get("sesiones_programadas", {}).items()
    }
    sesion_iso = (calendario or {}).get("sesion_esperada")
    sesion = date.fromisoformat(sesion_iso) if sesion_iso is not None else None
    abierto = calendario.get("abierto") if horarios else None
    dia_corte = corte.astimezone(ZONA_HORARIA_ETF).date()

    diarios = _observaciones_validas(serie_diaria, lambda marca: _fecha_diaria(marca, corte))
    diarios = {
        dia: precio
        for dia, precio in diarios.items()
        if (dia in horarios and horarios[dia][1] <= corte) or (not horarios and dia < dia_corte)
    }

    barra = None
    if horarios and (abierto or not diarios):
        serie_intradia, identidad_intradia = _serie_opcional(activo, ticker, "5d", "5m")
        barra = _seleccionar_barra(serie_intradia, horarios, corte)

    if barra is not None and abierto and barra[0] == sesion:
        dia, marca, precio = barra
        observacion = _Observacion(dia, precio, "intradia", marca)
        identidad = identidad_intradia
    elif diarios:
        dia = max(diarios)
        clase = "referencia_historica" if horarios and dia < dia_corte else "diaria_no_confirmada"
        observacion = _Observacion(dia, diarios[dia], clase)
        identidad = identidad_diaria
    elif barra is not None:
        dia, marca, precio = barra
        observacion = _Observacion(dia, precio, "referencia_historica", marca)
        identidad = identidad_intradia
    else:
        raise ValueError(f"{ticker}: no hay observaciones utilizables al corte")

    previa = max((dia for dia in horarios if dia < observacion.fecha), default=None)
    comparable = observacion.clase == "intradia" or (
        observacion.clase == "referencia_historica" and observacion.marca is None
    )
    base = (previa, diarios[previa]) if comparable and previa in diarios else None
    base_sin_identificar = observacion.clase == "intradia" and base is not None and not (
        identidad["identificador_contrastado"] and identidad_diaria["identificador_contrastado"]
    )
    if base_sin_identificar:
        base = None
    resultado = _resultado(ticker, observacion, identidad, corte, base)
    reserva = observacion.clase != "intradia"
    # Una ventana completa posterior al extremo posible de la barra ya ha transcurrido.
    # Esto identifica un hueco en la referencia disponible, sin estimar el retraso de Yahoo.
    faltan_barras_recientes = not reserva and observacion.marca + 2 * INTERVALO <= corte
    if abierto is None:
        estado = "Sesión XAMS sin verificar"
    elif observacion.fecha != sesion:
        estado = "Referencia anterior a la sesión esperada"
    elif reserva:
        estado = "Referencia de la sesión esperada al corte"
    elif faltan_barras_recientes:
        estado = "Intradía de la sesión esperada con intervalos posteriores sin datos utilizables"
    else:
        estado = "Intradía de la sesión esperada al corte"

    if resultado["variacion"] is None and base is None:
        if abierto is None:
            resultado["variacion_motivo"] = "Calendario XAMS no disponible para verificar la sesión base."
        elif observacion.clase == "diaria_no_confirmada":
            resultado["variacion_motivo"] = "La observación diaria aún no acredita un cierre final."
        elif reserva and observacion.marca is not None:
            resultado["variacion_motivo"] = "La barra histórica no equivale al cierre diario."
        elif base_sin_identificar:
            resultado["variacion_motivo"] = "Falta contrastar el símbolo o ISIN entre la barra y su base diaria."
        else:
            resultado["variacion_motivo"] = "Falta el precio diario de la sesión XAMS inmediatamente anterior."

    etiqueta = {
        "intradia": "Barra intradía de IWDA",
        "diaria_no_confirmada": "Observación diaria de IWDA, cierre sin confirmar",
        "referencia_historica": "Barra histórica de IWDA" if observacion.marca else "Referencia diaria histórica de IWDA",
    }
    resultado.update({
        "tipo_dato": etiqueta[observacion.clase],
        "estado": estado,
        "sesion": observacion.fecha.isoformat() if horarios else None,
        "sesion_esperada": sesion_iso,
        "mercado_abierto_al_corte": abierto,
        "estado_sesion": "Sin verificar" if abierto is None else ("Abierto" if abierto else "Cerrado"),
        "limitacion_estado_sesion": (
            "Horario previsto según el calendario XAMS; suspensiones extraordinarias sin verificar."
            if abierto is not None else "Calendario XAMS no disponible para esta consulta."
        ),
        "cierre_confirmado": False,
        "es_reserva": reserva,
        "estado_identidad_base": identidad_diaria["estado_identidad"] if base is not None else None,
        "faltan_barras_recientes": faltan_barras_recientes,
        "motivo_reserva": "Sin barra utilizable de la sesión abierta al corte." if abierto and reserva else None,
        "intervalo_minutos": 5 if observacion.marca is not None else None,
        "tipo_variacion": (
            "Intradía frente a referencia diaria previa" if not reserva
            else "Entre referencias diarias de sesiones consecutivas"
        ) if resultado["variacion"] is not None else None,
        "limitacion": (
            "Marca de barra de cinco minutos. Se desconoce si indica el inicio o el final."
            if observacion.marca is not None else
            "La fila diaria de Yahoo no certifica el cierre; se desconoce la hora del precio."
        ),
    })
    return resultado


def obtener_datos(ticker, intradia=False, *, corte=None, calendario=_CALENDARIO_PENDIENTE):
    corte = _corte_utc(corte)
    if ticker == FIDELITY_TICKER and not intradia:
        return _obtener_fondo(ticker, corte)
    if ticker != MSCI_WORLD_ETF or not intradia:
        raise ValueError(f"Serie financiera no configurada: {ticker}")

    if calendario is _CALENDARIO_PENDIENTE:
        try:
            calendario = obtener_calendario_msci(ahora=corte)
        except Exception as error:
            logger.warning("Calendario XAMS no disponible: %s", error)
            calendario = None
    return _obtener_etf(ticker, corte, calendario)


def obtener_fidelity(corte=None):
    return obtener_datos(FIDELITY_TICKER, corte=corte)


def obtener_msci_world(corte=None, calendario=_CALENDARIO_PENDIENTE):
    return obtener_datos(MSCI_WORLD_ETF, intradia=True, corte=corte, calendario=calendario)


# OBTENER HISTORIAL DEL MSCI WORLD

def obtener_historial_msci(corte=None):

    corte = _corte_utc(corte)
    activo = yf.Ticker(MSCI_WORLD_ETF)

    serie, identidad = _consultar_serie(activo, MSCI_WORLD_ETF, "max", "1d", ajustada=True)
    cierres = serie.dropna().sort_index()

    # Excluir la sesión de hoy para no utilizar
    # un cierre que todavía puede ser provisional

    hoy = corte.astimezone(ZONA_HORARIA_ETF).date()

    cierres = cierres[cierres.index.date < hoy]

    if len(cierres) < 21:
        raise ValueError("Historial insuficiente")

    return {
        **identidad,
        "corte": corte.isoformat(),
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

