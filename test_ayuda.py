import asyncio
import importlib
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, PropertyMock, patch

import discord
from discord.ext import commands


async def no_ejecutar(ctx):
    raise AssertionError("Se ejecutó un comando mientras se construía la ayuda")


class PruebasAyuda(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.propietario = 42
        entorno = {
            "DISCORD_TOKEN": "token-de-prueba",
            "OWNER_ID": str(cls.propietario),
            "OLLAMA_URL": "http://127.0.0.1:1",
            "OLLAMA_MODEL": "modelo-de-prueba",
        }
        with patch.dict("os.environ", entorno), patch("dotenv.load_dotenv", return_value=False):
            cls.main = importlib.import_module("main")

    async def invocar(self, contenido="!ayuda", *, autor=None, servidor=False, error_md=None):
        bot = self.main.bot
        envio_canal = AsyncMock()
        envio_directo = AsyncMock(side_effect=error_md)
        mensaje = SimpleNamespace(
            content=contenido,
            author=SimpleNamespace(id=self.propietario if autor is None else autor, send=envio_directo),
            guild=object() if servidor else None,
            attachments=[],
            _state=None,
        )
        with (
            patch.object(type(bot), "user", new_callable=PropertyMock, return_value=SimpleNamespace(id=1)),
            patch.object(commands.Context, "send", envio_canal),
        ):
            ctx = await bot.get_context(mensaje)
            self.assertTrue(ctx.valid, contenido)
            await ctx.command.invoke(ctx)
        return envio_canal, envio_directo

    def registrar(self, comando):
        self.main.bot.add_command(comando)
        self.addCleanup(self.main.bot.remove_command, comando.name)
        return comando

    def campos(self, envio):
        return [campo for llamada in envio.await_args_list for campo in llamada.kwargs["embed"].fields]

    async def test_propietario_con_lista_privada_y_metadatos_reales(self):
        canal, directo = await self.invocar(servidor=True)
        canal.assert_not_awaited()
        directo.assert_awaited_once()
        embed = directo.await_args.kwargs["embed"]
        self.assertIn("WorldMarket AI", embed.title)
        self.assertIn("3", embed.footer.text)
        campos = embed.fields
        self.assertEqual([campo.name.split()[0] for campo in campos], ["!act", "!ayuda", "!intact"])
        for campo, nombre in zip(campos, ("act", "ayuda", "intact")):
            self.assertEqual(campo.value, self.main.bot.get_command(nombre).brief)

    async def test_usuario_ajeno_no_recibe_respuesta(self):
        for servidor in (False, True):
            with self.subTest(servidor=servidor):
                canal, directo = await self.invocar(autor=99, servidor=servidor)
                canal.assert_not_awaited()
                directo.assert_not_awaited()

    async def test_md_bloqueado_no_publica_la_ayuda(self):
        error = discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "DM cerrado")
        canal, directo = await self.invocar(servidor=True, error_md=error)
        directo.assert_awaited_once()
        canal.assert_awaited_once_with("No he podido enviarte el mensaje directo.")

    async def test_responde_durante_analisis_sin_llamadas_externas(self):
        with ExitStack() as contextos:
            for destino in (
                "main.generar_informe",
                "main.obtener_radar_diario",
                "ai.ollama_client.analizar_con_ia",
                "requests.sessions.Session.request",
                "sqlite3.connect",
            ):
                vigilado = contextos.enter_context(patch(destino, side_effect=AssertionError(destino)))
                self.addCleanup(vigilado.assert_not_called)

            async with self.main.bloqueo_analisis:
                canal, directo = await asyncio.wait_for(self.invocar(), timeout=1)
                self.assertTrue(self.main.bloqueo_analisis.locked())
        canal.assert_awaited_once()
        directo.assert_not_awaited()

    async def test_registra_nuevos_comandos_y_refleja_sus_metadatos(self):
        async def consulta(ctx, codigo: str, limite: int = 13, filtro: str | None = None):
            await no_ejecutar(ctx)

        comando = self.registrar(commands.Command(
            consulta,
            name="consulta_demo",
            aliases=["cd"],
            brief="Descripción inicial",
            extras={"titulo_ayuda": "Consulta de prueba", "ejemplo_ayuda": "!consulta_demo ABC"},
        ))
        self.assertIs(self.main.bot.get_command("cd"), comando)
        canal, _ = await self.invocar()
        campos = self.campos(canal)
        self.assertEqual(len(campos), 4)
        self.assertEqual(canal.await_args.kwargs["embed"].footer.text, "Comandos disponibles · 4")
        campo = next(campo for campo in campos if campo.name.startswith("!consulta_demo "))
        self.assertIn("Descripción inicial", campo.value)
        self.assertIn("!consulta_demo <codigo> [limite] [filtro]", campo.value)
        self.assertIn("`!consulta_demo ABC`", campo.value)
        self.assertNotIn("13", campo.value)

        comando.brief = "Descripción cambiada"
        comando.usage = "[criterio]"
        canal, _ = await self.invocar()
        campo = next(campo for campo in self.campos(canal) if campo.name.startswith("!consulta_demo "))
        self.assertIn("Descripción cambiada", campo.value)
        self.assertIn("!consulta_demo [criterio]", campo.value)

    async def test_omite_restringidos_sin_evaluar_checks_y_muestra_subcomandos_visibles(self):
        comprobar_permiso = AsyncMock(side_effect=AssertionError("No se debe evaluar el permiso"))
        for nombre, opciones in (
            ("oculto", {"hidden": True}),
            ("desactivado", {"enabled": False}),
            ("restringido", {"checks": [comprobar_permiso]}),
        ):
            self.registrar(commands.Command(
                no_ejecutar, name=nombre, extras={"titulo_ayuda": "Prueba"}, **opciones
            ))
        self.registrar(commands.Command(no_ejecutar, name="interno"))
        self.registrar(commands.Command(no_ejecutar, name="sin_titulo", extras={"titulo_ayuda": None}))
        self.registrar(commands.Command(no_ejecutar, name="titulo_invalido", extras={"titulo_ayuda": 123}))
        grupo = self.registrar(commands.Group(no_ejecutar, name="grupo_demo"))
        grupo.add_command(commands.Command(no_ejecutar, name="detalle", extras={"titulo_ayuda": "Detalle"}))
        privado = self.registrar(commands.Group(no_ejecutar, name="grupo_privado", hidden=True))
        privado.add_command(commands.Command(no_ejecutar, name="hijo", extras={"titulo_ayuda": "Hijo"}))

        class GrupoRestringido(commands.Cog):
            async def cog_check(self, ctx):
                return await comprobar_permiso(ctx)

            @commands.command(extras={"titulo_ayuda": "Parte de un grupo restringido"})
            async def reservado(self, ctx):
                await no_ejecutar(ctx)

        cog = GrupoRestringido()
        await self.main.bot.add_cog(cog)
        self.addAsyncCleanup(self.main.bot.remove_cog, cog.qualified_name)

        canal, _ = await self.invocar()
        campos = self.campos(canal)
        self.assertEqual([campo.name.split(" · ")[0] for campo in campos], [
            "!act", "!ayuda", "!grupo_demo detalle", "!intact"
        ])
        self.assertEqual(campos[2].value, "Sin descripción disponible.")
        comprobar_permiso.assert_not_called()

    async def test_limites_de_campos_y_longitud_total_con_varias_paginas(self):
        for numero in range(34):
            self.registrar(commands.Command(
                no_ejecutar,
                name=f"demo_{numero:02d}",
                brief="🌍" * 1700 if numero >= 26 else "Descripción de prueba",
                extras={"titulo_ayuda": "🌍" * 400 if numero >= 26 else "Demo"},
            ))
        canal, _ = await self.invocar()
        paginas = [llamada.kwargs["embed"] for llamada in canal.await_args_list]
        self.assertGreater(len(paginas), 2)
        self.assertEqual(len(paginas[0].fields), 25)
        self.assertEqual(len(self.campos(canal)), 37)

        def longitud(texto):
            return len(texto.encode("utf-16-le")) // 2

        for pagina in paginas:
            texto = pagina.title + (pagina.description or "") + pagina.footer.text
            self.assertEqual(pagina.footer.text, "Comandos disponibles · 37")
            self.assertLessEqual(longitud(pagina.title), 256)
            self.assertLessEqual(longitud(pagina.description or ""), 4096)
            self.assertLessEqual(longitud(pagina.footer.text), 2048)
            self.assertLessEqual(len(pagina.fields), 25)
            for campo in pagina.fields:
                self.assertLessEqual(longitud(campo.name), 256)
                self.assertLessEqual(longitud(campo.value), 1024)
                texto += campo.name + campo.value
            self.assertLessEqual(longitud(texto), 6000)

    async def test_consultas_financieras_conservan_permiso_bloqueo_y_servicio(self):
        for nombre, servicio in (("act", "generar_informe"), ("intact", "obtener_radar_diario")):
            with self.subTest(comando=nombre), patch.object(self.main, servicio) as consulta:
                canal, _ = await self.invocar(f"!{nombre}", autor=99)
                canal.assert_not_awaited()

                async with self.main.bloqueo_analisis:
                    canal, _ = await self.invocar(f"!{nombre}")
                canal.assert_awaited_once_with("⏳ Ya hay un análisis en curso.")
                consulta.assert_not_called()

                diseno = "crear_embed" if nombre == "act" else "crear_radar_embed"
                with (
                    patch.object(commands.Context, "typing"),
                    patch.object(self.main, diseno) as crear_embed,
                    patch.object(self.main, "enviar_informe", new_callable=AsyncMock) as enviar,
                ):
                    canal, _ = await self.invocar(f"!{nombre}")
                consulta.assert_called_once_with()
                crear_embed.assert_called_once_with(consulta.return_value)
                enviar.assert_awaited_once()
