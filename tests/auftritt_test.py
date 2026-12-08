#!/usr/bin/env python3
"""Prüft den Auftritts-Modus: Schalter (Datei, atomar, nie blockierend), Hintergrund-Arbeiter ruhen, Updates gesperrt,
Durchsetzen über die Wache (dj/auftritt_dienst.py), Zentrale (/api/auftritt, kein Dauertest, keine Update-Suche),
Diagnose-Upload aufgeschoben, Check liefert Werte."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
import time
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.environ["ZS_AUFTRITT"] = os.path.join(tmp, "auftritt-modus")
os.environ["ZS_SPIELT"] = os.path.join(tmp, "spielt")
os.environ["ZS_DIR"] = os.path.join(tmp, "zs")                       # Update-Rückfall: Meldung, gesperrte Versionen
os.environ["ZS_HERZSCHLAG"] = os.path.join(tmp, "herz")
os.makedirs(os.environ["ZS_DIR"])
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
sys.path.insert(0, os.path.join(HIER, "dj"))
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


def laden(pfad, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HIER, pfad))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


au = laden("zynsimple/auftritt.py", "auftritt")
au.ABGESCHALTET = False     # prüft das Verhalten, wenn er wieder an geht (vorerst abgeschaltet, siehe auftritt_aus_test.py)
DATEI = os.environ["ZS_AUFTRITT"]
pruef("anfangs aus", not au.an() and au.zeichen() == "")
pruef("einschalten legt die Datei an", au.setzen(True, warten=True) and os.path.exists(DATEI))
d = json.load(open(DATEI, encoding="utf-8"))
pruef("Datei enthält JSON (an, seit, von)", d.get("an") is True and d.get("seit") and d.get("von") == "mischpult")
pruef("keine Zwischendateien liegen herum", sorted(os.listdir(tmp)) == ["auftritt-modus", "zs"])
pruef("info() und Zeichen 🎤", au.info()["an"] and au.info()["von"] == "mischpult" and au.zeichen() == "🎤")
# nie blockierend: setzen() kehrt sofort zurück, an() kennt den neuen Stand sofort – auch wenn das Schreiben hängt
echt = au._schreiben
halt = threading.Event()
au._schreiben = lambda w, v: (halt.wait(3), echt(w, v))
t0 = time.monotonic()
au.setzen(False)
pruef("setzen() wartet nie (Tk-Faden)", time.monotonic() - t0 < 0.1)
pruef("an() kennt den neuen Stand sofort", au.an() is False and os.path.exists(DATEI))
au.setzen(True)
au.setzen(False)                                           # zweimal schnell umgeschaltet: der letzte Wunsch zählt
halt.set()
au.warten()
au._schreiben = echt
pruef("schnell hin und her: am Ende aus", not au.an() and not os.path.exists(DATEI))
with open(DATEI, "w") as f:                                # ältere Fassung: nur eine Zeitzeile
    f.write("2026-12-01 20:00:00\n")
pruef("alte Datei (ohne JSON) gilt auch", au.an() and au.info()["seit"] == "2026-12-01 20:00:00")
os.remove(DATEI)

au.setzen(True, warten=True)
for name in ("analyse-arbeiter", "stems-arbeiter"):
    m = laden(f"dj/{name}.py", name.replace("-", "_"))
    m.subprocess.call = lambda *a, **k: 3
    pruef(f"{name}: ruht im Auftritts-Modus", m.wird_gespielt() is True and "Auftritt" in m.warum_pause())
    au.setzen(False, warten=True)
    pruef(f"{name}: arbeitet wieder, wenn er aus ist", m.wird_gespielt() is False)
    au.setzen(True, warten=True)
pruef("ausschalten löscht die Datei", not au.setzen(False, warten=True) and not os.path.exists(DATEI))

# ---- Updater: keine Updates, keine Suche
au.setzen(True, warten=True)
import zynsimple.updater as upd   # noqa: E402
sys.modules["zynsimple.auftritt"] = au
pruef("Updater: im Auftritts-Modus kein Update", "Auftritts-Modus" in str(upd.install({})))

# ---- Durchsetzen (Wache → dj/auftritt_dienst.py)
import auftritt_dienst as ad   # noqa: E402
ad.au().ABGESCHALTET = False
sys.modules["zs_auftritt"] = au
kind = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
try:
    n = ad.leiser([kind.pid])
    pruef("an → Hintergrund-Prozesse auf niedrigste Priorität (nice 19)", n == 1 and os.getpriority(os.PRIO_PROCESS, kind.pid) == 19)
finally:
    kind.kill()
    kind.wait()
pruef("Wache-Aufruf „wechsel 1“ meldet, was er tat", ad.wechsel(True).startswith("AUFTRITT an"))
gestartet = []
import bandcamp as bc   # noqa: E402
bc.konto = lambda: {"angemeldet": True}
bc.stand = lambda: {"wartend": 3}
bc.lader_laeuft = lambda: False
pruef("an → Bandcamp wird NICHT angestoßen", ad.bandcamp_fortsetzen(gestartet.append) is False and not gestartet)
au.setzen(False, warten=True)
pruef("aus → wartende Bandcamp-Warteschlange wird wieder angestoßen",
      ad.bandcamp_fortsetzen(gestartet.append) is True and gestartet and gestartet[0][-1] == "arbeiten")
bc.lader_laeuft = lambda: True
pruef("aus, Lader läuft schon → kein zweiter", ad.bandcamp_fortsetzen(gestartet.append) is False and len(gestartet) == 1)

# ---- Wache: ruft beim Umschalten den Dienst (Textprüfung, die Wache selbst braucht ein Gerät)
wache = open(os.path.join(HIER, "dj", "zynsimple-wache.sh"), encoding="utf-8").read()
pruef("Wache ruft auftritt_dienst.py wechsel beim Umschalten", "auftritt_dienst.py\" wechsel" in wache)
pruef("Wache: im Auftritts-Modus kein Diagnose-Upload", '[ ! -e "$AUFTRITT" ]' in wache)

# ---- Wache: Unterspannung nur beim Einschalten ≠ im Betrieb (Block aus der Wache, mit Folgen von Messwerten)
_a = wache.index('  if [ -n "$thr" ]; then\n    [ -z "$THR_START" ]')
_e = wache.index("\n  fi\n", wache.index('STROM im Betrieb', _a)) + 5
_block = wache[_a:_e]


def _strom_folge(werte):
    d = tempfile.mkdtemp()
    sb = os.path.join(d, "betrieb")
    skript = ('LOG=%s; STROM_BETRIEB=%s; THR_START=""; for thr in %s; do\n%s\ndone'
              % (os.path.join(d, "log"), sb, " ".join(werte), _block))
    subprocess.run(["bash", "-c", skript], check=True)
    return os.path.exists(sb)


pruef("Wache: 0x50000 schon beim Start, bleibt so → kein Betriebs-Merker (V5-Einschaltmoment)",
      not _strom_folge(["0x50000", "0x50000", "0x50000"]))
pruef("Wache: 0x0 beim Start, später 0x50000 → Unterspannung im Betrieb", _strom_folge(["0x0", "0x0", "0x50000"]))
pruef("Wache: Bit 0 (jetzt) → immer im Betrieb", _strom_folge(["0x50000", "0x50005", "0x50000"]))
pruef("Wache: alles gut → kein Merker", not _strom_folge(["0x0", "0x0"]))

# ---- Diagnose-Upload aufgeschoben
konf = os.path.join(tmp, "diagnose.json")
json.dump({"repo": "x/y", "token": "github_pat_" + "a" * 30}, open(konf, "w"))
au.setzen(True, warten=True)
r = subprocess.run([sys.executable, os.path.join(HIER, "dj", "diagnose-hochladen.py")], capture_output=True, text=True,
                   env=dict(os.environ, ZS_DIAG_KONF=konf, ZS_DIAG_API="http://127.0.0.1:9/nie", ZS_DIAG_ORDNER=tmp,
                            ZS_DIAG_SPERRE=os.path.join(tmp, "diag.lock")), timeout=30)
pruef("Diagnose-Upload: im Auftritts-Modus aufgeschoben (nichts ins Netz)", r.returncode == 0 and "aufgeschoben" in r.stdout)
r = subprocess.run([sys.executable, os.path.join(HIER, "dj", "diagnose-hochladen.py"), "--alles"], capture_output=True, text=True,
                   env=dict(os.environ, ZS_DIAG_KONF=konf, ZS_DIAG_API="http://127.0.0.1:9/nie", ZS_DIAG_ORDNER=tmp,
                            ZS_DIAG_SPERRE=os.path.join(tmp, "diag.lock")), timeout=60)
pruef("Diagnose selbst angetippt („alles“): geht auch im Auftritts-Modus raus (06.12.: kam nie an)", "aufgeschoben" not in r.stdout)

# ---- Zentrale: /api/auftritt, kein Dauertest, keine Update-Suche
import zentrale as z   # noqa: E402
from http.server import ThreadingHTTPServer   # noqa: E402
z.ZS_JSON = os.path.join(tmp, "zs.json")
z.AUFTRITT = DATEI
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASIS = f"http://127.0.0.1:{srv.server_port}"


def anfrage(pfad, daten=None):
    req = urllib.request.Request(BASIS + pfad, data=None if daten is None else json.dumps(daten).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as antwort:
            return antwort.status, json.loads(antwort.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


st, j = anfrage("/api/auftritt")
pruef("Zentrale: GET /api/auftritt zeigt „an“", st == 200 and j["an"] is True)
dt_aufrufe = []
z.extra.dauertest_befehl = lambda *a, **k: dt_aufrufe.append(a) or "Stresstest läuft"
st, j = anfrage("/api/dauertest", {"was": "start"})
pruef("Zentrale: Dauertest-Start im Auftritts-Modus verweigert", st == 400 and "Auftritts-Modus" in j.get("fehler", "")
      and not dt_aufrufe)
st, j = anfrage("/api/dauertest", {"was": "stopp"})
pruef("Zentrale: Dauertest beenden geht weiter", st == 200 and dt_aufrufe)
netz = []
echt_urlopen = z.urllib.request.urlopen
z.urllib.request.urlopen = lambda *a, **k: netz.append(a) or (_ for _ in ()).throw(OSError("kein Netz im Test"))
z._update.update(t=0, daten={})
u = z.updates(frisch=True)
z.urllib.request.urlopen = echt_urlopen
pruef("Zentrale: im Auftritts-Modus keine Update-Suche bei GitHub", not netz and not u.get("offen"))
st, j = anfrage("/api/update", {"was": "zynsimple"})
pruef("Zentrale: Update im Auftritts-Modus verweigert", st == 400 and "Auftritts-Modus" in j.get("fehler", ""))
st, j = anfrage("/api/auftritt", {"was": "umschalten"})
pruef("Zentrale: POST /api/auftritt schaltet aus", st == 200 and j["ok"] and j["stand"]["an"] is False and not os.path.exists(DATEI))
st, j = anfrage("/api/auftritt", {"was": "an"})
pruef("Zentrale: … und wieder an (von=zentrale)", st == 200 and json.load(open(DATEI))["von"] == "zentrale")
st, j = anfrage("/api/status")
pruef("Zentrale: /api/status kennt den Auftritts-Modus", st == 200 and j.get("auftritt") is True)
html = open(os.path.join(HIER, "dj", "www", "zentrale.html"), encoding="utf-8").read()
pruef("Zentrale-Seite: Knopf 🎤 Auftritt über /api/auftritt", 'id="auftritt-knopf"' in html and '"/api/auftritt"' in html)
au.setzen(False, warten=True)
srv.shutdown()

# ---- DJ-Pult: Hinweisleiste zeigt 🎤
hud = laden("dj/dj-hud.py", "dj_hud")
hud.AUFTRITT = DATEI
class Egal:                                                 # nimmt jeden Tk-Aufruf an
    def __getattr__(self, name):
        return lambda *a, **k: None


leiste = hud.Leiste.__new__(hud.Leiste)                     # ohne Tk: nur die Prüf-Schleife
leiste.root, leiste.tw, leiste.ww = Egal(), Egal(), Egal()
leiste.n, leiste.sichtbar, leiste.warnung, leiste.auftritt = 1, False, "", False
gezeichnet = []
leiste.zeichnen = lambda: gezeichnet.append(leiste.auftritt)
au.setzen(True, warten=True)
leiste.pruefen()
pruef("DJ-Pult: Hinweisleiste merkt den Auftritts-Modus (und zeichnet neu)", leiste.auftritt is True and gezeichnet == [True])
au.setzen(False, warten=True)
leiste.pruefen()
pruef("DJ-Pult: … und dass er aus ist", leiste.auftritt is False)

# ---- Check: erster Aufruf startet die Messung im Hintergrund und kehrt sofort zurück
t0 = time.time()
au.check()
pruef("Check blockiert nicht", time.time() - t0 < 0.5)
for _ in range(100):
    if au._stand["werte"]:
        break
    time.sleep(0.1)
w = au.check(60)
pruef("alle sechs Punkte gemessen", set(w) == {k for k, _, _ in au.PUNKTE} and all(len(v) == 2 and v[0] in "✓⚠✗" for v in w.values()))
pruef("Kurzfassung ist ein Satz", isinstance(au.kurz(), str) and au.kurz()[0] in "✓⚠✗")
# Unterspannung richtig gelesen
au._aus = lambda cmd, zeit=4: "throttled=0x50005"
pruef("Unterspannung jetzt → schlecht", au._strom()[0] == au.SCHLECHT)
au._aus = lambda cmd, zeit=4: "throttled=0x50000"
_sb = os.path.join(tempfile.mkdtemp(), "unterspannung-betrieb")
os.environ["ZS_STROM_BETRIEB"] = _sb
pruef("Unterspannung nur beim Einschalten → gut (beim V5 üblich)", au._strom()[0] == au.GUT and "Einschalten" in au._strom()[1])
open(_sb, "w").close()
pruef("Unterspannung im Betrieb → Achtung", au._strom()[0] == au.ACHTUNG)
os.remove(_sb)
au._aus = lambda cmd, zeit=4: "throttled=0x0"
pruef("kein Problem → gut", au._strom()[0] == au.GUT)

print("Auftritts-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
