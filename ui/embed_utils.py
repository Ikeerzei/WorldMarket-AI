import io
import logging

import discord


# LÍMITES DE DISCORD

MAX_CARACTERES = 5900
MAX_CAMPOS = 25
MAX_VALOR_CAMPO = 1024
MAX_NOMBRE_CAMPO = 256
MAX_TARJETAS = 10

logger = logging.getLogger(__name__)


# DIVIDIR CAMPOS DEMASIADO LARGOS

def dividir_texto(texto):
    if len(texto) <= MAX_VALOR_CAMPO:
        return [texto or "No disponible."]

    partes = []
    bloque = ""

    for linea in texto.splitlines(keepends=True):
        # NO ROMPER ENLACES NI REFERENCIAS

        if len(linea) > MAX_VALOR_CAMPO:
            raise ValueError(
                "Linea demasiado larga para Discord"
            )

        if len(bloque) + len(linea) > MAX_VALOR_CAMPO:
            if bloque.strip():
                partes.append(bloque.strip())

            bloque = ""

        bloque += linea

    if bloque.strip():
        partes.append(bloque.strip())

    return partes or ["No disponible."]


# CREAR UNA PÁGINA DEL INFORME

def crear_pagina(embed, continuacion=False):
    datos = embed.to_dict()

    datos.pop("fields", None)

    if continuacion:
        datos.pop("description", None)

        titulo = datos.get(
            "title", "WorldMarket AI"
        )

        datos["title"] = (
            titulo[:230] + " | Continuación"
        )

    return discord.Embed.from_dict(datos)


# COMPROBAR Y DIVIDIR EL INFORME

def dividir_embed(embed):
    paginas = []

    pagina = crear_pagina(embed)

    for campo in embed.fields:
        partes = dividir_texto(campo.value)

        for i, parte in enumerate(partes):
            nombre = campo.name

            if i > 0:
                nombre = (
                    nombre[:240] + " (cont.)"
                )

            nombre = nombre[:MAX_NOMBRE_CAMPO]

            if not nombre.strip():
                nombre = "Información"

            caracteres = len(nombre) + len(parte)

            if (
                len(pagina) + caracteres > MAX_CARACTERES
                or len(pagina.fields) >= MAX_CAMPOS
            ):
                if pagina.fields:
                    paginas.append(pagina)

                pagina = crear_pagina(
                    embed,
                    continuacion=True
                )

            if len(pagina) + caracteres > MAX_CARACTERES:
                raise ValueError(
                    "Contenido incompatible con los limites"
                )

            pagina.add_field(
                name=nombre,
                value=parte,
                inline=campo.inline and len(partes) == 1
            )

    paginas.append(pagina)

    # COMPROBACIÓN FINAL

    for pagina in paginas:
        if len(pagina) > MAX_CARACTERES:
            raise ValueError(
                "Pagina demasiado larga"
            )

        if len(pagina.fields) > MAX_CAMPOS:
            raise ValueError(
                "Demasiados campos"
            )

        if len(pagina.title or "") > 256:
            raise ValueError(
                "Titulo demasiado largo"
            )

        if len(pagina.description or "") > 4096:
            raise ValueError(
                "Descripcion demasiado larga"
            )

        if len(pagina.footer.text or "") > 2048:
            raise ValueError(
                "Pie demasiado largo"
            )

        if len(pagina.author.name or "") > 256:
            raise ValueError(
                "Autor demasiado largo"
            )

    return paginas


# RECUPERACIÓN DE INFORMES EXCESIVAMENTE LARGOS

def crear_archivo_informe(embed):
    lineas = [
        embed.title or "WorldMarket AI",
        embed.description or ""
    ]

    for campo in embed.fields:
        lineas.extend([
            "",
            campo.name,
            campo.value
        ])

    lineas.extend([
        "",
        embed.footer.text or ""
    ])

    contenido = "\n".join(lineas)

    return discord.File(
        io.BytesIO(
            contenido.encode("utf-8")
        ),
        filename="WorldMarketAI_informe.md"
    )


# ENVIAR EL INFORME COMPLETO

async def enviar_informe(ctx, mensaje, informe):
    """Envía una tarjeta o varias. Si caben juntas, viajan en un único mensaje."""
    tarjetas = informe if isinstance(informe, list) else [informe]
    try:
        paginas = [pagina for tarjeta in tarjetas for pagina in dividir_embed(tarjeta)]

    except ValueError as error:
        logger.warning(
            "Informe incompatible con Discord: %s",
            error
        )

        await mensaje.edit(
            content=(
                "⚠️ El informe supera los limites "
                "de Discord. Se adjunta completo."
            ),
            embed=None
        )

        for tarjeta in tarjetas:
            await ctx.send(
                file=crear_archivo_informe(tarjeta)
            )

        return

    # VARIAS TARJETAS EN UN SOLO MENSAJE

    if (
        1 < len(paginas) == len(tarjetas) <= MAX_TARJETAS
        and sum(map(len, paginas)) <= MAX_CARACTERES
    ):
        await mensaje.edit(content=None, embeds=paginas)
        logger.info("Informe enviado en un mensaje con %s tarjetas", len(paginas))
        return

    # EDITAR EL MENSAJE ORIGINAL

    await mensaje.edit(
        content=None,
        embed=paginas[0]
    )

    # ENVIAR LAS PÁGINAS ADICIONALES

    for pagina in paginas[1:]:
        await ctx.send(
            embed=pagina
        )

    logger.info(
        "Informe enviado en %s mensaje(s)",
        len(paginas)
    )
