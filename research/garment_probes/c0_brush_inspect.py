"""Probe C0: how does Vellum Brush advance its simulation, and what does it do with incoming constraints?"""
import hou, os, re
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
hou.hipFile.load(HERE + "/prototype.hiplc", suppress_save_prompt=True, ignore_load_warnings=True)
obj = hou.node("/obj/garment")
br = obj.createNode("vellumbrush", "brush")
for i in range(3):
    br.setInput(i, obj.node("drape"), i)
br.cook(force=True)
print("brush cook errors", br.errors(), "warnings", br.warnings())
for name in ("simframe", "simmode", "livesim_settle", "livesim_damped", "postframes", "passes_settle", "niter_settle", "autostash", "usegravity_settle"):
    p = br.parm(name)
    print("  parm", name, "=", p.eval(), "| raw", p.rawValue() if hasattr(p, "rawValue") else "", "| menu", p.menuItems() if p.parmTemplate().type() == hou.parmTemplateType.Menu else "")
hits = {}
for c in br.allSubChildren():
    for p in c.parms():
        try:
            raw = p.rawValue()
        except Exception:
            continue
        for key in ("simframe", "livesim", "handle_draggedpoint", "hitpt"):
            if key in raw and c.type().category().name() != "Vop":
                hits.setdefault(key, []).append((c.path().replace(br.path(), ""), p.name(), raw[:90].replace("\n", " ")))
for k, v in hits.items():
    print("REF", k, len(v))
    for row in v[:12]:
        print("    ", row)
for c in br.allSubChildren():
    if c.type().name() in ("dopnet", "vellumsolver", "vellumobject", "multisolver", "vellumrestblend") or "constraint" in c.name().lower() or "weld" in c.name().lower() or "stitch" in c.name().lower():
        print("NODE", c.path().replace(br.path(), ""), c.type().category().name() + "/" + c.type().name())
sec = br.type().definition().sections()
print("HDA sections", sorted(sec.keys()))
vs = sec.get("ViewerStateModule") or sec.get("ViewerStateModule.py")
if vs:
    src = vs.contents()
    print("state module chars", len(src))
    for m in re.finditer(r".*(simframe|pressButton|livesim|\.cook\(|addEventLoopCallback|setFrame).*", src):
        print("   STATE:", m.group(0).strip()[:150])
