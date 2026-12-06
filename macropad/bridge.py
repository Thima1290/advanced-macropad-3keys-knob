"""Funções que a tela (HTML) chama via window.pywebview.api.*"""
import os
import time

import psutil

from . import audio, config


def _com():
    try:
        import comtypes
        comtypes.CoInitialize()
    except OSError:
        pass


class Api:
    def __init__(self, app):
        self._app = app

    @property
    def _core(self):
        return self._app.core

    # ---------- configuração ----------
    def get_config(self):
        return self._core.cfg

    def save_config(self, cfg):
        config.save(cfg)
        self._core.reload()
        return True

    def reset_config(self):
        import copy
        cfg = copy.deepcopy(config.DEFAULT)
        cfg["seen_tour"] = True
        config.save(cfg)
        self._core.reload()
        return cfg

    def describe(self, action):
        return config.describe(action)

    # ---------- estado ao vivo ----------
    def get_state(self):
        c = self._core
        return {
            "connected": bool(c.connected),
            "paused": c.paused,
            "profile_idx": c.profile_idx,
            "layer": c.layer,
            "fg_exe": c.fg_exe,
            "pressed": sorted(c.pressed),
            "last": c.last_gesture,
            "mic_muted": c.mic_muted,
            "visible": self._app.is_visible(),
            "now": time.time(),
        }

    def set_paused(self, p):
        self._core.set_paused(bool(p))
        return self._core.paused

    # ---------- listas para os seletores ----------
    def audio_apps(self):
        _com()
        try:
            return audio.apps_with_audio()
        except Exception:
            return []

    def media_players(self):
        from . import media
        return media.players()

    def window_apps(self):
        """Programas abertos com janela (para escolher o app de um perfil)."""
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        pids = set()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            if user32.IsWindowVisible(h) and user32.GetWindowTextLengthW(h) > 0:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                pids.add(pid.value)
            return True

        user32.EnumWindows(cb, 0)
        names = set()
        me = os.getpid()
        for pid in pids:
            if pid == me:
                continue
            try:
                n = psutil.Process(pid).name()
                if n.lower() not in ("explorer.exe", "textinputhost.exe", "applicationframehost.exe",
                                     "systemsettings.exe", "msedgewebview2.exe"):
                    names.add(n)
            except Exception:
                pass
        return sorted(names, key=str.lower)

    # ---------- ações ----------
    def test_action(self, action):
        self._core.jobs.put(("teste", action))
        return True

    def browse_file(self):
        import webview
        r = self._app.window.create_file_dialog(webview.OPEN_DIALOG)
        return r[0] if r else ""

    def program_device(self):
        try:
            self._core.program_device()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def led_preview(self, mode):
        """Mostra um modo de LED; mode < 0 volta ao modo da camada atual."""
        if int(mode) < 0:
            self._core._update_led_base()
        else:
            self._core.leds.set_base(int(mode))
        return True

    # ---------- sistema ----------
    def get_startup(self):
        from .app import startup_enabled
        return startup_enabled()

    def set_startup(self, on):
        from .app import set_startup, startup_enabled
        set_startup(bool(on))
        return startup_enabled()

    def open_config_folder(self):
        os.startfile(config.CONFIG_DIR)
        return True

    def hide(self):
        self._app.window.hide()
        return True
