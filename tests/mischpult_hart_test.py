#!/usr/bin/env python3
"""Mischpult, harte Fälle (Fehlersuche Dezember 2026) – kleine Prüfungen, die nicht in den Zufallstest gehören:

  1. Update vom Handy (hochgeladene ZIP) und vom USB-Stick halten sich an dieselben Sperren wie das Update von GitHub
     (Auftritts-Modus, „Updates für heute sperren“, laufender Dauertest).

Aufruf (im Repo): python3 tests/mischpult_hart_test.py   → Rückgabe 1, wenn etwas schiefging"""
import os
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
T = tempfile.mkdtemp(prefix="mischpult-hart-")
os.environ.update(ZS_AUFTRITT=os.path.join(T, "auftritt-modus"), ZG_DATEN=os.path.join(T, "zg"),
                  ZS_UPDATE_PROTOKOLL=os.path.join(T, "update.log"), ZS_DATEN=T)
sys.path[:0] = [REPO, os.path.join(HIER, "stub")]

fehler = 0


def pruef(text, ok, info=""):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text + (f"  [{info}]" if info and not ok else ""))
    fehler += 0 if ok else 1


def wirft(fn, *a):
    try:
        fn(*a)
    except ValueError as e:
        return str(e)
    except Exception as e:                      # etwas anderes als die erwartete Absage
        return f"!{type(e).__name__}: {e}"
    return ""


# ---------------------------------------------------------------------------------------------------------
# 1. Update-Sperren gelten für jeden Weg
# ---------------------------------------------------------------------------------------------------------
from zynsimple import web, dauertest, auftritt   # noqa: E402

dauertest.MARKE = os.path.join(T, "dauertest.laeuft")
dauertest.STOPP = os.path.join(T, "dauertest.stopp")
dauertest.AUFRAEUMEN = os.path.join(T, "dauertest.aufraeumen")
gestartet = []
web.install_aus_ordner = lambda *a, **k: gestartet.append(a) or "gestartet"
web.find_local_update = lambda alle=False: None

pruef("ohne Sperre: Update ist erlaubt", wirft(web.update_erlaubt) == "", wirft(web.update_erlaubt))
open(dauertest.MARKE, "w").close()
g = wirft(web.update_erlaubt)
pruef("Dauertest läuft: hochgeladenes Update wird abgelehnt (mit Grund)", "Dauertest" in g, g)
g = wirft(web.install_local_update)
pruef("Dauertest läuft: Update vom USB-Stick wird abgelehnt", "Dauertest" in g, g)
open(dauertest.STOPP, "w").close()
pruef("Dauertest räumt auf (BACK gehalten): nicht mehr gesperrt", wirft(web.update_erlaubt) == "", wirft(web.update_erlaubt))
os.remove(dauertest.MARKE)
os.remove(dauertest.STOPP)

bib = auftritt._bibliothek()
if bib is None:
    pruef("gemeinsame Bibliothek geladen", False)
else:
    from zyngemeinsam import buehne   # noqa: E402
    buehne.updates_sperren(1, grund="Probe")
    g = wirft(web.update_erlaubt)
    pruef("„Updates für heute sperren“: hochgeladenes Update wird abgelehnt", bool(g) and not g.startswith("!"), g)
    g = wirft(web.install_local_update)
    pruef("„Updates für heute sperren“: Update vom USB-Stick wird abgelehnt", bool(g) and "ZIP" not in g and not g.startswith("!"), g)
    buehne.updates_freigeben() if hasattr(buehne, "updates_freigeben") else os.remove(buehne.SPERRE)
    pruef("Sperre aufgehoben: wieder erlaubt", wirft(web.update_erlaubt) == "", wirft(web.update_erlaubt))
alt_ab = auftritt.ABGESCHALTET
auftritt.ABGESCHALTET = False
auftritt.setzen(True, warten=True)
g = wirft(web.update_erlaubt)
pruef("Auftritts-Modus an: hochgeladenes Update wird abgelehnt", "Auftritts-Modus" in g, g)
auftritt.setzen(False, warten=True)
auftritt.ABGESCHALTET = alt_ab
pruef("Auftritts-Modus aus: wieder erlaubt", wirft(web.update_erlaubt) == "", wirft(web.update_erlaubt))
pruef("in keinem gesperrten Fall wurde eine Installation gestartet", not gestartet, str(gestartet))
g = wirft(web.install_local_update)
pruef("ohne Sperre und ohne ZIP: die übliche Meldung (kein Stick)", "ZIP" in g, g)

time.sleep(0.05)
print("mischpult_hart_test:", "alles in Ordnung" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
