#!/bin/bash
# ZynSimple – Entfernen. Der Zynthian-Code selbst wurde nie verändert.
DEST="${ZS_DIR:-/zynthian/zynthian-my-data/zynsimple}"

echo "== ZynSimple wird entfernt =="
for PY in /zynthian/venv/bin/python3 python3 python3.11 python3.12 python3.13; do
    command -v "$PY" >/dev/null 2>&1 || [ -x "$PY" ] || continue
    SITE=$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' 2>/dev/null) || continue
    if [ -f "$SITE/zynsimple.pth" ]; then
        rm -f "$SITE/zynsimple.pth" && echo "Entfernt: $SITE/zynsimple.pth"
    fi
    [ -f "$SITE/zyngemeinsam.pth" ] && rm -f "$SITE/zyngemeinsam.pth" && echo "Entfernt: $SITE/zyngemeinsam.pth"
done
# Gemeinsame Bibliothek und MIDI-Verteiler (die anderen Apps nehmen dann wieder ihren eigenen Weg)
if [ -f /etc/systemd/system/zyngemeinsam-midi.service ]; then
    systemctl disable --now zyngemeinsam-midi.service >/dev/null 2>&1
    rm -f /etc/systemd/system/zyngemeinsam-midi.service
    systemctl start --no-block mod-ttymidi.service >/dev/null 2>&1
fi
rm -rf /usr/local/lib/zyngemeinsam

# Stem-Dienst entfernen (das Werkzeug unter /opt/zynsimple-stems und Mixxx 2.6 unter /opt/mixxx-2.6 bleiben;
# mit „rm -rf /opt/zynsimple-stems /opt/mixxx-2.6“ lassen sie sich von Hand löschen)
if [ -f /etc/systemd/system/zynsimple-analyse.service ]; then
    systemctl disable --now zynsimple-analyse 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-analyse.service
fi
if [ -f /etc/systemd/system/zynsimple-stems.service ]; then
    systemctl disable --now zynsimple-stems 2>/dev/null
    systemctl disable --now zynsimple-wlan-speicher.path zynsimple-wlan-zurueck.service 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-wlan-speicher.path /etc/systemd/system/zynsimple-wlan-speicher.service /etc/systemd/system/zynsimple-wlan-zurueck.service
    rm -f /etc/systemd/system/zynsimple-stems.service
fi

# DJ-Pult entfernen (Mixxx selbst bleibt installiert: sudo apt remove mixxx)
if [ -f /etc/systemd/system/zynsimple-dj.service ]; then
    systemctl stop zynsimple-dj 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-dj.service /usr/local/bin/zynsimple-dj /usr/local/bin/zynsimple-notfall /etc/samba/zynsimple-dj.conf
    rm -rf /usr/share/mixxx/skins/ZynSimple-Glut
    sed -i '/zynsimple-dj.conf/d' /etc/samba/smb.conf 2>/dev/null
    systemctl daemon-reload 2>/dev/null
    echo "DJ-Pult entfernt"
fi

# Alte, in ZynSimple eingebaute Bard-Hero-Fassung entfernen (die eigene App hat ihr eigenes uninstall.sh)
if [ -f /etc/systemd/system/zynsimple-spiel.service ]; then
    systemctl stop zynsimple-spiel 2>/dev/null
    rm -f /etc/systemd/system/zynsimple-spiel.service
    systemctl daemon-reload 2>/dev/null
    echo "alter Bard-Hero-Dienst entfernt"
fi

# Übrige Dienste und die Ergänzung an zynthian.service (schneller Stopp, Warten auf den Ton-Server) entfernen –
# danach gilt wieder Zynthians eigenes Stopp-Skript
for D in wache zentrale leistung knopf usbspeicher selbstheilung bluetooth din; do
    systemctl disable --now "zynsimple-$D.service" >/dev/null 2>&1
    rm -f "/etc/systemd/system/zynsimple-$D.service"
done
rm -f /etc/systemd/system/zynthian.service.d/zynsimple.conf /etc/NetworkManager/conf.d/zynsimple-wlan.conf \
      /etc/modprobe.d/zynsimple-virmidi.conf /etc/systemd/system.conf.d/zynsimple-wachhund.conf \
      /etc/systemd/logind.conf.d/zynsimple-bild.conf
rmdir /etc/systemd/system/zynthian.service.d 2>/dev/null
systemctl daemon-reload 2>/dev/null

# Startbild des Zynthian zurück (Gans → Original)
for B in /zynthian/config/img/fb_zynthian_boot.jpg /zynthian/config/img/fb_zynthian_error.jpg; do
    [ -f "$B.zynthian" ] && mv -f "$B.zynthian" "$B"
done
# Lade-Animation zurück (nur wenn sie umgestellt war)
if [ -d /usr/share/plymouth/themes/zynloganim.zynthian ]; then
    bash "$(dirname "$0")/zynsimple/plymouth-gans.sh" aus || true
fi

if [ "$1" == "--alles" ]; then
    rm -rf "$DEST" && echo "Ordner $DEST gelöscht"
else
    echo "Der Ordner $DEST bleibt (mit '--alles' wird auch er gelöscht)."
fi

if command -v systemctl >/dev/null && systemctl list-units --type=service 2>/dev/null | grep -q zynthian.service; then
    systemctl restart zynthian
fi
echo "Fertig."
