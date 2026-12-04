# Space 2 Pro Widget

**English** · [Deutsch](README.de.md)

Small Windows desktop widget for the **Anker Soundcore Space 2 Pro** (model D1406):
shows the battery level and switches the noise mode (ANC / transparency / normal) with one click.
No soundcore app needed.

![Widget in the Windows 11 taskbar](docs/screenshot.png)

## Requirements
- Windows 10/11 with Bluetooth
- Python 3.10 or newer (`winget install Python.Python.3.13`)
- Headphones paired with Windows

## Installation
Double-click `install.cmd`. The script starts the widget and adds a shortcut to the autostart folder.

The Bluetooth address is read automatically from the paired devices. If that does not work,
put it into `space2pro_widget.json`:

```json
{"address": "XX:XX:XX:XX:XX:XX"}
```

## Usage
- Drag with the left mouse button to move the widget. Drop it over the taskbar and it snaps
  into place, vertically centred. At 36 px it fits into the 48 px Windows 11 taskbar.
- Right-click opens the menu (always on top on/off, quit).
- While the widget is running, it holds the control connection. The soundcore app on the PC cannot connect then.
- The texts follow the Windows display language (German or English).

## Status dot
| Colour | Meaning |
|---|---|
| green | connected, headphones respond |
| yellow, "No response" | connection is up, but the headphones do not respond |
| red | not connected (off, out of range or charging) |

**Yellow usually means:** another device holds the control channel, typically a phone via multipoint.
The headphones serve the control channel to one device at a time. Other connections are accepted
but ignored. To fix it:
1. Disconnect the phone from the headphones.
2. If it stays yellow: turn the headphones off and on again. After disconnecting, the control channel
   sometimes stays stuck until the headphones are restarted.

## Protocol
Details of the reverse-engineered protocol are in [PROTOCOL.md](PROTOCOL.md).
It builds on [OpenSCQ30](https://github.com/Oppzippy/OpenSCQ30).

## How it was made
This project is "vibe-coded": code, protocol analysis and docs were created in a dialogue with an AI
(Claude) and tested on a real device. There is no guarantee that everything is correct.

## License
Copyright © 2026 VoidXXV. Licensed under the [GNU GPL v3.0](LICENSE) or any later version.

Unofficial project, not affiliated with Anker/soundcore.
