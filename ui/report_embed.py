"""Presentación de `!act`: datos, lectura de la IA y actualidad, en tres tarjetas."""

from datetime import datetime, timedelta

import discord

from analysis.market_insights import (
    bolsa_vigente,
    comparar_volatilidad,
    dia,
    elegir_noticias,
    empresas_destacadas,
    mecanismo,
    proximos_eventos,
    publicaciones_aptas,
)
from analysis.source_validation import obtener_fecha, url_publica_valida
from ui.formato import (
    AMARILLO,
    COLOR_ACTUALIDAD,
    COLOR_IA,
    ZONA_HORARIA,
    campo_calidad,
    color_variacion,
    fecha_agenda,
    fecha_visible,
    formato_porcentaje,
    formato_precio,
    linea_variacion,
    numero_valido,
    texto_seguro,
)


FONDO = "Fidelity MSCI World Index Fund P EUR Acc"
# El valor de un día se publica al siguiente o al otro. Más laborables sin dato ya son un retraso.
MAX_SESIONES_SIN_VALOR = 2
# Lo que falta en el informe si falla cada servicio. Los del fondo, la bolsa y las noticias tienen su propio aviso.
SERVICIOS_OPCIONALES = {
    "Analisis de empresas": "Empresas de la bolsa mundial no disponibles",
    "Movimiento normal": "Movimiento normal de la bolsa no disponible",
    "Inteligencia artificial": "IA no disponible",
}
SERVICIOS_INTERNOS = {"Calendario bursatil", "MSCI World ETF", "Guardar historial", "Guardar noticias", "Guardar informe"}
ISIN_FONDO = "IE00BYX5NX33"

MEDIOS = {"CNBC": "CNBC", "The Guardian": "The Guardian", "Investing": "Investing.com", "BLS": "BLS"}


def _medio(fuente):
    return next((nombre for prefijo, nombre in MEDIOS.items() if fuente.startswith(prefijo)), fuente)


# TARJETA 1: DATOS OBSERVADOS

def _nav_valido(fidelity):
    """Solo el fondo identificado por su ISIN puede aparecer como valor principal."""
    return (
        numero_valido(fidelity.get("ultimo_valor"))
        and fidelity["ultimo_valor"] > 0
        and fidelity.get("divisa") == "EUR"
        and fidelity.get("isin_esperado") == ISIN_FONDO
        and fidelity.get("identificador_contrastado") is True
        and fidelity.get("alerta_anomalia") is not True
        and fidelity.get("estado_dato") in ("actual", "cache_antigua")
        and fecha_visible(fidelity.get("fecha_referencia")) is not None
    )


def _evolucion_fondo(fidelity):
    if fidelity.get("estado_dato") != "actual":
        return []
    ultima = datetime.fromisoformat(fidelity["fecha_referencia"]).date()
    lineas = []
    for plazo, campo, campo_base in (
        ("Último día", "variacion", "fecha_base"),
        ("Última semana", "variacion_semanal", "variacion_semanal_fecha_base"),
        ("Último mes", "variacion_mensual", "variacion_mensual_fecha_base"),
    ):
        base = dia(fidelity.get(campo_base))
        if numero_valido(fidelity.get(campo)) and base and base < ultima:
            lineas.append(linea_variacion(plazo, fidelity[campo], base))
    return lineas


def _bolsa_mundial(informe, corte):
    tendencias = informe.get("tendencias") or {}
    vigentes, final, esperada = bolsa_vigente(tendencias)
    lineas = [
        linea_variacion(plazo, vigentes[periodo]["variacion"], dia(vigentes[periodo]["fecha_base"]))
        for plazo, periodo in (("Última semana", "semanal"), ("Último mes", "mensual"), ("Último año", "anual"))
        if periodo in vigentes
    ]
    if vigentes and final < esperada:
        lineas.append(f"⚠️ Datos hasta el {final:%d/%m}: el proveedor va con retraso")
    if oscilaciones := comparar_volatilidad(tendencias):
        lineas.append(f"Oscilaciones {oscilaciones}")
    sesion, suman, restan = empresas_destacadas(informe.get("empresas"), corte)
    empresas = [
        f"{etiqueta} {', '.join(nombres)}" for etiqueta, nombres in (("suben", suman), ("bajan", restan)) if nombres
    ]
    if empresas:
        lineas.append(texto_seguro(f"Sesión del {sesion:%d/%m}: {'; '.join(empresas)}", 300))
    if lineas:
        lineas.append("*Referencia: ETF IWDA, que sigue el mismo índice*")
    return lineas


def _movimiento_normal(informe):
    """Cuánto suele moverse la bolsa, sin decir hacia dónde. Solo si el histórico está al día."""
    if not bolsa_vigente(informe.get("tendencias"))[0]:
        return []
    plazos = (informe.get("movimiento_normal") or {}).get("plazos") or {}
    lineas = [
        f"{nombre} · entre **{formato_porcentaje(datos['inferior_pct'], 1)}** y **{formato_porcentaje(datos['superior_pct'], 1)}**"
        for nombre, datos in (("Próxima semana", plazos.get("semana") or {}), ("Próximo mes", plazos.get("mes") or {}))
        if datos.get("estado") == "publicable"
    ]
    base = dia((informe.get("movimiento_normal") or {}).get("fecha_base"))
    if not lineas or base is None:
        return []
    return [*lineas, f"*Desde el cierre del {base:%d/%m}. Reúne 8 de cada 10 resultados pasados; no indica si subirá o bajará.*"]


def _tarjeta_datos(informe, corte):
    fidelity = informe.get("fidelity") or {}
    valido = _nav_valido(fidelity)
    antiguo = fidelity.get("estado_dato") == "cache_antigua"
    if valido:
        publicado = fecha_visible(fidelity["fecha_referencia"])
        lineas = [
            f"## {formato_precio(fidelity['ultimo_valor'])}", f"Último valor liquidativo publicado, del **{publicado}**",
        ]
        if not antiguo and sesiones_sin_valor(fidelity, corte) > MAX_SESIONES_SIN_VALOR:
            lineas.append("⚠️ El proveedor va con retraso: ya debería haber un valor más reciente.")
        if antiguo:
            dias = fidelity.get("antiguedad_dias")
            lineas.append(f"⚠️ Este valor es de hace {dias} {'día' if dias == 1 else 'días'}: no hay uno más reciente fiable.")
        if fidelity.get("alerta_anomalia_bloqueada") is True:
            lineas.append("⚠️ Se ha descartado el último dato recibido por una variación anómala.")
    elif fidelity.get("estado_dato") == "anomalia_bloqueada":
        lineas = ["## Valor no disponible", "El dato recibido tiene una variación anómala y no hay otro guardado."]
    else:
        lineas = ["## Valor no disponible", "El proveedor no ha entregado un valor con la identidad del fondo comprobada."]

    evolucion = _evolucion_fondo(fidelity) if valido else []
    variacion = fidelity.get("variacion") if evolucion else None
    enlace = fidelity.get("fuente") if valido else None
    tarjeta = discord.Embed(
        title=FONDO,
        url=enlace if url_publica_valida(enlace) else None,
        description="\n".join(lineas),
        color=AMARILLO if not valido or antiguo else color_variacion(variacion),
    )
    tarjeta.set_author(name="WorldMarket AI · Informe de mercado")
    if evolucion:
        tarjeta.add_field(name="📈 Evolución del fondo", value="\n".join(evolucion), inline=False)
    if bolsa := _bolsa_mundial(informe, corte):
        tarjeta.add_field(name="🌍 Bolsa mundial", value="\n".join(bolsa), inline=False)
    if movimiento := _movimiento_normal(informe):
        tarjeta.add_field(name="📏 Movimiento normal de la bolsa", value="\n".join(movimiento), inline=False)
    return tarjeta


# TARJETA 2: INTERPRETACIÓN DE LA IA

def _tarjeta_ia(informe):
    ia = informe.get("analisis_ia")
    tarjeta = discord.Embed(title="🧠 Lectura de la IA", color=COLOR_IA)
    if not isinstance(ia, dict):
        fallo = any(error.get("servicio") == "Inteligencia artificial" for error in informe.get("errores") or [])
        tarjeta.description = (
            "La IA no está disponible ahora mismo. El resto del informe sigue siendo válido."
            if fallo else "Hoy no hay datos ni noticias suficientes para una lectura."
        )
        return tarjeta

    if ia.get("resumen"):
        tarjeta.description = texto_seguro(ia["resumen"], 700)
    for apartado, nombre in (("a_favor", "🟢 A favor"), ("en_contra", "🔴 Riesgo a vigilar")):
        if frase := (ia.get(apartado) or {}).get("texto"):
            tarjeta.add_field(name=nombre, value=texto_seguro(frase, 320), inline=False)
    if not tarjeta.description and not tarjeta.fields:
        tarjeta.description = "Hoy no hay una lectura con respaldo suficiente en las fuentes."
    tarjeta.set_footer(text="Interpretación automática de los datos y noticias. No es una predicción.")
    return tarjeta


# TARJETA 3: ACTUALIDAD, AGENDA Y CALIDAD

def bloque_noticia(publicacion, titular=None, explicacion=None):
    """Titular enlazado, explicación, matiz de la fuente y procedencia."""
    titular = texto_seguro(titular or publicacion["titulo"], 160).replace("[", "(").replace("]", ")")
    lineas = [f"**[{titular}]({publicacion['enlace']})**"]
    if explicacion:
        lineas.append(explicacion)
    if publicacion.get("estado_informativo") == "rumor_o_especulacion":
        lineas.append("⚠️ Es un rumor sin confirmar.")
    elif publicacion.get("negacion_comunicada"):
        lineas.append("ℹ️ La fuente comunica un desmentido.")
    elif publicacion.get("estado_afirmacion") == "disputado_o_contradictorio":
        lineas.append("⚠️ Hay versiones que se contradicen.")
    publicada = obtener_fecha(publicacion["fecha"]).astimezone(ZONA_HORARIA)
    lineas.append(f"*{texto_seguro(_medio(publicacion['fuente']), 50)} · {publicada:%d/%m/%Y}*")
    return "\n".join(lineas)


def _noticias(informe, corte):
    """Noticias elegidas por la IA; sin ella, las más relevantes según las reglas de Python."""
    publicaciones = publicaciones_aptas(informe.get("evidencias") or [], corte)
    ia = informe.get("analisis_ia")
    if isinstance(ia, dict):
        por_id = {publicacion["id"]: publicacion for publicacion in publicaciones}
        elegidas = [(por_id[n["id"]], n) for n in ia.get("noticias") or [] if n.get("id") in por_id]
    else:
        elegidas = [(publicacion, {}) for publicacion in elegir_noticias(publicaciones)]

    bloques, explicaciones = [], set()
    for publicacion, explicada in elegidas:
        explicacion = texto_seguro(explicada.get("por_que_importa") or mecanismo(publicacion), 320)
        # Dos noticias del mismo tema pueden compartir la explicación: solo se escribe una vez.
        nueva = explicacion if explicacion not in explicaciones else None
        explicaciones.add(explicacion)
        bloques.append(bloque_noticia(publicacion, explicada.get("titular"), nueva))
    return bloques


def sesiones_sin_valor(fidelity, corte):
    """Días laborables completos transcurridos desde el último valor del fondo."""
    fecha = dia(fidelity.get("fecha_referencia"))
    if fecha is None or corte is None:
        return 0
    hoy = corte.astimezone(ZONA_HORARIA).date()
    return sum((fecha + timedelta(days=paso)).weekday() < 5 for paso in range(1, (hoy - fecha).days))


def calidad_noticias(informe):
    """Si responden suficientes fuentes de noticias, y el texto que lo cuenta."""
    fuentes = [fuente.get("estado") for fuente in informe.get("estado_fuentes") or []]
    responden = fuentes.count("Correcto")
    if not responden:
        return False, "Noticias: ninguna fuente ha respondido"
    return responden >= len(fuentes) * 0.7, f"Noticias: responden {responden} de {len(fuentes)} fuentes"


def _calidad(informe, corte):
    fidelity = informe.get("fidelity") or {}
    fallidos = {error.get("servicio") for error in informe.get("errores") or []}
    correctos, avisos = [], []

    if _nav_valido(fidelity) and fidelity.get("estado_dato") == "actual" and sesiones_sin_valor(fidelity, corte) > MAX_SESIONES_SIN_VALOR:
        avisos.append("Fondo: el proveedor va con retraso")
    elif _nav_valido(fidelity) and fidelity.get("estado_dato") == "actual":
        correctos.append(f"Fondo: ISIN comprobado en {fidelity.get('proveedor') or 'su fuente'}")
    else:
        avisos.append("Fondo: sin un valor reciente comprobado")

    suficientes, texto = calidad_noticias(informe)
    (correctos if suficientes else avisos).append(texto)

    vigentes, final, esperada = bolsa_vigente(informe.get("tendencias"))
    if not vigentes:
        avisos.append("Bolsa mundial: sin datos recientes comparables")
    elif final < esperada:
        avisos.append(f"Bolsa mundial: datos de Yahoo hasta el {final:%d/%m}")
    elif "mensual" not in vigentes:
        avisos.append("Bolsa mundial: sin dato mensual, faltan precios en Yahoo")
    else:
        correctos.append("Bolsa mundial: datos de Yahoo al día")
    agenda = (informe.get("calendario_economico") or {}).get("estado_fuentes") or []
    sin_agenda = [fuente.get("fuente") for fuente in agenda if fuente.get("estado") != "OK"]
    if "Calendario economico" in fallidos or (agenda and len(sin_agenda) == len(agenda)):
        avisos.append("Agenda económica no disponible")
    elif sin_agenda:
        avisos.append(f"Agenda económica incompleta: no responde {', '.join(map(str, sin_agenda))}")
    avisos += [aviso for servicio, aviso in SERVICIOS_OPCIONALES.items() if servicio in fallidos]
    if fallidos & SERVICIOS_INTERNOS:
        avisos.append("Algún servicio auxiliar no ha respondido")
    return campo_calidad(correctos, avisos)


def _tarjeta_actualidad(informe, corte, ahora):
    noticias = _noticias(informe, corte)
    tarjeta = discord.Embed(
        title="📰 Noticias importantes",
        description="\n\n".join(noticias) or "Hoy no hay noticias con peso suficiente para la bolsa mundial.",
        color=COLOR_ACTUALIDAD,
    )
    eventos = proximos_eventos(informe.get("evidencias") or [], ahora)
    if eventos:
        tarjeta.add_field(
            name="📅 Próximos acontecimientos",
            value="\n".join(
                f"**{fecha_agenda(evento['momento'], evento['con_hora'])}** · {texto_seguro(evento['nombre'], 120)}"
                for evento in eventos
            ),
            inline=False,
        )
    nombre, calidad = _calidad(informe, corte)
    tarjeta.add_field(name=nombre, value=calidad, inline=False)
    actualizado = fecha_visible(informe.get("fecha_generacion")) or "hora desconocida"
    tarjeta.set_footer(text=f"Actualizado: {actualizado} (Madrid)\nInformación, no recomendación de inversión.")
    return tarjeta


def crear_informe_mercado(informe):
    corte = obtener_fecha(informe.get("corte") or informe.get("fecha_generacion"))
    generacion = obtener_fecha(informe.get("fecha_generacion"))
    # El análisis tarda: una cita que empezó mientras tanto ya no es «próxima».
    ahora = max(corte, generacion) if corte and generacion else corte or generacion
    return [_tarjeta_datos(informe, corte), _tarjeta_ia(informe), _tarjeta_actualidad(informe, corte, ahora)]
