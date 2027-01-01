"""Los dos informes completos, de la consulta a las tarjetas, con proveedores simulados."""

import importlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import patch

from database import daily_radar, storage
from tests.proveedores import AHORA, AYER, CLAVE, PruebaConProveedores, precios_al_azar
from ui.radar_embed import crear_informe_radar
from ui.report_embed import crear_informe_mercado


with patch.dict("os.environ", {"OLLAMA_URL": "http://127.0.0.1:1", "OLLAMA_MODEL": "modelo-de-prueba"}), \
        patch("dotenv.load_dotenv", return_value=False):
    informes = importlib.import_module("services.report_service")

LECTURA = {"noticias": [], "resumen": "La bolsa mundial apenas cambia.", "a_favor": None, "en_contra": None}
VALORACION = {"entrada_activo": {
    "valoracion": "Mejor esperar", "motivo": "Su precio es alto.", "a_favor": None, "riesgo": None, "titulares": {},
    "fuentes": ["RADAR"],
}}
FUENTES = [{"fuente": "CNBC World", "estado": "Correcto", "error": None}]
AGENDA = {"estado_fuentes": [{"fuente": "BLS", "estado": "OK"}], "eventos": [{
    "nombre": "Inflación", "fecha": "2027-01-13T13:30:00+00:00", "impacto": "Alto", "categoria": "Inflacion",
    "organismo": "BLS", "fuente": "https://example.com/agenda",
}]}


class PruebaDeInforme(PruebaConProveedores):
    def setUp(self):
        super().setUp()
        self.ahora = AHORA
        noticias = {"noticias_prioritarias": [], "noticias_analizadas": [], "estado_fuentes": FUENTES}
        self.ia, self.valorar, self.noticias = (
            self.sustituir(informes, nombre, return_value=valor)
            for nombre, valor in (("analizar_mercado", LECTURA), ("valorar_activo", VALORACION), ("contrastar_noticias", noticias))
        )
        self.sustituir(informes, "obtener_calendario_economico", return_value=AGENDA)
        for modulo in (informes, daily_radar):
            self.sustituir(modulo, "datetime", wraps=datetime).now.side_effect = lambda zona: self.ahora.astimezone(zona)

    def sustituir(self, objeto, nombre, **opciones):
        parche = patch.object(objeto, nombre, **opciones)
        self.addCleanup(parche.stop)
        return parche.start()

    def guardados(self, tabla):
        with closing(sqlite3.connect(storage.RUTA_DB)) as conexion:
            return [json.loads(contenido) for contenido, in conexion.execute(f"SELECT contenido FROM {tabla}")]


def campos(tarjeta):
    return {campo.name: campo.value for campo in tarjeta.fields}


class PruebasInformeMercado(PruebaDeInforme):
    def generar(self):
        informe = informes.generar_informe_mercado()
        return informe, crear_informe_mercado(informe)

    def test_con_todo_disponible_el_informe_esta_completo(self):
        self.red.iwda = dict(zip(self.red.iwda, precios_al_azar(len(self.red.iwda))))
        self.red.cierres["AAPL"][AYER] = (102.0, 102.0)
        informe, (datos, ia, actualidad) = self.generar()
        self.assertEqual(informe["errores"], [])
        self.assertTrue(datos.description.startswith("## 14,00 €"))
        self.assertEqual(list(campos(datos)), ["📈 Evolución del fondo", "🌍 Bolsa mundial", "📏 Movimiento normal de la bolsa"])
        bolsa = campos(datos)["🌍 Bolsa mundial"]
        for texto in ("Última semana", "Último mes", "Último año", "Oscilaciones", "Sesión del 30/12: sube Apple"):
            self.assertIn(texto, bolsa)
        self.assertIn("Próxima semana · entre", campos(datos)["📏 Movimiento normal de la bolsa"])
        self.assertEqual(ia.description, "La bolsa mundial apenas cambia.")
        self.assertIn("**mié 13 ene, 14:30** · Inflación", campos(actualidad)["📅 Próximos acontecimientos"])
        self.assertIn("🔎 Calidad de los datos: buena", campos(actualidad))
        guardado, = self.guardados("informes")
        self.assertEqual(guardado["fidelity"]["ultimo_valor"], 14.0)
        self.assertNotIn(CLAVE, json.dumps(guardado))

    def test_si_falla_un_proveedor_el_resto_sigue_y_se_dice_que_falta(self):
        for proveedor, servicios, falta, avisos in (
            ("eodhd", {"Fidelity", "Analisis de empresas"}, ["📈 Evolución del fondo"],
             ["Fondo: sin un valor reciente comprobado", "Empresas de la bolsa mundial no disponibles"]),
            ("ishares", {"Historial financiero", "Analisis de empresas"}, ["🌍 Bolsa mundial", "📏 Movimiento normal de la bolsa"],
             ["Bolsa mundial: sin datos recientes comparables", "Empresas de la bolsa mundial no disponibles"]),
            ("bce", {"Historial financiero"}, ["📏 Movimiento normal de la bolsa"], ["Bolsa mundial: sin datos recientes comparables"]),
        ):
            with self.subTest(proveedor=proveedor), self.assertLogs(level="ERROR"):
                self.olvidar()
                self.red.fallan = {proveedor}
                informe, (datos, _, actualidad) = self.generar()
                self.assertEqual({error["servicio"] for error in informe["errores"]}, servicios)
                self.assertFalse(set(falta) & set(campos(datos)))
                calidad = actualidad.fields[-1].value
                for aviso in avisos:
                    self.assertIn(f"⚠️ {aviso}", calidad)
                self.assertEqual("Valor no disponible" in datos.description, proveedor == "eodhd")

    def test_una_caida_general_muestra_lo_ultimo_con_su_fecha(self):
        self.generar()
        self.red.fallan = {"eodhd", "ishares", "bce"}
        self.ahora = AHORA + timedelta(days=5)  # Martes: faltan los valores del 31 y del 4.
        with self.assertLogs(level="WARNING"):
            informe, (datos, _, actualidad) = self.generar()
        self.assertEqual(informe["errores"], [])
        self.assertIn("del **30/12/2026**", datos.description)
        self.assertIn("va con retraso", datos.description)
        self.assertIn("⚠️ Datos hasta el 30/12", campos(datos)["🌍 Bolsa mundial"])
        self.assertIn("🔎 Calidad de los datos: limitada", campos(actualidad))

    def test_la_ia_recibe_los_hechos_en_palabras_y_puede_fallar(self):
        self.generar()
        publicaciones, hechos = self.ia.call_args.args
        self.assertEqual(publicaciones, [])
        self.assertEqual(hechos, {
            "BOLSA": "La bolsa mundial apenas cambia en la última semana y apenas cambia en el último mes.",
            "AGENDA": "Próximas citas económicas: Inflación.",
        })
        self.ia.side_effect = RuntimeError("Ollama ficticio no disponible")
        with self.assertLogs(level="ERROR"):
            informe, tarjetas = self.generar()
        self.assertEqual(informe["errores"], [{"servicio": "Inteligencia artificial", "error": "RuntimeError"}])
        self.assertIn("no está disponible", tarjetas[1].description)
        self.assertIn("14,00 €", tarjetas[0].description)

    def test_el_cupo_diario_de_eodhd_alcanza_para_los_dos_informes(self):
        # Ni respuestas vacías, con o sin nada guardado, ni datos atrasados agotan el cupo.
        cierres, self.red.cierres = self.red.cierres, {simbolo: {} for simbolo in self.red.cierres}
        nav, self.red.nav = self.red.nav, {}
        for hora in range(24):
            self.ahora = datetime.fromisoformat(f"2026-12-30T{hora:02}:20:00+00:00")
            with self.assertLogs(level="WARNING"), patch.object(self.red, "_posiciones", lambda: [
                self.red._posicion(f"X{numero}", "OTRA", 0.1) for numero in range(900)
            ]):
                self.generar()
        self.assertLessEqual(self.red.contar("eodhd"), 11 + 4 + 1)
        self.red.cierres, self.red.nav = cierres, nav
        # Los proveedores simulados se quedan en el día 30: el peor caso, porque siempre falta un dato nuevo.
        self.red.subir("V")
        for dia in ("2026-12-31", "2027-01-01", "2027-01-02"):
            antes = self.red.contar("eodhd")
            for hora in range(24):
                self.ahora = datetime.fromisoformat(f"{dia}T{hora:02}:30:00+00:00")
                self.generar()
                daily_radar.obtener_radar_diario()
            with self.subTest(dia=dia):
                self.assertLessEqual(self.red.contar("eodhd") - antes, 11 + 4 + 1)


class PruebasRadarDiario(PruebaDeInforme):
    def test_se_genera_una_vez_al_dia(self):
        self.red.subir("V")
        primero = daily_radar.obtener_radar_diario()
        self.red.subir("AAPL", total=0.9)
        self.ahora = AHORA + timedelta(hours=8)
        self.assertEqual(daily_radar.obtener_radar_diario(), json.loads(json.dumps(primero)))
        self.assertEqual((self.valorar.call_count, primero["errores"]), (1, []))
        activo, ia, empresa = crear_informe_radar(primero)
        self.assertEqual(activo.title, "Visa (V)")
        self.assertIn("🟡 **Mejor esperar**", ia.description)
        self.assertIn("**51 $**", empresa.description)
        self.assertIn("🔎 Calidad de los datos: buena", campos(empresa))
        self.ahora = AHORA + timedelta(hours=12)  # Ya es 1 de enero en Madrid.
        daily_radar.obtener_radar_diario()
        self.assertEqual(self.valorar.call_count, 2)

    def test_un_radar_incompleto_se_muestra_pero_no_se_guarda(self):
        self.red.subir("V")
        self.valorar.side_effect = RuntimeError("Ollama ficticio no disponible")
        with self.assertLogs(level="WARNING"):
            tarjetas = crear_informe_radar(daily_radar.obtener_radar_diario())
        self.assertIn("La IA no está disponible", tarjetas[1].description)
        self.assertEqual(self.guardados("radar_diario"), [])
        self.valorar.side_effect = None
        self.olvidar()
        self.red.fallan = {"eod/MSFT.US"}
        with self.assertLogs(level="WARNING"):
            tarjetas = crear_informe_radar(daily_radar.obtener_radar_diario())
        self.assertEqual(tarjetas[0].title, "Visa (V)")
        self.assertIn("⚠️ Radar: 10 de 11 empresas analizadas", tarjetas[2].fields[-1].value)
        self.assertEqual(self.guardados("radar_diario"), [])
        self.red.fallan = {"ishares"}
        self.olvidar()
        with self.assertLogs(level="WARNING"):
            tarjeta, = crear_informe_radar(daily_radar.obtener_radar_diario())
        self.assertEqual(tarjeta.title, "⚠️ Radar incompleto")
        self.assertEqual(self.guardados("radar_diario"), [])
        self.red.fallan = set()
        self.olvidar()
        daily_radar.obtener_radar_diario()
        self.assertEqual(len(self.guardados("radar_diario")), 1)

    def test_si_falla_la_unica_candidata_no_dice_que_no_haya_oportunidades(self):
        self.red.subir("V")
        self.red.fallan = {"sec"}
        with self.assertLogs(level="WARNING"):
            tarjeta, = crear_informe_radar(daily_radar.obtener_radar_diario())
        self.assertEqual(tarjeta.title, "⚠️ Radar incompleto")
        self.assertIn("⚠️ Radar: 10 de 11 empresas analizadas", tarjeta.fields[-1].value)

    def test_sin_empresa_destacada_no_pide_noticias_ni_ia(self):
        tarjeta, = crear_informe_radar(daily_radar.obtener_radar_diario())
        self.assertEqual(tarjeta.title, "🎯 Hoy no destaca ninguna empresa")
        self.noticias.assert_not_called()
        self.valorar.assert_not_called()
        self.assertEqual(len(self.guardados("radar_diario")), 1)

    def test_la_ia_recibe_el_activo_sus_cuentas_y_sus_noticias(self):
        self.red.subir("V")
        noticia = {
            "titulo": "Visa raises its dividend", "resumen": "", "fuente": "CNBC World", "tipo_fuente": "Medio financiero",
            "enlace": "https://example.com/visa", "fecha_publicacion": (datetime.now(AHORA.tzinfo) - timedelta(hours=2)).isoformat(),
        }
        self.noticias.return_value = {
            "noticias_prioritarias": [], "noticias_analizadas": [noticia, {**noticia, "titulo": "Apple rises", "enlace": "https://example.com/a"}],
            "estado_fuentes": FUENTES,
        }
        daily_radar.obtener_radar_diario()
        activo, cuentas, evidencias = self.valorar.call_args.args
        self.assertEqual((activo["simbolo"], cuentas["ultimo_trimestre_declarado"]), ("V", "2026-09-30"))
        self.assertEqual([evidencia["id"] for evidencia in evidencias], ["RADAR", "FUNDAMENTALES_ACTIVO", "ACTIVO_NOTICIA_1"])
        self.assertEqual(evidencias[2]["titulo"], "Visa raises its dividend")

    def test_no_reutiliza_un_radar_ilegible_ni_de_otra_version(self):
        hoy = "2026-12-31"
        daily_radar.obtener_radar_diario()
        for contenido in ({"version": 1, "oportunidades": {"destacado": None}}, {}, [], "texto"):
            with self.subTest(contenido=contenido):
                daily_radar.guardar_radar(hoy, contenido)
                self.assertEqual(daily_radar.obtener_radar_diario()["version"], daily_radar.VERSION)
        with storage.conectar() as conexion:
            conexion.execute("UPDATE radar_diario SET contenido = 'no es json'")
        with self.assertLogs("database.daily_radar", "WARNING"):
            self.assertIsNone(daily_radar.consultar_radar(hoy))

    def test_un_fallo_al_guardar_no_impide_verlo(self):
        with patch.object(daily_radar, "guardar_radar", side_effect=sqlite3.OperationalError), self.assertLogs(level="WARNING"):
            self.assertIsNone(daily_radar.obtener_radar_diario()["oportunidades"]["destacado"])
