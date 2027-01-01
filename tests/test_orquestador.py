"""El orquestador: qué encargo da a cada mensaje y cómo lo recibe Claude Code."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import orquestador, proceso
from app.actividad import CATEGORIAS


AJUSTES = json.loads((proceso.RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))


class PruebasDecision(TestCase):
    def decidir(self, mensaje, anterior=None):
        encargo = orquestador.decidir(mensaje, anterior)
        return encargo and encargo["tareas"]

    def test_reconoce_de_que_va_cada_mensaje(self):
        tareas = {clave: tarea.titulo for clave, tarea in orquestador.TAREAS.items()}
        for mensaje, *esperadas in (
            ("Arregla el botón de la ventana", "diseno", "fallo"),
            ("sí, guarda los cambios y SÚBELO a github, ¿cuál sería el siguiente paso?", "git"),
            ("cambia la fuente del NAV, el proveedor no responde", "datos", "fallo"),
            ("los textos de Qwen salen flojos, mejóralos", "ia"),
            ("añade un comando !comparar", "discord"),
            ("actualiza el README", "docs"),
            ("corrige main.py", "fallo"), ("sube los cambios a main", "git"), ("publícalo", "git"), ("vale, guárdalo", "git"),
            ("Sí, publícala", "git"), ("súbelas", "git"), ("puedes guardarla", "git"), ("Sí, súbelos", "git"),
            ("busca en internet alternativas de calendario", "investigar"),
        ):
            with self.subTest(mensaje=mensaje):
                self.assertEqual(self.decidir(mensaje), [tareas[clave] for clave in esperadas])

    def test_una_pregunta_no_reparte_herramientas_para_cambiar_nada(self):
        for mensaje in ("¿Qué hace el botón de maximizar?", "por qué el fondo tiene un valor al día", "explícame el registro"):
            encargo = orquestador.decidir(mensaje)
            self.assertEqual((encargo["tareas"], encargo["usa"]), (["Responder una pregunta"], ["Leer", "Buscar", "Otros"]), mensaje)
        for mensaje in ("¿Por qué sube el fondo?", "¿cuándo publica la Fed el acta?", "¿dónde guarda el bot los datos?", "y cómo cambia el euro"):
            self.assertEqual(self.decidir(mensaje), ["Responder una pregunta"], mensaje)
        for mensaje in ("¿puedes cambiar el color de la ventana?", "¿por qué no arreglas la ventana?"):
            self.assertIn("Escribir", orquestador.decidir(mensaje)["usa"], mensaje)

    def test_un_vale_sigue_con_el_encargo_anterior(self):
        anterior = {**orquestador.decidir("cambia el diseño"), "momento": "x", "sesion": "y"}
        for mensaje in ("vale, hazlo", "sigue", "perfecto"):
            encargo = orquestador.decidir(mensaje, anterior)
            self.assertEqual((encargo["tareas"], encargo["sigue"]), (anterior["tareas"], True))
            self.assertNotIn("sesion", encargo)
            self.assertIn("(continuación)", orquestador.redactar(encargo))
        self.assertEqual(self.decidir("hazlo"), ["Tarea general"])
        for previo in ("¿Qué opinas del diseño?", "/jornada inicio", "/validar"):  # Sin esto heredaría «No cambies archivos».
            encargo = orquestador.decidir("vale, hazlo", orquestador.decidir(previo))
            self.assertEqual((encargo["tareas"], encargo["sigue"]), (["Tarea general"], False), previo)

    def test_las_ordenes_y_los_avisos_automaticos(self):
        self.assertEqual(self.decidir("/jornada inicio"), ["Empezar la jornada"])
        self.assertEqual(self.decidir("/jornada fin"), ["Guardar y publicar"])
        self.assertEqual(self.decidir("/validar"), ["Validar el cambio"])
        self.assertEqual(self.decidir("/code-review"), ["Tarea general"])  # No puede contar contra el encargo anterior.
        self.assertEqual(self.decidir("<- arregla esa ventana"), ["Arreglar un fallo", "Diseño de la aplicación"])
        for mensaje in ("", "  \n", "<task-notification>fallo</task-notification>", "[SYSTEM NOTIFICATION] error"):
            self.assertIsNone(self.decidir(mensaje), mensaje)

    def test_nunca_lo_asigna_todo_y_el_encargo_es_corto(self):
        todo = "arregla el diseño, github, EODHD, Qwen, Discord, el README y busca en internet"
        for mensaje in (todo, "hola", "cambia la fuente"):
            encargo = orquestador.decidir(mensaje)
            self.assertLessEqual(len(encargo["tareas"]), orquestador.MAX_TAREAS)
            self.assertLess(len(encargo["usa"]), len(orquestador.HERRAMIENTAS))
            self.assertLess(len(orquestador.redactar(encargo)), 800)
        for tarea in (*orquestador.TAREAS.values(), *orquestador.ORDENES.values(), orquestador.PREGUNTA, orquestador.GENERAL):
            self.assertLessEqual(set(tarea.usa), set(CATEGORIAS))
            self.assertLessEqual(len(tarea.guia), 80)  # Dos líneas en la ventana.
        self.assertLessEqual(len(orquestador.COMUN), 80)


class PruebasAviso(TestCase):
    def setUp(self):
        self.carpeta = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(proceso, "CARPETA", self.carpeta))

    def atender(self, mensaje, sesion="una"):
        salida = io.StringIO()
        orquestador.atender(io.BytesIO(json.dumps({"session_id": sesion, "prompt": mensaje}).encode()), salida)
        return json.loads(salida.getvalue())["hookSpecificOutput"] if salida.getvalue() else None

    def test_entrega_el_encargo_y_lo_anota_sin_el_mensaje(self):
        respuesta = self.atender("arregla la ventana, mi clave es hunter2")
        self.assertEqual(respuesta["hookEventName"], "UserPromptSubmit")
        self.assertIn("Arreglar un fallo", respuesta["additionalContext"])
        self.assertIsNone(self.atender("<task-notification>x"))
        self.atender("actualiza el README", "otra")
        self.assertIn("Diseño de la aplicación", orquestador.ultimo("una")["tareas"])
        self.assertEqual(orquestador.ultimo("otra")["tareas"], ["Documentación"])
        self.assertIsNone(orquestador.ultimo("ninguna"))
        self.assertNotIn("hunter2", orquestador.ruta().read_text(encoding="utf-8") + respuesta["additionalContext"])

    def test_los_archivos_danados_o_llenos_no_lo_detienen(self):
        orquestador.ruta().write_text('rota\n[1]\n{}\n{"momento": "ayer"}\n' + "[" * 100_000 + "\n", encoding="utf-8")
        self.assertIsNone(orquestador.ultimo("una"))
        with patch.object(orquestador, "MAX_ENCARGOS", 6):
            for _ in range(15):
                self.assertIsNotNone(self.atender("arregla la ventana"))
            self.assertLessEqual(len(orquestador._leer()), 6)
        orquestador.ruta().unlink()
        orquestador.ruta().mkdir()
        self.assertIsNotNone(self.atender("arregla la ventana"))

    def test_el_aviso_configurado_existe_y_nunca_detiene_un_mensaje(self):
        aviso = AJUSTES["hooks"]["UserPromptSubmit"][0]["hooks"][0]
        self.assertIn(".claude/hooks/orquestador.py", aviso["command"])
        self.assertTrue(aviso["command"].endswith("|| exit 1"))  # Si falta el archivo, Python sale con 2, que lo bloquearía.
        self.assertNotIn("onFailure", aviso)
        guion = (
            "import runpy, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from app import proceso; "
            "proceso.CARPETA = Path(sys.argv[2]); runpy.run_path(sys.argv[1] + '/.claude/hooks/orquestador.py', run_name='__main__')"
        )
        for entrada, codigo in (('{"session_id": "s", "prompt": "arregla la ventana"}', 0), ("no es json", 1), ("[]", 1), ("", 1)):
            with self.subTest(entrada=entrada):
                resultado = subprocess.run(
                    [sys.executable, "-c", guion, str(proceso.RAIZ), str(self.carpeta)], input=entrada, capture_output=True, text=True, timeout=30,
                    encoding="utf-8", env={**os.environ, "PYTHONUTF8": "0"},
                )
                self.assertEqual(resultado.returncode, codigo)
                if codigo:
                    self.assertIn("El orquestador no ha podido", resultado.stderr)
                else:
                    self.assertIn("Diseño de la aplicación", json.loads(resultado.stdout)["hookSpecificOutput"]["additionalContext"])
