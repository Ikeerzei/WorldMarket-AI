"""Último informe enviado con cada comando, para seguir actualizándolo tras reiniciar el bot."""

import json

from database.storage import conectar


def _crear_tabla(conexion):
    conexion.execute(
        "CREATE TABLE IF NOT EXISTS informes_en_vivo (comando TEXT PRIMARY KEY, contenido TEXT NOT NULL)"
    )


def guardar_informe_en_vivo(comando, informe):
    with conectar() as conexion:
        _crear_tabla(conexion)
        conexion.execute(
            "INSERT OR REPLACE INTO informes_en_vivo VALUES (?, ?)",
            (comando, json.dumps(informe, ensure_ascii=False)),
        )


def borrar_informe_en_vivo(comando):
    with conectar() as conexion:
        _crear_tabla(conexion)
        conexion.execute("DELETE FROM informes_en_vivo WHERE comando = ?", (comando,))


def leer_informes_en_vivo():
    with conectar() as conexion:
        _crear_tabla(conexion)
        filas = conexion.execute("SELECT comando, contenido FROM informes_en_vivo").fetchall()
    return {comando: json.loads(contenido) for comando, contenido in filas}
