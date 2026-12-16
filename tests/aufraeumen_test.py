#!/usr/bin/env python3
"""Nach JEDEM Update automatisch aufräumen (zyngemeinsam.update) – eine Einstellung für alle Programme.

Wunsch vom 16.12.2026: alte Installationsdateien sollen von selbst verschwinden, „abgesehen von den letzten beiden
Versionen“. Geprüft wird:
  • nach einem Update bleiben höchstens die laufende und EINE vorige Fassung (Git-Weg: eine .alt-Fassung),
  • „aus“ = genau das Verhalten von vorher (die letzten 5),
  • ZIPs installierter/überholter Versionen, abgebrochene Downloads, beschädigte ZIPs und Entpack-Reste kommen weg,
  • vor dem Entpacken wird Platz geschaffen; reicht es dann immer noch nicht, kommt eine klare Meldung,
  • Aufräumen läuft nie im Oberflächen-Faden und hält nichts auf,
  • die Anzeige „zuletzt aufgeräumt: … · X MB frei geworden“ bekommt ihre Werte.

Aufruf (im Repo): python3 tests/aufraeumen_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
T = tempfile.mkdtemp()
os.environ["ZG_DATEN"] = os.path.join(T, "zg")
os.environ["ZG_AUFRAEUM_EINST"] = os.path.join(T, "zg", "update.json")
os.environ["ZG_AUFRAEUM_BERICHT"] = os.path.join(T, "zg", "aufgeraeumt.json")
os.environ["ZG_UPDATESPERRE"] = os.path.join(T, "zg", "gesperrt.json")
os.environ["ZS_AUFTRITT"] = os.path.join(T, "auftritt-modus")
sys.path[:0] = [os.path.join(WURZEL, "gemeinsam")]
os.makedirs(os.path.join(T, "zg"), exist_ok=True)

from zyngemeinsam import update  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


# ---------------------------------------------------------------------------------------------------------
# 1) Der Schalter: Standard an, umschaltbar, gilt für alle Programme (eine Datei in zyngemeinsam)
# ---------------------------------------------------------------------------------------------------------
pruef("Standard: automatisch aufräumen ist an", update.auto_aufraeumen_an())
update.auto_aufraeumen_setzen(False)
pruef("ausschalten geht", not update.auto_aufraeumen_an())
pruef("liegt in zyngemeinsam, nicht in einer App", os.path.exists(os.environ["ZG_AUFRAEUM_EINST"]))
update.auto_aufraeumen_setzen(True)
pruef("wieder an", update.auto_aufraeumen_an())

# ---------------------------------------------------------------------------------------------------------
# 2) ZIP-Weg (Tekk-Maschine, Bard Hero, jede App): was nach einem Update weg kann
# ---------------------------------------------------------------------------------------------------------
hier = os.path.join(T, "app")
daten = os.path.join(T, "app-daten")
os.makedirs(hier)
open(os.path.join(hier, "VERSION"), "w").write("1.2\n")
app = update.App("meineapp", "x/y", hier, daten, "meineapp.py", platz_mb=1)
os.makedirs(app.cache, exist_ok=True)


def zip_bauen(pfad, version):
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr("y-main/VERSION", version + "\n")
        z.writestr("y-main/meineapp.py", "print('x')\n")
        z.writestr("y-main/install.sh", "echo 'Fertig!'\n")


zip_bauen(os.path.join(app.cache, "meineapp-1.1.zip"), "1.1")      # überholt
zip_bauen(os.path.join(app.cache, "meineapp-1.2.zip"), "1.2")      # schon installiert
open(os.path.join(app.cache, "halb.zip.teil"), "w").write("halb")
open(os.path.join(app.cache, "kaputt.zip"), "w").write("kein zip")
alt_rest = os.path.join(app.entpack, "meineapp-update-alt")
os.makedirs(alt_rest, exist_ok=True)
open(os.path.join(alt_rest, "x"), "w").write("x" * 100)
os.utime(alt_rest, (time.time() - 7200, time.time() - 7200))
r = update.auto_aufraeumen("meineapp", app=app, apt=False)
pruef("ZIP-Weg: aufgeräumt und gemeldet", r["an"] and r["stuecke"] >= 4, r)
pruef("ZIP-Weg: alte ZIPs, .teil, Kaputtes und Entpack-Reste sind weg",
      sorted(os.listdir(app.cache)) in (["entpackt"], []), os.listdir(app.cache))
pruef("ZIP-Weg: Entpack-Rest weg", not os.path.exists(alt_rest))
b = update.aufraeum_bericht()
pruef("Anzeige: zuletzt aufgeräumt mit Zeit, Programm und Menge",
      b.get("zeit", 0) > time.time() - 60 and b.get("programm") == "meineapp" and b.get("frei", 0) > 0, b)

# aus = altes Verhalten: es wird nichts gelöscht
update.auto_aufraeumen_setzen(False)
zip_bauen(os.path.join(app.cache, "meineapp-1.1.zip"), "1.1")
r = update.auto_aufraeumen("meineapp", app=app, apt=False)
pruef("aus: es wird nichts gelöscht", not r["an"] and os.path.exists(os.path.join(app.cache, "meineapp-1.1.zip")), r)
update.auto_aufraeumen_setzen(True)

# ---------------------------------------------------------------------------------------------------------
# 3) Nie im Oberflächen-Faden: nebenher läuft in einem eigenen Faden und kehrt sofort zurück
# ---------------------------------------------------------------------------------------------------------
t0 = time.monotonic()
f = update.auto_aufraeumen_nebenher("meineapp", app=app, apt=False)
dauer = time.monotonic() - t0
pruef("nebenher: kehrt sofort zurück", dauer < 0.5, f"{dauer:.2f} s")
pruef("nebenher: eigener Faden, kein Oberflächen-Faden",
      isinstance(f, threading.Thread) and f.daemon and f.name == "zg-aufraeumen", f)
f.join(30)
pruef("nebenher: fertig geworden", not f.is_alive())

# ---------------------------------------------------------------------------------------------------------
# 4) Vor dem Entpacken: erst aufräumen, dann klare Meldung – nie ein halbes Update
# ---------------------------------------------------------------------------------------------------------
zip_bauen(os.path.join(app.cache, "meineapp-1.1.zip"), "1.1")
try:
    update.platz_schaffen(app.cache, 10 ** 18, "meineapp", app=app, apt=False)   # so viel gibt es nie
    pruef("zu wenig Platz: klare Meldung statt halbem Update", False, "keine Ausnahme")
except RuntimeError as e:
    pruef("zu wenig Platz: klare Meldung statt halbem Update", "Zu wenig Platz" in str(e) and "nötig" in str(e), e)
pruef("zu wenig Platz: vorher wurde aufgeräumt", not os.path.exists(os.path.join(app.cache, "meineapp-1.1.zip")),
      os.listdir(app.cache))
pruef("Grund steht in der Anzeige", "vor dem Entpacken" in update.aufraeum_bericht().get("grund", ""),
      update.aufraeum_bericht())
# auch wenn der Schalter aus ist: Platz schaffen geht vor (ein halbes Update ist schlimmer)
update.auto_aufraeumen_setzen(False)
zip_bauen(os.path.join(app.cache, "meineapp-1.1.zip"), "1.1")
try:
    update.platz_schaffen(app.cache, 10 ** 18, "meineapp", app=app, apt=False)
except RuntimeError:
    pass
pruef("aus: vor dem Entpacken wird trotzdem Platz geschafft",
      not os.path.exists(os.path.join(app.cache, "meineapp-1.1.zip")), os.listdir(app.cache))
update.auto_aufraeumen_setzen(True)
pruef("genug Platz: es wird nichts angefasst", update.platz_schaffen(app.cache, 1000, "meineapp", app=app) == 0)

# ---------------------------------------------------------------------------------------------------------
# 5) Git-Weg (Barden Beats): nach dem Update bleibt die laufende und EINE vorige Fassung
# ---------------------------------------------------------------------------------------------------------
ORIGIN = os.path.join(T, "origin")
SEITE = os.path.join(T, "imres", "seite")
g = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def git(*a, cwd=None):
    return subprocess.run(["git"] + list(a), cwd=cwd, env=g, capture_output=True, text=True, check=True).stdout.strip()


os.makedirs(ORIGIN)
os.makedirs(os.path.dirname(SEITE), exist_ok=True)
git("init", "-q", "-b", "main", cwd=ORIGIN)
open(os.path.join(ORIGIN, "a.txt"), "w").write("1\n")
git("add", "-A", cwd=ORIGIN)
git("commit", "-qm", "1", cwd=ORIGIN)
git("clone", "-q", "--depth", "1", "file://" + ORIGIN, SEITE)
gw = update.GitWeg(SEITE, "egal", "main", behalten=5, name="Barden Beats")
for n in (2, 3, 4):
    open(os.path.join(ORIGIN, "a.txt"), "w").write(f"{n}\n")
    git("commit", "-qam", str(n), cwd=ORIGIN)
    r = gw.aktualisieren()
    if not r["ok"]:
        pruef(f"Git-Weg: Update {n} lief", False, r)
alte = sorted(x for x in os.listdir(os.path.dirname(SEITE)) if x.startswith("seite.alt-"))
pruef("Git-Weg: nach drei Updates bleibt genau EINE vorige Fassung", len(alte) == 1, alte)
pruef("Git-Weg: die laufende Fassung ist die neueste", open(os.path.join(SEITE, "a.txt")).read() == "4\n")
zurueck_ok = gw.zurueck()
pruef("Git-Weg: „Zurück zur vorherigen Version“ geht noch", zurueck_ok and open(os.path.join(SEITE, "a.txt")).read() == "3\n",
      (zurueck_ok, open(os.path.join(SEITE, "a.txt")).read(), sorted(os.listdir(os.path.dirname(SEITE)))))
b = update.aufraeum_bericht()
pruef("Git-Weg: Anzeige nennt Barden Beats", b.get("programm") == "Barden Beats", b)
# Zwei Updates in derselben Sekunde heißen fast gleich (…-2), und nach dem Löschen der ältesten ist der Name ohne
# Anhängsel wieder frei: Die Reihenfolge muss sich nach der Änderungszeit richten, sonst holt „Zurück zur vorherigen
# Version“ die falsche Fassung und das Aufräumen wirft die neueste weg.
a1, a2 = SEITE + ".alt-20261216-010101", SEITE + ".alt-20261216-010101-2"
os.makedirs(a1, exist_ok=True)
os.makedirs(a2, exist_ok=True)
os.utime(a2, (time.time() - 100, time.time() - 100))         # heißt „größer“, ist aber älter
os.utime(a1, (time.time(), time.time()))
pruef("Git-Weg: Reihenfolge nach Änderungszeit, nicht nach Namen", gw.alte_fassungen()[-1] == a1, gw.alte_fassungen())
shutil.rmtree(a1, ignore_errors=True)
shutil.rmtree(a2, ignore_errors=True)

# aus: es bleiben wieder die letzten 5
update.auto_aufraeumen_setzen(False)
for n in (5, 6, 7):
    open(os.path.join(ORIGIN, "a.txt"), "w").write(f"{n}\n")
    git("commit", "-qam", str(n), cwd=ORIGIN)
    gw.aktualisieren()
alte = sorted(x for x in os.listdir(os.path.dirname(SEITE)) if x.startswith("seite.alt-"))
pruef("aus: es bleiben mehr Fassungen liegen (altes Verhalten)", len(alte) >= 3, alte)
update.auto_aufraeumen_setzen(True)

# ---------------------------------------------------------------------------------------------------------
# 6) Verdrahtung: jedes Programm räumt nach dem Update auf
# ---------------------------------------------------------------------------------------------------------
quelle = open(os.path.join(WURZEL, "gemeinsam", "zyngemeinsam", "update.py"), encoding="utf-8").read()
pruef("Updater: nach „Fertig!“ wird aufgeräumt", "auto_aufraeumen_nebenher(app.name, app=app)" in quelle)
pruef("Updater: vor dem Entpacken wird Platz geschafft", "platz_schaffen(app.entpack" in quelle)
z = open(os.path.join(WURZEL, "dj", "zentrale.py"), encoding="utf-8").read()
pruef("Zentrale: nach jedem App-Update", z.count("nach_update_aufraeumen(a[\"name\"]") >= 2, z.count("nach_update_aufraeumen"))
pruef("Zentrale: nach dem Barden-Beats-Update", 'nach_update_aufraeumen("Barden Beats")' in z)
pruef("Zentrale: Schalter und Stand in der Antwort", '"/api/update/auto-aufraeumen"' in z and 'd["aufraeumen"] = aufraeum_schalter()' in z)
pruef("Zentrale: räumt in einem eigenen Faden", 'name="zentrale-aufraeumen"' in z)
rf = open(os.path.join(WURZEL, "dj", "update_rueckfall.py"), encoding="utf-8").read()
pruef("ZynSimple: nach einem gesunden Update (läuft in der Wache)", "aufraeumen_nach_update()" in rf)
h = open(os.path.join(WURZEL, "dj", "www", "zentrale.html"), encoding="utf-8").read()
pruef("Zentrale-Seite: Schalter und „zuletzt aufgeräumt“", 'id="upd-auto-aufraeumen"' in h and 'id="upd-aufgeraeumt"' in h)
st = open(os.path.join(WURZEL, "zynsimple", "settings.py"), encoding="utf-8").read()
pruef("Mischpult: Einstellung „Nach Updates aufräumen“ (gemeinsam, nicht in zynsimple.json)",
      '"aufraeumen_auto"' in st and "GEMEINSAME" in st and "hintergrund.ausfuehren" in st)
e = open(os.path.join(WURZEL, "zynsimple", "einstellungen.py"), encoding="utf-8").read()
pruef("Mischpult: Zeile steht unter System", '("set", "aufraeumen_auto", "🧹")' in e)

print("Alles in Ordnung." if not fehler else f"{fehler} Fehler.")
sys.exit(1 if fehler else 0)
