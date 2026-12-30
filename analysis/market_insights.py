"""Selecciona y describe lo que muestra `!act`, sin depender de Discord ni de la IA."""

import math
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from ai.text_checks import INSTRUCCION_EXTERNA
from analysis.news_analysis import categoria_principal, eliminar_duplicados
from analysis.source_validation import obtener_fecha, url_publica_valida


MADRID = ZoneInfo("Europe/Madrid")
VENTANA_NOTICIAS = timedelta(days=7)
VENTANA_EVENTOS = timedelta(days=31)
MAX_NOTICIAS = 3
MAX_EVENTOS = 3
MAX_RETRASO_BOLSA = timedelta(days=4)

# Por qué cada tema importa a quien invierte en la bolsa mundial. La IA lo usa como base para
# explicar cada noticia y se muestra tal cual cuando su explicación no es fiable.
MECANISMOS = {
    "Politica monetaria": "Si los tipos suben, financiarse cuesta más y las bolsas suelen resentirse; si bajan, ocurre lo contrario.",
    "Inflacion": "Una inflación alta encarece los costes de las empresas y puede mantener altos los tipos de interés.",
    "Economia global": "Si la economía crece, las empresas venden más; si se frena, sus beneficios se resienten.",
    "Empleo": "Un empleo fuerte sostiene el consumo, pero puede retrasar las bajadas de tipos.",
    "Energia": "Una energía más cara aumenta los costes de empresas y familias y alimenta la inflación.",
    "Mercados financieros": "El ánimo general de los inversores mueve a la vez a la mayoría de las bolsas.",
    "Grandes empresas": "Las mayores empresas pesan mucho en el índice mundial, así que sus movimientos se notan.",
    "Resultados empresariales": "Los beneficios de las empresas son lo que sostiene las cotizaciones a largo plazo.",
    "Tecnologia": "La tecnología es el sector que más pesa en el índice mundial.",
    "Geopolitica": "Los conflictos y las barreras comerciales pueden encarecer la energía, frenar los suministros y aumentar la cautela de los inversores.",
    "Divisas y materias primas": "Cuando los bonos rinden más, compiten con la bolsa; y los cambios de divisa alteran el valor en euros.",
    "Estabilidad financiera": "Los problemas en los bancos o en el crédito pueden extenderse al resto de la economía.",
    "Valoracion e inversion": "Cuanto más caras están las acciones, más dependen de que los beneficios cumplan lo esperado.",
}

# Variación (%) a partir de la cual un movimiento deja de ser «casi nulo», «leve» o «claro».
UMBRALES = {"sesion": (0.15, 0.75, 1.5), "semana": (0.3, 1.5, 3), "mes": (0.5, 3, 6)}


def numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


# NOTICIAS

def publicaciones_aptas(evidencias, corte):
    """Noticias recientes, enlazables y de un acontecimiento distinto cada una, por relevancia."""
    if corte is None:
        return []

    aptas = []
    for evidencia in evidencias:
        fecha = obtener_fecha(evidencia.get("fecha"))
        titulo = evidencia.get("titulo")
        if (
            evidencia.get("id", "").startswith("NOTICIA_")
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

    resultado, eventos = [], set()
    for evidencia in eliminar_duplicados(aptas):
        evento = evidencia.get("evento_id")
        if evento and evento in eventos:
            continue
        eventos.add(evento)
        resultado.append(evidencia)
    return resultado


def mecanismo(publicacion):
    return MECANISMOS.get(categoria_principal(publicacion), MECANISMOS["Mercados financieros"])


def elegir_noticias(publicaciones, importancia=None, maximo=MAX_NOTICIAS):
    """Las más importantes y de temas distintos; un tema solo se repite para completar con otra Alta.

    `importancia` asigna a cada ID «Alta», «Media», «Baja» u «Opinión»; las dos últimas se
    descartan. Sin ella se respeta el orden de relevancia y no se repiten temas.
    """
    if importancia is None:
        altas, medias = list(publicaciones), []
    else:
        altas, medias = ([p for p in publicaciones if importancia.get(p["id"]) == nivel] for nivel in ("Alta", "Media"))

    elegidas, repetidas, temas = [], [], set()
    for publicacion in altas + medias:
        tema = categoria_principal(publicacion)
        if tema not in temas:
            temas.add(tema)
            elegidas.append(publicacion)
        elif importancia is not None and publicacion in altas:
            repetidas.append(publicacion)
    return (elegidas + repetidas)[:maximo]


# AGENDA

def proximos_eventos(evidencias, ahora, maximo=MAX_EVENTOS):
    """Próximas citas en orden; si no caben todas, se conservan las de impacto alto."""
    if ahora is None:
        return []

    local = ahora.astimezone(MADRID)
    eventos = []
    for evidencia in evidencias:
        if (
            not evidencia.get("id", "").startswith("EVENTO_")
            or not evidencia.get("nombre")
            or not url_publica_valida(evidencia.get("enlace"))
        ):
            continue
        if evidencia.get("hora_confirmada") is False:
            try:
                dia = date.fromisoformat(evidencia.get("fecha", ""))
            except (TypeError, ValueError):
                continue
            # Sin hora, una cita de hoy puede haber ocurrido ya.
            if dia <= local.date():
                continue
            momento, con_hora = datetime.combine(dia, time.max, MADRID), False
        else:
            fecha = obtener_fecha(evidencia.get("fecha"))
            if fecha is None or fecha <= ahora:
                continue
            momento, con_hora = fecha.astimezone(MADRID), True
        if momento - local <= VENTANA_EVENTOS:
            eventos.append({
                "id": evidencia["id"], "nombre": evidencia["nombre"], "momento": momento, "con_hora": con_hora,
                "enlace": evidencia["enlace"], "impacto": evidencia.get("impacto_potencial"),
            })

    eventos.sort(key=lambda evento: (evento["impacto"] != "Alto", evento["momento"]))
    return sorted(eventos[:maximo], key=lambda evento: evento["momento"])


# HECHOS EN PALABRAS

def describir_movimiento(variacion, periodo):
    """Convierte una variación en palabras: así la IA no tiene cifras que copiar o alterar."""
    if not numero(variacion):
        return None
    nulo, leve, claro = UMBRALES[periodo]
    tamano = abs(variacion)
    if tamano < nulo:
        return "apenas cambia"
    verbo = "sube" if variacion > 0 else "baja"
    if tamano < leve:
        return f"{verbo} ligeramente"
    return f"{verbo} de forma clara" if tamano < claro else f"{verbo} con fuerza"


def dia(valor):
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def bolsa_vigente(tendencias):
    """Rentabilidades de la bolsa que llegan hasta la última sesión esperada, y su fecha final.

    Se admite un retraso corto del proveedor, que el informe declara; más allá, el dato ya
    no describe «la última semana» y no se usa.
    """
    esperada = dia((tendencias or {}).get("ultima_sesion_esperada"))
    vigentes = {
        periodo: datos
        for periodo, datos in ((tendencias or {}).get("rentabilidades") or {}).items()
        if numero(datos.get("variacion")) and dia(datos.get("fecha_base")) and dia(datos.get("fecha_final"))
        and esperada and timedelta(0) <= esperada - dia(datos["fecha_final"]) <= MAX_RETRASO_BOLSA
    }
    finales = {dia(datos["fecha_final"]) for datos in vigentes.values()}
    return vigentes, max(finales, default=None), esperada


def comparar_volatilidad(tendencias):
    if not bolsa_vigente(tendencias)[0]:
        return None
    reciente, habitual = tendencias.get("volatilidad_anualizada"), tendencias.get("volatilidad_ultimo_ano")
    if not (numero(reciente) and numero(habitual) and habitual > 0):
        return None
    if reciente > habitual * 1.15:
        return "mayores de lo habitual"
    return "menores de lo habitual" if reciente < habitual * 0.85 else "similares a las habituales"


def empresas_destacadas(empresas, corte, maximo=3):
    """Empresas que más suman y más restan al índice, y la sesión a la que corresponden."""
    periodo = (empresas or {}).get("periodo_analizado") or []
    sesion = dia(periodo[-1]) if periodo else None
    if sesion is None or corte is None or not timedelta(0) <= corte.date() - sesion <= VENTANA_NOTICIAS:
        return None, [], []

    def nombres(clave, signo):
        return [
            nombre_empresa(empresa["nombre"])
            for empresa in (empresas or {}).get(clave) or []
            if numero(empresa.get("contribucion_pp")) and empresa["contribucion_pp"] * signo > 0
        ]
    suman, restan = nombres("mayores_subidas", 1), nombres("mayores_bajadas", -1)
    return sesion, list(dict.fromkeys(suman))[:maximo], list(dict.fromkeys(restan))[:maximo]


NOMBRES_EMPRESAS = {
    "NVIDIA": "Nvidia", "APPLE": "Apple", "MICROSOFT": "Microsoft", "AMAZON": "Amazon", "ALPHABET": "Alphabet",
    "META": "Meta", "BROADCOM": "Broadcom", "TESLA": "Tesla", "JPMORGAN": "JPMorgan", "VISA": "Visa",
    "BERKSHIRE": "Berkshire Hathaway",
}


def nombre_empresa(nombre):
    clave = nombre.upper().replace(".", " ").split()[0]
    return NOMBRES_EMPRESAS.get(clave, nombre.title())


def _enumerar(nombres):
    return nombres[0] if len(nombres) == 1 else f"{', '.join(nombres[:-1])} y {nombres[-1]}"


def hechos_en_palabras(informe, eventos):
    """Situación de la bolsa y agenda, sin cifras, para que la IA las interprete."""
    hechos = {}
    tendencias = informe.get("tendencias") or {}
    rentabilidades, _, _ = bolsa_vigente(tendencias)
    movimientos = [
        f"{movimiento} en {plazo}"
        for plazo, movimiento in (
            ("la última semana", describir_movimiento((rentabilidades.get("semanal") or {}).get("variacion"), "semana")),
            ("el último mes", describir_movimiento((rentabilidades.get("mensual") or {}).get("variacion"), "mes")),
        )
        if movimiento
    ]
    frases = []
    if movimientos:
        frases.append(f"La bolsa mundial {_enumerar(movimientos)}.")
    if oscilaciones := comparar_volatilidad(tendencias):
        frases.append(f"Sus oscilaciones recientes son {oscilaciones}.")
    if frases:
        hechos["BOLSA"] = " ".join(frases)
    if eventos:
        hechos["AGENDA"] = f"Próximas citas económicas: {_enumerar([evento['nombre'] for evento in eventos])}."
    return hechos
