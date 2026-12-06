#!/usr/bin/env python3
"""Prüft den Bandcamp-Abgleich gegen ein nachgestelltes Bandcamp (ohne Internet): anmelden, Sammlung holen,
Abgleich mit dem Musik-Ordner, laden im Wunschformat, auspacken, Warteschlange, Auftritts-Modus, Abweisung."""
import html
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HIER = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp()
fehler = 0


def pruef(text, ok):
    global fehler
    print(("ok   " if ok else "FEHLER ") + text)
    fehler += 0 if ok else 1


def zip_bytes(namen):
    p = io.BytesIO()
    with zipfile.ZipFile(p, "w") as z:
        for n in namen:
            z.writestr(n, b"ton" * 100)
    return p.getvalue()


KAEUFE = [   # (id, art, künstler, titel, hat download)
    (1, "album", "Die Gänse", "Federlesen", True), (2, "track", "Die Gänse", "Schnatter/Tanz?", True),
    (3, "album", "Vinyl Only", "Nur Platte", False), (4, "album", "Schon Da", "Altes Album", True),
    (5, "album", "Bindestrich", "Im Ordner", True),
]
gesehen = {"kekse": [], "anfragen": 0}


class Bandcamp(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def aus(self, code, roh, typ="text/html", kopf=None):
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(roh)))
        for k, v in (kopf or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(roh)

    def keks(self):
        k = self.headers.get("Cookie", "")
        gesehen["kekse"].append((self.path.split("?")[0], k))
        return k

    def do_GET(self):
        gesehen["anfragen"] += 1
        u = urlparse(self.path)
        q = parse_qs(u.query)
        k = self.keks()
        if "AUTOMAT" in k:
            return self.aus(200, b"<html><title>Client Challenge</title><script src='/_fs-ch-1/x.js'></script></html>")
        if u.path == "/api/fan/2/collection_summary":
            ok = "identity=GUTER%09KEKS%7Bxyz%7D" in k
            return self.aus(200, json.dumps({"fan_id": 77 if ok else None, "collection_summary": {"username": "gans"} if ok else None}).encode(),
                            "application/json")
        if u.path == "/":
            return self.aus(200, b"<html><div id=\"HomepageApp\" data-blob=\"" + html.escape(json.dumps({"pageContext": {"identity": None}})).encode() + b"\"></div></html>")
        if u.path == "/gans/playlist/abend":
            if gesehen.get("pl_seite_kaputt"):
                return self.aus(500, b"kaputt")
            blob = {"appData": {"playlistId": 900, "title": "Abend", "tracks": [
                {"id": 11, "title": "Eins", "artistName": "Die Gänse", "album": {"id": 1, "title": "Federlesen", "url": "x"}},
                {"id": 2, "title": "Schnatter/Tanz?", "artistName": "Die Gänse", "album": None}],
                "additionalTrackIds": [11, 41, 99]}}
            return self.aus(200, ("<html><div data-blob=\"" + html.escape(json.dumps(blob)) + "\" id=\"PlaylistPage\"></div></html>").encode())
        if u.path == "/download/album":
            i = int(q["id"][0])
            basis = f"http://127.0.0.1:{self.server.server_port}"
            fmt = {f: {"url": f"{basis}/download/datei?id={i}&enc={f}&sig=geheim"} for f in (("mp3-320", "flac") if i != 2 else ("mp3-320",))}
            blob = {"digital_items": [{"item_id": 999, "downloads": {}}, {"item_id": i, "downloads": fmt if KAEUFE[i - 1][4] else None}]}
            return self.aus(200, ("<html><div id=\"pagedata\" data-blob=\"" + html.escape(json.dumps(blob)) + "\"></div></html>").encode())
        if u.path == "/statdownload/datei":
            return self.aus(200, b"var _statDL_result = { result: 'ok'};", "application/javascript")
        if u.path == "/download/datei":
            i, enc = int(q["id"][0]), q["enc"][0]
            if i == 2:
                return self.aus(200, b"ID3" + b"x" * 500, "audio/mpeg", {"Content-Disposition": 'attachment; filename="Die Ganse - Schnatter.mp3"'})
            end = "flac" if enc == "flac" else "mp3"
            return self.aus(200, zip_bytes([f"Die Gänse - Federlesen - 01 Eins.{end}", f"../../boese.{end}", "cover.jpg", f"unter/02 Zwei.{end}"]),
                            "application/zip")
        self.aus(404, b"nix")

    def do_POST(self):
        gesehen["anfragen"] += 1
        self.keks()
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        if urlparse(self.path).path == "/api/fan_collection/1/playlists":
            basis = f"http://127.0.0.1:{self.server.server_port}"
            return self.aus(200, json.dumps({"items": [] if d.get("next_cursor") or gesehen.get("pl_leer") else [
                {"itemId": 900, "itemUrl": basis + "/gans/playlist/abend", "title": "Abend", "isPrivate": True,
                 "tracksSummary": {"totalCount": 4, "totalDuration": 1}}], "nextCursor": None, "totalCount": 1}).encode(), "application/json")
        if urlparse(self.path).path == "/api/playlist/1/load_web_tracks_async":
            gesehen["nachgeladen"] = d
            return self.aus(200, json.dumps([
                {"id": 41, "title": "Zwei", "artistName": "Schon Da", "album": {"id": 4, "title": "Altes Album", "url": "x"}},
                {"id": 99, "title": "Fremd", "artistName": "Wer Anders", "album": {"id": 4711, "title": "Nicht gekauft", "url": "x"}}]).encode(),
                "application/json")
        if urlparse(self.path).path == "/api/fancollection/1/hidden_items":
            items = [] if not gesehen.get("versteckt") or d["older_than_token"].startswith("v") else [
                {"item_id": 7001, "item_type": "package", "tralbum_id": 4711, "tralbum_type": "a", "band_name": "Wer Anders",
                 "item_title": "Nicht gekauft", "token": "v1::a::", "sale_item_type": "p", "sale_item_id": 555}]
            basis = f"http://127.0.0.1:{self.server.server_port}"
            return self.aus(200, json.dumps({"items": items, "redownload_urls": {"p555": f"{basis}/download/album?id=7001&sig=abc"} if items else {},
                                             "more_available": False}).encode(), "application/json")
        if urlparse(self.path).path != "/api/fancollection/1/collection_items" or d.get("fan_id") != 77:
            return self.aus(400, b"{}", "application/json")
        basis = f"http://127.0.0.1:{self.server.server_port}"
        seite = KAEUFE[:3] if d["older_than_token"].endswith("::a::") and not d["older_than_token"].startswith("marke") else \
            (KAEUFE[3:] if d["older_than_token"] == "marke3::a::" else [])
        items = [{"item_id": i, "item_type": art, "band_name": k, "item_title": t, "item_art_id": 1234 + i, "token": f"marke{i}::a::",
                  "purchased": "09 Oct 2024 12:00:00 GMT", "sale_item_type": "a", "sale_item_id": 100 + i,
                  "item_url": f"https://x.bandcamp.com/album/{i}"} for i, art, k, t, _ in seite]
        adr = {f"a{100 + i}": f"{basis}/download/album?id={i}&sig=abc" for i, _, _, _, hat in seite if hat or i == 3}
        if seite and seite[0][0] == 1:
            adr.pop("a103")                              # Nur-Platte-Kauf: gar keine Download-Adresse
        self.aus(200, json.dumps({"items": items, "redownload_urls": adr, "more_available": bool(seite)}).encode(), "application/json")


srv = ThreadingHTTPServer(("127.0.0.1", 0), Bandcamp)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASIS = f"http://127.0.0.1:{srv.server_port}"
MUSIK = os.path.join(T, "MUSIK gekauft")
os.environ.update(ZS_MEIN=T, ZS_BANDCAMP=os.path.join(T, "bc"), ZS_BC_MUSIK=MUSIK, ZS_BC_DIAG=os.path.join(T, "diag"), ZS_BC_BASIS=BASIS, ZS_BC_PAUSE="0",
                  ZS_AUFTRITT=os.path.join(T, "auftritt"), ZS_SPIELT=os.path.join(T, "spielt"), ZS_BC_VENV=os.path.join(T, "kein-venv"))
sys.path.insert(0, os.path.join(HIER, "..", "dj"))
import bandcamp as bc  # noqa: E402

bc.subprocess.call = lambda *a, **k: 3                  # kein Programm läuft
os.makedirs(os.path.join(MUSIK, "Schon Da", "Altes Album"))
os.makedirs(os.path.join(MUSIK, "Bindestrich - Im Ordner"))

# ---- Keks erkennen ----
pruef("Keks: reiner Wert", bc.keks_aus("  7%09abcdefghijklmnopqrstuvwxyz%7B%7D ") == "7%09abcdefghijklmnopqrstuvwxyz%7B%7D")
pruef("Keks: aus einem Cookie-Kopf", bc.keks_aus("client_id=1; identity=ABC%09DEF; session=2") == "ABC%09DEF")
pruef("Keks: aus cookies.txt", bc.keks_aus("# Netscape\n.bandcamp.com\tTRUE\t/\tTRUE\t0\tidentity\tXYZ%09123") == "XYZ%09123")
for unsinn in ("", "hallo", "das ist kein keks sondern ein satz"):
    try:
        bc.keks_aus(unsinn)
        pruef(f"Unsinn abgelehnt ({unsinn[:8]!r})", False)
    except bc.Fehler:
        pruef(f"Unsinn abgelehnt ({unsinn[:8]!r})", True)

# ---- Anmelden ----
pruef("am Anfang nicht angemeldet", not bc.konto()["angemeldet"])
bc.konto_speichern("identity=FALSCHER%09KEKS%7Bxyz%7D")
try:
    bc.pruefen()
    pruef("falscher Keks → klare Meldung", False)
except bc.Fehler as e:
    pruef("falscher Keks → klare Meldung", "erkennt die Anmeldung nicht" in str(e))
bc.konto_speichern("GUTER%09KEKS%7Bxyz%7D")
pruef("Keks-Datei nur für den Besitzer lesbar", oct(os.stat(bc.KONTO).st_mode)[-3:] == "600")
a = bc.pruefen()
pruef("guter Keks → Konto erkannt", a == {"fan_id": 77, "name": "gans"} and bc.konto()["name"] == "gans")
pruef("der Keks steht nie in der Anzeige", "GUTER" not in json.dumps(bc.konto()) + json.dumps(bc.stand()))

# ---- Sammlung und Abgleich ----
n = bc.sammlung_holen()
s = bc.sammlung()
e = {x["id"]: x for x in s["eintraege"]}
pruef("Sammlung über mehrere Seiten geholt", n == 5 and s["gesamt"] == 5)
pruef("Abgleich: Ordner „Künstler/Album“ erkannt", e[4]["da"] and not e[1]["da"])
pruef("Abgleich: Ordner „Künstler - Album“ erkannt", e[5]["da"])
pruef("Abgleich: Bibliothek (Tags) zählt auch", bc.sammlung([("die gänse", "FEDERLESEN")])["eintraege"][0]["da"])
pruef("Kauf ohne Download ist nicht wählbar, zählt nicht als fehlend", not e[3]["ladbar"] and s["fehlen"] == 2)
pruef("Einzeltitel erkannt, Bild-Adresse gebaut", e[2]["art"] == "titel" and e[1]["bild"].endswith("/a0000001235_3.jpg"))
pruef("Download-Adressen verlassen den Zynthian nicht", "sig=" not in json.dumps(s))

# ---- Playlists aus der Bandcamp-App ----
pl = bc.playlists()["playlists"]
pruef("Playlist geholt, lange Liste nachgeladen (ohne Doppelte)", len(pl) == 1 and pl[0]["name"] == "Abend" and pl[0]["anzahl"] == 4
      and gesehen["nachgeladen"] == {"playlist_id": 900, "track_ids": [41, 99]})
pruef("Playlist: 3 Käufe nötig, 2 fehlen, 1 Titel nicht in der Sammlung", (pl[0]["kaeufe"], pl[0]["fehlen"], pl[0]["fremd"]) == (3, 2, 1))
pruef("Meldung nennt Käufe und Playlists", "5 Käufe und 1 Playlists" in bc.stand()["text"])
pruef("Playlists: geholt-Zeit und kein Hinweis, wenn welche da sind", bc.playlists()["geholt"] > 0 and bc.playlists()["hinweis"] == "")
pruef("Playlists einzeln neu holen (Knopf „Playlists holen“)", bc.playlists_holen() == 1)
# Filter „♫ Playlists“ in der Zentrale: nur die Titel dieser Playlist, je mit Kauf, Bild und Stand
pf = bc.playlist_titel(900)
pruef("Playlist-Filter: genau die Titel der Playlist, mit Kauf und Bild", [t["titel"] for t in pf["titel"]] == ["Eins", "Schnatter/Tanz?", "Zwei", "Fremd"]
      and [t["kauf"] for t in pf["titel"]] == [1, 2, 4, None] and pf["titel"][0]["bild"].endswith("_3.jpg")
      and {t["titel"]: t["stand"] for t in pf["titel"]} == {"Eins": "fehlt", "Schnatter/Tanz?": "fehlt", "Zwei": "da", "Fremd": "ohne"})
# ---- Gekaufte Alben richtig erkennen (Platte mit Download, versteckt, andere Nummern) ----
_f = bc._kauf_finder([
    {"id": 50, "album_id": 60, "art": "album", "kuenstler": "Band", "titel": "Platte", "ladbar": True},
    {"id": 51, "album_id": 51, "art": "album", "kuenstler": "Die Gänse", "titel": "Federlesen", "ladbar": False},
    {"id": 52, "album_id": 52, "art": "album", "kuenstler": "Die Gänse", "titel": "Federlesen", "ladbar": True},
    {"id": 53, "album_id": 53, "art": "titel", "kuenstler": "Solo", "titel": "Ein Lied", "ladbar": True}])
pruef("Kauf finden: Platte mit Download über die Album-Nummer", (_f({"id": 1, "album_id": 60}) or {}).get("id") == 50)
pruef("Kauf finden: ohne Nummer über Künstler + Album", (_f({"id": 2, "album_id": 999, "kuenstler": "die gänse", "album": "FEDERLESEN"}) or {}).get("id") == 52)
pruef("Kauf finden: Einzeltitel über Künstler + Titel", (_f({"id": 3, "kuenstler": "Solo", "titel": "Ein Lied"}) or {}).get("id") == 53)
pruef("Kauf finden: Fremdes bleibt fremd", _f({"id": 4, "album_id": 4712, "kuenstler": "X", "album": "Y", "titel": "Z"}) is None)
gesehen["versteckt"] = True
bc.sammlung_holen()
_e = {x["id"]: x for x in bc.sammlung()["eintraege"]}
pruef("Versteckte Käufe kommen mit in die Sammlung", 7001 in _e and _e[7001]["ladbar"] and _e[7001]["versteckt"])
_t = {t["titel"]: t for t in bc.playlist_titel(900)["titel"]}
pruef("Playlist: gekaufte Platte (Paket-Nummer ≠ Album-Nummer) gilt nicht mehr als fremd", _t["Fremd"]["stand"] == "fehlt" and _t["Fremd"]["kauf"] == 7001)
gesehen["versteckt"] = False
bc.sammlung_holen()
# Geholte Playlists bleiben – auch wenn Bandcamp gerade nichts oder Unsinn liefert, nach anderen Befehlen und nach einem Neustart
gesehen["pl_leer"] = True
bc.playlists_holen()
pruef("Bandcamp gibt gerade keine Playlists heraus → die alten bleiben, mit Hinweis",
      [p["name"] for p in bc.playlists()["playlists"]] == ["Abend"] and "bleiben" in bc.playlists()["hinweis"])
gesehen["pl_leer"] = False
gesehen["pl_seite_kaputt"] = True
bc.playlists_holen()
pruef("Playlist-Seite klemmt → ihre zuletzt geholte Titelliste bleibt", bc.playlists()["playlists"][0]["anzahl"] == 4)
gesehen["pl_seite_kaputt"] = False
bc.playlists_holen()
bc.format_merken("flac")
bc.melden(text="irgendwas")
bc.einreihen([5], "flac")
bc.warteschlange_leeren()
bc.format_merken("mp3-320")
pruef("Playlists bleiben nach weiteren Befehlen (Format, Laden, Warteschlange) erhalten",
      [p["name"] for p in bc.playlists()["playlists"]] == ["Abend"] and len(bc.playlist_titel(900)["titel"]) == 4)
r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import bandcamp as b; "
                    "print(len(b.playlists()['playlists']), len(b.playlist_titel(900)['titel']))", os.path.join(HIER, "..", "dj")],
                   capture_output=True, text=True, env=os.environ)
pruef("Playlists überstehen einen Neustart (liegen in playlists.json)", r.stdout.split() == ["1", "4"])
# einzelne Titel einer Playlist durchsehen und nur diese holen
pt = bc.playlist_titel(900)
st_ = {t["titel"]: t["stand"] for t in pt["titel"]}
pruef("Playlist-Titel: je Titel der Stand (fehlt / ohne Download)", [t["titel"] for t in pt["titel"]] == ["Eins", "Schnatter/Tanz?", "Zwei", "Fremd"]
      and st_["Fremd"] == "ohne" and st_["Eins"] == "fehlt")
eins = [t["id"] for t in pt["titel"] if t["titel"] == "Eins"]
pruef("nur ein Titel gewählt: nur sein Album eingereiht, nur mit diesem Titel", bc.playlist_einreihen(900, "mp3-320", nur=eins) == 1
      and bc._lesen(bc.AUFTRAEGE, []) == [{"id": 1, "format": "mp3-320", "nur": ["Eins"]}])
pruef("… und im DJ-Pult wird die Playlist nur mit diesem Titel angelegt", [x["titel"] for x in bc._lesen(bc.PL_OFFEN, [])[0]["titel"]] == ["Eins"])
zwei = [t["id"] for t in pt["titel"] if t["titel"] == "Zwei"]
bc.playlist_einreihen(900, "mp3-320", nur=zwei)
pruef("später weitere gewählt: sie kommen dazu, Reihenfolge wie in Bandcamp", [x["titel"] for x in bc._lesen(bc.PL_OFFEN, [])[0]["titel"]] == ["Eins", "Zwei"]
      and all(t["gewaehlt"] == (t["titel"] in ("Eins", "Zwei")) for t in bc.playlist_titel(900)["titel"]))
try:
    bc.playlist_einreihen(900, "mp3-320", nur=[])
    pruef("leere Auswahl → klare Meldung", False)
except bc.Fehler:
    pruef("leere Auswahl → klare Meldung", True)
bc._schreiben(bc.AUFTRAEGE, [])                           # Ausgangslage für die Prüfungen der ganzen Playlist
bc._schreiben(bc.PL_OFFEN, [])
pruef("Playlist einreihen: nur Fehlendes, Album nur mit den Playlist-Titeln", bc.playlist_einreihen(900, "mp3-320") == 2
      and bc._lesen(bc.AUFTRAEGE, [])[0] == {"id": 1, "format": "mp3-320", "nur": ["Eins"]} and bc._lesen(bc.AUFTRAEGE, [])[1]["nur"] is None)
pruef("Playlist ist fürs DJ-Pult vorgemerkt, in der Reihenfolge von Bandcamp", [x["titel"] for x in bc._lesen(bc.PL_OFFEN, [])[0]["titel"]] == ["Eins", "Schnatter/Tanz?", "Zwei", "Fremd"])
pruef("zweimal einreihen verdoppelt nichts", bc.playlist_einreihen(900, "mp3-320") == 0 and len(bc._lesen(bc.PL_OFFEN, [])) == 1)
_ges, _alt_schr = [], bc._schreiben
bc._schreiben = lambda pfad, d, **kw: (_ges.append((d.get("gesamt_prozent"), d.get("gesamt_von"))) if pfad == bc.STAND else None, _alt_schr(pfad, d, **kw))[1]
bc.arbeiten()
bc._schreiben = _alt_schr
_p = [g for g, v in _ges if v]
pruef("Gesamtfortschritt: über beide Käufe, steigt nur, endet bei 100 %",
      _p and max(v for _, v in _ges if v) == 2 and _p == sorted(_p) and _p[-1] == 100 and any(40 <= x < 100 for x in _p))
pruef("Gesamtfortschritt: nach dem Lauf zurückgesetzt", bc.stand().get("gesamt_von", 0) == 0 if isinstance(bc.stand(), dict) else True)
teil_ordner = os.path.join(MUSIK, "Die Gänse", "Federlesen")
pruef("vom Album liegt nur der Playlist-Titel da (plus Cover)", sorted(os.listdir(teil_ordner)) == ["Die Gänse - Federlesen - 01 Eins.mp3", "cover.jpg"])
s = {x["id"]: x for x in bc.sammlung()["eintraege"]}
pruef("Teil-Album gilt nicht als vorhanden, ist aber gekennzeichnet", not s[1]["da"] and s[1]["teil"] == 1 and s[1]["ladbar"])
pruef("Playlist danach: nichts fehlt mehr", bc.playlists()["playlists"][0]["fehlen"] == 0)
d = bc._lesen(bc.PLAYLISTS, {})
d["playlists"][0]["titel"].append({"id": 12, "titel": "Zwei", "kuenstler": "Die Gänse", "album_id": 1, "album": "Federlesen"})
bc._schreiben(bc.PLAYLISTS, d)
pruef("neuer Titel in der Playlist → das Album fehlt wieder", bc.playlists()["playlists"][0]["fehlen"] == 1 and bc.playlist_einreihen(900, "mp3-320") == 1)
bc.arbeiten()
pruef("weiterer Titel wird dazugelegt, der erste bleibt", sorted(f for f in os.listdir(teil_ordner) if f.endswith(".mp3")) == ["02 Zwei.mp3", "Die Gänse - Federlesen - 01 Eins.mp3"])
bc.einreihen([1], "mp3-320")
bc.arbeiten()
s = {x["id"]: x for x in bc.sammlung()["eintraege"]}
pruef("ganzes Album nachgeladen: ersetzt das Teil-Album im selben Ordner", s[1]["da"] and not s[1]["teil"] and "boese.mp3" in os.listdir(teil_ordner)
      and not os.path.isdir(teil_ordner + " (mp3-320)"))
import shutil as _sh  # noqa: E402
_sh.rmtree(os.path.join(MUSIK, "Die Gänse"))             # Ausgangslage für die folgenden Prüfungen wiederherstellen
bc._schreiben(bc.GELADEN, {})
bc._schreiben(bc.PL_OFFEN, [])

# ---- Warteschlange ----
try:
    bc.einreihen([1], "mp4")
    pruef("unbekanntes Format abgelehnt", False)
except bc.Fehler:
    pruef("unbekanntes Format abgelehnt", True)
pruef("einreihen: nur Ladbares, nichts doppelt", bc.einreihen([1, 2, 3, 1, 4711], "flac") == 2 and bc.einreihen([1], "flac") == 0)
pruef("Auswahl ist als „wartet“ markiert", bc.sammlung()["eintraege"][0]["wartet"] == "flac")

# ---- Auftritts-Modus: nichts laden, Auswahl bleibt ----
open(bc.AUFTRITT, "w").close()
vorher = gesehen["anfragen"]
pruef("Auftritts-Modus: nichts geladen, Auswahl bleibt", bc.arbeiten() == 0 and bc.stand()["wartend"] == 2 and gesehen["anfragen"] == vorher)
os.remove(bc.AUFTRITT)

# ---- Laden ----
gesehen["kekse"].clear()
pruef("zwei Käufe geladen", bc.arbeiten() == 2 and bc.stand()["wartend"] == 0)
album = os.path.join(MUSIK, "Die Gänse", "Federlesen")
dateien = sorted(os.listdir(album)) if os.path.isdir(album) else []
pruef("Album im Wunschformat ausgepackt (flach, mit Cover)", dateien == ["02 Zwei.flac", "Die Gänse - Federlesen - 01 Eins.flac", "boese.flac", "cover.jpg"])
pruef("nichts landet außerhalb des Album-Ordners", not os.path.exists(os.path.join(T, "boese.flac")) and not os.path.exists(os.path.join(MUSIK, "boese.flac")))
titel = [f for f in os.listdir(os.path.join(MUSIK, "Die Gänse")) if f.endswith(".mp3")]
pruef("Einzeltitel als Datei, Name ohne verbotene Zeichen, Ersatzformat MP3", titel == ["Die Gänse - Schnatter_Tanz_.mp3"])
pruef("keine Reste im Zwischenordner", not os.path.isdir(bc.TEIL) or not os.listdir(bc.TEIL))
s = {x["id"]: x for x in bc.sammlung()["eintraege"]}
pruef("danach als vorhanden geführt, mit Format", s[1]["da"] and s[1]["format"] == "flac" and s[2]["da"] and s[2]["format"] == "mp3-320")
pruef("Stand meldet das Ergebnis", "2 geladen" in bc.stand().get("text", ""))
pruef("jede Anfrage an Bandcamp trägt den Keks", all("identity=GUTER" in k for _, k in gesehen["kekse"]) and len(gesehen["kekse"]) >= 6)

# dasselbe Album in anderem Format → daneben, nichts überschrieben
bc.einreihen([1], "mp3-320")
bc.arbeiten()
pruef("zweites Format liegt daneben", os.path.isdir(album + " (mp3-320)") and "02 Zwei.flac" in os.listdir(album))
pruef("Abgleich kennt den Format-Ordner", (bc.norm("Die Gänse"), bc.norm("Federlesen")) in bc.auf_dem_geraet())

# ---- Kauf ohne Download: Grund statt Absturz, die Schlange läuft weiter ----
d = bc._lesen(bc.SAMMLUNG, {})
d["eintraege"][2]["laden"] = BASIS + "/download/album?id=3"
bc._schreiben(bc.SAMMLUNG, d)
bc.einreihen([3], "flac")
pruef("Kauf ohne Download: gescheitert mit Grund, Schlange leer", bc.arbeiten() == 0 and bc.stand()["wartend"] == 0
      and "keinen Download" in bc.stand()["gescheitert"][0]["grund"])

# ---- Zu wenig Platz ----
echt = bc.shutil.disk_usage
bc.shutil.disk_usage = lambda p: type("P", (), {"free": 1000, "total": 1, "used": 1})()
bc.einreihen([4], "flac")
bc.arbeiten()
pruef("zu wenig Platz: abgelehnt mit Grund", "Zu wenig Platz" in bc.stand()["gescheitert"][0]["grund"])
bc.shutil.disk_usage = echt

# ---- Bandcamp weist ab: aufhören, Auswahl bleibt ----
k = bc._lesen(bc.KONTO, {})
k["keks"] = "AUTOMAT"
bc._schreiben(bc.KONTO, k, geheim=True)
bc.einreihen([4, 5], "flac")
bc.arbeiten()
pruef("Abweisung: Lader hört auf, Auswahl bleibt gemerkt", bc.stand()["wartend"] == 2 and "abgewiesen" in bc.stand()["fehler"])
r = subprocess.run([sys.executable, os.path.join(HIER, "..", "dj", "bandcamp.py"), "pruefen"], capture_output=True, text=True)
a = json.loads(r.stdout.strip().splitlines()[-1])
pruef("Befehlszeile: Abweisung wird gemeldet", r.returncode == 1 and a["ok"] is False and a["abgewiesen"] is True)

# ---- Abmelden ----
bc.abmelden()
pruef("Abmelden: Keks und Liste weg, Musik bleibt", not os.path.exists(bc.KONTO) and not bc.konto()["angemeldet"] and os.path.isdir(album))

# ---- Playlist-Seiten in anderer Form (Bandcamp ändert den Aufbau) ----
_daten = {"appData": {"playlistId": 7, "tracks": [{"id": 1, "title": "Eins"}], "additionalTrackIds": [2]}}
_j = html.escape(json.dumps(_daten), quote=True)
pruef("Playlist-Daten: div mit id zuerst", bc._playlist_daten(f'<div id="PlaylistPage" data-blob="{_j}"></div>').get("playlistId") == 7)
pruef("Playlist-Daten: section, einfache Anführungszeichen",
      bc._playlist_daten(f"<section class='x' id='PlaylistPage' data-blob='{_j}'></section>").get("playlistId") == 7)
pruef("Playlist-Daten: anderes Element ohne bekannte id → trotzdem gefunden",
      bc._playlist_daten(f'<div id="pagedata" data-blob="{html.escape(json.dumps({"x": 1}))}"></div>'
                         f'<script type="application/json" data-blob="{_j}"></script>').get("playlistId") == 7)
pruef("Playlist-Daten: nichts da → leer statt Absturz", bc._playlist_daten("<html></html>") == {})
_pl = bc._lesen(bc.PLAYLISTS, {})
_pl.setdefault("playlists", []).append({"id": 999, "name": "Leer", "titel": []})
bc._schreiben(bc.PLAYLISTS, _pl)
try:
    bc.playlist_einreihen(999, "mp3-320")
    pruef("Playlist ohne Titel: klare Meldung statt „0 von 0“", False)
except bc.Fehler as e:
    pruef("Playlist ohne Titel: klare Meldung statt „0 von 0“", "Playlists holen" in str(e))
pruef("…und nichts als offene DJ-Playlist vorgemerkt", all(str(o["id"]) != "999" for o in bc._lesen(bc.PL_OFFEN, [])))

print("Bandcamp-Test: " + ("alles in Ordnung" if not fehler else f"{fehler} Fehler"))
sys.exit(1 if fehler else 0)
