"""Ponto de entrada: ícone na bandeja + núcleo + janela (pywebview/WebView2)."""
import ctypes
import os
import sys
import threading
import winreg

import pystray
import webview
from . import icon as appicon
from .bridge import Api
from .core import Core

APP_NAME = "MacroPad"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
HERE = os.path.dirname(os.path.abspath(__file__))


def make_icon(active=True, connected=True):
    state = "paused" if not active else ("normal" if connected else "offline")
    return appicon.draw(64, state)


def set_window_icon(hwnd, ico):
    """Põe o ícone na barra de título e na barra de tarefas (WM_SETICON)."""
    u = ctypes.windll.user32
    u.LoadImageW.restype = ctypes.c_void_p
    u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    for which, size in ((0, 16), (1, 32)):  # ICON_SMALL, ICON_BIG
        h = u.LoadImageW(None, ico, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            u.SendMessageW(hwnd, 0x80, which, h)


def free_port():
    """Porta livre para a janela. A faixa 42000–42999 fica longe das portas que o
    Edge/WebView2 bloqueia (ERR_UNSAFE_PORT); a porta aleatória do pywebview às vezes caía nelas."""
    import random
    import socket
    ports = list(range(42000, 43000))
    random.shuffle(ports)
    for p in ports:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return None  # deixa o pywebview escolher


def startup_cmd():
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pyw}" "{os.path.join(os.path.dirname(HERE), "MacroPad.pyw")}" --hidden'


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_startup(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, startup_cmd())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


BOOT_NAME = "MacroPad sem app"


def set_boot_standalone(on):
    """Ao entrar no Windows, grava o modo sem app (se o app não abrir junto).
    Garante que o macropad funcione mesmo se o PC desligou sem o app gravar."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            cmd = startup_cmd().replace(" --hidden", " --standalone")
            winreg.SetValueEx(k, BOOT_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, BOOT_NAME)
            except OSError:
                pass


def boot_standalone():
    """Modo '--standalone': grava as ações fixas e sai (não abre o app)."""
    import time
    from . import config
    from .device import Device
    time.sleep(3)  # dá tempo do app abrir, se ele também inicia com o Windows
    k32 = ctypes.windll.kernel32
    h = k32.OpenMutexW(0x00100000, False, "MacroPad_SingleInstance")  # SYNCHRONIZE
    if h:
        k32.CloseHandle(h)
        return  # app aberto: ele cuida do macropad
    cfg = config.load()
    st = cfg.get("standalone", {})
    if st.get("enabled") and st.get("keys"):
        for _ in range(5):  # o USB pode ainda estar subindo
            try:
                Device().program_standalone(st["keys"])
                return
            except Exception:
                time.sleep(2)


class App:
    def __init__(self, show=False):
        self.quitting = False
        self.core = Core(on_status=self.refresh)
        self.api = Api(self)
        self.window = webview.create_window(
            "MacroPad", os.path.join(HERE, "web", "index.html"), js_api=self.api,
            width=1240, height=820, min_size=(1000, 680), hidden=not show,
            background_color="#0f1117")
        self.window.events.closing += self._on_closing
        self.window.events.shown += self._apply_icon
        self.window.events.minimized += self._on_minimized
        self.icon = pystray.Icon(APP_NAME, make_icon(), APP_NAME, menu=self._menu())
        try:
            set_boot_standalone(self.core.standalone_on())
        except OSError:
            pass

    def _on_minimized(self):
        # minimizar = ir para a bandeja (some da barra de tarefas), se a opção estiver ligada
        if self.core.cfg.get("ui", {}).get("minimize_to_tray", True):
            self.window.hide()

    def _on_closing(self):
        if self.quitting:
            return True
        self.window.hide()  # fechar a janela só esconde; o app segue na bandeja
        return False

    def _apply_icon(self):
        try:
            set_window_icon(self.window.native.Handle.ToInt64(), appicon.ensure_ico())
        except Exception:
            pass

    def show(self):
        self.window.show()
        self.window.restore()
        self._apply_icon()

    def _menu(self):
        M = pystray.MenuItem
        return pystray.Menu(
            M(lambda i: self._title(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            M("Abrir MacroPad", lambda i, it: self.show(), default=True),
            M("Pausar", lambda i, it: self.core.set_paused(not self.core.paused),
              checked=lambda it: self.core.paused),
            M("Iniciar com o Windows", lambda i, it: (set_startup(not startup_enabled()), self.icon.update_menu()),
              checked=lambda it: startup_enabled()),
            M("Modo sem app ao fechar", lambda i, it: self._toggle_standalone(),
              checked=lambda it: self.core.standalone_on()),
            pystray.Menu.SEPARATOR,
            M("Sair", lambda i, it: self.quit()),
        )

    def _title(self):
        p = self.core.profile()["name"]
        con = "" if self.core.connected else " (desconectado)"
        return f"{p} · {self.core.layer_name()}{con}"

    def refresh(self):
        try:
            self.icon.icon = make_icon(not self.core.paused, self.core.connected)
            self.icon.title = f"MacroPad — {self._title()}"
            self.icon.update_menu()
        except Exception:
            pass

    def quit(self):
        self.quitting = True
        self.core.stop()
        self.icon.stop()
        self.window.destroy()

    def _toggle_standalone(self):
        from . import config
        st = self.core.cfg.setdefault("standalone", {})
        st["enabled"] = not st.get("enabled", False)
        config.save(self.core.cfg)
        try:
            set_boot_standalone(self.core.standalone_on())
        except OSError:
            pass
        self.icon.update_menu()

    def _watch_shutdown(self):
        """Janela invisível que avisa quando o Windows vai desligar/sair: grava o modo sem app."""
        import win32con
        import win32gui

        def proc(hwnd, msg, wp, lp):
            if msg == win32con.WM_QUERYENDSESSION:
                self.core._log("Windows desligando/saindo")
                self.core.set_hw_mode("standalone")
                return True
            return win32gui.DefWindowProc(hwnd, msg, wp, lp)

        # pede para ser avisado entre os primeiros no desligamento
        ctypes.windll.kernel32.SetProcessShutdownParameters(0x3FF, 0)

        wc = win32gui.WNDCLASS()
        wc.lpszClassName = "MacroPadShutdownWatch"
        wc.lpfnWndProc = proc
        win32gui.RegisterClass(wc)
        win32gui.CreateWindow(wc.lpszClassName, "MacroPadShutdownWatch", 0, 0, 0, 0, 0, 0, 0, 0, None)
        win32gui.PumpMessages()

    def run(self):
        threading.Thread(target=self._watch_shutdown, name="desligar", daemon=True).start()
        self.core.start()
        self.icon.run_detached()
        webview.start(debug="--debug" in sys.argv, http_port=free_port())


def main():
    # identidade própria na barra de tarefas (senão aparece o ícone do Python)
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MacroPad.App")
    except Exception:
        pass
    if "--standalone" in sys.argv:
        boot_standalone()
        return
    appicon.ensure_ico()
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "MacroPad_SingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:
        # já está rodando: só traz a janela para a frente (se não for para abrir escondido)
        if "--hidden" not in sys.argv:
            u = ctypes.windll.user32
            h = u.FindWindowW(None, "MacroPad")
            if h:
                u.ShowWindow(h, 9)  # SW_RESTORE
                u.SetForegroundWindow(h)
            else:
                u.MessageBoxW(0, "O MacroPad já está aberto (ícone na bandeja, perto do relógio).", "MacroPad", 0x40)
        return
    App(show="--hidden" not in sys.argv).run()
    del mutex
