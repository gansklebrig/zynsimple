#!/usr/bin/env python3
"""Update mit Rückfall – echte Installations-Probe ohne Zynthian (install.sh in einen Testordner, eigenes venv):

  1. Version A installieren (keine Prüfung: es gibt noch keine vorige Fassung)
  2. kaputte Version B (Syntaxfehler in zynsimple/__init__.py) drüber: Prüfung wird scharf; eine Attrappe der
     Zynthian-Oberfläche startet trotzdem und der Boot-Haken hält den Fehler fest → „pruefen“ geht auf A zurück,
     Bericht im Diagnose-Ordner, B gesperrt, Meldung für die Oberfläche
  3. Fehler schon in der .pth-Zeile (zynsimple_boot.py kaputt): Python startet trotzdem, Fehler festgehalten
  4. gesunde Version C: Herzschlag + Zentrale → bleibt
  5. Version D ohne Herzschlag nach 3 min → zurück auf C
  6. Entscheidungen ohne Installation: Absturz-Kreislauf → zurück; Programmwechsel → kein Absturz; anderes Programm
     vorne → warten; „Zurück zu …“ (ältere Version) wird nicht geprüft; Updater bietet gesperrte Version nicht an
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="rueckfall-test-")
DEST = os.path.join(T, "zynthian-my-data", "zynsimple")
DIAG = os.path.join(T, "diag")
os.makedirs(DEST)
fehler = 0


def pruef(text, ok, mehr=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not mehr else f"   [{mehr}]"))
    fehler += 0 if ok else 1


subprocess.run([sys.executable, "-m", "venv", "--without-pip", os.path.join(T, "venv")], check=True)
PY = os.path.join(T, "venv", "bin", "python3")
ENV = dict(os.environ, ZS_DIR=DEST, PYTHON=PY, ZS_NO_RESTART="1", ZS_OHNE_SYSTEM="1", ZS_RF_OHNE_SYSTEM="1",
           ZS_DIAG_ORDNER=DIAG, ZS_HERZSCHLAG=os.path.join(T, "herz"), ZS_RF_ZENTRALE="", ZS_AUFTRITT=os.path.join(T, "auftritt"))
for k in ("PYTHONPATH",):
    ENV.pop(k, None)


def fassung(version, kaputt=None):
    """Den Repo-Stand als Quelle mit eigener Versionsnummer (ohne .git, tests)."""
    src = os.path.join(T, f"quelle-{version}")
    os.makedirs(src)
    for n in ("zynsimple", "dj"):
        shutil.copytree(os.path.join(HIER, n), os.path.join(src, n), ignore=shutil.ignore_patterns("__pycache__"))
    for n in ("zynsimple_boot.py", "install.sh", "uninstall.sh", "ANLEITUNG.md"):
        shutil.copy(os.path.join(HIER, n), src)
    with open(os.path.join(src, "VERSION"), "w") as f:
        f.write(version + "\n")
    if kaputt == "import":
        with open(os.path.join(src, "zynsimple", "__init__.py"), "a") as f:
            f.write("\ndef kaputt(:\n")
    return src


def installieren(version, kaputt=None):
    r = subprocess.run(["bash", os.path.join(fassung(version, kaputt), "install.sh")], env=ENV, capture_output=True,
                       text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def lesen(name, vorgabe=None):
    try:
        with open(os.path.join(DEST, name), encoding="utf-8") as f:
            return json.load(f) if name.endswith(".json") else f.read().strip()
    except (OSError, ValueError):
        return vorgabe


def rf_cli(*args):
    r = subprocess.run([PY, os.path.join(DEST, "dj", "update_rueckfall.py")] + list(args), env=ENV, capture_output=True,
                       text=True, timeout=300, cwd=T)
    return r.stdout.strip()


# Attrappe der Zynthian-Oberfläche: das Modul, in das sich der Boot-Haken einhängt
ATTRAPPE = os.path.join(T, "attrappe")
os.makedirs(os.path.join(ATTRAPPE, "zyngui"))
open(os.path.join(ATTRAPPE, "zyngui", "__init__.py"), "w").close()
with open(os.path.join(ATTRAPPE, "zyngui", "zynthian_gui.py"), "w") as f:
    f.write("class zynthian_gui:\n    def create_screens(self):\n        return 'zynthian'\n"
            "    def show_screen(self, screen=None, hmode=None):\n        return screen\n")


def oberflaeche():
    """Startet die Attrappe (wie zynthian_main.py): läuft sie durch, startet die Zynthian-Oberfläche trotzdem."""
    r = subprocess.run([PY, "-c", "import zyngui.zynthian_gui as g; print('OBERFLAECHE', g.zynthian_gui().create_screens()); "
                        "import sys; print('ZYNSIMPLE', getattr(sys.modules.get('zynsimple'), 'VERSION', '-'))"],
                       env=dict(ENV, PYTHONPATH=ATTRAPPE), capture_output=True, text=True, timeout=60, cwd=T)
    return "OBERFLAECHE zynthian" in r.stdout, r.stdout + r.stderr


# ---- 1. Version A
rc, aus = installieren("8.100")
pruef("A installiert (Fertig!)", rc == 0 and "Fertig! Version 8.100 ist installiert." in aus, aus[-600:])
pruef("A: keine Prüfung (es gibt noch keine vorige Fassung)", lesen("update-probe.json") is None)
pth = [os.path.join(dp, n) for dp, _, fs in os.walk(os.path.join(T, "venv")) for n in fs if n == "zynsimple.pth"]
pruef(".pth liegt im venv", len(pth) == 1)

# ---- 2. kaputte Version B
rc, aus = installieren("8.101", kaputt="import")
probe = lesen("update-probe.json")
pruef("B installiert, Prüfung scharf (neu 8.101, alt 8.100, Installation fertig)",
      rc == 0 and probe and probe["neu"] == "8.101" and probe["alt"] == "8.100" and probe["fertig"], aus[-600:])
ok, aus = oberflaeche()
bf = lesen("boot-fehler.json")
pruef("Import-Fehler: Zynthian-Oberfläche startet trotzdem", ok, aus[-400:])
pruef("Import-Fehler: festgehalten in boot-fehler.json", bf and bf["wo"] == "start" and "SyntaxError" in bf["fehler"])
r = (rf_cli("pruefen").splitlines() or [""])[-1]
pruef("Prüfung erkennt den Boot-Fehler → Rückfall", r.startswith("rueckfall:") and "lädt nicht" in r, r)
pruef("zurück auf A (VERSION 8.100)", lesen("VERSION") == "8.100")
e = lesen("update-rueckfall.json", {})
pruef("Meldung: „Update auf 8.101 ging schief – zurück auf 8.100, Bericht gespeichert“",
      e.get("ok") and e.get("text") == "Update auf 8.101 ging schief – zurück auf 8.100, Bericht gespeichert" and not e.get("gezeigt"), e)
berichte = [n for n in os.listdir(DIAG) if n.startswith("update-rueckfall-")] if os.path.isdir(DIAG) else []
inhalt = open(os.path.join(DIAG, berichte[0]), encoding="utf-8").read() if berichte else ""
pruef("Bericht mit Grund und Protokoll im Diagnose-Ordner", len(berichte) == 1 and "Grund: ZynSimple lädt nicht" in inhalt
      and "SyntaxError" in inhalt and "--- Ergebnis ---" in inhalt)
pruef("8.101 gesperrt (nicht nochmal automatisch)", "8.101" in lesen("update-gesperrt.json", {}).get("versionen", []))
pruef("Prüfung beendet, keine Sperrdatei, keine Reste", lesen("update-probe.json") is None and not os.path.exists(os.path.join(DEST, ".rueckfall-laeuft"))
      and not os.path.exists(os.path.join(T, "zynthian-my-data", ".zynsimple-rueckfall")))
pruef("ältere Oberflächen zeigen es über .update_fertig", "8.101 ging schief" in (lesen(".update_fertig") or ""))
pruef("die zurückgeholte Fassung macht keine neue Prüfung scharf", lesen("update-probe.json") is None)
ok, aus = oberflaeche()
pruef("nach dem Rückfall lädt ZynSimple wieder (kein Import-Fehler)", ok and "ZYNSIMPLE 8.100" in aus, aus[-300:])

# ---- 3. Fehler schon in der .pth-Zeile
boot = os.path.join(DEST, "zynsimple_boot.py")
heil = open(boot, encoding="utf-8").read()
os.remove(os.path.join(DEST, "boot-fehler.json")) if os.path.exists(os.path.join(DEST, "boot-fehler.json")) else None
with open(boot, "w") as f:
    f.write("def kaputt(:\n")
shutil.rmtree(os.path.join(DEST, "__pycache__"), ignore_errors=True)
r = subprocess.run([PY, "-c", "print('LAEUFT')"], env=ENV, capture_output=True, text=True, timeout=30, cwd=T)
bf = lesen("boot-fehler.json")
pruef(".pth: Python (und damit die Oberfläche) startet trotzdem", "LAEUFT" in r.stdout, r.stderr[-300:])
pruef(".pth: Fehler festgehalten (wo=pth)", bf and bf["wo"] == "pth" and "SyntaxError" in bf["fehler"])
with open(boot, "w") as f:
    f.write(heil)
os.remove(os.path.join(DEST, "boot-fehler.json"))

# ---- Modul zum Prüfen ohne Installation (Uhr und Messungen von außen)
os.environ.update(ZS_DIR=DEST, ZS_DIAG_ORDNER=DIAG, ZS_HERZSCHLAG=ENV["ZS_HERZSCHLAG"], ZS_RF_ZENTRALE="", ZS_RF_OHNE_SYSTEM="1")


def modul():
    spec = importlib.util.spec_from_file_location("rf_test", os.path.join(DEST, "dj", "update_rueckfall.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def herz(t, version, pid=4242):
    with open(ENV["ZS_HERZSCHLAG"], "w") as f:
        f.write(f"{t:.0f} {pid} {version}\n")


# ---- 4. gesunde Version C bleibt
rc, aus = installieren("8.102")
probe = lesen("update-probe.json")
pruef("C installiert, Prüfung scharf (alt = 8.100)", rc == 0 and probe and probe["alt"] == "8.100", aus[-400:])
rf = modul()
t0 = float(probe["fertig"])
herz(t0 + 20, "8.102")
r1 = rf.pruefen(jetzt=t0 + 20)
herz(t0 + 95, "8.102")
r2 = rf.pruefen(jetzt=t0 + 95)
pruef("C: Herzschlag + Zentrale → gesund, bleibt", r1 == "wartet" and r2 == "gesund" and lesen("VERSION") == "8.102", (r1, r2))
pruef("C: Prüfung beendet", lesen("update-probe.json") is None)

# ---- 5. Version D ohne Herzschlag → zurück auf C
rc, aus = installieren("8.103")
probe = lesen("update-probe.json")
rf = modul()
t0 = float(probe["fertig"])
herz(t0 + 10, "8.102")                                      # nur die alte Oberfläche hat noch geschlagen
r1 = rf.pruefen(jetzt=t0 + 120)
r2 = rf.pruefen(jetzt=t0 + 200)
pruef("D: nach 2 min noch Geduld, nach über 3 min ohne Herzschlag → zurück", r1 == "wartet" and r2.startswith("rueckfall:")
      and "kein Herzschlag" in r2, (r1, r2))
pruef("D: zurück auf 8.102", lesen("VERSION") == "8.102")

# ---- 6. Entscheidungen ohne Installation
rf = modul()
rufe = []
rf.rueckfall_starten = lambda grund: rufe.append(grund)


def neue_probe(t0):
    rf._schreiben(rf.PROBE, {"neu": "9.0", "alt": "8.102", "start": t0 - 30, "fertig": t0, "n0": None,
                             "pid_vorher": 100, "herz_erst": None, "pruefungen": 0})


t0 = time.time()
neue_probe(t0)
pids = iter([100, 200, 300, 400])
rf.dienst = lambda name="zynthian": {"aktiv": True, "zustand": "active", "pid": next(pids), "neustarts": 0}
rf.anderes_programm = lambda: ""
erg = [rf.pruefen(jetzt=t0 + 10 * i) for i in range(1, 5)]
pruef("Absturz-Kreislauf (2 neue Oberflächen ohne Wechsel) → zurück", erg[-1].startswith("rueckfall:") and rufe
      and "Absturz" in rufe[0], erg)
rufe.clear()
neue_probe(t0)
pids = iter([100, 200, 300, 300, 400, 400])
vorne = iter(["", "", "zynsimple-dj", "", "zynsimple-dj", ""])
rf.anderes_programm = lambda: next(vorne)
erg = [rf.pruefen(jetzt=t0 + 10 * i) for i in range(1, 7)]
pruef("Programmwechsel (DJ-Pult und zurück) gilt nicht als Absturz", not rufe and all(e == "wartet" for e in erg), erg)
rufe.clear()
neue_probe(t0)
rf.dienst = lambda name="zynthian": {"aktiv": False, "zustand": "inactive", "pid": 0, "neustarts": 0}
rf.anderes_programm = lambda: "zynsimple-dj"
pruef("anderes Programm vorne → warten statt zurück", rf.pruefen(jetzt=t0 + 400) == "wartet" and not rufe)
pruef("… nach 30 min ohne Urteil aufgeben, nichts ändern", rf.pruefen(jetzt=t0 + 31 * 60) == "aufgegeben" and not rufe
      and lesen("update-probe.json") is None)
neue_probe(t0)
rf.dienst = lambda name="zynthian": {"aktiv": True, "zustand": "active", "pid": 500, "neustarts": 3}
rf.anderes_programm = lambda: ""
rf.pruefen(jetzt=t0 + 10)
rf.dienst = lambda name="zynthian": {"aktiv": True, "zustand": "active", "pid": 500, "neustarts": 5}
pruef("systemd zählt 2 Neustarts (Restart=) → zurück", rf.pruefen(jetzt=t0 + 20).startswith("rueckfall:") and rufe)
rufe.clear()
neue_probe(t0)
rf.dienst = lambda name="zynthian": {"aktiv": True, "zustand": "active", "pid": 500, "neustarts": 0}
herz(t0 + 10, "9.0")
rf.zentrale_antwortet = lambda: False
pruef("Zentrale antwortet nicht: erst Geduld", rf.pruefen(jetzt=t0 + 10) == "wartet")
herz(t0 + 190, "9.0")
r = rf.pruefen(jetzt=t0 + 190)
pruef("… Zentrale antwortet 3 min nicht, ihr Dienst läuft aber (z. B. WLAN weg) → KEIN Rückfall", r in ("wartet", "gesund")
      and not rufe, r)
rf._loeschen(rf.PROBE)
neue_probe(t0)
rf.dienst = lambda name="zynthian": ({"aktiv": False, "zustand": "failed", "pid": 0, "neustarts": 0} if name == "zynsimple-zentrale"
                                     else {"aktiv": True, "zustand": "active", "pid": 500, "neustarts": 0})
herz(t0 + 10, "9.0")
rf.pruefen(jetzt=t0 + 10)
herz(t0 + 190, "9.0")
r = rf.pruefen(jetzt=t0 + 190)
pruef("… Dienst der Zentrale nachweislich gescheitert (systemd „failed“) → zurück", r.startswith("rueckfall:") and "Zentrale" in r, r)
rf._loeschen(rf.PROBE)
_rf2 = modul()
pruef("Zentrale wird nur über localhost gefragt", _rf2.urllib.parse.urlparse(_rf2.ZENTRALE).hostname in ("127.0.0.1", "localhost", "", None))
pruef("„Zurück zu …“ (ältere Version) wird nicht geprüft", "nicht neuer" in rf.scharf("8.100", "8.102")
      and lesen("update-probe.json") is None)

# Updater (Mischpult): gesperrte Version wird nicht angeboten, eine neuere schon
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
from zynsimple import updater   # noqa: E402
sys.modules.pop("zs_update_rueckfall", None)
pruef("Updater: 8.101 gilt als gesperrt", updater.gesperrt("8.101") and not updater.gesperrt("8.104"))


class Antwort:
    def __init__(self, text):
        self.text = text

    def read(self, n=-1):
        return self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


updater.urllib.request.urlopen = lambda *a, **k: Antwort("8.101")
import zynsimple   # noqa: E402
zynsimple.VERSION = "8.100"
st = updater.check({})
pruef("Updater: gesperrte 8.101 wird nicht angeboten (mit Hinweis)", not st["available"] and st["gesperrt"] == "8.101", st)
updater.urllib.request.urlopen = lambda *a, **k: Antwort("8.104")
st = updater.check({})
pruef("Updater: die nächste Version (8.104) schon", st["available"] and not st["gesperrt"], st)

shutil.rmtree(T, ignore_errors=True)
print("Rückfall-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
