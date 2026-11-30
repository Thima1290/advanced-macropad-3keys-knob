"""Mostra eventos de tecla F13-F24 (apertar/soltar) com tempo, para testar o macropad."""
import ctypes, time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
WH_KEYBOARD_LL, WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 13, 0x100, 0x101, 0x104, 0x105
VK_F13 = 0x7C

class KBD(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
t0 = time.perf_counter()

@PROC
def hook(n, w, l):
    k = ctypes.cast(l, ctypes.POINTER(KBD)).contents
    if VK_F13 <= k.vkCode <= VK_F13 + 11:
        ev = "DOWN" if w in (WM_KEYDOWN, WM_SYSKEYDOWN) else "UP  "
        print(f"{time.perf_counter()-t0:8.3f}s  F{13 + k.vkCode - VK_F13}  {ev}", flush=True)
        return 1  # engole a tecla
    return user32.CallNextHookEx(None, n, w, l)

h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, hook, None, 0)
print("Monitorando F13-F24... aperte rápido, segure cada botão ~2 s e gire o knob. Ctrl+C para sair.", flush=True)
msg = wintypes.MSG()
while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
    pass
