#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stem-Werkzeug unvollständig (z. B. „No module named demucs“): Der Dienst darf nicht die ganze Warteschlange als
gescheitert abhaken. Er meldet es mit Einzelheiten, richtet das Werkzeug einmal neu ein und macht danach weiter.
Und „eingerichtet ✓“ gibt es nur, wenn Demucs und PyTorch wirklich in der Umgebung liegen."""
import importlib.util
import json
import os
import stat
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = tempfile.mkdtemp()
VENV = os.path.join(W, "venv")
os.makedirs(os.path.join(VENV, "bin"))
# falsches Python: „geht“, sobald die Datei venv/ok existiert
ECHT = os.path.join(W, "python3.13")
with open(ECHT, "w") as f:
    f.write('#!/bin/sh\ncase "$1" in --version) echo "Python 3.13.5";; -m) echo "pip 25";; '
            '*) [ -e "$(dirname "$0")/../ok" ] || [ -e "%s/ok" ] && exit 0; exit 3;; esac\n' % VENV)
os.chmod(ECHT, os.stat(ECHT).st_mode | stat.S_IEXEC)
os.symlink(ECHT, os.path.join(VENV, "bin", "python"))
BEFEHL = os.path.join(W, "zynsimple-dj")
with open(BEFEHL, "w") as f:
    f.write('#!/bin/sh\necho "$@" >> "%s/aufrufe"\n' % W)
os.chmod(BEFEHL, 0o755)
os.environ.update(ZS_STEMS_VENV=VENV, ZS_STEMS_GEMERKT=os.path.join(W, "gemerkt.json"), ZS_DJ_BEFEHL=BEFEHL,
                  ZS_AUFTRITT=os.path.join(W, "auftritt-modus"), ZS_STEMS_TEST="1", PATH="/nirgends:" + os.environ["PATH"])


def laden(name, pfad):
    spec = importlib.util.spec_from_file_location(name, pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


a = laden("stems_arbeiter", os.path.join(HIER, "dj", "stems-arbeiter.py"))
a.STATUS = os.path.join(W, "status.json")
a.MUSIK = os.path.join(W, "musik")
a.INSTALL_LOG = os.path.join(W, "stems-install.log")
a.shutil.which = lambda _: None          # kein systemd-run im Test: der Befehl wird direkt gestartet
a.time.sleep = lambda _s: None
FEHLER = []


def pruef(name, ok):
    print(("ok   " if ok else "FEHLER ") + name)
    if not ok:
        FEHLER.append(name)


def aufrufe():
    for _ in range(40):          # der Befehl läuft losgelöst – kurz warten, bis er geschrieben hat
        if os.path.exists(os.path.join(W, "aufrufe")):
            break
        __import__("select").select([], [], [], 0.05)
    try:
        return open(os.path.join(W, "aufrufe")).read().split()
    except OSError:
        return []


KAPUTT = RuntimeError("Demucs: /opt/zynsimple-stems/venv/bin/python: No module named demucs")

# --- Erkennen
pruef("Werkzeug unvollständig wird erkannt", not a.werkzeug_ok())
pruef("„No module named demucs“ ist ein Werkzeug-Fehler", a.ist_werkzeug_fehler(KAPUTT))
open(os.path.join(VENV, "ok"), "w").close()
pruef("Werkzeug vollständig wird erkannt", a.werkzeug_ok())
pruef("Fehler an einem einzelnen Titel bleibt ein Titel-Fehler", not a.ist_werkzeug_fehler(RuntimeError("Demucs: Datei ist beschädigt")))
os.remove(os.path.join(VENV, "ok"))

# --- Bericht nennt, was fehlt
os.makedirs(os.path.join(VENV, "lib", "python3.13", "site-packages", "pip"))
with open(a.INSTALL_LOG, "w") as f:
    f.write("PHASE demucs\nPIP ERROR irgendwas\n")
b = a.werkzeug_bericht()
pruef("Bericht: Python, Inhalt der Umgebung und Einrichtungs-Protokoll stehen drin",
      "Python 3.13.5" in b and "nichts vom Werkzeug" in b and "PIP ERROR irgendwas" in b)
a.fehler_melden("Lied.mp3", KAPUTT, werkzeug=True)
d = os.path.join(a.MUSIK, "_Diagnose")
pruef("Bericht landet im Diagnose-Ordner", any("--- Stem-Werkzeug ---" in open(os.path.join(d, x)).read() for x in os.listdir(d)))

# --- Hauptschleife: der Titel wird NICHT als gescheitert abgehakt, das Werkzeug wird neu eingerichtet
a.merken({"/alt/a.mp3|1|2": {"fehler": "Demucs: python: No module named demucs", "t": 1},
          "/alt/b.mp3|1|2": {"fehler": "Demucs: Datei ist beschädigt", "t": 1},
          "/alt/c.mp3|1|2": {"ziel": "/x.stem.mp4", "t": 1}})
titel = os.path.join(W, "Lied.mp3")
open(titel, "w").close()
a.warteschlange = lambda: [titel]
a.einstellung_an = lambda: True
a.dj_laeuft = lambda: False
a.kiste_aufraeumen = lambda _l: None
runden = {"n": 0}


def bauen(_q):
    runden["n"] += 1
    if runden["n"] > 3:
        raise KeyboardInterrupt
    raise KAPUTT


a.stem_bauen = bauen
gezeigt = []
_warten = a.auf_werkzeug_warten


def warten(repariert, **k):
    r = _warten(repariert, **k)
    gezeigt.append(json.load(open(a.STATUS)).get("fehler") or "")
    return r


a.auf_werkzeug_warten = warten
try:
    a.main()
except KeyboardInterrupt:
    pass
e = a.gemerkt()
pruef("Titel bleibt in der Warteschlange (kein „gescheitert“)", not any(k.startswith(titel) for k in e))
pruef("Reparatur wurde genau einmal gestartet", aufrufe() == ["stems-einrichten"])
pruef("Anzeige sagt, was los ist", bool(gezeigt) and "wird von selbst neu eingerichtet" in gezeigt[0])

# --- wieder ganz: früher am Werkzeug Gescheitertes kommt noch einmal dran, echte Titel-Fehler bleiben
open(os.path.join(VENV, "ok"), "w").close()
n = a.werkzeug_fehler_vergessen()
e = a.gemerkt()
pruef("Nach der Reparatur: Werkzeug-Fehler vergessen, Titel-Fehler und Fertiges bleiben",
      n == 1 and "/alt/a.mp3|1|2" not in e and "/alt/b.mp3|1|2" in e and "/alt/c.mp3|1|2" in e)

# --- Auftritts-Modus: keine Reparatur
os.remove(os.path.join(VENV, "ok"))
os.remove(os.path.join(W, "aufrufe"))
open(os.environ["ZS_AUFTRITT"], "w").close()
_warten(False)
__import__("select").select([], [], [], 0.3)
pruef("Auftritts-Modus: es wird nichts geladen", not os.path.exists(os.path.join(W, "aufrufe")))
os.remove(os.environ["ZS_AUFTRITT"])

# --- „eingerichtet ✓“ nur mit Demucs und PyTorch
dj = laden("zs_dj", os.path.join(HIER, "zynsimple", "dj.py"))
pruef("Zentrale: nur „python“ da → nicht eingerichtet", not dj.stems_bereit())
for m in ("demucs", "torch"):
    os.makedirs(os.path.join(VENV, "lib", "python3.12", "site-packages", m))
pruef("Zentrale: Teile für ein ANDERES Python zählen nicht", not dj.stems_bereit())
for m in ("demucs", "torch"):
    os.makedirs(os.path.join(VENV, "lib", "python3.13", "site-packages", m))
pruef("Zentrale: Demucs + PyTorch passend da → eingerichtet", dj.stems_bereit())

# ---- Gesamtfortschritt über alle Titel eines Schwungs ----
a.lauf.update(n=2, ok=2, sek=600.0)                      # zwei Titel fertig, je 5 min
a.schreiben(warteschlange=3, aktuell="drei.mp3", prozent=50.0, eta_s=150)
st = a.status
pruef("Gesamt: 2 fertig + halber dritter von 5 = 50 %", st["lauf_prozent"] == 50.0 and st["lauf_nr"] == 3 and st["lauf_von"] == 5)
pruef("Gesamt: Restzeit = laufender Rest + Schnitt × übrige", st["lauf_rest_s"] == 150 + 2 * 300)
a.lauf.update(n=0, ok=0, sek=0.0)
a.schreiben(warteschlange=4, aktuell="", prozent=0.0, eta_s=None)
pruef("Gesamt: neuer Schwung beginnt bei 0 %, ohne Schätzung", a.status["lauf_prozent"] == 0 and a.status["lauf_rest_s"] is None)

print("Stem-Werkzeug-Test: alles in Ordnung" if not FEHLER else f"{len(FEHLER)} FEHLER")
sys.exit(1 if FEHLER else 0)
