"""Lo que enseña «Claude en directo», leído de registros como los de Claude Code."""

import importlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from app import actividad
from app.actividad import PRINCIPAL, Actividad, Lector, categoria, describir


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

    def anotar(self, *entradas, ruta=None):
        with open(ruta or self.sesion, "a", encoding="utf-8") as archivo:
            archivo.writelines(json.dumps(entrada, separators=(",", ":")) + "\n" for entrada in entradas)

    def actualizar(self, segundos=0):
        return [(n.fase, n.accion.texto) for n in self.actividad.actualizar(INICIO + timedelta(seconds=segundos))]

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
        self.assertEqual(self.actividad.paso_actual(), (1, 4, "Paso 1"))
        self.anotar(usar("2", plan, advance=True))
        self.actualizar()
        self.assertEqual(self.actividad.paso_actual(), (2, 4, "Paso 2"))
        self.anotar(usar("3", plan, done=[2, 3, 99, "x"], start=4))
        self.actualizar()
        self.assertEqual(self.actividad.paso_actual(), (4, 4, "Paso 4"))
        self.assertEqual([estado for _, estado in self.actividad.plan], ["completed"] * 3 + ["in_progress"])
        self.anotar(usar("4", plan, advance=True))
        self.actualizar()
        self.assertIsNone(self.actividad.paso_actual())

    def test_al_abrir_recupera_la_lista_aunque_sea_antigua_y_lee_solo_el_final(self):
        pasos = [{"content": "Antiguo", "status": "in_progress"}]
        self.anotar(usar("1", actividad.PLAN, items=pasos), *(usar(f"v{n}", "Bash", description="Vieja") for n in range(50)))
        self.anotar(usar("2", "Bash", description="Nueva"))
        with patch.object(Lector.__init__, "__defaults__", (300,)):
            novedades = self.actualizar()
        self.assertEqual(novedades[-1], ("inicio", "Nueva"))
        self.assertLess(len(novedades), 4)
        self.assertEqual(self.actividad.paso_actual(), (1, 1, "Antiguo"))

    def test_cambia_a_la_conversacion_mas_reciente_y_empieza_de_cero(self):
        self.anotar(usar("1", "Bash", description="Una"))
        self.actualizar()
        otra = self.carpeta / "otra.jsonl"
        self.anotar(usar("2", "Read", file_path="/c.py"), ruta=otra)
        futuro = time.time() + 60
        os.utime(otra, (futuro, futuro))
        self.assertEqual(self.actualizar(), [("inicio", "Lee c.py")])
        self.assertEqual(self.actividad.usos, {"Leer": 1})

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


class PruebasVista(ConRegistro):
    def setUp(self):
        super().setUp()
        try:
            tkinter = importlib.import_module("tkinter")
            self.raiz = tkinter.Tk()
        except Exception as error:  # Sin tkinter o sin pantalla, como en GitHub Actions.
            self.skipTest(f"Este equipo no puede abrir ventanas: {error}")
        self.raiz.withdraw()
        self.addCleanup(self.raiz.destroy)
        self.vista_claude = importlib.import_module("app.vista_claude")

    def escrito(self, vista):
        lienzo = vista.lienzo
        return [lienzo.itemcget(pieza, "text") for pieza in lienzo.find_all() if lienzo.type(pieza) == "text"]

    def test_dibuja_cada_estado_y_anima_lo_nuevo(self):
        vista = self.vista_claude.VistaClaude(self.raiz, self.actividad)
        self.assertIn("Sin actividad en este proyecto", self.escrito(vista))
        ahora = datetime.now(timezone.utc)
        with patch(f"{__name__}.INICIO", ahora):
            self.anotar(usar("1", "Bash", description="Ejecutar las pruebas"))
            self.anotar_agente(usar("2", "Read", file_path="/a/largo.py"))
        vista.proxima_consulta = 0
        vista.cuadro()
        escrito = self.escrito(vista)
        for texto in ("Trabajando", "Ejecutar las pruebas", "Comandos · 1", "Leer · 1", "auditor", "1 acción", "Lee largo.py"):
            self.assertIn(texto, escrito)
        self.assertEqual(len(vista.pulsos), 2)
        self.assertEqual(vista.pulsos[1][1], self.vista_claude.posicion("Agentes"))
        vista.dibujar(time.monotonic() + 10)
        self.assertFalse(vista.pulsos)
        vista.cerrar()
        self.assertFalse(vista.abierta())

    def test_un_fallo_vuelve_en_rojo_y_un_acierto_en_verde(self):
        vista = self.vista_claude.VistaClaude(self.raiz, self.actividad)
        for error, color in ((True, self.vista_claude.ROJO), (False, self.vista_claude.VERDE)):
            accion = SimpleNamespace(agente=PRINCIPAL, categoria="Leer", error=error)
            vista.animar(SimpleNamespace(fase="fin", accion=accion), 0)
            _, origen, destino, pintado = vista.pulsos[-1]
            self.assertEqual((origen, destino, pintado), (self.vista_claude.posicion("Leer"), self.vista_claude.CENTRO, color))
        vista.cerrar()

    def test_la_ventana_principal_abre_una_sola_vista(self):
        ventana = importlib.import_module("app.ventana")
        principal = SimpleNamespace(raiz=self.raiz, vista=None)
        with patch.object(ventana, "VistaClaude", side_effect=lambda raiz: self.vista_claude.VistaClaude(raiz, self.actividad)) as abrir:
            ventana.Ventana.ver_claude(principal)
            ventana.Ventana.ver_claude(principal)
            self.assertEqual(abrir.call_count, 1)
            principal.vista.cerrar()
            ventana.Ventana.ver_claude(principal)
            self.assertEqual(abrir.call_count, 2)
        principal.vista.cerrar()

    def test_formatos(self):
        self.assertEqual([self.vista_claude.duracion(s) for s in (0.34, 9.96, 12.4, 130)], ["0,3 s", "10,0 s", "12 s", "2 min"])
        self.assertEqual(self.vista_claude.mezclar("#000000", "#FF8000", 0.5), "#804000")
