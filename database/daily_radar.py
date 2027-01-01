"""Radar de `!intact`: el primero completo de cada día se guarda y se reutiliza hasta el siguiente."""

import json
import logging
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from database.storage import conectar
from services.report_service import generar_informe_radar


ZONA_HORARIA = ZoneInfo("Europe/Madrid")
# Se aumenta cuando cambia el contenido: un radar de una versión anterior no se reutiliza.
VERSION = 2
TABLA = "CREATE TABLE IF NOT EXISTS radar_diario (fecha TEXT PRIMARY KEY, contenido TEXT NOT NULL)"

logger = logging.getLogger(__name__)


def motivo_para_no_guardar(informe):
    """Por qué un radar no puede quedar como el del día, o None si está completo."""
    radar = informe.get("oportunidades")
    if not radar:
        return "no hay radar"
    if radar["activos_analizados"] < radar["activos_totales"]:
        return "faltan empresas por analizar"
    if radar["destacado"] and not informe.get("analisis_ia"):
        return "falta la lectura de la IA"
    return None


def consultar_radar(fecha):
    """El radar guardado ese día, o None si no lo hay o no se puede usar."""
    try:
        with conectar() as conexion:
            conexion.execute(TABLA)
            fila = conexion.execute("SELECT contenido FROM radar_diario WHERE fecha = ?", (fecha,)).fetchone()
        informe = json.loads(fila[0]) if fila else None
    except (sqlite3.Error, OSError, ValueError) as error:
        logger.warning("No se pudo leer el radar guardado: %s", type(error).__name__)
        return None
    return informe if isinstance(informe, dict) and informe.get("version") == VERSION else None


def guardar_radar(fecha, informe):
    with conectar() as conexion:
        conexion.execute(TABLA)
        conexion.execute(
            "INSERT OR REPLACE INTO radar_diario VALUES (?, ?)",
            (fecha, json.dumps(informe, ensure_ascii=False, allow_nan=False)),
        )


def obtener_radar_diario():
    """Devuelve el radar de hoy. Uno incompleto se muestra con sus avisos, pero no se guarda."""
    hoy = datetime.now(ZONA_HORARIA).date().isoformat()
    if guardado := consultar_radar(hoy):
        logger.info("Recuperando el radar de %s", hoy)
        return guardado

    informe = {**generar_informe_radar(), "version": VERSION}
    if motivo := motivo_para_no_guardar(informe):
        logger.warning("Radar de hoy no almacenado: %s", motivo)
        return informe
    try:
        guardar_radar(hoy, informe)
    except (sqlite3.Error, OSError, ValueError) as error:
        logger.warning("No se pudo guardar el radar de hoy: %s", type(error).__name__)
    return informe
