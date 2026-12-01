#!/usr/bin/env python3
"""ZynSimple – Stems am PC rechnen lassen (Zynthian-Seite, für die Zentrale).

Das Trennen eines Titels in vier Spuren dauert auf dem Zynthian 10–20 Minuten und braucht alle Rechenkerne. Ein PC
(am besten mit Grafikkarte) schafft es in einem Bruchteil. Das kleine Programm dj/pc/zynstems.py läuft am PC, holt sich
hier Titel aus der Stems-Warteschlange, trennt sie und liefert vier Spuren zurück. Der Stem-Dienst des Zynthian
(dj/stems-arbeiter.py) baut daraus dieselbe Stem-Datei wie sonst – nur das teure Rechnen wandert aus.

Ablauf:  naechster() → Titel reservieren · quelle() → Datei für den PC · spur_ziel()/spur_fertig() → Spuren annehmen
Solange sich der PC meldet (Datei AKTIV, jünger als 150 s), rechnet der Zynthian selbst keine Stems.
Rücksicht wie überall: im Auftritts-Modus, bei „Pausieren“ und solange gespielt wird, bekommt der PC nichts."""
import hashlib
import importlib.util
import json
import os
import shutil
import time

HIER = os.path.dirname(os.path.abspath(__file__))
DATEN = "/zynthian/zynthian-my-data/dj"
EINGANG = os.environ.get("ZS_STEMS_PC", os.path.join(DATEN, ".stems-pc"))         # hier liegen Aufträge und Spuren
AKTIV = os.environ.get("ZS_STEMS_PC_AKTIV", "/run/zynsimple-stems-pc")            # der PC meldet sich
AKTIV_S = 150
RESERVIERT_S = 45 * 60          # so lange gehört ein Titel dem PC, bevor ihn wieder jemand anders nehmen darf
SPUREN = ("drums", "bass", "other", "vocals")
SPUR_MAX = 400 * 1024 * 1024
STATUS = "/tmp/zynsimple-stems.json"
PC_ORDNER = os.path.join(HIER, "pc")
_modul = {}


class Fehler(ValueError):
    pass


def arbeiter():
    """dj/stems-arbeiter.py als Modul (Warteschlange, Schlüssel, Pausen-Regeln) – einmal geladen."""
    if "a" not in _modul:
        spec = importlib.util.spec_from_file_location("zs_stems_arbeiter", os.path.join(HIER, "stems-arbeiter.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _modul["a"] = m
    return _modul["a"]


def version():
    """Version des PC-Programms, das hier bereitliegt – der PC holt sich bei einer anderen von selbst das neue."""
    try:
        with open(os.path.join(PC_ORDNER, "zynstems.py"), encoding="utf-8") as f:
            for z in f:
                if z.startswith("VERSION"):
                    return z.split("=", 1)[1].strip().strip('"\'')
    except OSError:
        pass
    return ""


def aktiv():
    try:
        return time.time() - os.path.getmtime(AKTIV) < AKTIV_S
    except OSError:
        return False


def _melden(wer):
    try:
        with open(AKTIV, "w", encoding="utf-8") as f:
            f.write(str(wer or "PC")[:60])
    except OSError:
        pass


def _auftrag(h):
    if not h or not all(c in "0123456789abcdef" for c in h) or len(h) != 16:
        raise Fehler("Unbekannter Auftrag")
    try:
        with open(os.path.join(EINGANG, h, "auftrag.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        raise Fehler("Diesen Auftrag gibt es nicht (mehr)")


def auftraege():
    erg = {}
    try:
        namen = os.listdir(EINGANG)
    except OSError:
        return erg
    for h in namen:
        try:
            a = _auftrag(h)
        except Fehler:
            continue
        a["fertig"] = os.path.exists(os.path.join(EINGANG, h, "fertig"))
        erg[h] = a
    return erg


def aufraeumen():
    """Liegengebliebenes weg: Reservierungen, die der PC nie abgeliefert hat, und Aufträge, deren Titel es nicht mehr gibt."""
    try:
        namen = os.listdir(EINGANG)
    except OSError:
        return
    a = arbeiter()
    for h in namen:
        ordner = os.path.join(EINGANG, h)
        try:
            auftrag = _auftrag(h)
            alt = time.time() - auftrag.get("t", 0) > RESERVIERT_S
            weg = a.schluessel(auftrag["quelle"]) != auftrag["schluessel"] or \
                (alt and not os.path.exists(os.path.join(ordner, "fertig")))
        except (Fehler, KeyError):
            weg = True
        if weg:
            shutil.rmtree(ordner, ignore_errors=True)


STEM_MAX = 700 * 1024 * 1024


def stem_ziel(h):
    """Wohin eine vom PC fertig gebaute Stem-Datei gehört (der Stem-Dienst legt sie dann nur noch ab)."""
    _auftrag(h)
    return os.path.join(EINGANG, h, "stem.mp4")


def platz_fuer(n):
    """Passt eine Lieferung von n Bytes noch auf die Karte (mit halber Reserve)?"""
    a = arbeiter()
    return a.platz_frei() - n >= a.RESERVE / 2


def stem_liste():
    """Alle Stem-Dateien auf dem Zynthian – für „Stems am PC sichern“. → [{name, groesse, zeit}]"""
    a = arbeiter()
    out = []
    try:
        for n in sorted(os.listdir(a.AUSGABE), key=str.lower):
            p = os.path.join(a.AUSGABE, n)
            if n.lower().endswith(".stem.mp4") and not n.startswith(".") and os.path.isfile(p):
                st = os.stat(p)
                out.append({"name": n, "groesse": st.st_size, "zeit": int(st.st_mtime)})
    except OSError:
        pass
    return out


def _stem_name(name):
    name = str(name or "")
    if name != os.path.basename(name) or not name.lower().endswith(".stem.mp4") or name.startswith(".") or "/" in name or "\\" in name or "\x00" in name:
        raise Fehler("Kein gültiger Name für eine Stem-Datei")
    return name


def stem_pfad(name):
    """Eine Stem-Datei des Zynthian (zum Sichern am PC)."""
    p = os.path.join(arbeiter().AUSGABE, _stem_name(name))
    if not os.path.isfile(p):
        raise Fehler("Diese Stem-Datei gibt es auf dem Zynthian nicht")
    return p


def zurueck_ziel(name, n):
    """Wohin eine vom PC zurückgespielte Stem-Datei kommt. Vorhandene werden nie überschrieben."""
    a = arbeiter()
    p = os.path.join(a.AUSGABE, _stem_name(name))
    if os.path.exists(p):
        raise Fehler("Diese Stem-Datei ist schon auf dem Zynthian")
    if not platz_fuer(n):
        raise Fehler("Speicher des Zynthian fast voll")
    os.makedirs(a.AUSGABE, exist_ok=True)
    return p


def stem_fertig(h):
    pfad = os.path.join(EINGANG, h, "stem.mp4")
    pruefe_stem(pfad)
    open(os.path.join(EINGANG, h, "fertig"), "w").close()
    return True


def pruefe_stem(pfad):
    with open(pfad, "rb") as f:
        kopf = f.read(12)
    if len(kopf) < 12 or kopf[4:8] != b"ftyp":
        os.remove(pfad)
        raise Fehler("Das ist keine Stem-Datei")


def naechster(wer="", nur_melden=False):
    """Der PC fragt nach Arbeit. → {"auftrag": Kennung oder None, "name", "groesse", "wartend", "pause", "version"}
    nur_melden: nur „ich bin noch da“ (während der PC rechnet und gerade keinen neuen Titel braucht)."""
    _melden(wer)
    if nur_melden:
        return {"auftrag": None, "wartend": 0, "pause": "", "version": version()}
    a = arbeiter()
    antwort = {"auftrag": None, "wartend": 0, "pause": "", "version": version()}
    if os.path.exists(a.AUFTRITT):
        antwort["pause"] = "Auftritts-Modus – heute Abend wird nicht gerechnet"
        return antwort
    bis = a.hand_pause()
    if bis is not None:
        antwort["pause"] = a.hand_pause_text(bis) + " (Zentrale → Im Hintergrund)"
        return antwort
    if a.wird_gespielt():
        antwort["pause"] = "am Zynthian wird gerade gespielt"
        return antwort
    knapp = a.platz_knapp()
    if knapp:
        antwort["pause"] = knapp
        return antwort
    aufraeumen()
    q = a.warteschlange()
    vergeben = {x["schluessel"] for x in auftraege().values()}
    try:
        with open(STATUS, encoding="utf-8") as f:
            st = json.load(f)
        selbst = st.get("aktuell") if not st.get("pause") and time.time() - st.get("t", 0) < 600 else ""
    except (OSError, ValueError):
        selbst = ""
    antwort["wartend"] = sum(1 for p in q if a.schluessel(p) not in vergeben)
    for quelle in q:
        schl = a.schluessel(quelle)
        if schl in vergeben or os.path.basename(quelle) == selbst:      # daran rechnet der Zynthian gerade selbst
            continue
        h = hashlib.sha1(schl.encode("utf-8", "replace")).hexdigest()[:16]
        ordner = os.path.join(EINGANG, h)
        os.makedirs(ordner, exist_ok=True)
        with open(os.path.join(ordner, "auftrag.json"), "w", encoding="utf-8") as f:
            json.dump({"quelle": quelle, "schluessel": schl, "wer": str(wer)[:60], "t": int(time.time())}, f, ensure_ascii=False)
        antwort.update(auftrag=h, name=os.path.basename(quelle), groesse=os.path.getsize(quelle))
        return antwort
    return antwort


def quelle(h):
    a = _auftrag(h)
    if not os.path.isfile(a["quelle"]) or arbeiter().schluessel(a["quelle"]) != a["schluessel"]:
        shutil.rmtree(os.path.join(EINGANG, h), ignore_errors=True)
        raise Fehler("Der Titel wurde inzwischen geändert oder gelöscht")
    return a["quelle"]


def spur_ziel(h, spur):
    """Wohin eine vom PC gelieferte Spur gehört."""
    _auftrag(h)
    if spur not in SPUREN:
        raise Fehler("Unbekannte Spur")
    return os.path.join(EINGANG, h, spur + ".flac")


def spur_fertig(h):
    """Nach jeder Spur: sind alle vier da, ist der Auftrag abgeliefert (der Stem-Dienst baut die Datei)."""
    ordner = os.path.join(EINGANG, h)
    if all(os.path.getsize(os.path.join(ordner, s + ".flac")) > 0 if os.path.exists(os.path.join(ordner, s + ".flac")) else False
           for s in SPUREN):
        open(os.path.join(ordner, "fertig"), "w").close()
        return True
    return False


def abgeben(h, grund=""):
    """Der PC kam mit diesem Titel nicht zurecht → Reservierung lösen (der Zynthian versucht ihn selbst)."""
    _auftrag(h)
    shutil.rmtree(os.path.join(EINGANG, h), ignore_errors=True)
    return "zurückgegeben"


def stand():
    a = auftraege()
    wer = ""
    if aktiv():
        try:
            with open(AKTIV, encoding="utf-8") as f:
                wer = f.read().strip()
        except OSError:
            pass
    return {"aktiv": aktiv(), "wer": wer, "beim_pc": sum(1 for x in a.values() if not x["fertig"]),
            "abgeliefert": sum(1 for x in a.values() if x["fertig"]), "version": version()}
