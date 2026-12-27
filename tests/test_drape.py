"""Headless drape of the Garment Chain starter garment (hython with the repo package, the Newton environment and a GPU).

Two bodies: the chain's placeholder ellipsoid (closed) and the reference avatar's skin (open at the neck and wrists:
Newton tells inside from outside by the face normals there, so a wrong winding shows only on it).  The avatar case is
skipped when its FBX is not on this machine (drape_util.AVATAR, or VELVET_AVATAR).  The solver process runs until the
cloth first rests and the last frame is checked: seam gap, edge length against the pattern, points inside the body.
The solver step time is reported; plan 1.5's floor is not measured yet.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_drape.py   (exit code 1 when a check fails)
Reference: research/garment_probes/zo_sim.out section 1 (ellipsoid), za_avatar.out (avatar)."""
import os, sys
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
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
    print("solver step (last frame) %.1f ms" % (hdr[2] / 1000))


r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
drape("ellipsoid", sim)

skin = du.avatar_skin(hou.node(r["garment"]))
if skin is None:
    print("== avatar: skipped, no file at %s" % du.AVATAR)
else:
    sim.setInput(1, skin)
    # the panels centred on the avatar, top edge at its shoulders (y 1.08), 0.2 m in front of and behind it (za_avatar.py)
    hou.node(r["garment"] + "/place_front").parmTuple("t").set((-0.25, 0.48, 0.2))
    hou.node(r["garment"] + "/place_back").parmTuple("t").set((-0.95, 0.48, -0.2))
    drape("avatar", sim)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
