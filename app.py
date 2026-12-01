#!/usr/bin/env python3
# app.py - Weboberfläche für Märklin Gleisbox + MS2 (CS2-CAN-Protokoll)
# Die MS2 ist Master. Der Pi löst KEINE Discovery/Bind-Vorgänge aus,
# sondern liest Protokoll und Adresse passiv aus den MS2-Fahrbefehlen.
# Die Lokliste wird serverseitig in loks.json gespeichert.
# Lichtschranken an GPIO17 (Pin 11) und GPIO27 (Pin 13): Beim Auslösen werden die
# aktuell fahrenden Loks angehalten (Fahrstufe 0).
# Pendelbetrieb (in der Weboberfläche ein-/ausschaltbar): Nach dem Halt wartet die
# Lok SHUTTLE_WAIT Sekunden und fährt dann mit gleicher Fahrstufe in Gegenrichtung.
import json
import os
import random
import threading
import time
from collections import deque

import can
from flask import Flask, jsonify, request, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
LOKS_FILE = os.path.join(BASE, "loks.json")
CHANNEL = os.environ.get("CAN_CHANNEL", "can0")
PORT = int(os.environ.get("PORT", "8080"))

# Lichtschranke (D0-Ausgang des Sensormoduls)
BARRIER_PINS = [int(x) for x in os.environ.get("BARRIER_PINS", "17,27").split(",")]  # BCM 17 = Pin 11, 27 = Pin 13
BARRIER_ACTIVE = os.environ.get("BARRIER_ACTIVE", "low").lower()  # Pegel bei Auslösung: "low" / "high"
BARRIER_DEBOUNCE = 0.05                                           # Entprellzeit in Sekunden
SHUTTLE_WAIT = float(os.environ.get("SHUTTLE_WAIT", "10"))        # Wartezeit vor Gegenrichtung (s)
# Sicherheitsgrenze für die Sperre der Abfahrts-Schranke (s). Sie läuft ab dem NEUSTART der Lok,
# ist also unabhängig von der Wartezeit; sie muss nur für die Rückfahrt durch die Schranke reichen.
IGNORE_MAX = float(os.environ.get("IGNORE_MAX", "20"))
try:
    from gpiozero import Button
except ImportError:                    # z. B. Entwicklung auf einem PC ohne GPIO
    Button = None

# Hash: Bit 7 = 0, Bits 8+9 = 1 (Abgrenzung zum CS1-Protokoll)
HASH = (random.getrandbits(16) & 0xFC7F) | 0x0300

# Kommandos
CMD_SYSTEM, CMD_SPEED, CMD_DIR, CMD_FUNC = 0x00, 0x04, 0x05, 0x06
# System-Subkommandos
SYS_STOP, SYS_GO, SYS_HALT, SYS_NOTHALT = 0x00, 0x01, 0x02, 0x03

app = Flask(__name__, static_folder="static")
bus = can.Bus(channel=CHANNEL, interface="socketcan")

state = {"power": None, "locos": {}}
seen = {"proto": None, "addr": None, "t": 0.0}
barrier = {"available": False, "count": 0, "last": 0.0}
shuttle = {"enabled": False, "wait": SHUTTLE_WAIT}
pending = {}                           # lid -> Timer für den Neustart in Gegenrichtung
pending_lock = threading.Lock()
ignore = {}                            # pin -> {"mode": "cycle"|"release", "t": Zeit}: Schranke nach Neustart gesperrt
barrier_buttons = {}                   # pin -> gpiozero-Button
log = deque(maxlen=60)
loks_lock = threading.Lock()


# ---------- Lokliste ----------
def clean_loks(data):
    """Prüft die Liste, entfernt ungültige und doppelte Einträge."""
    if not isinstance(data, list):
        raise ValueError("Liste erwartet")
    out, keys = [], set()
    for d in data:
        if not isinstance(d, dict):
            continue
        proto, addr, name = d.get("proto"), d.get("addr"), d.get("name")
        if proto not in ("mfx", "mm", "dcc"):
            continue
        if not isinstance(addr, int) or isinstance(addr, bool) or not 0 <= addr <= 16383:
            continue
        if not isinstance(name, str) or not name.strip():
            continue
        if (proto, addr) in keys:
            continue
        keys.add((proto, addr))
        out.append({"name": name.strip()[:40], "proto": proto,
                    "addr": addr, "fav": bool(d.get("fav"))})
    return out[:500]


def read_loks():
    try:
        with open(LOKS_FILE, encoding="utf-8") as f:
            return clean_loks(json.load(f))
    except (OSError, ValueError):
        return []


def write_loks(data):
    tmp = LOKS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LOKS_FILE)        # atomar: keine halbe Datei bei Stromausfall


# ---------- CAN-Hilfsfunktionen ----------
def loc_id(proto, addr):
    addr = int(addr)
    if proto == "mm":
        return addr & 0x03FF
    if proto == "mfx":
        return 0x4000 + (addr & 0x3FFF)
    if proto == "dcc":
        return 0xC000 + (addr & 0x3FFF)
    raise ValueError("Unbekanntes Protokoll")


def proto_addr(lid):
    low = lid & 0xFFFF
    if low >= 0xC000:
        return "dcc", low - 0xC000
    if 0x4000 <= low < 0x8000:
        return "mfx", low - 0x4000
    if low < 0x0400:
        return "mm", low
    return "?", low


def uid_bytes(n):
    return int(n).to_bytes(4, "big")


def send(cmd, data=b""):
    arb = (cmd << 17) | HASH          # Response-Bit = 0 (Anforderung)
    try:
        bus.send(can.Message(arbitration_id=arb, is_extended_id=True, data=bytes(data)))
        log.append(f"TX {cmd:02X}  {bytes(data).hex(' ')}")
    except can.CanError as e:
        log.append(f"TX-FEHLER {cmd:02X}: {e}")


def note_seen(lid):
    p, a = proto_addr(lid)
    if p != "?":
        seen.update(proto=p, addr=a, t=time.time())


# ---------- Empfang ----------
def on_frame(m):
    if not m.is_extended_id:
        return
    cmd = (m.arbitration_id >> 17) & 0xFF
    resp = (m.arbitration_id >> 16) & 1
    d = bytes(m.data)
    log.append(f"RX {cmd:02X}{'R' if resp else ' '} {d.hex(' ')}")

    if cmd == CMD_SYSTEM and len(d) >= 5:
        if d[4] == SYS_GO:
            state["power"] = True
        elif d[4] == SYS_STOP:
            state["power"] = False
        elif d[4] == SYS_HALT:
            # Gleisspannung bleibt an, alle Loks stehen
            state["power"] = True
            for l in state["locos"].values():
                l["speed"] = 0

    elif cmd == CMD_SPEED and len(d) >= 6:
        lid = int.from_bytes(d[0:4], "big")
        if not resp:
            note_seen(lid)
            cancel_restart(lid)        # jemand anderes übernimmt die Lok
        state["locos"].setdefault(str(lid), {})["speed"] = int.from_bytes(d[4:6], "big")

    elif cmd == CMD_DIR and len(d) >= 5:
        lid = int.from_bytes(d[0:4], "big")
        if not resp:
            note_seen(lid)
            cancel_restart(lid)
        state["locos"].setdefault(str(lid), {})["dir"] = d[4]

    elif cmd == CMD_FUNC and len(d) >= 6:
        lid = int.from_bytes(d[0:4], "big")
        if not resp:
            note_seen(lid)
        funcs = state["locos"].setdefault(str(lid), {}).setdefault("f", {})
        funcs[str(d[4])] = d[5]


class Listener(can.Listener):
    def on_message_received(self, m):
        try:
            on_frame(m)
        except Exception as e:            # Listener darf nie abstürzen
            log.append(f"ERR {e}")


notifier = can.Notifier(bus, [Listener()])


# ---------- Lichtschranken / Pendelbetrieb ----------
def lok_name(lid):
    return "%s %d" % proto_addr(lid)


def cancel_restart(lid=None):
    """Bricht den geplanten Neustart einer Lok ab (lid=None: aller Loks)."""
    with pending_lock:
        lids = list(pending) if lid is None else [lid]
        for k in lids:
            t = pending.pop(k, None)
            if t:
                t.cancel()
                log.append(f"Pendeln: Neustart {lok_name(k)} abgebrochen")


def do_restart(lid, speed, new_dir, pin):
    """Läuft nach Ablauf der Wartezeit in einem Timer-Thread."""
    with pending_lock:
        if pending.get(lid) is not threading.current_thread():
            return                     # inzwischen abgebrochen
        del pending[lid]
    if not shuttle["enabled"] or state["power"] is False:
        return
    # Die Schranke, an der die Lok gehalten hat, wird beim Zurückfahren noch einmal
    # überquert (kurze Loks stehen dahinter). Diese Überquerung darf nicht auslösen.
    btn = barrier_buttons.get(pin)
    blocked_now = bool(btn and btn.is_pressed)
    ignore[pin] = {"mode": "release" if blocked_now else "cycle", "t": time.time()}
    send(CMD_DIR, uid_bytes(lid) + bytes([new_dir]))
    time.sleep(0.2)                    # Richtungswechsel abwarten
    send(CMD_SPEED, uid_bytes(lid) + speed.to_bytes(2, "big"))
    loc = state["locos"].setdefault(str(lid), {})
    loc["dir"], loc["speed"] = new_dir, speed
    log.append(f"Pendeln: {lok_name(lid)} fährt in Gegenrichtung ({'vorwärts' if new_dir == 1 else 'rückwärts'})")


def schedule_restart(lid, speed, cur_dir, pin):
    if cur_dir not in (1, 2):
        log.append(f"Pendeln: Fahrtrichtung von {lok_name(lid)} unbekannt, kein Neustart")
        return
    new_dir = 2 if cur_dir == 1 else 1
    t = threading.Timer(shuttle["wait"], do_restart, args=(lid, speed, new_dir, pin))
    t.daemon = True
    with pending_lock:
        old = pending.pop(lid, None)
        if old:
            old.cancel()
        pending[lid] = t
    t.start()


def stop_moving_locos():
    """Hält alle Loks an, deren letzte bekannte Fahrstufe > 0 ist.
    Rückgabe: Liste von (lid, vorherige Fahrstufe, Fahrtrichtung)."""
    if state["power"] is False:        # Gleisspannung aus: es fährt ohnehin nichts
        return []
    stopped = []
    for key, l in list(state["locos"].items()):
        prev = l.get("speed", 0)
        if prev > 0:
            lid = int(key)
            send(CMD_SPEED, uid_bytes(lid) + (0).to_bytes(2, "big"))
            l["speed"] = 0
            stopped.append((lid, prev, l.get("dir")))
    return stopped


def on_barrier(pin):
    """Wird von gpiozero in einem eigenen Thread aufgerufen."""
    try:
        ig = ignore.get(pin)
        if ig and time.time() - ig["t"] > IGNORE_MAX:
            ignore.pop(pin, None)      # Sperre abgelaufen
            ig = None
        if ig:
            if ig["mode"] == "cycle":
                ig["mode"] = "release"  # Lok fährt gerade zurück durch die Schranke
            log.append(f"LICHTSCHRANKE GPIO{pin}: ignoriert (Lok verlässt die Schranke)")
            return
        barrier["count"] += 1
        barrier["last"] = time.time()
        stopped = stop_moving_locos()
        if not stopped:
            log.append(f"LICHTSCHRANKE GPIO{pin}: ausgelöst, keine fahrende Lok")
            return
        for lid, prev, cur_dir in stopped:
            log.append(f"LICHTSCHRANKE GPIO{pin}: Stopp für {lok_name(lid)}")
            if shuttle["enabled"]:
                schedule_restart(lid, prev, cur_dir, pin)
    except Exception as e:
        log.append(f"ERR Lichtschranke: {e}")


def on_barrier_release(pin):
    """Schranke wieder frei: nach der Rückfahrt der Lok wird sie wieder scharf."""
    ig = ignore.get(pin)
    if ig and ig["mode"] == "release":
        ignore.pop(pin, None)
        log.append(f"LICHTSCHRANKE GPIO{pin}: wieder scharf")


def _callback(fn, pin):
    """Callback ohne Parameter (gpiozero würde sonst das Button-Objekt übergeben)."""
    def cb():
        fn(pin)
    return cb


def setup_barriers():
    if Button is None:
        log.append("Lichtschranken deaktiviert: gpiozero nicht installiert")
        return
    for pin in BARRIER_PINS:
        try:
            # pull_up=True  -> Auslösung bei LOW  (aktiv-low-Modul, typisch)
            # pull_up=False -> Auslösung bei HIGH
            btn = Button(pin, pull_up=(BARRIER_ACTIVE != "high"), bounce_time=BARRIER_DEBOUNCE)
            btn.when_pressed = _callback(on_barrier, pin)          # nur bei Flanke zur Auslösung
            btn.when_released = _callback(on_barrier_release, pin)
            barrier_buttons[pin] = btn
            barrier["available"] = True
            log.append(f"Lichtschranke aktiv: GPIO{pin}, Auslösung bei {BARRIER_ACTIVE.upper()}")
        except Exception as e:
            log.append(f"Lichtschranke GPIO{pin} Fehler: {e}")


setup_barriers()                      # Buttons in barrier_buttons halten, sonst werden die Pins freigegeben


# ---------- Web-API ----------
@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/state")
def api_state():
    return jsonify(power=state["power"], locos=state["locos"],
                   seen=seen, barrier=barrier, now=time.time(), log=list(log)[-25:],
                   shuttle=dict(shuttle, waiting=list(pending)))


@app.route("/api/loks", methods=["GET"])
def api_loks_get():
    with loks_lock:
        return jsonify(read_loks())


@app.route("/api/loks", methods=["PUT"])
def api_loks_put():
    try:
        data = clean_loks(request.get_json(force=True))
    except (ValueError, TypeError):
        return jsonify(ok=False, msg="Ungültige Daten"), 400
    with loks_lock:
        write_loks(data)
    return jsonify(ok=True, count=len(data))


@app.route("/api/shuttle", methods=["POST"])
def api_shuttle():
    j = request.get_json(force=True)
    shuttle["enabled"] = bool(j.get("enabled"))
    if "wait" in j:
        try:
            shuttle["wait"] = max(1.0, min(600.0, float(j["wait"])))
        except (TypeError, ValueError):
            return jsonify(ok=False, msg="Ungültige Wartezeit"), 400
    if not shuttle["enabled"]:
        cancel_restart()
        ignore.clear()
    log.append(f"Pendelbetrieb {'an' if shuttle['enabled'] else 'aus'} (Wartezeit {shuttle['wait']:g} s)")
    return jsonify(ok=True, **shuttle)


@app.route("/api/system", methods=["POST"])
def api_system():
    cmd = request.json["cmd"]
    sub = {"go": SYS_GO, "stop": SYS_STOP, "halt": SYS_HALT}[cmd]
    send(CMD_SYSTEM, uid_bytes(0) + bytes([sub]))      # UID 0 = Broadcast
    if cmd in ("halt", "stop"):
        cancel_restart()
    if cmd == "halt":
        # Alle Loks stehen nach HALT: gemerkte Geschwindigkeiten auf 0
        for l in state["locos"].values():
            l["speed"] = 0
    elif cmd == "stop":
        state["power"] = False
    elif cmd == "go":
        state["power"] = True
    return jsonify(ok=True)


@app.route("/api/loco", methods=["POST"])
def api_loco():
    j = request.json
    lid = loc_id(j["proto"], j["addr"])
    a = j["action"]
    if a == "speed":
        v = max(0, min(1000, int(j["value"])))
        send(CMD_SPEED, uid_bytes(lid) + v.to_bytes(2, "big"))
        state["locos"].setdefault(str(lid), {})["speed"] = v
        cancel_restart(lid)            # manuelle Bedienung hat Vorrang
    elif a == "dir":
        d = 1 if j["value"] == "fwd" else 2
        send(CMD_DIR, uid_bytes(lid) + bytes([d]))
        state["locos"].setdefault(str(lid), {})["dir"] = d
        cancel_restart(lid)
    elif a == "func":
        send(CMD_FUNC, uid_bytes(lid) + bytes([int(j["nr"]), 1 if j["value"] else 0]))
    elif a == "nothalt":
        cancel_restart(lid)
        send(CMD_SYSTEM, uid_bytes(lid) + bytes([SYS_NOTHALT]))
        # Danach Fahrstufe 0 senden, damit Regler und Gleisbox konsistent sind
        send(CMD_SPEED, uid_bytes(lid) + (0).to_bytes(2, "big"))
        state["locos"].setdefault(str(lid), {})["speed"] = 0
    else:
        return jsonify(ok=False), 400
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, threaded=True)
