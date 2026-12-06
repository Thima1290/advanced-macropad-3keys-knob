"""Ponto de entrada: motor (teclas, bandeja, LEDs) + janela de configuração sob demanda.

A janela (pywebview/WebView2) roda em outro processo (ui.py), que só existe enquanto ela está
aberta: com o app na bandeja não fica nenhum navegador embutido gastando memória.
"""
import ctypes
import os
import secrets
import subprocess
import sys
import threading
import winreg
from multiprocessing.connection import Listener

import pystray
from . import icon as appicon
from .bridge import Api
from .core import Core

APP_NAME = "MacroPad"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
HERE = os.path.dirname(os.path.abspath(__file__))
WM_OPEN_UI = 0x8001  # WM_APP + 1: outra cópia do app pediu para abrir a janela


def make_icon(active=True, connected=True):
    state = "paused" if not active else ("normal" if connected else "offline")
    return appicon.draw(64, state)


def pythonw():
    return os.path.join(os.path.dirname(sys.executable), "pythonw.exe")


def startup_cmd():
    return f'"{pythonw()}" "{os.path.join(os.path.dirname(HERE), "MacroPad.pyw")}" --hidden'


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
        self.show_at_start = show
        self.core = Core(on_status=self.refresh)
        self.api = Api(self)
        self.ui_proc = None  # processo da janela (só existe com ela aberta)
        self.ui_pid = None   # pid real da janela (o pythonw do venv é só um lançador)
        self._ui_lock = threading.Lock()
        self._key = secrets.token_bytes(32)
        self._listener = Listener(("127.0.0.1", 0), authkey=self._key)
        self.icon = pystray.Icon(APP_NAME, make_icon(), APP_NAME, menu=self._menu())
        try:
            set_boot_standalone(self.core.standalone_on())
        except OSError:
            pass

    # ---------- conversa com a janela ----------
    def _serve(self):
        while not self.quitting:
            try:
                conn = self._listener.accept()
            except Exception:
                continue  # chave errada ou conexão caiu
            threading.Thread(target=self._handle, args=(conn,), name="janela", daemon=True).start()

    def _handle(self, conn):
        with conn:
            while True:
                try:
                    name, args = conn.recv()
                except (EOFError, OSError):
                    break
                try:
                    if name == "_hello":
                        self.ui_pid = int(args[0])
                        self.core.ignore_pids = {self.ui_pid}
                        res = (True, None)
                    elif name.startswith("_") or not callable(getattr(self.api, name, None)):
                        res = (False, f"função desconhecida: {name}")
                    else:
                        res = (True, getattr(self.api, name)(*args))
                except Exception as e:
                    res = (False, str(e))
                try:
                    conn.send(res)
                except OSError:
                    break
        self.ui_pid = None

    def _ui_window(self):
        """Janela do processo da tela, se estiver aberta."""
        from ctypes import wintypes
        u = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value == self.ui_pid and u.IsWindowVisible(h):
                found.append(h)
                return False
            return True

        if self.ui_pid:
            u.EnumWindows(cb, 0)
        return found[0] if found else None

    def show(self):
        """Abre a janela (cria o processo dela) ou traz para a frente se já estiver aberta."""
        with self._ui_lock:
            if self.ui_proc and self.ui_proc.poll() is None:
                h = self._ui_window()
                if h:
                    u = ctypes.windll.user32
                    u.ShowWindow(h, 9)  # SW_RESTORE
                    u.SetForegroundWindow(h)
                return
            port = self._listener.address[1]
            env = dict(os.environ, MACROPAD_IPC=f"{port}:{self._key.hex()}")
            args = [pythonw(), os.path.join(os.path.dirname(HERE), "MacroPad.pyw"), "--ui"]
            if "--debug" in sys.argv:
                args.append("--debug")
            self.ui_proc = subprocess.Popen(args, env=env)

    def _close_ui(self):
        p, pid = self.ui_proc, self.ui_pid
        for x in (pid, p.pid if p else None):
            if x:
                try:
                    os.kill(x, 9)
                except OSError:
                    pass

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
        self._close_ui()
        self.core.stop()
        self.icon.stop()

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
        """Janela invisível que recebe avisos do Windows: desligar/sair (grava o modo sem app),
        USB plugado/desplugado (evita ficar procurando o macropad o tempo todo) e o pedido
        de abrir a janela vindo de outra cópia do app."""
        import win32con
        import win32gui

        def proc(hwnd, msg, wp, lp):
            if msg == win32con.WM_QUERYENDSESSION:
                self.core._log("Windows desligando/saindo")
                self.core.set_hw_mode("standalone")
                return True
            if msg == win32con.WM_DEVICECHANGE:
                self.core.device_changed()  # plugou/desplugou algo: confere o macropad
            if msg == WM_OPEN_UI:
                self.show()
                return 0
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
        threading.Thread(target=self._serve, name="servidor", daemon=True).start()
        self.core.start()
        if self.show_at_start:
            self.show()
        self.icon.run()


def main():
    # identidade própria na barra de tarefas (senão aparece o ícone do Python)
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MacroPad.App")
    except Exception:
        pass
    if "--standalone" in sys.argv:
        boot_standalone()
        return
    if "--ui" in sys.argv:
        from .ui import run_ui
        run_ui()
        return
    appicon.ensure_ico()
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "MacroPad_SingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:
        # já está rodando: pede para ele abrir a janela (se não for para abrir escondido)
        if "--hidden" not in sys.argv:
            u = ctypes.windll.user32
            h = u.FindWindowW("MacroPadShutdownWatch", None)
            if h:
                u.AllowSetForegroundWindow(-1)  # deixa a janela nova vir para a frente
                u.PostMessageW(h, WM_OPEN_UI, 0, 0)
            else:
                u.MessageBoxW(0, "O MacroPad já está aberto (ícone na bandeja, perto do relógio).", "MacroPad", 0x40)
        return
    from . import config
    cfg = config.load()
    # "Abrir direto na bandeja" (padrão): abre só o ícone perto do relógio, sem janela.
    # Na primeira vez (guia ainda não visto) a janela abre, para a pessoa achar o app.
    in_tray = cfg.get("ui", {}).get("start_in_tray", True) and cfg.get("seen_tour")
    App(show="--hidden" not in sys.argv and not in_tray).run()
    del mutex
