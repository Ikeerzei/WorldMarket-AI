
import logging
import math
import re
import requests
import requests
from bs4 import BeautifulSoup
from bs4 import BeautifulSoup
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import yfinance as yf

from services.calendar_data import obtener_calendario_msci


# CONFIGURACIÓN FINANCIERA

FIDELITY_ISIN = "IE00BYX5NX33"
FIDELITY_TICKER = "0P0001CLDK.F"
FIDELITY_MAX_AGE_DAYS = 7
FIDELITY_ANOMALY_THRESHOLD_PCT = 20.0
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

    moneda = _texto_metadato(metadatos, "currency")
    simbolo = _texto_metadato(metadatos, "symbol")
    isin = _texto_metadato(metadatos, "isin")

    if moneda != "EUR":
        raise ValueError(f"{ticker}: divisa EUR no confirmada")

    if simbolo != ticker:
        raise ValueError(f"{ticker}: símbolo incompatible en Yahoo Finance")

    tipos = {
        _texto_metadato(metadatos, campo)
        for campo in ("instrumentType", "quoteType")
    } - {None}

    if es_fondo:
        tipos_esperados = {"MUTUALFUND", "MUTUAL FUND", "FUND"}

        if not tipos or not tipos <= tipos_esperados:
            raise ValueError(f"{ticker}: tipo de fondo no confirmado")

        nombre = _texto_metadato(metadatos, "longName")
        nombre_esperado = "FIDELITY MSCI WORLD INDEX EUR P ACC"

        if nombre != nombre_esperado:
            raise ValueError(f"{ticker}: nombre del fondo incompatible")

        if isin is not None and isin != isin_esperado:
            raise ValueError(f"{ticker}: ISIN incompatible en Yahoo Finance")

        identidad_contrastada = True
        estado_identidad = "confirmada_por_simbolo_nombre_tipo_y_divisa"
        faltan = [] if isin else ["ISIN no proporcionado por Yahoo"]

    else:
        if tipos and not tipos <= {"ETF"}:
            raise ValueError(f"{ticker}: tipo de ETF incompatible en Yahoo Finance")

        if isin is not None and isin != isin_esperado:
            raise ValueError(f"{ticker}: ISIN incompatible en Yahoo Finance")

        identidad_contrastada = isin == isin_esperado
        estado_identidad = "confirmada" if identidad_contrastada else "parcial"
        faltan = [] if identidad_contrastada else ["ISIN no confirmado"]

        mercados = {
            _texto_metadato(metadatos, campo)
            for campo in ("exchangeName", "fullExchangeName")
        } - {None}

        if mercados and not mercados <= {
            "AMS",
            "XAMS",
            "AMSTERDAM",
            "EURONEXT AMSTERDAM",
            "AMSTERDAM STOCK EXCHANGE",
        }:
            raise ValueError(f"{ticker}: mercado incompatible en Yahoo Finance")

        if not mercados:
            faltan.append("mercado de cotización")

    return {
        "instrumento": (
            "Fidelity MSCI World Index Fund P EUR Acc"
            if es_fondo
            else "iShares Core MSCI World UCITS ETF"
        ),
        "isin_esperado": isin_esperado,
        "identificador_contrastado": identidad_contrastada,
        "estado_identidad": estado_identidad,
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
    url = (
        "https://markets.ft.com/data/funds/tearsheet/historical"
        "?s=IE00BYX5NX33:EUR"
    )

    respuesta = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=20
    )
    respuesta.raise_for_status()

    soup = BeautifulSoup(respuesta.text, "html.parser")
    contenido = soup.get_text(" ", strip=True)

    if FIDELITY_ISIN not in respuesta.text:
        raise ValueError("FT Markets no confirma el ISIN de Fidelity")

    if "Fidelity MSCI World Index Fund EUR P Acc" not in contenido:
        raise ValueError("FT Markets no confirma la clase exacta del fondo")

    tabla = soup.find("table")

    if tabla is None:
        raise ValueError("FT Markets no ha proporcionado la tabla histórica")

    diarios = {}

    for fila in tabla.find_all("tr")[1:]:
        celdas = fila.find_all("td")

        if len(celdas) < 6:
            continue

        coincidencia = re.search(
            r'([A-Za-z]+,\s+[A-Za-z]+\s+\d{1,2},\s+\d{4})',
            celdas[0].get_text(" ", strip=True)
        )

        if not coincidencia:
            continue

        try:
            fecha = datetime.strptime(
                coincidencia.group(1),
                "%A, %B %d, %Y"
            ).date()

            precio = validar_precio(
                celdas[4].get_text(strip=True).replace(",", "")
            )

        except (ValueError, TypeError, OverflowError):
            continue

        if fecha <= corte.astimezone(ZONA_HORARIA).date():
            diarios[fecha] = precio

    fechas = sorted(diarios)

    if not fechas:
        raise ValueError("FT Markets no contiene NAV diarios utilizables")

    ultima = fechas[-1]
    antiguedad_dias = (
        corte.astimezone(ZONA_HORARIA).date() - ultima
    ).days

    if antiguedad_dias > FIDELITY_MAX_AGE_DAYS:
        raise ValueError(
            f"El último NAV tiene {antiguedad_dias} días; "
            f"supera el máximo de {FIDELITY_MAX_AGE_DAYS}"
        )

    identidad = {
        "instrumento": "Fidelity MSCI World Index Fund P EUR Acc",
        "isin_esperado": FIDELITY_ISIN,
        "identificador_contrastado": True,
        "estado_identidad": "confirmada",
        "metadatos_sin_confirmar": [],
        "confirmacion_emisor": False,
        "proveedor": "FT Markets",
        "ultima_consulta": datetime.now(ZONA_HORARIA).isoformat(),
    }

    base = (
        (fechas[-2], diarios[fechas[-2]])
        if len(fechas) > 1 else None
    )

    resultado = _resultado(
        ticker,
        _Observacion(ultima, diarios[ultima], "diaria_fondo"),
        identidad,
        corte,
        base
    )

    alerta_anomalia = (
        resultado["variacion"] is not None
        and abs(resultado["variacion"]) >= FIDELITY_ANOMALY_THRESHOLD_PCT
    )

    historial_nav = []
    anterior = None

    for fecha in fechas:
        precio = diarios[fecha]

        if anterior is not None:
            variacion_historica = (precio / anterior[1] - 1) * 100

            if (
                not math.isfinite(variacion_historica)
                or abs(variacion_historica) >= FIDELITY_ANOMALY_THRESHOLD_PCT
            ):
                anterior = None
                continue

        historial_nav.append({
            **identidad,
            "ticker": ticker,
            "isin_esperado": FIDELITY_ISIN,
            "identificador_contrastado": True,
            "fecha_referencia": fecha.isoformat(),
            "ultimo_valor": precio,
            "divisa": "EUR",
            "proveedor": "FT Markets",
            "fecha_consulta": identidad["ultima_consulta"],
            "estado_dato": "actual",
            "alerta_anomalia": False,
            "tipo_dato": "Observación diaria histórica del fondo",
            "fuente": url,
        })

        anterior = (fecha, precio)

    resultado.update({
        "tipo_dato": "NAV diario de Fidelity consultado en FT Markets",
        "fecha_valoracion_confirmada": None,
        "estado_dato": "actual",
        "antiguedad_dias": antiguedad_dias,
        "fecha_consulta": identidad["ultima_consulta"],
        "identidad_confirmada": True,
        "alerta_anomalia": alerta_anomalia,
        "umbral_alerta_anomalia_pct": FIDELITY_ANOMALY_THRESHOLD_PCT,
        "historial_nav": historial_nav,
        "estado": (
            "Último NAV disponible de una sesión anterior"
            if ultima < corte.astimezone(ZONA_HORARIA).date()
            else "NAV fechado el día del corte"
        ),
        "tipo_variacion": (
            "Entre fechas de la serie diaria"
            if resultado["variacion"] is not None else None
        ),
        "fuente": url,
        "limitacion": (
            "NAV diario publicado en FT Markets. "
            "La hora exacta de valoración y publicación del emisor "
            "no está confirmada."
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

    base_sin_identificar = (
    observacion.clase == "intradia"
    and previa is not None
    and previa in diarios
    and identidad_diaria is None
)


    if base_sin_identificar:
        base = None

    resultado = _resultado(ticker, observacion, identidad, corte, base)
    reserva = observacion.clase != "intradia"

    # Una ventana completa posterior al extremo posible de la barra ya ha transcurrido.
    # Esto identifica un hueco en la referencia disponible, sin estimar el retraso de Yahoo.
    faltan_barras_recientes = (
        not reserva
        and observacion.marca + 2 * INTERVALO <= corte
    )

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
        elif observacion.clase == "intradia" and identidad_diaria is None:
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

    # Excluir la sesión de hoy para no utilizar
    # un cierre que todavía puede ser provisional

    hoy = corte.astimezone(ZONA_HORARIA_ETF).date()
    observaciones = _observaciones_validas(serie, lambda marca: _fecha_diaria(marca, corte))
    fechas = sorted(fecha for fecha in observaciones if fecha < hoy)

    if len(fechas) < 21:
        raise ValueError("Historial insuficiente")

    return {
        **identidad,
        "corte": corte.isoformat(),
        "ticker": MSCI_WORLD_ETF,
        "divisa": "EUR",
        "ajustado": True,
        "precios": [observaciones[fecha] for fecha in fechas],
        "fechas": [fecha.isoformat() for fecha in fechas],
        "fecha": fechas[-1].strftime("%d/%m/%Y"),
        "fecha_inicio": fechas[0].strftime("%d/%m/%Y"),
        "sesiones_disponibles": len(fechas),
        "fuente": (
            "https://finance.yahoo.com/quote/IWDA.AS/history/"
        )
    }

