#!/usr/bin/env python3
"""Pad-Effekte im DJ-Pult: F1–F4 und ALT + F1–F4 (Ebene „Mischen“) sind acht Live-Effekte wie die PAD-FX-Tasten
eines DJ-Controllers oder die Live-Tasten der Tekk-Maschine – halten = an, loslassen = aus.
PAD blättert durch drei Seiten zu je acht Pads (24 Effekte ohne Menü); jede Seite ist frei belegbar.

Eine Quelle für die Liste: dieses Modul. dj-einrichten.py schreibt sie zusammen mit der Belegung in die
Mixxx-Einstellungen (ZynV5Config.pads / .padListe); die Ausführung je Effekt steht in Zynthian-V5-ZynSimple.js
(ZynV5.PAD_ART) – tests/pads_test.py prüft, dass beide Listen zusammenpassen.

Umbelegen: im DJ-Pult Pad halten + Drehregler drehen (loslassen = gespeichert) oder ☰ → „Pad-Effekte“.
Gespeichert wird in /zynthian/zynthian-my-data/dj/pads.json (eine Liste mit 24 Kennungen: Seite 1, 2, 3 zu je 8;
eine alte Liste mit 8 Kennungen gilt als Seite 1).
"""
import os
import sys

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.append(_HIER)          # auch wenn das Mischpult dieses Modul per Dateipfad lädt (hinten anhängen: verdrängt nichts)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre

DATEI = os.environ.get("ZS_PADS", "/zynthian/zynthian-my-data/dj/pads.json")

# (Kennung, Name, kurze Erklärung) – Reihenfolge = Reihenfolge beim Durchdrehen
EFFEKTE = [
    ("stotter", "Stotter", "wiederholt die letzte Achtel, solange gehalten"),
    ("stotter16", "Stotter schnell", "wie Stotter, aber Sechzehntel"),
    ("wirbel", "Wirbel", "Stotter, der jede Zählzeit schneller wird – zum Aufbauen"),
    ("roll1", "Schleife 1 Schlag", "wiederholt einen ganzen Schlag"),
    ("echo", "Echo", "Echo im Takt, der Titel bleibt voll – klingt aus"),
    ("dubecho", "Dub-Echo", "langes Echo mit Ping-Pong, hallt lange nach"),
    ("echoraus", "Echo-Ausstieg", "Titel geht ins Echo und ist weg – loslassen = wieder da"),
    ("hall", "Hall", "großer Hall, der Titel bleibt voll – klingt aus"),
    ("ferne", "Ferne", "weit weg: dumpf und viel Hall, klingt lange nach"),
    ("aufbau", "Aufbau", "Rauschen und Hochpass steigen 4 Takte – loslassen = Drop"),
    ("eis", "Eis", "friert den letzten Schlag als Hall-Fläche ein, der Titel ist weg"),
    ("weltraum", "Weltraum", "langes Echo in großem Hall – schwebt, klingt lange nach"),
    ("wolke", "Wolke", "großer Hall durch einen langsamen Phaser – eine wabernde Fläche"),
    ("tauchen", "Tauchen", "Filter geht langsam zu (wird dumpf)"),
    ("steigen", "Steigen", "Filter geht langsam auf (wird dünn)"),
    ("bassweg", "Bass weg", "Tiefen aus, solange gehalten"),
    ("stille", "Stille", "sofort ganz weg – loslassen = genau auf dem nächsten Schlag wieder da"),
    ("bass1", "Bass-Schnitt", "Bass sofort weg – kommt genau auf dem nächsten Schlag zurück"),
    ("break", "Break", "Tiefen und Mitten aus – nur noch Höhen"),
    ("gate", "Gate", "hackt den Klang im Achtel-Takt an und aus"),
    ("gate16", "Gate hart", "hackt im Sechzehntel-Takt – hart und schnell"),
    ("flanger", "Strudel", "Flanger"),
    ("phaser", "Phaser", "Phaser"),
    ("zerre", "Zerre", "Verzerrung"),
    ("bitcrusher", "Bitcrusher", "grob und kratzig"),
    ("tremolo", "Tremolo", "Lautstärke pumpt im Takt"),
    ("autopan", "Autopan", "wandert links ⇄ rechts"),
    ("rueck", "Rückwärts", "spielt rückwärts, danach an der richtigen Stelle weiter"),
    ("bremse", "Bandbremse", "Plattenteller bremst ab"),
    ("spinback", "Spinback", "Platte wird zurückgedreht"),
    ("", "frei", "nichts – Pad halten + Regler = Effekt wählen"),
]
IDS = [e[0] for e in EFFEKTE]
NAMEN = {e[0]: e[1] for e in EFFEKTE}
SEITEN = ["Live", "Flächen", "Breaks"]
# Ein Pad kann nur auf eine Spur eines Stem-Titels wirken: Belegung „hall@4“ = Hall nur auf den Gesang
SPUREN = ["ganzer Titel", "Drums", "Bass", "Melodie", "Gesang"]
NUR_GANZ = ("stotter", "stotter16", "wirbel", "roll1", "rueck", "bremse", "spinback", "")   # wirken immer aufs ganze Deck


def teilen(k):
    """„hall@4“ → ("hall", 4) · „hall“ → ("hall", 0)"""
    if isinstance(k, str) and "@" in k:
        i, _, sp = k.partition("@")
        return i, int(sp) if sp.isdigit() and 1 <= int(sp) <= 4 else 0
    return k, 0


def verbinden(i, spur):
    return f"{i}@{spur}" if i and spur and i not in NUR_GANZ else i


def name(k):
    i, sp = teilen(k)
    n = NAMEN.get(i, i) if i else "frei"
    return f"{n} · {SPUREN[sp]}" if sp else n
STANDARD = ["stotter", "echo", "hall", "bremse", "wirbel", "tauchen", "steigen", "bassweg",          # Seite 1 Live
            "eis", "weltraum", "wolke", "ferne", "dubecho", "gate", "flanger", "phaser",           # Seite 2 Flächen
            "stille", "bass1", "echoraus", "aufbau", "gate16", "break", "rueck", "spinback"]      # Seite 3 Breaks
ANZAHL = len(STANDARD)
TASTEN = ["F1", "F2", "F3", "F4", "ALT + F1", "ALT + F2", "ALT + F3", "ALT + F4"]


def tastenname(nr):
    """„Seite 2 · ALT + F3“"""
    return f"Seite {nr // 8 + 1} · {TASTEN[nr % 8]}"


def pruefen(liste):
    """Gültige Belegung aus irgendwas machen: 24 bekannte Kennungen, sonst Standard an der Stelle."""
    erg = list(STANDARD)
    if isinstance(liste, list):
        for i, k in enumerate(liste[:ANZAHL]):
            kennung, spur = teilen(k)
            if isinstance(kennung, str) and kennung in IDS:
                erg[i] = verbinden(kennung, spur)
    return erg


def laden():
    d = sicher.json_lesen(DATEI)
    if d is None:
        return list(STANDARD)
    try:
        return pruefen(d)
    except Exception:
        return list(STANDARD)


def speichern(liste):
    liste = pruefen(liste)
    try:
        sicher.json_schreiben(DATEI, liste, ascii=True)
    except OSError:
        pass
    return liste


def fuer_mixxx():
    """Was dj-einrichten.py in ZynV5Config schreibt."""
    return {"pads": laden(), "padListe": [[k, n] for k, n, _ in EFFEKTE], "padSeiten": SEITEN}
