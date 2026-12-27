"""Headless checks of Garment Sim's Simulation Properties and Default Fabric, Garment Pattern's per-panel Particle
Distance and collision thickness, and Cloth Against Cloth at rest (docs/md_comparison.md rows Fabric List Window,
Particle Distance, collision thickness, Simulation Properties / Preset, Avatar Static / Kinetic Friction).  hython
with the repo package, the Newton environment and a GPU.

  parms    every solver setting is a Garment Sim parameter with garment_link.SETTINGS' default; the Preset menu sets
           its values; Reset Default Fabric brings back every fabric value and nothing else; changed values reach
           the solver process (its "solver ready" line), and Reset's defaults too.
  fabric   a cloth square dropped on a box (a made-up model, no node): softer Stretch stretches it more, more Density
           pulls it longer, stiffer Bending holds it out from the box; Avatar-Cloth Collision off lets it fall through.
  friction a cloth square on a plane tilted 20 degrees: Avatar Static Friction holds it at rest where the same Kinetic
           Friction lets it slide (tan 20 = 0.36 between the two mixed values); the fabric's Friction mixes in; on 35
           degrees a higher Kinetic Friction slides it less far (Coulomb's ratio), and a static friction below tan 35
           breaks away and slides as the kinetic one alone.
  air      free fall: Air Damping slows it by e^-damping a second (checked against the falling distance of
           dv/dt = g - c v, c fitted to the undamped fall: the solver's own damping).
  panels   Particle Distance per panel (MD's 0.8 - 700 mm, inherits Garment Mesh's Edge Length): the starter's front
           at 15 mm and back at 30 mm, sewn: each panel meshed at its own spacing, seam point pairs made, and the
           drape at rest with the seams closed within 2 mm.  Collision thickness per panel reaches the solver per point.
  layers   two cloth squares stacked on the ground with Cloth Against Cloth: they rest the two layers' thickness apart
           (1.5 mm a side by default; 4 mm on the upper one's points).
  list     Fabric List (MD: Fabric List Window): fabrics added, reset and deleted on Garment Sim (one undo step each), a
           panel's fabric in Garment Pattern reaching the mesh's points, the solver's per-triangle and per-point values
           (its "fabrics:" line), two panels of one garment simulated at once with different fabrics (the starter's
           front stiff and back stretchy, then swapped: each panel stretches as its own fabric says), and two squares
           on one 20 degree slope with different fabric Friction (the grippy one holds, the slick one slides).
  self     Cloth Against Cloth at rest (the jitter of research/garment_probes/zj_self_jitter.out): the starter dropped
           onto the ground (launched from 30 cm, and gently) and the stage-1 T-shirt on the reference avatar's skin
           (drape_util.SKIN) come to rest, seams closed, none inside the body (edges through faces are counted and
           printed: the drops rest with 2 - 19 in tight crumples of one panel, research/garment_probes/zj_self_jitter.out).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_sim_fabric.py [section ...]   (exit code 1 when a check fails)"""
import math, os, re, sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_link as gl
import garment_shape as gs
import garment_pattern as gp
import drape_util as du

SECTIONS = ("parms", "fabric", "friction", "air", "panels", "layers", "list", "self")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
GAP = 0.002
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


# ---- made-up models: a cloth grid and a body, in Houdini's winding (clockwise seen from outside / from the pattern's +Z)
def grid(nu, nv, step, origin, eu, ev):
    i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
    uv = np.c_[i.ravel() * step, j.ravel() * step]
    P = np.asarray(origin, dtype=float) + uv[:, :1] * np.asarray(eu, dtype=float) + uv[:, 1:] * np.asarray(ev, dtype=float)
    k = i * nv + j
    a, b, c, d = k[:-1, :-1].ravel(), k[1:, :-1].ravel(), k[1:, 1:].ravel(), k[:-1, 1:].ravel()
    return P, np.r_[np.c_[a, c, b], np.c_[a, d, c]].astype(np.int32), uv


def houdini_order(P, tris, outward):
    """Triangles turned so that their right-hand normal points against `outward` (a function of the centre)."""
    tris = np.array(tris, dtype=np.int32)
    n = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    flip = (n * outward(P[tris].mean(axis=1))).sum(axis=1) > 0
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return tris


def box(lo, hi):
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
    P = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    c = (lo + hi) / 2
    return P, houdini_order(P, tris, lambda m: m - c)


def model(P, tris, uv, bodyP, bodytris, thickness=None, pairs=None, **settings):
    s = dict(gl.SETTINGS)
    s.update(settings)
    th = np.full(len(P), s["thickness"], dtype=np.float32) if thickness is None else np.asarray(thickness, dtype=np.float32)
    return {"P": P.astype(np.float32), "tris": tris.astype(np.int32), "uv": uv.astype(np.float32), "bodyP": bodyP.astype(np.float32),
            "bodytris": bodytris.astype(np.int32), "thickness": th, "settings": s,
            "pairs": np.zeros((0, 2), dtype=np.int32) if pairs is None else np.asarray(pairs, dtype=np.int32)}


def stretch(info, P):
    t = info["tris"]
    rest = np.linalg.norm(info["uv"][t] - info["uv"][np.roll(t, 1, axis=1)], axis=2)
    return float((np.linalg.norm(P[t] - P[np.roll(t, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)).max())


READY = re.compile(r"(\d+) substeps of ([\d.]+) s, (\d+) nonlinear x (\d+) CG iterations, air damping ([\d.e+-]+), avatar (\w+), ground (\w+), "
                   r"cloth against cloth (\w+) \(thickness ([\d.]+) - ([\d.]+) m\), friction static ([\d.]+) kinetic ([\d.]+), density ([\d.e+-]+) g/m2, "
                   r"stretch ([\d.e+-]+) / ([\d.e+-]+), shear ([\d.e+-]+), bending ([\d.e+-]+) / ([\d.e+-]+)")


def ready(line):
    m = READY.search(line)
    if m is None:
        return None
    g = m.groups()
    return {"substeps": int(g[0]), "dt": float(g[1]), "iterations": int(g[2]), "cgiterations": int(g[3]), "airdamping": float(g[4]),
            "avatar": g[5], "ground": g[6], "self": g[7], "thick": (float(g[8]), float(g[9])), "mu": (float(g[10]), float(g[11])),
            "density": float(g[12]), "stretch": (float(g[13]), float(g[14])), "shear": float(g[15]), "bend": (float(g[16]), float(g[17]))}


D = gl.SETTINGS

# ==== parameters, presets, Reset Default Fabric, and what reaches the solver
if "parms" in want:
    print("== parms")
    r = gt.make_chain(workspace=False)
    sim = hou.node(r["shape"])
    missing = [k for k in D if sim.parm(k) is None]
    wrong = [k for k in D if sim.parm(k) is not None and abs(float(sim.evalParm(k)) - float(D[k])) > 1e-5 * max(1.0e-3, abs(float(D[k])))]   # (the asset keeps 1/60 to 6 digits: 0.0166667)
    check("every solver setting is a Garment Sim parameter with its default", not missing and not wrong, "missing %s, other default %s" % (missing, wrong))
    for name, values in gl.PRESETS.items():
        sim.parm("preset").set(name)
        sim.parm("preset").pressButton()
        got = {k: sim.evalParm(k) for k in values}
        check("Preset %s sets its values" % name, all(abs(float(got[k]) - float(v)) < 1e-9 for k, v in values.items()), str(got))
    check("presets differ where MD's do: Animation more substeps, Fitting more iterations and damping",
          gl.PRESETS["animation"]["substeps"] > gl.PRESETS["normal"]["substeps"] and gl.PRESETS["fitting"]["iterations"] > gl.PRESETS["normal"]["iterations"]
          and gl.PRESETS["fitting"]["airdamping"] > gl.PRESETS["normal"]["airdamping"])
    sim.parm("preset").set("normal"); sim.parm("preset").pressButton()

    changed = {"density": 520.0, "stretchweft": 60.0, "stretchwarp": 40.0, "shear": 7.0, "bendweft": 4.0e-5, "bendwarp": 3.0e-5,
               "fabricfriction": 0.8, "thickness": 0.0025}
    other = {"timestep": 1.0 / 50, "substeps": 12, "iterations": 5, "cgiterations": 14, "airdamping": 0.7, "staticfriction": 0.9,
             "kineticfriction": 0.3, "avatarcollide": 0, "ground": 0, "selfcollide": 1}
    for k, v in list(changed.items()) + list(other.items()):
        sim.parm(k).set(v)
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    run = du.run(info, frames=1)
    got = ready(run["ready"])
    want_ = {"substeps": 12, "dt": round(1.0 / 50 / 12, 5), "iterations": 5, "cgiterations": 14, "airdamping": 0.7, "avatar": "off", "ground": "off", "self": "on",
             "thick": (0.0025, 0.0025), "mu": (round(math.sqrt(0.8 * 0.9), 3), round(math.sqrt(0.8 * 0.3), 3)), "density": 520.0,
             "stretch": (60.0, 40.0), "shear": 7.0, "bend": (4.0e-5, 3.0e-5)}
    check("changed values reach the solver", got == want_, "%s\n     want %s" % (got, want_))
    sim.parm("resetfabric").pressButton()
    check("Reset Default Fabric: every fabric value back to its default", all(abs(sim.evalParm(k) - D[k]) < 1e-12 for k in gl.FABRIC),
          str({k: sim.evalParm(k) for k in gl.FABRIC}))
    check("Reset Default Fabric leaves the simulation properties", all(abs(float(sim.evalParm(k)) - float(v)) < 1e-9 for k, v in other.items()))
    hou.undos.performUndo()
    check("Reset Default Fabric is one undo step", all(abs(sim.evalParm(k) - v) < 1e-12 for k, v in changed.items()))
    hou.undos.performRedo()
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    got = ready(du.run(info, frames=1)["ready"])
    check("the defaults after Reset reach the solver", got is not None and got["density"] == D["density"] and got["stretch"] == (D["stretchweft"], D["stretchwarp"])
          and got["shear"] == D["shear"] and got["bend"] == (D["bendweft"], D["bendwarp"]) and got["thick"] == (D["thickness"], D["thickness"])
          and got["mu"] == (round(math.sqrt(D["fabricfriction"] * 0.9), 3), round(math.sqrt(D["fabricfriction"] * 0.3), 3)), str(got))

# ==== fabric values change the drape
if "fabric" in want:
    print("== fabric: a 60 cm square dropped on a 20 cm box")
    bodyP, bodytris = box((-0.1, 0.0, -0.1), (0.1, 0.4, 0.1))
    cloth = grid(41, 41, 0.015, (-0.3, 0.43, -0.3), (1, 0, 0), (0, 0, 1))
    res = {}
    for label, s in (("default", {}), ("soft stretch", {"stretchweft": 8.0, "stretchwarp": 8.0, "shear": 1.0}), ("dense", {"density": 1200.0}),
                     ("stiff bending", {"bendweft": 2.0e-3, "bendwarp": 1.0e-3}), ("avatar off", {"avatarcollide": 0})):
        info = model(*cloth, bodyP, bodytris, ground=0, **s)
        r_ = du.run(info, frames=60 if label == "avatar off" else 900)
        P = r_["P"].astype(float)
        res[label] = {"P": P, "rest": "(at rest)" in r_["ended"], "stretch": stretch(info, P), "low": float(P[:, 1].min()),
                      "top": float(P[np.linalg.norm(P[:, [0, 2]], axis=1) < 0.05, 1].min())}
        print("%s: %s; stretch max %.3f, lowest %.3f m, over the box top %.4f m" % (label, r_["ended"], res[label]["stretch"], res[label]["low"], res[label]["top"] - 0.4))
    d0 = res["default"]
    check("default fabric: drapes over the box and rests on it", d0["rest"] and 0.0 < d0["top"] - 0.4 < 0.006 and d0["low"] < 0.3, "lowest %.3f" % d0["low"])
    check("softer Stretch: stretched more", res["soft stretch"]["stretch"] > d0["stretch"] + 0.05, "%.3f vs %.3f" % (res["soft stretch"]["stretch"], d0["stretch"]))
    check("more Density: heavier, stretched more", res["dense"]["stretch"] > d0["stretch"] + 0.003, "%.4f vs %.4f" % (res["dense"]["stretch"], d0["stretch"]))
    check("stiffer Bending: the cloth stands out from the box", res["stiff bending"]["low"] > d0["low"] + 0.02, "lowest %.3f vs %.3f m" % (res["stiff bending"]["low"], d0["low"]))
    check("Avatar-Cloth Collision off: it falls through the box", res["avatar off"]["low"] < -0.5 and res["avatar off"]["top"] < 0.0, "lowest %.3f m" % res["avatar off"]["low"])

# ==== static and kinetic friction on a slope
if "friction" in want:
    print("== friction: a 20 cm square on a tilted plane")

    def slope(deg, frames, **s):
        t = math.radians(deg)
        d, n, z = np.array([math.cos(t), -math.sin(t), 0.0]), np.array([math.sin(t), math.cos(t), 0.0]), np.array([0.0, 0.0, 1.0])
        bodyP = np.array([-1.5 * d - 0.5 * z, 1.5 * d - 0.5 * z, 1.5 * d + 0.5 * z, -1.5 * d + 0.5 * z])
        bodytris = houdini_order(bodyP, [(0, 1, 2), (0, 2, 3)], lambda m: np.tile(n, (len(m), 1)))
        P, tris, uv = grid(21, 21, 0.01, -0.6 * d - 0.1 * d - 0.1 * z + (D["skinoffset"] + 0.0005) * n, d, z)
        info = model(P, tris, uv, bodyP, bodytris, ground=0, **s)
        r_ = du.run(info, frames=frames)
        moved = float(((r_["P"].astype(float) - P) @ d).mean())
        off = float(((r_["P"].astype(float) - P) @ n).mean())
        print("%d deg %s: %s; slid %.4f m down, %.4f m off the plane" % (deg, s, r_["ended"], moved, off))
        return moved, ready(r_["ready"]), "(at rest)" in r_["ended"]

    hold, g1, held = slope(20, 90, staticfriction=0.6, kineticfriction=0.2)
    slide, g2, _ = slope(20, 90, staticfriction=0.2, kineticfriction=0.2)
    tan20 = math.tan(math.radians(20))
    check("mixed friction values (sqrt of fabric x avatar)", g1["mu"] == (round(math.sqrt(0.45 * 0.6), 3), round(math.sqrt(0.45 * 0.2), 3)), str(g1["mu"]))
    check("20 deg, static %.2f / kinetic %.2f (tan 20 = %.2f): static friction holds it" % (g1["mu"][0], g1["mu"][1], tan20), g1["mu"][0] > tan20 > g1["mu"][1] and abs(hold) < 0.001
          and held, "slid %.4f m, %s" % (hold, "at rest" if held else "not at rest"))
    check("20 deg, static = kinetic %.2f: it slides" % g2["mu"][0], g2["mu"][0] < tan20 and slide > 0.1, "slid %.4f m" % slide)
    fhold = slope(20, 90, staticfriction=1.0, kineticfriction=1.0, fabricfriction=1.0)[0]
    fslide = slope(20, 90, staticfriction=1.0, kineticfriction=1.0, fabricfriction=0.05)[0]
    check("the fabric's Friction mixes in: 1.0 holds, 0.05 slides", abs(fhold) < 0.001 and fslide > 0.1, "%.4f / %.4f m" % (fhold, fslide))
    low = slope(35, 45, staticfriction=0.2, kineticfriction=0.2)[0]
    high = slope(35, 45, staticfriction=0.5, kineticfriction=0.5)[0]
    breakaway = slope(35, 45, staticfriction=0.6, kineticfriction=0.2)[0]
    a_low, a_high = math.sin(math.radians(35)) - math.sqrt(0.45 * 0.2) * math.cos(math.radians(35)), math.sin(math.radians(35)) - math.sqrt(0.45 * 0.5) * math.cos(math.radians(35))
    check("35 deg: higher kinetic friction slides less far, about as Coulomb's law says", high > 0.02 and abs(low / high - a_low / a_high) < 0.15 * a_low / a_high,
          "%.4f vs %.4f m, ratio %.2f (Coulomb %.2f)" % (low, high, low / max(high, 1e-9), a_low / a_high))
    check("35 deg, static 0.52 below tan 35 = 0.70: it breaks away and slides at the kinetic friction", abs(breakaway - low) < 0.05 * low,
          "%.4f m (kinetic alone %.4f m)" % (breakaway, low))

# ==== air damping
if "air" in want:
    print("== air damping: free fall")
    bodyP, bodytris = box((5.0, 0.0, 5.0), (5.1, 0.1, 5.1))
    cloth = grid(11, 11, 0.02, (-0.1, 1.0, -0.1), (1, 0, 0), (0, 0, 1))
    F = 30
    drops = {}
    for c in (0.0, 4.0):
        info = model(*cloth, bodyP, bodytris, ground=0, avatarcollide=0, airdamping=c)
        r_ = du.run(info, frames=F)
        drops[c] = float((cloth[0][:, 1] - r_["P"][:, 1]).mean())
    t, g = F * D["timestep"], -D["gravity"]

    def fall(c):
        return 0.5 * g * t * t if c < 1e-9 else g / c * (t - (1 - math.exp(-c * t)) / c)
    lo, hi = 0.0, 10.0                                     # the solver's own damping, from the undamped fall
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if fall(mid) > drops[0.0] else (lo, mid)
    c0 = (lo + hi) / 2
    print("fell %.4f m undamped (no damping at all: %.4f; the solver's own %.3f /s), %.4f m with Air Damping 4 (predicted %.4f)" % (
        drops[0.0], fall(0.0), c0, drops[4.0], fall(c0 + 4.0)))
    check("Air Damping 4 slows the fall as e^-4t", abs(drops[4.0] - fall(c0 + 4.0)) < 0.03 * fall(c0 + 4.0) and drops[4.0] < 0.8 * drops[0.0],
          "%.4f vs %.4f m" % (drops[4.0], fall(c0 + 4.0)))

# ==== per-panel Particle Distance and collision thickness
if "panels" in want:
    print("== panels: Particle Distance and collision thickness per panel")
    r = gt.make_chain(workspace=False)
    sim, pat, mesh = hou.node(r["shape"]), hou.node(r["pattern"] + "/garment_pattern"), hou.node(r["mesh"])
    check("panels inherit by default", gp.panel_properties(pat, "front") == {"pdist": None, "cthick": None})
    gp.set_panel_properties(pat, "front", pdist=0.00001)
    lo_ = gp.panel_properties(pat, "front")["pdist"]
    gp.set_panel_properties(pat, "front", pdist=5.0)
    hi_ = gp.panel_properties(pat, "front")["pdist"]
    check("Particle Distance held to MD's 0.8 - 700 mm", abs(lo_ - 0.0008) < 1e-9 and abs(hi_ - 0.7) < 1e-7, "%s %s" % (lo_, hi_))   # (float32 attributes)
    pat.parm("proppanel").set("back"); pat.parm("proppanel").pressButton()
    pat.parm("ppdist").set(0.03); pat.parm("ppdist").pressButton()
    gp.set_panel_properties(pat, "front", pdist=0.015)
    check("the panel parameters store per panel", np.isclose(gp.panel_properties(pat, "back")["pdist"], 0.03) and np.isclose(gp.panel_properties(pat, "front")["pdist"], 0.015),
          str((gp.panel_properties(pat, "front"), gp.panel_properties(pat, "back"))))
    geo = sim.node("cloth_triangles").geometry()
    uv = np.array(geo.pointFloatAttribValues("pattern"), dtype=float).reshape(-1, 3)[:, :2]
    patch = np.array(geo.pointStringAttribValues("patch"))
    tris = np.array([[v.point().number() for v in p.vertices()] for p in geo.prims()])
    el = np.linalg.norm(uv[tris] - uv[np.roll(tris, 1, axis=1)], axis=2)
    med = {n: float(np.median(el[patch[tris[:, 0]] == n])) for n in ("front", "back")}
    print("median pattern edge: front %.4f m, back %.4f m; Garment Mesh Edge Length %.3f" % (med["front"], med["back"], mesh.evalParm("edgelen")))
    check("each panel meshed at its own Particle Distance", abs(med["front"] - 0.015) < 0.004 and abs(med["back"] - 0.03) < 0.007 and med["back"] > 1.6 * med["front"], str(med))
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    check("15 mm and 30 mm panels sewn: seam point pairs", len(info["pairs"]) > 20, "%d pairs" % len(info["pairs"]))
    info, P, hdr, ended = du.solve_until_rest(sim, frames=1200)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check("15 mm / 30 mm drape: at rest, seams closed within 2 mm", "(at rest)" in ended and m["gap"] <= GAP and m["inside"] == 0,
          "%s; widest %.4f m, %d inside, stretch %.2f" % (ended, m["gap"], m["inside"], m["stretch"]))
    gp.set_panel_properties(pat, "back", pdist=0)
    geo = sim.node("cloth_triangles").geometry()
    uv = np.array(geo.pointFloatAttribValues("pattern"), dtype=float).reshape(-1, 3)[:, :2]
    patch = np.array(geo.pointStringAttribValues("patch"))
    tris = np.array([[v.point().number() for v in p.vertices()] for p in geo.prims()])
    el = np.linalg.norm(uv[tris] - uv[np.roll(tris, 1, axis=1)], axis=2)
    check("back to inherited: Edge Length again", abs(float(np.median(el[patch[tris[:, 0]] == "back"])) - mesh.evalParm("edgelen")) < 0.008)
    gp.set_panel_properties(pat, "front", pdist=0, cthick=0.004)
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    th = {n: np.unique(info["thickness"][info["patch"] == n]) for n in ("front", "back")}
    check("collision thickness per panel: the panel's points carry its own, the rest Garment Sim's", np.allclose(th["front"], 0.004) and np.allclose(th["back"], D["thickness"]),
          str(th))
    got = ready(du.run(info, frames=1)["ready"])
    check("the solver gets the thickness per point", got is not None and got["thick"] == (D["thickness"], 0.004), str(got and got["thick"]))

# ==== layers: thickness per point in Cloth Against Cloth
if "layers" in want:
    print("== layers: two squares on the ground, Cloth Against Cloth")
    bodyP, bodytris = box((5.0, 0.0, 5.0), (5.1, 0.1, 5.1))
    a = grid(21, 21, 0.01, (-0.1, 0.006, -0.1), (1, 0, 0), (0, 0, 1))
    b = grid(21, 21, 0.01, (-0.1, 0.02, -0.1), (1, 0, 0), (0, 0, 1))
    P = np.r_[a[0], b[0]]
    tris = np.r_[a[1], b[1] + len(a[0])]
    uv = np.r_[a[2], b[2] + (0.5, 0.0)]
    n = len(a[0])
    inner = np.flatnonzero((np.abs(a[0][:, 0]) < 0.07) & (np.abs(a[0][:, 2]) < 0.07))
    gaps = {}
    for top in (D["thickness"], 0.004):
        th = np.r_[np.full(n, D["thickness"]), np.full(n, top)]
        info = model(P, tris, uv, bodyP, bodytris, thickness=th, avatarcollide=0, selfcollide=1, groundheight=0.0)
        r_ = du.run(info, frames=900)
        Q = r_["P"].astype(float)
        gaps[top] = float(np.median(Q[n + inner, 1] - Q[inner, 1]))
        print("upper layer %.4f m a side: %s; layers %.4f m apart (thickness %.4f), lower layer %.4f m over the ground, %d tangles" % (
            top, r_["ended"], gaps[top], D["thickness"] + top, float(np.median(Q[inner, 1])), du.intersections(Q, info)))
        check("layers %.1f mm: at rest" % (top * 1000), "(at rest)" in r_["ended"], r_["ended"])
        check("layers %.1f mm: apart by the two thicknesses" % (top * 1000), abs(gaps[top] - (D["thickness"] + top)) < 0.0008, "%.4f m" % gaps[top])
    check("the thicker side's points keep the layers further apart", abs((gaps[0.004] - gaps[D["thickness"]]) - (0.004 - D["thickness"])) < 0.0008,
          "%.4f m more" % (gaps[0.004] - gaps[D["thickness"]]))

# ==== Fabric List: per-panel fabrics simulated at once
FABRICS_LINE = re.compile(r"(\S+) (\d+) triangles, density ([\d.e+-]+) g/m2, stretch ([\d.e+-]+) / ([\d.e+-]+), shear ([\d.e+-]+), "
                          r"bending ([\d.e+-]+) / ([\d.e+-]+), friction ([\d.e+-]+)")


def fabrics_line(out):
    line = next((l for l in out.splitlines() if l.startswith("fabrics: ")), "")
    return {m.group(1): {"tris": int(m.group(2)), "density": float(m.group(3)), "stretch": (float(m.group(4)), float(m.group(5))),
                         "shear": float(m.group(6)), "friction": float(m.group(9))} for m in FABRICS_LINE.finditer(line[len("fabrics: "):])}


def panel_stretch(info, P, name):
    """Median and 95th percentile of the edge length / pattern length of the panel's triangles."""
    t = info["tris"][info["patch"][info["tris"][:, 0]] == name]
    rest = np.linalg.norm(info["uv"][t] - info["uv"][np.roll(t, 1, axis=1)], axis=2)
    r = (np.linalg.norm(P[t] - P[np.roll(t, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)).ravel()
    return float(np.median(r)), float(np.percentile(r, 95))


if "list" in want:
    print("== list: Fabric List")
    r = gt.make_chain(workspace=False)
    sim, pat, mesh = hou.node(r["shape"]), hou.node(r["pattern"] + "/garment_pattern"), hou.node(r["mesh"])
    check("a new garment has Default_Fabric alone, its panels on it", gs.fabric_names(sim) == [gl.DEFAULT_FABRIC]
          and gp.panel_fabric(pat, "front") == gp.panel_fabric(pat, "back") == gl.DEFAULT_FABRIC)
    stiff = {"stretchweft": 3000.0, "stretchwarp": 3000.0, "shear": 300.0, "bendweft": 1.0e-4, "bendwarp": 1.0e-4, "density": 250.0}
    soft = {"stretchweft": 6.0, "stretchwarp": 6.0, "shear": 0.6, "bendweft": 1.0e-6, "bendwarp": 1.0e-6, "density": 450.0}
    a = gs.add_fabric(sim, "Stiff", **stiff)
    b = gs.add_fabric(sim, "Stretchy", **soft)
    c = gs.add_fabric(sim)
    check("Add Fabric: named, unique, Default_Fabric's values unless given", (a, b) == ("Stiff", "Stretchy") and c == "Fabric_1"
          and abs(sim.evalParm("fdensity3") - sim.evalParm("density")) < 1e-9 and abs(sim.evalParm("fstretchweft1") - 3000.0) < 1e-9, str(gs.fabric_names(sim)))
    sim.parm("fdensity3").set(999.0)
    sim.parm("freset3").pressButton()
    check("a row's Reset: its values back to the defaults, its name kept", abs(sim.evalParm("fdensity3") - D["density"]) < 1e-9 and sim.evalParm("fname3") == "Fabric_1")
    gp.set_panel_fabric(pat, "back", "Fabric_1")
    moved = gs.delete_fabric(sim, "Fabric_1")
    check("Delete: the row goes, its panels back to Default_Fabric", gs.fabric_names(sim) == [gl.DEFAULT_FABRIC, "Stiff", "Stretchy"] and moved == ["back"]
          and gp.panel_fabric(pat, "back") == gl.DEFAULT_FABRIC, "%s %s" % (gs.fabric_names(sim), moved))
    hou.undos.performUndo()
    check("Delete is one undo step", "Fabric_1" in gs.fabric_names(sim) and gp.panel_fabric(pat, "back") == "Fabric_1", str(gs.fabric_names(sim)))
    gs.delete_fabric(sim, "Fabric_1")
    pat.parm("proppanel").set("front"); pat.parm("proppanel").pressButton()
    pat.parm("pfabric").set("Stiff"); pat.parm("pfabric").pressButton()
    gp.set_panel_fabric(pat, "back", "Stretchy")
    check("Garment Pattern's Fabric parameter sets the chosen panel's fabric; the menu lists the Fabric List",
          gp.panel_fabric(pat, "front") == "Stiff" and [x for x in pat.parm("pfabric").menuItems()] == [gl.DEFAULT_FABRIC, "Stiff", "Stretchy"],
          str(pat.parm("pfabric").menuItems()))
    geo = mesh.geometry()
    pf = dict(zip(geo.primStringAttribValues("panel"), geo.primStringAttribValues("fabric"))) if geo.findPrimAttrib("fabric") else {}
    patch = np.array(geo.pointStringAttribValues("patch"))
    fab = np.array(geo.pointStringAttribValues("fabric"))
    check("the mesh's points carry their panel's fabric", set(fab[patch == "front"]) == {"Stiff"} and set(fab[patch == "back"]) == {"Stretchy"},
          "%s / %s" % (set(fab[patch == "front"]), set(fab[patch == "back"])))
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    names = [f["name"] for f in info["fabrics"]]
    tri_names = np.array(names)[info["tri_fabric"]]
    tri_patch = info["patch"][info["tris"][:, 0]]
    check("each triangle gets its panel's fabric row", set(tri_names[tri_patch == "front"]) == {"Stiff"} and set(tri_names[tri_patch == "back"]) == {"Stretchy"})
    check("Collision Thickness per point from its fabric", np.allclose(info["thickness"], D["thickness"]))

    def drape(front, back):
        gp.set_panel_fabric(pat, "front", front); gp.set_panel_fabric(pat, "back", back)
        info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
        r_ = du.run(info, frames=1500)
        P = r_["P"].astype(float)
        m = du.measure(info, P, sim.node("body_triangles").geometry())
        st = {n: panel_stretch(info, P, n) for n in ("front", "back")}
        print("front %s, back %s: %s; stretch median / 95%%: front %.3f / %.3f, back %.3f / %.3f; seams %.4f m, %d inside" % (
            front, back, r_["ended"], st["front"][0], st["front"][1], st["back"][0], st["back"][1], m["gap"], m["inside"]))
        return r_, st, m
    r1, st1, m1 = drape("Stiff", "Stretchy")
    fl = fabrics_line(r1["out"])
    print("solver: " + str(fl))
    check("the solver gets both fabrics with their values and triangle counts", set(fl) == {gl.DEFAULT_FABRIC, "Stiff", "Stretchy"}
          and fl["Stiff"]["stretch"] == (3000.0, 3000.0) and fl["Stretchy"]["stretch"] == (6.0, 6.0) and fl["Stiff"]["density"] == 250.0
          and fl["Stretchy"]["density"] == 450.0 and fl["Stiff"]["tris"] > 0 and fl["Stretchy"]["tris"] > 0 and fl[gl.DEFAULT_FABRIC]["tris"] == 0, str(fl))
    r2, st2, m2 = drape("Stretchy", "Stiff")
    for label, rr, m in (("stiff front, stretchy back", r1, m1), ("stretchy front, stiff back", r2, m2)):
        check("%s: at rest, seams closed" % label, "(at rest)" in rr["ended"] and m["gap"] <= GAP, "%s; %.4f m" % (rr["ended"], m["gap"]))
    check("one garment, two fabrics at once: the stiff panel stretches less than the stretchy one in the same drape",
          st1["front"][1] < st1["back"][1] - 0.02 and st2["back"][1] < st2["front"][1] - 0.02,
          "front/back 95%%: %.3f/%.3f, swapped %.3f/%.3f" % (st1["front"][1], st1["back"][1], st2["front"][1], st2["back"][1]))
    check("swapping the fabrics swaps the stretch: each panel follows its own fabric",
          st2["front"][1] > st1["front"][1] + 0.02 and st1["back"][1] > st2["back"][1] + 0.02)

    print("== list: two squares on one 20 degree slope, fabric Friction 1.0 and 0.05")
    t = math.radians(20)
    d, nn, z = np.array([math.cos(t), -math.sin(t), 0.0]), np.array([math.sin(t), math.cos(t), 0.0]), np.array([0.0, 0.0, 1.0])
    bodyP = np.array([-1.5 * d - 0.5 * z, 1.5 * d - 0.5 * z, 1.5 * d + 0.5 * z, -1.5 * d + 0.5 * z])
    bodytris = houdini_order(bodyP, [(0, 1, 2), (0, 2, 3)], lambda m: np.tile(nn, (len(m), 1)))
    sq = [grid(21, 21, 0.01, -0.7 * d + dz * z + (D["skinoffset"] + 0.0005) * nn, d, z) for dz in (-0.3, 0.1)]
    P = np.r_[sq[0][0], sq[1][0]]
    tris = np.r_[sq[0][1], sq[1][1] + len(sq[0][0])]
    uv = np.r_[sq[0][2], sq[1][2] + (0.5, 0.0)]
    info = model(P, tris, uv, bodyP, bodytris, ground=0, staticfriction=1.0, kineticfriction=1.0)
    n0 = len(sq[0][0])
    row = [D[k] for k in gl.FABRIC]
    table = np.array([row, row, row], dtype=np.float32)
    table[1, gl.FABRIC.index("fabricfriction")], table[2, gl.FABRIC.index("fabricfriction")] = 1.0, 0.05
    info.update(fabrics=[{"name": gl.DEFAULT_FABRIC}, {"name": "Grippy"}, {"name": "Slick"}], fabric_table=table,
                point_fabric=np.r_[np.full(n0, 1), np.full(len(P) - n0, 2)].astype(np.int32),
                tri_fabric=np.r_[np.full(len(sq[0][1]), 1), np.full(len(sq[1][1]), 2)].astype(np.int32))
    r_ = du.run(info, frames=90)
    slid = (r_["P"].astype(float) - P) @ d
    grip, slick = float(slid[:n0].mean()), float(slid[n0:].mean())
    print("%s; Grippy slid %.4f m, Slick %.4f m; %s" % (r_["ended"], grip, slick, fabrics_line(r_["out"])))
    check("one model, two fabric Frictions at once: the grippy square holds, the slick one slides", abs(grip) < 0.001 and slick > 0.1,
          "%.4f / %.4f m" % (grip, slick))

# ==== Cloth Against Cloth at rest
if "self" in want:
    print("== self: Cloth Against Cloth comes to rest")
    r = gt.make_chain(workspace=False)
    sim = hou.node(r["shape"])
    hou.node(r["garment"] + "/body_placeholder").parmTuple("t").set((10.0, 0.0, 0.0))
    sim.parm("selfcollide").set(1)
    for label, height in (("launched from 30 cm onto the ground", 0.3), ("gently onto the ground", -0.05)):
        sim.parm("groundheight").set(height)
        info, P, hdr, ended = du.solve_until_rest(sim, frames=1500)
        gap = float(np.linalg.norm(P[info["pairs"][:, 0]] - P[info["pairs"][:, 1]], axis=1).max())
        tangles = du.intersections(P.astype(float), info)
        low = float(P[:, 1].min()) - height
        check("Cloth Against Cloth, %s: at rest" % label, "(at rest)" in ended, ended)
        check("Cloth Against Cloth, %s: seams closed, on the ground" % label, gap <= GAP and abs(low - D["skinoffset"]) < 0.002,
              "widest %.4f m, lowest %.4f m over the ground" % (gap, low))
        print("edges through a face of the same garment (crumpled folds tighter than the mesh): %d" % tangles)
    if not os.path.exists(du.AVATAR):
        print("== self, tshirt: skipped, no avatar at %s" % du.AVATAR)
    else:
        t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
        sim = hou.node(t["shape"])
        sim.parm("selfcollide").set(1)
        info, P, hdr, ended = du.solve_until_rest(sim, frames=1500)
        m = du.measure(info, P, sim.node("body_triangles").geometry())
        tangles = du.intersections(P.astype(float), info)
        check("Cloth Against Cloth, tshirt: at rest", "(at rest)" in ended, ended)
        check("Cloth Against Cloth, tshirt: seams closed, none inside the body, not torn",
              m["gap"] <= GAP and m["inside"] == 0 and m["stretch"] <= 1.6,
              "widest %.4f m, %d inside, stretch %.2f, nearest %.4f m" % (m["gap"], m["inside"], m["stretch"], m["nearest"]))
        print("edges through a face of the same garment: %d" % tangles)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
