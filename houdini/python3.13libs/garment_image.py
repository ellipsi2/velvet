"""Image files for the output stage (ladder stage 5): textures read for baking, baked maps, UV snapshots.

Images are numpy float32 arrays (H, W, C) in 0 - 1, row 0 at the top (as the files store them), C = 1, 3 or 4.
Houdini 22's Python ships Pillow (PIL); it reads and writes PNG and JPEG.  Without it, PNG is written and read by the
standard library (zlib, struct): 8-bit grey / RGB / RGBA, non-interlaced, every filter type on reading; JPEG then needs
Pillow (an error says so).

Texture sampling (sample): bilinear, repeating (wrap) or held at the border (clamp), at texture coordinates (u, v) with
v up (v = 0 the bottom row of the image), as Houdini and the UV maps here use them.

PBR map generator (MD 2024.1: Apply Texture > PBR Map Generator; docs/md_comparison.md row 586): from a base colour
image, a height from its luminance, a tangent-space normal map from the height's slope (Sobel), a roughness map and a
displacement map, written beside it as <stem>_normal / _roughness / _disp, the names Import All PBR Maps Once finds."""
import os
import struct
import zlib

import numpy as np

try:
    from PIL import Image as _PIL
except ImportError:                                     # pragma: no cover - Houdini 22 has Pillow
    _PIL = None

EXTS = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".bmp", ".exr")
_CACHE = {}


def has_pil():
    return _PIL is not None


def _as_u8(img):
    a = np.asarray(img, dtype=np.float32)
    if a.ndim == 2:
        a = a[:, :, None]
    return np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)


# ---- PNG without Pillow
def _chunk(kind, data):
    c = struct.pack(">I", len(data)) + kind + data
    return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def write_png_plain(path, img):
    """An 8-bit PNG by zlib and struct alone (grey, grey + alpha, RGB, RGBA by the channel count)."""
    a = _as_u8(img)
    h, w, c = a.shape
    kind = {1: 0, 2: 4, 3: 2, 4: 6}[c]
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))   # filter 0 on every row
    data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, kind, 0, 0, 0))
    data += _chunk(b"IDAT", zlib.compress(raw, 6)) + _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    return path


def _paeth(a, b, c):
    p = a.astype(np.int16) + b - c
    pa, pb, pc = np.abs(p - a), np.abs(p - b), np.abs(p - c)
    return np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c)).astype(np.uint8)


def read_png_plain(path):
    """Read an 8-bit non-interlaced PNG (grey, grey + alpha, RGB, RGBA, palette) without Pillow."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("%s is not a PNG" % path)
    pos, idat, pal, trns = 8, b"", None, None
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, inter = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        elif kind == b"PLTE":
            pal = np.frombuffer(body, dtype=np.uint8).reshape(-1, 3)
        elif kind == b"tRNS":
            trns = np.frombuffer(body, dtype=np.uint8)
    if depth != 8 or inter:
        raise ValueError("%s: only 8-bit non-interlaced PNG without Pillow" % path)
    c = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    raw = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(h, 1 + w * c)
    out = np.zeros((h, w * c), dtype=np.uint8)
    prev = np.zeros(w * c, dtype=np.uint8)
    for y in range(h):
        ft, row = raw[y, 0], raw[y, 1:].copy()
        if ft == 1:
            for x in range(c, w * c):
                row[x] = (int(row[x]) + int(row[x - c])) & 255
        elif ft == 2:
            row = (row.astype(np.int16) + prev).astype(np.uint8)
        elif ft == 3:
            for x in range(w * c):
                left = int(row[x - c]) if x >= c else 0
                row[x] = (int(row[x]) + (left + int(prev[x])) // 2) & 255
        elif ft == 4:
            for x in range(w * c):
                left = row[x - c] if x >= c else np.uint8(0)
                ul = prev[x - c] if x >= c else np.uint8(0)
                row[x] = (int(row[x]) + int(_paeth(np.array(left), np.array(prev[x]), np.array(ul)))) & 255
        out[y], prev = row, row
    a = out.reshape(h, w, c)
    if ctype == 3:
        rgb = pal[a[:, :, 0]]
        if trns is not None:
            al = np.full(len(pal), 255, dtype=np.uint8)
            al[:len(trns)] = trns
            rgb = np.concatenate([rgb, al[a[:, :, 0]][:, :, None]], axis=2)
        a = rgb
    return a.astype(np.float32) / 255.0


# ---- reading and writing
def write(path, img, quality=95):
    """Write an image (H, W, C floats 0 - 1) as PNG or JPEG by the extension (JPEG has no alpha: the colour is
    written as it is; a 1-channel image is grey).  Makes the folder.  -> path."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    a = _as_u8(img)
    if ext not in (".png", ".jpg", ".jpeg"):
        raise ValueError("write PNG or JPEG, not %s" % ext)
    if _PIL is None:
        if ext == ".png":
            return write_png_plain(path, img)
        raise RuntimeError("JPEG needs Pillow, which this Python does not have")
    c = a.shape[2]
    if ext in (".jpg", ".jpeg"):
        a = a[:, :, :3] if c >= 3 else a[:, :, 0]
        _PIL.fromarray(a, "RGB" if a.ndim == 3 else "L").save(path, quality=int(quality))
    else:
        mode = {1: "L", 2: "LA", 3: "RGB", 4: "RGBA"}[c]
        _PIL.fromarray(a[:, :, 0] if c == 1 else a, mode).save(path)
    _CACHE.pop(os.path.abspath(path), None)
    return path


def read(path, channels=None):
    """An image file as (H, W, C) float32 0 - 1 (cached by path and modification time; MD's Refresh Texture is a
    newer file).  channels: 1, 3 or 4 to convert (grey from the luminance)."""
    full = os.path.abspath(path)
    stamp = os.path.getmtime(full)
    key = (full, channels)
    got = _CACHE.get(key)
    if got is not None and got[0] == stamp:
        return got[1]
    if _PIL is not None:
        im = _PIL.open(full)
        if im.mode in ("I;16", "I;16B", "I"):
            a = np.asarray(im, dtype=np.float32) / 65535.0
            a = a[:, :, None]
        else:
            im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
            a = np.asarray(im, dtype=np.float32) / 255.0
    else:
        a = read_png_plain(full)
    if a.ndim == 2:
        a = a[:, :, None]
    if channels is not None:
        a = convert(a, channels)
    _CACHE[key] = (stamp, a)
    return a


def convert(a, channels):
    c = a.shape[2]
    if c == channels:
        return a
    if channels == 1:
        if c >= 3:
            return (a[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32))[:, :, None]
        return a[:, :, :1]
    if channels == 3:
        return np.repeat(a[:, :, :1], 3, axis=2) if c < 3 else a[:, :, :3]
    if channels == 4:
        rgb = convert(a, 3)
        al = a[:, :, 3:4] if c == 4 else (a[:, :, 1:2] if c == 2 else np.ones(a.shape[:2] + (1,), dtype=np.float32))
        return np.concatenate([rgb, al], axis=2)
    raise ValueError("channels 1, 3 or 4")


def sample(img, u, v, wrap=True):
    """Bilinear samples of an image at texture coordinates u, v (arrays of one shape; v up).  -> (..., C)."""
    h, w = img.shape[:2]
    x = np.asarray(u, dtype=np.float64) * w - 0.5
    y = (1.0 - np.asarray(v, dtype=np.float64)) * h - 0.5
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    x0, y0 = x0.astype(np.int64), y0.astype(np.int64)
    if wrap:
        xs = [np.mod(x0, w), np.mod(x0 + 1, w)]
        ys = [np.mod(y0, h), np.mod(y0 + 1, h)]
    else:
        xs = [np.clip(x0, 0, w - 1), np.clip(x0 + 1, 0, w - 1)]
        ys = [np.clip(y0, 0, h - 1), np.clip(y0 + 1, 0, h - 1)]
    a = img[ys[0], xs[0]] * (1 - fx) + img[ys[0], xs[1]] * fx
    b = img[ys[1], xs[0]] * (1 - fx) + img[ys[1], xs[1]] * fx
    return (a * (1 - fy) + b * fy).astype(np.float32)


# ---- PBR map generator
def height_of(img):
    """A height field (H, W) 0 - 1 from an image's luminance."""
    return convert(np.asarray(img, dtype=np.float32), 1)[:, :, 0]


def normal_from_height(hgt, strength=2.0, wrap=True):
    """Tangent-space normal map (H, W, 3) 0 - 1 (OpenGL: green up) of a height field (H, W) in 0 - 1, by Sobel on a
    repeating (wrap) image; strength scales the slopes."""
    H = np.asarray(hgt, dtype=np.float32)
    mode = "wrap" if wrap else "edge"
    p = np.pad(H, 1, mode=mode)
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:] - p[:-2, :-2] - 2 * p[1:-1, :-2] - p[2:, :-2]) / 8.0
    gy = (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:] - p[2:, :-2] - 2 * p[2:, 1:-1] - p[2:, 2:]) / 8.0   # rows go down: up is -row
    n = np.stack([-gx * strength * H.shape[1] / 64.0, -gy * strength * H.shape[0] / 64.0, np.ones_like(H)], axis=2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5


PBR_MAPS = ("normal", "roughness", "displacement", "metallic", "opacity")


def generate_pbr_maps(diffuse, out_dir=None, strength=2.0, fmt="png", maps=("normal", "roughness", "displacement"), rough_range=(0.55, 0.95),
                      metal=0.0, opacity_key="auto", opacity_threshold=0.5, opacity_soft=0.1, invert_disp=False):
    """PBR Map Generator (MD 2024.1: Normal, Roughness, Metalness, Displacement, Opacity from the base colour): from a
    base colour image file, writes <stem>_<map> beside it (or in out_dir) for each of `maps`:
      normal        tangent-space (OpenGL) from the luminance as height, slopes x strength;
      roughness     rough_range[0] on the brightest (raised threads) .. rough_range[1] on the darkest (the gaps);
      displacement  the luminance (inverted: invert_disp) 0 - 1;
      metallic      metal x the brightness above the mean (a metallic thread shines where it is bright; 0: none);
      opacity       the image's alpha when it has one, else the luminance against opacity_threshold (opacity_key
                    "dark": dark is see-through, "light": light is, "auto": the background (the image's border) is),
                    smoothed over opacity_soft.
    -> {map: path}."""
    rgba = read(diffuse)
    img = convert(rgba, 3)
    hgt = height_of(img)
    lo, hi = float(hgt.min()), float(hgt.max())
    hn = (hgt - lo) / max(hi - lo, 1e-6)
    stem = os.path.splitext(os.path.basename(diffuse))[0]
    for tok in ("_basecolor", "_base_color", "_albedo", "_diffuse", "_diff", "_color", "_col"):
        if stem.lower().endswith(tok):
            stem = stem[:-len(tok)]
            break
    folder = out_dir or os.path.dirname(os.path.abspath(diffuse))
    ext = "." + fmt.lower().lstrip(".")
    bad = set(maps) - set(PBR_MAPS)
    if bad:
        raise ValueError("PBR maps are %s, not %s" % (", ".join(PBR_MAPS), ", ".join(sorted(bad))))
    out = {}
    if "normal" in maps:
        out["normal"] = write(os.path.join(folder, stem + "_normal" + ext), normal_from_height(hn, strength))
    if "roughness" in maps:                                # rough where the weave is deep (dark), smoother on the raised threads
        r0, r1 = rough_range
        out["roughness"] = write(os.path.join(folder, stem + "_roughness" + ext), (r0 + (r1 - r0) * (1.0 - hn))[:, :, None])
    if "displacement" in maps:
        out["displacement"] = write(os.path.join(folder, stem + "_disp" + ext), ((1.0 - hn) if invert_disp else hn)[:, :, None])
    if "metallic" in maps:
        m = np.clip((hn - float(hn.mean())) / max(1.0 - float(hn.mean()), 1e-6), 0.0, 1.0) * float(metal)
        out["metallic"] = write(os.path.join(folder, stem + "_metallic" + ext), m[:, :, None])
    if "opacity" in maps:
        if rgba.shape[2] == 4 and float(rgba[:, :, 3].min()) < 0.999:
            a = rgba[:, :, 3]
        else:
            key = opacity_key
            if key == "auto":                              # the border's brightness is the background's
                border = np.concatenate([hgt[0], hgt[-1], hgt[:, 0], hgt[:, -1]])
                key = "dark" if float(border.mean()) < float(hgt.mean()) else "light"
            t, w = float(opacity_threshold), max(float(opacity_soft), 1e-6)
            u = np.clip((hgt - (t - w / 2)) / w, 0.0, 1.0)
            u = u * u * (3 - 2 * u)
            a = u if key == "dark" else 1.0 - u
        out["opacity"] = write(os.path.join(folder, stem + "_opacity" + ext), a[:, :, None])
    return out
