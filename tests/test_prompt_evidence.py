from unittest import TestCase

from ai.prompt_evidence import (
    ajustar_evidencias,
    estimar_tokens,
    evidencia_para_modelo,
    serializar,
)


def noticia(numero, uso="Actualidad financiera", **campos):
    return {
        "id": f"NOTICIA_{numero}", "titulo": f"Titular {numero}", "resumen": "Texto del resumen.",
        "fuente": "CNBC World", "enlace": f"https://example.com/{numero}", "uso_evidencia": uso,
        "fecha": "2026-12-09T10:00:00+00:00", "estado_afirmacion": "sin_verificar", **campos,
    }


class PruebasEvidenciasParaElModelo(TestCase):
    def test_el_fondo_no_arrastra_su_historico_ni_metadatos(self):
        original = {
            "id": "FONDO", "tipo": "NAV", "datos": {
                "instrumento": "Fidelity MSCI World Index Fund P EUR Acc", "ultimo_valor": 14.77,
                "variacion": -0.06765899, "fecha_referencia": "2026-12-29", "antiguedad_dias": 0,
                "fuente": "https://example.com/nav", "valor_anterior": 14.78,
                "historial_nav": [{"ultimo_valor": 14.7}] * 21,
            },
        }
        datos = evidencia_para_modelo(original)["datos"]
        self.assertEqual(datos["ultimo_valor"], 14.77)
        self.assertEqual(datos["variacion"], -0.0677)
        self.assertEqual(datos["antiguedad_dias"], 0)
        self.assertNotIn("historial_nav", datos)
        self.assertNotIn("fuente", datos)
        self.assertEqual(len(original["datos"]["historial_nav"]), 21)

    def test_historico_declara_periodos_no_comparables_y_no_envia_su_cifra(self):
        datos = evidencia_para_modelo({
            "id": "HISTORICO", "datos": {
                "variacion_semanal": 1.58, "variacion_mensual": 4.26, "variacion_anual": 18.9,
                "rentabilidades": {"semanal": {"variacion": 1.58, "fecha_base": "2026-12-21", "fecha_final": "2026-12-29"}},
            },
        })["datos"]
        self.assertEqual(datos["periodos_sin_dato_comparable"], ["mensual", "trimestral", "semestral", "anual"])
        self.assertNotIn("variacion_mensual", datos)
        self.assertNotIn("variacion_anual", datos)
        self.assertEqual(datos["rentabilidades"]["semanal"]["variacion"], 1.58)

    def test_periodos_largos_solo_se_envian_si_la_ventana_anual_es_comparable(self):
        periodo = {"variacion": 1.0, "fecha_base": "2025-12-29", "fecha_final": "2026-12-29"}
        datos = {"variacion_trimestral": 3.1, "variacion_semestral": 5.9, "variacion_3_anos": 60.9}
        sin_anual = evidencia_para_modelo({"id": "HISTORICO", "datos": {**datos, "rentabilidades": {"mensual": periodo}}})
        con_anual = evidencia_para_modelo({"id": "HISTORICO", "datos": {**datos, "rentabilidades": {"anual": periodo}}})
        self.assertNotIn("variacion_trimestral", sin_anual["datos"])
        self.assertEqual(con_anual["datos"]["variacion_trimestral"], 3.1)
        self.assertNotIn("variacion_3_anos", con_anual["datos"])
        self.assertEqual(con_anual["datos"]["periodos_sin_dato_comparable"], ["semanal", "mensual"])

    def test_conserva_los_avisos_sobre_la_calidad_del_dato(self):
        mercado = evidencia_para_modelo({"id": "MERCADO", "datos": {
            "ultimo_valor": 131.0, "tipo_dato": "Referencia diaria histórica de IWDA", "cierre_confirmado": False,
            "motivo_reserva": "Sin barra utilizable de la sesión abierta al corte.", "variacion_motivo": None,
            "corte": "2026-12-30T23:30:00+00:00",
        }})["datos"]
        self.assertIs(mercado["cierre_confirmado"], False)
        self.assertIn("Sin barra utilizable", mercado["motivo_reserva"])
        self.assertEqual(mercado["corte"], "2026-12-31T00:30")
        fondo = evidencia_para_modelo({"id": "FONDO", "datos": {
            "ultimo_valor": 14.7, "estado_dato": "cache_antigua", "antiguedad_dias": 15,
            "motivo_recuperacion": "La variacion diaria supera el umbral heuristico del 20 %.",
        }})["datos"]
        self.assertIn("supera el umbral", fondo["motivo_recuperacion"])
        empresas = evidencia_para_modelo({"id": "EMPRESAS", "fecha_composicion": "29/Dec/2026", "antiguedad_composicion_dias": 0})
        self.assertEqual((empresas["fecha_composicion"], empresas["antiguedad_composicion_dias"]), ("29/Dec/2026", 0))

    def test_no_recorta_el_desmentido_ni_oculta_un_rumor(self):
        final = "The Federal Reserve has not approved an emergency rate cut."
        resumen = "Contexto de la noticia. " * 30 + final
        self.assertNotIn(final, evidencia_para_modelo(noticia(1, resumen=resumen))["resumen"])
        for campos in (
            {"estado_afirmacion": "disputado_o_contradictorio"},
            {"negacion_comunicada": True},
            {"estado_informativo": "rumor_o_especulacion"},
        ):
            with self.subTest(campos=campos):
                self.assertIn(final, evidencia_para_modelo(noticia(1, resumen=resumen, **campos))["resumen"])
        self.assertIs(
            evidencia_para_modelo(noticia(1, estado_informativo="rumor_o_especulacion"))["rumor_mencionado"], True
        )

    def test_publicacion_conserva_atribucion_estado_y_relaciones(self):
        adaptada = evidencia_para_modelo(noticia(
            1, resumen="palabra " * 50, negacion_comunicada=True, estado_afirmacion="negacion_comunicada",
            reaccion_mercado_observada={"estado": "abstencion", "motivo_abstencion": "Sin identidad"},
            publicaciones_relacionadas=[
                {"fuente": f"Medio {i}", "titulo": "Relacionado", "relacion": "cobertura_relacionada", "resumen": "x " * 300}
                for i in range(6)
            ],
        ))
        self.assertEqual(adaptada["titulo"], "Titular 1")
        self.assertEqual(adaptada["fuente"], "CNBC World")
        self.assertEqual(adaptada["estado_afirmacion"], "negacion_comunicada")
        self.assertIs(adaptada["negacion_comunicada"], True)
        self.assertEqual(adaptada["fecha"], "2026-12-09")
        self.assertEqual(adaptada["uso_evidencia"], "Actualidad financiera")
        self.assertEqual([r["fuente"] for r in adaptada["publicaciones_relacionadas"]], ["Medio 0", "Medio 1", "Medio 2"])
        self.assertTrue(all(r["relacion"] == "cobertura_relacionada" for r in adaptada["publicaciones_relacionadas"]))
        self.assertNotIn("reaccion_mercado_observada", adaptada)
        self.assertNotIn("enlace", adaptada)

    def test_reaccion_observada_conserva_que_no_demuestra_causalidad(self):
        adaptada = evidencia_para_modelo(noticia(1, reaccion_mercado_observada={
            "estado": "observado", "movimiento_pct": -1.234567, "causalidad": "no_establecida",
        }))
        self.assertEqual(
            adaptada["reaccion_mercado_observada"], {"movimiento_pct": -1.23, "causalidad": "no_establecida"}
        )

    def test_prediccion_en_abstencion_no_filtra_cifras(self):
        adaptada = evidencia_para_modelo({"id": "PREDICCION", "datos": {
            "estado": "evaluacion_completada", "resultados": {
                "proxima_semana": {"estado": "validado", "pronostico_log_pct": 0.21, "muestras_prueba": 264},
                "proximo_mes": {"estado": "abstencion", "muestras_prueba": 66, "metricas_modelo": {"mae_log_pct": 2.7}},
            },
        }})
        self.assertEqual(adaptada["horizontes"]["proxima_semana"]["pronostico_log_pct"], 0.21)
        self.assertEqual(adaptada["horizontes"]["proximo_mes"], {"estado": "abstencion"})

    def test_estadisticas_solo_con_muestra_minima(self):
        backtest = evidencia_para_modelo({"id": "BACKTEST", "tipo": "Backtest", "datos": {"limitacion": "Historico.", "resultados": {
            "proxima_semana": {"pruebas": 264, "precision_pct": 59.09, "supera_referencia": False, "muestra_minima_alcanzada": True},
            "un_ano": {"pruebas": 0, "precision_pct": None, "muestra_minima_alcanzada": False},
        }}})
        self.assertEqual(backtest, {
            "id": "BACKTEST", "tipo": "Backtest", "limitacion": "Historico.",
            "horizontes": {"proxima_semana": {"pruebas": 264, "precision_pct": 59.09, "supera_referencia": False}},
        })
        muestra = {"muestras": 469, "mediana_pct": 0.21, "frecuencia_subidas_pct": 55.44}
        estadistica = evidencia_para_modelo({"id": "ESTADISTICA", "tipo": "Frecuencias", "datos": {"limitacion": "No predictivo.", "resultados": {
            "proxima_semana": {"situaciones_similares": {**muestra, "muestra_minima_alcanzada": True}},
            "un_ano": {"situaciones_similares": {**muestra, "muestras": 11, "muestra_minima_alcanzada": False}},
        }}})
        self.assertEqual(estadistica, {
            "id": "ESTADISTICA", "tipo": "Frecuencias", "limitacion": "No predictivo.", "horizontes": {"proxima_semana": muestra},
        })

    def test_mercado_y_empresas_llegan_con_su_contenido(self):
        mercado = evidencia_para_modelo({"id": "MERCADO", "tipo": "ETF", "datos": {
            "instrumento": "IWDA", "ultimo_valor": 132.57, "divisa": "EUR", "fecha_referencia": "2026-12-30",
            "estado": "Intradía", "estado_sesion": "Abierto", "variacion": 0.5, "fecha_base": "2026-12-29", "ticker": "IWDA.AS",
        }})
        self.assertEqual(mercado, {"id": "MERCADO", "tipo": "ETF", "datos": {
            "instrumento": "IWDA", "divisa": "EUR", "ultimo_valor": 132.57, "fecha_referencia": "2026-12-30",
            "estado": "Intradía", "estado_sesion": "Abierto", "fecha_base": "2026-12-29", "variacion": 0.5,
        }})
        empresa = {"nombre": "Apple", "ticker": "AAPL", "sector": "Tecnología", "peso": 5.75, "variacion_eur": 0.11, "contribucion_pp": 0.0061}
        empresas = evidencia_para_modelo({
            "id": "EMPRESAS", "tipo": "Parcial", "posiciones_analizadas": 12, "cobertura_renta_variable": 27.6259,
            "contribucion_parcial_pp": -0.1134, "periodo": ["2026-12-28", "2026-12-29"], "limitacion": "Pesos del ETF.",
            "impacto_sectores": {"Tecnología": -0.0658}, "mayores_subidas": [empresa] * 5, "mayores_bajadas": [],
        })
        self.assertEqual(empresas, {
            "id": "EMPRESAS", "tipo": "Parcial", "posiciones_analizadas": 12, "cobertura_renta_variable": 27.63,
            "contribucion_parcial_pp": -0.11, "periodo": ["2026-12-28", "2026-12-29"], "limitacion": "Pesos del ETF.",
            "impacto_sectores": {"Tecnología": -0.0658},
            "mayores_subidas": [{"nombre": "Apple", "sector": "Tecnología", "variacion_eur": 0.11, "contribucion_pp": 0.0061}] * 3,
        })

    def test_acontecimiento_sin_hora_confirmada_lo_indica(self):
        evento = {"id": "EVENTO_1", "nombre": "IPC", "fecha": "2027-01-05T16:00:00+01:00", "hora_confirmada": True}
        self.assertEqual(evidencia_para_modelo(evento)["fecha"], "2027-01-05T16:00")
        sin_hora = evidencia_para_modelo({**evento, "fecha": "2027-01-05", "hora_confirmada": False})
        self.assertEqual((sin_hora["fecha"], sin_hora["hora_confirmada"]), ("2027-01-05", False))

    def test_evidencia_desconocida_se_limpia_sin_perder_ceros_ni_booleanos(self):
        adaptada = evidencia_para_modelo({"id": "RADAR", "datos": {
            "rendimiento_mes": 0.0, "senal_positiva": False, "rendimiento_anual": None,
            "fuente": "https://example.com/v", "deuda": 22954999808.4, "infinito": float("inf"),
        }})
        self.assertEqual(adaptada["datos"], {"rendimiento_mes": 0.0, "senal_positiva": False, "deuda": 22954999808})


class PruebasAjusteAlContexto(TestCase):
    def setUp(self):
        self.evidencias = [
            *({"id": i, "datos": {"ultimo_valor": 14.77}} for i in ("FONDO", "MERCADO", "HISTORICO", "PREDICCION")),
            *({"id": i} for i in ("EMPRESAS", "ESTADISTICA")),
            *(noticia(i) for i in range(1, 7)),
            *(noticia(i, uso="Contexto estrategico") for i in (13, 14)),
            {"id": "BACKTEST", "datos": {}},
            *({"id": f"EVENTO_{i}", "nombre": "IPC", "fecha": "2027-01-05"} for i in range(1, 5)),
        ]

    def test_conserva_antes_los_acontecimientos_de_impacto_alto(self):
        for evidencia in self.evidencias:
            if evidencia["id"] in {"EVENTO_3", "EVENTO_4"}:
                evidencia["impacto_potencial"] = "Alto"
        enviadas, _, _ = ajustar_evidencias(self.evidencias, 0)
        self.assertEqual([e["id"] for e in enviadas if e["id"].startswith("EVENTO_")], ["EVENTO_3", "EVENTO_4"])

    def test_antes_de_rendirse_quita_las_publicaciones_relacionadas(self):
        relacionada = {"fuente": "Medio", "titulo": "Relacionado", "resumen": "texto " * 40}
        evidencias = [noticia(i, publicaciones_relacionadas=[relacionada]) for i in range(1, 4)]
        _, _, completo = ajustar_evidencias(evidencias, 100_000)
        enviadas, omitidas, tokens = ajustar_evidencias(evidencias, completo - 1)
        self.assertEqual(omitidas, [])
        self.assertTrue(all("publicaciones_relacionadas" not in e for e in enviadas))
        self.assertLess(tokens, completo - 1)

    def test_el_resumen_corriente_se_acota(self):
        adaptada = evidencia_para_modelo(noticia(1, resumen="palabra " * 200))
        self.assertGreater(len(adaptada["resumen"]), 400)
        self.assertLess(len(adaptada["resumen"]), 500)

    def test_no_descarta_nada_si_cabe(self):
        enviadas, omitidas, tokens = ajustar_evidencias(self.evidencias, 100_000)
        self.assertEqual([e["id"] for e in enviadas], [e["id"] for e in self.evidencias])
        self.assertEqual(omitidas, [])
        self.assertEqual(tokens, estimar_tokens(serializar(enviadas)))

    def test_descarta_en_orden_y_protege_lo_esencial(self):
        enviadas, omitidas, tokens = ajustar_evidencias(self.evidencias, 0)
        self.assertEqual(
            omitidas,
            ["NOTICIA_14", "EVENTO_4", "EVENTO_3", "NOTICIA_6", "NOTICIA_5", "NOTICIA_4", "BACKTEST", "EMPRESAS", "ESTADISTICA"],
        )
        self.assertEqual(
            [e["id"] for e in enviadas],
            ["FONDO", "MERCADO", "HISTORICO", "PREDICCION", "NOTICIA_1", "NOTICIA_2", "NOTICIA_3", "NOTICIA_13", "EVENTO_1", "EVENTO_2"],
        )
        self.assertGreater(tokens, 0)

    def test_descarta_solo_lo_necesario(self):
        _, _, completo = ajustar_evidencias(self.evidencias, 100_000)
        _, omitidas, tokens = ajustar_evidencias(self.evidencias, completo - 1)
        self.assertEqual(omitidas, ["NOTICIA_14"])
        self.assertLess(tokens, completo)

    def test_la_estimacion_cuenta_digitos_y_alfabetos_no_latinos(self):
        self.assertEqual(estimar_tokens("20261230"), 8)
        self.assertGreater(estimar_tokens("日本銀行の金融政策"), estimar_tokens("abcdefghi"))

    def test_la_estimacion_no_baja_del_recuento_real_de_ollama(self):
        # Recuentos medidos con qwen3:8b el 30/12/2026. Se exige un margen del 3 %.
        datos = (
            '{"impacto_sectores":{"Information Technology":-0.0658,"Consumer Discretionary":0.0034,'
            '"Communication":-0.0585,"Financials":0.0075},"periodo":["2026-12-28","2026-12-29"],'
            '"cobertura_renta_variable":27.63,"contribucion_parcial_pp":-0.11}'
        )
        for texto, reales in ((datos, 97), ("Hola mundo financiero. " * 60, 360)):
            with self.subTest(texto=texto[:20]):
                self.assertGreaterEqual(estimar_tokens(texto), reales * 1.03)
