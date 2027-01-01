"""Lo que ve Iker en `!act`: contenido, avisos y límites de Discord."""

import re
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock

import discord

from ui.embed_utils import MAX_CARACTERES, enviar_informe
from ui.formato import (
    AMARILLO, GRIS, ROJO, VERDE, fecha_agenda, formato_millones, formato_porcentaje, formato_precio, marca_variacion, texto_seguro,
)
from ui import report_embed
from ui.report_embed import crear_informe_mercado


def fondo(**cambios):
    return {
        "ultimo_valor": 14.77, "divisa": "EUR", "isin_esperado": "IE00BYX5NX33", "identificador_contrastado": True,
        "estado_dato": "actual", "proveedor": "EODHD", "fuente": "https://example.com/fondo",
        "fecha_referencia": "2026-12-29", "variacion": -0.0677, "fecha_base": "2026-12-28",
        "variacion_semanal": 1.44, "variacion_semanal_fecha_base": "2026-12-22",
        "variacion_mensual": 2.0, "variacion_mensual_fecha_base": "2026-12-01", **cambios,
    }


def noticia(numero=1, **cambios):
    return {
        "id": f"NOTICIA_{numero}", "titulo": f"Original headline {numero}", "fecha": "2026-12-30T10:00:00+00:00",
        "enlace": f"https://example.com/{numero}", "fuente": "CNBC World", "categoria_fuente": "Medio financiero",
        "uso_evidencia": "Actualidad financiera", "relevancia": "Alta", "categorias_titular": ["Energia"], **cambios,
    }


def informe(**cambios):
    return {
        "corte": "2026-12-30T20:00:00+00:00", "fecha_generacion": "2026-12-30T21:09:00+01:00",
        "fidelity": fondo(),
        "tendencias": {
            "volatilidad_anualizada": 17.8, "volatilidad_ultimo_ano": 13.2, "ultima_sesion_esperada": "2026-12-29",
            "rentabilidades": {
                "semanal": {"variacion": 1.59, "fecha_base": "2026-12-21", "fecha_final": "2026-12-29"},
                "mensual": {"variacion": 0.8, "fecha_base": "2026-12-01", "fecha_final": "2026-12-29"},
            },
        },
        "movimiento_normal": {"fecha_base": "2026-12-29", "plazos": {
            "semana": {"estado": "publicable", "inferior_pct": -3.17, "superior_pct": 3.42},
            "mes": {"estado": "publicable", "inferior_pct": -5.22, "superior_pct": 7.27},
        }},
        "empresas": {
            "periodo_analizado": ["2026-12-28", "2026-12-29"],
            "mayores_subidas": [{"nombre": "APPLE", "contribucion_pp": 0.1}],
            "mayores_bajadas": [{"nombre": "NVIDIA CORP", "contribucion_pp": -0.1}],
        },
        "evidencias": [
            noticia(),
            {"id": "EVENTO_1", "nombre": "Empleo de Estados Unidos", "fecha": "2027-01-08T14:30:00+01:00",
             "hora_confirmada": True, "impacto_potencial": "Alto", "enlace": "https://example.com/agenda"},
        ],
        "estado_fuentes": [{"estado": "Correcto"}] * 19 + [{"estado": "Error"}] * 6,
        "analisis_ia": {
            "noticias": [{"id": "NOTICIA_1", "titular": "Titular claro", "por_que_importa": "Podría encarecer la energía."}],
            "resumen": "La bolsa mundial sube.", "a_favor": None,
            "en_contra": {"texto": "Unos tipos altos podrían frenar a las empresas.", "fuente": "NOTICIA_1"},
        },
        "errores": [], **cambios,
    }


def campos(tarjeta):
    return {campo.name: campo.value for campo in tarjeta.fields}


def todo(tarjetas):
    return "\n".join(
        [t.title + "\n" + (t.description or "") + "\n" + "\n".join(f"{n}\n{v}" for n, v in campos(t).items()) for t in tarjetas]
    )


class PruebasTarjetas(TestCase):
    def test_lo_primero_es_el_fondo_su_valor_y_su_evolucion(self):
        datos = crear_informe_mercado(informe())[0]
        self.assertEqual(datos.title, "Fidelity MSCI World Index Fund P EUR Acc")
        self.assertEqual(datos.url, "https://example.com/fondo")
        self.assertTrue(datos.description.startswith("## 14,77 €\n"))
        self.assertIn("29/12/2026", datos.description)
        self.assertEqual(campos(datos)["📈 Evolución del fondo"].split("\n"), [
            "🔴 Último día · **−0,07 %** (desde 28/12)",
            "🟢 Última semana · **+1,44 %** (desde 22/12)",
            "🟢 Último mes · **+2,00 %** (desde 01/12)",
        ])
        self.assertEqual(campos(datos)["🌍 Bolsa mundial"].split("\n"), [
            "🟢 Última semana · **+1,59 %** (desde 21/12)",
            "🟢 Último mes · **+0,80 %** (desde 01/12)",
            "Oscilaciones mayores de lo habitual",
            "Sesión del 29/12: suben Apple; bajan Nvidia",
            "*Referencia: ETF IWDA, que sigue el mismo índice*",
        ])

    def test_el_movimiento_normal_es_un_rango_y_no_una_direccion(self):
        nombre = "📏 Movimiento normal de la bolsa"
        self.assertEqual(campos(crear_informe_mercado(informe())[0])[nombre].split("\n"), [
            "Próxima semana · entre **−3,2 %** y **+3,4 %**",
            "Próximo mes · entre **−5,2 %** y **+7,3 %**",
            "*Desde el cierre del 29/12. Reúne 8 de cada 10 resultados pasados; no indica si subirá o bajará.*",
        ])
        plazos = informe()["movimiento_normal"]["plazos"]
        solo_semana = {"fecha_base": "2026-12-29", "plazos": {**plazos, "mes": {"estado": "abstencion", "motivo": "no es estable"}}}
        texto = campos(crear_informe_mercado(informe(movimiento_normal=solo_semana))[0])[nombre]
        self.assertIn("Próxima semana", texto)
        self.assertNotIn("Próximo mes", texto)
        ninguno = {"fecha_base": "2026-12-29", "plazos": {clave: {"estado": "abstencion"} for clave in plazos}}
        atrasado = {**informe()["tendencias"], "ultima_sesion_esperada": "2027-01-29"}
        for cambios in ({"movimiento_normal": ninguno}, {"movimiento_normal": {"estado": "abstencion"}},
                        {"movimiento_normal": None}, {"movimiento_normal": {"plazos": plazos}}, {"tendencias": atrasado}):
            with self.subTest(cambios=cambios):
                self.assertNotIn(nombre, campos(crear_informe_mercado(informe(**cambios))[0]))

    def test_un_historico_de_bolsa_atrasado_no_parece_actual(self):
        def con_final(final):
            datos = informe()
            for periodo in datos["tendencias"]["rentabilidades"].values():
                periodo["fecha_final"] = final
            tarjetas = crear_informe_mercado(datos)
            return campos(tarjetas[0])["🌍 Bolsa mundial"], tarjetas[2].fields[-1].value

        bolsa, calidad = con_final("2026-12-28")
        self.assertIn("⚠️ Datos hasta el 28/12", bolsa)
        self.assertIn("⚠️ Bolsa mundial: datos de Yahoo hasta el 28/12", calidad)
        bolsa, calidad = con_final("2026-12-04")
        self.assertNotIn("Última semana", bolsa)
        self.assertNotIn("Oscilaciones", bolsa)
        self.assertIn("⚠️ Bolsa mundial: sin datos recientes comparables", calidad)

    def test_cada_noticia_lleva_su_titular_su_explicacion_y_su_enlace(self):
        evidencias = [noticia(1), noticia(2, fuente="The Guardian Business", categorias_titular=["Empleo"])]
        ia = {**informe()["analisis_ia"], "noticias": [
            {"id": "NOTICIA_2", "titular": "Segunda", "por_que_importa": "Motivo dos."},
            {"id": "NOTICIA_1", "titular": "Primera", "por_que_importa": "Motivo uno."},
        ]}
        self.assertEqual(crear_informe_mercado(informe(evidencias=evidencias, analisis_ia=ia))[2].description, (
            "**[Segunda](https://example.com/2)**\nMotivo dos.\n*The Guardian · 30/12/2026*\n\n"
            "**[Primera](https://example.com/1)**\nMotivo uno.\n*CNBC · 30/12/2026*"
        ))

    def test_no_repite_la_explicacion_de_dos_noticias_del_mismo_tema(self):
        ia = {**informe()["analisis_ia"], "noticias": [{"id": f"NOTICIA_{n}", "titular": f"Titular {n}", "por_que_importa": None} for n in (1, 2)]}
        descripcion = crear_informe_mercado(informe(evidencias=[noticia(1), noticia(2)], analisis_ia=ia))[2].description
        self.assertEqual(descripcion.count("Una energía más cara"), 1)
        self.assertIn("Titular 2", descripcion)

    def test_una_cita_que_empezo_durante_el_analisis_ya_no_es_proxima(self):
        cita = {**informe()["evidencias"][1], "fecha": "2026-12-30T21:05:00+01:00"}
        self.assertNotIn("📅 Próximos acontecimientos", campos(crear_informe_mercado(informe(evidencias=[cita]))[2]))

    def test_separa_datos_interpretacion_y_actualidad(self):
        datos, ia, actualidad = crear_informe_mercado(informe())
        self.assertEqual(ia.title, "🧠 Lectura de la IA")
        self.assertEqual(ia.description, "La bolsa mundial sube.")
        self.assertEqual(campos(ia), {"🔴 Riesgo a vigilar": "Unos tipos altos podrían frenar a las empresas."})
        self.assertIn("No es una predicción", ia.footer.text)
        self.assertEqual(
            actualidad.description,
            "**[Titular claro](https://example.com/1)**\nPodría encarecer la energía.\n*CNBC · 30/12/2026*",
        )
        self.assertEqual(campos(actualidad)["📅 Próximos acontecimientos"], "**vie 8 ene, 14:30** · Empleo de Estados Unidos")
        self.assertIn("30/12/2026 · 21:09 (Madrid)", actualidad.footer.text)
        self.assertEqual(len({datos.color, ia.color, actualidad.color}), 3)

    def test_el_color_sigue_al_ultimo_dia_y_avisa_si_no_hay_dato_reciente(self):
        for cambios, color in (
            ({"variacion": 0.5}, VERDE), ({"variacion": -0.5}, ROJO), ({"variacion": 0.001}, GRIS), ({"variacion": None}, GRIS),
            ({"estado_dato": "cache_antigua", "antiguedad_dias": 9}, AMARILLO), ({"identificador_contrastado": False}, AMARILLO),
        ):
            with self.subTest(cambios=cambios):
                self.assertEqual(crear_informe_mercado(informe(fidelity=fondo(**cambios)))[0].color.value, color)

    def test_nunca_muestra_un_valor_sin_identidad_ni_lo_sustituye_por_iwda(self):
        mercado = {"ultimo_valor": 132.57, "divisa": "EUR", "ticker": "IWDA.AS"}
        for fidelity in (
            {}, fondo(isin_esperado="IE00B4L5Y983"), fondo(identificador_contrastado=False), fondo(divisa="USD"),
            fondo(alerta_anomalia=True), fondo(ultimo_valor=float("nan")), fondo(fecha_referencia=None),
            fondo(estado_dato="pendiente"),
        ):
            with self.subTest(fidelity=fidelity):
                tarjetas = crear_informe_mercado(informe(fidelity=fidelity, mercado=mercado))
                self.assertIn("Valor no disponible", tarjetas[0].description)
                self.assertNotIn("Evolución del fondo", todo(tarjetas))
                self.assertNotIn("14,77", todo(tarjetas))
                self.assertNotIn("132,57", todo(tarjetas))

    def test_omite_las_variaciones_sin_base_comparable(self):
        fidelity = fondo(variacion_semanal=None, variacion_mensual_fecha_base="2026-12-29", variacion=float("inf"))
        self.assertNotIn("📈 Evolución del fondo", campos(crear_informe_mercado(informe(fidelity=fidelity))[0]))
        antiguo = fondo(estado_dato="cache_antigua", antiguedad_dias=9)
        tarjeta = crear_informe_mercado(informe(fidelity=antiguo))[0]
        self.assertIn("Este valor es de hace 9 días:", tarjeta.description)
        ayer = fondo(estado_dato="cache_antigua", antiguedad_dias=1)
        self.assertIn("Este valor es de hace 1 día:", crear_informe_mercado(informe(fidelity=ayer))[0].description)
        self.assertNotIn("📈 Evolución del fondo", campos(tarjeta))

    def test_sin_ia_muestra_noticias_originales_con_una_explicacion_general(self):
        errores = [{"servicio": "Inteligencia artificial", "error": "OllamaNoDisponible"}]
        _, ia, actualidad = crear_informe_mercado(informe(analisis_ia=None, errores=errores))
        self.assertIn("no está disponible", ia.description)
        self.assertIn("[Original headline 1](https://example.com/1)", actualidad.description)
        self.assertIn("Una energía más cara", actualidad.description)
        self.assertIn("⚠️ IA no disponible", actualidad.fields[-1].value)

    def test_sin_datos_que_interpretar_no_culpa_a_la_ia(self):
        self.assertIn("no hay datos ni noticias suficientes", crear_informe_mercado(informe(analisis_ia=None))[1].description)

    def test_los_textos_rechazados_se_sustituyen_sin_dejar_huecos(self):
        ia = {"noticias": [{"id": "NOTICIA_1", "titular": None, "por_que_importa": None}, {"id": "NOTICIA_99"}],
              "resumen": None, "a_favor": None, "en_contra": None}
        _, lectura, actualidad = crear_informe_mercado(informe(analisis_ia=ia))
        self.assertIn("no hay una lectura con respaldo suficiente", lectura.description)
        self.assertIn("Original headline 1", actualidad.description)
        self.assertEqual(actualidad.description.count("CNBC"), 1)

    def test_avisa_de_rumores_desmentidos_y_contradicciones(self):
        for cambios, aviso in (
            ({"estado_informativo": "rumor_o_especulacion"}, "rumor sin confirmar"),
            ({"negacion_comunicada": True, "estado_afirmacion": "negacion_comunicada"}, "comunica un desmentido"),
            ({"estado_afirmacion": "disputado_o_contradictorio"}, "se contradicen"),
        ):
            with self.subTest(aviso=aviso):
                self.assertIn(aviso, crear_informe_mercado(informe(evidencias=[noticia(**cambios)]))[2].description)

    def test_la_calidad_resume_los_problemas_reales(self):
        sin_mes = informe()["tendencias"]
        sin_mes["rentabilidades"].pop("mensual")
        for cambios, nivel, texto in (
            ({}, "buena", "✅ Noticias: responden 19 de 25 fuentes"),
            ({"tendencias": sin_mes}, "aceptable", "⚠️ Bolsa mundial: sin dato mensual"),
            ({"tendencias": None, "estado_fuentes": [], "fidelity": None}, "limitada", "⚠️ Noticias: ninguna fuente ha respondido"),
        ):
            with self.subTest(nivel=nivel):
                calidad = crear_informe_mercado(informe(**cambios))[2].fields[-1]
                self.assertEqual(calidad.name, f"🔎 Calidad de los datos: {nivel}")
                self.assertIn(texto, calidad.value)

    def test_avisa_de_cada_servicio_que_falla(self):
        def calidad(**cambios):
            return crear_informe_mercado(informe(**cambios))[2].fields[-1].value

        agenda = [{"fuente": nombre, "estado": "OK"} for nombre in ("BLS", "BEA", "FED", "BCE")]
        caida = [{**fuente, "estado": "Error"} for fuente in agenda]
        self.assertNotIn("genda", calidad(calendario_economico={"estado_fuentes": agenda}))
        self.assertIn("⚠️ Agenda económica no disponible", calidad(calendario_economico={"estado_fuentes": caida}))
        parcial = calidad(calendario_economico={"estado_fuentes": [*agenda[:2], *caida[2:]]})
        self.assertIn("⚠️ Agenda económica incompleta: no responde FED, BCE", parcial)
        for servicio, aviso in (
            ("Calendario economico", "Agenda económica no disponible"),
            ("Analisis de empresas", "Empresas de la bolsa mundial no disponibles"),
            ("Movimiento normal", "Movimiento normal de la bolsa no disponible"),
            ("Guardar informe", "Algún servicio auxiliar no ha respondido"),
        ):
            with self.subTest(servicio=servicio):
                self.assertIn(f"⚠️ {aviso}", calidad(errores=[{"servicio": servicio, "error": "ValueError"}]))

    def test_todos_los_servicios_del_informe_tienen_aviso(self):
        codigo = (Path(__file__).resolve().parent.parent / "services" / "report_service.py").read_text(encoding="utf-8")
        act = codigo[codigo.index("def generar_informe("):]
        servicios = set(re.findall(r'ejecutar_servicio(?:,|\()\s*"([^"]+)"', act))
        self.assertGreater(len(servicios), 10)
        propios = {"Fidelity", "Historial financiero", "Analisis historico", "Investigacion financiera", "Calendario economico"}
        solo_radar = {"Radar de oportunidades", "Noticias del activo"}
        self.assertEqual(servicios, propios | solo_radar | set(report_embed.SERVICIOS_OPCIONALES) | report_embed.SERVICIOS_INTERNOS)

    def test_un_valor_del_fondo_atrasado_no_parece_actual(self):
        # Martes 29/12: el miércoles y el jueves aún es normal no tener un valor posterior.
        for corte, atrasado in (
            ("2026-12-30T20:00:00+00:00", False), ("2026-12-31T20:00:00+00:00", False),
            ("2027-01-01T20:00:00+00:00", False), ("2027-01-02T20:00:00+00:00", True), ("2027-01-05T20:00:00+00:00", True),
        ):
            datos, _, actualidad = crear_informe_mercado(informe(corte=corte, fecha_generacion=corte))
            with self.subTest(corte=corte):
                self.assertEqual("va con retraso: ya debería" in datos.description, atrasado)
                self.assertEqual("⚠️ Fondo: el proveedor va con retraso" in actualidad.fields[-1].value, atrasado)
                self.assertEqual("✅ Fondo" in actualidad.fields[-1].value, not atrasado)

    def test_un_informe_vacio_sigue_siendo_legible(self):
        tarjetas = crear_informe_mercado({"fecha_generacion": "2026-12-30T21:09:00+01:00"})
        self.assertEqual(len(tarjetas), 3)
        self.assertIn("Hoy no hay noticias", tarjetas[2].description)

    def test_no_muestra_menciones_ni_codigos_internos_y_cabe_en_un_mensaje(self):
        largo = "palabra " * 80
        evidencias = [
            noticia(n, titulo=f"Hi @everyone [x](https://evil.example) {largo}", enlace=f"https://example.com/{n}/" + "a" * 250,
                    categorias_titular=[tema])
            for n, tema in enumerate(("Energia", "Empleo", "Inflacion"), start=1)
        ]
        ia = {
            "noticias": [{"id": f"NOTICIA_{n}", "titular": None, "por_que_importa": largo} for n in (1, 2, 3)],
            "resumen": largo * 3, "a_favor": {"texto": largo}, "en_contra": {"texto": largo},
        }
        tarjetas = crear_informe_mercado(informe(evidencias=evidencias, analisis_ia=ia))
        self.assertNotIn("@everyone", todo(tarjetas))
        self.assertNotIn("evil.example", todo(tarjetas))
        self.assertNotRegex(todo(tarjetas), r"NOTICIA_\d|EVENTO_\d|IWDA\.AS")
        self.assertLessEqual(sum(map(len, tarjetas)), MAX_CARACTERES)


class PruebasFormato(TestCase):
    def test_precios_porcentajes_y_fechas(self):
        self.assertEqual([formato_precio(v) for v in (14.77, 14.7, 14.7712, 122, None)],
                         ["14,77 €", "14,70 €", "14,7712 €", "122,00 €", "No disponible"])
        self.assertEqual([formato_precio(443.11, d) for d in ("USD", "CHF")], ["443,11 $", "443,11 CHF"])
        self.assertEqual(formato_millones(20983375872.0, "USD"), "20.983 millones de dólares")
        self.assertEqual([formato_porcentaje(v) for v in (1.444, -2.66, True)], ["+1,44 %", "−2,66 %", "No disponible"])
        self.assertEqual([marca_variacion(v) for v in (1, -1, 0.004, None)], ["🟢", "🔴", "⚪", "⚪"])
        momento = datetime(2027, 1, 13, 14, 30)
        self.assertEqual((fecha_agenda(momento, True), fecha_agenda(momento, False)), ("mié 13 ene, 14:30", "mié 13 ene"))
        self.assertEqual(texto_seguro("Según ACTIVO_NOTICIA_1, crece."), "Según la noticia citada, crece.")
        self.assertEqual(texto_seguro("Primera frase. Segunda frase larga.", 20), "Primera frase.")


class PruebasEnvio(IsolatedAsyncioTestCase):
    async def enviar(self, tarjetas):
        ctx, mensaje = SimpleNamespace(send=AsyncMock()), SimpleNamespace(edit=AsyncMock())
        await enviar_informe(ctx, mensaje, tarjetas)
        return ctx.send, mensaje.edit

    async def test_las_tarjetas_viajan_en_un_solo_mensaje(self):
        enviar, editar = await self.enviar(crear_informe_mercado(informe()))
        editar.assert_awaited_once()
        self.assertEqual(len(editar.await_args.kwargs["embeds"]), 3)
        enviar.assert_not_awaited()

    async def test_si_no_caben_juntas_se_envian_por_separado(self):
        tarjetas = [discord.Embed(title=str(n), description="a" * 3000) for n in range(3)]
        enviar, editar = await self.enviar(tarjetas)
        self.assertEqual(editar.await_args.kwargs["embed"].title, "0")
        self.assertEqual([llamada.kwargs["embed"].title for llamada in enviar.await_args_list], ["1", "2"])

    async def test_devuelve_las_tarjetas_que_quedan_en_el_mensaje_para_poder_actualizarlas(self):
        mensaje = SimpleNamespace(edit=AsyncMock())
        for descripciones, esperadas in ((["a"], ["0"]), (["a", "b"], ["0", "1"]), (["a" * 3000] * 3, ["0"])):
            tarjetas = [discord.Embed(title=str(n), description=texto) for n, texto in enumerate(descripciones)]
            with self.subTest(tarjetas=len(tarjetas)):
                enviadas = await enviar_informe(SimpleNamespace(send=AsyncMock()), mensaje, tarjetas)
                self.assertEqual([tarjeta.title for tarjeta in enviadas], esperadas)
        imposible = discord.Embed(title="x").add_field(name="n", value="a" * 1100)
        self.assertEqual(await enviar_informe(SimpleNamespace(send=AsyncMock()), mensaje, [imposible]), [])
