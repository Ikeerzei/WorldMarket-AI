import logging
import re

from time import perf_counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from ai.market_analysis import analizar_mercado
from ai.radar_analysis import valorar_activo
from analysis.market_insights import hechos_en_palabras, proximos_eventos, publicaciones_aptas
from analysis.news_analysis import analizar_noticia, contiene_palabra, eliminar_duplicados
from analysis.opportunities import buscar_oportunidades
from analysis.quant_forecast import estimar_movimiento_normal
from analysis.source_validation import clasificar_fuente, contrastar_noticias, evaluar_evidencia, obtener_fecha
from analysis.trends import analizar_tendencias
from database.storage import guardar_informe, guardar_noticias
from services.economic_calendar import obtener_calendario_economico
from services.fidelity_nav import obtener_fidelity
from services.market_data import obtener_historial_msci
from services.quotes_data import obtener_impacto_empresas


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
        if noticia.get("formato_menor"):
            continue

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
        "categorias_titular": noticia.get("categorias_titular", []),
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


# PREPARAR LAS NOTICIAS DEL MERCADO

def preparar_evidencias(noticias, *, corte=None):
    """Las publicaciones que puede usar el informe, ninguna posterior a su corte."""
    if not noticias:
        return []
    publicaciones = [
        noticia for noticia in noticias["noticias_prioritarias"]
        if corte is None
        or ((fecha := obtener_fecha(noticia.get("fecha_publicacion"))) is not None and fecha <= corte)
    ]
    seleccionadas = seleccionar_publicaciones(publicaciones, MAX_NOTICIAS_MERCADO, MAX_ANALISIS_MERCADO)
    return [preparar_publicacion(noticia, f"NOTICIA_{i}") for i, noticia in enumerate(seleccionadas, start=1)]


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


# CITAS ECONOMICAS

def preparar_eventos(calendario_economico):
    return [
        {
            "id": f"EVENTO_{i}",
            "tipo": "Acontecimiento economico previsto",
            "nombre": evento["nombre"],
            "fecha": evento["fecha"],
            "hora_confirmada": evento.get("hora_confirmada", True),
            "impacto_potencial": evento["impacto"],
            "organismo": evento["organismo"],
            "enlace": evento["fuente"],
        }
        for i, evento in enumerate((calendario_economico or {}).get("eventos", []), start=1)
    ]


# GENERAR LOS INFORMES

def _consultar_noticias(corte, errores):
    """Noticias de la semana, contrastadas entre sí y guardadas."""
    noticias = ejecutar_servicio(
        "Investigacion financiera", lambda: contrastar_noticias(dias=7, limite=50, corte=corte), errores,
    )
    if noticias:
        ejecutar_servicio("Guardar noticias", lambda: guardar_noticias(noticias["noticias_analizadas"]), errores)
    return noticias


def _cerrar(tipo, informe, corte, noticias, errores):
    """Añade lo común a ambos informes y lo guarda."""
    informe = {
        "corte": corte.isoformat(),
        "fecha_generacion": datetime.now(ZONA_HORARIA).isoformat(),
        **informe,
        "estado_fuentes": noticias["estado_fuentes"] if noticias else [],
        "errores": errores,
    }
    informe["id_informe"] = ejecutar_servicio("Guardar informe", lambda: guardar_informe(tipo, informe), errores)
    return informe


def generar_informe_mercado():
    """Los datos de `!act`. Si un servicio falla, el informe sigue y el fallo queda en `errores`."""
    errores = []
    corte = datetime.now(timezone.utc)

    fidelity = ejecutar_servicio("Fidelity", lambda: obtener_fidelity(corte), errores)
    historial = ejecutar_servicio("Historial financiero", lambda: obtener_historial_msci(corte), errores)
    tendencias = movimiento_normal = None
    if historial:
        tendencias = ejecutar_servicio("Analisis historico", lambda: analizar_tendencias(historial), errores)
        movimiento_normal = ejecutar_servicio("Movimiento normal", lambda: estimar_movimiento_normal(historial), errores)
    empresas = ejecutar_servicio("Analisis de empresas", lambda: obtener_impacto_empresas(corte), errores)

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        consulta_noticias = ejecutor.submit(_consultar_noticias, corte, errores)
        consulta_calendario = ejecutor.submit(
            ejecutar_servicio, "Calendario economico", obtener_calendario_economico, errores,
        )
        noticias, calendario_economico = consulta_noticias.result(), consulta_calendario.result()

    evidencias = preparar_evidencias(noticias, corte=corte) + preparar_eventos(calendario_economico)
    hechos = hechos_en_palabras({"tendencias": tendencias}, proximos_eventos(evidencias, corte))
    publicaciones = publicaciones_aptas(evidencias, corte)
    analisis = ejecutar_servicio(
        "Inteligencia artificial", lambda: analizar_mercado(publicaciones, hechos), errores,
    ) if publicaciones or hechos else None

    return _cerrar("act", {
        "fidelity": fidelity,
        "tendencias": tendencias,
        "movimiento_normal": movimiento_normal,
        "empresas": empresas,
        "calendario_economico": calendario_economico,
        "evidencias": evidencias,
        "analisis_ia": analisis,
    }, corte, noticias, errores)


def generar_informe_radar():
    """Los datos de `!intact`: la empresa que destaca hoy, sus cuentas, sus noticias y la lectura de la IA."""
    errores = []
    corte = datetime.now(timezone.utc)

    oportunidades = ejecutar_servicio("Radar de oportunidades", lambda: buscar_oportunidades(corte), errores)
    destacado = (oportunidades or {}).get("destacado")
    noticias, evidencias, analisis = None, [], None
    if destacado:
        noticias = _consultar_noticias(corte, errores)
        evidencias = [
            {"id": "RADAR", "tipo": "Comportamiento en bolsa", "datos": {
                clave: valor for clave, valor in destacado.items() if clave != "fundamentales"
            }},
            {"id": "FUNDAMENTALES_ACTIVO", "tipo": "Cuentas de la empresa", "datos": destacado["fundamentales"]},
        ]
        if noticias:
            evidencias += ejecutar_servicio(
                "Noticias del activo", lambda: preparar_noticias_activo(destacado, noticias), errores,
            ) or []
        analisis = ejecutar_servicio(
            "Inteligencia artificial",
            lambda: valorar_activo(destacado, destacado["fundamentales"], evidencias), errores,
        )

    return _cerrar("intact", {
        "oportunidades": oportunidades,
        "fundamentales": destacado["fundamentales"] if destacado else None,
        "evidencias": evidencias,
        "analisis_ia": analisis,
    }, corte, noticias, errores)
