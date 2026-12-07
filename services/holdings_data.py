
import csv
import math
import io

from datetime import datetime, timezone

import requests


# FUENTE DE LA COMPOSICIÓN

FUENTE = (
    "https://www.ishares.com/uk/individual/en/"
    "products/251882/ishares-core-msci-world-ucits-etf-swda"
)

URL_COMPOSICION = (
    "https://www.ishares.com/uk/individual/en/"
    "products/251882/ishares-core-msci-world-ucits-etf/"
    "latest-holdings.csv"
)


# DESCARGAR COMPOSICIÓN DEL ETF

def obtener_composicion():

    respuesta = requests.get(
        URL_COMPOSICION,
        timeout=30,
        headers={
            "User-Agent": "WorldMarketAI/0.1"
        }
    )

    respuesta.raise_for_status()

    contenido = respuesta.content.decode("utf-8-sig")

    filas = list(
        csv.reader(io.StringIO(contenido))
    )

    empresas = []
    fecha_composicion = None
    cabecera = None
    inicio = None
    filas_omitidas = 0

    # DETECTAR FECHA Y CABECERA DEL CSV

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
            "Formato de composición no reconocido"
        )

    # PROCESAR TODAS LAS POSICIONES

    for fila in filas[inicio:]:

        if len(fila) != len(cabecera):
            continue

        datos = dict(zip(cabecera, fila))

        # Excluir efectivo y derivados

        if datos.get("Asset Class", "").strip() != "Equity":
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

        if not math.isfinite(peso) or peso < 0:

            filas_omitidas += 1
            continue

        nombre = datos.get("Name", "").strip()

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
            "isin": datos.get("ISIN", "").strip(),
            "peso": peso,
            "sector": datos.get("Sector", "").strip(),
            "pais": datos.get("Location", "").strip(),
            "bolsa": datos.get("Exchange", "").strip(),
            "divisa": datos.get(
                "Market Currency", ""
            ).strip()
        })

    if not empresas:
        raise ValueError(
            "No se han obtenido posiciones validas"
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

    sectores = {}
    paises = {}

    for empresa in empresas:

        sector = empresa["sector"] or "Desconocido"
        pais = empresa["pais"] or "Desconocido"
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
        "ultima_consulta": datetime.now(
            timezone.utc
        ).isoformat(),
        "tipo_dato": "Composicion del ETF de referencia",
        "fuente": FUENTE
    }
