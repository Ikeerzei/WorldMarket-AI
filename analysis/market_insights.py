from datetime import date, datetime, time, timedelta
import math
import re
from zoneinfo import ZoneInfo

from ai.evidence_validation import INSTRUCCION_EXTERNA, validar_texto_con_evidencia
from analysis.news_analysis import eliminar_duplicados
from analysis.source_validation import obtener_fecha, url_publica_valida


MADRID = ZoneInfo("Europe/Madrid")
VENTANA_NOTICIAS = timedelta(days=7)
MAX_CLAVES = 4
EFECTO_POSIBLE = re.compile(r"^(?:pueden?|podr[ií]an?|es posible que)\b", re.I)
ATRIBUCION_DIRECTA = re.compile(
    r"\b(?:caus[oó]|provoc[oó]|impuls[oó]|arrastr[oó]|dispar[oó]|hund[ií]o|deton[oó]|"
    r"hizo (?:caer|subir)|se debi[oó] a|fue (?:el resultado|consecuencia) de|debido a|gracias a|"
    r"a ra[ií]z de|(?:como |en )respuesta a)\b",
    re.I,
)


def _clave(titulo, explicacion, fuentes, origen):
    return {"titulo": titulo, "explicacion": explicacion, "fuentes": fuentes, "origen": origen}


def _publicaciones(evidencias, corte):
    if corte is None:
        return []

    aptas = []
    for evidencia in evidencias:
        identificador = evidencia.get("id", "")
        fecha = obtener_fecha(evidencia.get("fecha"))
        titulo = evidencia.get("titulo")
        if (
            identificador.startswith("NOTICIA_")
            and evidencia.get("uso_evidencia") == "Actualidad financiera"
            and evidencia.get("categoria_fuente") in ("Publicacion institucional", "Medio financiero")
            and evidencia.get("relevancia") != "Baja"
            and evidencia.get("fuente")
            and isinstance(titulo, str) and not INSTRUCCION_EXTERNA.search(titulo)
            and url_publica_valida(evidencia.get("enlace"))
            and fecha is not None
            and corte - VENTANA_NOTICIAS <= fecha <= corte
        ):
            aptas.append(evidencia)
    return eliminar_duplicados(aptas)


def _proximo_evento(evidencias, corte):
    if corte is None:
        return None

    dia_corte = corte.astimezone(MADRID).date()
    candidatos = []
    for evidencia in evidencias:
        identificador = evidencia.get("id", "")
        if (
            not identificador.startswith("EVENTO_")
            or evidencia.get("impacto_potencial") != "Alto"
            or not evidencia.get("nombre")
            or not url_publica_valida(evidencia.get("enlace"))
        ):
            continue

        fecha = obtener_fecha(evidencia.get("fecha"))
        if evidencia.get("hora_confirmada") is True and fecha is not None and fecha > corte:
            local = fecha.astimezone(MADRID)
            candidatos.append((local.replace(tzinfo=None), local.strftime("%d/%m/%Y · %H:%M (Madrid)"), evidencia))
        elif evidencia.get("hora_confirmada") is False:
            try:
                dia = date.fromisoformat(evidencia.get("fecha", ""))
            except (TypeError, ValueError):
                continue
            if dia > dia_corte:
                candidatos.append((datetime.combine(dia, time.max), f"{dia:%d/%m/%Y} · hora por confirmar", evidencia))

    proximos = [item for item in candidatos if item[0].date() <= dia_corte + VENTANA_NOTICIAS]
    if proximos:
        _, fecha_visible, evento = min(proximos, key=lambda item: item[0])
        return _clave(evento["nombre"], f"Previsto para el {fecha_visible}.", [evento["id"]], "evento")
    return None


def _numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def _fecha_serie(valor):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


def _claves_datos(informe):
    tendencias = informe.get("tendencias") or {}
    mensual = (tendencias.get("rentabilidades") or {}).get("mensual") or {}
    fecha = _fecha_serie(mensual.get("fecha_final"))
    volatilidad = tendencias.get("volatilidad_anualizada")
    if tendencias.get("ticker") == "IWDA.AS" and fecha and _numero(volatilidad) and volatilidad >= 0:
        porcentaje = f"{volatilidad:.1f}".replace(".", ",")
        horizonte = "reciente" if mensual["fecha_final"] == tendencias.get("ultima_sesion_esperada") else "histórica"
        yield _clave(
            f"Volatilidad {horizonte} de IWDA",
            f"{porcentaje} % anualizada en las 20 sesiones hasta el {fecha:%d/%m/%Y}.",
            ["HISTORICO"],
            "dato",
        )

    fondo = informe.get("fidelity") or {}
    mercado = informe.get("mercado") or {}
    fecha_fondo = _fecha_serie(fondo.get("fecha_referencia"))
    fecha_etf = _fecha_serie(mercado.get("fecha_referencia"))
    if fecha_fondo and fecha_etf and fecha_fondo != fecha_etf:
        yield _clave(
            "Fidelity e IWDA tienen fechas distintas",
            "Las observaciones corresponden a fechas diferentes.",
            ["FONDO", "MERCADO"],
            "dato",
        )

    for identificador, nombre, serie in (("MERCADO", "IWDA", mercado), ("FONDO", "Fidelity", fondo)):
        base = _fecha_serie(serie.get("fecha_base"))
        precio = serie.get("valor_anterior")
        if not (base and _numero(precio) and precio > 0 and _numero(serie.get("variacion"))):
            continue
        importe = f"{precio:.4f}".replace(".", ",")
        yield _clave(
            f"Referencia previa de {nombre}",
            f"{importe} € en la serie del {base:%d/%m/%Y}.",
            [identificador],
            "dato",
        )


def construir_claves_mercado(informe):
    """Prioriza análisis respaldado; completa con publicaciones y observaciones atribuibles."""
    corte = obtener_fecha(informe.get("corte") or informe.get("inicio_consulta") or informe.get("fecha_generacion"))
    generacion = obtener_fecha(informe.get("fecha_generacion"))
    hora_eventos = max(corte, generacion) if corte and generacion else corte or generacion
    evidencias = informe.get("evidencias") or []
    publicaciones = _publicaciones(evidencias, corte)
    aptas = {publicacion["id"]: publicacion for publicacion in publicaciones}
    claves = []
    usadas = set()
    eventos_usados = set()

    def evento_compatible(referencias):
        eventos = {aptas[ref].get("evento_id") for ref in referencias if aptas[ref].get("evento_id")}
        return not eventos or (len(eventos) == 1 and not (eventos & eventos_usados))

    for clave in (informe.get("analisis_ia") or {}).get("claves_mercado", []):
        referencias = clave.get("fuentes") or []
        if not referencias or not all(ref in aptas and ref not in usadas for ref in referencias) or not evento_compatible(referencias):
            continue
        explicacion = validar_texto_con_evidencia(clave.get("explicacion"), aptas, referencias)
        # La noticia acredita que hubo una publicación. Su efecto en el índice sigue siendo una hipótesis.
        frases = re.split(r"(?<=[.!?…])\s+|[;:]\s*", explicacion) if explicacion else []
        if frases and all(EFECTO_POSIBLE.match(frase) and not ATRIBUCION_DIRECTA.search(frase) for frase in frases):
            titulo = aptas[referencias[0]]["titulo"]
            claves.append(_clave(titulo, explicacion, referencias, "ia"))
            usadas.update(referencias)
            eventos_usados.update(aptas[ref].get("evento_id") for ref in referencias if aptas[ref].get("evento_id"))
            if len(claves) == MAX_CLAVES:
                return claves

    for publicacion in publicaciones:
        if publicacion["id"] in usadas:
            continue
        evento_id = publicacion.get("evento_id")
        if evento_id and evento_id in eventos_usados:
            continue
        fecha = obtener_fecha(publicacion["fecha"]).astimezone(MADRID)
        tipo = "Publicación" if publicacion["categoria_fuente"] == "Publicacion institucional" else "Titular"
        claves.append(_clave(
            publicacion["titulo"],
            f"{tipo} de {publicacion['fuente']} · {fecha:%d/%m/%Y}. "
            "El titular no basta para confirmar su efecto en el índice.",
            [publicacion["id"]],
            "publicacion",
        ))
        if evento_id:
            eventos_usados.add(evento_id)
        if len(claves) == MAX_CLAVES:
            return claves

    evento = _proximo_evento(evidencias, hora_eventos)
    if evento:
        claves.append(evento)
    for clave in _claves_datos(informe):
        if len(claves) == MAX_CLAVES:
            break
        claves.append(clave)
    return claves
