#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple – Diagnose automatisch hochladen.

Alles Neue im Ordner „MUSIK gekauft/_Diagnose“ (Absturz-Protokolle, Wache-Protokolle vor einem Einfrieren)
wird in ein privates GitHub-Repository geladen, sobald Internet da ist. Dort kann Claude es direkt lesen.

Einrichtung (einmal, am Handy unter http://zynthian.local:8090 → Extras → 🩺 „Diagnose automatisch hochladen“):
  privates Repository (z. B. zynsimple-diagnose) + Fine-grained Token nur für dieses Repository,
  Recht „Contents: Read and write“. Gespeichert in /zynthian/zynthian-my-data/zynsimple/diagnose.json.

Aufruf:  diagnose-hochladen.py            neue Dateien hochladen (die Wache ruft das jede Minute auf)
         diagnose-hochladen.py --test     Verbindung prüfen (lädt eine kleine Testdatei hoch)
         diagnose-hochladen.py --jetzt    zusätzlich das laufende Wache-Protokoll hochladen
         diagnose-hochladen.py --alles    ALLES Gespeicherte auf einmal senden – auch alte Meldungen aus der Zeit vor der
                                          Einrichtung und solche, die schon einmal gesendet wurden: sämtliche Protokolle
                                          und Berichte von ZynSimple, DJ-Pult, Tekk-Maschine, Bard Hero und Barden Beats,
                                          gebündelt in wenige große Textdateien (Ordner „alles-<Zeit>“, mit inhalt.txt)
         diagnose-hochladen.py --alles-zaehlen   nur zählen, was „--alles“ senden würde (JSON)
"""
import base64
import glob
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request

# (die Umgebungsvariablen sind nur für die Tests da – auf dem Gerät gelten die festen Orte)
WURZEL = os.environ.get("ZS_DIAG_WURZEL", "/zynthian/zynthian-my-data")
KONF = os.environ.get("ZS_DIAG_KONF", "/zynthian/zynthian-my-data/zynsimple/diagnose.json")
ORDNER = os.environ.get("ZS_DIAG_ORDNER", "/zynthian/zynthian-my-data/dj/MUSIK gekauft/_Diagnose")
MERKER = os.path.join(ORDNER, ".hochgeladen.json")
WACHE = os.environ.get("ZS_DIAG_WACHE", "/zynthian/zynthian-my-data/zynsimple/wache.log")
# Hänger-Bericht des Mischpults (zynsimple/waechter.py): wird hochgeladen, sobald er sich geändert hat
HAENGER = os.environ.get("ZS_DIAG_HAENGER", os.path.join(WURZEL, "zynsimple", "haenger.log"))
SPERRE = os.environ.get("ZS_DIAG_SPERRE", "/run/zynsimple-diagnose.lock")
AUFTRITT = os.environ.get("ZS_AUFTRITT", os.path.join(WURZEL, "auftritt-modus"))
API = os.environ.get("ZS_DIAG_API", "https://api.github.com")
MAX_BYTES = 900 * 1024
TEIL_BYTES = 700 * 1024                # „--alles“: so groß wird eine gebündelte Datei höchstens
JE_DATEI_BYTES = 400 * 1024            # von einer einzelnen riesigen Datei zählt nur das Ende
# wo die Programme ihre Protokolle und Berichte ablegen (Ordner unter WURZEL → Name im Bericht)
QUELLEN = [("zynsimple", "ZynSimple"), ("tekkmaschine", "Tekk-Maschine"), ("bardhero", "Bard Hero"), ("bard-hero", "Bard Hero"),
           ("imres", "Barden Beats"), ("dj", "DJ-Pult")]


def konf():
    try:
        with open(KONF, encoding="utf-8") as f:
            k = json.load(f)
        if k.get("token") and k.get("repo"):
            return k
    except Exception:
        pass
    return None


def hochladen(k, pfad_im_repo, inhalt, nachricht):
    if len(inhalt) > MAX_BYTES:
        inhalt = b"[gekuerzt - nur das Ende]\n" + inhalt[-MAX_BYTES:]
    url = f"{API}/repos/{k['repo']}/contents/{urllib.request.quote(pfad_im_repo)}"
    daten = json.dumps({"message": nachricht, "content": base64.b64encode(inhalt).decode()}).encode()
    req = urllib.request.Request(url, data=daten, method="PUT", headers={
        "Authorization": f"Bearer {k['token']}", "Accept": "application/vnd.github+json",
        "User-Agent": "ZynSimple-Diagnose", "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def lesen(p):
    with open(p, "rb") as f:
        return f.read()


def sammeln():
    """Alles, was an Protokollen und Berichten auf dem Gerät liegt: [(name im bericht, pfad, zeit, größe)], älteste zuerst."""
    gefunden, gesehen = [], set()

    def nimm(name, pfad):
        try:
            echt = os.path.realpath(pfad)
            if echt in gesehen or not os.path.isfile(echt) or os.path.getsize(echt) == 0:
                return
            gesehen.add(echt)
            gefunden.append((name, echt, int(os.path.getmtime(echt)), os.path.getsize(echt)))
        except OSError:
            pass

    for p in sorted(glob.glob(os.path.join(glob.escape(ORDNER), "*.txt"))):
        nimm("Diagnose/" + os.path.basename(p), p)
    for p in sorted(glob.glob(glob.escape(WACHE) + "*")):
        nimm("Wache/" + os.path.basename(p), p)
    for ordner, titel in QUELLEN:
        basis = os.path.join(WURZEL, ordner)
        for muster in ("*.log", "*.log.*", "berichte/*/*.txt", "updates/*.log", "protokolle/*.log", "protokolle/*.txt"):
            for p in sorted(glob.glob(os.path.join(glob.escape(basis), muster))):
                nimm(f"{titel}/{os.path.relpath(p, basis)}", p)
    for p in sorted(glob.glob(os.path.join(glob.escape(WURZEL), ".*-update.log"))):
        nimm("Updates/" + os.path.basename(p), p)
    gefunden.sort(key=lambda e: (e[2], e[0]))
    return gefunden


def aufraeumen(gesendet):
    """Nach einem vollständig geglückten „Alles senden“: was jetzt auf GitHub liegt, verschwindet vom Gerät.
    Berichte und alte (rotierte) Protokolle werden gelöscht; laufende Protokolle (*.log) nur geleert – ein Programm, das gerade
    hineinschreibt, schreibt einfach weiter. Was sich seit dem Lesen verändert hat, bleibt liegen (es kommt beim nächsten Mal mit).
    → (gelöscht, geleert, frei gewordene Bytes)"""
    weg = leer = frei = 0
    for pfad, zeit, gr in gesendet:
        try:
            st = os.stat(pfad)
            if int(st.st_mtime) != zeit or st.st_size != gr:
                continue
            if pfad.endswith(".log"):
                os.truncate(pfad, 0)
                leer += 1
            else:
                os.remove(pfad)
                weg += 1
            frei += gr
        except OSError:
            pass
    try:                                                # der Merkzettel der Einzel-Uploads kennt nur noch, was es gibt
        with open(MERKER, encoding="utf-8") as f:
            merk = json.load(f)
        merk = {n: z for n, z in merk.items() if os.path.exists(os.path.join(ORDNER, n))}
        with open(MERKER, "w", encoding="utf-8") as f:
            json.dump(merk, f)
    except Exception:
        pass
    return weg, leer, frei


def _alles(k):
    """Sämtliche gespeicherten Meldungen gebündelt hochladen. Gibt Fortschritt als „SCHRITT n/m Text“ aus."""
    dateien = sammeln()
    if not dateien:
        print("Fertig! Es liegt nichts Gespeichertes auf dem Gerät.")
        return 0
    geraet = socket.gethostname() or "zynthian"
    ziel = f"{geraet}/alles-{time.strftime('%Y-%m-%d_%H%M%S')}"
    teile, jetzt, inhalt, gelesen = [], [], [], []
    groesse = 0
    for name, pfad, zeit, gr in dateien:
        try:
            roh = lesen(pfad)
        except OSError:
            continue
        gelesen.append((pfad, zeit, gr))
        if len(roh) > JE_DATEI_BYTES:
            roh = b"[gekuerzt - nur das Ende]\n" + roh[-JE_DATEI_BYTES:]
        kopf = f"\n\n===== {name} · {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(zeit))} · {gr} Bytes =====\n".encode()
        if jetzt and groesse + len(kopf) + len(roh) > TEIL_BYTES:
            teile.append(b"".join(jetzt))
            jetzt, groesse = [], 0
        jetzt += [kopf, roh]
        groesse += len(kopf) + len(roh)
        inhalt.append(f"Teil {len(teile) + 1:02d} · {time.strftime('%Y-%m-%d %H:%M', time.localtime(zeit))} · {gr:>9} Bytes · {name}")
    if jetzt:
        teile.append(b"".join(jetzt))
    n = len(teile) + 1
    kopfzeile = (f"Alle gespeicherten Meldungen von {geraet} · gesendet {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                 f"{len(inhalt)} Dateien in {len(teile)} Teilen (teil-01.txt …). Älteste zuerst.\n\n")
    auftraege = [("inhalt.txt", (kopfzeile + "\n".join(inhalt) + "\n").encode())] + [(f"teil-{i + 1:02d}.txt", t) for i, t in enumerate(teile)]
    for i, (name, daten) in enumerate(auftraege):
        for versuch in (1, 2, 3):
            try:
                hochladen(k, f"{ziel}/{name}", daten, f"Alle Meldungen: {name}")
                break
            except urllib.error.HTTPError as e:
                if e.code == 422:                       # liegt schon dort
                    break
                if versuch == 3 or e.code in (401, 404):
                    print({401: "Abgebrochen: Schlüssel falsch oder abgelaufen", 404: "Abgebrochen: Repository nicht gefunden"}.get(
                        e.code, f"Abgebrochen bei {name}: GitHub-Fehler {e.code}"))
                    return 1
            except Exception as e:
                if versuch == 3:
                    print(f"Abgebrochen bei {name}: keine Verbindung ({e})")
                    return 1
            time.sleep(3 * versuch)
        print(f"SCHRITT {i + 1}/{n} {name} gesendet", flush=True)
    weg, leer, frei = aufraeumen(gelesen)                # erst jetzt, wo wirklich jeder Teil auf GitHub liegt
    print(f"Fertig! {len(inhalt)} Dateien in {len(teile)} Teilen gesendet – liegen in {k['repo']} unter {ziel}/ · "
          f"auf dem Gerät aufgeräumt: {weg} gelöscht, {leer} Protokolle geleert ({frei // 1024} kB frei)")
    return 0


def main():
    if "--alles-zaehlen" in sys.argv:
        d = sammeln()
        print(json.dumps({"dateien": len(d), "bytes": sum(e[3] for e in d)}))
        return 0
    k = konf()
    if not k:
        print("Diagnose-Upload ist nicht eingerichtet")
        return 2
    if os.path.exists(AUFTRITT) and "--test" not in sys.argv:    # Auftritts-Modus: nichts ins Netz, es bleibt liegen
        print("Auftritts-Modus: Upload aufgeschoben – die Berichte bleiben liegen und gehen danach von selbst raus")
        return 0
    # nicht doppelt laufen
    alles = "--alles" in sys.argv
    for versuch in range(90 if alles else 1):           # „alles“ wartet, bis der Lauf der Wache durch ist – statt still aufzugeben
        try:
            fd = os.open(SPERRE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            try:
                alt = time.time() - os.path.getmtime(SPERRE) >= 600
            except OSError:
                continue
            if alt:
                try:
                    os.remove(SPERRE)
                except OSError:
                    pass
                continue
            if not alles:
                return 0
            time.sleep(1)
    else:
        if alles:
            print("Abgebrochen: ein anderer Upload läuft noch – gleich nochmal versuchen")
            return 1
        return 0
    try:
        return _alles(k) if alles else _main(k)
    finally:
        try:
            os.remove(SPERRE)
        except OSError:
            pass


def _main(k):
    geraet = socket.gethostname() or "zynthian"
    tag = time.strftime("%Y-%m-%d")
    if "--test" in sys.argv:
        try:
            hochladen(k, f"{geraet}/test-{time.strftime('%Y-%m-%d_%H%M%S')}.txt",
                      f"Verbindung klappt · {time.strftime('%F %T')}\n".encode(), "Test vom Zynthian")
            print("OK – Diagnose-Upload funktioniert")
            return 0
        except urllib.error.HTTPError as e:
            print({401: "Token falsch oder abgelaufen", 403: "Token darf nicht schreiben (Contents: Read and write?)",
                   404: "Repository nicht gefunden (Name? Token für dieses Repository freigegeben?)"}.get(
                e.code, f"GitHub-Fehler {e.code}"))
            return 1
        except Exception as e:
            print(f"Keine Verbindung: {e}")
            return 1
    try:
        with open(MERKER, encoding="utf-8") as f:
            erledigt = json.load(f)
    except Exception:
        erledigt = {}
    neu = []
    try:
        for n in sorted(os.listdir(ORDNER)):
            p = os.path.join(ORDNER, n)
            if n.startswith(".") or not os.path.isfile(p) or not n.endswith(".txt"):
                continue
            mt = int(os.path.getmtime(p))
            if erledigt.get(n) != mt:
                neu.append((n, p, mt))
    except FileNotFoundError:
        pass
    fehler = 0
    for n, p, mt in neu[-20:]:
        try:
            hochladen(k, f"{geraet}/{tag}/{n}", lesen(p), f"Diagnose: {n}")
            erledigt[n] = mt
            print("hochgeladen:", n)
        except urllib.error.HTTPError as e:
            if e.code == 422:          # gibt es schon (gleicher Name) → als erledigt merken
                erledigt[n] = mt
            else:
                fehler += 1
                print(n, "→ GitHub-Fehler", e.code)
                break
        except Exception as e:
            fehler += 1
            print(n, "→", e)
            break
    try:                                                   # haenger.log: nur wenn neu oder geändert
        mt = int(os.path.getmtime(HAENGER))
        if os.path.getsize(HAENGER) > 0 and erledigt.get("@haenger.log") != mt:
            hochladen(k, f"{geraet}/{tag}/haenger-{time.strftime('%H%M%S')}.txt", lesen(HAENGER)[-MAX_BYTES:],
                      "Hänger im Mischpult")
            erledigt["@haenger.log"] = mt
            neu.append(("@haenger.log", HAENGER, mt))
            print("hochgeladen: haenger.log")
    except FileNotFoundError:
        pass
    except Exception as e:
        fehler += 1
        print("haenger.log →", e)
    if "--jetzt" in sys.argv and os.path.exists(WACHE):
        try:
            hochladen(k, f"{geraet}/{tag}/wache-jetzt-{time.strftime('%H%M%S')}.txt", lesen(WACHE)[-MAX_BYTES:],
                      "Wache-Protokoll (auf Wunsch)")
            print("hochgeladen: Wache-Protokoll")
        except Exception as e:
            fehler += 1
            print("Wache-Protokoll →", e)
    if neu:
        try:
            with open(MERKER, "w", encoding="utf-8") as f:
                json.dump(erledigt, f)
        except OSError:
            pass
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
