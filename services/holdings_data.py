
import csv
import math
import io
import json
import logging

from pathlib import Path
from datetime import datetime, timezone

import requests


# CONFIGURACIÓN GENERAL

logger = logging.getLogger(__name__)

FUENTE = (
    "https://www.ishares.com/uk/individual/en/"
    "products/251882/ishares-msci-world-ucits-etf-acc-fund"
)

URL_COMPOSICION = (
    "https://www.ishares.com/uk/individual/en/"
    "products/251882/ishares-core-msci-world-ucits-etf/"
    "1506575576011.ajax?"
    "dataType=fund&fileName=SWDA_holdings&fileType=csv"
)

URLS_COMPOSICION = [

    URL_COMPOSICION,

    (
        "https://www.ishares.com/uk/individual/en/"
        "products/251882/ishares-core-msci-world-ucits-etf/"
        "latest-holdings.csv"
    )
]


# CONFIGURACIÓN DE LA CACHÉ

DIRECTORIO_DATOS = (
    Path(__file__).resolve().parent.parent / "data"
)

ARCHIVO_CACHE = (
    DIRECTORIO_DATOS / "holdings_cache.json"
)

HORAS_CACHE = 6

MAX_DIAS_COMPOSICION = 7

MIN_POSICIONES = 500


# INTERPRETAR LA FECHA DE COMPOSICIÓN

def interpretar_fecha(valor):

    if not valor:
        return None

    valor = valor.strip().replace("Sept", "Sep")

    formatos = [

        "%b %d, %Y",
        "%B %d, %Y",
        "%d/%b/%Y",
        "%d-%b-%Y",
        "%d.%b.%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%d/%m/%Y",
        "%Y-%m-%d"
    ]

    for formato in formatos:

        try:

            return datetime.strptime(
                valor,
                formato
            ).date()

        except ValueError:

            continue

    return None


# PROCESAR Y VALIDAR EL CSV

def procesar_composicion(
    contenido,
    url_descarga
):

    filas = list(
        csv.reader(
            io.StringIO(contenido)
        )
    )

    empresas = []

    fecha_composicion = None

    cabecera = None

    inicio = None

    filas_omitidas = 0

    # DETECTAR FECHA Y CABECERA

    for i, fila in enumerate(filas):

        if not fila:

            continue

        columnas = [

            columna.strip()

            for columna in fila
        ]

        if "as of" in columnas[0].casefold():

            if len(columnas) > 1:

                fecha_composicion = columnas[1]

        if (

            "Name" in columnas

            and "Weight (%)" in columnas

            and "Asset Class" in columnas
        ):

            cabecera = columnas

            inicio = i + 1

            break

    if cabecera is None:

        raise ValueError(
            "Formato CSV de iShares no reconocido"
        )

    # VALIDAR FECHA

    fecha = interpretar_fecha(
        fecha_composicion
    )

    if fecha is None:

        raise ValueError(
            "Fecha de composicion no reconocida"
        )

    hoy = datetime.now(timezone.utc).date()

    antiguedad_dias = (
        hoy - fecha
    ).days

    if antiguedad_dias < 0:

        raise ValueError(
            "Fecha de composicion futura"
        )

    if antiguedad_dias > MAX_DIAS_COMPOSICION:

        raise ValueError(
            "Composicion demasiado antigua"
        )

    # PROCESAR TODAS LAS POSICIONES

    for fila in filas[inicio:]:

        if len(fila) != len(cabecera):

            continue

        datos = dict(
            zip(cabecera, fila)
        )

        # EXCLUIR EFECTIVO Y DERIVADOS

        if (
            datos.get("Asset Class", "").strip()
            != "Equity"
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

        if (
            not math.isfinite(peso)
            or peso < 0
            or peso > 100
        ):

            filas_omitidas += 1

            continue

        nombre = datos.get(
            "Name", ""
        ).strip()

        ticker = (

            datos.get("Ticker")

            or datos.get("Issuer Ticker")

            or ""

        ).strip()

        if not nombre:

            filas_omitidas += 1

            continue

        empresas.append({

            "nombre": nombre,

            "ticker": ticker,

            "isin": datos.get(
                "ISIN", ""
            ).strip(),

            "peso": peso,

            "sector": datos.get(
                "Sector", ""
            ).strip(),

            "pais": datos.get(
                "Location", ""
            ).strip(),

            "bolsa": datos.get(
                "Exchange", ""
            ).strip(),

            "divisa": datos.get(
                "Market Currency", ""
            ).strip()
        })

    # COMPROBAR QUE LA COMPOSICIÓN ES SUFICIENTE

    if len(empresas) < MIN_POSICIONES:

        raise ValueError(

            "Composicion incompleta: "

            f"{len(empresas)} posiciones"
        )

    empresas.sort(

        key=lambda empresa: empresa["peso"],

        reverse=True
    )

    # CALCULAR DISTRIBUCIÓN

    peso_total = sum(

        empresa["peso"]

        for empresa in empresas
    )

    # DETECTAR POSIBLES ERRORES EN LOS PESOS

    if not 85 <= peso_total <= 105:

        raise ValueError(

            "Peso total de renta variable incoherente: "

            f"{peso_total:.2f} %"
        )

    sectores = {}

    paises = {}

    for empresa in empresas:

        sector = (
            empresa["sector"] or "Desconocido"
        )

        pais = (
            empresa["pais"] or "Desconocido"
        )

        peso = empresa["peso"]

        sectores[sector] = (

            sectores.get(sector, 0) + peso
        )

        paises[pais] = (

            paises.get(pais, 0) + peso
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

        "antiguedad_composicion_dias": antiguedad_dias,

        "ultima_consulta": datetime.now(
            timezone.utc
        ).isoformat(),

        "tipo_dato": (
            "Composicion del ETF de referencia"
        ),

        "fuente": FUENTE,

        "url_descarga": url_descarga,

        "desde_cache": False,

        "aviso_composicion": None
    }


# GUARDAR LA ÚLTIMA COMPOSICIÓN VÁLIDA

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

        DIRECTORIO_DATOS.mkdir(
            parents=True,
            exist_ok=True
        )

        temporal = ARCHIVO_CACHE.with_suffix(
            ".tmp"
        )

        temporal.write_text(

            json.dumps(
                datos,
                ensure_ascii=False
            ),

            encoding="utf-8"
        )

        temporal.replace(
            ARCHIVO_CACHE
        )

    except OSError:

        logger.exception(
            "No se pudo guardar la cache de iShares"
        )


# RECUPERAR COMPOSICIÓN ALMACENADA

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

        ahora = datetime.now(timezone.utc)

        horas = (

            ahora - fecha_descarga

        ).total_seconds() / 3600

        if horas < 0:

            return None

        if datos["url_descarga"] not in URLS_COMPOSICION:

            return None

        # VOLVER A VALIDAR LOS DATOS GUARDADOS

        resultado = procesar_composicion(

            datos["contenido"],

            datos["url_descarga"]
        )

        resultado["desde_cache"] = True

        resultado["ultima_consulta"] = (

            datos["fecha_descarga"]
        )

        resultado["antiguedad_cache_horas"] = (

            round(horas, 2)
        )

        resultado["aviso_composicion"] = (

            "Composicion recuperada de la cache local. "
            "Consultar la fecha real de composicion."
        )

        return resultado

    except (

        OSError,

        ValueError,

        TypeError,

        KeyError,

        AttributeError

    ):

        logger.warning(

            "Cache de iShares no disponible o no valida"
        )

        return None


# DESCARGAR COMPOSICIÓN DEL ETF

def obtener_composicion():

    cache = leer_cache()

    # UTILIZAR CACHÉ RECIENTE

    if cache:

        if (
            cache["antiguedad_cache_horas"]
            < HORAS_CACHE
        ):

            logger.info(

                "Utilizando cache reciente de iShares"
            )

            return cache

    errores = []

    # INTENTAR LAS DIRECCIONES DE DESCARGA

    for url in URLS_COMPOSICION:

        try:

            respuesta = requests.get(

                url,

                timeout=(5, 20),

                headers={

                    "User-Agent": "WorldMarketAI/0.4",

                    "Accept": (
                        "text/csv,application/octet-stream,*/*"
                    ),

                    "Accept-Language": "en-GB,en;q=0.9"
                }
            )

            respuesta.raise_for_status()

            contenido = respuesta.content.decode(
                "utf-8-sig"
            )

            # EVITAR PROCESAR PÁGINAS WEB COMO CSV

            inicio = contenido.lstrip().casefold()

            if (

                inicio.startswith("<!doctype html")

                or inicio.startswith("<html")
            ):

                raise ValueError(
                    "iShares ha devuelto HTML en lugar de CSV"
                )

            resultado = procesar_composicion(

                contenido,

                url
            )

            # NO SUSTITUIR UNA COPIA POR OTRA MÁS ANTIGUA

            if cache and (

                resultado["fecha_composicion_iso"]

                < cache["fecha_composicion_iso"]
            ):

                raise ValueError(

                    "La composicion descargada es anterior "
                    "a la almacenada"
                )

            guardar_cache(

                contenido,

                url,

                resultado["ultima_consulta"]
            )

            logger.info(

                "Composicion de iShares obtenida: %s posiciones",

                resultado["total_posiciones"]
            )

            return resultado

        except (

            requests.RequestException,

            ValueError,

            csv.Error

        ) as error:

            errores.append(str(error))

            logger.warning(

                "Error descargando iShares: %s",

                error
            )

    # UTILIZAR LA ÚLTIMA COPIA VÁLIDA

    if cache:

        cache["aviso_composicion"] = (

            "No se pudo actualizar iShares. "
            "Se utiliza la ultima composicion valida "
            "almacenada."
        )

        logger.warning(

            cache["aviso_composicion"]
        )

        return cache

    # NO INVENTAR DATOS SI FALLAN TODAS LAS FUENTES

    raise RuntimeError(

        "No se ha podido obtener una composicion "

        "valida de iShares. "

        + " | ".join(errores)
    )
