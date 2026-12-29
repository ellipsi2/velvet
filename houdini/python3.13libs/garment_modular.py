"""Modular garments (wave 11C; docs/md_comparison.md rows 863 - 866, 868, 869, 871 - 874): MD's Modular mode and
Modular Configurator as data and functions.

A template (TEMPLATES) is the module structure: its slots (MD's Block Boxes: bodice, sleeve_l, sleeve_r, collar),
each of a kind of block, and the links between them, pre-sewn: a link joins a port of one slot to a port of another
1:1 (one edge to one edge, MD's Sew Blocks: segment sewing, no M:N).  A block is a JSON file (.json, format
"velvet-block"): its panels (point ids its own, from 1), the seams among them, its ports {port: (panel, edge id)}
and where its panels are arranged.  Blocks live in a library folder tree Group / Category / Line / Style / <block>.json
(MD's Modular Library); a configuration (format "velvet-modular") names the template and the block of each slot.

assemble() writes a configuration into a Garment Pattern and its Garment Sew (the blocks' panels with fresh ids, their
seams, the template's links between their ports) and arranges the panels with Garment Arrange; the slot of each
panel is kept in the Garment Pattern's user data ("velvet_modular").  swap_block() puts another block of the same kind
in a slot: the old panels and every seam on them go, the new ones come with their seams and the links of the slot,
sewn to the neighbours' same ports (MD: blocks of the same box are interchangeable).  edit_block() freezes every
other slot's panels (garment_layer, kinematic in the solver) and leaves the slot's free (MD: Edit Blocks).

Auto Modular Labeling (auto_label) tells a panel's kind by its shape: a long narrow band is a collar, a panel whose
top is highest in its middle (a sleeve cap) a sleeve, one whose top dips in the middle (a neckline) a bodice."""
import copy
import json
import os
import re
import shutil

import hou

import garment_pattern as gp

C = 1
KINDS = ("bodice", "sleeve", "collar")

# ==== the module structure (MD: Modular Template, Block Box): slots and the links between their ports
TEMPLATES = {
    "tshirt": {
        "label": "T-Shirt",
        "slots": {"bodice": {"kind": "bodice"},
                  "sleeve_l": {"kind": "sleeve", "point": "Arm_L_Top"},
                  "sleeve_r": {"kind": "sleeve", "point": "Arm_R_Top"},
                  "collar": {"kind": "collar", "point": "Neck_Front", "optional": True}},
        # (slot, port, slot, port, reverse): the T-shirt's armhole seams (garment_tools._tshirt) and the neckline
        "links": [("bodice", "armhole_l_front", "sleeve_l", "cap_l", 1), ("bodice", "armhole_l_back", "sleeve_l", "cap_r", 1),
                  ("bodice", "armhole_r_front", "sleeve_r", "cap_r", 1), ("bodice", "armhole_r_back", "sleeve_r", "cap_l", 1),
                  ("bodice", "neck_front", "collar", "neck_front", 1), ("bodice", "neck_back", "collar", "neck_back", 1)],
    },
}
LEVELS = ("group", "category", "line", "style")
USERDATA = "velvet_modular"


# ==== blocks
def _block(name, kind, panels, seams, ports, arrange, template="tshirt", meta=None):
    return {"format": "velvet-block", "version": 1, "name": name, "kind": kind, "template": template,
            "panels": [{"name": n, "pts": [list(p) for p in pts]} for n, pts in panels], "seams": [list(s) for s in seams],
            "ports": {k: list(v) for k, v in ports.items()}, "arrange": {k: list(v) for k, v in arrange.items()}, "meta": dict(meta or {})}


def _ids(pts, start=1):
    """[(x, y, kind, id)] numbered from `start` in order."""
    return [(p[0], p[1], p[2] if len(p) > 2 else 0, start + i) for i, p in enumerate(pts)]


def tshirt_bodice(name="crew_bodice", neck_front=0.31, neck_back=0.36):
    """The T-shirt's front and back (garment_tools._tshirt) as a bodice block: point ids front 1 - 11, back 12 - 22."""
    def body(neck):
        return [(0, 0), (0.4, 0), (0.4, 0.27), (0.345, 0.3, C), (0.34, 0.36), (0.27, 0.38), (0.2, neck, C),
                (0.13, 0.38), (0.06, 0.36), (0.055, 0.3, C), (0, 0.27)]
    seams = [("front", 2, "back", 22, 1), ("front", 11, "back", 13, 1), ("front", 5, "back", 19, 1), ("front", 8, "back", 16, 1)]
    ports = {"armhole_l_front": ("front", 3), "armhole_l_back": ("back", 20), "armhole_r_front": ("front", 9), "armhole_r_back": ("back", 14),
             "neck_front": ("front", 6), "neck_back": ("back", 17)}
    return _block(name, "bodice", [("front", _ids(body(neck_front), 1)), ("back", _ids(body(neck_back), 12))], seams, ports,
                  {"front": ("Body_Waist_Front", (0.0, 0.0)), "back": ("Body_Waist_Back", (0.0, 0.0))})


def sleeve_block(name, length=0.16, cuff=0.22, cap=0.06, shift=None):
    """A one-piece sleeve: cuff `cuff` wide, `length` from cuff to the cap's top, the T-shirt's cap (0.06 high, 0.22
    wide) on top.  Point ids 1 - 7: cuff 1, underarm 2, cap 3 (ends at the top point 5), cap 5, underarm 7; ports
    cap_r (3) and cap_l (5); the underarms sewn together.  The arrangement shift keeps the cap where the short
    sleeve's is (its centre 0.03 m above the point)."""
    h = length - cap
    x0 = (0.22 - cuff) / 2
    pts = [(x0, 0), (x0 + cuff, 0), (0.22, h), (0.175, h + 0.045, C), (0.11, length), (0.045, h + 0.045, C), (0, h)]
    if shift is None:
        shift = (0.0, 0.03 - (length - 0.16) / 2)
    return _block(name, "sleeve", [("sleeve", _ids(pts))], [("sleeve", 2, "sleeve", 7, 1)], {"cap_r": ("sleeve", 3), "cap_l": ("sleeve", 5)},
                  {"sleeve": (None, shift)}, meta={"length": length})


def collar_block(name, bodice, height=0.03):
    """A rib collar for `bodice`: a band as long as its neckline (the front's and the back's neck edges), its bottom
    split where the front's neck ends, its two ends sewn into a ring.  Ports neck_front (1) and neck_back (2)."""
    lf, lb = (_port_length(bodice, p) for p in ("neck_front", "neck_back"))
    pts = [(0, 0), (lf, 0), (lf + lb, 0), (lf + lb, height), (0, height)]
    return _block(name, "collar", [("collar", _ids(pts))], [("collar", 3, "collar", 5, 1)], {"neck_front": ("collar", 1), "neck_back": ("collar", 2)},
                  {"collar": (None, (0.0, 0.0))}, meta={"neckline": lf + lb})


def _panel(block, name):
    return next(p for p in block["panels"] if p["name"] == name)


def _port_length(block, port):
    pname, eid = block["ports"][port]
    p = _panel(block, pname)
    return gp.edge_length(p, gp.run_of(p, eid))


def port_lengths(block):
    """{port: length (m)} of a block's ports."""
    return {k: _port_length(block, k) for k in block["ports"]}


def make_block(pattern, sew, names, kind, ports, name, template="tshirt", arrange=None, meta=None):
    """MD's Modular mode, a pattern put into a block box: the panels `names` of a Garment Pattern as a block of `kind`
    (their ids renumbered from 1), the seams of Garment Sew among them and `ports` {port: (panel, edge id)} (edges
    sewn inside the block cannot be ports, a 1:1 port is a whole edge).  Links, symmetric pairs and darts, which name
    other ids, are left out of the block.  -> the block (a dict; save_block writes it)."""
    panels, _ = gp.load(pattern)
    named = {p["name"]: p for p in panels}
    missing = [n for n in names if n not in named]
    if missing:
        raise ValueError("Make Block: no panel %s" % ", ".join(missing))
    want = TEMPLATES[template]
    slot_ports = {p for l in want["links"] for s, p in ((l[0], l[1]), (l[2], l[3])) if want["slots"][s]["kind"] == kind}
    if not set(ports) <= slot_ports:
        raise ValueError("Make Block: a %s of the %s template has the ports %s" % (kind, template, ", ".join(sorted(slot_ports))))
    remap, nid, out = {}, 1, []
    for n in names:
        p = copy.deepcopy(named[n])
        for key in ("link", "unfold", "darts", "frozen"):
            p.pop(key, None)
        for pt in p["pts"]:
            remap[pt[3]], pt[3] = nid, nid
            nid += 1
        for s in p.get("internals") or ():
            remap[s["sid"]], s["sid"] = nid, nid
            nid += 1
            for pt in s["pts"]:
                remap[pt[3]], pt[3] = nid, nid
                nid += 1
        out.append(p)
    seams, inner = [], set()
    for r in gp.seam_rows(sew):
        if r["panela"] in names and r["panelb"] in names and r["a"] in remap and r["b"] in remap:
            seams.append([r["panela"], remap[r["a"]], r["panelb"], remap[r["b"]], int(r["flip"])] + ([list(r["ra"]), list(r["rb"])] if (r["ra"], r["rb"]) != (gp.FULL, gp.FULL) else []))
            inner |= {r["a"], r["b"]}
    pmap = {}
    for port, (pn, eid) in ports.items():
        if pn not in names or eid not in remap or gp.run_of(named[pn], eid) is None:
            raise ValueError("Make Block: port %s is not an outline edge of the block's panels" % port)
        if eid in inner:
            raise ValueError("Make Block: port %s is sewn inside the block (a pattern sewn to itself is not a port)" % port)
        pmap[port] = (pn, remap[eid])
    arr = arrange or {n: (None, (0.0, 0.0)) for n in names}
    b = _block(name, kind, [], seams, pmap, arr, template, meta)
    b["panels"] = out
    return b


def save_block(block, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(block, f, indent=1)
    return path


def load_block(path):
    with open(path, "r", encoding="utf-8") as f:
        b = json.load(f)
    if b.get("format") != "velvet-block":
        raise ValueError("%s: not a block file" % path)
    return b


# ==== Auto Modular Labeling: a panel's kind by its shape
def label_panel(panel):
    """'collar', 'sleeve', 'bodice' or '' of a panel by its outline: a band at least 3.5 times as long as high is a
    collar; else the top of the outline over its middle tenth against the rest: highest in the middle (a cap) a
    sleeve, lower in the middle by 5 mm or more (a neckline) a bodice."""
    line = [q for o in gp.outline(panel) for q in o[3]]
    xs, ys = [q[0] for q in line], [q[1] for q in line]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if h <= 1e-9 or w / h >= 3.5:
        return "collar" if h > 1e-9 else ""
    x0 = min(xs)

    def top(a, b):
        sel = [y for x, y in zip(xs, ys) if x0 + a * w <= x <= x0 + b * w]
        return max(sel) if sel else min(ys)
    mid, sides = top(0.45, 0.55), max(top(0.0, 0.4), top(0.6, 1.0))
    if mid > sides + 0.001:
        return "sleeve"
    if mid <= sides - 0.005:
        return "bodice"
    return ""


def auto_label(pattern, names=None):
    """{panel: kind} of a Garment Pattern's panels (all, or `names`) by label_panel."""
    panels, _ = gp.load(pattern)
    return {p["name"]: label_panel(p) for p in panels if names is None or p["name"] in names}


# ==== the library: Group / Category / Line / Style / <block>.json (MD: Modular Library, Modular Configurator)
def block_path(root, block, group="Velvet", category="Tops", line="Basic", style="Casual"):
    return os.path.join(root, group, category, line, style, "%s.json" % re.sub(r"[^A-Za-z0-9_.-]", "_", block["name"])).replace("\\", "/")


def add_to_library(root, block, group="Velvet", category="Tops", line="Basic", style="Casual"):
    """The block saved in the library folder Group / Category / Line / Style.  -> its path."""
    return save_block(block, block_path(root, block, group, category, line, style))


def add_folder(root, *levels):
    """A library folder (MD: Configurator, Add Folder): 1 - 4 names, group to style.  -> its path."""
    if not 1 <= len(levels) <= len(LEVELS):
        raise ValueError("a library folder is Group[/Category[/Line[/Style]]]")
    p = os.path.join(root, *levels).replace("\\", "/")
    os.makedirs(p, exist_ok=True)
    return p


def rename_folder(root, levels, new):
    src = os.path.join(root, *levels)
    dst = os.path.join(os.path.dirname(src), new)
    if os.path.exists(dst):
        raise ValueError("a folder %s exists" % new)
    os.rename(src, dst)
    return dst.replace("\\", "/")


def delete_folder(root, levels, force=False):
    """A library folder goes; one with blocks in it only with force."""
    p = os.path.join(root, *levels)
    has = any(f.endswith(".json") for _, _, fs in os.walk(p) for f in fs)
    if has and not force:
        raise ValueError("folder %s has blocks (force to delete them too)" % "/".join(levels))
    shutil.rmtree(p)


def library(root, template=None, kind=None, show_hidden=False):
    """The library's blocks (MD: Configurator; Refresh = calling it again): [{"path", "name", "kind", "template",
    "group", "category", "line", "style"}], sorted by folder; template / kind: only the blocks that fit (MD: show the
    blocks of the module structure); hidden blocks (set_hidden) left out unless show_hidden."""
    out = []
    hidden = _hidden(root)
    for d, _, files in os.walk(root):
        rel = os.path.relpath(d, root).replace("\\", "/").split("/")
        if len(rel) != len(LEVELS) or rel[0] == ".":
            continue
        for f in sorted(files):
            if not f.endswith(".json"):
                continue
            path = os.path.join(d, f).replace("\\", "/")
            try:
                b = load_block(path)
            except (ValueError, json.JSONDecodeError):
                continue
            if (template and b.get("template") != template) or (kind and b.get("kind") != kind):
                continue
            rp = os.path.relpath(path, root).replace("\\", "/")
            if rp in hidden and not show_hidden:
                continue
            out.append(dict(zip(LEVELS, rel), path=path, name=b["name"], kind=b["kind"], template=b.get("template"), hidden=rp in hidden))
    return sorted(out, key=lambda r: tuple(r[k] for k in LEVELS) + (r["name"],))


def _hidden(root):
    p = os.path.join(root, "library.json")
    if not os.path.exists(p):
        return set()
    with open(p, "r", encoding="utf-8") as f:
        return set(json.load(f).get("hidden", []))


def set_hidden(root, path, hidden=True):
    """A block hidden from (or shown in) the Configurator's list (MD: Edit Block Folders, show / hide)."""
    rp = os.path.relpath(path, root).replace("\\", "/")
    h = _hidden(root)
    h = (h | {rp}) if hidden else (h - {rp})
    with open(os.path.join(root, "library.json"), "w", encoding="utf-8") as f:
        json.dump({"hidden": sorted(h)}, f, indent=1)


def starter_library(root):
    """This module's own blocks for the T-shirt template in `root`: the crew bodice, a short sleeve (the T-shirt's), a
    three-quarter and a long sleeve, a rib collar.  -> {name: path}."""
    bod = tshirt_bodice()
    blocks = [(bod, "Bodice"), (sleeve_block("short_sleeve", 0.16), "Sleeve"), (sleeve_block("three_quarter_sleeve", 0.26, 0.2), "Sleeve"),
              (sleeve_block("long_sleeve", 0.34, 0.2), "Sleeve"), (collar_block("rib_collar", bod), "Collar")]
    return {b["name"]: add_to_library(root, b, "Velvet", "Tops", "TShirt", style) for b, style in blocks}


# ==== configurations (MD: Configurator, structure / configuration files)
def configuration(template, blocks, label=None):
    """{"format": "velvet-modular", "template", "blocks": {slot: block path or None}, "label"}; a slot left out
    is empty (only an optional one may be)."""
    t = TEMPLATES[template]
    for s, spec in t["slots"].items():
        if not blocks.get(s) and not spec.get("optional"):
            raise ValueError("configuration: slot %s needs a block" % s)
    for s in blocks:
        if s not in t["slots"]:
            raise ValueError("configuration: the %s template has no slot %s" % (template, s))
    return {"format": "velvet-modular", "version": 1, "template": template, "blocks": {s: blocks.get(s) for s in t["slots"]},
            "label": label or auto_name(template, blocks)}


def auto_name(template, blocks):
    """A configuration's name from its blocks: <template>-<block>-<block>... by slot order."""
    t = TEMPLATES[template]
    return "-".join([template] + [os.path.splitext(os.path.basename(blocks[s]))[0] if blocks.get(s) else "none" for s in t["slots"]])


def save_configuration(path, config):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=1)
    return path


def open_configuration(path):
    with open(path, "r", encoding="utf-8") as f:
        c = json.load(f)
    if c.get("format") != "velvet-modular":
        raise ValueError("%s: not a modular configuration" % path)
    return c


# ==== the garment: blocks into Garment Pattern / Sew / Arrange
def state(pattern):
    """The modular state kept on a Garment Pattern: {"template", "slots": {slot: {"block", "path", "panels": [names],
    "ids": {port: edge id}}}, "settings"}, or None."""
    raw = pattern.userData(USERDATA)
    return json.loads(raw) if raw else None


def _set_state(pattern, st):
    pattern.setUserData(USERDATA, json.dumps(st))


def panel_name(slot, block, pname):
    """A one-panel block takes its slot's name (sleeve_l); a bodice keeps its panels' names (front, back); others
    <slot>_<panel>."""
    if len(block["panels"]) == 1:
        return slot
    return pname if block["kind"] == "bodice" else "%s_%s" % (slot, pname)


def _place(panels, nextid, slot, block):
    """The block's panels added to `panels` with ids from nextid.  -> (names {block panel: name}, ports {port: (panel
    name, edge id)}, seams [(pa, ea, pb, eb, flip[, ra, rb])], nextid)."""
    shift = nextid - 1
    names = {}
    for p in block["panels"]:
        q = copy.deepcopy(p)
        q["name"] = names[p["name"]] = panel_name(slot, block, p["name"])
        if any(x["name"] == q["name"] for x in panels):
            raise ValueError("modular: a panel %s exists" % q["name"])
        for pt in q["pts"]:
            pt[3] += shift
        for s in q.get("internals") or ():
            s["sid"] += shift
            for pt in s["pts"]:
                pt[3] += shift
        panels.append(q)
    top = max([pt[3] for p in block["panels"] for pt in p["pts"]] +
              [pt[3] for p in block["panels"] for s in p.get("internals") or () for pt in s["pts"]] +
              [s["sid"] for p in block["panels"] for s in p.get("internals") or ()])
    seams = [(names[s[0]], s[1] + shift, names[s[2]], s[3] + shift, s[4]) + tuple(tuple(x) for x in s[5:]) for s in block["seams"]]
    ports = {k: (names[v[0]], v[1] + shift) for k, v in block["ports"].items()}
    return names, ports, seams, nextid + top


def _links(template, slot, ports_of):
    """Seam rows of the template's links of `slot` whose both slots are filled."""
    rows = []
    for a, pa, b, pb, flip in TEMPLATES[template]["links"]:
        if slot not in (a, b) or a not in ports_of or b not in ports_of:
            continue
        if pa not in ports_of[a] or pb not in ports_of[b]:
            raise ValueError("modular: the block in %s has no port %s" % (a if pa not in ports_of[a] else b, pa if pa not in ports_of[a] else pb))
        na, ea = ports_of[a][pa]
        nb, eb = ports_of[b][pb]
        rows.append((ea, eb, flip, na, nb))
    return rows


def _check_kind(template, slot, block, settings):
    t = TEMPLATES[template]
    if slot not in t["slots"]:
        raise ValueError("the %s template has no slot %s" % (template, slot))
    if block["kind"] != t["slots"][slot]["kind"]:
        raise ValueError("block %s is a %s; slot %s takes a %s" % (block["name"], block["kind"], slot, t["slots"][slot]["kind"]))
    if settings.get("no_mix", True) and block.get("template") != template:
        raise ValueError("block %s is of the %s template (Prevent Mixing is on)" % (block["name"], block.get("template")))


def _arrange(arranger, slot, block, names, template):
    if arranger is None:
        return
    import garment_arrange as ga
    pts = set(ga.menu_points(arranger)[::2])
    default = TEMPLATES[template]["slots"][slot].get("point")
    for bp, (point, shift) in block.get("arrange", {}).items():
        point = point or default
        if not point or point not in pts:
            continue
        i = ga.arrange(arranger, names[bp], point)
        arranger.parmTuple("shift%d" % i).set(tuple(shift))


def assemble(pattern, sew, config, arranger=None, settings=None):
    """A configuration (configuration() or open_configuration()) as the panels of Garment Pattern `pattern` (all of
    them replaced), the seams of Garment Sew `sew` (all replaced: the blocks' own and the template's links) and
    their rows on Garment Arrange `arranger` (when given).  settings: {"no_mix": only blocks of the template,
    "locked": no swap}.  One undo step.  -> the state (state())."""
    template = config["template"]
    settings = dict({"no_mix": True, "locked": False}, **(settings or {}))
    blocks = {s: load_block(p) for s, p in config["blocks"].items() if p}
    for s, b in blocks.items():
        _check_kind(template, s, b, settings)
    panels, nextid, rows = [], 1, []
    st = {"template": template, "slots": {}, "settings": settings, "label": config.get("label", "")}
    ports_of, names_of = {}, {}
    for s in TEMPLATES[template]["slots"]:
        if s not in blocks:
            continue
        names, ports, seams, nextid = _place(panels, nextid, s, blocks[s])
        ports_of[s], names_of[s] = ports, names
        rows += [(r[1], r[3], r[4], r[0], r[2]) + tuple(r[5:]) for r in seams]
        st["slots"][s] = {"block": blocks[s]["name"], "path": config["blocks"][s], "panels": list(names.values()), "ports": ports}
    seen = set()
    for s in ports_of:
        for r in _links(template, s, ports_of):
            if r not in seen:
                seen.add(r)
                rows.append(r)
    with hou.undos.group("Modular: Assemble %s" % st["label"]):
        gp.store(pattern, panels, nextid)
        sew.parm("seams").set(0)
        added = gp.add_seams(sew, rows)
        if arranger is not None:
            arranger.parm("arrangements").set(0)
            for s in ports_of:
                _arrange(arranger, s, blocks[s], names_of[s], template)
        _set_state(pattern, st)
    st["seams"] = added
    return st


def _forget(sew, names):
    """The panels `names` taken out of the kept last shape of every Garment Sim fed by `sew`: a block put in their
    place starts where Garment Arrange lays it, not on the old block's drape (start_from_last maps a panel's points by
    pattern position, which another block's panel does not share)."""
    import garment_tools as gt
    for sim in gt._sims_of(sew):
        kept = sim.parm("shape_kept").evalAsGeometry()
        if kept is None or kept.findPointAttrib("patch") is None:
            continue
        g = hou.Geometry()
        g.merge(kept)
        drop = [pt for pt in g.points() if pt.attribValue("patch") in names]
        if drop:
            g.deletePoints(drop)
            with hou.undos.disabler():
                sim.parm("shape_kept").set(g)


def clear_slot(pattern, sew, slot, arranger=None):
    """An optional slot emptied (MD: a Block Box left without a block): its panels and every seam on them go."""
    st = state(pattern)
    if not TEMPLATES[st["template"]]["slots"][slot].get("optional"):
        raise ValueError("slot %s needs a block" % slot)
    old = st["slots"].pop(slot, None)
    if old is None:
        return 0
    panels, nextid = gp.load(pattern)
    gone = set(old["panels"])
    with hou.undos.group("Modular: Clear %s" % slot):
        removed = gp.drop_seams(sew, {pt[3] for p in panels if p["name"] in gone for pt in p["pts"]})
        gp.store(pattern, [p for p in panels if p["name"] not in gone], nextid)
        if arranger is not None:
            import garment_arrange as ga
            for n in gone:
                i = ga.row_of(arranger, n)
                if i is not None:
                    arranger.parm("arrangements").removeMultiParmInstance(i - 1)
        _forget(sew, gone)
        st["label"] = auto_name(st["template"], {s: d["path"] for s, d in st["slots"].items()})
        _set_state(pattern, st)
    return removed


def swap_block(pattern, sew, slot, path, arranger=None):
    """MD: Select a Block in the Configurator: the block of `slot` replaced by the block file `path` (the same kind):
    the old block's panels and every seam on them go, the new block's panels (fresh ids) and seams come, and the
    template's links of the slot sew its ports to the neighbours' (1:1).  One undo step.  -> {"panels": new names,
    "seams": seams added, "removed": seams removed}."""
    st = state(pattern)
    if st is None:
        raise ValueError("Swap Block: %s was not assembled from blocks" % pattern.path())
    if st["settings"].get("locked"):
        raise ValueError("Swap Block: the modular garment is locked (Edit Lock)")
    template = st["template"]
    new = load_block(path)
    _check_kind(template, slot, new, st["settings"])
    panels, nextid = gp.load(pattern)
    old = st["slots"].get(slot)
    gone = set(old["panels"]) if old else set()
    old_edges = {pt[3] for p in panels if p["name"] in gone for pt in p["pts"]}
    with hou.undos.group("Modular: Swap %s to %s" % (slot, new["name"])):
        removed = gp.drop_seams(sew, old_edges) if old_edges else 0
        panels = [p for p in panels if p["name"] not in gone]
        names, ports, seams, nextid = _place(panels, nextid, slot, new)
        gp.store(pattern, panels, nextid)
        ports_of = {s: {k: tuple(v) for k, v in d["ports"].items()} for s, d in st["slots"].items() if s != slot}
        ports_of[slot] = ports
        rows = [(r[1], r[3], r[4], r[0], r[2]) + tuple(r[5:]) for r in seams] + _links(template, slot, ports_of)
        added = gp.add_seams(sew, rows)
        if arranger is not None:
            import garment_arrange as ga
            for n in gone:
                i = ga.row_of(arranger, n)
                if i is not None:
                    arranger.parm("arrangements").removeMultiParmInstance(i - 1)
            _arrange(arranger, slot, new, names, template)
        _forget(sew, gone | set(names.values()))
        st["slots"][slot] = {"block": new["name"], "path": path, "panels": list(names.values()), "ports": ports}
        st["label"] = auto_name(template, {s: d["path"] for s, d in st["slots"].items()})
        _set_state(pattern, st)
    return {"panels": list(names.values()), "seams": added, "removed": removed}


def current_configuration(pattern):
    """The configuration the Garment Pattern holds now (to save with save_configuration)."""
    st = state(pattern)
    return configuration(st["template"], {s: d["path"] for s, d in st["slots"].items()}, st.get("label"))


def slot_panels(pattern, slot):
    return list(state(pattern)["slots"][slot]["panels"])


def edit_block(pattern, slot):
    """MD's Edit Blocks: the panels of every other slot frozen (kinematic in the solver, still colliding) and those of
    `slot` free; the next simulation moves the slot's block alone.  -> (free panels, frozen panels)."""
    import garment_layer as gl
    st = state(pattern)
    free = st["slots"][slot]["panels"]
    others = [n for s, d in st["slots"].items() if s != slot for n in d["panels"]]
    with hou.undos.group("Modular: Edit Block %s" % slot):
        if others:
            gl.set_frozen(pattern, others, True)
        gl.set_frozen(pattern, free, False)
    return free, others


def end_edit(pattern):
    """Every block's panels free again."""
    import garment_layer as gl
    st = state(pattern)
    names = [n for d in st["slots"].values() for n in d["panels"]]
    gl.set_frozen(pattern, names, False)
    return names


def set_settings(pattern, **values):
    """Modular settings (MD: Modular Library settings): locked (Edit Lock: no swapping), no_mix (Prevent Mixing:
    only blocks of the template)."""
    st = state(pattern)
    st["settings"].update({k: bool(v) for k, v in values.items() if k in ("locked", "no_mix")})
    _set_state(pattern, st)
    return st["settings"]


def show_sewing(pattern, sew, which="modular"):
    """Show Modular Sewing / Show Pattern Sewing (MD): the indices (from 0) of Garment Sew's seams that join two
    slots (modular) or lie inside one block (pattern)."""
    st = state(pattern)
    slot_of = {n: s for s, d in st["slots"].items() for n in d["panels"]}
    out = []
    for i, r in enumerate(gp.seam_rows(sew)):
        a, b = slot_of.get(r["panela"]), slot_of.get(r["panelb"])
        if a is None or b is None:
            continue
        if (a != b) == (which == "modular"):
            out.append(i)
    return out
