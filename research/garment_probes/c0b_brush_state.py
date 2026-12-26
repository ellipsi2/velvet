"""Probe C0b: print the parts of the Vellum Brush viewer state that advance the simulation."""
import hou, re
obj = hou.node("/obj").createNode("geo")
br = obj.createNode("vellumbrush")
src = br.type().definition().sections()["ViewerStateModule"].contents().splitlines()
keys = ("simframe", "def _simulate", "def onMouseEvent", "livesim", "stash", "def _step", "def onTimer", "EventLoopCallback", "def onDraw", "resetall", "def _doSim", "interrupt")
shown = set()
for i, line in enumerate(src):
    if any(k in line for k in keys) and "import" not in line:
        for j in range(max(0, i - 3), min(len(src), i + 6)):
            if j not in shown:
                shown.add(j)
for j in sorted(shown):
    print("%4d %s" % (j + 1, src[j][:150]))
