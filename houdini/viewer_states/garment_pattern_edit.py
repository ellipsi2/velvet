"""Viewer state of the Garment Pattern asset: the pattern tools of Marvelous Designer's 2D window, as its manual
describes them (plan 5.1, section "MD").  One tool is active at a time; its key is MD's.

  H  Polygon            click the points; click the first point again to close the panel.  Ctrl+click makes a curve
                        point, Shift keeps the line horizontal, vertical or at 45 degrees, Del takes the last point
                        back, Esc drops the unfinished panel.  The length of every line (mm) is written at its middle.
  S  Rectangle          press, drag, release.  Shift: square.  Ctrl: from the centre.
  A  Transform Pattern  click a panel to select it (Shift: several), drag to move it (Shift: straight), Del deletes.
  Z  Edit Pattern       click a point or a segment (Shift: several), drag to move (Shift: straight), Del deletes points.
  X  Add Point          click on a segment: it is split there by a new point.
  V  Edit Curve Point   click on a segment to add a curve point, drag a curve point to move it.
  C  Edit Curvature     press on a segment and drag: the line bends to follow the pointer.
  Arrow keys            move the selected panels (A) or points (Z, V) by the node's Arrow Key Step; Shift: ten times.
  Snap to Grid          (node parameter) points drawn or dragged land on the grid of Grid Spacing.
  Delete All Curve Points  (menu) the selected segments (Z) become straight.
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
TOOLS = (("polygon", "Polygon", "h", "Polygon: click the points, click the first point again to close.  Ctrl+click: curve point.  Shift: straight.  Del: back.  Esc: drop"),
         ("rect", "Rectangle", "s", "Rectangle: press, drag, release.  Shift: square.  Ctrl: from the centre"),
         ("move", "Transform Pattern", "a", "Transform Pattern: click a panel (Shift: several), drag to move it, Del deletes it"),
         ("edit", "Edit Pattern", "z", "Edit Pattern: click a point or a segment (Shift: several), drag to move it, Del deletes points"),
         ("addpoint", "Add Point", "x", "Add Point: click on a segment to split it there"),
         ("curve", "Edit Curve Point", "v", "Edit Curve Point: click on a segment to add a curve point, drag a curve point to move it"),
         ("bend", "Edit Curvature", "c", "Edit Curvature: press on a segment and drag to bend it"))
KEYS = {t[2]: t[0] for t in TOOLS}
ARROWS = {"uparrow": (0, 1), "downarrow": (0, -1), "leftarrow": (-1, 0), "rightarrow": (1, 0)}
SEW_KEYS = {"n": "sew", "b": "edit"}
LINES = (("outline", (0.95, 0.95, 0.95), 2.0), ("selline", (1.0, 0.95, 0.2), 5.0), ("hoverline", (1.0, 1.0, 1.0), 6.0), ("draft", (1.0, 0.75, 0.1), 3.0))
POINTS = (("corners", (0.95, 0.95, 0.95), 5.0, "LinearSquare"), ("curves", (0.3, 0.9, 1.0), 4.0, "LinearCircle"),
          ("selpts", (1.0, 0.95, 0.2), 7.0, "LinearSquare"), ("hoverpt", (1.0, 1.0, 1.0), 8.0, "Ring"), ("draftpts", (1.0, 0.75, 0.1), 5.0, "LinearSquare"))


def _near(p, a, b):
    """(distance, closest point) from p to the segment a-b, all (x, y)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0.0 if L < 1e-18 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    q = (a[0] + t * dx, a[1] + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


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


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.tool, self.panels, self.nextid, self.lines = None, "edit", [], 1, []
        self.sel_pts, self.sel_panels, self.hover = set(), set(), None        # point ids, panel indices, ("pt"|"edge"|"panel", ...)
        self.draft, self.cursor, self.drag, self.text = [], None, None, None   # polygon being drawn, pointer, drag in progress
        self.labels, self.closing = [], False              # (text, position) of the lengths shown; pointer snapped to the first point
        self.acted, self.drag_end, self.cooks, self.view_type = 0.0, 0.0, -1, None
        self.guides = {}
        for key, color, width in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "line_width": width})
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
        if self.view_type is not None:
            self.scene_viewer.curViewport().changeType(self.view_type)
            self._others(1)
            self.view_type = None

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

    def _radius(self):
        vp = self.scene_viewer.curViewport()
        scale = (vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length()   # pixels per metre
        return PICK / max(scale, 1e-6)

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

    def _grid(self, pos):
        """Snap to Grid when the node has it on."""
        return gp.snap_grid(pos, self.node.evalParm("gridsize")) if self.node.evalParm("snapgrid") else pos

    def _snap(self, pos, origin, shift):
        """With Shift: on the horizontal, vertical or 45 degree line through origin.  Then Snap to Grid."""
        if not shift or origin is None:
            return self._grid(pos)
        dx, dy = pos[0] - origin[0], pos[1] - origin[1]
        ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
        L = dx * math.cos(ang) + dy * math.sin(ang)
        return self._grid((origin[0] + L * math.cos(ang), origin[1] + L * math.sin(ang)))

    def _m_polygon(self, reason, pos, shift, ctrl, screen):
        p = self._snap(pos, self.draft[-1] if self.draft else None, shift)
        if reason == hou.uiEventReason.Located:
            self.closing = self._closes(pos)               # the pointer snaps to the first point, which lights up
            self.cursor = self.draft[0][:2] if self.closing else p
            self._redraw()
            return False
        if not self._click(reason):
            return False
        if self._closes(pos):
            self.nextid = gp.add_panel(self.panels, self.nextid, self.draft)
            name, self.draft, self.closing = self.panels[-1]["name"], [], False
            self.sel_panels = {len(self.panels) - 1}       # the new panel is shown selected, as in MD
            self._commit("polygon")
            self._say("Panel %s" % name, "panel %s made.  Draw the next one, or Z: Edit Pattern, N: Segment Sewing" % name)
        elif not self.draft or math.hypot(p[0] - self.draft[-1][0], p[1] - self.draft[-1][1]) > 1e-4:
            self.draft.append((p[0], p[1], gp.CURVE if ctrl and self.draft else gp.CORNER))
            self.sel_panels = set()
            self._redraw()
        return True

    def _closes(self, pos):
        """The pointer is on the first point of the polygon being drawn (MD closed at 3 pixels and not at 12)."""
        return len(self.draft) >= 3 and math.hypot(pos[0] - self.draft[0][0], pos[1] - self.draft[0][1]) <= self._radius() * CLOSE / PICK

    def _rect(self, a, b, shift, ctrl):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if shift:
            side = max(abs(dx), abs(dy))
            dx, dy = math.copysign(side, dx), math.copysign(side, dy)
        x0, y0 = (a[0] - dx, a[1] - dy) if ctrl else a
        x1, y1 = a[0] + dx, a[1] + dy
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    def _m_rect(self, reason, pos, shift, ctrl, screen):
        pos = self._grid(pos)
        if reason == hou.uiEventReason.Start:
            self.drag, self.sel_panels = {"rect": pos}, set()
        elif reason == hou.uiEventReason.Active and self.drag is not None:
            c = self._rect(self.drag["rect"], pos, shift, ctrl)
            self.cursor = c
            self._redraw()
        elif reason == hou.uiEventReason.Changed and self.drag is not None:
            c = self._rect(self.drag["rect"], pos, shift, ctrl)
            self.drag, self.cursor, self.text = None, None, None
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
            return False
        return True

    def _select(self, ids, shift):
        ids = set(ids)
        if shift:
            self.sel_pts ^= ids
        elif not ids <= self.sel_pts:
            self.sel_pts = ids

    def _drag_points(self, reason, pos, shift, label):
        """Move the selected points with the pointer: Start opens the undo block, Changed closes it."""
        if reason == hou.uiEventReason.Start and self.sel_pts:
            self.scene_viewer.beginStateUndo("Garment Pattern: " + label)
            self.drag = {"start": pos, "orig": {pid: tuple(self._point(pid)[:2]) for pid in self.sel_pts}}
        elif reason == hou.uiEventReason.Active and self.drag is not None and "orig" in self.drag:
            p = self._snap(pos, self.drag["start"], shift) if not self.node.evalParm("snapgrid") else pos
            dx, dy = p[0] - self.drag["start"][0], p[1] - self.drag["start"][1]
            if self.node.evalParm("snapgrid"):             # the first selected point lands on the grid, the rest keep their places to it
                x, y = self.drag["orig"][min(self.drag["orig"])]
                q = self._grid((x + dx, y + dy))
                dx, dy = q[0] - x, q[1] - y
            for pid, (x, y) in self.drag["orig"].items():
                pt = self._point(pid)
                pt[0], pt[1] = x + dx, y + dy
            self._commit()
        elif reason == hou.uiEventReason.Changed:
            self._end_drag()

    def _end_drag(self):
        if self.drag is not None and "orig" in self.drag:
            self.scene_viewer.endStateUndo()
        self.drag, self.cursor = None, None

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
        """A new point on the line of hit `he`; -> its id."""
        pi, k, run, span, q = he
        pid, self.nextid = self.nextid, self.nextid + 1
        self.panels[pi]["pts"].insert(run[span] + 1, [q[0], q[1], kind, pid])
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

    def _m_curve(self, reason, pos, shift, ctrl, screen, bend=False):
        r = self._radius()
        if reason == hou.uiEventReason.Located:
            hp = None if bend else self._hit_point(pos, r, gp.CURVE)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            return False
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            hp = None if bend else self._hit_point(pos, r, gp.CURVE)
            he = None if hp else self._hit_edge(pos, r)
            if hp:
                self.sel_pts = {self.panels[hp[0]]["pts"][hp[1]][3]}
            elif he:
                inner = [self.panels[he[0]]["pts"][i] for i in he[2][1:-1]]
                if reason == hou.uiEventReason.Start:
                    self.scene_viewer.beginStateUndo("Garment Pattern: curve")
                if bend and inner:                         # a line that is already curved: take its nearest curve point
                    self.sel_pts = {min(inner, key=lambda p: math.hypot(p[0] - pos[0], p[1] - pos[1]))[3]}
                else:
                    self.sel_pts = {self._insert(he, gp.CURVE)}
                    self._commit(None if reason == hou.uiEventReason.Start else "curve point")
                if reason == hou.uiEventReason.Start:      # the insert and the drag are one undo step
                    self.drag = {"start": pos, "orig": {pid: tuple(self._point(pid)[:2]) for pid in self.sel_pts}}
                    self._redraw()
                    return True
            else:
                self.sel_pts = set()
                self._say("No line there", "press on a segment of a panel")
        self._drag_points(reason, pos, False, "curve")
        self._redraw()
        return True

    def _m_bend(self, reason, pos, shift, ctrl, screen):
        return self._m_curve(reason, pos, shift, ctrl, screen, bend=True)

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

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        if item == "tool":
            v = kwargs.get("tool")
            self._tool(TOOLS[v][0] if isinstance(v, int) else v)
        elif item == "delete":
            self._delete()
        elif item == "length":
            self._change_length()
        elif item == "flatten":
            n = gp.drop_curve_points(self.panels, self.sel_pts)
            self.sel_pts &= {p[3] for panel in self.panels for p in panel["pts"]}
            if n:
                self._commit("delete all curve points")
            self._say("Straight" if n else "No curve points", "%d curve points deleted" % n if n else "select a curved segment (Z) first")
        elif item in ("sew", "editsew"):
            self._sew("sew" if item == "sew" else "edit")
        elif item == "drape":
            import garment_tools
            garment_tools.drape(gp.downstream(self.node))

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
    def _redraw(self):
        pts = [p for panel in self.panels for p in panel["pts"]]
        full = [line for pi, lines in enumerate(self.lines) for k, run, eid, line in lines
                if pi in self.sel_panels or (len(run) > 1 and all(self.panels[pi]["pts"][i][3] in self.sel_pts for i in run))]
        hover_line, hover_pt = [], []
        if self.hover is not None and self.hover[1] < len(self.lines):
            if self.hover[0] == "panel":
                hover_line = [line for k, run, eid, line in self.lines[self.hover[1]]]
            elif self.hover[0] == "edge" and self.hover[2] < len(self.lines[self.hover[1]]):
                hover_line = [self.lines[self.hover[1]][self.hover[2]][3]]
            elif self.hover[0] == "pt" and self.hover[2] < len(self.panels[self.hover[1]]["pts"]):
                hover_pt = [self.panels[self.hover[1]]["pts"][self.hover[2]]]
        draft, draft_pts = [], list(self.draft)
        if self.tool == "polygon" and self.draft:
            path = list(self.draft) + ([(self.cursor[0], self.cursor[1], gp.CORNER)] if self.cursor else [])
            run = [path[0]]
            for p in path[1:]:                             # straight between corners, a curve through curve points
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
            half, run = sum(steps) / 2, 0.0
            for j, step in enumerate(steps):
                if run + step >= half and step > 0:
                    t = (half - run) / step
                    at = (line[j][0] + t * (line[j + 1][0] - line[j][0]), line[j][1] + t * (line[j + 1][1] - line[j][1]))
                    label = ("%.1f" % (sum(steps) * 1000), at)
                    if label not in self.labels:
                        self.labels.append(label)
                    break
                run += step
        shown = {"outline": _geo([line for lines in self.lines for k, run, eid, line in lines]),
                 "selline": _geo(full), "hoverline": _geo(hover_line), "draft": _geo(draft),
                 "corners": _geo([p for p in pts if p[2] == gp.CORNER], True), "curves": _geo([p for p in pts if p[2] == gp.CURVE], True),
                 "selpts": _geo([p for p in pts if p[3] in self.sel_pts and not self.sel_panels], True),
                 "hoverpt": _geo(hover_pt, True), "draftpts": _geo(draft_pts, True)}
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
    menu.addActionItem("sew", "Segment Sewing (N)")
    menu.addActionItem("editsew", "Edit Sewing (B)")
    menu.addActionItem("drape", "Drape Again")
    template.bindMenu(menu)
    return template
