"""Probe (wave 4B): pins, tacks and wind on the GPU solver, on a hanging square of cloth (no avatar).
hython research/garment_probes/zw_cst_probe.py [what...]   what: pins tacks wind (all by default)"""
import os, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tests"))
import drape_util as du
import garment_link as gl

N, S = 21, 0.4


def sheet(wind=None):
    u, v = np.meshgrid(np.linspace(0, S, N), np.linspace(0, S, N))
    uv = np.c_[u.ravel(), v.ravel()].astype(np.float32)
    P = np.c_[uv[:, 0] - S / 2, 1.2 + uv[:, 1], np.zeros(len(uv))].astype(np.float32)
    tris = []
    for j in range(N - 1):
        for i in range(N - 1):
            a = j * N + i
            tris += [(a, a + 1, a + N + 1), (a, a + N + 1, a + N)]
    tris = np.array(tris, dtype=np.int32)
    info = {"P": P, "tris": tris, "uv": uv, "bodyP": np.array([[0, -10, 0], [1, -10, 0], [0, -10, 1]], dtype=np.float32),
            "bodytris": np.array([[0, 1, 2]], dtype=np.int32), "pairs": np.zeros((0, 2), dtype=np.int32),
            "seam_props": gl.no_props(0), "zmass": np.zeros((0, 2), dtype=np.float32),
            "thickness": np.full(len(P), 0.0015, dtype=np.float32), "settings": dict(gl.SETTINGS)}
    if wind is not None:
        info["wind"] = np.asarray(wind, dtype=np.float32).reshape(-1, gl.WINDW)
    return info


TOP = np.arange(N * (N - 1), N * N)                        # the row at y = 1.6
BL, BR = 0, N - 1                                          # bottom corners


def cst_of(pins, tacks=()):
    return {"pin_idx": np.asarray(pins, dtype=np.int64), "pin_pos": None, "tacks": np.asarray(tacks, dtype=np.float32).reshape(-1, gl.TACKW)}


def tack(a, b=None, world=None, length=0.0):
    if world is not None:
        return [a, a, a, 1, 0, 0, -1, -1, -1, 0, 0, 0, *world, length]
    return [a, a, a, 1, 0, 0, b, b, b, 1, 0, 0, 0, 0, 0, length]


def go(info, pins, tacks=(), frames=400, until_rest=True, at=None, every=20):
    """Run; at: {frame: (pins, tacks)} new pins / tacks sent when the solver prints that frame.  -> (run, {frame: P})."""
    info["cst"] = {"pin_idx": np.asarray(pins, dtype=np.int64), "pin_pos": info["P"][np.asarray(pins, dtype=np.int64)],
                   "tacks": np.asarray(tacks, dtype=np.float32).reshape(-1, gl.TACKW)}
    seen = {}

    def on_line(line, prefix, ctl):
        if os.environ.get("DBG") and line.startswith("generation 0 frame"):
            print("   |", line.rstrip()[:200], flush=True)
        if line.startswith("generation 0 frame"):
            f = int(line.split()[3].rstrip(","))
            seen[f] = np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3).copy()
            if at and f in at:
                p2, t2 = at[f]
                cst = gl.cst_file(prefix)
                gl.write_cst(cst, 0, p2, info["P"][np.asarray(p2, dtype=np.int64)] if len(p2) else np.zeros((0, 3)), t2)
        elif line.startswith(("pins and tacks", "wind", "solver ready", "solver ended", "Traceback", "  File", "Error", "warp")) or "Error" in line:
            print("   |", line.rstrip(), flush=True)
    r = du.run(info, idle=60, on_line=on_line, frames=frames, every=every, until_rest=until_rest)
    return r, seen


def pins():
    print("== pins: top corners pinned, then released at frame 160", flush=True)
    pin = [TOP[0], TOP[-1]]
    r, seen = go(sheet(), pin, frames=300, until_rest=False, at={160: ([], np.zeros((0, gl.TACKW)))})
    P0 = sheet()["P"]
    P160 = seen[160]
    print("held at frame 160: pinned points moved %.6f m; free top middle point dropped %.4f m" % (
        float(np.linalg.norm(P160[pin] - P0[pin], axis=1).max()), float(P0[TOP[N // 2], 1] - P160[TOP[N // 2], 1])), flush=True)
    print("released: pinned points at frame 300 %.3f m lower than at 160 (hdr pins %d)" % (
        float((P160[pin, 1] - r["P"][pin, 1]).min()), int(r["hdr"][13])), flush=True)
    print("   ", r["ended"], flush=True)


def tacks():
    print("== tacks: top row pinned; bottom corners tied (2 cm), bottom middle tied to a world point (5 cm); deleted at 200", flush=True)
    world = (0.0, 1.2, 0.25)
    mid = N // 2
    tk = [tack(BL, BR, length=0.02), tack(mid, world=world, length=0.05)]
    r, seen = go(sheet(), TOP, tk, frames=400, until_rest=False, at={200: (TOP, np.zeros((0, gl.TACKW)))})
    P = seen[200]
    print("frame 200: corners %.4f m apart (thread 0.02), middle %.4f m from its point (thread 0.05)" % (
        float(np.linalg.norm(P[BL] - P[BR])), float(np.linalg.norm(P[mid] - np.array(world)))), flush=True)
    print("frame 400 (tacks deleted): corners %.4f m apart, middle %.4f m from the point" % (
        float(np.linalg.norm(r["P"][BL] - r["P"][BR])), float(np.linalg.norm(r["P"][mid] - np.array(world)))), flush=True)
    print("   ", r["ended"], flush=True)


def wind():
    print("== wind: top row pinned, planar wind along z", flush=True)
    out = {}
    for name, d, s in (("+z 3", (0, 0, 1), 3.0), ("+z 6", (0, 0, 1), 6.0), ("-z 6", (0, 0, -1), 6.0), ("+x 6", (1, 0, 0), 6.0)):
        w = [0.0, 0.0, 1.0, -1.0 * d[2], *d, s, 0.0, 1.0, 0.0, 0.0]
        r, seen = go(sheet(w), TOP, frames=360, until_rest=True)
        bottom = r["P"][:N]
        out[name] = float(bottom[:, 2].mean())
        print("%s m/s: bottom row mean z %.4f, x %.4f, y %.4f  (%s)" % (name, out[name], float(bottom[:, 0].mean()), float(bottom[:, 1].mean()), r["ended"]), flush=True)
    print("ratio z(6)/z(3) = %.2f" % (out["+z 6"] / out["+z 3"] if abs(out["+z 3"]) > 1e-9 else float("nan")), flush=True)


def dbg():
    which = os.environ.get("DBG", "corner")
    tk = {"corner": [tack(BL, BR, length=0.02)], "world": [tack(N // 2, world=(0.0, 1.2, 0.25), length=0.05)],
          "both": [tack(BL, BR, length=0.02), tack(N // 2, world=(0.0, 1.2, 0.25), length=0.05)],
          "both2": [tack(N // 2, world=(0.0, 1.2, 0.25), length=0.05), tack(BL, BR, length=0.02)],
          "corner2": [tack(BL, BR, length=0.02), tack(1, N - 2, length=0.02)],
          "world2": [tack(N // 2, world=(0.0, 1.2, 0.25), length=0.05), tack(2, world=(-0.15, 1.2, 0.2), length=0.05)]}[which]
    r, seen = go(sheet(), TOP, tk, frames=40, until_rest=False, every=2)
    print("   ", r["ended"], flush=True)


if __name__ == "__main__":
    what = sys.argv[1:] or ["pins", "tacks", "wind"]
    for w in what:
        globals()[w]()
