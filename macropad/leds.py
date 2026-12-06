"""Controla os LEDs como indicador: modo base da camada, alerta de microfone mutado e pisca ao trocar de camada.

Os LEDs só aceitam 3 modos (apagado / acende ao apertar / alternando cores), então os avisos
são feitos alternando modos. As trocas não gravam na flash do macropad (não gastam memória).
"""
import threading
import time

from .device import Device, LED_OFF, LED_PRESS, LED_CYCLE


class LedManager:
    def __init__(self):
        self.dev = Device()
        self.base = LED_PRESS
        self.mic_alert = False
        self._flash_until = 0.0
        self._flash_period = 0.18
        self._current = None
        self._wake = threading.Event()
        self._stop = False
        self.enabled = True
        self.online = True  # macropad plugado (o núcleo avisa); desplugado = nem tenta
        threading.Thread(target=self._run, name="leds", daemon=True).start()

    def set_base(self, mode):
        self.base = mode
        self._wake.set()

    def set_mic_alert(self, on):
        if on != self.mic_alert:
            self.mic_alert = on
            self._wake.set()

    def flash(self, times=2):
        """Pisca `times` vezes (usado ao trocar de camada)."""
        self._flash_until = time.monotonic() + times * 2 * self._flash_period
        self._flash_start = time.monotonic()
        self._wake.set()

    def stop(self):
        self._stop = True
        self._wake.set()

    def _desired(self, now):
        if now < self._flash_until:
            phase = int((now - self._flash_start) / self._flash_period)
            return (LED_CYCLE if phase % 2 == 0 else LED_OFF), self._flash_period / 3
        if self.mic_alert:  # aceso (fixo) enquanto o microfone está mutado
            return LED_CYCLE, None
        return self.base, None

    def _apply(self, mode):
        if mode == self._current:
            return
        try:
            self.dev.set_led(mode)
            self._current = mode
        except Exception:
            self._current = None  # desconectado; tenta de novo depois

    def _run(self):
        while not self._stop:
            now = time.monotonic()
            if not self.enabled or not self.online:
                self._wake.wait(1.0)
                self._wake.clear()
                continue
            mode, wait = self._desired(now)
            self._apply(mode)
            self._wake.wait(wait if wait else 2.0)
            self._wake.clear()
            if self._current is None:
                time.sleep(0.5)
