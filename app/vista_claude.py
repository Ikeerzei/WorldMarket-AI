"""Ventana que dibuja en directo lo que hace Claude Code: sus acciones, sus agentes y su lista de tareas."""

import math
import time
import tkinter as tk
from collections import deque
from datetime import datetime, timezone
from tkinter import font as tipografia

from app.actividad import CATEGORIAS, PRINCIPAL, Actividad


ANCHO, ALTO = 940, 620
CENTRO = (300, 350)
RADIOS = (215, 190)
NODO, NODO_CENTRAL = 30, 48
CADA_CUADRO, CADA_REPOSO, CADA_CONSULTA = 33, 250, 0.5  # Milisegundos, milisegundos y segundos.
DURACION_PULSO = 0.7
MAX_PULSOS = 16
MAX_AGENTES, MAX_ACCIONES = 3, 9

FONDO, TARJETA, LINEA, TEXTO, SUAVE = "#1E1F22", "#2B2D31", "#3A3D44", "#F2F3F5", "#B5BAC1"
CLAUDE, AGENTE, VERDE, ROJO = "#D97757", "#7C83FF", "#23A55A", "#DA373C"
LETRA, ICONOS = "Segoe UI", "Segoe MDL2 Assets"
ICONO = {
    "Leer": "\ue8a5", "Buscar": "\ue721", "Escribir": "\ue70f", "Comandos": "\ue756", "Internet": "\ue774",
    "Pantalla": "\ue7f4", "Agentes": "\ue716", "Otros": "\ue712",
}
ESTADOS = {
    "trabajando": (CLAUDE, "Trabajando"), "pensando": (CLAUDE, "Pensando"),
    "esperando": (AGENTE, "Esperando a un agente"), "reposo": (SUAVE, "En reposo"),
    "sin registros": (SUAVE, "Sin actividad en este proyecto"),
}


def mezclar(origen, destino, proporcion):
    """Color intermedio: Tk no tiene transparencias."""
    proporcion = min(1, max(0, proporcion))
    canales = (
        round(int(origen[i:i + 2], 16) + (int(destino[i:i + 2], 16) - int(origen[i:i + 2], 16)) * proporcion) for i in (1, 3, 5)
    )
    return "#" + "".join(f"{canal:02x}" for canal in canales)


def duracion(segundos):
    if segundos < 10:
        return f"{segundos:.1f} s".replace(".", ",")
    return f"{segundos:.0f} s" if segundos < 60 else f"{segundos // 60:.0f} min"


def posicion(nombre):
    """Las categorías se reparten alrededor de Claude, empezando por arriba."""
    angulo = 2 * math.pi * CATEGORIAS.index(nombre) / len(CATEGORIAS) - math.pi / 2
    return CENTRO[0] + RADIOS[0] * math.cos(angulo), CENTRO[1] + RADIOS[1] * math.sin(angulo)


class VistaClaude:
    def __init__(self, raiz, actividad=None):
        self.actividad = actividad or Actividad()
        self.ventana = ventana = tk.Toplevel(raiz)
        ventana.title("Claude en directo")
        ventana.configure(bg=FONDO)
        ventana.resizable(False, False)
        self.escala = ventana.winfo_fpixels("1i") / 96
        self.lienzo = tk.Canvas(
            ventana, width=self.px(ANCHO), height=self.px(ALTO), bg=FONDO, highlightthickness=0,
        )
        self.lienzo.pack()
        self.letras = {
            (tamano, peso): tipografia.Font(family=LETRA, size=tamano, weight=peso)
            for tamano, peso in ((9, "normal"), (10, "normal"), (10, "bold"), (11, "bold"), (16, "bold"))
        }
        self.iconos = {tamano: tipografia.Font(family=ICONOS, size=tamano) for tamano in (9, 16)}
        self.pulsos = deque(maxlen=MAX_PULSOS)
        self.brillos = dict.fromkeys(CATEGORIAS, (0.0, CLAUDE))  # Momento del último destello y su color.
        self.proxima_consulta = 0.0
        self.actividad.actualizar()  # Lo anterior a abrir la ventana se muestra, pero no se anima.
        self.pendiente = None
        ventana.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.cuadro()

    def px(self, valor):
        return valor * self.escala

    def cerrar(self):
        if self.pendiente:
            self.ventana.after_cancel(self.pendiente)
        self.ventana.destroy()

    def abierta(self):
        return bool(self.ventana.winfo_exists())

    # ANIMACIÓN

    def cuadro(self):
        ahora = time.monotonic()
        if ahora >= self.proxima_consulta:
            self.proxima_consulta = ahora + CADA_CONSULTA
            for novedad in self.actividad.actualizar():
                self.animar(novedad, ahora)
        visible = self.ventana.state() != "iconic"
        if visible:
            self.dibujar(ahora)
        quieto = self.actividad.estado in ("reposo", "sin registros") and not self.pulsos
        self.pendiente = self.ventana.after(CADA_REPOSO if quieto or not visible else CADA_CUADRO, self.cuadro)

    def animar(self, novedad, ahora):
        """Cada acción viaja hasta su herramienta y vuelve en verde, o en rojo si falla."""
        accion = novedad.accion
        origen = CENTRO if accion.agente == PRINCIPAL else posicion("Agentes")
        destino = posicion(accion.categoria)
        color = CLAUDE if accion.agente == PRINCIPAL else AGENTE
        if novedad.fase == "fin":
            origen, destino, color = destino, origen, ROJO if accion.error else VERDE
        self.pulsos.append((ahora, origen, destino, color))
        self.brillos[accion.categoria] = (ahora, color)

    # DIBUJO

    def texto(self, x, y, contenido, color=TEXTO, tamano=10, peso="normal", ancla="center", ancho=None):
        letra = self.letras[tamano, peso]
        if ancho and letra.measure(contenido) > self.px(ancho):
            while contenido and letra.measure(contenido + "…") > self.px(ancho):
                contenido = contenido[:-1]
            contenido = contenido.rstrip() + "…"
        self.lienzo.create_text(self.px(x), self.px(y), text=contenido, fill=color, font=letra, anchor=ancla)

    def circulo(self, x, y, radio, relleno, borde="", grosor=1.0):
        self.lienzo.create_oval(
            *(self.px(valor) for valor in (x - radio, y - radio, x + radio, y + radio)),
            fill=relleno, outline=borde, width=self.px(grosor),
        )

    def arco(self, x, y, radio, color, ahora, grosor=3.0):
        self.lienzo.create_arc(
            *(self.px(valor) for valor in (x - radio, y - radio, x + radio, y + radio)),
            start=-ahora * 220 % 360, extent=100, style="arc", outline=color, width=self.px(grosor),
        )

    def linea(self, origen, destino, color, grosor=1.5):
        self.lienzo.create_line(*(self.px(valor) for valor in (*origen, *destino)), fill=color, width=self.px(grosor))

    def dibujar(self, ahora):
        self.lienzo.delete("all")
        momento = datetime.now(timezone.utc)
        self.dibujar_cabecera(ahora)
        self.dibujar_red(ahora)
        self.dibujar_agentes(ahora)
        self.dibujar_acciones(momento)

    def dibujar_cabecera(self, ahora):
        color, nombre = ESTADOS[self.actividad.estado]
        self.texto(24, 30, "Claude en directo", tamano=16, peso="bold", ancla="w")
        self.texto(ANCHO - 24, 30, nombre, color=color, tamano=11, peso="bold", ancla="e")
        ancho_estado = self.letras[11, "bold"].measure(nombre) / self.escala
        self.circulo(ANCHO - 38 - ancho_estado, 30, 5, color)

        paso = self.actividad.paso_actual()
        if paso:
            numero, total, tarea = paso
            hechos = sum(estado == "completed" for _, estado in self.actividad.plan)
            self.texto(24, 62, f"Paso {numero} de {total} · {tarea}", color=SUAVE, ancla="w", ancho=ANCHO - 48)
            self.linea((24, 82), (ANCHO - 24, 82), LINEA, 4)
            if hechos:
                self.linea((24, 82), (24 + (ANCHO - 48) * hechos / total, 82), VERDE, 4)

    def dibujar_red(self, ahora):
        actividad = self.actividad
        ocupadas = {accion.categoria: accion.agente for accion in actividad.en_curso.values()}
        hay_agentes = any(agente.activo for agente in actividad.agentes.values())
        for nombre in CATEGORIAS:
            activa = nombre in ocupadas or (nombre == "Agentes" and hay_agentes)
            tono = AGENTE if nombre == "Agentes" or ocupadas.get(nombre, PRINCIPAL) != PRINCIPAL else CLAUDE
            self.linea(CENTRO, posicion(nombre), mezclar(LINEA, tono, 0.6 if activa else 0), 2 if activa else 1.5)
            if ocupadas.get(nombre, PRINCIPAL) != PRINCIPAL:
                self.linea(posicion("Agentes"), posicion(nombre), mezclar(LINEA, AGENTE, 0.6), 2)

        for inicio, origen, destino, color in list(self.pulsos):
            avance = (ahora - inicio) / DURACION_PULSO
            if avance >= 1:
                self.pulsos.remove((inicio, origen, destino, color))
                continue
            for retraso, radio in ((0.14, 3), (0.07, 4.5), (0, 6)):
                punto = max(0, avance - retraso)
                punto = punto * punto * (3 - 2 * punto)  # Arranca y frena con suavidad.
                self.circulo(
                    origen[0] + (destino[0] - origen[0]) * punto, origen[1] + (destino[1] - origen[1]) * punto,
                    radio, mezclar(color, FONDO, retraso * 4),
                )

        for nombre in CATEGORIAS:
            x, y = posicion(nombre)
            encendido, color = self.brillos[nombre]
            brillo = max(0, 1 - (ahora - encendido) / 1.2) if encendido else 0
            self.circulo(x, y, NODO, mezclar(TARJETA, color, brillo * 0.45), mezclar(LINEA, color, brillo), 2)
            if nombre in ocupadas:
                self.arco(x, y, NODO + 5, CLAUDE if ocupadas[nombre] == PRINCIPAL else AGENTE, ahora)
            self.lienzo.create_text(self.px(x), self.px(y), text=ICONO[nombre], fill=TEXTO, font=self.iconos[16])
            usos = actividad.usos[nombre]
            # El nombre del nodo superior va encima: debajo lo cruzaría su línea.
            lado = -1 if y < CENTRO[1] - RADIOS[1] * 0.9 else 1
            self.texto(
                x, y + lado * (NODO + 15), f"{nombre} · {usos}" if usos else nombre, color=TEXTO if usos else SUAVE, tamano=9,
            )

        estado = actividad.estado
        latido = (math.sin(ahora * 3) + 1) / 2 if estado == "pensando" else 0
        tono = ESTADOS[estado][0] if estado in ("trabajando", "pensando") else LINEA
        self.circulo(*CENTRO, NODO_CENTRAL + 4 + 6 * latido, mezclar(FONDO, CLAUDE, 0.12 + 0.18 * latido if tono == CLAUDE else 0))
        self.circulo(*CENTRO, NODO_CENTRAL, mezclar(TARJETA, CLAUDE, 0.25 if tono == CLAUDE else 0), tono, 2.5)
        if estado == "trabajando":
            self.arco(*CENTRO, NODO_CENTRAL + 7, CLAUDE, ahora, 3.5)
        self.texto(*CENTRO, "Claude", tamano=11, peso="bold")
        if accion := actividad.accion_de(PRINCIPAL):
            self.texto(CENTRO[0], CENTRO[1] + NODO_CENTRAL + 20, accion.texto, color=SUAVE, tamano=9, ancho=250)

    def tarjeta(self, x, y, ancho, alto, borde=LINEA):
        self.lienzo.create_rectangle(
            *(self.px(valor) for valor in (x, y, x + ancho, y + alto)), fill=TARJETA, outline=borde, width=self.px(1),
        )

    def dibujar_agentes(self, ahora):
        izquierda, ancho = 610, ANCHO - 634
        self.texto(izquierda, 112, "Agentes en marcha", tamano=10, peso="bold", ancla="w")
        activos = [(clave, agente) for clave, agente in self.actividad.agentes.items() if agente.activo][-MAX_AGENTES:]
        if not activos:
            self.texto(izquierda, 138, "Ninguno ahora mismo", color=SUAVE, tamano=9, ancla="w")
        for fila, (clave, agente) in enumerate(activos):
            y = 126 + fila * 62
            self.tarjeta(izquierda, y, ancho, 54, AGENTE)
            self.texto(izquierda + 12, y + 16, agente.nombre, color=AGENTE, peso="bold", ancla="w", ancho=ancho - 110)
            acciones = f"{agente.acciones} {'acción' if agente.acciones == 1 else 'acciones'}"
            self.texto(izquierda + ancho - 12, y + 16, acciones, color=SUAVE, tamano=9, ancla="e")
            accion = self.actividad.accion_de(clave)
            self.texto(
                izquierda + 12, y + 37, accion.texto if accion else agente.tarea, color=SUAVE, tamano=9, ancla="w", ancho=ancho - 24,
            )

    def dibujar_acciones(self, momento):
        izquierda, arriba, ancho = 610, 340, ANCHO - 634
        self.texto(izquierda, arriba, "Últimas acciones", tamano=10, peso="bold", ancla="w")
        for fila, accion in enumerate(list(self.actividad.recientes)[:-MAX_ACCIONES - 1:-1]):
            y = arriba + 26 + fila * 26
            if accion.id in self.actividad.en_curso:
                color = CLAUDE if accion.agente == PRINCIPAL else AGENTE
            else:
                color = ROJO if accion.error else VERDE if accion.fin else LINEA
            self.circulo(izquierda + 5, y, 4, color)
            self.texto(
                izquierda + 18, y, accion.texto, color=mezclar(TEXTO, FONDO, fila * 0.07), tamano=9, ancla="w", ancho=ancho - 78,
            )
            if accion.fin or accion.id in self.actividad.en_curso:
                self.texto(izquierda + ancho, y, duracion(accion.segundos(momento)), color=SUAVE, tamano=9, ancla="e")
