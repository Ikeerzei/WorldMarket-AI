
import math


# IDENTIFICAR CADA POSICIÓN

def clave_posicion(empresa):

    return (
        empresa["ticker"],
        empresa["bolsa"],
        empresa["divisa"]
    )


# CALCULAR RENTABILIDAD EN EUROS

def calcular_rendimiento_eur(cotizacion):

    anterior = float(cotizacion["precio_anterior"])
    actual = float(cotizacion["precio_actual"])

    cambio_anterior = float(
        cotizacion["eur_por_divisa_anterior"]
    )

    cambio_actual = float(
        cotizacion["eur_por_divisa_actual"]
    )

    valores = [
        anterior,
        actual,
        cambio_anterior,
        cambio_actual
    ]

    if not all(
        math.isfinite(valor) and valor > 0
        for valor in valores
    ):
        raise ValueError("Precios o divisas no validos")

    valor_anterior_eur = anterior * cambio_anterior
    valor_actual_eur = actual * cambio_actual

    rendimiento = (
        (valor_actual_eur / valor_anterior_eur) - 1
    ) * 100

    if not math.isfinite(rendimiento):
        raise ValueError("Rendimiento no valido")

    return rendimiento


# ANALIZAR TODAS LAS EMPRESAS

def analizar_impacto(composicion, cotizaciones):

    resultados = []
    sin_datos = []

    sectores = {}
    paises = {}

    peso_total = 0.0
    peso_analizado = 0.0

    for empresa in composicion["empresas"]:

        peso = float(empresa["peso"])

        if not math.isfinite(peso) or peso < 0:
            raise ValueError("Peso incorrecto")

        peso_total += peso

        clave = clave_posicion(empresa)

        try:

            if not all(clave):
                raise ValueError("Identificador incompleto")

            cotizacion = cotizaciones[clave]

            variacion = calcular_rendimiento_eur(
                cotizacion
            )

        except (
            KeyError,
            ValueError,
            TypeError,
            OverflowError,
            ZeroDivisionError
        ):

            sin_datos.append(empresa)
            continue

        # CALCULAR CONTRIBUCIÓN AL ETF

        contribucion = (
            peso * variacion
        ) / 100

        peso_analizado += peso

        resultado = {
            **empresa,
            "variacion_eur": variacion,
            "contribucion_pp": contribucion
        }

        resultados.append(resultado)

        # ANALIZAR SECTORES Y PAÍSES

        sector = empresa["sector"] or "Desconocido"
        pais = empresa["pais"] or "Desconocido"

        sectores[sector] = (
            sectores.get(sector, 0) + contribucion
        )

        paises[pais] = (
            paises.get(pais, 0) + contribucion
        )

    # CALCULAR COBERTURA DEL MERCADO

    cobertura = (
        100 * peso_analizado / peso_total
        if peso_total else 0
    )

    # ORDENAR EMPRESAS SEGÚN SU IMPACTO

    resultados.sort(
        key=lambda empresa: empresa["contribucion_pp"],
        reverse=True
    )

    mayores_subidas = [
        empresa
        for empresa in resultados
        if empresa["contribucion_pp"] > 0
    ][:10]

    mayores_bajadas = [
        empresa
        for empresa in reversed(resultados)
        if empresa["contribucion_pp"] < 0
    ][:10]

    # RESULTADO FINAL

    return {
        "posiciones_analizadas": len(resultados),
        "posiciones_sin_datos": len(sin_datos),

        "peso_analizado": peso_analizado,
        "peso_total": peso_total,
        "cobertura_renta_variable": cobertura,

        "contribucion_parcial_pp": (
            sum(
                empresa["contribucion_pp"]
                for empresa in resultados
            )
            if resultados else None
        ),

        "mayores_subidas": mayores_subidas,
        "mayores_bajadas": mayores_bajadas,

        "impacto_sectores": sectores,
        "impacto_paises": paises,

        "empresas_analizadas": resultados,
        "empresas_sin_datos": sin_datos,

        "fecha_composicion": composicion.get(
            "fecha_composicion"
        ),

        "tipo_analisis": (
            "Contribucion aproximada de posiciones con datos"
        )
    }
