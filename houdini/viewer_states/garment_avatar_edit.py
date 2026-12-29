"""Viewer state of the Garment Avatar asset (a file state, registered from HOUDINI_PATH/viewer_states).

Marvelous Designer's bounding volume editing in the avatar view:
  - The bounding volumes (thin blue rings and lines) and arrangement points (blue dots) of the node's output 2 show.
  - Moving over a volume lights it (cyan) and shows its name; click it to select it (yellow, and the node's Volume).
  - Delete (or Backspace): Delete Bounding Volume, the selected volume and every arrangement point on it, one undo step
    (garment_arrange.delete_volume).  Esc: nothing selected.
  - Right mouse button: Delete Bounding Volume, Sync Symmetric Points (Left to Right).
Marvelous Designer's Avatar Measure (garment_measure.py; the tapes are the node's third output):
  - Basic / Surface Circumference: click three points on the skin (Shift: the plane horizontal, vertical or at 45
    degrees); the plane through them is drawn purple while it is made.
  - Basic / Surface / Straight Tape: click points along the skin; a double click (or Enter) ends it, Shift turns the
    next span horizontal, vertical or 45 degrees.  Height: click a point (its height above the floor).
  - A click on a tape selects it (yellow); Delete deletes it; the menu's Edit Measurement... sets its name, type and
    show (its lengths shown), Change Tape Type switches Basic <-> Surface, Show / Hide it or all of them (Show Tape
    Measures), Duplicate Tape Symmetrically mirrors it to the other side.  The pattern tool's Match Length to Avatar
    Tape... gives a segment a tape's length.
3D lines (garment_pen.py; the node's seventh output draws them; right mouse button > 3D Lines):
  - 3D Pen (Avatar): click points on the skin (Ctrl: a curve point); the first point again closes the line, a double
    click or Enter ends it open, Esc drops it.  Symmetric Drawing: its mirror image too; Draw in Space (P): straight /
    curved in space instead of on the skin.
  - 3D Pencil (Avatar): press and drag over the skin: a freehand line (ending near its start: closed).
  - Eraser: press and drag: the lines under the stroke are rubbed out.
  - Edit 3D Line: click a line to select it (Shift: more, Ctrl+A: all), press on a control point and drag it over the
    skin, Ctrl+click on a line: a point there (Alt: a curve point), Del: the pressed point or the selected lines,
    Alt+drag: the selected lines move with the pointer (the gizmo), the menu: Move, Straight, Show / Hide.
  - Flatten: click the regions the lines close (lit); Enter: each a pattern panel, Shift+Enter: one panel of them
    (Garment Avatar's Flatten To; their shared lines sewn), Flattening as Straight Line: a picked line comes out
    straight."""
import time
import hou
import numpy as np
import garment_arrange as ga
import garment_measure as gm

NAME = "garment_avatar_edit"
DOT = 7.0                                          # pixels: an arrangement point's dot at Arrangement Point Size 1
MENU = NAME + "_menu"
ICON = "SOP_planarpatchfromcurves"
PICK = 10.0                                        # pixels: how near the pointer has to be to a volume's lines
LINES = (("volumes", (0.3, 0.6, 1.0), 1.0), ("hover", (0.2, 1.0, 1.0), 2.0), ("selected", (1.0, 0.95, 0.2), 3.0))
KEYS = {"del": "delete", "delete": "delete", "backspace": "delete"}
ITEMS = (("delete", "Delete Bounding Volume (Del)"), None, ("syncsym", "Sync Symmetric Points (Left to Right)"))
TAPE_MODES = (("tapebasiccirc", ("circ", "basic"), "Basic Circumference"), ("tapesurfacecirc", ("circ", "surface"), "Surface Circumference"),
              ("tapebasicline", ("line", "basic"), "Basic Tape"), ("tapesurfaceline", ("line", "surface"), "Surface Tape"),
              ("tapestraightline", ("line", "straight"), "Straight Tape"), ("tapeheight", ("height", "straight"), "Height"))
TAPE_ITEMS = (("tapeedit", "Edit Measurement..."), ("tapetype", "Change Tape Type (Basic / Surface)"), ("tapeshow", "Show / Hide Selected Tape"),
              ("tapeshowall", "Show All Tapes"), ("tapehideall", "Hide All Tapes"), ("tapemirror", "Duplicate Tape Symmetrically"),
              ("tapedelete", "Delete Tape (Del)"))
TAPE_LINES = (("tapes", (1.0, 0.6, 0.2), 2.0), ("tapesel", (1.0, 0.95, 0.2), 3.0), ("tapetemp", (0.75, 0.35, 1.0), 2.0),
              ("penlines", (1.0, 0.85, 0.2), 2.0), ("pensel", (0.2, 1.0, 1.0), 3.0), ("pentemp", (1.0, 0.4, 0.8), 2.0), ("regions", (0.3, 1.0, 0.4), 3.0))
PEN_MODES = (("pen3davatar", "pen", "3D Pen (Avatar)"), ("pencil3davatar", "pencil", "3D Pencil (Avatar)"), ("eraser3davatar", "eraser", "Eraser"),
             ("editline3davatar", "edit", "Edit 3D Line"), ("flatten3davatar", "flatten", "Flatten (Click Regions)"))
PEN_TOGGLES = (("pensym", "Symmetric Drawing"), ("penspace", "Draw in Space (off: on the Surface)"))
PEN_ITEMS = (("penfinish", "Finish Line (Enter)"), ("flattengo", "Flatten Picked Regions (Enter)"), ("flattenmerge", "Flatten Picked Regions as One (Shift+Enter)"),
             ("linestraight", "Flattening as Straight Line (Picked Lines)"), ("lineshow", "Show / Hide Picked Lines"), ("lineshowall", "Show All Lines"),
             ("linehideall", "Hide All Lines"), ("lineselall", "Select All Lines (Ctrl+A)"), ("linemove", "Move Picked Lines..."),
             ("lineprops", "Line Properties..."), ("linedel", "Delete Picked Lines (Del)"))
ERASE = 0.006                                      # m: the eraser's radius
DOUBLE = 0.35                                      # s: two clicks this close make a double click (ends a tape)


def _segment_distance(m, a, b):
    """Distances (array) from screen point m to the segments a -> b (arrays (n, 2))."""
    ab = b - a
    t = np.clip(((m - a) * ab).sum(axis=1) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0.0, 1.0)
    return np.linalg.norm(a + t[:, None] * ab - m, axis=1)


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.selected, self.hover = None, None, None
        self.draw = {}
        for key, color, width in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "line_width": width})
            self.draw[key] = d
        self.dots = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, state_name + "_points", hou.Geometry())
        self.dots.setParams({"color1": hou.Vector4((0.3, 0.6, 1.0, 1.0)), "radius": DOT, "style": hou.drawableGeometryPointStyle.SmoothCircle})
        self.label = hou.TextDrawable(scene_viewer, state_name + "_label")
        for key, color, width in TAPE_LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "line_width": width})
            self.draw[key] = d
        self.tmode, self.tpts, self.tape_sel, self.last_pick = None, [], None, (0.0, None)
        self.pmode, self.ppts, self.pkinds, self.pstroke, self.psel, self.pdrag, self.regions_on = None, [], [], [], set(), None, []
        self.pen_sym, self.pen_space, self.last_point = False, False, None

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage(ICON, short, 4.0)
        self.scene_viewer.setPromptMessage("Bounding volumes: " + (detail or short))

    # ---- lifecycle
    def onEnter(self, kwargs):
        node = kwargs.get("node")
        self.node = node if node is not None and node.type().name() == "garment_avatar" else None
        if self.node is None:
            self._say("No Garment Avatar node", "select a Garment Avatar node")
            return
        self.selected = self.node.evalParm("selvolume") or None
        self.hover = None
        for d in list(self.draw.values()) + [self.dots]:
            d.show(True)
        self.label.show(True)
        self._refresh()
        self._say("Click a bounding volume", "click a volume to select it, Delete: Delete Bounding Volume (and its arrangement points), "
                                             "right mouse button: menu, Esc: deselect")

    def onExit(self, kwargs):
        for d in list(self.draw.values()) + [self.dots]:
            d.show(False)
        self.label.show(False)

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        for d in list(self.draw.values()) + [self.dots]:
            d.draw(handle)
        if self.hover is not None:
            name, screen = self.hover
            self.label.draw(handle, {"text": "<font size=4><b>%s</b></font>" % name, "color1": hou.Color((0.2, 1.0, 1.0)),
                                     "translate": hou.Vector3(screen[0] + 14, screen[1] + 10, 0)})

    # ---- the guide
    def _guide(self):
        return self.node.geometry(1) if self.node is not None else None

    def _lines(self, guide, name=None):
        """The volume lines of the guide (all, or those of volume `name`) as a new hou.Geometry."""
        g = hou.Geometry()
        if guide is None:
            return g
        g.merge(guide)
        g.deletePrims([p for p in g.prims() if p.type() != hou.primType.Polygon or (name is not None and p.attribValue("volume") != name)])
        return g

    def _refresh(self):
        guide = self._guide()
        self.dots.setParams({"radius": DOT * ga.point_size(self.node)})   # Arrangement Point Size
        names = {v["name"] for v in ga.volumes_of(self.node)} if self.node is not None else set()
        if self.selected not in names:
            self.selected = None
        self.draw["volumes"].setGeometry(self._lines(guide))
        self.draw["selected"].setGeometry(self._lines(guide, self.selected) if self.selected else hou.Geometry())
        self.draw["hover"].setGeometry(self._lines(guide, self.hover[0]) if self.hover else hou.Geometry())
        dots = hou.Geometry()
        if guide is not None and guide.findPointAttrib("name"):
            dots.createPoints([pt.position() for pt in guide.points() if pt.attribValue("name")])
        self.dots.setGeometry(dots)
        tapes = self._tape_geo()
        self.draw["tapes"].setGeometry(tapes)
        self.draw["tapesel"].setGeometry(self._tape_geo(self.tape_sel) if self.tape_sel is not None else hou.Geometry())
        self.draw["tapetemp"].setGeometry(self._temp_geo())
        self._pen_refresh()
        self.scene_viewer.curViewport().draw()

    # ---- picking
    def _screen(self, ui_event):
        dev = ui_event.device()
        try:
            return dev.mouseX(), dev.mouseY()
        except AttributeError:                            # a made-up event of a test: the pointer where its ray starts
            return tuple(self.scene_viewer.curViewport().mapToScreen(hou.Vector3(ui_event.ray()[0])))[:2]

    def volume_at(self, ui_event):
        """(name, screen position) of the volume whose drawn lines pass nearest the pointer within PICK pixels, or None."""
        guide = self._guide()
        if guide is None or not guide.findPrimAttrib("volume"):
            return None
        vp, m = self.scene_viewer.curViewport(), np.array(self._screen(ui_event), dtype=float)
        best = None
        for prim in guide.prims():
            name = prim.attribValue("volume")
            if prim.type() != hou.primType.Polygon or not name:
                continue
            s = np.array([tuple(vp.mapToScreen(v.point().position()))[:2] for v in prim.vertices()], dtype=float)
            if len(s) < 2:
                continue
            d = _segment_distance(m, s[:-1], s[1:])
            k = int(d.argmin())
            if d[k] < PICK and (best is None or d[k] < best[0]):
                best = (float(d[k]), name, tuple(s[k]))
        return None if best is None else best[1:]

    def onMouseEvent(self, kwargs):
        ui_event = kwargs["ui_event"]
        reason = ui_event.reason()
        if self.node is None:
            return False
        if self.pmode is not None:
            return self._pen_event(ui_event, reason)
        if self.tmode is not None:
            return self._tape_event(ui_event, reason)
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            tid = self.tape_at(ui_event)
            if tid is not None:
                self.tape_sel = tid
                t = next(t for t in gm.load_tapes(self.node)["tapes"] if t["id"] == tid)
                self._say("Selected " + t["name"], "%s: Delete deletes it, the menu edits it (name, type, show) or changes its type" % t["name"])
                self._refresh()
                return True
            self.tape_sel = None
        if reason == hou.uiEventReason.Located:
            hover = self.volume_at(ui_event)
            if (hover and hover[0]) != (self.hover and self.hover[0]):
                self.hover = hover
                self._refresh()
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        hit = self.volume_at(ui_event)
        self.selected = hit[0] if hit else None
        self.node.parm("selvolume").set(self.selected or "")
        if self.selected:
            n = sum(1 for p in ga.points_of(self.node) if p["volume"] == self.selected)
            self._say("Selected " + self.selected, "%s (%d arrangement points): Delete deletes it and its points" % (self.selected, n))
        else:
            self._say("Nothing selected", "click a bounding volume")
        self._refresh()
        return True

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if self.pmode is not None and self.pen_key(key):
            return True
        if key in ("enter", "return") and self.tmode is not None and self.tmode[0] == "line":
            self.finish_tape()
        elif key in ("esc", "escape") and self.tmode is not None and self.tpts:
            self.tpts = []
            self._say("Cancelled", "the tape being made was dropped")
            self._refresh()
        elif key in KEYS and self.tape_sel is not None:
            self._act("tapedelete")
        elif key in KEYS:
            self._act(KEYS[key])
        elif key in ("esc", "escape") and self.selected:
            self.selected = None
            self.node.parm("selvolume").set("")
            self._say("Nothing selected", "click a bounding volume")
            self._refresh()
        else:
            return False
        return True

    def onMenuAction(self, kwargs):
        self._act(kwargs["menu_item"])

    def onMenuPreOpen(self, kwargs):
        states = kwargs.get("menu_item_states") or {}
        for item, mode, _ in TAPE_MODES:
            try:
                states[item]["value"] = self.tmode == mode
            except (KeyError, TypeError):
                pass
        for item, mode, _ in PEN_MODES:
            try:
                states[item]["value"] = self.pmode == mode
            except (KeyError, TypeError):
                pass
        for item, on in (("pensym", self.pen_sym), ("penspace", self.pen_space)):
            try:
                states[item]["value"] = on
            except (KeyError, TypeError):
                pass

    def _act(self, item):
        if self.node is None:
            return
        if item in dict((k, m) for k, m, _ in TAPE_MODES):
            self.set_tape_mode(dict((k, m) for k, m, _ in TAPE_MODES)[item])
            return
        if item in dict(TAPE_ITEMS):
            self.tape_action(item)
            self._refresh()
            return
        if item in dict((k, m) for k, m, _ in PEN_MODES):
            self.set_pen_mode(dict((k, m) for k, m, _ in PEN_MODES)[item])
            return
        if item == "pensym":
            self.pen_sym = not self.pen_sym
            self._say("Symmetric Drawing %s" % ("on" if self.pen_sym else "off"))
            return
        if item == "penspace":
            self.pen_space = not self.pen_space
            self._say("Draw %s" % ("in space" if self.pen_space else "on the surface"))
            return
        if item in dict(PEN_ITEMS):
            self.pen_action(item)
            self._refresh()
            return
        if item == "delete":
            if not self.selected:
                self._say("Select a volume first", "click a bounding volume, then Delete")
                return
            name = self.selected
            gone = ga.delete_volume(self.node, name)           # one undo step, the node's Volume cleared in it
            self.selected, self.hover = None, None
            self._say("Deleted " + name, "deleted %s and its arrangement points: %s" % (name, ", ".join(gone) or "none"))
        elif item == "syncsym":
            done = ga.sync_symmetric_points(self.node, "L")
            self._say("Synced %d points" % len(done), ", ".join("%s -> %s" % d for d in done) or "no left point has a right volume")
        self._refresh()


    # ---- tape measures (MD: Avatar Measure)
    def _skin_hit(self, ui_event):
        """The skin point under the pointer, or None."""
        inner = self.node.node("tape_skin")
        geo = inner.geometry() if inner is not None else self.node.geometry(0)
        origin, direction = ui_event.ray()
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        prim = geo.intersect(origin, direction, p, n, uvw)
        return np.array(p, dtype=float) if prim >= 0 else None

    def _skin_ray(self, q, direction):
        """The skin point seen along `direction` through q (the nearest hit to q along the line), or None."""
        inner = self.node.node("tape_skin")
        geo = inner.geometry() if inner is not None else self.node.geometry(0)
        d = np.asarray(direction, dtype=float) / max(np.linalg.norm(direction), 1e-12)
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        prim = geo.intersect(hou.Vector3(*(q - d * 0.5)), hou.Vector3(*d), p, n, uvw)
        return np.array(p, dtype=float) if prim >= 0 else None

    def _shift(self, ui_event):
        try:
            return bool(ui_event.device().isShiftKey())
        except AttributeError:
            return bool(getattr(ui_event.device(), "shift", False))

    def set_tape_mode(self, mode):
        """Start making a tape of (kind, type), or stop (the same again, or None)."""
        self.tmode = None if mode == self.tmode else mode
        self.tpts = []
        if self.tmode is None:
            self._say("Tape off", "click a bounding volume or a tape")
        else:
            label = next(l for _, m, l in TAPE_MODES if m == self.tmode)
            self._say(label, {"circ": "click three points round the body; Shift+click: a level one there, Shift on the second click: horizontal / vertical / 45 degrees",
                              "line": "click points along the body, double click or Enter to end (Shift: horizontal / vertical / 45 degrees)",
                              "height": "click a point: its height above the floor"}[self.tmode[0]])
        self._refresh()

    def _tape_event(self, ui_event, reason):
        if reason != hou.uiEventReason.Picked:          # a click (a double click is two, DOUBLE apart)
            return reason != hou.uiEventReason.Located
        p = self._skin_hit(ui_event)
        if p is None:
            self._say("No skin there", "click on the avatar's skin")
            return True
        return self.tape_click(p, self._shift(ui_event), direction=np.array(ui_event.ray()[1], dtype=float))

    def tape_click(self, p, shift=False, now=None, direction=None):
        """A click of a tape mode at skin point p (world); direction: the view's ray there (Shift: the snapped point is
        the skin under the guide seen along it).  -> the tape made, or True."""
        now = time.monotonic() if now is None else now
        kind, type_ = self.tmode
        last_t, last_p = self.last_pick
        self.last_pick = (now, p)
        if kind == "line" and last_p is not None and now - last_t < DOUBLE and len(self.tpts) >= 2 and np.linalg.norm(p - last_p) < 0.01:
            return self.finish_tape()                   # a double click ends the tape
        if shift and self.tpts and kind == "line":
            q = gm.snap_direction(self.tpts[-1], p)
            hit = self._skin_ray(q, direction) if direction is not None else None
            p = hit if hit is not None else gm.closest(gm.skin_mesh(self.node), [q])[0][0]
        self.tpts.append(np.asarray(p, dtype=float))
        if kind == "circ" and shift and len(self.tpts) <= 2:
            return self._make(self.tpts, snap="horizontal" if len(self.tpts) == 1 else "auto")   # Shift: a level / snapped plane
        need = {"circ": 3, "height": 1}.get(kind)
        if need is not None and len(self.tpts) >= need:
            return self._make(self.tpts)
        self._say("%d points" % len(self.tpts), "go on clicking" + (", double click or Enter to end" if kind == "line" else ""))
        self._refresh()
        return True

    def finish_tape(self):
        if self.tmode is None or len(self.tpts) < 2:
            self._say("Two points at least", "click at least two points, then double click or Enter")
            return None
        return self._make(self.tpts)

    def _make(self, pts, snap=None):
        kind, type_ = self.tmode
        try:
            t = gm.add_tape(self.node, kind, type_, pts, snap=snap)
        except ValueError as e:
            self._say("Not made", str(e))
            self.tpts = []
            return None
        self.tpts = []
        self.tape_sel = t["id"]
        L = gm.tape_lengths(self.node).get(t["name"], 0.0)
        self._say("%s %.1f mm" % (t["name"], L * 1000), "%s (%s %s): %.1f mm" % (t["name"], type_, gm.KIND_NAMES[kind], L * 1000))
        self._refresh()
        return t

    def _tape_geo(self, tid=None):
        g = hou.Geometry()
        out = self.node.geometry(2) if self.node is not None else None
        if out is None:
            return g
        g.merge(out)
        if tid is not None and g.findPrimAttrib("tapeid") is not None:
            g.deletePrims([p for p in g.prims() if p.attribValue("tapeid") != tid])
        return g

    def _temp_geo(self):
        g = hou.Geometry()
        if self.tmode is None or not self.tpts:
            return g
        pts = [tuple(float(c) for c in q) for q in self.tpts]
        if self.tmode[0] == "circ" and len(pts) >= 2:   # MD: the purple line of the plane being made
            pts = pts + pts[:1]
        if len(pts) >= 2:
            poly = g.createPolygon(is_closed=False)
            for q in g.createPoints(pts):
                poly.addVertex(q)
        else:
            g.createPoints(pts)
        return g

    def tape_at(self, ui_event):
        """The id of the tape whose line passes within PICK pixels of the pointer, or None."""
        out = self.node.geometry(2)
        if out is None or out.findPrimAttrib("tapeid") is None:
            return None
        vp, m = self.scene_viewer.curViewport(), np.array(self._screen(ui_event), dtype=float)
        best = None
        for prim in out.prims():
            s = np.array([tuple(vp.mapToScreen(v.point().position()))[:2] for v in prim.vertices()], dtype=float)
            if len(s) < 2:
                continue
            d = _segment_distance(m, s[:-1], s[1:])
            if d.min() < PICK and (best is None or d.min() < best[0]):
                best = (float(d.min()), prim.attribValue("tapeid"))
        return None if best is None else best[1]

    def tape_action(self, item, ui=None):
        """The menu's tape items on the selected tape.  -> what was done."""
        ui = ui or hou.ui
        if item == "tapeshowall":
            return gm.show_all(self.node, True)
        if item == "tapehideall":
            return gm.show_all(self.node, False)
        if self.tape_sel is None:
            self._say("Select a tape first", "click a tape measure")
            return None
        t = next((t for t in gm.load_tapes(self.node)["tapes"] if t["id"] == self.tape_sel), None)
        if t is None:
            self.tape_sel = None
            return None
        if item == "tapedelete":
            gm.delete_tapes(self.node, [t["id"]])
            self.tape_sel = None
            self._say("Deleted " + t["name"])
            return t["id"]
        if item == "tapetype":
            new = gm.switch_type(self.node, t["id"])
            self._say("%s: %s" % (t["name"], new.title()))
            return new
        if item == "tapeshow":
            gm.set_tape(self.node, t["id"], show=not t.get("show", True))
            self._say("%s %s" % (t["name"], "hidden" if t.get("show", True) else "shown"))
            return not t.get("show", True)
        if item == "tapemirror":
            c = gm.mirror_tape(self.node, t["id"])
            self.tape_sel = c["id"]
            self._say("Duplicated " + c["name"])
            return c
        if item == "tapeedit":                         # MD: Avatar Editor's Measurement tab
            ev = next((e for t_, e in gm.tapes_now(self.node) if t_["id"] == t["id"]), None)
            info = ", ".join("%s %.1f mm" % (k.title(), v * 1000) for k, v in sorted(ev["lengths"].items())) if ev else ""
            button, vals = ui.readMultiInput("%s (%s): %s" % (t["name"], gm.KIND_NAMES[t["kind"]], info), ("Name", "Type (%s)" % " / ".join(gm.TYPES[t["kind"]]), "Show (on / off)"),
                                             buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Edit Measurement",
                                             initial_contents=(t["name"], t["type"], "on" if t.get("show", True) else "off"))
            if button != 0:
                return None
            try:
                out = gm.set_tape(self.node, t["id"], name=vals[0].strip() or t["name"], type=vals[1].strip().lower(),
                                  show=vals[2].strip().lower() in ("on", "1", "yes", "true"))
            except ValueError as e_:
                self._say("Not set", str(e_))
                return None
            self._say(out["name"], "%s: %s, %s" % (out["name"], out["type"], "shown" if out["show"] else "hidden"))
            return out
        return None


    # ---- 3D lines (garment_pen)
    def set_pen_mode(self, mode):
        self.pmode = None if mode == self.pmode else mode
        self.ppts, self.pkinds, self.pstroke, self.pdrag = [], [], [], None
        self.tmode = None
        if self.pmode is None:
            self._say("3D lines off")
        else:
            label = next(l for _, m, l in PEN_MODES if m == self.pmode)
            self._say(label, {"pen": "click points on the skin (Ctrl: curve point); the first point again closes it, Enter or a double click ends it",
                              "pencil": "press and drag over the skin: a freehand line",
                              "eraser": "press and drag over the lines to rub them out",
                              "edit": "click a line (Shift: more, Ctrl+A: all); drag a control point; Ctrl+click a line: a point (Alt: curve); Alt+drag: move the picked lines",
                              "flatten": "click the regions closed by the lines, then Enter (Shift+Enter: one panel)"}[self.pmode])
        self._refresh()

    def _alt(self, ui_event):
        try:
            return bool(ui_event.device().isAltKey())
        except AttributeError:
            return bool(getattr(ui_event.device(), "alt", False))

    def _ctrl(self, ui_event):
        try:
            return bool(ui_event.device().isCtrlKey())
        except AttributeError:
            return bool(getattr(ui_event.device(), "ctrl", False))

    def _pen_event(self, ui_event, reason):
        import garment_pen as gpen
        R = hou.uiEventReason
        mode = self.pmode
        if reason == R.Located:
            return False
        p = self._skin_hit(ui_event)
        if mode == "pen":
            if reason != R.Picked:
                return True
            if p is None:
                self._say("No skin there", "click on the avatar's skin")
                return True
            return self.pen_click(p, self._ctrl(ui_event))
        if mode in ("pencil", "eraser"):
            if reason == R.Start:
                self.pstroke = [p] if p is not None else []
                return True
            if reason == R.Active:
                if p is not None and (not self.pstroke or np.linalg.norm(p - self.pstroke[-1]) > 0.001):
                    self.pstroke.append(p)
                    self._refresh()
                return True
            if reason in (R.Changed, R.Picked):
                stroke, self.pstroke = self.pstroke + ([p] if p is not None else []), []
                return self.pen_stroke(stroke)
            return True
        if mode == "flatten":
            if reason not in (R.Picked, R.Start) or p is None:
                return True
            rid = gpen.region_at(self.node, p)
            if rid is None:
                self._say("No region there", "click inside a region closed by the lines")
            elif rid in self.regions_on:
                self.regions_on.remove(rid)
            else:
                self.regions_on.append(rid)
            self._say("%d regions picked" % len(self.regions_on), "Enter: Flatten, Shift+Enter: one panel")
            self._refresh()
            return True
        if mode == "edit":
            scr = np.array(self._screen(ui_event), dtype=float)
            if reason == R.Start:
                if self._alt(ui_event) and self.psel and p is not None:
                    self.pdrag = {"kind": "lines", "from": p, "screen": scr}
                    return True
                pt = self.last_point = self.point_at(ui_event)
                if pt is not None:
                    self.pdrag = {"kind": "point", "pt": pt, "screen": scr}
                return True
            if reason == R.Active:
                return True
            if reason == R.Changed and self.pdrag is not None:
                d, self.pdrag = self.pdrag, None
                if p is not None and np.linalg.norm(scr - d["screen"]) >= 3.0:
                    if d["kind"] == "point":
                        gpen.move_point(self.node, d["pt"][0], d["pt"][1], p)
                    else:
                        gpen.move_lines(self.node, sorted(self.psel), p - d["from"])
                    self._refresh()
                    return True
                reason = R.Picked                          # pressed and let go in place: a click
            if reason in (R.Picked, R.Changed):
                return self.edit_click(self.line_at(ui_event), p, self._shift(ui_event), self._ctrl(ui_event), self._alt(ui_event))
            return True
        return True

    def edit_click(self, lid, p, shift=False, ctrl=False, alt=False):
        """A click of Edit 3D Line on line lid (None: off the lines) at skin point p."""
        import garment_pen as gpen
        if lid is None:
            if not shift:
                self.psel = set()
            self._refresh()
            return True
        if ctrl and p is not None:
            k = gpen.insert_point(self.node, lid, p, alt)
            self._say("Point added", "line %d, point %s" % (lid, k))
        elif shift:
            self.psel ^= {lid}
        else:
            self.psel = {lid}
            l = next((l for l in gpen.load_lines(self.node)["lines"] if l["id"] == lid), None)
            if l is not None:
                self._say(l["name"], "%d points, %s, %s%s" % (len(l["pts"]), "closed" if l["closed"] else "open", l["mode"],
                                                             ", straight when flattened" if l.get("straight") else ""))
        self._refresh()
        return True

    def pen_click(self, p, curve=False, now=None):
        """A click of 3D Pen (Avatar) at skin point p (world).  -> the line made, or True."""
        now = time.monotonic() if now is None else now
        last_t, last_p = self.last_pick
        self.last_pick = (now, p)
        if len(self.ppts) >= 3 and np.linalg.norm(p - self.ppts[0]) < 0.008:
            return self.pen_finish(True)
        if last_p is not None and now - last_t < DOUBLE and len(self.ppts) >= 2 and np.linalg.norm(p - last_p) < 0.01:
            return self.pen_finish(False)
        self.ppts.append(np.asarray(p, dtype=float))
        self.pkinds.append(1 if curve else 0)
        self._say("%d points" % len(self.ppts), "the first point again closes it, Enter ends it")
        self._refresh()
        return True

    def pen_finish(self, closed=False):
        import garment_pen as gpen
        if len(self.ppts) < 2:
            self._say("Two points at least", "click two or more points on the skin")
            return None
        pts, kinds = self.ppts, self.pkinds
        self.ppts, self.pkinds = [], []
        try:
            l = gpen.add_line(self.node, pts, kinds, closed, "pen", "space" if self.pen_space else "surface", self.pen_sym)
        except ValueError as e:
            self._say("Not made", str(e))
            return None
        self.psel = {l["id"]}
        self._say(l["name"], "%d points%s%s" % (len(pts), ", closed" if closed else "", ", and its mirror" if self.pen_sym else ""))
        self._refresh()
        return l

    def pen_stroke(self, stroke):
        import garment_pen as gpen
        if len(stroke) < 2:
            return True
        X = np.array(stroke)
        try:
            if self.pmode == "eraser":
                n = gpen.erase(self.node, X, ERASE)
                self._say("Erased", "%d lines changed" % n)
                self._refresh()
                return n
            closed = len(X) > 8 and np.linalg.norm(X[-1] - X[0]) < 0.01
            l = gpen.pencil_line(self.node, X, closed, self.pen_sym, "space" if self.pen_space else "surface")
        except ValueError as e:
            self._say("Not made", str(e))
            return None
        self.psel = {l["id"]}
        self._say(l["name"], "%d curve points%s" % (len(l["pts"]), ", closed" if closed else ""))
        self._refresh()
        return l

    def _line_screen(self):
        """[(line id, screen points (K, 2))] of the drawn lines."""
        out = self.node.geometry(6) if self.node is not None else None
        if out is None or out.findPrimAttrib("lineid") is None:
            return []
        vp = self.scene_viewer.curViewport()
        out_l = []
        for prim in out.prims():
            s = [tuple(vp.mapToScreen(v.point().position()))[:2] for v in prim.vertices()]
            if prim.isClosed() and s:
                s.append(s[0])
            out_l.append((prim.attribValue("lineid"), np.array(s, dtype=float)))
        return out_l

    def line_at(self, ui_event):
        m = np.array(self._screen(ui_event), dtype=float)
        best = None
        for lid, s in self._line_screen():
            if len(s) < 2:
                continue
            d = _segment_distance(m, s[:-1], s[1:]).min()
            if d < PICK and (best is None or d < best[0]):
                best = (d, lid)
        return best and best[1]

    def point_at(self, ui_event):
        """(line id, index) of the control point within PICK pixels of the pointer, or None."""
        import garment_pen as gpen
        vp = self.scene_viewer.curViewport()
        m = np.array(self._screen(ui_event), dtype=float)
        off = gpen._offset(self.node)
        best = None
        for l in gpen.load_lines(self.node)["lines"]:
            if not l.get("show", True):
                continue
            for k, q in enumerate(np.asarray(l["pts"], dtype=float) + off):
                s = np.array(tuple(vp.mapToScreen(hou.Vector3(*q)))[:2], dtype=float)
                d = float(np.linalg.norm(s - m))
                if d < PICK and (best is None or d < best[0]):
                    best = (d, (l["id"], k))
        return best and best[1]

    def pen_key(self, key):
        if key in ("enter", "return"):
            if self.pmode == "pen":
                self.pen_finish(False)
            elif self.pmode == "flatten":
                self.pen_action("flattengo")
            return True
        if key in ("shift+enter", "shift+return") and self.pmode == "flatten":
            self.pen_action("flattenmerge")
            return True
        if key == "ctrl+a":
            self.pen_action("lineselall")
            return True
        if key == "p" and self.pmode in ("pen", "pencil"):          # P: Draw in Space / on the Surface
            self.pen_space = not self.pen_space
            self._say("Draw %s" % ("in space" if self.pen_space else "on the surface"))
            return True
        if key in ("del", "delete", "backspace"):
            if self.pmode == "pen" and self.ppts:
                self.ppts.pop(); self.pkinds.pop()
            elif self.pmode == "edit" and self.last_point is not None:
                import garment_pen as gpen
                gpen.delete_points(self.node, [self.last_point])
                self.last_point = None
            else:
                self.pen_action("linedel")
            self._refresh()
            return True
        if key in ("esc", "escape"):
            self.ppts, self.pkinds, self.pstroke, self.regions_on, self.pdrag = [], [], [], [], None
            self._say("Cancelled")
            self._refresh()
            return True
        return False

    def pen_action(self, item, ui=None):
        import garment_pen as gpen
        ui = ui or hou.ui
        try:
            if item == "penfinish":
                return self.pen_finish(False)
            if item in ("flattengo", "flattenmerge"):
                if not self.regions_on:
                    self._say("Pick regions", "Flatten: click the regions first")
                    return None
                pat = gpen.flat_target(self.node)
                if pat is None:
                    self._say("No Garment Pattern", "set the node's Flatten To")
                    return None
                out = gpen.flatten(self.node, self.regions_on, pat, merge=item == "flattenmerge")
                self.regions_on = []
                self._say("Flattened %d" % len(out["panels"]), "%s: %s, %d seams" % (pat.name(), ", ".join(out["panels"]), len(out["seams"])))
                return out
            if item == "lineselall":
                self.psel = {l["id"] for l in gpen.load_lines(self.node)["lines"]}
                self._say("%d lines selected" % len(self.psel))
                return self.psel
            if item == "lineshowall":
                return gpen.show_all(self.node, True)
            if item == "linehideall":
                return gpen.show_all(self.node, False)
            if not self.psel:
                self._say("Select a line", "Edit 3D Line: click a line first")
                return None
            lines = {l["id"]: l for l in gpen.load_lines(self.node)["lines"]}
            if item == "linestraight":
                for lid in self.psel:
                    gpen.set_line(self.node, lid, straight=not lines[lid].get("straight"))
                return sorted(self.psel)
            if item == "lineshow":
                for lid in self.psel:
                    gpen.set_line(self.node, lid, show=not lines[lid].get("show", True))
                return sorted(self.psel)
            if item == "linedel":
                n = gpen.delete_lines(self.node, sorted(self.psel))
                self.psel = set()
                return n
            if item == "linemove":
                b, v = ui.readMultiInput("Move Lines", ("X (mm)", "Y (mm)", "Z (mm)"), buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                         initial_contents=("0", "0", "0"))
                if b != 0:
                    return None
                return gpen.move_lines(self.node, sorted(self.psel), np.array([float(x or 0) for x in v]) / 1000.0)
            if item == "lineprops":
                lid = sorted(self.psel)[0]
                l = lines[lid]
                b, v = ui.readMultiInput("Line Properties", ("Name", "Mode (surface / space)", "Closed (0 / 1)", "Straight when Flattened (0 / 1)", "Show (0 / 1)"),
                                         buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                         initial_contents=(l["name"], l["mode"], "%d" % l["closed"], "%d" % l.get("straight", False), "%d" % l.get("show", True)))
                if b != 0:
                    return None
                return gpen.set_line(self.node, lid, name=v[0].strip() or l["name"], mode="space" if v[1].strip().lower().startswith("sp") else "surface",
                                     closed=v[2].strip() == "1", straight=v[3].strip() == "1", show=v[4].strip() != "0")
        except ValueError as e:
            a, _, b_ = str(e).partition("|")
            self._say(a, b_ or a)
            return None
        return None

    def _pen_refresh(self):
        import garment_pen as gpen
        out = self.node.geometry(6) if self.node is not None and len(self.node.outputConnectors()) > 6 else None
        lines, sel = hou.Geometry(), hou.Geometry()
        if out is not None:
            lines.merge(out)
            if self.psel and out.findPrimAttrib("lineid") is not None:
                sel.merge(out)
                sel.deletePrims([p for p in sel.prims() if p.attribValue("lineid") not in self.psel])
        self.draw["penlines"].setGeometry(lines)
        self.draw["pensel"].setGeometry(sel)
        tmp = hou.Geometry()
        pts = [tuple(float(c) for c in q) for q in (self.ppts or self.pstroke)]
        if len(pts) >= 2:
            poly = tmp.createPolygon(is_closed=False)
            for q in tmp.createPoints(pts):
                poly.addVertex(q)
        elif pts:
            tmp.createPoints(pts)
        self.draw["pentemp"].setGeometry(tmp)
        reg = hou.Geometry()
        if self.regions_on and self.node is not None:
            try:
                for rid in self.regions_on:
                    for e in gpen.region_lines(self.node, rid):
                        poly = reg.createPolygon(is_closed=False)
                        for q in reg.createPoints([tuple(float(c) for c in x) for x in e]):
                            poly.addVertex(q)
            except (ValueError, StopIteration):
                self.regions_on = []
        self.draw["regions"].setGeometry(reg)


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Edit Bounding Volumes", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon(ICON)
    menu = hou.ViewerStateMenu(MENU, "Bounding Volumes")
    for item in ITEMS:
        if item is None:
            menu.addSeparator()
        else:
            menu.addActionItem(*item)
    menu.addSeparator()
    tape = hou.ViewerStateMenu(NAME + "_tape", "Avatar Measure")
    for item, _, label in TAPE_MODES:
        tape.addToggleItem(item, label, False)
    tape.addSeparator()
    for item, label in TAPE_ITEMS:
        tape.addActionItem(item, label)
    menu.addMenu(tape)
    pen = hou.ViewerStateMenu(NAME + "_pen", "3D Lines")
    for item, _, label in PEN_MODES:
        pen.addToggleItem(item, label, False)
    pen.addSeparator()
    for item, label in PEN_TOGGLES:
        pen.addToggleItem(item, label, False)
    pen.addSeparator()
    for item, label in PEN_ITEMS:
        pen.addActionItem(item, label)
    menu.addMenu(pen)
    template.bindMenu(menu)
    return template
