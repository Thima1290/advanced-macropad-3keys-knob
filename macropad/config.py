"""Configuração (perfis, camadas, gestos -> ações) salva em %APPDATA%\\MacroPad\\config.json."""
import copy
import json
import os

CONFIG_DIR = os.path.join(os.environ.get("APPDATA", "."), "MacroPad")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

# gesto -> descrição para a tela
GESTURES = [
    ("cw", "Knob → direita"), ("ccw", "Knob → esquerda"),
    ("knob.tap", "Knob: apertar"), ("knob.double", "Knob: apertar 2x"), ("knob.hold", "Knob: segurar"),
    ("knob+cw", "Knob apertado + direita"), ("knob+ccw", "Knob apertado + esquerda"),
    ("b1.tap", "Botão 1: toque"), ("b1.double", "Botão 1: toque 2x"), ("b1.hold", "Botão 1: segurar"),
    ("b1+cw", "Segurar 1 + knob direita"), ("b1+ccw", "Segurar 1 + knob esquerda"),
    ("b1+b2", "Segurar 1 + toque 2"), ("b1+b3", "Segurar 1 + toque 3"),
    ("b2.tap", "Botão 2: toque"), ("b2.double", "Botão 2: toque 2x"), ("b2.hold", "Botão 2: segurar"),
    ("b2+cw", "Segurar 2 + knob direita"), ("b2+ccw", "Segurar 2 + knob esquerda"),
    ("b2+b1", "Segurar 2 + toque 1"), ("b2+b3", "Segurar 2 + toque 3"),
    ("b3.tap", "Botão 3: toque"), ("b3.double", "Botão 3: toque 2x"), ("b3.hold", "Botão 3: segurar"),
    ("b3+cw", "Segurar 3 + knob direita"), ("b3+ccw", "Segurar 3 + knob esquerda"),
    ("b3+b1", "Segurar 3 + toque 1"), ("b3+b2", "Segurar 3 + toque 2"),
]

LED_MODES = {0: "Apagado", 1: "Acende ao apertar", 2: "Alternando cores"}


def A(type_, **kw):
    return {"type": type_, **kw}


DEFAULT = {
    "version": 1,
    "led": {"mic_alert": True, "layer_flash": True},
    # modo sem app: gravado no próprio macropad quando o app fecha/pausa (como no app original)
    "standalone": {
        "enabled": True,
        "keys": {"b1": "ctrl+shift+m", "b2": "ctrl+shift+d", "b3": "printscreen",
                 "ccw": "media:prev", "knob": "media:play_pause", "cw": "media:next"},
    },
    "profiles": [
        {
            "name": "Padrão",
            "apps": [],
            "layers": [
                {
                    "name": "Mídia e volume",
                    "led": 1,
                    "bindings": {
                        "cw": A("volume", target="focused", step=2),
                        "ccw": A("volume", target="focused", step=-2),
                        "knob+cw": A("volume", target="master", step=2),
                        "knob+ccw": A("volume", target="master", step=-2),
                        "knob.tap": A("mute", target="focused"),
                        "knob.double": A("mute", target="master"),
                        "knob.hold": A("layer", op="next"),
                        "b1.tap": A("media", key="play_pause"),
                        "b1.double": A("media", key="next"),
                        "b1.hold": A("media", key="prev"),
                        "b1+cw": A("volume", target="Discord.exe", step=2),
                        "b1+ccw": A("volume", target="Discord.exe", step=-2),
                        "b2.tap": A("mic", op="toggle"),
                        "b3.tap": A("keys", keys="win+shift+s"),
                        "b3.hold": A("keys", keys="ctrl+shift+esc"),
                        "b3+cw": A("volume", target="zen.exe", step=2),
                        "b3+ccw": A("volume", target="zen.exe", step=-2),
                    },
                },
                {
                    "name": "Atalhos",
                    "led": 2,
                    "bindings": {
                        "cw": A("scroll", amount=-1),
                        "ccw": A("scroll", amount=1),
                        "knob.hold": A("layer", op="next"),
                        "knob.tap": A("keys", keys="alt+tab"),
                        "b1.tap": A("keys", keys="ctrl+c"),
                        "b2.tap": A("keys", keys="ctrl+v"),
                        "b3.tap": A("keys", keys="ctrl+z"),
                        "b3.double": A("keys", keys="ctrl+y"),
                        "b1.hold": A("keys", keys="win+e"),
                        "b2.hold": A("keys", keys="win+d"),
                        "b3.hold": A("keys", keys="win+l"),
                    },
                },
                {
                    "name": "Clássico",
                    "led": 1,
                    "bindings": {
                        "cw": A("volume", target="master", step=2),
                        "ccw": A("volume", target="master", step=-2),
                        "knob.tap": A("mute", target="master"),
                        "knob.hold": A("layer", op="next"),
                        "b1.tap": A("media", key="prev"),
                        "b2.tap": A("media", key="play_pause"),
                        "b3.tap": A("media", key="next"),
                    },
                },
            ],
        }
    ],
}


def load():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        if cfg.get("profiles"):
            cfg.setdefault("led", copy.deepcopy(DEFAULT["led"]))
            cfg.setdefault("standalone", copy.deepcopy(DEFAULT["standalone"]))
            return cfg
    except FileNotFoundError:
        pass
    except Exception as e:
        print("config inválida, usando padrão:", e)
    cfg = copy.deepcopy(DEFAULT)
    save(cfg)
    return cfg


def save(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def describe(action):
    """Texto curto para mostrar uma ação na tela."""
    if not action:
        return "—"
    t = action.get("type")
    if t == "volume":
        alvo = {"focused": "app em foco", "master": "geral"}.get(action.get("target"), action.get("target"))
        s = action.get("step", 2)
        return f"Volume {alvo} {'+' if s > 0 else ''}{s}%"
    if t == "mute":
        alvo = {"focused": "app em foco", "master": "geral"}.get(action.get("target"), action.get("target"))
        return f"Mutar {alvo}"
    if t == "media":
        d = {"play_pause": "Play/Pause", "next": "Próxima faixa", "prev": "Faixa anterior",
             "stop": "Parar"}.get(action.get("key"), action.get("key"))
        app = action.get("app_name") or action.get("app")
        return f"{d} ({app})" if app else d
    if t == "mic":
        return {"toggle": "Microfone: mutar/desmutar", "mute": "Microfone: mutar",
                "unmute": "Microfone: desmutar"}[action.get("op", "toggle")]
    if t == "keys":
        return f"Atalho {action.get('keys', '')}" + (" (luz de mudo)" if action.get("mute_light") else "")
    if t == "mute_light":
        return "Só trocar a luz de mudo"
    if t == "text":
        return f"Digitar “{action.get('text', '')[:25]}”"
    if t == "run":
        return f"Abrir {os.path.basename(action.get('target', '')) or action.get('target', '')}"
    if t == "command":
        return f"Comando: {action.get('command', '')[:30]}"
    if t == "scroll":
        return f"Rolar {'para cima' if action.get('amount', 1) > 0 else 'para baixo'}"
    if t == "layer":
        op = action.get("op", "next")
        return {"next": "Próxima camada", "prev": "Camada anterior"}.get(op, f"Ir para camada {action.get('layer', 1)}")
    if t == "led":
        return f"LED: {LED_MODES.get(action.get('mode', 1))}"
    return t
