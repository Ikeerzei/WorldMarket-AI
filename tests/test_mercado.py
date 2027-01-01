import importlib
import json
import math
import random
import tempfile
import traceback
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import aiohttp
import pandas as pd

from services import calendar_data, market_data
from services import fidelity_nav
from database import storage
from ui.report_embed import crear_informe_mercado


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

    def consultar_nav(self, filas, *, fondo=None, corte=CORTE_ABIERTO):
        """Simula las dos respuestas de EODHD: el buscador y el historico."""
        ficha = {
            "Code": "IE00BYX5NX33", "Exchange": "EUFUND", "ISIN": "IE00BYX5NX33", "Type": "FUND",
            "Name": "Fidelity MSCI World Index P EUR ACC", "Currency": "EUR", **(fondo or {}),
        }
        precios = [{"date": fecha, "close": precio, "adjusted_close": 1.0} for fecha, precio in filas]
        urls = []

        def descargar(url):
            urls.append(url)
            return json.dumps([ficha] if "/search/" in url else precios).encode()

        with (
            patch.dict("os.environ", EODHD_API_KEY="clave-de-prueba"),
            patch.object(market_data, "descargar_pagina", side_effect=descargar),
        ):
            return market_data.obtener_fidelity(corte=corte), urls

    def test_fondo_obtiene_nav_e_historico_de_eodhd(self):
        dato, urls = self.consultar_nav([("2024-06-07", 100.0), ("2024-06-10", 102.0)])

        self.assertEqual(dato["ultimo_valor"], 102.0)
        self.assertEqual(dato["fecha_referencia"], "2024-06-10")
        self.assertAlmostEqual(dato["variacion"], 2.0)
        self.assertEqual(dato["proveedor"], "EODHD")
        self.assertEqual(len(dato["historial_nav"]), 2)
        self.assertTrue(dato["identidad_confirmada"])
        self.assertIn("/eod/IE00BYX5NX33.EUFUND?from=2024-04-26&to=2024-06-10&fmt=json", urls[1])
        self.assertNotIn("clave-de-prueba", json.dumps(dato, default=str))

    def test_fondo_rechaza_otra_identidad_clase_o_divisa(self):
        for fondo, motivo in (
            ({"ISIN": "IE00BYX5P602"}, "ISIN"),
            ({"ISIN": None}, "ISIN"),
            ({"Exchange": "US"}, "ISIN"),
            ({"Name": "Fidelity MSCI World Index Fund USD P Acc"}, "clase"),
            ({"Name": "Fidelity MSCI World Index Fund P EUR Acc (Hedged)"}, "clase"),
            ({"Name": None}, "clase"),
            ({"Currency": "USD"}, "euros"),
            ({"Currency": None}, "euros"),
        ):
            with self.subTest(fondo=fondo), self.assertRaisesRegex(ValueError, motivo):
                self.consultar_nav([("2024-06-10", 102.0)], fondo=fondo)

    def test_fondo_ignora_filas_incorrectas_y_posteriores_al_corte(self):
        dato, _ = self.consultar_nav([
            ("2024-06-07", 100.0), ("2024-06-10", 0), ("2024-06-09", None), ("sin fecha", 90.0), ("2024-06-11", 300.0),
        ])
        self.assertEqual(dato["fecha_referencia"], "2024-06-07")
        self.assertEqual(len(dato["historial_nav"]), 1)

    def test_fondo_descarta_un_dia_con_dos_valores_distintos(self):
        for repetidos in ([102.0, 110.0], [102.0, 110.0, 110.0]):
            with self.subTest(repetidos=repetidos):
                dato, _ = self.consultar_nav([("2024-06-07", 100.0), *(("2024-06-10", precio) for precio in repetidos)])
                self.assertEqual(dato["fecha_referencia"], "2024-06-07")
        dato, _ = self.consultar_nav([("2024-06-10", 102.0), ("2024-06-10", 102.0)])
        self.assertEqual(dato["ultimo_valor"], 102.0)

    def test_fondo_rechaza_historico_vacio_o_demasiado_antiguo(self):
        for filas in ([], [("2024-06-01", 100.0)]):
            with self.subTest(filas=filas), self.assertRaises(ValueError):
                self.consultar_nav(filas)

    def test_variacion_extrema_se_marca_para_revision(self):
        dato, _ = self.consultar_nav([("2024-06-07", 100.0), ("2024-06-10", 125.0)])
        self.assertTrue(dato["alerta_anomalia"])
        self.assertEqual(dato["ultimo_valor"], 125.0)

    def test_sin_clave_no_se_consulta_y_se_explica(self):
        for clave in ("", "   "):
            with (
                self.subTest(clave=clave),
                patch.dict("os.environ", EODHD_API_KEY=clave),
                patch.object(market_data, "descargar_pagina") as descargar,
                self.assertRaisesRegex(ValueError, "Falta EODHD_API_KEY"),
            ):
                market_data.obtener_fidelity(corte=CORTE_ABIERTO)
            descargar.assert_not_called()

    def test_los_fallos_de_eodhd_se_explican_sin_mostrar_la_clave(self):
        clave = "clave-muy-secreta"
        rechazo = market_data.DescargaRechazada
        casos = (
            (rechazo("Respuesta HTTP no válida (401)", 401), "no acepta la clave"),
            (rechazo("Respuesta HTTP no válida (402)", 402), "agotado las consultas"),
            (rechazo("Respuesta HTTP no válida (403)", 403), "no incluye este fondo"),
            (rechazo("Respuesta HTTP no válida (500)", 500), r"\(500\)"),
            (OSError(f"https://eodhd.com/?api_token={clave}"), "no responde"),
            (aiohttp.InvalidURL(f"https://eodhd.com/?api_token={clave}"), "no responde"),
            ([b"<html>"], "no es JSON"),
            ([b'{"error": "x"}'], "formato inesperado"),
        )
        for respuesta, motivo in casos:
            with (
                self.subTest(motivo=motivo),
                patch.dict("os.environ", EODHD_API_KEY=clave),
                patch.object(market_data, "descargar_pagina", side_effect=respuesta),
                patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=None),
                self.assertLogs(level="WARNING") as registro,
            ):
                try:
                    fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
                except ValueError as error:
                    # El informe registra la traza completa.
                    traza = "".join(traceback.format_exception(error))
                self.assertRegex(registro.output[0], motivo)
                self.assertNotIn(clave, "".join(registro.output) + traza)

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
    def setUp(self):
        # Cada prueba empieza sin respuestas reutilizables y no deja ninguna a las demás.
        self.enterContext(patch.object(fidelity_nav, "_ultima_consulta", None))

    def test_los_informes_del_dia_reutilizan_la_consulta(self):
        def nav(**cambios):
            return {
                "isin_esperado": market_data.FIDELITY_ISIN, "identificador_contrastado": True, "estado_dato": "actual",
                "fecha_referencia": "2024-06-07", "fecha_consulta": "2024-06-10T08:00:00+02:00", "proveedor": "EODHD",
                "ultimo_valor": 100.0, "divisa": "EUR", "variacion": 1.0, **cambios,
            }

        def consultas(respuesta, *cortes):
            fidelity_nav._ultima_consulta = None
            with tempfile.TemporaryDirectory() as temporal:
                ruta = Path(temporal)
                with (
                    patch.object(storage, "CARPETA_DATOS", ruta),
                    patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
                    patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=nav()),
                    patch.object(fidelity_nav, "consultar_proveedor", side_effect=respuesta) as proveedor,
                ):
                    resultados = [fidelity_nav.obtener_fidelity(corte=instante(corte)) for corte in cortes]
            return proveedor.call_count, resultados

        correcta = lambda corte: nav()
        veces, (primero, segundo) = consultas(correcta, "2024-06-10T06:00:00Z", "2024-06-10T11:59:00Z")
        self.assertEqual(veces, 1)
        self.assertEqual(primero, segundo)
        self.assertEqual(segundo["variacion"], 1.0)
        self.assertEqual(segundo["fecha_consulta"], "2024-06-10T08:00:00+02:00")

        for motivo, respuesta, cortes in (
            ("seis horas", correcta, ("2024-06-10T06:00:00Z", "2024-06-10T12:00:00Z")),
            ("otro dia en Madrid", correcta, ("2024-06-10T21:30:00Z", "2024-06-10T22:30:00Z")),
            ("corte anterior", correcta, ("2024-06-10T08:00:00Z", "2024-06-10T07:00:00Z")),
            ("fallo", TimeoutError, ("2024-06-10T06:00:00Z", "2024-06-10T06:01:00Z")),
            ("anomalia", lambda corte: nav(alerta_anomalia=True), ("2024-06-10T06:00:00Z", "2024-06-10T06:01:00Z")),
        ):
            with self.subTest(motivo=motivo):
                self.assertEqual(consultas(respuesta, *cortes)[0], 2)

    def test_cambiar_el_informe_no_altera_la_consulta_reutilizada(self):
        dato = {"identificador_contrastado": True, "estado_dato": "actual", "historial_nav": [{"ultimo_valor": 1.0}]}
        with patch.object(fidelity_nav, "consultar_proveedor", return_value=dato):
            for _ in range(2):
                leido = fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
                self.assertEqual(leido["historial_nav"], [{"ultimo_valor": 1.0}])
                leido["historial_nav"].clear()

    def test_fallback_conserva_el_ultimo_nav_validado_y_lo_marca_antiguo(self):
        dato = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_identidad": "confirmada",
            "estado_dato": "actual",
            "fecha_referencia": "2024-06-07",
            "fecha_consulta": "2024-06-07T17:00:00+02:00",
            "proveedor": "EODHD",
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
        self.assertEqual(recuperado["proveedor"], "EODHD")
        tarjeta = crear_informe_mercado({"fidelity": recuperado})[0]
        self.assertIn("123,45 €", tarjeta.description)
        self.assertIn("Este valor es de hace 3 días", tarjeta.description)
        self.assertEqual(len(tarjeta.fields), 0)

    def test_nav_corregido_del_mismo_dia_actualiza_la_cache(self):
        dato = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_dato": "actual",
            "fecha_referencia": "2024-06-07",
            "fecha_consulta": "2024-06-07T17:00:00+02:00",
            "proveedor": "EODHD",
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
            "proveedor": "EODHD",
            "alerta_anomalia": True,
            "ultimo_valor": 999.0,
            "fuente": "https://eodhd.com/financial-summary/IE00BYX5NX33.EUFUND",
        }
        with (
            patch.object(fidelity_nav, "consultar_proveedor", return_value=dato),
            patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=None),
        ):
            resultado = fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
        self.assertEqual(resultado["estado_dato"], "anomalia_bloqueada")
        self.assertNotIn("ultimo_valor", resultado)
        self.assertEqual(resultado["proveedor"], "EODHD")
        tarjeta = crear_informe_mercado({"fidelity": resultado})[0]
        self.assertIn("Valor no disponible", tarjeta.description)
        self.assertIn("variación anómala", tarjeta.description)
        self.assertNotIn("999", tarjeta.description)

    def test_nav_anomalo_con_cache_explica_el_bloqueo_del_dato_reciente(self):
        ultimo_validado = {
            "isin_esperado": market_data.FIDELITY_ISIN,
            "identificador_contrastado": True,
            "estado_identidad": "confirmada",
            "estado_dato": "actual",
            "fecha_referencia": "2024-06-07",
            "fecha_consulta": "2024-06-07T17:00:00+02:00",
            "proveedor": "EODHD",
            "ultimo_valor": 123.45,
            "divisa": "EUR",
            "confirmacion_emisor": False,
            "retraso_proveedor": "desconocido",
            "fuente": "https://eodhd.com/financial-summary/IE00BYX5NX33.EUFUND",
        }
        anomalo = {"alerta_anomalia": True, "ultimo_valor": 999.0}
        with (
            patch.object(fidelity_nav, "consultar_proveedor", return_value=anomalo),
            patch.object(fidelity_nav, "obtener_ultimo_fidelity_nav", return_value=ultimo_validado),
        ):
            resultado = fidelity_nav.obtener_fidelity(corte=instante("2024-06-10T12:00:00Z"))
        descripcion = crear_informe_mercado({"fidelity": resultado})[0].description
        self.assertIn("123,45 €", descripcion)
        self.assertIn("descartado el último dato recibido por una variación anómala", descripcion)
        self.assertNotIn("999", descripcion)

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
                "proveedor": "EODHD",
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
            "fuente": "https://eodhd.com/financial-summary/IE00BYX5NX33.EUFUND",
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
            "proveedor": "EODHD",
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
            "proveedor": "EODHD",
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

    def test_un_proveedor_atrasado_no_sustituye_un_nav_guardado_mas_reciente(self):
        def nav(fecha, valor, proveedor):
            return {
                "isin_esperado": market_data.FIDELITY_ISIN, "identificador_contrastado": True, "estado_dato": "actual",
                "fecha_referencia": fecha, "fecha_consulta": f"{fecha}T20:00:00+02:00", "proveedor": proveedor,
                "ultimo_valor": valor, "divisa": "EUR", "variacion": 1.0,
            }

        for fecha_guardada, esperado, estado in (
            ("2024-06-07", 105.0, "cache_antigua"),
            ("2024-06-05", 101.0, "actual"),
            ("2024-06-20", 101.0, "actual"),  # Posterior al corte: no se puede usar.
        ):
            with self.subTest(fecha_guardada=fecha_guardada), tempfile.TemporaryDirectory() as temporal:
                ruta = Path(temporal)
                with (
                    patch.object(storage, "CARPETA_DATOS", ruta),
                    patch.object(storage, "RUTA_DB", ruta / "prueba.db"),
                    patch.object(fidelity_nav, "consultar_proveedor", return_value=nav("2024-06-06", 101.0, "EODHD")),
                ):
                    storage.guardar_fidelity_nav(nav(fecha_guardada, 105.0, "Otro proveedor"))
                    resultado = fidelity_nav.obtener_fidelity(corte=CORTE_ABIERTO)
                self.assertEqual(resultado["ultimo_valor"], esperado)
                self.assertEqual(resultado["estado_dato"], estado)

    def test_solo_compara_precios_del_mismo_proveedor(self):
        def nav(fecha, valor, proveedor, consulta):
            return {
                "isin_esperado": market_data.FIDELITY_ISIN, "identificador_contrastado": True, "estado_dato": "actual",
                "fecha_referencia": fecha, "fecha_consulta": f"{consulta}T10:00:00+01:00", "proveedor": proveedor,
                "ultimo_valor": valor, "divisa": "EUR",
            }

        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal)
            with patch.object(storage, "CARPETA_DATOS", ruta), patch.object(storage, "RUTA_DB", ruta / "prueba.db"):
                storage.guardar_fidelity_nav(nav("2026-12-01", 14.483, "Otro proveedor", "2026-12-02"))
                actual = {
                    **nav("2026-12-29", 14.77, "EODHD", "2026-12-30"),
                    "historial_nav": [nav("2026-12-01", 14.48, "EODHD", "2026-12-30")],
                }
                with patch.object(fidelity_nav, "consultar_proveedor", return_value=actual):
                    resultado = fidelity_nav.obtener_fidelity(corte=instante("2026-12-30T12:00:00Z"))

        self.assertAlmostEqual(resultado["variacion_mensual"], (14.77 / 14.48 - 1) * 100)


class PruebasInformeMercado(TestCase):
    @classmethod
    def setUpClass(cls):
        entorno = {"OLLAMA_URL": "http://127.0.0.1:1", "OLLAMA_MODEL": "modelo-de-prueba"}
        with patch.dict("os.environ", entorno), patch("dotenv.load_dotenv", return_value=False):
            cls.informes = importlib.import_module("services.report_service")

    def generar(self, *, falla_ollama=False, incluir_oportunidades=False, activo=None, historial=None):
        corte = instante("2024-06-10T15:25:00Z")
        generacion = instante("2024-06-10T15:40:00Z")
        calendario = calendario_xams("2024-06-10", abierto=True)
        reloj = corte
        leido = []
        pasos = []
        calendario_economico = {"eventos": [{
            "nombre": "Inflación", "fecha": "2024-06-12T12:30:00+00:00", "impacto": "Alto", "categoria": "Inflacion",
            "organismo": "BLS", "fuente": "https://example.com/agenda",
        }]}

        def simular_calendario(ahora=None):
            pasos.append("calendario")
            self.assertEqual(ahora, corte)
            return calendario

        def simular_ollama(publicaciones, hechos=None):
            nonlocal reloj
            pasos.append("Ollama")
            leido.append((publicaciones, hechos))
            reloj = generacion
            if falla_ollama:
                raise RuntimeError("Ollama ficticio no disponible")
            return {"noticias": [], "resumen": "La bolsa mundial apenas cambia.", "a_favor": None, "en_contra": None, "descartes": []}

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
                    "proveedor": "EODHD",
                    "fuente": "https://eodhd.com/financial-summary/IE00BYX5NX33.EUFUND",
                    "variacion": None,
                    "variacion_semanal": None,
                    "variacion_mensual": None,
                    "confirmacion_emisor": False,
                    "alerta_anomalia": False,
                    "tipo_dato": "NAV diario de Fidelity consultado en EODHD",
                }
            ))
            contextos.enter_context(patch.object(self.informes, "obtener_historial_msci", return_value=historial))
            for nombre in ("obtener_impacto_empresas", "contrastar_noticias",
                           "guardar_historial", "guardar_noticias"):
                contextos.enter_context(patch.object(self.informes, nombre, return_value=None))
            contextos.enter_context(patch.object(
                self.informes, "obtener_calendario_economico", return_value=calendario_economico
            ))
            calcular_calendario = contextos.enter_context(patch.object(
                self.informes, "obtener_calendario_msci", side_effect=simular_calendario
            ))
            contextos.enter_context(patch.object(self.informes, "analizar_mercado", side_effect=simular_ollama))
            contextos.enter_context(patch.object(
                self.informes, "valorar_activo",
                side_effect=lambda destacado, fundamentales, evidencias: simular_ollama(evidencias, (destacado, fundamentales)),
            ))
            guardar = contextos.enter_context(patch.object(self.informes, "guardar_informe", return_value=1))
            oportunidades = contextos.enter_context(patch.object(
                self.informes, "buscar_oportunidades_con_fundamentales", return_value={
                    "destacado": activo, "activos_analizados": 13, "activos_totales": 13,
                    "fundamentales_destacado": {"metricas": {"per_actual": 30}},
                }
            ))
            informe = self.informes.generar_informe(incluir_oportunidades=incluir_oportunidades)

        calcular_calendario.assert_called_once()
        sin_ia = incluir_oportunidades and activo is None
        self.assertEqual(pasos, ["calendario"] if sin_ia else ["calendario", "Ollama"])
        if incluir_oportunidades:
            oportunidades.assert_called_once_with()
        else:
            oportunidades.assert_not_called()
        guardar.assert_called_once_with("intact" if incluir_oportunidades else "act", informe)
        self.assertEqual(instante(informe["corte"]), corte)
        self.assertEqual(instante(informe["fecha_generacion"]), corte if sin_ia else generacion)
        self.assertTrue(informe["calendario"]["abierto"])
        return informe, leido

    def test_el_informe_conserva_el_corte_y_sobrevive_a_un_fallo_de_la_ia(self):
        for falla in (False, True):
            with self.subTest(falla_ollama=falla):
                informe, leido = self.generar(falla_ollama=falla)
                self.assertEqual(informe["mercado"]["ultimo_valor"], 103.0)
                self.assertEqual(informe["mercado"]["clase_observacion"], "intradia")
                self.assertEqual(leido, [([], {"AGENDA": "Próximas citas económicas: Inflación."})])
                tarjetas = crear_informe_mercado(informe)
                self.assertIn("122,00 €", tarjetas[0].description)
                if falla:
                    self.assertIsNone(informe["analisis_ia"])
                    self.assertEqual(informe["errores"], [{"servicio": "Inteligencia artificial", "error": "RuntimeError"}])
                    self.assertIn("no está disponible", tarjetas[1].description)
                else:
                    self.assertEqual(tarjetas[1].description, "La bolsa mundial apenas cambia.")

    def test_el_informe_incluye_el_movimiento_normal_de_la_bolsa(self):
        sesiones = [
            sesion.date().isoformat()
            for sesion in calendar_data.sesiones_xams(calendar_data.cargar_calendario("XAMS"), "2010-01-04", "2024-06-07")
        ]
        ausente = sesiones[2000]
        azar = random.Random(1)
        precios = [100.0]
        for i in range(1, len(sesiones)):
            precios.append(precios[-1] * math.exp(azar.gauss(0, 0.004 if (i // 120) % 2 else 0.016)))
        filas = [(fecha, precio) for fecha, precio in zip(sesiones, precios) if fecha != ausente]
        historial = {
            "ticker": "IWDA.AS", "divisa": "EUR", "ajustado": True, "corte": "2024-06-10T15:25:00+00:00",
            "fechas": [fecha for fecha, _ in filas], "precios": [precio for _, precio in filas],
            "fecha_inicio": "04/01/2010", "fecha": "07/06/2024", "sesiones_disponibles": len(filas),
            "fuente": "https://example.com/iwda",
        }
        informe, _ = self.generar(historial=historial)
        self.assertEqual(informe["errores"], [])
        self.assertEqual(informe["movimiento_normal"]["sesiones_ausentes"], 1)
        self.assertEqual(informe["movimiento_normal"]["plazos"]["semana"]["estado"], "publicable")
        campos = {campo.name: campo.value for campo in crear_informe_mercado(informe)[0].fields}
        self.assertIn("Próxima semana · entre", campos["📏 Movimiento normal de la bolsa"])
        self.assertIn("Desde el cierre del 07/06", campos["📏 Movimiento normal de la bolsa"])
        self.assertIn("Último año", campos["🌍 Bolsa mundial"])
        self.assertIsNone(self.generar(historial=historial, incluir_oportunidades=True)[0]["movimiento_normal"])

    def test_el_radar_solo_consulta_la_ia_si_hay_un_activo(self):
        informe, leido = self.generar(incluir_oportunidades=True)
        self.assertEqual((informe["analisis_ia"], leido), (None, []))
        self.assertEqual(informe["errores"], [])
        json.dumps(informe, allow_nan=False)

        informe, leido = self.generar(incluir_oportunidades=True, activo={"nombre": "Visa", "simbolo": "V"})
        self.assertIsNotNone(informe["analisis_ia"])
        self.assertIn("RADAR", [evidencia["id"] for evidencia in leido[0][0]])
        self.assertEqual(leido[0][1], ({"nombre": "Visa", "simbolo": "V"}, {"metricas": {"per_actual": 30}}))
