"""Buttons, buttonholes and topstitches in the two viewer states (MD: 27. Button, 25. Topstitch): Trim2D is mixed into
the pattern tool (houdini/viewer_states/garment_pattern_edit.py), Trim3D into the 3D tool (garment_shape_drag.py).
Their edits are garment_trim's, made on the panels as the tool holds them (2D) or on the Garment Pattern node of the
garment (3D), each one undo step.

2D tools (tool strip and menu; Shift adds to the selection):
  Button / Buttonhole        click on the cloth of a panel: one of the current style (Styles... > Make Current).
  Select/Move Button         click a button or buttonhole (Shift: more), drag to move it (Shift while releasing: its
                             fastened partner moves too), F1 / arrow keys as the pattern's, Del deletes it.
  Fasten Button              click a button, then a buttonhole (or the other way): fastened; the same pair again
                             unfastens it.  A drag from one button over others to the buttonholes pairs them all.
  Segment Topstitch          click an outline segment or an internal line: a topstitch along all of it; Shift+click
                             the next segment: the last topstitch goes on over it.
  Free Topstitch             click where it starts on an outline segment or internal line, then where it ends (the
                             outline followed counter-clockwise from the first to the second).
  Seamline Topstitch         click a sewn segment: a topstitch on both sides of that seam (over its sewn stretches).
  Edit Topstitch             click a topstitch (Shift: more), drag along its line to move it; menu Edit Topstitch...:
                             start / end (%), length (mm), offset (mm), side, style, Extend.
Menu (right mouse button): Properties of the selected buttons / buttonholes, Styles... (style list: create, copy,
edit, apply, apply new, reset, delete, delete unused, Register Custom OBJ / Image, make current), Create Buttons /
Buttonholes along Pattern..., Duplicate as Button / Buttonhole to Symmetric Pattern, Copy to Symmetric Pattern,
Copy / Paste... / Mirror Paste, Delete, Reset 3D Position, Activate / Deactivate, Fix / Unfix, Sewing Layer Count...,
Flip, Align, Evenly Divide, Group / Ungroup, Fasten / Unfasten selected, 2D Measurement, Show / Hide (Display).

3D (the 3D tool's Edit 3D menu, modes): Button / Buttonhole (click on the garment), Fasten (a button, then a
buttonhole), Move Button (press on a button or buttonhole and drag over the cloth; released on another panel a button
goes there), Segment Topstitch (click near an edge or internal line), and on the picked or nearest objects Reset 3D
Position, Delete, Activate, Flip; Show Button / Buttonhole / Topstitch (Garment Sim's Display)."""
import copy
import math
import time

import hou

import garment_pattern as gp
import garment_trim as gt

TOOLS2D = (("button", "Button", "", "Button: click on the cloth of a panel to place one (Styles... > Make Current chooses its style)"),
           ("buttonhole", "Buttonhole", "", "Buttonhole: click on the cloth of a panel to place one"),
           ("bselect", "Select/Move Button", "", "Select/Move Button: click a button or buttonhole (Shift: more), drag to move it (Shift: its fastened partner too), Del deletes"),
           ("fasten", "Fasten Button", "", "Fasten Button: click a button, then a buttonhole (again: unfasten); drag across buttons to buttonholes to fasten them in order"),
           ("stitch", "Segment Topstitch", "", "Segment Topstitch: click a segment or internal line (Shift: carry the last topstitch on over the next segment)"),
           ("freestitch", "Free Topstitch", "", "Free Topstitch: click where it starts on a segment, then where it ends"),
           ("seamstitch", "Seamline Topstitch", "", "Seamline Topstitch: click a sewn segment: both sides of the seam are topstitched"),
           ("editstitch", "Edit Topstitch", "", "Edit Topstitch: click a topstitch (Shift: more), drag along it to move it, Del deletes; menu Edit Topstitch..."))
TRIM_TOOLS = tuple(t[0] for t in TOOLS2D)
MENU2D = (("trimprops", "Button / Buttonhole Properties..."), ("trimstyles", "Button / Buttonhole / Topstitch Styles..."),
          ("trimalong", "Create Buttons along Pattern..."), ("trimalonghole", "Create Buttonholes along Pattern..."),
          ("trimsym", "Duplicate as Button / Buttonhole to Symmetric Pattern"), ("trimsymcopy", "Copy to Symmetric Pattern"),
          ("trimcopy", "Copy (Ctrl+C)"), ("trimpaste", "Paste... (Ctrl+V)"), ("trimmirror", "Mirror Paste"),
          ("trimdelete", "Delete"), ("trimreset3d", "Reset 3D Position"), ("trimactive", "Activate / Deactivate"), ("trimfix", "Fix / Unfix"),
          ("trimlayers", "Sewing Layer Count..."), ("trimflip", "Flip"), ("trimalignx", "Align Vertically"), ("trimaligny", "Align Horizontally"),
          ("trimdistribute", "Evenly Divide"), ("trimgroup", "Group Select"), ("trimungroup", "Ungroup"),
          ("trimfasten", "Fasten Selected"), ("trimunfasten", "Unfasten Selected"), ("trimmeas", "2D Measurement"),
          ("stitchedit", "Edit Topstitch..."), ("stitchflip", "Flip Topstitch Side"), ("stitchsym", "Copy Topstitch to Symmetric Pattern"),
          ("stitchstyle", "Apply Style to Topstitch..."))
SHOW = (("showbuttons", "Show Button", True), ("showholes", "Show Buttonhole", True), ("showstitches", "Show Topstitch", True))
LINES2D = (("trimbutton", (0.95, 0.85, 0.55), 2.0, False), ("trimhole", (0.55, 0.8, 1.0), 2.0, False), ("trimstitch", (1.0, 0.85, 0.3), 1.0, False),
           ("trimoff", (0.5, 0.5, 0.5), 1.0, True), ("trimsel", (1.0, 0.95, 0.2), 3.0, False), ("trimhover", (1.0, 1.0, 1.0), 3.0, False),
           ("trimfastened", (0.4, 1.0, 0.55), 1.0, True), ("trimmeas", (0.75, 0.45, 1.0), 1.0, True))
KIND_NAMES = {"button": "Button", "hole": "Buttonhole", "stitch": "Topstitch"}
STYLE_ACTIONS = ("Make Current", "Edit...", "Create Additional Style", "Copy", "Apply to Selected", "Apply New Style to Selected", "Reset",
                 "Delete", "Delete Unused Styles", "Register Custom OBJ as Button...", "Register Custom Image as Buttonhole...")
PICK3D = 0.012                                         # m in pattern space: a 3D click this near a button or buttonhole takes it


def _t_on(line, q):
    """(fraction of the length of polyline `line` at its point nearest q, distance)."""
    best, run, total = None, 0.0, 0.0
    steps = list(zip(line, line[1:]))
    total = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in steps)
    for a, b in steps:
        d, c = gp._seg_near(q, a, b)
        if best is None or d < best[0]:
            best = (d, run + math.hypot(c[0] - a[0], c[1] - a[1]))
        run += math.hypot(b[0] - a[0], b[1] - a[1])
    return (best[1] / max(total, 1e-12), best[0]) if best else (0.0, 1e9)


def _number(text, default=None):
    v = gp.number(text)
    return default if v is None else v


def _flag(text, default=False):
    t = str(text).strip().lower()
    if t in ("1", "on", "yes", "true", "y"):
        return True
    if t in ("0", "off", "no", "false", "n"):
        return False
    return default


def trim_geometry(panels, styles, sel=None, hover=None, delta=None, show=None):
    """The 2D drawing of the trim: {drawable key: polylines}.  sel: {kind: ids} drawn bold; hover (kind, id);
    delta: (dx, dy) the selected objects are being dragged; show: {"button", "hole", "stitch": bool}."""
    sel = sel or {}
    show = show or {"button": True, "hole": True, "stitch": True}
    out = {k: [] for k, _, _, _ in LINES2D}
    holes = {}
    for p in panels:
        for h in p.get("holes") or ():
            st = gt.style_of(styles, "hole", h.get("style") or gt.DEFAULT["hole"])
            hh = dict(h)
            if delta and h["hid"] in sel.get("hole", ()):
                hh["pos"] = [h["pos"][0] + delta[0], h["pos"][1] + delta[1]]
            holes[h["hid"]] = gt.bind_point(hh, st)
            if not show.get("hole", True):
                continue
            r = gt.hole_rings(hh, st)
            lines = [r["inner"] + r["inner"][:1], r["outer"] + r["outer"][:1]]
            key = "trimhole" if h.get("active", True) else "trimoff"
            out[key] += lines
            if h["hid"] in sel.get("hole", ()):
                out["trimsel"] += lines
            if hover == ("hole", h["hid"]):
                out["trimhover"] += lines
    for p in panels:
        for b in p.get("buttons") or ():
            st = gt.style_of(styles, "button", b.get("style") or gt.DEFAULT["button"])
            bb = dict(b)
            if delta and b["bid"] in sel.get("button", ()):
                bb["pos"] = [b["pos"][0] + delta[0], b["pos"][1] + delta[1]]
            if b.get("fasten") in holes:
                out["trimfastened"].append([tuple(bb["pos"]), holes[b["fasten"]]])
            if not show.get("button", True):
                continue
            lines = gt.button_outline(bb, st)
            key = "trimbutton" if b.get("active", True) else "trimoff"
            out[key] += lines
            if b["bid"] in sel.get("button", ()):
                out["trimsel"] += lines[:1]
            if hover == ("button", b["bid"]):
                out["trimhover"] += lines[:1]
    for p in panels:
        for t in p.get("stitches") or ():
            if not show.get("stitch", True):
                continue
            try:
                lines = gt.stitch_lines(panels, p, t, styles)
                base = gt.stitch_base(p, panels, t)[0]
            except ValueError:
                continue
            out["trimstitch"] += [[tuple(q) for q in l] for l in lines]
            if t["tid"] in sel.get("stitch", ()):
                out["trimsel"].append(base)
            if hover == ("stitch", t["tid"]):
                out["trimhover"].append(base)
    for kind in ("button", "hole"):
        for p, o in gt.objects(panels, kind):
            if o.get("meas"):
                for k_, (d, a, b) in gt.measure(panels, kind, o[gt.ID[kind]]).items():
                    out["trimmeas"].append([tuple(a), tuple(b)])
    return out


class Trim2D(object):
    """The trim tools of the pattern tool (a mixin of garment_pattern_edit.State)."""

    def _trim_init(self):
        self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
        self.trim_hover, self.trim_drag, self.trim_first, self.trim_delta = None, None, None, None
        self.trim_style = dict(gt.DEFAULT)                 # the style the Button / Buttonhole / Topstitch tools make
        self.trim_clip = None

    def _trim_reset(self):
        self.trim_hover, self.trim_drag, self.trim_first, self.trim_delta = None, None, None, None

    # ---- what is under the pointer
    def _trim_hit(self, pos, kinds=("button", "hole")):
        """(kind, id) of the button / buttonhole whose outline holds pos (or nearest within the pick radius)."""
        styles = gt.load_styles(self.node)
        r = self._radius()
        best = None
        for kind in [k for k in kinds if k != "stitch"]:
            for p, o in gt.objects(self.panels, kind):
                st = gt.style_of(styles, kind, o.get("style") or gt.DEFAULT[kind])
                d = math.hypot(o["pos"][0] - pos[0], o["pos"][1] - pos[1]) - st["width"] / 2
                if d <= r and (best is None or d < best[0]):
                    best = (d, kind, o[gt.ID[kind]])
        if "stitch" in kinds:
            s = gt.stitch_at(self.panels, pos, r)
            if s is not None and (best is None or s[2] < best[0]):
                best = (s[2], "stitch", s[1]["tid"])
        return best and best[1:]

    def _trim_ids(self, kind):
        return sorted(self.trim_sel.get(kind) or ())

    def _trim_edit(self, label, fn, *args, **kwargs):
        """fn(self.panels, counter, ...) and the result stored as one undo step.  -> fn's result (None when refused)."""
        counter = [self.nextid]
        before = copy.deepcopy(self.panels)
        try:
            out = fn(self.panels, counter, *args, **kwargs)
        except ValueError as e:
            self.panels = before
            self._say("Not done", str(e))
            return None
        self.nextid = counter[0]
        self._commit(label)
        return out

    # ---- mouse
    def _trim_locate(self, pos, kinds):
        hit = self._trim_hit(pos, kinds)
        if hit != self.trim_hover:
            self.trim_hover = hit
            self._redraw()
        return False

    def _m_button(self, reason, pos, shift, ctrl, screen):
        return self._place_trim("button", reason, pos)

    def _m_buttonhole(self, reason, pos, shift, ctrl, screen):
        return self._place_trim("hole", reason, pos)

    def _place_trim(self, kind, reason, pos):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        o = self.place_trim(kind, pos)
        return o is not None

    def place_trim(self, kind, pos):
        """Button / Buttonhole tool: one at pos on the panel there.  -> the object or None."""
        pi = self._hit_panel(pos)
        if pi is None:
            self._say("Not on a panel", "click on the cloth of a panel")
            return None
        o = self._trim_edit("Create " + KIND_NAMES[kind], lambda P, c: gt.add(P, c, kind, self.panels[pi]["name"], pos, style=self.trim_style[kind]))
        if o is not None:
            self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
            self.trim_sel[kind] = {o[gt.ID[kind]]}
            self._say("%s %d" % (KIND_NAMES[kind], o[gt.ID[kind]]), "%s %d on %s at (%.1f, %.1f) mm, style %s" % (
                KIND_NAMES[kind], o[gt.ID[kind]], self.panels[pi]["name"], pos[0] * 1000, pos[1] * 1000, o["style"]))
            self._redraw()
        return o

    def _m_bselect(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return self._trim_locate(pos, ("button", "hole"))
        if reason in (R.Start, R.Picked):
            hit = self._trim_hit(pos, ("button", "hole"))
            if hit is None:
                if not shift:
                    self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
                self._redraw()
                return True
            kind, oid = hit
            if shift and reason == R.Picked:               # Shift+click toggles it; Shift+drag keeps it (its partner moves too)
                self.trim_sel[kind] ^= {oid}
            elif shift:
                self.trim_sel[kind] |= {oid}
            elif reason == R.Picked or oid not in self.trim_sel[kind]:   # a press on the selection drags all of it
                self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
                self.trim_sel[kind] = {oid}
            if reason == R.Start:
                self.trim_drag = {"start": pos}
            self._redraw()
            return True
        if self.trim_drag is None:
            return False
        dx, dy = pos[0] - self.trim_drag["start"][0], pos[1] - self.trim_drag["start"][1]
        if reason == R.Active:
            self.trim_delta = (dx, dy)
            self._redraw()
            return True
        if reason == R.Changed:
            self.trim_drag, self.trim_delta = None, None
            self.drag_end = time.monotonic()
            if math.hypot(dx, dy) > self._radius(2):
                self.move_trim(dx, dy, with_partner=shift)
            self._redraw()
            return True
        return False

    def move_trim(self, dx, dy, with_partner=False):
        """Move the selected buttons and buttonholes (m).  -> the moved ids."""
        def fn(P, c):
            moved = []
            for kind in ("button", "hole"):
                if self.trim_sel[kind]:
                    moved += gt.move(P, kind, self._trim_ids(kind), dx, dy, with_partner)
            return moved
        out = self._trim_edit("Move Button", fn)
        if out is not None:
            self._say("Moved %d" % len(out), "moved by (%.1f, %.1f) mm" % (dx * 1000, dy * 1000))
        return out

    def _m_fasten(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return self._trim_locate(pos, ("button", "hole"))
        if reason == R.Start:
            hit = self._trim_hit(pos, ("button",))
            self.trim_drag = {"start": pos, "buttons": [hit[1]] if hit else [], "holes": []}
            return True
        if reason == R.Active and self.trim_drag is not None:   # a drag over many: the buttons, then the buttonholes
            hit = self._trim_hit(pos, ("button", "hole"))
            if hit is not None:
                key = "buttons" if hit[0] == "button" else "holes"
                if hit[1] not in self.trim_drag[key]:
                    self.trim_drag[key].append(hit[1])
            return True
        if reason == R.Changed and self.trim_drag is not None:
            d, self.trim_drag = self.trim_drag, None
            self.drag_end = time.monotonic()
            if len(d["buttons"]) > 1 or len(d["holes"]) > 1:
                return bool(self.fasten_drag(d["buttons"], d["holes"]))
            hit = self._trim_hit(pos, ("button", "hole"))
            return self.fasten_click(hit) if hit else True
        if reason == R.Picked and self._click(reason):
            hit = self._trim_hit(pos, ("button", "hole"))
            if hit is None:
                self.trim_first = None
                self._say("Click a button or buttonhole")
                return True
            return self.fasten_click(hit)
        return False

    def fasten_click(self, hit):
        """Fasten Button: the first click takes a button or buttonhole, the second its partner (toggled)."""
        if self.trim_first is None or self.trim_first[0] == hit[0]:
            self.trim_first = hit
            self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
            self.trim_sel[hit[0]] = {hit[1]}
            self._say("%s %d" % (KIND_NAMES[hit[0]], hit[1]), "now click the %s to fasten it to" % ("buttonhole" if hit[0] == "button" else "button"))
            self._redraw()
            return True
        first, self.trim_first = self.trim_first, None
        bid, hid = (first[1], hit[1]) if first[0] == "button" else (hit[1], first[1])
        on = self._trim_edit("Fasten", lambda P, c: gt.toggle_fasten(P, bid, hid))
        if on is not None:
            self._say("Fastened" if on else "Unfastened", "button %d %s buttonhole %d" % (bid, "and" if on else "no longer fastened to", hid))
        return True

    def fasten_drag(self, bids, hids):
        out = self._trim_edit("Fasten", lambda P, c: gt.fasten_many(P, bids, hids))
        if out is not None:
            self._say("Fastened %d" % len(out), ", ".join("button %d - buttonhole %d" % p for p in out))
        return out

    def _edge_click(self, pos):
        """(panel index, edge id, polyline, fraction, is internal) of the segment or internal line at pos, or None."""
        e = self._hit_edge(pos, self._radius())
        if e is None:
            return None
        pi, k, run, span, q = e
        line = self._alines(pi)[k][3]
        t, _ = _t_on([(p[0], p[1]) for p in line], pos)
        return pi, self._alines(pi)[k][2], line, t, k >= len(self.lines[pi])

    def _m_stitch(self, reason, pos, shift, ctrl, screen):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click a segment or an internal line")
            return True
        last = getattr(self, "trim_last_stitch", None)
        if shift and last is not None:
            return self.extend_stitch(last, e[1]) is not None
        return self.segment_stitch(e[1]) is not None

    def segment_stitch(self, eid):
        o = self._trim_edit("Segment Topstitch", lambda P, c: gt.add_stitch(P, c, [eid], (0.0, 1.0), style=self.trim_style["stitch"]))
        if o is not None:
            self.trim_last_stitch = o["tid"]
            self.trim_sel = {"button": set(), "hole": set(), "stitch": {o["tid"]}}
            self._say("Topstitch %d" % o["tid"], "on segment %d, style %s" % (eid, o["style"]))
        return o

    def extend_stitch(self, tid, eid):
        def fn(P, c):
            p, o = gt.find(P, "stitch", tid)
            if o is None:
                raise ValueError("no topstitch %s" % tid)
            edges = o["edges"] + [eid]
            gt._chain(P, edges)                          # consecutive, one pattern
            L0 = gt._length(gt._chain(P, o["edges"])[2])
            L1 = gt._length(gt._chain(P, edges)[2])
            o["range"] = [o["range"][0] * L0 / L1, 1.0]
            o["edges"] = edges
            return o
        o = self._trim_edit("Segment Topstitch", fn)
        if o is not None:
            self._say("Topstitch %d" % tid, "carried on over segment %d" % eid)
        return o

    def _m_freestitch(self, reason, pos, shift, ctrl, screen):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click a segment or an internal line")
            return True
        if self.trim_first is None:
            self.trim_first = e
            self._say("Start", "now click where the topstitch ends")
            return True
        first, self.trim_first = self.trim_first, None
        return self.free_stitch(first[1], first[3], e[1], e[3]) is not None

    def free_stitch(self, e0, t0, e1, t1):
        """Free Topstitch from fraction t0 of edge e0 to t1 of e1 (the outline followed counter-clockwise; on one
        internal line: between the two places).  -> the topstitch."""
        def fn(P, c):
            o0, o1 = gp.edge_owner(P, e0), gp.edge_owner(P, e1)
            if o0 is None or o1 is None or o0[0] is not o1[0]:
                raise ValueError("the start and the end are on one pattern")
            if e0 == e1:
                return gt.add_stitch(P, c, [e0], (min(t0, t1), max(t0, t1)), style=self.trim_style["stitch"])
            if o0[1] is not None or o1[1] is not None:
                raise ValueError("a Free Topstitch over several segments follows the outline")
            edges = gt.outline_chain(o0[0], e0, e1)
            lens = [gt._length(gt.edge_line(P, e)[2]) for e in edges]
            L = sum(lens)
            return gt.add_stitch(P, c, edges, (t0 * lens[0] / L, (L - lens[-1] + t1 * lens[-1]) / L), style=self.trim_style["stitch"])
        o = self._trim_edit("Free Topstitch", fn)
        if o is not None:
            self.trim_sel = {"button": set(), "hole": set(), "stitch": {o["tid"]}}
            self._say("Topstitch %d" % o["tid"], "over %d segments, %.0f - %.0f %%" % (len(o["edges"]), o["range"][0] * 100, o["range"][1] * 100))
        return o

    def _m_seamstitch(self, reason, pos, shift, ctrl, screen):
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        e = self._edge_click(pos)
        if e is None:
            self._say("No segment there", "click a sewn segment")
            return True
        return self.seam_stitch(e[1], e[3]) is not None

    def seam_stitch(self, eid, t=0.5):
        """Seamline Topstitch on the seam that sews edge `eid` at fraction t.  -> (side a, side b)."""
        sew = gp.downstream(self.node) if self.node is not None else None
        row = None
        for r in gp.seam_rows(sew) if sew is not None else ():
            for e, rng in ((r["a"], r["ra"]), (r["b"], r["rb"])):
                if e == eid and rng[0] - 1e-6 <= t <= rng[1] + 1e-6:
                    row = r
        if row is None:
            self._say("Not sewn", "segment %d is not sewn there (Garment Sew)" % eid)
            return None
        out = self._trim_edit("Seamline Topstitch", lambda P, c: gt.seamline_stitch(P, c, row, style=self.trim_style["stitch"]))
        if out is not None:
            self.trim_sel = {"button": set(), "hole": set(), "stitch": {out[0]["tid"], out[1]["tid"]}}
            self._say("Seamline Topstitch", "topstitches %d and %d on both sides of the seam" % (out[0]["tid"], out[1]["tid"]))
        return out

    def _m_editstitch(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        if reason == R.Located:
            return self._trim_locate(pos, ("stitch",))
        if reason in (R.Start, R.Picked):
            hit = self._trim_hit(pos, ("stitch",))
            if hit is None:
                if not shift:
                    self.trim_sel["stitch"] = set()
                self._redraw()
                return True
            if shift and reason == R.Picked:
                self.trim_sel["stitch"] ^= {hit[1]}
            elif shift:
                self.trim_sel["stitch"] |= {hit[1]}
            elif reason == R.Picked or hit[1] not in self.trim_sel["stitch"]:
                self.trim_sel["stitch"] = {hit[1]}
            if reason == R.Start:
                self.trim_drag = {"start": pos, "tid": hit[1]}
            self._redraw()
            return True
        if self.trim_drag is None:
            return False
        if reason == R.Changed:
            d, self.trim_drag = self.trim_drag, None
            self.drag_end = time.monotonic()
            p, o = gt.find(self.panels, "stitch", d["tid"])
            if o is not None:
                line = gt._chain(self.panels, o["edges"])[2]
                L = gt._length(line)
                s = (_t_on(line, pos)[0] - _t_on(line, d["start"])[0]) * L
                if abs(s) > self._radius(2):
                    self.edit_stitch(d["tid"], move=s)
            return True
        return reason == R.Active

    def edit_stitch(self, tid, **kw):
        o = self._trim_edit("Edit Topstitch", lambda P, c: gt.edit_stitch(P, tid, **kw))
        if o is not None:
            self._say("Topstitch %d" % tid, "%.0f - %.0f %%, offset %s, %s side" % (o["range"][0] * 100, o["range"][1] * 100,
                                                                                    "the style's" if o.get("offset") is None else "%.1f mm" % (o["offset"] * 1000),
                                                                                    "other" if o.get("flip") else "its"))
        return o

    # ---- keys
    def _trim_key(self, key):
        if key in ("del", "delete", "backspace"):
            self.delete_trim()
        elif key == "ctrl+c":
            self.trim_menu("trimcopy")
        elif key == "ctrl+v":
            self.trim_menu("trimpaste")
        elif key == "ctrl+r":                              # Mirror Paste
            self.trim_menu("trimmirror")
        elif key in ("esc", "escape") and (self.trim_first is not None or any(self.trim_sel.values())):
            self.trim_first = None
            self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
            self._redraw()
        elif key == "f1" and (self.trim_sel["button"] or self.trim_sel["hole"]):
            b, vals = hou.ui.readMultiInput("Move the selected buttons / buttonholes", ("X (mm)", "Y (mm)"), buttons=("OK", "Cancel"),
                                            default_choice=0, close_choice=1, title="Move by Distance", initial_contents=("0", "0"))
            if b == 0:
                self.move_trim(_number(vals[0], 0.0) / 1000.0, _number(vals[1], 0.0) / 1000.0)
        elif key.split("+")[-1] in ("uparrow", "downarrow", "leftarrow", "rightarrow") and (self.trim_sel["button"] or self.trim_sel["hole"]):
            dx, dy = {"uparrow": (0, 1), "downarrow": (0, -1), "leftarrow": (-1, 0), "rightarrow": (1, 0)}[key.split("+")[-1]]
            step = self.node.evalParm("arrowstep") * (10 if key.startswith("shift+") else 1)
            self.move_trim(dx * step, dy * step)
        else:
            return False
        return True

    def delete_trim(self):
        n = sum(len(v) for v in self.trim_sel.values())
        if not n:
            self._say("Nothing selected", "select buttons, buttonholes or topstitches first")
            return 0
        sel = {k: sorted(v) for k, v in self.trim_sel.items()}
        out = self._trim_edit("Delete Button", lambda P, c: sum(gt.delete(P, k, ids) for k, ids in sel.items() if ids))
        self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
        self._say("Deleted %d" % (out or 0))
        self._redraw()
        return out or 0

    # ---- menu
    def _sel_edge_for_menu(self):
        if len(self.sel_edges) == 1:
            return next(iter(self.sel_edges))
        if self.menu_at is not None and self.menu_at[1] is not None:
            return self.menu_at[1]
        e = self._edge_click(self.pointer) if self.pointer is not None else None
        return e[1] if e else None

    def trim_menu(self, item, ui=None):
        """An item of the Button / Topstitch menu on the selection.  -> what it did (None: nothing)."""
        ui = ui or hou.ui
        b_ids, h_ids, t_ids = self._trim_ids("button"), self._trim_ids("hole"), self._trim_ids("stitch")
        both = [("button", b_ids), ("hole", h_ids)]
        if item == "trimprops":
            return self.trim_properties(ui)
        if item == "trimstyles":
            return self.style_dialog(ui)
        if item in ("trimalong", "trimalonghole"):
            return self.along_dialog("button" if item == "trimalong" else "hole", ui)
        if item in ("trimsym", "trimsymcopy"):
            swap = item == "trimsym"

            def fn(P, c):
                out = []
                for kind, ids in both:
                    if ids:
                        out += gt.duplicate_symmetric(P, c, kind, ids, swap)
                if t_ids and not swap:
                    out += [(None, o) for o in gt.symmetric_stitches(P, c, t_ids)]
                return out
            out = self._trim_edit("Duplicate to Symmetric Pattern", fn)
            if out is not None:
                self._say("%d made" % len(out), "on the symmetric patterns")
            return out
        if item == "stitchsym":
            out = self._trim_edit("Copy Topstitch to Symmetric Pattern", lambda P, c: gt.symmetric_stitches(P, c, t_ids))
            return out
        if item == "trimcopy":
            kind, ids = next(((k, i) for k, i in both if i), (None, None))
            if kind is None:
                self._say("Nothing to copy", "select buttons or buttonholes (Select/Move Button)")
                return None
            self.trim_clip = gt.copy_objects(self.panels, kind, ids)
            self._say("Copied %d" % len(ids))
            return self.trim_clip
        if item in ("trimpaste", "trimmirror"):
            if not self.trim_clip:
                self._say("Nothing copied", "Copy (Ctrl+C) buttons or buttonholes first")
                return None
            at = self.pointer or self.trim_clip["centre"]
            pi = self._hit_panel(at)
            if pi is None:
                self._say("Not on a panel", "open the menu (or press Ctrl+V) over the panel to paste on")
                return None
            count, step = 1, (0.0, 0.0)
            if item == "trimpaste":
                b, vals = ui.readMultiInput("Paste %d %s(s)" % (len(self.trim_clip["items"]), KIND_NAMES[self.trim_clip["kind"]].lower()),
                                            ("Number of Copies", "Interval X (mm)", "Interval Y (mm)"), buttons=("OK", "Cancel"),
                                            default_choice=0, close_choice=1, title="Paste", initial_contents=("1", "0", "-20"))
                if b != 0:
                    return None
                count, step = int(_number(vals[0], 1)), (_number(vals[1], 0.0) / 1000.0, _number(vals[2], 0.0) / 1000.0)
            out = self._trim_edit("Paste", lambda P, c: gt.paste(P, c, self.trim_clip, self.panels[pi]["name"], at, count, step, item == "trimmirror"))
            if out is not None:
                kind = self.trim_clip["kind"]
                self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
                self.trim_sel[kind] = {o[gt.ID[kind]] for o in out}
                self._say("Pasted %d" % len(out))
            return out
        if item == "trimdelete":
            return self.delete_trim()
        if item == "trimreset3d":
            return self._trim_edit("Reset 3D Position", lambda P, c: gt.reset_3d(P, "button", b_ids))
        if item in ("trimactive", "trimfix", "trimflip"):
            key = {"trimactive": "active", "trimfix": "fixed", "trimflip": "flip"}[item]

            def fn(P, c):
                n = 0
                for kind, ids in both:
                    for p, o in gt.objects(P, kind):
                        if o[gt.ID[kind]] in ids:
                            o[key] = not o.get(key, key == "active")
                            n += 1
                return n
            n = self._trim_edit(dict(MENU2D)[item], fn)
            self._say("%s: %d" % (dict(MENU2D)[item], n or 0))
            return n
        if item == "trimlayers":
            b, vals = ui.readMultiInput("Sewing layer count of the selected buttons / buttonholes", ("Layers (1-10)",), buttons=("OK", "Cancel"),
                                        default_choice=0, close_choice=1, title="Sewing Layer Count", initial_contents=("2",))
            if b != 0:
                return None
            n = int(_number(vals[0], 2))
            return self._trim_edit("Sewing Layer Count", lambda P, c: sum(gt.set_props(P, k, ids, layers=n) for k, ids in both if ids))
        if item in ("trimalignx", "trimaligny"):
            return self._trim_edit("Align", lambda P, c: sum(gt.align(P, k, ids, "x" if item == "trimalignx" else "y") for k, ids in both if ids))
        if item == "trimdistribute":
            return self._trim_edit("Evenly Divide", lambda P, c: sum(gt.distribute(P, k, ids) for k, ids in both if ids))
        if item == "trimgroup":
            for kind, ids in both:
                for i in ids:
                    self.trim_sel[kind] |= set(gt.group_of(self.panels, kind, i))
            self._redraw()
            return {k: sorted(v) for k, v in self.trim_sel.items()}
        if item == "trimungroup":
            return self._trim_edit("Ungroup", lambda P, c: sum(gt.ungroup(P, k, ids) for k, ids in both if ids))
        if item == "trimfasten":
            return self.fasten_drag(b_ids, h_ids)
        if item == "trimunfasten":
            return self._trim_edit("Unfasten", lambda P, c: [gt.unfasten(P, b) for b in b_ids] + [
                gt.unfasten(P, o["bid"]) for _, o in gt.objects(P, "button") if o.get("fasten") in h_ids])
        if item == "trimmeas":
            return self._trim_edit("2D Measurement", lambda P, c: sum(gt.set_props(P, k, ids, meas=not all(
                o.get("meas") for p, o in gt.objects(P, k) if o[gt.ID[k]] in ids)) for k, ids in both if ids))
        if item == "stitchedit":
            return self.stitch_dialog(ui)
        if item == "stitchflip":
            return self._trim_edit("Flip Topstitch", lambda P, c: [gt.edit_stitch(P, t, flip=not gt.find(P, "stitch", t)[1].get("flip")) for t in t_ids])
        if item == "stitchstyle":
            names = [s["name"] for s in gt.load_styles(self.node)["stitch"]]
            pick = ui.selectFromList(names, exclusive=True, title="Apply Style to Topstitch", message="Style for %d topstitches" % len(t_ids))
            if not pick:
                return None
            return gt.apply_style(self.node, "stitch", names[pick[0]], t_ids) if t_ids else None
        return None

    def trim_properties(self, ui=None):
        """Button / Buttonhole Property Setting of the selected ones (the first one's values shown).  -> how many set."""
        ui = ui or hou.ui
        for kind in ("button", "hole"):
            ids = self._trim_ids(kind)
            if not ids:
                continue
            o = gt.find(self.panels, kind, ids[0])[1]
            if kind == "button":
                labels = ("Angle (deg)", "Thread Length (mm, 0-10)", "Collision (0/1)", "Style", "Sewing Layers", "Flip (0/1)", "Active (0/1)", "Fixed (0/1)",
                          "3D Offset X / Y / Z (mm)")
                init = ("%g" % o["angle"], "%g" % (o["thread"] * 1000), "%d" % o["collide"], o.get("style") or gt.DEFAULT[kind], "%d" % o["layers"],
                        "%d" % o["flip"], "%d" % o["active"], "%d" % o["fixed"], " ".join("%g" % (v * 1000) for v in o.get("lift") or (0, 0, 0)))
            else:
                labels = ("Angle (deg)", "Z Offset (mm)", "Bind Position (0-1)", "Style", "Sewing Layers", "Flip (0/1)", "Active (0/1)", "Fixed (0/1)")
                init = ("%g" % o["angle"], "%g" % (o["zoff"] * 1000), "%g" % o["bind"], o.get("style") or gt.DEFAULT[kind], "%d" % o["layers"],
                        "%d" % o["flip"], "%d" % o["active"], "%d" % o["fixed"])
            b, vals = ui.readMultiInput("%d %s(s): %s" % (len(ids), KIND_NAMES[kind].lower(), ", ".join(map(str, ids))), labels,
                                        buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="%s Properties" % KIND_NAMES[kind],
                                        initial_contents=init)
            if b != 0:
                return 0
            styles = [s["name"] for s in gt.load_styles(self.node)[kind]]
            if vals[3].strip() not in styles:
                self._say("Not set", "no %s style %r (%s)" % (KIND_NAMES[kind].lower(), vals[3], ", ".join(styles)))
                return 0
            common = dict(angle=_number(vals[0]), style=vals[3].strip(), layers=int(_number(vals[4], o["layers"])), flip=_flag(vals[5], o["flip"]),
                          active=_flag(vals[6], o["active"]), fixed=_flag(vals[7], o["fixed"]))
            if kind == "button":
                lift = [(_number(v, 0.0) / 1000.0) for v in (vals[8].replace(",", " ").split() + ["0", "0", "0"])[:3]]
                th = _number(vals[1])
                common.update(thread=None if th is None else th / 1000.0, collide=_flag(vals[2], o["collide"]), lift=lift)
            else:
                z = _number(vals[1])
                common.update(zoff=None if z is None else z / 1000.0, bind=_number(vals[2]))
            n = self._trim_edit("%s Properties" % KIND_NAMES[kind], lambda P, c: gt.set_props(P, kind, ids, **common))
            self._say("Set %d" % (n or 0), "%s properties of %s" % (KIND_NAMES[kind], ", ".join(map(str, ids))))
            return n
        self._say("Nothing selected", "select buttons or buttonholes (Select/Move Button) first")
        return 0

    def along_dialog(self, kind, ui=None):
        """Create Buttons / Buttonholes along Pattern Outline on the selected (or right-clicked) segment."""
        ui = ui or hou.ui
        eid = self._sel_edge_for_menu()
        if eid is None:
            self._say("No segment", "select one segment (Edit Pattern Z) or open the menu over it")
            return None
        b, vals = ui.readMultiInput("%ss along segment %d" % (KIND_NAMES[kind], eid),
                                    ("Number", "Spacing (mm, Repeat)", "Start Offset (mm)", "End Offset (mm)", "Distance from Line (mm)",
                                     "Mode (even/repeat)", "Reverse (0/1)"), buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                    title="Create %ss along Pattern" % KIND_NAMES[kind], initial_contents=("5", "0", "20", "20", "15", "even", "0"))
        if b != 0:
            return None
        mode = vals[5].strip().lower() or "even"
        kw = dict(count=int(_number(vals[0], 5)), spacing=(_number(vals[1], 0.0) / 1000.0) or None, start=_number(vals[2], 20) / 1000.0,
                  end=_number(vals[3], 20) / 1000.0, inset=_number(vals[4], 15) / 1000.0, mode=mode, reverse=_flag(vals[6]), style=self.trim_style[kind])
        out = self._trim_edit("Create %ss along Pattern" % KIND_NAMES[kind], lambda P, c: gt.add_along(P, c, kind, eid, **kw))
        if out is not None:
            self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
            self.trim_sel[kind] = {o[gt.ID[kind]] for o in out}
            self._say("%d %ss" % (len(out), KIND_NAMES[kind].lower()), "along segment %d" % eid)
        return out

    def stitch_dialog(self, ui=None):
        """Edit Topstitch of the selected topstitches: Start / End (%), Length (mm), Offset (mm, empty: the style's),
        Flip, Style, Extend."""
        ui = ui or hou.ui
        ids = self._trim_ids("stitch")
        if not ids:
            self._say("No topstitch", "select a topstitch (Edit Topstitch) first")
            return None
        o = gt.find(self.panels, "stitch", ids[0])[1]
        b, vals = ui.readMultiInput("Topstitch %s" % ", ".join(map(str, ids)), ("Start (%)", "End (%)", "Length (mm, empty: by End)", "Offset (mm, empty: the style's)",
                                                                               "Flip Side (0/1)", "Style", "Extend (0/1)"),
                                    buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Edit Topstitch",
                                    initial_contents=("%g" % (o["range"][0] * 100), "%g" % (o["range"][1] * 100), "",
                                                      "" if o.get("offset") is None else "%g" % (o["offset"] * 1000), "%d" % bool(o.get("flip")),
                                                      o.get("style") or gt.DEFAULT["stitch"], "%d" % bool(o.get("extend"))))
        if b != 0:
            return None
        names = [s["name"] for s in gt.load_styles(self.node)["stitch"]]
        style = vals[5].strip()
        if style not in names:
            self._say("Not set", "no topstitch style %r" % style)
            return None
        ln = _number(vals[2])
        off = _number(vals[3])

        def fn(P, c):
            return [gt.edit_stitch(P, t, rng=(_number(vals[0], 0) / 100.0, _number(vals[1], 100) / 100.0), length=None if ln is None else ln / 1000.0,
                                   offset=-1.0 if off is None else off / 1000.0, flip=_flag(vals[4]), style=style, extend=_flag(vals[6])) for t in ids]
        return self._trim_edit("Edit Topstitch", fn)

    def style_dialog(self, ui=None, kind=None, name=None, action=None, values=None):
        """The style lists (Button / Buttonhole / Topstitch): pick the list, the style and what to do with it; the
        arguments skip the questions.  -> what it did."""
        ui = ui or hou.ui
        kinds = ("button", "hole", "stitch")
        if kind is None:
            pick = ui.selectFromList([KIND_NAMES[k] + " Styles" for k in kinds], exclusive=True, title="Styles", message="Which style list")
            if not pick:
                return None
            kind = kinds[pick[0]]
        styles = gt.load_styles(self.node)
        names = [s["name"] for s in styles[kind]]
        if name is None:
            pick = ui.selectFromList(["%s%s" % (n, "  (current)" if n == self.trim_style[kind] else "") for n in names], exclusive=True,
                                     title="%s Styles" % KIND_NAMES[kind], message="A style (users: %s)" % ", ".join(
                                         "%s %d" % (n, len(gt.users(self.panels, kind, n))) for n in names))
            if not pick:
                return None
            name = names[pick[0]]
        if action is None:
            pick = ui.selectFromList(STYLE_ACTIONS, exclusive=True, title=name, message="%s style %s" % (KIND_NAMES[kind], name))
            if not pick:
                return None
            action = STYLE_ACTIONS[pick[0]]
        ids = self._trim_ids(kind)
        self._commit()
        try:
            if action == "Make Current":
                self.trim_style[kind] = name
                out = name
            elif action == "Edit...":
                st = gt.style_of(styles, kind, name)
                keys = [k for k in gt.STYLE[kind] if k not in ("mesh", "obj", "image")]
                if values is None:
                    mm = lambda k: k in gt.RANGES[kind] and k not in ("weight", "lines", "segments")
                    shown = [" ".join("%g" % x for x in st[k]) if isinstance(st[k], list) else "%g" % (st[k] * 1000) if mm(k)
                             else "%g" % st[k] if isinstance(st[k], (int, float)) and not isinstance(st[k], bool) else str(st[k]) for k in keys]
                    labels = ["%s%s" % (k, " (mm)" if mm(k) else " (g)" if k == "weight" else "") for k in keys]
                    b, vals = ui.readMultiInput("%s style %s" % (KIND_NAMES[kind], name), labels, buttons=("OK", "Cancel"), default_choice=0,
                                                close_choice=1, title="Edit Style", initial_contents=tuple(shown))
                    if b != 0:
                        return None
                    values = {}
                    for k, v in zip(keys, vals):
                        if k == "name":
                            values[k] = v.strip()
                        elif k in gt.RANGES[kind]:
                            x = _number(v)
                            if x is not None:
                                values[k] = x if k in ("weight", "lines", "segments") else x / 1000.0
                        elif k in ("color", "threadcolor"):
                            values[k] = [float(x) for x in v.replace(",", " ").split()]
                        elif k == "optimize":
                            values[k] = _flag(v)
                        else:
                            values[k] = v.strip()
                    old = gt.style_of(styles, kind, name)
                    same = lambda a, b: abs(a - b) < 1e-9 if isinstance(a, (int, float)) and isinstance(b, (int, float)) else a == b
                    values = {k: v for k, v in values.items() if not same(v, old.get(k))}
                    if "preset" in values:                 # a new preset puts its own values
                        values = {k: v for k, v in values.items() if k not in gt.PRESET_KEYS}
                out = gt.set_style(self.node, kind, name, **values)
                if values.get("name") and self.trim_style[kind] == name:
                    self.trim_style[kind] = values["name"]
            elif action == "Create Additional Style":
                out = gt.add_style(self.node, kind)
            elif action == "Copy":
                out = gt.copy_style(self.node, kind, name)
            elif action == "Apply to Selected":
                out = gt.apply_style(self.node, kind, name, ids) if ids else 0
            elif action == "Apply New Style to Selected":
                out = gt.apply_new_style(self.node, kind, ids) if ids else None
            elif action == "Reset":
                out = gt.reset_style(self.node, kind, name)
            elif action == "Delete":
                out = gt.delete_style(self.node, kind, name)
                if self.trim_style[kind] == name:
                    self.trim_style[kind] = gt.DEFAULT[kind]
            elif action == "Delete Unused Styles":
                out = gt.delete_unused_styles(self.node, kind)
                if self.trim_style[kind] in out:
                    self.trim_style[kind] = gt.DEFAULT[kind]
            elif action.startswith("Register Custom"):
                path = values if isinstance(values, str) else ui.selectFile(title=action, pattern="*.obj" if kind == "button" else "*.png *.jpg *.jpeg *.tga *.tif *.exr *.rat")
                if not path:
                    return None
                path = hou.text.expandString(path)
                out = gt.register_obj(self.node, name, path) if kind == "button" else gt.register_image(self.node, name, path)
            else:
                return None
        except ValueError as e:
            self._say("Not done", str(e))
            out = None
        self._load()
        self._redraw()
        if out is not None:
            self._say(action, "%s style %s" % (KIND_NAMES[kind], name))
        return out

    # ---- drawing
    def _trim_geos(self):
        show = {k: self._disp(p) for k, p in (("button", "showbuttons"), ("hole", "showholes"), ("stitch", "showstitches"))}
        if self.node is None or not any(p.get(k) for p in self.panels for k in ("buttons", "holes", "stitches")):
            return {k: hou.Geometry() for k, _, _, _ in LINES2D}
        geo = trim_geometry(self.panels, gt.load_styles(self.node), self.trim_sel, self.trim_hover, self.trim_delta, show)
        return {k: _lines2d(v) for k, v in geo.items()}

    def _trim_labels(self):
        out = []
        for kind in ("button", "hole"):
            for p, o in gt.objects(self.panels, kind):
                if o.get("meas"):
                    for k_, (d, a, b) in gt.measure(self.panels, kind, o[gt.ID[kind]]).items():
                        out.append(("%.1f" % (d * 1000), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)))
        return out


def _lines2d(polys):
    g = hou.Geometry()
    for pts in polys:
        if len(pts) < 2:
            continue
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([(float(q[0]), float(q[1]), 0.0) for q in pts]):
            poly.addVertex(p)
    return g


# ==== 3D: the 3D tool (garment_shape_drag.State)
MODES3D = (("button3d", "button3d", "Button (Click on Garment)"), ("hole3d", "hole3d", "Buttonhole (Click on Garment)"),
           ("fasten3d", "fasten3d", "Fasten Button"), ("movebutton3d", "movebutton3d", "Move Button (Drag on Garment)"),
           ("stitch3d", "stitch3d", "Segment Topstitch"))
TRIM3D_MODES = tuple(m for _, m, _ in MODES3D)
ACTIONS3D = (("trimreset3d3d", "Reset 3D Position (Buttons)"), ("trimdelete3d", "Delete Picked Button / Buttonhole"),
             ("trimactive3d", "Activate / Deactivate Picked"), ("trimflip3d", "Flip Picked"))
SHOW3D = (("showbuttons", "Show Button"), ("showholes", "Show Buttonhole"), ("showstitches", "Show Topstitch"))
SAYS3D = {"button3d": "click on the garment: a button there (Default Button style)", "hole3d": "click on the garment: a buttonhole there",
          "fasten3d": "click a button, then the buttonhole to fasten it to (again: unfasten)",
          "movebutton3d": "press on a button or buttonhole and drag it over the cloth; released on another panel a button goes there",
          "stitch3d": "click near an edge or internal line: a topstitch along it"}


class Trim3D(object):
    """The trim of the 3D tool (a mixin of garment_shape_drag.State)."""

    def _trim3d_init(self):
        self.trim3d_first, self.trim3d_drag, self.trim3d_picked = None, None, None

    def _trim_pattern(self):
        import garment_shape
        return garment_shape.pattern_of(self.node)

    def trim_at3d(self, origin, direction, kinds=("button", "hole")):
        """((kind, id) of the button / buttonhole nearest the cloth hit, within PICK3D plus its radius, or None,
        (panel, pattern position) of the hit or None)."""
        import garment_shape
        hit = garment_shape.pattern_at(self.node, origin, direction)
        pat = self._trim_pattern()
        if hit is None or pat is None:
            return None, None
        panel, q, _ = hit
        panels, _ = gp.load(pat)
        styles = gt.load_styles(pat)
        best = None
        for kind in kinds:
            for p, o in gt.objects(panels, kind):
                if p["name"] != panel:
                    continue
                st = gt.style_of(styles, kind, o.get("style") or gt.DEFAULT[kind])
                d = math.hypot(o["pos"][0] - q[0], o["pos"][1] - q[1]) - st["width"] / 2
                if d <= PICK3D and (best is None or d < best[0]):
                    best = (d, kind, o[gt.ID[kind]])
        return (best[1:] if best else None), (panel, q)

    def _trim3d_event(self, ev, reason):
        R_ = hou.uiEventReason
        origin, direction = ev.ray()
        mode = self.mode3d
        if mode == "movebutton3d":
            if reason == R_.Start:
                obj, at = self.trim_at3d(origin, direction)
                self.trim3d_drag = (obj, at) if obj is not None else None
                if obj is None:
                    self._say("No button there", "press on a button or buttonhole and drag")
                return True
            if reason == R_.Active:
                return self.trim3d_drag is not None
            if reason == R_.Changed and self.trim3d_drag is not None:
                d, self.trim3d_drag = self.trim3d_drag, None
                return self.move3d(d[0], d[1], origin, direction) is not None
            return reason != R_.Located
        if reason not in (R_.Start, R_.Picked):
            return reason != R_.Located
        now = time.monotonic()
        if now - self.acted < 0.3:
            return True
        self.acted = now
        if mode in ("button3d", "hole3d"):
            return self.place3d_trim("button" if mode == "button3d" else "hole", origin, direction) is not None
        if mode == "fasten3d":
            return self.fasten3d(origin, direction)
        if mode == "stitch3d":
            return self.stitch3d(origin, direction) is not None
        return False

    def place3d_trim(self, kind, origin, direction):
        """Button / Buttonhole clicked on the garment: made at the pattern position of the hit.  -> the object."""
        import garment_shape
        hit = garment_shape.pattern_at(self.node, origin, direction)
        pat = self._trim_pattern()
        if hit is None or pat is None:
            self._say("No cloth there", "click on the garment")
            return None
        panel, q, _ = hit
        o = self._run("Create " + KIND_NAMES[kind], gt.node_add, pat, kind, panel, q)
        if o is not None:
            self.trim3d_picked = (kind, o[gt.ID[kind]])
            self._say("%s %d" % (KIND_NAMES[kind], o[gt.ID[kind]]), "on %s at (%.1f, %.1f) mm" % (panel, q[0] * 1000, q[1] * 1000))
        self._update()
        return o

    def fasten3d(self, origin, direction):
        obj, at = self.trim_at3d(origin, direction)
        if obj is None:
            self.trim3d_first = None
            self._say("No button there", "click a button or a buttonhole")
            return True
        if self.trim3d_first is None or self.trim3d_first[0] == obj[0]:
            self.trim3d_first = obj
            self.trim3d_picked = obj
            self._say("%s %d" % (KIND_NAMES[obj[0]], obj[1]), "now click the %s" % ("buttonhole" if obj[0] == "button" else "button"))
            return True
        first, self.trim3d_first = self.trim3d_first, None
        bid, hid = (first[1], obj[1]) if first[0] == "button" else (obj[1], first[1])
        on = self._run("Fasten", gt.edit, self._trim_pattern(), "Fasten", lambda P, c: gt.toggle_fasten(P, bid, hid))
        if on is not None:
            self._say("Fastened" if on else "Unfastened", "button %d, buttonhole %d" % (bid, hid))
        self._update()
        return True

    def move3d(self, obj, at, origin, direction):
        """Move Button in 3D: the pressed object goes to the cloth under the release (its pattern position).  -> ids."""
        import garment_shape
        hit = garment_shape.pattern_at(self.node, origin, direction)
        pat = self._trim_pattern()
        if hit is None or pat is None:
            self._say("Not moved", "release over the cloth")
            return None
        panel, q, _ = hit
        kind, oid = obj

        def fn(P, c):
            p, o = gt.find(P, kind, oid)
            if p["name"] == panel:
                return gt.move(P, kind, [oid], q[0] - o["pos"][0], q[1] - o["pos"][1])
            if kind != "button":
                raise ValueError("a buttonhole moves only inside its pattern")
            if o.get("fixed"):
                return []
            p["buttons"].remove(o)
            if not p["buttons"]:
                p.pop("buttons")
            o["pos"] = [float(q[0]), float(q[1])]
            dst = next(x for x in P if x["name"] == panel)
            if not gt.on_cloth(dst, o["pos"]):
                raise ValueError("not on the cloth")
            dst.setdefault("buttons", []).append(o)
            return [oid]
        out = self._run("Move Button", gt.edit, pat, "Move Button", fn)
        if out is not None:
            self.trim3d_picked = obj
            self._say("Moved", "%s %d to %s (%.1f, %.1f) mm" % (KIND_NAMES[kind], oid, panel, q[0] * 1000, q[1] * 1000))
        self._update()
        return out

    def stitch3d(self, origin, direction):
        e = self._edge3d(origin, direction)
        pat = self._trim_pattern()
        if e is None or pat is None:
            self._say("No edge there", "click on the cloth near an edge or internal line")
            return None
        panel, eid, sid, t = e
        o = self._run("Segment Topstitch", gt.node_stitch, pat, [int(eid)])
        if o is not None:
            self._say("Topstitch %d" % o["tid"], "%s %s %d" % (panel, "internal line" if sid is not None else "edge", eid))
        self._update()
        return o

    def trim_action3d(self, item):
        """Reset 3D Position / Delete / Activate / Flip of the picked (last clicked) button or buttonhole, else every
        button of the selected panels (Reset 3D Position).  -> what it did."""
        pat = self._trim_pattern()
        if pat is None:
            return None
        obj = self.trim3d_picked
        if item == "trimreset3d3d":
            panels, _ = gp.load(pat)
            ids = [obj[1]] if obj and obj[0] == "button" else [o["bid"] for p, o in gt.objects(panels, "button") if not self.selected or p["name"] in self.selected]
            out = self._run("Reset 3D Position", gt.edit, pat, "Reset 3D Position", lambda P, c: gt.reset_3d(P, "button", ids))
        elif obj is None:
            self._say("Nothing picked", "click a button or buttonhole first (Fasten or Move Button)")
            return None
        elif item == "trimdelete3d":
            out = self._run("Delete", gt.edit, pat, "Delete " + KIND_NAMES[obj[0]], lambda P, c: gt.delete(P, obj[0], [obj[1]]))
            self.trim3d_picked = None
        else:
            key = "active" if item == "trimactive3d" else "flip"

            def fn(P, c):
                o = gt.find(P, obj[0], obj[1])[1]
                return gt.set_props(P, obj[0], [obj[1]], **{key: not o.get(key, key == "active")})
            out = self._run(dict(ACTIONS3D)[item], gt.edit, pat, dict(ACTIONS3D)[item], fn)
        if out is not None:
            self._say(dict(ACTIONS3D)[item], str(out))
        self._update()
        return out
