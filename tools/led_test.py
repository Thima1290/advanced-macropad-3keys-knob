import sys, time
sys.path.insert(0, __file__.rsplit("\\", 2)[0])
from macropad.device import Device

with Device() as d:
    for mode in (0, 1, 2, 0, 1, 2):
        print(f">>> Modo de LED {mode}  (olhe o macropad)", flush=True)
        d.send(0xA1, 0x01); time.sleep(0.1)
        d.send(0xB0, 0x18, mode); time.sleep(0.1)
        d.send(0xAA, 0xA1); time.sleep(0.3)
        time.sleep(4)
    print(">>> Fim.")
