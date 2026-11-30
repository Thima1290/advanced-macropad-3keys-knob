"""Captura F13..F18 (vindas do macropad) com um hook de teclado de baixo nível e as engole."""
import ctypes
import threading
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_QUIT = 0x0012
LLKHF_INJECTED = 0x10
VK_F13 = 0x7C

# F13..F18 -> nome da entrada física
VK_TO_INPUT = {VK_F13: "b1", VK_F13 + 1: "b2", VK_F13 + 2: "b3",
               VK_F13 + 3: "ccw", VK_F13 + 4: "knob", VK_F13 + 5: "cw"}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class KeyHook:
    """Chama on_event(nome, apertou: bool) para cada mudança real (ignora autorepeat)."""

    def __init__(self, on_event):
        self.on_event = on_event
        self._down = set()
        self._thread = None
        self._tid = None
        self._proc = HOOKPROC(self._hook)
        self.enabled = True

    def _hook(self, n, w, l):
        if n == 0:
            k = ctypes.cast(l, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            name = VK_TO_INPUT.get(k.vkCode)
            if name and self.enabled and not (k.flags & LLKHF_INJECTED):
                down = w in (WM_KEYDOWN, WM_SYSKEYDOWN)
                if down and name not in self._down:
                    self._down.add(name)
                    self._emit(name, True)
                elif not down and name in self._down:
                    self._down.discard(name)
                    self._emit(name, False)
                return 1  # engole a tecla
        return user32.CallNextHookEx(None, n, w, l)

    def _emit(self, name, down):
        try:
            self.on_event(name, down)
        except Exception as e:  # nunca deixar o hook morrer
            print("erro no evento:", e)

    def _run(self):
        self._tid = kernel32.GetCurrentThreadId()
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None, 0)
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(hook)

    def start(self):
        self._thread = threading.Thread(target=self._run, name="keyhook", daemon=True)
        self._thread.start()

    def stop(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
