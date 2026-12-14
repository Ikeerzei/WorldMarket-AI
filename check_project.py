
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo


RUTA = Path(__file__).resolve().parent

ZONA_HORARIA = ZoneInfo("Europe/Madrid")


# COMPROBAR SINTAXIS

def comprobar_sintaxis():

    archivos = list(RUTA.glob("*.py"))

    for carpeta in [
        "ai",
        "analysis",
        "database",
        "services",
        "ui"
    ]:

        archivos.extend(
            (RUTA / carpeta).rglob("*.py")
        )

    for archivo in archivos:

        compile(
            archivo.read_text(encoding="utf-8-sig"),
            str(archivo),
            "exec"
        )

        print(f"[OK] {archivo.relative_to(RUTA)}")

    print(f"\nArchivos comprobados: {len(archivos)}")


# COMPROBAR IMPORTACIONES

def comprobar_importaciones():

    import main
    import exchange_calendars
    import icalendar
    import bs4

    from services.report_service import generar_informe
    from database.daily_radar import obtener_radar_diario
    from ui.report_embed import crear_embed
    from ui.radar_embed import crear_radar_embed
    from ui.embed_utils import enviar_informe
    from services.calendar_data import obtener_calendario_msci
    from services.economic_calendar import obtener_calendario_economico

    assert main.bot.get_command("act") is not None
    assert main.bot.get_command("intact") is not None
    assert main.bot.get_command("ayuda") is not None
    assert main.bot.get_command("help") is main.bot.get_command("ayuda")

    print("[OK] Importaciones y comandos de Discord")


# COMPROBAR CÁLCULOS FINANCIEROS

def comprobar_calculos():

    from analysis.trends import calcular_variacion
    from analysis.company_analysis import (
        calcular_rendimiento_eur
    )

    variacion = calcular_variacion(100, 110)

    assert abs(variacion - 10) < 0.0001

    rendimiento = calcular_rendimiento_eur({

        "precio_anterior": 100,

        "precio_actual": 110,

        "eur_por_divisa_anterior": 0.90,

        "eur_por_divisa_actual": 0.90
    })

    assert abs(rendimiento - 10) < 0.0001

    print("[OK] Calculos financieros")


# COMPROBAR MODELO ESTADÍSTICO

def comprobar_predicciones():

    from analysis.predictions import generar_estadisticas
    from analysis.backtesting import ejecutar_backtest

    datos = {

        "precios": [
            100 + i
            for i in range(400)
        ],

        "fechas": [
            (
                date(2020, 1, 1)
                + timedelta(days=i)
            ).isoformat()
            for i in range(400)
        ],

        "fuente": "Datos de prueba"
    }

    estadisticas = generar_estadisticas(datos)

    backtest = ejecutar_backtest(datos)

    assert (
        estadisticas["resultados"]["proxima_sesion"]
        ["historico_general"]["frecuencia_subidas_pct"]
        == 100
    )

    assert (
        backtest["resultados"]["proxima_sesion"]
        ["precision_pct"] == 100
    )

    from analysis.quant_forecast import evaluar_pronostico_iwda
    from services.calendar_data import cargar_calendario

    sesiones = [
        sesion.date().isoformat()
        for sesion in cargar_calendario("XAMS").sessions_in_range(
            "2020-01-02", "2022-12-30"
        )
    ][:400]
    cuantitativo = evaluar_pronostico_iwda({
        "ticker": "IWDA.AS", "divisa": "EUR", "ajustado": True,
        "estado_identidad": "confirmada", "identificador_contrastado": True,
        "fechas": sesiones,
        "precios": [100 * (1.0002 ** i) for i in range(len(sesiones))],
        "fuente": "synthetic diagnostic data",
    }, sesiones_esperadas=sesiones)
    assert cuantitativo["estado"] == "evaluacion_completada"
    assert cuantitativo["resultados"]["proxima_semana"]["estado"] == "abstencion"
    assert cuantitativo["resultados"]["proxima_semana"]["pronostico_log_pct"] is None

    print("[OK] Modelo estadistico, walk-forward y abstencion cuantitativa")


# COMPROBAR FILTRADO DE NOTICIAS

def comprobar_noticias():

    from analysis.news_analysis import (
        analizar_noticia,
        eliminar_duplicados
    )

    ahora = datetime.now(timezone.utc)

    noticia = {

        "titulo": (
            "Federal Reserve interest rates and inflation"
        ),

        "resumen": (
            "Monetary policy and economic growth"
        ),

        "fuente": "Reserva Federal",

        "tipo_fuente": "Institucional",

        "fecha_publicacion": ahora.isoformat(),

        "enlace": "https://example.com/prueba"
    }

    relevante = analizar_noticia(
        noticia,
        ahora=ahora
    )

    assert relevante["impacto_macro"] is True

    assert relevante["nivel_relevancia"] == "Alta"

    irrelevante = analizar_noticia({

        **noticia,

        "titulo": "Tesla introduces a new car color",

        "resumen": "A new vehicle color"

    }, ahora=ahora)

    assert (
        relevante["puntuacion"]
        > irrelevante["puntuacion"]
    )

    futura = analizar_noticia({

        **noticia,

        "fecha_publicacion": (
            ahora + timedelta(days=1)
        ).isoformat()

    }, ahora=ahora)

    assert futura["fecha_valida"] is False

    assert futura["puntuacion"] == 0

    assert len(
        eliminar_duplicados([
            relevante,
            relevante.copy()
        ])
    ) == 1

    print("[OK] Filtrado y duplicados de noticias")


# COMPROBAR CLASIFICACIÓN DE FUENTES

def comprobar_fuentes():

    from analysis.source_validation import (
        obtener_grupo,
        clasificar_fuente,
        evaluar_evidencia
    )

    assert obtener_grupo(
        "CNBC World"
    ) == obtener_grupo(
        "CNBC Economy"
    )

    assert obtener_grupo(
        "BLS - Inflacion USA"
    ) == "BLS"

    assert clasificar_fuente({

        "fuente": "Reserva Federal"

    }) == "Publicacion institucional"

    assert clasificar_fuente({

        "fuente": "Aswath Damodaran"

    }) == "Opinion profesional"

    noticia = {

        "fuente": "CNBC World",

        "titulo": "Federal Reserve maintains current interest rates",

        "resumen": "Datos simulados",

        "fecha_publicacion": (
            datetime.now(timezone.utc).isoformat()
        ),

        "enlace": "https://example.com/noticia1"
    }

    otra = {

        **noticia,

        "fuente": "Financial Times",

        "enlace": "https://example.com/noticia2"
    }

    resultado = evaluar_evidencia(
        noticia,
        [noticia, otra]
    )

    assert resultado["total_grupos"] == 2

    assert resultado["posibles_copias"] == 1

    assert resultado["confirmacion_independiente"] is False

    print("[OK] Clasificacion y contraste de fuentes")


# COMPROBAR CALENDARIO BURSÁTIL

def comprobar_calendario():

    from services.calendar_data import (
        obtener_calendario_mercado
    )

    # Sábado: el mercado debe estar cerrado

    momento = datetime(
        2026, 12, 12, 12, 0,
        tzinfo=timezone.utc
    )

    resultado = obtener_calendario_mercado(
        "XAMS",
        ahora=momento
    )

    assert resultado["abierto"] is False

    apertura = datetime.fromisoformat(
        resultado["proxima_apertura"]
    )

    assert apertura.weekday() == 0

    assert apertura.date() == date(
        2026, 12, 14
    )

    print("[OK] Calendario bursatil y fines de semana")


# COMPROBAR CALENDARIO ECONÓMICO

def comprobar_calendario_economico():

    from services.economic_calendar import (
        obtener_calendario_economico
    )

    def calendario_simulado(
        organismo,
        ahora,
        limite_fecha
    ):

        if organismo == "FED":

            return [{

                "nombre": "Reunion de prueba",

                "fecha": "2026-12-15",

                "impacto": "Alto",

                "hora_confirmada": False,

                "organismo": "FED"
            }]

        if organismo == "BLS":

            return [{

                "nombre": "Inflacion de prueba",

                "fecha": "2026-12-14T14:30:00+01:00",

                "impacto": "Alto",

                "hora_confirmada": True,

                "organismo": "BLS"
            }]

        return []

    with patch(

        "services.economic_calendar.descargar_calendario",

        side_effect=calendario_simulado

    ):

        resultado = obtener_calendario_economico()

    assert len(resultado["eventos"]) == 2

    assert resultado["eventos"][0]["organismo"] == "BLS"

    assert resultado["eventos"][1]["organismo"] == "FED"

    print("[OK] Ordenacion del calendario economico")


# COMPROBAR RENDIMIENTOS DEL RADAR

def comprobar_oportunidades():

    from analysis.opportunities import analizar_activo

    hoy = datetime.now(
        ZONA_HORARIA
    ).date()

    fechas = []

    for i in range(400):

        fecha = hoy - timedelta(days=i)

        if fecha.weekday() < 5:

            fechas.append(fecha.isoformat())

    fechas = sorted(fechas)[-260:]

    precios = {

        fecha: 100 + i * 0.2

        for i, fecha in enumerate(fechas)
    }

    referencia = {

        fecha: 100 + i * 0.1

        for i, fecha in enumerate(fechas)
    }

    cambios = {

        fecha: 1.10

        for fecha in fechas
    }

    with patch(

        "analysis.opportunities.obtener_cierres",

        return_value=precios

    ):

        resultado = analizar_activo(

            "TEST",

            ("Empresa de prueba", "Accion", "USD"),

            referencia,

            cambios
        )

    assert resultado["rendimiento_semana"] > 0

    assert resultado["rendimiento_mes"] > 0

    assert resultado["rendimiento_trimestre"] > 0

    assert resultado["rendimiento_anual"] > 0

    assert resultado["divisa_rendimientos"] == "EUR"

    assert resultado["divisa"] == "USD"

    assert resultado["ultimo_precio_historico"] == (
        precios[fechas[-1]]
    )

    print("[OK] Rendimientos historicos del radar")


# COMPROBAR ALMACENAMIENTO DEL RADAR

def comprobar_radar():

    from database import storage

    from database.daily_radar import (
        guardar_radar,
        consultar_radar
    )

    with TemporaryDirectory() as carpeta:

        ruta = Path(carpeta)

        with patch.object(

            storage, "CARPETA_DATOS", ruta

        ), patch.object(

            storage, "RUTA_DB", ruta / "test.db"

        ):

            fecha = "2026-01-01"

            guardar_radar(
                fecha,
                {"activo": "EMPRESA_A"}
            )

            guardar_radar(
                fecha,
                {"activo": "EMPRESA_B"}
            )

            resultado = consultar_radar(fecha)

            assert resultado["activo"] == "EMPRESA_A"

    print("[OK] Almacenamiento diario de !intact")


# COMPROBAR VALIDACIÓN Y RECUPERACIÓN DEL RADAR

def comprobar_radar_diario():

    from database import storage
    from database import daily_radar

    ahora = datetime(2026, 1, 1, 12, tzinfo=ZONA_HORARIA)
    hoy = ahora.date().isoformat()

    informe = {

        "fecha_generacion": ahora.isoformat(),

        "oportunidades": {

            "destacado": None,

            "activos_analizados": 13,

            "activos_totales": 13,

            "errores": [],

            "evaluaciones_pendientes": []
        },

        "fundamentales": None,

        "analisis_ia": None,

        "evidencias": [],

        "errores": []
    }

    with TemporaryDirectory() as carpeta:

        ruta = Path(carpeta)

        with (
            patch.object(storage, "CARPETA_DATOS", ruta),
            patch.object(storage, "RUTA_DB", ruta / "test.db"),
            patch.object(daily_radar, "datetime", wraps=datetime) as reloj,
        ):
            reloj.now.return_value = ahora

            # SIMULAR UN INFORME INCOMPLETO

            incompleto = {

                **informe,

                "oportunidades": {

                    **informe["oportunidades"],

                    "activos_analizados": 5
                }
            }

            with patch.object(

                daily_radar,

                "generar_informe",

                return_value=incompleto

            ):

                try:

                    daily_radar.obtener_radar_diario()

                except RuntimeError:

                    pass

                else:

                    raise AssertionError(
                        "Se ha aceptado un radar incompleto"
                    )

            assert daily_radar.consultar_radar(hoy) is None

            # SIMULAR UNA COPIA ALMACENADA NO VÁLIDA

            daily_radar.guardar_radar(
                hoy,
                {"contenido": "invalido"}
            )

            # GENERAR UN INFORME VÁLIDO

            with patch.object(

                daily_radar,

                "generar_informe",

                return_value=informe

            ) as generar:

                primero = (
                    daily_radar.obtener_radar_diario()
                )

                segundo = (
                    daily_radar.obtener_radar_diario()
                )

                assert primero["desde_cache"] is False

                assert segundo["desde_cache"] is True

                assert generar.call_count == 1

                assert primero["oportunidades"] == (
                    segundo["oportunidades"]
                )

    print("[OK] Validacion y recuperacion del radar diario")


# COMPROBAR LÍMITES DE DISCORD

def comprobar_embeds():

    import discord

    from ui.embed_utils import dividir_embed

    embed = discord.Embed(
        title="Informe de prueba"
    )

    # GENERAR UN INFORME DEMASIADO LARGO

    for i in range(30):

        embed.add_field(

            name=f"Campo {i}",

            value="A" * 400,

            inline=False
        )

    embed.add_field(

        name="Campo largo",

        value=("B" * 700) + "\n" + ("C" * 700),

        inline=False
    )

    paginas = dividir_embed(embed)

    assert len(paginas) > 1

    for pagina in paginas:

        assert len(pagina) <= 5900

        assert len(pagina.fields) <= 25

        for campo in pagina.fields:

            assert 0 < len(campo.value) <= 1024

            assert len(campo.name) <= 256

    # COMPROBAR QUE NO SE PIERDEN CAMPOS

    valores = [

        campo.value

        for pagina in paginas

        for campo in pagina.fields
    ]

    assert len(valores) == 32

    assert valores[:30] == ["A" * 400] * 30

    assert valores[30:] == [
        "B" * 700,
        "C" * 700
    ]

    print("[OK] Division de informes de Discord")


# COMPROBAR DISEÑO DEL RADAR SIN CANDIDATOS

def comprobar_diseno_radar():

    from ui.radar_embed import crear_radar_embed

    ahora = datetime.now(ZONA_HORARIA)

    informe = {

        "fecha_radar": ahora.date().isoformat(),

        "fecha_generacion": ahora.isoformat(),

        "oportunidades": {

            "destacado": None,

            "activos_analizados": 13,

            "activos_totales": 13
        },

        "analisis_ia": None,

        "evidencias": [],

        "errores": [],

        "desde_cache": False
    }

    embed = crear_radar_embed(informe)

    nombres = [
        campo.name
        for campo in embed.fields
    ]

    assert any(
        "Sin activo destacado" in nombre
        for nombre in nombres
    )

    assert not any(
        "Analisis incompleto" in nombre
        or "Análisis incompleto" in nombre
        for nombre in nombres
    )

    print("[OK] Diseno del radar sin candidatos")


# EJECUTAR TODAS LAS COMPROBACIONES

def comprobar_proyecto():

    print("\nWORLDMARKET AI - DIAGNOSTICO\n")

    comprobar_sintaxis()

    comprobar_importaciones()

    comprobar_calculos()

    comprobar_predicciones()

    comprobar_noticias()

    comprobar_fuentes()

    comprobar_calendario()

    comprobar_calendario_economico()

    comprobar_oportunidades()

    comprobar_radar()

    comprobar_radar_diario()

    comprobar_embeds()

    comprobar_diseno_radar()

    print("\nTODAS LAS COMPROBACIONES SUPERADAS")


if __name__ == "__main__":
    entorno_pruebas = {
        "DISCORD_TOKEN": "token-de-prueba",
        "OWNER_ID": "42",
        "OLLAMA_URL": "http://127.0.0.1:1",
        "OLLAMA_MODEL": "modelo-de-prueba",
    }
    with patch.dict("os.environ", entorno_pruebas), patch("dotenv.load_dotenv", return_value=False):
        comprobar_proyecto()
