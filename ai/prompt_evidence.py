"""Versión breve de las evidencias que lee el modelo de IA.

Python conserva las evidencias completas. El modelo solo recibe los datos con los que puede
razonar: cada campo técnico de más ocupa contexto y lo distrae.
"""

import json
import math

from ai.text_checks import quitar_ordenes


MAX_RESUMEN = 450

CAMPOS_PUBLICACION = (
    "id", "titulo", "fuente", "categoria_fuente", "estado_afirmacion", "activo",
)
CAMPOS_EVENTO = ("id", "nombre", "categoria", "impacto_potencial")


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


def recortar(texto, limite):
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


def es_matizada(noticia):
    """Desmentido, contradicción, apoyo parcial o rumor: su matiz puede estar al final del texto."""
    return bool(
        noticia.get("negacion_comunicada")
        or noticia.get("estado_informativo") == "rumor_o_especulacion"
        or noticia.get("estado_afirmacion") not in (None, "sin_verificar")
    )


def resumen_para_modelo(noticia, limite=MAX_RESUMEN):
    resumen = quitar_ordenes(noticia.get("resumen"))
    return resumen if es_matizada(noticia) else recortar(resumen, limite)


def evidencia_para_modelo(evidencia):
    identificador = evidencia["id"]
    if "NOTICIA_" in identificador:
        adaptada = _campos(evidencia, CAMPOS_PUBLICACION)
        adaptada["resumen"] = resumen_para_modelo(evidencia)
        adaptada["fecha"] = (evidencia.get("fecha") or "")[:10]
        if evidencia.get("estado_informativo") == "rumor_o_especulacion":
            adaptada["rumor_mencionado"] = True
    elif identificador.startswith("EVENTO_"):
        adaptada = _campos(evidencia, CAMPOS_EVENTO)
        adaptada["fecha"] = (evidencia.get("fecha") or "")[:10]
    else:
        adaptada = dict(evidencia)
    return _depurar(adaptada)


def serializar(evidencias):
    return json.dumps(evidencias, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
