"""Probe: the stage-3 pleated skirt on naked Shinano, closed zipper drape, then the zipper half open (GPU)."""
import sys, time
import numpy as np
import hou
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
import garment_tools, garment_shape as gs, garment_zipper as gz, garment_link as gl

t0 = time.time()
paths = garment_tools.make_chain(workspace=False, garment="skirt", fbx=du.AVATAR, skin=du.SKIN)
sim, sew = hou.node(paths["shape"]), hou.node(paths["sew"])
print("chain %.1f s; sew errors %s warnings %s; mesh %s; sim %s" % (time.time() - t0, sew.errors(), sew.warnings()[:3], hou.node(paths["mesh"]).errors(), sim.errors()))
print("seams", sew.evalParm("seams"), "zippers", gz.zippers_of(sew))
info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
lads = gz.ladders(sim.node("start_from_last").geometry())
print("points %d tris %d pairs %d; ladder %s; zmass %.2f g; arranged y %.3f..%.3f" % (len(info["P"]), len(info["tris"]), len(info["pairs"]),
      {z: (len(L["a"]), round(L["length"], 3)) for z, L in lads.items()}, info["zmass"][:, 1].sum() * 1000, info["P"][:, 1].min(), info["P"][:, 1].max()))
body = sim.node("body_triangles").geometry()
sd0 = du.signed_distance(info["P"].astype(float), body)
print("start: min distance to skin %.4f m, inside %d" % (sd0.min(), (sd0 < 0).sum()))
zid = list(lads)[0]
L = lads[zid]
state = {"closed": None, "open": None, "sent": False}


def on_line(line, prefix, ctl):
    ctl[1] += 1
    if line.startswith("generation") or line.startswith("zipper") or line.startswith("resting") or "seam prop" in line:
        print("   |", line.strip()[:200], flush=True)
    if line.startswith("resting"):
        c = gl.attach(prefix, 0)
        P = c.read() if c is not None else None
        if not state["sent"]:
            state["closed"] = P
            data = gz.load(sim)
            gz.set_props(data, zid, slider=0.5)
            pairs, props, so, zm = gz.live(info["zipper"], data)
            _, _, sewf = gl.control(prefix)
            gl.write_sew(sewf, pairs, 0, props, gl.props_file(prefix), zm, gl.zmass_file(prefix))
            state["sent"] = True
            state["pairs_open"] = pairs
            print("   sent slider 0.5: %d pairs (closed %d)" % (len(pairs), len(info["pairs"])), flush=True)
        else:
            state["open"] = P
            _, tgt, _ = gl.control(prefix)
            gl.send(ctl, tgt, [], [], quit=True)


out = du.run(info, idle=60, on_line=on_line, frames=6000, every=300, until_rest=False)
print("ended:", out["ended"])
for key in ("closed", "open"):
    P = state[key]
    if P is None:
        print(key, "none")
        continue
    P = P.astype(float)
    m = du.measure(dict(info, pairs=info["pairs"] if key == "closed" else state["pairs_open"]), P, body)
    data = gz.load(sim)
    rec = gz.record(data, zid)
    rec["slider"] = 0.0 if key == "closed" else 0.5
    cg, og = gz.open_gap(P, L, rec, gz.style_of(data, rec["style"]))
    print("%s: gap %.2f mm stretch %.2f inside %d deepest %.2f mm; zipper closed gap %.2f mm, open mean gap %.1f mm; y %.3f..%.3f" % (
        key, m["gap"] * 1000, m["stretch"], m["inside"], m["deepest"] * 1000, cg * 1000, og * 1000, P[:, 1].min(), P[:, 1].max()))
import os, tempfile
hou.hipFile.save(os.path.join(tempfile.gettempdir(), "zz_skirt.hiplc").replace("\\", "/"))
print("total %.0f s" % (time.time() - t0))
