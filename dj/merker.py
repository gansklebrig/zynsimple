#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – gemeinsame Merker mit Ablaufzeit („gerade läuft ein gewollter Wechsel / eine Installation / der Dauertest
räumt auf“).

Warum: Liegengebliebene Merker haben früher Updates blockiert oder dafür gesorgt, dass nach einem Absturz niemand das
Mischpult zurückholte. Darum hat jeder Merker hier eine Ablaufzeit – ist sie vorbei, gilt er als verwaist und wird von
der Wache (dj/rettung.py) weggeräumt. Kein Merker kann damit länger als seine Frist etwas sperren.

Dateien (alle in /run, also nach jedem Neustart leer; über Umgebungsvariablen umstellbar für die Tests):
  zynsimple-wechsel                 „<bis> <wer>“   gewollter Programmwechsel läuft (zynsimple-dj, Notausgang, Dauertest)
  zynsimple-installation            „<bis> <pid> <was>“   install.sh läuft; <bis> = letzte SCHRITT-Zeile + 10 min
  zynsimple-dauertest.laeuft        (Zeitstempel der Datei) Dauertest läuft – gilt 90 s ab der letzten Erneuerung
  zynsimple-dauertest.stopp         BACK gehalten: der Test soll enden
  zynsimple-dauertest.aufraeumen    „<bis>“   der Test ist vorbei, spielt den Stand zurück und startet das Mischpult

Aus der Shell setzen:  echo "$(( $(date +%s) + 60 )) dj" > /run/zynsimple-wechsel
Nur Standardbibliothek.
"""
import os
import time

RUN = os.environ.get("ZS_RUN", "/run")
WECHSEL = os.environ.get("ZS_WECHSEL_MERKER", os.path.join(RUN, "zynsimple-wechsel"))
INSTALLATION = os.environ.get("ZS_INST_MERKER", os.path.join(RUN, "zynsimple-installation"))
DT_MARKE = os.environ.get("ZS_DT_MARKE", os.path.join(RUN, "zynsimple-dauertest.laeuft"))
DT_STOPP = os.environ.get("ZS_DT_STOPP", os.path.join(RUN, "zynsimple-dauertest.stopp"))
DT_AUFRAEUMEN = os.environ.get("ZS_DT_AUFRAEUMEN", os.path.join(RUN, "zynsimple-dauertest.aufraeumen"))
START_AKTION = os.environ.get("ZS_START_AKTION", os.path.join(RUN, "zynsimple-start-aktion"))
KEINE_RETTUNG = os.environ.get("ZS_KEINE_RETTUNG", os.path.join(RUN, "zynsimple-keine-rettung"))

DT_FRISCH_S = 90            # so lange gilt die Dauertest-Marke nach ihrer letzten Erneuerung
HOECHSTENS_S = 3600         # eine Ablaufzeit weiter in der Zukunft ist unsinnig → verwaist (falsche Uhr, kaputte Datei)
OHNE_ZEIT_S = 120           # Merker ohne lesbare Ablaufzeit gelten so lange ab ihrem Zeitstempel


def setzen(pfad, sekunden, *rest, jetzt=None):
    """Merker anlegen oder verlängern: gilt <sekunden> ab jetzt. rest = weitere Angaben (wer, pid …)."""
    jetzt = time.time() if jetzt is None else jetzt
    try:
        tmp = f"{pfad}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(" ".join([f"{jetzt + sekunden:.0f}"] + [str(x).replace(" ", "_") for x in rest]) + "\n")
        os.replace(tmp, pfad)
        return True
    except OSError:
        return False


def loeschen(pfad):
    try:
        os.remove(pfad)
        return True
    except OSError:
        return False


def lesen(pfad):
    """→ (bis, [weitere Angaben]) oder None, wenn es den Merker nicht gibt. bis = None: nicht lesbar."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            teile = f.read(200).split()
    except OSError:
        return None
    try:
        return float(teile[0]), teile[1:]
    except (IndexError, ValueError):
        return None, teile


def _alter(pfad, jetzt):
    try:
        return jetzt - os.path.getmtime(pfad)
    except OSError:
        return None


def gueltig(pfad, jetzt=None):
    """Gilt der Merker noch? (da, Ablaufzeit nicht vorbei und nicht unsinnig weit in der Zukunft)"""
    jetzt = time.time() if jetzt is None else jetzt
    m = lesen(pfad)
    if m is None:
        return False
    bis = m[0]
    if bis is None:                     # ohne Zeit: gilt OHNE_ZEIT_S ab dem Anlegen
        a = _alter(pfad, jetzt)
        return a is not None and a < OHNE_ZEIT_S
    return jetzt < bis <= jetzt + HOECHSTENS_S


def pid_lebt(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------------------------------------
# Dauertest
# ---------------------------------------------------------------------------------------------------------
def dauertest_zustand(jetzt=None):
    """„aus“ · „laeuft“ (Test läuft, kein Stopp gewünscht) · „raeumt_auf“ (BACK gehalten bzw. Test vorbei, der Stand
    wird zurückgespielt und das Mischpult gestartet)."""
    jetzt = time.time() if jetzt is None else jetzt
    a = _alter(DT_MARKE, jetzt)
    if a is not None and a < DT_FRISCH_S:
        return "raeumt_auf" if os.path.exists(DT_STOPP) else "laeuft"
    if gueltig(DT_AUFRAEUMEN, jetzt):
        return "raeumt_auf"
    return "aus"


# ---------------------------------------------------------------------------------------------------------
# Installation (install.sh)
# ---------------------------------------------------------------------------------------------------------
def installation(jetzt=None):
    """→ None (keine) · {"laeuft": bool, "haengt": bool, "verwaist": bool, "pid": int, "was": str, "bis": float}
    haengt = install.sh lebt, aber seit 10 min keine neue SCHRITT-Zeile; verwaist = install.sh lebt nicht mehr."""
    jetzt = time.time() if jetzt is None else jetzt
    m = lesen(INSTALLATION)
    if m is None:
        return None
    bis, rest = m
    pid = int(rest[0]) if rest and rest[0].isdigit() else 0
    lebt = pid_lebt(pid) if pid else False
    if bis is None:
        a = _alter(INSTALLATION, jetzt) or 0
        bis = jetzt - a + 600
    abgelaufen = not (jetzt < bis <= jetzt + HOECHSTENS_S)
    return {"laeuft": lebt and not abgelaufen, "haengt": lebt and abgelaufen, "verwaist": not lebt,
            "pid": pid, "was": rest[1] if len(rest) > 1 else "", "bis": bis}


def installation_laeuft(jetzt=None):
    i = installation(jetzt)
    return bool(i and i["laeuft"])


# ---------------------------------------------------------------------------------------------------------
# Zusammen: läuft gerade etwas Gewolltes, bei dem kurz keine Oberfläche da sein darf?
# ---------------------------------------------------------------------------------------------------------
def gewollt(jetzt=None):
    """→ Grund (Text) oder "" """
    jetzt = time.time() if jetzt is None else jetzt
    if os.path.exists(KEINE_RETTUNG):
        return "Rettung von Hand abgeschaltet"
    if gueltig(WECHSEL, jetzt):
        m = lesen(WECHSEL) or (None, [])
        return "Programmwechsel" + (f" ({m[1][0]})" if m[1] else "")
    if installation_laeuft(jetzt):
        return "Installation läuft"
    z = dauertest_zustand(jetzt)
    if z == "laeuft":
        return "Dauertest läuft"
    if z == "raeumt_auf":
        return "Dauertest räumt auf"
    return ""


def aufraeumen(jetzt=None, dienst_aktiv=None):
    """Verwaiste Merker entfernen. dienst_aktiv(name) → bool (für die Ziel-Dateien der Programme). → [(datei, grund)]"""
    jetzt = time.time() if jetzt is None else jetzt
    weg = []

    def raus(pfad, grund):
        if loeschen(pfad):
            weg.append((os.path.basename(pfad), grund))

    if os.path.exists(WECHSEL) and not gueltig(WECHSEL, jetzt):
        raus(WECHSEL, "Wechsel-Merker abgelaufen")
    i = installation(jetzt)
    if i and i["verwaist"]:
        raus(INSTALLATION, "Installation läuft nicht mehr")
    if os.path.exists(DT_AUFRAEUMEN) and not gueltig(DT_AUFRAEUMEN, jetzt):
        raus(DT_AUFRAEUMEN, "Dauertest-Aufräumen abgelaufen")
    a = _alter(DT_MARKE, jetzt)
    if a is not None and a >= DT_FRISCH_S:
        raus(DT_MARKE, "Dauertest-Marke abgelaufen")
    a = _alter(DT_STOPP, jetzt)
    if a is not None and a >= 300 and dauertest_zustand(jetzt) == "aus":
        raus(DT_STOPP, "Stopp-Wunsch ohne laufenden Dauertest")
    a = _alter(START_AKTION, jetzt)
    if a is not None and a >= 600:
        raus(START_AKTION, "Start-Auftrag älter als 10 min (z. B. ein vergessenes Update)")
    # Ziel-Dateien der Programme („was kommt nach dem Ende“): nur sinnvoll, solange das Programm läuft oder gerade endet.
    # Liegt eine alte da, hielte die Wache jeden Absturz für gewollt bzw. das Programm startete danach nichts.
    if dienst_aktiv is not None:
        for name, dienst in (("zynsimple-dj", "zynsimple-dj"), ("tekk-maschine", "tekk-maschine"), ("tekkmaschine", "tekk-maschine"),
                             ("bard-hero", "bard-hero"), ("bardhero", "bard-hero"), ("imres", "imres-buehne")):
            p = os.path.join(RUN, f"{name}.ziel")
            a = _alter(p, jetzt)
            if a is not None and a >= 120:
                try:
                    an = dienst_aktiv(dienst)
                except Exception:
                    an = True
                if not an:
                    raus(p, "Ziel-Datei eines beendeten Programms")
    return weg
