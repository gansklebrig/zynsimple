"""Auftritts-Modus: ein Schalter für das ganze Gerät, gültig in allen Programmen.

Solange die Datei /zynthian/zynthian-my-data/auftritt-modus da ist (sie übersteht Neustarts):
  • keine Update-Suche, keine Updates (ZynSimple, Barden Beats, Bard Hero, Tekk-Maschine),
  • Titel-Analyse und Stems ruhen ganz, der Diagnose-Upload auch (die Wache schreibt weiter),
  • nach einem Neustart (auch durch den Wachhund) kommt das Gerät im zuletzt benutzten Programm zurück.
Jedes Programm hat einen Eintrag, der ihn wieder ausschaltet (er löscht nur diese Datei).

Gemeinsamer Zustand: es zählt nur, ob die Datei da ist (so prüfen es alle Programme, auch Tekk-Maschine, Bard Hero
und Barden Beats). Darin steht als JSON, seit wann und von wo er eingeschaltet wurde. Geschrieben wird atomar
(Zwischendatei + fsync + os.replace, über dj/sicher_schreiben.py) und nie im Tk-Faden: setzen() merkt sich den neuen
Stand sofort (an() gibt ihn gleich zurück) und schreibt in einem eigenen Faden. Durchgesetzt wird er außerhalb der
Oberfläche von dj/auftritt_dienst.py (aus der Wache): Hintergrund-Arbeit leiser stellen, danach Bandcamp fortsetzen.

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


_schreib = {"soll": None, "faden": None, "sperre": threading.Lock()}


# Vorerst abgeschaltet (7.12.2026: „geht andauernd aus Versehen an und ist super nervig“): Einschalten tut nichts,
# eine vorhandene Datei wird beim Nachsehen entfernt (alle Programme fragen nur, ob sie da ist). Wieder an: False.
ABGESCHALTET = True


def _aufraeumen():
    try:
        os.remove(DATEI)
    except OSError:
        pass


def an():
    soll = _schreib["soll"]
    if ABGESCHALTET:
        if os.path.exists(DATEI):
            _aufraeumen()
        return False
    if soll is not None:                 # gerade umgeschaltet, der Faden schreibt noch
        return soll
    return os.path.exists(DATEI)


def _sicher():
    """dj/sicher_schreiben.py (atomar, fsync) – per Dateipfad, damit Mischpult und Dienste dieselbe Stelle nutzen."""
    import importlib.util
    import sys
    m = sys.modules.get("zs_sicher_schreiben")
    if m is None:
        pfad = os.path.join(HOME_DIR, "dj", "sicher_schreiben.py")
        spec = importlib.util.spec_from_file_location("zs_sicher_schreiben", pfad)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sys.modules["zs_sicher_schreiben"] = m
    return m


def _schreiben(wert, von):
    """Im eigenen Faden: Datei atomar anlegen (mit Inhalt) oder löschen."""
    try:
        if wert:
            daten = {"an": True, "seit": time.strftime("%Y-%m-%d %H:%M:%S"), "seit_t": int(time.time()), "von": von}
            try:
                _sicher().json_schreiben(DATEI, daten, einrueckung=1, sichern=False)
            except Exception:              # zur Not einfach (ohne sicher_schreiben.py, z. B. halbes Update)
                import json
                tmp = DATEI + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(daten, f, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, DATEI)
        else:
            try:
                os.remove(DATEI)
            except FileNotFoundError:
                pass
    except OSError:
        pass


def setzen(wert, von="mischpult", warten=False):
    """Ein- oder ausschalten. Kehrt sofort zurück (Tk-Faden!); an() kennt den neuen Stand sofort.
    warten=True (Dienste, Tests): erst zurück, wenn die Datei geschrieben ist."""
    wert = bool(wert)
    if ABGESCHALTET:
        wert = False

    def lauf():
        with _schreib["sperre"]:
            w = _schreib["soll"]              # immer der neueste Wunsch (zweimal schnell umgeschaltet = der letzte zählt)
            if w is None:
                return
            _schreiben(w, von)
            if _schreib["soll"] == w:
                _schreib["soll"] = None

    _schreib["soll"] = wert
    _bibliothek()
    t = threading.Thread(target=lauf, name="zynsimple-auftritt-schreiben", daemon=True)
    _schreib["faden"] = t
    t.start()
    if warten:
        t.join(5)
    return wert


def warten(zeit=5.0):
    """Bis der letzte Schreib-Faden fertig ist (Tests, Dienste)."""
    t = _schreib["faden"]
    if t is not None:
        t.join(zeit)


def info():
    """{"an", "seit", "von"} – was in der Datei steht (ältere Fassungen schrieben nur eine Zeitzeile)."""
    if not an():
        return {"an": False, "seit": "", "von": ""}
    try:
        with open(DATEI, encoding="utf-8") as f:
            roh = f.read(4096).strip()
    except OSError:
        roh = ""
    try:
        import json
        d = json.loads(roh)
        return {"an": True, "seit": str(d.get("seit", "")), "von": str(d.get("von", ""))}
    except Exception:
        return {"an": True, "seit": roh[:19], "von": ""}


def zeichen():
    """Kleines Zeichen für die Statusleisten: „🎤“, solange er an ist, sonst leer."""
    return "🎤" if an() else ""


def _bibliothek():
    """zyngemeinsam.auftritt (API 2) – EIN Begriff für alle Programme. Das Mischpult schreibt die Datei weiter selbst
    (atomar über dj/sicher_schreiben.py, erprobt), meldet der Bibliothek aber seinen gerade gewünschten Stand, damit
    Leiste, Bühnen-Check und Updater im selben Prozess sofort dasselbe sehen."""
    try:
        from . import zg
        m = zg.modul("auftritt", 2)
    except Exception:
        m = None
    if m is not None and getattr(m, "soll_quelle", None) is None:
        m.soll_quelle = lambda: _schreib["soll"]
    return m


def updates_gesperrt():
    """→ (gesperrt, Grund): Auftritts-Modus ODER „Updates für heute sperren“ (gemeinsame Bibliothek)."""
    if an():
        return True, "Auftritts-Modus ist an – keine Updates (ausschalten: ⇄ Apps → 🎤 oder 🔒 3 s halten)"
    m = _bibliothek()
    if m is not None:
        try:
            return m.updates_gesperrt()
        except Exception:
            pass
    return False, ""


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
        return SCHLECHT, "Unterspannung – JETZT. Netzteil am Hohlstecker, Stecker und Kabel prüfen"
    if v & 0x10000:
        if os.path.exists(os.environ.get("ZS_STROM_BETRIEB", "/run/zynsimple-unterspannung-betrieb")):
            return ACHTUNG, "Unterspannung im Betrieb gewesen – Netzteil, Stecker und Kabel prüfen"
        return GUT, "stabil (nur kurz beim Einschalten – beim Zynthian V5 harmlos)"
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
