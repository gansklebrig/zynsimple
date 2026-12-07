#!/bin/bash
# ZynSimple DJ-Pult: X-Sitzung (startx) anstelle der Zynthian-Oberfläche.
# Richtet Mixxx passend ein, dreht den Bildschirm, startet den DJ-Helfer (Tasten, LEDs, TR-8S-Clock) und Mixxx.
# Endet Mixxx, endet die Sitzung – der Dienst kehrt dann von selbst zum Zynthian zurück.
HIER="$(cd "$(dirname "$0")" && pwd)"
DATEN="${HOME:-/zynthian/zynthian-my-data/dj}"
[ -f /zynthian/config/zynthian_envars.sh ] && source /zynthian/config/zynthian_envars.sh
# gleiche Dreh-Einstellung wie Barden Beats, falls dort angepasst
[ -f /zynthian/zynthian-my-data/imres/einstellungen.sh ] && source /zynthian/zynthian-my-data/imres/einstellungen.sh
[ -f "$DATEN/einstellungen.sh" ] && source "$DATEN/einstellungen.sh"

# Zeitmarken für den Dauertest-Bericht („DJ-Start: x s (davon …)“) – gleiche Datei und Form wie in zynsimple-dj
export ZS_DJ_START_LOG="${ZS_DJ_START_LOG:-/tmp/zynsimple-dj-start.log}"
ZIEL_DATEI="${ZS_DJ_ZIEL:-/run/zynsimple-dj.ziel}"
jetzt_s() { local t="${EPOCHREALTIME:-$(date +%s.%N)}"; echo "${t/,/.}"; }
marke() { echo "$(date '+%F %T') MARKE $1 $(jetzt_s)${2:+ $2}" >> "$ZS_DJ_START_LOG" 2>/dev/null; return 0; }
marke sitzung
# Kurz auf etwas warten, aber nie länger als nötig: alle 0,1 s nachsehen, höchstens $1 Sekunden (statt fester sleeps)
warte_bis() {
  local grenze=$(( $1 * 10 )) i; shift
  for (( i = 0; i < grenze; i++ )); do "$@" && return 0; sleep 0.1; done
  "$@"
}
virmidi_da() { grep -q VirMIDI "${ZS_ASOUND_KARTEN:-/proc/asound/cards}" 2>/dev/null; }
# Kurzinfo über die USB-Sticks fürs DJ-Menü (läuft alle Ordner der Sticks durch – kann auf einer Festplatte Sekunden
# dauern): im Hintergrund, mit niedriger Priorität; Mixxx wartet nicht darauf
sticks_hintergrund() { nice -n 10 /usr/bin/python3 "$HIER/dj-einrichten.py" --nur-sticks >/dev/null 2>&1 & }

# Bild bleibt an: kein Bildschirmschoner, kein DPMS, Hintergrundlicht an (die Wache prüft das jede Minute nach)
xset s off -dpms s noblank 2>/dev/null
for b in /sys/class/backlight/*/bl_power; do [ -w "$b" ] && echo 0 > "$b" 2>/dev/null; done
command -v xsetroot >/dev/null && xsetroot -solid "#100e0d"

# Bildschirm drehen – beim V5 ist das Display kopfüber eingebaut.
# Überschreiben in $DATEN/einstellungen.sh: DJ_DREHEN=normal|inverted|left|right
DREHEN="${DJ_DREHEN:-${IMRES_DREHEN:-}}"
if [ -z "$DREHEN" ]; then
  case "${ZYNTHIAN_KIT_VERSION:-}" in V5*) DREHEN=inverted ;; *) DREHEN=normal ;; esac
fi
TOUCH="${DJ_TOUCH_DREHEN:-${IMRES_TOUCH_DREHEN:-$DREHEN}}"
xrandr_da() { xrandr >/dev/null 2>&1; }
warte_bis 5 xrandr_da
AUSGANG=$(xrandr 2>/dev/null | awk '/ connected/{print $1; exit}')
if [ -n "$AUSGANG" ]; then xrandr --output "$AUSGANG" --rotate "$DREHEN" 2>/dev/null
else xrandr -o "$DREHEN" 2>/dev/null; fi
case "$TOUCH" in
  inverted) MATRIX="-1 0 1 0 -1 1 0 0 1" ;; left) MATRIX="0 -1 1 1 0 0 0 0 1" ;;
  right) MATRIX="0 1 0 -1 0 1 0 0 1" ;; *) MATRIX="1 0 0 0 1 0 0 0 1" ;;
esac
xinput list --name-only 2>/dev/null | grep -i -E "touch|ft5|goodix|ili|edt" | while read -r GERAET; do
  xinput set-prop "$GERAET" "Coordinate Transformation Matrix" $MATRIX 2>/dev/null
done
echo "DJ-Pult: Bildschirm $AUSGANG → $DREHEN, Touch → $TOUCH"
command -v unclutter >/dev/null && unclutter -idle 1 -root &

PY=python3
for k in /zynthian/venv/bin/python3 /usr/bin/python3; do [ -x "$k" ] && { PY="$k"; break; }; done

# Startbildschirm mit der Gans und Ladebalken, bis Mixxx da ist
phase() { echo "$1" > /tmp/zynsimple-dj-phase; }
phase start
TKPY=""
for k in /zynthian/venv/bin/python3 /usr/bin/python3; do [ -x "$k" ] && "$k" -c "import tkinter" 2>/dev/null && { TKPY="$k"; break; }; done
[ -n "$TKPY" ] && "$TKPY" "$HIER/dj-splash.py" &

# Zynthian-Tasten als Controller, LEDs, TR-8S-Clock, BACK/MENU/STOP halten
"$PY" "$HIER/dj-helfer.py" &
HELFER=$!
# Handy-Seite (gleiche Adresse wie ZynSimple, Port 8090): Musik suchen und ins Deck laden
/usr/bin/python3 "$HIER/dj-web.py" &
WEB=$!
trap 'kill $HELFER $WEB 2>/dev/null' EXIT
# Der virtuelle MIDI-Anschluss muss stehen, bevor die Einrichtung die Controller einträgt und Mixxx ihn sucht. Bis 11.35
# stand hier fest „sleep 1“ – er ist aber fast immer schon da (zynsimple-dj lädt ihn vor dem Start): nur warten, wenn nicht.
warte_bis 2 virmidi_da || echo "DJ-Pult: virtueller MIDI-Anschluss fehlt – Zynthian-Tasten steuern Mixxx evtl. nicht"

# Mixxx einrichten (Ton, Controller, Bibliothek „MUSIK gekauft“, Kiste „Passt zur Handpan“, Aufnahmen, Ansicht)
phase einrichten
ZS_MIXXX=mixxx; [ -x /opt/mixxx-2.6/bin/mixxx ] && [ ! -f "$DATEN/.mixxx26-aus" ] && ZS_MIXXX=/opt/mixxx-2.6/bin/mixxx
export ZS_MIXXX
marke einrichten-anfang
/usr/bin/python3 "$HIER/dj-einrichten.py"
marke einrichten-ende
sticks_hintergrund
phase mixxx

# Mixxx 2.6 (mit Stems), wenn eingebaut – sonst die normale Version
MIXXX=mixxx
[ -x /opt/mixxx-2.6/bin/mixxx ] && [ ! -f "$DATEN/.mixxx26-aus" ] && MIXXX=/opt/mixxx-2.6/bin/mixxx
export ZS_MIXXX="$MIXXX"

# Fehlersuche (dj/mixxx-fehlersuche.sh): Symbole fürs Mixxx-2.6-Paket einmal im Hintergrund holen (12 MB, nie im
# Auftritt) – damit die Aufrufliste nach einem Absturz Funktionsnamen statt „??“ zeigt
. "$HIER/mixxx-fehlersuche.sh"
[ "$MIXXX" = /opt/mixxx-2.6/bin/mixxx ] && fs_symbole_holen >/dev/null 2>&1 &

# ☰-Knopf (oben rechts, über Mixxx): öffnet das DJ-Menü
TKPY_KNOPF="${TKPY:-}"
[ -n "$TKPY_KNOPF" ] && [ "${DJ_KNOPF:-an}" != "aus" ] && "$TKPY_KNOPF" "$HIER/dj-knopf.py" &
KNOPF=$!
# Hinweisleiste unten: was die Regler und F1–F4 gerade tun, plus kurze Einblendungen
[ -n "$TKPY_KNOPF" ] && [ "${DJ_LEISTE:-an}" != "aus" ] && "$TKPY_KNOPF" "$HIER/dj-hud.py" &
LEISTE=$!
trap 'kill $HELFER $WEB $KNOPF $LEISTE 2>/dev/null' EXIT

# Mixxx: Einstellungen und Bibliothek liegen in $DATEN/.mixxx (wird beim Zynthian-Backup mitgesichert)
DIAG="$DATEN/MUSIK gekauft/_Diagnose"
ABSTURZ=0
# Mixxx unerwartet zu (Absturz)? Log-Ende sichern, damit sich die Ursache finden lässt
# Speicherabbild nach einem Absturz: nur im Arbeitsspeicher (/tmp), nur wenn genug frei ist und der Kernel es in den
# Arbeitsordner schreibt („core“) – dann holt gdb die Aufrufliste heraus, danach wird das Abbild sofort gelöscht.
# Bis 6.93 lag das Abbild in /tmp (Arbeitsspeicher): bei einem Mixxx mit über 2 GB lief /tmp voll, das Abbild
# war abgeschnitten und gdb fand nichts („Cannot access memory“). Jetzt: /tmp nur, wenn dort reichlich Platz ist,
# sonst auf dem Datenträger – gelöscht wird es in beiden Fällen sofort nach dem Auslesen.
KERN="/tmp/zynsimple-mixxx-kern"
platz_mb() { df -Pm "$1" 2>/dev/null | awk 'NR==2{print $4}'; }
kern_erlaubt() {
  # Im Auftritt kein Abbild: 700 MB auf die Karte zu schreiben hält den Neustart von Mixxx über eine Minute auf
  fs_auftritt && return 1
  case "$(cat /proc/sys/kernel/core_pattern 2>/dev/null)" in core|core.%p|core.*) ;; *) return 1 ;; esac
  local frei; frei=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo 2>/dev/null)
  if [ "${frei:-0}" -gt 5000 ] && [ "$(platz_mb /tmp)" -gt 5000 ] 2>/dev/null; then
    KERN="/tmp/zynsimple-mixxx-kern"; return 0
  fi
  mkdir -p "$DATEN/.mixxx-kern" 2>/dev/null || return 1
  if [ "$(platz_mb "$DATEN/.mixxx-kern")" -gt 6000 ] 2>/dev/null; then
    KERN="$DATEN/.mixxx-kern"; return 0
  fi
  return 1
}
absturz_sichern() {
  mkdir -p "$DIAG" 2>/dev/null || return
  local BT=""
  local K; K=$(ls -1t "$KERN"/core* 2>/dev/null | head -n1)
  local KGROESSE=""
  [ -n "$K" ] && KGROESSE="$(du -m --apparent-size "$K" 2>/dev/null | cut -f1) MB in $KERN (frei danach $(platz_mb "$KERN") MB)"
  local WIE=""
  if [ "$UNTER_GDB" = 1 ] && [ -s "$GDBLOG" ]; then
    # Mixxx lief unter gdb (Dauertest): Aufrufliste kommt direkt aus dem gdb-Protokoll, ohne Abbild
    BT=$(fs_gdb_bericht "$GDBLOG" 700)
    WIE="unter gdb gestartet"
  elif [ -n "$K" ] && command -v gdb >/dev/null; then
    # zuerst der abgestürzte Faden (bis 8.3 stand er ganz unten und wurde abgeschnitten), mit Symbolen, wenn da
    local SYM; SYM=$(fs_symbol_ordner "$KERN")
    BT=$(fs_kern_auswerten "$MIXXX" "$K" "$SYM")
    WIE="aus dem Speicherabbild$([ -n "$SYM" ] && echo ", mit Symbolen" || echo ", ohne Symbole")"
    rm -rf "$KERN/symbole" 2>/dev/null
  fi
  rm -f "$KERN"/core* 2>/dev/null
  {
    echo "Mixxx unerwartet beendet: $(date '+%F %T') · Rückgabe $1 · $MIXXX"
    [ -f /opt/mixxx-2.6/stand.txt ] && echo "Paket: $(tr '\n' ' ' < /opt/mixxx-2.6/stand.txt)"
    echo "Keylock: $(grep -m1 '^keylock_engine' "$DATEN/.mixxx/mixxx.cfg" 2>/dev/null || echo Standard) · Wiederaufnahme: ${#TITEL_LETZT[@]} Titel"
    for T in "${TITEL_LETZT[@]}"; do echo "  im Deck beim Start: $T"; done
    echo "Strom: $(vcgencmd get_throttled 2>/dev/null) · $(vcgencmd measure_temp 2>/dev/null)"
    [ -n "$KGROESSE" ] && echo "Speicherabbild: $KGROESSE"
    if [ -n "$BT" ]; then echo "--- Aufrufliste (gdb, $WIE) ---"; echo "$BT"
    elif [ -n "$K" ]; then echo "--- Aufrufliste: gdb fehlt (kommt mit dem nächsten Mixxx-2.6-Paket) ---"; fi
    echo "--- letzte Kernel-Meldungen ---"; dmesg 2>/dev/null | grep -v -E "rp1dsi|systemd-sysv-generator" | tail -n 25
    echo "--- mixxx.log (Ende) ---"; tail -n 300 "$DATEN/.mixxx/mixxx.log" 2>/dev/null
  } > "$DIAG/mixxx-absturz-$(date +%F_%H%M%S).txt" 2>/dev/null
  # Analysierte Mixxx gerade einen Titel? Dann zählt er – nach zwei Abstürzen wird er repariert bzw. ausgeblendet
  BERICHT=$(ls -1t "$DIAG"/mixxx-absturz-*.txt 2>/dev/null | head -n1)
  [ -n "$BERICHT" ] && /usr/bin/python3 "$HIER/absturz_titel.py" merken "$BERICHT" 2>/dev/null
  ls -1t "$DIAG"/mixxx-absturz-*.txt 2>/dev/null | tail -n +11 | while read -r ALT; do rm -f "$ALT"; done
  # für den Dauertest und die Wache: Abstürze dieser Sitzung zählen
  echo "$(date +%s) $1" >> /run/zynsimple-mixxx-abstuerze 2>/dev/null
}
VERSUCH=0
SCHNELL=0
TITEL_LETZT=()
SKIN_ERSATZ=/run/zynsimple-dj-skin-ersatz
TITEL=()
while [ $VERSUCH -lt 8 ]; do
  VERSUCH=$((VERSUCH + 1))
  START=$(date +%s)
  # Kurz nach dem Einschalten melden sich USB-Geräte noch an. War beim letzten Mal ein DDJ dran, kurz auf ihn warten –
  # sonst startet Mixxx ohne ihn und der DDJ-Wächter müsste Mixxx gleich wieder neu starten („lädt neu“).
  if [ "$VERSUCH" -eq 1 ] && [ "$(cut -d. -f1 /proc/uptime)" -lt 150 ]; then
    command -v udevadm >/dev/null && udevadm settle -t 10 2>/dev/null
    if [ -f "$DATEN/.ddj-zuletzt" ]; then
      for _ in $(seq 1 20); do amidi -l 2>/dev/null | grep -qi DDJ && break; sleep 0.5; done
    fi
  fi
  # Merken, ob der DDJ beim Start von Mixxx da ist – nur wenn nicht, darf der DDJ-Wächter später neu starten
  if amidi -l 2>/dev/null | grep -qi DDJ; then
    echo 1 > /run/zynsimple-dj-ddj-start; touch "$DATEN/.ddj-zuletzt"
  else
    echo 0 > /run/zynsimple-dj-ddj-start
  fi
  echo "DJ-Pult: starte Mixxx (Versuch $VERSUCH)"
  [ "$VERSUCH" -eq 1 ] && { fs_gdb_gewuenscht "$DATEN" && marke mixxx gdb || marke mixxx; }
  # LV2-Effekte des Zynthian aus: manche bringen Mixxx beim Durchschalten der Effekte zum Absturz
  # (Mixxx bekommt nur seine eigenen, erprobten Effekte – Filter, Echo, Hall …)
  TITEL_LETZT=("${TITEL[@]}")
  # Titel, bei denen Mixxx mehrmals abstürzte: erst reparieren, dann ausblenden (dj/absturz_titel.py)
  /usr/bin/python3 "$HIER/absturz_titel.py" pflegen 2>/dev/null
  # Log sofort schreiben (sonst fehlen bei einem Absturz die letzten Sekunden – genau die wichtigen)
  LOGFLUSS=(--log-flush-level debug)
  UNTER_GDB=0
  GDBLOG="$DATEN/.mixxx-gdb.log"
  if fs_gdb_gewuenscht "$DATEN"; then
    # Dauertest (oder Datei $DATEN/.mixxx-gdb): Mixxx unter gdb – der Absturz-Faden wird sofort aufgeschrieben, und
    # jede Meldung „Timers cannot be stopped from another thread“ bekommt die Aufrufliste ihres Fadens
    UNTER_GDB=1
    echo "DJ-Pult: Mixxx läuft zur Fehlersuche unter gdb"
    SYM=$(fs_symbol_ordner /tmp/zynsimple-mixxx-gdb)
    LV2_PATH=/nonexistent-zynsimple fs_unter_gdb "$GDBLOG" "$SYM" "$MIXXX" --fullScreen "${LOGFLUSS[@]}" "${TITEL[@]}"
  elif kern_erlaubt; then
    mkdir -p "$KERN"; rm -f "$KERN"/core* 2>/dev/null
    ( cd "$KERN" && ulimit -c unlimited && LV2_PATH=/nonexistent-zynsimple exec "$MIXXX" --fullScreen "${LOGFLUSS[@]}" "${TITEL[@]}" )
  else
    LV2_PATH=/nonexistent-zynsimple "$MIXXX" --fullScreen "${LOGFLUSS[@]}" "${TITEL[@]}"
  fi
  RC=$?
  TITEL=()
  echo "DJ-Pult: Mixxx beendet ($RC)"
  # Unter gdb ohne Absturz, aber mit Timer-Warnung aus einem fremden Faden? Trotzdem festhalten – das ist die Spur
  if [ "$UNTER_GDB" = 1 ] && [ "$RC" -lt 128 ] && grep -q "^ZS-WARNUNG " "$GDBLOG" 2>/dev/null; then
    mkdir -p "$DIAG" 2>/dev/null
    { echo "Mixxx: Timer aus fremdem Faden beendet (ohne Absturz): $(date '+%F %T') · $MIXXX"
      [ -f /opt/mixxx-2.6/stand.txt ] && echo "Paket: $(tr '\n' ' ' < /opt/mixxx-2.6/stand.txt)"
      fs_gdb_bericht "$GDBLOG" 300; } > "$DIAG/mixxx-warnung-$(date +%F_%H%M%S).txt" 2>/dev/null
    ls -1t "$DIAG"/mixxx-warnung-*.txt 2>/dev/null | tail -n +6 | while read -r ALT; do rm -f "$ALT"; done
  fi
  # Sofort wieder zu (unter 20 s, ohne dass jemand beendet hat)? Das kann an der eigenen Ansicht liegen – oder ein
  # ganz gewöhnlicher Absturz sein (beim Hochfahren, beim ersten Tastendruck). Darum: das erste Mal wie einen Absturz
  # behandeln (unten: mit derselben Ansicht neu starten). Erst wenn es GLEICH NOCHMAL passiert, für diese Sitzung die
  # Standard-Ansicht LateNight nehmen – nie dauerhaft (Merkdatei in /run, nach dem nächsten Einschalten weg).
  if [ $(( $(date +%s) - START )) -lt 20 ] && [ ! -f "$ZIEL_DATEI" ] && [ ! -f /run/zynsimple-dj-neu ]; then
    SCHNELL=$((SCHNELL + 1))
  else
    SCHNELL=0
  fi
  if [ "$SCHNELL" -ge 2 ] && [ ! -f "$SKIN_ERSATZ" ] && grep -q "ZynSimple-Glut" "$DATEN/.mixxx/mixxx.cfg" 2>/dev/null; then
    echo "DJ-Pult: Mixxx ging zweimal sofort zu – nehme für diese Sitzung die Standard-Ansicht LateNight"
    absturz_sichern "$RC"
    touch "$SKIN_ERSATZ"
    /usr/bin/python3 "$HIER/dj-einrichten.py"
    continue
  fi
  # „USB-Stick neu einlesen“ aus dem Menü: Mixxx wurde dafür beendet → einrichten und neu starten
  if [ -f /run/zynsimple-dj-neu ]; then
    rm -f /run/zynsimple-dj-neu "$ZIEL_DATEI"
    echo "DJ-Pult: lese USB-Sticks neu ein"
    phase start
    [ -n "$TKPY" ] && "$TKPY" "$HIER/dj-splash.py" &
    phase einrichten
    # ☰ → ⚙ Einstellungen → Doppelte Titel löschen: nur hier, während Mixxx zu ist (keine Datei liegt im Deck)
    if [ -f /run/zynsimple-dj-auftrag.json ]; then
      echo "DJ-Pult: räume doppelte Titel auf"
      /usr/bin/python3 "$HIER/duplikate.py" auftrag /run/zynsimple-dj-auftrag.json > /run/zynsimple-dj-auftrag.txt 2>&1 \
        || echo "✕ Aufräumen ging schief" > /run/zynsimple-dj-auftrag.txt
    fi
    if [ -f /run/zynsimple-dj-nur-laden ]; then          # ⚙ Einstellungen übernehmen: Musik nicht neu einlesen
      rm -f /run/zynsimple-dj-nur-laden
      /usr/bin/python3 "$HIER/dj-einrichten.py"
    else
      ZS_NEU_EINLESEN=1 /usr/bin/python3 "$HIER/dj-einrichten.py"
    fi
    sticks_hintergrund
    phase mixxx
    continue
  fi
  # Niemand hat beendet (kein Menü-Befehl) → Absturz: Log sichern und Mixxx neu starten, statt zum Zynthian zu fallen
  if [ ! -f "$ZIEL_DATEI" ]; then
    ABSTURZ=$((ABSTURZ + 1))
    echo "DJ-Pult: Mixxx ist abgestürzt ($ABSTURZ.) – starte neu"
    absturz_sichern "$RC"
    # dort weitermachen, wo die Musik war (Titel in die Decks, Stelle und Play setzt das Mapping)
    mapfile -t TITEL < <(/usr/bin/python3 "$HIER/dj-wiederauf.py" 2>/dev/null)
    # Absturz-Schleife verhindern: Ist Mixxx schon mit genau diesen Titeln gestartet und nach kurzer Zeit wieder
    # abgestürzt, liegt es vermutlich an einem davon – dann diesmal mit leeren Decks starten (die Titel bleiben in
    # der Bibliothek, man lädt sie bei Bedarf von Hand).
    if [ ${#TITEL[@]} -gt 0 ] && [ "${TITEL[*]}" = "${TITEL_LETZT[*]}" ] && [ $(( $(date +%s) - START )) -lt 120 ]; then
      echo "DJ-Pult: Mixxx stürzte gleich nach der Wiederaufnahme wieder ab – starte diesmal mit leeren Decks"
      TITEL=()
      /usr/bin/python3 -c "import sys; open(sys.argv[1], 'w').write('var ZynSimpleWiederauf = null;\\n')" \
        "$DATEN/.mixxx/controllers/ZynSimple-Wiederauf.js" 2>/dev/null
    fi
    [ ${#TITEL[@]} -gt 0 ] && echo "DJ-Pult: Wiederaufnahme mit ${#TITEL[@]} Titel(n)"
    # Mehrmals hintereinander mit Mixxx 2.6 (Stems)? Für diese Sitzung die normale Version nehmen
    if [ $ABSTURZ -ge 3 ] && [ "$MIXXX" != mixxx ] && command -v mixxx >/dev/null; then
      echo "DJ-Pult: Mixxx 2.6 stürzt wiederholt ab – nehme für jetzt die normale Version"
      MIXXX=mixxx; ZS_MIXXX=mixxx; export ZS_MIXXX
    fi
    phase start
    [ -n "$TKPY" ] && "$TKPY" "$HIER/dj-splash.py" &
    phase mixxx
    # Erst weitermachen, wenn die alte Mixxx-Instanz wirklich weg ist und die Soundkarte wieder frei –
    # sonst bekommt das neue Mixxx kein Ausgabegerät und alles bleibt stumm („lässt sich nicht entmuten“)
    for _ in $(seq 1 30); do
      if ! pgrep -x mixxx >/dev/null 2>&1 && ! grep -qs -v closed /proc/asound/card*/pcm*p/sub*/status; then break; fi
      sleep 0.5
    done
    pkill -9 -x mixxx 2>/dev/null
    sleep 1
    continue
  fi
  break
done
