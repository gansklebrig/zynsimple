# -*- coding: utf-8 -*-
"""
Zynthian-Zentrale – 🛟 Notfall: feste Rettungs-Abläufe als Knöpfe und ein Terminal (Befehlszeile) für den Ernstfall.

Knöpfe (ABLAEUFE): jeder Knopf startet genau seinen im Code hinterlegten Ablauf – nie einen frei eingegebenen Befehl.
  • Jeder Ablauf läuft losgelöst (systemd-run, eigene Einheit „zynsimple-notfall-…“): startet das Mischpult oder die
    Zentrale dabei neu (ZynSimple neu installieren), läuft er trotzdem zu Ende.
  • Ausgabe in eine Datei auf der Karte (<ZynSimple-Daten>/notfall/<zeit>-<knopf>.log), letzte Zeile „@@ENDE <code>“.
    Die Seite liest sie alle 0,5 s weiter (GET /api/notfall/lauf?ab=<byte>) – auch nach einem Neustart der Zentrale.
  • Immer nur ein Ablauf gleichzeitig.

Terminal (Befehlszeile): Befehl eingeben → „bash -lc“ mit Zeitgrenze, Ausgabe streamt, Abbrechen, Verlauf ↑↓.
Es läuft als root wie die Zentrale – darum gelten strenge Schranken (siehe darf_terminal):
  • ohne gesetzte PIN der Zentrale gibt es gar kein Terminal (Hinweis „erst eine PIN setzen“), die Knöpfe gehen trotzdem;
  • im Heimnetz: nur von privaten Adressen (nicht Tailscale 100.64/10), nur mit der PIN der Zentrale (auch vom
    Gerät selbst), nur mit einem Host-Namen aus dem eigenen Netz (gegen DNS-Rebinding);
  • über den Fernzugriff (Tailscale Funnel = öffentliches Internet): standardmäßig AUS; einschaltbar nur im Heimnetz
    („Terminal auch von unterwegs“), dann nur angemeldet UND mit frisch bestätigtem Passwort (fern.py, 15 min);
  • eine Terminal-Sitzung endet nach 15 min ohne Eingabe und gilt nur für den, der sie geöffnet hat;
  • POST nur mit JSON und nie von einer fremden Seite (Origin);
  • jede Sitzung und jeder Befehl landen in terminal.log – Passwörter, Schlüssel und PINs geschwärzt.

Eingehängt wird das wie zentrale_extra: dj/zentrale.py ruft notfall.einhaengen(Handler) auf (AussenHandler erbt davon).
Nur Standardbibliothek. Pfade über Umgebungsvariablen umstellbar (tests/notfall_test.py).
"""
import hmac
import ipaddress
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse

HIER = os.path.dirname(os.path.abspath(__file__))
MEIN = os.environ.get("ZS_MEIN", "/zynthian/zynthian-my-data")
ZS = os.environ.get("ZS_NOTFALL_ZS", os.path.join(MEIN, "zynsimple"))
ORDNER = os.environ.get("ZS_NOTFALL_DIR", os.path.join(ZS, "notfall"))
TERMINAL_LOG = os.environ.get("ZS_TERMINAL_LOG", os.path.join(ZS, "terminal.log"))
EINSTELLUNG = os.path.join(ORDNER, "einstellung.json")
LAUF = os.path.join(ORDNER, "lauf.json")
RUN = os.environ.get("ZS_RUN", "/run")
REPO = "gansklebrig/zynsimple"
BEHALTEN = 20                        # so viele Protokolle alter Abläufe bleiben liegen
START_AKTION_FRISCH_S = 120                                            # jüngerer Start-Auftrag = gerade gewollt, bleibt
PLATZ_ZS_MB = int(os.environ.get("ZS_NOTFALL_PLATZ_ZS_MB", "100"))     # „ZynSimple neu installieren“ braucht so viel frei
PLATZ_APP_MB = int(os.environ.get("ZS_NOTFALL_PLATZ_APP_MB", "300"))   # Tekk-Maschine, Bard Hero, Barden Beats (mit Klängen)
TERMINAL_UNTAETIG_S = 15 * 60        # Terminal-Sitzung endet nach 15 min ohne Eingabe
TERMINAL_ZEIT = (5, 600, 120)        # Zeitgrenze je Befehl: mindestens, höchstens, Vorgabe (Sekunden)
TERMINAL_PUFFER = 2_000_000          # so viel Ausgabe hält eine Sitzung höchstens (ältere fällt vorne weg)
TERMINAL_MAX_SITZUNGEN = 4
TERMINAL_LOG_MAX = 512 * 1024
BEFEHL_MAX = 4000


# =============================================================================================================
# Die festen Abläufe
# =============================================================================================================
def _q(s):
    return shlex.quote(str(s))


def _arbeitsordner():
    """Auf der Karte arbeiten, nicht in /tmp (liegt im Arbeitsspeicher) – fällt nur notfalls auf /tmp zurück"""
    return (f'ARBEIT={_q(os.path.join(MEIN, ".notfall-arbeit"))}\n'
            'if ! mkdir -p "$ARBEIT" 2>/dev/null || [ "$(df -Pm "$ARBEIT" 2>/dev/null | awk \'NR==2{print $4}\')" -lt 400 ] 2>/dev/null; then\n'
            '  echo "Wenig Platz auf der Karte – arbeite in /tmp"; ARBEIT=/tmp/zynsimple-notfall-arbeit\n'
            'fi\n'
            'rm -rf "$ARBEIT" && mkdir -p "$ARBEIT" && cd "$ARBEIT" || exit 1\n')


def _platz(mb):
    """Vor jedem „neu installieren“: genug Platz auf der Karte? Sonst klarer Abbruch – nichts wird angefasst."""
    return (f'FREI=$(df -Pm {_q(MEIN)} 2>/dev/null | awk \'NR==2{{print $4}}\')\n'
            f'if [ -n "$FREI" ] && [ "$FREI" -lt {int(mb)} ] 2>/dev/null; then\n'
            f'  echo "Zu wenig Platz auf der Karte – nichts geändert (frei: $FREI MB, nötig: {int(mb)} MB)."\n'
            '  echo "Erst Platz schaffen: Zentrale → Speicher oder System & Updates → „Update-Reste aufräumen“."\n'
            '  exit 1\n'
            'fi\n')


def _zynsimple_holen(zweig):
    # genau der Weg, der per SSH geholfen hat: ZIP laden, auspacken, install.sh – nur auf der Karte statt in /tmp
    return (_platz(PLATZ_ZS_MB) + _arbeitsordner()
            + f'echo "SCHRITT 1/3 Lade ZynSimple ({zweig}) von GitHub …"\n'
            + f'curl -fL --retry 3 --connect-timeout 20 -o zs.zip https://codeload.github.com/{REPO}/zip/refs/heads/{zweig} '
              '|| { echo "Kein Internet oder GitHub nicht erreichbar"; exit 1; }\n'
            + 'echo "SCHRITT 2/3 Packe aus …"\n'
            + 'unzip -q -o zs.zip || { echo "Die ZIP-Datei ist kaputt – nochmal versuchen"; exit 1; }\n'
            + f'[ -f zynsimple-{zweig}/install.sh ] || {{ echo "In der ZIP fehlt install.sh"; exit 1; }}\n'
            + 'echo "SCHRITT 3/3 Installiere …"\n'
            + f'bash zynsimple-{zweig}/install.sh\nRC=$?\ncd / && rm -rf "$ARBEIT"\nexit $RC\n')


def _zynsimple_vorher():
    v = os.path.join(ZS, ".vorher")
    return (f'V={_q(v)}\n'
            '[ -f "$V/install.sh" ] || { echo "Es gibt keine gesicherte vorige Version"; exit 1; }\n'
            'echo "Vorige Version: $(cat "$V/VERSION" 2>/dev/null || echo ?)"\n'
            + _platz(PLATZ_ZS_MB) + _arbeitsordner()
            # erst kopieren: install.sh räumt .vorher selbst weg, bevor es die laufende Fassung dorthin schiebt
            + 'cp -a "$V" "$ARBEIT/zynsimple-vorher" || exit 1\n'
            'bash "$ARBEIT/zynsimple-vorher/install.sh"\nRC=$?\ncd / && rm -rf "$ARBEIT"\nexit $RC\n')


def _app_holen(name, repo, ordner, dienst):
    return (f'echo "{name} wird neu geladen und installiert …"\n'
            + _platz(PLATZ_APP_MB) + _arbeitsordner()
            + 'OK=""\n'
            f'for Z in stabil main; do\n'
            f'  echo "SCHRITT 1/3 Lade {name} ($Z) von GitHub …"\n'
            f'  curl -fL --retry 3 --connect-timeout 20 -o app.zip "https://codeload.github.com/{repo}/zip/refs/heads/$Z" && OK=1 && break\n'
            'done\n'
            '[ -n "$OK" ] || { echo "Kein Internet oder GitHub nicht erreichbar"; exit 1; }\n'
            'echo "SCHRITT 2/3 Packe aus …"\n'
            'unzip -q -o app.zip || { echo "Die ZIP-Datei ist kaputt – nochmal versuchen"; exit 1; }\n'
            'SRC=$(dirname "$(ls -d */install.sh | head -n1)")\n'
            '[ -f "$SRC/install.sh" ] || { echo "In der ZIP fehlt install.sh"; exit 1; }\n'
            'echo "SCHRITT 3/3 Installiere …"\n'
            'TMPDIR="$ARBEIT" bash "$SRC/install.sh"\nRC=$?\n'
            f'if [ $RC = 0 ] && systemctl is-active -q {dienst}; then echo "{name} läuft – starte neu"; '
            f'systemctl restart --no-block {dienst}; fi\n'
            'cd / && rm -rf "$ARBEIT"\nexit $RC\n')


def _wechsel(wer):
    """gewollter Wechsel (dj/merker.py): die Wache rettet in der Zeit nicht dazwischen"""
    return f'echo "$(( $(date +%s) + 90 )) {wer}" > {_q(os.path.join(RUN, "zynsimple-wechsel"))} 2>/dev/null\n'


def _py(datei, *args):
    return f'/usr/bin/env python3 {_q(os.path.join(HIER, datei))} ' + " ".join(_q(a) for a in args) + "\n"


OBERFLAECHEN = ("zynthian", "zynsimple-dj", "imres-buehne", "tekk-maschine", "bard-hero")


def _ablaeufe():
    """key → Knopf. skript = fester bash-Text (nichts von außen eingesetzt); zeit = Zeitgrenze in Sekunden."""
    return {
        # ---------------------------------------------------------------- neu installieren
        "zs_stabil": dict(gruppe="ZynSimple", titel="ZynSimple neu installieren (Stabil)", zeit=1800,
                          text="Lädt die geprüfte Fassung von GitHub und installiert sie – genau wie der SSH-Befehl. "
                               "Läuft weiter, auch wenn Mischpult und Zentrale dabei neu starten.",
                          skript=_zynsimple_holen("stabil")),
        "zs_main": dict(gruppe="ZynSimple", titel="ZynSimple neu installieren (Test/main)", zeit=1800,
                        text="Wie oben, aber die neueste, noch nicht ganz geprüfte Fassung (Zweig main).",
                        skript=_zynsimple_holen("main")),
        "zs_vorher": dict(gruppe="ZynSimple", titel="Vorige ZynSimple-Version zurückholen", zeit=1800,
                          text="Spielt die Version vor dem letzten Update wieder ein (liegt auf dem Gerät, ohne Internet).",
                          skript=_zynsimple_vorher()),
        # ---------------------------------------------------------------- neu starten
        "mischpult": dict(gruppe="Neu starten", titel="Mischpult neu starten", zeit=120,
                          text="Startet die Zynthian-Oberfläche (Mischpult) neu. Der Ton setzt dabei kurz aus.",
                          skript=_wechsel("notfall") + 'echo "Mischpult wird neu gestartet …"\n'
                                 'systemctl restart zynthian && sleep 3 && systemctl is-active zynthian\n'),
        "zurueck": dict(gruppe="Neu starten", titel="Zurück ins Mischpult", zeit=120,
                        text="Beendet DJ-Pult, Barden Beats, Tekk-Maschine und Bard Hero und startet das Mischpult "
                             "(wie BACK 10 s halten).",
                        skript='N=$(command -v zynsimple-notfall || echo ' + _q(os.path.join(HIER, "zynsimple-notfall")) + ')\n'
                               'echo "Alle anderen Programme werden beendet, das Mischpult startet …"\n'
                               'bash "$N" zentrale\nsleep 3\nsystemctl is-active zynthian\n'),
        "dj": dict(gruppe="Neu starten", titel="DJ-Pult / Mixxx neu starten", zeit=180,
                   text="Läuft das DJ-Pult, wird es neu gestartet – sonst gestartet.",
                   skript=_wechsel("notfall-dj") +
                   'if systemctl is-active -q zynsimple-dj; then echo "DJ-Pult wird neu gestartet …"; systemctl restart zynsimple-dj\n'
                   'else echo "DJ-Pult wird gestartet …"; D=$(command -v zynsimple-dj || echo /usr/local/bin/zynsimple-dj); "$D" dj; fi\n'
                   'sleep 5\nsystemctl is-active zynsimple-dj\n'),
        "jack": dict(gruppe="Neu starten", titel="Ton-Server (JACK) neu starten", zeit=180,
                     text="Startet JACK neu und danach das Programm, das gerade lief. Der Ton ist dabei einige Sekunden weg.",
                     skript=_wechsel("notfall-jack") + 'AKTIV=""\n'
                     f'for D in {" ".join(OBERFLAECHEN)}; do systemctl is-active -q "$D" && AKTIV="$AKTIV $D"; done\n'
                     'echo "Lief gerade:${AKTIV:- nichts}"\necho "JACK wird neu gestartet …"\n'
                     'systemctl restart jack2 || exit 1\nsleep 3\n'
                     'for D in $AKTIV; do echo "$D wird neu gestartet …"; systemctl restart "$D"; done\n'
                     'sleep 2\nsystemctl is-active jack2\n'),
        # ---------------------------------------------------------------- aufräumen & prüfen
        "aufraeumen": dict(gruppe="Aufräumen & prüfen", titel="Dauertest-Sperren und Update-Merker aufräumen", zeit=60,
                           text="Entfernt liegengebliebene Merker in /run (Dauertest, „Update läuft“, alte Start-Aufträge, "
                                "Ziel-Dateien beendeter Programme) – nur was niemand mehr hält.",
                           skript=_py("notfall.py", "aufraeumen")),
        "selbstheilung": dict(gruppe="Aufräumen & prüfen", titel="Selbstheilung jetzt laufen lassen", zeit=90,
                              text="Prüft und repariert Einstellungen, Reste und die DJ-Bibliothek – wie beim Einschalten.",
                              skript=_py("selbstheilung.py") + f'tail -n 25 {_q(os.path.join(ZS, "selbstheilung.log"))} 2>/dev/null\n'),
        "bibliothek": dict(gruppe="Aufräumen & prüfen", titel="Mixxx-Bibliothek reparieren", zeit=1200,
                           text="Prüft die DJ-Bibliothek und repariert sie ohne Zusatzwerkzeug: erst Indizes neu aufbauen, "
                                "sonst Zeile für Zeile alles Lesbare in eine neue Bibliothek retten, sonst die heile Sicherung. "
                                "Nur wenn das DJ-Pult aus ist; die kaputte Fassung bleibt als Kopie liegen.",
                           skript=_py("selbstheilung.py", "--bibliothek")),
        "uebernehmen": dict(gruppe="Aufräumen & prüfen", titel="Alte Bibliothek retten und übernehmen", zeit=1200,
                            text="Rettet die beiseitegelegte kaputte Bibliothek (mixxxdb.sqlite.kaputt-…) und holt daraus "
                                 "Titel, Sterne, BPM, Tonart, Hotcues, Kisten und Playlists in die jetzige – Titel über den "
                                 "Dateipfad abgeglichen, nichts Vorhandenes wird überschrieben. Nur wenn das DJ-Pult aus ist.",
                            skript=_py("selbstheilung.py", "--uebernehmen")),
        "senden": dict(gruppe="Aufräumen & prüfen", titel="Fehlermeldungen jetzt senden", zeit=300,
                       text="Schickt die gesammelten Fehlerberichte sofort ins Diagnose-Repository.",
                       skript=_py("diagnose-hochladen.py", "--jetzt")),
        # ---------------------------------------------------------------- andere Programme
        "tekk": dict(gruppe="Andere Programme", titel="Tekk-Maschine neu installieren", zeit=1800,
                     text="Lädt die Tekk-Maschine frisch von GitHub und installiert sie (Projekte und Klänge bleiben).",
                     skript=_app_holen("Tekk-Maschine", "gansklebrig/tekkkeee", "tekk-maschine", "tekk-maschine")),
        "bardhero": dict(gruppe="Andere Programme", titel="Bard Hero neu installieren", zeit=1800,
                         text="Lädt Bard Hero frisch von GitHub und installiert es (Rekorde bleiben).",
                         skript=_app_holen("Bard Hero", "gansklebrig/Bard-Hero", "bard-hero", "bard-hero")),
        "barden": dict(gruppe="Andere Programme", titel="Barden Beats neu installieren", zeit=1800,
                       text="Holt den neuesten Stand von Barden Beats (git) und richtet ihn ein.",
                       skript='B=/usr/local/bin/imres-modus\n'
                              '[ -x "$B" ] || { echo "Barden Beats ist nicht installiert – im Mischpult unter ⇄ Apps einrichten"; exit 1; }\n'
                              '"$B" aktualisieren\n'),
        # ---------------------------------------------------------------- Gerät
        "neustart": dict(gruppe="Gerät", titel="Zynthian neu starten", zeit=60,
                         text="Startet das ganze Gerät neu (etwa 1 Minute). Die Seite verbindet sich danach von selbst.",
                         skript='echo "Der Zynthian startet neu – die Seite verbindet sich gleich wieder."\nsync\n'
                                'echo "@@ENDE 0" >> "$NOTFALL_LOG"\nsleep 1\nsystemctl reboot\n'),
    }


ABLAEUFE = _ablaeufe()
GRUPPEN = ("ZynSimple", "Neu starten", "Aufräumen & prüfen", "Andere Programme", "Gerät")


def knoepfe():
    return [{"id": k, "titel": a["titel"], "text": a["text"], "gruppe": a["gruppe"]} for k, a in ABLAEUFE.items()]


# =============================================================================================================
# Ablauf starten und verfolgen
# =============================================================================================================
_lock = threading.Lock()
_aktiv_merker = {"t": 0.0, "einheit": "", "an": False}
ENDE = re.compile(rb"^@@ENDE (\d+)\s*$", re.M)
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r(?!\n)")


def _json_lesen(pfad, sonst=None):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return sonst


def _json_schreiben(pfad, d):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    neu = pfad + ".neu"
    with open(neu, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(neu, pfad)


def _einheit_aktiv(einheit):
    """Läuft die systemd-Einheit noch? (höchstens einmal je Sekunde fragen)"""
    m = _aktiv_merker
    if m["einheit"] == einheit and time.time() - m["t"] < 1.0:
        return m["an"]
    try:
        r = subprocess.run(["systemctl", "is-active", einheit], capture_output=True, text=True, timeout=5)
        an = r.stdout.strip() in ("active", "activating", "reloading")
    except Exception:
        an = False
    m.update(t=time.time(), einheit=einheit, an=an)
    return an


def _pid_lebt(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def _alte_weg():
    try:
        namen = sorted(n for n in os.listdir(ORDNER) if n.endswith(".log"))
    except OSError:
        return
    for n in namen[:-BEHALTEN]:
        for p in (n, n[:-4] + ".sh"):
            try:
                os.remove(os.path.join(ORDNER, p))
            except OSError:
                pass


def starten(knopf, wer=""):
    """Startet den festen Ablauf <knopf> losgelöst. → Text für die Seite"""
    a = ABLAEUFE.get(str(knopf))
    if a is None:
        raise ValueError("Unbekannter Knopf")
    with _lock:
        alt = stand()
        if alt and alt.get("laeuft"):
            raise ValueError(f"Es läuft noch: {alt.get('titel')} – erst abwarten")
        os.makedirs(ORDNER, exist_ok=True)
        kennung = time.strftime("%Y%m%d-%H%M%S") + "-" + knopf
        log = os.path.join(ORDNER, kennung + ".log")
        skript = os.path.join(ORDNER, kennung + ".sh")
        with open(skript, "w", encoding="utf-8") as f:
            f.write("#!/bin/bash\n# 🛟 Notfall-Ablauf aus dj/notfall.py – fest im Code hinterlegt\n" + a["skript"])
        with open(log, "w", encoding="utf-8") as f:
            f.write(f"▶ {a['titel']} · {time.strftime('%d.%m.%Y %H:%M:%S')}{' · ' + wer if wer else ''}\n")
        huelle = (f"export NOTFALL_LOG={_q(log)}; timeout -k 15 {int(a['zeit'])} /bin/bash {_q(skript)} >> {_q(log)} 2>&1; "
                 f"RC=$?; [ $RC = 124 ] && echo '⏱ Zeitgrenze erreicht – abgebrochen' >> {_q(log)}; "
                 f"grep -q '^@@ENDE ' {_q(log)} || echo \"@@ENDE $RC\" >> {_q(log)}")
        einheit = "zynsimple-notfall-" + kennung
        pid = None
        if shutil.which("systemd-run"):
            r = subprocess.run(["systemd-run", "--no-block", "--collect", "--unit", einheit, "--setenv=HOME=/root",
                                "--setenv=LANG=C.UTF-8", "--setenv=PATH=" + os.environ.get("PATH", "/usr/sbin:/usr/bin:/sbin:/bin"),
                                "/bin/bash", "-c", huelle], capture_output=True, text=True, timeout=20)
            if r.returncode != 0:
                with open(log, "a", encoding="utf-8") as f:
                    f.write((r.stderr or r.stdout or "systemd-run ging nicht").strip() + "\n@@ENDE 1\n")
                raise RuntimeError("Konnte den Ablauf nicht starten: " + (r.stderr or r.stdout or "?").strip()[-200:])
        else:                                           # ohne systemd (Tests, PC): eigener Prozess, eigene Sitzung
            pid = subprocess.Popen(["/bin/bash", "-c", huelle], start_new_session=True, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
            einheit = ""
        _json_schreiben(LAUF, {"kennung": kennung, "knopf": knopf, "titel": a["titel"], "start": time.time(),
                               "log": log, "einheit": einheit, "pid": pid})
        _alte_weg()
    return f"{a['titel']} läuft – die Ausgabe steht hier"


def stand(ab=None):
    """Letzter (oder laufender) Ablauf. ab=Byte-Stelle → zusätzlich der neue Text ab dort."""
    d = _json_lesen(LAUF)
    if not d or not d.get("log"):
        return None
    log = d["log"]
    try:
        groesse = os.path.getsize(log)
        with open(log, "rb") as f:
            f.seek(max(0, groesse - 4096))
            ende = ENDE.findall(f.read())
    except OSError:
        groesse, ende = 0, []
    code = int(ende[0]) if ende else None
    if code is None:
        if d.get("einheit"):
            laeuft = _einheit_aktiv(d["einheit"]) or time.time() - d.get("start", 0) < 5
        else:
            laeuft = _pid_lebt(d.get("pid"))
    else:
        laeuft = False
    erg = {"kennung": d.get("kennung"), "knopf": d.get("knopf"), "titel": d.get("titel"), "start": d.get("start"),
           "laeuft": laeuft, "code": code,
           "ergebnis": "laeuft" if laeuft else ("ok" if code == 0 else ("fehler" if code is not None else "unterbrochen"))}
    if ab is not None:
        ab = max(0, int(ab))
        if ab > groesse:                              # neue Datei / anderer Ablauf → von vorn
            ab = 0
        with open(log, "rb") as f:
            f.seek(ab)
            roh = f.read(256 * 1024)
        erg["ab"] = ab + len(roh)
        text = roh.decode("utf-8", "replace")
        erg["text"] = ANSI.sub("", "".join(z for z in text.splitlines(True) if not z.startswith("@@ENDE ")))
    return erg


# =============================================================================================================
# Merker aufräumen (Knopf „Dauertest-Sperren und Update-Merker aufräumen“)
# =============================================================================================================
def _merker_modul():
    if HIER not in sys.path:
        sys.path.append(HIER)
    import merker
    return merker


def _prozess_da(muster):
    try:
        return subprocess.run(["pgrep", "-f", muster], capture_output=True, timeout=5).returncode == 0
    except Exception:
        return True                                   # im Zweifel: läuft (dann nichts anfassen)


def _dienst_aktiv(name):
    try:
        return subprocess.run(["systemctl", "is-active", "-q", name], timeout=5).returncode == 0
    except Exception:
        return True


def aufraeumen():
    """Verwaiste Merker weg (dj/merker.py), dazu: Dauertest-Marken, wenn kein Dauertest-Prozess mehr lebt; der Merker
    „Installation läuft“, wenn kein install.sh mehr lebt; ein vergessener Start-Auftrag (älter als 2 min – ein frischer
    gehört zu einem Programmstart, der gerade läuft). Nichts, was jemand hält."""
    m = _merker_modul()
    weg = list(m.aufraeumen(dienst_aktiv=_dienst_aktiv))
    if not _prozess_da("dauertest.py"):
        for p, grund in ((m.DT_MARKE, "Dauertest-Marke ohne Dauertest"), (m.DT_STOPP, "Stopp-Wunsch ohne Dauertest"),
                         (m.DT_AUFRAEUMEN, "Aufräum-Merker ohne Dauertest")):
            if m.loeschen(p):
                weg.append((os.path.basename(p), grund))
    else:
        print("Ein Dauertest-Prozess läuft noch – seine Marken bleiben (beenden: Stabilität → Dauertest beenden)")
    if os.path.exists(m.INSTALLATION) and not _prozess_da("install.sh"):
        if m.loeschen(m.INSTALLATION):
            weg.append((os.path.basename(m.INSTALLATION), "Installation läuft nicht mehr"))
    try:
        alter = time.time() - os.path.getmtime(m.START_AKTION)
    except OSError:
        alter = None                                  # gibt es nicht
    if alter is not None and alter < START_AKTION_FRISCH_S:
        print(f"Start-Auftrag ist frisch ({int(alter)} s) – bleibt (gerade wird ein Programm gestartet)")
    elif alter is not None and m.loeschen(m.START_AKTION):
        weg.append((os.path.basename(m.START_AKTION), "vergessener Start-Auftrag"))
    if os.path.exists(m.KEINE_RETTUNG):
        print(f"Hinweis: {m.KEINE_RETTUNG} liegt da – die Rettung ist von Hand abgeschaltet (bleibt so)")
    for name, grund in weg:
        print(f"✓ weg: {name} – {grund}")
    print(f"Fertig: {len(weg)} Merker entfernt" if weg else "Fertig: nichts Verwaistes gefunden – alles sauber")
    try:
        with open(os.path.join(ZS, "wache.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} NOTFALL: Merker aufgeräumt ({len(weg)})\n")
    except OSError:
        pass
    return weg


# =============================================================================================================
# Einstellung „Terminal auch von unterwegs“
# =============================================================================================================
def einstellung():
    d = _json_lesen(EINSTELLUNG, {}) or {}
    return {"terminal_unterwegs": bool(d.get("terminal_unterwegs", False))}


def einstellen(terminal_unterwegs):
    d = einstellung()
    d["terminal_unterwegs"] = bool(terminal_unterwegs)
    _json_schreiben(EINSTELLUNG, d)
    terminal_protokoll("Heimnetz", "EINSTELLUNG · Terminal von unterwegs " + ("AN" if terminal_unterwegs else "AUS"))
    return d


# =============================================================================================================
# Terminal (Befehlszeile)
# =============================================================================================================
SCHWARZ = [
    (re.compile(r"(?i)\b(https?|ftp|ssh|git)://([^/\s:@]+):[^@\s/]+@"), r"\1://\2:***@"),
    (re.compile(r"\b(ghp_|gho_|ghs_|ghu_|github_pat_|glpat-|xox[bp]-|sk-|tskey-)[A-Za-z0-9_\-]{6,}"), r"\1***"),
    (re.compile(r"(?i)(--?[\w-]*(?:password|passwort|passwd|pass|pw|token|secret|pin|psk|key|auth)[\w-]*(?:\s+|=))(\"[^\"]*\"|'[^']*'|\S+)"), r"\1***"),
    (re.compile(r"(?i)\b(wpa_passphrase\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s+)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1***"),
    (re.compile(r"(?i)(authorization:\s*(?:bearer\s+|basic\s+|token\s+)?)([^\s\"']+)"), r"\1***"),
    (re.compile(r"(\s(?:-u\s*|--user[\s=]+)[^\s:]+:)(\S+)"), r"\1***"),
    (re.compile(r"(?i)\b(password|passwort|psk|wpa-psk|token|pin)(\s+)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1\2***"),
    (re.compile(r"(?i)\b([\w.-]*(?:pass|passwd|passwort|password|pwd|token|secret|geheim|pin|key|schluessel|schlüssel)[\w.-]*)(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1\2***"),
    (re.compile(r"(?i)\b(sshpass\s+-p)\s*\S+"), r"\1 ***"),
    (re.compile(r"(?i)\b(mysql|mariadb)(\b.*?\s-p)\S+"), r"\1\2***"),
]


def schwaerzen(text):
    """Befehlszeile fürs Protokoll – ohne Passwörter, Schlüssel, PINs"""
    t = str(text).replace("\n", " ⏎ ")[:BEFEHL_MAX]
    if re.search(r"(?i)\b(chpasswd|passwd|htpasswd|smbpasswd|openssl\s+passwd)\b", t):
        prog = re.search(r"(?i)\b(chpasswd|passwd|htpasswd|smbpasswd|openssl\s+passwd)\b", t).group(1)
        return f"‹Befehl mit {prog} – Inhalt nicht protokolliert›"
    for muster, ersatz in SCHWARZ:
        t = muster.sub(ersatz, t)
    return t


def terminal_protokoll(wer, text):
    try:
        os.makedirs(os.path.dirname(TERMINAL_LOG), exist_ok=True)
        if os.path.exists(TERMINAL_LOG) and os.path.getsize(TERMINAL_LOG) > TERMINAL_LOG_MAX:
            os.replace(TERMINAL_LOG, TERMINAL_LOG + ".1")
        with open(TERMINAL_LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {wer} · {text}\n")
        try:
            os.chmod(TERMINAL_LOG, 0o600)
        except OSError:
            pass
    except OSError:
        pass


def terminal_protokoll_lesen(n=60):
    try:
        with open(TERMINAL_LOG, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:][::-1]
    except OSError:
        return []


_sitzungen = {}
_t_lock = threading.Lock()


class TerminalFehler(ValueError):
    pass


def _sitzung(sid, kanal, eingabe=False):
    """→ Sitzung oder TerminalFehler. Eine Sitzung gilt nur für den, der sie geöffnet hat (kanal)."""
    with _t_lock:
        s = _sitzungen.get(str(sid or ""))
        if not s or not hmac.compare_digest(s["kanal"], kanal):
            raise TerminalFehler("Terminal-Sitzung ist zu – bitte neu öffnen")
        jetzt = time.time()
        if not s["laeuft"] and jetzt - s["zuletzt"] > TERMINAL_UNTAETIG_S:
            _sitzungen.pop(s["id"], None)
            terminal_protokoll(s["wer"], f"SITZUNG ABGELAUFEN (15 min ohne Eingabe) · {s['id'][:6]}")
            raise TerminalFehler("Terminal-Sitzung nach 15 Minuten ohne Eingabe beendet – bitte neu öffnen")
        if eingabe:
            s["zuletzt"] = jetzt
        return s


def terminal_oeffnen(kanal, wer):
    with _t_lock:
        jetzt = time.time()
        for k, s in list(_sitzungen.items()):            # abgelaufene und zu viele alte wegräumen
            if not s["laeuft"] and jetzt - s["zuletzt"] > TERMINAL_UNTAETIG_S:
                _sitzungen.pop(k, None)
        while len(_sitzungen) >= TERMINAL_MAX_SITZUNGEN:
            alt = min((s for s in _sitzungen.values() if not s["laeuft"]), key=lambda s: s["zuletzt"], default=None)
            if alt is None:
                raise ValueError("Zu viele Terminal-Sitzungen mit laufenden Befehlen – erst abbrechen")
            _sitzungen.pop(alt["id"], None)
        sid = secrets.token_urlsafe(18)
        _sitzungen[sid] = {"id": sid, "kanal": kanal, "wer": wer, "start": jetzt, "zuletzt": jetzt, "laeuft": False,
                           "proc": None, "puffer": bytearray(), "basis": 0, "code": None, "befehl": "", "cwd": "/root"
                           if os.path.isdir("/root") and os.access("/root", os.X_OK) else "/", "grund": ""}
    terminal_protokoll(wer, f"SITZUNG AUF · {sid[:6]}")
    return {"sitzung": sid, "cwd": _sitzungen[sid]["cwd"], "untaetig_min": TERMINAL_UNTAETIG_S // 60}


def terminal_schliessen(sid, kanal):
    s = _sitzung(sid, kanal)
    if s["laeuft"]:
        _beenden(s, "Sitzung geschlossen")
    with _t_lock:
        _sitzungen.pop(s["id"], None)
    terminal_protokoll(s["wer"], f"SITZUNG ZU · {s['id'][:6]}")
    return "Terminal geschlossen"


def _anhaengen(s, roh):
    with _t_lock:
        s["puffer"] += roh
        zuviel = len(s["puffer"]) - TERMINAL_PUFFER
        if zuviel > 0:
            del s["puffer"][:zuviel]
            s["basis"] += zuviel


def _beenden(s, grund):
    p = s.get("proc")
    if not p or p.poll() is not None:
        return
    s["grund"] = grund
    for sig, warte in ((signal.SIGINT, 1.0), (signal.SIGTERM, 2.0), (signal.SIGKILL, 0)):
        try:
            os.killpg(p.pid, sig)
        except OSError:
            return
        t0 = time.time()
        while warte and time.time() - t0 < warte:
            if p.poll() is not None:
                return
            time.sleep(0.05)


def terminal_befehl(sid, kanal, befehl, zeit=None):
    s = _sitzung(sid, kanal, eingabe=True)
    befehl = str(befehl or "").replace("\r\n", "\n").strip()
    if not befehl:
        raise ValueError("Kein Befehl")
    if len(befehl) > BEFEHL_MAX or "\x00" in befehl:
        raise ValueError("Befehl zu lang")
    try:
        zeit = int(float(zeit if zeit not in (None, "") else TERMINAL_ZEIT[2]))
    except (TypeError, ValueError):
        zeit = TERMINAL_ZEIT[2]
    zeit = max(TERMINAL_ZEIT[0], min(TERMINAL_ZEIT[1], zeit))
    with _t_lock:
        if s["laeuft"]:
            raise ValueError("Es läuft noch ein Befehl – abwarten oder abbrechen")
        s.update(laeuft=True, code=None, befehl=befehl, grund="", t0=time.time())
    terminal_protokoll(s["wer"], f"BEFEHL · {s['id'][:6]} · {schwaerzen(befehl)}")
    cwd_datei = os.path.join(ORDNER, f".terminal-{s['id'][:12]}.pwd")
    os.makedirs(ORDNER, exist_ok=True)
    huelle = (f"cd {_q(s['cwd'])} 2>/dev/null || cd /\n{befehl}\n__rc=$?\npwd > {_q(cwd_datei)} 2>/dev/null\nexit $__rc\n")
    env = dict(os.environ, TERM="dumb", NO_COLOR="1", PAGER="cat", SYSTEMD_PAGER="cat", GIT_PAGER="cat",
               DEBIAN_FRONTEND="noninteractive", COLUMNS="160", LANG=os.environ.get("LANG", "C.UTF-8"))
    env.setdefault("HOME", "/root")
    _anhaengen(s, ("$ " + befehl + "\n").encode("utf-8", "replace"))
    try:
        p = subprocess.Popen(["/bin/bash", "-lc", huelle], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, start_new_session=True, env=env)
    except OSError as e:
        with _t_lock:
            s.update(laeuft=False, code=127)
        _anhaengen(s, f"Konnte nicht starten: {e}\n".encode())
        raise TerminalFehler(f"Konnte nicht starten: {e}")
    s["proc"] = p

    def lesen():
        try:
            while True:
                roh = os.read(p.stdout.fileno(), 8192)
                if not roh:
                    break
                _anhaengen(s, roh)
        except OSError:
            pass

    def wachen():
        leser = threading.Thread(target=lesen, daemon=True)
        leser.start()
        try:
            p.wait(timeout=zeit)
        except subprocess.TimeoutExpired:
            _beenden(s, f"⏱ Zeitgrenze {zeit} s erreicht – abgebrochen")
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        leser.join(timeout=2)
        try:
            p.stdout.close()
        except OSError:
            pass
        code = p.returncode if p.returncode is not None else -9
        try:
            with open(cwd_datei, encoding="utf-8") as f:
                neu = f.read().strip()
            if neu and os.path.isdir(neu):
                s["cwd"] = neu
            os.remove(cwd_datei)
        except OSError:
            pass
        dauer = time.time() - s.get("t0", time.time())
        if s["grund"]:
            _anhaengen(s, f"\n{s['grund']}\n".encode())
        _anhaengen(s, f"[Ende {code} · {dauer:.1f} s]\n".encode())
        with _t_lock:
            s.update(laeuft=False, code=code, proc=None)
        terminal_protokoll(s["wer"], f"ENDE · {s['id'][:6]} · {code} · {dauer:.1f} s" + (f" · {s['grund']}" if s["grund"] else ""))

    threading.Thread(target=wachen, daemon=True, name="notfall-terminal").start()
    return {"ok": True, "zeit": zeit}


def terminal_abbrechen(sid, kanal):
    s = _sitzung(sid, kanal, eingabe=True)
    if not s["laeuft"]:
        return "Es läuft nichts"
    terminal_protokoll(s["wer"], f"ABBRECHEN · {s['id'][:6]}")
    threading.Thread(target=_beenden, args=(s, "■ abgebrochen"), daemon=True).start()
    return "Wird abgebrochen …"


def terminal_lesen(sid, kanal, ab=0):
    s = _sitzung(sid, kanal)
    with _t_lock:
        try:
            ab = int(ab)
        except (TypeError, ValueError):
            ab = 0
        ab = max(ab, s["basis"])
        roh = bytes(s["puffer"][ab - s["basis"]:ab - s["basis"] + 256 * 1024])
        return {"text": ANSI.sub("", roh.decode("utf-8", "replace")), "ab": ab + len(roh), "laeuft": s["laeuft"],
                "code": s["code"], "cwd": s["cwd"], "rest_s": int(TERMINAL_UNTAETIG_S - (time.time() - s["zuletzt"]))}


# =============================================================================================================
# Wer darf? (Heimnetz, PIN, Host, Origin, Fernzugriff)
# =============================================================================================================
_Z = {}                                   # Modul der Zentrale (Einstellungen mit der PIN)


def heimnetz(ip):
    """Nur aus dem eigenen Netz (privat, Link-Local, das Gerät selbst) – nicht über Tailscale (100.64/10, fd7a:115c:a1e0::/48)"""
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
        if getattr(a, "ipv4_mapped", None):
            a = a.ipv4_mapped
        if a in ipaddress.ip_network("100.64.0.0/10"):
            return False
        if a.version == 6 and a in ipaddress.ip_network("fd7a:115c:a1e0::/48"):
            return False
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


# Nur Endungen, die es im Internet nicht gibt (sonst könnte eine fremde Seite per DNS-Rebinding hinein) – „.box“ ist eine
# echte Internet-Endung, darum nur „.fritz.box“ (der Name, den die FRITZ!Box im Heimnetz vergibt).
HEIM_ENDUNGEN = (".local", ".lan", ".home", ".home.arpa", ".internal", ".fritz.box", ".localdomain")
# Tailscale: „zynthian.<tailnet>.ts.net“ (MagicDNS im eigenen Tailnet; die Zentrale-App öffnet die Seite so). Namen unter
# ts.net vergibt nur Tailscale selbst – eine fremde Seite kann sie nicht auf eine Adresse im Heimnetz umbiegen.
TAILNET_ENDUNG = ".ts.net"


def host_heimisch(host):
    """Host-Kopf aus dem eigenen Netz? (IP-Adresse, zynthian.local, Name ohne Punkt …) – gegen DNS-Rebinding"""
    h = str(host or "").strip().lower()
    if h.startswith("["):
        h = h[1:].split("]", 1)[0]
    elif h.count(":") == 1:
        h = h.split(":", 1)[0]
    if not h:
        return False
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        pass
    if h == "localhost" or "." not in h or h.endswith(HEIM_ENDUNGEN) or h.endswith(TAILNET_ENDUNG):
        return bool(re.fullmatch(r"[a-z0-9.-]+", h))
    return h in (socket.gethostname().lower(), socket.getfqdn().lower())


def _pin():
    m = _Z.get("modul")
    try:
        return str(m.einstellungen().get("pin") or "") if m else ""
    except Exception:
        return ""


PIN_FEHLT = "Für das Terminal erst eine PIN setzen (Zentrale → Einstellungen)"


def pin_gesetzt():
    return bool(_pin())


def pin_stimmt(handler):
    """Strenger als erlaubt(): die PIN gilt auch für Anfragen vom Gerät selbst. Ohne gesetzte PIN: True – wer etwas
    nur MIT PIN erlauben will (Terminal, „Terminal auch von unterwegs“), prüft vorher pin_gesetzt()."""
    pin = _pin()
    if not pin:
        return True
    gegeben = handler.headers.get("X-Zynsimple-Pin", "") or parse_qs(urlparse(handler.path).query).get("pin", [""])[0]
    return hmac.compare_digest(str(gegeben).encode(), pin.encode())


def fremd(handler):
    o = handler.headers.get("Origin")
    if not o:
        return False
    return urlparse(o).netloc.lower() != (handler.headers.get("Host") or "").lower()


def darf_terminal(handler):
    """→ (kanal, wer, None) oder (None, None, (code, antwort)). Ohne PIN der Zentrale gibt es kein Terminal – auch
    nicht im Heimnetz (sonst könnte jedes Gerät im WLAN root-Befehle schicken); die Notfall-Knöpfe gehen trotzdem."""
    if not pin_gesetzt():
        return None, None, (403, {"fehler": PIN_FEHLT, "pin_fehlt": True})
    if getattr(handler, "AUSSEN", False):
        if not einstellung()["terminal_unterwegs"]:
            return None, None, (403, {"fehler": "Das Terminal ist von unterwegs ausgeschaltet – einschalten geht nur im "
                                                "Heimnetz (🛟 Notfall → „Terminal auch von unterwegs“)", "terminal": "aus"})
        sitz = getattr(handler, "_sitz", None)
        if not sitz:
            return None, None, (401, {"fehler": "anmelden"})
        if not sitz.get("frisch"):
            return None, None, (403, {"fehler": "bestaetigen"})
        ip = handler.ip() if hasattr(handler, "ip") else handler.client_address[0]
        return "fern:" + sitz.get("email", ""), f"unterwegs {sitz.get('email', '')} ({ip})", None
    ip = handler.client_address[0]
    if not heimnetz(ip):
        return None, None, (403, {"fehler": "Das Terminal geht nur im Heimnetz"})
    if not host_heimisch(handler.headers.get("Host")):
        return None, None, (403, {"fehler": "Unbekannter Host-Name – bitte die Zentrale über ihre IP-Adresse öffnen"})
    if not pin_stimmt(handler):
        return None, None, (401, {"fehler": "pin"})
    return "heim:" + ip, f"Heimnetz {ip}", None


# =============================================================================================================
# Endpunkte einhängen
# =============================================================================================================
def _ueberblick(handler):
    aussen = bool(getattr(handler, "AUSSEN", False))
    e = einstellung()
    if aussen:
        terminal = {"darf": e["terminal_unterwegs"], "grund": "" if e["terminal_unterwegs"] else
                    "Das Terminal ist von unterwegs ausgeschaltet – einschalten geht nur im Heimnetz."}
    else:
        ip = handler.client_address[0]
        ok = heimnetz(ip) and host_heimisch(handler.headers.get("Host"))
        terminal = {"darf": ok, "grund": "" if ok else "Das Terminal geht nur im Heimnetz (über die IP-Adresse der Zentrale)."}
    if not pin_gesetzt():
        terminal = {"darf": False, "grund": PIN_FEHLT, "pin_fehlt": True}
    terminal["unterwegs"] = e["terminal_unterwegs"]
    d = {"knoepfe": knoepfe(), "gruppen": list(GRUPPEN), "lauf": stand(), "aussen": aussen, "terminal": terminal}
    if not aussen:
        d["terminal_log"] = terminal_protokoll_lesen(30)
    return d


def einhaengen(klasse, modul=None):
    """Hängt /api/notfall… vor do_GET/do_POST der Zentrale. Mehrfach aufrufen schadet nicht."""
    _Z["modul"] = modul or sys.modules.get(klasse.__module__)
    if klasse.__dict__.get("_notfall_eingehaengt"):
        return klasse
    vorher_get, vorher_post = klasse.do_GET, klasse.do_POST

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if not p.startswith("/api/notfall"):
            return vorher_get(self)
        q = parse_qs(u.query)
        try:
            if p == "/api/notfall/terminal":
                kanal, _, nein = darf_terminal(self)
                if nein:
                    return self.antwort(*nein)
                return self.antwort(200, terminal_lesen(q.get("sitzung", [""])[0], kanal, q.get("ab", ["0"])[0]))
            if not self.erlaubt():
                return self.antwort(401, {"fehler": "pin"})
            if p == "/api/notfall":
                return self.antwort(200, _ueberblick(self))
            if p == "/api/notfall/lauf":
                return self.antwort(200, {"lauf": stand(q.get("ab", ["0"])[0])})
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except TerminalFehler as e:
            return self.antwort(410, {"fehler": str(e), "sitzung_weg": True})
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        p = urlparse(self.path).path
        if not p.startswith("/api/notfall"):
            return vorher_post(self)
        self.close_connection = True                    # ungelesenen Inhalt nie als nächste Anfrage deuten
        if fremd(self):
            return self.antwort(403, {"fehler": "Fremde Seite – abgelehnt"})
        if not (self.headers.get("Content-Type") or "").lower().startswith("application/json"):
            return self.antwort(415, {"fehler": "Nur JSON"})
        if not getattr(self, "AUSSEN", False) and not host_heimisch(self.headers.get("Host")):
            return self.antwort(403, {"fehler": "Unbekannter Host-Name – bitte die Zentrale über ihre IP-Adresse öffnen"})
        try:
            if p == "/api/notfall/terminal":
                kanal, wer, nein = darf_terminal(self)
                if nein:
                    return self.antwort(*nein)
                d = self.daten()
                was = str(d.get("was", ""))
                if was == "oeffnen":
                    return self.antwort(200, dict(terminal_oeffnen(kanal, wer), ok=True))
                if was == "befehl":
                    return self.antwort(200, terminal_befehl(d.get("sitzung"), kanal, d.get("befehl", ""), d.get("zeit")))
                if was == "abbrechen":
                    return self.antwort(200, {"ok": True, "text": terminal_abbrechen(d.get("sitzung"), kanal)})
                if was == "schliessen":
                    return self.antwort(200, {"ok": True, "text": terminal_schliessen(d.get("sitzung"), kanal)})
                return self.antwort(400, {"fehler": "unbekannt"})
            if p == "/api/notfall/einstellung":
                # nur im Heimnetz, mit PIN – nie von unterwegs (sonst könnte man sich das Terminal von draußen einschalten)
                if getattr(self, "AUSSEN", False) or not heimnetz(self.client_address[0]):
                    return self.antwort(403, {"fehler": "Das geht nur im Heimnetz"})
                if not pin_gesetzt():
                    return self.antwort(403, {"fehler": PIN_FEHLT, "pin_fehlt": True})
                if not pin_stimmt(self):
                    return self.antwort(401, {"fehler": "pin"})
                d = self.daten()
                e = einstellen(bool(d.get("terminal_unterwegs")))
                return self.antwort(200, {"ok": True, "einstellung": e, "text": "✓ Terminal von unterwegs: " +
                                          ("an (nur mit frisch bestätigtem Passwort)" if e["terminal_unterwegs"] else "aus")})
            if not self.erlaubt():
                return self.antwort(401, {"fehler": "pin"})
            if p == "/api/notfall/los":
                d = self.daten()
                if getattr(self, "AUSSEN", False):
                    sitz = getattr(self, "_sitz", None) or {}
                    if not sitz.get("frisch"):                  # AussenHandler prüft das schon – doppelt hält besser
                        return self.antwort(403, {"fehler": "bestaetigen"})
                    wer = "unterwegs " + str(sitz.get("email", ""))
                else:
                    wer = "Heimnetz " + self.client_address[0]
                return self.antwort(200, {"ok": True, "text": starten(str(d.get("knopf", "")), wer)})
            return self.antwort(404, {"fehler": "nicht gefunden"})
        except TerminalFehler as e:
            return self.antwort(410, {"fehler": str(e), "sitzung_weg": True})
        except (ValueError, RuntimeError) as e:
            return self.antwort(400, {"fehler": str(e)})
        except Exception as e:
            return self.antwort(500, {"fehler": f"{type(e).__name__}: {e}"})

    klasse.do_GET = do_GET
    klasse.do_POST = do_POST
    klasse._notfall_eingehaengt = True
    return klasse


if __name__ == "__main__":
    if sys.argv[1:2] == ["aufraeumen"]:
        aufraeumen()
        sys.exit(0)
    print("Aufruf: notfall.py aufraeumen")
    sys.exit(2)
