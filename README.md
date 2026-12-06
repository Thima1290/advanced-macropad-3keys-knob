# MacroPad — app aberto para o macropad de 3 teclas + knob

App para Windows que substitui o programa do fabricante ("MINI KeyBoard") dos macropads
chineses baratos de **3 teclas + 1 knob** (chip CH552/CH57x, USB **VID 1189 / PID 8890**).

O app do fabricante só grava uma tecla fixa em cada botão. Este aqui grava F13–F18 no
aparelho uma vez e, a partir daí, decide tudo no PC:

- **Gestos**: toque, toque duplo, segurar, segurar um botão e tocar outro, girar o knob
  segurando um botão (ex.: segurar b1 + girar = volume só de um app).
- **Ações**: volume e mudo (geral, do app em foco ou de um app escolhido), mídia enviada
  a um player específico (ex.: YouTube Music, via SMTC do Windows), mudo do microfone,
  atalhos de teclado (inclusive Ctrl+Shift, Caps Lock, Win+Tab…), digitar texto, abrir
  programas, comandos do PowerShell, rolagem e troca de camada.
- **Camadas e perfis por app**: o perfil muda sozinho conforme a janela ativa.
- **Luz de mudo**: os LEDs ficam apagados e acendem só enquanto o microfone (ou o Discord,
  por atalho) está mutado.
- **Modo sem app**: ao fechar, pausar ou desligar o Windows, o app grava no próprio
  macropad ações fixas (atalhos e teclas de mídia), que funcionam sem programa nenhum,
  até em outro PC. Ao abrir, ele volta para F13–F18 e o modo completo.
- Ícone na bandeja, janela de configuração (pywebview/WebView2) e opção de iniciar com o Windows.

## Requisitos

- Windows 10/11 com WebView2 (já vem no Windows 11)
- Python 3.13
- Um macropad 3 teclas + knob com VID 1189 / PID 8890

## Instalação

```powershell
git clone https://github.com/Thima1290/advanced-macropad-3keys-knob.git
cd advanced-macropad-3keys-knob
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pythonw MacroPad.pyw
```

Na primeira vez, use o botão de gravar no app para programar F13–F18 no macropad
(ou rode `.venv\Scripts\python tools\program_fkeys.py`). Se o app do fabricante for usado
depois, ele sobrescreve as teclas e é preciso gravar de novo.

A configuração fica em `%APPDATA%\MacroPad\config.json`. As ações do modo sem app ficam
em `standalone.keys`, uma por peça (`b1`, `b2`, `b3`, `ccw`, `knob`, `cw`): um atalho
(`"ctrl+shift+m"`, até 5 separados por vírgula) ou uma tecla de mídia (`"media:play_pause"`,
`media:next`, `media:prev`, `media:stop`, `media:volume_up`, `media:volume_down`, `media:volume_mute`).

## Como funciona

| Arquivo | O que faz |
|---|---|
| `macropad/device.py` | Protocolo HID do aparelho (interface vendor MI_01, report ID 3): grava teclas e modo do LED |
| `macropad/keyhook.py` | Hook de teclado (WH_KEYBOARD_LL) que captura e "engole" F13–F18 |
| `macropad/gestures.py` | Transforma apertar/soltar em gestos |
| `macropad/core.py` | Escolhe perfil/camada e executa as ações |
| `macropad/audio.py` | Volume por app e microfone (pycaw) |
| `macropad/media.py` | Controle de players pelo SMTC do Windows |
| `macropad/app.py` | Motor: bandeja, avisos do Windows e abre a janela sob demanda |
| `macropad/ui.py` | Janela de configuração em processo separado (só existe aberta: na bandeja o app usa ~50 MB) |
| `macropad/osd.py` | Barra de volume na tela |
| `macropad/web/` | Interface de configuração |
| `tools/` | Scripts de teste e diagnóstico do hardware |

### Detalhe do hardware

Ao girar o knob com um botão segurado, o aparelho manda um "soltou" falso do botão
~1 ms antes do giro e não manda "apertou" de novo. O `gestures.py` trata isso com uma
pequena janela de tolerância e um "segurado virtual" (veja os testes em `tests/`).

## Limitações

- **Cor e brilho dos LEDs**: o firmware de fábrica só tem 3 modos (apagado, cor
  aleatória ao apertar, alternando cores). Não há comando de cor fixa nem de brilho.
  Para isso seria preciso trocar o firmware por um aberto (ex.:
  [biemster/3keys_1knob](https://github.com/biemster/3keys_1knob)), o que exige abrir o
  aparelho para entrar no bootloader.
- Só Windows.

## Testes

```powershell
.venv\Scripts\python tests\test_gestures.py
```

## Licença

MIT — veja [LICENSE](LICENSE).
