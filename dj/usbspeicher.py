#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""USB-Speicher: ein Stick oder eine Festplatte als Speicher-Erweiterung des Zynthian.

Auf der SD-Karte bleibt nur die Software. Musik (mit Bandcamp-Käufen, Stems, „Stems erzeugen“), Aufnahmen und Sicherungen
liegen auf dem USB-Speicher. Dafür wird er unter ZIEL eingehängt und jeder Ordner aus ORDNER per „mount --bind“ an seine
gewohnte Stelle gelegt – alle Programme (Mixxx, Analyse, Stems, Bandcamp, Zentrale) sehen dieselben Pfade wie vorher.

  status()             alle USB-Laufwerke (auch leere und unlesbare) und der Stand des Speichers
  neu_suchen()         Laufwerke neu einlesen, Lesbares einhängen
  einrichten(pfad)     als Zynthian-Speicher einrichten (leere/unlesbare werden formatiert), Daten umziehen – im Hintergrund
  verbinden()          beim Start und alle paar Sekunden: einhängen, was auf der SD-Karte liegt nachziehen, Ordner einbinden
  fortsetzen()         abgebrochenen Umzug dort weitermachen, wo er stand (geschieht beim Einstecken/Start auch von selbst)
  trennen()            sicher abziehen
  zurueck_auf_sd()     Daten zurück auf die SD-Karte, Speicher abmelden (die Dateien auf dem USB-Speicher bleiben)
  wechsel(pfad)        ein anderes Laufwerk wird Hauptspeicher: alles vom bisherigen Speicher zieht dorthin um
                       (der alte Stick behält eine Kopie); bricht es ab, geht es beim nächsten Mal weiter
  wechsel_abbrechen()  unterbrochenen Wechsel verwerfen – alles bleibt auf dem bisherigen Speicher
  uebernehmen(pfad)    Inhalt eines Sticks auf den Hauptspeicher kopieren (früherer Zynthian-Speicher: alle Ordner,
                       sonst die Musik samt Covern) – auf dem Stick bleibt alles liegen
  formatieren(pfad)    ein Laufwerk (nicht den Hauptspeicher) leer im Zynthian-Format formatieren – nur auf ausdrücklichen
                       Wunsch (in der Zentrale zweimal tippen)

Laufwerke: USB-Sticks und -Festplatten, dazu SSDs an NVMe oder SATA – nie das Laufwerk, von dem der Zynthian startet.
Von selbst formatiert wird nur, was nichts enthält (kein Dateisystem, oder ein Dateisystem ohne Dateien) – nie etwas mit Daten.
Befehl:  usbspeicher.py start   (Dienst zynsimple-usbspeicher, vor Mixxx, Analyse und Stems)
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
KONF = os.environ.get("ZS_USB_KONF", os.path.join(MEIN, "zynsimple", "usbspeicher.json"))
ZIEL = os.environ.get("ZS_USB_ZIEL", "/mnt/zynthian-speicher")
ZIEL_NEU = os.environ.get("ZS_USB_ZIEL_NEU", ZIEL + "-neu")          # beim Wechsel: das neue Laufwerk, bis umgeschaltet ist
QUELLE = os.environ.get("ZS_USB_QUELLE", "/run/zynsimple-stick-quelle")  # beim Übernehmen: ein nicht eingehängter Stick
AUFTRITT = os.environ.get("ZS_AUFTRITT", os.path.join(MEIN, "auftritt-modus"))
TRAN = {"usb", "nvme", "sata", "ata"}                 # USB-Stick/-Platte, SSD an NVMe (Pi-5-HAT) oder SATA
SYSTEM_MP = {"/", "/boot", "/boot/firmware"}          # Laufwerk mit diesen Einhängepunkten = das System – nie anfassen
WURZEL = "Zynthian"                                  # Ordner auf dem USB-Speicher
MARKE = ".zynthian-speicher"                          # liegt im Wurzelordner des Laufwerks – Stick-Import überspringt es
HAND_PAUSE = os.environ.get("ZS_HAND_PAUSE", os.path.join(MEIN, "dj", ".hintergrund-pause"))
# Diese Ordner wandern auf den USB-Speicher (relativ zu MEIN)
ORDNER = [("dj/MUSIK gekauft", "♪ Musik, Bandcamp, Stems"), ("capture", "● Aufnahmen"), ("sicherungen", "⛁ Sicherungen"),
          ("tekkmaschine/aufnahmen", "Tekk-Maschine-Aufnahmen")]
LESBAR = {"vfat", "exfat", "ntfs", "ntfs3", "ext2", "ext3", "ext4", "btrfs", "f2fs"}
EIGEN = {"ext4", "ext3", "ext2", "btrfs", "f2fs"}     # Linux-Formate: Sonderzeichen in Dateinamen kein Problem, stromausfallfest
FORMAT_NAME = {"vfat": "FAT32", "exfat": "exFAT", "ntfs": "NTFS", "ntfs3": "NTFS", "ext4": "Zynthian (ext4)", "ext3": "ext3",
               "ext2": "ext2", "hfsplus": "Mac (HFS+)", "apfs": "Mac (APFS)", "btrfs": "btrfs", "f2fs": "f2fs"}
UNWICHTIG = {"System Volume Information", "$RECYCLE.BIN", ".Trashes", ".fseventsd", ".Spotlight-V100", "LOST.DIR",
             "lost+found", ".Trash-0", "Android", "DCIM", "autorun.inf", "IndexerVolumeGuid", "WPSettings.dat", MARKE}

_lock = threading.RLock()
_arbeit = {"laeuft": False, "text": "", "anteil": 0.0, "fehler": "", "fertig": ""}
_zustand = {"getrennt": None, "letzt": 0.0, "fortgesetzt": None}


def _lauf(befehl, timeout=60, eingabe=None):
    """(Rückgabewert, Ausgabe) – für Tests austauschbar."""
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, timeout=timeout, input=eingabe)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def groesse(b):
    if b >= 2 ** 40:
        return f"{b / 2 ** 40:.1f} TB".replace(".", ",")
    if b >= 2 ** 30:
        return f"{b / 2 ** 30:.1f} GB".replace(".", ",")
    return f"{b / 2 ** 20:.0f} MB"


# ------------------------------------------------------------------ Einstellung
def konf():
    try:
        with open(KONF, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _konf_speichern(d):
    os.makedirs(os.path.dirname(KONF), exist_ok=True)
    tmp = KONF + ".teil"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, KONF)


# ------------------------------------------------------------------ Laufwerke
def laufwerke():
    """Alle USB-Laufwerke: [{pfad, name, groesse, teile: [{pfad, format, uuid, name, groesse, eingehaengt}]}]"""
    rc, out = _lauf(["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,TRAN,FSTYPE,LABEL,UUID,SIZE,MOUNTPOINT,MODEL,VENDOR"], 5)
    try:
        baum = json.loads(out).get("blockdevices", []) if rc == 0 else []
    except ValueError:
        baum = []
    liste = []
    for d in baum:
        if d.get("tran") not in TRAN or d.get("type") != "disk":
            continue
        if any((k.get("mountpoint") or "") in SYSTEM_MP for k in [d] + (d.get("children") or [])):
            continue                                      # davon startet der Zynthian
        name = " ".join(x for x in ((d.get("vendor") or "").strip(), (d.get("model") or "").strip()) if x) or d.get("name")
        teile = []
        for k in (d.get("children") or ([d] if d.get("fstype") else [])):
            teile.append({"pfad": k.get("path"), "format": k.get("fstype") or "", "uuid": k.get("uuid") or "",
                          "name": k.get("label") or "", "groesse": int(k.get("size") or 0), "eingehaengt": k.get("mountpoint") or ""})
        liste.append({"pfad": d.get("path"), "name": name, "groesse": int(d.get("size") or 0), "teile": teile,
                      "art": "SSD" if d.get("tran") in ("nvme", "sata", "ata") else "USB"})
    return liste


def _ist_leer(ordner):
    """Nur Hersteller-Reste und Papierkorb-Ordner? Dann darf formatiert werden."""
    try:
        return all(e in UNWICHTIG or e.startswith("._") for e in os.listdir(ordner))
    except OSError:
        return False


def _bewerten(lw, uuid):
    """Was mit dem Laufwerk geht: rolle = speicher | leer | daten | unlesbar | mac."""
    teile = lw["teile"]
    if uuid and any(t["uuid"] == uuid for t in teile):
        return "speicher"
    lesbar = [t for t in teile if t["format"] in LESBAR]
    if not lesbar:
        if any(t["format"] in ("hfsplus", "apfs") for t in teile):
            return "mac"                                  # hat ein Format, nur nicht lesbar: kann Daten enthalten – nie formatieren
        return "unlesbar" if not teile or all(not t["format"] for t in teile) else "fremd"
    for t in lesbar:
        if not t["eingehaengt"] or not _ist_leer(t["eingehaengt"]):
            return "daten"
    return "leer"


def status():
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import stick
        stick.einhaengen_im_hintergrund()                 # Lesbares einhängen, damit „leer“ von „mit Daten“ zu unterscheiden ist
    except Exception:
        pass
    k = konf()
    uuid = k.get("uuid", "")
    neu_uuid = (k.get("neu") or {}).get("uuid", "") if k.get("umzug") == "wechsel" else ""
    lws = []
    for lw in laufwerke():
        rolle = _bewerten(lw, uuid)
        if neu_uuid and rolle != "speicher" and any(t["uuid"] == neu_uuid for t in lw["teile"]):
            rolle = "neu"
        teile = [dict(t, format_name=FORMAT_NAME.get(t["format"], t["format"] or "ohne Format")) for t in lw["teile"]]
        frueher = rolle == "daten" and _frueherer_speicher(lw)
        text = {"speicher": "Hauptspeicher",
                "neu": "wird der neue Hauptspeicher – der Umzug ist unterbrochen („Weitermachen“ oben)",
                "leer": "leer – kann Hauptspeicher werden (wird dafür formatiert, es ist nichts drauf)",
                "unlesbar": "ohne Format (fabrikneu) – kann Hauptspeicher werden (wird dafür formatiert)",
                "daten": ("früherer Zynthian-Speicher – sein Inhalt kann auf den Hauptspeicher übernommen werden" if frueher else
                          "enthält Dateien – Inhalt übernehmen, so als Hauptspeicher nutzen (Ordner „Zynthian“ darauf) "
                          "oder formatieren"),
                "mac": "Mac-Format – kann der Zynthian nicht lesen. Am Mac sichern oder hier formatieren (löscht alles darauf)",
                "fremd": "unbekanntes Format – kann nur formatiert werden (löscht alles darauf)"}[rolle]
        kann = []
        if rolle in ("leer", "unlesbar"):
            kann = ["wechsel"] if uuid else ["einrichten"]
        elif rolle == "daten":
            kann = (["wechsel_so"] if uuid else ["einrichten_so"]) + ["uebernehmen"]
        if rolle not in ("speicher", "neu"):
            kann.append("formatieren")
        lws.append(dict(lw, teile=teile, rolle=rolle, text=text, kann=kann, groesse_text=groesse(lw["groesse"]),
                        frueher=bool(frueher)))
    sp = None
    with _lock:
        arbeit_laeuft = _arbeit["laeuft"]
    if uuid:
        da = any(t["uuid"] == uuid for lw in lws for t in lw["teile"])
        eingehaengt = os.path.ismount(ZIEL)
        ordner = []
        for rel, name in ORDNER:
            ziel = os.path.join(MEIN, rel)
            ordner.append({"name": name, "pfad": rel, "eingebunden": _eingebunden(ziel)})
        try:
            du = shutil.disk_usage(ZIEL) if eingehaengt else None
        except OSError:
            du = None
        sp = {"umzug": k.get("umzug", ""), "name": k.get("name", ""), "neu_name": (k.get("neu") or {}).get("name", ""), "format": FORMAT_NAME.get(k.get("format", ""), k.get("format", "")), "da": da,
              "eingehaengt": eingehaengt, "getrennt": bool(_zustand["getrennt"]), "ordner": ordner,
              "frei": du.free if du else 0, "gesamt": du.total if du else 0,
              "text": (f"Umzug auf „{(k.get('neu') or {}).get('name') or 'das neue Laufwerk'}“ unterbrochen – bis dahin bleibt alles "
                       "hier. Beide eingesteckt: „Weitermachen“ setzt dort fort, wo er stand"
                       if k.get("umzug") == "wechsel" and not arbeit_laeuft else
                       ("Umzug auf den USB-Speicher unterbrochen" if k.get("umzug") == "hin" else "Umzug zurück auf die SD-Karte unterbrochen")
                       + (" – geht beim Einstecken von selbst weiter" if not da else " – „Weitermachen“ setzt dort fort, wo er stand")
                       if k.get("umzug") and not arbeit_laeuft else
                       "verbunden" if eingehaengt and all(o["eingebunden"] for o in ordner) else
                       "sicher getrennt – kann abgezogen werden" if _zustand["getrennt"] else
                       "nicht eingesteckt – neue Musik landet solange auf der SD-Karte und zieht beim Einstecken um" if not da else
                       "wird verbunden …")}
    with _lock:
        arbeit = dict(_arbeit)
    return {"laufwerke": lws, "speicher": sp, "arbeit": arbeit}


def neu_suchen():
    """Laufwerke neu einlesen (udev anstoßen), Lesbares einhängen, den Speicher verbinden."""
    _lauf(["udevadm", "trigger", "--subsystem-match=block", "--action=change"], 10)
    _lauf(["udevadm", "settle", "-t", "5"], 8)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import stick
        stick._versucht.clear()                           # auch Sticks, deren Einhängen schon zweimal schiefging, nochmal versuchen
        stick._eingehaengt["t"] = 0
        stick.einhaengen()
    except Exception:
        pass
    verbinden()
    n = len(laufwerke())
    return f"{n} USB-Laufwerk{'' if n == 1 else 'e'} gefunden" if n else \
        "Kein USB-Laufwerk gefunden – abziehen und neu einstecken (manchmal bemerkt der Pi das Einstecken nicht), sonst anderen Anschluss probieren"


# ------------------------------------------------------------------ einhängen, einbinden
def _eingebunden(pfad):
    return os.path.ismount(pfad)


def _uuid_da(uuid):
    for lw in laufwerke():
        for t in lw["teile"]:
            if t["uuid"] == uuid:
                return t
    return None


def _einhaengen(teil, fmt, wo=None):
    wo = wo or ZIEL
    if os.path.ismount(wo):
        return True
    os.makedirs(wo, exist_ok=True)
    opt = ["-o", "noatime"]
    typ = ["-t", "ntfs3"] if fmt in ("ntfs", "ntfs3") else []
    rc, _ = _lauf(["mount"] + typ + opt + [teil["pfad"], wo], 30)
    return rc == 0 and os.path.ismount(wo)


def _basis():
    return os.path.join(ZIEL, WURZEL)


def _nachziehen(quelle, ziel):
    """Was auf der SD-Karte liegt (z. B. Bandcamp-Download, während der Speicher fehlte), auf den USB-Speicher schieben.
    Gibt es eine Datei dort schon, bleibt die SD-Fassung mit „ (SD)“ im Namen erhalten."""
    n = 0
    for w, dirs, files in os.walk(quelle, topdown=False):
        rel = os.path.relpath(w, quelle)
        zw = os.path.normpath(os.path.join(ziel, rel))
        for f in files:
            os.makedirs(zw, exist_ok=True)
            q, z = os.path.join(w, f), os.path.join(zw, f)
            if os.path.exists(z):
                b, e = os.path.splitext(f)
                z = os.path.join(zw, f"{b} (SD){e}")
            try:
                shutil.move(q, z)
                n += 1
            except OSError:
                pass
        if w != quelle:
            try:
                os.rmdir(w)
            except OSError:
                pass
    return n


def _binden(rel):
    ziel = os.path.join(MEIN, rel)
    quelle = os.path.join(_basis(), rel)
    os.makedirs(quelle, exist_ok=True)
    os.makedirs(ziel, exist_ok=True)
    if _eingebunden(ziel):
        return True
    _nachziehen(ziel, quelle)
    rc, _ = _lauf(["mount", "--bind", quelle, ziel], 20)
    return rc == 0


def verbinden():
    """Einhängen und einbinden, falls eingerichtet und eingesteckt. Fehlt das Laufwerk: hängende Einbindungen lösen."""
    with _lock:
        if _arbeit["laeuft"]:
            return
        k = konf()
        uuid = k.get("uuid")
        if not uuid:
            return
        teil = _uuid_da(uuid)
        if teil is None:
            _zustand["getrennt"] = None                   # abgezogen: beim nächsten Einstecken wieder verbinden
            _zustand["fortgesetzt"] = None
            if os.path.ismount(ZIEL) or any(_eingebunden(os.path.join(MEIN, r)) for r, _ in ORDNER):
                _loesen(faul=True)
            return
        if k.get("umzug") == "wechsel":                  # unterbrochener Wechsel: der alte Speicher arbeitet weiter wie bisher;
            neu = (k.get("neu") or {}).get("uuid", "")   # stecken beide, geht der Umzug einmal je Einstecken/Start von selbst weiter
            if _zustand.get("fortgesetzt") != uuid and neu and _uuid_da(neu) and not _zustand["getrennt"]:
                _zustand["fortgesetzt"] = uuid
                threading.Thread(target=lambda: _still(fortsetzen), daemon=True).start()
                return
        elif k.get("umzug"):                             # abgebrochener Umzug: einmal je Einstecken/Start von selbst weitermachen
            if _zustand.get("fortgesetzt") != uuid:
                threading.Thread(target=lambda: _still(fortsetzen), daemon=True).start()
            return
        if _zustand["getrennt"]:
            return
        if not _einhaengen(teil, k.get("format", "")):
            return
        for rel, _ in ORDNER:
            if rel in k.get("ordner", [r for r, _ in ORDNER]):
                _binden(rel)


def _still(f):
    try:
        f()
    except Exception as e:
        print("USB-Speicher:", e, flush=True)


def _loesen(faul=False):
    for rel, _ in reversed(ORDNER):
        z = os.path.join(MEIN, rel)
        if _eingebunden(z):
            _lauf(["umount"] + (["-l"] if faul else []) + [z], 20)
    if os.path.ismount(ZIEL):
        _lauf(["sync"], 60)
        rc, _ = _lauf(["umount"] + (["-l"] if faul else []) + [ZIEL], 30)
        if rc != 0 and not faul:
            _lauf(["umount", "-l", ZIEL], 30)


# ------------------------------------------------------------------ verdeckte Reste auf der SD-Karte
# Liegen unter einer Einbindung („mount --bind“) noch Dateien auf der SD-Karte, sieht sie kein Programm – sie belegen
# aber Platz. Das passiert, wenn etwas genau zwischen Umzug und Einbinden geschrieben hat oder ein Umzug abbrach.
# Um hinzuschauen, wird das Dateisystem der SD-Karte ohne die Einbindungen ein zweites Mal sichtbar gemacht.
BLICK = os.environ.get("ZS_USB_BLICK", "/run/zynsimple-sd-blick")


def _sd_wurzel():
    rc, out = _lauf(["findmnt", "-n", "-o", "TARGET", "--target", MEIN], 10)
    t = out.strip().splitlines()[0] if rc == 0 and out.strip() else "/"
    # MEIN selbst kann eine Einbindung sein (dann ist die Wurzel das, worauf MEIN liegt) – nie den USB-Speicher nehmen
    return "/" if t.startswith(ZIEL) else t


def _blick_auf():
    """Hängt die SD-Partition (ohne darunterliegende Einbindungen) unter BLICK ein. Rückgabe: Pfad von MEIN dort."""
    wurzel = _sd_wurzel()
    if not os.path.ismount(BLICK):
        os.makedirs(BLICK, exist_ok=True)
        rc, _ = _lauf(["mount", "--bind", "-o", "ro", wurzel, BLICK], 20) if wurzel else (1, "")
        if rc != 0:
            rc, _ = _lauf(["mount", "--bind", wurzel, BLICK], 20)
            if rc != 0:
                return None
    return os.path.join(BLICK, os.path.relpath(MEIN, wurzel))


def _blick_zu():
    if os.path.ismount(BLICK):
        _lauf(["umount", BLICK], 20)


def verdeckt():
    """Was liegt auf der SD-Karte unter den eingebundenen Ordnern? [{pfad, name, bytes, dateien}] – nur wenn verbunden."""
    k = konf()
    if not k.get("uuid") or k.get("umzug"):
        return []
    eingebunden = [(rel, name) for rel, name in ORDNER if _eingebunden(os.path.join(MEIN, rel))]
    if not eingebunden:
        return []
    aus = []
    with _lock:
        basis = _blick_auf()
        if basis is None:
            return []
        try:
            for rel, name in eingebunden:
                b, n = 0, 0
                for w, _, files in os.walk(os.path.join(basis, rel)):
                    for f in files:
                        try:
                            b += os.lstat(os.path.join(w, f)).st_size
                            n += 1
                        except OSError:
                            pass
                if n:
                    aus.append({"pfad": rel, "name": name, "bytes": b, "dateien": n})
        finally:
            _blick_zu()
    return aus


def verdeckt_nachziehen():
    """Verdeckte Reste auf den USB-Speicher schieben (gibt es die Datei dort schon gleich groß, wird nur gelöscht).
    Rückgabe: freigewordene Bytes auf der SD-Karte."""
    vorher = shutil.disk_usage(MEIN).free
    with _lock:
        if _arbeit["laeuft"]:
            raise RuntimeError("Erst warten, bis der Umzug fertig ist")
        basis = None
        try:
            _lauf(["umount", BLICK], 20)
            wurzel = _sd_wurzel()
            os.makedirs(BLICK, exist_ok=True)
            rc, _ = _lauf(["mount", "--bind", wurzel, BLICK], 20)      # diesmal beschreibbar: es wird verschoben
            if rc != 0:
                raise RuntimeError("Die SD-Karte ließ sich nicht ein zweites Mal einhängen")
            basis = os.path.join(BLICK, os.path.relpath(MEIN, wurzel))
            for rel, _ in ORDNER:
                q, z = os.path.join(basis, rel), os.path.join(_basis(), rel)
                if not (os.path.isdir(q) and _eingebunden(os.path.join(MEIN, rel)) and os.path.isdir(z)):
                    continue
                for w, _, files in os.walk(q):
                    for f in files:
                        qf = os.path.join(w, f)
                        zf = os.path.join(z, os.path.relpath(qf, q))
                        try:
                            if os.path.exists(zf) and os.path.getsize(zf) == os.path.getsize(qf):
                                os.remove(qf)                      # liegt schon vollständig auf dem USB-Speicher
                        except OSError:
                            pass
                _nachziehen(q, z)                                   # der Rest zieht um (Doppeltes mit „ (SD)“)
        finally:
            _blick_zu()
    _lauf(["sync"], 60)
    return max(0, shutil.disk_usage(MEIN).free - vorher)


def trennen():
    with _lock:
        if _arbeit["laeuft"]:
            raise RuntimeError("Erst warten, bis der Umzug fertig ist")
        _loesen()
        _zustand["getrennt"] = True
    return "✓ Sicher getrennt – der USB-Speicher kann jetzt abgezogen werden. Neu einstecken verbindet ihn wieder."


def wieder_verbinden():
    _zustand["getrennt"] = None
    verbinden()
    return "Verbunden" if os.path.ismount(ZIEL) else "Nicht gefunden – steckt er?"


VOLL_PRUEFEN_S = 60.0


def _lage():
    """Billiger Fingerabdruck (nur /sys und ein stat): welche Blockgeräte gibt es, ist der Speicher eingehängt?"""
    try:
        geraete = tuple(sorted(os.listdir(os.environ.get("ZS_SYS_BLOCK", "/sys/block"))))
    except OSError:
        geraete = ()
    return geraete, os.path.ismount(ZIEL), _arbeit.get("laeuft"), _zustand.get("getrennt")


def waechter_starten(abstand=5.0):
    """Hintergrund (in der Zentrale): eingesteckt → verbinden, abgezogen → lösen."""
    def lauf():
        vorher, zuletzt, nachlauf = None, 0.0, 0
        while True:
            # Nur wenn sich etwas tut (Laufwerk gesteckt/gezogen, Einhängung weg) oder einmal je Minute richtig nachsehen –
            # verbinden() startet jedes Mal lsblk (eigener Prozess); vorher alle 5 s, auch wenn sich nie etwas ändert.
            jetzt = time.monotonic()
            sig = _lage()
            if sig != vorher:
                nachlauf = 4                              # gesteckt: die Partition erscheint oft erst Sekunden später
            if nachlauf > 0 or jetzt - zuletzt >= VOLL_PRUEFEN_S:
                nachlauf = max(0, nachlauf - 1)
                try:
                    verbinden()
                except Exception as e:
                    print("USB-Speicher:", e, flush=True)
                vorher, zuletzt = _lage(), jetzt
            time.sleep(abstand)
    t = threading.Thread(target=lauf, name="usbspeicher", daemon=True)
    t.start()
    return t


# ------------------------------------------------------------------ einrichten, umziehen
def _arbeit_setzen(**k):
    with _lock:
        _arbeit.update(k)


def _bytes(pfad):
    n = 0
    for w, _, fs in os.walk(pfad):
        for f in fs:
            try:
                n += os.lstat(os.path.join(w, f)).st_size
            except OSError:
                pass
    return n


def _formatieren(lw):
    """Ganzes Laufwerk: eine Partition, ext4, Name ZYNTHIAN. Gibt das neue Teil zurück."""
    for t in lw["teile"]:
        if t["eingehaengt"]:
            _lauf(["umount", t["eingehaengt"]], 30)
    _lauf(["wipefs", "-a", lw["pfad"]], 60)
    rc, out = _lauf(["sfdisk", "--wipe", "always", lw["pfad"]], 60, eingabe="label: gpt\n,,L\n")
    if rc != 0:
        raise RuntimeError("Partition anlegen ging nicht: " + out.strip()[-200:])
    _lauf(["partprobe", lw["pfad"]], 20)
    _lauf(["udevadm", "settle", "-t", "10"], 15)
    teil = None
    for _ in range(20):
        neu = next((x for x in laufwerke() if x["pfad"] == lw["pfad"]), None)
        if neu and neu["teile"] and neu["teile"][0]["pfad"] != lw["pfad"]:
            teil = neu["teile"][0]["pfad"]
            break
        time.sleep(0.5)
    if not teil:
        teil = lw["pfad"] + ("p1" if lw["pfad"][-1].isdigit() else "1")
    for t in [x for x in laufwerke() if x["pfad"] == lw["pfad"]][:1]:
        for tt in t["teile"]:
            if tt["eingehaengt"]:                        # devmon hat sie schon wieder eingehängt
                _lauf(["umount", tt["eingehaengt"]], 30)
    rc, out = _lauf(["mkfs.ext4", "-F", "-L", "ZYNTHIAN", "-m", "0", "-E", "lazy_itable_init=1,lazy_journal_init=1", teil], 900)
    if rc != 0:
        raise RuntimeError("Formatieren ging nicht: " + out.strip()[-200:])
    _lauf(["udevadm", "settle", "-t", "10"], 15)
    for _ in range(20):
        neu = next((x for x in laufwerke() if x["pfad"] == lw["pfad"]), None)
        t = next((x for x in (neu or {}).get("teile", []) if x["pfad"] == teil and x["uuid"]), None)
        if t:
            if t["eingehaengt"]:
                _lauf(["umount", t["eingehaengt"]], 30)
            return dict(t, eingehaengt="")
        time.sleep(0.5)
    raise RuntimeError("Nach dem Formatieren nicht wiedergefunden – abziehen, neu einstecken und nochmal")


def _datei_kopieren(q, z, block=4 << 20):
    """Eine Datei kopieren – über „<name>.teil“. Liegt von einem abgebrochenen Lauf schon ein Teil da, geht es
    an dessen Ende weiter statt von vorn (wichtig bei großen Stem-Dateien)."""
    teil = z + ".teil"
    groesse_q = os.path.getsize(q)
    try:
        da = os.path.getsize(teil)
    except OSError:
        da = 0
    if da > groesse_q:
        da = 0
    with open(q, "rb") as fq, open(teil, "r+b" if da else "wb") as fz:
        if da:
            # die letzten paar KB nochmal schreiben: was beim Abbruch nur halb auf dem Laufwerk ankam, wird überschrieben
            da = max(0, da - (64 << 10))
            fq.seek(da)
            fz.seek(da)
            fz.truncate()
        while True:
            b = fq.read(block)
            if not b:
                break
            fz.write(b)
        fz.flush()
        os.fsync(fz.fileno())
    shutil.copystat(q, teil)
    os.replace(teil, z)


def _offen_bytes(quelle, ziel):
    """Wie viel von quelle noch nicht (vollständig) in ziel liegt."""
    n = 0
    for w, _, fs in os.walk(quelle):
        zw = os.path.join(ziel, os.path.relpath(w, quelle))
        for f in fs:
            q, z = os.path.join(w, f), os.path.join(zw, f)
            try:
                g = os.lstat(q).st_size
                if not (os.path.exists(z) and os.path.getsize(z) == g):
                    n += g
            except OSError:
                pass
    return n


def _kopieren(quelle, ziel, gesamt, schon, text):
    """Ordner rekursiv kopieren (Fortschritt über Bytes). Rückgabe: kopierte Bytes. Fehler → RuntimeError."""
    n = 0
    letzt = 0.0
    for w, dirs, files in os.walk(quelle):
        zw = os.path.join(ziel, os.path.relpath(w, quelle))
        os.makedirs(zw, exist_ok=True)
        for f in files:
            q, z = os.path.join(w, f), os.path.join(zw, f)
            if os.path.islink(q):
                continue
            try:
                if not (os.path.exists(z) and os.path.getsize(z) == os.path.getsize(q)):
                    _datei_kopieren(q, z)
                n += os.path.getsize(q)
            except OSError as e:
                raise RuntimeError(f"„{f}“ ließ sich nicht kopieren ({e.strerror or e}). Auf der SD-Karte ist nichts verändert.")
            jetzt = time.monotonic()
            if jetzt - letzt > 0.5:
                letzt = jetzt
                _arbeit_setzen(anteil=min(0.99, (schon + n) / max(1, gesamt)), text=f"{text}: {groesse(schon + n)} von {groesse(gesamt)}")
    return n


def _leeren(ordner):
    for e in os.listdir(ordner):
        p = os.path.join(ordner, e)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p, ignore_errors=True)
        else:
            try:
                os.remove(p)
            except OSError:
                pass


def _pause_an():
    """Analyse und Stems ruhen lassen, solange umgezogen wird. True = wir haben sie angehalten."""
    if os.path.exists(HAND_PAUSE):
        return False
    try:
        os.makedirs(os.path.dirname(HAND_PAUSE), exist_ok=True)
        with open(HAND_PAUSE, "w") as f:
            f.write(str(int(time.time() + 6 * 3600)))
        return True
    except OSError:
        return False


def _pause_aus(war):
    if war:
        try:
            os.remove(HAND_PAUSE)
        except OSError:
            pass


def einrichten(pfad, warten=False):
    """pfad = Laufwerk (/dev/sda) oder Teil (/dev/sda1). Leere/unlesbare werden formatiert, mit Daten wird ein Ordner benutzt."""
    with _lock:
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft schon")
        k = konf()
        if k.get("umzug"):
            return fortsetzen()
        if k.get("uuid"):
            raise RuntimeError("Es ist schon ein USB-Speicher eingerichtet – erst „Zurück auf die SD-Karte“")
        lw = next((x for x in laufwerke() if x["pfad"] == pfad or any(t["pfad"] == pfad for t in x["teile"])), None)
        if lw is None:
            raise RuntimeError("Laufwerk nicht (mehr) da – steckt es noch?")
        rolle = _bewerten(lw, "")
        if rolle not in ("leer", "unlesbar", "daten"):
            raise RuntimeError("Dieses Laufwerk wird nicht angefasst (Format unbekannt oder Mac)")
        _arbeit.update(laeuft=True, text="Wird vorbereitet …", anteil=0.0, fehler="", fertig="")
    t = threading.Thread(target=_einrichten_lauf, args=(lw, rolle), name="usbspeicher-einrichten", daemon=True)
    t.start()
    if warten:
        t.join()
    return "Wird eingerichtet – der Fortschritt steht in der Karte"


def _einrichten_lauf(lw, rolle, weiter=None):
    pause = _pause_an()
    try:
        if weiter is not None:                            # abgebrochener Umzug: nicht nochmal formatieren
            teil, fmt = weiter
        elif rolle in ("leer", "unlesbar"):
            _arbeit_setzen(text="Wird formatiert (Zynthian-Format) …", anteil=0.02)
            teil = _formatieren(lw)
            fmt = "ext4"
        else:
            teil = next(t for t in lw["teile"] if t["format"] in LESBAR)
            fmt = teil["format"]
            if teil["eingehaengt"] and teil["eingehaengt"] != ZIEL:
                _lauf(["umount", teil["eingehaengt"]], 30)
                teil = dict(teil, eingehaengt="")
        if not _einhaengen(teil, fmt):
            raise RuntimeError("Ließ sich nicht einhängen – abziehen, neu einstecken und nochmal")
        try:
            with open(os.path.join(ZIEL, MARKE), "w", encoding="utf-8") as f:
                f.write("Speicher-Erweiterung des Zynthian. Die Daten liegen im Ordner „Zynthian“.\n")
        except OSError:
            pass
        gesamt = sum(_bytes(os.path.join(MEIN, r)) for r, _ in ORDNER if os.path.isdir(os.path.join(MEIN, r)))
        rest = sum(_offen_bytes(os.path.join(MEIN, r), os.path.join(_basis(), r)) for r, _ in ORDNER if os.path.isdir(os.path.join(MEIN, r)))
        frei = shutil.disk_usage(ZIEL).free
        if rest > frei * 0.98:
            _lauf(["umount", ZIEL], 30)
            raise RuntimeError(f"Zu wenig Platz: {groesse(rest)} müssten noch umziehen, frei sind {groesse(frei)}")
        # ab hier merken: bricht etwas ab (Strom weg, Stick gezogen), geht es beim nächsten Mal hier weiter
        _konf_speichern({"uuid": teil["uuid"], "name": teil.get("name") or lw["name"], "format": fmt,
                         "ordner": [r for r, _ in ORDNER], "umzug": "hin"})
        schon = 0
        for rel, name in ORDNER:
            q = os.path.join(MEIN, rel)
            if not os.path.isdir(q):
                continue
            schon += _kopieren(q, os.path.join(_basis(), rel), gesamt, schon, f"Zieht um – {name}")
        _arbeit_setzen(text="Auf der SD-Karte aufräumen …", anteil=0.99)
        for rel, _ in ORDNER:
            q = os.path.join(MEIN, rel)
            if os.path.isdir(q):
                _kopieren(q, os.path.join(_basis(), rel), 1, 0, "Letzte Dateien")   # was während des Umzugs dazukam
                _leeren(q)
        _konf_speichern({"uuid": teil["uuid"], "name": teil.get("name") or lw["name"], "format": fmt,
                         "ordner": [r for r, _ in ORDNER], "seit": time.strftime("%Y-%m-%d %H:%M")})
        for rel, _ in ORDNER:
            _binden(rel)
        _arbeit_setzen(laeuft=False, anteil=1.0, text="",
                       fertig=f"✓ USB-Speicher eingerichtet: {groesse(gesamt)} sind umgezogen, auf der SD-Karte ist jetzt Platz. "
                              "Neue Musik, Stems, Aufnahmen und Sicherungen landen ab jetzt dort.")
    except Exception as e:
        _arbeit_setzen(laeuft=False, fehler=str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {e}", text="")
    finally:
        _pause_aus(pause)


def zurueck_auf_sd(warten=False):
    """Alles zurück auf die SD-Karte (wenn der Platz reicht) und den Speicher abmelden. Auf dem USB-Speicher bleibt alles liegen."""
    with _lock:
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft schon")
        k = konf()
        if not k.get("uuid"):
            raise RuntimeError("Es ist kein USB-Speicher eingerichtet")
        if k.get("umzug") == "hin":
            raise RuntimeError("Der Umzug auf den USB-Speicher ist noch nicht fertig – erst „Weitermachen“")
        if k.get("umzug") == "wechsel":
            raise RuntimeError("Ein Umzug auf ein anderes Laufwerk ist unterbrochen – erst „Weitermachen“ oder „Umzug abbrechen“")
        teil = _uuid_da(k["uuid"])
        if teil is None or not _einhaengen(teil, k.get("format", "")):
            raise RuntimeError("Der USB-Speicher muss dafür eingesteckt sein")
        _konf_speichern(dict(k, umzug="zurueck"))
        _arbeit.update(laeuft=True, text="Wird vorbereitet …", anteil=0.0, fehler="", fertig="")
    t = threading.Thread(target=_zurueck_lauf, name="usbspeicher-zurueck", daemon=True)
    t.start()
    if warten:
        t.join()
    return "Zieht zurück auf die SD-Karte – der Fortschritt steht in der Karte"


def _zurueck_lauf():
    pause = _pause_an()
    try:
        for rel, _ in reversed(ORDNER):                   # erst lösen, dann liegen die SD-Ordner wieder frei
            z = os.path.join(MEIN, rel)
            if _eingebunden(z):
                _lauf(["umount", z], 30)
        gesamt = sum(_bytes(os.path.join(_basis(), r)) for r, _ in ORDNER if os.path.isdir(os.path.join(_basis(), r)))
        rest = sum(_offen_bytes(os.path.join(_basis(), r), os.path.join(MEIN, r)) for r, _ in ORDNER if os.path.isdir(os.path.join(_basis(), r)))
        frei = shutil.disk_usage(MEIN if os.path.isdir(MEIN) else "/").free
        if rest > frei - 2 * 2 ** 30:
            k = konf()
            k.pop("umzug", None)
            _konf_speichern(k)                            # bleibt auf dem USB-Speicher – wieder wie vorher einbinden
            for rel, _ in ORDNER:
                _binden(rel)
            raise RuntimeError(f"Zu wenig Platz auf der SD-Karte: {groesse(rest)} bräuchte es noch, frei sind {groesse(frei)}"
                               " (2 GB bleiben fürs System frei). Erst Platz schaffen.")
        schon = 0
        for rel, name in ORDNER:
            q = os.path.join(_basis(), rel)
            if os.path.isdir(q):
                schon += _kopieren(q, os.path.join(MEIN, rel), gesamt, schon, f"Zurück auf die SD-Karte – {name}")
        try:
            os.remove(KONF)
        except OSError:
            pass
        _lauf(["sync"], 120)
        _lauf(["umount", ZIEL], 30)
        _arbeit_setzen(laeuft=False, anteil=1.0, text="",
                       fertig=f"✓ {groesse(gesamt)} sind zurück auf der SD-Karte. Der USB-Speicher ist abgemeldet und kann ab – "
                              "die Dateien darauf bleiben als Kopie.")
    except Exception as e:
        _arbeit_setzen(laeuft=False, fehler=str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {e}", text="")
    finally:
        _pause_aus(pause)


def fortsetzen(warten=False):
    """Einen abgebrochenen Umzug dort fortsetzen, wo er stand (fertig kopierte Dateien werden übersprungen,
    eine halb kopierte Datei wird an ihrem Ende weitergeschrieben)."""
    with _lock:
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft schon")
        k = konf()
        if not k.get("umzug"):
            raise RuntimeError("Es gibt nichts fortzusetzen")
        teil = _uuid_da(k.get("uuid", ""))
        if teil is None:
            raise RuntimeError("Der USB-Speicher steckt nicht – einstecken, dann geht es von selbst weiter")
        _arbeit.update(laeuft=True, text="Geht weiter, wo es aufgehört hat …", anteil=0.0, fehler="", fertig="")
        _zustand["fortgesetzt"] = k["uuid"]
    if k["umzug"] == "wechsel":
        neu = k.get("neu") or {}
        teil_neu = _uuid_da(neu.get("uuid", ""))
        if teil_neu is None:
            _arbeit_setzen(laeuft=False, text="", fehler=f"Das neue Laufwerk „{neu.get('name') or '?'}“ steckt nicht – einstecken, "
                                                          "dann geht es von selbst weiter")
            return "Das neue Laufwerk steckt nicht"
        _zustand["getrennt"] = None
        if not _einhaengen(teil, k.get("format", "")):
            _arbeit_setzen(laeuft=False, fehler="Der bisherige Speicher ließ sich nicht einhängen – abziehen, neu einstecken", text="")
            return "Ließ sich nicht einhängen"
        lw = {"name": neu.get("name", ""), "teile": [teil_neu]}
        t = threading.Thread(target=_wechsel_lauf, args=(lw, "weiter", (teil_neu, neu.get("format", ""))),
                             name="usbspeicher-wechsel", daemon=True)
    elif k["umzug"] == "zurueck":
        if not _einhaengen(teil, k.get("format", "")):
            _arbeit_setzen(laeuft=False, fehler="Ließ sich nicht einhängen – abziehen, neu einstecken", text="")
            return "Ließ sich nicht einhängen"
        t = threading.Thread(target=_zurueck_lauf, name="usbspeicher-zurueck", daemon=True)
    else:
        lw = {"name": k.get("name", ""), "teile": [teil]}
        t = threading.Thread(target=_einrichten_lauf, args=(lw, "weiter", (teil, k.get("format", ""))),
                             name="usbspeicher-einrichten", daemon=True)
    t.start()
    if warten:
        t.join()
    return "Geht weiter, wo es aufgehört hat – der Fortschritt steht in der Karte"


# ------------------------------------------------------------------ Hauptspeicher wechseln, Stick übernehmen, formatieren
BILD = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".cue", ".m3u", ".m3u8", ".pls", ".nfo", ".txt", ".lrc"}
MUSIK_REL = ORDNER[0][0]                                   # „dj/MUSIK gekauft“


def _auftritt_pruefen():
    if os.path.exists(AUFTRITT):
        raise RuntimeError("Der Auftritts-Modus ist an – große Umzüge erst danach (im Mischpult unter ⇄ Apps ausschalten)")


def _lw_von(pfad):
    return next((x for x in laufwerke() if x["pfad"] == pfad or any(t["pfad"] == pfad for t in x["teile"])), None)


def _frueherer_speicher(lw):
    """Liegt auf dem Laufwerk ein Ordner „Zynthian“ oder die Marke? Dann war es (oder ist es woanders) ein Zynthian-Speicher."""
    for t in lw["teile"]:
        mp = t.get("eingehaengt")
        if mp and (os.path.isdir(os.path.join(mp, WURZEL)) or os.path.exists(os.path.join(mp, MARKE))):
            return True
    return False


def _aushaengen(wo, faul_erlaubt=True):
    """Aushängen; ist es belegt (z. B. Mixxx hat einen Titel offen), wird es „faul“ gelöst – der Titel spielt zu Ende."""
    if not os.path.ismount(wo):
        return True
    rc, _ = _lauf(["umount", wo], 30)
    if rc != 0 and faul_erlaubt:
        rc, _ = _lauf(["umount", "-l", wo], 30)
    return rc == 0


def wechsel(pfad, warten=False):
    """Ein anderes Laufwerk wird Hauptspeicher. Ohne bisherigen Speicher ist das dasselbe wie einrichten()."""
    with _lock:
        _auftritt_pruefen()
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft schon")
        k = konf()
        if not k.get("uuid"):
            return einrichten(pfad, warten)
        if k.get("umzug"):
            return fortsetzen(warten)
        lw = _lw_von(pfad)
        if lw is None:
            raise RuntimeError("Laufwerk nicht (mehr) da – steckt es noch?")
        rolle = _bewerten(lw, k["uuid"])
        if rolle == "speicher":
            raise RuntimeError("Das ist schon der Hauptspeicher")
        if rolle not in ("leer", "unlesbar", "daten"):
            raise RuntimeError("Dieses Laufwerk kann der Zynthian nicht lesen – erst formatieren")
        if _uuid_da(k["uuid"]) is None:
            raise RuntimeError(f"Der bisherige Speicher „{k.get('name') or 'USB'}“ muss dafür eingesteckt sein – von dort wird umgezogen")
        _zustand["getrennt"] = None
    verbinden()
    with _lock:
        if not os.path.ismount(ZIEL):
            raise RuntimeError("Der bisherige Speicher ließ sich nicht einhängen – abziehen, neu einstecken und nochmal")
        _arbeit.update(laeuft=True, text="Wird vorbereitet …", anteil=0.0, fehler="", fertig="")
        _zustand["fortgesetzt"] = k["uuid"]                   # nicht von selbst neu anfangen, falls es gleich schiefgeht
    t = threading.Thread(target=_wechsel_lauf, args=(lw, rolle), name="usbspeicher-wechsel", daemon=True)
    t.start()
    if warten:
        t.join()
    return "Zieht auf das neue Laufwerk um – der Fortschritt steht in der Karte"


def _wechsel_lauf(lw, rolle, weiter=None):
    pause = _pause_an()
    k = konf()
    alt_name = k.get("name") or "bisheriger Speicher"
    umgeschaltet = False
    try:
        if weiter is not None:
            teil, fmt = weiter
            if teil.get("eingehaengt") and teil["eingehaengt"] not in (ZIEL_NEU, ZIEL):
                _lauf(["umount", teil["eingehaengt"]], 30)
        elif rolle in ("leer", "unlesbar"):
            _arbeit_setzen(text="Neues Laufwerk wird formatiert (Zynthian-Format) …", anteil=0.01)
            teil = _formatieren(lw)
            fmt = "ext4"
        else:
            teil = next(t for t in lw["teile"] if t["format"] in LESBAR)
            fmt = teil["format"]
            if teil["eingehaengt"] and teil["eingehaengt"] != ZIEL_NEU:
                _lauf(["umount", teil["eingehaengt"]], 30)
                teil = dict(teil, eingehaengt="")
        if not _einhaengen(teil, fmt, ZIEL_NEU):
            raise RuntimeError("Das neue Laufwerk ließ sich nicht einhängen – abziehen, neu einstecken und nochmal")
        try:
            with open(os.path.join(ZIEL_NEU, MARKE), "w", encoding="utf-8") as f:
                f.write("Speicher-Erweiterung des Zynthian. Die Daten liegen im Ordner „Zynthian“.\n")
        except OSError:
            pass
        alt, neu = _basis(), os.path.join(ZIEL_NEU, WURZEL)
        rels = [(r, n) for r, n in ORDNER if os.path.isdir(os.path.join(alt, r))]
        gesamt = sum(_bytes(os.path.join(alt, r)) for r, _ in rels)
        rest = sum(_offen_bytes(os.path.join(alt, r), os.path.join(neu, r)) for r, _ in rels)
        frei = shutil.disk_usage(ZIEL_NEU).free
        if rest > frei * 0.98:
            raise RuntimeError(f"Zu wenig Platz auf dem neuen Laufwerk: {groesse(rest)} müssten noch umziehen, frei sind {groesse(frei)}")
        neu_info = {"uuid": teil["uuid"], "name": teil.get("name") or lw.get("name") or "Laufwerk", "format": fmt}
        # ab hier merken: bricht etwas ab, arbeitet der alte Speicher weiter und der Umzug geht beim nächsten Mal hier weiter
        _konf_speichern(dict(k, umzug="wechsel", neu=neu_info))
        schon = 0
        for r, n in rels:
            schon += _kopieren(os.path.join(alt, r), os.path.join(neu, r), gesamt, schon, f"Zieht um – {n}")
        # Umschalten: Einbindungen lösen, was inzwischen dazukam nachkopieren, alten Speicher abmelden, neuen einbinden
        _arbeit_setzen(text="Schaltet auf das neue Laufwerk um …", anteil=0.99)
        umgeschaltet = True
        for r, _ in reversed(ORDNER):
            _aushaengen(os.path.join(MEIN, r))
        for r, _ in ORDNER:
            if os.path.isdir(os.path.join(alt, r)):
                _kopieren(os.path.join(alt, r), os.path.join(neu, r), 1, 0, "Letzte Dateien")
        try:
            os.remove(os.path.join(ZIEL, MARKE))              # der alte Stick ist ab jetzt ein normaler Stick (mit Kopie)
        except OSError:
            pass
        _lauf(["sync"], 120)
        _aushaengen(ZIEL)
        _aushaengen(ZIEL_NEU, faul_erlaubt=False)
        _konf_speichern({"uuid": neu_info["uuid"], "name": neu_info["name"], "format": fmt,
                         "ordner": k.get("ordner", [r for r, _ in ORDNER]), "seit": time.strftime("%Y-%m-%d %H:%M"),
                         "vorher": alt_name})
        _zustand.update(getrennt=None, fortgesetzt=None)
        if not _einhaengen(teil, fmt):
            raise RuntimeError("Umgezogen, aber das neue Laufwerk ließ sich nicht einhängen – abziehen und neu einstecken")
        for r, _ in ORDNER:
            _binden(r)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import stick
            stick._versucht.clear()                        # den alten Stick als normalen Stick wieder einhängen
        except Exception:
            pass
        _arbeit_setzen(laeuft=False, anteil=1.0, text="",
                       fertig=f"✓ Umgezogen: {groesse(gesamt)} liegen jetzt auf „{neu_info['name']}“ – das ist ab jetzt der Hauptspeicher. "
                              f"Auf „{alt_name}“ bleibt alles als Kopie: abziehen, oder hier formatieren, wenn er frei werden soll.")
    except Exception as e:
        _arbeit_setzen(laeuft=False, fehler=str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {e}", text="")
        if not umgeschaltet:
            _aushaengen(ZIEL_NEU)                          # der alte Speicher war nie gelöst – er arbeitet einfach weiter
        elif konf().get("umzug") == "wechsel":             # mitten im Umschalten: zurück zum alten Speicher, als wäre nichts gewesen
            _aushaengen(ZIEL_NEU)
            _zustand["fortgesetzt"] = konf().get("uuid")   # nicht sofort von selbst nochmal – „Weitermachen“ ist da
            verbinden()
    finally:
        _pause_aus(pause)


def wechsel_abbrechen():
    """Unterbrochenen Wechsel verwerfen: alles bleibt (wie es war) auf dem bisherigen Speicher."""
    with _lock:
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft gerade – erst warten")
        k = konf()
        if k.get("umzug") != "wechsel":
            raise RuntimeError("Es gibt keinen unterbrochenen Umzug")
        k.pop("umzug", None)
        k.pop("neu", None)
        _konf_speichern(k)
        _aushaengen(ZIEL_NEU)
        _zustand["fortgesetzt"] = None
    verbinden()
    return "Umzug abgebrochen – alles bleibt auf „" + (k.get("name") or "dem bisherigen Speicher") + "“. Kopiertes auf dem neuen Laufwerk bleibt liegen."


def formatieren(pfad, warten=False):
    """Ein Laufwerk leer im Zynthian-Format formatieren (löscht alles darauf). Nie den Hauptspeicher."""
    with _lock:
        _auftritt_pruefen()
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft schon")
        k = konf()
        lw = _lw_von(pfad)
        if lw is None:
            raise RuntimeError("Laufwerk nicht (mehr) da – steckt es noch?")
        geschuetzt = {k.get("uuid"), (k.get("neu") or {}).get("uuid")} - {"", None}
        if any(t["uuid"] in geschuetzt for t in lw["teile"]):
            raise RuntimeError("Das ist der Hauptspeicher (oder wird es gerade) – der wird nicht formatiert")
        _arbeit.update(laeuft=True, text=f"„{lw['name']}“ wird formatiert …", anteil=0.05, fehler="", fertig="")

    def lauf():
        try:
            _formatieren(lw)
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import stick
                stick._versucht.clear()
                stick._eingehaengt["t"] = 0
            except Exception:
                pass
            _arbeit_setzen(laeuft=False, anteil=1.0, text="",
                           fertig=f"✓ „{lw['name']}“ ist formatiert (Zynthian-Format, leer, {groesse(lw['groesse'])}) – "
                                  "es kann jetzt Hauptspeicher werden.")
        except Exception as e:
            _arbeit_setzen(laeuft=False, fehler=str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {e}", text="")
    t = threading.Thread(target=lauf, name="usbspeicher-formatieren", daemon=True)
    t.start()
    if warten:
        t.join()
    return "Wird formatiert – der Fortschritt steht in der Karte"


def _uebernahme_plan(mp):
    """[(quelle, ziel)] für alles, was vom Stick auf den Zynthian soll, und die Zahl der übersprungenen Dateien."""
    plan, andere = [], 0
    basis = os.path.join(mp, WURZEL)
    if os.path.isdir(basis):                               # früherer Zynthian-Speicher: alle Ordner an ihre Stelle
        for r, _ in ORDNER:
            q = os.path.join(basis, r)
            for w, dirs, files in os.walk(q):
                dirs[:] = [d for d in dirs if d not in UNWICHTIG]
                for f in files:
                    if f.endswith(".teil") or f.startswith("._"):
                        continue
                    qf = os.path.join(w, f)
                    plan.append((qf, os.path.join(MEIN, r, os.path.relpath(qf, q))))
    musik = os.path.join(MEIN, MUSIK_REL)
    for w, dirs, files in os.walk(mp):
        rel_w = os.path.relpath(w, mp)
        if rel_w == ".":
            dirs[:] = [d for d in dirs if d != WURZEL]
        dirs[:] = sorted(d for d in dirs if d not in UNWICHTIG and not d.startswith(".") and d not in ("RECYCLER", "_Diagnose"))
        hat_musik = any(_ist_audio(f) for f in files)
        for f in sorted(files):
            if f in UNWICHTIG or f.startswith("."):
                continue
            ext = os.path.splitext(f)[1].lower()
            if not (_ist_audio(f) or (hat_musik and ext in BILD)):
                andere += 1
                continue
            teile = [] if rel_w == "." else rel_w.split(os.sep)
            if "MUSIK gekauft" in teile:                   # ein „MUSIK gekauft“ auf dem Stick landet in „MUSIK gekauft“
                teile = teile[teile.index("MUSIK gekauft") + 1:]
            plan.append((os.path.join(w, f), os.path.join(musik, *teile, f)))
    return plan, andere


def _ist_audio(name):
    n = name.lower()
    return not n.startswith("._") and (n.endswith(".stem.mp4") or os.path.splitext(n)[1] in {
        ".mp3", ".flac", ".wav", ".aif", ".aiff", ".m4a", ".mp4", ".aac", ".ogg", ".oga", ".opus", ".wma", ".alac", ".wv"})


def uebernehmen(pfad, warten=False):
    """Inhalt eines Sticks auf den Hauptspeicher (oder, ohne Hauptspeicher, auf die SD-Karte) kopieren. Der Stick bleibt unverändert."""
    with _lock:
        _auftritt_pruefen()
        if _arbeit["laeuft"]:
            raise RuntimeError("Läuft schon")
        k = konf()
        lw = _lw_von(pfad)
        if lw is None:
            raise RuntimeError("Laufwerk nicht (mehr) da – steckt es noch?")
        geschuetzt = {k.get("uuid"), (k.get("neu") or {}).get("uuid")} - {"", None}
        if any(t["uuid"] in geschuetzt for t in lw["teile"]):
            raise RuntimeError("Das ist der Hauptspeicher selbst")
        if not any(t["format"] in LESBAR for t in lw["teile"]):
            raise RuntimeError("Dieses Laufwerk kann der Zynthian nicht lesen")
        _arbeit.update(laeuft=True, text=f"Schaut nach, was auf „{lw['name']}“ liegt …", anteil=0.0, fehler="", fertig="")
    t = threading.Thread(target=_uebernehmen_lauf, args=(lw,), name="usbspeicher-uebernehmen", daemon=True)
    t.start()
    if warten:
        t.join()
    return "Wird übernommen – der Fortschritt steht in der Karte"


def _uebernehmen_lauf(lw):
    pause = _pause_an()
    selbst = []
    try:
        plan, andere = [], 0
        for t in lw["teile"]:
            if t["format"] not in LESBAR:
                continue
            mp = t["eingehaengt"]
            if not mp:                                     # z. B. eine SSD, die niemand eingehängt hat: kurz selbst einhängen
                wo = os.path.join(QUELLE, os.path.basename(t["pfad"]))
                if not _einhaengen(t, t["format"], wo):
                    continue
                selbst.append(wo)
                mp = wo
            p, a = _uebernahme_plan(mp)
            plan += p
            andere += a
        if not plan:
            raise RuntimeError(f"Auf „{lw['name']}“ liegt nichts, was der Zynthian braucht (keine Musik, kein Zynthian-Ordner)"
                               + (f" – {andere} andere Dateien bleiben dort" if andere else ""))
        # gleicher Name, anderer Inhalt: beide behalten, die vom Stick mit „ (Stick)“
        offen, schon_da = [], 0
        for q, z in plan:
            try:
                g = os.path.getsize(q)
            except OSError:
                continue
            if os.path.exists(z):
                try:
                    if os.path.getsize(z) == g:
                        schon_da += 1
                        continue
                except OSError:
                    pass
                b, e = os.path.splitext(z)
                z = f"{b} (Stick){e}"
                if os.path.exists(z) and os.path.getsize(z) == g:
                    schon_da += 1
                    continue
            offen.append((q, z, g))
        if not offen:
            _arbeit_setzen(laeuft=False, anteil=1.0, text="",
                           fertig=f"✓ Alles von „{lw['name']}“ liegt schon auf dem Zynthian ({schon_da} Dateien)"
                                  + (f" – {andere} andere Dateien (keine Musik) bleiben dort" if andere else "") + ".")
            return
        gesamt = sum(g for _, _, g in offen)
        ziel_wurzel = os.path.join(MEIN, MUSIK_REL)
        os.makedirs(ziel_wurzel, exist_ok=True)
        frei = shutil.disk_usage(ziel_wurzel).free
        if gesamt > frei - 2 ** 30:
            raise RuntimeError(f"Zu wenig Platz: {groesse(gesamt)} bräuchte es, frei sind {groesse(frei)} (1 GB bleibt frei)")
        n, letzt = 0, 0.0
        for i, (q, z, g) in enumerate(offen):
            os.makedirs(os.path.dirname(z), exist_ok=True)
            try:
                _datei_kopieren(q, z)
            except OSError as e:
                raise RuntimeError(f"„{os.path.basename(q)}“ ließ sich nicht kopieren ({e.strerror or e}). "
                                   f"{i} Dateien sind schon drüben – nochmal tippen macht dort weiter.")
            n += g
            jetzt = time.monotonic()
            if jetzt - letzt > 0.5:
                letzt = jetzt
                _arbeit_setzen(anteil=min(0.99, n / max(1, gesamt)), text=f"Übernimmt von „{lw['name']}“: {groesse(n)} von {groesse(gesamt)}")
        _lauf(["sync"], 120)
        _arbeit_setzen(laeuft=False, anteil=1.0, text="",
                       fertig=f"✓ {len(offen)} Dateien ({groesse(gesamt)}) von „{lw['name']}“ übernommen"
                              + (f", {schon_da} lagen schon da" if schon_da else "")
                              + (f", {andere} andere Dateien (keine Musik) bleiben dort" if andere else "")
                              + ". Auf dem Stick ist nichts gelöscht – er kann ab, oder hier formatiert werden.")
    except Exception as e:
        _arbeit_setzen(laeuft=False, fehler=str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {e}", text="")
    finally:
        for wo in selbst:
            _aushaengen(wo, faul_erlaubt=True)
        _pause_aus(pause)


def arbeit_quittieren():
    with _lock:
        if not _arbeit["laeuft"]:
            _arbeit.update(fehler="", fertig="")


def ist_speicher(pfad):
    """Für den Stick-Import: Ist dieser Einhängepunkt der Zynthian-Speicher? (Dann nicht als Stick zeigen.)"""
    try:
        return os.path.realpath(pfad) == os.path.realpath(ZIEL) or os.path.exists(os.path.join(pfad, MARKE))
    except OSError:
        return False


def main(argv):
    was = argv[1] if len(argv) > 1 else "status"
    if was == "start":                                    # beim Hochfahren: bis 10 s auf das Laufwerk warten
        if konf().get("uuid"):
            for _ in range(20):
                if _uuid_da(konf()["uuid"]):
                    break
                time.sleep(0.5)
            verbinden()
        return 0
    if was == "trennen":
        print(trennen())
        return 0
    print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
