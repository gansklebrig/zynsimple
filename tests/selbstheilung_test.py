#!/usr/bin/env python3
"""Test für dj/selbstheilung.py (läuft beim Start vor der Oberfläche) – ohne Zynthian, in Testordnern:
alles gut → nichts geändert · kaputte/leere Einstellungen → .bak oder beiseitegelegt (Rechte bleiben) · Reste ·
mixxx.cfg · kaputte Mixxx-Bibliothek → aus der Sicherung, ohne Sicherung: gemeldet, nicht verschlimmert ·
Rettung ohne sqlite3-Werkzeug: kaputter Index → REINDEX, „Rowid out of order“/zerstörte Datenseite → Python-Rettung,
ganz zerstört → unverändert mit klarem Hinweis · „--bibliothek“ (Zentrale: Bibliothek reparieren) ·
hängende Prüfung → Zeitgrenze, trotzdem Rückgabe 0 · Meldung fürs Mischpult, Wache-Zeile, Diagnose-Bericht ·
Prüfung „Selbstheilung“ in „🩺 Alles prüfen“.
Aufruf: python3 tests/selbstheilung_test.py"""
import glob
import hashlib
import io
import json
import os
import shutil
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
        if os.path.isfile(p) and n not in ("selbstheilung.log", "selbstheilung.json", ".bibliothek-stand.json"):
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
# 3b. Rettung ohne Zusatzwerkzeug (auf dem Zynthian gibt es kein sqlite3-Werkzeug, also kein .recover)
# ---------------------------------------------------------------------------------------------------------------
OHNE = {"ZS_SH_SQLITE3": ""}                                   # so tun, als fehlte das sqlite3-Werkzeug


def mixxx_bib(pfad, titel=400):
    """Bibliothek wie bei Mixxx: AUTOINCREMENT, UNIQUE, CHECK, Index, zweite Tabelle"""
    for p in [pfad] + glob.glob(pfad + "-*"):
        if os.path.exists(p):
            os.remove(p)
    con = sqlite3.connect(pfad)
    con.execute("CREATE TABLE library (id INTEGER PRIMARY KEY AUTOINCREMENT, artist TEXT, title TEXT, location INTEGER UNIQUE, "
                "rating INTEGER DEFAULT 0 CHECK (rating >= 0))")
    con.execute("CREATE INDEX ix ON library(title)")
    con.execute("CREATE TABLE cues (id INTEGER PRIMARY KEY, track_id INTEGER NOT NULL, position INTEGER)")
    con.executemany("INSERT INTO library (artist, title, location, rating) VALUES (?, ?, ?, ?)",
                    [(f"Künstler {i}", f"Titel {i} " + "x" * 300, i, i % 5) for i in range(titel)])
    con.executemany("INSERT INTO cues (track_id, position) VALUES (?, ?)", [(i, i * 10) for i in range(titel)])
    con.execute("PRAGMA user_version = 39")
    con.commit()
    con.close()


def seiten_von(pfad, name):
    """Blattseiten des B-Baums <name> (ohne dbstat – das fehlt manchem SQLite): vom Wurzelblatt aus ablaufen"""
    con = sqlite3.connect(pfad)
    wurzel = con.execute("SELECT rootpage FROM sqlite_master WHERE name = ?", (name,)).fetchone()[0]
    gr = con.execute("PRAGMA page_size").fetchone()[0]
    con.close()
    roh = lies(pfad)
    blaetter, offen = [], [wurzel]
    while offen:
        nr = offen.pop(0)
        o = (nr - 1) * gr + (100 if nr == 1 else 0)
        typ, zellen = roh[o], int.from_bytes(roh[o + 3:o + 5], "big")
        if typ in (10, 13):
            blaetter.append(nr)
            continue
        zeiger = o + 12
        for i in range(zellen):
            z = (nr - 1) * gr + int.from_bytes(roh[zeiger + 2 * i:zeiger + 2 * i + 2], "big")
            offen.append(int.from_bytes(roh[z:z + 4], "big"))
        offen.append(int.from_bytes(roh[o + 8:o + 12], "big"))
    return blaetter, gr


def quick(pfad):
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            return con.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error as e:
        return str(e)


u = neue_umgebung()
gesund(u)
db = os.path.join(u["MIXXX"], "mixxxdb.sqlite")

# a) kaputter Index: mit writable_schema passt der Index nicht mehr zur Tabelle („wrong # of entries in index“) → REINDEX
mixxx_bib(db)
con = sqlite3.connect(db)
con.execute("DROP INDEX ix")
con.execute("CREATE INDEX ix ON library(title) WHERE rating > 2")
con.execute("PRAGMA writable_schema = ON")
con.execute("UPDATE sqlite_master SET sql = 'CREATE INDEX ix ON library(title)' WHERE name = 'ix'")
con.commit()
con.close()
pruef("Index kaputt: quick_check meldet es", "wrong # of entries" in quick(db), quick(db))
rc, dauer, stand = lauf(u, **OHNE)
pruef("Index kaputt → REINDEX repariert, alle Titel, quick_check ok",
      quick(db) == "ok" and titel_zahl(db) == 400 and any("REINDEX" in t for t in stand["repariert"]), stand)
pruef("Index kaputt: Kopie der kaputten Fassung bleibt", len(glob.glob(db + ".kaputt-*[0-9]")) >= 1)

# b) „Rowid out of order“ wie am Gerät (Zellen eines Tabellenblatts vertauscht): REINDEX hilft nicht, VACUUM INTO schreibt
#    den Fehler mit – die Python-Rettung übernimmt alle Zeilen
mixxx_bib(db)
blaetter, gr = seiten_von(db, "library")
with open(db, "r+b") as f:
    o = (blaetter[3] - 1) * gr + 8
    f.seek(o)
    a, b = f.read(2), f.read(2)
    f.seek(o)
    f.write(b + a)
pruef("Rowid out of order: quick_check meldet es", "out of order" in quick(db), quick(db))
rc, dauer, stand = lauf(u, **OHNE)
con = sqlite3.connect(db)
pruef("Rowid out of order → Python-Rettung, alle 400 Titel, alle Cues, quick_check ok",
      quick(db) == "ok" and titel_zahl(db) == 400 and con.execute("SELECT count(*) FROM cues").fetchone()[0] == 400
      and any("Zeile für Zeile" in t for t in stand["repariert"]), stand)
pruef("Python-Rettung: Schema, AUTOINCREMENT-Zähler und user_version übernommen",
      con.execute("SELECT seq FROM sqlite_sequence WHERE name = 'library'").fetchone()[0] >= 400
      and con.execute("SELECT count(*) FROM sqlite_master WHERE name = 'ix'").fetchone()[0] == 1
      and con.execute("PRAGMA user_version").fetchone()[0] == 39)
con.close()

# c) Datenseite zerstört („database disk image is malformed“): lesbare Zeilen um die Seite herum retten
mixxx_bib(db)
blaetter, gr = seiten_von(db, "library")
with open(db, "r+b") as f:
    f.seek((blaetter[5] - 1) * gr)
    f.write(b"\x5a" * gr)
rc, dauer, stand = lauf(u, **OHNE)
n = titel_zahl(db) if quick(db) == "ok" else -1
pruef(f"Datenseite zerstört → Python-Rettung übernimmt die lesbaren Zeilen ({n} von 400), quick_check ok",
      quick(db) == "ok" and 300 <= n < 400 and any("Lesefehler" in t for t in stand["repariert"]), stand)
pruef("Datenseite zerstört: Meldung nennt „von 400“", any("von 400" in t for t in stand["repariert"]), stand)
pruef("Datenseite zerstört: auch die Titel hinter der kaputten Seite sind da", sqlite3.connect(db).execute(
    "SELECT count(*) FROM library WHERE id > 390").fetchone()[0] == 10)

# d) gibt es eine heile Bibliotheks-Sicherung mit mehr Titeln, kommt sie zurück
bib_sich = os.path.join(u["DJ"], ".bibliothek-sicherungen")
os.makedirs(bib_sich, exist_ok=True)
mixxx_bib(os.path.join(bib_sich, "mixxxdb-2026-12-03.sqlite"), 450)
mixxx_bib(db)
with open(db, "r+b") as f:
    f.seek((blaetter[5] - 1) * gr)
    f.write(b"\x5a" * gr)
rc, dauer, stand = lauf(u, **OHNE)
pruef("Bibliotheks-Sicherung mit mehr Titeln → sie kommt zurück", titel_zahl(db) == 450
      and any("mixxxdb-2026-12-03.sqlite" in t for t in stand["repariert"]), stand)
shutil.rmtree(bib_sich)

# e) ganz zerstört (Schema-Seite kaputt, keine Sicherung): Bibliothek bleibt unverändert, klarer Hinweis
mixxx_bib(db)
with open(db, "r+b") as f:
    f.seek(100)
    f.write(b"\x5a" * 3996)
vorher_db = lies(db)
rc, dauer, stand = lauf(u, **OHNE)
pruef("ganz zerstört: Rückgabe 0, Bibliothek unverändert", rc == 0 and lies(db) == vorher_db)
pruef("ganz zerstört: klarer Hinweis (nicht zu retten, unverändert, keine Sicherung, Kopie)",
      any("nicht zu retten" in t and "unverändert" in t and "keine Sicherung da" in t and ".kaputt-" in t
          for t in stand["probleme"]), stand)
pruef("ganz zerstört: keine Zwischendateien übrig", not glob.glob(db + ".heil*") and not glob.glob(db + ".sicherung*"))

# f) „--bibliothek“ (Zentrale → Bibliothek reparieren): Fortschritt, Rückgabe, nur Bibliotheks-Teil im Ergebnis ersetzt
SH_ENV = dict(os.environ, ZS_MEIN=u["MEIN"], ZS_SH_RUN=os.path.join(u["T"], "run"), ZS_SH_TMP=os.path.join(u["T"], "tmp"),
              ZS_DIAG_ORDNER=u["DIAG"], ZS_GH_WACHE=os.path.join(u["DATEN"], "wache.log"), ZS_SICHERUNGEN=u["SICH"],
              ZS_SH_MIXXX_LAEUFT="0", ZS_SH_SQLITE3="")


def reparieren(**mehr):
    r = subprocess.run([sys.executable, SKRIPT, "--bibliothek"], env=dict(SH_ENV, **mehr), capture_output=True, text=True,
                       timeout=120)
    with open(os.path.join(u["DATEN"], "selbstheilung.json")) as f:
        return r, json.load(f)


for p in glob.glob(db + ".kaputt-*") + [os.path.join(u["DATEN"], ".selbstheilung-meldung")]:
    os.remove(p)
schreib(os.path.join(u["DATEN"], "selbstheilung.json"), json.dumps(
    {"zeit": 1, "repariert": ["pads.json war leer"], "probleme": ["Mixxx-Bibliothek kaputt – alt"], "hinweise": [],
     "zeitgrenze": False}))
mixxx_bib(db)
blaetter, gr = seiten_von(db, "library")
with open(db, "r+b") as f:
    f.seek((blaetter[2] - 1) * gr)
    f.write(b"\x5a" * gr)
r, st_ = reparieren(ZS_SH_MIXXX_LAEUFT="1")
pruef("--bibliothek, Mixxx läuft: Rückgabe 1, nichts angefasst, Grund genannt", r.returncode == 1
      and quick(db) != "ok" and "Mixxx läuft" in r.stdout and not glob.glob(db + ".kaputt-2*"), r.stdout[-400:])
r, st_ = reparieren()
pruef("--bibliothek: repariert, Rückgabe 0, Fortschritt als SCHRITT-Zeilen", r.returncode == 0 and quick(db) == "ok"
      and "SCHRITT 5/6" in r.stdout and "library:" in r.stdout, r.stdout[-600:])
pruef("--bibliothek: altes Bibliotheks-Problem ersetzt, anderes bleibt, als Reparatur vermerkt",
      st_.get("art") == "bibliothek" and "pads.json war leer" in st_["repariert"] and not st_["probleme"]
      and any("Zeile für Zeile" in t for t in st_["repariert"]), st_)
pruef("--bibliothek: keine Meldung fürs Mischpult", not os.path.exists(os.path.join(u["DATEN"], ".selbstheilung-meldung")))
r, st_ = reparieren()
pruef("--bibliothek: heile Bibliothek → „unversehrt“, Rückgabe 0", r.returncode == 0 and "unversehrt" in r.stdout, r.stdout[-300:])
schreib(db, b"x" * 5000)
r, st_ = reparieren()
pruef("--bibliothek: nicht zu retten → Rückgabe 1, Datei bleibt", r.returncode == 1 and lies(db) == b"x" * 5000
      and st_["probleme"], r.stdout[-300:])

# ---------------------------------------------------------------------------------------------------------------
# 3c. Bibliothek plötzlich klein/leer (Mixxx legte eine neue an) → deutlich melden, alte Fassung übernehmen,
#     vor dem Mixxx-Start nie still eine leere Bibliothek
# ---------------------------------------------------------------------------------------------------------------
MUSIK = None


def mixxx_echt(pfad, nummern, musik):
    """Bibliothek mit den Mixxx-Tabellen (Pfade, Titel, Cues, Kisten, Playlists, Ordner); Titel i liegt in musik/i.mp3"""
    for p in [pfad] + glob.glob(pfad + "-*"):
        if os.path.exists(p):
            os.remove(p)
    con = sqlite3.connect(pfad)
    con.executescript("""
      CREATE TABLE track_locations (id INTEGER PRIMARY KEY AUTOINCREMENT, location VARCHAR(512) UNIQUE, filename VARCHAR(512),
        directory VARCHAR(512), filesize INTEGER, fs_deleted INTEGER, needs_verification INTEGER);
      CREATE TABLE library (id INTEGER PRIMARY KEY AUTOINCREMENT, artist TEXT, title TEXT, location INTEGER, rating INTEGER DEFAULT 0,
        bpm FLOAT, key TEXT, timesplayed INTEGER DEFAULT 0, last_played_at DATETIME, datetime_added DATETIME, mixxx_deleted INTEGER);
      CREATE TABLE cues (id INTEGER PRIMARY KEY AUTOINCREMENT, track_id INTEGER NOT NULL, type INTEGER, position INTEGER,
        length INTEGER, hotcue INTEGER, label TEXT, color INTEGER);
      CREATE TABLE crates (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(48) UNIQUE NOT NULL, count INTEGER DEFAULT 0,
        show INTEGER DEFAULT 1);
      CREATE TABLE crate_tracks (crate_id INTEGER NOT NULL, track_id INTEGER NOT NULL, UNIQUE (crate_id, track_id));
      CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name VARCHAR(48), position INTEGER, hidden INTEGER DEFAULT 0,
        date_created DATETIME, date_modified DATETIME);
      CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER, track_id INTEGER, position INTEGER,
        pl_datetime_added DATETIME);
      CREATE TABLE directories (directory TEXT UNIQUE);
      CREATE TABLE settings (name TEXT UNIQUE NOT NULL, value TEXT);
    """)
    for i in nummern:
        ort = os.path.join(musik, f"{i}.mp3")
        tl = con.execute("INSERT INTO track_locations (location, filename, directory, filesize, fs_deleted, needs_verification) "
                         "VALUES (?, ?, ?, 1000, 0, 0)", (ort, f"{i}.mp3", musik)).lastrowid
        con.execute("INSERT INTO library (artist, title, location, rating, bpm, key, timesplayed, last_played_at, datetime_added, "
                    "mixxx_deleted) VALUES (?, ?, ?, 0, 0, '', 0, NULL, '2026-12-04', 0)", (f"Künstler {i}", f"Titel {i} " + "y" * 200, tl))
    con.execute("INSERT INTO directories (directory) VALUES (?)", (musik,))
    con.commit()
    con.close()


def tid(con, i):
    return con.execute("SELECT l.id FROM library l JOIN track_locations t ON l.location = t.id WHERE t.filename = ?",
                       (f"{i}.mp3",)).fetchone()[0]


u = neue_umgebung()
gesund(u)
db = os.path.join(u["MIXXX"], "mixxxdb.sqlite")
MUSIK = os.path.join(u["DJ"], "MUSIK gekauft")
for i in range(61):
    schreib(os.path.join(MUSIK, f"{i}.mp3"), b"ID3")
# die alte, volle Bibliothek: 60 Titel mit Sternen, BPM, Tonart, Hotcues, einer Kiste und zwei Playlists
mixxx_echt(db, range(60), MUSIK)
con = sqlite3.connect(db)
for i in range(60):
    t = tid(con, i)
    con.execute("UPDATE library SET rating = 1 + ? % 4, bpm = 120 + ?, key = 'Am', timesplayed = 3, last_played_at = '2026-12-01' "
                "WHERE id = ?", (i, i, t))
    con.execute("INSERT INTO cues (track_id, type, position, length, hotcue, label, color) VALUES (?, 1, 1000, 0, 0, 'Drop', 1)", (t,))
kiste = con.execute("INSERT INTO crates (name) VALUES ('Lieblinge')").lastrowid
for i in range(10):
    con.execute("INSERT INTO crate_tracks VALUES (?, ?)", (kiste, tid(con, i)))
set_ = con.execute("INSERT INTO Playlists (name, position, hidden) VALUES ('Set Freitag', 1, 0)").lastrowid
autodj = con.execute("INSERT INTO Playlists (name, position, hidden) VALUES ('Auto DJ', 0, 1)").lastrowid
for n_, i in enumerate((50, 51, 52, 53, 54)):
    con.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (?, ?, ?)", (set_, tid(con, i), n_ + 1))
for n_, i in enumerate((40, 41, 42)):
    con.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (?, ?, ?)", (autodj, tid(con, i), n_ + 1))
con.commit()
con.close()
rc, dauer, stand = lauf(u, **OHNE)
pruef("Stand: heile Bibliothek → 60 Titel gemerkt", json.loads(lies(os.path.join(u["DJ"], ".bibliothek-stand.json")))["titel"] == 60
      and not stand["probleme"], stand)

# kaputt beiseitegelegt (wie am 4.12.), danach hat Mixxx eine neue, kleine Bibliothek: 20 alte Titel + 1 neuer
kopie = db + ".kaputt-20261204-013706"
os.replace(db, kopie)
blaetter, gr = seiten_von(kopie, "library")
with open(kopie, "r+b") as f:
    o = (blaetter[2] - 1) * gr + 8
    f.seek(o)
    a_, b_ = f.read(2), f.read(2)
    f.seek(o)
    f.write(b_ + a_)
mixxx_echt(db, list(range(20)) + [60], MUSIK)
con = sqlite3.connect(db)
con.execute("UPDATE library SET rating = 5 WHERE id = ?", (tid(con, 0),))          # seitdem neu bewertet – bleibt so
neues_set = con.execute("INSERT INTO Playlists (name, position, hidden) VALUES ('Set Freitag', 1, 0)").lastrowid
con.execute("INSERT INTO PlaylistTracks (playlist_id, track_id, position) VALUES (?, ?, 1)", (neues_set, tid(con, 60)))
con.commit()
con.close()
os.remove(os.path.join(MUSIK, "58.mp3"))                                           # zwei Dateien gibt es nicht mehr
os.remove(os.path.join(MUSIK, "59.mp3"))
for p in glob.glob(os.path.join(u["DATEN"], ".selbstheilung-meldung")):
    os.remove(p)
rc, dauer, stand = lauf(u, **OHNE)
pruef("viel kleiner: deutlich gemeldet (21 statt 60 Titel, nennt die weggelegte Fassung)",
      any("viel kleiner" in t and "21 statt 60" in t and "kaputt-20261204-013706" in t for t in stand["probleme"]), stand)
meldung = json.loads(lies(os.path.join(u["DATEN"], ".selbstheilung-meldung")))
pruef("viel kleiner: Meldung im Mischpult (⚠)", meldung["text"].startswith("⚠") and "kleiner" in meldung["text"], meldung)
g_ = None
sys.path.insert(0, os.path.join(HIER, "dj"))
import gesundheit as g_  # noqa: E402
g_.MIXXX_DB, g_.SELBSTHEILUNG = db, os.path.join(u["DATEN"], "selbstheilung.json")
g_._mixxx_laeuft = lambda: False
e = g_.pruef_mixxx_db()
pruef("Alles prüfen: nicht übernommene alte Fassung → gelb, Knopf „Alte Bibliothek retten und übernehmen“",
      e["stufe"] == "gelb" and e.get("knopf") == "uebernehmen", e)
pruef("Alles prüfen: Selbstheilungs-Zeile bietet ebenfalls „übernehmen“", g_.pruef_selbstheilung().get("knopf") == "uebernehmen",
      g_.pruef_selbstheilung())

UE_ENV = dict(os.environ, ZS_MEIN=u["MEIN"], ZS_SH_RUN=os.path.join(u["T"], "run"), ZS_SH_TMP=os.path.join(u["T"], "tmp"),
              ZS_DIAG_ORDNER=u["DIAG"], ZS_GH_WACHE=os.path.join(u["DATEN"], "wache.log"), ZS_SICHERUNGEN=u["SICH"],
              ZS_SH_MIXXX_LAEUFT="0", ZS_SH_SQLITE3="")


def sh(*args, **mehr):
    r = subprocess.run([sys.executable, SKRIPT, *args], env=dict(UE_ENV, **mehr), capture_output=True, text=True, timeout=120)
    with open(os.path.join(u["DATEN"], "selbstheilung.json")) as f:
        return r, json.load(f)


vorher_db = lies(db)
r, st_ = sh("--uebernehmen", ZS_SH_MIXXX_LAEUFT="1")
pruef("übernehmen, Mixxx läuft: Rückgabe 1, nichts geändert", r.returncode == 1 and lies(db) == vorher_db, r.stdout[-300:])
r, st_ = sh("--uebernehmen")
pruef("übernehmen: Rückgabe 0, Fortschritt", r.returncode == 0 and "SCHRITT 3/4" in r.stdout, r.stdout[-800:])
con = sqlite3.connect(db)
pruef("übernehmen: Ergebnis heil", con.execute("PRAGMA quick_check").fetchone()[0] == "ok")
pruef("übernehmen: 59 Titel (20 gleich + 1 neuer + 38 wieder angelegt, 2 ohne Datei übersprungen)",
      con.execute("SELECT count(*) FROM library").fetchone()[0] == 59, con.execute("SELECT count(*) FROM library").fetchone())
pruef("übernehmen: Titel über den Pfad abgeglichen, keine doppelten Pfade",
      con.execute("SELECT count(*) - count(DISTINCT location) FROM track_locations").fetchone()[0] == 0)
pruef("übernehmen: neuere Bewertung bleibt (5), leere Werte gefüllt (Sterne, BPM, Tonart)",
      con.execute("SELECT rating FROM library WHERE id = ?", (tid(con, 0),)).fetchone()[0] == 5
      and con.execute("SELECT rating, bpm, key FROM library WHERE id = ?", (tid(con, 7),)).fetchone() == (4, 127.0, "Am")
      and con.execute("SELECT bpm FROM library WHERE id = ?", (tid(con, 30),)).fetchone()[0] == 150.0)
pruef("übernehmen: Gespielt-Zähler übernommen (größerer Wert)",
      con.execute("SELECT timesplayed, last_played_at FROM library WHERE id = ?", (tid(con, 3),)).fetchone() == (3, "2026-12-01"))
pruef("übernehmen: Hotcues für alle 58 alten Titel mit Datei, keiner doppelt",
      con.execute("SELECT count(*) FROM cues WHERE hotcue = 0").fetchone()[0] == 58
      and con.execute("SELECT max(n) FROM (SELECT count(*) n FROM cues GROUP BY track_id, type, hotcue)").fetchone()[0] == 1)
k = con.execute("SELECT id FROM crates WHERE name = 'Lieblinge'").fetchone()
pruef("übernehmen: Kiste „Lieblinge“ angelegt, 10 Titel", k and con.execute(
    "SELECT count(*) FROM crate_tracks WHERE crate_id = ?", (k[0],)).fetchone()[0] == 10)
pruef("übernehmen: gefüllte Playlist bleibt wie sie ist, Auto-DJ kommt zurück (in Reihenfolge)",
      con.execute("SELECT count(*) FROM PlaylistTracks WHERE playlist_id = ?", (neues_set,)).fetchone()[0] == 1
      and [r_[0] for r_ in con.execute("SELECT t.filename FROM PlaylistTracks p JOIN Playlists l ON p.playlist_id = l.id "
                                        "JOIN library b ON p.track_id = b.id JOIN track_locations t ON b.location = t.id "
                                        "WHERE l.name = 'Auto DJ' ORDER BY p.position")] == ["40.mp3", "41.mp3", "42.mp3"])
pruef("übernehmen: Musik-Ordner nicht doppelt", con.execute("SELECT count(*) FROM directories").fetchone()[0] == 1)
con.close()
pruef("übernehmen: alte Fassung als übernommen markiert, jetzige Fassung liegt als vor-uebernahme-… bereit",
      os.path.exists(kopie + ".uebernommen") and glob.glob(db + ".vor-uebernahme-*") and os.path.exists(kopie))
pruef("übernehmen: Ergebnis vermerkt", any("übernommen" in t for t in st_["repariert"]) and not st_["probleme"], st_)
pruef("Alles prüfen: danach grün", g_.pruef_mixxx_db()["stufe"] == "gruen", g_.pruef_mixxx_db())
r, st_ = sh("--uebernehmen")
pruef("übernehmen: nichts mehr da → Rückgabe 1 mit klarem Grund", r.returncode == 1 and "keine weggelegte" in r.stdout, r.stdout[-300:])
rc, dauer, stand = lauf(u, **OHNE)
pruef("danach beim Start: keine Meldung mehr, Stand 59", not stand["probleme"]
      and json.loads(lies(os.path.join(u["DJ"], ".bibliothek-stand.json")))["titel"] == 59, stand)

r, st_ = sh("--vor-mixxx")
pruef("vor Mixxx: unveränderte heile Bibliothek wird nicht nochmal ganz geprüft (Mixxx startet schneller)",
      r.returncode == 0 and "SCHRITT 1/6" not in r.stdout and not st_["probleme"], r.stdout[-300:])
con = sqlite3.connect(db)
con.execute("UPDATE library SET rating = 2 WHERE id = 1")
con.commit()
con.close()
r, st_ = sh("--vor-mixxx")
pruef("vor Mixxx: geänderte Bibliothek wird geprüft", "SCHRITT 1/6" in r.stdout and not st_["probleme"], r.stdout[-300:])

# vor dem Mixxx-Start: Bibliothek fehlt, obwohl es vorher Titel gab → aus der Bibliotheks-Sicherung zurück, laut
bib_sich = os.path.join(u["DJ"], ".bibliothek-sicherungen")
os.makedirs(bib_sich, exist_ok=True)
shutil.copyfile(db, os.path.join(bib_sich, "mixxxdb-2026-12-04.sqlite"))
os.remove(db)
for p in glob.glob(os.path.join(u["DATEN"], ".selbstheilung-meldung")):
    os.remove(p)
r, st_ = sh("--vor-mixxx")
pruef("vor Mixxx: fehlende Bibliothek aus der Sicherung zurückgeholt, Rückgabe 0", r.returncode == 0 and os.path.isfile(db)
      and titel_zahl(db) == 59 and any("fehlte" in t for t in st_["repariert"]), r.stdout[-400:])
pruef("vor Mixxx: deutlich gemeldet (Mischpult)", "fehlte" in json.loads(lies(os.path.join(u["DATEN"], ".selbstheilung-meldung")))["text"])
# nichts zum Zurückholen → keine leere Bibliothek von uns, aber laut gemeldet
shutil.rmtree(bib_sich)
for p in glob.glob(db + "*"):
    os.remove(p)
r, st_ = sh("--vor-mixxx")
pruef("vor Mixxx: nichts zurückzuholen → deutlich gemeldet (Mixxx legt eine leere an), keine Datei von uns",
      r.returncode == 0 and not os.path.exists(db) and any("fehlt" in t and "leere" in t for t in st_["probleme"]), st_)
# erstes Einrichten (nie Titel gehabt): still
os.remove(os.path.join(u["DJ"], ".bibliothek-stand.json"))
r, st_ = sh("--vor-mixxx")
pruef("vor Mixxx: allererster Start ohne Bibliothek → keine Meldung", not st_["probleme"] or
      all("fehlt" not in t for t in st_["probleme"]), st_)
quelle_e = open(os.path.join(HIER, "dj", "dj-einrichten.py"), encoding="utf-8").read()
pruef("dj-einrichten: ruft vor jedem Mixxx-Start die Selbstheilung (--vor-mixxx) auf, als Erstes in main()",
      "--vor-mixxx" in quelle_e and quelle_e.index("bibliothek_waechter()", quelle_e.index("def main():")) <
      quelle_e.index("ton_einrichten(s)", quelle_e.index("def main():")))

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
schreib(g.SELBSTHEILUNG, json.dumps({"zeit": int(time.time()), "repariert": [], "probleme": ["Mixxx-Bibliothek kaputt: …"],
                                     "hinweise": [], "zeitgrenze": False}))
pruef("Alles prüfen: Bibliotheks-Problem beim Start → Knopf „Bibliothek reparieren“",
      g.pruef_selbstheilung().get("knopf") == "bibliothek", g.pruef_selbstheilung())
g.MIXXX_DB = os.path.join(u["T"], "bib.sqlite")
g._mixxx_laeuft = lambda: False
mixxx_bib(g.MIXXX_DB, 100)
pruef("Alles prüfen: heile Bibliothek grün, ohne Knopf", g.pruef_mixxx_db()["stufe"] == "gruen" and "knopf" not in g.pruef_mixxx_db())
blaetter, gr = seiten_von(g.MIXXX_DB, "library")
with open(g.MIXXX_DB, "r+b") as f:
    o = (blaetter[1] - 1) * gr + 8
    f.seek(o)
    a, b = f.read(2), f.read(2)
    f.seek(o)
    f.write(b + a)
e = g.pruef_mixxx_db()
pruef("Alles prüfen: beschädigte Bibliothek rot, mit Knopf „Bibliothek reparieren“",
      e["stufe"] == "rot" and e.get("knopf") == "bibliothek" and "Bibliothek reparieren" in e["tun"], e)
g.BIB_SICHERUNGEN = os.path.join(u["T"], "bib-sich")
pruef("Alles prüfen: noch keine Bibliotheks-Sicherung → grau (färbt die Ampel nicht)", g.pruef_bib_sicherung()["stufe"] == "grau",
      g.pruef_bib_sicherung())
os.makedirs(g.BIB_SICHERUNGEN)
schreib(os.path.join(g.BIB_SICHERUNGEN, "mixxxdb-2026-12-04.sqlite"), b"x")
pruef("Alles prüfen: frische Bibliotheks-Sicherung → grün", g.pruef_bib_sicherung()["stufe"] == "gruen", g.pruef_bib_sicherung())
schreib(os.path.join(g.BIB_SICHERUNGEN, "mixxxdb-2026-12-04.sqlite"), b"x", alter=5 * 86400)
pruef("Alles prüfen: Bibliotheks-Sicherung älter als 3 Tage → gelb", g.pruef_bib_sicherung()["stufe"] == "gelb")
pruef("Alles prüfen: Sicherungs-Prüfung eingetragen", any(k == "bibsicherung" for k, _, _, _ in g.PRUEFUNGEN))
html = open(os.path.join(HIER, "dj", "www", "zentrale.html"), encoding="utf-8").read()
pruef("Zentrale: Knopf „Bibliothek reparieren“ in Alles prüfen, startet den Notfall-Ablauf „bibliothek“",
      "data-gh-rep" in html and "Bibliothek reparieren" in html and "/api/notfall/los" in html)
import notfall  # noqa: E402
pruef("🛟 Notfall: Knopf „Mixxx-Bibliothek reparieren“ ruft selbstheilung.py --bibliothek",
      "bibliothek" in notfall.ABLAEUFE and "selbstheilung.py" in notfall.ABLAEUFE["bibliothek"]["skript"]
      and "--bibliothek" in notfall.ABLAEUFE["bibliothek"]["skript"])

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
