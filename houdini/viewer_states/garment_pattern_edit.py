"""Viewer state of the Garment Pattern asset: the pattern tools of Marvelous Designer's 2D window, as its manual
describes them (plan 5.1, section "MD").  One tool is active at a time; its key is MD's.

  H  Polygon            click the points; click the first point again to close the panel.  Press and drag: the point
                        gets two Bezier handles (Illustrator's pen, MD's AI Bezier curve); click the last point again
                        to take its outgoing handle away (the next line leaves it straight), or press it and drag to
                        pull that handle alone.  Ctrl+click makes a curve point, Shift keeps the line (or the handle)
                        horizontal, vertical or at 45 degrees, Del / Backspace takes the last point back, Esc drops the
                        unfinished panel.  The length of every line (mm) is written at its middle.
  S  Rectangle          press, drag, release.  Shift: square.  Ctrl: from the centre.
  A  Transform Pattern  click a panel to select it (Shift: several), drag to move it (Shift: straight), Del deletes.
  Z  Edit Pattern       click a point or a segment (Shift: several), drag to move (Shift: straight), Del deletes points.
  X  Add Point          click on a segment: it is split there by a new point (a Bezier segment keeps its shape).
  V  Edit Curve Point   click on a segment to add a curve point, drag a curve point to move it.
  C  Edit Curvature     press on a segment and drag: Bezier handles grow at both ends and the line bends to follow the
                        pointer (no point is added); drag the end of a handle to fine-tune the curvature.
  Arrow keys            move the selected panels (A) or points (Z, V) by the node's Arrow Key Step; Shift: ten times.
  2D Environment        (menu, and the node's parameters)
    Fix Grid Display    a grid of Grid Spacing is drawn, the same spacing at every zoom.
    Snap to Grid        points drawn or dragged land on the grid of Grid Spacing.
    Snap to Pattern     points drawn or dragged land on a nearby point (corner, curve point, middle of a segment) or
                        line of the other panels.
    Smart Guide         a point drawn or dragged, or a panel moved, lines up with the X or Y of a nearby point or panel
                        centre; a dashed guide line shows it.
  Delete All Curve Points  (menu) the selected segments (Z) become straight (curve points and Bezier handles go).
  Change Length         (menu) the one selected segment (Z) gets the length typed (mm), keeping its start, middle
                        or end in place.
  N / B                 Segment Sewing / Edit Sewing of the Garment Sew node this pattern feeds.
  Right mouse button    the same as a menu.

Every edit is one undo step and is written to the node's hidden `pattern` parameter (garment_pattern.py), so the
panels' mesh in this view follows while dragging.  The garment view follows at once while a Garment Sim node is
simulated (the solver takes the new mesh in under a second)."""
import math
import time

import hou

import garment_pattern as gp

NAME = "garment_pattern_edit"
MENU = "garment_pattern_menu"
PICK = 9.0                                    # pixels within which a point or a line is hit
CLOSE = 6.0                                   # pixels within which a click on the first point closes a polygon
SNAP = 10.0                                   # pixels within which Snap to Pattern takes a point or a line
GUIDE = 6.0                                   # pixels within which Smart Guide lines a point up
PULL = 3.0                                    # pixels a press must be dragged to give the point handles
TOOLS = (("polygon", "Polygon", "h", "Polygon: click the points, click the first point again to close.  Drag: Bezier handles; click the last point: break.  Ctrl+click: curve point.  Shift: straight.  Del: back.  Esc: drop"),
         ("rect", "Rectangle", "s", "Rectangle: press, drag, release.  Shift: square.  Ctrl: from the centre"),
         ("move", "Transform Pattern", "a", "Transform Pattern: click a panel (Shift: several), drag to move it, Del deletes it"),
         ("edit", "Edit Pattern", "z", "Edit Pattern: click a point or a segment (Shift: several), drag to move it, Del deletes points"),
         ("addpoint", "Add Point", "x", "Add Point: click on a segment to split it there"),
         ("curve", "Edit Curve Point", "v", "Edit Curve Point: click on a segment to add a curve point, drag a curve point to move it"),
         ("bend", "Edit Curvature", "c", "Edit Curvature: press on a segment and drag to bend it; drag the end of a handle to adjust it"))
KEYS = {t[2]: t[0] for t in TOOLS}
ARROWS = {"uparrow": (0, 1), "downarrow": (0, -1), "leftarrow": (-1, 0), "rightarrow": (1, 0)}
SEW_KEYS = {"n": "sew", "b": "edit"}
ENV = (("fixgrid", "Fix Grid Display"), ("snapgrid", "Snap to Grid"), ("snappattern", "Snap to Pattern"), ("smartguide", "Smart Guide"))
LINES = (("grid", (0.3, 0.3, 0.3), 1.0, False), ("gridmajor", (0.42, 0.42, 0.42), 1.0, False),   # drawn in this order
         ("outline", (0.95, 0.95, 0.95), 2.0, False), ("selline", (1.0, 0.95, 0.2), 5.0, False), ("hoverline", (1.0, 1.0, 1.0), 6.0, False),
         ("draft", (1.0, 0.75, 0.1), 3.0, False), ("handles", (0.3, 0.9, 1.0), 1.5, False), ("smart", (1.0, 0.3, 0.85), 1.5, True))
POINTS = (("corners", (0.95, 0.95, 0.95), 5.0, "LinearSquare"), ("curves", (0.3, 0.9, 1.0), 4.0, "LinearCircle"),
          ("selpts", (1.0, 0.95, 0.2), 7.0, "LinearSquare"), ("hoverpt", (1.0, 1.0, 1.0), 8.0, "Ring"), ("draftpts", (1.0, 0.75, 0.1), 5.0, "LinearSquare"),
          ("handletips", (0.3, 0.9, 1.0), 5.0, "LinearCircle"), ("snappt", (1.0, 0.3, 0.85), 10.0, "Ring"))


def _near(p, a, b):
    """(distance, closest point) from p to the segment a-b, all (x, y)."""
    return gp._seg_near(p, a, b)


def _geo(polys, points=False):
    g = hou.Geometry()
    if points:
        g.createPoints([(p[0], p[1], 0.0) for p in polys])
        return g
    for pts in polys:
        if len(pts) < 2:
            continue
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([(q[0], q[1], 0.0) for q in pts]):
            poly.addVertex(p)
    return g


def _straight(pos, origin):
    """pos on the horizontal, vertical or 45 degree line through origin."""
    dx, dy = pos[0] - origin[0], pos[1] - origin[1]
    ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    L = dx * math.cos(ang) + dy * math.sin(ang)
    return (origin[0] + L * math.cos(ang), origin[1] + L * math.sin(ang))


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.tool, self.panels, self.nextid, self.lines = None, "edit", [], 1, []
        self.sel_pts, self.sel_panels, self.hover = set(), set(), None        # point ids, panel indices, ("pt"|"edge"|"panel"|"handle", ...)
        self.draft, self.cursor, self.drag, self.text = [], None, None, None   # polygon being drawn, pointer, drag in progress
        self.labels, self.closing = [], False              # (text, position) of the lengths shown; pointer snapped to the first point
        self.acted, self.drag_end, self.cooks, self.view_type = 0.0, 0.0, -1, None
        self.snapped, self.smart, self.ortho = None, [], None   # Snap to Pattern target, Smart Guide lines, Houdini's own grid before Fix Grid
        self.guides = {}
        for key, color, width, dashed in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            params = {"color1": hou.Vector4(color + (1.0,)), "line_width": width}
            if dashed:
                params["style"] = hou.drawableGeometryLineStyle.Dash1
            d.setParams(params)
            self.guides[key] = d
        for key, color, radius, style in POINTS:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "radius": radius, "style": getattr(hou.drawableGeometryPointStyle, style)})
            self.guides[key] = d
        self.label = hou.TextDrawable(scene_viewer, state_name + "_label")
        self.label.show(True)

    # ---- lifecycle
    def onEnter(self, kwargs):
        self._start(kwargs["node"])

    def onGenerate(self, kwargs):
        node = hou.node(getattr(hou.session, "_garment_pattern_node", "") or "") or self.scene_viewer.currentNode()
        self._start(node if node is not None and node.type().name() == "garment_pattern" else None)

    def _start(self, node):
        self.node = node
        self.sel_pts, self.sel_panels, self.hover, self.draft, self.drag, self.text = set(), set(), None, [], None, None
        self._load()
        self._front_view()
        if node is None:
            self._say("No Garment Pattern", "select a Garment Pattern node and press its Edit in Viewport button")
            self._redraw()
            return
        self._tool(gp.asked_tool("_garment_pattern_tool") or ("edit" if self.panels else "polygon"))

    def onResume(self, kwargs):
        self._load()
        self._redraw()

    def onInterrupt(self, kwargs):
        self._end_drag()
        self.hover, self.text = None, None
        self._redraw()

    def onExit(self, kwargs):
        self._end_drag()
        for d in self.guides.values():
            d.show(False)
        self.label.show(False)
        self._ortho_grid(False)
        if self.view_type is not None:
            self.scene_viewer.curViewport().changeType(self.view_type)
            self._others(1)
            self.view_type = None

    def onParmChangeEvent(self, kwargs):
        """The node's 2D Environment parameters changed in the parameter pane."""
        if kwargs.get("parm_name") in dict(ENV) or kwargs.get("parm_name") == "gridsize":
            self._redraw()

    def _others(self, mode):
        hou.hscript("vieweroption -a %d %s.%s.world" % (mode, hou.ui.curDesktop().name(), self.scene_viewer.name()))

    def _front_view(self):
        """The pattern lies in the XY plane: draw in a front view with the other objects hidden, put both back on exit."""
        vp = self.scene_viewer.curViewport()
        if self.node is None or vp.type() == hou.geometryViewportType.Front:
            return
        self.view_type = vp.type()
        vp.changeType(hou.geometryViewportType.Front)
        self._others(0)

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        for d in self.guides.values():
            d.draw(handle)
        vp = self.scene_viewer.curViewport()
        for text, at in self.labels:                       # lengths at the middle of the lines, as in MD
            s = vp.mapToScreen(hou.Vector3(at[0], at[1], 0))
            self.label.draw(handle, {"text": "<font size=4><b>%s</b></font>" % text, "color1": hou.Color((0.35, 0.65, 1.0)),
                                     "translate": hou.Vector3(s[0] + 6, s[1] + 6, 0)})

    # ---- model
    def _load(self):
        self.panels, self.nextid = gp.load(self.node) if self.node is not None else ([], 1)
        self.lines = [gp.outline(p) for p in self.panels]
        ids = {p[3] for panel in self.panels for p in panel["pts"]}
        self.sel_pts &= ids
        self.sel_panels = {i for i in self.sel_panels if i < len(self.panels)}
        self.cooks = self.node.cookCount() if self.node is not None else -1

    def _commit(self, label=None):
        """Write the panels to the node; with a label as one undo step (a drag has its own undo block)."""
        if label:
            with hou.undos.group("Garment Pattern: " + label):
                gp.store(self.node, self.panels, self.nextid)
        else:
            gp.store(self.node, self.panels, self.nextid)
        self.lines = [gp.outline(p) for p in self.panels]
        self._redraw()

    def _point(self, pid):
        for panel in self.panels:
            for p in panel["pts"]:
                if p[3] == pid:
                    return p
        return None

    def _radius(self, pixels=PICK):
        vp = self.scene_viewer.curViewport()
        scale = (vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length()   # pixels per metre
        return pixels / max(scale, 1e-6)

    def _hit_point(self, pos, r, kind=None):
        best = None
        for pi, panel in enumerate(self.panels):
            for i, p in enumerate(panel["pts"]):
                d = math.hypot(p[0] - pos[0], p[1] - pos[1])
                if d <= r and (kind is None or p[2] == kind) and (best is None or d < best[0]):
                    best = (d, pi, i)
        return best and best[1:]

    def _hit_edge(self, pos, r):
        """(panel, edge index, control indices, control segment, closest point) of the line under the pointer."""
        best = None
        for pi, lines in enumerate(self.lines):
            for k, run, eid, line in lines:
                for j in range(len(line) - 1):
                    d, q = _near(pos, line[j], line[j + 1])
                    if d <= r and (best is None or d < best[0]):
                        best = (d, pi, k, run, line[j][2], q)
        return best and best[1:]

    def _hit_panel(self, pos):
        for pi in reversed(range(len(self.lines))):
            ring = [q for k, run, eid, line in self.lines[pi] for q in line[:-1]]
            inside = False
            for j in range(len(ring)):
                a, b = ring[j], ring[(j + 1) % len(ring)]
                if (a[1] > pos[1]) != (b[1] > pos[1]) and pos[0] < a[0] + (pos[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                    inside = not inside
            if inside:
                return pi
        return None

    def _handles(self):
        """The Bezier handles shown: [(point id, side, anchor (x, y), tip (x, y))].  Edit Curvature shows every handle,
        Polygon those of the panel being drawn (id None), the other tools those of the selected points."""
        out = []
        if self.tool == "polygon":
            pts = [(i, p) for i, p in enumerate(self.draft)]
            return [(i, side, (p[0], p[1]), (p[0] + h[0], p[1] + h[1])) for i, p in pts for side in (gp.IN, gp.OUT) for h in [gp.handle(p, side)] if h]
        if self.tool == "move":
            return out
        for panel in self.panels:
            for p in panel["pts"]:
                if self.tool == "bend" or p[3] in self.sel_pts:
                    for side in (gp.IN, gp.OUT):
                        h = gp.handle(p, side)
                        if h:
                            out.append((p[3], side, (p[0], p[1]), (p[0] + h[0], p[1] + h[1])))
        return out

    def _hit_handle(self, pos, r):
        """(point id, side) of the handle end under the pointer, or None."""
        best = None
        for pid, side, anchor, tip in self._handles():
            d = math.hypot(tip[0] - pos[0], tip[1] - pos[1])
            if d <= r and (best is None or d < best[0]):
                best = (d, pid, side)
        return best and best[1:]

    # ---- where a point drawn or dragged lands: 2D Environment
    def _env(self, name):
        return bool(self.node is not None and self.node.evalParm(name))

    def _grid(self, pos):
        """Snap to Grid when the node has it on."""
        return gp.snap_grid(pos, self.node.evalParm("gridsize")) if self._env("snapgrid") else tuple(pos[:2])

    def _place(self, lead, exclude=(), extra=()):
        """The shift (dx, dy) that the 2D Environment gives a point drawn or dragged to `lead` (and the points `extra`
        that move with it): onto a point or line of another panel (Snap to Pattern), else onto the grid (Snap to Grid)
        and then in line with a nearby point (Smart Guide).  `exclude`: ids of the points that move."""
        self.snapped, self.smart = None, []
        if self._env("snappattern"):
            hit = gp.snap_to_pattern(lead, self.panels, self._radius(SNAP), exclude)
            if hit is not None:
                self.snapped = hit[0]
                return hit[0][0] - lead[0], hit[0][1] - lead[1]
        g = self._grid(lead)
        dx, dy = g[0] - lead[0], g[1] - lead[1]
        if self._env("smartguide"):
            refs = gp.guide_refs(self.panels, exclude) + [(p[0], p[1]) for p in self.draft]
            moving = [(p[0] + dx, p[1] + dy) for p in [lead] + list(extra)]
            ex, ey, self.smart = gp.smart_guide(moving, refs, self._radius(GUIDE))
            dx, dy = dx + ex, dy + ey
        return dx, dy

    def _snap(self, pos, origin, shift, exclude=()):
        """With Shift: on the horizontal, vertical or 45 degree line through origin.  Then the 2D Environment."""
        p = _straight(pos, origin) if shift and origin is not None else (pos[0], pos[1])
        dx, dy = self._place(p, exclude)
        return (p[0] + dx, p[1] + dy)

    # ---- mouse
    def onMouseEvent(self, kwargs):
        ev = kwargs["ui_event"]
        reason, dev = ev.reason(), ev.device()
        origin, direction = ev.ray()
        if self.node is None or abs(direction[2]) < 1e-6:
            return False
        hit = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)
        pos = (hit[0], hit[1])
        try:
            shift, ctrl, screen = dev.isShiftKey(), dev.isCtrlKey(), (dev.mouseX(), dev.mouseY())
        except AttributeError:                             # a made-up event of a test
            shift, ctrl, screen = getattr(dev, "shift", False), getattr(dev, "ctrl", False), tuple(self.scene_viewer.curViewport().mapToScreen(hit))
        if self.drag is None and reason == hou.uiEventReason.Located and self.node.cookCount() != self.cooks:
            self._load()                                   # changed outside this tool (undo, another viewer)
        if reason == hou.uiEventReason.Changed:
            self.drag_end = time.monotonic()
        return bool(getattr(self, "_m_" + self.tool)(reason, pos, shift, ctrl, screen))

    def _click(self, reason):
        """True once per click: a real click arrives as Picked alone, a press that moves as Start, Active, Changed."""
        now = time.monotonic()
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        if now - self.acted < 0.3 or (reason == hou.uiEventReason.Picked and now - self.drag_end < 0.3):
            return False
        self.acted = now
        return True

    def _m_polygon(self, reason, pos, shift, ctrl, screen):
        if self.drag is not None and "pull" in self.drag:  # a press that drags handles out of the point it placed
            if reason == hou.uiEventReason.Active:
                self._pull(pos, shift)
            elif reason == hou.uiEventReason.Changed:
                close = self.drag["pull"] == "close"
                self.drag = None
                if close:
                    self._close_draft()
            self._redraw()
            return True
        p = self._snap(pos, self.draft[-1] if self.draft else None, shift)
        if reason == hou.uiEventReason.Located:
            self.closing = self._closes(pos)               # the pointer snaps to the first point, which lights up
            self.cursor = self.draft[0] if self.closing else p
            self._redraw()
            return False
        if not self._click(reason):
            return False
        start = reason == hou.uiEventReason.Start
        if self._closes(pos):
            if start:                                      # a drag on the first point shapes its handles; the release closes
                self.drag = {"pull": "close", "at": 0}
                self._redraw()
            else:
                self._close_draft()
        elif self.draft and math.hypot(pos[0] - self.draft[-1][0], pos[1] - self.draft[-1][1]) <= self._radius(CLOSE):
            gp.set_handle(self.draft[-1], gp.OUT, None)    # the last point again: no outgoing handle, the next line leaves it straight
            if start:                                      # and a drag pulls that handle alone (a corner of two curves)
                self.drag = {"pull": "out", "at": len(self.draft) - 1}
            self._say("Corner", "the next line leaves this point straight (drag from it: a handle of its own)")
            self._redraw()
        elif not self.draft or math.hypot(p[0] - self.draft[-1][0], p[1] - self.draft[-1][1]) > 1e-4:
            self.draft.append([p[0], p[1], gp.CURVE if ctrl and self.draft else gp.CORNER, None])
            if start:
                self.drag = {"pull": "both", "at": len(self.draft) - 1}
            self.sel_panels = set()
            self._redraw()
        return True

    def _pull(self, pos, shift):
        """Drag out the handles of the point the press placed: the outgoing one follows the pointer, the incoming one
        mirrors it ("both", "close"), or the outgoing one alone ("out")."""
        d = self.drag
        pt = self.draft[d["at"]]
        q = _straight(pos, pt) if shift else pos
        h = (q[0] - pt[0], q[1] - pt[1])
        if math.hypot(h[0], h[1]) < self._radius(PULL):     # a press that hardly moved is a click
            h = None
        gp.set_handle(pt, gp.OUT, h)
        if d["pull"] != "out":
            gp.set_handle(pt, gp.IN, (-h[0], -h[1]) if h else None)

    def _close_draft(self):
        self.nextid = gp.add_panel(self.panels, self.nextid, self.draft)
        name, self.draft, self.closing, self.cursor = self.panels[-1]["name"], [], False, None
        self.sel_panels = {len(self.panels) - 1}           # the new panel is shown selected, as in MD
        self._commit("polygon")
        self._say("Panel %s" % name, "panel %s made.  Draw the next one, or Z: Edit Pattern, N: Segment Sewing" % name)

    def _closes(self, pos):
        """The pointer is on the first point of the polygon being drawn (MD closed at 3 pixels and not at 12)."""
        return len(self.draft) >= 3 and math.hypot(pos[0] - self.draft[0][0], pos[1] - self.draft[0][1]) <= self._radius(CLOSE)

    def _rect(self, a, b, shift, ctrl):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if shift:
            side = max(abs(dx), abs(dy))
            dx, dy = math.copysign(side, dx), math.copysign(side, dy)
        x0, y0 = (a[0] - dx, a[1] - dy) if ctrl else a
        x1, y1 = a[0] + dx, a[1] + dy
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    def _m_rect(self, reason, pos, shift, ctrl, screen):
        pos = self._snap(pos, None, False)
        if reason == hou.uiEventReason.Start:
            self.drag, self.sel_panels = {"rect": pos}, set()
        elif reason == hou.uiEventReason.Active and self.drag is not None:
            c = self._rect(self.drag["rect"], pos, shift, ctrl)
            self.cursor = c
            self._redraw()
        elif reason == hou.uiEventReason.Changed and self.drag is not None:
            c = self._rect(self.drag["rect"], pos, shift, ctrl)
            self.drag, self.cursor, self.text, self.smart, self.snapped = None, None, None, [], None
            if abs(c[1][0] - c[0][0]) > 0.002 and abs(c[2][1] - c[1][1]) > 0.002:
                self.nextid = gp.add_panel(self.panels, self.nextid, c)
                self.sel_panels = {len(self.panels) - 1}
                self._commit("rectangle")
                self._say("Panel %s" % self.panels[-1]["name"], "panel %s made" % self.panels[-1]["name"])
            else:
                self._redraw()
        elif reason == hou.uiEventReason.Picked:
            self._say("Drag to draw", "Rectangle: press, drag and release")
        else:
            self._redraw()                                 # where the corner would land (Snap, Smart Guide)
            return False
        return True

    def _select(self, ids, shift):
        ids = set(ids)
        if shift:
            self.sel_pts ^= ids
        elif not ids <= self.sel_pts:
            self.sel_pts = ids

    def _drag_points(self, reason, pos, shift, label):
        """Move the selected points with the pointer: Start opens the undo block, Changed closes it.  The point nearest
        the press leads: it takes the 2D Environment's snapping, the rest keep their places to it."""
        if reason == hou.uiEventReason.Start and self.sel_pts:
            self.scene_viewer.beginStateUndo("Garment Pattern: " + label)
            orig = {pid: tuple(self._point(pid)[:2]) for pid in self.sel_pts}
            lead = min(sorted(orig), key=lambda pid: math.hypot(orig[pid][0] - pos[0], orig[pid][1] - pos[1]))
            centres = [gp.centre(self.panels[i]["pts"]) for i in sorted(self.sel_panels)]
            self.drag = {"start": pos, "orig": orig, "lead": lead, "centres": centres}
        elif reason == hou.uiEventReason.Active and self.drag is not None and "orig" in self.drag:
            d = self.drag
            p = _straight(pos, d["start"]) if shift else pos
            dx, dy = p[0] - d["start"][0], p[1] - d["start"][1]
            lx, ly = d["orig"][d["lead"]]
            extra = [(x + dx, y + dy) for pid, (x, y) in d["orig"].items() if pid != d["lead"]] + [(x + dx, y + dy) for x, y in d["centres"]]
            ex, ey = self._place((lx + dx, ly + dy), set(d["orig"]), extra)
            for pid, (x, y) in d["orig"].items():
                pt = self._point(pid)
                pt[0], pt[1] = x + dx + ex, y + dy + ey
            self._commit()
        elif reason == hou.uiEventReason.Changed:
            self._end_drag()

    def _end_drag(self):
        if self.drag is not None and ("orig" in self.drag or self.drag.get("undo")):
            self.scene_viewer.endStateUndo()
        self.drag, self.cursor, self.smart, self.snapped = None, None, [], None

    def _m_move(self, reason, pos, shift, ctrl, screen):
        if reason == hou.uiEventReason.Located:
            pi = self._hit_panel(pos)
            self._hover(None if pi is None else ("panel", pi))
            return False
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            pi = self._hit_panel(pos)
            if pi is None:
                if not shift:
                    self.sel_panels = set()
            elif shift:
                self.sel_panels ^= {pi}
            elif pi not in self.sel_panels:
                self.sel_panels = {pi}
            self.sel_pts = {p[3] for i in self.sel_panels for p in self.panels[i]["pts"]}
            if pi is not None:
                self._say("Panel %s" % self.panels[pi]["name"], "panel %s selected: drag to move it, Del deletes it" % self.panels[pi]["name"])
        self._drag_points(reason, pos, shift, "move panel")
        self._redraw()
        return True

    def _m_edit(self, reason, pos, shift, ctrl, screen):
        r = self._radius()
        if reason == hou.uiEventReason.Located:
            hp = self._hit_point(pos, r)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            return False
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            hp = self._hit_point(pos, r)
            he = None if hp else self._hit_edge(pos, r)
            ids = [self.panels[hp[0]]["pts"][hp[1]][3]] if hp else [self.panels[he[0]]["pts"][i][3] for i in he[2]] if he else []
            if ids:
                self._select(ids, shift)
            elif not shift:
                self.sel_pts = set()
            self.sel_panels = set()
        self._drag_points(reason, pos, shift, "move points")
        self._redraw()
        return True

    def _insert(self, he, kind):
        """A new point on the line of hit `he` (a Bezier span is split where it is); -> its id."""
        pi, k, run, span, q = he
        pid, self.nextid = self.nextid, self.nextid + 1
        gp.split(self.panels[pi], run, span, q, kind, pid)
        return pid

    def _m_addpoint(self, reason, pos, shift, ctrl, screen):
        he = self._hit_edge(pos, self._radius())
        if reason == hou.uiEventReason.Located:
            self.cursor = he[4] if he else None
            self._hover(("edge",) + he[:2] if he else None)
            return False
        if not self._click(reason):
            return False
        if he is None:
            self._say("No line there", "Add Point: click on a segment of a panel")
            return False
        self.sel_pts, self.cursor = {self._insert(he, gp.CORNER)}, None
        self._commit("add point")
        self._say("Point added", "the segment is split at the new point")
        return True

    def _m_curve(self, reason, pos, shift, ctrl, screen):
        r = self._radius()
        if reason == hou.uiEventReason.Located:
            hp = self._hit_point(pos, r, gp.CURVE)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            return False
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            hp = self._hit_point(pos, r, gp.CURVE)
            he = None if hp else self._hit_edge(pos, r)
            if hp:
                self.sel_pts = {self.panels[hp[0]]["pts"][hp[1]][3]}
            elif he:
                if reason == hou.uiEventReason.Start:
                    self.scene_viewer.beginStateUndo("Garment Pattern: curve")
                self.sel_pts = {self._insert(he, gp.CURVE)}
                self._commit(None if reason == hou.uiEventReason.Start else "curve point")
                if reason == hou.uiEventReason.Start:      # the insert and the drag are one undo step
                    orig = {pid: tuple(self._point(pid)[:2]) for pid in self.sel_pts}
                    self.drag = {"start": pos, "orig": orig, "lead": min(orig), "centres": []}
                    self._redraw()
                    return True
            else:
                self.sel_pts = set()
                self._say("No line there", "press on a segment of a panel")
        self._drag_points(reason, pos, False, "curve")
        self._redraw()
        return True

    def _m_bend(self, reason, pos, shift, ctrl, screen):
        """Edit Curvature: a press on a line and a drag bends it with Bezier handles at the ends of the span pressed
        (for a straight segment: its two corners); a press on the end of a handle drags that handle."""
        r = self._radius()
        d = self.drag
        if d is not None and "bend" in d:
            if reason == hou.uiEventReason.Active:
                if d["bend"] == "handle":
                    self._drag_handle(pos, shift)
                else:
                    B = d["B"]
                    c1, c2 = gp.bend(B, d["t"], (pos[0] - d["start"][0], pos[1] - d["start"][1]))
                    gp.set_handle(d["a"], gp.OUT, (c1[0] - B[0][0], c1[1] - B[0][1]))
                    gp.set_handle(d["b"], gp.IN, (c2[0] - B[3][0], c2[1] - B[3][1]))
                self._commit()
            elif reason == hou.uiEventReason.Changed:
                self._end_drag()
                self._redraw()
            return True
        if reason == hou.uiEventReason.Located:
            hh = self._hit_handle(pos, r)
            he = None if hh else self._hit_edge(pos, r)
            self._hover(("handle",) + hh if hh else ("edge",) + he[:2] if he else None)
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        hh = self._hit_handle(pos, r)
        he = None if hh else self._hit_edge(pos, r)
        if hh:
            pt = self._point(hh[0])
            other = gp.OUT if hh[1] == gp.IN else gp.IN
            h, o = gp.handle(pt, hh[1]), gp.handle(pt, other)
            smooth = bool(o) and abs(h[0] * o[1] - h[1] * o[0]) <= 1e-3 * math.hypot(*h) * math.hypot(*o) and h[0] * o[0] + h[1] * o[1] < 0
            if reason == hou.uiEventReason.Start:
                self.scene_viewer.beginStateUndo("Garment Pattern: curvature")
                self.drag = {"bend": "handle", "pt": pt, "side": hh[1], "smooth": smooth, "undo": True}
            self._say("Handle", "drag the end of the handle to change the curvature")
        elif he:
            pi, k, run, span, q = he
            pts = self.panels[pi]["pts"]
            a, b = pts[run[span]], pts[run[span + 1]]
            self.sel_pts, self.sel_panels = {a[3], b[3]}, set()
            if reason == hou.uiEventReason.Start:
                self.scene_viewer.beginStateUndo("Garment Pattern: curvature")
                B = gp.bezier([pts[i] for i in run], span)
                self.drag = {"bend": "line", "a": a, "b": b, "B": B, "t": gp.nearest_t(B, q), "start": pos, "undo": True}
            self._say("Edit Curvature", "drag to bend the segment; the ends of its handles adjust it")
        else:
            self.sel_pts = set()
            self._say("No line there", "press on a segment of a panel and drag")
        self._redraw()
        return True

    def _drag_handle(self, pos, shift):
        """The dragged handle's end follows the pointer (Shift: at 0, 45, 90 degrees); the point's other handle stays
        in line with it if it was (a smooth point), keeping its length."""
        d = self.drag
        pt = d["pt"]
        q = _straight(pos, pt) if shift else pos
        h = (q[0] - pt[0], q[1] - pt[1])
        gp.set_handle(pt, d["side"], h)
        other = gp.OUT if d["side"] == gp.IN else gp.IN
        o = gp.handle(pt, other)
        L = math.hypot(h[0], h[1])
        if d["smooth"] and o and L > 1e-9:
            k = math.hypot(o[0], o[1]) / L
            gp.set_handle(pt, other, (-h[0] * k, -h[1] * k))

    def _hover(self, hover):
        if hover != self.hover or self.cursor is not None:
            self.hover = hover
            self._redraw()

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if key in KEYS:
            self._tool(KEYS[key])
        elif key in SEW_KEYS:
            self._sew(SEW_KEYS[key])
        elif key in ("del", "delete", "backspace"):
            self._delete()
        elif key.split("+")[-1] in ARROWS and self.sel_pts and self.tool != "polygon":
            dx, dy = ARROWS[key.split("+")[-1]]
            step = self.node.evalParm("arrowstep") * (10 if key.startswith("shift+") else 1)
            gp.move_points(self.panels, self.sel_pts, dx * step, dy * step)
            self._commit("arrow keys")
        elif key in ("esc", "escape") and (self.draft or self.sel_pts or self.sel_panels):
            self.draft, self.sel_pts, self.sel_panels, self.text = [], set(), set(), None
            if self.drag is not None and "pull" in self.drag:
                self.drag = None
            self._redraw()
        else:
            return False
        return True

    def onMenuPreOpen(self, kwargs):
        try:
            if kwargs["menu"] == "tool":
                kwargs["menu_states"]["value"] = self.tool
        except Exception:
            pass
        states = kwargs.get("menu_item_states") or {}
        for item, label in ENV:                            # the 2D Environment submenu shows the node's toggles
            try:
                states[item]["value"] = self._env(item)
            except Exception:
                pass

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        if item == "tool":
            v = kwargs.get("tool")
            self._tool(TOOLS[v][0] if isinstance(v, int) else v)
        elif item in dict(ENV):
            self._set_env(item, bool(kwargs.get(item, not self._env(item))))
        elif item == "delete":
            self._delete()
        elif item == "length":
            self._change_length()
        elif item == "flatten":
            n = gp.drop_curve_points(self.panels, self.sel_pts)
            self.sel_pts &= {p[3] for panel in self.panels for p in panel["pts"]}
            if n:
                self._commit("delete all curve points")
            self._say("Straight" if n else "No curve points", "%d curve points and handles deleted" % n if n else "select a curved segment (Z) first")
        elif item in ("sew", "editsew"):
            self._sew("sew" if item == "sew" else "edit")
        elif item == "drape":
            import garment_tools
            garment_tools.drape(gp.downstream(self.node))

    def _set_env(self, name, on):
        """A 2D Environment toggle of the menu: written to the node's parameter of that name (one undo step)."""
        if self.node is None:
            return
        with hou.undos.group("Garment Pattern: " + dict(ENV)[name]):
            self.node.parm(name).set(int(on))
        self._redraw()
        self._say("%s %s" % (dict(ENV)[name], "on" if on else "off"))

    def _selected_edge(self):
        """(panel index, control indices) of the one segment whose two ends are selected, or None."""
        found = [(pi, run) for pi, panel in enumerate(self.panels) for run, eid in gp.edges(panel)
                 if panel["pts"][run[0]][3] in self.sel_pts and panel["pts"][run[-1]][3] in self.sel_pts]
        return found[0] if len(found) == 1 else None

    def _change_length(self):
        hit = self._selected_edge()
        if hit is None:
            self._say("Select one segment", "Change Length: Z, click one segment, then right mouse button > Change Length")
            return
        pi, run = hit
        old = gp.edge_length(self.panels[pi], run)
        button, text = hou.ui.readInput("Length of the segment (mm), now %.1f mm" % (old * 1000), buttons=("Keep Start", "Keep Middle", "Keep End", "Cancel"),
                                        default_choice=0, close_choice=3, title="Change Length", initial_contents="%.1f" % (old * 1000))
        try:
            length = float(text) / 1000
        except ValueError:
            length = 0.0
        if button == 3 or length <= 0:
            return
        gp.set_length(self.panels[pi], run, length, ("start", "middle", "end")[button])
        self._commit("change length")
        self._say("%.1f mm" % (length * 1000), "the segment was %.1f mm, now %.1f mm" % (old * 1000, length * 1000))

    def _tool(self, tool):
        info = {t[0]: t for t in TOOLS}.get(tool)
        if info is None:
            return
        self._end_drag()
        self.tool, self.draft, self.hover, self.text, self.cursor, self.closing = tool, [], None, None, None, False
        if tool != "move":
            self.sel_panels = set()
        self._say(info[1], info[3] + ".  Right mouse button: menu")
        self._redraw()

    def _sew(self, tool):
        sew = gp.downstream(self.node) if self.node is not None else None
        if sew is None:
            self._say("No Garment Sew", "connect a Garment Sew node to this pattern to sew it")
            return
        import hdefereval, garment_tools                   # leave this state after the handler returns
        hdefereval.executeDeferred(garment_tools.pick_seams, sew, tool)

    def _delete(self):
        if self.tool == "polygon":
            if self.draft:
                self.draft.pop()
                self.drag = None
                self._redraw()
            return
        if self.tool == "move" and self.sel_panels:
            names = [self.panels[i]["name"] for i in sorted(self.sel_panels)]
            self.panels = [p for i, p in enumerate(self.panels) if i not in self.sel_panels]
            self.sel_panels, self.sel_pts = set(), set()
            self._commit("delete panel")
            self._say("Panel deleted", "deleted: %s" % ", ".join(names))
        elif self.sel_pts:
            for panel in self.panels:
                panel["pts"] = [p for p in panel["pts"] if p[3] not in self.sel_pts]
            gone = [p["name"] for p in self.panels if len(p["pts"]) < 3]
            self.panels = [p for p in self.panels if len(p["pts"]) >= 3]
            n, self.sel_pts, self.sel_panels = len(self.sel_pts), set(), set()
            self._commit("delete points")
            self._say("Deleted", "%d points deleted%s" % (n, (" (panel %s is gone: fewer than 3 points)" % ", ".join(gone)) if gone else ""))

    # ---- feedback
    def _view_box(self):
        """(xmin, ymin, xmax, ymax) of the pattern plane in the view, widened by a view on each side so a pan stays
        covered, joined with the panels."""
        vp = self.scene_viewer.curViewport()
        x, y, w, h = vp.size()
        corners = []
        for sx, sy in ((0, 0), (w, h)):
            direction, origin = vp.mapToWorld(sx, sy)
            if abs(direction[2]) < 1e-9:
                return None
            p = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)
            corners.append((p[0], p[1]))
        x0, x1 = sorted(c[0] for c in corners)
        y0, y1 = sorted(c[1] for c in corners)
        bw, bh = x1 - x0, y1 - y0
        box = [x0 - bw, y0 - bh, x1 + bw, y1 + bh]
        pts = [p for panel in self.panels for p in panel["pts"]]
        if pts:
            box = [min(box[0], min(p[0] for p in pts)), min(box[1], min(p[1] for p in pts)),
                   max(box[2], max(p[0] for p in pts)), max(box[3], max(p[1] for p in pts))]
        return box

    def _ortho_grid(self, fixed):
        """Houdini's own grid of the front view zooms its spacing; it is hidden while Fix Grid Display draws ours."""
        try:
            settings = self.scene_viewer.curViewport().settings()
            if fixed and self.ortho is None:
                self.ortho = settings.displayOrthoGrid()
                settings.setDisplayOrthoGrid(False)
            elif not fixed and self.ortho is not None:
                settings.setDisplayOrthoGrid(self.ortho)
                self.ortho = None
        except (AttributeError, hou.Error):
            pass

    def _grid_lines(self):
        """Fix Grid Display: (minor, major) lines of the grid of Grid Spacing over the view."""
        fixed = self._env("fixgrid")
        self._ortho_grid(fixed)
        box = self._view_box() if fixed else None
        return gp.grid_lines(box, self.node.evalParm("gridsize")) if box else ([], [])

    def _redraw(self):
        pts = [p for panel in self.panels for p in panel["pts"]]
        full = [line for pi, lines in enumerate(self.lines) for k, run, eid, line in lines
                if pi in self.sel_panels or (len(run) > 1 and all(self.panels[pi]["pts"][i][3] in self.sel_pts for i in run))]
        hover_line, hover_pt = [], []
        handles = self._handles()
        if self.hover is not None and self.hover[0] == "handle":
            hover_pt = [tip for pid, side, anchor, tip in handles if (pid, side) == self.hover[1:]]
        elif self.hover is not None and self.hover[1] < len(self.lines):
            if self.hover[0] == "panel":
                hover_line = [line for k, run, eid, line in self.lines[self.hover[1]]]
            elif self.hover[0] == "edge" and self.hover[2] < len(self.lines[self.hover[1]]):
                hover_line = [self.lines[self.hover[1]][self.hover[2]][3]]
            elif self.hover[0] == "pt" and self.hover[2] < len(self.panels[self.hover[1]]["pts"]):
                hover_pt = [self.panels[self.hover[1]]["pts"][self.hover[2]]]
        draft, draft_pts = [], list(self.draft)
        if self.tool == "polygon" and self.draft:
            cursor = self.cursor if self.cursor is not None and self.drag is None else None
            path = list(self.draft) + ([self.draft[0] if self.closing else (cursor[0], cursor[1], gp.CORNER)] if cursor is not None else [])
            if self.drag is not None and self.drag.get("pull") == "close":
                path.append(self.draft[0])
            run = [path[0]]
            for p in path[1:]:                             # straight between corners, a curve through curve points, Bezier with handles
                run.append(p)
                if p[2] == gp.CORNER:
                    draft.append(gp.curve(run))
                    run = [p]
            if len(run) > 1:
                draft.append(gp.curve(run))
            if self.closing:
                hover_pt = [self.draft[0]]
        elif self.tool == "rect" and isinstance(self.cursor, list):
            draft = [self.cursor + self.cursor[:1]]
        elif self.tool == "addpoint" and self.cursor:
            hover_pt = [self.cursor]
        # lengths in mm at the middle of the lines: what is being drawn, and the hovered or selected segments
        measured = draft if self.tool == "polygon" else [self.cursor[:2], self.cursor[1:3]] if draft else [] if self.tool == "move" else hover_line if self.sel_panels else full + hover_line
        self.labels = []
        for line in measured:
            steps = [math.hypot(line[j + 1][0] - line[j][0], line[j + 1][1] - line[j][1]) for j in range(len(line) - 1)]
            if sum(steps) <= 0:
                continue
            label = ("%.1f" % (sum(steps) * 1000), gp.along(line, 0.5))
            if label not in self.labels:
                self.labels.append(label)
        grid = self._grid_lines() if self.node is not None else ([], [])
        if getattr(self, "_grid_cache", (None,))[0] != grid:
            self._grid_cache = (grid, _geo(grid[0]), _geo(grid[1]))
        bend = self.tool == "bend"                         # Edit Curvature shows handles, not points
        shown = {"grid": self._grid_cache[1], "gridmajor": self._grid_cache[2],
                 "outline": _geo([line for lines in self.lines for k, run, eid, line in lines]),
                 "selline": _geo(full), "hoverline": _geo(hover_line), "draft": _geo(draft),
                 "handles": _geo([(anchor, tip) for pid, side, anchor, tip in handles]), "smart": _geo(self.smart),
                 "corners": _geo([] if bend else [p for p in pts if p[2] == gp.CORNER], True),
                 "curves": _geo([] if bend else [p for p in pts if p[2] == gp.CURVE], True),
                 "selpts": _geo([] if bend else [p for p in pts if p[3] in self.sel_pts and not self.sel_panels], True),
                 "hoverpt": _geo(hover_pt, True), "draftpts": _geo(draft_pts, True),
                 "handletips": _geo([tip for pid, side, anchor, tip in handles], True),
                 "snappt": _geo([self.snapped] if self.snapped else [], True)}
        for key, g in shown.items():
            self.guides[key].setGeometry(g)
            self.guides[key].show(len(g.points()) > 0)
        self.scene_viewer.curViewport().draw()

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage("SOP_planarpatchfromcurves", short, 4.0)
        self.scene_viewer.setPromptMessage("Garment Pattern: " + (detail or short))


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Garment Pattern", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon("SOP_planarpatchfromcurves")
    menu = hou.ViewerStateMenu(MENU, "Garment Pattern")
    menu.addRadioStrip("tool", "Tool", "edit")
    for tool, label, key, _ in TOOLS:
        menu.addRadioStripItem("tool", tool, "%s (%s)" % (label, key.upper()))
    menu.addSeparator()
    menu.addActionItem("delete", "Delete (Del)")
    menu.addActionItem("flatten", "Delete All Curve Points")
    menu.addActionItem("length", "Change Length...")
    menu.addSeparator()
    env = hou.ViewerStateMenu("garment_pattern_env", "2D Environment")
    for item, label in ENV:
        env.addToggleItem(item, label, False)
    menu.addMenu(env)
    menu.addSeparator()
    menu.addActionItem("sew", "Segment Sewing (N)")
    menu.addActionItem("editsew", "Edit Sewing (B)")
    menu.addActionItem("drape", "Drape Again")
    template.bindMenu(menu)
    return template
