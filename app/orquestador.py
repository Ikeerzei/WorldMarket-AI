"""El orquestador: decide de qué va cada mensaje de Iker y con qué debe trabajar Claude.

Claude Code lo ejecuta antes de leer cada mensaje (`.claude/settings.json`). Decide con reglas de
palabras, sin IA ni internet, y le entrega un encargo corto. Es una orientación: no prohíbe nada.
La aplicación lo enseña en Claude Actions. Nunca guarda el mensaje, solo la tarea y la hora.
"""

import json
import os
import re
import sys
import unicodedata
from datetime import datetime
from typing import NamedTuple

from app import proceso


HERRAMIENTAS = ("Leer", "Buscar", "Escribir", "Comandos", "Internet", "Pantalla", "Agentes", "Otros")
BASICAS = {"Leer", "Buscar", "Otros"}  # Gastan poco y hacen falta en cualquier tarea.
MAX_TAREAS = 2  # Un encargo con todo dentro no orienta.
MAX_ENCARGOS = 200
COMUN = "No releas lo que ya tienes. La suite completa, al final."


class Tarea(NamedTuple):
    titulo: str
    guia: str
    usa: tuple = ()
    palabras: str = ""


# Las palabras se comparan en minúsculas y sin acentos. Van antes las tareas más concretas.
TAREAS = {
    "git": Tarea(
        "Guardar y publicar", "Sigue la guía «jornada». Nunca toques main sin permiso de Iker.", ("Escribir", "Comandos"),
        r"\bcommit|\bpush\b|\bgit\b|github|\bguarda(lo|los|rlo)\b|\bguardar? (todo|esto|(los |estos |todos los )?cambios)|\bsub(elo|elos|irlo)\b|"
        r"\bsub(e|ir) (todo|esto|los cambios)|\bpublica(lo|rlo|rla)\b|\bpublicar? la v|\bmerge\b|\bfusiona|\bmain\b(?!\.py)",
    ),
    "fallo": Tarea(
        "Arreglar un fallo", "Reproduce el fallo y añade una prueba que falle sin el arreglo.", ("Escribir", "Comandos"),
        r"\berror|\bfall(o|a|an)\b|\bfallos\b|\bno (me )?(funciona|va|se ve|abre|responde|sale|carga)|\brot[oa]\b|\bse cierra|\barregl|\bcorrig",
    ),
    "datos": Tarea(
        "Datos y proveedores", "Sigue la guía «fuentes» y cuenta las consultas de EODHD. Auditor al final.",
        ("Escribir", "Comandos", "Internet", "Agentes"),
        r"\beodhd\b|\bishares\b|\biwda\b|\bbce\b|\bsec\b|\bproveedor|\bfuentes?\b|\bnav\b|valor del fondo|\bprecios?\b|\bnoticias?\b|\brss\b|\bfestivo",
    ),
    "ia": Tarea(
        "Textos de la IA", "Mide con tools/evaluar_ia.py antes y después. Auditor al final.", ("Escribir", "Comandos", "Agentes"),
        r"\bqwen|\bollama\b|\bla ia\b|\bprompts?\b|\bprevision|\bpredic",
    ),
    "discord": Tarea(
        "Bot de Discord", "Trabaja en main.py y ui/. Comprueba con tools/validar_real.py.", ("Escribir", "Comandos"),
        r"\bdiscord\b|!(act|intact|ayuda|help)\b|\bcomandos?\b|\btarjetas?\b",
    ),
    "diseno": Tarea(
        "Diseño de la aplicación", "Trabaja en app/. Mira la ventana real con datos de prueba.", ("Escribir", "Comandos"),
        r"\bdisen|\baplicacion|\bapp\b|\bventana|\bpestana|\bboton|claude actions|\borquesta|\bregistro\b|\binterfaz|\banimaci|\bcolor|\bicono|"
        r"\bse vea|\bvisual|\bpantalla completa",
    ),
    "docs": Tarea(
        "Documentación", "Cambia solo el documento que toca, sin repetir lo que dice otro.", ("Escribir",),
        r"\breadme\b|\bdocument(o|os|acion|a|ar)\b|hoja de ruta|\broadmap\b|\bchangelog\b",
    ),
    "investigar": Tarea(
        "Investigar en internet", "Busca en fuentes oficiales y anota la fecha de cada dato.", ("Internet",),
        r"\binvestiga|\ben internet\b|\ben la web\b|\balternativas?\b|(?<!!)\bcompara(r|me|lo)?\b|condiciones de uso",
    ),
}
INICIO = Tarea("Empezar la jornada", "Sincroniza y resume. No hace falta leer el código.", ("Comandos",))
VALIDAR = Tarea("Validar el cambio", "Sigue la guía «validar» y cuenta también lo que no se haya comprobado.", ("Comandos",))
PREGUNTA = Tarea("Responder una pregunta", "Responde con lo que ya sabes o lee lo mínimo. No cambies archivos.")
GENERAL = Tarea("Tarea general", "Localiza los archivos afectados y lee solo esos.", ("Escribir", "Comandos"))
ORDENES = {"/jornada inicio": INICIO, "/jornada fin": TAREAS["git"], "/validar": VALIDAR}

PIDE_CLARO = r"arregl|corrig|haz|anad|quiero|quita|rehaz|elimin|implement"
PIDE = re.compile(
    rf"\b({PIDE_CLARO}|hace[rd]\b|quite|cambi[ae]|pon(er|lo|me|ga)?\b|crea|sub[ei]|guard[ae]|mejor[ae]r?\b|borr[ae]|actualiz|empi[ec]|empez|sigue|sigamos|"
    r"continu|prueb|prob[ae]|ajust|prepar|public|instal|adelante|valid[ae]|revis[ae]|termin[ae])"
)
# «¿Por qué sube el fondo?» no pide subir nada: tras un interrogativo solo cuentan las órdenes claras.
PIDE_AL_PREGUNTAR = re.compile(rf"\b({PIDE_CLARO})")
PREGUNTA_AL_EMPEZAR = re.compile(r"\W*(y |pero |vale,? )?\W*(que|como|cual|cuales|cuant\w+|cuando|donde|quien|por que|explica\w*|dime)\b")
AVISO_AUTOMATICO = re.compile(r"\s*(<[a-z]+(-[a-z]+)+[\s>]|\[SYSTEM)")  # Etiquetas de Claude Code, como <task-notification>.


def _normalizar(texto):
    sin_acentos = unicodedata.normalize("NFD", texto.casefold())
    return " ".join("".join(letra for letra in sin_acentos if not unicodedata.combining(letra)).split())


def decidir(mensaje, anterior=None):
    """El encargo para un mensaje, o None si no lo ha escrito Iker.

    `anterior` es el último encargo de la conversación: un «vale, hazlo» sigue con él.
    """
    if not mensaje.strip() or AVISO_AUTOMATICO.match(mensaje):
        return None
    texto = _normalizar(mensaje)
    if texto.startswith("/"):
        tareas = [tarea for orden, tarea in ORDENES.items() if texto.startswith(orden)]
        return _encargo(tareas or [GENERAL])

    senales = {clave: len(set(hallado[0] for hallado in re.finditer(tarea.palabras, texto))) for clave, tarea in TAREAS.items()}
    halladas = sorted((clave for clave in TAREAS if senales[clave]), key=lambda clave: -senales[clave])  # El orden de la tabla desempata.
    pregunta = PREGUNTA_AL_EMPEZAR.match(texto)
    if (pregunta or "?" in texto) and not (PIDE_AL_PREGUNTAR if pregunta else PIDE).search(texto):
        return _encargo([PREGUNTA])
    if halladas:
        return _encargo([TAREAS[clave] for clave in halladas[:MAX_TAREAS]])
    if anterior and "Escribir" in anterior["usa"]:  # Tras una pregunta o un resumen, «hazlo» ya es trabajo nuevo.
        return {**{clave: anterior[clave] for clave in ("tareas", "guia", "usa")}, "sigue": True}
    return _encargo([GENERAL])


def _encargo(tareas):
    usa = BASICAS.union(*(tarea.usa for tarea in tareas))
    return {
        "tareas": [tarea.titulo for tarea in tareas], "guia": [*(tarea.guia for tarea in tareas), COMUN],
        "usa": [nombre for nombre in HERRAMIENTAS if nombre in usa], "sigue": False,
    }


def redactar(encargo):
    """Lo que lee Claude. Solo lleva textos nuestros: nunca repite el mensaje."""
    usa = [nombre for nombre in encargo["usa"] if nombre != "Otros"]
    reserva = [nombre for nombre in HERRAMIENTAS if nombre not in encargo["usa"]]
    return "\n".join([
        f"Encargo del orquestador del proyecto: {' + '.join(encargo['tareas'])}{' (continuación)' if encargo['sigue'] else ''}.",
        f"Usa: {', '.join(usa)}." + (f" En reserva, solo si hacen falta: {', '.join(reserva)}." if reserva else ""),
        *(f"- {linea}" for linea in encargo["guia"]),
        "Lo deciden unas reglas de palabras y pueden equivocarse: mandan el mensaje de Iker y AGENTS.md.",
    ])


# ENCARGOS GUARDADOS

def ruta():
    return proceso._ruta("orquestador.jsonl")


def _leer():
    try:
        lineas = ruta().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    encargos = []
    for linea in lineas:
        try:
            dato = json.loads(linea)
            if datetime.fromisoformat(dato["momento"]).tzinfo is None:
                continue
            encargos.append({
                "momento": dato["momento"], "sesion": str(dato["sesion"]), "sigue": dato["sigue"] is True,
                "tareas": [str(titulo)[:80] for titulo in dato["tareas"]][:MAX_TAREAS],
                "guia": [str(linea)[:200] for linea in dato["guia"]][:MAX_TAREAS + 1],
                "usa": [nombre for nombre in HERRAMIENTAS if nombre in dato["usa"]],
            })
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
    return encargos


def ultimo(sesion):
    """El último encargo de una conversación, o None."""
    return next((encargo for encargo in reversed(_leer()) if encargo["sesion"] == sesion), None)


def anotar(sesion, encargo):
    """Lo deja escrito para la aplicación. Si no se puede, Claude recibe su encargo igualmente."""
    linea = {"momento": datetime.now().astimezone().isoformat(timespec="seconds"), "sesion": sesion, **encargo}
    try:
        guardados = _leer()
        if len(guardados) >= MAX_ENCARGOS:
            nuevo = proceso._ruta("orquestador.nuevo")
            nuevo.write_text("".join(json.dumps(dato) + "\n" for dato in guardados[-MAX_ENCARGOS // 2:]), encoding="utf-8")
            os.replace(nuevo, ruta())
        with open(ruta(), "a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(linea) + "\n")
    except OSError:
        pass


def atender(entrada=None, salida=None):
    """Recibe el aviso de Claude Code y devuelve el encargo como contexto del mensaje."""
    aviso = json.loads((entrada or sys.stdin.buffer).read().decode("utf-8", errors="replace"))
    sesion = str(aviso.get("session_id") or "")
    encargo = decidir(str(aviso.get("prompt") or ""), ultimo(sesion))
    if encargo is None:
        return
    anotar(sesion, encargo)
    respuesta = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": redactar(encargo)}}
    (salida or sys.stdout).write(json.dumps(respuesta))
