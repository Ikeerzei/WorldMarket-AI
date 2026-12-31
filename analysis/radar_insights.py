"""Puntos a favor y en contra del activo de `!intact`, decididos por Python y escritos sin cifras.

La IA los usa como base y, si su texto no es fiable, se muestran tal cual.
"""

import re

from ai.text_checks import INSTRUCCION_EXTERNA
from analysis.market_insights import numero
from analysis.source_validation import obtener_fecha, url_publica_valida


MAX_NOTICIAS = 2

# Cómo aparece cada empresa en un titular. Varias comparten nombre con otra cosa: los visados, la
# selva, la fruta o los metaanálisis. Se exige mayúscula y se descartan esos contextos.
NOMBRES_EN_TITULARES = {
    "Visa": r"(?<![Ww]ork )(?<![Tt]ravel )(?<![Ss]tudent )(?<![Tt]ourist )(?<![Gg]olden )(?<!H-1B )(?<!H1B )\bVisa\b"
            r"(?! (?i:rules?|applica\w+|holders?|waivers?|program\w*|polic\w+|restrictions?|bans?|bonds?|"
            r"overstays?|requirements?|process\w*|system|crackdown|backlog|curbs?|limits?|seekers?|lotter\w+))",
    "Amazon": r"\bAmazon\b(?!(?:'s)? (?i:rain ?forest|river|basin|region|jungle|deforestation|tribes?|fires?|drought))",
    "Apple": r"\bApple\b(?! (?i:growers?|orchards?|harvests?|farmers?|producers?|crops?|juice|cider|pies?|prices))",
    "Meta": r"\b(?:Meta(?!-|\s+(?i:analys\w+))|Facebook|Instagram|WhatsApp)\b",
    "Alphabet": r"\b(?:Alphabet|Google|YouTube)\b",
    "JPMorgan Chase": r"\bJ\.?P\.? ?Morgan\b",
    "Berkshire Hathaway": r"\b(?:Berkshire|Buffett)\b",
    "Nvidia": r"\b(?:Nvidia|NVIDIA)\b",
}

# Límites orientativos para poner en palabras cada cifra. No son reglas de compra ni de venta.
PER_ALTO = 25
MARGEN_ALTO = 20
SUBIDA_RAPIDA = 20
VENTAJA_CLARA = 10
OSCILACION_ALTA = 30


# Qué mirar en los próximos resultados, según lo que más pese en contra.
SEGUIMIENTO = (
    ("Sus beneficios han bajado", "Si sus beneficios vuelven a crecer en los próximos resultados."),
    ("Sus ventas han bajado", "Si sus ventas vuelven a crecer en los próximos resultados."),
    ("Gasta más dinero", "Si vuelve a generar más dinero del que gasta."),
    ("Su precio es alto", "Si sus beneficios siguen creciendo en los próximos resultados: es lo que sostiene un precio alto."),
)
SEGUIMIENTO_GENERAL = "Si mantiene el crecimiento de sus ventas y beneficios en los próximos resultados."


def que_seguir(en_contra):
    return next(
        (consejo for inicio, consejo in SEGUIMIENTO if any(punto.startswith(inicio) for punto in en_contra)),
        SEGUIMIENTO_GENERAL,
    )


def puntos_del_activo(activo, metricas):
    """Devuelve (a favor, en contra), cada lista de más a menos importante."""
    a_favor, en_contra = [], []

    ventas, beneficios = metricas.get("crecimiento_ingresos_pct"), metricas.get("crecimiento_beneficios_pct")
    if numero(ventas) and numero(beneficios) and ventas > 0 and beneficios > 0:
        a_favor.append("Sus ventas y sus beneficios crecen respecto a hace un año.")
    else:
        for nombre, valor in (("Sus beneficios", beneficios), ("Sus ventas", ventas)):
            if numero(valor) and valor != 0:
                if valor > 0:
                    a_favor.append(f"{nombre} crecen respecto a hace un año.")
                else:
                    en_contra.append(f"{nombre} han bajado respecto a hace un año.")

    margen, caja_libre = metricas.get("margen_beneficio_pct"), metricas.get("flujo_caja_libre")
    if numero(margen) and margen >= MARGEN_ALTO:
        a_favor.append("Conserva como beneficio una parte alta de lo que ingresa.")
    if numero(caja_libre) and caja_libre != 0:
        if caja_libre > 0:
            a_favor.append("Genera más dinero del que necesita para funcionar e invertir.")
        else:
            en_contra.append("Gasta más dinero del que genera su negocio.")

    ventaja = activo.get("rendimiento_relativo")
    if numero(ventaja) and ventaja > 0:
        cuanto = "mucho más" if ventaja >= VENTAJA_CLARA else "algo más"
        a_favor.append(f"En los últimos tres meses su acción ha subido {cuanto} que la bolsa mundial.")

    precio = metricas.get("per_actual")
    if numero(precio) and precio >= PER_ALTO:
        en_contra.append("Su precio es alto en relación con sus beneficios, así que depende de que sigan creciendo.")
    trimestre, oscilacion = activo.get("rendimiento_trimestre"), activo.get("volatilidad")
    if numero(trimestre) and trimestre >= SUBIDA_RAPIDA:
        en_contra.append("Ha subido mucho en poco tiempo y podría perder parte de esa subida.")
    if numero(oscilacion) and oscilacion >= OSCILACION_ALTA:
        en_contra.append("Su precio oscila mucho, con subidas y bajadas bruscas.")

    deuda, efectivo = metricas.get("deuda_total"), metricas.get("efectivo_total")
    if numero(deuda) and numero(efectivo) and deuda != efectivo:
        if efectivo > deuda:
            a_favor.append("Tiene más dinero en caja que deuda.")
        else:
            en_contra.append("Debe más dinero del que tiene en caja.")
    return a_favor, en_contra


def noticias_del_activo(evidencias, nombre, maximo=MAX_NOTICIAS):
    """Solo las que nombran a la empresa en el titular: citarla de pasada no las hace suyas."""
    empresa = re.compile(NOMBRES_EN_TITULARES.get(nombre, rf"\b{re.escape(nombre)}\b"))
    return [
        evidencia for evidencia in evidencias
        if evidencia.get("id", "").startswith("ACTIVO_NOTICIA_")
        and evidencia.get("uso_evidencia") == "Actualidad financiera"
        and isinstance(evidencia.get("titulo"), str) and not INSTRUCCION_EXTERNA.search(evidencia["titulo"])
        and empresa.search(evidencia["titulo"])
        and evidencia.get("fuente")
        and url_publica_valida(evidencia.get("enlace"))
        and obtener_fecha(evidencia.get("fecha")) is not None
    ][:maximo]
