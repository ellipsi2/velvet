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
  Edit Sewing (key B; MD's Select/Move Sewing Lines)
    - Click a sewn edge: the seam is selected (both halves yellow, dotted lines between them).  Shift+click adds or
      removes seams.  Where several sewn edges lie under the pointer (panels on each other), each click at the same
      place takes the next of them; right mouse button > Select Overlapping Sewing lists them.
    - Drag on empty space: a box; on release the seams with a half wholly inside it are selected (Shift: added).
    - Drag a half of a seam onto another free edge: that half moves there (green while over a free edge).  The seam
      keeps its direction (the notch stays at the same end of the half) and its other half; a mirror seam of Linked
      Editing with Sewing moves its half to the mirror image of the new edge, or one is added when it had none.
    - Del removes the selected seams, Ctrl+B reverses them (the notch of the second half moves to its other end).
  Free Sewing (key M): click where a stretch starts on an outline or internal line and where it ends (along the
    outline, round corners the shorter way), then the same on the other side; the blue cross marks where the second
    stretch is as long as the first, and right mouse button > Free Sewing Length... types its length.  Each piece of a
    stretch on one edge is a seam of its own on that stretch (Range A / B of Garment Sew), so only it closes.
  1:N Segment / Free Sewing: Shift+click (Segment Sewing) or Shift on a stretch's end (Free Sewing) keeps the side open
    for more; a click without Shift ends it.  Both sides are cut in proportion to length, one seam a piece.  Delete
    takes the last pick back, Esc forgets them all, Enter sews what is picked.
  Edit Sewing Line Length: drag an end of a selected seam's half along its edge (the lengths show next to it); right
    mouse button > Sewing Line Length... moves it by a distance or gives the half a total length.
  Create Zippers (MD: Zipper; garment_zipper): click where one side of the zipper starts (its bottom) on an outline,
    then where it ends (a click or a double click; Shift keeps the side open for more stretches, on other panels
    too); then the other side the same way, its end snapping to the blue guide point where it is as long as the
    first.  Esc forgets it, Delete takes the last pick back.  Edit Zipper (Edit Sewing): dragging an end of a
    selected zipper's side moves the other side's end with it (the blue guide point shows where), so both stay as
    long.
  Polygon Lasso Selection, Invert Selection, Hide Sewing / Show All Sewing (a hidden seam still sews, it is not drawn
  or picked), Merge (the two panels of the selected seam become one) are in the menu.
  Right mouse button: the same commands as a menu (a right click on a sewn edge selects that seam first), plus
  Check Sewing Length (seams whose halves differ by more than 5 mm are drawn thick red), Simulate and Snap to Pattern.
  Properties... (MD's Property Editor of the selected seams): each seam's panels, the two halves' lengths and their
    difference, and its direction (Reverse); typing on / off for Reverse sets it on all of them.  Select All with Same
    Property: Same Direction (reversed or not) / Same Length Check (the halves within 5 mm of each other, or not).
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
SAME = (("samereverse", "reverse", "Same Direction"), ("samelength", "match", "Same Length Check"))
INCH, CHECK = 0.0254, 0.005                   # length difference shown in red while sewing / flagged by Check Sewing Length
SEAM_COLORS = ((1.0, 0.45, 0.45), (1.0, 0.55, 0.1), (0.45, 0.9, 0.3), (0.95, 0.4, 0.85),
               (0.3, 0.5, 1.0), (1.0, 0.9, 0.2), (0.2, 0.9, 0.75), (0.75, 0.5, 1.0))
GUIDES = (  # key, colour, width, dotted; drawn in this order
    ("edges", (0.95, 0.95, 0.95), 2.0, False),    # every edge
    ("seamoff", (1.0, 1.0, 1.0), 5.0, False),     # inactive seams (Deactivate Sewing Lines): white, not sewn
    ("long", (1.0, 0.15, 0.1), 9.0, False),       # Check Sewing Length
    ("notch", (1.0, 1.0, 1.0), 3.0, False),       # the end of each half that meets the same end of the other half
    ("hover", (0.2, 1.0, 1.0), 7.0, False),       # the edge under the pointer (cyan, as in MD)
    ("first", (0.2, 1.0, 1.0), 6.0, False),       # the first half of the seam being made, and the notches of both halves
    ("selected", (1.0, 0.95, 0.2), 7.0, False),   # the seam selected with Edit Sewing
    ("bad", (1.0, 0.15, 0.1), 7.0, False),        # an edge that cannot be sewn
    ("link", (0.2, 1.0, 1.0), 2.0, True),         # which ends meet
    ("snap", (1.0, 0.3, 0.85), 2.0, False),       # where Snap to Pattern put the pointer
    ("target", (0.3, 1.0, 0.35), 8.0, False),     # the free edge a dragged half of a seam would move to
    ("box", (1.0, 1.0, 1.0), 1.0, True),          # the selection box of Edit Sewing
    ("free", (0.2, 1.0, 1.0), 6.0, False),        # the stretches of Free / 1:N Sewing picked so far
    ("guide", (0.3, 0.55, 1.0), 2.0, True),       # the blue length guide of Free Sewing's second half
    ("lasso", (1.0, 1.0, 1.0), 1.0, True),        # Polygon Lasso Selection
)
PICK = 8.0                                    # pixels: how near a click has to be to a sewn edge to take it
DOUBLE = 0.4                                  # seconds between the two clicks of a double click (Polygon Lasso)
TOOLS = (("sew", "Segment Sewing"), ("free", "Free Sewing"), ("edit", "Edit Sewing"), ("mnsew", "M:N Segment Sewing"), ("mnfree", "M:N Free Sewing"),
         ("pleatsew", "Pleats Sewing"), ("zipper", "Create Zippers"))
MN = ("mnsew", "mnfree")                      # M:N Segment / Free Sewing (garment_pleats.sew_mn): Enter ends M, Enter again sews N
FREE_LIKE = ("free", "mnfree", "pleatsew", "zipper")   # stretches picked by their start and end
GUIDED = ("free", "zipper")                   # the second side's blue guide point: as long as the first
END_PICK = 10.0                               # pixels: a press this near an end of a selected seam drags that end (Edit Sewing Line Length)
SNAP = 10.0                                   # pixels within which Snap to Pattern takes an end or middle of an edge
SAMPLES = 16                                  # lines drawn per seam in the garment view
GUIDES_3D = (("seams", (0.55, 0.75, 1.0)), ("preview", (0.2, 1.0, 1.0)))   # every seam of the node / the seam being made
SIMULATE = "The garment view shows the seam as lines; Drape Again on the node (or Enter, or right mouse button > Simulate) starts the cloth solver"
LIVE = "The cloth solver is running: the garment view follows"
PATTERN_KEYS = {"a": "move", "z": "edit", "h": "polygon", "s": "rect", "x": "addpoint", "v": "curve", "c": "bend"}   # tools of garment_pattern_edit


def _pos(prim, u):
    return prim.positionAtInterior(min(1.0, max(0.0, u)), 0)


def _fracs(prim, fs):
    """Points (hou.Vector3) at fractions fs of the edge's length from its start."""
    import garment_pattern as gp
    P, cum = gp.arc(prim)
    L, out = cum[-1], []
    for f in fs:
        t = min(1.0, max(0.0, f)) * L
        k = 0
        while k < len(P) - 2 and cum[k + 1] < t:
            k += 1
        seg = cum[k + 1] - cum[k] if len(P) > 1 else 0.0
        u = (t - cum[k]) / seg if seg > 0 else 0.0
        out.append(hou.Vector3(P[k][0] + (P[k + 1][0] - P[k][0]) * u, P[k][1] + (P[k + 1][1] - P[k][1]) * u, 0.0) if len(P) > 1 else hou.Vector3(P[0][0], P[0][1], 0))
    return out


def _at(prim, rng, u):
    """The point a fraction u along the stretch rng = (t0, t1) of an edge (u 0: t0; t: fractions of its length)."""
    return _fracs(prim, [rng[0] + (rng[1] - rng[0]) * u])[0]


def _stretch(prim, rng, n=24):
    """Points of the stretch rng of an edge, as a polyline."""
    return _fracs(prim, [rng[0] + (rng[1] - rng[0]) * k / float(n) for k in range(n + 1)])


def _inside(p, poly):
    """Point (x, y) inside the polygon [(x, y), ...] (even-odd)."""
    inside = False
    for j in range(len(poly)):
        a, b = poly[j], poly[(j + 1) % len(poly)]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
    return inside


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
        self.multi, self.drag, self.cycle, self.pointer = set(), None, None, None   # Edit Sewing: selected seams, a drag, overlap cycling
        self.on_edge = {}                                  # edge prim -> [(t0, t1, seam)]: the stretches sewn on it
        self.chain = None                                  # Free / 1:N Sewing being made: {"sides": [[stretches], [..]], "side", "start"}
        self.lasso, self.length_end, self.at = None, None, None   # Polygon Lasso points; the seam end of Sewing Line Length; pointer
        self.presses = (None, None)                        # (time, where) of the press before this one and of this one (double click)
        self.zip_guide = self.zip_guide_at = None          # Edit Zipper: the blue guide point of the other side while an end is dragged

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
        self.multi, self.drag, self.cycle = set(), None, None
        self.chain, self.lasso, self.length_end = None, None, None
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
            moved = hover != self.hover or self.lasso is not None or (self.chain is not None and self.chain["start"] is not None)
            self.hover, self.at = hover, self._to_guide(self._frac(hit) if hit else None)
            if moved:
                if self.bad is not None and (hover is None or hover[0] != self.bad):
                    self.bad = None
                self._dynamic(ui_event)
            return False
        now = time.monotonic()
        self._log("mouse", str(reason))
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):   # (time, where) of this press and the one before
            self.presses = (self.presses[1], (now, self._plane(ui_event)))
        if self.lasso is not None and self.node is not None:
            return self._lasso_event(ui_event, reason, now)
        if self.tool == "edit" and self.node is not None and (self.drag is not None or reason == hou.uiEventReason.Start):
            return self._edit_drag(ui_event, reason)
        if self.tool == "edit" and self.node is not None and reason == hou.uiEventReason.Picked:   # MD: a double click on
            pos = self._plane(ui_event)                    # empty space starts Polygon Lasso there
            prev = self.presses[0]
            if pos is not None and prev is not None and prev[1] is not None and now - prev[0] < DOUBLE and np.hypot(pos[0] - prev[1][0], pos[1] - prev[1][1]) <= self._pick_radius() \
                    and not self._sewn_at(pos):
                self.lasso_start(pos)
                return True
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
        if self.tool == "edit":
            self._click_edit_at(self._plane(ui_event), self._shift(ui_event))
            self._dynamic(ui_event)
            return True
        if hit is None:
            if self._edges() is None or self._edges().findPrimAttrib("edge") is None:
                self._say("No edges", "connect the output of Garment Pattern to this node first")
            else:
                self.first, self.selected = None, None
                self._say("No edge there", "click on an edge of a panel")
            self._dynamic(ui_event)
            return False
        if self.tool in FREE_LIKE:
            self._click_free(hit, self._shift(ui_event) or self.tool in MN)
            self._dynamic(ui_event)
            return True
        prim, end = hit[0], 0 if hit[1] < 0.5 else 1
        seam = self.seam_of.get(prim.number(), -1)
        if seam >= 0:
            self.first, self.bad = None, prim.number()
            self._say("Already sewn", "this edge is already in seam %d (Segment Sewing sews a whole free edge; M: Free Sewing sews the rest).  B: Edit Sewing selects, reverses or deletes it" % (seam + 1))
        elif self._shift(ui_event) or self.chain is not None or self.tool == "mnsew":
            self._click_chain([(prim.number(), 0.0, 1.0) if end == 0 else (prim.number(), 1.0, 0.0)], self._shift(ui_event) or self.tool == "mnsew")
        else:
            self._click_sew(prim, end)
        self._dynamic(ui_event)
        return True

    # ---- Free Sewing and 1:N Segment / Free Sewing (MD): chains of stretches sewn in proportion to length
    def _frac(self, hit):
        """(edge prim number, fraction of its length) of a hit."""
        import garment_pattern as gp
        prim, u = hit
        q = prim.positionAtInterior(min(1.0, max(0.0, u)), 0)
        return prim.number(), gp.fraction_of(prim, (q[0], q[1]))[0]

    def _taken_at(self, prim, t0, t1=None):
        """A seam already sews edge `prim` at t0 (or over t0..t1): its index, else -1."""
        import garment_pattern as gp
        r = (min(t0, t1), max(t0, t1)) if t1 is not None else (t0 - 1e-6, t0 + 1e-6)
        mine = [st for side in (self.chain["sides"] if self.chain else ()) for group in side for st in group if st[0] == prim]
        for q0, q1, s in self.on_edge.get(prim, ()):
            if gp.overlaps(r, (q0, q1), 1e-6):
                return s
        return -2 if any(gp.overlaps(r, (min(a, b), max(a, b)), 1e-6) for _, a, b in mine) else -1

    def _chain_now(self):
        if self.chain is None:
            self.chain = {"sides": [[], []], "side": 0, "start": None}
            if self.first is not None:                     # a first edge picked without Shift: it is the first side
                n, e = self.first
                self.chain["sides"][0].append([(n, 0.0, 1.0) if e == 0 else (n, 1.0, 0.0)])
                self.chain["side"], self.first = 1, None
        return self.chain

    def _click_chain(self, group, shift):
        """A stretch (a group of edge pieces) picked for the side being made; Shift keeps that side open for more
        (MD: 1:N), without Shift the side is finished: the first side goes on to the second, the second sews."""
        c = self._chain_now()
        for e, t0, t1 in group:
            if self._taken_at(e, t0, t1) != -1:
                self.bad = e
                self._say("Sewn there", "that stretch is sewn already (or picked already): pick a free one")
                return
        c["sides"][c["side"]].append(group)
        L = self._side_len(c["side"])
        if shift and self.tool in MN:
            self._say("%d on %s" % (len(c["sides"][c["side"]]), "M" if c["side"] == 0 else "N"),
                      "%s: %d %s, %.1f mm%s.  Click more, Enter ends %s; Delete takes the last back, Esc cancels" % (
                          "M" if c["side"] == 0 else "N", len(c["sides"][c["side"]]), "segments" if self.tool == "mnsew" else "stretches", L * 1000,
                          "" if c["side"] == 0 else " (M: %.1f mm)" % (self._side_len(0) * 1000), "M" if c["side"] == 0 else "N and sews"))
        elif shift:
            self._say("%d on side %d" % (len(c["sides"][c["side"]]), c["side"] + 1),
                      "side %d: %d stretches, %.1f mm.  Shift+click adds more, a click without Shift ends the side; Delete takes the last back, Esc cancels"
                      % (c["side"] + 1, len(c["sides"][c["side"]]), L * 1000))
        else:
            self._close_side()

    def _side_len(self, side):
        import garment_pattern as gp
        return gp.chain_len(self._edges(), [st for g in self.chain["sides"][side] for st in g]) if self.chain else 0.0

    def _close_side(self):
        c = self.chain
        if not c["sides"][c["side"]]:
            return
        if c["side"] == 0:
            c["side"], c["start"] = 1, None
            if self.tool in MN:
                self._say("Now N", "M: %d, %.1f mm.  Pick the N %s (watch the notches), then Enter sews them, N cut in proportion to M" % (
                    len(c["sides"][0]), self._side_len(0) * 1000, "segments" if self.tool == "mnsew" else "stretches"))
            elif self.tool == "pleatsew":
                self._say("Now the pleats", "side 1: %.1f mm.  Click where the sewing starts on the pleated pattern, then where it ends" % (self._side_len(0) * 1000))
            elif self.tool == "zipper":
                self._say("Now the other side", "zipper side 1: %.1f mm.  Click where the other side starts (its bottom), then its end: the blue guide point is as long" % (self._side_len(0) * 1000))
            else:
                self._say("Now the other side", "side 1: %.1f mm.  Pick the stretches to sew it to (Shift: several, matched by length)" % (self._side_len(0) * 1000))
            return
        self._sew_chain()

    def _sew_chain(self):
        """Sew side 1 to side 2, both cut in proportion to their lengths: one seam per piece (MD: 1:N Sewing)."""
        import garment_pattern as gp
        c, geo = self.chain, self._edges()
        A, B = [st for g in c["sides"][0] for st in g], [st for g in c["sides"][1] for st in g]
        if not A or not B:
            return []
        hou.session._garment_edit_at = time.perf_counter()
        import garment_pleats
        try:
            groups = ([len(g) for g in c["sides"][0]], [len(g) for g in c["sides"][1]]) if self.tool == "sew" else None
            with hou.undos.group("Garment Sew: %s" % dict(TOOLS).get(self.tool, "1:N Segment Sewing") if self.tool != "sew" else "Garment Sew: 1:N Segment Sewing"):
                if self.tool in MN:
                    made = garment_pleats.sew_mn(self.node, geo, A, B)
                elif self.tool == "zipper":
                    import garment_zipper
                    zid = garment_zipper.create(self.node, geo, A, B)
                    made = garment_zipper.rows_of(self.node, zid)
                elif self.tool == "pleatsew":
                    pat = self._pattern()
                    panels = gp.load(pat)[0] if pat is not None else []
                    pleated = {p["name"] for p in panels if p.get("pleats")}
                    if geo.prim(A[0][0]).attribValue("panel") in pleated and geo.prim(B[0][0]).attribValue("panel") not in pleated:
                        A, B = B, A                        # the pleated stretch picked first
                    made = garment_pleats.pleats_sew(self.node, geo, panels, A, B)
                else:
                    made = gp.sew_chains(self.node, geo, A, B, groups)
                mirrored = self._mirror_seams() if self.tool != "zipper" else 0
        except ValueError as e:
            self.chain = None
            self._say("Not sewn", str(e))
            self._refresh()
            return []
        self.chain = None
        self._refresh()
        la, lb = gp.chain_len(geo, A), gp.chain_len(geo, B)
        if self.tool == "zipper":
            self._say("Zipper created", "a zipper of %.1f mm (side 2: %.1f mm), seams %s; Garment Sim's 3D tool (Edit 3D > Zipper) moves its slider.  %s" % (
                la * 1000, lb * 1000, ", ".join(str(n) for n in made), _hint()))
            return made
        self._say("Sewn: %d seams" % len(made) if len(made) > 1 else "Sewn", "%d stretch%s (%.1f mm) to %d (%.1f mm): seams %s%s.  %s" % (
            len(c["sides"][0]), "es" if len(c["sides"][0]) > 1 else "", la * 1000, len(c["sides"][1]), lb * 1000,
            ", ".join(str(n) for n in made), " (and their mirror images)" if mirrored else "", _hint()))
        return made

    def _click_free(self, hit, shift):
        """Free Sewing: click where the stretch starts on an outline or internal line, then where it ends (along the
        outline, round corners, the shorter way)."""
        import garment_pattern as gp
        if hit is None:
            self._say("No line there", "click on an outline or an internal line")
            return
        e, t = self._frac(hit)
        c = self._chain_now()
        if c["start"] is not None:                         # MD: the pointer snaps to the blue guide point
            e, t = self._to_guide((e, t))
        if c["start"] is None:
            if self._taken_at(e, t) != -1:
                self.bad = e
                self._say("Sewn there", "that place is sewn already: start on a free stretch")
                return
            c["start"] = (e, t)
            self._say("Start set", "side %d: click where the stretch ends (the blue mark: the length of side 1)%s" % (
                c["side"] + 1, "" if c["side"] == 0 else ".  Right mouse button > Free Sewing Length... types it"))
            return
        self._end_free((e, t), shift)

    def _end_free(self, end, shift):
        import garment_pattern as gp
        c = self.chain
        group = gp.walk(self._edges(), c["start"], end)
        if group is None:
            self._say("Not on that line", "the end has to be on the same outline (or internal line) as the start")
            return
        if not group:
            self._say("No length", "the end is where the start is")
            return
        c["start"] = None
        self._click_chain(group, shift)

    def _direction(self, toward=None):
        """Free Sewing: +1 when the stretch from the start toward the pointer (or `toward`) runs along the edges, else -1."""
        import garment_pattern as gp
        c = self.chain
        toward = self.at if toward is None else toward
        if c is None or c["start"] is None or toward is None:
            return 1
        g = gp.walk(self._edges(), c["start"], toward)
        return 1 if not g or g[0][2] >= g[0][1] else -1

    def _to_guide(self, at):
        """Free Sewing, the second side: a place within PICK pixels of the blue guide point is the guide point."""
        c = self.chain
        if at is None or self.tool not in GUIDED or c is None or c["side"] != 1 or c["start"] is None:
            return at
        end = self._guide_end(toward=at)                   # toward where the pointer is now (self.at is the last place)
        if end is None:
            return at
        src = self._edges()
        p, g = _fracs(src.prim(at[0]), [at[1]])[0], _fracs(src.prim(end[0]), [end[1]])[0]
        return end if (p - g).length() <= self._pick_radius() else at

    def _guide_end(self, length=None, toward=None):
        """Where the stretch being picked ends when it is `length` long (default: as long as side 1): (prim, t)."""
        import garment_pattern as gp
        c = self.chain
        if c is None or c["start"] is None:
            return None
        L = self._side_len(0) if length is None else length
        return gp.point_along(self._edges(), c["start"], self._direction(toward), L) if L > 0 else None

    def free_length(self, ui=None):
        """Right mouse button > Free Sewing Length...: the stretch being picked ends this many mm from its start.
        -> the end (prim, t) or None."""
        import garment_pattern as gp
        c = self.chain
        if c is None or c["start"] is None:
            self._say("Pick a start first", "Free Sewing: click where the stretch starts, then type its length")
            return None
        now = gp.chain_len(self._edges(), gp.walk(self._edges(), c["start"], self.at) or []) if self.at else 0.0
        button, typed = (ui or hou.ui).readMultiInput("Length of the stretch from its start (mm)", ("Length (mm)",), buttons=("OK", "Cancel"),
                                                      default_choice=0, close_choice=1, title="Free Sewing Length",
                                                      initial_contents=("%.1f" % ((self._side_len(0) if c["side"] == 1 else now) * 1000),))
        L = gp.number(typed[0]) if button == 0 else None
        if L is None or L <= 0:
            return None
        end = gp.point_along(self._edges(), c["start"], self._direction(), L / 1000.0)
        self._end_free(end, False)
        self._dynamic()
        return end

    def _back(self):
        """Delete while sewing: the last pick goes (the start, else the last stretch)."""
        c = self.chain
        if c["start"] is not None:
            c["start"] = None
        elif c["sides"][c["side"]]:
            c["sides"][c["side"]].pop()
        elif c["side"] == 1:
            c["side"] = 0
            if c["sides"][0]:
                c["sides"][0].pop()
        if not c["sides"][0] and not c["sides"][1] and c["start"] is None and c["side"] == 0:
            self.chain = None
        self._say("Taken back", "the last pick was taken back")

    # ---- Polygon Lasso Selection (MD): click the corners, the first one again (or Enter) to select what is inside
    def lasso_start(self, at=None):
        """Polygon Lasso (MD: a double click on empty space in Edit Sewing, or the menu)."""
        self.lasso, self.tool = ([tuple(at[:2])] if at is not None else []), "edit"
        self._say("Polygon Lasso", "click the corners of the lasso; click the first corner (or Enter) to select the seams inside, Esc cancels")
        self._dynamic()

    def _lasso_event(self, ui_event, reason, now):
        if reason not in (hou.uiEventReason.Picked, hou.uiEventReason.Start):
            return reason != hou.uiEventReason.Located
        if now - self.acted < 0.3:
            return True
        self.acted = now
        pos = self._plane(ui_event)
        if pos is None:
            return True
        if len(self.lasso) >= 3 and np.hypot(pos[0] - self.lasso[0][0], pos[1] - self.lasso[0][1]) <= self._pick_radius():
            self.lasso_finish(self._shift(ui_event))
        else:
            self.lasso.append(pos)
        self._dynamic(ui_event)
        return True

    def lasso_finish(self, shift=False):
        """Select the seams with a half wholly inside the lasso.  -> their indices."""
        poly, self.lasso = self.lasso or [], None
        got = set()
        if len(poly) >= 3:
            geo = self._edges()
            for i, s in enumerate(self.seams):
                if s is None or s["hidden"]:
                    continue
                if any(all(_inside((q[0], q[1]), poly) for q in _stretch(geo.prim(n), r, 12)) for n, r in zip(s["prims"], s["ranges"])):
                    got.add(i)
        self.multi = (self._chosen() | got) if shift else got
        self.selected = max(self.multi) if self.multi else None
        self._say("%d seams selected" % len(self.multi), "Polygon Lasso: %d seams selected" % len(self.multi))
        self._dynamic()
        return sorted(got)

    def invert_selection(self):
        """Invert Selection: the shown seams that were not selected.  -> their indices."""
        chosen = self._chosen()
        self.multi = {i for i, s in enumerate(self.seams) if s is not None and not s["hidden"] and i not in chosen}
        self.selected = max(self.multi) if self.multi else None
        self.tool = "edit"
        self._say("%d seams selected" % len(self.multi), "Invert Selection: %d seams selected" % len(self.multi))
        self._dynamic()
        return sorted(self.multi)

    # ---- Deactivate / Activate Sewing Lines (MD; garment_layer): an inactive seam is not sewn, drawn white
    def set_active(self, on, which=None):
        """The selected seams (or `which`) active (sewn) or inactive.  -> how many changed."""
        import garment_layer
        chosen = sorted(self._chosen() if which is None else which)
        n = garment_layer.set_seams_active(self.node, chosen, on)
        self._refresh()
        self._say("%d %s" % (n, "activated" if on else "deactivated"), "%s Sewing Lines: %d seams %s" % (
            "Activate" if on else "Deactivate", n, "sewn again" if on else "not sewn (white)"))
        return n

    # ---- Show / Hide Sewing (MD)
    def hide(self, which=None):
        """Hide the selected seams (they still sew; they are not drawn or picked).  -> how many."""
        chosen = sorted(self._chosen() if which is None else which)
        with hou.undos.group("Garment Sew: hide sewing"):
            for i in chosen:
                self.node.parm("hidden%d" % (i + 1)).set(1)
        self.selected, self.multi = None, set()
        self._refresh()
        self._say("%d hidden" % len(chosen), "Hide Sewing: %d seams hidden (Show All Sewing brings them back)" % len(chosen))
        return len(chosen)

    def show_all(self):
        n = 0
        with hou.undos.group("Garment Sew: show all sewing"):
            for i in range(1, self.node.evalParm("seams") + 1):
                if self.node.evalParm("hidden%d" % i):
                    self.node.parm("hidden%d" % i).set(0)
                    n += 1
        self._refresh()
        self._say("%d shown" % n, "Show All Sewing: %d hidden seams shown" % n)
        return n

    # ---- Edit Sewing Line Length (MD): drag an end of a selected seam's half along its edge, or type the length
    def _end_at(self, pos):
        """(seam, side, which end 0/1 of its stretch) of a selected seam whose half ends within END_PICK pixels of pos."""
        if pos is None:
            return None
        geo, best = self._edges(), None
        r = END_PICK / max(PICK, 1e-6) * self._pick_radius()
        for i in sorted(self._chosen()):
            s = self.seams[i]
            for side in (0, 1):
                prim, rng = geo.prim(s["prims"][side]), s["ranges"][side]
                for which in (0, 1):
                    q = _fracs(prim, [rng[which]])[0]
                    d = np.hypot(q[0] - pos[0], q[1] - pos[1])
                    if d <= r and (best is None or d < best[0]):
                        best = (d, (i, side, which))
        return best[1] if best else None

    def _end_limits(self, seam, side, which):
        """How far an end of a seam's half can go: not over the other end (1 mm short) nor into another stretch."""
        s = self.seams[seam]
        prim, (t0, t1) = s["prims"][side], s["ranges"][side]
        per = max(self._edges().prim(prim).intrinsicValue("measuredperimeter"), 1e-9)
        lo, hi, gap = 0.0, 1.0, 0.001 / per
        for q0, q1, k in self.on_edge.get(prim, ()):
            if (q0, q1) == (t0, t1) and k == seam:
                continue
            if q1 <= t0 + 1e-9:
                lo = max(lo, q1)
            if q0 >= t1 - 1e-9:
                hi = min(hi, q0)
        return (lo, t1 - gap) if which == 0 else (t0 + gap, hi)

    def set_end(self, seam, side, which, t):
        """Seam `seam` (from 0): end `which` of half `side` goes to t (fraction of its edge), kept inside its limits;
        a mirror seam (Linked Editing with Sewing) follows.  -> the new stretch."""
        import garment_pattern as gp
        lo, hi = self._end_limits(seam, side, which)
        rng = list(self.seams[seam]["ranges"][side])
        rng[which] = min(hi, max(lo, t))
        pat = self._pattern()
        panels = gp.load(pat)[0] if pat is not None else None
        mirror = gp.mirror_of_seam(self.node, panels, seam) if panels is not None else None
        zipper = self.seams[seam].get("zipper", 0) > 0
        with hou.undos.group("Garment Sew: %s" % ("Edit Zipper" if zipper else "sewing line length")):
            self.node.parmTuple("range%s%d" % ("ab"[side], seam + 1)).set(tuple(round(v, 6) for v in rng))
            if zipper:                                     # Edit Zipper: the other side's end follows, both as long
                import garment_zipper
                garment_zipper.match_length(self.node, seam + 1, side, which)
                mirror = None
            if mirror is not None:
                self.node.parmTuple("range%s%d" % ("ab"[side], mirror + 1)).set((round(1 - rng[1], 6), round(1 - rng[0], 6)))
        self.length_end = (seam, side, which)
        self._refresh()
        s = self.seams[seam]
        self._say("Length %.1f mm" % (s["len"][side] * 1000), "seam %d, %s half: %.1f mm (the other half %.1f mm).  %s" % (
            seam + 1, "first" if side == 0 else "second", s["len"][side] * 1000, s["len"][1 - side] * 1000, _hint()))
        return tuple(rng)

    def length_dialog(self, ui=None):
        """Right mouse button > Sewing Line Length...: the end last dragged (else the end of the first half of the
        selected seam) moves by Distance Moved, or the half gets Total Length (mm).  -> the new stretch or None."""
        import garment_pattern as gp
        chosen = sorted(self._chosen())
        if not chosen:
            self._say("Nothing selected", "select a seam first (Edit Sewing, B)")
            return None
        seam, side, which = self.length_end if self.length_end and self.length_end[0] in chosen else (chosen[0], 0, 1)
        s = self.seams[seam]
        per = self._edges().prim(s["prims"][side]).intrinsicValue("measuredperimeter")
        shown = ("0", "%.1f" % (s["len"][side] * 1000))
        button, typed = (ui or hou.ui).readMultiInput(
            "seam %d, %s half, its %s end" % (seam + 1, "first" if side == 0 else "second", "start" if which == 0 else "end"),
            ("Distance Moved (mm)", "Total Length (mm)"), buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
            title="Sewing Line Length", initial_contents=shown)
        if button != 0:
            return None
        rng = s["ranges"][side]
        if gp.changed(shown[1], typed[1]) and gp.number(typed[1]) is not None:
            L = gp.number(typed[1]) / 1000.0 / max(per, 1e-9)
            t = rng[0] + L if which == 1 else rng[1] - L
        elif gp.number(typed[0]) is not None:
            d = gp.number(typed[0]) / 1000.0 / max(per, 1e-9)    # positive: the half gets longer
            t = rng[1] + d if which == 1 else rng[0] - d
        else:
            return None
        return self.set_end(seam, side, which, t)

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

    def _click_edit(self, seam, shift=False):
        if seam < 0:
            if not shift:
                self.selected, self.multi = None, set()
            self._say("Not sewn", "this edge is not sewn.  N: Segment Sewing sews it")
            return
        grp = self._group(seam)                            # an M:N sewing is selected as one (MD: edited as a group)
        if shift and seam in self._chosen():               # Shift+click on a selected seam: deselect it
            self.multi = self._chosen() - grp
            self.selected = max(self.multi) if self.multi else None
            self._say("%d seams selected" % len(self.multi))
            return
        self.multi = (self._chosen() | grp) if shift else set(grp)
        self.selected = seam
        s = self.seams[seam]
        self._say("Seam %d selected" % (seam + 1) if len(self.multi) == 1 else "%d seams selected" % len(self.multi),
                  "seam %d (%s <-> %s, %.1f and %.1f cm).  Del deletes it, Ctrl+B reverses it, drag a half onto another edge to move it; right mouse button: menu"
                  % (seam + 1, s["panels"][0], s["panels"][1], s["len"][0] * 100, s["len"][1] * 100))

    def _group(self, seam):
        """The seams (indices) of seam's M:N group (Garment Sew's mngroup), or just it."""
        import garment_pleats
        g = garment_pleats.group_of(self.node, seam + 1) if self.node is not None else 0
        if not g:
            return {seam}
        return {i for i, s in enumerate(self.seams) if s is not None and garment_pleats.group_of(self.node, i + 1) == g}

    def _chosen(self):
        """The selected seams (indices)."""
        out = {i for i in self.multi if i < len(self.seams) and self.seams[i] is not None}
        if self.selected is not None and self.selected < len(self.seams) and self.seams[self.selected] is not None:
            out.add(self.selected)
        return out

    # ---- Edit Sewing: overlapping seams, box selection, moving a half (MD: Select/Move Sewing Lines)
    @staticmethod
    def _shift(ui_event):
        dev = ui_event.device()
        try:
            return bool(dev.isShiftKey())
        except AttributeError:                             # a made-up event of a test
            return bool(getattr(dev, "shift", False))

    @staticmethod
    def _plane(ui_event):
        origin, direction = ui_event.ray()
        if abs(direction[2]) < 1e-6:
            return None
        p = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)
        return (p[0], p[1])

    def _pick_radius(self):
        vp = self.scene_viewer.curViewport()
        return PICK / max((vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length(), 1e-6)

    def _sewn_at(self, pos):
        """Seams with a half (its sewn stretch) within PICK pixels of pos, nearest first: [(seam, prim number, distance,
        side)].  Hidden seams are left out."""
        geo = self._edges()
        if pos is None or geo is None:
            return []
        r, q, out = self._pick_radius(), np.array(pos, dtype=float), {}
        for s, seam in enumerate(self.seams):
            if seam is None or seam["hidden"]:
                continue
            for side in (0, 1):
                prim = seam["prims"][side]
                P = np.array([tuple(v) for v in _stretch(geo.prim(prim), seam["ranges"][side], 16)], dtype=float)[:, :2]
                a, b = P[:-1], P[1:]
                d = b - a
                t = np.clip(((q - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
                dist = float(np.linalg.norm(a + t[:, None] * d - q, axis=1).min())
                if dist <= r and (s not in out or dist < out[s][1]):
                    out[s] = (prim, dist, side)
        return sorted(((s, p, d, k) for s, (p, d, k) in out.items()), key=lambda x: (round(x[2], 9), x[0]))

    def _click_edit_at(self, pos, shift):
        """A click in Edit Sewing: the seam under the pointer; clicking again at the same place where several seams
        lie on each other takes the next."""
        cands = self._sewn_at(pos)
        self.pointer = pos
        if not cands:
            self.cycle = None
            self._click_edit(-1, shift)
            return
        seams = [c[0] for c in cands]
        c = self.cycle
        again = c is not None and c["seams"] == seams and np.hypot(pos[0] - c["at"][0], pos[1] - c["at"][1]) <= self._pick_radius()
        i = (c["i"] + 1) % len(seams) if again else 0
        self.cycle = {"seams": seams, "at": pos, "i": i}
        self._click_edit(seams[i], shift)
        if len(seams) > 1:
            self._say("%d of %d here" % (i + 1, len(seams)), "%d seams lie here: click again for the next, or right mouse button > Select Overlapping Sewing" % len(seams))

    def _overlap_menu(self):
        """Select Overlapping Sewing: a list of the seams under the place last clicked or right-clicked."""
        at = self.cycle["at"] if self.cycle else self.pointer
        cands = self._sewn_at(at)
        if not cands:
            self._say("Nothing here", "click where sewn edges lie on each other first")
            return None
        names = ["seam %d: %s <-> %s" % (s + 1, self.seams[s]["panels"][0], self.seams[s]["panels"][1]) for s, p, d, k in cands]
        got = hou.ui.selectFromList(names, exclusive=True, title="Select Overlapping Sewing", message="Seams here", clear_on_cancel=True)
        if got:
            self.tool = "edit"
            self._click_edit(cands[got[0]][0])
            self._dynamic()
            return cands[got[0]][0]
        return None

    def _edit_drag(self, ui_event, reason):
        """Edit Sewing presses that move: on a half of a seam, drag it onto another edge; on empty space, a box."""
        R = hou.uiEventReason
        pos = self._plane(ui_event)
        now = time.monotonic()
        if reason == R.Start:
            if now - self.acted < 0.3:
                return True
            self.acted = now
            cands = self._sewn_at(pos)
            shift = self._shift(ui_event)
            end = self._end_at(pos) if not shift else None
            if end is not None:                            # an end of a selected seam: Edit Sewing Line Length
                seam, side, which = end
                self.drag = {"kind": "end", "seam": seam, "side": side, "which": which, "t": self.seams[seam]["ranges"][side][which]}
                self.length_end = end
            elif cands:
                chosen = self._chosen()
                seam, side = next(((s, k) for s, p, d, k in cands if s in chosen), (cands[0][0], cands[0][3]))   # a selected seam first
                if seam not in chosen:
                    self._click_edit(seam, shift)
                self.drag = {"kind": "move", "seam": seam, "side": side, "target": None}
            elif pos is not None:
                self.drag = {"kind": "box", "start": pos, "at": pos, "shift": shift}
            self._dynamic(ui_event)
            return True
        d = self.drag
        if d is None:
            return False
        if reason == R.Active:
            if d["kind"] == "box":
                d["at"] = pos or d["at"]
            elif d["kind"] == "end":
                import garment_pattern as gp
                if pos is not None:
                    lo, hi = self._end_limits(d["seam"], d["side"], d["which"])
                    d["t"] = min(hi, max(lo, gp.fraction_of(self._edges().prim(self.seams[d["seam"]]["prims"][d["side"]]), pos)[0]))
            else:
                hit = self._hit(ui_event)
                s = self.seams[d["seam"]]
                ok = hit is not None and hit[0].number() not in self.seam_of and hit[0].number() not in s["prims"]
                d["target"] = hit[0].number() if ok else None
                d["over"] = hit[0].number() if hit is not None else None
            self._dynamic(ui_event)
            return True
        if reason == R.Changed:
            self.drag, self.drag_end = None, now
            if d["kind"] == "box":
                self._box_select(d["start"], d["at"], d["shift"])
            elif d["kind"] == "end":
                if abs(d["t"] - self.seams[d["seam"]]["ranges"][d["side"]][d["which"]]) > 1e-6:
                    self.set_end(d["seam"], d["side"], d["which"], d["t"])
            elif d["target"] is not None:
                self._move_seam(d["seam"], d["side"], d["target"])
            elif d.get("over") is not None and d["over"] != self.seams[d["seam"]]["prims"][d["side"]]:
                self._say("Edge taken", "that edge is sewn already (or is the other half): drop the half on a free edge")
            self._dynamic(ui_event)
            return True
        return False

    def _box_select(self, a, b, shift):
        geo = self._edges()
        lo, hi = np.minimum(a, b), np.maximum(a, b)
        got = set()
        for i, s in enumerate(self.seams):
            if s is None or s["hidden"]:
                continue
            for prim, rng in zip(s["prims"], s["ranges"]):
                P = np.array([tuple(v) for v in _stretch(geo.prim(prim), rng, 12)], dtype=float)[:, :2]
                if ((P >= lo) & (P <= hi)).all():
                    got.add(i)
        self.multi = (self._chosen() | got) if shift else got
        self.selected = max(self.multi) if self.multi else None
        self.cycle = None
        self._say("%d seams selected" % len(self.multi), "%d seams selected (%s).  Del deletes them, Ctrl+B reverses them" % (
            len(self.multi), ", ".join(str(i + 1) for i in sorted(self.multi)) or "none"))

    def _set_side(self, n, side, prim, end, ids):
        """Seam n (from 1), half `side` ("a" / "b"): on edge `prim` with its notch at `end`."""
        node = self.node
        node.parm("panel%s%d" % (side, n)).set(prim.attribValue("panel"))
        node.parmTuple("pos%s%d" % (side, n)).set(self._rel(prim, end))
        if node.parm("edge%s%d" % (side, n)).eval() >= 0 or ids:
            eid = prim.attribValue("edgeid") if prim.geometry().findPrimAttrib("edgeid") is not None else -1
            unique = eid >= 0 and len(prim.geometry().globPrims("@edgeid=%d" % eid)) == 1
            if unique and ids:
                node.parm("edge%s%d" % (side, n)).set(eid)
            else:                                          # pieces of a cut edge share an id: find the edges by position
                node.parm("edgea%d" % n).set(-1); node.parm("edgeb%d" % n).set(-1)

    def _move_seam(self, seam, side, target):
        """Move half `side` (0 a, 1 b) of `seam` to the free edge `target` (prim number): same notch end, same other
        half, same direction.  Its mirror seam (Linked Editing with Sewing) follows to the mirror image of the new edge,
        or is added.  One undo step."""
        import garment_pattern
        hou.session._garment_edit_at = time.perf_counter()
        geo, n, s = self._edges(), seam + 1, self.seams[seam]
        ids = self.node.parm("edgea%d" % n).eval() >= 0 and self.node.parm("edgeb%d" % n).eval() >= 0
        old, new = geo.prim(s["prims"][side]), geo.prim(target)
        pat = self._pattern()
        panels = garment_pattern.load(pat)[0] if pat is not None else None
        mirror = garment_pattern.mirror_of_seam(self.node, panels, seam) if panels is not None and ids else None
        followed = None
        with hou.undos.group("Garment Sew: move seam"):
            self._set_side(n, "ab"[side], new, s["ends"][side], ids)
            if mirror is not None and geo.findPrimAttrib("edgeid") is not None:
                was, now = garment_pattern.mirror_edge(panels, old.attribValue("edgeid")), garment_pattern.mirror_edge(panels, new.attribValue("edgeid"))
                m = self.seams[mirror]
                k = next((k for k in (0, 1) if was is not None and geo.prim(m["prims"][k]).attribValue("edgeid") == was[0]), None)
                to = geo.globPrims("@edgeid=%d" % now[0]) if now is not None and now[0] is not None else ()
                if k is not None and len(to) == 1 and to[0].number() not in self.seam_of:
                    self._set_side(mirror + 1, "ab"[k], to[0], m["ends"][k], True)
                    followed = mirror
                else:                                      # the mirror image of the new edge is not free: the mirror stays
                    followed = -1
            added = self._mirror_seams()
        self._refresh()
        self._say("Seam %d moved" % n, "seam %d: its %s half moved from %s edge %d to %s edge %d%s%s.  %s" % (
            n, "first" if side == 0 else "second", old.attribValue("panel"), old.attribValue("edge"), new.attribValue("panel"), new.attribValue("edge"),
            " and its mirror seam %d with it (Linked Editing)" % (followed + 1) if followed is not None and followed >= 0 else
            " (its mirror seam stays: the mirror image of that edge is not free)" if followed == -1 else "",
            " (mirror seam added)" if added else "", _hint()))
        return followed

    # ---- keys and menu
    def onKeyTransitEvent(self, kwargs):
        """MD's 1:N Sewing: letting Shift go completes the side picked with it (the N side sews)."""
        dev = kwargs["ui_event"].device()
        c = self.chain
        if "shift" not in dev.keyString().lower() or not dev.isKeyUp() or c is None or c["start"] is not None or not c["sides"][c["side"]] \
                or self.tool in MN or self.tool == "pleatsew":
            return False
        self._log("shift up")
        self._close_side()
        self._dynamic()
        return True

    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        self.presses = (None, None)                        # a key or a menu between two presses: no double click
        self._log("key", key)
        if key == "n":
            self._tool("sew")
        elif key == "m":
            self._tool("free")
        elif key == "b":
            self._tool("edit")
        elif key in ("esc", "escape") and (self.chain is not None or self.lasso is not None):
            self.chain, self.lasso, self.first = None, None, None
            self._say("Cancelled", "everything picked for this seam was forgotten")
            self._dynamic()
        elif key in ("enter", "return") and self.lasso is not None:
            self.lasso_finish()
        elif key in ("enter", "return") and self.chain is not None and self.chain["side"] == 0 and self.chain["sides"][0] and self.chain["start"] is None:
            self._close_side()                             # M:N: Enter ends M
            self._dynamic()
        elif key in ("enter", "return") and self.chain is not None and self.chain["side"] == 1 and self.chain["sides"][1]:
            self._sew_chain()
            self._dynamic()
        elif key in ("del", "delete", "backspace") and self.chain is not None:
            self._back()
            self._dynamic()
        elif key in ("del", "delete", "backspace"):       # always taken: Houdini's own Del would delete the selected node
            if self._chosen():
                self._delete()
            else:
                self._say("No seam selected", "B: Edit Sewing, then click a sewn edge to select its seam")
        elif key == "ctrl+b" and self._chosen():
            self._reverse()
        elif key in ("esc", "escape") and self.first is not None:
            self.first = None
            self._say("Cancelled", "the first edge was forgotten")
            self._dynamic()
        elif key in ("esc", "escape") and (self.drag is not None or self._chosen()):
            self.drag, self.selected, self.multi = None, None, set()
            self._say("Nothing selected")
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
                if seam >= 0 and seam not in self._chosen():   # a right click on a sewn edge is about that seam
                    self.tool, self.first, self.selected, self.multi = "edit", None, seam, {seam}
                    self._dynamic()
                states = kwargs["menu_item_states"]

                def put(item, key, value):                 # an item the caller did not list is left alone
                    if item in states:
                        states[item][key] = value
                for item in ("reverse", "delete", "properties", "hidesel", "seamlength", "merge", "savestyle", "openstyle", "seamoff", "seamon",
                             "addpointstart", "addpointend", "addpointboth"):
                    put(item, "enable", bool(self._chosen()))
                put("freelength", "enable", self.chain is not None and self.chain["start"] is not None)
                put("checklength", "value", self.check)
                put("snappattern", "value", self._snap_on())
            elif kwargs["menu"] == "tool":
                kwargs["menu_states"]["value"] = self.tool
        except Exception as e:
            self._log("menu failed", repr(e))

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        self.presses = (None, None)                        # a key or a menu between two presses: no double click
        self._log("menu", item, kwargs.get(item))
        if item == "tool":
            v = kwargs.get("tool")
            self._tool(TOOLS[v][0] if isinstance(v, int) else v)
        elif item == "reverse" and self._chosen():
            self._reverse()
        elif item == "delete" and self._chosen():
            self._delete()
        elif item == "overlap":
            self._overlap_menu()
        elif item == "lasso":
            self.lasso_start()
        elif item == "invert":
            self.invert_selection()
        elif item == "hidesel" and self._chosen():
            self.hide()
        elif item == "showall":
            self.show_all()
        elif item in ("seamoff", "seamon") and self._chosen():
            self.set_active(item == "seamon")
        elif item == "seamlength":
            self.length_dialog()
        elif item == "freelength":
            self.free_length()
        elif item == "merge" and self._chosen():
            self.merge()
        elif item == "properties" and self._chosen():
            self.properties()
        elif item in ("addpointstart", "addpointend", "addpointboth") and self._chosen():
            self.add_points(item[8:])
        elif item == "savestyle":
            self.save_style()
        elif item == "openstyle":
            self.open_style()
        elif item in dict((k, v) for k, v, _ in SAME) and self._chosen():
            self.select_same(dict((k, v) for k, v, _ in SAME)[item])
        elif item == "checklength":
            self.check = bool(kwargs.get("checklength", not self.check))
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

    def add_points(self, which="both"):
        """Edit Sewing > Add Point to Pattern on Start / End (MD): corner points on the outline where the selected seams
        start / end (garment_pattern.add_points_at_seam).  -> the new point ids."""
        import garment_pattern as gp
        pat = self._pattern()
        if pat is None:
            self._say("No pattern", "Garment Sew is not fed by a Garment Pattern")
            return []
        ends = {"start": (True, False), "end": (False, True), "both": (True, True)}[which]
        made = []
        try:
            for i in sorted(self._chosen(), reverse=True):
                made += gp.add_points_at_seam(pat, self.node, i + 1, ends)
        except ValueError as e:
            self._say("Not added", str(e))
            return made
        self._say("%d points added" % len(made) if made else "No point added",
                  "the outline got a point where the seam %s (ids %s)" % ({"start": "starts", "end": "ends", "both": "starts and ends"}[which],
                                                                         ", ".join(str(x) for x in made)) if made else "the seam already starts and ends at corners")
        self._refresh()
        return made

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
        self.tool, self.first, self.bad, self.drag, self.chain, self.lasso = tool, None, None, None, None, None
        if tool == "sew":
            self.selected, self.multi = None, set()
            self._say("Segment Sewing", "Segment Sewing: click an edge, then the edge to sew it to (Shift+click: several, 1:N)")
        elif tool == "free":
            self.selected, self.multi = None, set()
            self._say("Free Sewing", "Free Sewing: click where the stretch starts and where it ends, then the same on the other side (Shift: several, 1:N)")
        elif tool == "mnsew":
            self.selected, self.multi = None, set()
            self._say("M:N Segment Sewing", "M:N Segment Sewing: click the M segments, Enter; click the N segments, Enter sews them (N cut in proportion to M).  Delete: back, Esc: cancel")
        elif tool == "mnfree":
            self.selected, self.multi = None, set()
            self._say("M:N Free Sewing", "M:N Free Sewing: click the start and end of each of the M stretches, Enter; the same for N, Enter sews them.  Delete: back, Esc: cancel")
        elif tool == "zipper":
            self.selected, self.multi = None, set()
            self._say("Create Zippers", "Create Zippers: click where one side starts (its bottom) on an outline and where it ends (Shift: more stretches), "
                      "then the other side up to the blue guide point.  Esc cancels, Delete takes the last pick back")
        elif tool == "pleatsew":
            self.selected, self.multi = None, set()
            self._say("Pleats Sewing", "Pleats Sewing: click where the sewing starts and ends on the other pattern, then on the pleats: each pleat's visible segment is sewn, its folded ones close")
        else:
            self._say("Edit Sewing", "Edit Sewing: click a sewn edge to select its seam.  Del deletes it, Ctrl+B reverses it")
        self._dynamic()

    def _delete(self):
        """Delete the selected seams, and the mirror image of each (Linked Editing with Sewing)."""
        hou.session._garment_edit_at = time.perf_counter()
        chosen = sorted(self._chosen())
        import garment_pattern
        pat = self._pattern()
        panels = garment_pattern.load(pat)[0] if pat is not None else None
        gone = set(chosen)
        for i in chosen:
            mirror = garment_pattern.mirror_of_seam(self.node, panels, i) if panels is not None else None
            if mirror is not None:
                gone.add(mirror)
        with hou.undos.group("Garment Sew: delete seam"):
            for i in sorted(gone, reverse=True):           # mirror images go with them
                self.node.parm("seams").removeMultiParmInstance(i)
        self.selected, self.multi = None, set()
        self._refresh()
        what = "Seam %d" % (chosen[0] + 1) if len(chosen) == 1 else "%d seams" % len(chosen)
        self._say("%s deleted" % what, "%s deleted%s.  %s" % (what, " with %d mirror seams" % (len(gone) - len(chosen)) if len(gone) > len(chosen) else "", _hint()))

    def _reverse(self, which=None):
        """The second half's notch goes to its other end, for every selected seam (or the seams `which`): store its
        position a quarter from that end."""
        chosen = sorted(self._chosen() if which is None else which)
        with hou.undos.group("Garment Sew: reverse seam"):
            for i in chosen:
                s, n = self.seams[i], i + 1
                prim = self._edges().prim(s["prims"][1])
                self.node.parmTuple("posb%d" % n).set(self._rel(prim, 1 - s["ends"][1]))
                if self.node.parm("edgea%d" % n).eval() >= 0 and self.node.parm("edgeb%d" % n).eval() >= 0:
                    self.node.parm("flip%d" % n).set(not self.node.parm("flip%d" % n).eval())
        self._refresh()
        what = "Seam %d" % (chosen[0] + 1) if len(chosen) == 1 else "%d seams" % len(chosen)
        self._say("%s reversed" % what, "%s reversed.  %s" % (what, _hint()))

    def merge(self):
        """Merge (MD: right mouse button on a sewing line): the two panels of the selected seam become one, joined
        along it; the seam goes.  -> the new panel's name or None."""
        import garment_pattern as gp, garment_edit
        chosen = sorted(self._chosen())
        pat = self._pattern()
        if len(chosen) != 1 or pat is None:
            self._say("Not merged", "select one seam between two panels of a Garment Pattern node")
            return None
        r = gp.seam_rows(self.node)[chosen[0]]
        try:
            name = garment_edit.merge_node(pat, self.node, r["a"], r["b"])
        except ValueError as e:
            self._say("Not merged", str(e))
            return None
        self.selected, self.multi = None, set()
        self._refresh()
        self._say("Merged", "the panels of seam %d are one panel now: %s" % (chosen[0] + 1, name))
        return name

    # ---- Property Editor of seams, Select All with Same Property
    def _reversed(self, i):
        """A seam runs reversed when the notches of its halves are at different ends."""
        s = self.seams[i]
        return s["ends"][0] != s["ends"][1]

    def seam_sheet(self, chosen=None):
        """Rows of the Property Editor for the selected seams: number, panels, lengths (m), difference, Reverse, and
        whether the halves match within Check Sewing Length's 5 mm."""
        rows = []
        for i in sorted(self._chosen() if chosen is None else chosen):
            s = self.seams[i]
            if s is None:
                continue
            rows.append({"seam": i + 1, "panels": s["panels"], "len": s["len"], "diff": s["len"][0] - s["len"][1],
                         "reverse": self._reversed(i), "match": abs(s["len"][0] - s["len"][1]) <= CHECK})
        return rows

    PROPS = (("sname", "Name", "s"), ("turned", "Turned (on / off)", "b"), ("foldangle", "Fold Angle (0-360, 180 flat)", "f"),
             ("foldstrength", "Fold Strength (0-100)", "f"), ("tensiontype", "Tension (ease / stretch)", "t"),
             ("tension", "Tension Strength (N/m)", "f"), ("ratio", "Tension Ratio (0.5-1.5)", "f"), ("sublayer", "Sublayer (none / back / front)", "l"))
    TENSIONS, SUBLAYERS = ("ease", "stretch"), ("none", "back", "front")

    def _shown_value(self, name, kind, i):
        v = self.node.parm("%s%d" % (name, i + 1)).eval()
        if kind == "b":
            return "on" if v else "off"
        if kind == "t":
            return self.TENSIONS[int(v)]
        if kind == "l":
            return self.SUBLAYERS[int(v)]
        if kind == "f":
            return "%g" % round(v, 4)
        return v

    def properties(self, ui=None):
        """MD's Property Editor of the selected seams: their lengths compared, Reverse, and the Seamline Property
        (Name, Turned, Fold Angle / Strength, Tension, Sublayer).  A field shows the seams' common value (empty when
        they differ) and only a changed field is set, on all of them.  -> the seams reversed."""
        import garment_pattern as gp
        rows = self.seam_sheet()
        if not rows:
            self._say("Nothing selected", "select seams first (Edit Sewing, B)")
            return []
        text = "\n".join("seam %d: %s %.1f mm <-> %s %.1f mm, difference %+.1f mm (%s), %s" % (
            r["seam"], r["panels"][0], r["len"][0] * 1000, r["panels"][1], r["len"][1] * 1000, r["diff"] * 1000,
            "match" if r["match"] else "differ by more than %.0f mm" % (CHECK * 1000), "reversed" if r["reverse"] else "same direction") for r in rows)
        rev = {r["reverse"] for r in rows}
        idx = [r["seam"] - 1 for r in rows]
        common = []
        for name, _, kind in self.PROPS:
            vals = {self._shown_value(name, kind, i) for i in idx}
            common.append(vals.pop() if len(vals) == 1 else "")
        initial = ("on" if rev == {True} else "off" if rev == {False} else "",) + tuple(common) + ("off",)
        labels = ("Reverse (on / off)",) + tuple(label for _, label, _ in self.PROPS) + ("Sublayer Reverse Direction (swap the sewing line and the sewed line)",)
        button, typed = (ui or hou.ui).readMultiInput(text, labels, buttons=("Apply", "Cancel"), default_choice=0, close_choice=1,
                                                      title="Sewing Properties", initial_contents=initial)
        if button != 0:
            return []
        typed = tuple(typed) + initial[len(typed):]           # fields a caller left out are unchanged
        want = typed[0].strip().lower()
        swap = gp.is_on(str(typed[len(self.PROPS) + 1]))
        sets = {}
        for (name, _, kind), shown, got in zip(self.PROPS, initial[1:], typed[1:len(self.PROPS) + 1]):
            got = str(got).strip()
            if got == str(shown).strip() or (got == "" and kind != "s"):
                continue
            if kind == "s":
                sets[name] = got
            elif kind == "b":
                sets[name] = int(gp.is_on(got))
            elif kind == "t" and got.lower() in self.TENSIONS:
                sets[name] = self.TENSIONS.index(got.lower())
            elif kind == "l" and got.lower() in self.SUBLAYERS:
                sets[name] = self.SUBLAYERS.index(got.lower())
            elif kind == "f" and gp.number(got) is not None:
                lim = {"foldangle": (0.0, 360.0), "foldstrength": (0.0, 100.0), "tension": (0.0, 1000.0), "ratio": (0.5, 1.5)}[name]
                sets[name] = min(lim[1], max(lim[0], gp.number(got)))
        turned = sets["turned"] if "turned" in sets else int(all(self.node.evalParm("turned%d" % (i + 1)) for i in idx))
        locked = [n for n in ("foldangle", "foldstrength") if n in sets] if turned else []
        for n in locked:                                   # MD: Fold is locked while Turned
            sets.pop(n)
        if sets or swap:
            with hou.undos.group("Garment Sew: sewing properties"):
                for i in idx:
                    for name, v in sets.items():
                        self.node.parm("%s%d" % (name, i + 1)).set(v)
                    if swap:
                        self.swap_sides(i)
            self._refresh()
        flip = []
        if want in ("on", "off") and want != initial[0]:
            flip = [r["seam"] - 1 for r in rows if r["reverse"] != (want == "on")]
            if flip:
                self._reverse(flip)
        if not sets and not flip and not swap and not locked:
            self._say("Sewing Properties", text.splitlines()[0] if len(rows) == 1 else "%d seams" % len(rows))
        else:
            self._say("Sewing Properties set", "%d seams: %s%s%s%s" % (len(idx), ", ".join("%s %s" % kv for kv in sets.items()),
                                                                         (" reversed %s" % flip) if flip else "", " sides swapped" if swap else "",
                                                                         " (Fold is locked while Turned)" if locked else ""))
        self.props_set = sets
        return flip

    SIDE_PARMS = ("panel", "edge", "pos", "range")

    def swap_sides(self, i):
        """Set Sublayer Reverse Direction (MD): the sewing line and the sewed line of seam i change places (side a,
        whose front the Sublayer offset is measured from, becomes b)."""
        n = i + 1
        for name in self.SIDE_PARMS:
            if self.node.parmTuple("%sa%d" % (name, n)) is None:
                continue
            a, b = self.node.parmTuple("%sa%d" % (name, n)), self.node.parmTuple("%sb%d" % (name, n))
            va, vb = a.eval(), b.eval()
            a.set(vb)
            b.set(va)

    STYLE = ("turned", "foldangle", "foldstrength", "tensiontype", "tension", "ratio", "sublayer")

    def save_style(self, path=None):
        """Save Sewing Style (MD's .ssp): the Seamline Property of the selected seam (the first) to a JSON file.
        -> the style written."""
        import json
        chosen = sorted(self._chosen())
        if not chosen:
            self._say("Nothing selected", "select a seam first (Edit Sewing, B)")
            return None
        path = path or hou.ui.selectFile(title="Save Sewing Style", pattern="*.json", default_value="$HIP/sewing_style.json",
                                         chooser_mode=hou.fileChooserMode.Write)
        if not path:
            return None
        style = {name: self.node.parm("%s%d" % (name, chosen[0] + 1)).eval() for name in self.STYLE}
        with open(hou.text.expandString(path), "w", encoding="utf-8") as f:
            json.dump({"garment_sewing_style": 1, "properties": style}, f, indent=1)
        self._say("Sewing Style saved", "seam %d's properties written to %s" % (chosen[0] + 1, path))
        return style

    def open_style(self, path=None):
        """Open Sewing Style: a style saved with Save Sewing Style set on the selected seams (one undo step).
        -> the style read."""
        import json
        chosen = sorted(self._chosen())
        if not chosen:
            self._say("Nothing selected", "select the seams to style first (Edit Sewing, B)")
            return None
        path = path or hou.ui.selectFile(title="Open Sewing Style", pattern="*.json", default_value="$HIP/", chooser_mode=hou.fileChooserMode.Read)
        if not path:
            return None
        with open(hou.text.expandString(path), encoding="utf-8") as f:
            style = {k: v for k, v in (json.load(f).get("properties") or {}).items() if k in self.STYLE}
        with hou.undos.group("Garment Sew: open sewing style"):
            for i in chosen:
                for name, v in style.items():
                    self.node.parm("%s%d" % (name, i + 1)).set(v)
        self._refresh()
        self._say("Sewing Style set", "%d seams styled from %s" % (len(chosen), path))
        return style

    def select_same(self, key):
        """Select All with Same Property: the seams with the selected seams' direction ("reverse") or length check
        ("match").  -> their indices."""
        want = {r[key] for r in self.seam_sheet()}
        if not want:
            self._say("Nothing selected", "select seams first (Edit Sewing, B)")
            return []
        made = [i for i, s in enumerate(self.seams) if s is not None]
        same = {r["seam"] - 1 for r in self.seam_sheet(made) if r[key] in want}
        self.tool, self.first, self.multi = "edit", None, set(same)
        self.selected = max(same) if same else None
        self._dynamic()
        self._say("%d seams selected" % len(same), "the seams with the same %s" % {"reverse": "direction", "match": "length check"}[key])
        return sorted(same)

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
    def _fan(a, enda, b, endb, ra=(0.0, 1.0), rb=(0.0, 1.0)):
        us = [k / (SAMPLES - 1.0) for k in range(SAMPLES)]
        return _fracs(a, [ra[0] + (ra[1] - ra[0]) * (u if enda == 0 else 1 - u) for u in us]) + \
            _fracs(b, [rb[0] + (rb[1] - rb[0]) * (u if endb == 0 else 1 - u) for u in us])

    def _guides_3d(self):
        src = self._edges()
        # a seam that is already welded gives stubs of about one mesh edge (its points lie in one panel's pattern): not drawn
        short = 2.0 * self.node.parm("edgelen").eval() if self.node is not None else 0.0
        fans = {"seams": [], "preview": []}
        if src is not None:
            fans["seams"] = [self._fan(src.prim(s["prims"][0]), s["ends"][0], src.prim(s["prims"][1]), s["ends"][1], *s["ranges"])
                             for s in self.seams if s is not None and not s["hidden"]]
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

    def _notch(self, prim, end, rng=(0.0, 1.0)):
        geo = self._edges()
        u = 0.2 if end == 0 else 0.8                      # where MD puts it: a fifth of the way from the end
        p, t = _at(prim, rng, u), _at(prim, rng, u + 0.02) - _at(prim, rng, u - 0.02)
        n = hou.Vector3(-t[1], t[0], 0)
        n = n.normalized() * 0.02 * geo.boundingBox().sizevec().length() if n.length() > 1e-9 else hou.Vector3(0, 0, 0)
        return [p - n, p + n]

    def _links(self, a, enda, b, endb, ra=(0.0, 1.0), rb=(0.0, 1.0)):
        return [[_at(a, ra, enda), _at(b, rb, endb)], [_at(a, ra, 1 - enda), _at(b, rb, 1 - endb)]]

    def _halves(self, items):
        """Polylines of seam halves [(prim number, stretch)]."""
        src = self._edges()
        return _lines([_stretch(src.prim(n), r) for n, r in items]) if src is not None else hou.Geometry()

    # ---- feedback
    def _refresh(self):
        """Everything that depends on the node's seams, then the pointer-dependent part."""
        src, out, node = self._edges(), self.node.geometry() if self.node is not None else None, self.node
        self.seams, self.seam_of, self.on_edge = [], {}, {}
        if src is not None and out is not None and out.findPrimAttrib("seam") is not None and len(out.prims()) == len(src.prims()):
            sides = {}
            arrays = out.findPrimAttrib("st0") is not None
            entry = "seamidx" if out.findPrimAttrib("seamidx") is not None else "seam"   # the entry of Seams it came from
            for p in out.prims():                          # the output has one prim per input edge, in the same order
                if arrays:                                 # every stretch sewn on the edge (Free / 1:N Sewing)
                    for t0, t1, s, side, rev in zip(p.attribValue("st0"), p.attribValue("st1"), p.attribValue("sidx"),
                                                    p.attribValue("sside"), p.attribValue("srev")):
                        sides.setdefault(s, {})[side] = (p.number(), rev, (t0, t1))
                elif p.attribValue(entry) >= 0:
                    sides.setdefault(p.attribValue(entry), {})[p.attribValue("seamside")] = (p.number(), p.attribValue("rev"), (0.0, 1.0))
            for s in range(node.parm("seams").eval()):
                if set(sides.get(s, {})) != {0, 1}:
                    self.seams.append(None)                # a seam the node could not make (its error says why)
                    continue
                (a, _, ra), (b, rev, rb) = sides[s][0], sides[s][1]
                pa = src.prim(a)
                mn, size = self._box(node.parm("panela%d" % (s + 1)).eval())
                rel = node.parmTuple("posa%d" % (s + 1)).eval()
                anchor = hou.Vector3(mn[0] + rel[0] * size[0], mn[1] + rel[1] * size[1], 0)
                enda = 0 if (_pos(pa, 0.25) - anchor).length() <= (_pos(pa, 0.75) - anchor).length() else 1
                hidden = node.parm("hidden%d" % (s + 1))
                self.seams.append({"prims": (a, b), "ends": (enda, enda ^ (1 if rev else 0)), "ranges": (tuple(ra), tuple(rb)),
                                   "panels": (pa.attribValue("panel"), src.prim(b).attribValue("panel")),
                                   "len": (pa.intrinsicValue("measuredperimeter") * (ra[1] - ra[0]), src.prim(b).intrinsicValue("measuredperimeter") * (rb[1] - rb[0])),
                                   "hidden": bool(hidden is not None and hidden.eval()),
                                   "inactive": bool(node.parm("inactive%d" % (s + 1)) is not None and node.evalParm("inactive%d" % (s + 1))),
                                   "name": node.evalParm("sname%d" % (s + 1)) if node.parm("sname%d" % (s + 1)) else "",
                                   "zipper": node.evalParm("zipper%d" % (s + 1)) if node.parm("zipper%d" % (s + 1)) else 0})
                for n, r in ((a, ra), (b, rb)):
                    self.seam_of.setdefault(n, s)
                    self.on_edge.setdefault(n, []).append((r[0], r[1], s))
        if self.selected is not None and (self.selected >= len(self.seams) or self.seams[self.selected] is None):
            self.selected = None
        self.multi = self._chosen() if self.multi else set()
        made = [(i, s) for i, s in enumerate(self.seams) if s is not None and not s["hidden"]]
        halves = lambda keep: [(n, r) for i, s in made if keep(i, s) for n, r in zip(s["prims"], s["ranges"])]
        shown = {"edges": _subset(src, [p.number() for p in src.prims()] if src is not None else []),
                 "long": self._halves(halves(lambda i, s: self.check and abs(s["len"][0] - s["len"][1]) > CHECK)),
                 "notch": _lines([self._notch(src.prim(n), e, r) for i, s in made for n, e, r in zip(s["prims"], s["ends"], s["ranges"])])}
        for k in range(len(SEAM_COLORS)):
            shown["seam%d" % k] = self._halves(halves(lambda i, s: i % len(SEAM_COLORS) == k and not s.get("inactive")))
        shown["seamoff"] = self._halves(halves(lambda i, s: bool(s.get("inactive"))))
        self._show(shown)
        self.cooks = self.node.cookCount() if self.node is not None else -1
        self._dynamic()

    def _dynamic(self, ui_event=None):
        src = self._edges()
        self.pointer_at = self._plane(ui_event) if ui_event is not None else getattr(self, "pointer_at", None)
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
        for i in sorted(self._chosen()) if src is not None else ():
            s = self.seams[i]
            selected += list(zip(s["prims"], s["ranges"]))
            links += self._links(src.prim(s["prims"][0]), s["ends"][0], src.prim(s["prims"][1]), s["ends"][1], *s["ranges"])
        target, box = [], []
        d = self.drag
        if d is not None and d["kind"] == "move" and d["target"] is not None and src is not None:   # where the dragged half goes
            s = self.seams[d["seam"]]
            other, side = s["prims"][1 - d["side"]], d["side"]
            target = [d["target"]]
            ends = (s["ends"][0], s["ends"][1])
            a, b = (src.prim(d["target"]), src.prim(other)) if side == 0 else (src.prim(other), src.prim(d["target"]))
            links = self._links(a, ends[0], b, ends[1], *s["ranges"])
        elif d is not None and d["kind"] == "end" and src is not None:   # Edit Sewing Line Length: the half as it will be
            s = self.seams[d["seam"]]
            rng = list(s["ranges"][d["side"]])
            rng[d["which"]] = d["t"]
            n = s["prims"][d["side"]]
            selected.append((n, tuple(rng)))
            L = src.prim(n).intrinsicValue("measuredperimeter") * (rng[1] - rng[0])
            if s.get("zipper", 0) > 0:                     # Edit Zipper: the blue guide point where the other side is as long
                import garment_zipper
                g = garment_zipper.guide_point(self.node, d["seam"] + 1, d["side"], d["which"], d["t"])
                if g is not None:
                    other_side, t_o = g
                    q = _fracs(src.prim(s["prims"][other_side]), [t_o])[0]
                    k2 = 6.0 * self._pick_radius() / PICK
                    self.zip_guide = [[q + hou.Vector3(k2, 0, 0), q + hou.Vector3(0, k2, 0), q + hou.Vector3(-k2, 0, 0), q + hou.Vector3(0, -k2, 0), q + hou.Vector3(k2, 0, 0)]]
                    self.zip_guide_at = (s["prims"][other_side], t_o)
            if ui_event is not None:
                at = tuple(self.scene_viewer.curViewport().mapToScreen(_fracs(src.prim(n), [d["t"]])[0]))
                other = s["len"][1 - d["side"]]
                self.text = ("%.1f (%.1f / %.1f)" % (abs(L - other) * 1000, L * 1000, other * 1000),
                             (0.35, 0.65, 1.0) if abs(L - other) <= INCH else (1.0, 0.25, 0.2), at)
        elif d is not None and d["kind"] == "box":
            (x0, y0), (x1, y1) = d["start"], d["at"]
            box = [[hou.Vector3(x0, y0, 0), hou.Vector3(x1, y0, 0), hou.Vector3(x1, y1, 0), hou.Vector3(x0, y1, 0), hou.Vector3(x0, y0, 0)]]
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
        chain, guide, lasso = [], list(getattr(self, "zip_guide", None) or []) if d is not None and d["kind"] == "end" else [], []
        if d is None or d["kind"] != "end":
            self.zip_guide = self.zip_guide_at = None
        c = self.chain
        if c is not None and src is not None:              # Free / 1:N Sewing: the stretches picked, the one being picked
            chain = [(e, (t0, t1)) for side in c["sides"] for g in side for e, t0, t1 in g]
            if c["start"] is not None:
                import garment_pattern as gp
                e, t = c["start"]
                q = _fracs(src.prim(e), [t])[0]
                k = 3.0 * self._pick_radius() / PICK
                guide.append([q + hou.Vector3(-k, -k, 0), q + hou.Vector3(k, k, 0)])
                guide.append([q + hou.Vector3(-k, k, 0), q + hou.Vector3(k, -k, 0)])
                if self.at is not None:
                    chain += [(e2, (t0, t1)) for e2, t0, t1 in gp.walk(src, c["start"], self.at) or []]
                    if ui_event is not None:               # the length so far, and side 1's, next to the pointer
                        L = gp.chain_len(src, gp.walk(src, c["start"], self.at) or []) + (self._side_len(c["side"]) if self.tool in MN else 0.0)
                        ref = self._side_len(0) if c["side"] == 1 else 0.0
                        at = tuple(self.scene_viewer.curViewport().mapToScreen(hou.Vector3(self.pointer_at[0], self.pointer_at[1], 0))) if self.pointer_at else (0, 0)
                        self.text = (("%.1f (%.1f / %.1f)" % (abs(ref - L) * 1000, ref * 1000, L * 1000)) if ref > 0 else "%.1f" % (L * 1000),
                                     (0.35, 0.65, 1.0) if ref == 0 or abs(ref - L) <= INCH else (1.0, 0.25, 0.2), at)
                if c["side"] == 1:                         # the blue mark: where the stretch is as long as side 1
                    end = self._guide_end()
                    if end is not None:
                        g = _fracs(src.prim(end[0]), [end[1]])[0]
                        k2 = 2 * k
                        guide.append([g + hou.Vector3(k2, 0, 0), g + hou.Vector3(0, k2, 0), g + hou.Vector3(-k2, 0, 0), g + hou.Vector3(0, -k2, 0), g + hou.Vector3(k2, 0, 0)])
        if c is not None and src is not None and self.tool == "mnsew" and c["side"] == 1 and ui_event is not None and self.pointer_at is not None:
            # M:N Segment Sewing: N so far (and the segment under the pointer) against M, blue up to an inch, then red
            la = self._side_len(0)
            picked = {e for g in c["sides"][1] for e, t0, t1 in g}
            lb = self._side_len(1) + (hover.intrinsicValue("measuredperimeter") if hover is not None and hover.number() not in self.seam_of and hover.number() not in picked else 0.0)
            at = tuple(self.scene_viewer.curViewport().mapToScreen(hou.Vector3(self.pointer_at[0], self.pointer_at[1], 0)))
            self.text = ("%.1f (%.1f / %.1f)" % (abs(la - lb) * 1000, la * 1000, lb * 1000), (0.35, 0.65, 1.0) if abs(la - lb) <= INCH else (1.0, 0.25, 0.2), at)
        if self.lasso:
            pts = [hou.Vector3(x, y, 0) for x, y in self.lasso]
            if self.pointer_at is not None:
                pts.append(hou.Vector3(self.pointer_at[0], self.pointer_at[1], 0))
            lasso = [pts + [pts[0]]] if len(pts) > 1 else []
        self._show({"free": self._halves(chain), "guide": _lines(guide), "lasso": _lines(lasso)})
        self._show({"snap": _lines(mark),
                    "hover": _subset(src, [hover.number()] if hover is not None else []),
                    "first": _lines(notches) if first is None else self._merge(_subset(src, [first.number()]), _lines(notches)),
                    "selected": self._halves(selected),
                    "bad": _subset(src, [self.bad] if self.bad is not None else []),
                    "link": _lines(links),
                    "target": _subset(src, target),
                    "box": _lines(box)})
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
    menu.addRadioStripItem("tool", "free", "Free Sewing (M)")
    menu.addRadioStripItem("tool", "edit", "Edit Sewing (B)")
    menu.addRadioStripItem("tool", "mnsew", "M:N Segment Sewing")
    menu.addRadioStripItem("tool", "mnfree", "M:N Free Sewing")
    menu.addRadioStripItem("tool", "pleatsew", "Pleats Sewing")
    menu.addRadioStripItem("tool", "zipper", "Create Zippers")
    menu.addSeparator()
    menu.addActionItem("freelength", "Free Sewing Length...")
    menu.addActionItem("seamlength", "Sewing Line Length...")
    menu.addActionItem("lasso", "Polygon Lasso Selection")
    menu.addActionItem("invert", "Invert Selection")
    menu.addActionItem("hidesel", "Hide Sewing")
    menu.addActionItem("showall", "Show All Sewing")
    menu.addActionItem("seamoff", "Deactivate Sewing Lines")
    menu.addActionItem("seamon", "Activate Sewing Lines")
    menu.addActionItem("merge", "Merge")
    menu.addSeparator()
    menu.addActionItem("reverse", "Reverse Sewing (Ctrl+B)")
    menu.addActionItem("delete", "Delete Sewing (Del)")
    menu.addActionItem("overlap", "Select Overlapping Sewing...")
    menu.addActionItem("properties", "Properties...")
    menu.addActionItem("addpointstart", "Add Point to Pattern on Start")
    menu.addActionItem("addpointend", "Add Point to Pattern on End")
    menu.addActionItem("addpointboth", "Add Point to Pattern on Start/End")
    menu.addActionItem("openstyle", "Open Sewing Style...")
    menu.addActionItem("savestyle", "Save Sewing Style...")
    same = hou.ViewerStateMenu(MENU + "_same", "Select All with Same Property")
    for item, _, label in SAME:
        same.addActionItem(item, label)
    menu.addMenu(same)
    menu.addSeparator()
    # not "check": a keyword of the menu script the template is compiled to (the whole menu fails to parse)
    menu.addToggleItem("checklength", "Check Sewing Length", False)
    menu.addToggleItem("snappattern", "Snap to Pattern", False)
    menu.addActionItem("drape", "Simulate (Enter)")
    menu.addActionItem("restart", "Simulate from Flat Panels")
    template.bindMenu(menu)
    return template
