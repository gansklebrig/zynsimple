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
os.environ.update(ZS_DT_DATEN=os.path.join(tmp, "daten"), ZS_DIAG_ORDNER=os.path.join(tmp, "diag"),
                  ZS_DT_STOPP=os.path.join(tmp, "stopp"), ZS_DT_MARKE=os.path.join(tmp, "marke"),
                  ZS_SPIELT=os.path.join(tmp, "spielt"))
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
pruef("am Ende zurück ins Mischpult", w.befehle[-1] == "zynthian")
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

print("Dauertest-Test: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
