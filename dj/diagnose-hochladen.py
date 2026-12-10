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
import hashlib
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
# Hänger-Bericht des Mischpults (zynsimple/waechter.py): hochgeladen werden nur die NEUEN Einträge seit dem letzten
# Upload, gebündelt höchstens einmal je HAENGER_BUENDEL_S (30 min), und nur echte Hänger – Einträge „… _shutdown“
# (Programmende beim Wechsel, alte Fassungen des Wächters meldeten das fälschlich) bleiben weg.
HAENGER = os.environ.get("ZS_DIAG_HAENGER", os.path.join(WURZEL, "zynsimple", "haenger.log"))
HAENGER_BUENDEL_S = float(os.environ.get("ZS_DIAG_HAENGER_BUENDEL_S", str(30 * 60)))
HAENGER_OFFEN_S = 120          # ein Eintrag ohne „→ vorbei …“ wird erst nach so vielen Sekunden mitgeschickt
KEIN_HAENGER = ("threading.py:", " _shutdown")
SPERRE = os.environ.get("ZS_DIAG_SPERRE", "/run/zynsimple-diagnose.lock")
AUFTRITT = os.environ.get("ZS_AUFTRITT", os.path.join(WURZEL, "auftritt-modus"))
API = os.environ.get("ZS_DIAG_API", "https://api.github.com")
MAX_BYTES = 900 * 1024
TEIL_BYTES = 700 * 1024                # „--alles“: so groß wird eine gebündelte Datei höchstens
JE_DATEI_BYTES = 400 * 1024            # so groß wird ein Stück einer großen Datei (sie wird auf mehrere Stücke verteilt)
# Bis 11.49 kam von einer großen Datei nur das Ende mit – und danach wurde sie auf dem Gerät geleert: so gingen am 8.12.2026
# 3½ Stunden Wache-Protokoll (11:29–15:02) verloren. Jetzt wird alles in Stücken geschickt; nur über JE_DATEI_MAX zählt
# das Ende, und eine solche Datei bleibt auf dem Gerät liegen.
JE_DATEI_MAX = int(os.environ.get("ZS_DIAG_JE_DATEI_MAX", str(8 * 1024 * 1024)))
# wo die Programme ihre Protokolle und Berichte ablegen (Ordner unter WURZEL → Name im Bericht)
QUELLEN = [("zynsimple", "ZynSimple"), ("tekkmaschine", "Tekk-Maschine"), ("bardhero", "Bard Hero"), ("bard-hero", "Bard Hero"),
           ("imres", "Barden Beats"), ("dj", "DJ-Pult")]


# „Probe mitschreiben“ (zyngemeinsam.probe): fertige Berichte probe-<Datum>.txt – sie bekommen im Repository einen
# eigenen Ordner <gerät>/probe/ (ein Bericht = eine Datei, direkt lesbar) und bleiben auf dem Gerät liegen (die
# Bibliothek hält selbst nur die letzten acht).
PROBE = os.environ.get("ZS_DIAG_PROBE", os.path.join(os.environ.get("ZG_DATEN", os.path.join(WURZEL, "zyngemeinsam")), "probe"))


def probe_berichte():
    """→ [(name, pfad, zeit)] der fertigen Probe-Berichte, älteste zuerst."""
    erg = []
    for p in sorted(glob.glob(os.path.join(glob.escape(PROBE), "probe-*.txt"))):
        try:
            if os.path.getsize(p) > 0:
                erg.append((os.path.basename(p), p, int(os.path.getmtime(p))))
        except OSError:
            pass
    return erg


def probe_senden(k, geraet, erledigt=None, alle=False):
    """Probe-Berichte nach <gerät>/probe/probe-<Datum>.txt. erledigt = Merkzettel (nur Neues); alle=True: jeden.
    → (gesendet, fehler). Liegt eine Datei schon dort (422), gilt sie als gesendet."""
    gesendet = fehler = 0
    for name, pfad, zeit in probe_berichte():
        if not alle and erledigt is not None and erledigt.get("@probe/" + name) == zeit:
            continue
        try:
            hochladen(k, f"{geraet}/probe/{name}", lesen(pfad), f"Probe-Bericht: {name}")
            gesendet += 1
        except urllib.error.HTTPError as e:
            if e.code != 422:
                fehler += 1
                print(name, "→ GitHub-Fehler", e.code)
                break
        except Exception as e:
            fehler += 1
            print(name, "→", e)
            break
        if erledigt is not None:
            erledigt["@probe/" + name] = zeit
    return gesendet, fehler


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


def haenger_eintraege(text):
    """haenger.log → [(Kopfzeile, Eintragstext)] – ein Eintrag beginnt mit „JJJJ-MM-TT hh:mm:ss HÄNGER …“."""
    out, kopf, zeilen = [], None, []
    for z in text.splitlines(keepends=True):
        if len(z) > 20 and z[:4].isdigit() and z[4] == "-" and " HÄNGER " in z[:60]:
            if kopf is not None:
                out.append((kopf, "".join(zeilen)))
            kopf, zeilen = z.rstrip("\n"), [z]
        elif kopf is not None:
            zeilen.append(z)
    if kopf is not None:
        out.append((kopf, "".join(zeilen)))
    return out


def haenger_echt(kopf):
    """False für Einträge, die nur das Programmende waren (Tk-Faden in threading._shutdown)."""
    return not all(k in kopf for k in KEIN_HAENGER)


def haenger_neu(text, erledigt, jetzt=None):
    """→ (Text zum Hochladen oder None, neuer Merker-Stand). Nur echte Einträge mit einer Kopfzeit nach der zuletzt
    gesendeten; höchstens einmal je HAENGER_BUENDEL_S. erledigt wird nicht verändert."""
    jetzt = time.time() if jetzt is None else jetzt
    zuletzt = erledigt.get("@haenger.zuletzt", "")
    try:
        zuletzt_t = float(erledigt.get("@haenger.zeit", 0))
    except (TypeError, ValueError):
        zuletzt_t = 0.0
    if jetzt - zuletzt_t < HAENGER_BUENDEL_S:
        return None, erledigt
    neu, hoechste = [], zuletzt
    for kopf, eintrag in haenger_eintraege(text):
        zeit = kopf[:19]
        if zeit <= zuletzt or not haenger_echt(kopf):
            continue
        fertig = "→ vorbei nach" in eintrag or "neu gestartet" in eintrag or "beendet sich" in eintrag
        if not fertig:
            try:
                alter = jetzt - time.mktime(time.strptime(zeit, "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                alter = HAENGER_OFFEN_S
            if alter < HAENGER_OFFEN_S:
                break                     # läuft noch: diesen und alle späteren beim nächsten Mal
        neu.append(eintrag)
        hoechste = max(hoechste, zeit)
    if not neu:
        return None, erledigt
    stand = dict(erledigt)
    stand["@haenger.zuletzt"] = hoechste
    stand["@haenger.zeit"] = int(jetzt)
    kopf = (f"{len(neu)} neue{'r' if len(neu) == 1 else ''} Hänger im Mischpult seit "
            f"{zuletzt or 'Beginn der Datei'} (gebündelt, höchstens alle {int(HAENGER_BUENDEL_S // 60)} min)\n\n")
    return kopf + "".join(neu), stand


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


def stuecke_teilen(roh, groesse):
    """Bytes → Liste von Stücken ≤ groesse, möglichst an Zeilenenden geteilt (nichts geht verloren)."""
    out, i = [], 0
    while i < len(roh):
        ende = min(len(roh), i + groesse)
        if ende < len(roh):
            nl = roh.rfind(b"\n", i, ende)
            if nl > i:
                ende = nl + 1
        out.append(roh[i:ende])
        i = ende
    return out or [b""]


def _alles(k):
    """Sämtliche gespeicherten Meldungen gebündelt hochladen. Gibt Fortschritt als „SCHRITT n/m Text“ aus."""
    dateien = sammeln()
    geraet = socket.gethostname() or "zynthian"
    n_probe, f_probe = probe_senden(k, geraet, alle=True)   # eigener Ordner <gerät>/probe/ – jeder Bericht eine Datei
    if n_probe:
        print(f"{n_probe} Probe-Bericht(e) gesendet nach {geraet}/probe/", flush=True)
    if not dateien:
        print("Fertig! " + (f"{n_probe} Probe-Bericht(e) gesendet – liegen in {k['repo']} unter {geraet}/probe/." if n_probe else
                            "Es liegt nichts Gespeichertes auf dem Gerät."))
        return 1 if f_probe else 0
    ziel = f"{geraet}/alles-{time.strftime('%Y-%m-%d_%H%M%S')}"
    teile, jetzt, inhalt, gelesen = [], [], [], []
    anzahl = 0
    groesse = 0
    schon = {}                                          # Prüfsumme → Name: gleicher Inhalt nur einmal
    for name, pfad, zeit, gr in dateien:
        try:
            roh = lesen(pfad)
        except OSError:
            continue
        anzahl += 1
        # 8.12.2026: Wache/wache.log.vorher und Diagnose/wache-bis-….txt sind dieselbe Datei (die Wache legt beim Neustart
        # eine Kopie in den Diagnose-Ordner) – je knapp 1 MB wurde doppelt geschickt. Gleicher Inhalt: nur ein Hinweis.
        pruef = hashlib.sha1(roh).hexdigest()
        if pruef in schon and len(roh) > 1024:
            kopf = (f"\n\n===== {name} · {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(zeit))} · {gr} Bytes · "
                    f"gleicher Inhalt wie {schon[pruef]} =====\n").encode()
            jetzt.append(kopf)
            groesse += len(kopf)
            inhalt.append(f"Teil {len(teile) + 1:02d} · {time.strftime('%Y-%m-%d %H:%M', time.localtime(zeit))} · {gr:>9} Bytes · "
                          f"{name} (gleicher Inhalt wie {schon[pruef]})")
            if len(roh) <= JE_DATEI_MAX:
                gelesen.append((pfad, zeit, gr))
            continue
        schon[pruef] = name
        if len(roh) > JE_DATEI_MAX:
            roh = b"[gekuerzt - nur das Ende, die Datei bleibt auf dem Geraet]\n" + roh[-JE_DATEI_MAX:]
        else:
            gelesen.append((pfad, zeit, gr))           # nur, was ganz gesendet wird, darf danach aufgeräumt werden
        stuecke = stuecke_teilen(roh, JE_DATEI_BYTES)
        for i, st in enumerate(stuecke):
            nr = f" · Stück {i + 1}/{len(stuecke)}" if len(stuecke) > 1 else ""
            kopf = (f"\n\n===== {name} · {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(zeit))} · {gr} Bytes{nr} =====\n"
                    ).encode()
            if jetzt and groesse + len(kopf) + len(st) > TEIL_BYTES:
                teile.append(b"".join(jetzt))
                jetzt, groesse = [], 0
            jetzt += [kopf, st]
            groesse += len(kopf) + len(st)
            inhalt.append(f"Teil {len(teile) + 1:02d} · {time.strftime('%Y-%m-%d %H:%M', time.localtime(zeit))} · {gr:>9} Bytes · {name}{nr}")
    if jetzt:
        teile.append(b"".join(jetzt))
    n = len(teile) + 1
    kopfzeile = (f"Alle gespeicherten Meldungen von {geraet} · gesendet {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                 f"{anzahl} Dateien in {len(teile)} Teilen (teil-01.txt …). Älteste zuerst.\n\n")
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
    print(f"Fertig! {anzahl} Dateien in {len(teile)} Teilen gesendet – liegen in {k['repo']} unter {ziel}/"
          + (f" (dazu {n_probe} Probe-Bericht(e) unter {geraet}/probe/)" if n_probe else "") + " · "
          f"auf dem Gerät aufgeräumt: {weg} gelöscht, {leer} Protokolle geleert ({frei // 1024} kB frei)")
    return 0


def main():
    if "--alles-zaehlen" in sys.argv:
        d = sammeln()
        pb = probe_berichte()
        print(json.dumps({"dateien": len(d) + len(pb), "bytes": sum(e[3] for e in d) + sum(os.path.getsize(e[1]) for e in pb)}))
        return 0
    k = konf()
    if not k:
        print("Diagnose-Upload ist nicht eingerichtet")
        return 2
    von_hand = "--alles" in sys.argv or "--jetzt" in sys.argv     # selbst angetippt: geht auch im Auftritts-Modus raus
    if os.path.exists(AUFTRITT) and "--test" not in sys.argv and not von_hand:   # sonst im Auftritts-Modus: liegen lassen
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
    try:                                                   # haenger.log: nur neue, echte Hänger, gebündelt
        if os.path.getsize(HAENGER) > 0:                   # (jede Minute prüfen ist billig; geschrieben wird nur beim Upload)
            text, stand = haenger_neu(lesen(HAENGER)[-MAX_BYTES:].decode("utf-8", "replace"), erledigt)
            if text:
                hochladen(k, f"{geraet}/{tag}/haenger-{time.strftime('%H%M%S')}.txt", text.encode("utf-8")[-MAX_BYTES:],
                          "Hänger im Mischpult")
                erledigt.update(stand)
                neu.append(("@haenger.log", HAENGER, 0))
                print("hochgeladen: haenger.log (nur neue Einträge)")
    except FileNotFoundError:
        pass
    except Exception as e:
        fehler += 1
        print("haenger.log →", e)
    try:                                                   # fertige Probe-Berichte: sobald Internet da ist, von selbst
        n_probe, f_probe = probe_senden(k, geraet, erledigt)
        if n_probe:
            neu.append(("@probe", PROBE, 0))
            print(f"hochgeladen: {n_probe} Probe-Bericht(e)")
        fehler += f_probe
    except Exception as e:
        fehler += 1
        print("Probe-Berichte →", e)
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
