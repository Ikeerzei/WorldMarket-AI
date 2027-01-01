"""Comprobaciones generales del proyecto con datos simulados."""

import importlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch


RAIZ = Path(__file__).resolve().parent.parent
CARPETAS = ("ai", "analysis", "app", "database", "services", "tests", "tools", "ui")


class PruebasDiagnostico(TestCase):
    def test_sintaxis_de_todos_los_archivos(self):
        archivos = [RAIZ / "main.py", *(a for carpeta in CARPETAS for a in (RAIZ / carpeta).rglob("*.py"))]
        self.assertGreater(len(archivos), len(CARPETAS))
        for archivo in archivos:
            with self.subTest(archivo=str(archivo.relative_to(RAIZ))):
                compile(archivo.read_text(encoding="utf-8-sig"), str(archivo), "exec")

    def test_comandos_registrados(self):
        entorno = {
            "DISCORD_TOKEN": "token-de-prueba", "OWNER_ID": "42",
            "OLLAMA_URL": "http://127.0.0.1:1", "OLLAMA_MODEL": "modelo-de-prueba",
        }
        with patch.dict("os.environ", entorno), patch("dotenv.load_dotenv", return_value=False):
            bot = importlib.import_module("main").bot
        self.assertEqual({comando.name for comando in bot.commands}, {"act", "intact", "ayuda"})
        self.assertIs(bot.get_command("help"), bot.get_command("ayuda"))

    def test_noticias(self):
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

    def test_fuentes(self):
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
            "fuente": "The Guardian Business",
            "enlace": "https://example.com/noticia2"
        }

        resultado = evaluar_evidencia(
            noticia,
            [noticia, otra]
        )

        assert resultado["total_grupos"] == 2

        assert resultado["posibles_copias"] == 1

        assert resultado["confirmacion_independiente"] is False

    def test_calendario_economico(self):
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

    def test_embeds(self):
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
