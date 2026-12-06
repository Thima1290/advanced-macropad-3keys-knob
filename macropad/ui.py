"""Janela de configuração, em um processo separado do motor.

O motor (teclas, bandeja, LEDs) roda sozinho e leve. Este processo só existe enquanto a janela
está aberta: ao fechar ou minimizar para a bandeja ele termina, e o Edge embutido (WebView2)
sai junto, liberando a memória. As funções da tela são repassadas ao motor por uma conexão
local (127.0.0.1) protegida por uma chave aleatória que o motor passa ao abrir a janela.
"""
import ctypes
import os
import sys
import threading
from multiprocessing.connection import Client

import webview

from . import icon as appicon

HERE = os.path.dirname(os.path.abspath(__file__))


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


class Remote:
    """Chama uma função do motor e devolve o resultado."""

    def __init__(self, on_lost):
        port, key = os.environ["MACROPAD_IPC"].split(":")
        self._conn = Client(("127.0.0.1", int(port)), authkey=bytes.fromhex(key))
        self._lock = threading.Lock()
        self._on_lost = on_lost

    def __call__(self, name, *args):
        try:
            with self._lock:
                self._conn.send((name, args))
                ok, res = self._conn.recv()
        except (EOFError, OSError):
            self._on_lost()  # o motor fechou (Sair): fecha a janela também
            raise RuntimeError("MacroPad fechado")
        if not ok:
            raise RuntimeError(res)
        return res


class UiApi:
    """O que a tela chama via window.pywebview.api.* (mesmos nomes e parâmetros do bridge.Api)."""

    def __init__(self, ui):
        self._ui = ui
        self._r = ui.remote

    # repassadas ao motor
    def get_config(self): return self._r("get_config")
    def save_config(self, cfg): return self._r("save_config", cfg)
    def reset_config(self): return self._r("reset_config")
    def describe(self, action): return self._r("describe", action)
    def set_paused(self, p): return self._r("set_paused", p)
    def audio_apps(self): return self._r("audio_apps")
    def media_players(self): return self._r("media_players")
    def window_apps(self): return self._r("window_apps")
    def test_action(self, action): return self._r("test_action", action)
    def program_device(self): return self._r("program_device")
    def led_preview(self, mode): return self._r("led_preview", mode)
    def get_startup(self): return self._r("get_startup")
    def set_startup(self, on): return self._r("set_startup", on)
    def open_config_folder(self): return self._r("open_config_folder")

    def get_state(self):
        s = self._r("get_state")
        s["visible"] = self._ui.is_visible()
        return s

    # da própria janela
    def browse_file(self):
        r = self._ui.window.create_file_dialog(webview.OPEN_DIALOG)
        return r[0] if r else ""

    def hide(self):
        self._ui.close()
        return True


class Ui:
    def __init__(self):
        self.hwnd = None
        self.remote = Remote(on_lost=self.close)
        self.remote("_hello", os.getpid())  # o motor ignora esta janela ao escolher o perfil pelo app em foco
        self.api = UiApi(self)
        self.window = webview.create_window(
            "MacroPad", os.path.join(HERE, "web", "index.html"), js_api=self.api,
            width=1240, height=820, min_size=(1000, 680), background_color="#0f1117")
        self.window.events.shown += self._apply_icon
        self.window.events.loaded += self._apply_icon
        self.window.events.minimized += self._on_minimized
        self.window.events.restored += self._wake_screen

    def _on_minimized(self):
        # minimizar = ir para a bandeja: fecha a janela (o motor segue no ícone perto do relógio)
        try:
            if self.remote("get_config").get("ui", {}).get("minimize_to_tray", True):
                self.close()
        except Exception:
            pass

    def close(self):
        try:
            self.window.destroy()
        except Exception:
            os._exit(0)

    def _apply_icon(self):
        try:
            self.hwnd = self.window.native.Handle.ToInt64()
            set_window_icon(self.hwnd, appicon.ensure_ico())
        except Exception:
            pass
        self._wake_screen()

    def is_visible(self):
        """Janela aparecendo (não minimizada)."""
        u = ctypes.windll.user32
        return bool(self.hwnd and u.IsWindowVisible(ctypes.c_void_p(self.hwnd))
                    and not u.IsIconic(ctypes.c_void_p(self.hwnd)))

    def _wake_screen(self):
        # minimizada a tela fica quase parada; isto a acorda na hora
        try:
            self.window.evaluate_js("window.mpVisible && mpVisible()")
        except Exception:
            pass

    def run(self):
        webview.start(debug="--debug" in sys.argv, http_port=free_port())


def run_ui():
    try:
        ui = Ui()
    except Exception:
        return  # motor não está rodando
    ui.run()
