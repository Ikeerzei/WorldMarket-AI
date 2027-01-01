import sqlite3
import json

from pathlib import Path
from datetime import datetime, timezone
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

            CREATE TABLE IF NOT EXISTS informes (

                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo TEXT NOT NULL,
                fecha TEXT NOT NULL,
                contenido TEXT NOT NULL

            );

        """)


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
