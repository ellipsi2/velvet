"""Why the starter garment on test_sew_gizmo's flat body (placeholder ellipsoid radii 0.19, 0.4, 0.04) does not always
come to rest (research/garment_performance.md, zj_self_jitter.out item 9: 3 of 7 runs rested within 1,500 frames, the
others kept moving 0.04 - 0.2 mm a frame).  Each run drapes it with the solver printing a line every frame; the
positions of the last HIST frames are read from the shared position file as the lines come.  A run that has not
rested by FRAMES frames is dissected: the points that still move, their panel, pattern position, distance to the body
surface, whether they are seam points, how far they swing and with what period.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zl_flat_rest.py [runs] [variant ...] > zl_flat_rest.out
A variant is label=parm:VALUE[;parm:VALUE] (Garment Sim parameters) or label=ENV:VALUE (solver environment)."""
import os, sys, time, collections
import numpy as np
import hou
import garment_tools as gt, garment_shape as gs, garment_link as gl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tests"))
import drape_util as du

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 3
FRAMES, HIST = int(os.environ.get("ZL_FRAMES", "1500")), 240
variants = [a.split("=", 1) for a in sys.argv[1:] if "=" in a] or [["final", ""]]
r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
hou.node(r["garment"] + "/body_placeholder").parmTuple("rad").set((0.19, 0.4, 0.04))
body = sim.node("body_triangles").geometry()
defaults = {}
for label, spec in variants:
    for k, v in defaults.items():                   # each variant from the defaults, not from the variant before
        sim.parm(k).set(v)
    parms = {}
    for kv in filter(None, spec.split(";")):
        k, v = kv.split(":", 1)
        parms[k] = float(v)
    for k, v in parms.items():
        defaults.setdefault(k, sim.evalParm(k))
        sim.parm(k).set(v)
    for run in range(RUNS):
        hist = collections.deque(maxlen=HIST)
        state = {"c": None}

        def on_line(line, prefix, ctl):
            ctl[1] += 1
            if not line.startswith("generation 0 frame"):
                return
            if state["c"] is None:
                state["c"] = gl.attach(prefix, 0)
            c = state["c"]
            if c is not None:
                v = gl.stable(c.hdr, lambda: (int(c.hdr[1]), np.array(c.pos)))
                if v is not None and (not hist or hist[-1][0] != v[0]):
                    hist.append(v)
        t0 = time.time()
        info = gs._gather(sim.node("start_from_last").geometry(), body, sim)
        res = du.run(info, idle=60, on_line=on_line, frames=FRAMES, every=1)
        P = res["P"].astype(float)
        m = du.measure(info, P, body)
        rested = "(at rest)" in res["ended"]
        print("== %s [%s] run %d (%.0f s): %s | seam gap %.4f, inside %d, stretch %.2f" % (label, spec, run + 1, time.time() - t0, res["ended"], m["gap"], m["inside"], m["stretch"]))
        if rested or len(hist) < 30:
            sys.stdout.flush()
            continue
        frames = np.array([h[0] for h in hist])
        X = np.stack([h[1] for h in hist]).astype(float)          # (F, N, 3)
        step = np.linalg.norm(np.diff(X, axis=0), axis=2) / np.maximum(np.diff(frames), 1)[:, None]   # per frame
        last = step[-60:].max(axis=0)
        moving = np.flatnonzero(last > gl.SETTINGS["timestep"] * 1.2e-3)
        sd = du.signed_distance(P, body)
        seam_pts = set(info["pairs"].reshape(-1).tolist())
        print("frames %d - %d read; %d points still move faster than the rest speed in the last 60 frames (max %.2e m a frame)" % (
            frames[0], frames[-1], len(moving), last.max()))
        print("  moving points by panel: %s" % dict(collections.Counter(info["patch"][moving])))
        print("  their distance to the body: min %.4f median %.4f max %.4f m (skin offset %.4f); seam points among them %d" % (
            sd[moving].min(), np.median(sd[moving]), sd[moving].max(), sim.evalParm("skinoffset"), len(seam_pts & set(moving.tolist()))))
        top = moving[np.argsort(-last[moving])][:12]
        for i in top:
            d = X[:, i] - X[:, i].mean(axis=0)
            u, s, vt = np.linalg.svd(d[-120:], full_matrices=False)
            a = d[-120:] @ vt[0]
            spec_ = np.abs(np.fft.rfft(a - a.mean()))
            k = int(np.argmax(spec_[1:])) + 1
            print("  pt %5d %-6s uv (%.3f, %.3f) sd %+.4f m | %.2e m/frame, swing %.2e m along %s, period %.1f frames%s" % (
                i, info["patch"][i], info["uv"][i, 0], info["uv"][i, 1], sd[i], last[i], a.max() - a.min(), np.round(vt[0], 2),
                120.0 / k, " seam" if i in seam_pts else ""))
        # does the whole moving region swing together (one mode) or do points jitter apart?
        dm = X[-120:, moving] - X[-120:, moving].mean(axis=0)
        print("  coherence: first singular value carries %.0f %% of the moving points' motion" % (
            100.0 * np.linalg.svd(dm.reshape(len(dm), -1), compute_uv=False)[0] ** 2 / max((dm ** 2).sum(), 1e-30)))
        sys.stdout.flush()
    for k in parms:
        sim.parm(k).revertToDefaults()
