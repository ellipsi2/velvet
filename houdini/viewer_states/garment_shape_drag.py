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
pattern tool's (garment_internal).
3D garment editing (right mouse button > Edit 3D; garment_place, garment_fabric), on the selected panels or the one
under the pointer: Ctrl+C / Ctrl+V / Ctrl+R copy, paste (Garment Sim's Paste Offset away) and paste symmetrically (in
the avatar's plane of symmetry), the copies numbered and arranged where their 3D shape goes; Ctrl+H Strengthen /
Unstrengthen; the arrow keys move the selected panels (Left / Right X, Up / Down Y, Ctrl+Up / Down Z, Shift ten
times Arrow Key Step), in the running simulation too; Flip Normal; Bond (the whole panel, or the closed internal shape
picked with 3D Edit Line); Symmetrical 3D State (the symmetric partner takes the panel's 3D shape mirrored); Smart
Arrangement and Superimpose Over / Under / Side (the panel placed at its seam to the panel it is sewn to: carrying on
its surface, or laid on it Superimpose Offset outside / inside); Apply Fabric / Apply New Fabric.  Modes: Seam Taping
(click an edge or internal line: a tape of Garment Sim's Taping settings), Press (click a sewn edge: its seam Turned and
pressed flat), Fold Arrangement (click an internal line, then press and drag up / down: its smaller side turns about
the line, the symmetric partner's too, and the line's Fold Angle becomes the fold; the menu's Fold Arrangement turns it
by Fold Arrangement Angle; Fold Properties... sets Fold Angle, Strength and Rendering).
Buttons, buttonholes and topstitches (Edit 3D: modes Button, Buttonhole, Fasten Button, Move Button, Segment Topstitch;
Reset 3D Position, Delete / Activate / Flip of the picked one; Display: Show Button / Buttonhole / Topstitch):
python3.13libs/garment_trim_state.py.
OBJ trims and garment measures (Edit 3D: Glue / Tack OBJ Trim, Select / Transform OBJ Trim with its gizmo incl. scale,
Copy / Paste / Paste Symmetrically / Delete / Status / Reset / Properties... / Styles...; Garment Measure: Straight,
Surface Length, Circumference, Edit / Delete; Display: Show OBJ Trim, Show Garment Measures):
python3.13libs/garment_objtrim_state.py.
Zippers (Edit 3D: mode Zipper: Select / Slider; Delete / Status / Flip Tape Sewing Direction / Flip Normal / Duplicate
Symmetrically / Reset Placement / Unzip/Zip... / Show / Hide of each part / Properties... / Styles...; Display: Show
Zipper): python3.13libs/garment_zipper_state.py."""
import time

import numpy as np
import hou
import garment_gizmo as gz
import garment_link, garment_shape
import garment_pattern as gp
import garment_internal as gi
import garment_place as gpl
import garment_fabric as gf
import garment_trim_state as gts
import garment_objtrim_state as gos
import garment_zipper_state as gzs
import garment_pin_state as gps
import garment_craft_state as gcrs
import garment_decor_state as gds
import garment_layer

NAME = garment_shape.STATE
MENU = NAME + "_menu"
ICON = garment_shape.ICON
EDGE_PICK = 0.02                                       # m in pattern space: how near an edge a 3D Segment Sewing click has to be
LINE3D = (("line3dtraceshape", "Trace as an Internal Shape", "shape"), ("line3dtracelines", "Trace as Internal Lines/Shapes", "lines"),
          ("line3dtoshape", "Convert to Internal Shape", False), ("line3dtohole", "Convert to Hole", True))
LINES = (("free3d", (0.85, 0.85, 0.85), 4.0), ("pick3d", (0.2, 1.0, 1.0), 4.0), ("selected", (1.0, 0.95, 0.2), 2.0), ("moving", (0.2, 1.0, 1.0), 1.5), ("g0", gz.COLORS["0"], 3.0), ("g1", gz.COLORS["1"], 3.0),
         ("g2", gz.COLORS["2"], 3.0), ("gp", gz.COLORS["p"], 3.0), ("gactive", gz.COLORS["active"], 5.0)) + gos.OBJ_LINES + gzs.ZIP_LINES + gps.PIN_LINES + gcrs.CRAFT_LINES + gds.DECOR_LINES
KEYS = {"q": "select", "w": "move", "e": "rotate"}
DISPLAY = (("showgarment", "Show Garment"), ("showavatar", "Show Avatar"), ("showpoints", "Show Arrangement Points"),
           ("showsewing", "Show Sewing Lines"), ("showstats", "Show Statistics")) + gts.SHOW3D + gos.SHOW3D + gzs.SHOW3D + gds.SHOW3D
SURFACES = ("solid", "wireframe", "translucent")
AVATAR = (("avatarshow", "Show Avatar"), ("avatarcollide", "Avatar Collision"), ("avatarground", "Move Avatar to Ground"),
          ("avatarcenter", "Move Avatar to Center"), ("avatarreset", "Reset Avatar Transform"), ("avatarthick", "Avatar Collision Thickness..."))
SAME = (("samefabric", "fabric", "Same Fabric"), ("samepdist", "pdist", "Same Particle Distance"), ("samecthick", "cthick", "Same Collision Thickness"))
EDIT3D = (("copy3d", "Copy (Ctrl+C)"), ("paste3d", "Paste (Ctrl+V)"), ("pastesym3d", "Paste Symmetrically (Ctrl+R)"),
          ("strengthen3d", "Strengthen / Unstrengthen (Ctrl+H)"), ("flipnormal3d", "Flip Normal"), ("bond3d", "Bond"),
          ("bondshape3d", "Bond Picked Internal Shape"), ("symstate3d", "Symmetrical 3D State"), ("smart3d", "Smart Arrangement"),
          ("superover", "Superimpose Over"), ("superunder", "Superimpose Under"), ("superside", "Superimpose Side"),
          ("foldarrange3d", "Fold Arrangement (Picked Line)"), ("foldprops3d", "Fold Properties..."),
          ("applyfabric3d", "Apply Fabric..."), ("applynewfabric3d", "Apply New Fabric"), ("sewnall3d", "Select All Sewn Patterns (Ctrl+Alt+A)"),
          ("reverseh3d", "Reverse Arrangement Horizontally"), ("reversev3d", "Reverse Arrangement Vertically"),
          ("addpoint3d", "Add Point to Pattern on Start/End (Seam Under Pointer)")) + gts.ACTIONS3D + gos.ACTIONS3D + gzs.ACTIONS3D + gcrs.ACTIONS3D + gds.ACTIONS3D
MODES3D = (("tape3d", "tape", "Seam Taping"), ("press3d", "press", "Press"), ("fold3d", "fold", "Fold Arrangement (Drag)")) + gts.MODES3D + gos.MODES3D + gzs.MODES3D + gcrs.MODES3D + gds.MODES3D
SUPER = {"superover": "over", "superunder": "under", "superside": "side"}
FOLD_DRAG = 0.5                                        # degrees of Fold Arrangement per pixel dragged up
TAPE_DRAG = 0.05                                       # Seam Taping: a drag over less of the edge than this tapes all of it
CLOTH_ITEMS = ("gizmobigger", "gizmosmaller", "gizmoreset", "pinchsym", "simulate", "properties", "sew3d", "editline3d") + tuple(k for k, _, _ in SAME) + tuple(k for k, _ in DISPLAY) \
    + tuple(k for k, _ in EDIT3D) + tuple(k for k, _, _ in MODES3D) + tuple(k for k, _ in garment_layer.MENU3D) + gps.ITEMS
# the 3D sewing tools (MD: 3D Segment / Free / 1:N / M:N Sewing): menu item, kind, label
SEWKINDS = (("sew3d", "segment", "3D Segment Sewing (N)"), ("sew3dfree", "free", "3D Free Sewing"), ("sew3d1n", "1n", "3D 1:N Segment Sewing"),
            ("sew3d1nfree", "1nfree", "3D 1:N Free Sewing"), ("sew3dmn", "mn", "3D M:N Segment Sewing"), ("sew3dmnfree", "mnfree", "3D M:N Free Sewing"))
CLOTH_ITEMS = CLOTH_ITEMS + tuple(k for k, _, _ in SEWKINDS[1:])
HUD = {"title": "Garment Statistics", "icon": ICON, "rows": [{"id": k, "label": label} for k, label in garment_shape.STAT_ROWS]}
BIGGER, SMALLER, RESET = ("+", "shift+=", "shift++", "plus", "numpad+", "kp+"), ("-", "minus", "numpad-", "kp-"), ("=", "equal")


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([tuple(float(c) for c in q) for q in pts]):
            poly.addVertex(p)
    return g


class State(gts.Trim3D, gos.ObjTrim3D, gzs.Zipper3D, gps.Pin3D, gcrs.Craft3D, gds.Decor3D):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self._trim3d_init()
        self._objtrim3d_init()
        self._zipper3d_init()
        self.node, self.idx, self.drag_end, self.acted = None, None, 0.0, 0.0
        self.selected, self.gdrag, self.hot, self.view, self.cache = [], None, None, np.array([0.0, 0.0, -1.0]), None
        self.draw = {}
        for key, color, width in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(tuple(color) + (1.0,)), "line_width": width})
            self.draw[key] = d
        for key, color, radius in gps.PIN_POINTS + gcrs.CRAFT_POINTS + gds.DECOR_POINTS:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(tuple(color) + (1.0,)), "radius": radius})
            self.draw[key] = d
        d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, state_name + "_pinch", hou.Geometry())
        d.setParams({"color1": hou.Vector4(1.0, 0.55, 0.1, 1.0), "radius": 4.0})
        self.draw["pinch"] = d
        d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, state_name + "_sewing", hou.Geometry())
        d.setParams({"color1": hou.Vector4(1.0, 0.35, 0.25, 1.0), "line_width": 1.5})
        self.draw["sewing"] = d                            # Show Sewing Lines: a line between the sewn points
        d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, state_name + "_sewingoff", hou.Geometry())
        d.setParams({"color1": hou.Vector4(tuple(garment_layer.INACTIVE_SEAM) + (1.0,)), "line_width": 1.5})
        self.draw["sewingoff"] = d                         # ... of the inactive seams (Deactivate Sewing Lines): white
        self.ray, self.hud_at, self.hud_on, self.on_avatar = None, 0.0, False, False
        self.mode3d, self.first3d, self.lines3d = None, None, []
        self.tdrag = None                                  # Seam Taping: the edge pressed on (_edge3d) while dragging
        self.fdrag = None                                  # Fold Arrangement being dragged: {"sid", "y0", "angle", "pivot"}   # "sew" (3D Segment Sewing) / "line" (3D Edit Line), first edge, picked lines
        self.m3d = None                                    # 1:N / M:N 3D sewing being made: {"sides": [[groups of stretches], [..]], "side", "start"}
        self.sewkind = "segment"                           # SEWKINDS
        self._pin3d_init()                                 # Select Mesh, pins, tacks, wind, fit probe (garment_pin_state)
        self._craft3d_init()                               # Steam, Sculpt, Brush Pinching, Lacing, Roll Up (garment_craft_state)
        self._decor3d_init()                               # Piping / Binding on the garment, 3D Pen, Styleline Editing (garment_decor_state)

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
        mode, hou.session._garment_shape_mode = getattr(hou.session, "_garment_shape_mode", None), None
        if mode in gps.PIN_MODES:                          # entered from a button of Garment Sim's Garment Fit / Pins and Tacks / Wind
            self.mode3d = None
            self.set_mode3d(mode)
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
            self.draw["sewingoff"].setGeometry(_lines(garment_shape.sewing_lines(self.node, inactive=True)))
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
            tri, p = garment_shape.visible_hit(self.node.geometry(), origin, direction)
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
        self.fdrag = self.tdrag = None
        self.trim3d_first = self.trim3d_drag = None
        self.meas_hits, self.obj_tack, self.obj_drag = [], None, None
        if self.mode3d in gos.OBJ_MODES:                   # OBJ trims and garment measures (garment_objtrim_state)
            say = gos.SAYS3D[self.mode3d]
            self._say(next(label for _, m, label in gos.MODES3D if m == self.mode3d), say % self.obj_style if "%s" in say else say)
            self._update()
            return
        if self.mode3d in gts.TRIM3D_MODES:                # buttons, buttonholes, topstitches on the garment (garment_trim_state)
            self._say(next(label for _, m, label in gts.MODES3D if m == self.mode3d), gts.SAYS3D[self.mode3d])
            self._update()
            return
        if self.mode3d in gps.PIN_MODES:                   # Select Mesh, pins, tacks, wind, fit probe (garment_pin_state)
            self.pin_mode_said()
            self._update()
            return
        if self.mode3d in gcrs.CRAFT_MODES:                # Steam, Sculpt, Brush Pinching, Lacing, Roll Up (garment_craft_state)
            self.craft_mode_said()
            self._update()
            return
        if self.mode3d in gds.DECOR_MODES:                 # Piping / Binding, 3D Pen, Styleline Editing (garment_decor_state)
            self.decor_mode_said()
            self._update()
            return
        if self.mode3d in gzs.ZIP_MODES:                   # zippers (garment_zipper_state)
            self.zip_drag = None
            self._say("Zipper", "click a zipper, then drag its slider along it (unzip / zip; live while simulated); the Slider Gizmo turns the slider and puller")
            self._update()
            return
        self._say({"sew": "3D Segment Sewing", "line": "3D Edit Line", "tape": "Seam Taping", "press": "Press", "fold": "Fold Arrangement",
                   None: "Select/Move"}[self.mode3d],
                  {"sew": "the sewable edges are drawn bold: click near one, then near the edge to sew it to (Shift: several, M:N; "
                          "letting Shift go or Enter ends a side; Esc: forget them)",
                   "line": "click near an internal line or baseline (Shift: more), then right mouse button: Trace / Convert",
                   "tape": "click near an edge or an internal line: it is taped (Garment Sim's Taping settings)",
                   "press": "click near a sewn edge: its seam is Turned and pressed flat",
                   "fold": "click near an internal line, then press and drag up / down: its side folds about the line",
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
        if self.mode3d in gts.TRIM3D_MODES:
            return self._trim3d_event(ev, reason)
        if self.mode3d in gos.OBJ_MODES:
            return self._obj3d_event(ev, reason)
        if self.mode3d in gzs.ZIP_MODES:
            return self._zip3d_event(ev, reason)
        if self.mode3d in gps.PIN_MODES:
            return self._pin3d_event(ev, reason)
        if self.mode3d in gcrs.CRAFT_MODES:
            return self._craft3d_event(ev, reason)
        if self.mode3d in gds.DECOR_MODES:
            return self._decor3d_event(ev, reason)
        if self.mode3d == "fold" and self.fdrag is not None and reason in (R_.Active, R_.Changed):
            self.fold_drag(self._mouse(ev, self.fdrag["pivot"])[1] - self.fdrag["y0"], commit=reason == R_.Changed)
            return True
        if self.mode3d == "tape" and reason in (R_.Start, R_.Active, R_.Changed, R_.Picked):
            # Seam Taping: a click tapes the whole edge or line, a drag along it the stretch dragged over
            origin, direction = ev.ray()
            if reason == R_.Start:
                self.tdrag = self._edge3d(origin, direction)
                return True
            if reason == R_.Active:
                return True
            start, self.tdrag = self.tdrag, None
            return self.click_tape3d(origin, direction, start if reason == R_.Changed else None)
        if reason not in (R_.Start, R_.Picked):
            return reason != R_.Located
        now = time.monotonic()
        if now - self.acted < 0.3:
            return True
        self.acted = now
        origin, direction = ev.ray()
        if self.mode3d == "sew":
            if self.sewkind != "segment":
                return self.click_sew3d_kind(origin, direction, self._shift(ev))
            return self.click_sew3d(origin, direction, self._shift(ev))
        if self.mode3d == "press":
            return self.click_press3d(origin, direction)
        if self.mode3d == "fold":
            if reason == R_.Start and self.lines3d:         # press with a line picked: drag the fold
                line = self._line3d(self.lines3d[0])
                if line is not None and len(line):
                    pivot = np.asarray(line, dtype=float).mean(axis=0)
                    self.fdrag = {"sid": self.lines3d[0], "y0": self._mouse(ev, pivot)[1], "angle": 0.0, "pivot": pivot}
                    return True
            return self.click_line3d(origin, direction, False, open_only=True)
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
                m = self.m3d = {"sides": [[], []], "side": 0, "start": None}
                if self.first3d is not None:               # a first edge picked without Shift: it is side 1
                    m["sides"][0].append([self._stretch(self.first3d)])
                    m["side"], self.first3d = 1, None
            if any(st_[0] == piece[0] for side in m["sides"] for g in side for st_ in g):
                self._say("Picked already", "that edge is on a side already")
                return None
            m["sides"][m["side"]].append([self._stretch(piece)])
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
        if self.node.parm("smartarrange") is not None and self._parm("smartarrange"):   # Smart Arrangement: the panel sewn second goes to the seam
            self._run("Smart Arrangement", gpl.place_at_seam, self.node, prim.attribValue("panel"), "side")
        self._update()
        return made[0]

    @staticmethod
    def _stretch(piece):
        """(prim number, from t, to t) of a whole edge picked near its end 0 or 1 (the notch end)."""
        return (piece[0], 0.0, 1.0) if piece[1] == 0 else (piece[0], 1.0, 0.0)

    def set_sewkind(self, kind):
        """One of the 3D sewing tools (SEWKINDS); 3D Sewing mode on."""
        self.sewkind = kind
        if self.mode3d != "sew":
            self.set_mode3d("sew")
        self.first3d, self.m3d = None, None
        label = next(l for _, k, l in SEWKINDS if k == kind)
        self._say(label.replace(" (N)", ""), {
            "segment": "click near an edge, then near the edge to sew it to (Shift: several, one to N cut equally)",
            "free": "click where the stretch starts on the cloth near an outline, then where it ends; then the other stretch",
            "1n": "Shift+click the edges of side 1, let Shift go; then Shift+click side 2's: side 1 cut equally into them",
            "1nfree": "click start and end of each stretch (Shift on the end: more on that side); side 1 is cut in proportion to side 2's lengths",
            "mn": "Shift+click M edges, let Shift go, then N edges: both cut in proportion, one M:N group",
            "mnfree": "click start / end of M stretches (Shift on the end: more), then the N stretches: one M:N group"}[kind])
        self._update()

    def click_sew3d_kind(self, origin, direction, shift=False):
        """A click of 3D Free / 1:N / M:N Sewing (sewkind): an edge (segment kinds) or the start, then the end of a
        stretch along the outline (free kinds) goes on the side being picked; without Shift the side ends, the
        second side ended sews (close3d).  -> the seams made, True for a pick, None when nothing was picked."""
        e = self._edge_at(origin, direction)
        if e is None or e[2] > EDGE_PICK:
            self._say("No edge there", "click on the cloth near an outline")
            return None
        prim, t, _ = e
        sew = garment_shape.sew_of(self.node)
        geo = sew.inputs()[0].geometry()
        m = self.m3d
        if m is None:
            m = self.m3d = {"sides": [[], []], "side": 0, "start": None}
        if self.sewkind in ("free", "1nfree", "mnfree"):
            if m["start"] is None:
                m["start"] = (prim.number(), t)
                self._say("Start set", "side %d: click where the stretch ends (along the same outline)" % (m["side"] + 1))
                self._update()
                return True
            group = gp.walk(geo, m["start"], (prim.number(), t))
            m["start"] = None
            if not group:
                self._say("Not a stretch", "the end has to be on the outline of the start, away from it")
                return None
        else:
            group = [self._stretch((prim.number(), 0 if t < 0.5 else 1))]
        taken = gp.sewn_stretches(sew)
        mine = [st for side in m["sides"] for g in side for st in g]
        for g0, a, b in group:
            r = (min(a, b), max(a, b))
            if any(gp.overlaps(r, q[:2]) for q in taken.get(g0, ())) or any(x == g0 and gp.overlaps(r, (min(y, z), max(y, z))) for x, y, z in mine):
                self._say("Sewn there", "that stretch is sewn (or picked) already")
                return None
        m["sides"][m["side"]].append(group)
        if shift and self.sewkind != "free":
            self._say("%d on side %d" % (len(m["sides"][m["side"]]), m["side"] + 1), "Shift+click more; a pick without Shift (or Enter) ends side %d" % (m["side"] + 1))
            self._update()
            return True
        return self.close3d()

    def close3d(self):
        """1:N / M:N 3D sewing: the side being picked is ended; the second sews (one undo step).  -> the seams made,
        True when the first side ended, None when there was nothing to end."""
        m = self.m3d
        if m is None or not m["sides"][m["side"]]:
            return None
        if m["side"] == 0:
            m["side"] = 1
            self._say("Now the other side", "click (Shift: several) the edges to sew side 1's %d to" % len(m["sides"][0]))
            self._update()
            return True
        GA, GB = m["sides"]
        A, B = [st for g in GA for st in g], [st for g in GB for st in g]
        self.m3d = None
        sew = garment_shape.sew_of(self.node)
        geo = sew.inputs()[0].geometry()
        kind = self.sewkind
        label = next(l for _, k, l in SEWKINDS if k == kind).replace(" (N)", "")
        try:
            with hou.undos.group("Garment Sew: %s" % label):
                if kind in ("mn", "mnfree"):
                    import garment_pleats
                    made = garment_pleats.sew_mn(sew, geo, A, B)
                elif kind in ("segment", "1n"):
                    made = gp.sew_chains(sew, geo, A, B, ([len(g) for g in GA], [len(g) for g in GB]))
                else:
                    made = gp.sew_chains(sew, geo, A, B, None)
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

    def click_line3d(self, origin, direction, shift=False, open_only=False):
        """A click of 3D Edit Line (and Fold Arrangement: open lines only): the internal line or baseline of the hit
        panel nearest the hit (in pattern space).  -> its shape id or None."""
        hit = garment_shape.pattern_at(self.node, origin, direction)
        pat = garment_shape.pattern_of(self.node)
        if hit is None or pat is None:
            self._say("Nothing there", "click on the cloth near an internal line")
            return None
        panels, _ = gp.load(pat)
        panel = next((p for p in panels if p["name"] == hit[0]), None)
        best = None
        for s in (panel or {}).get("internals") or ():
            if open_only and (s.get("closed") or s.get("baseline")):
                continue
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
        if self.mode3d == "fold":
            self._say("Line picked", "press and drag up / down to fold at the line (right mouse button: Fold Arrangement, Fold Properties...)")
        else:
            self._say("%d lines picked" % len(self.lines3d), "right mouse button: Trace as an Internal Shape / Lines, Convert to Internal Shape / Hole, Bond Picked Internal Shape")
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

    # ---- 3D garment editing (garment_place, garment_fabric)
    def _line3d(self, sid):
        pat = garment_shape.pattern_of(self.node)
        if pat is None:
            return None
        panel, s = gp.ishape(gp.load(pat)[0], sid)
        return None if s is None else garment_shape.pattern_to_3d(self.node, panel["name"], gi.shape_samples(s))

    def _run(self, short, fn, *args, **kwargs):
        """fn(*args) with its ValueError ("short|detail") said; -> its result or None."""
        try:
            return fn(*args, **kwargs)
        except ValueError as e:
            a, _, b = str(e).partition("|")
            self._say(a if b else "Not done: " + short, b or a)
            return None

    def _edge3d(self, origin, direction):
        """(panel, edge id, internal shape id or None, fraction) of the edge or internal line near the click, or None."""
        e = self._edge_at(origin, direction)
        if e is None or e[2] > EDGE_PICK:
            return None
        prim, t, _ = e
        geo = prim.geometry()
        sid = prim.attribValue("shape") if geo.findPrimAttrib("internal") is not None and prim.attribValue("internal") else None
        return prim.attribValue("panel"), prim.attribValue("edgeid"), sid, t

    def click_tape3d(self, origin, direction, start=None):
        """Seam Taping: the edge (or internal line) near the click taped with Garment Sim's Taping settings; start: the
        _edge3d of the press of a drag, which tapes the stretch from there to here when both are on the same edge or
        line (TAPE_DRAG of it or more; else the whole).  -> the tape id or None."""
        e = self._edge3d(origin, direction)
        pat = garment_shape.pattern_of(self.node)
        if e is None and start is not None:
            e = start
        if e is None or pat is None:
            self._say("No edge there", "click on the cloth near an edge or internal line")
            return None
        panel, eid, sid, t = e
        rng = (0.0, 1.0)
        if start is not None and tuple(start[:3]) == (panel, eid, sid) and abs(t - start[3]) >= TAPE_DRAG:
            rng = (min(t, start[3]), max(t, start[3]))
        tid = self._run("Seam Taping", gf.add_tape, pat, panel, edge=None if sid is not None else eid, sid=sid, rng=rng,
                        stretch=self._parm("tapestretch"), bending=self._parm("tapebending"), width=self._parm("tapewidth"), ext=self._parm("tapeext"))
        if tid is not None:
            self._say("Taped", "%s %s: tape %d (stretch %s, bending %s)" % (panel, "internal line %d" % sid if sid is not None else "edge %d" % eid,
                                                                         tid, self._parm("tapestretch"), self._parm("tapebending")))
        self._update()
        return tid

    def click_press3d(self, origin, direction):
        """Press: the seam on the sewn edge near the click Turned and pressed flat.  -> the seam number or None."""
        e = self._edge3d(origin, direction)
        sew = garment_shape.sew_of(self.node)
        i = gpl.seam_at_edge(sew, e[1], e[3]) if e is not None and sew is not None else None
        if i is None:
            self._say("No seam there", "click on the cloth near a sewn edge")
            return None
        on = not sew.evalParm("pressed%d" % i)
        gpl.press(sew, i, on)
        self._say("Pressed" if on else "Press taken back", "seam %d %s" % (i, "Turned and pressed flat" if on else "Turned, not pressed"))
        self._update()
        return i

    def fold_drag(self, dy, commit=False):
        """Fold Arrangement dragged dy pixels up: the side of the picked line turns FOLD_DRAG degrees a pixel (shown
        while dragging); on release it is made (garment_place.fold_arrangement).  -> {line: fold angle} on release."""
        f = self.fdrag
        f["angle"] = float(dy) * FOLD_DRAG
        if not commit:
            self._say("Fold %.0f deg" % f["angle"], "release to fold the line's side by %.0f degrees" % f["angle"])
            self._update()
            return None
        self.fdrag = None
        if abs(f["angle"]) < 0.5:
            self._update()
            return None
        return self.fold3d(f["sid"], f["angle"])

    def fold3d(self, sid=None, degrees=None):
        """Fold Arrangement of the picked line (or `sid`) by `degrees` (Fold Arrangement Angle)."""
        sid = sid if sid is not None else (self.lines3d[0] if self.lines3d else None)
        if sid is None:
            self._say("No line picked", "Fold Arrangement: click near an internal line first (Fold Arrangement mode or 3D Edit Line)")
            return None
        degrees = self._parm("foldangle3d") if degrees is None else degrees
        out = self._run("Fold Arrangement", gpl.fold_arrangement, self.node, sid, degrees)
        if out is not None:
            self._say("Folded %.0f deg" % degrees, "fold angle now %s" % ", ".join("line %d: %.0f deg" % kv for kv in out.items()))
        self._update()
        return out

    def fold_props(self, ui=None):
        """Fold Properties... of the picked line: Fold Angle (180 flat), Fold Strength (0 - 20), Fold Rendering."""
        ui = ui or hou.ui
        pat = garment_shape.pattern_of(self.node)
        if pat is None or not self.lines3d:
            self._say("No line picked", "click near an internal line first")
            return None
        panel, s = gp.ishape(gp.load(pat)[0], self.lines3d[0])
        f = dict({"angle": 180.0, "strength": 0.0, "rendering": "smooth"}, **(s.get("fold") or {}))
        b, vals = ui.readMultiInput("Fold of internal line %d" % s["sid"], ("Fold Angle (deg)", "Fold Strength (0-20)", "Fold Rendering (smooth/sharp)"),
                                    buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Fold Properties",
                                    initial_contents=("%g" % f["angle"], "%g" % f["strength"], f["rendering"]))
        if b != 0:
            return None
        r = vals[2].strip().lower()
        out = self._run("Fold Properties", gf.set_fold, pat, s["sid"], angle=gp.number(vals[0]), strength=gp.number(vals[1]),
                        rendering=r if r in gf.FOLD_RENDER else None)
        if out is not None:
            self._say("Fold set", "line %d: angle %g, strength %g, %s" % (s["sid"], out["angle"], out["strength"], out["rendering"]))
        return out

    def _fold_preview(self):
        try:
            pat = garment_shape.pattern_of(self.node)
            panels, _ = gp.load(pat)
            panel, s = gp.ishape(panels, self.fdrag["sid"])
            P, how = gpl.state3d(self.node)
            patch, uv, tris = gpl.mesh(self.node)
            g = gpl.fold_geometry(P, patch, uv, tris, panel["name"], gi.shape_samples(s), bool(panel.get("flipnormal")))
            X = gpl.rotate(P[g["moving"]], g["o"], g["t"], g["sign"] * np.radians(self.fdrag["angle"]))
            out = hou.Geometry()
            out.createPoints([tuple(float(c) for c in q) for q in X])
            return out
        except (ValueError, hou.Error, TypeError):
            return hou.Geometry()

    def copy3d(self):
        names = self._panels_here()
        got = self._run("Copy", gpl.copy_panels, self.node, names)
        if got:
            self._say("Copied %d" % len(got), "%s: Ctrl+V pastes, Ctrl+R pastes symmetrically" % ", ".join(got))
        return got

    def paste3d(self, symmetric=False):
        got = self._run("Paste", gpl.paste_panels, self.node, symmetric)
        if got:
            self.selected, self.cache = list(got), None
            self._say("Pasted %d" % len(got), "%s%s" % (", ".join(got), " (mirrored)" if symmetric else ""))
        self._update()
        return got

    def _pattern_here(self):
        names, pat = self._panels_here(), garment_shape.pattern_of(self.node)
        if not names or pat is None:
            self._say("Nothing selected", "click a panel first (simulation off), or open the menu over a panel")
            return None, None
        return names, pat

    def strengthen3d(self):
        names, pat = self._pattern_here()
        if names is None:
            return None
        on = self._run("Strengthen", gf.toggle_strengthen, pat, names)
        if on is not None:
            self._say("Strengthened" if on else "Unstrengthened", "%s %s" % (", ".join(names), "strengthened: stiffer against stretching and bending (orange)"
                                                                           if on else "back to its fabric"))
        return on

    def flip3d(self):
        names, pat = self._pattern_here()
        if names is None:
            return None
        out = self._run("Flip Normal", gf.flip_normal, pat, names)
        if out is not None:
            self._say("Flip Normal", ", ".join("%s %s" % (k, "flipped" if v else "back") for k, v in out.items()))
        return out

    def bond3d(self, shape=False):
        names, pat = self._pattern_here() if not shape else ([], garment_shape.pattern_of(self.node))
        preset = self._parm("bondpreset")
        if shape:
            if pat is None or not self.lines3d:
                self._say("No shape picked", "3D Edit Line: click near a closed internal shape first")
                return None
            got = [sid for sid in self.lines3d if self._run("Bond", lambda k: gf.set_shape_bond(pat, k, preset) or True, sid)]
            if got:
                self._say("Bonded", "%s inside internal shape %s" % (preset, ", ".join(str(k) for k in got)))
            return got
        if names is None:
            return None
        self._run("Bond", gf.set_bond, pat, names, preset)
        self._say("Bonded", "%s: %s on the whole panel" % (", ".join(names), preset))
        return names

    def symstate3d(self):
        names = self._panels_here()
        got = self._run("Symmetrical 3D State", gpl.symmetric_state, self.node, names) if names else None
        if got:
            self._say("Symmetrical 3D State", "%s now mirror %s" % (", ".join(got), ", ".join(names)))
        elif not names:
            self._say("Nothing selected", "click a panel first")
        self._update()
        return got

    def place3d(self, mode):
        names = self._panels_here()
        done = []
        for n in names:
            got = self._run("Arrangement", gpl.place_at_seam, self.node, n, mode)
            if got is not None:
                done.append("%s at %s" % (n, got[0]))
        if done:
            self._say({"side": "Smart Arrangement", "over": "Superimpose Over", "under": "Superimpose Under"}[mode], ", ".join(done))
        self._update()
        return done

    def apply_fabric3d(self, new=False, ui=None):
        names, pat = self._pattern_here()
        if names is None:
            return None
        if new:
            name = gf.apply_new_fabric(self.node, names)
        else:
            ui = ui or hou.ui
            fabrics = garment_shape.fabric_names(self.node)
            got = ui.selectFromList(fabrics, exclusive=True, title="Apply Fabric", message="Fabric for %s" % ", ".join(names))
            if not got:
                return None
            name = fabrics[got[0]]
            gf.apply_fabric(self.node, name, names)
        self._say("Fabric applied", "%s: %s" % (", ".join(names), name))
        return name

    def arrow3d(self, key):
        """Move with Arrow Keys: the selected panels moved by Arrow Key Step.  -> the displacement or None."""
        d = gpl.arrow_step(key, self._parm("arrowstep3d"))
        if d is None or not self.selected:
            return None
        gpl.move_by(self.node, list(self.selected), d)
        self.cache = None
        self._say("Moved", "%s moved %.1f mm (%s)" % (", ".join(self.selected), np.linalg.norm(d) * 1000, key))
        self._update()
        return d

    def _picked3d(self):
        """Lines on the garment: the first edge of 3D Segment Sewing, the lines picked by 3D Edit Line."""
        polys = []
        sew = garment_shape.sew_of(self.node) if self.first3d is not None or self.m3d is not None else None
        if sew is not None and sew.inputs():
            picked = [(self.first3d[0], 0.0, 1.0)] if self.first3d is not None else [st_ for side in self.m3d["sides"] for g in side for st_ in g]
            for n, t0, t1 in picked:
                prim = sew.inputs()[0].geometry().prim(n)
                pts = [gp.at_fraction(prim, t0 + (t1 - t0) * k / 16.0) for k in range(17)]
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
        if geo is None or geo.findPrimAttrib("panel") is None:
            return None
        alpha = geo.findPrimAttrib("Alpha") is not None             # panels of an Opacity-0 fabric (garment_material): Alpha 0, not picked
        for _ in range(16):
            p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            prim = geo.intersect(origin, direction, p, n, uvw)
            if prim < 0:
                return None
            pr = geo.prim(prim)
            if not alpha or pr.attribValue("Alpha") > 0.0:
                return pr.attribValue("panel")
            origin = p + direction.normalized() * 1e-5               # through the hidden panel to what lies behind it
        return None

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
        shown["sewingoff"] = _lines(garment_shape.sewing_lines(self.node, inactive=True)) if self._parm("showsewing") else hou.Geometry()
        shown["pick3d"] = _lines(self._picked3d()) if self.mode3d is not None else hou.Geometry()
        if self.mode3d == "fold" and not self._simulating():   # Fold Arrangement dragged: the turned side's points (the pinch's drawable)
            self.draw["pinch"].setGeometry(self._fold_preview() if self.fdrag is not None and abs(self.fdrag["angle"]) > 0.1 else hou.Geometry())
        shown["free3d"] = _lines(self._free3d()) if self.mode3d == "sew" else hou.Geometry()   # MD: the sewable edges bold
        self._obj_shown(shown)
        self._zip_shown(shown)
        self._pin_shown(shown)
        self._craft_shown(shown)
        self._decor_shown(shown)
        for k, geo in shown.items():
            self.draw[k].setGeometry(geo)
        self.scene_viewer.curViewport().draw()

    # ---- keys and menu
    def onKeyTransitEvent(self, kwargs):
        """M:N 3D Segment Sewing: letting Shift go ends the side picked with it."""
        dev = kwargs["ui_event"].device()
        if self.pin_key_transit(dev):
            return True
        if self.m3d is None or "shift" not in dev.keyString().lower() or not dev.isKeyUp():
            return False
        self.close3d()
        return True

    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if self.node is None:
            return False
        if self.mode3d in gos.OBJ_MODES and self.obj_key(key):
            return True
        if self.mode3d in gzs.ZIP_MODES and self.zip_key(key):
            return True
        if self.mode3d in gds.DECOR_MODES and self.decor_key(key):
            return True
        if self.mode3d in gcrs.CRAFT_MODES and self.craft_key(key):
            return True
        if (self.mode3d in gps.PIN_MODES or self.tack_picked is not None or self.lt_picked is not None) and self.pin_key(key):
            return True
        if key == "n":
            self.sewkind = "segment"
            self.set_mode3d("sew")
        elif key in ("ctrl+alt+a", "alt+ctrl+a"):
            self.select_sewn3d()
        elif key in ("enter", "return") and self.m3d is not None:
            self.close3d()
        elif key in ("esc", "escape") and self.mode3d is not None and (self.first3d is not None or self.lines3d or self.m3d is not None or self.fdrag is not None):
            self.first3d, self.lines3d, self.m3d, self.fdrag, self.tdrag = None, [], None, None, None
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
        elif key == "ctrl+c":
            self.copy3d()
        elif key in ("ctrl+v", "ctrl+r"):
            self.paste3d(symmetric=key == "ctrl+r")
        elif key == "ctrl+h":
            self.strengthen3d()
        elif gpl.arrow_step(key, 1.0) is not None and self.selected:
            self.arrow3d(key)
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
        for item, kind, _ in SEWKINDS:
            put(item, "value", self.mode3d == "sew" and self.sewkind == kind)
        put("editline3d", "value", self.mode3d == "line")
        for item, _, _ in LINE3D:
            put(item, "enable", bool(self.lines3d))
        for item, mode, _ in MODES3D:
            put(item, "value", self.mode3d == mode)
        self.pin_menu_states(put)
        for item in ("bondshape3d", "foldarrange3d", "foldprops3d"):
            put(item, "enable", bool(self.lines3d))
        put("paste3d", "enable", bool(getattr(hou.session, "_garment_clipboard", None)))
        put("pastesym3d", "enable", bool(getattr(hou.session, "_garment_clipboard", None)))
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
        elif item == "avatarthick":
            said = garment_layer.avatar_thickness(self.node, hou.ui)
            if said:
                self._say("Avatar Collision Thickness", said)
        elif item in dict(garment_layer.MENU3D):
            self.layer3d(item)
        elif item in gps.ITEMS:
            self.pin_menu3d(item)
        elif item in dict(AVATAR):
            try:
                self._say(dict(AVATAR)[item], garment_shape.avatar_action(self.node, item))
            except ValueError as e:
                short, _, detail = str(e).partition("|")
                self._say(short, detail)
        elif item == "properties":
            self.properties()
        elif item in dict((k, v) for k, v, _ in SEWKINDS):
            kind = dict((k, v) for k, v, _ in SEWKINDS)[item]
            if self.mode3d == "sew" and self.sewkind == kind:
                self.set_mode3d("sew")                      # off again
            else:
                self.set_sewkind(kind)
        elif item == "editline3d":
            self.set_mode3d("line")
        elif item in dict((k, l) for k, l, _ in LINE3D):
            self.edit_line3d(item)
        elif item in [k for k, _, _ in SAME]:
            self.select_same(dict((k, key) for k, key, _ in SAME)[item])
        elif item in dict((k, m) for k, m, _ in MODES3D):
            self.set_mode3d(dict((k, m) for k, m, _ in MODES3D)[item])
        elif item in dict(EDIT3D):
            self.edit3d(item)
        self._update()

    def edit3d(self, item, ui=None):
        """An item of the Edit 3D menu.  -> what it did."""
        if item in SUPER:
            return self.place3d(SUPER[item])
        if item in dict(gts.ACTIONS3D):
            return self.trim_action3d(item)
        if item in dict(gos.ACTIONS3D):
            return self.obj_action3d(item, ui)
        if item in dict(gzs.ACTIONS3D):
            return self.zip_action3d(item, ui)
        if item in dict(gcrs.ACTIONS3D):
            return self.craft_action3d(item, ui)
        if item in dict(gds.ACTIONS3D):
            return self.decor_action3d(item, ui)
        return {"copy3d": self.copy3d, "paste3d": self.paste3d, "pastesym3d": lambda: self.paste3d(True), "strengthen3d": self.strengthen3d,
                "flipnormal3d": self.flip3d, "bond3d": self.bond3d, "bondshape3d": lambda: self.bond3d(shape=True), "symstate3d": self.symstate3d,
                "smart3d": lambda: self.place3d("side"), "foldarrange3d": self.fold3d, "foldprops3d": lambda: self.fold_props(ui),
                "applyfabric3d": lambda: self.apply_fabric3d(ui=ui), "applynewfabric3d": lambda: self.apply_fabric3d(new=True),
                "sewnall3d": self.select_sewn3d, "reverseh3d": lambda: self.reverse3d("h"), "reversev3d": lambda: self.reverse3d("v"),
                "addpoint3d": self.add_point3d}[item]()

    def select_sewn3d(self):
        """MD: Select All Sewn Patterns (Ctrl+Alt+A): the selected panels (or the one under the pointer) and every
        panel sewn to them through any chain of seams."""
        names = self._panels_here()
        sew = garment_shape.sew_of(self.node)
        if not names or sew is None:
            self._say("Nothing selected", "click a panel first (simulation off), or point at one")
            return []
        self.selected = gp.sewn_panels(sew, names)
        self.cache = None
        self._say("%d selected" % len(self.selected), "the panels sewn to %s: %s" % (", ".join(names), ", ".join(self.selected)))
        self._update()
        return self.selected

    def reverse3d(self, axis):
        """MD: Reverse Arrangement Horizontally / Vertically of the selected panels (or the one under the pointer) on
        arrangement points: laid the other way round along the surface, curvature kept (Garment Arrange)."""
        names = self._panels_here()
        arr = garment_shape.arrange_of(self.node)
        if not names or arr is None:
            self._say("Nothing to reverse", "select panels arranged on arrangement points (a Garment Arrange feeds this node)")
            return {}
        import garment_arrange
        done = garment_arrange.reverse(arr, names, axis)
        if not done:
            self._say("Not on arrangement points", "Reverse Arrangement works on panels placed on arrangement points")
            return {}
        self.cache = None
        self._say("Reversed %s" % ("horizontally" if axis == "h" else "vertically"), ", ".join("%s %s" % (k, "reversed" if v else "back") for k, v in done.items()))
        return done

    def add_point3d(self):
        """Add Point to Pattern on Start/End of the seam on the edge under the pointer (MD: Edit Sewing's menu)."""
        if self.ray is None:
            return []
        e = self._edge_at(*self.ray)
        sew, pat = garment_shape.sew_of(self.node), garment_shape.pattern_of(self.node)
        if e is None or e[2] > EDGE_PICK or sew is None or pat is None:
            self._say("No seam there", "point at a sewn edge on the cloth")
            return []
        on = [q for q in gp.sewn_stretches(sew).get(e[0].number(), ()) if q[0] - 1e-6 <= e[1] <= q[1] + 1e-6]
        if not on:
            self._say("No seam there", "that edge is not sewn where you point")
            return []
        try:
            made = gp.add_points_at_seam(pat, sew, int(on[0][2]) + 1)
        except ValueError as err:
            self._say("Not added", str(err))
            return []
        self._say("%d points added" % len(made), "the outline got points where seam %d starts / ends" % (int(on[0][2]) + 1))
        return made

    def layer3d(self, item, ui=None):
        """An item of the Layer & State menu (garment_layer.menu3d: Layer, Layer Clone, Freeze, Deactivate, Solidify,
        Shrinkage, Deactivate / Activate Sewing Lines) on the selected panels (or the one under the pointer).
        -> (short, detail) said, or None."""
        names = self._panels_here()
        try:
            out = garment_layer.menu3d(self.node, names, item, ui=ui or hou.ui)
        except ValueError as e:
            a, _, b = str(e).partition("|")
            self._say(a if b else "Not done", b or a)
            return None
        if out is not None:
            self._say(*out)
            if item.startswith("layerclone"):
                self.cache = None
        return out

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
    sewm = hou.ViewerStateMenu(NAME + "_sew3d", "3D Sewing")
    for item, _, label in SEWKINDS:
        sewm.addToggleItem(item, label, False)
    menu.addMenu(sewm)
    menu.addToggleItem("editline3d", "3D Edit Line", False)
    for item, label, _ in LINE3D:
        menu.addActionItem(item, label)
    edit = hou.ViewerStateMenu(NAME + "_edit3d", "Edit 3D")
    for item, label in EDIT3D:
        edit.addActionItem(item, label)
    edit.addSeparator()
    for item, _, label in MODES3D:
        edit.addToggleItem(item, label, False)
    menu.addMenu(edit)
    layer = hou.ViewerStateMenu(NAME + "_layer", "Layer & State")
    for item, label in garment_layer.MENU3D:
        layer.addActionItem(item, label)
    menu.addMenu(layer)
    pins = hou.ViewerStateMenu(NAME + "_pins", "Pins & Tacks")
    for item, _, label in gps.MODES3D:
        pins.addToggleItem(item, label, False)
    pins.addSeparator()
    for item, _, label in gps.TOOLS:
        pins.addToggleItem(item, "Select Mesh: " + label, item == "selbox3d")
    pins.addSeparator()
    for item, label in gps.ACTIONS3D:
        pins.addActionItem(item, label)
    menu.addMenu(pins)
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
