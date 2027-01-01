"""Qué está haciendo Claude Code en este proyecto, leído de los registros que guarda en este equipo.

No envía nada, no consume tokens y no cambia la configuración de Claude: solo lee los archivos que
Claude Code ya escribe. Su formato no está documentado, así que lo que no se reconoce se ignora.
Las etiquetas nunca incluyen órdenes ni contenidos, solo el tipo de acción y el nombre del archivo.
"""

import json
import os
import re
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from app.proceso import RAIZ


PRINCIPAL = "principal"
MAX_INICIAL = 2_000_000  # Al abrir la ventana basta con el final del registro.
MAX_LECTURA = 8_000_000  # Por consulta, para no detener la animación.
RECIENTES = 30
# Una orden puede tardar diez minutos. Sin novedades durante más tiempo, Claude ya no está trabajando.
SIN_NOVEDADES = timedelta(minutes=12)

CATEGORIAS = ("Leer", "Buscar", "Escribir", "Comandos", "Internet", "Pantalla", "Agentes", "Otros")
HERRAMIENTAS = {
    "Read": "Leer", "Grep": "Buscar", "Glob": "Buscar", "ToolSearch": "Buscar",
    "Edit": "Escribir", "Write": "Escribir", "NotebookEdit": "Escribir",
    "Bash": "Comandos", "PowerShell": "Comandos", "WebSearch": "Internet", "WebFetch": "Internet",
    "Agent": "Agentes", "Task": "Agentes",
}
PREFIJOS = {
    "mcp__terminal__": "Comandos", "mcp__Claude_Browser__": "Internet", "mcp__claude-in-chrome__": "Internet",
    "mcp__computer-use__": "Pantalla",
}
PLAN = "mcp__ccd_turn__update_plan"
INTERRUMPIDO = "[Request interrupted by user"
CONVERSACION = re.compile(rb'"type":\s*"(?:assistant|user)"')


def carpeta_registros():
    """Claude Code nombra la carpeta con la ruta del proyecto y guiones en lugar de símbolos."""
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(RAIZ))


def categoria(herramienta):
    for prefijo, nombre in PREFIJOS.items():
        if herramienta.startswith(prefijo):
            return nombre
    return HERRAMIENTAS.get(herramienta, "Otros")


def describir(herramienta, datos):
    """Frase corta para la ventana. Las órdenes solo se muestran por su descripción."""
    def dato(clave):
        valor = datos.get(clave)
        return " ".join(valor.split()) if isinstance(valor, str) else ""

    archivo = re.split(r"[\\/]", dato("file_path") or dato("notebook_path"))[-1]
    if herramienta == "Read":
        return f"Lee {archivo or 'un archivo'}"
    if herramienta in ("Edit", "Write", "NotebookEdit"):
        return f"{'Escribe' if herramienta == 'Write' else 'Edita'} {archivo or 'un archivo'}"
    if herramienta == "WebFetch":
        return f"Consulta {urlsplit(dato('url')).hostname or 'una página'}"
    if herramienta == "Skill":
        return f"Sigue la guía {dato('skill')}".strip()
    if herramienta in ("Agent", "Task"):
        return f"Lanza un agente: {dato('description')}".rstrip(": ")
    if herramienta in ("Bash", "PowerShell"):
        return dato("description") or "Ejecuta una orden"
    return {
        "Buscar": "Busca en el proyecto", "Comandos": "Usa la terminal", "Internet": "Consulta internet",
        "Pantalla": "Usa la pantalla",
    }.get(categoria(herramienta), "Usa otra herramienta")


def _bloques(entrada):
    mensaje = entrada.get("message")
    contenido = mensaje.get("content") if isinstance(mensaje, dict) else None
    return [bloque for bloque in contenido if isinstance(bloque, dict)] if isinstance(contenido, list) else []


def _textos(entrada):
    contenido = (entrada.get("message") or {}).get("content")
    if isinstance(contenido, str):
        return contenido
    return "\n".join(str(bloque.get("text")) for bloque in _bloques(entrada) if bloque.get("type") == "text")


def _fecha(valor):
    try:
        fecha = datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        return None
    return fecha if fecha.tzinfo else None


def _interpretar(linea):
    """Un mensaje de la conversación, o None. Las demás líneas son internas y pueden ocupar mucho."""
    if not CONVERSACION.search(linea):
        return None
    try:
        entrada = json.loads(linea)
    except ValueError:
        return None
    return entrada if isinstance(entrada, dict) and entrada.get("type") in ("assistant", "user") else None


class Lector:
    """Lee solo lo que se ha añadido a un registro desde la última vez."""

    def __init__(self, ruta, inicial=MAX_INICIAL):
        self.ruta = ruta
        self.posicion = max(0, ruta.stat().st_size - inicial)
        self.resto = b""  # Línea a medias. Si la primera está cortada, no se entiende y se ignora.

    def nuevas(self):
        try:
            with open(self.ruta, "rb") as archivo:
                archivo.seek(self.posicion)
                bloque = archivo.read(MAX_LECTURA)
        except OSError:
            return []
        self.posicion += len(bloque)
        *lineas, self.resto = (self.resto + bloque).split(b"\n")
        entradas = []
        for linea in lineas:
            if entrada := _interpretar(linea):
                entradas.append(entrada)
        return entradas

    def anteriores(self, texto):
        """Entradas que contienen `texto` en la parte del registro que no se ha leído al abrir."""
        try:
            with open(self.ruta, "rb") as archivo:
                previas = [linea for linea in archivo.read(self.posicion).split(b"\n") if texto in linea]
        except OSError:
            return []
        return [entrada for linea in previas if (entrada := _interpretar(linea))]


@dataclass
class Accion:
    id: str
    agente: str
    categoria: str
    texto: str
    inicio: datetime
    fin: datetime | None = None
    error: bool = False

    def segundos(self, ahora):
        return max(0.0, ((self.fin or ahora) - self.inicio).total_seconds())


@dataclass
class Agente:
    nombre: str
    tarea: str
    activo: bool = True
    acciones: int = 0


@dataclass
class Novedad:
    """Algo que acaba de ocurrir y que la ventana debe animar."""
    fase: str  # «inicio» o «fin»
    accion: Accion


@dataclass
class Actividad:
    carpeta: Path = field(default_factory=carpeta_registros)
    sesion: Path | None = None
    lectores: dict = field(default_factory=dict)
    en_curso: dict = field(default_factory=dict)
    recientes: deque = field(default_factory=lambda: deque(maxlen=RECIENTES))
    agentes: dict = field(default_factory=dict)
    usos: Counter = field(default_factory=Counter)
    plan: list = field(default_factory=list)
    ultima: datetime | None = None
    espera_respuesta: bool = False

    def actualizar(self, ahora=None):
        """Lee lo nuevo y devuelve las novedades, en orden."""
        ahora = ahora or datetime.now(timezone.utc)
        self._elegir_sesion()
        if self.sesion is None:
            return []
        novedades = []
        self._leer(PRINCIPAL, self.sesion, novedades)
        self._leer_agentes(novedades)
        if self.ultima and ahora - self.ultima > SIN_NOVEDADES:
            # Se cerró Claude a mitad de una acción: nadie va a anotar su final.
            self.en_curso.clear()
            self.espera_respuesta = False
            for agente in self.agentes.values():
                agente.activo = False
        return novedades

    @property
    def estado(self):
        if any(accion.agente == PRINCIPAL for accion in self.en_curso.values()):
            return "trabajando"
        if self.espera_respuesta:
            return "pensando"
        if any(agente.activo for agente in self.agentes.values()):
            return "esperando"
        return "reposo" if self.sesion else "sin registros"

    def accion_de(self, agente):
        """La última acción sin terminar de Claude o de uno de sus agentes."""
        propias = [accion for accion in self.en_curso.values() if accion.agente == agente]
        return propias[-1] if propias else None

    def _elegir_sesion(self):
        """La conversación con cambios más recientes. Al cambiar de una a otra se empieza de cero."""
        try:
            sesiones = [(ruta.stat().st_mtime, ruta) for ruta in self.carpeta.glob("*.jsonl")]
        except OSError:
            sesiones = []
        elegida = max(sesiones, default=(0, None))[1]
        if elegida is None or elegida == self.sesion:
            return
        self.sesion = elegida
        for coleccion in (self.lectores, self.en_curso, self.recientes, self.agentes, self.usos, self.plan):
            coleccion.clear()
        self.ultima, self.espera_respuesta = None, False

    def _leer(self, agente, ruta, novedades):
        lector = self.lectores.get(ruta)
        if lector is None:
            try:
                lector = self.lectores[ruta] = Lector(ruta)
            except OSError:
                return
            if agente == PRINCIPAL:
                # La lista de tareas pudo empezar mucho antes de lo que se lee al abrir.
                for entrada in lector.anteriores(PLAN.encode()):
                    for bloque in _bloques(entrada):
                        if bloque.get("type") == "tool_use" and bloque.get("name") == PLAN:
                            self._seguir_plan(bloque.get("input"))
        for entrada in lector.nuevas():
            self._procesar(agente, entrada, novedades)

    def _leer_agentes(self, novedades):
        """Cada agente tiene su registro y una ficha que dice quién es y si ha terminado."""
        for ficha in (self.sesion.with_suffix("") / "subagents").glob("agent-*.meta.json"):
            identificador = ficha.name.removesuffix(".meta.json")
            agente = self.agentes.get(identificador)
            if agente and not agente.activo:
                continue
            try:
                datos = json.loads(ficha.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(datos, dict):
                continue
            if agente is None:
                agente = self.agentes[identificador] = Agente(
                    str(datos.get("agentType") or "agente"), str(datos.get("description") or ""),
                )
                if datos.get("finished"):
                    agente.activo = False  # Terminó antes de abrir la ventana: no hace falta leerlo.
                    continue
            self._leer(identificador, ficha.with_name(f"{identificador}.jsonl"), novedades)
            if datos.get("finished"):
                agente.activo = False
                for clave in [c for c, accion in self.en_curso.items() if accion.agente == identificador]:
                    del self.en_curso[clave]

    def _procesar(self, agente, entrada, novedades):
        mensaje, momento = entrada.get("message"), _fecha(entrada.get("timestamp"))
        if not isinstance(mensaje, dict) or momento is None:
            return
        self.ultima = max(self.ultima or momento, momento)
        for bloque in _bloques(entrada):
            if bloque.get("type") == "tool_use":
                self._empezar(agente, bloque, momento, novedades)
            elif bloque.get("type") == "tool_result":
                self._terminar(bloque, momento, novedades)
        if agente == PRINCIPAL:
            # Tras un mensaje de Iker o un resultado, Claude piensa. Acaba cuando cierra su turno.
            if entrada["type"] == "user":
                self.espera_respuesta = not entrada.get("isMeta") and INTERRUMPIDO not in _textos(entrada)
            elif mensaje.get("stop_reason") in ("end_turn", "stop_sequence"):
                self.espera_respuesta = False

    def _empezar(self, agente, bloque, momento, novedades):
        herramienta, datos = str(bloque.get("name") or ""), bloque.get("input")
        if herramienta == PLAN:
            self._seguir_plan(datos)
            return
        datos = datos if isinstance(datos, dict) else {}
        accion = Accion(
            str(bloque.get("id")), agente, categoria(herramienta), describir(herramienta, datos), momento,
        )
        self.en_curso[accion.id] = accion
        self.recientes.append(accion)
        self.usos[accion.categoria] += 1
        if agente in self.agentes:
            self.agentes[agente].acciones += 1
        novedades.append(Novedad("inicio", accion))

    def _terminar(self, bloque, momento, novedades):
        accion = self.en_curso.pop(str(bloque.get("tool_use_id")), None)
        if accion:
            accion.fin, accion.error = momento, bloque.get("is_error") is True
            novedades.append(Novedad("fin", accion))

    def _seguir_plan(self, datos):
        """Repite los cambios de la lista de tareas: lista nueva, paso terminado o paso empezado."""
        if not isinstance(datos, dict):
            return
        pasos = datos.get("items")
        if isinstance(pasos, list):
            self.plan[:] = [
                [str(paso.get("content") or ""), str(paso.get("status") or "pending")] for paso in pasos if isinstance(paso, dict)
            ]
        if datos.get("advance") is True:
            actual = next((i for i, paso in enumerate(self.plan) if paso[1] == "in_progress"), None)
            if actual is not None:
                self.plan[actual][1] = "completed"
            siguiente = next((paso for paso in self.plan if paso[1] == "pending"), None)
            if siguiente:
                siguiente[1] = "in_progress"
        hechos = datos.get("done")
        for numero in hechos if isinstance(hechos, list) else []:
            self._marcar(numero, "completed")
        self._marcar(datos.get("start"), "in_progress")

    def _marcar(self, numero, estado):
        if isinstance(numero, int) and 1 <= numero <= len(self.plan):
            self.plan[numero - 1][1] = estado

    def paso_actual(self):
        """Número, total y texto del paso en marcha, o None si no hay lista de tareas."""
        for numero, (texto, estado) in enumerate(self.plan, start=1):
            if estado == "in_progress":
                return numero, len(self.plan), texto
        return None
