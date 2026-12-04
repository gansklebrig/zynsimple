"""Dauertest im Mischpult: drückt wahllos Tasten, dreht Regler und tippt aufs Bild – so wie tests/fuzz.py,
nur am echten Gerät. Jede Ausnahme, die dabei auftritt, landet in dauertest-fehler.log (einmal je Fehlerstelle)
und im Bericht des Dauertests (dj/dauertest.py).

Solange der Dauertest läuft (Marke /run/zynsimple-dauertest.laeuft, alle 10 s erneuert), gilt eine Sperre:
kein Programmwechsel, kein Ausschalten, kein Update, keine Aufnahme, nichts löschen – siehe gesperrt().
Einstellungen und Spuren sichert der Dauertest vorher und stellt sie danach wieder her.
BACK lange halten beendet den Test.
"""
import logging
import os
import random
import time
import traceback

log = logging.getLogger("zynsimple")
HOME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKE = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")
STOPP = os.environ.get("ZS_DT_STOPP", "/run/zynsimple-dauertest.stopp")
FEHLER_LOG = os.path.join(HOME_DIR, "dauertest-fehler.log")
# Nach dem Test: Stand zurückspielen, Mischpult starten – „<bis>“ (Merker mit Ablaufzeit, siehe dj/merker.py)
AUFRAEUMEN = os.environ.get("ZS_DT_AUFRAEUMEN", "/run/zynsimple-dauertest.aufraeumen")
# Nur in diesen Ansichten wird wahllos gedrückt. Alle anderen (Einstellungen, Speicher, USB-Stick, Tasten belegen,
# ⇄ Apps, Playlists, Neue Spur …) verlässt der Test sofort wieder: dort könnte ein Zufallstipp etwas löschen,
# umstellen oder ein anderes Programm starten.
ERLAUBT = ("mix", "track", "xy", "fxview", "help", "edit", "browse", "lernen", "tuner", "looper", "autogain")
TASTEN = list(range(4, 36))
_gesehen = set()
_zustand = {"schritte": 0, "fehler": 0}


def aktiv():
    """Läuft gerade ein Dauertest? (Die Marke zählt nur 90 s – stirbt der Test, endet die Sperre von selbst.)"""
    try:
        return time.time() - os.path.getmtime(MARKE) < 90
    except OSError:
        return False


def zustand(jetzt=None):
    """„aus“ · „laeuft“ (Test läuft, niemand will ihn beenden) · „raeumt_auf“ (BACK gehalten oder Test vorbei: der Stand
    wird zurückgespielt, danach startet das Mischpult). Gleiche Regeln wie dj/merker.dauertest_zustand()."""
    jetzt = time.time() if jetzt is None else jetzt
    try:
        if jetzt - os.path.getmtime(MARKE) < 90:
            return "raeumt_auf" if os.path.exists(STOPP) else "laeuft"
    except OSError:
        pass
    try:
        with open(AUFRAEUMEN, encoding="utf-8") as f:
            bis = float(f.read(40).split()[0])
        if jetzt < bis <= jetzt + 3600:
            return "raeumt_auf"
    except (OSError, ValueError, IndexError):
        pass
    return "aus"


def warten_bis_aufgeraeumt(max_s=300, schlaf=time.sleep, uhr=time.time):
    """Wartet, solange der Dauertest aufräumt. True = jetzt ist er aus; False = läuft noch / Zeit um."""
    t0 = uhr()
    while uhr() - t0 < max_s:
        z = zustand(uhr())
        if z == "aus":
            return True
        if z == "laeuft" and uhr() - t0 >= 20:      # niemand hat ihn beendet – nicht ewig warten
            return False
        schlaf(1)
    return zustand(uhr()) == "aus"


def gesperrt(was=""):
    """True = diese Aktion ist während des Dauertests nicht erlaubt (und wird still übergangen)."""
    if not aktiv():
        return False
    log.info(f"ZynSimple: Dauertest – übergangen: {was}")
    return True


def stoppen():
    try:
        open(STOPP, "w").close()
    except OSError:
        pass


class _Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


def _treffer(scr):
    out = []
    for n in dir(scr):
        if n.endswith("hits"):
            v = getattr(scr, n, None)
            if isinstance(v, list):
                for h in v:
                    if isinstance(h, (tuple, list)) and len(h) >= 4 and all(isinstance(z, (int, float)) for z in h[:4]):
                        out.append(h)
    return out


def _merken(was):
    """Ausnahme aufschreiben – jede Fehlerstelle nur einmal, mit dem, was gerade gedrückt wurde."""
    _zustand["fehler"] += 1
    tb = traceback.format_exc()
    stelle = tb.strip().splitlines()[-3:] if tb else [was]
    schluessel = "|".join(stelle)
    if schluessel in _gesehen:
        return
    _gesehen.add(schluessel)
    try:
        with open(FEHLER_LOG, "a", encoding="utf-8") as f:
            f.write(f"=== {time.strftime('%F %T')} · bei: {was}\n{tb}\n")
    except OSError:
        pass


def schritt(scr, zyngui, zufall=random):
    """Eine wahllose Eingabe. Läuft im Faden der Oberfläche (per after), genau wie eine echte Taste."""
    _zustand["schritte"] += 1
    was = "?"
    try:
        # Ist eine fremde (Zynthian-)Seite vorne oder eine Ansicht, in der nicht gedrückt werden soll? → zurück ins Mischpult
        if getattr(zyngui, "current_screen", None) not in (None, "zynsimple") and hasattr(zyngui, "show_screen_reset"):
            was = "zurück ins Mischpult"
            zyngui.show_screen_reset("zynsimple")
            return
        if scr.mode not in ERLAUBT:
            was = f"Ansicht {scr.mode} verlassen"
            if scr.mode in ("splash", "idle", "wechsel", "update"):
                return                          # Startbild, Ruhebild, laufender Wechsel: einfach abwarten
            scr.back_action()
            if scr.mode not in ERLAUBT:
                scr.mode = "mix"
                scr.sig = None
            return
        r = zufall.random()
        if r < 0.40:
            hits = _treffer(scr)
            if hits:
                h = zufall.choice(hits)
                x, y = (h[0] + h[2]) / 2, (h[1] + h[3]) / 2
            else:
                x, y = zufall.uniform(0, 800), zufall.uniform(0, 480)
            was = f"Tipp {scr.mode} {x:.0f},{y:.0f}"
            scr.on_press(_Ev(x, y))
            if zufall.random() < 0.15 and hasattr(scr, "on_motion"):
                scr.on_motion(_Ev(x + zufall.uniform(-80, 80), y + zufall.uniform(-80, 80)))
            scr.on_release(_Ev(x, y))
        elif r < 0.52:
            # mehrere Tasten zusammen (eigene Hotkeys, ALT-Ebene), manchmal mit Drehregler dazu
            tasten = zufall.sample(TASTEN[:20], zufall.choice([2, 2, 3]))
            for i in tasten:
                was = f"Kombination {scr.mode} {tasten} (drücken {i})"
                scr.switch(i, "P")
            if zufall.random() < 0.3:
                was = f"Kombination {scr.mode} {tasten} + Regler"
                scr.zynpot_cb(zufall.randrange(4), zufall.choice([-3, 1, 2]))
            for i in reversed(tasten):
                was = f"Kombination {scr.mode} {tasten} (los {i})"
                scr.switch(i, zufall.choice("SSBL"))
        elif r < 0.70:
            i = zufall.choice(TASTEN)
            for t in zufall.choice([["P", "S"], ["P", "B"], ["P", "L"], ["S"], ["P"], ["B"], ["L"]]):
                was = f"Taste {scr.mode} {i} {t}"
                scr.switch(i, t)
        elif r < 0.85:
            i, d = zufall.randrange(4), zufall.choice([-5, -1, 1, 1, 3, 12])
            was = f"Regler {scr.mode} {i} {d:+d}"
            scr.zynpot_cb(i, d)
        elif r < 0.91:
            p = [zufall.randrange(4), zufall.choice("SBL")]
            was = f"Regler drücken {scr.mode} {p}"
            scr.cuia_v5_zynpot_switch(p)
        elif r < 0.96:
            t = zufall.choice(["S", "B", "L"])
            was = f"SEL {scr.mode} {t}"
            scr.switch_select(t)
        else:
            was = f"BACK {scr.mode}"
            scr.back_action()
    except Exception:
        _merken(was)


def einhaengen(zyngui, top, screen_name):
    """Sieht alle 2 s nach, ob ein Dauertest läuft; wenn ja: etwa drei Eingaben pro Sekunde."""
    def runde():
        warte = 2000
        try:
            if aktiv():
                scr = zyngui.screens.get(screen_name)
                if scr is not None:
                    schritt(scr, zyngui)
                    warte = random.choice([120, 250, 400, 900])
        except Exception:
            _merken("Runde")
        top.after(warte, runde)
    top.after(8000, runde)
