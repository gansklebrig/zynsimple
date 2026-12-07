# -*- coding: utf-8 -*-
"""Begleitung: Hören (Tonart, Tempo, Akzente, Phrase), Musiker (Bass, Arpeggio, Antworten), Ziele und Bedienung."""
import os
import random
import sys
import tempfile
import time
import types

T = tempfile.mkdtemp(prefix="zs-begl-")
os.environ["ZS_BEGLEITUNG"] = os.path.join(T, "begleitung.json")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import begleitung as B  # noqa: E402

FEHLER = []


def pruef(text, ok, info=""):
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"), flush=True)
    if not ok:
        FEHLER.append(text)


# D-Kurd-Handpan: D3 · A3 Bb3 C4 D4 E4 F4 G4 A4 – 120 BPM, betont auf 1 und 3
KURD = [50, 57, 58, 60, 62, 64, 65, 67, 69]
h = B.Hoerer()
t = 100.0
rnd = random.Random(3)
for i in range(24):
    note = 50 if i % 4 == 0 else KURD[1:][(i * 3) % 8]
    vel = 115 if i % 4 in (0, 2) else 60
    h.ton(t, note, vel)
    t += 0.5
a = h.auswerten(t, 20)
pruef("Grundton D, Moll", a["grundton"] == 2 and a["modus"] == "moll", (a["grundton"], a["modus"]))
pruef("Tempo 120 erkannt", a["bpm"] is not None and abs(a["bpm"] - 120) <= 3 and a["sicher"] >= 0.8, (a["bpm"], a["sicher"]))
pruef("Leiter enthält alle gespielten Töne", set(a["leiter"]) >= {n % 12 for _, n, _ in h.anschlaege}, a["leiter"])
pruef("Akzente: betonte Schläge am stärksten", a["akzente"][0] == 1.0 and a["akzente"][0] > a["akzente"][1], a["akzente"])
pruef("Akkord liegt in der Leiter", a["akkord"] and all(x in a["leiter"] for x in a["akkord"]["toene"]), a["akkord"])
pruef("Fenster 10 nimmt nur die letzten 10", h.auswerten(t, 10)["n"] == 10)

# Rubato (kein festes Tempo): kein Beat
h2 = B.Hoerer()
t2 = 0.0
for i in range(12):
    h2.ton(t2, rnd.choice(KURD), 90)
    t2 += rnd.uniform(0.2, 1.9)
pruef("unregelmäßig: kein Tempo erzwungen", h2.auswerten(t2)["beat"] is None or h2.auswerten(t2)["sicher"] >= 0.5)

# Phrase + Pause
h3 = B.Hoerer()
for k, n in enumerate([62, 64, 65, 69]):
    h3.ton(10 + k * 0.3, n, 90)
a3 = h3.auswerten(10 + 3 * 0.3 + 2.0)
pruef("Phrase der letzten 4 Töne", [n for _, n, _ in a3["phrase"]] == [62, 64, 65, 69], a3["phrase"])

# Antworten bleiben in der Leiter
for s in range(20):
    noten, art = B.antwort_phrase(a3["phrase"] if a3["phrase"] else [], a["leiter"], 0.8, random.Random(s))
    pruef(f"Antwort ({art}) bleibt in der Leiter", noten and all(n % 12 in a["leiter"] for _, n, _, _ in noten),
          noten) if s < 4 else None
    if not all(n % 12 in a["leiter"] for _, n, _, _ in noten):
        pruef("Antwort in der Leiter (Saat %d)" % s, False, noten)

# Musiker: Bass auf betonten Achteln, Arpeggio dort, wo nicht betont wird
m = B.Musiker(random.Random(1))
st = dict(B.GRUND)
ev = []
jetzt = t
for k in range(40):
    ev += m.schritte(jetzt, dict(a, pause=0.2), ["bass", "arpeggio"], st)
    jetzt += 0.05
bass = [e for e in ev if e[1] == "bass"]
arp = [e for e in ev if e[1] == "arpeggio"]
pruef("Bass spielt im Groove (Grundton tief)", len(bass) >= 2 and all(36 <= e[2] < 60 for e in bass), bass[:3])
pruef("Bass-Zeiten liegen im Achtel-Raster", all(abs(((e[0] - a["ursprung"]) / 0.25) - round((e[0] - a["ursprung"]) / 0.25)) < 0.01
                                                  for e in bass), bass[:3])
pruef("Arpeggio spielt Akkordtöne", all(e[2] % 12 in a["akkord"]["toene"] for e in arp), arp[:3])
# Pause: der Groove verstummt
m2 = B.Musiker(random.Random(1))
pruef("lange Pause: kein Bass, kein Arpeggio", not [e for e in m2.schritte(t + 10, dict(a, pause=10.0), ["bass", "arpeggio"], st)
                                                    if e[1] in ("bass", "arpeggio")])
# Antwort genau einmal je Phrase, in der Pause
m3 = B.Musiker(random.Random(2))
a3b = dict(a3, akkord=a["akkord"], leiter=a["leiter"])
e1 = m3.schritte(20.0, a3b, ["antwort"], st)
e2 = m3.schritte(20.1, a3b, ["antwort"], st)
pruef("Antwort in der Pause, genau einmal", len(e1) >= 3 and not e2, (len(e1), len(e2)))


# Begleitung mit Attrappen: Filter, Ziele, Ausgabe, Bedienung
class Chain:
    def __init__(self, cid, name, kind, mc=0):
        self.chain_id, self.title, self.kind, self.midi_chan = cid, name, kind, mc


class Bridge:
    def __init__(self):
        self.chains = [Chain(1, "Klangteppich", "audio"), Chain(2, "Pad", "synth", 3), Chain(3, "Bass", "synth", 5)]
        self.klang = types.SimpleNamespace(gesendet=[], ist_an=lambda: True)
        self.klang._senden = lambda b_: (self.klang.gesendet.append(b_), True)[1]
        self.geraete = types.SimpleNamespace(gesendet=[], jc=None, start=lambda: None)
        self.geraete.begleit_senden = lambda r, d: self.geraete.gesendet.append((r, d))

    def _chains(self):
        return self.chains

    def _kind(self, c):
        return c.kind

    def _name(self, c):
        return c.title

    def _chain(self, cid):
        return next(c for c in self.chains if c.chain_id == cid)

    def zynthian_bereit(self):
        return True


br = Bridge()
bg = B.Begleitung(br, {"handpan_geraet": "Neotone", "handpan_kanal": 0})
# 7.12.2026: Begleitung aus → die Seite zeigte „noch keine Töne“, obwohl der Klangteppich die Handpan hörte.
# Zuhören (Tonart, Tempo, Punkte im Bild) läuft immer, gespielt wird nur, wenn sie an ist.
pruef("ausgeschaltet: hört trotzdem zu", not bg.st["an"] and bg._faden is not None and bg._faden.is_alive())
bg.midi("Neotone", 0, 0x90, 62, 100)
bg.midi("Neotone", 1, 0x90, 63, 100)
bg.midi("KeyStep", 0, 0x90, 64, 100)
bg.midi("Neotone", 0, 0x80, 62, 0)
for _ in range(100):
    if bg.zeiten:
        break
    time.sleep(0.01)
time.sleep(0.1)
pruef("nur die Handpan wird gehört (Gerät + Kanal, nur Anschläge) – auch ausgeschaltet", [x[1] for x in bg.zeiten] == [62], list(bg.zeiten))
pruef("ausgeschaltet: spielt nichts", not br.geraete.gesendet and not br.klang.gesendet, (br.geraete.gesendet, br.klang.gesendet))
pruef("auto-Ziele: Bass → erste Synth-Spur, Antwort → letzte", bg._ziel_aufgeloest("bass") == "synth:2"
      and bg._ziel_aufgeloest("antwort") == "synth:3")
bg._senden("bass", "an", 38, 100)
pruef("Synth-Ziel: MIDI auf dem Kanal der Spur", br.geraete.gesendet[-1] == ("bass", bytes([0x93, 38, 100])), br.geraete.gesendet)
bg.st["ziele"]["arpeggio"] = "teppich"
bg._senden("arpeggio", "an", 62, 80)
bg._senden("arpeggio", "aus", 62, 0)
pruef("Teppich-Ziel: N/O direkt an den Klangkern", br.klang.gesendet[-2:] == ["N 62 80", "O 62"], br.klang.gesendet)
bg.st["an"] = True
bg._harmonie(a)
pruef("Teppich folgt der Harmonie: R Grundton Leiter", br.klang.gesendet[-1].startswith(f"R {48 + a['akkord']['grund']} "),
      br.klang.gesendet[-1])
n_ = len(br.klang.gesendet)
bg._harmonie(a)
pruef("gleiche Harmonie wird nicht dauernd neu geschickt", len(br.klang.gesendet) == n_)
bg.fest_um()
a_neu = dict(a, akkord={"grund": (a["akkord"]["grund"] + 5) % 12, "toene": [0, 4, 7]})
bg._harmonie(a_neu)
pruef("Harmonie festhalten: nichts Neues", len(br.klang.gesendet) == n_)
bg.fest_um()
pruef("Stil weiter", bg.stil_weiter() == "Puls" and bg.rollen() == ["bass", "arpeggio"], bg.rollen())
pruef("F3: Antworten dazu", bg.rolle_um("antwort") and "antwort" in bg.rollen())
pruef("F4: Bass aus", not bg.rolle_um("bass") and "bass" not in bg.rollen())
bg.stil_setzen("dialog")
pruef("neuer Stil setzt die Einzel-Schalter zurück", bg.rollen() == ["teppich", "antwort"])
pruef("Fenster 10/20/30", bg.fenster_weiter(1) == 30 and bg.fenster_weiter(1) == 30 and bg.fenster_weiter(-2) == 10)
pruef("Regler in Grenzen", 0 <= bg.wert("dichte", 1) <= 1 and bg.wert("staerke", grund=True) == B.GRUND["staerke"])
opts = [k for k, _ in bg.ziel_optionen()]
pruef("Ziele: auto, Teppich, Streichfett, Synth-Spuren, aus", opts[:3] == ["auto", "teppich", "din"] and "synth:3" in opts and opts[-1] == "aus")
bg.ziel_weiter("bass")
pruef("Ziel weiterschalten", bg.st["ziele"]["bass"] == "teppich")
# Antwort wird abgebrochen, wenn man weiterspielt
bg._planen(time.monotonic() + 5, "antwort", 70, 90, 0.3)
bg._antwort_abbrechen()
pruef("weiterspielen: geplante Antwort fällt weg", not [e for e in bg._plan if e[3] == "antwort"])
# Zustand übersteht den Neustart
bg.merken()
from zynsimple import hintergrund  # noqa: E402
hintergrund.schreiber_warten(3.0)
bg2 = B.Begleitung(Bridge(), {})
pruef("Zustand übersteht den Neustart", bg2.st["fenster"] == 10 and bg2.st["stil"] == "dialog", bg2.st)
bg2.st["an"] = False
bild = bg.bild()
pruef("Bild-Daten vollständig", {"stil_text", "rollen", "bpm", "akzente", "zeiten", "grundton"} <= set(bild))
print()
print("Begleitung-Test:", "alles in Ordnung" if not FEHLER else f"{len(FEHLER)} FEHLER")
sys.exit(1 if FEHLER else 0)
