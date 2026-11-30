"""Teste interativo de cor do LED: byte do modo = (cor << 4) | modo.
Cores (app original): 1 vermelho, 2 laranja, 3 amarelo, 4 verde, 5 ciano, 6 azul, 7 roxo.
Não grava na flash (sem AA A1). Resultado vai para tools/led_color_result.json."""
import json
import os
import sys
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from macropad.device import Device  # noqa: E402

CORES = {1: "vermelho", 2: "laranja", 3: "amarelo", 4: "verde", 5: "ciano", 6: "azul", 7: "roxo"}
TESTES = [(4, 0), (6, 0), (3, 0), (7, 0), (2, 0), (5, 0), (1, 0)]
RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "led_color_result.json")

dev = Device()
results = []
i = 0

root = tk.Tk()
root.title("Teste de cor do LED")
root.attributes("-topmost", True)
root.geometry("520x330")
root.configure(bg="#14161f")
lbl = tk.Label(root, font=("Segoe UI", 15, "bold"), fg="white", bg="#14161f", wraplength=490)
lbl.pack(pady=(18, 4))
tip = tk.Label(root, font=("Segoe UI", 10), fg="#aab", bg="#14161f", wraplength=490,
               text="Olhe o macropad e aperte alguns botões dele. Depois diga o que viu:")
tip.pack(pady=(0, 10))
note = tk.Entry(root, font=("Segoe UI", 10), width=50)


def send():
    cor, modo = TESTES[i]
    dev.set_led((cor << 4) | modo)
    lbl.config(text=f"Teste {i + 1}/{len(TESTES)}  —  pedindo {CORES[cor].upper()}, modo {modo}")
    note.delete(0, tk.END)


def answer(txt):
    global i
    cor, modo = TESTES[i]
    results.append({"cor": CORES[cor], "modo": modo, "byte": hex((cor << 4) | modo),
                    "viu": txt, "obs": note.get()})
    with open(RES, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    i += 1
    if i >= len(TESTES):
        dev.set_led(1)
        lbl.config(text="Pronto! Pode fechar esta janela e avisar o Claude.")
        for b in btns:
            b.config(state="disabled")
        return
    send()


btns = []
frm = tk.Frame(root, bg="#14161f")
frm.pack()
for t in ["Cor certa, parada", "Cor certa, piscando/respirando", "Só ao apertar, cor certa",
          "Cor errada / várias cores", "Apagado / nada mudou", "Outra coisa (escreva abaixo)"]:
    b = tk.Button(frm, text=t, width=30, font=("Segoe UI", 10), command=lambda t=t: answer(t))
    b.pack(pady=2)
    btns.append(b)
tk.Label(root, text="Observação (opcional):", fg="#aab", bg="#14161f").pack(pady=(8, 0))
note.pack()
send()
root.mainloop()
