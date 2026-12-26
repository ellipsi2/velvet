"""GUI checks, part 2: prototype of the Garment Sew viewer state (click an edge, store panel + relative position).

Used from the live session:  exec(open(".../j_sew_state.py").read()); register_sew_state("/obj/pattern/edge_index", "/obj/pattern/sew")
Then viewer.setCurrentState("garment_sew_pick") and click edges in an orthographic view of the pattern (XY plane).
Every click appends one pick to the Sew node's user data "sew_picks"; two picks make one seam."""
import json, hou

SEW_STATE = "garment_sew_pick"
_SEW_CFG = {}


class GarmentSewPick(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name = state_name
        self.scene_viewer = scene_viewer

    def onEnter(self, kwargs):
        self.scene_viewer.setPromptMessage("Sew: click edge A, then edge B. The end nearer to the click is the start.")

    def onMouseEvent(self, kwargs):
        ui_event = kwargs["ui_event"]
        reason = ui_event.reason()
        log = _SEW_CFG.setdefault("log", [])
        if reason != hou.uiEventReason.Located or not log or log[-1] != "Located":
            log.append(str(reason).split(".")[-1])
        # A click arrives as Start / Active / Changed (seen with posted clicks); Picked did not fire. Act on the press.
        if reason != hou.uiEventReason.Start:
            return False
        origin, direction = ui_event.ray()
        pos = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)   # pattern plane
        geo = hou.node(_SEW_CFG["edges"]).geometry()
        prim, u, v = geo.nearestPrim(pos)[:3]
        u = u / max(1, len(prim.vertices()) - 1)          # nearestPrim gives u in vertex units on a polyline; make it 0..1
        hit = prim.positionAtInterior(u, 0)
        panel = prim.attribValue("panel")
        pts = [p.position() for pr in geo.prims() if pr.attribValue("panel") == panel for p in pr.points()]
        mn = [min(p[i] for p in pts) for i in range(2)]
        mx = [max(p[i] for p in pts) for i in range(2)]
        rel = [round((hit[i] - mn[i]) / (mx[i] - mn[i]), 4) for i in range(2)]
        node = hou.node(_SEW_CFG["sew"])
        picks = json.loads(node.userData("sew_picks") or "[]")
        with hou.undos.group("Garment Sew pick"):
            picks.append({"panel": panel, "rel": rel, "edge": prim.attribValue("edge"), "u": round(u, 3), "dist": round((hit - pos).length(), 4)})
            node.setUserData("sew_picks", json.dumps(picks))
        self.scene_viewer.setPromptMessage("Sew: picked %s edge %d (%d pick%s)" % (panel, prim.attribValue("edge"), len(picks), "" if len(picks) == 1 else "s"))
        return True


def register_sew_state(edges_path, sew_path):
    _SEW_CFG.update(edges=edges_path, sew=sew_path)
    if hou.ui.isRegisteredViewerState(SEW_STATE):
        hou.ui.unregisterViewerState(SEW_STATE)
    template = hou.ViewerStateTemplate(SEW_STATE, "Garment Sew Pick", hou.sopNodeTypeCategory())
    template.bindFactory(GarmentSewPick)
    hou.ui.registerViewerState(template)
    hou.node(sew_path).setUserData("sew_picks", "[]")
    return hou.ui.isRegisteredViewerState(SEW_STATE)


def picks_to_anchors(sew_path):
    picks = json.loads(hou.node(sew_path).userData("sew_picks") or "[]")
    return [((a["panel"], tuple(a["rel"])), (b["panel"], tuple(b["rel"]))) for a, b in zip(picks[0::2], picks[1::2])]
