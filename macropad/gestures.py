"""Transforma apertar/soltar em gestos: toque, toque duplo, segurar e combinações.

Nomes de gestos:
  b1.tap  b1.double  b1.hold        (o mesmo para b2, b3 e knob)
  cw  ccw                           (girar o knob)
  b1+cw  b1+ccw  knob+cw  knob+ccw  (girar segurando um botão ou o próprio knob)
  b1+b2  b1+b3  b2+b1 ...           (segurar um botão e tocar outro)

Detalhe do hardware: quando o knob gira, o macropad manda "soltou" do botão que está
segurado ~1 ms antes do giro e não manda "apertou" de novo depois. Por isso:
  - em botões com ação de girar segurando, o "soltou" só vale depois de RELEASE_GRACE_MS
    sem giro; se vier giro, o botão continua contando como segurado ("segurado virtual");
  - o segurado virtual acaba após VIRTUAL_HOLD_MS sem girar (ou ao apertar de novo);
  - nesses botões o "segurar" só dispara ao soltar (senão segurar antes de girar
    dispararia o "segurar" sem querer).
"""
import threading
import time

PRESSABLE = ("b1", "b2", "b3", "knob")
HOLD_MS = 450
HOLD_RELEASE_MS = 300  # "segurar" que dispara ao soltar (botões com girar segurando)
DOUBLE_MS = 220  # espera por um 2º toque (toques duplos medidos: 63–216 ms)
RELEASE_GRACE_MS = 15  # o "soltou" falso do hardware vem ~1 ms antes do giro
VIRTUAL_HOLD_MS = 1500


class GestureEngine:
    def __init__(self, fire, has_binding):
        """fire(gesto) dispara a ação; has_binding(gesto) diz se existe ação para ele."""
        self.fire = fire
        self.has_binding = has_binding
        self.lock = threading.RLock()
        self.state = {p: {"down": False, "t": 0.0, "t_up": 0.0, "used": False,
                          "hold_timer": None, "pending_tap": None,
                          "release_timer": None, "virtual_timer": None} for p in PRESSABLE}

    # ---- entrada ----
    def on_event(self, name, down):
        with self.lock:
            if name in ("cw", "ccw"):
                if down:
                    self._rotate(name)
                return
            if down:
                self._press(name)
            else:
                self._release(name)

    # ---- internos ----
    def _timer(self, st, key, ms, fn, p):
        self._cancel(st, key)
        t = threading.Timer(ms / 1000, self._timer_cb, args=(key, fn, p))
        t.daemon = True
        st[key] = t
        t.start()

    def _timer_cb(self, key, fn, p):
        with self.lock:
            st = self.state[p]
            if st[key] is not threading.current_thread():
                return  # cancelado/substituído
            st[key] = None
            fn(p)

    @staticmethod
    def _cancel(st, key):
        if st[key]:
            st[key].cancel()
            st[key] = None

    def _has_rotate(self, p):
        return self.has_binding(f"{p}+cw") or self.has_binding(f"{p}+ccw")

    def _held_modifier(self, exclude=None):
        """Botão segurado mais antigo (serve de modificador)."""
        held = [(s["t"], p) for p, s in self.state.items() if s["down"] and p != exclude]
        return min(held)[1] if held else None

    def _rotate(self, direction):
        mod = self._held_modifier()
        if mod:
            st = self.state[mod]
            st["used"] = True
            self._cancel(st, "hold_timer")
            if st["release_timer"] or st["virtual_timer"]:
                # o "soltou" que veio junto com o giro era do hardware: continua segurado
                self._cancel(st, "release_timer")
                self._timer(st, "virtual_timer", VIRTUAL_HOLD_MS, self._virtual_end, mod)
            g = f"{mod}+{direction}"
            if self.has_binding(g):
                self.fire(g)
                return
            # sem ação para a combinação: cai no giro normal
        self.fire(direction)

    def _virtual_end(self, p):
        self.state[p]["down"] = False

    def _press(self, p):
        st = self.state[p]
        self._cancel(st, "release_timer")
        self._cancel(st, "virtual_timer")
        st["down"] = False
        mod = self._held_modifier(exclude=p)
        if mod:  # chord: segurando outro botão
            g = f"{mod}+{p}"
            if self.has_binding(g):
                self.state[mod]["used"] = True
                self._cancel(self.state[mod], "hold_timer")
                st.update(down=True, t=time.monotonic(), used=True)
                self.fire(g)
                return
        st.update(down=True, t=time.monotonic(), used=False)
        self._cancel(st, "hold_timer")
        if self.has_binding(f"{p}.hold") and not self._has_rotate(p):
            self._timer(st, "hold_timer", HOLD_MS, self._hold_fire, p)

    def _hold_fire(self, p):
        st = self.state[p]
        if st["down"] and not st["used"]:
            st["used"] = True
            self._flush_pending(p)
            self.fire(f"{p}.hold")

    def _release(self, p):
        st = self.state[p]
        if not st["down"] or st["release_timer"] or st["virtual_timer"]:
            return
        st["t_up"] = time.monotonic()
        if self._has_rotate(p):
            # espera um pouco: se vier giro, o "soltou" era do hardware
            self._timer(st, "release_timer", RELEASE_GRACE_MS, self._finish_release, p)
        else:
            self._finish_release(p)

    def _finish_release(self, p):
        st = self.state[p]
        st["down"] = False
        self._cancel(st, "hold_timer")
        if st["used"]:
            return
        # segurar adiado (botão com ação de girar segurando)
        if self._has_rotate(p) and self.has_binding(f"{p}.hold") and (st["t_up"] - st["t"]) * 1000 >= HOLD_RELEASE_MS:
            self._flush_pending(p)
            self.fire(f"{p}.hold")
            return
        # foi um toque
        if st["pending_tap"]:  # segundo toque dentro da janela
            self._cancel(st, "pending_tap")
            self.fire(f"{p}.double")
            return
        if self.has_binding(f"{p}.double"):
            self._timer(st, "pending_tap", DOUBLE_MS, self._single_fire, p)
        else:
            self.fire(f"{p}.tap")

    def _single_fire(self, p):
        self.fire(f"{p}.tap")

    def _flush_pending(self, p):
        st = self.state[p]
        if st["pending_tap"]:
            self._cancel(st, "pending_tap")
            self.fire(f"{p}.tap")
