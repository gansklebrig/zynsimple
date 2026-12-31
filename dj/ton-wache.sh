#!/bin/bash
# ZynSimple – Ton-Wache: läuft die Soundkarte wirklich? (von zynsimple-wache.sh gestartet, sieht alle 3 s nach)
#
# Selten kommt der Ton-Server (JACK) nach einem Aussetzer nicht mehr in Gang: Er setzt die Karte zurück, sie bleibt sofort wieder
# stehen, rund zehnmal je Sekunde, ohne Ende. Kein Ton, jackd „läuft“ trotzdem, und neue Programme werden nicht angenommen.
# Belegt am 13.12.2026, 25.12.2026 (Mischpult, 1681 Aussetzer am Stück) und 25.12.2026, 19:21 (Barden Beats eine Minute ohne
# sauberen Ton, danach die Tekk-Maschine 16 s stumm). Geholfen hat nur ein Neustart des Ton-Servers – den macht jetzt diese Wache.
#
# Was wirklich dahintersteckt (Dauertest 26.–29.12.2026, 23 Mal): nicht die Karte. Der Ton-Server wartet in jedem Takt bis zu 53 ms
# (10 × 2 Takte) auf jedes angemeldete Programm; hängt eines, läuft der Puffer der Karte (5 ms) jedes Mal leer. Schuld war der
# MIDI-Mithörer des Mischpults in Python – seit 11.87 in C (zynsimple/klang/tonhelfer.c). Diese Wache bleibt als Netz und schreibt
# jetzt dazu, wer hängt.
#
# Woran man es sicher erkennt: hw_ptr in /proc/asound/…/status zählt die gespielten Werte seit dem letzten Zurücksetzen. Läuft die
# Karte, wächst er um 48000 je Sekunde. Ein einzelner Aussetzer setzt ihn einmal zurück. Kommt er 5 s lang bei KEINEM von zehn
# Blicken über 12000 (¼ s), war in der ganzen Zeit kein Ton da – erst dann wird eingegriffen, nie bei einzelnen Aussetzern.
# Nur, wenn jackd die Karte hält (im DJ-Pult spielt Mixxx ohne JACK).
ASOUND="${ZS_ASOUND:-/proc/asound}"
PROC="${ZS_PROC:-/proc}"
LOG="${ZS_WACHE_LOG:-/zynthian/zynthian-my-data/zynsimple/wache.log}"
GRENZE=12000
BLICKE="${ZS_TON_BLICKE:-10}"
PAUSE="${ZS_TON_PAUSE:-0.5}"
RUHE="${ZS_TON_RUHE:-20}"          # so lange nach einem Eingriff nicht noch einmal (s). Vorher 60: stand er gleich wieder, blieb es so lange still
HOECHSTENS=8                       # je Stunde – hilft es nicht, liegt es nicht am Ton-Server
AUS_S="${ZS_TON_AUS_S:-600}"       # dann so lange Pause (s; vorher eine Stunde – so lange war das Gerät im schlimmsten Fall stumm)
SHM="${ZS_SHM:-/dev/shm}"
STAPEL="${ZS_TON_STAPEL:-/zynthian/zynthian-my-data/zynsimple/ton-stapel.log}"
SEIT="${ZS_TON_SEIT:-15}"          # so alt muss jackd sein (s): beim Start ruckelt es immer kurz

notiz() { echo "$(date '+%F %T') $*" >> "$LOG" 2>/dev/null; }

steht() {   # 0 = jackd hält eine Wiedergabe, und sie läuft gerade nicht richtig
  local d zeile zustand zeiger pid name
  for d in "$ASOUND"/card*/pcm*p/sub0/status; do
    [ -r "$d" ] || continue
    zustand=""; zeiger=0; pid=""
    while IFS= read -r zeile; do
      case "$zeile" in
        state:*) zustand="${zeile##* }" ;;
        owner_pid*) pid="${zeile##* }" ;;
        hw_ptr*) zeiger="${zeile##* }" ;;
      esac
    done < "$d" 2>/dev/null
    [ -n "$pid" ] || continue
    name=""; read -r name < "$PROC/$pid/comm" 2>/dev/null
    [ "$name" = jackd ] || continue
    JACK_PID="$pid"
    [ "$zustand" = RUNNING ] && [ "$zeiger" -ge "$GRENZE" ] 2>/dev/null && return 1
    return 0
  done
  return 1
}

alt_genug() {   # läuft jackd schon länger als $SEIT Sekunden?
  local s; s=$(ps -o etimes= -p "$1" 2>/dev/null | tr -d ' ')
  [ -n "${ZS_TON_ALTER:-$s}" ] && [ "${ZS_TON_ALTER:-$s}" -ge "$SEIT" ]
}

wirklich() {   # zehn Blicke in 5 s, und bei keinem läuft sie
  local i erst="$JACK_PID"
  for ((i = 0; i < BLICKE; i++)); do
    steht || return 1
    [ "$JACK_PID" = "$erst" ] || return 1        # jemand anders hat ihn gerade neu gestartet
    sleep "$PAUSE"
  done
  return 0
}

laeuft() { systemctl is-active -q "$1" 2>/dev/null; }

karte_laeuft() {   # höchstens 4 s warten, bis jackd die Karte wirklich spielen lässt
  local i
  for ((i = 0; i < 20; i++)); do
    JACK_PID=""
    steht || { [ -n "$JACK_PID" ] && return 0; }
    sleep "${ZS_TON_WARTEN:-0.2}"
  done
  return 1
}

wechsel() {   # „pid tid Zahl“ der freiwilligen Fadenwechsel aller Fäden, die bei JACK mitspielen
  local m p s z
  for m in "$PROC"/[0-9]*/maps; do
    grep -qs libjack "$m" || continue
    p="${m%/maps}"
    for s in "$p"/task/[0-9]*/status; do
      z=""; while read -r a b; do [ "$a" = voluntary_ctxt_switches: ] && z="$b"; done 2>/dev/null < "$s"
      [ -n "$z" ] && echo "${p##*/} $(basename "${s%/status}") $z"
    done
  done
}

anschluss_haengt() {   # Welcher Anschluss ist geweckt und antwortet nicht? Der Ton-Server führt je Anschluss einen Merker (jack_sem.…_default_NAME,
  # 12 Bytes, die ersten vier: 1 = geweckt, noch nicht losgelaufen). Steht er bei jedem Blick auf 1, hängt genau dieser – auch innerhalb
  # des Mischpults, das ein Dutzend Anschlüsse hat. 11.87 sah nur ganze Programme an und nannte einen Unbeteiligten.
  local f dateien=() i
  for f in "$SHM"/jack_sem.*default_*; do
    [ -f "$f" ] && [ "$(stat -c %s "$f" 2>/dev/null)" = 12 ] || continue
    case "$f" in *_default_system|*_default_freewheel) continue ;; esac
    dateien+=("$f")
  done
  [ ${#dateien[@]} -gt 0 ] || return 0
  for i in 1 2 3 4 5 6 7 8 9 10; do
    od -An -v -tu4 -w12 "${dateien[@]}" 2>/dev/null; echo "--"; sleep "${ZS_TON_ANSCHLUSS:-0.03}"
  done | awk -v namen="$(printf '%s\n' "${dateien[@]}" | sed 's/.*default_//')" '
    BEGIN { k = split(namen, n, "\n") }  $1 == "--" { r++; i = 0; next }  { i++; if ($1 != 0) z[i]++ }
    END { for (i = 1; i <= k; i++) if (z[i] == r) printf "%s%s", (c++ ? ", " : ""), n[i] }'
}

stapel_sichern() {   # wo die Fäden des Mischpults gerade stehen (auch in den C-Bibliotheken) – höchstens dreimal am Tag
  local pid heute; heute=$(date '+%F')
  command -v gdb >/dev/null 2>&1 || return 0
  [ "$(grep -c "^=== TON steht $heute" "$STAPEL" 2>/dev/null || true)" -lt 3 ] 2>/dev/null || [ ! -e "$STAPEL" ] || return 0
  pid=$(pgrep -f 'zynthian_main\.py' | head -1); [ -n "$pid" ] || return 0
  [ "$(stat -c %s "$STAPEL" 2>/dev/null || echo 0)" -gt 400000 ] && tail -c 150000 "$STAPEL" > "$STAPEL.neu" && mv "$STAPEL.neu" "$STAPEL"
  { echo "=== TON steht $(date '+%F %T') · Anschluss: ${1:-?} ==="
    timeout -k 1 8 gdb -batch -nx -p "$pid" -ex "set pagination off" -ex "thread apply all bt 8" 2>/dev/null </dev/null \
      | grep -E '^(Thread|#)' | cut -c1-170 | head -400; } >> "$STAPEL" 2>/dev/null
}

wer_haengt() {   # Programme, bei denen sich kein Echtzeit-Faden mehr rührt (die anderen weckt der Ton-Server auch jetzt noch)
  local a
  a=$(wechsel); sleep "${ZS_TON_WER:-0.6}"
  { echo "$a"; echo "--"; wechsel; } | awk -v proc="$PROC" -v jackd="$JACK_PID" '
    BEGIN { f = proc "/" jackd "/stat"; if ((getline z < f) > 0) { sub(/^.*\) /, "", z); split(z, t, " "); seit = t[20] + 0 } close(f) }
    $1 == "--" { n = 1; next }  !n { v[$1 " " $2] = $3; next }
    ($1 " " $2) in v {
      f = proc "/" $1 "/task/" $2 "/stat"; if ((getline z < f) <= 0) next; close(f)
      sub(/^.*\) /, "", z); split(z, t, " "); if (t[39] != 1 && t[39] != 2) next      # nur Echtzeit (FIFO/RR)
      if (seit && t[20] + 0 < seit) next            # lief schon vor diesem Ton-Server: kann bei ihm nicht angemeldet sein
      da[$1] = 1; if ($3 > v[$1 " " $2]) rege[$1] = 1 }
    END { for (p in da) if (!(p in rege)) { f = proc "/" p "/comm"; c = "?"; getline c < f; close(f); printf "%s%s(%s)", (k++ ? ", " : ""), c, p } }'
}

ton_server_neu() {   # bis die Karte wirklich läuft, höchstens dreimal: am 26. und 29.12.2026 stand sie nach dem Neustart gleich
  local n            # wieder, das Mischpult bekam keinen Ton-Server und kam nicht hoch
  for n in 1 2 3; do
    ton_server_neustart
    karte_laeuft && return 0
    notiz "TON steht nach dem Neustart des Ton-Servers noch immer (${n}. Versuch)"
  done
  return 1
}

ton_server_neustart() {
  timeout 6 systemctl restart jack2.service 2>/dev/null && return 0
  systemctl kill -s KILL jack2.service 2>/dev/null
  timeout 10 systemctl restart jack2.service 2>/dev/null
}

heilen() {
  local wer an; an=$(anschluss_haengt); wer=$(wer_haengt)
  notiz "TON steht – geweckt, antwortet nicht: ${an:-kein Anschluss zu erkennen} · Programme ohne Regung: ${wer:-keins}"
  laeuft zynthian.service && stapel_sichern "$an"
  if laeuft zynthian.service; then               # Mischpult: erst sauber beenden (sichert den Stand), dann Ton-Server, dann wieder an
    notiz "TON steht (Ton-Server wartet, Soundkarte läuft leer) – Ton-Server und Mischpult neu"
    timeout 20 systemctl stop zynthian.service 2>/dev/null
    ton_server_neu
    systemctl start --no-block zynthian.service 2>/dev/null
  elif laeuft imres-buehne.service; then         # Barden Beats: der Browser holt sich den Ton nur beim Start; kiosk.sh startet ihn neu
    notiz "TON steht (Ton-Server wartet, Soundkarte läuft leer) – Ton-Server und Bühnen-Browser neu"
    ton_server_neu
    pkill -f "user-data-dir=[^ ]*imres/profil" 2>/dev/null
  else                                           # Tekk-Maschine startet ihre Ton-Maschine von selbst neu und spielt weiter
    notiz "TON steht (Ton-Server wartet, Soundkarte läuft leer) – Ton-Server neu"
    ton_server_neu
  fi
}

einmal() {   # 0 = eingegriffen
  JACK_PID=""
  steht || return 1
  alt_genug "$JACK_PID" || return 1
  wirklich || return 1
  heilen
  return 0
}

schleife() {
  local n=0 ab=0 jetzt
  while true; do
    if einmal; then
      jetzt=$(date +%s)
      [ $((jetzt - ab)) -gt 3600 ] && { n=0; ab=$jetzt; }
      n=$((n + 1))
      if [ "$n" -ge "$HOECHSTENS" ]; then
        notiz "TON steht immer wieder (${n}× in einer Stunde) – die Ton-Wache wartet jetzt $((AUS_S / 60)) min (Soundkarte prüfen)"
        sleep "$AUS_S"; n=0
      fi
      sleep "$RUHE"
    fi
    sleep 3
  done
}

case "${1:-schleife}" in
  einmal) einmal ;;
  *) schleife ;;
esac
