#!/usr/bin/env python3
"""Autoconnect-Sperre (zynsimple/sperre.py): die Oberfläche wartet nie auf zynautoconnect.lock.

Nacht-Dauertest 2026-12-04, 07:12:32: Spur-Eingang umgeschaltet → Zynthians rebuild_audio_graph warf mitten in der
Sperre (IndexError: Eingang, den es nicht gibt) und ließ sie liegen → ZynSimples Rückfall rief rebuild_audio_graph()
im Tk-Faden → 20 s Hänger, Neustart der Oberfläche. Nachgestellt mit einer Attrappe, die sich wie der Zynthian
verhält (acquire_lock ohne try/finally).

Aufruf (im Repo): python3 tests/sperre_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import sys
import threading
import time
import types

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + ("" if ok or not info else f"  ({info})"))
    fehler += 0 if ok else 1


# ---- Attrappe des Zynthian: zynautoconnect mit Sperre, Kette, Ketten-Verwalter ----
za = types.ModuleType("zynautoconnect")
za.lock = threading.Lock()
za.ports = ["system:capture_1", "system:capture_2"]
za.get_audio_capture_ports = lambda: [types.SimpleNamespace(name=n) for n in za.ports]
za.request_audio_connect = lambda *a: None
za.request_midi_connect = lambda *a: None


def acquire_lock():                   # wie im Zynthian: wartet ohne Zeitgrenze
    za.lock.acquire()
    return True


za.acquire_lock = acquire_lock
za.release_lock = lambda: za.lock.release()
sys.modules["zynautoconnect"] = za


class Kette:
    kaputt = False

    def __init__(self):
        self.chain_id, self.audio_in, self.umbauten = 3, [1], 0

    def rebuild_audio_graph(self):     # wie zynthian_chain.rebuild_audio_graph: Sperre ohne try/finally
        if not za.acquire_lock():
            return
        if Kette.kaputt:                                  # Zynthian-Fehler mitten in der Sperre (liegen gelassen)
            Kette.kaputt = False
            raise IndexError("list index out of range")
        ports = za.get_audio_capture_ports()
        for i in range(0, len(self.audio_in), 2):
            a = self.audio_in[i]
            if a > len(ports):
                continue
            if i < len(self.audio_in) - 1:
                ports[self.audio_in[i + 1] - 1]          # IndexError, wenn es den Eingang nicht gibt
        self.umbauten += 1
        za.release_lock()


kette = Kette()


class CM:
    chains = {3: kette}
    kaputt = False

    def set_chain_audio_inputs(self, cid, inputs):
        kette.audio_in = inputs if inputs else ["SYSTEM"]
        if CM.kaputt:
            kette.audio_in = [1, 7]                       # Zynthian-Fehler: Paar mit Eingang, den es nicht gibt
        if kette.audio_in != ["SYSTEM"]:
            kette.rebuild_audio_graph()

    def rebuild_optimisation_cache(self):
        pass

    def remove_processor(self, *a):
        pass


bridge = types.SimpleNamespace(cm=CM(), _chain=lambda cid: kette, extras=None)
from zynsimple import sperre, tracks  # noqa: E402
t = tracks.Tracks(bridge, "/nicht/da")


def gemessen(fn):
    t0 = time.monotonic()
    try:
        r = fn()
    except Exception as e:
        r = e
    return r, time.monotonic() - t0


# 1) Sperre hängt (jemand hält sie fest) → sofort „gleich nochmal“, kein Warten
za.lock.acquire()
r, d = gemessen(lambda: t.set_inputs(3, [1, 2]))
pruef("Sperre belegt: Spur-Eingänge warten höchstens ~0,25 s, dann klarer Satz", isinstance(r, sperre.Belegt) and d < 1.0
      and "gleich nochmal" in str(r), (r, d))
za.lock.release()

# 2) Zynthian-Fehler mitten in der Sperre (liegengelassen) → Oberfläche wartet nicht, Sperre wieder frei, Umbau im Hintergrund
Kette.kaputt = True
r, d = gemessen(lambda: t.set_inputs(3, [1, 2]))
pruef("Fehler im Zynthian-Umbau: set_inputs kommt sofort zurück (< 1 s)", d < 1.0 and not isinstance(r, Exception), (r, d))
for _ in range(100):
    if not Kette.kaputt and sperre.frei(0):
        break
    time.sleep(0.02)
pruef("liegengelassene Sperre wieder freigegeben (sonst stünde auch der Autoconnect-Faden für immer)", sperre.frei(0.5))
for _ in range(100):      # erst wird die Sperre frei, gleich darauf der Grund notiert
    if sperre.letzte["fehler"]:
        break
    time.sleep(0.02)
pruef("Grund gemerkt (für die Anzeige)", "Sperre wieder freigegeben" in sperre.letzte["fehler"], sperre.letzte)
vorher = kette.umbauten
t.set_inputs(3, [1, 2])
for _ in range(100):
    if kette.umbauten > vorher:
        break
    time.sleep(0.02)
pruef("danach klappt der Umbau im Hintergrund wieder", kette.umbauten > vorher and kette.audio_in == [1, 2], (kette.umbauten, kette.audio_in))

# 3) Hintergrund-Umbau bei hängender Sperre: gibt nach der Grenze auf, meldet es, die Oberfläche merkt nichts
za.lock.acquire()
erg = []
th = sperre.im_hintergrund(lambda: erg.append("lief"), was="Test-Umbau", grenze=0.5, fertig=lambda ok, txt: erg.append((ok, txt)))
th.join(3)
za.lock.release()
pruef("Hintergrund-Umbau: Sperre hängt → nach der Grenze aufgegeben, Grund gemerkt (für die Anzeige)",
      erg and erg[-1][0] is False and "aufgegeben" in erg[-1][1] and "lief" not in erg and "Test-Umbau" in sperre.letzte["fehler"], erg)

# 4) Eingang, den es nicht gibt (nur 1 Eingang am Zynthian): gar nicht erst an den Zynthian geben
za.ports = ["system:capture_1"]
kette.audio_in = [1]
vorher = kette.umbauten
r, d = gemessen(lambda: t.toggle_input(3, 2))
pruef("Eingang 2 gibt es nicht: klarer Satz, kein Umbau, Sperre frei", isinstance(r, ValueError) and "nur 1" in str(r)
      and kette.umbauten == vorher and sperre.frei(0.1), (r, kette.umbauten))
za.ports = ["system:capture_1", "system:capture_2"]

# 5) Effekt entfernen (im Tk-Faden) bei belegter Sperre: sofort zurück
from zynsimple import extras  # noqa: E402
x = object.__new__(extras.Extras)
x.b = bridge
x.find_fx = lambda chain, i: types.SimpleNamespace(id=1)
za.lock.acquire()
r, d = gemessen(lambda: x.remove_fx(kette, 0))
za.lock.release()
pruef("Effekt entfernen bei belegter Sperre: sofort „gleich nochmal“", isinstance(r, sperre.Belegt) and d < 1.0, (r, d))

# 6) Freigeben nur, wenn die Ausnahme wirklich aus einer Zynthian-Funktion ohne try/finally kam
za.lock.acquire()
pruef("fremde Ausnahme: Sperre bleibt, wie sie ist", not sperre.nach_fehler_freigeben(ValueError("x")) and not sperre.frei(0))
za.lock.release()

# 7) Nacht-Dauertest 2026-12-07, 04:23:29: pruefen() war frei, danach hielt der Zynthian die Sperre, und _reconnect()
#    (request_audio_connect(True) → wartet ohne Grenze auf die Sperre) stand im Tk-Faden 20 s. Jetzt: im Hintergrund.
verbunden = []


def _verbinden_wie_zynthian(*a):
    za.lock.acquire()
    verbunden.append("audio")
    za.lock.release()


za.request_audio_connect = _verbinden_wie_zynthian
za.lock.acquire()
r, d = gemessen(lambda: t._reconnect())
r2, d2 = gemessen(lambda: [t._reconnect() for _ in range(20)])
pruef("Neu verbinden bei belegter Sperre: Oberfläche kommt sofort zurück", d < 0.2 and d2 < 0.5, (d, d2))
faeden = [th for th in threading.enumerate() if th.name == "zs-verbinden"]
pruef("mehrere Wünsche → höchstens ein wartender Faden", len(faeden) <= 1, len(faeden))
za.lock.release()
for _ in range(150):
    if verbunden and not [th for th in threading.enumerate() if th.name == "zs-verbinden"]:
        break
    time.sleep(0.02)
pruef("nach Freigabe wird verbunden (zusammengefasst, nicht 21×)", 1 <= len(verbunden) <= 2, verbunden)
za.request_audio_connect = lambda *a: None

# 8) Dauertest 2026-12-07, 13:10:27 und 14:13:42: pruefen() sah die Sperre frei, im selben Augenblick nahm ein
#    Hintergrund-Faden (Effekt tauschen) sie → set_chain_audio_inputs stand im Tk-Faden 2,2 s. Nachgestellt: pruefen()
#    lässt einen anderen Faden die Sperre 1,5 s halten, sobald es „frei“ gesagt hat.
echt_pruefen = sperre.pruefen
gehalten = threading.Event()


def _halter():
    za.lock.acquire()
    gehalten.set()
    time.sleep(1.5)
    za.lock.release()


def _pruefen_dann_belegt(*a, **k):
    echt_pruefen(*a, **k)
    threading.Thread(target=_halter, daemon=True).start()
    gehalten.wait(2)


sperre.pruefen = _pruefen_dann_belegt
za.ports = ["system:capture_1", "system:capture_2"]
kette.audio_in = [1]
vorher = kette.umbauten
r, d = gemessen(lambda: t.toggle_input(3, 2))
sperre.pruefen = echt_pruefen
pruef("Sperre wird direkt nach der Prüfung belegt: Oberfläche wartet trotzdem nicht (< 0,3 s)", d < 0.3 and r == [1, 2], (r, d))
pruef("neuer Stand sofort sichtbar (Spur zeigt Eingang 1+2)", kette.audio_in == [1, 2], kette.audio_in)
for _ in range(200):
    if kette.umbauten > vorher:
        break
    time.sleep(0.02)
pruef("Umbau folgt im Hintergrund, sobald die Sperre frei ist", kette.umbauten > vorher, kette.umbauten)
# Leere Auswahl = wirklich kein Eingang (nicht „SYSTEM“)
r = t.set_inputs(3, [])
pruef("alle Eingänge ab: Spur ohne Eingang", r == [] and kette.audio_in == [], (r, kette.audio_in))
for _ in range(100):
    if sperre.frei(0) and not [th for th in threading.enumerate() if th.name == "zs-umbau"]:
        break
    time.sleep(0.02)

print("\nSperren-Test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
