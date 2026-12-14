from datetime import datetime, timezone
from unittest import TestCase

from analysis.market_insights import construir_claves_mercado
from ui.report_embed import crear_embed


class PruebasClavesEventos(TestCase):
    def test_varias_publicaciones_del_mismo_evento_ocupan_una_clave(self):
        evidencia = {
            "id": "NOTICIA_1", "titulo": "Fed mantiene tipos", "fecha": "2026-12-10T14:00:00+00:00",
            "fuente": "CNBC", "enlace": "https://www.cnbc.com/2026/12/10/example.html",
            "categoria_fuente": "Medio financiero", "uso_evidencia": "Actualidad financiera",
            "relevancia": "Alta", "evento_id": "EVT-01",
        }
        segunda = {**evidencia, "id": "NOTICIA_2", "titulo": "Reserva Federal deja los tipos estables", "fuente": "Reuters", "enlace": "https://www.reuters.com/markets/example/", "evento_id": "EVT-01"}
        informe = {
            "corte": datetime(2026, 12, 10, 15, tzinfo=timezone.utc).isoformat(),
            "evidencias": [evidencia, segunda],
        }
        claves = construir_claves_mercado(informe)
        noticias = [clave for clave in claves if clave["origen"] == "publicacion"]
        self.assertEqual(len(noticias), 1)

    def test_embed_presenta_noticia_sencilla_con_fuente_y_fecha_sin_cotizacion_auxiliar(self):
        reaccion = {
            "estado": "observado", "movimiento_pct": 1.25,
            "fecha_cierre_antes": "2026-12-09", "fecha_cierre_despues": "2026-12-10",
            "causalidad": "no_establecida",
        }
        evidencia = {
            "id": "NOTICIA_1", "titulo": "Fed mantiene tipos", "fecha": "2026-12-10T14:00:00+00:00",
            "fuente": "CNBC", "enlace": "https://www.cnbc.com/2026/12/10/example.html",
            "categoria_fuente": "Medio financiero", "uso_evidencia": "Actualidad financiera",
            "relevancia": "Alta", "evento_id": "EVT-01", "evento_repeticion_lote": "sin_repeticion_detectada",
            "estado_informativo": "sin_confirmar", "mecanismo_economico_posible": "Puede alterar expectativas de tipos.",
            "reaccion_mercado_observada": reaccion,
        }
        informe = {
            "corte": datetime(2026, 12, 10, 15, tzinfo=timezone.utc).isoformat(),
            "fecha_generacion": datetime(2026, 12, 10, 15, tzinfo=timezone.utc).isoformat(),
            "evidencias": [evidencia, {"id": "HISTORICO", "datos": {}}],
            "analisis_ia": {"claves_mercado": [{
                "titulo": "Tipos estables", "impacto": "Mixto",
                "explicacion": "Pueden influir en el coste de financiacion de las empresas.",
                "fuentes": ["NOTICIA_1"],
            }]},
        }
        embed = crear_embed(informe)
        noticias = next(campo.value for campo in embed.fields if campo.name == "NOTICIAS IMPORTANTES")
        self.assertIn("Tipos estables", noticias)
        self.assertIn("Por que importa", noticias)
        self.assertIn("CNBC", noticias)
        self.assertIn("10/12/2026", noticias)
        self.assertNotIn("1,25 %", noticias)
        self.assertNotIn("IWDA", noticias)
