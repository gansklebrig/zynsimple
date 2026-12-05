# -*- coding: utf-8 -*-
"""
zyngemeinsam – die gemeinsame Bibliothek aller eigenen Zynthian-Apps (ZynSimple/DJ-Pult, Tekk-Maschine, Bard Hero,
Barden Beats und jede künftige App).

Ein Fix hier wirkt sofort überall. Installiert wird das Paket von ZynSimples install.sh nach
/usr/local/lib/zyngemeinsam (eine .pth-Datei in den site-packages von System-Python UND Zynthian-venv) – jede App
kann also einfach `import zyngemeinsam` schreiben.

Module (alle nur Standardbibliothek, nichts davon blockiert eine Oberfläche):
  einstellungen  JSON atomar lesen/schreiben, Standardwerte, Migration
  kanaele        gemeinsame MIDI-Kanal-Einstellungen (Eingang je Quelle, Thru rein/raus) + fertige Menüzeilen
  midi           MIDI-Verteiler (ein Dienst besitzt alle Eingänge, Apps melden sich an) + Zerleger, Thru, DIN-Buchse
  bluetooth      Musik zusätzlich über Bluetooth (Stand, Suchen, Verbinden, Spiegeln)
  tasten         Tasten-/Regler-/LED-Helfer (libzyncore), Farbtabelle „Glut“, feste LED-Farben, LED-Sender
  update         Updater-Kern (VERSION, Kanäle stabil/main, ZIP .teil, Prüfung, install.sh losgelöst, Fortsetzen, Aufräumen)
  buehne         Grundlage für den Bühnen-Check (kam MIDI? Testnote, Clock, Xruns, CPU, Speicher, Updates sperren)

Regel für Apps (Rückfall):
    try:
        import zyngemeinsam
        if zyngemeinsam.API_VERSION < 1: raise ImportError
    except ImportError:
        zyngemeinsam = None          # → eigene, bisherige Logik
"""
import os

API_VERSION = 1          # erhöht sich nur, wenn sich eine öffentliche Funktion ändert; neue Funktionen = gleiche Nummer
HIER = os.path.dirname(os.path.abspath(__file__))


def version():
    """Version des installierten Pakets (Datei VERSION daneben, sonst die von ZynSimple)."""
    for p in (os.path.join(HIER, "VERSION"), os.path.join(os.path.dirname(os.path.dirname(HIER)), "VERSION")):
        try:
            with open(p, encoding="utf-8") as f:
                return f.read().strip() or "?"
        except OSError:
            continue
    return "?"


def passt(mindestens=1):
    """Kann eine App die API in dieser Fassung nutzen?"""
    return API_VERSION >= int(mindestens)


DATEN = os.environ.get("ZG_DATEN", "/zynthian/zynthian-my-data/zyngemeinsam")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
DAUERTEST = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")


def auftritt_an():
    """Auftritts-Modus fürs ganze Gerät (Datei existiert) – dann keine Updates, nichts im Hintergrund."""
    return os.path.exists(AUFTRITT)


def dauertest_laeuft():
    import time
    try:
        return time.time() - os.path.getmtime(DAUERTEST) < 90
    except OSError:
        return False
