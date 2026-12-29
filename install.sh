#!/bin/bash
# ZynSimple – Installation auf dem Zynthian
# Aufruf auf dem Zynthian (per SSH):   bash install.sh
set -e
# Leise auf der Karte: Ein Update schreibt viel – läuft gleichzeitig Musik (Tekk-Maschine, DJ-Pult …), soll deren Speichern
# nicht warten (04.12.: die Tekk-Maschine brauchte währenddessen 27 s für eine kleine Datei). Rechenzeit ebenso hinten an.
ionice -c 3 -p $$ >/dev/null 2>&1 || true
renice -n 10 -p $$ >/dev/null 2>&1 || true

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${ZS_DIR:-/zynthian/zynthian-my-data/zynsimple}"
# ZS_OHNE_SYSTEM=1 (Tests): nur Dateien und .pth – keine Dienste, nichts unter /etc, /usr/local/bin, /boot
SYSD=/run/systemd/system
[ -n "$ZS_OHNE_SYSTEM" ] && SYSD=/nirgends/ohne-system

echo "== ZynSimple wird installiert =="

# Merker „Installation läuft“ (dj/merker.py): „<bis> <pid> zynsimple“. Jede SCHRITT-Zeile verlängert ihn um 10 min;
# hängt die Installation länger ohne neuen Schritt, bricht die Wache sie ab (dj/rettung.py). Endet install.sh – egal wie –,
# ist der Merker weg: ein liegengebliebener Merker kann so nie ein späteres Update sperren.
INST_MERKER="${ZS_INST_MERKER:-/run/zynsimple-installation}"
{ [ -n "$ZS_OHNE_SYSTEM" ] && [ -z "$ZS_INST_MERKER" ]; } && INST_MERKER=""
merker() {  # darf nie scheitern (set -e): /run nicht beschreibbar = eben kein Merker
    [ -n "$INST_MERKER" ] || return 0
    { echo "$(( $(date +%s) + ${ZS_INST_FRIST:-600} )) $$ zynsimple" > "$INST_MERKER"; } 2>/dev/null || true
    return 0
}
schritt() { echo "SCHRITT $*"; merker; }
trap '[ -n "$INST_MERKER" ] && rm -f "$INST_MERKER"' EXIT

# Baut der Zynthian gerade seine Startdateien neu (Lade-Animation, update-initramfs – viel Schreibarbeit auf der Karte)?
# Dann erst abwarten (höchstens 10 min): beides zugleich ließ am 07.12. das Gerät 13 min stehen, das Update brach ab.
if [ -z "$ZS_OHNE_SYSTEM" ]; then
    for _ in $(seq 1 60); do
        pgrep -f "plymouth-gans.sh|update-initramfs|mkinitramfs" >/dev/null 2>&1 || break
        echo "SCHRITT 1/6 Warte, bis der Zynthian seine Startdateien fertig gebaut hat …"; merker
        sleep 10
    done
fi

# Update und Dauertest schließen sich aus: räumt der Dauertest gerade auf (Stand zurückspielen, Mischpult starten),
# wartet die Installation, statt mittendrin Dienste neu zu starten. Läuft ein Test ohne Stopp-Wunsch: lieber nicht.
DT_MARKE="${ZS_DT_MARKE:-/run/zynsimple-dauertest.laeuft}"
DT_STOPP="${ZS_DT_STOPP:-/run/zynsimple-dauertest.stopp}"
DT_AUF="${ZS_DT_AUFRAEUMEN:-/run/zynsimple-dauertest.aufraeumen}"
dt_zustand() {
    local jetzt; jetzt=$(date +%s)
    if [ -f "$DT_MARKE" ] && [ $(( jetzt - $(stat -c %Y "$DT_MARKE" 2>/dev/null || echo 0) )) -lt 90 ]; then
        [ -f "$DT_STOPP" ] && echo raeumt_auf || echo laeuft; return
    fi
    local bis; bis=$(cut -d' ' -f1 "$DT_AUF" 2>/dev/null | tr -cd 0-9)
    [ -n "$bis" ] && [ "$jetzt" -lt "$bis" ] && { echo raeumt_auf; return; }
    echo aus
}
W=0
while [ "$(dt_zustand)" != aus ] && [ "$W" -lt "${ZS_DT_WARTEN:-300}" ]; do
    [ "$W" = 0 ] && echo "Warte, bis der Dauertest aufgeräumt hat …"
    [ "$(dt_zustand)" = laeuft ] && [ "$W" -ge "${ZS_DT_LAEUFT_WARTEN:-20}" ] && { echo "Der Dauertest läuft noch – Update abgebrochen. Erst den Test beenden (BACK lange halten)."; exit 1; }
    merker; sleep 2; W=$((W + 2))
done
merker

schritt "1/6 Suche die Python-Umgebung der Zynthian-Oberfläche"
# 1) Python finden, mit dem die Zynthian-Oberfläche läuft
#    (Zynthian nutzt ein venv; dessen python3 ist nur ein Link aufs System-Python,
#     darum zuerst das venv nehmen und den Link NICHT auflösen)
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
    PID=$(pgrep -f zynthian_main.py | head -n1 || true)
    if [ -n "$PID" ] && [ -r "/proc/$PID/environ" ]; then
        VENV=$(tr '\0' '\n' < "/proc/$PID/environ" | sed -n 's/^VIRTUAL_ENV=//p' | head -n1)
        [ -n "$VENV" ] && [ -x "$VENV/bin/python3" ] && PY="$VENV/bin/python3"
    fi
fi
if [ -z "$PY" ] && [ -x /zynthian/venv/bin/python3 ]; then
    PY=/zynthian/venv/bin/python3
fi
if [ -z "$PY" ]; then
    PID=$(pgrep -f zynthian_main.py | head -n1 || true)
    [ -n "$PID" ] && [ -e "/proc/$PID/exe" ] && PY=$(readlink -f "/proc/$PID/exe")
fi
if [ -z "$PY" ]; then
    PY=$(command -v python3)
fi
SITE=$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
echo "Python:        $PY"
echo "site-packages: $SITE"

schritt "2/6 Kopiere die neuen Dateien"
# 2) Dateien kopieren (Einstellungen bleiben erhalten)
mkdir -p "$DEST"
# WLAN-Speicher: vor allem anderen die gespeicherten Netze sichern (Passwörter überstehen so jedes Update)
[ -z "$ZS_OHNE_SYSTEM" ] && [ -f "$SRC/dj/wlan_speicher.py" ] && ZS_DATEN="$DEST" python3 "$SRC/dj/wlan_speicher.py" sichern 2>/dev/null || true
# Ein halber Tausch von früher (Strom weg zwischen den beiden mv)? Dann die alte Fassung zurück an ihren Platz.
for N in zynsimple dj gemeinsam; do
    [ ! -d "$DEST/$N" ] && [ -d "$DEST/$N.alt" ] && mv "$DEST/$N.alt" "$DEST/$N" && echo "Halbes Update repariert: $N"
done
rm -rf "$DEST/zynsimple.neu" "$DEST/dj.neu" "$DEST/gemeinsam.neu" "$DEST/zynsimple.alt" "$DEST/dj.alt" "$DEST/gemeinsam.alt" "$DEST/.vorher.neu" 2>/dev/null || true
if [ "$SRC" != "$DEST" ]; then
    # Platz prüfen, bevor irgendetwas angefasst wird: neue Fassung (.neu) + gesicherte Vorversion + Luft = 3× Größe
    GROESSE=$(du -sk "$SRC/zynsimple" "$SRC/dj" "$SRC/gemeinsam" 2>/dev/null | awk '{s += $1} END {print s + 0}')
    FREI=$(df -Pk "$DEST" 2>/dev/null | awk 'NR == 2 {print $4}')
    if [ -n "$FREI" ] && [ "$FREI" -lt $(( GROESSE * 3 )) ] 2>/dev/null; then
        echo "Zu wenig Platz – nichts geändert (frei: $(( FREI / 1024 )) MB, nötig: $(( GROESSE * 3 / 1024 + 1 )) MB)."
        echo "Erst Platz schaffen: Zentrale → Speicher oder 🛟 Notfall → Aufräumen."
        exit 1
    fi
    abbruch() {
        rm -rf "$DEST/zynsimple.neu" "$DEST/dj.neu" "$DEST/gemeinsam.neu" "$DEST/.vorher.neu" 2>/dev/null
        for f in zynsimple_boot.py install.sh uninstall.sh ANLEITUNG.md VERSION; do rm -f "$DEST/$f.neu" 2>/dev/null; done
        echo "Kopieren ging schief (Karte voll oder kaputt?) – nichts geändert, die bisherige Version bleibt."
        exit 1
    }
    # 1. die neue Fassung erst daneben (*.neu) – die laufende bleibt unberührt, bis alles vollständig da ist
    cp -r "$SRC/zynsimple" "$DEST/zynsimple.neu" || abbruch
    if [ -d "$SRC/dj" ]; then cp -r "$SRC/dj" "$DEST/dj.neu" || abbruch; fi
    if [ -d "$SRC/gemeinsam" ]; then cp -r "$SRC/gemeinsam" "$DEST/gemeinsam.neu" || abbruch; fi
    cp "$SRC/zynsimple_boot.py" "$DEST/zynsimple_boot.py.neu" || abbruch
    for f in install.sh uninstall.sh ANLEITUNG.md VERSION; do
        if [ -f "$SRC/$f" ]; then cp "$SRC/$f" "$DEST/$f.neu" || abbruch; fi
    done
    # 2. die bisherige Version aufheben – „Vorherige Version wiederherstellen“ (Einstellungen → System)
    # Dieselbe Version nochmal installiert? Dann bleibt die bisherige .vorher – sonst wäre „Zurück zu …“ dieselbe Version
    GLEICH=""
    if [ -d "$DEST/.vorher" ] && [ -f "$DEST/VERSION" ] && [ -f "$SRC/VERSION" ] \
       && [ "$(cat "$DEST/VERSION" 2>/dev/null)" = "$(cat "$SRC/VERSION" 2>/dev/null)" ]; then
        GLEICH=1
        echo "Gleiche Version nochmal – die gesicherte Vorversion ($(cat "$DEST/.vorher/VERSION" 2>/dev/null)) bleibt"
    fi
    if [ -d "$DEST/zynsimple" ] && [ "$SRC" != "$DEST/.vorher" ] && [ -z "$GLEICH" ]; then
        rm -rf "$DEST/.vorher.neu" && mkdir -p "$DEST/.vorher.neu" || abbruch
        cp -r "$DEST/zynsimple" "$DEST/.vorher.neu/" || abbruch
        if [ -d "$DEST/dj" ]; then cp -r "$DEST/dj" "$DEST/.vorher.neu/" || abbruch; fi
        if [ -d "$DEST/gemeinsam" ]; then cp -r "$DEST/gemeinsam" "$DEST/.vorher.neu/" || abbruch; fi
        for f in zynsimple_boot.py install.sh uninstall.sh ANLEITUNG.md VERSION; do
            if [ -f "$DEST/$f" ]; then cp "$DEST/$f" "$DEST/.vorher.neu/" || abbruch; fi
        done
        [ -f "$DEST/.vorher.neu/VERSION" ] || sed -n 's/^VERSION = "\(.*\)"/\1/p' "$DEST/zynsimple/__init__.py" > "$DEST/.vorher.neu/VERSION"
        find "$DEST/.vorher.neu" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
        rm -rf "$DEST/.vorher" && mv "$DEST/.vorher.neu" "$DEST/.vorher"
    fi
    # 3. tauschen – nur noch Umbenennen (braucht keinen Platz, dauert Millisekunden)
    for N in zynsimple dj gemeinsam; do
        [ -d "$DEST/$N.neu" ] || continue
        [ -d "$DEST/$N" ] && mv "$DEST/$N" "$DEST/$N.alt"
        mv "$DEST/$N.neu" "$DEST/$N"
        rm -rf "$DEST/$N.alt"
    done
    for f in zynsimple_boot.py install.sh uninstall.sh ANLEITUNG.md VERSION; do
        if [ -f "$DEST/$f.neu" ]; then mv -f "$DEST/$f.neu" "$DEST/$f"; fi
    done
    # Update mit Rückfall: die ersten Minuten prüft die Wache, ob die neue Version gesund läuft – sonst zurück auf
    # .vorher (dj/update_rueckfall.py). Nur wenn die neue Version wirklich neuer ist als die gesicherte.
    rm -f "$DEST/boot-fehler.json"
    if [ -f "$DEST/dj/update_rueckfall.py" ] && [ -f "$DEST/.vorher/install.sh" ]; then
        ZS_DIR="$DEST" "$PY" "$DEST/dj/update_rueckfall.py" scharf "$(cat "$SRC/VERSION" 2>/dev/null || echo 0)" \
            "$(cat "$DEST/.vorher/VERSION" 2>/dev/null || echo 0)" || true
    fi
fi
if [ ! -f "$DEST/zynsimple.json" ]; then
    cat > "$DEST/zynsimple.json" <<'JSON' || true
{
  "web_enabled": true,
  "web_port": 8090,
  "pin": "",
  "screen_enabled": true,
  "replace_home": true,
  "strip_min_width": 130
}
JSON
fi
rm -f "$DEST/zynsimple.disabled"
find "$DEST" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
# gleich übersetzen: sonst tut das die Oberfläche beim ersten Start nach jedem Update selbst (kostet dort Sekunden)
"$PY" -m compileall -q -j 2 "$DEST/zynsimple" "$DEST/zynsimple_boot.py" >/dev/null 2>&1 || true
# auch dj/ (Zentrale, WLAN, LAN …): die Oberfläche lädt daraus Module nach – unübersetzt schrieb sie beim ersten
# „⇄ Apps“ nach einem Update selbst auf die Karte und stand so lange (13.12.2026: 10,8 s). Für beide Pythons.
"$PY" -m compileall -q -j 2 -x '/(pc|mixxx|analyse|www)/' "$DEST/dj" >/dev/null 2>&1 || true
if [ -x /usr/bin/python3 ] && [ "$(readlink -f "$PY" 2>/dev/null)" != "$(readlink -f /usr/bin/python3)" ]; then
    /usr/bin/python3 -m compileall -q -j 2 -x '/(pc|mixxx|analyse|www)/' "$DEST/dj" >/dev/null 2>&1 || true
fi
# Klangkern (Klangteppich) und Gesangskern gleich mit übersetzen (wenige Sekunden) – sonst beim ersten Einschalten. Fehlen
# gcc oder die JACK-Kopfdateien, holt ZynSimple sie beim ersten Gebrauch selbst (nicht im Auftritts-Modus).
for KERN in klangkern gesangkern tonhelfer; do
    KK_ART=""; [ "$KERN" = tonhelfer ] && KK_ART="-shared -fPIC"      # (Bibliothek für die Oberfläche: MIDI-Mithörer, Pegel)
    KK_SRC="$DEST/zynsimple/klang/$KERN.c"
    if [ -f "$KK_SRC" ] && command -v gcc >/dev/null 2>&1 && [ -f /usr/include/jack/jack.h ]; then
        KK_ZIEL="$DEST/.klangkern/$KERN-$(sha1sum "$KK_SRC" | cut -c1-10)"
        if [ ! -x "$KK_ZIEL" ]; then
            mkdir -p "$DEST/.klangkern"
            if timeout 180 nice -n 10 gcc -O2 $KK_ART -o "$KK_ZIEL.teil" "$KK_SRC" -ljack -lm -lpthread >/dev/null 2>&1; then
                mv -f "$KK_ZIEL.teil" "$KK_ZIEL"
                find "$DEST/.klangkern" -maxdepth 1 -name "$KERN-*" ! -path "$KK_ZIEL" -delete 2>/dev/null || true
            else
                rm -f "$KK_ZIEL.teil"; echo "$KERN: übersetzen ging nicht – wird beim ersten Gebrauch nachgeholt"
            fi
        fi
    fi
done

# 2a) Gemeinsame Bibliothek „zyngemeinsam“ für alle Apps (ZynSimple, Tekk-Maschine, Bard Hero, Barden Beats, neue):
#     systemweit nach /usr/local/lib/zyngemeinsam, eine .pth-Datei in System-Python UND Zynthian-venv → überall
#     „import zyngemeinsam“. Erst daneben (.neu), dann umbenennen – eine laufende App sieht nie ein halbes Paket.
if [ -d "$DEST/gemeinsam/zyngemeinsam" ]; then
    ZG_ZIEL="${ZG_ZIEL:-}"
    if [ -z "$ZG_ZIEL" ]; then
        if [ -n "$ZS_OHNE_SYSTEM" ]; then ZG_ZIEL="$DEST/.zyngemeinsam-lib"; else ZG_ZIEL=/usr/local/lib/zyngemeinsam; fi
    fi
    if mkdir -p "$ZG_ZIEL" 2>/dev/null && rm -rf "$ZG_ZIEL/zyngemeinsam.neu" && cp -r "$DEST/gemeinsam/zyngemeinsam" "$ZG_ZIEL/zyngemeinsam.neu"; then
        cp "$SRC/VERSION" "$ZG_ZIEL/zyngemeinsam.neu/VERSION" 2>/dev/null || true
        find "$ZG_ZIEL/zyngemeinsam.neu" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
        rm -rf "$ZG_ZIEL/zyngemeinsam.alt"
        [ -d "$ZG_ZIEL/zyngemeinsam" ] && mv "$ZG_ZIEL/zyngemeinsam" "$ZG_ZIEL/zyngemeinsam.alt"
        mv "$ZG_ZIEL/zyngemeinsam.neu" "$ZG_ZIEL/zyngemeinsam" && rm -rf "$ZG_ZIEL/zyngemeinsam.alt"
        PTH_ZIELE="$SITE ${ZG_PTH_ZIELE:-}"
        if [ -z "$ZS_OHNE_SYSTEM" ] && [ -x /usr/bin/python3 ]; then
            PTH_ZIELE="$PTH_ZIELE $(/usr/bin/python3 -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' 2>/dev/null)"
        fi
        for S in $PTH_ZIELE; do
            mkdir -p "$S" 2>/dev/null && echo "$ZG_ZIEL" > "$S/zyngemeinsam.pth" 2>/dev/null && echo "Bibliothek:    $S/zyngemeinsam.pth"
        done
        "$PY" -m compileall -q "$ZG_ZIEL/zyngemeinsam" >/dev/null 2>&1 || true
        echo "Gemeinsame Bibliothek zyngemeinsam: $ZG_ZIEL ($(cat "$SRC/VERSION" 2>/dev/null))"
    else
        echo "Gemeinsame Bibliothek: $ZG_ZIEL nicht beschreibbar – Apps nehmen ihren eigenen Weg"
    fi
fi

schritt "3/6 Richte das DJ-Pult und den WLAN-Ordner ein"
# 2b) DJ-Pult (Mixxx) einrichten – Mixxx selbst wird erst beim ersten Start installiert
if [ -f "$DEST/dj/zynsimple-dj" ] && [ -d "$SYSD" ]; then
    ZS_DIR="$DEST" bash "$DEST/dj/zynsimple-dj" einrichten || echo "DJ-Pult: Einrichtung übersprungen"
fi

# 2b2) Bard Hero ist jetzt eine eigene App (github.com/gansklebrig/Bard-Hero). War es noch die alte, in ZynSimple
#      eingebaute Fassung, wird die eigene App geholt und installiert – sonst bleibt die alte vorerst stehen.
if [ -d "$DEST/spiel" ] && [ ! -f /zynthian/zynthian-my-data/bard-hero/bardhero.py ] && [ -d "$SYSD" ]; then
    BH_TMP=$(mktemp -d)
    if (cd "$BH_TMP" && { curl -fsSL -m 120 -o bh.zip https://codeload.github.com/gansklebrig/Bard-Hero/zip/refs/heads/stabil \
            || curl -fsSL -m 120 -o bh.zip https://codeload.github.com/gansklebrig/Bard-Hero/zip/refs/heads/main; } \
            && python3 -m zipfile -e bh.zip . && bash Bard-Hero-*/install.sh); then
        rm -rf "$DEST/spiel"
        echo "Bard Hero ist jetzt eine eigene App mit eigenen Updates"
    else
        echo "Bard Hero: eigene App gerade nicht ladbar – die alte Fassung bleibt, bis Internet da ist"
    fi
    rm -rf "$BH_TMP"
elif [ -d "$DEST/spiel" ] && [ -f /zynthian/zynthian-my-data/bard-hero/bardhero.py ]; then
    rm -rf "$DEST/spiel"
fi

# 2c) Bühnen-Sicherheit: Speicherkarte nach Stromausfall beim Start automatisch prüfen und reparieren
for CMDLINE in /boot/firmware/cmdline.txt /boot/cmdline.txt; do
    [ -f "$CMDLINE" ] && [ -z "$ZS_OHNE_SYSTEM" ] || continue
    if ! grep -q "fsck.repair" "$CMDLINE"; then
        cp "$CMDLINE" "$CMDLINE.vor-zynsimple" && sed -i '1 s/$/ fsck.repair=yes/' "$CMDLINE" \
            && echo "Speicherkarte: wird nach Stromausfall beim Start geprüft (fsck.repair=yes)"
    fi
    break
done

# 2c2) Virtueller MIDI-Anschluss: darüber gehen die Zynthian-Tasten im DJ-Pult an Mixxx. Einer genügt –
#      frühere Versionen legten vier an („DJ + Instrumente“), die dann als leere MIDI-Geräte herumstanden.
if [ -d /etc/modprobe.d ] && [ -z "$ZS_OHNE_SYSTEM" ]; then
    VM=/etc/modprobe.d/zynsimple-virmidi.conf
    if [ ! -f "$VM" ] || grep -q "midi_devs=4" "$VM"; then
        printf '# ZynSimple: Zynthian-Tasten → Mixxx (DJ-Pult)\noptions snd-virmidi midi_devs=1\n' > "$VM" 2>/dev/null
    fi
fi

# 2c3) Dienste – alle auf einmal einrichten (ein einziges Neu-Einlesen statt sechs):
#   Analyse   Tempo und Tonart aller Titel im Hintergrund (abschaltbar; pausiert, solange gespielt wird)
#   Wache     schreibt mit, wie es dem Gerät geht – falls es einfriert, sieht man danach warum
#   Zentrale  das Programm für den Computer (http://zynthian.local:8091) – läuft in jedem Modus
#   Leistung  CPU immer voll, WLAN ohne Stromsparen
#   Knopf     ♪ oben rechts im Mischpult → DJ-Pult (ersetzt den alten ♫-Knopf von Barden Beats)
# Notausgang für alle Apps: BACK 10 s halten → Mischpult (die Tasten-Helfer der Apps rufen diesen Befehl)
if [ -f "$DEST/dj/zynsimple-notfall" ] && [ -w /usr/local/bin ] && [ -z "$ZS_OHNE_SYSTEM" ]; then
    rm -f /usr/local/bin/zynsimple-notfall; install -m 755 "$DEST/dj/zynsimple-notfall" /usr/local/bin/zynsimple-notfall 2>/dev/null \
        && echo "Notausgang: BACK 10 s in jeder App → Mischpult"
fi
if [ -d "$SYSD" ]; then
    for D in analyse wache zentrale leistung usbspeicher selbstheilung bluetooth din; do
        [ -f "$DEST/dj/zynsimple-$D.service" ] && { cp "$DEST/dj/zynsimple-$D.service" /etc/systemd/system/ 2>/dev/null || true; }
    done
    [ -f "$DEST/gemeinsam/zyngemeinsam-midi.service" ] && { cp "$DEST/gemeinsam/zyngemeinsam-midi.service" /etc/systemd/system/ 2>/dev/null || true; }
    # Zynthian-Oberfläche: erst starten, wenn der Ton-Server bereit ist; zügig beenden statt bis zu 40 s zu hängen
    if [ -f "$DEST/dj/zynthian-zynsimple.conf" ]; then
        mkdir -p /etc/systemd/system/zynthian.service.d || true
        cp "$DEST/dj/zynthian-zynsimple.conf" /etc/systemd/system/zynthian.service.d/zynsimple.conf 2>/dev/null \
            && echo "Zynthian-Oberfläche: startet erst mit bereitem Ton-Server, beendet sich zügig" || true
    fi
    systemctl daemon-reload || true
    systemctl disable --now imres-knopf.service >/dev/null 2>&1 || true
    systemctl enable zynsimple-analyse.service zynsimple-wache.service zynsimple-zentrale.service \
        zynsimple-leistung.service zynsimple-usbspeicher.service >/dev/null 2>&1 || true
    # Selbstheilung: bei jedem Start vor der Oberfläche (dj/selbstheilung.py, höchstens 15 s, hält den Start nie auf)
    systemctl enable zynsimple-selbstheilung.service >/dev/null 2>&1 || true
    # Bluetooth: Musik zusätzlich an ein Bluetooth-Gerät (dj/bluetooth.py) – tut nichts, solange keins gewählt ist
    systemctl enable zynsimple-bluetooth.service >/dev/null 2>&1 || true
    # DIN-MIDI-Buchse: entweder der gemeinsame MIDI-Verteiler (Einstellung „midi_verteiler“, Standard aus) oder der
    # bisherige Weg: ttymidi nur fürs Mischpult, sonst gehört sie dem Programm vorne (dj/zynsimple-din.sh)
    if grep -Eq '"midi_verteiler"[[:space:]]*:[[:space:]]*true' /zynthian/zynthian-my-data/zyngemeinsam/midi.json 2>/dev/null; then
        systemctl disable zynsimple-din.service >/dev/null 2>&1 || true
        systemctl enable zyngemeinsam-midi.service >/dev/null 2>&1 || true
        systemctl restart --no-block zyngemeinsam-midi.service >/dev/null 2>&1 || true
        echo "MIDI: gemeinsamer Verteiler"
    else
        systemctl disable zyngemeinsam-midi.service >/dev/null 2>&1 || true
        systemctl enable zynsimple-din.service >/dev/null 2>&1 || true
        systemctl restart --no-block zynsimple-din.service >/dev/null 2>&1 || true
    fi
    systemctl restart --no-block zynsimple-bluetooth.service >/dev/null 2>&1 || true
    # im Hintergrund neu starten – darauf muss die Installation nicht warten
    systemctl restart --no-block zynsimple-analyse.service zynsimple-wache.service zynsimple-zentrale.service \
        zynsimple-leistung.service >/dev/null 2>&1 || true
    echo "Dienste: Wache, Zentrale (http://$(hostname).local:8091), Titel-Analyse, Leistung"
fi
# WLAN-Speicher: Netze sichern, sobald sie sich ändern (kein ständiges Nachsehen), beim Hochfahren fehlende zurückspielen
if [ -d "$SYSD" ] && [ -f "$DEST/dj/zynsimple-wlan-speicher.path" ]; then
    cp "$DEST/dj/zynsimple-wlan-speicher.path" "$DEST/dj/zynsimple-wlan-speicher.service" \
       "$DEST/dj/zynsimple-wlan-zurueck.service" /etc/systemd/system/ 2>/dev/null || true
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable zynsimple-wlan-speicher.path zynsimple-wlan-zurueck.service >/dev/null 2>&1 || true
    systemctl restart --no-block zynsimple-wlan-speicher.path >/dev/null 2>&1 || true
fi
[ -z "$ZS_OHNE_SYSTEM" ] && [ -f "$DEST/dj/wlan_speicher.py" ] && ZS_DATEN="$DEST" python3 "$DEST/dj/wlan_speicher.py" zurueckspielen 2>/dev/null || true
# NetworkManager: WLAN-Stromsparen dauerhaft aus (falls NetworkManager benutzt wird)
if [ -d /etc/NetworkManager/conf.d ] && [ -z "$ZS_OHNE_SYSTEM" ] && [ ! -f /etc/NetworkManager/conf.d/zynsimple-wlan.conf ]; then
    printf '[connection]\nwifi.powersave = 2\n' > /etc/NetworkManager/conf.d/zynsimple-wlan.conf 2>/dev/null
fi

# LAN (Netzwerkkabel) für alle Programme: der NetworkManager bedient den Anschluss und hat ein Kabel-Profil „LAN“
# (DHCP, verbindet von selbst, LAN vor WLAN, WLAN bleibt verbunden). Stimmt schon alles oder bedient ein anderer Dienst
# (dhcpcd/ifupdown) den Anschluss, ändert sich nichts. Nach jedem Start prüft die Wache das noch einmal (dj/lan.py).
if [ -d "$SYSD" ] && [ -z "$ZS_OHNE_SYSTEM" ] && [ -f "$DEST/dj/lan.py" ]; then
    timeout 60 python3 "$DEST/dj/lan.py" einrichten 2>/dev/null || true
fi

# 2e) Wachhund des Raspberry Pi: friert das ganze Gerät ein, startet es nach 15 s von selbst neu.
#     Kostet keine Rechenzeit – systemd tippt nur alle paar Sekunden einen Zähler im Chip an. Gilt ab dem nächsten Einschalten.
if [ -d "$SYSD" ] && [ ! -f /etc/systemd/system.conf.d/zynsimple-wachhund.conf ]; then
    mkdir -p /etc/systemd/system.conf.d
    printf '# ZynSimple: Gerät eingefroren → nach 15 s Neustart\n[Manager]\nRuntimeWatchdogSec=15s\nRebootWatchdogSec=2min\n' \
        > /etc/systemd/system.conf.d/zynsimple-wachhund.conf 2>/dev/null && echo "Wachhund: eingerichtet (gilt ab dem nächsten Einschalten)"
fi

# 2e2) Bild bleibt an: systemd-logind tut bei Untätigkeit nie etwas (Debian-Standard ist schon „ignore“ – hier nur
#      festgeschrieben, damit kein Update daran dreht). Gilt ab dem nächsten Einschalten, nichts wird neu gestartet.
if [ -d "$SYSD" ] && [ ! -f /etc/systemd/logind.conf.d/zynsimple-bild.conf ]; then
    mkdir -p /etc/systemd/logind.conf.d 2>/dev/null
    printf '# ZynSimple: das Ruhebild bleibt – bei Untätigkeit nichts tun\n[Login]\nIdleAction=ignore\n' \
        > /etc/systemd/logind.conf.d/zynsimple-bild.conf 2>/dev/null || true
fi

# 2f) Altlasten früherer Versionen wegräumen (siehe dj/altlasten.sh) – ändert nichts, wenn nichts da ist
[ -f "$DEST/dj/altlasten.sh" ] && { ZS_PTH="$SITE/zynsimple.pth" bash "$DEST/dj/altlasten.sh" "$DEST" 2>/dev/null || true; }

schritt "4/6 Hänge ZynSimple in die Oberfläche ein"
# 3) Startdatei (.pth) anlegen – wird bei jedem Python-Start gelesen,
#    hängt sich aber nur in die Zynthian-Oberfläche ein.
#    Geht beim Einhängen etwas schief (z. B. Import-Fehler), startet die Zynthian-Oberfläche trotzdem; der Fehler
#    landet in boot-fehler.json – daran erkennt der Update-Rückfall (dj/update_rueckfall.py) eine kaputte Version.
cat > "$SITE/zynsimple.pth" <<PTH
import sys, os; p='$DEST'; exec("try:\n if os.path.isfile(p + '/zynsimple_boot.py'):\n  p in sys.path or sys.path.append(p)\n  __import__('zynsimple_boot')\nexcept Exception:\n try:\n  import json, time, traceback\n  open(p + '/boot-fehler.json', 'w').write(json.dumps({'t': time.time(), 'wo': 'pth', 'fehler': traceback.format_exc()[-4000:]}))\n except Exception:\n  pass", {'p': p, 'os': os, 'sys': sys})
PTH
echo "Startdatei:    $SITE/zynsimple.pth"
# Reste früherer Installationen an anderer Stelle entfernen
for ALT in /usr/local/lib/python3*/dist-packages/zynsimple.pth /usr/lib/python3/dist-packages/zynsimple.pth /zynthian/venv/lib/python3*/site-packages/zynsimple.pth; do
    [ -f "$ALT" ] && [ "$ALT" != "$SITE/zynsimple.pth" ] && rm -f "$ALT" && echo "Alte Startdatei entfernt: $ALT"
done

schritt "5/6 Selbsttest"
# 4) Kurzer Selbsttest
"$PY" -c "import zynsimple_boot, sys; assert any(type(f).__name__=='_Finder' for f in sys.meta_path); print('Selbsttest:    OK')"

# Merker für die Oberfläche: nach dem Neustart „Update fertig“ zeigen
VER=$(cat "$SRC/VERSION" 2>/dev/null || echo "?")
{ echo "$VER" > "$DEST/.update_fertig"; } 2>/dev/null || true
[ -f "$DEST/update-probe.json" ] && { ZS_DIR="$DEST" "$PY" "$DEST/dj/update_rueckfall.py" fertig || true; }
echo "Fertig! Version $VER ist installiert."
schritt "6/6 Die Oberfläche startet neu"
# 5) Oberfläche neu starten
if [ -z "$ZS_NO_RESTART" ] && command -v systemctl >/dev/null && systemctl list-units --type=service 2>/dev/null | grep -q zynthian.service; then
    echo "Starte die Zynthian-Oberfläche neu ..."
    systemctl restart zynthian || true
fi

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
PORT=$("$PY" -c "import json;print(json.load(open('$DEST/zynsimple.json')).get('web_port',8090))" 2>/dev/null || echo 8090)
echo
echo "Handy/Tablet:  http://${IP:-zynthian.local}:$PORT"
echo "                  oder http://zynthian.local:$PORT"
