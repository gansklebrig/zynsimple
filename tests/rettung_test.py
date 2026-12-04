#!/usr/bin/env python3
"""Szenario-Test „nie ohne Oberfläche“ und „Update nach dem Dauertest“ – ohne Zynthian, alles in einem Testordner:

  1. Dauertest beenden → am Ende läuft das Mischpult (bzw. das Programm von vorher); beim Aufräumen starten die
     Programme nicht von selbst das Mischpult (Ziel „aus“); danach keine liegengebliebenen Merker oder Ziel-Dateien
  2. Update direkt nach dem Dauertest-Stopp → wartet („wartet, bis der Dauertest aufgeräumt hat …“) und geht dann weiter
     (Mischpult-Updater, install.sh, Zentrale); läuft ein Test ohne Stopp-Wunsch → klare Meldung statt stillem Nichts
  3. verwaiste Merker (Installation, Dauertest, Start-Auftrag, Ziel-Datei, gesperrte Version, Rückfall ohne Ergebnis)
     → werden weggeräumt bzw. laufen ab, ein Update ist danach wieder möglich
  4. keine Oberfläche → Rettung nach 25 s (nicht während eines gewollten Wechsels), Schleifenschutz
  5. hängendes Update (10 min ohne neue SCHRITT-Zeile) → abgebrochen, aufgeräumt, Meldung; Mischpult-Bildschirm hängt nicht
  6. Update-Rückfall: Wechsel des Dauertests zählen nicht als Absturz
Schreibt nie unter /zynthian oder /run."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="rettung-test-")
RUN = os.path.join(T, "run")
DEST = os.path.join(T, "zynsimple")
DIAG = os.path.join(T, "diag")
for d in (RUN, DEST, DIAG):
    os.makedirs(d)
os.environ.update(ZS_RUN=RUN, ZS_DIR=DEST, ZS_DIAG_ORDNER=DIAG, ZS_RETTUNG_OHNE_SYSTEM="1", ZS_RF_OHNE_SYSTEM="1",
                  ZS_RF_ZENTRALE="", ZS_HERZSCHLAG=os.path.join(RUN, "herz"),
                  ZS_DT_MARKE=os.path.join(RUN, "zynsimple-dauertest.laeuft"),
                  ZS_DT_STOPP=os.path.join(RUN, "zynsimple-dauertest.stopp"),
                  ZS_DT_AUFRAEUMEN=os.path.join(RUN, "zynsimple-dauertest.aufraeumen"),
                  ZS_DT_DATEN=os.path.join(T, "dt-daten"), ZS_SPIELT=os.path.join(RUN, "spielt"),
                  ZS_KOMBIS=os.path.join(T, "kombis.json"), ZS_AUFTRITT=os.path.join(T, "auftritt"),
                  ZS_STEMS_LISTE=os.path.join(T, "stems-liste.json"), ZS_UPDATE_HAENGT_S="600")
sys.path.insert(0, os.path.join(HIER, "dj"))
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


import merker  # noqa: E402
rettung = laden("rettung_t", os.path.join(HIER, "dj", "rettung.py"))
dt = laden("dauertest_t", os.path.join(HIER, "dj", "dauertest.py"))


def alles_weg():
    for n in os.listdir(RUN):
        try:
            os.remove(os.path.join(RUN, n))
        except OSError:
            pass


# =============================================================================================================
# 1. Dauertest beenden → Mischpult läuft
# =============================================================================================================
class Welt:
    """Dienste, die gestartet und beendet werden; „nach-ende“ der Programme startet das Mischpult wie auf dem Gerät –
    außer ihre Ziel-Datei sagt „aus“."""
    def __init__(self, an=("zynthian",)):
        self.an = set(an)
        self.befehle = []
        self.ziel_beim_stopp = {}
        self.mischpult_von_selbst = 0

    def stoppen(self, dienst):
        if dienst not in self.an:
            return
        self.an.discard(dienst)
        if dienst == "zynsimple-dj":
            p = os.path.join(RUN, "zynsimple-dj.ziel")
            z = open(p).read().strip() if os.path.exists(p) else ""
            self.ziel_beim_stopp[dienst] = z
            if z not in ("aus", "imres", "bardhero", "tekk"):      # wie „zynsimple-dj nach-ende“
                self.an.add("zynthian")
                self.mischpult_von_selbst += 1

    def lauf(self, cmd, zeit=8):
        self.befehle.append(" ".join(cmd))
        if cmd[:2] == ["systemctl", "stop"]:
            self.stoppen(cmd[2])
        elif cmd[:2] == ["systemctl", "restart"]:
            self.an.add(cmd[2])
        elif cmd[:2] == ["systemctl", "start"]:
            self.an.add(cmd[-1])
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    def wechseln(self, ziel):
        self.befehle.append("wechseln " + ziel)
        d = {p[0]: p[1] for p in dt.PROGRAMME}[ziel]
        for x in list(self.an):
            if x != d:
                self.an.discard(x)
        self.an.add(d)


def dauertest_lauf(welt, nur, stopp_nach=2):
    dt.aktiv = lambda d: d in welt.an
    dt._lauf = welt.lauf
    zaehler = {"n": 0}
    echt_wechseln = welt.wechseln

    def wechseln(ziel):
        dt.wechsel_merken()
        echt_wechseln(ziel)
    dt.wechseln = wechseln
    dt.vorhanden = lambda: [dt.PROGRAMME[0], dt.PROGRAMME[1]]
    dt.sichern = lambda: None
    dt.zurueckspielen = lambda behalten=False: welt.befehle.append("zurückspielen bei " + ",".join(sorted(welt.an)) if not behalten else "")
    dt.test_hotkeys = lambda: None

    def abschnitt(prog, sek):
        zaehler["n"] += 1
        if not dt.aktiv(prog[1]):
            dt.wechseln(prog[0])
        dt.marke()
        if zaehler["n"] >= stopp_nach:
            open(dt.STOPP, "w").close()
            return {"name": prog[2], "abbruch": True, "wechsel": 1.0, "meldung": "", "kontext": []}
        return {"name": prog[2], "wechsel": 1.0, "meldung": "", "kontext": [], "beginn": time.time(), "ende": time.time()}
    dt.abschnitt = abschnitt
    dt.kurzfassung = lambda liste, b, e: "✓ kurz"
    dt.bericht = lambda *a, **k: "Bericht\n"
    dt.fehler_lesen = lambda seit: ""
    dt.app_berichte = lambda seit: ""
    echt_sleep = time.sleep
    dt.time.sleep = lambda s: None              # dt.time ist das time-Modul selbst: danach wieder zurück
    try:
        dt.lauf(1, 1, nur)
    finally:
        time.sleep = echt_sleep


alles_weg()
w = Welt(an=("zynthian",))
dauertest_lauf(w, ["dj"], stopp_nach=3)
pruef("Dauertest „nur DJ-Pult“ beendet → am Ende läuft das Mischpult", w.an == {"zynthian"}, w.an)
pruef("zwischen den Abschnitten und beim Aufräumen startet das DJ-Pult NICHT von selbst das Mischpult (Ziel „aus“)",
      w.mischpult_von_selbst == 0 and w.ziel_beim_stopp.get("zynsimple-dj") == "aus", (w.mischpult_von_selbst, w.ziel_beim_stopp))
zr = [b for b in w.befehle if b.startswith("zurückspielen bei")]
pruef("Stand wird zurückgespielt, während keine Oberfläche läuft (nicht unter dem laufenden Mischpult)",
      zr and zr[-1] == "zurückspielen bei ", zr)
pruef("danach: keine Marke, kein Stopp, kein Aufräum-Merker, keine Ziel-Datei liegt herum",
      not [n for n in os.listdir(RUN) if n != "zynsimple-wechsel"], os.listdir(RUN))
pruef("… und der Merker „gewollter Wechsel“ läuft von selbst ab (≤ 90 s)", merker.gueltig(merker.WECHSEL)
      and not merker.gueltig(merker.WECHSEL, time.time() + 91))

alles_weg()
w = Welt(an=("zynsimple-dj",))
dauertest_lauf(w, None, stopp_nach=2)
pruef("Dauertest aus dem DJ-Pult gestartet → danach zurück ins DJ-Pult (wo man vorher war)", w.an == {"zynsimple-dj"}, w.an)

alles_weg()
w = Welt(an=("zynsimple-dj",))
open(merker.START_AKTION, "w").write("zynsimple-update\n")
dauertest_lauf(w, None, stopp_nach=2)
pruef("… wartet aber ein Update aufs Mischpult (Start-Auftrag), geht es ins Mischpult", w.an == {"zynthian"}, w.an)

alles_weg()
w = Welt(an=())
dt.aktiv = lambda d: d in w.an
dt._lauf = w.lauf
dt.wechseln = lambda ziel: w.befehle.append("wechseln " + ziel)      # das Ziel kommt nie
_echt_sleep = time.sleep
time.sleep = lambda s: None
dt.zurueck_nach_test("dj", [], versuche=3)
time.sleep = _echt_sleep
pruef("Kommt das Ziel nach dem Test nicht hoch: Mischpult direkt gestartet",
      "wechseln dj" in w.befehle and "wechseln zynthian" in w.befehle and "systemctl start --no-block zynthian" in w.befehle
      and not os.path.exists(dt.AUFRAEUMEN), w.befehle)
pruef("Dauertest startet nicht, solange eine Installation läuft",
      merker.setzen(merker.INSTALLATION, 600, os.getpid(), "zynsimple") and "Update" in dt.start(1, 5))
merker.loeschen(merker.INSTALLATION)

# =============================================================================================================
# 2. Update direkt nach dem Dauertest-Stopp → wartet und gelingt
# =============================================================================================================
alles_weg()
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
from zynsimple import dauertest as zdt   # noqa: E402
from zynsimple import updater, fortschritt as fs   # noqa: E402
zdt.MARKE, zdt.STOPP, zdt.AUFRAEUMEN = merker.DT_MARKE, merker.DT_STOPP, merker.DT_AUFRAEUMEN
pruef("Mischpult: ohne Dauertest „aus“", zdt.zustand() == "aus" and merker.dauertest_zustand() == "aus")
open(merker.DT_MARKE, "w").close()
pruef("Dauertest läuft (Marke frisch, kein Stopp) → „laeuft“", zdt.zustand() == "laeuft" and merker.dauertest_zustand() == "laeuft")
try:
    updater.dauertest_abwarten()
    _ok = False
except RuntimeError as e:
    _ok = "Dauertest läuft" in str(e) and "BACK" in str(e)
pruef("Update während der Test läuft → klare Meldung statt stillem Nichts", _ok)
open(merker.DT_STOPP, "w").close()
pruef("BACK gehalten (Stopp-Datei) → „raeumt_auf“", zdt.zustand() == "raeumt_auf" and merker.dauertest_zustand() == "raeumt_auf")


def aufraeumen_fertig(nach):
    def los():
        time.sleep(nach)
        merker.setzen(merker.DT_AUFRAEUMEN, 180)       # wie dauertest.py: Marke weg, „räumt auf“ bis das Mischpult da ist
        for p in (merker.DT_MARKE, merker.DT_STOPP):
            merker.loeschen(p)
        time.sleep(nach)
        merker.loeschen(merker.DT_AUFRAEUMEN)
    threading.Thread(target=los, daemon=True).start()


fs.ende()
aufraeumen_fertig(1.0)
t0 = time.time()
anzeigen = []
_echt_schritt = fs.schritt
fs.schritt = lambda i, detail="": (anzeigen.append(detail), _echt_schritt(i, detail))
try:
    updater.dauertest_abwarten()
    _ok = True
except RuntimeError as e:
    _ok = str(e)
fs.schritt = _echt_schritt
pruef("Update direkt nach dem Stopp: wartet mit Anzeige „wartet, bis der Dauertest aufgeräumt hat …“ und geht dann weiter",
      _ok is True and 1.5 <= time.time() - t0 < 30 and any("wartet, bis der Dauertest aufgeräumt hat" in a for a in anzeigen),
      (_ok, anzeigen))
fs.ende()

# install.sh wartet ebenso (Probe-Installation in einen Testordner, ohne Dienste)
subprocess.run([sys.executable, "-m", "venv", "--without-pip", os.path.join(T, "venv")], check=True)
ENV = dict(os.environ, ZS_DIR=os.path.join(T, "ziel"), PYTHON=os.path.join(T, "venv", "bin", "python3"), ZS_NO_RESTART="1",
           ZS_OHNE_SYSTEM="1", ZS_INST_MERKER=merker.INSTALLATION, ZS_DT_LAEUFT_WARTEN="2")
ENV.pop("PYTHONPATH", None)
merker.setzen(merker.DT_AUFRAEUMEN, 3)
t0 = time.time()
r = subprocess.run(["bash", os.path.join(HIER, "install.sh")], env=ENV, capture_output=True, text=True, timeout=300)
pruef("install.sh direkt nach dem Dauertest: wartet, bis aufgeräumt ist, dann „Fertig!“",
      r.returncode == 0 and "Warte, bis der Dauertest aufgeräumt hat" in r.stdout and "Fertig! Version" in r.stdout
      and time.time() - t0 >= 2, r.stdout[-400:] + r.stderr[-400:])
pruef("install.sh: Merker „Installation läuft“ ist danach weg", not os.path.exists(merker.INSTALLATION))
open(merker.DT_MARKE, "w").close()
r = subprocess.run(["bash", os.path.join(HIER, "install.sh")], env=ENV, capture_output=True, text=True, timeout=120)
pruef("install.sh während ein Test ohne Stopp-Wunsch läuft: bricht mit klarer Meldung ab, kein Merker bleibt",
      r.returncode != 0 and "Dauertest läuft noch" in r.stdout and not os.path.exists(merker.INSTALLATION), r.stdout[-300:])
alles_weg()

# Zentrale: Update-Knopf während des Aufräumens → wartet, dann geht es los
import zentrale as zen   # noqa: E402
los = []
zen._zynsimple_update_los = lambda: los.append(time.time()) or "los"
zen.modus = lambda: "mischpult"
open(merker.DT_MARKE, "w").close()
try:
    zen.update_starten("zynsimple")
    _ok = False
except ValueError as e:
    _ok = "Dauertest läuft" in str(e)
pruef("Zentrale: Update während der Test läuft → klare Meldung", _ok)
open(merker.DT_STOPP, "w").close()
_echt = zen._nach_dauertest_updaten
zen._nach_dauertest_updaten = lambda: _echt(warten=30, schlaf=lambda s: time.sleep(0.05))
_echt_time_sleep = zen.time.sleep
txt = zen.update_starten("zynsimple")
stand = zen._apps_stand({"zynsimple": {"installiert": "9.0"}, "barden": {}, "apps": {}})
pruef("Zentrale: nach dem Stopp „wartet, bis der Dauertest aufgeräumt hat“ (auch in der Anzeige)",
      "wartet" in txt and "Dauertest" in (stand["zynsimple"].get("laeuft") or ""), (txt, stand["zynsimple"]))
aufraeumen_fertig(0.5)
for _ in range(200):
    if los:
        break
    time.sleep(0.1)
pruef("Zentrale: danach geht das Update von selbst los", len(los) == 1 and not zen._app_lauf.get("zynsimple"), (los, zen._app_lauf))
alles_weg()

# =============================================================================================================
# 3. verwaiste Merker → Update wieder möglich
# =============================================================================================================
tot = subprocess.Popen(["true"])
tot.wait()
merker.setzen(merker.INSTALLATION, 600, tot.pid, "zynsimple")
pruef("Installations-Merker eines beendeten install.sh gilt nicht", not merker.installation_laeuft()
      and merker.installation()["verwaist"])
open(merker.DT_MARKE, "w").close()
os.utime(merker.DT_MARKE, (time.time() - 200, time.time() - 200))
open(merker.DT_STOPP, "w").close()
os.utime(merker.DT_STOPP, (time.time() - 400, time.time() - 400))
open(merker.START_AKTION, "w").write("zynsimple-update\n")
os.utime(merker.START_AKTION, (time.time() - 700, time.time() - 700))
open(os.path.join(RUN, "zynsimple-dj.ziel"), "w").write("zynthian\n")
os.utime(os.path.join(RUN, "zynsimple-dj.ziel"), (time.time() - 300, time.time() - 300))
merker.setzen(merker.WECHSEL, -5, "alt")
merker.setzen(merker.DT_AUFRAEUMEN, 999999)                         # unsinnig weit in der Zukunft
pruef("abgelaufene Dauertest-Marke + unsinniger Aufräum-Merker sperren nichts", zdt.zustand() == "aus" and merker.dauertest_zustand() == "aus")
zeilen = rettung.pruefen(None, ("zynthian",))
pruef("Wache räumt alle verwaisten Merker weg (Installation, Dauertest, Stopp, Start-Auftrag, Ziel-Datei, Wechsel)",
      sorted(os.listdir(RUN)) == [] and sum(1 for z in zeilen if z.startswith("MERKER weg")) == 7, (os.listdir(RUN), zeilen))
zen._zynsimple_update_los = lambda: "Update läuft"
pruef("Zentrale: danach ist ein Update sofort wieder möglich", zen.update_starten("zynsimple") == "Update läuft")
fs.ende()
try:
    updater.dauertest_abwarten()
    _ok = True
except RuntimeError:
    _ok = False
pruef("Mischpult: danach ist ein Update sofort wieder möglich", _ok)

rf = laden("rf_t", os.path.join(HIER, "dj", "update_rueckfall.py"))
rf._schreiben(rf.GESPERRT, {"versionen": ["9.1", "9.2"], "gruende": {
    "9.1": {"grund": "x", "zeit": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 13 * 3600))},
    "9.2": {"grund": "y", "zeit": "jetzt", "bis": time.time() + 3600}}})
pruef("gesperrte Version: Sperre läuft nach 12 h ab (alte Einträge ohne „bis“ ebenso)", not rf.gesperrt("9.1") and rf.gesperrt("9.2"))
rf.sperren("9.3", "Test")
pruef("neue Sperre bekommt eine Ablaufzeit", 11 * 3600 < rf.gesperrt_bis("9.3") - time.time() <= 12 * 3600 and rf.gesperrt("9.3"))
rf._schreiben(rf.PROBE, {"neu": "9.3", "alt": "9.0", "start": time.time() - 2000, "fertig": time.time() - 1990,
                         "rueckfall": {"grund": "x", "zeit": time.time() - 1000}})
pruef("Rückfall ohne Ergebnis (15 min) → Prüfung verwaist, wird beendet", rf.pruefen() == "aufgegeben" and not os.path.exists(rf.PROBE))

# =============================================================================================================
# 4. keine Oberfläche → Rettung nach 25 s, Schleifenschutz
# =============================================================================================================
alles_weg()
rufe = []
rettung._sc = lambda *a, zeit=8: (rufe.append(" ".join(a)), (1, "inactive" if a[0] == "is-active" else ""))[1]
t = time.time()
pruef("Oberfläche läuft → nichts", rettung.pruefen(None, ("zynthian", "zynsimple-stems"), jetzt=t) == [] and not rufe)
pruef("10 s ohne Oberfläche → noch Geduld", rettung.pruefen(10, ("zynsimple-stems",), jetzt=t) == []
      and not any(r.startswith("start") for r in rufe))
merker.setzen(merker.WECHSEL, 60, "dj")
pruef("40 s ohne Oberfläche, aber ein gewollter Wechsel läuft → keine Rettung", rettung.pruefen(40, (), jetzt=t) == []
      and not any(r.startswith("start") for r in rufe))
merker.loeschen(merker.WECHSEL)
open(merker.DT_MARKE, "w").close()
pruef("… ebenso, solange der Dauertest läuft", rettung.pruefen(40, (), jetzt=time.time()) == [])
merker.loeschen(merker.DT_MARKE)
z = rettung.pruefen(30, ("zynsimple-stems",), jetzt=t)
pruef("30 s keine Oberfläche → RETTUNG ins Mischpult, protokolliert",
      len(z) == 1 and z[0].startswith("RETTUNG: keine Oberfläche seit 30 s → Mischpult") and "start --no-block zynthian.service" in rufe, (z, rufe))
m = json.load(open(rettung.MELDUNG, encoding="utf-8"))
pruef("… mit kurzer Meldung fürs Mischpult („zurück ins Mischpult geholt“)", "Mischpult" in m.get("text", ""))
rufe.clear()
pruef("gleich danach (20 s) keine zweite Rettung (Abstand 60 s)", rettung.pruefen(50, (), jetzt=t + 20) == [] and not rufe)
z2 = rettung.pruefen(100, (), jetzt=t + 70)
z3 = rettung.pruefen(200, (), jetzt=t + 140)
z4 = rettung.pruefen(300, (), jetzt=t + 210)
z5 = rettung.pruefen(400, (), jetzt=t + 280)
pruef("Schleifenschutz: höchstens 3 Rettungen in 10 min, dann „aufgegeben“ (einmal) mit Bericht",
      z2 and z3 and z2[0].startswith("RETTUNG:") and z3[0].startswith("RETTUNG:") and z4 and z4[0].startswith("RETTUNG aufgegeben")
      and z5 == [] and any(n.startswith("rettung-") for n in os.listdir(DIAG)), (z2, z3, z4, z5))
z6 = rettung.pruefen(1000, (), jetzt=t + 700)
pruef("nach 10 min wird wieder gerettet", z6 and z6[0].startswith("RETTUNG:"), z6)
rettung.pruefen(None, ("zynthian",), jetzt=t + 1400)
pruef("Oberfläche wieder da und lange nichts → Rettungs-Stand weg", not os.path.exists(rettung.STAND))
rettung._sc = lambda *a, zeit=8: (1, "activating" if a[:2] == ("is-active", "zynthian") else "")
pruef("startet die Oberfläche gerade (activating) → keine Rettung", rettung.pruefen(40, (), jetzt=t + 2000) == [])

# =============================================================================================================
# 5. hängendes Update → abgebrochen, Meldung; Mischpult-Bildschirm hängt nicht
# =============================================================================================================
alles_weg()
schlaefer = subprocess.Popen(["sleep", "60"])
merker.setzen(merker.INSTALLATION, 600, schlaefer.pid, "zynsimple")
pruef("Installation mit frischem Schritt läuft (nichts tun)", merker.installation_laeuft() and rettung.pruefen(None, ("zynthian",)) == [])
merker.setzen(merker.INSTALLATION, -1, schlaefer.pid, "zynsimple")       # letzte SCHRITT-Zeile vor über 10 min
z = rettung.pruefen(None, ("zynthian",))
schlaefer.wait(timeout=10)
pruef("Update hängt 10 min ohne neuen Schritt → abgebrochen, Merker weg, Meldung „nochmal versuchen“",
      any(x.startswith("UPDATE abgebrochen") for x in z) and schlaefer.returncode is not None and not os.path.exists(merker.INSTALLATION)
      and "nochmal versuchen" in json.load(open(rettung.MELDUNG, encoding="utf-8"))["text"], z)

from zynsimple import web   # noqa: E402
LOG = os.path.join(T, "update.log")


class Uhr:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def schlaf(self, s):
        self.t += s


def verfolgen(zeilen_bis, laeuft=True, ende_t=10 ** 9):
    """zeilen_bis: [(ab Sekunde, Zeile)] – das Protokoll wächst mit der falschen Uhr."""
    u = Uhr()
    open(LOG, "w").close()

    def schlaf(s):
        u.schlaf(s)
        with open(LOG, "w") as f:
            f.write("\n".join(z for ab, z in zeilen_bis if ab <= u.t) + "\n")
    web._laeuft_noch = lambda e, p: laeuft if u.t < ende_t else False
    abgebrochen = []
    web._abbrechen = lambda e, p: abgebrochen.append(e)
    fs.start("ZynSimple-Update", updater.UPDATE_SCHRITTE)
    r = web._installation_verfolgen(LOG, "9.9", einheit="zynsimple-update-1", uhr=u, schlaf=schlaf)
    return r, abgebrochen, dict(fs.STAND), u.t


r, ab, st, dauer = verfolgen([(1, "SCHRITT 1/6 a"), (5, "SCHRITT 2/6 b"), (20, "Fertig! Version 9.9 ist installiert.")])
pruef("Mischpult verfolgt das Update bis „Fertig!“", r == "fertig" and st.get("fertig") and not ab, (r, st.get("fehler")))
r, ab, st, dauer = verfolgen([(1, "SCHRITT 1/6 a"), (5, "SCHRITT 2/6 b"), (30, "kopiere …")])
pruef("10 min ohne neue SCHRITT-Zeile → abbrechen, „Update abgebrochen – nochmal versuchen“ (antippen schließt)",
      r == "haengt" and ab == ["zynsimple-update-1"] and "Update abgebrochen" in (st.get("fehler") or "")
      and 600 < dauer < 620, (r, ab, st.get("fehler"), dauer))
r, ab, st, dauer = verfolgen([(1, "SCHRITT 1/6 a"), (3, "Fehler: kein Platz")], ende_t=8)
pruef("install.sh endet ohne „Fertig!“ → kein hängender Bildschirm, Meldung mit Grund", r == "abgebrochen"
      and "nochmal versuchen" in (st.get("fehler") or "") and "kein Platz" in st.get("fehler", "") and dauer < 30, (r, st.get("fehler")))
fs.ende()

# =============================================================================================================
# 6. Update-Rückfall: Dauertest-Wechsel zählen nicht als Absturz
# =============================================================================================================
alles_weg()
rufe = []
rf.rueckfall_starten = lambda grund: rufe.append(grund)
os.makedirs(os.path.join(DEST, ".vorher"), exist_ok=True)


def probe(t0):
    rf._schreiben(rf.PROBE, {"neu": "9.0", "alt": "8.9", "start": t0 - 30, "fertig": t0, "n0": None, "pid_vorher": 100,
                             "herz_erst": None, "pruefungen": 0})


t0 = time.time()
probe(t0)
pids = iter([100, 200, 300, 400, 500])
rf.dienst = lambda name="zynthian": {"aktiv": True, "zustand": "active", "pid": next(pids), "neustarts": 0}
rf.anderes_programm = lambda: ""
open(merker.DT_MARKE, "w").close()
erg = [rf.pruefen(jetzt=t0 + 10 * i) for i in range(1, 4)]
merker.loeschen(merker.DT_MARKE)
erg.append(rf.pruefen(jetzt=t0 + 40))                # neue Oberfläche gleich nach dem Test (Wache misst nur alle 10 s)
pruef("Dauertest startet die Oberfläche mehrmals neu → kein Rückfall", not rufe and all(e == "wartet" for e in erg), (erg, rufe))
pids2 = iter([600, 700])
rf.dienst = lambda name="zynthian": {"aktiv": True, "zustand": "active", "pid": next(pids2), "neustarts": 0}
erg2 = [rf.pruefen(jetzt=t0 + 140), rf.pruefen(jetzt=t0 + 150)]
pruef("… ohne Dauertest zählt ein Absturz-Kreislauf weiter (Schutz bleibt)", erg2[-1].startswith("rueckfall:") and rufe, (erg2, rufe))
rufe.clear()
probe(t0)
rf.dienst = lambda name="zynthian": {"aktiv": False, "zustand": "inactive", "pid": 0, "neustarts": 0}
merker.setzen(merker.DT_AUFRAEUMEN, 120, jetzt=t0 + 200)
pruef("Dauertest räumt auf, keine Oberfläche, Frist um → warten statt Rückfall", rf.pruefen(jetzt=t0 + 200) == "wartet" and not rufe)
merker.loeschen(merker.DT_AUFRAEUMEN)

import shutil  # noqa: E402
shutil.rmtree(T, ignore_errors=True)
print("Rettungs-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
