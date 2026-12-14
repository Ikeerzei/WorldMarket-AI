import importlib
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from analysis.market_insights import construir_claves_mercado
from analysis.trends import analizar_tendencias, calcular_rentabilidades_iwda
from services.calendar_data import cargar_calendario
from services.market_data import obtener_historial_msci


CORTE = "2024-06-10T12:00:00+00:00"


def publicacion(numero=1, **cambios):
    return {
        "id": f"NOTICIA_{numero}",
        "titulo": "El organismo publica su boletín de empleo",
        "fecha": "2024-06-10T08:00:00+00:00",
        "enlace": f"https://example.com/publicacion-{numero}",
        "fuente": "Organismo de prueba",
        "categoria_fuente": "Publicacion institucional",
        "uso_evidencia": "Actualidad financiera",
        "relevancia": "Alta",
        **cambios,
    }


class PruebasClavesMercado(TestCase):
    def claves(self, *evidencias, **informe):
        return construir_claves_mercado({"corte": CORTE, "evidencias": evidencias, **informe})

    def test_prefiere_interpretacion_ia_con_evidencia_y_completa_con_publicacion(self):
        ia = {"claves_mercado": [
            {"titulo": "Mercado laboral", "explicacion": "Podría influir en las expectativas de tipos.",
             "fuentes": ["NOTICIA_1"]},
            {"titulo": "Cambio inventado", "explicacion": "Los tipos subirán un 31 %.",
             "fuentes": ["NOTICIA_2"]},
        ]}
        claves = self.claves(
            publicacion(),
            publicacion(2, titulo="El supervisor publica sus nuevas orientaciones"),
            analisis_ia=ia,
        )
        self.assertEqual([clave["origen"] for clave in claves], ["ia", "publicacion"])
        self.assertEqual(claves[0]["fuentes"], ["NOTICIA_1"])
        self.assertEqual(claves[0]["titulo"], publicacion()["titulo"])
        self.assertEqual(claves[1]["fuentes"], ["NOTICIA_2"])
        self.assertNotIn("31", claves[1]["explicacion"])

    def test_publicaciones_atribuidas_deduplicadas_y_no_posteriores_al_corte(self):
        evidencias = [
            publicacion(),
            publicacion(2),
            publicacion(3, titulo="Antigua", fecha="2024-06-01T10:00:00+00:00"),
            publicacion(4, titulo="Posterior al corte", fecha="2024-06-10T12:01:00+00:00"),
            publicacion(5, titulo="Enlace incorrecto", enlace="ftp://example.com/noticia"),
            publicacion(6, titulo="Opinión", categoria_fuente="Opinion profesional"),
            publicacion(7, titulo="Destinatario ambiguo", enlace="https://example.com/ruta\\"),
            publicacion(8, titulo="Control en URL", enlace="https://example.com/ruta\x00"),
        ]
        claves = self.claves(*evidencias, estado_fuentes=[{"fuente": "Otro medio", "estado": "Error"}])
        self.assertEqual(len(claves), 1)
        self.assertEqual(claves[0]["fuentes"], ["NOTICIA_1"])
        self.assertIn("Publicación de Organismo de prueba · 10/06/2024.", claves[0]["explicacion"])
        self.assertIn("no basta para confirmar su efecto", claves[0]["explicacion"])
        self.assertNotIn("provoc", claves[0]["explicacion"])

    def test_sin_noticias_utiliza_datos_y_preserva_comparabilidad(self):
        claves = self.claves(
            fidelity={"fecha_referencia": "2024-06-07", "fecha_base": "2024-06-06",
                      "valor_anterior": 14.0, "variacion": 0.3},
            mercado={"fecha_referencia": "2024-06-10", "clase_observacion": "diaria_no_confirmada",
                     "variacion": None},
        )
        self.assertEqual([clave["origen"] for clave in claves], ["dato", "dato"])
        self.assertEqual(claves[0]["fuentes"], ["FONDO", "MERCADO"])
        self.assertIn("fechas diferentes", claves[0]["explicacion"])
        self.assertEqual(claves[1]["fuentes"], ["FONDO"])
        self.assertIn("14,0000 €", claves[1]["explicacion"])

    def test_cita_solo_un_evento_importante_y_futuro(self):
        base = {"impacto_potencial": "Alto", "hora_confirmada": False, "enlace": "https://example.com/agenda"}
        claves = self.claves(
            {**base, "id": "EVENTO_1", "nombre": "Posiblemente pasado", "fecha": "2024-06-10"},
            {**base, "id": "EVENTO_2", "nombre": "Decisión futura", "fecha": "2024-06-11"},
            {**base, "id": "EVENTO_3", "nombre": "Más adelante", "fecha": "2024-06-12"},
        )
        self.assertEqual([clave["fuentes"] for clave in claves], [["EVENTO_2"]])
        self.assertEqual(claves[0]["origen"], "evento")
        self.assertIn("Previsto", claves[0]["explicacion"])
        self.assertIn("hora por confirmar", claves[0]["explicacion"])

    def test_sin_evidencia_no_rellena_claves(self):
        self.assertEqual(self.claves(analisis_ia={"claves_mercado": [
            {"titulo": "Sin respaldo", "explicacion": "El índice sube.", "fuentes": []},
        ]}), [])

    def test_una_publicacion_no_prueba_la_causa_del_movimiento(self):
        for explicacion in (
            "La publicación causó la subida del índice.",
            "El índice repuntó como respuesta al boletín. Con ello podría cambiar la trayectoria de tipos.",
            "Podría cambiar la trayectoria de tipos. La publicación causó la subida del índice.",
        ):
            with self.subTest(explicacion=explicacion):
                ia = {"claves_mercado": [
                    {"titulo": "Reacción del índice", "explicacion": explicacion, "fuentes": ["NOTICIA_1"]},
                ]}
                claves = self.claves(publicacion(), analisis_ia=ia)
                self.assertEqual(len(claves), 1)
                self.assertEqual(claves[0]["origen"], "publicacion")
                self.assertNotIn(explicacion, str(claves))

    def test_evento_ya_transcurrido_al_enviar_no_se_anuncia_como_futuro(self):
        evento = {"id": "EVENTO_1", "nombre": "Decisión", "fecha": "2024-06-10T12:02:00+00:00",
                  "hora_confirmada": True, "impacto_potencial": "Alto", "enlace": "https://example.com/agenda"}
        self.assertEqual(self.claves(evento, fecha_generacion="2024-06-10T12:04:00+00:00"), [])

    def test_informe_filtra_publicaciones_al_corte_antes_de_enviarlas_al_modelo(self):
        with patch("dotenv.load_dotenv", return_value=False), patch.dict("os.environ", {
            "OLLAMA_URL": "http://127.0.0.1:1", "OLLAMA_MODEL": "modelo-de-prueba",
        }):
            servicio = importlib.import_module("services.report_service")
        noticias = {"noticias_prioritarias": [
            {"titulo": "Publicación previa", "fuente": "Reserva Federal", "enlace": "https://example.com/a",
             "fecha_publicacion": "2024-06-10T11:00:00+00:00", "antiguedad_horas": 2},
            {"titulo": "Publicación posterior", "fuente": "Reserva Federal", "enlace": "https://example.com/b",
             "fecha_publicacion": "2024-06-10T12:01:00+00:00", "antiguedad_horas": 1},
        ]}
        datos = servicio.preparar_evidencias(None, None, None, None, noticias, corte=datetime.fromisoformat(CORTE))
        self.assertEqual([noticia["titulo"] for noticia in datos], ["Publicación previa"])


class PruebasRentabilidadesComparables(TestCase):
    def setUp(self):
        sesiones = cargar_calendario("XAMS").sessions_window("2024-06-07", -253)
        self.datos = {
            "ticker": "IWDA.AS", "divisa": "EUR", "ajustado": True,
            "fechas": [sesion.date().isoformat() for sesion in sesiones],
            "precios": [100.0 + numero for numero in range(len(sesiones))],
            "fecha_inicio": sesiones[0].strftime("%d/%m/%Y"), "fecha": "07/06/2024",
            "sesiones_disponibles": len(sesiones), "fuente": "https://example.com/iwda", "corte": CORTE,
            "estado_identidad": "parcial",
        }

    def test_bases_son_sesiones_xams_y_comparan_la_misma_serie_ajustada(self):
        periodos = calcular_rentabilidades_iwda(self.datos)
        for periodo, sesiones in (("semanal", 5), ("mensual", 20), ("anual", 252)):
            with self.subTest(periodo=periodo):
                dato = periodos[periodo]
                self.assertEqual(dato["fecha_base"], self.datos["fechas"][-(sesiones + 1)])
                self.assertEqual(dato["fecha_final"], "2024-06-07")
                self.assertEqual(dato["sesiones"], sesiones)
                self.assertAlmostEqual(dato["variacion"], 100 * sesiones / (352 - sesiones))

    def test_hueco_no_comprime_sesiones_ni_convierte_un_tramo_en_anual(self):
        for clave in ("fechas", "precios"):
            del self.datos[clave][-8]
        periodos = calcular_rentabilidades_iwda(self.datos)
        self.assertEqual(set(periodos), {"semanal"})

    def test_otra_serie_o_sin_ajuste_no_publica_los_periodos(self):
        self.assertEqual(calcular_rentabilidades_iwda({**self.datos, "divisa": "USD"}), {})
        self.assertEqual(calcular_rentabilidades_iwda({**self.datos, "ajustado": False}), {})

    def test_fecha_esperada_identidad_y_reserva_si_falla_el_calendario(self):
        tendencias = analizar_tendencias(self.datos)
        self.assertEqual(tendencias["ultima_sesion_esperada"], "2024-06-07")
        self.assertEqual(tendencias["estado_identidad"], "parcial")
        with patch("analysis.trends.cargar_calendario", side_effect=RuntimeError), self.assertLogs("analysis.trends"):
            reserva = analizar_tendencias(self.datos)
        self.assertEqual(reserva["rentabilidades"], {})
        self.assertEqual(reserva["variacion_anual"], tendencias["variacion_anual"])
        self.assertEqual(reserva["volatilidad_anualizada"], tendencias["volatilidad_anualizada"])

    def test_historial_normaliza_duplicados_y_excluye_precios_invalidos(self):
        fechas = self.datos["fechas"][-26:]
        precios = [100.0] * len(fechas)
        precios[1] = -1.0
        serie = pd.DataFrame(
            {"Close": [*precios, 100.0, 101.0, 102.0]},
            index=pd.DatetimeIndex([*fechas, fechas[0], fechas[2], "2024-06-10"]),
        )
        with patch("services.market_data.yf.Ticker") as ticker:
            ticker.return_value.history.return_value = serie
            ticker.return_value.get_history_metadata.return_value = {
                "symbol": "IWDA.AS", "currency": "EUR", "instrumentType": "ETF",
                "isin": "IE00B4L5Y983", "exchangeName": "AMS",
            }
            historial = obtener_historial_msci(datetime.fromisoformat(CORTE))
        self.assertEqual(historial["fechas"], [fechas[0], *fechas[3:]])
        self.assertEqual(historial["sesiones_disponibles"], 24)
        self.assertTrue(historial["ajustado"])
