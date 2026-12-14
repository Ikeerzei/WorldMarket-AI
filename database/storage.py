
import sqlite3
import json
import math

from pathlib import Path
from datetime import date, datetime, timezone
from contextlib import contextmanager


# CONFIGURACIÓN DE LA BASE DE DATOS

RUTA_PROYECTO = Path(__file__).resolve().parents[1]
CARPETA_DATOS = RUTA_PROYECTO / "data"

RUTA_DB = CARPETA_DATOS / "worldmarket.db"


# FECHA Y HORA ACTUAL

def fecha_actual():

    return datetime.now(timezone.utc).isoformat()


# CONECTAR CON LA BASE DE DATOS

@contextmanager
def conectar():

    CARPETA_DATOS.mkdir(
        parents=True,
        exist_ok=True
    )

    conexion = sqlite3.connect(
        RUTA_DB,
        timeout=30
    )

    try:

        with conexion:
            yield conexion

    finally:

        conexion.close()


# CREAR LAS TABLAS

def inicializar_bd():

    with conectar() as conexion:

        conexion.executescript("""

            CREATE TABLE IF NOT EXISTS noticias (

                enlace TEXT PRIMARY KEY,
                titulo TEXT NOT NULL,
                resumen TEXT,
                fuente TEXT NOT NULL,
                tipo_fuente TEXT,
                fecha_publicacion TEXT,
                primera_consulta TEXT,
                ultima_consulta TEXT

            );

            CREATE TABLE IF NOT EXISTS precios_historicos (

                ticker TEXT NOT NULL,
                fecha TEXT NOT NULL,
                precio_ajustado REAL NOT NULL,
                divisa TEXT NOT NULL,
                fuente TEXT NOT NULL,
                fecha_consulta TEXT NOT NULL,

                PRIMARY KEY (ticker, fecha)

            );

            CREATE TABLE IF NOT EXISTS informes (

                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL,
                fecha TEXT NOT NULL,
                contenido TEXT NOT NULL

            );

            CREATE TABLE IF NOT EXISTS fidelity_nav (

                isin TEXT NOT NULL,
                fecha_referencia TEXT NOT NULL,
                proveedor TEXT NOT NULL,
                ultimo_valor REAL NOT NULL,
                divisa TEXT NOT NULL,
                fecha_consulta TEXT NOT NULL,
                contenido TEXT NOT NULL,

                PRIMARY KEY (isin, fecha_referencia, proveedor)

            );

        """)


# GUARDAR SOLO OBSERVACIONES DE FIDELITY CON IDENTIDAD CONFIRMADA

def guardar_fidelity_nav(datos):

    precio = datos.get("ultimo_valor")
    try:
        fecha_referencia = date.fromisoformat(datos.get("fecha_referencia", ""))
    except (TypeError, ValueError):
        fecha_referencia = None

    if (
        datos.get("isin_esperado") != "IE00BYX5NX33"
        or datos.get("identificador_contrastado") is not True
        or datos.get("divisa") != "EUR"
        or datos.get("estado_dato") != "actual"
        or datos.get("alerta_anomalia") is True
        or isinstance(precio, bool)
        or not isinstance(precio, (int, float))
        or not math.isfinite(precio)
        or precio <= 0
        or fecha_referencia is None
        or not isinstance(datos.get("proveedor"), str)
        or not datos["proveedor"].strip()
        or not isinstance(datos.get("fecha_consulta"), str)
    ):
        raise ValueError("El NAV de Fidelity no cumple los criterios de persistencia")

    contenido = json.dumps(datos, ensure_ascii=False, allow_nan=False)

    inicializar_bd()

    with conectar() as conexion:

        conexion.execute(
            """
            INSERT INTO fidelity_nav (
                isin, fecha_referencia, proveedor, ultimo_valor,
                divisa, fecha_consulta, contenido
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(isin, fecha_referencia, proveedor) DO UPDATE SET
                ultimo_valor = excluded.ultimo_valor,
                divisa = excluded.divisa,
                fecha_consulta = excluded.fecha_consulta,
                contenido = excluded.contenido
            WHERE excluded.fecha_consulta > fidelity_nav.fecha_consulta
            """,
            (
                datos["isin_esperado"],
                datos["fecha_referencia"],
                datos["proveedor"],
                datos["ultimo_valor"],
                datos["divisa"],
                datos["fecha_consulta"],
                contenido,
            ),
        )


def obtener_ultimo_fidelity_nav(isin="IE00BYX5NX33"):

    inicializar_bd()

    with conectar() as conexion:

        registro = conexion.execute(
            """
            SELECT contenido FROM fidelity_nav
            WHERE isin = ?
            ORDER BY fecha_referencia DESC, fecha_consulta DESC
            LIMIT 1
            """,
            (isin,),
        ).fetchone()

    return json.loads(registro[0]) if registro else None


# CONSULTAR EL HISTÓRICO DE NAV DE FIDELITY

def obtener_historial_fidelity_nav(
    isin="IE00BYX5NX33",
    fecha_desde=None
):

    if isin != "IE00BYX5NX33":
        raise ValueError("ISIN no permitido para el histórico de Fidelity")

    if fecha_desde is not None:
        try:
            fecha_desde = date.fromisoformat(fecha_desde).isoformat()
        except (TypeError, ValueError):
            raise ValueError("La fecha inicial del histórico no es válida") from None

    inicializar_bd()

    consulta = """
        SELECT contenido
        FROM fidelity_nav
        WHERE isin = ?
    """

    parametros = [isin]

    if fecha_desde is not None:
        consulta += " AND fecha_referencia >= ?"
        parametros.append(fecha_desde)

    consulta += """
        ORDER BY fecha_referencia ASC, fecha_consulta ASC
    """

    with conectar() as conexion:

        registros = conexion.execute(
            consulta,
            parametros
        ).fetchall()

    historial = []

    for registro in registros:

        try:
            dato = json.loads(registro[0])

            precio = dato.get("ultimo_valor")

            if (
                dato.get("isin_esperado") != isin
                or dato.get("divisa") != "EUR"
                or dato.get("identificador_contrastado") is not True
                or dato.get("estado_dato") != "actual"
                or dato.get("alerta_anomalia") is True
                or isinstance(precio, bool)
                or not isinstance(precio, (int, float))
                or not math.isfinite(precio)
                or precio <= 0
            ):
                continue

            date.fromisoformat(dato["fecha_referencia"])

            historial.append(dato)

        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            continue

    return historial


# GUARDAR NOTICIAS

def guardar_noticias(noticias):

    inicializar_bd()

    ahora = fecha_actual()

    registros = [

        (
            noticia["enlace"],
            noticia["titulo"],
            noticia["resumen"],
            noticia["fuente"],
            noticia["tipo_fuente"],
            noticia["fecha_publicacion"],
            ahora,
            ahora
        )

        for noticia in noticias

    ]

    with conectar() as conexion:

        conexion.executemany("""

            INSERT INTO noticias VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?
            )

            ON CONFLICT(enlace) DO UPDATE SET

                titulo = excluded.titulo,
                resumen = excluded.resumen,
                ultima_consulta = excluded.ultima_consulta

        """, registros)


# GUARDAR PRECIOS HISTÓRICOS

def guardar_historial(datos):

    inicializar_bd()

    ahora = fecha_actual()

    registros = [

        (
            datos["ticker"],
            fecha,
            precio,
            datos["divisa"],
            datos["fuente"],
            ahora
        )

        for fecha, precio in zip(
            datos["fechas"],
            datos["precios"],
            strict=True
        )

    ]

    with conectar() as conexion:

        conexion.executemany("""

            INSERT INTO precios_historicos VALUES (
                ?, ?, ?, ?, ?, ?
            )

            ON CONFLICT(ticker, fecha) DO UPDATE SET

                precio_ajustado = excluded.precio_ajustado,
                fuente = excluded.fuente,
                fecha_consulta = excluded.fecha_consulta

        """, registros)


# GUARDAR INFORMES Y ANÁLISIS

def guardar_informe(tipo, datos):

    inicializar_bd()

    contenido = json.dumps(
        datos,
        ensure_ascii=False,
        allow_nan=False
    )

    with conectar() as conexion:

        cursor = conexion.execute("""

            INSERT INTO informes (
                tipo,
                fecha,
                contenido
            )

            VALUES (?, ?, ?)

        """, (
            tipo,
            fecha_actual(),
            contenido
        ))

        return cursor.lastrowid


# CONSULTAR ESTADÍSTICAS DE LA BASE DE DATOS

def obtener_estadisticas():

    inicializar_bd()

    with conectar() as conexion:

        noticias = conexion.execute(
            "SELECT COUNT(*) FROM noticias"
        ).fetchone()[0]

        precios = conexion.execute(
            "SELECT COUNT(*) FROM precios_historicos"
        ).fetchone()[0]

        informes = conexion.execute(
            "SELECT COUNT(*) FROM informes"
        ).fetchone()[0]

    return {
        "noticias": noticias,
        "precios_historicos": precios,
        "informes": informes
    }
