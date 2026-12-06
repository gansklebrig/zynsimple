# -*- coding: utf-8 -*-
"""ZynSimple – 🎧 Bluetooth am Gerät: gemeinsamer Verwalter für Mischpult (zynsimple/bluetooth_seite.py) und
DJ-Pult-Menü (dj/bluetooth_dj.py).

Alle Arbeit läuft in einem Hintergrund-Faden: der Verwalter ruft `python3 dj/bluetooth.py <befehl>` als eigenen
Prozess auf (eine Zeile JSON zurück, harte Zeitgrenze) – so lädt die Oberfläche weder bluetoothctl noch apt, und
nichts davon kann den Tk-Faden aufhalten. Die Oberfläche fragt nur `stand`, `arbeit`, `ergebnis` und `nr` ab
(ändert sich `nr`, neu zeichnen) und stößt mit suchen()/verbinden()/… an – diese kehren sofort zurück.

Sperren (gelten für beide Oberflächen):
  - Dauertest (Marke jünger als 90 s): keine Änderung – Aktionen werden übergangen, die Seiten öffnen nicht.
  - Auftritts-Modus: „einrichten“ (apt) startet nicht.
Für Tests: ZS_BT_SKRIPT (statt dj/bluetooth.py), ZS_BT_PYTHON, ZS_DT_MARKE, ZS_AUFTRITT.
"""
import json
import os
import subprocess
import sys
import threading
import time

HIER = os.path.dirname(os.path.abspath(__file__))
SKRIPT = os.environ.get("ZS_BT_SKRIPT", os.path.join(HIER, "bluetooth.py"))
PYTHON = os.environ.get("ZS_BT_PYTHON", "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable)
DAUERTEST = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")
AUFTRITT = os.environ.get("ZS_AUFTRITT", "/zynthian/zynthian-my-data/auftritt-modus")

# Zeitgrenzen je Befehl (Sekunden) – bluetooth.py hat eigene, kürzere; das hier ist das Netz darunter
ZEITEN = {"stand": 40, "suchen": 70, "verbinden": 160, "latenz": 20, "lauter": 20, "leiser": 20, "trennen": 30, "vergessen": 30, "an": 20, "aus": 20,
          "einrichten": 1800, "doktor": 240, "koppelhilfe": 150}
# Was die Oberfläche währenddessen zeigt
WORTE = {"latenz": "stellt um", "lauter": "stellt lauter", "leiser": "stellt leiser", "suchen": "sucht", "verbinden": "verbindet", "trennen": "trennt", "vergessen": "vergisst", "an": "schaltet",
         "aus": "schaltet", "einrichten": "richtet ein", "doktor": "prüft", "koppelhilfe": "schaltet den Lautsprecher um"}
STAND_ALTER = 12.0          # so oft wird der Stand höchstens von selbst gefragt (nur solange die Seite offen ist)
ERGEBNIS_FRISCH = 25.0      # so lange steht eine Meldung oben


def dauertest_laeuft():
    try:
        return time.time() - os.path.getmtime(DAUERTEST) < 90
    except OSError:
        return False


def auftritt_an():
    return os.path.exists(AUFTRITT)


def befehl_ausfuehren(args, zeit):  # hintergrund
    """bluetooth.py als eigener Prozess → dict (Fehler stehen in „fehler“). Läuft nur in Hintergrund-Fäden."""
    try:
        r = subprocess.run([PYTHON, SKRIPT] + [str(a) for a in args], capture_output=True, text=True, timeout=zeit,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"fehler": "Bluetooth antwortet nicht (Zeitgrenze) – Gerät aus- und einschalten, dann nochmal"}
    except OSError as e:
        return {"fehler": f"Bluetooth-Werkzeug startet nicht: {e}"}
    zeilen = [z for z in (r.stdout or "").splitlines() if z.strip()]
    try:
        d = json.loads(zeilen[-1])
        return d if isinstance(d, dict) else {"fehler": "unerwartete Antwort"}
    except (IndexError, ValueError):
        rest = ((r.stderr or "").strip().splitlines() or ["keine Antwort"])[-1]
        return {"fehler": "Bluetooth: " + rest[:160]}


def geraet_symbol(g):
    """Symbol je Gerätetyp (Kopfhörer, Lautsprecher, Auto, Empfänger, Soundbar, USB-Sender)"""
    return (g or {}).get("symbol") or "🎧"


def geraet_name(g):
    return (g or {}).get("name") or (g or {}).get("mac") or "?"


class Verwalter:
    """Ein Verwalter je Oberfläche. Alle Methoden kehren sofort zurück; gearbeitet wird in Fäden."""

    def __init__(self, protokoll=None, ausfuehren=None):
        self.protokoll = protokoll or (lambda t: None)
        self._ausfuehren = ausfuehren or befehl_ausfuehren      # Tests: Attrappe
        self.stand = None                # letzte Antwort von „stand“/„suchen“ (None = noch nichts)
        self.arbeit = ""                 # "" oder sucht/verbindet/trennt/vergisst/schaltet/richtet ein
        self.ziel_name = ""              # womit gerade verbunden wird
        self.ergebnis = None             # {"ok", "text", "zeit"}
        self.nr = 0                      # zählt jede Änderung hoch – die Oberfläche zeichnet dann neu
        self._sperre = threading.Lock()
        self._fragt = False
        self._stand_t = -1e9
        self._gen = 0                    # jede Aktion zählt hoch: ältere Stand-Antworten zählen dann nicht mehr

    # ---- Abfragen (wartet nie) ----
    def beschaeftigt(self):
        return bool(self.arbeit) or self._fragt

    def ergebnis_frisch(self):
        e = self.ergebnis
        return e if e and time.monotonic() - e["zeit"] < ERGEBNIS_FRISCH else None

    def geraete(self):
        return list((self.stand or {}).get("geraete") or [])

    def eingerichtet(self):
        """None = noch unbekannt."""
        return None if self.stand is None else bool(self.stand.get("eingerichtet"))

    def ziel_geraet(self):
        st = self.stand or {}
        return next((g for g in self.geraete() if g.get("mac") == st.get("ziel")), None)

    def kurz(self):
        """Eine Zeile für das Menü (Kachel/Einstellungs-Zeile)."""
        st = self.stand
        if self.arbeit:
            return self.arbeit + " …"
        if st is None:
            return "schaut …"
        if st.get("da") is False:
            return st.get("grund") or "Bluetooth fehlt"
        if not st.get("eingerichtet"):
            return "noch nicht eingerichtet"
        name = st.get("name") or ""
        if not st.get("ziel"):
            return "kein Gerät gewählt"
        if st.get("an") and st.get("verbunden"):
            return f"„{name}“ · Musik an" + (f" · {st['codec']}" if st.get("codec") else "") + \
                (f" · ca. {st['verzoegerung_ms']} ms" if st.get("verzoegerung_ms") else "")
        if st.get("an"):
            return f"„{name}“ · nicht erreichbar"
        return f"„{name}“ · aus"

    # ---- Stand ----
    def auffrischen(self, sofort=False):
        """Stand im Hintergrund holen, wenn er alt ist (höchstens alle 12 s) und gerade nichts läuft."""
        if self.arbeit or self._fragt:
            return False
        if not sofort and time.monotonic() - self._stand_t < STAND_ALTER:
            return False
        self._fragt = True
        self._stand_t = time.monotonic()
        gen = self._gen
        threading.Thread(target=self._stand_faden, args=(gen,), daemon=True, name="bt-stand").start()
        return True

    def _stand_faden(self, gen):
        try:
            d = self._ausfuehren(["stand"], ZEITEN["stand"])
            if gen == self._gen and not self.arbeit:
                self._stand_setzen(d)
        except Exception as e:
            self.protokoll(f"Bluetooth-Stand: {e}")
        finally:
            self._fragt = False
            self.nr += 1

    def _stand_setzen(self, d):
        if isinstance(d, dict) and "fehler" not in d:
            self.stand = d
        elif self.stand is None:
            self.stand = {"da": False, "geraete": [], "grund": (d or {}).get("fehler") or "Bluetooth antwortet nicht"}
        self._stand_t = time.monotonic()

    # ---- Aktionen (kehren sofort zurück; False = nicht gestartet, Grund in ergebnis) ----
    def _melden(self, ok, text):
        self.ergebnis = {"ok": ok, "text": text, "zeit": time.monotonic()}
        self.nr += 1

    def _starten(self, args, ziel_name=""):
        if dauertest_laeuft():
            self.protokoll("Bluetooth: Dauertest – übergangen: " + " ".join(args))
            return False
        if args[0] == "einrichten" and auftritt_an():
            self._melden(False, "Im Auftritts-Modus wird nichts installiert – erst den Auftritts-Modus ausschalten")
            return False
        with self._sperre:
            if self.arbeit:
                self._melden(False, "Moment – Bluetooth " + self.arbeit + " noch …")
                return False
            self.arbeit = WORTE.get(args[0], "arbeitet")
            self.ziel_name = ziel_name
            self._gen += 1
        self.nr += 1
        threading.Thread(target=self._arbeit_faden, args=(list(args),), daemon=True, name="bt-" + args[0]).start()
        return True

    def _arbeit_faden(self, args):
        was = args[0]
        try:
            d = self._ausfuehren(args, ZEITEN.get(was, 60))
            if was == "suchen":
                if "fehler" in d:
                    self._melden(False, "✕ " + d["fehler"])
                else:
                    self._stand_setzen(d)
                    n = sum(1 for g in d.get("geraete") or [] if g.get("audio"))
                    self._melden(True, f"✓ {n} Audio-Gerät{'e' if n != 1 else ''} gefunden – antippen = verbinden"
                                 if n else "Nichts gefunden – Gerät in den Kopplungs-Modus bringen, dann nochmal suchen")
            else:
                if "fehler" in d:
                    self._melden(False, "✕ " + d["fehler"])
                else:
                    self._melden(True, d.get("text") or "✓ erledigt")
                self._stand_setzen(self._ausfuehren(["stand"], ZEITEN["stand"]))
            self.protokoll(f"Bluetooth {was}: {(self.ergebnis or {}).get('text', '')}")
        except Exception as e:
            self._melden(False, f"✕ Bluetooth: {type(e).__name__}: {e}")
        finally:
            self.arbeit = ""
            self.ziel_name = ""
            self.nr += 1

    def suchen(self):
        return self._starten(["suchen", 12])

    def doktor(self):
        return self._starten(["doktor"])

    def koppelhilfe(self, ip=""):
        return self._starten(["koppelhilfe"] + ([ip] if ip else []))

    def verbinden(self, mac, name=""):
        return self._starten(["verbinden", mac], name or mac)

    def trennen(self):
        return self._starten(["trennen"])

    def musik_an(self):
        return self._starten(["an"])

    def vergessen(self, mac, name=""):
        return self._starten(["vergessen", mac], name or mac)

    def einrichten(self):
        return self._starten(["einrichten"])

    def latenz(self, wahl):
        return self._starten(["latenz", wahl])

    def lauter(self):
        return self._starten(["lauter"])

    def leiser(self):
        return self._starten(["leiser"])


# ---------------------------------------------------------------------------------------------------------
# Gemeinsame Seiten-Logik (beide Oberflächen): welche Knöpfe, welche Zeile oben
# ---------------------------------------------------------------------------------------------------------
def stand_zeilen(v):
    """→ [(text, art)] für den Kasten oben; art: gut | warn | schlecht | still."""
    st = v.stand
    if st is None:
        return [("schaut, was mit Bluetooth los ist …", "still")]
    if st.get("da") is False:
        return [(st.get("grund") or "Bluetooth fehlt", "schlecht")]
    z = []
    name = st.get("name") or st.get("ziel") or ""
    if not st.get("ziel"):
        z.append(("Kein Gerät gewählt – „Geräte suchen“, dann antippen", "still"))
    elif st.get("verbunden"):
        z.append((f"Gerät „{name}“ · verbunden", "gut"))
    else:
        z.append((f"Gerät „{name}“ · nicht verbunden", "warn"))
    if st.get("an"):
        z.append(("Musik über Bluetooth: AN" + (" · Ton läuft hin" if st.get("bruecke") else ""), "gut" if st.get("bruecke") else "warn"))
    else:
        z.append(("Musik über Bluetooth: aus – der Kabelausgang spielt immer", "still"))
    if st.get("ziel") and (st.get("codec") or st.get("verzoegerung_text")):
        z.append(("Codec " + (st.get("codec") or "?") + " · " + (st.get("verzoegerung_text") or "") +
                  f" · Latenz „{st.get('stufe') or st.get('latenz') or 'sicher'}“", "still"))
    if not st.get("eingerichtet"):
        z.append(("Bluetooth-Ton ist noch nicht eingerichtet (einmalig, braucht Internet)", "schlecht"))
    elif st.get("meldung"):
        z.append((st["meldung"], "warn"))
    z.append(("Nur für zuhause und unterwegs – nie für die Bühne (Bluetooth hinkt immer hinterher)", "still"))
    return z


def knoepfe(v):
    """→ [(schluessel, text, aktiv)] in dieser Reihenfolge: suchen, an/trennen, einrichten (nur wenn nötig)."""
    st = v.stand or {}
    k = [("suchen", "sucht …" if v.arbeit == "sucht" else "🔍 Geräte suchen", True)]
    if st.get("an"):
        k.append(("trennen", "trennt …" if v.arbeit == "trennt" else "■ Trennen", True))
    else:
        k.append(("an", "▶ Musik auch über Bluetooth", bool(st.get("ziel"))))
    if st.get("ziel"):
        k.append(("latenz", "stellt um …" if v.arbeit == "stellt um" else
                  ("⚡ Latenz: knapp" if st.get("latenz") == "knapp" else "🛡 Latenz: sicher"), True))
    if v.stand is not None and st.get("da") is not False and not st.get("eingerichtet"):
        k.append(("einrichten", "richtet ein …" if v.arbeit == "richtet ein" else "⚙ Bluetooth-Ton einrichten", True))
    elif v.stand is not None:
        k.append(("doktor", "prüft …" if v.arbeit == "prüft" else "🩺 Prüfen & reparieren", True))
    return k


def arbeit_zeile(v):
    """Was gerade läuft (oder None)."""
    if not v.arbeit:
        return None
    if v.arbeit == "verbindet":
        return f"verbindet mit „{v.ziel_name or '…'}“ … (bis zu einer Minute) – der Ton läuft weiter"
    if v.arbeit == "sucht":
        return "sucht Geräte (etwa 10 s) – Gerät in den Kopplungs-Modus bringen"
    if v.arbeit == "prüft":
        return "prüft Bluetooth von Grund auf und repariert (bis zu einer Minute) – der Ton läuft weiter"
    if v.arbeit == "richtet ein":
        return "richtet Bluetooth-Ton ein (lädt Pakete, einige Minuten) – der Ton läuft weiter"
    return f"Bluetooth {v.arbeit} …"


def geraet_wert(g, ziel=""):
    """Rechte Spalte einer Geräte-Zeile."""
    if g.get("usb"):
        return "USB-Sender" + (" · gewählt" if g.get("mac") == ziel else "")
    if g.get("netz"):
        return "WLAN · " + ("spielt" if g.get("verbunden") else "gewählt" if g.get("mac") == ziel else "ohne Koppeln")
    if g.get("verbunden"):
        return "verbunden"
    if g.get("mac") == ziel:
        return "gewählt"
    if g.get("gekoppelt"):
        return "gekoppelt"
    return "neu" if g.get("audio") else "kein Audio?"


def antippen(v, g):
    """Gerät angetippt → (ok, meldung). Schon verbunden = nichts tun."""
    st = v.stand or {}
    if g.get("verbunden") and g.get("mac") == st.get("ziel") and st.get("an"):
        return False, f"🎧 „{geraet_name(g)}“ ist schon verbunden"
    if dauertest_laeuft():
        return False, ""
    if v.verbinden(g.get("mac"), geraet_name(g)):
        if g.get("netz"):
            return True, f"📶 schickt die Musik übers WLAN an „{geraet_name(g)}“ … (ca. 1–2 s Verzögerung)"
        return True, f"🎧 verbindet mit „{geraet_name(g)}“ … der Ton läuft weiter"
    return False, (v.ergebnis or {}).get("text", "")


def knopf(v, schluessel):
    """Knopf oben angetippt → (gestartet, meldung)."""
    if dauertest_laeuft():
        return False, ""
    if schluessel == "suchen":
        return v.suchen(), "🎧 sucht Geräte …"
    if schluessel == "trennen":
        return v.trennen(), "🎧 trennt …"
    if schluessel == "an":
        if not (v.stand or {}).get("ziel"):
            v._melden(False, "Erst ein Gerät suchen und antippen")
            return False, "Erst ein Gerät suchen und antippen"
        return v.musik_an(), "🎧 Musik auch über Bluetooth …"
    if schluessel == "latenz":
        neu = "sicher" if (v.stand or {}).get("latenz") == "knapp" else "knapp"
        return v.latenz(neu), f"🎧 Latenz „{neu}“ …"
    if schluessel == "doktor":
        return v.doktor(), "🩺 prüft Bluetooth von Grund auf …"
    if schluessel == "einrichten":
        ok = v.einrichten()
        return ok, ("🎧 richtet Bluetooth-Ton ein – dauert einige Minuten" if ok else (v.ergebnis or {}).get("text", ""))
    return False, ""
