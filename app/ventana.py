"""Ventana de WorldMarket AI. Se abre con WorldMarketAI.cmd.

El diseño está en `app/web` y lo dibuja WebView2, incluido en Windows 11. La página se lee del
disco: no abre ningún puerto ni consulta internet. Es la única que la ventana puede mostrar,
porque quien cargue otra podría usar los botones que encienden y apagan el bot.
"""

import ctypes
import os
import threading
from ctypes import wintypes
from pathlib import Path

from app.puente import Puente


CARPETA = Path(__file__).resolve().parent
PAGINA, ICONO = CARPETA / "web" / "index.html", CARPETA / "icono.ico"
TITULO = "WorldMarket AI"
ANCHO, ALTO = 1280, 800
MINIMO = (1060, 690)
# Zonas del borde de una ventana, con el número que les da Windows.
ZONAS = {"o": 10, "e": 11, "n": 12, "no": 13, "ne": 14, "s": 15, "so": 16, "se": 17}
PULSAR_BORDE = 0xA1  # WM_NCLBUTTONDOWN
# Lo único que la página puede pedir. Con `js_api`, pywebview dejaría llegar también a lo privado.
PETICIONES = (
    "inicio", "pulsar", "fondo", "bolsas", "registro", "claude",
    "minimizar", "maximizar", "pantalla_completa", "modo", "cerrar", "estirar",
)


def _raton_pulsado(usuario):
    principal = 2 if usuario.GetSystemMetrics(23) else 1  # Con los botones cambiados, el principal es el derecho.
    return bool(usuario.GetAsyncKeyState(principal) & 0x8000)


class _Pendientes(dict):
    """pywebview apunta cada respuesta y no la borra si nadie la espera: con días abierta, llenaría la memoria."""

    def __setitem__(self, clave, espera):
        if espera is not None:
            super().__setitem__(clave, espera)


class PuenteVentana(Puente):
    """Añade los botones de la ventana, que no tiene la barra de título de Windows."""

    def __init__(self, **opciones):
        super().__init__(**opciones)
        self._ventana = None
        self._completa = False
        self._fallo = None

    def _abandonar(self, error):
        """Sin sus protecciones la ventana no se usa: se cierra y `main` explica el motivo."""
        self._fallo = self._fallo or error
        self._en_su_hilo(self._ventana.native.Close)

    def _en_su_hilo(self, tarea):
        """Windows solo deja tocar una ventana desde el hilo que la creó."""
        from System import Action

        self._ventana.native.BeginInvoke(Action(tarea))

    def _limites(self, completa=False):
        """Hasta dónde crece al maximizar. Sin marco, taparía la barra de tareas."""
        from System.Drawing import Rectangle
        from System.Windows.Forms import Screen

        ventana = self._ventana.native
        pantalla = Screen.FromControl(ventana)
        zona, toda = pantalla.Bounds if completa else pantalla.WorkingArea, pantalla.Bounds
        ventana.MaximizedBounds = Rectangle(zona.X - toda.X, zona.Y - toda.Y, zona.Width, zona.Height)

    def _agrandar(self, completa):
        from System.Windows.Forms import FormWindowState

        def cambiar():
            ventana = self._ventana.native
            crecer = ventana.WindowState != FormWindowState.Maximized or self._completa != completa
            ventana.WindowState = FormWindowState.Normal
            self._completa = completa and crecer
            self._limites(self._completa)
            if crecer:
                ventana.WindowState = FormWindowState.Maximized
        self._en_su_hilo(cambiar)

    def maximizar(self):
        self._agrandar(completa=False)

    def pantalla_completa(self):
        self._agrandar(completa=True)

    def modo(self):
        """«normal», «maximizada» o «completa». También cambia desde Windows, así que se pregunta."""
        if str(self._ventana.native.WindowState) != "Maximized":
            return "normal"
        return "completa" if self._completa else "maximizada"

    def minimizar(self):
        self._ventana.minimize()

    def cerrar(self):
        self._ventana.destroy()

    def estirar(self, zona):
        """Empieza a cambiar el tamaño por ese borde. Lo demás lo hace Windows, que sigue al ratón."""
        borde = ZONAS.get(zona) if isinstance(zona, str) else None
        if borde is None or self.modo() != "normal":
            return

        def empezar():
            usuario, punto = ctypes.windll.user32, wintypes.POINT()
            if not _raton_pulsado(usuario):
                return  # Fue un clic suelto: sin esto, la ventana se quedaría pegada al ratón.
            usuario.GetCursorPos(ctypes.byref(punto))
            usuario.ReleaseCapture()  # El ratón es de la página hasta que se suelta.
            posicion = (punto.y & 0xFFFF) << 16 | punto.x & 0xFFFF
            usuario.PostMessageW(wintypes.HWND(self._ventana.native.Handle.ToInt64()), PULSAR_BORDE, borde, posicion)
        self._en_su_hilo(empezar)


def _proteger(puente, direccion):
    """Ajustes del motor: arrastre nativo y nada que no haga falta para mostrar nuestra página."""
    navegador = puente._ventana.native.browser
    navegador.load_url = lambda _direccion: None  # La única carga es la de `ajustar`, con todo ya protegido.
    vista = navegador.webview
    vista.AllowExternalDrop = False  # Soltar un archivo encima lo abriría en lugar de la aplicación.

    def solo_la_nuestra(_, navegacion):
        if str(navegacion.Uri) != direccion:
            navegacion.Cancel = True

    def negar(_, permiso):
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState

        permiso.State = CoreWebView2PermissionState.Deny

    def preparar(_, resultado):
        try:
            if not resultado.IsSuccess:
                raise RuntimeError(str(resultado.InitializationException.Message))
            ajustar(vista.CoreWebView2)
        except Exception as error:
            puente._abandonar(error)

    def ajustar(motor):
        motor.NavigationStarting += solo_la_nuestra
        motor.FrameNavigationStarting += solo_la_nuestra
        motor.PermissionRequested += negar
        ajustes = motor.Settings
        ajustes.IsNonClientRegionSupportEnabled = True  # La cabecera de la página mueve la ventana.
        for innecesario in (
            "AreBrowserAcceleratorKeysEnabled", "AreDefaultContextMenusEnabled", "AreDefaultScriptDialogsEnabled",
            "AreDevToolsEnabled", "IsBuiltInErrorPageEnabled", "IsGeneralAutofillEnabled", "IsPasswordAutosaveEnabled",
            "IsPinchZoomEnabled", "IsStatusBarEnabled", "IsSwipeNavigationEnabled", "IsZoomControlEnabled",
        ):
            setattr(ajustes, innecesario, False)
        motor.Navigate(direccion)

    vista.CoreWebView2InitializationCompleted += preparar


def traer_la_abierta():
    """Si la aplicación ya está abierta, la pone delante en lugar de abrir otra."""
    usuario = ctypes.WinDLL("user32", use_last_error=True)
    usuario.FindWindowW.restype = wintypes.HWND
    ventana = usuario.FindWindowW(None, TITULO)
    if ventana:
        if usuario.IsIconic(wintypes.HWND(ventana)):
            usuario.ShowWindow(wintypes.HWND(ventana), 9)  # Restaurar.
        usuario.SetForegroundWindow(wintypes.HWND(ventana))


def unica():
    """Reserva un nombre de Windows mientras viva el programa. Devuelve False si ya lo tiene otro."""
    nucleo = ctypes.WinDLL("kernel32", use_last_error=True)
    nucleo.CreateMutexW(None, False, "Local\\WorldMarketAI.Aplicacion")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def crear(puente, **opciones):
    """La ventana, ya protegida. Se abre al llamar a `webview.start`."""
    import webview

    webview.settings["ALLOW_FILE_URLS"] = False  # La página no necesita leer otros archivos.
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    direccion = PAGINA.as_uri()
    puente._ventana = ventana = webview.create_window(
        TITULO, url=direccion, width=ANCHO, height=ALTO, min_size=MINIMO,
        frameless=True, easy_drag=False, background_color="#010308", **opciones,
    )

    ventana.expose(*(getattr(puente, peticion) for peticion in PETICIONES))
    ventana._callbacks = _Pendientes()

    def al_crearse():
        try:
            _proteger(puente, direccion)
            puente._limites()
            ventana.native.ResizeEnd += lambda *_: puente._limites(puente._completa)  # Pudo cambiar de pantalla.
        except Exception as error:  # pywebview solo lo anotaría y abriría la ventana igual.
            puente._abandonar(error)

    ventana.events.before_show += al_crearse
    ventana.events.minimized += lambda: ventana.evaluate_js("Mercado.pausar(true)")
    ventana.events.restored += lambda: ventana.evaluate_js("Mercado.pausar(false)")
    ventana.events.maximized += lambda: ventana.evaluate_js("Mercado.pausar(false)")
    ventana.events.closed += puente._detener
    return ventana


def main():
    import webview

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WorldMarketAI.Control")
    if not unica():
        return traer_la_abierta()
    # El horario de las bolsas usa pandas, que reserva memoria por cada núcleo: 860 MB en lugar de 120.
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    puente = PuenteVentana()
    crear(puente)
    threading.Thread(target=puente._vigilar, daemon=True).start()
    webview.start(icon=str(ICONO))
    if puente._fallo:
        raise puente._fallo


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Sin consola, un fallo al abrir la ventana sería invisible.
        ctypes.windll.user32.MessageBoxW(0, f"No se puede abrir la ventana: {error}", TITULO, 0x10)
        raise
