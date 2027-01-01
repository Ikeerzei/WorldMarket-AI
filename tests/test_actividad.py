"""Lo que enseña «Claude Actions», leído de registros como los de Claude Code."""

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import actividad, orquestador, proceso
from app.actividad import PRINCIPAL, Actividad, categoria, describir


INICIO = datetime(2027, 1, 1, 10, tzinfo=timezone.utc)


def mensaje(tipo, contenido, segundos=0, **campos):
    return {
        "type": tipo, "timestamp": (INICIO + timedelta(seconds=segundos)).isoformat().replace("+00:00", "Z"),
        "message": {"content": contenido, **campos},
    }


def usar(identificador, herramienta, segundos=0, **datos):
    bloque = {"type": "tool_use", "id": identificador, "name": herramienta, "input": datos}
    return mensaje("assistant", [bloque], segundos, stop_reason="tool_use")


def resultado(identificador, segundos=0, error=False):
    return mensaje("user", [{"type": "tool_result", "tool_use_id": identificador, "is_error": error}], segundos)


class ConRegistro(TestCase):
    def setUp(self):
        self.carpeta = Path(self.enterContext(TemporaryDirectory()))
        self.sesion = self.carpeta / "sesion.jsonl"
        self.actividad = Actividad(carpeta=self.carpeta)
        self.enterContext(patch.object(proceso, "CARPETA", self.carpeta / "datos"))

    def anotar(self, *entradas, ruta=None):
        with open(ruta or self.sesion, "a", encoding="utf-8") as archivo:
            archivo.writelines(json.dumps(entrada, separators=(",", ":")) + "\n" for entrada in entradas)

    def actualizar(self, segundos=0):
        return [(n.fase, n.accion.texto) for n in self.actividad.actualizar(INICIO + timedelta(seconds=segundos))]

    def paso_actual(self):
        estados = [estado for _, estado in self.actividad.plan]
        return estados.index("in_progress") + 1 if "in_progress" in estados else None

    def anotar_agente(self, *entradas, **ficha):
        carpeta = self.carpeta / "sesion" / "subagents"
        carpeta.mkdir(parents=True, exist_ok=True)
        datos = {"agentType": "auditor", "description": "Auditar el cambio", **ficha}
        (carpeta / "agent-1.meta.json").write_text(json.dumps(datos), encoding="utf-8")
        self.anotar(*entradas, ruta=carpeta / "agent-1.jsonl")


class PruebasActividad(ConRegistro):
    def test_sigue_una_accion_desde_que_empieza_hasta_que_termina(self):
        self.assertEqual(self.actualizar(), [])
        self.assertEqual(self.actividad.estado, "sin registros")
        self.anotar(mensaje("user", "Arregla esto"))
        self.assertEqual(self.actualizar(), [])
        self.assertEqual(self.actividad.estado, "pensando")
        self.anotar(usar("1", "Edit", 2, file_path="C:\\proyecto\\main.py"))
        self.assertEqual(self.actualizar(3), [("inicio", "Edita main.py")])
        self.assertEqual(self.actividad.estado, "trabajando")
        self.assertEqual(self.actividad.accion_de(PRINCIPAL).segundos(INICIO + timedelta(seconds=5)), 3)
        self.anotar(resultado("1", 6, error=True))
        self.assertEqual(self.actualizar(7), [("fin", "Edita main.py")])
        accion = self.actividad.recientes[-1]
        self.assertEqual((accion.error, accion.segundos(INICIO + timedelta(hours=1))), (True, 4))
        self.assertEqual(self.actividad.estado, "pensando")
        self.anotar(mensaje("assistant", [{"type": "text", "text": "Hecho"}], 9, stop_reason="end_turn"))
        self.actualizar(9)
        self.assertEqual(self.actividad.estado, "reposo")
        self.assertEqual(self.actividad.usos, {"Escribir": 1})

    def test_si_iker_lo_interrumpe_o_se_cierra_deja_de_trabajar(self):
        self.anotar(mensaje("user", [{"type": "text", "text": "[Request interrupted by user]"}]))
        self.actualizar()
        self.assertEqual(self.actividad.estado, "reposo")
        self.anotar(usar("1", "Bash", 1, description="Pruebas largas"))
        self.actualizar(11 * 60)
        self.assertEqual(self.actividad.estado, "trabajando")
        self.actualizar(13 * 60)
        self.assertEqual(self.actividad.estado, "reposo")
        self.assertIsNone(self.actividad.accion_de(PRINCIPAL))

    def test_los_agentes_tienen_sus_propias_acciones_y_desaparecen_al_terminar(self):
        self.anotar(usar("1", "Agent", description="Auditar el cambio"), resultado("1", 1))
        self.anotar_agente(usar("2", "Read", 2, file_path="/a/b.py"))
        self.assertEqual(self.actualizar(3)[-1], ("inicio", "Lee b.py"))
        agente = self.actividad.agentes["agent-1"]
        self.assertEqual((agente.nombre, agente.activo, agente.acciones), ("auditor", True, 1))
        self.assertEqual(self.actividad.accion_de("agent-1").texto, "Lee b.py")
        self.assertEqual(self.actividad.estado, "pensando")
        self.anotar(mensaje("assistant", [], 4, stop_reason="end_turn"))
        self.actualizar(4)
        self.assertEqual(self.actividad.estado, "esperando")
        self.anotar_agente(finished=True)
        self.actualizar(5)
        self.assertFalse(agente.activo)
        self.assertEqual((self.actividad.estado, self.actividad.en_curso), ("reposo", {}))

    def test_un_agente_callado_reaparece_si_sigue_trabajando(self):
        self.anotar(mensaje("user", "hola"))
        self.anotar_agente(usar("2", "Read", 1, file_path="a.py"))
        self.actualizar(2)
        self.actualizar(20 * 60)
        self.assertFalse(self.actividad.agentes["agent-1"].activo)
        self.anotar_agente(usar("3", "Read", 21 * 60, file_path="b.py"))
        self.assertEqual(self.actualizar(21 * 60), [("inicio", "Lee b.py")])
        self.assertTrue(self.actividad.agentes["agent-1"].activo)

    def test_un_agente_que_termino_antes_de_abrir_la_ventana_no_se_lee(self):
        self.anotar(mensaje("user", "hola"))
        self.anotar_agente(usar("2", "Read", file_path="/a/b.py"), finished=True)
        self.assertEqual(self.actualizar(), [])
        self.assertFalse(self.actividad.agentes["agent-1"].activo)

    def test_sigue_la_lista_de_tareas(self):
        plan = actividad.PLAN
        pasos = [{"content": f"Paso {n}", "status": "in_progress" if n == 1 else "pending"} for n in range(1, 5)]
        self.anotar(usar("1", plan, items=pasos))
        self.assertEqual(self.actualizar(), [])  # La lista no es una acción.
        self.assertEqual((self.paso_actual(), self.actividad.plan[0][0]), (1, "Paso 1"))
        self.anotar(usar("2", plan, advance=True))
        self.actualizar()
        self.assertEqual(self.paso_actual(), 2)
        self.anotar(usar("3", plan, done=[2, 3, 99, "x"], start=4))
        self.actualizar()
        self.assertEqual(self.paso_actual(), 4)
        self.assertEqual([estado for _, estado in self.actividad.plan], ["completed"] * 3 + ["in_progress"])
        self.anotar(usar("4", plan, advance=True))
        self.actualizar()
        self.assertIsNone(self.paso_actual())

    def test_lee_la_conversacion_entera_por_partes(self):
        with patch.object(actividad, "MAX_LECTURA", 100):
            self.anotar(*(usar(f"v{n}", "Bash", description=f"Acción {n}") for n in range(50)))
            self.assertEqual(self.actualizar()[-1], ("inicio", "Acción 49"))
        self.assertEqual(self.actividad.usos, {"Comandos": 50})
        self.assertEqual(len(self.actividad.recientes), 50)

    def test_un_mensaje_nuevo_empieza_otro_turno_y_olvida_lo_que_quedo_a_medias(self):
        self.anotar(mensaje("user", "uno"), usar("1", "Bash", 1, description="Se cortó"), mensaje("user", "dos", 60))
        self.actualizar(61)
        self.assertEqual(self.actividad.estado, "pensando")
        self.anotar(usar("2", "Read", 62, file_path="a.py"), resultado("2", 63))
        self.actualizar(70)
        resumen = self.actividad.resumen(INICIO + timedelta(seconds=70))
        self.assertEqual(resumen["turno"], {"segundos": 10, "acciones": 1})
        self.assertEqual([(a["texto"], a["estado"]) for a in resumen["recientes"]], [("Lee a.py", "hecha"), ("Se cortó", "sin final")])

    def test_el_resumen_cuenta_sin_repetir_y_nunca_incluye_contenidos(self):
        uso = {"output_tokens": 500, "input_tokens": 1, "cache_read_input_tokens": 90, "cache_creation_input_tokens": 9}
        edicion = usar("1", "Edit", 5, file_path="/x/a.py", new_string="secreto\nsecreto\n", old_string="secreto")
        for entrada in (edicion, usar("2", "Bash", 6, description="Pruebas", command="secreto")):  # Una respuesta, dos líneas.
            entrada["message"].update(id="m1", usage=uso, model="claude-x")
            self.anotar(entrada)
        self.anotar(resultado("1", 7), resultado("2", 8, error=True))
        self.actualizar(9)
        resumen = self.actividad.resumen(INICIO + timedelta(seconds=65))
        self.assertEqual(resumen["totales"], {"acciones": 2, "errores": 1, "tokens": 500})
        self.assertEqual((resumen["contexto"], resumen["modelo"]), (100, "claude-x"))
        self.assertEqual(resumen["minutos"][-2:], [[2, 1], [0, 0]])
        self.assertEqual(len(resumen["minutos"]), actividad.MINUTOS)
        self.assertEqual([(a["lineas"], a["estado"]) for a in resumen["recientes"]], [([0, 0], "error"), ([2, 1], "hecha")])
        self.assertEqual([c for c in resumen["categorias"] if c["usos"]], [
            {"nombre": "Escribir", "usos": 1, "errores": 0}, {"nombre": "Comandos", "usos": 1, "errores": 1}])
        self.assertNotIn("secreto", json.dumps(resumen))

    def test_cuenta_cuanto_se_ajusta_claude_al_encargo(self):
        def encargar(mensaje, segundos, sesion="sesion"):
            with patch.object(orquestador, "datetime", wraps=datetime) as reloj:
                reloj.now.return_value = INICIO + timedelta(seconds=segundos)
                orquestador.anotar(sesion, orquestador.decidir(mensaje))
        self.anotar(mensaje("user", "x"), usar("0", "WebSearch", 1))
        self.actualizar(2)
        self.assertIsNone(self.actividad.resumen()["encargo"])
        encargar("arregla la ventana", 5)
        encargar("actualiza el README", 6, sesion="otra")
        self.anotar(usar("1", "Edit", 7), usar("2", "Bash", 8), usar("3", "WebSearch", 9))
        self.anotar_agente(usar("a1", "WebFetch", 9))  # Lo que hace un agente no es de Claude.
        self.actualizar(10)
        encargo = self.actividad.resumen()["encargo"]
        self.assertEqual(set(encargo["tareas"]), {"Arreglar un fallo", "Diseño de la aplicación"})
        self.assertEqual((encargo["dentro"], encargo["fuera"]), (2, 1))  # La búsqueda anterior al encargo no cuenta.
        self.assertEqual(encargo["usos"], {"Escribir": 1, "Comandos": 1, "Internet": 1})
        self.anotar(usar("9", "Edit", 20), ruta=self.carpeta / "otra.jsonl")  # Otra conversación, con su propio encargo y sus cuentas.
        os.utime(self.sesion, (time.time() - 60,) * 2)
        self.actualizar(21)
        encargo = self.actividad.resumen()["encargo"]
        self.assertEqual((encargo["tareas"], encargo["usos"]), (["Documentación"], {"Escribir": 1}))
        os.utime(self.sesion, (time.time() + 60,) * 2)
        encargar("busca en internet alternativas", 12)
        self.actualizar(13)
        encargo = self.actividad.resumen()["encargo"]
        self.assertEqual((encargo["tareas"], encargo["dentro"], encargo["fuera"]), (["Investigar en internet"], 0, 0))
        orquestador.ruta().unlink()
        self.actualizar(14)
        self.assertIsNone(self.actividad.resumen()["encargo"])

    def test_cambia_a_la_conversacion_mas_reciente_y_empieza_de_cero(self):
        self.anotar(usar("1", "Bash", description="Una"))
        self.actualizar()
        otra = self.carpeta / "otra.jsonl"
        self.anotar(usar("2", "Read", file_path="/c.py"), ruta=otra)
        futuro = time.time() + 60
        os.utime(otra, (futuro, futuro))
        self.assertEqual(self.actualizar(), [("inicio", "Lee c.py")])
        self.assertEqual(self.actividad.usos, {"Leer": 1})

    def test_datos_hostiles_no_la_detienen_ni_la_desbordan(self):
        largo = "x" * 5000
        raro = usar("1", "Bash", 1, description=largo)
        raro["message"].update(id={"a": 1}, usage={"output_tokens": "muchos", "input_tokens": None}, model=["x"])
        self.anotar(raro, usar("2", "WebFetch", 2, url="https://[mal"), usar("3", actividad.PLAN, 3, items=[{"content": largo}] * 900))
        with open(self.sesion, "a", encoding="utf-8") as archivo:
            archivo.write('{"type":"user","message":' + "[" * 200_000 + "\n")
        self.anotar(usar("4", "Read", 4, file_path="fin.py"))
        self.assertEqual(self.actualizar()[-1], ("inicio", "Lee fin.py"))
        resumen = json.dumps(self.actividad.resumen(INICIO))
        self.assertLess(len(resumen), 20_000)
        self.assertEqual(self.actividad.recientes[1].texto, "Consulta una página")

    def test_lineas_a_medias_rotas_o_desconocidas_no_la_detienen(self):
        entera = json.dumps(usar("1", "Bash", description="Entera"), separators=(",", ":"))
        with open(self.sesion, "w", encoding="utf-8") as archivo:
            archivo.write('{"type":"otra cosa"}\n{"type":"user", rota\n[1]\n"type":"user"\n')
            archivo.write('{"type":"user","message":"texto","timestamp":"ayer"}\n{"type":"assistant","message":{"content":[3]}}\n')
            archivo.write(entera[:40])
        self.assertEqual(self.actualizar(), [])
        with open(self.sesion, "a", encoding="utf-8") as archivo:
            archivo.write(entera[40:] + "\n")
        self.assertEqual(self.actualizar(), [("inicio", "Entera")])


class PruebasEtiquetas(TestCase):
    def test_agrupa_las_herramientas(self):
        for herramienta, esperada in (
            ("Read", "Leer"), ("Grep", "Buscar"), ("Write", "Escribir"), ("PowerShell", "Comandos"), ("WebFetch", "Internet"),
            ("mcp__terminal__run_in_terminal", "Comandos"), ("mcp__Claude_Browser__navigate", "Internet"),
            ("mcp__computer-use__screenshot", "Pantalla"), ("Agent", "Agentes"), ("Skill", "Otros"), ("nueva", "Otros"),
        ):
            with self.subTest(herramienta=herramienta):
                self.assertEqual(categoria(herramienta), esperada)
                self.assertIn(esperada, actividad.CATEGORIAS)

    def test_nunca_muestra_ordenes_ni_contenidos(self):
        secreto = "clave-secreta"
        for herramienta, datos, esperado in (
            ("Bash", {"command": secreto}, "Ejecuta una orden"),
            ("Bash", {"command": secreto, "description": "Ejecutar  las\npruebas"}, "Ejecutar las pruebas"),
            ("Write", {"file_path": "/a/b.py", "content": secreto}, "Escribe b.py"),
            ("Edit", {"file_path": r"C:\a\b.py", "new_string": secreto}, "Edita b.py"),
            ("Grep", {"pattern": secreto}, "Busca en el proyecto"),
            ("WebFetch", {"url": f"https://example.com/x?api_token={secreto}", "prompt": secreto}, "Consulta example.com"),
            ("Agent", {"description": "Auditar", "prompt": secreto}, "Lanza un agente: Auditar"),
            ("Skill", {"skill": "validar", "args": secreto}, "Sigue la guía validar"),
            ("mcp__computer-use__type", {"text": secreto}, "Usa la pantalla"),
            ("mcp__otro__enviar", {"cuerpo": secreto}, "Usa otra herramienta"),
            ("Read", {"file_path": 3}, "Lee un archivo"),
        ):
            with self.subTest(herramienta=herramienta):
                self.assertEqual(describir(herramienta, datos), esperado)

    def test_la_carpeta_es_la_que_usa_claude_code(self):
        with patch.object(actividad, "RAIZ", r"C:\Users\iker\Mi proyecto.v2"), \
                patch.dict("os.environ", CLAUDE_CONFIG_DIR="/registros"):
            self.assertEqual(
                actividad.carpeta_registros(), Path("/registros") / "projects" / "C--Users-iker-Mi-proyecto-v2",
            )
