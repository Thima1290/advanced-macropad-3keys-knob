"""Envio de teclas e texto pelo SendInput."""
import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]

VK = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pgup": 0x21, "pageup": 0x21, "pgdn": 0x22, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "prtsc": 0x2C, "pause": 0x13, "capslock": 0x14, "numlock": 0x90,
    "scrolllock": 0x91, "apps": 0x5D, "menu": 0x5D, "comma": 0xBC, "virgula": 0xBC,
    "numadd": 0x6B, "numsub": 0x6D, "nummul": 0x6A, "numdiv": 0x6F, "numdec": 0x6E,
    **{f"num{i}": 0x60 + i for i in range(10)},
    "play_pause": 0xB3, "next": 0xB0, "prev": 0xB1, "stop": 0xB2,
    "volume_up": 0xAF, "volume_down": 0xAE, "volume_mute": 0xAD,
    **{f"f{i}": 0x6F + i for i in range(1, 25)},
}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B, 0x5D, 0x2C,
            0xB3, 0xB0, 0xB1, 0xB2, 0xAF, 0xAE, 0xAD}
MODIFIERS = {0x11, 0x10, 0x12, 0x5B}


def _kb(vk, up=False, scan=0, flags=0):
    i = INPUT(type=INPUT_KEYBOARD)
    f = flags | (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    i.u.ki = KEYBDINPUT(vk, scan, f, 0, 0)
    return i


def _send(inputs):
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def parse_combo(combo: str):
    """'ctrl+shift+m' -> [0x11, 0x10, 0x4D]."""
    vks = []
    for part in combo.lower().replace(" ", "").split("+"):
        if not part:
            continue
        if part in VK:
            vks.append(VK[part])
        elif len(part) == 1:
            r = user32.VkKeyScanW(ord(part))
            if r == -1:
                raise ValueError(f"tecla desconhecida: {part}")
            vks.append(r & 0xFF)
        else:
            raise ValueError(f"tecla desconhecida: {part}")
    return vks


def press_combo(combo: str):
    """Aceita várias combinações separadas por vírgula: 'ctrl+c, ctrl+v'."""
    for one in combo.split(","):
        vks = parse_combo(one)
        if not vks:
            continue
        _send([_kb(v) for v in vks] + [_kb(v, up=True) for v in reversed(vks)])
        time.sleep(0.02)


def tap_vk(vk):
    _send([_kb(vk), _kb(vk, up=True)])


def type_text(text: str):
    inputs = []
    for ch in text:
        if ch == "\n":
            inputs += [_kb(0x0D), _kb(0x0D, up=True)]
            continue
        for unit in _utf16_units(ch):
            inputs += [_kb(0, scan=unit, flags=KEYEVENTF_UNICODE),
                       _kb(0, up=True, scan=unit, flags=KEYEVENTF_UNICODE)]
    if inputs:
        _send(inputs)


def _utf16_units(ch):
    b = ch.encode("utf-16-le")
    return [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]
