# -*- coding: utf-8 -*-
"""Attrappe für die Aufrufe von dj/bluetooth.py aus dem Bluetooth-Verwalter (dj/bluetooth_verwalter.py):
ersetzt befehl_ausfuehren(args, zeit) – kein bluetoothctl, kein apt, kein eigener Prozess.
Mit `langsam` (Sekunden) dauert jeder Befehl so lange – damit lässt sich prüfen, dass die Oberfläche nie wartet."""
import threading
import time


class BtAttrappe:
    def __init__(self, eingerichtet=True, langsam=0.0):
        self.eingerichtet = eingerichtet
        self.langsam = langsam
        self.an = False
        self.ziel = ""
        self.name = ""
        self.gefunden = False
        self.aufrufe = []
        self._sperre = threading.Lock()
        self.geraete = {
            "AA:BB:CC:00:00:01": {"name": "Anlage Wohnzimmer", "gekoppelt": True, "verbunden": False, "audio": True},
            "AA:BB:CC:00:00:03": {"name": "Tastatur", "gekoppelt": False, "verbunden": False, "audio": False},
        }
        self.neu = {
            "AA:BB:CC:00:00:02": {"name": "Boombox", "gekoppelt": False, "verbunden": False, "audio": True},
            "AA:BB:CC:00:00:04": {"name": "Kopfhörer", "gekoppelt": False, "verbunden": False, "audio": True},
            "AA:BB:CC:00:00:05": {"name": "Proberaum-Box", "gekoppelt": False, "verbunden": False, "audio": True},
            "AA:BB:CC:00:00:06": {"name": "Auto", "gekoppelt": False, "verbunden": False, "audio": True},
        }

    def stand(self):
        g = [dict(d, mac=m) for m, d in self.geraete.items()]
        g.sort(key=lambda d: (not d["verbunden"], not d["audio"], not d["gekoppelt"], d["name"].lower()))
        z = self.geraete.get(self.ziel, {})
        return {"da": True, "eingerichtet": self.eingerichtet, "an": self.an, "ziel": self.ziel, "name": self.name,
                "verbunden": bool(z.get("verbunden")), "bruecke": bool(self.an and z.get("verbunden") and self.eingerichtet),
                "geraete": g}

    def __call__(self, args, zeit):
        args = [str(a) for a in args]
        self.aufrufe.append(args)
        if self.langsam:
            time.sleep(self.langsam)
        with self._sperre:
            was = args[0]
            if was == "stand":
                return self.stand()
            if was == "suchen":
                self.geraete.update(self.neu)
                self.gefunden = True
                return self.stand()
            if was == "verbinden":
                g = self.geraete.get(args[1])
                if not g or not g["audio"]:
                    return {"fehler": "Koppeln ging nicht – ist das Gerät im Kopplungs-Modus (meist Bluetooth-Taste lange drücken)?"}
                for d in self.geraete.values():
                    d["verbunden"] = False
                g.update(gekoppelt=True, verbunden=True)
                self.an, self.ziel, self.name = True, args[1], g["name"]
                return {"ok": True, "text": f"✓ Verbunden mit „{g['name']}“ – die Musik kommt in ein paar Sekunden auch dort"}
            if was == "trennen":
                if self.ziel in self.geraete:
                    self.geraete[self.ziel]["verbunden"] = False
                self.an = False
                return {"ok": True, "text": "✓ Bluetooth getrennt – Musik nur noch über den Kabelausgang"}
            if was == "vergessen":
                self.geraete.pop(args[1], None)
                if self.ziel == args[1]:
                    self.an, self.ziel, self.name = False, "", ""
                return {"ok": True, "text": "✓ Gerät vergessen"}
            if was in ("an", "aus"):
                if was == "an" and not self.ziel:
                    return {"fehler": "Erst ein Gerät suchen und antippen"}
                self.an = was == "an"
                return {"ok": True, "text": "✓ Musik auch über Bluetooth" if self.an else "✓ Musik nur noch über den Kabelausgang"}
            if was == "einrichten":
                self.eingerichtet = True
                return {"ok": True, "text": "✓ Bluetooth-Ton eingerichtet (bluez-alsa-utils, zita-ajbridge)"}
            return {"fehler": "Unbekannter Befehl"}
