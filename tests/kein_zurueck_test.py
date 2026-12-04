#!/usr/bin/env python3
"""Nie aus Versehen zurück auf einen alten Stand – „updaten wollen“ darf nie „zurücksetzen“ heißen:

  1. Update ohne Internet: eine ältere (oder gleiche) zynsimple-ZIP auf dem Stick/im Datenordner wird NICHT genommen,
     nur eine neuere; eine ältere ZIP lässt sich auch von Hand nicht als „Update“ einspielen (nur über „Zurück zu …“)
  2. Selbstheilung: Mixxx-Bibliothek gesperrt / nicht zu öffnen → kein Urteil, keine Sicherung zurück; nur nachweislich
     kaputt → Reparatur
  3. Dauertest: eine alte, liegengebliebene Sicherung wird nicht über den jetzigen Stand gespielt (beiseitegelegt, Meldung);
     ein wirklich unterbrochener Test wird zurückgespielt – mit Meldung
(Der Update-Rückfall bei fehlendem Netz steht in tests/rueckfall_test.py.)  Schreibt nie unter /zynthian oder /run."""
import importlib.util
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
import zipfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="kein-zurueck-")
os.environ.update(ZS_RUN=os.path.join(T, "run"), ZS_DT_DATEN=os.path.join(T, "dt"), ZS_DIAG_ORDNER=os.path.join(T, "diag"),
                  ZS_DT_MARKE=os.path.join(T, "run", "marke"), ZS_DT_STOPP=os.path.join(T, "run", "stopp"),
                  ZS_KOMBIS=os.path.join(T, "kombis.json"), ZS_MEIN=os.path.join(T, "mein"), ZS_SH_RUN=os.path.join(T, "run"),
                  ZS_SH_TMP=os.path.join(T, "tmp"), ZS_SICHERUNGEN=os.path.join(T, "sich"), ZS_SH_MIXXX_LAEUFT="0",
                  ZS_AUFTRITT=os.path.join(T, "auftritt"))
for d in ("run", "dt", "mein", "tmp", "sich", "stick"):
    os.makedirs(os.path.join(T, d))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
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


# ---- 1. Update ohne Internet
from zynsimple import web   # noqa: E402
STICK = os.path.join(T, "stick")
web.UPDATE_DIRS = [STICK]
web._installiert = lambda: "9.0"


def zip_mit(version, name):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("zynsimple-main/VERSION", version + "\n")
        z.writestr("zynsimple-main/install.sh", "echo\n")
        z.writestr("zynsimple-main/zynsimple/__init__.py", "")
    with open(os.path.join(STICK, name), "wb") as f:
        f.write(b.getvalue())
    return b.getvalue()


alt = zip_mit("8.3", "zynsimple-backup.zip")
os.utime(os.path.join(STICK, "zynsimple-backup.zip"), None)          # jüngste Datei – früher hätte genau sie gewonnen
zip_mit("9.0", "zynsimple-gleich.zip")
pruef("ohne Internet: nur ältere/gleiche ZIP da → wird NICHT genommen", web.find_local_update() is None)
try:
    web.install_local_update()
    _ok = False
except ValueError as e:
    _ok = "Nur ältere" in str(e) and "nie von selbst" in str(e)
pruef("… „Update vom Stick“ sagt klar, warum nicht (keine stille Rückkehr zu 8.3)", _ok)
neu = zip_mit("9.1", "zynsimple-neu.zip")
os.utime(os.path.join(STICK, "zynsimple-neu.zip"), (time.time() - 9999, time.time() - 9999))   # älteste Datei, aber neueste Version
pruef("eine neuere ZIP (9.1) wird genommen – nach Version, nicht nach Dateidatum",
      os.path.basename(web.find_local_update() or "") == "zynsimple-neu.zip")
gestartet = []
web.install_aus_ordner = lambda src, tmp, v: gestartet.append(v) or "ok"
try:
    web.install_update(alt)
    _ok = False
except web.AeltereVersion as e:
    _ok = "8.3" in str(e) and "Zurück zu" in str(e)
pruef("ältere ZIP von Hand als Update hochgeladen → abgelehnt (zurück nur über „Zurück zu …“)", _ok and not gestartet)
web.install_update(neu)
pruef("neuere ZIP von Hand → wird installiert", gestartet == ["9.1"])

# ---- 2. Selbstheilung: gesperrt ≠ kaputt
sh = laden("sh_t", os.path.join(HIER, "dj", "selbstheilung.py"))
sh._ende[0] = time.monotonic() + 10
db = os.path.join(T, "mein", "x.sqlite")
c = sqlite3.connect(db)
c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY)")
c.commit()
sperre = sqlite3.connect(db, isolation_level=None)
sperre.execute("BEGIN EXCLUSIVE")
r = sh.db_pruefen(db)
sperre.execute("ROLLBACK")
pruef("Bibliothek gerade gesperrt → kein Urteil („zeit“), keine Reparatur/Sicherung", r == "zeit", r)
pruef("Bibliothek nicht zu öffnen (Ordner fehlt) → kein Urteil", sh.db_pruefen(os.path.join(T, "fehlt", "x.sqlite")) == "zeit")
kaputt = os.path.join(T, "mein", "kaputt.sqlite")
with open(kaputt, "wb") as f:
    f.write(b"das ist keine Datenbank" * 200)
pruef("nachweislich kaputt → „kaputt“ (nur dann wird repariert)", sh.db_pruefen(kaputt).startswith("kaputt"))
pruef("heile Bibliothek → ok", sh.db_pruefen(db) == "ok")

# ---- 3. Dauertest: alte Sicherung nicht still zurückspielen
dt = laden("dt_t", os.path.join(HIER, "dj", "dauertest.py"))
stand_datei = os.path.join(T, "spuren.zss")
dt.SICHERN = [stand_datei]
dt._lauf = lambda cmd, zeit=8: type("R", (), {"returncode": 1})()
with open(stand_datei, "w") as f:
    f.write("VOR DEM TEST")
dt.sichern()
with open(stand_datei, "w") as f:
    f.write("MEIN STAND VON HEUTE")
with open(dt.STAND, "w") as f:
    json.dump({"laeuft": False, "ergebnis": "✓"}, f)                 # der Test ist ordentlich zu Ende gegangen
t = dt.wiederherstellen()
meld = json.load(open(os.path.join(dt.DATEN, ".selbstheilung-meldung"), encoding="utf-8"))["text"]
pruef("liegengebliebene Sicherung (Test war fertig) → NICHT zurückgespielt, beiseitegelegt, Meldung",
      open(stand_datei).read() == "MEIN STAND VON HEUTE" and not os.path.isdir(dt.SICHERUNG) and "NICHT" in t and "NICHT" in meld, t)
dt.sichern()
with open(stand_datei, "w") as f:
    f.write("VOM TEST VERSTELLT")
with open(dt.STAND, "w") as f:
    json.dump({"laeuft": True}, f)
old = time.time() - 3 * 86400
os.utime(dt.SICHERUNG, (old, old))
t = dt.wiederherstellen()
pruef("Sicherung älter als 2 Tage → ebenfalls nicht zurückgespielt", open(stand_datei).read() == "VOM TEST VERSTELLT" and "NICHT" in t, t)
with open(stand_datei, "w") as f:
    f.write("VOR DEM TEST")
dt.sichern()
with open(stand_datei, "w") as f:
    f.write("VOM TEST VERSTELLT")
with open(dt.STAND, "w") as f:
    json.dump({"laeuft": True}, f)
t = dt.wiederherstellen()
meld = json.load(open(os.path.join(dt.DATEN, ".selbstheilung-meldung"), encoding="utf-8"))["text"]
pruef("wirklich unterbrochener Test (Strom weg) → Stand von vor dem Test zurück, mit Meldung",
      open(stand_datei).read() == "VOR DEM TEST" and "unterbrochen" in t and "wiederhergestellt" in meld, t)
pruef("nichts unter /zynthian geschrieben", all(not p.startswith("/zynthian") for p in (dt.DATEN, dt.SICHERUNG, sh.MEIN)))

import shutil  # noqa: E402
shutil.rmtree(T, ignore_errors=True)
print("Kein-Zurück-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
