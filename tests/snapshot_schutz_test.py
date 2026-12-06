# -*- coding: utf-8 -*-
"""Snapshot-Schutz: guter Stand wird aufgehoben, kaputter last_state.zss → Fehler-Log + guter Stand nachgeladen."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from zynsimple import snapshot_schutz as S  # noqa: E402


class FakeSM:
    """Verhält sich wie zynthian_state_manager.load_snapshot: Fehler im try → set_busy_error, Rückgabe None."""
    def __init__(self, ordner):
        self.last_state_snapshot_fpath = os.path.join(ordner, "last_state.zss")
        self.busy_details = ""
        self.geladen = []
        self.fehler = []

    def set_busy_error(self, message, details=None):
        self.fehler.append(message)

    def load_snapshot(self, fpath, load_chains=True, load_sequences=True, merge=False):
        with open(fpath) as f:
            d = json.load(f)
        state = d
        try:
            self.busy_details = "adding MI to chain 1"
            if d.get("kaputt"):
                raise KeyError("mixer_chan")
            self.geladen.append(d["name"])
        except Exception as e:
            state = None
            self.set_busy_error("ERROR: Invalid snapshot", e)
        return state

    def load_last_state_snapshot(self):
        return self.load_snapshot(self.last_state_snapshot_fpath)


def schreiben(p, d):
    with open(p, "w") as f:
        json.dump(d, f)


def main():
    with tempfile.TemporaryDirectory() as snap, tempfile.TemporaryDirectory() as daten:
        sm = FakeSM(snap)
        S.einhaengen(sm, daten)
        S.einhaengen(sm, daten)                             # zweimal schadet nicht
        last = sm.last_state_snapshot_fpath
        gut = os.path.join(daten, S.GUT_NAME)

        # 1) sauberer Start → gute Kopie
        schreiben(last, {"name": "A", "chains": {"1": {}}})
        assert sm.load_last_state_snapshot()["name"] == "A"
        assert os.path.isfile(gut) and json.load(open(gut))["name"] == "A"
        assert S.zustand["hinweis"] is None

        # 2) last_state kaputt → Log, Papierkorb, guter Stand geladen und zurückgelegt
        schreiben(last, {"name": "B", "chains": {"1": {}}, "kaputt": True})
        erg = sm.load_last_state_snapshot()
        assert erg is not None and erg["name"] == "A", erg
        assert sm.geladen == ["A", "A"], sm.geladen
        assert json.load(open(last))["name"] == "A"          # nächster Start nimmt gleich den guten
        log = open(os.path.join(daten, S.FEHLER_LOG)).read()
        assert "KeyError" in log and "mixer_chan" in log and "adding MI to chain 1" in log, log
        korb = os.listdir(os.path.join(daten, "papierkorb"))
        assert len(korb) == 1 and korb[0].startswith("last_state.kaputt-"), korb
        assert S.zustand["hinweis"].startswith("↺"), S.zustand
        S.zustand["hinweis"] = None

        # 3) anderer Snapshot kaputt (z. B. Auftritt) → nur Log + Hinweis, nichts ersetzt
        andere = os.path.join(snap, "auftritt.zss")
        schreiben(andere, {"name": "C", "chains": {"1": {}}, "kaputt": True})
        assert sm.load_snapshot(andere) is None
        assert S.zustand["hinweis"].startswith("⚠")
        assert json.load(open(gut))["name"] == "A"
        S.zustand["hinweis"] = None

        # 4) kaputt und gute Kopie ist dieselbe Datei → kein Endlos-Nachladen
        schreiben(last, {"name": "D", "chains": {"1": {}}, "kaputt": True})
        schreiben(gut, {"name": "D", "chains": {"1": {}}, "kaputt": True})
        assert sm.load_last_state_snapshot() is None
        assert "kein älterer" in S.zustand["hinweis"]

        # 5) Merge-Laden (Spur duplizieren) wird nie ersetzt
        S.zustand["hinweis"] = None
        schreiben(gut, {"name": "A", "chains": {"1": {}}})
        assert sm.load_snapshot(last, True, False, True) is None
    print("snapshot_schutz_test: ok")


if __name__ == "__main__":
    main()
