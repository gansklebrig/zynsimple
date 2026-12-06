#!/usr/bin/env python3
"""ZynSimple – Stems am PC rechnen lassen (Zynthian-Seite, für die Zentrale).

Das Trennen eines Titels in vier Spuren dauert auf dem Zynthian 10–20 Minuten und braucht alle Rechenkerne. Ein PC
(am besten mit Grafikkarte) schafft es in einem Bruchteil. Das kleine Programm dj/pc/zynstems.py läuft am PC, holt sich
hier Titel aus der Stems-Warteschlange, trennt sie und liefert vier Spuren zurück. Der Stem-Dienst des Zynthian
(dj/stems-arbeiter.py) baut daraus dieselbe Stem-Datei wie sonst – nur das teure Rechnen wandert aus.

Ablauf:  naechster() → Titel reservieren · quelle() → Datei für den PC · spur_ziel()/spur_fertig() → Spuren annehmen
Solange sich der PC meldet (Datei AKTIV, jünger als 150 s), rechnet der Zynthian selbst keine Stems.
Rücksicht wie überall: im Auftritts-Modus, bei „Pausieren“ und solange gespielt wird, bekommt der PC nichts – außer im
Dauertest: dann spielt nur der Test, und der Zynthian schickt bloß Titel hin und legt die fertige Stem-Datei ab (die baut
der PC selbst zusammen; vier lose Spuren einer alten PC-Fassung bleiben bis nach dem Test liegen)."""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
DATEN = "/zynthian/zynthian-my-data/dj"
EINGANG = os.environ.get("ZS_STEMS_PC", os.path.join(DATEN, ".stems-pc"))         # hier liegen Aufträge und Spuren
AKTIV = os.environ.get("ZS_STEMS_PC_AKTIV", "/run/zynsimple-stems-pc")            # der PC meldet sich
AKTIV_S = 150
BEKANNT = os.environ.get("ZS_STEMS_PC_BEKANNT", os.path.join(DATEN, ".stems-pc-bekannt.json"))   # PC-Programm ist eingerichtet
BEKANNT_S = 600                 # so selten wird „zuletzt gesehen“ auf die Karte geschrieben
RESERVIERT_S = 45 * 60          # so lange gehört ein Titel dem PC, bevor ihn wieder jemand anders nehmen darf
SPUREN = ("drums", "bass", "other", "vocals")
SPUR_MAX = 400 * 1024 * 1024
STATUS = "/tmp/zynsimple-stems.json"
PC_ORDNER = os.path.join(HIER, "pc")
_modul = {}
for _p in (HIER, PC_ORDNER):
    if _p not in sys.path:
        sys.path.append(_p)
import stemdatei  # noqa: E402      Ordnernamen prüfen – derselbe Code wie im PC-Programm
import stems_ordner  # noqa: E402   Stems im gleichen Unterordner wie ihr Original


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


def dauertest_laeuft():
    """Dauertest (Marke jünger als 90 s): dann spielt nur der Test – der PC darf weiterrechnen."""
    try:
        return time.time() - os.path.getmtime(os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")) < 90
    except OSError:
        return False


def _melden(wer, starter=""):
    try:
        with open(AKTIV, "w", encoding="utf-8") as f:
            f.write(str(wer or "PC")[:60])
    except OSError:
        pass
    # Merken, dass es am PC ein eingerichtetes Programm gibt → die Zentrale bietet „Starten“ statt „Herunterladen“
    alt = bekannt()
    starter = "".join(c for c in str(starter or "") if c.isalnum() or c in ".-")[:12]
    if alt.get("wer") == str(wer or "PC")[:60] and alt.get("starter", "") == starter and \
            time.time() - alt.get("zuletzt", 0) < BEKANNT_S:
        return
    try:
        os.makedirs(os.path.dirname(BEKANNT), exist_ok=True)
        with open(BEKANNT + ".neu", "w", encoding="utf-8") as f:
            json.dump({"wer": str(wer or "PC")[:60], "starter": starter, "zuletzt": int(time.time())}, f)
        os.replace(BEKANNT + ".neu", BEKANNT)
    except OSError:
        pass


def bekannt():
    """{"wer", "starter", "zuletzt"} des PC-Programms, das sich zuletzt gemeldet hat – oder {}.
    starter = Version des fest eingerichteten Starters (leer = alter Starter aus dem Download-Ordner)."""
    try:
        with open(BEKANNT, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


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


def _ordner():
    """Musik-, Stems- und Eingangsordner, wie sie der Stem-Dienst gerade benutzt."""
    a = arbeiter()
    return a.MUSIK, a.AUSGABE, a.EINGANG


def unterordner_von(quelle):
    """Unterordner des Originals („Künstler/Album“) – dort liegt seine Stem-Datei, auf dem Zynthian wie am PC."""
    musik, _, eingang = _ordner()
    return stems_ordner.unterordner(quelle, musik, eingang)


def stem_liste():
    """Alle Stem-Dateien auf dem Zynthian – für „Stems am PC sichern“.
    → [{name, pfad (relativ zum Stems-Ordner, mit „/“), ordner, groesse, zeit}]"""
    _, stems, _ = _ordner()
    out = []
    for p, rel in stems_ordner.alle_stems(stems):
        if not rel.lower().endswith(".stem.mp4"):
            continue
        try:
            st = os.stat(p)
        except OSError:
            continue
        ordner = rel.rpartition("/")[0]
        out.append({"name": os.path.basename(p), "pfad": rel, "ordner": ordner, "groesse": st.st_size, "zeit": int(st.st_mtime)})
    return out


def _stem_name(name):
    """Relativer Pfad („Künstler/Album/Titel.stem.mp4“) oder nur der Name → (Unterordner, Name). Gefährliches → Fehler."""
    try:
        return stemdatei.stem_relpfad(name)
    except stemdatei.PfadFehler as e:
        raise Fehler(str(e))


def stem_pfad(name):
    """Eine Stem-Datei des Zynthian (zum Sichern am PC). Nur der Name (ältere PC-Fassung): wird überall gesucht."""
    rel, n = _stem_name(name)
    _, stems, _ = _ordner()
    p = stems_ordner.pfad(stems, rel, n)
    if not os.path.isfile(p) and "/" not in str(name).replace("\\", "/"):
        treffer = [q for q, r in stems_ordner.alle_stems(stems) if os.path.basename(q) == n]
        p = treffer[0] if len(treffer) == 1 else p
    if not os.path.isfile(p):
        raise Fehler("Diese Stem-Datei gibt es auf dem Zynthian nicht")
    return p


def _original_ordner(namen):
    """{Stem-Name: Unterordner des Originals} für Namen, deren Original eindeutig auf dem Zynthian liegt."""
    musik, stems, eingang = _ordner()
    aussen, drin = stems_ordner.originale(musik, stems, eingang)
    out = {}
    for n in namen:
        b = stems_ordner._basis(n).lower()
        for quelle in (aussen, drin):
            k = stems_ordner._eindeutig(quelle.get(b, []))
            if len(k) == 1:
                out[n] = stems_ordner.unterordner(k[0], musik, eingang)
                break
            if k:
                break
    return out


def ordner_fuer(namen):
    """Für das Sortieren am PC: in welchen Unterordner gehört jede Stem-Datei? Zuerst, wo sie auf dem Zynthian liegt,
    sonst wo ihr Original liegt. → {name: Unterordner ("" = oben) oder None (unbekannt)}"""
    namen = [str(n) for n in namen if isinstance(n, str)][:20000]
    _, stems, _ = _ordner()
    da = {}
    for p, rel in stems_ordner.alle_stems(stems):
        o = rel.rpartition("/")[0]
        if o.split("/")[0] != stemdatei.UNSORTIERT:
            da.setdefault(os.path.basename(p).lower(), o)
    out = {n: da.get(n.lower()) for n in namen}
    fehlt = [n for n, o in out.items() if o is None]
    if fehlt:
        out.update(_original_ordner(fehlt))
    return out


def zurueck_ziel(name, n):
    """Wohin eine vom PC zurückgespielte Stem-Datei kommt: in den Ordner ihres Originals (liegt es eindeutig auf dem
    Zynthian), sonst in den mitgeschickten Unterordner. Vorhandene werden nie überschrieben – auch nicht, wenn
    dieselbe Stem-Datei in einem anderen Ordner liegt."""
    a = arbeiter()
    rel, n_ = _stem_name(name)
    if rel.split("/")[0] == stemdatei.UNSORTIERT:
        rel = ""
    if n_.lower() in {os.path.basename(q).lower() for q, _ in stems_ordner.alle_stems(a.AUSGABE)}:
        raise Fehler("Diese Stem-Datei ist schon auf dem Zynthian")
    rel = _original_ordner([n_]).get(n_, rel)
    p = stems_ordner.pfad(a.AUSGABE, rel, n_)
    if not platz_fuer(n):
        raise Fehler("Speicher des Zynthian fast voll")
    os.makedirs(os.path.dirname(p), exist_ok=True)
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


def naechster(wer="", nur_melden=False, starter=""):
    """Der PC fragt nach Arbeit. → {"auftrag": Kennung oder None, "name", "groesse", "wartend", "pause", "version"}
    nur_melden: nur „ich bin noch da“ (während der PC rechnet und gerade keinen neuen Titel braucht)."""
    _melden(wer, starter)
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
    if a.wird_gespielt() and not dauertest_laeuft():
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
        antwort.update(auftrag=h, name=os.path.basename(quelle), groesse=os.path.getsize(quelle),
                       unterordner=unterordner_von(quelle))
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
            "abgeliefert": sum(1 for x in a.values() if x["fertig"]), "version": version(), "bekannt": bekannt()}
