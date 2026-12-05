#!/bin/bash
# zyngemeinsam – Rückfall für den MIDI-Verteiler (wird von der ZynSimple-Wache alle 10 s eingebunden: verteiler_pruefen)
#
# Ist der Verteiler eingeschaltet (midi.json: "midi_verteiler": true), läuft aber 20 s lang nicht (abgestürzt und von
# systemd aufgegeben, fehlt, startet nicht), startet die Wache den alten Weg: mod-ttymidi + zynsimple-din (das gibt die
# Buchse wie früher an die App vorne). Merker: /run/zyngemeinsam-midi.rueckfall (gilt bis zum Umschalten oder Neustart).
# Kostet nichts, solange der Verteiler aus ist (nur ein grep).
ZG_MIDI_JSON="${ZG_MIDI_JSON:-/zynthian/zynthian-my-data/zyngemeinsam/midi.json}"
ZG_MIDI_RUECKFALL="${ZG_MIDI_RUECKFALL:-/run/zyngemeinsam-midi.rueckfall}"
ZG_SC="${ZS_SYSTEMCTL:-systemctl}"
ZG_WEG_SEIT=""
ZG_MELDUNG=""

verteiler_pruefen() {
  [ -f "$ZG_MIDI_JSON" ] && grep -Eq '"midi_verteiler"[[:space:]]*:[[:space:]]*true' "$ZG_MIDI_JSON" || { ZG_WEG_SEIT=""; return 0; }
  [ -e "$ZG_MIDI_RUECKFALL" ] && return 0
  if $ZG_SC is-active -q zyngemeinsam-midi.service 2>/dev/null; then ZG_WEG_SEIT=""; return 0; fi
  local jetzt; jetzt=$(date +%s)
  [ -z "$ZG_WEG_SEIT" ] && { ZG_WEG_SEIT=$jetzt; return 0; }
  [ $((jetzt - ZG_WEG_SEIT)) -lt "${ZG_RUECKFALL_NACH:-20}" ] && return 0
  echo "$(date '+%F %T') Verteiler läuft seit $((jetzt - ZG_WEG_SEIT)) s nicht" > "$ZG_MIDI_RUECKFALL" 2>/dev/null
  $ZG_SC start --no-block mod-ttymidi.service zynsimple-din.service >/dev/null 2>&1
  ZG_MELDUNG="MIDI-VERTEILER ausgefallen – Rückfall auf den alten Weg (ttymidi + DIN-Thru)"
}

# einzeln aufrufbar (Tests):  bash verteiler-wache.sh einmal
if [ "${1:-}" = "einmal" ]; then verteiler_pruefen; ZG_WEG_SEIT=$(( $(date +%s) - 999 )); verteiler_pruefen; echo "$ZG_MELDUNG"; fi
