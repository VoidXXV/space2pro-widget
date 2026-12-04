"""Small desktop widget for the Anker Soundcore Space 2 Pro (D1406).

Shows the battery level and the noise mode; click a button to switch modes.
Talks to the soundcore RFCOMM service (channel 15). The protocol was
reverse-engineered with the help of OpenSCQ30 plus own tests (see PROTOCOL.md):
  - Frame: 08 EE 00 00 00 | cmd(2) | len u16 LE (whole frame) | body | checksum (sum mod 256)
  - 01 01 = request status, the reply body is a TLV list (tag, len, value...)
      tag 0x03 = [charging, level]   (level 6 = 70 % in Windows)
      tag 0x24 = [mode, ...]         (0 = ANC, 1 = transparency, 2 = normal)
  - 06 81 = set mode, body [mode, 5F, FF, 00, 00, 01]
  - 06 01 = "mode changed" notification (body[0] = mode), e.g. after a button press

The Bluetooth address is looked up automatically among the devices paired with
Windows (name contains "Space 2 Pro"). Alternatively put it into
space2pro_widget.json: {"address": "XX:XX:XX:XX:XX:XX"}

Start: pythonw space2pro_widget.pyw   (right-click the widget for the menu)

Copyright (C) 2026 VoidXXV
This program is free software: you can redistribute it and/or modify it under the terms
of the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. It is distributed WITHOUT
ANY WARRANTY. See the LICENSE file or <https://www.gnu.org/licenses/>.
"""
import ctypes
import ctypes.wintypes
import json
import os
import queue
import socket
import threading
import time
import tkinter as tk
import winreg

DEVICE_NAME = "Space 2 Pro"
CHANNEL = 15
POLL_SECONDS = 60
ANSWER_TIMEOUT = 5    # seconds without a reply to a status request -> yellow
RETRY_SECONDS = 10    # while there is no reply, ask again this often
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "space2pro_widget.json")

HEIGHT = 36   # px, fits into the 48 px Windows 11 taskbar
SNAP = 24     # px distance at which the widget snaps into the taskbar

BG = "#202020"   # close to the dark Windows 11 taskbar
FG = "#e8e8ea"
MUTED = "#8a8d96"
ACCENT = "#4c8dff"
BTN = "#2c2e35"
OK, WARN, LOW = "#3ecf6a", "#e6b43c", "#e5534b"


# ------------------------------------------------------------- UI language
TEXTS = {
    "en": {"modes": ["ANC", "Transparency", "Normal"], "no_answer": "No response",
           "topmost": "Always on top on/off", "quit": "Quit"},
    "de": {"modes": ["ANC", "Transparenz", "Normal"], "no_answer": "Keine Antwort",
           "topmost": "Immer im Vordergrund an/aus", "quit": "Beenden"},
}


def ui_language():
    """"language" from the config file, else German if Windows is set to German, else English."""
    try:
        with open(CONFIG, encoding="utf-8") as f:
            lang = json.load(f).get("language")
        if lang in TEXTS:
            return lang
    except (OSError, ValueError, AttributeError):
        pass
    try:
        lang = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF  # primary language id
    except (OSError, AttributeError):
        return "en"
    return "de" if lang == 0x07 else "en"


T = TEXTS[ui_language()]
MODES = list(enumerate(T["modes"]))   # 0 = ANC, 1 = transparency, 2 = normal


# ------------------------------------------------------------- find device
def find_address():
    """Look up the Bluetooth address of the paired headphones in the Windows registry."""
    path = r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path)
    except OSError:
        return None
    i = 0
    while True:
        try:
            mac = winreg.EnumKey(root, i)
        except OSError:
            return None
        i += 1
        try:
            with winreg.OpenKey(root, mac) as k:
                name = winreg.QueryValueEx(k, "Name")[0]
        except OSError:
            continue
        if isinstance(name, bytes):
            name = name.rstrip(b"\0").decode("utf-8", "replace")
        if DEVICE_NAME.lower() in str(name).lower() and len(mac) == 12:
            return ":".join(mac[j:j + 2] for j in range(0, 12, 2)).upper()


# ---------------------------------------------------------------- protocol
def frame(cmd, body=b""):
    b = bytes.fromhex("08ee000000") + bytes(cmd)
    b += (len(b) + 2 + len(body) + 1).to_bytes(2, "little") + bytes(body)
    return b + bytes([sum(b) & 0xFF])


def tlv(body):
    out, i = {}, 0
    while i + 1 < len(body):
        tag, ln = body[i], body[i + 1]
        out[tag] = body[i + 2:i + 2 + ln]
        i += 2 + ln
    return out


class Headset(threading.Thread):
    """Keeps the RFCOMM connection open and puts events into a queue."""

    def __init__(self, events, address=None):
        super().__init__(daemon=True)
        self.events = events
        self.address = address
        self.cmds = queue.Queue()
        self.sock = None

    def run(self):
        while True:
            try:
                self._session()
            except OSError:
                pass
            self.sock = None
            self.events.put(("connected", False))
            time.sleep(5)

    def _session(self):
        if not self.address:
            self.address = find_address()
            if not self.address:
                raise OSError("headphones not paired")
            self.events.put(("address", self.address))
        s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        s.settimeout(8)
        s.connect((self.address, CHANNEL))
        s.settimeout(0.3)
        self.sock = s
        self.events.put(("connected", True))
        buf = b""
        next_poll = 0.0
        self._last_rx = 0.0
        answering = None   # None = unknown, True/False = last reported state
        asked_at = None    # time of the status request that is still unanswered
        try:
            while True:
                now = time.time()
                if asked_at is not None and self._last_rx >= asked_at:
                    asked_at = None
                    if answering is not True:
                        answering = True
                        self.events.put(("answering", True))
                elif asked_at is not None and now - asked_at > ANSWER_TIMEOUT:
                    # Connected but no reply: another device holds the control channel
                    # (e.g. a phone via multipoint) or the headphones are stuck.
                    asked_at = None
                    if answering is not False:
                        answering = False
                        self.events.put(("answering", False))
                    next_poll = now + RETRY_SECONDS
                if now >= next_poll:
                    s.send(frame([1, 1]))
                    if asked_at is None:
                        asked_at = now
                    next_poll = now + POLL_SECONDS
                try:
                    while True:
                        mode = self.cmds.get_nowait()
                        s.send(frame([6, 0x81], [mode, 0x5F, 0xFF, 0, 0, 1]))
                except queue.Empty:
                    pass
                try:
                    data = s.recv(4096)
                    if not data:
                        raise OSError("closed")
                    buf += data
                except socket.timeout:
                    pass
                buf = self._parse(buf)
                if self._wants_refresh:
                    self._wants_refresh = False
                    next_poll = 0
        finally:
            s.close()

    _wants_refresh = False

    def _parse(self, buf):
        while True:
            start = buf.find(b"\x09\xff\x00\x00\x01")
            if start < 0:
                return buf[-4:]
            buf = buf[start:]
            if len(buf) < 9:
                return buf
            ln = int.from_bytes(buf[7:9], "little")
            if ln < 10 or len(buf) < ln:
                if ln < 10:
                    buf = buf[1:]
                    continue
                return buf
            pkt, buf = buf[:ln], buf[ln:]
            if sum(pkt[:-1]) & 0xFF != pkt[-1]:
                continue
            self._last_rx = time.time()
            cmd, body = pkt[5:7], pkt[9:-1]
            if cmd == b"\x01\x01":
                t = tlv(body)
                if 0x03 in t and len(t[0x03]) >= 2:
                    self.events.put(("battery", (t[0x03][1], bool(t[0x03][0]))))
                if 0x24 in t and t[0x24]:
                    self.events.put(("mode", t[0x24][0]))
            elif cmd == b"\x06\x01" and body:
                self.events.put(("mode", body[0]))
            elif cmd in (b"\x01\x03", b"\x01\x04"):
                self._wants_refresh = True  # battery changed -> fetch status again

    def set_mode(self, mode):
        self.cmds.put(mode)


# ---------------------------------------------------------------------- GUI
class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT),
                ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]


def monitor_rects(x, y):
    """(monitor, work area) of the screen at point x/y; the difference is the taskbar."""
    user32 = ctypes.windll.user32
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    hmon = user32.MonitorFromPoint(ctypes.wintypes.POINT(x, y), 2)  # 2 = NEAREST
    mi = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
    if not user32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi)):
        return None
    return mi.rcMonitor, mi.rcWork


# Handles are 64 bit: declare the types, otherwise HWND_TOPMOST (-1) arrives garbled.
_user32 = ctypes.windll.user32
_user32.GetParent.argtypes = [ctypes.wintypes.HWND]
_user32.GetParent.restype = ctypes.wintypes.HWND
_user32.SetWindowPos.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HWND, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
_user32.SetWindowPos.restype = ctypes.wintypes.BOOL
HWND_TOPMOST = ctypes.wintypes.HWND(-1)


class Widget:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Space 2 Pro")
        self.root.overrideredirect(True)
        self.root.attributes("-alpha", 0.94)
        self.root.configure(bg=BG)
        self.cfg = self._load_cfg()
        self.topmost = self.cfg.get("topmost", True)
        self.root.attributes("-topmost", self.topmost)
        self.root.geometry("+%d+%d" % (self.cfg.get("x", 60), self.cfg.get("y", 60)))

        pad = dict(bg=BG)
        # fixed height: outer frame of HEIGHT, content vertically centred inside
        self.outer = tk.Frame(self.root, height=HEIGHT, width=200, **pad)
        self.outer.pack()
        row = self.row = tk.Frame(self.outer, **pad)
        row.place(x=8, rely=0.5, anchor="w")

        self.status = tk.Label(row, text="●", fg=MUTED, font=("Segoe UI", 8), **pad)
        self.status.pack(side="left", padx=(0, 4))
        self.bar = tk.Canvas(row, width=26, height=14, bg=BG, highlightthickness=0)
        self.bar.pack(side="left")
        self.pct = tk.Label(row, text="–", fg=FG, font=("Segoe UI", 9), width=6, anchor="w", **pad)
        self.pct.pack(side="left", padx=(4, 6))

        self.buttons = {}
        for mode, label in MODES:
            b = tk.Label(row, text=label, fg=FG, bg=BTN, font=("Segoe UI", 9),
                         padx=7, pady=1, cursor="hand2")
            b.pack(side="left", padx=1)
            b.bind("<Button-1>", lambda e, m=mode: self.click_mode(m))
            self.buttons[mode] = b

        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label=T["topmost"], command=self.toggle_topmost)
        self.menu.add_separator()
        self.menu.add_command(label=T["quit"], command=self.quit)

        for w in (self.root, self.outer, row, self.bar, self.pct, self.status):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag)
            w.bind("<ButtonRelease-1>", self._drag_end)
        self.root.bind_all("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

        self.mode = None
        self.draw_battery(None, False)
        self.root.update_idletasks()
        self._snap()
        self.events = queue.Queue()
        self.dev = Headset(self.events, self.cfg.get("address"))
        self.dev.start()
        self.root.after(200, self.pump)
        self.root.after(500, self._keep_on_top)

    # --- events from the headset
    def pump(self):
        try:
            while True:
                kind, val = self.events.get_nowait()
                if kind == "connected":
                    # connected = yellow until the first reply arrives
                    self.status.config(fg=WARN if val else LOW)
                    if not val:
                        self.draw_battery(None, False)
                        self.show_mode(None)
                elif kind == "answering":
                    self.status.config(fg=OK if val else WARN)
                    if not val:
                        self.draw_battery(None, False, T["no_answer"])
                        self.show_mode(None)
                elif kind == "address":
                    self.cfg["address"] = val
                    self._save_cfg()
                elif kind == "battery":
                    self.draw_battery(*val)
                elif kind == "mode":
                    self.show_mode(val)
        except queue.Empty:
            pass
        self.root.after(200, self.pump)

    def draw_battery(self, level, charging, text="–"):
        c = self.bar
        c.delete("all")
        c.create_rectangle(0, 2, 22, 12, outline=MUTED)
        c.create_rectangle(23, 5, 25, 9, fill=MUTED, outline=MUTED)
        if level is None:
            self.pct.config(text=text, fg=WARN if text != "–" else FG, width=0 if text != "–" else 6)
            self._fit()
            return
        pct = max(0, min(100, (level + 1) * 10))  # same scale as Windows
        color = OK if pct > 40 else WARN if pct > 20 else LOW
        c.create_rectangle(2, 4, 2 + round(19 * pct / 100), 10, fill=color, outline="")
        self.pct.config(text=("⚡" if charging else "") + f"{pct} %", fg=FG, width=6)
        self._fit()

    def _fit(self):
        """Adjust the width to the content (e.g. for "No response")."""
        self.root.update_idletasks()
        self.outer.config(width=self.row.winfo_reqwidth() + 16)

    def show_mode(self, mode):
        self.mode = mode
        for m, b in self.buttons.items():
            b.config(bg=ACCENT if m == mode else BTN)

    def click_mode(self, mode):
        if self.dev.sock is None:
            return
        self.dev.set_mode(mode)
        self.show_mode(mode)  # optimistic; confirmation arrives as 06 01

    # --- window
    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _drag_end(self, e):
        self._snap()
        self.cfg.update(x=self.root.winfo_x(), y=self.root.winfo_y())
        self._save_cfg()

    def _snap(self):
        """If the widget sits over the taskbar (top/bottom), centre it vertically in it."""
        x, y = self.root.winfo_x(), self.root.winfo_y()
        h = self.root.winfo_height()
        try:
            mon, work = monitor_rects(x, y + h // 2)
        except (TypeError, OSError, AttributeError):
            return
        cy = y + h // 2
        for top, bottom in ((work.bottom, mon.bottom), (mon.top, work.top)):
            if bottom - top >= h and top - SNAP <= cy <= bottom + SNAP:
                self.root.geometry(f"+{x}+{top + (bottom - top - h) // 2}")
                return

    def _keep_on_top(self):
        # Clicking the taskbar raises it above the widget; bring the widget back every 0.5 s.
        if self.topmost:
            try:
                hwnd = _user32.GetParent(self.root.winfo_id())
                # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
                _user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            except (OSError, AttributeError):
                pass
        self.root.after(500, self._keep_on_top)

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)
        self.cfg["topmost"] = self.topmost
        self._save_cfg()

    def _load_cfg(self):
        try:
            with open(CONFIG, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_cfg(self):
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f)
        except OSError:
            pass

    def quit(self):
        sock = self.dev.sock
        if sock is not None:
            try:
                sock.close()  # close the connection cleanly
            except OSError:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    import sys
    if sys.stderr is None:  # pythonw: write errors to a log file
        sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       "space2pro_widget.log"), "a", encoding="utf-8")
    Widget().run()
