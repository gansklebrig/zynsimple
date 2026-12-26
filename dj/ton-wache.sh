#!/bin/bash
# ZynSimple – Ton-Wache: läuft die Soundkarte wirklich? (von zynsimple-wache.sh gestartet, sieht alle 3 s nach)
#
# Selten kommt der Ton-Server (JACK) nach einem Aussetzer nicht mehr in Gang: Er setzt die Karte zurück, sie bleibt sofort wieder
# stehen, rund zehnmal je Sekunde, ohne Ende. Kein Ton, jackd „läuft“ trotzdem, und neue Programme werden nicht angenommen.
# Belegt am 13.12.2026, 25.12.2026 (Mischpult, 1681 Aussetzer am Stück) und 25.12.2026, 19:21 (Barden Beats eine Minute ohne
# sauberen Ton, danach die Tekk-Maschine 16 s stumm). Geholfen hat nur ein Neustart des Ton-Servers – den macht jetzt diese Wache.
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
RUHE="${ZS_TON_RUHE:-60}"          # so lange nach einem Eingriff nicht noch einmal (s)
HOECHSTENS=4                       # je Stunde – hilft es nicht, liegt es nicht am Ton-Server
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

ton_server_neu() {
  timeout 6 systemctl restart jack2.service 2>/dev/null && return 0
  systemctl kill -s KILL jack2.service 2>/dev/null
  timeout 10 systemctl restart jack2.service 2>/dev/null
}

heilen() {
  if laeuft zynthian.service; then               # Mischpult: erst sauber beenden (sichert den Stand), dann Ton-Server, dann wieder an
    notiz "TON steht (Soundkarte kommt nach einem Aussetzer nicht mehr in Gang) – Ton-Server und Mischpult neu"
    timeout 20 systemctl stop zynthian.service 2>/dev/null
    ton_server_neu
    systemctl start --no-block zynthian.service 2>/dev/null
  elif laeuft imres-buehne.service; then         # Barden Beats: der Browser holt sich den Ton nur beim Start; kiosk.sh startet ihn neu
    notiz "TON steht (Soundkarte kommt nach einem Aussetzer nicht mehr in Gang) – Ton-Server und Bühnen-Browser neu"
    ton_server_neu
    pkill -f "user-data-dir=[^ ]*imres/profil" 2>/dev/null
  else                                           # Tekk-Maschine startet ihre Ton-Maschine von selbst neu und spielt weiter
    notiz "TON steht (Soundkarte kommt nach einem Aussetzer nicht mehr in Gang) – Ton-Server neu"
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
        notiz "TON steht immer wieder (${n}× in einer Stunde) – die Ton-Wache greift eine Stunde nicht mehr ein (Soundkarte prüfen)"
        sleep 3600; n=0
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
