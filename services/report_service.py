import logging

from analysis.backtesting import ejecutar_backtest
from analysis.predictions import generar_estadisticas
from services.fundamentals_data import obtener_fundamentales
from analysis.opportunities import (
    buscar_oportunidades_con_fundamentales
)
from datetime import datetime
from zoneinfo import ZoneInfo

from services.market_data import (
    obtener_fidelity,
    obtener_msci_world,
    obtener_historial_msci
)

from services.quotes_data import obtener_impacto_empresas

from analysis.trends import analizar_tendencias
from analysis.source_validation import contrastar_noticias

from database.storage import (
    guardar_noticias,
    guardar_historial,
    guardar_informe
)

from ai.ollama_client import analizar_con_ia


ZONA_HORARIA = ZoneInfo("Europe/Madrid")

logger = logging.getLogger(__name__)


# CONTROL DE ERRORES

def ejecutar_servicio(nombre, funcion, errores):

    try:

        return funcion()

    except Exception as error:

        logger.exception("Error en %s", nombre)

        errores.append({
            "servicio": nombre,
            "error": type(error).__name__
        })

        return None


# PREPARAR EVIDENCIAS FINANCIERAS

def preparar_evidencias(
    fidelity,
    mercado,
    tendencias,
    empresas,
    noticias
):

    evidencias = []

    if fidelity:

        evidencias.append({
            "id": "FONDO",
            "tipo": "Valor del fondo publicado por Yahoo",
            "datos": fidelity
        })

    if mercado:

        evidencias.append({
            "id": "MERCADO",
            "tipo": "ETF de referencia, no valor oficial",
            "datos": mercado
        })

    if tendencias:

        evidencias.append({
            "id": "HISTORICO",
            "tipo": "Comportamiento historico del ETF",
            "datos": tendencias
        })

    if empresas:

        evidencias.append({
            "id": "EMPRESAS",
            "tipo": "Analisis parcial de empresas",

            "posiciones_analizadas": (
                empresas["posiciones_analizadas"]
            ),

            "posiciones_sin_datos": (
                empresas["posiciones_sin_datos"]
            ),

            "cobertura_renta_variable": (
                empresas["cobertura_renta_variable"]
            ),

            "contribucion_parcial_pp": (
                empresas["contribucion_parcial_pp"]
            ),

            "periodo": empresas["periodo_analizado"],

            "fecha_composicion": (
                empresas["fecha_composicion"]
            ),

            "mayores_subidas": empresas["mayores_subidas"][:5],

            "mayores_bajadas": empresas["mayores_bajadas"][:5],

            "impacto_sectores": empresas["impacto_sectores"],

            "fuente": empresas["fuente_composicion"],

            "fuentes_cotizaciones": (
                empresas["fuentes_cotizaciones"]
            )
        })

    if noticias:

        prioritarias = noticias["noticias_prioritarias"]

        for i, noticia in enumerate(
            prioritarias[:20],
            start=1
        ):

            evidencias.append({
                "id": f"NOTICIA_{i}",
                "tipo": noticia["tipo_fuente"],
                "titulo": noticia["titulo"],
                "resumen": noticia["resumen"][:400],
                "fecha": noticia["fecha_publicacion"],
                "fuente": noticia["fuente"],
                "enlace": noticia["enlace"],
                "relevancia": noticia["nivel_relevancia"],
                "cobertura": noticia["cobertura_informativa"],
                "veracidad": noticia["veracidad"],

                "publicaciones_relacionadas": [

                    {
                        "titulo": relacionada["titulo"],
                        "fuente": relacionada["fuente"],
                        "enlace": relacionada["enlace"]
                    }

                    for relacionada in noticia[
                        "publicaciones_relacionadas"
                    ][:2]

                ]
            })

    return evidencias


# GENERAR EL INFORME COMPLETO

def generar_informe(incluir_oportunidades=False):

    errores = []

    inicio = datetime.now(ZONA_HORARIA).isoformat()

    # OBTENER VALOR DEL FONDO

    fidelity = ejecutar_servicio(
        "Fidelity",
        obtener_fidelity,
        errores
    )

    # OBTENER EVOLUCIÓN DEL MERCADO

    mercado = ejecutar_servicio(
        "MSCI World ETF",
        obtener_msci_world,
        errores
    )

    # OBTENER HISTORIAL

    historial = ejecutar_servicio(
        "Historial financiero",
        obtener_historial_msci,
        errores
    )

    tendencias = None

    if historial:

        tendencias = ejecutar_servicio(
            "Analisis historico",
            lambda: analizar_tendencias(historial),
            errores
        )

        ejecutar_servicio(
            "Guardar historial",
            lambda: guardar_historial(historial),
            errores
        )

    # ANALIZAR EMPRESAS

    empresas = ejecutar_servicio(
        "Analisis de empresas",
        obtener_impacto_empresas,
        errores
    )

    # INVESTIGAR NOTICIAS

    noticias = ejecutar_servicio(
        "Investigacion financiera",
        lambda: contrastar_noticias(
            dias=7,
            limite=50
        ),
        errores
    )

    if noticias:

        ejecutar_servicio(
            "Guardar noticias",
            lambda: guardar_noticias(
                noticias["noticias_analizadas"]
            ),
            errores
        )

    # ANALIZAR OPORTUNIDADES

    oportunidades = None

    if incluir_oportunidades:

        oportunidades = ejecutar_servicio(
            "Radar de oportunidades",
            buscar_oportunidades_con_fundamentales,
            errores
        )
    # ANALIZAR ESTADÍSTICAS PREDICTIVAS

    estadisticas = None

    if historial:

        estadisticas = ejecutar_servicio(
            "Modelo estadistico",
            lambda: generar_estadisticas(historial),
            errores
        )
    # PREPARAR INFORMACIÓN PARA LA IA

    evidencias = preparar_evidencias(
        fidelity,
        mercado,
        tendencias,
        empresas,
        noticias
    )

    # PREPARAR EVIDENCIAS DEL ACTIVO DESTACADO

    if oportunidades and oportunidades["destacado"]:

        activo = oportunidades["destacado"]

        evidencias.append({
            "id": "RADAR",
            "tipo": "Analisis cuantitativo del activo",
            "datos": {
                clave: valor
                for clave, valor in activo.items()
                if clave != "fundamentales"
            },
            "activos_analizados": (
                oportunidades["activos_analizados"]
            ),
            "activos_totales": (
                oportunidades["activos_totales"]
            ),
            "limitacion": (
                "Seleccion historica provisional. "
                "No demuestra rentabilidad futura."
            )
        })

        # BUSCAR NOTICIAS ESPECÍFICAS DEL ACTIVO

        if noticias:

            nombre = activo["nombre"].casefold()

            relacionadas = []

            for noticia in noticias["noticias_analizadas"]:

                texto = (
                    noticia["titulo"] + " "
                    + noticia["resumen"]
                ).casefold()

                if nombre in texto:

                    relacionadas.append(noticia)

            relacionadas.sort(
                key=lambda noticia: noticia["puntuacion"],
                reverse=True
            )

            for i, noticia in enumerate(
                relacionadas[:5],
                start=1
            ):

                evidencias.append({
                    "id": f"ACTIVO_NOTICIA_{i}",
                    "tipo": "Noticia relacionada con el activo",
                    "activo": activo["nombre"],
                    "titulo": noticia["titulo"],
                    "resumen": noticia["resumen"][:500],
                    "fecha": noticia["fecha_publicacion"],
                    "fuente": noticia["fuente"],
                    "enlace": noticia["enlace"],
                    "veracidad": noticia["veracidad"]
                })

    # ANALIZAR FUNDAMENTALES DEL ACTIVO DESTACADO

    fundamentales = None

    if oportunidades and oportunidades["destacado"]:

        simbolo = oportunidades["destacado"]["simbolo"]

        fundamentales = oportunidades.get(
            "fundamentales_destacado"
        )

        if fundamentales:

            evidencias.append({
                "id": "FUNDAMENTALES_ACTIVO",
                "tipo": "Informacion financiera empresarial",
                "datos": fundamentales
            })
    # AÑADIR EVIDENCIAS ESTADÍSTICAS

    if estadisticas:

        evidencias.append({
            "id": "ESTADISTICA",
            "tipo": "Analisis estadistico historico",
            "datos": estadisticas
        })

    # EVALUAR PRECISIÓN DEL MODELO

    backtest = None

    if historial:

        backtest = ejecutar_servicio(
            "Backtesting estadistico",
            lambda: ejecutar_backtest(historial),
            errores
        )

    if backtest:

        evidencias.append({
            "id": "BACKTEST",
            "tipo": "Evaluacion historica del modelo",
            "datos": backtest
        })

    resultado_ia = None

    # GENERAR CONCLUSIONES

    if evidencias:

        resultado_ia = ejecutar_servicio(
            "Inteligencia artificial",
            lambda: analizar_con_ia(evidencias),
            errores
        )

    # CONSTRUIR EL INFORME

    informe = {
        "inicio_consulta": inicio,

        "fecha_generacion": datetime.now(
            ZONA_HORARIA
        ).isoformat(),

        "fidelity": fidelity,
        "mercado": mercado,
        "tendencias": tendencias,
        "estadisticas": estadisticas,
        "empresas": empresas,
        "oportunidades": oportunidades,
        "fundamentales": fundamentales,
        "backtest": backtest,
        "noticias_recopiladas": (
            noticias["total_recopiladas"]
            if noticias else None
        ),

        "estado_fuentes": (
            noticias["estado_fuentes"]
            if noticias else []
        ),

        "evidencias": evidencias,
        "total_evidencias": len(evidencias),

        "analisis_ia": resultado_ia,
        "errores": errores
    }

    # ALMACENAR EL INFORME

    informe["id_informe"] = ejecutar_servicio(
        "Guardar informe",
        lambda: guardar_informe(
            "intact" if incluir_oportunidades else "act",
            informe
        ),
        errores
    )

    return informe
