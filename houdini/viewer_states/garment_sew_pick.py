"""Viewer state of the Garment Sew asset (a file state, registered from HOUDINI_PATH/viewer_states).

The two sewing tools of Marvelous Designer's 2D window, as its manual describes them (plan 5.3, section "MD"):

  Segment Sewing (key N, the tool on entry)
    - The edge under the pointer is outlined in white.
    - Click an edge: it is the first half of the seam.  A notch marks the end the click was nearer to.
    - Move over the edge to sew it to: the notch of that edge follows the pointer to the nearer end, dotted lines
      join the ends that will meet, and "difference (first length / second length)" in mm is written next to the
      pointer (blue, red above one inch).  Crossed dotted lines = the seam would be twisted.  Click to sew.
      Colours, notch position (a fifth from the end) and the text are as seen in MD 2026.1 (md_observed.out).
    - Esc forgets the first half.  An edge that is already sewn turns red: one seam per edge.
    - Fed by a Garment Pattern node, the seam is stored by the ids of its two edges (it stays on them when the
      outline is edited), and the keys of the pattern tools (A Z H S X V C) go to that node's tool.
  Edit Sewing (key B)
    - Click a sewn edge: the seam is selected (both halves yellow, dotted lines between them).
    - Del removes it, Ctrl+B reverses it (the notch of the second half moves to its other end).
  Right mouse button: the same commands as a menu (a right click on a sewn edge selects that seam first), plus
  Check Sewing Length (seams whose halves differ by more than 5 mm are drawn thick red), Simulate and Snap to Pattern.
  Snap to Pattern (MD's 2D Environment setting; the toggle of the Garment Pattern node that feeds this one, else of
    this tool): the pointer lands on the nearest end or middle of an edge (of any panel) within a few pixels, else on
    the nearest place of a line; a pink diamond marks it.  On an end the notch goes to exactly that end of that edge;
    where two edges meet at a corner, the edge under the pointer is meant.  The first edge picked does not snap the
    second pick.
  Garment view: every seam, and the seam being made, is drawn as lines between the points of the garment that will
  meet (a sewn and simulated seam has no length left to show).  While the cloth solver of the Garment Sim node runs,
  the garment pulls a new seam together at once; Enter, the menu's Simulate or the node's Drape Again button starts it.

A seam is stored as before (Seams multiparm: panel name + position inside the panel's bounding box); the position
is a quarter of the way along the edge from the notch end, so the direction rule of Garment Sew (which half of the
edge the position is in) cannot flip when the outline is edited later."""
import time

import hou
import numpy as np

NAME = "garment_sew_pick"
MENU = "garment_sew_menu"
INCH, CHECK = 0.0254, 0.005                   # length difference shown in red while sewing / flagged by Check Sewing Length
SEAM_COLORS = ((1.0, 0.45, 0.45), (1.0, 0.55, 0.1), (0.45, 0.9, 0.3), (0.95, 0.4, 0.85),
               (0.3, 0.5, 1.0), (1.0, 0.9, 0.2), (0.2, 0.9, 0.75), (0.75, 0.5, 1.0))
GUIDES = (  # key, colour, width, dotted; drawn in this order
    ("edges", (0.95, 0.95, 0.95), 2.0, False),    # every edge
    ("long", (1.0, 0.15, 0.1), 9.0, False),       # Check Sewing Length
    ("notch", (1.0, 1.0, 1.0), 3.0, False),       # the end of each half that meets the same end of the other half
    ("hover", (0.2, 1.0, 1.0), 7.0, False),       # the edge under the pointer (cyan, as in MD)
    ("first", (0.2, 1.0, 1.0), 6.0, False),       # the first half of the seam being made, and the notches of both halves
    ("selected", (1.0, 0.95, 0.2), 7.0, False),   # the seam selected with Edit Sewing
    ("bad", (1.0, 0.15, 0.1), 7.0, False),        # an edge that cannot be sewn
    ("link", (0.2, 1.0, 1.0), 2.0, True),         # which ends meet
    ("snap", (1.0, 0.3, 0.85), 2.0, False),       # where Snap to Pattern put the pointer
)
TOOLS = (("sew", "Segment Sewing"), ("edit", "Edit Sewing"))
SNAP = 10.0                                   # pixels within which Snap to Pattern takes an end or middle of an edge
SAMPLES = 16                                  # lines drawn per seam in the garment view
GUIDES_3D = (("seams", (0.55, 0.75, 1.0)), ("preview", (0.2, 1.0, 1.0)))   # every seam of the node / the seam being made
SIMULATE = "The garment view shows the seam as lines; Drape Again on the node (or Enter, or right mouse button > Simulate) starts the cloth solver"
LIVE = "The cloth solver is running: the garment view follows"
PATTERN_KEYS = {"a": "move", "z": "edit", "h": "polygon", "s": "rect", "x": "addpoint", "v": "curve", "c": "bend"}   # tools of garment_pattern_edit


def _pos(prim, u):
    return prim.positionAtInterior(min(1.0, max(0.0, u)), 0)


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([tuple(float(c) for c in q) for q in pts]):
            poly.addVertex(p)
    return g


def _subset(geo, numbers):
    g = hou.Geometry()
    if geo is not None and numbers:
        keep = set(numbers)
        g.merge(geo)
        g.deletePrims([p for p in g.prims() if p.number() not in keep])
    return g


def _hint():
    """What a seam edit needs to show on the garment: nothing while a Garment Sim node is simulated."""
    try:
        import garment_shape
        return LIVE if garment_shape.session() is not None else SIMULATE
    except Exception:
        return SIMULATE


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.tool, self.check = None, "sew", False
        self.first, self.hover, self.selected, self.bad = None, None, None, None   # (prim, end) x2, seam index, prim
        self.seams, self.seam_of, self.text = [], {}, None
        self.acted, self.drag_end, self.cooks = 0.0, 0.0, -1   # times of the last click acted on / last drag end
        self.view_type = None                              # viewport type to restore on exit, if this tool changed it
        self.guides = {}
        lines = [(k, c, w, d) for k, c, w, d in GUIDES]
        lines[1:1] = [("seam%d" % i, c, 4.0, False) for i, c in enumerate(SEAM_COLORS)]   # each seam in its own colour
        for key, color, width, dotted in lines:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            params = {"color1": hou.Vector4(color + (1.0,)), "line_width": width}
            if dotted:
                params["style"] = hou.drawableGeometryLineStyle.Dash1
            d.setParams(params)
            self.guides[key] = d
        self.label = hou.TextDrawable(scene_viewer, state_name + "_label")
        self.label.show(True)
        self.guides3d, self.lookup, self.preview, self.timer = {}, {}, None, None   # the garment view: drawables, pattern -> 3D, seam being made
        self.garments = None                               # paths of the garment objects made from this node
        self.snap_at, self.snap_local = None, False         # where Snap to Pattern put the pointer; its toggle without a Garment Pattern node

    def _log(self, *what):
        """Trace of what this tool saw, kept in the session so a failed click can be read afterwards:
        hou.session._garment_sew_trace."""
        trace = getattr(hou.session, "_garment_sew_trace", None)
        if trace is None:
            trace = hou.session._garment_sew_trace = []
        trace.append((self.scene_viewer.name(),) + what)
        del trace[:-200]

    # ---- lifecycle
    def onEnter(self, kwargs):
        self._start(kwargs["node"], "onEnter")

    def onGenerate(self, kwargs):
        # entered by name (the node's Pick Seams button calls setCurrentState): in a pinned viewer the current node is
        # the display node, so the button passes the node in a session variable
        node = hou.node(getattr(hou.session, "_garment_sew_node", "") or "") or self.scene_viewer.currentNode()
        self._start(node if node is not None and node.type().name() == "garment_sew" else None, "onGenerate")

    def _start(self, node, how):
        self.node, self.tool, self.garments = node, "sew", None
        self.first, self.hover, self.selected, self.bad, self.text = None, None, None, None, None
        self._log(how, node.path() if node else None)
        self._front_view()
        self._refresh()
        if self.timer is None and node is not None:         # the garment moves while it is simulated: keep the 3D lines on it
            from PySide6 import QtCore
            self.timer = QtCore.QTimer()
            self.timer.setInterval(250)
            self.timer.timeout.connect(self._tick_3d)
            self.timer.start()
        if node is None:
            self._say("No Garment Sew node", "select a Garment Sew node and press its Pick Seams button")
        else:
            import garment_pattern
            self._tool(garment_pattern.asked_tool("_garment_sew_tool") or "sew")   # B in the pattern tool asks for Edit Sewing

    def onResume(self, kwargs):
        self._log("onResume")
        self._refresh()

    def onInterrupt(self, kwargs):
        self._log("onInterrupt")
        if self.hover is not None or self.text is not None:
            self.hover, self.text = None, None
            self._dynamic()

    def onExit(self, kwargs):
        self._log("onExit")
        for d in self.guides.values():
            d.show(False)
        self.label.show(False)
        if self.timer is not None:
            self.timer.stop()
            self.timer = None
        for d in self.guides3d.values():
            d.show(False)
            d.enable(False)
        self.guides3d = {}
        if self.view_type is not None:
            self.scene_viewer.curViewport().changeType(self.view_type)
            self._others(1)
            self.view_type = None

    def _others(self, mode):
        """Show (1) or hide (0) the other objects in this viewer (HOM has no call for it)."""
        hou.hscript("vieweroption -a %d %s.%s.world" % (mode, hou.ui.curDesktop().name(), self.scene_viewer.name()))

    def _front_view(self):
        """The pattern lies in the XY plane: look at it from the front with the other objects hidden while picking, and
        put both back on exit.  A viewer that is already a front view (the pattern side of a two-view layout) is left
        alone."""
        vp, geo = self.scene_viewer.curViewport(), self._edges()
        if geo is None or vp.type() == hou.geometryViewportType.Front:
            return
        self.view_type = vp.type()
        vp.changeType(hou.geometryViewportType.Front)
        self._others(0)
        self.scene_viewer.curViewport().frameBoundingBox(geo.boundingBox())

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        for d in self.guides.values():
            d.draw(handle)
        if self.text is not None:
            text, color, at = self.text
            text = "<font size=5><b>%s</b></font>" % text
            width = self.label.size(text)[0]
            x = at[0] + 18 if at[0] + 18 + width < self.scene_viewer.curViewport().size()[2] else at[0] - 18 - width   # stay inside the view
            self.label.draw(handle, {"text": text, "color1": hou.Color(color), "translate": hou.Vector3(x, at[1] + 14, 0)})

    # ---- mouse
    def onMouseEvent(self, kwargs):
        ui_event = kwargs["ui_event"]
        reason = ui_event.reason()
        if self.node is not None and self.node.cookCount() != self.cooks:
            self._refresh()                                # the seams changed outside this tool (undo, edits in the parameter pane)
        if reason == hou.uiEventReason.Located:            # pointer moved, no button
            hit = self._hit(ui_event)
            hover = (hit[0].number(), 0 if hit[1] < 0.5 else 1) if hit else None
            moved = hover != self.hover
            self.hover = hover
            if moved:
                if self.bad is not None and (hover is None or hover[0] != self.bad):
                    self.bad = None
                self._dynamic(ui_event)
            return False
        now = time.monotonic()
        self._log("mouse", str(reason))
        # A real click arrives as Picked alone, a press that moves as Start, Active, Changed.  Act once per click:
        # not on a Picked that closes a press already acted on, and not twice within a double click.
        if reason == hou.uiEventReason.Changed:
            self.drag_end = now
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        if now - self.acted < 0.3 or (reason == hou.uiEventReason.Picked and now - self.drag_end < 0.3):
            return False
        self.acted = now
        if self.node is None:
            self._say("No Garment Sew node", "select a Garment Sew node and press its Pick Seams button")
            return False
        hit = self._hit(ui_event)
        self._log("hit", None if hit is None else (hit[0].attribValue("panel"), hit[0].attribValue("edge"), round(hit[1], 3)))
        self.bad = None
        if hit is None:
            if self._edges() is None or self._edges().findPrimAttrib("edge") is None:
                self._say("No edges", "connect the output of Garment Pattern to this node first")
            else:
                self.first, self.selected = None, None
                self._say("No edge there", "click on an edge of a panel")
            self._dynamic(ui_event)
            return False
        prim, end = hit[0], 0 if hit[1] < 0.5 else 1
        seam = self.seam_of.get(prim.number(), -1)
        if self.tool == "edit":
            self._click_edit(seam)
        elif seam >= 0:
            self.first, self.bad = None, prim.number()
            self._say("Already sewn", "this edge is already in seam %d (one seam per edge).  B: Edit Sewing selects, reverses or deletes it" % (seam + 1))
        else:
            self._click_sew(prim, end)
        self._dynamic(ui_event)
        return True

    def _click_sew(self, prim, end):
        hou.session._garment_edit_at = time.perf_counter()   # garment_shape reports the time from here to the seam closing
        pick = (prim.number(), end)
        if self.first is None:
            self.first = pick
            self._say("Now the other edge", "%s edge %d: move over the edge to sew it to (the notch follows the pointer), then click.  Esc cancels"
                      % (prim.attribValue("panel"), prim.attribValue("edge")))
            return
        if pick[0] == self.first[0]:
            self.first = None
            self._say("Same edge: cancelled", "that is the same edge: the pick was cancelled")
            return
        geo, node = self._edges(), self.node
        sides = [(geo.prim(n).attribValue("panel"), self._rel(geo.prim(n), e)) for n, e in (self.first, pick)]
        with hou.undos.group("Garment Sew: add seam"):
            n = node.parm("seams").eval() + 1
            node.parm("seams").set(n)
            for side, (panel, rel) in zip("ab", sides):
                node.parm("panel%s%d" % (side, n)).set(panel); node.parmTuple("pos%s%d" % (side, n)).set(rel)
            if geo.findPrimAttrib("edgeid") is not None:   # a Garment Pattern node: the seam names its edges
                ids = [geo.prim(num).attribValue("edgeid") for num, _ in (self.first, pick)]
                if all(i >= 0 and len(geo.globPrims("@edgeid=%d" % i)) == 1 for i in ids):   # not pieces of a cut edge: those share an id
                    node.parm("edgea%d" % n).set(ids[0]); node.parm("edgeb%d" % n).set(ids[1])
                    node.parm("flip%d" % n).set(self.first[1] != pick[1])
            mirrored = self._mirror_seams()
        self.first = None
        self._refresh()
        self._say("Sewn" if _hint() is LIVE else "Sewn: Drape Again", "seam %d: %s <-> %s%s.  %s" % (
            n, sides[0][0], sides[1][0], " (and its mirror image: Linked Editing with Sewing)" if mirrored else "", _hint()))

    def _mirror_seams(self):
        """Panels with a symmetric link with sewing (the pattern tool's Linked Editing) get the mirror image of a new
        seam too.  -> seams added."""
        import garment_pattern
        pat = self._pattern()
        return garment_pattern.mirror_seams(self.node, garment_pattern.load(pat)[0]) if pat is not None else 0

    def _click_edit(self, seam):
        if seam < 0:
            self.selected = None
            self._say("Not sewn", "this edge is not sewn.  N: Segment Sewing sews it")
            return
        self.selected = seam
        s = self.seams[seam]
        self._say("Seam %d selected" % (seam + 1), "seam %d (%s <-> %s, %.1f and %.1f cm).  Del deletes it, Ctrl+B reverses it; right mouse button: menu"
                  % (seam + 1, s["panels"][0], s["panels"][1], s["len"][0] * 100, s["len"][1] * 100))

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        self._log("key", key)
        if key == "n":
            self._tool("sew")
        elif key == "b":
            self._tool("edit")
        elif key in ("del", "delete", "backspace"):       # always taken: Houdini's own Del would delete the selected node
            if self.selected is not None:
                self._delete()
            else:
                self._say("No seam selected", "B: Edit Sewing, then click a sewn edge to select its seam")
        elif key == "ctrl+b" and self.selected is not None:
            self._reverse()
        elif key in ("esc", "escape") and self.first is not None:
            self.first = None
            self._say("Cancelled", "the first edge was forgotten")
            self._dynamic()
        elif key in ("enter", "return"):
            self._simulate()
        elif key in PATTERN_KEYS and self._pattern() is not None:
            import hdefereval, garment_pattern                 # leave this state after the handler returns
            hdefereval.executeDeferred(garment_pattern.edit, self._pattern(), PATTERN_KEYS[key])
        else:
            return False
        return True

    def _pattern(self):
        import garment_pattern
        return garment_pattern.upstream(self.node) if self.node is not None else None

    def onMenuPreOpen(self, kwargs):
        try:
            if kwargs["menu"] == MENU:
                seam = self.seam_of.get(self.hover[0], -1) if self.hover is not None else -1
                if seam >= 0:                              # a right click on a sewn edge is about that seam
                    self.tool, self.first, self.selected = "edit", None, seam
                    self._dynamic()
                for item in ("reverse", "delete"):
                    kwargs["menu_item_states"][item]["enable"] = self.selected is not None
                kwargs["menu_item_states"]["check"]["value"] = self.check
                kwargs["menu_item_states"]["snappattern"]["value"] = self._snap_on()
            elif kwargs["menu"] == "tool":
                kwargs["menu_states"]["value"] = self.tool
        except Exception as e:
            self._log("menu failed", repr(e))

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        self._log("menu", item, kwargs.get(item))
        if item == "tool":
            v = kwargs.get("tool")
            self._tool(TOOLS[v][0] if isinstance(v, int) else v)
        elif item == "reverse" and self.selected is not None:
            self._reverse()
        elif item == "delete" and self.selected is not None:
            self._delete()
        elif item == "check":
            self.check = bool(kwargs.get("check", not self.check))
            self._refresh()
            flagged = sum(1 for s in self.seams if abs(s["len"][0] - s["len"][1]) > CHECK)
            self._say(("%d seams differ" % flagged) if self.check else "Check off",
                      "Check Sewing Length: %d of %d seams differ by more than 5 mm (thick red)" % (flagged, len(self.seams)) if self.check else "Check Sewing Length is off")
        elif item == "snappattern":
            self._set_snap(bool(kwargs.get("snappattern", not self._snap_on())))
        elif item == "drape":
            self._simulate()
        elif item == "restart":
            self._simulate(restart=True)

    def _snap_on(self):
        pat = self._pattern()
        return bool(pat.evalParm("snappattern")) if pat is not None and pat.parm("snappattern") is not None else self.snap_local

    def _set_snap(self, on):
        """Snap to Pattern of the menu: the toggle of the Garment Pattern node (shared with the pattern tool)."""
        pat = self._pattern()
        if pat is not None and pat.parm("snappattern") is not None:
            with hou.undos.group("Garment Sew: Snap to Pattern"):
                pat.parm("snappattern").set(int(on))
        else:
            self.snap_local = on
        self._say("Snap to Pattern %s" % ("on" if on else "off"))
        self._dynamic()

    def _tool(self, tool):
        if tool not in dict(TOOLS):
            return
        self.tool, self.first, self.bad = tool, None, None
        if tool == "sew":
            self.selected = None
            self._say("Segment Sewing", "Segment Sewing: click an edge, then the edge to sew it to")
        else:
            self._say("Edit Sewing", "Edit Sewing: click a sewn edge to select its seam.  Del deletes it, Ctrl+B reverses it")
        self._dynamic()

    def _delete(self):
        hou.session._garment_edit_at = time.perf_counter()
        n = self.selected + 1
        import garment_pattern
        pat = self._pattern()
        mirror = garment_pattern.mirror_of_seam(self.node, garment_pattern.load(pat)[0], self.selected) if pat is not None else None
        with hou.undos.group("Garment Sew: delete seam"):
            for i in sorted({self.selected} | ({mirror} if mirror is not None else set()), reverse=True):   # its mirror image goes with it
                self.node.parm("seams").removeMultiParmInstance(i)
        self.selected = None
        self._refresh()
        self._say("Seam %d deleted" % n, "seam %d deleted.  %s" % (n, _hint()))

    def _reverse(self):
        """The second half's notch goes to its other end: store its position a quarter from that end."""
        s, n = self.seams[self.selected], self.selected + 1
        prim = self._edges().prim(s["prims"][1])
        with hou.undos.group("Garment Sew: reverse seam"):
            self.node.parmTuple("posb%d" % n).set(self._rel(prim, 1 - s["ends"][1]))
            if self.node.parm("edgea%d" % n).eval() >= 0 and self.node.parm("edgeb%d" % n).eval() >= 0:
                self.node.parm("flip%d" % n).set(not self.node.parm("flip%d" % n).eval())
        self._refresh()
        self._say("Seam %d reversed" % n, "seam %d reversed.  %s" % (n, _hint()))

    def _simulate(self, restart=False):
        """Simulate the garment with the current seams (continuing from its present shape where the chain allows it).
        Not done after every edit: MD does not simulate while sewing either; the seams show at once as lines in the
        garment view."""
        try:
            import garment_tools
            garment_tools.drape(self.node, restart=restart)
            if _hint() is not LIVE:                         # a Garment Sim node answers by itself
                self._say("Simulating...", "simulating the garment; the status line says how long it took")
        except Exception as e:
            self._log("drape failed", repr(e))

    # ---- the garment view: lines between the points of each seam that will meet, as MD draws them in its 3D window
    def _garment_views(self):
        if self.garments is None:                          # found once per entry: the search walks the whole dependency graph (0.17 s)
            try:
                import garment_tools
                self.garments = {d.parent().path() for d in garment_tools._sims_of(self.node)} if self.node is not None else set()
            except Exception:
                self.garments = set()
        return [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer and p.name() != self.scene_viewer.name()
                and p.pwd().path() in self.garments]

    @staticmethod
    def _shown(viewer):
        disp = viewer.pwd().displayNode()
        return disp, (disp.path(), disp.cookCount(), hou.frame())

    def _to_3d(self, viewer, samples):
        """Positions on the garment that `viewer` shows of points given in pattern space (nearest point of the garment
        by its pattern position), or None."""
        disp, key = self._shown(viewer)
        # Never make the garment cook from here: the viewer cooks it, and a second request that lands inside that
        # cook (Houdini handles timers and the pointer while it cooks) makes it fail: the garment vanishes, or the
        # drape stops.  While it needs a cook the lines stay on the last positions read.
        if self.lookup.get(viewer.name(), (None,))[0] != key and not disp.needsToCook():
            geo = disp.geometry()
            # where each point of the garment lies in the pattern: Garment Mesh writes it to `pattern`
            if geo is None or geo.findPointAttrib("pattern") is None or not len(geo.points()):
                self.lookup[viewer.name()] = (key, None, None)
            else:
                self.lookup[viewer.name()] = (key, np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3),
                                              np.array(geo.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2])
        _, P, Q = self.lookup.get(viewer.name(), (None, None, None))
        if P is None:
            return None
        S = np.array([(q[0], q[1]) for q in samples])
        return P[((Q[None, :, :] - S[:, None, :]) ** 2).sum(2).argmin(1)]

    @staticmethod
    def _fan(a, enda, b, endb):
        us = [k / (SAMPLES - 1.0) for k in range(SAMPLES)]
        return [_pos(a, u if enda == 0 else 1 - u) for u in us] + [_pos(b, u if endb == 0 else 1 - u) for u in us]

    def _guides_3d(self):
        src = self._edges()
        # a seam that is already welded gives stubs of about one mesh edge (its points lie in one panel's pattern): not drawn
        short = 2.0 * self.node.parm("edgelen").eval() if self.node is not None else 0.0
        fans = {"seams": [], "preview": []}
        if src is not None:
            fans["seams"] = [self._fan(src.prim(s["prims"][0]), s["ends"][0], src.prim(s["prims"][1]), s["ends"][1]) for s in self.seams if s is not None]
            if self.preview is not None:
                a, enda, b, endb = self.preview
                fans["preview"] = [self._fan(src.prim(a), enda, src.prim(b), endb)]
        for viewer in self._garment_views():
            for key, color in GUIDES_3D:
                lines = []
                for fan in fans[key]:
                    pts = self._to_3d(viewer, fan)
                    if pts is not None:
                        gaps = np.linalg.norm(pts[:SAMPLES] - pts[SAMPLES:], axis=1)
                        if gaps.max() > short:
                            lines += [(pts[k], pts[SAMPLES + k]) for k in range(SAMPLES) if gaps[k] > 1e-4]
                d = self.guides3d.get((viewer.name(), key))
                if d is None:
                    d = self.guides3d[(viewer.name(), key)] = hou.SimpleDrawable(viewer, hou.Geometry(), "%s_%s_%s" % (self.state_name, viewer.name(), key))
                    d.setDisplayMode(hou.drawableDisplayMode.WireframeMode)
                    d.setWireframeColor(hou.Color(color))
                    d.setXray(True)
                    d.enable(True)
                g = _lines(lines)
                g.addAttrib(hou.attribType.Prim, "Cd", color)   # the wireframe colour alone came out black and white
                d.setGeometry(g)
                d.show(bool(lines))
            viewer.curViewport().draw()

    def _tick_3d(self):
        try:
            if any(self.lookup.get(v.name(), (None,))[0] != self._shown(v)[1] and not self._shown(v)[0].needsToCook() for v in self._garment_views()):
                self._guides_3d()
        except Exception as e:                             # a deleted node or a closed viewer must not raise from a timer
            self._log("3d guides failed", repr(e))

    # ---- geometry
    def _edges(self):
        src = self.node.inputs()[0] if self.node is not None and self.node.inputs() else None
        return None if src is None else src.geometry()

    def _box(self, panel):
        box = self._edges().primBoundingBox("@panel=%s" % panel)
        return box.minvec(), box.sizevec()

    def _rel(self, prim, end):
        """What a seam side stores: the point a quarter of the way from `end`, relative to the panel's bounding box."""
        anchor = _pos(prim, 0.25 if end == 0 else 0.75)
        mn, size = self._box(prim.attribValue("panel"))
        return tuple(round((anchor[i] - mn[i]) / size[i], 4) if size[i] > 1e-9 else 0.0 for i in range(2))

    def _hit(self, ui_event):
        """(edge prim, position along it 0..1) under the pointer, or None."""
        geo = self._edges()
        if geo is None or not geo.prims() or geo.findPrimAttrib("panel") is None or geo.findPrimAttrib("edge") is None:
            return None
        origin, direction = ui_event.ray()
        if abs(direction[2]) < 1e-6:
            return None
        pos = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)   # the pattern plane
        prim, u, v = geo.nearestPrim(pos)[:3]
        u = u / max(1, len(prim.vertices()) - 1)           # nearestPrim gives u in vertex units on a polyline
        self.snap_at = None
        if (prim.positionAtInterior(u, 0) - pos).length() > 0.05 * geo.boundingBox().sizevec().length():
            return None                                    # empty space
        if self._snap_on():
            prim, u, self.snap_at = self._snap(geo, pos, prim, u)
        return prim, u

    def _snap(self, geo, pos, prim, u):
        """Snap to Pattern: (edge, position along it, point) of the end or middle of an edge nearest to pos within SNAP
        pixels (where two edges meet, the one under the pointer), else the nearest place on the edge under the pointer.
        The first half of the seam being made is left out."""
        vp = self.scene_viewer.curViewport()
        r = SNAP / max((vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length(), 1e-6)
        best = None
        for p in geo.prims():
            if self.first is not None and p.number() == self.first[0]:
                continue
            for t in (0.0, 0.5, 1.0):
                q = _pos(p, t)
                d = (q - pos).length()
                key = (round(d, 9), p.number() != prim.number())
                if d <= r and (best is None or key < best[0]):
                    best = (key, p, t, q)
        if best is not None:
            return best[1], best[2], best[3]
        return prim, u, prim.positionAtInterior(u, 0)

    def _notch(self, prim, end):
        geo = self._edges()
        u = 0.2 if end == 0 else 0.8                      # where MD puts it: a fifth of the way from the end
        p, t = _pos(prim, u), _pos(prim, u + 0.02) - _pos(prim, u - 0.02)
        n = hou.Vector3(-t[1], t[0], 0)
        n = n.normalized() * 0.02 * geo.boundingBox().sizevec().length() if n.length() > 1e-9 else hou.Vector3(0, 0, 0)
        return [p - n, p + n]

    def _links(self, a, enda, b, endb):
        return [[_pos(a, enda), _pos(b, endb)], [_pos(a, 1 - enda), _pos(b, 1 - endb)]]

    # ---- feedback
    def _refresh(self):
        """Everything that depends on the node's seams, then the pointer-dependent part."""
        src, out, node = self._edges(), self.node.geometry() if self.node is not None else None, self.node
        self.seams, self.seam_of = [], {}
        if src is not None and out is not None and out.findPrimAttrib("seam") is not None and len(out.prims()) == len(src.prims()):
            sides = {}
            entry = "seamidx" if out.findPrimAttrib("seamidx") is not None else "seam"   # the entry of Seams it came from
            for p in out.prims():                          # the output has one prim per input edge, in the same order
                s = p.attribValue(entry)
                if s >= 0:
                    sides.setdefault(s, {})[p.attribValue("seamside")] = (p.number(), p.attribValue("rev"))
            for s in range(node.parm("seams").eval()):
                if set(sides.get(s, {})) != {0, 1}:
                    self.seams.append(None)                # a seam the node could not make (its error says why)
                    continue
                (a, _), (b, rev) = sides[s][0], sides[s][1]
                pa = src.prim(a)
                mn, size = self._box(node.parm("panela%d" % (s + 1)).eval())
                rel = node.parmTuple("posa%d" % (s + 1)).eval()
                anchor = hou.Vector3(mn[0] + rel[0] * size[0], mn[1] + rel[1] * size[1], 0)
                enda = 0 if (_pos(pa, 0.25) - anchor).length() <= (_pos(pa, 0.75) - anchor).length() else 1
                self.seams.append({"prims": (a, b), "ends": (enda, enda ^ (1 if rev else 0)),
                                   "panels": (pa.attribValue("panel"), src.prim(b).attribValue("panel")),
                                   "len": (pa.intrinsicValue("measuredperimeter"), src.prim(b).intrinsicValue("measuredperimeter"))})
                self.seam_of[a] = self.seam_of[b] = s
        if self.selected is not None and (self.selected >= len(self.seams) or self.seams[self.selected] is None):
            self.selected = None
        made = [(i, s) for i, s in enumerate(self.seams) if s is not None]
        shown = {"edges": _subset(src, [p.number() for p in src.prims()] if src is not None else []),
                 "long": _subset(src, [n for i, s in made if self.check and abs(s["len"][0] - s["len"][1]) > CHECK for n in s["prims"]]),
                 "notch": _lines([self._notch(src.prim(n), e) for i, s in made for n, e in zip(s["prims"], s["ends"])])}
        for k in range(len(SEAM_COLORS)):
            shown["seam%d" % k] = _subset(src, [n for i, s in made if i % len(SEAM_COLORS) == k for n in s["prims"]])
        self._show(shown)
        self.cooks = self.node.cookCount() if self.node is not None else -1
        self._dynamic()

    def _dynamic(self, ui_event=None):
        src = self._edges()
        hover = src.prim(self.hover[0]) if src is not None and self.hover is not None and self.hover[0] < len(src.prims()) else None
        first = src.prim(self.first[0]) if src is not None and self.first is not None and self.first[0] < len(src.prims()) else None
        notches, links, selected, self.text = [], [], [], None
        free = hover is not None and self.tool == "sew" and hover.number() not in self.seam_of and (first is None or hover.number() != first.number())
        if first is not None:
            notches.append(self._notch(first, self.first[1]))
        if free:                                           # MD shows the notch and the lengths before the first click too
            notches.append(self._notch(hover, self.hover[1]))
            la = first.intrinsicValue("measuredperimeter") if first is not None else hover.intrinsicValue("measuredperimeter")
            lb = hover.intrinsicValue("measuredperimeter") if first is not None else 0.0
            if first is not None:
                links = self._links(first, self.first[1], hover, self.hover[1])
            if ui_event is not None:
                origin, direction = ui_event.ray()         # next to the pointer: where its ray meets the pattern plane
                at = tuple(self.scene_viewer.curViewport().mapToScreen(
                    hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)))
                # MD's format, in mm: difference (first length / second length); blue up to one inch, then red
                self.text = ("%.1f (%.1f / %.1f)" % (abs(la - lb) * 1000, la * 1000, lb * 1000),
                             (0.35, 0.65, 1.0) if abs(la - lb) <= INCH else (1.0, 0.25, 0.2), at)
        if self.selected is not None and self.selected < len(self.seams) and self.seams[self.selected] is not None:
            s = self.seams[self.selected]
            selected = list(s["prims"])
            links = self._links(src.prim(s["prims"][0]), s["ends"][0], src.prim(s["prims"][1]), s["ends"][1])
        self.preview = (first.number(), self.first[1], hover.number(), self.hover[1]) if first is not None and free else None
        try:
            self._guides_3d()
        except Exception as e:
            self._log("3d guides failed", repr(e))
        mark = []
        if self.snap_at is not None and self.hover is not None:   # a small diamond where the pointer snapped
            vp = self.scene_viewer.curViewport()
            k = 5.0 / max((vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length(), 1e-6)
            c = self.snap_at
            mark = [[c + hou.Vector3(k, 0, 0), c + hou.Vector3(0, k, 0), c + hou.Vector3(-k, 0, 0), c + hou.Vector3(0, -k, 0), c + hou.Vector3(k, 0, 0)]]
        self._show({"snap": _lines(mark),
                    "hover": _subset(src, [hover.number()] if hover is not None else []),
                    "first": _lines(notches) if first is None else self._merge(_subset(src, [first.number()]), _lines(notches)),
                    "selected": _subset(src, selected),
                    "bad": _subset(src, [self.bad] if self.bad is not None else []),
                    "link": _lines(links)})
        self.scene_viewer.curViewport().draw()

    @staticmethod
    def _merge(a, b):
        a.merge(b)
        return a

    def _show(self, shown):
        for key, g in shown.items():
            self.guides[key].setGeometry(g)
            self.guides[key].show(len(g.prims()) > 0)

    def _say(self, short, detail=None):
        """Answer in the viewport (large, fades) and in the prompt line (small, stays)."""
        self.scene_viewer.flashMessage("SOP_planarpatchfromcurves", short, 4.0)
        self.scene_viewer.setPromptMessage("Garment Sew: " + (detail or short))


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Garment Sew", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon("SOP_planarpatchfromcurves")
    menu = hou.ViewerStateMenu(MENU, "Garment Sew")
    menu.addRadioStrip("tool", "Tool", "sew")
    menu.addRadioStripItem("tool", "sew", "Segment Sewing (N)")
    menu.addRadioStripItem("tool", "edit", "Edit Sewing (B)")
    menu.addSeparator()
    menu.addActionItem("reverse", "Reverse Sewing (Ctrl+B)")
    menu.addActionItem("delete", "Delete Sewing (Del)")
    menu.addSeparator()
    menu.addToggleItem("check", "Check Sewing Length", False)
    menu.addToggleItem("snappattern", "Snap to Pattern", False)
    menu.addActionItem("drape", "Simulate (Enter)")
    menu.addActionItem("restart", "Simulate from Flat Panels")
    template.bindMenu(menu)
    return template
