"""Does Garment Chain / Garment Workspace build MD's 2D window and 3D window (docs/md_comparison.md row 2D Window)?
Run in a GUI Houdini, after its UI is up (a fresh session with the default desktop: one Scene View):
  houdini -foreground waitforui research/garment_probes/zl_workspace_gui.py
(Steam Indie: steam -applaunch 502570 waitforui <this file>, with the velvet package installed.)
It builds the starter chain with the workspace, lets the panes settle and the drape run (10 s on a Qt single-shot timer), writes what
each pane tab shows to zl_workspace_gui.out (type, network, pinned, viewport type and camera, the state, the objects
it displays) and each Scene Viewer's viewport to zl_workspace_gui_<n>_<object>.png (a Qt grab of the main window is black), then quits without saving."""
import json, os
import hou

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else "J:/Dev/velvet/research/garment_probes"
OUT, PNG = os.path.join(HERE, "zl_workspace_gui.out"), os.path.join(HERE, "zl_workspace_gui.png")
with open(OUT, "w") as f:                                # the UI is up
    f.write("started\n")
import garment_tools as gt

before = [(p.type().name(), p.name()) for p in hou.ui.paneTabs()]
r = gt.make_chain(workspace=True)


def inspect():
    try:
        _inspect()
    except Exception as e:
        with open(OUT, "a") as f:
            f.write("\ninspect failed: %r\n" % e)
    finally:
        try:
            import garment_shape
            garment_shape.stop() if garment_shape.session() else None
        finally:                                           # hou.exit inside the Qt timer callback hung Houdini
            import hdefereval
            hdefereval.executeDeferred(lambda: hou.exit(suppress_save_prompt=True))


def _inspect():
    rows = []
    for p in hou.ui.paneTabs():
        row = {"tab": p.name(), "type": p.type().name()}
        if p.type() == hou.paneTabType.SceneViewer:
            vp = p.curViewport()
            row.update(pwd=p.pwd().path(), pinned=p.isPin(), viewport=vp.type().name(), state=p.currentState(),
                       ortho=vp.type() in (hou.geometryViewportType.Front, hou.geometryViewportType.Top, hou.geometryViewportType.Right,
                                           hou.geometryViewportType.Back, hou.geometryViewportType.Left, hou.geometryViewportType.Bottom),
                       split=p.pane().getSplitFraction() if hasattr(p.pane(), "getSplitFraction") else None,
                       size=list(p.contentSize()) if hasattr(p, "contentSize") else None,
                       displayed=getattr(p.pwd().displayNode(), "path", lambda: None)() if hasattr(p.pwd(), "displayNode") else None,
                       objects=[n.path() for n in p.pwd().children()] if p.pwd().path() == "/obj" else [p.pwd().path()])
            shown = p.pwd().displayNode() if hasattr(p.pwd(), "displayNode") else None
            if shown is not None and shown.geometry() is not None:   # lines in what the viewer shows (not the tools' guides)
                row["open_polys"] = sum(1 for q in shown.geometry().prims() if q.type() == hou.primType.Polygon and not q.isClosed())
        elif p.type() == hou.paneTabType.NetworkEditor:
            row.update(pwd=p.pwd().path())
        rows.append(row)
    import garment_shape
    S = garment_shape.session()
    frame = S.log[-1][1] if S is not None and S.log else None
    with open(OUT, "w") as f:
        json.dump({"before": before, "chain": r, "panes": rows, "solver_frame": frame}, f, indent=1)
    shots = []
    for i, p in enumerate(v for v in hou.ui.paneTabs() if v.type() == hou.paneTabType.SceneViewer):
        try:                                               # each viewer's viewport as a one-frame flipbook to a file
            fb = p.flipbookSettings().stash()
            path = PNG.replace(".png", "_%d_%s.png" % (i, p.pwd().name()))
            fb.output(path); fb.outputToMPlay(False); fb.frameRange((hou.frame(), hou.frame()))
            p.flipbook(p.curViewport(), fb)
            shots.append(path)
        except Exception as e:
            shots.append("failed: %r" % e)
    with open(OUT, "a") as f:
        f.write("\nviewport shots: %s\n" % shots)


from PySide6 import QtCore
QtCore.QTimer.singleShot(10000, inspect)
