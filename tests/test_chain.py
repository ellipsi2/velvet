"""Headless check of the garment chain that the Garment Chain shelf tool builds (hython with the repo package).

It checks what the Houdini side builds and hands to the cloth solver, without running the solver: the node types,
a chain without node errors, the flat panels and seam point pairs against research/garment_probes/zn_panels_1k.npz,
that Simulate writes that model, that Reset 3D Arrangement writes its requests for the running solver, and that Stop
ends the session.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_chain.py   (exit code 1 when a check fails)"""
import os, sys
import numpy as np
import hou
import garment_tools as gt
import garment_shape as gs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = np.load(os.path.join(ROOT, "research", "garment_probes", "zn_panels_1k.npz"))
TYPES = ["garment_arrange", "garment_avatar", "garment_finish", "garment_mesh", "garment_pattern", "garment_sew", "garment_sim"]
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


def errors(obj):
    out = []
    for n in obj.children():
        try:
            n.cook()
        except hou.Error:
            pass
        if n.errors():
            out.append((n.path(), n.errors()))
    return out


gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here
types = sorted(t for t in hou.sopNodeTypeCategory().nodeTypes() if t.startswith("garment_"))
check("node types", types == TYPES, " ".join(types))

r = gt.make_chain(workspace=False)
pat, garment, sim = hou.node(r["pattern"]), hou.node(r["garment"]), hou.node(r["shape"])
check("chain without node errors", not errors(pat) and not errors(garment), repr(errors(pat) + errors(garment)))
check("garment nodes (with the garment view VIEW: Show Garment / Avatar, 3D Surface, Cross Section, TRIM: buttons / topstitches / OBJ trims, MEASURE: garment measures and WIND: wind arrows; Garment Finish)",
      sorted(n.type().name() for n in garment.children()) == sorted(
      ["garment_sim", "garment_finish", "null", "object_merge", "sphere", "xform", "xform", "add", "convertline", "attribwrangle", "switch", "switch", "switch", "merge",
       "python", "python", "null", "null", "null"]),
      " ".join(n.name() + ":" + n.type().name() for n in garment.children()))
check("Garment Sim asks to be simulated", any("Not simulated yet" in w for w in sim.warnings()), repr(sim.warnings()))

info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
check("flat panels", info["P"].shape == REF["vertices"].shape and np.allclose(info["P"], REF["vertices"], atol=1e-5), "%d points" % len(info["P"]))
check("seam point pairs", np.array_equal(info["pairs"], REF["pairs"]), "%d pairs" % len(info["pairs"]))
check("triangles", np.array_equal(info["tris"], REF["indices"]), "%d triangles" % len(info["tris"]))

check("Simulate starts", gs.start(sim) is None and gs.session(sim) is not None)
S = gs.session(sim)
if S is not None:
    model = np.load("%s_0.npz" % S.prefix)
    check("model handed to the solver", np.allclose(model["vertices"], REF["vertices"], atol=1e-5) and np.array_equal(model["indices"], REF["indices"])
          and np.allclose(model["body_vertices"], REF["body_vertices"], atol=1e-5), S.prefix + "_0.npz")
    gs._tick()
    check("a tick while the solver starts", gs.session(sim) is not None and S.error is None)
    idx, pos = gs.reset_targets(sim, ["front"])
    front = np.flatnonzero(np.array(sim.node("cloth_triangles").geometry().pointStringAttribValues("patch")) == "front")
    check("Reset 3D Arrangement (Selected) goes to the running solver", gs.reset_panels(sim, ["front"]) == "solver" and int(S.ctl[5]) == 1, "ctl[5] %d" % S.ctl[5])
    r = np.load(S.prefix + "_reset1.npz")
    check("reset request: the panel's points at their arrangement", int(r["gen"]) == S.gen and np.array_equal(r["idx"], front) and len(front) > 0
          and np.allclose(r["pos"], info["P"][front], atol=1e-6), "%d points" % len(r["idx"]))
    check("Reset 3D Arrangement (All) to the running solver", gs.reset_panels(sim) == "solver" and int(S.ctl[5]) == 2
          and len(np.load(S.prefix + "_reset2.npz")["idx"]) == len(info["P"]))
    gs.stop()
    check("Stop ends the session", gs.session() is None)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
