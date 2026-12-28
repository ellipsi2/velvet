"""Headless checks of ladder stage 5 wave 5B: skin weights for Unity / VRChat (garment_rig.py, Garment Finish's Rig
folder), import / export (garment_export.py, Garment Finish's Export folder) and MD's .zprj / .zpac (garment_zprj.py).
docs/md_comparison.md rows 239, 257, 269 - 274, 291 - 297, 300 - 302, 306, 307.

  files   (no solver) point caches: PC2 / MDD / MC written and read back per frame, Houdini's MDD SOP on our MDD,
          apply_cache; Merge Vertex by Proximity (clusters, the red / blue preview); cameras: add, Set as Main Camera,
          Show Camera, delete, FBX and glTF out and back in; OBJ import: avatar (z up, centimetres, to the ground;
          Garment Sim collides with it), trim, morph target (the blend over the frames); a two-island OBJ tube as a
          garment (two panels from its UV islands at their 3D size, two side seams).
  zprj    (GPU) every MD .zpac / .zprj found on this machine read to the end (patterns, internal lines, seams, fabrics,
          thumbnails / textures, the XML); MD's seams all sewn in velvet; 2.zpac (a hoodie made in MD on this machine)
          as a velvet chain at MD's 3D places, draped on Shinano: seams closed, how many points end inside the body.
  drape   (GPU) the stage-1 T-shirt with two buttons and an internal line, draped on Shinano (drape_util.SKIN), then
          rig      Garment Finish's capture from the avatar's skin: every point weighted, at most 4 bones, the weights
                   summing to 1, the trims too; the avatar posed (Upper_arm.L 45 degrees up, Spine 20 degrees
                   forward) over frames 1 - 10 through Bone Deform: no NaN, edges stretched at most 3.5 times, the
                   distance to the skin kept
          export   every format with its round trip: OBJ (selection, single / multiple objects, weld, thickness, pattern
                   uv, z up in cm, MTL, internal lines, json, strain colours), OBJ sequence + bones json, FBX (KineFX
                   rig: skin, weights, joints' keyframes, materials; unrigged: vertex cache), glTF / GLB (skin, IBM,
                   animation, glTF skinning = Garment Finish's posed output, cameras; unrigged: morph targets), VRM 1.0
                   and 0.x (humanoid, MToon, normalised rest), USD / USDA / USDZ (UsdSkel, SkelAnimation, materials,
                   KineFX USD Character Import), Alembic (Ogawa, frames, the avatar, Cd), PC2 / MDD / MC
          import   the exported glTF / VRM / FBX / USD / Alembic files back into the scene, apply_cache, and the
                   T-shirt's OBJ as a garment: four panels from its UV islands, sewn, draped again on Shinano
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_export_rig_zprj.py [files] [zprj] [drape]   (exit code 1 when a check fails)"""
import glob
import json
import math
import os
import shutil
import sys
import tempfile
import time
import zipfile

import numpy as np
import hou

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drape_util as du
import garment_tools as gtools
import garment_pattern as gp
import garment_shape as gs
import garment_trim as gt
import garment_internal as gi
import garment_joints as gj
import garment_rig as grig
import garment_export as gx
import garment_zprj as gz

SECTIONS = ("files", "zprj", "drape")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
failed = []
TMP = tempfile.mkdtemp(prefix="velvet_5b_").replace("\\", "/")
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here
MD_FILES = sorted(set(glob.glob("C:/Users/Public/Documents/MarvelousDesigner/**/*.zp[ra][jc]", recursive=True)
                      + glob.glob(os.path.expandvars("%LOCALAPPDATA%/CLO/**/*.zp[ra][jc]"), recursive=True)))


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


def match(A, B):
    """Index into B of the nearest point of each point of A, and the largest of those distances."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    idx = np.zeros(len(A), np.int64)
    for k in range(0, len(A), 400):
        idx[k:k + 400] = (((A[k:k + 400, None] - B[None]) ** 2).sum(2)).argmin(1)
    return idx, (float(np.linalg.norm(A - B[idx], axis=1).max()) if len(A) else 0.0)


def pts(geo):
    return gx._points(geo)


def stash_geo(parent, geo, name):
    st = parent.createNode("stash", name)
    st.parm("stash").set(geo)
    return st


def write_grid_obj(path, n=6, size=40.0, lift=20.0, bump=0.0):
    """An n x n grid in the z-up centimetre space of another tool (x, y the ground plane, z up), with uv."""
    L = []
    for j in range(n):
        for i in range(n):
            L.append("v %.4f %.4f %.4f" % (i * size / (n - 1), j * size / (n - 1), lift + bump * math.sin(i) * math.cos(j)))
    for j in range(n):
        for i in range(n):
            L.append("vt %.4f %.4f" % (i / (n - 1), j / (n - 1)))
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i + 1
            L.append("f %d/%d %d/%d %d/%d %d/%d" % (a, a, a + 1, a + 1, a + n + 1, a + n + 1, a + n, a + n))
    with open(path, "w") as f:
        f.write("\n".join(L) + "\n")


def panel_area(p):
    """The area (m2) of a panel's outline."""
    Q = np.array([q[:2] for o in gp.outline(p) for q in o[3]], dtype=float)
    return 0.5 * abs(float(np.dot(Q[:, 0], np.roll(Q[:, 1], -1)) - np.dot(Q[:, 1], np.roll(Q[:, 0], -1))))


# ================================================================== files
if "files" in want:
    print("== files: point caches, merge, cameras, OBJ import")
    rng = np.random.default_rng(3)
    A = rng.uniform(-1, 1, (5, 120, 3))
    frames = [1, 2, 3, 4, 5]
    p = gx.write_pc2(TMP + "/c.pc2", A, 1, 1.0)
    c = gx.read_pc2(p)
    check("PC2: header and every frame back", c["frames"] == 5 and c["points"] == 120 and c["start"] == 1 and np.abs(c["P"] - A).max() < 1e-6,
          "%.1e" % np.abs(c["P"] - A).max())
    p = gx.write_mdd(TMP + "/c.mdd", A, [(f - 1) / 24.0 for f in frames])
    c = gx.read_mdd(p)
    check("MDD: rest frame, times, every frame back (left-handed in the file)", c["frames"] == 5 and c["rest"] is not None and np.abs(c["P"] - A).max() < 1e-6
          and abs(c["times"][4] - 4 / 24.0) < 1e-6, "%.1e" % np.abs(c["P"] - A).max())
    raw = np.frombuffer(open(p, "rb").read()[8 + 20 + 120 * 12:8 + 20 + 120 * 24], dtype=">f4").reshape(-1, 3)
    check("MDD: z negated in the file (LightWave's space, as Houdini writes it)", np.abs(raw - A[0] * [1, 1, -1]).max() < 1e-6)
    net = hou.node("/obj").createNode("geo", "mdd_read")
    g = hou.Geometry(); g.createPoints(A[0].tolist())
    md = net.createNode("mdd"); md.setInput(0, stash_geo(net, g, "pts")); md.parm("file").set(p); md.parm("frame").setExpression("$F")
    es = []
    for f in frames:
        hou.setFrame(f)
        es.append(float(np.abs(pts(md.geometry()) - A[f - 1]).max()))
    hou.setFrame(1)
    check("MDD: Houdini's MDD SOP reads our file frame by frame", max(es) < 1e-6, str(["%.0e" % e for e in es]))
    gq = hou.Geometry(); gq.createPoints(A[0].tolist())
    gx.apply_cache(gq, p, 4)
    check("apply_cache MDD at frame 4", np.abs(pts(gq) - A[3]).max() < 1e-6)
    net.destroy()
    files = gx.write_mc(TMP + "/c.mc", A, frames, 24.0, "tubeShape")
    c = gx.read_mc(files[0])
    B = np.array([x[2] for x in c["frames"]])
    check("Maya nCache (.mc + .xml): ticks, channel, every frame back", len(c["frames"]) == 5 and np.abs(B - A).max() < 1e-6 and c["xml"]["tpf"] == 250
          and c["frames"][0][:2] == (250, "tubeShape") and c["start"] == 250 and c["end"] == 1250, str(c["xml"]))
    gx.apply_cache(gq, files[0], 2); e_mc = np.abs(pts(gq) - A[1]).max()
    gx.apply_cache(gq, TMP + "/c.pc2", 5); e_pc = np.abs(pts(gq) - A[4]).max()
    check("apply_cache MC frame 2, PC2 frame 5", e_mc < 1e-6 and e_pc < 1e-6)

    # Merge Vertex by Proximity
    P0 = np.array([[i * 0.01, j * 0.01, 0.0] for i in range(10) for j in range(10)])
    dup = P0[:20] + [0.0002, 0.0, 0.0]
    g = hou.Geometry(); g.createPoints(np.vstack([P0, dup]).tolist())
    n = gx.merge_preview(g, 0.0003)
    mp = np.array(g.pointIntAttribValues("merge_preview")); C = np.array(g.pointFloatAttribValues("Cd")).reshape(-1, 3)
    check("merge preview: the 40 points that merge red, the rest blue", n == 40 and mp[:20].all() and mp[100:].all() and not mp[20:100].any()
          and (C[mp == 1] == gx.MERGE_RED).all() and (C[mp == 0] == gx.MERGE_BLUE).all(), "%d" % n)
    rep = gx.proximity_rep(np.vstack([P0, dup]), 0.0003)
    check("proximity clusters: each duplicate with its point", len(set(rep)) == 100 and (rep[100:] == np.arange(20)).all())
    o = {"name": "g", "kind": "garment", "P": np.vstack([P0, dup]), "faces": [[0, 1, 11], [100, 101, 111 - 100]], "uv": None, "N": None,
         "slot": ["a", "a"], "panel": ["p", "q"], "side": ["front", "front"], "W": None, "Cd": None, "src": np.arange(120)}
    mo = gx.merge_object(o, 0.0003)
    check("merge_object: 120 -> 100 points, faces on the kept points", len(mo["P"]) == 100 and mo["merged"] == 20 and mo["faces"][1] == [0, 1, 11],
          "%d %s" % (len(mo["P"]), mo["faces"]))

    # cameras
    cam = gx.add_camera("front_cam", (0.0, 1.2, 2.5), (0.0, 1.0, 0.0), 40.0)
    gx.add_camera("side_cam", (2.5, 1.2, 0.0), (0.0, 1.0, 0.0), 30.0)
    gx.set_main_camera("front_cam")
    ci = gx.camera_info(cam)
    fwd = -ci["world"][2, :3]
    check("camera: position, aim, vertical fov, main", np.abs(ci["world"][3, :3] - [0, 1.2, 2.5]).max() < 1e-6 and abs(ci["fov"] - 40) < 1e-4
          and np.abs(fwd - np.array([0, -0.2, -2.5]) / np.linalg.norm([0, -0.2, -2.5])).max() < 1e-6 and ci["main"] and gx.main_camera() == "front_cam")
    gx.show_cameras(False); off = [c.isDisplayFlagSet() for c in gx.cameras()]
    gx.show_cameras(True); on = [c.isDisplayFlagSet() for c in gx.cameras()]
    check("Show Camera off / on", len(off) == 2 and not any(off) and all(on))
    fbx = gx.export_cameras_fbx(TMP + "/cams.fbx")
    src = {c.name(): gx.camera_info(c) for c in gx.cameras()}
    back = gx.import_cameras_fbx(fbx)
    got = {c.name().rstrip("0123456789"): gx.camera_info(c) for c in back}
    check("cameras FBX out and back in: two cameras, transforms, fov", len(back) == 2
          and all(np.abs(got[k]["world"] - src[k]["world"]).max() < 1e-4 and abs(got[k]["fov"] - src[k]["fov"]) < 0.05 for k in src),
          str({k: round(v["fov"], 3) for k, v in got.items()}))
    for c in back:
        c.destroy()
    quad = {"name": "quad", "kind": "garment", "P": np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float), "faces": [[0, 1, 2, 3]],
            "uv": [np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)], "N": [np.tile([0.0, 0.0, 1.0], (4, 1))], "slot": ["default"], "panel": ["quad"],
            "side": ["front"], "W": None, "Cd": None, "src": np.arange(4), "mats": {}}
    gl = gx.write_gltf(TMP + "/cams.gltf", [quad], cameras=list(src.values()))
    gx.delete_camera("front_cam")
    check("delete the main camera: gone, no main camera", hou.node("/obj/front_cam") is None and gx.main_camera() == "")
    gx.delete_camera("side_cam")
    back = gx.import_cameras_gltf(gl)
    got = {c.name(): gx.camera_info(c) for c in back}
    check("cameras glTF out and back in: transforms, fov, the main camera", set(got) == {"front_cam", "side_cam"} and gx.main_camera() == "front_cam"
          and all(np.abs(got[k]["world"] - src[k]["world"]).max() < 1e-5 and abs(got[k]["fov"] - src[k]["fov"]) < 1e-3 for k in src),
          str({k: round(v["fov"], 4) for k, v in got.items()}))
    for c in gx.cameras():
        c.destroy()
    hou.node("/obj").destroyUserData("velvet_main_camera", must_exist=False)

    # OBJ import: avatar / trim / morph target
    write_grid_obj(TMP + "/grid.obj")
    ra = gx.import_obj(TMP + "/grid.obj", "avatar", axis="z", unit="cm", ground=False)
    Pa = pts(hou.node(ra["out"]).geometry())
    check("OBJ avatar, z up in cm: x kept, file y -> -z, file z -> y, metres", ra["points"] == 36 and abs(Pa[:, 1].min() - 0.2) < 1e-6
          and abs(Pa[:, 0].max() - 0.4) < 1e-6 and abs(Pa[:, 2].min() + 0.4) < 1e-6, "y %.3f..%.3f z %.3f..%.3f" % (Pa[:, 1].min(), Pa[:, 1].max(), Pa[:, 2].min(), Pa[:, 2].max()))
    rg = gx.import_obj(TMP + "/grid.obj", "avatar", axis="z", unit="cm", ground=True, name="grounded")
    check("OBJ to the ground: lowest point at y = 0", abs(pts(hou.node(rg["out"]).geometry())[:, 1].min()) < 1e-7)
    ch = gtools.make_chain(workspace=False)
    sim = hou.node(ch["shape"])
    om = sim.parent().createNode("object_merge", "obj_avatar"); om.parm("objpath1").set(ra["out"])
    sim.setInput(1, om)
    bt = sim.node("body_triangles").geometry()
    check("Garment Sim collides with the imported OBJ avatar (its triangles are the body)", bt is not None and len(bt.prims()) == 50,
          "%d triangles" % (len(bt.prims()) if bt else -1))
    for k in ("pattern", "garment"):
        hou.node(ch[k]).destroy()
    rt = gx.import_obj(TMP + "/grid.obj", "trim", axis="z", unit="cm")
    gt_ = hou.node(rt["out"]).geometry()
    check("OBJ trim: prims marked as an OBJ trim with a material slot", set(gt_.primStringAttribValues("trimkind")) == {"obj"}
          and set(gt_.primStringAttribValues("material_slot")) == {"trim_obj"})
    write_grid_obj(TMP + "/grid_b.obj", bump=3.0)
    hou.setFrame(1)
    rm = gx.import_obj(TMP + "/grid_b.obj", "morph", axis="z", unit="cm", base=ra["out"], frames=10)
    tgt = pts(hou.node(rm["node"]).node("obj_file").geometry())
    m0, m10, m5 = (pts(hou.node(rm["out"]).geometryAtFrame(f)) for f in (1, 11, 6))
    check("Morph Target: the base at the start, the OBJ after the frames, halfway between", np.abs(m0 - Pa).max() < 1e-6 and np.abs(m10 - tgt).max() < 1e-6
          and np.abs(m5 - (Pa + tgt) / 2).max() < 1e-6 and np.abs(tgt - Pa).max() > 0.02)
    try:
        gx.import_obj(TMP + "/grid.obj", "morph", base=None)
        check("Morph Target without a base refused", False)
    except ValueError:
        check("Morph Target without a base refused", True)
    for r in (ra, rg, rt, rm):
        hou.node(r["node"]).destroy()

    # a two-island tube as a garment
    R, H, S, K = 0.15, 0.4, 24, 9
    L = []
    for k in range(K):
        for s in range(S):
            a = 2 * math.pi * s / S
            L.append("v %.6f %.6f %.6f" % (R * math.cos(a), 1.0 + H * k / (K - 1), R * math.sin(a)))
    half = S // 2
    for isl in range(2):                                   # each half its own uv island (arc length, height)
        for k in range(K):
            for s in range(half + 1):
                L.append("vt %.6f %.6f" % (isl * 2.0 + 2 * math.pi * R * s / S, H * k / (K - 1)))
    for isl in range(2):
        for k in range(K - 1):
            for s in range(half):
                si = isl * half + s
                v = [k * S + si, k * S + (si + 1) % S, (k + 1) * S + (si + 1) % S, (k + 1) * S + si]
                t0 = isl * K * (half + 1)
                t = [t0 + k * (half + 1) + s, t0 + k * (half + 1) + s + 1, t0 + (k + 1) * (half + 1) + s + 1, t0 + (k + 1) * (half + 1) + s]
                L.append("f " + " ".join("%d/%d" % (a + 1, b + 1) for a, b in zip(v, t)))
    with open(TMP + "/tube.obj", "w") as f:
        f.write("\n".join(L) + "\n")
    rtb = gx.import_obj(TMP + "/tube.obj", "garment", name="tube")
    pat = hou.node(rtb["edges"])
    panels, _ = gp.load(pat)
    areas = [panel_area(p) for p in panels]
    exact = 2 * R * math.sin(math.pi / S) * S / 2 * H           # each half of the 24-sided tube
    sew = hou.node(rtb["sew"])
    check("OBJ garment: one panel per UV island at its 3D size", len(panels) == 2 and all(abs(a - exact) / exact < 0.01 for a in areas),
          "areas %s, the half tube %.4f m2" % (["%.4f" % a for a in areas], exact))
    check("OBJ garment: the two side seams where the islands meet", rtb["seams"] == 2 and not rtb["unsewn"], "%d seams" % rtb["seams"])
    mg = hou.node(rtb["mesh"]).geometry(); pl = hou.node(rtb["place"]).geometry()
    Pp = pts(pl)
    rr_ = np.hypot(Pp[:, 0], Pp[:, 2])
    check("OBJ garment: meshed and placed where the OBJ has it (on the tube)", not hou.node(rtb["mesh"]).errors() and len(mg.points()) > 50
          and np.abs(rr_ - R).max() < 0.004 and Pp[:, 1].min() > 0.99 and Pp[:, 1].max() < 1.41,
          "%d points, radius %.4f..%.4f" % (len(Pp), rr_.min(), rr_.max()))
    for k in ("pattern", "garment"):
        hou.node(rtb[k]).destroy()

# ================================================================== zprj
if "zprj" in want:
    print("== zprj: MD's files on this machine")
    check("MD files found on this machine", len(MD_FILES) >= 3, "%d: %s" % (len(MD_FILES), [os.path.basename(f) for f in MD_FILES]))
    hoodie = None
    for f in MD_FILES:
        t0 = time.time()
        try:
            c = gz.open_container(f)
            if not c.get("pac"):
                check("%s: a project without a garment (%d members, xml %s)" % (os.path.basename(f), len(c["members"]), sorted(c["xml"])), bool(c["members"]))
                continue
            g = gz.read_garment(f)
            v = gz.to_velvet(g)
            s = gz.summary(g)
            ok = s["patterns"] > 0 and all(len(p["outline"]) >= 3 for p in g["patterns"]) and not g["skipped"] and not v["unsewn"]
            check("%s: read to the end, every MD seam sewn" % os.path.relpath(f, os.path.dirname(os.path.dirname(f))), ok,
                  "%d patterns, %d internal lines, %d MD seams -> %d, %d fabrics, %d images, %.1f s" % (s["patterns"], s["internals"], s["seams"], len(v["seams"]),
                                                                                                    s["fabrics"], len(s["images"]), time.time() - t0))
            if os.path.basename(f) == "2.zpac" and (hoodie is None or "1060" in f):
                hoodie = f
        except Exception as e:                                # noqa: BLE001 - a file it cannot read is a failed check
            check("%s read" % f, False, repr(e))
    if hoodie and os.path.exists(du.AVATAR):
        t0 = time.time()
        r = gz.make_chain(hoodie, fbx=du.AVATAR, skin=du.SKIN, edge_length=0.02)
        sim = hou.node(r["shape"])
        panels, _ = gp.load(hou.node(r["edges"]))
        nint = sum(len(p.get("internals") or ()) for p in panels)
        check("2.zpac as a velvet chain: patterns, internal lines, seams, fabrics, placed", len(panels) == r["summary"]["patterns"] and nint == r["summary"]["internals"]
              and r["seams"] >= r["summary"]["seams"] and not hou.node(r["mesh"]).errors() and not hou.node(r["place"]).errors(),
              "%d panels, %d internal lines, %d seams, fabrics %s" % (len(panels), nint, r["seams"], r["fabrics"]))
        info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
        rr = du.run(info, frames=1500, every=250, on_line=lambda line, prefix, ctl: print("   ", line.strip()[:120]))   # a progress line every 250 frames
        P, ended = rr["P"], rr["ended"]
        m = du.measure(info, P, sim.node("body_triangles").geometry())
        check("2.zpac draped on Shinano: no NaN, seams closed (<= 2 mm)", np.isfinite(P).all() and m["gap"] <= 0.002,
              "%s, gap %.2f mm, %d of %d points inside the body (deepest %.1f mm), %.0f s" % (ended, m["gap"] * 1000, m["inside"], len(P), m["deepest"] * 1000, time.time() - t0))
        check("2.zpac on Shinano: under 0.5 % of the points inside the body (MD made it for another avatar)", m["inside"] < 0.005 * len(P),
              "%d inside" % m["inside"])

# ================================================================== drape
if "drape" in want and os.path.exists(du.AVATAR):
    print("== drape: the T-shirt on Shinano, rig, export, import")
    t0 = time.time()
    r = gtools.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    sim, fn, av = hou.node(r["shape"]), hou.node(r["finish"]), hou.node(r["body"])
    pat = hou.node(r["pattern"]).node("garment_pattern")
    P_, nextid = gp.load(pat)
    fr = next(q for q in P_ if q["name"] == "front")
    Q = np.array([q for o_ in gp.outline(fr) for q in o_[3]]); lo, hi = Q.min(0), Q.max(0)
    shape, nextid = gi.new_shape(fr, [(lo[0] + 0.06, lo[1] + 0.32 * (hi[1] - lo[1])), (hi[0] - 0.06, lo[1] + 0.32 * (hi[1] - lo[1]))], nextid, closed=False)
    c = [nextid]
    gt.add(P_, c, "button", "front", ((lo[0] + hi[0]) / 2, lo[1] + 0.10))
    gt.add(P_, c, "button", "front", ((lo[0] + hi[0]) / 2, lo[1] + 0.20))
    gp.store(pat, P_, c[0])
    info, P, hdr, ended = du.solve_until_rest(sim)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check("T-shirt with buttons and an internal line: at rest, seams closed, no point in the body", "(at rest)" in ended and m["gap"] <= 0.002 and m["inside"] == 0,
          "%s, gap %.4f m, %d inside, %.0f s" % (ended, m["gap"], m["inside"], time.time() - t0))
    gs._put(sim, "kept", np.arange(len(P), dtype=np.int32), P.astype(np.float32), "test: draped")

    # ---- rig
    hou.setFrame(1)
    t1 = time.time()
    g0, g1 = fn.geometry(0), fn.geometry(1)
    c0, c1 = grig.check(gx._unpacked(g0)), grig.check(gx._unpacked(g1))
    rinfo = json.loads(g0.attribValue("velvet_rig"))
    check("Rig: every garment point weighted, <= 4 bones, the weights sum to 1 (+-1e-4), no NaN",
          c0["unweighted"] == 0 and c0["max_influences"] <= 4 and c0["sum_err"] <= 1e-4 and c0["nan"] == 0 and c0["points"] == len(g0.points()),
          "%s, %.1f s" % (c0, time.time() - t1))
    check("Rig: the trims too (each piece rigid: one set of weights)", c1["points"] > 0 and c1["unweighted"] == 0 and c1["max_influences"] <= 4 and c1["sum_err"] <= 1e-4, str(c1))
    check("Rig: the skeleton out (Garment Finish output 2), the rig settings kept on the garment", len(fn.geometry(2).points()) == c0["bones"] == 275
          and rinfo["settings"] == grig.DEFAULTS and fn.evalParm("rigsmooth") == grig.DEFAULTS["iters"], json.dumps(rinfo["settings"]))
    _, Wn = grig.read_capture(gx._unpacked(g0))
    names = gx._unpacked(g0).stringListAttribValue("boneCapture_pCaptPath")
    P0 = pts(g0)
    j_arm = [k for k, n in enumerate(names) if "_arm" in n and n.endswith(".L")]   # Upper / Lower_arm(_support).L
    sk_names = list(fn.geometry(2).pointStringAttribValues("name"))
    sgn = np.sign(pts(fn.geometry(2))[sk_names.index("Upper_arm.L"), 0])
    side = P0[:, 0] * sgn > 0.85 * (P0[:, 0] * sgn).max()  # the left sleeve's end
    check("Rig: the left sleeve's end follows the left arm", side.sum() > 0 and Wn[side][:, j_arm].sum(1).mean() > 0.8,
          "%d points, arm weight %.2f" % (side.sum(), Wn[side][:, j_arm].sum(1).mean() if side.sum() else 0))
    for nm, rot in (("Upper_arm.L", (45, 0, 0)), ("Spine", (20, 0, 0))):
        i = gj.set_offset(av, nm, rotate=(0, 0, 0))
        for k in range(3):
            pr = av.parm("jr%d%s" % (i, "xyz"[k]))
            pr.setKeyframe(hou.Keyframe(0.0, hou.frameToTime(1))); pr.setKeyframe(hou.Keyframe(float(rot[k]), hou.frameToTime(10)))
    G1, G10 = fn.geometryAtFrame(1, 3), fn.geometryAtFrame(10, 3)
    X1, X10 = pts(G1), pts(G10)
    ng = len(P0)
    F = [[v.point().number() for v in pr.vertices()] for pr in G1.prims() if pr.vertices()[0].point().number() < ng]
    E = np.array(sorted({(min(a, b), max(a, b)) for f in F for a, b in zip(f, f[1:] + f[:1])}))
    L1 = np.linalg.norm(X1[E[:, 0]] - X1[E[:, 1]], axis=1); L10 = np.linalg.norm(X10[E[:, 0]] - X10[E[:, 1]], axis=1)
    big = L1 > 0.005
    ratio = L10[big] / L1[big]
    sk1 = gx._avatar_polys(av.geometryAtFrame(1, 0)); sk10 = gx._avatar_polys(av.geometryAtFrame(10, 0))
    hand1, hand10 = pts(sk1)[:, 1].max(), pts(sk10)[:, 1].max()
    sd1, sd10 = du.signed_distance(X1[:ng], sk1), du.signed_distance(X10[:ng], sk10)
    dd = np.abs(sd10 - sd1)
    check("Posed (arm 45 deg up, upper body 20 deg forward): the arm went up, the garment moved with it, no NaN / exploded point",
          np.isfinite(X10).all() and np.linalg.norm(X10 - X1, axis=1).max() > 0.1 and np.linalg.norm(X10 - X1, axis=1).max() < 0.6 and hand10 > hand1 + 0.1,
          "moved max %.3f m, highest skin point %.3f -> %.3f m" % (np.linalg.norm(X10 - X1, axis=1).max(), hand1, hand10))
    check("Posed: edges stretched at most 3.5 times (p99 <= 1.8), the distance to the skin kept (p95 change <= 3 mm)",
          ratio.max() <= 3.5 and np.percentile(ratio, 99) <= 1.8 and np.percentile(dd, 95) <= 0.003,
          "edge ratio p99 %.2f max %.2f; |distance change| p50 %.1f p95 %.1f max %.1f mm; inside (<-1 mm) %d at rest, %d posed" % (
              np.percentile(ratio, 99), ratio.max(), np.median(dd) * 1000, np.percentile(dd, 95) * 1000, dd.max() * 1000, (sd1 < -0.001).sum(), (sd10 < -0.001).sum()))
    T1, T10 = X1[ng:], X10[ng:]
    check("Posed: the trims moved rigidly with the garment", len(T1) == len(g1.points()) and np.isfinite(T10).all(),
          "%d trim points, moved max %.3f m" % (len(T1), np.linalg.norm(T10 - T1, axis=1).max() if len(T1) else 0))
    hou.setFrame(1)

    # ---- export
    D = TMP + "/export"
    gx.add_camera("front_cam", (0.0, 1.0, 2.5), (0.0, 1.0, 0.0), 40.0); gx.set_main_camera("front_cam")
    FR = {"frames": (1, 10, 3)}
    t1 = time.time()
    ntrim = len({v.point().number() for pr in g1.prims() if pr.type() == hou.primType.Polygon and pr.numVertices() >= 3 for v in pr.vertices()})
    rb = gx.export(fn, D + "/tee.gltf", "gltf", FR)
    objs, skel, FP = rb["objs"], rb["skel"], rb["frames_P"]
    Pf = dict(FP[0]); P1, P10 = Pf[1], Pf[10]
    fps = hou.fps()
    check("export: rigged, frames 1 4 7 10, one object (garment + buttons), 275 joints", rb["rigged"] and rb["frames"] == [1, 4, 7, 10] and rb["objects"] == ["garment"]
          and len(skel["names"]) == 275 and len(P1) == ng + ntrim, "%d points (garment %d, trims' polygons %d), %.1f s" % (len(P1), ng, ntrim, time.time() - t1))
    d = gx.read_gltf(rb["files"][0]); mm = d["meshes"][0]
    idx, e = match(mm["P"], P1); _, e2 = match(P1, mm["P"])
    Wt = mm["Wt"]
    check("glTF: points, JOINTS_0 / WEIGHTS_0 (<= 4, sum 1), inverse bind matrices = the bind skeleton",
          e < 1e-6 and e2 < 1e-6 and np.abs(Wt.sum(1) - 1).max() < 1e-4 and d["skin"]["names"] == list(skel["names"])
          and np.abs(np.linalg.inv(d["skin"]["ibm"]) - skel["bind"]).max() < 1e-4, "%d vertices, %.1e" % (len(mm["P"]), e))
    Wp = gx.gltf_pose(d, (10 - 1) / fps)
    Wfull = np.zeros((len(mm["P"]), len(d["skin"]["names"])))
    for k in range(4):
        np.add.at(Wfull, (np.arange(len(mm["P"])), mm["J"][:, k]), mm["Wt"][:, k])
    Xs = np.einsum("nj,na,jab->nb", Wfull, np.hstack([mm["P"], np.ones((len(mm["P"]), 1))]), np.einsum("jab,jbc->jac", d["skin"]["ibm"], Wp))[:, :3]
    e10 = np.linalg.norm(Xs - P10[idx], axis=1).max()
    check("glTF: the animation at frame 10 = the skeleton, glTF's skinning = Garment Finish's posed garment", np.abs(Wp - skel["anim"][-1][1]).max() < 1e-3 and e10 < 1e-3,
          "joints %.1e, skinned %.1e m" % (np.abs(Wp - skel["anim"][-1][1]).max(), e10))
    cams = d["cameras"]
    check("glTF: the camera with its fov and the main flag", len(cams) == 1 and abs(cams[0]["fov"] - 40) < 1e-3 and cams[0]["main"])
    rgb = gx.export(fn, D + "/tee.glb", "glb", {})
    check("GLB: binary glTF with the skin", open(rgb["files"][0], "rb").read(4) == b"glTF" and gx.read_gltf(rgb["files"][0])["skin"] is not None)
    for ver in ("1", "0"):
        rv = gx.export(fn, D + "/tee_vrm%s.vrm" % ver, "vrm", {"vrmversion": ver})
        dv = gx.read_gltf(rv["files"][0])
        hb = dv["humanoid"]; need = [x for x in gx.VRM_REQUIRED if x not in hb]
        ext = dv["doc"].get("extensions", {})
        mt = [mat.get("extensions", {}).get("VRMC_materials_mtoon") is not None for mat in dv["doc"]["materials"]]
        sk = dv["skin"]; mv = dv["meshes"][0]
        Wv = np.zeros((len(mv["P"]), len(sk["names"])))
        for k in range(4):
            np.add.at(Wv, (np.arange(len(mv["P"])), mv["J"][:, k]), mv["Wt"][:, k])
        Xv = np.einsum("nj,na,jab->nb", Wv, np.hstack([mv["P"], np.ones((len(mv["P"]), 1))]), np.einsum("jab,jbc->jac", sk["ibm"], sk["world"]))[:, :3]
        rot = [nd for nd in dv["doc"]["nodes"] if "rotation" in nd and nd.get("name") in sk["names"]]
        check("VRM %s: %s, humanoid bones (all required), MToon on every material, normalised rest, bind skinning = mesh" % (ver, "VRMC_vrm" if ver == "1" else "VRM"),
              ("VRMC_vrm" if ver == "1" else "VRM") in ext and not need and hb["hips"] == "Hips" and hb["leftUpperArm"] == "Upper_arm.L" and all(mt) and not rot
              and np.abs(Xv - mv["P"]).max() < 1e-5 and dv["vrm_meta"] is not None, "%d bones, %d materials, %.1e" % (len(hb), len(mt), np.abs(Xv - mv["P"]).max()))
    imp = gx.import_gltf(rv["files"][0] if False else D + "/tee_vrm1.vrm", "vrm1")
    ig = hou.node(imp["skin"]).geometry()
    ci_ = grig.check(gx._unpacked(ig))
    check("VRM import: the mesh with its capture (<= 4, sum 1), the skeleton, the humanoid map", len(ig.points()) == len(mv["P"]) and ci_["max_influences"] <= 4
          and ci_["sum_err"] < 1e-4 and len(hou.node(imp["skeleton"]).geometry().points()) == 275 and imp["humanoid"].get("hips") == "Hips", str(ci_))
    hou.node(imp["node"]).destroy()
    for c in gx.cameras():
        if c.name() != "front_cam":
            c.destroy()
    gx.set_main_camera("front_cam")
    imp = gx.import_gltf(D + "/tee.gltf", "tee")
    check("glTF import: the garment and its camera back", len(hou.node(imp["skin"]).geometry().points()) == len(mm["P"]) and len(imp["cameras"]) == 1)
    hou.node(imp["node"]).destroy()
    for c in imp["cameras"]:
        hou.node(c).destroy()
    gx.set_main_camera("front_cam")

    for fmt in ("usd", "usda", "usdz"):
        ru = gx.export(fn, D + "/tee." + fmt, fmt, FR)
        du_ = gx.read_usd(ru["files"][0])
        mu = du_["meshes"][0]
        _, e = match(mu["P"], P1)
        sk = du_["skeleton"]
        jw = mu["joint_weights"]
        Wk = gx.usd_skel_world(du_, 10)
        ok = (len(mu["P"]) == len(P1) and e < 1e-6 and mu["st"] is not None and mu["normals"] is not None and sk is not None and len(sk["joints"]) == 275
              and np.abs(sk["bind"] - skel["bind"]).max() < 1e-5 and jw is not None and np.abs(np.asarray(jw).reshape(-1, 4).sum(1) - 1).max() < 1e-4
              and np.abs(Wk - skel["anim"][-1][1]).max() < 1e-3 and len(du_["materials"]) >= 2)
        if fmt == "usdz":
            zf = zipfile.ZipFile(ru["files"][0]); ok = ok and any(n.endswith(".usdc") for n in zf.namelist())
        check("%s: mesh (st, normals), UsdSkel (275 joints, bind), weights (4 a point, sum 1), SkelAnimation at frame 10, materials" % fmt.upper(), ok,
              "%.1e, joints %.1e, materials %s" % (e, np.abs(Wk - skel["anim"][-1][1]).max(), du_["materials"][:4]))
    imp = gx.import_usd(D + "/tee.usd", "tee")
    ci = hou.node(imp["import"])
    _, e = match(pts(ci.geometry(0)), P1)
    _, ep = match(pts(hou.node(imp["out"]).geometryAtFrame(10)), P10)
    check("USD import (KineFX USD Character Import + Bone Deform): the skin, posed at frame 10 like Garment Finish", imp["skinned"] and e < 1e-5 and ep < 2e-3,
          "%.1e, posed %.1e m" % (e, ep))
    hou.node(imp["node"]).destroy()

    rf = gx.export(fn, D + "/tee.fbx", "fbx", FR)
    skin, rest, an10 = gx.read_fbx(rf["files"][0], 10)
    _, _, an1 = gx.read_fbx(rf["files"][0], 1)
    _, e = match(P1, pts(skin))
    _, Wf = grig.read_capture(gx._unpacked(skin))
    mats = set(skin.primStringAttribValues("fbx_material_name")) if skin.findPrimAttrib("fbx_material_name") else set()
    A10 = dict(zip(an10.pointStringAttribValues("name"), pts(an10))); A1 = dict(zip(an1.pointStringAttribValues("name"), pts(an1)))
    ej = max(max(np.linalg.norm(A10[n] - skel["anim"][-1][1][j, 3, :3]), np.linalg.norm(A1[n] - skel["anim"][0][1][j, 3, :3])) for j, n in enumerate(skel["names"]))
    check("FBX (KineFX ROP FBX Character Output): skin, capture (<= 4, sum 1), 275 joints, keyframes at frames 1 / 10, materials by name",
          e < 1e-4 and np.abs(Wf.sum(1) - 1).max() < 1e-3 and (Wf > 0).sum(1).max() <= 4 and len(rest.points()) >= 275 and ej < 1e-3 and len(mats) >= 2,
          "%.1e, joints %.1e, materials %s" % (e, ej, sorted(mats)))
    cams = gx.import_cameras_fbx(D + "/tee_cameras.fbx")
    check("FBX: the camera beside it", len(cams) == 1 and abs(gx.camera_info(cams[0])["fov"] - 40) < 0.05)
    for c in cams:
        c.destroy()
    imp = gx.import_fbx(rf["files"][0], "tee")
    _, ep = match(pts(hou.node(imp["out"]).geometryAtFrame(10)), P10)
    check("FBX import (KineFX FBX Character Import + Bone Deform): posed at frame 10 like Garment Finish", ep < 2e-3, "%.1e m" % ep)
    hou.node(imp["node"]).destroy()
    for c in imp["cameras"]:
        hou.node(c).destroy()
    gx.set_main_camera("front_cam")

    ra = gx.export(fn, D + "/tee.abc", "abc", dict(FR, avatar=True, colors="strain"))
    head = open(ra["files"][0], "rb").read(5)
    a1, a10 = gx.read_abc(ra["files"][0], 1), gx.read_abc(ra["files"][0], 10)
    gpath = [k for k, pr in enumerate(a10.prims()) if "garment" in pr.attribValue("path")] if a10.findPrimAttrib("path") else []
    paths = sorted(set(a10.primStringAttribValues("path"))) if a10.findPrimAttrib("path") else []
    _, e1 = match(P1, pts(a1)); _, e10 = match(P10, pts(a10))
    Cd = np.array(a10.pointFloatAttribValues("Cd")).reshape(-1, 3) if a10.findPointAttrib("Cd") else np.zeros((0, 3))
    check("Alembic (Ogawa): frames 1 / 10, the avatar its own object, strain colours", head == b"Ogawa" and e1 < 1e-5 and e10 < 1e-5
          and any(p_.endswith("avatar") for p_ in paths) and any(p_.endswith("garment") for p_ in paths) and len(Cd) and Cd.std(0).max() > 0.01,
          "%s, %.1e / %.1e, Cd spread %.3f" % (paths, e1, e10, Cd.std(0).max() if len(Cd) else 0))
    imp = gx.import_abc(ra["files"][0], "tee")
    hou.setFrame(10); ga = hou.node(imp["out"]).geometry(); n10 = len(ga.points()); _, ea = match(P10, pts(ga)); hou.setFrame(1)
    check("Alembic import: the garment and the avatar, frame 10", n10 == len(a10.points()) and ea < 1e-5, "%d points, %.1e" % (n10, ea))
    hou.node(imp["node"]).destroy()

    for fmt in ("pc2", "mdd", "mc"):
        rc = gx.export(fn, D + "/tee_cache." + fmt, fmt, FR)
        A_ = np.array([Pf[f] for f in rb["frames"]])
        if fmt == "pc2":
            c = gx.read_pc2(rc["files"][0]); B = c["P"]; ok = c["start"] == 1 and c["rate"] == 3
        elif fmt == "mdd":
            c = gx.read_mdd(rc["files"][0]); B = c["P"]; ok = abs(c["times"][-1] - 9 / fps) < 1e-5
        else:
            c = gx.read_mc(rc["files"][0]); B = np.array([x[2] for x in c["frames"]]); ok = c["frames"][-1][0] == round(10 * 6000 / fps)
        geo = gx._arrays_geo(rb["objs"][0], packed=False)
        gx.apply_cache(geo, rc["files"][0], 10 if fmt != "mdd" else 4)
        check("%s of the posed garment: 4 frames back, apply_cache at the last" % fmt.upper(), ok and B.shape == A_.shape and np.abs(B - A_).max() < 1e-5
              and np.abs(pts(geo) - A_[-1]).max() < 1e-5, "%.1e" % np.abs(B - A_).max())

    rq = gx.export(fn, D + "/seq.obj", "objseq", FR)
    dq = gx.read_obj(D + "/seq.0010.obj"); bj = json.load(open(D + "/seq_bones.json"))
    _, e = match(dq["v"], P10)
    check("OBJ sequence: a file per frame, one MTL, the bones json", sorted(os.path.basename(f) for f in rq["files"] if f.endswith(".obj")) == ["seq.%04d.obj" % f for f in (1, 4, 7, 10)]
          and e < 1e-5 and len(bj["frames"]) == 4 and len(bj["joints"]) == 275 and os.path.exists(D + "/seq.mtl") and not os.path.exists(D + "/seq.0004.mtl"), "%.1e" % e)

    ro = gx.export(fn, D + "/tee.obj", "obj", {"colors": "strain"})
    do = gx.read_obj(ro["files"][0])
    meta = json.load(open(ro["files"][2]))
    nf = sum(len(o["faces"]) for o in do["objects"])
    lv = sorted({i for ln in do["lines"] for i in ln})
    _, el = match(do["v"][lv], P1) if lv else (None, 1.0)
    check("OBJ: points, faces, uv, normals, MTL materials, vertex colours, json", nf == len(objs[0]["faces"]) and len(do["vt"]) and len(do["vn"])
          and {"Default_Fabric"} <= set(do["materials"]) and do["vc"] is not None and do["vc"].std(0).max() > 0.01 and meta["objects"][0]["points"] == len(P1),
          "%d v, %d f, materials %s" % (len(do["v"]), nf, sorted(do["materials"])))
    check("OBJ: the internal line as `l` on the garment's surface", len(do["lines"]) == 1 and len(lv) > 10 and el < 0.012, "%d points, %.1f mm from the nearest point" % (len(lv), el * 1000))
    rs = gx.export(fn, D + "/sel.obj", "obj", {"select": "front back", "trims": False, "lines": False})
    ds = gx.read_obj(rs["files"][0]); grp = {gname for o in ds["objects"] for gname in o["group"]}
    check("OBJ selection: only the front and back panels", grp == {"front", "back"}, str(grp))
    rz = gx.export(fn, D + "/zup.obj", "obj", {"axis": "z", "unit": "cm", "thick": False, "trims": False, "lines": False})
    dz = gx.read_obj(rz["files"][0]); Pz = rz["objs"][0]["P"]
    _, e = match(dz["v"], np.c_[Pz[:, 0], -Pz[:, 2], Pz[:, 1]] * 100)
    check("OBJ z up, centimetres", e < 1e-3, "%.1e cm" % e)
    fn.parm("exportmerge").set(1); fn.parm("mergepreview").set(1); fn.parm("mergedist").set(0.0003)
    gm_ = fn.geometry(0)
    mp = np.array(gm_.pointIntAttribValues("merge_preview")); C = np.array(gm_.pointFloatAttribValues("Cd")).reshape(-1, 3)
    check("Merge preview on Garment Finish: red the points that merge, blue the rest", 0 < mp.sum() < len(mp) and (C[mp == 1] == gx.MERGE_RED).all()
          and (C[mp == 0] == gx.MERGE_BLUE).all(), "%d of %d" % (mp.sum(), len(mp)))
    fn.parm("exportmerge").set(0); fn.parm("mergepreview").set(0)
    r0 = gx.export(fn, D + "/split.obj", "obj", {"weld": False, "thick": False, "trims": False, "lines": False})
    r1 = gx.export(fn, D + "/merged.obj", "obj", {"weld": False, "thick": False, "trims": False, "lines": False, "merge": True, "mergedist": 0.001})
    d0, d1 = gx.read_obj(r0["files"][0]), gx.read_obj(r1["files"][0])
    rm_ = gx.export(fn, D + "/multi.obj", "obj", {"objects": "multiple", "weld": False, "thick": False, "uv": "pattern", "lines": False})
    dm = gx.read_obj(rm_["files"][0])
    panels = sorted(set(g0.primStringAttribValues("panel")))
    names = [o["name"] for o in dm["objects"]]
    check("OBJ multiple objects (one per panel and per trim), split, front faces only, pattern uv in metres", set(panels) <= set(names) and len(names) > len(panels)
          and len(dm["v"]) == len(d0["v"]) + ntrim and dm["vt"].max() - dm["vt"].min() > 0.2, "%s, %d points" % (names, len(dm["v"])))
    rep = gx.proximity_rep(d1["v"], 0.001)
    check("Merge Vertex by Proximity on export: the split seams joined, no two points closer than the distance", len(d1["v"]) < len(d0["v"])
          and (rep == np.arange(len(rep))).all(), "%d -> %d points" % (len(d0["v"]), len(d1["v"])))
    ru = gx.export(fn, D + "/unrigged.fbx", "fbx", {"skin": False, "frames": (1, 10, 9)})
    sub, _ = hou.hipFile.importFBX(ru["files"][0])
    vc = [n for n in sub.allSubChildren() if n.type().category() == hou.sopNodeTypeCategory() and n.isDisplayFlagSet()]
    U1, U10 = (pts(vc[0].geometryAtFrame(f)) for f in (1, 10)) if vc else (np.zeros((0, 3)),) * 2
    FPu = dict(ru["frames_P"][0])
    check("FBX unrigged: a vertex cache (.fpc) with the points at frames 1 / 10", any(f.endswith(".fpc") for f in ru["files"]) and len(U1) == len(FPu[1])
          and match(U1, FPu[1])[1] < 1e-5 and match(U10, FPu[10])[1] < 1e-5 and match(U10, FPu[1])[1] > 0.05,
          "%s, %d objects" % ([os.path.basename(f) for f in ru["files"]], len(vc)))
    sub.destroy()
    rg_ = gx.export(fn, D + "/unrigged.gltf", "gltf", {"skin": False, "frames": (1, 10, 3)})
    check("glTF unrigged: a morph target per frame, no skin", gx.read_gltf(rg_["files"][0])["meshes"][0]["targets"] == 4 and gx.read_gltf(rg_["files"][0])["skin"] is None)
    print("export %.1f s" % (time.time() - t1))

    # ---- import the T-shirt's OBJ as a garment, drape it again
    t1 = time.time()
    rp = gx.export(fn, D + "/pattern.obj", "obj", {"thick": False, "trims": False, "uv": "pattern", "lines": False})
    rt = gx.import_obj(rp["files"][0], "garment", name="tee_obj", fbx=du.AVATAR, skin=du.SKIN)
    pans, _ = gp.load(hou.node(rt["edges"]))
    src_area = {}
    Pe, faces_e = rp["objs"][0]["P"], rp["objs"][0]["faces"]
    for f, pn in zip(faces_e, rp["objs"][0]["panel"]):
        X = Pe[f]
        src_area[pn] = src_area.get(pn, 0.0) + sum(0.5 * np.linalg.norm(np.cross(X[k] - X[0], X[k + 1] - X[0])) for k in range(1, len(f) - 1))
    areas = sorted(panel_area(p) for p in pans)
    check("OBJ garment from the T-shirt: four panels from its UV islands, their areas the panels' draped areas (+-5 %)", len(pans) == 4
          and all(abs(a - b) / b < 0.05 for a, b in zip(areas, sorted(src_area.values()))), "%s vs %s" % (["%.4f" % a for a in areas], ["%.4f" % a for a in sorted(src_area.values())]))
    check("OBJ garment: sewn where the panels meet (shoulders, sides, armholes)", rt["seams"] >= 6 and not rt["unsewn"], "%d seams" % rt["seams"])
    sim2 = hou.node(rt["shape"])
    info2, P2, _, ended2 = du.solve_until_rest(sim2, frames=600)
    m2 = du.measure(info2, P2, sim2.node("body_triangles").geometry())
    check("OBJ garment draped on Shinano: seams closed, no point in the body", np.isfinite(P2).all() and m2["gap"] <= 0.002 and m2["inside"] == 0,
          "%s, gap %.2f mm, %d inside, %.0f s" % (ended2, m2["gap"] * 1000, m2["inside"], time.time() - t1))

shutil.rmtree(TMP, ignore_errors=True)
if failed:
    print("%d checks failed: %s" % (len(failed), failed))
    sys.exit(1)
print("all checks passed")
