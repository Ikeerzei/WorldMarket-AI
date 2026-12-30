"""Comunicación con el modelo local. No sabe nada del contenido de los informes."""

import json
import logging
import math
import os

import requests

from dotenv import load_dotenv
from jsonschema import validate
from jsonschema.exceptions import ValidationError
from urllib3.exceptions import NewConnectionError


load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "")

# Instrucciones, evidencias y respuesta comparten el contexto. 8192 tokens es el tamaño que
# mantiene qwen3:8b completo en una GPU de 8 GB, y usar siempre el mismo evita recargarlo.
CONTEXTO = 8192

logger = logging.getLogger(__name__)


class OllamaError(RuntimeError):
    pass


class OllamaSinConfigurar(OllamaError):
    pass


class OllamaNoDisponible(OllamaError):
    pass


class OllamaModeloNoDisponible(OllamaError):
    pass


class OllamaComunicacion(OllamaError):
    pass


class OllamaTiempoAgotado(OllamaError):
    pass


class OllamaContextoExcedido(OllamaError):
    pass


class OllamaRespuestaIncompleta(OllamaError):
    pass


class OllamaRespuestaInvalida(OllamaError):
    pass


# FORMATO DE LAS RESPUESTAS

def objeto(propiedades):
    """Esquema JSON de un objeto con todos sus campos obligatorios."""
    return {
        "type": "object", "properties": propiedades, "required": list(propiedades), "additionalProperties": False,
    }


def texto(maximo):
    return {"type": "string", "maxLength": maximo}


def opcion(*valores):
    return {"type": "string", "enum": list(valores)}


# COMUNICACIÓN CON OLLAMA

def _sin_conexion(error):
    pendientes = [error]
    visitados = set()
    while pendientes:
        causa = pendientes.pop()
        if not isinstance(causa, BaseException) or id(causa) in visitados:
            continue
        if isinstance(causa, (NewConnectionError, ConnectionRefusedError)):
            return True
        visitados.add(id(causa))
        pendientes.extend((causa.__cause__, causa.__context__, getattr(causa, "reason", None), *causa.args))
    return False


def _solicitar_respuesta(peticion):
    try:
        with requests.Session() as sesion:
            sesion.trust_env = False
            respuesta = sesion.post(f"{OLLAMA_URL}/api/chat", json=peticion, timeout=180, allow_redirects=False)
            respuesta.raise_for_status()
    except requests.Timeout:
        raise OllamaTiempoAgotado("Tiempo de espera de Ollama agotado") from None
    except requests.ConnectionError as error:
        if _sin_conexion(error):
            raise OllamaNoDisponible("Ollama no acepta conexiones") from None
        raise OllamaComunicacion("Se interrumpió la comunicación con Ollama") from None
    except requests.HTTPError as error:
        if error.response is not None and error.response.status_code == 404:
            try:
                mensaje = error.response.json()
            except ValueError:
                mensaje = None
            detalle = mensaje.get("error") if isinstance(mensaje, dict) else None
            if isinstance(detalle, str) and "model" in detalle.casefold() and "not found" in detalle.casefold():
                raise OllamaModeloNoDisponible("El modelo configurado no está disponible en Ollama") from None
        if error.response is not None and error.response.status_code == 400 and "context" in error.response.text.casefold():
            raise OllamaContextoExcedido("La petición no cabe en el contexto del modelo") from None
        raise OllamaComunicacion("Ollama devolvió un error HTTP") from None
    except requests.RequestException:
        raise OllamaComunicacion("No se pudo completar la solicitud a Ollama") from None

    try:
        datos = respuesta.json()
    except ValueError:
        raise OllamaRespuestaInvalida("Ollama devolvió una respuesta que no es JSON") from None
    if not isinstance(datos, dict):
        raise OllamaRespuestaInvalida("La respuesta de Ollama debe ser un objeto JSON")
    if datos.get("done") is False or datos.get("done_reason") == "length":
        raise OllamaRespuestaIncompleta("Ollama interrumpió la generación de la respuesta")
    return datos


def _metrica(datos, clave):
    valor = datos.get(clave)
    return valor if type(valor) in (int, float) and math.isfinite(valor) and valor >= 0 else 0


def consultar_modelo(tarea, instrucciones, mensaje, formato, *, respuesta_maxima):
    """Envía una petición y devuelve la respuesta ya comprobada contra su formato."""
    if not OLLAMA_MODEL:
        raise OllamaSinConfigurar("Modelo de inteligencia artificial sin configurar")

    datos = _solicitar_respuesta({
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": instrucciones},
            {"role": "user", "content": mensaje},
        ],
        "format": formato,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        # Ollama recorta en silencio si la petición no cabe: exigir un error.
        "truncate": False,
        "shift": False,
        "options": {"temperature": 0.1, "num_ctx": CONTEXTO, "num_predict": respuesta_maxima},
    })
    logger.info(
        "OLLAMA | %s | %.1f s | Entrada: %s tokens | Salida: %s tokens",
        tarea,
        _metrica(datos, "total_duration") / 1e9,
        _metrica(datos, "prompt_eval_count"),
        _metrica(datos, "eval_count"),
    )

    try:
        resultado = json.loads(datos["message"]["content"])
        validate(instance=resultado, schema=formato)
    except ValidationError as error:
        campo = ".".join(str(parte) for parte in error.absolute_path) or "raiz"
        raise OllamaRespuestaInvalida(
            f"Respuesta IA no valida: campo {campo}, regla JSON {error.validator}"
        ) from None
    except (ValueError, KeyError, TypeError) as error:
        raise OllamaRespuestaInvalida(
            f"La IA ha devuelto una respuesta no valida ({type(error).__name__})"
        ) from None
    return resultado
