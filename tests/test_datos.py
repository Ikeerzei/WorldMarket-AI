"""Datos de los proveedores: que se leen bien, que se comprueban y qué pasa cuando fallan."""

import json
import traceback
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch

from analysis.plazos import fecha_inicial, hace, variaciones
from database import respuestas, storage
from services import cambio_euro, eodhd, ishares
from services.calendar_data import AMSTERDAM, LONDRES, NUEVA_YORK, cargar_calendario, sesiones, ultima_sesion_cerrada
from services.descarga_segura import DescargaRechazada
from services.fidelity_nav import fidelity_guardado, obtener_fidelity
from services.market_data import obtener_historial_msci
from tests.proveedores import AHORA, AYER, CLAVE, PruebaConProveedores, excel


def instante(texto):
    return datetime.fromisoformat(texto).replace(tzinfo=timezone.utc)


class PruebasRespuestas(PruebaConProveedores):
    """La memoria de la última respuesta buena de cada proveedor."""

    def pedir(self, resultado, *, esperada="2026-12-30", ahora=AHORA):
        """Consulta un proveedor ficticio que entrega `resultado`, o falla si es una excepción."""
        def consultar():
            self.llamadas += 1
            if isinstance(resultado, Exception):
                raise resultado
            return {"dia": resultado}
        datos, _ = respuestas.con_respaldo("prueba", consultar, fecha=lambda d: d["dia"], esperada=esperada, ahora=ahora)
        return datos["dia"]

    def setUp(self):
        super().setUp()
        self.llamadas = 0

    def test_no_repite_la_consulta_si_ya_tiene_el_dato_esperado(self):
        self.pedir("2026-12-30")
        self.assertEqual(self.pedir("2026-12-31", ahora=AHORA + timedelta(hours=9)), "2026-12-30")
        self.assertEqual(self.llamadas, 1)
        self.assertEqual(self.pedir("2026-12-31", esperada="2026-12-31", ahora=AHORA + timedelta(hours=9)), "2026-12-31")

    def test_si_el_dato_aun_no_ha_salido_vuelve_a_preguntar_a_las_tres_horas(self):
        self.pedir("2026-12-29")
        for minutos, esperado in ((179, "2026-12-29"), (180, "2026-12-30")):
            self.assertEqual(self.pedir("2026-12-30", ahora=AHORA + timedelta(minutes=minutos)), esperado)
        self.assertEqual(self.llamadas, 2)

    def test_un_fallo_conserva_lo_anterior_y_se_reintenta_pronto(self):
        self.pedir("2026-12-29", ahora=AHORA - timedelta(days=1))
        with self.assertLogs("database.respuestas", "WARNING") as registro:
            self.assertEqual(self.pedir(ValueError("motivo propio")), "2026-12-29")
            self.assertEqual(self.pedir(ValueError("x"), ahora=AHORA + timedelta(minutes=14)), "2026-12-29")
            self.assertEqual(self.pedir(TypeError("texto externo"), ahora=AHORA + timedelta(minutes=15)), "2026-12-29")
        self.assertEqual(self.llamadas, 3)
        self.assertIn("motivo propio", registro.output[0])
        self.assertNotIn("texto externo", registro.output[1])
        self.assertEqual(self.pedir("2026-12-30", ahora=AHORA + timedelta(minutes=30)), "2026-12-30")

    def test_unos_datos_mas_viejos_no_sustituyen_a_los_guardados(self):
        self.pedir("2026-12-29")
        with self.assertLogs("database.respuestas", "WARNING"):
            self.assertEqual(self.pedir("2026-12-28", ahora=AHORA + timedelta(hours=4)), "2026-12-29")
            # Ha respondido: volver a preguntar enseguida solo gastaría consultas.
            self.assertEqual(self.pedir("2026-12-30", ahora=AHORA + timedelta(hours=6)), "2026-12-29")
        self.assertEqual(self.llamadas, 2)
        self.assertEqual(respuestas.ultima_respuesta("prueba"), ({"dia": "2026-12-29"}, AHORA))

    def test_sin_nada_guardado_el_fallo_se_comunica(self):
        with self.assertRaisesRegex(ValueError, "motivo propio"):
            self.pedir(ValueError("motivo propio"))
        self.assertIsNone(respuestas.ultima_respuesta("prueba"))

    def test_una_respuesta_inservible_espera_lo_normal_haya_o_no_datos_guardados(self):
        vacia = respuestas.RespuestaInservible("sin datos")
        for guardado in (None, "2026-12-29"):
            with self.subTest(guardado=guardado):
                self.olvidar()
                self.llamadas = 0
                if guardado:
                    self.pedir(guardado, ahora=AHORA - timedelta(hours=4))
                for minutos in (0, 16, 179):
                    momento = AHORA + timedelta(minutes=minutos)
                    if guardado:
                        with self.assertLogs("database.respuestas") if not minutos else nullcontext():
                            self.assertEqual(self.pedir(vacia, ahora=momento), guardado)
                    else:
                        with self.assertRaisesRegex(ValueError, "sin datos" if not minutos else "Se repetirá desde el 31/12 a las 15:00"):
                            self.pedir(vacia, ahora=momento)
                        self.assertIsNone(respuestas.ultima_respuesta("prueba"))
                self.assertEqual(self.llamadas, 2 if guardado else 1)
                self.assertEqual(self.pedir("2026-12-30", ahora=AHORA + timedelta(hours=3)), "2026-12-30")

    def test_un_reloj_que_estuvo_adelantado_no_bloquea_las_consultas(self):
        self.pedir("2026-12-29", ahora=AHORA + timedelta(days=400))
        self.assertEqual(self.pedir("2026-12-30"), "2026-12-30")

    def test_una_base_de_datos_estropeada_no_impide_usar_el_dato(self):
        storage.RUTA_DB.write_bytes(b"esto no es una base de datos" * 50)
        with self.assertLogs("database.respuestas", "WARNING"):
            self.assertEqual(self.pedir("2026-12-30"), "2026-12-30")


class PruebasEodhd(PruebaConProveedores):
    def test_los_fallos_se_explican_sin_mostrar_la_clave(self):
        for estado, motivo in ((401, "no acepta la clave"), (402, "agotado"), (403, "no incluye"), (404, "no encuentra"), (500, "no responde")):
            with self.subTest(estado=estado), patch.object(
                eodhd, "descargar_pagina", side_effect=DescargaRechazada(f"Respuesta HTTP no válida ({estado})", estado),
            ):
                with self.assertRaisesRegex(ValueError, motivo) as fallo:
                    eodhd.consultar("eod/V.US")
                completo = "".join(traceback.format_exception(fallo.exception))
                self.assertNotIn(CLAVE, completo)
        for contenido in (b"<html>", b'{"error": "x"}'):
            with patch.object(eodhd, "descargar_pagina", return_value=contenido), self.assertRaises(ValueError):
                eodhd.consultar("eod/V.US")

    def test_sin_clave_no_consulta_y_explica_donde_ponerla(self):
        with patch.dict("os.environ", EODHD_API_KEY=" "), self.assertRaisesRegex(ValueError, "EODHD_API_KEY en el archivo .env"):
            eodhd.consultar("eod/V.US")
        self.assertEqual(self.red.consultas, [])

    def test_ignora_filas_incorrectas_avisos_y_dias_con_dos_valores(self):
        def fila(dia, cierre, ajustado=None):
            return {"date": dia, "close": cierre, "adjusted_close": ajustado or cierre}
        filas = [
            fila("2026-12-28", 102), fila("2026-12-21", 100), fila("2026-12-22", 101), fila("2026-12-22", 101),
            fila("2026-12-23", 101), fila("2026-12-23", 105), fila("2026-12-23", 101),
            fila("2026-12-24", 0), fila("2026-12-24", True), fila("2026-12-24", "100"), fila("2026-12-24", float("nan")),
            {"warning": "El plan gratuito solo incluye un año"}, {"date": "ayer", "close": 1, "adjusted_close": 1},
            fila("2026-12-31", 103),
        ]
        self.assertEqual(eodhd.leer_precios(filas, hasta="2026-12-30"), [
            ["2026-12-21", 100.0, 100.0], ["2026-12-22", 101.0, 101.0], ["2026-12-28", 102.0, 102.0],
        ])

    def test_solo_usa_sesiones_terminadas(self):
        self.red.cierres["V"]["2026-12-31"] = (150.0, 150.0)
        for hora, ultima in ((20, AYER), (21, "2026-12-31")):  # Nueva York cierra a las 21:00 UTC.
            with self.subTest(hora=hora):
                storage.RUTA_DB.unlink(missing_ok=True)
                self.assertEqual(max(eodhd.obtener_cierres("V", AHORA.replace(hour=hora))), ultima)

    def test_cada_empresa_gasta_como_mucho_una_consulta_al_dia(self):
        # El cierre del 31 se espera desde las 23:00 (UTC), dos horas después del final de la sesión.
        for momento, total in (
            ("2026-12-31T00:10", 1), ("2026-12-31T20:00", 1), ("2026-12-31T23:30", 1), ("2027-01-01T00:00", 2),
            ("2027-01-01T23:59", 2), ("2027-01-02T00:00", 3),
        ):
            with self.subTest(momento=momento):
                eodhd.obtener_cierres("V", instante(momento))
                self.assertEqual(self.red.contar("eodhd"), total)
        self.red.cierres["V"]["2026-12-31"] = (101.0, 101.0)
        for momento in ("2027-01-03T10:00", "2027-01-04T22:59"):  # Con el dato esperado no pregunta más.
            self.assertEqual(max(eodhd.obtener_cierres("V", instante(momento))), "2026-12-31")
        self.assertEqual(self.red.contar("eodhd"), 4)


class PruebasBCE(PruebaConProveedores):
    def test_lee_el_cambio_y_usa_el_ultimo_en_los_festivos(self):
        for festivo in ("2026-12-25", "2026-04-03", "2026-04-06"):
            del self.red.cambio[festivo]
        self.red.cambio |= {"2026-12-24": 1.20, "2026-04-02": 1.10}
        cambios = cambio_euro.obtener_cambios(AHORA)
        self.assertEqual((cambios["2026-12-24"], max(cambios)), (1.20, AYER))
        # Después del último publicado podría ser un festivo o un retraso: no se usa.
        dias = ("2026-04-06", "2026-12-25", "2026-12-27", "2026-12-30", "2026-12-31", "2009-08-31")
        self.assertEqual(cambio_euro.cambios_para(dias, cambios), {
            "2026-04-06": 1.10, "2026-12-25": 1.20, "2026-12-27": 1.20, "2026-12-30": 1.25,
        })

    def test_rechaza_otra_divisa_cambios_imposibles_y_un_historico_a_medias(self):
        correcto = self.red.descargar(cambio_euro.URL).decode()
        for contenido, motivo in (
            (correcto.replace(",USD,EUR,", ",GBP,EUR,"), "otra divisa"), (correcto.replace(",1.25", ",125"), "imposible"),
            ("\n".join(correcto.splitlines()[:200]), "completo"), ("<html></html>", "completo"),
        ):
            with self.subTest(motivo=motivo), patch.object(cambio_euro, "descargar_pagina", return_value=contenido.encode()):
                with self.assertRaisesRegex(ValueError, motivo):
                    cambio_euro.obtener_cambios(AHORA)

    def test_espera_el_cambio_del_dia_a_partir_de_las_cinco(self):
        for momento, esperado in (
            ("2026-12-31T15:59", "2026-12-30"), ("2026-12-31T16:00", "2026-12-31"),  # Las 17:00 en Fráncfort.
            ("2027-01-03T20:00", "2027-01-01"), ("2027-01-04T10:00", "2027-01-01"),
        ):
            self.assertEqual(cambio_euro._ultimo_laborable(instante(momento)), esperado)


class PruebasIShares(PruebaConProveedores):
    def test_lee_los_valores_y_las_posiciones(self):
        self.red.iwda["2026-12-30"] = 101.5
        fondo = ishares.obtener_fondo(AHORA)
        self.assertEqual(list(fondo["valores"])[0], "2009-09-25")
        self.assertEqual((max(fondo["valores"]), fondo["valores"][AYER]), (AYER, 101.5))
        self.assertEqual((fondo["fecha_posiciones"], fondo["total_posiciones"]), (AYER, 712))
        self.assertEqual(fondo["posiciones"][0], {"ticker": "AAPL", "nombre": "APPLE INC", "peso": 5.72, "precio_usd": 100.0})
        self.assertEqual(len(fondo["posiciones"]), ishares.POSICIONES_GUARDADAS)

    def test_respeta_las_celdas_que_se_saltan_columnas(self):
        hoja = excel({"H": [["a", "b"]]}).replace(b"<ss:Cell><ss:Data ss:Type=\"String\">b", b"<ss:Cell ss:Index=\"4\"><ss:Data>b")
        self.assertEqual(ishares._hojas(hoja), {"H": [["a", "", "", "b"]]})
        for indice in (b"1", b"100000"):
            with self.subTest(indice=indice), self.assertRaisesRegex(ValueError, "mal formada"):
                ishares._hojas(hoja.replace(b'ss:Index="4"', b'ss:Index="' + indice + b'"'))

    def test_rechaza_un_documento_que_no_es_el_de_iwda_o_esta_a_medias(self):
        casos = (
            ("ISIN", lambda red: red.ficha_iwda.update(ISIN="IE00B3RBWM25")),
            ("moneda", lambda red: red.ficha_iwda.update({"Share Class Currency": "EUR"})),
            ("histórico completo", lambda red: setattr(red, "iwda", dict(list(red.iwda.items())[:3000]))),
            ("imposible", lambda red: red.iwda.update({"2026-12-29": 125.0})),
            ("valores incorrectos", lambda red: red.iwda.update({"2026-12-29": -1.0})),
            ("composición incompleta", lambda red: red.pesos.update(AAPL=60.0)),
            ("irreconocible", lambda red: setattr(red, "_posicion", lambda *_, **__: {"Otra": ""})),
        )
        for motivo, estropear in casos:
            with self.subTest(motivo=motivo):
                self.setUp()
                estropear(self.red)
                with self.assertRaisesRegex(ValueError, motivo):
                    ishares.obtener_fondo(AHORA)
        for contenido in (b"<html>", b"", b'<!DOCTYPE x [<!ENTITY a "b">]><x/>'):
            with patch.object(ishares, "descargar_pagina", return_value=contenido), self.assertRaises(ValueError):
                ishares.obtener_fondo(AHORA)

    def test_una_caida_de_ishares_deja_el_ultimo_documento_bueno(self):
        ishares.obtener_fondo(AHORA)
        self.red.fallan.add("ishares")
        with self.assertLogs("database.respuestas", "WARNING"):
            self.assertEqual(max(ishares.obtener_fondo(AHORA + timedelta(days=5))["valores"]), AYER)


class PruebasBolsaMundial(PruebaConProveedores):
    def test_pasa_a_euros_cada_valor_con_el_cambio_de_su_dia(self):
        self.red.iwda |= {"2026-12-23": 100.0, "2026-12-30": 110.0}
        self.red.cambio |= {"2026-12-23": 1.25, "2026-12-30": 1.10}
        historial = obtener_historial_msci(AHORA)
        euros = dict(zip(historial["fechas"], historial["precios"]))
        self.assertAlmostEqual(euros["2026-12-23"], 80.0)
        self.assertAlmostEqual(euros["2026-12-30"], 100.0)
        self.assertEqual(historial["precios_usd"][-1], 110.0)

    def test_sin_el_cambio_de_un_dia_la_bolsa_llega_solo_hasta_el_anterior(self):
        self.red.cambio = {dia: valor for dia, valor in self.red.cambio.items() if dia <= "2026-12-24"}
        historial = obtener_historial_msci(AHORA)
        self.assertEqual((historial["fechas"][-1], historial["sesiones"][-1]), ("2026-12-24", "2026-12-24"))

    def test_un_hueco_largo_del_cambio_deja_esos_dias_sin_valor(self):
        self.red.cambio = {dia: valor for dia, valor in self.red.cambio.items() if not "2026-12-07" <= dia <= "2026-12-16"}
        fechas = obtener_historial_msci(AHORA)["fechas"]
        self.assertEqual([dia for dia in fechas if "2026-12-04" <= dia <= "2026-12-17"],
                         ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-17"])

    def test_solo_cuentan_los_dias_de_bolsa_de_londres(self):
        # iShares valora también algunos festivos de fin de mes, como el 31/05/2021.
        self.red.iwda = dict(sorted({**self.red.iwda, "2021-05-31": 100.0}.items()))
        del self.red.iwda["2026-12-15"]
        historial = obtener_historial_msci(AHORA)
        self.assertNotIn("2021-05-31", historial["fechas"])
        self.assertEqual(set(historial["sesiones"]) - set(historial["fechas"]), {"2026-12-15"})

    def test_no_usa_valores_posteriores_a_la_consulta(self):
        self.red.iwda["2026-12-31"] = 100.0
        self.assertEqual(obtener_historial_msci(instante("2026-12-30T12:00"))["fechas"][-1], AYER)

    def test_el_valor_de_ayer_puede_no_haber_salido_todavia(self):
        # Londres cerró el 25 y el 28 de diciembre de 2026.
        for momento, esperada in (("2026-12-31T12:00", "2026-12-29"), ("2026-12-29T12:00", "2026-12-23"), ("2027-01-03T12:00", AYER)):
            with self.subTest(momento=momento):
                self.assertEqual(obtener_historial_msci(instante(momento))["sesion_esperada"], esperada)

    def test_exige_zona_horaria(self):
        with self.assertRaisesRegex(ValueError, "zona horaria"):
            obtener_historial_msci(datetime(2026, 12, 31))


class PruebasFondo(PruebaConProveedores):
    """El valor del fondo de Iker: nunca otro fondo, ni un dato dudoso presentado como bueno."""

    def test_valor_actual_y_evolucion(self):
        self.red.nav |= {"2026-11-30": 13.5, "2026-12-23": 14.1, "2026-12-29": 14.4, "2026-12-30": 14.7388}
        fondo = obtener_fidelity(AHORA)
        self.assertEqual(
            (fondo["ultimo_valor"], fondo["fecha_referencia"], fondo["estado_dato"], fondo["isin"], fondo["divisa"]),
            (14.7388, AYER, "actual", "IE00BYX5NX33", "EUR"),
        )
        for plazo, base, anterior in (("diaria", "2026-12-29", 14.4), ("semanal", "2026-12-23", 14.1), ("mensual", "2026-11-30", 13.5)):
            self.assertEqual(fondo["variaciones"][plazo]["fecha_base"], base)
            self.assertAlmostEqual(fondo["variaciones"][plazo]["variacion"], (14.7388 / anterior - 1) * 100)
        self.assertNotIn(CLAVE, json.dumps(fondo))

    def test_rechaza_otra_identidad_clase_o_divisa(self):
        for cambio in (
            {"ISIN": "IE00B4L5Y983"}, {"Currency": "USD"}, {"Name": "Fidelity MSCI World Index Fund P USD Acc"},
            {"Name": "Fidelity MSCI World Index Fund P EUR Acc Hedged"}, {"Code": "OTRO"}, {"Exchange": "US"}, {"Name": None},
        ):
            with self.subTest(cambio=cambio):
                self.setUp()
                self.red.ficha_fondo.update(cambio)
                with self.assertRaisesRegex(ValueError, "EODHD no confirma"), self.assertLogs("services.fidelity_nav"):
                    obtener_fidelity(AHORA)

    def test_si_la_ficha_deja_de_coincidir_el_valor_guardado_pasa_a_antiguo(self):
        obtener_fidelity(AHORA)
        self.red.nav["2027-01-27"] = 14.5
        self.red.ficha_fondo["ISIN"] = "IE00B4L5Y983"
        # La ficha vale un mes: al renovarla se descubre que ya no es el fondo de Iker.
        self.assertEqual(obtener_fidelity(AHORA + timedelta(days=28))["estado_dato"], "actual")
        for dias in (31, 32):
            with self.assertLogs("services.fidelity_nav", "WARNING"):
                fondo = obtener_fidelity(AHORA + timedelta(days=dias))
            self.assertEqual((fondo["estado_dato"], fondo["ultimo_valor"], fondo["fecha_referencia"]), ("antiguo", 14.5, "2027-01-27"))
            self.assertNotIn("variaciones", fondo)
        self.red.ficha_fondo["ISIN"] = "IE00BYX5NX33"
        self.assertEqual(obtener_fidelity(AHORA + timedelta(days=33))["estado_dato"], "actual")

    def test_gasta_pocas_consultas_al_dia(self):
        for hora in (6, 9, 12, 15, 18, 21):
            obtener_fidelity(AHORA.replace(hour=hora))
        self.assertEqual(self.red.contar("eodhd"), 2)  # La ficha, una vez al mes, y el valor.
        for hora in (0, 5, 6, 11, 12, 18, 23):  # El valor del 31 no llega en todo el día siguiente.
            obtener_fidelity(instante("2027-01-01T00:00").replace(hour=hora))
        self.assertLessEqual(self.red.contar("eodhd"), 2 + 4)

    def test_si_el_proveedor_falla_sigue_el_ultimo_valor_hasta_una_semana(self):
        obtener_fidelity(AHORA)
        self.red.fallan.add("eodhd")
        for dias, estado in ((1, "actual"), (6, "actual"), (7, "antiguo"), (30, "antiguo")):
            with self.subTest(dias=dias), self.assertLogs(level="WARNING"):
                fondo = obtener_fidelity(AHORA + timedelta(days=dias))
                self.assertEqual((fondo["estado_dato"], fondo["ultimo_valor"]), (estado, 14.0))
                self.assertEqual(fondo["antiguedad_dias"], dias + 1)
                self.assertEqual("variaciones" in fondo, estado == "actual")

    def test_un_cambio_anomalo_no_se_muestra_hasta_que_se_confirma(self):
        self.red.nav[AYER] = 999.0
        with self.assertLogs("services.fidelity_nav", "WARNING"):
            fondo = obtener_fidelity(AHORA)
        self.assertEqual(
            (fondo["ultimo_valor"], fondo["fecha_referencia"], fondo["salto_descartado"], fondo["estado_dato"]),
            (14.0, "2026-12-29", True, "antiguo"),
        )
        # Un error pasado del proveedor, ya corregido, no afecta al valor de hoy.
        self.setUp()
        self.red.nav |= {"2026-12-10": 140.0, "2026-12-11": 140.0, AYER: 14.2}
        fondo = obtener_fidelity(AHORA)
        self.assertEqual((fondo["ultimo_valor"], fondo["salto_descartado"], fondo["estado_dato"]), (14.2, False, "actual"))
        self.assertAlmostEqual(fondo["variaciones"]["mensual"]["variacion"], (14.2 / 14.0 - 1) * 100)
        # Ni impide mostrarlo un error al principio del histórico.
        self.setUp()
        self.red.nav |= {min(dia for dia in self.red.nav if dia >= "2026-11-16"): 1.4}
        self.assertEqual(obtener_fidelity(AHORA)["estado_dato"], "actual")

    def test_sin_valores_ni_nada_guardado_lo_comunica(self):
        self.red.nav = {}
        with self.assertRaisesRegex(ValueError, "utilizables"), self.assertLogs("services.fidelity_nav"):
            obtener_fidelity(AHORA)

    def test_lo_guardado_coincide_con_el_informe_y_no_gasta_consultas(self):
        self.assertIsNone(fidelity_guardado(AHORA))
        self.assertEqual(self.red.consultas, [])
        informe = obtener_fidelity(AHORA)
        gastadas = len(self.red.consultas)
        self.assertEqual(fidelity_guardado(AHORA), {
            **informe, "identidad_confirmada": True, "caducado": False, "puede_haber_otro": False,
        })
        for dias, estado in ((1, "actual"), (6, "actual"), (7, "antiguo")):
            dato = fidelity_guardado(AHORA + timedelta(days=dias))
            self.assertEqual((dato["estado_dato"], dato["fecha_referencia"], dato["puede_haber_otro"]), (estado, AYER, True))
            self.assertEqual(dato["caducado"], estado == "antiguo")
            self.assertEqual("variaciones" in dato, estado == "actual")
        self.assertEqual(len(self.red.consultas), gastadas)

    def test_el_fin_de_semana_no_se_espera_otro_valor(self):
        self.red.nav |= {"2026-12-31": 14.0, "2027-01-01": 14.0}  # Jueves y viernes.
        obtener_fidelity(instante("2027-01-02T12:00"))
        for dia, otro in (("2027-01-03", False), ("2027-01-04", False), ("2027-01-05", True)):
            self.assertEqual(fidelity_guardado(instante(f"{dia}T12:00"))["puede_haber_otro"], otro, dia)

    def test_lo_guardado_no_es_actual_si_no_consta_que_sea_el_fondo_de_iker(self):
        obtener_fidelity(AHORA)
        self.red.ficha_fondo["Currency"] = "USD"
        with self.assertLogs("services.fidelity_nav", "WARNING"):
            obtener_fidelity(AHORA + timedelta(days=31))
        self.assertEqual(fidelity_guardado(AHORA)["estado_dato"], "antiguo")
        with storage.conectar() as conexion:
            conexion.execute("DELETE FROM respuestas WHERE clave LIKE 'eodhd:ficha:%'")
        dato = fidelity_guardado(AHORA)
        self.assertEqual((dato["estado_dato"], dato["identidad_confirmada"], dato["caducado"]), ("antiguo", False, False))
        self.assertNotIn("variaciones", dato)


class PruebasPlazos(TestCase):
    def test_mismo_dia_de_la_semana_del_mes_o_del_ano_anterior(self):
        for final, plazo, esperado in (
            ("2026-12-30", "semanal", "2026-12-23"), ("2026-12-30", "mensual", "2026-11-30"), ("2026-03-31", "mensual", "2026-02-28"),
            ("2028-03-31", "mensual", "2028-02-29"), ("2026-01-15", "mensual", "2025-12-15"), ("2026-12-31", "trimestral", "2026-09-30"),
            ("2026-02-10", "trimestral", "2025-11-10"), ("2028-02-29", "anual", "2027-02-28"),
        ):
            with self.subTest(final=final, plazo=plazo):
                self.assertEqual(hace(date.fromisoformat(final), plazo).isoformat(), esperado)

    def test_un_festivo_usa_el_dia_anterior_y_el_ano_tambien_el_siguiente(self):
        final = "2026-12-30"
        for dias, plazo, esperado in (
            (["2026-12-22", "2026-12-24"], "semanal", "2026-12-22"), (["2026-12-18", "2026-12-24"], "semanal", "2026-12-18"),
            (["2026-12-17", "2026-12-24"], "semanal", None), ([], "semanal", None),
            (["2025-12-29", "2025-12-31"], "anual", "2025-12-29"), (["2026-01-02"], "anual", "2026-01-02"),
            (["2026-01-04"], "anual", "2026-01-04"), (["2026-01-05"], "anual", None), (["2026-12-29", "2026-12-28"], "diaria", "2026-12-29"),
            ([], "diaria", None),
        ):
            with self.subTest(dias=dias, plazo=plazo):
                self.assertEqual(fecha_inicial([*dias, final], plazo), esperado)

    def test_variaciones_solo_de_los_plazos_que_se_pueden_medir(self):
        resultado = variaciones({"2026-12-23": 100.0, "2026-12-30": 97.0}, ("semanal", "mensual"))
        self.assertEqual(list(resultado), ["semanal"])
        self.assertAlmostEqual(resultado["semanal"]["variacion"], -3.0)
        self.assertEqual((resultado["semanal"]["fecha_base"], resultado["semanal"]["fecha_final"]), ("2026-12-23", "2026-12-30"))


class PruebasCalendario(TestCase):
    def test_festivos_y_cierres_anticipados(self):
        self.assertEqual(sesiones(LONDRES, "2026-12-23", "2026-12-31"), ["2026-12-23", "2026-12-24", "2026-12-29", "2026-12-30", "2026-12-31"])
        self.assertEqual(sesiones(NUEVA_YORK, "2026-12-24", "2026-12-28"), ["2026-12-24", "2026-12-28"])
        for momento, margen, esperada in (
            ("2026-12-24T17:59", 0, "2026-12-23"), ("2026-12-24T18:00", 0, "2026-12-24"),  # Nochebuena cierra a las 13:00 de Nueva York.
            ("2026-12-24T19:59", 2, "2026-12-23"), ("2026-12-28T20:59", 0, "2026-12-24"), ("2026-12-28T21:00", 0, "2026-12-28"),
        ):
            with self.subTest(momento=momento, margen=margen):
                self.assertEqual(ultima_sesion_cerrada(NUEVA_YORK, instante(momento), timedelta(hours=margen)), esperada)

    def test_cubre_todo_el_historico_de_iwda(self):
        # La librería, por defecto, solo cubre los últimos veinte años.
        for codigo in (LONDRES, AMSTERDAM, NUEVA_YORK):
            self.assertEqual(cargar_calendario(codigo).first_session.date().isoformat(), "2009-01-02")
