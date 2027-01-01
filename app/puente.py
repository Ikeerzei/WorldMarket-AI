"""Lo que la ventana puede pedir a Python. No sabe nada de cómo se dibuja.

La página solo ve los métodos públicos de `Puente`. Todo lo que devuelven son datos sencillos.
"""

import os
import re
import threading

from app import proceso
from app.actividad import Actividad


VERSION = "0.6"
MAX_LINEAS = 600
MAX_DETALLE = 400_000  # Bytes finales del registro: con semanas encendido puede ocupar mucho.
MAX_ENCENDIDOS = 60

# Estado: título, explicación y lo que hace el botón (None: no se puede pulsar).
VISTAS = {
    "apagado": ("Apagado", "El bot no responde en Discord.", "encender"),
    "encendiendo": ("Encendiendo", "Tarda unos segundos.", None),
    "conectando": ("Conectando con Discord", "Tarda unos segundos.", "apagar"),
    "encendido": ("Encendido", "Responde en Discord.", "apagar"),
    "apagando": ("Apagando", "Espera un momento.", None),
    "fallo": ("El bot no funciona", "", "encender"),
}
# Lo que escribe el bot, contado para Iker. El texto original sigue en «Técnico».
CLAROS = tuple((re.compile(patron), texto) for patron, texto in (
    (r"Bot conectado: (.+)", r"Conectado a Discord como \1"),
    (r"Consulta completada: (\w+)", r"Respuesta a !\1 enviada"),
    (r"Recuperando el radar de .+", "Se ha usado el radar que ya estaba guardado hoy"),
    (r"Apagado pedido desde la aplicación", "Apagado pedido desde la aplicación"),
    (r"Attempting a reconnect in [\d.]+s", "Se ha perdido la conexión con Discord. El bot lo reintenta solo"),
))
# Avisos que salen siempre y no piden nada: el bot no usa voz, y BLS se consulta en su página oficial.
SIN_IMPORTANCIA = re.compile(r"(PyNaCl|davey) is not installed, voice will NOT be supported|BLS ICS no disponible: .*Consultando calendario oficial HTML\.")
LINEA = re.compile(r"(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ \| (\w+) \| (.*)")


def agrupar_encendidos(eventos):
    """Cada encendido con lo que pasó hasta que terminó, del más reciente al más antiguo."""
    encendidos = []
    for evento in eventos:
        if evento["evento"] == "encendido" or not encendidos:
            encendidos.append({"inicio": evento["momento"], "fin": None, "final": None, "eventos": []})
        actual = encendidos[-1]
        actual["eventos"].append(evento)
        if evento["evento"] in proceso.FINALES:
            actual["final"] = evento["evento"]
            if evento["evento"] != "cierre":  # De un cierre sin avisar no se sabe la hora.
                actual["fin"] = evento["momento"]
    return encendidos[::-1]


def avisar_del_fondo(dato):
    """Lo que hay que saber antes de fiarse del valor, o nada si está al día."""
    avisos = []
    if dato["salto_descartado"]:
        avisos.append("Se ha descartado el último dato: cambiaba demasiado en un día.")
    if not dato["identidad_confirmada"]:
        avisos.append("No se ha podido confirmar que este valor sea de tu fondo.")
    if dato["caducado"]:
        avisos.append(f"Dato antiguo, de hace {dato['antiguedad_dias']} días. Para buscar otro, usa !act.")
    elif dato["puede_haber_otro"] and not avisos:
        avisos.append("Puede haber uno más reciente. Para buscarlo, usa !act.")
    return " ".join(avisos)


def _huella(ruta):
    try:
        datos = ruta.stat()
    except OSError:
        return None
    return datos.st_mtime_ns, datos.st_size


def aclarar(mensaje):
    """Añade cómo se cuenta un mensaje y si solo interesa al buscar un problema.

    Un aviso o un error nunca se oculta, salvo los que se sabe que no tienen importancia.
    """
    primera, salto, resto = mensaje["texto"].partition("\n")
    if SIN_IMPORTANCIA.fullmatch(primera):
        return {**mensaje, "nivel": "INFO", "claro": mensaje["texto"], "tecnico": True}
    for patron, texto in CLAROS:
        if hallado := patron.fullmatch(primera):
            return {**mensaje, "claro": hallado.expand(texto) + salto + resto, "tecnico": False}
    return {**mensaje, "claro": mensaje["texto"], "tecnico": mensaje["nivel"] in ("INFO", "DEBUG")}


def leer_detalle():
    """El registro del último encendido.

    Las líneas sueltas pertenecen al aviso o error anterior. Si lo anterior era normal, son el fallo
    que ha cerrado el bot, que no pasa por el registro: van aparte para que se vean.
    """
    try:
        with open(proceso.ruta_registro(), "rb") as archivo:
            sobra = archivo.seek(0, os.SEEK_END) - MAX_DETALLE
            archivo.seek(max(0, sobra))
            if sobra > 0:
                archivo.readline()  # La primera línea puede estar cortada.
            texto = archivo.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    mensajes = []
    for linea in texto.splitlines():
        if partes := LINEA.fullmatch(linea):
            mensajes.append({"hora": partes[2], "nivel": partes[3], "texto": partes[4]})
        elif mensajes and mensajes[-1]["nivel"] != "INFO" and not SIN_IMPORTANCIA.fullmatch(mensajes[-1]["texto"]):
            mensajes[-1]["texto"] += "\n" + linea
        elif linea.strip():
            mensajes.append({"hora": "", "nivel": "ERROR", "texto": linea})
    return [aclarar(mensaje) for mensaje in mensajes[-MAX_LINEAS:]]


class Puente:
    def __init__(self, control=None, actividad=None):
        self._control = control or proceso.Control()
        self._actividad = actividad or Actividad()
        self._turno_control, self._turno_actividad = threading.Lock(), threading.Lock()
        self._estado = "apagado"
        self._vigilancia = threading.Event()

    # INICIO

    def _consultar(self):
        with self._turno_control:
            self._estado = self._control.consultar()
        return self._estado

    def _vigilar(self, cada=1.0):
        """Sigue el estado aunque la ventana esté minimizada: un apagado que no se atiende hay que forzarlo."""
        while not self._vigilancia.wait(cada):
            try:
                self._consultar()
            except OSError:
                continue  # Un archivo ocupado un instante: se vuelve a mirar enseguida.

    def _detener(self):
        self._vigilancia.set()

    def inicio(self):
        estado = self._consultar()
        titulo, detalle, accion = VISTAS[estado]
        datos = proceso.leer_estado() if estado in ("encendido", "conectando") else {}
        return {
            "version": VERSION, "estado": estado, "titulo": titulo, "accion": accion,
            "detalle": self._control.fallo if estado == "fallo" else detalle,
            "usuario": datos.get("usuario") or "",
            "desde": datos.get("desde") if estado == "encendido" else None,
        }

    def pulsar(self, accion):
        """Hace lo que decía el botón, salvo que el estado haya cambiado mientras tanto."""
        if accion in ("encender", "apagar") and VISTAS[self._consultar()][2] == accion:
            with self._turno_control:
                self._control.encender() if accion == "encender" else self._control.apagar()
        return self.inicio()

    # Se cargan al usarlos: si les falta un componente, la ventana se abre igual y lo cuenta.

    def fondo(self):
        """El último valor que guardó el bot. Abrir la ventana no gasta consultas del proveedor."""
        from services.fidelity_nav import fidelity_guardado

        dato = fidelity_guardado()
        if dato is None:
            return None
        return {
            "valor": dato["ultimo_valor"], "fecha": dato["fecha_referencia"], "fuente": dato["proveedor"],
            "diaria": dato.get("variaciones", {}).get("diaria"), "aviso": avisar_del_fondo(dato),
        }

    def bolsas(self):
        from services.calendar_data import consultar_bolsas

        return [{**bolsa, "hasta": bolsa["hasta"].isoformat()} for bolsa in consultar_bolsas()]

    # REGISTRO

    def registro(self, huella=""):
        """Historial y mensajes, o None si no han cambiado desde `huella`."""
        activo = self._consultar() not in ("apagado", "fallo")
        actual = repr([activo, *(_huella(ruta) for ruta in (proceso.ruta_historial(), proceso.ruta_registro()))])
        if huella == actual:
            return None
        encendidos = agrupar_encendidos(proceso.leer_historial())
        if encendidos and not activo and encendidos[0]["final"] is None:
            # Nadie anotó el final: el ordenador o el programa se cerraron de golpe.
            encendidos[0]["final"] = "cierre"
            encendidos[0]["eventos"].append({"momento": encendidos[0]["inicio"], "evento": "cierre", "detalle": proceso.CIERRE})
        return {
            "huella": actual, "encendidos": encendidos[:MAX_ENCENDIDOS], "total": len(encendidos), "detalle": leer_detalle(),
        }

    # CLAUDE ACTIONS

    def claude(self):
        """Resumen de la conversación y lo que ha empezado o terminado desde la última consulta."""
        with self._turno_actividad:
            anterior = self._actividad.sesion
            novedades = self._actividad.actualizar()
            return {**self._actividad.resumen(), "novedades": [] if self._actividad.sesion != anterior else [
                {"fase": novedad.fase, "agente": novedad.accion.agente, "categoria": novedad.accion.categoria, "error": novedad.accion.error}
                for novedad in novedades[-40:]
            ]}
