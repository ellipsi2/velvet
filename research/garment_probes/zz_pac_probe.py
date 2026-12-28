"""Probe of MD's .pac format through garment_zprj (2026-12-29): the sample garments of the installed MD and the two
.zpac files MD left in its local cache; for each: the map parses to its end, patterns / seams / fabrics, how well a
seam's two sides agree in length, and how far apart MD's own 3D drape puts the two sides of every velvet seam (each
seam side sampled at 11 places along its velvet edge, put in 3D through MD's mesh).  Gaps of a few mm say the seam
runs (line, ratio, direction) are read right.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython research/garment_probes/zz_pac_probe.py"""
import glob, os, sys, json
import numpy as np
import hou
import garment_zprj as gz
import garment_pattern as gp

FILES = [f for f in [r"C:/Users/Public/Documents/MarvelousDesigner/Assets/Garment/Tshirt.zpac",
                     r"C:/Users/Public/Documents/MarvelousDesigner/Assets/Garment/Pants.zpac",
                     r"C:/Users/Public/Documents/MarvelousDesigner/New Assets/Garment/Male_Jersey Pants.zpac",
                     r"C:/Users/Public/Documents/MarvelousDesigner/Assets/Project/Default_MD.zprj"]
         + glob.glob(r"C:/Users/Luria/AppData/Local/CLO/Marvelous Designer Personal/*/*/*.zpac")
         + glob.glob(r"C:/Users/Public/Documents/MarvelousDesigner/Configuration/Autosaves/*/*.zprj") if os.path.exists(f)]


def edge_poly(panels, eid):
    for p in panels:
        for k, run, e, poly in gp.outline(p):
            if e == eid:
                return p["name"], np.array(poly)
        for s in p.get("internals") or ():
            ids = [q[3] for q in s["pts"]]
            if eid in ids:
                i = ids.index(eid)
                j = next((m for m in range(i + 1, len(s["pts"])) if s["pts"][m][2] == gp.CORNER), None)
                run = s["pts"][i:j + 1] if j is not None else (s["pts"][i:] + ([s["pts"][0]] if s["closed"] else []))
                return p["name"], np.array(gp.curve(run))
    return None, None


def along(poly, t):
    arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(poly, axis=0), axis=1))])
    s = np.asarray(t) * arc[-1]
    return np.stack([np.interp(s, arc, poly[:, k]) for k in range(2)], 1)


for f in FILES:
    print("==", f)
    try:
        c = gz.open_container(f)
    except Exception as e:
        print("  not a zip:", e); continue
    print("  members", c["members"])
    print("  images", c["images"], "xml", list(c["xml"]), "json", list(c["json"]))
    if c["pac"] is None:
        print("  no garment (.pac) in it"); continue
    ents = gz.entries(c["pac"])
    print("  pac %s: %d bytes, %d top entries, last value ends at %d" % (c["pac_name"], len(c["pac"]), len(ents), ents[-1][2] + ents[-1][3]))
    g = gz.read_garment(c)
    print("  summary", json.dumps(gz.summary(g)))
    print("  patterns", [(p["name"], len(p["outline"]), len(p["internals"]), p["edge_length"]) for p in g["patterns"]])
    print("  line kinds", sorted({L["kind"] for p in g["patterns"] for L in p["lines"]}))
    print("  fabrics", [(fb["name"], {k: round(v, 9) for k, v in fb["velvet"].items()}) for fb in g["fabrics"]])
    v = gz.to_velvet(g)
    print("  velvet seams %d from %d MD seams, unsewn %s" % (len(v["seams"]), len(g["seams"]), v["unsewn"]))
    md = {}
    for p in g["patterns"]:
        m = p["mesh"]
        if len(m["P3"]) and len(m["P3"]) == len(m["rest"]):
            md[p["name"]] = (m["rest"] * gz.MM, m["tris"], m["P3"] * gz.MM)
    gaps, ratios = [], []
    t = np.linspace(0, 1, 11)
    for ea, eb, flip, pa, pb, ra, rb in v["seams"]:
        na, A = edge_poly(v["panels"], ea); nb, B = edge_poly(v["panels"], eb)
        if A is None or B is None or na not in md or nb not in md:
            continue
        qa = along(A, ra[0] + (ra[1] - ra[0]) * t)
        tb = rb[0] + (rb[1] - rb[0]) * t
        qb = along(B, tb[::-1] if flip else tb)
        Pa, _ = gz.place(qa, np.array([na] * len(qa)), md)
        Pb, _ = gz.place(qb, np.array([nb] * len(qb)), md)
        gaps.append(np.linalg.norm(Pa - Pb, axis=1).max())
        la = np.linalg.norm(np.diff(qa, axis=0), axis=1).sum(); lb = np.linalg.norm(np.diff(qb, axis=0), axis=1).sum()
        ratios.append(max(la, lb) / max(min(la, lb), 1e-9))
    if gaps:
        gaps = np.array(gaps) * 1000
        print("  MD drape gap across velvet seams (mm): median %.2f, 90%% %.2f, max %.2f over %d seams" % (np.median(gaps), np.percentile(gaps, 90), gaps.max(), len(gaps)))
        print("  seam side length ratio: median %.3f max %.3f" % (np.median(ratios), max(ratios)))
