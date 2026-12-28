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
Garment Sim's parameters (Pinch, Gizmo, Display).
3D Segment Sewing (N, or the menu): click near an edge of the garment, then near the edge to sew it to; the edges
are found through the cloth's pattern positions, so the seam is Garment Sew's like one made in 2D (it shows in both
windows; the notch end is the end of the edge nearer the click).  Esc forgets the first edge.
3D Edit Line (the menu): click near an internal line or baseline on the garment to pick it (Shift: more); right mouse
button > Trace as an Internal Shape / Internal Lines, Convert to Internal Shape / to Hole make the same edits as the
pattern tool's (garment_internal)."""
import time

import numpy as np
import hou
import garment_gizmo as gz
import garment_link, garment_shape
import garment_pattern as gp
import garment_internal as gi

NAME = garment_shape.STATE
MENU = NAME + "_menu"
ICON = garment_shape.ICON
EDGE_PICK = 0.02                                       # m in pattern space: how near an edge a 3D Segment Sewing click has to be
LINE3D = (("line3dtraceshape", "Trace as an Internal Shape", "shape"), ("line3dtracelines", "Trace as Internal Lines/Shapes", "lines"),
          ("line3dtoshape", "Convert to Internal Shape", False), ("line3dtohole", "Convert to Hole", True))
LINES = (("free3d", (0.85, 0.85, 0.85), 4.0), ("pick3d", (0.2, 1.0, 1.0), 4.0), ("selected", (1.0, 0.95, 0.2), 2.0), ("moving", (0.2, 1.0, 1.0), 1.5), ("g0", gz.COLORS["0"], 3.0), ("g1", gz.COLORS["1"], 3.0),
         ("g2", gz.COLORS["2"], 3.0), ("gp", gz.COLORS["p"], 3.0), ("gactive", gz.COLORS["active"], 5.0))
KEYS = {"q": "select", "w": "move", "e": "rotate"}
DISPLAY = (("showgarment", "Show Garment"), ("showavatar", "Show Avatar"), ("showpoints", "Show Arrangement Points"),
           ("showsewing", "Show Sewing Lines"), ("showstats", "Show Statistics"))
SURFACES = ("solid", "wireframe", "translucent")
AVATAR = (("avatarshow", "Show Avatar"), ("avatarcollide", "Avatar Collision"), ("avatarground", "Move Avatar to Ground"),
          ("avatarcenter", "Move Avatar to Center"), ("avatarreset", "Reset Avatar Transform"))
SAME = (("samefabric", "fabric", "Same Fabric"), ("samepdist", "pdist", "Same Particle Distance"), ("samecthick", "cthick", "Same Collision Thickness"))
CLOTH_ITEMS = ("gizmobigger", "gizmosmaller", "gizmoreset", "pinchsym", "simulate", "properties", "sew3d", "editline3d") + tuple(k for k, _, _ in SAME) + tuple(k for k, _ in DISPLAY)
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
        self.mode3d, self.first3d, self.lines3d = None, None, []   # "sew" (3D Segment Sewing) / "line" (3D Edit Line), first edge, picked lines
        self.m3d = None                                    # M:N 3D Segment Sewing being made (Shift): {"sides": [[stretches], [..]], "side"}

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
        if self.mode3d is not None:
            return self._mode3d_event(ev, ev.reason())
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

    # ---- 3D Segment Sewing and 3D Edit Line: picks on the garment, made in pattern space
    def set_mode3d(self, mode):
        self.mode3d = mode if mode != self.mode3d else None
        self.first3d, self.lines3d, self.m3d = None, [], None
        self._say({"sew": "3D Segment Sewing", "line": "3D Edit Line", None: "Select/Move"}[self.mode3d],
                  {"sew": "the sewable edges are drawn bold: click near one, then near the edge to sew it to (Shift: several, M:N; "
                          "letting Shift go or Enter ends a side; Esc: forget them)",
                   "line": "click near an internal line or baseline (Shift: more), then right mouse button: Trace / Convert",
                   None: "Select/Move"}[self.mode3d])
        self._update()

    def _edge_at(self, origin, direction):
        """(Garment Sew input prim, fraction along it, distance) of the edge of the hit panel nearest the hit, in
        pattern space, or None."""
        sew = garment_shape.sew_of(self.node)
        hit = garment_shape.pattern_at(self.node, origin, direction)
        if sew is None or hit is None or not sew.inputs():
            return None
        panel, q, _ = hit
        geo = sew.inputs()[0].geometry()
        best = None
        for prim in geo.globPrims("@panel=%s" % panel) if panel else ():
            if geo.findPrimAttrib("baseline") is not None and prim.attribValue("baseline"):
                continue
            t, d = gp.fraction_of(prim, q)
            if best is None or d < best[2]:
                best = (prim, t, d)
        return best

    def _mode3d_event(self, ev, reason):
        R_ = hou.uiEventReason
        if reason not in (R_.Start, R_.Picked):
            return reason != R_.Located
        now = time.monotonic()
        if now - self.acted < 0.3:
            return True
        self.acted = now
        origin, direction = ev.ray()
        if self.mode3d == "sew":
            return self.click_sew3d(origin, direction, self._shift(ev))
        return self.click_line3d(origin, direction, self._shift(ev))

    def click_sew3d(self, origin, direction, shift=False):
        """A click of 3D Segment Sewing: the first edge, then the second (sewn at once).  With Shift (MD's M:N): the
        edges go on the side being picked, a click without Shift (or Shift let go, Enter) ends it; the second side
        ended sews them, one edge to N cut into N equal parts.  -> the seam number made (M:N: the list), True for a
        pick, None when nothing was picked."""
        e = self._edge_at(origin, direction)
        sew = garment_shape.sew_of(self.node)
        if e is None or e[2] > EDGE_PICK:
            self._say("No edge there", "click on the cloth near the edge to sew")
            return None
        prim, t, _ = e
        if gp.sewn_stretches(sew).get(prim.number()):
            self._say("Already sewn", "%s edge %d is sewn already" % (prim.attribValue("panel"), prim.attribValue("edge")))
            return None
        piece = (prim.number(), 0 if t < 0.5 else 1)
        if shift or self.m3d is not None:
            m = self.m3d
            if m is None:
                m = self.m3d = {"sides": [[], []], "side": 0}
                if self.first3d is not None:               # a first edge picked without Shift: it is side 1
                    m["sides"][0].append(self._stretch(self.first3d))
                    m["side"], self.first3d = 1, None
            if any(st_[0] == piece[0] for side in m["sides"] for st_ in side):
                self._say("Picked already", "that edge is on a side already")
                return None
            m["sides"][m["side"]].append(self._stretch(piece))
            if not shift:
                return self.close3d()
            self._say("%d on side %d" % (len(m["sides"][m["side"]]), m["side"] + 1),
                      "Shift+click adds more edges to side %d; let Shift go (or Enter) to end it" % (m["side"] + 1))
            self._update()
            return True
        if self.first3d is None or self.first3d[0] == piece[0]:
            self.first3d = piece
            self._say("Now the other edge", "%s edge %d: click near the edge to sew it to" % (prim.attribValue("panel"), prim.attribValue("edge")))
            self._update()
            return True
        geo = sew.inputs()[0].geometry()
        a, b = self.first3d, piece
        pieces = [(geo.prim(a[0]), 0.0 if a[1] == 0 else 1.0, 1.0 if a[1] == 0 else 0.0, geo.prim(b[0]), 0.0 if b[1] == 0 else 1.0, 1.0 if b[1] == 0 else 0.0)]
        try:
            with hou.undos.group("Garment Sew: 3D Segment Sewing"):
                made = gp.add_pieces(sew, geo, pieces)
                pat = garment_shape.pattern_of(self.node)
                if pat is not None:
                    gp.mirror_seams(sew, gp.load(pat)[0])
        except ValueError as err:
            self.first3d = None
            self._say("Not sewn", str(err))
            return None
        self.first3d = None
        self._say("Sewn", "seam %d: %s edge %d <-> %s edge %d (also in the pattern window).  Space: simulate" % (
            made[0], geo.prim(a[0]).attribValue("panel"), geo.prim(a[0]).attribValue("edge"), prim.attribValue("panel"), prim.attribValue("edge")))
        self._update()
        return made[0]

    @staticmethod
    def _stretch(piece):
        """(prim number, from t, to t) of a whole edge picked near its end 0 or 1 (the notch end)."""
        return (piece[0], 0.0, 1.0) if piece[1] == 0 else (piece[0], 1.0, 0.0)

    def close3d(self):
        """M:N 3D Segment Sewing: the side being picked is ended; the second sews (one undo step).  -> the seams made,
        True when the first side ended, None when there was nothing to end."""
        m = self.m3d
        if m is None or not m["sides"][m["side"]]:
            return None
        if m["side"] == 0:
            m["side"] = 1
            self._say("Now the other side", "click (Shift: several) the edges to sew side 1's %d to" % len(m["sides"][0]))
            self._update()
            return True
        A, B = m["sides"]
        self.m3d = None
        sew = garment_shape.sew_of(self.node)
        geo = sew.inputs()[0].geometry()
        try:
            with hou.undos.group("Garment Sew: M:N 3D Segment Sewing"):
                made = gp.sew_chains(sew, geo, A, B, ([1] * len(A), [1] * len(B)))
                pat = garment_shape.pattern_of(self.node)
                if pat is not None:
                    gp.mirror_seams(sew, gp.load(pat)[0])
        except ValueError as err:
            self._say("Not sewn", str(err))
            self._update()
            return None
        self._say("Sewn: %d seams" % len(made), "%d edges to %d: seams %s (also in the pattern window).  Space: simulate" % (
            len(A), len(B), ", ".join(str(k) for k in made)))
        self._update()
        return made

    def _free3d(self):
        """3D Segment Sewing: every edge that can be sewn (no seam on it, not a baseline), on the garment."""
        sew = garment_shape.sew_of(self.node)
        if sew is None or not sew.inputs():
            return []
        geo = sew.inputs()[0].geometry()
        taken, base = gp.sewn_stretches(sew), geo.findPrimAttrib("baseline") is not None
        polys = []
        for prim in geo.prims():
            if taken.get(prim.number()) or (base and prim.attribValue("baseline")):
                continue
            line = garment_shape.pattern_to_3d(self.node, prim.attribValue("panel"), [gp.at_fraction(prim, k / 8.0) for k in range(9)])
            if line is not None and len(line):
                polys.append(line)
        return polys

    def click_line3d(self, origin, direction, shift=False):
        """A click of 3D Edit Line: the internal line or baseline of the hit panel nearest the hit (in pattern space).
        -> its shape id or None."""
        hit = garment_shape.pattern_at(self.node, origin, direction)
        pat = garment_shape.pattern_of(self.node)
        if hit is None or pat is None:
            self._say("Nothing there", "click on the cloth near an internal line")
            return None
        panels, _ = gp.load(pat)
        panel = next((p for p in panels if p["name"] == hit[0]), None)
        best = None
        for s in (panel or {}).get("internals") or ():
            line = gi.shape_samples(s)
            for a, b in zip(line, line[1:]):
                d = gp._seg_near(hit[1], a, b)[0]
                if best is None or d < best[0]:
                    best = (d, s["sid"])
        if best is None or best[0] > EDGE_PICK:
            self._say("No line there", "click on the cloth near an internal line or baseline")
            return None
        sid = best[1]
        self.lines3d = (self.lines3d + [sid] if sid not in self.lines3d else [x for x in self.lines3d if x != sid]) if shift else [sid]
        self._say("%d lines picked" % len(self.lines3d), "right mouse button: Trace as an Internal Shape / Lines, Convert to Internal Shape / Hole")
        self._update()
        return sid

    def edit_line3d(self, item):
        """Trace / Convert of the lines picked in 3D, as the pattern tool does it.  -> what was made or converted."""
        pat = garment_shape.pattern_of(self.node)
        what = dict((k, v) for k, _, v in LINE3D)[item]
        if pat is None or not self.lines3d:
            self._say("No line picked", "3D Edit Line: click near an internal line first")
            return None
        try:
            out = gi.trace_node(pat, self.lines3d, what) if isinstance(what, str) else gi.convert_node(pat, self.lines3d, what)
        except ValueError as e:
            self._say("Not done", str(e))
            return None
        self._say(dict((k, l) for k, l, _ in LINE3D)[item], "%s: done in the pattern (%s)" % (dict((k, l) for k, l, _ in LINE3D)[item], pat.path()))
        self.lines3d = []
        self._update()
        return out

    def _picked3d(self):
        """Lines on the garment: the first edge of 3D Segment Sewing, the lines picked by 3D Edit Line."""
        polys = []
        sew = garment_shape.sew_of(self.node) if self.first3d is not None or self.m3d is not None else None
        if sew is not None and sew.inputs():
            picked = [self.first3d[0]] if self.first3d is not None else [st_[0] for side in self.m3d["sides"] for st_ in side]
            for n in picked:
                prim = sew.inputs()[0].geometry().prim(n)
                pts = [gp.at_fraction(prim, k / 16.0) for k in range(17)]
                polys.append(garment_shape.pattern_to_3d(self.node, prim.attribValue("panel"), pts))
        pat = garment_shape.pattern_of(self.node) if self.lines3d else None
        if pat is not None:
            panels, _ = gp.load(pat)
            for sid in self.lines3d:
                panel, s = gp.ishape(panels, sid)
                if s is not None:
                    polys.append(garment_shape.pattern_to_3d(self.node, panel["name"], gi.shape_samples(s)))
        return polys

    # ---- simulation off: select panels, move and turn them with the gizmo
    @staticmethod
    def _shift(ev):
        dev = ev.device()
        try:
            return bool(dev.isShiftKey())
        except AttributeError:                             # a made-up event of a test
            return bool(getattr(dev, "shift", False))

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
        shown["pick3d"] = _lines(self._picked3d()) if self.mode3d is not None else hou.Geometry()
        shown["free3d"] = _lines(self._free3d()) if self.mode3d == "sew" else hou.Geometry()   # MD: the sewable edges bold
        for k, geo in shown.items():
            self.draw[k].setGeometry(geo)
        self.scene_viewer.curViewport().draw()

    # ---- keys and menu
    def onKeyTransitEvent(self, kwargs):
        """M:N 3D Segment Sewing: letting Shift go ends the side picked with it."""
        dev = kwargs["ui_event"].device()
        if self.m3d is None or "shift" not in dev.keyString().lower() or not dev.isKeyUp():
            return False
        self.close3d()
        return True

    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if self.node is None:
            return False
        if key == "n":
            self.set_mode3d("sew")
        elif key in ("enter", "return") and self.m3d is not None:
            self.close3d()
        elif key in ("esc", "escape") and self.mode3d is not None and (self.first3d is not None or self.lines3d or self.m3d is not None):
            self.first3d, self.lines3d, self.m3d = None, [], None
            self._say("Cancelled")
            self._update()
        elif key in KEYS:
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
        put("sew3d", "value", self.mode3d == "sew")
        put("editline3d", "value", self.mode3d == "line")
        for item, _, _ in LINE3D:
            put(item, "enable", bool(self.lines3d))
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
        elif item in ("sew3d", "editline3d"):
            self.set_mode3d("sew" if item == "sew3d" else "line")
        elif item in dict((k, l) for k, l, _ in LINE3D):
            self.edit_line3d(item)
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
    menu.addToggleItem("sew3d", "3D Segment Sewing (N)", False)
    menu.addToggleItem("editline3d", "3D Edit Line", False)
    for item, label, _ in LINE3D:
        menu.addActionItem(item, label)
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
