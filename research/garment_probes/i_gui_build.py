"""GUI checks, part 1: build the designed layout in the OPEN Houdini session (two objects joined by an Object Merge).

Used from the live session:  exec(open(".../i_gui_build.py").read()); build(edgelen=0.03)
Reuses the Chain class of d_design.py.  /obj/pattern: outlines .. flat mesh.  /obj/garment: cloth .. drape .. OUT."""
import os, hou

HERE_GUI = "J:/Dev/velvet/research/garment_probes"


def _defs():
    old = os.environ.get("SECTIONS")
    os.environ["SECTIONS"] = "__none__"
    try:
        src = open(HERE_GUI + "/d_design.py", encoding="utf-8").read().replace("os.path.abspath(__file__)", repr(HERE_GUI + "/d_design.py"))
        ns = {}
        exec(compile(src, "d_design.py", "exec"), ns)
    finally:
        if old is None:
            os.environ.pop("SECTIONS", None)
        else:
            os.environ["SECTIONS"] = old
    return ns


def build(edgelen=0.03, slots=16, suffix=""):
    ns = _defs()
    ns["EDGELEN"] = edgelen
    ch = ns["Chain"]("pattern" + suffix, HERE_GUI + "/outlines.bgeo.sc", ns["ANCHORS"])
    pat, flat = ch.obj, ch.flat
    for n in (ch.drape, ch.arranged, pat.node("place_front"), ch.vc, ch.body):     # the simulation half goes to its own object
        n.destroy()
    flat.setDisplayFlag(True); flat.setRenderFlag(True)
    pat.layoutChildren()

    sim = hou.node("/obj").createNode("geo", "garment" + suffix)
    om = sim.createNode("object_merge", "from_pattern"); om.parm("objpath1").set(flat.path())
    vc = sim.createNode("vellumconstraints", "cloth"); vc.setInput(0, om); vc.parm("constrainttype").set("cloth")
    xf = sim.createNode("xform", "place_front"); xf.setInput(0, vc, 0); xf.parm("grouptype").set("prims"); xf.parm("group").set("@panel=front"); xf.parmTuple("t").set((0, 0, 0.2))
    xb = sim.createNode("xform", "place_back"); xb.setInput(0, xf); xb.parm("grouptype").set("prims"); xb.parm("group").set("@panel=back"); xb.parmTuple("t").set((-0.7, 0, -0.2))
    body = sim.createNode("sphere", "body")
    body.parm("type").set(ns["tok"](body.parm("type"), "polymesh", "poly"))
    body.parmTuple("rad").set(ns["RAD"]); body.parmTuple("t").set(ns["C"]); body.parm("rows").set(40); body.parm("cols").set(40)
    dr = sim.createNode("vellumdrape", "drape"); dr.setInput(0, xb); dr.setInput(1, vc, 1); dr.setInput(2, body)
    dr.parm("doweld").set(1); dr.parm("numseam").set(slots)
    for i in range(1, slots + 1):
        dr.parm("seam_group%d" % i).set('`details("../%s", "seam%d_a")`' % (om.name(), i - 1))
        dr.parm("seam_target%d" % i).set('`details("../%s", "seam%d_b")`' % (om.name(), i - 1))
        dr.parm("seam_enable%d" % i).setExpression('%d <= detail("../%s", "numseams", 0)' % (i, om.name()))
    out = sim.createNode("null", "OUT"); out.setInput(0, dr, 0)
    out.setDisplayFlag(True); out.setRenderFlag(True)
    sim.layoutChildren()
    hou.node("/obj").layoutChildren()
    return {"pattern": pat.path(), "garment": sim.path(), "points": len(flat.geometry().points()), "errors": [n.path() for n in list(pat.children()) + list(sim.children()) if n.errors()]}


def seam_gap(geo, om_geo):
    gaps = []
    for i in range(om_geo.attribValue("numseams")):
        A = geo.findPointGroup(om_geo.attribValue("seam%d_a" % i)).points()
        B = geo.findPointGroup(om_geo.attribValue("seam%d_b" % i)).points()
        gaps.append(max((a.position() - b.position()).length() for a, b in zip(A, B)))
    return max(gaps)
