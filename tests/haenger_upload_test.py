#!/usr/bin/env python3
"""Upload der Hänger-Berichte (dj/diagnose-hochladen.py): nur echte Hänger (nicht „… _shutdown“ beim Programmende),
nur die neuen Einträge seit dem letzten Upload, höchstens einmal je 30 min gebündelt.
(Nacht-Dauertest 2026-12-04: 30 Uploads mit je ~4000 Zeilen, weil jeder Hänger die ganze haenger.log neu schickte.)

Aufruf (im Repo): python3 tests/haenger_upload_test.py   → Rückgabe 1, wenn etwas schiefging"""
import base64
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
TMP = tempfile.mkdtemp()
fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


spec = importlib.util.spec_from_file_location("diag", os.path.join(REPO, "dj", "diagnose-hochladen.py"))
diag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diag)


def eintrag(zeit, wo, ende="    → vorbei nach 1,8 s (wieder bedienbar ab x)\n\n"):
    return (f"2026-12-04 {zeit} HÄNGER Mischpult: Oberfläche steht seit 2,1 s · in {wo}\n"
            "  --- Tk-Hauptfaden (hängt hier, innerster Aufruf unten) ---\n      File \"x.py\", line 1, in y\n" + ende)


T0 = time.mktime(time.strptime("2026-12-04 08:00:00", "%Y-%m-%d %H:%M:%S"))
log = (eintrag("02:32:10", "__init__.py:1602 mainloop") + eintrag("02:49:32", "threading.py:1542 _shutdown", "")
       + eintrag("03:03:17", "__init__.py:1602 mainloop"))
text, stand = diag.haenger_neu(log, {}, jetzt=T0)
pruef("erster Upload: beide echten Hänger, der _shutdown-Eintrag fehlt",
      text and text.count(" HÄNGER ") == 2 and "_shutdown" not in text and "02:32:10" in text and "03:03:17" in text, text)
pruef("Merker: letzte gesendete Kopfzeit + Upload-Zeit", stand.get("@haenger.zuletzt") == "2026-12-04 03:03:17"
      and stand.get("@haenger.zeit") == int(T0), stand)
log2 = log + eintrag("08:05:00", "mischer.py:631 update_dynamic")
t2, s2 = diag.haenger_neu(log2, stand, jetzt=T0 + 600)
pruef("neuer Hänger 10 min später: noch nicht hochladen (Bündel: höchstens alle 30 min)", t2 is None and s2 is stand)
log3 = log2 + eintrag("08:20:00", "__init__.py:1602 mainloop") + eintrag("08:21:00", "threading.py:1542 _shutdown", "")
t3, s3 = diag.haenger_neu(log3, stand, jetzt=T0 + 1801)
pruef("nach 30 min: nur die beiden NEUEN echten Einträge, gebündelt in einer Datei",
      t3 and t3.count(" HÄNGER ") == 2 and "08:05:00" in t3 and "08:20:00" in t3 and "02:32:10" not in t3
      and "_shutdown" not in t3, t3)
t4, _ = diag.haenger_neu(log3, s3, jetzt=T0 + 7200)
pruef("nichts Neues: kein Upload", t4 is None)
laeuft = eintrag("10:00:00", "__init__.py:1602 mainloop", "")
t5, _ = diag.haenger_neu(log3 + laeuft, s3, jetzt=time.mktime(time.strptime("2026-12-04 10:00:30", "%Y-%m-%d %H:%M:%S")))
pruef("Hänger läuft noch (kein „vorbei“, jünger als 2 min): wartet", t5 is None)
t6, _ = diag.haenger_neu(log3 + laeuft, s3, jetzt=time.mktime(time.strptime("2026-12-04 10:05:00", "%Y-%m-%d %H:%M:%S")))
pruef("offener Eintrag nach 2 min: wird mitgeschickt", t6 and "10:00:00" in t6)
nur_ende = eintrag("11:00:00", "threading.py:1542 _shutdown", "")
pruef("nur _shutdown-Einträge: gar kein Upload", diag.haenger_neu(nur_ende * 3, {}, jetzt=T0)[0] is None)

# ---- ganzer Lauf gegen eine GitHub-Attrappe: jede Minute aufgerufen → genau ein Upload, Merker gespeichert
puts = []


class H(BaseHTTPRequestHandler):
    def do_PUT(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        puts.append((self.path, base64.b64decode(d["content"]).decode("utf-8")))
        self.send_response(201)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
konf = os.path.join(TMP, "diagnose.json")
json.dump({"repo": "x/y", "token": "github_pat_" + "a" * 30}, open(konf, "w"))
hl = os.path.join(TMP, "haenger.log")
open(hl, "w", encoding="utf-8").write(log)
env = dict(os.environ, ZS_DIAG_KONF=konf, ZS_DIAG_API=f"http://127.0.0.1:{srv.server_port}", ZS_DIAG_ORDNER=os.path.join(TMP, "o"),
           ZS_DIAG_SPERRE=os.path.join(TMP, "diag.lock"), ZS_DIAG_HAENGER=hl, ZS_AUFTRITT=os.path.join(TMP, "kein-auftritt"),
           ZS_DIAG_WURZEL=TMP, ZS_DIAG_WACHE=os.path.join(TMP, "wache.log"))
os.makedirs(env["ZS_DIAG_ORDNER"])
for i in range(3):
    with open(hl, "a", encoding="utf-8") as f:            # dazwischen kommen weitere Hänger und Programmenden dazu
        f.write(eintrag(f"0{4 + i}:00:00", "threading.py:1542 _shutdown", ""))
        if i:
            f.write(eintrag(f"0{4 + i}:30:00", "__init__.py:1602 mainloop"))
    r = subprocess.run([sys.executable, os.path.join(REPO, "dj", "diagnose-hochladen.py")], env=env, capture_output=True,
                       text=True, timeout=60)
hoch = [p for p in puts if "haenger-" in p[0]]
pruef("drei Aufrufe in Folge: genau ein Hänger-Upload (gebündelt)", len(hoch) == 1, [p[0] for p in puts])
pruef("Upload enthält nur echte Hänger", hoch and "_shutdown" not in hoch[0][1] and hoch[0][1].count(" HÄNGER ") == 2,
      hoch[0][1][:300] if hoch else r.stdout + r.stderr)
m = json.load(open(os.path.join(env["ZS_DIAG_ORDNER"], ".hochgeladen.json"), encoding="utf-8"))
pruef("Merker steht in .hochgeladen.json", m.get("@haenger.zuletzt") == "2026-12-04 03:03:17" and m.get("@haenger.zeit"), m)
# ---- „Alles senden“: große Dateien kommen GANZ an (in Stücken) – vorher nur das Ende, und danach wurde die Datei auf dem
# Gerät geleert (8.12.2026: Wache-Protokoll 11:29–15:02 verloren). Über ZS_DIAG_JE_DATEI_MAX: nur das Ende, Datei bleibt.
puts.clear()
wache = env["ZS_DIAG_WACHE"]
zeilen = [f"2026-12-08 {11 + i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d} strom=0x50000 temp=36.2'C zeile {i:06d} " + "x" * 60 + "\n"
          for i in range(8000)]
open(wache, "w", encoding="utf-8").write("".join(zeilen))
# dieselbe Datei liegt als Kopie im Diagnose-Ordner (wache-bis-….txt) – darf nur einmal mitgehen (8.12.2026: doppelt je ~1 MB)
open(os.path.join(env["ZS_DIAG_ORDNER"], "wache-bis-2026-12-08_20-47.txt"), "w", encoding="utf-8").write("".join(zeilen))
os.utime(os.path.join(env["ZS_DIAG_ORDNER"], "wache-bis-2026-12-08_20-47.txt"), (time.time() + 5, time.time() + 5))
riesig = os.path.join(TMP, "zynsimple", "riesig.log")
os.makedirs(os.path.dirname(riesig), exist_ok=True)
open(riesig, "w", encoding="utf-8").write("anfang\n" + "y" * 1_300_000 + "\nende\n")
env2 = dict(env, ZS_DIAG_JE_DATEI_MAX=str(1_100_000))
r = subprocess.run([sys.executable, os.path.join(REPO, "dj", "diagnose-hochladen.py"), "--alles"], env=env2, capture_output=True,
                   text=True, timeout=120)
teile = sorted((p, t) for p, t in puts if "/alles-" in p and "/teil-" in p)
alles = "".join(t for _, t in teile)
inh = next((t for p, t in puts if p.endswith("/inhalt.txt")), "")
pruef("Alles senden: jede Zeile des großen Wache-Protokolls kommt an (nichts „nur das Ende“)",
      all(f"zeile {i:06d} " in alles for i in (0, 1, 3999, 7999)) and alles.count(" zeile ") == 8000, r.stdout[-300:] + r.stderr[-300:])
pruef("Alles senden: großes Protokoll in Stücken, im Inhalt mit „Stück n/m“ verzeichnet",
      "Wache/wache.log · Stück 1/" in inh and all(len(t.encode()) <= 900 * 1024 for _, t in teile), inh[:400])
pruef("Alles senden: ganz gesendetes Protokoll wird danach geleert", os.path.getsize(wache) == 0)
pruef("Alles senden: gleicher Inhalt (Kopie im Diagnose-Ordner) geht nur einmal mit, im Inhalt als Verweis",
      "gleicher Inhalt wie" in inh and alles.count("zeile 003999 ") == 1, inh[:600])
pruef("Alles senden: die Kopie gilt als gesendet und wird aufgeräumt",
      not os.path.exists(os.path.join(env["ZS_DIAG_ORDNER"], "wache-bis-2026-12-08_20-47.txt")))
pruef("Alles senden: Datei über der Grenze → nur das Ende gesendet und auf dem Gerät NICHT angefasst",
      "ende" in alles and "anfang" not in alles and os.path.getsize(riesig) > 1_300_000)
srv.shutdown()

print("\nHänger-Upload-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
