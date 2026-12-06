"""Volume geral, volume por programa e microfone (Windows Core Audio via pycaw)."""
import ctypes
import threading
import time
from ctypes import wintypes

import psutil
from pycaw.pycaw import AudioUtilities

user32 = ctypes.WinDLL("user32", use_last_error=True)


def foreground_exe(ignore_pid=None):
    """Nome do .exe da janela ativa (minúsculo). Retorna "" para a própria janela do app."""
    hwnd = user32.GetForegroundWindow()
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if ignore_pid and pid.value == ignore_pid:
        return ""
    try:
        return psutil.Process(pid.value).name().lower()
    except Exception:
        return ""


def _clamp(v):
    return max(0.0, min(1.0, v))


# ---------- geral ----------
def _master():
    return AudioUtilities.GetSpeakers().EndpointVolume


def master_change(step_pct):
    ev = _master()
    v = _clamp(ev.GetMasterVolumeLevelScalar() + step_pct / 100)
    ev.SetMasterVolumeLevelScalar(v, None)
    if v > 0 and ev.GetMute():
        ev.SetMute(0, None)
    return v


def master_state():
    """(volume 0..1, mudo) do volume geral."""
    ev = _master()
    return ev.GetMasterVolumeLevelScalar(), bool(ev.GetMute())


def master_toggle_mute():
    ev = _master()
    m = not ev.GetMute()
    ev.SetMute(int(m), None)
    return m


# ---------- por programa ----------
def _sessions_for(exe):
    exe = exe.lower()
    out = []
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.Process and s.Process.name().lower() == exe:
                out.append(s)
        except Exception:
            pass
    return out


def app_change(exe, step_pct):
    """Retorna o novo volume (0..1) ou None se o programa não tem áudio."""
    ss = _sessions_for(exe)
    if not ss:
        return None
    v = None
    for s in ss:
        sav = s.SimpleAudioVolume
        v = _clamp(sav.GetMasterVolume() + step_pct / 100)
        sav.SetMasterVolume(v, None)
        if v > 0 and sav.GetMute():
            sav.SetMute(0, None)
    return v


def app_state(exe):
    """(volume 0..1, mudo) de um programa, ou None se ele não tem áudio."""
    ss = _sessions_for(exe)
    if not ss:
        return None
    sav = ss[0].SimpleAudioVolume
    return sav.GetMasterVolume(), bool(sav.GetMute())


def app_toggle_mute(exe):
    ss = _sessions_for(exe)
    if not ss:
        return None
    m = not ss[0].SimpleAudioVolume.GetMute()
    for s in ss:
        s.SimpleAudioVolume.SetMute(int(m), None)
    return m


def apps_with_audio():
    names = set()
    for s in AudioUtilities.GetAllSessions():
        try:
            if s.Process:
                names.add(s.Process.name())
        except Exception:
            pass
    return sorted(names, key=str.lower)


# ---------- microfone ----------
_mic_local = threading.local()  # objeto COM: cada thread guarda o seu


def _mic():
    # guarda o microfone por 30 s: procurar o aparelho toda vez gasta mais que ler o mudo
    now = time.monotonic()
    if getattr(_mic_local, "ep", None) is None or now - _mic_local.t > 30:
        _mic_local.ep = AudioUtilities.GetMicrophone().EndpointVolume
        _mic_local.t = now
    return _mic_local.ep


def mic_is_muted():
    try:
        return bool(_mic().GetMute())
    except Exception:
        _mic_local.ep = None  # trocou/tirou o microfone: procura de novo na próxima
        return False


def mic_set(muted: bool):
    _mic().SetMute(int(muted), None)
    return muted


def mic_toggle():
    return mic_set(not mic_is_muted())
