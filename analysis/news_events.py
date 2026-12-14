"""Conservative grouping of analyzed news and observed temporal price moves.

This module is pure: it does not fetch sources, consult a database, or infer
causation. Event groups describe publications in the input batch only.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from analysis.news_language import clasificar_mencion_rumor, detectar_contradiccion_titular_cuerpo


MAX_HORAS_EVENTO = 48
UMBRAL_SIMILITUD = 0.55
MIN_TOKENS_COMUNES = 3
ISIN_IWDA = "IE00B4L5Y983"
ZONA_XAMS = ZoneInfo("Europe/Amsterdam")

_STOPWORDS = {
    "a", "al", "de", "del", "el", "en", "la", "las", "los", "por", "para", "con", "sin", "y", "o", "que", "se", "su", "sus", "un", "una", "unos", "unas", "tras", "ante", "desde", "sobre", "entre", "como", "más", "menos",
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "as", "at", "by", "from", "after", "before", "with", "without", "its", "their", "said", "says", "has", "have", "will", "could", "would", "amid", "into",
}

_CATEGORIAS_MECANISMO = {
    "empleo": "Cambios en empleo, salarios o participacion pueden alterar ingresos, costes empresariales y expectativas de politica monetaria.",
    "energia": "Cambios en oferta o precios energeticos pueden afectar costes, margenes, inflacion y sectores expuestos.",
    "politica monetaria": "Cambios en tipos y expectativas pueden alterar costes de financiación, tasas de descuento y valoraciones.",
    "inflacion": "Cambios en precios pueden afectar poder adquisitivo, costes, márgenes y expectativas de tipos.",
    "economia global": "Cambios en actividad o empleo pueden influir en ingresos, beneficios y expectativas de política monetaria.",
    "resultados empresariales": "Resultados o previsiones pueden modificar expectativas de beneficios y valoración de las empresas mencionadas.",
    "tecnologia": "Cambios tecnológicos pueden afectar expectativas de inversión, productividad y beneficios de las empresas expuestas.",
    "geopolitica": "Tensiones o restricciones pueden afectar comercio, cadenas de suministro, energía y primas de riesgo.",
    "divisas y materias primas": "Cambios en divisas o materias primas pueden alterar costes, ingresos internacionales e inflación.",
    "estabilidad financiera": "Cambios en crédito o liquidez pueden modificar condiciones de financiación y primas de riesgo.",
    "mercados financieros": "Cambios en condiciones de mercado pueden afectar financiación y primas de riesgo; la dirección requiere evidencia específica.",
}


def _normalizar(texto: object) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).casefold()
    return " ".join(re.findall(r"\w+", texto))


def _tokens(texto: object) -> set[str]:
    return {token for token in _normalizar(texto).split() if len(token) > 1 and token not in _STOPWORDS}


def _fecha_aware(valor: object) -> datetime | None:
    if isinstance(valor, datetime):
        fecha = valor
    elif isinstance(valor, str):
        try:
            fecha = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if fecha.tzinfo is None or fecha.utcoffset() is None:
        return None
    return fecha.astimezone(timezone.utc)


def _categorias(noticia: Mapping) -> dict[str, str]:
    valores = noticia.get("categorias") or []
    if isinstance(valores, str):
        valores = [valores]
    if not isinstance(valores, Sequence):
        return {}
    resultado = {}
    for valor in valores:
        if isinstance(valor, str) and _normalizar(valor):
            resultado.setdefault(_normalizar(valor), valor.strip())
    return resultado


def _similitud_noticias(a: Mapping, b: Mapping) -> float:
    textos_a = [_tokens(a.get("titulo")), _tokens(a.get("resumen"))]
    textos_b = [_tokens(b.get("titulo")), _tokens(b.get("resumen"))]
    mayor = 0.0
    for tokens_a in textos_a:
        for tokens_b in textos_b:
            comunes = tokens_a & tokens_b
            if len(comunes) < MIN_TOKENS_COMUNES:
                continue
            union = tokens_a | tokens_b
            if union:
                mayor = max(mayor, len(comunes) / len(union))
    return mayor


def _fecha_acontecimiento(noticias: list[Mapping]) -> str | None:
    fechas = set()
    for noticia in noticias:
        for campo in ("fecha_acontecimiento", "fecha_evento", "event_date"):
            valor = noticia.get(campo)
            if not isinstance(valor, str) or not valor:
                continue
            try:
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
                    fechas.add(date.fromisoformat(valor).isoformat())
                else:
                    parsed = datetime.fromisoformat(valor.replace("Z", "+00:00"))
                    fechas.add(parsed.date().isoformat())
            except ValueError:
                continue
    return next(iter(fechas)) if len(fechas) == 1 else None


def _marca_rumor(noticia: Mapping) -> bool:
    for campo in ("rumor", "es_rumor", "especulacion", "especulación"):
        if noticia.get(campo) is True:
            return True
    for campo in ("veracidad", "estado_veracidad", "estado_informativo", "tipo_informacion"):
        estado = _normalizar(noticia.get(campo))
        if estado in {"rumor", "rumour", "especulacion", "speculation", "no confirmado rumor"}:
            return True
    return clasificar_mencion_rumor(noticia.get("titulo"), noticia.get("resumen")) == "mencionado"


def _es_publicacion_oficial(noticia: Mapping) -> bool:
    tipo = _normalizar(noticia.get("categoria_fuente") or noticia.get("tipo_fuente"))
    return tipo in {"publicacion institucional", "fuente primaria institucional", "institucional"}


def _mecanismo(categorias: Sequence[str]) -> str:
    for categoria in categorias:
        mecanismo = _CATEGORIAS_MECANISMO.get(_normalizar(categoria))
        if mecanismo:
            return mecanismo
    return "No hay una categoría que permita proponer un mecanismo económico específico con esta evidencia."


def _descripcion_estado(noticias: list[dict]) -> tuple[str, str]:
    if any(detectar_contradiccion_titular_cuerpo(n.get("titulo"), n.get("resumen")) for n in noticias):
        return "disputado_o_contradictorio", "El titular y el resumen presentan versiones incompatibles; la contradicción no está resuelta."
    if any(_marca_rumor(noticia) for noticia in noticias):
        return "rumor_o_especulacion", "La entrada marca explícitamente rumor o especulación; no se considera un hecho confirmado."
    if any(clasificar_mencion_rumor(noticia.get("titulo"), noticia.get("resumen")) == "desmentido" for noticia in noticias):
        return "desmentida_reportada", "La publicacion informa de una desmentida del rumor; esa desmentida no se ha contrastado de forma independiente."
    if any(_es_publicacion_oficial(noticia) for noticia in noticias):
        return "publicacion_oficial", "Una fuente institucional confirma únicamente que esta publicación fue emitida; no confirma por sí sola el acontecimiento descrito."
    return "sin_confirmar", "Las publicaciones disponibles no bastan para confirmar el acontecimiento."


def agrupar_eventos(noticias, limite=None) -> list[dict]:
    """Agrupa publicaciones analizadas del lote actual, sin afirmar hechos.

    Dos publicaciones solo se pueden agrupar si comparten al menos una
    categoría, están separadas por no más de 48 horas, tienen al menos tres
    tokens informativos comunes y alcanzan Jaccard >= 0.55 en alguna
    comparación título-título, resumen-resumen o título-resumen. Se permiten
    grupos de enlace único, pero no se les atribuye novedad histórica. Las
    fechas de publicación deben ser ISO y tener zona horaria.

    Devuelve eventos con IDs EVT-01… ordenados cronológicamente. `limite`, si
    se indica, debe ser entero no negativo. Las noticias y sus anotaciones son
    copias; la entrada original no se modifica.
    """
    if limite is not None and (type(limite) is not int or limite < 0):
        raise ValueError("limite debe ser un entero no negativo")
    if noticias is None:
        return []
    if isinstance(noticias, (str, bytes)) or not isinstance(noticias, Sequence):
        raise TypeError("noticias debe ser una secuencia de artículos")

    validas = []
    for noticia in noticias:
        if not isinstance(noticia, Mapping):
            continue
        fecha = _fecha_aware(noticia.get("fecha_publicacion"))
        titulo = noticia.get("titulo")
        if fecha is None or not isinstance(titulo, str) or not titulo.strip():
            continue
        validas.append({"fecha": fecha, "noticia": dict(noticia), "categorias": _categorias(noticia)})
    validas.sort(key=lambda item: (
        item["fecha"], _normalizar(item["noticia"].get("titulo")),
        _normalizar(item["noticia"].get("resumen")),
        tuple(sorted(item["categorias"])),
        str(item["noticia"].get("fuente") or "").casefold(),
        str(item["noticia"].get("enlace") or ""),
    ))

    grupos: list[list[dict]] = []
    for item in validas:
        mejor_indice = None
        mejor_similitud = -1.0
        for indice, grupo in enumerate(grupos):
            if (item["fecha"] - grupo[0]["fecha"]).total_seconds() > MAX_HORAS_EVENTO * 3600:
                continue
            if not (item["categorias"].keys() & grupo[0]["categorias"].keys()):
                continue
            similitud = max(_similitud_noticias(item["noticia"], miembro["noticia"]) for miembro in grupo)
            if similitud >= UMBRAL_SIMILITUD and similitud > mejor_similitud:
                mejor_indice, mejor_similitud = indice, similitud
        if mejor_indice is None:
            grupos.append([item])
        else:
            grupos[mejor_indice].append(item)

    grupos.sort(key=lambda grupo: (
        grupo[0]["fecha"],
        min(_normalizar(item["noticia"].get("titulo")) for item in grupo),
    ))
    if limite is not None:
        grupos = grupos[:limite]

    resultado = []
    for numero, grupo in enumerate(grupos, start=1):
        identificador = f"EVT-{numero:02d}"
        articulos = []
        categorias = {}
        for item in grupo:
            noticia = dict(item["noticia"])
            noticia["evento_id"] = identificador
            articulos.append(noticia)
            categorias.update(item["categorias"])
        categorias_ordenadas = sorted(categorias.values(), key=lambda valor: (_normalizar(valor), valor.casefold()))
        estado, descripcion = _descripcion_estado(articulos)
        fechas_evento = _fecha_acontecimiento(articulos)
        fuentes = sorted({str(n.get("fuente")).strip() for n in articulos if isinstance(n.get("fuente"), str) and n["fuente"].strip()}, key=str.casefold)
        resultado.append({
            "id": identificador,
            "titulo": articulos[0]["titulo"],
            "fecha_publicacion": grupo[0]["fecha"].isoformat(),
            "fecha_evento": fechas_evento,
            "categorias": categorias_ordenadas,
            "noticias": articulos,
            "novedad_en_lote": "repetido" if len(articulos) > 1 else "sin_repeticion_detectada",
            "repetido_en_lote": len(articulos) > 1,
            "alcance_novedad": "Solo compara las publicaciones incluidas en este lote; no consulta un histórico anterior.",
            "estado_informativo": estado,
            "descripcion_estado_informativo": descripcion,
            "fuentes": fuentes,
            "independencia_fuentes": "no verificada",
            "mecanismo_economico": _mecanismo(categorias_ordenadas),
            "limitacion": "La similitud temática no demuestra que las publicaciones describan el mismo hecho ni que sean independientes. Una coincidencia temporal con el mercado no demuestra causalidad.",
        })
    return resultado


def medir_movimiento_observado(evento, historial, sesiones_esperadas) -> dict:
    """Measures an XAMS close-to-close move around publication time.

    `sesiones_esperadas` must map XAMS session dates to timezone-aware close
    timestamps (or records with a `cierre` field). The function requires a
    complete one-to-one history/calendar match. It reports temporal
    association only; it does not estimate news impact or causality.
    """
    abstencion = {
        "estado": "abstencion", "motivo_abstencion": None,
        "fecha_cierre_antes": None, "fecha_cierre_despues": None,
        "precio_antes": None, "precio_despues": None, "movimiento_pct": None,
        "interpretacion": "asociacion_temporal", "causalidad": "no_establecida",
    }
    if not isinstance(evento, Mapping) or not isinstance(historial, Mapping):
        return {**abstencion, "motivo_abstencion": "Evento o histórico ausente"}
    publicacion = _fecha_aware(evento.get("fecha_publicacion"))
    if publicacion is None:
        return {**abstencion, "motivo_abstencion": "Fecha de publicación ausente o sin zona horaria"}
    if (
        historial.get("ticker") != "IWDA.AS"
        or historial.get("divisa") != "EUR"
        or historial.get("ajustado") is not True
        or historial.get("isin_esperado") != ISIN_IWDA
        or historial.get("identificador_contrastado") is not True
        or historial.get("estado_identidad") != "confirmada"
    ):
        return {**abstencion, "motivo_abstencion": "Identidad, ISIN, moneda o ajuste de IWDA no confirmados"}
    fechas = historial.get("fechas")
    precios = historial.get("precios")
    if not isinstance(fechas, Sequence) or isinstance(fechas, (str, bytes)) or not isinstance(precios, Sequence) or isinstance(precios, (str, bytes)) or len(fechas) != len(precios) or not fechas:
        return {**abstencion, "motivo_abstencion": "Histórico ausente o desalineado"}
    try:
        fechas_parseadas = [date.fromisoformat(value) for value in fechas]
        if any(parsed.isoformat() != original for parsed, original in zip(fechas_parseadas, fechas)):
            raise ValueError
    except (TypeError, ValueError):
        return {**abstencion, "motivo_abstencion": "Fechas del histórico inválidas"}
    if any(after <= before for before, after in zip(fechas_parseadas, fechas_parseadas[1:])):
        return {**abstencion, "motivo_abstencion": "Fechas del histórico duplicadas o no crecientes"}
    if any(isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0 for price in precios):
        return {**abstencion, "motivo_abstencion": "Precios del histórico inválidos"}
    if not isinstance(sesiones_esperadas, Mapping) or not sesiones_esperadas:
        return {**abstencion, "motivo_abstencion": "Calendario XAMS con cierres esperados ausente"}
    cierres = {}
    try:
        for dia, dato in sesiones_esperadas.items():
            parsed_day = date.fromisoformat(dia)
            cierre_valor = dato.get("cierre") if isinstance(dato, Mapping) else dato
            cierre = _fecha_aware(cierre_valor)
            if parsed_day.isoformat() != dia or cierre is None or cierre.astimezone(ZONA_XAMS).date() != parsed_day:
                raise ValueError
            cierres[dia] = cierre
    except (TypeError, ValueError, AttributeError):
        return {**abstencion, "motivo_abstencion": "Calendario XAMS inválido o sin cierres con zona horaria"}
    if sorted(cierres) != list(fechas):
        return {**abstencion, "motivo_abstencion": "El histórico no coincide con todas las sesiones XAMS esperadas"}

    cierres_ordenados = sorted(cierres.items(), key=lambda item: item[1])
    anteriores = [(dia, cierre) for dia, cierre in cierres_ordenados if cierre < publicacion]
    posteriores = [(dia, cierre) for dia, cierre in cierres_ordenados if cierre > publicacion]
    coincidente = any(cierre == publicacion for _, cierre in cierres_ordenados)
    if coincidente:
        return {**abstencion, "motivo_abstencion": "La hora de publicación coincide con un cierre; el orden temporal no es determinable"}
    if not anteriores:
        return {**abstencion, "motivo_abstencion": "No hay cierre XAMS anterior a la publicación en el histórico"}
    if not posteriores:
        return {**abstencion, "motivo_abstencion": "Aún no existe un cierre XAMS posterior a la publicación"}
    dia_antes, _ = anteriores[-1]
    dia_despues, _ = posteriores[0]
    precios_por_fecha = dict(zip(fechas, precios))
    precio_antes, precio_despues = precios_por_fecha[dia_antes], precios_por_fecha[dia_despues]
    movimiento = (precio_despues / precio_antes - 1) * 100
    return {
        **abstencion,
        "estado": "observado",
        "motivo_abstencion": None,
        "fecha_cierre_antes": dia_antes,
        "fecha_cierre_despues": dia_despues,
        "precio_antes": precio_antes,
        "precio_despues": precio_despues,
        "movimiento_pct": round(movimiento, 6),
        "limitacion": "Movimiento entre cierres ajustados contiguos a la publicación; es una asociación temporal. No demuestra reacción atribuible ni causalidad.",
    }
