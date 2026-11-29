"""Auftritts-Modus: ein Schalter für das ganze Gerät, gültig in allen Programmen.

Solange die Datei /zynthian/zynthian-my-data/auftritt-modus da ist (sie übersteht Neustarts):
  • keine Update-Suche, keine Updates (ZynSimple, Barden Beats, Bard Hero, Tekk-Maschine),
  • Titel-Analyse und Stems ruhen ganz, der Diagnose-Upload auch (die Wache schreibt weiter),
  • nach einem Neustart (auch durch den Wachhund) kommt das Gerät im zuletzt benutzten Programm zurück.
Jedes Programm hat einen Eintrag, der ihn wieder ausschaltet (er löscht nur diese Datei).

Dazu der Vorab-Check für Einstellungen → Auftritt: Strom, Wärme, Speicher, Ton, Geräte, Wachhund –
gemessen im Hintergrund, die Anzeige wartet nie darauf.
"""
import os
import re
import subprocess
import threading
import time

DATEI = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")
HOME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LETZTES = os.path.join(HOME_DIR, "letztes-programm")       # schreibt die Wache: mischpult · dj · imres · bardhero · tekk
WACHE = os.path.join(HOME_DIR, "wache.log")
GUT, ACHTUNG, SCHLECHT = "✓", "⚠", "✗"
_stand = {"zeit": 0.0, "werte": {}, "laeuft": False}


def an():
    return os.path.exists(DATEI)


def setzen(wert):
    try:
        if wert:
            with open(DATEI, "w", encoding="utf-8") as f:
                f.write(time.strftime("%F %T") + "\n")
        elif os.path.exists(DATEI):
            os.remove(DATEI)
    except OSError:
        pass
    return an()


def letztes_programm():
    try:
        with open(LETZTES, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _aus(cmd, zeit=4):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=zeit).stdout.strip()
    except Exception:
        return ""


def _strom():
    t = _aus(["vcgencmd", "get_throttled"])
    m = re.search(r"0x([0-9a-fA-F]+)", t)
    if not m:
        return ACHTUNG, "nicht messbar"
    v = int(m.group(1), 16)
    if v & 0x1:
        return SCHLECHT, "Unterspannung – JETZT. Anderes Netzteil oder kürzeres Kabel (5 V, 5 A)"
    if v & 0x10000:
        return ACHTUNG, "seit dem Einschalten gab es Unterspannung – Netzteil und Kabel prüfen"
    return GUT, "stabil, keine Unterspannung seit dem Einschalten"


def _waerme():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            c = int(f.read()) / 1000
    except Exception:
        return ACHTUNG, "nicht messbar"
    if c >= 80:
        return SCHLECHT, f"{c:.0f} °C – zu heiß, das Gerät bremst. Luft schaffen, aus der Sonne"
    if c >= 70:
        return ACHTUNG, f"{c:.0f} °C – warm. Lüftungsschlitze frei?"
    return GUT, f"{c:.0f} °C"


def _platz():
    import shutil
    frei_mb = 0
    try:
        with open("/proc/meminfo") as f:
            for z in f:
                if z.startswith("MemAvailable"):
                    frei_mb = int(z.split()[1]) // 1024
    except Exception:
        pass
    try:
        karte = shutil.disk_usage("/zynthian/zynthian-my-data" if os.path.isdir("/zynthian/zynthian-my-data") else "/").free / 1e9
    except Exception:
        karte = 0
    text = f"Arbeitsspeicher {frei_mb / 1024:.1f} GB frei · Karte {karte:.1f} GB frei"
    if karte < 0.5 or frei_mb < 500:
        return SCHLECHT, text + " – zu wenig. ⇄ Apps → 💾 Speicher"
    if karte < 2 or frei_mb < 1500:
        return ACHTUNG, text + " – knapp"
    return GUT, text


def _ton():
    if subprocess.call(["systemctl", "is-active", "-q", "jack2"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
        return SCHLECHT, "der Ton-Server läuft nicht"
    aus, grenze = 0, time.time() - 600
    try:
        with open(WACHE, encoding="utf-8", errors="replace") as f:
            for z in f.readlines()[-80:]:
                m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) .* aussetzer=(\d+)", z)
                if m and time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")) >= grenze:
                    aus += int(m.group(2))
    except Exception:
        pass
    if aus >= 10:
        return SCHLECHT, f"{aus} Ton-Aussetzer in den letzten 10 Minuten – weniger Spuren/Effekte"
    if aus:
        return ACHTUNG, f"{aus} Ton-Aussetzer in den letzten 10 Minuten"
    return GUT, "Ton-Server läuft, keine Aussetzer in den letzten 10 Minuten"


def _geraete():
    namen = []
    try:
        with open("/proc/asound/cards", encoding="utf-8", errors="replace") as f:
            for z in f:
                m = re.match(r"\s*\d+\s+\[[^\]]*\]:\s+(\S+)\s+-\s+(.*)", z)
                if m and m.group(1).startswith("USB"):
                    namen.append(m.group(2).strip()[:22])
    except Exception:
        pass
    if not namen:
        return ACHTUNG, "kein USB-Gerät erkannt (TR-8S, DDJ, Handpan …) – Geräte über DIN-MIDI zeigt das nicht"
    return GUT, " · ".join(namen[:5])


def _wachhund():
    t = _aus(["systemctl", "show", "-p", "RuntimeWatchdogUSec", "--value"])
    if t and t not in ("0", "infinity") and os.path.exists("/dev/watchdog"):
        return GUT, f"scharf ({t}) – friert das Gerät ein, startet es von selbst neu"
    return ACHTUNG, "noch nicht scharf – einmal aus- und einschalten"


PUNKTE = [("strom", "Strom", _strom), ("waerme", "Wärme", _waerme), ("platz", "Speicher", _platz), ("ton", "Ton", _ton),
          ("geraete", "Geräte", _geraete), ("wachhund", "Wachhund", _wachhund)]


def _messen():
    werte = {}
    for key, _name, fn in PUNKTE:
        try:
            werte[key] = fn()
        except Exception as e:
            werte[key] = (ACHTUNG, f"nicht prüfbar ({e})")
    _stand.update(zeit=time.time(), werte=werte, laeuft=False)


def check(max_alter=5.0):
    """Letzte Messwerte {key: (Zeichen, Text)}; misst im Hintergrund nach, wenn sie älter als max_alter sind."""
    if time.time() - _stand["zeit"] > max_alter and not _stand["laeuft"]:
        _stand["laeuft"] = True
        threading.Thread(target=_messen, name="zynsimple-auftritt-check", daemon=True).start()
    return _stand["werte"]


def kurz():
    """Ein Satz: alles in Ordnung? (für die Kachel in ⇄ Apps)"""
    w = check(30)
    if not w:
        return "prüfe …"
    schlecht = [n for k, n, _ in PUNKTE if w.get(k, ("",))[0] == SCHLECHT]
    acht = [n for k, n, _ in PUNKTE if w.get(k, ("",))[0] == ACHTUNG]
    if schlecht:
        return "✗ " + ", ".join(schlecht) + (" · ⚠ " + ", ".join(acht) if acht else "")
    if acht:
        return "⚠ " + ", ".join(acht)
    return "✓ alles bereit"
