#!/usr/bin/env python3
"""ZynSimple Dauertest: das Gerät probt allein – stundenlang, z. B. über Nacht.

Es wechselt reihum durch alle eingerichteten Programme (Mischpult, DJ-Pult, Barden Beats, Tekk-Maschine,
Bard Hero), bleibt in jedem ein paar Minuten, lässt dort etwas klingen und drückt wahllos Tasten und Regler
(Mischpult, DJ-Pult, Barden Beats, Bard Hero ab 1.4, Tekk-Maschine ab 0.45 – eine ältere Fassung wird nur
gestartet und beobachtet), und schreibt mit: wie lange jeder Wechsel dauerte, ob ein Programm abgestürzt ist oder hing, Ton-Aussetzer,
Last, Wärme, freier Speicher, Meldungen des Kernels (Unterspannung …).

Am Ende steht ein Bericht im Ordner „MUSIK gekauft/_Diagnose“ (wird wie alle Diagnosen hochgeladen,
falls eingerichtet), und das Mischpult zeigt die Kurzfassung unter Einstellungen → System → Dauertest.

Abbrechen: BACK lange halten (wie sonst fürs System-Menü) – in jedem Programm, das den Dauertest kennt.
In einer älteren Fassung: dort von Hand das Programm wechseln.

Sicherheit: Solange der Test läuft, erneuert er alle 10 s die Marke /run/zynsimple-dauertest.laeuft. Mischpult,
DJ-Helfer und die Brücke von Barden Beats übergehen dann alles Gefährliche (Programmwechsel, Ausschalten, Update,
Aufnahme, Löschen, Ton-/Netz-Einstellungen). Spuren, Szenen und Einstellungen werden vorher gesichert und am Ende
zurückgespielt – der Test hinterlässt das Gerät so, wie er es vorgefunden hat.

Aufruf:  dauertest.py start [--stunden 6] [--minuten 5]   startet losgelöst (eigener systemd-Auftrag)
         dauertest.py stopp                               beendet nach dem laufenden Abschnitt (≤ 10 s)
         dauertest.py stand                               JSON: läuft?, wo gerade, letztes Ergebnis
         dauertest.py lauf …                              der eigentliche Lauf (ruft „start“ auf)
"""
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

DATEN = os.environ.get("ZS_DT_DATEN", "/zynthian/zynthian-my-data/zynsimple")
DIAG = os.environ.get("ZS_DIAG_ORDNER", "/zynthian/zynthian-my-data/dj/MUSIK gekauft/_Diagnose")
STAND = os.path.join(DATEN, "dauertest.json")
STOPP = os.environ.get("ZS_DT_STOPP", "/run/zynsimple-dauertest.stopp")
MARKE = os.environ.get("ZS_DT_MARKE", "/run/zynsimple-dauertest.laeuft")
FEHLER_LOG = os.path.join(DATEN, "dauertest-fehler.log")
SICHERUNG = os.path.join(DATEN, ".dauertest-sicherung")
# Was vor dem Test gesichert und danach zurückgespielt wird (nur was es gibt): Spuren und Klänge des Mischpults,
# ZynSimple-Einstellungen/Szenen, Tastenbelegung, Einstellungen und Favoriten von Barden Beats
SICHERN = ["/zynthian/zynthian-my-data/snapshots/last_state.zss",
           os.path.join(DATEN, "settings.json"), os.path.join(DATEN, "zynsimple_state.json"),
           "/zynthian/zynthian-my-data/tasten.json", "/zynthian/zynthian-my-data/tasten-kombis.json",
           os.path.join(DATEN, "auftritt.zss"),
           "/zynthian/zynthian-my-data/imres/optionen.json",
           "/zynthian/zynthian-my-data/imres/profil/Default/Local Storage",
           "/zynthian/zynthian-my-data/bardhero/einstellungen.json", "/zynthian/zynthian-my-data/bardhero/rekorde.json",
           # Tekk-Maschine: Einstellungen (auch die gemerkte Regler-Wahl), der laufende Track, die Set-Liste
           "/zynthian/zynthian-my-data/tekkmaschine/einstellungen.json", "/zynthian/zynthian-my-data/tekkmaschine/aktuell.json",
           "/zynthian/zynthian-my-data/tekkmaschine/setliste.json",
           # DJ-Pult (ab 7.1): Einstellungen (☰ → ⚙), Mixxx-Einstellungen, Regler-, Pad- und Übergangs-Belegung
           "/zynthian/zynthian-my-data/zynsimple/zynsimple.json", "/zynthian/zynthian-my-data/dj/.mixxx/mixxx.cfg",
           "/zynthian/zynthian-my-data/dj/regler.json", "/zynthian/zynthian-my-data/dj/uebergang.json",
           "/zynthian/zynthian-my-data/dj/pads.json"]
# Was die Zufalls-Tasten im DJ-Pult an den Titeln selbst ändern können: Sterne (ALT + ▲▼), gespielt-Zähler, Tempo
# (TEMPO tippen schreibt das Tempo in den Titel), Hotcues (Pads). Diese Spalten werden vorher gemerkt und danach
# zurückgeschrieben – nur, wenn Mixxx nicht läuft.
MIXXX_DB = os.environ.get("ZS_DT_MIXXX_DB", "/zynthian/zynthian-my-data/dj/.mixxx/mixxxdb.sqlite")
DB_SPALTEN = ("rating", "timesplayed", "last_played_at", "played", "bpm", "beats", "beats_version", "beats_sub_version", "bpm_lock")
# Damit die Hotkey-Erkennung (dj/kombis.py) mitgeprüft wird, auch wenn noch keine Hotkeys belegt sind: solange der Test
# läuft, gelten diese harmlosen Test-Hotkeys (die echten werden vorher gesichert und danach zurückgespielt)
KOMBIS = "/zynthian/zynthian-my-data/tasten-kombis.json"
TEST_KOMBIS = {
    "mischer": [{"tasten": ["F2", "F1"], "aktion": "kanal_rechts"}, {"tasten": ["F3", "F4"], "aktion": "tap"},
                {"tasten": ["F2", "F3", "F4"], "aktion": "stumm"}, {"tasten": ["F1", "DREH1"], "aktion": "d_laut"},
                {"tasten": ["F4", "DREH2"], "aktion": "d_kanal"}, {"tasten": ["UP", "F1"], "aktion": "freeze"},
                {"tasten": ["ZS3"], "aktion": "kanal_links"}],
    "dj": [{"tasten": ["F1", "F2"], "aktion": "loop4"}, {"tasten": ["F3", "F4"], "aktion": "loop_aus"},
           {"tasten": ["ALT", "PAD", "F2"], "aktion": "hall"}, {"tasten": ["F1", "DREH2"], "aktion": "d_filterA"},
           {"tasten": ["F4", "DREH1"], "aktion": "d_tempoB"}, {"tasten": ["ZS3", "F3"], "aktion": "pad:echo"},
           {"tasten": ["TEMPO", "PLAY"], "aktion": "playB"}],
}


def test_hotkeys():
    """Test-Hotkeys für Programme ohne eigene Hotkeys eintragen (die eigenen bleiben, wie sie sind)."""
    try:
        with open(KOMBIS, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    neu = False
    for prog, liste in TEST_KOMBIS.items():
        if not d.get(prog):
            d[prog] = liste
            neu = True
    if neu:
        try:
            with open(KOMBIS + ".neu", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            os.replace(KOMBIS + ".neu", KOMBIS)
        except OSError:
            pass


WACHE = os.path.join(DATEN, "wache.log")
SPIELT = os.environ.get("ZS_SPIELT", "/run/zynsimple-spielt")
BEFEHL = "/usr/local/bin/zynsimple-dj"
BEFEHL_SOCK = "/tmp/zynsimple-dj-befehl.sock"
EINHEIT = "zynsimple-dauertest"
TAKT = 10                      # Sekunden zwischen zwei Messungen
WECHSEL_GRENZE = 180           # so lange darf ein Wechsel höchstens dauern, sonst gilt er als „hängt“
TASTEN_AN = True               # wahllos Tasten drücken

# Schlüssel → (Befehl für zynsimple-dj, Dienst, Name)
PROGRAMME = [
    ("zynthian", "zynthian", "Mischpult"),
    ("dj", "zynsimple-dj", "DJ-Pult"),
    ("imres", "imres-buehne", "Barden Beats"),
    ("tekk", "tekk-maschine", "Tekk-Maschine"),
    ("bardhero", "bard-hero", "Bard Hero"),
]


# ---------------------------------------------------------------------------------------------
# kleine Helfer (alle ohne Ausnahme nach außen – der Test selbst darf nie das Problem sein)
# ---------------------------------------------------------------------------------------------
def _lauf(cmd, zeit=8):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=zeit)
    except Exception:
        return None


def aktiv(dienst):
    r = _lauf(["systemctl", "is-active", "--quiet", dienst], 4)
    return bool(r) and r.returncode == 0


def ergebnis(dienst):
    """Wie endete der Dienst zuletzt? „success“ = ordentlich beendet (jemand hat gewechselt), sonst Absturz."""
    r = _lauf(["systemctl", "show", "-p", "Result", "--value", dienst], 4)
    return (r.stdout.strip() if r else "") or "?"


def http(url, daten=None, zeit=6):
    try:
        req = urllib.request.Request(url, data=json.dumps(daten).encode() if daten is not None else None,
                                     headers={"Content-Type": "application/json"},
                                     method="POST" if daten is not None else "GET")
        with urllib.request.urlopen(req, timeout=zeit) as r:
            return json.loads(r.read() or b"{}")
    except Exception:
        return None


def web_port():
    try:
        with open(os.path.join(DATEN, "settings.json"), encoding="utf-8") as f:
            return int(json.load(f).get("web_port", 8090))
    except Exception:
        return 8090


def vorhanden():
    """Welche Programme sind eingerichtet (und damit Teil der Runde)?"""
    erg = [PROGRAMME[0]]
    if shutil.which("mixxx") and os.path.exists("/etc/systemd/system/zynsimple-dj.service"):
        erg.append(PROGRAMME[1])
    if os.path.exists("/usr/local/bin/imres-modus"):
        erg.append(PROGRAMME[2])
    for eintrag, b in ((PROGRAMME[3], "/usr/local/bin/tekk-maschine"), (PROGRAMME[4], "/usr/local/bin/bard-hero")):
        r = _lauf([b, "bereit"], 20) if os.path.exists(b) else None
        if r is not None and r.returncode == 0:
            erg.append(eintrag)
    return erg


def wechseln(ziel):
    cmd = [BEFEHL, ziel]
    if shutil.which("systemd-run"):
        cmd = ["systemd-run", "--no-block", "--collect", "--quiet"] + cmd
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        pass


def bereit(ziel):
    """Ist das Programm nicht nur gestartet, sondern bedienbar? (soweit sich das von außen sagen lässt)"""
    if ziel == "zynthian":          # die Handy-Seite des Mischpults antwortet erst, wenn die Oberfläche steht
        return http(f"http://127.0.0.1:{web_port()}/api/state", zeit=3) is not None \
            or http(f"http://127.0.0.1:{web_port()}/", zeit=3) is not None or _port_offen(web_port())
    if ziel == "dj":
        r = _lauf(["pgrep", "-x", "mixxx"], 3)
        return bool(r) and r.returncode == 0 and _port_offen(web_port())
    if ziel == "imres":
        j = http("http://127.0.0.1:8790/zyn/status", zeit=3)
        return bool(j) and j.get("modus") == "imres" and bool(j.get("seite"))
    return True


def _port_offen(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False


def messen():
    m = {}
    try:
        with open("/proc/loadavg") as f:
            m["last"] = float(f.read().split()[0])
    except Exception:
        pass
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            m["temp"] = int(f.read()) / 1000
    except Exception:
        pass
    try:
        with open("/proc/meminfo") as f:
            for z in f:
                if z.startswith("MemAvailable"):
                    m["frei"] = int(z.split()[1]) // 1024
    except Exception:
        pass
    return m


def wache_auswerten(von, bis, pfad=None):
    """Ton-Aussetzer und Kernel-Meldungen, die die Wache zwischen zwei Zeitpunkten mitgeschrieben hat."""
    aus, kernel = 0, []
    try:
        with open(pfad or WACHE, encoding="utf-8", errors="replace") as f:
            jetzt_drin = False
            for z in f:
                m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ", z)
                if m:
                    try:
                        t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
                    except ValueError:
                        continue
                    jetzt_drin = von <= t <= bis
                    if jetzt_drin:
                        a = re.search(r" aussetzer=(\d+)", z)
                        if a:
                            aus += int(a.group(1))
                elif z.startswith("KERNEL") and jetzt_drin:      # steht ohne eigene Zeit zwischen den Messzeilen
                    kernel.append(z.strip()[:160])
    except OSError:
        pass
    return aus, kernel


# ---------------------------------------------------------------------------------------------
# In den Programmen etwas klingen lassen
# ---------------------------------------------------------------------------------------------
def an_helfer(text):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(text.encode(), BEFEHL_SOCK)
        s.close()
    except OSError:
        pass


def an_mixxx(cc, wert):
    an_helfer(f"CC {int(cc)} {int(wert)}")


def marke():
    try:
        open(MARKE, "w").close()
    except OSError:
        pass


def sichern():
    """Stand vor dem Test wegschreiben (nur einmal – eine liegengebliebene Sicherung ist der echte Stand von vorher)."""
    if os.path.isdir(SICHERUNG):
        return
    tmp = SICHERUNG + ".neu"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    fehlten = []
    for nr, pfad in enumerate(SICHERN):
        try:
            if os.path.isdir(pfad):
                shutil.copytree(pfad, os.path.join(tmp, str(nr)))
            elif os.path.isfile(pfad):
                shutil.copy2(pfad, os.path.join(tmp, str(nr)))
            else:
                fehlten.append(pfad)     # gab es vorher nicht (z. B. noch keine Hotkeys) → danach wieder weg
        except OSError:
            pass
    with open(os.path.join(tmp, "fehlten.json"), "w", encoding="utf-8") as f:
        json.dump(fehlten, f)
    try:
        db_merken(os.path.join(tmp, "mixxx-titel.json"))
    except Exception as x:
        print("Titel merken:", x)
    os.replace(tmp, SICHERUNG)


def _db_spalten(con):
    da = {r[1] for r in con.execute("PRAGMA table_info(library)")}
    return [c for c in DB_SPALTEN if c in da]


def db_merken(ziel):
    if not os.path.exists(MIXXX_DB):
        return
    import base64
    import sqlite3
    con = sqlite3.connect(f"file:{MIXXX_DB}?mode=ro", uri=True, timeout=10)
    try:
        sp = _db_spalten(con)
        titel = {}
        for r in con.execute("SELECT id, " + ", ".join(sp) + " FROM library"):
            titel[r[0]] = [base64.b64encode(v).decode() if isinstance(v, bytes) else v for v in r[1:]]
        cues = [list(r) for r in con.execute("SELECT id, track_id, type, position, length, hotcue, label, color FROM cues WHERE type = 1")]
    finally:
        con.close()
    with open(ziel, "w", encoding="utf-8") as f:
        json.dump({"spalten": sp, "titel": titel, "hotcues": cues}, f)


def db_zurueck(quelle):
    """Sterne, gespielt-Zähler, Tempo und Hotcues der Titel auf den Stand von vor dem Test. → Zahl geänderter Titel"""
    if not os.path.exists(quelle) or not os.path.exists(MIXXX_DB):
        return 0
    import base64
    import sqlite3
    with open(quelle, encoding="utf-8") as f:
        d = json.load(f)
    sp = d["spalten"]
    con = sqlite3.connect(MIXXX_DB, timeout=10)
    n = 0
    try:
        jetzt = {r[0]: list(r[1:]) for r in con.execute("SELECT id, " + ", ".join(sp) + " FROM library")}
        for tid, werte in d["titel"].items():
            alt = [base64.b64decode(v) if sp[i] == "beats" and isinstance(v, str) else v for i, v in enumerate(werte)]
            if int(tid) in jetzt and jetzt[int(tid)] != alt:
                con.execute("UPDATE library SET " + ", ".join(f"{c} = ?" for c in sp) + " WHERE id = ?", alt + [int(tid)])
                n += 1
        gemerkt = {c[0] for c in d["hotcues"]}
        con.execute("DELETE FROM cues WHERE type = 1 AND id NOT IN (" + ",".join("?" * len(gemerkt)) + ")" if gemerkt
                    else "DELETE FROM cues WHERE type = 1", list(gemerkt))
        for c in d["hotcues"]:
            con.execute("INSERT OR REPLACE INTO cues (id, track_id, type, position, length, hotcue, label, color) VALUES (?,?,?,?,?,?,?,?)", c)
        con.commit()
    finally:
        con.close()
    return n


def zurueckspielen(behalten=False):
    """Stand von vor dem Test zurückspielen. Endgültig (behalten=False) nur, wenn weder das Mischpult noch die
    Bühne läuft – sonst überschreiben sie ihn beim Beenden wieder."""
    if not os.path.isdir(SICHERUNG):
        return False
    try:
        with open(os.path.join(SICHERUNG, "fehlten.json"), encoding="utf-8") as f:
            fehlten = set(json.load(f))
    except (OSError, ValueError):
        fehlten = set()
    for nr, pfad in enumerate(SICHERN):
        q = os.path.join(SICHERUNG, str(nr))
        if pfad in fehlten:                   # vor dem Test gab es das nicht: was der Test angelegt hat, kommt weg
            try:
                if os.path.isdir(pfad):
                    shutil.rmtree(pfad, ignore_errors=True)
                elif os.path.exists(pfad):
                    os.remove(pfad)
            except OSError:
                pass
            continue
        try:
            if os.path.isdir(q):
                shutil.rmtree(pfad, ignore_errors=True)
                shutil.copytree(q, pfad)
            elif os.path.isfile(q):
                shutil.copy2(q, pfad)
        except OSError:
            pass
    if not behalten:
        r_ = _lauf(["pgrep", "-x", "mixxx"], 3)
        if not (getattr(r_, "returncode", 1) == 0):               # Mixxx läuft nicht (sonst schriebe es beim Beenden darüber)
            try:
                n = db_zurueck(os.path.join(SICHERUNG, "mixxx-titel.json"))
                if n:
                    print(f"Dauertest: {n} Titel auf den Stand von vorher zurückgesetzt (Sterne, Tempo, Zähler, Hotcues)")
            except Exception as x:
                print("Titel zurück:", x)
                with open(FEHLER_LOG, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%F %T ") + f"Titel zurücksetzen ging nicht: {x}\n")
        shutil.rmtree(SICHERUNG, ignore_errors=True)
    return True


def warten_bis_aus(dienste, zeit=40):
    t0 = time.time()
    while time.time() - t0 < zeit and any(aktiv(d) for d in dienste):
        time.sleep(1)


# Wahllose Tasten. Im Mischpult drückt ZynSimple selbst (zynsimple/dauertest.py, sobald die Marke da ist).
BB_TASTEN = ["MIXER", "CTRL", "ZS3", "TEMPO", "PAD", "F1", "F2", "F3", "F4", "STOP", "PLAY", "UP", "SEL", "LEFT", "DOWN",
             "RIGHT", "BACK", "MENU"]          # ohne REC (keine Aufnahmen); MENU/BACK nur kurz


def bb_zufall():
    r = random.random()
    if r < 0.6:
        name = random.choice(BB_TASTEN)
        art = "kurz" if name in ("MENU", "BACK") else random.choice(["kurz", "kurz", "kurz", "mittel", "lang"])
        http("http://127.0.0.1:8790/zyn/taste", {"name": name, "art": art}, zeit=3)
    elif r < 0.7:
        http("http://127.0.0.1:8790/zyn/taste", {"name": "ALT", "art": random.choice(["druck", "los"])}, zeit=3)
    else:
        http("http://127.0.0.1:8790/zyn/dreh", {"nr": random.randrange(4), "d": random.choice([-5, -1, 1, 1, 3, 12])}, zeit=3)


# Programme mit eigenem Tasten-Helfer (tasten.py → Socket): dieselben Meldungen, die der Helfer schickt.
# Nur für Programme, die den Dauertest kennen (Marke beachten: kein System-Menü, keine Einstellungen, kein Update) –
# die Tekk-Maschine kann das ab 0.45.
APP_SOCK = {"bardhero": "/tmp/bardhero-spiel.sock", "tekk": "/tmp/tekk-ui.sock"}
APP_TASTEN = ["MENU", "MIXER", "CTRL", "ZS3", "ALT", "TEMPO", "PAD", "F1", "STOP", "PLAY", "F2", "BACK", "UP", "SEL",
              "F3", "LEFT", "DOWN", "RIGHT", "F4", "DREH1", "DREH2", "DREH3", "DREH4"]      # ohne REC; nie BACK_LANG


APP_AB = {"bardhero": ("/zynthian/zynthian-my-data/bard-hero/VERSION", (1, 4)),
          "tekk": ("/zynthian/zynthian-my-data/tekk-maschine/VERSION", (0, 45))}


def kennt_dauertest(ziel):
    """Wahllos gedrückt wird nur in Programmen, die die Sperre des Dauertests kennen – eine ältere Fassung
    würde auf Zufallstasten hin auch ausschalten, aktualisieren oder Einstellungen ändern."""
    if ziel in ("zynthian", "dj"):
        return True
    if ziel == "imres":
        return bool((http("http://127.0.0.1:8790/zyn/status", zeit=3) or {}).get("kennt_dauertest"))
    if ziel in APP_AB and ziel in APP_SOCK:
        try:
            with open(APP_AB[ziel][0], encoding="utf-8") as f:
                v = tuple(int(x) for x in re.findall(r"\d+", f.read())[:2])
            return v >= APP_AB[ziel][1]
        except Exception:
            return False
    return False


def an_app(ziel, text):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.setblocking(False)
        s.sendto(text.encode(), APP_SOCK[ziel])
        s.close()
    except OSError:
        pass


def app_zufall(ziel):
    if random.random() < 0.2:                   # mehrere Tasten zusammen (Hotkeys, Ebenen)
        namen = random.sample(APP_TASTEN, random.choice([2, 2, 3]))
        for n in namen:
            an_app(ziel, f"T {n} 1 {time.monotonic():.6f}")
            time.sleep(random.choice([0.02, 0.1, 0.5]))
        if random.random() < 0.3:
            an_app(ziel, f"D {random.randrange(4)} {random.choice([-3, 1, 2])}")
        for n in reversed(namen):
            an_app(ziel, f"T {n} 0 {time.monotonic():.6f}")
        return
    if random.random() < 0.75:
        name = random.choice(APP_TASTEN)
        an_app(ziel, f"T {name} 1 {time.monotonic():.6f}")
        time.sleep(random.choice([0.05, 0.05, 0.3, 1.0]))
        an_app(ziel, f"T {name} 0 {time.monotonic():.6f}")
    else:
        an_app(ziel, f"D {random.randrange(4)} {random.choice([-5, -1, 1, 1, 3, 12])}")


def dj_zufall():
    """Tasten 1–20 und die vier Regler, so wie der DJ-Helfer sie an Mixxx gibt (BACK und MENU lässt der Helfer aus).
    Alles geht durch den Hotkey-Erkenner des Helfers – auch mehrere Tasten zusammen und Tasten + Regler."""
    erlaubt = [n for n in range(1, 21) if n not in (1, 9, 10, 13)]         # ohne MENU, REC, STOP, BACK
    if random.random() < 0.25:
        namen = random.sample(erlaubt, random.choice([2, 2, 3]))
        for nr in namen:
            an_helfer(f"T {nr} 1")
            time.sleep(random.choice([0.02, 0.1, 0.6]))
        if random.random() < 0.4:
            for _ in range(random.randint(1, 4)):
                an_helfer(f"D {random.randint(1, 4)} {random.choice([-3, -1, 1, 2])}")
        for nr in reversed(namen):
            an_helfer(f"T {nr} 0")
        return
    if random.random() < 0.7:
        nr = random.choice([n for n in range(1, 25) if n not in (1, 9, 13)])     # ohne MENU, REC, BACK
        an_helfer(f"T {nr} 1")
        time.sleep(random.choice([0.05, 0.05, 0.3, 1.2]))
        an_helfer(f"T {nr} 0")
    else:
        an_mixxx(random.randint(1, 4), 64 + random.choice([-5, -1, 1, 1, 3, 12]))


def dj_spielen(deck):
    """Zufälligen Titel ins Deck laden und starten (über die Handy-Seite des DJ-Pults)."""
    basis = f"http://127.0.0.1:{web_port()}"
    j = http(basis + "/api/bib?q=", zeit=10) or {}
    titel = j.get("titel") or []
    if not titel:
        return "keine Titel in der Bibliothek"
    t = random.choice(titel)
    r = http(basis + "/api/bib/laden", {"id": t.get("id"), "deck": deck}, zeit=25)
    if r is None or r.get("fehler"):
        return "Laden ging nicht: " + str((r or {}).get("fehler") or "keine Antwort")
    time.sleep(4)
    an_mixxx(114, deck)
    return f"Deck {'A' if deck == 1 else 'B'} spielt „{str(t.get('title') or t.get('titel') or '?')[:40]}“"


def buehne_spielen():
    r = http("http://127.0.0.1:8790/zyn/taste", {"name": "PLAY", "art": "kurz"})
    return "PLAY gedrückt – die Band spielt" if r is not None else "PLAY ging nicht"


class Noten:
    """Spielt im Mischpult Töne über einen virtuellen MIDI-Anschluss (so, als wäre ein Keyboard angesteckt).
    Ob sie ankommen, hängt davon ab, ob eine Spur auf MIDI hört – das Mischpult meldet in /run/zynsimple-spielt,
    wenn Ton anliegt; daraus liest der Bericht „Ton kam an“."""
    TOENE = [50, 53, 55, 57, 60, 62, 65, 67]

    def __init__(self):
        self.fd = None
        self.an = None
        self.zahl = 0
        self.grund = ""
        try:
            karten = open("/proc/asound/cards").read()
            if "VirMIDI" not in karten:
                _lauf(["modprobe", "snd-virmidi", "midi_devs=1"], 6)
                time.sleep(1)
                karten = open("/proc/asound/cards").read()
            m = re.search(r"^\s*(\d+)\s+\[[^\]]*\]:\s+VirMIDI", karten, re.M)
            self.grund = "kein virtueller MIDI-Anschluss"
            if m:
                # Ein Anschluss kann schon belegt sein (DJ-Helfer, Mixxx-Controller „VirMIDI 4-0“ …) – dann den nächsten
                for d in range(8):
                    pf = f"/dev/snd/midiC{m.group(1)}D{d}"
                    if not os.path.exists(pf):
                        break
                    try:
                        self.fd = os.open(pf, os.O_WRONLY | os.O_NONBLOCK)
                        self.grund = ""
                        break
                    except OSError as x:
                        self.grund = f"virtueller MIDI-Anschluss belegt ({x.strerror})"
        except Exception as x:
            self.fd = None
            self.grund = f"virtueller MIDI-Anschluss: {x}"

    def _schreiben(self, b):
        if self.fd is None:
            return
        try:
            os.write(self.fd, bytes(b))
        except OSError:
            pass

    def naechster(self):
        if self.an is not None:
            self._schreiben([0x80, self.an, 0])
        self.an = random.choice(self.TOENE)
        self._schreiben([0x90, self.an, 90])
        self.zahl += 1 if self.fd is not None else 0

    def aus(self):
        if self.an is not None:
            self._schreiben([0x80, self.an, 0])
            self.an = None
        if self.fd is not None:
            self._schreiben([0xB0, 123, 0])     # alle Noten aus
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None


# ---------------------------------------------------------------------------------------------
# Der Lauf
# ---------------------------------------------------------------------------------------------
def stand_schreiben(d):
    try:
        os.makedirs(DATEN, exist_ok=True)
        with open(STAND + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(STAND + ".neu", STAND)
    except OSError:
        pass


def stand_lesen():
    try:
        with open(STAND, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d["laeuft"] = bool(d.get("laeuft")) and aktiv(EINHEIT)
    return d


def abschnitt(prog, sekunden, schlaf=time.sleep, uhr=time.time):
    """Ein Programm: hin wechseln, bleiben, messen. Liefert ein Wörterbuch für den Bericht."""
    ziel, dienst, name = prog
    e = {"name": name, "ziel": ziel, "beginn": uhr(), "meldung": "", "aktion": "", "abbruch": False}
    # 1) wechseln und Zeit nehmen
    t0 = uhr()
    if not aktiv(dienst):
        wechseln(ziel)
    while uhr() - t0 < WECHSEL_GRENZE and not (aktiv(dienst) and bereit(ziel)):
        if os.path.exists(STOPP):
            e["abbruch"] = True
            return e
        marke()
        schlaf(1)
    e["wechsel"] = round(uhr() - t0, 1)
    if not aktiv(dienst):
        e["meldung"] = f"HÄNGT: nach {WECHSEL_GRENZE} s nicht gestartet"
        e["fehler"] = True
        return e
    if not bereit(ziel):
        e["meldung"] = f"gestartet, aber nach {WECHSEL_GRENZE} s nicht bedienbar"
        e["fehler"] = True
    # 2) bleiben, etwas klingen lassen, messen
    noten = Noten() if ziel == "zynthian" else None
    tasten = TASTEN_AN and ziel != "zynthian" and kennt_dauertest(ziel)
    lasten, temps, freie = [], [], []
    ton = False
    getan = 0
    start = uhr()
    while uhr() - start < sekunden:
        if os.path.exists(STOPP):
            e["abbruch"] = True
            break
        vergangen = uhr() - start
        try:
            if ziel == "dj" and getan == 0 and vergangen >= 15:
                e["aktion"] = dj_spielen(1)
                getan = 1
            elif ziel == "dj" and getan == 1 and vergangen >= sekunden / 2:
                e["aktion"] += " · " + dj_spielen(2)
                getan = 2
            elif ziel == "imres" and getan == 0 and vergangen >= 20:
                e["aktion"] = buehne_spielen()
                getan = 1
        except Exception as x:               # eine misslungene Aktion ist kein Grund, den Test zu beenden
            e["aktion"] += f" (Aktion: {x})"
            getan += 1
        # zwischen zwei Messungen: im Mischpult alle 2 s ein Ton; in DJ-Pult und Bühne wahllose Tasten
        for _ in range(TAKT // 2):
            marke()
            if noten:
                noten.naechster()
            if tasten and vergangen >= 30:
                for _ in range(random.randint(1, 5)):
                    try:
                        if ziel == "dj":
                            dj_zufall()
                        elif ziel == "imres":
                            bb_zufall()
                        else:
                            app_zufall(ziel)
                    except Exception:
                        pass
                    e["tasten"] = e.get("tasten", 0) + 1
            schlaf(2)
        m = messen()
        lasten.append(m.get("last", 0))
        temps.append(m.get("temp", 0))
        freie.append(m.get("frei", 0))
        if ziel == "zynthian":
            try:
                ton = ton or uhr() - os.path.getmtime(SPIELT) < 30
            except OSError:
                pass
        if not aktiv(dienst):
            schlaf(3)
            if not aktiv(dienst):
                if ergebnis(dienst) == "success":
                    e["meldung"] = "von Hand das Programm gewechselt – Test beendet"
                    e["abbruch"] = True
                else:
                    e["meldung"] = f"ABSTURZ nach {int(uhr() - start)} s ({ergebnis(dienst)})"
                    e["fehler"] = True
                break
    if noten:
        noten.aus()
        e["aktion"] = (f"{noten.zahl} Töne gespielt · Ton kam an: {'ja' if ton else 'nein (keine Spur hört auf MIDI?)'}"
                       if noten.zahl else f"{noten.grund or 'kein virtueller MIDI-Anschluss'} – ohne Töne")
    e["ende"] = uhr()
    if ziel == "imres":                       # Barden Beats zählt seine Ruckler selbst (Bild oder Ton stand kurz)
        j = http("http://127.0.0.1:8790/zyn/haenger", zeit=4) or {}
        e["ruckler"] = sum(1 for h in (j.get("liste") or [])
                           if isinstance(h, dict) and isinstance(h.get("t"), (int, float))
                           and (h["t"] if h["t"] < 1e11 else h["t"] / 1000) >= e["beginn"])
    e["last"] = round(max(lasten), 2) if lasten else 0
    e["last_mittel"] = round(sum(lasten) / len(lasten), 2) if lasten else 0
    e["temp"] = round(max(temps), 1) if temps else 0
    e["frei"] = min(freie) if freie else 0
    e["aussetzer"], e["kernel"] = wache_auswerten(e["beginn"], e["ende"] + TAKT)
    # Mixxx startet nach einem Absturz von selbst neu (dj-sitzung.sh) – der Dienst bleibt also „aktiv“. Damit der
    # Absturz trotzdem zählt, schreibt die Sitzung jeden in MIXXX_ABSTUERZE (bis 6.91 blieb das unbemerkt: „Fehler 0“).
    if ziel == "dj":
        n = mixxx_abstuerze(e["beginn"], e["ende"] + 5)
        if n:
            e["fehler"] = True
            e["meldung"] = (e["meldung"] + " · " if e["meldung"] else "") + \
                f"Mixxx {n}× abgestürzt (von selbst neu gestartet, Bericht im Diagnose-Ordner)"
    return e


MIXXX_ABSTUERZE = os.environ.get("ZS_DT_MIXXX_ABSTUERZE", "/run/zynsimple-mixxx-abstuerze")


def mixxx_abstuerze(von, bis):
    """Wie oft ist Mixxx zwischen von und bis abgestürzt? (Zeilen „zeit rückgabe“ von dj-sitzung.sh)"""
    n = 0
    try:
        with open(MIXXX_ABSTUERZE, encoding="utf-8") as f:
            for z in f:
                try:
                    t = float(z.split()[0])
                except (ValueError, IndexError):
                    continue
                n += von <= t <= bis
    except OSError:
        pass
    return n


def kurzfassung(liste, beginn, ende):
    fehler = [x for x in liste if x.get("fehler")]
    aus = sum(x.get("aussetzer", 0) for x in liste)
    wechsel = [x["wechsel"] for x in liste if "wechsel" in x]
    kern = sum(len(x.get("kernel") or []) for x in liste)
    dauer = (ende - beginn) / 3600
    text = (f"{dauer:.1f} h · {len(liste)} Wechsel"
            + (f" (⌀ {sum(wechsel) / len(wechsel):.0f} s, längster {max(wechsel):.0f} s)" if wechsel else "")
            + f" · {len(fehler)} Abstürze/Hänger · {aus} Ton-Aussetzer"
            + (f" · {kern} Kernel-Meldungen" if kern else ""))
    return ("✓ " if not fehler and not kern else "⚠ ") + text


def bericht(liste, beginn, ende, grund, nur=None):
    z = [f"ZynSimple Dauertest{' · nur ' + ', '.join(nur) if nur else ''} · {time.strftime('%F %H:%M', time.localtime(beginn))} bis "
         f"{time.strftime('%F %H:%M', time.localtime(ende))} · beendet: {grund}",
         kurzfassung(liste, beginn, ende), ""]
    # je Programm zusammengefasst
    z.append("Je Programm:")
    for _, _, name in PROGRAMME:
        teil = [x for x in liste if x["name"] == name]
        if not teil:
            continue
        w = [x["wechsel"] for x in teil if "wechsel" in x]
        z.append(f"  {name:14s} {len(teil):3d}×  Wechsel ⌀ {sum(w) / len(w):5.1f} s (max {max(w):5.1f})  "
                 f"Aussetzer {sum(x.get('aussetzer', 0) for x in teil):4d}  Last max {max(x.get('last', 0) for x in teil):5.2f}  "
                 f"wärmste {max(x.get('temp', 0) for x in teil):4.1f} °C  wenigster Speicher "
                 f"{min((x.get('frei') or 0) for x in teil)} MB  Fehler {sum(1 for x in teil if x.get('fehler'))}" if w else
                 f"  {name:14s} {len(teil):3d}×  nie gestartet")
    z += ["", "Verlauf:"]
    for x in liste:
        z.append(f"  {time.strftime('%H:%M:%S', time.localtime(x['beginn']))}  {x['name']:14s} Wechsel {x.get('wechsel', 0):5.1f} s  "
                 f"Aussetzer {x.get('aussetzer', 0):3d}  Last {x.get('last_mittel', 0):4.2f}/{x.get('last', 0):4.2f}  "
                 f"{x.get('temp', 0):4.1f} °C  frei {x.get('frei', 0)} MB  {x.get('aktion', '')}"
                 + (f" · {x['tasten']} Zufalls-Eingaben" if x.get("tasten") else "")
                 + (f" · {x['ruckler']} Ruckler (von der Bühne gemeldet)" if x.get("ruckler") else "")
                 + (f"  ← {x['meldung']}" if x.get("meldung") else ""))
        for k in x.get("kernel") or []:
            z.append(f"            {k}")
    return "\n".join(z) + "\n"


def fehler_lesen(seit):
    """Ausnahmen, die das Mischpult beim wahllosen Drücken gemeldet hat (zynsimple/dauertest.py schreibt sie auf)."""
    try:
        if os.path.getmtime(FEHLER_LOG) < seit:
            return ""
        with open(FEHLER_LOG, encoding="utf-8", errors="replace") as f:
            return f.read()[-20000:]
    except OSError:
        return ""


BERICHT_ORDNER = os.environ.get("ZS_DT_BERICHTE", "/zynthian/zynthian-my-data")


def app_berichte(seit):
    """Fehlerberichte, die Programme mit eigenem Bericht-Ordner (Tekk-Maschine …) während des Tests angelegt haben –
    egal ob schon hochgeladen (gesendet) oder noch wartend (offen). Rückgabe: Text für den Bericht."""
    z = []
    try:
        programme = sorted(os.listdir(BERICHT_ORDNER))
    except OSError:
        return ""
    for prog in programme:
        for teil in ("offen", "gesendet"):
            o = os.path.join(BERICHT_ORDNER, prog, "berichte", teil)
            try:
                namen = sorted(os.listdir(o))
            except OSError:
                continue
            for n in namen:
                pf = os.path.join(o, n)
                try:
                    if os.path.getmtime(pf) < seit:
                        continue
                    with open(pf, encoding="utf-8", errors="replace") as f:
                        kopf = [x.strip() for x in f.read(3000).splitlines() if x.strip()][:4]
                except OSError:
                    continue
                z.append(f"  {prog}/{n} ({'hochgeladen' if teil == 'gesendet' else 'wartet aufs Hochladen'})")
                z += [f"      {x[:160]}" for x in kopf]
    return "\n".join(z)


def runde_fuer(nur=None, da=None):
    """Welche Programme kommen dran? nur = Liste von Schlüsseln (z. B. ["tekk"]) für einen gezielten Stresstest,
    sonst alle eingerichteten. Das Mischpult kommt zuletzt: so ist sein Stand schon gesichert, bevor dort gedrückt wird."""
    runde = vorhanden() if da is None else da
    if nur:
        runde = [p for p in runde if p[0] in nur]
    return runde[1:] + runde[:1] if runde and runde[0][0] == "zynthian" else runde


def lauf(stunden, minuten, nur=None):
    for pfad in (STOPP, FEHLER_LOG):
        try:
            os.remove(pfad)
        except OSError:
            pass
    runde = runde_fuer(nur)
    if not runde:
        stand_schreiben({"laeuft": False, "ergebnis": "✗ Dieses Programm ist nicht eingerichtet – nichts getestet",
                         "grund": "nicht eingerichtet"})
        return
    beginn = time.time()
    schluss = beginn + stunden * 3600
    liste, grund = [], "Zeit um"
    basis = {"laeuft": True, "beginn": beginn, "bis": schluss, "runde": [p[2] for p in runde], "nur": bool(nur)}
    stand_schreiben(dict(basis, jetzt="Stand sichern", nr=0, bisher=""))
    # 1) Mischpult ordentlich beenden (es speichert dabei), dann den Stand sichern – erst danach beginnt der Test
    _lauf(["systemctl", "stop", "zynthian"], 60)
    warten_bis_aus(["zynthian", "imres-buehne"])
    try:
        sichern()
    except Exception as x:
        print("Sichern:", x)
    test_hotkeys()
    marke()
    i = 0
    try:
        while time.time() < schluss:
            prog = runde[i % len(runde)]
            i += 1
            stand_schreiben(dict(basis, jetzt=prog[2], nr=i, bisher=kurzfassung(liste, beginn, time.time()) if liste else ""))
            if not aktiv(prog[1]) and prog[0] in ("zynthian", "imres"):
                try:                             # jede Runde beginnt mit dem Stand von vor dem Test
                    zurueckspielen(behalten=True)
                except Exception as x:
                    print("Zurückspielen:", x)
                test_hotkeys()
            e = abschnitt(prog, minuten * 60)
            if "wechsel" in e:
                liste.append(e)
            if e.get("abbruch"):
                grund = e.get("meldung") or "gestoppt (BACK gehalten)"
                break
            if len(runde) == 1 and time.time() < schluss:
                # nur ein Programm: zwischendurch ganz beenden und neu starten – prüft auch Start und Ende
                _lauf(["systemctl", "restart" if prog[0] == "zynthian" else "stop", prog[1]], 90)
    finally:
        ende = time.time()
        # 2) alles anhalten, Stand von vorher zurückspielen, Sperre aufheben, zurück ins Mischpult
        for _, dienst, _n in PROGRAMME:
            if aktiv(dienst):
                _lauf(["systemctl", "stop", dienst], 60)
        warten_bis_aus([p[1] for p in PROGRAMME])
        try:
            zurueckspielen()
        except Exception as x:
            print("Zurückspielen:", x)
        for pfad in (MARKE, STOPP):
            try:
                os.remove(pfad)
            except OSError:
                pass
        kurz = kurzfassung(liste, beginn, ende)
        ausnahmen = fehler_lesen(beginn)
        if ausnahmen:
            kurz = kurz.replace("✓ ", "⚠ ") + f" · {ausnahmen.count('=== ')} Fehler im Mischpult"
        andere = app_berichte(beginn)
        if andere:
            kurz = kurz.replace("✓ ", "⚠ ") + f" · {sum(1 for x in andere.splitlines() if x.startswith('  ') and not x.startswith('      '))} Fehlerberichte der Programme"
        datei = ""
        try:
            os.makedirs(DIAG, exist_ok=True)
            datei = os.path.join(DIAG, f"dauertest-{time.strftime('%F_%H%M', time.localtime(beginn))}.txt")
            with open(datei, "w", encoding="utf-8") as f:
                f.write(bericht(liste, beginn, ende, grund, [p[2] for p in runde] if nur else None))
                if ausnahmen:
                    f.write("\nFehler im Mischpult beim wahllosen Drücken (jede Stelle einmal):\n" + ausnahmen)
                if andere:
                    f.write("\nFehlerberichte der Programme während des Tests (die ganzen Berichte liegen im Diagnose-Repository"
                            " bzw. im Ordner berichte des Programms):\n" + andere + "\n")
        except OSError:
            datei = ""
        stand_schreiben({"laeuft": False, "beginn": beginn, "ende": ende, "ergebnis": kurz, "grund": grund,
                         "datei": os.path.basename(datei)})
        wechseln("zynthian")
        print(kurz)


def start(stunden, minuten, nur=None):
    if aktiv(EINHEIT):
        return "Der Dauertest läuft schon"
    nur = [k for k in (nur or []) if k in {p[0] for p in PROGRAMME}]
    if nur and not runde_fuer(nur):
        return "Dieses Programm ist nicht eingerichtet – erst einmal starten, dann testen"
    hier = os.path.abspath(__file__)
    r = _lauf(["systemd-run", "--unit", EINHEIT, "--collect", "--quiet", "--nice=5", sys.executable or "/usr/bin/python3",
               hier, "lauf", "--stunden", str(stunden), "--minuten", str(minuten)] + (["--nur", ",".join(nur)] if nur else []), 15)
    if r is None or r.returncode != 0:
        return "Dauertest ließ sich nicht starten" + (f": {r.stderr.strip()[:80]}" if r else "")
    if nur:
        namen = ", ".join(p[2] for p in PROGRAMME if p[0] in nur)
        return f"Stresstest läuft: {stunden:g} Stunden nur {namen} – alle {minuten:g} Minuten beendet und neu gestartet"
    return f"Dauertest läuft: {stunden:g} Stunden, alle {minuten:g} Minuten das nächste Programm"


def stopp():
    try:
        open(STOPP, "w").close()
    except OSError:
        pass
    return "Dauertest wird beendet – der Bericht kommt gleich"


def _zahl(name, vorgabe):
    try:
        return float(sys.argv[sys.argv.index(name) + 1])
    except (ValueError, IndexError):
        return vorgabe


if __name__ == "__main__":
    was = sys.argv[1] if len(sys.argv) > 1 else "stand"
    std, mi = _zahl("--stunden", 6.0), max(1.0, _zahl("--minuten", 5.0))
    nur_ = sys.argv[sys.argv.index("--nur") + 1].split(",") if "--nur" in sys.argv[:-1] else None
    if was == "lauf":
        # Wird der Test-Dienst von außen beendet (systemctl stop, Neustart der Zentrale): SIGTERM wie ein Stopp behandeln,
        # damit der finally-Teil von lauf() trotzdem alles auf den Stand von vorher zurücksetzt
        import signal

        def _beenden(*_a):
            raise SystemExit(0)
        signal.signal(signal.SIGTERM, _beenden)
        signal.signal(signal.SIGHUP, _beenden)
        lauf(std, mi, nur_)
    elif was == "start":
        print(start(std, mi, nur_))
    elif was == "stopp":
        print(stopp())
    elif was == "wiederherstellen":
        # Der Test wurde hart unterbrochen (Strom weg, Wachhund): beim nächsten Start des Mischpults den Stand
        # von vor dem Test zurückholen (ruft dj/zynthian-start-vor.sh auf, wenn kein Test läuft)
        try:
            frisch = time.time() - os.path.getmtime(MARKE) < 90
        except OSError:
            frisch = False
        if not frisch and zurueckspielen():
            stand_schreiben({"laeuft": False, "ergebnis": "⚠ unterbrochen (Gerät ging aus oder startete neu) – "
                             "Stand von vorher wiederhergestellt", "grund": "unterbrochen"})
            print("Dauertest war unterbrochen – Stand von vorher wiederhergestellt")
    else:
        print(json.dumps(stand_lesen(), ensure_ascii=False))
