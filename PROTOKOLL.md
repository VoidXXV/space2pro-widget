# Anker Soundcore Space 2 Pro (D1406): Protokoll-Notizen

Stand: 2026-12-04 · Firmware 02.76

## Widget
- Datei: `space2pro_widget.pyw` (Python/tkinter, Start per Doppelklick bzw. `pythonw`)
- Autostart: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Space 2 Pro Widget.lnk`
- Fehlerlog (nur wenn per pythonw gestartet): `space2pro_widget.log`
- Position und BT-Adresse werden in `space2pro_widget.json` gespeichert (nicht im Repo)
- BT-Adresse wird automatisch gefunden: gekoppeltes Gerät mit "Space 2 Pro" im Namen unter
  `HKLM\SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices\<mac>` (Wert `Name`)

## Verbindung
- Classic Bluetooth RFCOMM, **Kanal 15** (Dienst "soundcore", UUID `0CF12D31-FAC3-4553-BD80-D6832E7D1406`)
- Python: `socket.socket(AF_BLUETOOTH, SOCK_STREAM, BTPROTO_RFCOMM).connect((ADDR, 15))`
- Nur **eine** Verbindung gleichzeitig: Solange das Widget läuft, schlägt ein zweiter Connect fehl (Timeout).
- **Multipoint:** Ist zusätzlich das Handy verbunden, wird der Connect auf Kanal 15 zwar angenommen,
  aber auf Anfragen kommt keine Antwort (auch kein `0B 02`). Nach dem Trennen des Handys blieb
  der Zustand bestehen. Zeitweise ließen sich sogar nur noch Kanal 17 verbinden, Kanäle 15/16 nicht mehr.
  Erst Aus- und Einschalten der Kopfhörer half (beobachtet 2026-12-04). Das Widget zeigt dann gelb.
- Beim Laden schalten sich die Kopfhörer aus und sind nicht erreichbar. Ein Ladestatus ist daher praktisch nicht auslesbar.
- Andere offene Kanäle (Scan 1–30): 12, 13, 16, 17 (Zweck unbekannt; 16/17 senden eigene Formate)

## Frame-Format (wie OpenSCQ30)
```
[Richtung 5B][Befehl 2B][Länge u16 LE = ganzer Frame][Body][Checksumme = Summe aller Bytes davor mod 256]
PC → Kopfhörer: 08 EE 00 00 00
Kopfhörer → PC: 09 FF 00 00 01
```

## Befehle
| Befehl | Richtung | Bedeutung | Status |
|---|---|---|---|
| `01 01` (leerer Body) | → | Status anfordern: `08ee00000001010a0002` | getestet |
| `01 01` | ← | Statusantwort, Body = TLV-Liste `[tag][len][value…]` | getestet |
| `06 81` Body `[modus, 5F, FF, 00, 00, 01]` | → | ANC-Modus setzen (Format vom Space 2 / D1402 übernommen) | getestet |
| `06 81` (leer) | ← | Quittung | getestet |
| `06 01` Body `[modus, 50, 00, 00, 00, 05]` | ← | Meldung "Modus geändert" (auch bei Tastendruck) | getestet |
| `0B 02` | ← | Kommt unaufgefordert beim Verbinden, Bedeutung unbekannt | beobachtet |
| `01 03` / `01 04` | ← | Laut OpenSCQ30 Akku/Laden-Notification | nicht beobachtet |

Modus: 0 = ANC, 1 = Transparenz, 2 = Normal

## TLV-Tags in der Statusantwort
| Tag | Beispielwert | Bedeutung |
|---|---|---|
| 0x01 | `00` | ? |
| 0x03 | `00 06` | [lädt?, Akkustufe]. Stufe 6 ≙ 70 % in Windows, also % = (Stufe+1)·10 |
| 0x05 | `"02.76"` | Firmware |
| 0x07 | `"1406"` + BT-Adresse (Hex) | Seriennummer |
| 0x0A | `31` | ? |
| 0x0B | `04 00` | ? |
| 0x0C | 32× `FF` | ? (evtl. eigener EQ, leer) |
| 0x0D | `04 FF` | ? |
| 0x0F | `0F FF` | ? |
| 0x13 | `0F FF` | ? |
| 0x19 | `01 01 00 00` | ? |
| 0x1A | `FF` | ? |
| 0x1B | `0C 09 00` | ? |
| **0x24** | `00 00 00` | **Byte 0 = ANC-Modus** (verifiziert durch Umschalten) |
| 0x25 | `05 FF` | ? |
| 0x27 | `00 5A 00` | ? (ändert sich beim Moduswechsel nicht) |
| 0x2C | `00 00 00` | ? |
| 0x2E | `38` | ? |
| 0x2F | `01`/`00` | Änderte sich einmal beim Wechsel Normal→ANC. Bezug unklar |
| 0x30 | `02` | ? |
| 0x31 | `01` | ? |
| 0x32 | `00 01` | ? |
| 0x33 | 6× `00` | ? |
| 0x34 | 40 Bytes, beginnt `03 00…` | ? (evtl. EQ/Tastenbelegung) |
| 0x36 | `00 01` | ? |
| 0x3D | `00 00 00 00` | ? |
| 0x48 | `07 FF` | ? |
| 0x49 | `00` | ? |
| 0x50 | `00 00 00 00` | ? |
| 0x51 | `01 00` | ? |
| 0x52 | `00` | ? |
| 0x6B | `FF` | ? |

## Vorgehen für weitere Einstellungen
1. Widget beenden (sonst ist Kanal 15 belegt).
2. Status auslesen und speichern.
3. In der soundcore-App am Handy **eine** Einstellung ändern (EQ, Trageerkennung, Auto-Off, Tasten …).
4. Status erneut auslesen und vergleichen. Der geänderte Tag ist die gesuchte Einstellung.
5. Zum Setzen den Befehl finden: Analog zu `06 81` probieren oder in den OpenSCQ30-Quellen für D1402
   (`lib/src/devices/soundcore/d1402*`) nachsehen.

## Quellen
- OpenSCQ30: https://github.com/Oppzippy/OpenSCQ30 (D1406 nicht unterstützt, Issue #434)
- Testskripte lagen im Session-Scratchpad (`probe.py` Kanalscan, `probe2.py` Modus setzen + State-Diff)
