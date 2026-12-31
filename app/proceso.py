"""Encendido, apagado y estado del bot. Lo usan `main.py` y la ventana de control.

El bot mantiene bloqueado `bot.lock` mientras vive: Windows libera el bloqueo aunque el
proceso termine de golpe, así que la ventana nunca confunde un bot caído con uno encendido.
"""

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "data"
SEGUNDOS_PARA_APAGARSE = 12
LINEAS_FINALES = 15

# La ventana lo define en los bots que lanza.
DESDE_VENTANA = "WORLDMARKET_DESDE_VENTANA"

YA_ENCENDIDO = "El bot ya está encendido. Apágalo antes de volver a abrirlo."
FALLOS = (
    ("Improper token", "Discord no acepta el token. Revisa DISCORD_TOKEN en el archivo .env."),
    ("closed with 4004", "Discord ya no acepta el token. Revisa DISCORD_TOKEN en el archivo .env."),
    ("PrivilegedIntentsRequired", "Activa «Message Content Intent» en el portal de desarrolladores de Discord."),
    ("Cannot connect to host", "No se puede conectar con Discord. Revisa tu conexión a internet."),
    ("No module named", "Faltan componentes del bot. Repite la instalación que explica el README."),
)

if os.name == "nt":
    import msvcrt

    def _bloquear(archivo):
        archivo.seek(0)
        msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def _bloquear(archivo):
        fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _ruta(nombre):
    CARPETA.mkdir(parents=True, exist_ok=True)
    return CARPETA / nombre


def ruta_registro():
    return _ruta("bot.log")


# LADO DEL BOT

def tomar_turno(espera=2.0):
    """Reserva el único turno del bot. Devuelve el archivo que lo mantiene, o None si está ocupado."""
    archivo = open(_ruta("bot.lock"), "a+b")
    limite = time.monotonic() + espera
    while True:
        try:
            _bloquear(archivo)
            break
        except OSError:
            # La ventana comprueba el bloqueo un instante: no confundirla con otro bot.
            if time.monotonic() >= limite:
                archivo.close()
                return None
            time.sleep(0.05)
    if os.environ.get(DESDE_VENTANA):
        # La ventana borra las órdenes antiguas antes de lanzarlo: si hay una, es posterior y vale.
        if parada_pedida():
            archivo.close()
            return None
    else:
        _ruta("bot.parar").unlink(missing_ok=True)
    anotar_estado(conectado=False)
    return archivo


def anotar_estado(conectado, usuario=None):
    datos = {
        "pid": os.getpid(), "conectado": conectado, "usuario": usuario,
        "desde": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    _ruta("bot_estado.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


def parada_pedida():
    return _ruta("bot.parar").exists()


# LADO DE LA VENTANA

def en_marcha():
    with open(_ruta("bot.lock"), "a+b") as archivo:
        try:
            _bloquear(archivo)
        except OSError:
            return True
    return False


def leer_estado():
    try:
        datos = json.loads(_ruta("bot_estado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def explicar_fallo():
    """Final del registro, traducido si es un problema conocido."""
    try:
        lineas = ruta_registro().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lineas = []
    final = [linea.strip() for linea in lineas if linea.strip()][-LINEAS_FINALES:]
    for senal, explicacion in FALLOS:
        if any(senal in linea for linea in final):
            return explicacion
    ultima = final[-1] if final else ""
    if not ultima or "| INFO |" in ultima or "| WARNING |" in ultima:
        return "El bot se ha cerrado de forma inesperada."
    return ultima[:200]


def _orden_bot():
    # La ventana usa pythonw.exe, que no tiene salida de texto; el bot la necesita para su registro.
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    return [str(python), str(RAIZ / "main.py")]


class Control:
    """Lo que hace el botón de la ventana, sin saber nada de cómo se dibuja."""

    def __init__(self):
        self.proceso = None
        self.limite = None
        self.fallo = ""

    def encender(self):
        if en_marcha():
            return
        self.fallo = ""
        _ruta("bot.parar").unlink(missing_ok=True)
        opciones = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        with open(ruta_registro(), "w", encoding="utf-8") as registro:
            self.proceso = subprocess.Popen(
                _orden_bot(), cwd=RAIZ, stdin=subprocess.DEVNULL, stdout=registro, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONUTF8": "1", DESDE_VENTANA: "1"}, **opciones,
            )

    def apagar(self):
        _ruta("bot.parar").touch()

    def consultar(self):
        """«apagado», «encendiendo», «conectando», «encendido», «apagando» o «fallo»."""
        activo, parada = en_marcha(), parada_pedida()
        if activo and parada:
            # La orden puede venir de otra ventana, o de esta antes de cerrarla y volverla a abrir.
            if self.limite is None:
                self.limite = time.monotonic() + SEGUNDOS_PARA_APAGARSE
            elif time.monotonic() > self.limite:
                self._forzar()
            return "apagando"
        self.limite = None
        if activo:
            self.fallo = ""
            if self.proceso is not None and self.proceso.poll() is not None:
                self.proceso = None  # El bot encendido es otro: el nuestro llegó tarde y ya terminó.
            return "encendido" if leer_estado().get("conectado") else "conectando"
        if self.proceso is not None:
            codigo = self.proceso.poll()
            if codigo is None:
                return "apagando" if parada else "encendiendo"
            self.proceso = None
            self.fallo = explicar_fallo() if codigo and not parada else ""
        return "fallo" if self.fallo else "apagado"

    def _forzar(self):
        """Un análisis en curso puede retrasar el cierre: se corta. SQLite soporta la interrupción."""
        pid = leer_estado().get("pid")
        if isinstance(pid, int) and pid != os.getpid():
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
