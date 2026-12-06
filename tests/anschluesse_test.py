#!/usr/bin/env python3
"""Ein- & Ausgänge: Typ-Erkennung (Name, Takt, Kanal 10, Tonumfang), von Hand gewählter Typ, Rollen, Liste und Kurzzeile –
ohne JACK, mit nachgebauten Geräten."""
import os
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HIER), os.path.join(HIER, "stub")]
from zynsimple import anschluesse as A  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok else f"  ({info})"))
    fehler += 0 if ok else 1


j = 1000.0
pruef("Name: Neotone → Tonpercussion", A.erkennen("Neotone MIDI 1", {}, j)[0] == "tonperc")
pruef("Name: BeatStep Pro → Sequencer", A.erkennen("Arturia BeatStep Pro", {}, j)[0] == "sequencer")
pruef("Name: KeyStep → Keyboard", A.erkennen("Arturia KeyStep 32", {}, j)[0] == "tasten")
pruef("Name: TR-8S → Drums", A.erkennen("TR-8S", {}, j)[0] == "drums")
pruef("Takt + mehrere Kanäle → Sequencer", A.erkennen("", {"takt": j - 2, "kanaele": {0: 5, 9: 9}, "n": 14}, j)[0] == "sequencer")
pruef("nur Kanal 10 → Drums", A.erkennen("", {"kanaele": {9: 12}, "n": 12, "lo": 36, "hi": 51}, j)[0] == "drums")
pruef("großer Tonumfang → Keyboard", A.erkennen("", {"kanaele": {0: 20}, "n": 20, "lo": 40, "hi": 84}, j)[0] == "tasten")
pruef("enger Umfang, wechselnder Anschlag → Tonpercussion",
      A.erkennen("", {"kanaele": {0: 20}, "n": 20, "lo": 50, "hi": 69, "anschlaege": {3, 5, 8, 10, 12, 14}}, j)[0] == "tonperc")
pruef("nichts gehört → unbekannt", A.erkennen("", {}, j)[0] == "unbekannt")
pruef("DIN heißt nach dem Anschluss", A.anschluss_text("ttymidi:MIDI_in")[0] == "MIDI · DIN-Buchse")


class G:
    ports = {"ttymidi MIDI_in": 1, "Neotone": 2, "KeyStep 32": 3}
    ein_zahl = {"Neotone": 40}
    stat = {"Neotone": {"kanaele": {0: 30}, "n": 30, "lo": 50, "hi": 69, "anschlaege": {3, 5, 8, 9, 12}, "zeit": time.time() - 3},
            "ttymidi MIDI_in": {"kanaele": {0: 4, 1: 3, 9: 8}, "n": 15, "lo": 36, "hi": 70, "anschlaege": set(),
                                "zeit": time.time() - 5, "takt": time.time() - 1}}

    def ausgaenge(self):
        return ["ttymidi MIDI_out", "Streichfett"]


class B:
    geraete = G()


einst = {"handpan_geraet": "Neotone", "thru_ziel": "ttymidi MIDI_out"}
lst = A.liste(B(), einst, pegel=[-24.0, -120.0])
ein = {e["name"]: e for e in lst["ein"]}
pruef("Liste: alle MIDI-Eingänge + 2 Audio-Eingänge", len(lst["ein"]) == 5, [e["name"] for e in lst["ein"]])
pruef("Neotone: Tonpercussion, lenkt Klangteppich", ein["Neotone"]["typ"] == "tonperc" and "klang" in ein["Neotone"]["rollen"])
pruef("DIN: Sequencer (Takt), Kanäle genannt", ein["ttymidi MIDI_in"]["typ"] == "sequencer" and "Takt" in ein["ttymidi MIDI_in"]["info"]
      and "Kanal 1, 2, 10" in ein["ttymidi MIDI_in"]["info"], ein["ttymidi MIDI_in"])
pruef("KeyStep ohne Töne: am Namen erkannt, still", ein["KeyStep 32"]["typ"] == "tasten" and not ein["KeyStep 32"]["aktiv"])
pruef("Audio 1 mit Pegel: Instrument · Audio 2 still", ein["Audio 1"]["typ"] == "instrument" and ein["Audio 2"]["typ"] == "unbekannt")
pruef("aktive Eingänge stehen oben", lst["ein"][0]["aktiv"] and lst["ein"][1]["aktiv"])
pruef("Ausgänge: DIN mit Thru-Ziel, Synth erkannt", lst["aus"][0]["ziel"] and "Synth erkannt" in lst["aus"][1]["geraet"], lst["aus"])
neu = A.typ_setzen(einst, "midi:KeyStep 32", "drums")
einst.update(neu)
ein = {e["name"]: e for e in A.liste(B(), einst)["ein"]}
pruef("von Hand gewählt gilt vor der Erkennung", ein["KeyStep 32"]["typ"] == "drums" and not ein["KeyStep 32"]["auto"])
einst.update(A.typ_setzen(einst, "midi:KeyStep 32", "auto"))
pruef("„Automatisch“ nimmt die Wahl zurück", "midi:KeyStep 32" not in einst["anschluss_typ"])
k = A.kurz(A.liste(B(), einst, pegel=[-24.0, -120.0]))
pruef("Kurzzeile nennt die aktiven Eingänge", "MIDI USB (Handpan)" in k and "MIDI DIN (Sequencer)" in k, k)
pruef("Klangteppich-Quelle", "MIDI · USB" in A.klang_quelle(A.liste(B(), einst), einst))

if fehler:
    print(f"{fehler} Fehler")
    sys.exit(1)
print("Ein-&-Ausgänge-Test: alles in Ordnung")
