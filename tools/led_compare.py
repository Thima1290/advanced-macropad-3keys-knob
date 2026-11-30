"""Compara envio por hidapi x WriteFile direto (igual à HidLibrary do app original)."""
import sys, time
import hid, win32file, pywintypes
sys.path.insert(0, __file__.rsplit("\\", 2)[0])
from macropad.device import find_path

PATH = find_path()

def pkts(mode):
    return [bytes([3, 0xA1, 0x01]), bytes([3, 0xB0, 0x18, mode]), bytes([3, 0xAA, 0xA1])]

def via_hidapi(mode):
    h = hid.device(); h.open_path(PATH)
    for p in pkts(mode):
        print("   hidapi write ->", h.write(p.ljust(65, b"\0")))
        time.sleep(0.05)
    h.close()

def via_writefile(mode):
    f = win32file.CreateFile(PATH.decode(), win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                             win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE, None,
                             win32file.OPEN_EXISTING, 0, None)
    for p in pkts(mode):
        print("   WriteFile ->", win32file.WriteFile(f, p.ljust(65, b"\0")))
        time.sleep(0.05)
    f.Close()

for s in (5, 4, 3, 2, 1):
    print(f"Começa em {s}...", flush=True); time.sleep(1)
for label, fn, mode in [("A: hidapi, modo 0 (apagar)", via_hidapi, 0),
                        ("B: WriteFile, modo 2 (alternando)", via_writefile, 2),
                        ("C: hidapi, modo 0 (apagar)", via_hidapi, 0),
                        ("D: WriteFile, modo 1 (aleatório)", via_writefile, 1)]:
    print(">>>", label, flush=True)
    fn(mode)
    time.sleep(6)
print(">>> Fim.")
