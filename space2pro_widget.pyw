"""Kleines Desktop-Widget für Anker Soundcore Space 2 Pro (D1406).

Zeigt Akkustand und ANC-Modus, Modus per Klick umschaltbar.
Kommunikation über den soundcore-RFCOMM-Dienst (Kanal 15), Protokoll
reverse-engineered nach OpenSCQ30 + eigenen Tests:
  - Frame: 08 EE 00 00 00 | cmd(2) | len u16 LE (ganzer Frame) | body | checksum (Summe mod 256)
  - 01 01 = Status anfordern, Antwort ist TLV-Liste (tag, len, value...)
      tag 0x03 = [lädt, level]   (level 6 ≙ 70 % in Windows)
      tag 0x24 = [modus, ...]    (0 = ANC, 1 = Transparenz, 2 = Normal)
  - 06 81 = Modus setzen, body [modus, 5F, FF, 00, 00, 01]
  - 06 01 = Meldung "Modus geändert" (body[0] = modus), z. B. nach Tastendruck

Die Bluetooth-Adresse wird automatisch aus den gekoppelten Geräten von Windows
gesucht (Name enthält "Space 2 Pro"). Alternativ in space2pro_widget.json
eintragen: {"address": "XX:XX:XX:XX:XX:XX"}

Start: pythonw space2pro_widget.pyw   (Rechtsklick auf Widget = Menü)

Copyright (C) 2026 VoidXXV
This program is free software: you can redistribute it and/or modify it under the terms
of the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. It is distributed WITHOUT
ANY WARRANTY. See the LICENSE file or <https://www.gnu.org/licenses/>.
"""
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
ANSWER_TIMEOUT = 5    # Sekunden ohne Antwort auf Statusanfrage -> gelb
RETRY_SECONDS = 10    # solange keine Antwort kommt, so oft erneut fragen
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "space2pro_widget.json")

MODES = [(0, "ANC"), (1, "Transparenz"), (2, "Normal")]

BG = "#1e1f24"
FG = "#e8e8ea"
MUTED = "#8a8d96"
ACCENT = "#4c8dff"
BTN = "#2c2e35"
OK, WARN, LOW = "#3ecf6a", "#e6b43c", "#e5534b"


# ------------------------------------------------------------ Gerät finden
def find_address():
    """Sucht die BT-Adresse der gekoppelten Kopfhörer in der Windows-Registry."""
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


# ---------------------------------------------------------------- Protokoll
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
    """Hält die RFCOMM-Verbindung, liefert Events in eine Queue."""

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
                raise OSError("Kopfhörer nicht gekoppelt")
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
        answering = None   # None = unbekannt, True/False = letzter gemeldeter Zustand
        asked_at = None    # Zeitpunkt der noch unbeantworteten Statusanfrage
        try:
            while True:
                now = time.time()
                if asked_at is not None and self._last_rx >= asked_at:
                    asked_at = None
                    if answering is not True:
                        answering = True
                        self.events.put(("answering", True))
                elif asked_at is not None and now - asked_at > ANSWER_TIMEOUT:
                    # Verbunden, aber keine Antwort: anderes Gerät hat die Steuerung
                    # (z. B. Handy per Multipoint) oder Kopfhörer hängen.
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
                self._wants_refresh = True  # Akku-Änderung -> Status neu holen

    def set_mode(self, mode):
        self.cmds.put(mode)


# ---------------------------------------------------------------------- GUI
class Widget:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Space 2 Pro")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.94)
        self.root.configure(bg=BG)
        self.cfg = self._load_cfg()
        self.root.geometry("+%d+%d" % (self.cfg.get("x", 60), self.cfg.get("y", 60)))

        pad = dict(bg=BG)
        top = tk.Frame(self.root, **pad)
        top.pack(fill="x", padx=12, pady=(10, 4))
        self.title = tk.Label(top, text="Space 2 Pro", fg=FG, font=("Segoe UI Semibold", 10), **pad)
        self.title.pack(side="left")
        self.status = tk.Label(top, text="●", fg=MUTED, font=("Segoe UI", 9), **pad)
        self.status.pack(side="right")

        bat = tk.Frame(self.root, **pad)
        bat.pack(fill="x", padx=12)
        self.bar = tk.Canvas(bat, width=120, height=14, bg=BG, highlightthickness=0)
        self.bar.pack(side="left", pady=2)
        self.pct = tk.Label(bat, text="–", fg=FG, font=("Segoe UI", 10), width=7, anchor="e", **pad)
        self.pct.pack(side="right")

        btns = tk.Frame(self.root, **pad)
        btns.pack(fill="x", padx=10, pady=(6, 10))
        self.buttons = {}
        for mode, label in MODES:
            b = tk.Label(btns, text=label, fg=FG, bg=BTN, font=("Segoe UI", 9),
                         padx=8, pady=4, cursor="hand2")
            b.pack(side="left", padx=2, expand=True, fill="x")
            b.bind("<Button-1>", lambda e, m=mode: self.click_mode(m))
            self.buttons[mode] = b

        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="Immer im Vordergrund an/aus", command=self.toggle_topmost)
        self.menu.add_separator()
        self.menu.add_command(label="Beenden", command=self.quit)

        for w in (self.root, top, self.title, bat, self.bar, self.pct, self.status):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag)
            w.bind("<ButtonRelease-1>", self._drag_end)
        self.root.bind_all("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

        self.mode = None
        self.draw_battery(None, False)
        self.events = queue.Queue()
        self.dev = Headset(self.events, self.cfg.get("address"))
        self.dev.start()
        self.root.after(200, self.pump)

    # --- Events vom Headset
    def pump(self):
        try:
            while True:
                kind, val = self.events.get_nowait()
                if kind == "connected":
                    # verbunden = gelb, bis die erste Antwort kommt
                    self.status.config(fg=WARN if val else LOW)
                    self.title.config(text="Space 2 Pro", fg=FG)
                    if not val:
                        self.draw_battery(None, False)
                        self.show_mode(None)
                elif kind == "answering":
                    self.status.config(fg=OK if val else WARN)
                    if val:
                        self.title.config(text="Space 2 Pro", fg=FG)
                    else:
                        self.title.config(text="Keine Antwort", fg=WARN)
                        self.draw_battery(None, False)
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

    def draw_battery(self, level, charging):
        c = self.bar
        c.delete("all")
        c.create_rectangle(0, 1, 114, 13, outline=MUTED)
        c.create_rectangle(115, 4, 118, 10, fill=MUTED, outline=MUTED)
        if level is None:
            self.pct.config(text="–")
            return
        pct = max(0, min(100, (level + 1) * 10))  # gleiche Skala wie Windows
        color = OK if pct > 40 else WARN if pct > 20 else LOW
        c.create_rectangle(2, 3, 2 + int(110 * pct / 100), 11, fill=color, outline="")
        self.pct.config(text=("⚡ " if charging else "") + f"{pct} %")

    def show_mode(self, mode):
        self.mode = mode
        for m, b in self.buttons.items():
            b.config(bg=ACCENT if m == mode else BTN)

    def click_mode(self, mode):
        if self.dev.sock is None:
            return
        self.dev.set_mode(mode)
        self.show_mode(mode)  # optimistisch; Bestätigung kommt per 06 01

    # --- Fenster
    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _drag_end(self, e):
        self.cfg.update(x=self.root.winfo_x(), y=self.root.winfo_y())
        self._save_cfg()

    def toggle_topmost(self):
        self.root.attributes("-topmost", not self.root.attributes("-topmost"))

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
                sock.close()  # Verbindung sauber beenden
            except OSError:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    import sys
    if sys.stderr is None:  # pythonw: Fehler in Logdatei schreiben
        sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       "space2pro_widget.log"), "a", encoding="utf-8")
    Widget().run()
