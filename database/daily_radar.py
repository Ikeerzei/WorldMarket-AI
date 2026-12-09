
import json
import logging

from datetime import datetime
from zoneinfo import ZoneInfo

from database.storage import conectar
from services.report_service import generar_informe


# CONFIGURACIÓN GENERAL

ZONA_HORARIA = ZoneInfo("Europe/Madrid")

logger = logging.getLogger(__name__)


# CREAR TABLA DEL RADAR DIARIO

def inicializar_radar():

    with conectar() as conexion:

        conexion.execute("""

            CREATE TABLE IF NOT EXISTS radar_diario (

                fecha TEXT PRIMARY KEY,

                contenido TEXT NOT NULL

            )

        """)


# INTERPRETAR EL INFORME ALMACENADO

def interpretar_contenido(contenido):

    try:

        resultado = json.loads(contenido)

        if isinstance(resultado, dict):

            return resultado

    except (ValueError, TypeError):

        logger.warning(
            "Informe diario almacenado no valido"
        )

    return None


# CONSULTAR EL INFORME GUARDADO

def consultar_radar(fecha):

    inicializar_radar()

    with conectar() as conexion:

        registro = conexion.execute(

            "SELECT contenido FROM radar_diario "
            "WHERE fecha = ?",

            (fecha,)

        ).fetchone()

    if registro:

        return interpretar_contenido(
            registro[0]
        )

    return None


# VALIDAR LA CALIDAD DEL INFORME

def comprobar_informe_diario(informe, fecha):

    if not isinstance(informe, dict):

        return "Informe no disponible"

    if informe.get("fecha_radar") != fecha:

        return "Fecha del radar incorrecta"

    try:

        generacion = datetime.fromisoformat(
            informe["fecha_generacion"]
        )

        if generacion.tzinfo is None:

            return "Fecha de generacion sin zona horaria"

    except (ValueError, TypeError, KeyError):

        return "Fecha de generacion incorrecta"

    radar = informe.get("oportunidades")

    if not isinstance(radar, dict):

        return "Radar financiero no disponible"

    analizados = radar.get("activos_analizados", 0)

    totales = radar.get("activos_totales", 0)

    if (
        type(analizados) is not int
        or type(totales) is not int
        or not 0 < analizados <= totales
    ):

        return "Cobertura del radar no valida"

    # NO GUARDAR SELECCIONES INCOMPLETAS

    if analizados < totales:

        return "No se han analizado todos los activos"

    if radar.get("errores"):

        return "Existen errores en el radar cuantitativo"

    if radar.get("evaluaciones_pendientes"):

        return "Evaluacion fundamental incompleta"

    if "destacado" not in radar:

        return "Resultado del radar no disponible"

    activo = radar["destacado"]

    # AUSENCIA LEGÍTIMA DE OPORTUNIDADES

    if activo is None:

        return None

    if not isinstance(activo, dict):

        return "Activo destacado no valido"

    if not activo.get("nombre") or not activo.get("simbolo"):

        return "Identidad del activo no confirmada"

    # COMPROBAR FUNDAMENTALES

    fundamentales = (

        informe.get("fundamentales")

        or activo.get("fundamentales")
    )

    if not isinstance(fundamentales, dict):

        return "Fundamentales no disponibles"

    if not fundamentales.get("metricas"):

        return "Metricas financieras no disponibles"

    # COMPROBAR LA RESPUESTA DE LA IA

    ia = informe.get("analisis_ia")

    if not isinstance(ia, dict):

        return "Analisis de IA no disponible"

    entrada = ia.get("entrada_activo")

    if not isinstance(entrada, dict):

        return "Valoracion de entrada no disponible"

    valoracion = entrada.get("valoracion")

    confianza = entrada.get("confianza")

    if not isinstance(valoracion, str) or not valoracion.strip():

        return "Valoracion de entrada incorrecta"

    if confianza not in {

        "Alta",

        "Media",

        "Baja",

        "Insuficiente"
    }:

        return "Nivel de confianza incorrecto"

    # VALIDAR REFERENCIAS

    referencias = entrada.get("fuentes")

    if not isinstance(referencias, list):

        return "Referencias de IA incorrectas"

    if not all(
        isinstance(referencia, str)
        for referencia in referencias
    ):

        return "Identificadores de fuentes incorrectos"

    evidencias = {

        evidencia["id"]

        for evidencia in informe.get("evidencias", [])

        if isinstance(evidencia, dict)

        and isinstance(evidencia.get("id"), str)
    }

    if any(

        referencia not in evidencias

        for referencia in referencias
    ):

        return "La IA ha citado evidencias inexistentes"

    # COMPROBAR VALORACIONES CONCLUYENTES

    if (

        confianza in ("Alta", "Media")

        and valoracion != "Evidencia insuficiente"
    ):

        fuentes_activo = [

            referencia

            for referencia in referencias

            if referencia in {

                "RADAR",

                "FUNDAMENTALES_ACTIVO"

            }

            or referencia.startswith(
                "ACTIVO_NOTICIA_"
            )
        ]

        if not fuentes_activo:

            return "Valoracion sin evidencias del activo"

    # INFORME VÁLIDO

    return None


# GUARDAR EL INFORME DEL DÍA

def guardar_radar(
    fecha,
    informe,
    reemplazar_invalido=False
):

    inicializar_radar()

    contenido = json.dumps(

        informe,

        ensure_ascii=False,

        allow_nan=False
    )

    with conectar() as conexion:

        if reemplazar_invalido:

            error = comprobar_informe_diario(
                informe,
                fecha
            )

            if error:

                raise RuntimeError(error)

            # EVITAR ESCRITURAS SIMULTÁNEAS

            conexion.execute("BEGIN IMMEDIATE")

            registro = conexion.execute(

                "SELECT contenido FROM radar_diario "
                "WHERE fecha = ?",

                (fecha,)

            ).fetchone()

            if registro:

                existente = interpretar_contenido(
                    registro[0]
                )

                error_existente = comprobar_informe_diario(
                    existente,
                    fecha
                )

                if error_existente is None:

                    # CONSERVAR EL PRIMER INFORME VÁLIDO

                    return False

                # REEMPLAZAR ÚNICAMENTE INFORMES INVÁLIDOS

                conexion.execute(

                    "UPDATE radar_diario "
                    "SET contenido = ? WHERE fecha = ?",

                    (contenido, fecha)
                )

                return True

        cursor = conexion.execute("""

            INSERT OR IGNORE INTO radar_diario (

                fecha,

                contenido

            )

            VALUES (?, ?)

        """, (fecha, contenido))

        return cursor.rowcount == 1


# OBTENER ACTIVO INTERESANTE DEL DÍA

def obtener_radar_diario():

    hoy = datetime.now(
        ZONA_HORARIA
    ).date().isoformat()

    # COMPROBAR SI YA EXISTE UN ANÁLISIS

    guardado = consultar_radar(hoy)

    if guardado is not None:

        error = comprobar_informe_diario(
            guardado,
            hoy
        )

        if error is None:

            logger.info(
                "Recuperando radar diario de %s",
                hoy
            )

            guardado["desde_cache"] = True

            return guardado

        logger.warning(

            "Radar almacenado no valido: %s",

            error
        )

    # GENERAR UN NUEVO ANÁLISIS

    informe = generar_informe(

        incluir_oportunidades=True
    )

    # CONSERVAR INFORMACIÓN RELEVANTE

    informe_diario = {

        "fecha_radar": hoy,

        "fecha_generacion": informe["fecha_generacion"],

        "oportunidades": informe.get("oportunidades"),

        "fundamentales": informe.get("fundamentales"),

        "analisis_ia": informe.get("analisis_ia"),

        "evidencias": informe.get("evidencias", []),

        "errores": informe.get("errores", [])
    }

    # NO ALMACENAR ANÁLISIS FALLIDOS

    error = comprobar_informe_diario(

        informe_diario,

        hoy
    )

    if error:

        logger.warning(

            "Radar diario no almacenado: %s",

            error
        )

        raise RuntimeError(error)

    # GUARDAR EL PRIMER INFORME VÁLIDO

    nuevo = guardar_radar(

        hoy,

        informe_diario,

        reemplazar_invalido=True
    )

    resultado = consultar_radar(hoy)

    error = comprobar_informe_diario(

        resultado,

        hoy
    )

    if error:

        raise RuntimeError(

            "No se pudo recuperar el radar diario: "

            + error
        )

    resultado["desde_cache"] = not nuevo

    logger.info(

        "Radar diario disponible: %s",

        hoy
    )

    return resultado
