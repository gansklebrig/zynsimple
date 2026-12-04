#!/usr/bin/env python3
"""Test für dj/selbstheilung.py (läuft beim Start vor der Oberfläche) – ohne Zynthian, in Testordnern:
alles gut → nichts geändert · kaputte/leere Einstellungen → .bak oder beiseitegelegt (Rechte bleiben) · Reste ·
mixxx.cfg · kaputte Mixxx-Bibliothek → aus der Sicherung, ohne Sicherung: gemeldet, nicht verschlimmert ·
hängende Prüfung → Zeitgrenze, trotzdem Rückgabe 0 · Meldung fürs Mischpult, Wache-Zeile, Diagnose-Bericht ·
Prüfung „Selbstheilung“ in „🩺 Alles prüfen“.
Aufruf: python3 tests/selbstheilung_test.py"""
import glob
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKRIPT = os.path.join(HIER, "dj", "selbstheilung.py")
fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"   ({info})"))
    fehler += 0 if ok else 1


def schreib(pfad, inhalt, alter=None):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "wb" if isinstance(inhalt, bytes) else "w") as f:
        f.write(inhalt)
    if alter:
        t = time.time() - alter
        os.utime(pfad, (t, t))


def lies(pfad):
    with open(pfad, "rb") as f:
        return f.read()


def neue_umgebung():
    t = tempfile.mkdtemp(prefix="selbstheilung-test-")
    u = {"T": t, "MEIN": os.path.join(t, "mein")}
    u["DATEN"] = os.path.join(u["MEIN"], "zynsimple")
    u["DJ"] = os.path.join(u["MEIN"], "dj")
    u["MIXXX"] = os.path.join(u["DJ"], ".mixxx")
    u["SICH"] = os.path.join(u["MEIN"], "sicherungen")
    for d in ("DATEN", "MIXXX", "SICH"):
        os.makedirs(u[d], exist_ok=True)
    for d in ("run", "tmp", "diag"):
        os.makedirs(os.path.join(t, d), exist_ok=True)
    os.makedirs(os.path.join(u["DJ"], "MUSIK gekauft"), exist_ok=True)
    u["DIAG"] = os.path.join(u["DJ"], "MUSIK gekauft", "_Diagnose")
    return u


def lauf(u, zeitgrenze="10", **mehr):
    env = dict(os.environ, ZS_MEIN=u["MEIN"], ZS_SH_RUN=os.path.join(u["T"], "run"), ZS_SH_TMP=os.path.join(u["T"], "tmp"),
               ZS_DIAG_ORDNER=u["DIAG"], ZS_GH_WACHE=os.path.join(u["DATEN"], "wache.log"), ZS_SH_ZEITGRENZE=zeitgrenze,
               ZS_SH_MIXXX_LAEUFT="0", ZS_SICHERUNGEN=u["SICH"])
    env.update(mehr)
    t0 = time.monotonic()
    r = subprocess.run([sys.executable, SKRIPT], env=env, capture_output=True, text=True, timeout=60)
    with open(os.path.join(u["DATEN"], "selbstheilung.json")) as f:
        stand = json.load(f)
    return r.returncode, time.monotonic() - t0, stand


def bibliothek(pfad, titel=3):
    if os.path.exists(pfad):
        os.remove(pfad)
    con = sqlite3.connect(pfad)
    con.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, artist TEXT, title TEXT, rating INTEGER)")
    con.execute("CREATE INDEX ix ON library(title)")
    con.executemany("INSERT INTO library (artist, title, rating) VALUES (?, ?, ?)",
                    [(f"Künstler {i}", f"Titel {i} " + "x" * 300, i % 5) for i in range(titel)])
    con.commit()
    con.close()


def titel_zahl(pfad):
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        return con.execute("SELECT count(*) FROM library").fetchone()[0]
    finally:
        con.close()


def gesund(u):
    """Ein Gerät, an dem alles heil ist."""
    schreib(os.path.join(u["DATEN"], "zynsimple.json"), json.dumps({"web_port": 8090}))
    schreib(os.path.join(u["MEIN"], "tasten.json"), "{}")
    schreib(os.path.join(u["DJ"], "pads.json"), json.dumps({"a": 1}))
    cfg = b"[Config]\nLocale de_DE\n\n[Library]\nRescanOnStartup 0\n"
    schreib(os.path.join(u["MIXXX"], "mixxx.cfg"), cfg)
    schreib(os.path.join(u["MIXXX"], "mixxx.cfg.bak"), cfg)
    bibliothek(os.path.join(u["MIXXX"], "mixxxdb.sqlite"), 50)
    schreib(os.path.join(u["DATEN"], "tasten.json.sperre"), "")


def abbild(u):
    erg = {}
    for p in glob.glob(os.path.join(u["T"], "**"), recursive=True) + glob.glob(os.path.join(u["T"], "**", ".*"), recursive=True):
        n = os.path.basename(p)
        if os.path.isfile(p) and n not in ("selbstheilung.log", "selbstheilung.json"):
            erg[os.path.relpath(p, u["T"])] = hashlib.sha1(lies(p)).hexdigest()
    return erg


# ---------------------------------------------------------------------------------------------------------------
# 1. alles gut → nichts geändert
# ---------------------------------------------------------------------------------------------------------------
u = neue_umgebung()
gesund(u)
vorher = abbild(u)
rc, dauer, stand = lauf(u)
pruef("alles gut: Rückgabe 0", rc == 0)
pruef("alles gut: nichts repariert, keine Probleme", not stand["repariert"] and not stand["probleme"] and not stand["zeitgrenze"], stand)
pruef("alles gut: keine Datei verändert", abbild(u) == vorher, set(abbild(u).items()) ^ set(vorher.items()))
pruef("alles gut: keine Meldung fürs Mischpult", not os.path.exists(os.path.join(u["DATEN"], ".selbstheilung-meldung")))
pruef("alles gut: Protokoll geschrieben", "alles heil" in lies(os.path.join(u["DATEN"], "selbstheilung.log")).decode())

# ---------------------------------------------------------------------------------------------------------------
# 2. kaputte Einstellungen, Reste, mixxx.cfg
# ---------------------------------------------------------------------------------------------------------------
u = neue_umgebung()
gesund(u)
zs = os.path.join(u["DATEN"], "zynsimple.json")
schreib(zs + ".bak", json.dumps({"web_port": 8090, "start_modus": "tekk"}))
schreib(zs, '{"web_port": 80')                                         # halb geschrieben (Strom weg)
pads = os.path.join(u["DJ"], "pads.json")
schreib(pads, "")                                                       # leer, keine .bak
diag = os.path.join(u["DATEN"], "diagnose.json")
schreib(diag + ".bak", json.dumps({"repo": "a/b", "token": "geheim"}))
schreib(diag, b"\0\0\0")
os.chmod(diag, 0o600)
tasten = os.path.join(u["MEIN"], "tasten-kombis.json")
schreib(tasten, "{kaputt")
alt_tmp = os.path.join(u["DATEN"], ".zynsimple.json.abc.neu")
schreib(alt_tmp, "x", alter=7200)
frisch_tmp = os.path.join(u["DATEN"], "zynsimple_state.json.zs.tmp")
schreib(frisch_tmp, "x")
tmp_rest = os.path.join(u["T"], "tmp", "zynsimple-dj-import.teil")
schreib(tmp_rest, "x", alter=7200)
fremd_tmp = os.path.join(u["T"], "tmp", "fremd.tmp")
schreib(fremd_tmp, "x", alter=7200)
run_lock = os.path.join(u["T"], "run", "zynsimple-dj-import.lock")
schreib(run_lock, "", alter=7200)
mixxx_lock = os.path.join(u["MIXXX"], "mixxx.lck")
schreib(mixxx_lock, "1234")
cfg = os.path.join(u["MIXXX"], "mixxx.cfg")
schreib(cfg, b"")                                                       # leer → .bak (von gesund())
rc, dauer, stand = lauf(u)
pruef("kaputt: Rückgabe 0", rc == 0)
pruef("halbe zynsimple.json → letzte gute .bak", json.loads(lies(zs)).get("start_modus") == "tekk")
pruef("kaputte Fassung beiseitegelegt (.kaputt-…)", len(glob.glob(zs + ".kaputt-*")) == 1)
pruef("leere pads.json ohne .bak → beiseitegelegt, Programm nimmt Vorgabe", not os.path.exists(pads) and glob.glob(pads + ".kaputt-*"))
pruef("diagnose.json aus .bak, Rechte 0600 bleiben", json.loads(lies(diag)).get("token") == "geheim"
      and os.stat(diag).st_mode & 0o777 == 0o600, oct(os.stat(diag).st_mode))
pruef("tasten-kombis.json (Gerätewurzel) erkannt", not os.path.exists(tasten))
pruef("Zwischendatei älter als 1 h weg", not os.path.exists(alt_tmp))
pruef("frische Zwischendatei bleibt (könnte gerade geschrieben werden)", os.path.exists(frisch_tmp))
pruef("/tmp: eigener Rest weg, fremde Datei bleibt", not os.path.exists(tmp_rest) and os.path.exists(fremd_tmp))
pruef("/run: Sperr-Merker ohne Halter weg", not os.path.exists(run_lock))
pruef("Mixxx-Lock weg (Mixxx läuft nicht)", not os.path.exists(mixxx_lock))
pruef(".sperre bleibt (flock ohne Halter ist harmlos)", os.path.exists(os.path.join(u["DATEN"], "tasten.json.sperre")))
pruef("leere mixxx.cfg → letzte gute Fassung", b"[Config]" in lies(cfg))
pruef("alles im Ergebnis", len(stand["repariert"]) >= 6 and not stand["probleme"], stand)
meldung = json.loads(lies(os.path.join(u["DATEN"], ".selbstheilung-meldung")))
pruef("Meldung fürs Mischpult", "repariert" in meldung["text"], meldung)
pruef("Zeile im Wache-Protokoll", "SELBSTHEILUNG" in lies(os.path.join(u["DATEN"], "wache.log")).decode())
pruef("Bericht für den Diagnose-Upload", len(glob.glob(os.path.join(u["DIAG"], "selbstheilung-*.txt"))) == 1)
# zweiter Lauf: jetzt ist alles heil
rc, dauer, stand = lauf(u)
pruef("zweiter Lauf: nichts mehr zu tun", not stand["repariert"] and not stand["probleme"], stand)

# Mixxx läuft → Lock bleibt; mixxx.cfg ohne gute .bak → beiseitegelegt
u = neue_umgebung()
gesund(u)
schreib(os.path.join(u["MIXXX"], "mixxx.lck"), "1")
rc, dauer, stand = lauf(u, ZS_SH_MIXXX_LAEUFT="1")
pruef("Mixxx läuft: Lock bleibt, Bibliothek nicht angefasst", os.path.exists(os.path.join(u["MIXXX"], "mixxx.lck"))
      and any("Mixxx läuft" in h for h in stand["hinweise"]), stand)
cfg = os.path.join(u["MIXXX"], "mixxx.cfg")
schreib(cfg, b"\0\0\0kaputt")
os.remove(cfg + ".bak")
rc, dauer, stand = lauf(u)
pruef("kaputte mixxx.cfg ohne .bak → beiseitegelegt (DJ-Pult legt sie neu an)", not os.path.exists(cfg)
      and glob.glob(cfg + ".kaputt-*"), stand)

# ---------------------------------------------------------------------------------------------------------------
# 3. kaputte Mixxx-Bibliothek
# ---------------------------------------------------------------------------------------------------------------
u = neue_umgebung()
gesund(u)
db = os.path.join(u["MIXXX"], "mixxxdb.sqlite")
bibliothek(db, 400)
z = io.BytesIO()
with zipfile.ZipFile(z, "w") as zf:
    zf.write(db, "dj/.mixxx/mixxxdb.sqlite")
schreib(os.path.join(u["SICH"], "auto-2026-12-01.zip"), z.getvalue(), alter=86400)
schreib(os.path.join(u["SICH"], "auto-2026-12-02.zip"), b"keine zip")       # neuer, aber kaputt → wird übersprungen
roh = bytearray(lies(db))
roh[:16] = b"Das ist Murks!!!"                                          # Kopf zerstört: „file is not a database“
schreib(db, bytes(roh))
schreib(db + "-journal", b"rest")
rc, dauer, stand = lauf(u)
pruef("kaputte Bibliothek: Rückgabe 0", rc == 0)
# mit sqlite3-Werkzeug (z. B. auf GitHub) rettet .recover alle Titel, ohne Werkzeug kommt die Sicherung zurück
pruef("kaputte Bibliothek → gerettet oder aus der Sicherung zurück, alle Titel da",
      titel_zahl(db) == 400 and any("Sicherung" in t or "gerettet" in t for t in stand["repariert"]), stand)
pruef("kaputte Bibliothek: Kopie beiseitegelegt", len(glob.glob(db + ".kaputt-*")) >= 1)
pruef("Begleitdateien der kaputten Fassung weg", not os.path.exists(db + "-journal"))
pruef("keine Zwischendateien übrig", not glob.glob(db + ".heil*"))

# Seiten mitten in der Datei zerstört: VACUUM INTO oder Sicherung – Hauptsache heil
bibliothek(db, 400)
roh = bytearray(lies(db))
for i in range(4096 * 3, min(len(roh), 4096 * 6)):
    roh[i] = 0x5A
schreib(db, bytes(roh))
rc, dauer, stand = lauf(u)
con = sqlite3.connect(db)
pruef("beschädigte Seiten → danach quick_check ok", con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
      and stand["repariert"], stand)
con.close()

# ohne Sicherung: melden, Bibliothek nicht verschlimmern
for p in glob.glob(os.path.join(u["SICH"], "*")):
    os.remove(p)
schreib(db, b"x" * 5000)
rc, dauer, stand = lauf(u)
pruef("nicht zu retten: gemeldet, Rückgabe 0, Datei bleibt", rc == 0 and stand["probleme"] and lies(db) == b"x" * 5000, stand)

# leere WAL/SHM-Reste einer heilen Bibliothek
bibliothek(db, 10)
schreib(db + "-wal", b"")
schreib(db + "-shm", b"\0" * 100)
rc, dauer, stand = lauf(u)
pruef("leere WAL/SHM-Reste aufgeräumt, Bibliothek heil", not os.path.exists(db + "-wal") and not os.path.exists(db + "-shm")
      and titel_zahl(db) == 10, stand)

# ---------------------------------------------------------------------------------------------------------------
# 4. hängende Prüfung → Zeitgrenze
# ---------------------------------------------------------------------------------------------------------------
u = neue_umgebung()
gesund(u)
rc, dauer, stand = lauf(u, zeitgrenze="2", ZS_SH_TEST_HAENGEN="30")
pruef(f"hängende Prüfung: nach der Zeitgrenze beendet ({dauer:.1f} s)", dauer < 6, dauer)
pruef("hängende Prüfung: Rückgabe 0 (Start geht weiter)", rc == 0)
pruef("hängende Prüfung: als Zeitgrenze vermerkt", stand["zeitgrenze"] is True, stand)
pruef("hängende Prüfung: im Protokoll", "ZEITGRENZE" in lies(os.path.join(u["DATEN"], "selbstheilung.log")).decode())

# kaputter Ordner (Datei statt Ordner) → trotzdem Rückgabe 0
u = neue_umgebung()
os.rmdir(u["MIXXX"])
schreib(u["MIXXX"], "kein Ordner")
rc, dauer, stand = lauf(u)
pruef("seltsamer Zustand: Rückgabe 0", rc == 0)

# ---------------------------------------------------------------------------------------------------------------
# 5. „🩺 Alles prüfen“
# ---------------------------------------------------------------------------------------------------------------
os.environ["ZS_MEIN"] = u["MEIN"]
sys.path.insert(0, os.path.join(HIER, "dj"))
import gesundheit as g  # noqa: E402
g.SELBSTHEILUNG = os.path.join(u["DATEN"], "selbstheilung.json")
schreib(g.SELBSTHEILUNG, json.dumps({"zeit": int(time.time()), "repariert": [], "probleme": [], "hinweise": [], "zeitgrenze": False}))
pruef("Alles prüfen: Selbstheilung grün", g.pruef_selbstheilung()["stufe"] == "gruen", g.pruef_selbstheilung())
schreib(g.SELBSTHEILUNG, json.dumps({"zeit": int(time.time()), "repariert": ["pads.json war leer"], "probleme": [], "hinweise": [],
                                     "zeitgrenze": False}))
pruef("Alles prüfen: Reparatur → gelb mit Text", g.pruef_selbstheilung()["stufe"] == "gelb"
      and "pads.json" in g.pruef_selbstheilung()["wert"], g.pruef_selbstheilung())
schreib(g.SELBSTHEILUNG, json.dumps({"zeit": int(time.time()), "repariert": [], "probleme": ["Bibliothek nicht zu retten"],
                                     "hinweise": [], "zeitgrenze": False}))
pruef("Alles prüfen: Problem → rot", g.pruef_selbstheilung()["stufe"] == "rot", g.pruef_selbstheilung())
os.remove(g.SELBSTHEILUNG)
pruef("Alles prüfen: noch nie gelaufen → grau", g.pruef_selbstheilung()["stufe"] == "grau", g.pruef_selbstheilung())
pruef("Alles prüfen: Prüfung eingetragen", any(k == "selbstheilung" for k, _, _, _ in g.PRUEFUNGEN))

# Einrichtung: Dienst vor der Oberfläche, mit Zeitgrenze, Fehler halten den Start nicht auf
with open(os.path.join(HIER, "dj", "zynsimple-selbstheilung.service"), encoding="utf-8") as f:
    dienst = f.read()
pruef("Dienst: oneshot, vor zynthian.service, Zeitgrenze ≤ 15 s, Fehler egal",
      "Type=oneshot" in dienst and "Before=" in dienst and "zynthian.service" in dienst and "TimeoutStartSec=15" in dienst
      and "ExecStart=-" in dienst)
with open(os.path.join(HIER, "install.sh"), encoding="utf-8") as f:
    pruef("install.sh richtet den Dienst ein", "selbstheilung" in f.read())

print("Selbstheilung:", "alles gut" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
