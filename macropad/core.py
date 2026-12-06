"""Núcleo: recebe gestos, escolhe o perfil pela janela ativa e executa as ações."""
import os
import queue
import subprocess
import threading
import time
import ctypes
from ctypes import wintypes

import comtypes

from . import audio, config, media, winput
from .device import Device, is_connected
from .gestures import GestureEngine
from .keyhook import KeyHook
from .leds import LedManager
from .osd import VolumeOSD

user32 = ctypes.WinDLL("user32", use_last_error=True)
MOUSEEVENTF_WHEEL = 0x0800


def _nice_name(exe):
    """'youtube music.exe' -> 'YouTube Music'; 'chrome.exe' -> 'Chrome'."""
    n = exe[:-4] if exe.lower().endswith(".exe") else exe
    known = {"youtube music": "YouTube Music", "msedge": "Edge", "vlc": "VLC", "obs64": "OBS"}
    return known.get(n.lower(), n[:1].upper() + n[1:])


class Core:
    def __init__(self, on_status=None):
        self.cfg = config.load()
        self.layer = 0
        self.paused = False
        self.on_status = on_status or (lambda: None)
        self.fg_exe = ""
        self.profile_idx = 0
        self.last_action = ""
        self.leds = LedManager()
        self.osd = VolumeOSD()
        self.jobs = queue.Queue()
        self.engine = GestureEngine(self._fire, self.has_binding)
        self.hook = KeyHook(self._on_raw)
        # para a tela mostrar ao vivo
        self.pressed = set()
        self.last_gesture = {"gesture": "", "desc": "", "t": 0.0, "seq": 0}
        self.mic_muted = False
        self.win_mic_muted = False
        self.app_muted = False  # mudo de app (ex.: Discord) controlado por atalho: o app só "lembra" o estado
        self._dev_changed = threading.Event()
        self.ignore_pids = set()  # a janela de configuração (outro processo) não conta como "app em foco"

    def _log(self, msg):
        """Registro curto em %APPDATA%/MacroPad/debug.log (para diagnosticar gestos)."""
        try:
            path = os.path.join(config.CONFIG_DIR, "debug.log")
            if os.path.exists(path) and os.path.getsize(path) > 200_000:
                os.replace(path, path + ".old")
            with open(path, "a", encoding="utf-8") as f:
                ms = int(time.time() * 1000) % 1000
                f.write(f"{time.strftime('%H:%M:%S')}.{ms:03d} {msg}\n")
        except OSError:
            pass

    def _on_raw(self, name, down):
        self._log(f"tecla {name} {'DESCE' if down else 'sobe'}")
        if name in ("cw", "ccw"):
            if down:
                self.pressed.add(name)
                threading.Timer(0.15, self.pressed.discard, args=(name,)).start()
        elif down:
            self.pressed.add(name)
        else:
            self.pressed.discard(name)
        self.engine.on_event(name, down)

    # ---------- ciclo de vida ----------
    def start(self):
        threading.Thread(target=self._worker, name="acoes", daemon=True).start()
        threading.Thread(target=self._watch, name="watch", daemon=True).start()
        threading.Thread(target=self._watch_focus, name="foco", daemon=True).start()
        self.hook.start()
        self._update_led_base()
        threading.Thread(target=self.set_hw_mode, args=("app",), daemon=True).start()

    def stop(self):
        self.hook.stop()
        self.leds.stop()
        self.set_hw_mode("standalone")

    # ---------- o que fica gravado no macropad ----------
    def standalone_on(self):
        st = self.cfg.get("standalone", {})
        return bool(st.get("enabled") and st.get("keys"))

    def set_hw_mode(self, mode):
        """'app' = F13..F18 (o app decide tudo); 'standalone' = ações fixas que funcionam sem o app."""
        if not self.standalone_on():
            return
        try:
            if mode == "standalone":
                Device().program_standalone(self.cfg["standalone"]["keys"])
            else:
                Device().program_fkeys()
            self._log(f"macropad gravado: {mode}")
        except Exception as e:
            self._log(f"falha ao gravar {mode}: {e}")

    def reload(self):
        self.cfg = config.load()
        self.layer = min(self.layer, len(self.profile()["layers"]) - 1)
        self._update_led_base()
        self.on_status()

    def set_paused(self, p):
        self.paused = p
        self.hook.enabled = not p
        # pausado = macropad volta a funcionar sozinho (modo sem app)
        threading.Thread(target=self.set_hw_mode, args=("standalone" if p else "app",), daemon=True).start()
        self.on_status()

    # ---------- perfis / camadas ----------
    def profile(self):
        ps = self.cfg["profiles"]
        return ps[self.profile_idx] if self.profile_idx < len(ps) else ps[0]

    def _pick_profile(self, exe):
        for i, p in enumerate(self.cfg["profiles"]):
            if i and exe and exe in [a.lower() for a in p.get("apps", [])]:
                return i
        return 0

    def lookup(self, gesture):
        p = self.profile()
        layers = p["layers"]
        lay = layers[min(self.layer, len(layers) - 1)]
        act = lay.get("bindings", {}).get(gesture)
        if act is None and self.profile_idx and p.get("inherit", True):
            base = self.cfg["profiles"][0]["layers"]
            act = base[min(self.layer, len(base) - 1)].get("bindings", {}).get(gesture)
        return act if act and act.get("type") != "none" else None

    def has_binding(self, gesture):
        return self.lookup(gesture) is not None

    def layer_name(self):
        layers = self.profile()["layers"]
        return layers[min(self.layer, len(layers) - 1)].get("name", f"Camada {self.layer + 1}")

    def _set_layer(self, idx):
        n = len(self.profile()["layers"])
        self.layer = idx % n
        self._update_led_base()
        if self.cfg["led"].get("layer_flash", True):
            self.leds.flash(self.layer + 1)
        self.on_status()

    def _update_mute_light(self):
        self.mic_muted = self.win_mic_muted or self.app_muted
        self.leds.set_mic_alert(self.mic_muted and self.cfg["led"].get("mic_alert", True))

    def _update_led_base(self):
        layers = self.profile()["layers"]
        self.leds.set_base(layers[min(self.layer, len(layers) - 1)].get("led", 1))

    # ---------- execução ----------
    def _fire(self, gesture):
        act = self.lookup(gesture)
        self._log(f"  gesto {gesture} -> {config.describe(act) if act else 'sem ação'} [{self.fg_exe}]")
        self.last_gesture = {"gesture": gesture, "desc": config.describe(act) if act else "",
                             "t": time.time(), "seq": self.last_gesture["seq"] + 1}
        if act:
            self.jobs.put((gesture, act))

    def _worker(self):
        comtypes.CoInitialize()
        while True:
            gesture, act = self.jobs.get()
            try:
                self.run_action(act)
                self.last_action = f"{gesture}: {config.describe(act)}"
                print(time.strftime("%H:%M:%S"), self.last_action, f"[{self.fg_exe}]", flush=True)
            except Exception as e:
                self.last_action = f"{gesture}: ERRO {e}"
                print(self.last_action)

    def _show_volume(self, exe):
        """Barra na tela com o volume de `exe` (ou o geral, se exe for None)."""
        if not self.cfg.get("ui", {}).get("volume_osd", True):
            return
        try:
            st = audio.app_state(exe) if exe else None
            label = _nice_name(exe) if st else "Volume geral"
            self.osd.show(label, *(st or audio.master_state()))
        except Exception:
            pass

    def run_action(self, a):
        t = a.get("type")
        if t == "volume":
            target, step = a.get("target", "focused"), float(a.get("step", 2))
            if target == "master":
                audio.master_change(step)
                self._show_volume(None)
            else:
                exe = self.fg_exe if target == "focused" else target
                if audio.app_change(exe, step) is not None:
                    self._show_volume(exe)
                elif target == "focused":
                    audio.master_change(step)  # app sem áudio: mexe no geral
                    self._show_volume(None)
        elif t == "mute":
            target = a.get("target", "focused")
            if target == "master":
                audio.master_toggle_mute()
                self._show_volume(None)
            else:
                exe = self.fg_exe if target == "focused" else target
                if audio.app_toggle_mute(exe) is not None:
                    self._show_volume(exe)
                elif target == "focused":
                    audio.master_toggle_mute()
                    self._show_volume(None)
        elif t == "media":
            key = a.get("key", "play_pause")
            # player escolhido; se não estiver aberto, tecla de mídia normal (Windows decide)
            if media.command(a.get("app", ""), key) is None:
                winput.tap_vk(winput.VK[key])
        elif t == "mic":
            op = a.get("op", "toggle")
            self.win_mic_muted = audio.mic_toggle() if op == "toggle" else audio.mic_set(op == "mute")
            self._update_mute_light()
        elif t == "keys":
            winput.press_combo(a.get("keys", ""))
            if a.get("mute_light"):  # este atalho muta/desmuta (ex.: Discord): acende a luz enquanto mutado
                self.app_muted = not self.app_muted
                self._update_mute_light()
        elif t == "mute_light":  # só troca a luz (para acertar se mutou pelo próprio Discord)
            op = a.get("op", "toggle")
            self.app_muted = (not self.app_muted) if op == "toggle" else (op == "on")
            self._update_mute_light()
        elif t == "text":
            winput.type_text(a.get("text", ""))
        elif t == "run":
            target = os.path.expandvars(a.get("target", ""))
            args = a.get("args", "")
            if args:
                subprocess.Popen(f'"{target}" {args}', shell=False)
            else:
                os.startfile(target)
        elif t == "command":
            flags = subprocess.CREATE_NO_WINDOW if a.get("hidden", True) else 0
            subprocess.Popen(["powershell", "-NoProfile", "-Command", a.get("command", "")],
                             creationflags=flags)
        elif t == "scroll":
            user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, int(a.get("amount", 1)) * 120, 0)
        elif t == "layer":
            op = a.get("op", "next")
            if op == "next":
                self._set_layer(self.layer + 1)
            elif op == "prev":
                self._set_layer(self.layer - 1)
            else:
                self._set_layer(int(a.get("layer", 1)) - 1)
        elif t == "led":
            self.leds.set_base(int(a.get("mode", 1)))

    # ---------- vigia: janela ativa, microfone, conexão ----------
    def _check_focus(self):
        exe = audio.foreground_exe(ignore_pids={os.getpid(), *self.ignore_pids})
        if exe:
            self.fg_exe = exe
            idx = self._pick_profile(exe)
            if idx != self.profile_idx:
                self.profile_idx = idx
                self.layer = 0
                self._update_led_base()
                self.on_status()

    def _watch_focus(self):
        """O Windows avisa quando a janela da frente muda (em vez de perguntar várias vezes por segundo)."""
        proc_t = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                    wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
        u = ctypes.windll.user32
        u.SetWinEventHook.restype = wintypes.HANDLE
        u.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, proc_t,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]

        def cb(*_):
            try:
                self._check_focus()
            except Exception:
                pass

        self._focus_cb = proc_t(cb)  # guarda a referência (senão o Python a apaga)
        EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MINIMIZEEND = 0x0003, 0x0017
        for ev in (EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MINIMIZEEND):
            u.SetWinEventHook(ev, ev, None, self._focus_cb, 0, 0, 0)  # WINEVENT_OUTOFCONTEXT
        self._check_focus()
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))

    def device_changed(self):
        """Chamado quando o Windows avisa que algum aparelho USB entrou/saiu."""
        self._dev_changed.set()

    def _watch(self):
        """Microfone a cada 2 s; macropad só quando o Windows avisa de USB (ou a cada 15 s, por garantia)."""
        comtypes.CoInitialize()
        was_connected = None
        last_conn_check = 0
        while True:
            self.win_mic_muted = audio.mic_is_muted()
            self._update_mute_light()
            now = time.monotonic()
            if self._dev_changed.is_set() or now - last_conn_check > 15:
                if self._dev_changed.is_set():
                    self._dev_changed.clear()
                    time.sleep(0.5)  # o Windows avisa antes do aparelho terminar de subir
                last_conn_check = time.monotonic()
                c = is_connected()
                if c != was_connected:
                    prev, was_connected = was_connected, c
                    self.connected = c
                    self.leds.online = c
                    if c:
                        self.leds._current = None
                        self.leds._wake.set()
                        if prev is False and not self.paused:
                            self.set_hw_mode("app")  # replugou (pode ter vindo de outro PC)
                    self.on_status()
            self._dev_changed.wait(2.0)

    connected = False

    def program_device(self):
        Device().program_fkeys()
