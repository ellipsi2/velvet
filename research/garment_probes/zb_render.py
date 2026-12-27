"""Renders zb_tshirt.bgeo.sc on the avatar skin (OpenGL ROP, hython) to zb_tshirt_<view>.png, for looking at the
drape.  One view per run: a second render in the same hython crashed in the Vulkan viewport (segmentation fault in
GR_FillAttributesVK::createNormalAttribute).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zb_render.py front|side|back|top"""
import os, sys
import hou
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tests"))
import drape_util as du

VIEWS = {"front": ((0, 0.92, 1.3), (0, 0, 0)), "side": ((1.3, 0.92, 0), (0, 90, 0)), "back": ((0, 0.92, -1.3), (0, 180, 0)),
         "top": ((0.9, 1.6, 0.9), (-35, 45, 0))}
view = sys.argv[1] if len(sys.argv) > 1 else "front"
obj = hou.node("/obj")


def shaded(geo_node, src, rgb):
    clean = geo_node.createNode("attribdelete"); clean.setInput(0, src); clean.parm("primdel").set("shop_materialpath material_override")
    col = geo_node.createNode("color"); col.setInput(0, clean); col.parmTuple("color").set(rgb)
    col.setDisplayFlag(True); col.setRenderFlag(True)


body = obj.createNode("geo", "avatar")
shaded(body, du.avatar_skin(body), (0.75, 0.72, 0.7))
cloth = obj.createNode("geo", "tshirt")
f = cloth.createNode("file"); f.parm("file").set(os.path.join(HERE, "zb_tshirt.bgeo.sc").replace("\\", "/"))
shaded(cloth, f, (0.85, 0.25, 0.2))
cam = obj.createNode("cam", "cam")
cam.parm("resx").set(800); cam.parm("resy").set(800)
cam.parmTuple("t").set(VIEWS[view][0]); cam.parmTuple("r").set(VIEWS[view][1])
env = obj.createNode("envlight", "env")
key = obj.createNode("hlight::2.0" if hou.nodeType(hou.objNodeTypeCategory(), "hlight::2.0") else "hlight", "key")
key.parmTuple("t").set(tuple(c * 2 for c in VIEWS[view][0])); key.parmTuple("r").set(VIEWS[view][1])
rop = hou.node("/out").createNode("opengl", "shot")
rop.parm("camera").set(cam.path()); rop.parm("trange").set(0); rop.parm("shadows").set(0)
rop.parm("picture").set(os.path.join(HERE, "zb_tshirt_%s.png" % view).replace("\\", "/"))
rop.render()
print(view, os.path.exists(os.path.join(HERE, "zb_tshirt_%s.png" % view)))
