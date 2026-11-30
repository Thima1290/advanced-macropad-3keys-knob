"""Teste de LED pelos botões: botão 1 = hidapi, botão 2 = HidLibrary. Cada aperto vai para o próximo modo."""
import ctypes, subprocess, sys, threading, time, queue
from ctypes import wintypes
import hid
sys.path.insert(0, __file__.rsplit("\\", 2)[0])
from macropad.device import find_path

PS1 = __file__.rsplit("\\", 1)[0] + "\\led_test_hidlibrary.ps1"
NOMES = {0: "APAGADO", 1: "ALEATÓRIO", 2: "ALTERNANDO"}
ORDEM = [0, 2, 1]
state = {"i": 0}
jobs = queue.Queue()

def via_hidapi(mode, commit=True):
    h = hid.device(); h.open_path(find_path())
    pk = [[0xA1, 1], [0xB0, 0x18, mode]] + ([[0xAA, 0xA1]] if commit else [])
    for p in pk:
        h.write(bytes([3, *p]).ljust(65, b"\0"))
    h.close()

def via_hidlibrary(mode):
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", PS1, "-Mode", str(mode)])

def worker():
    while True:
        how, mode = jobs.get()
        print(f">>> {how}: modo {mode} ({NOMES[mode]})", flush=True)
        via_hidapi(mode, commit=(how == "com gravação"))

threading.Thread(target=worker, daemon=True).start()

user32 = ctypes.WinDLL("user32", use_last_error=True)
class KBD(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]
PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK

@PROC
def hook(n, w, l):
    k = ctypes.cast(l, ctypes.POINTER(KBD)).contents
    if 0x7C <= k.vkCode <= 0x87:
        if w == 0x101:  # soltar
            if k.vkCode == 0x7C: jobs.put(("sem gravação", 2))
            elif k.vkCode == 0x7D: jobs.put(("sem gravação", 0))
            elif k.vkCode == 0x7E: jobs.put(("com gravação", 0))
        return 1
    return user32.CallNextHookEx(None, n, w, l)

h = user32.SetWindowsHookExW(13, hook, None, 0)
print("Pronto. Botão 1 = alternando SEM gravar, botão 2 = apagado SEM gravar, botão 3 = apagado COM gravação.", flush=True)
msg = wintypes.MSG()
while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
    pass
