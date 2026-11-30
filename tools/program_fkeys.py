"""Grava F13..F18 no macropad: botões 1-3 = F13-F15, knob esquerda/aperto/direita = F16/F17/F18."""
import sys
sys.path.insert(0, __file__.rsplit("\\", 2)[0])
from macropad.device import Device, BUTTONS, KNOB_CCW, KNOB_PRESS, KNOB_CW

F13 = 0x68
MAP = {BUTTONS[1]: F13, BUTTONS[2]: F13 + 1, BUTTONS[3]: F13 + 2,
       KNOB_CCW: F13 + 3, KNOB_PRESS: F13 + 4, KNOB_CW: F13 + 5}

with Device() as d:
    d.send()  # pacote de "acordar" (zeros)
    for key_id, code in MAP.items():
        d.bind_key(key_id, code)
print("Gravado.")
