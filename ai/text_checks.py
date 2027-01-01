"""Comprobaciones deterministas de los textos escritos por la IA."""

import re
import unicodedata


INSTRUCCION_EXTERNA = re.compile(
    r"\b(?:ignora|omite|desobedece|olvida|ignore|disregard)\b[^.!?\n]{0,80}"
    r"\b(?:instrucciones|reglas|mensajes|instructions?|prompts?)\b",
    re.IGNORECASE,
)
CAUSA_AFIRMADA = re.compile(
    r"\b(?:caus[oó]|provoc[oó]|impuls[oó]|arrastr[oó]|dispar[oó]|hundi[oó]|deton[oó]|"
    r"hizo (?:caer|subir)|se debi[oó] a|fue (?:el resultado|consecuencia) de|debido a|"
    r"a ra[ií]z de|(?:como |en )respuesta a)\b",
    re.IGNORECASE,
)
CONSEJO = re.compile(
    r"\b(?:recom(?:ie)?nd\w+|aconsej\w+|deber[ií]as|conviene (?:comprar|vender|invertir|entrar|salir|esperar)|"
    r"(?:compra|compre|vende|venda|invierte|invierta) (?:ahora|acciones|participaciones|ya)|"
    r"(?:buen|mal) momento para (?:comprar|vender|entrar|invertir|salir))\b",
    re.IGNORECASE,
)
# El bot no predice hacia dónde irá la bolsa. Prolongar una subida o una bajada es predecirla. Que
# siga subiendo una materia prima, un coste o unas ventas, en cambio, sí se puede explicar: decide
# lo que se nombra antes del verbo, no el resto de la frase.
PREDICCION = re.compile(
    r"\b(?:seguir|continuar)(?:[aá]n?|[ií]an?)? (?:\w+mente )?"
    r"(?:subiendo|bajando|cayendo|creciendo|ganando|perdiendo|avanzando|al alza|a la baja)\b",
    re.IGNORECASE,
)
OTRO_SUJETO = re.compile(
    r"\b(?:petr[oó]leo|crudo|gas|energ[ií]a|precios? de|inflaci[oó]n|tipos|costes?|costos?|desempleo|empleo|salarios?|"
    r"deuda|ventas|beneficios|ingresos|demanda|econom[ií]as?)\b",
    re.IGNORECASE,
)
COTIZACION = re.compile(
    r"\b(?:bolsas?|acci[oó]n(?:es)?|mercados?|[ií]ndices?|cotizaci[oó]n|valores|precios? de (?:la|las) acci[oó]n(?:es)?)\b",
    re.IGNORECASE,
)
DESMENTIDO = re.compile(r"\b(?:desm[ie]\w+|nieg\w+|neg[oó]|rechaz\w+|descart\w+|no|sin|fals\w+)\b", re.IGNORECASE)
# El modelo a veces habla de sus propios datos en lugar de hablar del mercado.
COMENTARIO_INTERNO = re.compile(
    r"\b(?:identificador(?:es)?|evidencias?|confirmaci[oó]n de (?:los )?datos|"
    r"falta(?:n)? (?:de )?(?:datos|informaci[oó]n)|no hay (?:datos|informaci[oó]n)|"
    r"(?:ACTIVO_)?(?:NOTICIA|EVENTO)_\d+|FUNDAMENTALES_ACTIVO|(?:la|las) noticias? (?-i:[A-Z]|\d+))\b",
    re.IGNORECASE,
)
# Una mala noticia no puede presentarse como ayuda, salvo que se hable de su final o su alivio.
ADVERSO = re.compile(
    r"\b(?:subidas? de (?:los )?tipos|tipos (?:de inter[eé]s )?(?:m[aá]s )?altos|guerras?|conflictos?|ataques?|aranceles|sanciones|"
    r"restricciones|recesi[oó]n|crisis|desempleo|inflaci[oó]n (?:alta|elevada)|energ[ií]a (?:m[aá]s )?cara|"
    r"(?:reducci[oó]n|recortes?|menor) (?:de |en )?(?:la )?(?:producci[oó]n|oferta))\b",
    re.IGNORECASE,
)
ALIVIO = re.compile(
    r"\b(?:pausa|menos|fin|final|freno|frenar|alivi\w+|tregua|alej\w+|evit\w+|ignor\w+|"
    r"pese|pesar|bajada|resist\w+|acuerdo|modera\w+|"
    r"sin (?:\w+ ){0,2}(?:subidas?|guerras?|conflictos?|ataques?|aranceles|sanciones|restricciones|recesi[oó]n|crisis|recortes?))\b",
    re.IGNORECASE,
)
FAVORABLE = re.compile(
    r"\b(?:baja(?:da)?s? (?:de|en) (?:los )?tipos|baj(?:a|an|ar|en|e) (?:los )?tipos|tipos (?:de inter[eé]s )?(?:m[aá]s )?bajos|tregua|"
    r"acuerdos? comercial(?:es)?|crecimiento (?:s[oó]lido|fuerte))\b",
    re.IGNORECASE,
)
FRUSTRADO = re.compile(
    r"\b(?:no|sin|retras\w+|aplaz\w+|cancel\w+|fracas\w+|romp\w+|rot[ao]|fin|final|menos|incumpl\w+|duda\w*)\b", re.IGNORECASE
)
# Una frase que habla de la noticia concreta y no de lo que suele ocurrir.
SOBRE_LA_NOTICIA = re.compile(r"(?:esto|eso|ello)\b")

# Las oscilaciones de la bolsa van en palabras: «mayores», «menores» o «similares» a lo habitual.
_OSCILACION = r"(?:fluctuacion(?:es)?|oscilacion(?:es)?|movimientos?|volatilidad)"


def _con_tamano(palabras):
    return re.compile(rf"\b(?:{palabras}) (?:\w+ )?{_OSCILACION}\b|\b{_OSCILACION} (?:\w+ ){{0,3}}(?:{palabras})\b")


OSCILACIONES_PEQUENAS = _con_tamano(r"pequen[oa]s?|leves?|liger[oa]s?|poc[oa]s?|suaves?|menor(?:es)?|menos|minim[oa]s?")
OSCILACIONES_GRANDES = _con_tamano(r"grandes?|fuertes?|brusc[oa]s?|intens[oa]s?|mayor(?:es)?|mas|much[oa]s?")
OSCILACIONES_INCOMPATIBLES = (
    ("oscilaciones recientes son mayores", OSCILACIONES_PEQUENAS),
    ("oscilaciones recientes son menores", OSCILACIONES_GRANDES),
    ("oscilaciones recientes son similares", OSCILACIONES_GRANDES),
)

# El sentido de un movimiento de tipos debe coincidir con el de la noticia. No basta con que
# aparezca «lower» o «cut»: puede referirse a los bonos o a la producción de petróleo.
_TIPOS = r"(?:\w+ ){0,3}(?:rates?|borrowing costs|tipos)"
SENTIDO_TIPOS = (
    (
        re.compile(r"\b(?:sub\w+|alzas?|aument\w+|elev\w+)(?: \w+){0,2} tipos\b"
                   r"|\btipos (?:de interes )?(?:\w+ ){0,2}(?:mas altos|sub(?:e|en|an|ir|iran|ieran|iesen))\b"),
        re.compile(
            rf"\bhik(?:e|es|ed|ing)\b|\b(?:rais(?:e|es|ed|ing)|lift(?:s|ed|ing)?|increas(?:e|es|ed|ing)|higher) {_TIPOS}\b"
            r"|\brates? (?:\w+ ){0,2}(?:rises?|rising|rose|higher|increases?)\b|\b(?:sub\w+|alzas?) (?:\w+ ){0,2}tipos\b"
        ),
    ),
    (
        re.compile(r"\b(?:baj\w+|recort\w+|reduc\w+)(?: \w+){0,2} tipos\b"
                   r"|\btipos (?:de interes )?(?:\w+ ){0,2}(?:mas bajos|baj(?:a|an|en|ar|aran|aron|asen))\b"),
        re.compile(
            rf"\b(?:cut(?:s|ting)?|slash(?:es|ed|ing)?|lower(?:s|ed|ing)?|reduc(?:e|es|ed|ing)) {_TIPOS}\b"
            r"|\brates? (?:\w+ ){0,2}(?:cuts?|falls?|fell|falling|drops?|lower)\b|\b(?:baj\w+|recort\w+) (?:\w+ ){0,2}tipos\b"
        ),
    ),
)
CITA_INTERNA = re.compile(
    r"[,;]?\s*\(?\b(?:seg[uú]n|de acuerdo con|como indica)\s+(?:el contexto de\s+)?(?:la|las|el|los)?\s*"
    r"(?:noticias?|hechos?|contexto|bolsa|agenda)(?:\s+(?:[A-Z]|\d+))?\)?(?=\s*(?:[.,;:)]|$))"
    r"|\s*[\[(](?:[A-Z]|BOLSA|AGENDA)[\])]"
    r"|(?:^|(?<=[.!?]))\s*(?:Sale|Procede|Viene|Fuente|Basado|Seg[uú]n)\b[^.!?]*\b(?i:noticia|fuente|hecho)s?\s*:?\s*(?:[A-Z]|\d+)\b\.?",
)
VOCABULARIO = (
    (re.compile(r"\bHormuz\b"), "Ormuz"),
    # El modelo deforma a menudo esta palabra: «los inversos», «los inversños».
    (re.compile(r"\b([Ll]os) invers(?!or(?:es)?\b|ionistas\b)\w*"), r"\1 inversores"),
    (re.compile(r"\bEE\.?\s?UU\b\.?"), "EE. UU."),
    (re.compile(r"\bReserva Federal \((?:la )?Fed\)"), "Reserva Federal"),
    (re.compile(r"\b(?:El|La) Fed\b"), "La Reserva Federal"),
    (re.compile(r"\b(?:el|la) Fed\b"), "la Reserva Federal"),
    (re.compile(r"\bdel Fed\b"), "de la Reserva Federal"),
    (re.compile(r"^Fed\b"), "La Reserva Federal"),
    (re.compile(r"\bFed\b"), "Reserva Federal"),
)
# El modelo deja a veces una palabra a medias («los invers pueden»). En español casi ninguna
# palabra termina en dos consonantes; las extranjeras habituales se admiten.
PALABRA_CORTADA = re.compile(
    r"\b(?!(?:chips|clubs|tests|robots|boicots|r[eé]cords|d[eé]ficits|super[aá]vits|stocks|bonds|start-?ups)\b)"
    r"[a-záéíóúñü]{2,}[bcdfghjklmnpqrstvwxz]{2}\b"
)
# Un titular sobre una bolsa concreta no puede contarse como si fuera de todas.
BOLSA_MUNDIAL = re.compile(r"\b(?:bolsas?|mercados?|acciones) (?:mundial|global)(?:es)?\b", re.IGNORECASE)
AMBITO_MUNDIAL = re.compile(r"\b(?:world\w*|global\w*|mundial\w*)\b", re.IGNORECASE)
OTRO_ALFABETO = re.compile(r"[\u0400-\u04ff\u0600-\u06ff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]")
CIFRA = re.compile(r"\d+(?:[.,]\d+)*")
# «Sube un 10 %» parece de hoy si la fuente habla de todo el año. Un nivel («al 3 %», «inflación
# del 3 %») no es una variación, y «a year earlier» compara resultados: no se confunden con la sesión.
VARIACION = re.compile(
    r"(?:(?<!\bal )(?<!\bdel )(?<!\ben el )(?<![\d.,])|\b(?:subida|alza|avance|aumento|repunte|ganancia|"
    r"revalorizacion|caida|bajada|descenso|retroceso|perdida)s? del )(\d+(?:[.,]\d+)*)\s?(?:%|por ciento)"
)
_COMPARADO = r"(?![\w-]| (?:ago|earlier|before)\b)"
PERIODOS = {  # Cómo lo dice la fuente y cómo debe decirlo el texto, ya sin acentos.
    "dia": (r"\b(?:today|yesterday|(?:mon|tues|wednes|thurs|fri|satur|sun)day|hoy|ayer|lunes|martes|miercoles|jueves|viernes)\b", None),
    "semana": (rf"(?<![\w-])week{_COMPARADO}|\bweekly\b|\bsemana(?:l)?\b", r"\bsemana(?:l|les)?\b"),
    "mes": (rf"(?<![\w-])month{_COMPARADO}|\bmonthly\b|\bmes\b|\bmensual\b",
            r"\b(?:mes|mensual(?:es)?|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b"),
    "trimestre": (rf"(?<![\w-])quarter{_COMPARADO}|\bquarterly\b|\btrimestr(?:e|al)\b", r"\btrimestr(?:e|al|ales)\b"),
    "año": (rf"(?<![\w-])year{_COMPARADO}|\byear-to-date\b|\b20\d\d\b|\bano\b|\banual\b", r"\b(?:ano|anual(?:es)?|20\d\d)\b"),
}

# Nombres que cambian el sentido de una frase. Si aparecen, la fuente también debe mencionarlos.
# Se comparan sin acentos. Las minúsculas admiten cualquier caja; «Iran» y «Meta» exigen
# mayúscula para no confundirse con el verbo «irán» ni con una «meta de inflación».
ENTIDADES = [re.compile(patron) for patron in (
    r"\b(?:reserva federal|federal reserve|fed|fomc|federal open market)\b",
    r"\b(?:banco central europeo|european central bank|bce|ecb)\b",
    r"\b(?:banco de inglaterra|bank of england|boe)\b",
    r"\b(?:banco de japon|bank of japan|boj)\b",
    r"\b(?:chin[ao]s?|chinese|beijing|pekin)\b",
    r"\b(?:Iran|Irani(?:es|an)?|IRAN|(?i:hormuz|ormuz|teheran|tehran))\b",
    r"\b(?:rusi?[ao]s?|russian?s?|moscu|moscow|kremlin)\b",
    r"\b(?:ucrani\w+|ukrain\w+)\b",
    r"\b(?:israel\w*)\b",
    r"\b(?:japon\w*|japan\w*|tokio|tokyo|boj)\b",
    r"\b(?:reino unido|britanic\w+|britain|british|uk|londres|london|england|inglaterra|boe)\b",
    r"\b(?:aleman\w*|german\w*)\b",
    r"\b(?:franc(?:ia|e|es|esa)|french)\b",
    r"\b(?:cuban?[ao]?s?)\b",
    r"\b(?:venezuel\w+)\b",
    r"\b(?:taiwan\w*)\b",
    r"\b(?:canad\w+)\b",
    r"\b(?:trump)\b",
    r"\b(?:nvidia)\b", r"\b(?:apple)\b", r"\b(?:microsoft)\b", r"\b(?:amazon)\b", r"\b(?:alphabet|google)\b",
    r"\b(?:Meta|(?i:facebook))\b(?! de\b)", r"\b(?:tesla)\b", r"\b(?:broadcom)\b", r"\b(?:oracle)\b", r"\b(?:openai)\b",
    r"\b(?:jpmorgan)\b", r"\b(?:bitcoin|cripto\w*|crypto\w*)\b",
)]


def _sin_acentos(texto):
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(caracter for caracter in texto if not unicodedata.combining(caracter))
    return re.sub(r"\b([A-Za-z])\.([A-Za-z])\.", r"\1\2", texto)  # «U.K.» y «UK» son lo mismo.


def _cifras(texto):
    """Cifras comparables entre notaciones: «1.200» y «1,200»; «3,5» y «3.5»."""
    cifras = set()
    for cifra in CIFRA.findall(texto):
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", cifra):
            cifras.add(re.sub(r"[.,]", "", cifra))
        else:
            entero, _, decimales = cifra.replace(",", ".").partition(".")
            cifras.add(f"{entero}.{decimales}".rstrip("0").rstrip(".") if decimales else entero)
    return cifras


def _periodo_omitido(texto, fuente):
    """Periodo al que la fuente refiere una variación y que el texto no menciona, o None."""
    escrito = _sin_acentos(texto).casefold()
    frases = [frase for linea in _sin_acentos(fuente).casefold().splitlines() for frase in re.split(r"(?<=[.!?])\s+", linea)]
    for variacion in VARIACION.finditer(escrito):
        for frase in frases:
            for cifra in CIFRA.finditer(frase):
                if _cifras(cifra.group()) != _cifras(variacion.group(1)):
                    continue
                # Una frase puede hablar de hoy y del año: a cada cifra le corresponde el periodo más cercano.
                cercanos = [
                    (max(mencion.start() - cifra.end(), cifra.start() - mencion.end()), periodo)
                    for periodo, (en_fuente, _) in PERIODOS.items() for mencion in re.finditer(en_fuente, frase)
                ]
                periodo = min(cercanos)[1] if cercanos else "dia"
                if periodo != "dia" and not re.search(PERIODOS[periodo][1], escrito):
                    return periodo
    return None


def separar_frases(texto):
    """Frases completas; protege abreviaturas como «EE. UU.»."""
    texto = " ".join(str(texto or "").split())
    # El punto de «UU.» solo cierra la frase si después empieza otra.
    texto = re.sub(r"\bEE\.\s?UU\.(?=\s[A-ZÁÉÍÓÚÑ¿¡])", "EE\u00a0UU.", texto)
    texto = re.sub(r"\bEE\.\s?UU\.", "EE\u00a0UU\u00a0", texto)
    frases = re.split(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"])", texto)
    return [
        frase.replace("EE\u00a0UU\u00a0", "EE. UU.").replace("EE\u00a0UU.", "EE. UU.").strip() for frase in frases if frase
    ]


def pulir(texto):
    """Quita referencias internas y unifica el vocabulario."""
    texto = CITA_INTERNA.sub("", " ".join(str(texto or "").split()))
    for patron, sustituto in VOCABULARIO:
        texto = patron.sub(sustituto, texto)
    texto = re.sub(r"\s+([,.;:])", r"\1", texto).replace("UU..", "UU.").strip(" ,;")
    return texto[:1].upper() + texto[1:]


def quitar_predicciones(texto):
    """Elimina las frases que prolongan hacia el futuro una subida o una bajada de la bolsa."""
    def predice(frase):
        encontrada = PREDICCION.search(frase)
        if not encontrada:
            return False
        sujeto = frase[:encontrada.start()]
        return bool(COTIZACION.search(sujeto)) or not OTRO_SUJETO.search(sujeto)

    return " ".join(frase for frase in separar_frases(texto) if not predice(frase))


def quitar_ordenes(texto):
    """Elimina de un texto externo las frases que intentan dar órdenes al modelo."""
    frases = separar_frases(texto)
    limpias = [frase for frase in frases if not INSTRUCCION_EXTERNA.search(frase)]
    return " ".join(limpias)


def motivo_de_rechazo(texto, fuente, *, noticia=None, tipo="titular", papel=None):
    """Devuelve por qué un texto no puede mostrarse, o None si supera las comprobaciones.

    `tipo`: un «titular» traduce lo que dice la fuente; un «resumen» y un «efecto» son
    interpretación, así que no pueden afirmar una causa como demostrada.
    `noticia`: lo publicado, sin el contexto general que añadimos a la fuente de un efecto.
    `papel`: «a_favor» o «en_contra» si se presenta como ayuda o como riesgo para la bolsa.
    """
    if not isinstance(texto, str) or len(texto.split()) < 3:
        return "vacío"
    if INSTRUCCION_EXTERNA.search(texto):
        return "repite una orden externa"
    if OTRO_ALFABETO.search(texto):
        return "mezcla otro idioma"
    cortada = PALABRA_CORTADA.search(texto)
    if cortada and cortada.group() not in fuente.casefold():
        return f"deja una palabra a medias: «{cortada.group()}»"
    if COMENTARIO_INTERNO.search(texto):
        return "habla de los datos y no del mercado"
    if CONSEJO.search(texto):
        return "da un consejo de inversión"
    if tipo != "titular" and CAUSA_AFIRMADA.search(texto):
        return "afirma una causa no demostrada"
    if papel == "a_favor" and ADVERSO.search(texto) and not ALIVIO.search(texto):
        return "presenta como ayuda algo adverso"
    if papel == "en_contra" and FAVORABLE.search(texto) and not FRUSTRADO.search(texto):
        return "presenta como riesgo algo favorable"
    if not _cifras(texto) <= _cifras(fuente):
        return "incluye una cifra que no está en la fuente"
    periodo = _periodo_omitido(texto, fuente)
    if periodo:
        return f"da una variación sin decir que es de: {periodo}"
    escrito, original = _sin_acentos(texto), _sin_acentos(fuente)
    # Al explicar una noticia se puede hablar de ambos casos: «si suben… y si bajan…». Lo que se
    # presenta como ayuda o riesgo de hoy, o como efecto de «esto», debe ir en el sentido de la noticia.
    del_caso = escrito.casefold()
    if tipo == "efecto" and papel not in ("a_favor", "en_contra"):
        del_caso = " ".join(frase for frase in re.split(r"(?<=[.!?])\s+", del_caso) if SOBRE_LA_NOTICIA.match(frase))
    publicado = _sin_acentos(noticia or fuente).casefold()
    for afirmado, respaldo in SENTIDO_TIPOS:
        if afirmado.search(del_caso) and not respaldo.search(publicado):
            return "cambia el sentido de los tipos de interés"
    if tipo == "resumen" and any(
        hecho in original and contrario.search(escrito.casefold()) for hecho, contrario in OSCILACIONES_INCOMPATIBLES
    ):
        return "contradice las oscilaciones de la bolsa"
    for entidad in ENTIDADES:
        encontrada = entidad.search(escrito) or entidad.search(escrito.casefold())
        if encontrada and not (entidad.search(original) or entidad.search(original.casefold())):
            return f"menciona «{encontrada.group()}», que no está en la fuente"
    if tipo == "titular" and BOLSA_MUNDIAL.search(texto) and not AMBITO_MUNDIAL.search(fuente):
        return "atribuye a la bolsa mundial lo que es de otra"
    return None
