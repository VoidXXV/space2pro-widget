# Space 2 Pro Widget

[English](README.md) · **Deutsch**

Kleines Windows-Desktop-Widget für die **Anker Soundcore Space 2 Pro** (Modell D1406):
zeigt den Akkustand und schaltet den Geräuschmodus (ANC / Transparenz / Normal) per Klick um.
Dafür ist keine soundcore-App nötig.

![Widget in der Windows-11-Taskleiste](docs/screenshot.de.png)

## Voraussetzungen
- Windows 10/11 mit Bluetooth
- Python 3.10 oder neuer (`winget install Python.Python.3.13`)
- Kopfhörer in Windows gekoppelt

## Installation
`install.cmd` doppelklicken. Das Skript startet das Widget und legt eine Verknüpfung im Autostart an.

Die Bluetooth-Adresse wird automatisch aus den gekoppelten Geräten gelesen. Falls das nicht klappt,
in `space2pro_widget.json` eintragen:

```json
{"address": "XX:XX:XX:XX:XX:XX"}
```

## Bedienung
- Ziehen mit der linken Maustaste verschiebt das Widget. Lässt man es über der Taskleiste los,
  rastet es dort senkrecht mittig ein. Mit 36 px Höhe passt es in die 48 px hohe Taskleiste von Windows 11.
- Rechtsklick öffnet das Menü (Vordergrund an/aus, Beenden).
- Solange das Widget läuft, belegt es die Steuerverbindung. Die soundcore-App am PC kann dann nicht verbinden.
- Die Texte richten sich nach der Windows-Anzeigesprache (Deutsch oder Englisch).

## Statuspunkt
| Farbe | Bedeutung |
|---|---|
| grün | verbunden, Kopfhörer antworten |
| gelb, „Keine Antwort“ | Verbindung steht, aber die Kopfhörer antworten nicht |
| rot | nicht verbunden (aus, außer Reichweite oder beim Laden) |

**Gelb heißt meistens:** Ein anderes Gerät hat die Steuerung, typischerweise das Handy per Multipoint.
Die Kopfhörer bedienen die Steuerung nur für ein Gerät gleichzeitig. Andere Verbindungen werden zwar
angenommen, aber ignoriert. Abhilfe:
1. Handy vom Kopfhörer trennen.
2. Bleibt es gelb: Kopfhörer aus- und wieder einschalten. Nach dem Trennen hängt die Steuerung manchmal,
   bis die Kopfhörer neu gestartet werden.

## Protokoll
Details zum reverse-engineerten Protokoll stehen in [PROTOCOL.md](PROTOCOL.md) (Englisch).
Grundlage war [OpenSCQ30](https://github.com/Oppzippy/OpenSCQ30).

## Entstehung
Dieses Projekt ist „vibecoded“: Code, Protokollanalyse und Doku sind im Dialog mit einer KI
(Claude) entstanden und wurden am eigenen Gerät getestet. Es gibt keine Garantie, dass alles
fehlerfrei ist.

## Lizenz
Copyright © 2026 VoidXXV. Lizenziert unter der [GNU GPL v3.0](LICENSE) oder einer späteren Version.

Inoffizielles Projekt, keine Verbindung zu Anker/soundcore.
