"""Pleats, Pleats Fold, Slash & Spread and Elastic in the pattern tool (houdini/viewer_states/garment_pattern_edit.py),
a mixin of its State; the edits are garment_pleats', made on the panels as the tool holds them, each one undo step
with Garment Sew's seams carried over (garment_pleats.resew).

Tools (tool strip and menu):
  Pleats          click a point of a pattern's outline, then a second one (the reference line), then inside the
                  pattern on the side to add the pleats to: the Pleats window (Type Knife / Box / Accordion, Number of
                  Pleats, Depth, Interval, Reverse Direction, Inside / Outside Fold angles, Fold Strength).
  Pleats Fold     click where the stroke starts, then where it ends (a double click ends it too): the internal lines
                  it crosses get the fold angles of the type chosen in the Pleats Fold window.  Fold lines are drawn
                  yellow (outside, toward 0) and light blue (inside, toward 360).
  Slash & Spread  click the outline where the slash opens and again where it turns (the pivot), or click an
                  internal line (it opens at the end nearer the click); then click the side to spread (on the slash
                  line: both sides), move the pointer to open it (the preview follows) and click; or right mouse
                  button > Spread...: Distance, Angle, both sides, smooth outline.
Menu: Elastic... (the selected segments or internal lines: Elastic on/off, Strength, Ratio, Length, Entire Length),
Spread... (Slash & Spread by Distance / Angle)."""
import copy
import math

import hou

import garment_pattern as gp
import garment_internal as gi
import garment_pleats as gpl

TOOLS2D = (("pleats", "Pleats", "", "Pleats: click a point of the outline, a second one (the reference line), then the side to add the pleats to"),
           ("pleatsfold", "Pleats Fold", "", "Pleats Fold: click where the stroke starts, then where it ends: the internal lines it crosses are folded as pleats (yellow outside, light blue inside)"),
           ("slash", "Slash & Spread", "", "Slash & Spread: click the outline where it opens and where it turns (or an internal line), then the side (on the line: both), move and click; right mouse button: Spread..."))
TOOLS = tuple(t[0] for t in TOOLS2D)
MENU2D = (("elastic2d", "Elastic..."), ("spread", "Spread... (Slash & Spread)"))
LINES2D = (("foldout", (1.0, 0.9, 0.1), 3.0, False), ("foldin", (0.45, 0.8, 1.0), 3.0, False), ("elastic", (0.95, 0.35, 0.95), 4.0, False),
           ("pleatref", (1.0, 0.95, 0.2), 2.0, True), ("pleatside", (1.0, 0.95, 0.2), 4.0, False), ("pleatprev", (0.3, 1.0, 0.45), 2.0, True))
PLEAT_FIELDS = ("Type (knife / box / accordion)", "Number of Pleats", "Depth (mm)", "Interval (mm)", "Reverse Direction (0 / 1)",
                "Inside Fold (deg)", "Outside Fold (deg)", "Fold Strength (0-20)")
FOLD_FIELDS = ("Type (knife / box / accordion)", "Reverse Direction (0 / 1)", "Inside Fold (deg)", "Outside Fold (deg)", "Fold Strength (0-20)")
SPREAD_FIELDS = ("Distance (mm, empty: Angle)", "Angle (deg)", "Both Sides (0 / 1)", "Smooth Outline (0 / 1)")
ELASTIC_FIELDS = ("Elastic (0 / 1)", "Strength", "Ratio (%)", "Length (mm, each segment)", "Entire Length (mm, all together)")


def _kind(text, default="knife"):
    t = (text or "").strip().lower()
    return next((k for k in gpl.TYPES if k.startswith(t)), default) if t else default


class Pleats2D(object):
    """The pleat, slash and elastic tools of the pattern tool (a mixin of garment_pattern_edit.State)."""

    def _pleats_init(self):
        self.pl = None                                     # the click session of Pleats / Pleats Fold / Slash & Spread
        self.pleat_opts = {"kind": "knife", "count": 3, "depth": 30.0, "interval": 20.0, "reverse": False,
                           "inside": gpl.INSIDE, "outside": gpl.OUTSIDE, "strength": gpl.STRENGTH}
        self.slash_opts = {"smooth": True}

    def _pleats_reset(self):
        self.pl = None

    # ---- what is under the pointer
    def _outline_at(self, pos):
        """(panel index, edge id, point on the outline) of the outline under the pointer, or None."""
        h = self._hit_edge(pos, self._radius())
        if h is None or h[1] >= len(self.lines[h[0]]):
            return None
        pi, k = h[0], h[1]
        return pi, self.lines[pi][k][2], h[4]

    def _iline_at(self, pos):
        """(panel index, internal line's shape) of the open internal line under the pointer, or None."""
        h = self._hit_edge(pos, self._radius())
        if h is None or h[1] < len(self.lines[h[0]]):
            return None
        eid = self._alines(h[0])[h[1]][2]
        o = gp.edge_owner(self.panels, eid)
        return (h[0], o[1]) if o is not None and o[1] is not None and not o[1].get("closed") else None

    def _pleat_edit(self, label, fn):
        """fn(panels, nextid) -> (info, nextid) on the panels; stored as one undo step with the seams carried over.
        -> info, or None when refused."""
        before = copy.deepcopy(self.panels)
        try:
            info, nextid = fn(self.panels, self.nextid)
        except ValueError as e:
            self.panels = before
            text = str(e).split("|")
            self._say(text[0], text[-1])
            return None
        self.nextid = gp.sync_links(self.panels, self.base, nextid)
        with hou.undos.group("Garment Pattern: " + label):
            gp.store(self.node, self.panels, self.nextid, self.locks)
            sew = gp.downstream(self.node)
            if sew is not None and isinstance(info, dict) and (info.get("splits") or info.get("joins") or info.get("remap")):
                info["resewn"] = gpl.resew(sew, self.panels, info)
        self.base = copy.deepcopy(self.panels)
        self._lines()
        self._redraw()
        return info

    # ---- Pleats
    def _m_pleats(self, reason, pos, shift, ctrl, screen):
        if reason == hou.uiEventReason.Located:
            if self.pl is not None:
                self.pl["at"] = pos
                self._redraw()
            return False
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        pl = self.pl
        if pl is None or "b" in pl and "side" in pl:
            hit = self._outline_at(pos)
            if hit is None:
                self._say("Not on an outline", "click a point of a pattern's outline: the start of the reference line")
                return True
            self.pl = {"tool": "pleats", "pi": hit[0], "a": tuple(hit[2])}
            self._say("Start set", "click the second point of the reference line on the same outline")
        elif "b" not in pl:
            hit = self._outline_at(pos)
            if hit is None or hit[0] != pl["pi"]:
                self._say("Not on that outline", "the second point has to be on the outline of the same pattern")
                return True
            pl["b"] = tuple(hit[2])
            self._say("Reference line set", "click inside the pattern on the side to add the pleats to")
        else:
            if self._hit_panel(pos) != pl["pi"]:
                self._say("Not inside the pattern", "click inside the pattern, on the side to add the pleats to")
                return True
            pl["side"] = pos
            self.make_pleats(self.panels[pl["pi"]]["name"], pl["a"], pl["b"], pos)
            self.pl = None
        self._redraw()
        return True

    def pleats_dialog(self, ui=None):
        """The Pleats window: -> the options, or None (Cancel)."""
        o = self.pleat_opts
        b, v = (ui or hou.ui).readMultiInput("Pleats", PLEAT_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Pleats",
                                             initial_contents=(o["kind"], "%d" % o["count"], "%g" % o["depth"], "%g" % o["interval"], "%d" % int(o["reverse"]),
                                                               "%g" % o["inside"], "%g" % o["outside"], "%g" % o["strength"]))
        if b != 0:
            return None
        num = lambda t, d: gp.number(t, d)
        o = {"kind": _kind(v[0], o["kind"]), "count": max(1, int(num(v[1], o["count"]))), "depth": max(0.1, num(v[2], o["depth"])),
             "interval": max(0.0, num(v[3], o["interval"])), "reverse": gp.is_on(v[4]), "inside": min(max(num(v[5], o["inside"]), 0.0), 360.0),
             "outside": min(max(num(v[6], o["outside"]), 0.0), 360.0), "strength": min(max(num(v[7], o["strength"]), 0.0), 20.0)}
        self.pleat_opts = o
        return o

    def make_pleats(self, name, a, b, side, opts=None, ui=None):
        """Pleats on panel `name` (reference line a - b, `side` the part that moves) with the Pleats window's options
        (asked when not given).  -> info of garment_pleats.pleats, or None."""
        o = opts or self.pleats_dialog(ui)
        if o is None:
            return None
        info = self._pleat_edit("Pleats", lambda P, n: gpl.pleats(P, name, a, b, side, kind=o["kind"], count=o["count"], depth=o["depth"] / 1000.0,
                                                                  interval=o["interval"] / 1000.0, reverse=o["reverse"], inside=o["inside"],
                                                                  outside=o["outside"], strength=o["strength"], nextid=n))
        if info is not None:
            self._say("%d %s pleats" % (o["count"], o["kind"].capitalize()), "%s: %d %s pleats, %.1f mm wider, %d fold lines%s" % (
                name, o["count"], o["kind"], info["W"] * 1000, len(info["lines"]), ", %d seams sewn again" % info["resewn"] if info.get("resewn") else ""))
        return info

    # ---- Pleats Fold
    def _m_pleatsfold(self, reason, pos, shift, ctrl, screen):
        if reason == hou.uiEventReason.Located:
            if self.pl is not None:
                self.pl["at"] = pos
                self._redraw()
            return False
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        if self.pl is None:
            pi = self._hit_panel(pos)
            if pi is None:
                self._say("Not on a pattern", "click on the pattern where the stroke across its fold lines starts")
                return True
            self.pl = {"tool": "pleatsfold", "pi": pi, "a": pos}
            self._say("Start set", "click (or double-click) where the stroke ends")
        else:
            pl, self.pl = self.pl, None
            self.fold_pleats(self.panels[pl["pi"]]["name"], pl["a"], pos)
        self._redraw()
        return True

    def fold_pleats(self, name, a, b, opts=None, ui=None):
        """Pleats Fold on panel `name` along the stroke a -> b.  -> [(shape id, angle)], or None."""
        o = opts
        if o is None:
            p = self.pleat_opts
            btn, v = (ui or hou.ui).readMultiInput("Pleats Fold", FOLD_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Pleats Fold",
                                                   initial_contents=(p["kind"], "%d" % int(p["reverse"]), "%g" % p["inside"], "%g" % p["outside"], "%g" % p["strength"]))
            if btn != 0:
                return None
            o = {"kind": _kind(v[0], p["kind"]), "reverse": gp.is_on(v[1]), "inside": gp.number(v[2], p["inside"]), "outside": gp.number(v[3], p["outside"]),
                 "strength": gp.number(v[4], p["strength"])}
        got = []
        self._pleat_edit("Pleats Fold", lambda P, n: (got.extend(gpl.pleats_fold(P, name, a, b, kind=o["kind"], reverse=o["reverse"], inside=o["inside"],
                                                                                   outside=o["outside"], strength=o["strength"])), n))
        self._say("%d lines folded" % len(got), "Pleats Fold (%s): %s" % (o["kind"], ", ".join("line %d %g" % g for g in got) or "the stroke crossed no internal line"))
        return got

    # ---- Slash & Spread
    def _m_slash(self, reason, pos, shift, ctrl, screen):
        pl = self.pl
        if reason == hou.uiEventReason.Located:
            if pl is not None:
                pl["at"] = pos
                self._redraw()
            return False
        if not self._click(reason):
            return reason != hou.uiEventReason.Located
        if pl is None or "s0" not in pl and "sid" not in pl:
            hit = self._outline_at(pos)
            if hit is not None:
                self.pl = {"tool": "slash", "pi": hit[0], "s0": tuple(hit[2])}
                self._say("Slash starts", "click the outline where the slash ends: the pattern turns about that point")
            else:
                il = self._iline_at(pos)
                if il is None:
                    self._say("Not on a line", "click the outline where the slash opens, or an internal line to slash along")
                    return True
                self.pl = {"tool": "slash", "pi": il[0], "sid": il[1]["sid"], "click": pos}
                self._say("Slash line", "click the side to spread (on the line: both sides)")
        elif "sid" not in pl and "s1" not in pl:
            hit = self._outline_at(pos)
            if hit is None or hit[0] != pl["pi"]:
                self._say("Not on that outline", "the slash ends on the outline of the same pattern")
                return True
            pl["s1"] = tuple(hit[2])
            self._say("Slash line set", "click the side to spread (on the slash line: both sides)")
        elif "side" not in pl:
            ends = self._slash_ends()
            on_line = gp._seg_near(pos, ends[0], ends[1])[0] <= self._radius()
            if not on_line and self._hit_panel(pos) != pl["pi"]:
                self._say("Not inside the pattern", "click inside the pattern on the side to spread, or on the slash line for both")
                return True
            pl["both"] = on_line
            pl["side"] = pos if not on_line else self._beside(ends, pos)
            pl["from"] = pos
            self._say("Spread", "move the pointer to open the slash and click (right mouse button > Spread...: Distance / Angle)")
        else:
            ang = self._drag_angle(pos)
            self.spread(angle=ang)
        self._redraw()
        return True

    def _slash_ends(self):
        pl = self.pl
        if "sid" in pl:
            s = gp.ishape(self.panels, pl["sid"])[1]
            a, b = s["pts"][0], s["pts"][-1]
            near_a = math.hypot(a[0] - pl["click"][0], a[1] - pl["click"][1]) <= math.hypot(b[0] - pl["click"][0], b[1] - pl["click"][1])
            return ((a[0], a[1]), (b[0], b[1])) if near_a else ((b[0], b[1]), (a[0], a[1]))
        return pl["s0"], pl["s1"]

    def _beside(self, ends, pos):
        """A point just to one side of the slash line (both sides spread; the side only names which turns which way)."""
        (x0, y0), (x1, y1) = ends
        L = math.hypot(x1 - x0, y1 - y0) or 1.0
        return ((x0 + x1) / 2 - (y1 - y0) / L * 0.002, (y0 + y1) / 2 + (x1 - x0) / L * 0.002)

    def _drag_angle(self, pos):
        """The spread the pointer asks for: the angle from where the side was clicked to it, about the pivot."""
        pl = self.pl
        c = self._slash_ends()[1]
        a0 = math.atan2(pl["from"][1] - c[1], pl["from"][0] - c[0])
        a1 = math.atan2(pos[1] - c[1], pos[0] - c[0])
        d = abs(math.degrees((a1 - a0 + math.pi) % (2 * math.pi) - math.pi))
        return d * (2.0 if pl.get("both") else 1.0)

    def spread(self, angle=None, distance=None, both=None, smooth=None, ui=None):
        """Slash & Spread of the slash picked (and its side): by angle (degrees) or distance (m), or asked in the Spread
        window when neither is given.  -> info of garment_pleats.slash_spread, or None."""
        pl = self.pl
        if pl is None or pl.get("tool") != "slash" or "side" not in pl:
            self._say("No slash", "Slash & Spread: click the slash line and the side to spread first")
            return None
        if angle is None and distance is None:
            b, v = (ui or hou.ui).readMultiInput("Spread", SPREAD_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Spread",
                                                 initial_contents=("", "15", "%d" % int(bool(pl.get("both"))), "%d" % int(self.slash_opts["smooth"])))
            if b != 0:
                return None
            d_mm, angle = gp.number(v[0]), gp.number(v[1])
            distance = d_mm / 1000.0 if d_mm is not None else None
            angle = None if distance is not None else angle
            both, smooth = gp.is_on(v[2]), gp.is_on(v[3])
        both = pl.get("both", False) if both is None else both
        smooth = self.slash_opts["smooth"] if smooth is None else smooth
        self.slash_opts["smooth"] = smooth
        name = self.panels[pl["pi"]]["name"]
        if "sid" in pl:
            info = self._pleat_edit("Slash & Spread", lambda P, n: gpl.slash_line(P, pl["sid"], pl["click"], pl["side"], angle=angle, distance=distance,
                                                                                  both=both, smooth=smooth, nextid=n))
        else:
            info = self._pleat_edit("Slash & Spread", lambda P, n: gpl.slash_spread(P, name, pl["s0"], pl["s1"], pl["side"], angle=angle, distance=distance,
                                                                                    both=both, smooth=smooth, nextid=n))
        self.pl = None
        if info is not None:
            self._say("Spread %.1f deg" % info["angle"], "%s: opened %.1f mm (%.1f degrees)%s, outline %s" % (
                name, info["distance"] * 1000, info["angle"], " on both sides" if both else "", "smoothed" if smooth else "straight"))
        self._redraw()
        return info

    def _spread_preview(self):
        """The outline as Slash & Spread would leave it at the pointer."""
        pl = self.pl
        if pl is None or pl.get("tool") != "slash" or "side" not in pl or pl.get("at") is None:
            return []
        P = copy.deepcopy(self.panels)
        try:
            ang = self._drag_angle(pl["at"])
            if "sid" in pl:
                gpl.slash_line(P, pl["sid"], pl["click"], pl["side"], angle=ang, both=pl.get("both", False), smooth=self.slash_opts["smooth"], nextid=self.nextid)
            else:
                gpl.slash_spread(P, self.panels[pl["pi"]]["name"], pl["s0"], pl["s1"], pl["side"], angle=ang, both=pl.get("both", False),
                                 smooth=self.slash_opts["smooth"], nextid=self.nextid)
        except (ValueError, StopIteration):
            return []
        return [line for k, run, eid, line in gp.outline(P[pl["pi"]])]

    # ---- Elastic
    def elastic_dialog(self, ui=None):
        """Elastic of the selected segments and internal lines (whole): Elastic on / off, Strength, Ratio; Length sets
        the ratio of each, Entire Length of them all together.  -> {edge id: elastic id}, or None."""
        ui = ui or hou.ui
        picks = []
        for e in sorted(self.sel_edges):
            o = gp.edge_owner(self.panels, e)
            if o is None:
                continue
            panel, shape, run = o
            if shape is not None and shape.get("closed"):
                continue
            picks.append((panel["name"], None if shape is not None else e, shape["sid"] if shape is not None else None, e))
        if not picks:
            self._say("Nothing selected", "select outline segments or internal lines (Z), then Elastic...")
            return None
        name0, edge0, sid0, _ = picks[0]
        p0 = next(p for p in self.panels if p["name"] == name0)
        cur = next((el for el in p0.get("elastic") or () if (edge0 is not None and el.get("edge") == edge0) or (sid0 is not None and el.get("sid") == sid0)), None) or {}
        b, v = ui.readMultiInput("Elastic of %d segments / lines" % len(picks), ELASTIC_FIELDS, buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                 title="Elastic", initial_contents=("%d" % int(cur.get("on", True)), "%g" % cur.get("strength", gpl.ELASTIC_STRENGTH),
                                                                    "%g" % cur.get("ratio", 80.0), "", ""))
        if b != 0:
            return None
        on, strength, ratio = gp.is_on(v[0]), gp.number(v[1]), gp.number(v[2])
        each, entire = gp.number(v[3]), gp.number(v[4])
        out = {}

        def fn(P, n):
            for name, edge, sid, e in picks:
                out[e] = gpl.set_elastic(P, name, edge=edge, sid=sid, on=on, strength=strength, ratio=ratio)
            if each is not None or entire is not None:
                for name in dict.fromkeys(p[0] for p in picks):
                    eids = [out[e] for nm, ed, sd, e in picks if nm == name]
                    gpl.elastic_length(P, name, eids, (entire if entire is not None else each) / 1000.0, entire=entire is not None)
            return {}, n
        if self._pleat_edit("Elastic", fn) is None:
            return None
        ratios = sorted({round(gpl.elastic_of(gp.edge_owner(self.panels, e)[0], i)["ratio"], 1) for e, i in out.items()})
        self._say("Elastic %s" % ("on" if on else "off"), "%d segments / lines: strength %s, ratio %s %%" % (len(out), strength, ", ".join("%g" % r for r in ratios)))
        return out

    # ---- keys, menu, drawing
    def _pleats_key(self, key):
        if self.pl is not None and key in ("esc", "escape"):
            self.pl = None
            self._say("Cancelled")
            self._redraw()
            return True
        if self.pl is not None and key in ("del", "delete", "backspace"):
            for k in ("side", "s1", "b", "sid", "s0", "a"):
                if k in self.pl:
                    self.pl.pop(k)
                    break
            if not any(k in self.pl for k in ("a", "s0", "sid")):
                self.pl = None
            self._say("Taken back")
            self._redraw()
            return True
        return False

    def pleats_menu(self, item, ui=None):
        if item == "elastic2d":
            return self.elastic_dialog(ui)
        if item == "spread":
            return self.spread(ui=ui)
        return None

    def _pleats_geos(self):
        import garment_fabric as gf
        out, folds = {}, {"foldout": [], "foldin": []}
        for panel in self.panels:
            for s in panel.get("internals") or ():
                c = gpl.fold_color((s.get("fold") or {}).get("angle")) if not s.get("closed") else None
                if c is not None:
                    folds["foldout" if c == gpl.fold_color(0.0) else "foldin"] += gi.shape_lines(s)
        for k, lines in folds.items():
            out[k] = _lines2d(lines)
        out["elastic"] = _lines2d([line for p in self.panels for el, line in gf.elastic_lines(p)])
        ref, side = [], []
        pl = self.pl
        if pl is not None:
            if pl.get("tool") == "pleats" and "a" in pl:
                ref.append([pl["a"], pl.get("b") or pl.get("at") or pl["a"]])
            elif pl.get("tool") == "pleatsfold" and pl.get("at") is not None:
                ref.append([pl["a"], pl["at"]])
            elif pl.get("tool") == "slash" and ("s0" in pl or "sid" in pl):
                try:
                    ends = self._slash_ends() if ("sid" in pl or "s1" in pl) else (pl["s0"], pl.get("at") or pl["s0"])
                    ref.append(list(ends))
                    if "side" in pl:                       # the side that spreads: a tick from the slash toward it
                        mid = ((ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2)
                        side.append([mid, pl["from"] if not pl.get("both") else pl["side"]])
                except (KeyError, TypeError):
                    pass
        out["pleatref"] = _lines2d(ref)
        out["pleatside"] = _lines2d(side)
        out["pleatprev"] = _lines2d(self._spread_preview())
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
