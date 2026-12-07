#!/usr/bin/env python3
"""Prüft „Stems am PC“ von Ende zu Ende ohne PC und ohne Demucs: die Zentrale vergibt Titel, das PC-Programm
(dj/pc/zynstems.py im Probe-Modus) holt einen, liefert vier Spuren ab, der Stem-Dienst baut daraus die Datei.
Dazu: Pausen-Regeln, Reservierungen, Aufräumen, und dass der Zynthian nicht selbst rechnet, solange der PC da ist."""
import json
import os
import shutil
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
                  ZS_STEMS_PC_BEKANNT=os.path.join(T, "pc-bekannt.json"), ZS_DT_MARKE=os.path.join(T, "dauertest.laeuft"),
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
pruef("Einrichter kennt die Adresse des Zynthian und holt den festen Starter von dort", f'set "ADR={ADR}"' in st and "/pc/starten.cmd" in st)
pruef("Einrichter richtet ein und löscht sich danach selbst (kein Restmüll im Download-Ordner)",
      'call starten.cmd einrichten "%~f0"' in st and st.rstrip().endswith('(goto) 2>nul & del "%~f0"'))
fest = get("/pc/starten.cmd")
pruef("fester Starter: Windows-Zeilenenden, nur ASCII", b"\r\n" in fest and b"\n" not in fest.replace(b"\r\n", b"")
      and all(c < 128 for c in fest))
pruef("fester Starter: lauf.cmd-Aufruf endet in derselben Zeile (Selbst-Erneuerung bricht nichts)",
      b"call lauf.cmd %ADR% & exit /b\r\n" in fest)
pruef("fester Starter: zynstems:// zeigt auf link.ps1, nie direkt in einen Befehl", b"link.ps1\\\" \\\"%%1\\\"" in fest
      and b"zynstems\\shell\\open\\command" in fest)
lk = get("/pc/link.ps1").decode("utf-8-sig")
import re as _re  # noqa: E402
heim = _re.search(r"\$heim = '([^']+)'", lk).group(1)
pruef("link.ps1: nur Heimnetz-Adressen aus dem Link", all(_re.match(heim, x) for x in ("192.168.0.247:8091", "10.0.0.5:8091",
      "172.20.1.2:8091", "100.101.1.2:8091", "zynthian.local:8091"))
      and not any(_re.match(heim, x) for x in ("evil.com:80", "8.8.8.8:8091", "192.168.0.1:8091&calc", "172.32.0.1:8091")))
pruef("link.ps1 räumt alte Einrichter-Kopien im Download-Ordner weg", 'Zynthian-Stems*.bat' in lk and "ZS_SELBST" in lk)
lauf = cmd.decode()
pruef("lauf.cmd: alter Einrichter → fester Starter wird nachgerüstet; Autostart ohne Pause/Einrichtung",
      "call starten.cmd einrichten" in lauf and "if defined ZS_HINTERGRUND exit /b 1" in lauf and "--hintergrund" in lauf)
pruef("PC-Version wird gemeldet", sp.version() == "10")
pruef("noch kein PC-Programm bekannt", sp.stand()["bekannt"] == {})
sp.naechster("Studio-PC", True, "2")
b = sp.stand()["bekannt"]
pruef("fest eingerichteter Starter wird gemerkt (Zentrale bietet dann „Starten“)", b.get("wer") == "Studio-PC" and b.get("starter") == "2")
sp.naechster("Studio-PC", True, "2';x")
pruef("Starter-Kennung wird gesäubert", sp.bekannt().get("starter") == "2x")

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
open(os.environ["ZS_DT_MARKE"], "w").close()
r_ = sp.naechster("pc")
pruef("Dauertest: der PC rechnet trotzdem weiter", not r_["pause"] and bool(r_["auftrag"]))
sp.abgeben(r_["auftrag"])
os.remove(os.environ["ZS_DT_MARKE"])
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

# ---- am PC: fünf Spuren zugleich kodieren (bauen_parallel) – derselbe Ton wie bauen(), bitgenau ----
if shutil.which("ffmpeg"):
    import subprocess as _sp  # noqa: E402
    pb = os.path.join(T, "parallel")
    os.makedirs(pb)
    q_ = os.path.join(pb, "quelle.mp3")
    _sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=330:d=6", "-ac", "2", "-metadata", "title=Probe",
             "-metadata", "artist=Gans", q_], check=True)
    sp_ = []
    for i, f_hz in enumerate((110, 220, 440, 880)):
        w_ = os.path.join(pb, f"s{i}.wav")
        _sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={f_hz}:d=6", "-ac", "2", "-ar", "44100", w_], check=True)
        sp_.append(w_)
    seriell, parallel = os.path.join(pb, "a.mp4"), os.path.join(pb, "b.mp4")
    sd.bauen(["ffmpeg"], q_, sp_, seriell)
    orig = sd.spur_kodieren(["ffmpeg"], q_, os.path.join(pb, "original.m4a"))
    sd.bauen_parallel(["ffmpeg"], q_, sp_, parallel, original_aac=orig)

    def pakete(p, i):
        r_ = _sp.run(["ffmpeg", "-v", "error", "-i", p, "-map", f"0:a:{i}", "-c", "copy", "-f", "framemd5", "-"],
                     capture_output=True, text=True)
        return [z for z in r_.stdout.splitlines() if not z.startswith("#")]

    def kopf(p):
        r_ = _sp.run(["ffprobe", "-v", "error", "-show_entries", "stream=index,codec_name:stream_disposition=default:format_tags=title,artist",
                      "-of", "json", p], capture_output=True, text=True)
        return json.loads(r_.stdout)
    gleich = all(pakete(seriell, i) == pakete(parallel, i) and pakete(seriell, i) for i in range(5))
    pruef("parallel gebaute Stem-Datei: alle fünf Spuren bitgenau wie seriell", gleich)
    pruef("parallel gebaut: Titel, Künstler, Standardspur und Verzeichnis wie seriell",
          kopf(seriell) == kopf(parallel) and b'"name":"Vocals"' in open(parallel, "rb").read())
    pruef("parallel gebaut: keine Zwischendateien bleiben liegen (außer dem vorab gewandelten Original)",
          sorted(x for x in os.listdir(pb) if x.endswith(".m4a")) == ["original.m4a"])
    sd.bauen_parallel(["ffmpeg"], q_, sp_, os.path.join(pb, "c.mp4"))
    pruef("parallel ohne vorab gewandeltes Original: wandelt es selbst", pakete(seriell, 0) == pakete(os.path.join(pb, "c.mp4"), 0))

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

# ---- Zynthian im Heimnetz selbst finden (neue IP, zynthian.local geht am PC nicht) ----
pruef("Ping erkennt die Zentrale", zs.ist_zynthian(ADR) == ADR and zs.ist_zynthian("127.0.0.1:9") is None)
pruef("alte Adresse stimmt noch → sofort genommen", zs.zynthian_suchen(ADR) == ADR)
_netze, zs.eigene_netze = zs.eigene_netze, lambda: ["127.0.0"]       # 127.0.0.x ist hier „das Heimnetz“
_t0 = time.time()
gef = zs.zynthian_suchen(f"127.0.0.77:{srv.server_port}")
pruef(f"neue IP im Heimnetz gefunden ({gef}, {time.time() - _t0:.1f} s)", gef is not None and gef.endswith(f":{srv.server_port}")
      and zs.ist_zynthian(gef))
_stopp = threading.Event()
_stopp.set()
pruef("Suche lässt sich anhalten", zs.zynthian_suchen("127.0.0.77:9", stop=_stopp) is None)
zs.eigene_netze = _netze
pruef("nur private Netze werden durchsucht", zs._privat("192.168.0.5") and zs._privat("10.1.2.3") and zs._privat("172.20.0.1")
      and not zs._privat("8.8.8.8") and not zs._privat("172.32.0.1"))
_alt_ordner, zs.ORDNER = zs.ORDNER, T
zs.adresse_merken_fuer_starter("192.168.0.99:8091")
pruef("neue Adresse auch für den Starter gemerkt (adresse.txt)", open(os.path.join(T, "adresse.txt")).read().strip() == "192.168.0.99:8091")
zs.ORDNER = _alt_ordner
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

# ---- Stems liegen in denselben Ordnern wie ihre Songs (Zynthian und PC), gefährliche Pfade werden abgelehnt ----
import stems_liste  # noqa: E402
album = os.path.join(M, "Die Gänse", "Federlesen")
os.makedirs(album)
drei = os.path.join(album, "03 Drei.mp3")
with open(drei, "wb") as f_:
    f_.write(b"DREI" * 1000)
stems_liste.dazu([drei])
n_ = sp.naechster("pc")
pruef("Arbeitsliste trägt den Unterordner des Songs mit", n_["auftrag"] and n_["name"] == "03 Drei.mp3"
      and n_["unterordner"] == "Die Gänse/Federlesen")
stem_inhalt = b"\x00\x00\x00\x18ftypM4A " + b"drei" * 40
urllib.request.urlopen(urllib.request.Request(f"http://{ADR}/api/stems/pc/stem?auftrag={n_['auftrag']}", data=stem_inhalt, method="PUT"))
pruef("Lieferung abgelegt", a.pc_eingang_abarbeiten(erledigt))
z_drei = os.path.join(a.AUSGABE, "Die Gänse", "Federlesen", "03 Drei.stem.mp4")
pruef("Zynthian: Stem-Datei liegt in Stems/Künstler/Album wie der Song", os.path.isfile(z_drei)
      and not os.path.exists(os.path.join(a.AUSGABE, "03 Drei.stem.mp4")))
pruef("fertige Stem-Datei im Unterordner zählt als vorhanden (nicht neu rechnen)", a.stem_da(drei) and drei not in a.warteschlange())
eintrag = [x for x in sp.stem_liste() if x["name"] == "03 Drei.stem.mp4"]
pruef("Liste für den PC: relativer Pfad und Ordner", eintrag and eintrag[0]["pfad"] == "Die Gänse/Federlesen/03 Drei.stem.mp4"
      and eintrag[0]["ordner"] == "Die Gänse/Federlesen")
vz = os.path.join(ablage, "Vom Zynthian")
pruef("PC: „jede fertige auch hier sichern“ legt sie in denselben Unterordner",
      zs.pc_ziel(vz, n_["unterordner"], zs.stem_name(n_["name"])) == os.path.join(vz, "Die Gänse", "Federlesen", "03 Drei.stem.mp4"))
neu_, gesamt_ = zs.sichern_alle(zp, vz, halt, lambda *x: None)
pc_drei = os.path.join(vz, "Die Gänse", "Federlesen", "03 Drei.stem.mp4")
pruef("PC: „Alle Stems sichern“ holt sie in den Unterordner, nicht in die lange Liste", neu_ == 1 and os.path.isfile(pc_drei)
      and open(pc_drei, "rb").read() == stem_inhalt and not os.path.exists(os.path.join(vz, "03 Drei.stem.mp4")))
os.remove(z_drei)                                                           # am Zynthian verloren
n_, fehlten = zs.zurueckspielen(zp, vz, halt, lambda *x: None)
pruef("Zurückspielen mit Unterordner: landet wieder beim Song", n_ == fehlten == 1 and os.path.isfile(z_drei))
zp.schicken("/api/stems/pc/zurueck?name=" + urllib.parse.quote("Neue Band/Erstes Album/01 Neu.stem.mp4"), pc_drei)
pruef("Upload mit relativem Pfad (Song nicht auf dem Zynthian) → genau dieser Unterordner",
      os.path.isfile(os.path.join(a.AUSGABE, "Neue Band", "Erstes Album", "01 Neu.stem.mp4")))
os.makedirs(os.path.join(M, "AC:DC", "Live"))
with open(os.path.join(M, "AC:DC", "Live", "Thunder.flac"), "wb") as f_:
    f_.write(b"x" * 100)
zp.schicken("/api/stems/pc/zurueck?name=Thunder.stem.mp4", pc_drei)
pruef("nur der Name: der Zynthian sucht den Ordner des Songs selbst (Windows-tauglich: „AC_DC“)",
      os.path.isfile(os.path.join(a.AUSGABE, "AC_DC", "Live", "Thunder.stem.mp4")))
for unsinn in ("../Boese.stem.mp4", "A/../../Boese.stem.mp4", "/etc/Boese.stem.mp4", "C:/Boese.stem.mp4",
               "A\\..\\..\\Boese.stem.mp4", "A/B/..", "A/.Boese.stem.mp4", "A/Boese.mp3"):
    try:
        zp.schicken("/api/stems/pc/zurueck?name=" + urllib.parse.quote(unsinn), pc_drei)
        pruef(f"gefährlicher Pfad abgelehnt ({unsinn})", False)
    except zs.Fehler:
        pruef(f"gefährlicher Pfad abgelehnt ({unsinn})", not [w for w, _, d in os.walk(T) if "Boese.stem.mp4" in d])
for unsinn in ("../../etc/passwd", "Die Gänse/../../../etc/passwd.stem.mp4"):
    try:
        zp.holen("/api/stems/pc/datei?name=" + urllib.parse.quote(unsinn), os.path.join(T, "x"))
        pruef(f"Herunterladen: gefährlicher Pfad abgelehnt ({unsinn[:20]})", False)
    except zs.Fehler:
        pruef(f"Herunterladen: gefährlicher Pfad abgelehnt ({unsinn[:20]})", True)
zp.holen("/api/stems/pc/datei?name=" + urllib.parse.quote("03 Drei.stem.mp4"), os.path.join(T, "alt-pc.mp4"))
pruef("ältere PC-Fassung (nur der Name) findet die Datei im Unterordner", open(os.path.join(T, "alt-pc.mp4"), "rb").read() == stem_inhalt)
sd_ = zs.stemdatei
pruef("Ordnernamen Windows-tauglich", sd_.unterordner_sauber("AC:DC/Live?/CON/ Ende. ") == "AC_DC/Live_/_CON/Ende"
      and sd_.unterordner_sauber("a\\b/./c") == "a/b/c" and len(sd_.unterordner_sauber("/".join(["x" * 60] * 6))) <= sd_.ORDNER_MAX)
lang = zs.pc_ziel("C:\\Users\\Gans\\Music\\Zynthian-Stems\\Vom Zynthian", "/".join(["Sehr langer Ordnername " * 3] * 5), "T" * 200 + ".stem.mp4")
pruef("PC-Pfade bleiben unter der Windows-Grenze", len(lang) <= zs.PFAD_MAX and lang.endswith(".stem.mp4"))
# ---- am PC: früher flach gesicherte Stems werden beim Start in die Ordner sortiert ----
os.makedirs(os.path.join(vz, "_unsortiert"), exist_ok=True)
import shutil as _sh  # noqa: E402
_sh.move(pc_drei, os.path.join(vz, "03 Drei.stem.mp4"))                    # so lag es früher: flach
with open(os.path.join(vz, "Thunder.stem.mp4"), "wb") as f_:
    f_.write(stem_inhalt)
with open(os.path.join(vz, "Unbekannt.stem.mp4"), "wb") as f_:
    f_.write(stem_inhalt)
vorher = sorted(os.path.basename(p_) for p_, _ in zs._lokale_stems(vz))
n_, u_ = zs.pc_sortieren(zp, vz)
pruef("PC-Sortieren: n Stems in Ordner sortiert, Unbekanntes nach _unsortiert", (n_, u_) == (2, 1)
      and os.path.isfile(pc_drei) and os.path.isfile(os.path.join(vz, "AC_DC", "Live", "Thunder.stem.mp4"))
      and os.path.isfile(os.path.join(vz, "_unsortiert", "Unbekannt.stem.mp4")))
pruef("PC-Sortieren löscht nichts, zweimal schadet nicht", sorted(os.path.basename(p_) for p_, _ in zs._lokale_stems(vz)) == vorher
      and zs.pc_sortieren(zp, vz) == (0, 0))
for p_ in (os.path.join(a.AUSGABE, "AC_DC"), os.path.join(a.AUSGABE, "Neue Band"), os.path.join(M, "AC:DC"), os.path.join(vz, "AC_DC"),
           os.path.join(vz, "_unsortiert"), os.path.join(vz, "Neue Band")):
    _sh.rmtree(p_, ignore_errors=True)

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

# ---- Dauertest: nur fertige Stem-Dateien ablegen, vier lose Spuren (alte PC-Fassung) warten bis danach ----
lose = os.path.join(a.PC_EINGANG, "aaaabbbbccccdddd")
os.makedirs(lose, exist_ok=True)
with open(os.path.join(lose, "auftrag.json"), "w") as f:
    json.dump({"quelle": os.path.join(M, "gibt-es-nicht.mp3"), "schluessel": "x", "t": 1}, f)
open(os.path.join(lose, "fertig"), "w").close()
open(os.environ["ZS_DT_MARKE"], "w").close()
pruef("Dauertest: lose Spuren werden nicht zusammengebaut", a.pc_eingang_abarbeiten([]) is False and os.path.isdir(lose))
os.remove(os.environ["ZS_DT_MARKE"])
pruef("nach dem Test kommt die Lieferung dran", a.pc_eingang_abarbeiten([]) is True and not os.path.isdir(lose))

# ---- stockt die Mischpult-Oberfläche, macht das Trennen am Zynthian 10 min Platz ----
hl = os.path.join(T, "haenger.log")
a.HAENGER_LOGS = (hl, os.path.join(T, "gibt-es-nicht.log"))
pruef("ohne Hänger: keine Rücksicht", not a.oberflaeche_stockte())
open(hl, "w").write("HÄNGER Mischpult\n")
pruef("frischer Hänger: Trennen hält an", a.oberflaeche_stockte() and a.dj_laeuft() and "stockte" in a.warum_pause())
os.utime(hl, (time.time() - 700, time.time() - 700))
pruef("nach 10 min geht es weiter", not a.oberflaeche_stockte() and not a.dj_laeuft())

print("Stems-am-PC-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
