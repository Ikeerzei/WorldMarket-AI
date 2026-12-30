"""Versión breve de las evidencias que lee el modelo de IA.

Python conserva las evidencias completas para validar la respuesta. El modelo solo
recibe los datos con los que puede razonar: cada campo técnico de más ocupa sitio en
su contexto y puede dejar fuera reglas o noticias.
"""

import json
import math
from datetime import datetime
from zoneinfo import ZoneInfo


ZONA_HORARIA = ZoneInfo("Europe/Madrid")

MAX_RESUMEN = 450
MAX_RESUMEN_RELACIONADA = 200
MAX_RELACIONADAS = 3
MAX_EMPRESAS = 3

# Publicaciones y acontecimientos que nunca se descartan por falta de espacio.
MIN_ACTUALIDAD = 3
MIN_ESTRATEGICAS = 1
MIN_EVENTOS = 2

CAMPOS_FONDO = (
    "instrumento", "divisa", "ultimo_valor", "fecha_referencia", "estado_dato",
    "estado", "antiguedad_dias", "motivo_recuperacion", "fecha_base", "variacion",
    "variacion_semanal", "variacion_semanal_fecha_base",
    "variacion_mensual", "variacion_mensual_fecha_base", "proveedor", "corte",
)
CAMPOS_MERCADO = (
    "instrumento", "tipo_dato", "divisa", "ultimo_valor", "fecha_referencia", "estado",
    "estado_sesion", "cierre_confirmado", "motivo_reserva", "fecha_base", "variacion",
    "variacion_motivo", "corte",
)
CAMPOS_HISTORICO = (
    "rentabilidades", "ultima_sesion_esperada",
    "volatilidad_anualizada", "volatilidad_ultimo_ano", "maxima_caida_historica",
)
# Python solo comprueba las sesiones de los periodos de `rentabilidades`. Estas ventanas
# caben dentro de la anual, así que solo son fiables cuando la anual lo es.
PERIODOS_DENTRO_DEL_ANUAL = ("trimestral", "semestral")
CAMPOS_PUBLICACION = (
    "id", "titulo", "fuente", "categoria_fuente", "uso_evidencia", "relevancia",
    "categorias", "estado_afirmacion", "fecha_evento",
    "mecanismo_economico_posible", "activo",
)
CAMPOS_EMPRESAS = (
    "id", "tipo", "fecha_composicion", "antiguedad_composicion_dias",
    "posiciones_analizadas", "cobertura_renta_variable",
    "contribucion_parcial_pp", "periodo", "limitacion", "impacto_sectores",
)
CAMPOS_EVENTO = ("id", "nombre", "categoria", "impacto_potencial", "organismo")


# LIMPIEZA GENERAL

def _depurar(valor):
    """Quita vacíos y enlaces, y redondea decimales que el modelo no necesita."""
    if isinstance(valor, dict):
        limpio = {clave: _depurar(dato) for clave, dato in valor.items()}
        return {clave: dato for clave, dato in limpio.items() if dato not in (None, "", [], {})}
    if isinstance(valor, (list, tuple)):
        return [dato for dato in map(_depurar, valor) if dato not in (None, "", [], {})]
    if isinstance(valor, float):
        if not math.isfinite(valor):
            return None
        if abs(valor) >= 1000:
            return round(valor)
        return round(valor, 2 if abs(valor) >= 0.1 else 4)
    if isinstance(valor, str) and valor.startswith(("http://", "https://")) and " " not in valor:
        return None
    return valor


def _campos(datos, campos):
    return {campo: datos[campo] for campo in campos if campo in datos}


def _recortar(texto, limite):
    texto = " ".join(str(texto or "").split())
    if len(texto) <= limite:
        return texto
    return texto[:limite].rsplit(" ", 1)[0] + "…"


def _hora_madrid(valor):
    """Los acontecimientos llegan en hora de Madrid; el corte debe compararse en la misma."""
    try:
        return datetime.fromisoformat(valor).astimezone(ZONA_HORARIA).isoformat()[:16]
    except (TypeError, ValueError):
        return None


# ADAPTAR CADA TIPO DE EVIDENCIA

def _datos(evidencia, campos):
    datos = _campos(evidencia.get("datos") or {}, campos)
    if "corte" in datos:
        datos["corte"] = _hora_madrid(datos["corte"])
    return {"id": evidencia["id"], "tipo": evidencia.get("tipo"), "datos": datos}


def _historico(evidencia):
    resultado = _datos(evidencia, CAMPOS_HISTORICO)
    datos = resultado["datos"]
    disponibles = set(datos.get("rentabilidades") or {})
    if "anual" in disponibles:
        datos.update(_campos(evidencia["datos"], [f"variacion_{p}" for p in PERIODOS_DENTRO_DEL_ANUAL]))
        disponibles.update(PERIODOS_DENTRO_DEL_ANUAL)
    # El modelo no debe deducir un periodo que Python no pudo comparar.
    datos["periodos_sin_dato_comparable"] = [
        periodo for periodo in ("semanal", "mensual", *PERIODOS_DENTRO_DEL_ANUAL, "anual")
        if periodo not in disponibles
    ]
    return resultado


def _horizontes(evidencia, resumir):
    resultados = (evidencia.get("datos") or {}).get("resultados") or {}
    return {
        "id": evidencia["id"],
        "tipo": evidencia.get("tipo"),
        "horizontes": {nombre: resumir(dato) for nombre, dato in resultados.items()},
        "limitacion": (evidencia.get("datos") or {}).get("limitacion"),
    }


def _resumir_estadistica(dato):
    similares = dato.get("situaciones_similares") or {}
    if similares.get("muestra_minima_alcanzada") is not True:
        return None
    return _campos(similares, ("muestras", "mediana_pct", "frecuencia_subidas_pct"))


def _resumir_backtest(dato):
    if dato.get("muestra_minima_alcanzada") is not True:
        return None
    return _campos(dato, ("pruebas", "precision_pct", "precision_siempre_subida_pct", "supera_referencia"))


def _resumir_prediccion(dato):
    if dato.get("estado") != "validado":
        return {"estado": "abstencion"}
    return _campos(dato, (
        "estado", "pronostico_log_pct", "muestras_prueba", "metricas_modelo", "referencia_deriva_cero",
    ))


def _prediccion(evidencia):
    resultado = _horizontes(evidencia, _resumir_prediccion)
    # El motivo técnico de la abstención no es un argumento de mercado.
    resultado["estado"] = (evidencia.get("datos") or {}).get("estado")
    return resultado


def _empresas(evidencia):
    resultado = _campos(evidencia, CAMPOS_EMPRESAS)
    for campo in ("mayores_subidas", "mayores_bajadas"):
        resultado[campo] = [
            _campos(empresa, ("nombre", "sector", "variacion_eur", "contribucion_pp"))
            for empresa in (evidencia.get(campo) or [])[:MAX_EMPRESAS]
        ]
    return resultado


def _publicacion(evidencia):
    resultado = _campos(evidencia, CAMPOS_PUBLICACION)
    negacion = bool(evidencia.get("negacion_comunicada"))
    rumor = evidencia.get("estado_informativo") == "rumor_o_especulacion"
    matizada = negacion or rumor or evidencia.get("estado_afirmacion") not in (None, "sin_verificar")
    # Un desmentido o una contradicción suele estar al final: en esos casos no se recorta.
    resumen = evidencia.get("resumen")
    resultado["resumen"] = resumen if matizada else _recortar(resumen, MAX_RESUMEN)
    resultado["fecha"] = (evidencia.get("fecha") or "")[:10]
    if negacion:
        resultado["negacion_comunicada"] = True
    if rumor:
        resultado["rumor_mencionado"] = True

    reaccion = evidencia.get("reaccion_mercado_observada") or {}
    if reaccion.get("estado") == "observado":
        resultado["reaccion_mercado_observada"] = _campos(
            reaccion, ("movimiento_pct", "fecha_cierre_antes", "fecha_cierre_despues", "causalidad")
        )

    resultado["publicaciones_relacionadas"] = [
        {
            **_campos(relacionada, ("fuente", "titulo", "relacion")),
            "resumen": _recortar(relacionada.get("resumen"), MAX_RESUMEN_RELACIONADA),
        }
        for relacionada in (evidencia.get("publicaciones_relacionadas") or [])[:MAX_RELACIONADAS]
    ]
    return resultado


def _evento(evidencia):
    resultado = _campos(evidencia, CAMPOS_EVENTO)
    confirmada = evidencia.get("hora_confirmada") is not False
    resultado["fecha"] = (evidencia.get("fecha") or "")[:16 if confirmada else 10]
    if not confirmada:
        resultado["hora_confirmada"] = False
    return resultado


ADAPTADORES = {
    "FONDO": lambda evidencia: _datos(evidencia, CAMPOS_FONDO),
    "MERCADO": lambda evidencia: _datos(evidencia, CAMPOS_MERCADO),
    "HISTORICO": _historico,
    "EMPRESAS": _empresas,
    "ESTADISTICA": lambda evidencia: _horizontes(evidencia, _resumir_estadistica),
    "BACKTEST": lambda evidencia: _horizontes(evidencia, _resumir_backtest),
    "PREDICCION": _prediccion,
}


def evidencia_para_modelo(evidencia):
    identificador = evidencia["id"]
    if identificador.startswith(("NOTICIA_", "ACTIVO_NOTICIA_")):
        adaptada = _publicacion(evidencia)
    elif identificador.startswith("EVENTO_"):
        adaptada = _evento(evidencia)
    else:
        adaptada = ADAPTADORES.get(identificador, dict)(evidencia)
    return _depurar(adaptada)


# AJUSTAR EL CONJUNTO AL CONTEXTO DEL MODELO

def estimar_tokens(texto):
    """Estimación calibrada con Qwen3, que separa cada dígito en un token.

    En evidencias reales se movió entre 0,93 y 1,33 veces el recuento de Ollama; en
    peticiones completas siempre quedó por encima.
    """
    digitos = sum(caracter.isdigit() for caracter in texto)
    return digitos + math.ceil((len(texto.encode("utf-8")) - digitos) / 3.3)


def serializar(evidencias):
    return json.dumps(evidencias, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _orden_de_descarte(evidencias):
    """Primero lo menos prioritario; las noticias ya llegan ordenadas por relevancia."""
    actualidad, estrategicas, eventos = [], [], []
    for evidencia in evidencias:
        identificador = evidencia["id"]
        if identificador.startswith("EVENTO_"):
            eventos.append((evidencia.get("impacto_potencial") != "Alto", identificador))
        elif identificador.startswith("NOTICIA_"):
            es_actualidad = evidencia.get("uso_evidencia") == "Actualidad financiera"
            (actualidad if es_actualidad else estrategicas).append(identificador)
    # El calendario llega por fecha: conservar antes los de impacto alto.
    eventos = [identificador for _, identificador in sorted(eventos, key=lambda evento: evento[0])]
    return [
        *reversed(estrategicas[MIN_ESTRATEGICAS:]),
        *reversed(eventos[MIN_EVENTOS:]),
        *reversed(actualidad[MIN_ACTUALIDAD:]),
        "BACKTEST",
        "EMPRESAS",
        "ESTADISTICA",
    ]


def ajustar_evidencias(evidencias, presupuesto):
    """Devuelve las evidencias adaptadas que caben, los ID omitidos y los tokens estimados."""
    adaptadas = {evidencia["id"]: evidencia_para_modelo(evidencia) for evidencia in evidencias}
    omitidas = []
    tokens = estimar_tokens(serializar(list(adaptadas.values())))

    for identificador in _orden_de_descarte(evidencias):
        if tokens <= presupuesto:
            break
        if adaptadas.pop(identificador, None) is not None:
            omitidas.append(identificador)
            tokens = estimar_tokens(serializar(list(adaptadas.values())))

    if tokens > presupuesto:
        for adaptada in adaptadas.values():
            adaptada.pop("publicaciones_relacionadas", None)
        tokens = estimar_tokens(serializar(list(adaptadas.values())))

    return list(adaptadas.values()), omitidas, tokens
