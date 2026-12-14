from datetime import datetime, timedelta, timezone
from unittest import TestCase

from analysis.news_events import agrupar_eventos, medir_movimiento_observado, _mecanismo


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


def historial(precios=(100.0, 110.0, 120.0)):
    return {
        "ticker": "IWDA.AS", "isin_esperado": "IE00B4L5Y983",
        "identificador_contrastado": True, "estado_identidad": "confirmada",
        "divisa": "EUR", "ajustado": True,
        "fechas": ["2026-12-09", "2026-12-10", "2026-12-11"],
        "precios": list(precios),
    }


CIERRES = {
    "2026-12-09": {"cierre": "2026-12-09T17:30:00+01:00"},
    "2026-12-10": {"cierre": "2026-12-10T17:30:00+01:00"},
    "2026-12-11": {"cierre": "2026-12-11T17:30:00+01:00"},
}


class PruebasMovimientoObservado(TestCase):
    def test_mide_cambio_desde_cierre_previo_a_primero_posterior_sin_causalidad(self):
        evento = {"fecha_publicacion": "2026-12-10T14:00:00+00:00"}
        resultado = medir_movimiento_observado(evento, historial(), CIERRES)
        self.assertEqual(resultado["estado"], "observado")
        self.assertEqual(resultado["fecha_cierre_antes"], "2026-12-09")
        self.assertEqual(resultado["fecha_cierre_despues"], "2026-12-10")
        self.assertAlmostEqual(resultado["movimiento_pct"], 10.0)
        self.assertEqual(resultado["interpretacion"], "asociacion_temporal")
        self.assertEqual(resultado["causalidad"], "no_establecida")

    def test_abstiene_fecha_ausente_sin_zona_datos_incompletos_y_gap(self):
        resultado = medir_movimiento_observado({}, historial(), CIERRES)
        self.assertEqual(resultado["estado"], "abstencion")
        sin_zona = {"fecha_publicacion": "2026-12-10T14:00:00"}
        self.assertIn("zona horaria", medir_movimiento_observado(sin_zona, historial(), CIERRES)["motivo_abstencion"])
        sin_identidad = historial()
        sin_identidad["estado_identidad"] = "parcial"
        self.assertIn("confirmados", medir_movimiento_observado({"fecha_publicacion": "2026-12-10T14:00:00Z"}, sin_identidad, CIERRES)["motivo_abstencion"])
        con_gap = historial()
        con_gap["fechas"].pop(1)
        con_gap["precios"].pop(1)
        self.assertIn("todas las sesiones", medir_movimiento_observado({"fecha_publicacion": "2026-12-10T14:00:00Z"}, con_gap, CIERRES)["motivo_abstencion"])

    def test_abstiene_sin_cierre_posterior_aun_si_publicacion_tiene_fecha(self):
        evento = {"fecha_publicacion": "2026-12-11T18:00:00+01:00"}
        resultado = medir_movimiento_observado(evento, historial(), CIERRES)
        self.assertEqual(resultado["estado"], "abstencion")
        self.assertIn("posterior", resultado["motivo_abstencion"])

