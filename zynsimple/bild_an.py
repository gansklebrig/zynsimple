# -*- coding: utf-8 -*-
"""
ZynSimple – „Bild bleibt an“: das Ruhebild verschwindet nie von selbst.

Gefunden am 6.12.2026 (Hänger-Berichte 12:31 und 12:49 im Diagnose-Repo): Der Zynthian selbst hat ein Energiesparen
(„Power Save“, ZYNTHIAN_UI_POWER_SAVE_MINUTES, Standard am V5: 10 Minuten). Kommt so lange keine Eingabe und ist der
Ausgang leise, schaltet er mit powersave_control.sh (Einschalt-Befehl): Bildschirm per DPMS aus, Hintergrundlicht aus (bl_power) und der
Prozessor auf Sparflamme (cpufreq „powersave“). Das Mischpult-Ruhebild läuft dann ins Schwarze weiter.

Hier wird es – ohne den Zynthian-Code zu ändern – abgestellt:
- sofort im laufenden Programm (zynthian_gui_config.power_save_secs = 0; ein gerade aktives Energiesparen wird beendet),
- dauerhaft in den Zynthian-Einstellungen (ZYNTHIAN_UI_POWER_SAVE_MINUTES = 0 über zynconf, wie das Farbschema),
- der X-Bildschirmschoner und DPMS der Mischpult-Sitzung werden ausgeschaltet (`xset s off -dpms s noblank`).

Wer Strom sparen will, wählt in ⋯ Mehr → Einstellungen → Anzeige „Bild aus nach …“ (Standard: nie). Dann bleibt das
Energiesparen des Zynthian mit dieser Zeit an, und die Datei MARKE sagt der Wache, dass sie das Bild nicht wieder
einschalten soll. Alles läuft in einem Hintergrund-Faden (zynconf schreibt auf die Karte, xset startet ein Programm).
"""

import logging
import os
import shutil
import subprocess
import threading

log = logging.getLogger("zynsimple")

# Liegt diese Datei da, darf das Bild nach der eingestellten Zeit ausgehen (Inhalt: Minuten). Die Wache liest sie.
MARKE = os.environ.get("ZS_BILD_DARF_AUS", "/zynthian/zynthian-my-data/zynsimple/.bild-darf-aus")
SCHLUESSEL = "ZYNTHIAN_UI_POWER_SAVE_MINUTES"
STUFEN = [(0, "nie"), (10, "10 min"), (30, "30 min"), (60, "1 h")]
XSET_AUS = ["xset", "s", "off", "-dpms", "s", "noblank"]


def minuten(settings):
    """Eingestellte Minuten bis „Bild aus“ (0 = nie, auch bei unbekannten Werten)."""
    try:
        m = int((settings or {}).get("bild_aus_min", 0) or 0)
    except (TypeError, ValueError):
        return 0
    return m if m in [s[0] for s in STUFEN] else 0


def zynthian_einstellen(m, cfg=None, sm=None, speichern=None, umgebung=None):
    """Energiesparen des Zynthian auf m Minuten (0 = aus). Gibt zurück, was geändert wurde (für Protokoll und Test)."""
    umgebung = os.environ if umgebung is None else umgebung
    geaendert = []
    if cfg is not None:
        soll = int(m) * 60
        if getattr(cfg, "power_save_secs", None) != soll:
            cfg.power_save_secs = soll
            geaendert.append(f"power_save_secs={soll}")
    if not m and sm is not None and getattr(sm, "power_save_mode", False):
        try:
            sm.set_power_save_mode(False)            # Bild, Licht und Prozessor sofort wieder an
            geaendert.append("Energiesparen beendet")
        except Exception as e:
            log.warning(f"ZynSimple: Energiesparen nicht beendbar ({e})")
    if speichern is not None and umgebung.get(SCHLUESSEL) != str(int(m)):
        try:
            speichern({SCHLUESSEL: str(int(m))})
            umgebung[SCHLUESSEL] = str(int(m))
            geaendert.append(f"{SCHLUESSEL}={int(m)}")
        except Exception as e:
            log.warning(f"ZynSimple: Zynthian-Einstellung {SCHLUESSEL} nicht speicherbar ({e})")
    return geaendert


def marke_setzen(m, pfad=None):  # hintergrund (Faden zs-bild-an)
    pfad = pfad or MARKE
    try:
        if m:
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(f"{int(m)}\n")
        elif os.path.exists(pfad):
            os.remove(pfad)
    except OSError as e:
        log.debug(f"ZynSimple: Marke {pfad}: {e}")


def x_schoner_aus():  # hintergrund (nur aus dem Faden zs-bild-an)
    """X-Bildschirmschoner und DPMS der laufenden Sitzung aus. True = ausgeführt."""
    if not os.environ.get("DISPLAY") or not shutil.which("xset"):
        return False
    try:
        subprocess.run(XSET_AUS, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        log.debug(f"ZynSimple: xset: {e}")
        return False


def _anwenden(zyngui, settings):  # hintergrund (Faden zs-bild-an)
    m = minuten(settings)
    try:
        from zyngui import zynthian_gui_config
    except Exception:
        zynthian_gui_config = None
    sm = getattr(zyngui, "state_manager", None)
    try:
        import zynconf
        speichern = zynconf.save_config
    except Exception:
        speichern = None
    marke_setzen(m)
    geaendert = zynthian_einstellen(m, zynthian_gui_config, sm, speichern)
    if not m:
        x_schoner_aus()
    if geaendert:
        log.info(f"ZynSimple: Bild {'bleibt an' if not m else f'aus nach {m} min'} ({', '.join(geaendert)})")


def anwenden(zyngui, settings):
    """Beim Start und wenn „Bild aus nach …“ geändert wird – nie im Tk-Faden warten."""
    def lauf():
        try:
            _anwenden(zyngui, settings)
        except Exception as e:
            log.warning(f"ZynSimple: Bild bleibt an: {e}")
    threading.Thread(target=lauf, daemon=True, name="zs-bild-an").start()
