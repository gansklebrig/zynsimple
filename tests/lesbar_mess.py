#!/usr/bin/env python3
"""Hilfsprozess für tests/lesbar.py: misst mit dem echten Tk (unter Xvfb, 96 dpi wie am Zynthian), wie groß Texte
wirklich werden – und zeichnet auf Wunsch ein ganzes Bild mit dem echten Tk nach (zum Anschauen).
Pro Zeile JSON:  {"W", "H", "texte": [[x, y, text, font, anchor, width], …]}  → Liste der bbox je Text
                 {"bild": pfad, "W", "H", "elemente": [["T", x, y, text, font, fill, anchor, width] | ["S", art, punkte, kw]]}"""
import json
import subprocess
import sys
import tkinter

wurzel = tkinter.Tk()
wurzel.withdraw()
cv = tkinter.Canvas(wurzel, width=800, height=480)
fenster = None
ERLAUBT = {"fill", "outline", "width", "smooth", "splinesteps", "start", "extent", "style", "capstyle", "joinstyle", "arrow",
           "dash"}


def bild(d):
    global fenster
    if fenster is None:
        fenster = tkinter.Toplevel(wurzel)
        fenster.overrideredirect(True)
        fenster.geometry(f"{d['W']}x{d['H']}+0+0")
        fenster.bc = tkinter.Canvas(fenster, width=d["W"], height=d["H"], bg="#000", highlightthickness=0)
        fenster.bc.pack()
    fenster.geometry(f"{d['W']}x{d['H']}+0+0")
    c = fenster.bc
    c.configure(width=d["W"], height=d["H"])
    c.delete("all")
    for e in d["elemente"]:
        try:
            if e[0] == "T":
                _, x, y, text, font, fill, anchor, width = e
                kw = {"text": text, "anchor": anchor or "center", "fill": fill or "#fff"}
                if font:
                    kw["font"] = tuple(font) if isinstance(font, list) else font
                if width:
                    kw["width"] = width
                c.create_text(x, y, **kw)
            else:
                _, art, p, kw = e
                kw = {k: v for k, v in kw.items() if k in ERLAUBT and v is not None}
                if "dash" in kw and isinstance(kw["dash"], list):
                    kw["dash"] = tuple(kw["dash"])
                {"rect": c.create_rectangle, "poly": c.create_polygon, "oval": c.create_oval, "arc": c.create_arc,
                 "line": c.create_line}[art](*p, **kw)
        except Exception:
            pass
    fenster.update()
    fenster.update_idletasks()
    subprocess.call(["import", "-window", str(c.winfo_id()), d["bild"]], stderr=subprocess.DEVNULL)


for zeile in sys.stdin:
    try:
        d = json.loads(zeile)
        if "bild" in d:
            bild(d)
            print(json.dumps("ok"), flush=True)
            continue
        cv.configure(width=d["W"], height=d["H"])
        aus = []
        for x, y, text, font, anchor, width in d["texte"]:
            kw = {"text": text, "anchor": anchor or "center"}
            if font:
                kw["font"] = tuple(font) if isinstance(font, list) else font
            if width:
                kw["width"] = width
            try:
                i = cv.create_text(x, y, **kw)
                aus.append(cv.bbox(i))
                cv.delete(i)
            except tkinter.TclError:
                aus.append(None)
        print(json.dumps(aus), flush=True)
    except Exception as e:
        print(json.dumps({"fehler": str(e)}), flush=True)
