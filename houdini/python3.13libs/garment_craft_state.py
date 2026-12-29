"""Wave 11A in the viewer states: Craft2D, a mixin of the pattern tool (houdini/viewer_states/garment_pattern_edit.py),
and Craft3D, a mixin of the 3D tool (garment_shape_drag.py).  The edits are garment_craft's (2D) and garment_sculpt's
(3D), each one undo step.

Pattern tool (tool strip; right mouse button > Craft):
  Ellipse         press, drag, release (Shift: circle, Ctrl: from the centre); a click: the Ellipse window (Diameter /
                  Radius / Circumference, Height ratio) with the ellipse's centre at the click.
  Spiral          click where its centre goes: the Spiral window (Radius, Inner / Outer Length, End Width, Spacing,
                  Direction).
  Hook & Loop     press inside a pattern, drag along the tape, release (Shift: 45 degree steps): a Hook (Ctrl: Loop)
                  tape of the tool's Width.
  2D Ruler        press and drag: the length (the node's Ruler Unit) and angle written at the pointer.
  Guide Line      click: a horizontal guide there (Shift: vertical); press on a guide and drag to move it (not when
                  locked); Del deletes the guide under the pointer.
  Bezier (Edit Curvature, C)  Alt + drag a handle: that handle alone; Ctrl + drag: its length alone (angle kept);
                  Alt + drag a point: it gets two handles along the drag (a Bezier point); menu Delete Handle.
Menu items: Skive, Air Pressure, Hook & Loop (selected pattern / shape), Release Hook & Loop, Archive / Restore
Pattern, Variable Fold Angle, Group (Ctrl+G) / Ungroup (Ctrl+Delete), Optimize Curve Points, Order, Align, Distribute,
Delete All Overlapping Points, Align Points, Convert to Curve / Segment Point, Convert AI Bezier to Curve Point,
Create Multiple, the guides (Add, Lock / Unlock, Duplicate, Delete All) and Background Image.
Drawn: the archived panels' outlines dashed, the guides, the 2D rulers' ticks along the view's edges, the ruler being
dragged, Hook (orange) / Loop (green) areas, skived areas (teal), the Background Image behind the panels.

3D tool (right mouse button > Edit 3D > Craft):
  Steam           press and drag over the garment: each dab shrinks the cloth under the brush (Ctrl: stretches it,
                  Shift: erases the steam), Garment Sim's next drape / the running solver takes the rest shape in.
  Sculpt          press and drag: the brush (Wrinkle, Smooth, Sculpt, Flatten, Grab, Pinch; Size, Strength, Focus,
                  Depth; Ctrl inverts) moves the cloth as shown; Revert puts it back, Update Rest Shape keeps it.
  Brush Pinching  while simulated: press and drag; the cloth under the brush along the stroke is picked up and follows
                  the pointer (Lazy Distance, Push Inward, Average Radius); Pinching Simulation Override (Garment Sim)
                  changes the solver's settings while the brush holds the cloth.
  Lacing          click the eyelets in the lace's order, then Enter (or Finish Lacing...): the lace's Tighten / Length,
                  Stiffness, Curvature, Radius; Lacing through Holes: two patterns' holes, Cross / Parallel, Reverse.
  Roll Up         click near a segment (a sleeve's or a trouser leg's hem): Turns (1 - 3), Width (10 - 200 mm),
                  Outward / Inward.  Roll Up Selected Area: the selected mesh (Select Mesh), Horizontal / Vertical.
  Convert Pattern to Trim / Accessory: the selected panels (Select/Move)."""
import math
import time

import numpy as np
import hou

import garment_pattern as gp
import garment_craft as gcr

TOOLS2D = (("ellipse", "Ellipse", "", "Ellipse: press, drag, release (Shift: circle, Ctrl: from the centre); click: Diameter / Radius / Circumference window"),
           ("spiral", "Spiral", "", "Spiral: click where its centre goes: the Spiral window"),
           ("velcro2d", "Hook & Loop", "", "Hook & Loop: press inside a pattern and drag along the tape (Shift: 45 degrees, Ctrl: Loop); menu Hook & Loop Tape Width"),
           ("ruler2d", "2D Ruler", "", "2D Ruler: press and drag to measure (length in the Ruler Unit, angle)"),
           ("guide2d", "Guide Line", "", "Guide Line: click for a horizontal guide (Shift: vertical); drag a guide to move it; Del deletes the guide under the pointer"))
TOOLS = tuple(t[0] for t in TOOLS2D)
ALIGNS = ("left", "center", "right", "top", "middle", "bottom")
ORDERS = (("orderfront", "Bring to Front", "front"), ("orderforward", "Bring Forward", "forward"), ("orderbackward", "Send Backward", "backward"),
          ("orderback", "Send to Back", "back"))
MENU2D = (("skive2d", "Skive..."), ("pressure2d", "Air Pressure..."), ("velcrohook2d", "Hook & Loop: Hook"), ("velcroloop2d", "Hook & Loop: Loop"),
          ("velcronone2d", "Hook & Loop: None"), ("velcrorelease2d", "Release Hook & Loop"), ("velcroattach2d", "Attach Hook & Loop"),
          ("velcrowidth2d", "Hook & Loop Tape Width..."),
          ("archive2d", "Archive Pattern"), ("restore2d", "Restore Archived Patterns"), ("varfold2d", "Variable Fold Angle..."),
          ("group2d", "Group (Ctrl+G)"), ("ungroup2d", "Ungroup (Ctrl+Delete)"), ("optimize2d", "Optimize Curve Points..."),
          ("deloverlap2d", "Delete All Overlapping Points"), ("alignpts2d", "Align Points..."), ("tocurve2d", "Convert to Curve Point"),
          ("tocorner2d", "Convert to Segment Point"), ("beziercurve2d", "Convert AI Bezier to Curve Point"), ("delhandle2d", "Delete Handle"),
          ("multiple2d", "Create Multiple..."), ("arraycopy2d", "Create Multiple Copies (Selected)..."),
          ("guideadd2d", "Add Guide..."), ("guidelock2d", "Lock All Guides"), ("guideunlock2d", "Unlock All Guides"), ("guidedup2d", "Duplicate Guide..."),
          ("guidedel2d", "Delete All Guides"), ("background2d", "Background Image...")) \
    + tuple((k, label) for k, label, _ in ORDERS) + tuple(("align%s2d" % a, "Align %s" % a.title()) for a in ALIGNS) \
    + (("disth2d", "Distribute Horizontally"), ("distv2d", "Distribute Vertically"))
LINES2D = (("archived", (0.6, 0.6, 0.6), 2.0, True), ("guides2d", (0.2, 0.85, 1.0), 1.0, True), ("guidelock", (0.55, 0.55, 0.75), 1.0, True),
           ("rulerticks", (0.8, 0.8, 0.8), 1.0, False), ("ruler2d", (1.0, 0.85, 0.2), 2.0, False), ("hook2d", (1.0, 0.55, 0.15), 3.0, False),
           ("loop2d", (0.35, 0.95, 0.45), 3.0, False), ("skive2d", (0.25, 0.75, 0.7), 3.0, False))
MULTI_FIELDS = ("Kind (rect / ellipse)", "Width (mm)", "Height (mm)", "Number", "Interval (mm)", "Angle (deg)", "Inside the selected pattern (0 / 1)")
SPIRAL_FIELDS = ("Radius (mm)", "Inner Length (mm)", "Outer Length (mm, empty: from the end width)", "End Width (mm)", "Spacing (mm)",
                 "Direction (ccw / cw)")
ELLIPSE_FIELDS = ("Size by (diameter / radius / circumference)", "Value (mm)", "Height Ratio")
FOLD_FIELDS = ("Mode (uniform / variable)", "Angle / Start Angle (deg)", "End Angle (deg)", "Reverse Direction (0 / 1)", "Fold Strength")
BG_FIELDS = ("Image file", "Width (mm)", "Height (mm)", "Center X (mm)", "Center Y (mm)", "Rotation (deg)", "Opacity (0 - 1)", "Show (0 / 1)",
             "Hide Patterns (0 / 1)")
GUIDE_PICK = 6.0                                        # pixels within which a press takes a guide


def _num(text, default):
    try:
        return float(str(text).strip())
    except (TypeError, ValueError):
        return default


class Craft2D(object):
    def _craft_init(self):
        self.cr = None                                     # a drag of Ellipse / Hook & Loop / Ruler / Guide: {"kind", "a", "b", ...}
        self.velcro_width = 0.025
        self.alt = False                                   # (self.bg, the Background Image drawable, is the state's: made beside its fill)

    def _craft_reset(self):
        self.cr = None

    def _craft_say_error(self, e):
        text = str(e).split("|")
        self._say(text[0], text[-1])

    # ---- node edits through garment_craft (the tool's panels written first, read back after)
    def _node_edit(self, fn):
        self._commit()
        try:
            out = fn()
        except ValueError as e:
            self._craft_say_error(e)
            return None
        self._load()
        self._redraw()
        return out

    def _panels_edit(self, label, fn):
        """fn() on self.panels (may return (out, nextid)); committed as one undo step.  -> out, None when refused."""
        import copy
        before = copy.deepcopy(self.panels)
        try:
            out = fn()
        except ValueError as e:
            self.panels = before
            self._craft_say_error(e)
            return None
        if isinstance(out, tuple) and len(out) == 2 and isinstance(out[1], int) and out[1] >= self.nextid:
            out, self.nextid = out
        self._commit(label)
        return out

    def _sel_shape_ids(self, closed=None):
        """{panel name: [shape ids]} of the selected internal lines / shapes."""
        out = {}
        for panel, s in self._sel_shapes(closed):
            out.setdefault(panel["name"], []).append(s["sid"])
        return out

    # ---- tools
    def _m_ellipse(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason == R.Start:
            self.cr = {"kind": "ellipse", "a": pos, "b": pos}
            return True
        if reason == R.Active and self.cr:
            self.cr["b"] = pos
            c, rx, ry = gcr.ellipse_drag(self.cr["a"], pos, shift, ctrl)
            self.cursor = None
            self.preview = [_ellipse_line(c, rx, ry)]
            self._redraw()
            return True
        if reason == R.Changed and self.cr:
            a, self.cr, self.preview = self.cr["a"], None, []
            c, rx, ry = gcr.ellipse_drag(a, pos, shift, ctrl)
            if max(rx, ry) < self._radius(3):
                return self.ellipse_dialog(a)
            return self.make_ellipse(c, rx, ry)
        if reason == R.Picked and self._click(reason):
            return self.ellipse_dialog(pos)
        return True

    def make_ellipse(self, c, rx, ry):
        out = self._panels_edit("Ellipse", lambda: (None, gcr.add_ellipse(self.panels, self.nextid, c, rx, ry)))
        if out is None and not self.panels:
            return True
        self._say("Ellipse", "%.1f x %.1f mm" % (rx * 2000, ry * 2000))
        return True

    def ellipse_dialog(self, at, ui=None):
        b, v = (ui or hou.ui).readMultiInput("Ellipse", ELLIPSE_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Ellipse",
                                             initial_contents=("diameter", "200", "1"))
        if b != 0:
            return True
        mode = (v[0].strip().lower() or "diameter")
        mode = next((m for m in ("diameter", "radius", "circumference") if m.startswith(mode)), "diameter")
        try:
            rx, ry = gcr.ellipse_size(mode, _num(v[1], 200.0) / 1000.0, _num(v[2], 1.0))
        except ValueError as e:
            self._craft_say_error(e)
            return True
        return self.make_ellipse(at, rx, ry)

    def _m_spiral(self, reason, pos, shift, ctrl, screen):
        if reason == hou.uiEventReason.Located:
            return False
        if self._click(reason):
            self.spiral_dialog(pos)
        return True

    def spiral_dialog(self, at, ui=None):
        b, v = (ui or hou.ui).readMultiInput("Spiral", SPIRAL_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Spiral",
                                             initial_contents=("20", "600", "", "30", "5", "ccw"))
        if b != 0:
            return None
        outer = _num(v[2], None)
        info = self._panels_edit("Spiral", lambda: tuple(reversed(gcr.add_spiral(self.panels, self.nextid, at, _num(v[0], 20) / 1000, _num(v[1], 600) / 1000,
                                                                                   outer / 1000 if outer else None, _num(v[3], 30) / 1000, _num(v[4], 5) / 1000,
                                                                                   -1 if v[5].strip().lower().startswith("cw") else 1))))
        if info is not None:
            self._say("Spiral", "%.2f turns, inner %.0f mm, outer %.0f mm, width %.0f -> %.0f mm" % (
                info["turns"], info["inner"] * 1000, info["outer"] * 1000, info["start_width"] * 1000, info["end_width"] * 1000))
        return info

    def _m_velcro2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason == R.Start:
            pi = self._hit_panel(pos)
            if pi is None:
                self._say("Not inside a pattern", "press inside a pattern and drag along the tape")
                return True
            self.cr = {"kind": "velcro", "pi": pi, "a": pos, "b": pos}
            return True
        if reason == R.Active and self.cr:
            self.cr["b"] = pos
            try:
                q = gcr.tape_points(self.cr["a"], pos, self.velcro_width, shift)
                self.preview = [list(q) + [q[0]]]
            except ValueError:
                self.preview = []
            self._redraw()
            return True
        if reason == R.Changed and self.cr:
            cr, self.cr, self.preview = self.cr, None, []
            name = self.panels[cr["pi"]]["name"]
            sid = self._node_edit(lambda: gcr.add_velcro_tape(self.node, name, cr["a"], pos, self.velcro_width, "loop" if ctrl else "hook", shift))
            if sid is not None:
                self._say("Hook & Loop: %s" % ("Loop" if ctrl else "Hook"), "a %s tape on %s (shape %s)" % ("loop" if ctrl else "hook", name, sid))
            return True
        return True

    def _m_ruler2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason == R.Start:
            self.cr = {"kind": "ruler", "a": pos, "b": pos}
        elif reason == R.Active and self.cr:
            self.cr["b"] = (pos[0], pos[1]) if not shift else tuple(_straight45(pos, self.cr["a"]))
            unit = self._ruler_unit()
            L, ang = gcr.ruler_length(self.cr["a"], self.cr["b"], unit)
            self._say("%.1f %s, %.1f deg" % (L, unit, ang))
        elif reason == R.Changed and self.cr:
            unit = self._ruler_unit()
            L, ang = gcr.ruler_length(self.cr["a"], self.cr["b"], unit)
            self.ruler_read = (L, ang)
            self._say("%.1f %s, %.1f deg" % (L, unit, ang), "2D Ruler: %.2f %s at %.1f degrees" % (L, unit, ang))
        self._redraw()
        return True

    def _ruler_unit(self):
        return self.node.evalParm("rulerunit") if self.node is not None and self.node.parm("rulerunit") is not None else "mm"

    def _guide_at(self, pos):
        r = self._radius(GUIDE_PICK)
        best = None
        for g in gcr.load_guides(self.node):
            d = abs((pos[0] if g["axis"] == "x" else pos[1]) - g["pos"])
            if d <= r and (best is None or d < best[0]):
                best = (d, g)
        return best and best[1]

    def _m_guide2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            self.cursor = None
            return False
        if reason == R.Start:
            g = self._guide_at(pos)
            if g is not None:
                self.cr = {"kind": "guide", "id": g["id"], "axis": g["axis"], "locked": g.get("locked")}
                return True
        if reason == R.Active and self.cr and self.cr.get("kind") == "guide":
            self.cr["pos"] = pos[0] if self.cr["axis"] == "x" else pos[1]
            self._redraw()
            return True
        if reason == R.Changed and self.cr and self.cr.get("kind") == "guide":
            cr, self.cr = self.cr, None
            if cr.get("locked"):
                self._say("Locked", "the guide is locked: Unlock All Guides first")
            elif "pos" in cr:
                gcr.move_guide(self.node, cr["id"], cr["pos"])
                self._say("Guide moved", "%s = %.1f mm" % (cr["axis"], cr["pos"] * 1000))
            self._redraw()
            return True
        if reason in (R.Picked, R.Start) and self._click(reason):
            axis = "x" if shift else "y"
            gid = gcr.add_guide(self.node, axis, pos[0] if axis == "x" else pos[1])
            self._say("Guide %d" % gid, "a %s guide at %.1f mm" % ("vertical" if axis == "x" else "horizontal", (pos[0] if axis == "x" else pos[1]) * 1000))
            self._redraw()
        return True

    # ---- Edit Curvature with Alt / Ctrl (Edit AI Bezier Curve)
    def bezier_drag_mode(self, ctrl):
        """The handle drag of Edit Curvature: Alt that handle alone, Ctrl its length alone, else both."""
        return "one" if self.alt else "angle" if ctrl else "both"

    def bezier_point_drag(self, pos):
        """Alt + press on a point in Edit Curvature: the point (pid) to turn into a Bezier point by the drag."""
        h = self._hit_point(pos, self._radius())
        return None if h is None else self._pts(h[0])[h[1]][3]

    # ---- keys
    def _craft_key(self, key):
        if key == "ctrl+g":
            self.craft2d("group2d")
            return True
        if key in ("ctrl+del", "ctrl+delete", "ctrl+backspace"):
            self.craft2d("ungroup2d")
            return True
        if self.tool == "guide2d" and key in ("del", "delete", "backspace") and self.pointer is not None:
            g = self._guide_at(self.pointer)
            if g is not None:
                gcr.delete_guide(self.node, g["id"])
                self._say("Guide deleted")
                self._redraw()
                return True
        if key in ("esc", "escape") and self.cr is not None:
            self.cr, self.preview = None, []
            self._redraw()
            return True
        return False

    def craft_snap(self, pos):
        """Snap to Guides (the node's toggle): a point drawn or dragged lands on a guide near it."""
        if self.node is None or self.node.parm("snapguides") is None or not self.node.evalParm("snapguides"):
            return pos
        q, hit = gcr.snap_guides(gcr.load_guides(self.node), pos, self._radius(GUIDE_PICK + 4))
        return q

    # ---- menu
    def craft2d(self, item, ui=None):
        """An item of the Craft menu on the selection.  -> what it did, None when nothing."""
        ui = ui or hou.ui
        if self.node is None:
            return None
        names = self._selected_names() if self.tool == "move" and self.sel_panels else self._fabric_panels()   # A: the panels alone
        shapes = self._sel_shape_ids()
        closed = self._sel_shape_ids(True)
        ask = lambda title, fields, init: ui.readMultiInput(title, fields, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title=title,
                                                            initial_contents=init)
        if item == "skive2d":
            if not names:
                return self._say("Select a pattern", "select a pattern (A) or a closed internal shape (Z), then Skive") and None
            b, v = ask("Skive", ("Skive (%, 0: off)",), ("50",))
            if b != 0:
                return None
            a = _num(v[0], 0.0)
            done = []
            for n in names:
                for sid in (closed.get(n) or [None]):
                    self._node_edit(lambda n=n, sid=sid: gcr.set_skive(self.node, n, a, sid))
                    done.append(n if sid is None else "%s shape %s" % (n, sid))
            self._say("Skive %g %%" % a, ", ".join(done))
            return done
        if item == "pressure2d":
            if not names:
                return self._say("Select a pattern", "select the patterns of the padded shell (A), then Air Pressure") and None
            b, v = ask("Air Pressure", ("Pressure", "Unit (Pa / kPa)"), ("500", "Pa"))
            if b != 0:
                return None
            pa = _num(v[0], 0.0) * (1000.0 if v[1].strip().lower().startswith("k") else 1.0)
            self._node_edit(lambda: gcr.set_pressure(self.node, names, pa))
            self._say("Air Pressure %g Pa" % pa, ", ".join(names))
            return pa
        if item in ("velcrohook2d", "velcroloop2d", "velcronone2d", "velcrorelease2d", "velcroattach2d"):
            kind = {"velcrohook2d": "hook", "velcroloop2d": "loop"}.get(item)
            if not names:
                return self._say("Select a pattern", "select a pattern (A) or a closed internal shape (Z)") and None
            for n in names:
                for sid in (closed.get(n) or [None]):
                    if item in ("velcrorelease2d", "velcroattach2d"):
                        self._node_edit(lambda n=n, sid=sid: gcr.set_velcro_active(self.node, n, sid, item == "velcroattach2d"))
                    else:
                        self._node_edit(lambda n=n, sid=sid: gcr.set_velcro(self.node, n, kind, sid))
            self._say(dict(MENU2D)[item], ", ".join(names))
            return names
        if item == "velcrowidth2d":
            b, v = ask("Hook & Loop", ("Tape Width (mm)",), ("%g" % (self.velcro_width * 1000),))
            if b == 0:
                self.velcro_width = max(_num(v[0], 25.0), 1.0) / 1000.0
            return self.velcro_width
        if item in ("archive2d", "restore2d"):
            if item == "restore2d":
                names = [p["name"] for p in self.panels if p.get("archived")]
            if not names:
                return self._say("Select a pattern", "select the patterns to archive (A)") and None
            self._node_edit(lambda: gcr.set_archived(self.node, names, item == "archive2d"))
            self._say("Archived" if item == "archive2d" else "Restored", ", ".join(names))
            return names
        if item == "varfold2d":
            lines = [(n, sid) for n, sids in self._sel_shape_ids(False).items() for sid in sids]
            if len(lines) != 1:
                return self._say("Select an internal line", "select one internal line (Z), then Variable Fold Angle") and None
            b, v = ask("Fold Angle", FOLD_FIELDS, ("variable", "45", "170", "0", "10"))
            if b != 0:
                return None
            mode = "variable" if v[0].strip().lower().startswith("v") else "uniform"
            n, sid = lines[0]
            f = self._node_edit(lambda: gcr.set_fold(self.node, n, sid, mode, angle=_num(v[1], 180), start=_num(v[1], 180), end=_num(v[2], 180),
                                                      reverse=bool(int(_num(v[3], 0))), strength=_num(v[4], 10)))
            if f is not None:
                self._say("Fold %s" % mode, "%s line %s: %s" % (n, sid, "%g -> %g deg" % (f["angle_start"], f["angle_end"]) if mode == "variable" else "%g deg" % f["angle"]))
            return f
        if item in ("group2d", "ungroup2d"):
            if not shapes:
                return self._say("Select internal lines", "select two or more internal lines / shapes of one pattern (Z), then Ctrl+G") and None
            n, sids = next(iter(shapes.items()))
            if item == "group2d":
                gid = self._panels_edit("Group", lambda: gcr.group(self.panels, n, sids, self.nextid))
                if gid is not None:
                    self._say("Grouped", "%d internal lines / shapes of %s: group %d" % (len(sids), n, gid))
                return gid
            k = self._panels_edit("Ungroup", lambda: gcr.ungroup(self.panels, n, sids))
            self._say("Ungrouped", "%s shapes left their group" % k)
            return k
        if item == "optimize2d":
            if not names:
                return self._say("Select a pattern", "select patterns (A) or points (Z), then Optimize Curve Points") and None
            b, v = ask("Optimize Curve Points", ("Remove (% of the curve points)",), ("50",))
            if b != 0:
                return None
            ids = self.sel_pts if self.tool != "move" and self.sel_pts else None
            k = self._panels_edit("Optimize Curve Points", lambda: gcr.optimize_curve_points(self.panels, names, _num(v[0], 50), ids))
            self._say("%s curve points removed" % k)
            return k
        if item in [k for k, _, _ in ORDERS]:
            how = dict((k, h) for k, _, h in ORDERS)[item]
            if not names:
                return self._say("Select a pattern", "select patterns (A), then Order") and None
            out = self._panels_edit("Order", lambda: gcr.order(self.panels, names, how))
            self.sel_panels = {i for i, p in enumerate(self.panels) if p["name"] in names}
            self._redraw()
            return out
        if item.startswith("align") and item[5:-2] in ALIGNS:
            how = item[5:-2]
            if self.tool == "move" and len(self.sel_panels) >= 2:
                return self._panels_edit("Align", lambda: gcr.align_panels(self.panels, self._selected_names(), how))
            if len(shapes) == 1 and len(next(iter(shapes.values()))) >= 2:
                n, sids = next(iter(shapes.items()))
                return self._panels_edit("Align", lambda: gcr.align_shapes(next(p for p in self.panels if p["name"] == n), sids, how))
            return self._say("Select two or more", "patterns (A) or internal shapes of one pattern (Z), then Align") and None
        if item in ("disth2d", "distv2d"):
            axis = "horizontal" if item == "disth2d" else "vertical"
            if self.tool == "move" and len(self.sel_panels) >= 3:
                return self._panels_edit("Distribute", lambda: gcr.distribute_panels(self.panels, self._selected_names(), axis))
            if len(shapes) == 1 and len(next(iter(shapes.values()))) >= 3:
                n, sids = next(iter(shapes.items()))
                return self._panels_edit("Distribute", lambda: gcr.distribute_shapes(next(p for p in self.panels if p["name"] == n), sids, axis))
            return self._say("Select three or more", "patterns (A) or internal lines of one pattern (Z), then Distribute") and None
        if item == "deloverlap2d":
            k = self._panels_edit("Delete All Overlapping Points", lambda: gcr.delete_overlapping_points(self.panels))
            self._say("%s overlapping points deleted" % k)
            return k
        if item == "alignpts2d":
            if len(self.sel_pts) < 1:
                return self._say("Select points", "select points (Z), then Align Points") and None
            b, v = ask("Align Points", ("Align (left / center / right / top / middle / bottom / x / y)", "Value (mm, for x / y)"), ("center", ""))
            if b != 0:
                return None
            how = v[0].strip().lower() or "center"
            return self._panels_edit("Align Points", lambda: gcr.align_points(self.panels, self.sel_pts, how, _num(v[1], 0.0) / 1000.0 if v[1].strip() else None))
        if item in ("tocurve2d", "tocorner2d"):
            if not self.sel_pts:
                return self._say("Select points", "select points (Z) first") and None
            return self._panels_edit("Convert Points", lambda: gcr.convert_points(self.panels, self.sel_pts, "curve" if item == "tocurve2d" else "corner", keep=True))
        if item == "beziercurve2d":
            if not self.sel_pts:
                return self._say("Select points", "select Bezier points (Z) first") and None
            return self._panels_edit("Convert AI Bezier to Curve Point", lambda: gcr.bezier_to_curve_points(self.panels, self.sel_pts, self.nextid))
        if item == "delhandle2d":
            if not self.sel_pts:
                return self._say("Select points", "select the points (Z) whose handles go") and None

            def fn():
                n = 0
                for p in self.panels:
                    for q in gp.all_points(p):
                        if q[3] in self.sel_pts:
                            gcr.delete_handle(q)
                            n += 1
                return n
            return self._panels_edit("Delete Handle", fn)
        if item == "multiple2d":
            b, v = ask("Create Multiple", MULTI_FIELDS, ("rect", "100", "100", "3", "20", "0", "0"))
            if b != 0:
                return None
            inside = bool(int(_num(v[6], 0))) and names
            at = self.pointer or (0.0, 0.0)
            made = self._node_edit(lambda: gcr.add_multiple(self.node, "ellipse" if v[0].strip().lower().startswith("e") else "rect", at,
                                                             (_num(v[1], 100) / 1000, _num(v[2], 100) / 1000), int(_num(v[3], 3)), _num(v[4], 20) / 1000,
                                                             _num(v[5], 0), panel=names[0] if inside else None))
            if made is not None:
                self._say("Created %d" % len(made), ", ".join(str(m) for m in made))
            return made
        if item == "arraycopy2d":
            if not names:
                return self._say("Select a pattern", "select a pattern (A) or internal shape (Z)") and None
            b, v = ask("Create Multiple Copies", ("Number", "Interval X (mm)", "Interval Y (mm)", "Angle (deg, each)"), ("3", "150", "0", "0"))
            if b != 0:
                return None
            cnt, dx, dy, ang = int(_num(v[0], 3)), _num(v[1], 150) / 1000, _num(v[2], 0) / 1000, _num(v[3], 0)
            if shapes and self.tool != "move":
                n, sids = next(iter(shapes.items()))
                return self._panels_edit("Create Multiple", lambda: gcr.array_shape(next(p for p in self.panels if p["name"] == n), sids[0], cnt, dx, dy, ang, self.nextid))
            return self._panels_edit("Create Multiple", lambda: gcr.array_panel(self.panels, self.nextid, names[0], cnt, dx, dy, ang))
        if item == "guideadd2d":
            b, v = ask("Add Guide", ("Axis (x: vertical / y: horizontal)", "Position (mm)"), ("y", "0"))
            if b != 0:
                return None
            gid = gcr.add_guide(self.node, "x" if v[0].strip().lower().startswith("x") else "y", _num(v[1], 0.0) / 1000.0)
            self._redraw()
            return gid
        if item in ("guidelock2d", "guideunlock2d"):
            gcr.lock_guide(self.node, None, item == "guidelock2d")
            self._redraw()
            return True
        if item == "guidedup2d":
            g = self._guide_at(self.pointer) if self.pointer is not None else None
            g = g or (gcr.load_guides(self.node) or [None])[-1]
            if g is None:
                return self._say("No guide", "add a guide first") and None
            b, v = ask("Duplicate Guide", ("Number", "Interval (mm)"), ("3", "50"))
            if b != 0:
                return None
            made = gcr.duplicate_guide(self.node, g["id"], int(_num(v[0], 3)), _num(v[1], 50) / 1000)
            self._redraw()
            return made
        if item == "guidedel2d":
            k = gcr.delete_guide(self.node, None)
            self._redraw()
            return k
        if item == "background2d":
            n = self.node
            w, h = n.parmTuple("bgsize").eval()
            cx, cy = n.parmTuple("bgcenter").eval()
            b, v = ask("Background Image", BG_FIELDS, (n.evalParm("bgimage"), "%g" % (w * 1000), "%g" % (h * 1000), "%g" % (cx * 1000), "%g" % (cy * 1000),
                                                       "%g" % n.evalParm("bgrotate"), "%g" % n.evalParm("bgopacity"), "%d" % n.evalParm("bgshow"),
                                                       "%d" % n.evalParm("bghidepatterns")))
            if b != 0:
                return None
            with hou.undos.group("Garment Pattern: Background Image"):
                n.parm("bgimage").set(v[0].strip())
                n.parmTuple("bgsize").set((_num(v[1], w * 1000) / 1000, _num(v[2], h * 1000) / 1000))
                n.parmTuple("bgcenter").set((_num(v[3], cx * 1000) / 1000, _num(v[4], cy * 1000) / 1000))
                n.parm("bgrotate").set(_num(v[5], 0.0))
                n.parm("bgopacity").set(min(max(_num(v[6], 0.5), 0.0), 1.0))
                n.parm("bgshow").set(int(_num(v[7], 1)))
                n.parm("bghidepatterns").set(int(_num(v[8], 0)))
            self._redraw()
            return True
        return None

    # ---- drawing
    def _craft_draw(self, handle):
        self.bg.draw(handle)

    def craft_hide_fill(self):
        return self.node is not None and self.node.parm("bghidepatterns") is not None and bool(self.node.evalParm("bghidepatterns")) \
            and bool(self.node.evalParm("bgshow"))

    def _craft_geos(self):
        import garment_internal as gi
        out = {k: hou.Geometry() for k, _, _, _ in LINES2D}
        if self.node is None:
            return out
        out["archived"] = _lines([line for pi, lines in enumerate(self.lines) if self.panels[pi].get("archived") for k, run, eid, line in lines])
        hook, loop, skive = [], [], []
        for pi, p in enumerate(self.panels):
            whole = [line for k, run, eid, line in self.lines[pi]]
            v = p.get("velcro")
            if v:
                (hook if v["kind"] == "hook" else loop).extend(whole)
            if p.get("skive"):
                skive.extend(whole)
            for s in p.get("internals") or ():
                if s.get("velcro"):
                    (hook if s["velcro"]["kind"] == "hook" else loop).extend(gi.shape_lines(s))
                if s.get("skive"):
                    skive.extend(gi.shape_lines(s))
        out["hook2d"], out["loop2d"], out["skive2d"] = _lines(hook), _lines(loop), _lines(skive)
        box = self._view_box() if self.node.parm("showguides") is None or self.node.evalParm("showguides") or self.node.evalParm("showruler") else None
        if box is not None and (self.node.parm("showguides") is None or self.node.evalParm("showguides")):
            free, locked = [], []
            for g in gcr.load_guides(self.node):
                pos = g["pos"]
                if self.cr and self.cr.get("kind") == "guide" and self.cr["id"] == g["id"] and "pos" in self.cr and not g.get("locked"):
                    pos = self.cr["pos"]
                line = [(pos, box[1]), (pos, box[3])] if g["axis"] == "x" else [(box[0], pos), (box[2], pos)]
                (locked if g.get("locked") else free).append(line)
            out["guides2d"], out["guidelock"] = _lines(free), _lines(locked)
        if box is not None and self.node.parm("showruler") is not None and self.node.evalParm("showruler"):
            vb = self._screen_box()
            if vb is not None:
                x0, y0, x1, y1 = vb
                unit = self._ruler_unit()
                ox, oy = self.node.parmTuple("rulerorigin").eval()
                ppm = self._pixels_per_m()
                t = 1.0 / max(ppm, 1e-6)
                ticks = []
                for x, major, label in gcr.ruler_ticks(x0, x1, ox, unit, ppm):
                    ticks.append([(x, y0), (x, y0 + (12 if major else 5) * t)])
                    if major:
                        self.labels.append((label, (x + 2 * t, y0 + 14 * t)))
                for y, major, label in gcr.ruler_ticks(y0, y1, oy, unit, ppm):
                    ticks.append([(x0, y), (x0 + (12 if major else 5) * t, y)])
                    if major:
                        self.labels.append((label, (x0 + 14 * t, y)))
                out["rulerticks"] = _lines(ticks)
        if self.cr and self.cr.get("kind") == "ruler":
            out["ruler2d"] = _lines([[self.cr["a"], self.cr["b"]]])
            L, ang = gcr.ruler_length(self.cr["a"], self.cr["b"], self._ruler_unit())
            self.labels.append(("%.1f %s  %.1f\u00b0" % (L, self._ruler_unit(), ang), self.cr["b"]))
        bg = gcr.background_geo(self.node)
        self.bg.setGeometry(bg)
        self.bg.show(len(bg.points()) > 0)
        return out

    def _pixels_per_m(self):
        vp = self.scene_viewer.curViewport()
        return (vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length()

    def _screen_box(self):
        """(xmin, ymin, xmax, ymax) of the pattern plane seen in the view."""
        vp = self.scene_viewer.curViewport()
        x, y, w, h = vp.size()
        corners = []
        for sx, sy in ((0, 0), (w, h)):
            direction, origin = vp.mapToWorld(sx, sy)
            if abs(direction[2]) < 1e-9:
                return None
            p = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)
            corners.append((p[0], p[1]))
        return (min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners))


def _straight45(pos, origin):
    dx, dy = pos[0] - origin[0], pos[1] - origin[1]
    ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    L = dx * math.cos(ang) + dy * math.sin(ang)
    return (origin[0] + L * math.cos(ang), origin[1] + L * math.sin(ang))


def _ellipse_line(c, rx, ry, n=48):
    return [(c[0] + rx * math.cos(2 * math.pi * k / n), c[1] + ry * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        if len(pts) < 2:
            continue
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([(float(q[0]), float(q[1]), float(q[2]) if len(q) > 2 and not isinstance(q[2], int) else 0.0) for q in pts]):
            poly.addVertex(p)
    return g


# ==== the 3D tool
MODES3D = (("steam3d", "steam", "Steam"), ("sculpt3d", "sculpt", "Sculpt"), ("brushpinch3d", "brushpinch", "Brush Pinching"),
           ("lace3d", "lace", "Lacing (click the eyelets)"), ("rollup3d", "rollup", "Roll Up (click a segment)"))
CRAFT_MODES = tuple(m for _, m, _ in MODES3D)
ACTIONS3D = (("steamopts3d", "Steam Options..."), ("steamclear3d", "Clear Steam"), ("sculptopts3d", "Sculpt Options..."),
             ("sculptrevert3d", "Revert Sculpt"), ("sculptrest3d", "Update Rest Shape"), ("bpinchopts3d", "Brush Pinching Options..."),
             ("lacefinish3d", "Finish Lacing... (Enter)"), ("laceholes3d", "Lacing through Holes..."), ("laceedit3d", "Edit Lacing..."),
             ("lacedel3d", "Delete All Lacing"), ("rollupsel3d", "Roll Up Selected Area..."), ("converttrim3d", "Convert Pattern to Trim"),
             ("convertacc3d", "Convert Pattern to Accessory"))
CRAFT_POINTS = (("eyelets", (1.0, 0.85, 0.2), 6.0),)
CRAFT_LINES = (("laceline", (1.0, 0.85, 0.2), 2.0),)
SAYS3D = {"steam": "press and drag over the garment: the cloth shrinks (Ctrl: stretches, Shift: erases the steam)",
          "sculpt": "press and drag over the garment: the %s brush (Ctrl inverts); menu Revert / Update Rest Shape",
          "brushpinch": "while simulated: press and drag; the cloth under the brush along the stroke follows the pointer",
          "lace": "click the eyelets in the lace's order, then Enter (Finish Lacing)",
          "rollup": "click near a segment (a hem): Roll Up (Turns, Width, Outward / Inward)"}
STEAM_FIELDS = ("Size (mm)", "Strength (0 - 1)", "Focus (0 - 1)")
SCULPT_FIELDS = ("Brush (wrinkle / smooth / sculpt / flatten / grab / pinch / stamp)", "Size (mm)", "Strength (0 - 1)", "Focus (0 - 1)", "Depth (mm)",
                 "Invert (0 / 1)", "Interval (x size)", "Alpha (image file, optional)")
PINCH_FIELDS = ("Size (mm)", "Strength (0 - 1)", "Focus (0 - 1)", "Lazy Distance (mm)", "Push Inward (mm)", "Average Radius (mm)")
LACE_FIELDS = ("Tighten (% shorter than now)", "Length (mm, instead of Tighten)", "Stiffness (N/m)", "Curvature", "Radius (mm)")
ROLL_FIELDS = ("Turns (1 - 3)", "Width (mm, 10 - 200)", "Direction (outward / inward)")


class Craft3D(object):
    def _craft3d_init(self):
        self.steam_opts = {"size": 0.04, "strength": 0.5, "focus": 0.5}
        self.sculpt_opts = {"brush": "sculpt", "size": 0.04, "strength": 0.5, "focus": 0.5, "depth": 0.01, "invert": False, "interval": 0.25, "alpha": ""}
        self.pinch_opts = {"size": 0.04, "strength": 1.0, "focus": 0.5, "lazy": 0.005, "push": 0.0, "average": 0.03}
        self.eyes, self.cdrag, self.bpinch = [], None, None

    def craft_mode_said(self):
        self.eyes, self.cdrag = [], None
        say = SAYS3D[self.mode3d]
        self._say(dict((m, l) for _, m, l in MODES3D)[self.mode3d], say % self.sculpt_opts["brush"] if "%s" in say else say)

    def _craft3d_event(self, ev, reason):
        import garment_sculpt as gsc
        R_ = hou.uiEventReason
        origin, direction = (np.array(v, dtype=float) for v in ev.ray())
        mode = self.mode3d
        if reason == R_.Located:
            return False
        if mode == "lace":
            if reason in (R_.Picked, R_.Start) and time.monotonic() - self.drag_end >= 0.3:
                return self.click_eyelet3d(origin, direction) is not None or True
            return True
        if mode == "rollup":
            if reason in (R_.Picked, R_.Start) and time.monotonic() - self.drag_end >= 0.3:
                self.drag_end = time.monotonic()
                self.roll_up3d(origin, direction)
            return True
        if mode == "brushpinch":
            return self._brush_pinch_event(ev, reason, origin, direction)
        hit = self._hit_point(origin, direction)
        if reason == R_.Changed:
            self.cdrag, self.drag_end = None, time.monotonic()
            self._update()
            return True
        if hit is None:
            if reason in (R_.Start, R_.Picked):
                self._say("No cloth there", "press on the garment and drag")
            return True
        p = hit[3]
        if mode == "steam":
            if self.cdrag is not None and np.linalg.norm(p - self.cdrag) < self.steam_opts["size"] * 0.5:
                return True
            self.cdrag = p
            how = "erase" if self._shift(ev) else "stretch" if self._ctrl(ev) else "shrink"
            try:
                n = gsc.steam(self.node, p, self.steam_opts["size"], self.steam_opts["strength"], how, self.steam_opts["focus"], M=self._mesh())
                self._say("Steam: %s" % how, "%d dabs" % n)
            except ValueError as e:
                self._say(*str(e).split("|")[:2])
            return True
        if mode == "sculpt":
            o = self.sculpt_opts
            if reason == R_.Start or self.cdrag is None:
                self.cdrag = p
                if o["brush"] == "grab":
                    return True
            d = p - self.cdrag
            if o["brush"] != "grab" and np.linalg.norm(d) < o["size"] * o.get("interval", 0.25) and reason == R_.Active:
                return True                                 # Interval: the next dab once the brush moved this part of its size
            if o["brush"] == "grab":
                q = self._view_point(origin, direction, self.cdrag)
                d = q - self.cdrag
            try:
                idx = gsc.sculpt(self.node, self.cdrag if o["brush"] == "grab" else p, o["size"], o["brush"], o["strength"], o["focus"], o["depth"],
                                 o["invert"] != self._ctrl(ev), d if np.linalg.norm(d) > 0 else None, M=self._mesh(), alpha=o.get("alpha") or None)
            except ValueError as e:
                self._say(*str(e).split("|")[:2])
                return True
            self.cdrag = p if o["brush"] != "grab" else self.cdrag + d
            self._say("Sculpt (%s)" % o["brush"], "%d points" % len(idx))
            self._update()
            return True
        return True

    @staticmethod
    def _view_point(origin, direction, pivot):
        """Where the ray passes the pivot's depth."""
        return origin + direction * ((pivot - origin) @ direction) / max(direction @ direction, 1e-12)

    def _brush_pinch_event(self, ev, reason, origin, direction):
        import garment_shape
        import garment_sculpt as gsc
        R_ = hou.uiEventReason
        S = garment_shape.session(self.node)
        if S is None or S.client is None:
            if reason in (R_.Start, R_.Picked):
                self._say("Simulate first", "Brush Pinching works while the garment is simulated (Space)")
            return True
        garment_shape._tick()
        S = garment_shape.session(self.node)
        if S is None:
            return True
        if reason == R_.Start:
            tri, p = garment_shape.visible_hit(self.node.geometry(), origin, direction)
            if tri < 0:
                return True
            o = self.pinch_opts
            self.bpinch = gsc.BrushPinch(S.P, S.tris, o["size"], o["strength"], o["focus"], o["lazy"], o["push"], o["average"])
            self.bpinch_at = np.array(p, dtype=float)
            idx, T, w = self.bpinch.start(self.bpinch_at)
            S.ngrab = len(idx)
            S.client.send(idx.astype(np.int32), T.astype(np.float32), w.astype(np.float32))
            self._say("Brush Pinching", "%d points picked up" % len(idx))
            return True
        if self.bpinch is None:
            return True
        if reason == R_.Active:
            q = self._view_point(origin, direction, self.bpinch_at)
            got = self.bpinch.move(q)
            if got is not None:
                idx, T, w = got
                S.ngrab = len(idx)
                S.client.send(idx.astype(np.int32), T.astype(np.float32), w.astype(np.float32))
            return True
        if reason == R_.Changed:
            S.client.send([], [])
            S.ngrab, self.bpinch, self.drag_end = 0, None, time.monotonic()
        return True

    def click_eyelet3d(self, origin, direction):
        hit = self._hit_point(origin, direction)
        if hit is None:
            self._say("No cloth there", "click the eyelets on the garment")
            return None
        i, panel, q, p = hit
        self.eyes.append({"panel": panel, "q": [float(q[0]), float(q[1])], "P": p})
        self._say("Eyelet %d" % len(self.eyes), "%s (%.0f, %.0f) mm; Enter: Finish Lacing" % (panel, q[0] * 1000, q[1] * 1000))
        self._update()
        return len(self.eyes)

    def finish_lace3d(self, ui=None):
        import garment_sculpt as gsc
        if len(self.eyes) < 2:
            self._say("Two or more eyelets", "Lacing: click the eyelets in the lace's order first")
            return None
        b, v = (ui or hou.ui).readMultiInput("Lacing", LACE_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Lacing",
                                             initial_contents=("20", "", "300", "0.15", "1.5"))
        if b != 0:
            return None
        try:
            lace = gsc.add_lace(self.node, [{"panel": e["panel"], "q": e["q"]} for e in self.eyes],
                                length=_num(v[1], 0) / 1000 if v[1].strip() else None, tighten=_num(v[0], 0), stiffness=_num(v[2], 300),
                                curvature=_num(v[3], 0.15), radius=_num(v[4], 1.5) / 1000, M=self._mesh())
        except ValueError as e:
            self._say(*str(e).split("|")[:2])
            return None
        self.eyes = []
        self._say("Lace %d" % lace["id"], "%d eyelets, %.0f mm long" % (len(lace["eyelets"]), lace["length"] * 1000))
        self._update()
        return lace

    def lace_holes3d(self, ui=None):
        import garment_shape
        import garment_sculpt as gsc
        b, v = (ui or hou.ui).readMultiInput("Lacing through Holes", ("Left pattern", "Right pattern", "Style (cross / parallel)", "Reverse (0 / 1)",
                                                                      "Tighten (%)", "Stiffness (N/m)"),
                                             buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Lacing through Holes",
                                             initial_contents=(self.selected[0] if self.selected else "", self.selected[1] if len(self.selected) > 1 else "",
                                                               "cross", "0", "20", "300"))
        if b != 0:
            return None
        pat = garment_shape.pattern_of(self.node)
        L, R = gsc.eyelets_from_holes(pat, v[0].strip()), gsc.eyelets_from_holes(pat, v[1].strip())
        if not L or not R:
            self._say("No holes", "the two patterns need hole shapes (eyelets)")
            return None
        style = "parallel" if v[2].strip().lower().startswith("p") else "cross"
        order = gsc.lace_order(L, R, style, bool(int(_num(v[3], 0))))
        lace = gsc.add_lace(self.node, order, tighten=_num(v[4], 20), stiffness=_num(v[5], 300), style=style)
        self._say("Lace %d" % lace["id"], "%s through %d eyelets" % (style, len(order)))
        return lace

    def roll_up3d(self, origin, direction, ui=None):
        import garment_sculpt as gsc
        e = self._edge_at(origin, direction)
        if e is None or e[2] > 0.05:
            self._say("No segment there", "click near a segment of the garment (a hem)")
            return None
        prim = e[0]
        panel = prim.attribValue("panel")
        line = [(v.point().position()[0], v.point().position()[1]) for v in prim.vertices()]
        b, v = (ui or hou.ui).readMultiInput("Roll Up", ROLL_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Roll Up",
                                             initial_contents=("1", "30", "outward"))
        if b != 0:
            return None
        try:
            n = gsc.roll_up(self.node, panel, line, int(_num(v[0], 1)), _num(v[1], 30) / 1000, v[2].strip().lower().startswith("i"), M=self._mesh())
        except ValueError as ex:
            self._say(*str(ex).split("|")[:2])
            return None
        self._say("Rolled up", "%s: %d points, %s x %s mm" % (panel, n, v[0], v[1]))
        self._update()
        return n

    def craft_key(self, key):
        if self.mode3d == "lace" and key in ("enter", "return"):
            self.finish_lace3d()
            return True
        if self.mode3d == "lace" and key in ("del", "delete", "backspace") and self.eyes:
            self.eyes.pop()
            self._update()
            return True
        if key in ("esc", "escape") and (self.eyes or self.cdrag is not None):
            self.eyes, self.cdrag = [], None
            self._update()
            return True
        return False

    def craft_action3d(self, item, ui=None):
        import garment_sculpt as gsc
        ui = ui or hou.ui
        modes = dict((k, m) for k, m, _ in MODES3D)
        if item in modes:
            return self.set_mode3d(modes[item])
        ask = lambda title, fields, init: ui.readMultiInput(title, fields, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title=title,
                                                            initial_contents=init)
        try:
            if item == "steamopts3d":
                o = self.steam_opts
                b, v = ask("Steam", STEAM_FIELDS, ("%g" % (o["size"] * 1000), "%g" % o["strength"], "%g" % o["focus"]))
                if b == 0:
                    o.update(size=_num(v[0], 40) / 1000, strength=_num(v[1], 0.5), focus=_num(v[2], 0.5))
                return o
            if item == "steamclear3d":
                return gsc.clear_steam(self.node)
            if item == "sculptopts3d":
                o = self.sculpt_opts
                b, v = ask("Sculpt", SCULPT_FIELDS, (o["brush"], "%g" % (o["size"] * 1000), "%g" % o["strength"], "%g" % o["focus"], "%g" % (o["depth"] * 1000),
                                                     "%d" % o["invert"], "%g" % o.get("interval", 0.25), o.get("alpha", "")))
                if b == 0:
                    word = v[0].strip().lower() or "sculpt"
                    brush = word if word in gsc.BRUSHES else next((x for x in gsc.BRUSHES if x.startswith(word)), "sculpt")
                    o.update(brush=brush, size=_num(v[1], 40) / 1000, strength=_num(v[2], 0.5), focus=_num(v[3], 0.5), depth=_num(v[4], 10) / 1000,
                             invert=bool(int(_num(v[5], 0))), interval=max(_num(v[6], 0.25) if len(v) > 6 else 0.25, 0.01),
                             alpha=(v[7].strip() if len(v) > 7 else ""))
                return o
            if item == "sculptrevert3d":
                n = gsc.revert_sculpt(self.node)
                self._say("Reverted", "%d points back" % n)
                return n
            if item == "sculptrest3d":
                idx = np.array(sorted(self.mesh_sel), dtype=np.int64) if self.mesh_sel else None
                n = gsc.update_rest(self.node, idx)
                self._say("Rest shape updated", "%d points keep their shape" % n)
                return n
            if item == "bpinchopts3d":
                o = self.pinch_opts
                b, v = ask("Brush Pinching", PINCH_FIELDS, tuple("%g" % (o[k] * (1000 if k in ("size", "lazy", "push", "average") else 1))
                                                                 for k in ("size", "strength", "focus", "lazy", "push", "average")))
                if b == 0:
                    o.update(size=_num(v[0], 40) / 1000, strength=_num(v[1], 1), focus=_num(v[2], 0.5), lazy=_num(v[3], 5) / 1000,
                             push=_num(v[4], 0) / 1000, average=_num(v[5], 30) / 1000)
                return o
            if item == "lacefinish3d":
                return self.finish_lace3d(ui)
            if item == "laceholes3d":
                return self.lace_holes3d(ui)
            if item == "laceedit3d":
                laces = gsc.load(self.node)["laces"]
                if not laces:
                    self._say("No lacing")
                    return None
                lace = laces[-1]
                b, v = ask("Edit Lacing %d" % lace["id"], ("Length (mm)", "Stiffness (N/m)", "Curvature", "Radius (mm)", "Reverse (0 / 1)", "Show (0 / 1)"),
                           ("%g" % (lace["length"] * 1000), "%g" % lace["stiffness"], "%g" % lace["curvature"], "%g" % (lace["radius"] * 1000), "0",
                            "%d" % lace.get("show", True)))
                if b != 0:
                    return None
                return gsc.set_lace(self.node, lace["id"], length=_num(v[0], 0) / 1000, stiffness=_num(v[1], 300), curvature=_num(v[2], 0.15),
                                    radius=_num(v[3], 1.5) / 1000, reverse=bool(int(_num(v[4], 0))), show=bool(int(_num(v[5], 1))))
            if item == "lacedel3d":
                return gsc.delete_lace(self.node)
            if item == "rollupsel3d":
                if not self.mesh_sel:
                    self._say("Select an area", "Pins & Tacks > Select Mesh: select the area to roll first")
                    return None
                b, v = ask("Roll Up Selected Area", ("Turns (1 - 3)", "Axis (horizontal / vertical)", "Direction (outward / inward)"),
                           ("1", "horizontal", "outward"))
                if b != 0:
                    return None
                n = gsc.roll_up_area(self.node, sorted(self.mesh_sel), int(_num(v[0], 1)), "vertical" if v[1].strip().lower().startswith("v") else "horizontal",
                                     v[2].strip().lower().startswith("i"), M=self._mesh())
                self._say("Rolled up", "%d points" % n)
                return n
            if item in ("converttrim3d", "convertacc3d"):
                if not self.selected:
                    self._say("Select a pattern", "Select/Move: click the pattern to convert first")
                    return None
                out = [gsc.convert_to_trim(self.node, p) if item == "converttrim3d" else gsc.convert_to_accessory(self.node, p) for p in list(self.selected)]
                self._say("Converted", ", ".join(self.selected))
                self.selected = []
                return out
        except ValueError as e:
            self._say(*(str(e).split("|") + [""])[:2])
            return None
        return None

    def _craft_shown(self, shown):
        for k, _, _ in CRAFT_POINTS + CRAFT_LINES:
            shown[k] = hou.Geometry()
        if self.eyes:
            g = hou.Geometry()
            g.createPoints([tuple(float(c) for c in e["P"]) for e in self.eyes])
            shown["eyelets"] = g
            if len(self.eyes) > 1:
                shown["laceline"] = _lines([[tuple(float(c) for c in e["P"]) for e in self.eyes]])
        return shown
