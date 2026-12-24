#!/usr/bin/env python3
"""Prüft den Dauertest (dj/dauertest.py) mit Attrappen: Wechsel messen, Absturz und Hänger erkennen,
Stand sichern und zurückspielen, mit BACK beenden, Bericht schreiben."""
import importlib.util
import json
import os
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, "run"))
os.environ.update(ZS_DT_DATEN=os.path.join(tmp, "daten"), ZS_DIAG_ORDNER=os.path.join(tmp, "diag"),
                  ZS_DT_STOPP=os.path.join(tmp, "stopp"), ZS_DT_MARKE=os.path.join(tmp, "marke"),
                  ZS_SPIELT=os.path.join(tmp, "spielt"), ZS_RUN=os.path.join(tmp, "run"),
                  ZS_KOMBIS=os.path.join(tmp, "kombis-test-hotkeys.json"))   # nie unter /zynthian schreiben
spec = importlib.util.spec_from_file_location("dauertest", os.path.join(HIER, "dj", "dauertest.py"))
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


# ---- Attrappen: eine kleine Welt mit Diensten, Uhr und Befehlen ----
class Welt:
    def __init__(self):
        self.t = 1_800_000_000.0
        self.an = {"zynthian"}
        self.start_dauer = {"zynthian": 6, "zynsimple-dj": 9, "imres-buehne": 4}
        self.kommt = {}                 # Dienst → Zeitpunkt, ab dem er läuft
        self.absturz = {}               # Dienst → Sekunden nach Start
        self.gestartet = {}
        self.befehle, self.http, self.helfer = [], [], []
        self.haengt = set()

    def uhr(self):
        return self.t

    def schlaf(self, s):
        self.t += s
        for d, ab in list(self.kommt.items()):
            if self.t >= ab:
                self.an = {d}
                self.gestartet[d] = self.t
                del self.kommt[d]
        for d, nach in self.absturz.items():
            if d in self.an and self.t - self.gestartet.get(d, self.t) >= nach:
                self.an = {"zynthian"} if d != "zynthian" else set()
                self.result = "exit-code"

    def wechseln(self, ziel):
        self.befehle.append(ziel)
        d = {p[0]: p[1] for p in dt.PROGRAMME}[ziel]
        self.an = set()
        if d not in self.haengt:
            self.kommt[d] = self.t + self.start_dauer.get(d, 5)


w = Welt()
w.result = "success"
dt.aktiv = lambda d: d in w.an
dt.wechseln = w.wechseln
dt.bereit = lambda ziel: True
dt.ergebnis = lambda d: w.result
dt.messen = lambda: {"last": 1.5, "temp": 55.0, "frei": 6000}
dt.http = lambda url, daten=None, zeit=6: (w.http.append((url, daten)) or
                                             ({"titel": [{"id": 7, "title": "Lied"}]} if "/api/bib?" in url else
                                              {"liste": [{"t": w.t, "art": "bild"}, {"t": 5.0}]} if "haenger" in url else {}))
dt.an_helfer = lambda text: w.helfer.append(text)
# die Tekk-Maschine kennt den Dauertest ab 0.45 – darunter wird nur gestartet und beobachtet, nichts gedrückt
_v = os.path.join(tempfile.mkdtemp(prefix="zs-dt-ab-"), "VERSION")
dt.APP_AB["tekk"] = (_v, dt.APP_AB["tekk"][1])
_kennt = []
for _stand in ("0.44", "0.45", "1.2"):
    with open(_v, "w") as _f:
        _f.write(_stand + "\n")
    _kennt.append(dt.kennt_dauertest("tekk"))
os.remove(_v)
_kennt.append(dt.kennt_dauertest("tekk"))
pruef("Tekk-Maschine: wahllose Tasten erst ab Version 0.45, über ihren Tasten-Socket",
      _kennt == [False, True, True, False] and dt.APP_SOCK.get("tekk") == "/tmp/tekk-ui.sock")
dt.kennt_dauertest = lambda ziel: ziel in ("dj", "imres")
dt.Noten = lambda: type("N", (), {"zahl": 0, "naechster": lambda s: setattr(s, "zahl", s.zahl + 1), "aus": lambda s: None})()
dt.time.sleep = lambda s: None
os.makedirs(dt.DATEN)
with open(dt.WACHE, "w", encoding="utf-8") as f:
    f.write("=== Start ===\n")
    for i in range(0, 400, 10):
        f.write(time.strftime("%F %T", time.localtime(w.t + i)) + f" strom=0x0 last=1 aussetzer={2 if i == 100 else 0} aktiv=[x]\n")
        if i == 110:
            f.write("KERNEL [So Nov 29] Undervoltage detected!\n")

# 1) normaler Abschnitt: DJ-Pult
e = dt.abschnitt(dt.PROGRAMME[1], 120, schlaf=w.schlaf, uhr=w.uhr)
pruef("Wechsel ins DJ-Pult gemessen (9 s)", w.befehle == ["dj"] and 8 <= e["wechsel"] <= 11)
pruef("Titel geladen und gestartet", "Deck A spielt" in e["aktion"] and "Deck B spielt" in e["aktion"] and "CC 114 1" in w.helfer)
pruef("wahllose Tasten im DJ-Pult, nie MENU/REC/BACK", e.get("tasten", 0) > 5 and any(t.startswith("T ") for t in w.helfer)
      and not any(t.split()[1] in ("1", "9", "13") for t in w.helfer if t.startswith("T ")))
pruef("Ton-Aussetzer und Kernel-Meldung aus der Wache", e["aussetzer"] == 2 and len(e["kernel"]) == 1)
pruef("Marke wird erneuert", os.path.exists(dt.MARKE))
pruef("kein Fehler gemeldet", not e.get("fehler") and not e.get("abbruch"))

# 1b) Mixxx stürzt ab, die DJ-Sitzung startet es selbst neu – der Dienst bleibt „aktiv“, der Absturz muss trotzdem zählen
dt.MIXXX_ABSTUERZE = os.path.join(tmp, "mixxx-abstuerze")
with open(dt.MIXXX_ABSTUERZE, "w") as f:
    f.write(f"{w.t - 5000:.0f} 139\n")            # alter Absturz vor dem Abschnitt: zählt nicht
alt_schlaf = w.schlaf


def schlaf_mit_absturz(s):
    alt_schlaf(s)
    if not getattr(w, "_gestuerzt", False) and w.t > w.gestartet.get("zynsimple-dj", w.t) + 25:
        w._gestuerzt = True
        with open(dt.MIXXX_ABSTUERZE, "a") as f:
            f.write(f"{w.t:.0f} 139\n")


w.schlaf = schlaf_mit_absturz
w.an.discard("zynsimple-dj")
e = dt.abschnitt(dt.PROGRAMME[1], 120, schlaf=w.schlaf, uhr=w.uhr)
w.schlaf = alt_schlaf
pruef("Mixxx-Absturz mit Selbst-Neustart zählt als Fehler", e.get("fehler") and "Mixxx 1× abgestürzt" in e["meldung"])
pruef("der alte Absturz von vorher zählt nicht mit", dt.mixxx_abstuerze(w.t - 6000, w.t - 4000) == 1
      and dt.mixxx_abstuerze(e["beginn"], e["ende"] + 5) == 1)

# 2) Bühne: PLAY, Zufallstasten ohne REC und ohne MENU/BACK lang, Ruckler gezählt
w.http.clear()
e = dt.abschnitt(dt.PROGRAMME[2], 120, schlaf=w.schlaf, uhr=w.uhr)
tasten = [d for u, d in w.http if u.endswith("/zyn/taste")]
pruef("Bühne: PLAY gedrückt, Tasten gedrückt", "PLAY" in e["aktion"] and len(tasten) > 5)
pruef("Bühne: nie REC, MENU/BACK nur kurz", not any(d["name"] == "REC" or (d["name"] in ("MENU", "BACK") and d["art"] != "kurz") for d in tasten))
pruef("Bühne: Ruckler seit Beginn gezählt (1 von 2)", e.get("ruckler") == 1)

# 3) Absturz mitten im Abschnitt
w.absturz = {"zynsimple-dj": 40}
e = dt.abschnitt(dt.PROGRAMME[1], 120, schlaf=w.schlaf, uhr=w.uhr)
pruef("Absturz erkannt", e.get("fehler") and "ABSTURZ" in e["meldung"] and not e.get("abbruch"))
w.absturz = {}

# 4) Programm startet nie
w.haengt = {"imres-buehne"}
e = dt.abschnitt(dt.PROGRAMME[2], 60, schlaf=w.schlaf, uhr=w.uhr)
pruef("Hänger beim Start erkannt", e.get("fehler") and "HÄNGT" in e["meldung"] and e["wechsel"] >= dt.WECHSEL_GRENZE)
w.haengt = set()

# 5) BACK gehalten (Stopp-Datei) beendet den Abschnitt sofort
open(dt.STOPP, "w").close()
e = dt.abschnitt(dt.PROGRAMME[0], 600, schlaf=w.schlaf, uhr=w.uhr)
pruef("Stopp-Datei beendet den Abschnitt", e.get("abbruch"))
os.remove(dt.STOPP)

# 5b) Nacht zum 7.12.: Wächter startet die hängende Mischpult-Oberfläche neu → kein „von Hand gewechselt“, Test geht weiter,
#     der Hänger zählt als Fehler; kurze Hänger (2 s) stehen nur im Verlauf
dt.HAENGER = os.path.join(tmp, "haenger.log")
w.an = {"zynthian"}
w.gestartet["zynthian"] = w.t
_basis = w.schlaf
_merk = {}


def schlaf_waechter(s):
    _basis(s)
    b = _merk.setdefault("b", w.t)
    if "kurz" not in _merk and w.t - b > 20:
        _merk["kurz"] = 1
        with open(dt.HAENGER, "a", encoding="utf-8") as f:
            f.write(time.strftime("%F %T", time.localtime(w.t)) + " HÄNGER Mischpult: Oberfläche steht seit 2,1 s · in tracks.py:224 set_inputs\n  --- Tk ---\n")
    if "neu" not in _merk and w.t - b > 60:
        _merk["neu"] = 1
        with open(dt.HAENGER, "a", encoding="utf-8") as f:
            f.write(time.strftime("%F %T", time.localtime(w.t - 20)) + " HÄNGER Mischpult: Oberfläche steht seit 2,1 s · in tracks.py:401 _reconnect\n"
                    "  --- Tk-Hauptfaden ---\n    lock.acquire()\n    → steht seit 20,2 s · Oberfläche wird neu gestartet (Neustart 1 von höchstens 3 in 30 min)\n")
        w.an = set()
        w.kommt["zynthian"] = w.t + 8


w.schlaf = schlaf_waechter
e = dt.abschnitt(dt.PROGRAMME[0], 200, schlaf=w.schlaf, uhr=w.uhr)
w.schlaf = _basis
pruef("Wächter-Neustart der Oberfläche: Test läuft weiter (kein „von Hand gewechselt“)", not e.get("abbruch")
      and "von Hand" not in e["meldung"] and e["ende"] - e["beginn"] >= 190)
pruef("der lange Hänger zählt als Fehler, mit Stelle und Neustart", e.get("fehler") and "_reconnect" in e["meldung"]
      and "neu gestartet" in e["meldung"] and "20 s" in e["meldung"])
pruef("kurze Hänger stehen im Verlauf", "2 Hänger der Oberfläche (längster 20 s, 1× vom Wächter neu gestartet)" in e["aktion"])
_h = dt.haenger_im_fenster(0, 4e9)
pruef("haenger_im_fenster liest Dauer und Neustart", len(_h) == 2 and _h[1]["neustart"] and abs(_h[1]["s"] - 20.2) < 0.01
      and not _h[0]["neustart"])

# 6) sichern und zurückspielen
a, b, c = os.path.join(tmp, "stand.zss"), os.path.join(tmp, "einst.json"), os.path.join(tmp, "speicher")
os.makedirs(c)
for p, t in ((a, "SPUREN"), (b, "EINST"), (os.path.join(c, "x.ldb"), "FAV")):
    open(p, "w").write(t)
dt.SICHERN = [a, b, c, os.path.join(tmp, "gibt-es-nicht")]
dt.sichern()
open(a, "w").write("KAPUTT")
os.remove(b)
open(os.path.join(c, "neu.ldb"), "w").write("MÜLL")
dt.sichern()                                            # zweites Sichern darf die echte Sicherung nicht überschreiben
dt.zurueckspielen(behalten=True)
pruef("zwischendurch zurückgespielt, Sicherung bleibt", open(a).read() == "SPUREN" and os.path.isdir(dt.SICHERUNG))
open(a, "w").write("WIEDER KAPUTT")
dt.zurueckspielen()
pruef("Spuren, Einstellungen, Favoriten wie vorher", open(a).read() == "SPUREN" and open(b).read() == "EINST"
      and os.listdir(c) == ["x.ldb"])
pruef("Sicherung danach weg", not os.path.exists(dt.SICHERUNG))
# gab es eine Datei vorher nicht (noch keine Hotkeys), ist sie nach dem Test auch wieder weg
_k = os.path.join(tmp, "tasten-kombis.json")
dt.SICHERN = [a, _k]
dt.sichern()
open(_k, "w").write('{"dj": [{"tasten": ["F1", "F2"], "aktion": "loop4"}]}')
dt.zurueckspielen(behalten=True)
pruef("Test-Hotkeys, die es vorher nicht gab, sind nach dem Test wieder weg", not os.path.exists(_k))
dt.zurueckspielen()

# 6b) DJ-Pult: Sterne, Tempo, gespielt-Zähler und Hotcues der Titel kommen zurück (Mixxx läuft nicht)
import sqlite3 as _sq  # noqa: E402
dt.MIXXX_DB = os.path.join(tmp, "mixxxdb.sqlite")
_c = _sq.connect(dt.MIXXX_DB)
_c.executescript("""CREATE TABLE library (id INTEGER PRIMARY KEY, title TEXT, rating INTEGER, timesplayed INTEGER, bpm REAL, beats BLOB, bpm_lock INTEGER);
CREATE TABLE cues (id INTEGER PRIMARY KEY, track_id INTEGER, type INTEGER, position REAL, length REAL, hotcue INTEGER, label TEXT, color INTEGER);""")
_c.execute("INSERT INTO library VALUES (1, 'A', 3, 5, 128.0, ?, 0)", (b"\x01\x02",))
_c.execute("INSERT INTO library VALUES (2, 'B', 0, 0, 90.0, NULL, 0)")
_c.execute("INSERT INTO cues VALUES (10, 1, 1, 1000, 0, 0, 'Drop', 1)")
_c.execute("INSERT INTO cues VALUES (11, 1, 2, 500, 0, -1, '', 0)")
_c.commit(); _c.close()
dt.sichern()
_c = _sq.connect(dt.MIXXX_DB)
_c.execute("UPDATE library SET rating = 5, timesplayed = 9, bpm = 131.2, beats = ? WHERE id = 1", (b"\x09",))
_c.execute("UPDATE library SET rating = 2 WHERE id = 2")
_c.execute("DELETE FROM cues WHERE id = 10")
_c.execute("INSERT INTO cues VALUES (12, 2, 1, 3000, 0, 3, '', 2)")
_c.execute("INSERT INTO cues VALUES (13, 2, 2, 700, 0, -1, '', 0)")          # Haupt-Cue beim Laden: bleibt
_c.commit(); _c.close()
_alt_lauf = dt._lauf
dt._lauf = lambda cmd, zeit=8: type("R", (), {"returncode": 1})() if cmd[0] == "pgrep" else _alt_lauf(cmd, zeit)
dt.zurueckspielen()
dt._lauf = _alt_lauf
_c = _sq.connect(dt.MIXXX_DB)
pruef("Titel: Sterne, Zähler, Tempo und Beat-Raster wie vorher",
      _c.execute("SELECT rating, timesplayed, bpm, beats FROM library WHERE id = 1").fetchone() == (3, 5, 128.0, b"\x01\x02")
      and _c.execute("SELECT rating FROM library WHERE id = 2").fetchone() == (0,))
pruef("Hotcues wie vorher (gelöschter zurück, neuer weg), andere Cues bleiben",
      sorted(r[0] for r in _c.execute("SELECT id FROM cues")) == [10, 11, 13])
_c.close()

# 7) ganzer Lauf: Mischpult zuletzt, Bericht, Marke weg, zurück ins Mischpult
w = Welt()
w.result = "success"
dt.wechseln = w.wechseln
dt.vorhanden = lambda: dt.PROGRAMME[:3]
dt._lauf = lambda cmd, zeit=8: (w.befehle.append(" ".join(cmd[:3])), setattr(w, "an", w.an - {cmd[2]}) if cmd[1] == "stop" else None)[0]
dt.SICHERN = [a]
echt_abschnitt = dt.abschnitt
reihenfolge = []


def abschnitt(prog, sek):
    reihenfolge.append(prog[2])
    if len(reihenfolge) == 4:
        open(dt.STOPP, "w").close()
    return echt_abschnitt(prog, 30, schlaf=w.schlaf, uhr=w.uhr)


dt.abschnitt = abschnitt
open(dt.FEHLER_LOG, "w").write("alt")
dt.lauf(1, 1)
with open(dt.FEHLER_LOG, "w") as f:
    pass
pruef("Reihenfolge: DJ-Pult, Bühne, Mischpult, dann von vorn", reihenfolge == ["DJ-Pult", "Barden Beats", "Mischpult", "DJ-Pult"])
pruef("zuerst Mischpult beendet (Stand sichern)", w.befehle[0] == "systemctl stop zynthian")
pruef("am Ende zurück ins Mischpult", "zynthian" in w.befehle[-2:])
pruef("Marke und Stopp-Datei weg", not os.path.exists(dt.MARKE) and not os.path.exists(dt.STOPP))
st = json.load(open(dt.STAND, encoding="utf-8"))
ber = open(os.path.join(dt.DIAG, st["datei"]), encoding="utf-8").read()
pruef("Stand: fertig, mit Ergebnis", st["laeuft"] is False and "Wechsel" in st["ergebnis"] and "BACK" in st["grund"])
pruef("Bericht nennt alle drei Programme", all(n in ber for n in ("Mischpult", "DJ-Pult", "Barden Beats")) and "Verlauf:" in ber)
pruef("Sicherung zurückgespielt und entfernt", not os.path.exists(dt.SICHERUNG) and open(a).read() == "SPUREN")

# 8) gezielter Stresstest: nur die Tekk-Maschine – zwischen den Abschnitten beenden und neu starten
alle = [dt.PROGRAMME[0], dt.PROGRAMME[1], dt.PROGRAMME[3]]
pruef("Runde: alle, Mischpult zuletzt", [p[0] for p in dt.runde_fuer(None, alle)] == ["dj", "tekk", "zynthian"])
pruef("Runde: nur Tekk-Maschine", [p[0] for p in dt.runde_fuer(["tekk"], alle)] == ["tekk"])
pruef("Runde: nicht eingerichtet → leer", dt.runde_fuer(["bardhero"], alle) == [])
pruef("Runde: zwei ausgewählt, der Rest ausgeschlossen", [p[0] for p in dt.runde_fuer(["zynthian", "tekk"], alle)] == ["tekk", "zynthian"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dj"))
import zentrale_extra as _ze  # noqa: E402
_gestartet = []
_ze.dauertest = lambda: type("D", (), {"start": staticmethod(lambda s_, m_, n_: _gestartet.append(n_) or "ok")})
_ze.dauertest_befehl("start", 1, 5, "tekk,dj")
_ze.dauertest_befehl("start", 1, 5, ["imres"])
_ze.dauertest_befehl("start", 1, 5, "alle")
_ze.dauertest_befehl("start", 1, 5, "")
pruef("Zentrale: Auswahl als Liste oder „a,b“, „alle“/leer = alle", _gestartet == [["tekk", "dj"], ["imres"], None, None])
w = Welt()
w.result = "success"
dt.wechseln = w.wechseln
dt.vorhanden = lambda: alle
dt._lauf = lambda cmd, zeit=8: (w.befehle.append(" ".join(cmd[:3])), setattr(w, "an", w.an - {cmd[2]}) if cmd[1] == "stop" else None)[0]
reihenfolge.clear()
dt.lauf(1, 1, ["tekk"])
st = json.load(open(dt.STAND, encoding="utf-8"))
ber = open(os.path.join(dt.DIAG, st["datei"]), encoding="utf-8").read()
pruef("nur die Tekk-Maschine kam dran", reihenfolge == ["Tekk-Maschine"] * 4)
pruef("zwischen den Abschnitten beendet (und dann neu gestartet)", w.befehle.count("systemctl stop tekk-maschine") >= 3)
pruef("Bericht sagt „nur Tekk-Maschine“", ber.startswith("ZynSimple Dauertest · nur Tekk-Maschine"))
dt.vorhanden = lambda: alle[:1]
dt.lauf(1, 1, ["tekk"])
pruef("nicht eingerichtet → klare Meldung, kein Lauf", "nicht eingerichtet" in json.load(open(dt.STAND, encoding="utf-8"))["ergebnis"])

# Fehlerberichte der Programme (Tekk-Maschine …) während des Tests landen im Bericht
bo = tempfile.mkdtemp()
dt.BERICHT_ORDNER = bo
os.makedirs(os.path.join(bo, "tekkmaschine", "berichte", "gesendet"))
with open(os.path.join(bo, "tekkmaschine", "berichte", "gesendet", "absturz-1.txt"), "w", encoding="utf-8") as f:
    f.write("Art: absturz\nDie Oberfläche ist abgestürzt\n")
txt = dt.app_berichte(time.time() - 60)
pruef("Fehlerbericht der Tekk-Maschine steht im Dauertest-Bericht", "tekkmaschine/absturz-1.txt (hochgeladen)" in txt and "abgestürzt" in txt)
pruef("ältere Berichte bleiben draußen", dt.app_berichte(time.time() + 60) == "")

# ---- 9) Kontext zu jedem Fehler: letzte Aktionen, Prüfung, Prozesse, Wache, haenger.log, Mixxx-Bericht ----
import ctypes  # noqa: E402
import struct  # noqa: E402
spec2 = importlib.util.spec_from_file_location("dauertest2", os.path.join(HIER, "dj", "dauertest.py"))
dt = importlib.util.module_from_spec(spec2)            # frisch geladen: ohne die Attrappen von oben
spec2.loader.exec_module(dt)
dt.time.sleep = lambda s: None
w = Welt()
w.result = "success"
dt.aktiv = lambda d: d in w.an
dt.wechseln = w.wechseln
dt.ergebnis = lambda d: w.result
dt.messen = lambda: {"last": 0.6, "temp": 34.0, "frei": 7300}
dt.http = lambda url, daten=None, zeit=6: {}
dt.an_helfer = lambda text: None
dt.kennt_dauertest = lambda ziel: ziel == "dj"
dt.journal = lambda dienst, von, bis, n=25: [f"{dienst}: letzte Zeile aus dem Journal"]
dt.dienst_zustand = lambda d: "ActiveState=active · SubState=running"
cg = os.path.join(tmp, "cgroup")
os.makedirs(os.path.join(cg, "zynthian.service"))
with open(os.path.join(cg, "zynthian.service", "cgroup.procs"), "w") as f:
    f.write(f"{os.getpid()}\n")
dt.CGROUP = cg
pr = dt.prozesse("zynthian", warten=0.01)
pruef("Prozesse eines Dienstes: Zustand, CPU, Speicher, Fäden", len(pr) == 1 and pr[0]["pid"] == os.getpid()
      and pr[0]["zustand"] in "RSD" and "mb" in pr[0] and pr[0].get("faeden", 0) >= 1)
pruef("Prozesse: Dienst ohne cgroup → leer, keine Ausnahme", dt.prozesse("gibt-es-nicht", warten=0.01) == [])
os.makedirs(dt.DATEN, exist_ok=True)
dt.HAENGER = os.path.join(dt.DATEN, "haenger.log")
with open(dt.WACHE, "w", encoding="utf-8") as f:
    for i in range(0, 400, 10):
        f.write(time.strftime("%F %T", time.localtime(w.t + i)) + f" strom=0x0 last=0.5 aussetzer=0 aktiv=[zynthian] top: python3 0.3% 137MB #{i}\n")
with open(dt.HAENGER, "w", encoding="utf-8") as f:
    f.write(time.strftime("%F %T", time.localtime(w.t - 9000)) + " alt: hing in screen.tick\n")
    f.write(time.strftime("%F %T", time.localtime(w.t + 60)) + " Oberfläche stand 7 s – hing in zynthian_gui.start\n")
    f.write('  File "zynthian_gui.py", line 1, in start\n')
fenster = dt.zeilen_im_fenster(dt.HAENGER, w.t, w.t + 300)
pruef("haenger.log: nur Zeilen im Zeitfenster, Aufrufliste gehört dazu", len(fenster) == 2 and "zynthian_gui.start" in fenster[0])
pruef("fehlende Datei → None", dt.zeilen_im_fenster(os.path.join(tmp, "fehlt.log"), 0, 1) is None)

# „gestartet, aber nicht bedienbar“: woran es scheiterte, steht im Bericht
w.an = set()
dt.bereit = lambda ziel: False
dt.bereit_pruefen = lambda ziel: (False, ["Handy-Seite http://127.0.0.1:8090/api/state: keine Antwort nach 3.0 s (timed out)",
                                          "Port 8090 zu (Connection refused)"])
dt.notiere("Taste F2 (0.3 s)")
e = dt.abschnitt(dt.PROGRAMME[0], 20, schlaf=w.schlaf, uhr=w.uhr)
k = "\n".join(e["kontext"][0]) if e.get("kontext") else ""
pruef("nicht bedienbar: Meldung nennt die gescheiterte Prüfung", e.get("fehler") and "nicht bedienbar" in e["meldung"]
      and "Port 8090 zu" in e["meldung"])
pruef("Kontext: letzte Aktionen mit Zeit (Wechsel zum Mischpult)", "Letzte" in k and "Wechsel zu Mischpult" in k
      and time.strftime("%H:%M:%S", time.localtime(e["beginn"])) in k)
pruef("Kontext: Bedienbar-Prüfung mit Port-Antworten", "Bedienbar-Prüfung" in k and "Connection refused" in k and "/api/state" in k)
pruef("Kontext: Prozesse mit CPU und Zustand", "Prozesse von zynthian" in k and "CPU" in k and "Zustand" in k)
pruef("Kontext: Wache-Zeilen im Zeitfenster, Speicher/Last", "Wache " in k and "python3 0.3%" in k and "frei 7300 MB" in k)
pruef("Kontext: haenger.log des Mischpults, nur passende Zeilen", "zynthian_gui.start" in k and "alt: hing" not in k)
pruef("Kontext: journalctl des Dienstes", "journalctl -u zynthian" in k and "letzte Zeile aus dem Journal" in k)
ber = dt.bericht([e], e["beginn"], e["ende"], "Zeit um")
pruef("Bericht: Abschnitt „Fehler im Einzelnen“ mit dem Kontext", "Fehler im Einzelnen" in ber and "Port 8090 zu" in ber
      and "[Mischpult]" in ber)

# Mixxx-Absturz: Kontext zur Absturzzeit und Verweis auf den passenden Absturzbericht
dt.bereit = lambda ziel: True
dt.MIXXX_ABSTUERZE = os.path.join(tmp, "mixxx-abstuerze-2")
open(dt.MIXXX_ABSTUERZE, "w").close()
os.makedirs(dt.DIAG, exist_ok=True)
w.an = set()


def schlaf_mixxx(s):
    Welt.schlaf(w, s)
    if not getattr(w, "_m2", False) and "zynsimple-dj" in w.an and w.t > w.gestartet["zynsimple-dj"] + 40:
        w._m2 = w.t
        with open(dt.MIXXX_ABSTUERZE, "a") as f:
            f.write(f"{w.t:.0f} 139\n")
        open(os.path.join(dt.DIAG, "mixxx-absturz-" + time.strftime("%Y-%m-%d_%H%M%S", time.localtime(w.t + 3)) + ".txt"), "w").close()
        open(os.path.join(dt.DIAG, "mixxx-absturz-" + time.strftime("%Y-%m-%d_%H%M%S", time.localtime(w.t - 4000)) + ".txt"), "w").close()


e = dt.abschnitt(dt.PROGRAMME[1], 120, schlaf=schlaf_mixxx, uhr=w.uhr)
k = "\n".join(e["kontext"][0]) if e.get("kontext") else ""
pruef("Mixxx-Absturz: Kontext mit Absturzzeit und den Tasten davor", e.get("fehler") and "Mixxx abgestürzt" in k
      and time.strftime("%H:%M:%S", time.localtime(w._m2)) in k and "Taste" in k)
pruef("Mixxx-Absturz: verweist auf den passenden Absturzbericht",
      "mixxx-absturz-" + time.strftime("%Y-%m-%d_%H%M%S", time.localtime(w._m2 + 3)) + ".txt" in k)
akt = dt.letzte_aktionen(w._m2)
pruef("höchstens 20 letzte Aktionen, keine nach dem Absturz", 0 < len(akt) <= 20 and len(dt.letzte_aktionen(w.t + 999, 5000)) > len(akt) and all(t <= w._m2 + 1 for t, _ in akt))

# ---- 10) Töne im Mischpult über einen eigenen ALSA-Sequencer-Anschluss ----
ev = dt.seq_ereignis(0x90, 60, 90, 3)
pruef("Sequencer-Ereignis: 28 Bytes, Note an, direkt an alle Abonnenten",
      len(ev) == 28 and ev[0] == dt.SEQ_NOTEON and ev[3] == 253 and ev[13] == 3 and ev[14:16] == bytes([254, 253])
      and ev[16:19] == bytes([0, 60, 90]))
ev = dt.seq_ereignis(0xB3, 123, 0, 0)
pruef("Sequencer-Ereignis: Regler (CC 123 auf Kanal 4)", ev[0] == dt.SEQ_CONTROLLER and ev[16] == 3
      and struct.unpack("<Ii", ev[20:28]) == (123, 0))
PROC = """Client info
  cur  clients : 5

Client   0 : "System" [Kernel]
  Port   0 : "Timer" (Rwe-)
  Port   1 : "Announce" (R-e-)
    Connecting To: 128:0
Client  14 : "Midi Through" [Kernel]
  Port   0 : "Midi Through Port-0" (RWe-)
Client  32 : "f_midi" [Kernel]
  Port   0 : "f_midi" (RWeX)
Client  36 : "Virtual Raw MIDI 4-0" [Kernel]
  Port   0 : "VirMIDI 4-0" (RWeX)
    Connecting To: 128:0
    Connected From: 128:0
Client 128 : "a2j" [User UMP 1.0]
  Port   0 : "a2j" (-We-)
    Connected From: 0:1, 36:0
Client 140 : "Dauertest" [User]
  Port   0 : "Noten" (R-e-)
"""
pc = os.path.join(tmp, "seq-clients")
open(pc, "w").write(PROC)
cl = dt.seq_clients(pc)
pruef("/proc/asound/seq/clients gelesen", sorted(cl) == [0, 14, 32, 36, 128, 140] and cl[36]["ports"][0]["zu"] == [(128, 0)]
      and cl[128]["name"] == "a2j")
da, vor = dt.seq_ziele(cl, 140, 0)
pruef("niemand abonniert → selbst mit VirMIDI verbinden (nie f_midi)", da == [] and vor == ("Virtual Raw MIDI 4-0", 36, 0))
open(pc, "w").write(PROC.rstrip("\n") + "\n    Connecting To: 128:0\n")
da, vor = dt.seq_ziele(dt.seq_clients(pc), 140, 0)
pruef("a2jmidid hat den Anschluss abonniert → nichts weiter verbinden", da == [("a2j", 128, 0)] and vor is None)
# MIDI-Verteiler: abonniert jeden neuen Anschluss nur zum Mithören – kein Weg ins Mischpult (22.–24.12.2026: 28 von 28 „nein“)
nur_mit = PROC.replace('"a2j"', '"zyngemeinsam"').rstrip("\n") + "\n    Connecting To: 128:0\n"
open(pc, "w").write(nur_mit)
da, vor = dt.seq_ziele(dt.seq_clients(pc), 140, 0)
pruef("nur der MIDI-Verteiler hört mit → trotzdem selbst mit VirMIDI verbinden", da == [] and vor == ("Virtual Raw MIDI 4-0", 36, 0))
ohne = "\n".join(z for z in PROC.splitlines() if "Virtual" not in z and "VirMIDI" not in z)
open(pc, "w").write(ohne)
pruef("ohne VirMIDI → Midi Through", dt.seq_ziele(dt.seq_clients(pc), 140, 0)[1] == ("Midi Through", 14, 0))
open(pc, "w").write('Client  32 : "f_midi" [Kernel]\n  Port   0 : "f_midi" (RWeX)\n')
pruef("nur f_midi da → kein Ziel", dt.seq_ziele(dt.seq_clients(pc), 140, 0) == ([], None))
pruef("Sequencer nicht geladen → None", dt.seq_clients(os.path.join(tmp, "keine-datei")) is None)


class LibAttrappe:
    """libasound zum Mitschreiben: was der Dauertest aufruft und welche Ereignisse er sendet."""
    def __init__(self, oeffnen=0):
        self.aufrufe, self.ereignisse, self._oeffnen = [], [], oeffnen
        self.snd_strerror = lambda r: b"Keine Berechtigung"

    def snd_seq_open(self, ref, name, art, modus):
        self.aufrufe.append(("open", name, art, modus))
        if self._oeffnen == 0:
            ref._obj.value = 4711
        return self._oeffnen

    def snd_seq_set_client_name(self, h, name):
        self.aufrufe.append(("name", name))

    def snd_seq_create_simple_port(self, h, name, caps, typ):
        self.aufrufe.append(("port", name, caps, typ))
        return 0

    def snd_seq_client_id(self, h):
        return 140

    def snd_seq_connect_to(self, h, port, c, p):
        self.aufrufe.append(("verbinden", port, c, p))
        return 0

    def snd_seq_event_output_direct(self, h, ev):
        self.ereignisse.append(bytes(ctypes.string_at(ev, 28)))
        return 28

    def snd_seq_close(self, h):
        self.aufrufe.append(("zu",))


open(pc, "w").write(PROC)
dt.SEQ_CLIENTS = pc
lib = LibAttrappe()
sa = dt.SeqAnschluss(lib=lib, warten=0)
pruef("Sequencer: Ausgang „Noten“ lesbar und abonnierbar, Client „Dauertest“",
      ("name", b"Dauertest") in lib.aufrufe and ("port", b"Noten", 1 | 32, 2 | (1 << 20)) in lib.aufrufe
      and lib.aufrufe[0] == ("open", b"default", 1, 1))
pruef("Sequencer: ohne Abonnenten selbst mit VirMIDI verbunden", ("verbinden", 0, 36, 0) in lib.aufrufe and "Virtual Raw MIDI 4-0 (36:0, selbst verbunden)" in sa.weg)
dt.time.sleep = lambda s: None
n = dt.Noten(seq_fabrik=lambda: dt.SeqAnschluss(lib=lib, warten=0))
for _ in range(5):
    n.naechster()
n.aus()
an = [x for x in lib.ereignisse if x[0] == dt.SEQ_NOTEON]
aus_ = [x for x in lib.ereignisse if x[0] == dt.SEQ_NOTEOFF]
pruef("Noten über den Sequencer: 5 Töne, jeder wieder aus, am Ende „alle Noten aus“, Anschluss zu",
      n.zahl == 5 and len(an) == 5 and len(aus_) == 5 and lib.ereignisse[-1][0] == dt.SEQ_CONTROLLER
      and lib.aufrufe[-1] == ("zu",) and "Virtual Raw MIDI" in n.weg)
lib2 = LibAttrappe(oeffnen=-13)
try:
    dt.SeqAnschluss(lib=lib2, warten=0)
    _ok = False
except OSError as x:
    _ok = "Keine Berechtigung" in str(x)
pruef("Sequencer lässt sich nicht öffnen → klare Meldung", _ok)
open(pc, "w").write('Client  32 : "f_midi" [Kernel]\n  Port   0 : "f_midi" (RWeX)\n')
lib3 = LibAttrappe()
try:
    dt.SeqAnschluss(lib=lib3, warten=0)
    _ok = False
except OSError as x:
    _ok = "niemand hört" in str(x) and ("zu",) in lib3.aufrufe and not any(a[0] == "verbinden" for a in lib3.aufrufe)
pruef("niemand hört zu → nicht senden, Anschluss wieder zu (nie an f_midi)", _ok)


def kaputt():
    raise OSError("snd_seq_open: No such file or directory")


n = dt.Noten(seq_fabrik=kaputt)
n.naechster()
n.aus()
pruef("Rückfall aufs alte Verhalten (Gerät direkt), Grund nennt beide Wege",
      (n.zahl == 0 and "Sequencer: snd_seq_open" in n.grund) or (n.zahl == 1 and n.weg.startswith("/dev/snd/")))

# Mischpult-Abschnitt nennt den Weg der Töne
w = Welt()
dt.aktiv = lambda d: d in w.an
dt.wechseln = w.wechseln
dt.Noten = lambda: type("N", (), {"zahl": 3, "weg": "ALSA-Sequencer 140:0 → a2j (128:0)", "grund": "",
                                  "naechster": lambda s: None, "aus": lambda s: None})()
e = dt.abschnitt(dt.PROGRAMME[0], 20, schlaf=w.schlaf, uhr=w.uhr)
pruef("Bericht: Töne mit Weg („über ALSA-Sequencer … a2j“)", "3 Töne gespielt über ALSA-Sequencer 140:0 → a2j" in e["aktion"])

# ---- 11) 🌙 Abendprobe: nur das Mischpult, 3-Minuten-Abschnitte, eine halbe Stunde ----
_ab = []
_ze.dauertest = lambda: type("D", (), {"start": staticmethod(lambda s_, m_, n_: _ab.append((s_, m_, n_)) or "Stresstest läuft: …")})
_t = _ze.dauertest_befehl("abendprobe")
pruef("Abendprobe startet 0,5 h nur Mischpult mit 3-Minuten-Abschnitten", _ab == [(0.5, 3, ["zynthian"])] and "Abendprobe" in _t)
_html = open(os.path.join(HIER, "dj", "www", "zentrale.html"), encoding="utf-8").read()
pruef("Zentrale: Knopf „🌙 Abendprobe Mischpult (30 min)“ auf der Seite Stabilität",
      "🌙 Abendprobe Mischpult (30 min)" in _html and 'was: "abendprobe"' in _html
      and _html.index("dt-abend") > _html.index('id="s-stabil"'))

# ---- Analyse, die während des Tests dazukam, bleibt beim Zurückspielen ----
import sqlite3 as _sq3  # noqa: E402
_db = os.path.join(tempfile.mkdtemp(), "mixxxdb.sqlite")
_c = _sq3.connect(_db)
_c.execute("CREATE TABLE library (id INTEGER PRIMARY KEY, rating INTEGER, timesplayed INTEGER, bpm REAL, beats BLOB)")
_c.execute("CREATE TABLE cues (id INTEGER PRIMARY KEY, track_id INTEGER, type INTEGER, position REAL, length REAL, hotcue INTEGER, label TEXT, color INTEGER)")
_c.execute("INSERT INTO library VALUES (1, 3, 5, 0, NULL), (2, 1, 0, 128.0, x'0102')")
_c.commit(); _c.close()
_alt_db = dt.MIXXX_DB
dt.MIXXX_DB = _db
_merk = _db + ".json"
dt.db_merken(_merk)
_c = _sq3.connect(_db)
_c.execute("UPDATE library SET rating = 5, bpm = 140.0, beats = x'0a0b' WHERE id = 1")   # Test ändert Sterne, PC analysiert
_c.execute("UPDATE library SET bpm = 90.0 WHERE id = 2")                                   # Test verstellt Tempo
_c.commit(); _c.close()
dt.db_zurueck(_merk)
_c = _sq3.connect(_db)
_r1 = _c.execute("SELECT rating, bpm, beats FROM library WHERE id = 1").fetchone()
_r2 = _c.execute("SELECT bpm FROM library WHERE id = 2").fetchone()
_c.close()
dt.MIXXX_DB = _alt_db
pruef("neue Analyse während des Tests bleibt, Sterne kommen zurück", _r1 == (3, 140.0, b"\x0a\x0b"))
pruef("vorher analysierter Titel: Tempo kommt zurück", _r2 == (128.0,))

# ---- „Ton kam an“: definierter Zustand im Mischpult, Töne auf dem Kanal der Spur, Bericht nennt den Grund ----
# (Nacht-Dauertest 2026-12-04: „Ton kam an: nein“ in etwa der Hälfte der Runden – die Zufallstasten hatten eine Spur
#  ohne Synth gewählt, stumm geschaltet, Solo gesetzt oder den Fader zugezogen)
sys.path.insert(0, HIER)
os.environ["ZS_DT_TON"] = dt.TON
import importlib  # noqa: E402
import types  # noqa: E402
sys.path.insert(0, os.path.join(HIER, "tests", "stub"))
from zynsimple import dauertest as zdt  # noqa: E402
zdt.TON = dt.TON
_pruef2 = pruef


def pruef(text, ok, info=""):                 # noqa: F811 – mit Zusatzangabe bei Fehlern
    _pruef2(text + ("" if ok or info == "" else f"  ({info})"), ok)


class BrueckeAttrappe:
    def __init__(self, strips):
        self.strips, self.aktionen = strips, []

    def snapshot(self):
        return {"strips": self.strips}

    def action(self, cid, op, wert=None):
        self.aktionen.append((cid, op, wert))
        s = next(x for x in self.strips if x["id"] == cid)
        s[{"level": "level", "mute": "mute", "solo": "solo"}[op]] = wert

    def _chain(self, cid):
        return types.SimpleNamespace(midi_chan={2: 3}.get(cid, 0))


aktiv_ = []
zg = types.SimpleNamespace(chain_manager=types.SimpleNamespace(set_active_chain_by_id=aktiv_.append))
strips = [{"id": 0, "kind": "main", "name": "Summe", "level": 0.1, "mute": True, "solo": None, "meter": [-99, -99]},
          {"id": 1, "kind": "audio", "name": "Handpan", "level": 0.8, "mute": False, "solo": True, "meter": [-99, -99]},
          {"id": 2, "kind": "synth", "name": "Streichfett", "level": 0.0, "mute": True, "solo": False, "meter": [-60, -61]}]
br = BrueckeAttrappe(strips)
scr = types.SimpleNamespace(bridge=br, selected=1, mode="mix")
d = zdt.klang_herstellen(scr, zg)
pruef("Mischpult: Spur mit Synth gewählt und aktiv, Solo/Stumm aus, Fader hoch (auch Summe)",
      d["spur"] == "Streichfett" and d["kanal"] == 3 and not d["grund"] and scr.selected == 2 and aktiv_ == [2]
      and strips[1]["solo"] is False and strips[2]["mute"] is False and strips[0]["mute"] is False
      and strips[2]["level"] == 0.7 and strips[0]["level"] == 0.7, (d, strips))
d2 = zdt.klang_herstellen(types.SimpleNamespace(bridge=BrueckeAttrappe([strips[0], strips[1]]), selected=0, mode="mix"), zg)
pruef("Mischpult: keine Spur mit Synth → Grund statt Raten", d2["grund"].startswith("keine Spur mit Klangerzeuger"), d2)
os.makedirs(os.path.dirname(dt.TON), exist_ok=True)
json.dump(d, open(dt.TON, "w", encoding="utf-8"))
_spec2 = importlib.util.spec_from_file_location("dauertest2", os.path.join(HIER, "dj", "dauertest.py"))
dt2 = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(dt2)                 # frische Fassung: dt.Noten ist oben durch eine Attrappe ersetzt
dt2.time.sleep = lambda s: None
n = dt2.Noten(seq_fabrik=lambda: dt2.SeqAnschluss(lib=lib, warten=0))
lib.ereignisse.clear()
n.naechster()
n.aus()
pruef("Töne gehen auf den MIDI-Kanal der bereit gemachten Spur (Kanal 4)",
      len(lib.ereignisse) >= 3 and all(x[16] == 3 for x in lib.ereignisse), lib.ereignisse[:3])   # Byte 16 = Kanal
pruef("Bericht: Grund, warum kein Ton kam",
      dt.ton_erklaerung({}).startswith("nein (das Mischpult meldete keinen")
      and dt.ton_erklaerung(d2).startswith("nein – keine Spur mit Klangerzeuger")
      and "„Streichfett“ war bereit (MIDI-Kanal 4" in dt.ton_erklaerung(d))
w = Welt()
dt.aktiv = lambda dd: dd in w.an
dt.wechseln = w.wechseln
dt.Noten = lambda: type("N", (), {"zahl": 3, "weg": "ALSA-Sequencer", "grund": "", "naechster": lambda s: None,
                                  "aus": lambda s: None})()
d["t"] = w.t + 30                                # das Mischpult schreibt den Zustand während des Abschnitts
json.dump(d, open(dt.TON, "w", encoding="utf-8"))
e = dt.abschnitt(dt.PROGRAMME[0], 20, schlaf=w.schlaf, uhr=w.uhr)
pruef("Bericht im Mischpult: Ziel der Töne und Grund", "an „Streichfett“ (Kanal 4)" in e["aktion"]
      and ("Ton kam an: ja" in e["aktion"] or "war bereit" in e["aktion"]), e["aktion"])

# ---- Ton-Prüfung ehrlich (Dauertest 7./8.12.2026: in der Hälfte der Abschnitte „übersprungen“, sonst „ja“ ohne Synth)
pruef("Urteil: Spitzenpegel der Prüf-Spur über −42 dB → ja",
      dt.ton_urteil({"spur": "Pad-Synth", "kanal": 0, "grund": "", "pegel_max": -14.2}, False).startswith("Ton kam an: ja (Spitze -14 dB)"))
pruef("Urteil: Spur bereit, aber kein Pegel → nein, auch wenn sonst etwas klang (Rauschen, Klangteppich)",
      dt.ton_urteil({"spur": "Pad-Synth", "kanal": 0, "grund": "", "pegel_max": -70.0}, True).startswith("Ton kam an: nein"))
u = dt.ton_urteil({"spur": "", "grund": "keine Spur mit Klangerzeuger (Synth) – die Töne haben kein Ziel · Prüf-Synth „padthv1“ wird angelegt",
                   "spuren": ["Summe (main)", "Handpan (audio)"]}, True)
pruef("Urteil: ohne Synth nie „ja“ – übersprungen mit Grund und Spurenliste",
      u.startswith("Ton-Prüfung übersprungen") and "Prüf-Synth" in u and "Handpan (audio)" in u and "ja" not in u.split("(")[0], u)
pruef("Urteil: ältere Mischpult-Fassung ohne pegel_max → wie bisher",
      dt.ton_urteil({"spur": "X", "kanal": 0, "grund": ""}, True) == "Ton kam an: ja")
json.dump(dict(d, t=w.t - 500), open(dt.TON, "w", encoding="utf-8"))     # Zustand vom vorigen Abschnitt
e = dt.abschnitt(dt.PROGRAMME[0], 20, schlaf=w.schlaf, uhr=w.uhr)
pruef("Klang-Zustand aus einem früheren Abschnitt zählt nicht", "Streichfett" not in e["aktion"], e["aktion"])

# ---- Oberfläche lief während des Abschnitts neu an (8.12.2026 15:05: nur an der Wache zu sehen)
_pid_alt = dt.oberflaeche_pid
_pids = iter([100, 100, 200, 200, 200, 200])
dt.oberflaeche_pid = lambda dienst="zynthian": next(_pids, 200)
e = dt.abschnitt(dt.PROGRAMME[0], 40, schlaf=w.schlaf, uhr=w.uhr)
dt.oberflaeche_pid = _pid_alt
pruef("Bericht: Oberfläche lief zwischendurch neu an (neuer Prozess) – mit Kontext",
      "Oberfläche lief 1× zwischendurch neu an" in e["aktion"] and e["kontext"], e["aktion"])
# ---- Brücke von Barden Beats lief neu an (9.12.2026: 3× „Seite schwieg ? s“ – das „?“ hieß: neue Brücke)
_bp_alt, _jn_alt = dt.bruecke_pid, dt.journal
_bpids = iter([300, 300, 301, 301, 301, 301, 301, 301])
dt.bruecke_pid = lambda: next(_bpids, 301)
dt.journal = lambda dienst, von, bis, n=25: [f"2026-12-09T19:36:32 zynthian python3[1]: Absturz in {dienst}"]
dt._BRUECKE["pid"] = None
_imres = next(p_ for p_ in dt.PROGRAMME if p_[0] == "imres")
e = dt.abschnitt(_imres, 40, schlaf=w.schlaf, uhr=w.uhr)
dt.bruecke_pid, dt.journal = _bp_alt, _jn_alt
_kt = "\n".join(x for k_ in e["kontext"] for x in k_)
pruef("Bericht: Brücke von Barden Beats lief neu an – mit ihrem Protokoll",
      "Brücke (imres-bruecke) lief 1× neu an" in e["aktion"] and "journalctl -u imres-bruecke" in _kt
      and "Absturz in imres-bruecke" in _kt and dt._BRUECKE["pid"] == 301, (e["aktion"], _kt[:400]))
import subprocess as _sp  # noqa: E402
_cg = tempfile.mkdtemp()
os.makedirs(os.path.join(_cg, "zynthian.service"))
_p = _sp.Popen([sys.executable, "-c", "import time; time.sleep(20)", "zynthian_main.py"])
open(os.path.join(_cg, "zynthian.service", "cgroup.procs"), "w").write(f"{os.getpid()}\n{_p.pid}\n")
_cg_alt, dt.CGROUP = dt.CGROUP, _cg
for _ in range(200):                     # der Kindprozess zeigt seine Befehlszeile erst nach dem exec – kurz abwarten
    try:                                 # (auf einem ausgelasteten Rechner war die Prüfung sonst zufällig rot)
        if b"zynthian_main.py" in open(f"/proc/{_p.pid}/cmdline", "rb").read():
            break
    except OSError:
        pass
    time.sleep(0.01)
pruef("PID der Oberfläche aus der cgroup des Dienstes (ohne Befehl)", dt.oberflaeche_pid() == _p.pid)
dt.CGROUP = os.path.join(_cg, "gibt-es-nicht")
pruef("ohne cgroup: None statt Fehler", dt.oberflaeche_pid() is None)
dt.CGROUP = _cg_alt
_p.kill()

# ---- Mischpult ohne Synth: der Test legt sich einen Prüf-Synth an (im Hintergrund, höchstens 1×/min)
laeufe = []


class BrueckeOhneSynth(BrueckeAttrappe):
    cm = types.SimpleNamespace(engine_info={"JV/Obxd": {}, "JV/padthv1": {}})


br3 = BrueckeOhneSynth([dict(strips[0]), dict(strips[1])])
scr3 = types.SimpleNamespace(bridge=br3, selected=0, mode="mix", track_busy=None,
                             _run_track=lambda fn, txt, then=None: laeufe.append((fn, txt, then)))
zdt._pruef.update(t=-1e9, fehler="")
d3 = zdt.klang_herstellen(scr3, zg)
pruef("ohne Synth: Prüf-Synth (padthv1) wird über den Spur-Weg im Hintergrund angelegt",
      len(laeufe) == 1 and "Prüf-Synth „padthv1“ wird angelegt" in d3["grund"] and d3["spuren"], (d3, laeufe))
br3.action = lambda cid, op, wert=None: laeufe.append(("aktion", cid, op, wert)) or {"chain": 5}
laeufe[0][0]()
pruef("Prüf-Synth: track_add mit template=synth, eng und Titel",
      laeufe[-1][2] == "track_add" and laeufe[-1][3] == {"template": "synth", "eng": "JV/padthv1", "title": zdt.PRUEF_TITEL}, laeufe[-1])
zdt.klang_herstellen(scr3, zg)
pruef("Prüf-Synth: kein zweiter Versuch innerhalb einer Minute", sum(1 for x in laeufe if len(x) == 3) == 1)
laeufe[0][2]({"e": "Synth konnte nicht geladen werden"})
pruef("Prüf-Synth: Fehler steht im Grund", "Synth konnte nicht geladen werden" in zdt.klang_herstellen(scr3, zg)["grund"])
scr3.track_busy = "baut"
zdt._pruef.update(t=-1e9, fehler="")
pruef("Prüf-Synth: nie, solange das Mischpult gerade umbaut", "baut gerade um" in zdt.klang_herstellen(scr3, zg)["grund"]
      and sum(1 for x in laeufe if len(x) == 3) == 1)
# Dauertest 9.12.2026 18:22–18:35: nach einem Neustart der Oberfläche entstand „Dauertest-Synth 2“ (stumm), weil der
# gesicherte Prüf-Synth noch nicht geladen war → nie anlegen, solange der Zynthian lädt oder die Spur schon da ist
scr3.track_busy = None
zdt._pruef.update(t=-1e9, fehler="")
br3.zynthian_bereit = lambda: False
pruef("Prüf-Synth: nie, solange der Zynthian startet/einen Stand lädt", "lädt noch" in zdt.klang_herstellen(scr3, zg)["grund"]
      and sum(1 for x in laeufe if len(x) == 3) == 1)
br3.zynthian_bereit = lambda: True
br3.strips.append({"id": 9, "kind": "audio", "name": zdt.PRUEF_TITEL, "level": 0.7, "mute": False, "solo": False, "meter": [-99, -99]})
pruef("Prüf-Synth: Spur mit dem Namen gibt es schon (lädt noch) → kein zweiter",
      "lädt aber noch" in zdt.klang_herstellen(scr3, zg)["grund"] and sum(1 for x in laeufe if len(x) == 3) == 1)
# gibt es den Prüf-Synth, gehen die Töne an IHN – nicht an eine andere (vielleicht stumme) gewählte Spur
strips5 = [dict(strips[0]), {"id": 3, "kind": "synth", "name": "Streichfett", "level": 0.7, "mute": False, "solo": False, "meter": [-99, -99]},
           {"id": 8, "kind": "synth", "name": zdt.PRUEF_TITEL + " 2", "level": 0.7, "mute": False, "solo": False, "meter": [-99, -99]},
           {"id": 6, "kind": "synth", "name": zdt.PRUEF_TITEL, "level": 0.7, "mute": False, "solo": False, "meter": [-99, -99]}]
d5 = zdt.klang_herstellen(types.SimpleNamespace(bridge=BrueckeAttrappe(strips5), selected=1, mode="mix"), zg)
pruef("Töne an den Prüf-Synth (genau der Name vor „… 2“), nicht an die gewählte Spur", d5["spur"] == zdt.PRUEF_TITEL, d5)
# Spitzenpegel der Prüf-Spur aus den Pegeln, die das Mischpult ohnehin hat
strips4 = [dict(strips[0]), {"id": 7, "kind": "synth", "name": "Pad", "level": 0.7, "mute": False, "solo": False, "meter": [-80, -80]}]
scr4 = types.SimpleNamespace(bridge=BrueckeAttrappe(strips4), selected=1, mode="mix", strips=strips4)
d4 = zdt.klang_herstellen(scr4, zg)
strips4[1]["meter"] = [-18.0, -20.0]
zdt.pegel_merken(scr4)
strips4[1]["meter"] = [-60.0, -60.0]
zdt.pegel_merken(scr4)
pruef("Spitzenpegel der Prüf-Spur wird zwischen den Runden gemerkt",
      d4["pegel_max"] == -80.0 and zdt.klang_herstellen(scr4, zg)["pegel_max"] == -18.0, zdt._pegel)

# Fassungen oben im Bericht und Ruckler-Arten von Barden Beats (ab 1.6)
with tempfile.TemporaryDirectory() as tv:
    for n, v in (("zs", "9.7\n"), ("tekk", "1.0\n")):
        with open(os.path.join(tv, n), "w") as f:
            f.write(v)
    liste_v = (("ZynSimple", os.path.join(tv, "zs")), ("Tekk-Maschine", os.path.join(tv, "tekk")),
               ("Bard Hero", os.path.join(tv, "fehlt")))
    pruef("Fassungen: nur Installiertes", dt.versionen(liste_v) == "ZynSimple 9.7 · Tekk-Maschine 1.0", dt.versionen(liste_v))
    alt_v = dt.VERSIONEN
    dt.VERSIONEN = liste_v
    b = dt.bericht([{"name": "Barden Beats", "beginn": time.time(), "wechsel": 8.0, "ruckler": 3,
                     "ruckler_arten": {"ui": 2, "kern": 40}}], time.time() - 60, time.time(), "fertig")
    dt.VERSIONEN = alt_v
    pruef("Bericht nennt die Fassungen", b.splitlines()[1] == "Fassungen: ZynSimple 9.7 · Tekk-Maschine 1.0", b[:300])
    pruef("Bericht nennt Ruckler je Art", "3 Ruckler (von der Bühne gemeldet) (im Bühnen-Protokoll in diesem Abschnitt je Art: "
          "kern 40, ui 2)" in b, b)

# Ruckler-Arten nur aus diesem Abschnitt (die Brücke zählt in „arten“ die letzten 120 Einträge – „xrun 116“ je Runde)
w = Welt()
dt.aktiv = lambda dd: dd in w.an
dt.wechseln = w.wechseln
_alt_http = dt.http
t_vor = w.t - 3600
alle_ = ([{"t": t_vor, "art": "xrun"}] * 110 + [{"t": t_vor, "art": "kern"}] * 5
         + [{"t": (w.t + 5) * 1000, "art": "xrun"}, {"t": w.t + 6, "art": "kern"}, {"t": w.t + 7, "art": "ui"}])
dt.http = lambda url, daten=None, zeit=6: ({"liste": [h for h in alle_ if h["art"] in ("xrun", "ui", "ton")], "alle": alle_,
                                           "arten": {"xrun": 111, "kern": 6, "ui": 1}} if "haenger" in url else {})
e = dt.abschnitt(dt.PROGRAMME[2], 20, schlaf=w.schlaf, uhr=w.uhr)
dt.http = _alt_http
pruef("Barden Beats: Ruckler-Arten nur seit Beginn des Abschnitts", e.get("ruckler") == 2
      and e.get("ruckler_arten") == {"xrun": 1, "kern": 1, "ui": 1}, (e.get("ruckler"), e.get("ruckler_arten")))
# jeder Ruckler einzeln mit Uhrzeit, Art und Länge (7.12.2026: nur „ton 1“ – wann, wie lang?)
pruef("Barden Beats: Ruckler einzeln (nur seit Beginn, mit Art)", len(e.get("ruckler_einzeln") or []) == 2
      and "xrun (JACK-Aussetzer)" in e["ruckler_einzeln"][0] and "ui (Bedienung stand)" in e["ruckler_einzeln"][1],
      e.get("ruckler_einzeln"))
rt = dt._ruckler_text({"t": 1765108661.0, "art": "ton", "ms": 180, "cpu": 92.4, "temp": 41.2, "drossel": "", "info": "x"})
pruef("Ruckler-Zeile: Länge, Kern, Wärme", "ton (Ton im Browser stockte) 180 ms · vollster Kern 92 % · 41 °C · x" in rt, rt)
b = dt.bericht([dict(e, name="Barden Beats", wechsel=8.0)], w.t - 60, w.t + 60, "fertig")
pruef("Bericht zeigt die Ruckler einzeln unter dem Abschnitt", b.count("            Ruckler ") == 2, b[-600:])
pruef("kaputter Eintrag bricht den Bericht nicht", isinstance(dt._ruckler_text({"t": "x"}), str))
# Barden Beats 1.22 schreibt zu jedem Stillstand über 1 s die Ursache (Skript/Funktion) als „info“ – die gehört zum Ruckler
alle = [{"t": 1765108661.0, "art": "ui", "ms": 6203}, {"t": 1765108662.5, "art": "info", "ms": 6100,
        "info": "Ursache Stillstand: kulWahl (lautenwerk.js 5900 ms) · Stimmung spannung"},
        {"t": 1765108700.0, "art": "info", "info": "Ursache Stillstand: anderes (x.js 1100 ms)"}]
rt = dt._ruckler_text(alle[0], alle)
pruef("Ruckler-Zeile nennt die Ursache, die zeitlich dazugehört", "kulWahl (lautenwerk.js 5900 ms)" in rt and "anderes" not in rt, rt)
pruef("ohne passende Ursache wie bisher", "Ursache" not in dt._ruckler_text({"t": 1765108900.0, "art": "ui", "ms": 400}, alle))

# ---- Prüfer: hängt ein Programm (läuft, aber nicht bedienbar), wird es hart beendet – sonst lädt danach nichts mehr ----
w2 = Welt()
w2.result = "success"
gestoppt, haengt_bei_stop = [], set()


def lauf_pruefer(cmd, zeit=8):
    if cmd[:1] == ["systemctl"] and cmd[1] in ("stop", "kill"):
        gestoppt.append((cmd[1], cmd[-1]))
        if cmd[1] == "kill" or cmd[-1] not in haengt_bei_stop:
            w2.an.discard(cmd[-1])
    return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()


dt._lauf = lauf_pruefer
dt.aktiv = lambda d: d in w2.an
dt.wechseln = w2.wechseln
dt.ergebnis = lambda d: w2.result
dt.ziele_setzen = lambda wert="aus": []
dt.ziele_weg = lambda pfade, wert="aus": None
dt.messen = lambda: {"last": 1.0, "temp": 40.0, "frei": 6000}
dt.http = lambda url, daten=None, zeit=6: {}
dt.kennt_dauertest = lambda ziel: False
dt._kontext_sicher = lambda *a, **k: ["Kontext"]
kaputt = set()
dt.bereit = lambda ziel: ziel not in kaputt
dt.bereit_pruefen = lambda ziel: (ziel not in kaputt, ["Brücke /zyn/status: Antwort 200",
                                                      "die Seite meldet sich seit 45 s nicht mehr (Chromium „Da ist etwas schiefgelaufen“?)"])


def schlaf_kaputt(s_):
    w2.schlaf(s_)
    if "imres-buehne" in w2.an and w2.t - w2.gestartet.get("imres-buehne", w2.t) > 40:
        kaputt.add("imres")


e = dt.abschnitt(dt.PROGRAMME[2], 300, schlaf=schlaf_kaputt, uhr=w2.uhr)
pruef("Prüfer: Barden Beats läuft, Seite tot → Hänger erkannt", e.get("fehler") and "nicht mehr bedienbar" in e["meldung"]
      and "schiefgelaufen" in e["meldung"], e.get("meldung"))
pruef("Prüfer: hängendes Programm hart beendet, Abschnitt endet früh", ("stop", "imres-buehne") in gestoppt
      and "hart beendet" in e["meldung"] and e["ende"] - e["beginn"] < 120 and "imres-buehne" not in w2.an, e.get("meldung"))

# vor dem Wechsel: das Programm vorne hängt schon (z. B. im Mischpult wurde nichts mehr gezeichnet)
gestoppt.clear()
kaputt = {"tekk"}
w2.an = {"tekk-maschine"}
letzter = {"ziel": "tekk", "name": "Tekk-Maschine", "meldung": ""}
t = dt.vor_dem_wechsel("dj", letzter, schlaf=lambda s_: None)
pruef("vor dem Wechsel: hängendes Programm erkannt und beendet", "hing vor dem Wechsel" in t and ("stop", "tekk-maschine") in gestoppt
      and letzter.get("fehler") and "hart beendet" in letzter["meldung"], (t, letzter))
kaputt = set()
w2.an = {"tekk-maschine"}
pruef("vor dem Wechsel: gesundes Programm bleibt in Ruhe", dt.vor_dem_wechsel("dj", None, schlaf=lambda s_: None) == "")

# lässt sich ein Programm nicht freundlich beenden → KILL
gestoppt.clear()
haengt_bei_stop.add("tekk-maschine")
pruef("retten: nach freundlichem Stopp KILL", dt.retten("tekk-maschine", "Test") and ("kill", "tekk-maschine") in gestoppt)

# Wechsel bleibt hängen, weil das alte Programm nicht geht → zweiter Anlauf nach der halben Zeit
gestoppt.clear()
w2.an = {"tekk-maschine"}
alt_wechseln = w2.wechseln


def wechseln_blockiert(ziel):
    if "tekk-maschine" in w2.an:          # das alte Programm hängt beim Beenden – das neue kommt nicht
        w2.befehle.append(ziel)
        return
    alt_wechseln(ziel)


dt.wechseln = wechseln_blockiert
w2.befehle.clear()
e = dt.abschnitt(dt.PROGRAMME[1], 30, schlaf=w2.schlaf, uhr=w2.uhr)
pruef("zweiter Anlauf: altes Programm hart beendet, neues gestartet", w2.befehle == ["dj", "dj"] and "zynsimple-dj" in w2.an
      and ("kill", "tekk-maschine") in gestoppt and "zweiten Anlauf" in e["meldung"] and "Tekk-Maschine" in e["meldung"]
      and e["wechsel"] < dt.WECHSEL_GRENZE, (w2.befehle, e.get("meldung"), e.get("wechsel")))
pruef("zweiter Anlauf: Bericht bekommt den Kontext (warum erst im zweiten Anlauf)", e.get("kontext") == [["Kontext"]],
      e.get("kontext"))

# Wer startete/beendete? Journal aller Programme + JACK, nur Start-/Stopp-Zeilen, dazu offene Aufträge
aufrufe = []


def lauf_journal(cmd, zeit=8):
    aufrufe.append(cmd)
    if cmd[0] == "journalctl":
        out = ("2026-12-06T09:40:15 zynthian systemd[1]: Starting zynsimple-dj.service - DJ-Pult...\n"
               "2026-12-06T09:40:15 zynthian zynsimple-dj[1]: irgendeine Ausgabe\n"
               "2026-12-06T09:40:15 zynthian systemd[1]: Stopping zynsimple-dj.service - DJ-Pult...\n"
               "2026-12-06T09:40:15 zynthian systemd[1]: Starting zynthian.service - Zynthian...\n")
        return type("R", (), {"returncode": 0, "stdout": out})()
    return type("R", (), {"returncode": 0, "stdout": "123 zynthian.service start waiting\n"})()


dt._lauf = lauf_journal
_alt_which = dt.shutil.which
dt.shutil.which = lambda n: "/bin/" + n
ws = dt.wer_schaltete(0, 10)
dt.shutil.which = _alt_which
jc = next(c for c in aufrufe if c[0] == "journalctl")
pruef("wer_schaltete: alle Programm-Dienste und JACK im Journal", all(("-u", d) in zip(jc, jc[1:]) for d in
      ("zynthian.service", "zynsimple-dj.service", "jack2.service")), jc)
pruef("wer_schaltete: nur Start-/Stopp-Zeilen, offene Aufträge dabei", ws is not None and len(ws) == 4
      and "irgendeine" not in " ".join(ws) and "Starting zynthian.service" in ws[2] and "offene systemd-Aufträge" in ws[3], ws)
dt._lauf = lauf_pruefer

# ---- 11.70: von der Bühne gemeldete JACK-Aussetzer zählen als Ton-Aussetzer (13.12.2026: 118 gemeldet, oben stand „0“)
pruef("Aussetzer: 118 JACK-Aussetzer der Bühne zählen, auch wenn die Wache keinen sah",
      dt.aussetzer_gesamt(0, {"info": 2, "xrun": 118}) == 118, dt.aussetzer_gesamt(0, {"info": 2, "xrun": 118}))
pruef("Aussetzer: nicht doppelt (Wache und Bühne sehen dieselben)", dt.aussetzer_gesamt(5, {"xrun": 3}) == 5
      and dt.aussetzer_gesamt(2, {"xrun": 7}) == 7)
pruef("Aussetzer: ohne Meldung der Bühne bleibt die Zahl der Wache, Unsinn stört nicht",
      dt.aussetzer_gesamt(4, None) == 4 and dt.aussetzer_gesamt(0, {"ui": 3}) == 0 and dt.aussetzer_gesamt(1, {"xrun": "x"}) == 1)
_k = dt.kurzfassung([{"aussetzer": dt.aussetzer_gesamt(0, {"xrun": 118}), "wechsel": 5.0}], 0, 3600)
pruef("Aussetzer: stehen in der Kurzfassung oben", "118 Ton-Aussetzer" in _k, _k)
with open(os.path.join(HIER, "dj", "dauertest.py"), encoding="utf-8") as _f:
    pruef("Aussetzer: der Abschnitt nutzt die gemeinsame Zählung", 'aussetzer_gesamt(e["aussetzer"], e.get("ruckler_arten"))' in _f.read())

# ---- 11.76: nicht gemessen ist nicht null. Brach der Test ab, bevor gemessen werden konnte, stand in der letzten
# Zeile des Verlaufs „Last 0.00/0.00  0.0 °C  frei 0 MB“ – als wäre das Gerät kalt und leer (Bericht
# alles-2026-12-16_104748). Jetzt steht dort „–“.
_e_leer = {"name": "Mischpult", "beginn": 1_800_000_000.0, "ende": 1_800_000_060.0, "wechsel": 4.1, "aussetzer": 1,
           "last": None, "last_mittel": None, "temp": None, "frei": None, "aktion": "kein MIDI-Anschluss für Töne"}
_e_voll = dict(_e_leer, name="DJ-Pult", last=0.84, last_mittel=0.42, temp=47.3, frei=5120, aktion="")
_b = dt.bericht([_e_voll, _e_leer], _e_leer["beginn"], _e_leer["ende"], "BACK gehalten")
_verlauf = _b.split("Verlauf:")[1].splitlines()
_zeile_leer = next(x for x in _verlauf if "Mischpult" in x)
_zeile_voll = next(x for x in _verlauf if "DJ-Pult" in x)
pruef("Bericht: nicht gemessene Werte stehen als „–“, nicht als 0 (Spalten bleiben bündig)",
      "Last    –/   –" in _zeile_leer and "– °C" in _zeile_leer and "frei – MB" in _zeile_leer
      and "0.00" not in _zeile_leer, _zeile_leer)
pruef("Bericht: gemessene Werte stehen weiter als Zahlen", "0.42/0.84" in _zeile_voll and "47.3 °C" in _zeile_voll
      and "frei 5120 MB" in _zeile_voll, _zeile_voll)
_je = next(x for x in _b.splitlines() if x.startswith("  Mischpult") and "wärmste" in x)
pruef("Bericht: auch „Je Programm“ zeigt „–“ statt 0 und rechnet ohne None", "Last max     –" in _je
      and "wärmste    – °C" in _je and "Speicher – MB" in _je, _je)
pruef("messwert(): Zahlen bleiben bündig, None wird „–“", dt.messwert(1.5) == "1.50" and dt.messwert(None) == "   –"
      and dt.messwert(None, "{:d}", 1) == "–" and dt.messwert(True) == "   –", dt.messwert(None))
# gemessen wird nur, was wirklich gemessen wurde: ein Fehlschlag von messen() zieht den Schnitt nicht auf 0
pruef("Abschnitt sammelt keine Nullen, wenn messen() nichts liefert",
      'if isinstance(m.get(schluessel), (int, float))' in open(os.path.join(HIER, "dj", "dauertest.py"),
                                                               encoding="utf-8").read())

print("Dauertest-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
