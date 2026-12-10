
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
    if not datos or not numero_valido(datos.get("ultimo_valor")) or datos.get("divisa") not in (None, "EUR"):
        return ["Dato en EUR no disponible."]

    clase = datos.get("clase_observacion")
    base = fecha_visible(datos.get("fecha_base") or datos.get("fecha_anterior"))
    variacion = datos.get("variacion")
    precio = f"**{formato_precio(datos['ultimo_valor'])}**"
    if base and numero_valido(variacion) and clase != "diaria_no_confirmada":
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
    for clave, etiqueta in (("semanal", "Semanal"), ("mensual", "Mensual"), ("anual", "Anual")):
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


def _perspectiva_historica(nombre, periodos):
    if nombre == "Largo plazo":
        return "Falta contexto económico y de valoración a varios años."
    semana = periodos.get("semanal")
    mes = periodos.get("mensual")
    if nombre == "Semanal" and semana and mes and semana[0] * mes[0] < 0:
        return "Los tramos recientes muestran direcciones distintas."
    if (semana if nombre == "Semanal" else mes):
        return "Faltan señales para prolongar el movimiento observado."
    return "Falta un historial comparable o noticias pertinentes."


def _observacion_entrada(periodos):
    semana = periodos.get("semanal")
    mes = periodos.get("mensual")
    if semana and mes and semana[0] * mes[0] < 0:
        return "Hay señales históricas mixtas. Faltan datos de valoración para evaluar una entrada."
    if semana and mes and semana[0] > 0 and mes[0] > 0:
        return "IWDA avanzó en los dos tramos recientes. Falta una valoración comparable."
    if semana and mes and semana[0] < 0 and mes[0] < 0:
        return "IWDA retrocedió en los dos tramos recientes. Falta una valoración comparable."
    return "Faltan datos de valoración comparables y de riesgo a largo plazo."


def _empresas_visibles(empresas):
    periodo = empresas.get("periodo_analizado")
    if not isinstance(periodo, (tuple, list)) or len(periodo) != 2:
        return [], []
    inicio, final = map(fecha_visible, periodo)
    cobertura = empresas.get("cobertura_renta_variable")
    impacto = empresas.get("contribucion_parcial_pp")
    if not inicio or not final or not numero_valido(cobertura) or not numero_valido(impacto):
        return [], []

    cobertura = f"{cobertura:.1f}".replace(".", ",")
    impacto = f"{impacto:+.3f}".replace(".", ",")
    lineas = [f"**{impacto} pp estimados** · {cobertura} % del peso en renta variable · {inicio} a {final}."]
    posiciones = []
    for grupo in ("mayores_subidas", "mayores_bajadas"):
        candidatos = empresas.get(grupo) or []
        if not candidatos:
            continue
        empresa = candidatos[0]
        nombre = empresa.get("nombre")
        contribucion = empresa.get("contribucion_pp")
        if nombre and numero_valido(contribucion):
            puntos = f"{contribucion:+.3f}".replace(".", ",")
            posiciones.append((empresa, f"{texto_seguro(nombre, 50)} ({puntos} pp)"))
    return lineas, posiciones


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


def crear_embed(informe):
    fidelity = informe.get("fidelity") or {}
    mercado = informe.get("mercado") or {}
    empresas = informe.get("empresas") or {}
    calendario = informe.get("calendario") or {}
    tendencias = informe.get("tendencias") or {}
    ia = informe.get("analisis_ia") or {}
    lista_evidencias = informe.get("evidencias") or []
    evidencias = {evidencia["id"]: evidencia for evidencia in lista_evidencias if evidencia.get("id")}
    periodos = _rentabilidades(tendencias)
    fuentes = {}
    presupuesto_enlaces = 1700

    def registrar(url, nombre):
        nonlocal presupuesto_enlaces
        if not url_valida(url):
            return None
        if url in fuentes:
            return fuentes[url][0]
        indice = len(fuentes) + 1
        dominio = texto_seguro(_origen_url(url), 55)
        etiqueta = texto_seguro(nombre, 44)
        enlace = f"[{indice} {etiqueta}]({url})"
        coste = _longitud_discord(enlace + dominio) + 4
        if coste > presupuesto_enlaces:
            return None
        fuentes[url] = indice, dominio, enlace
        presupuesto_enlaces -= coste
        return indice

    def referencias(identificadores, maximo=2):
        numeros = []
        for identificador in identificadores:
            evidencia = evidencias.get(identificador, {})
            datos = evidencia.get("datos") or {}
            url = evidencia.get("enlace") or datos.get("fuente") or evidencia.get("fuente")
            etiqueta = {
                "FONDO": "Fidelity",
                "MERCADO": "IWDA",
                "HISTORICO": "Histórico IWDA",
                "EMPRESAS": "Composición IWDA",
            }.get(identificador)
            etiqueta = etiqueta or evidencia.get("fuente") or evidencia.get("organismo") or "Publicación"
            indice = registrar(url, etiqueta)
            if indice and indice not in numeros:
                numeros.append(indice)
            if len(numeros) == maximo:
                break
        return " ".join(f"[{numero}]" for numero in numeros)

    def analizar_texto(dato):
        ids = dato.get("fuentes") or []
        contenido = validar_texto_con_evidencia(dato.get("motivo"), lista_evidencias, ids)
        if not contenido:
            return ""
        notas = referencias(ids)
        if not notas:
            return ""
        return f"{texto_seguro(contenido, 122)} {notas}"

    embed = discord.Embed(
        title="🌍 MSCI WORLD | Market Update",
        description="Fidelity MSCI World Index P EUR Acc",
        color=obtener_color(mercado),
    )

    for datos, nombre, es_fondo in (
        (fidelity, "💶 Fondo Fidelity", True),
        (mercado, "📊 IWDA · ETF de referencia", False),
    ):
        lineas = _lineas_cotizacion(datos, fondo=es_fondo, calendario=calendario)
        indice = registrar(datos.get("fuente"), "Fidelity" if es_fondo else "IWDA")
        if indice:
            lineas[-1] += f" [{indice}]"
        embed.add_field(name=nombre, value="\n".join(lineas), inline=True)

    historico = ["Historial comparable no disponible."]
    ventanas_actuales = periodos
    if periodos:
        indice = registrar(tendencias.get("fuente"), "Histórico IWDA")
        nota = f" [{indice}]" if indice else ""
        historico = [f"IWDA en EUR · precios ajustados{nota}", *(linea for _, linea in periodos.values())]
        if tendencias.get("estado_identidad") == "parcial":
            historico.append("Identidad de la serie histórica parcialmente contrastada.")
        esperada = tendencias.get("ultima_sesion_esperada")
        if esperada and any(tendencias["rentabilidades"][clave]["fecha_final"] < esperada for clave in periodos):
            historico.append("Histórico anterior a la última sesión esperada.")
            ventanas_actuales = {}
    embed.add_field(name="📈 Rentabilidad histórica", value="\n".join(historico), inline=False)

    claves = []
    for clave in construir_claves_mercado(informe):
        notas = referencias(clave["fuentes"])
        origen = clave["origen"]
        if not notas and origen in {"ia", "publicacion", "evento"}:
            continue
        titulo = texto_seguro(clave["titulo"], 68)
        explicacion = texto_seguro(clave["explicacion"], 125) if clave["explicacion"] else ""
        prefijo = "IA · " if origen == "ia" else ""
        claves.append(f"• **{prefijo}{titulo}** {explicacion} {notas}".rstrip())

    direcciones = {
        "Alcista": "Alcista",
        "Moderadamente alcista": "Alcista moderada",
        "Lateral": "Neutral",
        "Neutral": "Neutral",
        "Moderadamente bajista": "Bajista moderada",
        "Bajista": "Bajista",
        "Incierta": "Incierta",
    }
    perspectivas = []
    for clave, nombre, periodo in (
        ("proxima_semana", "Semanal", "semanal"),
        ("proximo_mes", "Mensual", "mensual"),
        ("largo_plazo", "Largo plazo", "anual"),
    ):
        dato = ia.get(clave) or {}
        direccion = direcciones.get(dato.get("direccion"))
        razon = analizar_texto(dato) if direccion and dato.get("confianza") != "Insuficiente" else ""
        horizonte = f"{nombre} (1–3 años)" if clave == "largo_plazo" else nombre
        if not razon:
            direccion = "Incierta" if periodo in ventanas_actuales and nombre != "Largo plazo" else "Evidencia insuficiente"
            razon = _perspectiva_historica(nombre, ventanas_actuales)
        elif dato.get("confianza") == "Baja":
            direccion += " (confianza baja)"
        perspectivas.append(f"**{horizonte} · {direccion}**. {razon}")
    _agregar_grupo(embed, "🔮 Perspectivas del mercado", perspectivas)

    entrada = ia.get("entrada_fondo") or {}
    categorias = {
        "Contexto favorable": "Contexto favorable",
        "Mejor esperar": "Contexto de cautela",
        "Entrada desfavorable": "Factores desfavorables",
    }
    valoracion = categorias.get(entrada.get("valoracion"))
    horizonte_largo = entrada.get("horizonte", "").startswith("Largo plazo")
    razon = analizar_texto(entrada) if valoracion and horizonte_largo and entrada.get("confianza") != "Insuficiente" else ""
    if razon:
        confianza = " (confianza baja)" if entrada.get("confianza") == "Baja" else ""
        texto_entrada = f"**{valoracion} a largo plazo{confianza}**. {razon}"
    else:
        texto_entrada = f"**Evidencia insuficiente**. {_observacion_entrada(ventanas_actuales)}"
    embed.add_field(name="🎯 Momento de entrada", value=texto_entrada, inline=False)

    lineas_empresas, posiciones = _empresas_visibles(empresas)
    if lineas_empresas:
        indice = registrar(empresas.get("fuente_composicion"), "Composición IWDA")
        if indice:
            lineas_empresas[0] += f" [{indice}]"
        cotizaciones = [url for url in empresas.get("fuentes_cotizaciones", []) if url_valida(url)]
        nombres = []
        for empresa, etiqueta in posiciones:
            ticker = empresa.get("ticker") or ""
            url = next((url for url in cotizaciones if ticker and f"/{ticker}/" in urlsplit(url).path), None)
            indice = registrar(url, ticker)
            nombres.append(f"{etiqueta} [{indice}]" if indice else etiqueta)
        if nombres:
            lineas_empresas.append(" · ".join(nombres))
        antiguedad = empresas.get("antiguedad_composicion_dias")
        if numero_valido(antiguedad) and antiguedad >= 3:
            lineas_empresas.append(f"Composición de hace {antiguedad:g} días.")

    _agregar_grupo(embed, "📰 Claves del mercado", claves or ["Aún no hay evidencia suficiente para destacar claves."])
    if lineas_empresas:
        _agregar_grupo(embed, "🏢 Impacto empresarial · estimación parcial", lineas_empresas)

    actualizacion = fecha_visible(informe.get("fecha_generacion"))
    final = [f"{actualizacion} (Madrid)" if actualizacion else "Hora de actualización desconocida."]
    apertura = fecha_visible(calendario.get("proxima_apertura"))
    if calendario.get("abierto") is False and apertura:
        indice = registrar(calendario.get("fuente"), "Horario XAMS")
        nota = f" [{indice}]" if indice else ""
        final[0] += f" · Próxima apertura {apertura}{nota}."
    servicios_fallidos = {error.get("servicio") for error in informe.get("errores") or []}
    if not ia:
        aviso = "IA no disponible. Se muestran observaciones verificables."
        final.append(aviso if "Inteligencia artificial" in servicios_fallidos else "Sin conclusiones de IA.")
    estados_fuentes = {fuente.get("estado") for fuente in informe.get("estado_fuentes") or []}
    if "Investigacion financiera" in servicios_fallidos or estados_fuentes == {"Error"}:
        final.append("Noticias no disponibles.")
    elif "Error" in estados_fuentes:
        final.append("Cobertura de noticias parcial.")
    grupos = {}
    for _, dominio, enlace in fuentes.values():
        grupos.setdefault(dominio, []).append(enlace)
    for dominio, enlaces in grupos.items():
        final.append(f"**{dominio}** · {enlaces[0]}")
        for enlace in enlaces[1:]:
            unido = f"{final[-1]} · {enlace}"
            if _longitud_discord(unido) > MAX_VALOR_CAMPO:
                final.append(enlace)
            else:
                final[-1] = unido
    _agregar_grupo(embed, "🕒 Actualización y fuentes", final)
    embed.set_footer(text="WorldMarket AI")
    return embed
