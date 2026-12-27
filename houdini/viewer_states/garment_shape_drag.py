"""Viewer state of the Garment Sim asset (a file state, registered from HOUDINI_PATH/viewer_states): MD's Select/Move
in the 3D window.

Simulation on (Drag Cloth in Viewport, or Space here): press on the cloth and drag; the cloth follows the pointer in
the view plane, the rest of the garment is simulated (garment_shape.pinch):
  - Quick Pinch: the one point nearest the pointer is pulled.
  - Advanced Pinch with Soft Selection: the points within Grab Radius, measured along the cloth (surface) or straight,
    of the pressed panel (or the selected panels) only if asked, each pulled as far as its weight: Pinch Strength
    times the falloff (smooth, linear, bell, constant) of its distance.  Points of weight 1 follow the pointer
    exactly, the others stay simulated and are pulled as hard as their weight.
  - Symmetric Pinch (Ctrl+Q, or the menu): when the pressed panel has a symmetric partner (Garment Pattern, Linked
    Editing: Symmetric), the partner's matching points are pulled too, by the drag mirrored in the plane between
    the two panels (garment_shape.symmetric_pinch).
  Release to let go.  Every press answers: the cloth moves, or a message says why it did not.
Simulation off (Select/Move in Viewport, or Space again): click a panel to select it (Shift+click: more panels, Esc:
none).  A gizmo shows at the selection: drag an arrow to move along it, a yellow square to move in its plane, a ring
to turn about its axis.  Release: the panels stay there; the move is stored in the Garment Arrange node that feeds
Garment Sim (Direct Positioning of each panel) and made on the kept (draped) shape too, as one undo step.
  - Unified Gizmo shows arrows, squares and rings together; Divided Gizmo (Q Select, W Move, E Rotate) one kind.
  - Gizmo Axis: Local (the panel's own pattern x, y and outer side), World, or Screen (the view's right, up, depth).
  - Gizmo Scale: + bigger, - smaller, = back to 1.
Right mouse button: the same as a menu, Quick / Advanced Pinch and Simulate, Display (Show Garment, Show Avatar, Show
Arrangement Points, Show Sewing Lines, Show Statistics, 3D Surface: Garment Sim's Display parameters), Properties...
of the selected panels (MD's Property Editor: Fabric, Particle Distance, Collision Thickness, with Flip, Flat and
Linked state shown) and Select All with Same Property (fabric, Particle Distance, Collision Thickness).  On the avatar
(the pointer over the body, nearer than the cloth) the menu is the avatar's: Show Avatar, Avatar Collision, Move
Avatar to Ground / Center, Reset Avatar Transform.  Show Statistics puts the garment's points, edges, triangles,
patterns and seams and the solver's frames a second and step time in the viewport's info panel.  The settings are
Garment Sim's parameters (Pinch, Gizmo, Display)."""
import time

import numpy as np
import hou
import garment_gizmo as gz
import garment_link, garment_shape
import garment_pattern as gp

NAME = garment_shape.STATE
MENU = NAME + "_menu"
ICON = garment_shape.ICON
LINES = (("selected", (1.0, 0.95, 0.2), 2.0), ("moving", (0.2, 1.0, 1.0), 1.5), ("g0", gz.COLORS["0"], 3.0), ("g1", gz.COLORS["1"], 3.0),
         ("g2", gz.COLORS["2"], 3.0), ("gp", gz.COLORS["p"], 3.0), ("gactive", gz.COLORS["active"], 5.0))
KEYS = {"q": "select", "w": "move", "e": "rotate"}
DISPLAY = (("showgarment", "Show Garment"), ("showavatar", "Show Avatar"), ("showpoints", "Show Arrangement Points"),
           ("showsewing", "Show Sewing Lines"), ("showstats", "Show Statistics"))
SURFACES = ("solid", "wireframe", "translucent")
AVATAR = (("avatarshow", "Show Avatar"), ("avatarcollide", "Avatar Collision"), ("avatarground", "Move Avatar to Ground"),
          ("avatarcenter", "Move Avatar to Center"), ("avatarreset", "Reset Avatar Transform"))
SAME = (("samefabric", "fabric", "Same Fabric"), ("samepdist", "pdist", "Same Particle Distance"), ("samecthick", "cthick", "Same Collision Thickness"))
CLOTH_ITEMS = ("gizmobigger", "gizmosmaller", "gizmoreset", "pinchsym", "simulate", "properties") + tuple(k for k, _, _ in SAME) + tuple(k for k, _ in DISPLAY)
HUD = {"title": "Garment Statistics", "icon": ICON, "rows": [{"id": k, "label": label} for k, label in garment_shape.STAT_ROWS]}
BIGGER, SMALLER, RESET = ("+", "shift+=", "shift++", "plus", "numpad+", "kp+"), ("-", "minus", "numpad-", "kp-"), ("=", "equal")


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([tuple(float(c) for c in q) for q in pts]):
            poly.addVertex(p)
    return g


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.idx, self.drag_end, self.acted = None, None, 0.0, 0.0
        self.selected, self.gdrag, self.hot, self.view, self.cache = [], None, None, np.array([0.0, 0.0, -1.0]), None
        self.draw = {}
        for key, color, width in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(tuple(color) + (1.0,)), "line_width": width})
            self.draw[key] = d
        d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, state_name + "_pinch", hou.Geometry())
        d.setParams({"color1": hou.Vector4(1.0, 0.55, 0.1, 1.0), "radius": 4.0})
        self.draw["pinch"] = d
        d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, state_name + "_sewing", hou.Geometry())
        d.setParams({"color1": hou.Vector4(1.0, 0.35, 0.25, 1.0), "line_width": 1.5})
        self.draw["sewing"] = d                            # Show Sewing Lines: a line between the sewn points
        self.ray, self.hud_at, self.hud_on, self.on_avatar = None, 0.0, False, False

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage(ICON, short, 4.0)
        self.scene_viewer.setPromptMessage("Select/Move: " + (detail or short))

    # ---- lifecycle
    def onEnter(self, kwargs):
        self._begin(kwargs["node"])

    def onGenerate(self, kwargs):
        # entered by name (the node's Drag Cloth / Select/Move in Viewport button): in a pinned viewer the current node
        # is the display node, so the button passes the node in a session variable
        node = hou.node(getattr(hou.session, "_garment_shape_node", "") or "") or self.scene_viewer.currentNode()
        self._begin(node if node is not None and node.type().name() == garment_shape.SIM else None)

    def _begin(self, node):
        self.node, self.idx, self.selected, self.gdrag, self.hot, self.cache = node, None, [], None, None, None
        self.sym = None
        if node is None:
            self._say("No garment node", "select a Garment Sim node and press its Drag Cloth or Select/Move in Viewport button")
            return
        for d in self.draw.values():
            d.show(True)
        if self._simulating():
            self._say("Drag the cloth", "the simulation runs: press on the cloth and drag (%s Pinch).  Space: simulation off" % self._parm("pinchmode").title())
        else:
            self._say("Click a panel", "simulation off: click a panel (Shift: more), then drag the gizmo.  Q / W / E Select / Move / Rotate, "
                                       "+ / - / = gizmo size, Space: simulate, right mouse button: menu")
        self._update()

    def onExit(self, kwargs):
        for d in self.draw.values():
            d.show(False)
        self._hud(False)

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        S = garment_shape.session(self.node) if self.node is not None else None
        if S is not None and S.log and S.log[-1][1] != getattr(self, "sew_frame", None) and self._parm("showsewing"):
            self.sew_frame = S.log[-1][1]                  # Show Sewing Lines follows the simulated cloth, a frame at a time
            self.draw["sewing"].setGeometry(_lines(garment_shape.sewing_lines(self.node)))
        for d in self.draw.values():
            d.draw(handle)
        if S is not None:
            S.draws += 1
        if self.node is not None and time.monotonic() - self.hud_at > 0.25:   # the solver's speed, 4 times a second
            self._hud()

    def _hud(self, on=None):
        """Show Statistics: the garment's statistics and the solver's speed in the viewport's info panel."""
        on = bool(self.node is not None and self._parm("showstats")) if on is None else on
        self.hud_at = time.monotonic()
        try:
            if not on:
                if self.hud_on:
                    self.scene_viewer.hudInfo(show=False)
                self.hud_on = False
                return None
            values = garment_shape.statistics_text(garment_shape.statistics(self.node))
            if not self.hud_on:
                self.scene_viewer.hudInfo(template=HUD, values=values, show=True)
            else:
                self.scene_viewer.hudInfo(values=values)
            self.hud_on = True
            return values
        except hou.Error:
            return None

    def _simulating(self):
        return self.node is not None and garment_shape.session(self.node) is not None

    def _parm(self, name):
        return self.node.evalParm(name)

    def _set(self, name, value):
        with hou.undos.disabler():                         # tool settings: the undo steps stay the moves
            self.node.parm(name).set(value)
        self.cache = None

    # ---- mouse
    def onMouseEvent(self, kwargs):
        ev = kwargs["ui_event"]
        if self.node is None:
            return False
        self.ray = ev.ray()                                 # where the right mouse button menu opens
        if self._simulating():
            return self._pinch_event(ev, ev.reason())
        return self._select_event(ev, ev.reason())

    def _pinch_event(self, ev, reason):
        if reason == hou.uiEventReason.Located:
            return False
        press = reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked)
        if reason == hou.uiEventReason.Picked and time.monotonic() - self.drag_end < 0.3:
            return False                                    # the Picked that can follow the end of a drag
        S = garment_shape.session(self.node)
        if S.client is None:
            if press:
                self._say("Still starting...", "the cloth solver is still starting")
            return False
        garment_shape._tick()                               # keep frames coming while the button is down
        S = garment_shape.session(self.node)
        if S is None:                                       # the tick ended the session (the solver stopped)
            return False
        origin, direction = ev.ray()
        if press:
            p, nrm, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            tri = self.node.geometry().intersect(origin, direction, p, nrm, uvw)
            if tri < 0 or S.tris is None or tri >= len(S.tris):
                self._say("No cloth there", "press on the cloth and drag")
                return False
            if reason == hou.uiEventReason.Picked:          # a click without a drag
                self._say("Press and drag", "hold the button on the cloth and move the pointer")
                return False
            hit = np.array(p, dtype=float)
            st = garment_shape.pinch_settings(self.node)
            idx, w = garment_shape.pinch(S.P, S.tris, S.pairs, S.patch, hit, tri, st, self.selected or None)
            if not len(idx):
                self._say("Nothing to pull", "Selected Panels Only: no point of %s within Grab Radius" % (", ".join(self.selected) or "the pressed panel"))
                return False
            self.idx, self.w, self.P0 = idx, w, np.array(S.P[idx], dtype=float)
            self.sym = None
            if st["symmetric"] and S.uv is not None:
                sidx, sw, normal = garment_shape.symmetric_pinch(S.P, S.uv, S.patch, idx, w, garment_shape.symmetric_maps(self.node))
                if len(sidx):
                    self.sym = (sidx, sw, np.array(S.P[sidx], dtype=float), normal)
            self.plane, self.gen, self.hit = (hou.Vector3(p), hou.Vector3(direction)), S.gen, hit
            gi, gt_, gw = self._grab(np.zeros(3))
            S.ngrab = len(gi)
            S.client.send(gi, gt_, gw)
            self.draw["pinch"].setGeometry(self._points(gt_))
            sym = "" if not st["symmetric"] else ", symmetric: %d points of %s" % (len(self.sym[0]), ", ".join(sorted(set(S.patch[self.sym[0]])))) \
                if self.sym is not None else ", symmetric: the pressed panel has no symmetric partner"
            self._say("%s Pinch: %d points" % (st["mode"].title(), len(idx)), "%s Pinch: %d points%s%s" % (
                st["mode"].title(), len(idx), "" if st["mode"] == "quick" else ", %s falloff over %.0f mm %s, strength %.2f%s" % (
                    st["falloff"], st["radius"] * 1000, "along the cloth" if st["dist"] == "surface" else "straight", st["strength"],
                    ", selected panels only" if st["only"] else ""), sym))
            return True
        if self.idx is None:
            return False
        if S.gen != self.gen:                               # the mesh was replaced during the drag: these point numbers are gone
            self._release(S)
            return False
        if reason == hou.uiEventReason.Active:              # dragging: move the grabbed patch in the view plane
            q = np.array(hou.hmath.intersectPlane(self.plane[0], self.plane[1], origin, direction), dtype=float)
            gi, targets, gw = self._grab(q - self.hit)
            S.client.send(gi, targets, gw)
            self.draw["pinch"].setGeometry(self._points(targets))
            return True
        if reason == hou.uiEventReason.Changed:             # button released
            S.client.send([], [])
            self._release(S)
            return True
        return False

    def _grab(self, d):
        """(points, targets, weights) of the pinch for the pointer's displacement d: the grabbed points, and with
        Symmetric Pinch their partners, moved by d mirrored."""
        idx, targets, w = self.idx, garment_shape.pinch_targets(self.P0, self.w, d), self.w
        if getattr(self, "sym", None) is not None:
            sidx, sw, sP0, normal = self.sym
            idx = np.concatenate([idx, sidx]).astype(np.int32)
            targets = np.concatenate([targets, garment_shape.pinch_targets(sP0, sw, garment_shape.mirrored(d, normal))])
            w = np.concatenate([w, sw]).astype(np.float32)
        return idx, targets, w

    def _release(self, S):
        self.idx, S.ngrab, self.drag_end = None, 0, time.monotonic()
        self.draw["pinch"].setGeometry(hou.Geometry())

    @staticmethod
    def _points(P):
        g = hou.Geometry()
        g.createPoints([tuple(float(c) for c in q) for q in P])
        return g

    # ---- simulation off: select panels, move and turn them with the gizmo
    @staticmethod
    def _shift(ev):
        try:
            return bool(ev.device().isShiftKey())
        except AttributeError:
            return False

    def _panel_at(self, ev):
        origin, direction = ev.ray()
        geo = self.node.geometry()
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        prim = geo.intersect(origin, direction, p, n, uvw) if geo is not None else -1
        return geo.prim(prim).attribValue("panel") if prim >= 0 and geo.findPrimAttrib("panel") else None

    def _project(self, q):
        return tuple(self.scene_viewer.curViewport().mapToScreen(hou.Vector3(*(float(c) for c in q))))[:2]

    def _shown(self):
        """(positions (N,3), panel name per point) of the garment as the view shows it."""
        geo = self.node.geometry()
        P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
        names = np.array(geo.pointStringAttribValues("patch")) if geo.findPointAttrib("patch") else np.full(len(P), "")
        return P, names

    def _frame(self):
        """(pivot, axes rows) of the gizmo for the selected panels: the middle of their bounding box; the axes of the
        Gizmo Axis setting."""
        key = (tuple(self.selected), self.node.cookCount(), self._parm("gizmoaxis"), tuple(np.round(self.view, 6)))
        if self.cache is not None and self.cache[0] == key:
            return self.cache[1]
        P, names = self._shown()
        sel = np.isin(names, self.selected)
        if not sel.any():
            return None
        pivot = (P[sel].min(axis=0) + P[sel].max(axis=0)) / 2
        mode = self._parm("gizmoaxis")
        if mode == "screen":
            axes = gz.screen_axes(self._project, pivot, self.view)
        elif mode == "local":
            f = garment_shape.panel_frame_now(self.node, self.selected[-1])
            arr = garment_shape.arrange_of(self.node) if f is None else None
            if f is None and arr is not None:
                import garment_arrange
                f = garment_arrange.panel_frame(arr, self.selected[-1])
            axes = np.eye(3) if f is None else np.asarray(f[1], dtype=float)
        else:
            axes = np.eye(3)
        self.cache = (key, (pivot, axes))
        return pivot, axes

    def _gizmo(self):
        """(parts {name: polyline}, pivot, axes, arrow length, pick tolerance) of the gizmo as drawn now, or None."""
        if not self.selected:
            return None
        f = self._frame()
        if f is None:
            return None
        pivot, axes = f
        R, t = (self.gdrag["R"], self.gdrag["t"]) if self.gdrag is not None else (np.eye(3), np.zeros(3))
        if self.gdrag is not None:                          # the gizmo goes with the panels while they are dragged
            pivot = pivot + t
            if self._parm("gizmoaxis") == "local":
                axes = axes @ R.T
        scale = self._parm("gizmoscale")
        L = gz.length(scale, gz.pixels_per_metre(self._project, pivot, self.view))
        kinds = gz.parts_shown(self._parm("gizmomode"), self._parm("gizmotool"))
        return gz.parts(pivot, axes, L, kinds), pivot, axes, L, gz.PICK * scale

    def _mouse(self, ev, pivot):
        """The pointer on the screen: where its ray passes the pivot's depth, projected (the gizmo's own space)."""
        o, d = (np.array(v, dtype=float) for v in ev.ray())
        return self._project(o + d * ((pivot - o) @ d) / (d @ d))

    def _select_event(self, ev, reason):
        o, d = (np.array(v, dtype=float) for v in ev.ray())
        if np.linalg.norm(d) > 0:
            self.view = d / np.linalg.norm(d)
        R_ = hou.uiEventReason
        if reason == R_.Located:
            g = self._gizmo()
            hot = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[4]) if g else None
            self.hot = hot
            self._update()
            return False
        if reason == R_.Active and self.gdrag is not None:
            got = gz.drag(self.gdrag["part"], self.gdrag["pivot"], self.gdrag["axes"], self.gdrag["ray0"], (o, d))
            if got is not None:
                self.gdrag["R"], self.gdrag["t"] = got
            self._update()
            return True
        if reason == R_.Changed:
            self.drag_end = time.monotonic()
            if self.gdrag is not None:
                self._commit()
                return True
            return False
        if reason not in (R_.Start, R_.Picked):
            return False
        now = time.monotonic()
        if now - self.acted < 0.3 or (reason == R_.Picked and now - self.drag_end < 0.3):
            return True                                     # one action per click (Start, then Picked)
        self.acted = now
        g = self._gizmo()
        part = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[4]) if g else None
        if part is not None and reason == R_.Start:         # press on the gizmo: drag it
            pivot, axes = self._frame()
            self.gdrag = {"part": part, "pivot": pivot, "axes": axes, "ray0": (o, d), "R": np.eye(3), "t": np.zeros(3)}
            self.hot = part
            self._update()
            return True
        if part is not None:
            return True
        panel = self._panel_at(ev)
        if panel is not None and self._shift(ev):
            if panel in self.selected:
                self.selected.remove(panel)
            else:
                self.selected.append(panel)
        elif panel is not None:
            self.selected = [panel]
        else:
            self.selected = []
        self.cache = None
        self._say("%d selected" % len(self.selected) if self.selected else "Nothing selected",
                  ("%s: drag the gizmo (arrows move, squares move in a plane, rings turn).  Q / W / E, + / - / =, right mouse button: menu"
                   % ", ".join(self.selected)) if self.selected else "click a panel (Shift: more)")
        self._update()
        return True

    def _commit(self):
        g, self.gdrag = self.gdrag, None
        moved = np.linalg.norm(g["t"]) > 1e-7 or np.abs(g["R"] - np.eye(3)).max() > 1e-7
        if not moved:
            self._update()
            return None
        done = garment_shape.move_panels(self.node, list(self.selected), g["R"], g["t"], g["pivot"])
        self.cache = None
        if not done["arranged"] and not done["kept"]:
            self._say("Nothing to move", "the panels are moved in the Garment Arrange node that feeds this one (none here) or in the kept shape (none yet)")
        else:
            ang = np.degrees(np.arccos(np.clip((np.trace(g["R"]) - 1) / 2, -1.0, 1.0)))
            self._say("Moved" if ang < 1e-3 else "Turned %.1f deg" % ang, "%s %s%s%s" % (
                ", ".join(self.selected), "moved %.1f mm" % (np.linalg.norm(g["t"]) * 1000) if ang < 1e-3 else "turned %.1f degrees" % ang,
                " (arrangement)" if done["arranged"] else "", " and the draped shape" if done["kept"] else ""))
        self._update()
        return done

    # ---- drawing
    def _update(self):
        if self.node is None:
            return
        shown = {k: hou.Geometry() for k in self.draw if k != "pinch"}
        if self.selected and not self._simulating():
            geo = self.node.geometry()
            sel = hou.Geometry()
            sel.merge(geo)
            if sel.findPrimAttrib("panel"):
                sel.deletePrims([p for p in sel.prims() if p.attribValue("panel") not in self.selected])
            shown["selected"] = sel
            if self.gdrag is not None:
                mv = hou.Geometry()
                mv.merge(sel)
                P = np.frombuffer(mv.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
                mv.setPointFloatAttribValuesFromString("P", garment_shape.rigid(P, self.gdrag["R"], self.gdrag["t"], self.gdrag["pivot"]).astype(np.float32).tobytes(),
                                                       hou.numericData.Float32)
                shown["moving"] = mv
            g = self._gizmo()
            if g is not None:
                parts = g[0]
                for k in "012":
                    shown["g" + k] = _lines([parts[n] for n in ("a" + k, "r" + k) if n in parts])
                shown["gp"] = _lines([parts[n] for n in parts if n[0] == "p"])
                if self.hot in parts:
                    shown["gactive"] = _lines([parts[self.hot]])
        shown["sewing"] = _lines(garment_shape.sewing_lines(self.node)) if self._parm("showsewing") else hou.Geometry()
        for k, geo in shown.items():
            self.draw[k].setGeometry(geo)
        self.scene_viewer.curViewport().draw()

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if self.node is None:
            return False
        if key in KEYS:
            self._tool(KEYS[key])
        elif key in BIGGER or key in SMALLER or key in RESET:
            self._scale("bigger" if key in BIGGER else "smaller" if key in SMALLER else "reset")
        elif key == "space":
            self._toggle_sim()
        elif key == "ctrl+q":
            self._symmetric(not self._parm("pinchsym"))
        elif key in ("esc", "escape") and (self.gdrag is not None or self.selected):
            if self.gdrag is not None:
                self.gdrag = None
                self._say("Cancelled", "the move was cancelled")
            else:
                self.selected = []
                self._say("Nothing selected", "click a panel (Shift: more)")
            self._update()
        else:
            return False
        return True

    def _symmetric(self, on):
        self._set("pinchsym", int(bool(on)))
        self._say("Symmetric Pinch %s" % ("on" if on else "off"), "Symmetric Pinch (Ctrl+Q) %s: a pinch on a panel with a symmetric partner pulls the partner mirrored" % ("on" if on else "off"))

    def _tool(self, tool):
        self._set("gizmomode", "divided")
        self._set("gizmotool", tool)
        self._say("%s gizmo" % tool.title(), "Divided Gizmo: %s (Q select, W move, E rotate)" % tool)
        self._update()

    def _scale(self, how):
        v = self._parm("gizmoscale")
        v = {"bigger": v * gz.STEP, "smaller": v / gz.STEP, "reset": 1.0}[how]
        self._set("gizmoscale", float(min(max(v, 0.2), 5.0)))
        self._say("Gizmo scale %.2f" % self._parm("gizmoscale"))
        self._update()

    def _toggle_sim(self):
        if self._simulating():
            garment_shape.stop()
            self._say("Simulation off", "the shape is kept: click a panel to move it with the gizmo")
        else:
            garment_shape.start(self.node)
        self._update()

    def _hits(self):
        """(distance to the cloth, distance to the body) along the pointer's last ray (None: missed)."""
        if self.ray is None:
            return None, None
        origin, direction = self.ray
        out = []
        for geo in (self.node.geometry(), self.node.node("body_triangles").geometry() if self.node.node("body_triangles") else None):
            p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            prim = geo.intersect(origin, direction, p, n, uvw) if geo is not None else -1
            out.append((p - origin).length() if prim >= 0 else None)
        return out[0], out[1]

    def _avatar_under(self):
        """MD: a right click on the avatar opens the avatar's menu: the body is under the pointer, nearer than the cloth."""
        cloth, body = self._hits()
        return body is not None and (cloth is None or body < cloth)

    def _panels_here(self):
        """The selected panels, or the panel under the pointer."""
        if self.selected:
            return list(self.selected)
        if self.ray is None:
            return []
        origin, direction = self.ray
        geo = self.node.geometry()
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        prim = geo.intersect(origin, direction, p, n, uvw) if geo is not None else -1
        return [geo.prim(prim).attribValue("panel")] if prim >= 0 and geo.findPrimAttrib("panel") else []

    def onMenuPreOpen(self, kwargs):
        if self.node is None:
            return
        menu = kwargs.get("menu")
        if menu in ("gizmomode", "gizmotool", "gizmoaxis", "pinchmode", "surface3d"):
            kwargs["menu_states"]["value"] = self._parm(menu)
        states = kwargs.get("menu_item_states") or {}

        def put(item, key, value):                          # an item of another (sub)menu is not in this call's states
            try:
                states[item][key] = value
            except (KeyError, TypeError):
                pass
        if menu == MENU:
            self.on_avatar = self._avatar_under()
        put("simulate", "value", self._simulating())
        put("pinchsym", "value", bool(self._parm("pinchsym")))
        for item, _ in DISPLAY:
            put(item, "value", bool(self._parm(item)))
        put("avatarshow", "value", bool(self._parm("showavatar")))
        put("avatarcollide", "value", bool(self._parm("avatarcollide")))
        if menu == MENU:
            for item, _ in AVATAR:                          # on the avatar: its menu alone
                put(item, "visible", self.on_avatar)
            for item in CLOTH_ITEMS:
                put(item, "visible", not self.on_avatar)
            for item in ("avatarground", "avatarcenter", "avatarreset"):
                put(item, "enable", garment_shape.avatar_of(self.node) is not None)

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        if self.node is None:
            return
        choices = {"gizmomode": gz.MODES, "gizmotool": gz.TOOLS, "gizmoaxis": gz.AXES, "pinchmode": ("quick", "advanced")}
        if item in choices:
            v = kwargs.get(item)
            v = choices[item][v] if isinstance(v, int) else v
            if item == "gizmotool":
                self._tool(v)
            else:
                self._set(item, v)
                self._say({"gizmomode": "%s Gizmo", "gizmoaxis": "Gizmo axis: %s", "pinchmode": "%s Pinch"}[item] % v.title())
        elif item in ("gizmobigger", "gizmosmaller", "gizmoreset"):
            self._scale(item[5:])
        elif item == "simulate":
            self._toggle_sim()
        elif item == "pinchsym":
            self._symmetric(not self._parm("pinchsym"))
        elif item == "surface3d":
            v = kwargs.get(item)
            self._set(item, SURFACES[v] if isinstance(v, int) else v)
            self._say("3D Surface: %s" % self._parm(item).title())
        elif item in dict(DISPLAY):
            on = not self._parm(item)
            self._set(item, int(on))
            self._say("%s %s" % (dict(DISPLAY)[item], "on" if on else "off"))
            if item == "showstats":
                self._hud()
        elif item in dict(AVATAR):
            try:
                self._say(dict(AVATAR)[item], garment_shape.avatar_action(self.node, item))
            except ValueError as e:
                short, _, detail = str(e).partition("|")
                self._say(short, detail)
        elif item == "properties":
            self.properties()
        elif item in [k for k, _, _ in SAME]:
            self.select_same(dict((k, key) for k, key, _ in SAME)[item])
        self._update()

    def properties(self, ui=None):
        """MD's Property Editor for the selected panels (or the one under the pointer): Fabric, Particle Distance and
        Collision Thickness to edit, Flip, Flat and Linked Editing shown.  -> what was set ({} when nothing)."""
        names = self._panels_here()
        pat = garment_shape.pattern_of(self.node)
        if not names or pat is None:
            self._say("Nothing selected", "click a panel first (simulation off), or open the menu over a panel")
            return {}
        try:
            done = gp.edit_properties(pat, names, fabrics=garment_shape.fabric_names(self.node), arrange=garment_shape.arrange_of(self.node), ui=ui)
        except ValueError as e:
            self._say("Not set", str(e))
            return {}
        self._say("Properties set" if done else "Properties", "%s: %s" % (", ".join(names), ", ".join("%s %s" % kv for kv in done.items()) or "unchanged"))
        return done

    def select_same(self, key):
        """Select All with Same Property: every panel whose fabric / Particle Distance / Collision Thickness is that of
        the selected panels (or the one under the pointer)."""
        names = self._panels_here()
        pat = garment_shape.pattern_of(self.node)
        if not names or pat is None:
            self._say("Nothing selected", "click a panel first")
            return []
        panels, _ = gp.load(pat)
        self.selected = gp.same_property(panels, names, key)
        self.cache = None
        self._say("%d selected" % len(self.selected), "the panels with the same %s: %s" % (
            {"fabric": "fabric", "pdist": "Particle Distance", "cthick": "Collision Thickness"}[key], ", ".join(self.selected)))
        self._update()
        return self.selected


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Select/Move (3D)", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon(ICON)
    menu = hou.ViewerStateMenu(MENU, "Select/Move")
    menu.addRadioStrip("gizmomode", "Gizmo", "unified")
    menu.addRadioStripItem("gizmomode", "unified", "Unified Gizmo")
    menu.addRadioStripItem("gizmomode", "divided", "Divided Gizmo")
    menu.addRadioStrip("gizmotool", "Divided Tool", "move")
    menu.addRadioStripItem("gizmotool", "select", "Select (Q)")
    menu.addRadioStripItem("gizmotool", "move", "Move (W)")
    menu.addRadioStripItem("gizmotool", "rotate", "Rotate (E)")
    menu.addSeparator()
    menu.addRadioStrip("gizmoaxis", "Gizmo Axis", "world")
    menu.addRadioStripItem("gizmoaxis", "local", "Local")
    menu.addRadioStripItem("gizmoaxis", "world", "World")
    menu.addRadioStripItem("gizmoaxis", "screen", "Screen")
    menu.addSeparator()
    menu.addActionItem("gizmobigger", "Gizmo Bigger (+)")
    menu.addActionItem("gizmosmaller", "Gizmo Smaller (-)")
    menu.addActionItem("gizmoreset", "Gizmo Scale Reset (=)")
    menu.addSeparator()
    menu.addRadioStrip("pinchmode", "Pinch", "advanced")
    menu.addRadioStripItem("pinchmode", "quick", "Quick Pinch")
    menu.addRadioStripItem("pinchmode", "advanced", "Advanced Pinch")
    menu.addToggleItem("pinchsym", "Symmetric Pinch (Ctrl+Q)", False)
    menu.addToggleItem("simulate", "Simulate (Space)", False)
    menu.addSeparator()
    menu.addActionItem("properties", "Properties...")
    same = hou.ViewerStateMenu(NAME + "_same", "Select All with Same Property")
    for item, _, label in SAME:
        same.addActionItem(item, label)
    menu.addMenu(same)
    disp = hou.ViewerStateMenu(NAME + "_display", "Display")
    for item, label in DISPLAY:
        disp.addToggleItem(item, label, item not in ("showpoints", "showstats"))
    disp.addRadioStrip("surface3d", "3D Surface", "solid")
    for v in SURFACES:
        disp.addRadioStripItem("surface3d", v, v.title())
    menu.addMenu(disp)
    for item, label in AVATAR:                              # the avatar's menu (a right click on the avatar)
        if item in ("avatarshow", "avatarcollide"):
            menu.addToggleItem(item, label, True)
        else:
            menu.addActionItem(item, label)
    template.bindMenu(menu)
    return template
