from types import UnionType
from typing import Union, get_args, get_origin

import discord
from discord.ext import commands

from ui.embed_utils import (
    MAX_CAMPOS,
    MAX_CARACTERES,
    MAX_NOMBRE_CAMPO,
    MAX_VALOR_CAMPO,
    crear_pagina,
)


def _sin_restricciones(comando):
    cog = comando.cog
    return (
        comando.enabled
        and not comando.hidden
        and not comando.checks
        and (cog is None or type(cog).cog_check is commands.Cog.cog_check)
    )


def _se_muestra(comando):
    titulo = comando.extras.get("titulo_ayuda")
    if not isinstance(titulo, str) or not titulo.strip():
        return False
    return all(_sin_restricciones(parte) for parte in [comando, *comando.parents])


def _argumentos(comando):
    if comando.usage is not None:
        return comando.usage

    partes = []
    # La firma de Discord.py también puede mostrar valores predeterminados.
    for parametro in comando.clean_params.values():
        anotacion = parametro.annotation
        admite_omision = (
            get_origin(anotacion) in (Union, UnionType)
            and type(None) in get_args(anotacion)
        )
        nombre = getattr(parametro, "displayed_name", None) or parametro.name
        if parametro.kind is parametro.VAR_POSITIONAL:
            nombre += "..."
            obligatorio = comando.require_var_positional
        elif isinstance(anotacion, commands.Greedy):
            nombre += "..."
            obligatorio = False
        else:
            obligatorio = parametro.required and not admite_omision
        partes.append(f"<{nombre}>" if obligatorio else f"[{nombre}]")

    return " ".join(partes)


def _longitud(texto):
    return len(texto.encode("utf-16-le")) // 2


def _acotar(texto, limite):
    contenido = texto.encode("utf-16-le")
    if len(contenido) <= limite * 2:
        return texto
    return contenido[:(limite - 1) * 2].decode("utf-16-le", errors="ignore").rstrip() + "…"


def _campo_ayuda(comando, prefijo):
    invocacion = f"{prefijo}{comando.qualified_name}"
    titulo = comando.extras["titulo_ayuda"].strip()
    padre = f"{comando.full_parent_name} " if comando.parent else ""
    nombres = " / ".join([invocacion, *(f"{prefijo}{padre}{alias}" for alias in comando.aliases)])
    icono = comando.extras.get("icono_ayuda")
    if isinstance(icono, str) and icono.strip():
        nombres = f"{icono.strip()} {nombres}"
    nombre = _acotar(f"{nombres} — {titulo}", MAX_NOMBRE_CAMPO)
    descripcion = (comando.brief or "").strip() or "Sin descripción disponible."

    argumentos = _argumentos(comando)
    ejemplo = comando.extras.get("ejemplo_ayuda")
    limite_detalle = MAX_VALOR_CAMPO // 3
    detalles = ""
    if argumentos:
        uso = _acotar(f"{invocacion} {argumentos}", limite_detalle)
        detalles += f"\n**Uso** · `{uso}`"
    if isinstance(ejemplo, str) and ejemplo.strip():
        detalles += f"\n**Ejemplo** · `{_acotar(ejemplo.strip(), limite_detalle)}`"

    return nombre, _acotar(descripcion, MAX_VALOR_CAMPO - _longitud(detalles)) + detalles


def crear_paginas_ayuda(bot, prefijo):
    visibles = sorted(
        (comando for comando in bot.walk_commands() if _se_muestra(comando)),
        key=lambda comando: (comando.qualified_name.casefold(), comando.qualified_name)
    )

    pagina = discord.Embed(
        title="🌍 WorldMarket AI | Centro de ayuda",
        description="Descubre todo lo que puedes hacer con WorldMarket AI.",
        color=discord.Color.blurple()
    )
    cantidad = len(visibles)
    etiqueta = "comando disponible" if cantidad == 1 else "comandos disponibles"
    pagina.set_footer(text=f"{cantidad} {etiqueta} · WorldMarket AI")
    paginas = [pagina]
    caracteres = _longitud(pagina.title + pagina.description + pagina.footer.text)

    for comando in visibles:
        nombre, valor = _campo_ayuda(comando, prefijo)
        longitud_campo = _longitud(nombre) + _longitud(valor)
        if len(pagina.fields) >= MAX_CAMPOS or caracteres + longitud_campo > MAX_CARACTERES:
            pagina = crear_pagina(paginas[0], continuacion=True)
            paginas.append(pagina)
            caracteres = _longitud(pagina.title + pagina.footer.text)
        pagina.add_field(name=nombre, value=valor, inline=False)
        caracteres += longitud_campo

    return paginas
