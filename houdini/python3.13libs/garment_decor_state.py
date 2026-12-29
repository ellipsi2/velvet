"""Wave 11B in the viewer states: Decor2D, a mixin of the pattern tool (houdini/viewer_states/garment_pattern_edit.py),
and Decor3D, a mixin of the 3D tool (garment_shape_drag.py).  Every edit is one undo step of garment_piping,
garment_pucker, garment_graphic, garment_trim (Register Topstitch) or garment_pen.

Pattern tool (tool strip; right mouse button > Piping, Puckering & Graphic):
  Piping              click on an outline where it starts, then where it ends (the same place again: all round the
                      outline, a loop).
  Edit Piping         click a piping or binding (Shift: more); press on the end of a selected one and drag: Edit Piping
                      Length (Ctrl: its start); menu: Properties, Edit Piping Length, Modify Status (Delete, Redrape,
                      Deactivate / Activate, Freeze / Unfreeze, Quad / Triangle mesh, Hide / Show All).
  Binding             click a segment or internal line where it starts, then where it ends (Shift+click: all of it).
  Segment / Free / Seamline Puckering   click a segment or internal line (Free: its start, then its end; Seamline: a
                      sewn segment: both sides of the seam).
  Edit Puckering      click a puckering (Shift: more), drag it along its line; menu: Edit Puckering (length, extend,
                      offset, both sides, flip), the styles (add, copy, assign, assign new, save / open JSON).
  Apply Graphic       click on a panel: the current graphic style there; press and drag: a box of that size.
  Transform Graphic   click a graphic (Shift: more) or drag a box round them; drag to move (Shift: 45 degrees), the
                      arrows nudge, F1: Move by Distance; the selection's gizmo: its corners scale (Ctrl: free ratio),
                      the handle above it turns it (Shift: 15 degree steps); Del deletes, Ctrl+C / Ctrl+V / Ctrl+R
                      (mirror paste); menu: Graphic Properties (size, angle, Z offset, lock, flip), Duplicate to
                      Symmetric Pattern, 2D Graphic Measurement, the order, the styles (add image, copy, replace image,
                      assign, assign new, category, face, tile, across seam, maps, normal strength -10 - 10).
  Register Topstitch  menu: a custom OBJ (Y face, origin contact, mm, at most 1000 vertices) or a texture set
                      (<name>.png with _normal / _opacity / _roughness / _displacement), Save / Open Topstitch Style.
3D tool (right mouse button > Edit 3D > Piping & 3D Pen):
  Piping / Binding (Click on Garment)  click the garment near an outline where it starts, then where it ends.
  3D Pen (Garment)    click points on the garment (Ctrl: curve point); the first point again closes it, Enter ends
                      an open line, Esc drops it.  Lines are baselines of their pattern (shown in 2D at once).
  Edit 3D Pen         press on a 3D Pen point and drag it over the cloth; Ctrl+click on the line: a point (Alt: a curve
                      point); click a line to select it; menu: Cut, Cut & Sew, Symmetric Cut, Trace / Convert, Delete.
  Styleline Editing   press on a segment or internal line and drag: it moves in 3D, the pattern follows at once; menu
                      Styleline Scale scales the picked one."""
import copy
import math
import time

import numpy as np
import hou

import garment_pattern as gp
import garment_piping as gpi
import garment_pucker as gpk
import garment_graphic as ggr

TOOLS2D = (("piping2d", "Piping", "", "Piping: click on an outline where it starts, then where it ends (the same place again: all round the outline)"),
           ("editpiping2d", "Edit Piping", "", "Edit Piping: click a piping or binding (Shift: more); drag the end of a selected one: its length (Ctrl: its start)"),
           ("binding2d", "Binding", "", "Binding: click a segment or internal line where it starts, then where it ends (Shift+click: all of it)"),
           ("pucker2d", "Segment Puckering", "", "Segment Puckering: click a segment or internal line"),
           ("freepucker2d", "Free Puckering", "", "Free Puckering: click where it starts on a line, then where it ends"),
           ("seampucker2d", "Seamline Puckering", "", "Seamline Puckering: click a sewn segment: both sides of the seam pucker"),
           ("editpucker2d", "Edit Puckering", "", "Edit Puckering: click a puckering (Shift: more), drag it along its line; menu: Edit Puckering"),
           ("graphic2d", "Apply Graphic", "", "Apply Graphic: click on a panel (press and drag: a box of that size); menu Add Graphic chooses the image"),
           ("graphicmove2d", "Transform Graphic", "", "Transform Graphic: click (Shift: more) or box, drag to move (Shift: 45 degrees), corners scale, the top handle turns; Del, Ctrl+C / V / R, F1"))
TOOLS = tuple(t[0] for t in TOOLS2D)
STATUS_ITEMS = tuple(("piping%s2d" % op, "%s Piping / Binding" % label) for op, label in
                     (("delete", "Delete"), ("redrape", "Redrape"), ("deactivate", "Deactivate"), ("activate", "Activate"), ("freeze", "Freeze"),
                      ("unfreeze", "Unfreeze"), ("quad", "Quad Mesh"), ("tri", "Triangle Mesh"), ("hide", "Hide"), ("showall", "Show All")))
MENU2D = (("pipingprops2d", "Piping / Binding Properties..."), ("pipinglength2d", "Edit Piping Length...")) + STATUS_ITEMS + (
    ("puckeredit2d", "Edit Puckering..."), ("puckerstyle2d", "Puckering Style..."), ("puckeradd2d", "Add Puckering Style"),
    ("puckercopy2d", "Copy Puckering Style"), ("puckerassign2d", "Assign Puckering Style..."), ("puckerassignnew2d", "Assign to New Puckering"),
    ("puckersave2d", "Save Puckering Style..."), ("puckeropen2d", "Open Puckering Style..."), ("puckerdel2d", "Delete Puckering"),
    ("graphicadd2d", "Add Graphic..."), ("graphicstyle2d", "Graphic Style..."), ("graphiccopy2d", "Copy Graphic Style"),
    ("graphicreplace2d", "Replace Image..."), ("graphicassign2d", "Assign Graphic Style..."), ("graphicassignnew2d", "Assign to New Graphic Style"),
    ("graphicprops2d", "Graphic Properties..."), ("graphicplace2d", "Graphic Position..."), ("graphicsym2d", "Duplicate Graphic to Symmetric Pattern"),
    ("graphicmeas2d", "2D Graphic Measurement"), ("graphicfront2d", "Bring Graphic to Front"), ("graphicback2d", "Send Graphic to Back"),
    ("graphicrevert2d", "Revert to Original Size"), ("graphicdel2d", "Delete Graphic"),
    ("stitchobj2d", "Register Topstitch (3D OBJ)..."), ("stitchtex2d", "Register Topstitch (Texture)..."),
    ("stitchsave2d", "Save Topstitch Style (.sst)..."), ("stitchopen2d", "Open Topstitch Style (.sst)..."))
LINES2D = (("piping2d", (1.0, 0.55, 0.2), 2.0, False), ("binding2d", (0.3, 0.85, 0.85), 2.0, False), ("pipinghid", (0.55, 0.55, 0.55), 1.0, True),
           ("pucker2d", (0.8, 0.45, 1.0), 2.0, False), ("puckerband", (0.8, 0.45, 1.0), 1.0, True), ("graphic2d", (0.95, 0.95, 0.95), 1.0, False),
           ("graphicsel", (1.0, 0.95, 0.2), 2.0, False), ("decsel", (1.0, 0.95, 0.2), 3.0, False), ("graphicmeas", (0.75, 0.4, 1.0), 1.0, True))
PIPING_FIELDS = ("Name", "Width (mm, 1 - 15)", "Particle Distance (mm, 1 - 5)", "Start Cap (0 / 1)", "End Cap (0 / 1)", "Fabric", "Hide (0 / 1)",
                 "Mesh (quad / tri)")
BINDING_FIELDS = ("Name", "Type (under / over / both)", "Width (mm, 1 - 50)", "Length (%, 50 - 200)", "Particle Distance (mm, 4 - 20)", "Fabric",
                  "Strength", "Hide (0 / 1)")
PUCKER_FIELDS = ("Length (mm, from its start)", "Move (mm along the line)", "Extend (0 / 1)", "Offset (mm)", "Placement Both Sides (0 / 1)", "Flip (0 / 1)",
                 "Style")
PSTYLE_FIELDS = ("Name", "Material (cotton / denim / leather / nylon / polyester)", "Wrinkle Width (mm)", "Depth (mm)", "Spacing (mm)", "Strength (0 - 5)",
                 "Density (%)", "Intensity (%)", "Shadow Intensity (0 - 1)", "Shadow Brightness (0 - 1)", "Desaturation (0 - 1)", "Texture", "Normal Map")
GSTYLE_FIELDS = ("Name", "Category (embroidery / logo / print / washing)", "Face (front / back / both)", "Tile (none / x / y / pattern)",
                 "Across Seam (0 / 1)", "Normal Map", "Normal Strength (-10 - 10)", "Roughness Map", "Roughness (empty: the fabric's)", "Opacity Map",
                 "Opacity (0 - 1)", "Thickness (mm)")
GPROP_FIELDS = ("Width (mm)", "Height (mm)", "Angle (deg)", "Z Offset (mm)", "Lock (0 / 1)", "Flip (0 / 1)")
ROT_HANDLE = 25.0                                        # pixels the rotate handle sits above a selected graphic's box


def _num(text, default):
    try:
        return float(str(text).strip())
    except (TypeError, ValueError):
        return default


def _flag(text, default=False):
    t = str(text).strip().lower()
    return default if not t else t in ("1", "on", "yes", "true")


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        if len(pts) < 2:
            continue
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([(float(q[0]), float(q[1]), float(q[2]) if len(q) > 2 else 0.0) for q in pts]):
            poly.addVertex(p)
    return g


class Decor2D(object):
    def _decor_init(self):
        self.dec_sel = {"piping": set(), "binding": set(), "pucker": set(), "graphic": set()}
        self.dec_first, self.dec_drag, self.dec_clip = None, None, None
        self.graphic_style = None                          # the style Apply Graphic lays

    def _decor_reset(self):
        self.dec_first, self.dec_drag = None, None

    def _dec_edit(self, label, fn):
        """fn(self.panels, counter) committed as one undo step.  -> its result, None when refused."""
        counter = [self.nextid]
        before = copy.deepcopy(self.panels)
        try:
            out = fn(self.panels, counter)
        except ValueError as e:
            self.panels = before
            a, _, b = str(e).partition("|")
            self._say(a, b or a)
            return None
        self.nextid = counter[0]
        self._commit(label)
        return out

    def _dec_node(self, fn):
        """A node-level edit (styles): the tool's panels written first, read back after.  -> its result or None."""
        self._commit()
        try:
            out = fn()
        except ValueError as e:
            a, _, b = str(e).partition("|")
            self._say(a, b or a)
            return None
        self._load()
        self._redraw()
        return out

    # ---- Piping and Binding
    def _m_piping2d(self, reason, pos, shift, ctrl, screen):
        return self._two_clicks("piping", reason, pos, shift)

    def _m_binding2d(self, reason, pos, shift, ctrl, screen):
        return self._two_clicks("binding", reason, pos, shift)

    def _two_clicks(self, kind, reason, pos, shift):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click on %s" % ("an outline" if kind == "piping" else "a segment or an internal line"))
            return True
        if kind == "binding" and (shift or e[4]):
            return self.make_binding(e[1], (0.0, 1.0)) is not None
        if self.dec_first is None or self.dec_first[0] != kind:
            self.dec_first = (kind, e, pos)
            self._say("Start", "now click where the %s ends (the same place again: all round)" % kind)
            return True
        first, self.dec_first = self.dec_first[1:], None
        if math.hypot(pos[0] - first[1][0], pos[1] - first[1][1]) <= self._radius() and not first[0][4]:
            return self.make_loop(kind, self.panels[first[0][0]]["name"]) is not None
        return self.make_between(kind, (first[0][1], first[0][3]), (e[1], e[3])) is not None

    def make_between(self, kind, a, b):
        """A piping / binding from (edge, t) a to (edge, t) b (one edge, or along the outline).  -> it."""
        def fn(P, c):
            oa = gp.edge_owner(P, a[0])
            if a[0] == b[0] or (oa is not None and oa[1] is not None):
                return gpi.add(P, c, kind, [a[0]], (min(a[1], b[1]), max(a[1], b[1])))
            edges, rng = gpi.chain_between(P, a, b)
            return gpi.add(P, c, kind, edges, rng)
        o = self._dec_edit("Create " + gpi.LABEL[kind], fn)
        if o is not None:
            self.dec_sel[kind] = {o[gpi.ID[kind]]}
            self._say("%s %d" % (gpi.LABEL[kind], o[gpi.ID[kind]]), "%.1f mm over %d segment(s)" % (gpi.line_length(self.panels, o) * 1000, len(o["edges"])))
        return o

    def make_loop(self, kind, panel):
        o = self._dec_edit("Create %s (Loop)" % gpi.LABEL[kind], lambda P, c: gpi.add_loop(P, c, kind, panel))
        if o is not None:
            self.dec_sel[kind] = {o[gpi.ID[kind]]}
            self._say("%s %d" % (gpi.LABEL[kind], o[gpi.ID[kind]]), "all round %s" % panel)
        return o

    def make_binding(self, eid, rng):
        o = self._dec_edit("Create Binding", lambda P, c: gpi.add(P, c, "binding", [eid], rng))
        if o is not None:
            self.dec_sel["binding"] = {o["nid"]}
            self._say("Binding %d" % o["nid"], "on segment %d" % eid)
        return o

    def _piping_hit(self, pos):
        best = None
        for kind in ("piping", "binding"):
            h = gpi.at(self.panels, kind, pos, self._radius())
            if h is not None and (best is None or h[2] < best[2]):
                best = (kind, h[1][gpi.ID[kind]], h[2])
        return best

    def _m_editpiping2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason == R.Start:
            for kind in ("piping", "binding"):          # the end of a selected one: Edit Piping Length
                for oid in self.dec_sel[kind]:
                    p, o = gpi.find(self.panels, kind, oid)
                    if o is None or o.get("loop"):
                        continue
                    line = gpi.chain_line(self.panels, o)[2]
                    end = line[0] if ctrl else line[-1]
                    if math.hypot(pos[0] - end[0], pos[1] - end[1]) <= self._radius():
                        self.dec_drag = {"kind": kind, "id": oid, "end": "start" if ctrl else "end"}
                        return True
        if reason in (R.Start, R.Picked):
            h = self._piping_hit(pos)
            if h is None:
                if not shift:
                    self.dec_sel["piping"], self.dec_sel["binding"] = set(), set()
                self._redraw()
                return True
            if not shift:
                self.dec_sel["piping"], self.dec_sel["binding"] = set(), set()
            self.dec_sel[h[0]] ^= {h[1]} if shift else set()
            if not shift:
                self.dec_sel[h[0]] = {h[1]}
            p, o = gpi.find(self.panels, h[0], h[1])
            self._say("%s %d" % (gpi.LABEL[h[0]], h[1]), "%s, %.1f mm%s" % (o["name"], gpi.line_length(self.panels, o) * 1000,
                                                                             ", hidden" if o.get("hide") else ""))
            self._redraw()
            return True
        if self.dec_drag is not None and reason == R.Active:
            self.dec_drag["to"] = pos
            self._redraw()
            return True
        if self.dec_drag is not None and reason == R.Changed:
            d, self.dec_drag = self.dec_drag, None
            o = self._dec_edit("Edit Piping Length", lambda P, c: gpi.edit_length(P, d["kind"], d["id"], drag_to=pos, end=d["end"]))
            if o is not None:
                self._say("Length %.1f mm" % (gpi.line_length(self.panels, o) * 1000))
            return True
        return reason != R.Located

    # ---- Puckering
    def _m_pucker2d(self, reason, pos, shift, ctrl, screen):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click a segment or an internal line")
            return True
        return self.make_pucker([e[1]], (0.0, 1.0)) is not None

    def _m_freepucker2d(self, reason, pos, shift, ctrl, screen):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click a segment or an internal line")
            return True
        if self.dec_first is None or self.dec_first[0] != "pucker":
            self.dec_first = ("pucker", e)
            self._say("Start", "now click where the puckering ends")
            return True
        first, self.dec_first = self.dec_first[1], None
        if first[1] != e[1]:
            self._say("One line", "a Free Puckering starts and ends on one segment or line")
            return True
        return self.make_pucker([e[1]], (min(first[3], e[3]), max(first[3], e[3])), "free") is not None

    def make_pucker(self, edges, rng, kind=None):
        o = self._dec_edit("Puckering", lambda P, c: gpk.add(P, c, edges, rng, kind))
        if o is not None:
            self.dec_sel["pucker"] = {o["kid"]}
            self._say("Puckering %d" % o["kid"], "%s on %s, style %s" % (o["kind"], edges, o["style"]))
        return o

    def _m_seampucker2d(self, reason, pos, shift, ctrl, screen):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click a sewn segment")
            return True
        return self.seam_pucker(e[1], e[3]) is not None

    def seam_pucker(self, eid, t=0.5):
        sew = gp.downstream(self.node) if self.node is not None else None
        row = None
        for r in gp.seam_rows(sew) if sew is not None else ():
            for e, rng in ((r["a"], r["ra"]), (r["b"], r["rb"])):
                if e == eid and rng[0] - 1e-6 <= t <= rng[1] + 1e-6:
                    row = r
        if row is None:
            self._say("Not sewn", "segment %d is not sewn there (Garment Sew)" % eid)
            return None
        out = self._dec_edit("Seamline Puckering", lambda P, c: gpk.seamline(P, c, row))
        if out is not None:
            self.dec_sel["pucker"] = {out[0]["kid"], out[1]["kid"]}
            self._say("Seamline Puckering", "puckerings %d and %d" % (out[0]["kid"], out[1]["kid"]))
        return out

    def _m_editpucker2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason in (R.Start, R.Picked):
            h = gpk.at(self.panels, pos, self._radius())
            if h is None:
                if not shift:
                    self.dec_sel["pucker"] = set()
                self._redraw()
                return True
            kid = h[1]["kid"]
            if shift:
                self.dec_sel["pucker"] ^= {kid}
            elif kid not in self.dec_sel["pucker"] or reason == R.Picked:
                self.dec_sel["pucker"] = {kid}
            if reason == R.Start:
                self.dec_drag = {"kind": "pucker", "id": kid, "start": pos}
            self._redraw()
            return True
        if self.dec_drag is not None and self.dec_drag.get("kind") == "pucker":
            if reason == R.Changed:
                d, self.dec_drag = self.dec_drag, None
                p, o = gpk.find(self.panels, d["id"])
                import garment_trim as gt
                line = gt._chain(self.panels, o["edges"])[2]
                import garment_fabric as gf
                s0 = float(gf._arc_param(np.asarray(d["start"], dtype=float)[None], line)[0])
                s1 = float(gf._arc_param(np.asarray(pos, dtype=float)[None], line)[0])
                if abs(s1 - s0) > self._radius(2):
                    self.edit_pucker(d["id"], move=s1 - s0)
            return True
        return reason != R.Located

    def edit_pucker(self, kid, **kw):
        o = self._dec_edit("Edit Puckering", lambda P, c: gpk.edit(P, kid, **kw))
        if o is not None:
            self._say("Puckering %d" % kid, "%.0f - %.0f %%, offset %.1f mm%s%s" % (o["range"][0] * 100, o["range"][1] * 100, o["offset"] * 1000,
                                                                                ", both sides" if o["both"] else "", ", flipped" if o["flip"] else ""))
        return o

    # ---- Graphics
    def _m_graphic2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason == R.Start:
            self.dec_drag = {"kind": "gbox", "a": pos}
            return True
        if reason == R.Active and self.dec_drag and self.dec_drag.get("kind") == "gbox":
            a = self.dec_drag["a"]
            self.preview = [[a, (pos[0], a[1]), pos, (a[0], pos[1]), a]]
            self._redraw()
            return True
        if reason in (R.Changed, R.Picked):
            d, self.dec_drag, self.preview = self.dec_drag, None, []
            a = d["a"] if d else pos
            w, h = abs(pos[0] - a[0]), abs(pos[1] - a[1])
            c = ((a[0] + pos[0]) / 2, (a[1] + pos[1]) / 2)
            if max(w, h) < self._radius(3):
                return self.apply_graphic(pos) is not None
            return self.apply_graphic(c, (w, h)) is not None
        return True

    def apply_graphic(self, pos, size=None, outline=None):
        rows = ggr.load_styles(self.node)
        if not rows:
            self._say("No graphic", "menu Add Graphic... first: an image")
            return None
        style = next((r for r in rows if r["name"] == self.graphic_style), rows[-1])
        pi = self._hit_panel(pos)
        if pi is None:
            self._say("Not on a panel", "click on a panel")
            return None
        g = self._dec_edit("Apply Graphic", lambda P, c: ggr.apply_graphic(P, c, style, self.panels[pi]["name"], pos, size, outline=outline))
        if g is not None:
            self.dec_sel["graphic"] = {g["gid"]}
            self._say("Graphic %d" % g["gid"], "%s on %s, %.0f x %.0f mm" % (style["name"], self.panels[pi]["name"], g["size"][0] * 1000, g["size"][1] * 1000))
        return g

    def _graphic_handles(self):
        """(corners of the selection's box, rotate handle) in pattern space, or None."""
        gs = [ggr.find(self.panels, gid)[1] for gid in self.dec_sel["graphic"]]
        gs = [g for g in gs if g is not None]
        if not gs:
            return None
        C = np.array([c for g in gs for c in ggr.corners(g)])
        lo, hi = C.min(0), C.max(0)
        box = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
        return box, ((lo[0] + hi[0]) / 2, hi[1] + self._radius(ROT_HANDLE))

    def _m_graphicmove2d(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return False
        if reason == R.Start:
            hd = self._graphic_handles()
            if hd is not None:
                box, rot = hd
                if math.hypot(pos[0] - rot[0], pos[1] - rot[1]) <= self._radius():
                    c = np.mean(box, axis=0)
                    self.dec_drag = {"kind": "grot", "c": tuple(c), "a0": math.atan2(pos[1] - c[1], pos[0] - c[0]), "start": pos}
                    return True
                for k, q in enumerate(box):
                    if math.hypot(pos[0] - q[0], pos[1] - q[1]) <= self._radius():
                        self.dec_drag = {"kind": "gscale", "pivot": box[(k + 2) % 4], "start": pos}
                        return True
            p, g = ggr.at(self.panels, pos)
            if g is None:
                self.dec_drag = {"kind": "gboxsel", "a": pos}
                if not shift:
                    self.dec_sel["graphic"] = set()
                self._redraw()
                return True
            if shift:
                self.dec_sel["graphic"] |= {g["gid"]}
            elif g["gid"] not in self.dec_sel["graphic"]:
                self.dec_sel["graphic"] = {g["gid"]}
            self.dec_drag = {"kind": "gmove", "start": pos}
            self._redraw()
            return True
        if reason == R.Picked:
            p, g = ggr.at(self.panels, pos)
            if g is None:
                if not shift:
                    self.dec_sel["graphic"] = set()
            elif shift:
                self.dec_sel["graphic"] ^= {g["gid"]}
            else:
                self.dec_sel["graphic"] = {g["gid"]}
                self._say("Graphic %d" % g["gid"], "%s, %.0f x %.0f mm, %.0f deg%s" % (g["style"], g["size"][0] * 1000, g["size"][1] * 1000, g["angle"],
                                                                                    ", locked" if g.get("lock") else ""))
            self._redraw()
            return True
        d = self.dec_drag
        if d is None:
            return False
        if reason == R.Active:
            d["to"] = pos
            if d["kind"] == "gboxsel":
                a = d["a"]
                self.preview = [[a, (pos[0], a[1]), pos, (a[0], pos[1]), a]]
            self._redraw()
            return True
        if reason == R.Changed:
            self.dec_drag, self.preview = None, []
            ids = sorted(self.dec_sel["graphic"])
            if d["kind"] == "gboxsel":
                got = ggr.in_box(self.panels, (d["a"][0], d["a"][1], pos[0], pos[1]))
                self.dec_sel["graphic"] |= set(got)
                self._say("%d graphics" % len(self.dec_sel["graphic"]))
            elif d["kind"] == "gmove":
                dx, dy = pos[0] - d["start"][0], pos[1] - d["start"][1]
                if shift:
                    dx, dy = ggr.snap45(dx, dy)
                if math.hypot(dx, dy) > self._radius(2):
                    self.move_graphics(ids, dx, dy)
            elif d["kind"] == "grot":
                ang = math.degrees(math.atan2(pos[1] - d["c"][1], pos[0] - d["c"][0]) - d["a0"])
                if shift:
                    ang = round(ang / 15.0) * 15.0
                self._dec_edit("Rotate Graphic", lambda P, c: ggr.transform(P, ids, rotate=ang, pivot=d["c"]))
            elif d["kind"] == "gscale":
                pv = d["pivot"]
                sx = abs(pos[0] - pv[0]) / max(abs(d["start"][0] - pv[0]), 1e-9)
                sy = abs(pos[1] - pv[1]) / max(abs(d["start"][1] - pv[1]), 1e-9)
                self._dec_edit("Scale Graphic", lambda P, c: ggr.transform(P, ids, scale=(sx, sy) if ctrl else max(sx, sy), pivot=pv, keep_ratio=not ctrl))
            self._redraw()
            return True
        return True

    def move_graphics(self, ids, dx, dy):
        out = self._dec_edit("Move Graphic", lambda P, c: ggr.transform(P, ids, move=(dx, dy)))
        if out is not None:
            self._say("Moved %d" % len(out), "%.1f, %.1f mm" % (dx * 1000, dy * 1000))
        return out

    # ---- keys
    def _decor_key(self, key):
        if self.tool == "graphicmove2d" and self.dec_sel["graphic"]:
            ids = sorted(self.dec_sel["graphic"])
            arrows = {"uparrow": (0, 1), "downarrow": (0, -1), "leftarrow": (-1, 0), "rightarrow": (1, 0)}
            if key in ("del", "delete", "backspace"):
                n = self._dec_edit("Delete Graphic", lambda P, c: ggr.delete(P, ids))
                self.dec_sel["graphic"] = set()
                self._say("Deleted %s" % n)
                return True
            if key == "ctrl+c":
                self.dec_clip = ggr.copy_graphics(self.panels, ids)
                self._say("Copied %d" % len(self.dec_clip))
                return True
            if key in arrows:
                step = 0.001
                self.move_graphics(ids, arrows[key][0] * step, arrows[key][1] * step)
                return True
            if key == "f1":
                b, v = hou.ui.readMultiInput("Move by Distance", ("X (mm)", "Y (mm)"), buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                             initial_contents=("0", "0"))
                if b == 0:
                    self.move_graphics(ids, _num(v[0], 0) / 1000, _num(v[1], 0) / 1000)
                return True
        if self.tool in ("graphicmove2d", "graphic2d") and key in ("ctrl+v", "ctrl+r") and self.dec_clip and self.pointer is not None:
            pi = self._hit_panel(self.pointer)
            if pi is None:
                self._say("Not on a panel", "point at the panel to paste on")
                return True
            out = self._dec_edit("Paste Graphic", lambda P, c: ggr.paste(P, c, self.dec_clip, self.panels[pi]["name"], self.pointer, key == "ctrl+r"))
            if out:
                self.dec_sel["graphic"] = {g["gid"] for g in out}
            return True
        if self.tool == "editpiping2d" and key in ("del", "delete", "backspace"):
            self.decor2d("pipingdelete2d")
            return True
        if self.tool == "editpucker2d" and key in ("del", "delete", "backspace"):
            self.decor2d("puckerdel2d")
            return True
        if key in ("esc", "escape") and (self.dec_first is not None or self.dec_drag is not None):
            self.dec_first, self.dec_drag, self.preview = None, None, []
            self._redraw()
            return True
        return False

    # ---- menu
    def decor2d(self, item, ui=None):
        """An item of the Piping, Puckering & Graphic menu.  -> what it did, None when nothing."""
        ui = ui or hou.ui
        if self.node is None:
            return None
        ask = lambda title, fields, init: ui.readMultiInput(title, fields, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title=title,
                                                            initial_contents=tuple(init))
        pip = sorted(self.dec_sel["piping"]); bnd = sorted(self.dec_sel["binding"])
        puck = sorted(self.dec_sel["pucker"]); gra = sorted(self.dec_sel["graphic"])
        ops = {k: k[len("piping"):-2] for k, _ in STATUS_ITEMS}
        if item in ops:
            if not pip and not bnd and ops[item] != "showall":
                return self._say("Select a piping", "Edit Piping: click a piping or binding first") and None
            done = []
            for kind, ids in (("piping", pip), ("binding", bnd)):
                if ids or ops[item] == "showall":
                    got = self._dec_edit("Modify %s Status" % gpi.LABEL[kind], lambda P, c, kind=kind, ids=ids: gpi.status(P, kind, ids, ops[item]))
                    done += got or []
            if ops[item] == "delete":
                self.dec_sel["piping"], self.dec_sel["binding"] = set(), set()
            self._say(dict(MENU2D)[item], "%d" % len(done))
            return done
        if item == "pipingprops2d":
            if pip:
                p, o = gpi.find(self.panels, "piping", pip[0])
                b, v = ask("Piping Property", PIPING_FIELDS, (o["name"], "%g" % (o["width"] * 1000), "%g" % (o["pdist"] * 1000), "%d" % o["caps"][0],
                                                              "%d" % o["caps"][1], o["fabric"], "%d" % o["hide"], o["mesh"]))
                if b != 0:
                    return None
                return self._dec_edit("Piping Property", lambda P, c: gpi.set_props(P, "piping", pip, name=v[0].strip() or o["name"], width=_num(v[1], 5) / 1000,
                                                                                    pdist=_num(v[2], 2) / 1000, caps=[_flag(v[3], True), _flag(v[4], True)],
                                                                                    fabric=v[5].strip(), hide=_flag(v[6]),
                                                                                    mesh="tri" if v[7].strip().lower().startswith("t") else "quad"))
            if bnd:
                p, o = gpi.find(self.panels, "binding", bnd[0])
                b, v = ask("Binding Property", BINDING_FIELDS, (o["name"], o["type"], "%g" % (o["width"] * 1000), "%g" % o["length"], "%g" % (o["pdist"] * 1000),
                                                                o["fabric"], "%g" % o["strength"], "%d" % o["hide"]))
                if b != 0:
                    return None
                typ = next((t for t in gpi.TYPES if t.startswith(v[1].strip().lower() or "b")), "both")
                return self._dec_edit("Binding Property", lambda P, c: gpi.set_props(P, "binding", bnd, name=v[0].strip() or o["name"], type=typ,
                                                                                     width=_num(v[2], 10) / 1000, length=_num(v[3], 100), pdist=_num(v[4], 5) / 1000,
                                                                                     fabric=v[5].strip(), strength=_num(v[6], 10), hide=_flag(v[7])))
            return self._say("Select a piping", "Edit Piping: click a piping or binding first") and None
        if item == "pipinglength2d":
            kind, ids = ("piping", pip) if pip else ("binding", bnd)
            if not ids:
                return self._say("Select a piping", "Edit Piping: click a piping or binding first") and None
            p, o = gpi.find(self.panels, kind, ids[0])
            b, v = ask("Edit Piping Length", ("Length (mm)", "From (start / end)"), ("%.1f" % (gpi.line_length(self.panels, o) * 1000), "start"))
            if b != 0:
                return None
            return self._dec_edit("Edit Piping Length", lambda P, c: gpi.edit_length(P, kind, ids[0], length=_num(v[0], 100) / 1000,
                                                                                     end="start" if v[1].strip().lower().startswith("e") else "end"))
        # puckering
        if item == "puckeredit2d":
            if not puck:
                return self._say("Select a puckering", "Edit Puckering: click one first") and None
            p, o = gpk.find(self.panels, puck[0])
            b, v = ask("Edit Puckering", PUCKER_FIELDS, ("", "0", "%d" % o["extend"], "%g" % (o["offset"] * 1000), "%d" % o["both"], "%d" % o["flip"], o["style"]))
            if b != 0:
                return None
            out = None
            for kid in puck:
                out = self.edit_pucker(kid, length=_num(v[0], 0) / 1000 if v[0].strip() else None, move=_num(v[1], 0) / 1000 or None, extend=_flag(v[2]),
                                       offset=_num(v[3], 0) / 1000, both=_flag(v[4]), flip=_flag(v[5]), style=v[6].strip() or None)
            return out
        if item == "puckerstyle2d":
            rows = gpk.load_styles(self.node)
            name = gpk.find(self.panels, puck[0])[1]["style"] if puck else rows[-1]["name"]
            s = gpk.style_of(rows, name)
            b, v = ask("Puckering Style: " + name, PSTYLE_FIELDS, (s["name"], s["material"], "%g" % (s["width"] * 1000), "%g" % (s["depth"] * 1000),
                                                                  "%g" % (s["spacing"] * 1000), "%g" % s["strength"], "%g" % s["density"], "%g" % s["intensity"],
                                                                  "%g" % s["shadowintensity"], "%g" % s["shadowbrightness"], "%g" % s["desaturation"],
                                                                  s["texture"], s["normalmap"]))
            if b != 0:
                return None
            vals = {"width": _num(v[2], 8) / 1000, "depth": _num(v[3], 0.6) / 1000, "spacing": _num(v[4], 5) / 1000, "strength": _num(v[5], 1),
                    "density": _num(v[6], 100), "intensity": _num(v[7], 100), "shadowintensity": _num(v[8], 0.5), "shadowbrightness": _num(v[9], 0.3),
                    "desaturation": _num(v[10], 0), "texture": v[11].strip(), "normalmap": v[12].strip()}
            if v[1].strip() and v[1].strip() != s["material"]:
                vals = {"material": v[1].strip().lower()}
            if name != gpk.DEFAULT_NAME and v[0].strip() and v[0].strip() != name:
                vals["name"] = v[0].strip()
            return self._dec_node(lambda: gpk.set_style(self.node, name, **vals))
        if item == "puckeradd2d":
            n = self._dec_node(lambda: gpk.add_style(self.node))
            self._say("Puckering style %s" % n)
            return n
        if item == "puckercopy2d":
            rows = gpk.load_styles(self.node)
            name = gpk.find(self.panels, puck[0])[1]["style"] if puck else rows[-1]["name"]
            return self._dec_node(lambda: gpk.copy_style(self.node, name))
        if item == "puckerassign2d":
            if not puck:
                return self._say("Select a puckering", "Edit Puckering: click one first") and None
            names = [r["name"] for r in gpk.load_styles(self.node)]
            k = ui.selectFromList(names, exclusive=True, title="Assign Puckering Style")
            if not k:
                return None
            return self._dec_edit("Assign Puckering Style", lambda P, c: gpk.assign(P, puck, names[k[0]]))
        if item == "puckerassignnew2d":
            if not puck:
                return self._say("Select a puckering", "Edit Puckering: click one first") and None
            return self._dec_node(lambda: gpk.assign_new(self.node, puck))
        if item in ("puckersave2d", "puckeropen2d"):
            path = ui.selectFile(title="Puckering Style (JSON)", pattern="*.json", chooser_mode=hou.fileChooserMode.Write if item == "puckersave2d" else hou.fileChooserMode.Read)
            if not path:
                return None
            path = hou.text.expandString(path)
            return self._dec_node(lambda: gpk.save_styles(self.node, path) if item == "puckersave2d" else gpk.open_styles(self.node, path))
        if item == "puckerdel2d":
            n = self._dec_edit("Delete Puckering", lambda P, c: gpk.delete(P, puck))
            self.dec_sel["pucker"] = set()
            return n
        # graphics
        if item == "graphicadd2d":
            path = ui.selectFile(title="Add Graphic", pattern="*.png *.jpg *.jpeg *.tga *.tif", chooser_mode=hou.fileChooserMode.Read)
            if not path:
                return None
            b, v = ask("Add Graphic", ("Category (embroidery / logo / print / washing)", "Width (mm)"), ("print", "100"))
            if b != 0:
                return None
            cat = next((c for c in ggr.CATEGORIES if c.startswith(v[0].strip().lower() or "p")), "print")
            s = self._dec_node(lambda: ggr.add_style(self.node, hou.text.expandString(path), category=cat, width=_num(v[1], 100) / 1000))
            if s is not None:
                self.graphic_style = s["name"]
                self._say("Graphic %s" % s["name"], "Apply Graphic: click on a panel")
            return s
        rows = ggr.load_styles(self.node)
        cur = (ggr.find(self.panels, gra[0])[1] or {}).get("style") if gra else self.graphic_style
        if item in ("graphicstyle2d", "graphiccopy2d", "graphicreplace2d") and not cur:
            return self._say("No graphic style", "Add Graphic... first, or select a graphic") and None
        if item == "graphicstyle2d":
            s = ggr.style_of(rows, cur)
            b, v = ask("Graphic Style: " + cur, GSTYLE_FIELDS, (s["name"], s["category"], s["face"], s["tile"], "%d" % s["acrossseam"], s["normalmap"],
                                                               "%g" % s["normalstrength"], s["roughnessmap"], "" if s["roughness"] is None else "%g" % s["roughness"],
                                                               s["opacitymap"], "%g" % s["opacity"], "%g" % (s["thickness"] * 1000)))
            if b != 0:
                return None
            vals = {"category": next((c for c in ggr.CATEGORIES if c.startswith(v[1].strip().lower() or "p")), s["category"]),
                    "face": next((c for c in ggr.FACES if c.startswith(v[2].strip().lower() or "f")), s["face"]),
                    "tile": next((c for c in ggr.TILES if c.startswith(v[3].strip().lower() or "n")), s["tile"]), "acrossseam": _flag(v[4]),
                    "normalmap": v[5].strip(), "normalstrength": _num(v[6], 1), "roughnessmap": v[7].strip(),
                    "roughness": _num(v[8], None) if v[8].strip() else None, "opacitymap": v[9].strip(), "opacity": _num(v[10], 1),
                    "thickness": _num(v[11], 0) / 1000}
            if v[0].strip() and v[0].strip() != cur:
                vals["name"] = v[0].strip()
            got = self._dec_node(lambda: ggr.set_style(self.node, cur, **vals))
            if got is not None:
                self.graphic_style = got["name"]
            return got
        if item == "graphiccopy2d":
            got = self._dec_node(lambda: ggr.copy_style(self.node, cur))
            if got is not None:
                self.graphic_style = got["name"]
            return got
        if item == "graphicreplace2d":
            path = ui.selectFile(title="Replace Image", pattern="*.png *.jpg *.jpeg *.tga *.tif", chooser_mode=hou.fileChooserMode.Read)
            return self._dec_node(lambda: ggr.replace_image(self.node, cur, hou.text.expandString(path))) if path else None
        if item == "graphicassign2d":
            names = [r["name"] for r in rows]
            if not names:
                return None
            k = ui.selectFromList(names, exclusive=True, title="Graphic Style")
            if not k:
                return None
            self.graphic_style = names[k[0]]               # Apply Graphic's style; the selected graphics take it
            return self._dec_edit("Assign Graphic Style", lambda P, c: ggr.set_props(P, gra, style=names[k[0]])) if gra else self.graphic_style
        if not gra and item.startswith("graphic"):
            return self._say("Select a graphic", "Transform Graphic: click a graphic first") and None
        if item == "graphicassignnew2d":
            return self._dec_node(lambda: ggr.assign_new(self.node, gra))
        if item == "graphicprops2d":
            g = ggr.find(self.panels, gra[0])[1]
            b, v = ask("Graphic Properties", GPROP_FIELDS, ("%g" % (g["size"][0] * 1000), "%g" % (g["size"][1] * 1000), "%g" % g["angle"], "%g" % (g["zoff"] * 1000),
                                                          "%d" % g["lock"], "%d" % g["flip"]))
            if b != 0:
                return None

            def fn(P, c):
                for gid in gra:
                    x = ggr.find(P, gid)[1]
                    x["size"] = [max(_num(v[0], 100), 1) / 1000, max(_num(v[1], 100), 1) / 1000]
                    x["angle"] = _num(v[2], 0) % 360.0
                    x["zoff"] = max(_num(v[3], 0.3), 0) / 1000
                    x["lock"], x["flip"] = _flag(v[4]), _flag(v[5])
                return gra
            return self._dec_edit("Graphic Properties", fn)
        if item == "graphicplace2d":
            d = ggr.distances(self.panels, gra[0], "outline")
            b, v = ask("Graphic Position (to the outline)", ("Left (mm)", "Right (mm)", "Up (mm)", "Down (mm)", "From (outline / center)"),
                       tuple("%.1f" % (d[k][0] * 1000) if k in d else "" for k in "LRUD") + ("outline",))
            if b != 0:
                return None
            want = {k: _num(x, 0) / 1000 for k, x, old in zip("LRUD", v[:4], ("%.1f" % (d[k][0] * 1000) if k in d else "" for k in "LRUD")) if x.strip() and x.strip() != old}
            mode = "center" if v[4].strip().lower().startswith("c") else "outline"
            return self._dec_edit("Graphic Position", lambda P, c: ggr.place_by(P, gra[0], want, mode))
        if item == "graphicsym2d":
            out = self._dec_edit("Duplicate to Symmetric Pattern", lambda P, c: ggr.duplicate_symmetric(P, c, gra))
            if out:
                self._say("Duplicated %d" % len(out), ", ".join("graphic %d" % g["gid"] for g in out))
            return out
        if item == "graphicmeas2d":
            g = ggr.find(self.panels, gra[0])[1]
            on = None if g.get("meas") else {"outline": "LRUD"}
            return self._dec_edit("2D Graphic Measurement", lambda P, c: ggr.set_props(P, gra, meas=on))
        if item in ("graphicfront2d", "graphicback2d"):
            return self._dec_edit("Graphic Order", lambda P, c: ggr.order(P, gra[0], "front" if item == "graphicfront2d" else "back"))
        if item == "graphicrevert2d":
            return self._dec_edit("Revert to Original Size", lambda P, c: ggr.revert_size(P, gra, rows))
        if item == "graphicdel2d":
            n = self._dec_edit("Delete Graphic", lambda P, c: ggr.delete(P, gra))
            self.dec_sel["graphic"] = set()
            return n
        # Register Topstitch
        if item in ("stitchobj2d", "stitchtex2d", "stitchsave2d", "stitchopen2d"):
            import garment_trim as gt
            style = (getattr(self, "trim_style", None) or gt.DEFAULT)["stitch"]
            pat = {"stitchobj2d": "*.obj", "stitchtex2d": "*.png *.jpg *.tga", "stitchsave2d": "*.sst", "stitchopen2d": "*.sst"}[item]
            path = ui.selectFile(title=dict(MENU2D)[item], pattern=pat,
                                 chooser_mode=hou.fileChooserMode.Write if item == "stitchsave2d" else hou.fileChooserMode.Read)
            if not path:
                return None
            path = hou.text.expandString(path)
            if item == "stitchopen2d":
                return self._dec_node(lambda: gt.open_stitch_style(self.node, path))
            if item == "stitchsave2d":
                return self._dec_node(lambda: gt.save_stitch_style(self.node, style, path))
            if style == gt.DEFAULT["stitch"]:
                style = self._dec_node(lambda: gt.add_style(self.node, "stitch", "Custom Topstitch"))
                if style is None:
                    return None
            fn = gt.register_stitch_obj if item == "stitchobj2d" else gt.register_stitch_texture
            got = self._dec_node(lambda: fn(self.node, style, path))
            if got is not None:
                self._say("Registered", "%s: %s" % (style, path))
            return got
        return None

    # ---- drawing
    def _decor_geos(self):
        out = {k: hou.Geometry() for k, _, _, _ in LINES2D}
        if self.node is None:
            return out
        if self._disp("showpiping"):
            pl = gpi.lines2d(self.panels)
            out["piping2d"], out["binding2d"], out["pipinghid"] = _lines(pl["piping"]), _lines(pl["binding"]), _lines(pl["hidden"])
        sel = []
        for kind in ("piping", "binding"):
            for oid in self.dec_sel[kind]:
                p, o = gpi.find(self.panels, kind, oid)
                if o is not None:
                    try:
                        sel.append(gpi.chain_line(self.panels, o)[2])
                    except ValueError:
                        pass
        if self.dec_drag and self.dec_drag.get("to") is not None and self.dec_drag.get("kind") in ("piping", "binding"):
            sel.append([self.dec_drag["to"], self.dec_drag["to"]])
        if self._disp("showpucker") and any(p.get("puckers") for p in self.panels):
            pl = gpk.lines2d(self.panels, self.node)
            out["pucker2d"], out["puckerband"] = _lines(pl[0::2] if pl else []), _lines(pl[1::2] if pl else [])
            for kid in self.dec_sel["pucker"]:
                p, o = gpk.find(self.panels, kid)
                if o is not None:
                    try:
                        sel.append(gpk.base_line(self.panels, p, o)[0])
                    except ValueError:
                        pass
        if self._disp("showgraphic") and any(p.get("graphics") for p in self.panels):
            boxes, chosen, meas = [], [], []
            for p, g in ggr.objects(self.panels):
                c = ggr.corners(g)
                box = c + [c[0], c[2]] if not g.get("lock") else c + [c[0]]       # the diagonal: an image placeholder (locked: none)
                (chosen if g["gid"] in self.dec_sel["graphic"] else boxes).append(box)
                self.labels.append((g["style"], tuple(np.mean(c, axis=0))))
                if g.get("meas"):
                    for k, (d, a, b) in ggr.distances(self.panels, g["gid"], "outline").items():
                        meas.append([a, b])
                        self.labels.append(("%.1f" % (d * 1000), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)))
            hd = self._graphic_handles()
            if hd is not None and self.tool == "graphicmove2d":
                box, rot = hd
                chosen.append(box + [box[0]])
                top = ((box[2][0] + box[3][0]) / 2, box[2][1])
                chosen.append([top, rot])
            out["graphic2d"], out["graphicsel"], out["graphicmeas"] = _lines(boxes), _lines(chosen), _lines(meas)
        out["decsel"] = _lines(sel)
        return out


# ==== the 3D tool
MODES3D = (("piping3d", "piping3d", "Piping (Click on Garment)"), ("binding3d", "binding3d", "Binding (Click on Garment)"),
           ("pen3d", "pen3d", "3D Pen (Garment)"), ("editpen3d", "editpen3d", "Edit 3D Pen"), ("styleline3d", "styleline3d", "Styleline Editing"))
DECOR_MODES = tuple(m for _, m, _ in MODES3D)
ACTIONS3D = (("pen3dfinish", "Finish 3D Pen Line (Enter)"), ("pen3dcut", "3D Pen: Cut"), ("pen3dcutsew", "3D Pen: Cut & Sew"),
             ("pen3dsymcut", "3D Pen: Symmetric Cut"), ("pen3dtrace", "3D Pen: Trace as Internal Line"), ("pen3dshape", "3D Pen: Convert to Internal Shape"),
             ("pen3dhole", "3D Pen: Convert to Hole"), ("pen3ddel", "3D Pen: Delete Line"), ("stylescale3d", "Styleline Scale..."))
SHOW3D = (("showpiping", "Show Piping"), ("showgraphic", "Show Graphic"))
DECOR_POINTS = (("penpts", (1.0, 0.4, 0.8), 5.0),)
DECOR_LINES = (("penline", (1.0, 0.4, 0.8), 2.0), ("pensel", (1.0, 0.95, 0.2), 3.0))
SAYS3D = {"piping3d": "click the garment near an outline where the piping starts, then where it ends (the same place again: all round)",
          "binding3d": "click the garment near an outline or internal line where the binding starts, then where it ends",
          "pen3d": "click points on the garment (Ctrl: curve point); the first point again closes it, a double click or Enter ends it, Esc drops it",
          "editpen3d": "press on a 3D Pen point and drag it; Ctrl+click the line: a point (Alt: curve point); click a line to pick it; menu: Cut / Trace",
          "styleline3d": "press on a segment or internal line and drag: it moves in 3D, the pattern follows"}
PEN_DOUBLE = 0.35                                       # s: a second click on the last 3D Pen point this soon ends the line
PEN_PICK = 0.006                                        # m: a 3D Pen point within this of the click is pressed on


class Decor3D(object):
    def _decor3d_init(self):
        self.pen_hits, self.pen_sel, self.pen_drag, self.style_drag, self.dec3d_first = [], None, None, None, None
        self.pen_last = 0.0

    def decor_mode_said(self):
        self.pen_hits, self.pen_drag, self.style_drag, self.dec3d_first = [], None, None, None
        self._say(next(l for _, m, l in MODES3D if m == self.mode3d), SAYS3D[self.mode3d])

    def _dec_pattern(self):
        import garment_shape
        return garment_shape.pattern_of(self.node)

    def _to3d(self, panel, Q):
        """3D points of pattern places Q on the draped panel."""
        import garment_trim as gt
        P, uv, patch, tris = gt.mesh_arrays(self.node.geometry())
        hit = gt.bind(uv, tris, patch, panel, np.asarray(Q, dtype=float).reshape(-1, 2))
        if hit is None:
            return np.zeros((0, 3))
        t, W = hit
        return (P[tris[t]] * W[:, :, None]).sum(1)

    def _pen_lines(self):
        """[(panel, shape)] of the 3D Pen lines of the pattern."""
        pat = self._dec_pattern()
        if pat is None:
            return []
        panels, _ = gp.load(pat)
        return [(p, s) for p in panels for s in p.get("internals") or () if s.get("kind") == "pen3d"]

    def _pen_point_at(self, panel, q):
        best = None
        for p, s in self._pen_lines():
            if p["name"] != panel:
                continue
            for k, pt in enumerate(s["pts"]):
                d = math.hypot(pt[0] - q[0], pt[1] - q[1])
                if d <= PEN_PICK and (best is None or d < best[0]):
                    best = (d, s["sid"], k)
        return best and best[1:]

    def _pen_line_at(self, panel, q):
        best = None
        for p, s in self._pen_lines():
            if p["name"] != panel:
                continue
            pts = s["pts"] + ([s["pts"][0]] if s.get("closed") else [])
            for a, b in zip(pts, pts[1:]):
                d, _ = gp._seg_near(q, a, b)
                if d <= PEN_PICK * 2 and (best is None or d < best[0]):
                    best = (d, s["sid"])
        return best and best[1]

    def _decor3d_event(self, ev, reason):
        import garment_shape
        import garment_pen as gpen
        R_ = hou.uiEventReason
        origin, direction = ev.ray()
        mode = self.mode3d
        ctrl, shift = self._ctrl(ev), self._shift(ev)
        try:
            alt = bool(ev.device().isAltKey())
        except AttributeError:
            alt = bool(getattr(ev.device(), "alt", False))
        if reason == R_.Located:
            return False
        if mode == "editpen3d":
            hit = garment_shape.pattern_at(self.node, origin, direction)
            if reason == R_.Start and hit is not None:
                pt = self._pen_point_at(hit[0], hit[1])
                if pt is not None and not ctrl:
                    self.pen_drag = {"sid": pt[0], "k": pt[1], "panel": hit[0]}
                    return True
            if reason == R_.Active:
                return self.pen_drag is not None
            if reason == R_.Changed and self.pen_drag is not None:
                d, self.pen_drag = self.pen_drag, None
                if hit is None or hit[0] != d["panel"]:
                    self._say("Not moved", "release over the same pattern")
                    return True
                self._run("Edit 3D Pen", gpen.pen3d_move, self._dec_pattern(), d["sid"], d["k"], hit[1])
                self._update()
                return True
            if reason in (R_.Start, R_.Picked) and hit is not None:
                sid = self._pen_line_at(hit[0], hit[1])
                if sid is None:
                    self.pen_sel = None
                    self._say("No 3D Pen line there", "click on a 3D Pen line")
                elif ctrl:
                    self._run("Add Point", gpen.pen3d_insert, self._dec_pattern(), sid, hit[1], alt)
                    self._say("Added a %s" % ("curve point" if alt else "point"))
                else:
                    self.pen_sel = sid
                    self._say("3D Pen line %d" % sid, "menu: Cut, Cut & Sew, Symmetric Cut, Trace, Convert, Delete")
                self._update()
            return True
        if mode == "styleline3d":
            if reason == R_.Start:
                e = self._edge3d(origin, direction)
                hit = garment_shape.pattern_at(self.node, origin, direction)
                if e is None or hit is None:
                    self._say("No line there", "press on a segment or internal line")
                    return True
                self.style_drag = {"e": e, "p0": np.array(hit[2], dtype=float)}
                self.style_pick = e
                return True
            if reason == R_.Active:
                return self.style_drag is not None
            if reason == R_.Changed and self.style_drag is not None:
                d, self.style_drag = self.style_drag, None
                q = self._view_point(np.array(origin, dtype=float), np.array(direction, dtype=float), d["p0"])
                mv = q - d["p0"]
                if np.linalg.norm(mv) < 1e-4:
                    return True
                panel, eid, sid, t = d["e"]
                got = self._run("Styleline Editing", gpen.styleline, self.node, eid=None if sid is not None else eid, sid=sid, move3d=mv)
                if got is not None:
                    self._say("Styleline moved", "pattern %.1f, %.1f mm" % (got[0] * 1000, got[1] * 1000))
                self._update()
            return True
        if reason not in (R_.Start, R_.Picked):
            return True
        now = time.monotonic()
        if mode == "pen3d" and reason == R_.Picked and len(self.pen_hits) >= 2 and now - self.pen_last < PEN_DOUBLE:
            hit = garment_shape.pattern_at(self.node, origin, direction)   # a double click on the last point: the line ends open
            if hit is not None and np.linalg.norm(np.array(hit[2]) - self.pen_hits[-1][3]) < PEN_PICK:
                self.pen_last = 0.0
                return self.finish_pen3d(False) is not None
        if now - self.acted < 0.3:
            return True
        self.acted = now
        if mode in ("piping3d", "binding3d"):
            kind = "piping" if mode == "piping3d" else "binding"
            e = self._edge3d(origin, direction)
            if e is None:
                self._say("No edge there", "click the garment near an outline")
                return True
            if self.dec3d_first is None:
                self.dec3d_first = e
                self._say("Start", "now click where it ends")
                return True
            first, self.dec3d_first = self.dec3d_first, None
            pat = self._dec_pattern()
            return self.piping3d(kind, pat, first, e) is not None
        if mode == "pen3d":
            hit = garment_shape.pattern_at(self.node, origin, direction)
            if hit is None:
                self._say("No cloth there", "click on the garment")
                return True
            if len(self.pen_hits) >= 3 and hit[0] == self.pen_hits[0][0] and np.linalg.norm(np.array(hit[2]) - self.pen_hits[0][3]) < PEN_PICK:
                return self.finish_pen3d(True) is not None
            self.pen_hits.append((hit[0], (float(hit[1][0]), float(hit[1][1])), ctrl, np.array(hit[2], dtype=float)))
            self.pen_last = now
            self._say("%d points" % len(self.pen_hits), "on %s; the first point again closes it, Enter ends it" % hit[0])
            self._update()
            return True
        return True

    def piping3d(self, kind, pat, a, b):
        """A piping / binding between two clicks on the garment: (panel, edge id, sid, t) each."""
        if pat is None:
            return None
        if a[0] != b[0]:
            self._say("One pattern", "both clicks on the same pattern")
            return None

        def fn(P, c):
            if a[1] == b[1] and abs(a[3] - b[3]) < 0.02 and a[2] is None:
                return gpi.add_loop(P, c, kind, a[0])
            if a[1] == b[1] or a[2] is not None:
                return gpi.add(P, c, kind, [int(a[1])], (min(a[3], b[3]), max(a[3], b[3])))
            edges, rng = gpi.chain_between(P, (int(a[1]), a[3]), (int(b[1]), b[3]))
            return gpi.add(P, c, kind, edges, rng)
        o = self._run("Create " + gpi.LABEL[kind], gpi.edit, pat, "Create " + gpi.LABEL[kind], fn)
        if o is not None:
            self._say("%s %d" % (gpi.LABEL[kind], o[gpi.ID[kind]]), "on %s" % a[0])
        self._update()
        return o

    def finish_pen3d(self, closed=False):
        import garment_pen as gpen
        if len(self.pen_hits) < 2:
            self._say("Two points at least", "click two or more points on the garment")
            return None
        hits = [(h[0], h[1], h[2]) for h in self.pen_hits]
        self.pen_hits = []
        s = self._run("3D Pen", gpen.pen3d, self._dec_pattern(), hits, closed)
        if s is not None:
            self.pen_sel = s["sid"]
            self._say("3D Pen line %d" % s["sid"], "%s, %d points%s" % (hits[0][0], len(hits), ", closed" if closed else ""))
        self._update()
        return s

    def decor_key(self, key):
        if self.mode3d == "pen3d" and key in ("enter", "return"):
            self.finish_pen3d(False)
            return True
        if self.mode3d == "pen3d" and key in ("del", "delete", "backspace") and self.pen_hits:
            self.pen_hits.pop()
            self._update()
            return True
        if self.mode3d == "editpen3d" and key in ("del", "delete", "backspace") and self.pen_sel is not None:
            self.decor_action3d("pen3ddel")
            return True
        if key in ("esc", "escape") and (self.pen_hits or self.dec3d_first is not None):
            self.pen_hits, self.dec3d_first = [], None
            self._update()
            return True
        return False

    def decor_action3d(self, item, ui=None):
        import garment_pen as gpen
        ui = ui or hou.ui
        modes = dict((k, m) for k, m, _ in MODES3D)
        if item in modes:
            return self.set_mode3d(modes[item])
        pat = self._dec_pattern()
        if item == "pen3dfinish":
            return self.finish_pen3d(False)
        if item == "stylescale3d":
            e = getattr(self, "style_pick", None)
            if e is None:
                self._say("Pick a line", "Styleline Editing: press on a segment or internal line first")
                return None
            b, v = ui.readMultiInput("Styleline Scale", ("Scale (%)",), buttons=("OK", "Cancel"), default_choice=0, close_choice=1, initial_contents=("100",))
            if b != 0:
                return None
            panel, eid, sid, t = e
            out = self._run("Styleline Editing", gpen.styleline, self.node, eid=None if sid is not None else eid, sid=sid, scale=_num(v[0], 100) / 100)
            self._update()
            return out
        if self.pen_sel is None:
            self._say("Pick a 3D Pen line", "Edit 3D Pen: click a line first")
            return None
        sid = self.pen_sel
        out = None
        if item in ("pen3dcut", "pen3dcutsew", "pen3dsymcut"):
            out = self._run("Cut", gpen.pen3d_cut, pat, sid, item != "pen3dcut", item == "pen3dsymcut")
            if out is not None:
                self._say("Cut", "%s; %d seams" % (", ".join(out[0]), len(out[1])))
            self.pen_sel = None
        elif item in ("pen3dtrace", "pen3dshape", "pen3dhole"):
            out = self._run("Convert", gpen.pen3d_convert, pat, sid, {"pen3dtrace": "line", "pen3dshape": "shape", "pen3dhole": "hole"}[item])
            self.pen_sel = None
        elif item == "pen3ddel":
            out = self._run("Delete", gpen.pen3d_delete, pat, [sid])
            self.pen_sel = None
        self._update()
        return out

    def _decor_shown(self, shown):
        for k, _, _ in DECOR_POINTS + DECOR_LINES:
            shown[k] = hou.Geometry()
        if self.node is None or self.node.geometry() is None or self.node.geometry().findPointAttrib("pattern") is None:
            return shown
        if self.pen_hits:
            g = hou.Geometry()
            g.createPoints([tuple(float(c) for c in h[3]) for h in self.pen_hits])
            shown["penpts"] = g
        lines, sel = [], []
        if self.mode3d in DECOR_MODES:
            for p, s in self._pen_lines():
                import garment_internal as gi
                X = self._to3d(p["name"], [(q[0], q[1]) for q in gi.shape_samples(s)])
                if len(X) > 1:
                    (sel if s["sid"] == self.pen_sel else lines).append(X)
        if len(self.pen_hits) > 1:
            lines.append(np.array([h[3] for h in self.pen_hits]))
        shown["penline"], shown["pensel"] = _lines(lines), _lines(sel)
        return shown
