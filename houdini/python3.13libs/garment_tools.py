"""Garment pattern tools: seven SOP assets and the shelf tool that builds the chain around them.

Design and evidence: research/garment_studio_plan.md (sections 4.1 - 4.3, 5.3).  The VEX is the code of the probe
research/garment_probes/d_design.py; the only new part is that Garment Sew reads its seams from a multiparm.

    garment_pattern panels drawn and edited in the viewport; one curve per edge, prim attributes panel + edge + edgeid,
                    then the edges of the panels' internal lines and shapes (internal, hole, baseline, shape; run
                    time in garment_pattern.py and garment_internal.py: Cut / Cut & Sew along an internal line
                    replaced the Garment Cut node)
    garment_sew     seams as pairs of edge ids, or of (panel, position inside the panel's bounding box) -> seam, seamside, rev, segs
    garment_mesh    per-panel triangle mesh, ordered edge groups <panel>_e<edge>, detail numseams / seam<i>_a / seam<i>_b;
                    internal lines are edges of the triangles, holes are cut out, baselines are left out
    garment_avatar  an FBX avatar: output 1 its skin parts (the body), output 2 its bounding volumes and arrangement
                    points (run time in garment_arrange.py), output 3 its tape measures (garment_measure.py)
    garment_arrange Garment Mesh's panels bent onto arrangement points or placed directly on a surface, flipped
                    and reset (garment_arrange.py)
    garment_sim     the placed panels + the body: a cloth solver process sews and drapes them in real time and follows
                    the pattern while it is edited; its drag tool pulls the cloth (run time in garment_shape.py);
                    output 2 the trim on the cloth (buttons, topstitches: garment_trim.py; OBJ trims: garment_objtrim.py),
                    output 3 the 3D garment measures (garment_measure.py); output 0 also carries the fabrics'
                    materials (garment_material.py)
    garment_finish  Garment Sim's garment and trims as they leave: output mesh (triangle / quad grid / quad optimized,
                    garment_retopo.py), Rendering Thickness, UV layout (garment_uv.py), materials, Bake Textures
                    (garment_bake.py), UV Snapshot and export (garment_finish.py)

Build the asset file (Indie licence, run with hython):
    hython -c "import garment_tools; garment_tools.build_hdas()"
Shelf tool Garment > Garment Chain calls make_chain()."""
import functools, math, os, shutil, threading, time
import hou
import garment_link

HDA_FILE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "otls", "garment_tools.hdalc")).replace("\\", "/")
SHELF_FILE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "toolbar", "garment.shelf")).replace("\\", "/")

VEX_SPACING = '''
// a panel's own Particle Distance (Garment Pattern: prim pdist, the largest over the panel's edges), else Edge Length
float spacing(int geo; string pn; float edgelen) {
    float sp = 0;
    if (hasprimattrib(geo, "pdist"))
        foreach (int q; findattribval(geo, "prim", "panel", pn)) sp = max(sp, prim(geo, "pdist", q));
    return sp > 0 ? sp : edgelen;
}
'''

VEX_SEW = VEX_SPACING + '''
// a seam side = the id of an edge of a Garment Pattern node (it stays on that edge when points move), or, for
// outlines without ids, panel name + position relative to that panel's bounding box.  Range A / B: the stretch t0..t1
// (fractions of the edge's length from its start) that is sewn (MD: Free Sewing; 0..1 the whole edge, Segment
// Sewing).  An edge may carry several seams on stretches that do not overlap (MD: 1:N Segment / Free Sewing).
// Per edge: arrays st0 st1 (the stretch), sseam (seam made), sidx (entry of Seams), sside, ssegs, srev, sorted by st0;
// garment_mesh cuts the edge into those stretches and the unsewn ones between them.
int ns = chi("../seams");
float edgelen = chf("../edgelen");
if (!hasprimattrib(0, "panel") || !hasprimattrib(0, "edge")) { error("Garment Sew: connect the output of Garment Pattern"); return; }
int has_id = hasprimattrib(0, "edgeid");
addprimattrib(0, "seam", -1); addprimattrib(0, "seamidx", -1); addprimattrib(0, "seamside", 0); addprimattrib(0, "segs", 1); addprimattrib(0, "rev", 0);
float fnone[]; int inone[];
addprimattrib(0, "st0", fnone); addprimattrib(0, "st1", fnone);
addprimattrib(0, "sseam", inone); addprimattrib(0, "sidx", inone); addprimattrib(0, "sside", inone); addprimattrib(0, "ssegs", inone); addprimattrib(0, "srev", inone);
int np = nprimitives(0);
int RA[], RB[], RI[], RN[], RV[], RVA[], SH[]; float A0[], A1[], B0[], B1[];   // the seams made: edges, entry, segments, reverse (b, a), shared sides, stretches
float props[]; string names[]; int zips[], zsegs[], inact[];
int k = 0;                                            // seams made so far: `seam` counts those, `seamidx` is the entry in Seams
for (int i = 0; i < ns; i++) {
    int ea = chi(sprintf("../edgea%d", i + 1)), eb = chi(sprintf("../edgeb%d", i + 1));
    int a, b, rev;
    // an id names an edge only while one edge has it
    int ca = has_id && ea >= 0 ? findattribvalcount(0, "prim", "edgeid", ea) : -1;
    int cb = has_id && eb >= 0 ? findattribvalcount(0, "prim", "edgeid", eb) : -1;
    if (has_id && ea >= 0 && eb >= 0 && (ca == 0 || cb == 0)) {
        int arch[] = detail(0, "archivededges");      // an edge of an archived pattern (Pattern Archive): left out without a warning
        if (find(arch, ea) < 0 && find(arch, eb) < 0) warning("seam %d: its edge was deleted from the pattern; the seam is ignored", i + 1);
        continue;
    }
    if (ca == 1 && cb == 1) {
        a = findattribval(0, "prim", "edgeid", ea); b = findattribval(0, "prim", "edgeid", eb);
        rev = chi(sprintf("../flip%d", i + 1));
    } else {
        string pa = chs(sprintf("../panela%d", i + 1)), pb = chs(sprintf("../panelb%d", i + 1));
        vector2 qa = chu(sprintf("../posa%d", i + 1)), qb = chu(sprintf("../posb%d", i + 1));
        vector ra = set(qa.x, qa.y, 0), rb = set(qb.x, qb.y, 0);
        vector ua, ub, mn, mx;
        string ga = "@panel=" + pa, gb = "@panel=" + pb;
        if (pa == "" || pb == "" || len(expandprimgroup(0, ga)) == 0 || len(expandprimgroup(0, gb)) == 0) { error("seam %d: panel '%s' or '%s' not found", i + 1, pa, pb); continue; }
        getbbox(0, ga, mn, mx); xyzdist(0, ga, mn + ra * (mx - mn), a, ua);
        getbbox(0, gb, mn, mx); xyzdist(0, gb, mn + rb * (mx - mn), b, ub);
        // direction: each position is nearer to one end of its edge; if those ends differ, edge B is emitted reversed
        rev = (ua.x < 0.5) != (ub.x < 0.5);
    }
    vector2 sa = chu(sprintf("../rangea%d", i + 1)), sb = chu(sprintf("../rangeb%d", i + 1));
    float a0 = clamp(min(sa.x, sa.y), 0, 1), a1 = clamp(max(sa.x, sa.y), 0, 1), b0 = clamp(min(sb.x, sb.y), 0, 1), b1 = clamp(max(sb.x, sb.y), 0, 1);
    if (a1 - a0 < 1e-4 || b1 - b0 < 1e-4) { error("seam %d: its range is empty", i + 1); continue; }
    if (a == b && min(a1, b1) - max(a0, b0) > 1e-4) { error("seam %d: both sides are the same edge", i + 1); continue; }
    int clash = 0;
    for (int j = 0; j < k; j++) {
        for (int side = 0; side < 2; side++) {
            int e = side ? RB[j] : RA[j]; float t0 = side ? B0[j] : A0[j], t1 = side ? B1[j] : A1[j];
            if ((e == a && min(t1, a1) - max(t0, a0) > 1e-4) || (e == b && min(t1, b1) - max(t0, b0) > 1e-4)) clash = 1;
        }
    }
    // Shares Stretch (share#, MD's Layer Clone: garment_layer): a side lying exactly on the stretch of a seam made
    // before is sewn to that seam's points (the same polyline, no new one on the edge); any other overlap is a clash
    int alias_a = -1, alias_b = -1, aside_a = 0, aside_b = 0;
    if (clash && chi(sprintf("../share%d", i + 1))) {
        clash = 0;
        for (int j = 0; j < k; j++) {
            for (int side = 0; side < 2; side++) {
                int e = side ? RB[j] : RA[j]; float t0 = side ? B0[j] : A0[j], t1 = side ? B1[j] : A1[j];
                if (e == a && min(t1, a1) - max(t0, a0) > 1e-4) {
                    if (alias_a < 0 && abs(t0 - a0) < 1e-4 && abs(t1 - a1) < 1e-4) { alias_a = j; aside_a = side; } else clash = 1;
                }
                if (e == b && min(t1, b1) - max(t0, b0) > 1e-4) {
                    if (alias_b < 0 && abs(t0 - b0) < 1e-4 && abs(t1 - b1) < 1e-4) { alias_b = j; aside_b = side; } else clash = 1;
                }
            }
        }
        if (alias_a >= 0 && alias_b >= 0) clash = 1;
    }
    if (clash) { error("seam %d: edge already sewn there (the stretches of the seams on one edge must not overlap)", i + 1); continue; }
    float la = primintrinsic(0, "measuredperimeter", a) * (a1 - a0), lb = primintrinsic(0, "measuredperimeter", b) * (b1 - b0);
    float L = max(la, lb);
    if (L > 1.5 * min(la, lb)) warning("seam %d: lengths %.3f and %.3f differ by more than 1.5x", i + 1, la, lb);
    // both sides get the same count; panels of different Particle Distances are sewn at the finer one
    float sp = min(spacing(0, prim(0, "panel", a), edgelen), spacing(0, prim(0, "panel", b), edgelen));
    int n = max(1, int(ceil(L / sp - 1e-6)));
    int reva = 0;                                         // side a emitted against its edge (only to match a shared side)
    if (alias_b >= 0) {                                   // side b is seam alias_b's points: their count and direction
        n = RN[alias_b];
        int db = aside_b ? RV[alias_b] : RVA[alias_b];
        reva = db != rev; rev = db;
        append(SH, -1); append(SH, 0); append(SH, alias_b); append(SH, aside_b);
        b = -1;
    } else if (alias_a >= 0) {
        n = RN[alias_a];
        int da = aside_a ? RV[alias_a] : RVA[alias_a];
        reva = da; rev = da != rev;
        append(SH, alias_a); append(SH, aside_a); append(SH, -1); append(SH, 0);
        a = -1;
    } else {
        append(SH, -1); append(SH, 0); append(SH, -1); append(SH, 0);
    }
    append(RA, a); append(RB, b); append(RI, i); append(RN, n); append(RV, rev); append(RVA, reva);
    append(A0, a0); append(A1, a1); append(B0, b0); append(B1, b1);
    // Seamline Property (garment_shape._gather): entry, Turned, Fold Angle, Fold Strength, Tension type (0 Ease, 1
    // Stretch), Tension Strength, Ratio, Sublayer (0 none, 1 back, 2 front), Hidden, Pressed (garment_place.press)
    append(props, float(i)); append(props, float(chi(sprintf("../turned%d", i + 1))));
    append(props, chf(sprintf("../foldangle%d", i + 1))); append(props, chf(sprintf("../foldstrength%d", i + 1)));
    append(props, float(chi(sprintf("../tensiontype%d", i + 1)))); append(props, chf(sprintf("../tension%d", i + 1)));
    append(props, chf(sprintf("../ratio%d", i + 1))); append(props, float(chi(sprintf("../sublayer%d", i + 1))));
    append(props, float(chi(sprintf("../hidden%d", i + 1)))); append(props, float(chi(sprintf("../pressed%d", i + 1))));
    append(names, chs(sprintf("../sname%d", i + 1)));
    // Zipper (garment_zipper): its id (0: a seam) and 2 x its order along the zipper (+1: it runs against its edge)
    append(zips, chi(sprintf("../zipper%d", i + 1))); append(zsegs, chi(sprintf("../zipseg%d", i + 1)));
    // Inactive (MD's Deactivate Sewing Lines, garment_layer): the seam is made but not sewn
    append(inact, chi(sprintf("../inactive%d", i + 1)));
    k++;
}
for (int p = 0; p < np; p++) {
    float t0s[], t1s[]; int ks[], is[], sides[], segs[], revs[];
    for (int j = 0; j < k; j++) {
        for (int side = 0; side < 2; side++) {
            if ((side ? RB[j] : RA[j]) != p) continue;
            float t0 = side ? B0[j] : A0[j];
            int at = 0;                                       // sorted by the start of the stretch
            while (at < len(t0s) && t0s[at] < t0) at++;
            insert(t0s, at, t0); insert(t1s, at, side ? B1[j] : A1[j]); insert(ks, at, j); insert(is, at, RI[j]);
            insert(sides, at, side); insert(segs, at, RN[j]); insert(revs, at, side ? RV[j] : RVA[j]);
        }
    }
    float per = primintrinsic(0, "measuredperimeter", p);
    int whole = max(1, int(ceil(per / spacing(0, prim(0, "panel", p), edgelen) - 1e-6)));
    setprimattrib(0, "st0", p, t0s); setprimattrib(0, "st1", p, t1s); setprimattrib(0, "sseam", p, ks); setprimattrib(0, "sidx", p, is);
    setprimattrib(0, "sside", p, sides); setprimattrib(0, "ssegs", p, segs); setprimattrib(0, "srev", p, revs);
    if (len(ks)) {                                       // the first seam on the edge (one seam over the whole edge: as before)
        setprimattrib(0, "seam", p, ks[0]); setprimattrib(0, "seamidx", p, is[0]); setprimattrib(0, "seamside", p, sides[0]); setprimattrib(0, "rev", p, revs[0]);
    }
    setprimattrib(0, "segs", p, len(ks) == 1 && t0s[0] < 1e-6 && t1s[0] > 1 - 1e-6 ? segs[0] : whole);
}
setdetailattrib(0, "numseams", k);
setdetailattrib(0, "edgelen", edgelen);
setdetailattrib(0, "seamprops", props);
setdetailattrib(0, "seamnames", names);
setdetailattrib(0, "seamzip", zips);
setdetailattrib(0, "seamzseg", zsegs);
setdetailattrib(0, "seaminactive", inact);
setdetailattrib(0, "seamshare", SH);                // per seam: (seam, side) whose points side a / b shares, -1 none
'''

VEX_RESAMPLE = VEX_SPACING + '''
// every edge becomes polylines: its sewn stretches (Garment Sew: st0 st1, each with exactly ssegs segments, the same
// count on both sides of a seam; srev emits it the other way) and the unsewn stretches between them; each keeps its
// panel's spacing (Particle Distance, else Edge Length: the triangle size inside the panel) and collision thickness.
// `edge` is numbered again per panel in this order: Planar Patch names its ordered groups <panel>_e<edge> by it
if (!hasprimattrib(0, "panel") || !hasprimattrib(0, "edge")) { error("Garment Mesh: connect the output of Garment Pattern or Garment Sew"); return; }
int has_segs = hasprimattrib(0, "segs"), has_seam = hasprimattrib(0, "seam"), has_ct = hasprimattrib(0, "cthick");
int has_st = hasprimattrib(0, "st0");
int has_fab = hasprimattrib(0, "fabric");
// internal lines and shapes (Garment Pattern): baselines are reference lines and are not meshed; the rest keep `hole`
// and `internal` for the patch (an internal edge is an edge of the triangles, a hole is cut out)
int has_int = hasprimattrib(0, "internal"), has_hole = hasprimattrib(0, "hole"), has_bl = hasprimattrib(0, "baseline");
float edgelen = chf("../edgelen");
addprimattrib(0, "spacing", 0.0); addprimattrib(0, "cthick", 0.0); addprimattrib(0, "fabric", "Default_Fabric");
addprimattrib(0, "seam", -1); addprimattrib(0, "seamside", 0);
if (has_int) { addprimattrib(0, "internal", 0); addprimattrib(0, "hole", 0); }
string pnames[]; int pcount[];
int np = nprimitives(0);
for (int p = 0; p < np; p++) {
    if (has_bl && prim(0, "baseline", p)) { removeprim(0, p, 1); continue; }
    string pn = prim(0, "panel", p);
    float sp = spacing(0, pn, edgelen), ct = 0;
    if (has_ct) foreach (int r; findattribval(0, "prim", "panel", pn)) ct = max(ct, prim(0, "cthick", r));
    string fab = has_fab ? prim(0, "fabric", p) : "";     // the panel's fabric (Fabric List), the same on all its edges
    if (fab == "") fab = "Default_Fabric";
    int vt[] = primvertices(0, p); int M = len(vt) - 1;
    vector pos[]; float cum[]; resize(pos, M + 1); resize(cum, M + 1);
    for (int k = 0; k <= M; k++) {
        pos[k] = point(0, "P", vertexpoint(0, vt[k]));
        cum[k] = k == 0 ? 0 : cum[k - 1] + distance(pos[k], pos[k - 1]);
    }
    // the stretches: [t0, t1, segments (0: from the spacing), seam, side, reverse]
    float T0[], T1[]; int NS[], SM[], SD[], RV[];
    float st0[], st1[]; int ss[], sd[], sn[], sr[];
    if (has_st) {
        st0 = prim(0, "st0", p); st1 = prim(0, "st1", p); ss = prim(0, "sseam", p); sd = prim(0, "sside", p); sn = prim(0, "ssegs", p); sr = prim(0, "srev", p);
    } else if (has_seam && prim(0, "seam", p) >= 0) {     // an older Garment Sew output: one seam over the whole edge
        st0 = array(0.0); st1 = array(1.0); ss = array(int(prim(0, "seam", p))); sd = array(int(prim(0, "seamside", p)));
        sn = array(has_segs ? int(prim(0, "segs", p)) : 0); sr = array(int(prim(0, "rev", p)));
    }
    float at = 0;
    for (int j = 0; j < len(st0); j++) {
        if (st0[j] > at + 1e-6) { append(T0, at); append(T1, st0[j]); append(NS, 0); append(SM, -1); append(SD, 0); append(RV, 0); }
        append(T0, st0[j]); append(T1, st1[j]); append(NS, sn[j]); append(SM, ss[j]); append(SD, sd[j]); append(RV, sr[j]);
        at = st1[j];
    }
    if (at < 1 - 1e-6) { append(T0, at); append(T1, 1.0); append(NS, 0); append(SM, -1); append(SD, 0); append(RV, 0); }
    int pi = find(pnames, pn);
    if (pi < 0) { append(pnames, pn); append(pcount, 0); pi = len(pnames) - 1; }
    for (int s = 0; s < len(T0); s++) {
        float u0 = cum[M] * T0[s], u1 = cum[M] * T1[s];
        int n = NS[s] > 0 ? NS[s] : max(1, int(ceil((u1 - u0) / sp - 1e-6)));
        int q = addprim(0, "polyline");
        for (int j = 0; j <= n; j++) {
            float t = u0 + (u1 - u0) * (RV[s] ? n - j : j) / n;   // reverse: emit the stretch in the opposite direction
            int k = 0;
            while (k < M - 1 && cum[k + 1] < t) k++;
            float seg = cum[k + 1] - cum[k];
            addvertex(0, q, addpoint(0, lerp(pos[k], pos[k + 1], seg > 0 ? clamp((t - cum[k]) / seg, 0, 1) : 0)));
        }
        setprimattrib(0, "panel", q, pn);
        setprimattrib(0, "spacing", q, sp); setprimattrib(0, "cthick", q, ct); setprimattrib(0, "fabric", q, fab);
        setprimattrib(0, "edge", q, pcount[pi]); pcount[pi]++;
        setprimattrib(0, "seam", q, SM[s]);
        setprimattrib(0, "seamside", q, SD[s]);
        if (has_int) { setprimattrib(0, "internal", q, int(prim(0, "internal", p))); setprimattrib(0, "hole", q, has_hole ? int(prim(0, "hole", p)) : 0); }
    }
    removeprim(0, p, 1);
}
'''

VEX_HOLES = '''
// MD's holes (Garment Pattern: a closed internal shape with Convert to Hole, an internal dart): the triangles inside
// one go.  Their edges are edges of the triangles (input 1: this panel's resampled edges), so a triangle is inside or
// outside as a whole; the centroid decides, even-odd over all hole edges
if (!hasprimattrib(1, "hole")) return;
int vt[] = primvertices(0, @primnum);
vector c = 0;
foreach (int v; vt) c += point(0, "P", vertexpoint(0, v));
c /= max(1, len(vt));
int inside = 0;
for (int p = 0; p < nprimitives(1); p++) {
    if (!prim(1, "hole", p)) continue;
    int pts[] = primpoints(1, p);
    for (int k = 0; k + 1 < len(pts); k++) {
        vector a = point(1, "P", pts[k]), b = point(1, "P", pts[k + 1]);
        if ((a.y > c.y) != (b.y > c.y) && c.x < a.x + (c.y - a.y) * (b.x - a.x) / (b.y - a.y)) inside = !inside;
    }
}
if (inside) removeprim(0, @primnum, 1);
'''

# Garment Fit (garment_fit): each point's signed distance to the body (input 1, triangles with outward faces) and the
# body's normal there, for Pressure Points
VEX_FIT_BODY = '''
int pr; vector uv;
float d = xyzdist(1, @P, pr, uv);
vector n = prim_normal(1, pr, uv);
f@bodydist = dot(@P - primuv(1, "P", pr, uv), n) < 0 ? -d : d;
v@bodyn = n;
'''
VEX_TRIANGLES = '''
// per triangle: its three point numbers, for garment_shape._gather
int vt[] = primvertices(0, @primnum);
if (len(vt) != 3) { i@p0 = -1; return; }
i@p0 = vertexpoint(0, vt[0]); i@p1 = vertexpoint(0, vt[1]); i@p2 = vertexpoint(0, vt[2]);
'''

VEX_RESUME = '''
// start the simulation where the cloth was after the last one: each point takes the position that the nearest point
// of the same panel, in pattern space, had in the last drape (input 1: that drape with P = pattern, P3 = position)
if (npoints(1) == 0) return;
int pr; vector uv;
xyzdist(1, "@panel=" + s@patch, v@pattern, pr, uv);
if (pr < 0) return;                                 // a panel the last drape did not have stays where it was placed
@P = primuv(1, "P3", pr, uv);
// A point outside the old outline (the panel grew) would land on the old border, and all of them on the same spot:
// continue the nearest triangle's own map from pattern space to its position instead.  Inside the triangle this is
// the same position as above.
int pts[] = primpoints(1, pr);
if (len(pts) != 3) return;
vector a = point(1, "P", pts[0]), e1 = point(1, "P", pts[1]) - a, e2 = point(1, "P", pts[2]) - a, d = v@pattern - a;
float d11 = dot(e1, e1), d12 = dot(e1, e2), d22 = dot(e2, e2), det = d11 * d22 - d12 * d12;
if (det < 1e-14) return;
float s = (d22 * dot(d, e1) - d12 * dot(d, e2)) / det, t = (d11 * dot(d, e2) - d12 * dot(d, e1)) / det;
vector A = point(1, "P3", pts[0]);
@P = A + s * (vector(point(1, "P3", pts[1])) - A) + t * (vector(point(1, "P3", pts[2])) - A);
'''

VEX_SEAM_GROUPS = '''
// seam -> names of the ORDERED groups Planar Patch made (groups copied in VEX lose their order)
int ns = detail(1, "numseams");
setdetailattrib(0, "numseams", ns);
string ga[], gb[]; resize(ga, ns); resize(gb, ns);
for (int p = 0; p < nprimitives(1); p++) {
    int s = prim(1, "seam", p);
    if (s < 0 || s >= ns) continue;
    string pn = prim(1, "panel", p); int e = prim(1, "edge", p); int side = prim(1, "seamside", p);
    if (side) gb[s] = sprintf("%s_e%d", pn, e); else ga[s] = sprintf("%s_e%d", pn, e);
}
// a side that shares the stretch of an earlier seam (Garment Sew: share#, Layer Clone) is that seam's group
int sh[];
if (hasdetailattrib(1, "seamshare")) sh = detail(1, "seamshare");
for (int s = 0; s < ns && len(sh) >= 4 * ns; s++) {
    for (int side = 0; side < 2; side++) {
        int j = sh[4 * s + 2 * side];
        if (j < 0 || j >= s) continue;
        string g = sh[4 * s + 2 * side + 1] ? gb[j] : ga[j];
        if (side) gb[s] = g; else ga[s] = g;
    }
}
for (int s = 0; s < ns; s++) {
    if (ga[s] != "") setdetailattrib(0, sprintf("seam%d_a", s), ga[s]);
    if (gb[s] != "") setdetailattrib(0, sprintf("seam%d_b", s), gb[s]);
}
// Seamline Property of each seam made (Garment Sew: 10 numbers a seam, and its name) for garment_shape._gather
if (hasdetailattrib(1, "seamprops")) {
    float sp[] = detail(1, "seamprops"); string sn[] = detail(1, "seamnames");
    setdetailattrib(0, "seamprops", sp); setdetailattrib(0, "seamnames", sn);
}
// the zippers' seams (Garment Sew: zipper#, zipseg#; garment_zipper.ladders)
if (hasdetailattrib(1, "seamzip")) {
    int sz[] = detail(1, "seamzip"); int sg[] = detail(1, "seamzseg");
    setdetailattrib(0, "seamzip", sz); setdetailattrib(0, "seamzseg", sg);
}
// the inactive seams (Garment Sew: inactive#; garment_layer), not sewn
if (hasdetailattrib(1, "seaminactive")) { int si[] = detail(1, "seaminactive"); setdetailattrib(0, "seaminactive", si); }
// the panels' reinforcement and texture (Garment Pattern: garment_fabric.extra_of) for the mesh and the solver
if (hasdetailattrib(1, "garment_extra")) { string ge = detail(1, "garment_extra"); setdetailattrib(0, "garment_extra", ge); }
// buttons, buttonholes and topstitches (Garment Pattern: garment_trim.trim_of) for Garment Sim
if (hasdetailattrib(1, "garment_trim")) { string gt = detail(1, "garment_trim"); setdetailattrib(0, "garment_trim", gt); }
'''


def _main(fn):
    """Run on Houdini's main thread: the Python Shell pane runs code in its own thread."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        if threading.current_thread() is threading.main_thread():
            return fn(*args, **kwargs)
        import hdefereval
        return hdefereval.executeInMainThreadWithResult(fn, *args, **kwargs)
    return run


def _wrangle(parent, name, src, cls, code, inputs=()):
    w = parent.createNode("attribwrangle", name)
    w.setInput(0, src)
    for i, n in enumerate(inputs, 1):
        w.setInput(i, n)
    w.parm("class").set(cls)
    w.parm("snippet").set(code.strip() + "\n")
    return w


def _finish(sub, last, type_name, label, ptg, state=None, messages=None, inputs=1, min_inputs=1):
    """`last`: the node of output 0, or a list of the nodes of outputs 0, 1, ..."""
    lasts = last if isinstance(last, (list, tuple)) else [last]
    for i, node in enumerate(lasts):
        out = sub.createNode("output", "output%d" % i)
        out.setInput(0, node)
        out.parm("outputidx").set(i)
        if i == 0:
            out.setDisplayFlag(True); out.setRenderFlag(True)
    sub.layoutChildren()
    node = sub.createDigitalAsset(name=type_name, hda_file_name=HDA_FILE, description=label, min_num_inputs=min_inputs, max_num_inputs=inputs,
                                  ignore_external_references=True, create_backup=False)
    d = node.type().definition()
    if len(lasts) > 1:
        d.setMaxNumOutputs(len(lasts))
    d.setParmTemplateGroup(ptg, create_backup=False)
    d.setIcon("SOP_planarpatchfromcurves")
    d.setComment("Garment pattern tools (research/garment_studio_plan.md)")
    if state:                                              # Type Properties > Node > Default State
        d.addSection("DefaultState", state)
    if messages:                                           # Type Properties > Node > Message Nodes: inner warnings show on the asset
        d.addSection("MessageNodes", messages)
    d.save(HDA_FILE, node, create_backup=False)
    return node


def _materials_folder():
    """Garment Sim > Materials: the material of a fabric of the Fabric List (garment_material; MD: Property Editor >
    Material, Express Cartoon)."""
    cb = dict(script_callback="import garment_material; garment_material.material_from_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python)
    f = hou.FolderParmTemplate("materialsfolder", "Materials", folder_type=hou.folderType.Simple)
    f.addParmTemplate(hou.StringParmTemplate("matfabric", "Fabric", 1, default_value=("Default_Fabric",), menu_type=hou.menuType.StringReplace,
                                             item_generator_script="import garment_shape\nreturn garment_shape.menu_fabrics(kwargs['node'])",
                                             item_generator_script_language=hou.scriptLanguage.Python,
                                             script_callback="import garment_material; garment_material.material_to_parms(kwargs['node'])",
                                             script_callback_language=hou.scriptLanguage.Python,
                                             help="The fabric whose material the values below show and set."))
    import garment_material as gm
    types = tuple(gm.MATERIAL_TYPES)
    f.addParmTemplate(hou.StringParmTemplate("mattype", "Type", 1, default_value=("fabric_matte",), menu_items=types,
                                             menu_labels=tuple(x.replace("_", " ").title() for x in types),
                                             help="The kind of material: its roughness and metalness defaults. Toon: MD's Express Cartoon (MToon values below).", **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matcolor", "Base Color", 3, default_value=(1.0, 1.0, 1.0), look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA, **cb))
    img = dict(string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Image)
    for name, label, text in (("mattexture", "Texture", "Base colour map (multiplied with Base Color)."),
                              ("matnormal", "Normal Map", "Tangent-space normal map (OpenGL)."),
                              ("matroughnessmap", "Roughness Map", ""), ("matmetallicmap", "Metalness Map", ""),
                              ("matopacitymap", "Opacity Map", ""), ("matdisp", "Displacement Map", "Grey 0.5: no displacement."),
                              ("matao", "Ambient Occlusion Map", "")):
        f.addParmTemplate(hou.StringParmTemplate(name, label, 1, help=text, **dict(img, **cb)))
    f.addParmTemplate(hou.FloatParmTemplate("mattexsize", "Texture Width / Height", 2, default_value=(0.1, 0.1), min=0.001, max=10.0,
                                            help="Metres of one repeat of the maps on the cloth.", **cb))
    f.addParmTemplate(hou.FloatParmTemplate("mattexangle", "Texture Angle", 1, default_value=(0.0,), min=-360.0, max=360.0, **cb))
    f.addParmTemplate(hou.ToggleParmTemplate("mattexlock", "Keep Ratio", default_value=True,
                                             help="Width or height changed alone (garment_material.set_texture_size) changes the other with it.", **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matnormalstrength", "Normal Intensity", 1, default_value=(1.0,), min=-10.0, max=10.0, min_is_strict=True, max_is_strict=True, **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matroughness", "Roughness", 1, default_value=(0.85,), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True, **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matmetallic", "Metalness", 1, default_value=(0.0,), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True, **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matopacity", "Opacity", 1, default_value=(1.0,), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True,
                                            help="0: the fabric's panels are hidden and cannot be picked (MD: Opacity 0).", **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matdispscale", "Displacement Scale", 1, default_value=(0.001,), min=0.0, max=0.05, help="Metres of a white displacement texel.", **cb))
    f.addParmTemplate(hou.FloatParmTemplate("matrthick", "Rendering Thickness", 1, default_value=(0.0005,), min=0.0, max=0.05,
                                            help="The thickness Garment Finish gives the fabric's panels (MD: 0.5 mm).", **cb))
    for name, label, fn, text in (("matimportpbr", "Import All PBR Maps Once", "import_pbr_from_parms", "The maps beside Texture named <name>_normal, _roughness, _metallic, _ao, _height / _disp, _opacity / _alpha (MD 2025.0)."),
                                  ("matgenpbr", "Generate PBR Maps", "generate_from_parms", "The PBR Maps chosen below made from Texture and set on the fabric (MD 2024.1 PBR Map Generator)."),
                                  ("matdeltex", "Delete Texture", "delete_texture_from_parms", "The fabric's Texture goes; its colour stays.")):
        f.addParmTemplate(hou.ButtonParmTemplate(name, label, script_callback="import garment_material; garment_material.%s(kwargs['node'])" % fn,
                                                 script_callback_language=hou.scriptLanguage.Python, help=text, join_with_next=name != "matdeltex"))
    pb = hou.FolderParmTemplate("pbrfolder", "PBR Map Generator", folder_type=hou.folderType.Collapsible)
    for k, (name, label) in enumerate((("pbrnormal", "Normal"), ("pbrroughness", "Roughness"), ("pbrdisplacement", "Displacement"), ("pbrmetallic", "Metalness"), ("pbropacity", "Opacity"))):
        pb.addParmTemplate(hou.ToggleParmTemplate(name, label, default_value=k < 3, join_with_next=k < 4))
    pb.addParmTemplate(hou.FloatParmTemplate("pbrstrength", "Normal Strength", 1, default_value=(2.0,), min=0.0, max=10.0))
    pb.addParmTemplate(hou.FloatParmTemplate("pbrrough", "Roughness Range", 2, default_value=(0.55, 0.95), min=0.0, max=1.0, help="Roughness on the brightest and on the darkest texels."))
    pb.addParmTemplate(hou.FloatParmTemplate("pbrmetal", "Metalness Amount", 1, default_value=(1.0,), min=0.0, max=1.0, help="Metalness of the brightest texels (above the mean brightness)."))
    pb.addParmTemplate(hou.StringParmTemplate("pbropkey", "See-Through", 1, default_value=("auto",), menu_items=("auto", "dark", "light"),
                                              menu_labels=("Background (Auto)", "Dark", "Light"), join_with_next=True, help="Without an alpha channel: which texels are see-through in the Opacity map."))
    pb.addParmTemplate(hou.FloatParmTemplate("pbropthreshold", "Threshold", 1, default_value=(0.5,), min=0.0, max=1.0))
    f.addParmTemplate(pb)
    mt = hou.FolderParmTemplate("mtoonfolder", "Toon (MToon)", folder_type=hou.folderType.Collapsible)
    col = dict(look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA)
    mt.addParmTemplate(hou.FloatParmTemplate("mtshade", "Shade Color", 3, default_value=tuple(gm.MTOON["shadecolor"]), **dict(col, **cb)))
    mt.addParmTemplate(hou.FloatParmTemplate("mttoony", "Toony", 1, default_value=(gm.MTOON["toony"],), min=0.0, max=1.0, **cb))
    mt.addParmTemplate(hou.FloatParmTemplate("mtshift", "Shading Shift", 1, default_value=(0.0,), min=-1.0, max=1.0, **cb))
    mt.addParmTemplate(hou.FloatParmTemplate("mtemission", "Emission", 3, default_value=(0.0, 0.0, 0.0), **dict(col, **cb)))
    mt.addParmTemplate(hou.StringParmTemplate("mtmatcap", "MatCap Texture", 1, **dict(img, **cb)))
    mt.addParmTemplate(hou.FloatParmTemplate("mtrimcolor", "Rim Color", 3, default_value=(0.0, 0.0, 0.0), **dict(col, **cb)))
    mt.addParmTemplate(hou.FloatParmTemplate("mtrimpower", "Rim Fresnel Power", 1, default_value=(5.0,), min=0.0, max=100.0, **cb))
    mt.addParmTemplate(hou.FloatParmTemplate("mtrimlift", "Rim Lift", 1, default_value=(0.0,), min=0.0, max=1.0, **cb))
    mt.addParmTemplate(hou.StringParmTemplate("mtoutlinemode", "Outline", 1, default_value=("none",), menu_items=gm.OUTLINE_MODES,
                                              menu_labels=("None", "World", "Screen"), **cb))
    mt.addParmTemplate(hou.FloatParmTemplate("mtoutlinewidth", "Outline Width", 1, default_value=(0.0,), min=0.0, max=0.05, **cb))
    mt.addParmTemplate(hou.FloatParmTemplate("mtoutlinecolor", "Outline Color", 3, default_value=(0.0, 0.0, 0.0), **dict(col, **cb)))
    f.addParmTemplate(mt)
    return f


def _build_finish(geo):
    """Garment Finish (garment_finish): output mesh, Rendering Thickness, UV layout, materials, Bake Textures, UV
    Snapshot, skin weights and export of a Garment Sim's garment (input 0) and its trims (input 1) on a Garment
    Avatar's rig skin (input 2) and skeleton (input 3).  Outputs: 0 the garment (rigged: boneCapture), 1 the trims
    (rigged too), 2 the skeleton at the current frame, 3 the garment and trims posed by it (Bone Deform)."""
    import garment_rig as grig
    sub = geo.createNode("subnet", "garment_finish")
    ins = sub.indirectInputs()
    fin = sub.createNode("python", "finish"); fin.setInput(0, ins[0])
    fin.parm("python").set("import garment_finish\ngarment_finish.cook(hou.pwd())\n")
    tro = sub.createNode("python", "trim_out"); tro.setInput(0, ins[1])
    tro.parm("python").set("import garment_finish\ngarment_finish.cook_trim(hou.pwd())\n")
    # the rig (garment_rig): the avatar's skin and skeleton at the Bind Frame, each garment point the weights of the
    # nearest place on the skin, smoothed and limited; the trims the weights of the nearest garment point
    avin = sub.createNode("null", "avatar_in"); avin.setInput(0, ins[2])
    skin_ = sub.createNode("null", "skeleton_in"); skin_.setInput(0, ins[3])
    bskin = sub.createNode("timeshift", "bind_skin"); bskin.setInput(0, avin)
    bskel = sub.createNode("timeshift", "bind_skel"); bskel.setInput(0, skin_)
    for t in (bskin, bskel):
        t.parm("frame").deleteAllKeyframes(); t.parm("frame").setExpression('ch("../bindframe")')
    unp = sub.createNode("captureattribunpack", "skin_unpack"); unp.setInput(0, bskin)
    tris = sub.createNode("divide", "skin_tris"); tris.setInput(0, unp)
    near = _wrangle(sub, "rig_near", fin, "point", grig.VEX_RIG_NEAR, inputs=(tris,))
    rig = sub.createNode("python", "rig"); rig.setInput(0, near); rig.setInput(1, unp); rig.setInput(2, bskel)
    rig.parm("python").set("import garment_rig\ngarment_rig.cook(hou.pwd())\n")
    pack = sub.createNode("captureattribpack", "rig_pack"); pack.setInput(0, rig)
    on = "n = hou.pwd().parent()\nins = n.inputs()\nreturn int(bool(n.evalParm('rigon')) and len(ins) > 3 and ins[2] is not None and ins[3] is not None)"
    gsw = sub.createNode("switch", "rig_on"); gsw.setInput(0, fin); gsw.setInput(1, pack)
    gsw.parm("input").setExpression(on, hou.exprLanguage.Python)
    prev = sub.createNode("python", "merge_preview"); prev.setInput(0, gsw)
    prev.parm("python").set("import garment_export\ngarment_export.cook_merge_preview(hou.pwd())\n")
    pieces = sub.createNode("connectivity", "trim_pieces"); pieces.setInput(0, tro); pieces.parm("attribname").set("rig_piece")
    tnear = _wrangle(sub, "rig_trim_near", pieces, "point", grig.VEX_TRIM_NEAR, inputs=(rig,))
    trig = sub.createNode("python", "rig_trim"); trig.setInput(0, tnear); trig.setInput(1, rig)
    trig.parm("python").set("import garment_rig\ngarment_rig.cook_trim(hou.pwd())\n")
    tpack = sub.createNode("captureattribpack", "rig_trim_pack"); tpack.setInput(0, trig)
    tsw = sub.createNode("switch", "trim_rig_on"); tsw.setInput(0, tro); tsw.setInput(1, tpack)
    tsw.parm("input").setExpression(on + " * int(hou.pwd().inputs()[0].geometry().intrinsicValue('pointcount') > 0)", hou.exprLanguage.Python)
    both = sub.createNode("merge", "garment_and_trims"); both.setInput(0, gsw); both.setInput(1, tsw)
    deform = sub.createNode("bonedeform", "pose_deform"); deform.setInput(0, both); deform.setInput(1, bskel); deform.setInput(2, skin_)
    posed = sub.createNode("switch", "posed"); posed.setInput(0, both); posed.setInput(1, deform)
    posed.parm("input").setExpression(on, hou.exprLanguage.Python)
    py = "import garment_finish; garment_finish.%s"
    btn = lambda name, label, call, text, join=False: hou.ButtonParmTemplate(name, label, script_callback=py % call, script_callback_language=hou.scriptLanguage.Python,
                                                                             help=text, join_with_next=join)
    ptg = hou.ParmTemplateGroup()
    m = hou.FolderParmTemplate("meshfolder", "Mesh", folder_type=hou.folderType.Tabs)
    m.addParmTemplate(hou.StringParmTemplate("meshmode", "Mesh Type", 1, default_value=("quadopt",), menu_items=("triangle", "quadgrid", "quadopt"),
                                             menu_labels=("Triangle", "Quad Grid", "Quad Optimized"),
                                             help="Triangle: the simulation mesh. Quad Grid: quads on a grid along the 2D pattern's axes (cut at the outline). Quad Optimized: quads following the outline, about Target Polygons of them (MD: Remeshing to Retopology). Seams stay matched and welded."))
    m.addParmTemplate(hou.FloatParmTemplate("quadsize", "Grid Size", 1, default_value=(0.02,), min=0.002, max=0.2, disable_when='{ meshmode != "quadgrid" }',
                                            help="Metres between the grid lines of Quad Grid."))
    m.addParmTemplate(hou.StringParmTemplate("quadgrid", "Grid Along", 1, default_value=("pattern",), menu_items=("pattern", "grain"), menu_labels=("Pattern Axes", "Grainline"),
                                             disable_when='{ meshmode != "quadgrid" }'))
    m.addParmTemplate(hou.IntParmTemplate("targetpolys", "Target Polygons", 1, default_value=(3000,), min=50, max=200000, disable_when='{ meshmode != "quadopt" }',
                                          help="About how many quads Quad Optimized makes for the whole garment."))
    m.addParmTemplate(hou.StringParmTemplate("lockpanels", "Lock Remesh Patterns", 1, help="Panels (names, spaces between) that keep their kept topology when Remesh runs again (MD: Lock Remesh Patterns)."))
    m.addParmTemplate(btn("remesh", "Remesh", "remesh(kwargs['node'])", "Keeps the topology made with these settings on the node (MD: Remeshing to Retopology); it follows the drape from then on.", True))
    m.addParmTemplate(btn("undoremesh", "Undo Remeshing", "undo_remesh(kwargs['node'])", "The topology kept before the last Remesh (MD: Undo Remeshing)."))
    m.addParmTemplate(hou.StringParmTemplate("remeshtopo", "Kept Topology", 1, is_hidden=True))
    m.addParmTemplate(hou.StringParmTemplate("remeshundo", "Remesh Undo", 1, is_hidden=True))
    ptg.append(m)
    th = hou.FolderParmTemplate("thickfolder", "Thickness", folder_type=hou.folderType.Tabs)
    th.addParmTemplate(hou.ToggleParmTemplate("addthick", "Add Pattern Thickness", default_value=True,
                                              help="Front, back and side faces: a closed shell of each panel's Rendering Thickness (MD: Add Pattern Thickness - Rendering)."))
    th.addParmTemplate(hou.FloatParmTemplate("thickness", "Thickness", 1, default_value=(0.0,), min=0.0, max=0.05,
                                             help="Metres for every panel; 0: each panel's Rendering Thickness, else its fabric's (0.5 mm by default)."))
    th.addParmTemplate(hou.StringParmTemplate("thickdir", "Direction", 1, default_value=("both",), menu_items=("both", "front", "back"), menu_labels=("Both Sides", "Front", "Back")))
    th.addParmTemplate(hou.ToggleParmTemplate("curved", "Curved Side Geometry", default_value=True))
    th.addParmTemplate(hou.FloatParmTemplate("curvature", "Curvature", 1, default_value=(0.5,), min=0.0, max=0.5, min_is_strict=True, max_is_strict=True,
                                             disable_when="{ curved == 0 }", help="How far the side bulges, as a part of the thickness (at most 50 %)."))
    th.addParmTemplate(hou.IntParmTemplate("sidesubdiv", "Side Subdivision", 1, default_value=(3,), min=1, max=16, disable_when="{ curved == 0 }"))
    ptg.append(th)
    uv = hou.FolderParmTemplate("uvfolder", "UV", folder_type=hou.folderType.Tabs)
    uv.addParmTemplate(hou.StringParmTemplate("uvmode", "Layout", 1, default_value=("pack",), menu_items=("pack", "pattern", "stored"),
                                              menu_labels=("Packed", "As Pattern", "Edited (kept)"),
                                              help="Packed: UV Packing of the islands. As Pattern: where the panels lie in 2D. Edited: the layout the buttons below made (kept on the node)."))
    uv.addParmTemplate(hou.FloatParmTemplate("uvpadding", "Padding", 1, default_value=(0.008,), min=0.0, max=64.0, join_with_next=True))
    uv.addParmTemplate(hou.StringParmTemplate("uvpadunit", "Unit", 1, default_value=("uv",), menu_items=("uv", "px"), menu_labels=("UV", "Pixels")))
    uv.addParmTemplate(hou.IntParmTemplate("uvpadres", "Pixels at", 1, default_value=(2048,), min=64, max=16384, disable_when='{ uvpadunit != "px" }'))
    uv.addParmTemplate(hou.ToggleParmTemplate("uvrotate", "Allow Rotation", default_value=True))
    uv.addParmTemplate(hou.ToggleParmTemplate("lockratio", "Lock Ratio", default_value=True, help="One scale for all islands (one texel size); off: each grows into the free room."))
    uv.addParmTemplate(hou.IntParmTemplate("uvtiles", "UDIM Tiles", 1, default_value=(1,), min=1, max=10, help="Front islands spread over this many tiles from 1001."))
    uv.addParmTemplate(hou.IntParmTemplate("fidelity", "Fidelity", 1, default_value=(256,), min=64, max=2048, help="Pixels a tile the packing tests the islands at."))
    uv.addParmTemplate(hou.StringParmTemplate("backuv", "Back UV", 1, default_value=("separate",), menu_items=("separate", "shared"),
                                              menu_labels=("Own Tiles", "Same as Front"), help="Own Tiles: the back faces in the tiles after the front's (MD 2025.0: back UV)."))
    uv.addParmTemplate(hou.ToggleParmTemplate("sideuv", "Side UV", default_value=True, help="The side faces in strips in a tile of their own."))
    uv.addParmTemplate(hou.StringParmTemplate("uvsel", "Selected Islands", 1, help="Panel names (spaces between) the edits act on; empty: all."))
    uv.addParmTemplate(btn("uvsame", "Select Same Fabric", "select_same(kwargs['node'])", "The panels of the first selected panel's fabric (MD: Select All with Same Property).", True))
    uv.addParmTemplate(btn("uvsewn", "Select Sewn Patterns", "select_sewn(kwargs['node'])", "The first selected panel and every panel sewn to it."))
    uv.addParmTemplate(btn("uvpack", "Pack", "uv_edit(kwargs['node'], 'pack')", "UV Packing of the selected islands around the others.", True))
    uv.addParmTemplate(btn("uvpattern", "Arrange as Pattern", "uv_edit(kwargs['node'], 'pattern')", "The islands as the panels lie in 2D.", True))
    uv.addParmTemplate(btn("uvfit", "Fit 0 - 1", "uv_edit(kwargs['node'], 'fit')", "The selected islands scaled together into their tile."))
    uv.addParmTemplate(hou.StringParmTemplate("uvalign", "Align", 1, default_value=("left",), menu_items=("left", "right", "top", "bottom", "hcenter", "vcenter"),
                                              menu_labels=("Left", "Right", "Top", "Bottom", "Horizontal Center", "Vertical Center"), join_with_next=True))
    uv.addParmTemplate(btn("uvdoalign", "Align", "uv_edit(kwargs['node'], 'align')", "Aligns the selected islands."))
    uv.addParmTemplate(btn("uvfliph", "Flip Horizontal", "uv_edit(kwargs['node'], 'fliph')", "", True))
    uv.addParmTemplate(btn("uvflipv", "Flip Vertical", "uv_edit(kwargs['node'], 'flipv')", ""))
    uv.addParmTemplate(hou.FloatParmTemplate("uvangle", "Angle", 1, default_value=(90.0,), min=-180.0, max=180.0, join_with_next=True))
    uv.addParmTemplate(btn("uvrot", "Rotate", "uv_edit(kwargs['node'], 'rotate')", ""))
    uv.addParmTemplate(hou.IntParmTemplate("uvtile", "UDIM", 1, default_value=(1001,), min=1001, max=1100, join_with_next=True))
    uv.addParmTemplate(btn("uvsettile", "Move to Tile", "uv_edit(kwargs['node'], 'tile')", ""))
    uv.addParmTemplate(hou.StringParmTemplate("uvlayout", "Kept Layout", 1, is_hidden=True))
    ptg.append(uv)
    import garment_bake as gb
    bk = hou.FolderParmTemplate("bakefolder", "Bake", folder_type=hou.folderType.Tabs)
    bk.addParmTemplate(hou.StringParmTemplate("bakedir", "Folder", 1, default_value=("$HIP/bake",), string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Directory))
    bk.addParmTemplate(hou.StringParmTemplate("bakename", "Name", 1, default_value=("garment",)))
    bk.addParmTemplate(hou.IntParmTemplate("bakeres", "Resolution", 1, default_value=(2048,), min=64, max=8192))
    bk.addParmTemplate(hou.StringParmTemplate("bakefmt", "Format", 1, default_value=("png",), menu_items=("png", "jpg"), menu_labels=("PNG", "JPEG")))
    for k, mp in enumerate(gb.MAPS):
        bk.addParmTemplate(hou.ToggleParmTemplate("bake" + mp.lower(), mp, default_value=True, join_with_next=k < len(gb.MAPS) - 1))
    bk.addParmTemplate(hou.StringParmTemplate("baketiles", "Tiles", 1, default_value=("01",), menu_items=gb.TILE_MODES, menu_labels=("0 - 1", "Selected UDIM", "All UDIM")))
    bk.addParmTemplate(hou.StringParmTemplate("bakeselected", "Selected UDIM", 1, default_value=("1001",), disable_when='{ baketiles != "selected" }'))
    bk.addParmTemplate(hou.IntParmTemplate("bakedilation", "Edge Dilation", 1, default_value=(16,), min=1, max=256, min_is_strict=True, max_is_strict=True,
                                           disable_when="{ bakeinfinite == 1 }", join_with_next=True))
    bk.addParmTemplate(hou.ToggleParmTemplate("bakeinfinite", "Infinite", default_value=False))
    bk.addParmTemplate(hou.StringParmTemplate("bakeblend", "Normal Map Blending", 1, default_value=("RNM",), menu_items=gb.BLENDS))
    for name, label, on in (("bakedrape", "Drape Normals", True), ("bakefabricnormal", "Fabric Normal Maps", True), ("bakeseam", "Seam Normals", True), ("bakestitch", "Topstitch Normals", True)):
        bk.addParmTemplate(hou.ToggleParmTemplate(name, label, default_value=on, join_with_next=name != "bakestitch"))
    bk.addParmTemplate(hou.FloatParmTemplate("seamdepth", "Seam Depth", 1, default_value=(gb.SEAM["depth"],), min=0.0, max=0.005, join_with_next=True))
    bk.addParmTemplate(hou.FloatParmTemplate("seamwidth", "Seam Width", 1, default_value=(gb.SEAM["width"],), min=0.0002, max=0.02))
    bk.addParmTemplate(hou.ToggleParmTemplate("bakeassign", "Assign Baked Maps to Materials", default_value=False))
    bk.addParmTemplate(btn("bake", "Bake Textures", "bake(kwargs['node'])", "Writes the maps (<Name>_<Map>.<UDIM>.png) and <Name>_bake.json into Folder."))
    ptg.append(bk)
    sn = hou.FolderParmTemplate("snapfolder", "UV Snapshot", folder_type=hou.folderType.Tabs)
    sn.addParmTemplate(hou.StringParmTemplate("snappath", "File", 1, default_value=("$HIP/uv_snapshot.png",), string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Image))
    sn.addParmTemplate(hou.IntParmTemplate("snapres", "Resolution", 1, default_value=(2048,), min=64, max=8192))
    sn.addParmTemplate(hou.FloatParmTemplate("snapcolor", "Line Color", 3, default_value=(0.0, 0.0, 0.0), look=hou.parmLook.ColorSquare, naming_scheme=hou.parmNamingScheme.RGBA))
    sn.addParmTemplate(hou.FloatParmTemplate("snapwidth", "Line Width", 1, default_value=(1.0,), min=0.5, max=8.0))
    sn.addParmTemplate(hou.StringParmTemplate("snapbg", "Background", 1, default_value=("transparent",), menu_items=("transparent", "solid"), menu_labels=("Transparent", "Solid")))
    sn.addParmTemplate(hou.FloatParmTemplate("snapbgcolor", "Background Color", 3, default_value=(1.0, 1.0, 1.0), look=hou.parmLook.ColorSquare,
                                             naming_scheme=hou.parmNamingScheme.RGBA, disable_when='{ snapbg != "solid" }'))
    sn.addParmTemplate(hou.ToggleParmTemplate("snapaa", "Anti-Aliasing", default_value=True))
    sn.addParmTemplate(hou.IntParmTemplate("snaptiles", "Tiles (U0 V0 U1 V1)", 4, default_value=(0, 0, 0, 0), min=0, max=9))
    sn.addParmTemplate(btn("snapshot", "Save UV Snapshot", "snapshot(kwargs['node'])", "The uv wireframe as an image (PNG or JPEG by the extension)."))
    ptg.append(sn)
    rg = hou.FolderParmTemplate("rigfolder", "Rig", folder_type=hou.folderType.Tabs)
    rg.addParmTemplate(hou.ToggleParmTemplate("rigon", "Skin Weights", default_value=True,
                                              help="With Garment Avatar's rig skin (its output 5) in input 3 and skeleton (output 6) in input 4: the avatar's skin weights on the garment and the trims (boneCapture), for VRChat / Unity."))
    rg.addParmTemplate(hou.FloatParmTemplate("bindframe", "Bind Frame", 1, default_value=(1.0,), min=-100.0, max=1000.0,
                                             help="The frame of the avatar's pose the garment was draped in: its skin and skeleton there are the bind pose."))
    rg.addParmTemplate(hou.IntParmTemplate("rigsmooth", "Smooth Iterations", 1, default_value=(grig.DEFAULTS["iters"],), min=0, max=100,
                                           help="Laplacian smoothing passes of the weights over the garment, so a point between two body parts does not jump."))
    rg.addParmTemplate(hou.FloatParmTemplate("rigstrength", "Smooth Strength", 1, default_value=(grig.DEFAULTS["strength"],), min=0.0, max=1.0,
                                             min_is_strict=True, max_is_strict=True))
    rg.addParmTemplate(hou.IntParmTemplate("rigseamsmooth", "Seam Smooth Iterations", 1, default_value=(grig.DEFAULTS["seam_iters"],), min=0, max=100,
                                           help="More passes on the points along the seams and the borders and Seam Band rings around them."))
    rg.addParmTemplate(hou.IntParmTemplate("rigband", "Seam Band", 1, default_value=(grig.DEFAULTS["rings"],), min=0, max=10))
    rg.addParmTemplate(hou.IntParmTemplate("riginf", "Max Influences", 1, default_value=(grig.DEFAULTS["max_inf"],), min=1, max=8,
                                           help="Bones a point at most (Unity / VRChat: 4); the weights sum to 1."))
    rg.addParmTemplate(hou.FloatParmTemplate("rigrigid", "Rigid Trim Size", 1, default_value=(grig.DEFAULTS["rigid"],), min=0.0, max=0.5,
                                             help="A trim piece (connected part) no larger than this (m) gets one set of weights: buttons move without bending."))
    ptg.append(rg)
    import garment_export as gx
    ex = hou.FolderParmTemplate("exportfolder", "Export", folder_type=hou.folderType.Tabs)
    ex.addParmTemplate(hou.StringParmTemplate("exportpath", "File", 1, default_value=("$HIP/export/garment.gltf",), string_type=hou.stringParmType.FileReference,
                                              help="The extension follows Format."))
    ex.addParmTemplate(hou.StringParmTemplate("exportfmt", "Format", 1, default_value=("gltf",), menu_items=gx.FORMATS,
                                              menu_labels=("OBJ", "OBJ Sequence", "FBX", "glTF", "GLB", "VRM", "USD", "USDA", "USDC", "USDZ", "Alembic", "PC2", "MDD", "Maya Cache (MC)")))
    ex.addParmTemplate(hou.StringParmTemplate("exportsel", "Selected Patterns", 1, help="Panel names (spaces between) to export; empty: all."))
    ex.addParmTemplate(hou.StringParmTemplate("exportobjects", "Objects", 1, default_value=("single",), menu_items=("single", "multiple"),
                                              menu_labels=("Single Object", "Multiple Objects (one per pattern)")))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportweld", "Weld", default_value=True, join_with_next=True, help="Off: every pattern its own points (split at the seams)."))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportthick", "Thick", default_value=True, help="Off: the front faces only (thin)."))
    ex.addParmTemplate(hou.StringParmTemplate("exportuv", "UV", 1, default_value=("unified",), menu_items=("unified", "pattern"),
                                              menu_labels=("Unified (packed layout)", "Pattern (2D, metres)")))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportmerge", "Merge Vertex by Proximity", default_value=False, join_with_next=True))
    ex.addParmTemplate(hou.ToggleParmTemplate("mergepreview", "Preview", default_value=False,
                                              help="Colours the garment's points (output 1): red the points that merge, blue the rest (merge_preview)."))
    ex.addParmTemplate(hou.FloatParmTemplate("mergedist", "Proximity Distance", 1, default_value=(0.001,), min=0.0, max=0.02, disable_when="{ exportmerge == 0 }"))
    ex.addParmTemplate(hou.ToggleParmTemplate("exporttrim", "With Trims", default_value=True, join_with_next=True))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportavatar", "With Avatar", default_value=False, join_with_next=True))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportskin", "Skin and Skeleton", default_value=True, join_with_next=True))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportlines", "Internal Lines", default_value=True, join_with_next=True))
    ex.addParmTemplate(hou.ToggleParmTemplate("exportcameras", "Cameras", default_value=True))
    ex.addParmTemplate(hou.StringParmTemplate("exportunit", "Unit", 1, default_value=("m",), menu_items=("m", "cm", "mm"), join_with_next=True))
    ex.addParmTemplate(hou.StringParmTemplate("exportaxis", "Up Axis", 1, default_value=("y",), menu_items=("y", "z"), menu_labels=("Y Up", "Z Up")))
    ex.addParmTemplate(hou.StringParmTemplate("exportrange", "Frames", 1, default_value=("current",), menu_items=("current", "range"),
                                              menu_labels=("Current Frame", "Frame Range"), join_with_next=True))
    ex.addParmTemplate(hou.IntParmTemplate("exportframes", "Start / End / Step", 3, default_value=(1, 24, 1), disable_when='{ exportrange != "range" }'))
    ex.addParmTemplate(hou.StringParmTemplate("exportcolors", "Vertex Colors", 1, default_value=("none",), menu_items=("none", "strain", "stress"),
                                              menu_labels=("None", "Strain Map", "Stress Map"), help="Cd of the points from Garment Sim's fit map (Alembic, OBJ, glTF, USD)."))
    ex.addParmTemplate(hou.StringParmTemplate("vrmversion", "VRM Version", 1, default_value=("1",), menu_items=("1", "0"), menu_labels=("VRM 1.0", "VRM 0.x")))
    ex.addParmTemplate(btn("makemats", "Make Houdini Materials", "make_materials(kwargs['node'])", "A Principled Shader for every material slot under /mat/velvet.", True))
    ex.addParmTemplate(btn("export", "Export", "export(kwargs['node'])", "The garment (and trims, avatar, skeleton, cameras) in Format (garment_export)."))
    ptg.append(ex)
    _finish(sub, [prev, tsw, skin_, posed], "garment_finish", "Garment Finish", ptg, messages="finish", inputs=4)


def _drape_button():
    """Every node that changes the pattern has this: it starts the solver of the garment made from it."""
    return hou.ButtonParmTemplate(
        "drape", "Drape Again", script_callback="import garment_tools; garment_tools.drape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the cloth solver of the Garment Sim node made from this pattern, if it is not running. A running solver follows the pattern and the seams by itself.")


def _py_menu(fn):
    return "import garment_arrange\nreturn garment_arrange.%s(kwargs['node'])" % fn


def _anim_cb(fn, mod="garment_anim"):
    return dict(script_callback="import %s; %s.%s(kwargs['node'])" % (mod, mod, fn), script_callback_language=hou.scriptLanguage.Python)


def _avatar_anim_folder():
    """Garment Avatar > Pose and Animation (garment_anim): IK Mapping, Adjust Pose (FK / IK), Pose / Motion files,
    Blend Shapes, OBJ Morph, Avatar Cache, Accessories, Time Warp / Deactivate Timeline."""
    f = hou.FolderParmTemplate("animfolder", "Pose and Animation", folder_type=hou.folderType.Simple)
    fl = dict(string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Any)
    ik = hou.FolderParmTemplate("ikmapfolder", "IK Mapping", folder_type=hou.folderType.Collapsible)
    import garment_anim as ga
    ik.addParmTemplate(hou.StringParmTemplate("ikconv", "Naming", 1, default_value=("auto",), menu_items=("auto",) + ga.CONVENTION_NAMES,
                                              menu_labels=("Automatic", "VRChat / Unity Humanoid", "Mixamo", "Daz", "MetaHuman / UE"), join_with_next=True,
                                              help="The joint names of the rig (MD: Avatar IK Joint Mapping, Auto Mapping); Automatic: the naming that maps the most bones."))
    ik.addParmTemplate(hou.ToggleParmTemplate("iksym", "Symmetric", default_value=True, help="The bones of a side left unmapped are mapped from the other side's joints by their mirrored names."))
    ik.addParmTemplate(hou.ButtonParmTemplate("ikautomap", "Auto Mapping", help="The humanoid bones (hips ... toes) mapped to the avatar's joints.", **_anim_cb("ui_auto_map")))
    ik.addParmTemplate(hou.StringParmTemplate("ikfile", "Joint Map File", 1, help="A .iks file (JSON) of the mapping.", **fl))
    ik.addParmTemplate(hou.ButtonParmTemplate("iksave", "Save Joint Map", join_with_next=True, **_anim_cb("ui_save_iks")))
    ik.addParmTemplate(hou.ButtonParmTemplate("ikopen", "Open Joint Map", **_anim_cb("ui_open_iks")))
    f.addParmTemplate(ik)
    po = hou.FolderParmTemplate("posefolder", "Adjust Pose", folder_type=hou.folderType.Collapsible)
    jmenu = dict(menu_type=hou.menuType.StringReplace, item_generator_script="import garment_joints, garment_anim\nn = kwargs['node']\n"
                 "return [x for j in list(garment_anim.BONES) + garment_joints.find_joints(n, '*') for x in (j, j)]",
                 item_generator_script_language=hou.scriptLanguage.Python)
    po.addParmTemplate(hou.StringParmTemplate("fkjoint", "Joint", 1, help="A joint, or a humanoid bone of the IK Mapping (leftUpperArm).", **jmenu))
    po.addParmTemplate(hou.StringParmTemplate("fkaxis", "World Axis", 1, default_value=("z",), menu_items=("x", "y", "z"), menu_labels=("X", "Y", "Z"), join_with_next=True))
    po.addParmTemplate(hou.FloatParmTemplate("fkangle", "Angle", 1, default_value=(10.0,), min=-180.0, max=180.0, join_with_next=True))
    po.addParmTemplate(hou.ToggleParmTemplate("fksym", "Symmetric", default_value=True, help="The joint of the other side turns (or reaches) the mirror way."))
    po.addParmTemplate(hou.ButtonParmTemplate("fkrotate", "Rotate Joint (FK)", help="Turns the joint about the world axis, its children with it (MD: Adjust Avatar Pose, FK).", **_anim_cb("ui_fk")))
    po.addParmTemplate(hou.StringParmTemplate("ikend", "IK End Joint", 1, help="The hand or foot (joint or bone) moved to IK Target by turning the two joints above it.", **jmenu))
    po.addParmTemplate(hou.FloatParmTemplate("iktarget", "IK Target", 3, default_value=(0.0, 1.0, 0.0)))
    po.addParmTemplate(hou.ButtonParmTemplate("ikmove", "Move Joint (IK)", join_with_next=True, help="Two-bone IK, the elbow / knee keeps its side (MD: Adjust Avatar Pose, IK).", **_anim_cb("ui_ik")))
    po.addParmTemplate(hou.ButtonParmTemplate("keypose", "Key Pose", help="Keys of every Joint Offset at this frame.", **_anim_cb("ui_key_pose")))
    po.addParmTemplate(hou.StringParmTemplate("posefile", "Pose File", 1, help="A .pose file (JSON) of the Joint Offsets.", **fl))
    po.addParmTemplate(hou.IntParmTemplate("posetransition", "Transition Frames", 1, default_value=(0,), min=0, max=120,
                                           help="0: Open Pose sets the pose at once; else keys from this frame to the pose over these frames (the garment follows when recorded)."))
    po.addParmTemplate(hou.ButtonParmTemplate("savepose", "Save Pose", join_with_next=True, **_anim_cb("ui_save_pose")))
    po.addParmTemplate(hou.ButtonParmTemplate("openpose", "Open Pose", **_anim_cb("ui_open_pose")))
    po.addParmTemplate(hou.StringParmTemplate("motionfile", "Motion File", 1, help="A .motion file (JSON): the Joint Offsets of every frame.", **fl))
    po.addParmTemplate(hou.ToggleParmTemplate("motionrotonly", "Rotation Only", default_value=False, join_with_next=True))
    po.addParmTemplate(hou.ToggleParmTemplate("motionmovestart", "Move to Start Position", default_value=False, join_with_next=True))
    po.addParmTemplate(hou.IntParmTemplate("motiontransition", "Transition", 1, default_value=(0,), min=0, max=120, help="Frames from the T-pose into the motion's first frame."))
    po.addParmTemplate(hou.ButtonParmTemplate("savemotion", "Save Motion", join_with_next=True, **_anim_cb("ui_save_motion")))
    po.addParmTemplate(hou.ButtonParmTemplate("openmotion", "Open Motion", join_with_next=True, **_anim_cb("ui_open_motion")))
    po.addParmTemplate(hou.ButtonParmTemplate("playmotion", "Play Motion", **_anim_cb("ui_play_motion")))
    f.addParmTemplate(po)
    bs = hou.FolderParmTemplate("bsfolder", "Blend Shapes and Morph", folder_type=hou.folderType.Collapsible)
    rows = hou.FolderParmTemplate("blendshapes", "Blend Shapes", folder_type=hou.folderType.MultiparmBlock)
    rows.addParmTemplate(hou.StringParmTemplate("bsname#", "Name", 1, join_with_next=True))
    rows.addParmTemplate(hou.FloatParmTemplate("bsweight#", "Weight", 1, default_value=(0.0,), min=0.0, max=100.0, help="0 - 100: how much of the shape (keyable; MD: Blend Shape Avatar)."))
    rows.addParmTemplate(hou.StringParmTemplate("bsfile#", "Delta File", 1, help="The .npy of the per point offsets (Create Blend Shape).", **fl))
    bs.addParmTemplate(rows)
    bs.addParmTemplate(hou.StringParmTemplate("bsnew", "New Shape Name", 1))
    bs.addParmTemplate(hou.StringParmTemplate("bsbase", "Base Mesh", 1, help="An OBJ of the skin parts as they are (same points as the avatar's skin).", **fl))
    bs.addParmTemplate(hou.StringParmTemplate("bstarget", "Target Mesh", 1, help="The same mesh changed (same topology).", **fl))
    bs.addParmTemplate(hou.ButtonParmTemplate("bscreate", "Create Blend Shape", join_with_next=True, help="Target minus Base as a new Blend Shapes row (MD: Create Blend Shape).", **_anim_cb("ui_create_blend_shape")))
    bs.addParmTemplate(hou.ButtonParmTemplate("bskey", "Key Weights", help="Keys of every weight at this frame.", **_anim_cb("ui_key_blend_shapes")))
    bs.addParmTemplate(hou.StringParmTemplate("morphfile", "OBJ Morph Target", 1, help="An OBJ of the skin in another pose (same points): the avatar goes there (MD: Change Pose by OBJ Morphing).", **fl))
    bs.addParmTemplate(hou.FloatParmTemplate("morphstart", "Morph Start", 1, default_value=(1.0,), join_with_next=True))
    bs.addParmTemplate(hou.FloatParmTemplate("morphframes", "Morph Frames", 1, default_value=(30.0,), min=0.0, max=240.0, help="0: at once from Morph Start."))
    f.addParmTemplate(bs)
    ca = hou.FolderParmTemplate("cachefolder", "Avatar Cache", folder_type=hou.folderType.Collapsible)
    ca.addParmTemplate(hou.StringParmTemplate("cachefile", "Cache File", 1, help="A PC2, MDD or Maya nCache (.mc) of the skin's points (MD: Animation Import).", **fl))
    ca.addParmTemplate(hou.FloatParmTemplate("cachestart", "Start Frame", 1, default_value=(1.0,), join_with_next=True))
    ca.addParmTemplate(hou.FloatParmTemplate("cachetransition", "Transition", 1, default_value=(0.0,), min=0.0, max=120.0, help="Frames before Start Frame from the pose into the cache's first frame."))
    ca.addParmTemplate(hou.FloatParmTemplate("cachescale", "Scale", 1, default_value=(1.0,), min=0.001, max=100.0, join_with_next=True, help="0.01 for a cache in centimetres."))
    ca.addParmTemplate(hou.StringParmTemplate("cacheaxis", "Up Axis", 1, default_value=("y",), menu_items=("y", "z"), menu_labels=("Y Up", "Z Up"), join_with_next=True))
    ca.addParmTemplate(hou.ToggleParmTemplate("cachemove", "Move to Start Position", default_value=False))
    f.addParmTemplate(ca)
    ac = hou.FolderParmTemplate("accfolder", "Accessories", folder_type=hou.folderType.Collapsible)
    rows = hou.FolderParmTemplate("accessories", "Accessories", folder_type=hou.folderType.MultiparmBlock)
    rows.addParmTemplate(hou.ToggleParmTemplate("accon#", "", default_value=True, join_with_next=True))
    rows.addParmTemplate(hou.StringParmTemplate("accname#", "Name", 1, join_with_next=True))
    rows.addParmTemplate(hou.StringParmTemplate("accfile#", "File", 1, **fl))
    ac.addParmTemplate(rows)
    ac.addParmTemplate(hou.StringParmTemplate("accnew", "Accessory Mesh", 1, help="An OBJ / bgeo placed on the avatar in its rest pose: it moves with the skin and the cloth collides with it.", **fl))
    ac.addParmTemplate(hou.ButtonParmTemplate("accregister", "Register Accessory", **_anim_cb("ui_register_accessory")))
    f.addParmTemplate(ac)
    f.addParmTemplate(_time_parms())
    return f


def _time_parms():
    t = hou.FolderParmTemplate("timefolder", "Time Warp and Timeline", folder_type=hou.folderType.Collapsible)
    cb = _anim_cb("ui_warp")
    t.addParmTemplate(hou.FloatParmTemplate("animwarp", "Time Warp", 1, default_value=(1.0,), min=0.05, max=10.0, join_with_next=True,
                                            help="The avatar and the recorded garment play this many times as fast (MD: Time Warp).", **cb))
    t.addParmTemplate(hou.FloatParmTemplate("animwarpstart", "From Frame", 1, default_value=(1.0,), **cb))
    t.addParmTemplate(hou.ToggleParmTemplate("animhold", "Deactivate Timeline", default_value=False, join_with_next=True,
                                             help="The avatar stays at Hold Frame and the garment shows as simulated, not its recording (MD: Deactivate Timeline).", **cb))
    t.addParmTemplate(hou.FloatParmTemplate("animholdframe", "Hold Frame", 1, default_value=(1.0,), **cb))
    return t


def _sim_anim_folder():
    """Garment Sim > Animation (garment_anim; MD: Animation mode, Record, Cache Keyframe & Layer Editing)."""
    f = hou.FolderParmTemplate("animsimfolder", "Animation", folder_type=hou.folderType.Simple)
    f.addParmTemplate(hou.ToggleParmTemplate("animmode", "Animation Mode", default_value=False,
                                             help="The outputs show the recorded garment of each frame (the cache layers) instead of the solver's shape."))
    f.addParmTemplate(hou.FloatParmTemplate("animstart", "Record Start", 1, default_value=(0.0,), join_with_next=True,
                                            help="Start and End 0: the playbar's range. The garment as it is now is simulated while the avatar moves from Start to End."))
    f.addParmTemplate(hou.FloatParmTemplate("animend", "End", 1, default_value=(0.0,), join_with_next=True))
    f.addParmTemplate(hou.FloatParmTemplate("animsettle", "Settle", 1, default_value=(1.0,), min=0.0, max=10.0,
                                            help="Seconds the solver goes on after End (the avatar still), recorded too."))
    f.addParmTemplate(hou.FloatParmTemplate("animpressure", "Pressure Multiplier", 1, default_value=(1.0,), min=0.0, max=5.0,
                                            help="Keyed: the panels' pressure times this at each frame of Record (MD: keyed simulation properties)."))
    f.addParmTemplate(hou.FloatParmTemplate("animshrinkweft", "Shrinkage Weft Multiplier", 1, default_value=(1.0,), min=0.5, max=1.5, join_with_next=True,
                                            help="Keyed: the cloth's rest length across (weft) times this at each frame of Record."))
    f.addParmTemplate(hou.FloatParmTemplate("animshrinkwarp", "Warp", 1, default_value=(1.0,), min=0.5, max=1.5))
    f.addParmTemplate(hou.ButtonParmTemplate("animrecord", "Record", join_with_next=True,
                                             help="Simulates the garment while the avatar moves (and keyed Gravity, Air Damping, Pressure, Shrinkage and Wind change) and keeps every frame as a new cache layer.",
                                             **_anim_cb("ui_record")))
    f.addParmTemplate(hou.ButtonParmTemplate("animplay", "Play Animation", join_with_next=True, **_anim_cb("ui_play")))
    f.addParmTemplate(hou.ButtonParmTemplate("animdelete", "Delete Animation", help="Every cache layer goes and Animation Mode ends.", **_anim_cb("ui_delete_animation")))
    f.addParmTemplate(hou.StringParmTemplate("animlayer", "Layer", 1, default_value=("record",), menu_type=hou.menuType.StringReplace,
                                             item_generator_script="import garment_anim\nreturn garment_anim.menu_layers(kwargs['node'])",
                                             item_generator_script_language=hou.scriptLanguage.Python,
                                             help="The cache layer the buttons below change (Record names its new layer by it)."))
    for name, label, op, text in (("animcut", "Cut at Frame", "cut", "The layer split at this frame into two."),
                                  ("animmove", "Move by Offset", "move", "The layer Offset frames later."),
                                  ("animlock", "Lock / Unlock", "lock", "A locked layer is not changed."),
                                  ("animactive", "Activate / Deactivate", "active", "A deactivated layer is not shown."),
                                  ("animdellayer", "Delete Layer", "delete", ""),
                                  ("animdelkey", "Delete Key at Frame", "delkey", "The cloth then goes linearly between the keys left.")):
        f.addParmTemplate(hou.ButtonParmTemplate(name, label, script_callback="import garment_anim; garment_anim.ui_layer(kwargs['node'], %r)" % op,
                                                 script_callback_language=hou.scriptLanguage.Python, help=text, join_with_next=name not in ("animmove", "animdelkey")))
    f.addParmTemplate(hou.FloatParmTemplate("animoffset", "Offset", 1, default_value=(0.0,), min=-240.0, max=240.0))
    f.addParmTemplate(hou.StringParmTemplate("animlayer2", "Merge With", 1, menu_type=hou.menuType.StringReplace,
                                             item_generator_script="import garment_anim\nreturn garment_anim.menu_layers(kwargs['node'])",
                                             item_generator_script_language=hou.scriptLanguage.Python, join_with_next=True))
    f.addParmTemplate(hou.FloatParmTemplate("animblend", "Blend Frames", 1, default_value=(0.0,), min=0.0, max=60.0, join_with_next=True,
                                            help="0: the whole overlap cross-fades."))
    f.addParmTemplate(hou.ButtonParmTemplate("animmerge", "Merge", script_callback="import garment_anim; garment_anim.ui_layer(kwargs['node'], 'merge')",
                                             script_callback_language=hou.scriptLanguage.Python))
    f.addParmTemplate(_time_parms())
    return f


def _sim_files_folder():
    """Garment Sim > Files and Info (garment_files): trims, fabrics, surface textures, 3D Garment Information, 2D
    snapshot, cross section, USD simulation data."""
    f = hou.FolderParmTemplate("filesfolder", "Files and Info", folder_type=hou.folderType.Simple)
    fl = dict(string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Any)
    cb = lambda code: dict(script_callback="import garment_files as gf, garment_anim as ga; n = kwargs['node']; " + code, script_callback_language=hou.scriptLanguage.Python)
    import garment_files as gfiles
    rows = hou.FolderParmTemplate("ginfo", "3D Garment Information", folder_type=hou.folderType.MultiparmBlock, default_value=len(gfiles.INFO_FIELDS))
    rows.addParmTemplate(hou.StringParmTemplate("infokey#", "Field", 1, join_with_next=True))
    rows.addParmTemplate(hou.StringParmTemplate("infovalue#", "Value", 1))
    f.addParmTemplate(rows)
    f.addParmTemplate(hou.StringParmTemplate("infofile", "Information File", 1, **fl))
    f.addParmTemplate(hou.ButtonParmTemplate("infosave", "Save Information", join_with_next=True, **cb("gf.save_info(n, n.evalParm('infofile'))")))
    f.addParmTemplate(hou.ButtonParmTemplate("infoopen", "Open Information", **cb("gf.open_info(n, n.evalParm('infofile'))")))
    f.addParmTemplate(hou.StringParmTemplate("fabricfile", "Fabric File", 1, help="A .json fabric (its physical values, material and textures; MD: Fabric Open/Save).", **fl))
    f.addParmTemplate(hou.ButtonParmTemplate("fabricsave", "Save Fabric (Materials' Fabric)", join_with_next=True, **cb("gf.save_fabric(n, n.evalParm('matfabric'), n.evalParm('fabricfile'))")))
    f.addParmTemplate(hou.ButtonParmTemplate("fabricopen", "Open Fabric", **cb("gf.open_fabric(n, n.evalParm('fabricfile'))")))
    f.addParmTemplate(hou.StringParmTemplate("texfolder", "Surface Texture Folder", 1, string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Directory, join_with_next=True))
    f.addParmTemplate(hou.StringParmTemplate("texmode", "Mode", 1, default_value=("original",), menu_items=("original", "crop"), menu_labels=("Original", "Crop")))
    f.addParmTemplate(hou.ButtonParmTemplate("texsave", "Save Surface Textures", help="Each fabric's maps, as they are (Original) or cut to the panels' extent (Crop).",
                                             **cb("gf.save_surface_textures(n, n.evalParm('texfolder'), n.evalParm('texmode'))")))
    f.addParmTemplate(hou.StringParmTemplate("snapfile", "2D Snapshot", 1, help="A PNG of the pattern at 1:1 (lines, names, lengths, grain).", **fl))
    f.addParmTemplate(hou.FloatParmTemplate("snapppi", "Pixels per Inch", 1, default_value=(150.0,), min=10.0, max=600.0, join_with_next=True))
    f.addParmTemplate(hou.StringParmTemplate("snappage", "Page", 1, default_value=("none",), menu_items=("none",) + tuple(gfiles.PAGES_MM), menu_labels=("One Image",) + tuple(gfiles.PAGES_MM)))
    f.addParmTemplate(hou.ButtonParmTemplate("snapsave", "Save 2D Snapshot", **cb("import garment_shape; gf.snapshot_2d(garment_shape.pattern_of(n), n.evalParm('snapfile'), n.evalParm('snapppi'), None if n.evalParm('snappage') == 'none' else n.evalParm('snappage'))")))
    f.addParmTemplate(hou.ToggleParmTemplate("xsection", "Cross Section", default_value=False, help="The garment and the avatar cut by a plane; the avatar's cut capped (MD: Cross Section View)."))
    f.addParmTemplate(hou.FloatParmTemplate("xorigin", "Plane Origin", 3, default_value=(0.0, 1.2, 0.0), disable_when="{ xsection == 0 }"))
    f.addParmTemplate(hou.FloatParmTemplate("xnormal", "Plane Normal", 3, default_value=(0.0, 1.0, 0.0), disable_when="{ xsection == 0 }", help="The side it points to is cut away."))
    f.addParmTemplate(hou.ToggleParmTemplate("xfill", "Fill Avatar Cut", default_value=True, disable_when="{ xsection == 0 }"))
    f.addParmTemplate(hou.StringParmTemplate("usdsimfile", "USD Simulation Data", 1, help="A .usd of the garment with its pattern rest positions, seams and fabrics (MD: Export USD with simulation data).", **fl))
    f.addParmTemplate(hou.ButtonParmTemplate("usdsimsave", "Export USD Simulation Data", **cb("ga.write_usd_simdata(n.evalParm('usdsimfile'), n, gf.garment_info(n))")))
    return f


def _build_avatar(geo):
    """Garment Avatar: an FBX avatar as the body (output 1: its skin parts) and its bounding volumes and arrangement
    points (output 2, garment_arrange.py), the Avatar Editor's Arrangement tab of MD."""
    sub = geo.createNode("subnet", "garment_avatar")
    fbx = sub.createNode("file", "avatar_file"); fbx.parm("file").set('`chs("../fbx")`')
    cut = sub.createNode("blast", "skin_parts"); cut.setInput(0, fbx)
    cut.parm("group").set('`chs("../skinparts")`'); cut.parm("grouptype").set("prims"); cut.parm("negate").set(1)
    skel = sub.createNode("kinefx::fbxcharacterimport", "skeleton"); skel.parm("fbxfile").set('`chs("../fbx")`')
    # Adjust Avatar Joints (garment_joints): the rest skeleton posed by the Joint Offsets, the character's skin (its
    # boneCapture) deformed by it (bonedeform), and each point of the file's skin moved as the character's point at
    # the same rest place (the character import has the file's points, and some more at the origin); with no offset
    # the file's skin as it is
    pose = sub.createNode("python", "joint_pose"); pose.setInput(0, skel, 1)
    pose.parm("python").set("import garment_joints\ngarment_joints.cook_pose(hou.pwd())\n")
    ccut = sub.createNode("blast", "character_skin"); ccut.setInput(0, skel, 0)
    ccut.parm("group").set('`chs("../skinparts")`'); ccut.parm("grouptype").set("prims"); ccut.parm("negate").set(1)
    deform = sub.createNode("bonedeform", "skin_deform"); deform.setInput(0, ccut); deform.setInput(1, skel, 1); deform.setInput(2, pose)
    follow = _wrangle(sub, "skin_pose", cut, "point", "int pt = nearpoint(1, @P);\nif (pt >= 0) @P = point(2, \"P\", pt);", inputs=(ccut, deform))
    posed = sub.createNode("switch", "joints_on"); posed.setInput(0, cut); posed.setInput(1, follow)
    posed.parm("input").setExpression("__import__('garment_joints').has_offsets(hou.pwd().parent())", hou.exprLanguage.Python)
    # Close Skin Holes: the wide open borders of the skin parts (garment_arrange.HOLE_BIG: a face without the back of the
    # skull) filled after the pose by smooth grid patches tangent to the skin around them (an odd loop by triangles).
    # The small ones (eyes, mouth, a neck's end inside the head) stay open: their patches would face into the head or
    # bulge out through the skin next to them (research/garment_probes/zw_polyfill_probe.py, zw_inside_probe.py)
    # Blend Shapes, OBJ Morph and Avatar Cache of this frame on the posed skin (garment_anim; MD: Blend Shape Avatar,
    # Change Pose by OBJ Morphing, Animation Import), and the Accessories bound to it (MD: Register Accessory)
    sanim = sub.createNode("python", "skin_anim"); sanim.setInput(0, posed)
    sanim.parm("python").set("import garment_anim\ngarment_anim.cook_skin_anim(hou.pwd())\n")
    acc = sub.createNode("python", "accessories"); acc.setInput(0, sanim); acc.setInput(1, cut)
    acc.parm("python").set("import garment_anim\ngarment_anim.cook_accessories(hou.pwd())\n")
    posed = sanim
    holes = sub.createNode("python", "skin_hole_group"); holes.setInput(0, posed)
    holes.parm("python").set("import garment_arrange\ngarment_arrange.cook_hole_group(hou.pwd())\n")
    fill = sub.createNode("polyfill", "skin_holes"); fill.setInput(0, holes); fill.parm("group").set("skin_holes_big")
    fill.parm("fillmode").set("gridquads"); fill.parm("smoothtoggle").set(1); fill.parm("tangentstrength").set(0.4)
    fill2 = sub.createNode("polyfill", "skin_holes_odd"); fill2.setInput(0, fill); fill2.parm("fillmode").set("tris")
    fill2.parm("group").set("skin_holes_big")
    closed = sub.createNode("switch", "holes_on"); closed.setInput(0, posed); closed.setInput(1, fill2)
    closed.parm("input").setExpression('ch("../closeholes")')
    withacc = sub.createNode("merge", "skin_accessories"); withacc.setInput(0, closed); withacc.setInput(1, acc)
    moved = sub.createNode("xform", "skin_move"); moved.setInput(0, withacc)   # Avatar Translate (Move to Ground / Center)
    # Avatar Smooth and Division (MD 4.2): the skin subdivided 1 - 3 times, Catmull-Clark (Smooth) or split flat
    # (OpenSubdiv Bilinear: the same surface, more faces), so the cloth meets a finer, rounder body
    sdiv = sub.createNode("subdivide", "skin_subdivide"); sdiv.setInput(0, moved)
    sdiv.parm("iterations").setExpression('max(1, ch("../skindivision"))')
    sdiv.parm("algorithm").setExpression('if(ch("../skinsmooth"), 2, 4)')
    sdon = sub.createNode("switch", "skin_division_on"); sdon.setInput(0, moved); sdon.setInput(1, sdiv)
    sdon.parm("input").setExpression('ch("../skindivision") > 0')
    skin = _wrangle(sub, "skin", sdon, "primitive", 's@collider = opfullpath("..");')   # one collider per avatar (Garment Sim's fourth input)
    # Deactivate Timeline (the avatar held at a frame) and Time Warp (played faster / slower) of the avatar
    hold = sub.createNode("timeshift", "anim_hold"); hold.setInput(0, skin)
    hold.parm("integerframe").set(0)
    hold.parm("frame").setExpression("__import__('garment_anim').warped_frame(hou.pwd().parent(), hou.frame())", hou.exprLanguage.Python)
    skmove = sub.createNode("xform", "skeleton_move"); skmove.setInput(0, pose)
    # output 4, the rig skin (garment_rig): the character's skin parts as polygons (the FBX's blend shapes, packed
    # primitives, left out) with their boneCapture kept, posed by the Joint Offsets and moved with the avatar
    rpoly = _wrangle(sub, "rig_polys", ccut, "primitive", 'if (primintrinsic(0, "typename", @primnum) != "Poly") removeprim(0, @primnum, 1);')
    rdef = sub.createNode("bonedeform", "rig_deform"); rdef.setInput(0, rpoly); rdef.setInput(1, skel, 1); rdef.setInput(2, pose)
    rdef.parm("deletecaptureattrib").set(0)
    rmove = sub.createNode("xform", "rig_move"); rmove.setInput(0, rdef)
    for x in (moved, skmove, rmove):
        for k, c in enumerate("xyz"):
            x.parm("t" + c).setExpression('ch("../avatart%s")' % c)
    sk = sub.createNode("null", "skeleton_out"); sk.setInput(0, skmove)
    guide = sub.createNode("python", "guide"); guide.setInput(0, sk)
    guide.parm("python").set("import garment_arrange\ngarment_arrange.cook_guide(hou.pwd())\n")
    tdiv = sub.createNode("divide", "tape_triangulate"); tdiv.setInput(0, skin)   # the skin as triangles for the tape measures
    tskin = _wrangle(sub, "tape_skin", tdiv, "primitive", VEX_TRIANGLES)
    tapes = sub.createNode("python", "tapes"); tapes.setInput(0, tskin)             # output 3: the tape measures (garment_measure)
    tapes.parm("python").set("import garment_measure\ngarment_measure.cook_tapes(hou.pwd())\n")
    jshow = sub.createNode("python", "joints_show"); jshow.setInput(0, sk)            # output 3: the joints (Show Joints)
    jshow.parm("python").set("import garment_joints\ngarment_joints.cook_show(hou.pwd())\n")
    alines = sub.createNode("python", "avatar_lines"); alines.setInput(0, tskin)      # output 6: the 3D Pen / Pencil lines (garment_pen)
    alines.parm("python").set("import garment_pen\ngarment_pen.cook_lines(hou.pwd())\n")
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.StringParmTemplate("fbx", "FBX File", 1, string_type=hou.stringParmType.FileReference,
                                      file_type=hou.fileType.Geometry, help="The avatar: an FBX with its mesh and skeleton (VRChat avatars: Unity humanoid joint names)."))
    ptg.append(hou.StringParmTemplate(
        "skinparts", "Skin Parts", 1, menu_type=hou.menuType.StringToggle,
        item_generator_script="geo = hou.pwd().node('avatar_file').geometry()\n"
                              "names = sorted(set(geo.primStringAttribValues('name'))) if geo is not None and geo.findPrimAttrib('name') else []\n"
                              "return [x for n in names for x in ('@name=' + n, n)]",
        item_generator_script_language=hou.scriptLanguage.Python,
        help="The parts of the FBX the cloth collides with, as a primitive group (@name=Body_base @name=Body). Leave out the clothes, hair and accessories the avatar wears. Empty: the whole mesh."))
    ptg.append(hou.ToggleParmTemplate("closeholes", "Close Skin Holes", default_value=False,
                                      help="Fills the wide open borders of the skin parts (10 cm or more; smooth patches tangent to the skin around them), so cloth cannot fall inside the body through them: a head that is a face without the back of the skull (the hair covers it)."))
    ptg.append(hou.IntParmTemplate("skindivision", "Avatar Division", 1, default_value=(0,), min=0, max=3, min_is_strict=True, max_is_strict=True, join_with_next=True,
                                   help="Subdivides the avatar's skin 1 - 3 times (0: as the file has it) for a smoother, finer collision surface (MD: Avatar Smooth and Division). Each level has four times the faces."))
    ptg.append(hou.ToggleParmTemplate("skinsmooth", "Smooth", default_value=True,
                                      help="On: Catmull-Clark subdivision rounds the skin. Off: each face is split flat (the same shape, more faces)."))
    ptg.append(hou.FloatParmTemplate("avatart", "Avatar Translate", 3, default_value=(0.0, 0.0, 0.0),
                                     help="Moves the avatar (skin, skeleton, volumes and arrangement points): Move Avatar to Ground / Center and Reset Avatar Transform of the 3D tool's avatar menu set it."))
    ptg.append(hou.ButtonParmTemplate(
        "fit", "Fit to Avatar", script_callback="import garment_arrange; garment_arrange.fit_to_avatar(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python, join_with_next=True,
        help="Fits every bounding volume to the skin around its joints (MD: Rearrange Bounding Volume, Fit to Avatar). With no volumes it first adds the default ones (body, neck, arms, legs, hands, feet) and their arrangement points."))
    ptg.append(hou.ButtonParmTemplate(
        "addextremities", "Add Hand and Foot Volumes", script_callback="import garment_arrange; garment_arrange.add_hand_foot_volumes(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Adds the volumes Hand_L, Hand_R, Foot_L and Foot_R (and their arrangement points) that this node lacks, fitted to the skin (MD: Add Bounding Volume for gloves and socks)."))
    ptg.append(hou.FloatParmTemplate("pointsize", "Arrangement Point Size", 1, default_value=(1.0,), min=0.2, max=5.0,
                                     help="Size of the arrangement points in the viewport tools and the garment view (1: the default size; MD: Arrangement Point Size)."))
    vols = hou.FolderParmTemplate("volumes", "Bounding Volumes", folder_type=hou.folderType.MultiparmBlock)
    vols.addParmTemplate(hou.StringParmTemplate("vname#", "Name", 1))
    vols.addParmTemplate(hou.StringParmTemplate("vstart#", "Start Joint", 1, help="The lower or outer end (hand, foot; upperleg* = the middle of both hip joints). Joint names are read as body parts: hips, spine, chest, neck, head, upperarm, lowerarm, hand, upperleg, lowerleg, foot, with .l / .r."))
    vols.addParmTemplate(hou.StringParmTemplate("vend#", "End Joint", 1, help="The upper or inner end. Pattern y runs from start to end."))
    vols.addParmTemplate(hou.FloatParmTemplate("vext0#", "Extend Start", 1, default_value=(0.0,), min=0.0, max=0.3))
    vols.addParmTemplate(hou.FloatParmTemplate("vext1#", "Extend End", 1, default_value=(0.0,), min=0.0, max=0.3))
    vols.addParmTemplate(hou.FloatParmTemplate("vcentre#", "Centre", 2, help="Centre of the cross section from the axis: to the side, to the front (m)."))
    vols.addParmTemplate(hou.FloatParmTemplate("vradii#", "Radii", 2, default_value=(0.1, 0.1), min=0.005, max=1.0, help="Half widths of the cross section: to the side, to the front (m)."))
    vols.addParmTemplate(hou.StringParmTemplate("vshape#", "Shape", 1, default_value=("cylinder",), menu_items=("cylinder", "box"),
                                                menu_labels=("Cylinder", "Box (Round Corner)"), join_with_next=True,
                                                help="Cross section (MD: Add Bounding Volume): an ellipse of the radii, or a rectangle of those half widths with rounded corners."))
    vols.addParmTemplate(hou.FloatParmTemplate("vround#", "Roundness", 1, default_value=(0.3,), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True,
                                               disable_when='{ vshape# != "box" }',
                                               help="Box: the corner radius as a part of the smaller half width (0 square corners, 1 round ends)."))
    ptg.append(vols)
    ptg.append(hou.StringParmTemplate("selvolume", "Volume", 1, menu_type=hou.menuType.Normal, join_with_next=True,
                                      item_generator_script=_py_menu("menu_volumes"), item_generator_script_language=hou.scriptLanguage.Python,
                                      help="The bounding volume Delete Bounding Volume deletes. In the viewport (this node's state): click a volume, then Delete."))
    ptg.append(hou.ButtonParmTemplate(
        "delvolume", "Delete Bounding Volume", script_callback="import garment_arrange; garment_arrange.delete_selected_volume(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Deletes the volume chosen in Volume and every arrangement point on it (MD: Delete Bounding Volume)."))
    pts = hou.FolderParmTemplate("points", "Arrangement Points", folder_type=hou.folderType.MultiparmBlock)
    pts.addParmTemplate(hou.StringParmTemplate("pname#", "Name", 1))
    pts.addParmTemplate(hou.StringParmTemplate("pvolume#", "Bounding Volume", 1, menu_type=hou.menuType.StringReplace,
                                               item_generator_script="return [x for i in range(1, hou.pwd().evalParm('volumes') + 1) for x in (hou.pwd().evalParm('vname%d' % i),) * 2]",
                                               item_generator_script_language=hou.scriptLanguage.Python))
    pts.addParmTemplate(hou.FloatParmTemplate("pangle#", "Angle", 1, default_value=(0.0,), min=-180, max=180, help="Around the volume: 0 front, 90 toward its side axis, 180 back (degrees)."))
    pts.addParmTemplate(hou.FloatParmTemplate("pheight#", "Height", 1, default_value=(0.5,), min=0.0, max=1.0, help="Along the volume: 0 at the start joint, 1 at the end joint."))
    pts.addParmTemplate(hou.FloatParmTemplate("poffset#", "Offset", 1, default_value=(0.03,), min=0.0, max=0.3, help="Distance of an arranged panel from the volume's surface (m)."))
    pts.addParmTemplate(hou.ToggleParmTemplate("pflat#", "Flat", default_value=False, join_with_next=True,
                                               help="Panels lie flat on the plane touching the volume at this point (MD: the arrangement point's Flat); off: bent around the volume."))
    pts.addParmTemplate(hou.ToggleParmTemplate("pflip#", "Flip Wrap Direction", default_value=False,
                                               help="Panels on this point are turned round: their other side faces out. Garment Arrange follows these two unless its row sets them."))
    ptg.append(pts)
    ptg.append(hou.ButtonParmTemplate(
        "syncsym", "Sync Symmetric Points (Left to Right)", script_callback="import garment_arrange; garment_arrange.sync_symmetric_points(kwargs['node'], 'L')",
        script_callback_language=hou.scriptLanguage.Python,
        help="Every arrangement point with a left side word in its name (_L, _l, Left) makes or updates its partner of the other side: the mirror image (angle negated) on the volume of the other side."))
    ptg.append(hou.StringParmTemplate("arrfile", "Arrangement File", 1, string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Any,
                                      help="A .json of the arrangement points (Open/Save Arrangement Point) or of the bounding volumes (Open/Save Bounding Volume)."))
    for name, label, fn, text in (("savepoints", "Save Arrangement Points", "save_points", "The arrangement points to Arrangement File (MD: Save Arrangement Point)."),
                                  ("openpoints", "Open Arrangement Points", "open_points", "The arrangement points of Arrangement File in place of these (MD: Open Arrangement Point)."),
                                  ("savevolumes", "Save Bounding Volumes", "save_volumes", "The bounding volumes to Arrangement File (MD: Save Bounding Volume)."),
                                  ("openvolumes", "Open Bounding Volumes", "open_volumes", "The bounding volumes of Arrangement File, fitted to this avatar's skin (MD: Open Bounding Volume)."),
                                  ("resetvolumes", "Reset Bounding Volumes", "reset_volumes", "Every bounding volume back to the default ones fitted to the skin (MD: Reset Bounding Volumes).")):
        ptg.append(hou.ButtonParmTemplate(name, label, script_callback="import garment_arrange as ga; n = kwargs['node']; ga.%s(n%s)" % (fn, "" if fn == "reset_volumes" else ", n.evalParm('arrfile')" + (", fit_to_skin=True" if fn == "open_volumes" else "")),
                                          script_callback_language=hou.scriptLanguage.Python, help=text, join_with_next=name not in ("openpoints", "resetvolumes")))
    ptg.append(hou.StringParmTemplate("tapefile", "Tape Measure File", 1, string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Any,
                                      help="A .json of the tape measures (MD: Open/Save Tape Measure)."))
    for name, label, code, text in (("savetapes", "Save Tape Measures", "gf.save_tapes(n, n.evalParm('tapefile'))", "The tape measures to Tape Measure File."),
                                    ("opentapes", "Open Tape Measures", "gf.open_tapes(n, n.evalParm('tapefile'), rearrange=True)", "The tape measures of the file, fitted to this avatar (MD: Open Tape Measure)."),
                                    ("rearrangetapes", "Rearrange Tape Measures", "gf.rearrange_tapes(n)", "Every tape measure fitted to the avatar's skin as it is now (MD: Rearrange Tape Measure, Fit to Avatar).")):
        ptg.append(hou.ButtonParmTemplate(name, label, script_callback="import garment_files as gf; n = kwargs['node']; " + code,
                                          script_callback_language=hou.scriptLanguage.Python, help=text, join_with_next=name != "rearrangetapes"))
    ptg.append(hou.ToggleParmTemplate("showtapes", "Show Tape Measures", default_value=True,
                                      help="The avatar's tape measures (the third output; MD: Show/Hide All Tape Measure). In the viewport (this node's state): Basic / Surface Circumference, Basic / Surface / Straight Tape and Height in the right mouse button menu."))
    jf = hou.FolderParmTemplate("jointsfolder", "Avatar Joints", folder_type=hou.folderType.Simple)
    jf.addParmTemplate(hou.ToggleParmTemplate("showjoints", "Show Joints", default_value=False, join_with_next=True,
                                              help="The skeleton's joints as spheres of Joint Size (the fourth output, drawn in the garment view; MD: Adjust Avatar Joints, Show Joints)."))
    jf.addParmTemplate(hou.FloatParmTemplate("jointsize", "Joint Size", 1, default_value=(0.02,), min=0.002, max=0.1,
                                             help="Diameter (metres) of the joint spheres."))
    jf.addParmTemplate(hou.StringParmTemplate("jointsearch", "Find Joint", 1, default_value=("",),
                                              help="Part of a joint's name (or a pattern with * ?): the Joint menus of the offsets list only the joints that match."))
    jrows = hou.FolderParmTemplate("joints", "Joint Offsets", folder_type=hou.folderType.MultiparmBlock)
    jrows.addParmTemplate(hou.StringParmTemplate("jname#", "Joint", 1, menu_type=hou.menuType.StringReplace,
                                                 item_generator_script="import garment_joints\nn = kwargs['node']\nreturn [x for j in garment_joints.find_joints(n, n.evalParm('jointsearch') or '*') for x in (j, j)]",
                                                 item_generator_script_language=hou.scriptLanguage.Python, help="The joint (its name in the FBX skeleton)."))
    jrows.addParmTemplate(hou.FloatParmTemplate("jt#", "Translate", 3, default_value=(0.0, 0.0, 0.0), min=-0.2, max=0.2,
                                                help="Moves the joint (metres, in its parent joint's frame); its children go with it."))
    jrows.addParmTemplate(hou.FloatParmTemplate("jr#", "Rotate", 3, default_value=(0.0, 0.0, 0.0), min=-180.0, max=180.0,
                                                help="Turns the joint about its own axes (degrees, X then Y then Z); its children go with it. The skin follows by the FBX's skin weights, and so do the pins and tacks on the avatar."))
    jf.addParmTemplate(jrows)
    ptg.append(jf)
    lf = hou.FolderParmTemplate("linesfolder", "3D Lines and Flatten", folder_type=hou.folderType.Simple)
    lf.addParmTemplate(hou.ToggleParmTemplate("showlines", "Show Line", default_value=True,
                                              help="The 3D Pen / 3D Pencil lines drawn on the avatar (the seventh output; MD: Show/Hide Line). In the viewport (this node's state): right mouse button > 3D Lines."))
    lf.addParmTemplate(hou.StringParmTemplate("flattento", "Flatten To", 1, string_type=hou.stringParmType.NodeReference,
                                              help="The Garment Pattern that Flatten adds its panels to (empty: the one of a Garment Sim draping on this avatar, else the scene's first). Its Garment Sew gets the seams between them."))
    lf.addParmTemplate(hou.ButtonParmTemplate(
        "flattenall", "Flatten All Regions", script_callback="import garment_pen; garment_pen.flatten_all(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Flattens every region the lines close on the skin into a pattern panel each, sewn to each other along the lines they share (MD: Flatten with every region selected)."))
    ptg.append(lf)
    ptg.append(hou.StringParmTemplate("tapes", "Tape Measures", 1, is_hidden=True))   # garment_measure (json)
    ptg.append(hou.StringParmTemplate("avatarlines", "Avatar Lines", 1, is_hidden=True))   # garment_pen (json)
    ptg.append(_avatar_anim_folder())
    ptg.append(hou.StringParmTemplate("ikmap", "IK Mapping", 1, is_hidden=True))   # garment_anim (json {bone: joint})
    _finish(sub, [hold, guide, tapes, jshow, rmove, sk, alines], "garment_avatar", "Garment Avatar", ptg, state="garment_avatar_edit", messages="guide", inputs=0, min_inputs=0)   # outputs 4, 5: rig skin and skeleton (Garment Finish's inputs 2, 3)   # houdini/viewer_states/garment_avatar_edit.py


def _build_arrange(geo):
    """Garment Arrange: the panels of Garment Mesh bent onto arrangement points of a Garment Avatar (MD: Arrange
    Pattern with Arrangement Points)."""
    sub = geo.createNode("subnet", "garment_arrange")
    ins = sub.indirectInputs()
    py = sub.createNode("python", "arrange"); py.setInput(0, ins[0]); py.setInput(1, ins[1])
    py.parm("python").set("import garment_arrange\ngarment_arrange.cook_arrange(hou.pwd())\n")
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.ButtonParmTemplate(
        "pick", "Arrange in Viewport", script_callback="import garment_tools; garment_tools.arrange_in_viewport(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the arrangement tool: click a panel (Shift: more panels), then an arrangement point. A panel of the other side by name goes on the point of the other side. "
             "Keys: F Flip Wrap Direction, H Flip Horizontally, V Flip Vertically, D Direct Positioning. Right mouse button: the same and Reset 2D / 3D Arrangement."))
    ptg.append(hou.ButtonParmTemplate(
        "reset2d", "Reset 2D Arrangement (All)", script_callback="import garment_arrange; garment_arrange.reset_2d(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python, join_with_next=True,
        help="Every panel loses its arrangement and lies as in the 2D window (this node's input), in the simulated garment too."))
    ptg.append(hou.ButtonParmTemplate(
        "reset3d", "Reset 3D Arrangement (All)", script_callback="import garment_arrange; garment_arrange.reset_3d(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="The simulated garment goes back to this arrangement (as before simulation), at rest; a running simulation goes on from there."))
    ptg.append(hou.FloatParmTemplate("doffset", "Positioning Offset", 1, default_value=(0.03,), min=0.0, max=0.2,
                                     help="Direct Positioning puts the centre of a panel this far (m) off the surface under the pointer."))
    arr = hou.FolderParmTemplate("arrangements", "Arrangements", folder_type=hou.folderType.MultiparmBlock)
    arr.addParmTemplate(hou.StringParmTemplate("panel#", "Panel", 1, menu_type=hou.menuType.StringReplace,
                                               item_generator_script=_py_menu("menu_panels"), item_generator_script_language=hou.scriptLanguage.Python))
    arr.addParmTemplate(hou.StringParmTemplate("point#", "Arrangement Point", 1, menu_type=hou.menuType.StringReplace,
                                               item_generator_script=_py_menu("menu_points"), item_generator_script_language=hou.scriptLanguage.Python,
                                               help="The centre of the panel's bounding box goes on this point; the panel bends around the point's bounding volume."))
    arr.addParmTemplate(hou.IntParmTemplate("flip#", "Flip Wrap Direction", 1, default_value=(2,), menu_items=("0", "1", "2"), menu_labels=("Off", "On", "From Point"),
                                            help="On turns the panel round: its other side faces out. From Point: as the arrangement point says (its Flip Wrap Direction)."))
    arr.addParmTemplate(hou.IntParmTemplate("flat#", "Flat", 1, default_value=(2,), menu_items=("0", "1", "2"), menu_labels=("Off (Curved)", "On", "From Point"),
                                            help="On lays the panel flat on the plane touching the volume at the point, Off bends it around the volume. From Point: as the arrangement point says (its Flat)."))
    arr.addParmTemplate(hou.FloatParmTemplate("shift#", "Shift", 2, default_value=(0.0, 0.0), min=-0.5, max=0.5,
                                              help="Moves the panel along the surface from the point (m): pattern x around the volume, pattern y along it."))
    arr.addParmTemplate(hou.ToggleParmTemplate("fliph#", "Flip Horizontally", default_value=False, join_with_next=True,
                                               help="Turns the placed panel 180 degrees about its own vertical axis (pattern y) through its centre. Its other side faces out; the shape is not mirrored."))
    arr.addParmTemplate(hou.ToggleParmTemplate("flipv#", "Flip Vertically", default_value=False,
                                               help="Turns the placed panel 180 degrees about its own horizontal axis (pattern x) through its centre."))
    arr.addParmTemplate(hou.ToggleParmTemplate("revh#", "Reverse Horizontally", default_value=False, join_with_next=True,
                                               help="Lays the panel the other way round across the surface (pattern x reversed), bent as before (MD: Reverse Arrangement Horizontally)."))
    arr.addParmTemplate(hou.ToggleParmTemplate("revv#", "Reverse Vertically", default_value=False,
                                               help="Lays the panel upside down along the surface (pattern y reversed), bent as before (MD: Reverse Arrangement Vertically)."))
    arr.addParmTemplate(hou.ToggleParmTemplate("direct#", "Direct Positioning", default_value=False,
                                               help="Moves the panel's shape (on its arrangement point, or as in the 2D window without one) rigidly so that its centre is at Position, its outer side faces Normal and its pattern y runs along Up. The viewport tool's D key sets these."))
    arr.addParmTemplate(hou.FloatParmTemplate("dpos#", "Position", 3, default_value=(0.0, 0.0, 0.0), disable_when="{ direct# == 0 }"))
    arr.addParmTemplate(hou.FloatParmTemplate("dnormal#", "Normal", 3, default_value=(0.0, 0.0, 1.0), disable_when="{ direct# == 0 }"))
    arr.addParmTemplate(hou.FloatParmTemplate("dup#", "Up", 3, default_value=(0.0, 1.0, 0.0), disable_when="{ direct# == 0 }"))
    ptg.append(arr)
    _finish(sub, py, "garment_arrange", "Garment Arrange", ptg, state="garment_arrange_pick", messages="arrange", inputs=2, min_inputs=2)   # houdini/viewer_states/garment_arrange_pick.py


def build_hdas():
    """Create the assets from scratch and write houdini/otls/garment_tools.hdalc."""
    if hou.licenseCategory() != hou.licenseCategoryType.Indie:
        raise RuntimeError("build with the Indie licence, this session is %s" % hou.licenseCategory())
    if HDA_FILE in [f.replace("\\", "/") for f in hou.hda.loadedFiles()]:
        hou.hda.uninstallFile(HDA_FILE)
    if os.path.exists(HDA_FILE):
        os.remove(HDA_FILE)
    os.makedirs(os.path.dirname(HDA_FILE), exist_ok=True)
    backup = os.path.join(os.path.dirname(HDA_FILE), "backup")
    had_backup = os.path.exists(backup)
    geo = hou.node("/obj").createNode("geo", "garment_hda_build")

    # ---- Garment Pattern: the panels live in a hidden Data parameter and are drawn with the node's viewer state
    sub = geo.createNode("subnet", "garment_pattern")
    py = sub.createNode("python", "build")
    py.parm("python").set("import garment_pattern\ngarment_pattern.cook(hou.pwd())\n")
    poly = sub.createNode("resample", "edges_to_polylines"); poly.setInput(0, py)
    poly.parm("dolength").set(1); poly.parm("length").set(0.002)
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.ButtonParmTemplate(
        "edit", "Edit in Viewport", script_callback="import garment_pattern; garment_pattern.edit(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the pattern tool. Keys: H Polygon (drag: Bezier handles), S Rectangle (click: width and height), A Transform Pattern (box select, size and rotation handles, pivot), Z Edit Pattern (box select, overlapping points: click again), X Add Point, V Edit Curve Point, C Edit Curvature (Bezier handles), F1 Move by Distance, G Internal Polygon/Line (double-click or Enter: an open line; the first point: a closed shape), Internal Rectangle, Internal Ellipse and Dart (drag; click: sizes and position); N and B go to the sewing tools. Right mouse button: the same as a menu, with Length / Mirror Creation, Split Line, Change Length (preview, Lock Curve Points), Delete of points and segments, Linked Editing (Clone as Symmetric with Sewing / Symmetric / Instance, Apply, Remove), the internal line edits (Cut, Cut & Sew, Convert to Hole / Internal Shape, Clone as Pattern / Internal Shape, Trace, Add Point to Intersection, Add Perpendicular Internal Line, Offset as Internal Line, Divide, Extend/Trim, Replace as Pattern Outline, Merge Points), Segment Darts (Add / Edit Dart, Convert Dart to Outline), Lock, 2D Measurements and the 2D Environment toggles."))
    ptg.append(_drape_button())
    ptg.append(hou.ToggleParmTemplate("snapgrid", "Snap to Grid", default_value=False, join_with_next=True,
                                      help="Points drawn or moved in the pattern tool land on the grid crossings."))
    ptg.append(hou.FloatParmTemplate("gridsize", "Grid Spacing", 1, default_value=(0.01,), min=0.001, max=0.1,
                                     disable_when="{ snapgrid == 0 fixgrid == 0 }", help="Distance between grid lines (metres)."))
    ptg.append(hou.ToggleParmTemplate("fixgrid", "Fix Grid Display", default_value=False,
                                      help="The pattern tool draws a grid of Grid Spacing, the same spacing at every zoom (Houdini's own grid of the view is hidden meanwhile)."))
    ptg.append(hou.ToggleParmTemplate("snappattern", "Snap to Pattern", default_value=False,
                                      help="Points drawn or moved in the pattern tool, and the ends picked in the sewing tool, land on a nearby point (corner, curve point, middle of a segment) or line of the other panels."))
    ptg.append(hou.ToggleParmTemplate("smartguide", "Smart Guide", default_value=False,
                                      help="A point drawn or moved, or a panel moved, in the pattern tool lines up with the X or Y of a nearby point or panel centre; a dashed guide line shows it."))
    ptg.append(hou.FloatParmTemplate("arrowstep", "Arrow Key Step", 1, default_value=(0.001,), min=0.0001, max=0.05,
                                     help="How far (metres) the arrow keys move the selected panels or points in the pattern tool. Shift: ten times as far."))
    props = hou.FolderParmTemplate("panelsim", "Panel Simulation Properties", folder_type=hou.folderType.Simple)
    props.addParmTemplate(hou.StringParmTemplate(
        "proppanel", "Panel", 1, menu_type=hou.menuType.StringReplace,
        item_generator_script="import garment_pattern\nreturn garment_pattern.menu_panel_names(kwargs['node'])",
        item_generator_script_language=hou.scriptLanguage.Python,
        script_callback="import garment_pattern, garment_fabric, garment_layer; garment_pattern.props_to_parms(kwargs['node']); garment_pattern.fabric_to_parms(kwargs['node']); garment_fabric.tex_to_parms(kwargs['node']); garment_layer.state_to_parms(kwargs['node']); import garment_material; garment_material.panel_material_to_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python,
        help="The panel whose simulation properties the values below show and set (MD: Property Editor of a pattern, Simulation Properties)."))
    props.addParmTemplate(hou.FloatParmTemplate(
        "ppdist", "Particle Distance", 1, default_value=(0.0,), min=0.0, max=0.7,
        script_callback="import garment_pattern; garment_pattern.props_from_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python,
        help="Spacing (metres) of the panel's mesh points: 0.0008 - 0.7 (MD: 20 mm while working, under 5 mm to finish). 0: Garment Mesh's Edge Length. A seam between panels of different spacing is sewn at the finer one."))
    props.addParmTemplate(hou.FloatParmTemplate(
        "pcthick", "Collision Thickness", 1, default_value=(0.0,), min=0.0, max=0.01,
        script_callback="import garment_pattern; garment_pattern.props_from_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python,
        help="Half the distance (metres) this panel keeps from other layers with Cloth Against Cloth (MD: 1.5 mm a side). 0: Garment Sim's Collision Thickness."))
    props.addParmTemplate(hou.StringParmTemplate(
        "pfabric", "Fabric", 1, default_value=("Default_Fabric",), menu_type=hou.menuType.StringReplace,
        item_generator_script="import garment_shape\nreturn garment_shape.menu_fabrics(kwargs['node'])",
        item_generator_script_language=hou.scriptLanguage.Python,
        script_callback="import garment_pattern; garment_pattern.fabric_from_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python,
        help="The panel's fabric: a name in the Fabric List of the Garment Sim node made from this pattern (MD: Property Editor > Fabric). Default_Fabric: Garment Sim's Default Fabric. The panels of one garment are simulated with their own fabrics at once."))
    mcb = dict(script_callback="import garment_material; garment_material.panel_material_from_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python)
    for name, label, text in (("pfabricback", "Back Fabric", "The fabric of the panel's back (MD: Fabric Front/Back/Side Setting). Empty: its Fabric. Garment Finish gives the back faces this fabric's material."),
                              ("pfabricside", "Side Fabric", "The fabric of the panel's side faces when Garment Finish gives it a thickness. Empty: its Fabric.")):
        props.addParmTemplate(hou.StringParmTemplate(name, label, 1, default_value=("",), menu_type=hou.menuType.StringReplace,
                                                     item_generator_script="import garment_shape\nreturn garment_shape.menu_fabrics(kwargs['node'])",
                                                     item_generator_script_language=hou.scriptLanguage.Python, help=text, **mcb))
    props.addParmTemplate(hou.FloatParmTemplate("prthick", "Rendering Thickness", 1, default_value=(0.0,), min=0.0, max=0.05, join_with_next=True,
                                                help="The thickness (metres) Garment Finish gives the panel (MD: Rendering Thickness, 0.5 mm by default). 0: its fabric's (Garment Sim > Materials).", **mcb))
    props.addParmTemplate(hou.ButtonParmTemplate("pswapfabric", "Swap Front and Back", script_callback="import garment_material; garment_material.swap_from_parms(kwargs['node'])",
                                                 script_callback_language=hou.scriptLanguage.Python, help="The panel's Fabric and Back Fabric change places (MD 2026.0: Swap Front and Back)."))
    cb = dict(script_callback="import garment_layer; garment_layer.state_from_parms(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python)
    props.addParmTemplate(hou.IntParmTemplate("player", "Layer", 1, default_value=(0,), min=-5, max=10, help=
        "MD's Use Layer: 0 by default, higher is further out. Where the panel touches a panel of a lower layer the solver pushes it to that panel's outer side (its front), even from inside; different layers collide with Cloth Against Cloth off too.", **cb))
    props.addParmTemplate(hou.FloatParmTemplate("pshrink", "Shrinkage Weft / Warp", 2, default_value=(100.0, 100.0), min=50.0, max=150.0, help=
        "MD's Shrinkage (percent, 100: none): the simulated panel is this much of its pattern size along its weft and its warp (its grainline); the 2D pattern stays as drawn.", **cb))
    props.addParmTemplate(hou.FloatParmTemplate("psolidify", "Solidify", 1, default_value=(0.0,), min=0.0, max=100.0, min_is_strict=True, max_is_strict=True, help=
        "MD's Solidify strength (0 - 100): how firmly the panel keeps the 3D shape captured with Solidify in the 3D tool (Garment Sim). 0: off.", **cb))
    props.addParmTemplate(hou.ToggleParmTemplate("pfrozen", "Freeze", default_value=False, help=
        "MD's Freeze: the panel stays exactly where it is (ice blue) and other cloth still collides with it.", **cb))
    props.addParmTemplate(hou.StringParmTemplate("pdeactivate", "Deactivate", 1, default_value=("active",), menu_items=("active", "all", "pattern"),
                                                 menu_labels=("Active", "Deactivate (Pattern & Sewing)", "Deactivate (Pattern Only)"), help=
        "MD's Deactivate: the panel stays where it is (grey) and other cloth passes through it; Pattern & Sewing also leaves its seams unsewn, Pattern Only keeps them.", **cb))
    ptg.append(props)
    tex = hou.FolderParmTemplate("texture", "Texture and Grainline", folder_type=hou.folderType.Simple)
    tex.addParmTemplate(hou.ToggleParmTemplate("unifiedmap", "Unified Map", default_value=True,
                                               help="One texture map over all panels (uv = pattern position); off: each panel's map starts at the corner of its own box (Garment Mesh's uv)."))
    tex.addParmTemplate(hou.ToggleParmTemplate("texrepeat", "Texture Repeat", default_value=True,
                                               help="The texture repeats over the panel; off: the uv is held to 0 - 1, so the texture shows once."))
    for name, label, n, dflt, text in (("ptexoffset", "Texture Offset", 2, (0.0, 0.0), "Moves the proppanel's texture (metres in pattern space)."),
                                       ("ptexscale", "Texture Size", 2, (1.0, 1.0), "Width and height (metres) of one repeat of the texture on the panel."),
                                       ("ptexrot", "Texture Rotation", 1, (0.0,), "Turns the panel's texture (degrees)."),
                                       ("pgrain", "Grainline Angle", 1, (0.0,), "Turns the panel's grainline (warp) from pattern y (degrees); the solver turns the fabric's weft and warp stiffness with it.")):
        tex.addParmTemplate(hou.FloatParmTemplate(name, label, n, default_value=dflt,
                                                  script_callback="import garment_fabric; garment_fabric.tex_from_parms(kwargs['node'])",
                                                  script_callback_language=hou.scriptLanguage.Python, help=text.replace("proppanel's", "Panel's")))
    ptg.append(tex)
    disp = hou.FolderParmTemplate("display2d", "Display", folder_type=hou.folderType.Simple)
    for name, label, on, text in (("showseams", "Show Sewing Lines", True, "the sewn edges in the seam's colour, joined by a dashed line"),
                                  ("showlengths", "Show Line Lengths", True, "the length (mm) of the selected or hovered segments and of what is drawn"),
                                  ("shownames", "Show Pattern Names", True, "each panel's name at its centre"),
                                  ("showgrain", "Show Grainline", False, "each panel's grainline: the warp (pattern y) through its centre"),
                                  ("showlinks", "Show Symmetry / Link Lines", True, "the outlines of linked panels (Linked Editing) in blue"),
                                  ("showmeas", "Show 2D Measurements", False, "2D Measurements: the distances (mm, purple dashed) from the pointer of the internal shape tools, and from the internal shapes, lines and points that have measurements on, to the panel's outline left, right, up and down"),
                                  ("showbuttons", "Show Button", True, "the buttons (MD: Show/Hide Button)"),
                                  ("showholes", "Show Buttonhole", True, "the buttonholes (MD: Show/Hide Buttonhole)"),
                                  ("showstitches", "Show Topstitch", True, "the topstitches' thread lines (MD: Show/Hide Topstitch)"),
                                  ("showpiping", "Show Piping", True, "the pipings and bindings (MD: Show/Hide Piping)"),
                                  ("showpucker", "Show Puckering", True, "the puckered lines and their wrinkle band"),
                                  ("showgraphic", "Show Graphic", True, "the graphics' boxes and images (MD: Show/Hide Graphic)")):
        disp.addParmTemplate(hou.ToggleParmTemplate(name, label, default_value=on, help="The pattern tool draws %s." % text))
    disp.addParmTemplate(hou.StringParmTemplate("surface2d", "2D Surface", 1, default_value=("solid",), menu_items=("solid", "translucent", "wireframe", "random"),
                                                menu_labels=("Solid", "Translucent", "Wireframe", "Random Color"),
                                                help="How the pattern tool fills the panels: one colour, see-through, outlines only, or a colour of its own per panel."))
    ptg.append(disp)
    env2 = hou.FolderParmTemplate("env2d", "Ruler, Guides and Background", folder_type=hou.folderType.Simple)
    env2.addParmTemplate(hou.ToggleParmTemplate("showruler", "Show Ruler", default_value=False, join_with_next=True,
                                                help="The pattern tool draws rulers along the bottom and left of the view (ticks in the Unit from the Ruler Origin); a drag from a ruler makes a guide line (MD: 2D Pattern Window Ruler)."))
    env2.addParmTemplate(hou.StringParmTemplate("rulerunit", "Unit", 1, default_value=("mm",), menu_items=("mm", "cm", "in"), menu_labels=("mm", "cm", "inch")))
    env2.addParmTemplate(hou.FloatParmTemplate("rulerorigin", "Ruler Origin", 2, default_value=(0.0, 0.0), help="Where the rulers count from (metres, pattern space)."))
    env2.addParmTemplate(hou.ToggleParmTemplate("showguides", "Show Guides", default_value=True, join_with_next=True,
                                                help="The guide lines (dragged from the rulers, or the menu's Add Guide): points drawn or dragged near one snap onto it."))
    env2.addParmTemplate(hou.ToggleParmTemplate("snapguides", "Snap to Guides", default_value=True))
    env2.addParmTemplate(hou.ToggleParmTemplate("bgshow", "Show Background Image", default_value=False, join_with_next=True,
                                                help="An image behind the patterns (MD: 2D Background Image), e.g. a scanned pattern to trace."))
    env2.addParmTemplate(hou.ToggleParmTemplate("bghidepatterns", "Hide Patterns", default_value=False, help="The panels' fill is not drawn, so the image shows through."))
    env2.addParmTemplate(hou.StringParmTemplate("bgimage", "Background Image", 1, string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Image))
    env2.addParmTemplate(hou.FloatParmTemplate("bgsize", "Size", 2, default_value=(1.0, 1.0), min=0.01, max=10.0, help="Width and height (metres) of the image in pattern space."))
    env2.addParmTemplate(hou.FloatParmTemplate("bgcenter", "Center", 2, default_value=(0.0, 0.0), help="Where the image's centre lies (metres)."))
    env2.addParmTemplate(hou.FloatParmTemplate("bgrotate", "Rotation", 1, default_value=(0.0,), min=-180.0, max=180.0, help="Degrees, counter-clockwise."))
    env2.addParmTemplate(hou.FloatParmTemplate("bgopacity", "Opacity", 1, default_value=(0.5,), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True))
    env2.addParmTemplate(hou.IntParmTemplate("bgres", "Resolution", 1, default_value=(160,), min=16, max=512,
                                             help="The image is drawn as this many coloured cells along its longer side."))
    ptg.append(env2)
    ptg.append(hou.StringParmTemplate("guides", "Guides", 1, is_hidden=True))   # garment_craft: the guide lines (json)
    ptg.append(hou.DataParmTemplate("pattern", "Pattern", 1, is_hidden=True))
    _finish(sub, poly, "garment_pattern", "Garment Pattern", ptg, state="garment_pattern_edit", inputs=0, min_inputs=0)   # houdini/viewer_states/garment_pattern_edit.py

    # ---- Garment Sew
    sub = geo.createNode("subnet", "garment_sew")
    sew = _wrangle(sub, "sew", sub.indirectInputs()[0], "detail", VEX_SEW)
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.FloatParmTemplate("edgelen", "Edge Length", 1, default_value=(0.03,), min=0.002, max=0.2,
                                     help="Target spacing of points along the edges of panels without their own Particle Distance (Garment Pattern). Both edges of a seam get ceil(longer length / the finer spacing of the two panels) segments."))
    ptg.append(hou.ButtonParmTemplate(
        "pick", "Pick Seams in Viewport", script_callback="import garment_tools; garment_tools.pick_seams(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the seam picking tool: click the first edge of a seam, then the edge to sew it to. Each pair is added to Seams."))
    ptg.append(_drape_button())
    ptg.append(hou.ButtonParmTemplate(
        "drapeflat", "Drape from Flat Panels", script_callback="import garment_tools; garment_tools.drape(kwargs['node'], restart=True)",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the garment again from the flat panels placed around the body. Use it when the garment is tangled."))
    ptg.append(hou.ButtonParmTemplate(
        "shape", "Shape Garment in Viewport", script_callback="import garment_tools; garment_tools.shape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the drag tool of the Garment Sim node made from this pattern: press on the cloth in the garment view and drag. The same as Drag Cloth in Viewport on that node."))
    seams = hou.FolderParmTemplate("seams", "Seams", folder_type=hou.folderType.MultiparmBlock)
    seams.addParmTemplate(hou.StringParmTemplate("panela#", "Panel A", 1, help="Name of the panel that owns edge A."))
    seams.addParmTemplate(hou.FloatParmTemplate("posa#", "Position A", 2, default_value=(0, 0), min=0, max=1,
                                                help="Position inside panel A's bounding box (0..1, 0..1). The nearest edge is sewn; put it near one end of the edge, the same end as on B."))
    seams.addParmTemplate(hou.StringParmTemplate("panelb#", "Panel B", 1))
    seams.addParmTemplate(hou.FloatParmTemplate("posb#", "Position B", 2, default_value=(0, 0), min=0, max=1))
    seams.addParmTemplate(hou.IntParmTemplate("edgea#", "Edge A", 1, default_value=(-1,), min=-1,
                                              help="Id of edge A in a Garment Pattern node (-1: find the edge by Panel and Position). With ids the seam stays on its edges when the outline is edited."))
    seams.addParmTemplate(hou.IntParmTemplate("edgeb#", "Edge B", 1, default_value=(-1,), min=-1))
    seams.addParmTemplate(hou.ToggleParmTemplate("flip#", "Reverse", default_value=False,
                                                 help="With edge ids: sew edge B in the opposite direction (Reverse Sewing)."))
    seams.addParmTemplate(hou.FloatParmTemplate("rangea#", "Range A", 2, default_value=(0.0, 1.0), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True,
                                                help="The stretch of edge A that is sewn: start and end as fractions of its length from its start (0, 1: the whole edge, "
                                                     "MD's Segment Sewing; less: Free Sewing).  Seams on one edge must not overlap (1:N Sewing: several seams on one edge)."))
    seams.addParmTemplate(hou.FloatParmTemplate("rangeb#", "Range B", 2, default_value=(0.0, 1.0), min=0.0, max=1.0, min_is_strict=True, max_is_strict=True))
    seams.addParmTemplate(hou.StringParmTemplate("sname#", "Name", 1, help="The seam's name (MD: Seamline Property > Name)."))
    seams.addParmTemplate(hou.ToggleParmTemplate("turned#", "Turned", default_value=False,
                                                 help="MD's Sewing Line Type Turned: the two panels are folded onto each other back to back, two plies lying flat "
                                                      "(Fold Angle 360 at a fixed strength); Fold Angle and Fold Strength are not used."))
    seams.addParmTemplate(hou.FloatParmTemplate("foldangle#", "Fold Angle", 1, default_value=(180.0,), min=0.0, max=360.0, min_is_strict=True, max_is_strict=True,
                                                disable_when="{ turned# == 1 }",
                                                help="Angle (degrees) between the two panels at the seam that the solver folds them toward: 180 flat, toward 0 "
                                                     "folded to the front of the pattern (the side seen in the 2D window), toward 360 to its back (MD: Fold Angle)."))
    seams.addParmTemplate(hou.FloatParmTemplate("foldstrength#", "Fold Strength", 1, default_value=(0.0,), min=0.0, max=100.0,
                                                disable_when="{ turned# == 1 }",
                                                help="How hard the seam is folded to Fold Angle: a spring of this many N/m on the first row of points of each side "
                                                     "(0: no fold force, the seam lies as the cloth falls)."))
    seams.addParmTemplate(hou.IntParmTemplate("tensiontype#", "Tension Type", 1, default_value=(0,), menu_items=("0", "1"), menu_labels=("Ease", "Stretch"),
                                              help="MD's Tension: Ease measures the sewn line by its longer side (a little allowance, softer), Stretch by its shorter side (precise, tighter)."))
    seams.addParmTemplate(hou.FloatParmTemplate("tension#", "Tension Strength", 1, default_value=(0.0,), min=0.0, max=1000.0,
                                                help="Stiffness (N/m) of springs along the sewn line on both sides, at Ratio times its length (Tension Type). 0: off."))
    seams.addParmTemplate(hou.FloatParmTemplate("ratio#", "Tension Ratio", 1, default_value=(1.0,), min=0.5, max=1.5,
                                                help="Length of the sewn line the tension springs pull it to, as a part of its pattern length (below 1 gathers it)."))
    seams.addParmTemplate(hou.IntParmTemplate("sublayer#", "Sublayer", 1, default_value=(0,), menu_items=("0", "1", "2"), menu_labels=("None", "Back", "Front"),
                                              help="Which side of panel A the half of panel B is sewn onto, two collision thicknesses away (MD: Sublayer Back / Front); None: edge to edge."))
    seams.addParmTemplate(hou.ToggleParmTemplate("hidden#", "Hide Sewing", default_value=False,
                                                 help="The seam is not drawn by the tools (MD: Hide Sewing); it is still sewn."))
    seams.addParmTemplate(hou.ToggleParmTemplate("pressed#", "Pressed", default_value=False,
                                                 help="MD's Press: the seam is Turned and pressed flat, its fold spring garment_link.PRESS_K times a Turned seam's."))
    seams.addParmTemplate(hou.IntParmTemplate("mngroup#", "M:N Group", 1, default_value=(0,), min=0, max=100,
                                              help="The seams made by one M:N Segment / Free Sewing or Pleats Sewing share a number (0: none); Edit Sewing selects them as one."))
    seams.addParmTemplate(hou.ToggleParmTemplate("share#", "Shares Stretch", default_value=False,
                                                 help="A side may lie exactly on the stretch of a seam above it and is then sewn to that seam's points (MD's Layer Clone sews its copy onto the panel's sewn outline; garment_layer)."))
    seams.addParmTemplate(hou.ToggleParmTemplate("inactive#", "Inactive", default_value=False,
                                                 help="MD's Deactivate Sewing Lines: the seam is kept (drawn white) but not sewn; off sews it again at once (garment_layer)."))
    seams.addParmTemplate(hou.IntParmTemplate("zipper#", "Zipper", 1, default_value=(0,), min=0, max=1000,
                                              help="The seam is a piece of zipper with this id (0: a seam; garment_zipper): Garment Sim's zipper slider opens and closes its pairs."))
    seams.addParmTemplate(hou.IntParmTemplate("zipseg#", "Zipper Piece", 1, default_value=(0,), min=0, max=10000,
                                              help="2 x the order of this piece along its zipper (from its bottom), + 1 when the piece runs against its edge."))
    ptg.append(seams)
    _finish(sub, sew, "garment_sew", "Garment Sew", ptg, state="garment_sew_pick", messages="sew")   # houdini/viewer_states/garment_sew_pick.py

    # ---- Garment Mesh
    sub = geo.createNode("subnet", "garment_mesh")
    rs = _wrangle(sub, "resample_edges", sub.indirectInputs()[0], "detail", VEX_RESAMPLE)
    bb = sub.createNode("block_begin", "foreach_panel_begin"); bb.setInput(0, rs)
    be = sub.createNode("block_end", "foreach_panel_end")
    bb.parm("method").set("piece"); bb.parm("blockpath").set("../" + be.name())
    fuse = sub.createNode("fuse::2.0", "fuse_corners"); fuse.setInput(0, bb)
    pp = sub.createNode("planarpatchfromcurves", "patch"); pp.setInput(0, fuse)
    pp.parm("plane").set("xy"); pp.parm("doresample").set(0); pp.parm("edgelen").setExpression('prim("../%s", 0, "spacing", 0)' % fuse.name())   # the panel's own
    pp.parm("dogroup").set(1); pp.parm("seamgroup").set('`prims("../%s", 0, "panel")`_e' % fuse.name())
    pp.parm("dopatchname").set(1); pp.parm("patchname").set('`prims("../%s", 0, "panel")`' % fuse.name())
    holes = _wrangle(sub, "cut_holes", pp, "primitive", VEX_HOLES, inputs=(fuse,))
    be.setInput(0, holes)
    be.parm("itermethod").set("pieces"); be.parm("method").set("merge"); be.parm("class").set("primitive")
    be.parm("useattrib").set(1); be.parm("attrib").set("panel")
    be.parm("blockpath").set("../" + bb.name()); be.parm("templatepath").set("../" + bb.name())
    sg = _wrangle(sub, "seam_groups", be, "detail", VEX_SEAM_GROUPS, inputs=(rs,))
    tag = _wrangle(sub, "pattern_coords", sg, "point", 'v@pattern = @P;\nv@uv = set(@P.x, @P.y, 0);\n'
                   '// the panel\'s collision thickness a side (Garment Pattern; 0: Garment Sim\'s) for the solver\n'
                   '// (set by class: the patches carry a primitive cthick, which f@cthick would bind to and not write)\n'
                   'int pr = findattribval(1, "prim", "panel", s@patch);\naddpointattrib(0, "cthick", 0.0);\n'
                   'setpointattrib(0, "cthick", @ptnum, pr >= 0 ? prim(1, "cthick", pr) : 0.0);\n'
                   '// and its fabric (Garment Sim\'s Fabric List) for the solver\n'
                   'addpointattrib(0, "fabric", "Default_Fabric");\n'
                   'string fab = pr >= 0 ? prim(1, "fabric", pr) : "";\n'
                   'setpointattrib(0, "fabric", @ptnum, fab == "" ? "Default_Fabric" : fab);', inputs=(rs,))
    flat = _wrangle(sub, "panel_on_prims", tag, "primitive", 's@panel = point(0, "patch", primpoint(0, @primnum, 0));')
    show = sub.createNode("python", "fabric_display"); show.setInput(0, flat)   # Edit Texture uv, Strengthen / Bond / Taping colours
    show.parm("python").set("import garment_fabric\ngarment_fabric.cook_mesh(hou.pwd())\n")
    flip = sub.createNode("reverse", "flip_normal"); flip.setInput(0, show)    # Flip Normal: those panels wound the other way
    flip.parm("group").set("@flipnormal=1")
    flat = flip
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.FloatParmTemplate(
        "edgelen", "Edge Length", 1, default_value=(0.03,), min=0.002, max=0.2,
        default_expression=('if(hasdetailattrib(opinputpath(".", 0), "edgelen"), detail(opinputpath(".", 0), "edgelen", 0), 0.03)',),
        default_expression_language=(hou.scriptLanguage.Hscript,),
        help="Triangle size inside the panels without their own Particle Distance (Garment Pattern: each panel is meshed at its own). Follows Garment Sew's Edge Length unless you overwrite it."))
    ptg.append(_drape_button())
    _finish(sub, flat, "garment_mesh", "Garment Mesh", ptg)

    # ---- Garment Sim (inputs: Garment Mesh's panels placed around the body, body): the cloth solver drapes it
    sub = geo.createNode("subnet", "garment_sim")
    ins = sub.indirectInputs()
    garments = sub.createNode("python", "garments"); garments.setInput(0, ins[0]); garments.setInput(1, ins[2])   # the third input's garments in one model
    garments.parm("python").set("import garment_layer\ngarment_layer.cook_garments(hou.pwd())\n")
    subd = sub.createNode("python", "subdivide"); subd.setInput(0, garments)   # Select Mesh > Subdivide (garment_pin.cook_subdivide)
    subd.parm("python").set("import garment_pin\ngarment_pin.cook_subdivide(hou.pwd())\n")
    tri = _wrangle(sub, "cloth_triangles", subd, "primitive", VEX_TRIANGLES)   # unwelded panels: 'pattern' stays on the points
    div = sub.createNode("divide", "body_triangulate"); div.setInput(0, ins[1])
    body = _wrangle(sub, "body_triangles", div, "primitive", VEX_TRIANGLES)
    pin = sub.createNode("python", "props_in"); pin.setInput(0, ins[3])   # the fourth input: other avatars and props (may be empty)
    pin.parm("python").set("import garment_layer\ngarment_layer.cook_props_in(hou.pwd())\n")
    pdiv = sub.createNode("divide", "prop_triangulate"); pdiv.setInput(0, pin)
    props_ = _wrangle(sub, "prop_triangles", pdiv, "primitive", VEX_TRIANGLES)
    last = sub.createNode("python", "last_shape"); last.setInput(0, tri); last.setInput(1, body); last.setInput(2, props_)   # cooks when panels, body or props change
    last.parm("python").set("import garment_shape\ngarment_shape.last(hou.pwd())\n")
    flat = _wrangle(sub, "last_in_pattern_space", last, "point", "v@P3 = @P; @P = v@pattern;")
    start = _wrangle(sub, "start_from_last", tri, "point", VEX_RESUME, inputs=(flat,))   # a changed mesh lies on the last shape
    py = sub.createNode("python", "from_solver"); py.setInput(0, start); py.setInput(1, body)
    py.parm("python").set("import garment_shape\ngarment_shape.cook(hou.pwd())\n")
    solved = py
    # Animation Mode (garment_anim): the recorded cache of this frame in place of the solver's shape
    py = sub.createNode("python", "anim_play"); py.setInput(0, solved)
    py.parm("python").set("import garment_anim\ngarment_anim.cook_play(hou.pwd())\n")
    trim = sub.createNode("python", "trim_3d"); trim.setInput(0, py)   # output 1: buttons, buttonholes, topstitches on the cloth
    trim.parm("python").set("import garment_trim\ngarment_trim.cook3d(hou.pwd())\n")
    meas = sub.createNode("python", "measure_3d"); meas.setInput(0, py)   # output 2: 3D garment measures on the cloth
    meas.parm("python").set("import garment_measure\ngarment_measure.cook_measures(hou.pwd())\n")
    # Garment Fit (garment_fit): the signed distance to the skin and its normal for the pressure, then the maps or Show
    # 3D Color as Cd; output 0 is the solver's shape as it is while neither is on
    fbody = _wrangle(sub, "fit_body", py, "point", VEX_FIT_BODY, inputs=(body,))
    fmap = sub.createNode("python", "fit_map"); fmap.setInput(0, fbody)
    fmap.parm("python").set("import garment_fit\ngarment_fit.cook(hou.pwd())\n")
    fout = sub.createNode("switch", "fit_on"); fout.setInput(0, py); fout.setInput(1, fmap)
    fout.parm("input").setExpression('ch("../fitmap") != 0 || ch("../show3dcolor") != 0 || ch("../showbondskive") == 0')
    mout = sub.createNode("python", "materials_out"); mout.setInput(0, fout)   # output 0: the fabrics' materials (garment_material), Opacity 0 hidden
    mout.parm("python").set("import garment_material\ngarment_material.cook_sim_out(hou.pwd())\n")
    wind = sub.createNode("python", "wind_view")                   # output 3: the Wind Controllers as arrows
    wind.parm("python").set("import garment_wind\ngarment_wind.cook_view(hou.pwd())\n")
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.ButtonParmTemplate(
        "simulate", "Simulate", script_callback="import garment_shape; garment_shape.start(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the cloth solver for this garment (a few seconds). It then runs while you work: new seams pull together, pattern edits and other Edge Lengths show on the garment at once. It sleeps while the cloth rests."))
    ptg.append(hou.ButtonParmTemplate(
        "restart", "Simulate from Flat Panels", script_callback="import garment_shape; garment_shape.start(kwargs['node'], flat=True)",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the garment again from the flat panels as they are placed around the body. Use it when the garment is tangled."))
    ptg.append(hou.ButtonParmTemplate(
        "stopsim", "Stop", script_callback="import garment_shape; garment_shape.session(kwargs['node']) and garment_shape.stop()",
        script_callback_language=hou.scriptLanguage.Python, help="Ends the cloth solver. The shape stays in this node."))
    ptg.append(hou.ButtonParmTemplate(
        "reset3d", "Reset 3D Arrangement (All)", script_callback="import garment_shape; garment_shape.reset(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="The garment goes back to its arrangement (the first input, as before simulation), at rest. A running simulation goes on from there; the selected panels alone: the arrangement tool's right mouse button menu."))
    ptg.append(hou.ButtonParmTemplate(
        "shape", "Drag Cloth in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python, join_with_next=True,
        help="Starts the cloth solver (if it is not running) and enters the 3D tool: press on the cloth in the garment view and drag (Quick / Advanced Pinch below)."))
    ptg.append(hou.ButtonParmTemplate(
        "selectmove", "Select/Move in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'], simulate=False)",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the 3D tool as the simulation is (MD: Select/Move). Simulation off: click a panel (Shift: more) and drag the gizmo to move or turn it; "
             "the move is stored in Garment Arrange (Direct Positioning) and in the kept shape, one undo step. Simulation on: drag the cloth. "
             "Keys: Q / W / E Divided Gizmo select / move / rotate, + / - / = gizmo size, Space simulate on / off. Right mouse button: menu."))
    pinch = hou.FolderParmTemplate("pinch", "Pinch", folder_type=hou.folderType.Simple)
    pinch.addParmTemplate(hou.StringParmTemplate("pinchmode", "Pinch", 1, default_value=("advanced",), menu_items=("quick", "advanced"),
                                                 menu_labels=("Quick Pinch", "Advanced Pinch"), help=
                                                 "Quick Pinch pulls the one point nearest the pointer. Advanced Pinch pulls the points within Grab Radius with a soft selection: Falloff, Strength, Distance, Selected Panels Only."))
    pinch.addParmTemplate(hou.FloatParmTemplate("grabradius", "Grab Radius", 1, default_value=(0.05,), min=0.005, max=0.5, disable_when='{ pinchmode == "quick" }',
                                                help="Advanced Pinch: the points within this distance (metres) of the pressed point are pulled; the weight falls off to 0 at this distance."))
    pinch.addParmTemplate(hou.StringParmTemplate("falloff", "Falloff", 1, default_value=("smooth",), menu_items=("smooth", "linear", "bell", "constant"),
                                                 menu_labels=("Smooth", "Linear", "Bell", "Constant"), disable_when='{ pinchmode == "quick" }',
                                                 help="How the weight falls off with the distance d / Grab Radius = t: Smooth 1 - (3t² - 2t³), Linear 1 - t, Bell exp(-t² / (2 x 0.35²)), Constant 1."))
    pinch.addParmTemplate(hou.FloatParmTemplate("pinchstrength", "Strength", 1, default_value=(1.0,), min=0.01, max=1.0, min_is_strict=True, max_is_strict=True,
                                                disable_when='{ pinchmode == "quick" }',
                                                help="Weight at the pressed point (the falloff multiplies it). A point of weight 1 follows the pointer exactly; one of weight w moves w times as far and stays simulated, pulled as hard as w."))
    pinch.addParmTemplate(hou.StringParmTemplate("pinchdist", "Distance", 1, default_value=("surface",), menu_items=("surface", "straight"),
                                                 menu_labels=("Along the Surface", "Straight"), disable_when='{ pinchmode == "quick" }',
                                                 help="Along the Surface: measured along the cloth (across seams), so a layer or panel that lies near but is not joined there is not pulled. Straight: the distance in space."))
    pinch.addParmTemplate(hou.ToggleParmTemplate("pinchselectedonly", "Selected Panels Only", default_value=False, disable_when='{ pinchmode == "quick" }',
                                                 help="Pull only points of the selected panels (the pressed panel when none is selected); the panels sewn to them and other layers stay simulated."))
    pinch.addParmTemplate(hou.ToggleParmTemplate("pinchsym", "Symmetric Pinch", default_value=False,
                                                 help="Ctrl+Q. Dragging a panel that has a symmetric partner (Garment Pattern: Linked Editing, Symmetric) drags the partner's matching place too, mirrored."))
    D_ = garment_link.SETTINGS
    pinch.addParmTemplate(hou.ToggleParmTemplate("pinchoverride", "Pinching Simulation Override", default_value=bool(D_["pinchoverride"]),
                                                 help="While points are pinched (or brush-pinched) the solver uses the values below instead of Air Damping, gravity and friction; they come back when the cloth is let go (MD: Pinching Simulation Override)."))
    pinch.addParmTemplate(hou.FloatParmTemplate("pinchairdamping", "Pinch Air Damping", 1, default_value=(D_["pinchairdamping"],), min=0.0, max=50.0,
                                                disable_when="{ pinchoverride == 0 }", help="Air Damping (1/s) while pinching: higher, the cloth follows the pointer without swinging."))
    pinch.addParmTemplate(hou.FloatParmTemplate("pinchgravity", "Pinch Gravity Scale", 1, default_value=(D_["pinchgravity"],), min=0.0, max=1.0,
                                                disable_when="{ pinchoverride == 0 }", help="Gravity times this while pinching (0: the cloth floats where it is pulled)."))
    pinch.addParmTemplate(hou.FloatParmTemplate("pinchfriction", "Pinch Friction Scale", 1, default_value=(D_["pinchfriction"],), min=0.0, max=2.0,
                                                disable_when="{ pinchoverride == 0 }", help="Avatar and cloth friction times this while pinching (0: it slides freely over the body)."))
    ptg.append(pinch)
    gizmo = hou.FolderParmTemplate("gizmo", "Gizmo", folder_type=hou.folderType.Simple)
    gizmo.addParmTemplate(hou.StringParmTemplate("gizmomode", "Gizmo", 1, default_value=("unified",), menu_items=("unified", "divided"),
                                                 menu_labels=("Unified Gizmo", "Divided Gizmo"),
                                                 help="Unified: arrows (move along an axis), squares (move in a plane) and rings (turn) together. Divided: one kind at a time, Divided Tool (Q / W / E)."))
    gizmo.addParmTemplate(hou.StringParmTemplate("gizmotool", "Divided Tool", 1, default_value=("move",), menu_items=("select", "move", "rotate"),
                                                 menu_labels=("Select (Q)", "Move (W)", "Rotate (E)"), disable_when='{ gizmomode == "unified" }'))
    gizmo.addParmTemplate(hou.StringParmTemplate("gizmoaxis", "Gizmo Axis", 1, default_value=("world",), menu_items=("local", "world", "screen"),
                                                 menu_labels=("Local", "World", "Screen"),
                                                 help="Local: the selected panel's own pattern x, y and outer side. World: X, Y, Z. Screen: the view's right, up and depth."))
    gizmo.addParmTemplate(hou.FloatParmTemplate("gizmoscale", "Gizmo Scale", 1, default_value=(1.0,), min=0.2, max=5.0,
                                                help="Size of the gizmo on the screen (1: 100 pixels arrows). Keys + / - / =."))
    ptg.append(gizmo)
    edit3d = hou.FolderParmTemplate("edit3d", "3D Garment Editing", folder_type=hou.folderType.Simple)
    edit3d.addParmTemplate(hou.FloatParmTemplate("arrowstep3d", "Arrow Key Step", 1, default_value=(0.005,), min=0.0001, max=0.1,
                                                 help="How far (metres) the arrow keys move the selected panels in the 3D tool: Left / Right along X, Up / Down along Y, Ctrl+Up / Down along Z; Shift ten times as far (MD: Move with Arrow Keys)."))
    edit3d.addParmTemplate(hou.FloatParmTemplate("pasteoffset", "Paste Offset", 3, default_value=(0.05, 0.0, 0.0),
                                                 help="Ctrl+V puts the copied panels this far (metres) from where they were copied; Ctrl+R (Paste Symmetrically) mirrors them in the avatar's plane of symmetry (the middle of its box in X) instead."))
    edit3d.addParmTemplate(hou.FloatParmTemplate("superoffset", "Superimpose Offset", 1, default_value=(0.01,), min=0.0, max=0.1,
                                                 help="Superimpose Over / Under: the panel is laid this far (metres) outside / inside the panel it is sewn to."))
    edit3d.addParmTemplate(hou.ToggleParmTemplate("smartarrange", "Smart Arrangement", default_value=False,
                                                  help="A panel sewn in the 3D tool (the second edge picked) is placed at once at that seam, continuing the surface of the panel it is sewn to (MD: Smart Arrangement; the 3D tool's menu does it for the panel under the pointer)."))
    edit3d.addParmTemplate(hou.StringParmTemplate("tapestretch", "Taping Stretch", 1, default_value=("normal",), menu_items=("weak", "normal", "strong"),
                                                  menu_labels=("Weak", "Normal", "Strong"), help="Seam Taping: how much stiffer against stretching the taped cloth is (3, 10, 30 times)."))
    edit3d.addParmTemplate(hou.StringParmTemplate("tapebending", "Taping Bending", 1, default_value=("none",), menu_items=("none", "weak", "normal", "strong"),
                                                  menu_labels=("None", "Weak", "Normal", "Strong"), help="Seam Taping: bending stiffer by 1, 2, 5, 10 times."))
    edit3d.addParmTemplate(hou.StringParmTemplate("tapeext", "Taping Extension", 1, default_value=("none",), menu_items=("none", "to_outline", "to_tape"),
                                                  menu_labels=("None", "To Outline", "To Tape"), help="An internal line's tape carried on along its ends to the outline, or to the next tape."))
    edit3d.addParmTemplate(hou.FloatParmTemplate("tapewidth", "Taping Width", 1, default_value=(0.01,), min=0.001, max=0.05, help="Width (metres) of the tape."))
    edit3d.addParmTemplate(hou.StringParmTemplate("bondpreset", "Bond Preset", 1, default_value=("Cotton",), menu_items=("Cotton", "Silk", "Linen", "Canvas", "Leather", "Stiff"),
                                                  help="Bond: the fusible laid on the whole panel or inside a closed internal shape (stretch, bending and density of garment_fabric.BOND_PRESETS)."))
    edit3d.addParmTemplate(hou.FloatParmTemplate("layeroffset", "Layer Clone Offset", 1, default_value=(0.005,), min=0.0, max=0.05,
                                                 help="Layer Clone (Over / Under): the copy is laid this far (metres) outside / inside its panel."))
    edit3d.addParmTemplate(hou.FloatParmTemplate("foldangle3d", "Fold Arrangement Angle", 1, default_value=(90.0,), min=-180.0, max=180.0,
                                                 help="Fold Arrangement without dragging: the angle (degrees) the menu's Fold Arrangement turns the picked internal line's side by, toward the front."))
    ptg.append(edit3d)
    D = garment_link.SETTINGS
    simf = hou.FolderParmTemplate("simulation", "Simulation Properties", folder_type=hou.folderType.Simple)
    simf.addParmTemplate(hou.StringParmTemplate(
        "preset", "Preset", 1, default_value=("normal",), menu_items=tuple(garment_link.PRESETS), menu_labels=("Normal", "Animation (Stable)", "Fitting (Accurate Fabric)"),
        script_callback="import garment_shape; garment_shape.apply_preset(kwargs['node'])", script_callback_language=hou.scriptLanguage.Python,
        help="Sets Time Step, Substeps, Iterations, CG Iterations, Nonlinear and Air Damping. Normal: the default. Animation: twice the substeps and a little damping, stable on a moving avatar. Fitting: more iterations and damping, the garment settles accurately on the body."))
    simf.addParmTemplate(hou.FloatParmTemplate("timestep", "Time Step", 1, default_value=(D["timestep"],), min=0.001, max=0.1,
                                               help="Simulated seconds a frame (MD: Time Step). The solver shows 60 frames a second."))
    simf.addParmTemplate(hou.IntParmTemplate("substeps", "Simulations Per Frame", 1, default_value=(D["substeps"],), min=1, max=50,
                                             help="Substeps a frame: more is stabler and slower."))
    simf.addParmTemplate(hou.IntParmTemplate("iterations", "Nonlinear Iterations", 1, default_value=(D["iterations"],), min=1, max=50,
                                             disable_when="{ nonlinear == 0 }", help="Newton iterations a substep (Nonlinear Simulation)."))
    simf.addParmTemplate(hou.IntParmTemplate("cgiterations", "CG Iterations", 1, default_value=(D["cgiterations"],), min=1, max=100,
                                             help="Conjugate gradient iterations a solve (MD: CG Finish Condition, iteration count)."))
    simf.addParmTemplate(hou.ToggleParmTemplate("nonlinear", "Nonlinear Simulation", default_value=bool(D["nonlinear"]),
                                                help="Solve each substep with Nonlinear Iterations; off: one linear solve a substep."))
    simf.addParmTemplate(hou.FloatParmTemplate("airdamping", "Air Damping", 1, default_value=(D["airdamping"],), min=0.0, max=20.0,
                                               help="The cloth's velocity falls by e^-damping a second (0: none)."))
    simf.addParmTemplate(hou.ToggleParmTemplate("nonlinearcomplete", "Complete Nonlinear Simulation", default_value=bool(D["nonlinearcomplete"]),
                                                help="MD's Complete (nonlinear) simulation: twice the Nonlinear and CG Iterations (at least 8 and 30) and a stretch stiffness that grows with the strain (1 + 2 x %g x strain), so stretched cloth locks up as woven fabric does instead of stretching on linearly." % garment_link.NL_GAIN))
    simf.addParmTemplate(hou.FloatParmTemplate("velcrocapture", "Hook & Loop Capture", 1, default_value=(D["velcrocapture"],), min=0.0005, max=0.05,
                                               help="A hook point (Garment Pattern: Hook & Loop, Hook) takes hold of a loop point of another pattern that comes this near (metres)."))
    simf.addParmTemplate(hou.FloatParmTemplate("velcrobreak", "Hook & Loop Break", 1, default_value=(D["velcrobreak"],), min=0.002, max=0.5,
                                               help="A hook pulled further than this (metres) from its loop lets go; it can take hold again when they meet."))
    simf.addParmTemplate(hou.FloatParmTemplate("velcrostiffness", "Hook & Loop Strength", 1, default_value=(D["velcrostiffness"],), min=10.0, max=20000.0,
                                               help="Stiffness (N/m) of each hold."))
    simf.addParmTemplate(hou.FloatParmTemplate("gravity", "Gravity", 1, default_value=(D["gravity"],), min=-20.0, max=0.0,
                                               help="Acceleration (m/s², along Y) of gravity."))
    simf.addParmTemplate(hou.ToggleParmTemplate("avatarcollide", "Avatar-Cloth Collision", default_value=bool(D["avatarcollide"]),
                                                help="The cloth collides with the body (the second input). Off: it falls through."))
    simf.addParmTemplate(hou.FloatParmTemplate("avatarthickness", "Avatar Collision Thickness", 1, default_value=(D["avatarthickness"],), min=0.0, max=0.1,
                                               disable_when="{ avatarcollide == 0 }",
                                               help="How far (metres, 0 - 0.1) the cloth keeps off the body on top of the Skin Offset (MD: the avatar's Collision Thickness)."))
    simf.addParmTemplate(hou.ToggleParmTemplate("selfcollide", "Cloth Against Cloth", default_value=bool(D["selfcollide"]),
                                                help="Collisions of the cloth with itself, for layered garments: each point keeps its panel's Collision Thickness (a side) from the other layers. Sewn points are not collided with each other."))
    simf.addParmTemplate(hou.FloatParmTemplate("skinoffset", "Skin Offset", 1, default_value=(D["skinoffset"],), min=0.0, max=0.1,
                                               help="The distance (metres) the cloth keeps from the body and the ground. Marvelous Designer's default is 3 mm."))
    simf.addParmTemplate(hou.FloatParmTemplate("staticfriction", "Avatar Static Friction", 1, default_value=(D["staticfriction"],), min=0.0, max=2.0,
                                               help="Friction of cloth resting on the body or the ground (it sticks while the pull along the surface is below this times the pressure)."))
    simf.addParmTemplate(hou.FloatParmTemplate("kineticfriction", "Avatar Kinetic Friction", 1, default_value=(D["kineticfriction"],), min=0.0, max=2.0,
                                               help="Friction of cloth sliding on the body or the ground (faster than 1 cm/s). Both are mixed with the fabric's Friction."))
    simf.addParmTemplate(hou.ToggleParmTemplate("ground", "Ground", default_value=bool(D["ground"]), join_with_next=True,
                                                help="The cloth collides with a ground plane at Ground Height."))
    simf.addParmTemplate(hou.FloatParmTemplate("groundheight", "Ground Height", 1, default_value=(D["groundheight"],), min=-1.0, max=1.0,
                                               disable_when="{ ground == 0 }", help="Height (metres) of the ground plane."))
    ptg.append(simf)
    colf = hou.FolderParmTemplate("colliderfolder", "Colliders", folder_type=hou.folderType.Simple)
    colf.addParmTemplate(hou.LabelParmTemplate("colliderhelp", "Colliders", column_labels=(
        "The fourth input: other avatars and props, one collider per prim string 'collider' (Garment Avatar sets it), else per 'name'. Not listed: active, thickness 0.",)))
    cols = hou.FolderParmTemplate("colliders", "Colliders", folder_type=hou.folderType.MultiparmBlock)
    cols.addParmTemplate(hou.StringParmTemplate("colname#", "Name", 1, menu_type=hou.menuType.StringReplace,
                                                item_generator_script="import garment_layer\nreturn [x for n in garment_layer.collider_names(kwargs['node']) for x in (n, n)]",
                                                item_generator_script_language=hou.scriptLanguage.Python, help="The collider's 'collider' (or 'name') value in the fourth input."))
    cols.addParmTemplate(hou.ToggleParmTemplate("colactive#", "Active", default_value=True, help="Off: the cloth passes through it (MD: Deactivate Avatar / prop)."))
    cols.addParmTemplate(hou.FloatParmTemplate("colthick#", "Collision Thickness", 1, default_value=(0.0,), min=0.0, max=0.1, min_is_strict=True, max_is_strict=True,
                                               help="How far (metres, 0 - 0.1) the cloth keeps off it on top of the Skin Offset."))
    colf.addParmTemplate(cols)
    ptg.append(colf)
    fab = hou.FolderParmTemplate("fabric", "Default Fabric", folder_type=hou.folderType.Simple)
    fab.addParmTemplate(hou.ButtonParmTemplate(
        "resetfabric", "Reset Default Fabric", script_callback="import garment_shape; garment_shape.reset_fabric(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python, help="Every value of this folder goes back to its default (MD: Fabric List, Default_Fabric, Reset)."))
    fab.addParmTemplate(hou.FloatParmTemplate("density", "Density", 1, default_value=(D["density"],), min=10.0, max=1000.0,
                                              help="Mass of the fabric (g/m²)."))
    fab.addParmTemplate(hou.FloatParmTemplate("stretchweft", "Stretch-Weft", 1, default_value=(D["stretchweft"],), min=1.0, max=10000.0,
                                              help="Stiffness (N/m) against stretching along pattern x."))
    fab.addParmTemplate(hou.FloatParmTemplate("stretchwarp", "Stretch-Warp", 1, default_value=(D["stretchwarp"],), min=1.0, max=10000.0,
                                              help="Stiffness (N/m) against stretching along pattern y."))
    fab.addParmTemplate(hou.FloatParmTemplate("shear", "Shear", 1, default_value=(D["shear"],), min=0.1, max=10000.0,
                                              help="Stiffness (N/m) against shearing."))
    fab.addParmTemplate(hou.FloatParmTemplate("bendweft", "Bending-Weft", 1, default_value=(D["bendweft"],), min=0.0, max=0.01,
                                              help="Stiffness against bending across pattern x."))
    fab.addParmTemplate(hou.FloatParmTemplate("bendwarp", "Bending-Warp", 1, default_value=(D["bendwarp"],), min=0.0, max=0.01,
                                              help="Stiffness against bending across pattern y."))
    fab.addParmTemplate(hou.FloatParmTemplate("fabricfriction", "Friction", 1, default_value=(D["fabricfriction"],), min=0.0, max=2.0,
                                              help="The fabric's own friction: against the body and the ground it is mixed with the avatar's static and kinetic friction as the square root of the product; cloth against cloth (Cloth Against Cloth) with the other layer's Friction the same way (MD: Cloth-to-Cloth Friction): a layer on a slope steeper than that holds, a slick one slides."))
    fab.addParmTemplate(hou.FloatParmTemplate("thickness", "Collision Thickness", 1, default_value=(D["thickness"],), min=0.0, max=0.01,
                                              help="Half the distance (metres) two layers of cloth keep apart with Cloth Against Cloth, for panels without their own (Garment Pattern). Marvelous Designer's default is 1.5 mm."))
    fab.addParmTemplate(hou.FloatParmTemplate("bucklingratio", "Buckling Ratio", 1, default_value=(D["bucklingratio"],), min=0.0, max=100.0, min_is_strict=True, max_is_strict=True,
                                              help="Percent: how early the fabric buckles (0 never). Past the buckling curvature (100 - ratio % of 20 /m, a 5 cm radius) its bending stiffness falls to Buckling Stiffness."))
    fab.addParmTemplate(hou.FloatParmTemplate("bucklingstiffness", "Buckling Stiffness", 1, default_value=(D["bucklingstiffness"],), min=0.0, max=100.0, min_is_strict=True, max_is_strict=True,
                                              help="Percent of the bending stiffness left once the fabric has buckled (100: no buckling)."))
    fab.addParmTemplate(hou.FloatParmTemplate("internaldamping", "Internal Damping", 1, default_value=(D["internaldamping"],), min=0.0, max=100.0, min_is_strict=True,
                                              help="0 - 100: how fast the cloth's springy motion (bounce, jiggle of its stretch) dies down: each mesh edge a dashpot along it of damping x 0.001 s x the stretch stiffness (Rayleigh); bending and the garment's motion as a whole are not slowed (MD: Internal Damping)."))
    fab.addParmTemplate(hou.ToggleParmTemplate("detailgrouped", "Grouped Editing", default_value=True,
                                               help="The Detail sliders of weft and warp move together (MD: Grouped); off: each alone (Individual)."))
    import garment_fabric
    for key in garment_fabric.DETAIL:
        fab.addParmTemplate(hou.IntParmTemplate("d" + key, "Detail " + {"stretchweft": "Stretch-Weft", "stretchwarp": "Stretch-Warp", "shear": "Shear", "bendweft": "Bending-Weft",
                                                                         "bendwarp": "Bending-Warp", "bucklingratio": "Buckling Ratio", "bucklingstiffness": "Buckling Stiffness",
                                                                         "density": "Density", "fabricfriction": "Friction"}[key], 1,
                                                default_value=(garment_fabric.to_slider(key, D[key]),), min=0, max=99, min_is_strict=True, max_is_strict=True,
                                                script_callback="import garment_fabric; garment_fabric.detail_changed(kwargs['node'], %r)" % key,
                                                script_callback_language=hou.scriptLanguage.Python,
                                                help="MD's Detail slider 0 - 99 of this value (%s between %g and %g)." % ("log" if garment_fabric.DETAIL[key][2] else "linear", garment_fabric.DETAIL[key][0], garment_fabric.DETAIL[key][1])))
    ptg.append(fab)
    flist = hou.FolderParmTemplate("fabriclist", "Fabric List", folder_type=hou.folderType.Simple)
    flist.addParmTemplate(hou.ButtonParmTemplate(
        "addfabric", "Add Fabric", script_callback="import garment_shape; garment_shape.add_fabric(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Adds a fabric with Default_Fabric's values (MD: Fabric List, Add). A panel takes a fabric by name: Garment Pattern > Panel Simulation Properties > Fabric, or Properties... in the tools' right mouse button menus."))
    rows = hou.FolderParmTemplate("fabrics", "Fabrics", folder_type=hou.folderType.MultiparmBlock)
    rows.addParmTemplate(hou.StringParmTemplate("fname#", "Name", 1, help="The fabric's name, as the panels name it. Default_Fabric is the Default Fabric folder above."))
    rows.addParmTemplate(hou.ButtonParmTemplate(
        "freset#", "Reset", join_with_next=True,
        script_callback="import garment_shape; garment_shape.reset_fabric_entry(kwargs['node'], int(kwargs['script_multiparm_index']))",
        script_callback_language=hou.scriptLanguage.Python, help="This fabric's values back to the defaults; its name stays (MD: Fabric List, Reset)."))
    rows.addParmTemplate(hou.ButtonParmTemplate(
        "fdelete#", "Delete",
        script_callback="import garment_fabric; garment_fabric.delete_dialog(kwargs['node'], kwargs['node'].evalParm('fname%s' % kwargs['script_multiparm_index']))",
        script_callback_language=hou.scriptLanguage.Python, help="Deletes this fabric (refused while panels use it: apply another fabric to them first; MD: Fabric List, Delete)."))
    rows.addParmTemplate(hou.ButtonParmTemplate(
        "fcopy#", "Copy", join_with_next=True,
        script_callback="import garment_fabric; garment_fabric.copy_fabric(kwargs['node'], kwargs['node'].evalParm('fname%s' % kwargs['script_multiparm_index']))",
        script_callback_language=hou.scriptLanguage.Python, help="A new fabric with this one's values (MD: Fabric List, Copy)."))
    rows.addParmTemplate(hou.ButtonParmTemplate(
        "frename#", "Rename...",
        script_callback="import garment_fabric; garment_fabric.rename_dialog(kwargs['node'], kwargs['node'].evalParm('fname%s' % kwargs['script_multiparm_index']))",
        script_callback_language=hou.scriptLanguage.Python, help="A new name for this fabric; the panels that use it take the new name too (MD: Fabric List, Rename)."))
    for key, label, lo, hi in (("density", "Density", 10.0, 1000.0), ("stretchweft", "Stretch-Weft", 1.0, 10000.0), ("stretchwarp", "Stretch-Warp", 1.0, 10000.0),
                               ("shear", "Shear", 0.1, 10000.0), ("bendweft", "Bending-Weft", 0.0, 0.01), ("bendwarp", "Bending-Warp", 0.0, 0.01),
                               ("fabricfriction", "Friction", 0.0, 2.0), ("thickness", "Collision Thickness", 0.0, 0.01),
                               ("bucklingratio", "Buckling Ratio", 0.0, 100.0), ("bucklingstiffness", "Buckling Stiffness", 0.0, 100.0),
                               ("internaldamping", "Internal Damping", 0.0, 100.0)):
        rows.addParmTemplate(hou.FloatParmTemplate("f%s#" % ("friction" if key == "fabricfriction" else key), label, 1, default_value=(D[key],), min=lo, max=hi,
                                                   help="As the Default Fabric folder's %s, for the panels of this fabric." % label))
    rows.addParmTemplate(hou.FloatParmTemplate("fstrainlimit#", "Strain Limit", 1, default_value=(0.0,), min=0.0, max=100.0,
                                               help="Garment Fit > Strain Limit Per Fabric: this fabric's limit (%); 0: the global one."))
    flist.addParmTemplate(hou.ButtonParmTemplate(
        "deleteunused", "Delete Unused Fabrics", script_callback="import garment_fabric; garment_fabric.delete_unused(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python, help="Deletes every fabric of the list that no panel uses (MD: Fabric List, Delete Unused)."))
    flist.addParmTemplate(rows)
    ptg.append(flist)
    disp = hou.FolderParmTemplate("display3d", "Display", folder_type=hou.folderType.Simple)
    disp.addParmTemplate(hou.ToggleParmTemplate("showstats", "Show Statistics", default_value=False,
                                                help="The 3D tool shows the garment's points, edges, triangles, patterns and seams and the solver's frames a second and step time (ms) in the viewport (MD: Show Statistics, Show Simulation Speed)."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showgarment", "Show Garment", default_value=True,
                                                help="The garment in the garment view (the object's VIEW node; the output and the render stay the garment)."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showavatar", "Show Avatar", default_value=True,
                                                help="The avatar (the second input) in the garment view."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showpoints", "Show Arrangement Points", default_value=False,
                                                help="The Garment Avatar's arrangement points as spheres (Arrangement Point Size) in the garment view."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showsewing", "Show Sewing Lines", default_value=True,
                                                help="The 3D tool draws a line between the sewn points of each seam."))
    for name, label, what in (("showbuttons", "Show Button", "buttons"), ("showholes", "Show Buttonhole", "buttonholes"), ("showstitches", "Show Topstitch", "topstitches' thread"),
                              ("showpiping", "Show Piping", "piping tubes and binding bands"), ("showgraphic", "Show Graphic", "graphic decals")):
        disp.addParmTemplate(hou.ToggleParmTemplate(name, label, default_value=True,
                                                    help="The garment's %s on the cloth (the second output, drawn in the garment view; MD: Show/Hide)." % what))
    disp.addParmTemplate(hou.ToggleParmTemplate("showobjtrims", "Show OBJ Trim", default_value=True,
                                                help="The OBJ trims glued on the garment (the second output; the 3D tool's Edit 3D > OBJ Trim). Hidden ones still act in the simulation."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showzippers", "Show Zipper", default_value=True,
                                                help="The zippers on the garment: tapes, teeth, sliders, pullers, stoppers (the second output; the 3D tool's Edit 3D > Zipper). Hidden ones still act in the simulation."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showmeasures", "Show Garment Measures", default_value=True,
                                                help="The 3D garment measures (the third output, drawn in the garment view; the 3D tool's Edit 3D > Garment Measure). Their lengths follow the simulated cloth."))
    disp.addParmTemplate(hou.ToggleParmTemplate("show3dcolor", "Show 3D Color", default_value=False,
                                                help="Colours the garment by its simulation state (when no Fit Map is shown): Freeze blue, Solidify purple, Strengthen orange, Subdivide cyan, a layer above 0 light blue, Deactivate grey (MD: Show/Hide 3D Color)."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showlaces", "Show Lacing", default_value=True,
                                                help="The laces through their eyelets (the second output; the 3D tool's Edit 3D > Lacing). Hidden ones still pull in the simulation."))
    disp.addParmTemplate(hou.ToggleParmTemplate("showbondskive", "Show Bond/Skive", default_value=True,
                                                help="The Bond (translucent orange) and Skive (teal) regions coloured on the garment; off: drawn as the rest of the cloth (MD: Show/Hide Bond/Skive)."))
    disp.addParmTemplate(hou.StringParmTemplate("surface3d", "3D Surface", 1, default_value=("solid",), menu_items=("solid", "wireframe", "translucent"),
                                                menu_labels=("Solid", "Wireframe", "Translucent"),
                                                help="How the garment is drawn in the garment view: shaded, its triangle edges, or see-through."))
    ptg.append(disp)
    fit = hou.FolderParmTemplate("garmentfit", "Garment Fit", folder_type=hou.folderType.Simple)
    fit.addParmTemplate(hou.IntParmTemplate("fitmap", "Fit Map", 1, default_value=(0,), menu_items=("off", "strain", "stress", "fit", "pressure"),
                                            menu_labels=("Off", "Strain Map", "Stress Map", "Fit Map", "Pressure Points"),
                                            help="Colours the garment (and writes point attributes strain %, straindir, tension N/m, stress kPa, fit, pressure kPa) from each triangle's 3D shape against its pattern. "
                                                 "Strain: the larger principal stretch. Stress: the fabric's stretch stiffness along it over the cloth's thickness. Fit: Comfortable / Tight / Can't Wear against the Strain Limit. Pressure Points: how hard the cloth presses on the skin."))
    fit.addParmTemplate(hou.StringParmTemplate("fitunit", "Unit", 1, default_value=("kpa",), menu_items=("kpa", "gfcm2", "mmhg"), menu_labels=("kPa", "gf/cm²", "mmHg"),
                                               help="Unit of the Stress Map and Pressure Points (Garment Fit Properties)."))
    fit.addParmTemplate(hou.ToggleParmTemplate("fitauto", "Range from Garment", default_value=True,
                                                help="The colours span the garment's own minimum to maximum; off: Range."))
    fit.addParmTemplate(hou.FloatParmTemplate("fitrange", "Range", 2, default_value=(0.0, 20.0), disable_when="{ fitauto == 1 }",
                                              help="Minimum and maximum of the colour scale (% for strain, the Unit for stress and pressure)."))
    fit.addParmTemplate(hou.IntParmTemplate("fitdisplay", "Display", 1, default_value=(0,), menu_items=("gradient", "bands"), menu_labels=("Gradient", "Bands"), join_with_next=True,
                                            help="A smooth colour scale, or Bands steps."))
    fit.addParmTemplate(hou.IntParmTemplate("fitbands", "Bands", 1, default_value=(8,), min=2, max=32, disable_when="{ fitdisplay == 0 }"))
    fit.addParmTemplate(hou.IntParmTemplate("fitshade", "Shading", 1, default_value=(0,), menu_items=("mesh", "face"), menu_labels=("Mesh", "Face"),
                                            help="Mesh: the colours blend over the cloth from point to point. Face: each triangle in one colour, of its points' mean value."))
    fit.addParmTemplate(hou.IntParmTemplate("strainlimitmode", "Strain Limit", 1, default_value=(0,), menu_items=("global", "fabric"), menu_labels=("Global", "Per Fabric"), join_with_next=True,
                                            help="Global: one limit for the whole garment. Per Fabric: each fabric's own (Fabric List > Strain Limit; 0 there: the global one)."))
    fit.addParmTemplate(hou.FloatParmTemplate("strainlimit", "Limit %", 1, default_value=(15.0,), min=1.0, max=100.0,
                                              help="Strain (%) from which the Fit Map says Can't Wear."))
    fit.addParmTemplate(hou.FloatParmTemplate("tightratio", "Tight Ratio", 1, default_value=(0.5,), min=0.05, max=0.95,
                                              help="Tight from this part of the Strain Limit on; below it Comfortable."))
    fit.addParmTemplate(hou.ButtonParmTemplate("fitprobe", "Probe in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'], simulate=False, mode='fit')",
                                               script_callback_language=hou.scriptLanguage.Python,
                                               help="The 3D tool's Fit mode: the point under the pointer shows its strain direction, stretch %, tension and stress in the Unit, pressure and fit."))
    ptg.append(fit)
    pins = hou.FolderParmTemplate("pinsfolder", "Pins and Tacks", folder_type=hou.folderType.Simple)
    pins.addParmTemplate(hou.FloatParmTemplate("tacklength", "Tack Length", 1, default_value=(0.0,), min=0.0, max=0.2,
                                               help="Thread length (metres) of a new tack or line tack: its two ends are held within this distance (MD: Tack, Thread Length)."))
    pins.addParmTemplate(hou.ButtonParmTemplate("deleteallpins", "Delete All Pins", script_callback="import garment_pin; garment_pin.delete_pins(kwargs['node'])",
                                                script_callback_language=hou.scriptLanguage.Python, join_with_next=True,
                                                help="Every pin goes; the points fall free at once (MD: Delete All Pins)."))
    pins.addParmTemplate(hou.ButtonParmTemplate("deletealltacks", "Delete All Tacks", script_callback="import garment_pin; garment_pin.delete_tacks(kwargs['node']); garment_pin.delete_line_tacks(kwargs['node'])",
                                                script_callback_language=hou.scriptLanguage.Python, join_with_next=True,
                                                help="Every tack and line tack goes."))
    pins.addParmTemplate(hou.ButtonParmTemplate("clearsubdiv", "Remove Subdivide", script_callback="import garment_pin; garment_pin.clear_subdivide(kwargs['node'])",
                                                script_callback_language=hou.scriptLanguage.Python,
                                                help="The garment is meshed as Garment Mesh makes it again (Select Mesh > Subdivide undone)."))
    pins.addParmTemplate(hou.ButtonParmTemplate("pinmode", "Select Mesh / Pin in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'], simulate=False, mode='selmesh')",
                                                script_callback_language=hou.scriptLanguage.Python,
                                                help="The 3D tool's Select Mesh: Box (drag), Lasso (Alt+drag), Brush (B); Shift adds, Ctrl takes away; a double click takes a segment, internal line or panel. "
                                                     "W + click pins or unpins a point. Right mouse button: Pin, Partial Freeze / Solidify, Subdivide, Tack, Line Tack, Attach Pin to Avatar..."))
    ptg.append(pins)
    winds = hou.FolderParmTemplate("windfolder", "Wind", folder_type=hou.folderType.Simple)
    wrows = hou.FolderParmTemplate("winds", "Wind Controllers", folder_type=hou.folderType.MultiparmBlock)
    wrows.addParmTemplate(hou.ToggleParmTemplate("wactive#", "Active", default_value=True, join_with_next=True))
    wrows.addParmTemplate(hou.StringParmTemplate("wtype#", "Type", 1, default_value=("planar",), menu_items=("planar", "spherical"), menu_labels=("Planar", "Spherical"),
                                                 help="Planar: blows along Direction from the plane through Position (nothing behind it). Spherical: blows away from Position."))
    wrows.addParmTemplate(hou.FloatParmTemplate("wpos#", "Position", 3, default_value=(0.0, 1.0, 1.0)))
    wrows.addParmTemplate(hou.FloatParmTemplate("wdir#", "Direction", 3, default_value=(0.0, 0.0, -1.0), disable_when='{ wtype# == "spherical" }'))
    wrows.addParmTemplate(hou.FloatParmTemplate("wstrength#", "Strength", 1, default_value=(5.0,), min=0.0, max=30.0, help="Speed of the air (m/s)."))
    wrows.addParmTemplate(hou.FloatParmTemplate("wdecay#", "Decay", 1, default_value=(0.0,), min=0.0, max=10.0, disable_when="{ winfinite# == 1 }",
                                                help="The strength falls as exp(-decay x distance) from the plane / position (1/m)."))
    wrows.addParmTemplate(hou.ToggleParmTemplate("winfinite#", "Infinite", default_value=True, help="No falloff: the same strength everywhere (in front of the plane for Planar too)."))
    wrows.addParmTemplate(hou.FloatParmTemplate("wfreq#", "Frequency", 1, default_value=(0.0,), min=0.0, max=5.0, help="The strength pulses as 0.5 + 0.5 cos(2 pi f t) (Hz; 0 steady)."))
    wrows.addParmTemplate(hou.FloatParmTemplate("wturb#", "Turbulence", 1, default_value=(0.0,), min=0.0, max=2.0, help="Curl noise added to the air, as a part of the strength."))
    winds.addParmTemplate(wrows)
    winds.addParmTemplate(hou.ButtonParmTemplate("windmode", "Wind in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'], simulate=False, mode='wind')",
                                                 script_callback_language=hou.scriptLanguage.Python,
                                                 help="The 3D tool's Wind mode: click an arrow, then drag the gizmo to move the controller or turn its direction. Right mouse button: Add / Delete Wind Controller."))
    ptg.append(winds)
    ptg.append(hou.IntParmTemplate("seq", "Solver Frame", 1, is_hidden=True))
    ptg.append(hou.DataParmTemplate("shape_kept", "Kept Shape", 1, is_hidden=True))
    ptg.append(hou.StringParmTemplate("objtrims", "OBJ Trims", 1, is_hidden=True))           # garment_objtrim (json)
    ptg.append(hou.StringParmTemplate("measures3d", "Garment Measures", 1, is_hidden=True))  # garment_measure (json)
    ptg.append(hou.StringParmTemplate("zippers", "Zippers", 1, is_hidden=True))              # garment_zipper (json)
    ptg.append(hou.StringParmTemplate("solidshapes", "Solidified Shapes", 1, is_hidden=True))  # garment_layer: the captured Solidify shapes (json)
    ptg.append(hou.StringParmTemplate("pins", "Pins and Tacks", 1, is_hidden=True))  # garment_pin: pins, tacks, line tacks, partial states, subdivide (json)
    ptg.append(hou.StringParmTemplate("craft", "Steam, Lacing, Roll Up", 1, is_hidden=True))  # garment_sculpt: steam dabs, laces, roll ups (json)
    ptg.append(_materials_folder())
    ptg.append(hou.StringParmTemplate("materials", "Fabric Materials", 1, is_hidden=True))   # garment_material (json)
    ptg.append(_sim_anim_folder())
    ptg.append(_sim_files_folder())
    ptg.append(hou.StringParmTemplate("animlayers", "Animation Layers", 1, is_hidden=True))   # garment_anim (json)
    _finish(sub, [mout, trim, meas, wind], "garment_sim", "Garment Sim", ptg, state="garment_shape_drag", messages="from_solver", inputs=4)   # houdini/viewer_states/garment_shape_drag.py

    _build_avatar(geo)
    _build_arrange(geo)
    _build_finish(geo)

    geo.destroy()
    if not had_backup and os.path.exists(backup):          # Houdini saves a copy on every definition edit; not wanted for a generated file
        shutil.rmtree(backup)
    _write_shelf()
    return HDA_FILE


def _write_shelf():
    os.makedirs(os.path.dirname(SHELF_FILE), exist_ok=True)
    with open(SHELF_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write('''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <toolshelf name="garment" label="Garment">
    <memberTool name="garment_chain"/>
    <memberTool name="garment_workspace"/>
    <memberTool name="garment_shape"/>
  </toolshelf>
  <tool name="garment_chain" label="Garment Chain" icon="SOP_vellumdrape">
    <helpText><![CDATA[Builds the garment chain: a pattern object (Garment Pattern, Garment Sew, Garment Mesh) and a garment object (the panels placed around a body, and Garment Sim: a cloth solver sews and drapes them and keeps running while you work, so new seams and pattern edits show on the garment at once). Pattern view keys: N Segment Sewing, B Edit Sewing, H Polygon, S Rectangle, A Transform Pattern, Z Edit Pattern, X Add Point, V Edit Curve Point, C Edit Curvature.]]></helpText>
    <script scriptType="python"><![CDATA[import garment_tools
garment_tools.make_chain()]]></script>
  </tool>
  <tool name="garment_workspace" label="Garment Workspace" icon="SOP_planarpatchfromcurves">
    <helpText><![CDATA[Arranges the views for an existing garment chain: the pattern in a front view with the seam tool on, the garment beside it. Select the Garment Sew node first, or have the Network Editor inside the pattern object.]]></helpText>
    <script scriptType="python"><![CDATA[import garment_tools
garment_tools.workspace()]]></script>
  </tool>
  <tool name="garment_shape" label="Drag Cloth" icon="SOP_vellumdrape">
    <helpText><![CDATA[Starts the cloth solver of the garment if it is not running and enters the drag tool in the garment view: press on the cloth and drag. Uses the selected Garment Sim node, or the one of the chain the Network Editor shows.]]></helpText>
    <script scriptType="python"><![CDATA[import garment_tools
garment_tools.shape()]]></script>
  </tool>
</shelfDocument>
''')


@_main
def pick_seams(node, tool=None):
    """Button on Garment Sew: enter the sewing state for this node (houdini/viewer_states/garment_sew_pick.py),
    in the tool "sew" (Segment Sewing) or "edit" (Edit Sewing)."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    inside = [p for p in viewers if p.pwd() == node.parent()]         # a viewer already on the pattern (two-view layout)
    viewer = (inside or viewers)[0]
    node.setCurrent(True, clear_all_selected=True)
    if viewer.pwd() != node.parent():
        viewer.setPwd(node.parent())
    hou.session._garment_sew_node = node.path()            # the state reads this: a pinned viewer's current node is the display node
    hou.session._garment_sew_tool = (tool, time.monotonic())   # Houdini enters the state twice (by name, then for the selected node)
    viewer.setCurrentState("garment_sew_pick")
    return viewer.currentState()


@_main
def arrange_in_viewport(node):
    """Button on Garment Arrange: enter the arrangement state for this node (houdini/viewer_states/garment_arrange_pick.py)."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    inside = [p for p in viewers if p.pwd() == node.parent()]
    viewer = (inside or viewers)[0]
    node.setCurrent(True, clear_all_selected=True)
    if viewer.pwd() != node.parent():
        viewer.setPwd(node.parent())
    hou.session._garment_arrange_node = node.path()        # the state reads this: a pinned viewer's current node is the display node
    viewer.setCurrentState("garment_arrange_pick")
    return viewer.currentState()


def _others(viewer, mode):
    """Show (1) or hide (0) the other objects in a viewer (HOM has no call for it)."""
    hou.hscript("vieweroption -a %d %s.%s.world" % (mode, hou.ui.curDesktop().name(), viewer.name()))


def _workspace(pat, sim, sew, simulate):
    """Leave the user in a place where something can be done at once: the pattern in a front view on one side with
    the seam picking tool on, the garment on the other with the Select/Move tool on, and the garment draping."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    if not viewers:
        return
    if len(viewers) == 1:                                  # one Scene View: split it, pattern left / garment right
        viewers[0].pane().splitHorizontally()
        viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    pat_view, sim_view = viewers[0], viewers[-1]
    for viewer, obj in ((pat_view, pat), (sim_view, sim)):
        if viewer.isPin():
            viewer.setPin(False)
        viewer.setPwd(obj)
        viewer.setPin(True)                                # each view stays on its object whatever is selected
        _others(viewer, 0)
    pat_view.curViewport().changeType(hou.geometryViewportType.Front)
    if sim_view is not pat_view:
        sim_view.curViewport().changeType(hou.geometryViewportType.Perspective)

    def frame():                                           # after the split panes have their final size
        pat_view.curViewport().frameBoundingBox(pat.displayNode().geometry().boundingBox())
        if sim_view is not pat_view:
            sim_view.curViewport().frameBoundingBox(sim.displayNode().geometry().boundingBox())

    import hdefereval
    hdefereval.executeDeferred(frame)
    for ne in (p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor):
        ne.setPwd(pat)
    pick_seams(sew)                                        # parameters of Garment Sew are shown, edges can be clicked
    shapes = [c for c in sim.children() if c.type().name() == "garment_sim"]
    if shapes and sim_view is not pat_view:                # the 3D window's tool, as MD's: Select/Move (its menu: Display,
        import garment_shape                               # Show Statistics, the avatar's menu, Properties...)
        garment_shape.shape(shapes[0], select=False, simulate=False)
    if simulate:
        drape(sew)
    hou.ui.setStatusMessage("Garment Chain: pattern view keys: N Segment Sewing, B Edit Sewing, H Polygon, S Rectangle, A Transform Pattern, Z Edit Pattern "
                            "(right mouse button: menu). Shape Garment in Viewport: drag the cloth in the garment view.")


@_main
def workspace(node=None):
    """Shelf tool Garment Workspace: put an existing chain back into the two-view layout (pattern left in a front
    view with the seam tool on, garment right).  Uses the selected Garment Sew node, or the one in the network the
    Network Editor shows."""
    sews = [node] if node is not None else [n for n in hou.selectedNodes() if n.type().name() == "garment_sew"]
    if not sews:
        shown = [p.pwd() for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor]
        sews = [n for n in hou.nodeType(hou.sopNodeTypeCategory(), "garment_sew").instances() if n.parent() in shown]
    sims = _sims_of(sews[0]) if sews else []
    if not sims:
        hou.ui.setStatusMessage("Garment Workspace: select a Garment Sew node that feeds a Garment Sim" if not sews else
                                "Garment Workspace: no Garment Sim is fed by %s" % sews[0].path(), hou.severityType.Warning)
        return None
    _workspace(sews[0].parent(), sims[0].parent(), sews[0], False)
    return {"pattern": sews[0].parent().path(), "garment": sims[0].parent().path()}


@_main
def shape(node=None):
    """Shelf tool Drag Cloth and the Shape Garment button of Garment Sew: enter the drag tool of a Garment Sim node
    (garment_shape.shape) without having to find the node.  Given a Garment Sew node: the Garment Sim it feeds.
    Given nothing: the selected Garment Sim, else the one in the network a Network Editor shows, else the one fed by
    the Garment Sew node that is selected or shown (the workspace leaves the Network Editor on the pattern)."""
    import garment_shape
    is_sim = lambda n: n.type().name() == garment_shape.SIM
    if node is not None:
        found = [node] if is_sim(node) else _sims_of(node)
    else:
        found = [n for n in hou.selectedNodes() if is_sim(n)]
    if not found and node is None:
        shown = [p.pwd() for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor]
        found = [n for net in shown for n in net.children() if is_sim(n)]
        sews = [n for n in hou.selectedNodes() if n.type().name() == "garment_sew"] or \
               [n for n in hou.nodeType(hou.sopNodeTypeCategory(), "garment_sew").instances() if n.parent() in shown]
        found = found or [n for s in sews for n in _sims_of(s)]
    if not found:
        hou.ui.setStatusMessage("Drag Cloth: no Garment Sim node found. Garment Sim takes the placed panels and the body.", hou.severityType.Warning)
        return None
    garment_shape.shape(found[0], select=False)            # the pattern's parameters and network stay in view
    return found[0].path()


@_main
def drape(node=None, restart=False):
    """Start the cloth solver of the garment made from this node (of the first Garment Sim found when no node is
    given; one garment is simulated at a time).  A running solver already follows the seams and the pattern;
    restart=True starts it again from the flat panels."""
    sims = _sims_of(node)
    if not sims:
        if hou.isUIAvailable():
            hou.ui.setStatusMessage("Garment: no Garment Sim node is made from this pattern", hou.severityType.Warning)
        return None
    import garment_shape
    garment_shape.start(sims[0], flat=restart)
    return sims[0].path()


def add_view(shape, out, body, avatar=None):
    """The garment view of a garment object (MD's 3D window display: Show Garment, Show Avatar, Show Arrangement Points,
    3D Surface): VIEW merges the garment (`out`; drawn shaded, as its triangle edges or see-through after Garment Sim's
    3D Surface) with the body (`body`'s output 0) and the arrangement points of a Garment Avatar `avatar` as spheres of
    its Arrangement Point Size, each after Garment Sim's toggle.  VIEW has the display flag, `out` keeps the render flag:
    what the object outputs and renders stays the garment.  -> the VIEW node."""
    net = out.parent()
    rel = "../" + shape.name()
    empty = net.createNode("add", "view_nothing")
    wire = net.createNode("convertline", "view_wireframe"); wire.setInput(0, out)
    clear = net.createNode("attribwrangle", "view_translucent"); clear.setInput(0, out)
    # a vertex Alpha: the avatar's FBX carries vertex Alpha, and a merge would promote a point one to it; 1 (opaque) on
    # an avatar without one
    clear.parm("class").set("vertex")
    clear.parm("snippet").set('addvertexattrib(0, "Alpha", 1.0);\nsetvertexattrib(0, "Alpha", -1, @vtxnum, 0.35);')
    style = net.createNode("switch", "view_surface")
    for i, n in enumerate((out, wire, clear)):
        style.setInput(i, n)
    style.parm("input").setExpression('{"wireframe": 1, "translucent": 2}.get(hou.node("%s").evalParm("surface3d"), 0)' % rel, hou.exprLanguage.Python)
    # Cross Section View (garment_files): the garment and the avatar cut by Garment Sim's section plane
    xg = net.createNode("python", "view_section_garment"); xg.setInput(0, style)
    xa = net.createNode("python", "view_section_avatar"); xa.setInput(0, body, 0)
    for x in (xg, xa):
        x.parm("python").set("import garment_files\ngarment_files.cook_section(hou.pwd(), hou.pwd().parent().node(%r))\n" % shape.name())
    parts = []
    for name, src, toggle in (("view_garment", xg, "showgarment"), ("view_avatar", xa, "showavatar")):
        sw = net.createNode("switch", name)
        sw.setInput(0, empty); sw.setInput(1, src, 0)
        sw.parm("input").setExpression('ch("%s/%s")' % (rel, toggle))
        parts.append(sw)
    if avatar is not None:
        ball = net.createNode("sphere", "view_point_sphere")
        ball.parm("type").set("polymesh"); ball.parm("rows").set(8); ball.parm("cols").set(12)
        # the arrangement points alone (the volumes' lines and the skeleton's joints have pscale 0), without the joints'
        # `transform`, which copytopoints would use instead of pscale
        targets = net.createNode("blast", "view_point_targets"); targets.setInput(0, avatar, 1)
        targets.parm("group").set("@pscale>0"); targets.parm("grouptype").set("points"); targets.parm("negate").set(1)
        bare = net.createNode("attribdelete", "view_point_attribs"); bare.setInput(0, targets)
        bare.parm("ptdel").set("transform rest_transform")
        dots = net.createNode("copytopoints::2.0", "view_point_spheres"); dots.setInput(0, ball); dots.setInput(1, bare)
        sw = net.createNode("switch", "view_points")
        sw.setInput(0, empty); sw.setInput(1, dots)
        sw.parm("input").setExpression('ch("%s/showpoints")' % rel)
        parts.append(sw)
    trim = net.createNode("null", "TRIM"); trim.setInput(0, shape, 1)   # buttons, buttonholes, topstitches, OBJ trims (Garment Sim's output 1)
    parts.append(trim)
    meas = net.createNode("null", "MEASURE"); meas.setInput(0, shape, 2)   # 3D garment measures (Garment Sim's output 2)
    parts.append(meas)
    wind = net.createNode("null", "WIND"); wind.setInput(0, shape, 3)   # the Wind Controllers' arrows (Garment Sim's output 3)
    parts.append(wind)
    if avatar is not None and avatar.type().name() == "garment_avatar":
        tapes = net.createNode("null", "TAPES"); tapes.setInput(0, avatar, 2)   # the avatar's tape measures (Garment Avatar's output 2)
        parts.append(tapes)
        jball = net.createNode("sphere", "view_joint_sphere")   # Show Joints (Garment Avatar's output 3: joints with pscale)
        jball.parm("type").set("polymesh"); jball.parm("rows").set(6); jball.parm("cols").set(8)
        joints = net.createNode("copytopoints::2.0", "JOINTS"); joints.setInput(0, jball); joints.setInput(1, avatar, 3)
        parts.append(joints)
    view = net.createNode("merge", "VIEW")
    for i, n in enumerate(parts):
        view.setInput(i, n)
    view.setDisplayFlag(True)
    out.setRenderFlag(True)
    return view


def view_of(shape):
    """The VIEW node (add_view) of the garment object of Garment Sim `shape`, None when it has none."""
    return shape.parent().node("VIEW") if shape is not None and shape.parent() is not None else None


def _sims_of(node):
    """Garment Sim nodes fed by this node through wires or references (the Object Merge in the garment object); those
    fed by any Garment Sew node when node is None."""
    todo = [node] if node is not None else list(hou.nodeType(hou.sopNodeTypeCategory(), "garment_sew").instances())
    seen, found = set(), []
    while todo:
        n = todo.pop()
        if n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_sim":
            found.append(n)
        else:
            todo.extend(n.outputs())
            todo.extend(n.dependents())
    return found


# The starter garment: two six-point outlines (hem, side, shoulder, neck, shoulder, side) and four seams, two at the
# sides and two at the shoulders (the outline probe D sewed and draped).  Point ids are 1..6 and 7..12; an edge has
# the id of its first corner.  The panels are moved apart by Transform nodes around a placeholder body.
STARTER = {
    "panels": [(name, [(x + px, py) for px, py in ((0, 0), (0.5, 0), (0.5, 0.6), (0.35, 0.6), (0.15, 0.6), (0, 0.6))]) for name, x in (("front", 0.0), ("back", 0.7))],
    "seams": [("front", 2, "back", 8, 0), ("front", 6, "back", 12, 0), ("front", 3, "back", 9, 0), ("front", 5, "back", 11, 0)],
}


def _tshirt():
    """The T-shirt of ladder stage 1 (plan 3.4) for an avatar 1.36 m tall: front and back 0.40 x 0.38 m with armholes
    and a neckline, two one-piece short sleeves 0.22 x 0.16 m.  Curve points (kind 1) shape the armholes, the neckline
    and the sleeve caps.  Point ids: front 1-11, back 12-22, left sleeve 23-29, right sleeve 30-36.  All panels face
    out once arranged, so every seam joins edges that run opposite ways (Reverse on)."""
    C = 1

    def body(neck):
        return [(0, 0), (0.4, 0), (0.4, 0.27), (0.345, 0.3, C), (0.34, 0.36), (0.27, 0.38), (0.2, neck, C),
                (0.13, 0.38), (0.06, 0.36), (0.055, 0.3, C), (0, 0.27)]
    sleeve = [(0, 0), (0.22, 0), (0.22, 0.1), (0.175, 0.145, C), (0.11, 0.16), (0.045, 0.145, C), (0, 0.1)]
    # edge ids: body hem 1, side R 2, armhole R 3, shoulder R 5, neck 6, shoulder L 8, armhole L 9, side L 11 (back +11);
    # sleeve cuff 0, underarm R 1, cap R 2, cap L 4, underarm L 6 (+23 left, +30 right).  Arranged, the front's +x runs
    # to the avatar's left, the back's to its right, a left sleeve's to the back and a right sleeve's to the front.
    seams = [("front", 2, "back", 22), ("front", 11, "back", 13), ("front", 5, "back", 19), ("front", 8, "back", 16),
             ("front", 3, "sleeve_l", 27), ("back", 20, "sleeve_l", 25), ("front", 9, "sleeve_r", 32), ("back", 14, "sleeve_r", 34),
             ("sleeve_l", 24, "sleeve_l", 29), ("sleeve_r", 31, "sleeve_r", 36)]
    return {"panels": [("front", body(0.31)), ("back", body(0.36)), ("sleeve_l", sleeve), ("sleeve_r", sleeve)],
            "seams": [s + (1,) for s in seams],
            "arrange": [("front", "Body_Waist_Front", (0, 0)), ("back", "Body_Waist_Back", (0, 0)),
                        ("sleeve_l", "Arm_L_Top", (0, 0.03)), ("sleeve_r", "Arm_R_Top", (0, 0.03))]}


def _shirt():
    """The shirt of ladder stage 2 (plan 3.4) for the same avatar as the T-shirt: two fronts with a 2 cm button
    extension past the centre front each (4 cm overlap), a back, two short sleeves and a collar.  _shirt_finish then
    makes the stage's features on it: a segment dart in each front's hem, the back cut into a yoke and a lower back
    by an internal line (Cut & Sew), two internal darts in the lower back, the collar's fold line (Fold Pattern), the
    buttons along the right front's edge duplicated as buttonholes on the left front and fastened, and topstitches on
    the collar, the left front's placket and the yoke seam."""
    C = 1
    front_r = [(0, 0), (0.22, 0), (0.22, 0.29), (0.16, 0.31, C), (0.12, 0.38), (0.06, 0.36), (0.055, 0.3, C), (0, 0.27)]
    front_l = [(0.4 - p[0],) + tuple(p[1:]) for p in front_r]
    # the back's neck leaves the shoulders square (as the fronts' do), so the neckline the collar is sewn to has no
    # corner at the shoulder seams
    back = [(0, 0), (0.4, 0), (0.4, 0.27), (0.345, 0.3, C), (0.34, 0.36), (0.28, 0.38), (0.272, 0.364, C), (0.24, 0.352, C),
            (0.2, 0.35, C), (0.16, 0.352, C), (0.128, 0.364, C), (0.12, 0.38), (0.06, 0.36), (0.055, 0.3, C), (0, 0.27)]
    sleeve = [(0, 0), (0.22, 0), (0.22, 0.1), (0.175, 0.145, C), (0.11, 0.16), (0.045, 0.145, C), (0, 0.1)]
    return {"panels": [("front_r", front_r), ("front_l", front_l), ("back", back), ("sleeve_l", sleeve), ("sleeve_r", sleeve)],
            "seams": [], "finish": _shirt_finish, "sim": {"selfcollide": 1}}


def _edge_near(panel, q):
    """Id of the outline edge of `panel` that passes nearest q (pattern space)."""
    return min(garment_pattern_mod().outline(panel), key=lambda o: min(garment_pattern_mod()._seg_near(q, a, b)[0] for a, b in zip(o[3], o[3][1:])))[2]


def garment_pattern_mod():
    import garment_pattern
    return garment_pattern


def _t_near(panel, eid, q):
    """Fraction of the length of edge `eid` of `panel` at its point nearest q."""
    gp_ = garment_pattern_mod()
    line = next(l for k, run, e, l in gp_.outline(panel) if e == eid)
    best, run_, total = None, 0.0, 0.0
    steps = [((a[0], a[1]), (b[0], b[1])) for a, b in zip(line, line[1:])]
    total = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in steps)
    for a, b in steps:
        d, c = gp_._seg_near(q, a, b)
        if best is None or d < best[0]:
            best = (d, run_ + math.hypot(c[0] - a[0], c[1] - a[1]))
        run_ += math.hypot(b[0] - a[0], b[1] - a[1])
    return best[1] / max(total, 1e-12)


def _shirt_finish(node):
    """The shirt's features on Garment Pattern `node` (_shirt).  -> {"seams": rows for garment_pattern.add_seams,
    "arrange": [(panel, point, shift)], "points": [(new point, like point, offset)], "fold3d": [(internal line,
    degrees, side)] for Fold Arrangement once the garment is arranged}."""
    import garment_internal as gi
    import garment_trim as gt_
    gp_ = garment_pattern_mod()
    panels, nextid = gp_.load(node)
    P = {p["name"]: p for p in panels}
    rows = []
    # segment darts in the fronts' hems (MD: Add Dart), their legs sewn
    for name, x in (("front_r", 0.11), ("front_l", 0.29)):
        hem = _edge_near(P[name], (x, 0.0))
        dart, r, nextid = gi.add_dart(P[name], hem, (x, 0.0), {"total": 0.02, "arm": 0.01, "depth": 0.1}, nextid)
        rows += [tuple(x_) for x_ in r]
    # the yoke: an internal line across the back, Cut & Sew
    line, nextid = gi.new_shape(P["back"], [(0.0, 0.24), (0.4, 0.24)], nextid, False, "line")
    made, cut_rows, nextid = gi.cut(panels, P["back"], line, nextid)
    pieces = [P["back"]] + made
    upper = max(pieces, key=lambda p: gp_.centre(gi.ring(p))[1])
    lower = min(pieces, key=lambda p: gp_.centre(gi.ring(p))[1])
    names = {upper["name"]: "yoke", lower["name"]: "back"}
    for p in pieces:
        p["name"] = names[p["name"]]
    cut_rows = [tuple(r[:3]) + (names.get(r[3], r[3]), names.get(r[4], r[4])) + tuple(r[5:]) for r in cut_rows]
    rows += cut_rows
    P = {p["name"]: p for p in panels}
    # two internal darts in the lower back (diamond holes, their legs sewn)
    for x in (0.12, 0.28):
        s_, r, nextid = gi.add_dart_shape(P["back"], (x, 0.12), 0.008, 0.008, 0.08, 0.08, nextid)
        rows += [tuple(r_) for r_ in r]
    # side seams: each front's side to the lower back and the yoke (1:N, by stretches)
    for front, fx, bx in (("front_l", 0.4, 0.0), ("front_r", 0.0, 0.4)):
        fe = _edge_near(P[front], (fx, 0.12))
        t = _t_near(P[front], fe, (fx, 0.24))
        low, high = (0.0, t) if _t_near(P[front], fe, (fx, 0.0)) < 0.5 else (t, 1.0)
        rest = (high, 1.0) if low == 0.0 else (0.0, low)
        rows.append((fe, _edge_near(P["back"], (bx, 0.12)), 1, front, "back", (low, high), (0.0, 1.0)))
        rows.append((fe, _edge_near(P["yoke"], (bx, 0.255)), 1, front, "yoke", rest, (0.0, 1.0)))
    # shoulders, armholes, sleeve underarms (as the T-shirt)
    for a, qa, b, qb in (("front_r", (0.095, 0.37), "yoke", (0.305, 0.37)), ("front_l", (0.305, 0.37), "yoke", (0.095, 0.37)),
                         ("front_l", (0.35, 0.3), "sleeve_l", (0.06, 0.14)), ("yoke", (0.05, 0.3), "sleeve_l", (0.16, 0.14)),
                         ("front_r", (0.05, 0.3), "sleeve_r", (0.16, 0.14)), ("yoke", (0.35, 0.3), "sleeve_r", (0.06, 0.14)),
                         ("sleeve_l", (0.22, 0.05), "sleeve_l", (0.0, 0.05)), ("sleeve_r", (0.22, 0.05), "sleeve_r", (0.0, 0.05))):
        rows.append((_edge_near(P[a], qa), _edge_near(P[b], qb), 1, a, b))
    # the collar: as long as the necklines from centre front to centre front (the fronts' 2 cm extensions left out:
    # its ends meet at the centre front), sewn to them by stretches.  A band whose fall (the upper 3.5 cm) folds down
    # over the outside of its stand (the lower 4 cm) at an internal line (Fold Pattern, Fold Angle 10: the fall lies
    # along the stand, so it needs no more length than the stand's)
    necks = [("front_l", (0.21, 0.3), (0.2, 0.292), (0.18, 0.29)), ("yoke", (0.2, 0.35), None, None),
             ("front_r", (0.19, 0.3), (0.2, 0.292), (0.22, 0.29))]
    lens = []
    for name, q, cf, ext in necks:
        e = _edge_near(P[name], q)
        l = gp_.edge_length(P[name], gp_.run_of(P[name], e))
        rng = (0.0, 1.0)
        if cf is not None:
            t = _t_near(P[name], e, cf)
            rng = (t, 1.0) if _t_near(P[name], e, ext) < 0.5 else (0.0, t)
        lens.append((name, e, l * (rng[1] - rng[0]), rng))
    total = sum(l for _, _, l, _ in lens)
    stand, height = 0.04, 0.075
    nextid = gp_.add_panel(panels, nextid, [(0, 0), (total, 0), (total, height), (0, height)], "collar")
    collar = panels[-1]
    collar["pdist"] = 0.0125                               # its own Particle Distance: rows enough for the fold
    collar["strengthen"] = True                            # interfaced (MD: Strengthen): its stand and fall stay smooth sheets
    fold, nextid = gi.new_shape(collar, [(0.001, stand), (total - 0.001, stand)], nextid, False, "line")
    fold["fold"] = {"angle": 10.0, "strength": 15.0, "rendering": "smooth"}
    bottom = _edge_near(collar, (total / 2, 0.0))
    at = 0.0
    for name, e, l, rng in lens:
        rows.append((bottom, e, 1, "collar", name, (at / total, (at + l) / total), rng))
        at += l
    # buttons along the right front's edge, duplicated as buttonholes on the left front, fastened; topstitches
    counter = [nextid]
    edge = _edge_near(P["front_r"], (0.22, 0.15))
    buttons = gt_.add_along(panels, counter, "button", edge, count=5, start=0.03, end=0.035, inset=0.02, mode="even", style="Shirt Button")
    pairs = gt_.duplicate_symmetric(panels, counter, "button", [b["bid"] for b in buttons], swap=True)
    for b, h in pairs:
        h["angle"], h["style"] = 90.0, "Shirt Buttonhole"
        gt_.fasten(panels, b["bid"], h["hid"])
    gt_.add_stitch(panels, counter, gt_.outline_chain(collar, _edge_near(collar, (total, height / 2)), _edge_near(collar, (0.0, height / 2))),
                   (0.0, 1.0), style="Collar Topstitch")
    gt_.add_stitch(panels, counter, [_edge_near(P["front_l"], (0.18, 0.15))], (0.0, 1.0), style="Placket Topstitch")
    yoke_row = next(r for r in cut_rows)
    gt_.seamline_stitch(panels, counter, {"a": yoke_row[0], "b": yoke_row[1], "ra": (0.0, 1.0), "rb": (0.0, 1.0)}, style=gt_.DEFAULT["stitch"])
    gp_.store(node, panels, counter[0])
    for kind, name, values in (("button", "Shirt Button", {"shape": "4hole", "width": 0.011, "thickness": 0.0025, "weight": 1.5}),
                               ("hole", "Shirt Buttonhole", {"shape": "straight", "width": 0.014}),
                               ("stitch", "Collar Topstitch", {"preset": "single", "offset": 0.005}),
                               ("stitch", "Placket Topstitch", {"preset": "double", "offset": 0.004})):
        gt_.add_style(node, kind, name)
        gt_.set_style(node, kind, name, **values)
    box = lambda p: gp_.bbox(gi.ring(p))
    shift = lambda p, cx, cy: (round((box(p)[0] + box(p)[2]) / 2 - cx, 4), round((box(p)[1] + box(p)[3]) / 2 - cy, 4))
    import garment_fabric as gf_
    fall = 1 if gf_._dist_to_line([(total / 2, height)], gi.shape_samples(fold))[1][0] > 0 else -1
    # the collar is wrapped close round the neck (2 cm out), its ends near the centre front, its neckline edge at the
    # back neck's height: wrapped 6 cm out and 2 cm higher it was a half ring with its ends at the sides, and while the
    # seams closed the fronts' necklines swung round to the front at the chin's height, so a front's free extension
    # corner caught under the chin (2.7 - 3.4 mm inside the skin, the chin's slab too thin to push it back out) or
    # the necklines folded through themselves and never rested (6 of 10 runs failed tests/test_button_topstitch_shirt.py's
    # drape check; this way 6 of 6 rested in 336 - 342 frames with no tangle and no point inside:
    # research/garment_probes/zz_shirt_neck_drape9.out and two test runs)
    return {"seams": rows,
            "points": [("Body_Waist_Front_Over", "Body_Waist_Front", 0.045), ("Neck_Back_Collar", "Neck_Back", 0.02)],
            "fold3d": [(fold["sid"], 170.0, fall)],         # Fold Arrangement: the collar's fall turned down over its stand
            "arrange": [("front_r", "Body_Waist_Front", shift(P["front_r"], 0.2, 0.19)), ("front_l", "Body_Waist_Front_Over", shift(P["front_l"], 0.2, 0.19)),
                        ("back", "Body_Waist_Back", shift(P["back"], 0.2, 0.19)), ("yoke", "Body_Waist_Back", shift(P["yoke"], 0.2, 0.19)),
                        ("sleeve_l", "Arm_L_Top", (0, 0.03)), ("sleeve_r", "Arm_R_Top", (0, 0.03)), ("collar", "Neck_Back_Collar", (0, 0.0))]}


# The pleated skirt of ladder stage 3 (plan 3.4) for the same avatar: a waistband of two halves with an elastic along
# its top, two A-line panels (front, back) with two knife pleats each sewn to the band by Pleats Sewing, the right side
# sewn and the left side closed by a zipper over the band and the top of the skirt (garment_zipper).  Panels are laid
# out in pattern space with their centre lines at x = SKIRT_X; arranged, the front's +x runs to the avatar's left, the
# back's to its right (as the shirt's).
SKIRT = {"top": 0.32, "half_top": 0.125, "half_hem": 0.24, "hip": (0.2, 0.2), "band": 0.04, "band_y": 0.40, "zipper": 0.12,
         "pleats": {"kind": "knife", "count": 2, "depth": 0.02, "interval": 0.0}, "elastic": 90.0, "edgelen": 0.01,
         "waist_y": 0.88, "offset": (0.05, 0.08)}
SKIRT_X = {"front": 0.25, "back": 0.95}


def _skirt():
    """The pleated skirt (SKIRT): panels, then _skirt_finish (pleats, elastic) and _skirt_sew (Pleats Sewing, side seam,
    zipper) once Garment Sew is there."""
    C = 1
    K = SKIRT
    panels = []
    for half, x in SKIRT_X.items():
        ht, hh, top = K["half_top"], K["half_hem"], K["top"]
        hx, hy = K["hip"]
        panels.append(("skirt_" + half, [(x - hh, 0), (x + hh, 0), (x + hx, hy, C), (x + ht, top), (x - ht, top), (x - hx, hy, C)]))
        b0, b1 = K["band_y"], K["band_y"] + K["band"]
        panels.append(("band_" + half, [(x - ht, b0), (x + ht, b0), (x + ht, b1), (x - ht, b1)]))
    return {"panels": panels, "seams": [], "finish": _skirt_finish, "sim": {"selfcollide": 1}, "sewparms": {"edgelen": K["edgelen"]}}


def _skirt_finish(node):
    """Knife pleats at the middle of each skirt panel (their right part moves out: Pleats) and an elastic along each
    band's top (Elastic, SKIRT's ratio).  -> {"arrange", "points", "sew": _skirt_sew, "sim": _skirt_sim}."""
    import garment_pleats
    K = SKIRT
    for half, x in SKIRT_X.items():
        garment_pleats.pleats_node(node, "skirt_" + half, (x, K["top"]), (x, 0.0), (x + 0.1, K["top"] / 2), **K["pleats"])
        panels, _ = garment_pattern_mod().load(node)
        band = next(p for p in panels if p["name"] == "band_" + half)
        garment_pleats.elastic_node(node, "band_" + half, edge=_edge_near(band, (x, K["band_y"] + K["band"])), ratio=K["elastic"])
    off_band, off_skirt = K["offset"]
    return {"points": [("Body_Waist_Front_Band", "Body_Waist_Front", off_band), ("Body_Waist_Back_Band", "Body_Waist_Back", off_band),
                       ("Body_Hip_Front_Skirt", "Body_Hip_Front", off_skirt), ("Body_Hip_Back_Skirt", "Body_Hip_Back", off_skirt)],
            "arrange": [("band_front", "Body_Waist_Front_Band", (0, 0)), ("band_back", "Body_Waist_Back_Band", (0, 0)),
                        ("skirt_front", "Body_Hip_Front_Skirt", (0, 0)), ("skirt_back", "Body_Hip_Back_Skirt", (0, 0))],
            "sew": _skirt_sew, "sim": _skirt_sim}


def _skirt_edges(geo, panel):
    """{"top" / "bottom": [prims along the top / bottom, left to right], "left", "right": the side edges, "lo", "hi": the
    bottom's and top's height} of a panel of Garment Sew's input (by their ends)."""
    prims = [p for p in geo.globPrims("@panel=%s" % panel) if geo.findPrimAttrib("internal") is None or not p.attribValue("internal")]
    ends = lambda p: (p.vertices()[0].point().position(), p.vertices()[-1].point().position())
    ys = [c[1] for p in prims for c in ends(p)]
    lo, hi = min(ys), max(ys)
    flat = lambda p, y: all(abs(c[1] - y) < 1e-5 for c in ends(p))
    top = sorted([p for p in prims if flat(p, hi)], key=lambda p: sum(c[0] for c in ends(p)))
    bottom = sorted([p for p in prims if flat(p, lo)], key=lambda p: sum(c[0] for c in ends(p)))
    sides = sorted([p for p in prims if not flat(p, hi) and not flat(p, lo)], key=lambda p: sum(c[0] for c in ends(p)))
    return {"top": top, "bottom": bottom, "left": sides[0], "right": sides[-1], "lo": lo, "hi": hi}


def _skirt_sew(sew):
    """The skirt's seams on Garment Sew `sew`: each band's bottom to its skirt's top by Pleats Sewing (the band shared
    out over what shows of the pleats), the bands' and skirts' right side (the avatar's right: the front's left edge,
    the back's right edge) sewn, the left side sewn below the zipper, and the zipper from SKIRT["zipper"] below the
    skirt's top up over the band's ends (bottom: there; top: the band's top).  -> the zipper's id."""
    import garment_pleats, garment_zipper
    gp_ = garment_pattern_mod()
    geo = sew.inputs()[0].geometry()
    panels, _ = gp_.load(gp_.upstream(sew))
    E = {name: _skirt_edges(geo, name) for name in ("skirt_front", "skirt_back", "band_front", "band_back")}
    up = lambda p: (p.number(), 0.0, 1.0) if p.vertices()[0].point().position()[1] < p.vertices()[-1].point().position()[1] else (p.number(), 1.0, 0.0)
    lr = lambda p: (p.number(), 0.0, 1.0) if p.vertices()[0].point().position()[0] < p.vertices()[-1].point().position()[0] else (p.number(), 1.0, 0.0)
    for half in ("front", "back"):                         # Pleats Sewing: the band's bottom to the pleated top, left to right
        garment_pleats.pleats_sew(sew, geo, panels, [lr(p) for p in E["band_" + half]["bottom"]], [lr(p) for p in E["skirt_" + half]["top"]])
    sf, sb, bf, bb = E["skirt_front"], E["skirt_back"], E["band_front"], E["band_back"]
    gp_.sew_chains(sew, geo, [up(sf["left"])], [up(sb["right"])])        # the avatar's right side: skirt, band
    gp_.sew_chains(sew, geo, [up(bf["left"])], [up(bb["right"])])
    # the avatar's left side: the front's right edges to the back's left edges, the zipper from zipper_y up
    zy = SKIRT["top"] - SKIRT["zipper"]

    def split(prim):
        x0, x1 = up(prim)[1:]
        t = gp_.fraction_of(prim, _at_y(prim, zy))[0]
        return (prim.number(), x0, t), (prim.number(), t, x1)
    f_low, f_high = split(sf["right"])
    b_low, b_high = split(sb["left"])
    gp_.sew_chains(sew, geo, [f_low], [b_low])
    return garment_zipper.create(sew, geo, [f_high, up(bf["right"])], [b_high, up(bb["left"])], name="Side Zipper", sims=[])


def _at_y(prim, y):
    """The point of an edge polyline at height y (pattern space)."""
    P = [v.point().position() for v in prim.vertices()]
    for a, b in zip(P, P[1:]):
        if (a[1] - y) * (b[1] - y) <= 0 and abs(b[1] - a[1]) > 1e-12:
            u = (y - a[1]) / (b[1] - a[1])
            return (a[0] + (b[0] - a[0]) * u, y)
    return (P[0][0], y)


def _skirt_sim(shape, placed, body, zid):
    """Garment Sim of the skirt: the zipper's record (closed), the panels' heights on the avatar (the band's top at
    SKIRT["waist_y"], the skirt's top at the band's bottom)."""
    import garment_zipper
    garment_zipper.edit(shape, "Zipper", lambda d: garment_zipper.ensure(d, zid, "Side Zipper"))
    guide = body.geometry(1) if len(body.outputConnectors()) > 1 else None
    pts = {pt.attribValue("name"): pt.position() for pt in guide.points()} if guide is not None and guide.findPointAttrib("name") else {}
    K = SKIRT
    band_c = K["waist_y"] - K["band"] / 2
    skirt_c = K["waist_y"] - K["band"] - K["top"] / 2
    import garment_arrange
    for i, r in enumerate(garment_arrange.arrangement_rows(placed), 1):
        point = r.get("point")
        if point in pts:
            want = band_c if r["panel"].startswith("band") else skirt_c
            placed.parmTuple("shift%d" % i).set((0.0, round(want - pts[point][1], 4)))


# The hoodie and pants of ladder stage 4 (plan 3.4) for the same avatar, in one solver: pants on Layer 0 (two fronts,
# two backs, wrapped round the legs on the thigh arrangement points; centre front, centre back, side and inseam seams;
# an elastic along the waist) and a hoodie on Layer 1 over them (the T-shirt's body, flared and longer at the hem, its
# sleeves, a two-panel hood sewn over the head and to the necklines, a kangaroo pocket on Layer 2 sewn to an internal
# shape of the front, and a tack of the hoodie's front to the pants' waist).  Pants outlines are given in the avatar's
# x (left side, x > 0) and y (m): a front lies on the pattern as it is seen from the front, a back mirrored (the
# back's pattern +x runs to the avatar's right).  Sizes from Shinano's skin slices (research/garment_probes/
# zw_slices_probe.out): waist (y 0.86) about 0.47 m round, hips (y 0.72) 0.66 m, a leg 0.24 m at y 0.40; the hip
# joints' arrangement points at x +-0.065.  The hood's halves are wrapped round the neck volume beside the head
# (Neck_Left/Right_Hood: Neck_Left/Right 5.5 cm out), on Garment Avatar's Close Skin Holes (the head mesh has no
# back of the skull); hood_shift's height puts the hood's neck edge just above the shoulders: 3 mm higher (0.15) a
# pinch at the shoulder seam's end went through itself as the seams closed, 3 mm lower it starts in the skin
# (research/garment_probes/zw_hoodie_probe.py).
HP = {"cf": 0.045, "cb": 0.05, "waist_y": 0.86, "elastic": 90.0, "tack": 0.02, "hood_offset": 0.055, "hood_shift": (0.06, 0.1475), "hoodie_offset": 0.06,
      "pocket": ((0.10, 0.04), (0.30, 0.16))}
HP_PANTS_F = lambda c: [(0.015, 0.16), (0.175, 0.16), (0.205, 0.45, 1), (0.235, 0.70, 1), (0.17, 0.86), (c, 0.86), (c, 0.70, 1), (c - 0.012, 0.635, 1),
                        (0.005, 0.60), (0.012, 0.40, 1)]
HP_PANTS_B = lambda c: [(0.015, 0.16), (0.185, 0.16), (0.215, 0.45, 1), (0.245, 0.70, 1), (0.175, 0.86), (c, 0.86), (c, 0.68, 1), (c - 0.02, 0.61, 1),
                        (0.0, 0.58), (0.012, 0.40, 1)]
HP_HOOD = [(0, 0), (0.17, 0), (0.24, 0.13, 1), (0.235, 0.30, 1), (0.12, 0.38, 1), (0, 0.35)]
# pattern-space offsets of the panels (the 2D layout) and the pattern point (before the offset) that goes on each
# panel's arrangement point
HP_LAYOUT = {"pants_lf": ((0.0, 0.0), (0.065, 0.554)), "pants_rf": ((0.55, 0.0), (-0.065, 0.554)),
             "pants_lb": ((0.85, 0.0), (-0.065, 0.563)), "pants_rb": ((0.9, 0.0), (0.065, 0.563)),
             "hoodie_front": ((0.0, 1.0), None), "hoodie_back": ((0.5, 1.0), None), "sleeve_l": ((1.0, 1.0), None), "sleeve_r": ((1.3, 1.0), None),
             "hood_l": ((1.6, 1.0), None), "hood_r": ((2.1, 1.0), None)}


def _hp_mirror(pts):
    return [(-p[0],) + tuple(p[1:]) for p in pts]


def _hp_moved(name, pts):
    (dx, dy), _ = HP_LAYOUT[name]
    return [(p[0] + dx, p[1] + dy) + tuple(p[2:]) for p in pts]


def _hp_at(name, q):
    """Pattern position of q (a panel's own coordinates, before its layout offset)."""
    (dx, dy), _ = HP_LAYOUT[name]
    return (q[0] + dx, q[1] + dy)


def _hoodie_pants():
    """The hoodie and pants (HP): panels, then _hoodie_pants_finish."""
    C = 1

    def body(neck):
        return [(-0.02, 0), (0.42, 0), (0.4, 0.27), (0.345, 0.3, C), (0.34, 0.36), (0.27, 0.38), (0.2, neck, C),
                (0.13, 0.38), (0.06, 0.36), (0.055, 0.3, C), (0, 0.27)]
    sleeve = [(0, 0), (0.22, 0), (0.22, 0.1), (0.175, 0.145, C), (0.11, 0.16), (0.045, 0.145, C), (0, 0.1)]
    F, B = HP_PANTS_F(HP["cf"]), HP_PANTS_B(HP["cb"])
    shapes = {"pants_lf": F, "pants_rf": _hp_mirror(F), "pants_lb": _hp_mirror(B), "pants_rb": B,
              "hoodie_front": body(0.31), "hoodie_back": body(0.36), "sleeve_l": sleeve, "sleeve_r": sleeve,
              "hood_l": HP_HOOD, "hood_r": _hp_mirror(HP_HOOD)}
    return {"panels": [(n, _hp_moved(n, shapes[n])) for n in HP_LAYOUT], "seams": [], "finish": _hoodie_pants_finish, "sim": {"selfcollide": 1},
            "avatar": {"closeholes": 1}}


def _hoodie_pants_finish(node):
    """The hoodie and pants' seams, elastic, pocket and layers on Garment Pattern `node` (_hoodie_pants).  -> {"seams",
    "points", "arrange", "sim": _hoodie_pants_sim}."""
    import garment_internal as gi
    import garment_layer as gly
    import garment_pleats
    gp_ = garment_pattern_mod()
    panels, nextid = gp_.load(node)
    P = {p["name"]: p for p in panels}
    e = lambda name, q: _edge_near(P[name], _hp_at(name, q))
    rows = []
    # pants: centre front / back (the mirrored panels' q mirrored too), sides, inseams
    cf, cb = HP["cf"], HP["cb"]
    for side, front, back, s in (("l", "pants_lf", "pants_lb", 1), ("r", "pants_rf", "pants_rb", -1)):
        rows.append((e(front, (s * 0.22, 0.60)), e(back, (-s * 0.23, 0.60)), 1, front, back))           # side seam
        rows.append((e(front, (s * 0.012, 0.40)), e(back, (-s * 0.012, 0.40)), 1, front, back))         # inseam
    rows.append((e("pants_lf", (cf, 0.78)), e("pants_rf", (-cf, 0.78)), 1, "pants_lf", "pants_rf"))     # centre front
    rows.append((e("pants_lb", (-cb, 0.78)), e("pants_rb", (cb, 0.78)), 1, "pants_lb", "pants_rb"))     # centre back
    # the hoodie's body and sleeves (as the T-shirt), the front's +x to the avatar's left, the back's to its right
    for a, qa, b, qb in (("hoodie_front", (0.41, 0.13), "hoodie_back", (-0.01, 0.13)), ("hoodie_front", (-0.01, 0.13), "hoodie_back", (0.41, 0.13)),
                         ("hoodie_front", (0.305, 0.37), "hoodie_back", (0.095, 0.37)), ("hoodie_front", (0.095, 0.37), "hoodie_back", (0.305, 0.37)),
                         ("hoodie_front", (0.35, 0.3), "sleeve_l", (0.05, 0.14)), ("hoodie_back", (0.05, 0.3), "sleeve_l", (0.16, 0.14)),
                         ("hoodie_front", (0.05, 0.3), "sleeve_r", (0.16, 0.14)), ("hoodie_back", (0.35, 0.3), "sleeve_r", (0.05, 0.14)),
                         ("sleeve_l", (0.22, 0.05), "sleeve_l", (0.0, 0.05)), ("sleeve_r", (0.22, 0.05), "sleeve_r", (0.0, 0.05))):
        rows.append((e(a, qa), e(b, qb), 1, a, b))
    # the hood: its two halves sewn over the head (top and back), each half's neck to half of the front's and the
    # back's necklines (by stretches, in proportion to their lengths: the hood meets the shoulder seams)
    rows.append((e("hood_l", (0.235, 0.22)), e("hood_r", (-0.235, 0.22)), 1, "hood_l", "hood_r"))
    necks = {}
    for name, cq, q in (("hoodie_front", (0.2, 0.31), (0.25, 0.36)), ("hoodie_back", (0.2, 0.36), (0.25, 0.37))):
        ne = e(name, q)
        tc = _t_near(P[name], ne, _hp_at(name, cq))
        ln = gp_.edge_length(P[name], gp_.run_of(P[name], ne))
        necks[name] = (ne, tc, ln)
    fe, ftc, fl = necks["hoodie_front"]
    be, btc, bl = necks["hoodie_back"]
    lf, lb = fl * ftc, bl * (1 - btc)                      # the left halves: front t 0..tc (from the left shoulder), back tc..1
    rf, rb = fl * (1 - ftc), bl * btc
    hl, hr = e("hood_l", (0.08, 0.0)), e("hood_r", (-0.08, 0.0))
    tl, tr = lf / (lf + lb), rb / (rf + rb)
    rows += [(hl, fe, 1, "hood_l", "hoodie_front", (0.0, tl), (0.0, ftc)), (hl, be, 1, "hood_l", "hoodie_back", (tl, 1.0), (btc, 1.0)),
             (hr, be, 1, "hood_r", "hoodie_back", (0.0, tr), (0.0, btc)), (hr, fe, 1, "hood_r", "hoodie_front", (tr, 1.0), (ftc, 1.0))]
    # the kangaroo pocket: a closed internal shape on the front, Clone as Pattern (With Sewing), its top and bottom sewn
    # (the sides left open)
    (x0, y0), (x1, y1) = HP["pocket"]
    corners = [_hp_at("hoodie_front", q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    shape, nextid = gi.new_shape(P["hoodie_front"], corners, nextid, True, "pocket")
    pocket, prow, nextid = gi.clone_as_pattern(panels, P["hoodie_front"], shape, (2.55, 1.1), nextid, sew=True)
    pocket["name"] = "pocket"
    edge_y = lambda eid: [shape["pts"][i][1] for i in next(r for r, x in gp_.iedges(shape) if x == eid)]
    rows += [(r[0], r[1], r[2], r[3], "pocket") for r in prow if max(edge_y(r[0])) - min(edge_y(r[0])) < 1e-6]
    gp_.store(node, panels, nextid)
    gly.set_layer(node, [n for n in P if n.startswith(("hoodie", "sleeve", "hood"))], layer=1)
    gly.set_layer(node, ["pocket"], layer=2)
    # an elastic along each pants panel's waist
    for name, s, c in (("pants_lf", 1, cf), ("pants_rf", -1, cf), ("pants_lb", -1, cb), ("pants_rb", 1, cb)):
        panels, _ = gp_.load(node)
        pa = next(p for p in panels if p["name"] == name)
        garment_pleats.elastic_node(node, name, edge=_edge_near(pa, _hp_at(name, (s * (c + 0.06), HP["waist_y"]))), ratio=HP["elastic"])
    off = HP["hoodie_offset"]
    arrange = [("hoodie_front", "Body_Waist_Front_Hoodie", (0, 0)), ("hoodie_back", "Body_Waist_Back_Hoodie", (0, 0)),
               ("sleeve_l", "Arm_L_Top", (0, 0.03)), ("sleeve_r", "Arm_R_Top", (0, 0.03)),
               ("pocket", "Body_Waist_Front_Pocket", (round((x0 + x1) / 2 - 0.2, 4), round((y0 + y1) / 2 - 0.19, 4))),
               ("hood_l", "Neck_Left_Hood", HP["hood_shift"]), ("hood_r", "Neck_Right_Hood", (-HP["hood_shift"][0], HP["hood_shift"][1]))]
    points = {"pants_lf": "Leg_L_Thigh_Front", "pants_rf": "Leg_R_Thigh_Front", "pants_lb": "Leg_L_Thigh_Back", "pants_rb": "Leg_R_Thigh_Back"}
    panels, _ = gp_.load(node)
    for p in panels:
        if p["name"] in points:
            b = gp_.bbox(gi.ring(p))
            ref = _hp_at(p["name"], HP_LAYOUT[p["name"]][1])
            arrange.append((p["name"], points[p["name"]], (round((b[0] + b[2]) / 2 - ref[0], 4), round((b[1] + b[3]) / 2 - ref[1], 4))))
    return {"seams": rows, "arrange": arrange, "sim": _hoodie_pants_sim,
            "points": [("Body_Waist_Front_Hoodie", "Body_Waist_Front", off), ("Body_Waist_Back_Hoodie", "Body_Waist_Back", off),
                       ("Body_Waist_Front_Pocket", "Body_Waist_Front", off + 0.02),
                       ("Neck_Left_Hood", "Neck_Left", HP["hood_offset"]), ("Neck_Right_Hood", "Neck_Right", HP["hood_offset"])]}


def _hoodie_pants_sim(shape, placed, body, zid):
    """Garment Sim of the hoodie and pants: Cloth Against Cloth (spec), the tack of the hoodie's front (5 cm left of
    the middle, at the pants' waist height) to the left front of the pants at its waist (HP["tack"] of thread)."""
    import garment_pin
    a = {"panel": "hoodie_front", "q": list(_hp_at("hoodie_front", (0.25, 0.12)))}
    b = {"panel": "pants_lf", "q": list(_hp_at("pants_lf", (0.06, 0.84)))}
    garment_pin.add_tack(shape, a, b, length=HP["tack"])


@_main
def make_chain(workspace=True, garment="starter", fbx=None, skin=""):
    """Two objects: the flat pattern and the sewn garment (plan 4.1).  The pattern is a Garment Pattern node (draw and
    edit it in the viewport), Garment Sew and Garment Mesh.  The garment object places the panels around a body and
    feeds Garment Sim, whose cloth solver process sews and drapes in real time and follows the pattern while it is
    edited (plan 5.7).

    garment: "starter" (two panels), "tshirt" (_tshirt), "shirt" (_shirt), "skirt" (_skirt) or "hoodie_pants"
    (_hoodie_pants; all four need an avatar).  fbx: an avatar FBX, the body through a
    Garment Avatar node (skin: its Skin Parts) with the panels on its arrangement points (Garment Arrange); without it
    the body is a placeholder ellipsoid and Transform nodes place the starter panels.

    With workspace=True (the shelf tool) it also arranges the views, turns the seam picking tool on and starts the
    solver, so the result is on screen instead of two closed objects."""
    import garment_pattern
    spec = {"tshirt": _tshirt, "shirt": _shirt, "skirt": _skirt, "hoodie_pants": _hoodie_pants}.get(garment, lambda: STARTER)()
    if ("arrange" in spec or "finish" in spec) and not fbx:
        raise ValueError("the %s is arranged on an avatar: give fbx" % garment)
    with hou.undos.group("Garment Chain"):
        root = hou.node("/obj")
        pat = root.createNode("geo", "pattern")
        edges = pat.createNode("garment_pattern", "garment_pattern")
        garment_pattern.set_panels(edges, spec["panels"])
        done = spec["finish"](edges) if "finish" in spec else {}
        if done:
            spec = dict(spec, arrange=done["arrange"])
        sew = pat.createNode("garment_sew", "garment_sew"); sew.setInput(0, edges)
        sew.parm("seams").set(len(spec["seams"]))
        for i, (pa, ea, pb, eb, flip) in enumerate(spec["seams"], 1):
            sew.parm("panela%d" % i).set(pa); sew.parm("panelb%d" % i).set(pb)
            sew.parm("edgea%d" % i).set(ea); sew.parm("edgeb%d" % i).set(eb); sew.parm("flip%d" % i).set(flip)
        if done.get("seams"):                              # seams by edge id and stretch (garment_pattern.add_seams)
            garment_pattern.add_seams(sew, done["seams"])
        for k, v in (spec.get("sewparms") or {}).items():
            sew.parm(k).set(v)
        zid = done["sew"](sew) if done.get("sew") else None    # seams made on Garment Sew's edges (the skirt's Pleats Sewing, zipper)
        if garment == "starter":                           # positions too, for outlines that lose their ids
            for i, pos in enumerate(((1, 0.17), (0, 0.17), (0.94, 1), (0.06, 1)), 1):
                sew.parmTuple("posa%d" % i).set(pos); sew.parmTuple("posb%d" % i).set(pos)
        mesh = pat.createNode("garment_mesh", "garment_mesh"); mesh.setInput(0, sew)
        mesh.setDisplayFlag(True); mesh.setRenderFlag(True)
        pat.layoutChildren()

        sim = root.createNode("geo", "garment")
        om = sim.createNode("object_merge", "from_pattern"); om.parm("objpath1").set(mesh.path())
        if fbx:
            body = sim.createNode("garment_avatar", "avatar")
            body.parm("fbx").set(fbx); body.parm("skinparts").set(skin)
            for k, v in (spec.get("avatar") or {}).items():
                body.parm(k).set(v)
            import garment_arrange
            garment_arrange.fit_to_avatar(body)
            placed = sim.createNode("garment_arrange", "arrange"); placed.setInput(0, om); placed.setInput(1, body, 1)
            for name, like, offset in done.get("points") or ():   # more arrangement points (a front laid over the other)
                row = next(r for r in garment_arrange.points_of(body) if r["name"] == like)
                garment_arrange.add_point(body, name, row["volume"], row["angle"], row["height"], offset, bool(row["flat"]), bool(row["flip"]))
            for name, point, shift in spec.get("arrange") or [("front", "Body_Waist_Front", (0, 0)), ("back", "Body_Waist_Back", (0, 0))]:
                i = garment_arrange.arrange(placed, name, point)
                placed.parmTuple("shift%d" % i).set(shift)
        else:
            front = sim.createNode("xform", "place_front"); front.setInput(0, om)
            front.parm("grouptype").set("prims"); front.parm("group").set("@panel=front"); front.parmTuple("t").set((0, 0, 0.2))
            placed = sim.createNode("xform", "place_back"); placed.setInput(0, front)
            placed.parm("grouptype").set("prims"); placed.parm("group").set("@panel=back"); placed.parmTuple("t").set((-0.7, 0, -0.2))
            body = sim.createNode("sphere", "body_placeholder")
            body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.19, 0.4, 0.11)); body.parmTuple("t").set((0.25, 0.25, 0))
            body.parm("rows").set(40); body.parm("cols").set(40)
        shape = sim.createNode("garment_sim", "sim")           # the cloth solver sews and drapes; its drag tool pulls the cloth (plan 5.7)
        shape.setInput(0, placed); shape.setInput(1, body, 0)
        for k, v in (spec.get("sim") or {}).items():
            shape.parm(k).set(v)
        if done.get("sim") and fbx:
            done["sim"](shape, placed, body, zid)
        if done.get("fold3d"):                             # Fold Arrangement of internal lines before the first simulation
            import garment_place
            for sid, degrees, side in done["fold3d"]:
                garment_place.fold_arrangement(shape, sid, degrees, side=side, symmetric=False, set_angle=False)
        out = sim.createNode("null", "OUT"); out.setInput(0, shape)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        finish = sim.createNode("garment_finish", "finish")   # output mesh, thickness, UV, materials, bake / export (stage 5); cooks when asked
        finish.setInput(0, shape, 0); finish.setInput(1, shape, 1)
        if fbx:                                            # the rig: the avatar's rig skin and skeleton (garment_rig)
            finish.setInput(2, body, 4); finish.setInput(3, body, 5)
        view = add_view(shape, out, body, body if fbx else None)
        sim.layoutChildren()
        root.layoutChildren((pat, sim))
    if workspace and hou.isUIAvailable():
        _workspace(pat, sim, sew, True)
    return {"pattern": pat.path(), "garment": sim.path(), "sew": sew.path(), "mesh": mesh.path(), "shape": shape.path(), "out": out.path(),
            "placed": placed.path(), "body": body.path(), "view": view.path(), "finish": finish.path()}
