"""Viewer state of the Garment Pattern asset: the pattern tools of Marvelous Designer's 2D window, as its manual
describes them (plan 5.1, section "MD").  One tool is active at a time; its key is MD's.

  H  Polygon            click the points; click the first point again to close the panel.  Press and drag: the point
                        gets two Bezier handles (Illustrator's pen, MD's AI Bezier curve); click the last point again
                        to take its outgoing handle away (the next line leaves it straight), or press it and drag to
                        pull that handle alone.  Ctrl+click makes a curve point, Shift keeps the line (or the handle)
                        horizontal, vertical or at 45 degrees, Del / Backspace takes the last point back, Esc drops the
                        unfinished panel.  The length of every line (mm) is written at its middle.  Menu Length /
                        Mirror Creation (MD's Create Polygon window): the next point that many mm from the last one
                        toward the pointer; Mirror Creation (Local / X-Axis / Y-Axis through the first point) draws
                        the mirror image too and the panel closes as both halves.
  S  Rectangle          press, drag, release.  Shift: square.  Ctrl: from the centre.  A click: Create Rectangle
                        window (Width, Height in mm, Lock Ratio), the rectangle's lower left corner at the click.
  A  Transform Pattern  click a panel to select it (Shift: several), drag on empty space for a box (panels inside it;
                        Ctrl+drag: every panel it touches), drag a panel to move it (Shift: straight).  The selection
                        box has 8 size handles (Shift: keep the ratio), a rotation handle above it (Shift: 15 degree
                        steps) and a pivot in the middle: double-click it to use it (it turns orange and can be
                        dragged), then size and rotation go about it.  Del deletes.
  Z  Edit Pattern       click a point or a segment (Shift: several), drag on empty space for a box, drag to move
                        (Shift: straight).  Where several points or segments lie under the pointer, each click takes
                        the next (menu Select Overlapping: a list).  Del deletes the selected points and segments (a
                        segment's two ends become one corner at its middle).
  X  Add Point          click on a segment: it is split there by a new point (a Bezier segment keeps its shape).
  V  Edit Curve Point   click on a segment to add a curve point; click a curve point (Shift: several, or a box) and
                        drag to move them.
  C  Edit Curvature     press on a segment and drag: Bezier handles grow at both ends and the line bends to follow the
                        pointer (no point is added); drag the end of a handle to fine-tune the curvature.
  Arrow keys            move the selected panels (A) or points (Z, V) by the node's Arrow Key Step; Shift: ten times.
  F1                    (A, Z, V; also while dragging) Move by Distance: Distance, X, Y in mm.
  Right mouse button    on a segment or point (Z, X, V) selects it first, as in MD.  Split Line... (X, Z: corner
                        points; V: curve points): Line 1 / Line 2 / ratio, by segment length and count, uniform, from
                        the end or the center; several selected neighbouring segments are one line.  Change Length... shows the
                        new outline before it is applied; Lock Curve Points keeps the curve points.  Linked Editing
                        (A): Clone as Symmetric (with Sewing) / Symmetric / Instance (the clone follows the pointer,
                        click to place), Apply Linked Editing to two selected panels, Remove Linked Editing.  An
                        edit of the shape of a linked panel is made on its partner too (mirrored for a symmetric
                        link); with Sewing the seams are mirrored as well.
  2D Environment        (menu, and the node's parameters)
    Fix Grid Display    a grid of Grid Spacing is drawn, the same spacing at every zoom.
    Snap to Grid        points drawn or dragged land on the grid of Grid Spacing.
    Snap to Pattern     points drawn or dragged land on a nearby point (corner, curve point, middle of a segment) or
                        line of the other panels.
    Smart Guide         a point drawn or dragged, or a panel moved, lines up with the X or Y of a nearby point or panel
                        centre; a dashed guide line shows it.
  Display             (menu, and the node's Display parameters) Show Sewing Lines (each seam's edges in its colour,
                        joined by a dashed line), Show Line Lengths, Show Pattern Names, Show Grainline (the warp,
                        pattern y, through each panel's centre), Show Symmetry / Link Lines (linked panels' outlines in
                        blue); 2D Surface: Solid, Translucent, Wireframe (outlines only) or Random Color (one colour a
                        panel).
  Properties...         (menu) MD's Property Editor of the selected panels (A) or the panel under the pointer: Fabric
                        (Garment Sim's Fabric List), Particle Distance, Collision Thickness; Flip, Flat and Linked
                        Editing shown.  Select All with Same Property: Same Fabric / Particle Distance / Collision
                        Thickness selects every panel that has the selected panels' value.  With only internal
                        lines, shapes or points selected: their 2D Measurements (To Outline / To Center, L R U D).
  Delete All Curve Points  (menu) the selected segments (Z) become straight (curve points and Bezier handles go).
  Change Length         (menu) the one selected segment (Z) gets the length typed (mm), keeping its start, middle
                        or end in place.
  G  Internal Polygon/Line  inside a panel: click the points; click the first point again for a closed internal
                        shape, Enter (or a double-click) ends an open internal line; Ctrl curve point, Shift straight.
                        Menu Length / Mirror Creation: the Create Internal Polygon/Line window, with the Position
                        (Left, Right, Top, Bottom mm to the outline); under Mirror Creation the line closes with its
                        mirror half.  Its edges are constraint edges of the panel's mesh, numbered like outline edges
                        so seams can take them.
  Internal Rectangle / Internal Ellipse / Dart  (tool strip) press and drag inside a panel, or click for the window
                        (size in mm, Position from the outline or the centre).  A Dart is a diamond hole whose two
                        pairs of legs are sewn at once, so the solver closes it into a 3D dart.
  Right mouse button on internal lines (A selects internal shapes whole; Z their points and segments)
    Cut / Cut & Sew     the panel is cut along the selected line (open lines from outline to outline, or a closed
                        shape: its inside becomes a panel); Cut with a gap moves the new piece that far; Cut & Sew
                        sews the cut edges.  The new piece keeps its place in Garment Arrange.
    Convert to Hole / Internal Shape, Clone as Pattern / Internal Shape (with Sewing), Trace as a Pattern / an
                        Internal Shape / Internal Lines (the selected lines and baselines, joined where they cross),
    Add Point to Intersection, Add Perpendicular Internal Line (Angle From, Angle, Length, Extend, Opposite),
    Offset as Internal Line (and along Curved: lines across between two selected lines), Divide Internal
                        Lines, Extend/Trim (and Add Point), Replace as Pattern Outline, Merge Points (Join Overlapping,
                        to Point, to Average, Intersect & Merge), 2D Measurements (Show 2D Measurements: purple
                        dashed, with their lengths).
  Segment Darts         (right mouse button on an outline segment) Add Dart / Edit Dart: Total and Arm Width, Angle,
                        Length, Leg Length, Flip Side, Fold To, Blending, Cap, Keep Line Length; its legs are sewn.
                        Drag the tip (Z) along the arc of its leg length, or anywhere to change the length.  Convert
                        Dart to Outline keeps the points and drops the dart.
  Lock                  (menu) Lock All Patterns / Unlock All Patterns, Lock Pattern (the selected ones), Lock All
                        Internal Lines / Unlock All Internal Lines; locked outlines and lines are drawn grey and
                        cannot be picked, moved or deleted.
  N / B                 Segment Sewing / Edit Sewing of the Garment Sew node this pattern feeds.
  Buttons and topstitches  (tool strip; menu Buttons & Topstitch) Button, Buttonhole, Select/Move Button, Fasten
                        Button, Segment / Free / Seamline / Edit Topstitch, and the style lists, properties, along a
                        pattern, symmetric duplicates, copy / paste, fasten: python3.13libs/garment_trim_state.py.
  Craft                 (tool strip: Ellipse, Spiral, Hook & Loop, 2D Ruler, Guide Line; menu Craft) Skive, Air Pressure,
                        Hook & Loop, Pattern Archive, Variable Fold Angle, Group (Ctrl+G), Optimize Curve Points,
                        Order, Align, Distribute, Delete All Overlapping Points, Align Points, Convert Curve / Segment
                        Point, AI Bezier (Alt / Ctrl in Edit Curvature), Create Multiple, guides, Background Image:
                        python3.13libs/garment_craft_state.py.

Every edit is one undo step and is written to the node's hidden `pattern` parameter (garment_pattern.py), so the
panels' mesh in this view follows while dragging.  The garment view follows at once while a Garment Sim node is
simulated (the solver takes the new mesh in under a second)."""
import copy
import math
import time

import hou

import garment_edit as ge
import garment_internal as gi
import garment_pattern as gp
import garment_trim_state as gts
import garment_pleats_state as gps
import garment_pin_state as gpins
import garment_craft_state as gcs
import garment_decor_state as gds
import garment_layer as gly

NAME = "garment_pattern_edit"
MENU = "garment_pattern_menu"
PICK = 9.0                                    # pixels within which a point or a line is hit
CLOSE = 6.0                                   # pixels within which a click on the first point closes a polygon
SNAP = 10.0                                   # pixels within which Snap to Pattern takes a point or a line
GUIDE = 6.0                                   # pixels within which Smart Guide lines a point up
PULL = 3.0                                    # pixels a press must be dragged to give the point handles
ROT = 25.0                                    # pixels the rotation handle sits above the selection box
DOUBLE = 0.4                                  # seconds between the two clicks of a double click
TOOLS = (("polygon", "Polygon", "h", "Polygon: click the points, click the first point again to close.  Drag: Bezier handles; click the last point: break.  Ctrl+click: curve point.  Shift: straight.  Del: back.  Esc: drop.  Right mouse button: Length / Mirror Creation"),
         ("rect", "Rectangle", "s", "Rectangle: press, drag, release.  Shift: square.  Ctrl: from the centre.  Click: width and height"),
         ("move", "Transform Pattern", "a", "Transform Pattern: click a panel (Shift: several) or drag a box, drag to move it, box handles size and rotate it, double-click the pivot, F1: move by distance, Del deletes it"),
         ("edit", "Edit Pattern", "z", "Edit Pattern: click a point or a segment (Shift: several; again: the next one under the pointer) or drag a box, drag to move it, F1: move by distance, Del deletes"),
         ("addpoint", "Add Point", "x", "Add Point: click on a segment to split it there; right mouse button: Split Line"),
         ("curve", "Edit Curve Point", "v", "Edit Curve Point: click on a segment to add a curve point, click (Shift: several) or box curve points and drag to move them; right mouse button: Split Line"),
         ("bend", "Edit Curvature", "c", "Edit Curvature: press on a segment and drag to bend it; drag the end of a handle to adjust it"),
         ("ipolygon", "Internal Polygon/Line", "g", "Internal Polygon/Line: click inside a panel, then the points; double-click or Enter: an open line, the first point: a closed shape.  Ctrl+click: curve point.  Shift: straight.  Del: back.  Esc: drop.  Right mouse button: Length"),
         ("irect", "Internal Rectangle", "", "Internal Rectangle: press inside a panel, drag, release.  Shift: square.  Ctrl: from the centre.  Click: width, height and position"),
         ("iellipse", "Internal Ellipse", "", "Internal Ellipse: press inside a panel, drag, release.  Shift: circle.  Ctrl: from the centre.  Click: diameter, radius, circumference and position"),
         ("dart", "Dart", "", "Dart: press inside a panel, drag, release: a diamond dart, cut out and its legs sewn.  Click: Width (Left / Right), Height (Up / Down) and position"),
         ("smooth", "Smooth Curve", "", "Smooth Curve: press on a corner and drag to round it, or on a rounded (curved) segment and drag to round it again (D: the drag sets the curvature instead of the length); click: Round Corner by Length (length and curvature)"),
         ("csmooth", "Create Smooth Curve", "", "Create Smooth Curve: click a point or a segment (a point is added) for the start, another for the end, then the side to change; drag the reference line to make the side one smooth curve, or drag a point or segment of the side (its neighbours follow; hold D: that point alone).  Ctrl+click: curve point.  Right mouse button: Moving Distance.  Enter: done.  Del: back.  Esc: cancel all"))
TOOLS = TOOLS + gts.TOOLS2D                   # Button, Buttonhole, Select/Move Button, Fasten, Topstitch tools (garment_trim_state)
TOOLS = TOOLS + gps.TOOLS2D                   # Pleats, Pleats Fold, Slash & Spread (garment_pleats_state)
TOOLS = TOOLS + gpins.TOOLS2D                 # Tack (garment_pin_state)
TOOLS = TOOLS + gcs.TOOLS2D                   # Ellipse, Spiral, Hook & Loop, 2D Ruler, Guide Line (garment_craft_state)
TOOLS = TOOLS + gds.TOOLS2D                   # Piping, Binding, Puckering, Graphic (garment_decor_state)
KEYS = {t[2]: t[0] for t in TOOLS if t[2]}
INTERNAL_TOOLS = ("ipolygon", "irect", "iellipse", "dart")
ITEMS = {"irect": "Internal Rectangle", "iellipse": "Internal Ellipse", "dart": "Dart"}
ARROWS = {"uparrow": (0, 1), "downarrow": (0, -1), "leftarrow": (-1, 0), "rightarrow": (1, 0)}
SEW_KEYS = {"n": "sew", "b": "edit"}
ENV = (("fixgrid", "Fix Grid Display"), ("snapgrid", "Snap to Grid"), ("snappattern", "Snap to Pattern"), ("smartguide", "Smart Guide"))
# Display (menu and the node's Display folder): parameter, label, default when the node has none
DISPLAY = (("showseams", "Show Sewing Lines", True), ("showlengths", "Show Line Lengths", True), ("shownames", "Show Pattern Names", True),
           ("showgrain", "Show Grainline", False), ("showlinks", "Show Symmetry / Link Lines", True), ("showmeas", "Show 2D Measurements", False)) + gts.SHOW
# the internal line edits of the menu (Edit Pattern Z, Transform Pattern A): item -> label
CUTS = (("cut", "Cut"), ("cutsew", "Cut & Sew"), ("cutgap", "Cut Gap..."))
CONVERTS = (("tohole", "Convert to Hole"), ("toshape", "Convert to Internal Shape"))
ICLONES = (("clonepattern", "Clone as Pattern"), ("clonepatternsew", "Clone as Pattern (With Sewing)"), ("cloneinternal", "Clone as Internal Shape"))
TRACES = (("tracepattern", "Trace as a Pattern"), ("traceshape", "Trace as an Internal Shape"), ("tracelines", "Trace as Internal Lines/Shapes"))
ADDPOINTS = (("isect", "to Intersection"), ("isectsel", "to Intersection (Selected)"))
EXTENDS = (("extoutline", "to Pattern Outline"), ("extinternal", "to Internal Line"))
MERGES = (("mergeoverlap", "Join Overlapping Points", "overlap"), ("mergepoint", "Merge to Point", "point"), ("mergeavg", "Merge to Average", "average"),
          ("mergeisect", "Intersect & Merge", "intersect"))
DARTS = (("adddart", "Add Dart..."), ("editdart", "Edit Dart..."), ("dartoutline", "Convert Dart to Outline"))
# MD's advanced pattern edits (garment_edit.py)
ADVANCED = (("smoothcurve", "Create Smooth Curve"), ("roundcorner", "Smooth Curve (Round Corner by Length)..."), ("offsetoutline", "Offset Pattern Outline..."),
            ("mergepatterns", "Merge"), ("mergesym", "Merge Symmetric Patterns"), ("unfold", "Unfold"),
            ("unfoldsym", "Unfold Symmetric Editing (with Sewing)"), ("fliph", "Flip Horizontally"), ("flipv", "Flip Vertically"))
ROTATES = (("rotate", "Rotate..."), ("rot45cw", "45\u00b0 CW"), ("rot45ccw", "45\u00b0 CCW"), ("rot90cw", "90\u00b0 CW"), ("rot90ccw", "90\u00b0 CCW"),
           ("alignx", "Align to X Axis"), ("aligny", "Align to Y Axis"), ("parallel", "Parallel To..."))
TURNS = {"rot45cw": -45.0, "rot45ccw": 45.0, "rot90cw": -90.0, "rot90ccw": 90.0}
MATCHUPS = (("matchstart", "To Start"), ("matchcenter", "To Center"), ("matchend", "To End"), ("matchpoint", "Point to Point"),
            ("matchlength", "Match Measurement..."))
SELECTS = (("lasso", "Polygon Lasso Selection"), ("invert", "Invert Selection"))
# Fabric and reinforcement in 2D (garment_fabric): Align Grainline Parallel to Segment, Seam Taping of the selected
# segments / internal lines, Fold Properties of the selected internal line, Strengthen, Flip Normal, Bond, Edit Texture
FABRIC2D = (("aligngrain", "Align Grainline Parallel to Segment"), ("tape2d", "Seam Taping (Selected Segments)"),
            ("untape2d", "Remove Seam Taping"), ("foldprops2d", "Fold Properties..."), ("strengthen2d", "Strengthen / Unstrengthen"),
            ("flipnormal2d", "Flip Normal"), ("bond2d", "Bond..."), ("texture2d", "Edit Texture & Grainline..."))
CORNERS = ge.CORNERS                          # Offset Pattern Outline: Corner (Default / Right Angled / Unfilled)
SIDES = ge.SIDES                              # and Side Segment Type (Perpendicular / Extend Side Segments / Mirror)
LOCK_ITEMS = (("lockall", "Lock All Patterns"), ("unlockall", "Unlock All Patterns"), ("lockpattern", "Lock Pattern"),
              ("lockinternal", "Lock All Internal Lines"), ("unlockinternal", "Unlock All Internal Lines"))
SURFACES = ("solid", "translucent", "wireframe", "random")
FILL = {"solid": (0.36, 0.4, 0.46, 1.0), "translucent": (0.36, 0.4, 0.46, 0.35)}   # the panels' fill (behind the lines)
SEAM_COLORS = ((1.0, 0.45, 0.45), (1.0, 0.55, 0.1), (0.45, 0.9, 0.3), (0.95, 0.4, 0.85), (0.3, 0.75, 1.0), (1.0, 0.9, 0.3))
SAME = (("samefabric", "fabric", "Same Fabric"), ("samepdist", "pdist", "Same Particle Distance"), ("samecthick", "cthick", "Same Collision Thickness"))
CLONES = (("clonesymsew", gp.SYM_SEW), ("clonesym", gp.SYM), ("cloneinst", gp.INSTANCE))
LINKS = (("linksymsew", gp.SYM_SEW), ("linksym", gp.SYM), ("linkinst", gp.INSTANCE))
SIZERS = {"sw": "ne", "s": "n", "se": "nw", "e": "w", "ne": "sw", "n": "s", "nw": "se", "w": "e"}   # size handle: the one opposite
LINES = (("grid", (0.3, 0.3, 0.3), 1.0, False), ("gridmajor", (0.42, 0.42, 0.42), 1.0, False),   # drawn in this order
         ("grain", (0.55, 0.95, 0.55), 1.5, True), ("linkline", (0.45, 0.8, 1.0), 4.0, False), ("layerline", gly.LAYER_COLOR, 4.0, False),
         ("outline", (0.95, 0.95, 0.95), 2.0, False),
         ("internal", (1.0, 0.62, 0.25), 2.0, False), ("hole", (1.0, 0.4, 0.4), 2.0, False), ("baseline", (0.62, 0.62, 0.62), 1.0, True),
         ("locked", (0.45, 0.45, 0.45), 3.0, False), ("meas", (0.75, 0.45, 1.0), 1.0, True),
         ("seamline", (1.0, 1.0, 1.0), 4.0, False), ("seamlink", (1.0, 1.0, 1.0), 1.0, True), ("selline", (1.0, 0.95, 0.2), 5.0, False),
         ("hoverline", (1.0, 1.0, 1.0), 6.0, False), ("draft", (1.0, 0.75, 0.1), 3.0, False), ("preview", (0.3, 1.0, 0.45), 2.0, True),
         ("handles", (0.3, 0.9, 1.0), 1.5, False), ("smart", (1.0, 0.3, 0.85), 1.5, True), ("xbox", (1.0, 0.6, 0.1), 1.0, False),
         ("marquee", (1.0, 1.0, 1.0), 1.0, True), ("pickref", (1.0, 0.25, 0.25), 4.0, False), ("scside", (1.0, 0.55, 0.1), 5.0, False),
         ("scbase", (0.35, 0.75, 1.0), 2.0, True)) + gts.LINES2D + gps.LINES2D + gpins.LINES2D + gcs.LINES2D + gds.LINES2D
POINTS = (("corners", (0.95, 0.95, 0.95), 5.0, "LinearSquare"), ("curves", (0.3, 0.9, 1.0), 4.0, "LinearCircle"),
          ("selpts", (1.0, 0.95, 0.2), 7.0, "LinearSquare"), ("hoverpt", (1.0, 1.0, 1.0), 8.0, "Ring"), ("draftpts", (1.0, 0.75, 0.1), 5.0, "LinearSquare"),
          ("handletips", (0.3, 0.9, 1.0), 5.0, "LinearCircle"), ("snappt", (1.0, 0.3, 0.85), 10.0, "Ring"),
          ("xhandles", (1.0, 0.6, 0.1), 7.0, "LinearSquare"), ("pivot", (1.0, 1.0, 1.0), 10.0, "Ring"), ("pivoton", (1.0, 0.6, 0.1), 10.0, "Ring"))


def _near(p, a, b):
    """(distance, closest point) from p to the segment a-b, all (x, y)."""
    return gp._seg_near(p, a, b)


def _geo(polys, points=False):
    g = hou.Geometry()
    if points:
        g.createPoints([(p[0], p[1], 0.0) for p in polys])
        return g
    for pts in polys:
        if len(pts) < 2:
            continue
        poly = g.createPolygon(is_closed=False)
        for p in g.createPoints([(q[0], q[1], 0.0) for q in pts]):
            poly.addVertex(p)
    return g


def _add_line(g, line, color):
    poly = g.createPolygon(is_closed=False)
    for p in g.createPoints([(q[0], q[1], 0.0) for q in line]):
        p.setAttribValue("Cd", tuple(color))
        poly.addVertex(p)


def random_color(name):
    """Random Color (2D Surface): a colour of the panel's own, the same each time (from its name)."""
    import zlib
    h = (zlib.crc32(name.encode("utf-8")) % 360) / 360.0
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h, 0.55, 0.8)
    return (r, g, b, 0.75)


def _path_lines(path):
    """Lines of an open outline being drawn: straight between corners, a curve through curve points, Bezier with
    handles."""
    lines, run = [], [path[0]]
    for p in path[1:]:
        run.append(p)
        if p[2] == gp.CORNER:
            lines.append(gp.curve(run))
            run = [p]
    if len(run) > 1:
        lines.append(gp.curve(run))
    return lines


def _straight(pos, origin):
    """pos on the horizontal, vertical or 45 degree line through origin."""
    dx, dy = pos[0] - origin[0], pos[1] - origin[1]
    ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    L = dx * math.cos(ang) + dy * math.sin(ang)
    return (origin[0] + L * math.cos(ang), origin[1] + L * math.sin(ang))


class State(gts.Trim2D, gps.Pleats2D, gpins.Tack2D, gcs.Craft2D, gds.Decor2D):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self._trim_init()
        self._pleats_init()
        self._tack2d_init()
        self._craft_init()
        self._decor_init()
        self.node, self.tool, self.panels, self.nextid, self.lines = None, "edit", [], 1, []
        self.sel_pts, self.sel_panels, self.hover = set(), set(), None        # point ids, panel indices, ("pt"|"edge"|"panel"|"handle", ...)
        self.draft, self.cursor, self.drag, self.text = [], None, None, None   # polygon being drawn, pointer, drag in progress
        self.labels, self.closing = [], False              # (text, position) of the lengths shown; pointer snapped to the first point
        self.acted, self.drag_end, self.cooks, self.view_type = 0.0, 0.0, -1, None
        self.snapped, self.smart, self.ortho = None, [], None   # Snap to Pattern target, Smart Guide lines, Houdini's own grid before Fix Grid
        self.sel_edges, self.base, self.pointer = set(), [], None   # selected segments (edge ids), the panels as last stored, last pointer
        self.box, self.pivot, self.clicked = None, None, (0.0, None)   # marquee being dragged, pivot in use (A), (time, where) of the last click
        self.presses = (None, None)                        # (time, where) of the press before this one and of this one (Polygon Lasso)
        self.cycle, self.menu_at, self.placing, self.preview = None, None, None, []   # overlap cycling, right click place, clone following the pointer, preview lines
        self.mirror, self.rect_last, self.rect_lock, self.keep_curve = "off", (500.0, 500.0), False, False   # dialog options kept between uses
        self.last_move = (0.0, 0.0)
        self.locks, self.ilines, self.ipanel, self.cut_gap = {}, [], None, 0.0   # Lock, internal lines, panel of the internal line drawn, Cut's gap (m)
        self.ipos, self.meas_at = "outline", None                              # the Position fields of the internal shape windows: Outline or Center
        self.isize = {"irect": (100.0, 100.0), "iellipse": (100.0, 100.0), "dart": (15.0, 15.0, 60.0, 60.0)}   # their last sizes (mm)
        self.dart_opts = dict(gi.DART_DEFAULTS)            # the Dart window's options (Segment Darts), kept between uses
        self.lasso, self.picking = None, None              # Polygon Lasso points; Match Up / Parallel To waiting for its target
        self.smooth_len, self.smooth_curv, self.smooth_d = 0.03, 0.5523, False   # Smooth Curve: length, curvature, D (drag sets curvature)
        self.sc, self.sc_only = None, False                # Create Smooth Curve: its session; D held (only the pressed point moves)
        self.offset_opts = {"distance": 10.0, "count": 1, "extend": True, "line": False, "side": "extend", "corner": "default"}   # Offset Pattern Outline
        self.guides = {}
        for key, color, width, dashed in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            params = {"color1": hou.Vector4(color + (1.0,)), "line_width": width}
            if dashed:
                params["style"] = hou.drawableGeometryLineStyle.Dash1
            d.setParams(params)
            self.guides[key] = d
        for key, color, radius, style in POINTS:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "radius": radius, "style": getattr(hou.drawableGeometryPointStyle, style)})
            self.guides[key] = d
        self.label = hou.TextDrawable(scene_viewer, state_name + "_label")
        self.label.show(True)
        self.fill = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Face, state_name + "_fill", hou.Geometry())
        self.fill.setParams({"color1": hou.Vector4(1.0, 1.0, 1.0, 1.0), "use_cd": True, "backface_culling": False})
        self.bg = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Face, state_name + "_background", hou.Geometry())   # Craft: Background Image
        self.bg.setParams({"color1": hou.Vector4(1.0, 1.0, 1.0, 1.0), "use_cd": True, "backface_culling": False})
        self.names = []                                    # (name, centre) of the panels (Show Pattern Names)

    # ---- lifecycle
    def onEnter(self, kwargs):
        self._start(kwargs["node"])

    def onGenerate(self, kwargs):
        node = hou.node(getattr(hou.session, "_garment_pattern_node", "") or "") or self.scene_viewer.currentNode()
        self._start(node if node is not None and node.type().name() == "garment_pattern" else None)

    def _start(self, node):
        self.node = node
        self.sel_pts, self.sel_panels, self.hover, self.draft, self.drag, self.text = set(), set(), None, [], None, None
        self.sel_edges, self.box, self.placing, self.pivot, self.preview = set(), None, None, None, []
        self._load()
        self._front_view()
        if node is None:
            self._say("No Garment Pattern", "select a Garment Pattern node and press its Edit in Viewport button")
            self._redraw()
            return
        self._tool(gp.asked_tool("_garment_pattern_tool") or ("edit" if self.panels else "polygon"))

    def onResume(self, kwargs):
        self._load()
        self._redraw()

    def onInterrupt(self, kwargs):
        self._end_drag()
        self.hover, self.text = None, None
        self._redraw()

    def onExit(self, kwargs):
        self._end_drag()
        for d in self.guides.values():
            d.show(False)
        self.fill.show(False)
        self.bg.show(False)
        self.label.show(False)
        self._ortho_grid(False)
        if self.view_type is not None:
            self.scene_viewer.curViewport().changeType(self.view_type)
            self._others(1)
            self.view_type = None

    def onParmChangeEvent(self, kwargs):
        """The node's 2D Environment parameters changed in the parameter pane."""
        if kwargs.get("parm_name") in dict(ENV) or kwargs.get("parm_name") in [d[0] for d in DISPLAY] or kwargs.get("parm_name") in ("gridsize", "surface2d"):
            self._redraw()

    def _others(self, mode):
        hou.hscript("vieweroption -a %d %s.%s.world" % (mode, hou.ui.curDesktop().name(), self.scene_viewer.name()))

    def _front_view(self):
        """The pattern lies in the XY plane: draw in a front view with the other objects hidden, put both back on exit."""
        vp = self.scene_viewer.curViewport()
        if self.node is None or vp.type() == hou.geometryViewportType.Front:
            return
        self.view_type = vp.type()
        vp.changeType(hou.geometryViewportType.Front)
        self._others(0)

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        self._craft_draw(handle)                           # the Background Image, behind everything
        if not self.craft_hide_fill():                     # Background Image: Hide Patterns
            self.fill.draw(handle)
        for d in self.guides.values():
            d.draw(handle)
        vp = self.scene_viewer.curViewport()
        for text, at in self.labels:                       # lengths at the middle of the lines, as in MD
            s = vp.mapToScreen(hou.Vector3(at[0], at[1], 0))
            self.label.draw(handle, {"text": "<font size=4><b>%s</b></font>" % text, "color1": hou.Color((0.35, 0.65, 1.0)),
                                     "translate": hou.Vector3(s[0] + 6, s[1] + 6, 0)})
        for text, at in self.names:                        # Show Pattern Names: at the panel's centre
            s = vp.mapToScreen(hou.Vector3(at[0], at[1], 0))
            self.label.draw(handle, {"text": "<font size=5><b>%s</b></font>" % text, "color1": hou.Color((0.95, 0.95, 0.85)),
                                     "translate": hou.Vector3(s[0] - 4 * len(text), s[1], 0)})

    # ---- model
    def _load(self):
        self.panels, self.nextid = gp.load(self.node) if self.node is not None else ([], 1)
        self.locks = gp.load_locks(self.node) if self.node is not None else {}
        self.base = copy.deepcopy(self.panels)
        self._lines()
        self.sel_panels = {i for i in self.sel_panels if i < len(self.panels)}
        self.cooks = self.node.cookCount() if self.node is not None else -1

    def _lines(self):
        """The drawn lines: self.lines the outlines', self.ilines the internal lines' (their entries go on numbering
        after the outline's, their control indices are into all_points of the panel); the selection keeps what is
        still there."""
        self.lines = [gp.outline(p) for p in self.panels]
        self.ilines = []
        for pi, panel in enumerate(self.panels):
            out, off, k = [], len(panel["pts"]), len(self.lines[pi])
            for s in panel.get("internals") or ():
                for _, run, eid, line in gp.ioutline(s):
                    out.append((k, [off + i for i in run], eid, line))
                    k += 1
                off += len(s["pts"])
            self.ilines.append(out)
        self.sel_pts &= {p[3] for panel in self.panels for p in gp.all_points(panel)}
        self.sel_edges &= {l[2] for pi in range(len(self.panels)) for l in self._alines(pi)}

    def _alines(self, pi):
        """The lines of panel pi: its outline's, then its internal lines'."""
        return self.lines[pi] + self.ilines[pi]

    def _pts(self, pi):
        """The points of panel pi: its outline's, then its internal lines' (garment_pattern.all_points)."""
        return gp.all_points(self.panels[pi])

    def _free(self, pi, i=None, k=None):
        """Point i or line k of panel pi (indices of _pts / _alines) can be selected: not under a Lock."""
        panel = self.panels[pi]
        if panel.get("locked"):
            return False
        inner = (i is not None and i >= len(panel["pts"])) or (k is not None and k >= len(self.lines[pi]))
        return not self.locks.get("internals" if inner else "patterns")

    def _commit(self, label=None, drop=()):
        """Write the panels to the node; with a label as one undo step (a drag has its own undo block).  The partner
        of a linked panel whose shape changed follows it first (Linked Editing).  `drop`: edge ids that are gone,
        their seams leave the Garment Sew node in the same step."""
        self.nextid = gp.sync_links(self.panels, self.base, self.nextid)
        if label:
            with hou.undos.group("Garment Pattern: " + label):
                gp.store(self.node, self.panels, self.nextid, self.locks)
                sew = gp.downstream(self.node) if drop else None
                if sew is not None:
                    gp.drop_seams(sew, drop)
        else:
            gp.store(self.node, self.panels, self.nextid, self.locks)
        self.base = copy.deepcopy(self.panels)
        self._lines()
        self._redraw()

    def _point(self, pid):
        for panel in self.panels:
            for p in gp.all_points(panel):
                if p[3] == pid:
                    return p
        return None

    def _radius(self, pixels=PICK):
        vp = self.scene_viewer.curViewport()
        scale = (vp.mapToScreen(hou.Vector3(1, 0, 0)) - vp.mapToScreen(hou.Vector3(0, 0, 0))).length()   # pixels per metre
        return pixels / max(scale, 1e-6)

    def _hit_point(self, pos, r, kind=None):
        """(panel, index in _pts) of the point under the pointer (outline or internal, not locked), or None."""
        best = None
        for pi in range(len(self.panels)):
            for i, p in enumerate(self._pts(pi)):
                d = math.hypot(p[0] - pos[0], p[1] - pos[1])
                if d <= r and (kind is None or p[2] == kind) and (best is None or d < best[0]) and self._free(pi, i=i):
                    best = (d, pi, i)
        return best and best[1:]

    def _hit_edge(self, pos, r):
        """(panel, line index in _alines, control indices in _pts, control segment, closest point) of the line under
        the pointer (outline or internal, not locked)."""
        best = None
        for pi in range(len(self.lines)):
            for k, run, eid, line in self._alines(pi):
                if not self._free(pi, k=k):
                    continue
                for j in range(len(line) - 1):
                    d, q = _near(pos, line[j], line[j + 1])
                    if d <= r and (best is None or d < best[0]):
                        best = (d, pi, k, run, line[j][2], q)
        return best and best[1:]

    def _hit_panel(self, pos, locked=False):
        """Index of the panel under the pointer (the last drawn first); a locked one only with `locked`."""
        for pi in reversed(range(len(self.lines))):
            if not locked and not self._free(pi):
                continue
            ring = [q for k, run, eid, line in self.lines[pi] for q in line[:-1]]
            inside = False
            for j in range(len(ring)):
                a, b = ring[j], ring[(j + 1) % len(ring)]
                if (a[1] > pos[1]) != (b[1] > pos[1]) and pos[0] < a[0] + (pos[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                    inside = not inside
            if inside:
                return pi
        return None

    def _handles(self):
        """The Bezier handles shown: [(point id, side, anchor (x, y), tip (x, y))].  Edit Curvature shows every handle,
        Polygon those of the panel being drawn (id None), the other tools those of the selected points."""
        out = []
        if self.tool == "polygon":
            pts = [(i, p) for i, p in enumerate(self.draft)]
            return [(i, side, (p[0], p[1]), (p[0] + h[0], p[1] + h[1])) for i, p in pts for side in (gp.IN, gp.OUT) for h in [gp.handle(p, side)] if h]
        if self.tool == "move":
            return out
        for panel in self.panels:
            for p in gp.all_points(panel):
                if self.tool == "bend" or p[3] in self.sel_pts:
                    for side in (gp.IN, gp.OUT):
                        h = gp.handle(p, side)
                        if h:
                            out.append((p[3], side, (p[0], p[1]), (p[0] + h[0], p[1] + h[1])))
        return out

    def _hit_handle(self, pos, r):
        """(point id, side) of the handle end under the pointer, or None."""
        best = None
        for pid, side, anchor, tip in self._handles():
            d = math.hypot(tip[0] - pos[0], tip[1] - pos[1])
            if d <= r and (best is None or d < best[0]):
                best = (d, pid, side)
        return best and best[1:]

    def _candidates(self, pos, r, kind=None):
        """Everything under the pointer that a click of Edit Pattern could select, nearest first: the points (of
        `kind`) when there are any, else the segments.  -> [("pt", panel, index) | ("edge", panel, edge, run, span, q)]."""
        pts = sorted((math.hypot(p[0] - pos[0], p[1] - pos[1]), pi, i) for pi in range(len(self.panels))
                     for i, p in enumerate(self._pts(pi)) if (kind is None or p[2] == kind) and self._free(pi, i=i))
        pts = [("pt", pi, i) for d, pi, i in pts if d <= r]
        if pts or kind is not None:
            return pts
        best = {}
        for pi in range(len(self.lines)):
            for k, run, eid, line in self._alines(pi):
                if not self._free(pi, k=k):
                    continue
                for j in range(len(line) - 1):
                    d, q = _near(pos, line[j], line[j + 1])
                    if d <= r and ((pi, k) not in best or d < best[pi, k][0]):
                        best[pi, k] = (d, ("edge", pi, k, run, line[j][2], q))
        return [c for d, c in sorted(best.values(), key=lambda b: b[0])]

    def _key(self, item):
        """("pt", id) or ("edge", edge id) of a candidate."""
        if item[0] == "pt":
            return ("pt", self._pts(item[1])[item[2]][3])
        return ("edge", self._alines(item[1])[item[2]][2])

    def _xbox(self):
        """The selection box of Transform Pattern: {handle name: (x, y)} for the 8 size handles, "rot" and "pivot",
        and "box": (xmin, ymin, xmax, ymax) of the selected panels' lines; None without a selection."""
        if self.tool == "edit":                            # MD's Transform Point/Segment: a box round the selected points
            if len(self.sel_pts) < 2 or self.drag is not None and self.drag.get("kind") in ("move", "box"):
                return None
            line = [self._point(pid) for pid in self.sel_pts if self._point(pid) is not None]
            line += [q for pi in range(len(self.panels)) for k, run, eid, l in self._alines(pi) if eid in self.sel_edges for q in l]
            if len(line) < 2:
                return None
            x0, y0, x1, y1 = gp.bbox(line)
            m = self._radius(14)                           # clear of the points: a press on a point still moves it
            x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            return {"sw": (x0, y0), "s": (cx, y0), "se": (x1, y0), "e": (x1, cy), "ne": (x1, y1), "n": (cx, y1), "nw": (x0, y1), "w": (x0, cy),
                    "rot": (cx, y1 + self._radius(ROT)), "pivot": self.pivot or (cx, cy), "centre": (cx, cy), "box": (x0, y0, x1, y1)}
        line = [q for pi in self.sel_panels if pi < len(self.lines) for k, run, eid, l in self.lines[pi] for q in l]
        if not line:
            return None
        x0, y0, x1, y1 = gp.bbox(line)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return {"sw": (x0, y0), "s": (cx, y0), "se": (x1, y0), "e": (x1, cy), "ne": (x1, y1), "n": (cx, y1), "nw": (x0, y1), "w": (x0, cy),
                "rot": (cx, y1 + self._radius(ROT)), "pivot": self.pivot or (cx, cy), "centre": (cx, cy), "box": (x0, y0, x1, y1)}

    def _hit_xhandle(self, pos):
        box = self._xbox() if self.tool in ("move", "edit") else None
        if box is None:
            return None
        r = self._radius()
        hits = sorted((math.hypot(box[n][0] - pos[0], box[n][1] - pos[1]), n) for n in list(SIZERS) + ["rot"] + (["pivot"] if self.tool == "move" else []))
        return hits[0][1] if hits[0][0] <= r else None

    def _double(self, pos):
        """This click and the one before it are a double click on the same place."""
        now, (then, at) = time.monotonic(), self.clicked
        self.clicked = (now, pos)
        return at is not None and now - then < DOUBLE and math.hypot(pos[0] - at[0], pos[1] - at[1]) <= self._radius()

    def _double_empty(self, pos):
        """This press and the press just before it (on anything) are a double click on the same place."""
        prev = self.presses[0]
        return prev is not None and time.monotonic() - prev[0] < DOUBLE and math.hypot(pos[0] - prev[1][0], pos[1] - prev[1][1]) <= self._radius()

    # ---- where a point drawn or dragged lands: 2D Environment
    def _env(self, name):
        return bool(self.node is not None and self.node.evalParm(name))

    def _disp(self, name):
        """A Display toggle of the node (its default when the node has no such parameter)."""
        if self.node is None or self.node.parm(name) is None:
            return dict((k, on) for k, _, on in DISPLAY).get(name, False)
        return bool(self.node.evalParm(name))

    def _surface(self):
        return self.node.evalParm("surface2d") if self.node is not None and self.node.parm("surface2d") is not None else "solid"

    def _grid(self, pos):
        """Snap to Grid when the node has it on."""
        return gp.snap_grid(pos, self.node.evalParm("gridsize")) if self._env("snapgrid") else tuple(pos[:2])

    def _place(self, lead, exclude=(), extra=()):
        """The shift (dx, dy) that the 2D Environment gives a point drawn or dragged to `lead` (and the points `extra`
        that move with it): onto a point or line of another panel (Snap to Pattern), else onto the grid (Snap to Grid)
        and then in line with a nearby point (Smart Guide).  `exclude`: ids of the points that move."""
        self.snapped, self.smart = None, []
        if self._env("snappattern"):
            hit = gp.snap_to_pattern(lead, self.panels, self._radius(SNAP), exclude)
            if hit is not None:
                self.snapped = hit[0]
                return hit[0][0] - lead[0], hit[0][1] - lead[1]
        g = self._grid(lead)
        dx, dy = g[0] - lead[0], g[1] - lead[1]
        if self._env("smartguide"):
            refs = gp.guide_refs(self.panels, exclude) + [(p[0], p[1]) for p in self.draft]
            moving = [(p[0] + dx, p[1] + dy) for p in [lead] + list(extra)]
            ex, ey, self.smart = gp.smart_guide(moving, refs, self._radius(GUIDE))
            dx, dy = dx + ex, dy + ey
        q = self.craft_snap((lead[0] + dx, lead[1] + dy))   # Snap to Guides (garment_craft_state)
        return q[0] - lead[0], q[1] - lead[1]

    def _snap(self, pos, origin, shift, exclude=()):
        """With Shift: on the horizontal, vertical or 45 degree line through origin.  Then the 2D Environment."""
        p = _straight(pos, origin) if shift and origin is not None else (pos[0], pos[1])
        dx, dy = self._place(p, exclude)
        return (p[0] + dx, p[1] + dy)

    # ---- mouse
    def onMouseEvent(self, kwargs):
        ev = kwargs["ui_event"]
        reason, dev = ev.reason(), ev.device()
        origin, direction = ev.ray()
        if self.node is None or abs(direction[2]) < 1e-6:
            return False
        hit = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)
        pos = (hit[0], hit[1])
        try:
            shift, ctrl, screen = dev.isShiftKey(), dev.isCtrlKey(), (dev.mouseX(), dev.mouseY())
            self.alt = dev.isAltKey()
        except AttributeError:                             # a made-up event of a test
            shift, ctrl, screen = getattr(dev, "shift", False), getattr(dev, "ctrl", False), tuple(self.scene_viewer.curViewport().mapToScreen(hit))
            self.alt = getattr(dev, "alt", False)
        if self.drag is None and reason == hou.uiEventReason.Located and self.node.cookCount() != self.cooks:
            self._load()                                   # changed outside this tool (undo, another viewer)
        if reason == hou.uiEventReason.Changed:
            self.drag_end = time.monotonic()
        self.pointer = pos
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):   # (time, where) of this press and the one before
            self.presses = (self.presses[1], (time.monotonic(), pos))
        if self.lasso is not None:                         # Polygon Lasso: clicks are its corners
            if reason == hou.uiEventReason.Located:
                self._redraw()
                return False
            if self._click(reason):
                if len(self.lasso) >= 3 and math.hypot(pos[0] - self.lasso[0][0], pos[1] - self.lasso[0][1]) <= self._radius(CLOSE + 4):
                    self.lasso_finish(shift)
                else:
                    self.lasso.append(pos)
                    self._redraw()
            return True
        if self.picking is not None and reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            if self._click(reason):
                self._pick_target(pos)
            return True
        if self.drag is not None and self.drag.get("kind") == "box":
            return self._box_drag(reason, pos)
        if self.placing is not None and "shape" in self.placing:   # Clone as Pattern / Internal Shape following the pointer
            return bool(self._m_iplace(reason, pos, shift))
        return bool(getattr(self, "_m_" + self.tool)(reason, pos, shift, ctrl, screen))

    def _box_drag(self, reason, pos):
        """A press on empty space and a drag: the marquee; on release what it holds is selected (Shift: added).
        Transform Pattern takes the panels inside it (Ctrl: every panel it touches), Edit Pattern the points
        inside it and the segments with both ends inside, Edit Curve Point the curve points inside it."""
        d = self.drag
        a = d["start"]
        box = (min(a[0], pos[0]), min(a[1], pos[1]), max(a[0], pos[0]), max(a[1], pos[1]))
        if reason == hou.uiEventReason.Active:
            self.box = box
        elif reason == hou.uiEventReason.Changed:
            self.drag, self.box = None, None
            if self.tool == "move":
                got = {pi for pi, lines in enumerate(self.lines) if lines and self._free(pi) and
                       (any(gp.line_hits_box(l, box) for k, run, eid, l in lines) if d["ctrl"] else all(gp.in_box(q, box) for k, run, eid, l in lines for q in l))}
                self.sel_panels = (self.sel_panels | got) if d["shift"] else got
                self.sel_pts = {p[3] for i in self.sel_panels for p in self.panels[i]["pts"]}
                self.pivot = None
                self._say("%d panels selected" % len(self.sel_panels))
            else:
                kind = gp.CURVE if self.tool == "curve" else None
                got = {p[3] for pi in range(len(self.panels)) for i, p in enumerate(self._pts(pi))
                       if gp.in_box(p, box) and (kind is None or p[2] == kind) and self._free(pi, i=i)}
                edges = set() if kind is not None else {eid for pi in range(len(self.panels)) for k, run, eid, line in self._alines(pi)
                                                         if len(run) > 1 and all(self._pts(pi)[i][3] in got for i in run)}
                self.sel_pts = (self.sel_pts | got) if d["shift"] else got
                self.sel_edges = (self.sel_edges | edges) if d["shift"] else edges
                self._say("%d points selected" % len(self.sel_pts))
        self._redraw()
        return True

    def _click(self, reason):
        """True once per click: a real click arrives as Picked alone, a press that moves as Start, Active, Changed."""
        now = time.monotonic()
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        if now - self.acted < 0.3 or (reason == hou.uiEventReason.Picked and now - self.drag_end < 0.3):
            return False
        self.acted = now
        return True

    def _m_polygon(self, reason, pos, shift, ctrl, screen):
        if self.drag is not None and "pull" in self.drag:  # a press that drags handles out of the point it placed
            if reason == hou.uiEventReason.Active:
                self._pull(pos, shift)
            elif reason == hou.uiEventReason.Changed:
                close = self.drag["pull"] == "close"
                self.drag = None
                if close:
                    self._close_draft()
            self._redraw()
            return True
        p = self._snap(pos, self.draft[-1] if self.draft else None, shift)
        if reason == hou.uiEventReason.Located:
            self.closing = self._closes(pos)               # the pointer snaps to the first point, which lights up
            self.cursor = self.draft[0] if self.closing else p
            self._redraw()
            return False
        if not self._click(reason):
            return False
        start = reason == hou.uiEventReason.Start
        if self._closes(pos):
            if start:                                      # a drag on the first point shapes its handles; the release closes
                self.drag = {"pull": "close", "at": 0}
                self._redraw()
            else:
                self._close_draft()
        elif self.draft and math.hypot(pos[0] - self.draft[-1][0], pos[1] - self.draft[-1][1]) <= self._radius(CLOSE):
            gp.set_handle(self.draft[-1], gp.OUT, None)    # the last point again: no outgoing handle, the next line leaves it straight
            if start:                                      # and a drag pulls that handle alone (a corner of two curves)
                self.drag = {"pull": "out", "at": len(self.draft) - 1}
            self._say("Corner", "the next line leaves this point straight (drag from it: a handle of its own)")
            self._redraw()
        elif not self.draft or math.hypot(p[0] - self.draft[-1][0], p[1] - self.draft[-1][1]) > 1e-4:
            self.draft.append([p[0], p[1], gp.CURVE if ctrl and self.draft else gp.CORNER, None])
            if start:
                self.drag = {"pull": "both", "at": len(self.draft) - 1}
            self.sel_panels = set()
            self._redraw()
        return True

    def _pull(self, pos, shift):
        """Drag out the handles of the point the press placed: the outgoing one follows the pointer, the incoming one
        mirrors it ("both", "close"), or the outgoing one alone ("out")."""
        d = self.drag
        pt = self.draft[d["at"]]
        q = _straight(pos, pt) if shift else pos
        h = (q[0] - pt[0], q[1] - pt[1])
        if math.hypot(h[0], h[1]) < self._radius(PULL):     # a press that hardly moved is a click
            h = None
        gp.set_handle(pt, gp.OUT, h)
        if d["pull"] != "out":
            gp.set_handle(pt, gp.IN, (-h[0], -h[1]) if h else None)

    def _close_draft(self):
        self.nextid = gp.add_panel(self.panels, self.nextid, gp.mirror_creation(self.draft, self.mirror))
        name, self.draft, self.closing, self.cursor = self.panels[-1]["name"], [], False, None
        self.sel_panels = {len(self.panels) - 1}           # the new panel is shown selected, as in MD
        self._commit("polygon")
        self._say("Panel %s" % name, "panel %s made%s.  Draw the next one, or Z: Edit Pattern, N: Segment Sewing"
                  % (name, " with Mirror Creation (%s)" % self.mirror if self.mirror != "off" else ""))

    def _closes(self, pos):
        """The pointer is on the first point of the polygon being drawn (MD closed at 3 pixels and not at 12), and the
        panel it closes (with its mirror half under Mirror Creation) has 3 points or more."""
        return (len(self.draft) >= 2 and len(gp.mirror_creation(self.draft, self.mirror)) >= 3
                and math.hypot(pos[0] - self.draft[0][0], pos[1] - self.draft[0][1]) <= self._radius(CLOSE))

    def _rect(self, a, b, shift, ctrl):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if shift:
            side = max(abs(dx), abs(dy))
            dx, dy = math.copysign(side, dx), math.copysign(side, dy)
        x0, y0 = (a[0] - dx, a[1] - dy) if ctrl else a
        x1, y1 = a[0] + dx, a[1] + dy
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    def _m_rect(self, reason, pos, shift, ctrl, screen):
        pos = self._snap(pos, None, False)
        if reason == hou.uiEventReason.Start:
            self.drag, self.sel_panels = {"rect": pos}, set()
        elif reason == hou.uiEventReason.Active and self.drag is not None:
            c = self._rect(self.drag["rect"], pos, shift, ctrl)
            self.cursor = c
            self._redraw()
        elif reason == hou.uiEventReason.Changed and self.drag is not None:
            c = self._rect(self.drag["rect"], pos, shift, ctrl)
            self.drag, self.cursor, self.text, self.smart, self.snapped = None, None, None, [], None
            if abs(c[1][0] - c[0][0]) > 0.002 and abs(c[2][1] - c[1][1]) > 0.002:
                self.nextid = gp.add_panel(self.panels, self.nextid, c)
                self.sel_panels = {len(self.panels) - 1}
                self._commit("rectangle")
                self._say("Panel %s" % self.panels[-1]["name"], "panel %s made" % self.panels[-1]["name"])
            else:
                self._redraw()
        elif reason == hou.uiEventReason.Picked:
            if self._click(reason):                        # a click, not the end of a drag: MD's Create Rectangle window
                self._rect_dialog(pos)
        else:
            self._redraw()                                 # where the corner would land (Snap, Smart Guide)
            return False
        return True

    def _select(self, ids, shift):
        ids = set(ids)
        if shift:
            self.sel_pts ^= ids
        elif not ids <= self.sel_pts:
            self.sel_pts = ids

    def _drag_points(self, reason, pos, shift, label):
        """Move the selected points with the pointer: Start opens the undo block, Changed closes it.  The point nearest
        the press leads: it takes the 2D Environment's snapping, the rest keep their places to it."""
        if reason == hou.uiEventReason.Start and self.sel_pts:
            self.scene_viewer.beginStateUndo("Garment Pattern: " + label)
            orig = {pid: tuple(self._point(pid)[:2]) for pid in self.sel_pts}
            lead = min(sorted(orig), key=lambda pid: math.hypot(orig[pid][0] - pos[0], orig[pid][1] - pos[1]))
            centres = [gp.centre(self.panels[i]["pts"]) for i in sorted(self.sel_panels)]
            self.drag = {"start": pos, "orig": orig, "lead": lead, "centres": centres}
        elif reason == hou.uiEventReason.Active and self.drag is not None and "orig" in self.drag:
            d = self.drag
            p = _straight(pos, d["start"]) if shift else pos
            dx, dy = p[0] - d["start"][0], p[1] - d["start"][1]
            lx, ly = d["orig"][d["lead"]]
            extra = [(x + dx, y + dy) for pid, (x, y) in d["orig"].items() if pid != d["lead"]] + [(x + dx, y + dy) for x, y in d["centres"]]
            ex, ey = self._place((lx + dx, ly + dy), set(d["orig"]), extra)
            for pid, (x, y) in d["orig"].items():
                pt = self._point(pid)
                pt[0], pt[1] = x + dx + ex, y + dy + ey
            self._commit()
        elif reason == hou.uiEventReason.Changed:
            self._end_drag()

    def _end_drag(self):
        if self.drag is not None and ("orig" in self.drag or self.drag.get("undo")):
            self.scene_viewer.endStateUndo()
        self.drag, self.cursor, self.smart, self.snapped, self.box = None, None, [], None, None

    def _m_move(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        d = self.drag
        if d is not None and d.get("kind") in ("scale", "rotate", "pivot"):
            if reason == R.Active:
                self._xform(pos, shift)
            elif reason == R.Changed:
                self._end_drag()
                self._redraw()
            return True
        if self.placing is not None:                       # a clone follows the pointer until a click places it
            self.placing["at"] = pos
            if reason == R.Located:
                self._redraw()
                return False
            if reason in (R.Start, R.Picked) and self._click(reason):
                self._place_clone(pos)
            return True
        if reason == R.Located:
            hx = self._hit_xhandle(pos)
            he = None if hx else self._hit_inner(pos)
            pi = None if hx or he else self._hit_panel(pos)
            self._hover(("xhandle", hx) if hx else ("edge",) + he[:2] if he else None if pi is None else ("panel", pi))
            return False
        if reason in (R.Start, R.Picked):
            hx = None if ctrl else self._hit_xhandle(pos)
            if hx == "pivot":
                if reason == R.Picked and self._double(pos):      # MD: double-click the pivot to use it
                    self.pivot = None if self.pivot else self._xbox()["centre"]
                    self._say("Pivot %s" % ("on" if self.pivot else "off"), "size and rotation go about the %s" % ("pivot (drag it to move it)" if self.pivot else "selection box"))
                    self._redraw()
                    return True
                if reason == R.Start and self.pivot is not None:
                    self.drag = {"kind": "pivot"}
                    return True
                hx = None
            if hx is not None and hx != "pivot":
                if reason == R.Start:
                    self._start_xform(hx, pos)
                return True
            he = None if ctrl else self._hit_inner(pos)
            if he is not None:                             # an internal line or shape: selected whole, dragged alone
                self._select_shape(he[0], he[1], shift)
                self._drag_points(reason, pos, shift, "move internal shape")
                self._redraw()
                return True
            pi = self._hit_panel(pos)
            if ctrl or pi is None:                         # empty space (Ctrl: anywhere): a box
                if reason == R.Start:
                    self.drag = {"kind": "box", "start": pos, "shift": shift, "ctrl": ctrl}
                elif not shift:
                    self.sel_panels, self.sel_pts, self.pivot = set(), set(), None
                    if self._double_empty(pos):            # MD: a double click on empty space starts Polygon Lasso
                        self.lasso_start(pos)
                self._redraw()
                return True
            before = set(self.sel_panels)
            if shift:
                self.sel_panels ^= {pi}
            elif pi not in self.sel_panels:
                self.sel_panels = {pi}
            if self.sel_panels != before:
                self.pivot = None
            self.sel_pts = {p[3] for i in self.sel_panels for p in self.panels[i]["pts"]}
            link = self.panels[pi].get("link")
            self._say("Panel %s" % self.panels[pi]["name"], "panel %s selected%s: drag to move it, Del deletes it"
                      % (self.panels[pi]["name"], " (linked to %s: %s)" % (link["to"], gp.LINK_KINDS[link["kind"]]) if link else ""))
        self._drag_points(reason, pos, shift, "move panel")
        self._redraw()
        return True

    def _hit_inner(self, pos):
        """_hit_edge of an internal line or shape under the pointer, or None."""
        he = self._hit_edge(pos, self._radius())
        return he if he is not None and he[1] >= len(self.lines[he[0]]) else None

    def _start_xform(self, name, pos):
        """A press on a size handle or the rotation handle of the selection box."""
        box = self._xbox()
        self.scene_viewer.beginStateUndo("Garment Pattern: " + ("rotate" if name == "rot" else "size"))
        orig = {pid: list(self._point(pid)) for pid in self.sel_pts}
        if name == "rot":
            c = self.pivot or box["centre"]
            self.drag = {"kind": "rotate", "c": c, "a0": math.atan2(pos[1] - c[1], pos[0] - c[0]), "orig": orig, "undo": True}
        else:
            self.drag = {"kind": "scale", "handle": name, "h0": box[name], "anchor": self.pivot or box[SIZERS[name]], "orig": orig, "undo": True}

    def _xform(self, pos, shift):
        """Size (Shift: keep the ratio, at least 1 %) or turn (Shift: 15 degree steps) the selected panels while a
        handle of the selection box is dragged; or move the pivot."""
        d = self.drag
        if d["kind"] == "pivot":
            self.pivot = pos
            self._redraw()
            return
        if d["kind"] == "rotate":
            c = d["c"]
            ang = math.atan2(pos[1] - c[1], pos[0] - c[0]) - d["a0"]
            if shift:
                ang = round(ang / math.radians(15)) * math.radians(15)
            T = gp.rotate_T(c, ang)
        else:
            (ax, ay), (hx, hy), name = d["anchor"], d["h0"], d["handle"]
            sx = (pos[0] - ax) / (hx - ax) if ("e" in name or "w" in name) and abs(hx - ax) > 1e-9 else 1.0
            sy = (pos[1] - ay) / (hy - ay) if ("n" in name or "s" in name) and abs(hy - ay) > 1e-9 else 1.0
            if shift:
                if len(name) == 2:
                    L = (hx - ax) ** 2 + (hy - ay) ** 2
                    sx = sy = ((pos[0] - ax) * (hx - ax) + (pos[1] - ay) * (hy - ay)) / L if L > 1e-18 else 1.0
                else:
                    sx = sy = sx if name in ("e", "w") else sy
            T = gp.scale_T((ax, ay), max(sx, 0.01), max(sy, 0.01))
        for pid, o in d["orig"].items():
            gp.place(self._point(pid), o, T)
        self._commit()

    def _select_item(self, item, shift):
        """Select a point or a segment of the candidates (Shift: toggled)."""
        key = self._key(item)
        if item[0] == "pt":
            ids = [key[1]]
            if not shift and key[1] not in self.sel_pts:
                self.sel_edges = set()
        else:
            ids = [self._pts(item[1])[i][3] for i in item[3]]
            if shift:                                      # a segment toggled: its points with it (shared corners stay)
                self.sel_edges ^= {key[1]}
                self.sel_pts = (self.sel_pts | set(ids)) if key[1] in self.sel_edges else (self.sel_pts - set(ids))
                return
            if not set(ids) <= self.sel_pts:
                self.sel_edges = {key[1]}
            else:
                self.sel_edges |= {key[1]}
        self._select(ids, shift)

    def _m_edit(self, reason, pos, shift, ctrl, screen):
        R = hou.uiEventReason
        r = self._radius()
        d = self.drag
        if d is not None and d.get("kind") in ("scale", "rotate"):   # Transform Point/Segment: a handle of the box
            if reason == R.Active:
                self._xform(pos, shift)
            elif reason == R.Changed:
                self._end_drag()
                self._redraw()
            return True
        if reason in (R.Start, R.Picked) and not ctrl and self._hit_point(pos, r) is None:
            hx = self._hit_xhandle(pos)
            if hx is not None:
                if reason == R.Start and self._click(reason):
                    self._start_xform(hx, pos)
                return True
        if self.drag is not None and self.drag.get("kind") == "darttip":   # Segment Darts: the tip's drag sets the length
            if reason == R.Active:
                d = self.drag
                d["snapped"] = gi.move_dart_tip(d["panel"], d["dart"], pos, self._radius(SNAP), d["radius"])
                self._commit()
            elif reason == R.Changed:
                snapped = self.drag.get("snapped")
                depth = self.drag["dart"]["opts"]["depth"]
                self._end_drag()
                self._say("Dart %.1f mm" % (depth * 1000), "the dart is %.1f mm long%s" % (depth * 1000, " (on the arc of its length)" if snapped else ""))
                self._redraw()
            return True
        if reason == R.Located:
            hp = self._hit_point(pos, r)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            return False
        if reason in (R.Start, R.Picked):
            cands = self._candidates(pos, r)
            if not cands:
                self.cycle = None
                if reason == R.Start:
                    self.drag = {"kind": "box", "start": pos, "shift": shift, "ctrl": ctrl}
                    self._redraw()
                    return True
                if not shift:
                    self.sel_pts, self.sel_edges = set(), set()
                if reason == R.Picked and self._double_empty(pos):   # MD: a double click on empty space starts Polygon Lasso
                    self.lasso_start(pos)
            else:
                keys = [self._key(c) for c in cands]
                if reason == R.Picked:                     # MD: overlapping points or segments: each click takes the next
                    c = self.cycle
                    again = c is not None and c["keys"] == keys and math.hypot(pos[0] - c["at"][0], pos[1] - c["at"][1]) <= r
                    i = (c["i"] + 1) % len(cands) if again else 0
                    self.cycle = {"keys": keys, "at": pos, "i": i}
                    if again and not shift:
                        self.sel_pts, self.sel_edges = set(), set()
                else:                                      # a drag takes what is selected of them, else the nearest
                    i = next((k for k, key in enumerate(keys) if (key[1] in self.sel_pts if key[0] == "pt" else key[1] in self.sel_edges)), 0)
                self._select_item(cands[i], shift)
                if reason == R.Start and not shift and self._start_dart_tip(pos):
                    self._redraw()
                    return True
                if len(cands) > 1 and reason == R.Picked:
                    self._say("%d of %d here" % (i + 1, len(cands)), "%d points or segments lie here: click again for the next, or right mouse button > Select Overlapping" % len(cands))
            self.sel_panels = set()
        self._drag_points(reason, pos, shift, "move points")
        self._redraw()
        return True

    def _insert(self, he, kind):
        """A new point on the line of hit `he` (a Bezier span is split where it is); -> its id."""
        pi, k, run, span, q = he
        pid, self.nextid = self.nextid, self.nextid + 1
        panel, shape, local = gp.edge_owner([self.panels[pi]], self._alines(pi)[k][2])
        gp.split(shape if shape is not None else panel, local, span, q, kind, pid)
        return pid

    def _m_addpoint(self, reason, pos, shift, ctrl, screen):
        he = self._hit_edge(pos, self._radius())
        if reason == hou.uiEventReason.Located:
            self.cursor = he[4] if he else None
            self._hover(("edge",) + he[:2] if he else None)
            return False
        if not self._click(reason):
            return False
        if he is None:
            self._say("No line there", "Add Point: click on a segment of a panel")
            return False
        self.sel_pts, self.cursor = {self._insert(he, gp.CORNER)}, None
        self._commit("add point")
        self._say("Point added", "the segment is split at the new point")
        return True

    def _m_curve(self, reason, pos, shift, ctrl, screen):
        r = self._radius()
        if reason == hou.uiEventReason.Located:
            hp = self._hit_point(pos, r, gp.CURVE)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            return False
        if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            hp = self._hit_point(pos, r, gp.CURVE)
            he = None if hp else self._hit_edge(pos, r)
            if hp:                                         # MD 4.2: several curve points move together
                pid = self._pts(hp[0])[hp[1]][3]
                if shift:
                    self.sel_pts ^= {pid}
                elif pid not in self.sel_pts:
                    self.sel_pts = {pid}
                self.sel_edges = set() if not shift else self.sel_edges
            elif he and shift:                             # Shift on a line: nothing is added, the selection stays
                pass
            elif he is None and reason == hou.uiEventReason.Start:
                self.drag = {"kind": "box", "start": pos, "shift": shift, "ctrl": ctrl}
                self._redraw()
                return True
            elif he:
                if reason == hou.uiEventReason.Start:
                    self.scene_viewer.beginStateUndo("Garment Pattern: curve")
                self.sel_pts = {self._insert(he, gp.CURVE)}
                self._commit(None if reason == hou.uiEventReason.Start else "curve point")
                if reason == hou.uiEventReason.Start:      # the insert and the drag are one undo step
                    orig = {pid: tuple(self._point(pid)[:2]) for pid in self.sel_pts}
                    self.drag = {"start": pos, "orig": orig, "lead": min(orig), "centres": []}
                    self._redraw()
                    return True
            elif not shift:
                self.sel_pts, self.sel_edges = set(), set()
                self._say("No line there", "click a segment to add a curve point, or a curve point to select it")
        self._drag_points(reason, pos, False, "curve")
        self._redraw()
        return True

    def _m_bend(self, reason, pos, shift, ctrl, screen):
        """Edit Curvature: a press on a line and a drag bends it with Bezier handles at the ends of the span pressed
        (for a straight segment: its two corners); a press on the end of a handle drags that handle."""
        r = self._radius()
        d = self.drag
        if d is not None and "bend" in d:
            if reason == hou.uiEventReason.Active:
                if d["bend"] == "handle" and d.get("mode", "both") != "both":   # Alt: this handle alone, Ctrl: its length alone
                    import garment_craft
                    garment_craft.handle_drag(d["pt"], d["side"], pos, d["mode"])
                elif d["bend"] == "handle":
                    self._drag_handle(pos, shift)
                elif d["bend"] == "tobezier":               # Alt + drag on a point: a Bezier point
                    import garment_craft
                    garment_craft.point_to_bezier(d["pt"], (pos[0] - d["pt"][0], pos[1] - d["pt"][1]))
                else:
                    B = d["B"]
                    c1, c2 = gp.bend(B, d["t"], (pos[0] - d["start"][0], pos[1] - d["start"][1]))
                    gp.set_handle(d["a"], gp.OUT, (c1[0] - B[0][0], c1[1] - B[0][1]))
                    gp.set_handle(d["b"], gp.IN, (c2[0] - B[3][0], c2[1] - B[3][1]))
                self._commit()
            elif reason == hou.uiEventReason.Changed:
                self._end_drag()
                self._redraw()
            return True
        if reason == hou.uiEventReason.Located:
            hh = self._hit_handle(pos, r)
            he = None if hh else self._hit_edge(pos, r)
            self._hover(("handle",) + hh if hh else ("edge",) + he[:2] if he else None)
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        hh = self._hit_handle(pos, r)
        he = None if hh else self._hit_edge(pos, r)
        if hh:
            pt = self._point(hh[0])
            other = gp.OUT if hh[1] == gp.IN else gp.IN
            h, o = gp.handle(pt, hh[1]), gp.handle(pt, other)
            smooth = bool(o) and abs(h[0] * o[1] - h[1] * o[0]) <= 1e-3 * math.hypot(*h) * math.hypot(*o) and h[0] * o[0] + h[1] * o[1] < 0
            if reason == hou.uiEventReason.Start:
                self.scene_viewer.beginStateUndo("Garment Pattern: curvature")
                self.drag = {"bend": "handle", "pt": pt, "side": hh[1], "smooth": smooth, "undo": True, "mode": self.bezier_drag_mode(ctrl)}
            self._say("Handle", "drag the end of the handle to change the curvature (Alt: this handle alone, Ctrl: its length alone)")
        elif self.alt and self.bezier_point_drag(pos) is not None:
            pt = self._point(self.bezier_point_drag(pos))
            if reason == hou.uiEventReason.Start:
                self.scene_viewer.beginStateUndo("Garment Pattern: Bezier point")
                self.drag = {"bend": "tobezier", "pt": pt, "undo": True}
            self._say("Bezier point", "drag: the point gets two handles along the drag")
        elif he:
            pi, k, run, span, q = he
            pts = self._pts(pi)
            a, b = pts[run[span]], pts[run[span + 1]]
            self.sel_pts, self.sel_panels = {a[3], b[3]}, set()
            if reason == hou.uiEventReason.Start:
                self.scene_viewer.beginStateUndo("Garment Pattern: curvature")
                B = gp.bezier([pts[i] for i in run], span)
                self.drag = {"bend": "line", "a": a, "b": b, "B": B, "t": gp.nearest_t(B, q), "start": pos, "undo": True}
            self._say("Edit Curvature", "drag to bend the segment; the ends of its handles adjust it")
        else:
            self.sel_pts = set()
            self._say("No line there", "press on a segment of a panel and drag")
        self._redraw()
        return True

    def _drag_handle(self, pos, shift):
        """The dragged handle's end follows the pointer (Shift: at 0, 45, 90 degrees); the point's other handle stays
        in line with it if it was (a smooth point), keeping its length."""
        d = self.drag
        pt = d["pt"]
        q = _straight(pos, pt) if shift else pos
        h = (q[0] - pt[0], q[1] - pt[1])
        gp.set_handle(pt, d["side"], h)
        other = gp.OUT if d["side"] == gp.IN else gp.IN
        o = gp.handle(pt, other)
        L = math.hypot(h[0], h[1])
        if d["smooth"] and o and L > 1e-9:
            k = math.hypot(o[0], o[1]) / L
            gp.set_handle(pt, other, (-h[0] * k, -h[1] * k))

    def _hover(self, hover):
        if hover != self.hover or self.cursor is not None:
            self.hover = hover
            self._redraw()

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        self.presses = (None, None)                        # a key or a menu between two presses: no double click
        if self.tool in gts.TRIM_TOOLS and self._trim_key(key):   # Del, Ctrl+C / V, Esc, F1, arrows on buttons and topstitches
            return True
        if self.tool in gps.TOOLS and self._pleats_key(key):     # Esc, Del while picking a pleat's or a slash's points
            return True
        if self.tool == "tack2d" and self._tack2d_key(key):      # Del, Esc on a tack
            return True
        if self._craft_key(key):                                 # Ctrl+G / Ctrl+Delete (Group), Del on a guide, Esc of a craft drag
            return True
        if self.tool in gds.TOOLS and self._decor_key(key):      # graphics: Del, Ctrl+C / V / R, arrows, F1; Esc of a piping / puckering
            return True
        if key in ("esc", "escape") and (self.lasso is not None or self.picking is not None):
            self.lasso, self.picking = None, None
            self._say("Cancelled")
            self._redraw()
        elif key in ("enter", "return") and self.lasso is not None:
            self.lasso_finish()
        elif self.tool == "csmooth" and self.sc is not None and key in ("esc", "escape", "enter", "return", "del", "delete", "backspace"):
            self.sc_key(key)
        elif key == "d" and self.tool == "csmooth":
            pass                                           # held: onKeyTransitEvent
        elif key == "d" and self.tool == "smooth":
            self.smooth_d = not self.smooth_d
            self._say("Drag: %s" % ("curvature" if self.smooth_d else "length"), "Smooth Curve: a drag from a corner now sets its %s (D switches)"
                      % ("curvature" if self.smooth_d else "length"))
        elif key == "ctrl+c" and self.sel_panels:
            self.copy_panels2d()
        elif key in ("ctrl+v", "ctrl+r"):
            self.paste_panels2d(mirror=key == "ctrl+r")
        elif key in KEYS:
            self._tool(KEYS[key])
        elif key in SEW_KEYS:
            self._sew(SEW_KEYS[key])
        elif key in ("del", "delete", "backspace"):
            self._delete()
        elif key in ("enter", "return") and self.tool == "ipolygon" and len(self.draft) >= 2:
            self._finish_iline(False)
        elif key == "f1":                                  # MD: F1 (also while dragging) types the distance moved
            self._move_dialog()
        elif key.split("+")[-1] in ARROWS and self.sel_pts and self.tool != "polygon":
            dx, dy = ARROWS[key.split("+")[-1]]
            step = self.node.evalParm("arrowstep") * (10 if key.startswith("shift+") else 1)
            gp.move_points(self.panels, self.sel_pts, dx * step, dy * step)
            self.last_move = (dx * step, dy * step)
            self._commit("arrow keys")
        elif key in ("esc", "escape") and self.placing is not None:
            self.placing = None
            self._say("Clone cancelled")
            self._redraw()
        elif key in ("esc", "escape") and (self.draft or self.sel_pts or self.sel_panels or self.sel_edges):
            self.draft, self.sel_pts, self.sel_panels, self.sel_edges, self.text, self.pivot = [], set(), set(), set(), None, None
            if self.drag is not None and "pull" in self.drag:
                self.drag = None
            self._redraw()
        else:
            return False
        return True

    def onKeyTransitEvent(self, kwargs):
        """Create Smooth Curve: D held down while dragging moves the pressed point alone (MD)."""
        dev = kwargs["ui_event"].device()
        if self.tool != "csmooth" or dev.keyString().lower() != "d":
            return False
        if dev.isKeyDown():
            self.sc_only = True
        elif dev.isKeyUp():
            self.sc_only = False
        return True

    def onMenuPreOpen(self, kwargs):
        try:
            if kwargs["menu"] == "tool":
                kwargs["menu_states"]["value"] = self.tool
            elif kwargs["menu"] == MENU:
                self._menu_pick()
        except Exception:
            pass
        if kwargs.get("menu") == "surface2d":
            kwargs["menu_states"]["value"] = self._surface()
        states = kwargs.get("menu_item_states") or {}
        for item, label in ENV:                            # the 2D Environment submenu shows the node's toggles
            try:
                states[item]["value"] = self._env(item)
            except Exception:
                pass
        for item, label, _ in DISPLAY:                     # and the Display submenu its Display toggles
            try:
                states[item]["value"] = self._disp(item)
            except Exception:
                pass

    def _menu_pick(self):
        """MD: a right click on a point or a segment (Z, X, V) or a panel (A) is about it: it is selected first,
        unless it is part of the selection already.  The place clicked is kept for Split Line."""
        h, self.menu_at = self.hover, None
        if self.tool in gts.TRIM_TOOLS and self.pointer is not None:   # a button, buttonhole or topstitch right-clicked
            hit = self._trim_hit(self.pointer, ("button", "hole", "stitch"))
            if hit is not None and hit[1] not in self.trim_sel[hit[0]]:
                self.trim_sel = {"button": set(), "hole": set(), "stitch": set()}
                self.trim_sel[hit[0]] = {hit[1]}
        if h is None or h[0] not in ("pt", "edge", "panel") or h[1] >= len(self.panels):
            return
        if self.tool == "move" and h[0] == "edge" and h[2] < len(self._alines(h[1])):
            if self._alines(h[1])[h[2]][2] not in self.sel_edges:
                self._select_shape(h[1], h[2], False)
        elif self.tool == "move" and h[0] == "panel" and h[1] not in self.sel_panels:
            self.sel_panels, self.pivot = {h[1]}, None
            self.sel_pts = {p[3] for p in self.panels[h[1]]["pts"]}
        elif self.tool in ("edit", "addpoint", "curve") and h[0] == "edge" and h[2] < len(self._alines(h[1])):
            k, run, eid, line = self._alines(h[1])[h[2]]
            if eid not in self.sel_edges:
                self.sel_edges = {eid}
                self.sel_pts = {self._pts(h[1])[i][3] for i in run}
            self.menu_at = (h[1], eid, self.pointer)
        elif self.tool in ("edit", "curve") and h[0] == "pt" and h[2] < len(self._pts(h[1])):
            pid = self._pts(h[1])[h[2]][3]
            if pid not in self.sel_pts:
                self.sel_pts, self.sel_edges = {pid}, set()
            self.menu_at = (h[1], None, self.pointer, pid)   # the right-clicked point (Merge to Point goes to it)
        self._redraw()

    def onMenuAction(self, kwargs):
        item = kwargs["menu_item"]
        self.presses = (None, None)                        # a key or a menu between two presses: no double click
        if item == "tool":
            v = kwargs.get("tool")
            self._tool(TOOLS[v][0] if isinstance(v, int) else v)
        elif item in dict(ENV):
            self._set_env(item, bool(kwargs.get(item, not self._env(item))))
        elif item in [d[0] for d in DISPLAY]:
            self._set_display(item, bool(kwargs.get(item, not self._disp(item))))
        elif item == "surface2d":
            v = kwargs.get(item)
            self._set_display(item, SURFACES[v] if isinstance(v, int) else v)
        elif item == "properties":
            self.properties()
        elif item in [k for k, _, _ in SAME]:
            self.select_same(dict((k, key) for k, key, _ in SAME)[item])
        elif item == "delete":
            self._delete()
        elif item == "length":
            self._change_length()
        elif item == "matchtape":
            self.match_tape()
        elif item == "flatten":
            n = gp.drop_curve_points(self.panels, self.sel_pts)
            if n:
                self._commit("delete all curve points")
            self._say("Straight" if n else "No curve points", "%d curve points and handles deleted" % n if n else "select a curved segment (Z) first")
        elif item == "polylength":
            self._polygon_dialog()
        elif item == "move":
            self._move_dialog()
        elif item == "split":
            self._split_dialog()
        elif item == "overlap":
            self._overlap_menu()
        elif item in dict(CLONES):
            self._start_clone(dict(CLONES)[item])
        elif item in dict(LINKS):
            self._apply_link(dict(LINKS)[item])
        elif item == "unlink":
            self._unlink()
        elif item in ("cut", "cutsew"):
            self._cut(item == "cutsew")
        elif item == "cutgap":
            self._cut_gap()
        elif item in ("tohole", "toshape"):
            self._convert(item == "tohole")
        elif item in dict(ICLONES):
            self._start_iclone(item[len("clone"):])
        elif item in dict(TRACES):
            self._trace(item[len("trace"):])
        elif item in dict(ADDPOINTS):
            self._intersections(item == "isectsel")
        elif item == "perp":
            self._perp_dialog()
        elif item == "offset":
            self._offset_dialog()
        elif item == "offsetcurved":
            self._offset_curved_dialog()
        elif item == "divide":
            self._divide()
        elif item in dict(EXTENDS):
            self._extend_trim("outline" if item == "extoutline" else "internal")
        elif item == "replaceoutline":
            self._replace_outline()
        elif item in [m[0] for m in MERGES]:
            self._merge(dict((m[0], m[2]) for m in MERGES)[item])
        elif item == "meas2d":
            self._meas_dialog()
        elif item == "adddart":
            self._add_dart()
        elif item == "editdart":
            self._edit_dart()
        elif item == "dartoutline":
            self._dart_to_outline()
        elif item in dict(LOCK_ITEMS):
            self._lock(item)
        elif item == "scdistance":
            self.sc_distance()
        elif item in dict(ADVANCED) or item in dict(ROTATES) or item in dict(MATCHUPS) or item in dict(SELECTS):
            self._advanced(item)
        elif item in ("sew", "editsew"):
            self._sew("sew" if item == "sew" else "edit")
        elif item in dict(FABRIC2D):
            self.fabric2d(item)
        elif item == "drape":
            import garment_tools
            garment_tools.drape(gp.downstream(self.node))
        elif item in dict(gts.MENU2D):
            self.trim_menu(item)
        elif item in dict(gps.MENU2D):
            self.pleats_menu(item)
        elif item in dict(gly.MENU2D):
            self.layer2d(item)
        elif item in dict(gcs.MENU2D):
            self.craft2d(item)
        elif item in dict(gds.MENU2D):
            self.decor2d(item)

    def layer2d(self, item, ui=None):
        """An item of the Layer & State menu (garment_layer.menu2d: Layer, Freeze, Deactivate / Activate, Shrinkage,
        Deactivate / Activate Sewing Lines) on the selected panels (the seams of the selected segments for the sewing
        lines).  -> (short, detail) said, or None."""
        if self.node is None:
            return None
        self._commit()
        names = self._fabric_panels()
        seams = []
        sew = gp.downstream(self.node)
        if sew is not None and self.sel_edges:
            seams = [i for i, r in enumerate(gp.seam_rows(sew)) if r["a"] in self.sel_edges or r["b"] in self.sel_edges]
        try:
            out = gly.menu2d(self.node, names, item, ui=ui or hou.ui, sel_seams=seams)
        except ValueError as e:
            a, _, b = str(e).partition("|")
            self._say(a if b else "Not done", b or a)
            return None
        if out is not None:
            self._say(*out)
        self._load()
        self._redraw()
        return out

    def _fabric_panels(self):
        """Names of the selected panels, else the panels of the selected points / segments."""
        names = [self.panels[i]["name"] for i in sorted(self.sel_panels) if i < len(self.panels)]
        for e in self.sel_edges:
            o = gp.edge_owner(self.panels, e)
            if o is not None and o[0]["name"] not in names:
                names.append(o[0]["name"])
        for pid in self.sel_pts:
            o = gp.owner(self.panels, pid)
            if o is not None and o[0]["name"] not in names:
                names.append(o[0]["name"])
        return names

    def fabric2d(self, item, ui=None):
        """An item of the Fabric menu (garment_fabric), on the selection.  -> what it did, None when nothing."""
        import garment_fabric as gf
        ui = ui or hou.ui
        if self.node is None:
            return None
        self._commit()
        names = self._fabric_panels()
        try:
            if item == "aligngrain":
                if len(self.sel_edges) != 1:
                    raise ValueError("select one segment (Z), then Align Grainline Parallel to Segment")
                out = gf.align_grain(self.node, next(iter(self.sel_edges)))
                self._say("Grainline aligned", "%s: grainline %.1f degrees from pattern y, along the segment" % out)
            elif item in ("tape2d", "untape2d"):
                if item == "untape2d":
                    for n in names:
                        gf.remove_tape(self.node, n)
                    out = names
                    self._say("Taping removed", ", ".join(names) or "nothing selected")
                else:
                    if not self.sel_edges:
                        raise ValueError("select segments or internal lines (Z), then Seam Taping")
                    import garment_shape                   # the Garment Sim made from this pattern (through Object Merge): its Taping settings
                    t_ = hou.nodeType(hou.sopNodeTypeCategory(), garment_shape.SIM)
                    sim = next((n for n in (t_.instances() if t_ is not None else ()) if garment_shape.pattern_of(n) == self.node), None)
                    opts = {k: sim.evalParm(v) for k, v in (("stretch", "tapestretch"), ("bending", "tapebending"), ("width", "tapewidth"), ("ext", "tapeext"))} \
                        if sim is not None and sim.parm("tapestretch") is not None else {}
                    out = []
                    with hou.undos.group("Garment Pattern: Seam Taping"):
                        for e in sorted(self.sel_edges):
                            panel, shape, run = gp.edge_owner(self.panels, e)
                            out.append(gf.add_tape(self.node, panel["name"], edge=None if shape else e, sid=shape["sid"] if shape else None, **opts))
                    self._say("Taped %d" % len(out), "Seam Taping on %d segments / lines" % len(out))
            elif item == "foldprops2d":
                shape = next((o[1] for o in (gp.edge_owner(self.panels, e) for e in self.sel_edges) if o is not None and o[1] is not None
                              and not o[1].get("closed")), None)
                if shape is None:
                    raise ValueError("select an internal line (Z), then Fold Properties")
                f = dict({"angle": 180.0, "strength": 0.0, "rendering": "smooth"}, **(shape.get("fold") or {}))
                b, vals = ui.readMultiInput("Fold of internal line %d" % shape["sid"], ("Fold Angle (deg)", "Fold Strength (0-20)", "Fold Rendering (smooth/sharp)"),
                                            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Fold Properties",
                                            initial_contents=("%g" % f["angle"], "%g" % f["strength"], f["rendering"]))
                if b != 0:
                    return None
                r = vals[2].strip().lower()
                out = gf.set_fold(self.node, shape["sid"], angle=gp.number(vals[0]), strength=gp.number(vals[1]), rendering=r if r in gf.FOLD_RENDER else None)
                self._say("Fold set", "line %d: angle %g, strength %g, %s" % (shape["sid"], out["angle"], out["strength"], out["rendering"]))
            elif not names:
                raise ValueError("select panels (A) first")
            elif item == "strengthen2d":
                out = gf.toggle_strengthen(self.node, names)
                self._say("Strengthened" if out else "Unstrengthened", ", ".join(names))
            elif item == "flipnormal2d":
                out = gf.flip_normal(self.node, names)
                self._say("Flip Normal", ", ".join("%s %s" % (k, "flipped" if v else "back") for k, v in out.items()))
            elif item == "bond2d":
                b, vals = ui.readMultiInput("Bond of %s (preset: %s; empty: the preset's; preset 'none' removes it)" % (", ".join(names), ", ".join(gf.BOND_PRESETS)),
                                            ("Preset", "Stretch (x)", "Bending (x)", "Density (g/m2 added)"), buttons=("OK", "Cancel"),
                                            default_choice=0, close_choice=1, title="Bond", initial_contents=("Cotton", "", "", ""))
                if b != 0:
                    return None
                preset = vals[0].strip()
                preset = None if preset.lower() == "none" else next((k for k in gf.BOND_PRESETS if k.lower() == preset.lower()), None) or "Cotton"
                gf.set_bond(self.node, names, preset, gp.number(vals[1]), gp.number(vals[2]), gp.number(vals[3]))
                out = names
                self._say("Bonded" if preset else "Bond removed", "%s: %s" % (", ".join(names), preset or "none"))
            elif item == "texture2d":
                p = next(q for q in self.panels if q["name"] == names[0])
                t = dict({"offset": [0.0, 0.0], "scale": [1.0, 1.0], "rot": 0.0}, **(p.get("tex") or {}))
                b, vals = ui.readMultiInput("Texture and grainline of %s" % ", ".join(names), ("Offset U (m)", "Offset V (m)", "Width (m)", "Height (m)",
                                            "Texture Rotation (deg)", "Grainline (deg from y)"), buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
                                            title="Edit Texture & Grainline", initial_contents=tuple("%g" % v for v in (t["offset"][0], t["offset"][1], t["scale"][0],
                                                                                                                     t["scale"][1], t["rot"], p.get("grain") or 0.0)))
                if b != 0:
                    return None
                v = [gp.number(x) for x in vals]
                with hou.undos.group("Garment Pattern: Edit Texture & Grainline"):
                    gf.set_texture(self.node, names, offset=(v[0], v[1]) if None not in v[:2] else None, scale=(v[2], v[3]) if None not in v[2:4] else None, rot=v[4])
                    if v[5] is not None:
                        gf.set_grain(self.node, names, v[5])
                out = names
                self._say("Texture set", ", ".join(names))
        except ValueError as e:
            self._say("Not done", str(e))
            out = None
        self._load()
        self._redraw()
        return out

    def _set_display(self, name, value):
        """A Display toggle or the 2D Surface of the menu: written to the node's parameter (tool display: no undo step)."""
        if self.node is None or self.node.parm(name) is None:
            return
        with hou.undos.disabler():
            self.node.parm(name).set(value if isinstance(value, str) else int(value))
        self._redraw()
        label = dict((k, l) for k, l, _ in DISPLAY).get(name, "2D Surface")
        self._say("%s %s" % (label, value if isinstance(value, str) else "on" if value else "off"))

    # ---- Property Editor and Select All with Same Property
    def _chosen_panels(self):
        """Names of the selected panels (A), of the panels of the selected points (Z, V), or of the panel under the pointer."""
        idx = set(self.sel_panels)
        if not idx and self.sel_pts:
            idx = {i for i, p in enumerate(self.panels) if any(q[3] in self.sel_pts for q in p["pts"])}
        if not idx and self.hover is not None and self.hover[0] in ("pt", "edge", "panel") and self.hover[1] < len(self.panels):
            idx = {self.hover[1]}
        return [self.panels[i]["name"] for i in sorted(idx)]

    def _sim(self):
        import garment_tools
        sims = garment_tools._sims_of(self.node) if self.node is not None else []
        return sims[0] if sims else None

    def properties(self, ui=None):
        """MD's Property Editor of the chosen panels; with only internal lines, shapes or points selected, their 2D
        Measurements (To Outline / To Center).  -> what was set ({} when nothing)."""
        inner = lambda o: o is not None and o[1] is not None
        if self._sel_shapes() and not self.sel_panels and all(inner(gp.owner(self.panels, pid)) for pid in self.sel_pts) \
                and all(inner(gp.edge_owner(self.panels, e)) for e in self.sel_edges):
            return {"2D Measurements": "set"} if self._meas_dialog(ui) else {}
        names = self._chosen_panels()
        if not names:
            self._say("Nothing selected", "select panels (A) or points (Z) first")
            return {}
        import garment_shape
        sim = self._sim()
        try:
            done = gp.edit_properties(self.node, names, fabrics=garment_shape.fabric_names(sim) if sim is not None else None,
                                      arrange=garment_shape.arrange_of(sim) if sim is not None else None, ui=ui)
        except ValueError as e:
            self._say("Not set", str(e))
            return {}
        self._load()
        self._redraw()
        self._say("Properties set" if done else "Properties", "%s: %s" % (", ".join(names), ", ".join("%s %s" % kv for kv in done.items()) or "unchanged"))
        return done

    def select_same(self, key):
        """Select All with Same Property: the panels whose fabric / Particle Distance / Collision Thickness is that of
        the chosen panels become the selection (Transform Pattern).  -> their names."""
        names = self._chosen_panels()
        if not names:
            self._say("Nothing selected", "select panels (A) or points (Z) first")
            return []
        same = gp.same_property(self.panels, names, key)
        if self.tool != "move":
            self._tool("move")
        self.sel_panels = {i for i, p in enumerate(self.panels) if p["name"] in same}
        self.sel_pts = {q[3] for i in self.sel_panels for q in self.panels[i]["pts"]}
        self.sel_edges, self.pivot = set(), None
        self._redraw()
        self._say("%d selected" % len(same), "the panels with the same %s: %s" % (
            {"fabric": "fabric", "pdist": "Particle Distance", "cthick": "Collision Thickness"}[key], ", ".join(same)))
        return same

    def _set_env(self, name, on):
        """A 2D Environment toggle of the menu: written to the node's parameter of that name (one undo step)."""
        if self.node is None:
            return
        with hou.undos.group("Garment Pattern: " + dict(ENV)[name]):
            self.node.parm(name).set(int(on))
        self._redraw()
        self._say("%s %s" % (dict(ENV)[name], "on" if on else "off"))

    # ---- dialogs (MD's windows; numbers in mm)
    def _polygon_dialog(self):
        """MD's Create Polygon window, opened with the right mouse button while drawing: the next line's Length
        (from the last point toward the pointer) and Mirror Creation (off, local, x, y).  Internal Polygon/Line adds
        MD's Position: Left, Right, Top, Bottom distances (mm) from what is drawn to the panel's outline; a distance
        typed moves the drawing there."""
        if self.tool not in ("polygon", "ipolygon"):
            self._say("Polygon only", "H: Polygon or G: Internal Polygon/Line, then right mouse button > Length / Mirror Creation")
            return
        last = self.draft[-1] if self.draft else None
        toward = self.pointer if self.pointer is not None else last
        now = math.hypot(toward[0] - last[0], toward[1] - last[1]) * 1000 if last and toward else 0.0
        labels, shown = ("Length (mm)", "Mirror Creation"), ("%.1f" % now if last else "", self.mirror)
        panel = self.panels[self.ipanel] if self.tool == "ipolygon" and self.draft and self.ipanel is not None and self.ipanel < len(self.panels) else None
        if panel is not None:
            drawn = gi.shape_samples(gi.temp_shape(self.draft, closed=False)) if len(self.draft) >= 2 else [tuple(self.draft[0][:2])]
            pos0 = gi.position_fields(panel, drawn, "outline")
            labels, shown = labels + ("Left (mm)", "Right (mm)", "Top (mm)", "Bottom (mm)"), shown + pos0
        button, vals = hou.ui.readMultiInput(
            "Length of the next line from the last point toward the pointer (empty: no point).  Mirror Creation: off, local "
            "(axis through the first and the last point), x (horizontal axis through the first point), y (vertical axis)"
            + (".  Position: the distances from what is drawn to the outline left, right, above and below; type one to move it"
               if panel is not None else ""),
            labels, buttons=("OK", "Cancel"), default_choice=0, close_choice=1,
            title="Create Internal Polygon/Line" if self.tool == "ipolygon" else "Create Polygon", initial_contents=shown)
        if button != 0:
            return
        mode = vals[1].strip().lower().replace("-axis", "").replace(" axis", "")
        if mode in gp.MIRROR:
            self.mirror = mode
        if panel is not None:
            dx, dy = gi.reposition(panel, None, "outline", shown[2:6], tuple(vals[2:6]))
            if dx or dy:
                for q in self.draft:
                    q[0] += dx
                    q[1] += dy
                self._say("Moved", "the drawing moved %.1f, %.1f mm" % (dx * 1000, dy * 1000))
        length = gp.number(vals[0])
        if length and length > 0:
            if last is None:
                self._say("Click the first point", "the length is measured from the last point: click the first point first")
            else:
                p = gp.point_at_length(last, toward, length / 1000)
                self.draft.append([p[0], p[1], gp.CORNER, None])
                self._say("%.1f mm" % length, "a point %.1f mm from the last one" % length)
        self._redraw()

    def _rect_dialog(self, at):
        """MD's Create Rectangle window (a click of the Rectangle tool): Width, Height and Lock Ratio; the rectangle's
        lower left corner goes on the click."""
        w0, h0 = self.rect_last
        button, vals = hou.ui.readMultiInput(
            "Rectangle at the click.  Lock Ratio on: the size you change drives the other one at the shown ratio",
            ("Width (mm)", "Height (mm)", "Lock Ratio"), buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Create Rectangle",
            initial_contents=("%.1f" % w0, "%.1f" % h0, "on" if self.rect_lock else "off"))
        w, h = gp.number(vals[0]), gp.number(vals[1])
        if button != 0 or w is None or h is None:
            return
        self.rect_lock = gp.is_on(vals[2])
        w, h = gp.rect_size((w0, h0), (w, h), self.rect_lock)
        if w <= 0 or h <= 0:
            self._say("Size must be above 0")
            return
        self.rect_last = (w, h)
        x, y, W, H = at[0], at[1], w / 1000, h / 1000
        self.nextid = gp.add_panel(self.panels, self.nextid, [(x, y), (x + W, y), (x + W, y + H), (x, y + H)])
        self.sel_panels = {len(self.panels) - 1}
        self._commit("rectangle")
        self._say("Panel %s" % self.panels[-1]["name"], "panel %s made: %.1f x %.1f mm" % (self.panels[-1]["name"], w, h))

    def _move_dialog(self):
        """MD's Distance Moved / X-Axis / Y-Axis window (F1 or the menu; during a drag it replaces the drag)."""
        if self.tool not in ("move", "edit", "curve") or not self.sel_pts:
            self._say("Nothing selected", "select panels (A), points or segments (Z) or curve points (V) first")
            return
        d = self.drag if self.drag is not None and "orig" in self.drag and self.drag.get("kind") is None else None
        direction = self.last_move
        if d is not None:                                  # back to where the drag began; the typed move replaces it
            lx, ly = d["orig"][d["lead"]]
            lead = self._point(d["lead"])
            direction = (lead[0] - lx, lead[1] - ly)
            for pid, (x, y) in d["orig"].items():
                p = self._point(pid)
                p[0], p[1] = x, y
        shown = ("%.1f" % (math.hypot(*direction) * 1000), "%.1f" % (direction[0] * 1000), "%.1f" % (direction[1] * 1000))
        button, vals = hou.ui.readMultiInput(
            "Distance Moved (along the drag), or X and Y", ("Distance (mm)", "X (mm)", "Y (mm)"), buttons=("OK", "Cancel"),
            default_choice=0, close_choice=1, title="Move", initial_contents=shown)
        off = gp.typed_offset(shown, vals, direction) if button == 0 else None
        if off is not None:
            gp.move_points(self.panels, self.sel_pts, off[0], off[1])
            self.last_move = off
        if d is not None:
            self._commit()
            self._end_drag()
            self._redraw()
        elif off is not None:
            self._commit("move by distance")
        if off is not None:
            self._say("Moved %.1f mm" % (math.hypot(*off) * 1000), "moved by X %.1f, Y %.1f mm" % (off[0] * 1000, off[1] * 1000))

    def _overlap_menu(self):
        """Select Overlapping: a list of the points or segments under the place last clicked or right-clicked."""
        at = self.cycle["at"] if self.cycle else self.pointer
        cands = self._candidates(at, self._radius(), gp.CURVE if self.tool == "curve" else None) if at else []
        if not cands:
            self._say("Nothing here", "click where points or segments lie on each other first")
            return
        names = []
        for c in cands:
            panel = self.panels[c[1]]
            inner = "internal " if (c[2] >= len(panel["pts"]) if c[0] == "pt" else c[2] >= len(self.lines[c[1]])) else ""
            if c[0] == "pt":
                p = self._pts(c[1])[c[2]]
                names.append("%s: %s%s point %d" % (panel["name"], inner, "curve" if p[2] == gp.CURVE else "corner", p[3]))
            else:
                names.append("%s: %ssegment %d (%.1f mm)" % (panel["name"], inner, self._key(c)[1], gi.length(self._alines(c[1])[c[2]][3]) * 1000))
        got = hou.ui.selectFromList(names, exclusive=True, title="Select Overlapping", message="Points or segments here", clear_on_cancel=True)
        if got:
            self.sel_pts, self.sel_edges = set(), set()
            self._select_item(cands[got[0]], False)
            self._redraw()

    def _split_dialog(self):
        """MD's Split Line window (Add Point X and Edit Pattern Z: corner points; Edit Curve Point V: curve points) for
        the selected segments, neighbours taken as one line, or the one right-clicked."""
        if self.tool not in ("addpoint", "edit", "curve"):
            self._say("Split Line", "X: Add Point, Z: Edit Pattern or V: Edit Curve Point, then right mouse button on a segment")
            return
        groups = [(pi, ch) for pi, panel in enumerate(self.panels) for ch in gp.chains(panel, self.sel_edges & {e for r, e in gp.edges(panel)})]
        if not groups:
            self._say("Select a segment", "right-click a segment, or select segments (Z) first")
            return
        if self.menu_at is not None:                       # the right-clicked line first: Line 1 runs to the place clicked
            groups.sort(key=lambda g: self.menu_at[1] not in g[1])
        pi, ch = groups[0]
        L = gp.chain_length(self.panels[pi], ch)
        d0 = L / 2
        if self.menu_at is not None and self.menu_at[1] in ch and self.menu_at[2] is not None:
            line = [q for e in ch for q in gp.curve([self.panels[pi]["pts"][i] for i in gp.run_of(self.panels[pi], e)], 48)]
            j = min(range(len(line) - 1), key=lambda j: _near(self.menu_at[2], line[j], line[j + 1])[0])
            q = _near(self.menu_at[2], line[j], line[j + 1])[1]
            d0 = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line[:j + 1], line[1:j + 1])) + math.hypot(q[0] - line[j][0], q[1] - line[j][1])
        shown = ("%.1f" % (d0 * 1000), "%.1f" % ((L - d0) * 1000), "%.1f" % (100 * d0 / L), "%.1f" % (d0 * 1000), "2", "start")
        button, vals = hou.ui.readMultiInput(
            "Split Line: %d line(s), the first %.1f mm.  Split into Two Lines takes Line 1, or Line 2, or the Ratio you change; "
            "Split by Length a point every Segment Length (Number of Segments of them, 0: as many as fit); Uniform Split "
            "Number of Segments equal pieces.  Direction: from the start, the end or the center" % (len(groups), L * 1000),
            ("Line 1 (mm)", "Line 2 (mm)", "Ratio of Line 1 (%)", "Segment Length (mm)", "Number of Segments", "Direction (start / end / center)"),
            buttons=("Split into Two Lines", "Split by Length", "Uniform Split", "Cancel"), default_choice=0, close_choice=3, title="Split Line",
            initial_contents=shown)
        req = gp.split_request(shown, vals, button) if button in (0, 1, 2) else None
        if req is None:
            return
        kind = gp.CURVE if self.tool == "curve" else gp.CORNER
        new = []
        for pi, ch in groups:
            ids, self.nextid = gp.split_chain(self.panels[pi], ch, gp.split_distances(gp.chain_length(self.panels[pi], ch), req), kind, self.nextid)
            new += ids
        if not new:
            self._say("No point added", "the values put no point inside the line")
            return
        if kind == gp.CURVE:
            self.sel_pts, self.sel_edges = set(new), set()
        self._commit("split line")
        self._say("%d points added" % len(new), "Split Line: %d %s points added" % (len(new), "curve" if kind == gp.CURVE else "corner"))

    def _selected_edge(self):
        """(panel index, control indices) of the one selected segment (or of the one segment whose two ends are
        selected), or None."""
        if len(self.sel_edges) == 1:
            eid = next(iter(self.sel_edges))
            for pi, panel in enumerate(self.panels):
                run = gp.run_of(panel, eid)
                if run is not None:
                    return pi, run
        found = [(pi, run) for pi, panel in enumerate(self.panels) for run, eid in gp.edges(panel)
                 if panel["pts"][run[0]][3] in self.sel_pts and panel["pts"][run[-1]][3] in self.sel_pts]
        return found[0] if len(found) == 1 else None

    def _change_length(self):
        """MD's Change Length window: the length, Lock Curve Points and the place that stays; the new outline is
        shown (green, dashed) and applied with OK, Change goes back to the window."""
        hit = self._selected_edge()
        if hit is None:
            self._say("Select one segment", "Change Length: right-click one segment (Z), then Change Length")
            return
        pi, run = hit
        old = gp.edge_length(self.panels[pi], run)
        text, keep = "%.1f" % (old * 1000), self.keep_curve
        try:
            while True:
                button, vals = hou.ui.readMultiInput(
                    "Length of the segment, now %.1f mm.  Lock Curve Points on: only the end corners move" % (old * 1000),
                    ("Length (mm)", "Lock Curve Points"), buttons=("Keep Start", "Keep Middle", "Keep End", "Cancel"),
                    default_choice=0, close_choice=3, title="Change Length", initial_contents=(text, "on" if keep else "off"))
                length = (gp.number(vals[0]) or 0.0) / 1000
                if button not in (0, 1, 2) or length <= 0:
                    return
                text, keep = vals[0], gp.is_on(vals[1])
                self.keep_curve = keep
                trial = copy.deepcopy(self.panels[pi])
                gp.set_length(trial, run, length, ("start", "middle", "end")[button], keep)
                self.preview = [line for k, r, e, line in gp.outline(trial)]
                self._redraw()
                answer = hou.ui.displayMessage("Change Length to %.1f mm (%s%s): the new outline is drawn green.  Apply it?"
                                               % (length * 1000, ("keep start", "keep middle", "keep end")[button], ", curve points locked" if keep else ""),
                                               buttons=("OK", "Change", "Cancel"), default_choice=0, close_choice=2, title="Change Length")
                if answer == 0:
                    self.panels[pi]["pts"] = trial["pts"]
                    self.preview = []
                    self._commit("change length")
                    self._say("%.1f mm" % (gp.edge_length(self.panels[pi], run) * 1000),
                              "the segment was %.1f mm, now %.1f mm" % (old * 1000, gp.edge_length(self.panels[pi], run) * 1000))
                    return
                if answer != 1:
                    return
        finally:
            self.preview = []
            self._redraw()

    def match_tape(self, ui=None):
        """MD's Avatar Measure, a pattern line on a tape measure: the selected segment takes the length of a tape of a
        Garment Avatar (garment_measure; the end corner moves, Lock Curve Points as Change Length's).  -> (tape name,
        new length) or None."""
        import garment_measure
        ui = ui or hou.ui
        hit = self._selected_edge()
        if hit is None:
            self._say("Select one segment", "Match Length to Avatar Tape: right-click one segment (Z), then this")
            return None
        tapes = garment_measure.all_tapes()
        if not tapes:
            self._say("No tape measures", "make a tape measure on a Garment Avatar first (its tool: Basic / Surface Tape, Circumference, Height)")
            return None
        rows = ["%s / %s (%s %s): %.1f mm" % (n.name(), t["name"], t["type"].title(), garment_measure.KIND_NAMES[t["kind"]], L * 1000) for n, t, L in tapes]
        got = ui.selectFromList(rows, exclusive=True, title="Match Length to Avatar Tape", message="The segment takes this tape's length")
        if not got:
            return None
        node, tape, length = tapes[got[0]]
        pi, run = hit
        old = gp.edge_length(self.panels[pi], run)
        gp.set_length(self.panels[pi], run, float(length), "start", self.keep_curve)
        self._commit("match length to avatar tape")
        new = gp.edge_length(self.panels[pi], run)
        self._say("%.1f mm" % (new * 1000), "the segment was %.1f mm, now %s's %.1f mm" % (old * 1000, tape["name"], new * 1000))
        return tape["name"], new

    # ---- Linked Editing
    def _selected_names(self):
        return [self.panels[i]["name"] for i in sorted(self.sel_panels) if i < len(self.panels)]

    def _start_clone(self, kind):
        """Clone Pattern with Linked Editing: the clone of the selected panels follows the pointer (drawn dashed);
        a click places it, Esc cancels."""
        names = self._selected_names() if self.tool == "move" else []
        if not names:
            self._say("Select a panel", "A: Transform Pattern, select the panels to clone, then right mouse button > Clone")
            return
        box = self._xbox()["box"]
        self.placing = {"kind": kind, "names": names, "at": (box[2] + (box[2] - box[0]) / 2 + 0.05, (box[1] + box[3]) / 2)}
        self._say("Click to place", "%s: click where the clone goes (Esc cancels)" % gp.LINK_KINDS[kind])
        self._redraw()

    def _place_clone(self, at):
        p, self.placing = self.placing, None
        names, self.nextid = gp.clone(self.panels, p["names"], p["kind"], at, self.nextid)
        self.sel_panels = {i for i, panel in enumerate(self.panels) if panel["name"] in names}
        self.sel_pts = {q[3] for i in self.sel_panels for q in self.panels[i]["pts"]}
        with hou.undos.group("Garment Pattern: clone with linked editing"):
            self._commit()
            seams = self._mirror_seams() if p["kind"] == gp.SYM_SEW else 0
        self._say("Cloned: %s" % ", ".join(names), "%s of %s%s" % (gp.LINK_KINDS[p["kind"]], ", ".join(p["names"]),
                                                                   ", %d seams mirrored" % seams if p["kind"] == gp.SYM_SEW else ""))

    def _mirror_seams(self):
        sew = gp.downstream(self.node)
        return gp.mirror_seams(sew, self.panels) if sew is not None else 0

    def _apply_link(self, kind):
        """Apply Linked Editing to the two selected panels: the second takes the exact shape of the first."""
        names = self._selected_names() if self.tool == "move" else []
        if len(names) != 2:
            self._say("Select two panels", "A: Transform Pattern, Shift+click two panels, then right mouse button > Apply Linked Editing")
            return
        ok, self.nextid = gp.link(self.panels, names[0], names[1], kind, self.nextid)
        if not ok:
            self._say("Not linked", "%s and %s are not %s of each other (same points, mirrored or not)"
                      % (names[0], names[1], "mirror images" if kind != gp.INSTANCE else "copies"))
            return
        self.base = [copy.deepcopy(p) if p["name"] == names[1] else b for p, b in zip(self.panels, self.base)] \
            if len(self.base) == len(self.panels) else copy.deepcopy(self.panels)   # the snapped panel is not an edit to follow
        with hou.undos.group("Garment Pattern: apply linked editing"):
            self._commit()
            seams = self._mirror_seams() if kind == gp.SYM_SEW else 0
        self._say("Linked", "%s and %s: %s%s" % (names[0], names[1], gp.LINK_KINDS[kind], ", %d seams mirrored" % seams if kind == gp.SYM_SEW else ""))

    def _unlink(self):
        names = self._selected_names() if self.tool == "move" else []
        gone = gp.unlink(self.panels, names)
        if not gone:
            self._say("Not linked", "select linked panels (A) first")
            return
        self._commit("remove linked editing")
        self._say("Unlinked", "Linked Editing removed: %s" % ", ".join(gone))

    def _tool(self, tool):
        info = {t[0]: t for t in TOOLS}.get(tool)
        if info is None:
            return
        self._end_drag()
        if self.tool == "move" and tool != "move":         # panels selected in Transform Pattern are not points to edit
            self.sel_pts = set()
        self.tool, self.draft, self.hover, self.text, self.cursor, self.closing = tool, [], None, None, None, False
        self.ipanel, self.meas_at = None, None
        self.sc, self.sc_only, self.picking, self.lasso = None, False, None, None
        self.placing, self.box = None, None
        self._trim_reset()
        self._pleats_reset()
        self._craft_reset()
        self._decor_reset()
        if tool != "move":
            self.sel_panels, self.pivot = set(), None
        if tool == "curve":                                # Edit Curve Point selects and moves curve points only
            self.sel_pts = {p[3] for panel in self.panels for p in gp.all_points(panel) if p[2] == gp.CURVE and p[3] in self.sel_pts}
        if tool in INTERNAL_TOOLS:
            self.sel_pts, self.sel_edges = set(), set()
        self._say(info[1], info[3] + ".  Right mouse button: menu")
        self._redraw()

    def _sew(self, tool):
        sew = gp.downstream(self.node) if self.node is not None else None
        if sew is None:
            self._say("No Garment Sew", "connect a Garment Sew node to this pattern to sew it")
            return
        import hdefereval, garment_tools                   # leave this state after the handler returns
        hdefereval.executeDeferred(garment_tools.pick_seams, sew, tool)

    def copy_panels2d(self):
        """Ctrl+C: the selected panels (with their internal shapes, buttons, topstitches) to the tool's clipboard.
        -> their names."""
        rows = [self.panels[i] for i in sorted(self.sel_panels) if i < len(self.panels)]
        if not rows:
            self._say("Nothing to copy", "select panels (Transform Pattern A) first")
            return []
        self.panel_clip = copy.deepcopy(rows)
        self._say("Copied %d" % len(rows), ", ".join(p["name"] for p in rows))
        return [p["name"] for p in rows]

    def paste_panels2d(self, mirror=False, at=None):
        """Ctrl+V / Ctrl+R (Mirror Paste): copies of the copied panels with the centre of their box at `at` (the
        pointer; beside the pattern without one), mirrored left-right for Mirror Paste: new ids and numbered names,
        internal shapes, tapes, folds, buttons and topstitches with them (garment_place._copy_panel).  -> the names."""
        import garment_place
        clip = getattr(self, "panel_clip", None)
        if not clip:
            self._say("Nothing copied", "Ctrl+C on selected panels first")
            return []
        box = gp.bbox([q for p in clip for q in p["pts"]])
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if at is None:
            at = self.pointer
        if at is None:
            allb = gp.bbox([q for p in self.panels for q in p["pts"]])
            at = (allb[2] + 0.1 + (box[2] - box[0]) / 2, cy)
        dx = (at[0] - cx, at[1] - cy)
        made = []
        for src in clip:
            p, self.nextid = garment_place._copy_panel(src, self.panels, self.nextid, mirror, dx, cx)
            self.panels.append(p)
            made.append(p["name"])
        self.sel_panels = set(range(len(self.panels) - len(made), len(self.panels)))
        self.sel_pts = {q[3] for i in self.sel_panels for q in self.panels[i]["pts"]}
        self._commit("Mirror Paste" if mirror else "Paste")
        self._say("Mirror Pasted" if mirror else "Pasted", ", ".join(made))
        self._redraw()
        return made

    def _delete(self):
        if self.tool in gts.TRIM_TOOLS:                    # the selected buttons, buttonholes, topstitches
            self.delete_trim()
            return
        if self.tool in ("polygon", "ipolygon"):
            if self.draft:
                self.draft.pop()
                self.drag = None
                self._redraw()
            return
        if self.tool == "move" and self.sel_panels:
            names = [self.panels[i]["name"] for i in sorted(self.sel_panels)]
            self.panels = [p for i, p in enumerate(self.panels) if i not in self.sel_panels]
            self.sel_panels, self.sel_pts, self.pivot = set(), set(), None
            self._commit("delete panel")
            self._say("Panel deleted", "deleted: %s" % ", ".join(names))
        elif self.sel_pts or self.sel_edges:
            # selected segments collapse; points selected apart from them are deleted
            inner = self._delete_internal()                # internal lines and shapes first
            outline_ids = {p[3] for panel in self.panels for p in panel["pts"]}
            self.sel_pts &= outline_ids
            seg_pts = {panel["pts"][i][3] for panel in self.panels for run, e in gp.edges(panel) if e in self.sel_edges for i in run}
            points = {pid for pid in self.sel_pts - seg_pts if not gp.is_locked(self.panels, self.locks, pid=pid)}
            done = kept = 0
            for panel in self.panels:
                if gp.is_locked(self.panels, self.locks, panel=panel):
                    continue
                d, k = gp.delete_segments(panel, [e for run, e in gp.edges(panel) if e in self.sel_edges])
                done, kept = done + d, kept + k
            for panel in self.panels:
                panel["pts"] = [p for p in panel["pts"] if p[3] not in points]
            gone = [p["name"] for p in self.panels if len(p["pts"]) < 3]
            self.panels = [p for p in self.panels if len(p["pts"]) >= 3]
            self.sel_pts, self.sel_edges, self.sel_panels = set(), set(), set()
            if done or points or inner:
                self._commit("delete")
            parts = (["%d segments" % done] if done else []) + (["%d points" % len(points)] if points else []) + \
                (["%d internal lines, segments or points" % inner] if inner else [])
            self._say("Deleted" if parts else "Not deleted", "%s deleted%s%s" % (" and ".join(parts) or "nothing",
                      " (%d segments kept: a panel needs 3 points)" % kept if kept else "",
                      " (panel %s is gone: fewer than 3 points)" % ", ".join(gone) if gone else ""))

    # ---- internal lines and shapes: MD's Internal Shape tool group
    def _ipanel_at(self, pos):
        """Index of the panel the internal shape tools draw in at pos (inside it or on its outline), or None (said why)."""
        pi = gi.panel_at(self.panels, pos)
        if pi is None:
            r = self._radius()
            near = [(min(_near(pos, a, b)[0] for k, run, eid, line in lines for a, b in zip(line, line[1:])), i)
                    for i, lines in enumerate(self.lines) if lines]
            near = [n for n in near if n[0] <= r]
            pi = min(near)[1] if near else None
        if pi is None:
            self._say("Inside a pattern", "the internal shape tools draw inside a panel: press or click inside one")
            return None
        if self.panels[pi].get("locked"):
            self._say("Locked", "panel %s is locked (right mouse button > Lock > Unlock All Patterns)" % self.panels[pi]["name"])
            return None
        return pi

    def _icloses(self, pos):
        return len(self.draft) >= 3 and math.hypot(pos[0] - self.draft[0][0], pos[1] - self.draft[0][1]) <= self._radius(CLOSE)

    def _m_ipolygon(self, reason, pos, shift, ctrl, screen):
        """Internal Polygon/Line: the first click inside a panel, then the points (Ctrl: curve point, Shift: straight);
        a double-click (or Enter) ends an open line, a click on the first point closes the shape."""
        R = hou.uiEventReason
        p = self._snap(pos, self.draft[-1] if self.draft else None, shift)
        if reason == R.Located:
            self.closing = self._icloses(pos)
            self.cursor = self.draft[0] if self.closing else p
            self.meas_at = p
            self._redraw()
            return False
        if reason not in (R.Start, R.Picked):
            return True
        if reason == R.Picked and self._double(pos) and len(self.draft) >= 2:
            self._finish_iline(False)                      # MD: a double-click ends the line
            return True
        if not self._click(reason):
            return False
        if self._icloses(pos):
            self._finish_iline(True)
            return True
        if not self.draft:
            pi = self._ipanel_at(p)
            if pi is None:
                return True
            self.ipanel = pi
        elif math.hypot(p[0] - self.draft[-1][0], p[1] - self.draft[-1][1]) <= 1e-4:
            return True
        self.draft.append([p[0], p[1], gp.CURVE if ctrl and self.draft else gp.CORNER, None])
        self._redraw()
        return True

    def _finish_iline(self, closed):
        """The internal line (closed: shape) drawn becomes part of its panel."""
        if self.ipanel is None or self.ipanel >= len(self.panels) or len(self.draft) < (3 if closed else 2):
            return
        panel = self.panels[self.ipanel]
        draft = [list(q) for q in self.draft]
        draft[0][2] = draft[-1][2] = gp.CORNER
        whole = gp.mirror_creation(draft, self.mirror)    # Mirror Creation: the mirror half too, closed
        if len(whole) > len(draft):
            draft, closed = whole, True
        pts = [(q[0], q[1], q[2]) + tuple(q[3:]) for q in draft]
        shape, self.nextid = gi.new_shape(panel, pts, self.nextid, closed, "polygon" if closed else "line")
        self.draft, self.closing, self.cursor, self.ipanel = [], False, None, None
        self._commit("internal polygon" if closed else "internal line")
        self._say("Internal %s" % ("shape" if closed else "line"), "%s of %d points made in panel %s"
                  % ("internal shape" if closed else "internal line", len(pts), panel["name"]))

    def _ibox_points(self, box, tool=None):
        """The control points the tool makes in the box (x0, y0, x1, y1): a rectangle, an ellipse, a diamond dart."""
        tool = tool or self.tool
        x0, y0, x1, y1 = box
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        if tool == "irect":
            return gi.rect_points(box)
        if tool == "iellipse":
            return gi.ellipse_points(c, (x1 - x0) / 2, (y1 - y0) / 2)
        return gi.dart_points(c, (x1 - x0) / 2, (x1 - x0) / 2, (y1 - y0) / 2, (y1 - y0) / 2)

    def _m_ibox(self, reason, pos, shift, ctrl, screen):
        """Internal Rectangle / Internal Ellipse / Dart: press inside a panel, drag (Shift: square or circle, Ctrl:
        from the centre), release; a click opens the tool's window."""
        R = hou.uiEventReason
        pos = self._snap(pos, None, False)
        d = self.drag if self.drag is not None and "ibox" in self.drag else None
        if reason == R.Start:
            pi = self._ipanel_at(pos)
            self.drag = {"ibox": pos, "pi": pi} if pi is not None else None
        elif reason == R.Active and d is not None:
            self.cursor = gi.shape_samples(gi.temp_shape(self._ibox_points(gi.drag_box(d["ibox"], pos, shift, ctrl))))
            self._redraw()
        elif reason == R.Changed and d is not None:
            box = gi.drag_box(d["ibox"], pos, shift, ctrl)
            self.drag, self.cursor, self.smart, self.snapped = None, None, [], None
            if box[2] - box[0] > 0.002 and box[3] - box[1] > 0.002:
                self._add_ishape(d["pi"], self._ibox_points(box))
            else:
                self._redraw()
        elif reason == R.Picked:
            if self._click(reason):
                pi = self._ipanel_at(pos)
                if pi is not None:
                    self._ishape_dialog(pi, pos)
        else:
            self.meas_at = pos                             # Show 2D Measurements: the pointer's distances
            self._redraw()
            return False
        return True

    _m_irect = _m_iellipse = _m_dart = _m_ibox

    def _add_seams(self, rows):
        """The seams `rows` (garment_internal) go to the Garment Sew node this pattern feeds.  -> how many."""
        sew = gp.downstream(self.node) if rows else None
        return gp.add_seams(sew, rows) if sew is not None else 0

    def _add_ishape(self, pi, pts, tool=None):
        """An internal rectangle or ellipse, or a dart (a diamond hole whose legs are sewn), in panel pi."""
        tool = tool or self.tool
        panel = self.panels[pi]
        rows = []
        if tool == "dart":
            shape, self.nextid = gi.new_shape(panel, pts, self.nextid, True, "dart", hole=True)
            rows = gi.dart_seams(panel, shape)
        else:
            shape, self.nextid = gi.new_shape(panel, pts, self.nextid, True, {"irect": "rect", "iellipse": "ellipse"}[tool])
        with hou.undos.group("Garment Pattern: " + ITEMS[tool]):
            self._commit()
            sewn = self._add_seams(rows)
        box = gp.bbox(gi.shape_samples(shape))
        self._say(ITEMS[tool], "%s %.1f x %.1f mm made in panel %s%s" % (ITEMS[tool], (box[2] - box[0]) * 1000, (box[3] - box[1]) * 1000,
                                                                     panel["name"], ", its legs sewn (%d seams)" % sewn if tool == "dart" else ""))
        return shape

    def _isize_request(self, tool, shown, typed, old):
        """The size (mm) the window of the internal shape tool asks for."""
        v = [gp.number(t) for t in typed]
        if tool == "iellipse":
            if v[3] is not None and gp.changed(shown[3], typed[3]):          # Circumference: the same shape scaled
                k = v[3] / max(gi.ellipse_circumference(old[0] / 2, old[1] / 2), 1e-9)
                return (old[0] * k, old[1] * k)
            if v[2] is not None and gp.changed(shown[2], typed[2]):          # Radius: a circle
                return (2 * v[2], 2 * v[2])
            return (v[0] if v[0] is not None else old[0], v[1] if v[1] is not None else old[1])
        return tuple(x if x is not None else o for x, o in zip(v, old))

    def _ishape_dialog(self, pi, at, ui=None):
        """MD's Create Rectangle / Create Ellipse / Create Dart window of a click inside a panel: the size (mm) and
        the Position: Left, Right, Top, Bottom distances (mm) to the panel's outline from the shape's sides (Outline)
        or its centre (Center).  The shape is centred on the click unless a distance is typed."""
        tool, panel = self.tool, self.panels[pi]
        size = self.isize[tool]

        def build(sz):
            if tool == "irect":
                w, h = sz[0] / 2000, sz[1] / 2000
                return gi.rect_points((at[0] - w, at[1] - h, at[0] + w, at[1] + h))
            if tool == "iellipse":
                return gi.ellipse_points(at, sz[0] / 2000, sz[1] / 2000)
            return gi.dart_points(at, sz[0] / 1000, sz[1] / 1000, sz[2] / 1000, sz[3] / 1000)
        if tool == "irect":
            labels, shown = ("Width (mm)", "Height (mm)"), ("%.1f" % size[0], "%.1f" % size[1])
        elif tool == "iellipse":
            labels = ("Diameter Width (mm)", "Diameter Height (mm)", "Radius (mm)", "Circumference (mm)")
            shown = ("%.1f" % size[0], "%.1f" % size[1], "%.1f" % (size[0] / 2) if abs(size[0] - size[1]) < 1e-9 else "",
                     "%.1f" % (gi.ellipse_circumference(size[0] / 2, size[1] / 2)))
        else:
            labels = ("Width Left (mm)", "Width Right (mm)", "Height Up (mm)", "Height Down (mm)")
            shown = tuple("%.1f" % v for v in size)
        n = len(labels)
        pos0 = gi.position_fields(panel, gi.shape_samples(gi.temp_shape(build(size))), self.ipos)
        shown = shown + (self.ipos,) + pos0
        button, vals = (ui or hou.ui).readMultiInput(
            "%s in panel %s, centred on the click.  Position: the distances to the outline left, right, above and below, "
            "from the shape's sides (outline) or its centre (center); type one to move the shape there" % (ITEMS[tool], panel["name"]),
            labels + ("Position (outline / center)", "Left (mm)", "Right (mm)", "Top (mm)", "Bottom (mm)"),
            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Create " + ITEMS[tool], initial_contents=shown)
        if button != 0:
            return None
        new = self._isize_request(tool, shown[:n], vals[:n], size)
        if min(new) <= 0:
            self._say("Size must be above 0")
            return None
        mode = "center" if str(vals[n]).strip().lower().startswith("c") else "outline"
        pts = build(new)
        now = gi.position_fields(panel, gi.shape_samples(gi.temp_shape(pts)), mode)
        typed = tuple(vals[n + 1 + j] if gp.changed(shown[n + 1 + j], vals[n + 1 + j]) else now[j] for j in range(4))
        dx, dy = gi.reposition(panel, None, mode, now, typed)
        pts = [(p[0] + dx, p[1] + dy) + tuple(p[2:]) for p in pts]
        self.isize[tool], self.ipos = new, mode
        return self._add_ishape(pi, pts, tool)

    # ---- the internal line edits of the menu
    def _arrange(self):
        """The Garment Arrange node that places this pattern's panels on the avatar (before its Garment Sim), or None."""
        import garment_shape
        sim = self._sim()
        return garment_shape.arrange_of(sim) if sim is not None else gp.downstream(self.node, "garment_arrange") if self.node is not None else None

    def _sel_shapes(self, closed=None):
        """[(panel, shape)] of the internal lines and shapes with a selected point or segment (closed: only closed
        or open ones)."""
        out = []
        for panel in self.panels:
            for s in panel.get("internals") or ():
                if (any(p[3] in self.sel_pts for p in s["pts"]) or any(e in self.sel_edges for r, e in gp.iedges(s))) \
                        and (closed is None or bool(s.get("closed")) == closed) and not panel.get("locked"):
                    out.append((panel, s))
        return out

    def _sel_internal_pts(self):
        """[(panel, shape, index)] of the selected internal points."""
        return [o for o in (gp.owner(self.panels, pid) for pid in sorted(self.sel_pts)) if o is not None and o[1] is not None]

    def _need(self, what, how):
        self._say("Select %s" % what, "Z: Edit Pattern, select %s, then right mouse button > %s" % (what, how))

    def _cut(self, sew):
        """MD's Cut / Cut & Sew with the selected internal lines and shapes: the panel is cut into pieces (a closed
        shape: its inside cut out as a panel, a hole left); Cut & Sew sews the cut edges together (Garment Sew).  Each
        piece keeps its place on the avatar (Garment Arrange)."""
        todo = self._sel_shapes()
        if not todo:
            self._need("an internal line or shape", "Cut" if not sew else "Cut & Sew")
            return []
        arrange = self._arrange()
        made, rows, errors = [], [], []
        with hou.undos.group("Garment Pattern: " + ("cut & sew" if sew else "cut")):
            for panel, s in todo:
                if s not in (panel.get("internals") or ()):
                    continue
                name, before = panel["name"], gp.centre(gi.ring(panel))
                try:
                    new, r, self.nextid = gi.cut(self.panels, panel, s, self.nextid, self.cut_gap)
                except ValueError as e:
                    errors.append(str(e))
                    continue
                if arrange is not None:                    # the pieces from the source's row, then the source's row
                    for piece in new:
                        gi.arrange_piece(arrange, name, piece, before)
                    gi.arrange_moved(arrange, name, before, gp.centre(gi.ring(panel)))
                for piece in new:
                    piece.pop("_gap", None)
                made += new
                rows += r
            if made:
                self.sel_pts, self.sel_edges, self.sel_panels = set(), set(), set()
                self._commit()
                sewn = self._add_seams(rows) if sew else 0
        if not made:
            self._say("Not cut", "; ".join(errors) or "the internal line has to cross the outline of its panel twice")
            return []
        self._say("Cut" if not sew else "Cut & Sew", "%d pieces: %s%s" % (len(made) + 1, ", ".join(p["name"] for p in made),
                                                                          ", %d seams sewn" % sewn if sew else ""))
        return made

    def _cut_gap(self, ui=None):
        button, vals = (ui or hou.ui).readMultiInput("Cut / Cut & Sew move each piece cut off this far away across the cut",
                                                     ("Gap (mm)",), buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Cut Gap",
                                                     initial_contents=("%.1f" % (self.cut_gap * 1000),))
        v = gp.number(vals[0]) if button == 0 else None
        if v is not None and v >= 0:
            self.cut_gap = v / 1000
            self._say("Cut gap %.1f mm" % v)

    def _convert(self, hole):
        todo = self._sel_shapes(closed=True)
        if not todo:
            self._need("a closed internal shape", "Convert to Hole / Internal Shape")
            return 0
        n = sum(1 for panel, s in todo if gi.set_hole(s, hole))
        self._commit("convert to hole" if hole else "convert to internal shape")
        self._say("Hole" if hole else "Internal shape", "%d shapes are %s" % (n, "holes (cut out of the cloth)" if hole else "internal shapes again"))
        return n

    def _start_iclone(self, kind):
        """Clone as Pattern (With Sewing) of a selected closed internal shape, Clone as Internal Shape of a selected
        panel: it follows the pointer until a click places it (Shift: straight), Esc cancels."""
        if kind == "internal":
            names = self._selected_names() if self.sel_panels else self._chosen_panels()
            if not names:
                self._need("a panel", "Clone as Internal Shape")
                return
            src = next(p for p in self.panels if p["name"] == names[0])
            self.placing = {"shape": None, "src": src["name"], "kind": kind, "at": self.pointer or gp.centre(gi.ring(src)),
                            "from": gp.centre(gi.ring(src))}
        else:
            todo = self._sel_shapes(closed=True)
            if not todo:
                self._need("a closed internal shape", "Clone as Pattern")
                return
            panel, s = todo[0]
            c = gp.centre(gi.shape_samples(s))
            self.placing = {"shape": s["sid"], "kind": kind, "at": self.pointer or c, "from": c}
        self._say("Click to place", "%s: click where it goes (Esc cancels)" % dict((k, l) for k, l in ICLONES)["clone" + kind])
        self._redraw()

    def _iclone_preview(self):
        p = self.placing
        if p["shape"] is None:
            src = next((q for q in self.panels if q["name"] == p["src"]), None)
            line = gi.ring(src) if src else []
        else:
            panel, s = gp.ishape(self.panels, p["shape"])
            line = gi.shape_samples(s) + gi.shape_samples(s)[:1] if s else []
        dx, dy = p["at"][0] - p["from"][0], p["at"][1] - p["from"][1]
        return [[(q[0] + dx, q[1] + dy) for q in line]] if line else []

    def _m_iplace(self, reason, pos, shift):
        R = hou.uiEventReason
        self.placing["at"] = _straight(pos, self.placing["from"]) if shift else pos
        if reason == R.Located:
            self._redraw()
            return False
        if reason in (R.Start, R.Picked) and self._click(reason):
            self._place_iclone(self.placing["at"])
        return True

    def _place_iclone(self, at):
        p, self.placing = self.placing, None
        if p["kind"] == "internal":
            pi = self._ipanel_at(at)
            if pi is None:
                self._redraw()
                return None
            src = next(q for q in self.panels if q["name"] == p["src"])
            shape, self.nextid = gi.clone_as_internal(self.panels, src, self.panels[pi], at, self.nextid)
            self._commit("clone as internal shape")
            self._say("Cloned", "panel %s cloned as an internal shape of %s" % (src["name"], self.panels[pi]["name"]))
            return shape
        panel, s = gp.ishape(self.panels, p["shape"])
        if s is None:
            return None
        sew = p["kind"] == "patternsew"
        new, rows, self.nextid = gi.clone_as_pattern(self.panels, panel, s, at, self.nextid, sew=sew)
        arrange = self._arrange()
        new["_gap"] = (at[0] - p["from"][0], at[1] - p["from"][1])    # on the avatar it goes where the shape is
        with hou.undos.group("Garment Pattern: clone as pattern"):
            if arrange is not None:
                gi.arrange_piece(arrange, panel["name"], new, gp.centre(gi.ring(panel)))
            new.pop("_gap", None)
            self.sel_pts, self.sel_edges = set(), set()
            self._commit()
            sewn = self._add_seams(rows) if sew else 0
        self._say("Cloned: %s" % new["name"], "internal shape of %s cloned as panel %s%s" % (panel["name"], new["name"], ", %d seams" % sewn if sew else ""))
        return new

    def _trace(self, mode):
        todo = self._sel_shapes()
        if not todo:
            self._need("baselines or internal lines", "Trace")
            return None
        panel = todo[0][0]
        shapes = [s for pn, s in todo if pn is panel]
        try:
            made, self.nextid = gi.trace(self.panels, panel, shapes, mode, self.nextid)
        except ValueError as e:
            self._say("Not traced", str(e))
            return None
        if mode == "pattern":
            arrange = self._arrange()
            with hou.undos.group("Garment Pattern: trace"):
                if arrange is not None:
                    gi.arrange_piece(arrange, panel["name"], made, gp.centre(gi.ring(panel)))
                self._commit()
        else:
            self._commit("trace")
        self._say("Traced", dict((k, l) for k, l in TRACES)["trace" + mode])
        return made

    def _intersections(self, selected_only):
        eids = set(self.sel_edges)
        if not eids:
            self._need("segments", "Add Point > to Intersection")
            return []
        new, self.nextid = gi.add_points_at_intersections(self.panels, eids, self.nextid, selected_only)
        if new:
            self.sel_pts = set(new)
            self._commit("add point to intersection")
        self._say("%d points added" % len(new), "Add Point to Intersection%s: %d points" % (" (Selected)" if selected_only else "", len(new)))
        return new

    def _perp_dialog(self, ui=None):
        """MD's Add Perpendicular Internal Line from the selected point (angle from the X or Y axis, or Local: the
        segment leaving it, Opposite: the one arriving) or the right-clicked segment (at the place clicked)."""
        seg = next(iter(self.sel_edges)) if len(self.sel_edges) == 1 else None
        pid = next(iter(self.sel_pts)) if seg is None and len(self.sel_pts) == 1 else None
        if seg is None and pid is None:
            self._need("one point or one segment", "Add Perpendicular Internal Line")
            return None
        shown = ("local", "90", "100.0", "off", "off", "off")
        button, vals = (ui or hou.ui).readMultiInput(
            "Add Perpendicular Internal Line from the %s: the angle (degrees, counter-clockwise) from the X or Y axis of the 2D window "
            "or (local) from the segment there; Extend to Outline: as long as it reaches" % ("segment" if seg is not None else "point"),
            ("Angle From (x / y / local)", "Angle (deg)", "Length (mm)", "Extend to Outline", "Opposite Segment", "Reverse Direction"),
            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Add Perpendicular Internal Line", initial_contents=shown)
        if button != 0:
            return None
        axis = str(vals[0]).strip().lower()[:1]
        angle, size = gp.number(vals[1], 90.0), (gp.number(vals[2], 0.0) or 0.0) / 1000
        try:
            if seg is not None:
                dist = None
                if self.menu_at is not None and self.menu_at[1] == seg and self.menu_at[2] is not None:
                    o = gp.edge_owner(self.panels, seg)
                    host = o[1] if o[1] is not None else o[0]
                    dist = gi.arc_pos(gp.curve([host["pts"][i] for i in o[2]], 48), self.menu_at[2])
                shape, self.nextid = gi.perp_from_segment(self.panels, seg, angle, size, dist, gp.is_on(vals[3]), gp.is_on(vals[5]), self.nextid)
            else:
                shape, self.nextid = gi.perp_from_point(self.panels, pid, {"x": "x", "y": "y"}.get(axis, "local"), angle, size, gp.is_on(vals[3]),
                                                        gp.is_on(vals[4]), gp.is_on(vals[5]), self.nextid)
        except ValueError as e:
            self._say("Not added", str(e))
            return None
        self._commit("perpendicular internal line")
        self._say("Perpendicular line", "%.1f mm internal line added" % (gi.length(gi.shape_samples(shape)) * 1000))
        return shape

    def _offset_dialog(self, ui=None):
        """MD's Offset as Internal Line of the selected segments (outline or internal line)."""
        if not self.sel_edges:
            self._need("segments", "Offset as Internal Line")
            return []
        shown = ("1", "10.0", "previous", "off", "off", "off")
        button, vals = (ui or hou.ui).readMultiInput(
            "Offset as Internal Line: Number of lines; Distance (mm) between them, or several (comma separated) for each "
            "line's own; Offset From the previous line or the selected one; Extend to the outline or the internal lines",
            ("Number of Lines", "Distance (mm)", "Offset From (previous / selected)", "Reverse Direction", "Both Sides", "Extend To (off / outline / internal)"),
            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Offset as Internal Line", initial_contents=shown)
        if button != 0:
            return []
        count = int(gp.number(vals[0], 1) or 1)
        dists = [d / 1000 for d in (gp.number(t) for t in str(vals[1]).replace(";", " ").replace(",", " ").split()) if d]
        ext = str(vals[5]).strip().lower()
        try:
            made, self.nextid = gi.offset_lines(self.panels, sorted(self.sel_edges), count, dists or [0.01], self.nextid, gp.is_on(vals[3]),
                                                gp.is_on(vals[4]), ext if ext in ("outline", "internal") else None,
                                                "selected" if str(vals[2]).strip().lower().startswith("s") else "previous")
        except (ValueError, StopIteration) as e:
            self._say("Not offset", str(e) or "the segments have to be on one panel")
            return []
        self._commit("offset as internal line")
        self._say("%d lines" % len(made), "Offset as Internal Line: %d internal lines added" % len(made))
        return made

    def _offset_curved_dialog(self, ui=None):
        """MD's Offset as Internal Line along Curved: internal lines across the panel between the two selected lines
        (outline segments, Shift for several in a row, or internal lines)."""
        if len(self.sel_edges) < 2:
            self._need("the two lines to go between", "Offset as Internal Line along Curved")
            return []
        shown = ("3", "50.0", "50.0", "off", "off", "off", "off")
        button, vals = (ui or hou.ui).readMultiInput(
            "Offset as Internal Line along Curved: lines from the first selected line across to the second, Offset (mm) apart, the first "
            "Distance to Segment Edge (mm) from its start (Reverse Direction: from its end; Opposite Segment: measured along the "
            "other line).  They bend like the outline between the two lines, unless Straight Line or Perpendicular Direction",
            ("Number of Offsets", "Offset (mm)", "Distance to Segment Edge (mm)", "Reverse Direction", "Opposite Segment", "Straight Line",
             "Perpendicular Direction"),
            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Offset as Internal Line along Curved", initial_contents=shown)
        if button != 0:
            return []
        try:
            made, self.nextid = gi.offset_along(self.panels, sorted(self.sel_edges), int(gp.number(vals[0], 1) or 1), (gp.number(vals[1], 0.0) or 0.0) / 1000,
                                                (gp.number(vals[2], 0.0) or 0.0) / 1000, self.nextid, gp.is_on(vals[3]), gp.is_on(vals[4]),
                                                gp.is_on(vals[5]), gp.is_on(vals[6]))
        except ValueError as e:
            self._say("Not offset", str(e))
            return []
        self._commit("offset as internal line along curved")
        self._say("%d lines" % len(made), "Offset as Internal Line along Curved: %d internal lines added" % len(made))
        return made

    def _divide(self):
        """MD's Divide Internal Lines: each selected internal segment becomes a line of its own; else each selected
        internal point cuts its line (or shape) open there."""
        inner = {e for panel in self.panels for s in panel.get("internals") or () for r, e in gp.iedges(s)}
        done = 0
        for eid in sorted(self.sel_edges & inner):
            ok, self.nextid = gi.divide_line(self.panels, eid, self.nextid)
            done += ok
        if not done:
            for panel, s, i in self._sel_internal_pts():
                ok, self.nextid = gi.divide_point(self.panels, s["pts"][i][3], self.nextid)
                done += ok
        if not done:
            self._need("an internal segment or point", "Divide Internal Lines")
            return 0
        self.sel_pts, self.sel_edges = set(), set()
        self._commit("divide internal lines")
        self._say("Divided", "%d internal lines divided" % done)
        return done

    def _extend_trim(self, target):
        ends = [(pn, s, i) for pn, s, i in self._sel_internal_pts() if not s.get("closed") and i in (0, len(s["pts"]) - 1)]
        if not ends:
            self._need("an end point of an internal line", "Extend/Trim & Add Point")
            return []
        new, errors = [], []
        for pn, s, i in ends:
            try:
                pid, self.nextid = gi.extend_trim(self.panels, s["pts"][i][3], target, self.nextid)
                new.append(pid)
            except ValueError as e:
                errors.append(str(e))
        if new:
            self._commit("extend/trim")
        self._say("%d lines extended / trimmed" % len(new), "; ".join(errors) or "a point was added to the line met")
        return new

    def _replace_outline(self):
        lines = self._sel_shapes(closed=False)
        outline = [e for e in self.sel_edges if any(gp.run_of(p, e) is not None for p in self.panels)]
        if len(lines) != 1 or len(outline) != 1:
            self._need("one internal line and the outline segment it replaces", "Replace as Pattern Outline")
            return False
        panel, s = lines[0]
        try:
            self.nextid = gi.replace_outline(self.panels, panel, s, outline[0], self.nextid)
        except ValueError as e:
            self._say("Not replaced", str(e))
            return False
        self.sel_pts, self.sel_edges = set(), set()
        self._commit("replace as pattern outline")
        self._say("Outline replaced", "the internal line is the outline of %s now; the old outline is a reference line" % panel["name"])
        return True

    def _merge(self, how):
        ends = [s["pts"][i][3] for pn, s, i in self._sel_internal_pts() if not s.get("closed") and i in (0, len(s["pts"]) - 1)]
        if len(ends) != 2:
            self._need("two end points of internal lines", "Merge Points on Internal Lines")
            return False
        if self.menu_at is not None and len(self.menu_at) > 3 and self.menu_at[3] == ends[1]:
            ends.reverse()                                 # Merge to Point: to the right-clicked point
        try:
            gi.merge_points(self.panels, ends[0], ends[1], how)
        except ValueError as e:
            self._say("Not merged", str(e))
            return False
        self.sel_pts, self.sel_edges = {ends[0]}, set()
        self._commit("merge points")
        self._say("Merged", dict((k, l) for k, l, h in MERGES)[next(k for k, l, h in MERGES if h == how)])
        return True

    def _meas_dialog(self, ui=None):
        """MD's 2D Measurements (Property Editor) of the selected internal shapes and points: To Outline and To Center
        of a shape (the letters L R U D on), To Center of a point.  Show 2D Measurements is turned on."""
        todo = self._sel_shapes()
        if not todo:
            self._need("internal shapes, lines or points", "2D Measurements")
            return False
        s0 = todo[0][1]
        pids = [s["pts"][i][3] for pn, s, i in self._sel_internal_pts()]
        shown = ((s0.get("meas") or {}).get("outline", ""), (s0.get("meas") or {}).get("center", ""),
                 (s0.get("pmeas") or {}).get(pids[0], "") if pids else "")
        button, vals = (ui or hou.ui).readMultiInput(
            "2D Measurements: the letters L R U D of the directions to show (left, right, up, down) from the shape's sides "
            "(To Outline), its centre (To Center), and from the selected points (To Center)",
            ("To Outline (L R U D)", "To Center (L R U D)", "Points: To Center (L R U D)"), buttons=("OK", "Cancel"),
            default_choice=0, close_choice=1, title="2D Measurements", initial_contents=shown)
        if button != 0:
            return False

        def letters(t):
            return "".join(k for k in "LRUD" if k in str(t).upper())
        for pn, s in todo:
            s["meas"] = {k: v for k, v in (("outline", letters(vals[0])), ("center", letters(vals[1]))) if v}
            if not s["meas"]:
                s.pop("meas")
        for pn, s, i in self._sel_internal_pts():
            pm = s.setdefault("pmeas", {})
            pm[s["pts"][i][3]] = letters(vals[2])
            if not pm[s["pts"][i][3]]:
                pm.pop(s["pts"][i][3])
            if not pm:
                s.pop("pmeas")
        with hou.undos.group("Garment Pattern: 2D measurements"):
            self._commit()
        if not self._disp("showmeas"):
            self._set_display("showmeas", True)
        self._redraw()
        return True

    # ---- Segment Darts
    def _dart_dialog(self, opts, title, ui=None):
        shown = gi.dart_fields(opts)
        button, vals = (ui or hou.ui).readMultiInput(
            "Dart on the segment: Total Width, Dart Arm Width (the part before the place clicked), and its size by Dart "
            "Angle, Length (from the segment to the tip) or Leg Length (the one changed).  Flip Side: the tip outside.  Fold "
            "Direction: the side the dart is folded to.  Dart Blending: curve points beside the dart.  Apply Dart Cap: the "
            "cap as a reference line.  Keep Line Length: the far end (start: of the segment's end, end: of its start) moves out",
            ("Total Width (mm)", "Dart Arm Width (mm)", "Dart Angle (deg)", "Length (mm)", "Leg Length (mm)", "Flip Side",
             "Fold Direction (start / end)", "Dart Blending", "Apply Dart Cap", "Keep Line Length (off / start / end)"),
            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title=title, initial_contents=shown)
        if button != 0:
            return None
        try:
            return gi.dart_request(shown, vals, opts)
        except ValueError as e:
            self._say("No dart", str(e))
            return None

    def _add_dart(self, ui=None):
        """MD's Add Dart on the right-clicked outline segment, at the place clicked (else its middle)."""
        eid, at = None, None
        if self.menu_at is not None and self.menu_at[1] in self.sel_edges:
            eid, at = self.menu_at[1], self.menu_at[2]
        elif len(self.sel_edges) == 1:
            eid = next(iter(self.sel_edges))
        o = gp.edge_owner(self.panels, eid) if eid is not None else None
        if o is None or o[1] is not None:
            self._need("an outline segment", "Add Dart")
            return None
        panel = o[0]
        if at is None:
            at = gp.along(gp.curve([panel["pts"][i] for i in o[2]], 48), 0.5)
        opts = self._dart_dialog(self.dart_opts, "Add Dart", ui)
        if opts is None:
            return None
        try:
            dart, rows, self.nextid = gi.add_dart(panel, eid, at, opts, self.nextid)
        except ValueError as e:
            self._say("No dart", str(e))
            return None
        self.dart_opts = dict(opts)
        self.sel_pts, self.sel_edges = {dart["t"]}, set()
        with hou.undos.group("Garment Pattern: add dart"):
            self._commit()
            sewn = self._add_seams(rows)
        self._say("Dart", "dart added to %s: %.1f mm wide, %.1f mm long, its legs sewn (%d seam)" % (panel["name"], opts["total"] * 1000, opts["depth"] * 1000, sewn))
        return dart

    def _sel_dart(self):
        for pid in sorted(self.sel_pts):
            o = gp.owner(self.panels, pid)
            if o is not None and o[1] is None:
                d = gi.dart_of(o[0], pid)
                if d is not None:
                    return o[0], d
        return None, None

    def _edit_dart(self, ui=None):
        panel, dart = self._sel_dart()
        if dart is None:
            self._need("a point of a dart", "Edit Dart")
            return None
        opts = self._dart_dialog(dart["opts"], "Edit Dart", ui)
        if opts is None:
            return None
        try:
            dart, self.nextid = gi.edit_dart(panel, dart, opts, self.nextid)
        except ValueError as e:
            self._say("Not edited", str(e))
            return None
        with hou.undos.group("Garment Pattern: edit dart"):
            self._commit()
            self._add_seams([(dart["a"], dart["t"], 1, panel["name"], panel["name"])])
        self._say("Dart edited", "%.1f mm wide, %.1f mm long" % (opts["total"] * 1000, opts["depth"] * 1000))
        return dart

    def _dart_to_outline(self):
        panel, dart = self._sel_dart()
        if dart is None:
            self._need("a point of a dart", "Convert Dart to Outline")
            return False
        gi.dart_to_outline(panel, dart)
        self._commit("convert dart to outline")
        self._say("Dart to outline", "the dart's legs are outline segments now (their seam stays)")
        return True

    def _start_dart_tip(self, pos):
        """A press on a dart's tip (Z): its drag changes the dart's length; MD's green dashed arc of the length."""
        if len(self.sel_pts) != 1:
            return False
        pid = next(iter(self.sel_pts))
        o = gp.owner(self.panels, pid)
        dart = gi.dart_of(o[0], pid) if o is not None and o[1] is None else None
        if dart is None or dart["t"] != pid:
            return False
        foot, r = dart["q"], dart["opts"]["depth"]
        T = self._point(pid)
        a0 = math.atan2(T[1] - foot[1], T[0] - foot[0])
        arc = [(foot[0] + r * math.cos(a0 + t / 24.0), foot[1] + r * math.sin(a0 + t / 24.0)) for t in range(-24, 25)]
        self.scene_viewer.beginStateUndo("Garment Pattern: dart tip")
        self.drag = {"kind": "darttip", "panel": o[0], "dart": dart, "arc": arc, "radius": r, "undo": True}
        return True

    # ---- Lock
    # ---- MD's advanced pattern edits (garment_edit.py)
    def _lasso_lines(self):
        if not self.lasso:
            return []
        pts = list(self.lasso) + ([self.pointer] if self.pointer else [])
        return [pts + [pts[0]]] if len(pts) > 1 else []

    def lasso_start(self, at=None):
        """Polygon Lasso Selection (MD: a double click on empty space with Transform / Edit Pattern, its first
        corner there; or the menu): click its corners, the first again (or Enter) to select what lies inside."""
        if self.tool not in ("move", "edit"):
            self._tool("edit")
        self.lasso = [tuple(at[:2])] if at is not None else []
        self._say("Polygon Lasso", "click the corners of the lasso; click the first one again (or Enter) to select what is inside, Esc cancels")
        self._redraw()

    def lasso_finish(self, shift=False):
        """Transform Pattern: the panels wholly inside; Edit Pattern: the points inside and the segments with all
        their points inside.  -> what was selected."""
        poly, self.lasso = self.lasso or [], None
        if len(poly) < 3:
            self._redraw()
            return None
        names, pids, eids = ge.lasso_select(self.panels, poly)
        if self.tool == "move":
            got = {i for i, p in enumerate(self.panels) if p["name"] in names and self._free(i)}
            self.sel_panels = (self.sel_panels | got) if shift else got
            self.sel_pts = {p[3] for i in self.sel_panels for p in self.panels[i]["pts"]}
            self.pivot = None
            self._say("%d panels selected" % len(self.sel_panels), "Polygon Lasso: %d panels" % len(self.sel_panels))
            out = sorted(self.panels[i]["name"] for i in self.sel_panels)
        else:
            free = {p[3] for pi in range(len(self.panels)) for i, p in enumerate(self._pts(pi)) if self._free(pi, i=i)}
            self.sel_pts = (self.sel_pts | (pids & free)) if shift else (pids & free)
            self.sel_edges = (self.sel_edges | eids) if shift else set(eids)
            self._say("%d points selected" % len(self.sel_pts), "Polygon Lasso: %d points, %d segments" % (len(self.sel_pts), len(self.sel_edges)))
            out = (set(self.sel_pts), set(self.sel_edges))
        self._redraw()
        return out

    def invert_selection(self):
        """Invert Selection: Transform Pattern the panels, Edit Pattern the points and segments, that were not
        selected (locked ones stay out)."""
        if self.tool == "move":
            self.sel_panels = {i for i in range(len(self.panels)) if self._free(i)} - self.sel_panels
            self.sel_pts = {p[3] for i in self.sel_panels for p in self.panels[i]["pts"]}
            self.pivot = None
            self._say("%d panels selected" % len(self.sel_panels), "Invert Selection")
        else:
            free = {p[3] for pi in range(len(self.panels)) for i, p in enumerate(self._pts(pi)) if self._free(pi, i=i)}
            edges = {eid for pi in range(len(self.panels)) for k, run, eid, line in self._alines(pi) if self._free(pi, k=k)}
            self.sel_pts, self.sel_edges = free - self.sel_pts, edges - self.sel_edges
            self._say("%d points selected" % len(self.sel_pts), "Invert Selection: %d points, %d segments" % (len(self.sel_pts), len(self.sel_edges)))
        self._redraw()

    def _edited_names(self):
        """The panels an edit of the menu is about: the selected panels (A), else those of the selected points."""
        names = self._selected_names() if self.sel_panels else []
        if not names:
            names = sorted({gp.owner(self.panels, pid)[0]["name"] for pid in self.sel_pts if gp.owner(self.panels, pid)} |
                           {gp.edge_owner(self.panels, e)[0]["name"] for e in self.sel_edges if gp.edge_owner(self.panels, e)})
        return names

    def _sel_corner(self):
        """The selected outline corner (Smooth Curve), or None."""
        for pid in sorted(self.sel_pts):
            o = gp.owner(self.panels, pid)
            if o and o[1] is None and o[0]["pts"][o[2]][2] == gp.CORNER and len(self.sel_pts) <= 2:
                return pid
        return None

    def _try(self, label, fn, *args):
        """Run an edit of garment_edit on a copy of the panels: kept and stored (one undo step) when it works, else
        the reason is said.  -> its result or None."""
        keep = copy.deepcopy(self.panels)
        try:
            out = fn(*args)
        except ValueError as e:
            self.panels = keep
            self._lines()
            self._say("Not done", "%s: %s" % (label, e))
            self._redraw()
            return None
        self._commit(label)
        return out

    def _rot_sel(self):
        """What Rotate / Flip / Align / Parallel To turn: (None, point ids of the internal shapes and lines) when only
        internal shapes or lines are selected, else (the selected panels' names, None)."""
        if not self.sel_panels and self.sel_pts:
            owners = [gp.owner(self.panels, pid) for pid in self.sel_pts]
            if all(o is not None and o[1] is not None for o in owners):
                return None, {q[3] for o in owners for q in o[1]["pts"]}
        return self._edited_names(), None

    def _menu_edge(self):
        """The segment right-clicked (Edit Pattern), else the first selected one."""
        at = self.menu_at
        if at is not None and at[1] is not None and at[1] in self.sel_edges:
            return at[1]
        return sorted(self.sel_edges)[0] if self.sel_edges else None

    def _advanced(self, item, ui=None):
        names = self._edited_names()
        edge = self._menu_edge()
        if item == "lasso":
            return self.lasso_start()
        if item == "invert":
            return self.invert_selection()
        if item == "smoothcurve":
            return self._tool("csmooth")
        if item == "roundcorner":
            if edge is not None:                           # a rounded segment selected: made again
                try:
                    ge.rounded_corner(self.panels, edge)
                    return self.round_dialog(None, ui, edge)
                except ValueError:
                    pass
            pid = self._sel_corner()
            if pid is not None:
                return self.round_dialog(pid, ui)
            return self._need("a corner or a rounded segment of an outline", "Smooth Curve")
        if item == "offsetoutline":
            return self.offset_outline_dialog(names, ui) if names else self._need("a pattern", "Offset Pattern Outline")
        if item in ("mergepatterns", "mergesym"):
            return self.merge(sorted(self.sel_edges), symmetric=item == "mergesym")
        if item in ("unfold", "unfoldsym"):
            return self.unfold(edge, item == "unfoldsym") if edge is not None else self._need("a straight outline segment", "Unfold")
        names, pids = self._rot_sel()
        if item in ("fliph", "flipv"):
            if pids:
                return self.flip_shapes(item[-1])
            return self.flip(names, item[-1]) if names else self._need("a pattern", "Flip")
        if item == "rotate":
            return self.rotate_dialog(names, ui, pids) if names or pids else self._need("a pattern", "Rotate")
        if item in TURNS:
            return self.rotate(names, TURNS[item], pids=pids) if names or pids else self._need("a pattern", "Rotate")
        if item in ("alignx", "aligny"):                   # MD: the menu item, then a click on the line to align
            self.picking = {"what": item, "names": names, "pids": pids}
            self._say("Click a line", "Align to %s Axis: click the line that is to lie along the axis (Esc cancels)" % item[-1].upper())
            return None
        if item == "parallel":                             # MD: the reference line (red), then the line of what turns
            self.picking = {"what": item, "names": names, "pids": pids}
            self._say("Click the reference", "Parallel To: click the reference line, then a line of what is to turn (Esc cancels)")
            return None
        if item in ("matchstart", "matchcenter", "matchend", "matchlength"):
            if len(self.sel_edges) == 2 and edge is not None:   # MD: two selected segments, the right-clicked one stays
                other = next(e for e in self.sel_edges if e != edge)
                if item == "matchlength":
                    return self.match_dialog(edge, other, ui)
                return self.match(item, other, edge)
            if item == "matchlength":
                return self._need("two segments (one of each pattern)", "Match Up > Match Measurement")
            if edge is None:
                return self._need("a segment", dict(MATCHUPS)[item])
            self.picking = {"what": item, "src": edge}
            self._say("Click the target", "%s: click the target segment (Esc cancels)" % dict(MATCHUPS)[item].rstrip("."))
            return None
        if item == "matchpoint":
            at = self.menu_at
            target = at[3] if at is not None and len(at) > 3 and at[3] in self.sel_pts else None
            if len(self.sel_pts) == 2 and target is not None:   # MD: two selected points, the right-clicked one stays
                return self.match(item, next(p for p in self.sel_pts if p != target), target)
            pid = sorted(self.sel_pts)[0] if len(self.sel_pts) == 1 else None
            if pid is None:
                return self._need("two points (one of each pattern)", "Match Up")
            self.picking = {"what": item, "src": pid}
            self._say("Click the target", "Point to Point: click the point to move it onto (Esc cancels)")
            return None

    def _pick_target(self, pos):
        """The click that names the line of Align / Parallel To or the target of Match Up."""
        p = self.picking
        r = self._radius()
        if p["what"] == "matchpoint":
            self.picking = None
            hp = self._hit_point(pos, r)
            if hp is None:
                self._say("No point there", "Point to Point: click a point")
                return None
            return self.match(p["what"], p["src"], self._pts(hp[0])[hp[1]][3])
        he = self._hit_edge(pos, r)
        if he is None:
            self._say("No line there", "click a line (Esc cancels)")
            return None
        target = self._alines(he[0])[he[1]][2]
        if p["what"] == "parallel" and "ref" not in p:
            p["ref"], p["line"] = target, [q[:2] for q in self._alines(he[0])[he[1]][3]]
            self._say("Reference chosen", "Parallel To: now click a line of what is to turn")
            self._redraw()
            return None
        self.picking = None
        self._redraw()
        if p["what"] == "parallel":
            return self.parallel(p["ref"], target, p.get("names"), p.get("pids"))
        if p["what"] in ("alignx", "aligny"):
            return self.align(target, p["what"][-1], p.get("names"), p.get("pids"))
        return self.match(p["what"], p["src"], target)

    def match(self, what, src, target, fixed="start", length=None):
        """Match Up of segment (or point) `src` to `target`.  -> the move or (old, new length)."""
        if what == "matchpoint":
            out = self._try("match up", ge.match_point, self.panels, src, target)
        elif what == "matchlength":
            out = self._try("match measurement", ge.match_length, self.panels, src, target, fixed, length)
        else:
            out = self._try("match up", ge.match_up, self.panels, src, target, what[len("match"):])
        if out is not None:
            self._say("Matched", "%s: %s" % (what, ", ".join("%.1f" % (v * 1000) for v in out)))
        return out

    def match_dialog(self, ref, other, ui=None):
        """Match Measurement (MD 2024.0): Match to (which of the two segments is the reference), Direction (the way
        the other one is changed: its end moves, its start moves, or both), Measurement (the length it gets, mm)."""
        lens = {e: gp.edge_length({"pts": ge.edge_points(self.panels, e)[0]}, ge.edge_points(self.panels, e)[1]) for e in (ref, other)}
        button, typed = (ui or hou.ui).readMultiInput(
            "Match Measurement: segment 1 (right-clicked) %.1f mm, segment 2 %.1f mm" % (lens[ref] * 1000, lens[other] * 1000),
            ("Match to (1 / 2)", "Direction (end / start / both)", "Measurement (mm)"), buttons=("OK", "Cancel"), default_choice=0,
            close_choice=1, title="Match Measurement", initial_contents=("1", "end", "%.1f" % (lens[ref] * 1000)))
        if button != 0:
            return None
        if typed[0].strip() == "2":
            ref, other = other, ref
        way = typed[1].strip().lower()
        fixed = "end" if way.startswith("s") else "middle" if way.startswith("b") or way.startswith("m") else "start"
        L = gp.number(typed[2])
        default = typed[2].strip() == "%.1f" % (lens[self.menu_at[1] if self.menu_at and self.menu_at[1] in lens else ref] * 1000)
        return self.match("matchlength", other, ref, fixed, None if L is None or default else L / 1000.0)

    def align(self, eid, axis, names=None, pids=None):
        ang = self._try("align to %s axis" % axis.upper(), ge.align, self.panels, eid, axis, names, pids)
        if ang is not None:
            self._say("Aligned", "turned %.2f degrees: the line lies along the %s axis" % (math.degrees(ang), axis.upper()))
        return ang

    def parallel(self, ref, eid, names=None, pids=None):
        ang = self._try("parallel to", ge.parallel, self.panels, ref, eid, names, pids)
        if ang is not None:
            self._say("Parallel", "turned %.2f degrees: parallel to the reference line" % math.degrees(ang))
        return ang

    def rotate(self, names, degrees, pivot=None, pids=None):
        if pids:
            c = self._try("rotate", ge.rotate_points, self.panels, pids, math.radians(degrees), pivot)
            what = "the internal shapes"
        else:
            c = self._try("rotate", ge.rotate, self.panels, names, math.radians(degrees), pivot)
            what = ", ".join(names or ())
        if c is not None:
            self._say("Rotated %g\u00b0" % degrees, "%s turned %g degrees %s" % (what, abs(degrees), "counter-clockwise" if degrees > 0 else "clockwise"))
        return c

    def rotate_dialog(self, names, ui=None, pids=None):
        """MD: right mouse button while rotating > the angle (degrees, counter-clockwise)."""
        button, typed = (ui or hou.ui).readMultiInput("Rotate %s by (degrees, + counter-clockwise)" % (", ".join(names) if names else "the internal shapes"),
                                                      ("Angle",), buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Rotate",
                                                      initial_contents=("0",))
        a = gp.number(typed[0]) if button == 0 else None
        return self.rotate(names, a, pids=pids) if a else None

    def flip_shapes(self, axis):
        """Flip of the selected internal shapes and lines (about their box's centre)."""
        sids = [sh["sid"] for panel, sh in self._sel_shapes()]
        c = self._try("flip internal shapes", ge.flip_shapes, self.panels, sids, axis)
        if c is not None:
            self._say("Flipped", "%d internal shapes flipped %s" % (len(sids), "horizontally" if axis == "h" else "vertically"))
        return c

    def flip(self, names, axis):
        line = None
        base = [s for pi, s in self._sel_shapes() if s.get("baseline") and len(s["pts"]) >= 2]
        if base:                                           # about a selected baseline
            line = ((base[0]["pts"][0][0], base[0]["pts"][0][1]), (base[0]["pts"][-1][0], base[0]["pts"][-1][1]))
            names = [n for n in names if n != gp.ishape(self.panels, base[0]["sid"])[0]["name"]] or names
        try:
            emap = ge.flip_node(self.node, names, axis, line)
        except ValueError as e:
            self._say("Not flipped", str(e))
            return None
        self._load()
        self._redraw()
        self._say("Flipped", "%s flipped %s%s" % (", ".join(names), "horizontally" if axis == "h" else "vertically", " about the baseline" if line else ""))
        return emap

    def merge(self, eids, symmetric=False):
        """Merge (two selected outline segments of two patterns) or Merge Symmetric Patterns (one segment of a pattern
        with a symmetric partner).  -> the merged panel's name."""
        sew = gp.downstream(self.node)
        try:
            if symmetric or len(eids) == 1:
                if len(eids) != 1:
                    raise ValueError("select the one segment the symmetric patterns are joined along")
                A, run = ge.outline_edge(self.panels, eids[0])
                link = (A or {}).get("link")
                mate = link["pairs"].get(A["pts"][run[-1]][3]) if link and link["kind"] in (gp.SYM, gp.SYM_SEW) else None
                if mate is None:
                    raise ValueError("Merge Symmetric: the segment has to be on a pattern with a symmetric partner")
                eids = [eids[0], mate]
            if len(eids) != 2:
                raise ValueError("select two outline segments (one of each pattern)")
            name = ge.merge_node(self.node, sew, eids[0], eids[1])
        except ValueError as e:
            self._say("Not merged", str(e))
            return None
        self.sel_pts, self.sel_edges, self.sel_panels = set(), set(), set()
        self._load()
        self._redraw()
        self._say("Merged", "one pattern now: %s (the joint is a baseline)" % name)
        return name

    def unfold(self, eid, symmetric):
        if ge.outline_edge(self.panels, eid)[0] is None:   # a straight segment of a closed internal shape
            def run():
                self.nextid = ge.unfold_shape(self.panels, eid, self.nextid)
                return True
            if self._try("unfold internal shape", run):
                self._say("Unfolded", "the internal shape and its mirror image are one shape")
                return gp.edge_owner(self.panels, eid) and gp.edge_owner(self.panels, eid)[0]["name"]
            return None
        try:
            name, pairs = ge.unfold_node(self.node, eid, symmetric)
        except ValueError as e:
            self._say("Not unfolded", str(e))
            return None
        self.sel_pts, self.sel_edges = set(), set()
        self._load()
        self._redraw()
        self._say("Unfolded", "%s unfolded%s" % (name, ": its halves are edited and sewn as mirror images (Remove Linked Editing releases them)" if symmetric else ""))
        return name

    def offset_outline_dialog(self, names, ui=None):
        """Offset Pattern Outline (MD): Direction (Extend / Retract), Distance (mm), Number of Offsets (the Total
        Distance is said), Create Internal Line, Side Segment Type and Corner.  Retract takes the Distance alone.  In
        Edit Pattern with outline segments selected only those segments move."""
        o = self.offset_opts
        eids = self._outline_sel() if self.tool == "edit" else None
        shown = ("extend" if o["extend"] else "retract", "%.1f" % o["distance"], "%d" % o["count"], "on" if o["line"] else "off", o["side"], o["corner"])
        button, typed = (ui or hou.ui).readMultiInput(
            "Offset %s of %s" % ("the selected segments" if eids else "the outline", ", ".join(names)),
            ("Direction (extend / retract)", "Distance (mm)", "Number of Offsets", "Create Internal Line (on / off)",
             "Side Segment Type (perpendicular / extend / mirror)", "Corner (default / right / unfilled)"),
            buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title="Offset Pattern Outline", initial_contents=shown)
        if button != 0:
            return None
        dist, count = gp.number(typed[1]), gp.number(typed[2])
        if dist is None or count is None:
            return None
        side = next((v for v in SIDES if v.startswith(typed[4].strip().lower()[:3])), o["side"]) if typed[4].strip() else o["side"]
        corner = next((v for v in CORNERS if v.startswith(typed[5].strip().lower()[:3])), o["corner"]) if typed[5].strip() else o["corner"]
        o.update(distance=dist, count=max(1, int(count)), extend=not typed[0].strip().lower().startswith("r"), line=gp.is_on(typed[3]),
                 side=side, corner=corner)
        return self.offset_outline(names, eids=eids, **o)

    def _outline_sel(self):
        """The selected outline segments (edge ids), or None."""
        eids = [e for e in sorted(self.sel_edges) if ge.outline_edge(self.panels, e)[0] is not None]
        return eids or None

    def offset_outline(self, names, distance, count=1, extend=True, line=False, corner="default", side="extend", eids=None):
        if not extend:                                     # MD: Retract has the Distance only
            count, line, corner, side = 1, False, "default", "extend"
        def run():
            for n in names:
                mine = [e for e in eids if ge.outline_edge(self.panels, e)[0]["name"] == n] if eids else None
                if eids and not mine:
                    continue
                self.nextid = ge.offset_outline(self.panels, n, distance / 1000.0, count, extend, corner, line, self.nextid, eids=mine, side=side)
            return names
        out = self._try("offset pattern outline", run)
        if out:
            self._say("Offset", "%s: %s %s %.1f mm x %d = %.1f mm in all (%s corners, %s sides)%s" % (
                ", ".join(names), "the selected segments" if eids else "the outline", "out" if extend else "in", distance, count, distance * count,
                corner, side, ", the old outline kept as an internal line" if line else ""))
        return out

    def round_dialog(self, pid, ui=None, eid=None):
        """Smooth Curve > Round Corner by Length: Length (mm along each segment) and Curvature (%); of a corner
        (`pid`) or of a rounded segment made again (`eid`)."""
        button, typed = (ui or hou.ui).readMultiInput("Round Corner by Length", ("Length (mm)", "Curvature (%)"), buttons=("OK", "Cancel"),
                                                      default_choice=0, close_choice=1, title="Smooth Curve",
                                                      initial_contents=("%.1f" % (self.smooth_len * 1000), "%.0f" % (self.smooth_curv * 100)))
        L, c = (gp.number(typed[0]), gp.number(typed[1])) if button == 0 else (None, None)
        if not L or c is None:
            return None
        if eid is not None:
            return self.reround(eid, L / 1000.0, c / 100.0)
        return self.round_corner(pid, L / 1000.0, c / 100.0)

    def round_corner(self, pid, length, curvature):
        self.smooth_len, self.smooth_curv = length, min(1.0, max(0.0, curvature))
        def run():
            eid, self.nextid = ge.round_corner(self.panels, pid, length, self.smooth_curv, self.nextid)
            return eid
        eid = self._try("smooth curve", run)
        if eid is not None:
            self.sel_pts, self.sel_edges = set(), {eid}
            self._say("Rounded", "the corner is a curve %.1f mm along each segment, curvature %.0f %%" % (length * 1000, self.smooth_curv * 100))
            self._redraw()
        return eid

    def reround(self, eid, length, curvature):
        """Smooth Curve on a rounded segment: made again with this length and curvature (its ends keep their ids)."""
        self.smooth_len, self.smooth_curv = length, min(1.0, max(0.0, curvature))
        V = self._try("smooth curve", ge.reround, self.panels, eid, length, self.smooth_curv)
        if V is not None:
            self.sel_pts, self.sel_edges = set(), {eid}
            self._say("Rounded again", "the curve now reaches %.1f mm from the corner, curvature %.0f %%" % (length * 1000, self.smooth_curv * 100))
            self._redraw()
        return V

    def _m_smooth(self, reason, pos, shift, ctrl, screen):
        """Smooth Curve tool (MD): press on a corner of an outline and drag (the pointer's distance from the corner:
        the length along each segment; D switches the drag to the curvature), or on a rounded segment and drag (it is
        made again, measured from the corner it rounds).  A click opens Round Corner by Length."""
        R = hou.uiEventReason
        r = self._radius()
        d = self.drag
        if reason == R.Located:
            hp = self._hit_point(pos, r, gp.CORNER)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            return False
        if reason in (R.Start, R.Picked) and d is None:
            if not self._click(reason):
                return True
            hp = self._hit_point(pos, r, gp.CORNER)
            hp = hp if hp and hp[1] < len(self.panels[hp[0]]["pts"]) else None
            he = None if hp else self._hit_edge(pos, r)
            eid = self._alines(he[0])[he[1]][2] if he is not None else None
            V = None
            if eid is not None:
                try:
                    V = ge.rounded_corner(self.panels, eid)
                except ValueError as e:
                    self._say("Not a rounded segment", str(e))
                    return True
            if hp is None and V is None:
                self._say("Nothing there", "press on a corner of an outline, or on a rounded segment")
                return True
            if reason == R.Picked:                         # a click: the window
                if hp is not None:
                    self.round_dialog(self._pts(hp[0])[hp[1]][3])
                else:
                    self.round_dialog(None, None, eid)
                return True
            if hp is not None:
                self.drag = {"kind": "round", "pid": self._pts(hp[0])[hp[1]][3], "len": self.smooth_len, "curv": self.smooth_curv}
            else:
                self.drag = {"kind": "reround", "eid": eid, "V": V, "len": self.smooth_len, "curv": self.smooth_curv}
            return True
        if d is None or d.get("kind") not in ("round", "reround"):
            return False
        if reason == R.Active:
            trial = copy.deepcopy(self.panels)
            try:
                if d["kind"] == "round":
                    dist = ge.corner_length(self.panels, d["pid"], pos)
                else:
                    dist = math.hypot(pos[0] - d["V"][0], pos[1] - d["V"][1])
                if self.smooth_d:
                    d["curv"] = min(1.0, max(0.0, dist / max(d["len"], 1e-6)))
                else:
                    d["len"] = dist
                if d["kind"] == "round":
                    ge.round_corner(trial, d["pid"], d["len"], d["curv"], self.nextid)
                else:
                    ge.reround(trial, d["eid"], d["len"], d["curv"])
                self.text = ("%.1f mm, %.0f %%" % (d["len"] * 1000, d["curv"] * 100), pos)
                d["trial"] = [line for p in trial for k, run, eid, line in gp.outline(p)]
            except ValueError as e:
                d["trial"] = []
                self._say("Not here", str(e))
            self._redraw()
            return True
        if reason == R.Changed:
            self.drag = None
            if d["kind"] == "round":
                self.round_corner(d["pid"], d["len"], d["curv"])
            else:
                self.reround(d["eid"], d["len"], d["curv"])
            self._redraw()
            return True
        return False

    # ---- Create Smooth Curve (MD 2025.0)
    def _sc_push(self):
        """Keep the state before an action of the session (Del goes back to it)."""
        sc = self.sc
        sc["undo"].append((copy.deepcopy(self.panels), self.nextid, {k: sc.get(k) for k in ("stage", "a", "b", "fwd", "last")}))

    def _sc_line(self):
        """(the reference line, the chosen side's polyline) of the session, as far as they are known."""
        sc = self.sc
        if sc is None or sc.get("b") is None:
            return None, None
        pa, pb = self._point(sc["a"]), self._point(sc["b"])
        if pa is None or pb is None:
            return None, None
        side = ge.side_line(self.panels, sc["a"], sc["b"], sc["fwd"]) if sc.get("fwd") is not None else None
        return [(pa[0], pa[1]), (pb[0], pb[1])], side

    def _sc_geos(self):
        base, side = self._sc_line() if self.tool == "csmooth" else (None, None)
        extra = []
        if self.tool == "csmooth" and self.sc is not None and self.sc.get("b") is None and self.sc.get("a") is not None and self.pointer:
            pa = self._point(self.sc["a"])
            extra = [[(pa[0], pa[1]), self.pointer[:2]]] if pa is not None else []
        return {"scbase": _geo(([base] if base else []) + extra), "scside": _geo([side] if side else [])}

    def _sc_container(self, hp, he):
        """The points list a point hit (hp) or a line hit (he) lies on."""
        if hp is not None:
            return ge.holder(self.panels, self._pts(hp[0])[hp[1]][3])[0]
        o = gp.edge_owner([self.panels[he[0]]], self._alines(he[0])[he[1]][2])
        return o[1]["pts"] if o[1] is not None else o[0]["pts"]

    def _sc_ids(self):
        """(ids of the side's points in order, its edge ids) of the session's chosen side."""
        sc = self.sc
        pts, idx, closed = ge.span(self.panels, sc["a"], sc["b"], sc["fwd"])
        ids = [pts[k][3] for k in idx]
        edges = {pts[k][3] for k in idx[:-1] if pts[k][2] == gp.CORNER}
        return ids, edges

    def _m_csmooth(self, reason, pos, shift, ctrl, screen):
        """Create Smooth Curve (MD 2025.0): click the start (a point, or a segment: a point is added there), the end
        on the same outline or line (a reference line appears), the side to change (an open line has one); then drag
        the reference line (the side becomes one smooth curve over it), or a point or segment of the side (the points
        between follow in proportion, D held: the pressed point alone), or Ctrl+click the side (a curve point)."""
        R = hou.uiEventReason
        r = self._radius()
        d, sc = self.drag, self.sc
        if d is not None and d.get("kind") == "sc":
            if reason == R.Active:
                self._sc_apply(d, pos)
            elif reason == R.Changed:
                self.drag = None
                self._sc_finish_drag(d)
            return True
        if reason == R.Located:
            hp = self._hit_point(pos, r)
            he = None if hp else self._hit_edge(pos, r)
            self._hover(("pt",) + hp if hp else ("edge",) + he[:2] if he else None)
            if sc is not None:
                self._redraw()
            return False
        if reason not in (R.Start, R.Picked) or not self._click(reason):
            return True
        hp = self._hit_point(pos, r)
        he = None if hp else self._hit_edge(pos, r)
        stage = sc["stage"] if sc is not None else "start"
        if stage in ("start", "end"):
            if hp is None and he is None:
                self._say("Nothing there", "click a point or a segment for the %s of the curve" % stage)
                return True
            if stage == "end" and self._sc_container(hp, he) is not ge.holder(self.panels, sc["a"])[0]:
                self._say("Not the same line", "the end has to be on the same outline or line as the start")
                return True
            if sc is None:
                sc = self.sc = {"stage": "start", "a": None, "b": None, "fwd": None, "last": None, "undo": [],
                                "begin": (copy.deepcopy(self.panels), self.nextid)}
            self._sc_push()
            if hp is not None:
                pid = self._pts(hp[0])[hp[1]][3]
            else:
                pid = self._insert(he, gp.CORNER)
                self._commit("create smooth curve: point")
            if stage == "start":
                sc["a"], sc["stage"] = pid, "end"
                self._say("Start", "Create Smooth Curve: click the end point or segment")
            elif pid == sc["a"]:
                sc["undo"].pop()
                self._say("Same point", "click another point for the end")
            else:
                sc["b"] = pid
                pts, i, closed = ge.holder(self.panels, sc["a"])
                if closed:
                    sc["stage"] = "side"
                    self._say("End", "Create Smooth Curve: click the side to change")
                else:
                    sc["fwd"], sc["stage"] = i < ge.holder(self.panels, pid)[1], "edit"
                    self._say("End", "Create Smooth Curve: drag the reference line, or a point of the line")
            self._redraw()
            return True
        if stage == "side":
            dist = []
            for fwd in (True, False):
                line = ge.side_line(self.panels, sc["a"], sc["b"], fwd)
                dist.append(min(_near(pos, line[j], line[j + 1])[0] for j in range(len(line) - 1)))
            self._sc_push()
            sc["fwd"], sc["stage"] = dist[0] <= dist[1], "edit"
            self._say("Side", "Create Smooth Curve: drag the reference line to make the side one curve, or a point or segment of the side; Enter: done")
            self._redraw()
            return True
        # stage "edit"
        ids, edges = self._sc_ids()
        eid = self._alines(he[0])[he[1]][2] if he is not None else None
        if ctrl:
            if eid is None or eid not in edges:
                self._say("Not on the side", "Ctrl+click on the side being changed adds a curve point")
                return True
            self._sc_push()
            pid = self._insert(he, gp.CURVE)
            self._commit("create smooth curve: curve point")
            self._say("Curve point added", "Create Smooth Curve: a curve point on the side")
            return True
        if reason == R.Picked:
            return True
        base, side = self._sc_line()
        pid = self._pts(hp[0])[hp[1]][3] if hp is not None else None
        inner = ids[1:-1]
        if pid is not None and pid in inner:
            mode, at, only = "range", (self._point(pid)[0], self._point(pid)[1]), {pid}
        elif eid is not None and eid in edges and inner:
            run = self._alines(he[0])[he[1]][1]
            mode, at, only = "range", he[4], {self._pts(he[0])[i][3] for i in run} & set(inner)
        elif _near(pos, base[0], base[1])[0] <= r or (eid is not None and eid in edges):
            mode, at, only = "replace", pos, None
        else:
            self._say("Nothing to drag there", "drag the reference line, or a point or segment of the side")
            return True
        self._sc_push()
        self.drag = {"kind": "sc", "mode": mode, "start": pos, "at": at, "only": only, "before": (copy.deepcopy(self.panels), self.nextid)}
        return True

    def _sc_apply(self, d, pos, delta=None):
        """Apply a drag of the session (from the state before it) with the pointer at pos (or by `delta`)."""
        sc = self.sc
        self.panels, self.nextid = copy.deepcopy(d["before"][0]), d["before"][1]
        if delta is None:
            delta = (pos[0] - d["start"][0], pos[1] - d["start"][1])
        d["delta"] = delta
        try:
            if d["mode"] == "replace":
                base, _ = self._sc_line()
                pts, idx, closed = ge.span(self.panels, sc["a"], sc["b"], sc["fwd"])
                a, b = pts[idx[0]], pts[idx[-1]]
                at = (d["at"][0] + delta[0], d["at"][1] + delta[1])
                L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
                d["depth"] = ((b[0] - a[0]) * (at[1] - a[1]) - (b[1] - a[1]) * (at[0] - a[0])) / L
                d["gone"] = [pts[k][3] for k in idx[:-1] if pts[k][2] == gp.CORNER or k == idx[0]]   # the side's edges: their seams go
                ge.smooth_replace(self.panels, sc["a"], sc["b"], sc["fwd"], d["depth"])
                self.text = ("%.1f mm" % (d["depth"] * 1000), pos) if pos is not None else None
            else:
                ge.range_move(self.panels, sc["a"], sc["b"], sc["fwd"], d["at"], delta, d["only"] if self.sc_only else None)
                d["only_used"] = self.sc_only
                self.text = ("%.1f mm" % (math.hypot(*delta) * 1000), pos) if pos is not None else None
        except ValueError as e:
            self.panels, self.nextid = copy.deepcopy(d["before"][0]), d["before"][1]
            d["error"] = str(e)
            self._say("Not here", str(e))
        self._lines()
        self._redraw()

    def _sc_finish_drag(self, d):
        sc = self.sc
        self.text = None
        if d.get("error") or math.hypot(*d.get("delta", (0.0, 0.0))) < 1e-9:
            self.panels, self.nextid = copy.deepcopy(d["before"][0]), d["before"][1]
            sc["undo"].pop()
            self._lines()
            self._redraw()
            return
        gone = (d.get("gone") or []) if d["mode"] == "replace" else []
        sc["last"] = {"mode": d["mode"], "at": d["at"], "only": d["only"], "start": d["start"], "delta": d["delta"],
                      "only_used": d.get("only_used", False), "before": d["before"]}
        self._commit("create smooth curve", drop=gone)
        if d["mode"] == "replace":
            self._say("Smooth curve", "the side is one smooth curve, its middle %.1f mm from the reference line" % abs(d["depth"] * 1000))
        else:
            self._say("Moved", "the side moved %.1f mm there%s" % (math.hypot(*d["delta"]) * 1000, " (that point alone)" if d.get("only_used") else ""))

    def sc_distance(self, ui=None):
        """Moving Distance (right mouse button): the last drag of the session done again by a typed distance (mm, the
        drag's direction kept; the reference line's drag: the curve's depth)."""
        sc = self.sc
        last = sc and sc.get("last")
        if not last:
            self._say("Nothing dragged", "Create Smooth Curve: drag first, then right mouse button > Moving Distance")
            return None
        button, typed = (ui or hou.ui).readMultiInput("Moving Distance (mm)", ("Distance",), buttons=("OK", "Cancel"), default_choice=0,
                                                      close_choice=1, title="Create Smooth Curve",
                                                      initial_contents=("%.1f" % (math.hypot(*last["delta"]) * 1000),))
        v = gp.number(typed[0]) if button == 0 else None
        if v is None:
            return None
        n = math.hypot(*last["delta"]) or 1.0
        delta = (last["delta"][0] / n * v / 1000.0, last["delta"][1] / n * v / 1000.0)
        d = dict(last, kind="sc")
        keep = self.sc_only
        self.sc_only = last["only_used"]
        self._sc_push()
        self._sc_apply(d, None, delta)
        self.sc_only = keep
        if d.get("error"):
            sc["undo"].pop()
            return None
        last["delta"] = delta
        self._commit("create smooth curve: moving distance", drop=(d.get("gone") or ()) if d["mode"] == "replace" else ())
        self._say("Moved %.1f mm" % v)
        return delta

    def sc_key(self, key):
        """Enter: the curve is done; Esc: everything of the session undone; Del / Backspace: its last action undone."""
        sc = self.sc
        if key in ("enter", "return"):
            self.sc = None
            self._say("Done", "Create Smooth Curve: click a start point for another curve")
        elif key in ("esc", "escape"):
            self.panels, self.nextid = copy.deepcopy(sc["begin"][0]), sc["begin"][1]
            self.sc = None
            self._commit("create smooth curve: cancel")
            self._say("Cancelled", "Create Smooth Curve: everything of this curve undone")
        elif sc["undo"]:
            panels, nextid, keep = sc["undo"].pop()
            self.panels, self.nextid = panels, nextid
            sc.update(keep)
            if keep["stage"] == "start" and keep["a"] is None:
                self.sc = None
            self._commit("create smooth curve: back")
            self._say("Back", "Create Smooth Curve: the last step undone")
        else:
            self.sc = None
        self._redraw()

    def _lock(self, item):
        """MD's Lock: Lock All Patterns / Unlock All Patterns (the locked panels too), Lock Pattern (the chosen
        panels: outline and internal lines), Lock / Unlock All Internal Lines.  What is locked can not be selected,
        moved, edited or deleted, and is drawn grey."""
        if item == "lockpattern":
            names = self._chosen_panels()
            if not names:
                self._need("a panel", "Lock Pattern")
                return []
            for p in self.panels:
                if p["name"] in names:
                    p["locked"] = True
        elif item in ("lockall", "unlockall"):
            self.locks["patterns"] = item == "lockall"
            if item == "unlockall":
                for p in self.panels:
                    p.pop("locked", None)
            names = [p["name"] for p in self.panels]
        else:
            self.locks["internals"] = item == "lockinternal"
            names = [p["name"] for p in self.panels]
        free = {p[3] for pi in range(len(self.panels)) for i, p in enumerate(self._pts(pi)) if self._free(pi, i=i)}
        self.sel_pts &= free
        self.sel_edges &= {l[2] for pi in range(len(self.panels)) for l in self._alines(pi) if self._free(pi, k=l[0])}
        self.sel_panels = {i for i in self.sel_panels if self._free(i)}
        self._commit(dict(LOCK_ITEMS)[item].lower())
        self._say(dict(LOCK_ITEMS)[item], ", ".join(names))
        return names

    def _measure_lines(self):
        """2D Measurements drawn (Show 2D Measurements on): [(distance, from, to)]: from the pointer of an internal
        shape tool to its panel's outline, and those of the internal shapes, lines and points that have them on."""
        if self.node is None or not self._disp("showmeas"):
            return []
        out = []
        if self.tool in INTERNAL_TOOLS and self.meas_at is not None and self.drag is None:
            pi = gi.panel_at(self.panels, self.meas_at)
            if pi is not None:
                got = gi.distances(self.panels[pi], [self.meas_at], "center")
                out += [got[k] for k in "LRUD" if k in got]
        for panel in self.panels:
            for s in panel.get("internals") or ():
                out += [(d, a, b) for mode, k, d, a, b in gi.measurements(panel, s)]
        return out

    def _select_shape(self, pi, k, shift):
        """Transform Pattern on an internal line or shape: it is selected whole (its points and segments)."""
        panel, s, run = gp.edge_owner([self.panels[pi]], self._alines(pi)[k][2])
        ids, edges = {p[3] for p in s["pts"]}, {e for r, e in gp.iedges(s)}
        if shift:
            if ids <= self.sel_pts:
                self.sel_pts, self.sel_edges = self.sel_pts - ids, self.sel_edges - edges
            else:
                self.sel_pts, self.sel_edges = self.sel_pts | ids, self.sel_edges | edges
        elif not ids <= self.sel_pts:
            self.sel_pts, self.sel_edges = ids, edges
        self.sel_panels, self.pivot = set(), None
        self._say("Internal %s" % ("shape" if s.get("closed") else "line"), "of panel %s selected: drag to move it, right mouse button: Cut, Clone, Trace ..." % panel["name"])

    def _delete_internal(self):
        """Delete of the selected internal segments and points: a line or shape all of whose points are selected goes;
        a selected segment is taken out of its line (Divide, then the piece is dropped); a selected point on no
        selected segment is taken out of its line (a line left with one point, a shape with two, goes).
        -> how many things went."""
        gone = 0
        for panel in self.panels:
            for s in list(panel.get("internals") or ()):
                if not panel.get("locked") and all(p[3] in self.sel_pts for p in s["pts"]):
                    gi.remove_shape(panel, s)
                    gone += 1
        inner = {e for panel in self.panels for s in panel.get("internals") or () for r, e in gp.iedges(s)}
        seg_pts = set()
        for eid in sorted(self.sel_edges & inner):
            o = gp.edge_owner(self.panels, eid)
            if o is None or o[0].get("locked"):
                continue
            panel, s, run = o
            seg_pts |= {s["pts"][i][3] for i in run}
            if len(gp.iedges(s)) == 1:
                gi.remove_shape(panel, s)
            else:
                ok, self.nextid = gi.divide_line(self.panels, eid, self.nextid)
                if ok:
                    gi.remove_shape(panel, panel["internals"][-1])   # divide_line put the segment alone last
            gone += 1
        for pid in sorted(self.sel_pts - seg_pts):
            o = gp.owner(self.panels, pid)
            if o is None or o[1] is None or o[0].get("locked"):
                continue
            panel, s, i = o
            s["pts"].pop(i)
            if len(s["pts"]) < (3 if s.get("closed") else 2):
                gi.remove_shape(panel, s)
            gone += 1
        return gone

    # ---- feedback
    def _view_box(self):
        """(xmin, ymin, xmax, ymax) of the pattern plane in the view, widened by a view on each side so a pan stays
        covered, joined with the panels."""
        vp = self.scene_viewer.curViewport()
        x, y, w, h = vp.size()
        corners = []
        for sx, sy in ((0, 0), (w, h)):
            direction, origin = vp.mapToWorld(sx, sy)
            if abs(direction[2]) < 1e-9:
                return None
            p = hou.hmath.intersectPlane(hou.Vector3(0, 0, 0), hou.Vector3(0, 0, 1), origin, direction)
            corners.append((p[0], p[1]))
        x0, x1 = sorted(c[0] for c in corners)
        y0, y1 = sorted(c[1] for c in corners)
        bw, bh = x1 - x0, y1 - y0
        box = [x0 - bw, y0 - bh, x1 + bw, y1 + bh]
        pts = [p for panel in self.panels for p in panel["pts"]]
        if pts:
            box = [min(box[0], min(p[0] for p in pts)), min(box[1], min(p[1] for p in pts)),
                   max(box[2], max(p[0] for p in pts)), max(box[3], max(p[1] for p in pts))]
        return box

    def _ortho_grid(self, fixed):
        """Houdini's own grid of the front view zooms its spacing; it is hidden while Fix Grid Display draws ours."""
        try:
            settings = self.scene_viewer.curViewport().settings()
            if fixed and self.ortho is None:
                self.ortho = settings.displayOrthoGrid()
                settings.setDisplayOrthoGrid(False)
            elif not fixed and self.ortho is not None:
                settings.setDisplayOrthoGrid(self.ortho)
                self.ortho = None
        except (AttributeError, hou.Error):
            pass

    def _grid_lines(self):
        """Fix Grid Display: (minor, major) lines of the grid of Grid Spacing over the view."""
        fixed = self._env("fixgrid")
        self._ortho_grid(fixed)
        box = self._view_box() if fixed else None
        return gp.grid_lines(box, self.node.evalParm("gridsize")) if box else ([], [])

    def _redraw(self):
        pts = [p for pi in range(len(self.panels)) for p in self._pts(pi)]
        full = [line for pi in range(len(self.panels)) for k, run, eid, line in self._alines(pi)
                if (pi in self.sel_panels and k < len(self.lines[pi])) or (len(run) > 1 and all(self._pts(pi)[i][3] in self.sel_pts for i in run))]
        hover_line, hover_pt = [], []
        handles = self._handles()
        xbox = self._xbox() if self.tool in ("move", "edit") else None
        if self.hover is not None and self.hover[0] == "handle":
            hover_pt = [tip for pid, side, anchor, tip in handles if (pid, side) == self.hover[1:]]
        elif self.hover is not None and self.hover[0] == "xhandle":
            hover_pt = [xbox[self.hover[1]]] if xbox else []
        elif self.hover is not None and self.hover[1] < len(self.lines):
            if self.hover[0] == "panel":
                hover_line = [line for k, run, eid, line in self.lines[self.hover[1]]]
            elif self.hover[0] == "edge" and self.hover[2] < len(self._alines(self.hover[1])):
                hover_line = [self._alines(self.hover[1])[self.hover[2]][3]]
            elif self.hover[0] == "pt" and self.hover[2] < len(self._pts(self.hover[1])):
                hover_pt = [self._pts(self.hover[1])[self.hover[2]]]
        draft, draft_pts, preview = [], list(self.draft), list(self.preview)
        if self.placing is not None and "shape" in self.placing:   # an internal shape or a panel cloned as the other
            preview += self._iclone_preview()
        elif self.placing is not None:                     # the clone following the pointer
            shapes = gp.clone_shapes(self.panels, self.placing["names"], self.placing["kind"], self.placing["at"])
            preview += [gp.curve(pts + pts[:1]) for pts in shapes.values()]
        if self.drag is not None and self.drag.get("kind") == "darttip":   # MD's green dashed arc of the dart's length
            preview += [self.drag["arc"]]
        if self.drag is not None and self.drag.get("kind") in ("round", "bulge") and self.drag.get("trial"):   # Smooth Curve as it will be
            preview += self.drag["trial"]
        if self.tool in ("polygon", "ipolygon") and self.draft:
            cursor = self.cursor if self.cursor is not None and self.drag is None else None
            path = list(self.draft) + ([self.draft[0] if self.closing else (cursor[0], cursor[1], gp.CORNER)] if cursor is not None else [])
            if self.drag is not None and self.drag.get("pull") == "close":
                path.append(self.draft[0])
            draft = _path_lines(path)
            if self.closing:
                hover_pt = [self.draft[0]]
            if self.mirror != "off":   # Mirror Creation: the mirror half, drawn as it will be made
                more = [] if self.closing or cursor is None else [[cursor[0], cursor[1], gp.CORNER, None]]
                whole = gp.mirror_creation(list(self.draft) + more, self.mirror)
                if len(whole) > len(self.draft) + len(more):
                    preview += _path_lines(whole[len(self.draft) + len(more) - 1:] + whole[:1])
        elif self.tool in ("rect", "irect", "iellipse", "dart") and isinstance(self.cursor, list):
            draft = [self.cursor + self.cursor[:1]]
        elif self.tool == "addpoint" and self.cursor:
            hover_pt = [self.cursor]
        # lengths in mm at the middle of the lines: what is being drawn, and the hovered or selected segments
        if self.tool in ("polygon", "ipolygon"):
            measured = draft
        elif draft:
            measured = [self.cursor[:2], self.cursor[1:3]] if self.tool in ("rect", "irect") else []
        else:
            measured = [] if self.tool == "move" and not self.sel_edges else hover_line if self.sel_panels else full + hover_line
        self.labels = []
        for line in measured if self._disp("showlengths") else []:
            steps = [math.hypot(line[j + 1][0] - line[j][0], line[j + 1][1] - line[j][1]) for j in range(len(line) - 1)]
            if sum(steps) <= 0:
                continue
            label = ("%.1f" % (sum(steps) * 1000), gp.along(line, 0.5))
            if label not in self.labels:
                self.labels.append(label)
        meas = self._measure_lines()                       # 2D Measurements: purple dashed, their distance written
        self.labels += [("%.1f" % (d * 1000), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) for d, a, b in meas]
        self.labels += self._trim_labels()                 # buttons' and buttonholes' 2D Measurement
        inner = {"internal": [], "hole": [], "baseline": []}
        locked = []
        for pi, panel in enumerate(self.panels):
            for s in panel.get("internals") or ():
                key = "baseline" if s.get("baseline") else "hole" if s.get("hole") and s.get("closed") else "internal"
                inner[key] += gi.shape_lines(s)
            if panel.get("locked") or self.locks.get("patterns"):   # Lock: drawn grey
                locked += [l for k, r, e, l in self.lines[pi]]
            if panel.get("locked") or self.locks.get("internals"):
                locked += [l for k, r, e, l in self.ilines[pi]]
        grid = self._grid_lines() if self.node is not None else ([], [])
        if getattr(self, "_grid_cache", (None,))[0] != grid:
            self._grid_cache = (grid, _geo(grid[0]), _geo(grid[1]))
        bend = self.tool == "bend"                         # Edit Curvature shows handles, not points
        shown = {"grid": self._grid_cache[1], "gridmajor": self._grid_cache[2],
                 "outline": _geo([line for pi, lines in enumerate(self.lines) if not self.panels[pi].get("archived") for k, run, eid, line in lines]),
                 "internal": _geo(inner["internal"]), "hole": _geo(inner["hole"]), "baseline": _geo(inner["baseline"]),
                 "locked": _geo(locked), "meas": _geo([(a, b) for d, a, b in meas]),
                 "selline": _geo(full), "hoverline": _geo(hover_line), "draft": _geo(draft),
                 "handles": _geo([(anchor, tip) for pid, side, anchor, tip in handles]), "smart": _geo(self.smart),
                 "corners": _geo([] if bend else [p for p in pts if p[2] == gp.CORNER], True),
                 "curves": _geo([] if bend else [p for p in pts if p[2] == gp.CURVE], True),
                 "selpts": _geo([] if bend else [p for p in pts if p[3] in self.sel_pts and not self.sel_panels], True),
                 "hoverpt": _geo(hover_pt, True), "draftpts": _geo(draft_pts, True),
                 "handletips": _geo([tip for pid, side, anchor, tip in handles], True),
                 "snappt": _geo([self.snapped] if self.snapped else [], True),
                 "linkline": _geo([line for pi, lines in enumerate(self.lines) if self.panels[pi].get("link") for k, run, eid, line in lines]
                                  if self._disp("showlinks") else []),
                 "preview": _geo(preview), "marquee": _geo(([self._ring(self.box)] if self.box else []) + self._lasso_lines()),
                 "xbox": _geo([self._ring(xbox["box"]), (xbox["n"], xbox["rot"])] if xbox else []),
                 "xhandles": _geo([xbox[n] for n in list(SIZERS) + ["rot"]] if xbox else [], True),
                 "pivot": _geo([xbox["pivot"]] if xbox and self.pivot is None and self.tool == "move" else [], True),
                 "pivoton": _geo([self.pivot] if xbox and self.pivot is not None else [], True),
                 "pickref": _geo([self.picking["line"]] if self.picking and self.picking.get("line") else [])}
        shown.update(self._sc_geos())
        shown.update(self._display_geos())
        shown.update(self._trim_geos())                    # buttons, buttonholes, topstitches (Show Button / Buttonhole / Topstitch)
        shown.update(self._pleats_geos())                  # fold lines (yellow / light blue), elastics, the pleat / slash being picked
        shown.update(self._tack2d_geos())                  # tacks of the Garment Sim this pattern feeds (garment_pin_state.Tack2D)
        shown.update(self._craft_geos())                   # archived (dashed), guides, rulers, Hook & Loop, skive, Background Image
        shown.update(self._decor_geos())                   # pipings, bindings, puckerings, graphics (garment_decor_state)
        for key, g in shown.items():
            self.guides[key].setGeometry(g)
            self.guides[key].show(len(g.points()) > 0)
        self.scene_viewer.curViewport().draw()

    def _display_geos(self):
        """The Display drawables: the panels' fill (2D Surface), sewing lines, grainlines; the names' places."""
        out = {"seamline": hou.Geometry(), "seamlink": hou.Geometry(), "grain": hou.Geometry()}
        outlines = []
        for pi, lines in enumerate(self.lines):
            pts = []
            for k, run, eid, line in lines:
                pts.extend(tuple(q[:2]) for q in (line if not pts else line[1:]))
            outlines.append(pts)
        boxes = [gp.bbox(pts) if len(pts) >= 2 else None for pts in outlines]
        self.names = [(p["name"] + gly.tag(p), ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)) for p, b in zip(self.panels, boxes) if b] if self._disp("shownames") else []
        # Use Layer: the outlines of panels off layer 0 blue (their layer is written after the name)
        out["layerline"] = _geo([line for pi, lines in enumerate(self.lines) if gly.layer_of(self.panels[pi]) for k, run, eid, line in lines])
        # 2D Surface: a fill behind the lines (Wireframe: none)
        mode, fill = self._surface(), hou.Geometry()
        if mode != "wireframe":
            raw = hou.Geometry()
            cd = raw.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
            al = raw.addAttrib(hou.attribType.Prim, "Alpha", 1.0)
            for pi, pts in enumerate(outlines):
                if len(pts) < 3:
                    continue
                poly = raw.createPolygon()
                for q in raw.createPoints([(x, y, -0.0005) for x, y in (pts[:-1] if pts[0] == pts[-1] else pts)]):
                    poly.addVertex(q)
                c = gly.fill_color(self.panels[pi]) or FILL.get(mode) or random_color(self.panels[pi]["name"])   # Freeze ice blue, Deactivate grey
                poly.setAttribValue("Cd", tuple(c[:3])); poly.setAttribValue("Alpha", float(c[3]))
            if raw.prims():
                hou.sopNodeTypeCategory().nodeVerb("divide").execute(fill, [raw])   # triangles (concave panels too)
        self.fill.setGeometry(fill)
        self.fill.show(len(fill.prims()) > 0)
        # Show Sewing Lines: the seams' edges in their colours, a dashed line between their middles
        sew = gp.downstream(self.node) if self.node is not None and self._disp("showseams") else None
        if sew is not None:
            where = {eid: line for lines in self.lines for k, run, eid, line in lines}
            seg, link = hou.Geometry(), hou.Geometry()
            for g in (seg, link):
                g.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
            for i, row in enumerate(gp.seam_rows(sew)):
                if row["hidden"]:                          # Hide Sewing: not drawn
                    continue
                ends = [gi.sub_line(where[e], r) if where.get(e) else None for e, r in ((row["a"], row["ra"]), (row["b"], row["rb"]))]
                c = gly.INACTIVE_SEAM if gly.seam_inactive(sew, i) else SEAM_COLORS[i % len(SEAM_COLORS)]   # Deactivate Sewing Lines: white
                for line in [e for e in ends if e]:
                    _add_line(seg, line, c)
                if all(ends):
                    _add_line(link, [gp.along(ends[0], 0.5), gp.along(ends[1], 0.5)], c)
            out["seamline"], out["seamlink"] = seg, link
        # Show Grainline: the warp (pattern y) through the centre, 60 % of the panel's height, with an arrow head
        if self._disp("showgrain"):
            lines = []
            for b in boxes:
                if not b:
                    continue
                cx, cy, h = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, (b[3] - b[1]) * 0.3
                a = min(h * 0.15, (b[2] - b[0]) * 0.2)
                lines += [[(cx, cy - h), (cx, cy + h)], [(cx - a, cy + h - a), (cx, cy + h), (cx + a, cy + h - a)],
                          [(cx - a, cy - h + a), (cx, cy - h), (cx + a, cy - h + a)]]
            out["grain"] = _geo(lines)
        return out

    @staticmethod
    def _ring(box):
        x0, y0, x1, y1 = box
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage("SOP_planarpatchfromcurves", short, 4.0)
        self.scene_viewer.setPromptMessage("Garment Pattern: " + (detail or short))


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Garment Pattern", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon("SOP_planarpatchfromcurves")
    menu = hou.ViewerStateMenu(MENU, "Garment Pattern")
    menu.addRadioStrip("tool", "Tool", "edit")
    for tool, label, key, _ in TOOLS:
        menu.addRadioStripItem("tool", tool, "%s (%s)" % (label, key.upper()) if key else label)
    menu.addSeparator()
    menu.addActionItem("polylength", "Length / Mirror Creation...")
    menu.addActionItem("move", "Move by Distance... (F1)")
    menu.addActionItem("overlap", "Select Overlapping...")
    menu.addActionItem("delete", "Delete (Del)")
    menu.addActionItem("flatten", "Delete All Curve Points")
    menu.addActionItem("length", "Change Length...")
    menu.addActionItem("matchtape", "Match Length to Avatar Tape...")
    menu.addActionItem("split", "Split Line...")
    menu.addActionItem("scdistance", "Moving Distance... (Create Smooth Curve)")
    menu.addSeparator()
    clone = hou.ViewerStateMenu("garment_pattern_clone", "Clone Pattern with Linked Editing")
    apply_ = hou.ViewerStateMenu("garment_pattern_link", "Apply Linked Editing")
    for sub, items in ((clone, CLONES), (apply_, LINKS)):
        for item, kind in items:
            sub.addActionItem(item, gp.LINK_KINDS[kind])
        menu.addMenu(sub)
    menu.addActionItem("unlink", "Remove Linked Editing")
    menu.addSeparator()
    inner = hou.ViewerStateMenu("garment_pattern_internal", "Internal Lines")
    for group in (CUTS, CONVERTS, ICLONES, TRACES):
        for item, label in group:
            inner.addActionItem(item, label)
        inner.addSeparator()
    sub = hou.ViewerStateMenu("garment_pattern_addpoint", "Add Point")
    for item, label in ADDPOINTS:
        sub.addActionItem(item, label)
    inner.addMenu(sub)
    inner.addActionItem("perp", "Add Perpendicular Internal Line...")
    inner.addActionItem("offset", "Offset as Internal Line...")
    inner.addActionItem("offsetcurved", "Offset as Internal Line along Curved...")
    inner.addActionItem("divide", "Divide Internal Lines")
    sub = hou.ViewerStateMenu("garment_pattern_extend", "Extend/Trim & Add Point")
    for item, label in EXTENDS:
        sub.addActionItem(item, label)
    inner.addMenu(sub)
    inner.addActionItem("replaceoutline", "Replace as Pattern Outline")
    sub = hou.ViewerStateMenu("garment_pattern_merge", "Merge Points on Internal Lines")
    for item, label, how in MERGES:
        sub.addActionItem(item, label)
    inner.addMenu(sub)
    inner.addActionItem("meas2d", "2D Measurements...")
    menu.addMenu(inner)
    darts = hou.ViewerStateMenu("garment_pattern_darts", "Segment Darts")
    for item, label in DARTS:
        darts.addActionItem(item, label)
    menu.addMenu(darts)
    adv = hou.ViewerStateMenu("garment_pattern_advanced", "Pattern Edits")
    for item, label in ADVANCED:
        adv.addActionItem(item, label)
    rot = hou.ViewerStateMenu("garment_pattern_rotate", "Rotate")
    for item, label in ROTATES:
        rot.addActionItem(item, label)
    adv.addMenu(rot)
    mu = hou.ViewerStateMenu("garment_pattern_matchup", "Match Up")
    for item, label in MATCHUPS:
        mu.addActionItem(item, label)
    adv.addMenu(mu)
    menu.addMenu(adv)
    for item, label in SELECTS:
        menu.addActionItem(item, label)
    trim = hou.ViewerStateMenu("garment_pattern_trim", "Buttons & Topstitch")
    for item, label in gts.MENU2D:
        trim.addActionItem(item, label)
    menu.addMenu(trim)
    pleat = hou.ViewerStateMenu("garment_pattern_pleats", "Pleats, Slash & Elastic")
    for item, label in gps.MENU2D:
        pleat.addActionItem(item, label)
    menu.addMenu(pleat)
    lay = hou.ViewerStateMenu("garment_pattern_layer", "Layer & State")
    for item, label in gly.MENU2D:
        lay.addActionItem(item, label)
    menu.addMenu(lay)
    fab = hou.ViewerStateMenu("garment_pattern_fabric", "Fabric & Reinforcement")
    for item, label in FABRIC2D:
        fab.addActionItem(item, label)
    menu.addMenu(fab)
    craft = hou.ViewerStateMenu("garment_pattern_craft", "Craft")
    for item, label in gcs.MENU2D:
        craft.addActionItem(item, label)
    menu.addMenu(craft)
    decor = hou.ViewerStateMenu("garment_pattern_decor", "Piping, Puckering & Graphic")
    for item, label in gds.MENU2D:
        decor.addActionItem(item, label)
    menu.addMenu(decor)
    lock = hou.ViewerStateMenu("garment_pattern_lock", "Lock")
    for item, label in LOCK_ITEMS:
        lock.addActionItem(item, label)
    menu.addMenu(lock)
    menu.addSeparator()
    env = hou.ViewerStateMenu("garment_pattern_env", "2D Environment")
    for item, label in ENV:
        env.addToggleItem(item, label, False)
    menu.addMenu(env)
    disp = hou.ViewerStateMenu("garment_pattern_display", "Display")
    for item, label, on in DISPLAY:
        disp.addToggleItem(item, label, on)
    disp.addRadioStrip("surface2d", "2D Surface", "solid")
    for v, label in zip(SURFACES, ("Solid", "Translucent", "Wireframe", "Random Color")):
        disp.addRadioStripItem("surface2d", v, label)
    menu.addMenu(disp)
    menu.addSeparator()
    menu.addActionItem("properties", "Properties...")
    same = hou.ViewerStateMenu("garment_pattern_same", "Select All with Same Property")
    for item, _, label in SAME:
        same.addActionItem(item, label)
    menu.addMenu(same)
    menu.addSeparator()
    menu.addActionItem("sew", "Segment Sewing (N)")
    menu.addActionItem("editsew", "Edit Sewing (B)")
    menu.addActionItem("drape", "Drape Again")
    template.bindMenu(menu)
    return template
