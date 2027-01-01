"""El rango de movimiento normal: qué lo bloquea, que no mira al futuro y cuándo se publica."""

import math
import random
import statistics
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from analysis import quant_forecast
from analysis.quant_forecast import comparar_direccion, estimar_movimiento_normal
from services.calendar_data import LONDRES, sesiones
from tests.proveedores import precios_al_azar


SESIONES = sesiones(LONDRES, "2010-01-04", "2025-12-31")


def historico(cantidad=3600, **opciones):
    return {
        "fechas": SESIONES[:cantidad], "precios_usd": precios_al_azar(cantidad, **opciones), "sesiones": SESIONES[:cantidad],
        "fuente": "https://example.com/iwda", "corte": "2026-01-01T12:00:00+00:00",
    }


def sin(ausentes, datos=None):
    datos = datos or historico()
    return {**datos, **{
        clave: [valor for i, valor in enumerate(datos[clave]) if i not in ausentes] for clave in ("fechas", "precios_usd")
    }}


class PruebasMovimientoNormal(TestCase):
    def test_publica_un_rango_si_las_rachas_de_volatilidad_ayudan(self):
        resultado = estimar_movimiento_normal(historico())
        self.assertEqual((resultado["fecha_base"], resultado["divisa"]), (SESIONES[3599], "USD"))
        semana = resultado["plazos"]["semana"]
        self.assertEqual(semana["estado"], "publicable")
        self.assertLess(semana["inferior_pct"], 0)
        self.assertGreater(semana["superior_pct"], 0)
        self.assertGreater(semana["mejora_pct"], 0)
        self.assertGreater(semana["mejora_intervalo_pct"][0], 1)
        self.assertLess(semana["mejora_intervalo_pct"][0], semana["mejora_pct"])
        self.assertLess(semana["mejora_pct"], semana["mejora_intervalo_pct"][1])
        self.assertAlmostEqual(semana["cobertura_pct"], 80, delta=5)

    def test_el_rango_se_ensancha_cuando_la_bolsa_esta_agitada(self):
        def anchura(cantidad):
            semana = estimar_movimiento_normal(historico(cantidad))["plazos"]["semana"]
            return semana["superior_pct"] - semana["inferior_pct"]
        # Las rachas duran 120 sesiones: 3480 termina una tranquila y 3600, una agitada, o al revés.
        tranquila, agitada = sorted((anchura(3480), anchura(3600)))
        self.assertGreater(agitada, tranquila * 2)

    def test_no_publica_si_ajustar_no_mejora_al_rango_historico(self):
        semana = estimar_movimiento_normal(historico(rachas=False))["plazos"]["semana"]
        self.assertEqual(semana["estado"], "abstencion")
        self.assertIn("no es estable", semana["motivo"])
        self.assertNotIn("inferior_pct", semana)

    def test_exige_pruebas_suficientes_cobertura_y_una_mejora_clara_y_repetida(self):
        # 1000 sesiones para aprender, 100 periodos de prueba y el último, aún sin terminar.
        for cantidad, motivo in ((3019, "suficientes pruebas"), (3020, None)):
            mes = estimar_movimiento_normal(historico(cantidad))["plazos"]["mes"]
            self.assertEqual(mes["periodos_independientes"], 99 if motivo else 100)
            self.assertEqual(motivo is not None and motivo in mes["motivo"], motivo is not None)
        self.assertEqual(quant_forecast.CONFIANZA, 0.99)  # Elegida antes de medir; bajarla publicaría casualidades.
        for cobertura, mejora, tercios, motivo in (
            (0.80, 0.02, 2, None), (0.76, 0.01, 3, None), (0.84, 0.02, 3, None),
            (0.74, 0.02, 3, "8 de cada 10"), (0.86, 0.02, 3, "8 de cada 10"),
            (0.80, 0.009, 3, "no es estable"), (0.80, -0.01, 3, "no es estable"), (0.80, 0.02, 1, "no es estable"),
        ):
            with self.subTest(cobertura=cobertura, mejora=mejora, tercios=tercios):
                obtenido = quant_forecast._motivo_para_no_publicar(cobertura, mejora, tercios)
                self.assertTrue(obtenido is None if motivo is None else motivo in obtenido)

    def test_el_rango_coincide_con_un_calculo_independiente(self):
        datos = historico()
        logaritmos = pd.Series(datos["precios_usd"]).map(math.log)
        varianzas = (logaritmos.diff().iloc[1:] ** 2).ewm(alpha=0.06, adjust=False).mean()
        desviaciones = varianzas.map(math.sqrt).reindex(logaritmos.index)
        with patch.object(quant_forecast, "_motivo_para_no_publicar", return_value=None):
            plazos = estimar_movimiento_normal(datos)["plazos"]
        for nombre, plazo in (("semana", 5), ("mes", 20)):
            tipificados = (logaritmos.shift(-plazo) - logaritmos) / desviaciones
            limites = tipificados.iloc[60:-plazo].quantile([0.1, 0.9]) * desviaciones.iloc[-1]
            esperado = [100 * math.expm1(limite) for limite in limites]
            with self.subTest(plazo=nombre):
                self.assertEqual(plazos[nombre]["sesiones"], plazo)
                self.assertAlmostEqual(plazos[nombre]["inferior_pct"], esperado[0], places=8)
                self.assertAlmostEqual(plazos[nombre]["superior_pct"], esperado[1], places=8)

    def test_la_puntuacion_penaliza_diez_veces_lo_que_queda_fuera(self):
        for observado, esperado in ((0.0, 0.3), (-0.1, 0.3), (0.2, 0.3), (-0.15, 0.8), (0.3, 1.3)):
            with self.subTest(observado=observado):
                self.assertAlmostEqual(quant_forecast._error_rango((-0.1, 0.2), observado), esperado)

    def test_un_hueco_reparte_su_movimiento_entre_las_sesiones_que_abarca(self):
        subida = math.exp(0.02)
        serie = [100.0 * subida ** i for i in range(80)]
        # Con subidas iguales, la volatilidad es constante y un hueco no debe cambiarla.
        for ausentes in ((), (70,), (70, 71, 72)):
            con_huecos = [None if i in ausentes else precio for i, precio in enumerate(serie)]
            volatilidades = quant_forecast._volatilidad_diaria(con_huecos)
            with self.subTest(ausentes=ausentes):
                self.assertIsNone(volatilidades[59])
                self.assertAlmostEqual(volatilidades[60], 0.02)
                if ausentes:
                    self.assertIsNone(volatilidades[70])
                    # Tres sesiones de golpe pesan y miden como tres de la misma amplitud media.
                    salto = len(ausentes) + 1
                    varianza = 0.94 ** salto * 0.02 ** 2 + (1 - 0.94 ** salto) * (0.02 * salto) ** 2 / salto
                    self.assertAlmostEqual(volatilidades[70 + len(ausentes)], math.sqrt(varianza))

    def test_el_intervalo_remuestrea_trimestres_y_no_dias_sueltos(self):
        # Rachas de 60 días seguidos: por días sueltos parecerían 1200 datos independientes.
        diferencias = [1.0 if (i // 60) % 2 else -1.0 for i in range(1200)]
        inferior, superior = quant_forecast._intervalo_diferencia(diferencias)
        self.assertLess(inferior, -0.2)
        self.assertGreater(superior, 0.2)
        azar = random.Random(3)
        sueltos = [azar.gauss(-0.5, 1) for _ in range(1200)]
        inferior, superior = quant_forecast._intervalo_diferencia(sueltos)
        self.assertLess(superior, -0.4)
        self.assertLess(inferior, statistics.fmean(sueltos))
        self.assertGreater(superior, statistics.fmean(sueltos))

    def test_cada_prueba_usa_solo_datos_anteriores(self):
        datos = historico()
        vistos = []

        def espiar(*argumentos):
            vistos.append(original(*argumentos))
            return vistos[-1]

        original = quant_forecast._rango
        with patch.object(quant_forecast, "_rango", espiar):
            estimar_movimiento_normal(datos)
            antes, vistos = vistos, []
            # Cambiar el futuro no puede alterar ningún rango calculado antes de esa fecha.
            precios = datos["precios_usd"]
            estimar_movimiento_normal({**datos, "precios_usd": [*precios[:2000], *(p * 3 for p in precios[2000:])]})
        hasta_2000 = 2 * (2000 - quant_forecast.SESIONES_APRENDIZAJE)
        self.assertEqual(antes[:hasta_2000], vistos[:hasta_2000])
        self.assertNotEqual(antes[hasta_2000:hasta_2000 + 20], vistos[hasta_2000:hasta_2000 + 20])

    def test_una_sesion_ausente_no_inventa_precio_ni_desplaza_los_plazos(self):
        resultado = estimar_movimiento_normal(sin({3000}))
        self.assertEqual(resultado["sesiones_ausentes"], 1)
        completo = estimar_movimiento_normal(historico())["plazos"]["semana"]
        semana = resultado["plazos"]["semana"]
        self.assertEqual(semana["pruebas"], completo["pruebas"] - 2)
        self.assertAlmostEqual(semana["superior_pct"], completo["superior_pct"], delta=0.05)

    def test_demasiados_huecos_no_publican_un_rango(self):
        for ausentes, motivo in (
            ({3550, 3560, 3570}, None), ({3550, 3560, 3570, 3580}, "recientes"),
            (range(500, 536), None), (range(500, 540), "demasiadas"),
        ):
            with self.subTest(ausentes=ausentes):
                resultado = estimar_movimiento_normal(sin(set(ausentes)))
                self.assertEqual("plazos" in resultado, motivo is None)
                self.assertIn(motivo or "", resultado.get("motivo", ""))

    def test_datos_incorrectos_no_producen_ningun_rango(self):
        datos = historico(200)
        fechas, precios = datos["fechas"], datos["precios_usd"]
        for cambios, motivo in (
            ({"precios_usd": precios[:-1]}, "calendario"), ({"fechas": [], "precios_usd": []}, "calendario"),
            ({"sesiones": fechas[:-1]}, "calendario"), ({"sesiones": [*fechas, "2026-06-01"]}, "calendario"),
            ({"sesiones": [*fechas[:50], *fechas[51:]]}, "calendario"),
            *(({"precios_usd": [malo, *precios[1:]]}, "Valores incorrectos") for malo in (True, -1.0, 0.0, float("nan"), None)),
        ):
            with self.subTest(motivo=motivo, cambios=list(cambios)):
                resultado = estimar_movimiento_normal({**datos, **cambios})
                self.assertEqual(resultado["estado"], "abstencion")
                self.assertIn(motivo, resultado["motivo"])
                self.assertNotIn("plazos", resultado)

    def test_la_direccion_se_compara_con_decir_siempre_sube(self):
        semana = comparar_direccion(historico(deriva=0.002))["semana"]
        self.assertGreater(semana["siempre_sube_pct"], 60)
        self.assertEqual(semana["aciertos_pct"], semana["siempre_sube_pct"])
