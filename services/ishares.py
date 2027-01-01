"""Documento oficial de iShares sobre el ETF IWDA: sus valores diarios y sus mayores posiciones.

Es el archivo que descarga el botón de la página del fondo, un Excel en formato XML. Sus
condiciones permiten el uso personal e interno, no publicarlo ni redistribuirlo.
"""

import logging
import math
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from database.respuestas import con_respaldo
from services.calendar_data import LONDRES, ZONA_LONDRES, sesiones
from services.descarga_segura import DescargaRechazada, descargar_pagina


ISIN = "IE00B4L5Y983"
PAGINA = "https://www.ishares.com/uk/individual/en/products/251882/ishares-msci-world-ucits-etf-acc-fund"
DOCUMENTO = (
    "https://www.blackrock.com/varnish-api/uk-retail01-product-data/product-data/api/v1/get-fund-document"
    "?appSubType=ISHARES&appType=PRODUCT_PAGE&component=fundDownloadV2&locale=en_GB&portfolioId=251882"
    "&targetSite=ishares-uk&userType=individual"
)
CABECERAS = {"User-Agent": "WorldMarketAI/0.5", "Accept": "application/vnd.ms-excel,application/xml,*/*"}
MAX_BYTES = 15 * 1024 * 1024
MAX_SEGUNDOS = 30

MINIMO_VALORES = 4000
MINIMO_POSICIONES = 500
POSICIONES_GUARDADAS = 100
CAMBIO_IMPOSIBLE = 0.20  # En un día. La mayor caída de la bolsa mundial desde 2009 ronda el 10 %.

NS = "{urn:schemas-microsoft-com:office:spreadsheet}"
MESES = {mes: numero for numero, mes in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1
)}

logger = logging.getLogger(__name__)


# LEER EL EXCEL

def _hojas(contenido):
    texto = contenido.decode("utf-8-sig", errors="replace").lstrip()
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", texto, re.IGNORECASE):
        raise ValueError("iShares ha devuelto un documento con declaraciones no admitidas")
    try:
        raiz = ET.fromstring(texto)
    except ET.ParseError:
        raise ValueError("iShares no ha devuelto el documento esperado") from None
    return {hoja.get(f"{NS}Name"): _filas(hoja) for hoja in raiz.findall(f"{NS}Worksheet")}


def _filas(hoja):
    filas = []
    for fila in hoja.findall(f"{NS}Table/{NS}Row"):
        columnas = []
        for celda in fila.findall(f"{NS}Cell"):
            # Una celda puede indicar su columna para saltarse las vacías.
            indice = int(celda.get(f"{NS}Index", len(columnas) + 1))
            if not len(columnas) < indice <= 200:
                raise ValueError("iShares ha devuelto una hoja mal formada")
            columnas += [""] * (indice - len(columnas) - 1)
            columnas.append((celda.findtext(f"{NS}Data") or "").strip())
        filas.append(columnas)
    return filas


def _fecha(texto):
    """«30/Dec/2026» o «01/Sept/2026»."""
    partes = re.fullmatch(r"(\d{1,2})/([A-Za-z]{3,9})/(\d{4})", texto or "")
    mes = MESES.get(partes[2][:3].lower()) if partes else None
    return date(int(partes[3]), mes, int(partes[1])).isoformat() if mes else None


def _numero(texto):
    """«USD 8,321,576.72» o «5.72»."""
    partes = re.fullmatch(r"(?:USD )?(-?[\d,]+(?:\.\d+)?)", texto or "")
    return float(partes[1].replace(",", "")) if partes else None


# COMPROBAR SU CONTENIDO

def _leer_valores(filas):
    """Valor de cada día en dólares, la moneda del fondo, de más antiguo a más reciente."""
    valores = {}
    for fila in filas:
        dia, valor = _fecha(fila[0]) if fila else None, _numero(fila[1]) if len(fila) > 1 else None
        if dia is None:
            continue
        if valor is None or valor <= 0 or valores.get(dia, valor) != valor:
            raise ValueError("iShares ha devuelto valores incorrectos")
        valores[dia] = valor
    valores = dict(sorted(valores.items()))
    seguidos = list(valores.values())
    if len(seguidos) < MINIMO_VALORES:
        raise ValueError("iShares no ha devuelto el histórico completo")
    if any(abs(despues / antes - 1) > CAMBIO_IMPOSIBLE for antes, despues in zip(seguidos, seguidos[1:])):
        raise ValueError("iShares ha devuelto un cambio diario imposible")
    return valores


def _leer_posiciones(filas):
    """Fecha y mayores posiciones en acciones, con el peso y el precio al que las valora iShares."""
    fecha = next((_fecha(fila[1]) for fila in filas if len(fila) > 1 and fila[0].casefold() == "as of"), None)
    inicio = next((i for i, fila in enumerate(filas) if {"Issuer Ticker", "Name", "Weight (%)"} <= set(fila)), None)
    if fecha is None or inicio is None:
        raise ValueError("iShares ha devuelto una composición irreconocible")
    posiciones = []
    for fila in filas[inicio + 1:]:
        datos = dict(zip(filas[inicio], fila))
        peso = _numero(datos.get("Weight (%)"))
        if datos.get("Asset Class") != "Equity" or peso is None:
            continue
        importe, acciones = _numero(datos.get("Market Value")), _numero(datos.get("Nominal"))
        posiciones.append({
            "ticker": datos.get("Issuer Ticker"), "nombre": datos.get("Name"), "peso": peso,
            "precio_usd": importe / acciones if importe and acciones else None,
        })
    total = math.fsum(posicion["peso"] for posicion in posiciones)
    if len(posiciones) < MINIMO_POSICIONES or not 85 <= total <= 105:
        raise ValueError("iShares ha devuelto una composición incompleta")
    posiciones.sort(key=lambda posicion: posicion["peso"], reverse=True)
    return fecha, posiciones[:POSICIONES_GUARDADAS], len(posiciones)


def interpretar(contenido):
    hojas = _hojas(contenido)
    ficha = {fila[0]: fila[1] for fila in hojas.get("Key Facts", []) if len(fila) > 1}
    if ficha.get("ISIN") != ISIN:
        raise ValueError("iShares no confirma el ISIN de IWDA")
    if ficha.get("Share Class Currency") != "USD":
        raise ValueError("iShares no confirma la moneda de IWDA")
    fecha, posiciones, total = _leer_posiciones(hojas.get("Holdings", []))
    return {
        "valores": _leer_valores(hojas.get("Historical NAVs", [])),
        "fecha_posiciones": fecha,
        "posiciones": posiciones,
        "total_posiciones": total,
    }


# CONSULTAR

def obtener_fondo(ahora=None):
    """Valores diarios de IWDA desde 2009 y sus mayores posiciones.

    El valor de un día se publica al siguiente, así que el más reciente que puede haber es el de
    la última sesión de Londres anterior a hoy.
    """
    ahora = ahora or datetime.now(timezone.utc)
    ayer = ahora.astimezone(ZONA_LONDRES).date() - timedelta(days=1)
    ultima = sesiones(LONDRES, ayer - timedelta(days=12), ayer)[-1]

    def descargar():
        try:
            contenido = descargar_pagina(DOCUMENTO, cabeceras=CABECERAS, maximo=MAX_BYTES, tiempo=MAX_SEGUNDOS)
        except DescargaRechazada as error:
            raise ValueError(f"iShares no responde: {error}") from None
        return interpretar(contenido)

    return con_respaldo(
        "ishares:IWDA", descargar, fecha=lambda datos: max(datos["valores"]), esperada=ultima, ahora=ahora,
    )[0]
