#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blockier-Prüfung: findet in den Oberflächen-Dateien (laufen im Tk-Hauptfaden) Aufrufe, die warten können –
subprocess.run/call/check_output/check_call, .wait(, .communicate(, urlopen(, time.sleep(, socket.create_connection(.
Steht die Oberfläche, steht das Bild und die Tasten (Auftrittssicherheit) – solche Aufrufe gehören in einen Faden.

Erlaubt (wird nicht gemeldet):
  - in Funktionen, die als Hintergrund markiert sind: Kommentar „# hintergrund“ in der def-Zeile oder Name endet auf
    _faden / _hintergrund (gilt auch für alles, was darin verschachtelt steht);
  - in Funktionen und Lambdas, die als target= an threading.Thread(...) gehen (in derselben Datei);
  - mit „# darf-warten: Grund“ in der Zeile des Aufrufs;
  - bekannte Stellen aus tests/blockier_erlaubt.txt (Datei | Funktion | Aufruf | Anzahl) – robust gegen
    verschobene Zeilen. Neue Stellen → Fehler (exit 1); Stellen der Liste, die es nicht mehr gibt → Hinweis.

Aufruf:  python3 tests/blockier_pruefung.py              prüfen
         python3 tests/blockier_pruefung.py --erzeugen   Liste aus dem aktuellen Stand neu schreiben
"""
import ast
import glob
import os
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTE = os.path.join(WURZEL, "tests", "blockier_erlaubt.txt")

# Oberflächen-Dateien: alles, was im Tk-Hauptfaden des Mischpults läuft, und die Tk-Fenster des DJ-Pults.
# zynsimple/web.py nicht: die Handy-Seite läuft in eigenen Fäden des Webservers.
OBERFLAECHE_MUSTER = ["zynsimple/*.py", "dj/dj-menue.py", "dj/dj-knopf.py", "dj/dj-hud.py", "dj/dj-splash.py"]
NICHT = {"zynsimple/web.py"}

SUBPROZESS = {"run", "call", "check_output", "check_call"}


def dateien():
    erg = set()
    for m in OBERFLAECHE_MUSTER:
        for p in glob.glob(os.path.join(WURZEL, m)):
            rel = os.path.relpath(p, WURZEL).replace(os.sep, "/")
            if rel not in NICHT:
                erg.add(rel)
    return sorted(erg)


class Sucher(ast.NodeVisitor):
    def __init__(self, zeilen, faden_ziele):
        self.zeilen = zeilen
        self.faden_ziele = faden_ziele        # Namen von Funktionen, die als Thread(target=…) laufen
        self.namen = []                        # Pfad der umgebenden Klassen/Funktionen
        self.hinter = [False]                  # liegt die aktuelle Stelle in einem Hintergrund-Teil?
        self.alias = {"subprocess": {"subprocess"}, "time": {"time"}, "socket": {"socket"}}
        self.direkt = {}                       # from subprocess import run → {"run": "subprocess.run"}
        self.funde = []                        # (funktion, aufruf, zeile)

    # --- Importe merken (import subprocess as sp, from time import sleep) ---
    def visit_Import(self, k):
        for a in k.names:
            if a.name in self.alias:
                self.alias[a.name].add(a.asname or a.name)

    def visit_ImportFrom(self, k):
        if k.module in ("subprocess", "time", "socket", "urllib.request"):
            for a in k.names:
                voll = f"{k.module}.{a.name}"
                if a.name in SUBPROZESS or voll in ("time.sleep", "socket.create_connection") or a.name == "urlopen":
                    self.direkt[a.asname or a.name] = "urlopen" if a.name == "urlopen" else voll

    # --- Gültigkeitsbereiche ---
    def visit_ClassDef(self, k):
        self.namen.append(k.name)
        self.generic_visit(k)
        self.namen.pop()

    def _funktion(self, k):
        defzeile = self.zeilen[k.lineno - 1] if k.lineno - 1 < len(self.zeilen) else ""
        markiert = ("# hintergrund" in defzeile.lower() or k.name.endswith(("_faden", "_hintergrund"))
                    or k.name in self.faden_ziele)
        self.namen.append(k.name)
        self.hinter.append(self.hinter[-1] or markiert)
        self.generic_visit(k)
        self.hinter.pop()
        self.namen.pop()

    visit_FunctionDef = _funktion
    visit_AsyncFunctionDef = _funktion

    def visit_Lambda(self, k):
        self.hinter.append(self.hinter[-1] or id(k) in self.faden_ziele)
        self.generic_visit(k)
        self.hinter.pop()

    # --- Aufrufe ---
    def _art(self, f):
        if isinstance(f, ast.Attribute):
            if isinstance(f.value, ast.Name):
                basis = f.value.id
                if basis in self.alias["subprocess"] and f.attr in SUBPROZESS:
                    return "subprocess." + f.attr
                if basis in self.alias["time"] and f.attr == "sleep":
                    return "time.sleep"
                if basis in self.alias["socket"] and f.attr == "create_connection":
                    return "socket.create_connection"
            if f.attr == "urlopen":
                return "urlopen"
            if f.attr in ("wait", "communicate"):
                return "." + f.attr
        elif isinstance(f, ast.Name):
            if f.id in self.direkt:
                return self.direkt[f.id]
            if f.id == "urlopen":
                return "urlopen"
        return None

    def visit_Call(self, k):
        art = self._art(k.func)
        if art and not self.hinter[-1]:
            ende = getattr(k, "end_lineno", k.lineno) or k.lineno
            text = "\n".join(self.zeilen[k.lineno - 1:ende])
            if "# darf-warten:" not in text:
                funktion = ".".join(self.namen) or "<modul>"
                self.funde.append((funktion, art, k.lineno))
        self.generic_visit(k)


def faden_ziele(baum):
    """Alles, was als threading.Thread(target=…) gestartet wird: Funktionsnamen und Lambda-Knoten."""
    ziele = set()
    for k in ast.walk(baum):
        if not isinstance(k, ast.Call):
            continue
        f = k.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        if name not in ("Thread", "Timer", "start_new_thread", "submit"):
            continue
        kandidaten = [kw.value for kw in k.keywords if kw.arg in ("target", "function")]
        if name == "Timer" and len(k.args) >= 2:
            kandidaten.append(k.args[1])
        if name in ("start_new_thread", "submit") and k.args:
            kandidaten.append(k.args[0])
        for z in kandidaten:
            if isinstance(z, ast.Name):
                ziele.add(z.id)
            elif isinstance(z, ast.Attribute):
                ziele.add(z.attr)
            elif isinstance(z, ast.Lambda):
                ziele.add(id(z))
    return ziele


def pruefen_datei(rel):
    with open(os.path.join(WURZEL, rel), encoding="utf-8") as f:
        quelle = f.read()
    baum = ast.parse(quelle, rel)
    s = Sucher(quelle.splitlines(), faden_ziele(baum))
    s.visit(baum)
    return s.funde


def alle_funde():
    """{(datei, funktion, aufruf): [zeilen]}"""
    erg = {}
    for rel in dateien():
        for funktion, art, zeile in pruefen_datei(rel):
            erg.setdefault((rel, funktion, art), []).append(zeile)
    return erg


def liste_lesen():
    erlaubt = {}
    try:
        with open(LISTE, encoding="utf-8") as f:
            for z in f:
                z = z.split("#", 1)[0].strip()
                if not z:
                    continue
                teile = [t.strip() for t in z.split("|")]
                if len(teile) < 3:
                    continue
                anzahl = int(teile[3]) if len(teile) > 3 and teile[3].isdigit() else 1
                erlaubt[(teile[0], teile[1], teile[2])] = anzahl
    except FileNotFoundError:
        pass
    return erlaubt


def liste_schreiben(funde):
    with open(LISTE, "w", encoding="utf-8") as f:
        f.write("# Bekannte blockierende Aufrufe in Oberflächen-Dateien (tests/blockier_pruefung.py).\n"
                "# Format: Datei | Funktion | Aufruf | Anzahl – ohne Zeilennummern, damit Verschieben nichts ändert.\n"
                "# Ziel: diese Liste wird kleiner. Behobene Stellen streichen; neue Stellen gehören in einen Faden\n"
                "# (oder bekommen „# darf-warten: Grund“). Neu erzeugen: python3 tests/blockier_pruefung.py --erzeugen\n")
        for (datei, funktion, art), zeilen in sorted(funde.items()):
            f.write(f"{datei} | {funktion} | {art} | {len(zeilen)}\n")


def main():
    funde = alle_funde()
    if "--erzeugen" in sys.argv:
        liste_schreiben(funde)
        print(f"{LISTE}: {len(funde)} Einträge ({sum(len(z) for z in funde.values())} Aufrufe)")
        return 0
    erlaubt = liste_lesen()
    neu, weg = [], []
    for schluessel, zeilen in sorted(funde.items()):
        darf = erlaubt.get(schluessel, 0)
        if len(zeilen) > darf:
            datei, funktion, art = schluessel
            zeilen_text = ", ".join(str(z) for z in zeilen)
            neu.append(f"  {datei}:{zeilen_text}  {funktion}  {art}  ({len(zeilen)}×, erlaubt {darf}×)")
    for schluessel, darf in sorted(erlaubt.items()):
        da = len(funde.get(schluessel, []))
        if da < darf:
            weg.append(f"  {' | '.join(schluessel)} | {darf}" + (f"  (nur noch {da}×)" if da else "  (gibt es nicht mehr)"))
    if weg:
        print("Hinweis: diese Einträge in tests/blockier_erlaubt.txt sind erledigt – bitte streichen bzw. Anzahl senken:")
        print("\n".join(weg))
    if neu:
        print("✗ Neue blockierende Aufrufe in Oberflächen-Dateien (Tk-Hauptfaden) – in einen Faden verlegen,")
        print("  die Funktion als Hintergrund markieren (# hintergrund / Name …_faden) oder „# darf-warten: Grund“ dazuschreiben:")
        print("\n".join(neu))
        return 1
    print(f"Blockier-Prüfung: keine neuen blockierenden Aufrufe ({len(erlaubt)} bekannte Stellen in der Liste)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
