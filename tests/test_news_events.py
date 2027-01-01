from datetime import datetime, timedelta, timezone
from unittest import TestCase

from analysis.news_events import agrupar_eventos, _mecanismo


T0 = datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc)


def noticia(titulo, *, horas=0, categoria="Politica monetaria", fuente="CNBC", **extra):
    return {
        "titulo": titulo,
        "resumen": extra.pop("resumen", "La decisión cambia las expectativas de tipos y condiciones financieras."),
        "fecha_publicacion": (T0 + timedelta(hours=horas)).isoformat(),
        "categorias": [categoria],
        "fuente": fuente,
        "tipo_fuente": "Medio financiero",
        **extra,
    }


class PruebasAgrupacionEventos(TestCase):
    def test_detecta_mencion_lexica_de_rumor_y_mecanismos_de_empleo_energia(self):
        eventos = agrupar_eventos([
            noticia("Rumor: Fed podrÃ­a cambiar los tipos", categoria="Politica monetaria"),
        ])
        self.assertEqual(eventos[0]["estado_informativo"], "rumor_o_especulacion")
        self.assertIn("salarios", _mecanismo(["Empleo"]))
        self.assertIn("energeticos", _mecanismo(["Energia"]))

    def test_parafrasis_misma_categoria_y_ventana_se_agrupan(self):
        noticias = [
            noticia("Fed mantiene tipos tras reunión monetaria", fuente="CNBC"),
            noticia("Reserva Federal mantiene los tipos después de reunión", horas=5, fuente="Financial Times"),
        ]
        eventos = agrupar_eventos(noticias)
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0]["id"], "EVT-01")
        self.assertEqual(len(eventos[0]["noticias"]), 2)
        self.assertEqual({n["evento_id"] for n in eventos[0]["noticias"]}, {"EVT-01"})
        self.assertEqual(eventos[0]["novedad_en_lote"], "repetido")
        self.assertEqual(eventos[0]["fecha_evento"], None)
        self.assertTrue(eventos[0]["fecha_publicacion"].endswith("+00:00"))

    def test_categoria_o_ventana_distinta_no_se_agrupa(self):
        base = noticia("Fed mantiene tipos tras reunión monetaria")
        otras = [
            noticia(base["titulo"], categoria="Resultados empresariales", horas=1),
            noticia(base["titulo"], horas=49),
        ]
        self.assertEqual(len(agrupar_eventos([base, *otras])), 3)

    def test_rumor_explicito_y_fuentes_multiples_no_dan_independencia(self):
        eventos = agrupar_eventos([
            noticia("Fed prepara recorte de tipos según fuentes", rumor=True, fuente="CNBC"),
            noticia("Reserva Federal prepara recorte de tipos", horas=1, fuente="Financial Times"),
        ])
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0]["estado_informativo"], "rumor_o_especulacion")
        self.assertEqual(eventos[0]["fuentes"], ["CNBC", "Financial Times"])
        self.assertEqual(eventos[0]["independencia_fuentes"], "no verificada")
        self.assertIn("no se considera un hecho confirmado", eventos[0]["descripcion_estado_informativo"])

    def test_publicacion_oficial_solo_confirma_que_se_publico(self):
        entrada = noticia("BCE anuncia decisión de tipos", fuente="Banco Central Europeo", tipo_fuente="Institucional", categoria_fuente="Publicacion institucional")
        evento = agrupar_eventos([entrada])[0]
        self.assertEqual(evento["estado_informativo"], "publicacion_oficial")
        self.assertIn("únicamente que esta publicación fue emitida", evento["descripcion_estado_informativo"])

    def test_repeticion_se_limita_al_lote_actual_y_ids_son_estables(self):
        lote = [
            noticia("Fed mantiene tipos tras reunión monetaria", horas=2, fuente="CNBC"),
            noticia("Reserva Federal mantiene los tipos después de reunión", horas=1, fuente="Financial Times"),
            noticia("Apple publica resultados trimestrales", categoria="Resultados empresariales", fuente="Reuters"),
        ]
        a = agrupar_eventos(lote)
        b = agrupar_eventos(lote)
        self.assertEqual([(e["id"], e["fecha_publicacion"]) for e in a], [(e["id"], e["fecha_publicacion"]) for e in b])
        self.assertEqual([e["id"] for e in a], ["EVT-01", "EVT-02"])
        evento_monetario = next(evento for evento in a if "Politica monetaria" in evento["categorias"])
        self.assertEqual(evento_monetario["novedad_en_lote"], "repetido")
        self.assertIn("no consulta un histórico anterior", evento_monetario["alcance_novedad"])

    def test_descarta_publicaciones_sin_fecha_aware_y_acontecimiento_solo_si_explicito(self):
        entrada = noticia("BCE publica decisión de política monetaria")
        entrada["fecha_publicacion"] = "2026-12-10T14:00:00"
        self.assertEqual(agrupar_eventos([entrada]), [])
        entrada = noticia("BCE publica decisión de política monetaria", fecha_evento="2026-12-09")
        self.assertEqual(agrupar_eventos([entrada])[0]["fecha_evento"], "2026-12-09")
        entrada["fecha_evento"] = "2026-12-09T23:30:00-05:00"
        self.assertEqual(agrupar_eventos([entrada])[0]["fecha_evento"], "2026-12-09")
