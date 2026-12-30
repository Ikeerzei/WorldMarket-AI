import importlib
import json
import tempfile
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from services import calendar_data, market_data
from services import fidelity_nav
from database import storage
from ui.embed_utils import dividir_embed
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

    def _respuesta_ft(self, filas, *, isin=True, nombre=True, tabla=True):
        contenido = ""

        if isin:
            contenido += "<p>IE00BYX5NX33</p>"

        if nombre:
            contenido += "<h1>Fidelity MSCI World Index Fund EUR P Acc</h1>"

        if tabla:
            contenido += """
            <table>
                <tr>
                    <th>Date</th><th>Open</th><th>High</th>
                    <th>Low</th><th>Close</th><th>Volume</th>
                </tr>
            """

            for fecha, precio in filas:
                contenido += f"""
                <tr>
                    <td>{fecha}</td>
                    <td>{precio}</td>
                    <td>{precio}</td>
                    <td>{precio}</td>
                    <td>{precio}</td>
                    <td>0</td>
                </tr>
                """

            contenido += "</table>"

        class Respuesta:
            text = contenido

            def raise_for_status(self):
                pass

        return Respuesta()

    def test_fondo_obtiene_nav_historico_de_ft_markets(self):
        respuesta = self._respuesta_ft([
            ("Friday, June 07, 2024", 100.0),
            ("Monday, June 10, 2024", 102.0),
        ])

        with patch.object(market_data.requests, "get", return_value=respuesta):
            dato = market_data.obtener_fidelity(corte=CORTE_ABIERTO)

        self.assertEqual(dato["ultimo_valor"], 102.0)
        self.assertEqual(dato["fecha_referencia"], "2024-06-10")
        self.assertEqual(dato["proveedor"], "FT Markets")
        self.assertEqual(len(dato["historial_nav"]), 2)
        self.assertTrue(dato["identidad_confirmada"])

    def test_fondo_rechaza_isin_no_confirmado_por_ft(self):
        respuesta = self._respuesta_ft(
            [("Monday, June 10, 2024", 102.0)],
            isin=False,
        )

        with patch.object(market_data.requests, "get", return_value=respuesta):
            with self.assertRaises(ValueError):
                market_data.obtener_fidelity(corte=CORTE_ABIERTO)

    def test_fondo_rechaza_clase_incorrecta(self):
        respuesta = self._respuesta_ft(
            [("Monday, June 10, 2024", 102.0)],
            nombre=False,
        )

        with patch.object(market_data.requests, "get", return_value=respuesta):
            with self.assertRaises(ValueError):
                market_data.obtener_fidelity(corte=CORTE_ABIERTO)

    def test_fondo_rechaza_historico_demasiado_antiguo(self):
        respuesta = self._respuesta_ft([
            ("Saturday, June 01, 2024", 100.0),
        ])

        with patch.object(market_data.requests, "get", return_value=respuesta):
            with self.assertRaises(ValueError):
                market_data.obtener_fidelity(
                    corte=instante("2024-06-10T12:00:00Z")
                )

    def test_variacion_extrema_de_ft_se_marca_para_revision(self):
        respuesta = self._respuesta_ft([
            ("Friday, June 07, 2024", 100.0),
            ("Monday, June 10, 2024", 125.0),
        ])

        with patch.object(market_data.requests, "get", return_value=respuesta):
            dato = market_data.obtener_fidelity(corte=CORTE_ABIERTO)

        self.assertTrue(dato["alerta_anomalia"])
        self.assertEqual(dato["ultimo_valor"], 125.0)

    def test_fondo_rechaza_respuesta_sin_tabla_historica(self):
        respuesta = self._respuesta_ft(
            [],
            tabla=False,
        )

        with patch.object(market_data.requests, "get", return_value=respuesta):
            with self.assertRaises(ValueError):
                market_data.obtener_fidelity(corte=CORTE_ABIERTO)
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


class PruebasFidelityCache(TestCase):
    def test_fallback_conserva_el_ultimo_nav_validado_y_lo_marca_antiguo(self):
        dato = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_identidad": "confirmada",
            "estado_dato": "actual",
            "fecha_referencia": "2024-06-07",
            "fecha_consulta": "2024-06-07T17:00:00+02:00",
            "proveedor": "FT Markets",
            "ultimo_valor": 123.45,
            "divisa": "EUR",
            "variacion": 1.2,
            "valor_anterior": 122.0,
            "fecha_anterior": "06/06/2024",
            "fecha_base": "2024-06-06",
            "tipo_variacion": "Entre fechas diarias",
            "retraso_proveedor": "desconocido",
            "confirmacion_emisor": False,
        }
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)
            with (
                patch.object(storage, "CARPETA_DATOS", ruta),
                patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
                patch.object(fidelity_nav, "consultar_proveedor", return_value=dato),
            ):
                guardado = fidelity_nav.obtener_fidelity(corte=instante("2024-06-07T18:00:00Z"))
                self.assertEqual(guardado["estado_dato"], "actual")

                with patch.object(fidelity_nav, "consultar_proveedor", side_effect=TimeoutError):
                    recuperado = fidelity_nav.obtener_fidelity(corte=instante("2024-06-10T12:00:00Z"))

        self.assertEqual(recuperado["ultimo_valor"], 123.45)
        self.assertEqual(recuperado["estado_dato"], "cache_antigua")
        self.assertEqual(recuperado["antiguedad_dias"], 3)
        self.assertIsNone(recuperado["variacion"])
        self.assertIsNone(recuperado["valor_anterior"])
        self.assertEqual(recuperado["proveedor"], "FT Markets")
        embed = crear_embed({"fidelity": recuperado})
        self.assertIn("dato antiguo", embed.description)
        self.assertIn("Dato guardado hace 3 dias", embed.fields[0].value)
        self.assertNotIn("%", embed.fields[0].value)

    def test_nav_corregido_del_mismo_dia_actualiza_la_cache(self):
        dato = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_dato": "actual",
            "fecha_referencia": "2024-06-07",
            "fecha_consulta": "2024-06-07T17:00:00+02:00",
            "proveedor": "FT Markets",
            "ultimo_valor": 123.45,
            "divisa": "EUR",
        }
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)
            with patch.object(storage, "CARPETA_DATOS", ruta), patch.object(storage, "RUTA_DB", ruta / "prueba.db"):
                storage.guardar_fidelity_nav(dato)
                corregido = {**dato, "ultimo_valor": 124.0, "fecha_consulta": "2024-06-07T18:00:00+02:00"}
                storage.guardar_fidelity_nav(corregido)
                recuperado = storage.obtener_ultimo_fidelity_nav()
        self.assertEqual(recuperado["ultimo_valor"], 124.0)
        self.assertEqual(recuperado["fecha_consulta"], "2024-06-07T18:00:00+02:00")

    def test_fallo_de_persistencia_no_descarta_dato_fresco(self):
        dato = {
            "identificador_contrastado": True,
            "alerta_anomalia": False,
            "ultimo_valor": 123.45,
            "estado_dato": "actual",
        }
        with (
            patch.object(fidelity_nav, "consultar_proveedor", return_value=dato),
            patch.object(fidelity_nav, "guardar_fidelity_nav", side_effect=OSError),
            patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav") as cargar_cache,
        ):
            resultado = fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
        self.assertIs(resultado, dato)
        cargar_cache.assert_not_called()

    def test_nav_anomalo_no_se_presenta_sin_una_cache_validada(self):
        dato = {
            "identificador_contrastado": True,
            "proveedor": "FT Markets",
            "alerta_anomalia": True,
            "ultimo_valor": 999.0,
            "fuente": "https://markets.ft.com/data/funds/tearsheet/historical?s=IE00BYX5NX33:EUR",
        }
        with (
            patch.object(fidelity_nav, "consultar_proveedor", return_value=dato),
            patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=None),
        ):
            resultado = fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
        self.assertEqual(resultado["estado_dato"], "anomalia_bloqueada")
        self.assertNotIn("ultimo_valor", resultado)
        self.assertEqual(resultado["proveedor"], "FT Markets")
        embed = crear_embed({"fidelity": resultado})
        self.assertIn("NAV descartado por una variacion anomala", embed.description)
        self.assertIn("NAV EUR no disponible: el dato recibido tiene una variacion anomala", embed.fields[0].value)
        self.assertNotIn("999", embed.fields[0].value)

    def test_nav_anomalo_con_cache_explica_el_bloqueo_del_dato_reciente(self):
        ultimo_validado = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_identidad": "confirmada",
            "estado_dato": "actual",
            "fecha_referencia": "2024-06-07",
            "fecha_consulta": "2024-06-07T17:00:00+02:00",
            "proveedor": "FT Markets",
            "ultimo_valor": 123.45,
            "divisa": "EUR",
            "confirmacion_emisor": False,
            "retraso_proveedor": "desconocido",
            "fuente": "https://markets.ft.com/data/funds/tearsheet/historical?s=IE00BYX5NX33:EUR",
        }
        anomalo = {"alerta_anomalia": True, "ultimo_valor": 999.0}
        with (
            patch.object(fidelity_nav, "consultar_proveedor", return_value=anomalo),
            patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=ultimo_validado),
        ):
            resultado = fidelity_nav.obtener_fidelity(corte=instante("2024-06-10T12:00:00Z"))
        nav = crear_embed({"fidelity": resultado}).fields[0].value
        self.assertIn("123,4500", nav)
        self.assertIn("descartado el ultimo dato recibido por una variacion anomala", nav)
        self.assertNotIn("999", nav)

    def test_sin_proveedor_ni_cache_no_devuelve_nav(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)
            with (
                patch.object(storage, "CARPETA_DATOS", ruta),
                patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
                patch.object(fidelity_nav, "consultar_proveedor", side_effect=TimeoutError),
                self.assertRaises(ValueError),
            ):
                fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)

    def test_guarda_historico_y_calcula_variaciones_semanal_y_mensual(self):
        fecha_consulta = "2026-12-14T00:00:00+01:00"

        def observacion(fecha, precio):
            return {
                "isin_esperado": market_data.FIDELITY_ISIN,
                "identificador_contrastado": True,
                "estado_identidad": "confirmada",
                "estado_dato": "actual",
                "alerta_anomalia": False,
                "fecha_referencia": fecha,
                "fecha_consulta": fecha_consulta,
                "proveedor": "FT Markets",
                "ultimo_valor": precio,
                "divisa": "EUR",
            }

        historial = [
            observacion("2026-11-13", 96.13827160493828),
            observacion("2026-12-04", 100.0),
            observacion("2026-12-11", 97.34),
        ]

        dato_actual = {
            **historial[-1],
            "instrumento": "Fidelity MSCI World Index Fund P EUR Acc",
            "fuente": "https://markets.ft.com/data/funds/tearsheet/historical?s=IE00BYX5NX33:EUR",
            "historial_nav": historial,
            "confirmacion_emisor": False,
        }

        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)

            with (
                patch.object(storage, "CARPETA_DATOS", ruta),
                patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
                patch.object(
                    fidelity_nav,
                    "consultar_proveedor",
                    return_value=dato_actual,
                ),
            ):
                resultado = fidelity_nav.obtener_fidelity(
                    corte=instante("2026-12-14T12:00:00Z")
                )

                guardados = storage.obtener_historial_fidelity_nav()

        self.assertEqual(len(guardados), 3)
        self.assertAlmostEqual(resultado["variacion_semanal"], -2.66, places=2)
        self.assertAlmostEqual(resultado["variacion_mensual"], 1.25, places=2)
        self.assertEqual(
            resultado["variacion_semanal_fecha_base"],
            "2026-12-04",
        )
        self.assertEqual(
            resultado["variacion_mensual_fecha_base"],
            "2026-11-13",
        )

    def test_no_calcula_variaciones_si_falta_historico_comparable(self):
        dato = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_identidad": "confirmada",
            "estado_dato": "actual",
            "alerta_anomalia": False,
            "fecha_referencia": "2026-12-11",
            "fecha_consulta": "2026-12-14T00:00:00+01:00",
            "proveedor": "FT Markets",
            "ultimo_valor": 14.03,
            "divisa": "EUR",
            "historial_nav": [],
        }

        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)

            with (
                patch.object(storage, "CARPETA_DATOS", ruta),
                patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
                patch.object(
                    fidelity_nav,
                    "consultar_proveedor",
                    return_value=dato,
                ),
            ):
                resultado = fidelity_nav.obtener_fidelity(
                    corte=instante("2026-12-14T12:00:00Z")
                )

        self.assertIsNone(resultado["variacion_semanal"])
        self.assertIsNone(resultado["variacion_mensual"])

    def test_nav_de_cache_no_conserva_variaciones_semanales_ni_mensuales(self):
        dato = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_identidad": "confirmada",
            "estado_dato": "actual",
            "fecha_referencia": "2026-12-11",
            "fecha_consulta": "2026-12-11T17:00:00+01:00",
            "proveedor": "FT Markets",
            "ultimo_valor": 14.03,
            "divisa": "EUR",
            "variacion_semanal": -2.66,
            "variacion_mensual": 1.25,
        }

        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)

            with (
                patch.object(storage, "CARPETA_DATOS", ruta),
                patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
            ):
                storage.guardar_fidelity_nav(dato)

                with patch.object(
                    fidelity_nav,
                    "consultar_proveedor",
                    side_effect=TimeoutError,
                ):
                    resultado = fidelity_nav.obtener_fidelity(
                        corte=instante("2026-12-14T12:00:00Z")
                    )

        self.assertEqual(resultado["estado_dato"], "cache_antigua")
        self.assertIsNone(resultado["variacion_semanal"])
        self.assertIsNone(resultado["variacion_mensual"])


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
        modo_radar = incluir_oportunidades

        def simular_calendario(ahora=None):
            pasos.append("calendario")
            self.assertEqual(ahora, corte)
            return calendario

        def simular_ollama(datos, *, incluir_oportunidades):
            nonlocal reloj
            self.assertEqual(incluir_oportunidades, modo_radar)
            pasos.append("Ollama")
            evidencias.extend(datos)
            reloj = generacion
            if falla_ollama:
                raise RuntimeError("Ollama ficticio no disponible")
            return {"claves_mercado": []}

        proveedores = {
            "IWDA.AS": ProveedorFicticio(DIARIOS_ETF, [
                ("2024-06-10T15:15:00Z", 103.0),
                ("2024-06-10T15:26:00Z", 130.0),
            ]),
        }

        with ExitStack() as contextos:
            directorio_temporal = Path(contextos.enter_context(
                tempfile.TemporaryDirectory()
            ))
            contextos.enter_context(patch.object(storage, "CARPETA_DATOS", directorio_temporal))
            contextos.enter_context(patch.object(storage, "RUTA_DB", directorio_temporal / "prueba.db"))
            reloj_informe = contextos.enter_context(patch.object(self.informes, "datetime", wraps=datetime))
            reloj_informe.now.side_effect = lambda zona: reloj.astimezone(zona)
            contextos.enter_context(patch.object(market_data.yf, "Ticker", side_effect=proveedores.__getitem__))
            contextos.enter_context(patch.object(
                self.informes,
                "obtener_fidelity",
                return_value={
                    "instrumento": "Fidelity MSCI World Index Fund P EUR Acc",
                    "isin_esperado": "IE00BYX5NX33",
                    "identificador_contrastado": True,
                    "estado_identidad": "confirmada",
                    "estado_dato": "actual",
                    "ultimo_valor": 122.0,
                    "divisa": "EUR",
                    "fecha_referencia": "2024-06-10",
                    "proveedor": "FT Markets",
                    "fuente": "https://markets.ft.com/data/funds/tearsheet/historical?s=IE00BYX5NX33:EUR",
                    "variacion": None,
                    "variacion_semanal": None,
                    "variacion_mensual": None,
                    "confirmacion_emisor": False,
                    "alerta_anomalia": False,
                    "tipo_dato": "NAV diario de Fidelity consultado en FT Markets",
                }
            ))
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
                cuerpo = " ".join(campo.name + " " + campo.value for campo in embed.fields)
                self.assertNotIn(formato_precio(mercado["ultimo_valor"]), cuerpo)
                self.assertNotIn("MSCI World en el mercado", cuerpo)
                self.assertNotIn("Evolucion real del mercado", cuerpo)
                nav = next(campo for campo in embed.fields if campo.name.startswith("VALOR ACTUAL"))
                self.assertNotIn(formato_porcentaje(fidelity["variacion"]), nav.value)
                self.assertIn("sin variacion comparable", nav.value.lower())
                self.assertNotIn("IWDA", nav.value)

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
            "fuente": "https://markets.ft.com/data/funds/tearsheet/historical?s=IE00BYX5NX33:EUR",
        }
        informe = {"fecha_generacion": "2024-06-08T11:00:00+02:00", "fidelity": datos_previos}
        embed = crear_embed(informe)
        campos = {campo.name: campo.value for campo in embed.fields}
        self.assertIn("NAV EUR no disponible", next(valor for nombre, valor in campos.items() if nombre.startswith("VALOR ACTUAL")))
        self.assertNotIn("120,0000", " ".join(campos.values()))

    def informe_sintetico(self):
        informe, _ = self.generar(falla_ollama=True)
        informe["tendencias"] = {
            "ticker": "IWDA.AS",
            "fuente": informe["mercado"]["fuente"],
            "ultima_sesion_esperada": "2024-06-07",
            "volatilidad_anualizada": 9.5,
            "rentabilidades": {
                "semanal": {"variacion": 1.25, "fecha_base": "2024-05-31", "fecha_final": "2024-06-07", "sesiones": 5},
                "mensual": {"variacion": -2.02, "fecha_base": "2024-05-10", "fecha_final": "2024-06-07", "sesiones": 20},
                "anual": {"variacion": 10.2, "fecha_base": "2023-06-13", "fecha_final": "2024-06-07", "sesiones": 252},
            },
        }
        informe["empresas"] = {
            "posiciones_analizadas": 12,
            "periodo_analizado": ["2024-06-06", "2024-06-07"],
            "cobertura_renta_variable": 28.1,
            "contribucion_parcial_pp": 0.13,
            "mayores_subidas": [{"nombre": "Empresa Alfa", "ticker": "A", "contribucion_pp": 0.22}],
            "mayores_bajadas": [{"nombre": "Empresa Beta", "ticker": "B", "contribucion_pp": -0.09}],
            "fuente_composicion": "https://example.com/composicion-iwda",
            "fuentes_cotizaciones": ["https://example.com/quote/A/", "https://example.com/quote/B/"],
        }
        informe["evidencias"].append({"id": "HISTORICO", "datos": informe["tendencias"]})
        eventos = []
        for numero in range(1, 6):
            fecha = f"2024-06-{10 + numero}T12:00:00+00:00"
            nombre = f"Publicación económica de prueba {numero}"
            enlace = f"https://example.com/eventos/{numero}"
            eventos.append({"nombre": nombre, "fecha": fecha, "impacto": "Alto", "organismo": "Agencia de prueba", "fuente": enlace})
            informe["evidencias"].append({
                "id": f"EVENTO_{numero}", "nombre": nombre, "fecha": fecha, "impacto_potencial": "Alto",
                "organismo": "Agencia de prueba", "enlace": enlace, "hora_confirmada": True,
            })
        informe["calendario_economico"] = {"eventos": eventos}
        informe["estado_fuentes"] = [{"estado": "Correcto"}, {"estado": "Error", "fuente": "fuente caída"}]
        return informe

    def test_informe_compacto_atribuye_datos_historicos_y_preserva_contexto(self):
        informe = self.informe_sintetico()
        embed = crear_embed(informe)
        campos = {campo.name: campo.value for campo in embed.fields}
        self.assertEqual(len(dividir_embed(embed)), 1)
        self.assertEqual(len(embed.fields), 5)
        self.assertEqual(embed.title, "WORLDMarketAI | MSCI WORLD")
        self.assertEqual(list(campos), [
            "VALOR ACTUAL - FIDELITY MSCI WORLD P EUR ACC", "ANALISIS",
            "NOTICIAS IMPORTANTES", "CONCLUSION", "FUENTES Y ACTUALIZACION",
        ])
        cuerpo = " ".join(campo.name + " " + campo.value for campo in embed.fields)
        self.assertNotIn("MSCI World en el mercado", cuerpo)
        self.assertNotIn("Evolucion real del mercado", cuerpo)
        self.assertNotIn("101,0000", cuerpo)
        self.assertNotRegex(cuerpo, r"\[\d+\]")
        self.assertIn("sin variacion comparable", next(valor for nombre, valor in campos.items() if nombre.startswith("VALOR ACTUAL")).lower())
        self.assertIn("Sin prevision fiable", campos["ANALISIS"])
        self.assertIn("Incertidumbre", campos["ANALISIS"])
        self.assertIn("no hay noticias recientes", campos["NOTICIAS IMPORTANTES"].lower())
        self.assertIn("Actualizado", campos["FUENTES Y ACTUALIZACION"])
        self.assertTrue(all(not campo.inline for campo in embed.fields))

    def test_muestra_dato_diario_de_iwda_sin_presentarlo_como_cierre_confirmado(self):
        informe = {"mercado": {"ultimo_valor": 120, "divisa": "EUR", "ticker": "IWDA.AS"}}
        embed = crear_embed(informe)
        cuerpo = " ".join(campo.name + " " + campo.value for campo in embed.fields)
        self.assertNotIn("120,0000", cuerpo)
        self.assertNotIn("MSCI World en el mercado", cuerpo)
        self.assertIn("NAV EUR no disponible", cuerpo)

    def test_perspectiva_acepta_cifra_respaldada_y_descarta_cifra_libre(self):
        informe = self.informe_sintetico()
        informe["analisis_ia"] = {
            "proxima_semana": {"direccion": "Alcista", "confianza": "Baja", "fuentes": ["HISTORICO"], "motivo": "La evidencia mantiene una tendencia moderada."},
            "proximo_mes": {"direccion": "Alcista", "confianza": "Baja", "fuentes": ["HISTORICO"], "motivo": "Subira un 20 %."},
        }
        analisis = next(campo.value for campo in crear_embed(informe).fields if campo.name == "ANALISIS")
        self.assertIn("Perspectiva semana:** favorable", analisis)
        self.assertIn("Perspectiva mes:** Sin prevision fiable", analisis)
        self.assertNotIn("Subira un 20 %", analisis)
        self.assertNotIn("[1]", analisis)

    def test_balance_no_presenta_direccion_si_la_confianza_es_insuficiente(self):
        informe = self.informe_sintetico()
        informe["analisis_ia"] = {
            "proxima_semana": {"direccion": "Alcista", "confianza": "Insuficiente", "fuentes": ["HISTORICO"], "motivo": "Sin evidencia."},
            "proximo_mes": {"direccion": "Alcista", "confianza": "Insuficiente", "fuentes": ["HISTORICO"], "motivo": "Sin evidencia."},
        }
        campos = {campo.name: campo.value for campo in crear_embed(informe).fields}
        self.assertIn("Sin prevision fiable", campos["ANALISIS"])
        self.assertIn("mixta o incierta", campos["CONCLUSION"])

    def test_conclusion_muestra_riesgo_principal_solo_con_evidencia_y_enlace(self):
        informe = self.informe_sintetico()
        informe["analisis_ia"] = {"riesgo_principal": "Un repunte inesperado de los tipos podria debilitar las bolsas.", "fuentes": ["HISTORICO"]}
        campos = {campo.name: campo.value for campo in crear_embed(informe).fields}
        self.assertIn("repunte inesperado de los tipos", campos["ANALISIS"])
        self.assertIn("Conviene vigilar", campos["CONCLUSION"])
        self.assertIn("FT Markets", campos["FUENTES Y ACTUALIZACION"])

    def test_informa_historial_atrasado_e_identidad_parcial_de_la_serie(self):
        informe = self.informe_sintetico()
        informe["tendencias"] = {"ticker": "IWDA.AS", "rentabilidades": {"semanal": {"variacion": 80.0}}}
        cuerpo = " ".join(campo.name + " " + campo.value for campo in crear_embed(informe).fields)
        self.assertNotIn("80,00 %", cuerpo)
        self.assertNotIn("Identidad de la serie", cuerpo)
        self.assertIn("Sin prevision fiable", cuerpo)

    def test_fuentes_largas_se_mantienen_en_los_limites_de_discord(self):
        informe = self.informe_sintetico()
        for numero in range(1, 5):
            informe["evidencias"].append({
                "id": f"NOTICIA_{numero}", "titulo": f"Titular sintetico {numero} @everyone " + "grafico " * 100,
                "fecha": "2024-06-10T09:00:00+00:00", "fuente": "Agencia de prueba",
                "enlace": f"https://example.com/{numero}/" + "a" * 290,
                "uso_evidencia": "Actualidad financiera", "categoria_fuente": "Publicacion institucional",
                "relevancia": "Alta",
            })
        embed = crear_embed(informe)
        cuerpo = "".join(campo.name + campo.value for campo in embed.fields)
        visibles = cuerpo + embed.title + embed.description + embed.footer.text
        self.assertNotIn("@everyone", cuerpo)
        self.assertLessEqual(len(visibles.encode("utf-16-le")) // 2, 6000)
        self.assertTrue(all(len(campo.value.encode("utf-16-le")) // 2 <= 1024 for campo in embed.fields))
        self.assertEqual(len(dividir_embed(embed)), 1)

    def test_nav_variacion_semanal_y_mensual_solo_comparables_del_fondo(self):
        informe = {"fecha_generacion": "2026-12-14T12:00:00+01:00", "fidelity": {
            "ultimo_valor": 14.03, "divisa": "EUR", "isin_esperado": "IE00BYX5NX33",
            "identificador_contrastado": True, "confirmacion_emisor": False,
            "fecha_referencia": "2026-12-11", "fuente": "https://example.com/fidelity",
            "variacion_semanal": -2.66, "variacion_semanal_fecha_base": "2026-12-04",
            "variacion_semanal_fecha_final": "2026-12-11",
            "variacion_mensual": 1.25, "variacion_mensual_fecha_base": "2026-11-13",
            "variacion_mensual_fecha_final": "2026-12-11",
        }}
        campos = {campo.name: campo.value for campo in crear_embed(informe).fields}
        nav = next(valor for nombre, valor in campos.items() if nombre.startswith("VALOR ACTUAL"))
        self.assertIn("-2,66 % (04/12/2026 a 11/12/2026)", nav)
        self.assertIn("+1,25 % (13/11/2026 a 11/12/2026)", nav)
        for proveedor in ("FT Markets", "Yahoo Finance"):
            informe["fidelity"]["proveedor"] = proveedor
            self.assertIn(f"[{proveedor} - Fidelity](https://example.com/fidelity)", crear_embed(informe).fields[-1].value)
        informe["fidelity"]["isin_esperado"] = "IE00B4L5Y983"
        nav = next(campo.value for campo in crear_embed(informe).fields if campo.name.startswith("VALOR ACTUAL"))
        self.assertIn("NAV EUR no disponible", nav)
        self.assertNotIn("14,0300", nav)

    def test_noticia_visible_exige_impacto_explicito_y_muestra_fuente_y_fecha(self):
        informe = self.informe_sintetico()
        noticia = {
            "id": "NOTICIA_1", "titulo": "El banco central mantiene tipos altos",
            "fecha": "2024-06-10T08:00:00+00:00", "enlace": "https://example.com/noticia",
            "fuente": "Banco de prueba", "categoria_fuente": "Publicacion institucional",
            "uso_evidencia": "Actualidad financiera", "relevancia": "Alta",
        }
        informe["evidencias"].append(noticia)
        informe["analisis_ia"] = {"claves_mercado": [{
            "titulo": "El coste de financiacion puede seguir elevado", "impacto": "Negativo",
            "explicacion": "Podria mantener mas caros los prestamos para hogares y empresas.",
            "fuentes": ["NOTICIA_1"],
        }]}
        noticias = next(campo.value for campo in crear_embed(informe).fields if campo.name == "NOTICIAS IMPORTANTES")
        self.assertIn("El coste de financiacion", noticias)
        self.assertIn("Por que importa", noticias)
        self.assertIn("Banco de prueba", noticias)
        self.assertIn("10/06/2024", noticias)
        self.assertNotIn("NOTICIA_1", noticias)
        self.assertIn("Banco de prueba](https://example.com/noticia)", noticias)
