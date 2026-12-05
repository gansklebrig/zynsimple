#!/usr/bin/env python3
"""ZynSimple – Bluetooth: liegt seit Version 10.8 in der gemeinsamen Bibliothek (zyngemeinsam.bluetooth), damit alle
Apps dieselbe Fassung benutzen. Diese Datei leitet nur weiter – Aufrufe wie früher bleiben gültig:

  python3 dj/bluetooth.py stand | suchen | verbinden MAC | trennen | vergessen MAC | an | aus | einrichten | dienst
  import bluetooth as bt     (bt ist dann genau das Modul zyngemeinsam.bluetooth – auch zum Umstellen in Tests)

Gesucht wird zuerst das installierte Paket, sonst der Ordner gemeinsam/ neben dj/ (Repo und Gerät).
"""
import os
import sys

_HIER = os.path.dirname(os.path.abspath(__file__))
_GEMEINSAM = os.path.join(os.path.dirname(_HIER), "gemeinsam")
if os.path.isdir(os.path.join(_GEMEINSAM, "zyngemeinsam")) and _GEMEINSAM not in sys.path:
    sys.path.insert(0, _GEMEINSAM)

from zyngemeinsam import bluetooth as _bt  # noqa: E402

if __name__ == "__main__":
    _bt.main(sys.argv[1:])
else:
    sys.modules[__name__] = _bt
