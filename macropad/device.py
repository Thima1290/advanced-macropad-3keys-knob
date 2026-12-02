"""Comunicação com o macropad CH57x (VID 1189 / PID 8890) pela interface HID de configuração.

Protocolo confirmado no app original (MINI KeyBoard) e em testes neste aparelho:
- interface vendor (usage page 0xFF00, MI_01), report ID 3, 64 bytes de dados;
- trocar camada:        A1 <camada>
- tecla (teclado):      <key_id> <(camada<<4)|1> <n> <i> <mod> <código>   ... depois AA AA (grava)
- LED:                  A1 01 · B0 18 <modo>  (AA A1 grava na flash; sem ele muda só na hora)
  modos: 0 = apagado, 1 = cor aleatória ao apertar, 2 = os 3 alternando cores
"""
import ctypes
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
        # trava entre processos também (o app e o "modo sem app" do login podem gravar juntos)
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.restype = ctypes.c_void_p
        mtx = k32.CreateMutexW(None, False, "MacroPad_DeviceWrite")
        k32.WaitForSingleObject(ctypes.c_void_p(mtx), 5000)
        try:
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
        finally:
            k32.ReleaseMutex(ctypes.c_void_p(mtx))
            k32.CloseHandle(ctypes.c_void_p(mtx))

    def set_led(self, mode: int, persist: bool = False):
        pk = [[0xA1, 0x01], [0xB0, 0x18, mode & 0xFF]]
        if persist:
            pk.append([0xAA, 0xA1])
        self._write_all(pk)

    def program_fkeys(self):
        """Grava F13..F18 nos 3 botões e no knob (camada 1): o app no PC decide o que cada um faz."""
        pk = [[0x00]]
        for key_id, code in HW_MAP.items():
            pk += [[0xFE, 0x01, 0x01, 0x01],
                   [key_id, 0x11, 1, 0, 0, 0],
                   [key_id, 0x11, 1, 1, 0, code],
                   [0xAA, 0xAA]]
        self._write_all(pk, gap=0.01)

    def program_standalone(self, mapping: dict):
        """Grava ações fixas no próprio macropad (funcionam sem o app, como no app original).

        mapping: {"b1": "ctrl+`", "b3": "printscreen", "ccw": "media:prev", ...}
        """
        pk = [[0x00]]
        for part, action in mapping.items():
            key_id = PART_IDS.get(part)
            if key_id is None or not action:
                continue
            pk.append([0xFE, 0x01, 0x01, 0x01])
            if action.startswith("media:"):
                code = MEDIA_CODES[action[6:]]
                pk.append([key_id, 0x12, code & 0xFF, code >> 8, 0, 0])
            else:
                strokes = [hid_combo(c) for c in action.split(",") if c.strip()][:5]
                n = len(strokes)
                pk.append([key_id, 0x11, n, 0, 0, 0])
                for i, (mod, code) in enumerate(strokes, 1):
                    pk.append([key_id, 0x11, n, i, mod, code])
            pk.append([0xAA, 0xAA])
        self._write_all(pk, gap=0.01)


# ---------- modo sem app: atalho do Windows -> código HID que o macropad manda ----------
PART_IDS = {"b1": BUTTONS[1], "b2": BUTTONS[2], "b3": BUTTONS[3],
            "ccw": KNOB_CCW, "knob": KNOB_PRESS, "cw": KNOB_CW}

MEDIA_CODES = {"play_pause": 0xCD, "next": 0xB5, "prev": 0xB6, "stop": 0xB7,
               "volume_up": 0xE9, "volume_down": 0xEA, "volume_mute": 0xE2}

MOD_BITS = {0x11: 0x01, 0x10: 0x02, 0x12: 0x04, 0x5B: 0x08}  # ctrl, shift, alt, win

# teclas que não dependem do layout (código virtual do Windows -> uso HID)
_VK_HID = {0x2C: 0x46, 0x2D: 0x49, 0x24: 0x4A, 0x21: 0x4B, 0x2E: 0x4C, 0x23: 0x4D, 0x22: 0x4E,
           0x27: 0x4F, 0x25: 0x50, 0x28: 0x51, 0x26: 0x52, 0x5D: 0x65, 0x13: 0x48, 0x90: 0x53,
           0x91: 0x47, 0x6F: 0x54, 0x6A: 0x55, 0x6D: 0x56, 0x6B: 0x57, 0x6E: 0x63, 0x60: 0x62,
           **{0x61 + i: 0x59 + i for i in range(9)},           # num1..num9
           **{0x7C + i: 0x68 + i for i in range(12)}}          # F13..F24

# scancode (conjunto 1, o que o Windows usa) -> uso HID, para o resto do teclado
_SC_HID = {0x01: 0x29, 0x0C: 0x2D, 0x0D: 0x2E, 0x0E: 0x2A, 0x0F: 0x2B, 0x1A: 0x2F, 0x1B: 0x30,
           0x1C: 0x28, 0x27: 0x33, 0x28: 0x34, 0x29: 0x35, 0x2B: 0x31, 0x33: 0x36, 0x34: 0x37,
           0x35: 0x38, 0x39: 0x2C, 0x3A: 0x39, 0x56: 0x64, 0x57: 0x44, 0x58: 0x45, 0x73: 0x87,
           **{0x02 + i: 0x1E + i for i in range(10)},          # 1..0
           **{0x3B + i: 0x3A + i for i in range(10)}}          # F1..F10
for _sc, _hid in zip(range(0x10, 0x1A), (0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13)):
    _SC_HID[_sc] = _hid  # q w e r t y u i o p
for _sc, _hid in zip(range(0x1E, 0x27), (0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F)):
    _SC_HID[_sc] = _hid  # a s d f g h j k l
for _sc, _hid in zip(range(0x2C, 0x33), (0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10)):
    _SC_HID[_sc] = _hid  # z x c v b n m


def hid_combo(combo: str):
    """'ctrl+shift+m' -> (modificadores, código HID). Usa o mesmo mapeamento que o app usa
    ao mandar o atalho (winput), então a tecla física é a mesma nos dois modos."""
    import ctypes
    from .winput import parse_combo
    mod, code = 0, 0
    for vk in parse_combo(combo):
        if vk in MOD_BITS:
            mod |= MOD_BITS[vk]
        elif vk in _VK_HID:
            code = _VK_HID[vk]
        else:
            sc = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
            if sc not in _SC_HID:
                raise ValueError(f"tecla sem equivalente no macropad: {combo}")
            code = _SC_HID[sc]
    return mod, code
