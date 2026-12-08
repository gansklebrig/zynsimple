# -*- coding: utf-8 -*-
"""
zyngemeinsam.kanaele – MIDI-Kanal-Einstellungen, die für ALLE Apps gelten.

Seit API 2 nur noch eine Sicht auf den MIDI-Weg (zyngemeinsam.midiweg, Datei /zynthian/zynthian-my-data/midi-weg.json) –
für Apps, die noch die alten Namen nutzen. midi.json wird als Spiegel weiter geschrieben (install.sh, Wache).
Alte Schlüssel:
  din_thru        MIDI-Thru an der DIN-Buchse (Handpan/Keytar rein → Streichfett raus), Standard an
  thru_kanal_ein  nur dieser Kanal geht durch (0 = alle)
  thru_kanal_aus  Kanal umschreiben auf (0 = wie gekommen)
  eingang         {quelle: kanal}  auf welchem Kanal ein Gerät spielt (0 = alle / selbst erkennen), z. B. {"din": 0}
  thru_regeln     weitere Thru-Wege [{"von": "usb:beatstep-pro", "nach": "din", "kanal_rein": 0, "kanal_raus": 0, "takt": false}]
  takt_quelle     "auto" oder eine Quelle („din“, „usb:…“) – wer die Clock gibt
  midi_verteiler  der gemeinsame MIDI-Verteiler (Dienst zyngemeinsam-midi) statt der alten Wege, Standard aus

Für Menüs: zeilen() liefert fertige Zeilen für ein flaches Menü (jede App übernimmt sie 1:1):
    {"schluessel", "text", "wert", "art": "dreh"|"ok", "hinweis"}
  weiter(schluessel, +1/-1) stellt um und speichert sofort (antippen = +1, Drehregler = ±1).
Neue Apps nehmen besser midiweg.zeilen() / midiweg.thru() / midiweg.takt().
"""
import os

from . import DATEN

PFAD = os.environ.get("ZG_MIDI_JSON", os.path.join(DATEN, "midi.json"))
ZS_JSON = os.environ.get("ZS_JSON", "/zynthian/zynthian-my-data/zynsimple/zynsimple.json")

STANDARD = {
    "midi_verteiler": False,
    "din_thru": True,
    "thru_kanal_ein": 0,
    "thru_kanal_aus": 0,
    "eingang": {},
    "thru_regeln": [],
    "takt_quelle": "auto",
}
ALT_ZS = ("din_thru", "thru_kanal_ein", "thru_kanal_aus")


def _kanal(k):
    try:
        k = int(k or 0)
    except (TypeError, ValueError):
        return 0
    return k if 1 <= k <= 16 else 0


def laden():
    """→ dict mit allen alten Werten. Seit API 2 kommt alles aus dem MIDI-Weg (midiweg, eine Datei midi-weg.json);
    beim ersten Mal übernimmt midiweg die alten Speicher (midi.json, zynsimple.json …)."""
    from . import midiweg
    erg = dict(STANDARD)
    erg.update(midiweg.alt_ansicht())
    erg["thru_kanal_ein"] = _kanal(erg.get("thru_kanal_ein"))
    erg["thru_kanal_aus"] = _kanal(erg.get("thru_kanal_aus"))
    if not isinstance(erg.get("eingang"), dict):
        erg["eingang"] = {}
    if not isinstance(erg.get("thru_regeln"), list):
        erg["thru_regeln"] = []
    return erg


def speichern(**werte):
    """Werte setzen und atomar speichern – im MIDI-Weg. midiweg spiegelt die alten Schlüssel weiter nach midi.json
    (ganz) und zynsimple.json (Thru-Werte, nur geänderte): DJ-Pult und Mischpult lesen sie dort, bis alles umgestellt ist."""
    from . import midiweg
    midiweg.alt_setzen(**werte)
    return laden()


def thru_kanaele():
    d = laden()
    return d["thru_kanal_ein"], d["thru_kanal_aus"]


def eingang(quelle):
    return _kanal(laden()["eingang"].get(quelle, 0))


def eingang_setzen(quelle, kanal):
    e = dict(laden()["eingang"])
    e[quelle] = _kanal(kanal)
    return speichern(eingang=e)


def thru_regeln(d=None):
    """Alle Thru-Wege, die der Verteiler anwendet: der DIN-Weg aus den Grundeinstellungen + weitere Regeln."""
    d = d or laden()
    regeln = []
    if d.get("din_thru", True):
        regeln.append({"von": "din", "nach": "din", "kanal_rein": d["thru_kanal_ein"], "kanal_raus": d["thru_kanal_aus"],
                       "takt": False})
    for r in d.get("thru_regeln", []):
        if isinstance(r, dict) and r.get("von") and r.get("nach") and r.get("an", True):
            regeln.append({"von": str(r["von"]), "nach": str(r["nach"]), "kanal_rein": _kanal(r.get("kanal_rein")),
                           "kanal_raus": _kanal(r.get("kanal_raus")), "takt": bool(r.get("takt", False))})
    td = d.get("takt_durch")            # Takt durchreichen (2.11): Clock/Start/Stop vom Takt-Gerät an den DIN-Ausgang,
    if isinstance(td, dict) and td.get("von") and td.get("nach"):                       # ohne eine einzige Note
        regeln.append({"von": str(td["von"]), "nach": str(td["nach"]), "kanal_rein": 0, "kanal_raus": 0, "takt": True,
                       "nur_takt": True})
    return regeln


# ---------------------------------------------------------------------------------------------------------
# Menüzeilen
# ---------------------------------------------------------------------------------------------------------
def wert_text(schluessel, d=None):
    d = d or laden()
    if schluessel == "din_thru":
        return "an" if d.get("din_thru", True) else "aus"
    if schluessel == "thru_kanal_ein":
        k = d["thru_kanal_ein"]
        return "alle Kanäle" if not k else f"nur Kanal {k}"
    if schluessel == "thru_kanal_aus":
        k = d["thru_kanal_aus"]
        return "wie gekommen" if not k else f"Kanal {k}"
    if schluessel == "midi_verteiler":
        return "an" if d.get("midi_verteiler") else "aus"
    if schluessel.startswith("eingang:"):
        k = _kanal(d["eingang"].get(schluessel[8:], 0))
        return "alle Kanäle" if not k else f"Kanal {k}"
    return str(d.get(schluessel, ""))


def zeilen(mit_verteiler=False, quellen=()):
    """Fertige Menüzeilen (flach): MIDI-Thru an/aus, Kanal rein, Kanal raus [, Eingang je Quelle] [, Verteiler]."""
    d = laden()
    z = [
        {"schluessel": "din_thru", "text": "MIDI-Thru an der DIN-Buchse", "wert": wert_text("din_thru", d), "art": "ok",
         "hinweis": "was am DIN-Eingang ankommt (Handpan, Keytar), geht an den DIN-Ausgang (Streichfett)"},
        {"schluessel": "thru_kanal_ein", "text": "MIDI-Thru: Kanal rein", "wert": wert_text("thru_kanal_ein", d),
         "art": "dreh", "hinweis": "nur dieser Kanal geht weiter · antippen = nächster"},
        {"schluessel": "thru_kanal_aus", "text": "MIDI-Thru: Kanal raus", "wert": wert_text("thru_kanal_aus", d),
         "art": "dreh", "hinweis": "z. B. Handpan Kanal 1 → Streichfett Kanal 5 · antippen = nächster"},
    ]
    for q in quellen:
        z.append({"schluessel": "eingang:" + q, "text": f"Eingang {q}: Kanal", "wert": wert_text("eingang:" + q, d),
                  "art": "dreh", "hinweis": "auf welchem Kanal das Gerät spielt (alle = selbst erkennen)"})
    if mit_verteiler:
        z.append({"schluessel": "midi_verteiler", "text": "Gemeinsamer MIDI-Verteiler", "wert": wert_text("midi_verteiler", d),
                  "art": "ok", "hinweis": "ein Dienst für alle Apps statt eigener Wege · aus = bisheriger Weg"})
    return z


def weiter(schluessel, richtung=1):
    """Wert einer Menüzeile umstellen und speichern → neuer Text. (midi_verteiler nur speichern – umschalten mit
    zyngemeinsam.midi.verteiler_schalten(), das die Dienste umstellt.)"""
    d = laden()
    if schluessel in ("din_thru", "midi_verteiler"):
        speichern(**{schluessel: not bool(d.get(schluessel, schluessel == "din_thru"))})
    elif schluessel in ("thru_kanal_ein", "thru_kanal_aus"):
        speichern(**{schluessel: (d[schluessel] + (1 if richtung >= 0 else -1)) % 17})
    elif schluessel.startswith("eingang:"):
        q = schluessel[8:]
        eingang_setzen(q, (_kanal(d["eingang"].get(q, 0)) + (1 if richtung >= 0 else -1)) % 17)
    else:
        raise KeyError(schluessel)
    return wert_text(schluessel)
