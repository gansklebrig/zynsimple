# -*- coding: utf-8 -*-
"""
Steuerungs-Bibliothek: die komplette Bedien-Belegung unter einem Namen speichern und wieder laden – zum Ausprobieren
verschiedener Varianten (Zentrale → Hotkeys → „📚 Belegungen“).

Zur Belegung gehören (was es davon gibt):
  tasten-kombis.json   Hotkeys aller Programme (Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero …)
  tasten.json          Tastenbelegung
  dj/pads.json         Pad-Effekte im DJ-Pult (drei Seiten zu je 8)
  dj/regler.json       Regler-Belegung im DJ-Pult
  dj/uebergang.json    Übergänge im DJ-Pult

Abgelegt in /zynthian/zynthian-my-data/steuerungen/<kennung>/ (info.json + je Teil eine Datei). Vor jedem Laden wird
der aktuelle Stand als „vorher“ gemerkt – ein Tipp holt ihn zurück. Läuft ein Dauertest, wird aus seiner Sicherung
gespeichert (dein echter Stand, ohne Test-Hotkeys) und ein Laden auch in die Sicherung geschrieben – die geladene
Belegung bleibt also nach dem Test (dj/dauertest.py: echter_stand, uebernehmen).
"""
import json
import os
import re
import shutil
import sys
import time

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import sicher_schreiben as sicher  # noqa: E402

MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
ORDNER = os.environ.get("ZS_STEUERUNGEN", os.path.join(MEIN, "steuerungen"))
VORHER = "_vorher"
MAX = 40
# (Schlüssel, Pfad, Anzeige) – die Pfade wie in dauertest.SICHERN (gleiche Umgebungsvariablen)
TEILE = (
    ("hotkeys", os.environ.get("ZS_KOMBIS", os.path.join(MEIN, "tasten-kombis.json")), "Hotkeys"),
    ("tasten", os.path.join(MEIN, "tasten.json"), "Tastenbelegung"),
    ("pads", os.environ.get("ZS_PADS", os.path.join(MEIN, "dj", "pads.json")), "Pads (DJ)"),
    ("regler", os.path.join(MEIN, "dj", "regler.json"), "Regler (DJ)"),
    ("uebergang", os.path.join(MEIN, "dj", "uebergang.json"), "Übergänge (DJ)"),
)


def _dt():
    """dauertest.py (für echter_stand / uebernehmen) – fehlt es, geht alles ohne."""
    try:
        import importlib.util
        m = sys.modules.get("zs_dj_dauertest")
        if m is None:
            spec = importlib.util.spec_from_file_location("zs_dj_dauertest", os.path.join(HIER, "dauertest.py"))
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            sys.modules["zs_dj_dauertest"] = m
        return m
    except Exception:
        return None


def _quelle(pfad):
    dt = _dt()
    if dt is not None:
        try:
            return dt.echter_stand(pfad)
        except Exception:
            pass
    return pfad if os.path.exists(pfad) else None


def _kennung(name):
    k = re.sub(r"[^0-9a-zäöüß_-]+", "-", name.lower()).strip("-")[:40] or "belegung"
    return k


def _info(ordner):
    try:
        with open(os.path.join(ordner, "info.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def liste():
    """→ {"belegungen": [{kennung, name, zeit, teile}], "vorher": {…} oder None, "teile": [Anzeige …]} – neueste zuerst"""
    erg, vorher = [], None
    try:
        namen = os.listdir(ORDNER)
    except OSError:
        namen = []
    for k in namen:
        d = _info(os.path.join(ORDNER, k))
        if not d:
            continue
        e = {"kennung": k, "name": d.get("name", k), "zeit": d.get("zeit", 0), "teile": d.get("teile", [])}
        if k == VORHER:
            vorher = e
        elif not k.startswith(".") and not k.startswith("_"):
            erg.append(e)
    erg.sort(key=lambda e: -e["zeit"])
    return {"belegungen": erg, "vorher": vorher, "teile": [t[2] for t in TEILE]}


def _sichern_nach(ordner, name):
    tmp = ordner + ".neu"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    teile = []
    for schl, pfad, anzeige in TEILE:
        q = _quelle(pfad)
        if q is None:
            continue
        with open(q, "rb") as f:
            roh = f.read()
        if sicher.json_gueltig(roh):
            with open(os.path.join(tmp, schl + ".json"), "wb") as f:
                f.write(roh)
            teile.append(anzeige)
    with open(os.path.join(tmp, "info.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "zeit": int(time.time()), "teile": teile}, f, ensure_ascii=False)
    shutil.rmtree(ordner, ignore_errors=True)
    os.replace(tmp, ordner)
    return teile


def speichern(name):
    """Jetzige Belegung unter name ablegen (gleicher Name = ersetzen). → Text"""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:60]
    if not name:
        name = time.strftime("Belegung %d.%m. %H:%M")
    os.makedirs(ORDNER, exist_ok=True)
    k = _kennung(name)
    if k.startswith("_"):
        k = "b" + k
    if not os.path.isdir(os.path.join(ORDNER, k)) and len(liste()["belegungen"]) >= MAX:
        raise ValueError(f"Schon {MAX} Belegungen gespeichert – erst eine löschen")
    teile = _sichern_nach(os.path.join(ORDNER, k), name)
    if not teile:
        shutil.rmtree(os.path.join(ORDNER, k), ignore_errors=True)
        raise ValueError("Es gibt noch nichts zu speichern – alles steht auf Standard")
    return f"✓ „{name}“ gespeichert ({', '.join(teile)})"


def laden(kennung, kommandos_neu=None):
    """Belegung kennung übernehmen. Vorher wird der jetzige Stand als „vorher“ gemerkt (außer beim Zurückholen).
    Teile, die die Belegung nicht enthält, gehen auf Standard (Datei weg). → Text"""
    kennung = str(kennung or "")
    if not re.fullmatch(r"[0-9a-zäöüß_-]{1,41}", kennung):
        raise ValueError("Unbekannte Belegung")
    q = os.path.join(ORDNER, kennung)
    info = _info(q)
    if not info:
        raise ValueError("Diese Belegung gibt es nicht mehr")
    if kennung != VORHER:
        _sichern_nach(os.path.join(ORDNER, VORHER), "Stand vor dem Laden von „" + info.get("name", kennung) + "“")
    dt = _dt()
    for schl, pfad, _ in TEILE:
        datei = os.path.join(q, schl + ".json")
        if os.path.isfile(datei):
            with open(datei, "rb") as f:
                sicher.datei_schreiben(pfad, f.read())
        else:
            try:
                os.remove(pfad)
            except OSError:
                pass
        if dt is not None:
            try:
                dt.uebernehmen(pfad)                  # Dauertest läuft: bleibt auch danach
            except Exception:
                pass
    if callable(kommandos_neu):
        kommandos_neu()
    if kennung == VORHER:
        shutil.rmtree(q, ignore_errors=True)
        return "↶ Belegung von vorher zurück · gilt in jedem Programm spätestens beim nächsten Start"
    return f"✓ „{info.get('name', kennung)}“ geladen · gilt in jedem Programm spätestens beim nächsten Start"


def loeschen(kennung):
    kennung = str(kennung or "")
    if not re.fullmatch(r"[0-9a-zäöüß_-]{1,41}", kennung) or not os.path.isdir(os.path.join(ORDNER, kennung)):
        raise ValueError("Unbekannte Belegung")
    name = (_info(os.path.join(ORDNER, kennung)) or {}).get("name", kennung)
    shutil.rmtree(os.path.join(ORDNER, kennung), ignore_errors=True)
    return f"✓ „{name}“ gelöscht"


def befehl(d, kommandos_neu=None):
    was = str((d or {}).get("was", ""))
    if was == "speichern":
        return speichern(d.get("name", ""))
    if was == "laden":
        return laden(d.get("kennung", ""), kommandos_neu)
    if was == "vorher":
        return laden(VORHER, kommandos_neu)
    if was == "loeschen":
        return loeschen(d.get("kennung", ""))
    raise ValueError("Unbekannter Befehl")
