#!/bin/bash
# ZynSimple: Reste früherer Versionen vom Gerät räumen. Läuft bei jeder Installation/jedem Update,
# löscht nur Dinge, die ZynSimple selbst einmal angelegt hat und die heute nichts mehr benutzt.
# Aufruf: altlasten.sh [ZynSimple-Ordner]      (ZS_WURZEL=/pfad stellt für Tests alles unter einen Ordner)
W="${ZS_WURZEL:-}"
DEST="${1:-$W/zynthian/zynthian-my-data/zynsimple}"
DJ="$W/zynthian/zynthian-my-data/dj"
weg() { [ -e "$1" ] || [ -L "$1" ] || return 0; rm -rf "$1" && echo "Altlast entfernt: ${1#"$W"}"; }

# 1) Bard Hero steckte bis 6.19 in ZynSimple (Dienst „zynsimple-spiel“). Seit es eine eigene App ist, startete der
#    alte Dienst nie mehr – stand aber noch in systemd und in den Konflikt-Listen.
if [ ! -d "$DEST/spiel" ] && [ -f "$W/etc/systemd/system/zynsimple-spiel.service" ]; then
  [ -z "$W" ] && systemctl disable --now zynsimple-spiel.service >/dev/null 2>&1
  weg "$W/etc/systemd/system/zynsimple-spiel.service"
  NEU_LADEN=1
fi

# 1b) „Bühne im Hintergrund neben dem Mischpult“ (Barden Beats): gibt es nicht mehr – Bühne und Mischpult spielen nie zusammen
if [ -f "$W/etc/systemd/system/imres-hintergrund.service" ]; then
  [ -z "$W" ] && systemctl disable --now imres-hintergrund.service >/dev/null 2>&1
  weg "$W/etc/systemd/system/imres-hintergrund.service"
  NEU_LADEN=1
fi

# 2) „DJ + Instrumente“ (Hybrid, bis 6.10): eigene Controller-Belegungen und Protokolle für Mixxx im Mischpult
for f in "$DJ"/.mixxx/controllers/*ZynSimple-Hybrid* "$DJ"/.mixxx/controllers/*-Hybrid.midi.xml; do weg "$f"; done
weg "$DJ/.mixxx/.soundconfig.hybrid"
weg "$DJ/.asoundrc.hybrid"

# 2b) DJ-Pult: alte Merkdatei „eigene Ansicht kaputt“ – sie schaltete bis zum nächsten Update dauerhaft auf die
#     Standard-Ansicht LateNight um (seit 6.59 gilt der Ersatz nur noch für die laufende Sitzung)
weg "$DJ/.skin-kaputt"

# 2c) Die Rückhol-Knöpfe (♪ über dem Mischpult, ♫ von Barden Beats) gibt es seit 6.72 nicht mehr: Dienste stoppen
#     und entfernen (sie fragten alle paar Sekunden nach, ob sie sich zeigen sollen – unnötige Arbeit)
for K in zynsimple-knopf imres-knopf; do
  if [ -f "$W/etc/systemd/system/$K.service" ] || [ -e "$W/etc/systemd/system/zynthian.service.wants/$K.service" ]; then
    [ -z "$W" ] && systemctl disable --now "$K.service" >/dev/null 2>&1
    weg "$W/etc/systemd/system/$K.service"
    weg "$W/etc/systemd/system/zynthian.service.wants/$K.service"
    weg "$W/etc/systemd/system/multi-user.target.wants/$K.service"
    NEU_LADEN=1
  fi
done
weg "$W/run/zynsimple-vorne"

# 3) abgebrochene Updates: halb kopierte Sicherung der vorigen Version, liegengebliebene Entpack-Ordner
weg "$DEST/.vorher.neu"
for d in "$W"/tmp/zs "$W"/tmp/zynsimple-update-* "$W"/tmp/zs-update-*; do
  [ -d "$d" ] && [ -n "$(find "$d" -maxdepth 0 -mmin +60 2>/dev/null)" ] && weg "$d"
done

# 4) Startdateien (.pth) früherer Installationen an anderer Stelle zeigen auf denselben Ordner – doppelt laden
#    kostet bei JEDEM Python-Start Zeit. Übrig bleibt nur die im Python der Zynthian-Oberfläche (install.sh).
#    (install.sh räumt die bekannten Orte; hier die übrigen site-packages/dist-packages)
if [ -n "$ZS_PTH" ]; then
  for f in "$W"/usr/lib/python3*/site-packages/zynsimple.pth "$W"/usr/local/lib/python3*/site-packages/zynsimple.pth \
           "$W"/root/.local/lib/python3*/site-packages/zynsimple.pth; do
    [ -f "$f" ] && [ "$f" != "$ZS_PTH" ] && weg "$f"
  done
fi

[ -n "$NEU_LADEN" ] && [ -z "$W" ] && systemctl daemon-reload
exit 0
