
import json

from datetime import datetime
from zoneinfo import ZoneInfo

from database.storage import conectar
from services.report_service import generar_informe


ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# CREAR TABLA DEL RADAR DIARIO

def inicializar_radar():

    with conectar() as conexion:

        conexion.execute("""

            CREATE TABLE IF NOT EXISTS radar_diario (

                fecha TEXT PRIMARY KEY,

                contenido TEXT NOT NULL

            )

        """)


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

        return json.loads(registro[0])

    return None


# GUARDAR EL INFORME DEL DÍA

def guardar_radar(fecha, informe):

    inicializar_radar()

    contenido = json.dumps(
        informe,
        ensure_ascii=False,
        allow_nan=False
    )

    with conectar() as conexion:

        conexion.execute("""

            INSERT OR IGNORE INTO radar_diario (
                fecha,
                contenido
            )

            VALUES (?, ?)

        """, (fecha, contenido))


# OBTENER ACTIVO INTERESANTE DEL DÍA

def obtener_radar_diario():

    hoy = datetime.now(
        ZONA_HORARIA
    ).date().isoformat()

    # COMPROBAR SI YA EXISTE UN ANÁLISIS

    guardado = consultar_radar(hoy)

    if guardado is not None:

        guardado["desde_cache"] = True

        return guardado

    # GENERAR UN NUEVO ANÁLISIS

    informe = generar_informe(
        incluir_oportunidades=True
    )

    radar = informe.get("oportunidades")

    # NO GUARDAR CONSULTAS FALLIDAS

    if not radar or radar["activos_analizados"] == 0:

        raise RuntimeError(
            "No se ha podido completar el radar diario"
        )

    if (
        radar["destacado"] is None
        and radar["activos_analizados"]
        < radar["activos_totales"]
    ):

        raise RuntimeError(
            "Analisis incompleto del radar"
        )

    if (
        radar["destacado"]
        and not informe.get("analisis_ia")
    ):

        raise RuntimeError(
            "Analisis de IA no disponible"
        )

    # CONSERVAR INFORMACIÓN RELEVANTE

    informe_diario = {

        "fecha_radar": hoy,

        "fecha_generacion": informe["fecha_generacion"],

        "oportunidades": radar,

        "fundamentales": informe.get("fundamentales"),

        "analisis_ia": informe.get("analisis_ia"),

        "evidencias": informe.get("evidencias", []),

        "errores": informe.get("errores", [])

    }

    guardar_radar(hoy, informe_diario)

    resultado = consultar_radar(hoy)

    resultado["desde_cache"] = False

    return resultado
