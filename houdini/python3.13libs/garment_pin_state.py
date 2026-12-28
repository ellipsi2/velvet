"""Select Mesh, Pins, Tacks, Line Tacks, the Wind Controllers and the Fit Map probe in the 3D tool (a mixin of
garment_shape_drag.State; garment_pin, garment_wind, garment_fit).  MD: Select Mesh (Box / Lasso / Brush), Pin
(Box / Lasso, W + Click), Tack on Garment / on Avatar, Line Tack on Garment / on Avatar, Wind Controller, the fit maps'
point read-out.

Modes (right mouse button > Pins & Tacks):
  Select Mesh  drag a box (Box), draw round the points (Lasso) or paint (Brush: Size, Strength, Focus) to select mesh
               points, drawn green; Shift adds, Ctrl takes away; a double click takes the segment, internal line or
               panel under it.  The selected points move with the gizmo (arrows, squares).  Menu: Pin, Partial Freeze
               / Unfreeze, Partial Solidify / Unsolidify, Subdivide.
  Pin          the same selection, and what it selects is pinned (red); W + click pins or unpins one point; a
               double click pins a segment, internal line or panel; press on a pin and drag to move it (in the view
               plane), or select pins and use the gizmo.  Menu: Delete Pin (Selected) / All, Attach Pin to Avatar,
               Detach Pin from Avatar, Duplicate Pin to Symmetric Pattern.
  Tack         click a point of the garment, then another (on the garment, or with Tack on Avatar on the skin): a
               tack of Garment Sim's Tack Length.  Click a tack (its line) to pick it; drag one of its ends to move
               it; Delete deletes it.  Menu: Copy / Paste / Symmetric Paste, Duplicate to Symmetric Pattern, Thread
               Length..., Delete.
  Line Tack    click a segment or internal line, or draw a line on the garment (clicks on one panel, a double click
               ends it; Shift puts a point on the panel's centre line, Ctrl makes it a curve point; Del takes the last
               point back, Esc cancels), then the second line the same way (Line Tack on Avatar: then click points on
               the skin and press Enter): the two lines tied at evenly spaced samples.  Menu: Flip, Thread Length...,
               Delete.
  Wind         the controllers drawn as arrows; click one to pick it, then drag the gizmo's arrows / squares to move
               it, its rings to turn its direction.  Menu: Add / Delete Wind Controller.
  Fit Probe    click the garment: the Fit Map's values at that point (strain direction, stretch %, tension, stress in
               the Unit, pressure, fit)."""
import time

import numpy as np
import hou

import garment_gizmo as gz
import garment_pin as gpin
import garment_wind as gwind

MODES3D = (("selmesh3d", "selmesh", "Select Mesh"), ("pin3d", "pin", "Pin (W + Click)"), ("tack3d", "tack", "Tack on Garment"),
           ("tackavatar3d", "tackavatar", "Tack on Avatar"), ("linetack3d", "linetack", "Line Tack on Garment"),
           ("linetackavatar3d", "linetackavatar", "Line Tack on Avatar"), ("wind3d", "wind", "Wind Controller"),
           ("fit3d", "fit", "Fit Map Probe"))
PIN_MODES = tuple(m for _, m, _ in MODES3D)
TOOLS = (("selbox3d", "box", "Box"), ("sellasso3d", "lasso", "Lasso"), ("selbrush3d", "brush", "Brush"))
ACTIONS3D = (("pinsel3d", "Pin Selected Points"), ("pindelsel3d", "Delete Pin (Selected)"), ("pindelall3d", "Delete All Pins"),
             ("pinattach3d", "Attach Pin to Avatar"), ("pindetach3d", "Detach Pin from Avatar"), ("pinsym3d", "Duplicate Pin to Symmetric Pattern"),
             ("pfreeze3d", "Partial Freeze"), ("punfreeze3d", "Partial Unfreeze"), ("psolid3d", "Partial Solidify"), ("punsolid3d", "Partial Unsolidify"),
             ("psubdiv3d", "Subdivide"), ("psubdivclear3d", "Remove Subdivide"),
             ("tackcopy3d", "Copy Tack"), ("tackpaste3d", "Paste Tack"), ("tackpastesym3d", "Symmetric Paste Tack"),
             ("tacksym3d", "Duplicate Tack to Symmetric Pattern"), ("tacklen3d", "Tack Thread Length..."), ("tackdel3d", "Delete Tack"),
             ("ltflip3d", "Flip Line Tack"), ("ltlen3d", "Line Tack Thread Length..."), ("ltdel3d", "Delete Line Tack"),
             ("windadd3d", "Add Wind Controller"), ("winddel3d", "Delete Wind Controller"))
ITEMS = tuple(k for k, _, _ in MODES3D) + tuple(k for k, _, _ in TOOLS) + tuple(k for k, _ in ACTIONS3D)
PIN_LINES = (("tacks", (1.0, 0.55, 0.1), 2.0), ("tackpick", (1.0, 1.0, 0.3), 3.5), ("lasso", (0.3, 1.0, 0.4), 1.5), ("winds", (0.3, 0.55, 1.0), 2.5),
             ("windpick", (1.0, 1.0, 0.3), 3.5), ("ltdraw", (1.0, 0.55, 0.1), 2.5))   # the 3D tool's drawables (garment_shape_drag makes them)
PIN_POINTS = (("meshsel", (0.2, 1.0, 0.3), 4.0), ("pins", (1.0, 0.15, 0.15), 6.0), ("tackends", (1.0, 0.55, 0.1), 5.0))
SAYS = {"selmesh": "drag a box (Lasso / Brush: right mouse button), Shift adds, Ctrl takes away; a double click takes a line or panel; the gizmo moves the selection",
        "pin": "drag a box / lasso to pin points; W + click pins or unpins one; a double click pins a line or panel; drag a pin to move it",
        "tack": "click a point of the garment, then the point to tie it to (Garment Sim's Tack Length); click a tack to pick it, drag an end to move it",
        "tackavatar": "click a point of the garment, then a point on the avatar",
        "linetack": "click a segment or internal line (or draw one: clicks, double click ends it; Shift centre line, Ctrl curve), then the line to tie it to",
        "linetackavatar": "click a segment or internal line, then points on the avatar, then Enter",
        "wind": "click a wind arrow, then drag the gizmo (arrows / squares move it, rings turn it); right mouse button: Add Wind Controller",
        "fit": "click the garment: the fit map's values there"}
DOUBLE = 0.35                                          # s: two clicks this close are a double click
NEAR_PX = 10.0                                         # pixels: how near a pin / tack / tack end a press has to be
W_HOLD = 1.5                                           # s after W that a click pins (W + Click; W held: as long as it is down)


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([tuple(float(c) for c in q) for q in pts]):
            poly.addVertex(p)
    return g


def _points(P):
    g = hou.Geometry()
    if len(P):
        g.createPoints([tuple(float(c) for c in q) for q in np.asarray(P).reshape(-1, 3)])
    return g


def drawn_polyline(pts):
    """Pattern polyline of a line drawn on the garment: its points [(x, y, curve)], a curve point rounded off (a
    quadratic Bezier from the middle of the span before it to the middle of the span after it)."""
    out = [tuple(map(float, pts[0][:2]))]
    for k in range(1, len(pts) - 1):
        a, b, c = (np.asarray(pts[j][:2], dtype=float) for j in (k - 1, k, k + 1))
        if pts[k][2]:
            m0, m1 = (a + b) / 2, (b + c) / 2
            out += [tuple((1 - t) ** 2 * m0 + 2 * (1 - t) * t * b + t ** 2 * m1) for t in np.linspace(0.0, 1.0, 9)]
        else:
            out.append(tuple(b))
    if len(pts) > 1:
        out.append(tuple(map(float, pts[-1][:2])))
    return [list(q) for q in out]


class Pin3D(object):
    def _pin3d_init(self):
        self.mesh_sel = {}                                 # Select Mesh: {point: weight}
        self.pin_tool, self.pin_path, self.pin_drag, self.pin_w, self.pin_wheld = "box", [], None, 0.0, False
        self.pin_click = (0.0, None)                       # (time, screen position) of the last click (double click)
        self.tack_first, self.tack_picked, self.lt_first, self.lt_avatar, self.lt_picked = None, None, None, [], None
        self.lt_draw = None                                # a line being drawn on the garment: {"panel", "pts": [(x, y, curve)]}
        self.wind_picked, self.wind_drag, self.pin_cache = None, None, None
        self.brush = {"size": 30.0, "strength": 1.0, "focus": 0.5}
        self.fit_last = None

    # ---- the mesh as shown, on the screen
    def _mesh(self):
        key = (self.node.cookCount(), gpin.key(self.node), self.node.node("start_from_last").cookCount() if self.node.node("start_from_last") else 0)
        S = __import__("garment_shape").session(self.node)
        if S is not None:
            key = key + (S.log[-1][1] if S.log else -1,)
        if self.pin_cache is None or self.pin_cache[0] != key:
            self.pin_cache = (key, gpin.mesh_now(self.node))
        return self.pin_cache[1]

    def _screen(self, P):
        return np.array([self._project(p) for p in np.asarray(P, dtype=float).reshape(-1, 3)]).reshape(-1, 2)

    def _pointer(self, ev):
        o, d = (np.array(v, dtype=float) for v in ev.ray())
        return np.asarray(self._project(o + d), dtype=float)[:2]

    @staticmethod
    def _ctrl(ev):
        dev = ev.device()
        try:
            return bool(dev.isCtrlKey())
        except AttributeError:
            return bool(getattr(dev, "ctrl", False))

    def _op(self, ev):
        return "subtract" if self._ctrl(ev) else "add" if self._shift(ev) else "replace"

    def _hit_point(self, origin, direction):
        """(mesh point nearest where the ray meets the garment, panel, pattern position, 3D point) or None."""
        import garment_shape
        hit = garment_shape.pattern_at(self.node, origin, direction)
        if hit is None:
            return None
        panel, q, p = hit
        M = self._mesh()
        i = gpin._nearest_point(M["patch"], M["uv"], panel, q)
        return (i, panel, q, np.asarray(p, dtype=float)) if i >= 0 else None

    def _hit_body(self, origin, direction):
        geo = self.node.node("body_triangles").geometry()
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        prim = geo.intersect(hou.Vector3(*origin), hou.Vector3(*direction), p, n, uvw) if geo is not None else -1
        return np.array(p, dtype=float) if prim >= 0 else None

    # ---- mode
    def pin_mode_said(self):
        self.tack_first, self.lt_first, self.lt_avatar, self.pin_path, self.pin_drag, self.wind_drag = None, None, [], [], None, None
        self.lt_draw = None
        self._say(dict((m, l) for _, m, l in MODES3D)[self.mode3d], SAYS[self.mode3d])

    def set_pin_tool(self, tool):
        self.pin_tool = tool
        self._say("%s select" % tool.title(), {"box": "drag a box", "lasso": "draw round the points", "brush": "paint over the points (Size %g px, Strength %g, Focus %g)" % (
            self.brush["size"], self.brush["strength"], self.brush["focus"])}[tool])

    # ---- events
    def _pin3d_event(self, ev, reason):
        R_ = hou.uiEventReason
        origin, direction = (np.array(v, dtype=float) for v in ev.ray())
        if np.linalg.norm(direction) > 0:
            self.view = direction / np.linalg.norm(direction)
        mode = self.mode3d
        if reason == R_.Located:
            if mode == "wind":
                g = self._wind_gizmo()
                self.hot = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[2]) if g else None
                self._update()
            elif mode in ("selmesh", "pin") and self.mesh_sel:
                g = self._sel_gizmo()
                self.hot = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[2]) if g else None
            return False
        if mode == "fit":
            return self.fit_probe3d(origin, direction) is not None if reason in (R_.Picked, R_.Start) else reason != R_.Located
        if mode == "wind":
            return self._wind_event(ev, reason, origin, direction)
        if mode in ("selmesh", "pin"):
            return self._select_mesh_event(ev, reason, origin, direction)
        if mode in ("tack", "tackavatar"):
            return self._tack_event(ev, reason, origin, direction)
        if reason == R_.Picked and time.monotonic() - self.drag_end >= 0.3:
            now, pt = time.monotonic(), self._pointer(ev)
            double = self.pin_click[1] is not None and now - self.pin_click[0] < DOUBLE and np.linalg.norm(pt - self.pin_click[1]) < NEAR_PX
            self.pin_click = (0.0, None) if double else (now, pt)
            return self.click_linetack3d(origin, direction, double=double, shift=self._shift(ev), ctrl=self._ctrl(ev)) is not None or True
        return reason != R_.Located

    def _select_mesh_event(self, ev, reason, origin, direction):
        R_ = hou.uiEventReason
        pt = self._pointer(ev)
        if reason == R_.Start:
            g = self._sel_gizmo()
            part = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[2]) if g else None
            if part is not None and part[0] in "ap":
                self.pin_drag = {"kind": "gizmo", "part": part, "pivot": g[1], "ray0": (origin, direction), "t": np.zeros(3)}
                return True
            if self.mode3d == "pin":
                k = self._pin_near(pt)
                if k is not None:
                    self.pin_drag = {"kind": "pin", "id": k[0], "at": k[1], "ray0": (origin, direction), "t": np.zeros(3)}
                    return True
            self.pin_path = [pt]
            self.pin_drag = {"kind": self.pin_tool, "op": self._op(ev)}
            if self.pin_tool == "brush":
                self._brush_at(pt, self.pin_drag["op"] if self.pin_drag["op"] != "replace" else "add", first=self.pin_drag["op"] == "replace")
            return True
        if reason == R_.Active and self.pin_drag is not None:
            d = self.pin_drag
            if d["kind"] in ("gizmo", "pin"):
                d["t"] = self._drag_vector(d, origin, direction)
            else:
                self.pin_path.append(pt)
                if d["kind"] == "brush":
                    self._brush_at(pt, d["op"] if d["op"] != "replace" else "add")
            self._update()
            return True
        if reason == R_.Changed and self.pin_drag is not None:
            d, self.pin_drag = self.pin_drag, None
            self.drag_end = time.monotonic()
            if d["kind"] == "gizmo":
                return self.move_selected3d(self._drag_vector(d, origin, direction)) is not None
            if d["kind"] == "pin":
                return self.move_pin3d(d["id"], self._drag_vector(d, origin, direction)) is not None
            if d["kind"] == "brush":
                self.pin_path = []
                self._update()
                return True
            path, self.pin_path = self.pin_path + [pt], []
            if len(path) < 2 or np.linalg.norm(np.asarray(path[-1]) - np.asarray(path[0])) < 3.0 and d["kind"] == "box":
                return self.click_mesh3d(ev, origin, direction)
            return self.select_screen3d(d["kind"], path, d["op"]) is not None
        if reason == R_.Picked:
            if time.monotonic() - self.drag_end < 0.3:
                return True
            return self.click_mesh3d(ev, origin, direction)
        return False

    def click_mesh3d(self, ev, origin, direction):
        """A click in Select Mesh / Pin: W + click pins / unpins; a double click takes a line or panel; else the point."""
        now, pt = time.monotonic(), self._pointer(ev)
        double = self.pin_click[1] is not None and now - self.pin_click[0] < DOUBLE and np.linalg.norm(pt - self.pin_click[1]) < NEAR_PX
        self.pin_click = (0.0, None) if double else (now, pt)
        hit = self._hit_point(origin, direction)
        if hit is None:
            if self._op(ev) == "replace":
                self.mesh_sel = {}
                self._update()
            return True
        i, panel, q, _ = hit
        if self.mode3d == "pin" and (self.pin_wheld or now - self.pin_w < W_HOLD):
            self.pin_w = 0.0
            what, pid = gpin.pin_at(self.node, i, self._mesh())
            self._say("Pinned" if what == "pinned" else "Unpinned", "point %d %s (pin %d)" % (i, what, pid))
            self._update()
            return True
        if double:
            M = self._mesh()
            idx, what = gpin.double_click(self.node, panel, q, M["patch"], M["uv"])
            self.mesh_sel = gpin.combine(self.mesh_sel if self._op(ev) != "replace" else {}, np.isin(np.arange(len(M["P"])), idx), op="add")
            if self.mode3d == "pin":
                new = gpin.add_pins(self.node, idx, M)
                self._say("%d pins" % len(new), "%s %s: %d points pinned" % (what[0], what[1], len(new)))
            else:
                self._say("%d selected" % len(self.mesh_sel), "%s %s: its %d points" % (what[0], what[1], len(idx)))
            self._update()
            return True
        M = self._mesh()
        mask = np.zeros(len(M["P"]), dtype=bool)
        mask[i] = True
        self.mesh_sel = gpin.combine(self.mesh_sel, mask, op=self._op(ev))
        self._say("%d selected" % len(self.mesh_sel), "point %d of %s" % (i, panel))
        self._update()
        return True

    def select_screen3d(self, kind, path, op="replace"):
        """Box (path: two corners) / Lasso (path: the drawn polygon) in screen space.  In Pin mode the points get pins."""
        M = self._mesh()
        scr = self._screen(M["P"])
        mask = gpin.in_box(scr, path[0], path[-1]) if kind == "box" else gpin.in_lasso(scr, path)
        self.mesh_sel = gpin.combine(self.mesh_sel, mask, op=op)
        if self.mode3d == "pin" and op != "subtract":
            new = gpin.add_pins(self.node, np.flatnonzero(mask), M)
            self._say("%d pins" % len(new), "%d points pinned where they are" % len(new))
        else:
            self._say("%d selected" % len(self.mesh_sel), "%s: %d points" % (kind.title(), int(mask.sum())))
        self._update()
        return self.mesh_sel

    def _brush_at(self, pt, op, first=False):
        M = self._mesh()
        mask, w = gpin.brush(self._screen(M["P"]), pt, self.brush["size"], self.brush["strength"], self.brush["focus"])
        self.mesh_sel = gpin.combine({} if first else self.mesh_sel, mask, w, op=op)
        return self.mesh_sel

    def _sel_gizmo(self):
        """(parts, pivot, pick tolerance) of the gizmo at the selected points (world axes; arrows and squares)."""
        if not self.mesh_sel:
            return None
        M = self._mesh()
        idx = np.array(sorted(self.mesh_sel), dtype=np.int64)
        idx = idx[idx < len(M["P"])]
        if not len(idx):
            return None
        pivot = M["P"][idx].mean(axis=0)
        scale = self._parm("gizmoscale")
        L = gz.length(scale, gz.pixels_per_metre(self._project, pivot, self.view))
        return gz.parts(pivot, np.eye(3), L, ("a", "p")), pivot, gz.PICK * scale

    def _drag_vector(self, d, origin, direction):
        if d["kind"] == "gizmo":
            got = gz.drag(d["part"], d["pivot"], np.eye(3), d["ray0"], (origin, direction))
            return got[1] if got is not None else d["t"]
        o0, d0 = d["ray0"]                                 # a pin: in the view plane through it
        n = self.view
        a = d["at"]
        h0 = o0 + d0 * (((a - o0) @ n) / max(d0 @ n, 1e-12))
        h1 = origin + direction * (((a - origin) @ n) / max(direction @ n, 1e-12))
        return h1 - h0

    def _pin_near(self, pt):
        M = self._mesh()
        best = None
        for p in gpin.load(self.node)["pins"]:
            i = gpin._nearest_point(M["patch"], M["uv"], p["panel"], p["q"])
            if i < 0:
                continue
            d = float(np.linalg.norm(np.asarray(self._project(M["P"][i]))[:2] - pt))
            if d <= NEAR_PX and (best is None or d < best[0]):
                best = (d, p["id"], M["P"][i])
        return None if best is None else (best[1], best[2])

    def move_selected3d(self, delta):
        """The gizmo moved the selection by delta: Select Mesh moves the points (weighted), Pin moves the pins on them."""
        if self.mode3d == "pin":
            ids = gpin.pins_on(self.node, list(self.mesh_sel), self._mesh())
            n = gpin.move_pins(self.node, ids, delta, self._mesh()) if ids else 0
            self._say("%d pins moved" % n, "moved %.1f mm" % (np.linalg.norm(delta) * 1000))
        else:
            how = gpin.move_selection(self.node, self.mesh_sel, delta)
            self._say("Moved", "%d points moved %.1f mm (%s)" % (len(self.mesh_sel), np.linalg.norm(delta) * 1000, how))
        self.pin_cache = None
        self._update()
        return delta

    def move_pin3d(self, pid, delta):
        n = gpin.move_pins(self.node, [pid], delta, self._mesh())
        self._say("Pin moved", "pin %d moved %.1f mm" % (pid, np.linalg.norm(delta) * 1000))
        self.pin_cache = None
        self._update()
        return n

    # ---- tacks
    def _tack_ends(self):
        """[(id, kind "tack" | "line", world a, world b)] of the tacks and line tacks on the mesh as shown."""
        M = self._mesh()
        out = []
        data = gpin.load(self.node)
        c = gpin.constraints(self.node, M)
        rows = c["tacks"]
        for k, tid in enumerate(c["tack_ids"]):
            r = rows[k]
            xa = (M["P"][r[0:3].astype(np.int64)] * r[3:6, None]).sum(0)
            xb = r[12:15].astype(float) if r[6] < 0 else (M["P"][r[6:9].astype(np.int64)] * r[9:12, None]).sum(0)
            kind = "tack" if any(t["id"] == tid for t in data["tacks"]) else "line"
            out.append((tid, kind, xa, xb))
        return out

    def _tack_event(self, ev, reason, origin, direction):
        R_ = hou.uiEventReason
        pt = self._pointer(ev)
        if reason == R_.Start:                             # press on an end of the picked tack: drag it
            if self.tack_picked is not None:
                for tid, kind, xa, xb in self._tack_ends():
                    if tid == self.tack_picked and kind == "tack":
                        for side, x in (("a", xa), ("b", xb)):
                            if np.linalg.norm(np.asarray(self._project(x))[:2] - pt) <= NEAR_PX:
                                self.pin_drag = {"kind": "tackend", "side": side}
                                return True
            return True
        if reason == R_.Active:
            return self.pin_drag is not None
        if reason == R_.Changed and self.pin_drag is not None and self.pin_drag["kind"] == "tackend":
            d, self.pin_drag = self.pin_drag, None
            self.drag_end = time.monotonic()
            return self.move_tack_end3d(self.tack_picked, d["side"], origin, direction) is not None
        if reason != R_.Picked or time.monotonic() - self.drag_end < 0.3:
            return reason != R_.Located
        return self.click_tack3d(origin, direction, pt) is not None or True

    def click_tack3d(self, origin, direction, pt=None):
        """Tack mode click: the first end, then the second (a tack made), or a click on a tack's line picks it."""
        M = self._mesh()
        if self.tack_first is None and pt is not None:
            for tid, kind, xa, xb in self._tack_ends():
                a, b = (np.asarray(self._project(x))[:2] for x in (xa, xb))
                if gz._seg_dist(np.asarray(pt), a, b) <= NEAR_PX * 0.6:
                    self.tack_picked, self.lt_picked = (tid, None) if kind == "tack" else (None, tid)
                    self._say("Tack %d picked" % tid if kind == "tack" else "Line tack %d picked" % tid, "Delete deletes it; right mouse button: Copy / Thread Length / Flip")
                    self._update()
                    return tid
        if self.tack_first is None:
            hit = self._hit_point(origin, direction)
            if hit is None:
                self.tack_picked = self.lt_picked = None
                self._say("Not on the garment", "click a point of the garment")
                self._update()
                return None
            self.tack_first = gpin.end_at(M, panel=hit[1], q=hit[2])
            self.tack_first_x = hit[3]
            self._say("First end", "now click the %s to tie it to" % ("avatar" if self.mode3d == "tackavatar" else "other point"))
            self._update()
            return None
        if self.mode3d == "tackavatar":
            x = self._hit_body(origin, direction)
            if x is None:
                self._say("Not on the avatar", "click the avatar's skin")
                return None
            b = gpin.end_at(M, avatar_x=x)
        else:
            hit = self._hit_point(origin, direction)
            if hit is None:
                self._say("Not on the garment", "click the second point")
                return None
            b = gpin.end_at(M, panel=hit[1], q=hit[2])
        tid = gpin.add_tack(self.node, self.tack_first, b)
        self.tack_first, self.tack_picked = None, tid
        self._say("Tack %d" % tid, "thread length %.1f mm" % (self._parm("tacklength") * 1000))
        self._update()
        return tid

    def move_tack_end3d(self, tid, side, origin, direction):
        M = self._mesh()
        t = next((x for x in gpin.load(self.node)["tacks"] if x["id"] == tid), None)
        if t is None:
            return None
        if t[side].get("avatar") is not None:
            x = self._hit_body(origin, direction)
            end = gpin.end_at(M, avatar_x=x) if x is not None else None
        else:
            hit = self._hit_point(origin, direction)
            end = gpin.end_at(M, panel=hit[1], q=hit[2]) if hit is not None else None
        if end is None:
            self._say("Not moved", "release over the garment (or the avatar for an avatar end)")
            return None
        out = gpin.edit_tack(self.node, tid, **{side: end})
        self._say("Tack end moved", "tack %d" % tid)
        self._update()
        return out

    # ---- line tacks
    def _draw_point(self, pat, panel, q, shift, ctrl):
        """A point of a line drawn on the garment: q, on the panel's centre line with Shift, a curve point with Ctrl."""
        import garment_pattern as gp
        x, y = float(q[0]), float(q[1])
        if shift and pat is not None:
            p = next((p for p in gp.load(pat)[0] if p["name"] == panel), None)
            if p is not None:
                xs = [c[0] for c in p["pts"]]
                x = (min(xs) + max(xs)) / 2.0
        return (x, y, bool(ctrl))

    def click_linetack3d(self, origin, direction, double=False, shift=False, ctrl=False):
        """Line Tack click: a segment / internal line, or the points of a line drawn on the garment (a double click
        ends it), first, then second; on the avatar the skin points."""
        import garment_shape
        if self.lt_draw is not None:
            if double and len(self.lt_draw["pts"]) >= 2:
                d, self.lt_draw = self.lt_draw, None
                return self._line_picked((d["panel"], drawn_polyline(d["pts"])), "drawn line")
            hit = garment_shape.pattern_at(self.node, origin, direction)
            if hit is None or hit[0] != self.lt_draw["panel"]:
                self._say("Not on %s" % self.lt_draw["panel"], "a drawn line stays on one panel; double click ends it")
                return None
            self.lt_draw["pts"].append(self._draw_point(garment_shape.pattern_of(self.node), hit[0], hit[1], shift, ctrl))
            self._say("%d points" % len(self.lt_draw["pts"]), "click more points, double click ends the line, Del takes the last back, Esc cancels")
            self._update()
            return None
        if self.mode3d == "linetackavatar" and self.lt_first is not None:
            x = self._hit_body(origin, direction)
            if x is None:
                self._say("Not on the avatar", "click points on the skin, then Enter")
                return None
            self.lt_avatar.append(x)
            self._say("%d avatar points" % len(self.lt_avatar), "Enter makes the line tack")
            self._update()
            return len(self.lt_avatar)
        hit = garment_shape.pattern_at(self.node, origin, direction)
        pat = garment_shape.pattern_of(self.node)
        line = gpin.pick_line(pat, hit[0], hit[1]) if hit is not None and pat is not None else None
        if line is None:
            if hit is None:
                self._say("Not on the garment", "click a segment or internal line, or draw a line on the garment")
                return None
            self.lt_draw = {"panel": hit[0], "pts": [self._draw_point(pat, hit[0], hit[1], shift, ctrl)]}
            self._say("Drawing a line", "click more points on %s, double click ends it (Shift: centre line, Ctrl: curve point)" % hit[0])
            self._update()
            return None
        return self._line_picked((hit[0], [list(map(float, q)) for q in line[2]]), "%s %s" % (line[0], line[1]))

    def _line_picked(self, picked, what):
        """A line (panel, pattern polyline) for the line tack: the first, or the second (the line tack made)."""
        if self.lt_first is None:
            self.lt_first = picked
            self._say("First line", "%s of %s; now %s" % (what, picked[0], "click points on the avatar, then Enter" if self.mode3d == "linetackavatar" else "click or draw the line to tie it to"))
            self._update()
            return None
        if self.mode3d == "linetackavatar":
            self._say("Now the avatar", "click points on the skin, then Enter")
            return None
        if picked[0] == self.lt_first[0] and np.allclose(np.asarray(picked[1], dtype=float), np.asarray(self.lt_first[1], dtype=float)) if len(picked[1]) == len(self.lt_first[1]) else False:
            return None                                    # the same line again (the second click of a double click)
        a, self.lt_first = self.lt_first, None
        lid = gpin.add_line_tack(self.node, a[0], a[1], b_panel=picked[0], b_line=picked[1])
        self.lt_picked = lid
        self._say("Line tack %d" % lid, "the two lines tied")
        self._update()
        return lid

    def finish_linetack3d(self):
        if self.lt_first is None or len(self.lt_avatar) < 2:
            self._say("Not made", "pick a line and at least two avatar points first")
            return None
        a, pts = self.lt_first, self.lt_avatar
        self.lt_first, self.lt_avatar = None, []
        lid = gpin.add_line_tack(self.node, a[0], a[1], avatar_X=np.array(pts))
        self.lt_picked = lid
        self._say("Line tack %d" % lid, "the line tied to the avatar")
        self._update()
        return lid

    # ---- wind
    def _wind_gizmo(self):
        if self.wind_picked is None or self.wind_picked > gwind.count(self.node):
            return None
        r = gwind.rows(self.node)[self.wind_picked - 1]
        pivot = np.asarray(r["pos"], dtype=float)
        scale = self._parm("gizmoscale")
        L = gz.length(scale, gz.pixels_per_metre(self._project, pivot, self.view))
        return gz.parts(pivot, np.eye(3), L, ("a", "p", "r")), pivot, gz.PICK * scale

    def _wind_event(self, ev, reason, origin, direction):
        R_ = hou.uiEventReason
        if reason == R_.Start:
            g = self._wind_gizmo()
            part = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[2]) if g else None
            if part is not None:
                self.wind_drag = {"part": part, "pivot": g[1], "ray0": (origin, direction)}
                return True
            return True
        if reason == R_.Active:
            return self.wind_drag is not None
        if reason == R_.Changed and self.wind_drag is not None:
            d, self.wind_drag = self.wind_drag, None
            self.drag_end = time.monotonic()
            got = gz.drag(d["part"], d["pivot"], np.eye(3), d["ray0"], (origin, direction))
            if got is None:
                return True
            return self.move_wind3d(R=got[0] if d["part"][0] == "r" else None, delta=got[1] if d["part"][0] != "r" else None) is not None
        if reason == R_.Picked and time.monotonic() - self.drag_end >= 0.3:
            return self.pick_wind3d(self._pointer(ev)) is not None or True
        return reason != R_.Located

    def pick_wind3d(self, pt):
        best = None
        for i, a, b in gwind.arrows(self.node):
            d = gz._seg_dist(np.asarray(pt, dtype=float), np.asarray(self._project(a))[:2], np.asarray(self._project(b))[:2])
            if d <= NEAR_PX and (best is None or d < best[0]):
                best = (d, i)
        self.wind_picked = None if best is None else best[1]
        self._say("Wind %d" % self.wind_picked if best else "No wind there", "drag the gizmo: arrows / squares move it, rings turn it" if best else "click a wind arrow")
        self._update()
        return self.wind_picked

    def move_wind3d(self, delta=None, R=None):
        if self.wind_picked is None:
            return None
        gwind.move(self.node, self.wind_picked, delta, R)
        r = gwind.rows(self.node)[self.wind_picked - 1]
        self._say("Wind %d" % self.wind_picked, "at (%.2f %.2f %.2f) blowing (%.2f %.2f %.2f)" % (tuple(r["pos"]) + tuple(r["dir"])))
        self._update()
        return r

    # ---- fit
    def fit_probe3d(self, origin, direction):
        import garment_fit
        hit = self._hit_point(origin, direction)
        if hit is None:
            self._say("Not on the garment", "click the garment")
            return None
        self.fit_last = v = garment_fit.probe(self.node, hit[0])
        self._say("%s %.1f %%" % (v["fit"], v["strain"]), "point %d: stretch %.1f %% along (%.2f %.2f %.2f), tension %.1f N/m, stress %.2f %s, pressure %.2f kPa, %s" % (
            hit[0], v["strain"], v["direction"][0], v["direction"][1], v["direction"][2], v["tension"], v["stress_unit"], v["unit"], v["pressure"], v["fit"]))
        return v

    # ---- keys and menu
    def pin_key(self, key):
        if self.lt_draw is not None and key in ("del", "delete", "backspace", "esc", "escape"):
            if key in ("esc", "escape") or len(self.lt_draw["pts"]) <= 1:
                self.lt_draw = None
                self._say("Line cancelled")
            else:
                self.lt_draw["pts"].pop()
                self._say("%d points" % len(self.lt_draw["pts"]), "the last point taken back")
            self._update()
            return True
        if self.mode3d == "pin" and key == "w":
            self.pin_w = time.monotonic()
            return True
        if key in ("enter", "return") and self.mode3d == "linetackavatar":
            return self.finish_linetack3d() is not None or True
        if key in ("del", "delete", "backspace"):
            data = gpin.load(self.node)
            if self.tack_picked is not None and not any(t["id"] == self.tack_picked for t in data["tacks"]):
                self.tack_picked = None                    # deleted meanwhile (menu, another tool)
            if self.lt_picked is not None and not any(t["id"] == self.lt_picked for t in data["linetacks"]):
                self.lt_picked = None
            if self.tack_picked is not None:
                return self.pin_action3d("tackdel3d") is not None
            if self.lt_picked is not None:
                return self.pin_action3d("ltdel3d") is not None
            if self.mode3d == "wind" and self.wind_picked is not None:
                return self.pin_action3d("winddel3d") is not None
            if self.mode3d == "pin" and self.mesh_sel:
                return self.pin_action3d("pindelsel3d") is not None
        if key in ("esc", "escape") and (self.mesh_sel or self.tack_first is not None or self.lt_first is not None or self.tack_picked is not None
                                         or self.lt_picked is not None or self.wind_picked is not None):
            self.mesh_sel, self.tack_first, self.lt_first, self.lt_avatar = {}, None, None, []
            self.tack_picked = self.lt_picked = self.wind_picked = None
            self._say("Nothing selected")
            self._update()
            return True
        return False

    def pin_key_transit(self, dev):
        """W held down (MD: W + Click) while in Pin mode."""
        if self.mode3d != "pin" or dev.keyString().lower() != "w":
            return False
        self.pin_wheld = bool(dev.isKeyDown())
        return True

    def _ask_length(self, now, ui):
        ui = ui or hou.ui
        b, text = ui.readInput("Thread length (mm)", buttons=("OK", "Cancel"), title="Thread Length", initial_contents="%.1f" % (now * 1000))
        if b != 0:
            return None
        try:
            return max(float(text) / 1000.0, 0.0)
        except ValueError:
            return None

    def pin_menu3d(self, item, ui=None):
        """An item of the Pins & Tacks menu.  -> what it did."""
        modes = dict((k, m) for k, m, _ in MODES3D)
        if item in modes:
            return self.set_mode3d(modes[item])
        tools = dict((k, t) for k, t, _ in TOOLS)
        if item in tools:
            return self.set_pin_tool(tools[item])
        return self.pin_action3d(item, ui)

    def pin_action3d(self, item, ui=None):
        node, M = self.node, None
        sel = np.array(sorted(self.mesh_sel), dtype=np.int64)

        def need_sel():
            if not len(sel):
                self._say("Nothing selected", "select mesh points first (Select Mesh)")
                return True
            return False
        out = None
        if item == "pinsel3d":
            if need_sel():
                return None
            out = gpin.add_pins(node, sel, self._mesh())
            self._say("%d pins" % len(out), "the selected points pinned where they are")
        elif item == "pindelsel3d":
            ids = gpin.pins_on(node, sel, self._mesh()) if len(sel) else []
            out = gpin.delete_pins(node, ids)
            self._say("%d pins deleted" % out, "the points are free at once")
        elif item == "pindelall3d":
            out = gpin.delete_pins(node, None)
            self._say("%d pins deleted" % out, "every pin")
        elif item in ("pinattach3d", "pindetach3d"):
            ids = gpin.pins_on(node, sel, self._mesh()) if len(sel) else None
            out = gpin.attach_pins(node, ids, on=item == "pinattach3d", M=self._mesh())
            self._say("%d pins %s" % (out, "attached to the avatar" if item == "pinattach3d" else "detached"),
                      "they follow the avatar (its joints, its move)" if item == "pinattach3d" else "they stay where they are")
        elif item == "pinsym3d":
            ids = gpin.pins_on(node, sel, self._mesh()) if len(sel) else None
            out = gpin.duplicate_pins_symmetric(node, ids, self._mesh())
            self._say("%d pins" % len(out), "on the symmetric panels")
        elif item in ("pfreeze3d", "punfreeze3d"):
            if need_sel():
                return None
            out = gpin.partial_freeze(node, sel, on=item == "pfreeze3d", M=self._mesh())
            self._say("Partial Freeze" if item == "pfreeze3d" else "Partial Unfreeze", "%d points frozen on their own" % out)
        elif item == "psolid3d":
            if need_sel():
                return None
            out = gpin.partial_solidify(node, sel, M=self._mesh())
            self._say("Partial Solidify", "the %d points keep their 3D shape" % len(sel))
        elif item == "punsolid3d":
            if need_sel():
                return None
            out = gpin.partial_unsolidify(node, sel, M=self._mesh())
            self._say("Partial Unsolidify", "%d solidified pieces left" % out)
        elif item == "psubdiv3d":
            if need_sel():
                return None
            out = gpin.subdivide(node, sel, M=self._mesh())
            self.mesh_sel = {}
            self._say("Subdivide", "the triangles there split in four (%d regions)" % out)
        elif item == "psubdivclear3d":
            out = gpin.clear_subdivide(node)
            self._say("Remove Subdivide", "%d regions removed" % out)
        elif item == "tackcopy3d":
            out = gpin.copy_tacks(node, [self.tack_picked] if self.tack_picked is not None else [])
            self._say("%d tacks copied" % out)
        elif item in ("tackpaste3d", "tackpastesym3d"):
            off = (0.01, 0.0) if item == "tackpaste3d" else (0.0, 0.0)
            out = gpin.paste_tacks(node, off, symmetric=item == "tackpastesym3d")
            self._say("%d tacks pasted" % len(out), "mirrored on the symmetric panels" if item == "tackpastesym3d" else "1 cm along pattern x")
        elif item == "tacksym3d":
            if self.tack_picked is None:
                self._say("No tack picked", "click a tack first")
                return None
            out = gpin.duplicate_tacks_symmetric(node, [self.tack_picked])
            self._say("%d tacks" % len(out), "on the symmetric panels")
        elif item == "tacklen3d":
            t = next((x for x in gpin.load(node)["tacks"] if x["id"] == self.tack_picked), None)
            if t is None:
                self._say("No tack picked", "click a tack first")
                return None
            L = self._ask_length(t["length"], ui)
            out = gpin.edit_tack(node, t["id"], length=L) if L is not None else None
        elif item == "tackdel3d":
            if self.tack_picked is None:
                return None
            out = gpin.delete_tacks(node, [self.tack_picked])
            self._say("Tack deleted", "its two ends are free at once")
            self.tack_picked = None
        elif item in ("ltflip3d", "ltlen3d", "ltdel3d"):
            lt = next((x for x in gpin.load(node)["linetacks"] if x["id"] == self.lt_picked), None)
            if lt is None:
                self._say("No line tack picked", "click a line tack first")
                return None
            if item == "ltflip3d":
                out = gpin.edit_line_tack(node, lt["id"], flip=not lt.get("flip"))
            elif item == "ltlen3d":
                L = self._ask_length(lt["length"], ui)
                out = gpin.edit_line_tack(node, lt["id"], length=L) if L is not None else None
            else:
                out = gpin.delete_line_tacks(node, [lt["id"]])
                self.lt_picked = None
        elif item == "windadd3d":
            out = self.wind_picked = gwind.add(node)
            self._say("Wind %d" % out, "a new wind controller: drag its gizmo")
        elif item == "winddel3d":
            if self.wind_picked is None:
                return None
            gwind.remove(node, self.wind_picked)
            out, self.wind_picked = self.wind_picked, None
            self._say("Wind deleted")
        self.pin_cache = None
        self._update()
        return out

    def pin_menu_states(self, put):
        for item, mode, _ in MODES3D:
            put(item, "value", self.mode3d == mode)
        for item, tool, _ in TOOLS:
            put(item, "value", self.pin_tool == tool)

    # ---- drawing
    def _pin_shown(self, shown):
        for k in ("tacks", "tackpick", "lasso", "winds", "windpick", "meshsel", "pins", "tackends", "ltdraw"):
            shown[k] = hou.Geometry()
        try:
            M = self._mesh()
        except (hou.Error, AttributeError, TypeError, ValueError):
            return shown
        P = M["P"]
        ends = self._tack_ends()
        shown["tacks"] = _lines([(a, b) for _, _, a, b in ends])
        shown["tackends"] = _points([x for _, _, a, b in ends for x in (a, b)]) if ends else hou.Geometry()
        picked = [(a, b) for tid, kind, a, b in ends if (kind == "tack" and tid == self.tack_picked) or (kind == "line" and tid == self.lt_picked)]
        shown["tackpick"] = _lines(picked)
        if self.mode3d not in PIN_MODES:
            return shown
        if self.lt_draw is not None:                       # the line being drawn, on the cloth (its nearest mesh points)
            line = drawn_polyline(self.lt_draw["pts"])
            near = [gpin._nearest_point(M["patch"], M["uv"], self.lt_draw["panel"], q) for q in line]
            shown["ltdraw"] = _lines([[P[i] for i in near if i >= 0]]) if len(line) > 1 else hou.Geometry()
        idx = [i for i in self.mesh_sel if i < len(P)]
        shown["meshsel"] = _points(P[idx]) if idx else hou.Geometry()
        pins = [gpin._nearest_point(M["patch"], M["uv"], p["panel"], p["q"]) for p in gpin.load(self.node)["pins"]]
        pins = [i for i in pins if i >= 0]
        shown["pins"] = _points(P[pins]) if pins else hou.Geometry()
        if self.pin_path and self.pin_tool == "lasso":
            vp = self.scene_viewer.curViewport()
            pts = []
            for x, y in self.pin_path:
                try:
                    d, o = vp.mapToWorld(float(x), float(y))
                    pts.append(np.array(o, dtype=float) + np.array(d, dtype=float) * 0.5)
                except (AttributeError, hou.Error):
                    pass
            if len(pts) > 1:
                shown["lasso"] = _lines([pts + pts[:1]])
        if self.mode3d == "wind":
            shown["winds"] = _lines([(a, b) for _, a, b in gwind.arrows(self.node)])
            shown["windpick"] = _lines([(a, b) for i, a, b in gwind.arrows(self.node) if i == self.wind_picked])
            g = self._wind_gizmo()
            if g is not None:
                parts = g[0]
                for k in "012":
                    shown["g" + k] = _lines([parts[n] for n in ("a" + k, "r" + k) if n in parts])
                shown["gp"] = _lines([parts[n] for n in parts if n[0] == "p"])
        elif self.mode3d in ("selmesh", "pin"):
            g = self._sel_gizmo()
            if g is not None:
                parts = g[0]
                for k in "012":
                    shown["g" + k] = _lines([parts[n] for n in ("a" + k,) if n in parts])
                shown["gp"] = _lines([parts[n] for n in parts if n[0] == "p"])
        return shown


# ---- the pattern tool's Tack (MD: Tack in the 2D window; a mixin of garment_pattern_edit.State)
TOOLS2D = (("tack2d", "Tack", "", "Tack: click a point inside a pattern, then the point to tie it to (Garment Sim's Tack Length); click a tack to pick it, "
                                  "press on its end and drag to move it, Del deletes it"),)
LINES2D = (("tack2d", (1.0, 0.55, 0.1), 2.0, False), ("tack2dpick", (1.0, 1.0, 0.3), 3.5, False))
NEAR2D = 0.008                                         # m in pattern space: how near a tack or its end a click has to be


def _lines2d(polys):
    g = hou.Geometry()
    for pts in polys:
        if len(pts) < 2:
            continue
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([(float(q[0]), float(q[1]), 0.0) for q in pts]):
            poly.addVertex(p)
    return g


class Tack2D(object):
    def _tack2d_init(self):
        self.t2_first, self.t2_picked, self.t2_drag = None, None, None

    def _t2_sim(self):
        import garment_tools
        sims = garment_tools._sims_of(self.node) if self.node is not None else []
        return sims[0] if sims else None

    def _t2_segments(self):
        """[(id, end a (x, y), end b (x, y) or None: on the avatar)] of the tacks of the Garment Sim this pattern feeds."""
        sim = self._t2_sim()
        if sim is None:
            return []
        out = []
        for t in gpin.load(sim)["tacks"]:
            a = tuple(t["a"]["q"]) if t["a"].get("avatar") is None else None
            b = tuple(t["b"]["q"]) if t["b"].get("avatar") is None else None
            if a is None:
                a, b = b, None
            if a is not None:
                out.append((t["id"], a, b))
        return out

    def _m_tack2d(self, reason, pos, shift, ctrl, screen):
        R_ = hou.uiEventReason
        sim = self._t2_sim()
        if reason == R_.Located:
            return False
        if sim is None:
            if reason in (R_.Start, R_.Picked):
                self._say("No Garment Sim", "this pattern feeds no Garment Sim: tacks live on the garment")
            return True
        if reason == R_.Start and self.t2_picked is not None:
            t = next((x for x in gpin.load(sim)["tacks"] if x["id"] == self.t2_picked), None)
            for side in ("a", "b"):
                if t is not None and t[side].get("avatar") is None and np.hypot(*(np.asarray(t[side]["q"]) - np.asarray(pos[:2]))) <= NEAR2D:
                    self.t2_drag = side
                    return True
        if reason == R_.Active:
            return self.t2_drag is not None
        if reason == R_.Changed and self.t2_drag is not None:
            side, self.t2_drag = self.t2_drag, None
            self.drag_end = time.monotonic()
            pi = self._hit_panel(pos)
            if pi is None:
                self._say("Not moved", "release inside a pattern")
                return True
            gpin.edit_tack(sim, self.t2_picked, **{side: {"panel": self.panels[pi]["name"], "q": gpin._r(pos[:2])}})
            self._say("Tack end moved", "tack %d" % self.t2_picked)
            self._redraw()
            return True
        if not self._click(reason):
            return reason != R_.Located
        return self.click_tack2d(pos) is not None or True

    def click_tack2d(self, pos):
        sim = self._t2_sim()
        q = np.asarray(pos[:2], dtype=float)
        if self.t2_first is None:
            for tid, a, b in self._t2_segments():
                d = gz._seg_dist(q, np.asarray(a), np.asarray(b if b is not None else a))
                if d <= NEAR2D * 0.75:
                    self.t2_picked = tid
                    self._say("Tack %d picked" % tid, "drag an end to move it, Del deletes it")
                    self._redraw()
                    return tid
        pi = self._hit_panel(pos)
        if pi is None:
            self.t2_picked = None
            self._say("Not inside a pattern", "click a point inside a pattern")
            self._redraw()
            return None
        end = {"panel": self.panels[pi]["name"], "q": gpin._r(q)}
        if self.t2_first is None:
            self.t2_first = end
            self._say("First end", "now click the point to tie it to")
            self._redraw()
            return None
        tid = gpin.add_tack(sim, self.t2_first, end)
        self.t2_first, self.t2_picked = None, tid
        self._say("Tack %d" % tid, "thread length %.1f mm" % (sim.evalParm("tacklength") * 1000))
        self._redraw()
        return tid

    def _tack2d_key(self, key):
        sim = self._t2_sim()
        if key in ("del", "delete", "backspace") and self.t2_picked is not None and sim is not None:
            gpin.delete_tacks(sim, [self.t2_picked])
            self._say("Tack deleted", "tack %d" % self.t2_picked)
            self.t2_picked = None
            self._redraw()
            return True
        if key in ("esc", "escape") and (self.t2_first is not None or self.t2_picked is not None):
            self.t2_first = self.t2_picked = None
            self._say("Cancelled")
            self._redraw()
            return True
        return False

    def _tack2d_geos(self):
        segs = self._t2_segments() if self.node is not None else []
        tick = lambda a: [(a[0] - 0.004, a[1] - 0.004), (a[0] + 0.004, a[1] + 0.004)]
        lines = [[a, b] if b is not None else tick(a) for _, a, b in segs]
        if self.t2_first is not None:
            lines.append(tick(self.t2_first["q"]))
        return {"tack2d": _lines2d(lines), "tack2dpick": _lines2d([[a, b] if b is not None else tick(a) for tid, a, b in segs if tid == self.t2_picked])}
