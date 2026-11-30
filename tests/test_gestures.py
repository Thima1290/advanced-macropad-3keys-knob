import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from macropad.gestures import GestureEngine, HOLD_MS, DOUBLE_MS

BOUND = {"b1.tap", "b1.double", "b1.hold", "b2.tap", "b1+cw", "cw", "ccw", "knob.tap", "knob+cw", "b1+b2", "b3.tap"}


def run(seq):
    out = []
    e = GestureEngine(out.append, lambda g: g in BOUND)
    for item in seq:
        if isinstance(item, (int, float)):
            time.sleep(item)
        else:
            e.on_event(*item)
    time.sleep((DOUBLE_MS + 100) / 1000)
    return out


def check(name, got, want):
    ok = got == want
    print(("OK  " if ok else "FALHOU"), name, got, "" if ok else f"(esperado {want})")
    return ok


tap = lambda b: [(b, True), 0.03, (b, False)]
results = [
    check("toque simples sem duplo (b2)", run(tap("b2")), ["b2.tap"]),
    check("toque com duplo configurado (b1)", run(tap("b1")), ["b1.tap"]),
    check("toque duplo", run(tap("b1") + [0.08] + tap("b1")), ["b1.double"]),
    check("segurar", run([("b1", True), HOLD_MS / 1000 + 0.1, ("b1", False)]), ["b1.hold"]),
    check("segurar b1 + girar", run([("b1", True), 0.05, ("cw", True), ("cw", False), ("cw", True), ("cw", False), 0.05, ("b1", False)]),
          ["b1+cw", "b1+cw"]),
    check("segurar b1 + girar sem ação (ccw cai no normal)", run([("b1", True), 0.05, ("ccw", True), ("ccw", False), ("b1", False)]),
          ["ccw"]),
    check("girar normal", run([("cw", True), ("cw", False), ("ccw", True), ("ccw", False)]), ["cw", "ccw"]),
    check("knob apertado + girar", run([("knob", True), 0.05, ("cw", True), ("cw", False), ("knob", False)]), ["knob+cw"]),
    check("chord b1+b2", run([("b1", True), 0.05] + tap("b2") + [0.05, ("b1", False)]), ["b1+b2"]),
    # hardware real: o macropad manda "soltou" do botão ~1 ms antes de cada giro
    check("hardware: segurar b1 (solta falso) + girar 3x", run([("b1", True), 0.6, ("b1", False), ("cw", True), ("cw", False),
          0.08, ("cw", True), ("cw", False), 0.08, ("cw", True), ("cw", False), 0.3]), ["b1+cw"] * 3),
    check("hardware: segurar b1 + girar, parar, girar normal depois", run([("b1", True), 0.1, ("b1", False), ("cw", True), ("cw", False),
          1.7, ("cw", True), ("cw", False)]), ["b1+cw", "cw"]),
    check("hardware: girar, soltar de verdade e tocar b1 depois", run([("b1", True), 0.1, ("b1", False), ("cw", True), ("cw", False), 0.2]
          + tap("b1")), ["b1+cw", "b1.tap"]),
    check("b3 sem segurar configurado", run([("b3", True), 0.6, ("b3", False)]), ["b3.tap"]),
]
print(f"\n{sum(results)}/{len(results)} passaram")
sys.exit(0 if all(results) else 1)
