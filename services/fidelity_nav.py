"""Valor liquidativo diario del fondo de Iker, desde la API de EODHD.

El histórico de la API solo trae fechas y precios, así que el ISIN, la clase y la divisa se
comprueban aparte. Si algo no cuadra, se muestra el último valor bueno como antiguo.
"""

import logging
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from analysis.plazos import variaciones
from database.respuestas import RespuestaInservible, con_respaldo, ultima_respuesta
from services import eodhd


ISIN = "IE00BYX5NX33"
NOMBRE = "Fidelity MSCI World Index Fund P EUR Acc"
CLASE = {"FIDELITY", "MSCI", "WORLD", "INDEX", "P", "EUR", "ACC"}
SIMBOLO = f"{ISIN}.EUFUND"
CLAVE, CLAVE_FICHA = f"eodhd:{ISIN}", f"eodhd:ficha:{ISIN}"

ZONA_HORARIA = ZoneInfo("Europe/Madrid")
MAX_DIAS = 7  # Cubre fines de semana y festivos.
CAMBIO_ANOMALO = 20.0  # En un día. Es una alerta, no una prueba de error.
DIAS_HISTORICO = 45  # Cubre la variación mensual y sus puentes.

# El fondo publica un valor al día, a una hora que no se conoce. Preguntar como mucho cada seis
# horas lo recoge el mismo día sin acercarse al límite del proveedor.
ESPERA = timedelta(hours=6)
RENOVAR_FICHA = timedelta(days=30)

logger = logging.getLogger(__name__)


# IDENTIDAD

def _motivo_de_rechazo(ficha):
    if ficha.get("ISIN") != ISIN:
        return "EODHD no confirma el ISIN de Fidelity"
    palabras = set(re.findall(r"[A-Z0-9]+", str(ficha.get("Name")).upper()))
    if not CLASE <= palabras or "HEDGED" in palabras:
        return "EODHD no confirma la clase exacta del fondo"
    if ficha.get("Currency") != "EUR":
        return "EODHD no confirma que el valor esté en euros"
    return None


def _comprobar_identidad(corte):
    """Lanza un error si la ficha del fondo no es la esperada. Si lo es, vale un mes."""
    def descargar():
        ficha = next((
            fila for fila in eodhd.consultar(f"search/{ISIN}") if fila.get("Code") == ISIN and fila.get("Exchange") == "EUFUND"
        ), {})
        caduca = corte if _motivo_de_rechazo(ficha) else corte + RENOVAR_FICHA
        return {**{clave: ficha.get(clave) for clave in ("ISIN", "Name", "Currency")}, "caduca": caduca.isoformat()}

    ficha, _ = con_respaldo(
        CLAVE_FICHA, descargar, fecha=lambda ficha: ficha["caduca"], esperada=corte.isoformat(), ahora=corte,
    )
    if motivo := _motivo_de_rechazo(ficha):
        raise ValueError(motivo)


# VALORES

def _consultar_valores(corte, hoy):
    def descargar():
        desde = (hoy - timedelta(days=DIAS_HISTORICO)).isoformat()
        filas = eodhd.consultar(f"eod/{SIMBOLO}", **{"from": desde, "to": hoy.isoformat()})
        valores = eodhd.leer_precios(filas, hasta=hoy.isoformat())
        if not valores:
            raise RespuestaInservible("EODHD no contiene valores del fondo utilizables")
        return valores

    esperada = hoy - timedelta(days=1)
    while esperada.weekday() > 4:
        esperada -= timedelta(days=1)
    return con_respaldo(
        CLAVE, descargar, fecha=eodhd.fecha_final, esperada=esperada.isoformat(), ahora=corte, espera=ESPERA,
    )


def _sin_saltos(valores):
    """Quita los valores que se apartan de golpe del resto: no se usan hasta que se confirmen.

    Un cambio anómalo parte la serie en tramos. Vale el más largo, y los que siguen a su altura.
    """
    tramos = []
    for dia in valores:
        if not tramos or _cambio(valores, tramos[-1][-1], dia) >= CAMBIO_ANOMALO:
            tramos.append([])
        tramos[-1].append(dia)
    bueno = max(tramos, key=len, default=[])

    def a_su_altura(tramo):
        antes, despues = (tramo[-1], bueno[0]) if tramo[0] < bueno[0] else (bueno[-1], tramo[0])
        return tramo is bueno or _cambio(valores, antes, despues) < CAMBIO_ANOMALO

    return {dia: valores[dia] for tramo in tramos if a_su_altura(tramo) for dia in tramo}


def _cambio(valores, antes, despues):
    return abs(valores[despues] / valores[antes] - 1) * 100


def obtener_fidelity(corte=None):
    """Último valor del fondo y su evolución, o el último bueno marcado como antiguo."""
    corte = corte or datetime.now(timezone.utc)
    if corte.utcoffset() is None:
        raise ValueError("El corte financiero debe incluir zona horaria")
    hoy = corte.astimezone(ZONA_HORARIA).date()

    try:
        _comprobar_identidad(corte)
        filas, consultado = _consultar_valores(corte, hoy)
        fiable = True
    except ValueError as error:
        logger.warning("Valor actual del fondo no disponible: %s", error)
        guardados = ultima_respuesta(CLAVE)
        if guardados is None:
            raise
        (filas, consultado), fiable = guardados, False

    recibidos = {dia: valor for dia, valor, _ in filas if dia <= hoy.isoformat()}
    valores = _sin_saltos(recibidos)
    if not valores:
        raise ValueError("No hay ningún valor del fondo utilizable")

    ultima = max(valores)
    salto = ultima != max(recibidos)
    if salto:
        logger.warning("El último valor del fondo cambia un %.0f %% o más en un día: se descarta", CAMBIO_ANOMALO)
    antiguedad = (hoy - date.fromisoformat(ultima)).days
    actual = fiable and not salto and antiguedad <= MAX_DIAS
    dato = {
        "instrumento": NOMBRE, "isin": ISIN, "divisa": "EUR", "proveedor": "EODHD", "fuente": eodhd.pagina(SIMBOLO),
        "fecha_consulta": consultado.isoformat(),
        "ultimo_valor": valores[ultima],
        "fecha_referencia": ultima,
        "antiguedad_dias": antiguedad,
        "estado_dato": "actual" if actual else "antiguo",
        "salto_descartado": salto,
    }
    if actual:
        dato["variaciones"] = variaciones(valores, ("diaria", "semanal", "mensual"))
    return dato
