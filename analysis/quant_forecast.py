"""Rango de movimiento normal de la bolsa mundial, comprobado fuera de muestra.

No predice si la bolsa subirá o bajará: eso no ha superado a decir siempre «sube». Estima
cuánto suele moverse, que sí es previsible porque los periodos agitados se agrupan.

Cada rango reúne 8 de cada 10 resultados pasados, ajustados a lo movida que está la bolsa. Se
compara con el mismo rango sin ajustar y solo se publica si mejora con claridad en fechas que
el cálculo no había visto.
"""

import bisect
import itertools
import math
import random
import statistics
from datetime import date


HORIZONTES = {"semana": 5, "mes": 20}
COBERTURA = 0.80
MARGEN_COBERTURA = 0.05

# Memoria de la volatilidad: el valor clásico de RiskMetrics, fijado antes de evaluar.
DECAIMIENTO = 0.94
SESIONES_ARRANQUE = 60
SESIONES_APRENDIZAJE = 1000  # Unos cuatro años antes de la primera prueba.
MIN_PERIODOS = 100
MAX_AUSENTES = 0.01
BLOQUE = 60  # Un trimestre de sesiones.
MAX_AUSENTES_RECIENTES = 3  # En el último trimestre, que es el que fija la volatilidad actual.
REPETICIONES = 10_000
# La mejora debe ser de al menos un 1 % incluso en el extremo desfavorable del intervalo. Exigir
# solo que no toque el cero dejaría la publicación a merced del azar del remuestreo.
MEJORA_MINIMA = 0.01
SEMILLA = 2027


def _abstencion(motivo, **extra):
    return {"estado": "abstencion", "motivo": motivo, **extra}


def _alinear(datos, sesiones):
    """Coloca cada precio en su sesión. Una sesión ausente queda como None, sin inventar su precio."""
    fechas, precios = datos.get("fechas") or [], datos.get("precios") or []
    if datos.get("ticker") != "IWDA.AS" or datos.get("divisa") != "EUR" or datos.get("ajustado") is not True:
        raise ValueError("Identidad, moneda o ajuste del histórico no verificados")
    if not fechas or len(fechas) != len(precios):
        raise ValueError("Histórico ausente o desalineado")
    if any(anterior >= siguiente for anterior, siguiente in zip(fechas, fechas[1:])):
        raise ValueError("Fechas duplicadas o no crecientes")
    if any(
        isinstance(precio, bool) or not isinstance(precio, (int, float)) or not math.isfinite(precio) or precio <= 0
        for precio in precios
    ):
        raise ValueError("Precios inválidos")
    if datos.get("corte") and date.fromisoformat(fechas[-1]) > date.fromisoformat(datos["corte"][:10]):
        raise ValueError("El histórico contiene datos posteriores al corte")

    cierres = dict(zip(fechas, precios))
    if not sesiones or sesiones[-1] != fechas[-1] or not cierres.keys() <= set(sesiones):
        raise ValueError("El histórico no coincide con el calendario XAMS")
    serie = [cierres.get(sesion) for sesion in sesiones]
    if serie.count(None) > len(serie) * MAX_AUSENTES:
        raise ValueError("Faltan demasiadas sesiones en el histórico")
    if serie[-BLOQUE:].count(None) > MAX_AUSENTES_RECIENTES:
        raise ValueError("Faltan demasiadas sesiones recientes")
    return serie


def _volatilidad_diaria(serie):
    """Volatilidad de cada sesión, usando solo lo ocurrido hasta ella."""
    volatilidades = [None] * len(serie)
    varianza = anterior = None
    for i, precio in enumerate(serie):
        if precio is None:
            continue
        if anterior is not None:
            # Tras un hueco, el movimiento acumulado se reparte entre las sesiones que abarca.
            salto = i - anterior
            diaria = math.log(precio / serie[anterior]) ** 2 / salto
            peso = DECAIMIENTO ** salto
            varianza = diaria if varianza is None else peso * varianza + (1 - peso) * diaria
            if i >= SESIONES_ARRANQUE and varianza > 0:
                volatilidades[i] = math.sqrt(varianza)
        anterior = i
    return volatilidades


def _cuantil(ordenados, proporcion):
    posicion = (len(ordenados) - 1) * proporcion
    bajo = int(posicion)
    alto = min(bajo + 1, len(ordenados) - 1)
    return ordenados[bajo] + (ordenados[alto] - ordenados[bajo]) * (posicion - bajo)


def _rango(pasado, escala=1):
    """Entre qué valores quedó el 80 % central de los resultados pasados, ya ordenados."""
    cola = (1 - COBERTURA) / 2
    return _cuantil(pasado, cola) * escala, _cuantil(pasado, 1 - cola) * escala


def _error_rango(rango, observado):
    """Puntuación de Winkler: premia los rangos estrechos y castiga los resultados que quedan fuera."""
    inferior, superior = rango
    fuera = max(0, inferior - observado) + max(0, observado - superior)
    return superior - inferior + 2 / (1 - COBERTURA) * fuera


def _intervalo_diferencia(diferencias):
    """Intervalo del 95 % de la media, remuestreando trimestres enteros.

    Los periodos evaluados se solapan y las rachas duran semanas: tomar días sueltos haría
    parecer el resultado más seguro de lo que es.
    """
    cantidad = len(diferencias)
    acumulado = [0.0, *itertools.accumulate(diferencias + diferencias[:BLOQUE])]
    azar = random.Random(SEMILLA)
    bloques = math.ceil(cantidad / BLOQUE)
    medias = []
    for _ in range(REPETICIONES):
        inicios = (azar.randrange(cantidad) for _ in range(bloques))
        medias.append(sum(acumulado[inicio + BLOQUE] - acumulado[inicio] for inicio in inicios) / (bloques * BLOQUE))
    medias.sort()
    return medias[int(REPETICIONES * 0.025)], medias[int(REPETICIONES * 0.975)]


def _motivo_para_no_publicar(cobertura, mejora_desfavorable, tercios_que_mejoran):
    if abs(cobertura - COBERTURA) > MARGEN_COBERTURA:
        return "El rango no reúne 8 de cada 10 resultados"
    if mejora_desfavorable < MEJORA_MINIMA or tercios_que_mejoran < 2:
        return "La mejora frente al rango histórico no es estable"
    return None


def _evaluar_plazo(serie, volatilidades, plazo):
    """Recorre las sesiones en orden: en cada una solo conoce los periodos ya terminados."""
    ajustados, simples, pruebas = [], [], []
    for origen in range(plazo, len(serie)):
        inicio = origen - plazo
        if serie[origen] is not None and serie[inicio] is not None and volatilidades[inicio] is not None:
            rendimiento = math.log(serie[origen] / serie[inicio])
            bisect.insort(simples, rendimiento)
            bisect.insort(ajustados, rendimiento / volatilidades[inicio])

        final = origen + plazo
        if (
            origen >= SESIONES_APRENDIZAJE and final < len(serie)
            and serie[final] is not None and volatilidades[origen] is not None
        ):
            pruebas.append((
                _rango(ajustados, volatilidades[origen]), _rango(simples), math.log(serie[final] / serie[origen]),
            ))

    resultado = {"sesiones": plazo, "pruebas": len(pruebas), "periodos_independientes": len(pruebas) // plazo}
    if resultado["periodos_independientes"] < MIN_PERIODOS:
        return {**resultado, **_abstencion("No hay suficientes pruebas fuera de muestra")}

    errores = [_error_rango(ajustado, observado) for ajustado, _, observado in pruebas]
    referencia = [_error_rango(simple, observado) for _, simple, observado in pruebas]
    diferencias = [error - base for error, base in zip(errores, referencia)]
    error_referencia = statistics.fmean(referencia)
    # De menor a mayor mejora: una diferencia negativa es un error menor que el de la referencia.
    desfavorable, favorable = (-limite / error_referencia for limite in reversed(_intervalo_diferencia(diferencias)))
    cantidad = len(pruebas)
    tercios = [diferencias[n * cantidad // 3:(n + 1) * cantidad // 3] for n in range(3)]
    tercios_que_mejoran = sum(statistics.fmean(tercio) < 0 for tercio in tercios)
    cobertura = statistics.fmean(rango[0] <= valor <= rango[1] for rango, _, valor in pruebas)
    resultado.update({
        "cobertura_pct": 100 * cobertura,
        "cobertura_referencia_pct": 100 * statistics.fmean(rango[0] <= valor <= rango[1] for _, rango, valor in pruebas),
        "mejora_pct": 100 * (1 - statistics.fmean(errores) / error_referencia),
        "mejora_ic95_pct": (100 * desfavorable, 100 * favorable),
        "tercios_que_mejoran": tercios_que_mejoran,
    })
    if motivo := _motivo_para_no_publicar(cobertura, desfavorable, tercios_que_mejoran):
        return {**resultado, **_abstencion(motivo)}

    inferior, superior = ((math.exp(limite) - 1) * 100 for limite in _rango(ajustados, volatilidades[-1]))
    return {**resultado, "estado": "publicable", "inferior_pct": inferior, "superior_pct": superior}


def estimar_movimiento_normal(datos, sesiones):
    """Rango a una semana y a un mes desde el último cierre de IWDA.

    `sesiones` son las sesiones XAMS previstas entre la primera y la última fecha del histórico.
    """
    base = {"instrumento": "IWDA.AS", "fuente": datos.get("fuente"), "corte": datos.get("corte")}
    try:
        serie = _alinear(datos, sesiones)
    except (TypeError, ValueError) as error:
        return {**base, **_abstencion(str(error))}
    volatilidades = _volatilidad_diaria(serie)
    return {
        **base,
        "estado": "evaluado",
        "fecha_base": datos["fechas"][-1],
        "sesiones_ausentes": serie.count(None),
        "plazos": {nombre: _evaluar_plazo(serie, volatilidades, plazo) for nombre, plazo in HORIZONTES.items()},
        "limitacion": "El pasado no garantiza el futuro. IWDA es una referencia, no el fondo Fidelity.",
    }


def comparar_direccion(datos, sesiones):
    """Aciertos de predecir la dirección con la frecuencia pasada frente a decir siempre «sube».

    Solo la usa `tools/evaluar_prevision.py`: explica por qué el bot no predice subidas ni bajadas.
    """
    serie = _alinear(datos, sesiones)
    resultados = {}
    for nombre, plazo in HORIZONTES.items():
        aciertos = subidas = pruebas = 0
        for origen in range(SESIONES_APRENDIZAJE, len(serie) - plazo, plazo):
            if serie[origen] is None or serie[origen + plazo] is None:
                continue
            pasado = [
                serie[inicio + plazo] > serie[inicio]
                for inicio in range(origen - plazo, -1, -plazo)
                if serie[inicio] is not None and serie[inicio + plazo] is not None
            ]
            subio = serie[origen + plazo] > serie[origen]
            aciertos += (sum(pasado) * 2 >= len(pasado)) == subio
            subidas += subio
            pruebas += 1
        resultados[nombre] = {
            "pruebas": pruebas,
            "aciertos_pct": 100 * aciertos / pruebas if pruebas else None,
            "siempre_sube_pct": 100 * subidas / pruebas if pruebas else None,
        }
    return resultados
