"""Probe L: where does the time go inside Vellum Brush and Vellum Solver? (Performance Monitor profile, headless)

Run: hython l_profile.py [edgelen]     default edgelen 0.0135 (about 5.6k points)"""
import hou, os, sys, json, time

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
exec(open(HERE + "/i_gui_build.py", encoding="utf-8").read())
EL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0135
r = build(edgelen=EL)
sim = hou.node(r["garment"]); dr = sim.node("drape")
print("points", r["points"], "errors", r["errors"])
for f in range(1, 31):
    hou.setFrame(f); dr.cook()
dr.geometry(0).saveToFile(HERE + "/l_cloth.bgeo.sc"); dr.geometry(1).saveToFile(HERE + "/l_con.bgeo.sc")
fg = sim.createNode("file", "frozen_cloth"); fg.parm("file").set(HERE + "/l_cloth.bgeo.sc")
fc = sim.createNode("file", "frozen_constraints"); fc.parm("file").set(HERE + "/l_con.bgeo.sc")
br = sim.createNode("vellumbrush", "brush"); br.setInput(0, fg); br.setInput(1, fc); br.setInput(2, sim.node("body"))
br.parm("simmode").set("settle"); br.parm("omitdynamics").set(0)


def tick(n):
    for _ in range(n):
        br.parm("simframe").set(br.parm("simframe").eval() + 1); br.cook(force=True)


def walk(node, out, depth=0):
    """Flatten the JSON stats tree into (self/total time, path, extra) rows."""
    if isinstance(node, dict):
        name = node.get("name") or node.get("path") or node.get("label") or ""
        t = None
        for k in ("time", "total_time", "cook_time", "self_time"):
            if k in node and isinstance(node[k], (int, float)):
                t = node[k]; break
        if t is not None:
            out.append((t, name, {k: v for k, v in node.items() if isinstance(v, (int, float, str)) and k not in ("name", "path")}))
        for v in node.values():
            walk(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            walk(v, out, depth + 1)


def profile(title, fn):
    opts = hou.PerfMonRecordOptions()
    for m in dir(opts):
        if m.startswith("setRecord"):
            try:
                getattr(opts, m)(m in ("setRecordCookStats", "setRecordSolveStats", "setRecordScriptStats"))
            except Exception:
                pass
    prof = hou.perfMon.startProfile(title, opts)
    t0 = time.time(); fn(); wall = time.time() - t0
    prof.stop()
    path = "%s/l_profile_%s.csv" % (HERE, title)
    prof.exportAsCSV(path)
    rows = open(path, encoding="utf-8", errors="replace").read().splitlines()
    print("\n=== %s: wall %.3f s, csv rows %d" % (title, wall, len(rows)))
    print("header:", rows[0][:300])
    return path, rows, wall


def top(rows, n=28, wall=None):
    import csv
    rd = list(csv.reader(rows))
    hdr = [h.strip() for h in rd[0]]
    def col(*names):
        for nm in names:
            for i, h in enumerate(hdr):
                if nm.lower() == h.lower():
                    return i
        for nm in names:
            for i, h in enumerate(hdr):
                if nm.lower() in h.lower():
                    return i
        return None
    ci_name, ci_time = col("Path", "Name", "Object"), col("Self Time", "Time")
    ci_type, ci_count = col("Event Type", "Type"), col("Count", "Cooks")
    data = []
    for row in rd[1:]:
        try:
            data.append((float(row[ci_time]), row[ci_name], row[ci_type] if ci_type is not None else "", row[ci_count] if ci_count is not None else ""))
        except Exception:
            pass
    data.sort(reverse=True)
    tot = sum(d[0] for d in data)
    print("columns used: name=%s time=%s type=%s count=%s ; sum of time column %.3f" % (hdr[ci_name], hdr[ci_time], hdr[ci_type] if ci_type is not None else None, hdr[ci_count] if ci_count is not None else None, tot))
    for t, name, ty, cnt in data[:n]:
        print("  %8.4f s  %5.1f%%  x%-5s %-28s %s" % (t, 100 * t / tot if tot else 0, cnt, ty[:28], name[-95:]))


tick(4)
p, rows, wall = profile("brush_5ticks", lambda: tick(5))
top(rows)

# the same brush with collisions on the GPU volume path and no self collision
br.parm("enablecollisions").set("volume"); br.parm("doselfcollisions").set(0)
tick(4)
p, rows, wall = profile("brush_5ticks_densevolume_noself", lambda: tick(5))
top(rows, n=34)
if os.environ.get("ONLY_BRUSH"):
    sys.exit(0)

vs = sim.createNode("vellumsolver", "plain"); vs.setInput(0, sim.node("place_back")); vs.setInput(1, sim.node("cloth"), 1); vs.setInput(2, sim.node("body"))
for f in range(1, 5):
    hou.setFrame(f); vs.cook()
def frames():
    for f in range(5, 10):
        hou.setFrame(f); vs.cook()
p, rows, wall = profile("vellumsolver_5frames", frames)
top(rows)
