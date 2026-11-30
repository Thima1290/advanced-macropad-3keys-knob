"""Ícone do MacroPad: quadrado roxo com o knob em cima e as 3 teclas embaixo."""
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ICO_PATH = os.path.join(HERE, "assets", "macropad.ico")

COLORS = {  # (topo, base) do degradê
    "normal": ((160, 128, 255), (106, 69, 240)),
    "paused": ((255, 184, 77), (226, 128, 24)),
    "offline": ((150, 150, 165), (95, 95, 110)),
}


def draw(size=256, state="normal"):
    S = 1024  # desenha grande e reduz (bordas suaves)
    top, bot = COLORS[state]
    grad = Image.new("RGBA", (1, S))
    for y in range(S):
        f = y / (S - 1)
        grad.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * f) for i in range(3)) + (255,))
    grad = grad.resize((S, S))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((24, 24, S - 24, S - 24), radius=230, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    white, dark = (255, 255, 255, 255), (40, 22, 110, 255)
    # knob
    cx, cy, r = S // 2, 350, 168
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=white)
    d.ellipse((cx - r + 44, cy - r + 44, cx + r - 44, cy + r - 44), fill=dark)
    d.rounded_rectangle((cx - 18, cy - r + 64, cx + 18, cy - 20), radius=18, fill=white)  # marcador
    # 3 teclas
    w, gap, y0, y1 = 208, 52, 610, 840
    x = (S - (3 * w + 2 * gap)) // 2
    for _ in range(3):
        d.rounded_rectangle((x, y0, x + w, y1), radius=48, fill=white)
        x += w + gap
    return img.resize((size, size), Image.LANCZOS)


def ensure_ico():
    if not os.path.exists(ICO_PATH):
        os.makedirs(os.path.dirname(ICO_PATH), exist_ok=True)
        draw(256).save(ICO_PATH, sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48),
                                        (64, 64), (128, 128), (256, 256)])
    return ICO_PATH
