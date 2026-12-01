# Märklin-Weboberfläche mit Lichtschranken-Pendelbetrieb

Mit diesem Programm steuerst du Märklin-Loks über eine Webseite im Browser (Handy, Tablet oder PC).
Ein Raspberry Pi hängt dazu über einen CAN-Adapter am Märklin-CAN-Bus. An zwei Lichtschranken
kann die Lok automatisch anhalten und zwischen den beiden Schranken **pendeln**.

Diese Anleitung ist für Einsteiger gedacht. Alle Schritte stehen der Reihe nach da, du musst nichts
vorab wissen. Arbeite sie einfach von oben nach unten durch.

---

## Inhaltsverzeichnis

1. [Was kann das Programm?](#1-was-kann-das-programm)
2. [Was du brauchst](#2-was-du-brauchst)
3. [Aufbau und Verkabelung](#3-aufbau-und-verkabelung)
4. [Raspberry Pi vorbereiten](#4-raspberry-pi-vorbereiten)
5. [CAN-Adapter einrichten](#5-can-adapter-einrichten)
6. [Programm installieren](#6-programm-installieren)
7. [Lichtschranken testen](#7-lichtschranken-testen)
8. [Programm starten](#8-programm-starten)
9. [Bedienung der Weboberfläche](#9-bedienung-der-weboberfläche)
10. [Lichtschranken und Pendelbetrieb](#10-lichtschranken-und-pendelbetrieb)
11. [Einstellungen (Umgebungsvariablen)](#11-einstellungen-umgebungsvariablen)
12. [Automatischer Start beim Hochfahren](#12-automatischer-start-beim-hochfahren)
13. [Fehlersuche](#13-fehlersuche)
14. [Sicherheitshinweise](#14-sicherheitshinweise)
15. [Dateien im Überblick](#15-dateien-im-überblick)
16. [Kleines Glossar](#16-kleines-glossar)

---

## 1. Was kann das Programm?

- **Loks fahren:** Geschwindigkeit per Regler oder Schnelltasten (0, 10, 25, 50, 75, 100 %), Richtung,
  Licht und Funktionen, Lok-Nothalt.
- **Gleisspannung:** GO, HALT (alle Loks stehen, Spannung bleibt) und STOPP (Gleisspannung aus).
- **Lokliste:** Deine Loks mit Name, Protokoll (MFX, Märklin Motorola, DCC) und Adresse. Die Liste wird
  auf dem Raspberry Pi gespeichert, also auf jedem Gerät gleich angezeigt. Favoriten (★) sind möglich.
- **Zusammenarbeit mit der MS2:** Die **Mobile Station 2 (MS2) bleibt der „Chef“** (Master). Der Pi löst
  nichts selbst aus, sondern liest passiv mit, welche Lok du an der MS2 gerade fährst, und kann sie dann
  in der Webseite übernehmen.
- **Lichtschranken (GPIO17 und GPIO27):** Fährt eine Lok durch eine Lichtschranke, wird sie angehalten.
- **Pendelbetrieb:** Die Lok wartet nach dem Halt eine einstellbare Zeit (Standard 10 s) und fährt dann
  mit der gleichen Geschwindigkeit in die Gegenrichtung, bis sie die andere Lichtschranke erreicht.

---

## 2. Was du brauchst

### Hardware

| Teil | Hinweis |
|------|---------|
| Raspberry Pi | Jedes Modell mit 40-poliger Stiftleiste (Pi 3, 4, 5, Zero 2 W …), Netzteil, microSD-Karte |
| Waveshare **2-CH CAN HAT** | CAN-Adapter mit zwei MCP2515-Chips, wird auf den Pi gesteckt |
| Märklin **Mobile Station 2** und **Gleisbox** (oder Central Station) | Die Anlage mit CAN-Anschluss |
| CAN-Kabel | Verbindung vom HAT zum Märklin-CAN-Bus |
| 2 × Lichtschranken-Modul | Modul mit Digital-Ausgang **D0** (z. B. Infrarot-Hindernissensor mit LM393) |
| Jumper-/Dupont-Kabel | Zum Anschluss der Lichtschranken am Pi |
| Netzwerk | WLAN oder LAN, damit du von Handy/PC auf den Pi zugreifen kannst |

### Software (wird in dieser Anleitung installiert)

- Raspberry Pi OS (empfohlen: aktuelle Version, 64 Bit, „Lite“ reicht)
- Python 3 mit den Paketen **Flask**, **python-can**, **gpiozero** (und **lgpio**)
- **can-utils** (Testwerkzeuge für den CAN-Bus)

---

## 3. Aufbau und Verkabelung

> **Wichtig:** Schalte den Raspberry Pi **aus und ziehe das Netzteil**, bevor du etwas aufsteckst oder
> verkabelst.

### 3.1 CAN-HAT aufstecken

Stecke den Waveshare 2-CH CAN HAT auf die 40-polige Stiftleiste des Raspberry Pi und befestige ihn mit
den mitgelieferten Abstandsbolzen.

### 3.2 Verbindung zur Märklin-Anlage

Der HAT hat zwei CAN-Kanäle. Du benutzt **einen** davon (in dieser Anleitung `can0`). Verbinde dessen
Klemmen mit dem Märklin-CAN-Bus:

| HAT-Klemme | Märklin-CAN |
|------------|-------------|
| CAN-H (High) | CAN-High |
| CAN-L (Low) | CAN-Low |
| GND | Masse |

Wichtige Hinweise dazu:

- Die genaue **Belegung der Märklin-Buchsen** (MS2, Gleisbox) entnimmst du der Märklin-Anleitung. Vertausche
  CAN-H und CAN-L nicht. Wenn später gar nichts ankommt, ist das die häufigste Ursache.
- Der **120-Ω-Abschlusswiderstand** auf dem HAT (Jumper oder Schalter, siehe Waveshare-Anleitung) bleibt
  im Zweifel zuerst **aus**, weil der Märklin-Bus normalerweise schon abgeschlossen ist. Gibt es später
  viele Übertragungsfehler, kannst du ihn probeweise einschalten.

### 3.3 Lichtschranken anschließen

Die beiden Lichtschranken-Module haben meist drei Anschlüsse: **VCC**, **GND** und **D0** (Digital-Ausgang).

| Modul | Raspberry Pi | Physische Pinnummer |
|-------|--------------|---------------------|
| Beide: VCC | 3,3 V | Pin 1 |
| Beide: GND | GND | Pin 6 (oder 9, 14, 20 …) |
| Lichtschranke 1: D0 | GPIO17 | **Pin 11** |
| Lichtschranke 2: D0 | GPIO27 | **Pin 13** |

Zur Orientierung: Mit der Stiftleiste oben und der SD-Karte links liegt Pin 1 oben links, Pin 2 oben
rechts, Pin 3 darunter links usw. (ungerade Pins links, gerade rechts).

> **Achtung, 3,3 Volt!** Die Eingänge des Raspberry Pi vertragen **maximal 3,3 V**. Versorge die Module
> deshalb aus **3,3 V** (Pin 1), **nicht** aus 5 V. Bei 5 V Betriebsspannung geben viele Module am Ausgang
> D0 ebenfalls 5 V aus und können den Pi beschädigen.
>
> Falls du die Anschlüsse bei aufgestecktem HAT nicht erreichst: Der HAT belegt nur die SPI-Pins sowie
> GPIO23 und GPIO25. GPIO17 und GPIO27 bleiben frei. Schau in der Waveshare-Anleitung nach, wie du die
> Pins am HAT abgreifst (durchgeführte Stiftleiste oder Lötpunkte).

Die Module haben meist zwei Potentiometer oder Schrauben. Eine stellt die **Empfindlichkeit/Reichweite** ein.
Außerdem leuchten ein oder zwei LEDs, die beim Auslösen umschalten. Das hilft später beim Einstellen.

---

## 4. Raspberry Pi vorbereiten

### 4.1 Betriebssystem auf die SD-Karte schreiben

1. Lade auf deinem PC den **Raspberry Pi Imager** von <https://www.raspberrypi.com/software/> herunter und installiere ihn.
2. Wähle dein Pi-Modell und **Raspberry Pi OS (64-bit)** bzw. „Raspberry Pi OS Lite“.
3. Klicke vor dem Schreiben auf **Einstellungen bearbeiten** (Zahnrad) und trage ein:
   - **Hostname:** `canbus` (dann ist der Pi später als `canbus.local` erreichbar)
   - **Benutzername und Passwort:** merke dir beides gut
   - **WLAN-Zugangsdaten**, falls du kein LAN-Kabel benutzt
   - **SSH aktivieren** (Passwort-Anmeldung)
4. Schreibe die Karte, stecke sie in den Pi und schalte ihn ein. Der erste Start dauert einige Minuten.

### 4.2 Per SSH anmelden

SSH ist eine Textverbindung zum Pi. Auf dem PC öffnest du ein Terminal (Windows: „PowerShell“ oder
„Eingabeaufforderung“, Mac/Linux: „Terminal“) und gibst ein (`DEINNAME` ersetzen):

```bash
ssh DEINNAME@canbus.local
```

Funktioniert `canbus.local` nicht, nimm die IP-Adresse des Pi aus deinem Router. Beim ersten Mal mit `yes`
bestätigen, dann das Passwort eingeben (die Eingabe bleibt unsichtbar, das ist normal).

### 4.3 System aktualisieren

```bash
sudo apt update
sudo apt full-upgrade -y
sudo reboot
```

Nach dem Neustart (etwa eine Minute) wieder per SSH anmelden.

---

## 5. CAN-Adapter einrichten

Der CAN-HAT muss einmalig im System aktiviert werden. Das ist der kniffligste Teil der Installation, geh
ihn in Ruhe durch.

### 5.1 SPI und CAN-Treiber aktivieren

Öffne die Konfigurationsdatei (bei Raspberry Pi OS „Bookworm“ und neuer liegt sie unter
`/boot/firmware/config.txt`, bei älteren Versionen unter `/boot/config.txt`):

```bash
sudo nano /boot/firmware/config.txt
```

Ans **Ende** der Datei fügst du diese Zeilen ein:

```ini
dtparam=spi=on
dtoverlay=mcp2515-can1,oscillator=12000000,interrupt=25,spimaxfrequency=2000000
dtoverlay=mcp2515-can0,oscillator=12000000,interrupt=23,spimaxfrequency=2000000
```

Speichern mit `Strg+O`, `Enter`, beenden mit `Strg+X`.

Hinweise:

- `oscillator=12000000` ist die Taktfrequenz des Quarzes auf dem HAT (12 MHz). Auf manchen Platinen-Versionen
  sitzt ein 16-MHz-Quarz (dann `oscillator=16000000`). Die Frequenz steht auf dem silbernen Quarz
  auf der Platine. Bei einem falschen Wert funktioniert die Übertragung nicht oder liefert Datenmüll.
- Maßgeblich ist immer die **Anleitung von Waveshare** zu deiner HAT-Version.

Dann neu starten:

```bash
sudo reboot
```

### 5.2 Prüfen, ob der Treiber läuft

Nach dem Neustart per SSH anmelden und eingeben:

```bash
dmesg | grep -i mcp251
ip link show
```

Du solltest Meldungen zu `mcp251x` sehen und in `ip link show` Einträge **`can0`** (und `can1`).
Fehlen sie, prüfe die Zeilen in `config.txt` (Tippfehler?) und den Sitz des HATs.

### 5.3 Werkzeuge für den CAN-Bus installieren

```bash
sudo apt install -y can-utils
```

### 5.4 CAN-Schnittstelle einschalten

Der Märklin-CAN-Bus läuft mit **250 kbit/s**:

```bash
sudo ip link set can0 up type can bitrate 250000
```

Kontrolle:

```bash
ip -details link show can0
```

In der Ausgabe sollte `UP` und `bitrate 250000` stehen.

### 5.5 CAN-Verkehr mitlesen (Test)

Das Gleisbox-System muss eingeschaltet sein. Gib ein:

```bash
candump can0
```

Bewege jetzt an der **MS2** den Fahrregler einer Lok. Es sollten laufend neue Zeilen erscheinen. Das ist
der Beweis, dass die Verkabelung stimmt. Mit `Strg+C` beendest du `candump`.

Kommt nichts an, probiere `candump can1` (vielleicht hängt dein Kabel am anderen Kanal; in dem Fall
benutzt du später `CAN_CHANNEL=can1`, siehe [Einstellungen](#11-einstellungen-umgebungsvariablen)).

### 5.6 CAN-Schnittstelle bei jedem Start automatisch einschalten

Der Befehl aus 5.4 gilt nur bis zum nächsten Neustart. Damit er automatisch läuft, legst du einen
kleinen Systemdienst an:

```bash
sudo nano /etc/systemd/system/can0.service
```

Inhalt:

```ini
[Unit]
Description=CAN-Schnittstelle can0 (250 kbit/s)
After=sys-subsystem-net-devices-can0.device
BindsTo=sys-subsystem-net-devices-can0.device

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/sbin/ip link set can0 up type can bitrate 250000
ExecStop=/sbin/ip link set can0 down

[Install]
WantedBy=multi-user.target
```

Aktivieren:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now can0.service
systemctl status can0.service
```

Dort sollte `active (exited)` stehen.

> Wenn du `can0` zuvor von Hand eingeschaltet hattest, schalte die Schnittstelle vorher aus:
> `sudo ip link set can0 down`.

---

## 6. Programm installieren

### 6.1 Benötigte Python-Pakete

Am einfachsten über die Paketverwaltung des Systems:

```bash
sudo apt install -y python3-flask python3-can python3-gpiozero python3-lgpio
```

Kontrolle:

```bash
python3 -c "import flask, can, gpiozero; print('alles da, python-can', can.__version__)"
```

Es sollte `alles da …` erscheinen. Das Programm braucht **python-can ab Version 4**. Ist die Version
niedriger oder fehlt ein Paket, gibt es die Alternative mit einer virtuellen Umgebung:

```bash
sudo apt install -y python3-venv python3-lgpio python3-gpiozero
python3 -m venv --system-site-packages ~/maerklin-venv
~/maerklin-venv/bin/pip install flask python-can
```

(Dann startest du das Programm später mit `~/maerklin-venv/bin/python app.py` statt mit `python3 app.py`.)

### 6.2 Ordner anlegen und Dateien kopieren

Das Programm besteht aus drei Dateien. Wichtig ist die **Ordnerstruktur**:

```text
maerklin/
├── app.py            ← das Programm (Server)
├── loks.json         ← deine Lokliste (wird automatisch gepflegt)
└── static/
    └── index.html    ← die Weboberfläche
```

Lege den Ordner auf dem Pi an:

```bash
mkdir -p ~/maerklin/static
```

Kopiere nun die Dateien von deinem PC auf den Pi. Gib das **auf dem PC** ein, im Ordner, in dem die Dateien liegen
(`DEINNAME` ersetzen):

```bash
scp app.py loks.json DEINNAME@canbus.local:maerklin/
scp index.html DEINNAME@canbus.local:maerklin/static/
```

> **Achtung:** `index.html` muss im Unterordner **`static`** liegen, sonst zeigt die Webseite einen Fehler.
> Eine eigene `loks.json` ist optional: Fehlt sie, startet das Programm mit einer leeren Liste und
> legt sie beim ersten Speichern selbst an.

Kontrolle auf dem Pi:

```bash
ls -R ~/maerklin
```

---

## 7. Lichtschranken testen

Bevor du die Lichtschranken in das Programm einbindest, prüfst du, ob sie richtig arbeiten und **bei welchem
Pegel sie auslösen** („aktiv-low“ oder „aktiv-high“). Das spart später viel Ärger.

Lege auf dem Pi eine Testdatei an:

```bash
nano ~/maerklin/test_lichtschranke.py
```

Inhalt:

```python
from gpiozero import DigitalInputDevice
import time

pins = {17: "Lichtschranke 1", 27: "Lichtschranke 2"}
geraete = {p: DigitalInputDevice(p, pull_up=None, active_state=True) for p in pins}

print("Strg+C zum Beenden. 1 = HIGH, 0 = LOW")
try:
    while True:
        print("   ".join(f"{n}: {int(geraete[p].value)}" for p, n in pins.items()), end="\r")
        time.sleep(0.2)
except KeyboardInterrupt:
    pass
```

Start (das Hauptprogramm darf dabei **nicht** laufen):

```bash
python3 ~/maerklin/test_lichtschranke.py
```

Halte nun einen Gegenstand (oder die Lok) in den Lichtstrahl und nimm ihn wieder weg:

- Wechselt der Wert beim **Unterbrechen** von `1` auf `0`, löst das Modul bei **LOW** aus. Das ist der
  Normalfall und die Voreinstellung des Programms (`BARRIER_ACTIVE=low`).
- Wechselt er beim Unterbrechen von `0` auf `1`, löst das Modul bei **HIGH** aus. Dann startest du das
  Programm später mit `BARRIER_ACTIVE=high`.
- Ändert sich nichts: Verkabelung (VCC, GND, D0) und Empfindlichkeits-Schraube prüfen, ggf. Abstand
  zwischen Sender/Empfänger oder zum Reflektor verringern.

Beide Schranken müssen **gleich** arbeiten, denn die Einstellung gilt für beide gemeinsam.

---

## 8. Programm starten

```bash
cd ~/maerklin
python3 app.py
```

Beim Start erscheinen Meldungen von Flask, z. B. `Running on http://0.0.0.0:8080`. Lass das Terminal
offen, solange das Programm laufen soll. Beenden mit `Strg+C`.

Öffne nun im Browser deines Handys, Tablets oder PCs (im selben Netzwerk):

```text
http://canbus.local:8080
```

oder mit der IP-Adresse: `http://192.168.x.x:8080`. Die IP-Adresse des Pi zeigt dir `hostname -I`.

**Erster Funktionstest**

1. Die Seite lädt, ganz unten findest du das aufklappbare Feld **CAN-Log**. Dort sollten laufend `RX`-Zeilen
   erscheinen, wenn auf dem Bus etwas passiert.
2. Fahre an der **MS2** kurz eine Lok. Bei aktivem Haken „Lok der MS2 automatisch übernehmen“ sollte sie
   unter **Aktuelle Lok** erscheinen.
3. Drücke in der Weboberfläche eine Schnelltaste (z. B. 10) und danach 0. Die Lok sollte reagieren.

Zum Log gehören auch Zeilen wie `Lichtschranke aktiv: GPIO17 …` und `… GPIO27 …`. Damit weißt du, dass
die Lichtschranken eingelesen werden.

---

## 9. Bedienung der Weboberfläche

Die Seite besteht aus mehreren Karten, von oben nach unten:

### Gleisspannung

| Taste | Wirkung |
|-------|---------|
| **▶ GO** | Gleisspannung einschalten |
| **⏸ HALT** | Alle Loks bleiben stehen, die Spannung bleibt an |
| **⏹ STOPP** | Gleisspannung aus (Notaus für die ganze Anlage) |

Darunter findest du die Einstellungen für das Pendeln (siehe [Kapitel 10](#10-lichtschranken-und-pendelbetrieb)).

### Meine Loks

Hier steht deine gespeicherte Lokliste.

- **Alle / ★ Favoriten:** Filter.
- **Lok antippen:** wählt sie als aktuelle Lok aus.
- **⭐** markiert als Favorit, **🗑** löscht den Eintrag.

### Aktuelle Lok

- **Protokoll** (MFX, Märklin Motorola, DCC) und **Adresse** der Lok, die gerade gesteuert wird.
- **Name** eintragen und **💾 Speichern** legt die Lok in der Liste ab.
- **Haken „Lok der MS2 automatisch übernehmen“:** Sobald du an der MS2 eine Lok bedienst, übernimmt die
  Webseite deren Protokoll und Adresse automatisch. So bekommst du auch die Adressen von
  MFX-Loks heraus. Möchtest du ohne Mitlesen selbst auswählen, nimm den Haken heraus.

### Fahren

- **Regler** für die Geschwindigkeit (0 bis 100 %).
- **Schnelltasten** 0, 10, 25, 50, 75, 100: setzen die Geschwindigkeit sofort.
- **◀ Rückwärts / Vorwärts ▶:** Fahrtrichtung.
- **⚠ LOK-NOTHALT:** hält nur die gewählte Lok sofort an (die Gleisspannung bleibt an).

### Funktionen

Tasten für die Lok-Funktionen (Licht, Sound usw.), je nach Lok und Decoder.

### Liste sichern / übertragen

**Exportieren** zeigt deine Lokliste als Text an (zum Sichern). **Importieren** liest einen solchen Text
wieder ein (z. B. auf einem neuen Pi).

### CAN-Log

Aufklappbares Protokoll der letzten Nachrichten auf dem CAN-Bus (`RX` = empfangen, `TX` = gesendet)
sowie der Meldungen zu den Lichtschranken. Hier schaust du bei Problemen zuerst nach.

---

## 10. Lichtschranken und Pendelbetrieb

### 10.1 So funktioniert es

- Löst eine Lichtschranke aus (der Strahl wird unterbrochen), erhält **jede fahrende Lok** den Befehl
  „Geschwindigkeit 0“. Sie bremst also mit der am Decoder eingestellten **Bremsverzögerung** ab. Das ist
  kein Nothalt.
- **Ohne Pendeln:** Die Lok bleibt stehen, bis du sie wieder losfahren lässt.
- **Mit Pendeln:** Nach der Wartezeit wechselt der Pi die Fahrtrichtung und gibt die **gleiche
  Geschwindigkeit** wie vor dem Halt wieder frei. Die Lok fährt zur anderen Lichtschranke, hält dort, wartet,
  kehrt um, und so weiter.

### 10.2 Pendeln benutzen

1. Wähle die Lok aus (aktuelle Lok).
2. Wähle **einmal die Fahrtrichtung** (Vorwärts oder Rückwärts) in der Weboberfläche oder an der MS2.
   Der Pi muss die Richtung kennen, um sie später umzukehren. Sonst steht im Log „Fahrtrichtung unbekannt,
   kein Neustart“.
3. Setze unter „Gleisspannung“ den Haken **„Pendeln zwischen den Lichtschranken“**.
4. Stelle die **Wartezeit** ein (1 bis 600 Sekunden). Die Änderung gilt ab dem nächsten Halt.
5. Starte die Lok mit dem Regler oder einer Schnelltaste (empfohlen für den Anfang: 10 oder 25 %).

Daneben erscheint „– wartet auf Neustart“, solange die Lok an einer Schranke wartet.

### 10.3 Pendeln abbrechen

Der geplante Neustart wird abgebrochen, wenn

- du **HALT** oder **STOPP** drückst,
- du die Lok in der Weboberfläche bedienst (Geschwindigkeit, Richtung, Nothalt),
- jemand die Lok an der **MS2** bedient,
- du den Haken **Pendeln** wieder entfernst.

### 10.4 Die Sperre der Abfahrtsschranke (`IGNORE_MAX`)

Kurze Loks stehen nach dem Halt schon **hinter** der Lichtschranke. Beim Zurückfahren würden sie dieselbe
Schranke erneut durchqueren und sofort wieder anhalten. Das verhindert das Programm:

- Beim Neustart wird die Schranke, an der die Lok gehalten hat, kurz **gesperrt**.
- Sobald die Lok sie in Gegenrichtung durchfahren hat, wird sie **wieder scharf**.
- Die **andere** Schranke bleibt immer scharf.
- **Sicherheitsgrenze:** Fährt die Lok nie durch die gesperrte Schranke, hebt das Programm die Sperre nach
  `IGNORE_MAX` Sekunden (Standard 20) selbst auf. Die Zeit läuft ab dem **Neustart**, nicht ab dem Halt,
  ist also unabhängig von der Wartezeit. Der Wert muss nur reichen, damit die Lok nach dem Anfahren wieder
  durch die Abfahrtsschranke kommt. Bei sehr niedriger Geschwindigkeit oder langen Zügen erhöhst du ihn,
  z. B. `IGNORE_MAX=40`.

### 10.5 Tipps für den Aufbau

- **Bremsweg beachten:** Die Lok fährt nach dem Auslösen noch ein Stück weiter. Setze die Lichtschranken
  deshalb **weit genug vor das Streckenende**. Mit höherer Geschwindigkeit wird der Bremsweg länger.
  Eine **größere Bremsverzögerung** am Decoder macht ihn ebenfalls länger, eine kleinere verkürzt ihn.
- **Mit niedriger Geschwindigkeit anfangen** und erst danach steigern.
- **Beide Schranken auf gleicher Höhe** über dem Gleis anbringen, sodass auch die kleinste Lok sicher
  auslöst.
- **Umgebungslicht:** Infrarot-Module können durch starkes Sonnen- oder Lampenlicht gestört werden.
  Nimm im Zweifel einen schattigeren Platz oder stelle die Empfindlichkeit nach.
- **Mehrere Loks:** Fahren mehrere Loks gleichzeitig, halten und pendeln **alle** gemeinsam.

---

## 11. Einstellungen (Umgebungsvariablen)

Einstellungen gibst du beim Start vor das Programm. Beispiel mit zwei Werten:

```bash
BARRIER_ACTIVE=high SHUTTLE_WAIT=15 python3 app.py
```

| Variable | Standard | Bedeutung |
|----------|----------|-----------|
| `CAN_CHANNEL` | `can0` | CAN-Schnittstelle, z. B. `can1` |
| `PORT` | `8080` | Port der Webseite |
| `BARRIER_PINS` | `17,27` | GPIO-Nummern (BCM) der Lichtschranken, durch Komma getrennt |
| `BARRIER_ACTIVE` | `low` | Pegel, bei dem die Schranke auslöst: `low` oder `high` (siehe Kapitel 7) |
| `SHUTTLE_WAIT` | `10` | Standard-Wartezeit des Pendelns in Sekunden (in der Weboberfläche änderbar) |
| `IGNORE_MAX` | `20` | Sicherheitsgrenze der Schrankensperre in Sekunden (siehe Kapitel 10.4) |

Die in der Weboberfläche eingestellte Wartezeit und der Haken „Pendeln“ gelten, bis das Programm neu
gestartet wird. Danach gelten wieder die Werte aus den Startvorgaben (Pendeln ist nach dem Start immer aus).

---

## 12. Automatischer Start beim Hochfahren

Damit die Weboberfläche nach jedem Einschalten des Pi von allein läuft, legst du einen Systemdienst an.
Ersetze `DEINNAME` durch deinen Benutzernamen (den zeigt dir der Befehl `whoami`).

```bash
sudo nano /etc/systemd/system/maerklin.service
```

Inhalt:

```ini
[Unit]
Description=Märklin Weboberfläche
After=can0.service network-online.target
Wants=can0.service network-online.target

[Service]
User=DEINNAME
WorkingDirectory=/home/DEINNAME/maerklin
ExecStart=/usr/bin/python3 /home/DEINNAME/maerklin/app.py
Restart=on-failure
RestartSec=5
# Optionale Einstellungen, siehe Kapitel 11:
#Environment=BARRIER_ACTIVE=low
#Environment=SHUTTLE_WAIT=10

[Install]
WantedBy=multi-user.target
```

(Hast du eine virtuelle Umgebung benutzt, trage bei `ExecStart` den Pfad `/home/DEINNAME/maerklin-venv/bin/python` ein.)

Aktivieren und starten:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now maerklin.service
```

Nützliche Befehle:

| Befehl | Wirkung |
|--------|---------|
| `systemctl status maerklin.service` | Läuft das Programm? |
| `journalctl -u maerklin.service -f` | Meldungen live mitlesen (beenden mit `Strg+C`) |
| `sudo systemctl restart maerklin.service` | Programm neu starten (z. B. nach einer Änderung) |
| `sudo systemctl stop maerklin.service` | Programm anhalten |
| `sudo systemctl disable maerklin.service` | Automatischen Start abschalten |

> Während der Dienst läuft, kannst du `python3 app.py` nicht zusätzlich von Hand starten, weil der Port und die
> GPIO-Pins schon belegt sind. Stoppe den Dienst vorher.

---

## 13. Fehlersuche

| Problem | Mögliche Ursache und Lösung |
|---------|----------------------------|
| `canbus.local` wird nicht gefunden | IP-Adresse des Pi im Router nachsehen und stattdessen nutzen. Prüfen, ob Pi und Gerät im selben Netz sind. |
| Beim Start: `OSError: [Errno 19] No such device` oder `Cannot find device "can0"` | CAN-HAT-Treiber nicht aktiv. Zeilen in `config.txt` prüfen (Kapitel 5.1), Pi neu starten, `ip link show` kontrollieren. |
| `candump can0` zeigt nichts | Verkabelung CAN-H/CAN-L prüfen (nicht vertauscht?), Masse verbunden? Ist `can0` mit 250000 gestartet (Kapitel 5.4)? Anderen Kanal (`can1`) probieren. Quarz-Frequenz (`oscillator`) prüfen. |
| Im Log `TX-FEHLER … Network is down` | Die Schnittstelle ist nicht eingeschaltet: `sudo ip link set can0 up type can bitrate 250000` oder `can0.service` einrichten (Kapitel 5.6). |
| Im Log `TX-FEHLER … No buffer space available` | Der CAN-Bus nimmt nichts an: Verkabelung/Abschlusswiderstand/Bitrate prüfen. Läuft die Gleisbox? |
| Weboberfläche lädt nicht | Läuft das Programm (`systemctl status maerklin.service`)? Richtige Adresse und Port 8080? Liegt `index.html` im Ordner `static`? |
| `Address already in use` | Das Programm läuft schon (z. B. als Dienst). Mit `sudo systemctl stop maerklin.service` stoppen. Oder anderen Port wählen: `PORT=8081`. |
| `ModuleNotFoundError: No module named 'flask'` (oder `can`) | Pakete installieren (Kapitel 6.1). Bei virtueller Umgebung den richtigen Python-Pfad benutzen. |
| Lok reagiert in der Weboberfläche nicht | Richtiges Protokoll und richtige Adresse gewählt? Gleisspannung eingeschaltet (GO)? CAN-Log: Erscheinen `TX`-Zeilen? Bei MFX-Loks: Lok muss an der MS2 angemeldet sein. Fahre sie einmal an der MS2, damit der Pi die Adresse mitlesen kann. |
| Lok wird nicht automatisch von der MS2 übernommen | Haken „Lok der MS2 automatisch übernehmen“ gesetzt? Regler an der MS2 bewegen. Der Pi liest nur mit, wenn die MS2 Fahrbefehle sendet. |
| Log: `Lichtschranken deaktiviert: gpiozero nicht installiert` | `sudo apt install python3-gpiozero python3-lgpio`. Bei virtueller Umgebung mit `--system-site-packages` anlegen. |
| Log: `Lichtschranke GPIOxx Fehler: …` | Pin ist von einem anderen Programm belegt (z. B. dem Testskript oder einem zweiten Programmlauf) oder die Pin-Nummer stimmt nicht. Andere Programme beenden. |
| Lok hält **dauernd** an oder gar nicht, ohne dass der Strahl unterbrochen wird | Falscher Pegel: Kapitel 7 durchführen und ggf. `BARRIER_ACTIVE=high` setzen. |
| Lok hält nie an der Lichtschranke | Modul reagiert nicht (Kapitel 7 testen), Empfindlichkeit zu niedrig, Log prüfen: erscheint `LICHTSCHRANKE GPIOxx: …`? Steht dort „keine fahrende Lok“, kennt der Pi die Geschwindigkeit der Lok nicht. Stelle sie einmal über Regler oder Schnelltaste ein. |
| Log: „Fahrtrichtung unbekannt, kein Neustart“ | Der Pi kennt die Fahrtrichtung noch nicht. Einmal Vorwärts oder Rückwärts in der Weboberfläche (oder an der MS2) wählen. |
| Lok fährt nach dem Neustart nur ein kurzes Stück zurück | Die Sperre der Abfahrtsschranke ist zu kurz oder die Lok hat die Schranke beim Zurückfahren nicht durchfahren. Im Log nach „ignoriert“ und „wieder scharf“ schauen. Ggf. `IGNORE_MAX` erhöhen. |
| Lok fährt über das Streckenende hinaus | Lichtschranke näher an die Strecke setzen bzw. weiter vom Ende weg, kleinere Geschwindigkeit wählen oder Bremsverzögerung am Decoder verkürzen (Kapitel 10.5). |
| Nach Neustart ist „Pendeln“ wieder aus | Das ist Absicht. Haken neu setzen. |

**Hilfreich bei jedem Problem:** das **CAN-Log** in der Weboberfläche und
`journalctl -u maerklin.service -f` (beim Betrieb als Dienst) bzw. die Ausgabe im Terminal.

---

## 14. Sicherheitshinweise

- **Elektrik:** Die GPIO-Eingänge des Pi vertragen nur **3,3 V**. Niemals 5 V an einen GPIO-Pin legen.
  Immer bei ausgeschaltetem Pi verkabeln.
- **Zugriffsschutz:** Die Weboberfläche hat **kein Passwort**. Betreibe sie nur im **eigenen Heimnetz**
  und gib den Port 8080 **nicht** im Router ins Internet frei.
- **Kein Ersatz für Sicherheitseinrichtungen:** Lichtschranken und Software ersetzen keine mechanischen
  Prellböcke und keine aufmerksame Beaufsichtigung. Lass Loks nicht unbeaufsichtigt fahren, besonders wenn
  Kinder oder Haustiere in der Nähe sind.
- **Notbremse:** Die Tasten **HALT** und **STOPP** sind immer erreichbar. Auch an der MS2 kannst du jederzeit
  die Gleisspannung abschalten.
- **Sauberes Herunterfahren:** Vor dem Ausschalten des Pi: `sudo shutdown -h now` und warten, bis die
  grüne LED nicht mehr flackert. Sonst kann die SD-Karte Schaden nehmen.

---

## 15. Dateien im Überblick

| Datei | Zweck |
|-------|-------|
| `app.py` | Das Hauptprogramm: Webserver, CAN-Kommunikation, Lichtschranken, Pendelbetrieb |
| `static/index.html` | Die Weboberfläche (läuft im Browser) |
| `loks.json` | Deine Lokliste. Wird automatisch gespeichert. Eine Sicherungskopie lohnt sich. |
| `test_lichtschranke.py` | Optionales Testskript für die Lichtschranken (Kapitel 7) |
| `/etc/systemd/system/can0.service` | Schaltet `can0` beim Start automatisch ein (Kapitel 5.6) |
| `/etc/systemd/system/maerklin.service` | Startet das Programm automatisch (Kapitel 12) |

Die Lokliste sicherst du am einfachsten über **Liste sichern / übertragen → Exportieren** in der Weboberfläche
oder indem du `loks.json` mit `scp` auf deinen PC kopierst:

```bash
scp DEINNAME@canbus.local:maerklin/loks.json .
```

---

## 16. Kleines Glossar

| Begriff | Bedeutung |
|---------|-----------|
| **CAN-Bus** | Datenleitung, über die MS2, Gleisbox und Pi miteinander reden |
| **MS2** | Märklin Mobile Station 2, das Handregler-Gerät. Sie ist hier der „Master“ |
| **Gleisbox** | Gerät, das die Befehle aufs Gleis bringt |
| **MFX / MM / DCC** | Digitalprotokolle, in denen die Lok-Decoder angesprochen werden |
| **GPIO** | Frei nutzbare Anschlusspins des Raspberry Pi (hier GPIO17 und GPIO27) |
| **BCM-Nummer** | Name des GPIO-Pins (z. B. GPIO17). Die **physische Pinnummer** (z. B. Pin 11) ist die Position auf der Stiftleiste |
| **D0** | Digitaler Ausgang eines Lichtschranken-Moduls |
| **SSH** | Textverbindung vom PC zum Pi |
| **Systemdienst (systemd)** | Programm, das Linux beim Hochfahren automatisch startet |
| **Umgebungsvariable** | Einstellung, die du beim Programmstart vor den Befehl schreibst |
| **Bremsverzögerung** | Einstellung im Lok-Decoder, die bestimmt, wie lange die Lok zum Abbremsen braucht |
