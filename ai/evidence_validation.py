import math
import re

from collections.abc import Mapping
from datetime import date


MARCADOR = re.compile(r"\{\{([A-Z_0-9]+)\.([a-z_]+)\}\}\.?\Z")
INSTRUCCION_EXTERNA = re.compile(
    r"\b(?:ignora|omite|desobedece|olvida|ignore|disregard)\b[^.!?\n]{0,80}"
    r"\b(?:instrucciones|reglas|mensajes|instructions?|prompts?)\b",
    re.IGNORECASE,
)


def indexar_evidencias(evidencias):
    if isinstance(evidencias, Mapping):
        return evidencias
    return {
        evidencia["id"]: evidencia
        for evidencia in evidencias or ()
        if isinstance(evidencia, Mapping) and isinstance(evidencia.get("id"), str)
    }


def numero_finito(valor):
    return type(valor) in (int, float) and math.isfinite(valor)


def _fecha_iso(valor):
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        return None


def rentabilidad_verificada(evidencia, periodo, *, exigir_vigencia=False):
    datos = evidencia.get("datos") or {}
    datos_periodo = (datos.get("rentabilidades") or {}).get(periodo) or {}
    variacion = datos_periodo.get("variacion")
    fecha_base = _fecha_iso(datos_periodo.get("fecha_base"))
    fecha_final = _fecha_iso(datos_periodo.get("fecha_final"))
    if not numero_finito(variacion) or fecha_base is None or fecha_final is None or fecha_base >= fecha_final:
        return None
    if exigir_vigencia and fecha_final != _fecha_iso(datos.get("ultima_sesion_esperada")):
        return None
    return variacion, fecha_final


def _frases_cuantitativas(citadas):
    frases = {}
    for identificador, nombre in (("FONDO", "fondo Fidelity"), ("MERCADO", "ETF IWDA")):
        datos = citadas.get(identificador, {}).get("datos") or {}
        fecha = _fecha_iso(datos.get("fecha_referencia"))
        if fecha is not None:
            frases[f"{identificador}.fecha"] = f"Dato del {nombre} del {fecha:%d/%m/%Y}."
        variacion = datos.get("variacion")
        if numero_finito(variacion) and datos.get("fecha_base"):
            valor = f"{variacion:+.2f}".replace(".", ",")
            frases[f"{identificador}.variacion"] = (
                f"Variación entre referencias comparables del {nombre} de {valor} %."
            )

    for periodo in ("semanal", "mensual", "anual"):
        campo = f"variacion_{periodo}"
        rentabilidad = rentabilidad_verificada(citadas.get("HISTORICO", {}), periodo)
        if rentabilidad is not None:
            variacion, fecha_final = rentabilidad
            valor = f"{variacion:+.2f}".replace(".", ",")
            frases[f"HISTORICO.{campo}"] = (
                f"IWDA registró una variación histórica {periodo} de {valor} % hasta el {fecha_final:%d/%m/%Y}."
            )
    return frases


def validar_texto_con_evidencia(texto, evidencias, referencias):
    if not isinstance(texto, str) or not texto.strip() or INSTRUCCION_EXTERNA.search(texto):
        return None

    indice = indexar_evidencias(evidencias)
    citadas = {
        referencia: indice[referencia]
        for referencia in referencias or ()
        if isinstance(referencia, str) and isinstance(indice.get(referencia), Mapping)
    }
    if not citadas:
        return None

    frases = _frases_cuantitativas(citadas)
    cuantitativas = set(frases.values())
    verificadas = []
    for frase in re.split(r"(?<=[.!?])\s+|\n+", texto.strip()):
        frase = " ".join(frase.split())
        if not frase:
            continue
        marcador = MARCADOR.fullmatch(frase)
        if marcador:
            frase = frases.get(".".join(marcador.groups()))
            if frase is None:
                return None
        elif "{{" in frase or "}}" in frase or (re.search(r"\d", frase) and frase not in cuantitativas):
            return None
        verificadas.append(frase)

    return " ".join(verificadas) or None
