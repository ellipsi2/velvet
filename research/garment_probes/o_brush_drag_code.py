"""Probe O: how Vellum Brush applies a drag in Damped vs Settle mode (reads the HDA's viewer state module and parm defaults)."""
import hou, re
obj = hou.node("/obj").createNode("geo")
br = obj.createNode("vellumbrush")
print("defaults by mode:")
for base in ("livesim", "timescale", "usegravity", "veldamping", "passes", "niter", "smoothiter"):
    print("  %-11s damped=%s settle=%s" % (base, br.parm(base + "_damped").eval(), br.parm(base + "_settle").eval()))
for n in ("strength", "postframes", "softedge", "radius", "freezeoutside", "mode", "shape"):
    print("  %-11s %s" % (n, br.parm(n).evalAsString()))
src = br.type().definition().sections()["ViewerStateModule"].contents().splitlines()
print("state module lines", len(src))
for i, line in enumerate(src):
    if re.search(r"simmode|settle|damped|strength|postframes|def onMouseEvent|tickSim\(|dragglobal|cursorpos|hitpts", line) and not line.strip().startswith("#"):
        print("%4d %s" % (i + 1, line[:150]))
