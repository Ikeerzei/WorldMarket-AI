"""Presentación de `!intact`: la acción, la lectura de la IA y la empresa en cifras."""

import discord

from analysis.market_insights import dia
from analysis.radar_insights import noticias_del_activo, puntos_del_activo, que_seguir
from analysis.source_validation import url_publica_valida
from services.empresas import EMPRESAS
from ui.formato import (
    AMARILLO,
    COLOR_ACTUALIDAD,
    COLOR_IA,
    GRIS,
    MONEDAS,
    campo_calidad,
    color_variacion,
    fecha_visible,
    formato_millones,
    formato_porcentaje,
    formato_precio,
    linea_variacion,
    marca_variacion,
    numero_valido,
    texto_seguro,
)
from ui.report_embed import bloque_noticia, calidad_noticias


TITULO = "WorldMarket AI · Radar del día"
PLAZOS = (
    ("Última semana", "semana"), ("Último mes", "mes"), ("Últimos tres meses", "trimestre"), ("Último año", "anual"),
)
VALORACIONES = {"Mejor esperar": "🟡", "Entrada desfavorable": "🔴"}
CRITERIOS = {
    "crecimiento_ingresos": "ventas", "crecimiento_beneficios": "beneficios", "margen_positivo": "margen",
    "flujo_caja_positivo": "caja",
}


def _decimal(valor):
    return f"{valor:.1f}".replace(".", ",").replace("-", "−")


# TARJETA 1: EL ACTIVO

def _motivos(activo, radar):
    lineas = [f"• Elegida entre {radar['activos_analizados']} de las mayores empresas del mundo por cómo va en bolsa y por sus cuentas"]
    ventaja = activo.get("rendimiento_relativo")
    if numero_valido(ventaja) and ventaja > 0:
        lineas.append(f"• En tres meses ha rendido **{_decimal(ventaja)} puntos** más que la bolsa mundial")
    criterios = (activo.get("evaluacion") or {}).get("criterios") or {}
    if criterios:
        fallan = [CRITERIOS.get(clave, clave) for clave, cumple in criterios.items() if not cumple]
        linea = f"• Supera **{len(criterios) - len(fallan)} de {len(criterios)}** comprobaciones de sus cuentas"
        lineas.append(linea + (f"; falla en {' y '.join(fallan)}" if fallan else ""))
    if numero_valido(activo.get("volatilidad")) and activo.get("nivel_volatilidad"):
        nivel = {"Baja": "pequeñas", "Media": "medias", "Alta": "grandes"}.get(activo["nivel_volatilidad"], "sin clasificar")
        lineas.append(f"• Oscilaciones **{nivel}**: {_decimal(activo['volatilidad'])} % anual")
    return lineas


def _tarjeta_activo(activo, radar):
    precio, publicado = activo.get("ultimo_precio_historico"), fecha_visible(activo.get("fecha_ultimo_precio"))
    if numero_valido(precio) and precio > 0 and publicado:
        descripcion = f"## {formato_precio(precio, activo.get('divisa') or '')}\nÚltimo cierre en bolsa, del **{publicado}**"
    else:
        descripcion = "## Precio no disponible"
    tarjeta = discord.Embed(
        title=texto_seguro(f"{activo.get('nombre')} ({activo.get('simbolo')})", 200),
        url=activo.get("fuente") if url_publica_valida(activo.get("fuente")) else None,
        description=descripcion,
        color=color_variacion(activo.get("rendimiento_semana")),
    )
    tarjeta.set_author(name=TITULO)

    final = dia(activo.get("fecha"))
    evolucion = [
        linea_variacion(plazo, activo[f"rendimiento_{clave}"], dia(activo[f"fecha_inicio_{clave}"]))
        for plazo, clave in PLAZOS
        if numero_valido(activo.get(f"rendimiento_{clave}")) and dia(activo.get(f"fecha_inicio_{clave}"))
    ]
    if evolucion and final:
        evolucion.append(f"*Con el cambio de divisa incluido, hasta el {final:%d/%m}*")
        tarjeta.add_field(name="📈 Evolución en euros", value="\n".join(evolucion), inline=False)
    tarjeta.add_field(name="🎯 Por qué destaca", value="\n".join(_motivos(activo, radar)), inline=False)
    return tarjeta


# TARJETA 2: INTERPRETACIÓN DE LA IA

def _tarjeta_ia(entrada, a_favor, en_contra):
    tarjeta = discord.Embed(title="🧠 Lectura de la IA", color=COLOR_IA)
    if entrada is None:
        tarjeta.description = (
            "La IA no está disponible ahora mismo. Estos puntos salen directamente de los datos.\n"
            "Cuando vuelva, pide `!intact` otra vez para tener el análisis completo."
        )
        entrada = {}
    else:
        valoracion = entrada.get("valoracion")
        marca = VALORACIONES.get(valoracion)
        titular = f"{marca} **{valoracion}**" if marca else "⚪ **Sin una conclusión clara**"
        motivo = entrada.get("motivo")
        tarjeta.description = f"{titular}\n{texto_seguro(motivo, 400)}" if motivo else titular
        tarjeta.set_footer(text="Interpretación automática de los datos. No es una predicción.")
    for clave, nombre, puntos in (("a_favor", "🟢 A favor", a_favor), ("riesgo", "🔴 Riesgo principal", en_contra)):
        if frase := entrada.get(clave) or next(iter(puntos), None):
            tarjeta.add_field(name=nombre, value=texto_seguro(frase, 320), inline=False)
    tarjeta.add_field(name="👀 Qué seguir de cerca", value=que_seguir(en_contra), inline=False)
    return tarjeta


# TARJETA 3: LA EMPRESA

def _cifras(metricas, divisa):
    moneda = MONEDAS.get(divisa, divisa)
    lineas = [
        f"{marca_variacion(metricas[clave])} {nombre} · **{formato_porcentaje(metricas[clave])}** frente a hace un año"
        for nombre, clave in (("Ventas", "crecimiento_ingresos_pct"), ("Beneficios", "crecimiento_beneficios_pct"))
        if numero_valido(metricas.get(clave))
    ]
    margen = metricas.get("margen_beneficio_pct")
    if numero_valido(margen) and moneda:
        verbo = "gana" if margen >= 0 else "pierde"
        lineas.append(f"💰 De cada 100 {moneda} que ingresa, {verbo} **{abs(margen):.0f} {moneda}**")
    per = metricas.get("per_actual")
    if numero_valido(per) and per > 0:
        lineas.append(f"🏷️ Su precio equivale a **{per:.0f} veces** su beneficio del último año (PER)")
    if divisa:
        efectivo, deuda, libre = (metricas.get(c) for c in ("efectivo_total", "deuda_total", "flujo_caja_libre"))
        if numero_valido(efectivo) and numero_valido(deuda):
            lineas.append(f"🏦 Tiene en caja {formato_millones(efectivo, divisa)} y debe {formato_millones(deuda, divisa)}")
        if numero_valido(libre):
            lineas.append(
                f"💵 {'Le sobran' if libre >= 0 else 'Le faltan'} **{formato_millones(abs(libre), divisa)}** al año "
                "tras pagar gastos e inversiones"
            )
    return lineas


def _calidad(informe, radar, fundamentales):
    correctos, avisos = [], []
    analizados, totales = radar.get("activos_analizados", 0), len(EMPRESAS)
    (correctos if analizados == totales else avisos).append(
        f"Radar: {analizados} de {totales} empresas analizadas"
    )
    if fundamentales:
        cierre = dia(fundamentales["ultimo_trimestre_declarado"])
        correctos.append(f"Cuentas: las oficiales presentadas a la SEC, hasta el {cierre:%d/%m/%Y}")
        if fundamentales["datos_no_disponibles"]:
            avisos.append("Cuentas: faltan algunas cifras")
    fallidos = {error.get("servicio") for error in informe.get("errores") or []} - {"Inteligencia artificial"}
    if sin_datos := radar.get("empresas_sin_datos"):
        avisos.append(f"Sin evaluar por falta de cifras: {', '.join(sin_datos)}")
    if "Noticias del activo" in fallidos:
        avisos.append("Noticias: no se han podido consultar")
    elif radar.get("destacado"):  # Sin una empresa destacada no se buscan noticias.
        suficientes, texto = calidad_noticias(informe)
        (correctos if suficientes else avisos).append(texto)
    if fallidos - {"Radar de oportunidades", "Investigacion financiera", "Noticias del activo"}:
        avisos.append("Algún servicio auxiliar no ha respondido")
    if radar.get("destacado") and not informe.get("analisis_ia"):
        avisos.append("IA no disponible")
    return campo_calidad(correctos, avisos)


def _cerrar(tarjeta, informe, radar, fundamentales=None):
    nombre, calidad = _calidad(informe, radar, fundamentales)
    tarjeta.add_field(name=nombre, value=calidad, inline=False)
    analizado = fecha_visible(informe.get("fecha_generacion")) or "hora desconocida"
    tarjeta.set_footer(
        text=f"Análisis: {analizado} (Madrid). Se renueva una vez al día.\nInformación, no recomendación de inversión."
    )
    return tarjeta


def _tarjeta_empresa(informe, radar, fundamentales, titulares):
    metricas = fundamentales.get("metricas") or {}
    tarjeta = discord.Embed(
        title="🏢 La empresa en cifras",
        url=fundamentales.get("fuente") if url_publica_valida(fundamentales.get("fuente")) else None,
        description="\n".join(_cifras(metricas, fundamentales.get("divisa_financiera"))) or "No hay cifras disponibles.",
        color=COLOR_ACTUALIDAD,
    )
    noticias = noticias_del_activo(informe.get("evidencias") or [], radar["destacado"]["nombre"])
    if noticias:
        bloques = [bloque_noticia(noticia, titulares.get(noticia["id"])) for noticia in noticias]
        tarjeta.add_field(name="📰 Noticias de la empresa", value="\n\n".join(bloques), inline=False)
    return _cerrar(tarjeta, informe, radar, fundamentales)


def crear_informe_radar(informe):
    radar = informe.get("oportunidades") or {}
    activo = radar.get("destacado")
    if not activo:
        tarjeta = discord.Embed(title="🎯 Hoy no destaca ninguna empresa", color=GRIS)
        tarjeta.description = (
            "Ninguna reúne a la vez un buen comportamiento en bolsa y unas cuentas sólidas.\n"
            "Es un resultado normal: no todos los días hay una oportunidad clara."
        )
        if radar.get("activos_analizados", 0) < len(EMPRESAS):
            tarjeta.title, tarjeta.color = "⚠️ Radar incompleto", AMARILLO
            tarjeta.description = "No se han podido analizar todas las empresas. No significa que no haya oportunidades."
        tarjeta.set_author(name=TITULO)
        return [_cerrar(tarjeta, informe, radar)]

    fundamentales = informe.get("fundamentales") or activo.get("fundamentales") or {}
    puntos = puntos_del_activo(activo, fundamentales.get("metricas") or {})
    ia = informe.get("analisis_ia")
    entrada = (ia.get("entrada_activo") or {}) if isinstance(ia, dict) else None
    return [
        _tarjeta_activo(activo, radar),
        _tarjeta_ia(entrada, *puntos),
        _tarjeta_empresa(informe, radar, fundamentales, (entrada or {}).get("titulares") or {}),
    ]
