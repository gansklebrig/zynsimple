#!/bin/bash
# ZynSimple – wem gehört die DIN-MIDI-Buchse (/dev/ttyAMA0)?
#
# Auf dem Zynthian liest der Dienst mod-ttymidi die Buchse immer mit (für die Zynthian-Oberfläche/das Mischpult).
# Tekk-Maschine, Barden Beats und das DJ-Pult öffnen die Buchse selbst – liest ttymidi gleichzeitig, teilen sich zwei
# Leser die Bytes zufällig: Noten der Handpan kommen zerstückelt an, MIDI-Thru zum Streichfett klappt nicht (05.12.).
# Darum: Ist eines dieser Programme vorne, hält ZynSimple ttymidi an; ist das Mischpult (oder nichts davon) vorne,
# läuft ttymidi wieder. Abschalten: Einstellung „din_uebernahme“: false in zynsimple.json.
ZS_JSON="${ZS_JSON:-/zynthian/zynthian-my-data/zynsimple/zynsimple.json}"
TTY_DIENST="${ZS_TTY_DIENST:-mod-ttymidi}"
APPS="${ZS_DIN_APPS:-tekk-maschine imres-buehne zynsimple-dj}"
SYSCTL="${ZS_SYSTEMCTL:-systemctl}"
TAKT="${ZS_DIN_TAKT:-2}"

uebernahme_an() {
  [ -f "$ZS_JSON" ] || return 0
  ! grep -Eq '"din_uebernahme"[[:space:]]*:[[:space:]]*false' "$ZS_JSON"
}

# Soll ttymidi laufen? → "an" oder "aus"
soll() {
  if ! uebernahme_an; then echo an; return; fi
  if $SYSCTL is-active -q zynthian 2>/dev/null; then echo an; return; fi
  # shellcheck disable=SC2086
  if $SYSCTL is-active -q $APPS 2>/dev/null; then echo aus; else echo an; fi
}

schritt() {
  local s ist
  s=$(soll)
  if $SYSCTL is-active -q "$TTY_DIENST" 2>/dev/null; then ist=an; else ist=aus; fi
  [ "$s" = "$ist" ] && return 0
  if [ "$s" = aus ]; then
    $SYSCTL stop "$TTY_DIENST" >/dev/null 2>&1 && echo "$(date '+%F %T') ttymidi angehalten – die DIN-Buchse gehört jetzt dem Programm vorne"
  else
    $SYSCTL start --no-block "$TTY_DIENST" >/dev/null 2>&1 && echo "$(date '+%F %T') ttymidi läuft wieder (Mischpult)"
  fi
}

[ "${1:-}" = "einmal" ] && { schritt; exit 0; }
while true; do
  schritt
  sleep "$TAKT"
done
