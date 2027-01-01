"""Formato común de los mensajes de Discord."""

import math
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import discord


ZONA_HORARIA = ZoneInfo("Europe/Madrid")
DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
MONEDAS = {"EUR": "€", "USD": "$"}
NOMBRES_MONEDAS = {"EUR": "euros", "USD": "dólares"}

VERDE = 0x23A55A
ROJO = 0xED4245
GRIS = 0x949BA4
AMARILLO = 0xF0B232
COLOR_IA = 0x5865F2
COLOR_ACTUALIDAD = 0x4E5058


def numero_valido(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def formato_porcentaje(valor, decimales=2):
    if not numero_valido(valor):
        return "No disponible"
    return f"{valor:+.{decimales}f}".replace("-", "−").replace(".", ",") + " %"


def formato_precio(valor, divisa="EUR"):
    """Entre dos y cuatro decimales, según los que publique el proveedor."""
    if not numero_valido(valor):
        return "No disponible"
    entero, decimales = f"{valor:.4f}".split(".")
    return f"{entero},{decimales.rstrip('0').ljust(2, '0')} {MONEDAS.get(divisa, divisa)}"


def formato_millones(valor, divisa):
    cantidad = f"{valor / 1e6:,.0f}".replace(",", ".").replace("-", "−")
    return f"{cantidad} millones de {NOMBRES_MONEDAS.get(divisa, divisa)}"


def linea_variacion(plazo, variacion, base):
    """Una base de otro año lleva el año: «18/12» parecería reciente en una rentabilidad anual."""
    formato = "%d/%m/%Y" if plazo == "Último año" else "%d/%m"
    return f"{marca_variacion(variacion)} {plazo} · **{formato_porcentaje(variacion)}** (desde {base:{formato}})"


def color_variacion(variacion):
    return {"🟢": VERDE, "🔴": ROJO, "⚪": GRIS}[marca_variacion(variacion)]


def campo_calidad(correctos, avisos):
    """Nombre y texto del apartado de calidad; cada aviso baja un nivel."""
    nivel = ("buena", "aceptable")[len(avisos)] if len(avisos) < 2 else "limitada"
    lineas = [*(f"✅ {texto}" for texto in correctos), *(f"⚠️ {texto}" for texto in avisos)]
    return f"🔎 Calidad de los datos: {nivel}", "\n".join(lineas)


def marca_variacion(variacion):
    """Color según lo que se ve en pantalla: un 0,00 % no es ni subida ni bajada."""
    if not numero_valido(variacion) or round(variacion, 2) == 0:
        return "⚪"
    return "🟢" if variacion > 0 else "🔴"


def fecha_visible(valor):
    """Fecha en formato español, con hora de Madrid si el dato la incluye."""
    if not isinstance(valor, str):
        return None
    try:
        fecha = datetime.fromisoformat(valor)
    except ValueError:
        return None
    if fecha.tzinfo is None:
        return fecha.strftime("%d/%m/%Y") if len(valor) == 10 else None
    return fecha.astimezone(ZONA_HORARIA).strftime("%d/%m/%Y · %H:%M")


def fecha_agenda(momento, con_hora):
    texto = f"{DIAS[momento.weekday()]} {momento.day} {MESES[momento.month - 1]}"
    return f"{texto}, {momento:%H:%M}" if con_hora else texto


def escapar_texto(texto):
    return discord.utils.escape_markdown(discord.utils.escape_mentions(texto), ignore_links=False)


def texto_seguro(texto, limite=300):
    """Quita enlaces y menciones, escapa el formato y acorta por frases completas."""
    texto = " ".join(re.sub(r"https?://\S+", "", str(texto or "")).split())
    # Informes antiguos guardados pueden traer identificadores internos.
    texto = re.sub(r"\b(?:ACTIVO_)?NOTICIA_\d+\b", "la noticia citada", texto)
    texto = re.sub(r"\bEVENTO_\d+\b", "la próxima cita económica", texto)
    texto = re.sub(r"\s+([,.;:!?])", r"\1", texto)
    if not texto:
        return "No disponible."
    if len(escapar_texto(texto)) <= limite:
        return escapar_texto(texto)

    resumen = ""
    for frase in re.split(r"(?<=[.!?])\s+", texto):
        candidato = f"{resumen} {frase}".strip()
        if len(escapar_texto(candidato)) > limite:
            break
        resumen = candidato
    if resumen:
        return escapar_texto(resumen)

    palabras = texto.split()
    while palabras:
        candidato = escapar_texto(" ".join(palabras) + "…")
        if len(candidato) <= limite:
            return candidato
        palabras.pop()
    return "…"
