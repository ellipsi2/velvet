"""Headless checks of ladder stage 5 wave 5A: the output mesh, Rendering Thickness, UV layout, materials, Bake
Textures, UV Snapshot and export (Garment Finish: garment_finish.py, garment_retopo.py, garment_uv.py,
garment_bake.py, garment_material.py, garment_image.py; the materials of Garment Sim, Garment Pattern's panels, the
trims' and zippers' styles).  docs/md_comparison.md rows 427, 497, 505, 572, 573, 584 - 588, 590, 592, 605, 612, 697,
711, 712, 716, 770, 771, 781, 783, 798, 818 - 823, 852 - 857.

  materials  (no solver) fabric materials on Garment Sim: values and ranges, texture Width / Height / Angle with Keep
             Ratio, Delete Texture, Import All PBR Maps Once (name endings), Generate PBR Maps, Print on Fabric
             (layouts, .prt round trip), Express Cartoon (MToon); a panel's back / side fabric, Swap Front and Back,
             Rendering Thickness (Garment Pattern parameters -> garment_extra); Opacity 0: Alpha 0 on Garment Sim's
             output, the panel not picked by the 3D tools (garment_shape.visible_hit); button / buttonhole /
             topstitch style materials and a zipper's part materials as material_slot / shop_materialpath and
             velvet_materials on the TRIM output and Garment Finish's second output.
  drape      (GPU) the stage-1 T-shirt on Shinano's naked skin (drape_util.SKIN) with topstitches (one Render 3D with
             a normal map and Exaggerate, one Render Texture), a textured button and a buttonhole, prints, a toon
             sleeve fabric, the back of the front panel in another fabric and 2 mm Rendering Thickness on it; at rest
             it is kept on Garment Sim and Garment Finish makes from it:
               mesh       Triangle / Quad Grid / Quad Optimized: quad ratio, surface error (mm) to the drape, seams
                          matched (no point of a seam without its partner), welded, the shell closed and outward
                          (no open, non-manifold or flipped edges, volume > 0); Remesh, Lock Remesh Patterns, Undo
                          Remeshing
               thickness  front / back offset by the panel's thickness (both / front / back), side rows, Curved Side
                          Geometry (the bulge = curvature x thickness, at most 50 %), groups and material slots
               uv         packing (0 % texel overlap, gaps >= padding, inside the tiles, coverage), Lock Ratio off,
                          no rotation, 2 UDIM tiles, padding in pixels, Arrange as Pattern, Fit 0 - 1, Align, Flip,
                          Rotate, Move to Tile, Select Same Fabric / Sewn Patterns, back and side faces in tiles of
                          their own
               snapshot   PNG and JPEG: size, line colour, transparent / solid background, anti-aliasing, tile range
               bake       Diffuse / Normal / Roughness / Metallic / Opacity / Displacement: files, pixels, prints and
                          the texture topstitch in the diffuse, normals of the drape / seams / topstitches / the
                          fabric's map (Intensity sign), the four blendings, Edge Dilation in pixels and Infinite,
                          tiles 0 - 1 / selected / all
               export     glTF (materials, VRMC_materials_mtoon), USD (UsdPreviewSurface, velvet:mtoon:*), FBX + its
                          materials json; Houdini materials of the slots
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_retopo_uv_bake.py [materials] [drape]   (exit code 1 when a check fails)"""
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
import drape_util as du
import garment_tools as gtools
import garment_pattern as gp
import garment_shape as gs
import garment_trim as gt
import garment_zipper as gz
import garment_material as gm
import garment_image as gi
import garment_finish as gf
import garment_retopo as gr
import garment_uv as gu
import garment_bake as gb

SECTIONS = ("materials", "drape")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
failed = []
TMP = tempfile.mkdtemp(prefix="velvet_5a_").replace("\\", "/")
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except (ValueError, hou.Error):
        return True
    return False


def img(name, a):
    path = os.path.join(TMP, name).replace("\\", "/")
    gi.write(path, np.asarray(a, dtype=np.float32))
    return path


def test_images():
    """A checker base colour, its PBR maps by name, an unrelated map, a print and a stitch texture / normal map."""
    yy, xx = np.mgrid[0:64, 0:64]
    chk = ((xx // 8 + yy // 8) % 2).astype(np.float32)
    base = np.stack([0.2 + 0.6 * chk, 0.3 + 0.2 * chk, 0.7 - 0.3 * chk], -1)
    out = {"base": img("denim_basecolor.png", base)}
    nrm = np.stack([0.5 + 0.4 * np.sin(xx / 64 * 2 * np.pi * 4), np.full_like(chk, 0.5), np.full_like(chk, 0.9)], -1)
    out["normal"] = img("denim_normal.png", nrm)
    out["rough"] = img("denim_Roughness.png", np.stack([0.3 + 0.5 * chk] * 3, -1))
    out["metal"] = img("denim_metallic.png", np.stack([chk] * 3, -1))
    out["ao"] = img("denim_ao.png", np.stack([np.full_like(chk, 0.8)] * 3, -1))
    out["disp"] = img("denim_height.png", np.stack([chk] * 3, -1))
    out["alpha"] = img("denim_alpha.png", np.stack([np.full_like(chk, 0.9)] * 3, -1))
    img("other_normal.png", nrm)                          # another material's map: not taken
    r = np.hypot(xx - 31.5, yy - 31.5) < 26
    out["print"] = img("print_dot.png", np.stack([np.ones_like(chk), np.zeros_like(chk), np.zeros_like(chk), r.astype(np.float32)], -1))
    out["stex"] = img("stitch_tex.png", np.stack([np.ones_like(chk) * 0.1, np.ones_like(chk) * 0.9, np.ones_like(chk) * 0.2, np.ones_like(chk)], -1))
    out["snrm"] = img("stitch_normal.png", np.stack([0.5 + 0.45 * np.sin(xx / 64 * 2 * np.pi), np.full_like(chk, 0.5), np.full_like(chk, 0.85)], -1))
    out["btex"] = img("button_tex.png", np.stack([chk, chk * 0.5, 1 - chk], -1))
    return out


# ==== 1. materials (no solver)
if "materials" in want:
    print("== materials: fabric materials, panel sides, Opacity 0, trim and zipper materials")
    ims = test_images()
    r = gtools.make_chain(workspace=False)
    sim = hou.node(r["shape"])
    pat = hou.node(r["pattern"]).node("garment_pattern")
    m = gm.set_material(sim, "Default_Fabric", type="fabric_shiny", color=[0.9, 0.1, 0.1])
    check("Material type sets its roughness / metalness (Fabric Shiny 0.45, 0)", m["type"] == "fabric_shiny" and m["roughness"] == 0.45 and m["metallic"] == 0.0)
    m = gm.set_material(sim, "Default_Fabric", normalstrength=25.0, opacity=-1.0, roughness=0.6)
    check("ranges: Normal Intensity held to 10, opacity to 0 - 1", m["normalstrength"] == 10.0 and m["opacity"] == 0.0 and m["roughness"] == 0.6)
    gm.set_material(sim, "Default_Fabric", normalstrength=-10.0, opacity=1.0)
    check("Normal Intensity down to -10", gm.material_of(sim)["normalstrength"] == -10.0)
    check("a wrong type or key refused", raises(gm.set_material, sim, "Default_Fabric", type="glass") and raises(gm.set_material, sim, "Default_Fabric", shine=1))
    gm.set_material(sim, "Default_Fabric", texture=ims["base"], texsize=[0.2, 0.1], texlock=True)
    m = gm.set_texture_size(sim, "Default_Fabric", width=0.4)
    check("Texture Width with Keep Ratio: the height follows (0.2 x 0.1 -> 0.4 x 0.2)", np.allclose(m["texsize"], [0.4, 0.2]), str(m["texsize"]))
    m = gm.set_texture_size(sim, "Default_Fabric", height=0.1, lock=False)
    check("... Keep Ratio off: the width stays", np.allclose(m["texsize"], [0.4, 0.1]), str(m["texsize"]))
    m = gm.set_texture_size(sim, "Default_Fabric", angle=30.0)
    check("Texture Angle", m["texangle"] == 30.0)
    found = gm.find_pbr_maps(ims["base"])
    check("Import All PBR Maps Once: normal / roughness / metallic / ao / height / alpha found by name (any case), not another material's",
          found == {"normal": ims["normal"], "roughnessmap": ims["rough"], "metallicmap": ims["metal"], "ao": ims["ao"], "displacement": ims["disp"],
                    "opacitymap": ims["alpha"]}, json.dumps(found))
    vals = gm.import_pbr_maps(sim, "Default_Fabric", ims["base"])
    m = gm.material_of(sim)
    check("... set on the fabric with the base colour map", m["normal"] == ims["normal"] and m["roughnessmap"] == ims["rough"] and m["texture"].endswith("denim_basecolor.png"))
    gen = gm.generate_pbr_maps(sim, "Default_Fabric", strength=2.0)
    gn = gi.read(gen["normal"], 3)
    check("Generate PBR Maps: normal / roughness / displacement files from the texture, the normal map not flat",
          all(os.path.exists(p) for p in gen.values()) and float(np.abs(gn[..., 0] - 0.5).max()) > 0.05, json.dumps(gen))
    sim.parm("matfabric").set("Default_Fabric")
    gm.material_to_parms(sim)
    check("Garment Sim > Materials shows the fabric's values", np.allclose(sim.parmTuple("matcolor").eval(), (0.9, 0.1, 0.1)) and sim.evalParm("matnormal") == gen["normal"])
    sim.parm("matroughness").set(0.33)
    gm.material_from_parms(sim)
    check("... a parameter changed is stored on the fabric", abs(gm.material_of(sim)["roughness"] - 0.33) < 1e-6)
    gm.delete_texture(sim, "Default_Fabric")
    check("Delete Texture: the map goes, the colour stays", gm.material_of(sim)["texture"] == "" and gm.material_of(sim)["color"] == [0.9, 0.1, 0.1])
    # Print on Fabric
    i0 = gm.add_print(sim, "Default_Fabric", ims["print"], layout="Brick", size=[0.06, 0.06], spacing=[0.02, 0.02], angle=15.0)
    check("Print on Fabric added with its values", gm.material_of(sim)["prints"][i0]["layout"] == "Brick" and gm.material_of(sim)["prints"][i0]["angle"] == 15.0)
    check("a wrong print layout refused", raises(gm.add_print, sim, "Default_Fabric", ims["print"], layout="Spiral"))
    Q = np.stack(np.meshgrid(np.linspace(0, 0.4, 81), np.linspace(0, 0.4, 81)), -1).reshape(-1, 2)
    cov = {}
    for lay in gm.PRINT_LAYOUTS:
        p = gm.check_print({"image": "x", "layout": lay, "size": [0.06, 0.06], "spacing": [0.02, 0.02]})
        cov[lay] = gm.print_coverage(p, Q)[0]
    check("print layouts differ: Block / Half Drop / Brick / Diamond, Stripe only one row",
          len({c.tobytes() for c in cov.values()}) == 5 and cov["Stripe"].sum() < cov["Block"].sum() / 3,
          " ".join("%s %d" % (k, v.sum()) for k, v in cov.items()))
    prt = gm.save_print(sim, "Default_Fabric", i0, os.path.join(TMP, "dot.prt"))
    i1 = gm.open_print(sim, "Default_Fabric", prt)
    ps = gm.material_of(sim)["prints"]
    check(".prt saved and opened: the same print", i1 == 1 and ps[1] == ps[0])
    gm.delete_print(sim, "Default_Fabric", 1)
    check("Delete print", len(gm.material_of(sim)["prints"]) == 1)
    m = gm.set_mtoon(sim, "Default_Fabric", toony=0.7, shadecolor=[0.2, 0.3, 0.4], outlinemode="world", outlinewidth=0.002)
    check("Express Cartoon: Toon material with its MToon values", m["type"] == "toon" and m["mtoon"]["toony"] == 0.7 and m["mtoon"]["outlinemode"] == "world")
    ext = gm.vrm_mtoon(m)
    check("... as VRMC_materials_mtoon 1.0", ext["specVersion"] == "1.0" and ext["shadingToonyFactor"] == 0.7 and ext["outlineWidthMode"] == "worldCoordinates")
    check("a wrong MToon value refused", raises(gm.set_mtoon, sim, "Default_Fabric", outlinemode="thick"))
    # panel sides and Rendering Thickness on Garment Pattern
    pat.parm("proppanel").set("front")
    pat.parm("pfabricback").set("Lining")
    pat.parm("pfabricside").set("Edge")
    pat.parm("prthick").set(0.002)
    gm.panel_material_from_parms(pat)
    fp = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    extra = json.loads(sim.geometry(0).attribValue("garment_extra") or "{}")
    check("Fabric Front/Back/Side and Rendering Thickness kept on the panel and passed down (garment_extra)",
          fp.get("fabric_back") == "Lining" and fp.get("fabric_side") == "Edge" and fp.get("rthick") == 0.002
          and extra["panels"]["front"].get("fabric_back") == "Lining" and extra["panels"]["front"].get("rthick") == 0.002, json.dumps(extra.get("panels", {}).get("front")))
    gm.swap_from_parms(pat)
    fp = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    check("Swap Front and Back: Lining in front, Default_Fabric behind", fp.get("fabric") == "Lining" and fp.get("fabric_back") == "Default_Fabric"
          and pat.evalParm("pfabricback") == "Default_Fabric", json.dumps({k: fp.get(k) for k in ("fabric", "fabric_back")}))
    gm.swap_front_back(pat, ["front"])
    # Opacity 0: hidden and not picked
    gs.add_fabric(sim, "Ghost")
    gp.set_panel_fabric(pat, ["back"], "Ghost")
    gm.set_material(sim, "Ghost", opacity=0.0)
    geo = sim.geometry(0)
    names = np.array(geo.primStringAttribValues("panel"))
    alpha = np.array(geo.primFloatAttribValues("Alpha"))
    check("Opacity 0: the panel's prims Alpha 0 on Garment Sim's output, the others 1", (alpha[names == "back"] == 0).all() and (alpha[names == "front"] == 1).all())
    check("... it is in hidden_panels", gm.hidden_panels(sim) == {"back"})
    P = np.array([p.position() for p in geo.points()])
    patch = np.array(geo.pointStringAttribValues("patch"))
    cb, cf = P[patch == "back"].mean(0), P[patch == "front"].mean(0)
    o = cb + (cb - cf) * 2.0
    prim, hit = gs.visible_hit(geo, o, cf - o)
    p0, n0, w0 = hou.Vector3(), hou.Vector3(), hou.Vector3()
    raw = geo.intersect(hou.Vector3(*o), hou.Vector3(*(cf - o)), p0, n0, w0)
    check("... a ray through it picks the panel behind (the 3D tools skip it)", raw >= 0 and geo.prim(raw).attribValue("panel") == "back"
          and prim >= 0 and geo.prim(prim).attribValue("panel") == "front")
    gm.set_material(sim, "Ghost", opacity=1.0)
    # trims' materials
    P_, nextid = gp.load(pat)
    c = [nextid]
    fr = next(p for p in P_ if p["name"] == "front")
    pts = np.array([q for o_ in gp.outline(fr) for q in o_[3]])
    lo, hi = pts.min(0), pts.max(0)
    mid = (lo + hi) / 2
    b = gt.add(P_, c, "button", "front", tuple(mid))
    h = gt.add(P_, c, "hole", "front", (mid[0], mid[1] + 0.05))
    t = gt.add_stitch(P_, c, [gtools._edge_near(fr, (mid[0], lo[1]))])
    gp.store(pat, P_, c[0])
    styles = gt.load_styles(pat)
    gt.set_style(pat, "button", gt.DEFAULT["button"], texture=ims["btex"], gloss=0.9, mattype="metal", threadcolor=[0.1, 0.2, 0.3])
    gt.set_style(pat, "stitch", gt.DEFAULT["stitch"], gloss=0.6, normalstrength=-12.0, exaggerate=True, render="3d")
    st = gt.style_of(gt.load_styles(pat), "stitch", gt.DEFAULT["stitch"])
    check("topstitch style: Normal Intensity held to -10, Exaggerate kept", st["normalstrength"] == -10.0 and st["exaggerate"] is True)
    check("a wrong Render of a topstitch refused", raises(gt.set_style, pat, "stitch", gt.DEFAULT["stitch"], render="paint"))
    tg = sim.geometry(1)
    kinds = tg.primStringAttribValues("trimkind")
    slots = tg.primStringAttribValues("material_slot")
    paths = tg.primStringAttribValues("shop_materialpath")
    mats = json.loads(tg.attribValue("velvet_materials"))
    by = {k: {s for k_, s in zip(kinds, slots) if k_ == k} for k in set(kinds)}
    check("TRIM: buttons, threads, buttonholes and topstitches name their materials (material_slot, shop_materialpath)",
          all(by.get(k) for k in ("button", "thread", "hole", "stitch")) and all(s for s in slots) and all(p == gm.mat_path(s) for p, s in zip(paths, slots)),
          json.dumps({k: sorted(v) for k, v in by.items()}))
    bm = mats[next(iter(by["button"]))]
    th_ = mats[next(iter(by["thread"]))]
    check("... the button's material: texture, metal, gloss 0.9 -> roughness 0.1; its thread its own colour",
          bm["texture"] == ims["btex"] and bm["metallic"] == 1.0 and abs(bm["roughness"] - 0.1) < 1e-6 and th_["color"] == [0.1, 0.2, 0.3], json.dumps(bm)[:200])
    has_uv = tg.findVertexAttrib("uv") is not None
    check("... a textured button has uv", has_uv)
    gt.set_style(pat, "stitch", gt.DEFAULT["stitch"], render="texture")
    tg = sim.geometry(1)
    check("Render Texture: no 3D thread on the TRIM output (it is baked)", "stitch" not in tg.primStringAttribValues("trimkind"))
    fin_node = hou.node(r["finish"])
    t2 = fin_node.geometry(1)
    check("Garment Finish's second output: the trims with their slots and materials", t2 is not None and all(t2.primStringAttribValues("material_slot"))
          and json.loads(t2.attribValue("velvet_materials")).keys() >= set(t2.primStringAttribValues("material_slot")))
    # zipper part materials (the skirt's side zipper, no solver)
    if os.path.exists(du.AVATAR):
        rs = gtools.make_chain(workspace=False, garment="skirt", fbx=du.AVATAR, skin=du.SKIN)
        ssim = hou.node(rs["shape"])
        data = gz.load(ssim)
        zst = data["zippers"][0]["style"]
        gz.set_style(data, zst, type="metal", materials={"slider": {"color": [1.0, 0.0, 0.0], "gloss": 0.95}, "tape": {"texture": ims["base"]}})
        gz.store(ssim, data)
        zg = ssim.geometry(1)
        parts = zg.primStringAttribValues("zippart")
        zs = zg.primStringAttribValues("material_slot")
        zm = json.loads(zg.attribValue("velvet_materials"))
        per = {}
        for p_, s_ in zip(parts, zs):
            if p_:
                per.setdefault(p_, set()).add(s_)
        sl = zm[next(iter(per["slider"]))]
        tp = zm[next(iter(per["tape"]))]
        tt = zm[next(iter(per["teeth"]))]
        check("zipper: tape, teeth, slider, puller, stoppers each name their part's material", all(per.get(k) for k in ("tape", "teeth", "slider", "puller", "topstop", "bottomstop"))
              and per["topstop"] == per["bottomstop"] and all(s.endswith(("_tape", "_teeth", "_slider", "_puller", "_stopper")) for v in per.values() for s in v),
              json.dumps({k: sorted(v) for k, v in per.items()}))
        check("... the slider red and glossy, metal (type Metal), the tape its texture and not metal, the teeth metal",
              sl["color"] == [1.0, 0.0, 0.0] and abs(sl["roughness"] - 0.05) < 1e-6 and sl["metallic"] == 1.0 and tp["texture"] == ims["base"] and tp["metallic"] == 0.0 and tt["metallic"] == 1.0)
        check("a wrong zipper part material refused", raises(gz.set_style, data, zst, materials={"zip": {"color": [1, 0, 0]}}))
        hou.node(rs["garment"]).destroy(); hou.node(rs["pattern"]).destroy()
    hou.node(r["garment"]).destroy(); hou.node(r["pattern"]).destroy()


# ==== 2. the draped T-shirt through Garment Finish
def fin_of(node):
    return gf.compute(node)


def set_parms(node, **kw):
    for k, v in kw.items():
        p = node.parmTuple(k)
        p.set(v if isinstance(v, (list, tuple)) else (v,))


if "drape" in want and os.path.exists(du.AVATAR):
    print("== drape: the T-shirt on the avatar, Garment Finish")
    ims = test_images()
    t0 = time.time()
    r = gtools.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    sim, fn = hou.node(r["shape"]), hou.node(r["finish"])
    pat = hou.node(r["pattern"]).node("garment_pattern")
    # trims: a 3D topstitch with a normal map and Exaggerate on the back's hem, a texture topstitch on the front's hem,
    # a textured button and a buttonhole on the front
    P_, nextid = gp.load(pat)
    c = [nextid]
    def hem(name):
        p = next(q for q in P_ if q["name"] == name)
        pts = np.array([q for o_ in gp.outline(p) for q in o_[3]])
        lo, hi = pts.min(0), pts.max(0)
        return p, lo, hi
    fr, lo, hi = hem("front")
    gt.add(P_, c, "button", "front", ((lo[0] + hi[0]) / 2, lo[1] + 0.10))
    gt.add(P_, c, "hole", "front", ((lo[0] + hi[0]) / 2, lo[1] + 0.18))
    s_tex = gt.add_stitch(P_, c, [gtools._edge_near(fr, ((lo[0] + hi[0]) / 2, lo[1]))])
    bk, blo, bhi = hem("back")
    s_3d = gt.add_stitch(P_, c, [gtools._edge_near(bk, ((blo[0] + bhi[0]) / 2, blo[1]))])
    gp.store(pat, P_, c[0])
    sty = gt.add_style(pat, "stitch", "Painted")
    gt.set_style(pat, "stitch", sty, render="texture", texture=ims["stex"], color=[0.1, 0.9, 0.2], thickness=0.0015)
    gt.set_style(pat, "stitch", gt.DEFAULT["stitch"], normalmap=ims["snrm"], normalstrength=3.0, exaggerate=True, exdepth=0.0008, exwidth=0.002, exstrength=2.0)
    P_, nextid = gp.load(pat)
    for p in P_:
        for t in p.get("stitches") or ():
            if t["tid"] == s_tex["tid"]:
                t["style"] = sty
    gp.store(pat, P_, nextid)
    gt.set_style(pat, "button", gt.DEFAULT["button"], texture=ims["btex"])
    # fabrics: the body denim with its PBR maps and a Brick print on the front; the sleeves a toon fabric; the front's
    # back a lining; 2 mm Rendering Thickness on the front
    gs.add_fabric(sim, "Sleeve")
    gp.set_panel_fabric(pat, ["sleeve_l", "sleeve_r"], "Sleeve")
    gm.import_pbr_maps(sim, "Default_Fabric", ims["base"])
    gm.set_material(sim, "Default_Fabric", texsize=[0.08, 0.08], normalstrength=2.0, dispscale=0.0005)
    gm.add_print(sim, "Default_Fabric", ims["print"], layout="Brick", size=[0.05, 0.05], spacing=[0.03, 0.03], face="front")
    gm.set_mtoon(sim, "Sleeve", toony=0.8, shadecolor=[0.3, 0.2, 0.5], outlinemode="screen", outlinewidth=0.003)
    gm.set_material(sim, "Sleeve", color=[0.2, 0.4, 0.9])
    gm.set_material(sim, "Lining", color=[0.9, 0.9, 0.6], roughness=0.4, metallic=0.2)
    gm.set_panel_fabrics(pat, ["front"], back="Lining")
    gm.set_render_thickness(pat, ["front"], 0.002)
    print("set up %.1f s" % (time.time() - t0))
    info, P, hdr, ended = du.solve_until_rest(sim)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check("T-shirt with trims: at rest, seams closed, no point in the body", "(at rest)" in ended and m["gap"] <= 0.002 and m["inside"] == 0,
          "%s, gap %.4f m, %d inside" % (ended, m["gap"], m["inside"]))
    gs._put(sim, "kept", np.arange(len(P), dtype=np.int32), P.astype(np.float32), "test: draped")
    g0 = sim.geometry(0)
    Pd = np.frombuffer(g0.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    check("the drape kept on Garment Sim", np.abs(Pd - P).max() < 1e-5)
    print("draped %.1f s" % (time.time() - t0))

    # ---- mesh
    res = {}
    for mode, kw in (("triangle", {}), ("quadgrid", {"quadsize": 0.02}), ("quadopt", {"targetpolys": 3000})):
        set_parms(fn, meshmode=mode, **kw)
        t1 = time.time()
        geo = fn.geometry(0)
        st = json.loads(geo.attribValue("velvet_finish"))
        res[mode] = st
        print("%s: %.1f s, %s" % (mode, time.time() - t1, json.dumps({k: st[k] for k in ("surface_faces", "faces", "quad_ratio", "seam_pairs", "seam_unmatched",
                                                                                       "surface_error_mm", "shell")})))
        check("%s: seams matched (no unmatched seam point) and welded (pairs within 2 mm on the drape)" % mode, st["seam_unmatched"] == 0 and st["seam_pairs"] > 0
              and st["seam_gap"] <= 0.002, "%d pairs, gap %.4f m" % (st["seam_pairs"], st["seam_gap"]))
        sh = st["shell"]
        check("%s: thick shell closed and outward (no open / non-manifold / flipped edge, volume > 0)" % mode,
              sh["open"] == 0 and sh["nonmanifold"] == 0 and sh["flipped"] == 0 and sh["volume"] > 0, json.dumps(sh))
        # chord error of a cell over a fold: bounded by half the cell (Quad Grid 20 mm cells -> 10 mm), mean under 1 mm
        bound = {"triangle": 1e-6, "quadgrid": 0.5 * kw.get("quadsize", 0.0) * 1000.0, "quadopt": 6.0}[mode]
        check("%s: surface error to the drape (max <= %.1f mm, mean <= 1 mm)" % (mode, bound),
              st["surface_error_mm"]["max"] <= bound and st["surface_error_mm"]["mean"] <= 1.0,
              "max %.3f mm, mean %.3f mm" % (st["surface_error_mm"]["max"], st["surface_error_mm"]["mean"]))
    check("quad ratio: Triangle 0, Quad Grid mostly quads, Quad Optimized all quads",
          res["triangle"]["quad_ratio"] == 0.0 and res["quadgrid"]["quad_ratio"] >= 0.7 and res["quadopt"]["quad_ratio"] == 1.0,
          "%.3f %.3f %.3f" % (res["triangle"]["quad_ratio"], res["quadgrid"]["quad_ratio"], res["quadopt"]["quad_ratio"]))
    check("Quad Optimized: Target Polygons 3000 -> within 15 %", abs(res["quadopt"]["surface_faces"] - 3000) <= 450, str(res["quadopt"]["surface_faces"]))
    set_parms(fn, targetpolys=1200)
    n1200 = json.loads(fn.geometry(0).attribValue("velvet_finish"))["surface_faces"]
    check("... Target Polygons 1200 -> within 15 %", abs(n1200 - 1200) <= 180, str(n1200))
    # Remesh / Lock Remesh Patterns / Undo Remeshing
    gf.remesh(fn)
    topo1 = fn.evalParm("remeshtopo")
    st1 = json.loads(fn.geometry(0).attribValue("velvet_finish"))
    set_parms(fn, meshmode="triangle", targetpolys=3000)
    st_kept = json.loads(fn.geometry(0).attribValue("velvet_finish"))
    check("Remesh: the kept topology stays when the settings change", st_kept["surface_faces"] == st1["surface_faces"] and st_kept["quad_ratio"] == 1.0)
    fn.parm("lockpanels").set("front")
    gf.remesh(fn)
    topo2 = json.loads(fn.evalParm("remeshtopo"))
    t1j = json.loads(topo1)
    st2 = json.loads(fn.geometry(0).attribValue("velvet_finish"))
    others = [n for n in topo2["panels"] if n != "front"]
    check("Lock Remesh Patterns: the front keeps its quads, the others remeshed as Triangle",
          topo2["panels"]["front"] == t1j["panels"]["front"] and all(len(f) == 3 for n in others for f in topo2["panels"][n]["faces"]))
    check("... the mixed seams conformed: none unmatched, the shell closed", st2["seam_unmatched"] == 0 and st2["shell"]["open"] == 0 and st2["shell"]["nonmanifold"] == 0,
          "%d points put on seams" % st2["seam_inserted"])
    gf.undo_remesh(fn)
    check("Undo Remeshing: the topology before", json.loads(fn.evalParm("remeshtopo")) == t1j)
    gf.undo_remesh(fn)
    check("... and again: no kept topology (the settings' remesh)", fn.evalParm("remeshtopo") == "")
    fn.parm("lockpanels").set("")
    set_parms(fn, meshmode="quadopt", targetpolys=3000)

    # ---- thickness
    fin = fin_of(fn)
    geo = fn.geometry(0)
    st = json.loads(geo.attribValue("velvet_finish"))
    W = st["surface_points"]
    Pg = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    d = np.linalg.norm(Pg[:W] - Pg[W:2 * W], axis=1)
    tv = fin["tvals"]
    check("Add Pattern Thickness: front and back faces the panel's thickness apart (0.5 mm of the fabric, 2 mm on the front)",
          np.abs(d - tv).max() < 2e-6 and abs(tv.min() - 0.0005) < 1e-9 and abs(tv.max() - 0.002) < 1e-9, "%.3f - %.3f mm" % (d.min() * 1000, d.max() * 1000))
    kinds = geo.primStringAttribValues("side")
    grp = {k: len(geo.findPrimGroup(k).prims()) for k in ("front", "back", "side")}
    check("groups front / back / side and prim side", grp == {k: kinds.count(k) for k in grp} and grp["front"] == grp["back"] > 0 and grp["side"] > 0, json.dumps(grp))
    pn = np.array(geo.primStringAttribValues("panel"))
    fab = np.array(geo.primStringAttribValues("material_slot"))
    kind = np.array(kinds)
    check("material slots: the front panel's back faces Lining, its front Default_Fabric, the sleeves Sleeve; shop_materialpath per slot",
          set(fab[(pn == "front") & (kind == "back")]) == {"Lining"} and set(fab[(pn == "front") & (kind == "front")]) == {"Default_Fabric"}
          and set(fab[pn == "sleeve_l"]) == {"Sleeve"} and all(p == gm.mat_path(s) for p, s in zip(geo.primStringAttribValues("shop_materialpath"), fab)))
    vm = json.loads(geo.attribValue("velvet_materials"))
    check("velvet_materials: every slot's material (the toon sleeve's MToon)", set(vm) == set(fab) and vm["Sleeve"]["type"] == "toon" and vm["Sleeve"]["mtoon"]["toony"] == 0.8)
    # Houdini's own normals agree with the front / back / side faces' vertex normals
    agree = []
    for pr in list(geo.prims())[::25]:
        nv = np.mean([v.attribValue("N") for v in pr.vertices()], axis=0)
        agree.append(float(np.dot(np.array(pr.normal()), nv / max(np.linalg.norm(nv), 1e-12))))
    check("Houdini's face normals point as the faces' N (front out of the front, back behind, sides out)", np.mean(agree) > 0.9 and np.min(agree) > 0.0,
          "mean %.3f min %.3f" % (np.mean(agree), np.min(agree)))
    # side rows and Curved Side Geometry: the middle row bulges curvature x thickness from the front-back chord
    def bulge(fz):
        Wn = fz["stats"]["surface_points"]
        Pz = fz["P"]
        out, rows = [], set()
        for i, k_ in enumerate(fz["kind"]):
            if k_ != "side":
                continue
            for pid, (v, k, S_) in zip(fz["faces"][i], fz["corner"][i]):
                rows.add(S_)
                if 0 < k < S_:
                    a_, b_ = Pz[v], Pz[v + Wn]
                    e = (b_ - a_) / max(np.linalg.norm(b_ - a_), 1e-12)
                    x = Pz[pid] - a_
                    out.append(np.linalg.norm(x - e * (x @ e)) / fz["tvals"][v])
        return (max(out) if out else 0.0), rows
    got = {}
    for curv, sub, on in ((0.5, 4, 1), (0.25, 4, 1), (0.5, 1, 0)):
        set_parms(fn, curvature=curv, sidesubdiv=sub, curved=on)
        fz = fin_of(fn)
        got[(curv, sub, on)] = bulge(fz) + (fz["stats"]["shell"],)
    b5, r5, sh5 = got[(0.5, 4, 1)]
    b25, r25, _ = got[(0.25, 4, 1)]
    b0, r0, sh0 = got[(0.5, 1, 0)]
    check("Curved Side Geometry: 4 side rows, the middle bulging 50 % / 25 % of the thickness, still closed",
          r5 == {4} and abs(b5 - 0.5) < 1e-3 and abs(b25 - 0.25) < 1e-3 and sh5["open"] == 0 and sh5["volume"] > 0, "%.4f %.4f" % (b5, b25))
    check("... off: one flat side row", r0 == {1} and b0 == 0.0 and sh0["open"] == 0)
    thk = gr.thicken(fin["surface"], fin["surface_faces"], fin["tvals"], "both", 0.9, 4)
    fz = {"stats": {"surface_points": len(fin["surface"])}, "P": thk["P"], "kind": thk["kind"], "faces": thk["faces"], "corner": thk["corner"], "tvals": fin["tvals"]}
    check("... curvature held to 50 % of the thickness", abs(bulge(fz)[0] - 0.5) < 1e-3)
    for dirn in ("front", "back"):
        set_parms(fn, thickdir=dirn, curvature=0.5, sidesubdiv=3, curved=1)
        fz = fin_of(fn)
        Wn = fz["stats"]["surface_points"]
        on_surface = np.abs(fz["P"][Wn:2 * Wn] - fz["surface"]).max() if dirn == "front" else np.abs(fz["P"][:Wn] - fz["surface"]).max()
        dd = np.linalg.norm(fz["P"][:Wn] - fz["P"][Wn:2 * Wn], axis=1)
        check("Direction %s: the %s faces on the draped surface, the thickness all to the %s, closed" % (dirn, "back" if dirn == "front" else "front", dirn),
              on_surface < 1e-9 and np.abs(dd - fz["tvals"]).max() < 2e-6 and fz["stats"]["shell"]["open"] == 0 and fz["stats"]["shell"]["volume"] > 0)
    set_parms(fn, thickdir="both", addthick=0)
    fz = fin_of(fn)
    check("Add Pattern Thickness off: one surface of front faces (its border open)", set(fz["kind"]) == {"front"} and fz["stats"]["surface"]["open"] > 0)
    set_parms(fn, addthick=1)
    print("thickness %.1f s" % (time.time() - t0))

    # ---- uv
    fin = fin_of(fn)
    u = fin["stats"]["uv"]
    pad = fn.evalParm("uvpadding")
    check("UV Packing: no island overlaps another (exact outlines) and no texel is covered twice, in every tile",
          not u["overlaps"] and all(v == 0.0 for v in u["texel_overlap"].values()), json.dumps(u["texel_overlap"]))
    check("... islands at least Padding apart, inside their tile", u["min_gap"] >= pad and not u["outside"], "gap %.4f (padding %.4f)" % (u["min_gap"], pad))
    check("... coverage of 1001 over 55 %", u["coverage"]["1001"] > 0.55, "%.3f" % u["coverage"]["1001"])
    check("back UV in its own tile (1002), side strips in 1003", u["back_tile_shift"] == 1 and u["side_tile"] == 2
          and {"1001", "1002", "1003"} <= set(u["texel_overlap"]))
    Ufr = [x for x, k in zip(fin["uv"], fin["kind"]) if k == "front"]
    Ubk = [x for x, k in zip(fin["uv"], fin["kind"]) if k == "back"]
    check("... the back faces' uv: the front's one tile over (each back face the front face it backs, wound the other way)",
          len(Ufr) == len(Ubk) and all(np.allclose(b_[::-1] - [1.0, 0.0], f_, atol=1e-12) for f_, b_ in zip(Ufr, Ubk)))
    scl = {n: r["scale"] for n, r in fin["layout"].items()}
    check("Lock Ratio: one scale for every island", len({round(v, 9) for v in scl.values()}) == 1, json.dumps(scl))
    set_parms(fn, lockratio=0)
    u2 = fin_of(fn)
    check("Lock Ratio off: islands grown on their own, still no overlap, more of the tile covered",
          len({round(r["scale"], 9) for r in u2["layout"].values()}) > 1 and not u2["stats"]["uv"]["overlaps"] and u2["stats"]["uv"]["coverage"]["1001"] > u["coverage"]["1001"],
          "%.3f" % u2["stats"]["uv"]["coverage"]["1001"])
    set_parms(fn, lockratio=1, uvrotate=0)
    u3 = fin_of(fn)
    check("Allow Rotation off: every island unturned", all(r["rot"] == 0.0 for r in u3["layout"].values()) and not u3["stats"]["uv"]["overlaps"])
    set_parms(fn, uvrotate=1, uvtiles=2)
    u4 = fin_of(fn)
    tiles = {r["tile"] for r in u4["layout"].values()}
    check("UDIM: 2 tiles for the front islands (1001, 1002), the back in 1003 - 1004, larger scale", tiles == {0, 1} and u4["stats"]["uv"]["back_tile_shift"] == 2
          and min(r["scale"] for r in u4["layout"].values()) > max(scl.values()) and not u4["stats"]["uv"]["overlaps"],
          json.dumps({n: r["tile"] for n, r in u4["layout"].items()}))
    set_parms(fn, uvtiles=1, uvpadunit="px", uvpadding=16, uvpadres=1024)
    u5 = fin_of(fn)
    check("Padding in pixels: 16 px at 1024 = 0.0156 uv between islands", u5["stats"]["uv"]["min_gap"] >= 16 / 1024.0, "%.4f" % u5["stats"]["uv"]["min_gap"])
    set_parms(fn, uvpadunit="uv", uvpadding=0.008)
    set_parms(fn, uvmode="pattern")
    u6 = fin_of(fn)
    q0 = {n: i["q"].min(0) for n, i in u6["islands"].items()}
    o6 = {n: np.array(r["offset"]) for n, r in u6["layout"].items()}
    s6 = u6["layout"]["front"]["scale"]
    rel = [np.allclose((o6[n] - o6["front"]) / s6, q0[n] - q0["front"], atol=1e-9) for n in o6]
    check("Arrange as Pattern: the islands where the panels lie in 2D (one scale, unturned), inside 0 - 1", all(rel) and not u6["stats"]["uv"]["outside"])
    set_parms(fn, uvmode="pack")
    fn.parm("uvsel").set("front back")
    lay = gf.uv_edit(fn, "align", "left")
    isl = fin_of(fn)["islands"]
    lf = gu.bbox(isl, lay, ["front"])[0][0]; lb = gu.bbox(isl, lay, ["back"])[0][0]
    check("Align Left: the selected islands' left sides together; the layout kept (Edited)", abs(lf - lb) < 1e-9 and fn.evalParm("uvmode") == "stored")
    before = gu.bbox(isl, lay, ["front"])
    lay = gf.uv_edit(fn, "fliph")
    after = gu.bbox(isl, lay, ["front"])
    uvf = gu.transform(isl["front"]["q"], lay["front"])
    check("Flip Horizontal: mirrored in place", lay["front"]["flip"] is True and np.allclose(before[0], after[0]) and np.allclose(before[1], after[1]))
    lay = gf.uv_edit(fn, "rotate", 90)
    check("Rotate 90", lay["front"]["rot"] % 360 in (90.0, 270.0))
    lay = gf.uv_edit(fn, "fit")
    lo_, hi_ = gu.bbox(isl, lay, ["front", "back"])
    check("Fit 0 - 1: the selection fills its tile (largest side 1 - 2 padding)", abs((hi_ - lo_).max() - (1 - 2 * 0.008)) < 1e-9 and lo_.min() >= 0 and hi_.max() <= 1)
    lay = gf.uv_edit(fn, "tile", 1003)
    check("Move to Tile: UDIM 1003", lay["front"]["tile"] == 2 and lay["back"]["tile"] == 2)
    gf.uv_edit(fn, "pack")
    fz = fin_of(fn)
    check("Pack of the selection around the others: no overlap", not fz["stats"]["uv"]["overlaps"] and all(v == 0 for v in fz["stats"]["uv"]["texel_overlap"].values()))
    fn.parm("uvsel").set("sleeve_l")
    check("Select Same Fabric: both sleeves", gf.select_same(fn) == ["sleeve_l", "sleeve_r"])
    fn.parm("uvsel").set("sleeve_l")
    check("Select Sewn Patterns: the sleeve and all sewn to it (the whole T-shirt)", gf.select_sewn(fn) == ["back", "front", "sleeve_l", "sleeve_r"])
    fn.parm("uvsel").set("")
    fn.parm("uvlayout").set("")
    set_parms(fn, uvmode="pack")
    fin = fin_of(fn)

    # ---- UV Snapshot
    p1, a1 = gf.snapshot(fn, os.path.join(TMP, "snap.png"))
    set_parms(fn, snapres=512, snapcolor=(1.0, 0.0, 0.0), snapbg="solid", snapbgcolor=(0.0, 0.0, 1.0), snaptiles=(0, 0, 2, 0), snapaa=0, snapwidth=2.0)
    p2, a2 = gf.snapshot(fn, os.path.join(TMP, "snap.jpg"))
    r1 = gi.read(p1)
    r2 = gi.read(p2, 3)
    a = r1[..., 3]
    check("UV Snapshot PNG: 2048 x 2048, transparent background, black lines, anti-aliased (partial alpha)",
          r1.shape == (2048, 2048, 4) and a.min() == 0.0 and a.max() == 1.0 and ((a > 0.05) & (a < 0.95)).any() and r1[a > 0.99][:, :3].max() < 0.01,
          "%s lines %.3f" % (r1.shape, (a > 0).mean()))
    lines = (r2[..., 0] > 0.6) & (r2[..., 2] < 0.4)
    bg = (r2[..., 2] > 0.6) & (r2[..., 0] < 0.4)
    check("UV Snapshot JPEG: 3 tiles wide (1536 x 512), red lines on blue, lines in each tile",
          r2.shape == (512, 1536, 3) and bg.mean() > 0.5 and all(lines[:, k * 512:(k + 1) * 512].any() for k in range(3)), "lines %.3f bg %.3f" % (lines.mean(), bg.mean()))
    check("... no anti-aliasing: the PNG of the same settings has only line or background", len(np.unique(np.round(a2[..., 0], 3))) <= 2)
    print("uv / snapshot %.1f s" % (time.time() - t0))

    # ---- bake
    set_parms(fn, bakedir=os.path.join(TMP, "bake"), bakename="tee", bakeres=1024, baketiles="all", bakedilation=8, bakeinfinite=0, bakeblend="RNM")
    br = gf.bake(fn)
    files = br["files"]
    check("Bake Textures: Diffuse / Normal / Roughness / Metallic / Opacity / Displacement for 1001 - 1003",
          all(set(files[m]) == {1001, 1002, 1003} for m in gb.MAPS) and all(os.path.exists(p) for v in files.values() for p in v.values()))
    s1 = br["stats"]["tiles"][1001]
    dif = gi.read(files["Diffuse"][1001], 3)
    check("Diffuse: the fabric's texture (not one colour) over 55 % of the tile", s1["Diffuse"]["nonblank"] > 0.55 and float(dif.reshape(-1, 3).std(0).max()) > 0.05)
    check("... the print (red Brick dots) and the texture topstitch (green) drawn", s1.get("print_texels", 0) > 1000 and s1.get("stitch_diffuse_texels", 0) > 50,
          "print %d, stitch %d texels" % (s1.get("print_texels", 0), s1.get("stitch_diffuse_texels", 0)))
    nm = gi.read(files["Normal"][1001], 3) * 2 - 1
    cov = gi.read(files["Opacity"][1001], 1)[..., 0] > 0
    check("Normal: tangent space (z up) where the garment is, bent by the drape, seams, topstitches and the fabric's map",
          float(nm[..., 2][cov].mean()) > 0.7 and s1.get("drape_texels", 0) > 0 and s1.get("seam_texels", 0) > 0 and s1.get("fabric_normal_texels", 0) > 0
          and s1.get("stitch_texels", 0) > 0, json.dumps(dict({k: s1.get(k) for k in ("drape_texels", "seam_texels", "stitch_texels", "fabric_normal_texels", "drape_mean_tilt_deg")},
                                                               mean_z=round(float(nm[..., 2][cov].mean()), 3))))
    rough = gi.read(files["Roughness"][1001], 1)[..., 0]
    met = gi.read(files["Metallic"][1002], 1)[..., 0]
    disp = gi.read(files["Displacement"][1001], 1)[..., 0]
    check("Roughness from the map (several values), Metallic of the lining on the back tile, Displacement not flat",
          len(np.unique(np.round(rough[cov], 2))) > 3 and met.max() > 0.1 and float(disp.std()) > 0.005)
    check("Edge Dilation 8 px: the padding filled around the islands", s1["padded"] > 0 and s1["padcoverage"] < 1.0, "%d texels" % s1["padded"])
    set_parms(fn, bakeinfinite=1, bakename="tee_inf", baketiles="01")
    bi = gf.bake(fn)
    check("Edge Dilation Infinite: every texel filled; 0 - 1 tile only", bi["stats"]["tiles"][1001]["padcoverage"] == 1.0 and set(bi["files"]["Diffuse"]) == {1001})
    set_parms(fn, bakeinfinite=0, baketiles="selected", bakeselected="1003", bakename="tee_sel")
    bs = gf.bake(fn)
    check("Selected UDIM: only 1003 (the side strips)", set(bs["files"]["Diffuse"]) == {1003})
    # normal map blending and the sources
    set_parms(fn, baketiles="01", bakeres=512)
    outs = {}
    for blend in gb.BLENDS:
        set_parms(fn, bakeblend=blend, bakename="b_" + blend)
        outs[blend] = gi.read(gf.bake(fn)["files"]["Normal"][1001], 3)
    diffs = [float(np.abs(outs[a_] - outs[b_]).max()) for i_, a_ in enumerate(gb.BLENDS) for b_ in gb.BLENDS[i_ + 1:]]
    check("Normal Map Blending RNM / UDN / Linear / Overlay: four different results", min(diffs) > 0.01, " ".join("%.3f" % x for x in diffs))
    n_ = np.array([[0.0, 0.0, 1.0]]); d_ = gb._unit(np.array([[0.3, 0.1, 0.9]]))
    # a flat base: RNM gives the detail itself, UDN keeps the base's z (the detail flattened), Linear the half way
    check("... a flat base with a detail: RNM the detail, UDN (detail xy, 1), Linear (detail + z) normalised",
          np.allclose(gb.blend_normals(n_, d_, "RNM"), d_, atol=1e-6) and np.allclose(gb.blend_normals(n_, d_, "UDN"), gb._unit(np.c_[d_[:, :2], [1.0]]), atol=1e-6)
          and np.allclose(gb.blend_normals(n_, d_, "Linear"), gb._unit(d_ + n_), atol=1e-6))
    set_parms(fn, bakeblend="RNM", bakedrape=0, bakeseam=0, bakestitch=0, bakefabricnormal=0, bakename="flat")
    flat_n = gi.read(gf.bake(fn)["files"]["Normal"][1001], 3)
    check("... with every source off the normal map is flat (0.5, 0.5, 1)", np.abs(flat_n - [0.5, 0.5, 1.0]).max() < 0.01)
    set_parms(fn, bakefabricnormal=1, bakename="fab_pos")
    pos = gi.read(gf.bake(fn)["files"]["Normal"][1001], 3)
    gm.set_material(sim, "Default_Fabric", normalstrength=-2.0)
    set_parms(fn, bakename="fab_neg")
    neg = gi.read(gf.bake(fn)["files"]["Normal"][1001], 3)
    m_ = np.abs(pos[..., 0] - 0.5) > 0.05
    corr = float(np.corrcoef((pos[..., :2] - 0.5)[m_].ravel(), (neg[..., :2] - 0.5)[m_].ravel())[0, 1])
    check("Fabric normal map Intensity 2 vs -2: the slopes turned over", m_.sum() > 100 and corr < -0.9, "%d texels, correlation %.3f" % (m_.sum(), corr))
    gm.set_material(sim, "Default_Fabric", normalstrength=2.0)
    # the 3D topstitch is on the back panel's front faces (tile 1001)
    set_parms(fn, bakefabricnormal=0, bakestitch=1, baketiles="01", bakeres=1024, bakename="st_on")
    on_ = gf.bake(fn)
    gt.set_style(pat, "stitch", gt.DEFAULT["stitch"], exaggerate=False, normalmap="")
    set_parms(fn, bakename="st_plain")
    off_ = gf.bake(fn)
    a_on, a_off = gi.read(on_["files"]["Normal"][1001], 3), gi.read(off_["files"]["Normal"][1001], 3)
    ch = (np.abs(a_on - a_off).max(axis=2) > 0.02)
    check("Topstitch normal map + Exaggerate (back hem, Render 3D): the normals around the thread change", ch.sum() > 50 and on_["stats"]["tiles"][1001].get("stitch_texels", 0) > 0,
          "%d texels differ, %d thread texels" % (ch.sum(), on_["stats"]["tiles"][1001].get("stitch_texels", 0)))
    set_parms(fn, bakedrape=1, bakeseam=1, bakefabricnormal=1, bakeres=1024, baketiles="all", bakename="tee")
    print("bake %.1f s" % (time.time() - t0))

    # ---- export and Houdini materials
    paths = gf.make_materials(fn)
    nd = hou.node(paths["Lining"])
    check("Houdini materials: a Principled Shader per slot (garment and trims) with the material's values",
          nd is not None and abs(nd.evalParm("rough") - 0.4) < 1e-6 and abs(nd.evalParm("metallic") - 0.2) < 1e-6 and any(k.startswith("button_") for k in paths), " ".join(sorted(paths)))
    out = gf.export(fn, os.path.join(TMP, "export", "tee.gltf"), "gltf")
    doc = json.load(open(out[0], encoding="utf-8"))
    names = [m_["name"] for m_ in doc["materials"]]
    toon = next(m_ for m_ in doc["materials"] if m_["name"] == "Sleeve")
    check("glTF: a primitive and material per slot (fabrics and trims), the toon sleeve with VRMC_materials_mtoon, MToon values in extras",
          {"Default_Fabric", "Lining", "Sleeve"} <= set(names) and any(n.startswith("button_") for n in names) and "VRMC_materials_mtoon" in doc.get("extensionsUsed", [])
          and toon["extensions"]["VRMC_materials_mtoon"]["shadingToonyFactor"] == 0.8 and toon["extras"]["velvet"]["mtoon"]["outlinemode"] == "screen"
          and os.path.getsize(os.path.join(TMP, "export", "tee.bin")) > 10000, " ".join(names))
    out = gf.export(fn, os.path.join(TMP, "export", "tee.usda"), "usd")
    from pxr import Usd
    stage = Usd.Stage.Open(out[0])
    mp = stage.GetPrimAtPath("/garment/materials/Sleeve")
    check("USD: UsdPreviewSurface per slot, the toon's velvet:mtoon:* attributes, GeomSubsets",
          mp.IsValid() and abs(mp.GetAttribute("velvet:mtoon:toony").Get() - 0.8) < 1e-6 and stage.GetPrimAtPath("/garment/mesh/Lining").IsValid())
    out = gf.export(fn, os.path.join(TMP, "export", "tee.fbx"), "fbx")
    side = json.load(open(out[1], encoding="utf-8"))
    check("FBX: the file and its materials json (MToon kept)", os.path.getsize(out[0]) > 10000 and side["mtoon"]["Sleeve"]["shadingToonyFactor"] == 0.8)
    print("export %.1f s" % (time.time() - t0))

shutil.rmtree(TMP, ignore_errors=True)
if failed:
    print("%d checks failed: %s" % (len(failed), failed))
    sys.exit(1)
print("all checks passed")
