"""Headless drapes (hython with the repo package, the Newton environment and a GPU).

ellipsoid: the Garment Chain starter garment on its placeholder body (closed: Newton tells inside from outside by ray
parity).  tshirt: the stage-1 T-shirt (garment_tools._tshirt) on the reference avatar's skin through Garment Avatar
and Garment Arrange (open at the neck and wrists: Newton uses the face normals there, so a wrong winding shows only
on it); skipped when the avatar's FBX is not on this machine (drape_util.AVATAR, or VELVET_AVATAR).  The solver
process runs until the cloth first rests and the last frame is checked: seam gap, edge length against the pattern,
points inside the body.  The solver step time is reported; plan 1.5's floor is not measured yet.  Reset 3D
Arrangement: a request sent to the running solver puts the left sleeve of the draped T-shirt back at its
arrangement; a second one, while the sleeve moves, puts every point back on the draped shape and the garment stays
put (velocity zero); the T-shirt comes to rest sewn.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_drape.py   (exit code 1 when a check fails)
Reference: research/garment_probes/zo_sim.out section 1 (ellipsoid), zb_tshirt.out (tshirt)."""
import os, re, sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_link as gl
import garment_shape as gs
import drape_util as du

GAP, STRETCH = 0.002, 1.6           # seams within 2 mm (garment_shape's "closed"); sound drapes 1.0 - 1.5, torn ones 9.6 and more
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


def drape(label, sim):
    print("== " + label)
    info, P, hdr, ended = du.solve_until_rest(sim)
    check(label + ": solver came to rest", "(at rest)" in ended, ended)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check(label + ": seams closed", m["gap"] <= GAP, "widest %.4f m of %d point pairs" % (m["gap"], len(info["pairs"])))
    check(label + ": cloth not torn", m["stretch"] <= STRETCH, "edge / pattern length max %.2f" % m["stretch"])
    check(label + ": no points inside the body", m["inside"] == 0, "%d points more than 1 mm inside, deepest %.4f m" % (m["inside"], m["deepest"]))
    check(label + ": garment draped", m["moved"] > 0.1, "frame %d, moved up to %.3f m" % (hdr[1], m["moved"]))
    print("solver step (last frame) %.1f ms, nearest point %.4f m from the body" % (hdr[2] / 1000, m["nearest"]))
    return info, P, m


r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
drape("ellipsoid", sim)

# Ground: the body moved out of the way, the garment falls onto a ground plane above y 0 and stays Skin Offset over it
hou.node(r["garment"] + "/body_placeholder").parmTuple("t").set((10.0, 0.0, 0.0))
sim.parm("groundheight").set(0.3)
info, P, m = drape("ground", sim)
low = float(P[:, 1].min()) - 0.3
check("ground: cloth lies on the ground at Skin Offset", abs(low - sim.evalParm("skinoffset")) < 0.002, "lowest point %.4f m over the ground" % low)

if not os.path.exists(du.AVATAR):
    print("== tshirt: skipped, no avatar at %s" % du.AVATAR)
else:
    t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(t["shape"])
    nodes = [n for n in hou.node(t["garment"]).children() + hou.node(t["pattern"]).children() if n.type().name() != "garment_sim"]
    check("tshirt: chain without node errors or warnings", not any(n.errors() or n.warnings() for n in nodes),
          str([(n.name(), n.errors(), n.warnings()) for n in nodes if n.errors() or n.warnings()]))
    start = sim.node("start_from_last").geometry()
    sd = du.signed_distance(np.array(start.pointFloatAttribValues("P")).reshape(-1, 3), sim.node("body_triangles").geometry())
    check("tshirt: arranged panels start outside the skin", sd.min() > 0.01, "nearest %.3f m" % sd.min())
    info, draped, m = drape("tshirt", sim)
    sim.parm("skinoffset").set(0.012)
    info, P, m = drape("tshirt, Skin Offset 12 mm", sim)
    check("tshirt, Skin Offset 12 mm: nearest point keeps the offset", m["nearest"] > 0.010, "nearest %.4f m" % m["nearest"])
    sim.parm("skinoffset").revertToDefaults()

    # Reset 3D Arrangement in the running solver.  The solver starts from the draped T-shirt (kept, as a session keeps
    # it at rest).  Once it runs, the left sleeve goes back to its arrangement (garment_shape.reset_targets, what
    # Reset 3D Arrangement (Selected) sends); as soon as the solver says it did, while the sleeve flies back to the body,
    # every point is put back on the draped shape.  With zero velocity the garment then stays put; with the sleeve's
    # speed kept it would go on moving
    print("== tshirt, Reset 3D Arrangement while draping")
    kept = hou.Geometry()
    kept.merge(sim.node("start_from_last").geometry())
    kept.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(draped, dtype=np.float32).tobytes(), hou.numericData.Float32)
    sim.parm("shape_kept").set(kept)
    log, sent = [], []

    def on_line(line, prefix, ctl):
        log.append(line)
        if not sent and line.startswith("solver ready"):
            sent.append(gl.write_reset(ctl, prefix, 0, *gs.reset_targets(sim, ["sleeve_l"])))
        elif len(sent) == 1 and line.startswith("reset 1:"):
            sent.append(gl.write_reset(ctl, prefix, 0, np.arange(len(draped)), draped))
    info, P, hdr, ended = du.solve_until_rest(sim, on_line=on_line)
    done = {int(r[0]): (int(r[1]), int(r[2]), float(r[3]), float(r[4])) for r in
            re.findall(r"reset (\d+): (\d+) points of generation 0 at frame (\d+); they had moved ([\d.]+) m in the frame before, ([\d.]+) m from their targets", "".join(log))}
    print("".join(l for l in log if l.startswith("reset ")).strip())
    sleeve = gs.reset_targets(sim, ["sleeve_l"])
    jump = float(np.linalg.norm(draped[sleeve[0]] - sleeve[1], axis=1).max())
    close = 4.0 / 60                                   # garment_link: a seam's rest length shrinks 4 m/s, one frame 1/60 s
    check("Reset 3D Arrangement (Selected) in the solver: the left sleeve put back at its arrangement", sent[:1] == [1] and 1 in done and done[1][0] == len(sleeve[0])
          and done[1][3] < min(jump, close * 1.1),
          "%s points (sleeve_l: %d) moved up to %.3f m to the arrangement; one frame of seams closing later %s m from it" % (
              done.get(1, ("-",))[0], len(sleeve[0]), jump, done.get(1, (0, 0, 0, "-"))[3]))
    check("a reset stops the points: velocity zero", sent == [1, 2] and 2 in done and done[2][0] == len(draped) and done[2][2] > 0.01 and done[2][3] < 0.002,
          "moving %.4f m a frame before, %.4f m from the draped shape one frame after" % (done[2][2], done[2][3]) if 2 in done else str(done))
    check("the solver reports both requests", int(hdr[10]) == 2, "hdr[10] %d" % hdr[10])
    check("tshirt after the resets: solver came to rest", "(at rest)" in ended, ended)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check("tshirt after the resets: seams closed", m["gap"] <= GAP, "widest %.4f m" % m["gap"])
    check("tshirt after the resets: cloth not torn", m["stretch"] <= STRETCH, "edge / pattern length max %.2f" % m["stretch"])
    check("tshirt after the resets: no points inside the body", m["inside"] == 0, "%d points, deepest %.4f m" % (m["inside"], m["deepest"]))

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
