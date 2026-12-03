#!/usr/bin/env python3
"""Absturz-Titel (dj/absturz_titel.py): Titel, bei deren Analyse Mixxx abstürzt, werden erkannt, nach zwei Abstürzen
ohne Neukodieren neu geschrieben und – stürzt es weiter ab – in Mixxx ausgeblendet. Ohne Zynthian, ohne Mixxx."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

T = tempfile.mkdtemp(prefix="absturz-titel-")
os.environ.update(ZS_DJ_DATEN=T, ZS_MIXXX_DB=os.path.join(T, "mixxxdb.sqlite"), ZS_ABSTURZ_TITEL=os.path.join(T, "liste.json"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dj"))
import absturz_titel as at  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


MUSIK = os.path.join(T, "MUSIK gekauft", "Cosmo")
os.makedirs(MUSIK)
DATEI = os.path.join(MUSIK, "03 Marvellous Clouds.mp3")
if shutil.which("ffmpeg"):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "libmp3lame",
                    "-b:a", "128k", DATEI], check=True)
else:
    open(DATEI, "wb").write(b"\xff\xfb" + bytes(4000))

con = sqlite3.connect(at.DB)
con.executescript("""
CREATE TABLE track_locations (id INTEGER PRIMARY KEY, location TEXT, fs_deleted INTEGER DEFAULT 0);
CREATE TABLE library (id INTEGER PRIMARY KEY, location INTEGER, title TEXT, mixxx_deleted INTEGER DEFAULT 0);
CREATE TABLE crates (id INTEGER PRIMARY KEY, name TEXT, count INTEGER, show INTEGER, locked INTEGER, autodj_source INTEGER);
CREATE TABLE crate_tracks (crate_id INTEGER, track_id INTEGER, UNIQUE(crate_id, track_id));
""")
con.execute("INSERT INTO track_locations (id, location) VALUES (7, ?)", (DATEI,))
con.execute("INSERT INTO library (id, location, title) VALUES (441, 7, 'Marvellous Clouds')")
con.commit()
con.close()


def bericht(name, log):
    p = os.path.join(T, name)
    with open(p, "w") as f:
        f.write("Mixxx unerwartet beendet: …\n--- Aufrufliste (gdb) ---\n#0 ?? ()\n--- mixxx.log (Ende) ---\n" + log)
    return p


# so sah es in den echten Berichten aus (Dauertest 2./3.12.)
LOG_ID = """00:33:46.813 Info [CachingReaderWorker 1] SoundSourceMp3 - Recoverable MP3 header decoding error: lost synchronization 1045
00:33:46.822 Debug [Main] TrackAnalysisScheduler - Resuming
00:33:46.822 Debug [Main] AnalyzerThread - Enqueueing next track 441
00:33:46.822 Debug [AnalyzerThread 0 #1] AnalyzerThread - Dequeued next track 441
"""
LOG_PFAD = f"""23:42:44.339 Debug [AnalyzerThread 0 #2] AnalyzerThread - Analyzing "{DATEI}"
23:42:44.339 Debug [AnalyzerThread 0 #2] SoundSourceMp3 - Skipping MP3 Info Frame: "Info"
23:42:44.341 Info [AnalyzerThread 0 #2] SoundSourceMp3 - Recoverable MP3 header decoding error: lost synchronization 1045
"""
LOG_ANDERS = "16:42:22.259 Debug [Main] MissingTableModel(0x5556235de1f0) select() returned 1138 results in 8 ms\n"

pruef("Titel-Nummer im Log erkannt", at.im_log(LOG_ID) == ("id", "441"))
pruef("Pfad im Log erkannt", at.im_log(LOG_PFAD) == ("pfad", DATEI))
pruef("ohne Analyse am Ende: kein Verdacht", at.im_log(LOG_ANDERS) is None)
pruef("Analyse lange vorher: kein Verdacht", at.im_log(LOG_ID + "x\n" * 20) is None)

b1 = bericht("b1.txt", LOG_ID)
z = at.merken(b1)
pruef("1. Absturz: Nummer 441 → Pfad aus der Bibliothek", DATEI in z and at.laden()[DATEI]["abstuerze"] == 1)
pruef("… und steht im Bericht", "Absturz-Titel" in open(b1).read())
pruef("1 Absturz: noch nichts tun", at.pflegen() == [])
at.merken(bericht("b2.txt", LOG_PFAD))
at.merken(bericht("b3.txt", LOG_ANDERS))
pruef("anderer Absturz zählt nicht mit", at.laden()[DATEI]["abstuerze"] == 2)
vorher = open(DATEI, "rb").read()
getan = at.pflegen()
if shutil.which("ffmpeg"):
    pruef("2 Abstürze: Datei neu geschrieben, Original im Papierkorb", getan and "neu geschrieben" in getan[0]
          and os.path.exists(os.path.join(at.PAPIERKORB, os.path.basename(DATEI)))
          and open(os.path.join(at.PAPIERKORB, os.path.basename(DATEI)), "rb").read() == vorher)
    pruef("Zähler beginnt neu, Titel bleibt sichtbar",
          at.laden()[DATEI]["abstuerze"] == 0 and not sqlite3.connect(at.DB).execute(
              "SELECT mixxx_deleted FROM library WHERE id=441").fetchone()[0])
    at.merken(b1)
    at.merken(b1)
getan = at.pflegen()
con = sqlite3.connect(at.DB)
pruef("stürzt weiter ab: ausgeblendet und in der Kiste „⚠ Absturz-Titel“",
      con.execute("SELECT mixxx_deleted FROM library WHERE id=441").fetchone()[0] == 1
      and con.execute("SELECT c.count FROM crates c WHERE c.name=?", (at.KISTE,)).fetchone()[0] == 1)
pruef("Liste merkt sich das", at.laden()[DATEI]["ausgeblendet"] and at.pflegen() == [])
pruef("liste als JSON", json.loads(subprocess.run([sys.executable, at.__file__, "liste"], capture_output=True, text=True,
                                                  env=os.environ).stdout)[DATEI]["ausgeblendet"])
shutil.rmtree(T)
print("Absturz-Titel: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
