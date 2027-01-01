"""API oficial de EODHD: valor del fondo y cierres de las empresas.

El plan gratuito da 20 consultas al día y un año de histórico. La clave viaja en la dirección
porque la API no admite otra forma: ningún error puede incluirla.
"""

import json
import logging
import math
import os
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode

from database.respuestas import RespuestaInservible, con_respaldo
from services.calendar_data import NUEVA_YORK, ultima_sesion_cerrada
from services.descarga_segura import DescargaRechazada, descargar_pagina


API = "https://eodhd.com/api"
ERRORES = {
    401: "EODHD no acepta la clave. Revisa EODHD_API_KEY en el archivo .env",
    402: "Se han agotado las consultas diarias de EODHD",
    403: "El plan de EODHD no incluye este dato",
    404: "EODHD no encuentra este valor",
    429: "EODHD pide esperar antes de repetir la consulta",
}
DIAS_HISTORICO = 375  # Un año y los festivos que pueda haber al empezar.
# EODHD publica los cierres de Nueva York poco después de las 22:00 de Madrid.
MARGEN_PUBLICACION = timedelta(hours=2)

logger = logging.getLogger(__name__)


def pagina(simbolo):
    """Página pública del valor, sin clave, para enlazarla en los informes."""
    return f"https://eodhd.com/financial-summary/{simbolo}"


def consultar(ruta, **parametros):
    """Lista de filas que devuelve la API."""
    clave = os.getenv("EODHD_API_KEY", "").strip()
    if not clave:
        raise ValueError("Falta EODHD_API_KEY en el archivo .env")

    consulta = urlencode({**parametros, "fmt": "json", "api_token": clave})
    try:
        contenido = descargar_pagina(f"{API}/{ruta}?{consulta}")
    except DescargaRechazada as error:
        motivo = ERRORES.get(error.estado_http, f"EODHD no responde: {error}")
        raise (RespuestaInservible if error.estado_http == 404 else ValueError)(motivo) from None

    try:
        datos = json.loads(contenido)
    except ValueError:
        raise RespuestaInservible("EODHD ha devuelto una respuesta que no es JSON") from None
    if not isinstance(datos, list):
        raise RespuestaInservible("EODHD ha devuelto un formato inesperado")
    return [fila for fila in datos if isinstance(fila, dict)]


def _precio(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor) or valor <= 0:
        raise ValueError("Precio incorrecto")
    return float(valor)


def leer_precios(filas, hasta):
    """[fecha, cierre, cierre ajustado] de cada día, de más antiguo a más reciente.

    Se ignoran las filas incompletas y los avisos del plan gratuito. Un día con dos valores
    distintos se descarta: no se sabe cuál es el bueno.
    """
    precios, dudosos = {}, set()
    for fila in filas:
        try:
            dia = date.fromisoformat(fila["date"]).isoformat()
            valores = [_precio(fila["close"]), _precio(fila["adjusted_close"])]
        except (KeyError, TypeError, ValueError):
            continue
        if dia > hasta or dia in dudosos:
            continue
        if precios.get(dia, valores) != valores:
            dudosos.add(dia)
            del precios[dia]
        else:
            precios[dia] = valores
    return [[dia, *precios[dia]] for dia in sorted(precios)]


def fecha_final(precios):
    return precios[-1][0]


def obtener_cierres(simbolo, ahora=None):
    """Cierres de una acción de Nueva York durante el último año: {fecha: (cierre, cierre ajustado)}.

    El cierre ajustado descuenta dividendos y divisiones: sirve para medir rentabilidades. El
    cierre sin ajustar es el precio que se vio en bolsa ese día.
    """
    ahora = (ahora or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cerrada = ultima_sesion_cerrada(NUEVA_YORK, ahora)
    esperada = ultima_sesion_cerrada(NUEVA_YORK, ahora, MARGEN_PUBLICACION)
    # El cupo se renueva a medianoche. Una consulta por empresa y día deja sitio para el valor del fondo.
    medianoche = datetime.combine(ahora.date() + timedelta(days=1), time.min, timezone.utc)

    def descargar():
        desde = ahora.date() - timedelta(days=DIAS_HISTORICO)
        precios = leer_precios(consultar(f"eod/{simbolo}.US", **{"from": desde.isoformat()}), hasta=cerrada)
        if len(precios) < 2:
            raise RespuestaInservible(f"EODHD no tiene cierres de {simbolo}")
        return precios

    precios, _ = con_respaldo(
        f"eodhd:{simbolo}", descargar, fecha=fecha_final, esperada=esperada, ahora=ahora, espera=medianoche - ahora,
    )
    return {dia: (cierre, ajustado) for dia, cierre, ajustado in precios}
