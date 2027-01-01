"""Empresas: su peso en la bolsa mundial, sus cuentas oficiales y la elección del radar."""

from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

from analysis import opportunities
from services.empresas import EMPRESAS
from services.fundamentals_data import obtener_fundamentales, resumir_cuentas
from services.quotes_data import obtener_impacto_empresas
from tests.proveedores import AHORA, AYER, CUENTAS, PruebaConProveedores, hechos_sec


POR_SIMBOLO = {empresa.simbolo: empresa for empresa in EMPRESAS}
VISA, APPLE = POR_SIMBOLO["V"], POR_SIMBOLO["AAPL"]


class PruebasImpacto(PruebaConProveedores):
    """Qué empresas han empujado más la bolsa mundial."""

    def mover(self, simbolo, variacion, dia=AYER):
        precio = 100.0 * (1 + variacion / 100)
        self.red.cierres[simbolo][dia] = (precio, precio)

    def test_la_aportacion_es_el_peso_por_la_variacion(self):
        self.mover("AAPL", 2.0)
        self.mover("TSLA", 3.0)
        self.mover("GOOGL", -1.0)
        impacto = obtener_impacto_empresas(AHORA)
        self.assertEqual(impacto["periodo_analizado"], ["2026-12-29", AYER])
        self.assertEqual([empresa["nombre"] for empresa in impacto["mayores_subidas"]], ["Apple", "Tesla"])
        self.assertAlmostEqual(impacto["mayores_subidas"][0]["contribucion_pp"], 5.72 * 0.02)
        # Alphabet cuenta una vez, con el peso de sus dos clases de acciones.
        alphabet, = impacto["mayores_bajadas"]
        self.assertEqual(alphabet["nombre"], "Alphabet")
        self.assertAlmostEqual(alphabet["peso"], 1.91 + 1.51)
        self.assertEqual((impacto["empresas_analizadas"], impacto["empresas_totales"]), (11, 11))

    def test_una_division_de_acciones_no_parece_una_caida(self):
        self.red.cierres["NVDA"] |= {dia: (100.0, 10.0) for dia in self.red.cierres["NVDA"] if dia < AYER}
        self.red.cierres["NVDA"][AYER] = (10.1, 10.1)
        impacto = obtener_impacto_empresas(AHORA)
        self.assertEqual((impacto["mayores_subidas"][0]["nombre"], impacto["mayores_bajadas"]), ("Nvidia", []))
        self.assertAlmostEqual(impacto["mayores_subidas"][0]["variacion_pct"], 1.0)

    def test_descarta_un_precio_que_no_coincide_con_el_de_ishares(self):
        self.mover("AAPL", 2.0)
        for malos, analizadas in ((("AAPL",), 10), (("AAPL", "MSFT", "V"), 8)):
            self.red.precios_ishares = dict.fromkeys(malos, 90.0)
            self.olvidar()
            with self.subTest(malos=malos), self.assertLogs("services.quotes_data", "WARNING") as registro:
                impacto = obtener_impacto_empresas(AHORA)
                self.assertEqual((impacto["empresas_analizadas"], impacto["mayores_subidas"]), (analizadas, []))
                self.assertEqual(len(registro.output), len(malos))
        self.red.precios_ishares["TSLA"] = 90.0
        self.olvidar()
        with self.assertRaisesRegex(ValueError, "7 de 11 empresas"), self.assertLogs("services.quotes_data"):
            obtener_impacto_empresas(AHORA)
        self.red.precios_ishares = {"AAPL": 102.9}  # Un 0,9 % de diferencia entra en lo normal.
        self.olvidar()
        self.assertEqual(obtener_impacto_empresas(AHORA)["empresas_analizadas"], 11)

    def test_otra_empresa_con_el_mismo_ticker_no_suma_su_peso(self):
        self.mover("V", 1.0)
        otra = self.red._posicion("V", "VONOVIA", 9.0, 30.0)
        posiciones = self.red._posiciones
        with patch.object(self.red, "_posiciones", lambda: [otra, *posiciones()]):
            impacto = obtener_impacto_empresas(AHORA)
        self.assertEqual([(empresa["nombre"], empresa["peso"]) for empresa in impacto["mayores_subidas"]], [("Visa", 1.0)])

    def test_solo_compara_empresas_con_la_misma_ultima_sesion(self):
        self.mover("AAPL", 2.0)
        self.red.fecha_posiciones = "2026-12-29"
        del self.red.cierres["MSFT"][AYER]
        self.mover("MSFT", 5.0, "2026-12-29")
        impacto = obtener_impacto_empresas(AHORA)
        self.assertEqual([empresa["nombre"] for empresa in impacto["mayores_subidas"]], ["Apple"])
        self.assertEqual(impacto["empresas_analizadas"], 10)

    def test_dos_sesiones_no_se_cuentan_como_una(self):
        for cierres in self.red.cierres.values():
            del cierres["2026-12-29"]
        with self.assertRaisesRegex(ValueError, "0 de 11"), self.assertLogs("services.quotes_data") as registro:
            obtener_impacto_empresas(AHORA)
        self.assertIn("Falta la sesión anterior de Nvidia", "\n".join(registro.output))

    def test_no_usa_una_composicion_antigua(self):
        self.red.fecha_posiciones = "2026-12-23"
        with self.assertRaisesRegex(ValueError, "demasiado antigua"):
            obtener_impacto_empresas(AHORA)
        self.red.fecha_posiciones = "2026-12-24"
        self.olvidar()
        self.assertEqual(obtener_impacto_empresas(AHORA)["fecha_composicion"], "2026-12-24")

    def test_sin_precio_posterior_a_la_composicion_no_se_puede_contrastar(self):
        del self.red.cierres["V"][AYER]
        with self.assertLogs("services.quotes_data", "WARNING") as registro:
            obtener_impacto_empresas(AHORA)
        self.assertIn("No se puede contrastar el precio de Visa", registro.output[0])


def filas(*periodos):
    """Anotaciones de la SEC a partir de (inicio, fin, importe[, informe, presentado])."""
    return {"units": {"USD": [
        {"start": inicio, "end": fin, "val": importe, "form": (resto or ["10-Q"])[0], "filed": resto[1] if resto[1:] else fin}
        for inicio, fin, importe, *resto in periodos
    ]}}


# Dos ejercicios que terminan en diciembre. Hasta septiembre de 2026 se acumulan 900; un año antes, 700.
EJERCICIO_2025 = ("2025-01-01", "2025-12-31", 1000, "10-K")
NUEVE_2025, NUEVE_2026 = ("2025-01-01", "2025-09-30", 700), ("2026-01-01", "2026-09-30", 900)
TERCERO_2025, TERCERO_2026 = ("2025-07-01", "2025-09-30", 250), ("2026-07-01", "2026-09-30", 330)
EJERCICIO_2026 = ("2026-01-01", "2026-12-31", 1300, "10-K")
HASTA_SEPTIEMBRE = (EJERCICIO_2025, TERCERO_2025, NUEVE_2025, TERCERO_2026, NUEVE_2026)


class PruebasCuentas(PruebaConProveedores):
    def test_cuentas_reales_de_cinco_empresas(self):
        """Importes en millones de dólares, con lo presentado a la SEC hasta el 01/01/2027."""
        for simbolo, trimestre, acciones, *esperado in (
            ("V", "2026-09-30", 1880.6, 13.19, 17.92, 51.20, 22057, 12938, 22071),
            ("AAPL", "2026-09-26", 14720.3, 11.72, 11.81, 27.60, 136056, 56722, 80111),
            ("MSFT", "2026-09-30", 7446.0, 18.80, 32.01, 41.17, 59957, 64509, 35481),
            ("TSLA", "2026-09-30", 3541.0, -0.17, -42.68, 3.11, 3303, 45447, 9267),
            ("JPM", "2026-09-30", 2683.0, 8.07, 6.34, 32.48, None, None, None),
        ):
            with self.subTest(simbolo=simbolo):
                cuentas = resumir_cuentas(hechos_sec(simbolo), POR_SIMBOLO[simbolo])
                metricas = list(cuentas["metricas"].values())
                importes = [valor if valor is None else round(valor / 1e6) for valor in metricas[3:]]
                self.assertEqual([round(valor, 2) for valor in metricas[:3]] + importes, esperado)
                self.assertEqual((cuentas["trimestre"], round(cuentas["acciones"] / 1e6, 1)), (trimestre, acciones))

    def test_los_doce_meses_se_reconstruyen_a_mitad_de_ejercicio(self):
        cuentas = resumir_cuentas({"Revenues": filas(*HASTA_SEPTIEMBRE), "NetIncomeLoss": filas(*HASTA_SEPTIEMBRE)}, VISA)
        self.assertEqual(cuentas["beneficio_ano"], 1000 + 900 - 700)
        self.assertAlmostEqual(cuentas["metricas"]["crecimiento_ingresos_pct"], (330 / 250 - 1) * 100)
        self.assertAlmostEqual(cuentas["metricas"]["margen_beneficio_pct"], 100)

    def test_un_ejercicio_de_53_semanas_sigue_siendo_comparable(self):
        datos = filas(
            ("2024-09-29", "2025-09-27", 1000, "10-K"), ("2024-09-29", "2024-12-28", 200), ("2025-09-28", "2026-01-03", 300),
        )
        cuentas = resumir_cuentas({"Revenues": datos, "NetIncomeLoss": datos}, VISA)
        self.assertEqual(cuentas["beneficio_ano"], 1000 + 300 - 200)
        self.assertAlmostEqual(cuentas["metricas"]["crecimiento_ingresos_pct"], 50.0)

    def test_el_cuarto_trimestre_se_obtiene_restando(self):
        anual = (*HASTA_SEPTIEMBRE, EJERCICIO_2026)
        cuentas = resumir_cuentas({"Revenues": filas(*anual), "NetIncomeLoss": filas(*anual)}, VISA)
        self.assertEqual((cuentas["beneficio_ano"], cuentas["trimestre"]), (1300, "2026-12-31"))
        self.assertAlmostEqual(cuentas["metricas"]["crecimiento_ingresos_pct"], ((1300 - 900) / (1000 - 700) - 1) * 100)

    def test_manda_la_ultima_version_presentada_y_solo_de_los_informes_de_resultados(self):
        corregido = ("2025-07-01", "2025-09-30", 300, "10-Q/A", "2026-11-01")
        ajeno = ("2025-07-01", "2025-09-30", 10, "DEF 14A", "2026-12-01")
        ventas = filas(corregido, ajeno, *HASTA_SEPTIEMBRE)  # La SEC no garantiza ningún orden.
        cuentas = resumir_cuentas({"Revenues": ventas, "NetIncomeLoss": filas(*HASTA_SEPTIEMBRE)}, VISA)
        self.assertAlmostEqual(cuentas["metricas"]["crecimiento_ingresos_pct"], 10.0)

    def test_usa_el_concepto_con_datos_mas_recientes(self):
        antiguo = filas(("2023-07-01", "2023-09-30", 99999))
        hechos = {
            "RevenueFromContractWithCustomerExcludingAssessedTax": antiguo, "Revenues": filas(*HASTA_SEPTIEMBRE),
            "NetIncomeLoss": antiguo, "ProfitLoss": filas(*HASTA_SEPTIEMBRE),
        }
        self.assertEqual(resumir_cuentas(hechos, VISA)["beneficio_ano"], 1200)

    def test_no_inventa_lo_que_no_consta(self):
        sin_ano_anterior = filas(NUEVE_2026, TERCERO_2026)
        cuentas = resumir_cuentas({"Revenues": sin_ano_anterior, "NetIncomeLoss": sin_ano_anterior}, VISA)
        self.assertEqual((cuentas["beneficio_ano"], cuentas["acciones"]), (None, None))
        self.assertEqual(set(cuentas["metricas"].values()), {None})
        # Pasar de perder a ganar no es un porcentaje de crecimiento.
        perdidas = filas(EJERCICIO_2025, NUEVE_2025, NUEVE_2026, ("2025-07-01", "2025-09-30", -5), TERCERO_2026)
        cuentas = resumir_cuentas({"Revenues": filas(*HASTA_SEPTIEMBRE), "NetIncomeLoss": perdidas}, VISA)
        self.assertIsNone(cuentas["metricas"]["crecimiento_beneficios_pct"])
        for hechos in ({}, {"Revenues": filas(*HASTA_SEPTIEMBRE)}, {
            "Revenues": filas(*HASTA_SEPTIEMBRE), "NetIncomeLoss": filas(EJERCICIO_2025),
        }):
            with self.assertRaisesRegex(ValueError, "cuentas completas de Visa"):
                resumir_cuentas(hechos, VISA)

    def test_las_acciones_de_visa_salen_de_sus_dividendos(self):
        hechos = hechos_sec("V")
        for anotacion in hechos["CommonStockDividendsPerShareDeclared"]["units"]["USD/shares"]:
            if anotacion["end"] == "2026-09-30":
                anotacion["val"] *= 1.1
        # Un trimestre que no cuadra con el anterior delata un dato que no mide lo mismo.
        self.assertIsNone(resumir_cuentas(hechos, VISA)["acciones"])

    def pedir(self, empresa=APPLE, cierres=None, ahora=AHORA):
        return obtener_fundamentales(empresa, cierres or {"2026-09-25": (250.0, 250.0), AYER: (300.0, 300.0)}, ahora)

    def test_el_per_usa_el_precio_y_las_acciones_de_hoy(self):
        per = 300 * 14720306000 / 132175000000
        self.assertAlmostEqual(self.pedir()["metricas"]["per_actual"], per)
        # Tras dividir cada acción en diez, el precio baja diez veces y hay diez veces más acciones.
        dividida = {"2026-10-30": (2500.0, 250.0), AYER: (300.0, 300.0)}
        self.assertAlmostEqual(self.pedir(cierres=dividida)["metricas"]["per_actual"], per * 10)
        # Si la división es anterior a la presentación de las cuentas, estas ya la incluyen.
        previa = {"2026-09-25": (2500.0, 250.0), "2026-10-15": (250.0, 250.0), AYER: (300.0, 300.0)}
        self.assertAlmostEqual(self.pedir(cierres=previa)["metricas"]["per_actual"], per)
        # Los dividendos también separan ambos cierres, pero mucho menos.
        dividendo = {"2026-09-25": (250.0, 249.0), AYER: (300.0, 300.0)}
        self.assertAlmostEqual(self.pedir(cierres=dividendo)["metricas"]["per_actual"], per)
        datos = self.pedir(cierres={AYER: (300.0, 300.0)})  # Sin precios de entonces no se sabe si hubo división.
        self.assertIsNone(datos["metricas"]["per_actual"])
        self.assertEqual(datos["datos_no_disponibles"], ["per_actual"])

    def test_una_empresa_con_perdidas_no_tiene_per(self):
        perdidas = filas(("2025-09-28", "2026-09-26", -1000, "10-K", "2026-10-30"))
        self.red.cuentas["AAPL"] |= {"NetIncomeLoss": perdidas}
        self.assertIsNone(self.pedir()["metricas"]["per_actual"])

    def test_consulta_a_la_sec_una_vez_al_dia_y_conserva_la_ultima_respuesta(self):
        for hora in (1, 12, 20):
            self.pedir(ahora=AHORA.replace(hour=hora))
        self.assertEqual(self.red.contar("sec"), 1)
        self.red.fallan.add("sec")
        with self.assertLogs("database.respuestas", "WARNING"):
            self.assertEqual(self.pedir(ahora=AHORA + timedelta(days=1))["ultimo_trimestre_declarado"], "2026-09-26")
        with self.assertRaisesRegex(ValueError, "La SEC no responde"):
            self.pedir(VISA)

    def test_rechaza_las_cuentas_de_otra_empresa(self):
        self.red._sec = lambda *_: b'{"cik": 1, "facts": {"us-gaap": {}}}'
        with self.assertRaisesRegex(ValueError, "cuentas completas de Apple"):
            self.pedir()

    def test_una_anotacion_defectuosa_solo_afecta_a_su_empresa(self):
        self.red.subir("V")
        self.red.subir("AAPL", total=0.5)
        del self.red.cuentas["AAPL"]["NetIncomeLoss"]["units"]["USD"][0]["filed"]
        with self.assertLogs("analysis.opportunities", "WARNING"):
            radar = opportunities.buscar_oportunidades(AHORA)
        self.assertEqual((radar["destacado"]["simbolo"], [error["simbolo"] for error in radar["errores"]]), ("V", ["AAPL"]))


class PruebasRadar(PruebaConProveedores):
    def test_destaca_la_empresa_que_sube_mas_que_la_bolsa_y_tiene_buenas_cuentas(self):
        self.red.subir("V", total=0.30)
        self.red.cambio |= {dia: 1.20 for dia in self.red.cambio if dia > "2026-12-01"}
        radar = opportunities.buscar_oportunidades(AHORA)
        visa = radar["destacado"]
        self.assertEqual((visa["simbolo"], radar["activos_analizados"], radar["activos_totales"]), ("V", 11, 11))
        self.assertEqual((radar["errores"], radar["empresas_sin_datos"]), ([], []))
        self.assertEqual(
            [visa[f"fecha_inicio_{plazo}"] for plazo in ("semana", "mes", "trimestre", "anual")],
            ["2026-12-23", "2026-11-30", "2026-09-30", "2025-12-30"],
        )
        # En euros: a la subida del 30 % se suma la del dólar, que también mejora a la bolsa mundial.
        self.assertAlmostEqual(visa["rendimiento_trimestre"], (1.30 * 1.25 / 1.20 - 1) * 100)
        self.assertAlmostEqual(visa["rendimiento_relativo"], (1.30 - 1) * 1.25 / 1.20 * 100)
        self.assertEqual((round(visa["ultimo_precio_historico"], 6), visa["fecha_ultimo_precio"], visa["fecha"]), (130.0, AYER, AYER))
        self.assertAlmostEqual(visa["volatilidad"], 0.0, places=6)
        self.assertEqual(visa["evaluacion"]["puntuacion_fundamental"], 4)
        self.assertEqual(self.red.contar("sec"), 1)

    def test_primero_cuentan_las_cuentas_y_despues_la_bolsa(self):
        for simbolo, total in (("V", 0.10), ("AAPL", 0.20), ("MSFT", 0.50), ("TSLA", 0.90)):
            self.red.subir(simbolo, total=total)
        buenas = {"crecimiento_ingresos_pct": 5, "margen_beneficio_pct": 5, "flujo_caja_libre": 5, "per_actual": 20}
        beneficios = {"V": 5, "AAPL": 5, "MSFT": -5, "TSLA": None}  # Microsoft supera tres de cuatro; Tesla, sin datos.

        def cuentas(empresa, *_):
            metricas = {**buenas, "crecimiento_beneficios_pct": beneficios[empresa.simbolo]}
            return {"ultimo_trimestre_declarado": "2026-09-30", "metricas": metricas}
        with patch.object(opportunities, "obtener_fundamentales", side_effect=cuentas):
            self.assertEqual(opportunities.buscar_oportunidades(AHORA)["destacado"]["simbolo"], "AAPL")

    def test_descarta_una_empresa_cuyo_precio_no_coincide_con_el_de_ishares(self):
        self.red.subir("V")
        self.red.precios_ishares["V"] = 100.0
        with self.assertLogs("analysis.opportunities", "WARNING"):
            radar = opportunities.buscar_oportunidades(AHORA)
        self.assertEqual((radar["destacado"], [error["simbolo"] for error in radar["errores"]]), (None, ["V"]))

    def test_los_precios_de_cada_empresa_deben_ser_de_la_ultima_semana(self):
        referencia = {dia: 80.0 for dia in self.red.iwda}
        for ultimo, valido in (("2026-12-24", True), ("2026-12-23", False)):
            cierres = {dia: precio for dia, precio in self.red.cierres["V"].items() if dia <= ultimo}
            with self.subTest(ultimo=ultimo):
                try:
                    opportunities.analizar_activo(VISA, cierres, referencia, self.red.cambio, date(2026, 12, 31))
                except ValueError as error:
                    self.assertFalse(valido)
                    self.assertIn("No hay precios recientes de Visa", str(error))
                else:
                    self.assertTrue(valido)

    def test_sin_una_subida_clara_o_sin_buenas_cuentas_no_destaca_ninguna(self):
        self.assertIsNone(opportunities.buscar_oportunidades(AHORA)["destacado"])
        self.red.subir("TSLA", total=0.50)  # Gana y genera dinero, pero sus ventas y beneficios bajan.
        self.olvidar()
        radar = opportunities.buscar_oportunidades(AHORA)
        self.assertEqual((radar["destacado"], radar["activos_analizados"]), (None, 11))

    def test_exige_subir_en_el_mes_y_en_el_trimestre_y_mas_que_la_bolsa(self):
        referencia = {dia: 80.0 for dia in self.red.iwda}

        def senal(cierres, referencia=referencia):
            return opportunities.analizar_activo(VISA, cierres, referencia, self.red.cambio, date(2026, 12, 31))["senal_positiva"]

        self.red.subir("V")
        subida = self.red.cierres["V"]
        self.assertTrue(senal(subida))
        self.assertFalse(senal({**subida, AYER: (subida["2026-11-30"][0] - 1,) * 2}))
        self.assertFalse(senal(subida, {dia: 80.0 if dia < "2026-12-01" else 120.0 for dia in referencia}))

    def test_la_volatilidad_no_depende_del_cambio_ni_de_los_festivos_de_londres(self):
        self.red.subir("V")
        limpio = opportunities.buscar_oportunidades(AHORA)["destacado"]["volatilidad"]
        self.red.cambio = {dia: 1.25 + 0.02 * (i % 2) for i, dia in enumerate(self.red.cambio)}
        self.olvidar()
        self.assertAlmostEqual(opportunities.buscar_oportunidades(AHORA)["destacado"]["volatilidad"], limpio)

    def test_una_empresa_sin_todas_las_cifras_no_impide_elegir_otra(self):
        """Los bancos no declaran su inversión: repetir la consulta no lo arregla."""
        self.red.subir("JPM", total=0.50)
        radar = opportunities.buscar_oportunidades(AHORA)
        self.assertEqual((radar["destacado"], radar["empresas_sin_datos"], radar["errores"]), (None, ["JPMorgan Chase"], []))
        self.red.subir("V")
        self.olvidar()
        radar = opportunities.buscar_oportunidades(AHORA)
        self.assertEqual((radar["destacado"]["simbolo"], radar["empresas_sin_datos"]), ("V", ["JPMorgan Chase"]))

    def test_un_fallo_de_consulta_se_declara_sin_detener_a_las_demas(self):
        self.red.subir("V")
        self.red.subir("AAPL", total=0.50)
        self.red.fallan = {"eod/MSFT.US", "xbrl/companyfacts/CIK0000320193.json"}
        with self.assertLogs("analysis.opportunities", "WARNING"):
            radar = opportunities.buscar_oportunidades(AHORA)
        self.assertEqual([error["simbolo"] for error in radar["errores"]], ["AAPL", "MSFT"])
        self.assertEqual((radar["destacado"]["simbolo"], radar["activos_analizados"]), ("V", 9))
        self.red.fallan = {"eodhd"}
        self.olvidar()
        with self.assertRaisesRegex(ValueError, "ninguna empresa"), self.assertLogs("analysis.opportunities"):
            opportunities.buscar_oportunidades(AHORA)

    def test_no_usa_precios_ni_cuentas_antiguos(self):
        self.red.subir("V")
        radar = opportunities.buscar_oportunidades(AHORA)
        self.red.fallan = {"ishares", "eodhd", "bce"}
        with self.assertLogs(level="WARNING"):
            self.assertEqual(opportunities.buscar_oportunidades(AHORA + timedelta(days=6))["destacado"]["simbolo"], "V")
            with self.assertRaisesRegex(ValueError, "no están al día"):
                opportunities.buscar_oportunidades(AHORA + timedelta(days=7))
        cuentas = radar["destacado"]["fundamentales"]
        for dias, valida in ((180, True), (181, False)):
            evaluacion = opportunities.evaluar_fundamentales(cuentas, date(2026, 9, 30) + timedelta(days=dias))
            self.assertEqual(evaluacion is not None, valida)

    def test_cada_comprobacion_de_las_cuentas(self):
        buenas = {
            "crecimiento_ingresos_pct": 5, "crecimiento_beneficios_pct": 5, "margen_beneficio_pct": 5, "flujo_caja_libre": 5, "per_actual": 20,
        }
        for cambios, puntos, cumple in (
            ({}, 4, True), ({"crecimiento_ingresos_pct": -1}, 3, True), ({"margen_beneficio_pct": -1}, 3, False),
            ({"flujo_caja_libre": 0}, 3, False), ({"crecimiento_ingresos_pct": 0, "crecimiento_beneficios_pct": -1}, 2, False),
        ):
            with self.subTest(cambios=cambios):
                evaluacion = opportunities.evaluar_fundamentales(
                    {"ultimo_trimestre_declarado": "2026-09-30", "metricas": {**buenas, **cambios}}, date(2026, 12, 31),
                )
                self.assertEqual((evaluacion["puntuacion_fundamental"], evaluacion["cumple"]), (puntos, cumple))


class PruebasLista(TestCase):
    def test_cada_empresa_esta_bien_identificada(self):
        self.assertEqual(len(EMPRESAS), 11)
        for campo in ("nombre", "simbolo", "cik"):
            self.assertEqual(len({getattr(empresa, campo) for empresa in EMPRESAS}), 11)
        self.assertLessEqual(set(CUENTAS), set(POR_SIMBOLO))
