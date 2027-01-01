"""Última respuesta correcta de cada proveedor.

Evita repetir consultas que tienen un límite diario y permite seguir con el último dato bueno si
un proveedor falla. Cada dato lleva su fecha: quien lo usa decide si todavía sirve.
"""

import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone

from database.storage import conectar


ESPERA = timedelta(hours=3)  # Entre consultas, cuando el proveedor aún no tiene el dato esperado.
REINTENTO = timedelta(minutes=15)  # Tras un fallo, que puede ser pasajero.
TABLA = """
    CREATE TABLE IF NOT EXISTS respuestas (
        clave TEXT PRIMARY KEY,
        contenido TEXT NOT NULL,
        consultada TEXT NOT NULL,
        repetir TEXT NOT NULL
    )
"""

logger = logging.getLogger(__name__)


class RespuestaInservible(ValueError):
    """El proveedor ha contestado, pero sin un dato útil: la consulta ya ha gastado cupo."""


def _leer(clave):
    try:
        with conectar() as conexion:
            conexion.execute(TABLA)
            fila = conexion.execute(
                "SELECT contenido, consultada, repetir FROM respuestas WHERE clave = ?", (clave,)
            ).fetchone()
        return (json.loads(fila[0]), *map(datetime.fromisoformat, fila[1:])) if fila else None
    except (sqlite3.Error, OSError, ValueError) as error:
        logger.warning("No se pudo leer la última respuesta de %s: %s", clave, type(error).__name__)
        return None


def _guardar(clave, datos, consultada, repetir):
    """Sin esta copia el informe sale igual: un fallo al guardar no puede detenerlo."""
    try:
        with conectar() as conexion:
            conexion.execute(TABLA)
            conexion.execute(
                "INSERT OR REPLACE INTO respuestas VALUES (?, ?, ?, ?)",
                (clave, json.dumps(datos, ensure_ascii=False), consultada.isoformat(), repetir.isoformat()),
            )
    except (sqlite3.Error, OSError) as error:
        logger.warning("No se pudo guardar la respuesta de %s: %s", clave, type(error).__name__)


def ultima_respuesta(clave):
    """Los últimos datos correctos de un proveedor y cuándo se obtuvieron, sin consultarlo."""
    guardada = _leer(clave)
    return guardada[:2] if guardada and guardada[0] is not None else None


def con_respaldo(clave, consultar, *, fecha, esperada, ahora=None, espera=ESPERA):
    """Devuelve los datos de un proveedor y cuándo se obtuvieron.

    `consultar` los pide y comprueba; si no sirven, lanza un error. `fecha` da la del dato más
    reciente y `esperada` es la última que ya puede existir: mientras se tenga, o si se ha
    preguntado hace poco, no se repite la consulta. Si esta falla o trae datos más viejos que los
    guardados, se siguen usando los guardados. Un fallo de conexión se reintenta pronto; una
    respuesta inservible, no, aunque no haya nada guardado.
    """
    ahora = ahora or datetime.now(timezone.utc)
    guardada = _leer(clave)
    if guardada:
        datos, consultada, repetir = guardada
        # El límite superior evita quedarse esperando si el reloj del ordenador estuvo adelantado.
        en_espera = ahora < repetir <= ahora + espera
        if datos is None:
            if en_espera:
                raise ValueError(f"El proveedor no dio un dato útil. Se repetirá desde el {repetir:%d/%m a las %H:%M} (UTC)")
            guardada = None
        elif en_espera or fecha(datos) >= esperada:
            return datos, consultada
    try:
        # Pasar por JSON da la misma forma a los datos recién consultados y a los guardados.
        nuevos = json.loads(json.dumps(consultar(), allow_nan=False))
    except Exception as error:
        inservible = isinstance(error, RespuestaInservible)
        if not guardada:
            if inservible:
                _guardar(clave, None, ahora, ahora + espera)
            raise
        # Los ValueError son motivos nuestros; otros errores pueden llevar texto externo.
        motivo = error if isinstance(error, ValueError) else type(error).__name__
        logger.warning("Se usan los últimos datos de %s, del %s: %s", clave, f"{consultada:%d/%m/%Y %H:%M}", motivo)
        repetir = ahora + (espera if inservible else REINTENTO)
    else:
        repetir = ahora + espera
        if not guardada or fecha(nuevos) >= fecha(datos):
            datos, consultada = nuevos, ahora
        else:
            logger.warning("%s ha devuelto datos más antiguos que los guardados: se descartan", clave)
    _guardar(clave, datos, consultada, repetir)
    return datos, consultada
