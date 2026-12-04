#!/usr/bin/env python3
"""ZynSimple-Update kommt immer an – auch nach einer zurückgespielten alten Sicherung:

  1. Kanal: Mischpult und Zentrale nehmen dieselbe Stelle (dj/update_kanal.py); ein alter update_branch („claude/alt“)
     oder ein fremdes update_repo lenken das Update nicht mehr um (Hinweis im Protokoll)
  2. Sicherung mit update_branch="claude/alt", update_check=false, update_repo alt zurückspielen → Nutzer-Einstellungen
     kommen zurück, die Update-Einträge bleiben wie sie waren → Update geht auf „stabil“
  3. Selbstheilung beim Start stellt veraltete Update-Einträge richtig (protokolliert)
  4. Die Zentrale aktualisiert ZynSimple selbst: laden, prüfen, install.sh losgelöst, Fortschritt; jeder Abbruch mit Grund
     in der Zentrale und in update.log (kein stilles Nichts); ältere Version wird nicht eingespielt
  5. install.sh scheitert nicht, wenn /run nicht beschreibbar ist (Merker „Installation läuft“)
Schreibt nie unter /zynthian oder /run."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="update-weg-")
MEIN = os.path.join(T, "mein")
ZS = os.path.join(MEIN, "zynsimple")
os.makedirs(ZS)
os.makedirs(os.path.join(T, "run"))
os.environ.update(ZS_MEIN=MEIN, ZS_RUN=os.path.join(T, "run"), ZS_AUFTRITT=os.path.join(T, "auftritt"),
                  ZS_STEMS_LISTE=os.path.join(T, "stems.json"), ZS_UPDATE_PROTOKOLL=os.path.join(ZS, "update.log"),
                  ZS_UPDATE_INSTALL_LOG=os.path.join(ZS, "update-install.log"), ZS_DIAG_ORDNER=os.path.join(T, "diag"),
                  ZS_SH_RUN=os.path.join(T, "run"), ZS_SH_TMP=os.path.join(T, "tmp"), ZS_SICHERUNGEN=os.path.join(T, "sich"),
                  ZS_SH_MIXXX_LAEUFT="0", ZS_DT_DATEN=os.path.join(T, "dt"), ZS_KOMBIS=os.path.join(T, "kombis.json"))
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
fehler = 0


def pruef(text, ok, mehr=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not mehr else f"   [{mehr}]"))
    fehler += 0 if ok else 1


def laden(name, pfad):
    spec = importlib.util.spec_from_file_location(name, pfad)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


import update_kanal as uk  # noqa: E402
from zynsimple import updater  # noqa: E402

# ---- 1. Kanal
ALT = {"update_branch": "claude/alt", "update_check": False, "update_repo": "jemand/altes-ding", "update_kanal": "stabil"}
r, z, h = uk.repo_zweig(ALT)
pruef("alter update_branch und fremdes Repo → gansklebrig/zynsimple, Zweig stabil, mit Hinweisen",
      (r, z) == ("gansklebrig/zynsimple", "stabil") and len(h) == 2, (r, z, h))
pruef("Kanal Test → main, Vorgabe → stabil", uk.repo_zweig({"update_kanal": "test"})[1] == "main" and uk.repo_zweig({})[1] == "stabil"
      and uk.repo_zweig({"update_branch": "main"})[1] == "stabil")
pruef("alter update_branch „stabil“ überstimmt den Kanal „Test“ nicht (der Kanal entscheidet)",
      uk.repo_zweig({"update_kanal": "test", "update_branch": "stabil"})[1] == "main"
      and uk.repo_zweig({"update_kanal": "stabil", "update_branch": "main"})[1] == "stabil"
      and uk.repo_zweig({"update_kanal": "test", "update_branch": "main"})[2] == [])
for _wert in ("stabil", "main", "claude/alt"):
    _p = os.path.join(T, f"altlast-{_wert.replace('/', '-')}.json")
    with open(_p, "w") as f:
        json.dump({"update_kanal": "test", "update_branch": _wert, "led_hell": 5}, f)
    _h = uk.aufraeumen(_p)
    _d = json.load(open(_p, encoding="utf-8"))
    pruef(f"aufraeumen(): Altlast update_branch „{_wert}“ entfernt, Kanal Test und Rest bleiben",
          _h and "update_branch" not in _d and _d.get("update_kanal") == "test" and _d.get("led_hell") == 5, _d)
pruef("aufraeumen(): nichts zu tun → keine Änderung", uk.aufraeumen(_p) == [])
pruef("ein Fork in gültiger Form bleibt erlaubt", uk.repo_zweig({"update_repo": "freund/zynsimple"})[0] == "freund/zynsimple")
pruef("Mischpult-Updater nimmt dieselbe Stelle", updater._repo(ALT) == ("gansklebrig/zynsimple", "stabil"))
log = open(os.path.join(ZS, "update.log"), encoding="utf-8").read()
pruef("… und schreibt den Hinweis ins update.log", "claude/alt" in log and "ignoriert" in log, log[-300:])

# ---- 2. Sicherung zurückspielen
import zentrale_extra as ze  # noqa: E402
zs_json = os.path.join(ZS, "zynsimple.json")
with open(zs_json, "w") as f:
    json.dump({"update_branch": "main", "update_check": True, "update_kanal": "stabil", "web_port": 8090, "led_hell": 30}, f)
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as zf:
    zf.writestr("zynsimple/zynsimple.json", json.dumps(dict(ALT, web_port=8090, led_hell=80)))
ze._aktiv = lambda d: False
ze.sicherung_bauen = lambda ziel=None: open(ziel, "wb").close() if ziel else b""
ze._aufraeumen = lambda *a: None
os.makedirs(os.path.join(T, "sich"), exist_ok=True)
ze.SICHERUNGEN = os.path.join(T, "sich")
txt = ze.zurueckspielen(zip_bytes=b.getvalue())
for _ in range(100):
    if not ze._zurueck["laeuft"]:
        break
    time.sleep(0.05)
d = json.load(open(zs_json, encoding="utf-8"))
pruef("Sicherung zurückgespielt: Nutzer-Einstellung (led_hell) kommt zurück", d.get("led_hell") == 80, d)
pruef("… Update-Einträge bleiben wie vorher (Zweig, Updates suchen an, kein fremdes Repo)",
      "update_branch" not in d and d.get("update_check") is True and "update_repo" not in d, d)
pruef("… und die Anzeige sagt, was behalten wurde", "Update-/interne Einstellungen blieben" in ze._zurueck.get("text", ""),
      ze._zurueck)
pruef("Update geht danach auf stabil", updater._repo(d) == ("gansklebrig/zynsimple", "stabil"))
pruef("Auftritts-Modus gehört nie in eine Sicherung", not any(p.endswith("auftritt-modus") for p in ze._sicherungs_liste()))

# ---- 3. Selbstheilung beim Start
with open(zs_json, "w") as f:
    json.dump(dict(ALT, led_hell=80), f)
sh = laden("sh_t", os.path.join(HIER, "dj", "selbstheilung.py"))
sh._ende[0] = time.monotonic() + 10
sh.DATEN = ZS
sh.pruefe_update_eintraege()
d = json.load(open(zs_json, encoding="utf-8"))
pruef("Selbstheilung: veralteter Zweig/fremdes Repo in zynsimple.json richtiggestellt (Rest bleibt)",
      "update_branch" not in d and d.get("update_repo") == "gansklebrig/zynsimple" and d.get("led_hell") == 80
      and any("Update-Einstellungen" in x for x in sh._ergebnis["repariert"]), d)

# ---- 4. Zentrale aktualisiert selbst
import zentrale as zen  # noqa: E402
zen.ZS_PROTOKOLL = os.path.join(ZS, "update.log")
zen.ZS_INSTALL_LOG = os.path.join(ZS, "update-install.log")
zen.ZS_DIR = ZS
zen.ZS_JSON = zs_json
zen.version = lambda: "9.0"
zen.time.sleep = lambda s: None if s < 5 else None
open(zen.ZS_INSTALL_LOG, "w").close()


def zip_bauen(version):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as zf:
        zf.writestr("zynsimple-stabil/VERSION", version + "\n")
        zf.writestr("zynsimple-stabil/install.sh", "echo\n")
        zf.writestr("zynsimple-stabil/zynsimple/__init__.py", "")
    return b.getvalue()


geladen, gestartet = [], []


def laden_ok(version):
    def f(url, ziel):
        geladen.append(url)
        open(ziel, "wb").write(zip_bauen(version))
    return f


def starten(src, tmp):
    gestartet.append(src)
    with open(zen.ZS_INSTALL_LOG, "w") as f:
        f.write("SCHRITT 1/6 a\nSCHRITT 5/6 Selbsttest\nFertig! Version 9.1 ist installiert.\n")


zen.merker.installation_laeuft = lambda jetzt=None: False
zen.zynsimple_selbst_update(laden=laden_ok("9.1"), starten=starten)
pruef("Zentrale lädt von stabil (trotz altem Eintrag), prüft und startet install.sh selbst",
      geladen and geladen[0].endswith("/gansklebrig/zynsimple/zip/refs/heads/stabil") and len(gestartet) == 1
      and not zen._app_lauf.get("zynsimple/fehler"), (geladen, zen._app_lauf))
log = open(zen.ZS_PROTOKOLL, encoding="utf-8").read()
pruef("update.log: Start mit Kanal, „geladen und geprüft“, „installiert“",
      "Zweig stabil" in log and "geladen und geprüft" in log and "Version 9.1 installiert" in log, log[-500:])
geladen.clear()
gestartet.clear()
zen.zynsimple_selbst_update(laden=laden_ok("8.3"), starten=starten)
pruef("ältere Version in der ZIP → nicht installiert, Grund in der Zentrale", not gestartet
      and "älter" in zen._app_lauf.get("zynsimple/fehler", ""), zen._app_lauf)


def laden_kaputt(url, ziel):
    raise OSError("Netz weg")


zen.zynsimple_selbst_update(laden=laden_kaputt, starten=starten)
f_ = zen._app_lauf.get("zynsimple/fehler", "")
pruef("kein Internet → kein stilles Nichts: Grund mit Kanal in der Zentrale und im update.log",
      "Download ging nicht" in f_ and "Zweig stabil" in f_ and "Netz weg" in open(zen.ZS_PROTOKOLL, encoding="utf-8").read(), f_)
stand = zen._apps_stand({"zynsimple": {"installiert": "9.0"}, "barden": {}, "apps": {}})
pruef("Zentrale zeigt den Fehler beim ZynSimple-Eintrag", "Download ging nicht" in stand["zynsimple"].get("fehler", ""))
open(os.environ["ZS_AUFTRITT"], "w").close()
zen.zynsimple_selbst_update(laden=laden_ok("9.1"), starten=starten)
pruef("Auftritts-Modus an → Grund angezeigt statt still", "Auftritts-Modus" in zen._app_lauf.get("zynsimple/fehler", ""))
os.remove(os.environ["ZS_AUFTRITT"])


def starten_scheitert(src, tmp):
    with open(zen.ZS_INSTALL_LOG, "w") as f:
        f.write("SCHRITT 1/6 a\nFehler: kein Platz\n")


zen.zynsimple_selbst_update(laden=laden_ok("9.1"), starten=starten_scheitert)
pruef("install.sh endet ohne „Fertig!“ → Grund in der Zentrale", "kein Platz" in zen._app_lauf.get("zynsimple/fehler", ""),
      zen._app_lauf)
pruef("nach jedem Versuch läuft nichts mehr (Knopf wieder frei)", not zen._app_lauf.get("zynsimple"))

# ---- 5. install.sh ohne beschreibbares /run
subprocess.run([sys.executable, "-m", "venv", "--without-pip", os.path.join(T, "venv")], check=True)
env = dict(os.environ, ZS_DIR=os.path.join(T, "ziel"), PYTHON=os.path.join(T, "venv", "bin", "python3"), ZS_NO_RESTART="1",
           ZS_OHNE_SYSTEM="1", ZS_INST_MERKER=os.path.join(T, "gibt-es-nicht", "merker"))
env.pop("PYTHONPATH", None)
r = subprocess.run(["bash", os.path.join(HIER, "install.sh")], env=env, capture_output=True, text=True, timeout=300)
pruef("install.sh: Merker nicht schreibbar → läuft trotzdem durch (früher brach set -e ab)",
      r.returncode == 0 and "Fertig! Version" in r.stdout, r.stdout[-300:] + r.stderr[-300:])

import shutil  # noqa: E402
shutil.rmtree(T, ignore_errors=True)
print("Update-Weg-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
