#!/usr/bin/env python3
"""Prüft „Stems am PC“ von Ende zu Ende ohne PC und ohne Demucs: die Zentrale vergibt Titel, das PC-Programm
(dj/pc/zynstems.py im Probe-Modus) holt einen, liefert vier Spuren ab, der Stem-Dienst baut daraus die Datei.
Dazu: Pausen-Regeln, Reservierungen, Aufräumen, und dass der Zynthian nicht selbst rechnet, solange der PC da ist."""
import json
import os
import subprocess
import sys
import tempfile
os.environ.setdefault("ZS_STEMS_LISTE", os.path.join(tempfile.mkdtemp(), "stems-liste.json"))   # nie die echte Liste
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp()
os.environ.update(ZS_MEIN=os.path.join(T, "mein"), ZS_SICHERUNGEN=os.path.join(T, "mein", "sicherungen"),
                  ZS_STEMS_PC=os.path.join(T, "pc-eingang"), ZS_STEMS_PC_AKTIV=os.path.join(T, "pc-aktiv"),
                  ZS_AUFTRITT=os.path.join(T, "auftritt"), ZS_SPIELT=os.path.join(T, "spielt"),
                  ZS_HAND_PAUSE=os.path.join(T, "hand-pause"), ZS_STEMS_GEMERKT=os.path.join(T, "gemerkt.json"),
                  ZS_STEMS_VENV=os.path.join(T, "kein-venv"), ZS_BANDCAMP=os.path.join(T, "bc"))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import speicher  # noqa: E402
import zentrale as z  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


sp = z.stems_pc
a = sp.arbeiter()
M = os.path.join(T, "MUSIK gekauft")
a.DATEN, a.MUSIK, a.AUSGABE, a.EINGANG, a.DB = T, M, os.path.join(M, "Stems"), os.path.join(M, "Stems erzeugen"), os.path.join(T, "keine.db")
a.STATUS = sp.STATUS = os.path.join(T, "stems.json")
os.makedirs(a.EINGANG)
for n in ("Erster.mp3", "Zweiter.flac"):
    with open(os.path.join(a.EINGANG, n), "wb") as f:
        f.write(b"x" * (3000 if n[0] == "E" else 5000))
speicher._mixxx_laeuft = lambda: False
z.ZS_JSON = os.path.join(T, "zs.json")
gestartet = []


def aufruf(cmd, **k):                                    # subprocess ist für Zentrale und Stem-Dienst dasselbe Modul
    if "is-active" in cmd or cmd[0] == "pgrep":
        return 3                                         # kein Programm läuft
    gestartet.append(cmd)
    return 0


z.subprocess.call = aufruf
srv = ThreadingHTTPServer(("127.0.0.1", 0), z.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ADR = f"127.0.0.1:{srv.server_port}"


def get(p):
    with urllib.request.urlopen(f"http://{ADR}{p}") as r:
        return r.read()


# ---- das Programm liegt bereit ----
pruef("PC-Programm wird ausgeliefert", b"Zynthian-Stems" in get("/pc/zynstems.py"))
cmd = get("/pc/lauf.cmd")
pruef("Einrichtung: Windows-Zeilenenden, nur ASCII, Marke richtig geschrieben", b"\r\n" in cmd and b"\n" not in cmd.replace(b"\r\n", b"")
      and all(c < 128 for c in cmd) and b">umgebung.ok echo %SOLL%" in cmd)
st = get("/starter/stems").decode()
pruef("Starter kennt die Adresse des Zynthian und holt das Programm von dort", f'set "ADR={ADR}"' in st and "/pc/lauf.cmd" in st)
pruef("PC-Version wird gemeldet", sp.version() == "4")

# ---- Pausen: der PC bekommt nichts ----
open(a.AUFTRITT, "w").close()
pruef("Auftritts-Modus → Pause", "Auftritts-Modus" in sp.naechster("pc")["pause"])
os.remove(a.AUFTRITT)
with open(a.HAND_PAUSE, "w") as f:
    f.write("0")
pruef("von Hand pausiert → Pause", "pausiert" in sp.naechster("pc")["pause"])
os.remove(a.HAND_PAUSE)
open(a.SPIELT, "w").close()
pruef("es wird gespielt → Pause", "gespielt" in sp.naechster("pc")["pause"])
os.remove(a.SPIELT)
pruef("bei Pause wird nichts reserviert", not sp.auftraege())

# ---- der Zynthian rechnet nicht selbst, solange der PC da ist ----
pruef("PC meldet sich → aktiv", sp.aktiv() and a.pc_aktiv() and sp.stand()["wer"] == "pc")
alt = time.time() - 1000
os.utime(sp.AKTIV, (alt, alt))
pruef("PC länger still → nicht mehr aktiv", not sp.aktiv() and not a.pc_aktiv())

# ---- von Ende zu Ende mit dem echten PC-Programm (Probe-Modus): holt im Voraus, liefert je Titel EINE fertige Datei ----
pc_ordner = os.path.join(T, "pc")
os.makedirs(pc_ordner)
for n in ("zynstems.py", "stemdatei.py"):
    with open(os.path.join(pc_ordner, n), "wb") as f:
        f.write(get("/pc/" + n))
umg = dict(os.environ, ZS_STEMS_PROBE="1", ZS_STEMS_EINMAL="1", PYTHONIOENCODING="utf-8")
r = subprocess.run([sys.executable, os.path.join(pc_ordner, "zynstems.py"), ADR], capture_output=True, text=True, env=umg, timeout=90)
auf = sp.auftraege()
pruef("PC-Programm: beide Titel geholt, getrennt und als fertige Stem-Dateien abgeliefert", r.returncode == 0 and r.stdout.count("✓") == 2
      and len(auf) == 2 and all(x["fertig"] for x in auf.values())
      and all(sorted(os.listdir(os.path.join(sp.EINGANG, h))) == ["auftrag.json", "fertig", "stem.mp4"] for h in auf))
pruef("abgeliefert: der Stem-Dienst wird angestoßen", any("zynsimple-stems" in c for c in gestartet))
pruef("PC merkt sich die Adresse, keine Arbeitsreste", json.load(open(os.path.join(pc_ordner, "einstellung.json")))["adresse"] == ADR
      and not os.listdir(os.path.join(pc_ordner, "arbeit")))
pruef("mehr gibt es nicht", sp.naechster("pc")["auftrag"] is None)
pruef("nur melden: hält den PC aktiv, reserviert nichts", sp.naechster("pc", nur_melden=True)["auftrag"] is None and sp.aktiv())

# ---- der Stem-Dienst legt die fertigen Dateien nur noch ab (kein Rechnen, kein ffmpeg) ----
a.stem_packen = lambda *x: (_ for _ in ()).throw(RuntimeError("darf hier nicht gebraucht werden"))
a.schreiben = lambda **k: None
a.fehler_melden = lambda *x, **k: None
erledigt = []
pruef("zwei Lieferungen abgelegt, dann ist nichts mehr da", a.pc_eingang_abarbeiten(erledigt) and a.pc_eingang_abarbeiten(erledigt)
      and not a.pc_eingang_abarbeiten(erledigt))
g = a.gemerkt()
pruef("Stem-Dateien liegen im Stems-Ordner, Titel sind erledigt (vom PC)", sorted(os.listdir(a.AUSGABE)) == ["Erster.stem.mp4", "Zweiter.stem.mp4"]
      and len(g) == 2 and all(x.get("pc") and "fehler" not in x for x in g.values()))
pruef("Originale aus dem Eingang weg, Lieferungen aufgeräumt", not os.listdir(a.EINGANG) and not sp.auftraege())

# ---- ältere PC-Fassung (vier einzelne Spuren) geht weiter: der Zynthian baut dann selbst ----
for n in ("Dritter.mp3", "Vierter.flac"):
    with open(os.path.join(a.EINGANG, n), "wb") as f:
        f.write(b"y" * 4000)
n1 = sp.naechster("pc")
h = n1["auftrag"]
for spur in sp.SPUREN:
    req = urllib.request.Request(f"http://{ADR}/api/stems/pc/spur?auftrag={h}&spur={spur}", data=b"fLaC123", method="PUT")
    letzte = json.loads(urllib.request.urlopen(req).read())
gepackt = []
a.stem_packen = lambda quelle, spuren: gepackt.append([os.path.basename(s) for s in spuren]) or a.ziel_fuer(quelle)
pruef("vier Spuren = Lieferung; der Zynthian baut sie zusammen", letzte["fertig"] and a.pc_eingang_abarbeiten(erledigt)
      and gepackt == [["drums.flac", "bass.flac", "other.flac", "vocals.flac"]])
n2 = sp.naechster("pc")
try:
    urllib.request.urlopen(urllib.request.Request(f"http://{ADR}/api/stems/pc/stem?auftrag={n2['auftrag']}", data=b"das ist kein mp4", method="PUT"))
    pruef("Unsinn statt Stem-Datei abgelehnt", False)
except urllib.error.HTTPError as e:
    pruef("Unsinn statt Stem-Datei abgelehnt", e.code == 400 and not sp.auftraege()[n2["auftrag"]]["fertig"])

# ---- unvollständige Lieferung, Abgeben, Aufräumen ----
h2 = n2["auftrag"]
req = urllib.request.Request(f"http://{ADR}/api/stems/pc/spur?auftrag={h2}&spur=drums", data=b"fLaC123", method="PUT")
pruef("eine Spur allein ist noch keine Lieferung", json.loads(urllib.request.urlopen(req).read())["fertig"] is False)
for unsinn in (f"auftrag={h2}&spur=../boese", "auftrag=../../etc&spur=drums", "auftrag=0000000000000000&spur=drums"):
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://{ADR}/api/stems/pc/spur?{unsinn}", data=b"x", method="PUT"))
        pruef(f"Unsinn abgelehnt ({unsinn[:24]})", False)
    except urllib.error.HTTPError as e:
        pruef(f"Unsinn abgelehnt ({unsinn[:24]})", e.code == 400)
req = urllib.request.Request(f"http://{ADR}/api/stems/pc/abgeben", data=json.dumps({"auftrag": h2, "grund": "kaputt"}).encode(),
                             headers={"Content-Type": "application/json"})
urllib.request.urlopen(req)
pruef("abgegebener Titel ist wieder frei", not sp.auftraege() and sp.naechster("pc")["auftrag"] == h2)
d = os.path.join(sp.EINGANG, h2, "auftrag.json")
j = json.load(open(d))
j["t"] -= sp.RESERVIERT_S + 10
json.dump(j, open(d, "w"))
sp.aufraeumen()
pruef("Reservierung ohne Lieferung verfällt", not sp.auftraege())
n3 = sp.naechster("pc")
with open(os.path.join(a.EINGANG, os.path.basename(sp.quelle(n3["auftrag"]))), "wb") as f:
    f.write(b"neu" * 999)
try:
    get("/api/stems/pc/quelle?auftrag=" + n3["auftrag"])
    pruef("geänderter Titel wird nicht mehr ausgeliefert", False)
except urllib.error.HTTPError as e:
    pruef("geänderter Titel wird nicht mehr ausgeliefert", e.code == 400 and not sp.auftraege())
for f_ in os.listdir(a.EINGANG):
    os.remove(os.path.join(a.EINGANG, f_))

# ---- gemeinsamer Bauplan: PC und Zynthian benutzen denselben Code für die Stem-Datei ----
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("stemdatei_pc", os.path.join(pc_ordner, "stemdatei.py"))
sd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sd)
probe = os.path.join(T, "probe.mp4")
moov = b"\x00\x00\x00\x10moov" + b"\x00\x00\x00\x08free"
with open(probe, "wb") as f:
    f.write(b"\x00\x00\x00\x10ftypM4A \x00\x00\x00\x00" + b"\x00\x00\x00\x0cmdat1234" + moov)
sd.manifest_einfuegen(probe)
roh = open(probe, "rb").read()
pruef("Verzeichnis mit Spurnamen und Farben hängt an der Datei (ohne Blau)", b"udta" in roh and b'"name":"Melodie"' in roh and b'"name":"Drums"' in roh
      and a.stemdatei.STEMS == sd.STEMS and a.DEMUCS_NAMEN == list(sp.SPUREN))
vorn = os.path.join(T, "vorn.mp4")
ton = b"\x00\x00\x00\x0cmdat1234"
with open(vorn, "wb") as f:
    f.write(b"\x00\x00\x00\x10ftypM4A \x00\x00\x00\x00" + moov + ton)
sd.manifest_einfuegen(vorn)
roh = open(vorn, "rb").read()
kisten_ = [(b[0], b[1]) for b in sd.boxen(roh, 0, len(roh))]
pruef("moov am Dateianfang: wandert ans Ende, der Ton bleibt an seiner Stelle", [k for k, _ in kisten_] == ["ftyp", "free", "mdat", "moov"]
      and roh.index(ton) == 16 + len(moov) and b'"name":"Vocals"' in roh[kisten_[-1][1]:])
cmd = sd.ffmpeg_befehl(["ffmpeg"], "q.mp3", ["a", "b", "c", "d"], "z.mp4")
pruef("fünf Tonspuren: Original zuerst, dann die vier Spuren", cmd.count("-i") == 5 and cmd[cmd.index("-map") + 1] == "0:a:0" and cmd[-1] == "z.mp4")

# ---- rechnet der Zynthian gerade selbst, wenn sich der PC meldet: sofort abbrechen und dem PC überlassen ----
import signal as _sig  # noqa: E402
venv = os.path.join(T, "venv-attrappe")
os.makedirs(os.path.join(venv, "bin"))
with open(os.path.join(venv, "bin", "python"), "w") as f:
    f.write("#!/bin/sh\nexec sleep 60\n")                  # „Demucs“, das ewig rechnet
os.chmod(os.path.join(venv, "bin", "python"), 0o755)
a.VENV = venv
a.einstellung_an = lambda: True
os.utime(sp.AKTIV, (time.time() - 1000, time.time() - 1000))   # kein PC da
melder = threading.Timer(2.0, lambda: open(sp.AKTIV, "w").close())
melder.start()
t0 = time.monotonic()
try:
    a.demucs_laufen(os.path.join(T, "x.mp3"), T, 300)
    pruef("PC meldet sich mittendrin → Zynthian bricht seinen Titel ab", False)
except a.ZumPC:
    pruef("PC meldet sich mittendrin → Zynthian bricht seinen Titel ab", time.monotonic() - t0 < 6)
r = subprocess.run(["pgrep", "-f", "exec sleep 60|^sleep 60"], capture_output=True, text=True)
pruef("vom abgebrochenen Titel läuft nichts mehr weiter", r.stdout.strip() == "")

# ---- Speicher fast voll: der PC bekommt nichts mehr, Lieferungen werden abgelehnt, der Zynthian rechnet nicht ----
a.RESERVE = 2 * (a.platz_frei() + 10e9)
n_ = sp.naechster("pc")
pruef("Speicher knapp → der PC bekommt eine Pause statt Titel", n_["auftrag"] is None and "Speicher fast voll" in n_["pause"])
pruef("Speicher knapp → Lieferungen passen nicht mehr", not sp.platz_fuer(1000))
pruef("Speicher knapp → klare Meldung für den Stem-Dienst", "angehalten" in a.platz_knapp())
a.RESERVE = 4e9

# ---- Stems am PC sichern, zurückspielen, eigene Musik umwandeln (Funktionen des Fensters, Probe-Modus) ----
os.environ["ZS_STEMS_PROBE"] = "1"
spec = importlib.util.spec_from_file_location("zynstems_pc", os.path.join(pc_ordner, "zynstems.py"))
zs = importlib.util.module_from_spec(spec)
sys.path.insert(0, pc_ordner)
spec.loader.exec_module(zs)
zs.ARBEIT = os.path.join(T, "pc-arbeit")
zp = zs.Zynthian(ADR)
ablage = os.path.join(T, "ablage")
halt = threading.Event()
schritte = []
neu_, gesamt_ = zs.sichern_alle(zp, os.path.join(ablage, "Vom Zynthian"), halt, lambda i, n, w: schritte.append(w))
lokal = sorted(os.listdir(os.path.join(ablage, "Vom Zynthian")))
pruef("alle Stems vom Zynthian am PC gesichert", neu_ == gesamt_ == 2 and lokal == sorted(os.listdir(a.AUSGABE)) and len(schritte) == 2)
pruef("zweimal sichern holt nichts doppelt", zs.sichern_alle(zp, os.path.join(ablage, "Vom Zynthian"), halt, lambda *x: None) == (0, 2))
os.remove(os.path.join(a.AUSGABE, "Erster.stem.mp4"))                       # am Zynthian aus Versehen gelöscht
n_, fehlten = zs.zurueckspielen(zp, os.path.join(ablage, "Vom Zynthian"), halt, lambda *x: None)
pruef("Fehlendes zurückgespielt, ohne neu zu rechnen", n_ == fehlten == 1 and os.path.exists(os.path.join(a.AUSGABE, "Erster.stem.mp4")))
try:
    zp.schicken("/api/stems/pc/zurueck?name=Erster.stem.mp4", os.path.join(ablage, "Vom Zynthian", "Erster.stem.mp4"))
    pruef("vorhandene Stem-Datei wird nie überschrieben", False)
except zs.Fehler as f_:
    pruef("vorhandene Stem-Datei wird nie überschrieben", "schon auf dem Zynthian" in str(f_))
for unsinn in ("../boese.stem.mp4", "x.mp3", ".versteckt.stem.mp4"):
    try:
        zp.schicken("/api/stems/pc/zurueck?name=" + urllib.parse.quote(unsinn), os.path.join(ablage, "Vom Zynthian", "Erster.stem.mp4"))
        pruef(f"Unsinn als Name abgelehnt ({unsinn})", False)
    except zs.Fehler:
        pruef(f"Unsinn als Name abgelehnt ({unsinn})", not os.path.exists(os.path.join(T, "boese.stem.mp4")))
with open(os.path.join(T, "kein.stem.mp4"), "wb") as f_:
    f_.write(b"das ist kein mp4")
try:
    zp.schicken("/api/stems/pc/zurueck?name=Neu.stem.mp4", os.path.join(T, "kein.stem.mp4"))
    pruef("kaputte Datei wird beim Zurückspielen abgelehnt", False)
except zs.Fehler:
    pruef("kaputte Datei wird beim Zurückspielen abgelehnt", not os.path.exists(os.path.join(a.AUSGABE, "Neu.stem.mp4")))
try:
    zp.holen("/api/stems/pc/datei?name=" + urllib.parse.quote("../../etc/passwd"), os.path.join(T, "x"))
    pruef("Herunterladen nur aus dem Stems-Ordner", False)
except zs.Fehler:
    pruef("Herunterladen nur aus dem Stems-Ordner", True)

musik_pc = os.path.join(T, "Meine Musik")
os.makedirs(os.path.join(musik_pc, "Band", "Album"))
for n in ("Band/Album/01 Eins.mp3", "Band/Album/02 Zwei.flac", "Lose.wav", "Band/Album/cover.jpg", "Band/Album/alt.stem.mp4"):
    with open(os.path.join(musik_pc, n), "wb") as f_:
        f_.write(b"x" * 100)
auswahl = zs.eigene_sammeln(ordner=musik_pc)
pruef("Ordner mit Unterordnern: nur Musik, keine Bilder, keine Stem-Dateien", sorted(r for _, r in auswahl) ==
      [os.path.join("Band", "Album", "01 Eins.mp3"), os.path.join("Band", "Album", "02 Zwei.flac"), "Lose.wav"])
erg = zs.eigene_umwandeln(auswahl, ablage, False, "cpu", halt, lambda *x: None)
pruef("eigene Musik umgewandelt, Ordner-Aufbau bleibt", erg == (3, 0, 0) and
      os.path.exists(os.path.join(ablage, "Eigene Musik", "Band", "Album", "01 Eins.stem.mp4")) and
      os.path.exists(os.path.join(ablage, "Eigene Musik", "Lose.stem.mp4")))
pruef("zweimal umwandeln überspringt Fertiges", zs.eigene_umwandeln(auswahl, ablage, False, "cpu", halt, lambda *x: None) == (0, 3, 0))
erg = zs.eigene_umwandeln(auswahl[:1], ablage, True, "cpu", halt, lambda *x: None, zp)
pruef("„neben die Originale“ und an den Zynthian geschickt", erg == (1, 0, 0) and
      os.path.exists(os.path.join(musik_pc, "Lose.stem.mp4")) and os.path.exists(os.path.join(a.AUSGABE, "Lose.stem.mp4")))
halt.set()
pruef("Anhalten wirkt", zs.eigene_umwandeln(zs.eigene_sammeln(dateien=[os.path.join(musik_pc, "Lose.wav")]), os.path.join(T, "a2"),
                                            False, "cpu", halt, lambda *x: None) == (0, 0, 0))
pruef("keine Arbeitsreste am PC", not [x for x in os.listdir(zs.ARBEIT) if x.startswith("eigen-")])
# ---- Sicherung des Zynthian am PC (täglich), zurückspielen ----
z.extra.MEIN = os.path.join(T, "mein")
os.makedirs(os.path.join(z.extra.MEIN, "tekkmaschine", "projekte"), exist_ok=True)
with open(os.path.join(z.extra.MEIN, "tekkmaschine", "projekte", "Rostige Säge.json"), "w") as f_:
    f_.write('{"bpm": 145}')
so = os.path.join(ablage, "Sicherungen")
pruef("ohne Sicherung am PC ist eine fällig", zs.sicherung_faellig(so) and zs.sicherung_letzte(so) == (0, ""))
name_, groesse_, n_dat = zs.sicherung_holen(zp, so)
pruef("Sicherung geholt, geprüft, enthält das Tekk-Projekt", os.path.exists(os.path.join(so, name_)) and n_dat >= 1
      and "tekkmaschine/projekte/Rostige Säge.json" in __import__("zipfile").ZipFile(os.path.join(so, name_)).namelist())
pruef("danach erst morgen wieder fällig", not zs.sicherung_faellig(so) and zs.sicherung_faellig(so, time.time() + 21 * 3600))
for k_ in range(4):                                                                       # alte Sicherungen sammeln sich nicht an
    p_ = os.path.join(so, f"zynthian-sicherung-2026-01-0{k_ + 1}_0000.zip")
    __import__("shutil").copy(os.path.join(so, name_), p_)
    os.utime(p_, (1000 + k_, 1000 + k_))
zs.sicherung_holen(zp, so, behalten=3)
pruef("nur die neuesten bleiben", len([f_ for f_ in os.listdir(so) if f_.endswith(".zip")]) == 3
      and not os.path.exists(os.path.join(so, "zynthian-sicherung-2026-01-01_0000.zip")))
os.remove(os.path.join(z.extra.MEIN, "tekkmaschine", "projekte", "Rostige Säge.json"))      # aus Versehen gelöscht
text_ = zs.sicherung_zurueck(zp, os.path.join(so, sorted(os.listdir(so))[-1]))
for _ in range(100):                                                                      # läuft im Hintergrund
    if not z.extra.zurueck_stand().get("laeuft"):
        break
    time.sleep(0.1)
pruef("Sicherung zurückgespielt: das Projekt ist wieder da", os.path.exists(os.path.join(z.extra.MEIN, "tekkmaschine", "projekte", "Rostige Säge.json")))
with open(os.path.join(T, "kaputt.zip"), "wb") as f_:
    f_.write(b"PK kein zip")
try:
    zs.sicherung_zurueck(zp, os.path.join(T, "kaputt.zip"))
    pruef("kaputte Sicherung wird abgelehnt", False)
except zs.Fehler:
    pruef("kaputte Sicherung wird abgelehnt", True)
del os.environ["ZS_STEMS_PROBE"]

# ---- neue Fassung des PC-Programms: das alte beendet sich mit 3, der Starter holt es neu ----
sp.version = lambda: "99"
r = subprocess.run([sys.executable, os.path.join(pc_ordner, "zynstems.py"), ADR], capture_output=True, text=True, env=umg, timeout=60)
pruef("andere Version am Zynthian → PC-Programm will sich erneuern", r.returncode == 3)
r = subprocess.run([sys.executable, os.path.join(pc_ordner, "zynstems.py"), "127.0.0.1:9"], capture_output=True, text=True, env=umg, timeout=60)
pruef("Zynthian nicht erreichbar → klare Meldung, kein Absturz", r.returncode == 1 and "nicht erreichbar" in r.stdout and "Traceback" not in r.stderr)

print("Stems-am-PC-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
