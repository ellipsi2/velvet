"""Probe A: which native nodes exist in this Houdini, their parm names, and what Vellum Drape / Vellum Brush contain.
Run: hython a_inventory.py"""
import hou, re
print("VERSION", hou.applicationVersionString(), hou.licenseCategory())
T = hou.sopNodeTypeCategory().nodeTypes()
obj = hou.node("/obj").createNode("geo", "probe")


def newest(base):
    hits = [k for k in T if k == base or k.startswith(base + "::")]
    return sorted(hits, key=lambda k: [float(x) if x.replace(".", "").isdigit() else 0 for x in k.split("::")[1:]] or [0])[-1] if hits else None


WANT = {
    "curve": "", "resample": "seg|length|edge|last|curveu|ptdist|treat|method|measure|allequal",
    "mirror": "", "transformpieces": "", "bend": "", "clip": "", "polycut": "", "knife": "",
    "quadremesh": "", "pointdeform": "", "vellumpack": "", "vellumunpack": "", "grouprename": "",
    "sort": "ptsort|primsort|pointattrib|primattrib", "fuse": "dist|tol|snap|consol|usedist|query",
    "convert": "totype|fromtype|lod", "carve": "", "polypath": "", "ends": "", "measure": "measure|attrib",
    "matchsize": "", "attribinterpolate": "", "pointweld": "", "uvlayout": "pack|scale|target",
    "planarpleat": "", "polyextrude": "dist|outputback|outputside|split", "subdivide": "iter|algor",
    "attribtransfer": "", "groupsfromname": "", "name": "", "blast": "group|negate|grouptype",
    "foreach": "", "block_begin": "", "block_end": "", "edit": "", "xform": "group|grouptype",
    "objectmerge": "objpath|xformtype", "connectivity": "", "polydoctor": "", "reverse": "",
    "vellumconstraintproperty": "", "bonecapturebiharmonic": "", "captureattribunpack": "",
}
for base, pat in WANT.items():
    name = newest(base)
    if not name:
        print("MISSING", base)
        continue
    n = obj.createNode(name)
    parms = [p.name() for p in n.parms() if not p.name().startswith("folder") and re.search(pat, p.name())]
    print("NODE %-26s state=%-22s in=%d out=%d parms=%s" % (
        name, T[name].defaultState() or "-", T[name].maxNumInputs(), T[name].maxNumOutputs(), parms[:45]))

for t in ("vellumdrape", "vellumbrush", "vellumpostprocess"):
    n = obj.createNode(t)
    try:
        n.cook(force=True)
    except Exception as e:
        print(t, "cook without input:", str(e).strip().splitlines()[-1][:120])
    for m in ("syncDelayedDefinition",):
        if hasattr(n, m):
            try:
                getattr(n, m)()
            except Exception as e:
                print(t, m, "failed", e)
    kids = n.allSubChildren()
    types = {}
    for c in kids:
        types[c.type().name()] = types.get(c.type().name(), 0) + 1
    print("INSIDE", t, "children", len(kids), dict(sorted(types.items())))
    for c in kids:
        if c.type().category().name() == "Dop" and c.type().name().startswith("vellum"):
            print("   dop", c.path().replace(n.path(), ""), c.type().name())
        if c.type().name() in ("vellumconstraints", "vellumsolver", "solver", "opencl", "dopnet", "vellumsolver-minimal"):
            ct = c.parm("constrainttype").eval() if c.parm("constrainttype") else ""
            print("   sop", c.path().replace(n.path(), ""), c.type().name(), ct)
