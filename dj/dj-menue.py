#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZynSimple DJ-Pult: Start-Menü – übersichtlich und selbsterklärend, liegt über Mixxx.

Öffnet sich über den ☰-Knopf oben rechts, mit BACK 3 s halten – und von selbst, wenn noch keine Musik da ist.
Oben steht, was gerade los ist (USB-Stick, Anzahl Titel, Mixxx-Version), darunter große Kacheln:
Bedienung auch mit den Zynthian-Tasten: Regler 1/Pfeile wählen, SEL oder Regler 1 drücken löst aus, BACK geht zurück –
alle anderen Tasten und Regler 2–4 wirken weiter auf Mixxx (DJ-Helfer, zyngemeinsam.tasten.MenueWeiche).
Oben: „Was spielt gerade“ + Balken je laufendem Deck (menue_oben.py).
  Musik:     Auflegen · USB-Stick neu einlesen · Musik übernehmen
  Wechseln:  Zum Mischpult · So geht's
  System:    📶 WLAN · 🎧 Bluetooth (dj/bluetooth_dj.py) · Updates · Neu starten · Ausschalten (WLAN: dj/wlan_dj.py – Mixxx spielt dabei weiter)
Farben: Gold, Glut, Rot, Grün – kein Blau.
"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import tkinter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tastenbelegung as tb  # noqa: E402
import kombis  # noqa: E402
import dj_einstellungen as dje  # noqa: E402
import ordner  # noqa: E402
import naechster  # noqa: E402   ☰ → 🎯 Passt als Nächstes (nur beim Öffnen gerechnet)
import sicher_schreiben as sicher  # noqa: E402   gemeinsame Dateien atomar, mit .bak und Sperre
import wlan_dj  # noqa: E402   ☰ → SYSTEM → 📶 WLAN (Liste, Bildschirm-Tastatur)
import bluetooth_dj  # noqa: E402   ☰ → SYSTEM → 🎧 Bluetooth (Musik zusätzlich an Lautsprecher/Anlage)
import menue_oben  # noqa: E402
import textpassen  # noqa: E402   Texte messen, umbrechen, kürzen – nie Text über Text   oben: „Was spielt gerade“-Leiste + Fortschritt der laufenden Decks (keine Tracks im Menü)

BEFEHL = "/usr/local/bin/zynsimple-dj"
IMRES = "/usr/local/bin/imres-modus"
DATEN = "/zynthian/zynthian-my-data/dj"
DB = os.path.join(DATEN, ".mixxx", "mixxxdb.sqlite")
STICKS = "/tmp/zynsimple-dj-sticks.json"
IMPORT_LOG = "/tmp/zynsimple-dj-import.log"
BG, CARD, CARD2, LINIE, GOLD, GOLD2, CHAMP, TX2 = "#0b0908", "#1f1915", "#2a2014", "#5a4524", "#e8b04a", "#ffd98a", "#f3e9d8", "#a69a8a"
ROT, GRUEN = "#e0445e", "#34c78a"
SCHLIESSEN_NACH = 90
SOCK = "/tmp/zynsimple-dj-menue.sock"
SCHRIFT = "DejaVu Sans"

# Regler je Ebene (wie im Mixxx-Mapping): (Ebene, Farbe, nur ohne DDJ?, [(R1 drehen, drücken, ALT)…], F1–F4)
EBENEN = [
    ("MISCHEN", "gold", False, [("Titel wählen", "laden", "Titel schnell"), ("Überblenden A⇄B¹", "Mitte", "Gesamtlautstärke"),
                                ("Filter A", "aus", "Tempo A"), ("Filter B", "aus", "Tempo B")],
     "Pad-Effekte halten (ALT: 4 weitere) · einstellen: PAD halten + Pad halten, Regler 1 = Effekt, 2 = Spur"),
    ("DECK A / B", "gelb", False, [("Tiefen", "Bass weg", "Tempo"), ("Mitten", "normal", "Vorverstärkung"),
                                  ("Höhen", "normal", "Filter"), ("Lautstärke³", "100 %", "Takt anschieben")],
     "Spuren dieses Decks (Stem-Titel: auch die Regler sind dann Spuren)"),
    ("HANDPAN", "rot", False, [("Handpan laut", "normal", ""), ("Handpan-Effekt", "an/aus", "Charakter"),
                               ("Gesamtlautstärke", "normal", ""), ("Effekt wählen²", "an/aus", "")],
     "Handpan an/aus · Effekt · nächster · Durchsage"),
    ("CTRL halten = EFFEKTE", "gruen", False, [("Effekt 1 Stärke", "an/aus", "Charakter"), ("Effekt 1 wählen", "wirkt auf", ""),
                                               ("Effekt 2 Stärke", "an/aus", "Charakter"), ("Effekt 2 wählen", "wirkt auf", "")],
     "Loop 4 · 8 · 16 · aus"),
]
FUSS = ("¹ mit DDJ: Gesamtlautstärke (der DDJ hat Fader und Crossfader)   ² mit Kopfhörer am DDJ: Kopfhörer   ³ mit DDJ: Filter\n"
        "Regler HALTEN + drehen = anderen Inhalt für diesen Regler wählen (bleibt gespeichert, „Standard“ = zurück)")
TON_DATEI = "/run/zynsimple-dj-ton.txt"
BEFEHL_SOCK = "/tmp/zynsimple-dj-befehl.sock"
# ⚙ Einstellungen → Doppelte Titel: Suche läuft als eigener Prozess, gelöscht wird beim Neuladen (Mixxx kurz zu)
DUP_STAND = "/run/zynsimple-dj-dup-stand.json"
DUP_AUFTRAG = "/run/zynsimple-dj-auftrag.json"
DUP_ERGEBNIS = "/run/zynsimple-dj-auftrag.txt"
NUR_LADEN = "/run/zynsimple-dj-nur-laden"           # neu laden ohne die Musik neu einzulesen (schneller)
UNTERSEITEN = ("hotkeys", "pads", "tasten", "hilfe", "doppelte")   # aus ⚙ Einstellungen geöffnet → BACK führt dorthin


def an_mixxx(cc, wert):
    """Befehl über den DJ-Helfer an Mixxx (z. B. CC 115 2 = alles auf normal)."""
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(f"CC {cc} {wert}".encode(), BEFEHL_SOCK)
        s.close()
        return True
    except OSError:
        return False


def zentrale_adresse():
    """Adresse der Zynthian-Zentrale (Programm für den Computer)."""
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.connect(("10.255.255.255", 1))
        ip = sk.getsockname()[0]
        sk.close()
    except Exception:
        ip = "zynthian.local"
    try:                                    # steckt ein Netzwerkkabel: die LAN-Adresse zeigen (liest nur /sys)
        import lan
        ip = lan.bevorzugte_ip(ip)
    except Exception:
        pass
    return f"{ip}:8091"


def ton_problem():
    try:
        with open(TON_DATEI, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")


def auftritt_modul():
    """zynsimple/auftritt.py – derselbe Schalter wie im Mischpult (schreibt atomar, im eigenen Faden)."""
    import auftritt_dienst
    return auftritt_dienst.au()


def auftritt_abgeschaltet():
    """vorerst abgeschaltet (zynsimple/auftritt.py ABGESCHALTET): dann keine Kachel zum Einschalten"""
    try:
        return bool(getattr(auftritt_modul(), "ABGESCHALTET", False))
    except Exception:
        return False


def auftritt_an():
    try:
        return auftritt_modul().an()
    except Exception:
        return os.path.exists(AUFTRITT)


ZS_EINST = os.environ.get("ZS_EINST", "/zynthian/zynthian-my-data/zynsimple/zynsimple.json")
DECKS = "/run/zynsimple-decks.json"


def _zs_einst():
    d = sicher.json_lesen(ZS_EINST, {})              # halb geschriebene Datei → letzte gute Fassung
    return d if isinstance(d, dict) else {}


def handpan_an():
    try:
        return bool(_zs_einst().get("dj_handpan_fx", False))
    except Exception:
        return False


def _zs_setzen(key, wert):
    """Ein Feld in zynsimple.json setzen – unter Sperre frisch gelesen, damit nichts vom Mischpult/der Zentrale verloren
    geht. Kurze Zeitgrenze: läuft im Tk-Faden."""
    def aendern(d):
        d = dict(d) if isinstance(d, dict) else {}
        d[key] = wert
        return d
    sicher.json_aendern(ZS_EINST, aendern, {}, zeitgrenze=0.5, einrueckung=1)


def handpan_setzen(an):
    """Handpan-Eingang (dieselbe Einstellung wie im Mischpult: Einstellungen → DJ-Pult)."""
    _zs_setzen("dj_handpan_fx", bool(an))


def ansicht():
    try:
        return _zs_einst().get("dj_ansicht", "pult")
    except Exception:
        return "pult"


def einstellung_setzen(key, wert):
    _zs_setzen(key, wert)


NACHT = "/zynthian/zynthian-my-data/dj/.nacht-analyse"
NACHT_WAHL = "/zynthian/zynthian-my-data/dj/.nacht-ausschalten"   # „bpm“ / „alles“ = danach ausschalten
DB = "/zynthian/zynthian-my-data/dj/.mixxx/mixxxdb.sqlite"


def analyse_offen():
    """Wie viele Titel haben noch keine Tonart oder kein Tempo? (nur lesen – Mixxx läuft ja gerade)"""
    try:
        import sqlite3
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=2)
        import mixxx_analyse
        n = con.execute("SELECT COUNT(*) FROM library l WHERE l.mixxx_deleted = 0 AND (" + mixxx_analyse.OFFEN_SQL + ")").fetchone()[0]
        con.close()
        return n
    except Exception:
        return None


def musik_laeuft():
    try:
        with open(DECKS, encoding="utf-8") as f:
            d = json.load(f)
        return time.time() - d.get("zeit", 0) < 30 and any(d.get(k, {}).get("play") for k in ("d1", "d2"))
    except Exception:
        return False


def einlesen_live():
    """Neue Musik ohne Mixxx-Neustart einlesen? (bibliothek.live_moeglich; 3 s gemerkt – die Startseite fragt bei jedem Zeichnen)"""
    if time.monotonic() - _live["t"] > 3:
        import bibliothek
        _live.update(t=time.monotonic(), ja=bibliothek.live_moeglich())
    return _live["ja"]


_live = {"t": -9.0, "ja": False}


def ausfuehren(aktion):
    cmd = [BEFEHL, aktion]
    if subprocess.call(["which", "systemd-run"], stdout=subprocess.DEVNULL) == 0:
        cmd = ["systemd-run", "--no-block", "--collect", "--quiet"] + cmd
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def anzahl_titel():
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=2)
        n = con.execute("SELECT COUNT(*) FROM library WHERE mixxx_deleted=0").fetchone()[0]
        con.close()
        return n
    except Exception:
        return None


def sticks():
    try:
        with open(STICKS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def losgeloest(args):
    """ordner.py losgelöst starten (lädt in Mixxx, nachdem das Menü zu ist)."""
    subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ordner.py")] + args,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def dup_stand():
    """Fortschritt der Suche nach doppelten Titeln (oder None, wenn keine läuft)."""
    try:
        with open(DUP_STAND, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("laeuft") and time.time() - d.get("t", 0) > 600:
            d["laeuft"] = False                         # hängengeblieben (Strom weg o. ä.)
        return d
    except Exception:
        return None


def dup_letztes():
    try:
        import duplikate
        return duplikate.letztes()
    except Exception:
        return None


def dup_ergebnis(alter=None):
    """Ergebnis des letzten Aufräumens (eine Zeile), wenn es jünger als `alter` Sekunden ist."""
    try:
        if alter is not None and time.time() - os.path.getmtime(DUP_ERGEBNIS) > alter:
            return ""
        with open(DUP_ERGEBNIS, encoding="utf-8", errors="replace") as f:
            return f.read().strip().splitlines()[-1]
    except (OSError, IndexError):
        return ""


def mixxx_version():
    return "2.6 (mit Stems)" if os.path.exists("/opt/mixxx-2.6/bin/mixxx") and not os.path.exists(
        os.path.join(DATEN, ".mixxx26-aus")) else "2.4"


class Menue(wlan_dj.WlanSeite, bluetooth_dj.BluetoothSeite):
    def __init__(self, grund=""):
        self.root = tkinter.Tk()
        self.root.overrideredirect(True)
        W, H = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{W}x{H}+0+0")
        self.root.configure(bg=BG, cursor="none")
        # Oben: „Was spielt gerade“ + je laufendem Deck ein Balken (im Menü sieht man die Tracks nicht) – menue_oben.py
        self.oben_h = menue_oben.hoehe(H)
        self.oben_cv = tkinter.Canvas(self.root, width=W, height=self.oben_h, bg=BG, highlightthickness=0, bd=0)
        self.oben_cv.pack(side="top", fill="x")
        self.oben = None
        try:
            import zg
            self.oben = menue_oben.Oben(self.oben_cv, W, H, zustand=zg.modul("zustand", 2),
                                        ende_s=lambda: dje.wert("dj_ende_warnung"))
        except Exception as e:
            print("DJ-Menü: Leiste oben:", e, file=sys.stderr)
        self.W, self.H = W, H - self.oben_h
        self.cv = tkinter.Canvas(self.root, width=W, height=self.H, bg=BG, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.druck)
        self.t0 = time.monotonic()
        self.grund = "" if grund in ("ordner", "naechster") else grund
        self.seite = grund if grund in ("ordner", "naechster") else "start"
        self.scharf = {}
        self.hits = []
        self.import_laeuft = False
        self.fokus = 0
        # Zynthian-Tasten: der DJ-Helfer schickt UP/DOWN/LEFT/RIGHT/SEL/BACK/DREH:n über diesen Anschluss
        self.sock = None
        try:
            if os.path.exists(SOCK):
                os.remove(SOCK)
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.sock.bind(SOCK)
            self.sock.setblocking(False)
        except OSError as e:
            print("DJ-Menü: Tasten-Anschluss:", e, file=sys.stderr)
        self.zeichnen()
        self.root.after(200, self.vorne)
        self.root.after(1000, self.zeit)
        self.root.after(50, self.tasten)
        self.root.after(60, self.oben_takt)

    # ------------------------------------------------------------------
    def oben_takt(self):
        """Leiste und Deck-Balken pflegen (4 × je Sekunde; ändert nur, was sich ändert)."""
        if self.oben is not None:
            try:
                self.oben.takt()
            except Exception as e:
                print("DJ-Menü: Leiste oben:", e, file=sys.stderr)
        self.root.after(250, self.oben_takt)

    def tastenkarte(self, daten):
        """Tastenkarte (vom DJ-Helfer, solange im Menü eine Ebenen-Taste gehalten wird) – leer = weg."""
        for i in getattr(self, "tk_items", None) or []:
            self.cv.delete(i)
        self.tk_items = []
        if not daten:
            return
        try:
            d = json.loads(daten)
        except ValueError:
            return
        import tastenbelegung as tb_
        lage = [["MENU", "MIXER", "CTRL", "ZS3"], ["ALT", "TEMPO", "PAD", "F1"], ["REC", "STOP", "PLAY", "F2"],
                ["BACK", "UP", "SEL", "F3"], ["LEFT", "DOWN", "RIGHT", "F4"]]
        cv, W, H = self.cv, self.W, self.H
        it = self.tk_items
        bw, bh = min(150, W * 0.17), min(56, (H - 60) / 5)
        x0, y0 = (W - 4 * bw) / 2 - 60, max(34, (H - 5 * bh) / 2)
        it.append(cv.create_rectangle(x0 - 12, y0 - 32, x0 + 4 * bw + 132, y0 + 5 * bh + 10, fill=BG, outline=GOLD, width=2))
        it.append(cv.create_text(x0, y0 - 16, anchor="w", text=d.get("titel", ""), font=(SCHRIFT, 10, "bold"), fill=GOLD2))
        tasten = d.get("tasten", {})
        for zi, reihe in enumerate(lage):
            for si, phys in enumerate(reihe):
                f = tb_.funktion("dj", phys) if phys in tb_.TASTEN["dj"] else phys
                e = tasten.get(f)
                bx, by = x0 + si * bw, y0 + zi * bh
                it.append(cv.create_rectangle(bx + 2, by + 2, bx + bw - 2, by + bh - 2, fill=e[1] if e else CARD, outline=LINIE))
                it.append(cv.create_text(bx + 6, by + 5, anchor="nw", text=tb_.ANZEIGE.get(phys, phys), font=(SCHRIFT, 7),
                                         fill=CHAMP))
                if e:
                    it.append(cv.create_text(bx + bw / 2, by + bh * 0.62, text=textpassen.passend(cv, e[0], bw - 10, (SCHRIFT, 7), 2),
                                             font=(SCHRIFT, 7), justify="center",
                                             fill="#ffffff"))
        for k in range(4):
            e = tasten.get(f"DREH{k + 1}")
            it.append(cv.create_text(x0 + 4 * bw + 10, y0 + 10 + k * bh * 1.2, anchor="nw", fill=GOLD if e else TX2, font=(SCHRIFT, 8),
                                     text=textpassen.passend(cv, f"R{k + 1}: {e[0] if e else '–'}", 112, (SCHRIFT, 8), 2)))

    def vorne(self):
        try:
            self.root.lift()
            self.root.attributes("-topmost", True)
        except Exception:
            pass
        self.root.after(400, self.vorne)

    def schliessen(self):
        self.hk_lernen_ende()
        if getattr(self, "o_daten", None) is not None:
            self.o_merken()
        try:
            if self.sock:
                self.sock.close()
            os.remove(SOCK)
        except OSError:
            pass
        self.root.destroy()

    def tasten(self):
        """Ereignisse der Zynthian-Tasten und Drehregler abholen."""
        while self.sock:
            try:
                ev = self.sock.recv(8192).decode(errors="replace")
            except (BlockingIOError, OSError):
                break
            if ev == "PING":
                continue
            if ev.startswith("ECHO:"):                  # Tasten-Echo: was eine Taste gerade in Mixxx ausgelöst hat
                if self.oben is not None:
                    self.oben.echo(ev[5:])
                continue
            if ev.startswith("KARTE:"):                 # Ebenen-Taste im Menü gehalten: Tastenkarte zeigen / weg
                self.tastenkarte(ev[6:])
                continue
            self.t0 = time.monotonic()
            self.rollen_stopp()                         # ▲ ▼ losgelassen oder jede andere Taste: Rollen hält an
            if ev.startswith("LOS:"):
                continue
            if self.seite == "wlanpw":                  # Bildschirm-Tastatur: Regler/Pfeile wählen, SEL tippt, BACK = Liste
                self.wlan_pw_taste(ev)
                continue
            if ev in ("UP", "DOWN"):
                self.rollen_start(ev)                   # gedrückt halten = immer schneller weiter
            if self.seite == "einstellungen" and (ev in ("UP", "DOWN", "LEFT", "RIGHT", "SEL") or ev.startswith("DREH:")):
                self.e_taste(ev)
                continue
            if ev.startswith("SEITE:"):                 # ALT + ZS3 bei offenem Menü: gleich dorthin
                self.seite = ev[6:]
                self.fokus = 0
                self.zeichnen()
                continue
            if self.seite == "naechster" and (ev in ("UP", "DOWN", "LEFT", "RIGHT", "SEL", "BACK") or ev.startswith("DREH:")):
                if not self.n_taste(ev):
                    return                              # Menü ist zu (Titel geladen)
                continue
            if self.seite == "ordner" and (ev in ("UP", "DOWN", "LEFT", "RIGHT", "SEL", "BACK") or ev.startswith("DREH:")):
                if not self.o_taste(ev):
                    return                              # Menü ist zu (geladen oder BACK ganz oben)
                continue
            if ev.startswith("DREH:"):
                try:
                    self.bewegen_linear(1 if int(ev[5:]) > 0 else -1)
                except ValueError:
                    pass
            elif ev in ("UP", "DOWN", "LEFT", "RIGHT"):
                self.bewegen(ev)
            elif ev == "SEL" and self.seite == "hklernen" and time.monotonic() - getattr(self, "hk_fertig_t", 0) < 1.0:
                pass                                    # gleich nach dem Belegen: ein Nachzügler-Druck löst nichts aus
            elif ev == "SEL":
                if self.hits:
                    x0, y0, x1, y1, key = self.hits[min(self.fokus, len(self.hits) - 1)]
                    self.ausloesen(key)
                    if not self.root.winfo_exists():
                        return
            elif ev.startswith("K:") and self.seite == "hklernen":
                _, name, an = ev.split(":")
                self.lerner.druck(name, an == "1")
                self.hk_pruefen()
            elif ev.startswith("KD:") and self.seite == "hklernen":
                self.lerner.regler(int(ev.split(":")[1]))
                self.hk_pruefen()
            elif ev == "BACK" and self.seite == "hklernen":
                self.hk_lernen_ende()
                self.seite = "hotkeys"
                self.zeichnen()
            elif ev == "BACK" and self.seite == "hotkeys":
                self.zurueck()
            elif ev == "BACK":
                if self.seite in ("tastenwahl", "padwahl"):
                    self.seite = "tasten" if self.seite == "tastenwahl" else "pads"
                    self.fokus = 0
                    self.zeichnen()
                elif self.seite != "start":
                    self.zurueck()
                else:
                    self.schliessen()
                    return
        self.root.after(40, self.tasten)

    def bewegen_linear(self, schritt):
        if self.hits:
            self.fokus = (self.fokus + schritt) % len(self.hits)
            self.zeichnen()

    def bewegen(self, richtung):
        """Pfeile: zur nächsten Kachel in dieser Richtung (nach Lage auf dem Bildschirm)."""
        if self.hits and self._bewegen_schritt(richtung):
            self.zeichnen()

    def _bewegen_schritt(self, richtung):
        """Ein Schritt des Fokus, ohne zu zeichnen. True, wenn er sich bewegt hat (False = Rand erreicht)."""
        if not self.hits:
            return False
        x0, y0, x1, y1, _ = self.hits[min(self.fokus, len(self.hits) - 1)]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        dx, dy = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}[richtung]
        best, bi = None, None
        for i, (a, b, c, d, _) in enumerate(self.hits):
            mx, my = (a + c) / 2 - cx, (b + d) / 2 - cy
            vor = mx * dx + my * dy
            if vor <= 5:
                continue
            if dx and not (b < y1 and d > y0):      # links/rechts nur innerhalb derselben Reihe
                continue
            seit_ = abs(mx * dy) + abs(my * dx)
            wert = vor + seit_ * 2.5
            if best is None or wert < best:
                best, bi = wert, i
        if bi is None:
            return False
        self.fokus = bi
        return True

    # ------------------------------------------------------------------
    # ▲ ▼ gedrückt halten: rollt in Stufen immer schneller (im tk-Takt, nie blockierend).
    # Kurz getippt = ein Eintrag · ab 0,4 s ~9/s · ab 1,5 s ~18/s · ab 3 s ~55/s · ab 5 s ~180/s.
    # Der DJ-Helfer meldet das Loslassen als „LOS:UP“/„LOS:DOWN“; jede andere Taste hält ebenfalls an.
    # ------------------------------------------------------------------
    ROLLEN_TAKT_MS = 55
    ROLLEN_START_MS = 400
    ROLLEN_STUFEN = ((5.0, 10, 1), (3.0, 3, 1), (1.5, 1, 1), (0.0, 1, 2))   # ab Sekunden, Schritte je Takt, jeder n-te Takt

    def rollen_start(self, richtung):
        self.rollen_stopp()
        self.rollen = {"richtung": richtung, "seite": self.seite, "t0": time.monotonic(), "takt": 0,
                       "job": self.root.after(self.ROLLEN_START_MS, self.rollen_takt)}

    def rollen_stopp(self):
        r = getattr(self, "rollen", None)
        self.rollen = None
        if r and r.get("job"):
            try:
                self.root.after_cancel(r["job"])
            except Exception:
                pass

    def rollen_takt(self):
        r = getattr(self, "rollen", None)
        if not r:
            return
        r["job"] = None
        if self.seite != r["seite"]:
            return self.rollen_stopp()
        sek = time.monotonic() - r["t0"]
        schritte, jeder = next(((n, j) for ab, n, j in self.ROLLEN_STUFEN if sek >= ab), (1, 2))
        r["takt"] += 1
        if r["takt"] % jeder == 0 and not self.rollen_schritt(r["richtung"], schritte):
            return self.rollen_stopp()                  # Listenende: stehen bleiben
        r["job"] = self.root.after(self.ROLLEN_TAKT_MS, self.rollen_takt)

    def rollen_schritt(self, richtung, anzahl):
        """`anzahl` Einträge weiter, nur einmal zeichnen. True, wenn sich etwas bewegt hat."""
        if self.seite == "ordner":
            return self.o_bewegen(anzahl if richtung == "DOWN" else -anzahl)
        if self.seite == "einstellungen":
            eintr = self.e_eintraege()
            i = getattr(self, "e_index", 0)
            neu = max(0, min(len(eintr) - 1, i + (anzahl if richtung == "DOWN" else -anzahl)))
            if neu == i:
                return False
            self.e_index = neu
            self.zeichnen()                             # die Liste rollt mit
            return True
        bewegt = False
        for _ in range(anzahl):
            if not self._bewegen_schritt(richtung):
                break
            bewegt = True
        if bewegt:
            self.rahmen()                               # nur der Rahmen wandert, die Seite bleibt stehen
        return bewegt

    def rahmen(self):
        """Nur den Fokus-Rahmen neu zeichnen."""
        self.cv.delete("fokusrahmen")
        if self.hits and self.seite != "einstellungen":
            self.fokus = min(self.fokus, len(self.hits) - 1)
            x0, y0, x1, y1, _ = self.hits[self.fokus]
            self.rrect(x0 - 4, y0 - 4, x1 + 4, y1 + 4, 16, fill="", outline=GOLD2, width=4, tags="fokusrahmen")

    def zeit(self):
        sucht = self.seite == "doppelte" and (dup_stand() or {}).get("laeuft")
        if time.monotonic() - self.t0 > SCHLIESSEN_NACH and not self.import_laeuft and not sucht and not self.wlan_beschaeftigt() \
                and not self.bt_beschaeftigt():
            self.schliessen()
            return
        if self.import_laeuft or sucht or getattr(self, "dup_lief", False):
            self.dup_lief = bool(sucht)
            self.zeichnen()
        self.root.after(1000, self.zeit)

    def rrect(self, x0, y0, x1, y1, r, **kw):
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.cv.create_polygon(pts, smooth=True, **kw)

    def kachel(self, x0, y0, x1, y1, key, titel, sub, farbe=None, haupt=False):
        cv = self.cv
        scharf = self.scharf.get(key, 0) > time.monotonic()
        fill = ROT if scharf else (CARD2 if haupt else CARD)
        self.rrect(x0, y0, x1, y1, 14, fill=fill, outline=farbe or LINIE, width=3 if haupt else (2 if farbe else 1))
        schmal = (x1 - x0) < 170
        # Titel und Unterzeile gemessen einpassen: Titel höchstens 2 Zeilen (notfalls kleiner), Unterzeile den Rest
        bw, bh = x1 - x0 - 16, y1 - y0 - 10
        sf = (SCHRIFT, 8 if schmal else 9)
        platz_t = bh - (textpassen.zeilenhoehe(cv, sf) + 2 if sub else 0)     # die Unterzeile bekommt mindestens eine Zeile
        titel = getattr(self, "scharf_text", "") or "Wirklich? Nochmal tippen" if scharf else titel
        tfont = (SCHRIFT, (13 if schmal else 15) if haupt else (11 if schmal else 13), "bold")
        tf_, tt, th = textpassen.einpassen(cv, titel, bw, platz_t, tfont, kleinste=8, max_zeilen=2)
        vorn = titel.split(" ", 1)
        if (tt.endswith("…") or "-\n" in tt) and len(vorn) == 2 and len(vorn[0]) <= 2 and not vorn[0].isalnum():
            # zu schmal: das Zeichen vorne weglassen, damit das Wort ganz bleibt („◎  Handpan: aus“ → „Handpan: aus“)
            tf_, tt, th = textpassen.einpassen(cv, vorn[1].strip(), bw, platz_t, tfont, kleinste=8, max_zeilen=2)
        st, sh = "", 0
        if sub:
            lh = textpassen.zeilenhoehe(cv, sf)
            nz = int((bh - th - 2) // lh)
            st = textpassen.passend(cv, sub, bw, sf, min(3, nz)) if nz >= 1 else ""
            sh = (st.count("\n") + 1) * lh if st else 0
        ty = (y0 + y1) / 2 - (th + (sh + 2 if st else 0)) / 2
        cv.create_text((x0 + x1) / 2, ty, anchor="n", text=tt, font=tf_, justify="center",
                       fill="#ffffff" if scharf else (farbe if haupt else CHAMP))
        if st:
            cv.create_text((x0 + x1) / 2, ty + th + 2, anchor="n", text=st, font=sf, fill=TX2, justify="center")
        self.hits.append((x0, y0, x1, y1, key))

    # ------------------------------------------------------------------
    def zeichnen(self):
        self._zeichnen()
        if self.seite == "wlanpw":                      # die Tastatur zeigt ihre gewählte Taste selbst
            return
        if self.seite == "naechster" and (self.n_daten().get("titel") or []):    # Auswahl und Fußzeile zeichnet die Liste selbst
            return
        if self.seite == "ordner":
            self.cv.create_text(self.W / 2, self.H - 4, anchor="s", font=(SCHRIFT, 8), fill=TX2,
                                text="Regler 1/↑↓ wählen · ▶ SEL öffnen · ◀ zu · Titel: ◀ Deck A · ▶ Deck B · SEL freies Deck")
            return
        if self.seite == "einstellungen":
            self.cv.create_text(self.W - 18, self.H - 6, anchor="se", font=(SCHRIFT, 8), fill=TX2,
                                text="Regler 1/↑↓ wählen · ◀ ▶ Wert · SEL ändern/öffnen · BACK zurück")
            return
        if self.hits:
            self.fokus = min(self.fokus, len(self.hits) - 1)
            x0, y0, x1, y1, _ = self.hits[self.fokus]
            self.rrect(x0 - 4, y0 - 4, x1 + 4, y1 + 4, 16, fill="", outline=GOLD2, width=4, tags="fokusrahmen")
            if not any(h[3] > self.H - 17 for h in self.hits):       # nur, wenn unten Platz ist (nie über einer Kachel)
                self.cv.create_text(self.W - 18, self.H - 3, anchor="se", font=(SCHRIFT, 8), fill=TX2,
                                    text=textpassen.kuerzen(self.cv, "Regler 1/Pfeile: wählen · SEL oder Regler 1 drücken: los · "
                                                            "BACK: zurück · andere Tasten wirken auf Mixxx", self.W - 36, (SCHRIFT, 8)))

    def _zeichnen(self):
        cv, W, H = self.cv, self.W, self.H
        cv.delete("all")
        self.hits = []
        if self.seite == "hilfe":
            return self.zeichnen_hilfe()
        if self.seite == "regler":
            return self.zeichnen_regler()
        if self.seite == "programme":
            return self.zeichnen_programme()
        if self.seite == "playlists":
            return self.zeichnen_playlists()
        if self.seite == "updates":
            return self.zeichnen_updates()
        if self.seite == "tasten":
            return self.zeichnen_tasten()
        if self.seite == "tastenwahl":
            return self.zeichnen_tastenwahl()
        if self.seite == "hotkeys":
            return self.zeichnen_hotkeys()
        if self.seite == "nachtwahl":
            return self.zeichnen_nachtwahl()
        if self.seite == "hklernen":
            return self.zeichnen_hklernen()
        if self.seite == "pads":
            return self.zeichnen_pads()
        if self.seite == "padwahl":
            return self.zeichnen_padwahl()
        if self.seite == "einstellungen":
            return self.zeichnen_einstellungen()
        if self.seite == "ordner":
            return self.zeichnen_ordner()
        if self.seite == "naechster":
            return self.zeichnen_naechster()
        if self.seite == "doppelte":
            return self.zeichnen_doppelte()
        if self.seite == "wlan":
            return self.zeichnen_wlan()
        if self.seite == "wlanpw":
            return self.zeichnen_wlanpw()
        if self.seite == "bluetooth":
            return self.zeichnen_bluetooth()
        # Kopf mit Status
        cv.create_text(18, 24, anchor="w", text="♪ DJ-Pult", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        n = anzahl_titel()
        st = sticks()
        if st:
            usb = " · ".join(f"{s['name']}: {s['dateien']} Dateien" for s in st[:2])
            usb_farbe = GRUEN if any(s["dateien"] for s in st) else GOLD
        else:
            usb, usb_farbe = "kein USB-Stick erkannt", TX2
        links = 18 + textpassen.breite(cv, "♪ DJ-Pult", (SCHRIFT, 18, "bold")) + 16
        cv.create_text(W - 18, 16, anchor="e", font=(SCHRIFT, 10), fill=CHAMP,
                       text=textpassen.kuerzen(cv, f"Bibliothek: {n if n is not None else '?'} Titel · Mixxx {mixxx_version()}",
                                               W - 18 - links, (SCHRIFT, 10)))
        pc = "Am PC: " + zentrale_adresse()
        pc_b = textpassen.breite(cv, pc, (SCHRIFT, 9))
        cv.create_text(links, 36, anchor="w", text=pc, font=(SCHRIFT, 9), fill=TX2)
        cv.create_text(W - 18, 34, anchor="e", font=(SCHRIFT, 10), fill=usb_farbe,
                       text=textpassen.kuerzen(cv, "USB: " + usb, W - 18 - (links + pc_b + 14), (SCHRIFT, 10)))
        y = 50
        # Hinweis, wenn noch nichts da ist
        hinweis = None
        if self.import_laeuft:
            hinweis = self.import_text()
        elif not n and any(s["dateien"] for s in st):
            hinweis = (f"Auf dem USB-Stick sind {sum(s['dateien'] for s in st)} Musikdateien – "
                       "„USB-Stick neu einlesen“ tippen, dann erscheinen sie in Mixxx.")
        elif not n:
            hinweis = ("Noch keine Musik in der Bibliothek. USB-Stick einstecken und „USB-Stick neu einlesen“ tippen – "
                       "oder am PC in der Zynthian-Zentrale (Adresse oben links) Musik hochladen.")
            try:
                import stick
                hinweis += "  ·  USB: " + stick.diagnose()[0]
            except Exception:
                pass
        elif self.grund:
            hinweis = self.grund
        elif dup_ergebnis(alter=900):
            hinweis = "Doppelte Titel: " + dup_ergebnis()
        if hinweis:
            self.rrect(12, y, W - 12, y + 46, 10, fill=CARD2, outline=GOLD, width=2)
            cv.create_text(24, y + 23, anchor="w", text=textpassen.passend(cv, hinweis, W - 48, (SCHRIFT, 10), 2),
                           font=(SCHRIFT, 10), fill=CHAMP)
            y += 54
        # drei Reihen
        reihen = [
            ("MUSIK", [("auflegen", "▶  Auflegen", "Menü schließen, zurück zu Mixxx", GOLD, True),
                       ("naechster", "🎯  Passt als Nächstes", "Tonart und Tempo passen zum laufenden Titel", GOLD, False),
                       ("einlesen", "⟳  USB-Stick neu einlesen", "Musik läuft dabei weiter" if einlesen_live() else "Mixxx startet kurz neu",
                        GRUEN, False),
                       ("importieren", "⇩  Musik kopieren", "vom Stick auf den Zynthian · nur Neues", None, False),
                       ("playlists", "♫  Playlist wählen", "als Titelliste (Set-Auswahl) oder Auto-DJ", None, False),
                       ("nacht", "🌙  Nacht-Analyse", self.nacht_sub(), None, False)]),
            ("HILFE", [("ton", "⚠  Kein Ton?", self.ton_sub(), ROT if ton_problem() else None, False),
                       ("hilfe", "?  So geht's", "Tasten und Regler auf einen Blick", GOLD, False),
                       ("einstellungen", "⚙  Einstellungen", "Ansicht · Tempo · Tonart · Auto-DJ · Doppelte",
                        ROT if dje.offen() else GOLD, False),
                       ("pads", "◉  Pads", "F1–F4 · ALT: Stotter, Echo …", GOLD, False),
                       ("programme", "⇄  Apps", "Mischpult · Barden Beats · …", GOLD, False)]),
            ("SYSTEM", [("auftritt", "🎤  Auftritts-Modus ist AN", "keine Updates, nichts im Hintergrund · tippen = aus", GOLD, True)
                        if auftritt_an() else
                        None if auftritt_abgeschaltet() else
                        ("auftritt", "🎤  Auftritt", "für den Abend: keine Updates, nichts im Hintergrund", None, False),
                        None if auftritt_an() else
                        ("updates", "⬇  Updates", "ZynSimple · Zynthian · Barden Beats", None, False),
                        ("handpan", "◎  Handpan: " + ("AN" if handpan_an() else "aus"),
                         "Eingang 1+2 im Mix" if handpan_an() else "einschalten, wenn sie dran ist",
                         GRUEN if handpan_an() else None, False),
                        ("wlan", "📶  WLAN", self.wlan_kurz(), GOLD, False),
                        ("bluetooth", "🎧  Bluetooth", self.bt_kurz(), GOLD, False),
                        ("hotkeys", "⌨  Hotkeys", "eigene Tasten-Kombinationen", GOLD, False),
                        ("neustart", "↻  Neu starten", "speichert vorher", None, False),
                        ("aus", "⏻  Ausschalten", "speichert vorher", ROT, False)]),
        ]
        rh = (H - y - 8 - 14) / 3                        # unten 14 px für die Zeile „Regler 1/Pfeile …“
        for k, (titel, kacheln) in enumerate(reihen):
            yy = y + k * rh
            cv.create_text(16, yy + 7, anchor="w", text=titel, font=(SCHRIFT, 8, "bold"), fill=TX2)
            kacheln = [x for x in kacheln if x]
            kw = (W - 24) / max(3, len(kacheln))
            for j, (key, t, sub, farbe, haupt) in enumerate(kacheln):
                x0 = 12 + j * kw
                self.kachel(x0 + 4, yy + 18, x0 + kw - 4, yy + rh - 4, key, t, sub, farbe, haupt)

    def nacht_sub(self):
        n = analyse_offen()
        if n is None:
            return "Tonart und Tempo ermitteln"
        if n == 0:
            return "alle Titel haben Tonart und Tempo ✓"
        return f"{n} Titel noch ohne Beatgrid/Tonart von Mixxx"

    def ton_sub(self):
        p = ton_problem()
        if p:
            return p.replace("⚠ Kein Ton? ", "").split("→")[0].strip() + " – antippen = alles auf normal"
        return "Lautstärken, Filter, Spuren, Effekte auf normal stellen"

    def zeichnen_hilfe(self):
        """Tastenbild: die Tasten des Zynthian so angeordnet wie am Gerät, mit ihrer Funktion im DJ-Pult."""
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 24, anchor="w", text="? Tasten im DJ-Pult", font=(SCHRIFT, 16, "bold"), fill=GOLD)
        self.kachel(W - 150, 6, W - 10, 42, "zurueck", "← Zurück", None, GOLD)
        self.kachel(W - 300, 6, W - 158, 42, "regler", "◎ Regler", None, GOLD)
        self.kachel(W - 470, 6, W - 308, 42, "tasten", "⌨ umbelegen", None, None)
        f = {r["taste"]: r for r in tb.liste("dj")}
        gx0, gy0, gx1, gy1 = 12, 50, W - 12, H - 36
        cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 5
        for zi, zeile in enumerate(tb.LAYOUT):
            for si, phys in enumerate(zeile):
                x0, y0 = gx0 + si * cw, gy0 + zi * ch
                r = f.get(phys)
                farbe = ROT if phys in ("STOP", "BACK") else (GRUEN if phys == "CTRL" else (GOLD if phys in ("MIXER", "ALT", "MENU") else LINIE))
                self.rrect(x0 + 3, y0 + 3, x0 + cw - 3, y0 + ch - 3, 10, fill=CARD, outline=farbe, width=2 if farbe != LINIE else 1)
                cv.create_text(x0 + 12, y0 + 15, anchor="w", text=tb.ANZEIGE.get(phys, phys), font=(SCHRIFT, 10, "bold"), fill=GOLD2)
                if phys == "BACK":
                    text, mehr = "zurück · 3 s halten: System-Menü", ""
                elif r:
                    text = r["kurz"]
                    mehr = " · ".join(x for x in ((f"ALT: {r['alt']}" if r["alt"] else ""),
                                                  (f"halten: {r['halten']}" if r["halten"] else "")) if x)
                else:
                    text, mehr = "", ""
                # Text unter dem Tastennamen, „ALT/halten“ eine Zeile ganz unten – gemessen, damit nichts übereinander steht
                lh8, lh7 = textpassen.zeilenhoehe(cv, (SCHRIFT, 8)), textpassen.zeilenhoehe(cv, (SCHRIFT, 7))
                unten = y0 + ch - 6 - (lh7 if mehr else 0)
                nz = max(1, int((unten - (y0 + 26)) // lh8))
                cv.create_text(x0 + 12, y0 + 26, anchor="nw", text=textpassen.passend(cv, text, cw - 22, (SCHRIFT, 8), nz),
                               font=(SCHRIFT, 8), fill=CHAMP)
                if mehr:
                    cv.create_text(x0 + 12, y0 + ch - 6, anchor="sw", text=textpassen.kuerzen(cv, mehr, cw - 22, (SCHRIFT, 7)),
                                   font=(SCHRIFT, 7), fill=TX2)
        cv.create_text(18, H - 26, anchor="w", font=(SCHRIFT, 8), fill=TX2,
                       text="So sitzen die Tasten am Gerät · unten am Bildschirm steht immer, was die Regler gerade tun")

    def zeichnen_regler(self):
        """Die 4 Drehregler je Ebene – ALT + MIXER schaltet die Ebene weiter, CTRL halten = Effekte."""
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 24, anchor="w", text="◎ Drehregler je Ebene", font=(SCHRIFT, 16, "bold"), fill=GOLD)
        hx = 18 + textpassen.breite(cv, "◎ Drehregler je Ebene", (SCHRIFT, 16, "bold")) + 16
        cv.create_text(hx, 25, anchor="w", font=(SCHRIFT, 9), fill=TX2,
                       text=textpassen.knapp(cv, "ALT + MIXER = nächste Ebene", W - 312 - hx, (SCHRIFT, 9)))
        self.kachel(W - 150, 6, W - 10, 42, "zurueck", "← Zurück", None, GOLD)
        self.kachel(W - 300, 6, W - 158, 42, "hilfe", "? Tasten", None, GOLD)
        farben = {"gold": GOLD, "gelb": "#e8d24a", "rot": ROT, "gruen": GRUEN}
        y, rh = 50, (H - 50 - 52) / len(EBENEN)
        lb = 118
        cw = (W - 24 - lb) / 4
        for name, fk, nur_ohne, regler, ftext in EBENEN:
            farbe = farben[fk]
            self.rrect(12, y + 2, W - 12, y + rh - 2, 8, fill=CARD, outline=farbe, width=1)
            cv.create_text(20, y + 8, anchor="nw", text=textpassen.passend(cv, name, lb - 10, (SCHRIFT, 9, "bold"), 2),
                           font=(SCHRIFT, 9, "bold"), fill=farbe)
            if nur_ohne:
                cv.create_text(20, y + rh - 12, anchor="w", text="nur ohne DDJ", font=(SCHRIFT, 7), fill=TX2)
            for i, (dreh, druck, alt) in enumerate(regler):
                x = 12 + lb + i * cw
                cv.create_text(x + 6, y + 13, anchor="w", text=f"R{i + 1}", font=(SCHRIFT, 8, "bold"), fill=farbe)
                cv.create_text(x + 26, y + 13, anchor="w", text=textpassen.kuerzen(cv, dreh, cw - 32, (SCHRIFT, 9, "bold")),
                               font=(SCHRIFT, 9, "bold"), fill=CHAMP)
                cv.create_text(x + 6, y + 30, anchor="w", font=(SCHRIFT, 7), fill=TX2,
                               text=textpassen.kuerzen(cv, "⏎ " + druck + (f"   ALT: {alt}" if alt else ""), cw - 10, (SCHRIFT, 7)))
            cv.create_text(12 + lb + 6, y + rh - 11, anchor="w", text=textpassen.kuerzen(cv, "F1–F4: " + ftext, W - 36 - lb, (SCHRIFT, 8)),
                           font=(SCHRIFT, 8), fill=GOLD2)
            y += rh
        cv.create_text(18, H - 46, anchor="nw", font=(SCHRIFT, 7), fill=TX2, text=textpassen.passend(cv, FUSS, W - 30, (SCHRIFT, 7), 2))

    def zeichnen_pads(self):
        """Die 8 Pad-Effekte so angeordnet wie die Tasten: oben F1–F4, unten ALT + F1–F4. Antippen = Effekt wählen."""
        import pads
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="◉ Pads", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 150, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        self.kachel(W - 300, 8, W - 158, 46, "preset", "↺ Standard", None, ROT)
        seite = getattr(self, "pad_seite", 0)
        for k, name in enumerate(pads.SEITEN):          # Seiten 1–3 (am Gerät: PAD blättert)
            self.kachel(128 + k * 114, 8, 128 + k * 114 + 108, 46, f"pseite:{k}", f"{k + 1} {name}", None,
                        GOLD if k == seite else None, k == seite)
        bel = pads.laden()
        cw, y0 = (W - 24) / 4, 58
        rh = (H - y0 - 54) / 2
        for j in range(8):
            i = seite * 8 + j
            x0, yy = 12 + (j % 4) * cw, y0 + (j // 4) * rh
            self.kachel(x0 + 4, yy + 4, x0 + cw - 4, yy + rh - 4, f"pad:{i}",
                        pads.name(bel[i]), pads.TASTEN[j], GOLD if bel[i] else None, bool(bel[i]))
        cv.create_text(18, H - 36, anchor="w", font=(SCHRIFT, 9), fill=TX2,
                       text=textpassen.passend(cv, "Ebene Mischen: Pad halten = Effekt an, loslassen = aus · PAD kurz = nächste Seite. "
                                               "Am Gerät einstellen: PAD halten + Pad halten, Regler 1 = Effekt, Regler 2 = Spur "
                                               "(Stem-Titel).", W - 36, (SCHRIFT, 9), 2))

    def pads_senden(self, bel):
        """Belegung gleich in Mixxx übernehmen – kein Neustart nötig (116 Pad, 117 Effekt, 125 Spur)."""
        import pads
        for nr, k in enumerate(bel):
            kennung, spur = pads.teilen(k)
            an_mixxx(116, nr)
            an_mixxx(117, pads.IDS.index(kennung))
            an_mixxx(125, spur)

    def zeichnen_padwahl(self):
        import pads
        cv, W, H = self.cv, self.W, self.H
        i = self.pad_wahl
        jetzt, spur = pads.teilen(pads.laden()[i])
        cv.create_text(18, 26, anchor="w", text=f"{pads.tastenname(i)}: welcher Effekt?", font=(SCHRIFT, 16, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "pads", "← Zurück", None, GOLD)
        if jetzt not in pads.NUR_GANZ:              # Spur: nur bei Stem-Titeln, sonst wirkt das Pad auf den ganzen Titel
            self.kachel(W - 380, 8, W - 178, 46, "pspur", "Spur: " + pads.SPUREN[spur], None, GOLD if spur else None, bool(spur))
        n = len(pads.EFFEKTE)
        sp = 4 if n <= 20 else 5
        zeilen = (n + sp - 1) // sp
        cw, rh = (W - 24) / sp, (H - 62) / zeilen
        for j, (k, name, erkl) in enumerate(pads.EFFEKTE):
            x0, y0 = 12 + (j % sp) * cw, 56 + (j // sp) * rh
            self.kachel(x0 + 3, y0 + 2, x0 + cw - 3, y0 + rh - 2, f"pw:{j}", name, erkl if rh > 70 else None,
                        GOLD if k == jetzt else None, k == jetzt)

    # ------------------------------------------------------------------ Hotkeys
    def hk_gruppen(self):
        g = []
        for a_ in kombis.katalog("dj"):
            if a_["gruppe"] not in g:
                g.append(a_["gruppe"])
        return g

    def zeichnen_hotkeys(self):
        """Links die Gruppen, rechts ihre Funktionen mit aktueller Belegung – antippen = neu belegen."""
        cv, W, H = self.cv, self.W, self.H
        gruppen = self.hk_gruppen()
        self.hk_gruppe = getattr(self, "hk_gruppe", gruppen[0])
        self.hk_seite = getattr(self, "hk_seite", 0)
        cv.create_text(18, 24, anchor="w", text="⌨ Hotkeys – DJ-Pult", font=(SCHRIFT, 17, "bold"), fill=GOLD)
        hx = 18 + textpassen.breite(cv, "⌨ Hotkeys – DJ-Pult", (SCHRIFT, 17, "bold")) + 16
        cv.create_text(hx, 24, anchor="w", font=(SCHRIFT, 9), fill=TX2,
                       text=textpassen.passend(cv, "Funktion antippen, dann die Tasten drücken (bis zu 3) · mehr Platz: "
                                               "Zentrale → Tasten", W - 182 - hx, (SCHRIFT, 9), 2))
        self.kachel(W - 170, 6, W - 12, 42, "zurueck", "← Zurück", None, GOLD)
        gh = (H - 60 - 18) / len(gruppen)
        for i, g in enumerate(gruppen):
            y0 = 50 + i * gh
            self.kachel(12, y0 + 1, 182, y0 + gh - 1, "hkg:" + g, f"{kombis.SYMBOL.get(g, '•')}  {g}", None,
                        GOLD if g == self.hk_gruppe else None, g == self.hk_gruppe)
        liste = [a_ for a_ in kombis.katalog("dj") if a_["gruppe"] == self.hk_gruppe]
        pro = 10
        seiten = max(1, (len(liste) + pro - 1) // pro)
        self.hk_seite = min(self.hk_seite, seiten - 1)
        teil = liste[self.hk_seite * pro:(self.hk_seite + 1) * pro]
        x0, x1 = 194, W - 12
        rh = (H - 60 - 18 - (34 if seiten > 1 else 0)) / 5
        cw = (x1 - x0) / 2
        std = kombis.STANDARD.get("dj", {})
        for j, a_ in enumerate(teil):
            xx, yy = x0 + (j % 2) * cw, 50 + (j // 2) * rh
            bel = kombis.belegung_text("dj", a_["id"])
            if bel:
                sub = "⌨ " + bel
            elif a_["id"] in std:
                sub = "Standard: " + std[a_["id"]]
            else:
                sub = "frei – antippen zum Belegen"
            if a_["art"] == "halten":
                sub += " · solange gedrückt"
            elif a_["art"] == "drehen":
                sub += " · Tasten + Regler"
            self.kachel(xx + 3, yy + 2, xx + cw - 3, yy + rh - 2, "hka:" + a_["id"], a_["name"], sub,
                        GOLD if bel else None, False)
        if seiten > 1:
            self.kachel(x0 + 3, H - 52, x1 - 3, H - 22, "hkweiter",
                        f"Seite {self.hk_seite + 1}/{seiten} · weiter →", None, GOLD)

    def zeichnen_nachtwahl(self):
        """Nacht-Analyse: was danach passieren soll."""
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="🌙 Nacht-Analyse – und danach?", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        n = analyse_offen()
        cv.create_text(18, 66, anchor="w", font=(SCHRIFT, 10), fill=TX2,
                       text=textpassen.passend(cv, (f"{n} Titel ohne Tempo/Tonart. " if n else "Tempo und Tonart sind schon überall da. ") +
                                               "Das DJ-Pult geht zu, im Mischpult zeigt die Gans, wie weit sie ist – antippen holt "
                                               "das Mischpult, die Analyse läuft weiter.", W - 36, (SCHRIFT, 10), 2))
        kw = (W - 36) / 3
        for j, (key, titel, sub, farbe) in enumerate((
                ("nacht:an", "🌙  Analysieren", "danach bleibt der Zynthian an", GOLD),
                ("nacht:bpm", "🌙 ⏻  … dann ausschalten", "wenn Tempo und Tonart fertig sind", None),
                ("nacht:alles", "🌙 ≋ ⏻  … mit Stems, dann aus", "wartet auch, bis alle Stems fertig sind", None))):
            x0 = 12 + j * (kw + 6)
            self.kachel(x0, 90, x0 + kw, H - 66, key, titel, sub, farbe, j == 0)
        cv.create_text(18, H - 42, anchor="w", font=(SCHRIFT, 9), fill=TX2,
                       text=textpassen.passend(cv, "Vor dem Ausschalten zählt das Nacht-Bild 2 Minuten herunter – antippen = anlassen. "
                                               "Läuft dann gerade ein Programm, bleibt er sowieso an.", W - 36, (SCHRIFT, 9), 2))

    def zeichnen_hklernen(self):
        cv, W, H = self.cv, self.W, self.H
        a_ = self.hk_aktion
        name = kombis.name_von("dj", a_)
        drehen = any(x["id"] == a_ and x["art"] == "drehen" for x in kombis.katalog("dj"))
        cv.create_text(W / 2, 30, text=f"„{name}“", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        L = self.lerner
        if L.fertig:
            text = "✓ " + kombis.beschreiben(L.fertig) + " – gespeichert"
            farbe = GRUEN
        elif L.reihe:
            text = kombis.beschreiben([t for t in L.reihe]) + " …"
            farbe = CHAMP
        elif drehen:
            text = "Jetzt Tasten halten (1–3) und dabei einen Drehregler drehen"
            farbe = CHAMP
        else:
            text = "Jetzt die Tasten drücken – bis zu drei zusammen.\nDie zuletzt gedrückte löst aus, die anderen hältst du."
            farbe = CHAMP
        cv.create_text(W / 2, 92, text=textpassen.passend(cv, text, W - 60, (SCHRIFT, 15, "bold"), 2), font=(SCHRIFT, 15, "bold"),
                       fill=farbe, justify="center")
        if L.fehler:
            cv.create_text(W / 2, 140, text=textpassen.passend(cv, "⚠ " + L.fehler, W - 60, (SCHRIFT, 11), 1), font=(SCHRIFT, 11),
                           fill=ROT)
        if getattr(self, "hk_ersetzt", None):
            cv.create_text(W / 2, 140, text=textpassen.kuerzen(cv, "ersetzt: " + kombis.name_von("dj", self.hk_ersetzt) +
                                                                " (lag vorher dort)", W - 60, (SCHRIFT, 11)),
                           font=(SCHRIFT, 11), fill=GOLD)
        # Tastenbild: gehaltene Tasten leuchten
        gx0, gy0, gx1, gy1 = W * 0.28, 160, W * 0.72, H - 72
        cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 5
        an = set(L.gehalten) | set(L.fertig or [])
        for zi, zeile in enumerate(tb.LAYOUT):
            for si, phys in enumerate(zeile):
                x0, y0 = gx0 + si * cw, gy0 + zi * ch
                fest = phys in kombis.FEST
                self.rrect(x0 + 2, y0 + 2, x0 + cw - 2, y0 + ch - 2, 8, fill=GOLD if phys in an else (BG if fest else CARD),
                           outline=LINIE)
                cv.create_text(x0 + cw / 2, y0 + ch / 2, text=tb.ANZEIGE.get(phys, phys), font=(SCHRIFT, 9, "bold"),
                               fill=BG if phys in an else (TX2 if fest else CHAMP))
        y = H - 64
        if L.fertig:
            self.kachel(12, y, W / 3 - 4, H - 22, "hkok", "✓ Fertig", None, GRUEN, True)
            self.kachel(W / 3 + 4, y, 2 * W / 3 - 4, H - 22, "hkundo", "↶ Rückgängig", None, GOLD)
            self.kachel(2 * W / 3 + 4, y, W - 12, H - 22, "hkneu", "↻ Andere Tasten", None, None)
        else:
            self.kachel(12, y, W / 2 - 4, H - 22, "hkweg", "✕ Belegung löschen",
                        "dann gilt wieder der Standard" if kombis.belegung("dj", a_) else "ist nicht belegt", ROT)
            self.kachel(W / 2 + 4, y, W - 12, H - 22, "hkab", "← Abbrechen (BACK)", None, GOLD)

    def hk_lernen_start(self, aktion):
        self.hk_aktion = aktion
        self.hk_ersetzt = None
        drehen = any(x["id"] == aktion and x["art"] == "drehen" for x in kombis.katalog("dj"))
        self.lerner = kombis.Lerner(drehen=drehen)
        try:
            open(kombis.LERNEN, "w").close()
        except OSError:
            pass
        self.seite = "hklernen"
        self.fokus = 1                                  # „← Abbrechen“ – nie aus Versehen „Belegung löschen“
        self.zeichnen()

    def hk_lernen_ende(self):
        try:
            os.remove(kombis.LERNEN)
        except OSError:
            pass

    def hk_pruefen(self):
        L = self.lerner
        if L.fertig and not getattr(self, "hk_gespeichert", None) == L:
            self.hk_gespeichert = L
            self.hk_vorher, self.hk_ersetzt = kombis.setzen("dj", self.hk_aktion, L.fertig)
            self.hk_lernen_ende()
            # Auswahl auf „✓ Fertig“: Vorher stand sie noch dort, wo sie im Katalog war (z. B. Seite 2) – ein Druck auf
            # den Regler danach traf dann „↶ Rückgängig“ und die neue Belegung war wieder weg
            self.fokus = 0
            self.hk_fertig_t = time.monotonic()
        self.zeichnen()

    def zeichnen_tasten(self):
        """Alle DJ-Tasten mit ihrer Funktion – antippen = auf eine andere Taste legen."""
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="⌨ Tasten belegen – DJ-Pult", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        self.kachel(W - 360, 8, W - 180, 46, "treset", "↺ Standard", None, ROT)
        rows = tb.liste("dj")
        sp = 2
        pro = (len(rows) + sp - 1) // sp
        rh = (H - 56 - 34) / pro
        cw = (W - 24) / sp
        f_name, f_was, f_mehr = (SCHRIFT, 10, "bold"), (SCHRIFT, 10), (SCHRIFT, 7)
        nb = max(textpassen.breite(cv, r["taste_name"], f_name) for r in rows) + 14 if rows else 60
        for i, r in enumerate(rows):
            x0, y0 = 12 + (i // pro) * cw, 56 + (i % pro) * rh
            x1, y1 = x0 + cw - 3, y0 + rh - 2
            mehr = " · ".join(x for x in ((f"ALT: {r['alt']}" if r["alt"] else ""),
                                          (f"halten: {r['halten']}" if r["halten"] else "")) if x)
            farbe = GOLD if r["geaendert"] else None
            self.rrect(x0 + 3, y0 + 2, x1, y1, 10, fill=CARD, outline=farbe or LINIE, width=2 if farbe else 1)
            zwei = mehr and rh >= textpassen.zeilenhoehe(cv, f_was) + textpassen.zeilenhoehe(cv, f_mehr) + 2
            ym = (y0 + 2 + y1) / 2
            yt = ym - textpassen.zeilenhoehe(cv, f_mehr) / 2 if zwei else ym
            cv.create_text(x0 + 12, yt, anchor="w", text=r["taste_name"], font=f_name, fill=GOLD2)
            rest = x1 - (x0 + 12 + nb) - 8
            cv.create_text(x0 + 12 + nb, yt, anchor="w", text=textpassen.kuerzen(cv, "→  " + r["kurz"], rest, f_was),
                           font=f_was, fill=CHAMP)
            if zwei:
                cv.create_text(x0 + 12 + nb, yt + textpassen.zeilenhoehe(cv, f_was) / 2 + 1, anchor="nw", font=f_mehr, fill=TX2,
                               text=textpassen.kuerzen(cv, mehr, rest, f_mehr))
            self.hits.append((x0 + 3, y0 + 2, x1, y1, "tf:" + r["funktion"]))
        cv.create_text(18, H - 26, anchor="w", font=(SCHRIFT, 8), fill=TX2,
                       text=textpassen.kuerzen(cv, "Antippen → neue Taste wählen · die zwei Tasten tauschen · BACK bleibt immer BACK",
                                               W - 36, (SCHRIFT, 8)))

    def zeichnen_tastenwahl(self):
        cv, W, H = self.cv, self.W, self.H
        f = self.tasten_wahl
        kurz = tb.FUNKTIONEN["dj"].get(f, ("",))[0]
        tf_, tt, _ = textpassen.einpassen(cv, f"„{kurz}“ auf welche Taste?", W - 200, 40, (SCHRIFT, 16, "bold"), kleinste=10,
                                          max_zeilen=2)
        cv.create_text(18, 26, anchor="w", text=tt, font=tf_, fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "tasten", "← Zurück", None, GOLD)
        k = tb.karte("dj")
        jetzt = tb.taste("dj", f)
        gx0, gy0, gx1, gy1 = W * 0.1, 60, W * 0.9, H - 22
        cw, ch = (gx1 - gx0) / 4, (gy1 - gy0) / 5
        for zi, zeile in enumerate(tb.LAYOUT):
            for si, phys in enumerate(zeile):
                x0, y0 = gx0 + si * cw, gy0 + zi * ch
                if phys not in k:
                    self.rrect(x0 + 3, y0 + 3, x0 + cw - 3, y0 + ch - 3, 12, fill=BG, outline=LINIE)
                    cv.create_text((2 * x0 + cw) / 2, (2 * y0 + ch) / 2, text=tb.ANZEIGE[phys] + "\nfest",
                                   font=(SCHRIFT, 9), fill=TX2, justify="center")
                    continue
                sub = tb.FUNKTIONEN["dj"].get(k[phys], ("",))[0]
                self.kachel(x0 + 3, y0 + 3, x0 + cw - 3, y0 + ch - 3, "tz:" + phys, tb.ANZEIGE.get(phys, phys), sub,
                            GOLD if phys == jetzt else None, phys == jetzt)

    def zeichnen_playlists(self):
        """Playlists aus der Bibliothek (auch die aus Bandcamp). Zwei Arten:
        „Titelliste“ – die Liste im DJ-Pult zeigt nur noch die Titel dieser Playlist (Set-Auswahl, kein Neustart);
        „Auto-DJ“ – Mixxx startet kurz neu und spielt sie selbst."""
        cv, W, H = self.cv, self.W, self.H
        liste_modus = getattr(self, "pl_modus", "liste") == "liste"
        cv.create_text(18, 26, anchor="w", text="♫ Playlist wählen" if liste_modus else "♫ Playlist", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        self.kachel(W - 400, 8, W - 178, 46, "pl-modus", "als Titelliste" if liste_modus else "Auto-DJ spielt", None, GOLD)
        if not liste_modus:
            self.kachel(W - 560, 8, W - 408, 46, "pl-zufall", "🔀 zufällig" if getattr(self, "pl_zufall", False) else "↧ der Reihe nach",
                        None, GOLD if getattr(self, "pl_zufall", False) else None)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import zentrale
            liste = zentrale.playlists()
        except Exception as e:
            liste, fehler = [], str(e)
        else:
            fehler = ""
        if not liste:
            cv.create_text(W / 2, H / 2, font=(SCHRIFT, 13), fill=TX2, width=W - 80, justify="center",
                           text=fehler or "Noch keine Playlists.\nAm PC in der Zynthian-Zentrale (" + zentrale_adresse() +
                           ") unter ♪ Musik Titel wählen → „＋ In Playlist“ – oder unter Bandcamp deine Bandcamp-Playlists holen.")
            return
        eintraege = ([{"id": "alle", "name": "Alle Titel", "anzahl": None}] if liste_modus else []) + list(liste)
        cols = 2 if len(eintraege) > 4 else 1
        pro = 10                                         # bis 11.81 waren alle weiteren Playlists einfach nicht zu sehen
        seiten = max(1, (len(eintraege) + pro - 1) // pro)
        self.pl_seite = getattr(self, "pl_seite", 0) % seiten
        teil = eintraege[self.pl_seite * pro:(self.pl_seite + 1) * pro]
        rows = 5 if seiten > 1 else max(1, min(5, (len(teil) + cols - 1) // cols))
        fuss = 40 if seiten > 1 else 0
        kw, kh = (W - 24) / cols, (H - 80 - fuss) / rows
        if seiten > 1:
            self.kachel(16, H - 22 - fuss, W - 16, H - 24, "plweiter", f"Seite {self.pl_seite + 1}/{seiten} · weiter →", None, GOLD)
        for j, e in enumerate(teil):
            x0, y0 = 12 + (j % cols) * kw, 58 + (j // cols) * kh
            if e["id"] == "alle":
                self.kachel(x0 + 4, y0 + 4, x0 + kw - 4, y0 + kh - 6, "pl-alle", "☰  Alle Titel", "Titelliste ohne Beschränkung", GOLD)
                continue
            unter = (f"{e['anzahl']} Titel · Liste zeigt nur diese" if liste_modus else f"{e['anzahl']} Titel · Mixxx startet kurz neu")
            self.kachel(x0 + 4, y0 + 4, x0 + kw - 4, y0 + kh - 6, f"pl:{e['id']}", ("♫  " if liste_modus else "▶  ") + e["name"], unter, None)

    def zeichnen_programme(self):
        """Zu den anderen Programmen auf dem Zynthian wechseln."""
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="⇄ Programme", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        da = lambda b: os.path.exists(b)  # noqa: E731
        items = [("zynthian", "🎛  Mischpult", "Instrumente, Effekte, Looper")]
        if os.path.exists(IMRES):
            items.append(("imres", "♫  Barden Beats", "Bühne & Klangwelten"))
        items.append(("bardhero", "🎸  Bard Hero", "Rhythmusspiel mit der Keytar"
                      + ("" if da("/usr/local/bin/bard-hero") else " · wird beim ersten Mal geladen (Internet)")))
        items.append(("tekk", "♬  Tekk-Maschine", "Groovebox: Tekk, Techno, Psy"
                      + ("" if da("/usr/local/bin/tekk-maschine") else " · wird beim ersten Mal geladen (Internet)")))
        cols = 2
        rows = (len(items) + 1) // 2
        kw, kh = (W - 24) / cols, (H - 70) / rows
        for j, (key, t, sub) in enumerate(items):
            x0, y0 = 12 + (j % cols) * kw, 58 + (j // cols) * kh
            self.kachel(x0 + 4, y0 + 4, x0 + kw - 4, y0 + kh - 8, key, t, sub, GOLD if j == 0 else None)

    def zeichnen_updates(self):
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="⬇ Updates", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        items = [("update-zynsimple", "ZynSimple aktualisieren", "wechselt zum Zynthian und zeigt den Fortschritt"),
                 ("update-zynthian", "Zynthian aktualisieren", "das offizielle System-Update")]
        if os.path.exists(IMRES):
            items.append(("update-barden", "Barden Beats aktualisieren", "läuft im Hintergrund weiter"))
        kw = (W - 24) / len(items)
        for j, (key, t, sub) in enumerate(items):
            self.kachel(12 + j * kw + 4, 70, 12 + (j + 1) * kw - 4, H - 20, key, t, sub, GOLD if j == 0 else None)

    # ------------------------------------------------------------------
    # ⚙ Einstellungen: eine flache, blätterbare Liste mit Überschriften (Inhalt: dj_einstellungen.ZEILEN)
    def zurueck(self):
        """Eine Ebene zurück: aus einer Unterseite der Einstellungen in die Einstellungen, sonst zur Startseite."""
        if self.seite == "wlanpw":
            self.wl_tast = None
            self.seite = "wlan"
        elif self.seite in UNTERSEITEN and getattr(self, "aus_einst", False):
            self.seite = "einstellungen"
        else:
            self.seite = "start"
            self.aus_einst = False
        self.fokus = 0
        self.zeichnen()

    def e_eintraege(self):
        """Wählbare Zeilen: (schluessel, gruppe, text, erklaerung, werte, wann) – oben „Übernehmen“, wenn etwas wartet."""
        z = []
        if dje.offen():
            z.append(("uebernehmen", "Wartet auf Übernehmen", "↻  Übernehmen – DJ-Pult neu laden",
                      "Mixxx startet kurz neu (etwa 20 s), die Musik bleibt in der Bibliothek", None, "aktion"))
        return z + [r[:6] for r in dje.ZEILEN]

    def zeichnen_einstellungen(self):
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="⚙ Einstellungen", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        meldung = getattr(self, "e_meldung", None)
        if meldung and meldung[1] > time.monotonic():
            mx = 18 + textpassen.breite(cv, "⚙ Einstellungen", (SCHRIFT, 18, "bold")) + 16
            cv.create_text(mx, 26, anchor="w", text=textpassen.passend(cv, meldung[0], W - 182 - mx, (SCHRIFT, 10, "bold"), 2),
                           font=(SCHRIFT, 10, "bold"), fill=GRUEN)
        eintr = self.e_eintraege()
        self.e_index = max(0, min(getattr(self, "e_index", 0), len(eintr) - 1))
        einst, cfg = dje._einst(), dje._mixxx_cfg()
        # Inhalt mit Überschriften auslegen (Koordinaten im Inhalt, dann verschieben)
        KOPF, ZEILE = 24, 46
        teile, y, gruppe = [], 0, None
        for i, e in enumerate(eintr):
            if e[1] != gruppe:
                gruppe = e[1]
                teile.append(("kopf", y, y + KOPF, gruppe, i))
                y += KOPF
            teile.append(("zeile", y, y + ZEILE, e, i))
            y += ZEILE
        oben, unten = 56, H - 22
        hoehe = unten - oben
        sx = W - 52                                      # rechts: Leiste zum Blättern
        sel = next(t for t in teile if t[0] == "zeile" and t[4] == self.e_index)
        kopf_davor = next((t for t in teile if t[0] == "kopf" and t[2] == sel[1]), None)
        anfang = kopf_davor[1] if kopf_davor else sel[1]
        scroll = getattr(self, "e_scroll", 0)
        if anfang < scroll:
            scroll = anfang
        if sel[2] > scroll + hoehe:
            scroll = sel[2] - hoehe
        scroll = max(0, min(scroll, max(0, y - hoehe)))
        self.e_scroll = scroll
        for art, y0, y1, inhalt, i in teile:
            if y0 < scroll or y1 > scroll + hoehe:
                continue
            yy0, yy1 = oben + y0 - scroll, oben + y1 - scroll
            if art == "kopf":
                cv.create_text(18, yy0 + KOPF / 2 + 2, anchor="w", text=inhalt.upper(), font=(SCHRIFT, 9, "bold"),
                               fill=ROT if i == 0 and inhalt.startswith("Wartet") else TX2)
                cv.create_line(18 + textpassen.breite(cv, inhalt.upper(), (SCHRIFT, 9, "bold")) + 14, yy0 + KOPF / 2 + 2, sx - 8, yy0 + KOPF / 2 + 2, fill=LINIE)
                continue
            key, _, text, erkl, werte, wann = inhalt
            gewaehlt = i == self.e_index
            self.rrect(12, yy0 + 2, sx - 6, yy1 - 2, 10, fill=CARD2 if gewaehlt else CARD,
                       outline=GOLD2 if gewaehlt else LINIE, width=3 if gewaehlt else 1)
            farbe = ROT if key == "uebernehmen" else (GOLD if gewaehlt else CHAMP)
            wx0, wx1 = sx - 250, sx - 14
            tb_ = wx0 - 26 - 22                          # Platz links vom Wert (dort steht ggf. noch ↻)
            cv.create_text(26, yy0 + 15, anchor="w", text=textpassen.kuerzen(cv, text, tb_, (SCHRIFT, 11, "bold")),
                           font=(SCHRIFT, 11, "bold"), fill=farbe)
            cv.create_text(26, yy0 + 32, anchor="w", text=textpassen.kuerzen(cv, erkl, tb_, (SCHRIFT, 8)), font=(SCHRIFT, 8),
                           fill=TX2)
            if werte:
                wert = dje.anzeige(key, einst, cfg)
                gr = GRUEN if wert in ("an",) else (TX2 if wert == "aus" else GOLD)
                self.rrect(wx0, yy0 + 8, wx1, yy1 - 8, 8, fill=BG, outline=gr if gewaehlt else LINIE, width=1)
                cv.create_text(wx0 + 16, (yy0 + yy1) / 2, text="◀", font=(SCHRIFT, 10), fill=GOLD if gewaehlt else TX2)
                cv.create_text(wx1 - 16, (yy0 + yy1) / 2, text="▶", font=(SCHRIFT, 10), fill=GOLD if gewaehlt else TX2)
                cv.create_text((wx0 + wx1) / 2, (yy0 + yy1) / 2, text=textpassen.kuerzen(cv, wert, wx1 - wx0 - 64, (SCHRIFT, 11, "bold")),
                               font=(SCHRIFT, 11, "bold"), fill=gr)
                if wann == "neustart" and key in dje.offen():
                    cv.create_text(wx0 - 8, (yy0 + yy1) / 2, anchor="e", text="↻", font=(SCHRIFT, 12, "bold"), fill=ROT)
                self.hits.append((wx0, yy0, wx0 + 40, yy1, "el:" + key))      # ◀ antippen = voriger Wert
            else:
                cv.create_text(wx1, (yy0 + yy1) / 2, anchor="e", text="öffnen  ›" if key != "uebernehmen" else "tippen  ›",
                               font=(SCHRIFT, 11, "bold"), fill=GOLD if gewaehlt else TX2)
            self.hits.append((12, yy0, sx - 6, yy1, "e:" + key))
        # Blätter-Leiste rechts: ▲ ▼ und wo man gerade ist
        self.kachel(sx, oben, W - 12, oben + 56, "e-hoch", "▲", None, GOLD if scroll > 0 else None)
        self.kachel(sx, unten - 56, W - 12, unten, "e-runter", "▼", None, GOLD if scroll + hoehe < y else None)
        if y > hoehe:
            bahn0, bahn1 = oben + 64, unten - 64
            a = bahn0 + (bahn1 - bahn0) * scroll / y
            b = bahn0 + (bahn1 - bahn0) * min(1, (scroll + hoehe) / y)
            cv.create_line((sx + W - 12) / 2, bahn0, (sx + W - 12) / 2, bahn1, fill=LINIE, width=4)
            cv.create_line((sx + W - 12) / 2, a, (sx + W - 12) / 2, b, fill=GOLD, width=4)

    def e_taste(self, ev):
        eintr = self.e_eintraege()
        i = getattr(self, "e_index", 0)
        if ev.startswith("DREH:") or ev in ("UP", "DOWN"):
            try:
                schritt = (1 if int(ev[5:]) > 0 else -1) if ev.startswith("DREH:") else (1 if ev == "DOWN" else -1)
            except ValueError:
                return
            self.e_index = max(0, min(len(eintr) - 1, i + schritt))
            self.zeichnen()
        elif ev in ("LEFT", "RIGHT", "SEL"):
            key, werte = eintr[min(i, len(eintr) - 1)][0], eintr[min(i, len(eintr) - 1)][4]
            if werte:
                self.e_aendern(key, -1 if ev == "LEFT" else 1)
            elif ev != "LEFT":
                self.ausloesen("e:" + key)

    def e_aendern(self, key, schritt):
        """Wert umschalten, speichern – und was sofort wirkt, gleich an Mixxx schicken."""
        try:
            neu, wann = dje.weiter(key, schritt)
        except Exception as e:
            print("DJ-Menü: Einstellung:", e, file=sys.stderr)
            return
        if key == "dj_ansicht":
            an_mixxx(118, 1 if neu == "pult" else 0)
        cc = dje.live_befehl(key, neu)
        if cc is not None:
            an_mixxx(124, cc)
        text = dje.zeile(key)[2] + ": " + dje.anzeige(key)
        self.e_meldung = (text + (" · gilt sofort" if wann == "sofort" else " · wirkt nach ↻ Übernehmen"),
                          time.monotonic() + 4)
        self.root.after(4100, lambda: self.seite == "einstellungen" and self.zeichnen())
        self.zeichnen()

    def zeichnen_doppelte(self):
        """Doppelte Titel finden und löschen – Übersicht, Suche, Stem-Wahl, Löschen (zweimal tippen)."""
        cv, W, H = self.cv, self.W, self.H
        cv.create_text(18, 26, anchor="w", text="⧉ Doppelte Titel", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        st = dup_stand() or {}
        erg = dup_letztes()
        zeilen = []
        if st.get("laeuft"):
            kopf, farbe = f"🔍 Suche läuft … {st.get('prozent', 0)} %  ·  {st.get('schritt', '')}", GOLD
        elif st.get("fehler"):
            kopf, farbe = "✕ Suche ging schief: " + st["fehler"], ROT
        elif erg:
            weg, geist = erg.get("weg_dateien", 0), len(erg.get("geister", []))
            kopf = (f"Gesucht am {time.strftime('%d.%m. %H:%M', time.localtime(erg.get('zeit', 0)))} · "
                    f"{erg.get('dateien', 0)} Dateien geprüft")
            farbe = GOLD if (weg or geist) else GRUEN
            zeilen.append((("1 doppelte Datei" if weg == 1 else f"{weg} doppelte Dateien") + (f" · {erg.get('frei_bytes', 0) / 1e6:.0f} MB frei nach dem Löschen" if weg else ""),
                           CHAMP if weg else TX2))
            zeilen.append((f"{geist} Einträge ohne Datei (in Mixxx „nicht gefunden“)", CHAMP if geist else TX2))
            sp = erg.get("stem_paare", [])
            zeilen.append((f"{len(sp)} Titel gibt es auch als Stem-Fassung", CHAMP if sp else TX2))
            if erg.get("aehnlich"):
                zeilen.append((f"{len(erg['aehnlich'])} ähnliche Titel (z. B. MP3 und FLAC) – bleiben; einzeln wählen am PC "
                               "in der Zentrale", TX2))
            for g in erg.get("gruppen", [])[:3]:
                zeilen.append(("   behalten: " + g["behalten"] + "   ·   weg: " + ", ".join(g["weg"][:2]), TX2))
        else:
            kopf, farbe = "Noch nicht gesucht – „Neu suchen“ tippen (dauert je nach Bibliothek 1–10 Minuten)", GOLD
        ergebnis = dup_ergebnis(alter=6 * 3600)
        y = 58
        if ergebnis:
            cv.create_text(18, y + 10, anchor="w", text="Zuletzt aufgeräumt: " + ergebnis, font=(SCHRIFT, 10, "bold"),
                           fill=GRUEN if ergebnis.startswith("✓") else ROT, width=W - 36)
            y += 26
        self.rrect(12, y, W - 12, y + 30 + 19 * len(zeilen), 10, fill=CARD, outline=farbe, width=2)
        cv.create_text(26, y + 16, anchor="w", text=textpassen.kuerzen(cv, kopf, W - 52, (SCHRIFT, 11, "bold")),
                       font=(SCHRIFT, 11, "bold"), fill=farbe)
        for k, (t, f_) in enumerate(zeilen):
            fz = (SCHRIFT, 9 if t.startswith("   ") else 10)
            cv.create_text(26, y + 40 + 19 * k, anchor="w", text=textpassen.kuerzen(cv, t, W - 52, fz), font=fz, fill=f_)
        # unten drei große Kacheln
        wahl = getattr(self, "dup_stem", None)
        stem_text = {None: "nicht anfassen", "stem": "Stem-Fassung behalten", "original": "Original behalten"}[wahl]
        stem_sub = {None: "Titel und Stem-Datei bleiben beide",
                    "stem": "das Original geht · wenig Platz gespart, Spuren bleiben",
                    "original": "die Stem-Datei geht · viel Platz gespart, Spuren weg"}[wahl]
        nichts = not erg or not (erg.get("weg_dateien") or erg.get("geister") or (wahl and erg.get("stem_paare")))
        kw = (W - 24) / 3
        y0, y1 = H - 150, H - 28
        self.kachel(12 + 4, y0, 12 + kw - 4, y1, "dup-suchen", "🔍  Neu suchen",
                    "läuft im Hintergrund, auch während Musik spielt", GOLD, not erg)
        self.kachel(12 + kw + 4, y0, 12 + 2 * kw - 4, y1, "dup-stem", "Titel + Stems: " + stem_text, stem_sub,
                    GOLD if wahl else None)
        self.kachel(12 + 2 * kw + 4, y0, W - 16, y1, "dup-weg", "🗑  Doppelte löschen",
                    "nichts zu löschen" if nichts else "Mixxx lädt dafür kurz neu · ähnliche Titel bleiben",
                    None if nichts else ROT, not nichts)

    # ------------------------------------------------------------------
    # 📁 Ordner: Interpret ▸ Album ▸ Titel (dj/ordner.py). Ordner sind zu, „▾ Alle aufklappen“ klappt alles auf.
    O_ZEILE = 40

    def o_laden_daten(self):
        if getattr(self, "o_daten", None) is None:
            try:
                self.o_daten = ordner.laden_daten()
            except Exception as e:
                print("DJ-Menü: Ordner:", e, file=sys.stderr)
                self.o_daten = []
            st = ordner.stand_lesen()
            namen_k = {k["name"] for k in self.o_daten}
            self.o_offen_k = {n for n in st.get("offen_k", []) if n in namen_k}
            self.o_offen_a = {tuple(x) for x in st.get("offen_a", []) if isinstance(x, list) and len(x) == 2}
            self.o_alle = False
            self.o_index = 0
            self.o_scroll = 0
            try:
                self.o_schreibweise = dje.wert("dj_mx_tonart") or "Lancelot"
            except Exception:
                self.o_schreibweise = "Lancelot"
            ziel = st.get("auswahl")
            if ziel:                                    # wieder dort, wo man zuletzt war
                for i, z in enumerate(self.o_zeilen()):
                    if list(self.o_schluessel(z)) == list(ziel):
                        self.o_index = i
                        break
        return self.o_daten

    def o_zeilen(self):
        """Sichtbare Zeilen: ("k", ki) Interpret · ("a", ki, ai) Album · ("t", ki, ai, ti) Titel"""
        z = []
        for ki, k in enumerate(self.o_daten or []):
            z.append(("k", ki))
            if self.o_alle or k["name"] in self.o_offen_k:
                for ai, a in enumerate(k["alben"]):
                    z.append(("a", ki, ai))
                    if self.o_alle or (k["name"], a["name"]) in self.o_offen_a:
                        z.extend(("t", ki, ai, ti) for ti in range(len(a["titel"])))
        return z

    def o_schluessel(self, z):
        k = self.o_daten[z[1]]
        if z[0] == "k":
            return (k["name"],)
        a = k["alben"][z[2]]
        if z[0] == "a":
            return (k["name"], a["name"])
        return (k["name"], a["name"], a["titel"][z[3]]["id"])

    def o_ist_offen(self, z):
        k = self.o_daten[z[1]]
        if self.o_alle:
            return True
        if z[0] == "k":
            return k["name"] in self.o_offen_k
        if z[0] == "a":
            return (k["name"], k["alben"][z[2]]["name"]) in self.o_offen_a
        return False

    def o_merken(self):
        try:
            zeilen = self.o_zeilen()
            ausw = list(self.o_schluessel(zeilen[self.o_index])) if zeilen else None
        except Exception:
            ausw = None
        ordner.stand_merken({"offen_k": sorted(self.o_offen_k), "offen_a": [list(x) for x in sorted(self.o_offen_a)],
                             "auswahl": ausw})

    def zeichnen_ordner(self):
        cv, W, H = self.cv, self.W, self.H
        daten = self.o_laden_daten()
        cv.create_text(18, 26, anchor="w", text="📁 Ordner", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 520, 8, W - 352, 46, "o-alle", "▸ Alle zuklappen" if self.o_alle else "▾ Alle aufklappen", None, GOLD)
        self.kachel(W - 344, 8, W - 178, 46, "o-liste", "▤ Ganze Liste", None, None)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        oben, unten, rechts = 56, H - 22, W - 46
        if not daten:
            cv.create_text(W / 2, H / 2, text="Noch keine Musik in der Bibliothek", font=(SCHRIFT, 14, "bold"), fill=TX2)
            return
        zeilen = self.o_zeilen()
        self.o_index = max(0, min(self.o_index, len(zeilen) - 1))
        sichtbar = max(1, (unten - oben) // self.O_ZEILE)
        if self.o_index < self.o_scroll:
            self.o_scroll = self.o_index
        elif self.o_index >= self.o_scroll + sichtbar:
            self.o_scroll = self.o_index - sichtbar + 1
        self.o_scroll = max(0, min(self.o_scroll, max(0, len(zeilen) - sichtbar)))
        for n, z in enumerate(zeilen[self.o_scroll:self.o_scroll + sichtbar]):
            i = self.o_scroll + n
            y0 = oben + n * self.O_ZEILE
            y1 = y0 + self.O_ZEILE - 3
            gew = i == self.o_index
            k = daten[z[1]]
            einzug = {"k": 0, "a": 26, "t": 52}[z[0]]
            self.rrect(12 + einzug, y0, rechts - 6, y1, 9, fill=CARD2 if gew else (CARD if z[0] != "t" else BG),
                       outline=GOLD2 if gew else LINIE, width=3 if gew else 1)
            ym = (y0 + y1) / 2
            if z[0] == "k":
                n_t = sum(len(a["titel"]) for a in k["alben"])
                self.o_text(26, ym, ("▾  " if self.o_ist_offen(z) else "▸  ") + k["name"], rechts - 220, (SCHRIFT, 12, "bold"), gew)
                cv.create_text(rechts - 18, ym, anchor="e", font=(SCHRIFT, 9), fill=TX2,
                               text=(f"{len(k['alben'])} Alben · " if len(k["alben"]) > 1 else "") + f"{n_t} Titel")
            elif z[0] == "a":
                a = k["alben"][z[2]]
                self.o_text(26 + einzug, ym, ("▾  " if self.o_ist_offen(z) else "▸  ") + a["name"], rechts - 160 - einzug,
                            (SCHRIFT, 11, "bold"), gew)
                cv.create_text(rechts - 18, ym, anchor="e", font=(SCHRIFT, 9), fill=TX2, text=f"{len(a['titel'])} Titel")
            else:
                t = k["alben"][z[2]]["titel"][z[3]]
                bpm = f"{t['bpm']:.0f}" if t["bpm"] else "–"
                ton = ordner.tonart(t["key_id"], self.o_schreibweise) or "–"
                self.o_text(26 + einzug, ym, t["titel"], rechts - 270 - einzug, (SCHRIFT, 10, "bold" if gew else "normal"), gew)
                cv.create_text(rechts - 196, ym, anchor="e", text=bpm, font=(SCHRIFT, 10, "bold"), fill=CHAMP)
                cv.create_text(rechts - 140, ym, anchor="e", text=ton, font=(SCHRIFT, 10, "bold"), fill=GRUEN)
                for j, (d, txt) in enumerate(((1, "◀ A"), (2, "B ▶"))):
                    bx0 = rechts - 124 + j * 56
                    self.rrect(bx0, y0 + 5, bx0 + 50, y1 - 5, 7, fill=CARD, outline=GOLD if gew else LINIE, width=1)
                    cv.create_text(bx0 + 25, ym, text=txt, font=(SCHRIFT, 9, "bold"), fill=GOLD)
                    self.hits.append((bx0, y0, bx0 + 50, y1, f"o-laden:{d}:{i}"))
            self.hits.append((12 + einzug, y0, rechts - 6, y1, f"o:{i}"))
        # A–Z rechts: tippen = zum ersten Interpreten mit diesem Buchstaben
        buchst = []
        for k in daten:
            b = ordner.buchstabe(k["name"])
            if b not in buchst:
                buchst.append(b)
        h = (unten - oben) / len(buchst)
        for j, b in enumerate(buchst):
            yy = oben + j * h
            cv.create_text(W - 24, yy + h / 2, text=b, font=(SCHRIFT, 9 if h < 16 else 11, "bold"), fill=GOLD)
            self.hits.append((W - 44, int(yy), W - 4, int(yy + h), "o-bst:" + b))

    def o_text(self, x, ym, text, br, font, gew):
        """Name in einer Zeile der Ordner-Liste: lange Namen kleiner, dann zweizeilig, dann mit … – nie über den Rand der Zeile."""
        f, t, _ = textpassen.einpassen(self.cv, text, br, self.O_ZEILE - 7, font, kleinste=8, max_zeilen=2)
        self.cv.create_text(x, ym, anchor="w", text=t, font=f, fill=GOLD if gew else CHAMP)

    def o_bewegen(self, schritt):
        zeilen = self.o_zeilen() if getattr(self, "o_daten", None) is not None else []
        if not zeilen:
            return False
        neu = max(0, min(len(zeilen) - 1, self.o_index + schritt))
        if neu == self.o_index:
            return False
        self.o_index = neu
        self.zeichnen()
        return True

    def o_auf_zu(self, i, auf=None):
        """Ordner in Zeile i auf-/zuklappen. Ein Interpret mit nur einem Album öffnet das Album gleich mit."""
        z = self.o_zeilen()[i]
        ziel = self.o_schluessel(z)
        k = self.o_daten[z[1]]
        if self.o_alle:                                 # aus „alles offen“ heraus: ab jetzt einzeln
            self.o_alle = False
            self.o_offen_k = {x["name"] for x in self.o_daten}
            self.o_offen_a = {(x["name"], a["name"]) for x in self.o_daten for a in x["alben"]}
        if z[0] == "k":
            if auf is None:
                auf = k["name"] not in self.o_offen_k
            if auf:
                self.o_offen_k.add(k["name"])
                if len(k["alben"]) == 1:
                    self.o_offen_a.add((k["name"], k["alben"][0]["name"]))
            else:
                self.o_offen_k.discard(k["name"])
        elif z[0] == "a":
            sch = (k["name"], k["alben"][z[2]]["name"])
            if auf is None:
                auf = sch not in self.o_offen_a
            if auf:
                self.o_offen_a.add(sch)
            else:
                self.o_offen_a.discard(sch)
        self.o_index = next((j for j, x in enumerate(self.o_zeilen()) if self.o_schluessel(x) == ziel), 0)

    def o_eltern(self, i):
        """Index der übergeordneten Zeile (Album → Interpret, Titel → Album)."""
        zeilen = self.o_zeilen()
        z = zeilen[i]
        for j in range(i - 1, -1, -1):
            x = zeilen[j]
            if (z[0] == "t" and x[0] == "a" and x[1:3] == z[1:3]) or (z[0] == "a" and x[0] == "k" and x[1] == z[1]):
                return j
        return i

    def o_laden(self, i, deck):
        """Titel in Zeile i laden (1 A, 2 B, 3 freies Deck): Menü zu, ordner.py tippt in Mixxx' Suche und lädt."""
        z = self.o_zeilen()[i]
        album = self.o_daten[z[1]]["alben"][z[2]]
        t = album["titel"][z[3]]
        self.o_index = i
        self.o_merken()
        self.cv.delete("all")
        self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center", width=self.W - 60,
                            text=f"{t['titel']}\n→ {'Deck A' if deck == 1 else 'Deck B' if deck == 2 else 'freies Deck'}")
        self.root.update()
        losgeloest(["laden", str(t["id"]), str(deck)] + [str(x["id"]) for x in album["titel"]])
        self.root.after(300, self.schliessen)

    def o_taste(self, ev):
        """Tasten auf der Ordner-Seite. False = Menü ist jetzt zu."""
        zeilen = self.o_zeilen() if getattr(self, "o_daten", None) is not None else []
        if ev == "BACK":
            if not zeilen:
                self.schliessen()
                return False
            z = zeilen[self.o_index]
            if z[0] == "k" and not self.o_ist_offen(z):
                self.schliessen()                       # ein geschlossener Interpret: Menü zu (wie überall BACK)
                return False
            j = self.o_index if (z[0] != "t" and self.o_ist_offen(z)) else self.o_eltern(self.o_index)
            self.o_index = j
            self.o_auf_zu(j, False)                     # eine Ebene hoch und den Ordner schließen
            self.zeichnen()
            return True
        if not zeilen:
            return True
        if ev.startswith("DREH:"):
            try:
                n = int(ev[5:])
            except ValueError:
                return True
            self.o_bewegen(n if abs(n) < 3 else n * 3)  # schnell gedreht: große Schritte
            return True
        if ev in ("UP", "DOWN"):
            self.o_bewegen(1 if ev == "DOWN" else -1)
            return True
        z = zeilen[self.o_index]
        if z[0] == "t":
            self.o_laden(self.o_index, {"LEFT": 1, "RIGHT": 2, "SEL": 3}[ev])
            return False
        offen = self.o_ist_offen(z)
        if ev == "SEL":
            self.o_auf_zu(self.o_index)
        elif ev == "RIGHT":
            if offen:
                self.o_bewegen(1)                       # schon offen: hinein
                return True
            self.o_auf_zu(self.o_index, True)
        elif ev == "LEFT":
            if offen:
                self.o_auf_zu(self.o_index, False)
            elif z[0] == "k":                           # ganz oben und schon zu: alle Ordner zu
                self.o_alle = False
                self.o_offen_k, self.o_offen_a = set(), set()
                self.o_index = next((j for j, x in enumerate(self.o_zeilen()) if x == ("k", z[1])), 0)
            elif z[0] == "a":
                j = self.o_eltern(self.o_index)
                self.o_index = j
                self.o_auf_zu(j, False)
        self.zeichnen()
        return True

    def o_ausloesen(self, key):
        """Antippen auf der Ordner-Seite. True = erledigt."""
        if key == "ordner":
            self.seite = "ordner"
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("o:"):                      # Zeile antippen: Ordner auf/zu, Titel wählen
            i = int(key[2:])
            z = self.o_zeilen()[i]
            if z[0] == "t" and self.o_index == i:
                self.o_laden(i, 3)                      # gewählten Titel nochmal antippen = ins freie Deck
                return True
            self.o_index = i
            if z[0] != "t":
                self.o_auf_zu(i)
            self.zeichnen()
        elif key.startswith("o-laden:"):
            _, d, i = key.split(":")
            self.o_laden(int(i), int(d))
        elif key == "o-alle":
            zeilen = self.o_zeilen()
            ziel = self.o_schluessel(zeilen[min(self.o_index, len(zeilen) - 1)])[:1] if zeilen else None
            self.o_alle = not self.o_alle
            if not self.o_alle:                         # alles zu: nur die Interpreten, Auswahl bleibt beim Interpreten
                self.o_offen_k, self.o_offen_a = set(), set()
                self.o_index = next((j for j, x in enumerate(self.o_zeilen()) if self.o_schluessel(x) == ziel), 0)
            self.zeichnen()
        elif key == "o-liste":                          # Suche leeren: wieder alle Titel in Mixxx' Liste
            losgeloest(["alle"])
            self.schliessen()
        elif key.startswith("o-bst:"):
            b = key[6:]
            for j, z in enumerate(self.o_zeilen()):
                if z[0] == "k" and ordner.buchstabe(self.o_daten[z[1]]["name"]) == b:
                    self.o_index = j
                    self.o_scroll = j
                    break
            self.zeichnen()
        else:
            return False
        return True

    # ---------- 🎯 Passt als Nächstes ----------
    def n_daten(self, neu=False):
        if neu or getattr(self, "n_erg", None) is None:
            try:
                self.n_erg = naechster.liste()
            except Exception as e:
                print("DJ-Menü: Passt als Nächstes:", e, file=sys.stderr)
                self.n_erg = {"bezug": None, "titel": [], "grund": "geht gerade nicht"}
            self.n_index = 0
            self.n_scroll = 0
        return self.n_erg

    def zeichnen_naechster(self):
        cv, W, H = self.cv, self.W, self.H
        d = self.n_daten()
        cv.create_text(18, 26, anchor="w", text="🎯 Passt als Nächstes", font=(SCHRIFT, 18, "bold"), fill=GOLD)
        self.kachel(W - 170, 8, W - 12, 46, "zurueck", "← Zurück", None, GOLD)
        b = d.get("bezug")
        if b:
            zu = f"zu: {b['artist'] + ' – ' if b['artist'] else ''}{b['titel']} · {naechster.camelot_text(b['key_id'])} · {b['bpm']:.0f} BPM"
            cv.create_text(18, 58, anchor="w", font=(SCHRIFT, 10), fill=TX2, text=textpassen.kuerzen(cv, zu, W - 200, (SCHRIFT, 10)))
        titel = d.get("titel") or []
        if not titel:
            cv.create_text(W / 2, H / 2, text=d.get("grund") or "Nichts gefunden", font=(SCHRIFT, 13, "bold"), fill=TX2,
                           width=W - 80, justify="center")
            return
        oben, unten, rechts = 74, H - 22, W - 12
        zh = self.O_ZEILE
        self.n_index = max(0, min(self.n_index, len(titel) - 1))
        sichtbar = max(1, (unten - oben) // zh)
        if self.n_index < self.n_scroll:
            self.n_scroll = self.n_index
        elif self.n_index >= self.n_scroll + sichtbar:
            self.n_scroll = self.n_index - sichtbar + 1
        for n, t in enumerate(titel[self.n_scroll:self.n_scroll + sichtbar]):
            i = self.n_scroll + n
            y0 = oben + n * zh
            y1 = y0 + zh - 3
            ym = (y0 + y1) / 2
            gew = i == self.n_index
            self.rrect(12, y0, rechts, y1, 9, fill=CARD2 if gew else CARD, outline=GOLD2 if gew else LINIE, width=3 if gew else 1)
            name = (t["artist"] + " – " if t["artist"] else "") + t["titel"]
            cv.create_text(24, ym - 7, anchor="w", font=(SCHRIFT, 10, "bold" if gew else "normal"), fill=GOLD if gew else CHAMP,
                           text=textpassen.kuerzen(cv, name, rechts - 24 - 190, (SCHRIFT, 10, "bold")))
            cv.create_text(24, ym + 9, anchor="w", font=(SCHRIFT, 8), fill=TX2 if "schon gespielt" in t["grund"] else GRUEN,
                           text=textpassen.kuerzen(cv, t["grund"], rechts - 24 - 190, (SCHRIFT, 8)))
            for j, (deck, txt) in enumerate(((1, "◀ A"), (2, "B ▶"))):
                bx0 = rechts - 124 + j * 58
                self.rrect(bx0, y0 + 5, bx0 + 52, y1 - 5, 7, fill=CARD, outline=GOLD if gew else LINIE, width=1)
                cv.create_text(bx0 + 26, ym, text=txt, font=(SCHRIFT, 9, "bold"), fill=GOLD)
                self.hits.append((bx0, y0, bx0 + 52, y1, f"n-laden:{deck}:{i}"))
            self.hits.append((12, y0, rechts - 130, y1, f"n:{i}"))
        cv.create_text(W / 2, H - 10, font=(SCHRIFT, 8), fill=TX2,
                       text="▲▼ / Regler wählen · SEL = freies Deck · ◀ ▶ = Deck A / B · BACK zurück")

    def n_laden(self, i, deck):
        t = (self.n_daten().get("titel") or [])[i]
        self.cv.delete("all")
        self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center", width=self.W - 60,
                            text=f"{t['titel']}\n→ {'Deck A' if deck == 1 else 'Deck B' if deck == 2 else 'freies Deck'}")
        self.root.update()
        losgeloest(["laden", str(t["id"]), str(deck)])
        self.n_erg = None                               # nach dem Laden ist die Lage eine andere
        self.root.after(300, self.schliessen)

    def n_taste(self, ev):
        """Tasten auf „Passt als Nächstes“. False = Menü ist jetzt zu."""
        titel = self.n_daten().get("titel") or []
        if ev == "BACK":
            self.n_erg = None
            self.zurueck()
            return True
        if not titel:
            return True
        if ev.startswith("DREH:") or ev in ("UP", "DOWN"):
            try:
                n = int(ev[5:]) if ev.startswith("DREH:") else (1 if ev == "DOWN" else -1)
            except ValueError:
                return True
            neu = max(0, min(len(titel) - 1, self.n_index + n))
            if neu != self.n_index:
                self.n_index = neu
                self.zeichnen()
            return True
        self.n_laden(self.n_index, {"LEFT": 1, "RIGHT": 2, "SEL": 3}[ev])
        return False

    def n_ausloesen(self, key):
        """Antippen auf „Passt als Nächstes“. True = erledigt."""
        if key == "naechster":
            self.seite = "naechster"
            self.fokus = 0
            self.n_daten(neu=True)                      # beim Öffnen einmal rechnen (oder aus dem 60-s-Speicher)
            self.zeichnen()
        elif key.startswith("n:"):
            i = int(key[2:])
            if self.n_index == i:
                self.n_laden(i, 3)                      # gewählten nochmal antippen = ins freie Deck
                return True
            self.n_index = i
            self.zeichnen()
        elif key.startswith("n-laden:"):
            _, d, i = key.split(":")
            self.n_laden(int(i), int(d))
        else:
            return False
        return True

    def import_text(self):
        try:
            with open(IMPORT_LOG, encoding="utf-8", errors="replace") as f:
                z = [x.strip() for x in f if x.strip()]
        except OSError:
            return "Übernehmen startet …"
        letzte = z[-1] if z else ""
        if letzte.startswith("FERTIG"):
            self.import_laeuft = False
            return "✓ Musik ist auf dem Zynthian. Jetzt „USB-Stick neu einlesen“ tippen, damit Mixxx sie anzeigt."
        if letzte.startswith("FEHLER"):
            self.import_laeuft = False
            return "✕ " + letzte[7:]
        t = letzte.split(" ", 5)
        if t[0] in ("STAND", "DATEI") and len(t) >= 5 and int(t[4] or 0):
            return f"Übernehme Musik … {int(t[3]) * 100 // max(1, int(t[4]))} % · Datei {t[1]} von {t[2]}"
        return "Übernehme Musik …"

    def musik_schutz(self, key):
        """Mixxx neu starten oder das Programm wechseln bricht die Musik ab: läuft gerade welche, erst beim zweiten Tipp
        (innerhalb von 3 s) – am Display rutscht man auf der Bühne leicht auf die Nachbar-Kachel. True = jetzt ausführen."""
        if not musik_laeuft() or self.scharf.get(key, 0) > time.monotonic():
            self.scharf, self.scharf_text = {}, ""
            return True
        self.scharf, self.scharf_text = {key: time.monotonic() + 3}, "♪ Musik läuft! Nochmal tippen = abbrechen"
        self.zeichnen()
        self.root.after(3100, self.scharf_vorbei)
        return False

    def scharf_vorbei(self):
        if not any(t > time.monotonic() for t in self.scharf.values()):
            self.scharf_text = ""
        self.zeichnen()

    # ------------------------------------------------------------------
    def druck(self, ev):
        self.t0 = time.monotonic()
        for i, (x0, y0, x1, y1, key) in enumerate(self.hits):
            if x0 <= ev.x <= x1 and y0 <= ev.y <= y1:
                self.fokus = i
                self.ausloesen(key)
                return

    def ausloesen(self, key):
        if self.wlan_ausloesen(key):
            return
        if self.bt_ausloesen(key):
            return
        if self.o_ausloesen(key):
            return
        if self.n_ausloesen(key):
            return
        if key == "auflegen":
            self.schliessen()
        elif key == "einstellungen":
            self.seite = "einstellungen"
            self.aus_einst = False
            self.fokus = 0
            self.zeichnen()
        elif key in ("e-hoch", "e-runter"):
            n = len(self.e_eintraege())
            self.e_index = max(0, min(n - 1, getattr(self, "e_index", 0) + (6 if key == "e-runter" else -6)))
            self.zeichnen()
        elif key.startswith("el:"):
            self.e_index = next((i for i, e in enumerate(self.e_eintraege()) if e[0] == key[3:]), 0)
            self.e_aendern(key[3:], -1)
        elif key == "e:uebernehmen":
            self.cv.delete("all")
            if musik_laeuft():
                self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                    width=self.W - 60, text="Gerade läuft Musik – erst anhalten, dann „Übernehmen“ tippen")
                self.root.update()
                self.root.after(2200, self.zeichnen)
                return
            self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 16, "bold"), fill=GOLD, justify="center",
                                text="↻ Einstellungen werden übernommen …\nMixxx startet kurz neu")
            self.root.update()
            try:
                open(NUR_LADEN, "w").close()
            except OSError:
                pass
            ausfuehren("neu-einlesen")
            self.root.after(1500, self.schliessen)
        elif key.startswith("e:"):
            k = key[2:]
            eintr = self.e_eintraege()
            self.e_index = next((i for i, e in enumerate(eintr) if e[0] == k), 0)
            zeile = next(e for e in eintr if e[0] == k)
            if zeile[4]:
                self.e_aendern(k, 1)
            else:                                   # Sprung auf eine Detail-Seite – BACK führt hierher zurück
                self.seite = zeile[5]
                self.aus_einst = True
                self.fokus = 0
                self.zeichnen()
        elif key == "dup-suchen":
            if not (dup_stand() or {}).get("laeuft"):
                cmd = ["nice", "-n", "15", sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "duplikate.py"),
                       "suchen", DUP_STAND]
                try:
                    import shutil
                    if shutil.which("ionice"):
                        cmd = ["ionice", "-c", "3"] + cmd
                    with open(DUP_STAND, "w", encoding="utf-8") as f:
                        json.dump({"laeuft": True, "schritt": "startet …", "prozent": 0, "t": int(time.time())}, f)
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                except OSError as e:
                    print("DJ-Menü: Duplikate suchen:", e, file=sys.stderr)
            self.zeichnen()
        elif key == "dup-stem":
            reihe = [None, "stem", "original"]
            self.dup_stem = reihe[(reihe.index(getattr(self, "dup_stem", None)) + 1) % 3]
            self.zeichnen()
        elif key == "dup-weg":
            erg = dup_letztes()
            wahl = getattr(self, "dup_stem", None)
            if not erg or not (erg.get("weg_dateien") or erg.get("geister") or (wahl and erg.get("stem_paare"))):
                return
            if (dup_stand() or {}).get("laeuft"):
                return
            if self.scharf.get(key, 0) < time.monotonic():
                self.scharf = {key: time.monotonic() + 3}
                self.root.after(3100, self.zeichnen)
                self.zeichnen()
                return
            self.scharf = {}
            self.cv.delete("all")
            if musik_laeuft():
                self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                    width=self.W - 60, text="Gerade läuft Musik – erst anhalten, dann nochmal löschen")
                self.root.update()
                self.root.after(2200, self.zeichnen)
                return
            try:
                with open(DUP_AUFTRAG, "w", encoding="utf-8") as f:
                    json.dump({"stem": wahl, "t": int(time.time())}, f)
                open(NUR_LADEN, "w").close()
            except OSError as e:
                print("DJ-Menü: Duplikate löschen:", e, file=sys.stderr)
                self.zeichnen()
                return
            self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 16, "bold"), fill=GOLD, justify="center",
                                text="🗑 Doppelte Titel werden gelöscht …\nMixxx startet kurz neu, danach steht hier das Ergebnis")
            self.root.update()
            ausfuehren("neu-einlesen")
            self.root.after(1500, self.schliessen)
        elif key == "ton":
            ok = an_mixxx(115, 2)
            self.cv.delete("all")
            self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                text="↺ Alles auf normal gestellt:\nLautstärken, Filter, Höhen/Mitten/Tiefen, Spuren, Effekte"
                                if ok else "DJ-Pult antwortet nicht – läuft Mixxx?")
            self.root.update()
            self.root.after(1600, self.schliessen)
        elif key in ("auftritt", "auftritt-aus"):   # Auftritts-Modus (gilt für alle Programme) ein/aus
            try:
                dt = time.time() - os.path.getmtime("/run/zynsimple-dauertest.laeuft") < 90
            except OSError:
                dt = False
            if not dt:                          # Dauertest: nichts Dauerhaftes ändern
                try:
                    m = auftritt_modul()
                    m.setzen(False if key == "auftritt-aus" else not m.an(), von="dj-pult")   # kehrt sofort zurück
                except Exception:
                    pass
            self.zeichnen()
        elif key == "pl-zufall":
            self.pl_zufall = not getattr(self, "pl_zufall", False)
            self.zeichnen()
        elif key == "pl-modus":
            self.pl_modus = "autodj" if getattr(self, "pl_modus", "liste") == "liste" else "liste"
            self.zeichnen()
        elif key == "pl-alle" or (key.startswith("pl:") and getattr(self, "pl_modus", "liste") == "liste"):
            name = ""
            if key != "pl-alle":
                try:
                    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                    import zentrale
                    name = next((e["name"] for e in zentrale.playlists() if str(e["id"]) == key[3:]), "")
                except Exception as e:
                    print("DJ-Menü: Playlist:", e, file=sys.stderr)
            self.schliessen()                           # erst das Menü zu, dann tippt die Suche ins Mixxx-Fenster
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import bibliothek
                bibliothek.quelle_zeigen(("♫ " + name) if name else "", an_mixxx)
            except Exception as e:
                print("DJ-Menü: Titelliste:", e, file=sys.stderr)
            return
        elif key == "plweiter":
            self.pl_seite = getattr(self, "pl_seite", 0) + 1
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("pl:"):
            if not self.musik_schutz(key):
                return
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import zentrale
                os.makedirs(zentrale.DATEN, exist_ok=True)
                with open(zentrale.AUTODJ_START, "w", encoding="utf-8") as f:
                    json.dump({"playlist": int(key[3:]), "zufall": getattr(self, "pl_zufall", False), "t": int(time.time())}, f)
            except Exception as e:
                print("DJ-Menü: Playlist:", e, file=sys.stderr)
            self.cv.delete("all")
            self.cv.create_text(self.W / 2, self.H / 2, text="♫ Playlist wird geladen …\nMixxx startet gleich neu, dann spielt Auto-DJ",
                                font=(SCHRIFT, 16, "bold"), fill=GOLD, justify="center")
            self.root.update()
            ausfuehren("neu-einlesen")
            self.root.after(1500, self.schliessen)
        elif key in ("hilfe", "updates", "regler", "programme", "playlists"):
            self.seite = key
            self.fokus = 0
            self.zeichnen()
        elif key == "handpan":
            an = not handpan_an()
            try:
                handpan_setzen(an)
            except OSError as e:
                print("DJ-Menü: Handpan:", e, file=sys.stderr)
            self.cv.delete("all")
            if musik_laeuft():
                text = (f"◎ Handpan-Eingang {'an' if an else 'aus'}\n"
                        "gilt beim nächsten Start des DJ-Pults – gerade läuft Musik, die wird nicht unterbrochen")
                self.cv.create_text(self.W / 2, self.H / 2, text=text, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                    width=self.W - 60)
                self.root.update()
                self.root.after(2500, self.zeichnen)
            else:
                self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 16, "bold"), fill=GOLD, justify="center",
                                    text=f"◎ Handpan-Eingang {'an' if an else 'aus'}\nMixxx startet kurz neu")
                self.root.update()
                ausfuehren("neu-einlesen")
                self.root.after(1500, self.schliessen)
        elif key == "nacht":
            self.seite = "nachtwahl"
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("nacht:"):
            wahl = key[6:]
            try:
                if wahl in ("bpm", "alles"):
                    with open(NACHT_WAHL, "w", encoding="utf-8") as f:
                        f.write(wahl)
                elif os.path.exists(NACHT_WAHL):
                    os.remove(NACHT_WAHL)
            except OSError as e:
                print("DJ-Menü: Nacht-Wahl:", e, file=sys.stderr)
            n = analyse_offen()
            self.cv.delete("all")
            self.seite = "start"
            if n == 0 and wahl != "alles":
                self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                    text="🌙 Alle Titel haben schon Tonart und Tempo – nichts zu tun")
                self.root.update()
                self.root.after(2000, self.zeichnen)
            elif musik_laeuft():
                self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                    width=self.W - 60, text="🌙 Gerade läuft Musik – erst anhalten, dann nochmal tippen")
                self.root.update()
                self.root.after(2200, self.zeichnen)
            else:
                try:
                    open(NACHT, "w").close()
                except OSError:
                    pass
                self.cv.create_text(self.W / 2, self.H / 2, font=(SCHRIFT, 15, "bold"), fill=GOLD, justify="center",
                                    width=self.W - 60,
                                    text=f"🌙 Über Nacht: {n or 'alle'} Titel werden analysiert\nDas DJ-Pult geht zu, im Mischpult siehst du, wie weit "
                                         "die Gans ist (etwa 1–2 Minuten je Titel). Einfach anlassen.")
                self.root.update()
                ausfuehren("zynthian")
                self.root.after(3000, self.schliessen)
        elif key == "ansicht":                  # Pult ⇄ Liste – gilt sofort (Mixxx schaltet um) und bleibt gespeichert
            neu = "pult" if ansicht() == "liste" else "liste"
            try:
                einstellung_setzen("dj_ansicht", neu)
            except OSError as e:
                print("DJ-Menü: Ansicht:", e, file=sys.stderr)
            an_mixxx(118, 1 if neu == "pult" else 0)
            self.zeichnen()
        elif key == "hotkeys":
            self.seite = "hotkeys"
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("hkg:"):
            self.hk_gruppe = key[4:]
            self.hk_seite = 0
            self.zeichnen()
        elif key == "hkweiter":
            self.hk_seite = getattr(self, "hk_seite", 0) + 1
            if self.hk_seite * 10 >= len([a_ for a_ in kombis.katalog("dj") if a_["gruppe"] == self.hk_gruppe]):
                self.hk_seite = 0
            self.zeichnen()
        elif key.startswith("hka:"):
            self.hk_lernen_start(key[4:])
        elif key in ("hkok", "hkab"):
            self.hk_lernen_ende()
            self.seite = "hotkeys"
            self.zeichnen()
        elif key == "hkundo":
            kombis.speichern("dj", self.hk_vorher)
            self.hk_lernen_ende()
            self.seite = "hotkeys"
            self.zeichnen()
        elif key == "hkneu":
            self.hk_lernen_start(self.hk_aktion)
        elif key == "hkweg":
            self.hk_vorher = kombis.entfernen("dj", self.hk_aktion)
            self.hk_lernen_ende()
            self.seite = "hotkeys"
            self.zeichnen()
        elif key == "pads":
            self.seite = "pads"
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("pseite:"):
            self.pad_seite = int(key[7:])
            self.zeichnen()
        elif key.startswith("pad:"):
            self.pad_wahl = int(key[4:])
            self.seite = "padwahl"
            self.fokus = 0
            self.zeichnen()
        elif key == "pspur":                     # Spur des Pads weiterschalten (ganzer Titel → Drums → … → Gesang)
            import pads
            bel = pads.laden()
            k, sp = pads.teilen(bel[self.pad_wahl])
            bel[self.pad_wahl] = pads.verbinden(k, (sp + 1) % len(pads.SPUREN))
            self.pads_senden(pads.speichern(bel))
            self.zeichnen()
        elif key.startswith("pw:") or key == "preset":
            import pads
            bel = pads.laden()
            if key == "preset":
                if self.scharf.get(key, 0) < time.monotonic():
                    self.scharf = {key: time.monotonic() + 3}
                    self.root.after(3100, self.zeichnen)
                    self.zeichnen()
                    return
                self.scharf = {}
                bel = list(pads.STANDARD)
            else:
                bel[self.pad_wahl] = pads.verbinden(pads.EFFEKTE[int(key[3:])][0], pads.teilen(bel[self.pad_wahl])[1])
            self.pads_senden(pads.speichern(bel))
            self.seite = "pads"
            self.fokus = 0
            self.zeichnen()
        elif key == "tasten":
            self.seite = "tasten"
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("tf:"):
            self.tasten_wahl = key[3:]
            self.seite = "tastenwahl"
            self.fokus = 0
            self.zeichnen()
        elif key.startswith("tz:"):
            try:
                tb.tauschen("dj", self.tasten_wahl, key[3:])
            except Exception as e:
                print("DJ-Menü: Tasten:", e, file=sys.stderr)
            self.seite = "tasten"
            self.fokus = 0
            self.zeichnen()
        elif key == "treset":
            if self.scharf.get(key, 0) < time.monotonic():
                self.scharf = {key: time.monotonic() + 3}
                self.root.after(3100, self.zeichnen)
            else:
                tb.zuruecksetzen("dj")
                self.scharf = {}
            self.zeichnen()
        elif key == "zurueck":
            self.zurueck()
        elif key in ("aus", "neustart") and self.scharf.get(key, 0) < time.monotonic():
            self.scharf = {key: time.monotonic() + 3}
            self.zeichnen()
            self.root.after(3100, self.zeichnen)
        elif key == "importieren":
            ausfuehren("importieren")
            self.import_laeuft = True
            self.zeichnen()
        elif key == "einlesen":
            live = einlesen_live()                      # dann ohne Neustart: Mixxx liest nebenbei ein, nichts bricht ab
            if not live and not self.musik_schutz(key):
                return
            self.cv.delete("all")
            self.cv.create_text(self.W / 2, self.H / 2, text="⟳ USB-Stick wird eingelesen …\n"
                                + ("Musik läuft weiter, die neuen Titel\nkommen von selbst in die Liste" if live else "Mixxx startet gleich neu"),
                                font=(SCHRIFT, 16, "bold"), fill=GOLD, justify="center", width=self.W - 40)
            self.root.update()
            ausfuehren("einlesen-live" if live else "neu-einlesen")
            self.root.after(1500, self.schliessen)
        else:
            if key not in ("aus", "neustart") and not self.musik_schutz(key):
                return
            ausfuehren(key)
            self.schliessen()

if __name__ == "__main__":
    try:
        Menue(sys.argv[1] if len(sys.argv) > 1 else "").root.mainloop()
    except Exception as e:
        print("DJ-Menü:", e, file=sys.stderr)
