
import json
import logging
import math
import re

from time import perf_counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from services.economic_calendar import obtener_calendario_economico
from analysis.backtesting import ejecutar_backtest
from analysis.predictions import generar_estadisticas
from analysis.quant_forecast import evaluar_pronostico_iwda
from services.fundamentals_data import obtener_fundamentales
from analysis.opportunities import buscar_oportunidades_con_fundamentales
from services.calendar_data import (
    cargar_calendario,
    obtener_calendario_msci,
    sesiones_xams,
)

from analysis.news_analysis import (
    analizar_noticia,
    eliminar_duplicados,
    contiene_palabra
)

from analysis.source_validation import (
    contrastar_noticias,
    evaluar_evidencia,
    clasificar_fuente,
    obtener_fecha,
)

from analysis.trends import analizar_tendencias

from services.fidelity_nav import obtener_fidelity

from services.market_data import (
    obtener_msci_world,
    obtener_historial_msci
)

from services.quotes_data import obtener_impacto_empresas

from database.storage import (
    guardar_noticias,
    guardar_historial,
    guardar_informe
)

from ai.ollama_client import analizar_con_ia


# CONFIGURACION GENERAL

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

logger = logging.getLogger(__name__)


# CONFIGURACION DE EVIDENCIAS PARA LA IA

MAX_NOTICIAS_MERCADO = 12
MAX_ANALISIS_MERCADO = 3

MAX_NOTICIAS_ACTIVO = 4
MAX_ANALISIS_ACTIVO = 1


# CONTROL DE ERRORES

def ejecutar_servicio(nombre, funcion, errores):

    inicio_servicio = perf_counter()

    try:
        return funcion()

    except Exception as error:

        logger.exception("Error en %s", nombre)

        errores.append({
            "servicio": nombre,
            "error": type(error).__name__
        })

        return None

    finally:

        duracion = perf_counter() - inicio_servicio

        logger.info(
            "%s completado en %.2f segundos",
            nombre,
            duracion
        )


# DIFERENCIAR ACTUALIDAD Y ANALISIS ESTRATEGICO

def uso_publicacion(noticia):

    categoria = clasificar_fuente(noticia)

    horas = noticia.get("antiguedad_horas")

    if horas is None or horas < 0:
        return "No utilizable"

    if categoria in {
        "Opinion profesional",
        "Analisis institucional"
    }:

        if horas <= 30 * 24:
            return "Contexto estrategico"

        return "No utilizable"

    if categoria in {
        "Publicacion institucional",
        "Medio financiero"
    }:

        if horas <= 7 * 24:
            return "Actualidad financiera"

    return "No utilizable"


# SELECCIONAR LAS MEJORES PUBLICACIONES

def seleccionar_publicaciones(
    noticias,
    max_noticias,
    max_analisis
):

    ordenadas = sorted(
        noticias,
        key=lambda n: n.get("puntuacion", 0),
        reverse=True
    )

    actuales = []
    estrategicas = []
    eventos_vistos = set()

    for noticia in eliminar_duplicados(ordenadas):

        evento_id = noticia.get("evento_id")
        if evento_id and evento_id in eventos_vistos:
            continue
        if evento_id:
            eventos_vistos.add(evento_id)

        uso = uso_publicacion(noticia)

        if uso == "Actualidad financiera":
            actuales.append(noticia)

        elif uso == "Contexto estrategico":
            estrategicas.append(noticia)

    return (
        actuales[:max_noticias]
        + estrategicas[:max_analisis]
    )


# PREPARAR UNA PUBLICACION

def preparar_publicacion(
    noticia,
    identificador,
    activo=None
):

    relacionadas = []
    enlaces_relacionados = set()
    for relacionada in noticia.get("publicaciones_relacionadas", []):
        enlace_relacionado = relacionada.get("enlace")
        if not enlace_relacionado or enlace_relacionado in enlaces_relacionados:
            continue
        enlaces_relacionados.add(enlace_relacionado)
        relacionadas.append({
            "titulo": relacionada.get("titulo"),
            "resumen": (relacionada.get("resumen") or "")[:800],
            "fuente": relacionada.get("fuente"),
            "grupo_fuente": relacionada.get("grupo"),
            "enlace": enlace_relacionado,
            "fecha": relacionada.get("fecha_publicacion"),
            "categoria_fuente": relacionada.get("categoria_fuente"),
            "relacion": "posible_republicacion" if relacionada.get("posible_copia") else "cobertura_relacionada",
            "posible_copia": bool(relacionada.get("posible_copia")),
            "independencia": "no_verificada",
            "confirmacion_independiente": False,
        })
        if len(relacionadas) == 8:
            break

    evidencia = {
        "id": identificador,
        "tipo": noticia.get("tipo_fuente"),
        "titulo": noticia.get("titulo"),
        "afirmacion_original": noticia.get("titulo"),

        "resumen": (
            noticia.get("resumen") or ""
        )[:1500],

        "fecha": noticia.get("fecha_publicacion"),
        "fuente": noticia.get("fuente"),
        "enlace": noticia.get("enlace"),

        "categoria_fuente": clasificar_fuente(noticia),
        "uso_evidencia": uso_publicacion(noticia),

        "relevancia": noticia.get("nivel_relevancia"),
        "categorias": noticia.get("categorias", []),
        "alcance": noticia.get("alcance"),
        "estado_verificacion": noticia.get(
            "estado_verificacion",
            "Una fuente secundaria; sin corroboracion confirmada",
        ),
        "estado_afirmacion": noticia.get("estado_afirmacion", "sin_verificar"),
        "negacion_comunicada": bool(noticia.get("negacion_comunicada", False)),
        "atribucion": noticia.get("fuente"),
        "estado_informativo": noticia.get("estado_informativo", "sin_confirmar"),
        "evento_id": noticia.get("evento_id"),
        "evento_repeticion_lote": noticia.get("evento_repeticion_lote"),
        "mecanismo_economico_posible": noticia.get("mecanismo_economico_posible"),
        "reaccion_mercado_observada": noticia.get("reaccion_mercado_observada"),
        "fecha_evento": noticia.get("fecha_evento"),
        "estado_fecha_evento": noticia.get("estado_fecha_evento"),
        "limitacion_evento": noticia.get("limitacion_evento"),
        "diversidad_fuentes": noticia.get("diversidad_fuentes", "Sin contraste"),

        "antiguedad_horas": noticia.get(
            "antiguedad_horas"
        ),

        "cobertura": noticia.get(
            "cobertura_informativa"
        ),

        "veracidad": noticia.get(
            "veracidad",
            "Pendiente de contrastar"
        ),

        "confirmacion_independiente": False,

        "publicaciones_relacionadas": relacionadas,

        "limitacion": (
            "Solo se dispone de titular y resumen. "
            "Las publicaciones relacionadas no "
            "confirman la veracidad."
        )
    }

    if activo is not None:

        evidencia["activo"] = activo

        evidencia["tipo"] = (
            "Noticia relacionada con el activo"
        )

        evidencia["tipo_fuente_original"] = (
            noticia.get("tipo_fuente")
        )

    return evidencia


# PREPARAR EVIDENCIAS FINANCIERAS

def preparar_evidencias(
    fidelity,
    mercado,
    tendencias,
    empresas,
    noticias,
    *,
    corte=None,
):

    evidencias = []

    if fidelity:

        evidencias.append({
            "id": "FONDO",
            "tipo": "Observación diaria del fondo publicada por Yahoo Finance",
            "datos": fidelity
        })

        evidencias[-1]["tipo"] = fidelity.get("tipo_dato", "Observacion diaria de Fidelity")

    if mercado:

        evidencias.append({
            "id": "MERCADO",
            "tipo": "Observación del ETF de referencia IWDA",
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

            "composicion_desde_cache": (
                empresas.get("composicion_desde_cache")
            ),

            "antiguedad_composicion_dias": (
                empresas.get("antiguedad_composicion_dias")
            ),

            "ultima_descarga_composicion": (
                empresas.get("ultima_descarga_composicion")
            ),

            "aviso_composicion": (
                empresas.get("aviso_composicion")
            ),

            "limitacion": (
                "Los pesos corresponden a la fecha de "
                "composicion del ETF de referencia. "
                "No representan necesariamente los pesos "
                "actuales del fondo Fidelity."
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

        publicaciones = noticias["noticias_prioritarias"]
        if corte is not None:
            publicaciones = [
                noticia for noticia in publicaciones
                if (fecha := obtener_fecha(noticia.get("fecha_publicacion"))) is not None and fecha <= corte
            ]
        seleccionadas = seleccionar_publicaciones(
            publicaciones,
            MAX_NOTICIAS_MERCADO,
            MAX_ANALISIS_MERCADO
        )

        for i, noticia in enumerate(
            seleccionadas,
            start=1
        ):

            evidencias.append(
                preparar_publicacion(
                    noticia,
                    f"NOTICIA_{i}"
                )
            )

    return evidencias


# BUSCAR NOTICIAS ESPECIFICAS DEL ACTIVO

def preparar_noticias_activo(activo, noticias):

    nombre = activo["nombre"]

    simbolo = activo.get("simbolo", "")

    nombre_corto = re.sub(
        r"(?:[, ]+)(?:inc\.?|corp\.?|corporation|ltd\.?|plc|co\.?)$",
        "",
        nombre,
        flags=re.IGNORECASE
    ).strip()

    alias = (
        [nombre, nombre_corto]
        if nombre_corto
        else [nombre]
    )

    relacionadas = []

    todas = noticias["noticias_analizadas"]

    for noticia in todas:

        texto = (
            (noticia.get("titulo") or "")
            + " "
            + (noticia.get("resumen") or "")
        )

        coincide_nombre = any(
            contiene_palabra(texto, a)
            for a in alias
            if a
        )

        coincide_simbolo = bool(
            simbolo and re.search(
                r"(?<!\w)\$"
                + re.escape(simbolo)
                + r"(?!\w)",
                texto,
                flags=re.IGNORECASE
            )
        )

        if not (
            coincide_nombre
            or coincide_simbolo
        ):
            continue

        analizada = analizar_noticia(
            noticia,
            alias_activo=(
                alias
                + ([simbolo] if simbolo else [])
            )
        )

        if analizada["fecha_valida"]:

            relacionadas.append(analizada)

    seleccionadas = seleccionar_publicaciones(
        relacionadas,
        MAX_NOTICIAS_ACTIVO,
        MAX_ANALISIS_ACTIVO
    )

    return [

        preparar_publicacion(
            evaluar_evidencia(noticia, todas),
            f"ACTIVO_NOTICIA_{i}",
            activo=nombre
        )

        for i, noticia in enumerate(
            seleccionadas,
            start=1
        )
    ]


# OPTIMIZAR LAS EVIDENCIAS ENVIADAS A LA IA

def compactar_evidencias_ia(
    evidencias,
    incluir_oportunidades=False
):

    # LIMITES DE NOTICIAS GENERALES

    limites = {

        "Actualidad financiera": (
            4 if incluir_oportunidades else 6
        ),

        "Contexto estrategico": (
            1 if incluir_oportunidades else 2
        )
    }

    utilizados = dict.fromkeys(limites, 0)

    # CAMPOS RELEVANTES DE LAS NOTICIAS

    campos_noticia = (
        "id",
        "tipo",
        "titulo",
        "resumen",
        "fecha",
        "fuente",
        "enlace",
        "categoria_fuente",
        "uso_evidencia",
        "relevancia",
        "categorias",
        "alcance",
        "cobertura",
        "veracidad",
        "confirmacion_independiente",
        "estado_verificacion",
        "estado_afirmacion",
        "negacion_comunicada",
        "afirmacion_original",
        "atribucion",
        "estado_informativo",
        "diversidad_fuentes",
        "publicaciones_relacionadas",
        "evento_id",
        "evento_repeticion_lote",
        "mecanismo_economico_posible",
        "reaccion_mercado_observada",
        "fecha_evento",
        "fecha_evento_verificada",
        "activo"
    )

    # CAMPOS FINANCIEROS DE CADA EMPRESA

    campos_empresa = (
        "nombre",
        "ticker",
        "sector",
        "peso",
        "variacion_eur",
        "contribucion_pp"
    )

    # DATOS GENERALES DEL ANALISIS EMPRESARIAL

    campos_impacto = (
        "id",
        "tipo",
        "posiciones_analizadas",
        "posiciones_sin_datos",
        "cobertura_renta_variable",
        "contribucion_parcial_pp",
        "periodo",
        "fecha_composicion",
        "antiguedad_composicion_dias",
        "aviso_composicion",
        "limitacion",
        "fuente",
        "impacto_sectores"
    )

    # CAMPOS DEL CALENDARIO ECONOMICO

    campos_evento = (
        "id",
        "tipo",
        "nombre",
        "fecha",
        "hora_confirmada",
        "categoria",
        "impacto_potencial",
        "organismo",
        "enlace"
    )

    # ELIMINAR CAMPOS VACIOS SIN PERDER CEROS NI BOOLEANOS

    def seleccionar(datos, campos):

        return {

            k: datos[k]

            for k in campos

            if k in datos

            and datos[k] is not None

            and datos[k] != ""
        }

    # REDUCIR DECIMALES INNECESARIOS

    def resumir_empresa(empresa):

        resultado = seleccionar(
            empresa,
            campos_empresa
        )

        for campo in (
            "peso",
            "variacion_eur",
            "contribucion_pp"
        ):

            valor = resultado.get(campo)

            if (
                isinstance(valor, (int, float))
                and not isinstance(valor, bool)
                and math.isfinite(valor)
            ):

                resultado[campo] = round(valor, 4)

        return resultado

    # CONSTRUIR LA COPIA COMPACTA

    seleccionadas = []

    for evidencia in evidencias:

        identificador = evidencia["id"]

        # LIMITAR NOTICIAS GENERALES

        if identificador.startswith("NOTICIA_"):

            uso = evidencia.get("uso_evidencia")

            if (
                uso not in limites
                or utilizados[uso] >= limites[uso]
            ):

                continue

            utilizados[uso] += 1

        # COMPACTAR PUBLICACIONES

        if identificador.startswith((
            "NOTICIA_",
            "ACTIVO_NOTICIA_"
        )):

            compacta = seleccionar(
                evidencia,
                campos_noticia
            )

        # COMPACTAR ANALISIS EMPRESARIAL

        elif identificador == "EMPRESAS":

            compacta = seleccionar(
                evidencia,
                campos_impacto
            )

            for campo in (
                "mayores_subidas",
                "mayores_bajadas"
            ):

                compacta[campo] = [

                    resumir_empresa(empresa)

                    for empresa in evidencia.get(
                        campo, []
                    )
                ]

        # COMPACTAR CALENDARIO ECONOMICO

        elif identificador.startswith("EVENTO_"):

            compacta = seleccionar(
                evidencia,
                campos_evento
            )

            compacta["limitacion"] = (
                "Evento previsto; resultado no verificado. "
                "Si es hoy y no hay hora confirmada, "
                "podria haber ocurrido."
            )

        # CONSERVAR DATOS FINANCIEROS Y ESTADISTICOS

        else:

            compacta = evidencia.copy()

        seleccionadas.append(compacta)

    # MEDIR EL TAMANO DEL CONTEXTO

    def tamano(datos):

        return len(json.dumps(
            datos,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":")
        ))

    logger.info(
        "CONTEXTO IA | Evidencias: %s/%s | "
        "Caracteres: %s/%s",

        len(seleccionadas),

        len(evidencias),

        tamano(seleccionadas),

        tamano(evidencias)
    )

    logger.info(
        "TAMANO IA | %s",

        [
            (e["id"], tamano(e))

            for e in sorted(
                seleccionadas,
                key=tamano,
                reverse=True
            )
        ]
    )

    return seleccionadas


# GENERAR EL INFORME COMPLETO

def generar_informe(incluir_oportunidades=False):

    errores = []

    corte = datetime.now(timezone.utc)
    inicio = corte.astimezone(ZONA_HORARIA).isoformat()

    # Fijar la sesión XAMS antes de interpretar el ETF, aunque la inferencia cruce el cierre.
    calendario = ejecutar_servicio(
        "Calendario bursatil",
        lambda: obtener_calendario_msci(ahora=corte),
        errores
    )

    # OBTENER VALOR DEL FONDO

    fidelity = ejecutar_servicio(
        "Fidelity",
        lambda: obtener_fidelity(corte=corte),
        errores
    )

    # OBTENER EVOLUCION DEL MERCADO

    mercado = ejecutar_servicio(
        "MSCI World ETF",
        lambda: obtener_msci_world(corte=corte, calendario=calendario),
        errores
    )

    # OBTENER HISTORIAL FINANCIERO

    historial = ejecutar_servicio(
        "Historial financiero",
        lambda: obtener_historial_msci(corte=corte),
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

    # CONSULTAS SIMULTANEAS

    cierres_xams_noticias = {}
    if historial and historial.get("fechas"):
        try:
            calendario_eventos = cargar_calendario("XAMS")
            cierres_xams_noticias = {
                sesion.date().isoformat(): calendario_eventos.session_open_close(sesion)[1].isoformat()
                for sesion in calendario_eventos.sessions_in_range(
                    historial["fechas"][0], historial["fechas"][-1]
                )
            }
        except Exception as error:
            logger.warning("No se pudo preparar el calendario XAMS para noticias: %s", type(error).__name__)

    errores_noticias = []
    errores_calendario = []

    with ThreadPoolExecutor(max_workers=2) as executor:

        consulta_noticias = executor.submit(
            ejecutar_servicio,
            "Investigacion financiera",
            lambda: contrastar_noticias(
                dias=7,
                limite=50,
                corte=corte,
                historial=historial if not incluir_oportunidades else None,
                cierres_xams=cierres_xams_noticias if not incluir_oportunidades else None,
            ),
            errores_noticias
        )

        consulta_calendario = executor.submit(
            ejecutar_servicio,
            "Calendario economico",
            obtener_calendario_economico,
            errores_calendario
        )

        noticias = consulta_noticias.result()

        calendario_economico = (
            consulta_calendario.result()
        )

    errores.extend(errores_noticias)

    errores.extend(errores_calendario)

    # ALMACENAR NOTICIAS

    if noticias:

        ejecutar_servicio(
            "Guardar noticias",
            lambda: guardar_noticias(
                noticias["noticias_analizadas"]
            ),
            errores
        )

    # RADAR DE OPORTUNIDADES

    oportunidades = None

    if incluir_oportunidades:

        oportunidades = ejecutar_servicio(
            "Radar de oportunidades",
            buscar_oportunidades_con_fundamentales,
            errores
        )

    # ESTADISTICAS PREDICTIVAS

    estadisticas = None
    pronostico_cuantitativo = None

    if historial:

        estadisticas = ejecutar_servicio(
            "Modelo estadistico",
            lambda: generar_estadisticas(historial),
            errores
        )

        if not incluir_oportunidades:
            def calcular_pronostico_cuantitativo():
                fechas = historial.get("fechas") or []
                sesiones_esperadas = None
                if fechas:
                    calendario_xams = cargar_calendario("XAMS")
                    sesiones_esperadas = [
                        sesion.date().isoformat()
                        for sesion in sesiones_xams(calendario_xams, fechas[0], fechas[-1])
                    ]
                return evaluar_pronostico_iwda(historial, sesiones_esperadas=sesiones_esperadas)

            pronostico_cuantitativo = ejecutar_servicio(
                "Motor predictivo cuantitativo",
                calcular_pronostico_cuantitativo,
                errores,
            )

    # PREPARAR EVIDENCIAS

    evidencias = preparar_evidencias(
        fidelity,
        mercado,
        tendencias,
        empresas,
        noticias,
        corte=None if incluir_oportunidades else corte,
    )

    # EVIDENCIAS DEL ACTIVO DESTACADO

    fundamentales = None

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

        # NOTICIAS DEL ACTIVO

        if noticias:

            relacionadas = ejecutar_servicio(
                "Noticias del activo",
                lambda: preparar_noticias_activo(
                    activo,
                    noticias
                ),
                errores
            )

            evidencias.extend(relacionadas or [])

        # DATOS FUNDAMENTALES

        fundamentales = oportunidades.get(
            "fundamentales_destacado"
        )

        if fundamentales:

            evidencias.append({
                "id": "FUNDAMENTALES_ACTIVO",
                "tipo": "Informacion financiera empresarial",
                "datos": fundamentales
            })

    # EVIDENCIAS ESTADISTICAS

    if estadisticas:

        evidencias.append({
            "id": "ESTADISTICA",
            "tipo": "Analisis estadistico historico",
            "datos": estadisticas
        })

    if pronostico_cuantitativo:
        evidencias.append({
            "id": "PREDICCION",
            "tipo": "Evaluacion cuantitativa fuera de muestra de IWDA",
            "datos": pronostico_cuantitativo,
        })

    # BACKTESTING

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

    # ACONTECIMIENTOS ECONOMICOS

    if calendario_economico:

        for i, evento in enumerate(
            calendario_economico.get("eventos", []),
            start=1
        ):

            evidencias.append({
                "id": f"EVENTO_{i}",
                "tipo": "Acontecimiento economico previsto",
                "nombre": evento["nombre"],
                "fecha": evento["fecha"],

                "hora_confirmada": evento.get(
                    "hora_confirmada", True
                ),

                "categoria": evento["categoria"],
                "impacto_potencial": evento["impacto"],
                "organismo": evento["organismo"],
                "enlace": evento["fuente"],

                "limitacion": (
                    "Fecha prevista sujeta a cambios. "
                    "El resultado del acontecimiento "
                    "todavia no se conoce. "
                    "No implica una direccion futura "
                    "del mercado. Si no hay hora "
                    "confirmada y es hoy, podria "
                    "haber ocurrido."
                )
            })

    # GENERAR CONCLUSIONES CON LA IA

    resultado_ia = None

    if evidencias:

        resultado_ia = ejecutar_servicio(
            "Inteligencia artificial",

            lambda: analizar_con_ia(
                compactar_evidencias_ia(
                    evidencias,
                    incluir_oportunidades
                ),
                incluir_oportunidades=incluir_oportunidades,
            ),

            errores
        )

    # CONSTRUIR INFORME

    informe = {
        "inicio_consulta": inicio,
        "corte": corte.isoformat(),

        "fecha_generacion": datetime.now(
            ZONA_HORARIA
        ).isoformat(),

        "fidelity": fidelity,
        "mercado": mercado,
        "calendario": {
            clave: valor for clave, valor in calendario.items() if clave != "sesiones_programadas"
        } if calendario is not None else None,
        "calendario_economico": calendario_economico,
        "tendencias": tendencias,
        "estadisticas": estadisticas,
        "pronostico_cuantitativo": pronostico_cuantitativo,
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
