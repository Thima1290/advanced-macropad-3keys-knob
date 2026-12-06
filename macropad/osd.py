"""Barra de volume na tela (centralizada embaixo), mostrada quando o macropad mexe no volume.

Feita direto com a API de janelas do Windows (sem navegador nem tkinter): a thread fica parada
esperando aviso, então não gasta CPU enquanto a barra está escondida. O clique passa através
dela e ela não rouba o foco.
"""
import ctypes
import threading
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.BeginPaint.restype = wintypes.HDC
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
user32.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT), wintypes.UINT]
user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD]
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, wintypes.LPVOID]
user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.InvalidateRect.argtypes = [wintypes.HWND, wintypes.LPVOID, wintypes.BOOL]
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
for _f in ("CreateSolidBrush",):
    getattr(gdi32, _f).restype = wintypes.HBRUSH
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.BitBlt.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.CreateFontW.restype = wintypes.HFONT
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
gdi32.CreateRoundRectRgn.restype = wintypes.HANDLE
gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
gdi32.RoundRect.argtypes = [wintypes.HDC] + [ctypes.c_int] * 6
gdi32.GetStockObject.restype = wintypes.HGDIOBJ

WM_PAINT, WM_TIMER, WM_ERASEBKGND, WM_APP = 0x000F, 0x0113, 0x0014, 0x8000
HIDE_MS = 1500


def rgb(hexstr):
    r, g, b = int(hexstr[1:3], 16), int(hexstr[3:5], 16), int(hexstr[5:7], 16)
    return r | (g << 8) | (b << 16)


BG, TRACK, TEXT, MUTED_TXT = rgb("#171922"), rgb("#2e3140"), rgb("#e8e9ef"), rgb("#9095a8")
FILL, FILL_MAX, FILL_OFF = rgb("#8b6cff"), rgb("#ff8a4c"), rgb("#5b6070")


class VolumeOSD:
    def __init__(self):
        self.hwnd = None
        self.label, self.level, self.muted = "", 0.0, False
        self._ready = threading.Event()
        threading.Thread(target=self._run, name="barra-volume", daemon=True).start()

    def show(self, label, level, muted=False):
        """Pode ser chamado de qualquer thread."""
        if level is None:
            return
        self.label, self.level, self.muted = label, max(0.0, min(1.0, level)), bool(muted)
        if self._ready.wait(2) and self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP, 0, 0)

    # ---------- thread da janela ----------
    def _run(self):
        hinst = kernel32.GetModuleHandleW(None)
        self._proc = WNDPROC(self._wndproc)  # guarda a referência
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="MacroPadVolumeOSD")
        user32.RegisterClassW(ctypes.byref(wc))
        # camadas + clique atravessa + sempre no topo + fora da barra de tarefas + não ativa
        ex = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000
        self.hwnd = user32.CreateWindowExW(ex, "MacroPadVolumeOSD", "MacroPad volume", 0x80000000,
                                           0, 0, 10, 10, None, None, hinst, None)
        user32.SetLayeredWindowAttributes(self.hwnd, 0, 240, 2)  # LWA_ALPHA
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _scale(self):
        dpi = user32.GetDpiForWindow(self.hwnd) or 96
        return dpi / 96

    def _place(self):
        s = self._scale()
        w, h = int(340 * s), int(66 * s)
        mon = user32.MonitorFromWindow(user32.GetForegroundWindow(), 1)  # tela do app em foco
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(mon, ctypes.byref(mi))
        wa = mi.rcWork
        x = wa.left + (wa.right - wa.left - w) // 2
        y = wa.bottom - h - int(56 * s)
        user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), x, y, w, h, 0x0010 | 0x0040)  # NOACTIVATE|SHOWWINDOW
        user32.SetWindowRgn(self.hwnd, gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, int(16 * s), int(16 * s)), True)
        self._size = (w, h, s)
        user32.InvalidateRect(self.hwnd, None, False)
        user32.SetTimer(self.hwnd, 1, HIDE_MS, None)  # some sozinha (reinicia a cada giro)

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_APP:
                self._place()
                return 0
            if msg == WM_TIMER:
                user32.KillTimer(hwnd, 1)
                user32.ShowWindow(hwnd, 0)
                return 0
            if msg == WM_ERASEBKGND:
                return 1
            if msg == WM_PAINT:
                self._paint(hwnd)
                return 0
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _paint(self, hwnd):
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
        w, h, s = getattr(self, "_size", (340, 66, 1.0))
        mem = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
        old_bmp = gdi32.SelectObject(mem, bmp)
        try:
            self._draw(mem, w, h, s)
            gdi32.BitBlt(hdc, 0, 0, w, h, mem, 0, 0, 0x00CC0020)  # SRCCOPY: sem piscar
        finally:
            gdi32.SelectObject(mem, old_bmp)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mem)
            user32.EndPaint(hwnd, ctypes.byref(ps))

    def _draw(self, dc, w, h, s):
        def brush_rect(l, t, r, b, color, radius=0):
            br = gdi32.CreateSolidBrush(color)
            if radius:
                old_b = gdi32.SelectObject(dc, br)
                old_p = gdi32.SelectObject(dc, gdi32.GetStockObject(8))  # NULL_PEN
                gdi32.RoundRect(dc, l, t, r + 1, b + 1, radius, radius)
                gdi32.SelectObject(dc, old_p)
                gdi32.SelectObject(dc, old_b)
            else:
                user32.FillRect(dc, ctypes.byref(wintypes.RECT(l, t, r, b)), br)
            gdi32.DeleteObject(br)

        def text(t, rect, color, size, bold, flags):
            f = gdi32.CreateFontW(-int(size * s), 0, 0, 0, 600 if bold else 400, 0, 0, 0, 0, 0, 0, 5, 0, "Segoe UI")
            old = gdi32.SelectObject(dc, f)
            gdi32.SetTextColor(dc, color)
            user32.DrawTextW(dc, t, -1, ctypes.byref(rect), flags | 0x20 | 0x800 | 0x8000)  # SINGLELINE|NOPREFIX|END_ELLIPSIS
            gdi32.SelectObject(dc, old)
            gdi32.DeleteObject(f)

        lvl, pct = self.level, round(self.level * 100)
        brush_rect(0, 0, w, h, BG)
        gdi32.SetBkMode(dc, 1)  # TRANSPARENT
        pad = int(18 * s)
        if self.muted:
            right, color, fill = "mudo", MUTED_TXT, FILL_OFF
        elif pct >= 100:
            right, color, fill = "100% · máximo", FILL_MAX, FILL_MAX
        elif pct <= 0:
            right, color, fill = "0% · mínimo", MUTED_TXT, FILL_OFF
        else:
            right, color, fill = f"{pct}%", TEXT, FILL
        top = int(12 * s)
        text(right, wintypes.RECT(pad, top, w - pad, top + int(22 * s)), color, 14, True, 0x02)  # RIGHT
        text(self.label, wintypes.RECT(pad, top, w - pad - int(120 * s), top + int(22 * s)), TEXT, 14, True, 0x00)
        bt, bh = int(42 * s), int(8 * s)
        brush_rect(pad, bt, w - pad, bt + bh, TRACK, bh)
        fw = int((w - 2 * pad) * lvl)
        if fw > 0:
            brush_rect(pad, bt, pad + max(fw, bh), bt + bh, fill, bh)
