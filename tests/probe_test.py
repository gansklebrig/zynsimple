#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
„Probe mitschreiben“ (zyngemeinsam.probe) – mit Attrappen statt Gerät:
  MIDI kommt / kommt nicht · Thru an / aus / falscher Kanal / nicht verbunden · Audio da / leise / weg · Soundkarte zu ·
  Spur stumm · Programmwechsel (zweites Programm, eigener Prozess) · endet von selbst nach der Höchstdauer ·
  Größe begrenzt (Mitschrift, Bericht, Zahl der Berichte) · Tasten gedrosselt · aus = kostet nichts · Upload-Ordner ·
  Zufallsdaten (Fuzz) werfen nie einen Fehler · Last gemessen.
Aufruf: python3 tests/probe_test.py
"""
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
TMP = tempfile.mkdtemp(prefix="zs-probe-test-")
os.environ.update(ZG_DATEN=TMP, ZG_PROBE=os.path.join(TMP, "probe"), ZG_PROBE_HALTER=os.path.join(TMP, "halter"),
                  ZG_MIDI_WEG=os.path.join(TMP, "midi-weg.json"), ZG_MIDI_AKTIV=os.path.join(TMP, "aktiv.json"),
                  ZG_MIDI_JSON=os.path.join(TMP, "midi.json"), ZS_JSON=os.path.join(TMP, "zynsimple.json"),
                  ZG_ALT_TEKK=os.path.join(TMP, "t.json"), ZG_ALT_BB=os.path.join(TMP, "b.json"), ZG_ALT_BH=os.path.join(TMP, "h.json"))
sys.path.insert(0, os.path.join(REPO, "gemeinsam"))
import zyngemeinsam  # noqa: E402
from zyngemeinsam import midiweg, probe  # noqa: E402

fehler = 0


def pruef(name, ok, mehr=""):
    global fehler
    print(("  ✓ " if ok else "  ✗ ") + name + (f"  [{mehr}]" if not ok and mehr else ""))
    if not ok:
        fehler += 1


def frisch():
    """Jeder Fall in einem leeren Ordner."""
    d = tempfile.mkdtemp(dir=TMP)
    probe.ORDNER, probe.MARKE = d, os.path.join(d, "laeuft.json")
    probe._st.update(an=False, marke=None, geprueft=0.0, mtime=None, name=None)
    probe._bericht_cache.clear()
    return d


GERAET = {"programm": "Mischpult", "mw.thru": "an", "mw.thru_kanal_rein": 0, "mw.thru_kanal_raus": 5, "mw.takt": "extern",
          "mw.handpan_anschluss": "din", "sk.zu": "nein", "sk.satz": "Soundkarten-Eingang offen", "din.halter": "ttymidi",
          "verteiler": "aus", "strom": "Strom gut"}
APP = {"fest": {"seite": "mix", "mithoerer": "ja", "thru_nach": "ttymidi:MIDI_out", "thru_direkt": "nein", "spur": "Handpan",
                "spur_stumm": "nein", "spur_fader": "80 %", "spur_fader_unten": "nein"},
       "mess": {"eingang_roh_db": -18.0, "spur_db": -20.0, "summe_db": -12.0}, "zaehler": {"ein_din": 0, "thru_n": 0}}


def lauf(noten=412, thru=True, geraet=None, app=None, kanal=1, minuten=3, takt=False, vor_ende=None):
    """Eine ganze Probe mit Attrappen: Handpan spielt `noten` Noten auf `kanal`, das Mischpult gibt sie (thru) weiter."""
    frisch()
    g = dict(GERAET, **(geraet or {}))
    a = {k: dict(v) for k, v in APP.items()}
    for k, v in (app or {}).items():
        a[k].update(v)
    t0 = time.time()
    m = probe.Mitschreiber("Mischpult", zustand=lambda: a, geraet_fest_fn=lambda teuer: dict(g), uhr=lambda: t0)
    probe.starten("Mischpult", warten=True, jetzt=t0)
    m.schritt(t0)
    for minute in range(minuten):
        for i in range(noten // minuten + (noten % minuten if minute == 0 else 0)):
            t = t0 + minute * 60 + 1 + i * 0.1
            b = bytes([0x90 | (kanal - 1), 50 + i % 9, 90])
            midiweg.aktivitaet("din", b, t)
            midiweg.aktivitaet("din", bytes([0x80 | (kanal - 1), 50 + i % 9, 0]), t + 0.05)
            if thru:
                midiweg.gesendet("din", bytes([0x94, b[1], b[2]]), t)
                a["zaehler"]["thru_n"] += 1
            a["zaehler"]["ein_din"] += 2
        if takt:
            midiweg.takt_melden("usb:tr-8s", 128.0, t0 + minute * 60 + 5)
        if vor_ende and minute == minuten - 1:
            vor_ende(a, g, m, t0 + minute * 60 + 30)
        m.schritt(t0 + (minute + 1) * 60 + 1)
    ende = t0 + minuten * 60 + 5
    probe.beenden("Mischpult", warten=True, jetzt=ende)
    m.schritt(ende + 1)
    name = probe.abschliessen(jetzt=ende + 10)
    u = probe.bericht(name)
    return u, probe.bericht_text(name), name


def glied(u, titel):
    return next(x for x in u["glieder"] if x["titel"] == titel)


print("1. API")
pruef("HAT_PROBE, API 2.12", getattr(zyngemeinsam, "HAT_PROBE", False) and zyngemeinsam.API_UNTERVERSION >= 12 and probe.HAT_PROBE)
frisch()
pruef("ohne Probe: an() falsch, kein Bericht, leere Liste", not probe.an() and probe.bericht() is None and probe.liste() == []
      and probe.bericht_text() == "" and probe.knopf_text() == ("○ Probe mitschreiben", False))

print("2. Alles gut: MIDI kommt, Thru an, Audio da")
u, text, name = lauf(takt=True)
hp, th = glied(u, "Handpan-MIDI kam an"), glied(u, "weitergeleitet an DIN-Out")
pruef("Handpan-MIDI kam an: ja, 412 Noten auf Kanal 1", hp["stufe"] == "gruen" and "ja, 412 Noten auf Kanal 1" in hp["satz"], hp["satz"])
pruef("weitergeleitet an DIN-Out: ja, 412 Noten auf Kanal 5", th["stufe"] == "gruen" and "ja, 412 Noten auf Kanal 5" in th["satz"], th["satz"])
pruef("Takt: kam von der TR-8S mit Tempo", glied(u, "Takt (MIDI-Clock)")["stufe"] == "gruen" and "128 BPM" in glied(u, "Takt (MIDI-Clock)")["satz"])
pruef("Audio am Eingang: ja – bis −18 dB", glied(u, "Audio am Eingang (roh)")["satz"] == "ja – bis −18 dB")
pruef("Spur stumm: nein · Fader 80 % · Pegel", "stumm: nein" in glied(u, "Handpan-Spur")["satz"] and "80 %" in glied(u, "Handpan-Spur")["satz"]
      and "−20 dB" in glied(u, "Handpan-Spur")["satz"])
pruef("Urteil grün: Die ganze Kette hat funktioniert", u["stufe"] == "gruen" and "ganze Kette" in u["ursache"], u["ursache"])
pruef("Dateiname probe-<Datum>.txt, Mitschrift danach weg", name.startswith("probe-20") and os.path.exists(os.path.join(probe.ORDNER, name + ".txt"))
      and not os.path.exists(os.path.join(probe.ORDNER, name + ".roh")) and not os.path.exists(probe.MARKE))
pruef("Bericht: Urteil oben, Verlauf mit Rohbytes, Zeitstempeln und Last", text.startswith("PROBE-BERICHT probe-")
      and "WAHRSCHEINLICHE URSACHE:" in text and "roh: 90325a" in text and "PROBE AN" in text and "PROBE AUS" in text
      and "LAST DES MITSCHREIBENS: Mischpult:" in text and "Rechenzeit" in text and "mw.thru = an" in text)
pruef("Rohbytes: höchstens N je Minute und Quelle", all(z.count(" 90") <= probe.ROH_JE_MINUTE + 2 for z in text.splitlines() if "MIDI EIN din" in z))

_m = probe.Mitschreiber("X")
_m.schritt()
pruef("der Mitschreiber-Faden behält seinen Namen (zg-probe) – andere Programme suchen Fäden nach Namen", _m.name == "zg-probe")

print("3. Thru aus")
u, text, _ = lauf(thru=False, geraet={"mw.thru": "aus"})
th = glied(u, "weitergeleitet an DIN-Out")
pruef("weitergeleitet an DIN-Out: nein – Thru war aus", th["stufe"] == "rot" and th["satz"] == "nein – Thru war aus", th["satz"])
pruef("Ursache + Was tun nennen den MIDI-Weg", u["stufe"] == "rot" and "Thru war aus" in u["ursache"] and "MIDI-Weg" in u["was_tun"], u["was_tun"])
pruef("Handpan kam trotzdem an (grün)", glied(u, "Handpan-MIDI kam an")["stufe"] == "gruen")

print("4. Thru an, aber falscher Kanal / nicht verbunden")
u, _, _ = lauf(thru=False, geraet={"mw.thru_kanal_rein": 2})
pruef("Kanalfilter: „lässt nur Kanal 2 durch, die Handpan spielt auf Kanal 1“",
      "nur Kanal 2 durch, die Handpan spielt auf Kanal 1" in glied(u, "weitergeleitet an DIN-Out")["satz"], glied(u, "weitergeleitet an DIN-Out")["satz"])
u, _, _ = lauf(thru=True, app={"fest": {"thru_nach": "nichts"}})
pruef("Thru an, Ausgang mit nichts verbunden → rot (auch wenn das Mischpult „gesendet“ zählt)",
      glied(u, "weitergeleitet an DIN-Out")["stufe"] == "rot" and "mit keiner Buchse verbunden" in glied(u, "weitergeleitet an DIN-Out")["satz"])
u, _, _ = lauf(thru=True, app={"fest": {"thru_nach": "nichts", "thru_direkt": "ttymidi:MIDI_in → ttymidi:MIDI_out"}})
pruef("direkt in JACK verbunden zählt als verbunden", glied(u, "weitergeleitet an DIN-Out")["stufe"] == "gruen")

print("5. MIDI kommt nicht")
u, _, _ = lauf(noten=0, thru=False)
hp = glied(u, "Handpan-MIDI kam an")
pruef("Handpan-MIDI kam an: nein – Kabel/Handpan prüfen", hp["stufe"] == "rot" and hp["satz"].startswith("nein") and "Kabel" in hp["was_tun"], hp["satz"])
pruef("weitergeleitet: nichts weiterzuleiten (kein zweites Rot)", glied(u, "weitergeleitet an DIN-Out")["stufe"] == "offen")
u, _, _ = lauf(noten=0, thru=False, geraet={"din.halter": "niemand"})
pruef("niemand liest die DIN-Buchse → steht in „Was tun“", "Niemand liest die DIN-Buchse" in glied(u, "Handpan-MIDI kam an")["was_tun"])
u, _, _ = lauf(noten=0, thru=False, app={"fest": {"mithoerer": "nein"}})
pruef("Mithörer des Mischpults lief nicht → steht in „Was tun“", "Mithörer" in glied(u, "Handpan-MIDI kam an")["was_tun"])

print("6. Audio weg / leise · Soundkarte zu · Spur stumm")
u, _, _ = lauf(app={"mess": {"eingang_roh_db": -120.0, "spur_db": -60.0, "summe_db": -60.0}})
pruef("Audio am Eingang: nichts – Klinkenkabel prüfen", glied(u, "Audio am Eingang (roh)")["stufe"] == "rot"
      and "Klinkenkabel" in glied(u, "Audio am Eingang (roh)")["was_tun"] and u["stufe"] == "rot")
u, _, _ = lauf(app={"mess": {"eingang_roh_db": -58.0}})
pruef("Audio am Eingang: nur −58 dB (gelb)", glied(u, "Audio am Eingang (roh)")["stufe"] == "gelb" and "−58 dB" in glied(u, "Audio am Eingang (roh)")["satz"])
u, _, _ = lauf(geraet={"sk.zu": "ja", "sk.satz": "Soundkarten-Eingang ist zu: ADC Left Input = No Select (Eingang abgeklemmt)"},
               app={"mess": {"eingang_roh_db": -120.0}})
pruef("Soundkarte zu: rot, mit Grund – und als Ursache VOR dem stillen Eingang",
      glied(u, "Soundkarten-Eingang")["stufe"] == "rot" and "No Select" in u["ursache"] and "Eingang öffnen" in u["was_tun"], u["ursache"])
u, _, _ = lauf(app={"fest": {"spur_stumm": "ja"}})
pruef("Spur stumm: ja → rot", glied(u, "Handpan-Spur")["stufe"] == "rot" and "stumm: ja" in glied(u, "Handpan-Spur")["satz"])
u, _, _ = lauf(app={"fest": {"spur": "keine"}})
pruef("keine Spur hört auf den Eingang → rot", "keine Spur" in glied(u, "Handpan-Spur")["satz"])
u, _, _ = lauf(noten=0, thru=False, app={"fest": {"spur_stumm": "ja"}})
pruef("zwei Ketten rot: MIDI UND Audio stehen in der Ursache", "Handpan-MIDI" in u["ursache"] and "Handpan-Spur" in u["ursache"])


def umstellen(a, g, m, t):
    g["mw.thru"] = "aus"
    a["fest"]["seite"] = "midiweg"
    probe.ereignis("taste", "PAD (mix)", t)
    for i in range(200):
        probe.ereignis("taste", f"F{i % 4 + 1} (mix)", t + i * 0.01)


print("7. Bedienung und Änderungen am MIDI-Weg")
u, text, _ = lauf(vor_ende=umstellen)
pruef("Änderung am MIDI-Weg steht mit Uhrzeit im Verlauf und im Ablauf", text.count("mw.thru = ") == 2 and "1 Änderungen am MIDI-Weg" in u["ablauf"], u["ablauf"])
pruef("Seitenwechsel gezählt", "1 Seitenwechsel" in u["ablauf"] and "seite = midiweg" in text)
pruef("Tasten gedrosselt: von 201 Tasten höchstens 40 je (Uhr-)Minute, der Rest nur gezählt",
      text.count("] taste: ") <= 2 * probe.TASTEN_JE_MINUTE + 1 and "weitere Tasten (nur gezählt)" in text, str(text.count("] taste: ")))

print("8. Programmwechsel: ein zweites Programm (eigener Prozess) schreibt in dieselbe Probe")
frisch()
t0 = time.time()
g = dict(GERAET)
m = probe.Mitschreiber("Mischpult", zustand=lambda: APP, geraet_fest_fn=lambda teuer: dict(g), uhr=lambda: t0)
probe.starten("Mischpult", warten=True, jetzt=t0)
m.schritt(t0)
midiweg.aktivitaet("din", bytes([0x90, 60, 100]), t0 + 1)
m.schritt(t0 + 61)
kind = f"""
import os, sys, time
sys.path.insert(0, {os.path.join(REPO, "gemeinsam")!r})
from zyngemeinsam import midiweg, probe
assert probe.an(), "die Probe muss den Programmwechsel überstehen"
m = probe.Mitschreiber("Tekk-Maschine", geraet_fest_fn=lambda teuer: {{"programm": "Tekk-Maschine"}})
m.schritt()
for i in range(7):
    midiweg.aktivitaet("din", bytes([0x92, 64, 90]))
    midiweg.gesendet("din", bytes([0x92, 64, 90]))
m._minute = 0
m.schritt()
print("KIND-OK")
"""
env = dict(os.environ, ZG_PROBE=probe.ORDNER, ZG_PROBE_HALTER=os.path.join(TMP, "halter-kind"))
r = subprocess.run([sys.executable, "-c", kind], env=env, capture_output=True, text=True, timeout=60)
pruef("zweites Programm sieht die laufende Probe und schreibt mit", "KIND-OK" in r.stdout, r.stdout[-200:] + r.stderr[-400:])
ende = time.time() + 2
probe.beenden("Zentrale", warten=True, jetzt=ende)
m.schritt(ende + 1)
name = probe.abschliessen(jetzt=ende + 10)
u, text = probe.bericht(name), probe.bericht_text(name)
pruef("Bericht: beide Programme, Wechsel im Ablauf", "Mischpult → Tekk-Maschine (1 Wechsel)" in u["ablauf"] and "[Tekk-Maschine] schreibt mit" in text, u["ablauf"])
pruef("Noten beider Programme zusammengezählt (1 + 7, Kanäle 1 und 3)", "ja, 8 Noten" in glied(u, "Handpan-MIDI kam an")["satz"]
      and "3 (7×)" in glied(u, "Handpan-MIDI kam an")["satz"], glied(u, "Handpan-MIDI kam an")["satz"])
pruef("beendet aus der Zentrale: steht im Verlauf", "[Zentrale] PROBE AUS" in text)

print("9. Endet von selbst (vergessen auszuschalten) – höchstens 2 Stunden")
frisch()
t0 = time.time()
m = probe.Mitschreiber("Mischpult", zustand=lambda: APP, geraet_fest_fn=lambda teuer: dict(GERAET), uhr=lambda: t0)
probe.starten("Mischpult", warten=True, jetzt=t0)
m.schritt(t0)
pruef("Höchstdauer 2 Stunden, auch wenn mehr verlangt wird", probe.MAX_S == 7200 and probe.stand(t0)["rest_s"] == 7200)
pruef("läuft nach 1:59 noch", m.schritt(t0 + 7140) is True and probe.stand(t0 + 7140)["an"])
pruef("nach 2 Stunden: Mitschreiber hört auf", m.schritt(t0 + 7201) is False)
pruef("Bericht entsteht erst, wenn jedes Programm seinen Rest schreiben konnte", probe.abschliessen(jetzt=t0 + 7202) is None)
name = probe.abschliessen(jetzt=t0 + 7210)
pruef("… und dann von selbst, mit dem Grund", bool(name) and "nach 120 min von selbst" in probe.bericht_text(name))
pruef("abschließen passiert genau einmal", probe.abschliessen(jetzt=t0 + 7300) is None and len(probe.liste()) == 1)
pruef("zweimal starten = eine Probe", probe.starten("A", warten=True) is True and probe.starten("B", warten=True) is False)
probe.beenden("Test", warten=True)
probe.abschliessen(sofort=True)

print("10. Größe begrenzt")
frisch()
t0 = time.time()
zaehler = [0]


def wild():
    zaehler[0] += 1
    return {"fest": {f"k{i}": "x" * 150 + str(zaehler[0]) for i in range(40)}, "mess": {"eingang_roh_db": -30.0}}


m = probe.Mitschreiber("Mischpult", zustand=wild, geraet_fest_fn=lambda teuer: dict(GERAET), uhr=lambda: t0)
probe.starten("Mischpult", warten=True, jetzt=t0)
for i in range(600):
    for k in range(50):
        midiweg.aktivitaet("din", bytes([0x90, 60, 100]), t0 + i * 2 + k * 0.01)
    m.schritt(t0 + i * 2)
roh = os.path.getsize(os.path.join(probe.ORDNER, probe.stand(t0)["name"] + ".roh"))
pruef(f"Mitschrift bleibt unter der Grenze ({roh // 1024} kB ≤ {probe.MAX_ROH // 1024} kB + ein Takt)", roh <= probe.MAX_ROH + 20_000, str(roh))
probe.beenden("Mischpult", warten=True, jetzt=t0 + 1300)
m.schritt(t0 + 1301)
name = probe.abschliessen(jetzt=t0 + 1310)
gr = os.path.getsize(os.path.join(probe.ORDNER, name + ".txt"))
pruef(f"Bericht bleibt unter der Upload-Grenze ({gr // 1024} kB ≤ {probe.MAX_TEXT // 1024} kB)", gr <= probe.MAX_TEXT + 2000
      and "in der Mitte ausgelassen" in probe.bericht_text(name), str(gr))
pruef("… und das Urteil steht trotzdem oben", probe.bericht(name)["glieder"][0]["titel"] == "Handpan-MIDI kam an")
for i in range(14):
    with open(os.path.join(probe.ORDNER, f"probe-2020-01-{i + 10}_120000.txt"), "w") as f:
        f.write("PROBE-BERICHT alt\n")
probe.aufraeumen()
pruef(f"höchstens {probe.MAX_BERICHTE} Berichte bleiben, der neueste ist dabei",
      len(probe.liste()) == probe.MAX_BERICHTE and probe.liste()[0]["name"] == name, str(len(probe.liste())))

print("11. Aus = kostet nichts; an = wenig (gemessen)")
frisch()
probe._midi["ein"].clear()
N = 200_000
b = bytes([0x90, 60, 100])
t1 = time.perf_counter()
for i in range(N):
    midiweg.aktivitaet("din", b, 1000.0 + i)
aus_s = time.perf_counter() - t1
pruef("Probe aus: es wird nichts gezählt", not probe._midi["ein"])
t0 = time.time()
m = probe.Mitschreiber("Mischpult", zustand=lambda: APP, geraet_fest_fn=lambda teuer: dict(GERAET), uhr=lambda: t0)
probe.starten("Mischpult", warten=True, jetzt=t0)
m.schritt(t0)
t1 = time.perf_counter()
for i in range(N):
    midiweg.aktivitaet("din", b, t0 + i * 0.001)
an_s = time.perf_counter() - t1
t1 = time.perf_counter()
for i in range(200):
    m.schritt(t0 + 1 + i * 2)
schritt_ms = (time.perf_counter() - t1) / 200 * 1000
print(f"     gemessen (dieser Rechner): je MIDI-Nachricht {aus_s / N * 1e6:.2f} µs ohne Probe, {an_s / N * 1e6:.2f} µs mit Probe "
      f"(Mehraufwand {max(0, an_s - aus_s) / N * 1e6:.2f} µs) · ein Takt des Mitschreibers {schritt_ms:.2f} ms alle {probe.TAKT_AN_S:.0f} s")
pruef("Mehraufwand je MIDI-Nachricht unter 20 µs, ein Takt unter 20 ms", (an_s - aus_s) / N < 20e-6 and schritt_ms < 20,
      f"{(an_s - aus_s) / N * 1e6:.1f} µs, {schritt_ms:.1f} ms")
probe.beenden("Mischpult", warten=True)
m.schritt(time.time() + 1)
probe.abschliessen(sofort=True)
m2 = probe.Mitschreiber("Mischpult", zustand=lambda: 1 / 0, geraet_fest_fn=lambda teuer: 1 / 0, uhr=time.time)
t1 = time.perf_counter()
for i in range(2000):
    m2.schritt()
pruef(f"ohne Probe: ein Takt = ein Dateiblick ({(time.perf_counter() - t1) / 2000 * 1e6:.0f} µs), der Zustand wird nie gefragt",
      (time.perf_counter() - t1) / 2000 < 0.002)

print("12. Fehler in der App stören nie")
frisch()
t0 = time.time()
m = probe.Mitschreiber("Mischpult", zustand=lambda: 1 / 0, geraet_fest_fn=lambda teuer: 1 / 0, uhr=lambda: t0)
probe.starten("Mischpult", warten=True, jetzt=t0)
ok = True
try:
    m.schritt(t0)
    m.schritt(t0 + 70)
except Exception as e:
    ok = False
    print("    ", e)
probe.beenden("Mischpult", warten=True, jetzt=t0 + 80)
m.schritt(t0 + 81)
name = probe.abschliessen(jetzt=t0 + 90)
pruef("Zustands-Funktion wirft: Mitschreiber läuft weiter, der Fehler steht im Bericht", ok and "zustand_fehler" in probe.bericht_text(name)
      and "geraet_fehler" in probe.bericht_text(name))

print("13. Zufallsdaten (Fuzz)")
rnd = random.Random(7)
ok, grund = True, ""
try:
    for runde in range(60):
        frisch()
        t0 = time.time()
        m = probe.Mitschreiber("Mischpult", zustand=lambda: rnd.choice([None, {}, APP, {"fest": {"spur": rnd.choice(["keine", "X", ""])},
                               "mess": {"eingang_roh_db": rnd.choice([None, -200.0, 3.0])}, "zaehler": {"thru_n": rnd.randint(0, 9)}}]),
                               geraet_fest_fn=lambda teuer: {k: rnd.choice([v, "aus", "ja", 7, ["a", "b"]]) for k, v in GERAET.items()
                                                             if rnd.random() < 0.7}, uhr=lambda: t0)
        probe.starten("Mischpult", warten=True, jetzt=t0)
        for i in range(rnd.randint(0, 300)):
            d = bytes(rnd.randint(0, 255) for _ in range(rnd.randint(1, 6)))
            rnd.choice([midiweg.aktivitaet, midiweg.gesendet])(rnd.choice(["din", "usb:x", "app", ""]), d, t0 + i)
            if rnd.random() < 0.1:
                probe.ereignis(rnd.choice(["taste", "seite", "x"]), "ä" * rnd.randint(0, 400), t0 + i)
            if rnd.random() < 0.05:
                m.schritt(t0 + i)
        with open(os.path.join(probe.ORDNER, probe.stand(t0)["name"] + ".roh"), "ab") as f:
            f.write(bytes(rnd.randint(0, 255) for _ in range(200)) + b'\n{"a":"midi","ein":{"din":{}}}\n[1,2]\n{"a":"fest"}\n{"a":"mess","mess":{}}\n')
        probe.bericht()
        probe.bericht_text()
        probe.beenden("Mischpult", warten=True, jetzt=t0 + 400)
        m.schritt(t0 + 401)
        name = probe.abschliessen(jetzt=t0 + 410)
        u = probe.bericht(name)
        if not u or len(u["glieder"]) != 8 or not u["ursache"] or not probe.bericht_text(name).startswith("PROBE-BERICHT"):
            ok, grund = False, f"Runde {runde}: {u}"
            break
except Exception:
    import traceback
    ok, grund = False, traceback.format_exc()[-600:]
pruef("60 Proben mit Zufalls-MIDI, kaputten Zeilen und Unsinn im Zustand: nie ein Fehler, immer 8 Glieder und ein Urteil", ok, grund)

print("14. Upload: eigener Ordner probe/, Datei probe-<Datum>.txt")
frisch()
lauf(noten=5)
os.environ["ZS_DIAG_PROBE"] = probe.ORDNER
spec = importlib.util.spec_from_file_location("diag", os.path.join(REPO, "dj", "diagnose-hochladen.py"))
diag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diag)
gesendet = []
diag.hochladen = lambda k, pfad, inhalt, nachricht: gesendet.append((pfad, inhalt)) or 201
merk = {}
n, f = diag.probe_senden({"repo": "x/y", "token": "t"}, "zynthian", merk)
pruef("Bericht geht nach zynthian/probe/probe-<Datum>.txt, ganz", n == 1 and f == 0 and gesendet[0][0].startswith("zynthian/probe/probe-20")
      and gesendet[0][0].endswith(".txt") and gesendet[0][1].startswith(b"PROBE-BERICHT"), str(gesendet[:1])[:200])
pruef("zweiter Lauf schickt nichts doppelt; „Alle Meldungen senden“ schickt jeden", diag.probe_senden({}, "zynthian", merk)[0] == 0
      and diag.probe_senden({}, "zynthian", alle=True)[0] == 1)
pruef("der Bericht bleibt auf dem Gerät (ohne Internet lesbar)", len(probe.liste()) == 1)

print("15. Weitere Programme (Tekk-Maschine, Barden Beats): je eine Zeile im Klartext")
frisch()
t0 = time.time()
tk = {"fest": {"seite": "raster", "ton": "JACK da", "takt_von": "TR-8S"}, "mess": {"summe_db": -6.0, "tempo_bpm": 124.0},
      "zaehler": {"luecken": 0, "thru_n": 0}}
m = probe.Mitschreiber("Tekk-Maschine", zustand=lambda: tk, geraet_fest_fn=lambda teuer: dict(GERAET, programm="Tekk-Maschine"), uhr=lambda: t0)
probe.starten("Mischpult", warten=True, jetzt=t0)
m.schritt(t0)
for i in range(212):
    midiweg.aktivitaet("din", bytes([0x90, 50 + i % 9, 90]), t0 + 1 + i * 0.1)
    midiweg.gesendet("din", bytes([0x94, 50 + i % 9, 90]), t0 + 1 + i * 0.1)
for i in range(48):
    midiweg.aktivitaet("usb:tr-8s", b"\xf8", t0 + 2 + i * 0.02)
probe.ereignis("taste", "PLAY · Start (raster)", t0 + 3)
m.schritt(t0 + 61)
u = probe.bericht()
pz = (u.get("programme") or [{}])[0]
pruef("laufende Probe: Zeile „Tekk“ mit Noten, Clock, Weitergabe und Ton", pz.get("titel") == "Tekk" and pz.get("stufe") == "gruen"
      and "Handpan-Noten kamen an: 212 auf Kanal 1" in pz.get("satz", "") and "Clock von TR-8S: ja, 124 BPM" in pz["satz"]
      and "weitergegeben an DIN: 212 Noten" in pz["satz"] and "Ton: JACK da, 0 Lücken, Spitze −6 dB" in pz["satz"], str(pz))
pruef("die Kette liest die Tekk-Noten mit (Handpan-MIDI kam an: grün)", glied(u, "Handpan-MIDI kam an")["stufe"] == "gruen" and len(u["glieder"]) == 8)
tk["fest"]["ton"] = "weg – JACK antwortet nicht"
tk["zaehler"]["luecken"] = 3
probe.ereignis("fehler", "Fehler abgefangen: KeyError 'x'", t0 + 70)
m.schritt(t0 + 122)
probe.beenden("Mischpult", warten=True, jetzt=t0 + 130)
m.schritt(t0 + 131)
name = probe.abschliessen(jetzt=t0 + 140)
u, text = probe.bericht(name), probe.bericht_text(name)
pz = (u.get("programme") or [{}])[0]
pruef("fertiger Bericht (aus dem Text gelesen): Ton weg = rot, Lücken und Fehler stehen in der Zeile", pz.get("titel") == "Tekk"
      and pz.get("stufe") == "rot" and "3 Lücken" in pz.get("satz", "") and "1 Fehler: Fehler abgefangen" in pz["satz"] and pz.get("was_tun"), str(pz))
pruef("Text: Abschnitt PROGRAMME zwischen Kette und Ablauf, Kette bleibt bei 8 Gliedern", "\nPROGRAMME" in text and "\n  ✗ Tekk: " in text
      and text.index("KETTE:") < text.index("PROGRAMME") < text.index("ABLAUF:") and len(u["glieder"]) == 8)
pruef("Verlauf nennt das Programm je Zeile", "[Tekk-Maschine] taste: PLAY · Start (raster)" in text and "[Tekk-Maschine] fehler:" in text)
zl = [{"t": 10, "p": "Mischpult", "a": "start", "max_s": 60}, {"t": 10, "p": "Tekk-Maschine", "a": "dabei"}, {"t": 10, "p": "Tekk-Maschine/Ton", "a": "dabei"},
      {"t": 70, "p": "Tekk-Maschine/Ton", "a": "midi", "ein": {"din": {"noten": 7, "kanaele": {"2": 7}}}, "aus": {}},
      {"t": 70, "p": "Tekk-Maschine", "a": "mess", "mess": {"tempo_bpm": [140, 140, 140]}, "zaehler": {}},
      {"t": 71, "p": "Barden Beats", "a": "dabei"}, {"t": 72, "p": "Zentrale", "a": "dabei"}, {"t": 73, "p": "DJ-Pult", "a": "dabei"},
      {"t": 74, "p": "Gerät", "a": "fest", "neu": {"programm": "Tekk-Maschine"}}]
u = probe.auswerten(zl)
pruef("Prozesse eines Programms zählen zusammen; Mischpult, DJ-Pult, Zentrale, Gerät bekommen keine Zeile",
      [x["titel"] for x in u["programme"]] == ["Barden Beats", "Tekk"] and "7 auf Kanal 2" in u["programme"][1]["satz"]
      and "eigener Takt, 140 BPM" in u["programme"][1]["satz"] and "nichts weitergegeben" in u["programme"][1]["satz"], str(u["programme"]))
pruef("ohne weitere Programme: keine Zeile, kein Abschnitt (Bericht wie bisher)", lauf(noten=5)[0]["programme"] == [] and "PROGRAMME" not in lauf(noten=5)[1])
pruef("Zähler: der Stand beim Einstieg steht in der Mitschrift – auch Lücken aus der ersten Minute zählen",
      "[Tekk-Maschine] Zähler beim Einstieg: luecken=0 · thru_n=0" in text and "3 Lücken" in pz.get("satz", ""))
pruef("API 2.13 angekündigt", probe.HAT_PROGRAMM_ZEILEN and zyngemeinsam.API_UNTERVERSION >= 13)

shutil.rmtree(TMP, ignore_errors=True)
print("\nProbe-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
