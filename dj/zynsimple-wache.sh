#!/bin/bash
# ZynSimple Wache: schreibt alle 10 s auf, wie es dem Zynthian geht (Strom, Wärme, Last, Speicher,
# wer am meisten Rechenzeit braucht) und was der Kernel Auffälliges meldet (I2C/Tasten, Unterspannung,
# Speicher voll, hängende Prozesse) und wie oft der Ton ausgesetzt hat. Friert das Gerät ein, steht nach dem Neustart hier, was davor los war.
# Kopie fürs Weitergeben: Ordner „MUSIK gekauft/_Diagnose“ (per WLAN am PC sichtbar).
DIR=/zynthian/zynthian-my-data/zynsimple
LOG="$DIR/wache.log"
AUSGABE="/zynthian/zynthian-my-data/dj/MUSIK gekauft/_Diagnose"
mkdir -p "$DIR"
# Beim Start: das Protokoll vom letzten Mal sichern (das enthält den Moment vor dem Einfrieren)
if [ -s "$LOG" ]; then
  mkdir -p "$AUSGABE" 2>/dev/null
  cp "$LOG" "$AUSGABE/wache-bis-$(date -r "$LOG" +%Y-%m-%d_%H-%M).txt" 2>/dev/null
  ls -1t "$AUSGABE"/wache-bis-*.txt 2>/dev/null | tail -n +11 | xargs -r rm -f
  mv "$LOG" "$LOG.vorher"
fi
echo "=== Start $(date '+%F %T') · $(uname -r) ===" > "$LOG"
# Wachhund (Neustart, falls das ganze Gerät einfriert) – steht hier, ob er wirklich scharf ist
echo "WACHHUND $(systemctl show -p RuntimeWatchdogUSec --value 2>/dev/null || echo '?') · /dev/watchdog $([ -e /dev/watchdog ] && echo da || echo fehlt)" >> "$LOG"
# Ton-Aussetzer: der Ton-Server (JACK) meldet jeden Moment, in dem die Rechenzeit nicht gereicht hat (XRUN).
# Jede Meldung = eine Zeile in dieser Datei; die Schleife unten zählt sie alle 10 s und leert sie.
# (Im DJ-Pult spielt Mixxx ohne JACK – dort gibt es diese Zählung nicht.)
AUSSETZER="${ZS_AUSSETZER:-/run/zynsimple-aussetzer}"
: > "$AUSSETZER" 2>/dev/null
# Der Ton-Server selbst schweigt darüber (Zynthian startet ihn mit „-s“ = still): bis 11.86 stand hier darum immer 0. Das
# Mischpult schreibt jeden Aussetzer („Jack Audio XRUN! =>count …“) – darum beide Protokolle.
journalctl -u jack2 -u zynthian -f -n 0 -o cat 2>/dev/null | grep --line-buffered -i "xrun" >> "$AUSSETZER" 2>/dev/null &
AUS_SUMME=0
# Mischpult kommt nicht hoch, weil JACK keine neuen Teilnehmer annimmt („ZynMidiRouter: Error activating jack client“ –
# zynthian.sh startet die Oberfläche dann alle 10 s neu, ohne Ende; Dauertest 6.12.: 3 min lang). Jede solche Meldung
# = eine Zeile hier; ab 2 in einer Minute startet die Wache JACK und die Oberfläche neu (höchstens alle 3 min).
JACKFEHLER="${ZS_JACKFEHLER:-/run/zynsimple-jackfehler}"
: > "$JACKFEHLER" 2>/dev/null
journalctl -u zynthian -f -n 0 -o cat 2>/dev/null | grep --line-buffered -E "Failed to initiali[sz]e zynmidirouter|Error activating jack client" >> "$JACKFEHLER" 2>/dev/null &
JACK_NEU_AB=0
dmesg -w -T 2>/dev/null | grep --line-buffered -iE "i2c|mcp23|gpio|under-?voltage|throttl|oom|out of memory|hung_task|blocked for more|soft lockup|mmc|usb .*disconnect|ext4.*error|fat.*error" \
  | while read -r z; do echo "KERNEL $z" >> "$LOG"
      # hängt ein Prozess an der Karte: wer wartet worauf, wer hat ihn gestartet, wie viel ist noch zu schreiben (kernel-d.sh)
      case "$z" in *"blocked for more"*) bash "$(dirname "$0")/kernel-d.sh" "$z" >> "$LOG" 2>/dev/null ;; esac
    done &
HIER="$(cd "$(dirname "$0")" && pwd)"
# Läuft die Soundkarte wirklich? Sonst Ton-Server neu (dj/ton-wache.sh, eigener Takt: alle 3 s)
[ -f "$HIER/ton-wache.sh" ] && ZS_WACHE_LOG="$LOG" bash "$HIER/ton-wache.sh" &
KONF=/zynthian/zynthian-my-data/zynsimple/diagnose.json
# Gemeinsamer MIDI-Verteiler (zyngemeinsam): fällt er aus, startet verteiler_pruefen den alten Weg (ttymidi + DIN-Thru)
verteiler_pruefen() { :; }
[ -f "$HIER/../gemeinsam/verteiler-wache.sh" ] && . "$HIER/../gemeinsam/verteiler-wache.sh"
VORHER=""
LETZT_PROG="$(cat "$DIR/letztes-programm" 2>/dev/null)"
PROG_KANDIDAT=""; PROG_STABIL=0
KEINE_SEIT=""
AUFTRITT="${ZS_AUFTRITT:-/zynthian/zynthian-my-data/auftritt-modus}"
AUFTRITT_VORHER=""
# Update mit Rückfall: solange diese Datei da ist (install.sh legt sie an), prüft die Wache die neue Version
PROBE="$DIR/update-probe.json"
N=0
TOP=""
# LAN-Anschluss (eth0, neuere Systeme end0) – Stand merken, Wechsel protokollieren (siehe Schleife)
LAN_SYS=/sys/class/net/eth0; [ -d "$LAN_SYS" ] || LAN_SYS=/sys/class/net/end0
LAN_K=""; LAN_IP=""; LAN_SEIT=0; LAN_EINRICHTEN=""
THR_VORHER=""
THR_START=""
# Unterspannung IM BETRIEB (nicht nur beim Einschalten) → diese Datei; alle Prüfungen (Gesundheit, Auftritts-Check,
# Bühnen-Check) warnen nur dann. Beim Zynthian V5 steht Bit 16 fast immer schon in der ersten Sekunde nach dem
# Einschalten (Einschaltmoment der Stromversorgung auf der Platine) – das ist harmlos und kein Netzteil-Problem.
STROM_BETRIEB="${ZS_STROM_BETRIEB:-/run/zynsimple-unterspannung-betrieb}"
# Wie zäh schreibt die Speicherkarte? Aus /proc/diskstats: mittlere Dauer je Schreibvorgang bzw. je „wirklich auf die Karte damit“
# (flush) in den letzten 10 s. Ab 150 ms im Protokoll: „ karte_zaeh=960ms/12“ (Dauer/Anzahl). 11.84 las dafür /proc/pressure/io –
# im Dauertest vom 25.12.2026 stand davon in keiner Zeile etwas (vermutlich Kernel ohne PSI).
IO_DATEI="${ZS_WACHE_IO:-/proc/diskstats}"
IO_STAND="${ZS_WACHE_IO_STAND:-/run/zynsimple-wache-io}"
io_stau() {   # läuft in $( ) – der letzte Stand liegt darum in einer Datei (Arbeitsspeicher)
  local j v
  j=$(awk '$3=="mmcblk0"{print $8+0, $11+0, $19+0, $20+0; exit}' "$IO_DATEI" 2>/dev/null)
  [ -n "$j" ] || return 0
  v=$(cat "$IO_STAND" 2>/dev/null)
  echo "$j" > "$IO_STAND" 2>/dev/null
  [ -n "$v" ] || return 0
  echo "$v $j" | awk '{ws=$5-$1; wt=$6-$2; fs=$7-$3; ft=$8-$4; m=0; n=0
    if (ws>0 && wt>=0) {m=wt/ws; n=ws}
    if (fs>0 && ft>=0 && ft/fs>m) {m=ft/fs; n=fs}
    if (m>=150) printf " karte_zaeh=%dms/%d", m, n}'
  return 0
}

# vcgencmd get_throttled in Worte: Bit 0/2 = jetzt, Bit 16/18 = seit dem Einschalten schon einmal
# ps-Zeilen „pcpu rss unit comm args…“ → „comm(skript)@dienst cpu% MB | …“ (Skript: erstes Argument auf .py/.sh/.js)
top_text() {
  awk '$4 == "ps" { next }   # die eigene Messung nicht mitzählen
       { s = ""; for (i = 5; i <= NF; i++) if ($i ~ /\.(py|sh|js)$/) { s = $i; sub(".*/", "", s); break }
         u = $3; sub(/\.service$/, "", u); if (u == "-" || u ~ /\.(scope|slice)$/) u = ""
         printf "%s%s%s %s%% %dMB | ", $4, (s != "" ? "(" s ")" : ""), (u != "" ? "@" u : ""), $1, $2 / 1024 }'
}

# Rechenzeit JETZT (seit der letzten Messung), nicht „ps pcpu“: das ist der Schnitt seit dem Start des Prozesses. Im
# Dauertest 7.12.2026 stand so „python@zynsimple-stems 103%“ oben, während die Stems längst pausierten (der Wert sank
# danach stundenlang wie 1/t), und ein lange laufender Prozess, der plötzlich viel rechnet, ging unter.
# Liest einmal alle /proc/<pid>/stat (wie ps auch), merkt utime+stime je Prozess in einer Datei in /run und gibt die
# Zeilen „pcpu rss unit comm args“ der 4 größten für top_text aus. Erste Messung (keine alte Datei) → leer.
CPU_STAND="${ZS_CPU_STAND:-/run/zynsimple-wache-cpu}"
CPU_PROC="${ZS_PROC:-/proc}"
top_jetzt() {
  local hz up liste pids
  hz=$(getconf CLK_TCK 2>/dev/null); hz=${hz:-100}
  up=$(cut -d' ' -f1 "$CPU_PROC/uptime" 2>/dev/null)
  [ -n "$up" ] || return 0
  liste=$(cat "$CPU_PROC"/[0-9]*/stat 2>/dev/null | awk -v alt="$CPU_STAND" -v hz="$hz" -v up="$up" '
    BEGIN { t0 = ""; while ((getline z < alt) > 0) { split(z, a, " "); if (a[1] == "T") t0 = a[2]; else v[a[1]] = a[2] }
            close(alt); aus = alt ".neu"; print "T", up > aus }
    { pid = $1; s = $0; sub(/^.*\) /, "", s); n = split(s, f, " "); if (n < 20) next
      k = pid ":" f[20]; t = f[12] + f[13]; print k, t > aus
      if (t0 == "" || up <= t0) next
      if (k in v) p = (t - v[k]) * 100 / hz / (up - t0)
      else if (f[20] / hz >= t0) p = t * 100 / hz / (up - t0)   # seit der letzten Messung neu gestartet: alles zählt
      else next
      if (p >= 0.05) printf "%.1f %s\n", p, pid }')
  mv -f "$CPU_STAND.neu" "$CPU_STAND" 2>/dev/null
  [ -n "$liste" ] || return 0
  liste=$(echo "$liste" | sort -rn | head -4)
  pids=$(echo "$liste" | awk '{printf "%s%s", (NR > 1 ? "," : ""), $2}')
  # „pcpu rss unit comm args“ in der Reihenfolge von liste (ps -p sortiert nach PID)
  ps -o pid=,rss=,unit=,comm=,args= -p "$pids" 2>/dev/null | awk -v liste="$liste" '
    BEGIN { n = split(liste, z, "\n"); for (i = 1; i <= n; i++) { split(z[i], a, " "); p[a[2]] = a[1]; r[i] = a[2] } }
    { pid = $1; $1 = ""; zeile[pid] = $0 }
    END { for (i = 1; i <= n; i++) if (r[i] in zeile) print p[r[i]] zeile[r[i]] }'
}

# Prüfungen, die Python starten (Update-Rückfall, Rettung), laufen NEBENHER – nie in der Mess-Schleife. Am 15.12.2026
# um 23:32 (Update 11.68 → 11.71) brauchte eine Runde 46 s und die nächste 51 s statt 10 s: beide Prüfungen starteten
# nacheinander je einen Python, während die Karte vom Update ohnehin voll zu tun hatte. Genau dann – bei Last 9,99 –
# fehlen die Messwerte, also das, was der nächste Fehlerbericht braucht. Darum: losgelöst, mit kleiner Priorität
# (nice/ionice, wie beim Hochladen der Diagnose) und höchstens eine Prüfung derselben Art gleichzeitig (Sperrdatei).
SPERREN="${ZS_SPERREN:-/run}"
nebenher() {   # nebenher <name> <frist s> <präfix> <skript> [args…]
  local name="$1" frist="$2" praefix="$3"; shift 3
  local sperre="$SPERREN/zynsimple-wache-$name.laeuft" alt
  if [ -e "$sperre" ]; then
    alt=$(( $(date +%s) - $(stat -c %Y "$sperre" 2>/dev/null || echo 0) ))
    [ "$alt" -lt "$((frist + 30))" ] && return 0      # läuft noch – nicht noch einmal starten
    rm -f "$sperre" 2>/dev/null
  fi
  ( date '+%F %T' > "$sperre" 2>/dev/null
    timeout "$frist" nice -n 10 ionice -c 3 /usr/bin/python3 "$@" 2>&1 | while IFS= read -r z; do
      # Zeilen, die schon mit Datum und Uhrzeit anfangen (update_rueckfall.py notiert so), nicht doppelt stempeln
      case "$z" in [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]\ [0-9][0-9]:[0-9][0-9]:[0-9][0-9]\ *) z=${z#* }; z=${z#* } ;; esac
      [ -n "$z" ] && echo "$(date '+%F %T') $praefix$z" >> "$LOG"
    done
    rm -f "$sperre" 2>/dev/null ) &
}
# Läuft gerade ein Update? (Installation: Merker von install.sh; Probe: die ersten Minuten nach einem Update werden
# geprüft) – steht in jeder Messzeile als „update=…“, damit der nächste Bericht die Frage nicht offenlässt.
update_lage() {
  local t=""
  merker_gilt "${ZS_INST_MERKER:-/run/zynsimple-installation}" && t="Installation"
  [ -f "$PROBE" ] && t="${t:+$t+}Probe"
  [ -n "$t" ] && echo " update=$t"
}
# Takt der Wache selbst: Zwischen zwei Messungen liegen normalerweise 10–11 s. Mehr heißt: das Gerät war überlastet
# oder die Karte zu langsam (dann fehlen Messwerte, und das muss im Protokoll stehen). Ein Sprung von Stunden ist
# keine Verzögerung, sondern die gestellte Uhr: der Zynthian hat keine Batterie-Uhr und holt die Zeit aus dem Netz –
# am 15.12.2026 lief er ab 22:14 Uhr über eine Stunde mit dem Datum vom 13.12., bis das LAN-Kabel kam.
takt_text() {   # takt_text <sekunden seit der letzten Messung> <last> <update-lage> → Hinweis oder nichts
  local d="$1"
  if [ "$d" -lt -60 ] || [ "$d" -gt 3600 ]; then
    echo "ZEIT gestellt: die Uhr sprang um $d s (keine Batterie-Uhr, Zeit kommt aus dem Netz) – alle Zeiten davor in diesem Protokoll sind falsch"
  elif [ "$d" -ge 20 ]; then
    echo "WACHE spät: $d s statt 10 s bis zu dieser Messung (last=$2)${3:+ ·${3}} – überlastet oder Karte langsam; dazwischen fehlen Messwerte"
  fi
}

strom_text() {
  local w=$(( ${1:-0} )) t=""
  (( w & 0x1 )) && t="$t JETZT Unterspannung (Netzteil zu schwach – Ton-Aussetzer und Abstürze möglich);"
  (( w & 0x4 )) && t="$t JETZT gedrosselt;"
  (( w & 0x8 )) && t="$t JETZT Temperatur-Grenze;"
  (( w & 0x10000 )) && t="$t seit dem Einschalten Unterspannung gewesen;"
  (( w & 0x40000 )) && t="$t seit dem Einschalten gedrosselt gewesen;"
  (( w & 0x80000 )) && t="$t seit dem Einschalten Temperatur-Grenze erreicht;"
  echo "${t:- alles gut}"
}
# Unerwarteter Wechsel (DJ-Pult plötzlich weg, ohne dass jemand im Menü gewechselt hat): Bericht schreiben
# Merker mit Ablaufzeit (dj/merker.py): Datei beginnt mit „<bis> …“ (Sekunden seit 1970)
merker_gilt() {
  local bis; bis=$(cut -d' ' -f1 "$1" 2>/dev/null | tr -cd 0-9)
  [ -n "$bis" ] && [ "$(date +%s)" -lt "$bis" ]
}
geplant() {
  [ -f /run/zynsimple-dj.ziel ] && return 0
  # Dauertest (läuft oder räumt auf) und gewollte Wechsel (Merker mit Ablaufzeit, dj/merker.py) sind bestellt
  [ -f /run/zynsimple-dauertest.laeuft ] && [ $(( $(date +%s) - $(stat -c %Y /run/zynsimple-dauertest.laeuft 2>/dev/null || echo 0) )) -lt 90 ] && return 0
  merker_gilt /run/zynsimple-dauertest.aufraeumen && return 0
  merker_gilt /run/zynsimple-wechsel && return 0
  [ -f /run/zynsimple-dj.ziel-zuletzt ] && [ $(( $(date +%s) - $(stat -c %Y /run/zynsimple-dj.ziel-zuletzt 2>/dev/null || echo 0) )) -lt 60 ]
}

# Zynthian-Webconf (Port 80) im Dauer-Neustart? Seit dem 04.12. startete sie alle 10–20 s neu; jeder Start rechnet ~1 s
# mit voller Kraft und ~220 MB – genau im Takt kamen Ton-Aussetzer (Tekk-Maschine, Barden Beats). Wechselt ihre PID
# 4× in 3 Minuten, hält die Wache sie bis zum nächsten Einschalten an (der Zynthian-Code bleibt unverändert; ZynSimple
# braucht sie nicht – dafür gibt es die Zentrale) und legt ihr Protokoll in den Diagnose-Ordner.
WC_PID=""; WC_WECHSEL=""; WC_AUS=""
WC_MUSTER="${ZS_WEBCONF_MUSTER:-zynthian_webconf\.py}"
WC_DIENST="${ZS_WEBCONF_DIENST:-zynthian-webconf}"
webconf_pruefen() {   # $1 = jetzige PID (leer = läuft nicht), $2 = Zeit in s → 0, wenn angehalten werden soll
  local wp="$1" jetzt="$2" neu="" n=0 t
  if [ -n "$wp" ] && [ -n "$WC_PID" ] && [ "$wp" != "$WC_PID" ]; then
    WC_WECHSEL="$WC_WECHSEL $jetzt"
  fi
  [ -n "$wp" ] && WC_PID="$wp"
  for t in $WC_WECHSEL; do [ $((jetzt - t)) -le 180 ] && { neu="$neu $t"; n=$((n + 1)); }; done
  WC_WECHSEL="$neu"
  [ "$n" -ge 4 ]
}
webconf_anhalten() {
  mkdir -p "$AUSGABE" 2>/dev/null
  {
    echo "Zynthian-Webconf startet ständig neu: $(date '+%F %T') – von der ZynSimple-Wache bis zum nächsten Einschalten angehalten"
    echo "--- Dienst ---"; systemctl show -p ActiveState,SubState,NRestarts,ExecMainStatus "$WC_DIENST" 2>/dev/null
    echo "--- Protokoll (Ende) ---"; journalctl -u "$WC_DIENST" -n 120 --no-pager 2>/dev/null
    echo "--- Port 80 und 443 ---"; ss -ltnp 2>/dev/null | grep -E ':(80|443) '
  } > "$AUSGABE/webconf-$(date +%F_%H%M%S).txt" 2>/dev/null
  systemctl stop "$WC_DIENST" >/dev/null 2>&1
  echo "$(date '+%F %T') WEBCONF startete ständig neu (4× in 3 min, kostet Ton-Aussetzer) – angehalten bis zum nächsten Einschalten; Protokoll im Diagnose-Ordner" >> "$LOG"
  WC_AUS=1
}

# Bild bleibt an (seit 11.03): Das Ruhebild soll nie von selbst verschwinden. Jede Minute nachsehen, ob in der laufenden
# X-Sitzung (Mischpult, DJ-Pult, Tekk-Maschine, Bard Hero, Barden Beats) Bildschirmschoner oder DPMS wieder an sind, ob
# das Hintergrundlicht aus ist (bl_power/brightness) oder der Prozessor auf Sparflamme steht (so hinterlässt es das
# Energiesparen des Zynthian, powersave_control.sh) – dann wieder einschalten und eine Zeile BILD ins Protokoll.
# Kostet: ein „xset q“ je Minute, nur wenn ein X-Server läuft. Hat jemand im Mischpult „Bild aus nach …“ gewählt
# (Datei .bild-darf-aus), bleibt alles, wie es ist.
BILD_MARKE="${ZS_BILD_DARF_AUS:-$DIR/.bild-darf-aus}"
BILD_LICHT="${ZS_BACKLIGHT:-/sys/class/backlight}"
BILD_CPU="${ZS_CPUFREQ:-/sys/devices/system/cpu}"
bild_x() {   # xset mit Anzeige und Anmeldung des laufenden X-Servers (startx legt sie in -auth ab)
  local a d au
  a=$(pgrep -a -x Xorg 2>/dev/null | head -n 1)
  [ -n "$a" ] || return 1
  d=$(echo "$a" | grep -o ' :[0-9][0-9]*' | head -n 1 | tr -d ' '); d=${d:-:0}
  au=$(echo "$a" | grep -o -- '-auth [^ ]*' | head -n 1 | cut -d' ' -f2)
  [ -n "$au" ] || au=/root/.Xauthority
  DISPLAY="$d" XAUTHORITY="$au" timeout 5 xset "$@" 2>/dev/null
}
bild_pruefen() {   # gibt aus, was nicht stimmte (leer = alles gut), und schaltet es wieder an
  [ -e "$BILD_MARKE" ] && return 0
  local q t f w m g grund=""
  if q=$(bild_x q); then
    echo "$q" | grep -q "DPMS is Enabled" && grund="$grund DPMS an;"
    echo "$q" | grep -qE "Monitor is (Off|in Standby|in Suspend)" && grund="$grund Bildschirm war aus (DPMS);"
    t=$(echo "$q" | awk '/timeout:/ {print $2; exit}')
    [ -n "$t" ] && [ "$t" != 0 ] && grund="$grund Bildschirmschoner nach $t s;"
    if [ -n "$grund" ]; then
      bild_x +dpms; bild_x dpms force on; bild_x s off -dpms s noblank; bild_x s reset
    fi
  fi
  for f in "$BILD_LICHT"/*/bl_power; do
    [ -f "$f" ] || continue
    w=$(cat "$f" 2>/dev/null)
    if [ -n "$w" ] && [ "$w" != 0 ]; then echo 0 > "$f" 2>/dev/null; grund="$grund Hintergrundlicht aus (bl_power=$w);"; fi
  done
  for f in "$BILD_LICHT"/*/brightness; do
    [ -f "$f" ] || continue
    if [ "$(cat "$f" 2>/dev/null)" = 0 ]; then
      m=$(cat "$(dirname "$f")/max_brightness" 2>/dev/null); m=${m:-255}
      echo "$m" > "$f" 2>/dev/null; grund="$grund Helligkeit 0 (jetzt $m);"
    fi
  done
  for f in "$BILD_CPU"/cpu[0-9]*/cpufreq/scaling_governor; do
    [ -f "$f" ] || continue
    g=$(cat "$f" 2>/dev/null)
    if [ "$g" = powersave ]; then echo performance > "$f" 2>/dev/null; case "$grund" in *Prozessor*) ;; *) grund="$grund Prozessor auf Sparflamme;";; esac; fi
  done
  [ -n "$grund" ] && echo "$grund"
  return 0
}

wechsel_bericht() {
  mkdir -p "$AUSGABE" 2>/dev/null || return
  {
    echo "Unerwarteter Wechsel: $(date '+%F %T') · vorher [$1] → jetzt [$2]"
    echo "--- Wache (letzte 40 Zeilen) ---"; tail -n 40 "$LOG"
    echo "--- Kernel ---"; dmesg -T 2>/dev/null | tail -n 30
    echo "--- DJ-Sitzung ---"; journalctl -u zynsimple-dj -n 120 --no-pager 2>/dev/null
    echo "--- Zynthian ---"; journalctl -u zynthian -n 60 --no-pager 2>/dev/null
    echo "--- mixxx.log (Ende) ---"; tail -n 200 /zynthian/zynthian-my-data/dj/.mixxx/mixxx.log 2>/dev/null
  } > "$AUSGABE/wechsel-$(date +%F_%H%M%S).txt" 2>/dev/null
  ls -1t "$AUSGABE"/wechsel-*.txt 2>/dev/null | tail -n +11 | xargs -r rm -f
}
while true; do
  N=$((N + 1))
  thr=$(vcgencmd get_throttled 2>/dev/null | cut -d= -f2)
  temp=$(vcgencmd measure_temp 2>/dev/null | cut -d= -f2)
  last=$(cut -d' ' -f1-3 /proc/loadavg)
  frei=$(awk '/MemAvailable/{printf "%d", $2/1024}' /proc/meminfo)
  # Platz auf der SD-Karte (frei= ist der Arbeitsspeicher) – volle Karte = langsames Speichern, Stems halten an
  karte=$(df -Pm /zynthian/zynthian-my-data 2>/dev/null | awk 'NR==2{print $4}')
  up=$(update_lage)
  # Eigener Takt: zu spät (überlastet) oder Uhr gestellt? – beides gehört ins Protokoll, bevor gemessen wird
  JETZT_S=$(date +%s)
  if [ -n "$LETZT_S" ]; then
    tx=$(takt_text "$((JETZT_S - LETZT_S))" "$last" "$up")
    [ -n "$tx" ] && echo "$(date '+%F %T') $tx" >> "$LOG"
  fi
  LETZT_S=$JETZT_S
  if [ -n "$thr" ] && [ "$thr" != "$THR_VORHER" ]; then
    echo "$(date '+%F %T') STROM $thr:$(strom_text "$thr")" >> "$LOG"; THR_VORHER="$thr"
  fi
  if [ -n "$thr" ]; then
    [ -z "$THR_START" ] && THR_START="$thr"
    if [ $(( thr & 0x1 )) -ne 0 ] || { [ $(( thr & 0x10000 )) -ne 0 ] && [ $(( THR_START & 0x10000 )) -eq 0 ]; }; then
      if [ ! -e "$STROM_BETRIEB" ]; then
        date '+%F %T' > "$STROM_BETRIEB" 2>/dev/null
        echo "$(date '+%F %T') STROM im Betrieb: Unterspannung trat nach dem Start auf ($thr)" >> "$LOG"
      fi
    fi
  fi
  swap=$(awk '/SwapTotal/{t=$2} /SwapFree/{f=$2} END{printf "%d", (t-f)/1024}' /proc/meminfo)
  # Auftritts-Modus: umgeschaltet? Dann Hintergrund leiser stellen bzw. wieder anstoßen (dj/auftritt_dienst.py)
  if [ -e "$AUFTRITT" ]; then au=1; else au=0; fi
  if [ "$au" != "$AUFTRITT_VORHER" ]; then
    if [ -n "$AUFTRITT_VORHER" ] || [ "$au" = 1 ]; then
      echo "$(date '+%F %T') $(timeout 30 /usr/bin/python3 "$HIER/auftritt_dienst.py" wechsel "$au" 2>&1 | tail -n 1)" >> "$LOG"
    fi
    AUFTRITT_VORHER="$au"
  fi
  ZG_MELDUNG=""; verteiler_pruefen 2>/dev/null; [ -n "$ZG_MELDUNG" ] && echo "$(date '+%F %T') $ZG_MELDUNG" >> "$LOG"
  # Bild bleibt an: jede Minute (und kurz nach dem Start) Schoner, DPMS, Hintergrundlicht prüfen
  if [ $((N % 6)) -eq 5 ] || [ "$N" -eq 2 ]; then
    b=$(bild_pruefen)
    [ -n "$b" ] && echo "$(date '+%F %T') BILD war aus oder drohte auszugehen:$b – wieder an (Ruhebild bleibt; ⋯ Mehr → Anzeige → „Bild aus nach“)" >> "$LOG"
  fi
  if [ -z "$WC_AUS" ] && webconf_pruefen "$(pgrep -of "$WC_MUSTER" 2>/dev/null)" "$(date +%s)"; then webconf_anhalten; fi
  # Wer braucht am meisten Rechenzeit? – im Auftritts-Modus nur jede Minute (die Wache selbst soll kaum etwas kosten)
  if [ "$au" = 0 ] || [ $((N % 6)) -eq 1 ] || [ -z "$TOP" ]; then
    # mit Skriptname und Dienst, z. B. „python3(analyse-arbeiter.py)@zynsimple-analyse 90.1% 220MB“ – sonst bleibt
    # ein kurzlebiges „python3 90% 220MB“ alle 20 s ein Rätsel (Dauertest 04.12.: wer war das?)
    # Rechenzeit seit der letzten Messung (top_jetzt); nur beim allerersten Mal der Schnitt seit Prozessstart (ps)
    TOP=$(top_jetzt | top_text)
    [ -n "$TOP" ] || TOP=$(ps -eo pcpu=,rss=,unit=,comm=,args= --sort=-pcpu 2>/dev/null | head -4 | top_text)
    [ -n "$TOP" ] || TOP=$(ps -eo pcpu,rss,comm --sort=-pcpu --no-headers 2>/dev/null | head -3 | awk '{printf "%s %s%% %dMB | ", $3, $1, $2/1024}')
  fi
  top="$TOP"
  # Update mit Rückfall: gesund? sonst zurück auf .vorher (dj/update_rueckfall.py, nur solange geprüft wird)
  # (während eines Dauertests kann ohnehin nicht geurteilt werden – dann nur jede Minute, statt alle 10 s Python zu starten)
  dt=""; for f in /run/zynsimple-dauertest.laeuft; do [ -e "$f" ] && dt=1; done
  if [ -f "$PROBE" ] && [ -f "$HIER/update_rueckfall.py" ] && { [ -z "$dt" ] || [ $((N % 6)) -eq 2 ]; }; then
    nebenher rueckfall 40 "UPDATE " "$HIER/update_rueckfall.py" pruefen
  fi
  dienste=$(for d in zynthian zynsimple-dj imres-buehne imres-hintergrund tekk-maschine bard-hero zynsimple-stems; do
      systemctl is-active --quiet "$d" 2>/dev/null && printf "%s " "$d"; done)
  aus=$(wc -l < "$AUSSETZER" 2>/dev/null); aus=${aus:-0}
  if [ "$aus" -gt 0 ]; then
    AUS_SUMME=$((AUS_SUMME + aus))
    # wer ist gerade frisch gestartet und rechnet viel? (kurzlebige Helfer sind sonst nie zu fassen)
    frisch=$(ps -eo etimes=,pcpu=,rss=,unit=,comm=,args= --sort=-pcpu 2>/dev/null | awk '$1 <= 15 && $2 >= 15' | cut -c1-400 \
             | awk '{ $1 = ""; print }' | head -3 | top_text)
    echo "$(date '+%F %T') AUSSETZER $aus (seit Start $AUS_SUMME) · $(tail -n 1 "$AUSSETZER" | cut -c1-120)${frisch:+ · frisch gestartet: ${frisch% | }}" >> "$LOG"
    : > "$AUSSETZER"
  fi
  jf=$(grep -c "zynmidirouter" "$JACKFEHLER" 2>/dev/null); jf=${jf:-0}
  if [ "$jf" -ge 2 ] && [ "$(date +%s)" -ge "$JACK_NEU_AB" ]; then
    echo "$(date '+%F %T') JACK nimmt die Oberfläche nicht an (${jf}× „Failed to initialise zynmidirouter“) – JACK und Mischpult neu" >> "$LOG"
    systemd-run --no-block --collect --quiet /bin/sh -c "systemctl restart jack2; sleep 2; systemctl restart zynthian" 2>/dev/null \
      || (systemctl restart jack2; sleep 2; systemctl restart zynthian) &
    JACK_NEU_AB=$(( $(date +%s) + 180 )); : > "$JACKFEHLER"
  elif [ $((N % 6)) -eq 0 ]; then : > "$JACKFEHLER"
  fi
  # DJ-Pult beendet, ohne dass ein Wechsel bestellt war (/run/zynsimple-dj.ziel schreibt das Menü; nach dem Ende
  # merkt zynsimple-dj den bestellten Wechsel noch 60 s in /run/zynsimple-dj.ziel-zuletzt)?
  case " $VORHER " in *" zynsimple-dj "*)
    case " $dienste " in *" zynsimple-dj "*) ;; *)
      geplant || { echo "$(date '+%F %T') WECHSEL ungeplant: DJ-Pult beendet" >> "$LOG"; wechsel_bericht "$VORHER" "$dienste"; } ;;
    esac ;;
  esac
  # Für den Auftritts-Modus: in welchem Programm ist man gerade? (dorthin geht es nach einem Neustart zurück)
  jetzt_prog=""
  case " $dienste " in
    *" zynsimple-dj "*) jetzt_prog=dj ;; *" imres-buehne "*) jetzt_prog=imres ;; *" tekk-maschine "*) jetzt_prog=tekk ;;
    *" bard-hero "*) jetzt_prog=bardhero ;; *" zynthian "*) jetzt_prog=mischpult ;;
  esac
  # Nach dem Einschalten erst merken, wenn das Start-Ziel wirklich läuft (sonst gewinnt das kurz sichtbare Mischpult).
  # Gemerkt wird nur, was 20 s stabil läuft – kurze Zwischenstationen beim Wechseln oder Ausschalten zählen nicht.
  if [ -f /run/zynsimple-startziel ]; then
    if [ "$jetzt_prog" = "$(cat /run/zynsimple-startziel 2>/dev/null)" ] || [ "$N" -gt 18 ]; then rm -f /run/zynsimple-startziel; else jetzt_prog=""; fi
  elif [ "$N" -lt 4 ]; then jetzt_prog=""
  fi
  if [ -n "$jetzt_prog" ] && [ "$jetzt_prog" = "$PROG_KANDIDAT" ]; then PROG_STABIL=$((PROG_STABIL + 1)); else PROG_KANDIDAT="$jetzt_prog"; PROG_STABIL=0; fi
  if [ -n "$jetzt_prog" ] && [ "$jetzt_prog" != "$LETZT_PROG" ] && [ "$PROG_STABIL" -ge 2 ]; then
    echo "$jetzt_prog" > "$DIR/letztes-programm.tmp" 2>/dev/null && mv -f "$DIR/letztes-programm.tmp" "$DIR/letztes-programm" 2>/dev/null; LETZT_PROG="$jetzt_prog"
  fi
  VORHER="$dienste"
  # „Nie ohne Oberfläche“ (dj/rettung.py): läuft keine Oberfläche, hängt ein Update oder liegen alte Merker herum?
  # Python startet nur dann – sonst kostet das hier nichts.
  case " $dienste " in
    *" zynthian "*|*" zynsimple-dj "*|*" imres-buehne "*|*" imres-hintergrund "*|*" tekk-maschine "*|*" bard-hero "*) KEINE_SEIT="" ;;
    *) [ -z "$KEINE_SEIT" ] && KEINE_SEIT=$(date +%s) ;;
  esac
  if [ -f "$HIER/rettung.py" ] && { [ -n "$KEINE_SEIT" ] || [ -e /run/zynsimple-installation ] || [ -e /run/zynsimple-rettung.json ] \
       || { [ $((N % 6)) -eq 4 ] && ls /run/zynsimple-wechsel /run/zynsimple-dauertest.* /run/zynsimple-start-aktion /run/*.ziel >/dev/null 2>&1; }; }; then
    seit="-"; [ -n "$KEINE_SEIT" ] && seit=$(( $(date +%s) - KEINE_SEIT ))
    nebenher rettung 60 "" "$HIER/rettung.py" pruefen "$seit" $dienste
  fi
  # Neue Diagnose-Dateien hochladen (falls eingerichtet) – jede Minute, im Hintergrund
  if [ $((N % 6)) -eq 1 ] && [ -s "$KONF" ] && [ -f "$HIER/diagnose-hochladen.py" ] && [ ! -e "$AUFTRITT" ]; then
    nice -n 15 timeout 300 /usr/bin/python3 "$HIER/diagnose-hochladen.py" >> /tmp/zynsimple-diagnose.log 2>&1 &
  fi
  # LAN (Kabel): gesteckt/gezogen ins Protokoll – liest nur /sys, „ip“ nur beim Wechsel bzw. bis die Adresse da ist.
  # Einmal je Start (nach ~30 s, NetworkManager läuft dann) und wenn ein Kabel 30 s ohne Adresse steckt: dj/lan.py
  # einrichten (Kabel-Profil anlegen, falls keines da ist – ändert sonst nichts). Rückgabe egal, hält nichts auf.
  lk=$(cat "$LAN_SYS/carrier" 2>/dev/null); [ "$lk" = 1 ] || lk=0
  if [ "$lk" != "$LAN_K" ] || { [ "$lk" = 1 ] && [ -z "$LAN_IP" ]; }; then
    lip=""; [ "$lk" = 1 ] && lip=$(ip -4 -o addr show dev "${LAN_SYS##*/}" 2>/dev/null | awk '{sub("/.*", "", $4); print $4; exit}')
    if [ "$lk" != "$LAN_K" ]; then
      { [ -n "$LAN_K" ] || [ "$lk" = 1 ]; } && echo "$(date '+%F %T') LAN: Kabel $([ "$lk" = 1 ] && echo eingesteckt || echo abgezogen)${lip:+, IP $lip}" >> "$LOG"
      LAN_SEIT=$N
    elif [ -n "$lip" ]; then
      echo "$(date '+%F %T') LAN: IP $lip" >> "$LOG"
    elif [ $((N - LAN_SEIT)) -eq 3 ] && [ "$N" -gt 4 ]; then LAN_EINRICHTEN=1
    fi
    LAN_K=$lk; LAN_IP=$lip
  fi
  if { [ "$N" -eq 3 ] || [ -n "$LAN_EINRICHTEN" ]; } && [ -f "$HIER/lan.py" ]; then
    LAN_EINRICHTEN=""
    (timeout 60 nice -n 10 /usr/bin/python3 "$HIER/lan.py" einrichten 2>&1 | while IFS= read -r z; do
      [ -n "$z" ] && echo "$(date '+%F %T') $z" >> "$LOG"; done) &
  fi
  echo "$(date '+%F %T') strom=$thr temp=$temp last=$last frei=${frei}MB karte=${karte:-?}MB swap=${swap}MB$(io_stau) aussetzer=$aus${up} aktiv=[${dienste% }] top: ${top% | }" >> "$LOG"
  if [ "$(wc -l < "$LOG")" -gt 6000 ]; then tail -n 4000 "$LOG" > "$LOG.k" && mv "$LOG.k" "$LOG"; fi
  sleep 10
done
