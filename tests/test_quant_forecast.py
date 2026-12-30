import math
from datetime import date
from unittest import TestCase

from analysis.quant_forecast import _walk_forward, evaluar_pronostico_iwda
from services.calendar_data import cargar_calendario, sesiones_xams


def historico(n=900, drift=0.0004):
    calendario = cargar_calendario("XAMS")
    fechas = [s.date().isoformat() for s in sesiones_xams(calendario, "2010-01-04", "2025-12-31")][:n]
    precios = [100.0 * math.exp(drift * i + 0.008 * math.sin(i / 7) + 0.003 * math.sin(i / 31)) for i in range(len(fechas))]
    return {"ticker": "IWDA.AS", "divisa": "EUR", "ajustado": True, "estado_identidad": "confirmada", "identificador_contrastado": True, "fechas": fechas, "precios": precios, "fuente": "https://finance.yahoo.com/quote/IWDA.AS/history/"}, list(fechas)


class QuantForecastTests(TestCase):
    def test_xams_calendar_corrects_verified_2015_year_end_closure(self):
        calendar = cargar_calendario("XAMS")
        dates = {
            session.date().isoformat()
            for session in sesiones_xams(calendar, "2015-12-30", "2016-01-04")
        }
        self.assertIn("2015-12-30", dates)
        self.assertNotIn("2015-12-31", dates)
        self.assertIn("2016-01-04", dates)
        self.assertIn(
            "2010-12-31",
            {s.date().isoformat() for s in sesiones_xams(calendar, "2010-12-30", "2010-12-31")},
        )
        self.assertIn(
            "2026-03-06",
            {s.date().isoformat() for s in sesiones_xams(calendar, "2026-03-05", "2026-03-06")},
        )

    def test_explicit_abstention_when_history_is_not_iwda_eur_adjusted(self):
        data, sessions = historico(100)
        data["divisa"] = "USD"
        result = evaluar_pronostico_iwda(data, sesiones_esperadas=sessions)
        self.assertEqual(result["estado"], "abstencion")
        self.assertIn("moneda", result["motivo_abstencion"])

    def test_partial_identity_abstains(self):
        data, sessions = historico(100)
        data["estado_identidad"] = "parcial"
        result = evaluar_pronostico_iwda(data, sesiones_esperadas=sessions)
        self.assertIn("ISIN", result["motivo_abstencion"])

    def test_rejects_invalid_and_duplicate_dates_and_boolean_prices(self):
        data, sessions = historico(100)
        data["fechas"][5] = data["fechas"][4]
        self.assertEqual(evaluar_pronostico_iwda(data)["motivo_abstencion"], "Fechas duplicadas o no crecientes")
        data, _ = historico(100)
        data["precios"][5] = True
        self.assertEqual(evaluar_pronostico_iwda(data)["motivo_abstencion"], "Precios inválidos")

    def test_missing_exchange_session_abstains_instead_of_joining_across_gap(self):
        data, sessions = historico(100)
        data["fechas"].pop(20)
        data["precios"].pop(20)
        result = evaluar_pronostico_iwda(data, sesiones_esperadas=sessions)
        self.assertEqual(result["motivo_abstencion"], "El histórico no cubre todas las sesiones XAMS")
        self.assertEqual(result["sesiones_ausentes"], 1)

    def test_walk_forward_uses_expanding_training_and_reports_metrics(self):
        data, sessions = historico(900)
        result = evaluar_pronostico_iwda(data, sesiones_esperadas=sessions)
        week = result["resultados"]["proxima_semana"]
        month = result["resultados"]["proximo_mes"]
        self.assertGreaterEqual(week["muestras_prueba"], 30)
        self.assertIsNotNone(week["metricas_modelo"]["mae_log_pct"])
        self.assertIsNotNone(week["metricas_modelo"]["rmse_log_pct"])
        self.assertIsNotNone(week["brier_empirico"])
        self.assertIsNotNone(week["cobertura_intervalo_empirico_pct"])
        self.assertEqual(week["estado"], "abstencion")
        self.assertEqual(month["estado"], "abstencion")

    def test_future_tail_perturbation_does_not_change_prior_forecasts(self):
        data, sessions = historico(900)
        before = list(_walk_forward(data["precios"], 5))
        changed = list(data["precios"])
        changed[before[0][0] + 5] *= 1.8
        after = list(_walk_forward(changed, 5))
        self.assertEqual(before[0][1], after[0][1])
        self.assertEqual(before[0][3], after[0][3])
        self.assertNotEqual(before[0][2], after[0][2])
