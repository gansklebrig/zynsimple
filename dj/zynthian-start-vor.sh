#!/bin/bash
# ZynSimple: läuft VOR dem Start der Zynthian-Oberfläche (Drop-in, ExecStartPre).
#
# Nach dem DJ-Pult ist der Ton-Server JACK aus. Startet die Oberfläche, bevor JACK wieder Anmeldungen annimmt,
# bricht sie ab („Cannot activate client“, Fehler 1) – und Zynthians Startskript LÖSCHT daraufhin den letzten
# Stand (alle Spuren weg), zeigt 10 s ein Fehlerbild und versucht es erst dann wieder.
# Darum: JACK anstoßen und warten, bis er wirklich bereit ist (höchstens 12 s).
[ -f /zynthian/config/zynthian_envars.sh ] && source /zynthian/config/zynthian_envars.sh 2>/dev/null
command -v jack_lsp >/dev/null 2>&1 || exit 0          # nicht prüfbar → nicht aufhalten
[ -d /run/systemd/system ] && ! systemctl is-active -q jack2.service \
  && systemctl start --no-block jack2.service 2>/dev/null
for i in $(seq 1 "${ZS_JACK_VERSUCHE:-48}"); do
  JACK_NO_START_SERVER=1 timeout 2 jack_lsp >/dev/null 2>&1 && exit 0
  sleep 0.25
done
echo "ZynSimple: JACK meldet sich nicht – die Oberfläche startet trotzdem"
exit 0
