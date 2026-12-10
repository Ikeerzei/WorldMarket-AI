import importlib
import json
from contextlib import ExitStack
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from services import calendar_data, market_data
from ui.report_embed import crear_embed, formato_porcentaje, formato_precio


def instante(valor):
    return datetime.fromisoformat(valor.replace("Z", "+00:00"))


CORTE_ABIERTO = instante("2024-06-10T12:00:00+00:00")
DIARIOS_ETF = [("2024-06-06", 90.0), ("2024-06-07", 100.0)]
METADATOS_ETF = {
    "symbol": "IWDA.AS",
    "currency": "EUR",
    "instrumentType": "ETF",
    "exchangeName": "AMS",
    "isin": "IE00B4L5Y983",
}
METADATOS_FONDO = {
    "symbol": "0P0001CLDK.F",
    "currency": "EUR",
    "instrumentType": "MUTUALFUND",
    "isin": "IE00BYX5NX33",
}


def marco(filas):
    fechas = [fecha for fecha, _ in filas]
    valores = [valor for _, valor in filas]
    return pd.DataFrame({"Close": valores}, index=pd.DatetimeIndex(fechas))


def calendario_xams(sesion_esperada, *, abierto, cierre_lunes="15:30"):
    sesiones = {
        dia: {
            "apertura": f"{dia}T07:00:00+00:00",
            "cierre": f"{dia}T{cierre}:00+00:00",
        }
        for dia, cierre in (
            ("2024-06-06", "15:30"),
            ("2024-06-07", "15:30"),
            ("2024-06-10", cierre_lunes),
        )
    }
    return {
        "abierto": abierto,
        "estado": "Abierto" if abierto else "Cerrado",
        "sesion_esperada": sesion_esperada,
        "sesiones_programadas": sesiones,
        "zona_mercado": "Europe/Amsterdam",
    }


class ProveedorFicticio:
    def __init__(self, diarios=(), barras=(), *, metadata_diaria=None, metadata_intradia=None):
        self.series = {"1d": diarios, "5m": barras}
        self.metadatos = {
            "1d": METADATOS_ETF if metadata_diaria is None else metadata_diaria,
            "5m": METADATOS_ETF if metadata_intradia is None else metadata_intradia,
        }
        self.intervalo = None

    def history(self, *, interval, **_):
        self.intervalo = interval
        serie = self.series[interval]
        if isinstance(serie, Exception):
            raise serie
        return marco(serie)

    def get_history_metadata(self):
        return self.metadatos[self.intervalo].copy()


class PruebasMercado(TestCase):
    def obtener_etf(self, proveedor, *, corte=CORTE_ABIERTO, calendario=None):
        with patch.object(market_data.yf, "Ticker", return_value=proveedor) as ticker:
            resultado = market_data.obtener_msci_world(corte=corte, calendario=calendario)
        ticker.assert_called_with("IWDA.AS")
        return resultado

    def test_barra_intradia_de_sesion_esperada_con_base_exacta(self):
        proveedor = ProveedorFicticio(DIARIOS_ETF, [("2024-06-10T11:55:00Z", 104.0)])
        calendario = calendario_xams("2024-06-10", abierto=True)

        dato = self.obtener_etf(proveedor, calendario=calendario)

        self.assertEqual(dato["clase_observacion"], "intradia")
        self.assertEqual(dato["sesion"], "2024-06-10")
        self.assertEqual(instante(dato["fecha_hora_dato"]), instante("2024-06-10T11:55:00Z"))
        self.assertEqual(dato["fecha_anterior"], "07/06/2024")
        self.assertEqual(dato["ultimo_valor"], 104.0)
        self.assertAlmostEqual(dato["variacion"], 4.0)
        self.assertEqual(dato["retraso_proveedor"], "desconocido")
        self.assertFalse(dato["faltan_barras_recientes"])
        self.assertEqual(dato["estado_identidad"], "confirmada")

    def test_rechaza_barras_fuera_de_sesion_futuras_e_incompletas(self):
        barras = [
            ("2024-06-07T12:00:00Z", 110.0),
            ("2024-06-10T06:55:00Z", 111.0),
            ("2024-06-10T07:02:00Z", 112.0),
            ("2024-06-10T11:57:00Z", 113.0),
            ("2024-06-10T12:15:00Z", 114.0),
        ]
        calendario = calendario_xams("2024-06-10", abierto=True)

        dato = self.obtener_etf(ProveedorFicticio(DIARIOS_ETF, barras), calendario=calendario)

        self.assertNotEqual(dato["clase_observacion"], "intradia")
        self.assertEqual(dato["fecha"], "07/06/2024")
        self.assertEqual(dato["ultimo_valor"], 100.0)

    def test_reserva_diaria_si_el_intradia_falla_o_esta_vacio(self):
        calendario = calendario_xams("2024-06-10", abierto=True)
        dias = DIARIOS_ETF + [("2024-06-10", 150.0), ("2024-06-11", 160.0)]
        for barras in ((), OSError("Sin respuesta del intradía simulado")):
            with self.subTest(barras=barras):
                dato = self.obtener_etf(ProveedorFicticio(dias, barras), calendario=calendario)
                self.assertEqual(dato["fecha"], "07/06/2024")
                self.assertEqual(dato["ultimo_valor"], 100.0)
                self.assertIsNone(dato["hora_dato"])
                self.assertFalse(dato["es_hoy"])
                self.assertTrue(dato["es_reserva"])

    def test_despues_del_cierre_fila_del_dia_sigue_sin_confirmacion(self):
        dias = DIARIOS_ETF + [("2024-06-10", 105.0)]
        calendario = calendario_xams("2024-06-10", abierto=False)
        dato = self.obtener_etf(
            ProveedorFicticio(dias),
            corte=instante("2024-06-10T16:00:00Z"),
            calendario=calendario,
        )

        self.assertEqual(dato["clase_observacion"], "diaria_no_confirmada")
        self.assertEqual(dato["fecha"], "10/06/2024")
        self.assertEqual(dato["ultimo_valor"], 105.0)
        self.assertFalse(dato["cierre_confirmado"])
        self.assertIsNone(dato["hora_dato"])
        self.assertIsNone(dato["variacion"])

    def test_descarta_una_fila_diaria_con_marca_explicita_posterior_al_corte(self):
        diarios = [("2024-06-07T00:00:00Z", 100.0), ("2024-06-10T17:00:00Z", 150.0)]
        dato = self.obtener_etf(
            ProveedorFicticio(diarios),
            corte=instante("2024-06-10T16:00:00Z"),
            calendario=calendario_xams("2024-06-10", abierto=False),
        )
        self.assertEqual(dato["ultimo_valor"], 100.0)
        self.assertEqual(dato["fecha"], "07/06/2024")

    def test_cierre_especial_excluye_barra_fuera_del_horario_XAMS(self):
        calendario = calendario_xams("2024-06-10", abierto=False, cierre_lunes="12:00")
        barras = [("2024-06-10T11:50:00Z", 102.0), ("2024-06-10T12:30:00Z", 110.0)]

        dato = self.obtener_etf(
            ProveedorFicticio(barras=barras),
            corte=instante("2024-06-10T13:00:00Z"),
            calendario=calendario,
        )

        self.assertEqual(dato["ultimo_valor"], 102.0)
        self.assertEqual(dato["clase_observacion"], "referencia_historica")
        self.assertIsNone(dato["variacion"])

    def test_cierre_previsto_fin_de_semana_festivo_y_preapertura(self):
        casos = (
            ("2024-06-08T11:00:00Z", "2024-06-07"),
            ("2024-12-25T11:00:00Z", "2024-12-24"),
            ("2024-06-10T06:55:00Z", "2024-06-07"),
        )
        for texto_corte, sesion in casos:
            with self.subTest(corte=texto_corte):
                corte = instante(texto_corte)
                calendario = calendar_data.obtener_calendario_msci(ahora=corte)
                proveedor = ProveedorFicticio([(sesion, 100.0), (corte.date().isoformat(), 150.0)])
                dato = self.obtener_etf(proveedor, corte=corte, calendario=calendario)

                self.assertFalse(calendario["abierto"])
                self.assertEqual(calendario["sesion_esperada"], sesion)
                self.assertEqual(dato["sesion"], sesion)
                self.assertEqual(dato["ultimo_valor"], 100.0)
                self.assertNotEqual(dato["clase_observacion"], "intradia")

    def test_calendario_conserva_hora_local_al_cambiar_horario_de_verano(self):
        for fecha, apertura in (("2024-03-22", "08:00"), ("2024-04-05", "07:00")):
            with self.subTest(fecha=fecha):
                calendario = calendar_data.obtener_calendario_msci(ahora=instante(f"{fecha}T10:00:00Z"))
                sesion = calendario["sesiones_programadas"][fecha]
                self.assertEqual(instante(sesion["apertura"]), instante(f"{fecha}T{apertura}:00Z"))
                self.assertEqual(calendario["sesion_esperada"], fecha)
                self.assertTrue(calendario["abierto"])

    def test_sin_calendario_conserva_diario_sin_afirmar_sesion_ni_variacion(self):
        proveedor = ProveedorFicticio(DIARIOS_ETF, [("2024-06-10T11:50:00Z", 105.0)])

        dato = self.obtener_etf(proveedor, calendario=None)

        self.assertEqual(dato["ultimo_valor"], 100.0)
        self.assertIsNone(dato["sesion"])
        self.assertIsNone(dato["mercado_abierto_al_corte"])
        self.assertIsNone(dato["variacion"])
        self.assertNotEqual(dato["clase_observacion"], "intradia")

    def test_base_con_hueco_no_lleva_a_variacion_de_varias_sesiones(self):
        proveedor = ProveedorFicticio(DIARIOS_ETF[:1], [("2024-06-10T11:50:00Z", 104.0)])
        dato = self.obtener_etf(proveedor, calendario=calendario_xams("2024-06-10", abierto=True))

        self.assertEqual(dato["ultimo_valor"], 104.0)
        self.assertIsNone(dato["variacion"])
        self.assertTrue(dato["variacion_motivo"])

    def test_base_intradia_exige_identificador_comun_verificado(self):
        barras = [("2024-06-10T11:50:00Z", 104.0)]
        calendario = calendario_xams("2024-06-10", abierto=True)
        para_base = {"currency": "EUR"}
        proveedor = ProveedorFicticio(DIARIOS_ETF, barras, metadata_diaria=para_base)
        dato = self.obtener_etf(proveedor, calendario=calendario)
        self.assertEqual(dato["ultimo_valor"], 104.0)
        self.assertIsNone(dato["variacion"])
        self.assertIn("símbolo o ISIN", dato["variacion_motivo"])

        proveedor = ProveedorFicticio(DIARIOS_ETF, barras, metadata_diaria={**para_base, "symbol": "IWDA.AS"})
        dato = self.obtener_etf(proveedor, calendario=calendario)
        self.assertAlmostEqual(dato["variacion"], 4.0)
        self.assertEqual(dato["estado_identidad_base"], "parcial")

    def test_duplicados_conflictivos_y_precios_invalidos_no_se_seleccionan(self):
        proveedor = ProveedorFicticio(DIARIOS_ETF, [
            ("2024-06-10T11:20:00Z", 104.0),
            ("2024-06-10T11:20:00Z", 104.0),
            ("2024-06-10T11:30:00Z", 107.0),
            ("2024-06-10T11:30:00Z", 106.0),
            ("2024-06-10T11:40:00Z", float("inf")),
            ("2024-06-10T11:45:00Z", -5.0),
            ("2024-06-10T11:50:00Z", float("nan")),
        ])

        dato = self.obtener_etf(proveedor, calendario=calendario_xams("2024-06-10", abierto=True))

        self.assertEqual(dato["ultimo_valor"], 104.0)
        self.assertEqual(instante(dato["fecha_hora_dato"]), instante("2024-06-10T11:20:00Z"))
        self.assertTrue(dato["faltan_barras_recientes"])

    def test_ausencia_total_de_cotizaciones_utilizables(self):
        proveedor = ProveedorFicticio(
            [("2024-06-06", 0.0), ("2024-06-07", True)],
            [("2024-06-10T11:50:00Z", float("inf"))],
        )
        with self.assertRaises(ValueError):
            self.obtener_etf(proveedor, calendario=calendario_xams("2024-06-10", abierto=True))

    def test_incompatibilidades_explicitas_pese_a_coincidir_la_divisa(self):
        for campo, incompatible in (
            ("symbol", "OTRO.AS"),
            ("instrumentType", "EQUITY"),
            ("isin", "IE00BYX5NX33"),
            ("exchangeName", "NYQ"),
        ):
            with self.subTest(campo=campo):
                metadatos = {**METADATOS_ETF, campo: incompatible}
                proveedor = ProveedorFicticio(DIARIOS_ETF, metadata_diaria=metadatos)
                with self.assertRaises(ValueError):
                    self.obtener_etf(proveedor, calendario=calendario_xams("2024-06-10", abierto=True))

    def test_rechazo_de_intradia_incompatible_no_contamina_serie_diaria(self):
        proveedor = ProveedorFicticio(
            DIARIOS_ETF,
            [("2024-06-10T11:50:00Z", 140.0)],
            metadata_intradia={**METADATOS_ETF, "symbol": "OTRO.AS"},
        )

        dato = self.obtener_etf(proveedor, calendario=calendario_xams("2024-06-10", abierto=True))

        self.assertEqual(dato["ultimo_valor"], 100.0)
        self.assertEqual(dato["estado_identidad"], "confirmada")

    def test_fondo_secundario_de_identidad_parcial_y_hora_desconocida(self):
        proveedor = ProveedorFicticio(
            [("2024-06-07", 100.0), ("2024-06-10", 102.0), ("2024-06-11", 250.0)],
            metadata_diaria={"symbol": "0P0001CLDK.F", "currency": "EUR"},
        )
        with patch.object(market_data.yf, "Ticker", return_value=proveedor) as ticker:
            dato = market_data.obtener_fidelity(corte=CORTE_ABIERTO)

        ticker.assert_called_with("0P0001CLDK.F")
        self.assertEqual(dato["clase_observacion"], "diaria_fondo")
        self.assertEqual(dato["estado_identidad"], "parcial")
        self.assertFalse(dato["confirmacion_emisor"])
        self.assertIn("finance.yahoo.com", dato["fuente"])
        self.assertIsNone(dato["fecha_hora_dato"])
        self.assertEqual(dato["fecha"], "10/06/2024")
        self.assertEqual(dato["fecha_anterior"], "07/06/2024")
        self.assertAlmostEqual(dato["variacion"], 2.0)

    def test_variacion_no_finita_se_omite_preservando_precio_finito(self):
        proveedor = ProveedorFicticio(
            [("2024-06-07", 1e-308), ("2024-06-10", 1e308)], metadata_diaria=METADATOS_FONDO
        )
        with patch.object(market_data.yf, "Ticker", return_value=proveedor):
            dato = market_data.obtener_fidelity(corte=CORTE_ABIERTO)

        self.assertEqual(dato["ultimo_valor"], 1e308)
        self.assertIsNone(dato["variacion"])
        json.dumps(dato, allow_nan=False)

    def test_historico_utiliza_el_corte_y_conserva_dias_anteriores(self):
        cierres = [(fecha.isoformat(), 100.0) for fecha in pd.bdate_range("2024-05-01", "2024-06-12")]
        proveedor = ProveedorFicticio(cierres)
        with patch.object(market_data.yf, "Ticker", return_value=proveedor):
            historial = market_data.obtener_historial_msci(corte=CORTE_ABIERTO)

        self.assertEqual(historial["fechas"][-1], "2024-06-07")
        self.assertEqual(len(historial["fechas"]), len(historial["precios"]))

    def test_historico_incompatible_no_alimenta_calculos(self):
        cierres = [(fecha.isoformat(), 100.0) for fecha in pd.bdate_range("2024-05-01", "2024-06-12")]
        proveedor = ProveedorFicticio(cierres, metadata_diaria={**METADATOS_ETF, "instrumentType": "EQUITY"})
        with patch.object(market_data.yf, "Ticker", return_value=proveedor), self.assertRaises(ValueError):
            market_data.obtener_historial_msci(corte=CORTE_ABIERTO)


class PruebasInformeMercado(TestCase):
    @classmethod
    def setUpClass(cls):
        entorno = {"OLLAMA_URL": "http://127.0.0.1:1", "OLLAMA_MODEL": "modelo-de-prueba"}
        with patch.dict("os.environ", entorno), patch("dotenv.load_dotenv", return_value=False):
            cls.informes = importlib.import_module("services.report_service")

    def generar(self, *, falla_ollama=False, incluir_oportunidades=False):
        corte = instante("2024-06-10T15:25:00Z")
        generacion = instante("2024-06-10T15:40:00Z")
        calendario = calendario_xams("2024-06-10", abierto=True)
        reloj = corte
        evidencias = []
        pasos = []

        def simular_calendario(ahora=None):
            pasos.append("calendario")
            self.assertEqual(ahora, corte)
            return calendario

        def simular_ollama(datos):
            nonlocal reloj
            pasos.append("Ollama")
            evidencias.extend(datos)
            reloj = generacion
            if falla_ollama:
                raise RuntimeError("Ollama ficticio no disponible")
            return {"claves_mercado": []}

        proveedores = {
            "0P0001CLDK.F": ProveedorFicticio(
                [("2024-06-07", 120.0), ("2024-06-10", 122.0)], metadata_diaria=METADATOS_FONDO
            ),
            "IWDA.AS": ProveedorFicticio(DIARIOS_ETF, [
                ("2024-06-10T15:15:00Z", 103.0),
                ("2024-06-10T15:26:00Z", 130.0),
            ]),
        }

        with ExitStack() as contextos:
            reloj_informe = contextos.enter_context(patch.object(self.informes, "datetime", wraps=datetime))
            reloj_informe.now.side_effect = lambda zona: reloj.astimezone(zona)
            contextos.enter_context(patch.object(market_data.yf, "Ticker", side_effect=proveedores.__getitem__))
            for nombre in ("obtener_historial_msci", "obtener_impacto_empresas", "contrastar_noticias",
                           "obtener_calendario_economico", "guardar_historial", "guardar_noticias"):
                contextos.enter_context(patch.object(self.informes, nombre, return_value=None))
            calcular_calendario = contextos.enter_context(patch.object(
                self.informes, "obtener_calendario_msci", side_effect=simular_calendario
            ))
            contextos.enter_context(patch.object(self.informes, "analizar_con_ia", side_effect=simular_ollama))
            guardar = contextos.enter_context(patch.object(self.informes, "guardar_informe", return_value=1))
            oportunidades = contextos.enter_context(patch.object(
                self.informes, "buscar_oportunidades_con_fundamentales", return_value={"destacado": None}
            ))
            informe = self.informes.generar_informe(incluir_oportunidades=incluir_oportunidades)

        calcular_calendario.assert_called_once()
        self.assertEqual(pasos, ["calendario", "Ollama"])
        if incluir_oportunidades:
            oportunidades.assert_called_once_with()
        else:
            oportunidades.assert_not_called()
        guardar.assert_called_once_with("intact" if incluir_oportunidades else "act", informe)
        self.assertEqual(instante(informe["corte"]), corte)
        self.assertEqual(instante(informe["fecha_generacion"]), generacion)
        self.assertTrue(informe["calendario"]["abierto"])
        return informe, {elemento["id"]: elemento["datos"] for elemento in evidencias}

    def test_cruce_del_cierre_conserva_corte_y_la_misma_evidencia_en_discord(self):
        for falla in (False, True):
            with self.subTest(falla_ollama=falla):
                informe, evidencia = self.generar(falla_ollama=falla)
                mercado = informe["mercado"]
                fidelity = informe["fidelity"]
                self.assertEqual(mercado["ultimo_valor"], 103.0)
                self.assertEqual(mercado["clase_observacion"], "intradia")
                self.assertEqual(evidencia["MERCADO"], mercado)
                self.assertEqual(evidencia["FONDO"], fidelity)
                if falla:
                    self.assertIsNone(informe["analisis_ia"])
                    self.assertTrue(any(error["servicio"] == "Inteligencia artificial" for error in informe["errores"]))

                embed = crear_embed(informe)
                campo_etf = next(campo for campo in embed.fields if "IWDA" in campo.name)
                campo_fondo = next(campo for campo in embed.fields if "Fidelity" in campo.name)
                self.assertIn(formato_precio(mercado["ultimo_valor"]), campo_etf.value)
                self.assertIn(formato_porcentaje(mercado["variacion"]), campo_etf.value)
                self.assertIn(mercado["fecha_anterior"], campo_etf.value)
                self.assertIn("desconocido", campo_etf.value.lower())
                self.assertIn("abierto", campo_etf.value.lower())
                self.assertIn(formato_precio(fidelity["ultimo_valor"]), campo_fondo.value)
                self.assertIn(fidelity["fecha_anterior"], campo_fondo.value)
                self.assertIn("Yahoo", campo_fondo.value)
                self.assertIn("confirm", campo_fondo.value.lower())

    def test_radar_mantiene_el_contrato_de_informe_compartido(self):
        informe, evidencia = self.generar(incluir_oportunidades=True)

        self.assertEqual(informe["oportunidades"], {"destacado": None})
        self.assertEqual(set(evidencia), {"MERCADO", "FONDO"})
        self.assertEqual(evidencia["MERCADO"], informe["mercado"])
        self.assertEqual(evidencia["FONDO"], informe["fidelity"])
        json.dumps(informe, allow_nan=False)

    def test_crea_embed_de_informe_previo_sin_campos_nuevos(self):
        datos_previos = {
            "divisa": "EUR", "ultimo_valor": 120.0, "valor_anterior": 118.0,
            "variacion": 1.7, "fecha": "07/06/2024", "fecha_anterior": "06/06/2024",
            "hora_dato": None, "es_hoy": False,
        }
        fidelity = {**datos_previos, "ticker": "0P0001CLDK.F",
                    "fuente": "https://finance.yahoo.com/quote/0P0001CLDK.F/history/"}
        mercado = {**datos_previos, "ticker": "IWDA.AS", "ultimo_valor": 101.0,
                   "fuente": "https://finance.yahoo.com/quote/IWDA.AS/history/"}
        informe = {
            "fecha_generacion": "2024-06-08T11:00:00+02:00",
            "fidelity": fidelity,
            "mercado": mercado,
            "evidencias": [
                {"id": "FONDO", "datos": fidelity},
                {"id": "MERCADO", "datos": mercado},
            ],
        }

        campos = crear_embed(informe).fields

        self.assertTrue(any(formato_precio(fidelity["ultimo_valor"]) in campo.value for campo in campos))
        self.assertTrue(any("07/06/2024" in campo.value for campo in campos))
