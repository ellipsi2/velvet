"""OBJ trims and garment measures of the 3D tool (a mixin of garment_shape_drag.State; garment_objtrim,
garment_measure).

Modes (right mouse button > Edit 3D):
  Glue OBJ Trim             click on the garment: a trim of the current style glued there (MD: Glue).
  Tack OBJ Trim             click a point of a trim, then the garment: the trim is held there too (MD: Tack).
  Select / Transform        click a trim to pick it; its gizmo (Unified: arrows move, squares move in a plane, rings
                            turn, the small squares on the axes scale along that axis and the middle one all three;
                            Divided: W move, E rotate, Q scale) transforms it; Delete deletes it.  A click on a
                            garment measure picks that one.
  Straight Measure          two clicks on the garment (Shift on the second: vertical).
  Surface Length Measure    clicks along the garment; a double click or Enter ends it.
  Circumference Measure     three clicks round the garment (Shift on the first: the horizontal loop there).
Actions (Edit 3D): Copy / Paste (at the pointer) / Paste Symmetrically / Delete / Freeze / Active / Inactive / Show or
Hide / Reset Transform / Remove Tacks / Properties... / Styles... (use for Glue, new preset, register an OBJ / FBX
file, copy, rename, reset, delete, delete unused, apply to the picked trim) of the picked trim; Edit Garment Measure... (name, length of a
straight one, end square width, circle diameter) and Delete Garment Measure.  Display: Show OBJ Trim, Show Garment
Measures (Garment Sim's toggles).  Esc forgets the clicks of a measure being made or the picked trim."""
import copy
import time

import numpy as np
import hou

import garment_gizmo as gz
import garment_measure as gm
import garment_objtrim as got

MODES3D = (("objglue3d", "objglue", "Glue OBJ Trim (Click on Garment)"), ("objtack3d", "objtack", "Tack OBJ Trim (Trim, then Garment)"),
           ("objselect3d", "objselect", "Select / Transform OBJ Trim"), ("measstraight3d", "measstraight", "Garment Measure: Straight (Shift: Vertical)"),
           ("meassurface3d", "meassurface", "Garment Measure: Surface Length"), ("meascirc3d", "meascirc", "Garment Measure: Circumference (Shift: Horizontal)"))
OBJ_MODES = tuple(m for _, m, _ in MODES3D)
STATUS_ITEMS = {"objfreeze3d": "freeze", "objactive3d": "active", "objinactive3d": "inactive"}
ACTIONS3D = (("objcopy3d", "Copy OBJ Trim"), ("objpaste3d", "Paste OBJ Trim (at the Pointer)"), ("objpastesym3d", "Paste OBJ Trim Symmetrically"),
             ("objdelete3d", "Delete OBJ Trim"), ("objfreeze3d", "OBJ Trim Status: Freeze"), ("objactive3d", "OBJ Trim Status: Active"),
             ("objinactive3d", "OBJ Trim Status: Inactive"), ("objhide3d", "Show / Hide OBJ Trim"), ("objreset3d", "Reset OBJ Trim Transform"), ("objuntack3d", "Remove OBJ Trim Tacks"),
             ("objprops3d", "OBJ Trim Properties..."), ("objstyles3d", "OBJ Trim Styles..."),
             ("measedit3d", "Edit Garment Measure..."), ("measdelete3d", "Delete Garment Measure"))
SHOW3D = (("showobjtrims", "Show OBJ Trim"), ("showmeasures", "Show Garment Measures"))
SAYS3D = {"objglue": "click on the garment: a trim of style %s glued there",
          "objtack": "click a point of a trim, then the place on the garment to hold it to",
          "objselect": "click a trim (or a garment measure) to pick it, then drag its gizmo; Delete deletes it",
          "measstraight": "click two points on the garment (Shift on the second: vertical)",
          "meassurface": "click points along the garment, double click or Enter to end",
          "meascirc": "click three points round the garment (Shift on the first: the horizontal loop there)"}
MEASURE_MODES = {"measstraight": "straight", "meassurface": "surface", "meascirc": "circ"}
DOUBLE = 0.35                                          # s: two clicks this close make a double click
PICK_MEASURE = 10.0                                    # pixels: how near a measure's line a click picks it
OBJ_LINES = (("gs", (1.0, 0.6, 0.2), 3.0), ("objsel", (1.0, 0.95, 0.2), 1.5), ("meastemp", (1.0, 0.4, 0.3), 2.0), ("meassel", (1.0, 1.0, 1.0), 3.0))


def _hit(node, origin, direction):
    """garment_shape.pattern_at of a ray given as arrays."""
    import garment_shape
    return garment_shape.pattern_at(node, hou.Vector3(*(float(v) for v in origin)), hou.Vector3(*(float(v) for v in direction)))


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([tuple(float(c) for c in q) for q in pts]):
            poly.addVertex(p)
    return g


def _seg_dist(m, S):
    a, b = S[:-1], S[1:]
    ab = b - a
    t = np.clip(((m - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-12), 0.0, 1.0)
    return float(np.linalg.norm(a + t[:, None] * ab - m, axis=1).min())


class ObjTrim3D(object):
    def _objtrim3d_init(self):
        self.obj_picked, self.obj_tack, self.obj_drag, self.obj_hot = None, None, None, None
        self.obj_style = got.DEFAULT
        self.meas_hits, self.meas_picked, self.meas_last = [], None, (0.0, None)
        self.obj_cl = None

    # ---- the cloth and the picked trim
    def _obj_cloth(self):
        k = self.node.cookCount()
        if self.obj_cl is None or self.obj_cl[0] != k:
            self.obj_cl = (k, got.cloth(self.node.geometry()))
        return self.obj_cl[1]

    def _obj_frame(self, data=None):
        """(world mesh (W, T), pivot, axes rows: the trim's own axes) of the picked trim, or None."""
        if self.obj_picked is None:
            return None
        data = data or got.load(self.node)
        t = got.find(data, self.obj_picked)
        if t is None:
            self.obj_picked = None
            return None
        wm = got.world_mesh(data, t, self._obj_cloth())
        if wm is None:
            return None
        W, T, R, c = wm
        axes = (R @ got.euler(t["rot"])).T
        return (W, T), (W.min(axis=0) + W.max(axis=0)) / 2, axes

    def _obj_gizmo(self):
        f = self._obj_frame()
        if f is None:
            return None
        _, pivot, axes = f
        scale = self._parm("gizmoscale")
        L = gz.length(scale, gz.pixels_per_metre(self._project, pivot, self.view))
        mode, tool = self._parm("gizmomode"), self._parm("gizmotool")
        kinds = ("a", "p", "r", "s") if mode == "unified" else {"select": ("s",), "move": ("a", "p"), "rotate": ("r",)}[tool]
        return gz.parts(pivot, axes, L, kinds), pivot, axes, L, gz.PICK * scale

    # ---- events
    def _obj3d_event(self, ev, reason):
        R_ = hou.uiEventReason
        origin, direction = (np.array(v, dtype=float) for v in ev.ray())
        if np.linalg.norm(direction) > 0:
            self.view = direction / np.linalg.norm(direction)
        mode = self.mode3d
        if mode == "objselect":
            return self._obj_select_event(ev, reason, origin, direction)
        if reason != R_.Picked:                         # a click is Start, then Picked: act on the Picked
            return reason not in (R_.Located,)
        if mode == "objglue":
            return self.obj_glue3d(origin, direction) is not None
        if mode == "objtack":
            return self.obj_tack3d(origin, direction) is not None
        if mode in MEASURE_MODES:
            return self.measure_click3d(origin, direction, self._shift(ev)) is not None
        return False

    def _obj_select_event(self, ev, reason, origin, direction):
        R_ = hou.uiEventReason
        if reason == R_.Located:
            g = self._obj_gizmo()
            self.obj_hot = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[4]) if g else None
            self._update()
            return False
        if reason == R_.Active and self.obj_drag is not None:
            self.obj_drag_to(origin, direction)
            return True
        if reason == R_.Changed:
            self.drag_end = time.monotonic()
            return self.obj_commit() is not None if self.obj_drag is not None else False
        if reason not in (R_.Start, R_.Picked):
            return False
        now = time.monotonic()
        if now - self.acted < 0.3 or (reason == R_.Picked and now - self.drag_end < 0.3):
            return True                                  # one action per click (Start, then Picked)
        self.acted = now
        g = self._obj_gizmo()
        part = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[4]) if g else None
        if part is not None:
            if reason == R_.Start:
                self.obj_drag_start(part, origin, direction)
            return True
        mid = self.measure_at3d(ev)
        if mid is not None:
            self.meas_picked = mid
            m = next(x for x in gm.load_measures(self.node)["items"] if x["id"] == mid)
            self._say(m["name"], "%s picked: Edit Garment Measure... or Delete" % m["name"])
            self._update()
            return True
        return self.obj_pick3d(origin, direction) is not None or True

    # ---- picking and making
    def obj_pick3d(self, origin, direction):
        """Select OBJ Trim: the trim the ray meets first.  -> its oid or None."""
        hit = got.trim_at(got.load(self.node), self._obj_cloth(), origin, direction)
        self.obj_picked = hit[0] if hit else None
        if hit is None:
            self._say("No OBJ trim there", "click an OBJ trim")
        else:
            t = got.find(got.load(self.node), hit[0])
            self._say(t["name"], "%s (%s, %.0f g, %s): drag the gizmo, Delete deletes it, the menu sets its status" % (
                t["name"], t["style"], t["weight"], t["status"].title()))
        self._update()
        return self.obj_picked

    def obj_glue3d(self, origin, direction, **props):
        """Glue OBJ Trim at the click (the current style).  -> the trim."""
        t = self._run("Glue OBJ Trim", got.node_glue_ray, self.node, origin, direction, style=self.obj_style, **props)
        if t is not None:
            self.obj_picked = t["oid"]
            a = t["attach"][0]
            self._say(t["name"], "%s glued on %s at (%.1f, %.1f) mm" % (t["name"], a["panel"], a["pos"][0] * 1000, a["pos"][1] * 1000))
        self._update()
        return t

    def obj_tack3d(self, origin, direction):
        """Tack: the first click picks a point of a trim, the second the place on the garment.  -> the attachment."""
        import garment_shape
        if self.obj_tack is None:
            hit = got.trim_at(got.load(self.node), self._obj_cloth(), origin, direction)
            if hit is None:
                self._say("No OBJ trim there", "click a point of an OBJ trim first")
                return None
            self.obj_tack = hit
            self.obj_picked = hit[0]
            self._say("Now the garment", "click the place on the garment to tack that point to")
            self._update()
            return hit
        at = _hit(self.node, origin, direction)
        if at is None:
            self._say("No cloth there", "click on the garment")
            return None
        (oid, point), self.obj_tack = self.obj_tack, None
        a = self._run("Tack OBJ Trim", got.node_tack, self.node, oid, point, at[0], at[1])
        if a is not None:
            self._say("Tacked", "OBJ trim %d held to %s at (%.1f, %.1f) mm" % (oid, at[0], at[1][0] * 1000, at[1][1] * 1000))
        self._update()
        return a

    # ---- the gizmo of the picked trim
    def obj_drag_start(self, part, origin, direction):
        f = self._obj_frame()
        if f is None:
            return None
        _, pivot, axes = f
        self.obj_drag = {"part": part, "pivot": pivot, "axes": axes, "ray0": (origin, direction), "R": np.eye(3), "t": np.zeros(3), "f": None}
        self.obj_hot = part
        return self.obj_drag

    def obj_drag_to(self, origin, direction):
        d = self.obj_drag
        if d["part"][0] == "s":
            f = gz.scale_drag(d["part"], d["pivot"], d["axes"], d["ray0"], (origin, direction))
            if f is not None:
                d["f"] = f
        else:
            got_ = gz.drag(d["part"], d["pivot"], d["axes"], d["ray0"], (origin, direction))
            if got_ is not None:
                d["R"], d["t"] = got_
        self._update()
        return d

    def _obj_drag_kw(self, d):
        if d["part"][0] == "s":
            return {"factors": d["f"]} if d["f"] is not None and np.abs(d["f"] - 1).max() > 1e-6 else None
        if np.linalg.norm(d["t"]) < 1e-9 and np.abs(d["R"] - np.eye(3)).max() < 1e-9:
            return None
        return {"R_d": d["R"], "t_d": d["t"], "pivot": d["pivot"]}

    def obj_commit(self):
        d, self.obj_drag = self.obj_drag, None
        kw = self._obj_drag_kw(d)
        if kw is None:
            self._update()
            return None
        t = self._run("Transform OBJ Trim", got.node_transform, self.node, self.obj_picked, **kw)
        if t is not None:
            self._say("Transformed", "%s: move (%.1f, %.1f, %.1f) mm, rotate (%.0f, %.0f, %.0f) deg, scale (%.2f, %.2f, %.2f)" % (
                (t["name"],) + tuple(v * 1000 for v in t["move"]) + tuple(t["rot"]) + tuple(t["scale"])))
        self._update()
        return t

    def _obj_preview(self):
        """The picked trim's mesh as it would be now (dragged: transformed), as wire polygons."""
        g = hou.Geometry()
        if self.obj_picked is None:
            return g
        data = got.load(self.node)
        if self.obj_drag is not None:
            kw = self._obj_drag_kw(self.obj_drag)
            if kw is not None:
                data = copy.deepcopy(data)
                try:
                    got.transform(data, self.obj_picked, self._obj_cloth(), **kw)
                except ValueError:
                    pass
        f = self._obj_frame(data)
        if f is None:
            return g
        (W, T), _, _ = f
        pts = g.createPoints([tuple(float(c) for c in q) for q in W])
        for tri in T:
            pr = g.createPolygon()
            for i in tri:
                pr.addVertex(pts[int(i)])
        return g

    # ---- garment measures
    def measure_click3d(self, origin, direction, shift=False, now=None):
        """A click of a measure mode on the garment.  -> the measure when made, else the hits so far, None: missed."""
        import garment_shape
        kind = MEASURE_MODES[self.mode3d]
        now = time.monotonic() if now is None else now
        hit = _hit(self.node, origin, direction)
        last_t, last = self.meas_last
        self.meas_last = (now, hit)
        if kind == "surface" and len(self.meas_hits) >= 2 and now - last_t < DOUBLE and hit is not None and last is not None \
                and hit[0] == last[0] and np.hypot(*(np.asarray(hit[1]) - last[1])) < 0.005:
            return self.measure_finish3d()               # a double click ends a surface measure
        if hit is None:
            self._say("No cloth there", "click on the garment")
            return None
        self.meas_hits.append((hit[0], (float(hit[1][0]), float(hit[1][1]))))
        if kind == "circ" and shift and len(self.meas_hits) == 1:
            return self._measure_make(kind, vertical=True)
        if (kind == "straight" and len(self.meas_hits) == 2) or (kind == "circ" and len(self.meas_hits) == 3):
            return self._measure_make(kind, vertical=bool(shift) and kind == "straight")
        self._say("%d points" % len(self.meas_hits), SAYS3D[self.mode3d])
        self._update()
        return list(self.meas_hits)

    def measure_finish3d(self):
        if self.mode3d != "meassurface" or len(self.meas_hits) < 2:
            self._say("Two points at least", "click at least two points on the garment")
            return None
        return self._measure_make("surface")

    def _measure_make(self, kind, vertical=False):
        hits, self.meas_hits = self.meas_hits, []
        m = self._run("Garment Measure", gm.add_measure, self.node, kind, hits, vertical)
        if m is not None:
            self.meas_picked = m["id"]
            L = self.measure_length(m["id"])
            self._say("%s %.1f mm" % (m["name"], L * 1000), "%s (%s%s): %.1f mm" % (m["name"], kind, ", vertical" if vertical else "", L * 1000))
        self._update()
        return m

    def measure_length(self, mid):
        for m, e in gm.measures_now(self.node):
            if m["id"] == mid:
                return e["length"]
        return 0.0

    def measure_at3d(self, ev):
        """The id of the garment measure whose line passes within PICK_MEASURE pixels of the pointer, or None."""
        out = self.node.geometry(2)
        if out is None or out.findPrimAttrib("measureid") is None:
            return None
        m = np.array(self._mouse(ev, np.array(ev.ray()[0], dtype=float) + np.array(ev.ray()[1], dtype=float)), dtype=float)[:2]
        best = None
        for prim in out.prims():
            S = np.array([self._project(v.point().position())[:2] for v in prim.vertices()], dtype=float)
            if len(S) < 2:
                continue
            d = _seg_dist(m, S)
            if d < PICK_MEASURE and (best is None or d < best[0]):
                best = (d, prim.attribValue("measureid"))
        return None if best is None else best[1]

    def measure_dialog(self, ui=None):
        """Edit Garment Measure: name, length (a straight one), end square width and circle diameter (mm)."""
        if self.meas_picked is None:
            self._say("No measure picked", "make a garment measure or click one (Select / Transform)")
            return None
        m = next((x for x in gm.load_measures(self.node)["items"] if x["id"] == self.meas_picked), None)
        if m is None:
            return None
        ui = ui or hou.ui
        L = self.measure_length(m["id"])
        button, vals = ui.readMultiInput("Garment measure %s (%s)" % (m["name"], m["kind"]),
                                         ("Name", "Length (mm, straight only)", "End Square Width (mm)", "Circle Diameter (mm)"),
                                         buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Edit Garment Measure",
                                         initial_contents=(m["name"], "%.2f" % (L * 1000), "%.2f" % (m["square"] * 1000), "%.2f" % (m["circle"] * 1000)))
        if button != 0:
            return None
        try:
            length = float(vals[1]) / 1000
            kw = {"name": vals[0].strip() or m["name"], "square": float(vals[2]) / 1000, "circle": float(vals[3]) / 1000}
        except ValueError:
            self._say("Not a number", "the lengths are in mm")
            return None
        if m["kind"] == "straight" and abs(length - L) > 1e-6:
            kw["length"] = length
        got_ = self._run("Edit Garment Measure", gm.set_measure, self.node, m["id"], **kw)
        if got_ is not None:
            self._say(got_["name"], "%s: %.1f mm" % (got_["name"], self.measure_length(got_["id"]) * 1000))
        self._update()
        return got_

    # ---- menu actions
    def obj_action3d(self, item, ui=None):
        """An OBJ trim / garment measure item of the Edit 3D menu.  -> what it did."""
        if item == "objstyles3d":
            return self.style_dialog3d(ui)
        if item == "measedit3d":
            return self.measure_dialog(ui)
        if item == "measdelete3d":
            if self.meas_picked is None:
                self._say("No measure picked", "make a garment measure or click one")
                return None
            n = gm.delete_measures(self.node, [self.meas_picked])
            self.meas_picked = None
            self._say("Deleted", "%d garment measure" % n)
            self._update()
            return n
        if item == "objpaste3d" or item == "objpastesym3d":
            return self.obj_paste3d(item == "objpastesym3d")
        oid = self.obj_picked
        if oid is None or got.find(got.load(self.node), oid) is None:
            self._say("No OBJ trim picked", "click an OBJ trim (Select / Transform OBJ Trim) or glue one")
            return None
        if item == "objcopy3d":
            hou.session._garment_objclip = got.copy_trims(got.load(self.node), [oid])
            self._say("Copied", "OBJ trim %d: Paste OBJ Trim puts it at the pointer" % oid)
            return hou.session._garment_objclip
        if item == "objdelete3d":
            n = got.edit(self.node, "Delete OBJ Trim", lambda d: got.delete(d, [oid]))
            self.obj_picked = None
            out = n
        elif item in STATUS_ITEMS:
            out = got.edit(self.node, "OBJ Trim Status", lambda d: got.set_props(d, [oid], status=STATUS_ITEMS[item]))
        elif item == "objhide3d":
            out = got.edit(self.node, "Show / Hide OBJ Trim", lambda d: got.set_props(d, [oid], show=not got.find(d, oid)["show"]))
        elif item == "objreset3d":
            out = got.edit(self.node, "Reset OBJ Trim", lambda d: got.reset_transform(d, [oid]))
        elif item == "objuntack3d":
            out = got.edit(self.node, "Remove OBJ Trim Tacks", lambda d: got.untack(d, oid))
        elif item == "objprops3d":
            out = self.obj_properties3d(ui)
        else:
            return None
        self._say(dict(ACTIONS3D)[item], str(out))
        self._update()
        return out

    def obj_paste3d(self, symmetric=False):
        import garment_shape
        clip = getattr(hou.session, "_garment_objclip", None)
        if not clip:
            self._say("Nothing copied", "pick an OBJ trim and Copy OBJ Trim first")
            return None
        if symmetric:
            out = self._run("Paste Symmetrically", got.node_paste_symmetric, self.node, clip)
        else:
            hit = _hit(self.node, *self.ray) if self.ray is not None else None
            if hit is None:                              # no pointer on the cloth: next to the copied one
                a = clip[0]["attach"][0]
                hit = (a["panel"], (a["pos"][0] + 0.02, a["pos"][1]), None)
            out = self._run("Paste", got.node_paste, self.node, clip, hit[0], hit[1])
        if out:
            self.obj_picked = out[-1]["oid"]
            self._say("Pasted %d" % len(out), ", ".join("%s on %s" % (t["name"], t["attach"][0]["panel"]) for t in out))
        self._update()
        return out

    def obj_properties3d(self, ui):
        """OBJ Trim Properties: name, weight, collision, thickness, skin offset, friction, stiffness, status, size (mm),
        move (mm) and rotation (degrees).  -> the trim or None."""
        ui = ui or hou.ui
        data = got.load(self.node)
        t = got.find(data, self.obj_picked)
        size = got.size_of(data, t) * 1000
        labels = ("Name", "Weight (g)", "Collision (on / off)", "Collision Thickness (mm)", "Skin Offset (mm)", "Static Friction", "Kinetic Friction",
                  "Stiffness (0 - 100)", "Status (active / freeze / inactive)", "Size X Y Z (mm)", "Move X Y Z (mm)", "Rotate X Y Z (deg)")
        init = (t["name"], "%g" % t["weight"], "on" if t["collide"] else "off", "%g" % (t["cthick"] * 1000), "%g" % (t["skinoffset"] * 1000),
                "%g" % t["sfriction"], "%g" % t["kfriction"], "%g" % t["stiffness"], t["status"], " ".join("%.3f" % v for v in size),
                " ".join("%.3f" % (v * 1000) for v in t["move"]), " ".join("%.2f" % v for v in t["rot"]))
        button, vals = ui.readMultiInput("OBJ trim %s (style %s)" % (t["name"], t["style"]), labels, buttons=("OK", "Cancel"), default_choice=0,
                                         close_choice=1, title="OBJ Trim Properties", initial_contents=init)
        if button != 0:
            return None
        try:
            three = [[float(v) for v in vals[k].replace(",", " ").split()] for k in (9, 10, 11)]
            if any(len(v) != 3 for v in three):
                raise ValueError
            props = {"name": vals[0].strip() or t["name"], "weight": float(vals[1]), "collide": vals[2].strip().lower() in ("on", "1", "true", "yes"),
                     "cthick": float(vals[3]) / 1000, "skinoffset": float(vals[4]) / 1000, "sfriction": float(vals[5]), "kfriction": float(vals[6]),
                     "stiffness": float(vals[7]), "status": vals[8].strip().lower(), "move": [v / 1000 for v in three[1]], "rot": three[2]}
        except ValueError:
            self._say("Not set", "the numbers did not read (Size / Move / Rotate: three numbers each)")
            return None
        oid = t["oid"]

        def fn(d):
            got.set_props(d, [oid], **props)
            got.set_size(d, oid, np.array(three[0]) / 1000)
            return got.find(d, oid)
        return self._run("OBJ Trim Properties", got.edit, self.node, "OBJ Trim Properties", fn)

    def style_dialog3d(self, ui):
        """OBJ Trim Styles (MD: the Trim library): pick the style Glue uses, or add a preset, register a file (OBJ /
        FBX / any geometry), copy, rename, reset, delete a style, apply it to the picked trim.  -> what was done."""
        ui = ui or hou.ui
        data = got.load(self.node)
        names = [s["name"] for s in data["styles"]]
        rows = ["%s  (%s%s, used %d)%s" % (s["name"], s["source"], ": " + s["file"] if s["source"] == "file" else "", len(got.users(data, s["name"])),
                                           "  <- current" if s["name"] == self.obj_style else "") for s in data["styles"]]
        got_ = ui.selectFromList(rows, exclusive=True, title="OBJ Trim Styles", message="A style, then what to do with it")
        if not got_:
            return None
        name = names[got_[0]]
        actions = ("Use for Glue", "New Preset...", "Register File...", "Copy", "Rename...", "Reset", "Delete", "Delete Unused", "Apply to Picked Trim", "Cancel")
        k = ui.displayMessage("Style %s" % name, buttons=actions, default_choice=0, close_choice=len(actions) - 1, title="OBJ Trim Style")
        act = actions[k]
        if act == "Cancel":
            return None
        if act == "Use for Glue":
            self.obj_style = name
            self._say("Style " + name, SAYS3D["objglue"] % name)
            return name
        if act == "New Preset...":
            button, vals = ui.readMultiInput("A preset shape", ("Name", "Shape (box / sphere / cylinder / torus / cone)", "Size X Y Z (mm)", "Colour R G B (0 - 1)"),
                                             buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="New Trim Style",
                                             initial_contents=("", "box", "20 6 20", "0.78 0.72 0.5"))
            if button != 0:
                return None
            try:
                size = [float(v) / 1000 for v in vals[2].replace(",", " ").split()]
                color = [float(v) for v in vals[3].replace(",", " ").split()]
            except ValueError:
                self._say("Not made", "Size and Colour are three numbers")
                return None
            s = self._run("New Trim Style", got.edit, self.node, "New Trim Style",
                          lambda d: got.add_style(d, vals[0].strip() or None, source=vals[1].strip().lower(), size=size, color=color))
            if s is not None:
                self.obj_style = s["name"]
            return s
        if act == "Register File...":
            path = ui.selectFile(title="Register OBJ / FBX as Trim", pattern="*.obj *.fbx *.bgeo *.bgeo.sc *.abc")
            if not path:
                return None
            button, vals = ui.readMultiInput("Register %s" % path, ("Name", "Units of the file (mm / cm / m)", "Polygon Reduction (%)"),
                                             buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Register Trim",
                                             initial_contents=("", "mm", "0"))
            if button != 0:
                return None
            s = self._run("Register Trim", got.node_register, self.node, vals[0].strip() or None, hou.text.expandString(path), vals[1].strip(), float(vals[2] or 0))
            if s is not None:
                self.obj_style = s["name"]
            return s
        if act == "Copy":
            return self._run("Copy Style", got.edit, self.node, "Copy Trim Style", lambda d: got.copy_style(d, name))
        if act == "Rename...":
            button, new = ui.readInput("New name of %s" % name, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, initial_contents=name)
            if button != 0 or not new.strip():
                return None
            out = self._run("Rename Style", got.edit, self.node, "Rename Trim Style", lambda d: got.rename_style(d, name, new.strip()))
            if out is not None and self.obj_style == name:
                self.obj_style = new.strip()
            return out
        if act == "Reset":
            return self._run("Reset Style", got.edit, self.node, "Reset Trim Style", lambda d: got.reset_style(d, name))
        if act == "Delete":
            out = self._run("Delete Style", got.edit, self.node, "Delete Trim Style", lambda d: got.delete_style(d, name))
            if out is not None and self.obj_style == name:
                self.obj_style = got.DEFAULT
            return out
        if act == "Delete Unused":
            out = self._run("Delete Unused", got.edit, self.node, "Delete Unused Trim Styles", got.delete_unused_styles)
            if out and self.obj_style in out:
                self.obj_style = got.DEFAULT
            return out
        if act == "Apply to Picked Trim":
            if self.obj_picked is None:
                self._say("No OBJ trim picked", "click an OBJ trim first")
                return None
            return self._run("Apply Style", got.edit, self.node, "Apply Trim Style", lambda d: got.apply_style(d, name, [self.obj_picked]))
        return None

    # ---- keys and drawing
    def obj_key(self, key):
        """Keys of the OBJ trim and measure modes.  -> True when used."""
        if key in ("enter", "return") and self.mode3d == "meassurface":
            self.measure_finish3d()
            return True
        if key in ("esc", "escape") and (self.meas_hits or self.obj_tack is not None or self.obj_drag is not None):
            self.meas_hits, self.obj_tack, self.obj_drag = [], None, None
            self._say("Cancelled")
            self._update()
            return True
        if key in ("del", "delete", "backspace"):
            if self.meas_picked is not None and (self.mode3d in MEASURE_MODES or self.obj_picked is None):
                return self.obj_action3d("measdelete3d") is not None
            if self.obj_picked is not None:
                return self.obj_action3d("objdelete3d") is not None
        return False

    def _obj_shown(self, shown):
        """Fill the 3D tool's drawables of the OBJ trim and measure modes (shown: {drawable: geometry})."""
        if self.mode3d not in OBJ_MODES:
            return shown
        shown["objsel"] = self._obj_preview()
        if self.mode3d == "objselect":
            g = self._obj_gizmo()
            if g is not None:
                parts = g[0]
                for k in "012":
                    shown["g" + k] = _lines([parts[n] for n in ("a" + k, "r" + k) if n in parts])
                shown["gp"] = _lines([parts[n] for n in parts if n[0] == "p"])
                shown["gs"] = _lines([parts[n] for n in parts if n[0] == "s"])
                if self.obj_hot in parts:
                    shown["gactive"] = _lines([parts[self.obj_hot]])
        if self.meas_hits:
            import garment_shape
            pts = [garment_shape.pattern_to_3d(self.node, p, [q])[0] for p, q in self.meas_hits]
            shown["meastemp"] = _lines([pts if len(pts) > 1 else pts * 2])
        if self.meas_picked is not None and self.node.geometry(2) is not None:
            sel = hou.Geometry()
            sel.merge(self.node.geometry(2))
            if sel.findPrimAttrib("measureid") is not None:
                sel.deletePrims([p for p in sel.prims() if p.attribValue("measureid") != self.meas_picked])
            shown["meassel"] = sel
        return shown
