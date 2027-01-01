"""Cuentas oficiales de las empresas, tal como las presentan a la SEC de Estados Unidos.

La SEC publica gratis los datos contables de cada informe anual (10-K) y trimestral (10-Q). Los
trimestrales solo traen cifras acumuladas desde que empezó el ejercicio, así que los últimos doce
meses se reconstruyen: ejercicio anterior + acumulado de este año − acumulado de hace un año.
"""

import json
import logging
from datetime import date, datetime, timedelta, timezone

from database.respuestas import con_respaldo
from services.descarga_segura import DescargaRechazada, descargar_pagina


API = "https://data.sec.gov/api/xbrl/companyfacts/CIK{:010d}.json"
PAGINA = "https://www.sec.gov/edgar/browse/?CIK={}"
# La SEC pide que los programas se identifiquen y no pasen de diez consultas por segundo.
CABECERAS = {"User-Agent": "WorldMarketAI/0.5"}
MAX_BYTES = 30 * 1024 * 1024
MAX_SEGUNDOS = 40

VENTAS = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenuesNetOfInterestExpense")
BENEFICIO = ("NetIncomeLoss", "ProfitLoss")
CAJA = ("NetCashProvidedByUsedInOperatingActivities",)
INVERSION = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")
ACCIONES = ("WeightedAverageNumberOfDilutedSharesOutstanding",)
DIVIDENDOS = ("PaymentsOfDividends",)
DIVIDENDO_POR_ACCION = ("CommonStockDividendsPerShareDeclared",)
EFECTIVO = "CashAndCashEquivalentsAtCarryingValue"
INVERSIONES = ("MarketableSecuritiesCurrent", "ShortTermInvestments", "DebtSecuritiesCurrent")
VENCE_ESTE_ANO = ("DebtCurrent", "LongTermDebtCurrent")
DEUDA_TOTAL = "LongTermDebt"
OTRA_DEUDA_A_CORTO = ("CommercialPaper", "ShortTermBorrowings")  # Solo la tienen algunas empresas.

TRIMESTRE, EJERCICIO = (80, 100), (350, 380)  # Días que dura cada periodo.
ANO = timedelta(days=364)  # Muchas empresas cierran en un día de la semana, no en una fecha.
HOLGURA = 10
CAMBIO_ADMITIDO_ACCIONES = 0.05  # De un trimestre al siguiente.

logger = logging.getLogger(__name__)


# LEER LOS DATOS DE LA SEC

def _anotaciones(hechos, concepto, unidad):
    """Lo que ha declarado la empresa sobre un concepto, de lo más antiguo a lo más reciente."""
    anotaciones = ((hechos.get(concepto) or {}).get("units") or {}).get(unidad) or []
    informes = [anotacion for anotacion in anotaciones if str(anotacion.get("form")).startswith(("10-K", "10-Q"))]
    return sorted(informes, key=lambda anotacion: anotacion["filed"])


def _periodos(hechos, conceptos, unidad="USD"):
    """{(inicio, fin): importe} del concepto con el dato más reciente. Manda la última versión presentada."""
    elegido = {}
    for concepto in conceptos:
        periodos = {
            (date.fromisoformat(anotacion["start"]), date.fromisoformat(anotacion["end"])): anotacion["val"]
            for anotacion in _anotaciones(hechos, concepto, unidad) if anotacion.get("start")
        }
        if periodos and (not elegido or _final(periodos) > _final(elegido)):
            elegido = periodos
    return elegido


def _saldo(hechos, concepto, dia):
    """Importe de un concepto del balance en una fecha, o None si no consta."""
    saldos = [a["val"] for a in _anotaciones(hechos, concepto, "USD") if not a.get("start") and a["end"] == dia.isoformat()]
    return saldos[-1] if saldos else None


def _final(periodos):
    return max(fin for _, fin in periodos)


def _buscar(periodos, duracion, *, inicio=None, fin=None):
    """Importe del periodo que dura lo indicado y empieza o acaba en esa fecha, días arriba o abajo."""
    def cerca(dia, buscado):
        return buscado is None or abs((dia - buscado).days) <= HOLGURA

    encontrados = [
        periodo for periodo in periodos
        if duracion[0] <= (periodo[1] - periodo[0]).days <= duracion[1] and cerca(periodo[0], inicio) and cerca(periodo[1], fin)
    ]
    return max(encontrados, key=lambda periodo: periodo[1], default=None)


# CALCULAR

def _doce_meses(periodos, fin):
    """Suma de los últimos doce meses hasta `fin`."""
    if ejercicio := _buscar(periodos, EJERCICIO, fin=fin):
        return periodos[ejercicio]
    acumulados = [periodo for periodo in periodos if abs((periodo[1] - fin).days) <= HOLGURA]
    if not acumulados:
        return None
    inicio, cierre = min(acumulados)  # El más largo: desde que empezó el ejercicio.
    duracion = (cierre - inicio).days
    anterior = _buscar(periodos, EJERCICIO, fin=inicio - timedelta(days=1))
    comparable = _buscar(periodos, (duracion - HOLGURA, duracion + HOLGURA), fin=cierre - ANO)
    if anterior is None or comparable is None:
        return None
    return periodos[anterior] + periodos[inicio, cierre] - periodos[comparable]


def _trimestre(periodos, fin):
    """Importe del trimestre que acaba en `fin`. Si solo consta el acumulado, se le resta el anterior."""
    if trimestre := _buscar(periodos, TRIMESTRE, fin=fin):
        return periodos[trimestre]
    acumulado = _buscar(periodos, (170, 380), fin=fin)
    previo = acumulado and _buscar(periodos, (80, 290), inicio=acumulado[0], fin=fin - timedelta(days=91))
    return periodos[acumulado] - periodos[previo] if previo else None


def _crecimiento(periodos, fin):
    """Cambio del último trimestre respecto al mismo de hace un año. Sin sentido si entonces perdía."""
    ahora, antes = _trimestre(periodos, fin), _trimestre(periodos, fin - ANO)
    return (ahora / antes - 1) * 100 if ahora is not None and antes is not None and antes > 0 else None


def _acciones(hechos, fin):
    """Número de acciones, contando las opciones de los empleados.

    Las empresas con varias clases de acciones, como Visa, no lo declaran en un solo dato. Si
    reparten el mismo dividendo a todas, sale de dividir lo pagado entre el dividendo por acción.
    """
    declaradas = _periodos(hechos, ACCIONES, "shares")
    recientes = [periodo for periodo in declaradas if abs((periodo[1] - fin).days) <= HOLGURA]
    if recientes:
        return declaradas[max(recientes)]  # El periodo más corto: el trimestre, no el año.

    pagado, por_accion = _periodos(hechos, DIVIDENDOS), _periodos(hechos, DIVIDENDO_POR_ACCION, "USD/shares")
    estimadas = []
    for cierre in (fin - timedelta(days=91), fin):
        importe = _trimestre(pagado, cierre) if pagado else None
        dividendo = [periodo for periodo in por_accion if abs((periodo[1] - cierre).days) <= HOLGURA]
        if not importe or not dividendo or not por_accion[max(dividendo)]:
            return None
        estimadas.append(importe / por_accion[max(dividendo)])
    anterior, ultima = estimadas
    return ultima if abs(ultima / anterior - 1) <= CAMBIO_ADMITIDO_ACCIONES else None


def _primer_saldo(hechos, conceptos, fin):
    return next((saldo for concepto in conceptos if (saldo := _saldo(hechos, concepto, fin)) is not None), None)


def _presentacion(hechos, fin):
    """Día en que se presentaron las cuentas de ese trimestre."""
    return max(
        anotacion["filed"] for concepto in BENEFICIO for anotacion in _anotaciones(hechos, concepto, "USD")
        if anotacion["end"] == fin.isoformat()
    )


def _deuda(hechos, empresa, fin):
    """Préstamos y bonos pendientes, sin contar los alquileres."""
    a_largo, este_ano = _saldo(hechos, empresa.deuda_a_largo, fin), _primer_saldo(hechos, VENCE_ESTE_ANO, fin)
    if a_largo is None:
        return None
    if este_ano is None:
        # Si nada vence este año, algunas empresas solo declaran el total.
        return _saldo(hechos, DEUDA_TOTAL, fin)
    return a_largo + este_ano + (_primer_saldo(hechos, OTRA_DEUDA_A_CORTO, fin) or 0)


def _efectivo(hechos, empresa, fin):
    """Dinero disponible: efectivo e inversiones a corto plazo."""
    efectivo = _saldo(hechos, EFECTIVO, fin)
    inversiones = _primer_saldo(hechos, INVERSIONES, fin) if empresa.con_inversiones else 0
    return None if efectivo is None or inversiones is None else efectivo + inversiones


def resumir_cuentas(hechos, empresa):
    """Las cifras que usa el radar, al cierre del último trimestre presentado."""
    ventas, beneficio = _periodos(hechos, VENTAS), _periodos(hechos, BENEFICIO)
    if not ventas or not beneficio or _final(ventas) != _final(beneficio):
        raise ValueError(f"La SEC no tiene las cuentas completas de {empresa.nombre}")
    fin = _final(ventas)
    ventas_ano, beneficio_ano = _doce_meses(ventas, fin), _doce_meses(beneficio, fin)
    caja, inversion = (_doce_meses(_periodos(hechos, conceptos), fin) for conceptos in (CAJA, INVERSION))
    return {
        "trimestre": fin.isoformat(),
        "presentadas": _presentacion(hechos, fin),
        "beneficio_ano": beneficio_ano,
        "acciones": _acciones(hechos, fin),
        "metricas": {
            "crecimiento_ingresos_pct": _crecimiento(ventas, fin),
            "crecimiento_beneficios_pct": _crecimiento(beneficio, fin),
            "margen_beneficio_pct": beneficio_ano / ventas_ano * 100 if beneficio_ano is not None and ventas_ano else None,
            "flujo_caja_libre": caja - inversion if caja is not None and inversion is not None else None,
            "efectivo_total": _efectivo(hechos, empresa, fin),
            "deuda_total": _deuda(hechos, empresa, fin),
        },
    }


def _divisiones(cierres, desde):
    """Cuántas acciones de hoy equivalen a una de entonces, si la empresa las ha dividido después.

    `desde` es el día en que presentó las cuentas: las divisiones anteriores ya están en ellas.
    El cierre ajustado descuenta divisiones y dividendos: un salto grande entre ambos es una división.
    """
    antes = max((dia for dia in cierres if dia <= desde), default=None)
    if antes is None:
        return None
    (cierre, ajustado), (ultimo, ultimo_ajustado) = cierres[antes], cierres[max(cierres)]
    factor = (cierre / ajustado) / (ultimo / ultimo_ajustado)
    return 1 if 0.8 < factor < 1.25 else factor


def obtener_fundamentales(empresa, cierres, ahora=None):
    """Cuentas de una empresa y cuántas veces paga su precio el beneficio de un año (PER)."""
    ahora = ahora or datetime.now(timezone.utc)
    hoy = ahora.date().isoformat()

    def descargar():
        try:
            contenido = descargar_pagina(
                API.format(empresa.cik), cabeceras=CABECERAS, maximo=MAX_BYTES, tiempo=MAX_SEGUNDOS,
            )
        except DescargaRechazada as error:
            raise ValueError(f"La SEC no responde: {error}") from None
        try:
            datos = json.loads(contenido)
            if datos["cik"] != empresa.cik:
                raise ValueError
            cuentas = resumir_cuentas(datos["facts"]["us-gaap"], empresa)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ValueError(f"La SEC no ha devuelto unas cuentas completas de {empresa.nombre}") from None
        return {**cuentas, "comprobada": hoy}

    cuentas, _ = con_respaldo(
        f"cuentas:{empresa.simbolo}", descargar, fecha=lambda cuentas: cuentas["comprobada"], esperada=hoy, ahora=ahora,
    )
    precio, division = cierres[max(cierres)][0], _divisiones(cierres, cuentas["presentadas"])
    per = None
    if cuentas["acciones"] and division and cuentas["beneficio_ano"] and cuentas["beneficio_ano"] > 0:
        per = precio * cuentas["acciones"] * division / cuentas["beneficio_ano"]
    metricas = {**cuentas["metricas"], "per_actual": per}
    return {
        "simbolo": empresa.simbolo,
        "nombre": empresa.nombre,
        "fuente": PAGINA.format(empresa.cik),
        "divisa_financiera": "USD",
        "ultimo_trimestre_declarado": cuentas["trimestre"],
        "metricas": metricas,
        "datos_no_disponibles": [nombre for nombre, valor in metricas.items() if valor is None],
    }
