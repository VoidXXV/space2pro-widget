# Anker Soundcore Space 2 Pro (D1406): protocol notes

As of 2026-12-04 · firmware 02.76

## Widget
- File: `space2pro_widget.pyw` (Python/tkinter, start by double-click or with `pythonw`)
- Autostart: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Space 2 Pro Widget.lnk`
- Error log (only when started with pythonw): `space2pro_widget.log`
- Position and Bluetooth address are stored in `space2pro_widget.json` (not in the repo)
- The Bluetooth address is found automatically: the paired device with "Space 2 Pro" in its name under
  `HKLM\SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices\<mac>` (value `Name`)

## Connection
- Classic Bluetooth RFCOMM, **channel 15** (service "soundcore", UUID `0CF12D31-FAC3-4553-BD80-D6832E7D1406`)
- Python: `socket.socket(AF_BLUETOOTH, SOCK_STREAM, BTPROTO_RFCOMM).connect((ADDR, 15))`
- Only **one** connection at a time: while the widget is running, a second connect fails (timeout).
- **Multipoint:** If a phone is connected as well, the connect on channel 15 is accepted,
  but requests get no reply (not even `0B 02`). The state persisted after disconnecting the phone.
  At times only channel 17 could still be connected, channels 15/16 no longer.
  Only turning the headphones off and on again helped (observed 2026-12-04). The widget then shows yellow.
- The headphones switch off while charging and cannot be reached. So the charging state is practically not readable.
- Other open channels (scan 1–30): 12, 13, 16, 17 (purpose unknown; 16/17 send their own formats)

## Frame format (as in OpenSCQ30)
```
[direction 5B][command 2B][length u16 LE = whole frame][body][checksum = sum of all preceding bytes mod 256]
PC → headphones: 08 EE 00 00 00
headphones → PC: 09 FF 00 00 01
```

## Commands
| Command | Direction | Meaning | Status |
|---|---|---|---|
| `01 01` (empty body) | → | Request status: `08ee00000001010a0002` | tested |
| `01 01` | ← | Status reply, body = TLV list `[tag][len][value…]` | tested |
| `06 81` body `[mode, 5F, FF, 00, 00, 01]` | → | Set ANC mode (format taken from Space 2 / D1402) | tested |
| `06 81` (empty) | ← | Acknowledgement | tested |
| `06 01` body `[mode, 50, 00, 00, 00, 05]` | ← | "Mode changed" notification (also on button press) | tested |
| `0B 02` | ← | Sent unprompted on connect, meaning unknown | observed |
| `01 03` / `01 04` | ← | Battery/charging notification according to OpenSCQ30 | not observed |

Mode: 0 = ANC, 1 = transparency, 2 = normal

## TLV tags in the status reply
| Tag | Example value | Meaning |
|---|---|---|
| 0x01 | `00` | ? |
| 0x03 | `00 06` | [charging?, battery level]. Level 6 = 70 % in Windows, so % = (level+1)·10 |
| 0x05 | `"02.76"` | Firmware |
| 0x07 | `"1406"` + Bluetooth address (hex) | Serial number |
| 0x0A | `31` | ? |
| 0x0B | `04 00` | ? |
| 0x0C | 32× `FF` | ? (maybe custom EQ, empty) |
| 0x0D | `04 FF` | ? |
| 0x0F | `0F FF` | ? |
| 0x13 | `0F FF` | ? |
| 0x19 | `01 01 00 00` | ? |
| 0x1A | `FF` | ? |
| 0x1B | `0C 09 00` | ? |
| **0x24** | `00 00 00` | **Byte 0 = ANC mode** (verified by switching) |
| 0x25 | `05 FF` | ? |
| 0x27 | `00 5A 00` | ? (does not change when switching modes) |
| 0x2C | `00 00 00` | ? |
| 0x2E | `38` | ? |
| 0x2F | `01`/`00` | Changed once when switching normal→ANC. Relation unclear |
| 0x30 | `02` | ? |
| 0x31 | `01` | ? |
| 0x32 | `00 01` | ? |
| 0x33 | 6× `00` | ? |
| 0x34 | 40 bytes, starts with `03 00…` | ? (maybe EQ/button mapping) |
| 0x36 | `00 01` | ? |
| 0x3D | `00 00 00 00` | ? |
| 0x48 | `07 FF` | ? |
| 0x49 | `00` | ? |
| 0x50 | `00 00 00 00` | ? |
| 0x51 | `01 00` | ? |
| 0x52 | `00` | ? |
| 0x6B | `FF` | ? |

## How to decode further settings
1. Quit the widget (otherwise channel 15 is busy).
2. Read the status and save it.
3. Change **one** setting in the soundcore app on the phone (EQ, wear detection, auto-off, buttons …).
4. Read the status again and compare. The tag that changed is the setting you are looking for.
5. To find the command that sets it: try something analogous to `06 81`, or look at the OpenSCQ30 sources for D1402
   (`lib/src/devices/soundcore/d1402*`).

## Sources
- OpenSCQ30: https://github.com/Oppzippy/OpenSCQ30 (D1406 not supported, issue #434)
