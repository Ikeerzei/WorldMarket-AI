"""Conservative lexical labels for rumor mentions in untrusted headlines."""

import re
import unicodedata


_RUMOR = re.compile(
    r"\b(?:rumou?r|rumors?|speculation|speculative|unconfirmed|allegedly|reportedly|alleged|"
    r"se rumorea|presuntamente|supuestamente|sin confirmar|no confirmado)\b"
)
_DENIAL_BEFORE = re.compile(
    r"\b(?:desmient\w*|nieg\w*|deny|denies|denied|debunk\w*|dismiss\w*|refut\w*)"
    r"(?:\W+\w+){0,5}\W+(?:rumou?r|rumors?|speculation|speculative)\b"
)
_DENIAL_AFTER = re.compile(
    r"\b(?:rumou?r|rumors?|speculation|speculative)"
    r"(?:\W+\w+){0,5}\W+(?:desmentid\w*|negad\w*|denied|debunk\w*|dismissed|refuted)\b"
)
_AFIRMACION = re.compile(r"\b(?:confirm\w*|announc\w*|plan\w+ to|will|agreed to|has agreed to|is acquiring|acquir\w*)\b")
_NEGACION = re.compile(
    r"\b(?:deni\w*|never|false|refut\w*|"
    r"not (?:approved|planning|planned|agreed|confirm\w*|announc\w*|consider\w*|happen\w*|occur\w*|true)|"
    r"no (?:plans?|agreement|deal|acquisition|approval)|has not (?:approved|planned|agreed|confirmed|announced)|"
    r"did not (?:approve|plan|agree|confirm|announce))\b"
)
_APOYO_EXPLICITO = re.compile(
    r"\b(?:confirm\w*|corroborat\w*|support\w*|back\w+ up|verified|verify|"
    r"found evidence (?:that|for))\b"
)
_ASUNTO_DISTINTO = re.compile(r"\b(?:separate|unrelated|distinct|different)\b")
_STOPWORDS_CONTRADICCION = {
    "a", "an", "the", "to", "of", "in", "on", "at", "by", "for", "and", "or", "is", "are", "was", "were",
    "has", "have", "had", "will", "not", "no", "never", "company", "says", "said", "confirms", "confirmed",
    "announces", "announced", "plans", "planned", "agreed", "deal", "rumor", "rumour",
}


def normalizar_texto_noticia(texto: object) -> str:
    normalizado = unicodedata.normalize("NFKD", str(texto or ""))
    normalizado = "".join(caracter for caracter in normalizado if not unicodedata.combining(caracter))
    return " ".join(re.findall(r"\w+", normalizado.casefold()))


def clasificar_mencion_rumor(*textos: object) -> str | None:
    """Return ``mencionado``, ``desmentido`` or None; never verify truth."""
    texto = normalizar_texto_noticia(" ".join(str(valor or "") for valor in textos))
    if not _RUMOR.search(texto):
        return None
    if _DENIAL_BEFORE.search(texto) or _DENIAL_AFTER.search(texto):
        return "desmentido"
    return "mencionado"


def detectar_contradiccion_titular_cuerpo(titulo: object, cuerpo: object) -> bool:
    """Detecta solo contradicciones explícitas de polaridad sobre términos comunes."""
    cabecera = normalizar_texto_noticia(titulo)
    texto = normalizar_texto_noticia(cuerpo)
    if not cabecera or not texto or not _AFIRMACION.search(cabecera) or not _NEGACION.search(texto):
        return False
    tokens_titulo = set(cabecera.split()) - _STOPWORDS_CONTRADICCION
    tokens_cuerpo = set(texto.split()) - _STOPWORDS_CONTRADICCION
    return len(tokens_titulo & tokens_cuerpo) >= 1


def clasificar_estado_afirmacion(titulo: object, cuerpo: object) -> str:
    """Etiqueta el estado de lo publicado, nunca la verdad objetiva de la afirmación."""
    if detectar_contradiccion_titular_cuerpo(titulo, cuerpo):
        return "disputado_o_contradictorio"
    mencion = clasificar_mencion_rumor(titulo, cuerpo)
    if mencion == "desmentido":
        return "negacion_comunicada"
    return "sin_verificar"


def evidencia_apoya_parcialmente(afirmacion: object, titulo: object, cuerpo: object) -> bool:
    """Exige lenguaje explícito de apoyo y términos compartidos con la afirmación."""
    texto = normalizar_texto_noticia(f"{titulo or ''} {cuerpo or ''}")
    if not texto or not _APOYO_EXPLICITO.search(texto):
        return False
    if (
        _NEGACION.search(texto)
        or _ASUNTO_DISTINTO.search(texto)
        or clasificar_mencion_rumor(titulo, cuerpo) is not None
    ):
        return False
    palabras_afirmacion = set(normalizar_texto_noticia(afirmacion).split()) - _STOPWORDS_CONTRADICCION
    palabras_evidencia = set(texto.split()) - _STOPWORDS_CONTRADICCION
    return len(palabras_afirmacion & palabras_evidencia) >= 2
