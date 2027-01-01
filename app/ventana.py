"""Ventana para encender y apagar el bot. Se abre con WorldMarketAI.cmd."""

import ctypes
import os
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path

from app.proceso import RAIZ, Control, leer_estado, ruta_registro
from app.vista_claude import VistaClaude


ICONO = Path(__file__).with_name("icono.ico")
FONDO, TARJETA, TEXTO, SUAVE = "#1E1F22", "#2B2D31", "#F2F3F5", "#B5BAC1"
VERDE, ROJO, AMARILLO, GRIS = "#23A55A", "#DA373C", "#F0B232", "#80848E"
FUENTE = "Segoe UI"

# Estado: color, título, explicación, texto del botón y color del botón (None: no se puede pulsar).
VISTAS = {
    "apagado": (GRIS, "Apagado", "El bot no responde en Discord.", "Encender", VERDE),
    "encendiendo": (AMARILLO, "Encendiendo…", "Tarda unos segundos.", "Encender", None),
    "conectando": (AMARILLO, "Conectando con Discord…", "Tarda unos segundos.", "Apagar", ROJO),
    "encendido": (VERDE, "Encendido", "", "Apagar", ROJO),
    "apagando": (AMARILLO, "Apagando…", "Espera un momento.", "Apagar", None),
    "fallo": (ROJO, "El bot no funciona", "", "Reintentar", VERDE),
}

# Las rutas viajan en variables de entorno para no mezclarlas con la orden.
CREAR_ACCESO = """
$acceso = (New-Object -ComObject WScript.Shell).CreateShortcut(
    [IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), 'WorldMarket AI.lnk'))
$acceso.TargetPath = $env:WM_PROGRAMA
$acceso.Arguments = '-m app.ventana'
$acceso.WorkingDirectory = $env:WM_CARPETA
$acceso.IconLocation = $env:WM_ICONO
$acceso.Save()
"""


def crear_acceso_directo():
    """Pone un icono en el escritorio. Solo se ejecuta cuando se pulsa el enlace."""
    entorno = {**os.environ, "WM_PROGRAMA": str(Path(sys.executable).with_name("pythonw.exe")),
               "WM_CARPETA": str(RAIZ), "WM_ICONO": str(ICONO)}
    resultado = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", CREAR_ACCESO],
        env=entorno, capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return resultado.returncode == 0


def detalle_encendido(estado):
    try:
        desde = datetime.fromisoformat(estado["desde"])
    except (KeyError, TypeError, ValueError):
        return "Conectado a Discord."
    momento = f"{desde:%H:%M}" if desde.date() == datetime.now().date() else f"{desde:%d/%m a las %H:%M}"
    return f"Conectado a Discord desde las {momento}." if len(momento) == 5 else f"Conectado a Discord desde el {momento}."


class Ventana:
    def __init__(self, control):
        self.control = control
        self.raiz = raiz = tk.Tk()
        raiz.title("WorldMarket AI")
        raiz.configure(bg=FONDO)
        raiz.resizable(False, False)
        if ICONO.exists() and os.name == "nt":
            raiz.iconbitmap(default=str(ICONO))

        tk.Label(raiz, text="WorldMarket AI", bg=FONDO, fg=TEXTO, font=(FUENTE, 17, "bold")).pack(pady=(20, 12))

        tarjeta = tk.Frame(raiz, bg=TARJETA, padx=24, pady=18)
        tarjeta.pack(padx=24, fill="x")
        cabecera = tk.Frame(tarjeta, bg=TARJETA)
        cabecera.pack()
        self.punto = tk.Label(cabecera, text="●", bg=TARJETA, font=(FUENTE, 15))
        self.punto.pack(side="left", padx=(0, 8))
        self.titulo = tk.Label(cabecera, bg=TARJETA, fg=TEXTO, font=(FUENTE, 13, "bold"))
        self.titulo.pack(side="left")
        self.detalle = tk.Label(tarjeta, bg=TARJETA, fg=SUAVE, font=(FUENTE, 10), wraplength=300, width=42, height=3)
        self.detalle.pack(pady=(6, 10))
        self.boton = tk.Button(
            tarjeta, font=(FUENTE, 12, "bold"), fg="white", activeforeground="white", disabledforeground=SUAVE,
            relief="flat", bd=0, width=18, pady=8, command=self.pulsar,
        )
        self.boton.pack()

        tk.Label(
            raiz, text="Puedes cerrar esta ventana: el bot sigue como esté.", bg=FONDO, fg=SUAVE, font=(FUENTE, 9),
        ).pack(pady=(14, 4))
        enlaces = tk.Frame(raiz, bg=FONDO)
        enlaces.pack(pady=(0, 4))
        self.registro = self.enlace(enlaces, "Ver registro", self.ver_registro)
        self.acceso = self.enlace(enlaces, "Crear icono en el escritorio", self.poner_icono)
        directo = tk.Frame(raiz, bg=FONDO)
        directo.pack(pady=(0, 16))
        self.enlace(directo, "Ver a Claude en directo", self.ver_claude)
        self.vista = None
        self.refrescar()

    def enlace(self, padre, texto, accion):
        etiqueta = tk.Label(padre, text=texto, bg=FONDO, fg="#00A8FC", cursor="hand2", font=(FUENTE, 9, "underline"))
        etiqueta.bind("<Button-1>", lambda _: accion())
        etiqueta.pack(side="left", padx=10)
        return etiqueta

    def pulsar(self):
        if self.estado in ("encendido", "conectando"):
            self.control.apagar()
        else:
            self.control.encender()
        self.pintar()

    def pintar(self):
        self.estado = self.control.consultar()
        color, titulo, detalle, accion, color_boton = VISTAS[self.estado]
        if self.estado == "encendido":
            detalle = detalle_encendido(leer_estado())
        elif self.estado == "fallo":
            detalle = self.control.fallo
        self.punto.config(fg=color)
        self.titulo.config(text=titulo)
        self.detalle.config(text=detalle)
        fondo = color_boton or "#4E5058"
        self.boton.config(
            text=accion, bg=fondo, activebackground=fondo, state="normal" if color_boton else "disabled",
            cursor="hand2" if color_boton else "arrow",
        )

    def refrescar(self):
        try:
            self.pintar()
        finally:
            self.raiz.after(1000, self.refrescar)

    def ver_registro(self):
        """El registro solo existe si el bot se ha encendido desde aquí."""
        ruta = ruta_registro()
        self.registro.config(text="Ver registro" if ruta.exists() else "Aún no hay registro")
        if ruta.exists():
            os.startfile(ruta)

    def ver_claude(self):
        """Una sola vista: si ya está abierta, se trae al frente."""
        if self.vista is None or not self.vista.abierta():
            self.vista = VistaClaude(self.raiz)
        self.vista.ventana.deiconify()
        self.vista.ventana.lift()

    def poner_icono(self):
        self.acceso.config(text="Icono creado" if crear_acceso_directo() else "No se ha podido crear el icono")


def main():
    if os.name == "nt":
        # Texto nítido en pantallas con escala e icono propio en la barra de tareas.
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WorldMarketAI.Control")
    Ventana(Control()).raiz.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Sin consola, un fallo al abrir la ventana sería invisible.
        ctypes.windll.user32.MessageBoxW(0, f"No se puede abrir la ventana: {error}", "WorldMarket AI", 0x10)
        raise
