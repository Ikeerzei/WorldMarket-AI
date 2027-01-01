import asyncio
import importlib
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, PropertyMock, patch

import aiohttp
import discord
from discord.ext import commands


async def no_ejecutar(ctx):
    raise AssertionError("Se ejecutó un comando mientras se construía la ayuda")


class PruebasAyuda(IsolatedAsyncioTestCase):
    canal_servidor = 123
    canal_privado = 456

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

    def test_owner_id_requiere_un_id_decimal_positivo(self):
        self.assertEqual(self.main.leer_owner_id(None), 0)
        self.assertEqual(self.main.leer_owner_id(""), 0)
        self.assertEqual(self.main.leer_owner_id("42"), 42)
        for invalido in ("cero", "-42", "0", "42.5"):
            with self.subTest(owner_id=invalido), self.assertRaisesRegex(SystemExit, "OWNER_ID"):
                self.main.leer_owner_id(invalido)

    async def invocar(self, contenido="!ayuda", *, autor=None, servidor=False, error_envio=None, dispatch=False):
        bot = self.main.bot
        enviar = AsyncMock(side_effect=error_envio)
        canal = SimpleNamespace(id=self.canal_servidor if servidor else self.canal_privado)
        abrir_md = AsyncMock(return_value=SimpleNamespace(id=self.canal_privado))
        estado = SimpleNamespace(
            allowed_mentions=bot.allowed_mentions,
            http=SimpleNamespace(send_message=enviar),
            create_message=lambda **_: object(),
        )
        usuario = discord.User(state=estado, data={
            "id": self.propietario if autor is None else autor,
            "username": "usuario-de-prueba",
            "discriminator": "0",
            "avatar": None,
        })
        mensaje = SimpleNamespace(
            content=contenido,
            author=usuario,
            channel=canal,
            guild=object() if servidor else None,
            attachments=[],
            _state=estado,
        )
        with (
            patch.object(type(bot), "user", new_callable=PropertyMock, return_value=SimpleNamespace(id=1)),
            patch.object(discord.User, "create_dm", abrir_md),
        ):
            ctx = await bot.get_context(mensaje)
            self.assertTrue(ctx.valid, contenido)
            if dispatch:
                await bot.invoke(ctx)
            else:
                await ctx.command.invoke(ctx)
        return enviar, abrir_md

    async def test_real_dispatch_case_insensitive_groups_subgroups_aliases_and_arguments(self):
        bot = self.main.bot
        llamadas = []

        @bot.group(name="case-root", aliases=["cr"], invoke_without_command=True)
        async def raiz(ctx):
            llamadas.append(("raiz",))

        @raiz.group(name="SubGroup", aliases=["sg"], invoke_without_command=True)
        async def subgrupo(ctx):
            llamadas.append(("subgrupo",))

        @subgrupo.command(name="Leaf", aliases=["lf"])
        async def hoja(ctx, *, texto):
            llamadas.append(("hoja", texto))

        self.addCleanup(bot.remove_command, "case-root")
        self.assertTrue(raiz.case_insensitive)
        self.assertTrue(subgrupo.case_insensitive)

        await self.invocar("!CaSe-RoOt sUbGrOuP lEaF MiXeD Argument", dispatch=True)
        await self.invocar("!CR SG LF Otra Mezcla", dispatch=True)
        await self.invocar("!CASE-ROOT", dispatch=True)
        self.assertEqual(llamadas, [
            ("hoja", "MiXeD Argument"),
            ("hoja", "Otra Mezcla"),
            ("raiz",),
        ])

    async def test_registered_root_commands_and_alias_accept_mixed_case(self):
        ejecutar = AsyncMock()
        with patch.object(self.main, "ejecutar_consulta", ejecutar):
            for contenido in ("!ACT", "!aCt", "!InTaCt"):
                await self.invocar(contenido)
        self.assertEqual(ejecutar.await_count, 3)
        for contenido in ("!AYUDA", "!HeLp"):
            envio, _ = await self.invocar(contenido)
            self.assertTrue(envio.await_count > 0)

    async def test_unknown_commands_and_normal_messages_are_not_dispatched(self):
        bot = self.main.bot
        for content in ("!comando_inexistente", "Una frase que menciona !act"):
            # Discord solo reconoce prefijos al comienzo del mensaje.
            estado = SimpleNamespace(allowed_mentions=bot.allowed_mentions, http=SimpleNamespace(send_message=AsyncMock()), create_message=lambda **_: object())
            usuario = discord.User(state=estado, data={"id": self.propietario, "username": "usuario", "discriminator": "0", "avatar": None})
            mensaje = SimpleNamespace(content=content, author=usuario, channel=SimpleNamespace(id=self.canal_privado), guild=None, attachments=[], _state=estado)
            with patch.object(type(bot), "user", new_callable=PropertyMock, return_value=SimpleNamespace(id=1)):
                contexto = await bot.get_context(mensaje)
                self.assertFalse(contexto.valid, content)
            estado.http.send_message.assert_not_awaited()

    def registrar(self, comando):
        self.main.bot.add_command(comando)
        self.addCleanup(self.main.bot.remove_command, comando.name)
        return comando

    def paginas(self, envio):
        return [
            discord.Embed.from_dict(embed)
            for llamada in envio.await_args_list
            for embed in llamada.kwargs["params"].payload["embeds"]
        ]

    def campos(self, envio):
        return [campo for pagina in self.paginas(envio) for campo in pagina.fields]

    async def test_propietario_recibe_la_ayuda_en_el_canal_del_servidor(self):
        envio, abrir_md = await self.invocar(servidor=True)
        envio.assert_awaited_once()
        self.assertEqual(envio.await_args.args, (self.canal_servidor,))
        abrir_md.assert_not_awaited()
        embed, = self.paginas(envio)
        self.assertIn("WorldMarket AI", embed.title)
        self.assertEqual(embed.footer.text, "3 comandos disponibles · WorldMarket AI")
        campos = embed.fields
        self.assertEqual([campo.name for campo in campos], [
            "📊 !act — Análisis del mercado",
            "📖 !ayuda / !help — Centro de ayuda",
            "🎯 !intact — Radar de inversiones",
        ])
        for campo, nombre in zip(campos, ("act", "ayuda", "intact")):
            self.assertEqual(campo.value, self.main.bot.get_command(nombre).brief)
            self.assertNotRegex(campo.value, r"(?i)yahoo|fidelity|ishares|blackrock|reuters|bloomberg")

    async def test_propietario_recibe_la_ayuda_en_la_misma_conversacion_privada(self):
        envio, abrir_md = await self.invocar()
        envio.assert_awaited_once()
        self.assertEqual(envio.await_args.args, (self.canal_privado,))
        abrir_md.assert_not_awaited()
        embed, = self.paginas(envio)
        self.assertEqual(embed.footer.text, "3 comandos disponibles · WorldMarket AI")

    async def test_alias_help_comparte_comando_embed_y_destino(self):
        bot = self.main.bot
        self.assertIsNone(bot.help_command)
        self.assertIs(bot.get_command("help"), bot.get_command("ayuda"))
        for servidor, destino in ((True, self.canal_servidor), (False, self.canal_privado)):
            with self.subTest(servidor=servidor):
                principal, _ = await self.invocar(servidor=servidor)
                envio, abrir_md = await self.invocar("!help", servidor=servidor)
                envio.assert_awaited_once()
                self.assertEqual(envio.await_args.args, (destino,))
                abrir_md.assert_not_awaited()
                self.assertEqual(
                    [pagina.to_dict() for pagina in self.paginas(envio)],
                    [pagina.to_dict() for pagina in self.paginas(principal)],
                )

    async def test_usuario_ajeno_no_recibe_respuesta(self):
        for servidor in (False, True):
            for comando in ("!ayuda", "!help"):
                with self.subTest(servidor=servidor, comando=comando):
                    envio, abrir_md = await self.invocar(comando, autor=99, servidor=servidor)
                    envio.assert_not_awaited()
                    abrir_md.assert_not_awaited()

    async def test_fallo_de_envio_sin_redireccion_ni_detalles_internos(self):
        detalle = "detalle interno de prueba"
        errores = (
            discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), detalle),
            discord.HTTPException(SimpleNamespace(status=500, reason="Internal Server Error"), detalle),
            aiohttp.ServerDisconnectedError(detalle),
            TimeoutError(detalle),
        )
        for servidor, destino in ((True, self.canal_servidor), (False, self.canal_privado)):
            for error in errores:
                with self.subTest(servidor=servidor, error=type(error).__name__):
                    with self.assertLogs("WorldMarketAI", level="WARNING") as registro:
                        envio, abrir_md = await self.invocar(servidor=servidor, error_envio=error)
                    envio.assert_awaited_once()
                    self.assertEqual(envio.await_args.args, (destino,))
                    abrir_md.assert_not_awaited()
                    self.assertNotIn(detalle, "\n".join(registro.output))

    async def test_responde_durante_analisis_sin_llamadas_externas(self):
        with ExitStack() as contextos:
            for destino in (
                "main.generar_informe_mercado",
                "main.obtener_radar_diario",
                "ai.ollama_client._solicitar_respuesta",
                "requests.sessions.Session.request",
                "sqlite3.connect",
            ):
                vigilado = contextos.enter_context(patch(destino, side_effect=AssertionError(destino)))
                self.addCleanup(vigilado.assert_not_called)

            for nombre, servicio, diseno in (
                ("act", "generar_informe_mercado", "crear_informe_mercado"),
                ("intact", "obtener_radar_diario", "crear_informe_radar"),
            ):
                iniciado = asyncio.Event()
                finalizar = asyncio.Event()

                async def simular_analisis(funcion):
                    iniciado.set()
                    await finalizar.wait()
                    return {"informe": "de prueba"}

                with (
                    self.subTest(comando=nombre),
                    patch.object(asyncio, "to_thread", side_effect=simular_analisis) as trabajo,
                    patch.object(commands.Context, "typing"),
                    patch.object(self.main, diseno),
                    patch.object(self.main, "mercado", AsyncMock()),
                    patch.object(self.main, "enviar_informe") as enviar_informe,
                ):
                    analisis = asyncio.create_task(self.invocar(f"!{nombre}", servidor=True))
                    try:
                        await asyncio.wait_for(iniciado.wait(), timeout=1)
                        self.assertTrue(self.main.bloqueo_analisis.locked())
                        self.assertIsNotNone(self.main.mensaje_en_curso)
                        for ayuda in ("!ayuda", "!help"):
                            envio, abrir_md = await asyncio.wait_for(self.invocar(ayuda, servidor=True), timeout=1)
                            envio.assert_awaited_once()
                            self.assertEqual(envio.await_args.args, (self.canal_servidor,))
                            abrir_md.assert_not_awaited()
                            embed, = self.paginas(envio)
                            self.assertEqual(embed.footer.text, "3 comandos disponibles · WorldMarket AI")
                        self.assertFalse(analisis.done())
                    finally:
                        finalizar.set()
                        await asyncio.wait_for(analisis, timeout=1)
                    trabajo.assert_awaited_once_with(getattr(self.main, servicio))
                    enviar_informe.assert_awaited_once()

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
        envio, _ = await self.invocar()
        campos = self.campos(envio)
        self.assertEqual(len(campos), 4)
        embed, = self.paginas(envio)
        self.assertEqual(embed.footer.text, "4 comandos disponibles · WorldMarket AI")
        campo = next(campo for campo in campos if campo.name.startswith("!consulta_demo "))
        self.assertIn("!consulta_demo / !cd", campo.name)
        self.assertIn("Descripción inicial", campo.value)
        self.assertIn("!consulta_demo <codigo> [limite] [filtro]", campo.value)
        self.assertIn("`!consulta_demo ABC`", campo.value)
        self.assertNotIn("13", campo.value)

        comando.brief = "Descripción cambiada"
        comando.usage = "[criterio]"
        envio, _ = await self.invocar()
        campo = next(campo for campo in self.campos(envio) if campo.name.startswith("!consulta_demo "))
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

        envio, _ = await self.invocar()
        campos = self.campos(envio)
        self.assertEqual([campo.name.split(" — ")[0] for campo in campos], [
            "📊 !act", "📖 !ayuda / !help", "!grupo_demo detalle", "🎯 !intact"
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
        envio, abrir_md = await self.invocar(servidor=True)
        paginas = self.paginas(envio)
        abrir_md.assert_not_awaited()
        self.assertEqual([llamada.args for llamada in envio.await_args_list], [(self.canal_servidor,)] * len(paginas))
        self.assertGreater(len(paginas), 2)
        self.assertEqual(len(paginas[0].fields), 25)
        self.assertEqual(len(self.campos(envio)), 37)

        def longitud(texto):
            return len(texto.encode("utf-16-le")) // 2

        for pagina in paginas:
            texto = pagina.title + (pagina.description or "") + pagina.footer.text
            self.assertEqual(pagina.footer.text, "37 comandos disponibles · WorldMarket AI")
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
        for nombre, servicio in (("act", "generar_informe_mercado"), ("intact", "obtener_radar_diario")):
            with self.subTest(comando=nombre), patch.object(self.main, servicio) as consulta:
                envio, abrir_md = await self.invocar(f"!{nombre}", autor=99)
                envio.assert_not_awaited()
                abrir_md.assert_not_awaited()

                async with self.main.bloqueo_analisis:
                    envio, abrir_md = await self.invocar(f"!{nombre}")
                envio.assert_awaited_once()
                self.assertEqual(envio.await_args.args, (self.canal_privado,))
                self.assertEqual(envio.await_args.kwargs["params"].payload["content"], "⏳ Ya hay un análisis en curso.")
                abrir_md.assert_not_awaited()
                consulta.assert_not_called()

                diseno = "crear_informe_mercado" if nombre == "act" else "crear_informe_radar"
                with (
                    patch.object(commands.Context, "typing"),
                    patch.object(self.main, diseno) as crear_embed,
                    patch.object(self.main, "mercado", AsyncMock()) as mercado,
                    patch.object(self.main, "enviar_informe", new_callable=AsyncMock) as enviar,
                ):
                    await self.invocar(f"!{nombre}")
                    self.assertIsNone(self.main.mensaje_en_curso)
                mercado.anadir.assert_awaited_once_with(crear_embed.return_value)
                self.assertEqual(mercado.seguir.await_args.args[0], nombre)
                self.assertIs(mercado.seguir.await_args.args[2], enviar.return_value)
                self.assertIsNone(self.main.mensaje_en_curso)
                consulta.assert_called_once_with()
                crear_embed.assert_called_once_with(consulta.return_value)
                enviar.assert_awaited_once()

    async def test_el_mensaje_solo_se_puede_cancelar_mientras_se_analiza(self):
        en_curso = []

        async def enviar(*_):
            en_curso.append(self.main.mensaje_en_curso)
            return []  # Un informe que no cabe se manda como archivo: no hay tarjetas que actualizar.

        with (
            patch.object(self.main, "generar_informe_mercado", side_effect=lambda: en_curso.append(self.main.mensaje_en_curso)),
            patch.object(self.main, "crear_informe_mercado"),
            patch.object(commands.Context, "typing"),
            patch.object(self.main, "mercado", AsyncMock()) as mercado,
            patch.object(self.main, "enviar_informe", side_effect=enviar),
        ):
            await self.invocar("!act")
        self.assertIsNotNone(en_curso[0])
        self.assertIsNone(en_curso[1])
        mercado.seguir.assert_not_awaited()
