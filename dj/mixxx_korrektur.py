#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – Mixxx 2.6 mit unseren Korrekturen aktuell halten (ohne auf eine ältere Mixxx-Version zurückzugehen).

Die GitHub-Action „Mixxx 2.6 bauen“ spielt dj/mixxx/korrekturen/*.patch ein und schreibt „korrektur=N“ in stand.txt.
Hier wird verglichen:
  soll         = dj/mixxx/korrekturen/STAND (kommt mit jedem ZynSimple-Update)
  installiert  = korrektur= in /opt/mixxx-2.6/stand.txt (fehlt bei Paketen vor 6.92 → 0)
  online       = korrektur= im stand.txt des Releases „mixxx-2.6-fertig“

Ist installiert < soll und das Release schon so weit, lädt ein Hintergrund-Faden der Zentrale das neue Paket –
nur wenn nichts spielt, das DJ-Pult nicht offen ist und der Auftritts-Modus aus ist. Bis dahin stellt
dj-einrichten.py das Tempo-Halten (Keylock) auf SoundTouch, weil der Absturz im RubberBand-Weg steckt.

Aufruf von Hand: mixxx_korrektur.py status | jetzt
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
PREFIX = os.environ.get("ZS_M26_PREFIX", "/opt/mixxx-2.6")
SOLL_DATEI = os.path.join(HIER, "mixxx", "korrekturen", "STAND")
URL = os.environ.get("ZS_M26_URL", "https://github.com/gansklebrig/zynsimple/releases/download/mixxx-2.6-fertig")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
SPERRE = os.environ.get("ZS_M26_SPERRE", "/run/zynsimple-mixxx26.lock")
STATUS = os.environ.get("ZS_M26_KORR_STATUS", "/tmp/zynsimple-mixxx-korrektur.json")


def _zahl(text, schluessel="korrektur"):
    for z in (text or "").splitlines():
        if z.startswith(schluessel + "="):
            try:
                return int(z.split("=", 1)[1].strip() or 0)
            except ValueError:
                return 0
    return 0


def soll():
    try:
        with open(SOLL_DATEI, encoding="utf-8") as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def installiert():
    """None = Mixxx 2.6 gar nicht eingebaut"""
    if not os.path.exists(os.path.join(PREFIX, "bin", "mixxx")):
        return None
    try:
        with open(os.path.join(PREFIX, "stand.txt"), encoding="utf-8") as f:
            return _zahl(f.read())
    except OSError:
        return 0


def online():
    try:
        url = f"{URL}/stand.txt" + (f"?t={int(time.time())}" if URL.startswith("http") else "")   # ?t= gegen Zwischenspeicher
        req = urllib.request.Request(url, headers={"User-Agent": "ZynSimple"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return _zahl(r.read(4096).decode("utf-8", "replace"))
    except Exception:
        return None


def noetig():
    i = installiert()
    return i is not None and i < soll()


def _dienst_aktiv(name):
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", name], timeout=5).returncode == 0
    except Exception:
        return False


def _spielt():
    try:
        return time.time() - os.path.getmtime(SPIELT) < 180
    except OSError:
        return False


def darf_jetzt():
    """Grund, warum nicht – oder '' wenn es losgehen darf"""
    if os.path.exists(AUFTRITT):
        return "Auftritts-Modus ist an"
    if _dienst_aktiv("zynsimple-dj"):
        return "DJ-Pult ist offen"
    if _spielt():
        return "es wird gerade gespielt"
    if os.path.exists(SPERRE) and subprocess.run(["flock", "-n", SPERRE, "true"], timeout=5).returncode != 0:
        return "läuft schon"
    return ""


def _status(**kw):
    kw["t"] = int(time.time())
    try:
        with open(STATUS + ".neu", "w", encoding="utf-8") as f:
            json.dump(kw, f, ensure_ascii=False)
        os.replace(STATUS + ".neu", STATUS)
    except OSError:
        pass


def status():
    try:
        with open(STATUS, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.update(soll=soll(), installiert=installiert())
    return d


def einmal():
    """Prüft und lädt bei Bedarf. Rückgabe: kurzer Text für Protokoll/Anzeige."""
    if not noetig():
        _status(stand="aktuell")
        return "aktuell"
    grund = darf_jetzt()
    if grund:
        _status(stand="wartet", grund=grund)
        return "wartet: " + grund
    on = online()
    if on is None:
        _status(stand="wartet", grund="kein Internet")
        return "wartet: kein Internet"
    if on < soll():
        _status(stand="wartet", grund="das neue Paket wird bei GitHub noch gebaut")
        return "wartet: Paket wird noch gebaut"
    _status(stand="laedt")
    rc = subprocess.call(["nice", "-n", "15", "bash", os.path.join(HIER, "mixxx26-holen.sh")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if rc == 0 and not noetig():
        _status(stand="aktuell", neu=True)
        return "eingebaut"
    _status(stand="fehler", grund="Einbau gescheitert – Bericht im Diagnose-Ordner")
    return "fehler"


def faden_starten(erst=300, takt=1800):
    """Für die Zentrale: nach 5 min, dann alle 30 min prüfen. Kostet nichts, solange alles aktuell ist."""
    def lauf():
        time.sleep(erst)
        while True:
            try:
                if noetig():
                    print("Mixxx-Korrektur:", einmal(), flush=True)
            except Exception as e:
                print("Mixxx-Korrektur:", e, flush=True)
            time.sleep(takt)
    t = threading.Thread(target=lauf, daemon=True, name="mixxx-korrektur")
    t.start()
    return t


if __name__ == "__main__":
    was = sys.argv[1] if len(sys.argv) > 1 else "status"
    if was == "jetzt":
        print(einmal())
    else:
        print(json.dumps(status(), ensure_ascii=False))
