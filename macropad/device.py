"""Comunicação com o macropad CH57x (VID 1189 / PID 8890) pela interface HID de configuração.

Protocolo confirmado no app original (MINI KeyBoard) e em testes neste aparelho:
- interface vendor (usage page 0xFF00, MI_01), report ID 3, 64 bytes de dados;
- trocar camada:        A1 <camada>
- tecla (teclado):      <key_id> <(camada<<4)|1> <n> <i> <mod> <código>   ... depois AA AA (grava)
- LED:                  A1 01 · B0 18 <modo>  (AA A1 grava na flash; sem ele muda só na hora)
  modos: 0 = apagado, 1 = cor aleatória ao apertar, 2 = os 3 alternando cores
"""
import threading
import time

import hid

VID, PID = 0x1189, 0x8890
REPORT_ID = 0x03

BUTTONS = {1: 0x01, 2: 0x02, 3: 0x03}
KNOB_CCW, KNOB_PRESS, KNOB_CW = 0x0D, 0x0E, 0x0F

LED_OFF, LED_PRESS, LED_CYCLE = 0, 1, 2

F13 = 0x68  # código HID de F13
# o que gravamos no macropad: tecla física -> F13..F18
HW_MAP = {BUTTONS[1]: F13, BUTTONS[2]: F13 + 1, BUTTONS[3]: F13 + 2,
          KNOB_CCW: F13 + 3, KNOB_PRESS: F13 + 4, KNOB_CW: F13 + 5}


class MacroPadNotFound(RuntimeError):
    pass


def find_path():
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == 0xFF00:
            return d["path"]
    raise MacroPadNotFound("Macropad não encontrado (VID 1189 / PID 8890)")


def is_connected():
    try:
        find_path()
        return True
    except MacroPadNotFound:
        return False


class Device:
    """Abre, envia e fecha a cada operação: aguenta replugar o cabo sem travar."""
    _lock = threading.Lock()

    def _write_all(self, packets, gap=0.004):
        with self._lock:
            h = hid.device()
            h.open_path(find_path())
            try:
                for p in packets:
                    buf = bytes([REPORT_ID, *p]).ljust(65, b"\0")
                    if h.write(buf) < 0:
                        raise IOError("Falha ao escrever no macropad")
                    time.sleep(gap)
            finally:
                h.close()

    def set_led(self, mode: int, persist: bool = False):
        pk = [[0xA1, 0x01], [0xB0, 0x18, mode & 0xFF]]
        if persist:
            pk.append([0xAA, 0xA1])
        self._write_all(pk)

    def program_fkeys(self):
        """Grava F13..F18 nos 3 botões e no knob (camada 1). Só precisa uma vez."""
        pk = [[0x00]]
        for key_id, code in HW_MAP.items():
            pk += [[0xFE, 0x01, 0x01, 0x01],
                   [key_id, 0x11, 1, 0, 0, 0],
                   [key_id, 0x11, 1, 1, 0, code],
                   [0xAA, 0xAA]]
        self._write_all(pk, gap=0.01)
