
import math
import re

from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import discord

from ai.evidence_validation import validar_texto_con_evidencia
from analysis.market_insights import construir_claves_mercado
from analysis.source_validation import url_publica_valida as url_valida
from ui.embed_utils import MAX_VALOR_CAMPO


# CONFIGURACION VISUAL

VERDE = 0x23A55A
ROJO = 0xED4245
GRIS = 0x949BA4
AMARILLO = 0xF0B232

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# VALIDAR DATOS NUMERICOS

def numero_valido(valor):

    return (
        isinstance(valor, (int, float))
        and not isinstance(valor, bool)
        and math.isfinite(valor)
    )


# EMOJIS DINAMICOS

def emoji_variacion(variacion):

    if not numero_valido(variacion):
        return "⚪"

    if variacion > 0:
        return "📈"

    if variacion < 0:
        return "📉"

    return "➖"


def obtener_color(mercado):

    if not mercado:
        return AMARILLO

    if mercado.get("clase_observacion"):
        if mercado["clase_observacion"] != "intradia":
            return AMARILLO
    elif not mercado.get("es_hoy"):
        return AMARILLO

    variacion = mercado.get("variacion")

    if not numero_valido(variacion):
        return GRIS

    if variacion > 0:
        return VERDE

    if variacion < 0:
        return ROJO

    return GRIS


# FORMATO DE NUMEROS

def formato_porcentaje(valor):

    if not numero_valido(valor):
        return "No disponible"

    return f"{valor:+.2f}".replace(".", ",") + " %"


def formato_precio(valor):

    if not numero_valido(valor):
        return "No disponible"

    return f"{valor:.4f}".replace(".", ",") + " €"


# ESCAPAR FORMATO DE DISCORD

def escapar_texto(texto):

    return discord.utils.escape_markdown(
        discord.utils.escape_mentions(texto),
        ignore_links=False
    )


# PROTEGER Y LIMPIAR TEXTOS

def texto_seguro(texto, limite=300):

    texto = str(texto or "")

    texto = re.sub(
        r"https?://\S+",
        "",
        texto
    )

    texto = re.sub(
        r"\b(?:ACTIVO_)?NOTICIA_\d+\b",
        "la noticia citada",
        texto,
        flags=re.IGNORECASE
    )

    texto = re.sub(
        r"\bEVENTO_\d+\b",
        "el acontecimiento económico",
        texto,
        flags=re.IGNORECASE
    )

    texto = re.sub(
        r"\s+([,.;:!?])",
        r"\1",
        texto
    )

    texto = " ".join(texto.split())

    if not texto:
        return "No disponible."

    if len(escapar_texto(texto)) <= limite:

        return escapar_texto(texto)

    # PRIORIZAR FRASES COMPLETAS

    frases = re.split(
        r"(?<=[.!?])\s+",
        texto
    )

    resumen = ""

    for frase in frases:

        candidato = (
            resumen + " " + frase
        ).strip()

        if len(escapar_texto(candidato)) > limite:
            break

        resumen = candidato

    if resumen:
        return escapar_texto(resumen)

    # ULTIMO RECURSO PARA TEXTOS NO GENERADOS POR IA

    palabras = texto.split()

    while palabras:

        candidato = " ".join(palabras) + "…"

        if len(escapar_texto(candidato)) <= limite:

            return escapar_texto(candidato)

        palabras.pop()

    return "…"


def fecha_visible(valor):
    if not isinstance(valor, str):
        return None
    try:
        fecha = datetime.fromisoformat(valor)
    except ValueError:
        try:
            return datetime.strptime(valor, "%d/%m/%Y").strftime("%d/%m/%Y")
        except ValueError:
            return None
    if fecha.tzinfo is None:
        return fecha.strftime("%d/%m/%Y") if len(valor) == 10 else None
    return fecha.astimezone(ZONA_HORARIA).strftime("%d/%m/%Y · %H:%M")


def _lineas_cotizacion(datos, *, fondo=False, calendario=None):
    if fondo and datos and datos.get("estado_dato") == "anomalia_bloqueada":
        return [
            "NAV no mostrado: variacion diaria anomala, pendiente de revision.",
            "No habia una observacion anterior disponible en cache.",
        ]
    if not datos or not numero_valido(datos.get("ultimo_valor")) or datos.get("divisa") not in (None, "EUR"):
        return ["Dato en EUR no disponible."]

    clase = datos.get("clase_observacion")
    estado_dato = datos.get("estado_dato")
    base = fecha_visible(datos.get("fecha_base") or datos.get("fecha_anterior"))
    variacion = datos.get("variacion")
    precio = f"**{formato_precio(datos['ultimo_valor'])}**"
    if estado_dato != "cache_antigua" and datos.get("alerta_anomalia") is not True and base and numero_valido(variacion) and clase != "diaria_no_confirmada":
        precio += f" · **{formato_porcentaje(variacion)}** (base {base})"

    momento = fecha_visible(datos.get("fecha_hora_dato"))
    fecha = fecha_visible(datos.get("fecha_referencia") or datos.get("fecha"))
    hora_previa = datos.get("hora_dato")
    if not momento and fecha and isinstance(hora_previa, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", hora_previa):
        momento = f"{fecha} · {hora_previa}"
    observacion = f"{momento} (Madrid)" if momento else f"{fecha or 'Fecha desconocida'} · Hora desconocida"
    identidad_parcial = datos.get("estado_identidad") == "parcial"
    retraso = texto_seguro(datos.get("retraso_proveedor") or "desconocido", 28).lower()

    if fondo:
        confirmado = datos.get("confirmacion_emisor") is True
        estado = "Valor del emisor confirmado" if confirmado else "Valor del emisor sin confirmar"
        avisos = [estado, f"Retraso {retraso}"]
        if estado_dato == "cache_antigua":
            dias = datos.get("antiguedad_dias")
            avisos = [f"NAV antiguo: {dias} dias" if isinstance(dias, int) else "NAV antiguo", "Emisor sin confirmar"]
            if datos.get("alerta_anomalia_bloqueada") is True:
                avisos.append("Dato reciente bloqueado por variacion anomala")
        elif datos.get("alerta_anomalia") is True:
            avisos.append("Variacion diaria anomala; valor sin guardar en cache")
        if identidad_parcial:
            avisos.append("Identidad parcial")
        return [precio, f"Dato del {observacion}", " · ".join(avisos)]

    tipos = {
        "intradia": "Barra intradía",
        "diaria_no_confirmada": "Dato diario",
        "referencia_historica": "Referencia anterior",
    }
    sesion = datos.get("mercado_abierto_al_corte", (calendario or {}).get("abierto"))
    estados = {True: "Mercado abierto al corte", False: "Mercado cerrado al corte"}
    lineas = [
        precio,
        f"{tipos.get(clase, 'Referencia del ETF')} · {observacion}",
        f"{estados.get(sesion, 'Estado de mercado sin verificar')} · Retraso {retraso}",
    ]

    avisos = []
    if clase == "diaria_no_confirmada":
        avisos.append("Cierre por confirmar")
    elif clase == "referencia_historica" and datos.get("cierre_confirmado") is not True:
        avisos.append("Barra histórica sin cierre" if momento else "Cierre sin confirmar")
    if clase != "diaria_no_confirmada" and (not base or not numero_valido(variacion)):
        avisos.append("Sin base comparable")
    if datos.get("motivo_reserva"):
        avisos.append("Sin barra de la sesión")
    elif datos.get("faltan_barras_recientes"):
        avisos.append("Faltan barras recientes")
    if identidad_parcial:
        avisos.append("Identidad parcial")
    elif datos.get("estado_identidad_base") == "parcial":
        avisos.append("Base con identidad parcial")
    if avisos:
        lineas.append(" · ".join(avisos))
    return lineas


def _rentabilidades(tendencias):
    if tendencias.get("ticker") not in (None, "IWDA.AS"):
        return {}
    periodos = {}
    datos = tendencias.get("rentabilidades") or {}
    for clave, etiqueta in (("semanal", "Última semana"), ("mensual", "Último mes")):
        periodo = datos.get(clave) or {}
        variacion = periodo.get("variacion")
        base = fecha_visible(periodo.get("fecha_base"))
        final = fecha_visible(periodo.get("fecha_final"))
        sesiones = periodo.get("sesiones")
        if (
            numero_valido(variacion) and base and final
            and type(sesiones) is int and sesiones > 0
        ):
            periodos[clave] = (
                variacion,
                f"**{etiqueta}** ({sesiones} sesiones) · {formato_porcentaje(variacion)} · {base} a {final}",
            )
    return periodos


def _longitud_discord(texto):
    return len(texto.encode("utf-16-le")) // 2


def _agregar_grupo(embed, titulo, lineas):
    bloque = ""
    for linea in lineas:
        candidato = f"{bloque}\n{linea}" if bloque else linea
        if _longitud_discord(candidato) > MAX_VALOR_CAMPO:
            embed.add_field(name=titulo, value=bloque, inline=False)
            titulo = f"{titulo} · cont."
            bloque = linea
        else:
            bloque = candidato
    if bloque:
        embed.add_field(name=titulo, value=bloque, inline=False)


def _origen_url(url):
    dominio = urlsplit(url).hostname or ""
    if dominio == "finance.yahoo.com":
        return "Yahoo Finance"
    if dominio == "ishares.com" or dominio.endswith(".ishares.com"):
        return "iShares"
    if dominio == "euronext.com" or dominio.endswith(".euronext.com"):
        return "Euronext"
    return dominio.removeprefix("www.")


def _texto_ia(dato, evidencias, maximo=350):
    if not isinstance(dato, dict):
        return ""
    referencias = dato.get("fuentes") or []
    texto = validar_texto_con_evidencia(dato.get("motivo"), list(evidencias.values()), referencias)
    return texto_seguro(texto, maximo) if texto else ""


def _fecha_evidencia(evidencia):
    return fecha_visible(evidencia.get("fecha")) or "fecha no indicada"


def _enlace_fuente(evidencia, etiqueta=None):
    url = evidencia.get("enlace") or (evidencia.get("datos") or {}).get("fuente") or evidencia.get("fuente")
    if not url_valida(url):
        return ""
    nombre = etiqueta or evidencia.get("fuente") or evidencia.get("organismo") or _origen_url(url)
    nombre = texto_seguro(nombre, 50)
    return f"[{nombre}]({url})"


def _variacion_nav_fidelity(datos, periodo, fecha_nav):
    variacion = datos.get(f"variacion_{periodo}")
    base_texto = datos.get(f"variacion_{periodo}_fecha_base")
    final_texto = datos.get(f"variacion_{periodo}_fecha_final")
    if not numero_valido(variacion) or not isinstance(base_texto, str) or not isinstance(final_texto, str):
        return None
    try:
        base = datetime.fromisoformat(base_texto).date()
        final = datetime.fromisoformat(final_texto).date()
        ultima = datetime.fromisoformat(fecha_nav).date() if isinstance(fecha_nav, str) else None
    except ValueError:
        return None
    if not ultima or not base < final <= ultima:
        return None
    return f"{formato_porcentaje(variacion)} ({base:%d/%m/%Y} a {final:%d/%m/%Y})"


def crear_embed(informe):
    fidelity = informe.get("fidelity") or {}
    ia = informe.get("analisis_ia") or {}
    lista_evidencias = informe.get("evidencias") or []
    evidencias = {
        evidencia["id"]: evidencia
        for evidencia in lista_evidencias
        if isinstance(evidencia, dict) and evidencia.get("id")
    }

    generacion = fecha_visible(informe.get("fecha_generacion"))
    errores = {error.get("servicio") for error in informe.get("errores") or []}
    estados_fuentes = [fuente.get("estado") for fuente in informe.get("estado_fuentes") or []]
    if "Fidelity" in errores or not fidelity:
        estado_datos = "NAV no disponible"
    elif fidelity.get("estado_dato") == "cache_antigua":
        estado_datos = "Ultimo NAV validado guardado; dato antiguo"
    elif fidelity.get("identificador_contrastado") is True:
        estado_datos = "NAV con identidad contrastada; valoracion del emisor sin confirmar"
    else:
        estado_datos = "NAV sin identidad suficientemente contrastada"
    if "Investigacion financiera" in errores or (estados_fuentes and all(estado == "Error" for estado in estados_fuentes)):
        estado_datos += " | noticias no disponibles"
    elif "Error" in estados_fuentes:
        estado_datos += " | cobertura de noticias parcial"
    if not ia:
        estado_datos += " | IA no disponible"

    embed = discord.Embed(
        title="WORLDMarketAI | MSCI WORLD",
        description=f"Actualizado: {generacion or 'hora desconocida'} (Madrid)\nEstado: {estado_datos}",
        color=AMARILLO if not fidelity else GRIS,
    )

    # El dato principal solo puede proceder del NAV Fidelity validado. IWDA no es sustituto.
    nav_valido = (
        numero_valido(fidelity.get("ultimo_valor"))
        and fidelity.get("ultimo_valor") > 0
        and fidelity.get("divisa") == "EUR"
        and fidelity.get("isin_esperado") == "IE00BYX5NX33"
        and (
            fidelity.get("identificador_contrastado") is True
            or (fidelity.get("estado_dato") == "cache_antigua" and fidelity.get("isin_esperado") == "IE00BYX5NX33")
        )
        and fidelity.get("alerta_anomalia") is not True
        and fidelity.get("estado_dato") != "anomalia_bloqueada"
    )
    nav_fecha = fecha_visible(fidelity.get("fecha_referencia") or fidelity.get("fecha"))
    lineas_nav = [f"**{formato_precio(fidelity['ultimo_valor'])}**" if nav_valido else "NAV EUR no disponible con identidad validada; fuente diaria autorizada no confirmada."]
    lineas_nav.extend([
        f"Esta semana: {_variacion_nav_fidelity(fidelity, 'semanal', fidelity.get('fecha_referencia'))}" if nav_valido and _variacion_nav_fidelity(fidelity, "semanal", fidelity.get("fecha_referencia")) else "Esta semana: sin variacion comparable del fondo.",
        f"Este mes: {_variacion_nav_fidelity(fidelity, 'mensual', fidelity.get('fecha_referencia'))}" if nav_valido and _variacion_nav_fidelity(fidelity, "mensual", fidelity.get("fecha_referencia")) else "Este mes: sin variacion comparable del fondo.",
        f"Ultimo NAV: {nav_fecha or 'fecha desconocida'}" if nav_valido else "No se sustituye por IWDA.",
    ])
    if fidelity.get("estado_dato") == "cache_antigua" and isinstance(fidelity.get("antiguedad_dias"), int):
        lineas_nav.append(f"Dato guardado hace {fidelity['antiguedad_dias']} dias; no es una cotizacion actual.")
    if fidelity.get("confirmacion_emisor") is not True:
        lineas_nav.append("Fecha de valoracion del emisor y retraso no confirmados.")
    embed.add_field(name="VALOR ACTUAL - FIDELITY MSCI WORLD P EUR ACC", value="\n".join(lineas_nav)[:1024], inline=False)

    resumen = validar_texto_con_evidencia(ia.get("informacion_relevante"), lista_evidencias, ia.get("fuentes") or []) if ia else ""
    if resumen:
        analisis = [texto_seguro(resumen, 650)]
    else:
        analisis = ["Sin analisis fundamentado disponible con la evidencia actual."]
    direcciones = {
        "Alcista": "favorable, con cautela",
        "Moderadamente alcista": "moderadamente favorable",
        "Lateral": "sin direccion clara",
        "Moderadamente bajista": "moderadamente desfavorable",
        "Bajista": "desfavorable",
    }
    previsiones_validas = []
    for clave, etiqueta in (("proxima_semana", "Semana"), ("proximo_mes", "Mes")):
        dato = ia.get(clave) or {}
        motivo = _texto_ia(dato, evidencias, 220)
        fiable = dato.get("confianza") != "Insuficiente" and bool(motivo)
        if fiable:
            direccion = direcciones.get(dato.get("direccion"), "incierta")
            analisis.append(f"**Perspectiva {etiqueta.lower()}:** {direccion}. {motivo}")
            previsiones_validas.append(dato.get("direccion"))
        else:
            analisis.append(f"**Perspectiva {etiqueta.lower()}:** Sin prevision fiable: evidencia insuficiente.")
    riesgo = validar_texto_con_evidencia(ia.get("riesgo_principal"), lista_evidencias, ia.get("fuentes") or []) if ia else ""
    riesgo = texto_seguro(riesgo, 220) if riesgo else "No se puede determinar un riesgo principal con la evidencia disponible."
    incertidumbre = "alta" if len(previsiones_validas) == 0 else "moderada" if len(previsiones_validas) == 1 else "presente; las perspectivas no son garantias"
    analisis.extend([f"**Riesgo principal:** {riesgo}", f"**Incertidumbre:** {incertidumbre}."])
    embed.add_field(name="ANALISIS", value="\n".join(analisis)[:1024], inline=False)

    noticias = []
    claves_qwen = ia.get("claves_mercado") or []
    for clave in construir_claves_mercado(informe):
        if clave.get("origen") not in {"ia", "publicacion"}:
            continue
        ids = clave.get("fuentes") or []
        texto = clave.get("explicacion")
        if not texto or not ids or not all(ref in evidencias for ref in ids):
            continue
        qwen = next((item for item in claves_qwen if item.get("fuentes") == ids), {})
        impacto = qwen.get("impacto")
        if impacto not in {"Positivo", "Negativo", "Mixto"}:
            continue
        titulo = texto_seguro(qwen.get("titulo") or clave.get("titulo"), 100)
        evidencia = next((evidencias.get(ref) for ref in ids if evidencias.get(ref)), {})
        fuente = _enlace_fuente(evidencia) if evidencia else ""
        fecha = _fecha_evidencia(evidencia) if evidencia else "fecha no indicada"
        estado = evidencia.get("estado_afirmacion")
        nota_estado = {
            "sin_verificar": "La afirmacion no esta verificada de forma independiente.",
            "negacion_comunicada": "La fuente comunica una negacion; eso no confirma que sea verdadera.",
            "disputado_o_contradictorio": "Las versiones disponibles se contradicen y siguen sin resolverse.",
        }.get(estado, "")
        lineas = [f"**{titulo}**", f"Por que importa: {texto_seguro(texto, 250)}"]
        if nota_estado:
            lineas.append(nota_estado)
        lineas.append(f"Fuente: {fuente or 'fuente no enlazable'} | {fecha}")
        noticias.append("\n".join(lineas))
        if len(noticias) == 3:
            break
    embed.add_field(name="NOTICIAS IMPORTANTES", value="\n\n".join(noticias)[:1024] if noticias else "No hay noticias recientes con suficiente relevancia y atribucion.", inline=False)

    balance = "mixta o incierta"
    if len(previsiones_validas) == 2 and previsiones_validas[0] == previsiones_validas[1]:
        balance = "favorable" if "alcista" in previsiones_validas[0].lower() else "desfavorable" if "bajista" in previsiones_validas[0].lower() else "sin direccion clara"
    conclusion = f"La lectura general es {balance}. Conviene vigilar: {riesgo} Incertidumbre: {incertidumbre}."
    embed.add_field(name="CONCLUSION", value=texto_seguro(conclusion, 450), inline=False)

    enlaces = []
    vistos = set()
    candidatos = []
    if nav_valido:
        candidatos.append((fidelity.get("fuente"), "FT Markets - Fidelity NAV"))
    for identificador in (ia.get("fuentes") or []):
        evidencia = evidencias.get(identificador)
        if evidencia:
            candidatos.append((evidencia.get("enlace") or evidencia.get("fuente"), evidencia.get("fuente") or _origen_url(evidencia.get("enlace") or "")))
    for url, nombre in candidatos:
        if not url_valida(url) or url in vistos:
            continue
        vistos.add(url)
        enlaces.append(f"[{texto_seguro(nombre, 45)}]({url})")
    fuentes = " | ".join(enlaces[:8]) or "No hay fuentes enlazables disponibles."
    embed.add_field(name="FUENTES Y ACTUALIZACION", value=f"{fuentes}\nActualizado: {generacion or 'hora desconocida'} (Madrid). {estado_datos}"[:1024], inline=False)
    embed.set_footer(text="WORLDMarketAI")
    return embed
