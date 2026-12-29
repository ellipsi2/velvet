"""Texture baking of the finished garment (ladder stage 5, wave 5A; docs/md_comparison.md rows 612, 853, 856, 697,
711, 712, 716, 770, 771).

MD's Bake Textures (File > Export > Bake Textures / UV Editor) writes the garment's maps in its UV layout: Diffuse,
Normal, Roughness, Metalness, Opacity, Displacement, with an Edge Padding (Dilation) of 1 - 256 px or Infinite, for
the 0 - 1 tile, the selected UDIM tiles or all; its Normal Map Blending (2025.0) puts the fabric's normal map, the
seams' and topstitches' normals on the garment's (RNM, UDN, Linear, Overlay).  Here bake(fin, ...) rasterises the
finished mesh (garment_finish.finish: faces with uv, pattern positions, normals, materials) one UDIM tile at a time:

  texel -> its face and barycentric place -> pattern position q (the panel's), 3D frame (T = dP/du, B = dP/dv, N)
  Diffuse      the face's fabric (front / back / side) colour x its texture at q (Edit Texture of the panel, then
               the fabric's Width / Height / Angle), the fabric's prints (Print on Fabric) over it, topstitches drawn
               as texture (their style's Render "texture") in their colour / texture
  Roughness, Metallic, Opacity  the fabric's value x its map; prints may set the roughness where they lie
  Normal       tangent space (OpenGL: green = +v), the base the drape itself: the simulated surface's normals (Garment
               Sim's mesh, rasterised in the same uv through its pattern positions) in the frame of the output face,
               so wrinkles finer than a remeshed (quad) output stay; the detail: the fabric's normal map (Intensity
               -10 - 10, turned with the texture to the uv frame), a groove along each seam (seam depth, width) and the
               topstitches (a thread's round profile, their style's normal map, Exaggerate's groove beside the
               thread: depth, width, strength); base and detail blended by `blend`
  Displacement the fabric's displacement map x its scale + the seam / topstitch heights, 0.5 grey = 0 (the range in
               the bake's json)
  Edge dilation  every empty texel within `dilation` pixels (Euclidean; "infinite": all) takes the value of the
               nearest covered texel (jump flooding), so filtering does not bleed the background into the seams.
Files: <out_dir>/<name>_<Map>.<udim>.<png|jpg>, and <name>_bake.json (what was baked, ranges, measures)."""
import json
import math
import os

import numpy as np

import garment_image
import garment_pucker as gpk
import garment_uv

MAPS = ("Diffuse", "Normal", "Roughness", "Metallic", "Opacity", "Displacement")
BLENDS = ("RNM", "UDN", "Linear", "Overlay")
TILE_MODES = ("01", "selected", "all")
SEAM = {"depth": 0.0004, "width": 0.003}
EX = {"exdepth": 0.0005, "exwidth": 0.0015, "exstrength": 1.0}


# ==== normal blending (unit tangent-space vectors (..., 3))
def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def blend_normals(n1, n2, mode="RNM"):
    """Base n1 with detail n2: RNM (Reoriented Normal Mapping), UDN (the detail's slope added, the base's z),
    Linear (the sum), Overlay (the encoded colours overlaid channel by channel)."""
    if mode == "RNM":
        t = n1 + np.array([0.0, 0.0, 1.0])
        u = n2 * np.array([-1.0, -1.0, 1.0])
        r = t * (t * u).sum(-1, keepdims=True) / np.maximum(t[..., 2:3], 1e-12) - u
        return _unit(r)
    if mode == "UDN":
        return _unit(np.concatenate([n1[..., :2] + n2[..., :2], n1[..., 2:3]], axis=-1))
    if mode == "Linear":
        return _unit(n1 + n2)
    if mode == "Overlay":
        a, b = n1 * 0.5 + 0.5, n2 * 0.5 + 0.5
        o = np.where(a < 0.5, 2 * a * b, 1 - 2 * (1 - a) * (1 - b))
        return _unit(o * 2 - 1)
    raise ValueError("normal map blending: one of %s" % ", ".join(BLENDS))


def slope_normal(gx, gy):
    """The normal of a height field of gradient (gx, gy) (tangent space)."""
    return _unit(np.stack([-gx, -gy, np.ones_like(gx)], axis=-1))


# ==== jump flooding: the nearest covered texel of every texel
def nearest_covered(mask, reach=None):
    """(row, column) of the nearest True texel of mask for every texel (-1 none) and the distance (pixels)."""
    H, W = mask.shape
    sy = np.where(mask, np.arange(H)[:, None], -1).astype(np.int32)
    sx = np.where(mask, np.arange(W)[None, :], -1).astype(np.int32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.int32)
    big = max(H, W)
    step = 1 << int(math.ceil(math.log2(max(2, min(big, reach * 2 if reach else big)))))
    while step >= 1:
        for dy in (-step, 0, step):
            for dx in (-step, 0, step):
                if dy == 0 and dx == 0:
                    continue
                cy = np.full_like(sy, -1); cx = np.full_like(sx, -1)
                ys0, ys1 = max(dy, 0), H + min(dy, 0)
                xs0, xs1 = max(dx, 0), W + min(dx, 0)
                cy[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx] = sy[ys0:ys1, xs0:xs1]
                cx[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx] = sx[ys0:ys1, xs0:xs1]
                ok = cy >= 0
                dc = np.where(ok, (cy - yy) ** 2 + (cx - xx) ** 2, np.iinfo(np.int32).max)
                do = np.where(sy >= 0, (sy - yy) ** 2 + (sx - xx) ** 2, np.iinfo(np.int32).max)
                better = dc < do
                sy = np.where(better, cy, sy); sx = np.where(better, cx, sx)
        step //= 2
    d = np.where(sy >= 0, np.sqrt((sy - yy).astype(float) ** 2 + (sx - xx).astype(float) ** 2), np.inf)
    return sy, sx, d


def dilate_maps(images, mask, dilation):
    """Edge padding of every image (H, W, C) of a tile: texels outside mask within `dilation` px (None / "infinite":
    all) take the nearest covered texel's value.  -> (images, padded mask)."""
    inf = dilation in (None, "infinite", "Infinite") or (isinstance(dilation, (int, float)) and dilation <= 0)
    reach = None if inf else int(dilation)
    sy, sx, d = nearest_covered(mask, reach)
    fill = (~mask) & (sy >= 0) & (np.ones_like(mask) if inf else (d <= reach))
    out = {}
    for k, img in images.items():
        im = img.copy()
        im[fill] = img[sy[fill], sx[fill]]
        out[k] = im
    return out, mask | fill


# ==== drawing along lines (seams, topstitches) in a tile
def splat_lines(lines, radius_px, mask, along_m=None):
    """For polylines (pixel coords of the tile, v up) the nearest segment of every texel of mask within radius_px:
    -> dict of (H, W) arrays: "d" distance px (inf none), "dx", "dy" unit direction from the line to the texel,
    "tx", "ty" the segment's direction, "s" arc length (in the units of along_m: per polyline the length of a pixel)."""
    H, W = mask.shape
    out = {k: np.zeros((H, W)) for k in ("dx", "dy", "tx", "ty", "s")}
    out["d"] = np.full((H, W), np.inf)
    r = float(radius_px)
    for li, L in enumerate(lines):
        L = np.asarray(L, dtype=float)
        if len(L) < 2:
            continue
        cum = np.r_[0.0, np.cumsum(np.linalg.norm(L[1:] - L[:-1], axis=1))]
        unit = along_m[li] if along_m is not None else 1.0
        for k in range(len(L) - 1):
            a, b = L[k], L[k + 1]
            x0, x1 = int(max(math.floor(min(a[0], b[0]) - r), 0)), int(min(math.ceil(max(a[0], b[0]) + r), W - 1))
            y0, y1 = int(max(math.floor(min(a[1], b[1]) - r), 0)), int(min(math.ceil(max(a[1], b[1]) + r), H - 1))
            if x1 < x0 or y1 < y0:
                continue
            m = mask[y0:y1 + 1, x0:x1 + 1]
            if not m.any():
                continue
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            e = b - a
            ll = float(e @ e)
            t = np.clip(((xs - a[0]) * e[0] + (ys - a[1]) * e[1]) / max(ll, 1e-12), 0.0, 1.0)
            cx, cy = a[0] + e[0] * t, a[1] + e[1] * t
            vx, vy = xs - cx, ys - cy
            d = np.hypot(vx, vy)
            sub = out["d"][y0:y1 + 1, x0:x1 + 1]
            win = m & (d < sub) & (d <= r)
            if not win.any():
                continue
            sub[win] = d[win]
            dd = np.maximum(d, 1e-9)
            seg = max(math.sqrt(ll), 1e-12)
            for key, val in (("dx", vx / dd), ("dy", vy / dd), ("tx", np.full_like(d, e[0] / seg)), ("ty", np.full_like(d, e[1] / seg)),
                             ("s", (cum[k] + t * seg) * unit)):
                out[key][y0:y1 + 1, x0:x1 + 1][win] = val[win]
    return out


# ==== the texels of a tile
def _tile_of(uv):
    c = np.floor(np.asarray(uv).mean(axis=0)).astype(int)
    return int(c[0] + garment_uv.UDIM_ROW * c[1])


def _tri_frames(P3, UV):
    """Per triangle (K,3,3) / (K,3,2): dP/du, dP/dv."""
    e1, e2 = P3[:, 1] - P3[:, 0], P3[:, 2] - P3[:, 0]
    d1, d2 = UV[:, 1] - UV[:, 0], UV[:, 2] - UV[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-20, 1e-20, det)
    T = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]
    B = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det[:, None]
    return T, B


def texels(fin, tile, res):
    """Rasterise the faces of one tile: {"mask", "face", "q", "P", "N", "T", "B", "uv"} per covered texel (arrays
    over the covered texels, mask (res, res) v-up rows) or None when the tile has no faces."""
    tu, tv = tile % garment_uv.UDIM_ROW, tile // garment_uv.UDIM_ROW
    tris, owner, cq, cuv, cN, cP = [], [], [], [], [], []
    shared_back = fin.get("backshift") is None
    for fi, f in enumerate(fin["faces"]):
        uv = fin["uv"][fi]
        if _tile_of(uv) != tile or (shared_back and fin["kind"][fi] == "back"):
            continue
        for k in range(1, len(f) - 1):
            idx = (0, k, k + 1)
            tris.append(len(tris)); owner.append(fi)
            cuv.append(uv[list(idx)]); cq.append(fin["q"][fi][list(idx)]); cN.append(fin["N"][fi][list(idx)])
            cP.append(fin["P"][[f[i] for i in idx]])
    if not owner:
        return None
    cuv, cq, cN, cP = np.array(cuv), np.array(cq), np.array(cN), np.array(cP)
    owner = np.array(owner)
    px = (cuv - np.array([tu, tv])) * res
    fid, bar = garment_uv.raster_tris(px, res, res)
    mask = fid >= 0
    t = fid[mask]
    w = bar[mask].astype(float)
    T, B = _tri_frames(cP, cuv)
    N = _unit((cN[t] * w[:, :, None]).sum(1))
    Tt = T[t] - N * (T[t] * N).sum(1, keepdims=True)
    Tt = _unit(Tt)
    sgn = np.sign((np.cross(N, Tt) * B[t]).sum(1))
    sgn[sgn == 0] = 1.0
    Bt = np.cross(N, Tt) * sgn[:, None]
    return {"mask": mask, "face": owner[t], "q": (cq[t] * w[:, :, None]).sum(1), "P": (cP[t] * w[:, :, None]).sum(1), "N": N, "T": Tt, "B": Bt,
            "uv": (cuv[t] * w[:, :, None]).sum(1), "tri": t}


# ==== maps of the material at pattern positions
def tex_coords(q, panel_extra, unified=True, origin=None, mat=None):
    """Texture coordinates of pattern positions: Edit Texture of the panel (offset, scale, rot), then the fabric's
    texture Width / Height and Angle."""
    t = (panel_extra or {}).get("tex") or {}
    off = np.asarray(t.get("offset", (0.0, 0.0)), dtype=float)
    size = np.asarray(t.get("scale", (1.0, 1.0)), dtype=float)
    a = math.radians(-float(t.get("rot", 0.0)))
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    o = np.zeros(2) if origin is None else origin
    uv = ((q - o - off) @ R.T) / size
    if mat is not None:
        b = math.radians(-float(mat.get("texangle", 0.0)))
        Rb = np.array([[math.cos(b), -math.sin(b)], [math.sin(b), math.cos(b)]])
        uv = (uv @ Rb.T) / np.asarray(mat.get("texsize", (1.0, 1.0)), dtype=float)
    return uv


def tex_angle(panel_extra, mat):
    """Degrees the texture's x axis turns from pattern x (the panel's Edit Texture and the fabric's Angle)."""
    t = (panel_extra or {}).get("tex") or {}
    return float(t.get("rot", 0.0)) + float((mat or {}).get("texangle", 0.0))


def _map(path, ch):
    return garment_image.read(path, ch) if path else None


def _uv_dir(rec, ang_deg):
    """The 2x2 map of a pattern-space direction turned by ang_deg to the island's uv directions (its turn and mirror)."""
    a = math.radians(ang_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return garment_uv._M(rec.get("rot", 0.0), rec.get("flip", False)) @ R


# ==== bake
def bake(fin, out_dir, name="garment", res=1024, maps=MAPS, tiles="01", selected=(), dilation=16, blend="RNM", fmt="png",
         drape_normals=True, seam_normals=True, seam=None, stitch_normals=True, fabric_normals=True, background=0.0):
    """Bake the maps of the finished garment.  -> {"files": {map: {udim: path}}, "json": path, "stats": {...}}."""
    if blend not in BLENDS:
        raise ValueError("normal map blending: one of %s" % ", ".join(BLENDS))
    if tiles not in TILE_MODES:
        raise ValueError("bake tiles: one of %s" % ", ".join(TILE_MODES))
    for m in maps:
        if m not in MAPS:
            raise ValueError("bake map: one of %s" % ", ".join(MAPS))
    if not (dilation in (None, "infinite", "Infinite") or 0 <= int(dilation) <= 256):
        raise ValueError("edge dilation: 0 - 256 pixels or infinite")
    seam = dict(SEAM, **(seam or {}))
    used = sorted({_tile_of(uv) for uv in fin["uv"]})
    want = [0] if tiles == "01" else used if tiles == "all" else sorted({int(t) - 1001 if int(t) >= 1001 else int(t) for t in selected})
    os.makedirs(out_dir, exist_ok=True)
    files = {m: {} for m in maps}
    stats = {"tiles": {}, "res": int(res), "blend": blend, "dilation": dilation if dilation not in (None,) else "infinite"}
    disp_range = 0.0
    tiles_data = {}
    for tile in want:
        tx = texels(fin, tile, res)
        if tx is None:
            continue
        img, extra_stats = _bake_tile(fin, tile, res, tx, blend, drape_normals, seam_normals, seam, stitch_normals, fabric_normals)
        disp_range = max(disp_range, float(np.abs(img["disp"]).max()) if img["disp"].size else 0.0)
        tiles_data[tile] = (tx, img, extra_stats)
    disp_range = max(disp_range, 1e-6)
    ext = "jpg" if fmt.lower() in ("jpg", "jpeg") else "png"
    for tile, (tx, img, es) in tiles_data.items():
        mask = tx["mask"]
        H = W = res
        full = {}
        def put(key, vals, ch):
            a = np.full((H, W, ch), background, dtype=np.float32)
            a[mask] = np.asarray(vals, dtype=np.float32).reshape(-1, ch)
            full[key] = a
        put("Diffuse", img["diffuse"], 3)
        put("Normal", img["normal"] * 0.5 + 0.5, 3)
        put("Roughness", img["rough"], 1)
        put("Metallic", img["metal"], 1)
        put("Opacity", img["opacity"], 1)
        put("Displacement", 0.5 + img["disp"] / (2 * disp_range), 1)
        full["Normal"][~mask] = (0.5, 0.5, 1.0)
        full["Displacement"][~mask] = 0.5
        padded, pmask = dilate_maps(full, mask, dilation)
        udim = garment_uv.udim(tile)
        st = {"covered": int(mask.sum()), "padded": int(pmask.sum() - mask.sum()), "coverage": float(mask.mean()), "padcoverage": float(pmask.mean())}
        st.update(es)
        for m in maps:
            path = os.path.join(out_dir, "%s_%s.%d.%s" % (name, m, udim, ext)).replace("\\", "/")
            garment_image.write(path, padded[m][::-1])        # rows were v up
            files[m][udim] = path
            a = padded[m]
            st[m] = {"min": [float(x) for x in a.reshape(-1, a.shape[2]).min(0)], "max": [float(x) for x in a.reshape(-1, a.shape[2]).max(0)],
                     "nonblank": float((np.abs(a - (np.array([0.5, 0.5, 1.0]) if m == "Normal" else background)).max(axis=2) > 1e-3).mean())}
        stats["tiles"][udim] = st
    stats["disp_range"] = disp_range
    meta = {"velvet_bake": 1, "name": name, "maps": list(maps), "files": files, "displacement": {"mid": 0.5, "range_m": disp_range},
            "normal": {"space": "tangent", "green": "+v (OpenGL)", "blend": blend}, "stats": stats}
    jp = os.path.join(out_dir, "%s_bake.json" % name).replace("\\", "/")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    return {"files": files, "json": jp, "stats": stats}


def _bake_tile(fin, tile, res, tx, blend, drape_normals, seam_normals, seam, stitch_normals, fabric_normals):
    n = len(tx["face"])
    face = tx["face"]
    kind = np.asarray(fin["kind"])[face]
    panel = np.asarray(fin["panel"])[face]
    fabric = np.asarray(fin["fabric"])[face]
    mats = fin["mats"]
    extra = fin.get("extra") or {}
    pextra = extra.get("panels") or {}
    unified = extra.get("unified", True)
    diffuse = np.ones((n, 3)); rough = np.ones(n); metal = np.zeros(n); opacity = np.ones(n); disp = np.zeros(n)
    gx = np.zeros(n); gy = np.zeros(n)                       # detail slope (tangent units: m / m)
    detail = np.zeros((n, 3)); detail[:, 2] = 1.0
    st = {}
    for fab in dict.fromkeys(fabric.tolist()):
        m = mats.get(fab) or {}
        sel_f = fabric == fab
        for pn in dict.fromkeys(panel[sel_f].tolist()):
            sel = sel_f & (panel == pn)
            q = tx["q"][sel]
            org = None if unified else fin["panel_min"].get(pn)
            tc = tex_coords(q, pextra.get(pn), unified, org, m)
            col = np.tile(np.asarray(m.get("color", (1, 1, 1)), dtype=float), (len(q), 1))
            if m.get("texture"):
                col = col * garment_image.sample(_map(m["texture"], 3), tc[:, 0], tc[:, 1])
            r = np.full(len(q), float(m.get("roughness", 0.85)))
            if m.get("roughnessmap"):
                r = r * garment_image.sample(_map(m["roughnessmap"], 1), tc[:, 0], tc[:, 1])[:, 0]
            mt = np.full(len(q), float(m.get("metallic", 0.0)))
            if m.get("metallicmap"):
                mt = mt * garment_image.sample(_map(m["metallicmap"], 1), tc[:, 0], tc[:, 1])[:, 0]
            op = np.full(len(q), float(m.get("opacity", 1.0)))
            if m.get("opacitymap"):
                op = op * garment_image.sample(_map(m["opacitymap"], 1), tc[:, 0], tc[:, 1])[:, 0]
            dp = np.zeros(len(q))
            if m.get("displacement"):
                dp = (garment_image.sample(_map(m["displacement"], 1), tc[:, 0], tc[:, 1])[:, 0] - 0.5) * float(m.get("dispscale", 0.001))
            # prints (Print on Fabric) on the faces of their side
            k_sel = kind[sel]
            for pr in m.get("prints") or ():
                if not pr.get("image"):
                    continue
                on = np.isin(k_sel, ["front", "back"] if pr["face"] == "both" else [pr["face"]])
                if not on.any():
                    continue
                import garment_material
                inside, ic = garment_material.print_coverage(pr, q)
                hit = on & inside
                if not hit.any():
                    continue
                pim = _map(pr["image"], 4)
                s = garment_image.sample(pim, ic[hit, 0], ic[hit, 1], wrap=False)
                a = s[:, 3] * float(pr.get("opacity", 1.0))
                col[hit] = col[hit] * (1 - a[:, None]) + s[:, :3] * a[:, None]
                if pr.get("roughness") is not None:
                    r[hit] = r[hit] * (1 - a) + float(pr["roughness"]) * a
                st["print_texels"] = st.get("print_texels", 0) + int((a > 0.01).sum())
            diffuse[sel], rough[sel], metal[sel], opacity[sel], disp[sel] = col, r, mt, op, dp
            # the fabric's normal map, in the uv frame of the texel's island
            if fabric_normals and m.get("normal") and pn in fin["layout"]:
                nm = garment_image.sample(_map(m["normal"], 3), tc[:, 0], tc[:, 1]) * 2 - 1
                s_ = float(m.get("normalstrength", 1.0))
                xy = nm[:, :2] * s_
                Md = _uv_dir(fin["layout"][pn], tex_angle(pextra.get(pn), m))
                xy = xy @ Md.T
                v = _unit(np.c_[xy, np.maximum(nm[:, 2], 1e-3)])
                ss = sel & (kind != "side")
                detail[ss] = v[kind[sel] != "side"]
                st["fabric_normal_texels"] = st.get("fabric_normal_texels", 0) + int(ss.sum())
    # graphics (garment_graphic): composited over the fabric in their order, carried over seams (Across Seam)
    trim = fin.get("trim") or {}
    _bake_graphics(fin, trim, tx, panel, kind, diffuse, rough, metal, opacity, gx, gy, disp, st)
    # seams and topstitches: heights along their lines (pattern space -> this tile's pixels through each island)
    H = res
    mask = tx["mask"]
    rows, cols = np.nonzero(mask)
    pid = {p: i for i, p in enumerate(dict.fromkeys(panel.tolist()))}
    pimg = np.full(mask.shape, -1, dtype=np.int32)
    pimg[rows, cols] = np.array([pid[p] for p in panel], dtype=np.int32)
    kimg = np.full(mask.shape, "", dtype=object)
    kimg[rows, cols] = kind
    index = -np.ones(mask.shape, dtype=np.int64)
    index[rows, cols] = np.arange(n)
    tu, tv = tile % garment_uv.UDIM_ROW, tile // garment_uv.UDIM_ROW
    hgt = np.zeros(n)

    def to_px(pn, Q, back):
        rec = fin["layout"][pn]
        isl = fin["islands"][pn]
        uv = garment_uv.transform_pts(isl["q"], rec, Q)
        uv = uv + (garment_uv.tile_corner(fin["backshift"]) if back else 0.0)
        return (uv - np.array([tu, tv])) * res

    def apply(field, sel_px, prof):
        """prof(d_m, field, idx) -> (height, slope dh/dd) on the texels; adds to the detail slope and height."""
        hit = np.isfinite(field["d"]) & sel_px
        if not hit.any():
            return 0
        idx = index[hit]
        scale = field["scale"]
        d_m = field["d"][hit] / scale
        h, dh = prof(d_m, field, hit)
        # the gradient: dh/dd along the direction from the line (pixel directions are the uv directions)
        dx, dy = field["dx"][hit], field["dy"][hit]
        np.add.at(gx, idx, dh * dx)
        np.add.at(gy, idx, dh * dy)
        np.add.at(hgt, idx, h)
        return int(hit.sum())
    for pn, lines in (fin.get("seamlines") or {}).items():
        if not seam_normals or pn not in pid or pn not in fin["layout"]:
            continue
        for back in (False, True):
            k = "back" if back else "front"
            if back and fin["backshift"] is None:
                continue
            selpx = (pimg == pid[pn]) & (kimg == k)
            if not selpx.any():
                continue
            scale = fin["layout"][pn]["scale"] * res
            px = [to_px(pn, np.asarray(L, dtype=float), back) for L in lines]
            f = splat_lines(px, seam["width"] * scale, selpx)
            f["scale"] = scale
            w, dep = seam["width"], seam["depth"]
            st["seam_texels"] = st.get("seam_texels", 0) + apply(f, selpx, lambda d, f_, h_: (-dep * (1 - d / w) ** 2, 2 * dep / w * (1 - d / w)))
    for pn, e in (trim.get("panels") or {}).items():
        if pn not in pid or pn not in fin["layout"]:
            continue
        for t in e.get("stitches") or ():
            faces = {"front": ("front",), "back": ("back",), "both": ("front", "back")}[t.get("face", "front")]
            r_m = float(t.get("thickness", 0.0006)) / 2
            ex = t.get("exaggerate")
            exw = float(t.get("exwidth", EX["exwidth"])) if ex else 0.0
            reach = max(r_m, exw * 2.5, float(t.get("width", 0.0)) / 2)
            texmode = t.get("render") == "texture"
            nmap = _map(t.get("normalmap"), 3) if t.get("normalmap") else None
            ctex = _map(t.get("texture"), 4) if t.get("texture") else None
            for k in faces:
                back = k == "back"
                if back and fin["backshift"] is None:
                    continue
                selpx = (pimg == pid[pn]) & (kimg == k)
                if not selpx.any():
                    continue
                scale = fin["layout"][pn]["scale"] * res
                px = [to_px(pn, np.asarray(L, dtype=float), back) for L in t["lines"]]
                f = splat_lines(px, reach * scale, selpx, along_m=[1.0 / scale] * len(px))
                f["scale"] = scale
                hit = np.isfinite(f["d"]) & selpx
                if not hit.any():
                    continue
                idx = index[hit]
                d_m = f["d"][hit] / scale
                thread = d_m < r_m
                # the thread: a half round of radius r (its height and slope), drawn on the diffuse when it is a texture stitch
                if stitch_normals:
                    hh = np.where(thread, np.sqrt(np.maximum(r_m ** 2 - d_m ** 2, 0.0)), 0.0)
                    dh = np.where(thread, -d_m / np.maximum(np.sqrt(np.maximum(r_m ** 2 - d_m ** 2, 1e-14)), 1e-9), 0.0)
                    dh = np.clip(dh, -4.0, 4.0)
                    if ex:                                  # Exaggerate: a groove beside the thread (the cloth pulled in)
                        dep, sx = float(t.get("exdepth", EX["exdepth"])) * float(t.get("exstrength", EX["exstrength"])), exw
                        g = np.exp(-(d_m / sx) ** 2)
                        hh = hh - dep * g
                        dh = dh + dep * g * 2 * d_m / sx ** 2
                    np.add.at(gx, idx, dh * f["dx"][hit]); np.add.at(gy, idx, dh * f["dy"][hit])
                    np.add.at(hgt, idx, hh)
                    st["stitch_texels"] = st.get("stitch_texels", 0) + int(thread.sum())
                    if nmap is not None:                    # the style's normal map along the thread (x along, y across)
                        wdt = max(2 * r_m, 1e-5)
                        su = f["s"][hit] / max(float(t.get("length", 0.003)), 1e-5)
                        sv = 0.5 + (f["dx"][hit] * -f["ty"][hit] + f["dy"][hit] * f["tx"][hit]) * d_m / wdt
                        nm = garment_image.sample(nmap, su, sv) * 2 - 1
                        s_ = float(t.get("normalstrength", 1.0))
                        tx_, ty_ = f["tx"][hit], f["ty"][hit]
                        x = (nm[:, 0] * tx_ - nm[:, 1] * ty_) * s_
                        y = (nm[:, 0] * ty_ + nm[:, 1] * tx_) * s_
                        z = np.maximum(nm[:, 2], 1e-3)
                        th = idx[thread]
                        np.add.at(gx, th, -(x / z)[thread]); np.add.at(gy, th, -(y / z)[thread])
                if texmode:
                    col = np.asarray(t.get("color", (1, 1, 1)), dtype=float)
                    c = np.tile(col, (int(thread.sum()), 1))
                    a = np.ones(len(c))
                    if ctex is not None:
                        su = f["s"][hit][thread] / max(float(t.get("length", 0.003)), 1e-5)
                        sv = 0.5 + (f["dx"][hit] * -f["ty"][hit] + f["dy"][hit] * f["tx"][hit])[thread] * d_m[thread] / max(2 * r_m, 1e-5)
                        s4 = garment_image.sample(ctex, su, sv)
                        c, a = c * s4[:, :3], s4[:, 3]
                    ii = idx[thread]
                    if t.get("opacitymap") or t.get("roughnessmap") or t.get("displacementmap"):   # Register Topstitch (Texture): its maps
                        su = f["s"][hit][thread] / max(float(t.get("length", 0.003)), 1e-5)
                        sv = 0.5 + (f["dx"][hit] * -f["ty"][hit] + f["dy"][hit] * f["tx"][hit])[thread] * d_m[thread] / max(2 * r_m, 1e-5)
                        if t.get("opacitymap"):
                            a = a * garment_image.sample(_map(t["opacitymap"], 1), su, sv)[:, 0]
                        if t.get("roughnessmap"):
                            rough[ii] = rough[ii] * (1 - a) + garment_image.sample(_map(t["roughnessmap"], 1), su, sv)[:, 0] * a
                        if t.get("displacementmap"):
                            np.add.at(hgt, ii, (garment_image.sample(_map(t["displacementmap"], 1), su, sv)[:, 0] - 0.5) * 2 * r_m * a)
                    diffuse[ii] = diffuse[ii] * (1 - a[:, None]) + c * a[:, None]
                    st["stitch_diffuse_texels"] = st.get("stitch_diffuse_texels", 0) + int(len(ii))
    # puckering (garment_pucker): wrinkles across each puckered line, their shade on the diffuse
    for pn, e in (trim.get("panels") or {}).items():
        if pn not in pid or pn not in fin["layout"]:
            continue
        for pk in e.get("puckers") or ():
            sty = pk["style"]
            w = max(float(sty["width"]), 1e-5)
            det = float(np.linalg.det(_uv_dir(fin["layout"][pn], 0.0)))
            nmap = _map(sty.get("normalmap"), 3) if sty.get("normalmap") else None
            ctex = _map(sty.get("texture"), 3) if sty.get("texture") else None
            for k in ("front", "back"):
                back = k == "back"
                if back and fin["backshift"] is None:
                    continue
                selpx = (pimg == pid[pn]) & (kimg == k)
                if not selpx.any():
                    continue
                scale = fin["layout"][pn]["scale"] * res
                px = [to_px(pn, np.asarray(pk["line"], dtype=float), back)]
                f = splat_lines(px, 2.5 * w * scale, selpx, along_m=[1.0 / scale])
                hit = np.isfinite(f["d"]) & selpx
                if not hit.any():
                    continue
                # the side: + left of the line in pattern space (a mirrored island swaps it in pixels)
                left = (f["tx"][hit] * f["dy"][hit] - f["ty"][hit] * f["dx"][hit]) * (1.0 if det > 0 else -1.0)
                on = np.ones(len(left), dtype=bool) if pk.get("both") else (left * float(pk.get("side", 1.0)) >= 0)
                if not on.any():
                    continue
                idx = index[hit][on]
                d_m = f["d"][hit][on] / scale
                s_m = f["s"][hit][on]
                h, dh_s, dh_d, fall = gpk.wrinkle(sty, s_m, d_m)
                kint = float(sty.get("intensity", 100.0)) / 100.0
                gxx = (dh_s * f["tx"][hit][on] + dh_d * f["dx"][hit][on]) * kint
                gyy = (dh_s * f["ty"][hit][on] + dh_d * f["dy"][hit][on]) * kint
                if nmap is not None:                    # the style's own wrinkle normal map along the line (x along, y across)
                    su = s_m / max(float(sty["spacing"]) * 100.0 / max(float(sty["density"]), 1e-6), 1e-5)
                    sv = 0.5 + d_m / (2 * w)
                    nm = garment_image.sample(nmap, su, sv) * 2 - 1
                    z = np.maximum(nm[:, 2], 1e-3)
                    ax, ay = -nm[:, 0] / z * fall * kint, -nm[:, 1] / z * fall * kint
                    tx_, ty_ = f["tx"][hit][on], f["ty"][hit][on]
                    gxx = gxx + ax * tx_ - ay * ty_
                    gyy = gyy + ax * ty_ + ay * tx_
                np.add.at(gx, idx, gxx); np.add.at(gy, idx, gyy)
                np.add.at(hgt, idx, h)
                sh = gpk.shade(sty, h, fall)
                col = diffuse[idx]
                if ctex is not None:                    # the style's texture in the band
                    su = s_m / max(float(sty["spacing"]), 1e-5)
                    tcol = garment_image.sample(ctex, su, 0.5 + d_m / (2 * w))
                    a = float(sty.get("opacity", 1.0)) * fall
                    col = col * (1 - a[:, None]) + col * tcol * np.asarray(sty.get("color", (1, 1, 1)), dtype=float) * a[:, None]
                ds = float(sty.get("desaturation", 0.0)) * fall
                lum = col @ np.array([0.2126, 0.7152, 0.0722])
                col = col * (1 - ds[:, None]) + lum[:, None] * ds[:, None]
                dark = col * float(sty.get("shadowbrightness", 0.3))
                diffuse[idx] = col * (1 - sh[:, None]) + dark * sh[:, None]
                st["pucker_texels"] = st.get("pucker_texels", 0) + int(len(idx))
                st["pucker_shade_max"] = max(st.get("pucker_shade_max", 0.0), float(sh.max(initial=0.0)))
    disp = disp + hgt
    # the detail normal: the fabric map's with the slopes of seams / topstitches on it (UDN of the two)
    sl = slope_normal(gx, gy)
    detail = blend_normals(detail, sl, "UDN") if (np.abs(gx).max(initial=0) > 0 or np.abs(gy).max(initial=0) > 0) else detail
    # the base: the drape's own normal in the output face's frame
    base = np.zeros((n, 3)); base[:, 2] = 1.0
    if drape_normals and fin.get("high") is not None:
        hn, ok = _high_normals(fin, tile, res, tx, panel, kind)
        if ok.any():
            v = np.c_[(hn * tx["T"]).sum(1), (hn * tx["B"]).sum(1), (hn * tx["N"]).sum(1)]
            v[:, 2] = np.maximum(v[:, 2], 0.05)
            base[ok] = _unit(v[ok])
            st["drape_texels"] = int(ok.sum())
            st["drape_mean_tilt_deg"] = float(np.degrees(np.arccos(np.clip(base[ok, 2], -1, 1))).mean())
    normal = blend_normals(base, detail, blend)
    return {"diffuse": np.clip(diffuse, 0, 1), "normal": normal, "rough": np.clip(rough, 0, 1), "metal": np.clip(metal, 0, 1),
            "opacity": np.clip(opacity, 0, 1), "disp": disp}, st


def _bake_graphics(fin, trim, tx, panel, kind, diffuse, rough, metal, opacity, gx, gy, disp, st):
    """The graphics of the trim (garment_graphic) on the texels: each in its order composited over the diffuse
    (alpha), roughness and metallic (where its style sets them), the opacity (a print covers a sheer fabric), its
    normal (the map's or the image's height, Normal Strength -10 - 10) and height (Thickness); on the faces of its
    Face, repeated by its Tile, and over a seam onto the sewn pattern when Across Seam."""
    import garment_graphic as gg
    allg = [(pn, g) for pn, e in (trim.get("panels") or {}).items() for g in e.get("graphics") or ()]
    if not allg:
        return
    maps = gg.seam_maps(fin.get("seampairs") or ())
    for pn, g in sorted(allg, key=lambda x: x[1].get("order", 0)):
        s = g["style"]
        faces = ["front", "back"] if s.get("face") == "both" else [s.get("face", "front")]
        targets = [(pn, None)]
        if s.get("acrossseam"):
            targets += [(b, maps[(b, a)]) for (b, a) in maps if a == pn]
        for tp, M in targets:
            sel = np.flatnonzero((panel == tp) & np.isin(kind, faces))
            if not len(sel) or tp not in fin["layout"]:
                continue
            Q = tx["q"][sel]
            if M is not None:
                Q = Q @ M[0].T + M[1]
            inside, ic = gg.coverage(g, Q)
            if not inside.any():
                continue
            idx, ic = sel[inside], ic[inside]
            got = gg.sample_maps(g, ic)
            a = np.clip(got["alpha"], 0.0, 1.0)
            diffuse[idx] = diffuse[idx] * (1 - a[:, None]) + got["rgb"] * a[:, None]
            if "rough" in got:
                rough[idx] = rough[idx] * (1 - a) + got["rough"] * a
            if "metal" in got:
                metal[idx] = metal[idx] * (1 - a) + got["metal"] * a
            opacity[idx] = opacity[idx] + (1 - opacity[idx]) * a
            if "nxy" in got:
                v = gg.to_pattern_dir(g, got["nxy"]) * a[:, None]
                if M is not None:                     # the graphic's frame (its panel's) back to this panel's
                    v = v @ M[0]
                Md = _uv_dir(fin["layout"][tp], 0.0)
                v = v @ Md.T
                np.add.at(gx, idx, v[:, 0]); np.add.at(gy, idx, v[:, 1])
            disp[idx] = disp[idx] + got["height"]
            st["graphic_texels"] = st.get("graphic_texels", 0) + int(len(idx))
            if M is not None:
                st["graphic_across_texels"] = st.get("graphic_across_texels", 0) + int(len(idx))


def _high_normals(fin, tile, res, tx, panel, kind):
    """The simulated surface's normals at the texels (front / back faces): its triangles rasterised in this tile
    through their pattern positions and the islands."""
    hi = fin["high"]
    n = len(tx["face"])
    out = np.zeros((n, 3))
    ok = np.zeros(n, dtype=bool)
    mask = tx["mask"]
    index = -np.ones(mask.shape, dtype=np.int64)
    rows, cols = np.nonzero(mask)
    index[rows, cols] = np.arange(n)
    tu, tv = tile % garment_uv.UDIM_ROW, tile // garment_uv.UDIM_ROW
    for pn, h in hi.items():
        if pn not in fin["layout"]:
            continue
        rec = fin["layout"][pn]
        isl = fin["islands"][pn]
        for k, sgn in (("front", 1.0), ("back", -1.0)):
            if k == "back" and fin["backshift"] is None:
                continue
            want = (panel == pn) & (kind == k)
            if not want.any():
                continue
            uv = garment_uv.transform_pts(isl["q"], rec, h["q"])
            if k == "back":
                uv = uv + garment_uv.tile_corner(fin["backshift"])
            px = (uv - np.array([tu, tv])) * res
            T = px[h["tris"]]
            fid, bar = garment_uv.raster_tris(T, res, res)
            got = (fid >= 0) & mask
            ii = index[got]
            sel = want[ii]
            ii = ii[sel]
            t = fid[got][sel]
            w = bar[got][sel].astype(float)
            nn = (h["N"][h["tris"][t]] * w[:, :, None]).sum(1)
            out[ii] = _unit(nn) * sgn
            ok[ii] = True
    return out, ok
