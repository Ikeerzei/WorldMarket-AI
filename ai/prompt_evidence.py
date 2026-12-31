"""Versión breve de las noticias que lee el modelo de IA.

Python conserva las evidencias completas. El modelo solo recibe lo que necesita: cada dato de
más ocupa contexto y lo distrae.
"""

from ai.text_checks import quitar_ordenes


MAX_RESUMEN = 450


def recortar(texto, limite):
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


def es_matizada(noticia):
    """Desmentido, contradicción, apoyo parcial o rumor: su matiz puede estar al final del texto."""
    return bool(
        noticia.get("negacion_comunicada")
        or noticia.get("estado_informativo") == "rumor_o_especulacion"
        or noticia.get("estado_afirmacion") not in (None, "sin_verificar")
    )


def resumen_para_modelo(noticia, limite=MAX_RESUMEN):
    resumen = quitar_ordenes(noticia.get("resumen"))
    return resumen if es_matizada(noticia) else recortar(resumen, limite)
