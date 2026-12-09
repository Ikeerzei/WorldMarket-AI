
import csv
import io
import json
import logging
import math
import re
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path

import requests


# CONFIGURACION GENERAL

logger = logging.getLogger(__name__)

ISIN_ETF = "IE00B4L5Y983"

FUENTE = (
    "https://www.ishares.com/uk/individual/en/"
    "products/251882/ishares-msci-world-ucits-etf-acc-fund"
)

URL_XML = (
    "https://www.blackrock.com/varnish-api/"
    "uk-retail01-product-data/product-data/api/v1/"
    "get-fund-document?appSubType=ISHARES&appType=PRODUCT_PAGE"
    "&component=fundDownloadV2&locale=en_GB&portfolioId=251882"
    "&targetSite=ishares-uk&userType=individual"
)

RUTA_CSV = (
    "/uk/individual/en/products/251882/"
    "ishares-core-msci-world-ucits-etf/latest-holdings.csv"
)

URL_COMPOSICION = URL_XML

URLS_COMPOSICION = [
    URL_XML,
    "https://www.ishares.com" + RUTA_CSV,
    "https://www.blackrock.com" + RUTA_CSV,
    "https://www.ishares.com/uk/individual/en/products/251882/"
    "ishares-core-msci-world-ucits-etf/1506575576011.ajax?"
    "dataType=fund&fileName=SWDA_holdings&fileType=csv"
]

FUENTE_MANUAL = "CSV oficial importado manualmente"
FUENTE_XML_MANUAL = "XML oficial importado manualmente"


# CONFIGURACION DE LA CACHE

DIRECTORIO_DATOS = Path(__file__).resolve().parent.parent / "data"

ARCHIVO_CACHE = DIRECTORIO_DATOS / "holdings_cache.json"

HORAS_CACHE = 6

MAX_DIAS_COMPOSICION = 7

MIN_POSICIONES = 500

MAX_BYTES = 15 * 1024 * 1024

NS = "{urn:schemas-microsoft-com:office:spreadsheet}"


# INTERPRETAR FECHAS

def interpretar_fecha(valor):

    if not valor:
        return None

    valor = valor.strip().replace("Sept", "Sep")

    for formato in (
        "%b %d, %Y",
        "%B %d, %Y",
        "%d/%b/%Y",
        "%d-%b-%Y",
        "%d.%b.%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%d/%m/%Y",
        "%Y-%m-%d"
    ):

        try:
            return datetime.strptime(valor, formato).date()

        except ValueError:
            continue

    return None


# EXTRAER FILAS DEL EXCEL XML

def filas_xml(hoja):

    filas = []

    for fila in hoja.findall(NS + "Table/" + NS + "Row"):

        columnas = []

        for celda in fila.findall(NS + "Cell"):

            indice = int(
                celda.get(NS + "Index", len(columnas) + 1)
            )

            if not len(columnas) < indice <= 200:

                raise ValueError("Indice XML incorrecto")

            columnas.extend(
                [""] * (indice - len(columnas) - 1)
            )

            columnas.append(
                celda.findtext(NS + "Data", "")
            )

        filas.append(columnas)

    return filas


# LEER DOCUMENTO OFICIAL DE BLACKROCK

def leer_xml(contenido):

    if re.search(
        r"<!\s*(DOCTYPE|ENTITY)\b",
        contenido,
        re.I
    ):

        raise ValueError("Declaraciones XML no admitidas")

    raiz = ET.fromstring(contenido)

    if raiz.tag != NS + "Workbook":

        raise ValueError("Formato Excel XML no reconocido")

    hojas = {

        hoja.get(NS + "Name"): hoja

        for hoja in raiz.findall(NS + "Worksheet")
    }

    if "Key Facts" not in hojas or "Holdings" not in hojas:

        raise ValueError("Faltan hojas oficiales del ETF")

    # VERIFICAR IDENTIDAD DEL ETF

    datos = filas_xml(hojas["Key Facts"])

    if not any(

        len(f) >= 2

        and f[0].strip() == "ISIN"

        and f[1].strip() == ISIN_ETF

        for f in datos
    ):

        raise ValueError("ISIN del ETF incorrecto")

    return filas_xml(hojas["Holdings"])


# PROCESAR Y VALIDAR LA COMPOSICION

def procesar_composicion(contenido, url_descarga):

    contenido = contenido.lstrip("\ufeff \r\n\t")

    if len(contenido.encode("utf-8")) > MAX_BYTES:

        raise ValueError("Documento demasiado grande")

    # DETECTAR FORMATO AUTOMATICAMENTE

    if (
        contenido.startswith("<?xml")
        or contenido.startswith("<ss:Workbook")
    ):

        filas = leer_xml(contenido)

        formato = "XML"

    elif contenido.startswith("<"):

        raise ValueError(
            "El proveedor ha devuelto HTML en lugar de datos"
        )

    else:

        filas = list(
            csv.reader(io.StringIO(contenido))
        )

        formato = "CSV"

    cabecera = None

    fecha_composicion = None

    inicio = 0

    # DETECTAR FECHA Y CABECERA

    for i, fila in enumerate(filas):

        if not fila:
            continue

        columnas = [
            c.strip()
            for c in fila
        ]

        if (
            "as of" in columnas[0].casefold()
            and len(columnas) > 1
        ):

            fecha_composicion = columnas[1]

        if {
            "Name",
            "Weight (%)",
            "Asset Class"
        }.issubset(columnas):

            cabecera = columnas

            inicio = i + 1

            break

    if cabecera is None:

        raise ValueError(
            "Formato de composicion no reconocido"
        )

    # VALIDAR FECHA REAL

    fecha = interpretar_fecha(fecha_composicion)

    ahora = datetime.now(timezone.utc)

    if fecha is None:

        raise ValueError(
            "Fecha de composicion no reconocida"
        )

    antiguedad = (
        ahora.date() - fecha
    ).days

    if not 0 <= antiguedad <= MAX_DIAS_COMPOSICION:

        raise ValueError(
            "Composicion futura o demasiado antigua"
        )

    empresas = []

    filas_omitidas = 0

    # PROCESAR POSICIONES DE RENTA VARIABLE

    for fila in filas[inicio:]:

        if len(fila) != len(cabecera):
            continue

        datos = dict(zip(cabecera, fila))

        if (
            datos.get("Asset Class", "")
            .strip()
            .casefold() != "equity"
        ):

            continue

        try:

            peso = float(
                datos["Weight (%)"]
                .replace(",", "")
                .strip()
            )

        except (ValueError, KeyError):

            filas_omitidas += 1

            continue

        nombre = datos.get("Name", "").strip()

        if (
            not nombre
            or not math.isfinite(peso)
            or not 0 <= peso <= 100
        ):

            filas_omitidas += 1

            continue

        empresas.append({

            "nombre": nombre,

            "ticker": (
                datos.get("Ticker", "").strip()
                or datos.get("Issuer Ticker", "").strip()
            ),

            "isin": datos.get("ISIN", "").strip(),

            "peso": peso,

            "sector": datos.get("Sector", "").strip(),

            "pais": datos.get("Location", "").strip(),

            "bolsa": datos.get("Exchange", "").strip(),

            "divisa": datos.get(
                "Market Currency", ""
            ).strip()
        })

    # VALIDAR COMPOSICION

    if len(empresas) < MIN_POSICIONES:

        raise ValueError(
            f"Composicion incompleta: "
            f"{len(empresas)} posiciones"
        )

    empresas.sort(
        key=lambda e: e["peso"],
        reverse=True
    )

    peso_total = math.fsum(
        e["peso"]
        for e in empresas
    )

    if not 85 <= peso_total <= 105:

        raise ValueError(
            f"Peso total incoherente: {peso_total:.2f} %"
        )

    # CALCULAR DISTRIBUCION

    sectores = {}

    paises = {}

    for empresa in empresas:

        sector = empresa["sector"] or "Desconocido"

        pais = empresa["pais"] or "Desconocido"

        sectores[sector] = (

            sectores.get(sector, 0)
            + empresa["peso"]
        )

        paises[pais] = (

            paises.get(pais, 0)
            + empresa["peso"]
        )

    # INFORMAR DE LIMITACIONES DEL XML

    aviso = None

    if formato == "XML":

        aviso = (
            "El XML no incluye bolsa, pais ni ISIN individual. "
            "Los tickers requieren verificacion antes de cotizar."
        )

    # RESULTADO FINAL

    return {

        "empresas": empresas,

        "total_posiciones": len(empresas),

        "peso_total": round(peso_total, 4),

        "sectores": sectores,

        "paises": paises,

        "filas_omitidas": filas_omitidas,

        "fecha_composicion": fecha_composicion,

        "fecha_composicion_iso": fecha.isoformat(),

        "antiguedad_composicion_dias": antiguedad,

        "ultima_consulta": ahora.isoformat(),

        "tipo_dato": "Composicion del ETF de referencia",

        "fuente": FUENTE,

        "url_descarga": url_descarga,

        "formato": formato,

        "desde_cache": False,

        "aviso_composicion": aviso
    }


# GUARDAR COMPOSICION VALIDA

def guardar_cache(
    contenido,
    url_descarga,
    fecha_descarga
):

    datos = {

        "contenido": contenido,

        "url_descarga": url_descarga,

        "fecha_descarga": fecha_descarga
    }

    try:

        ARCHIVO_CACHE.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporal = ARCHIVO_CACHE.with_suffix(".tmp")

        temporal.write_text(

            json.dumps(
                datos,
                ensure_ascii=False
            ),

            encoding="utf-8"
        )

        temporal.replace(ARCHIVO_CACHE)

        return True

    except OSError:

        logger.exception(
            "No se pudo guardar la cache de iShares"
        )

        return False


# CONSERVAR AVISOS EXISTENTES

def agregar_aviso(resultado, aviso):

    anterior = resultado.get("aviso_composicion")

    resultado["aviso_composicion"] = (

        anterior + " " + aviso

        if anterior else aviso
    )


# RECUPERAR COMPOSICION ALMACENADA

def leer_cache():

    if not ARCHIVO_CACHE.exists():
        return None

    try:

        datos = json.loads(

            ARCHIVO_CACHE.read_text(
                encoding="utf-8"
            )
        )

        fecha_descarga = datetime.fromisoformat(
            datos["fecha_descarga"]
        )

        if fecha_descarga.tzinfo is None:
            return None

        horas = (

            datetime.now(timezone.utc)
            - fecha_descarga

        ).total_seconds() / 3600

        origen = datos["url_descarga"]

        if (
            horas < 0

            or origen not in URLS_COMPOSICION + [

                FUENTE_MANUAL,

                FUENTE_XML_MANUAL
            ]
        ):

            return None

        resultado = procesar_composicion(

            datos["contenido"],

            origen
        )

        resultado.update({

            "desde_cache": True,

            "ultima_consulta": datos["fecha_descarga"],

            "antiguedad_cache_horas": round(horas, 2)
        })

        agregar_aviso(
            resultado,
            "Composicion recuperada de la cache local."
        )

        if origen in (
            FUENTE_MANUAL,
            FUENTE_XML_MANUAL
        ):

            agregar_aviso(
                resultado,
                "Documento importado manualmente."
            )

        return resultado

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        csv.Error,
        ET.ParseError
    ):

        logger.warning(
            "Cache de iShares no disponible o no valida"
        )

        return None


# IMPORTACION MANUAL DE EMERGENCIA

def importar_csv(ruta):

    # Admite CSV oficial y Excel XML oficial
    # del mismo ETF.

    contenido = Path(ruta).read_text(
        encoding="utf-8-sig"
    )

    origen = (

        FUENTE_XML_MANUAL

        if contenido.lstrip().startswith("<")

        else FUENTE_MANUAL
    )

    resultado = procesar_composicion(
        contenido,
        origen
    )

    cache = leer_cache()

    if cache and (

        resultado["fecha_composicion_iso"]

        < cache["fecha_composicion_iso"]
    ):

        raise ValueError(
            "El documento importado es anterior a la cache"
        )

    if not guardar_cache(

        contenido,

        origen,

        resultado["ultima_consulta"]
    ):

        raise RuntimeError(
            "No se pudo guardar el documento importado"
        )

    return leer_cache()


# DESCARGAR COMPOSICION DEL ETF

def obtener_composicion():

    cache = leer_cache()

    # UTILIZAR CACHE RECIENTE

    if cache and (

        cache["antiguedad_cache_horas"]

        < HORAS_CACHE
    ):

        logger.info(
            "Utilizando cache reciente de iShares"
        )

        return cache

    errores = []

    # PRIORIZAR DESCARGA OFICIAL XML

    for url in URLS_COMPOSICION:

        try:

            respuesta = requests.get(

                url,

                timeout=(5, 25),

                headers={

                    "User-Agent": "WorldMarketAI/0.4",

                    "Accept": (
                        "application/vnd.ms-excel,"
                        "text/csv,application/xml,*/*"
                    ),

                    "Accept-Language": "en-GB,en;q=0.9"
                }
            )

            respuesta.raise_for_status()

            contenido = respuesta.content.decode(
                "utf-8-sig"
            )

            resultado = procesar_composicion(

                contenido,

                url
            )

            # NO SUSTITUIR DATOS POR OTROS MAS ANTIGUOS

            if cache and (

                resultado["fecha_composicion_iso"]

                < cache["fecha_composicion_iso"]
            ):

                raise ValueError(

                    "La composicion descargada es "
                    "anterior a la cache"
                )

            guardar_cache(

                contenido,

                url,

                resultado["ultima_consulta"]
            )

            logger.info(

                "Composicion iShares (%s): %s posiciones",

                resultado["formato"],

                resultado["total_posiciones"]
            )

            return resultado

        except (

            requests.RequestException,

            ValueError,

            csv.Error,

            ET.ParseError

        ) as error:

            errores.append(str(error))

            logger.warning(

                "Error descargando composicion: %s",

                error
            )

    # RECUPERAR ULTIMA COPIA VALIDA

    if cache:

        agregar_aviso(

            cache,

            "No se pudo actualizar iShares; "
            "se utiliza la ultima copia valida."
        )

        return cache

    # NO INVENTAR DATOS SI FALLAN LAS FUENTES

    raise RuntimeError(

        "No se ha podido obtener una composicion "
        "valida de iShares. "

        + " | ".join(errores)
    )
