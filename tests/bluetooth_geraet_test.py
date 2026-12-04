#!/usr/bin/env python3
"""🎧 Bluetooth am Gerät: der gemeinsame Verwalter (dj/bluetooth_verwalter.py) für Mischpult und DJ-Pult-Menü.
Prüft mit einer Attrappe für die bluetooth.py-Aufrufe: nichts wartet (Befehle laufen im Hintergrund-Faden), Stand und
Knöpfe, Verbinden/Trennen/Vergessen/Einrichten, Sperren (Dauertest, Auftritts-Modus, „es läuft noch etwas“) –
und den echten Weg über einen eigenen Prozess (Ersatz-Skript statt bluetooth.py, Zeitgrenze, kaputte Antwort)."""
import os
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = tempfile.mkdtemp(prefix="zs-bt-geraet-")
os.environ["ZS_DT_MARKE"] = os.path.join(T, "dauertest.laeuft")
os.environ["ZS_AUFTRITT"] = os.path.join(T, "auftritt-modus")
sys.path.insert(0, os.path.join(HIER, "dj"))
sys.path.insert(0, os.path.join(HIER, "tests"))
import bluetooth_verwalter as btv  # noqa: E402
from bt_attrappe import BtAttrappe  # noqa: E402

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + (f"  ({info})" if info and not ok else ""))
    fehler += 0 if ok else 1


def warten(v, sek=5.0):
    ende = time.monotonic() + sek
    while v.beschaeftigt() and time.monotonic() < ende:
        time.sleep(0.01)
    return not v.beschaeftigt()


# ---- Anfang: Stand holen, wartet nie ----
BT = BtAttrappe(eingerichtet=False, langsam=0.3)
v = btv.Verwalter(ausfuehren=BT)
pruef("vor dem ersten Stand: „schaut …“", v.kurz() == "schaut …" and v.eingerichtet() is None)
t0 = time.monotonic()
v.auffrischen()
pruef("auffrischen kehrt sofort zurück (Befehl dauert 0,3 s)", time.monotonic() - t0 < 0.1)
pruef("zweites auffrischen während des ersten: kein zweiter Aufruf", not v.auffrischen(sofort=True))
pruef("Stand da", warten(v) and v.stand is not None and v.stand.get("da"))
pruef("Kurz: noch nicht eingerichtet", v.kurz() == "noch nicht eingerichtet", v.kurz())
pruef("Stand-Zeilen: „noch nicht eingerichtet“ in Rot", any("noch nicht eingerichtet" in t and a == "schlecht" for t, a in btv.stand_zeilen(v)))
kn = btv.knoepfe(v)
pruef("Knöpfe: suchen · ▶ Musik (ohne Gerät nicht aktiv) · ⚙ einrichten",
      [k for k, *_ in kn] == ["suchen", "an", "einrichten"] and kn[1][2] is False and kn[1][1] == "▶ Musik auch über Bluetooth"
      and kn[0][1] == "🔍 Geräte suchen" and kn[2][1] == "⚙ Bluetooth-Ton einrichten")
n = len(BT.aufrufe)
pruef("frischer Stand: kein neuer Aufruf (höchstens alle 12 s)", not v.auffrischen() and len(BT.aufrufe) == n)

# ---- ▶ ohne Gerät: klare Meldung, kein Aufruf ----
ok, text = btv.knopf(v, "an")
pruef("▶ ohne Gerät: Meldung statt Befehl", not ok and "Erst ein Gerät" in text and len(BT.aufrufe) == n)

# ---- Auftritts-Modus: „einrichten“ startet nicht ----
open(os.environ["ZS_AUFTRITT"], "w").close()
ok, text = btv.knopf(v, "einrichten")
pruef("Auftritts-Modus: einrichten startet nicht", not ok and "Auftritts-Modus" in text and not v.arbeit and len(BT.aufrufe) == n)
os.remove(os.environ["ZS_AUFTRITT"])

# ---- einrichten ----
t0 = time.monotonic()
ok, text = btv.knopf(v, "einrichten")
pruef("einrichten: startet im Hintergrund, kehrt sofort zurück", ok and time.monotonic() - t0 < 0.1 and v.arbeit == "richtet ein")
pruef("währenddessen: Knopf zeigt „richtet ein …“, Zeile sagt, was läuft",
      any(t == "richtet ein …" for _, t, _a in btv.knoepfe(v)) and "richtet" in (btv.arbeit_zeile(v) or ""))
pruef("zweite Aktion während der Arbeit: abgewiesen mit Meldung", not v.suchen() and "Moment" in v.ergebnis["text"])
pruef("eingerichtet", warten(v) and v.eingerichtet() and v.ergebnis_frisch()["ok"])
pruef("danach kein ⚙-Knopf mehr", "einrichten" not in [k for k, *_ in btv.knoepfe(v)])

# ---- suchen → Geräte → verbinden ----
nr = v.nr
v.suchen()
pruef("suchen: „sucht …“ im Knopf", btv.knoepfe(v)[0][1] == "sucht …" and v.kurz() == "sucht …")
pruef("suchen fertig: Geräte da, Meldung mit Anzahl", warten(v) and len(v.geraete()) == 6 and "5 Audio-Geräte gefunden" in v.ergebnis["text"],
      v.ergebnis)
pruef("Nummer zählt hoch (Oberfläche zeichnet neu)", v.nr > nr)
pruef("Audio-Geräte vor der Tastatur", v.geraete()[-1]["name"] == "Tastatur")
boombox = next(g for g in v.geraete() if g["name"] == "Boombox")
pruef("Geräte-Wert: neu", btv.geraet_wert(boombox) == "neu")
ok, text = btv.antippen(v, boombox)
pruef("Gerät antippen: verbindet im Hintergrund", ok and v.arbeit == "verbindet" and "Boombox" in btv.arbeit_zeile(v))
pruef("verbunden, Musik an", warten(v) and v.stand["an"] and v.stand["verbunden"] and v.stand["ziel"] == "AA:BB:CC:00:00:02")
pruef("Kurz: „Boombox“ · Musik an", v.kurz() == "„Boombox“ · Musik an", v.kurz())
pruef("Stand-Zeilen: Gerät verbunden, Musik AN", [a for _, a in btv.stand_zeilen(v)][:2] == ["gut", "gut"])
pruef("Knopf jetzt: ■ Trennen", btv.knoepfe(v)[1][:2] == ("trennen", "■ Trennen"))
boombox = next(g for g in v.geraete() if g["name"] == "Boombox")
n = len(BT.aufrufe)
ok, text = btv.antippen(v, boombox)
pruef("schon verbunden: nochmal antippen tut nichts", not ok and "schon verbunden" in text and len(BT.aufrufe) == n)
tastatur = next(g for g in v.geraete() if g["name"] == "Tastatur")
btv.antippen(v, tastatur)
pruef("kein Audio-Gerät: Fehler steht da, nichts kaputt", warten(v) and not v.ergebnis["ok"] and "Koppeln" in v.ergebnis["text"]
      and v.stand["ziel"] == "AA:BB:CC:00:00:02")

# ---- trennen / ▶ wieder an ----
btv.knopf(v, "trennen")
pruef("getrennt: Musik aus, Gerät bleibt gewählt", warten(v) and not v.stand["an"] and v.stand["ziel"] and v.kurz() == "„Boombox“ · aus")
pruef("Knopf jetzt: ▶ Musik auch über Bluetooth (aktiv)", btv.knoepfe(v)[1] == ("an", "▶ Musik auch über Bluetooth", True))
btv.knopf(v, "an")
pruef("▶: Musik wieder an", warten(v) and v.stand["an"])

# ---- Dauertest: nichts ändern ----
open(os.environ["ZS_DT_MARKE"], "w").close()
n = len(BT.aufrufe)
pruef("Dauertest: Knöpfe wirken nicht", btv.knopf(v, "trennen") == (False, "") and btv.knopf(v, "suchen") == (False, ""))
pruef("Dauertest: Gerät antippen / vergessen wirken nicht", not btv.antippen(v, tastatur)[0] and not v.vergessen("AA:BB:CC:00:00:02")
      and not v.arbeit and len(BT.aufrufe) == n)
os.utime(os.environ["ZS_DT_MARKE"], (time.time() - 200, time.time() - 200))
pruef("alte Dauertest-Marke (> 90 s) sperrt nicht mehr", not btv.dauertest_laeuft())
os.remove(os.environ["ZS_DT_MARKE"])

# ---- vergessen ----
v.vergessen("AA:BB:CC:00:00:02", "Boombox")
pruef("vergessen: Ziel weg, Musik aus", warten(v) and not v.stand["ziel"] and not v.stand["an"]
      and all(g["mac"] != "AA:BB:CC:00:00:02" for g in v.geraete()))
pruef("Kurz: kein Gerät gewählt", v.kurz() == "kein Gerät gewählt")

# ---- alter Stand, der nach einer Aktion ankommt, überschreibt nichts ----
BT2 = BtAttrappe(langsam=0.0)
v2 = btv.Verwalter(ausfuehren=BT2)
v2._gen = 5
v2._stand_faden(4)                                  # Antwort einer Abfrage von vor der Aktion
pruef("veraltete Stand-Antwort wird verworfen", v2.stand is None)

# ---- Fehler der Attrappe → Meldung, kein Absturz ----
v3 = btv.Verwalter(ausfuehren=lambda a, z: (_ for _ in ()).throw(RuntimeError("kaputt")))
v3.suchen()
pruef("Ausnahme im Faden: Meldung statt Absturz, Arbeit endet", warten(v3) and not v3.ergebnis["ok"] and "kaputt" in v3.ergebnis["text"])
v3.auffrischen(sofort=True)
pruef("Ausnahme beim Stand: kein Hänger", warten(v3))

# ---- echter Weg: eigener Prozess (Ersatz-Skript), Zeitgrenze, kaputte Antwort ----
skript = os.path.join(T, "bluetooth_ersatz.py")
with open(skript, "w") as f:
    f.write("""import json, sys, time
a = sys.argv[1:]
if a[:1] == ["schlaf"]:
    time.sleep(5)
if a[:1] == ["kaputt"]:
    print("kein json"); sys.stderr.write("Traceback: etwas fehlt\\n"); sys.exit(1)
print("Hinweis vorher")
print(json.dumps({"da": True, "eingerichtet": True, "an": False, "ziel": "", "geraete": [], "args": a}))
""")
btv.SKRIPT = skript
btv.PYTHON = sys.executable
d = btv.befehl_ausfuehren(["stand"], 10)
pruef("eigener Prozess: letzte Zeile JSON wird gelesen", d.get("da") is True and d.get("args") == ["stand"], d)
t0 = time.monotonic()
d = btv.befehl_ausfuehren(["schlaf"], 0.5)
pruef("Zeitgrenze: Meldung statt Warten", "Zeitgrenze" in d.get("fehler", "") and time.monotonic() - t0 < 3, d)
d = btv.befehl_ausfuehren(["kaputt"], 5)
pruef("kaputte Antwort: Fehler mit letzter Zeile von stderr", "etwas fehlt" in d.get("fehler", ""), d)
btv.PYTHON = os.path.join(T, "gibt-es-nicht")
d = btv.befehl_ausfuehren(["stand"], 5)
pruef("Python fehlt: Meldung statt Absturz", "startet nicht" in d.get("fehler", ""), d)
btv.PYTHON = sys.executable
v4 = btv.Verwalter()                                  # Standardweg: eigener Prozess
v4.auffrischen(sofort=True)
pruef("Verwalter über eigenen Prozess: Stand kommt an", warten(v4, 10) and v4.stand and v4.stand.get("eingerichtet"))

# ---- echtes bluetooth.py als Prozess (ohne bluetoothctl): klare Auskunft ----
btv.SKRIPT = os.path.join(HIER, "dj", "bluetooth.py")
os.environ["ZS_BT_CTL"] = os.path.join(T, "kein-bluetoothctl")
os.environ["ZS_BT_KONF"] = os.path.join(T, "bluetooth.json")
os.environ["ZS_BT_STAND"] = os.path.join(T, "bt-stand.json")
d = btv.befehl_ausfuehren(["stand"], 20)
pruef("echtes bluetooth.py ohne Werkzeug: „da“ = nein mit Grund", d.get("da") is False and "bluetoothctl" in d.get("grund", ""), d)
v5 = btv.Verwalter()
v5.auffrischen(sofort=True)
pruef("… und der Verwalter sagt das in einer Zeile", warten(v5, 20) and "bluetoothctl" in v5.kurz(), v5.kurz())
pruef("… ohne Knopf „einrichten“ (es fehlt das Werkzeug, nicht die Pakete)", "einrichten" not in [k for k, *_ in btv.knoepfe(v5)])

print("Bluetooth am Gerät: alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
