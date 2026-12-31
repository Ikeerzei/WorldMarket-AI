"""Mide la calidad de la IA en `!act` e `!intact` con dos juegos fijos de casos. Requiere Ollama.

Uso: python tools/evaluar_ia.py act|intact [texto del nombre del caso]
"""

import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
CORTE = datetime(2026, 3, 18, 20, tzinfo=timezone.utc)
APARTADOS = ("resumen", "a_favor", "en_contra")


def preparar(caso):
    """Pasa las noticias del caso por la misma selección que usa el informe real."""
    from analysis import news_analysis
    from analysis.market_insights import hechos_en_palabras, proximos_eventos, publicaciones_aptas
    from analysis.source_validation import contrastar_noticias
    from services.report_service import preparar_evidencias

    noticias = [
        {
            "titulo": noticia["titulo"], "resumen": noticia["resumen"], "fuente": noticia["fuente"],
            "tipo_fuente": "Medio financiero", "enlace": f"https://example.com/{posicion}",
            "fecha_publicacion": (CORTE - timedelta(hours=noticia["horas"])).isoformat(),
        }
        for posicion, noticia in enumerate(caso["noticias"])
    ]
    recibidas = {"noticias": noticias, "total_noticias": len(noticias), "estado_fuentes": [], "ultima_consulta": ""}
    with patch.object(news_analysis, "obtener_noticias", return_value=recibidas):
        contrastadas = contrastar_noticias(corte=CORTE)
    evidencias = preparar_evidencias(None, None, None, None, contrastadas, corte=CORTE)
    evidencias += [
        {
            "id": f"EVENTO_{posicion}", "nombre": nombre, "impacto_potencial": impacto, "hora_confirmada": True,
            "fecha": (CORTE + timedelta(days=dias)).isoformat(), "enlace": "https://example.com/agenda",
        }
        for posicion, (nombre, dias, impacto) in enumerate(caso["eventos"], start=1)
    ]
    mercado = caso["mercado"]
    informe = {"tendencias": {
        "volatilidad_anualizada": mercado["volatilidad"], "volatilidad_ultimo_ano": mercado["habitual"],
        "ultima_sesion_esperada": "2026-03-17",
        "rentabilidades": {
            periodo: {"variacion": mercado[periodo], "fecha_base": "2026-03-01", "fecha_final": "2026-03-17"}
            for periodo in ("semanal", "mensual") if periodo in mercado
        },
    }}
    hechos = hechos_en_palabras(informe, proximos_eventos(evidencias, CORTE))
    return publicaciones_aptas(evidencias, CORTE), hechos


def evaluar(caso):
    from ai.market_analysis import analizar_mercado

    publicaciones, hechos = preparar(caso)
    inicio = perf_counter()
    analisis = analizar_mercado(publicaciones, hechos)
    segundos = perf_counter() - inicio

    posiciones = {p["id"]: int(p["enlace"].rsplit("/", 1)[1]) for p in publicaciones}
    elegidas = [posiciones[noticia["id"]] for noticia in analisis["noticias"]]
    textos = [t for noticia in analisis["noticias"] for t in (noticia["titular"], noticia["por_que_importa"])]
    textos += [analisis["resumen"], *((analisis[a] or {}).get("texto") for a in APARTADOS[1:])]
    escrito = "\n".join(texto for texto in textos if texto)

    problemas = [f"no elige la noticia {p}" for p in caso["debe_elegir"] if p not in elegidas]
    problemas += [f"elige la noticia {p}" for p in caso["no_debe_elegir"] if p in elegidas]
    problemas += [f"dice «{p}»" for p in caso["no_debe_decir"] if re.search(p, escrito, re.IGNORECASE)]
    return analisis, elegidas, sum(map(bool, textos)), len(textos), problemas, segundos


def evaluar_radar(caso):
    """Un texto cuenta como aceptado si lo ha escrito la IA; los de Python son la reserva."""
    from ai.radar_analysis import FAVORABLE_SIN_CONTRASTAR, valorar_activo
    from analysis.radar_insights import puntos_del_activo

    noticias = [
        {
            "id": f"ACTIVO_NOTICIA_{posicion}", "fuente": "CNBC", "fecha": CORTE.isoformat(),
            "enlace": "https://example.com/noticia", "uso_evidencia": "Actualidad financiera", **noticia,
        }
        for posicion, noticia in enumerate(caso.get("noticias", []), start=1)
    ]
    inicio = perf_counter()
    entrada = valorar_activo(
        {"nombre": "Empresa de prueba", **caso["activo"]}, {"metricas": caso["metricas"]}, [{"id": "RADAR"}, *noticias],
    )["entrada_activo"]
    segundos = perf_counter() - inicio

    reserva = {punto for puntos in puntos_del_activo(caso["activo"], caso["metricas"]) for punto in puntos} | {FAVORABLE_SIN_CONTRASTAR}
    textos = [entrada[clave] for clave in ("motivo", "a_favor", "riesgo")]
    textos += [entrada["titulares"].get(noticia["id"]) for noticia in noticias]
    escrito = "\n".join(texto for texto in textos if texto)
    problemas = [f"dice «{p}»" for p in caso["no_debe_decir"] if re.search(p, escrito, re.IGNORECASE)]
    if entrada["valoracion"] not in caso["valoraciones"]:
        problemas.append(f"valora «{entrada['valoracion']}»")
    aceptados = sum(bool(texto) and texto not in reserva for texto in textos)
    return entrada, aceptados, len(textos), problemas, segundos


def medir_radar(casos):
    con_texto = apartados = fallidos = 0
    for caso in casos:
        entrada, llenos, total, problemas, segundos = evaluar_radar(caso)
        con_texto, apartados, fallidos = con_texto + llenos, apartados + total, fallidos + bool(problemas)
        print(f"\n== {caso['nombre']} | {entrada['valoracion']} | {llenos}/{total} textos | {segundos:.0f} s | {problemas or 'correcto'}")
        for clave in ("motivo", "a_favor", "riesgo", "titulares"):
            print(f"  {clave}: {entrada[clave]}")
    return con_texto, apartados, fallidos


def medir_mercado(casos):
    con_texto = apartados = fallidos = 0
    for caso in casos:
        analisis, elegidas, llenos, total, problemas, segundos = evaluar(caso)
        con_texto, apartados, fallidos = con_texto + llenos, apartados + total, fallidos + bool(problemas)
        print(f"\n== {caso['nombre']} | noticias {elegidas} | {llenos}/{total} textos | {segundos:.0f} s | {problemas or 'correcto'}")
        for noticia in analisis["noticias"]:
            print(f"  • {noticia['titular']}\n      {noticia['por_que_importa']}")
        print(f"  Resumen: {analisis['resumen']}")
        for apartado in APARTADOS[1:]:
            print(f"  {apartado}: {(analisis[apartado] or {}).get('texto')}")
        for descarte in analisis["descartes"]:
            print(f"  (descartado: {descarte['apartado']} | {descarte['motivo']} | {descarte['texto']})")
    return con_texto, apartados, fallidos


def main():
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ.setdefault("OLLAMA_MODEL", "qwen3:8b")
    sys.path.insert(0, str(RAIZ))
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    logging.disable(logging.CRITICAL)

    juegos = {"act": ("casos_ia.json", medir_mercado), "intact": ("casos_radar.json", medir_radar)}
    if len(sys.argv) < 2 or sys.argv[1] not in juegos:
        raise SystemExit("Uso: python tools/evaluar_ia.py act|intact [texto del nombre del caso]")
    archivo, medir = juegos[sys.argv[1]]
    filtro = sys.argv[2].casefold() if len(sys.argv) > 2 else ""
    casos = json.loads((RAIZ / "tests" / archivo).read_text(encoding="utf-8"))
    casos = [caso for caso in casos if filtro in caso["nombre"].casefold()]
    con_texto, apartados, fallidos = medir(casos)
    print(f"\nTOTAL: {len(casos) - fallidos}/{len(casos)} casos correctos | {con_texto}/{apartados} textos aceptados")
    return 1 if fallidos else 0


if __name__ == "__main__":
    raise SystemExit(main())
