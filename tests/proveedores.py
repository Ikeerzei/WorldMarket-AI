"""Proveedores simulados: contestan con el mismo formato que los reales, sin salir a la red.

Cada prueba cambia los datos que necesita. Las cuentas de `cuentas_sec.json` son reales: un
extracto de lo que cinco empresas habían presentado a la SEC hasta el 01/01/2027.
"""

import json
import math
import random
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit
from xml.sax.saxutils import escape

from database import storage
from services import cambio_euro, eodhd, fundamentals_data, ishares
from services.calendar_data import LONDRES, NUEVA_YORK, sesiones
from services.descarga_segura import DescargaRechazada
from services.empresas import EMPRESAS
from services.fidelity_nav import ISIN, NOMBRE


AHORA = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)  # Jueves, antes de que abra Nueva York.
AYER = "2026-12-30"
CLAVE = "clave-de-prueba"
CUENTAS = json.loads((Path(__file__).parent / "cuentas_sec.json").read_text(encoding="utf-8"))
PROVEEDORES = {
    "www.blackrock.com": "ishares", "data-api.ecb.europa.eu": "bce", "eodhd.com": "eodhd", "data.sec.gov": "sec",
}
MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sept", "Oct", "Nov", "Dec")


def precios_al_azar(cantidad, *, rachas=True, deriva=0.0, semilla=1):
    """Precios desde 100. Con `rachas`, los periodos tranquilos y agitados duran varios meses."""
    azar, precios = random.Random(semilla), [100.0]
    for i in range(1, cantidad):
        volatilidad = (0.004 if (i // 120) % 2 else 0.016) if rachas else 0.01
        precios.append(precios[-1] * math.exp(azar.gauss(deriva, volatilidad)))
    return precios


def laborables(inicio, fin):
    dia, final, dias = date.fromisoformat(inicio), date.fromisoformat(fin), []
    while dia <= final:
        if dia.weekday() < 5:
            dias.append(dia.isoformat())
        dia += timedelta(days=1)
    return dias


def hechos_sec(simbolo):
    """Las cuentas del extracto, con la estructura de la SEC."""
    hechos = {}
    for clave, filas in CUENTAS[simbolo].items():
        concepto, unidad = clave.split("|")
        hechos.setdefault(concepto, {"units": {}})["units"][unidad] = [
            {**({"start": inicio} if inicio else {}), "end": fin, "val": valor, "form": informe, "filed": presentado}
            for inicio, fin, valor, informe, presentado in filas
        ]
    return hechos


def excel(hojas):
    def fila(celdas):
        datos = (f'<ss:Cell><ss:Data ss:Type="String">{escape(str(celda))}</ss:Data></ss:Cell>' for celda in celdas)
        return f"<ss:Row>{''.join(datos)}</ss:Row>"
    cuerpo = "".join(
        f'<ss:Worksheet ss:Name="{nombre}"><ss:Table>{"".join(map(fila, filas))}</ss:Table></ss:Worksheet>'
        for nombre, filas in hojas.items()
    )
    return (
        f'<?xml version="1.0"?>\n<ss:Workbook xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">{cuerpo}</ss:Workbook>'
    ).encode("utf-8")


class Proveedores:
    def __init__(self):
        self.consultas = []  # (proveedor, ruta) de cada petición.
        self.fallan = set()  # Proveedores o rutas que no responden.
        self.iwda = dict.fromkeys(sesiones(LONDRES, "2009-09-25", AYER), 100.0)
        self.ficha_iwda = {"ISIN": ishares.ISIN, "Share Class Currency": "USD"}
        self.fecha_posiciones = AYER
        self.pesos = {"AAPL": 5.72, "MSFT": 3.76, "NVDA": 3.61, "GOOGL": 1.91, "GOOG": 1.51}
        self.precios_ishares = {}  # Solo los que deban ser distintos de los de EODHD.
        self.cambio = dict.fromkeys(laborables("2009-09-01", AYER), 1.25)
        self.nav = {dia: 14.0 for dia in laborables("2026-11-02", AYER)}
        self.ficha_fondo = {"Code": ISIN, "Exchange": "EUFUND", "Name": NOMBRE, "ISIN": ISIN, "Currency": "EUR"}
        dias = sesiones(NUEVA_YORK, "2025-12-15", AYER)
        self.cierres = {empresa.simbolo: {dia: (100.0, 100.0) for dia in dias} for empresa in EMPRESAS}
        self.cuentas = {simbolo: hechos_sec(simbolo) for simbolo in CUENTAS}

    def subir(self, simbolo, *, desde="2026-10-01", total=0.30):
        """Hace que una acción suba de forma regular hasta el final."""
        dias = [dia for dia in self.cierres[simbolo] if dia >= desde]
        for paso, dia in enumerate(dias, start=1):
            precio = 100.0 * (1 + total) ** (paso / len(dias))
            self.cierres[simbolo][dia] = (precio, precio)

    def contar(self, proveedor):
        return sum(nombre == proveedor for nombre, _ in self.consultas)

    def descargar(self, url, **_opciones):
        partes = urlsplit(url)
        proveedor, ruta = PROVEEDORES[partes.hostname], partes.path.removeprefix("/api/")
        self.consultas.append((proveedor, ruta))
        if {proveedor, ruta} & self.fallan:
            raise DescargaRechazada("Tiempo de espera agotado")
        return getattr(self, f"_{proveedor}")(ruta, dict(parse_qsl(partes.query)))

    def _bce(self, _ruta, _parametros):
        filas = [f"EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,{dia},{valor}" for dia, valor in self.cambio.items()]
        return "\r\n".join(["KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE", *filas]).encode()

    def _eodhd(self, ruta, parametros):
        if ruta.startswith("search/"):
            return json.dumps([self.ficha_fondo]).encode()
        simbolo = ruta.removeprefix("eod/").rpartition(".")[0]
        serie = {dia: (valor, valor) for dia, valor in self.nav.items()} if simbolo == ISIN else self.cierres[simbolo]
        return json.dumps([
            {"date": dia, "open": cierre, "high": cierre, "low": cierre, "close": cierre, "adjusted_close": ajustado, "volume": 1}
            for dia, (cierre, ajustado) in serie.items() if parametros["from"] <= dia <= parametros.get("to", "9999")
        ]).encode()

    def _sec(self, ruta, _parametros):
        cik = int(ruta.rpartition("CIK")[2].removesuffix(".json"))
        simbolo = next(empresa.simbolo for empresa in EMPRESAS if empresa.cik == cik)
        return json.dumps({"cik": cik, "entityName": simbolo, "facts": {"us-gaap": self.cuentas[simbolo]}}).encode()

    def _ishares(self, _ruta, _parametros):
        def fecha(dia):
            ano, mes, numero = dia.split("-")
            return f"{numero}/{MESES[int(mes) - 1]}/{ano}"
        return excel({
            "Key Facts": list(self.ficha_iwda.items()),
            "Historical NAVs": [["Historical NAVs"], *([fecha(dia), valor] for dia, valor in reversed(self.iwda.items())), []],
            "Holdings": [["All"], ["as of", fecha(self.fecha_posiciones)], list(self._posicion(None)), *(
                list(posicion.values()) for posicion in self._posiciones()
            ), ["Aviso legal"]],
        })

    def _posiciones(self):
        for empresa in EMPRESAS:
            dias = [dia for dia in self.cierres[empresa.simbolo] if dia <= self.fecha_posiciones]
            cierre = self.cierres[empresa.simbolo][max(dias)][0]
            for ticker, nombre in empresa.posiciones:
                yield self._posicion(ticker, f"{nombre} INC", self.pesos.get(ticker, 1.0), self.precios_ishares.get(ticker, cierre))
        for numero in range(700):
            yield self._posicion(f"X{numero}", f"OTRA {numero}", 0.1, 50.0)
        yield self._posicion("USD", "USD CASH", 0.3, 1.0, clase="Cash")

    @staticmethod
    def _posicion(ticker, nombre="", peso=0.0, precio=1.0, clase="Equity"):
        return {
            "Issuer Ticker": ticker, "Name": nombre, "Sector": "Sector", "Asset Class": clase,
            "Market Value": f"USD {1_000_000 * precio:,.2f}", "Weight (%)": f"{peso:.2f}",
            "Notional Value": f"{1_000_000 * precio:,.2f}", "Nominal": "1,000,000.00", "Market Currency": "USD",
        }


class PruebaConProveedores(TestCase):
    """Prepara los proveedores, una base de datos vacía y una clave de EODHD falsa."""

    def setUp(self):
        self.red = Proveedores()
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        for parche in (
            patch.object(storage, "CARPETA_DATOS", Path(temporal.name)),
            patch.object(storage, "RUTA_DB", Path(temporal.name) / "prueba.db"),
            patch.dict("os.environ", EODHD_API_KEY=CLAVE),
            *(
                patch.object(modulo, "descargar_pagina", self.red.descargar)
                for modulo in (cambio_euro, eodhd, fundamentals_data, ishares)
            ),
        ):
            parche.start()
            self.addCleanup(parche.stop)

    def olvidar(self):
        """Empieza sin ninguna respuesta guardada."""
        storage.RUTA_DB.unlink(missing_ok=True)
