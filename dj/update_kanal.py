#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – woher kommt das Update? EINE Stelle für Mischpult (zynsimple/updater.py) und Zentrale (dj/zentrale.py).

Früher las das Mischpult einen „ausdrücklichen“ update_branch, die Zentrale nicht – stand in zynsimple.json noch ein alter
Zweig (z. B. aus einer zurückgespielten Sicherung), zeigte die Zentrale „9.1 ist da“, das Mischpult fragte aber einen
anderen Zweig und fand nichts. Jetzt gilt:
  • Kanal „stabil“ (Vorgabe) → Zweig stabil, Kanal „test“ → Zweig main. Andere Zweige gibt es nicht. NUR der Kanal
    entscheidet: update_branch ist eine Altlast – egal welcher Wert („stabil“, „main“ oder fremd) –, wird nie mehr
    ausgewertet und von aufraeumen() (Selbstheilung beim Start, nach dem Zurückspielen) aus zynsimple.json entfernt.
    Früher konnte ein alter update_branch „stabil“ den Kanal „Test“ überstimmen.
  • Repo: gansklebrig/zynsimple; ein anderes nur, wenn es eine gültige Form „besitzer/zynsimple…“ hat.
Nur Standardbibliothek.
"""
import json
import os
import re
import time

STANDARD_REPO = "gansklebrig/zynsimple"
KANAELE = {"stabil": "stabil", "test": "main"}
REPO_FORM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/zynsimple[A-Za-z0-9._-]{0,40}$")
# Diese Schlüssel gehören zum Update/zur Technik, nicht zu den Nutzer-Einstellungen: beim Zurückspielen einer Sicherung
# bleiben sie, wie sie jetzt sind (dj/zentrale_extra.py), und die Selbstheilung räumt veraltete Werte auf.
INTERNE_SCHLUESSEL = ("update_branch", "update_repo", "update_kanal", "update_check", "version", "VERSION",
                      "update_gesperrt", "letztes_update", "update_fertig", "rueckfall", "dauertest", "auftritt")


def repo_zweig(settings):
    """→ (repo, zweig, hinweise[])"""
    s = settings if isinstance(settings, dict) else {}
    hinweise = []
    kanal = s.get("update_kanal", "stabil")
    if kanal not in KANAELE:
        hinweise.append(f"unbekannter Update-Kanal „{kanal}“ – nehme „stabil“")
        kanal = "stabil"
    zweig = KANAELE[kanal]
    ub = s.get("update_branch")
    if ub not in (None, "", zweig):             # Altlast: nur melden, wenn sie etwas anderes sagt als der Kanal
        hinweise.append(f"veralteter Update-Zweig „{ub}“ ignoriert – der Kanal entscheidet: {kanal} (Zweig {zweig})")
    repo = s.get("update_repo") or STANDARD_REPO
    if not isinstance(repo, str) or not REPO_FORM.match(repo):
        hinweise.append(f"ungültiges Update-Repo „{repo}“ ignoriert – nehme {STANDARD_REPO}")
        repo = STANDARD_REPO
    return repo, zweig, hinweise


def beschreibung(settings):
    repo, zweig, _ = repo_zweig(settings)
    return f"Kanal {'Test' if zweig == 'main' else 'Stabil'} · github.com/{repo} (Zweig {zweig})"


def aufraeumen(pfad, protokoll=None):
    """Veraltete Update-Einträge in zynsimple.json richtigstellen (einmal beim Start / nach dem Zurückspielen).
    → Liste der Änderungen (leer = nichts zu tun)."""
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(d, dict):
        return []
    repo, zweig, hinweise = repo_zweig(d)
    def richtigstellen(neu):
        neu.pop("update_branch", None)          # Altlast – nur der Kanal entscheidet (auch „stabil“/„main“ weg)
        if neu.get("update_kanal") not in (None,) + tuple(KANAELE):
            neu["update_kanal"] = "stabil"
        if neu.get("update_repo") not in (None, repo):
            neu["update_repo"] = repo
        return neu
    if richtigstellen(dict(d)) == d:
        return []
    try:                                         # unter derselben Sperre wie ZynSimple (dj/sicher_schreiben.py)
        import sys
        hier = os.path.dirname(os.path.abspath(__file__))
        if hier not in sys.path:
            sys.path.append(hier)
        import sicher_schreiben
        sicher_schreiben.json_aendern(pfad, lambda x: richtigstellen(x if isinstance(x, dict) else dict(d)), vorgabe=dict,
                                      zeitgrenze=3.0, einrueckung=2)
    except ImportError:
        neu = richtigstellen(dict(d))
        tmp = f"{pfad}.tmp{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(neu, f, ensure_ascii=False, indent=2)
        os.replace(tmp, pfad)
    if protokoll:
        try:
            with open(protokoll, "a", encoding="utf-8") as f:
                for h in hinweise:
                    f.write(f"{time.strftime('%F %T')} AUFGERÄUMT zynsimple.json: {h}\n")
        except OSError:
            pass
    return hinweise or ["Update-Einträge vereinheitlicht (Altlast update_branch entfernt)"]
