#!/usr/bin/env python3
"""Prüft den USB-Speicher gegen nachgestellte Laufwerke (kein echtes lsblk/mount/mkfs nötig): einrichten (leer → formatieren,
mit Daten → Ordner benutzen, Mac → nie anfassen), Umzug, Nachziehen nach dem Abziehen, sicher trennen, zurück auf die SD-Karte."""
import json
import os
import sys
import tempfile
import threading

TMP = tempfile.mkdtemp(prefix="usbspeicher-")
os.environ.update(ZS_MEIN=os.path.join(TMP, "mein"), ZS_USB_ZIEL=os.path.join(TMP, "ziel"), ZS_USB_ZIEL_NEU=os.path.join(TMP, "ziel-neu"),
                  ZS_USB_QUELLE=os.path.join(TMP, "quelle"), ZS_AUFTRITT=os.path.join(TMP, "auftritt-modus"),
                  ZS_HAND_PAUSE=os.path.join(TMP, "mein", "dj", ".hintergrund-pause"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dj"))
import usbspeicher as U  # noqa: E402
import stick  # noqa: E402

fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


MEIN, ZIEL, ZIEL_NEU = U.MEIN, U.ZIEL, U.ZIEL_NEU
SYMLINK_ZIELE = {os.path.realpath(ZIEL): ZIEL, os.path.realpath(ZIEL_NEU): ZIEL_NEU}
# ---- nachgestellte Welt: Laufwerke, Einhängepunkte, Einbindungen ----
welt = {"disks": [], "eingehaengt": set(), "aufrufe": []}
geraet_inhalt = {}                     # Teil-Pfad → Ordner, der „auf dem Laufwerk“ liegt
echt_ismount = os.path.ismount


def ismount(p):
    return os.path.realpath(p) in welt["eingehaengt"] or os.path.abspath(p) in welt["eingehaengt"] or echt_ismount(p)


os.path.ismount = ismount


def lsblk():
    out = []
    for d in welt["disks"]:
        kinder = [{"name": os.path.basename(t["pfad"]), "path": t["pfad"], "type": "part", "fstype": t["format"] or None,
                   "label": t.get("name"), "uuid": t.get("uuid"), "size": t["groesse"], "mountpoint": t.get("mp")}
                  for t in d["teile"]]
        out.append({"name": os.path.basename(d["pfad"]), "path": d["pfad"], "type": "disk", "tran": d.get("tran", "usb"), "size": d["groesse"],
                    "vendor": d.get("vendor", "SanDisk"), "model": d.get("model", "Ultra"), "fstype": None, "children": kinder or None})
    out.append({"name": "mmcblk0", "path": "/dev/mmcblk0", "type": "disk", "tran": None, "size": 32 << 30})
    if welt.get("system_ssd"):                     # startet der Zynthian von einer SSD, darf die nie auftauchen
        out.append({"name": "nvme9n1", "path": "/dev/nvme9n1", "type": "disk", "tran": "nvme", "size": 256 << 30,
                    "children": [{"name": "nvme9n1p2", "path": "/dev/nvme9n1p2", "type": "part", "fstype": "ext4", "mountpoint": "/",
                                  "uuid": "system", "size": 250 << 30}]})
    return json.dumps({"blockdevices": out})


def teil_von(pfad):
    for d in welt["disks"]:
        for t in d["teile"]:
            if t["pfad"] == pfad:
                return t
    return None


def lauf(befehl, timeout=60, eingabe=None):
    welt["aufrufe"].append(list(befehl))
    b = befehl
    if b[0] == "lsblk":
        return 0, lsblk()
    if b[0] == "mount" and b[1] == "--bind":
        welt["eingehaengt"].add(os.path.realpath(b[3]))
        return 0, ""
    if b[0] == "mount":
        dev, mp = b[-2], b[-1]
        t = teil_von(dev)
        if t is None:
            return 32, "kein Gerät"
        welt["eingehaengt"].add(os.path.realpath(mp))
        welt["eingehaengt"].add(os.path.abspath(mp))
        t["mp"] = mp
        # Inhalt des „Laufwerks“ sichtbar machen: ZIEL (oder ZIEL_NEU, QUELLE/…) zeigt auf den Ordner des Teils
        ziel_ = SYMLINK_ZIELE.get(os.path.realpath(mp)) or (mp if mp.startswith(U.QUELLE) else None)
        if ziel_:
            if os.path.islink(ziel_):
                os.remove(ziel_)
            elif os.path.isdir(ziel_):
                os.rmdir(ziel_)
            os.symlink(geraet_inhalt[dev], ziel_)
            welt["eingehaengt"].add(os.path.realpath(ziel_))
        return 0, ""
    if b[0] == "umount":
        mp = os.path.realpath(b[-1]) if not os.path.islink(b[-1]) else os.path.realpath(ZIEL)
        if os.path.islink(b[-1]):
            welt["eingehaengt"].discard(os.path.realpath(b[-1]))
            welt["eingehaengt"].discard(os.path.abspath(b[-1]))
            os.remove(b[-1])
            os.makedirs(b[-1], exist_ok=True)
            for d in welt["disks"]:
                for t in d["teile"]:
                    if t.get("mp") and os.path.abspath(t["mp"]) == os.path.abspath(b[-1]):
                        t["mp"] = None
            return 0, ""
        welt["eingehaengt"].discard(mp)
        for d in welt["disks"]:
            for t in d["teile"]:
                if t.get("mp") and os.path.realpath(t["mp"]) == mp:
                    t["mp"] = None
        return 0, ""
    if b[0] == "sfdisk":
        d = next(x for x in welt["disks"] if x["pfad"] == b[-1])
        d["teile"] = [{"pfad": d["pfad"] + "1", "format": "", "groesse": d["groesse"]}]
        return 0, ""
    if b[0] == "mkfs.ext4":
        t = teil_von(b[-1])
        welt["mkfs"] = welt.get("mkfs", 0) + 1
        t.update(format="ext4", uuid=f"neu-uuid-{welt['mkfs']}", name="ZYNTHIAN")
        geraet_inhalt[t["pfad"]] = tempfile.mkdtemp(prefix="geraet-", dir=TMP)
        return 0, ""
    return 0, ""


U._lauf = lauf
U.time.sleep = lambda s: None


def datei(pfad, inhalt="x" * 100):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w") as f:
        f.write(inhalt)


musik = os.path.join(MEIN, "dj", "MUSIK gekauft")
datei(os.path.join(musik, "Künstler", "Album", "01 Titel.flac"), "a" * 5000)
datei(os.path.join(musik, "Stems", "Titel [Stems].stem.mp4"), "s" * 3000)
datei(os.path.join(MEIN, "capture", "auftritt.wav"), "w" * 2000)
datei(os.path.join(MEIN, "zynsimple", "zynsimple.json"), "{}")

# ---- 1) nichts eingesteckt
st = U.status()
pruef("ohne Laufwerk: keine Laufwerke, kein Speicher", st["laufwerke"] == [] and st["speicher"] is None)
pruef("Neu suchen meldet: kein Laufwerk", "Kein USB-Laufwerk" in U.neu_suchen())

# ---- 2) ein Mac-Stick und ein Stick mit Daten werden nie formatiert
mac = {"pfad": "/dev/sdb", "groesse": 64 << 30, "teile": [{"pfad": "/dev/sdb1", "format": "hfsplus", "groesse": 64 << 30, "uuid": "mac"}]}
voll_ord = tempfile.mkdtemp(prefix="vollstick-", dir=TMP)
datei(os.path.join(voll_ord, "Urlaub.jpg"))
voll = {"pfad": "/dev/sdc", "groesse": 16 << 30, "teile": [{"pfad": "/dev/sdc1", "format": "exfat", "groesse": 16 << 30, "uuid": "voll", "mp": voll_ord}]}
welt["disks"] = [mac, voll]
st = U.status()
r = {lw["pfad"]: lw for lw in st["laufwerke"]}
pruef("Mac-Stick: nur ausdrücklich formatieren", r["/dev/sdb"]["rolle"] == "mac" and r["/dev/sdb"]["kann"] == ["formatieren"])
pruef("Stick mit Daten: „so nutzen“, übernehmen, ausdrücklich formatieren",
      r["/dev/sdc"]["rolle"] == "daten" and r["/dev/sdc"]["kann"] == ["einrichten_so", "uebernehmen", "formatieren"])
try:
    U.einrichten("/dev/sdb", warten=True)
    pruef("Mac-Stick einrichten wird abgelehnt", False)
except RuntimeError:
    pruef("Mac-Stick einrichten wird abgelehnt", True)

# ---- 3) frischer Stick ohne Format: formatieren, umziehen, einbinden
neu = {"pfad": "/dev/sda", "groesse": 32 << 30, "teile": []}
welt["disks"] = [neu]
st = U.status()
pruef("frischer Stick ohne Format wird angezeigt", st["laufwerke"] and st["laufwerke"][0]["rolle"] == "unlesbar"
      and st["laufwerke"][0]["kann"] == ["einrichten", "formatieren"])
U.einrichten("/dev/sda", warten=True)
st = U.status()
pruef("Einrichten ohne Fehler: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"] and st["arbeit"]["fertig"])
befehle = [a[0] for a in welt["aufrufe"]]
pruef("formatiert mit wipefs, sfdisk und mkfs.ext4", {"wipefs", "sfdisk", "mkfs.ext4"} <= set(befehle))
basis = os.path.join(geraet_inhalt["/dev/sda1"], "Zynthian")
pruef("Musik und Stems liegen auf dem USB-Speicher",
      os.path.getsize(os.path.join(basis, "dj", "MUSIK gekauft", "Künstler", "Album", "01 Titel.flac")) == 5000
      and os.path.isfile(os.path.join(basis, "dj", "MUSIK gekauft", "Stems", "Titel [Stems].stem.mp4")))
pruef("Aufnahmen liegen auf dem USB-Speicher", os.path.isfile(os.path.join(basis, "capture", "auftritt.wav")))
pruef("SD-Karte ist leer geräumt, die Ordner bleiben", os.path.isdir(musik) and os.listdir(musik) == [])
pruef("Einstellungen bleiben auf der SD-Karte", os.path.isfile(os.path.join(MEIN, "zynsimple", "zynsimple.json")))
pruef("Marke liegt auf dem Laufwerk", os.path.isfile(os.path.join(geraet_inhalt["/dev/sda1"], U.MARKE)))
pruef("Ordner sind eingebunden", all(os.path.realpath(os.path.join(MEIN, r)) in welt["eingehaengt"] for r, _ in U.ORDNER))
pruef("Speicher gemerkt (UUID)", U.konf().get("uuid") == "neu-uuid-1" and U.konf().get("format") == "ext4")
pruef("Analyse-Pause wieder aufgehoben", not os.path.exists(U.HAND_PAUSE))
sp = st["speicher"]
pruef("Status: verbunden, alle Ordner ✓", sp["text"] == "verbunden" and all(o["eingebunden"] for o in sp["ordner"]))
pruef("Speicher erscheint nicht als Import-Stick", all(s_["pfad"] != ZIEL for s_ in stick.sticks()))
try:
    U.einrichten("/dev/sdc", warten=True)
    pruef("zweiter Speicher wird abgelehnt", False)
except RuntimeError:
    pruef("zweiter Speicher wird abgelehnt", True)

# ---- 4) abgezogen: Einbindungen lösen; Download landet auf der SD-Karte; eingesteckt: zieht nach
welt["disks"] = []
U.verbinden()
pruef("abgezogen: Einbindungen gelöst", not any(os.path.realpath(os.path.join(MEIN, r)) in welt["eingehaengt"] for r, _ in U.ORDNER))
pruef("abgezogen: Status sagt es", "nicht eingesteckt" in U.status()["speicher"]["text"])
datei(os.path.join(musik, "Neu", "Bandcamp-Kauf.flac"), "n" * 700)
datei(os.path.join(musik, "Künstler", "Album", "01 Titel.flac"), "doppelt")
welt["disks"] = [neu]
U.verbinden()
pruef("eingesteckt: Bandcamp-Kauf zieht nach", os.path.isfile(os.path.join(basis, "dj", "MUSIK gekauft", "Neu", "Bandcamp-Kauf.flac")))
pruef("gleicher Name: SD-Fassung bleibt mit „(SD)“", os.path.isfile(os.path.join(basis, "dj", "MUSIK gekauft", "Künstler", "Album", "01 Titel (SD).flac"))
      and os.path.getsize(os.path.join(basis, "dj", "MUSIK gekauft", "Künstler", "Album", "01 Titel.flac")) == 5000)
pruef("eingesteckt: wieder eingebunden", all(os.path.realpath(os.path.join(MEIN, r)) in welt["eingehaengt"] for r, _ in U.ORDNER))

# ---- 5) sicher trennen: bleibt getrennt, bis neu eingesteckt
pruef("Sicher abziehen", "abgezogen" in U.trennen())
U.verbinden()
pruef("getrennt bleibt getrennt", not ismount(ZIEL) and U.status()["speicher"]["getrennt"])
pruef("Wieder verbinden", U.wieder_verbinden() == "Verbunden")

# ---- 6) zurück auf die SD-Karte
U.zurueck_auf_sd(warten=True)
st = U.status()
pruef("zurück ohne Fehler: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"])
pruef("Musik wieder auf der SD-Karte", os.path.getsize(os.path.join(musik, "Künstler", "Album", "01 Titel.flac")) == 5000
      and os.path.isfile(os.path.join(MEIN, "capture", "auftritt.wav")))
pruef("Speicher abgemeldet, Kopie bleibt auf dem Laufwerk", st["speicher"] is None
      and os.path.isfile(os.path.join(basis, "capture", "auftritt.wav")))

# ---- 7) Stick mit Daten als Speicher nutzen: Ordner „Zynthian“, nichts gelöscht
geraet_inhalt["/dev/sdc1"] = voll_ord
welt["disks"] = [voll]
U.arbeit_quittieren()
U.einrichten("/dev/sdc", warten=True)
st = U.status()
pruef("Stick mit Daten eingerichtet: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"] and U.konf().get("format") == "exfat")
pruef("seine Dateien bleiben", os.path.isfile(os.path.join(voll_ord, "Urlaub.jpg")))
pruef("Musik im Ordner Zynthian", os.path.isfile(os.path.join(voll_ord, "Zynthian", "dj", "MUSIK gekauft", "Künstler", "Album", "01 Titel.flac")))
pruef("nicht formatiert", sum(1 for a in welt["aufrufe"] if a[0] == "mkfs.ext4") == 1)


# ---- 8) Abbruch mitten im Kopieren: beim nächsten Mal geht es dort weiter
echt_kopieren = U._datei_kopieren
gezaehlt = []


def bricht_ab_nach(n):
    def f(q, z, block=4 << 20):
        if len(gezaehlt) >= n:
            raise OSError(5, "Eingabe-/Ausgabefehler (Stick gezogen?)")
        gezaehlt.append(q)
        return echt_kopieren(q, z, block)
    return f


U.arbeit_quittieren()
U._datei_kopieren = bricht_ab_nach(1)
U.zurueck_auf_sd(warten=True)
st = U.status()
pruef("Abbruch beim Zurückkopieren wird gemeldet", bool(st["arbeit"]["fehler"]))
pruef("Umzug bleibt als unterbrochen gemerkt", U.konf().get("umzug") == "zurueck" and "unterbrochen" in st["speicher"]["text"])
gezaehlt.clear()
U._datei_kopieren = bricht_ab_nach(99)
U.arbeit_quittieren()
U.fortsetzen(warten=True)
st = U.status()
pruef("Weitermachen schließt das Zurückkopieren ab: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"] and st["speicher"] is None)
pruef("Weitermachen kopiert nur, was noch fehlte (4 von 5)", len(gezaehlt) == 4)

# Umzug auf den Stick: Abbruch nach der ersten Datei, eine große Datei war halb kopiert
U.arbeit_quittieren()
gross = os.path.join(musik, "Stems", "Gross [Stems].stem.mp4")
datei(gross, "".join(chr(65 + i % 26) for i in range(300000)))
gezaehlt.clear()
U._datei_kopieren = bricht_ab_nach(0)                     # die große Datei ist die einzige neue: gleich die erste bricht ab
for b_ in list(welt["eingehaengt"]):
    welt["eingehaengt"].discard(b_)
if os.path.islink(ZIEL):
    os.remove(ZIEL)
    os.makedirs(ZIEL, exist_ok=True)
for t_ in voll["teile"]:
    t_["mp"] = voll_ord
U.einrichten("/dev/sdc", warten=True)
st = U.status()
pruef("Abbruch beim Umzug wird gemeldet, SD-Karte unverändert", bool(st["arbeit"]["fehler"]) and os.path.isfile(gross)
      and os.path.isfile(os.path.join(MEIN, "capture", "auftritt.wav")))
pruef("Umzug bleibt als unterbrochen gemerkt (hin)", U.konf().get("umzug") == "hin")
ziel_gross = os.path.join(voll_ord, "Zynthian", "dj", "MUSIK gekauft", "Stems", "Gross [Stems].stem.mp4")
with open(gross, "rb") as f_:
    halb = f_.read(150000)
with open(ziel_gross + ".teil", "wb") as f_:
    f_.write(halb[:149000] + b"MUELL" * 200)            # halb kopiert, das Ende kaputt (Abbruch mitten im Schreiben)
pruef("ohne Einbindung, solange der Umzug nicht fertig ist", not any(os.path.realpath(os.path.join(MEIN, r)) in welt["eingehaengt"]
                                                                     for r, _ in U.ORDNER))
gezaehlt.clear()
U._datei_kopieren = bricht_ab_nach(99)
U.arbeit_quittieren()
U._zustand["fortgesetzt"] = None
U.verbinden()                                              # wie beim Einstecken: setzt von selbst fort
# Auf den Zustand warten (fertig oder Fehler), nicht auf eine feste kurze Zeit: der Umzug läuft in einem eigenen Faden,
# der auf einem langsamen Rechner auch mal länger braucht. time.sleep ist oben stillgelegt – darum Event().wait.
_frist = U.time.monotonic() + 120
while U.time.monotonic() < _frist:
    _a = U.status()["arbeit"]
    if not _a["laeuft"] and (_a["fertig"] or _a["fehler"]):
        break
    threading.Event().wait(0.05)
st = U.status()
pruef("Einstecken setzt den Umzug von selbst fort: " + (st["arbeit"]["fehler"] or "–"), st["arbeit"]["fertig"] and not U.konf().get("umzug"))
pruef("halb kopierte große Datei ist danach vollständig und richtig",
      open(ziel_gross, "rb").read() == "".join(chr(65 + i % 26) for i in range(300000)).encode())
pruef("fertig kopierte Dateien wurden nicht nochmal kopiert", len(gezaehlt) == 1)

# ---- 9) neue SSD wird Hauptspeicher: alles vom bisherigen Stick (sdc) zieht um
U.arbeit_quittieren()
welt["system_ssd"] = True
ssd = {"pfad": "/dev/nvme0n1", "groesse": 1000 << 30, "teile": [], "tran": "nvme", "vendor": "", "model": "Samsung 990"}
welt["disks"] = [voll, ssd]
st = U.status()
r = {lw["pfad"]: lw for lw in st["laufwerke"]}
pruef("Laufwerk, von dem das System startet, taucht nie auf", "/dev/nvme9n1" not in r)
pruef("neue SSD (NVMe) wird erkannt", "/dev/nvme0n1" in r and r["/dev/nvme0n1"]["art"] == "SSD")
pruef("mit Hauptspeicher: neue SSD kann Hauptspeicher werden", r["/dev/nvme0n1"]["kann"] == ["wechsel", "formatieren"])
pruef("der Hauptspeicher selbst hat keine Knöpfe", r["/dev/sdc"]["rolle"] == "speicher" and r["/dev/sdc"]["kann"] == [])
try:
    U.formatieren("/dev/sdc", warten=True)
    pruef("Hauptspeicher wird nie formatiert", False)
except RuntimeError:
    pruef("Hauptspeicher wird nie formatiert", True)
datei(U.AUFTRITT, "")
try:
    U.wechsel("/dev/nvme0n1", warten=True)
    pruef("im Auftritts-Modus kein Umzug", False)
except RuntimeError as e:
    pruef("im Auftritts-Modus kein Umzug", "Auftritts-Modus" in str(e))
os.remove(U.AUFTRITT)
alt_uuid = U.konf()["uuid"]
U.wechsel("/dev/nvme0n1", warten=True)
st = U.status()
pruef("Wechsel ohne Fehler: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"] and st["arbeit"]["fertig"])
ssd_teil = ssd["teile"][0]["pfad"]
ssd_basis = os.path.join(geraet_inhalt[ssd_teil], "Zynthian")
pruef("neue SSD ist Hauptspeicher", U.konf().get("uuid") == ssd["teile"][0]["uuid"] != alt_uuid and not U.konf().get("umzug"))
pruef("Musik, Stems und Aufnahmen liegen auf der SSD",
      os.path.getsize(os.path.join(ssd_basis, "dj", "MUSIK gekauft", "Stems", "Gross [Stems].stem.mp4")) == 300000
      and os.path.isfile(os.path.join(ssd_basis, "capture", "auftritt.wav")))
pruef("SSD ist eingehängt, Ordner eingebunden", os.path.realpath(ZIEL) == os.path.realpath(geraet_inhalt[ssd_teil])
      and all(os.path.realpath(os.path.join(MEIN, r_)) in welt["eingehaengt"] for r_, _ in U.ORDNER))
pruef("alter Stick behält die Kopie, ohne Marke", os.path.isfile(os.path.join(voll_ord, "Zynthian", "capture", "auftritt.wav"))
      and not os.path.exists(os.path.join(voll_ord, U.MARKE)) and os.path.isfile(os.path.join(voll_ord, "Urlaub.jpg")))
pruef("Hilfseinhängepunkt wieder frei", not ismount(ZIEL_NEU))
for t_ in voll["teile"]:
    t_["mp"] = voll_ord                                     # devmon hängt den alten Stick wieder ein
st = U.status()
r = {lw["pfad"]: lw for lw in st["laufwerke"]}
pruef("alter Stick: früherer Speicher, kann übernommen oder formatiert werden",
      r["/dev/sdc"]["frueher"] and r["/dev/sdc"]["kann"] == ["wechsel_so", "uebernehmen", "formatieren"])

# ---- 10) Inhalt eines Sticks übernehmen
datei(os.path.join(voll_ord, "Zynthian", "dj", "MUSIK gekauft", "Extra", "Neu.flac"), "e" * 900)
datei(os.path.join(voll_ord, "Lose", "Album", "01 Lied.mp3"), "m" * 800)
datei(os.path.join(voll_ord, "Lose", "Album", "cover.jpg"), "c" * 50)
datei(os.path.join(voll_ord, "Brief.pdf"), "p" * 30)
U.uebernehmen("/dev/sdc", warten=True)
st = U.status()
pruef("Übernehmen ohne Fehler: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"] and "übernommen" in st["arbeit"]["fertig"])
pruef("Zynthian-Ordner des Sticks an ihre Stelle", os.path.getsize(os.path.join(musik, "Extra", "Neu.flac")) == 900)
pruef("lose Musik samt Cover in die Musik", os.path.isfile(os.path.join(musik, "Lose", "Album", "01 Lied.mp3"))
      and os.path.isfile(os.path.join(musik, "Lose", "Album", "cover.jpg")))
pruef("Nicht-Musik bleibt auf dem Stick und wird gemeldet", not os.path.exists(os.path.join(musik, "Brief.pdf"))
      and "andere Dateien" in st["arbeit"]["fertig"] and os.path.isfile(os.path.join(voll_ord, "Brief.pdf")))
pruef("Stick bleibt unverändert", os.path.isfile(os.path.join(voll_ord, "Lose", "Album", "01 Lied.mp3")))
U.arbeit_quittieren()
U.uebernehmen("/dev/sdc", warten=True)
pruef("nochmal übernehmen kopiert nichts doppelt", "liegt schon" in U.status()["arbeit"]["fertig"]
      and not os.path.exists(os.path.join(musik, "Extra", "Neu (Stick).flac")))

# ---- 11) Stick ausdrücklich formatieren
U.arbeit_quittieren()
vorher_mkfs = welt["mkfs"]
U.formatieren("/dev/sdc", warten=True)
st = U.status()
pruef("Formatieren ohne Fehler: " + (st["arbeit"]["fehler"] or "–"), not st["arbeit"]["fehler"] and "formatiert" in st["arbeit"]["fertig"])
pruef("Stick ist jetzt Zynthian-Format", welt["mkfs"] == vorher_mkfs + 1 and voll["teile"][0]["format"] == "ext4")

# ---- 12) Wechsel bricht ab: alter Speicher arbeitet weiter; Abbrechen oder Weitermachen
U.arbeit_quittieren()
geraet_inhalt[voll["teile"][0]["pfad"]] = tempfile.mkdtemp(prefix="leer-", dir=TMP)
voll["teile"][0]["mp"] = geraet_inhalt[voll["teile"][0]["pfad"]]
gezaehlt.clear()
U._datei_kopieren = bricht_ab_nach(1)
U.wechsel("/dev/sdc", warten=True)
st = U.status()
pruef("Abbruch beim Wechsel wird gemeldet", bool(st["arbeit"]["fehler"]) and U.konf().get("umzug") == "wechsel")
pruef("bis dahin bleibt die SSD Hauptspeicher und eingebunden", U.konf()["uuid"] == ssd["teile"][0]["uuid"]
      and os.path.realpath(ZIEL) == os.path.realpath(geraet_inhalt[ssd_teil])
      and all(os.path.realpath(os.path.join(MEIN, r_)) in welt["eingehaengt"] for r_, _ in U.ORDNER)
      and not ismount(ZIEL_NEU))
r = {lw["pfad"]: lw for lw in st["laufwerke"]}
pruef("Status zeigt den unterbrochenen Wechsel", "unterbrochen" in st["speicher"]["text"] and r["/dev/sdc"]["rolle"] == "neu"
      and r["/dev/sdc"]["kann"] == [])
try:
    U.zurueck_auf_sd(warten=True)
    pruef("während unterbrochenem Wechsel kein „zurück auf die SD-Karte“", False)
except RuntimeError:
    pruef("während unterbrochenem Wechsel kein „zurück auf die SD-Karte“", True)
U.arbeit_quittieren()
pruef("Umzug abbrechen", "abgebrochen" in U.wechsel_abbrechen() and not U.konf().get("umzug") and U.konf()["uuid"] == ssd["teile"][0]["uuid"])
U.arbeit_quittieren()
U._datei_kopieren = bricht_ab_nach(1)
gezaehlt.clear()
U.wechsel("/dev/sdc", warten=True)
U.arbeit_quittieren()
gezaehlt.clear()
U._datei_kopieren = bricht_ab_nach(99)
U.fortsetzen(warten=True)
st = U.status()
pruef("Weitermachen schließt den Wechsel ab: " + (st["arbeit"]["fehler"] or "–"), st["arbeit"]["fertig"] and not U.konf().get("umzug")
      and U.konf()["uuid"] == voll["teile"][0]["uuid"])
pruef("Weitermachen kopiert nur, was noch fehlte", 0 < len(gezaehlt) < 7)
pruef("nach dem Wechsel liegt alles auf dem Stick", os.path.getsize(os.path.join(
    geraet_inhalt[voll["teile"][0]["pfad"]], "Zynthian", "dj", "MUSIK gekauft", "Stems", "Gross [Stems].stem.mp4")) == 300000)

# --- Wächter: lsblk nur, wenn sich an den Laufwerken etwas tut (Dez. 2026: vorher alle 5 s ein lsblk-Prozess) ---
import select as _select  # noqa: E402
import time as _time  # noqa: E402
_time.sleep = lambda t: _select.select([], [], [], t)   # oben für schnelle Tests abgeschaltet – hier zählt echte Zeit
_sysb = tempfile.mkdtemp()
os.environ["ZS_SYS_BLOCK"] = _sysb
os.makedirs(os.path.join(_sysb, "mmcblk0"))
_aufrufe = []
_orig_verb = U.verbinden
U.verbinden = lambda: _aufrufe.append(_time.monotonic())
U.waechter_starten(abstand=0.02)
_time.sleep(0.6)
_ruhig = len(_aufrufe)
os.makedirs(os.path.join(_sysb, "sda"))           # Stick gesteckt
_time.sleep(0.4)
_gesteckt = len(_aufrufe) - _ruhig
pruef(f"Wächter ruhig: nur am Anfang nachgesehen ({_ruhig}×, vorher wären es ~30 gewesen), nach dem Einstecken sofort und "
      f"noch ein paar Mal ({_gesteckt}×)", 1 <= _ruhig <= 5 and 4 <= _gesteckt <= 6)
U.verbinden = _orig_verb

print()
if fehler:
    print(f"{fehler} Fehler")
    sys.exit(1)
print("USB-Speicher-Test: alles in Ordnung")
