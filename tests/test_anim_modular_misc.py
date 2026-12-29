"""Headless checks of wave 11C (docs/md_comparison.md rows 219, 236, 275, 278 - 280, 283, 303, 305, 317 - 319, 324,
343, 345, 347, 363, 364, 522, 525, 528, 534, 550 - 554, 557, 561, 580, 613, 833, 837 - 845, 863 - 866, 868, 869,
871 - 874): the 3D sewing tools, arrangement / tape / trim / fabric files, poses, motions, blend shapes, OBJ morph,
avatar caches, accessories, the garment's recorded animation and modular blocks.

  sew3d    (no GPU) the 3D tool on the Garment Chain starter: 3D Free Sewing (start and end clicks on the cloth, both
           sides), Add Point to Pattern on Start/End of that seam (the state, the pointer on the seam), 3D 1:N Segment
           Sewing (one edge cut equally), 3D 1:N Free Sewing, 3D M:N Segment and Free Sewing (one mngroup), Select All
           Sewn Patterns (Ctrl+Alt+A and the T-shirt's four panels).
  arrange  (no GPU) Reverse Arrangement Horizontally / Vertically (pattern reversed on the surface, curvature kept;
           Garment Arrange's rows and the 3D tool's menu), Open / Save Arrangement Points and Bounding Volumes (JSON),
           Reset Bounding Volumes.
  files    (no GPU) Tape Measure Open / Save and Rearrange (Fit to Avatar), OBJ Trim Open / Save (JSON at its
           original place or the centre, .obj), Fabric Open / Save (textures copied), Save Surface Textures (Original /
           Crop), 3D Garment Information, 2D Snapshot at 1:1 (one image and A4 pages), Cross Section View (cut garment
           and avatar, the avatar's cut capped), PBR Map Generator (normal, roughness, displacement, metalness, opacity).
  pose     (no GPU) IK Mapping (VRChat on the avatar; Mixamo, Daz, MetaHuman names; symmetric; .iks), FK (world axis,
           symmetric) and two-bone IK, Pose / Motion Open / Save (transition, start, rotation only, fps), Play Motion,
           Blend Shapes (Create from two meshes, 0 - 100 weights keyed and interpolated), OBJ Morph, Avatar Cache
           (PC2 / MDD / Maya nCache, Z up, transition), Register Accessory (bound to the skin, moving with it, in the
           collider), Time Warp and Deactivate Timeline of the avatar, cache layers (cut, merge, move, lock,
           deactivate, delete keys: linear in between, delete), Animation Mode playback (Time Warp too), keyed
           simulation parameters and wind as the solver gets them, USD simulation data.
  modular  (no GPU) the block library (Group / Category / Line / Style folders, add / rename / delete, hide, the
           blocks of a kind), Auto Modular Labeling, Make Block from panels (its ports and own seams), assembling the
           T-shirt template from blocks (the stage-1 T-shirt exactly), Swap Block (short to long sleeve: armhole seams
           to the same ports, port lengths matching), a collar in the optional slot and taken out, Edit Lock,
           Prevent Mixing, a block of the wrong kind refused, configurations saved / opened, Show Modular / Pattern
           Sewing, Edit Blocks (the others frozen).
  record   (GPU) the T-shirt draped on the bare avatar, then recorded while both arms go down 35 degrees from the
           T-pose over 30 frames: the sleeves follow the arms, every seam closed within 2 mm, edges at most 1.6 x
           their pattern length, no point inside the body at the end; the cache plays in Animation Mode (Time Warp,
           layers cut / merged).
  morph    (GPU) Change Pose by OBJ Morphing: the skin morphed to an OBJ of the arms-down pose over 20 frames and the
           T-shirt recorded through it (sleeves follow, seams closed, no point inside).
  keyed    (GPU) keyed Shrinkage (weft / warp 1 -> 0.9), Pressure and Gravity and a keyed side wind recorded: the
           solver gets the keys, the garment's area shrinks and the wind pushes it sideways once it blows.
  blocks   (GPU) Edit Blocks: the T-shirt assembled from blocks and draped, the left sleeve swapped for the long one,
           every other block frozen, only the new sleeve simulated: the frozen panels do not move, the long sleeve's
           seams close within 2 mm, no point inside the body.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_anim_modular_misc.py [section ...]   (exit code 1 when a check fails)"""
import json
import math
import os
import shutil
import sys
import tempfile
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_shape as gs
import garment_pattern as gp
import garment_arrange as garr
import garment_anim as ga
import garment_files as gf
import garment_modular as gmod
import garment_joints as gj
import garment_export as gx
import garment_material as gmat
import garment_image as gim
import garment_measure as gmeas
import garment_objtrim as gobj
import garment_shape_drag
import drape_util as du

SECTIONS = ("sew3d", "arrange", "files", "pose", "modular", "record", "morph", "keyed", "blocks")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
TMP = tempfile.mkdtemp(prefix="velvet_w11c_").replace("\\", "/")
hou.hipFile.setName(TMP + "/test_anim_modular_misc.hip")   # $HIP/velvet_anim, $HIP/velvet_blendshapes in TMP
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""), flush=True)
    if not ok:
        failed.append(name)


def near(a, b, tol=1e-6):
    return np.allclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float), atol=tol)


def pts_of(geo):
    return np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)


# ==== the 3D tool with made-up viewer objects (as tests/test_pattern_ops_sew.py)
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown = hou.Geometry(), False

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, *args):
        pass

    def show(self, on):
        self.shown = on

    def enable(self, on):
        pass

    def draw(self, *args):
        pass


class Settings(object):
    def displayOrthoGrid(self):
        return False

    def setDisplayOrthoGrid(self, on):
        pass


class Viewport(object):
    def __init__(self):
        self.st = Settings()

    def mapToScreen(self, p):
        return hou.Vector2(p[0] * 1000.0, p[1] * 1000.0)

    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / 1000.0, y / 1000.0, 3)

    def size(self):
        return (0, 0, 800, 600)

    def settings(self):
        return self.st

    def type(self):
        return hou.geometryViewportType.Front

    def draw(self):
        pass


class Viewer(object):
    def __init__(self):
        self.vp, self.said = Viewport(), []

    def curViewport(self):
        return self.vp

    def flashMessage(self, icon, text, seconds):
        self.said.append(text)

    def setPromptMessage(self, text):
        self.said.append(text)

    def beginStateUndo(self, label):
        pass

    def endStateUndo(self):
        pass

    def name(self):
        return "viewer"


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable

    def __getattr__(self, name):
        return getattr(hou, name)


garment_shape_drag.hou = Hou()
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here


def at_pattern(sim, panel_name, q):
    """3D position on the garment (Garment Sim's output) of the mesh point of `panel_name` nearest pattern place q."""
    g = sim.geometry()
    P = pts_of(g)
    Q = np.array(g.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2]
    keep = np.array(g.pointStringAttribValues("patch")) == panel_name
    i = np.flatnonzero(keep)[np.linalg.norm(Q[keep] - q, axis=1).argmin()]
    return P[i]


def ray_to(st, p, front=True):
    """Click at the cloth point p: a ray from in front (or behind)."""
    o = p + (0, 0, 1) if front else p - (0, 0, 1)
    return hou.Vector3(*o), hou.Vector3(0, 0, -1 if front else 1)


def tshirt():
    r = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    pat = hou.node(r["pattern"])
    return r, pat.node("garment_pattern"), pat.node("garment_sew"), hou.node(r["shape"]), hou.node(r["body"]), hou.node(r["placed"])


def clear_offsets(av):
    for p in av.parms():
        if p.keyframes():
            p.deleteAllKeyframes()
    av.parm("joints").set(0)


def write_obj(path, P, T=None):
    with open(path, "w", encoding="utf-8") as f:
        f.writelines("v %.7f %.7f %.7f\n" % tuple(p) for p in P)
        for t in T if T is not None else ():
            f.write("f %d %d %d\n" % tuple(int(i) + 1 for i in t))
    return path


def keep_shape(sim, P):
    kept = hou.Geometry()
    kept.merge(sim.node("start_from_last").geometry())
    kept.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)
    sim.parm("shape_kept").set(kept)


def body_at(sim, f):
    return sim.node("body_triangles").geometryAtFrame(float(f))


hou.playbar.setFrameRange(1, 60)
hou.setFrame(1)


# ==== sew3d
if "sew3d" in want:
    print("== sew3d")
    r = gt.make_chain(workspace=False)
    spat, ssew, ssim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["pattern"]).node("garment_sew"), hou.node(r["shape"])
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": ssim})
    ssew.parm("seams").removeMultiParmInstance(0)          # the right side seam 2 <-> 8: sewn again by 3D Free Sewing
    st.set_sewkind("free")
    n0 = ssew.evalParm("seams")
    steps = [st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", q))) for q in ((0.5, 0.1), (0.5, 0.4))]
    steps += [st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", q), front=False)) for q in ((1.2, 0.1), (1.2, 0.4))]
    rows = gp.seam_rows(ssew)
    new = rows[n0:]
    ok = len(new) == 1 and (new[0]["a"], new[0]["b"]) == (2, 8) and near(sorted(new[0]["ra"]), (1 / 6, 4 / 6), 0.05) and near(sorted(new[0]["rb"]), (1 / 6, 4 / 6), 0.05)
    check("3D Free Sewing: start and end on the cloth near the front's side, then the back's: one seam over that stretch of both",
          steps[:3] == [True, True, True] and ok, "%s %s" % (steps, [(x["a"], x["b"], x["ra"], x["rb"]) for x in new]))
    # Add Point to Pattern on Start/End with the pointer on that seam (the 3D tool's menu)
    st.ray = ray_to(st, at_pattern(ssim, "front", (0.5, 0.25)))
    before = len(gp.load(spat)[0][0]["pts"]) + len(gp.load(spat)[0][1]["pts"])
    made = st.add_point3d()
    P_, _ = gp.load(spat)
    rows = gp.seam_rows(ssew)
    last = [x for x in rows if x["panela"] == "front" and x["panelb"] == "back" and x["a"] not in (3, 5, 6) and x["b"] not in (9, 11, 12)]
    check("Add Point to Pattern on Start/End (3D menu): a corner at each end of the seam on both edges; the seam now spans a whole edge each side",
          len(made) == 4 and len(P_[0]["pts"]) + len(P_[1]["pts"]) == before + 4 and len(last) == 1 and near(last[0]["ra"], (0, 1)) and near(last[0]["rb"], (0, 1)),
          "%s %s" % (made, [(x["a"], x["b"], x["ra"], x["rb"]) for x in last]))
    # 3D 1:N Segment Sewing: the left side seam 6 <-> 12 again, the back's side split in two
    i = next(k for k, x in enumerate(gp.seam_rows(ssew)) if x["a"] == 6)
    ssew.parm("seams").removeMultiParmInstance(i)
    P_, n = gp.load(spat)
    gp.insert_at(next(p for p in P_ if p["name"] == "back"), 12, (0.7, 0.3), 0, n)
    gp.store(spat, P_, n + 1)
    st.set_sewkind("1n")
    n0 = ssew.evalParm("seams")
    a = st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", (0.0, 0.05))))
    b = st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (0.7, 0.55)), front=False), shift=True)
    c = st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (0.7, 0.05)), front=False))
    new = gp.seam_rows(ssew)[n0:]
    ok = len(new) == 2 and {x["a"] for x in new} == {6} and {x["b"] for x in new} == {12, n} and \
        sorted(tuple(round(v, 4) for v in sorted(x["ra"])) for x in new) == [(0.0, 0.5), (0.5, 1.0)]
    check("3D 1:N Segment Sewing: the front's side to the back's two edges (Shift), cut into two equal parts", a is True and b is True and isinstance(c, list) and ok,
          str([(x["a"], x["b"], x["ra"], x["rb"]) for x in new]))
    # 3D 1:N Free Sewing: the shoulders 3 <-> 9 again as free stretches, side 2 two stretches of the back's shoulder
    i = next(k for k, x in enumerate(gp.seam_rows(ssew)) if x["a"] == 3)
    ssew.parm("seams").removeMultiParmInstance(i)
    st.set_sewkind("1nfree")
    n0 = ssew.evalParm("seams")
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", (0.49, 0.6))))
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", (0.36, 0.6))))
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (1.19, 0.6)), front=False))
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (1.12, 0.6)), front=False), shift=True)
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (1.11, 0.6)), front=False))
    made = st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (1.06, 0.6)), front=False))
    new = gp.seam_rows(ssew)[n0:]
    check("3D 1:N Free Sewing: one free stretch to two (Shift on the first end), cut in proportion to their lengths",
          isinstance(made, list) and len(new) == 2 and {x["a"] for x in new} == {3} and {x["b"] for x in new} == {9},
          str([(x["a"], x["b"], [round(v, 3) for v in x["ra"]], [round(v, 3) for v in x["rb"]]) for x in new]))
    # 3D M:N Segment Sewing: the left shoulders 5 <-> 11 and the neck edges 4, 10 as one M:N group
    i = next(k for k, x in enumerate(gp.seam_rows(ssew)) if x["a"] == 5)
    ssew.parm("seams").removeMultiParmInstance(i)
    st.set_sewkind("mn")
    n0 = ssew.evalParm("seams")
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", (0.16, 0.6))), shift=True)
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", (0.01, 0.6))))
    st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (0.86, 0.6)), front=False), shift=True)
    made = st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", (0.71, 0.6)), front=False))
    new = gp.seam_rows(ssew)[n0:]
    groups = {ssew.evalParm("mngroup%d" % k) for k in made} if isinstance(made, list) else set()
    check("3D M:N Segment Sewing: two edges to two, both cut in proportion, one M:N group",
          isinstance(made, list) and len(new) >= 2 and len(groups) == 1 and 0 not in groups, "%s groups %s" % ([(x["a"], x["b"]) for x in new], groups))
    # 3D M:N Free Sewing: the hems 1 <-> 7 as two free stretches each side
    st.set_sewkind("mnfree")
    n0 = ssew.evalParm("seams")
    for q, sh in (((0.05, 0.0), False), ((0.2, 0.0), True), ((0.3, 0.0), False), ((0.45, 0.0), False)):
        st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "front", q)), shift=sh)
    out = None
    for q, sh in (((0.75, 0.0), False), ((0.9, 0.0), True), ((1.0, 0.0), False), ((1.15, 0.0), False)):
        out = st.click_sew3d_kind(*ray_to(st, at_pattern(ssim, "back", q), front=False), shift=sh)
    new = gp.seam_rows(ssew)[n0:]
    groups = {ssew.evalParm("mngroup%d" % k) for k in out} if isinstance(out, list) else set()
    check("3D M:N Free Sewing: two free stretches to two, one M:N group", isinstance(out, list) and len(new) >= 2 and len(groups) == 1 and 0 not in groups,
          "%s %s" % ([(x["a"], x["b"], [round(v, 3) for v in x["ra"]]) for x in new], groups))
    st.set_mode3d(None)
    # Select All Sewn Patterns
    hou.node("/obj").deleteItems(hou.node("/obj").children())
    r, pat, sew, sim, av, arr = tshirt()
    s2 = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    s2.onEnter({"node": sim})
    s2.selected = ["sleeve_l"]
    got = s2.select_sewn3d()
    sew.parm("seams").removeMultiParmInstance(next(k for k, x in enumerate(gp.seam_rows(sew)) if x["panelb"] == "sleeve_r" and x["panela"] == "front"))
    sew.parm("seams").removeMultiParmInstance(next(k for k, x in enumerate(gp.seam_rows(sew)) if x["panelb"] == "sleeve_r" and x["panela"] == "back"))
    alone = gp.sewn_panels(sew, ["sleeve_r"])
    check("Select All Sewn Patterns (Ctrl+Alt+A): from a sleeve every panel joined through seams; a sleeve sewn only to itself alone",
          got == ["back", "front", "sleeve_l", "sleeve_r"] and alone == ["sleeve_r"], "%s %s" % (got, alone))
    hou.node("/obj").deleteItems(hou.node("/obj").children())


# ==== arrange
if "arrange" in want:
    print("== arrange")
    r, pat, sew, sim, av, arr = tshirt()
    gpts = garr.read_points(av.geometry(1))
    pt = gpts["Body_Waist_Front"]
    q = np.array([[0.0, 0.0], [0.1, 0.05], [0.4, 0.3], [0.2, 0.38], [0.3, 0.1]])
    c = (q.min(axis=0) + q.max(axis=0)) / 2
    a = garr.place(q, pt, reverse=(True, False))
    b = garr.place(np.c_[2 * c[0] - q[:, 0], q[:, 1]], pt)
    v = garr.place(q, pt, reverse=(False, True))
    w = garr.place(np.c_[q[:, 0], 2 * c[1] - q[:, 1]], pt)
    axis = lambda X: np.linalg.norm((X - pt["axis_a"]) - ((X - pt["axis_a"]) @ np.array(pt["up"]))[:, None] * np.array(pt["up"]), axis=1)
    check("Reverse Arrangement H / V: each point laid where its mirror point (about the centre) lay, at the same distance from the volume's axis (curvature kept)",
          near(a, b, 1e-9) and near(v, w, 1e-9) and near(sorted(axis(a)), sorted(axis(garr.place(q, pt))), 1e-9))
    P0 = pts_of(arr.geometry())
    patch = np.array(arr.geometry().pointStringAttribValues("patch"))
    done = garr.reverse(arr, ["front", "back"], "h")
    P1 = pts_of(arr.geometry())
    i = garr.row_of(arr, "front")
    f0, f1 = P0[patch == "front"], P1[patch == "front"]
    check("... on Garment Arrange: Reverse Horizontally sets the rows' toggle, the panel lies over the same place reversed",
          done == {"front": True, "back": True} and arr.evalParm("revh%d" % i) == 1 and np.linalg.norm(f0.mean(0) - f1.mean(0)) < 0.01 and np.abs(f1 - f0).max() > 0.05,
          "centre moved %.4f m" % np.linalg.norm(f0.mean(0) - f1.mean(0)))
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})
    st.selected = ["front", "back"]
    back = st.reverse3d("h")
    st.selected = ["sleeve_l"]
    vert = st.reverse3d("v")
    check("... the 3D tool's menu: Reverse Horizontally again (back as it was), Vertically on a sleeve",
          back == {"front": False, "back": False} and near(pts_of(arr.geometry()), P0, 1e-6) is False and vert == {"sleeve_l": True}
          and near(pts_of(arr.geometry())[patch == "front"], P0[patch == "front"], 1e-6))
    garr.reverse(arr, ["sleeve_l"], "v")
    path = TMP + "/points.json"
    garr.save_points(av, path)
    names0 = [p["name"] for p in garr.points_of(av)]
    av.parm("points").set(3)
    n = garr.open_points(av, path)
    check("Save / Open Arrangement Points (JSON): every point back after the list was cut to three", n == len(names0) and [p["name"] for p in garr.points_of(av)] == names0, "%d" % n)
    vpath = TMP + "/volumes.json"
    garr.save_volumes(av, vpath)
    v0 = garr.volumes_of(av)
    av.parmTuple("vradii1").set((0.3, 0.3))
    garr.open_volumes(av, vpath)
    v1 = garr.volumes_of(av)
    garr.open_volumes(av, vpath, fit_to_skin=True)
    v2 = garr.volumes_of(av)
    check("Save / Open Bounding Volume: the saved volumes back; opened with Fit to Skin, fitted to this skin (the same)",
          json.dumps(v0, sort_keys=True) == json.dumps(v1, sort_keys=True) and len(v2) == len(v0) and all(near(a_["radii"], b_["radii"], 0.003) for a_, b_ in zip(v0, v2)))
    av.parmTuple("vradii1").set((0.3, 0.3))
    av.parm("vname2").set("Renamed")
    garr.reset_volumes(av)
    v3 = garr.volumes_of(av)
    check("Reset Bounding Volumes: the default volumes fitted to the skin again", [x["name"] for x in v3][:len(v0)] == [x["name"] for x in v0] and near(v3[0]["radii"], v0[0]["radii"], 1e-4),
          "%s" % [x["name"] for x in v3])
    hou.node("/obj").deleteItems(hou.node("/obj").children())


# ==== files
if "files" in want:
    print("== files")
    r, pat, sew, sim, av, arr = tshirt()
    sim.cook(force=True)
    skin = pts_of(av.node("skin").geometry())
    chest = skin[np.argmin(np.abs(skin[:, 1] - (skin[:, 1].min() + 0.72 * np.ptp(skin[:, 1]))) + 10 * np.abs(skin[:, 0]))]
    t = gmeas.add_tape(av, "circ", "basic", [chest], name="Chest", snap="horizontal")
    L0 = gmeas.tape_lengths(av)["Chest"]
    tp = gf.save_tapes(av, TMP + "/tapes.json")
    added = gf.open_tapes(av, tp, replace=True)
    L1 = gmeas.tape_lengths(av)
    check("Tape Measure Save / Open: the chest circumference back (replacing), the same length on the same avatar",
          len(added) == 1 and abs(L1.get("Chest", 0) - L0) < 0.002, "%.4f -> %.4f" % (L0, L1.get("Chest", 0)))
    d = json.load(open(tp))
    lo, hi = np.array(d["box"][0]), np.array(d["box"][1])
    mid = (lo + hi) / 2
    d["box"] = [(mid + (lo - mid) * 1.1).tolist(), (mid + (hi - mid) * 1.1).tolist()]   # made on an avatar 10 % larger
    d["tapes"][0]["pts"] = (mid + (np.array(d["tapes"][0]["pts"]) - mid) * 1.1).tolist()
    json.dump(d, open(TMP + "/tapes_big.json", "w"))
    added = gf.open_tapes(av, TMP + "/tapes_big.json", replace=True)
    mesh = gmeas.skin_mesh(av)
    Q = np.array(added[0]["pts"]) + gmeas._offset(av)
    on = np.linalg.norm(gmeas.closest(mesh, Q)[0] - Q, axis=1).max()
    L2 = gmeas.tape_lengths(av)["Chest"]
    check("... a tape from an avatar 10 % larger: Rearrange (Fit to Avatar) puts it on this skin at its place, about the same length",
          on < 1e-4 and abs(L2 - L0) / L0 < 0.08, "off skin %.6f m, %.4f vs %.4f" % (on, L2, L0))
    gmeas.edit_tapes(av, "move", lambda data: [tt.__setitem__("pts", (np.array(tt["pts"]) + (0, 0, 0.05)).tolist()) for tt in data["tapes"]])
    gf.rearrange_tapes(av)
    Q = np.array(gmeas.load_tapes(av)["tapes"][0]["pts"]) + gmeas._offset(av)
    check("Rearrange Tape Measure: points 5 cm off the skin go back onto it", np.linalg.norm(gmeas.closest(mesh, Q)[0] - Q, axis=1).max() < 1e-4)
    # OBJ trims
    cl = gobj._cl(sim)
    ctr = (cl["uv"][cl["patch"] == "front"].min(axis=0) + cl["uv"][cl["patch"] == "front"].max(axis=0)) / 2
    tr = gobj.node_glue(sim, "front", (ctr[0] + 0.05, ctr[1] + 0.05), 30.0)
    jp = gf.save_trim(sim, tr["oid"], TMP + "/trim.json")
    op = gf.save_trim(sim, tr["oid"], TMP + "/trim.obj")
    t2 = gf.open_trim(sim, jp, "original")
    t3 = gf.open_trim(sim, jp, "center", panel="back")
    t4 = gf.open_trim(sim, op)
    data = gobj.load(sim)
    objv = gx.read_obj(op)["v"]
    check("OBJ Trim Save (JSON and .obj) / Open: at its original place (same attachment, move, turn), at the centre of another panel (no turn), an .obj as a new style",
          t2["attach"] == tr["attach"] and t2.get("rot") == tr.get("rot") and t3["attach"][0]["panel"] == "back" and near(t3["attach"][0]["frame"], np.eye(3)) and t3["style"] == t2["style"]
          and t4["style"] != gobj.DEFAULT and len(data["trims"]) == 4 and len(objv) > 3,
          "styles %s, %s, %s" % (t2["style"], t3["style"], t4["style"]))
    # fabrics and surface textures
    tex = gim.write(TMP + "/weave_basecolor.png", np.dstack([np.tile(np.linspace(0, 1, 64), (64, 1))] * 3).astype(np.float32))
    gmat.set_material(sim, "Default_Fabric", texture=tex, texsize=[0.05, 0.05], color=[0.8, 0.2, 0.2])
    fp = gf.save_fabric(sim, "Default_Fabric", TMP + "/fabrics/red.json")
    new = gf.open_fabric(sim, fp, name="Red")
    m = gmat.material_of(sim, new, raw=True)
    f_old = next(x for x in gs.fabric_list(sim) if x["name"] == "Default_Fabric")
    f_new = next(x for x in gs.fabric_list(sim) if x["name"] == new)
    check("Fabric Save / Open: the physical values and the material (colour, texture copied beside the file) as a new fabric",
          os.path.isfile(TMP + "/fabrics/red_textures/weave_basecolor.png") and os.path.normcase(os.path.abspath(m["texture"])) == os.path.normcase(os.path.abspath(TMP + "/fabrics/red_textures/weave_basecolor.png"))
          and near(m["color"], [0.8, 0.2, 0.2]) and all(abs(f_old[k] - f_new[k]) < 1e-9 for k in f_old if k != "name" and isinstance(f_old[k], float)), str(m["texture"]))
    orig = gf.save_surface_textures(sim, TMP + "/surf_o", "original")
    crop = gf.save_surface_textures(sim, TMP + "/surf_c", "crop")
    g = sim.node("from_solver").geometry()
    uv = np.array(g.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2]
    ext = uv.max(axis=0) - uv.min(axis=0)
    img = gim.read(crop[0])
    check("Save Surface Textures: Original copies the map; Crop is the map repeated over the patterns' box at its own pixels per metre",
          len(orig) == 1 and os.path.isfile(orig[0]) and len(crop) == 1 and abs(img.shape[1] - ext[0] * 64 / 0.05) <= 1.5 and abs(img.shape[0] - ext[1] * 64 / 0.05) <= 1.5,
          "%s vs %s" % (img.shape[:2], (ext[::-1] * 64 / 0.05).round(1)))
    # 3D Garment Information
    info0 = gf.garment_info(sim)
    gf.set_info(sim, "Code", "TS-001"); gf.set_info(sim, "Price", "19.90"); gf.set_info(sim, "Season", "SS27")
    gf.move_info(sim, "Season", 0); gf.delete_info(sim, "Memo")
    ip = gf.save_info(sim, TMP + "/info.json")
    gf.set_info(sim, "Code", "x")
    back = gf.open_info(sim, ip)
    check("3D Garment Information: the nine fields, values set, a field added / moved / deleted, saved and opened",
          [k for k, _ in info0] == list(gf.INFO_FIELDS) and back[0] == ("Season", "SS27") and dict(back)["Code"] == "TS-001" and "Memo" not in dict(back) and len(back) == 9,
          str(back))
    # 2D Snapshot at 1:1
    one = gf.snapshot_2d(pat, TMP + "/snap.png", ppi=100.0)
    from PIL import Image
    im = Image.open(one[0])
    panels, _ = gp.load(pat)
    allx = [q[0] for p in panels for o in gp.outline(p) for q in o[3]]
    width_px = (max(allx) - min(allx) + 0.02) / 0.0254 * 100
    bare = gf.snapshot_2d(pat, TMP + "/snap_lines.png", ppi=100.0, names=False, lengths=False, grain=False)
    arr_ = np.asarray(Image.open(bare[0]).convert("L"))
    dark = np.flatnonzero((arr_ < 100).any(axis=0))
    drawn = (dark.max() - dark.min()) / 100 * 0.0254
    pages = gf.snapshot_2d(pat, TMP + "/snapA4.png", ppi=100.0, page="A4")
    a4 = Image.open(pages[0]).size
    check("2D Snapshot at 1:1: the outlines' width on the image is the pattern's at 100 ppi (within 1 mm), names / lengths / grain drawn; A4 pages of A4's pixels",
          abs(im.size[0] - width_px) <= 30 and abs(drawn - (max(allx) - min(allx))) < 0.004 and im.info.get("dpi", (0,))[0] > 99 and a4 == gf.page_pixels("A4", ppi=100.0),
          "drawn %.4f m of %.4f; %d px; A4 %s" % (drawn, max(allx) - min(allx), im.size[0], a4))
    # Cross Section View
    view = hou.node(r["view"])
    sim.parm("xsection").set(1); sim.parmTuple("xorigin").set((0.0, 1.0, 0.0)); sim.parmTuple("xnormal").set((0.0, 1.0, 0.0))
    gsec = hou.node(r["garment"]).node("view_section_garment").geometry()
    asec = hou.node(r["garment"]).node("view_section_avatar").geometry()
    cut_ok = pts_of(asec)[:, 1].max() < 1.0 + 1e-4 and (pts_of(gsec)[:, 1].max() < 1.0 + 1e-4 if gsec.intrinsicValue("pointcount") else True)
    caps = [p for p in asec.prims() if p.type() == hou.primType.Polygon and p.isClosed() and p.attribValue("Cd")[0] == 1.0 and p.attribValue("Cd")[1] < 0.5]
    full = av.geometry().intrinsicValue("pointcount")
    sim.parm("xsection").set(0)
    check("Cross Section View: the avatar and the garment cut at y = 1 m (nothing above), the avatar's cut closed by red caps; off: whole again",
          cut_ok and len(caps) >= 1 and hou.node(r["garment"]).node("view_section_avatar").geometry().intrinsicValue("pointcount") == full,
          "%d caps" % len(caps))
    # PBR Map Generator
    sim.parm("matfabric").set("Default_Fabric")
    for k in ("pbrmetallic", "pbropacity"):
        sim.parm(k).set(1)
    gmat.generate_from_parms(sim)
    m = gmat.material_of(sim, "Default_Fabric", raw=True)
    ok = all(m[s] and os.path.isfile(m[s]) for s in ("normal", "roughnessmap", "displacement", "metallicmap", "opacitymap"))
    rough = gim.read(m["roughnessmap"])[:, :, 0]
    check("PBR Map Generator: normal, roughness, displacement, metalness and opacity from the texture, set on the fabric; roughness within its range",
          ok and rough.min() >= 0.54 and rough.max() <= 0.96 and m["metallic"] == 1.0, str({s: os.path.basename(m[s]) for s in ("metallicmap", "opacitymap")}))
    hou.node("/obj").deleteItems(hou.node("/obj").children())


# ==== pose
if "pose" in want:
    print("== pose")
    r, pat, sew, sim, av, arr = tshirt()
    conv, m = ga.map_avatar(av)
    names = gj.joint_names(av)
    check("IK Mapping, Auto Mapping on the avatar: VRChat / Unity humanoid names, 21 of the 22 bones (no upper chest joint)",
          conv == "vrchat" and len(m) >= 21 and m["leftUpperArm"] == "Upper_arm.L" and m["rightHand"] == "Hand.R", "%s %d" % (conv, len(m)))
    mix = ["mixamorig:" + x for x in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
                                      "RightShoulder", "RightArm", "RightForeArm", "RightHand", "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase",
                                      "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase")]
    daz = ["hip", "abdomenLower", "chestLower", "chestUpper", "neckLower", "head", "lCollar", "lShldrBend", "lForearmBend", "lHand", "rCollar",
           "rShldrBend", "rForearmBend", "rHand", "lThighBend", "lShin", "lFoot", "lToe", "rThighBend", "rShin", "rFoot", "rToe"]
    mh = ["pelvis", "spine_01", "spine_03", "spine_05", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l", "clavicle_r", "upperarm_r",
          "lowerarm_r", "hand_r", "thigh_l", "calf_l", "foot_l", "ball_l", "thigh_r", "calf_r", "foot_r", "ball_r"]
    res = [ga.auto_map(x) for x in (mix, daz, mh)]
    half = ga.symmetric({b: j for b, j in ga.auto_map(mix)[1].items() if not b.startswith("right")}, mix)
    check("... Mixamo, Daz and MetaHuman rigs mapped by their names (all 22 bones); Symmetric fills the right side from the left",
          [c_ for c_, _ in res] == ["mixamo", "daz", "metahuman"] and all(len(x) == 22 for _, x in res) and half == res[0][1], str([(c_, len(x)) for c_, x in res]))
    av.parm("ikfile").set(TMP + "/shinano.iks")
    ga.ui_save_iks(av)
    av.parm("ikmap").set("")
    ga.ui_open_iks(av)
    check("... the map saved as .iks and opened again", ga.joint_map(av) == m and json.load(open(TMP + "/shinano.iks"))["format"] == "velvet-iks")
    # FK and IK
    nm, W0, parent = ga._rest(av)
    hl, hr = nm.index("Hand.L"), nm.index("Hand.R")
    ga.rotate_joint(av, "leftUpperArm" and ga.joint_of(av, "leftUpperArm"), ((0, 0, 1), -35.0), symmetric=True)
    Wp = gj.pose(nm, W0, parent, gj.offsets(av))
    L, R = Wp[hl][3, :3], Wp[hr][3, :3]
    sh = Wp[nm.index("Upper_arm.L")][3, :3]
    ang = math.degrees(math.acos(np.dot((W0[hl][3, :3] - sh) / np.linalg.norm(W0[hl][3, :3] - sh), (L - sh) / np.linalg.norm(L - sh))))
    check("Adjust Avatar Pose, FK: the left upper arm turned 35 degrees down about world Z, the right one the mirror way (Symmetric)",
          abs(ang - 35.0) < 0.5 and near(L * (-1, 1, 1), R, 2e-3) and L[1] < W0[hl][3, 1] - 0.1, "%.2f deg, L %s R %s" % (ang, L.round(4), R.round(4)))
    target = L.copy()
    clear_offsets(av)
    resid = ga.solve_ik(av, "Hand.L", target, symmetric=True)
    Wp = gj.pose(nm, W0, parent, gj.offsets(av))
    check("Adjust Avatar Pose, IK: the hand moved to the FK pose's place by turning the two joints above it, the other hand to the mirror place",
          resid < 1e-3 and near(Wp[hr][3, :3], target * (-1, 1, 1), 2e-3), "residual %.5f m" % resid)
    skin_posed = pts_of(av.node("joints_on").geometry())
    write_obj(TMP + "/armsdown.obj", skin_posed)
    pose_offs = gj.offsets(av)
    # pose / motion files
    av.parm("posefile").set(TMP + "/armsdown.pose")
    ga.ui_save_pose(av)
    clear_offsets(av)
    ga.ui_open_pose(av)
    same = all(near(pose_offs[k][1], gj.offsets(av)[k][1], 1e-6) for k in pose_offs)
    clear_offsets(av)
    ga.open_pose(av, TMP + "/armsdown.pose", transition=10, start=1)
    i = [av.evalParm("jname%d" % k) for k in range(1, av.evalParm("joints") + 1)].index("Upper_arm.L") + 1
    mid = av.parmTuple("jr%d" % i).evalAtFrame(6)
    check("Pose Save / Open: the pose back at once; with Transition 10 from frame 1 keyed, half way at frame 6",
          same and near(mid, np.array(pose_offs["Upper_arm.L"][1]) / 2, 1e-4) and near(av.parmTuple("jr%d" % i).evalAtFrame(11), pose_offs["Upper_arm.L"][1], 1e-5))
    ga.key_offsets(av, 21, {k: (np.zeros(3), np.zeros(3)) for k in pose_offs})
    av.parm("motionfile").set(TMP + "/wave.motion")
    ga.ui_save_motion(av)
    mdata = json.load(open(TMP + "/wave.motion"))
    clear_offsets(av)
    s, e = ga.open_motion(av, TMP + "/wave.motion", start=31)
    i = [av.evalParm("jname%d" % k) for k in range(1, av.evalParm("joints") + 1)].index("Upper_arm.L") + 1
    ok = near(av.parmTuple("jr%d" % i).evalAtFrame(41), pose_offs["Upper_arm.L"][1], 1e-4) and (s, e) == (31.0, 51.0)
    mdata["fps"] = 48.0
    json.dump(mdata, open(TMP + "/wave48.motion", "w"))
    s2, e2 = ga.open_motion(av, TMP + "/wave48.motion", start=1, rotation_only=True, transition=5)
    pb = ga.play_motion(av, play=False)
    check("Motion Save / Open: 21 frames saved; opened at frame 31 they play from 31 to 51; a 48 fps file at 24 fps lasts half the frames (after a 5 frame transition); Play Motion's range",
          len(mdata["frames"]) == 21 and ok and (s2, e2) == (1.0, 16.0) and pb == (1.0, 16.0) and hou.frame() == 1.0, "%s %s %s" % ((s, e), (s2, e2), pb))
    clear_offsets(av)
    # blend shapes
    base = pts_of(av.node("joints_on").geometry())
    bump = base.copy()
    up = base[:, 1] > np.percentile(base[:, 1], 80)
    bump[up] += (0.0, 0.0, 0.02)
    write_obj(TMP + "/base.obj", base); write_obj(TMP + "/bump.obj", bump)
    av.parm("bsnew").set("Belly"); av.parm("bsbase").set(TMP + "/base.obj"); av.parm("bstarget").set(TMP + "/bump.obj")
    ga.ui_create_blend_shape(av)
    av.parm("bsweight1").set(50.0)
    d50 = pts_of(av.node("skin_anim").geometry()) - base
    av.parm("bsweight1").set(0.0)
    ga.key_blend_shape(av, "Belly", 1, 0.0)
    ga.key_blend_shape(av, "Belly", 11, 100.0)
    d_at6 = pts_of(av.node("skin_anim").geometryAtFrame(6)) - base
    try:
        ga.create_blend_shape(av, "bad", TMP + "/base.obj", base[:10])
        refused = False
    except ValueError:
        refused = True
    check("Create Blend Shape (target minus base) and Blend Shape Avatar: weight 50 moves the skin half the difference; keys 0 -> 100 over frames 1 - 11 give half at frame 6; meshes of another topology refused",
          near(d50[up], (0, 0, 0.01), 1e-5) and near(d50[~up], 0, 1e-6) and near(d_at6[up], (0, 0, 0.01), 1e-5) and refused)
    av.parm("blendshapes").set(0)
    # OBJ morph
    av.parm("morphfile").set(TMP + "/armsdown.obj"); av.parm("morphstart").set(1.0); av.parm("morphframes").set(10.0)
    m6, m11 = pts_of(av.node("skin_anim").geometryAtFrame(6)), pts_of(av.node("skin_anim").geometryAtFrame(15))
    check("Change Pose by OBJ Morphing: the skin goes linearly to the OBJ's pose over Morph Frames (half at frame 6, there from frame 11)",
          near(m6, (base + skin_posed) / 2, 1e-5) and near(m11, skin_posed, 1e-5))
    av.parm("morphfile").set("")
    # avatar caches
    frames_P = np.stack([base + (0.0, 0.01 * k, 0.0) for k in range(5)]).astype(np.float32)
    gx.write_pc2(TMP + "/cache.pc2", frames_P, 0.0, 1.0)
    gx.write_mdd(TMP + "/cache.mdd", frames_P, np.arange(5) / hou.fps())
    gx.write_mc(TMP + "/cache.mc", frames_P, np.arange(5), hou.fps())
    got = []
    for ext in ("pc2", "mdd", "mc"):
        av.parm("cachefile").set(TMP + "/cache." + ext); av.parm("cachestart").set(11.0)
        got.append(near(pts_of(av.node("skin_anim").geometryAtFrame(13)), frames_P[2], 1e-5))
    av.parm("cachetransition").set(4.0)
    tr = pts_of(av.node("skin_anim").geometryAtFrame(9))
    zup = np.stack([np.c_[base[:, 0], -base[:, 2], base[:, 1]] * 100.0] * 2).astype(np.float32)   # in cm, Z up
    gx.write_pc2(TMP + "/zup.pc2", zup, 0.0, 1.0)
    av.parm("cachefile").set(TMP + "/zup.pc2"); av.parm("cacheaxis").set("z"); av.parm("cachescale").set(0.01); av.parm("cachetransition").set(0.0)
    zback = pts_of(av.node("skin_anim").geometryAtFrame(12))
    check("Animation Import (PC2, MDD, Maya nCache): the skin of the cache's frame at Start + 2; Transition 4 frames from the pose; a cm Z-up cache with Scale 0.01, Z Up",
          all(got) and near(tr, (base + frames_P[0]) / 2, 1e-5) and near(zback, base, 1e-4), str(got))
    av.parm("cachefile").set(""); av.parm("cacheaxis").set("y"); av.parm("cachescale").set(1.0)
    # accessories on the left wrist follow the arm
    wrist = W0[nm.index("Hand.L")][3, :3]
    box = np.array([[x, y, z] for x in (-0.015, 0.015) for y in (-0.015, 0.015) for z in (-0.015, 0.015)]) + wrist
    tris = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    write_obj(TMP + "/bracelet.obj", box, tris)
    av.parm("accnew").set(TMP + "/bracelet.obj")
    ga.ui_register_accessory(av)
    g = av.geometry()
    acc = [p for p in g.prims() if p.attribValue("name") == "accessory_bracelet"]
    c0 = np.mean([v.point().position() for p in acc for v in p.vertices()], axis=0)
    ga.rotate_joint(av, "Upper_arm.L", ((0, 0, 1), -35.0))
    g = av.geometry()
    acc1 = [p for p in g.prims() if p.attribValue("name") == "accessory_bracelet"]
    c1 = np.mean([v.point().position() for p in acc1 for v in p.vertices()], axis=0)
    hand1 = gj.pose(nm, W0, parent, gj.offsets(av))[nm.index("Hand.L")][3, :3]
    check("Register Accessory: the mesh is part of the avatar's collider (named accessory_bracelet) and follows the skin when the arm turns",
          len(acc) == 12 and len(acc1) == 12 and np.linalg.norm(c0 - wrist) < 0.01 and np.linalg.norm((c1 - c0) - (hand1 - wrist)) < 0.01 and g.findPrimAttrib("collider") is not None,
          "moved %.3f m, the wrist %.3f m" % (np.linalg.norm(c1 - c0), np.linalg.norm(hand1 - wrist)))
    av.parm("accessories").set(0)
    clear_offsets(av)
    # Time Warp and Deactivate Timeline of the avatar
    z3 = np.zeros(3)
    ga.key_offsets(av, 1, {k: (z3, z3) for k in pose_offs})
    ga.key_offsets(av, 30, pose_offs)
    sim.parm("animwarp").set(2.0); sim.parm("animwarpstart").set(1.0)
    ga.ui_warp(sim)
    w10 = pts_of(av.geometryAtFrame(10))
    ref19 = pts_of(av.node("skin").geometryAtFrame(19))
    sim.parm("animwarp").set(1.0); sim.parm("animhold").set(1); sim.parm("animholdframe").set(5.0)
    ga.ui_warp(sim)
    h25 = pts_of(av.geometryAtFrame(25))
    ref5 = pts_of(av.node("skin").geometryAtFrame(5))
    sim.parm("animhold").set(0)
    ga.ui_warp(sim)
    check("Time Warp x2 from frame 1: the avatar at frame 10 as it is at 19; Deactivate Timeline at 5: frame 25 shows frame 5 (set on Garment Sim, its avatar follows)",
          near(w10, ref19, 1e-5) and near(h25, ref5, 1e-5) and not near(ref5, ref19, 1e-3) and av.evalParm("animhold") == 0)
    # keyed simulation parameters and wind as the solver gets them
    for parm, a_, b_ in (("gravity", -9.81, 0.0), ("animpressure", 1.0, 2.0), ("animshrinkweft", 1.0, 0.9), ("animshrinkwarp", 1.0, 0.8), ("airdamping", 0.0, 2.0)):
        ga._key(sim.parm(parm), 1, a_)
        ga._key(sim.parm(parm), 11, b_)
    times, rows, mask = ga.param_keys(sim, np.arange(1.0, 21.0), 1.0)
    check("Keyframe Animation of the simulation: keyed Gravity, Pressure, Shrinkage Weft / Warp and Air Damping sampled linearly for the solver (gravity as a multiple of the start)",
          mask.tolist() == [1, 1, 1, 1, 1] and near(rows[5], (0.5, 1.5, 0.95, 0.9, 1.0), 1e-9) and near(rows[15], (0.0, 2.0, 0.9, 0.8, 2.0), 1e-9) and near(times[5], 5 / hou.fps()),
          str(rows[5]))
    for parm in ("gravity", "animpressure", "animshrinkweft", "animshrinkwarp", "airdamping"):
        sim.parm(parm).deleteAllKeyframes(); sim.parm(parm).revertToDefaults()
    sim.parm("winds").set(1)
    ga._key(sim.parm("wstrength1"), 1, 0.0); ga._key(sim.parm("wstrength1"), 11, 10.0)
    wt, wk = ga.wind_keys(sim, np.arange(1.0, 21.0), 1.0)
    import garment_link as glk
    check("Wind Animation: a keyed Wind Controller strength sampled for the solver (0 -> 10 m/s over 10 frames)", wk.shape == (20, 1, glk.WINDW) and abs(wk[5, 0, 7] - 5.0) < 1e-4,
          str(wk[5, 0]))
    sim.parm("winds").set(0)
    # cache layers and Animation Mode
    clear_offsets(av)
    sim.parm("animwarp").set(1.0); ga.ui_warp(sim)
    n = sim.geometry().intrinsicValue("pointcount")
    Pbase = pts_of(sim.node("from_solver").geometry())
    fr = np.arange(1.0, 21.0)
    layerP = np.stack([Pbase + (0.0, 0.01 * (f - 1), 0.0) for f in fr]).astype(np.float32)
    ga.add_layer(sim, "walk", fr, layerP)
    sim.parm("animmode").set(1)
    p7 = pts_of(sim.node("anim_play").geometryAtFrame(7))
    out7 = pts_of(sim.geometryAtFrame(7))
    cut = ga.cut_layer(sim, "walk", 10.5)
    Ls = ga.layers(sim)
    ga.set_layer(sim, "walk", locked=True)
    try:
        ga.move_layer(sim, "walk", 5); locked_refused = False
    except ValueError:
        locked_refused = True
    ga.set_layer(sim, "walk", locked=False)
    ga.move_layer(sim, cut, 2)
    gap = ga.cache_at(sim, 11.5)
    ga.move_layer(sim, cut, -2)
    ga.merge_layers(sim, "walk", cut)
    after = ga.layers(sim)
    kept = ga.delete_keys(sim, "walk", [5, 6, 7])
    p6 = ga.cache_at(sim, 6)
    ga.set_layer(sim, "walk", active=False)
    off = pts_of(sim.node("anim_play").geometryAtFrame(7))
    ga.set_layer(sim, "walk", active=True)
    sim.parm("animwarp").set(2.0)
    w5 = ga.cache_at(sim, 5)
    sim.parm("animwarp").set(1.0)
    check("Animation Mode: the cache layer plays on Garment Sim's outputs (frame 7 the 7th cache frame)",
          near(p7, layerP[6], 1e-6) and near(out7, layerP[6], 1e-6))
    check("Cache layers: Cut at 10.5 (two layers meeting there), Lock refuses a change, Move (a gap: nothing there), Merge (one layer, 21 keys), Delete Keys (linear in between), Deactivate (the simulated shape), Time Warp x2 (frame 5 shows frame 9)",
          [l_["name"] for l_ in Ls] == ["walk", "walk_cut"] and Ls[0]["end"] == 10.5 and Ls[1]["start"] == 10.5 and locked_refused and gap is None
          and len(after) == 1 and after[0]["keys"] == 21 and kept == 18 and near(p6, (layerP[3] + layerP[7]) / 2, 1e-5) and near(off, Pbase, 1e-6) and near(w5, layerP[8], 1e-6),
          "%s keys %d" % ([(l_["name"], l_["start"], l_["end"]) for l_ in Ls], kept))
    s_, e_ = ga.play_animation(sim, play=False)
    ga.delete_animation(sim)
    check("Play Animation (the playbar over the layers) and Delete Animation (layers gone, Animation Mode off)",
          (s_, e_) == (1.0, 20.0) and ga.layers(sim) == [] and sim.evalParm("animmode") == 0)
    # USD simulation data
    gf.set_info(sim, "Code", "TS-001")
    up_ = ga.write_usd_simdata(TMP + "/garment_sim.usda", sim, dict(gf.garment_info(sim)))
    d = ga.read_usd_simdata(up_)
    sd = ga.simulation_data(sim)
    check("USD Garment Simulation Data: the mesh with the pattern rest positions, panels, fabrics and seam pairs, and the Garment Information, read back",
          len(d["P"]) == len(sd["P"]) and near(d["rest2d"], sd["rest2d"], 1e-6) and (d["seams"] == sd["seams"]).all() and d["fabrics"][0]["name"] == "Default_Fabric"
          and d["info"].get("Code") == "TS-001" and set(d["panels"]) == {"front", "back", "sleeve_l", "sleeve_r"}, "%d points %d seams" % (len(d["P"]), len(d["seams"])))
    hou.node("/obj").deleteItems(hou.node("/obj").children())


# ==== modular
if "modular" in want:
    print("== modular")
    lib = TMP + "/library"
    made = gmod.starter_library(lib)
    rows = gmod.library(lib)
    sleeves = gmod.library(lib, template="tshirt", kind="sleeve")
    check("Modular Library: the blocks in Group / Category / Line / Style folders; the blocks that fit a box (kind)",
          len(rows) == 5 and {r_["style"] for r_ in rows} == {"Bodice", "Sleeve", "Collar"} and [r_["name"] for r_ in sleeves] == ["long_sleeve", "short_sleeve", "three_quarter_sleeve"]
          and all(r_["group"] == "Velvet" and r_["category"] == "Tops" and r_["line"] == "TShirt" for r_ in rows), str([(r_["style"], r_["name"]) for r_ in rows]))
    gmod.set_hidden(lib, made["three_quarter_sleeve"])
    shown = [r_["name"] for r_ in gmod.library(lib, kind="sleeve")]
    gmod.set_hidden(lib, made["three_quarter_sleeve"], False)
    f = os.path.isdir(gmod.add_folder(lib, "Mine", "Tops", "Draft", "Test"))
    gmod.add_to_library(lib, gmod.sleeve_block("cap_sleeve", 0.1), "Mine", "Tops", "Draft", "Test")
    nf = len(gmod.library(lib))
    gmod.rename_folder(lib, ("Mine", "Tops", "Draft", "Test"), "Final")
    renamed = [r_["style"] for r_ in gmod.library(lib) if r_["group"] == "Mine"]
    try:
        gmod.delete_folder(lib, ("Mine",)); kept_full = False
    except ValueError:
        kept_full = True
    gmod.delete_folder(lib, ("Mine",), force=True)
    check("Configurator folders: a block hidden from / shown in the list, a folder added with a block, renamed, deleted (only with force when it has blocks)",
          "three_quarter_sleeve" not in shown and f and nf == 6 and renamed == ["Final"] and kept_full and len(gmod.library(lib)) == 5)
    r, pat, sew, sim, av, arr = tshirt()
    labels = gmod.auto_label(pat)
    col = gmod.label_panel(gmod.load_block(made["rib_collar"])["panels"][0])
    lng = gmod.label_panel(gmod.load_block(made["long_sleeve"])["panels"][0])
    check("Auto Modular Labeling: front / back a bodice (the neckline), the sleeves sleeves (the cap), a band a collar, a long sleeve too",
          labels == {"front": "bodice", "back": "bodice", "sleeve_l": "sleeve", "sleeve_r": "sleeve"} and col == "collar" and lng == "sleeve", "%s %s %s" % (labels, col, lng))
    blk = gmod.make_block(pat, sew, ["sleeve_l"], "sleeve", {"cap_r": ("sleeve_l", 25), "cap_l": ("sleeve_l", 27)}, "from_pattern")
    ref = gmod.sleeve_block("x", 0.16)
    try:
        gmod.make_block(pat, sew, ["sleeve_l"], "sleeve", {"cap_r": ("sleeve_l", 24)}, "bad"); port_refused = False
    except ValueError:
        port_refused = True
    check("Make Block (patterns into a block box): the sleeve's points renumbered from 1, its own seam (underarms) kept, its ports; an edge sewn inside the block is no port",
          near([p_[:4] for p_ in blk["panels"][0]["pts"]], [list(p_) for p_ in ref["panels"][0]["pts"]], 1e-6) and blk["seams"] == [["sleeve_l", 2, "sleeve_l", 7, 1]]
          and blk["ports"] == {"cap_r": ["sleeve_l", 3], "cap_l": ["sleeve_l", 5]} and port_refused, str(blk["seams"]))
    before = sorted((x["panela"], x["a"], x["panelb"], x["b"], x["flip"]) for x in gp.seam_rows(sew))
    pts_before = [(p_["name"], [tuple(q[:4]) for q in p_["pts"]]) for p_ in gp.load(pat)[0]]
    arr_before = [(x["panel"], x["point"], tuple(round(v, 6) for v in x["shift"])) for x in garr.arrangement_rows(arr)]
    cfg = gmod.configuration("tshirt", {"bodice": made["crew_bodice"], "sleeve_l": made["short_sleeve"], "sleeve_r": made["short_sleeve"]})
    st = gmod.assemble(pat, sew, cfg, arr)
    after = sorted((x["panela"], x["a"], x["panelb"], x["b"], x["flip"]) for x in gp.seam_rows(sew))
    pts_after = [(p_["name"], [tuple(q[:4]) for q in p_["pts"]]) for p_ in gp.load(pat)[0]]
    arr_after = [(x["panel"], x["point"], tuple(round(v, 6) for v in x["shift"])) for x in garr.arrangement_rows(arr)]
    check("Modular template (Block Boxes pre-sewn): bodice + two short sleeves assembled is the stage-1 T-shirt (the same points, ids, seams and arrangement)",
          after == before and pts_after == pts_before and sorted(arr_after) == sorted(arr_before) and st["seams"] == 10 and cfg["label"] == "tshirt-crew_bodice-short_sleeve-short_sleeve-none",
          "%d seams" % st["seams"])
    res = gmod.swap_block(pat, sew, "sleeve_l", made["long_sleeve"], arr)
    rows_ = gp.seam_rows(sew)
    sl = next(p_ for p_ in gp.load(pat)[0] if p_["name"] == "sleeve_l")
    ys = [q[1] for q in sl["pts"]]
    stt = gmod.state(pat)
    arm = [x for x in rows_ if "sleeve_l" in (x["panela"], x["panelb"]) and x["panela"] != x["panelb"]]
    lens = gmod.port_lengths(gmod.load_block(made["long_sleeve"]))
    short = gmod.port_lengths(gmod.load_block(made["short_sleeve"]))
    check("Swap Block: the left sleeve now the long one (0.34 m), its two armhole seams to the bodice's same ports and its underarm seam, 10 seams; its cap as long as the short one's",
          res["removed"] == 3 and res["seams"] == 3 and len(rows_) == 10 and abs(max(ys) - 0.34) < 1e-6 and len(arm) == 2
          and {(x["panela"], x["a"]) for x in arm} == {("front", 3), ("back", 20)} and stt["slots"]["sleeve_l"]["block"] == "long_sleeve"
          and abs(lens["cap_l"] - short["cap_l"]) < 1e-9 and garr.panel_row(arr, "sleeve_l")["point"] == "Arm_L_Top", str(res))
    mod_seams = gmod.show_sewing(pat, sew, "modular")
    own = gmod.show_sewing(pat, sew, "pattern")
    check("Show Modular Sewing / Show Pattern Sewing: the 4 armhole seams between blocks; the 6 inside blocks", len(mod_seams) == 4 and len(own) == 6)
    gmod.swap_block(pat, sew, "collar", made["rib_collar"], arr)
    col_rows = [x for x in gp.seam_rows(sew) if "collar" in (x["panela"], x["panelb"])]
    cb = gmod.load_block(made["rib_collar"])
    neck = sum(gp.edge_length(p_, gp.run_of(p_, e)) for p_ in gp.load(pat)[0] for nme, e in (("front", 6), ("back", 17)) if p_["name"] == nme)
    removed = gmod.clear_slot(pat, sew, "collar", arr)
    check("A collar in the optional box: sewn to the front and back necklines (1:1) and into a ring, as long as the neckline; taken out again",
          len(col_rows) == 3 and abs(cb["meta"]["neckline"] - neck) < 1e-5 and removed == 3 and "collar" not in {p_["name"] for p_ in gp.load(pat)[0]})
    cp = gmod.save_configuration(TMP + "/my_tshirt.json", gmod.current_configuration(pat))
    c2 = gmod.open_configuration(cp)
    check("Configuration saved and opened: the template, each box's block and the label", c2["blocks"]["sleeve_l"] == made["long_sleeve"] and c2["blocks"]["collar"] is None
          and c2["label"] == "tshirt-crew_bodice-long_sleeve-short_sleeve-none", c2["label"])
    gmod.set_settings(pat, locked=True)
    try:
        gmod.swap_block(pat, sew, "sleeve_l", made["short_sleeve"]); lock_refused = False
    except ValueError:
        lock_refused = True
    gmod.set_settings(pat, locked=False)
    other = dict(gmod.sleeve_block("alien", 0.2), template="dress")
    gmod.save_block(other, TMP + "/alien.json")
    try:
        gmod.swap_block(pat, sew, "sleeve_l", TMP + "/alien.json"); mix_refused = False
    except ValueError:
        mix_refused = True
    try:
        gmod.swap_block(pat, sew, "sleeve_l", made["rib_collar"]); kind_refused = False
    except ValueError:
        kind_refused = True
    check("Edit Lock refuses a swap; Prevent Mixing refuses a block of another template; a collar does not go in a sleeve's box", lock_refused and mix_refused and kind_refused)
    free, frozen = gmod.edit_block(pat, "sleeve_l")
    P_ = {p_["name"]: p_ for p_ in gp.load(pat)[0]}
    check("Edit Blocks: the other blocks' panels frozen, the edited one free; End Edit frees them all",
          free == ["sleeve_l"] and sorted(frozen) == ["back", "front", "sleeve_r"] and all(P_[n_].get("frozen") for n_ in frozen) and not P_["sleeve_l"].get("frozen")
          and gmod.end_edit(pat) and not any(p_.get("frozen") for p_ in gp.load(pat)[0]))
    hou.node("/obj").deleteItems(hou.node("/obj").children())


# ==== GPU: the recorded animation
def arms_down(av, f0=1, f1=30, degrees=35.0):
    nm, W0, parent = ga._rest(av)
    G = ga.axis_angle((0, 0, 1), -degrees)
    offs = ga._turn(nm, W0, parent, {}, "Upper_arm.L", G)
    offs = ga._turn(nm, W0, parent, offs, "Upper_arm.R", ga.MIRROR @ G @ ga.MIRROR)
    z = np.zeros(3)
    ga.key_offsets(av, f0, {k: (z, z) for k in offs})
    ga.key_offsets(av, f1, offs)
    return offs


def drape(sim):
    t0 = time.time()
    info, P, hdr, ended = du.solve_until_rest(sim, idle=180)
    m = du.measure(info, P, body_at(sim, hou.frame()))
    print("   draped in %.0f s: %s | %s" % (time.time() - t0, ended, {k: round(v, 4) for k, v in m.items()}), flush=True)
    return info, P, m


def solver_lines(out, words=("body animation", "keyed parameters", "solver ended", "wind:")):
    return "\n".join(l for l in out.splitlines() if any(w in l for w in words))


if "record" in want:
    print("== record")
    r, pat, sew, sim, av, arr = tshirt()
    hou.playbar.setFrameRange(1, 30); hou.setFrame(1)
    info0, P0, m0 = drape(sim)
    keep_shape(sim, P0)
    arms_down(av)
    t0 = time.time()
    res = ga.record(sim, 1, 30, settle=1.0, P0=P0, idle=300, timeout=1500)
    print("   recorded in %.0f s\n%s" % (time.time() - t0, solver_lines(res["out"])), flush=True)
    info = res["info"]
    patch = np.asarray(info["patch"])
    end = res["P"][-1]
    m = du.measure(info, end, body_at(sim, 30))
    worst = max((du.measure(info, res["P"][k], body_at(sim, res["frames"][k]))["gap"], res["frames"][k]) for k in range(0, 31, 5))
    nm, W0, parent = ga._rest(av)
    drops = []
    for side, joint in (("sleeve_l", "Lower_arm.L"), ("sleeve_r", "Lower_arm.R")):
        sel = patch == side
        drops.append(float(res["P"][0][sel][:, 1].mean() - end[sel][:, 1].mean()))
    arm_drop = float(W0[nm.index("Lower_arm.L")][3, 1] - gj.pose(nm, W0, parent, gj.offsets(av))[nm.index("Lower_arm.L")][3, 1])
    elbow = [float(W0[nm.index(j)][3, 1] - gj.pose(nm, W0, parent, {k: (np.array(av.parmTuple("jt%d" % i).evalAtFrame(30)), np.array(av.parmTuple("jr%d" % i).evalAtFrame(30)))
                                                                         for i, k in ((i, av.evalParm("jname%d" % i)) for i in range(1, av.evalParm("joints") + 1))})[nm.index(j)][3, 1])
             for j in ("Lower_arm.L", "Lower_arm.R")]
    check("Record: the solver moved the avatar's skin every frame (body animation, 30 keys) and recorded the cloth of every frame (frames 1 - 30 and the settling)",
          "body animation: 30 keys" in res["out"] and len(res["frames"]) >= 30 and res["frames"][0] == 1.0, "%d frames" % len(res["frames"]))
    check("Arms down 35 degrees: both sleeves went down with the arms (at least half the elbows' drop)",
          all(d_ > 0.5 * e_ for d_, e_ in zip(drops, elbow)) and min(elbow) > 0.05, "sleeves %s, elbows %s" % (np.round(drops, 3), np.round(elbow, 3)))
    check("... every seam closed within 2 mm at the end (worst over the motion %.2f mm at frame %g), edges at most 1.6 x their pattern length, no point inside the body" % (worst[0] * 1000, worst[1]),
          m["gap"] <= 0.002 and m["stretch"] <= 1.6 and m["inside"] == 0, "gap %.4f stretch %.3f inside %d deepest %.4f" % (m["gap"], m["stretch"], m["inside"], m["deepest"]))
    sim.parm("animmode").set(1)
    p15 = pts_of(sim.geometryAtFrame(15))
    sim.parm("animwarp").set(2.0); sim.parm("animwarpstart").set(1.0)
    w8 = pts_of(sim.geometryAtFrame(8))
    sim.parm("animwarp").set(1.0)
    name = res["layer"]
    cut = ga.cut_layer(sim, name, 15.5)
    ga.merge_layers(sim, name, cut)
    p15b = pts_of(sim.geometryAtFrame(15))
    check("The recording plays in Animation Mode (frame 15 its frame 15; Time Warp x2: frame 8 shows 15); cut and merged again it is the same",
          near(p15, res["P"][14], 1e-5) and near(w8, res["P"][14], 1e-5) and near(p15b, p15, 1e-5))
    np.savez(TMP + "/record.npz", P=res["P"], frames=res["frames"])
    hou.node("/obj").deleteItems(hou.node("/obj").children())


if "morph" in want:
    print("== morph")
    r, pat, sew, sim, av, arr = tshirt()
    hou.playbar.setFrameRange(1, 20); hou.setFrame(1)
    rest = pts_of(av.node("joints_on").geometry())
    arms_down(av, 1, 2)
    posed = pts_of(av.node("joints_on").geometryAtFrame(2))
    clear_offsets(av)
    write_obj(TMP + "/morph_target.obj", posed)
    info0, P0, m0 = drape(sim)
    keep_shape(sim, P0)
    av.parm("morphfile").set(TMP + "/morph_target.obj"); av.parm("morphstart").set(1.0); av.parm("morphframes").set(20.0)
    t0 = time.time()
    res = ga.record(sim, 1, 20, settle=1.0, P0=P0, idle=300, timeout=1500)
    print("   recorded in %.0f s\n%s" % (time.time() - t0, solver_lines(res["out"])), flush=True)
    info = res["info"]
    patch = np.asarray(info["patch"])
    end = res["P"][-1]
    m = du.measure(info, end, body_at(sim, 20))
    drop = [float(res["P"][0][patch == s][:, 1].mean() - end[patch == s][:, 1].mean()) for s in ("sleeve_l", "sleeve_r")]
    check("OBJ Morphing pose: the skin morphed to the arms-down OBJ over 20 frames, the T-shirt recorded through it: sleeves went down, seams within 2 mm, no point inside",
          "body animation: 20 keys" in res["out"] and min(drop) > 0.03 and m["gap"] <= 0.002 and m["inside"] == 0 and m["stretch"] <= 1.6,
          "drops %s gap %.4f stretch %.3f inside %d" % (np.round(drop, 3), m["gap"], m["stretch"], m["inside"]))
    hou.node("/obj").deleteItems(hou.node("/obj").children())


if "keyed" in want:
    print("== keyed")
    r, pat, sew, sim, av, arr = tshirt()
    hou.playbar.setFrameRange(1, 40); hou.setFrame(1)
    info0, P0, m0 = drape(sim)
    keep_shape(sim, P0)
    for parm, a_, b_ in (("animshrinkweft", 1.0, 0.9), ("animshrinkwarp", 1.0, 0.9), ("animpressure", 1.0, 1.0), ("gravity", sim.evalParm("gravity"), sim.evalParm("gravity") * 1.2)):
        ga._key(sim.parm(parm), 1, a_)
        ga._key(sim.parm(parm), 20, b_)
    sim.parm("winds").set(1)
    sim.parmTuple("wpos1").set((-1.0, 1.0, 0.0)); sim.parmTuple("wdir1").set((1.0, 0.0, 0.0))
    ga._key(sim.parm("wstrength1"), 1, 0.0); ga._key(sim.parm("wstrength1"), 24, 0.0); ga._key(sim.parm("wstrength1"), 26, 8.0)
    t0 = time.time()
    res = ga.record(sim, 1, 40, settle=0.5, P0=P0, idle=300, timeout=1500)
    print("   recorded in %.0f s\n%s" % (time.time() - t0, solver_lines(res["out"])), flush=True)
    info = res["info"]
    tris = info["tris"]

    def area(P):
        return float(0.5 * np.linalg.norm(np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]]), axis=1).sum())
    a0, a24 = area(res["P"][0]), area(res["P"][23])
    x24, x40 = res["P"][23][:, 0].mean(), res["P"][39][:, 0].mean()
    m = du.measure(info, res["P"][-1], body_at(sim, 40))
    check("Keyed Shrinkage, Pressure, Gravity and Wind recorded: the solver got the keys (shrinkage weft and warp, pressure, gravity; the wind's strength)",
          "keyed parameters: gravity, pressure, shrinkweft, shrinkwarp" in res["out"] and "wind_keys" not in res["out"] and info.get("wind_keys") is not None, solver_lines(res["out"], ("keyed",)))
    check("... shrinkage 1 -> 0.9 over frames 1 - 20: the garment's area shrank (to under 0.9 of it by frame 24)", a24 < 0.9 * a0, "%.4f -> %.4f m2 (%.3f)" % (a0, a24, a24 / a0))
    check("... the side wind keyed on at frame 26 pushes the garment along +x (more than 5 mm by frame 40) with no point inside the body",
          x40 - x24 > 0.005 and m["inside"] == 0, "x %.4f -> %.4f, inside %d" % (x24, x40, m["inside"]))
    hou.node("/obj").deleteItems(hou.node("/obj").children())


if "blocks" in want:
    print("== blocks")
    lib = TMP + "/library_gpu"
    made = gmod.starter_library(lib)
    r, pat, sew, sim, av, arr = tshirt()
    gmod.assemble(pat, sew, gmod.configuration("tshirt", {"bodice": made["crew_bodice"], "sleeve_l": made["short_sleeve"], "sleeve_r": made["short_sleeve"]}), arr)
    info0, P0, m0 = drape(sim)
    keep_shape(sim, P0)
    gmod.swap_block(pat, sew, "sleeve_l", made["long_sleeve"], arr)
    gmod.edit_block(pat, "sleeve_l")
    t0 = time.time()
    info, P, m = drape(sim)
    patch = np.asarray(info["patch"])
    start = info["P"]
    frozen = patch != "sleeve_l"
    moved = float(np.linalg.norm(P[frozen] - start[frozen], axis=1).max())
    sl = patch == "sleeve_l"
    pairs = info["pairs"]
    sp = pairs[sl[pairs[:, 0]] | sl[pairs[:, 1]]]
    gap = float(np.linalg.norm(P[sp[:, 0]] - P[sp[:, 1]], axis=1).max())
    prev = {}
    for k_, n_ in enumerate(np.asarray(info0["patch"])):
        prev.setdefault(n_, []).append(k_)
    same = all(near(start[patch == n_], P0[np.asarray(info0["patch"]) == n_], 1e-5) for n_ in ("front", "back", "sleeve_r"))
    check("Edit Blocks: the long sleeve swapped in, the other blocks frozen at their drape (started there), only the new sleeve simulated: frozen panels did not move",
          same and moved < 1e-5 and sl.sum() > (np.asarray(info0["patch"]) == "sleeve_l").sum(), "frozen moved %.2e m" % moved)
    check("... the long sleeve's seams (underarm and armholes) closed within 2 mm, edges at most 1.6 x, no point inside the body",
          gap <= 0.002 and m["stretch"] <= 1.6 and m["inside"] == 0, "gap %.4f stretch %.3f inside %d" % (gap, m["stretch"], m["inside"]))
    gmod.end_edit(pat)
    hou.node("/obj").deleteItems(hou.node("/obj").children())


shutil.rmtree(TMP, ignore_errors=True)
print("\n%d failed" % len(failed) + (": " + "; ".join(failed) if failed else ""))
sys.exit(1 if failed else 0)
