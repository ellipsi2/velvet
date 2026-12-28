"""Zippers in the 3D tool (a mixin of garment_shape_drag.State; garment_zipper).  MD: 28. Zipper, Unzip/Zip, Slider
Gizmo, Right-Click Pop-Up Menu.

Mode (right mouse button > Edit 3D > Zipper: Select / Slider):
  Click a zipper (its middle line on the garment) to pick it.  Press on its slider and drag: the slider runs along the
  zipper (Unzip / Zip, slider position 0 closed .. 1 open).  While the cloth is simulated the zipper's pairs follow at
  once: the part below the slider stays sewn, the part above it is let go and opens (garment_shape sends the pairs and
  the weights to the running solver without a new model).  With the simulation off the picked zipper shows the
  Slider Gizmo at its slider: the blue arrow (Z, along the zipper) moves the slider along it, the rings turn the
  slider about its X / Y / Z, the small ring at the puller's hinge turns the puller alone; right mouse button > Reset
  Zipper Placement puts both back.  Shift+drag on the slider of a Two-Way zipper moves its second slider.
Actions (Edit 3D, on the picked zipper): Delete, Status Active / Inactive / Freeze, Flip Tape Sewing Direction, Flip
Zipper Normal, Flip Slider, Duplicate Symmetrically, Reset Placement, Unzip/Zip... (types the slider position), Show / Hide of each
part (tape, teeth, slider, puller, stoppers), Zipper Properties..., Zipper Styles... (add, copy, delete, rename, reset,
assign, One-Way / Two-Way, type, gauge, tape / teeth / slider / puller / stopper values, save / open a style file,
Register Zipper OBJ for a part).  Delete deletes the picked zipper, Esc forgets it."""
import math
import time

import numpy as np
import hou

import garment_gizmo as gz
import garment_zipper as gzip_

MODES3D = (("zipselect3d", "zipselect", "Zipper: Select / Slider (Unzip/Zip)"),)
ZIP_MODES = ("zipselect",)
STATUS_ITEMS = {"zipactive3d": "active", "zipinactive3d": "inactive", "zipfreeze3d": "freeze"}
PART_LABELS = (("tape", "Tape"), ("teeth", "Teeth"), ("slider", "Slider"), ("puller", "Puller"), ("topstop", "Top Stopper"), ("bottomstop", "Bottom Stopper"))
ACTIONS3D = (("zipdelete3d", "Delete Zipper"), ("zipactive3d", "Zipper Status: Active"), ("zipinactive3d", "Zipper Status: Inactive"),
             ("zipfreeze3d", "Zipper Status: Freeze"), ("zipflipdir3d", "Flip Tape Sewing Direction"), ("zipflipnormal3d", "Flip Zipper Normal"),
             ("zipflipslider3d", "Flip Slider"),
             ("zipsym3d", "Duplicate Zipper Symmetrically"), ("zipreset3d", "Reset Zipper Placement"), ("zipunzip3d", "Unzip/Zip..."),
             ("zipprops3d", "Zipper Properties..."), ("zipstyles3d", "Zipper Styles...")) \
    + tuple(("zipshow_%s" % p, "Show / Hide Zipper %s" % label) for p, label in PART_LABELS)
SHOW3D = (("showzippers", "Show Zipper"),)
ZIP_LINES = (("zipsel", (1.0, 0.95, 0.2), 3.0),)
PICK_ZIP = 0.015                                       # m: how near the zipper's middle line a click picks it
PULLER_RING = 0.5                                      # the puller's ring, as a part of the gizmo's size


def _lines(polys):
    g = hou.Geometry()
    for pts in polys:
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([tuple(float(c) for c in q) for q in pts]):
            poly.addVertex(p)
    return g


def _angle(R, e):
    """The angle (radians) of rotation R about unit axis e."""
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / 2.0
    return math.atan2(float(np.asarray(e) @ v), (np.trace(R) - 1.0) / 2.0)


class Zipper3D(object):
    def _zipper3d_init(self):
        self.zip_picked, self.zip_drag, self.zip_hot, self.zip_cache = None, None, None, None

    def _zip_frames(self):
        key = (self.node.cookCount(), gzip_.key(self.node))
        if self.zip_cache is None or self.zip_cache[0] != key:
            self.zip_cache = (key,) + gzip_.node_frames(self.node)
        return self.zip_cache[1], self.zip_cache[2]

    def _zip_gizmo(self):
        """(parts, pivot, axes, L, pick) of the Slider Gizmo of the picked zipper (simulation off), or None."""
        if self.zip_picked is None or self._simulating():
            return None
        fr, _ = self._zip_frames()
        f = fr.get(self.zip_picked)
        if f is None or "slider" not in f:
            return None
        pivot, axes = f["slider"]
        scale = self._parm("gizmoscale")
        L = gz.length(scale, gz.pixels_per_metre(self._project, pivot, self.view))
        parts = {k: v for k, v in gz.parts(pivot, axes, L, ("a", "r")).items() if k in ("a2", "r0", "r1", "r2")}
        hinge, paxes = f["puller"]
        parts["q0"] = gz.parts(hinge, paxes, L * PULLER_RING, ("r",))["r0"]
        return parts, pivot, axes, L, gz.PICK * scale

    # ---- events
    def _zip3d_event(self, ev, reason):
        R_ = hou.uiEventReason
        origin, direction = (np.array(v, dtype=float) for v in ev.ray())
        if np.linalg.norm(direction) > 0:
            self.view = direction / np.linalg.norm(direction)
        if reason == R_.Located:
            g = self._zip_gizmo()
            self.zip_hot = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[4]) if g else None
            self._update()
            return False
        if reason == R_.Active and self.zip_drag is not None:
            self.zip_drag_to(origin, direction)
            return True
        if reason == R_.Changed:
            self.drag_end = time.monotonic()
            return self.zip_commit() is not None if self.zip_drag is not None else False
        if reason not in (R_.Start, R_.Picked):
            return False
        now = time.monotonic()
        if now - self.acted < 0.3 or (reason == R_.Picked and now - self.drag_end < 0.3):
            return True
        self.acted = now
        g = self._zip_gizmo()
        part = gz.hit(g[0], self._project, self._mouse(ev, g[1]), g[4]) if g else None
        if part is not None:
            if reason == R_.Start:
                self.zip_drag_start(part, origin, direction)
            return True
        hit = self.zip_pick3d(origin, direction)
        if hit is not None and reason == R_.Start:            # a press on the zipper: its slider follows the pointer
            self.zip_drag_start("slide2" if self._shift(ev) else "slide", origin, direction)
        return True

    def zip_pick3d(self, origin, direction):
        """Pick the zipper under the ray.  -> its zid or None."""
        hit = gzip_.pick(self.node, origin, direction, PICK_ZIP)
        self.zip_picked = hit[0] if hit else None
        if hit is None:
            self._say("No zipper there", "click on a zipper (its middle line)")
        else:
            data = gzip_.load(self.node)
            z = gzip_.record(data, hit[0])
            self._say(z["name"] or "Zipper %d" % hit[0], "%s (%s, %s): slider at %.0f %% open; drag along it to unzip / zip, the gizmo turns the slider and puller" % (
                z["name"], z["style"], z["status"].title(), z["slider"] * 100))
        self._update()
        return self.zip_picked

    def zip_drag_start(self, part, origin, direction):
        if self.zip_picked is None:
            return None
        data = gzip_.load(self.node)
        z = gzip_.record(data, self.zip_picked)
        fr, _ = self._zip_frames()
        f = fr.get(self.zip_picked)
        if f is None:
            return None
        self.zip_drag = {"part": part, "ray0": (origin, direction), "rot0": list(z["rot"]), "pull0": float(z["pullrot"]), "slider0": (z["slider"], z["slider2"]),
                         "path": f["path"].copy(), "s": np.asarray(f["s"]).copy(), "frame": f["slider"], "puller": f["puller"], "moved": False}
        self.zip_hot = part
        return self.zip_drag

    def zip_drag_to(self, origin, direction):
        """The drag goes on: the slider along the zipper (live while simulated), or the slider / puller turned."""
        d = self.zip_drag
        part = d["part"]
        if part in ("slide", "slide2", "a2"):
            data = gzip_.load(self.node)
            z = gzip_.record(data, self.zip_picked)
            s = gzip_.slide_to(d["path"], d["s"], origin, direction)
            second = part == "slide2" and gzip_.style_of(data, z["style"])["ways"] == "twoway"
            gzip_.set_slider(self.node, self.zip_picked, gzip_.slider_pos_of(z, s, second), second=second, undo=False)
            d["moved"] = True
            self._zip_push()
        elif part in ("r0", "r1", "r2"):
            pivot, axes = d["frame"]
            got = gz.drag(part, pivot, axes, d["ray0"], (origin, direction))
            if got is not None:
                Rd = got[0]
                import garment_objtrim as got_
                base = np.asarray(axes).T @ got_.euler(d["rot0"]).T            # the slider's frame without its rotation
                Rw = Rd @ np.asarray(axes).T
                rot = got_.to_euler(base.T @ Rw)
                with hou.undos.disabler():
                    gzip_.store(self.node, self._zip_set(rot=rot))
                d["moved"] = True
        elif part == "q0":
            hinge, paxes = d["puller"]
            got = gz.drag("r0", hinge, paxes, d["ray0"], (origin, direction))
            if got is not None:
                ang = math.degrees(_angle(got[0], np.asarray(paxes)[0]))
                with hou.undos.disabler():
                    gzip_.store(self.node, self._zip_set(pullrot=d["pull0"] + ang))
                d["moved"] = True
        self._update()
        return d

    def _zip_set(self, **values):
        data = gzip_.load(self.node)
        gzip_.set_props(data, self.zip_picked, **values)
        return data

    def _zip_push(self):
        """While simulated: cook the garment so garment_shape sends the zipper's pairs and weight at once."""
        import garment_shape
        if garment_shape.session(self.node) is not None:
            try:
                self.node.node("from_solver").cook(force=True)
            except hou.OperationFailed:
                pass

    def zip_commit(self):
        """The drag ends: what it changed is one undo step."""
        d, self.zip_drag = self.zip_drag, None
        if d is None or not d["moved"]:
            self._update()
            return None
        data = gzip_.load(self.node)
        z = gzip_.record(data, self.zip_picked)
        final = {k: z[k] for k in ("slider", "slider2", "rot", "pullrot")}
        with hou.undos.disabler():                           # back to where the drag began, then the result as one step
            gzip_.store(self.node, self._zip_set(slider=d["slider0"][0], slider2=d["slider0"][1], rot=d["rot0"], pullrot=d["pull0"]))
        label = "Unzip/Zip" if d["part"] in ("slide", "slide2", "a2") else "Slider Gizmo"
        out = gzip_.node_set(self.node, self.zip_picked, label, **final)
        self._zip_push()
        self._say(label, "%s: slider %.0f %% open%s, slider turned (%.0f, %.0f, %.0f), puller %.0f degrees" % (
            out["name"], out["slider"] * 100, ", second %.0f %%" % (out["slider2"] * 100) if gzip_.style_of(gzip_.load(self.node), out["style"])["ways"] == "twoway" else "",
            out["rot"][0], out["rot"][1], out["rot"][2], out["pullrot"]))
        self._update()
        return out

    # ---- actions (Edit 3D and the zipper's right mouse button items)
    def zip_action3d(self, item, ui=None):
        """A zipper item of the Edit 3D menu on the picked zipper.  -> what it did."""
        if item == "zipstyles3d":
            out = self.zip_styles3d(ui)
            self._zip_push()                                 # a style's weight or fold: to the running solver at once
            return out
        zid = self.zip_picked
        if zid is None:
            self._say("No zipper picked", "Edit 3D > Zipper: Select / Slider, then click a zipper")
            return None
        import garment_shape
        sew = garment_shape.sew_of(self.node)
        if item == "zipdelete3d":
            if sew is None:
                return None
            with hou.undos.group("Delete Zipper"):
                out = gzip_.delete(sew, zid, sims=[self.node])
            self.zip_picked = None
        elif item in STATUS_ITEMS:
            out = gzip_.node_set(self.node, zid, "Zipper Status", status=STATUS_ITEMS[item])
        elif item == "zipflipdir3d":
            out = gzip_.node_set(self.node, zid, "Flip Tape Sewing Direction", flipdir=not gzip_.record(gzip_.load(self.node), zid)["flipdir"])
        elif item == "zipflipnormal3d":
            out = gzip_.node_set(self.node, zid, "Flip Zipper Normal", flipnormal=not gzip_.record(gzip_.load(self.node), zid)["flipnormal"])
        elif item == "zipflipslider3d":
            out = gzip_.node_set(self.node, zid, "Flip Slider", flipslider=not gzip_.record(gzip_.load(self.node), zid)["flipslider"])
        elif item == "zipsym3d":
            if sew is None:
                return None
            out = self._run("Duplicate Symmetrically", gzip_.duplicate_symmetric, sew, zid, [self.node])
        elif item == "zipreset3d":
            out = gzip_.reset_placement(self.node, zid)
        elif item == "zipunzip3d":
            out = self.zip_unzip_dialog(ui)
        elif item == "zipprops3d":
            out = self.zip_properties3d(ui)
        elif item.startswith("zipshow_"):
            out = gzip_.show_part(self.node, zid, item[len("zipshow_"):])
        else:
            return None
        self._zip_push()
        self._say(dict(ACTIONS3D)[item], str(out)[:200])
        self._update()
        return out

    def zip_unzip_dialog(self, ui=None):
        """Unzip/Zip...: type the slider position (percent open; the second slider of a Two-Way zipper too)."""
        ui = ui or hou.ui
        data = gzip_.load(self.node)
        z = gzip_.record(data, self.zip_picked)
        button, vals = ui.readMultiInput("%s: how far open (0 closed, 100 open)" % z["name"], ("Slider (%)", "Second Slider (%, Two-Way)"),
                                         buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Unzip/Zip",
                                         initial_contents=("%.1f" % (z["slider"] * 100), "%.1f" % (z["slider2"] * 100)))
        if button != 0:
            return None
        try:
            a, b = float(vals[0]) / 100.0, float(vals[1] or 0) / 100.0
        except ValueError:
            self._say("Not a number", "Slider takes a percentage")
            return None
        return gzip_.node_set(self.node, self.zip_picked, "Unzip/Zip", slider=a, slider2=b)

    def zip_properties3d(self, ui=None):
        """Zipper Properties...: name, style, status of the picked zipper."""
        ui = ui or hou.ui
        data = gzip_.load(self.node)
        z = gzip_.record(data, self.zip_picked)
        button, vals = ui.readMultiInput("Zipper %d" % z["zid"], ("Name", "Style", "Status (active / freeze / inactive)"),
                                         buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Zipper Properties",
                                         initial_contents=(z["name"], z["style"], z["status"]))
        if button != 0:
            return None
        style = vals[1].strip()
        if style not in [s["name"] for s in data["styles"]]:
            self._say("No such style", "zipper styles: %s" % ", ".join(s["name"] for s in data["styles"]))
            return None
        return self._run("Zipper Properties", gzip_.node_set, self.node, self.zip_picked, "Zipper Properties",
                         name=vals[0].strip() or z["name"], style=style, status=vals[2].strip().lower())

    def zip_styles3d(self, ui=None):
        """Zipper Styles (MD: Zipper Style): a style, then Add / Copy / Rename / Reset / Delete / Assign to the picked
        zipper / Edit Values / Save / Open / Register Zipper OBJ.  -> what was done."""
        ui = ui or hou.ui
        data = gzip_.load(self.node)
        names = [s["name"] for s in data["styles"]]
        rows = ["%s  (%s, %s #%d, used %d)" % (s["name"], "Two-Way" if s["ways"] == "twoway" else "One-Way", s["type"].title(), s["gauge"],
                                               sum(1 for z in data["zippers"] if z["style"] == s["name"])) for s in data["styles"]]
        got_ = ui.selectFromList(rows, exclusive=True, title="Zipper Styles", message="A style, then what to do with it")
        if not got_:
            return None
        name = names[got_[0]]
        actions = ("Add", "Copy", "Rename...", "Reset", "Delete", "Assign to Picked Zipper", "Edit Values...", "Save Styles...", "Open Styles...",
                   "Register Zipper OBJ...", "Cancel")
        act = actions[ui.displayMessage("Zipper style %s" % name, buttons=actions, default_choice=0, close_choice=len(actions) - 1, title="Zipper Style")]
        E = lambda label, fn: self._run(label, gzip_.edit, self.node, label, fn)
        if act == "Cancel":
            return None
        if act == "Add":
            return E("Add Zipper Style", lambda d: gzip_.add_style(d))
        if act == "Copy":
            return E("Copy Zipper Style", lambda d: gzip_.copy_style(d, name))
        if act == "Rename...":
            button, new = ui.readInput("New name of %s" % name, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, initial_contents=name)
            return None if button != 0 else E("Rename Zipper Style", lambda d: gzip_.rename_style(d, name, new.strip()))
        if act == "Reset":
            return E("Reset Zipper Style", lambda d: gzip_.reset_style(d, name))
        if act == "Delete":
            return E("Delete Zipper Style", lambda d: gzip_.delete_style(d, name))
        if act == "Assign to Picked Zipper":
            if self.zip_picked is None:
                self._say("No zipper picked", "click a zipper first")
                return None
            return E("Assign Zipper Style", lambda d: gzip_.assign(d, name, [self.zip_picked]))
        if act == "Edit Values...":
            s = gzip_.style_of(data, name)
            labels = ("Ways (oneway / twoway)", "Type (plastic / nylon / metal)", "Gauge (3 / 5 / 8 / 10)", "Tape Width (mm)", "Tape Stretch / Bend (x)",
                      "Tape Weight (g / 100 mm)", "Teeth Weight (g / 100 mm)", "Slider Weight (g)", "Puller Weight (g)", "Bottom Stopper End (closed / open)",
                      "Fill Direction (up / down)", "Tape Thickness (mm)", "Tape Fold (degrees) / Fold Strength", "Slider Flip / Opposite Side (on / off)")
            init = (s["ways"], s["type"], str(s["gauge"]), "%.1f" % (s["tape"]["width"] * 1000), "%g %g" % (s["tape"]["stretch"], s["tape"]["bend"]),
                    "%g" % s["tape"]["weight"], "%g" % s["teeth"]["weight"], "%g" % s["slider"]["weight"], "%g" % s["puller"]["weight"], s["bottomstop"]["end"],
                    s["fill"], "%g" % (s["tape"]["thickness"] * 1000), "%g %g" % (s["tape"]["fold"], s["tape"]["foldstrength"]),
                    "%s %s" % ("on" if s["slider"]["flip"] else "off", "on" if s["slider"]["opposite"] else "off"))
            button, vals = ui.readMultiInput("Zipper style %s" % name, labels, buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                             title="Zipper Style Values", initial_contents=init)
            if button != 0:
                return None
            try:
                sb = [float(v) for v in vals[4].split()]
                kw = {"ways": vals[0].strip().lower(), "type": vals[1].strip().lower(), "gauge": int(float(vals[2])), "tape.width": float(vals[3]) / 1000.0,
                      "tape.stretch": sb[0], "tape.bend": sb[1], "tape.weight": float(vals[5]), "teeth.weight": float(vals[6]),
                      "slider.weight": float(vals[7]), "puller.weight": float(vals[8]), "bottomstop.end": vals[9].strip().lower()}
                if len(vals) > 13:
                    fs = [float(v) for v in vals[12].split()]
                    on = [w.strip().lower() in ("on", "1", "yes", "true") for w in vals[13].split()]
                    kw.update({"fill": vals[10].strip().lower(), "tape.thickness": float(vals[11]) / 1000.0, "tape.fold": fs[0], "tape.foldstrength": fs[1],
                               "slider.flip": on[0], "slider.opposite": on[1]})
            except (ValueError, IndexError):
                self._say("Not set", "numbers where numbers are asked")
                return None
            return E("Zipper Style Values", lambda d: gzip_.set_style(d, name, **kw))
        if act == "Save Styles...":
            path = ui.selectFile(title="Save Zipper Styles", pattern="*.json")
            return gzip_.save_styles(data, hou.text.expandString(path)) if path else None
        if act == "Open Styles...":
            path = ui.selectFile(title="Open Zipper Styles", pattern="*.json")
            return E("Open Zipper Styles", lambda d: gzip_.open_styles(d, hou.text.expandString(path))) if path else None
        if act == "Register Zipper OBJ...":
            path = ui.selectFile(title="Register Zipper OBJ", pattern="*.obj *.fbx *.bgeo *.bgeo.sc")
            if not path:
                return None
            button, vals = ui.readMultiInput("Register %s" % path, ("Part (teeth / slider / puller / topstop / bottomstop)", "Units of the file (mm / cm / m)", "Polygon Reduction (%)",
                                                                    "Axes: the file's axis for X across, Y out of the cloth, Z up the zipper"),
                                             buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Register Zipper OBJ",
                                             initial_contents=("slider", "mm", "0", "x y z"))
            if button != 0:
                return None
            return E("Register Zipper OBJ", lambda d: gzip_.register_obj(d, name, vals[0].strip().lower(), hou.text.expandString(path), vals[1].strip(), float(vals[2] or 0),
                                                                         vals[3] if len(vals) > 3 and vals[3].strip() else "x y z"))
        return None

    # ---- keys and drawing
    def zip_key(self, key):
        if key in ("esc", "escape") and (self.zip_picked is not None or self.zip_drag is not None):
            self.zip_picked = self.zip_drag = None
            self._say("Nothing picked")
            self._update()
            return True
        if key in ("del", "delete", "backspace") and self.zip_picked is not None:
            return self.zip_action3d("zipdelete3d") is not None
        return False

    def _zip_shown(self, shown):
        if self.mode3d not in ZIP_MODES:
            return shown
        lines = []
        if self.zip_picked is not None:
            fr, _ = self._zip_frames()
            f = fr.get(self.zip_picked)
            if f is not None:
                lines.append(f["path"])
        shown["zipsel"] = _lines(lines)
        g = self._zip_gizmo()
        if g is not None:
            parts = g[0]
            for k in "012":
                shown["g" + k] = _lines([parts[n] for n in ("a" + k, "r" + k) if n in parts])
            shown["gp"] = _lines([parts["q0"]])
            if self.zip_hot in parts:
                shown["gactive"] = _lines([parts[self.zip_hot]])
        return shown
