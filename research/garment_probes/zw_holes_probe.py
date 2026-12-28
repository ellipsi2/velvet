"""Open borders (holes) of Shinano's skin (drape_util.SKIN): loops, sizes, bounding boxes; and a polyfill of them."""
import sys, numpy as np, hou
from collections import defaultdict
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
g = hou.node("/obj").createNode("geo", "holes")
skin = du.avatar_skin(g)
geo = skin.geometry()
P = np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3)
ec = defaultdict(int)
for pr in geo.prims():
    v = [x.point().number() for x in pr.vertices()]
    for a, b in zip(v, v[1:] + v[:1]):
        ec[(min(a, b), max(a, b))] += 1
border = [e for e, c in ec.items() if c == 1]
adj = defaultdict(list)
for a, b in border:
    adj[a].append(b); adj[b].append(a)
seen, loops = set(), []
for s in adj:
    if s in seen:
        continue
    comp, stack = [], [s]
    while stack:
        u = stack.pop()
        if u in seen:
            continue
        seen.add(u); comp.append(u); stack += adj[u]
    loops.append(comp)
print("border edges", len(border), "loops", len(loops), "nonmanifold edges", sum(1 for c in ec.values() if c > 2))
for c in sorted(loops, key=len, reverse=True)[:25]:
    q = P[c]
    print("loop %4d pts  x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f" % (len(c), *[v for k in range(3) for v in (q[:, k].min(), q[:, k].max())]))
names = geo.primStringAttribValues("name")
pn = {}
for pr, n in zip(geo.prims(), names):
    for x in pr.vertices():
        pn[x.point().number()] = n
print("by extent:")
for c in sorted(loops, key=lambda c: -np.ptp(P[c], axis=0).max())[:12]:
    q = P[c]
    print("loop %4d pts %-10s ext %.3f x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f" % (len(c), pn[c[0]], np.ptp(q, axis=0).max(), *[v for k in range(3) for v in (q[:, k].min(), q[:, k].max())]))
