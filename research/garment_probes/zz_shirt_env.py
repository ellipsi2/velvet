"""The stage-2 shirt's solver model gathered plain (as zz_shirt_ab.py) and after the test's imports (the viewer states):
which keys differ."""
import os, sys, zlib
sys.path.insert(0, "J:/Dev/velvet/tests")
import hou, numpy as np
import drape_util as du, garment_tools as gtools, garment_shape as gs


def gather():
    hou.hipFile.clear(suppress_save_prompt=True)
    r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(r["shape"])
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def sig(v):
    try:
        a = np.asarray(v)
        if a.dtype != object:
            return "%s %s %08x" % (a.dtype, a.shape, zlib.crc32(np.ascontiguousarray(a).tobytes()))
    except Exception:
        pass
    return repr(v)[:200]


a = {k: sig(v) for k, v in gather().items()}
sys.path.insert(0, "J:/Dev/velvet/houdini/viewer_states")
import garment_trim_state, garment_shape_drag, garment_pattern_edit   # as tests/test_button_topstitch_shirt.py
b = {k: sig(v) for k, v in gather().items()}
print("keys", sorted(a))
for k in sorted(set(a) | set(b)):
    if a.get(k) != b.get(k):
        print("differs", k, a.get(k), "|", b.get(k))
print("done")
