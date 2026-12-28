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
    Tape... gives a segment a tape's length."""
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
TAPE_LINES = (("tapes", (1.0, 0.6, 0.2), 2.0), ("tapesel", (1.0, 0.95, 0.2), 3.0), ("tapetemp", (0.75, 0.35, 1.0), 2.0))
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
    template.bindMenu(menu)
    return template
