"""Shared-file link between Houdini and the cloth solver process of Garment Sim, and that process.

Houdini imports this module for the file layout (numpy only).  The Python of the Newton environment runs it:
    <newton_env>/Scripts/python.exe garment_link.py <prefix> [--idle 25] [--ke 100] [--eps 0.0001] [--until-rest] [--trace]
The solver reads <prefix>_<generation>.npz (written by garment_shape: the garment and the body), simulates it with
Newton's Style3D solver and shares every frame.  Points named in the control file are grabbed (Quick / Advanced Pinch):
each has a target and a weight.  A point of weight 1 becomes kinematic and follows its target, at most MAXSTEP per
frame; a point of weight w < 1 stays simulated and is pulled to its target by a spring of stiffness w x PULL inside the
solve (its anchor follows the target at most MAXSTEP per frame), so the soft selection of Advanced Pinch fades out
with the weight.  The seam file names pairs of points that are sewn: each pair is a spring inside
the solve whose rest length shrinks to zero, so seams can be added and removed while the simulation runs.  A new
generation number in the control file makes the solver drop its model and build the one of that generation (a changed
mesh) without leaving the process.  A reset request (Reset 3D Arrangement) puts named points back at given positions
with zero velocity.  It ends by itself on a quit request or when Houdini's heartbeat stops for --idle
seconds; with --until-rest (headless tests, tests/test_drape.py) also when the cloth first comes to rest.  --trace
prints a line for every frame in which points are grabbed (headless tests of the pinch, tests/test_sew_gizmo.py).  Evidence: research/garment_performance.md 9 (probes u_link.py, u_newton_server.py), research/garment_probes/
zn_sew.py (seams, model replacement).

Files of the whole session, made by Houdini before the solver starts:
  <prefix>.ctl  int32[8+MAXG]  Houdini -> solver.  [0] write counter (odd while writing), [1] heartbeat, [2] number of
                    grabbed points, [3] 1 = quit, [4] generation wanted, [5] reset requests made so far, [8:] grabbed
                    point numbers
  <prefix>_reset<k>.npz  Houdini -> solver.  reset request k (1, 2, ...): gen, idx (K,) point numbers of that
                    generation, pos (K,3) where they go; written before ctl[5] becomes k
  <prefix>.tgt  float32[MAXG,4]  Houdini -> solver.  target position and weight (0..1) per grabbed point
  <prefix>.sew  int32[4+2*MAXP]  Houdini -> solver.  [0] write counter, [1] number of pairs, [2] generation the point
                    numbers belong to, [3] rows of the .zms file, [4:] the pairs
  <prefix>.zms  float32[MAXZ,2]  Houdini -> solver, written inside the same write counter as .sew (count in .sew [3]):
                    the zippers' weight, [point, kg] rows added to those points' mass (garment_zipper.live: teeth and
                    tapes along each zipper, its slider and puller where the slider is now, its stoppers).  Missing:
                    no zipper weight.
  <prefix>.swp  float32[MAXP,16]  Houdini -> solver, written inside the same write counter as .sew: each pair's Seamline
                    Property (PROPS names the columns; garment_shape._seam_props makes them): the fold hinge (a
                    triangle of each side at the pair's point, counter-clockwise in pattern space, so its normal is the
                    front of the pattern, and a point of it off the seam: the wing), fold spring and target bend, the
                    next and previous point of each side along the seam (tension springs, hinge direction), tension
                    spring and rest lengths, sublayer offset.  Missing (older tests): no fold, tension or sublayer.
  <prefix>.cst  float32[CSTN]  Houdini -> solver, live (no new generation): Pins and Tacks (garment_pin).  [0] write
                    counter, [1] generation the point numbers belong to, [2] pins, [3] tacks, then MAXPIN rows (point,
                    x, y, z): a pinned point is kinematic and goes to (x, y, z) at most MAXSTEP a frame (a pin moved by
                    drag or gizmo, a pin on the avatar following it); then MAXTACK rows of TACKW: a0 a1 a2 wa0 wa1 wa2
                    b0 b1 b2 wb0 wb1 wb2 bx by bz length, a tack from the point of triangle a (weights wa) to the point
                    of triangle b, or (b0 < 0) to the fixed point (bx, by, bz) on the avatar: a thread of `length` m,
                    a one-sided spring of SPRING N/m (tack_force) that pulls only while it is longer, its rest closing
                    from the present distance at CLOSE as a seam's.  Missing: no pins or tacks.
Files of one generation, made by the solver:
  <prefix>_<g>.hdr  int32[16]  [0] write counter (odd while the solver is writing), [1] frame, [2] step time in
                    microseconds, [3] control counter that this frame used, [4] point count, [5] edge/rest max * 1000,
                    [6] 1 while the solver runs this generation, 2 after it has ended or moved on, [7] widest seam in
                    1/10 mm, [8] 1 while the cloth rests (the solver sleeps until something changes), [9] write
                    counter of the seam file that this frame used, [10] reset requests applied so far, [11] write
                    counter of the .cst file that this frame used, [12] longest tack past its thread length in
                    1/10 mm, [13] pinned points, [14] tacks, [15] hooks of Hook & Loop holding a loop
  <prefix>_<g>.pos  float32[N,3]  point positions of frame hdr[1]
Both sides read with the counter checked before and after, so a half-written frame is never used."""
import os, time
import numpy as np

MAXG = 4096                                                 # grabbed points at most (Advanced Pinch with a wide Grab Radius)
# Garment Sim's solver settings (its parameters of the same names), written into each generation's npz; a changed one
# makes a new generation.  Metres, seconds, m/s^2.  MD's names and defaults: Skin Offset 3 mm, collision thickness
# 1.5 mm a side, ground on, gravity -9800 mm/s^2 (docs/md_comparison.md 333, 604, 261, 484).
#   Simulation Properties (484): Time Step (simulated seconds a frame), Simulations Per Frame (substeps), solver
#     (nonlinear) iterations and CG iterations a substep, Nonlinear Simulation (off: one linear solve a substep), Air
#     Damping (velocity lost per second, e^-c), Avatar-Cloth Collision Detection, Self-Collision Detection.
#   CG Iterations 15 (Newton's example: 10): with 10 a resting garment could keep swinging for ever, a limit cycle of
#     the under-converged solve (the starter on a flat body: 3 of 4 runs still moved after 1,500 frames, one front-panel
#     mode of period 20 frames, 1 - 1.5 mm, not in contact; Air Damping 0.5 made it worse, while CG 15 or 20, 8 nonlinear
#     iterations or 20 substeps all rested, CG 15 in 7 of 7 runs within 750 frames at 11.5 ms a frame instead of
#     8.4: research/garment_probes/zl_flat_rest*.out, garment_performance.md).
#   Avatar Static / Kinetic Friction (334): garment_contact.body_contact, each mixed with the fabric's Friction as
#     sqrt(fabric * avatar) like Newton's own mixing; the defaults keep Newton's example coefficient 0.45 (MD's
#     defaults not checked).
#   Default_Fabric (575): Density g/m^2, Stretch Weft / Warp and Shear (Style3D tri_aniso_ke, N/m), Bending Weft /
#     Warp (edge_aniso_ke), Friction, and Collision Thickness above: Newton's Style3D example values.
#   Buckling Ratio / Buckling Stiffness (598, 599), percent: an edge whose bend passes the buckling curvature
#     (1 - ratio / 100) x BUCKLE_CURV gives way: past it, its bending stiffness falls to Buckling Stiffness percent of
#     itself (0 ratio: no buckling).  A curvature, not an angle, so the mesh size does not change it: an edge's bend
#     angle is the curvature times its width across (the mean height of its two triangles over it).  An angle of 9
#     degrees an edge (Ratio 90 of a right angle) was never reached by a stiff square draped over a box (bends 5.5
#     degrees at the 95th percentile, 7.4 at the 99th on 1.5 cm edges) and it hung as without buckling.  Friction is also the cloth-against-cloth coefficient (602), mixed between two
#     fabrics as sqrt(a x b).
SETTINGS = {"selfcollide": 0, "skinoffset": 0.003, "thickness": 0.0015, "ground": 1, "groundheight": 0.0, "gravity": -9.81,
            "avatarcollide": 1, "staticfriction": 0.45, "kineticfriction": 0.45,
            "timestep": 1.0 / 60.0, "substeps": 10, "iterations": 4, "cgiterations": 15, "nonlinear": 1, "airdamping": 0.0,
            "density": 300.0, "stretchweft": 100.0, "stretchwarp": 100.0, "shear": 10.0, "bendweft": 2.0e-5, "bendwarp": 1.0e-5,
            "fabricfriction": 0.45, "bucklingratio": 0.0, "bucklingstiffness": 100.0, "avatarthickness": 0.0,
            "internaldamping": 0.0, "nonlinearcomplete": 0,
            "pinchoverride": 0, "pinchairdamping": 10.0, "pinchgravity": 1.0, "pinchfriction": 1.0,
            "velcrocapture": 0.006, "velcrobreak": 0.03, "velcrostiffness": 2000.0}
FABRIC = ("density", "stretchweft", "stretchwarp", "shear", "bendweft", "bendwarp", "fabricfriction", "thickness",
          "bucklingratio", "bucklingstiffness", "internaldamping")   # Default_Fabric
# Internal Damping (600), a fabric's, 0 - 100: stiffness-proportional (Rayleigh) damping of the stretch: every mesh
# edge has a dashpot along it, c = damping x IDAMP_BETA s x the fabric's stretch stiffness (N s/m), against the rate
# its length changes, implicitly (damp_force).  A stretch mode of angular frequency w is damped by the ratio
# damping x IDAMP_BETA x w / 2: the bounce and jiggle of springy cloth die down; bending, folding and the motion
# of the garment as a whole are not slowed (Air Damping does that).
IDAMP_BETA = 0.001
# Complete Nonlinear Simulation (262): twice the nonlinear and CG iterations (at least 8 and 30) and stiffening of
# each mesh edge past its rest length (stiffen_force): K eps^2 along it, K = NL_GAIN x the fabric's stretch x rest
# length, so the stretch stiffness grows as 1 + 2 NL_GAIN eps with the strain eps (a woven fabric locking up).
NL_GAIN = 20.0
# Air Pressure (509): tri_pressure (T,) Pa on each triangle (garment_shape._gather: a panel's Pressure, its sign
# turned so it pushes out of the closed group of panels it is sewn into), p x area along the triangle's front normal,
# a third on each point (pressure_force), faded in over PRESS_RAMP frames once the seams have closed.
PRESS_RAMP = 30
# Steam (467): point_steam (N,) a factor of the rest shape at each point (< 1 shrinks, > 1 stretches): Newton gets each
# triangle's own rest (its pattern triangle scaled by its points' mean factor; add_cloth_mesh takes per-face panel
# triangles), and the per-point uses (buckling, edge rest lengths) a refit of the pattern positions (steam_rest).
# Hook & Loop (374): velcro_points (V,2) [point, kind 1 hook / 2 loop]: each frame a free hook within Velcro Capture
# (m) of a loop of another panel takes hold of the nearest one, a spring of Velcro Stiffness N/m whose rest closes to
# twice the collision thickness as a seam's; one pulled past Velcro Break (m) lets go (printed, hdr[15] the holds).
MAXV = 4096
# Lacing (479): lace_points (E,) the eyelet points of every lace in its order, lace_ranges (C,2), lace_params (C,2)
# [length m, stiffness N/m]: a cable through its eyelets (lace_force) whose length S (the sum of its spans) is held to
# its rest, which closes from S to the lace length at LACE_CLOSE m/s: tension k (S - rest) pulls each eyelet along
# the sum of the unit vectors to its neighbours (the Gauss-Newton matrix k g g^T, its coupling in lace_mul).
LACE_CLOSE = 0.5
# Pinching Simulation Override (481): while points are grabbed, Air Damping becomes Pinch Air Damping, gravity and the
# friction are scaled by Pinch Gravity / Pinch Friction; all come back when they are let go (printed).
BUCKLE_CURV = 20.0                                          # 1/m: the buckling curvature at Buckling Ratio 0+ (5 cm radius; 0 itself: off)
# Reinforcement of a generation (garment_fabric.reinforce, all optional in the npz): point_grain (N,) radians each
# point's panel turns its weft / warp axes by (Edit Texture: Grainline); tri_scale (T, 4) multipliers of each
# triangle's Stretch-Weft, Stretch-Warp, Shear and Bending (Strengthen, Bond, Seam Taping; an edge takes the larger of
# its two triangles'); tri_density (T,) g/m^2 added (Bond); hinges (H, 8) x0 x1 u v wing_a wing_b k bend: folds of
# internal lines (Fold Pattern) as the seams' fold hinge (fold below), k N/m at the wings, bend radians (pi - Fold Angle);
# elastic (E, 4) x0 x1 rest k: Elastic of an outline segment or internal line (garment_pleats), a spring on each mesh
# edge along it pulling it to `rest` (Ratio times its pattern length) with k N/m (elastic_force).
# Buttons (garment_trim.solver_trim, optional in the npz): point_mass_add (N,) kg each point carries of the buttons on
# it (Button Weight); button_links (L, 16) a0 a1 a2 wa0 wa1 wa2 b0 b1 b2 wb0 wb1 wb2 gmin gmax k sign: a fastened
# button (its place on its panel, the triangle a counter-clockwise in pattern space: its normal the front) and its
# buttonhole's Bind Position b on the other panel.  b is held on the button's line, along a's front normal times sign,
# between gmin and gmax (the layers' collision thicknesses, plus the thread length): a spring of k N/m on the error
# (button_force), whose rest length closes at CLOSE as a seam's does.
# OBJ trims (garment_objtrim.solver_arrays, optional in the npz; their weight is in point_mass_add): trim_points (Q,) the
# cloth points of each trim's footprint, trim_rest (Q,3) where they lie in the trim's space, trim_ranges (C,2) each
# trim's [start, end) in them, trim_params (C,8) [k N/m a point, freeze, collide, collision thickness, static and
# kinetic friction, 0, 0], trim_spheres (S,4) centre (trim space) and radius of the spheres covering a colliding trim,
# trim_sphere_cluster (S,) their trim, trim_mesh_points / trim_mesh_tris / trim_mesh_ranges (C,4) each colliding trim's
# mesh in trim space, trim_point_cluster (N,) the trim each cloth point lies under (not collided with it),
# point_fixed (F,) the points of Freeze trims (kinematic: they stay).  Each
# nonlinear iteration fits each footprint's rigid motion (trim_fit: centroid and the rotation of the polar
# decomposition, wp.svd3) and pulls its points to it (trim_pull, Stiffness); a colliding trim's mesh pushes the cloth
# that is not under it (trim_contact: the cloth point in trim space against the mesh, with the trim's friction; the push
# goes back to its footprint) and its spheres are pushed out of the body and the ground (trim_body).
TRIM_KC = 1.0e3                                             # N/m: a cloth point against a trim's sphere
TRIM_KB = 1.0e4                                             # N/m: a trim's sphere against the body or the ground (shared by its footprint)
TRIM_DMAX = 0.01                                            # m: a trim contact's depth is held to this
# Layers, Freeze, Deactivate, Shrinkage, colliders and several garments (garment_layer.solver_arrays, all optional in
# the npz): point_layer (N,) each point's panel's Layer (MD's Use Layer: higher is further out), point_front (N,) +1 / -1
# its panel's front (-1: Flip Normal), point_state (N,) 1 deactivated (no cloth contact at all: other cloth passes
# through; kinematic), 2 frozen (kinematic, still collides), point_shrink (N, 2) Shrinkage Weft / Warp as factors of
# the rest shape along the panel's weft and warp (its grain turned), point_garment (N,) the garment of each point when
# Garment Sim simulates several in one model.  Contacts between layers push the higher layer to the outer side of the
# lower (garment_contact.vf_contact); with Cloth Against Cloth off, points of different layers, frozen
# state or garments still collide (contact mode 1).  prop_vertices / prop_indices / prop_ranges (C, 4) v0 v1 f0 f1 /
# prop_params (C, 2) active, collision thickness: the static colliders of Garment Sim's fourth input (other avatars,
# props), each a mesh shape whose margin is its collision thickness (avatarthickness: the body's)
# Wind Controller (garment_wind.solver_array, optional in the npz): wind (W, WINDW) rows [type (0 planar, 1 spherical),
# position xyz, direction xyz, strength m/s, decay 1/m, infinite, frequency Hz, turbulence]: the air's velocity at a
# triangle's centre c is strength x s(t) x falloff along the direction (planar) or away from the position (spherical),
# falloff exp(-decay x distance) (planar: the distance in front of its plane, nothing behind it; infinite: 1 everywhere),
# s(t) = 0.5 + 0.5 cos(2 pi f t) with a frequency (1 without), plus turbulence x strength x curl noise; each triangle
# takes WIND_DRAG x area x ((v_wind - v_cloth) . n) n, a third on each point (wind_force).  Animation keys (optional):
# wind_times (K,) simulated seconds and wind_keys (K, W, WINDW): the rows each frame are interpolated linearly at the
# simulated time (held before the first and after the last)
WIND_DRAG = 1.2                                             # N s / m^3: air drag per m^2 of cloth and m/s of air across it
WINDW = 12
FOLD_UNIT = 5.0                                             # N/m at the wings per unit of an internal line's Fold Strength (MD 0 - 20: 100 N/m at 20, the seams' strongest)
DEFAULT_FABRIC = "Default_Fabric"
# Fabric List (575): more fabrics than Default_Fabric, each with the values of FABRIC; a panel names its fabric (Garment
# Pattern), so the panels of one garment are simulated with different fabrics at once.  A generation's npz carries
# fabric_table (F, len(FABRIC)) in FABRIC's order (row 0 Default_Fabric), fabric_names (F,), tri_fabric (T,) and
# point_fabric (N,), the row of each triangle / point: stretch, shear and bending per triangle and edge (Style3D's own
# per-element stiffness), mass per point from each triangle's density, body friction per point mixed with its fabric's
# Friction; Collision Thickness reaches the solver through thickness_points (garment_shape._gather).
# Simulation Properties > Preset (MD: Normal, Animation (Stable), Fitting (accurate fabric)).  Normal is the default
# above; Animation doubles the substeps (stabler contacts for moving avatars) and damps a little; Fitting solves each
# substep more exactly (more nonlinear and CG iterations) and damps the motion so the garment settles on the body.
PRESETS = {"normal": {"timestep": 1.0 / 60.0, "substeps": 10, "iterations": 4, "cgiterations": 15, "nonlinear": 1, "airdamping": 0.0},
           "animation": {"timestep": 1.0 / 60.0, "substeps": 20, "iterations": 4, "cgiterations": 10, "nonlinear": 1, "airdamping": 0.5},
           "fitting": {"timestep": 1.0 / 60.0, "substeps": 10, "iterations": 10, "cgiterations": 20, "nonlinear": 1, "airdamping": 2.0}}
BODY_REACH = 0.05                                           # m past a collider's thickness + Skin Offset its contacts are found (solve)
# Moving avatar (garment_anim, optional in the npz; MD: Pose / Motion open, OBJ morphing, Animation Import, Record):
# body_anim (K, B, 3) the body's points at the simulated times body_anim_times (K,) s (the first 0), the same
# triangles as body_vertices.  Each frame the body mesh shape gets the positions at the frame's end time (interpolated
# linearly, held after the last key) and their velocity over the frame (Warp's mesh velocities: the contacts' body
# velocity, so friction carries the cloth along a moving arm), then its BVH is refitted; the cloth does not count as
# resting while the body still moves.  anim_stop (s): the solver ends there ("animation end").  record 1: every frame's
# positions (and the first, at time 0) are appended to <prefix>_<g>.rec (float32 N x 3 a frame) and the simulated times
# to <prefix>_<g>.rect (float32), the cache garment_anim.read_record reads.
# Keyed simulation parameters (MD 2025.0 Keyframe Animation; garment_anim.param_keys): param_times (K,) s, param_keys
# (K, len(PARAMS)), param_mask (len(PARAMS),) 1 for the keyed ones, interpolated linearly each frame: gravity (a factor
# of Gravity), pressure (a factor of every panel's Air Pressure), shrinkweft / shrinkwarp (factors of every triangle's
# rest shape along weft / warp, on the triangles' rest matrices and areas Style3D reads each step; its system matrix
# keeps the first rest shape as the preconditioner), airdamping (Air Damping, 1/s).
PARAMS = ("gravity", "pressure", "shrinkweft", "shrinkwarp", "airdamping")
MAXP = 4096                                                 # seam point pairs; more are not sewn (garment_shape warns)
MAXZ = 2 * MAXP                                             # zipper weight rows (.zms)
HDR, CTL, SEW = 16, 8 + MAXG, 4 + 2 * MAXP
MAXPIN, MAXTACK, TACKW = 4096, 2048, 16                     # pins and tacks of the .cst file
TACK_SLACK = 0.002                                          # m: a tack this near its thread length counts as taut for the substep
CSTN = 4 + 4 * MAXPIN + TACKW * MAXTACK
# Seamline Property per seam pair (the .swp file), column names: ua va ia / ub vb ib the triangle of side a / b on the
# seam segment from this pair's point to the next (the other two points counter-clockwise in pattern space, and the one
# off the seam: the wing; -1: none), fk fold stiffness (N/m at the wings, 0: no fold), fbend target bend (radians: pi -
# Fold Angle; 0 flat, + toward the front), an bn the next point of each side along the seam, resta restb the tension
# springs' rest lengths, tk tension spring (N/m, 0: none), off sublayer offset (m, + toward the front of side a), ap bp
# the previous point of each side
PROPS = ("ua", "va", "ia", "ub", "vb", "ib", "fk", "fbend", "an", "bn", "resta", "restb", "tk", "off", "ap", "bp")
NPROP = len(PROPS)
TURNED_K = 100.0                                            # N/m: the fold spring of a Turned seam (Fold Angle 360)
PRESS_K = 4.0                                               # Press: a pressed seam is Turned with this many times its fold spring
PRESS_WIDTH, PRESS_BEND = 0.03, 20.0                        # ... and ironed flat: the triangles within PRESS_WIDTH m of it bend this many times as stiffly


def steam_rest(uv, tris, factor, iters=2000, tol=1e-10):
    """Steam: pattern positions (N,2) refitted so the edges of each triangle are its points' mean factor times their
    pattern vectors, in the least-squares sense (a Poisson problem on the mesh, Jacobi-preconditioned conjugate
    gradients; a tiny pull to the old positions fixes each piece's place).  Points of factor 1 everywhere: unchanged."""
    uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    s = np.asarray(factor, dtype=np.float64).reshape(-1)
    if not len(tris) or np.abs(s - 1.0).max(initial=0.0) < 1e-9:
        return uv.copy()
    st = s[tris].mean(axis=1)
    I = np.concatenate([tris[:, 0], tris[:, 1], tris[:, 2]])
    J = np.concatenate([tris[:, 1], tris[:, 2], tris[:, 0]])
    w = np.concatenate([st, st, st])
    tgt = (uv[J] - uv[I]) * w[:, None]                       # what each edge i -> j should be
    n = len(uv)
    deg = np.bincount(I, minlength=n) + np.bincount(J, minlength=n)
    lam = 1e-6 * max(float(deg.max(initial=1)), 1.0)

    def A(x):
        d = x[J] - x[I]
        out = np.empty_like(x)
        for k in range(2):
            out[:, k] = np.bincount(I, -d[:, k], minlength=n) + np.bincount(J, d[:, k], minlength=n)
        return out + lam * x

    b = np.empty_like(uv)
    for k in range(2):
        b[:, k] = np.bincount(I, -tgt[:, k], minlength=n) + np.bincount(J, tgt[:, k], minlength=n)
    b += lam * uv
    x = uv * s[:, None] + (uv - uv * s[:, None]).mean(axis=0)   # a start near the answer
    M = 1.0 / (deg + lam)
    r = b - A(x)
    z = r * M[:, None]
    p = z.copy()
    rz = float((r * z).sum())
    b2 = max(float((b * b).sum()), 1e-30)
    for _ in range(iters):
        Ap = A(p)
        alpha = rz / max(float((p * Ap).sum()), 1e-300)
        x += alpha * p
        r -= alpha * Ap
        if float((r * r).sum()) < tol * tol * b2:
            break
        z = r * M[:, None]
        rz2 = float((r * z).sum())
        p = z + (rz2 / rz) * p
        rz = rz2
    return x


def no_props(n):
    """(n, NPROP) seam properties that do nothing: no fold, no tension, no sublayer."""
    p = np.zeros((n, NPROP), dtype=np.float32)
    for k in ("ua", "va", "ia", "ub", "vb", "ib", "an", "bn", "ap", "bp"):
        p[:, PROPS.index(k)] = -1.0
    return p


def props_file(prefix, create=False):
    """The .swp file of a session (seam properties of the pairs of .sew)."""
    return np.memmap(prefix + ".swp", dtype=np.float32, mode="w+" if create else "r+", shape=(MAXP, NPROP))


def zmass_file(prefix, create=False):
    """The .zms file of a session (the zippers' weight on points, garment_zipper)."""
    return np.memmap(prefix + ".zms", dtype=np.float32, mode="w+" if create else "r+", shape=(MAXZ, 2))


def cst_file(prefix, create=False):
    """The .cst file of a session (pins and tacks, garment_pin)."""
    return np.memmap(prefix + ".cst", dtype=np.float32, mode="w+" if create else "r+", shape=(CSTN,))


def write_cst(cst, gen, pin_idx, pin_pos, tacks):
    """Houdini side: the pins (point numbers (K,), targets (K,3)) and tacks (M, TACKW) of generation gen.  -> how many
    pins and tacks were dropped (past MAXPIN / MAXTACK)."""
    pin_idx = np.asarray(pin_idx, dtype=np.float32).reshape(-1)
    pin_pos = np.asarray(pin_pos, dtype=np.float32).reshape(-1, 3)
    tacks = np.asarray(tacks, dtype=np.float32).reshape(-1, TACKW)
    n, m = min(len(pin_idx), MAXPIN), min(len(tacks), MAXTACK)
    cst[0] += 1
    cst[1], cst[2], cst[3] = gen, n, m
    if n:
        cst[4:4 + 4 * n] = np.c_[pin_idx[:n], pin_pos[:n]].reshape(-1)
    if m:
        cst[4 + 4 * MAXPIN:4 + 4 * MAXPIN + TACKW * m] = tacks[:m].reshape(-1)
    cst[0] += 1
    cst.flush()
    return len(pin_idx) - n + len(tacks) - m


def read_cst(cst):
    """(counter, generation, pin points (K,), pin targets (K,3), tacks (M, TACKW)) of the .cst file, or None while it is
    written."""
    def copy():
        n, m = int(cst[2]), int(cst[3])
        rows = np.array(cst[4:4 + 4 * n]).reshape(-1, 4)
        t0 = 4 + 4 * MAXPIN
        return int(cst[0]), int(cst[1]), rows[:, 0].astype(np.int64), rows[:, 1:4].copy(), np.array(cst[t0:t0 + TACKW * m]).reshape(-1, TACKW)
    return stable(cst, copy)


def control(prefix, create=False):
    """(ctl, tgt, sew) of a session.  Houdini creates them before it starts the solver."""
    mode = "w+" if create else "r+"
    return (np.memmap(prefix + ".ctl", dtype=np.int32, mode=mode, shape=(CTL,)),
            np.memmap(prefix + ".tgt", dtype=np.float32, mode=mode, shape=(MAXG, 4)),
            np.memmap(prefix + ".sew", dtype=np.int32, mode=mode, shape=(SEW,)))


def stable(counter_arr, copy):
    """Read with the write counter checked before and after.  Returns the value or None."""
    for _ in range(200):
        a = int(counter_arr[0])
        if a & 1:
            continue
        v = copy()
        if int(counter_arr[0]) == a:
            return v
    return None


def attach(prefix, gen=0):
    """Houdini side: the Client once the solver has written the first frame of this generation, None before that.
    Never waits."""
    hdr, pos = "%s_%d.hdr" % (prefix, gen), "%s_%d.pos" % (prefix, gen)
    if not os.path.exists(pos) or os.path.getsize(hdr) != HDR * 4:
        return None
    hdr = np.memmap(hdr, dtype=np.int32, mode="r", shape=(HDR,))
    return Client(prefix, hdr, pos) if int(hdr[6]) == 1 else None


class Client:
    """Houdini side of a running solver."""

    def __init__(self, prefix, hdr, pos):
        self.hdr, self.n = hdr, int(hdr[4])
        self.pos = np.memmap(pos, dtype=np.float32, mode="r", shape=(self.n, 3))
        self.ctl, self.tgt, self.sew = control(prefix)
        self.sent = {}                                      # control counter -> time it was written
        self.latency = []                                   # seconds from a control write to the first frame using it

    def read(self):
        """Positions (N,3) of one whole frame, or None."""
        v = stable(self.hdr, lambda: (int(self.hdr[3]), np.array(self.pos)))
        if v is None:
            return None
        now = time.perf_counter()
        for s in [s for s in self.sent if s <= v[0]]:
            self.latency.append(now - self.sent.pop(s))
        return v[1]

    def beat(self):
        self.ctl[1] += 1

    def send(self, idx, targets, weights=None, quit=False):
        """Grab the points idx and pull them to targets (N,3) with weights (N,) (1: kinematic, the default; less: a
        soft pull, see the module text).  An empty idx releases."""
        send(self.ctl, self.tgt, idx, targets, weights, quit)
        self.sent[int(self.ctl[0])] = time.perf_counter()


def send(ctl, tgt, idx, targets, weights=None, quit=False):
    """Houdini side: write a grab (Client.send) into the control files."""
    n = min(len(idx), MAXG)
    ctl[0] += 1
    ctl[2] = n
    ctl[3] = int(quit)
    if n:
        ctl[8:8 + n] = np.asarray(idx[:n], dtype=np.int32)
        tgt[:n, :3] = np.asarray(targets, dtype=np.float32).reshape(-1, 3)[:n]
        tgt[:n, 3] = 1.0 if weights is None else np.clip(np.asarray(weights, dtype=np.float32).reshape(-1)[:n], 0.0, 1.0)
    ctl[0] += 1


def write_sew(sew, pairs, gen, props=None, swp=None, zmass=None, zms=None):
    """Houdini side: the seams of generation gen are these point pairs (K,2), with their Seamline Property (K, NPROP)
    in the .swp file `swp` (None: no fold, tension or sublayer), and the zippers' weight (M,2) [point, kg] in the .zms
    file `zms` (None: none).  Returns how many pairs were dropped."""
    pairs = np.asarray(pairs, dtype=np.int32).reshape(-1, 2)
    n = min(len(pairs), MAXP)
    sew[0] += 1
    if swp is not None:
        swp[:n] = np.asarray(props, dtype=np.float32).reshape(-1, NPROP)[:n] if props is not None and len(props) >= n else no_props(n)
        swp.flush()
    m = 0
    if zms is not None:
        zm = np.asarray(zmass if zmass is not None else np.zeros((0, 2)), dtype=np.float32).reshape(-1, 2)
        m = min(len(zm), MAXZ)
        zms[:m] = zm[:m]
        zms.flush()
    sew[3] = m
    sew[1], sew[2] = n, gen
    sew[4:4 + 2 * n] = pairs[:n].reshape(-1)
    sew[0] += 1
    return len(pairs) - n


def write_reset(ctl, prefix, gen, idx, pos):
    """Houdini side: put points idx (K,) of generation gen back at pos (K,3) with zero velocity (Reset 3D
    Arrangement).  Returns the request's number."""
    seq = int(ctl[5]) + 1
    np.savez("%s_reset%d.npz" % (prefix, seq), gen=np.int32(gen), idx=np.asarray(idx, dtype=np.int32).reshape(-1),
             pos=np.asarray(pos, dtype=np.float32).reshape(-1, 3))
    ctl[0] += 1
    ctl[5] = seq
    ctl[0] += 1
    return seq


def write_generation(ctl, gen):
    """Houdini side: ask the solver for the model of <prefix>_<gen>.npz; nothing is grabbed in it yet."""
    ctl[0] += 1
    ctl[2], ctl[4] = 0, gen
    ctl[0] += 1


def solve(prefix, idle, ke, eps, until_rest=False, trace=False, frames=0, every=300):
    import gc
    import warp as wp
    import newton
    from newton.solvers import style3d

    wp.config.quiet = True
    wp.init()
    import garment_contact as gc_
    FPS = 60                                                # frames a second shown; each simulates Time Step seconds
    MAXSTEP = 0.015                                         # metres a grabbed point may move per frame
    SPRING, CLOSE = 1.0e4, 4.0                              # seam spring N/m; m/s its rest length shrinks (zn_sew_*.out)
    PULL = 1.0e4                                            # N/m: the spring of a pinched point of weight 1 that is not kinematic (as a seam's)
    FOLDSTEP = 0.5                                          # radians: the fold's bend error is held to this
    CLOSED, GATE = 0.02, 30                                 # gravity waits until the seams are within CLOSED m, GATE frames at most
    REST_SPEED, RESTFRAMES = 1.2e-3, 30                     # the cloth rests when no point moved faster than 1.2 mm/s (simulated) for RESTFRAMES frames
    ACTIVE = int(newton.ParticleFlags.ACTIVE)
    FRAMES, EVERY = frames, every

    @wp.func
    def front(q: wp.array(dtype=wp.vec3), a: int, u: int, v: int):
        # the normal of triangle (a, u, v), counter-clockwise in pattern space: the front of the pattern
        n = wp.cross(q[u] - q[a], q[v] - q[a])
        ln = wp.length(n)
        if ln < 1.0e-12:
            return wp.vec3(0.0, 0.0, 0.0)
        return n / ln

    @wp.kernel
    def seam_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32),
                   count: wp.array(dtype=wp.int32), length: wp.array(dtype=float), w: float, step: float, first: int, active: int,
                   props: wp.array2d(dtype=float), rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # a spring per seam pair whose rest length follows the gap down, at most `step` per substep, to zero:
        # its force goes into the right-hand side of the solve, its diagonal into the matrix once per substep.
        # Sublayer: b is sewn to a point `off` in front of (behind, negative) a, along side a's front normal
        i = wp.tid()
        if i >= count[0]:
            return
        a = pa[i]
        b = pb[i]
        d = q[b] - q[a]
        off = props[i, 13]
        if off != 0.0 and props[i, 0] >= 0.0:
            d = d - off * front(q, a, int(props[i, 0]), int(props[i, 1]))
        dist = wp.length(d)
        rest = length[i]
        if first != 0:
            rest = wp.max(0.0, wp.min(rest, dist) - step)
            length[i] = rest
            if (flags[a] & active) != 0:
                wp.atomic_add(diags, a, w)
            if (flags[b] & active) != 0:
                wp.atomic_add(diags, b, w)
        if dist > 1.0e-9:
            f = d * (w * (dist - rest) / dist)
            wp.atomic_add(rhs, a, f)
            wp.atomic_sub(rhs, b, f)

    @wp.kernel
    def pull_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), idx: wp.array(dtype=wp.int32), anchor: wp.array(dtype=wp.vec3),
                   k: wp.array(dtype=float), count: wp.array(dtype=wp.int32), first: int, active: int,
                   rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Advanced Pinch: a spring from a simulated point to its anchor (a fixed point: no off-diagonal part)
        i = wp.tid()
        if i >= count[0]:
            return
        a = idx[i]
        if (flags[a] & active) == 0:
            return
        wp.atomic_add(rhs, a, (anchor[i] - q[a]) * k[i])
        if first != 0:
            wp.atomic_add(diags, a, k[i])

    @wp.kernel
    def seam_mul(x: wp.array(dtype=wp.vec3), pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32),
                 w: float, hx: wp.array(dtype=wp.vec3)):
        # the springs' off-diagonal part of matrix * x
        i = wp.tid()
        if i >= count[0]:
            return
        a = pa[i]
        b = pb[i]
        wp.atomic_sub(hx, a, x[b] * w)
        wp.atomic_sub(hx, b, x[a] * w)

    @wp.func
    def spring(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), x: int, y: int, k: float, rest: float, first: int, active: int,
               rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        d = q[y] - q[x]
        dist = wp.length(d)
        if dist > 1.0e-9:
            f = d * (k * (dist - rest) / dist)
            wp.atomic_add(rhs, x, f)
            wp.atomic_sub(rhs, y, f)
        if first != 0:
            if (flags[x] & active) != 0:
                wp.atomic_add(diags, x, k)
            if (flags[y] & active) != 0:
                wp.atomic_add(diags, y, k)
        return 0

    @wp.func
    def fold(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), x0: int, x1: int, u: int, v: int, wa: int, wb: int,
             k: float, bend: float, first: int, active: int, rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Fold Seam Line: a hinge on the seam segment x0-x1 of side a between the triangle of side a at it (x0, u, v
        # counter-clockwise in pattern space: its normal n is the front of the pattern, wa its third point) and the
        # wing wb of side b.  The bend (0 flat, toward +pi folded onto the front of side a, toward -pi onto its back) is
        # pulled to `bend` by the energy k/2 (bend - target)^2 (Bridson et al. 2003's bending force with a rest angle):
        # the wings turn about the hinge, the hinge's ends take the opposite forces, so nothing drifts or spins.  The
        # error is held to FOLDSTEP: a full fold (0 or 360) starts as a push straight across
        n = front(q, x0, u, v)
        if wp.length(n) < 0.5:
            return 0
        e = q[x1] - q[x0]
        le = wp.length(e)
        if le < 1.0e-9:
            return 0
        t = e / le
        da = q[wa] - q[x0]
        pa_ = da - t * wp.dot(da, t)
        ra = wp.length(pa_)
        db = q[wb] - q[x0]
        pb_ = db - t * wp.dot(db, t)
        rb = wp.length(pb_)
        if ra < 1.0e-9 or rb < 1.0e-9:
            return 0
        xa = pa_ / ra
        now = wp.atan2(wp.dot(pb_, n), -wp.dot(pb_, xa))
        err = now - bend
        # past the full fold (atan2 turned over): back the short way.  A full fold itself (0: +pi, 360: -pi, as
        # Pleats makes them) is pi from flat either way, so which side it went was chance: for it only an error past
        # 3/2 pi turns over, so from flat it goes through flat to its own side whichever way the wing first twitches
        lim = wp.pi
        if wp.abs(bend) > wp.pi - 1.0e-3:
            lim = 1.5 * wp.pi
        if err > lim:
            err = err - 2.0 * wp.pi
        if err < -lim:
            err = err + 2.0 * wp.pi
        err = wp.clamp(err, -FOLDSTEP, FOLDSTEP)
        kt = k * ra * rb                                    # N m / rad: k N/m at the wings
        tb = wp.sin(now) * xa + wp.cos(now) * n             # where wing b goes as the bend grows
        f2 = n * (-kt * err / ra)                           # - k_theta err d(bend)/d(wa)
        f3 = tb * (-kt * err / rb)                          # - k_theta err d(bend)/d(wb)
        s2 = wp.dot(da, t) / le
        s3 = wp.dot(db, t) / le
        wp.atomic_add(rhs, wa, f2)
        wp.atomic_add(rhs, wb, f3)
        wp.atomic_sub(rhs, x0, f2 * (1.0 - s2) + f3 * (1.0 - s3))
        wp.atomic_sub(rhs, x1, f2 * s2 + f3 * s3)
        if first != 0:
            if (flags[wa] & active) != 0:
                wp.atomic_add(diags, wa, k)
            if (flags[wb] & active) != 0:
                wp.atomic_add(diags, wb, k)
            if (flags[x0] & active) != 0:
                wp.atomic_add(diags, x0, k)
            if (flags[x1] & active) != 0:
                wp.atomic_add(diags, x1, k)
        return 0

    @wp.kernel
    def seam_extra(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32),
                   count: wp.array(dtype=wp.int32), props: wp.array2d(dtype=float), first: int, active: int,
                   rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Seamline Property of each pair: the fold hinge from this pair to the next (side a's segment, side a's
        # triangle on it against side b's) and the tension springs along the seam on both sides (Ease / Stretch rest
        # length times Ratio)
        i = wp.tid()
        if i >= count[0]:
            return
        a = pa[i]
        b = pb[i]
        fk = props[i, 6]
        if fk > 0.0 and props[i, 0] >= 0.0 and props[i, 5] >= 0.0 and props[i, 8] >= 0.0:
            fold(q, flags, a, int(props[i, 8]), int(props[i, 0]), int(props[i, 1]), int(props[i, 2]), int(props[i, 5]),
                 fk, props[i, 7], first, active, rhs, diags)
        tk = props[i, 12]
        if tk > 0.0:
            if props[i, 8] >= 0.0:
                spring(q, flags, a, int(props[i, 8]), tk, props[i, 10], first, active, rhs, diags)
            if props[i, 9] >= 0.0:
                spring(q, flags, b, int(props[i, 9]), tk, props[i, 11], first, active, rhs, diags)

    @wp.kernel
    def elastic_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), el: wp.array2d(dtype=float), count: int, first: int,
                      active: int, rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Elastic: the mesh edge x0-x1 along an elastic line pulled (or pushed, Ratio over 100 %) to its rest length
        i = wp.tid()
        if i >= count:
            return
        spring(q, flags, int(el[i, 0]), int(el[i, 1]), el[i, 3], el[i, 2], first, active, rhs, diags)

    @wp.kernel
    def elastic_mul(x: wp.array(dtype=wp.vec3), el: wp.array2d(dtype=float), count: int, hx: wp.array(dtype=wp.vec3)):
        # the off-diagonal part of elastic_force's springs
        i = wp.tid()
        if i >= count:
            return
        a = int(el[i, 0])
        b = int(el[i, 1])
        k = el[i, 3]
        wp.atomic_sub(hx, a, x[b] * k)
        wp.atomic_sub(hx, b, x[a] * k)

    @wp.kernel
    def hinge_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), hinges: wp.array2d(dtype=float), count: int, first: int,
                    active: int, rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Fold Pattern: an internal line's fold, the seams' hinge (fold above) on each mesh edge of the line between the
        # triangles on its two sides (one panel: the same front, so the side called a does not matter)
        i = wp.tid()
        if i >= count:
            return
        fold(q, flags, int(hinges[i, 0]), int(hinges[i, 1]), int(hinges[i, 2]), int(hinges[i, 3]), int(hinges[i, 4]), int(hinges[i, 5]),
             hinges[i, 6], hinges[i, 7], first, active, rhs, diags)

    @wp.kernel
    def buckle_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), be: wp.array2d(dtype=wp.int32), bw: wp.array(dtype=wp.vec4),
                     bk: wp.array(dtype=float), bg: wp.array(dtype=float), bs: wp.array(dtype=float), active: int,
                     rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
        # Buckling Ratio / Stiffness: the part (1 - Buckling Stiffness) of an edge's bending stiffness, on Style3D's own
        # bending (Bergou et al. 2006: E = k/2 |g|^2, g = sum w_j x_j over the edge's 4 points) but saturated: past the
        # buckling bend (|g| = bg) its force stays at k bg, so the stiffness falls to Style3D's part alone (Buckling
        # Stiffness); a secant stiffness k s (s = min(1, bg / |g|)) in the solve
        i = wp.tid()
        g = wp.vec3(0.0)
        for j in range(4):
            g = g + bw[i][j] * q[be[i, j]]
        lg = wp.length(g)
        s = float(1.0)
        if lg > bg[i]:
            s = bg[i] / lg
        bs[i] = s
        k = bk[i] * s
        for j in range(4):
            p = be[i, j]
            wp.atomic_add(rhs, p, g * (-k * bw[i][j]))
            if (flags[p] & active) != 0:
                wp.atomic_add(hd, p, wp.identity(3, float) * (k * bw[i][j] * bw[i][j]))

    @wp.kernel
    def buckle_mul(x: wp.array(dtype=wp.vec3), be: wp.array2d(dtype=wp.int32), bw: wp.array(dtype=wp.vec4), bk: wp.array(dtype=float),
                   bs: wp.array(dtype=float), hx: wp.array(dtype=wp.vec3)):
        # the off-diagonal blocks k s w_i w_j of buckle_force, times x
        i = wp.tid()
        gx = wp.vec3(0.0)
        for j in range(4):
            gx = gx + bw[i][j] * x[be[i, j]]
        k = bk[i] * bs[i]
        for j in range(4):
            wp.atomic_add(hx, be[i, j], (gx - bw[i][j] * x[be[i, j]]) * (k * bw[i][j]))

    @wp.kernel
    def button_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), bl: wp.array2d(dtype=float), blen: wp.array(dtype=float),
                     count: int, step: float, first: int, active: int, rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # a fastened button: the buttonhole's Bind Position xb held on the button's line through xa (its place on its
        # panel) along that panel's front normal, between gmin and gmax from it (free inside: the thread's slack)
        i = wp.tid()
        if i >= count:
            return
        a0 = int(bl[i, 0])
        a1 = int(bl[i, 1])
        a2 = int(bl[i, 2])
        b0 = int(bl[i, 6])
        b1 = int(bl[i, 7])
        b2 = int(bl[i, 8])
        wa0 = bl[i, 3]
        wa1 = bl[i, 4]
        wa2 = bl[i, 5]
        wb0 = bl[i, 9]
        wb1 = bl[i, 10]
        wb2 = bl[i, 11]
        k = bl[i, 14]
        xa = q[a0] * wa0 + q[a1] * wa1 + q[a2] * wa2
        xb = q[b0] * wb0 + q[b1] * wb1 + q[b2] * wb2
        nrm = front(q, a0, a1, a2) * bl[i, 15]
        d = xb - xa
        s = wp.dot(d, nrm)
        fn = float(0.0)
        if s < bl[i, 12]:
            fn = s - bl[i, 12]
        if s > bl[i, 13]:
            fn = s - bl[i, 13]
        e = d - nrm * s + nrm * fn
        dist = wp.length(e)
        rest = blen[i]
        if first != 0:
            rest = wp.max(0.0, wp.min(rest, dist) - step)
            blen[i] = rest
            if (flags[a0] & active) != 0:
                wp.atomic_add(diags, a0, k * wa0 * wa0)
            if (flags[a1] & active) != 0:
                wp.atomic_add(diags, a1, k * wa1 * wa1)
            if (flags[a2] & active) != 0:
                wp.atomic_add(diags, a2, k * wa2 * wa2)
            if (flags[b0] & active) != 0:
                wp.atomic_add(diags, b0, k * wb0 * wb0)
            if (flags[b1] & active) != 0:
                wp.atomic_add(diags, b1, k * wb1 * wb1)
            if (flags[b2] & active) != 0:
                wp.atomic_add(diags, b2, k * wb2 * wb2)
        if dist > 1.0e-9:
            f = e * (k * (dist - rest) / dist)
            wp.atomic_add(rhs, a0, f * wa0)
            wp.atomic_add(rhs, a1, f * wa1)
            wp.atomic_add(rhs, a2, f * wa2)
            wp.atomic_sub(rhs, b0, f * wb0)
            wp.atomic_sub(rhs, b1, f * wb1)
            wp.atomic_sub(rhs, b2, f * wb2)

    @wp.kernel
    def button_mul(x: wp.array(dtype=wp.vec3), bl: wp.array2d(dtype=float), count: int, hx: wp.array(dtype=wp.vec3)):
        # the off-diagonal part of button_force's spring (on xb - xa, the weights spreading it), times x
        i = wp.tid()
        if i >= count:
            return
        a0 = int(bl[i, 0])
        a1 = int(bl[i, 1])
        a2 = int(bl[i, 2])
        b0 = int(bl[i, 6])
        b1 = int(bl[i, 7])
        b2 = int(bl[i, 8])
        wa0 = bl[i, 3]
        wa1 = bl[i, 4]
        wa2 = bl[i, 5]
        wb0 = bl[i, 9]
        wb1 = bl[i, 10]
        wb2 = bl[i, 11]
        k = bl[i, 14]
        xa = x[a0] * wa0 + x[a1] * wa1 + x[a2] * wa2
        xb = x[b0] * wb0 + x[b1] * wb1 + x[b2] * wb2
        wp.atomic_add(hx, a0, (xa - x[a0] * wa0 - xb) * (k * wa0))
        wp.atomic_add(hx, a1, (xa - x[a1] * wa1 - xb) * (k * wa1))
        wp.atomic_add(hx, a2, (xa - x[a2] * wa2 - xb) * (k * wa2))
        wp.atomic_add(hx, b0, (xb - x[b0] * wb0 - xa) * (k * wb0))
        wp.atomic_add(hx, b1, (xb - x[b1] * wb1 - xa) * (k * wb1))
        wp.atomic_add(hx, b2, (xb - x[b2] * wb2 - xa) * (k * wb2))

    @wp.kernel
    def extra_mul(x: wp.array(dtype=wp.vec3), pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32),
                  props: wp.array2d(dtype=float), hx: wp.array(dtype=wp.vec3)):
        # the off-diagonal part of seam_extra's tension springs (along each side); the fold's diagonal alone
        i = wp.tid()
        if i >= count[0]:
            return
        a = pa[i]
        b = pb[i]
        tk = props[i, 12]
        if tk > 0.0:
            if props[i, 8] >= 0.0:
                n = int(props[i, 8])
                wp.atomic_sub(hx, a, x[n] * tk)
                wp.atomic_sub(hx, n, x[a] * tk)
            if props[i, 9] >= 0.0:
                n = int(props[i, 9])
                wp.atomic_sub(hx, b, x[n] * tk)
                wp.atomic_sub(hx, n, x[b] * tk)

    @wp.kernel
    def trim_fit(q: wp.array(dtype=wp.vec3), qp: wp.array(dtype=wp.vec3), tp: wp.array(dtype=wp.int32), rest: wp.array(dtype=wp.vec3),
                 ranges: wp.array2d(dtype=wp.int32), rbar: wp.array(dtype=wp.vec3), dt: float,
                 tR: wp.array(dtype=wp.mat33), txb: wp.array(dtype=wp.vec3), tv: wp.array(dtype=wp.vec3)):
        # OBJ trim: the rigid motion that fits its footprint now (Mueller et al. 2005's shape matching: the centroid
        # and the rotation of the polar decomposition of sum (x - xb)(r - rb)^T), and the footprint's velocity
        c = wp.tid()
        s = ranges[c, 0]
        e = ranges[c, 1]
        xb = wp.vec3(0.0)
        xpb = wp.vec3(0.0)
        for j in range(s, e):
            xb = xb + q[tp[j]]
            xpb = xpb + qp[tp[j]]
        m = float(e - s)
        xb = xb / m
        xpb = xpb / m
        A = wp.mat33(0.0)
        for j in range(s, e):
            A = A + wp.outer(q[tp[j]] - xb, rest[j] - rbar[c])
        U = wp.mat33()
        sig = wp.vec3()
        V = wp.mat33()
        wp.svd3(A, U, sig, V)
        R = wp.mul(U, wp.transpose(V))
        if wp.determinant(R) < 0.0:                          # a reflection: turn the axis of the smallest singular value round
            dv = wp.vec3(-1.0, 1.0, 1.0)
            if sig[1] <= sig[0] and sig[1] <= sig[2]:
                dv = wp.vec3(1.0, -1.0, 1.0)
            if sig[2] <= sig[0] and sig[2] <= sig[1]:
                dv = wp.vec3(1.0, 1.0, -1.0)
            R = wp.mul(wp.mul(U, wp.diag(dv)), wp.transpose(V))
        tR[c] = R
        txb[c] = xb
        tv[c] = (xb - xpb) / dt

    @wp.kernel
    def trim_pull(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), tp: wp.array(dtype=wp.int32), tc: wp.array(dtype=wp.int32),
                  rest: wp.array(dtype=wp.vec3), rbar: wp.array(dtype=wp.vec3), params: wp.array2d(dtype=float),
                  tR: wp.array(dtype=wp.mat33), txb: wp.array(dtype=wp.vec3), first: int, active: int,
                  rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # each footprint point pulled to where the trim's rigid fit puts it (Stiffness)
        j = wp.tid()
        p = tp[j]
        if (flags[p] & active) == 0:
            return
        c = tc[j]
        k = params[c, 0]
        if k <= 0.0:
            return
        target = wp.mul(tR[c], rest[j] - rbar[c]) + txb[c]
        wp.atomic_add(rhs, p, (target - q[p]) * k)
        if first != 0:
            wp.atomic_add(diags, p, k)

    @wp.func
    def trim_share(tp: wp.array(dtype=wp.int32), flags: wp.array(dtype=wp.int32), s: int, e: int, f: wp.vec3, H: wp.mat33, active: int,
                   rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
        # a force on a trim: shared by its footprint's points (a rigid piece)
        m = float(e - s)
        for j in range(s, e):
            p = tp[j]
            if (flags[p] & active) != 0:
                wp.atomic_add(rhs, p, f / m)
                wp.atomic_add(hd, p, H / m)
        return 0

    @wp.kernel
    def trim_body(tp: wp.array(dtype=wp.int32), flags: wp.array(dtype=wp.int32), ranges: wp.array2d(dtype=wp.int32), rbar: wp.array(dtype=wp.vec3),
                  params: wp.array2d(dtype=float), sph: wp.array2d(dtype=float), sc: wp.array(dtype=wp.int32),
                  tR: wp.array(dtype=wp.mat33), txb: wp.array(dtype=wp.vec3), ground: int, gh: float, body: int, mesh: wp.uint64,
                  active: int, rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
        # a colliding trim's sphere out of the ground and the body
        i = wp.tid()
        c = sc[i]
        if params[c, 1] != 0.0:
            return
        w = wp.mul(tR[c], wp.vec3(sph[i, 0], sph[i, 1], sph[i, 2]) - rbar[c]) + txb[c]
        r = sph[i, 3] + params[c, 3]
        s = ranges[c, 0]
        e = ranges[c, 1]
        if ground != 0:
            depth = gh + r - w[1]
            if depth > 0.0:
                n = wp.vec3(0.0, 1.0, 0.0)
                trim_share(tp, flags, s, e, n * (TRIM_KB * wp.min(depth, TRIM_DMAX)), wp.outer(n, n) * TRIM_KB, active, rhs, hd)
        if body != 0:
            hit = wp.mesh_query_point_sign_normal(mesh, w, r + 0.05)
            if hit.result:
                cp = wp.mesh_eval_position(mesh, hit.face, hit.u, hit.v)
                d = w - cp
                dist = wp.length(d)
                if dist > 1.0e-9:
                    n = d / dist * hit.sign
                    depth = r - dist * hit.sign
                    if depth > 0.0:
                        trim_share(tp, flags, s, e, n * (TRIM_KB * wp.min(depth, TRIM_DMAX)), wp.outer(n, n) * TRIM_KB, active, rhs, hd)

    @wp.kernel
    def trim_contact(q: wp.array(dtype=wp.vec3), qp: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), radius: wp.array(dtype=float),
                     pcl: wp.array(dtype=wp.int32), tp: wp.array(dtype=wp.int32), ranges: wp.array2d(dtype=wp.int32), rbar: wp.array(dtype=wp.vec3),
                     params: wp.array2d(dtype=float), c: int, mesh: wp.uint64,
                     tR: wp.array(dtype=wp.mat33), txb: wp.array(dtype=wp.vec3), tv: wp.array(dtype=wp.vec3), dt: float, active: int,
                     rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
        # a cloth point (not under the trim) out of trim c's mesh plus its collision thickness, with the trim's
        # friction; the opposite force on the trim (its footprint), unless it is frozen
        i = wp.tid()
        if pcl[i] == c:
            return
        R = tR[c]
        xl = wp.mul(wp.transpose(R), q[i] - txb[c]) + rbar[c]
        r = params[c, 3] + radius[i]
        hit = wp.mesh_query_point_sign_normal(mesh, xl, r + 0.02)
        if not hit.result:
            return
        cp = wp.mesh_eval_position(mesh, hit.face, hit.u, hit.v)
        d = xl - cp
        dist = wp.length(d)
        nl = wp.mesh_eval_face_normal(mesh, hit.face)
        if dist > 1.0e-9:
            nl = d / dist * hit.sign
        depth = r - dist * hit.sign
        if depth <= 0.0:
            return
        n = wp.mul(R, nl)
        fn = TRIM_KC * wp.min(depth, TRIM_DMAX)
        f = n * fn
        u = (q[i] - qp[i]) / dt - tv[c]
        ut = u - n * wp.dot(n, u)
        un = wp.length(ut)
        mu = params[c, 5]
        if un < 0.01:
            mu = params[c, 4]
        f = f - ut * (mu * fn / wp.max(un, 0.01))           # Coulomb, linear below 1 cm/s
        H = wp.outer(n, n) * TRIM_KC
        if (flags[i] & active) != 0:
            wp.atomic_add(rhs, i, f)
            wp.atomic_add(hd, i, H)
        if params[c, 1] == 0.0:
            trim_share(tp, flags, ranges[c, 0], ranges[c, 1], -f, H, active, rhs, hd)

    @wp.kernel
    def tack_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), tk: wp.array2d(dtype=float), tlen: wp.array(dtype=float),
                   taut: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32), k: float, step: float, first: int, active: int,
                   rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Tack: the point of triangle a and the point of triangle b (or a fixed point on the avatar, b0 < 0) held within
        # the thread length: a spring that pulls only while the thread is longer, its rest closing from the present
        # distance to the thread length at `step` a substep (as a seam's)
        i = wp.tid()
        if i >= count[0]:
            return
        a0 = int(tk[i, 0])
        a1 = int(tk[i, 1])
        a2 = int(tk[i, 2])
        wa0 = tk[i, 3]
        wa1 = tk[i, 4]
        wa2 = tk[i, 5]
        b0 = int(tk[i, 6])
        b1 = int(tk[i, 7])
        b2 = int(tk[i, 8])
        wb0 = tk[i, 9]
        wb1 = tk[i, 10]
        wb2 = tk[i, 11]
        xa = q[a0] * wa0 + q[a1] * wa1 + q[a2] * wa2
        xb = wp.vec3(tk[i, 12], tk[i, 13], tk[i, 14])
        if b0 >= 0:
            xb = q[b0] * wb0 + q[b1] * wb1 + q[b2] * wb2
        d = xb - xa
        dist = wp.length(d)
        rest = tlen[i]
        if first != 0:
            rest = wp.max(tk[i, 15], wp.min(rest, dist) - step)
            tlen[i] = rest
            t = int(0)
            if dist > rest - TACK_SLACK:                    # taut, or nearly: in the matrix for this substep
                t = 1
            taut[i] = t
            if t != 0:
                if (flags[a0] & active) != 0:
                    wp.atomic_add(diags, a0, k * wa0 * wa0)
                if (flags[a1] & active) != 0:
                    wp.atomic_add(diags, a1, k * wa1 * wa1)
                if (flags[a2] & active) != 0:
                    wp.atomic_add(diags, a2, k * wa2 * wa2)
                if b0 >= 0:
                    if (flags[b0] & active) != 0:
                        wp.atomic_add(diags, b0, k * wb0 * wb0)
                    if (flags[b1] & active) != 0:
                        wp.atomic_add(diags, b1, k * wb1 * wb1)
                    if (flags[b2] & active) != 0:
                        wp.atomic_add(diags, b2, k * wb2 * wb2)
        if taut[i] != 0 and dist > rest and dist > 1.0e-9:   # (a thread slack at the substep's start pulls from the next one:
            f = d * (k * (dist - rest) / dist)                # a force without its matrix part would be explicit and blow up)
            wp.atomic_add(rhs, a0, f * wa0)
            wp.atomic_add(rhs, a1, f * wa1)
            wp.atomic_add(rhs, a2, f * wa2)
            if b0 >= 0:
                wp.atomic_sub(rhs, b0, f * wb0)
                wp.atomic_sub(rhs, b1, f * wb1)
                wp.atomic_sub(rhs, b2, f * wb2)

    @wp.kernel
    def tack_mul(x: wp.array(dtype=wp.vec3), tk: wp.array2d(dtype=float), taut: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32),
                 k: float, hx: wp.array(dtype=wp.vec3)):
        # the off-diagonal part of a taut tack's spring, times x (button_mul's; a fixed end has none)
        i = wp.tid()
        if i >= count[0]:
            return
        if taut[i] == 0:
            return
        a0 = int(tk[i, 0])
        a1 = int(tk[i, 1])
        a2 = int(tk[i, 2])
        wa0 = tk[i, 3]
        wa1 = tk[i, 4]
        wa2 = tk[i, 5]
        b0 = int(tk[i, 6])
        xa = x[a0] * wa0 + x[a1] * wa1 + x[a2] * wa2
        xb = wp.vec3(0.0)
        if b0 >= 0:
            b1 = int(tk[i, 7])
            b2 = int(tk[i, 8])
            wb0 = tk[i, 9]
            wb1 = tk[i, 10]
            wb2 = tk[i, 11]
            xb = x[b0] * wb0 + x[b1] * wb1 + x[b2] * wb2
            wp.atomic_add(hx, b0, (xb - x[b0] * wb0 - xa) * (k * wb0))
            wp.atomic_add(hx, b1, (xb - x[b1] * wb1 - xa) * (k * wb1))
            wp.atomic_add(hx, b2, (xb - x[b2] * wb2 - xa) * (k * wb2))
        wp.atomic_add(hx, a0, (xa - x[a0] * wa0 - xb) * (k * wa0))
        wp.atomic_add(hx, a1, (xa - x[a1] * wa1 - xb) * (k * wa1))
        wp.atomic_add(hx, a2, (xa - x[a2] * wa2 - xb) * (k * wa2))

    @wp.kernel
    def wind_force(q: wp.array(dtype=wp.vec3), qp: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), tri: wp.array2d(dtype=wp.int32),
                   winds: wp.array2d(dtype=float), nw: int, clock: wp.array(dtype=float), dt: float, active: int,
                   rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
        # Wind Controller: the air's velocity at the triangle's centre from every controller, and the drag of the air
        # across the triangle, WIND_DRAG x area x ((v_wind - v_cloth) . n) n, a third on each of its points (the cloth's
        # velocity that of the implicit step, (q - q_prev) / dt, so its part goes into the matrix too)
        t = wp.tid()
        i = tri[t, 0]
        j = tri[t, 1]
        l = tri[t, 2]
        n = wp.cross(q[j] - q[i], q[l] - q[i])
        a2 = wp.length(n)
        if a2 < 1.0e-12:
            return
        nn = n / a2
        area = 0.5 * a2
        c = (q[i] + q[j] + q[l]) / 3.0
        vc = (q[i] - qp[i] + q[j] - qp[j] + q[l] - qp[l]) / (3.0 * dt)
        now = clock[0]
        vw = wp.vec3(0.0)
        for w in range(nw):
            pos = wp.vec3(winds[w, 1], winds[w, 2], winds[w, 3])
            dv = wp.vec3(winds[w, 4], winds[w, 5], winds[w, 6])
            ld = wp.length(dv)
            dirn = wp.vec3(0.0, 0.0, 1.0)
            if ld > 1.0e-9:
                dirn = dv / ld
            fall = float(1.0)
            if winds[w, 0] < 0.5:                           # planar: along its direction, from its plane on
                dist = wp.dot(c - pos, dirn)
                if winds[w, 9] < 0.5:
                    if dist < 0.0:
                        fall = 0.0
                    else:
                        fall = wp.exp(-winds[w, 8] * dist)
            else:                                           # spherical: away from its position
                r = c - pos
                dist = wp.length(r)
                if dist > 1.0e-9:
                    dirn = r / dist
                if winds[w, 9] < 0.5:
                    fall = wp.exp(-winds[w, 8] * dist)
            s = winds[w, 7]
            if winds[w, 10] > 0.0:
                s = s * (0.5 + 0.5 * wp.cos(2.0 * wp.pi * winds[w, 10] * now))
            v = dirn * (s * fall)
            if winds[w, 11] > 0.0:
                st = wp.uint32(17 + w)
                v = v + wp.curlnoise(st, wp.vec4(c[0] * 4.0, c[1] * 4.0, c[2] * 4.0, now * 0.7)) * (winds[w, 11] * s * fall)
            vw = vw + v
        rel = wp.dot(vw - vc, nn)
        f = nn * (WIND_DRAG * area * rel / 3.0)
        H = wp.outer(nn, nn) * (WIND_DRAG * area / (9.0 * dt))
        if (flags[i] & active) != 0:
            wp.atomic_add(rhs, i, f)
            wp.atomic_add(hd, i, H)
        if (flags[j] & active) != 0:
            wp.atomic_add(rhs, j, f)
            wp.atomic_add(hd, j, H)
        if (flags[l] & active) != 0:
            wp.atomic_add(rhs, l, f)
            wp.atomic_add(hd, l, H)

    @wp.kernel
    def pressure_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), tri: wp.array2d(dtype=wp.int32), pres: wp.array(dtype=float),
                       ramp: wp.array(dtype=float), active: int, rhs: wp.array(dtype=wp.vec3)):
        # Air Pressure: p x area along the triangle's front normal (cross / 2), a third on each point
        t = wp.tid()
        p = pres[t] * ramp[0]
        if p == 0.0:
            return
        i = tri[t, 0]
        j = tri[t, 1]
        l = tri[t, 2]
        f = wp.cross(q[j] - q[i], q[l] - q[i]) * (p / 6.0)
        if (flags[i] & active) != 0:
            wp.atomic_add(rhs, i, f)
        if (flags[j] & active) != 0:
            wp.atomic_add(rhs, j, f)
        if (flags[l] & active) != 0:
            wp.atomic_add(rhs, l, f)

    @wp.kernel
    def damp_force(q: wp.array(dtype=wp.vec3), qp: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), ed: wp.array2d(dtype=wp.int32),
                   ec: wp.array(dtype=float), dt: float, active: int, rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33),
                   ddir: wp.array(dtype=wp.vec3)):
        # Internal Damping: a dashpot c along each mesh edge against the rate its length changes (the implicit step's
        # velocity (q - q_prev) / dt, so c / dt u u^T goes into the matrix); bending and moving as a whole are not slowed
        i = wp.tid()
        a = ed[i, 0]
        b = ed[i, 1]
        d = q[b] - q[a]
        L = wp.length(d)
        if L < 1.0e-9:
            ddir[i] = wp.vec3(0.0, 0.0, 0.0)
            return
        u = d / L
        ddir[i] = u
        c = ec[i] / dt
        f = u * (wp.dot((q[b] - qp[b]) - (q[a] - qp[a]), u) * c)
        wp.atomic_add(rhs, a, f)
        wp.atomic_sub(rhs, b, f)
        H = wp.outer(u, u) * c
        if (flags[a] & active) != 0:
            wp.atomic_add(hd, a, H)
        if (flags[b] & active) != 0:
            wp.atomic_add(hd, b, H)

    @wp.kernel
    def damp_mul(x: wp.array(dtype=wp.vec3), ed: wp.array2d(dtype=wp.int32), ec: wp.array(dtype=float), ddir: wp.array(dtype=wp.vec3), dt: float,
                 hx: wp.array(dtype=wp.vec3)):
        i = wp.tid()
        a = ed[i, 0]
        b = ed[i, 1]
        u = ddir[i]
        c = ec[i] / dt
        wp.atomic_sub(hx, a, u * (c * wp.dot(u, x[b])))
        wp.atomic_sub(hx, b, u * (c * wp.dot(u, x[a])))

    @wp.kernel
    def stiffen_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), ed: wp.array2d(dtype=wp.int32), erest: wp.array(dtype=float),
                      ek: wp.array(dtype=float), gain: float, active: int, rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33),
                      edir: wp.array(dtype=wp.vec3), ekt: wp.array(dtype=float)):
        # Complete Nonlinear: an edge stretched past its rest length L0 by the strain eps pulls back with K eps^2 more
        # (K = gain x stretch x L0), its tangent stiffness 2 gain stretch eps along the edge
        i = wp.tid()
        ekt[i] = 0.0
        a = ed[i, 0]
        b = ed[i, 1]
        d = q[b] - q[a]
        L = wp.length(d)
        L0 = erest[i]
        if L <= L0 or L < 1.0e-9:
            return
        eps = L / L0 - 1.0
        u = d / L
        f = u * (gain * ek[i] * L0 * eps * eps)
        wp.atomic_add(rhs, a, f)
        wp.atomic_sub(rhs, b, f)
        kt = 2.0 * gain * ek[i] * eps
        H = wp.outer(u, u) * kt
        if (flags[a] & active) != 0:
            wp.atomic_add(hd, a, H)
        if (flags[b] & active) != 0:
            wp.atomic_add(hd, b, H)
        edir[i] = u
        ekt[i] = kt

    @wp.kernel
    def stiffen_mul(x: wp.array(dtype=wp.vec3), ed: wp.array2d(dtype=wp.int32), edir: wp.array(dtype=wp.vec3), ekt: wp.array(dtype=float),
                    hx: wp.array(dtype=wp.vec3)):
        i = wp.tid()
        kt = ekt[i]
        if kt == 0.0:
            return
        a = ed[i, 0]
        b = ed[i, 1]
        u = edir[i]
        wp.atomic_sub(hx, a, u * (kt * wp.dot(u, x[b])))
        wp.atomic_sub(hx, b, u * (kt * wp.dot(u, x[a])))

    @wp.kernel
    def velcro_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), va: wp.array(dtype=wp.int32), vb: wp.array(dtype=wp.int32),
                     vrest: wp.array(dtype=float), k: float, gap: float, step: float, first: int, active: int,
                     rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
        # Hook & Loop: a hook holding a loop (vb >= 0) is a spring whose rest closes to `gap` as a seam's
        i = wp.tid()
        b = vb[i]
        if b < 0:
            return
        a = va[i]
        d = q[b] - q[a]
        dist = wp.length(d)
        rest = vrest[i]
        if first != 0:
            rest = wp.max(gap, wp.min(rest, dist) - step)
            vrest[i] = rest
            if (flags[a] & active) != 0:
                wp.atomic_add(diags, a, k)
            if (flags[b] & active) != 0:
                wp.atomic_add(diags, b, k)
        if dist > 1.0e-9:
            f = d * (k * (dist - rest) / dist)
            wp.atomic_add(rhs, a, f)
            wp.atomic_sub(rhs, b, f)

    @wp.kernel
    def velcro_mul(x: wp.array(dtype=wp.vec3), va: wp.array(dtype=wp.int32), vb: wp.array(dtype=wp.int32), k: float, hx: wp.array(dtype=wp.vec3)):
        i = wp.tid()
        b = vb[i]
        if b < 0:
            return
        a = va[i]
        wp.atomic_sub(hx, a, x[b] * k)
        wp.atomic_sub(hx, b, x[a] * k)

    @wp.kernel
    def lace_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), lp: wp.array(dtype=wp.int32), lr: wp.array2d(dtype=wp.int32),
                   lpar: wp.array2d(dtype=float), llen: wp.array(dtype=float), step: float, first: int, active: int,
                   lg: wp.array(dtype=wp.vec3), ltaut: wp.array(dtype=wp.int32), rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
        # Lacing: the cable's length S over its eyelets held to its rest (closing to the lace length); tension
        # k (S - rest) on each eyelet along g = dS/dx (the unit vectors from its neighbours summed)
        c = wp.tid()
        s = lr[c, 0]
        e = lr[c, 1]
        S = float(0.0)
        for j in range(s + 1, e):
            S = S + wp.length(q[lp[j]] - q[lp[j - 1]])
        rest = llen[c]
        if first != 0:
            rest = wp.max(lpar[c, 0], wp.min(rest, S) - step)
            llen[c] = rest
        k = lpar[c, 1]
        taut = int(0)
        if S > rest:
            taut = 1
        ltaut[c] = taut
        T = k * (S - rest)
        for j in range(s, e):
            g = wp.vec3(0.0)
            if j > s:
                d = q[lp[j]] - q[lp[j - 1]]
                ld = wp.length(d)
                if ld > 1.0e-9:
                    g = g + d / ld
            if j < e - 1:
                d = q[lp[j]] - q[lp[j + 1]]
                ld = wp.length(d)
                if ld > 1.0e-9:
                    g = g + d / ld
            lg[j] = g
            if taut != 0:
                p = lp[j]
                if (flags[p] & active) != 0:
                    wp.atomic_add(rhs, p, g * (-T))
                    wp.atomic_add(hd, p, wp.outer(g, g) * k)

    @wp.kernel
    def lace_mul(x: wp.array(dtype=wp.vec3), lp: wp.array(dtype=wp.int32), lr: wp.array2d(dtype=wp.int32), lpar: wp.array2d(dtype=float),
                 lg: wp.array(dtype=wp.vec3), ltaut: wp.array(dtype=wp.int32), hx: wp.array(dtype=wp.vec3)):
        # the coupling of the eyelets of a taut lace, k g_j (sum over the others of g_i . x_i)
        c = wp.tid()
        if ltaut[c] == 0:
            return
        s = lr[c, 0]
        e = lr[c, 1]
        k = lpar[c, 1]
        sx = float(0.0)
        for j in range(s, e):
            sx = sx + wp.dot(lg[j], x[lp[j]])
        for j in range(s, e):
            g = lg[j]
            wp.atomic_add(hx, lp[j], g * (k * (sx - wp.dot(g, x[lp[j]]))))

    @wp.kernel
    def air_damp_live(qd: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), active: int, factor: wp.array(dtype=float)):
        # Air Damping whose factor can change between frames (Pinching Simulation Override)
        i = wp.tid()
        if (flags[i] & active) != 0:
            qd[i] = qd[i] * factor[0]

    ctl, tgt, sew = control(prefix)
    cst = cst_file(prefix) if os.path.exists(prefix + ".cst") else None
    swp = props_file(prefix) if os.path.exists(prefix + ".swp") else None
    zms = zmass_file(prefix) if os.path.exists(prefix + ".zms") else None
    state = {"beat": -1, "beat_time": time.time(), "frames": 0, "times": [], "resets": 0}

    def run(gen):
        """Simulate generation gen until a quit (-> reason) or another generation is wanted (-> its number).  Model,
        solver and graph live in this call only: two models alive in one process break the body contact."""
        with np.load("%s_%d.npz" % (prefix, gen)) as f:
            d = {k: f[k] for k in f.files}
        cfg = {k: float(d[k]) if k in d else v for k, v in SETTINGS.items()}
        uv, uvidx, tris = d["panel_verts"].astype(np.float64), d["panel_indices"].copy(), d["indices"].copy()
        nv = len(d["vertices"])
        grain = np.asarray(d["point_grain"], dtype=np.float64) if "point_grain" in d and len(d["point_grain"]) == nv else np.zeros(nv)
        if np.abs(grain).max(initial=0.0) > 1e-9:          # Grainline: the panel's weft / warp axes turned by its grain angle
            c, s_ = np.cos(-grain), np.sin(-grain)          # (pattern positions turned the other way: the same rest shape)
            uv = np.c_[c * uv[:, 0] - s_ * uv[:, 1], s_ * uv[:, 0] + c * uv[:, 1]]
        shrink = np.asarray(d["point_shrink"], dtype=np.float64).reshape(-1, 2) if "point_shrink" in d and len(d["point_shrink"]) == nv else np.ones((nv, 2))
        if np.abs(shrink - 1.0).max(initial=0.0) > 1e-9:   # Shrinkage Weft / Warp: the rest shape scaled along weft (x) and warp (y)
            uv = uv * shrink                                # of the turned frame; the 2D pattern stays as drawn
        steam = np.asarray(d["point_steam"], dtype=np.float64) if "point_steam" in d and len(d["point_steam"]) == nv else np.ones(nv)
        steamed = bool(np.abs(steam - 1.0).max(initial=0.0) > 1e-9)
        if steamed:                                         # Steam: the rest shape shrunk / stretched where it was steamed
            uv0_ = uv.copy()
            uv = steam_rest(uv, uvidx, steam)
        lay_np = np.asarray(d["point_layer"], dtype=np.int32) if "point_layer" in d and len(d["point_layer"]) == nv else np.zeros(nv, dtype=np.int32)
        front_np = np.asarray(d["point_front"], dtype=np.float32) if "point_front" in d and len(d["point_front"]) == nv else np.ones(nv, dtype=np.float32)
        pstate = np.asarray(d["point_state"], dtype=np.int32) if "point_state" in d and len(d["point_state"]) == nv else np.zeros(nv, dtype=np.int32)
        garm = np.asarray(d["point_garment"], dtype=np.int32) if "point_garment" in d and len(d["point_garment"]) == nv else np.zeros(nv, dtype=np.int32)
        t = (uv0_ if steamed else uv)[uvidx]
        neg = ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])) < 0
        tris[neg] = tris[neg][:, [0, 2, 1]]; uvidx[neg] = uvidx[neg][:, [0, 2, 1]]   # counter-clockwise in pattern space
        pv_, pidx_ = uv, uvidx                              # the rest shape Newton gets (panel_verts / panel_indices)
        if steamed:                                         # Steam: each triangle its own rest, its unsteamed pattern triangle scaled
            st_ = steam[uvidx].mean(axis=1)                 # about its centre by its points' mean factor (the welded refit above
            t0_ = uv0_[uvidx]                               # stays for what is per point: buckling, edge rest lengths)
            c0_ = t0_.mean(axis=1, keepdims=True)
            pv_ = (c0_ + (t0_ - c0_) * st_[:, None, None]).reshape(-1, 2)
            pidx_ = np.arange(len(pv_), dtype=uvidx.dtype).reshape(-1, 3)
        rest = np.linalg.norm(pv_[pidx_] - pv_[np.roll(pidx_, 1, axis=1)], axis=2)
        # the fabric of each triangle and point (Fabric List): row 0 is Default_Fabric (Garment Sim's Default Fabric)
        table = np.array([[cfg[k] for k in FABRIC]], dtype=float)
        tf, pf, fnames = np.zeros(len(tris), dtype=np.int64), np.zeros(nv, dtype=np.int64), [DEFAULT_FABRIC]
        if "fabric_table" in d and len(d["tri_fabric"]) == len(tris) and len(d["point_fabric"]) == nv:
            table = np.asarray(d["fabric_table"], dtype=float).reshape(-1, len(FABRIC))
            tf = np.clip(np.asarray(d["tri_fabric"], dtype=np.int64), 0, len(table) - 1)
            pf = np.clip(np.asarray(d["point_fabric"], dtype=np.int64), 0, len(table) - 1)
            fnames = [str(x) for x in d["fabric_names"]] if "fabric_names" in d else ["fabric %d" % k for k in range(len(table))]
        if table.shape[1] < len(FABRIC):                    # an older npz: no buckling columns
            table = np.c_[table, np.tile([SETTINGS[k] for k in FABRIC[table.shape[1]:]], (len(table), 1))]
        F = {k: table[:, i] for i, k in enumerate(FABRIC)}
        tscale = np.asarray(d["tri_scale"], dtype=np.float64).reshape(-1, 4) if "tri_scale" in d and len(d["tri_scale"]) == len(tris) else np.ones((len(tris), 4))
        tdens = np.asarray(d["tri_density"], dtype=np.float64) if "tri_density" in d and len(d["tri_density"]) == len(tris) else np.zeros(len(tris))
        hinges = np.asarray(d["hinges"], dtype=np.float32).reshape(-1, 8) if "hinges" in d else np.zeros((0, 8), dtype=np.float32)
        hinges = hinges[(hinges[:, :6] < nv).all(axis=1) & (hinges[:, :6] >= 0).all(axis=1)] if len(hinges) else hinges
        elastic = np.asarray(d["elastic"], dtype=np.float32).reshape(-1, 4) if "elastic" in d else np.zeros((0, 4), dtype=np.float32)
        elastic = elastic[(elastic[:, :2] < nv).all(axis=1) & (elastic[:, :2] >= 0).all(axis=1)] if len(elastic) else elastic
        reinforced = bool(np.abs(tscale - 1.0).max(initial=0.0) > 1e-9 or np.abs(tdens).max(initial=0.0) > 1e-9)
        madd = np.asarray(d["point_mass_add"], dtype=np.float64) if "point_mass_add" in d and len(d["point_mass_add"]) == nv else np.zeros(nv)
        blinks = np.asarray(d["button_links"], dtype=np.float32).reshape(-1, 16) if "button_links" in d else np.zeros((0, 16), dtype=np.float32)
        if len(blinks):                                     # buttons (garment_trim): links of points of this mesh only
            bi = blinks[:, [0, 1, 2, 6, 7, 8]]
            blinks = blinks[(bi >= 0).all(axis=1) & (bi < nv).all(axis=1)]
        # OBJ trims (garment_objtrim): footprints of points of this mesh only
        tpts = np.asarray(d["trim_points"], dtype=np.int64) if "trim_points" in d else np.zeros(0, dtype=np.int64)
        tranges = np.asarray(d["trim_ranges"], dtype=np.int64).reshape(-1, 2) if "trim_ranges" in d else np.zeros((0, 2), dtype=np.int64)
        if len(tpts) and ((tpts < 0) | (tpts >= nv)).any():
            tpts, tranges = np.zeros(0, dtype=np.int64), np.zeros((0, 2), dtype=np.int64)
        trest = np.asarray(d["trim_rest"], dtype=np.float32).reshape(-1, 3) if len(tranges) else np.zeros((0, 3), dtype=np.float32)
        tparams = np.asarray(d["trim_params"], dtype=np.float32).reshape(-1, 8) if len(tranges) else np.zeros((0, 8), dtype=np.float32)
        tsph = np.asarray(d["trim_spheres"], dtype=np.float32).reshape(-1, 4) if len(tranges) and "trim_spheres" in d else np.zeros((0, 4), dtype=np.float32)
        tsc = np.asarray(d["trim_sphere_cluster"], dtype=np.int32) if len(tsph) else np.zeros(0, dtype=np.int32)
        tmP = np.asarray(d["trim_mesh_points"], dtype=np.float32).reshape(-1, 3) if len(tranges) and "trim_mesh_points" in d else np.zeros((0, 3), dtype=np.float32)
        tmT = np.asarray(d["trim_mesh_tris"], dtype=np.int32).reshape(-1, 3) if len(tmP) else np.zeros((0, 3), dtype=np.int32)
        tmr = np.asarray(d["trim_mesh_ranges"], dtype=np.int64).reshape(-1, 4) if len(tmP) else np.zeros((0, 4), dtype=np.int64)
        tunder = np.asarray(d["trim_point_cluster"], dtype=np.int32) if len(tranges) and "trim_point_cluster" in d and len(d["trim_point_cluster"]) == nv \
            else np.full(nv, -1, dtype=np.int32)
        fixed = np.asarray(d["point_fixed"], dtype=np.int64) if "point_fixed" in d else np.zeros(0, dtype=np.int64)
        fixed = fixed[(fixed >= 0) & (fixed < nv)]
        fixed = np.union1d(fixed, np.flatnonzero(pstate != 0)).astype(np.int64)   # Freeze and Deactivate: kinematic
        t2 = pv_[pidx_]
        area = ((t2[:, 1, 0] - t2[:, 0, 0]) * (t2[:, 2, 1] - t2[:, 0, 1]) - (t2[:, 2, 0] - t2[:, 0, 0]) * (t2[:, 1, 1] - t2[:, 0, 1])) / 2.0
        valid = area > 0.0                                  # as add_cloth_mesh keeps them (degenerate triangles dropped)
        try:
            from newton._src.utils.mesh import MeshAdjacency
            edge_pts = MeshAdjacency(tris[valid]).edge_indices[:, 2]   # an edge's first point: its panel, so its fabric
        except Exception:
            edge_pts = None

        b = newton.ModelBuilder(up_axis=newton.Axis.Y)
        newton.solvers.SolverStyle3D.register_custom_attributes(b)
        # Fabrics (Garment Sim's Default Fabric and Fabric List; the defaults are Newton's Style3D example, not fitted
        # to a real cloth: garment_performance.md 9.1).  Stretch-Weft / Warp and Shear per triangle, Bending (weft, warp,
        # bias) per edge with the bias a sixth of weft + warp, as the example's (2e-5, 1e-5, 5e-6), each of its fabric
        bend = np.c_[F["bendweft"], F["bendwarp"], (F["bendweft"] + F["bendwarp"]) / 6.0]
        if (len(table) > 1 or reinforced) and edge_pts is not None:
            # per triangle: its fabric's stretch and shear times its reinforcement (Strengthen, Bond, Seam Taping)
            tri_ke = [wp.vec3(*(float(x) for x in row)) for row in np.c_[F["stretchweft"], F["stretchwarp"], F["shear"]][tf] * tscale[:, :3]]
            edge_ke = [wp.vec3(*(float(x) for x in row)) for row in bend[pf[edge_pts]]]
        else:
            tri_ke = wp.vec3(cfg["stretchweft"], cfg["stretchwarp"], cfg["shear"])
            edge_ke = wp.vec3(cfg["bendweft"], cfg["bendwarp"], (cfg["bendweft"] + cfg["bendwarp"]) / 6.0)
        style3d.add_cloth_mesh(
            b, pos=wp.vec3(0, 0, 0), rot=wp.quat_identity(), vel=wp.vec3(0, 0, 0),
            panel_verts=pv_.tolist(), panel_indices=pidx_.reshape(-1).tolist(),
            vertices=d["vertices"].tolist(), indices=tris.reshape(-1).tolist(),
            density=cfg["density"] / 1000.0, scale=1.0, particle_radius=max(cfg["skinoffset"], 1.0e-4),   # the body contact's distance
            tri_aniso_ke=tri_ke, edge_aniso_ke=edge_ke)
        if len(table) > 1 or reinforced or madd.any():      # mass per point from the density (g/m^2 -> kg/m^2) of each triangle (and its Bond)
            mass = np.zeros(nv)
            for k in range(3):
                np.add.at(mass, tris[valid][:, k], (F["density"][tf[valid]] + tdens[valid]) / 1000.0 * area[valid] / 3.0)
            mass += madd                                    # and the buttons' weight (Button Weight)
            b.particle_mass[:nv] = mass.tolist()
        # Houdini winds polygons clockwise seen from outside, Warp counter-clockwise.  On a closed body Newton tells
        # inside from outside by ray parity and the order does not matter; on an open one (an avatar's skin: neck,
        # wrists) it uses the face normals, and in Houdini order every point outside read as inside and the cloth
        # was pushed into the body (za_avatar.out)
        import copy as copy_

        def shape_cfg(margin):
            c_ = copy_.copy(b.default_shape_cfg)
            c_.margin = float(max(margin, 0.0))             # the collider's collision thickness: the cloth keeps it on top of the Skin Offset
            return c_
        body_geo = None
        banim = btimes = None
        if cfg["avatarcollide"]:
            body_geo = newton.Mesh(d["body_vertices"], d["body_indices"][:, [0, 2, 1]].reshape(-1))
            body_shape = b.add_shape_mesh(body=b.add_body(), xform=wp.transform(p=wp.vec3(0, 0, 0), q=wp.quat_identity()),
                                          mesh=body_geo, cfg=shape_cfg(cfg["avatarthickness"]))
            if "body_anim" in d and "body_anim_times" in d:  # a moving avatar: its points over time
                nb_ = len(d["body_vertices"])
                banim = np.asarray(d["body_anim"], dtype=np.float32).reshape(-1, nb_, 3)
                btimes = np.asarray(d["body_anim_times"], dtype=np.float64).reshape(-1)
                if len(btimes) != len(banim) or len(btimes) == 0:
                    banim = btimes = None
        props_used = []                                     # Garment Sim's other avatars and props (its fourth input)
        if "prop_ranges" in d:
            pv_, pi_ = np.asarray(d["prop_vertices"], dtype=np.float32).reshape(-1, 3), np.asarray(d["prop_indices"], dtype=np.int64).reshape(-1, 3)
            for (v0, v1, f0, f1), (on_, th_) in zip(np.asarray(d["prop_ranges"], dtype=np.int64).reshape(-1, 4), np.asarray(d["prop_params"], dtype=np.float64).reshape(-1, 2)):
                ok_ = f1 > f0 and v1 > v0 and pi_[f0:f1].min() >= 0 and pi_[f0:f1].max() < v1 - v0
                if ok_ and on_ > 0:
                    b.add_shape_mesh(body=b.add_body(), xform=wp.transform(p=wp.vec3(0, 0, 0), q=wp.quat_identity()),
                                     mesh=newton.Mesh(pv_[v0:v1], pi_[f0:f1][:, [0, 2, 1]].reshape(-1)), cfg=shape_cfg(th_))
                props_used.append((bool(ok_ and on_ > 0), float(th_), int(f1 - f0)))
        if cfg["ground"]:
            b.add_ground_plane(height=cfg["groundheight"])
        model = b.finalize()
        bmesh = body_geo.mesh if body_geo is not None else None   # the body's Warp mesh (its points move with body_anim)
        if banim is not None and bmesh is not None:
            # the shape's local bounds (the contacts' cull box) cover every key of the animation
            lo_, hi_ = banim.min(axis=(0, 1)), banim.max(axis=(0, 1))
            for nm_, v_ in (("shape_collision_aabb_lower", lo_), ("shape_collision_aabb_upper", hi_)):
                a_ = getattr(model, nm_, None)
                if a_ is not None and a_.shape[0] > body_shape:
                    arr_ = a_.numpy()
                    arr_[body_shape] = np.minimum(arr_[body_shape], v_) if nm_.endswith("lower") else np.maximum(arr_[body_shape], v_)
                    a_.assign(arr_)
        base_mass = model.particle_mass.numpy().astype(np.float64).copy()   # the cloth's own (the zippers' weight comes with the seams)
        # Bending of each edge (Style3D's: model.edge_bending_properties[:, 0], read when the solver is made): times the
        # larger reinforcement of its two triangles; with buckling (its first point's fabric), Style3D keeps Buckling
        # Stiffness of it and buckle_force adds the rest, saturated at the buckling angle
        E = model.edge_indices.numpy().astype(np.int64)    # (o0, o1, v0, v1): the edge v0-v1, o0 and o1 opposite
        ebp = model.edge_bending_properties.numpy().astype(np.float64)
        tv = np.flatnonzero(valid)
        on_edge = {}
        for t in tv:
            a_, b_, c_ = (int(x) for x in tris[t])
            for x, y in ((a_, b_), (b_, c_), (c_, a_)):
                on_edge.setdefault((min(x, y), max(x, y)), []).append(t)
        emul = np.array([max([tscale[t, 3] for t in on_edge.get((min(v0, v1), max(v0, v1)), [])] or [1.0]) for _, _, v0, v1 in E]) if len(E) else np.zeros(0)
        ebp[:, 0] *= emul
        br = F["bucklingratio"][pf[E[:, 2]]] if len(E) else np.zeros(0)
        bsf = np.clip(F["bucklingstiffness"][pf[E[:, 2]]] / 100.0, 0.0, 1.0) if len(E) else np.zeros(0)
        bsel = np.flatnonzero((br > 0.0) & (bsf < 1.0) & (E[:, 0] >= 0) & (E[:, 1] >= 0)) if len(E) else np.zeros(0, dtype=np.int64)
        nb = len(bsel)
        bw_np = np.zeros((max(nb, 1), 4), dtype=np.float32); bk_np = np.zeros(max(nb, 1), dtype=np.float32); bg_np = np.full(max(nb, 1), 1.0e9, dtype=np.float32)
        be_np = np.zeros((max(nb, 1), 4), dtype=np.int32)
        if nb:
            cot = model.style3d.edge_bending_cot.numpy().astype(np.float64)[bsel]
            area_e = model.style3d.edge_rest_area.numpy().astype(np.float64)[bsel]
            w = np.c_[-cot[:, 0] - cot[:, 2], -cot[:, 1] - cot[:, 3], cot[:, 2] + cot[:, 3], cot[:, 0] + cot[:, 1]]   # Newton's eval_bend_kernel
            kfull = ebp[bsel, 0] * 3.0 / area_e
            # |g| per radian of bend: wing o0 turned about the edge by a small angle moves its height above the edge
            Q = np.c_[uv, np.zeros(len(uv))]
            e0, e1, o0 = Q[E[bsel, 2]], Q[E[bsel, 3]], Q[E[bsel, 0]]
            t_ = (e1 - e0) / np.maximum(np.linalg.norm(e1 - e0, axis=1, keepdims=True), 1e-12)
            o1 = Q[E[bsel, 1]]
            h0 = np.linalg.norm((o0 - e0) - t_ * ((o0 - e0) * t_).sum(1, keepdims=True), axis=1)
            h1 = np.linalg.norm((o1 - e0) - t_ * ((o1 - e0) * t_).sum(1, keepdims=True), axis=1)
            per_rad = np.abs(w[:, 0]) * h0
            bcurv = (1.0 - np.clip(br[bsel], 0.0, 100.0) / 100.0) * BUCKLE_CURV
            theta = bcurv * (h0 + h1) / 2.0
            be_np[:] = E[bsel]; bw_np[:] = w; bk_np[:] = kfull * (1.0 - bsf[bsel]); bg_np[:] = per_rad * theta
            ebp[bsel, 0] *= bsf[bsel]
        model.edge_bending_properties.assign(ebp.astype(np.float32))
        be, bw = wp.array(be_np, dtype=wp.int32), wp.array(bw_np, dtype=wp.vec4)
        bk, bg, bsv = wp.array(bk_np, dtype=float), wp.array(bg_np, dtype=float), wp.ones(max(nb, 1), dtype=float)
        hinge_np = hinges.copy() if len(hinges) else np.zeros((1, 8), dtype=np.float32)
        hinge_arr, nh = wp.array(hinge_np, dtype=float), len(hinges)
        ne = len(elastic)
        elastic_arr = wp.array(elastic if ne else np.zeros((1, 4), dtype=np.float32), dtype=float)
        nk = len(blinks)
        blink_arr = wp.array(blinks if nk else np.zeros((1, 16), dtype=np.float32), dtype=float)
        wind_np = np.asarray(d["wind"], dtype=np.float32).reshape(-1, WINDW) if "wind" in d else np.zeros((0, WINDW), dtype=np.float32)
        nw = len(wind_np)
        wind_arr = wp.array(wind_np if nw else np.zeros((1, WINDW), dtype=np.float32), dtype=float)
        wind_t = np.asarray(d["wind_times"], dtype=np.float64) if nw and "wind_keys" in d else None
        wind_k = np.asarray(d["wind_keys"], dtype=np.float32).reshape(len(wind_t), nw, WINDW) if wind_t is not None else None
        clock = wp.zeros(1, dtype=float)                    # simulated seconds (the wind's frequency and turbulence)
        # pins and tacks (.cst): the tacks' rows, rest lengths (closing as the seams') and whether each is taut
        tack_arr, tlen = wp.zeros((MAXTACK, TACKW), dtype=float), wp.full(MAXTACK, 1.0e9, dtype=float)
        ttaut, tcount = wp.zeros(MAXTACK, dtype=wp.int32), wp.zeros(1, dtype=wp.int32)
        ntc, ntq, nts = len(tranges), len(tpts), len(tsph)   # OBJ trims: footprints, their points, collision spheres
        t_mesh = None
        if ntc:
            tcl_np = np.zeros(ntq, dtype=np.int32)
            pcl_np = tunder.copy()                          # the cloth under each trim (and its footprint) is not collided with it
            rbar_np = np.zeros((ntc, 3), dtype=np.float32)
            for c_, (s_, e_) in enumerate(tranges):
                tcl_np[s_:e_] = c_
                pcl_np[tpts[s_:e_]] = c_
                rbar_np[c_] = trest[s_:e_].mean(axis=0)
            t_pts, t_cl, t_rest = wp.array(tpts.astype(np.int32), dtype=wp.int32), wp.array(tcl_np, dtype=wp.int32), wp.array(trest, dtype=wp.vec3)
            t_ranges, t_rbar = wp.array(tranges.astype(np.int32), dtype=wp.int32), wp.array(rbar_np, dtype=wp.vec3)
            t_params, t_pcl = wp.array(tparams, dtype=float), wp.array(pcl_np, dtype=wp.int32)
            t_sph = wp.array(tsph if nts else np.zeros((1, 4), dtype=np.float32), dtype=float)
            t_sc = wp.array(tsc if nts else np.zeros(1, dtype=np.int32), dtype=wp.int32)
            t_R, t_xb, t_v = wp.zeros(ntc, dtype=wp.mat33), wp.zeros(ntc, dtype=wp.vec3), wp.zeros(ntc, dtype=wp.vec3)
            # the colliding trims' meshes (trim space): [(trim, wp.Mesh)]
            t_meshes = [(c_, wp.Mesh(points=wp.array(tmP[v0:v1], dtype=wp.vec3), indices=wp.array(tmT[f0:f1].reshape(-1), dtype=wp.int32)))
                        for c_, (v0, v1, f0, f1) in enumerate(tmr) if c_ < ntc and f1 > f0 and v1 > v0 and tparams[c_, 2] > 0
                        and tmT[f0:f1].max() < v1 - v0]
            # the body as a Warp mesh for the trims' spheres (winding as Newton's body shape: counter-clockwise outside)
            t_mesh = wp.Mesh(points=wp.array(d["body_vertices"].astype(np.float32), dtype=wp.vec3),
                             indices=wp.array(d["body_indices"][:, [0, 2, 1]].reshape(-1).astype(np.int32), dtype=wp.int32)) if cfg["avatarcollide"] and nts else None
        blen = wp.full(max(nk, 1), 1.0e9, dtype=float)      # the links' rest lengths (closing as the seams')
        model.soft_contact_ke, model.soft_contact_kd = ke, 1.0e-5
        model.set_gravity((0.0, cfg["gravity"], 0.0))
        n = model.particle_count
        SUB = max(1, int(round(cfg["substeps"])))
        DT = cfg["timestep"] / SUB
        REST = REST_SPEED * cfg["timestep"]
        nl_iters = max(1, int(round(cfg["iterations"]))) if cfg["nonlinear"] else 1
        cg_iters = max(1, int(round(cfg["cgiterations"])))
        complete = bool(cfg["nonlinearcomplete"])
        if complete:                                        # Complete Nonlinear Simulation: the solve converged further
            nl_iters, cg_iters = max(8, 2 * nl_iters), max(30, 2 * cg_iters)
        solver = newton.solvers.SolverStyle3D(model=model, config=newton.solvers.SolverStyle3D.Config(
            iterations=nl_iters, linear_iterations=cg_iters))
        col = solver.collision
        # collision thickness a side per point (Garment Pattern's per panel value, else Garment Sim's): Newton's broad
        # phase looks as far as the thickest
        rad = np.asarray(d["thickness_points"], dtype=np.float32) if "thickness_points" in d and len(d["thickness_points"]) == n else np.full(n, cfg["thickness"], dtype=np.float32)
        col.radius = float(max(rad.max(), 1.0e-5)) * (1.0 + gc_.MARGIN)
        col.friction_epsilon = eps
        # contact groups: a deactivated panel's points -1 (no cloth contact), else one group per (garment, layer,
        # frozen); with Cloth Against Cloth off only different groups collide (mode 1), with nothing to collide no
        # candidates are gathered
        live = (pstate & 1) == 0
        key_ = np.c_[garm, lay_np, (pstate & 2) != 0].astype(np.int64)
        _, grp_np = np.unique(key_, axis=0, return_inverse=True)
        grp_np = np.where(live, grp_np.reshape(-1), -1).astype(np.int32)
        ngroups = len(np.unique(grp_np[live])) if live.any() else 0
        cmode = 0 if cfg["selfcollide"] else 1
        cloth_on = bool(cfg["selfcollide"]) or ngroups > 1
        layered = live.any() and len(np.unique(lay_np[live])) > 1
        if not cloth_on:                                    # cloth against cloth off: no candidates are gathered
            col.stiff_vf = col.stiff_ee = col.stiff_ef = 0.0
        grp, lay = wp.array(grp_np, dtype=wp.int32), wp.array(lay_np, dtype=wp.int32)
        mtri = model.tri_indices.numpy()
        tsign = wp.array(front_np[mtri[:, 0]].astype(np.float32) if len(mtri) else np.ones(1, dtype=np.float32), dtype=float)
        pnrm = wp.zeros(n, dtype=wp.vec3)
        radius = wp.array(rad, dtype=float)
        weld = wp.array(np.arange(n, dtype=np.int32), dtype=wp.int32)
        tangled = wp.zeros(n, dtype=wp.int32)              # points of an edge through a face, or of that face (ef_untangle)
        # pattern neighbourhoods for ef_untangle: the panel (connected piece) of each point, its pattern position and the
        # longest pattern edge at it
        cr = np.arange(n)

        def _find(i):
            while cr[i] != i:
                cr[i] = cr[cr[i]]; i = cr[i]
            return i
        for x, y in np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]]]):
            rx, ry = _find(x), _find(y)
            if rx != ry:
                cr[max(rx, ry)] = min(rx, ry)
        comp_np = np.array([_find(i) for i in range(n)], dtype=np.int32)
        comp = wp.array(comp_np, dtype=wp.int32)
        rl = np.zeros(n, dtype=np.float32)
        for k in range(3):
            np.maximum.at(rl, uvidx[:, k], rest[:, k].astype(np.float32))
            np.maximum.at(rl, np.roll(uvidx, 1, axis=1)[:, k], rest[:, k].astype(np.float32))
        reach = wp.array(rl * 1.01, dtype=float)
        uvp = wp.array(np.concatenate([uv, np.zeros((len(uv), 1))], axis=1).astype(np.float32), dtype=wp.vec3)
        MAXC = 16 * n                                       # contacts whose off-diagonal blocks are kept
        ccount, cidx = wp.zeros(1, dtype=wp.int32), wp.zeros((MAXC, 5), dtype=wp.int32)
        cw, ca = wp.zeros((MAXC, 5), dtype=float), wp.zeros(MAXC, dtype=wp.mat33)
        fab = max(cfg["fabricfriction"], 0.0)
        mu_s, mu_k = (float(np.sqrt(fab * max(cfg[k], 0.0))) for k in ("staticfriction", "kineticfriction"))   # mixed as Newton mixes
        # per point: its fabric's Friction mixed with the avatar's (Default_Fabric's points: mu_s, mu_k above)
        pfric = np.maximum(F["fabricfriction"][pf], 0.0)
        mu_sp = wp.array(np.sqrt(pfric * max(cfg["staticfriction"], 0.0)).astype(np.float32), dtype=float)
        mu_kp = wp.array(np.sqrt(pfric * max(cfg["kineticfriction"], 0.0)).astype(np.float32), dtype=float)
        cfric = wp.array(pfric.astype(np.float32), dtype=float)   # cloth against cloth: each point's fabric Friction (mixed in vf_contact)
        pa, pb = wp.zeros(MAXP, dtype=wp.int32), wp.zeros(MAXP, dtype=wp.int32)
        count, length = wp.zeros(1, dtype=wp.int32), wp.full(MAXP, 1.0e9, dtype=float)
        props = wp.array(no_props(MAXP), dtype=float)       # Seamline Property of the pairs (.swp)
        sidx, sanchor, sk, scount = wp.zeros(MAXG, dtype=wp.int32), wp.zeros(MAXG, dtype=wp.vec3), wp.zeros(MAXG, dtype=float), wp.zeros(1, dtype=wp.int32)
        # The contacts are garment_contact's kernels (see there why).  The seams have to be part of the solve: pairs
        # put together after each step stretched the cloth beside them 2 to 3 times (zn_stitch_*.out).  SolverStyle3D
        # has no place for extra terms, so contacts, seams and pinches ride on the two collision calls it makes once per
        # nonlinear iteration and once per PCG iteration (newton 1.8.0: solver_style3d.py step()).
        mul = col.hessian_multiply                          # Newton's: the contacts' diagonal blocks times x
        shapes = model.shape_count > 0
        pull = wp.zeros(n, dtype=wp.vec3)
        friction = wp.ones(1, dtype=float)                  # 0 while new seams close (no gravity then either)
        # Internal Damping and Complete Nonlinear on the mesh edges (v0, v1 of model.edge_indices)
        ed_np = E[:, 2:4].astype(np.int32) if len(E) else np.zeros((1, 2), dtype=np.int32)
        nde = len(E)
        idamp = F["internaldamping"][pf[E[:, 2]]] if nde else np.zeros(0)
        ek_d = (F["stretchweft"][pf[E[:, 2]]] + F["stretchwarp"][pf[E[:, 2]]]) / 2.0 if nde else np.zeros(0)
        ec_np = (np.maximum(idamp, 0.0) * IDAMP_BETA * ek_d) if nde else np.zeros(0)   # Rayleigh: c = beta x the edge's stretch stiffness
        damped = bool(nde and (ec_np > 0).any())
        ed_arr = wp.array(ed_np, dtype=wp.int32)
        ec_arr = wp.array(ec_np.astype(np.float32) if nde else np.zeros(1, dtype=np.float32), dtype=float)
        ddir = wp.zeros(max(nde, 1), dtype=wp.vec3)
        if complete and nde:
            erest_np = np.linalg.norm(uv[E[:, 3]] - uv[E[:, 2]], axis=1)
            ek_np = (F["stretchweft"][pf[E[:, 2]]] + F["stretchwarp"][pf[E[:, 2]]]) / 2.0
            erest = wp.array(np.maximum(erest_np, 1e-6).astype(np.float32), dtype=float)
            ek_arr = wp.array(ek_np.astype(np.float32), dtype=float)
            edir, ekt = wp.zeros(nde, dtype=wp.vec3), wp.zeros(nde, dtype=float)
        # Air Pressure per model triangle (the npz's triangles that add_cloth_mesh kept, in their order)
        tpres = np.asarray(d["tri_pressure"], dtype=np.float64) if "tri_pressure" in d and len(d["tri_pressure"]) == len(tris) else np.zeros(len(tris))
        pres_np = tpres[valid] if len(mtri) == int(valid.sum()) else np.zeros(len(mtri))
        if np.abs(tpres).max(initial=0.0) > 0 and len(mtri) != int(valid.sum()):
            print("air pressure dropped: the model has %d triangles, the npz %d valid" % (len(mtri), int(valid.sum())), flush=True)
        pressured = bool(np.abs(pres_np).max(initial=0.0) > 0)
        pres_arr = wp.array(pres_np.astype(np.float32) if len(pres_np) else np.zeros(1, dtype=np.float32), dtype=float)
        pramp = wp.zeros(1, dtype=float)
        # Hook & Loop: hooks (slots) and loops
        vel = np.asarray(d["velcro_points"], dtype=np.int64).reshape(-1, 2) if "velcro_points" in d else np.zeros((0, 2), dtype=np.int64)
        vel = vel[(vel[:, 0] >= 0) & (vel[:, 0] < n)] if len(vel) else vel
        v_hooks = vel[vel[:, 1] == 1, 0][:MAXV] if len(vel) else np.zeros(0, dtype=np.int64)
        v_loops = vel[vel[:, 1] == 2, 0] if len(vel) else np.zeros(0, dtype=np.int64)
        nvh = len(v_hooks) if len(v_loops) else 0
        v_hold = np.full(max(nvh, 1), -1, dtype=np.int32)  # the loop point each hook holds, -1: none
        va_arr = wp.array(np.r_[v_hooks, np.zeros(max(1 - nvh, 0), dtype=np.int64)][:max(nvh, 1)].astype(np.int32), dtype=wp.int32)
        vb_arr = wp.array(v_hold, dtype=wp.int32)
        vrest = wp.full(max(nvh, 1), 1.0e9, dtype=float)
        v_comp = None                                       # the panel (connected piece) of each point: a hook holds loops of other pieces
        # Lacing
        lpts = np.asarray(d["lace_points"], dtype=np.int64).reshape(-1) if "lace_points" in d else np.zeros(0, dtype=np.int64)
        lrng = np.asarray(d["lace_ranges"], dtype=np.int64).reshape(-1, 2) if "lace_ranges" in d else np.zeros((0, 2), dtype=np.int64)
        lpar_np = np.asarray(d["lace_params"], dtype=np.float32).reshape(-1, 2) if "lace_params" in d else np.zeros((0, 2), dtype=np.float32)
        if len(lpts) and ((lpts < 0) | (lpts >= n)).any() or len(lrng) != len(lpar_np):
            lpts, lrng, lpar_np = np.zeros(0, dtype=np.int64), np.zeros((0, 2), dtype=np.int64), np.zeros((0, 2), dtype=np.float32)
        nlc = len(lrng)
        lp_arr = wp.array(lpts.astype(np.int32) if len(lpts) else np.zeros(1, dtype=np.int32), dtype=wp.int32)
        lr_arr = wp.array(lrng.astype(np.int32) if nlc else np.zeros((1, 2), dtype=np.int32), dtype=wp.int32)
        lpar_arr = wp.array(lpar_np if nlc else np.zeros((1, 2), dtype=np.float32), dtype=float)
        llen, ltaut = wp.full(max(nlc, 1), 1.0e9, dtype=float), wp.zeros(max(nlc, 1), dtype=wp.int32)
        lg_arr = wp.zeros(max(len(lpts), 1), dtype=wp.vec3)
        # Pinching Simulation Override: the live air damping factor
        override = bool(cfg["pinchoverride"])
        damp_live = wp.ones(1, dtype=float)
        # keyed simulation parameters (PARAMS): their samples, and the triangles' rest matrices / areas they scale
        ptimes = np.asarray(d["param_times"], dtype=np.float64).reshape(-1) if "param_times" in d else np.zeros(0)
        pkeys = np.asarray(d["param_keys"], dtype=np.float64).reshape(len(ptimes), -1) if len(ptimes) and "param_keys" in d else np.zeros((0, len(PARAMS)))
        pmask = np.asarray(d["param_mask"], dtype=np.int32).reshape(-1) if len(ptimes) and "param_mask" in d else np.zeros(len(PARAMS), dtype=np.int32)
        if len(ptimes) == 0 or pkeys.shape[1] != len(PARAMS) or len(pmask) != len(PARAMS):
            ptimes, pkeys, pmask = np.zeros(0), np.zeros((0, len(PARAMS))), np.zeros(len(PARAMS), dtype=np.int32)
        keyed = {k: bool(pmask[i]) for i, k in enumerate(PARAMS)}
        live_damp = override or keyed["airdamping"]
        poses0 = model.tri_poses.numpy().astype(np.float64).copy() if keyed["shrinkweft"] or keyed["shrinkwarp"] else None
        areas0 = model.tri_areas.numpy().astype(np.float64).copy() if poses0 is not None else None

        def param_at(t):
            """{name: value} of the keyed parameters at simulated time t (held outside the keys)."""
            j = int(np.searchsorted(ptimes, t, side="right"))
            if j <= 0 or j >= len(ptimes):
                row = pkeys[0 if j <= 0 else -1]
            else:
                u = (t - ptimes[j - 1]) / max(ptimes[j] - ptimes[j - 1], 1e-9)
                row = pkeys[j - 1] * (1.0 - u) + pkeys[j] * u
            return {k: float(row[i]) for i, k in enumerate(PARAMS) if pmask[i]}
        v_gap = float(2.0 * rad.mean()) if len(rad) else 0.003

        def accumulate(dt, it, s_in, s_out, contacts, rhs, x_prev, diags=None):
            hd = col.contact_hessian_diags
            hd.zero_()
            ccount.zero_()
            q = s_in.particle_q
            wp.launch(seam_force, dim=MAXP, inputs=[q, solver._particle_flags, pa, pb, count, length,
                                                    SPRING, CLOSE * dt, int(it == 0), ACTIVE, props], outputs=[rhs, diags])
            # (launched always: one frame is a CUDA graph captured before any seam is known; with no fold or tension
            # the kernels return at once)
            wp.launch(seam_extra, dim=MAXP, inputs=[q, solver._particle_flags, pa, pb, count, props, int(it == 0), ACTIVE], outputs=[rhs, diags])
            wp.launch(pull_force, dim=MAXG, inputs=[q, solver._particle_flags, sidx, sanchor, sk, scount,
                                                    int(it == 0), ACTIVE], outputs=[rhs, diags])
            if ntc:                                         # OBJ trims: fit, hold, collide
                wp.launch(trim_fit, dim=ntc, inputs=[q, x_prev, t_pts, t_rest, t_ranges, t_rbar, dt], outputs=[t_R, t_xb, t_v])
                wp.launch(trim_pull, dim=ntq, inputs=[q, solver._particle_flags, t_pts, t_cl, t_rest, t_rbar, t_params, t_R, t_xb,
                                                      int(it == 0), ACTIVE], outputs=[rhs, diags])
                if nts:
                    wp.launch(trim_body, dim=nts, inputs=[t_pts, solver._particle_flags, t_ranges, t_rbar, t_params, t_sph, t_sc, t_R, t_xb,
                                                          int(cfg["ground"]), float(cfg["groundheight"]), int(t_mesh is not None),
                                                          t_mesh.id if t_mesh is not None else wp.uint64(0), ACTIVE], outputs=[rhs, hd])
                for c_, m_ in t_meshes:
                    wp.launch(trim_contact, dim=n, inputs=[q, x_prev, solver._particle_flags, radius, t_pcl, t_pts, t_ranges, t_rbar, t_params,
                                                           c_, m_.id, t_R, t_xb, t_v, dt, ACTIVE], outputs=[rhs, hd])
            if nh:
                wp.launch(hinge_force, dim=nh, inputs=[q, solver._particle_flags, hinge_arr, nh, int(it == 0), ACTIVE], outputs=[rhs, diags])
            if ne:
                wp.launch(elastic_force, dim=ne, inputs=[q, solver._particle_flags, elastic_arr, ne, int(it == 0), ACTIVE], outputs=[rhs, diags])
            if nk:
                wp.launch(button_force, dim=nk, inputs=[q, solver._particle_flags, blink_arr, blen, nk, CLOSE * dt, int(it == 0), ACTIVE], outputs=[rhs, diags])
            if nb:
                wp.launch(buckle_force, dim=nb, inputs=[q, solver._particle_flags, be, bw, bk, bg, bsv, ACTIVE], outputs=[rhs, hd])
            # tacks (launched always, as the seams: they come through the .cst file after the graph is captured)
            wp.launch(tack_force, dim=MAXTACK, inputs=[q, solver._particle_flags, tack_arr, tlen, ttaut, tcount, SPRING, CLOSE * dt,
                                                      int(it == 0), ACTIVE], outputs=[rhs, diags])
            if nw:
                wp.launch(wind_force, dim=len(mtri), inputs=[q, x_prev, solver._particle_flags, model.tri_indices, wind_arr, nw, clock, dt, ACTIVE],
                          outputs=[rhs, hd])
            if pressured:
                wp.launch(pressure_force, dim=len(mtri), inputs=[q, solver._particle_flags, model.tri_indices, pres_arr, pramp, ACTIVE], outputs=[rhs])
            if damped:
                wp.launch(damp_force, dim=nde, inputs=[q, x_prev, solver._particle_flags, ed_arr, ec_arr, dt, ACTIVE], outputs=[rhs, hd, ddir])
            if complete and nde:
                wp.launch(stiffen_force, dim=nde, inputs=[q, solver._particle_flags, ed_arr, erest, ek_arr, NL_GAIN, ACTIVE], outputs=[rhs, hd, edir, ekt])
            if nvh:
                wp.launch(velcro_force, dim=nvh, inputs=[q, solver._particle_flags, va_arr, vb_arr, vrest, float(cfg["velcrostiffness"]), v_gap,
                                                         CLOSE * dt, int(it == 0), ACTIVE], outputs=[rhs, diags])
            if nlc:
                wp.launch(lace_force, dim=nlc, inputs=[q, solver._particle_flags, lp_arr, lr_arr, lpar_arr, llen, LACE_CLOSE * dt, int(it == 0), ACTIVE],
                          outputs=[lg_arr, ltaut, rhs, hd])
            if shapes:
                # what static friction has to hold: inertia, stretch, bending, the seams and the pinch (a seam closing
                # over the body pulls the cloth along it; held back, it was pulled through: test_drape's ellipsoid)
                wp.copy(pull, rhs)
                wp.launch(gc_.body_contact, dim=contacts.soft_contact_max, inputs=[
                    dt, x_prev, q, model.soft_contact_ke, model.soft_contact_kd, mu_sp, mu_kp, eps, model.particle_radius,
                    contacts.soft_contact_particle, contacts.soft_contact_count, contacts.soft_contact_max, contacts.soft_contact_shape,
                    contacts.soft_contact_body_pos, contacts.soft_contact_body_vel, contacts.soft_contact_normal,
                    model.shape_margin, model.shape_body, s_in.body_q, pull, s_in.particle_qd, friction], outputs=[rhs, hd])
            if cloth_on:
                tangled.zero_()
                if layered:                                 # the points' front normals: which faces lie in layers (vf_contact)
                    pnrm.zero_()
                    wp.launch(gc_.point_normals, dim=len(mtri), inputs=[q, model.tri_indices, tsign], outputs=[pnrm])
                wp.launch(gc_.ef_untangle, dim=model.edge_count, inputs=[q, model.tri_indices, model.edge_indices, col.broad_phase_ef, weld, radius,
                                                                       diags, col.stiff_ef, ccount, MAXC, cidx, cw, ca, uvp, comp, reach, grp, cmode], outputs=[tangled, rhs, hd])
                wp.launch(gc_.vf_contact, dim=n, inputs=[q, x_prev, model.tri_indices, col.broad_phase_vf, weld, radius, diags, col.stiff_vf,
                                                       tangled, ccount, MAXC, cidx, cw, ca, uvp, comp, cfric, friction, eps * dt, s_in.particle_qd, dt,
                                                       grp, cmode, lay, tsign, pnrm], outputs=[rhs, hd])
                wp.launch(gc_.ee_contact, dim=model.edge_count, inputs=[q, x_prev, model.edge_indices, col.broad_phase_ee, weld, radius, diags,
                                                                      col.stiff_ee, tangled, ccount, MAXC, cidx, cw, ca, uvp, comp, cfric, friction, eps * dt, s_in.particle_qd, dt,
                                                                      grp, cmode], outputs=[rhs, hd])

        def multiply(x):
            hx = mul(x)
            if cloth_on:
                wp.launch(gc_.contact_mul, dim=MAXC, inputs=[x, ccount, MAXC, cidx, cw, ca], outputs=[hx])
            wp.launch(seam_mul, dim=MAXP, inputs=[x, pa, pb, count, SPRING], outputs=[hx])
            wp.launch(extra_mul, dim=MAXP, inputs=[x, pa, pb, count, props], outputs=[hx])
            if nb:
                wp.launch(buckle_mul, dim=nb, inputs=[x, be, bw, bk, bsv], outputs=[hx])
            if ne:
                wp.launch(elastic_mul, dim=ne, inputs=[x, elastic_arr, ne], outputs=[hx])
            if nk:
                wp.launch(button_mul, dim=nk, inputs=[x, blink_arr, nk], outputs=[hx])
            wp.launch(tack_mul, dim=MAXTACK, inputs=[x, tack_arr, ttaut, tcount, SPRING], outputs=[hx])
            if damped:
                wp.launch(damp_mul, dim=nde, inputs=[x, ed_arr, ec_arr, ddir, DT], outputs=[hx])
            if complete and nde:
                wp.launch(stiffen_mul, dim=nde, inputs=[x, ed_arr, edir, ekt], outputs=[hx])
            if nvh:
                wp.launch(velcro_mul, dim=nvh, inputs=[x, va_arr, vb_arr, float(cfg["velcrostiffness"])], outputs=[hx])
            if nlc:
                wp.launch(lace_mul, dim=nlc, inputs=[x, lp_arr, lr_arr, lpar_arr, lg_arr, ltaut], outputs=[hx])
            return hx
        col.accumulate_contact_force, col.hessian_multiply = accumulate, multiply

        s0, s1 = model.state(), model.state()
        control_ = model.control()
        # The body contacts are found once a frame within the shape's thickness + Skin Offset + this gap.  Newton's 1 cm
        # lost points that closing seams pulled deeper into the body (layer clones on both sides of the T-shirt's
        # armholes: 17 points 22 mm inside for good, every one found within reach of the surface was pushed out);
        # beyond the thickness a contact gives no force (body_contact), so the wider reach only finds them
        pipe = newton.CollisionPipeline(model, soft_contact_gap=BODY_REACH) if shapes else None
        contacts = pipe.contacts() if shapes else None
        damp = float(np.exp(-max(cfg["airdamping"], 0.0) * DT))   # Air Damping: velocity lost per second, as e^-c
        damp_live.fill_(damp)
        pinch_damp = float(np.exp(-max(cfg["pinchairdamping"], 0.0) * DT))
        with wp.ScopedCapture() as cap:                     # one frame = SUB substeps, replayed as a CUDA graph
            if shapes:
                pipe.collide(s0, contacts)
            for _ in range(SUB):
                s0.clear_forces()
                solver.step(s0, s1, control_, contacts, DT)
                if live_damp:                               # (Pinching Simulation Override and keyed Air Damping change it between frames)
                    wp.launch(air_damp_live, dim=n, inputs=[s1.particle_qd, solver._particle_flags, ACTIVE, damp_live])
                elif damp < 1.0:
                    wp.launch(gc_.air_damping, dim=n, inputs=[s1.particle_qd, solver._particle_flags, ACTIVE, damp])
                (s0, s1) = (s1, s0)
        flags0 = model.particle_flags.numpy().copy()
        if len(fixed):                                      # Freeze OBJ trims: their footprints stay where they are
            flags0[fixed] &= ~ACTIVE
            model.particle_flags.assign(flags0)

        hdr = np.memmap("%s_%d.hdr" % (prefix, gen), dtype=np.int32, mode="w+", shape=(HDR,))
        pos = np.memmap("%s_%d.pos" % (prefix, gen), dtype=np.float32, mode="w+", shape=(n, 3))
        hdr[4] = n
        print("solver ready: generation %d, %d points, device %s; %d substeps of %.5f s, %d nonlinear x %d CG iterations, air damping %g, "
              "avatar %s, ground %s, cloth against cloth %s (thickness %.4f - %.4f m), friction static %.3f kinetic %.3f, density %g g/m2, "
              "stretch %g / %g, shear %g, bending %g / %g" % (
                  gen, n, wp.get_device(), SUB, DT, solver.config.iterations, solver.config.linear_iterations, cfg["airdamping"],
                  "on" if cfg["avatarcollide"] else "off", "on" if cfg["ground"] else "off", "on" if cfg["selfcollide"] else "off",
                  rad.min(), rad.max(), mu_s, mu_k, cfg["density"], cfg["stretchweft"], cfg["stretchwarp"], cfg["shear"], cfg["bendweft"], cfg["bendwarp"]), flush=True)
        used = np.bincount(tf, minlength=len(table))
        print("fabrics: " + "; ".join("%s %d triangles, density %g g/m2, stretch %g / %g, shear %g, bending %g / %g, friction %g (static %.3f kinetic %.3f), thickness %.4f m" % (
            fnames[k], used[k], F["density"][k], F["stretchweft"][k], F["stretchwarp"][k], F["shear"][k], F["bendweft"][k], F["bendwarp"][k], F["fabricfriction"][k],
            np.sqrt(max(F["fabricfriction"][k], 0.0) * max(cfg["staticfriction"], 0.0)), np.sqrt(max(F["fabricfriction"][k], 0.0) * max(cfg["kineticfriction"], 0.0)),
            F["thickness"][k]) for k in range(len(table)) if used[k] or k == 0), flush=True)
        if reinforced or nh or nb or np.abs(grain).max(initial=0.0) > 1e-9:
            sc = np.abs(tscale - 1.0).max(axis=1) > 1e-9
            print("reinforcement: %d triangles reinforced (stretch x %.3g - %.3g, bending x %.3g - %.3g), %d with added density (max %g g/m2), "
                  "%d edges bending x %.3g max, %d fold hinges (target bends %s degrees), %d buckling edges (stiffness %s %%, curvature %s /m), "
                  "grain %s degrees" % (
                      int(sc.sum()), float(tscale[sc, :3].min()) if sc.any() else 1.0, float(tscale[sc, :3].max()) if sc.any() else 1.0,
                      float(tscale[sc, 3].min()) if sc.any() else 1.0, float(tscale[sc, 3].max()) if sc.any() else 1.0,
                      int((tdens > 0).sum()), float(tdens.max(initial=0.0)), int((emul > 1.0 + 1e-9).sum()), float(emul.max(initial=1.0)), nh,
                      sorted({round(float(np.degrees(x)), 1) for x in hinges[:, 7]}) if nh else [], nb,
                      sorted({round(float(x * 100), 1) for x in bsf[bsel]}) if nb else [], sorted({round(float(x), 2) for x in (1.0 - br[bsel] / 100.0) * BUCKLE_CURV}) if nb else [],
                      sorted({round(float(np.degrees(x)), 1) for x in np.unique(grain)})), flush=True)
        if ne:
            print("elastic: %d springs, rest / pattern length %s, stiffness %.4g - %.4g N/m" % (
                ne, sorted({round(float(x), 3) for x in elastic[:, 2] / np.maximum(np.linalg.norm(uv[elastic[:, 1].astype(np.int64)] - uv[elastic[:, 0].astype(np.int64)], axis=1), 1e-12)}),
                float(elastic[:, 3].min()), float(elastic[:, 3].max())), flush=True)
        if madd.any() or nk:
            print("buttons: %d points carry %.2f g of buttons (at most %.3f g a point), %d fastened (gap %s m, thread slack %s m)" % (
                int((madd > 0).sum()), float(madd.sum() * 1000), float(madd.max(initial=0.0) * 1000), nk,
                sorted({round(float(x), 4) for x in blinks[:, 12]}) if nk else [], sorted({round(float(x), 4) for x in blinks[:, 13] - blinks[:, 12]}) if nk else []), flush=True)
        if layered or pstate.any() or np.abs(shrink - 1.0).max(initial=0.0) > 1e-9 or garm.any() or props_used or cfg["avatarthickness"] > 0 or (cloth_on and not cfg["selfcollide"]):
            print("layers: %d points in layers %s, %d frozen, %d deactivated (no cloth contact), shrinkage weft x %s warp x %s, %d garments, "
                  "%d contact groups (cloth against cloth %s), avatar collision thickness %.4f m, %d props %s" % (
                      nv, sorted({int(x) for x in np.unique(lay_np)}), int(((pstate & 2) != 0).sum()), int(((pstate & 1) != 0).sum()),
                      sorted({round(float(x), 3) for x in np.unique(shrink[:, 0])}), sorted({round(float(x), 3) for x in np.unique(shrink[:, 1])}),
                      len(np.unique(garm)), ngroups, "all" if cfg["selfcollide"] else ("between groups" if cloth_on else "off"), cfg["avatarthickness"],
                      len(props_used), ["%s %.4f m %d triangles" % ("on" if a_ else "off", t_, f_) for a_, t_, f_ in props_used]), flush=True)
        if nw and wind_t is not None:
            print("wind keys: %d samples over %.3f s" % (len(wind_t), float(wind_t[-1] - wind_t[0])), flush=True)
        if nw:
            print("wind: %d controllers, %s" % (nw, "; ".join("%s at (%.3f %.3f %.3f) direction (%.3f %.3f %.3f) strength %g m/s decay %g /m%s frequency %g Hz turbulence %g" % (
                "spherical" if r[0] > 0.5 else "planar", r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], " infinite" if r[9] > 0.5 else "", r[10], r[11]) for r in wind_np)), flush=True)
        if ntc or len(fixed):
            print("trims: %d OBJ trims (%d active, %d frozen), %d footprint points, %d colliding meshes (%d triangles), %d cloth points under "
                  "them, %d spheres against the body, stiffness %s N/m a point, %d points fixed" % (
                      ntc, int((tparams[:, 1] == 0).sum()), int((tparams[:, 1] != 0).sum()), ntq, len(t_meshes) if ntc else 0, len(tmT),
                      int((tunder >= 0).sum()), nts, sorted({round(float(x), 1) for x in tparams[:, 0]}), len(fixed)), flush=True)
        if damped or complete or pressured or steamed or nvh or nlc or override:
            print("craft: internal damping %s (x 0.001 s x stretch) on %d edges, complete nonlinear %s (%d x %d iterations, gain %g), air pressure %s Pa on %d triangles, "
                  "steam %d points (rest x %.3f - %.3f), hook & loop %d hooks %d loops (capture %.4f m, break %.4f m, %g N/m), %d laces %s, "
                  "pinch override %s (air damping %g, gravity x %g, friction x %g)" % (
                      sorted({round(float(x), 3) for x in idamp[ec_np > 0]}) if damped else [], int((ec_np > 0).sum()) if nde else 0,
                      "on" if complete else "off", nl_iters, cg_iters, NL_GAIN,
                      sorted({round(float(x), 1) for x in pres_np[pres_np != 0]})[:8] if pressured else [], int((pres_np != 0).sum()),
                      int((np.abs(steam - 1) > 1e-9).sum()), float(steam.min()), float(steam.max()),
                      nvh, len(v_loops), cfg["velcrocapture"], cfg["velcrobreak"], cfg["velcrostiffness"],
                      nlc, ["%d eyelets length %.4f m k %g" % (int(e_ - s_), float(lp_[0]), float(lp_[1])) for (s_, e_), lp_ in zip(lrng, lpar_np)],
                      "on" if override else "off", cfg["pinchairdamping"], cfg["pinchgravity"], cfg["pinchfriction"]), flush=True)
            if steamed:
                er0 = np.linalg.norm(uv0_[uvidx] - uv0_[np.roll(uvidx, 1, axis=1)], axis=2)
                ratio = (rest / np.maximum(er0, 1e-12)).mean(axis=1)
                hit_ = np.abs(steam[tris] - 1.0).max(axis=1) > 1e-9
                print("steam rest: %d triangles steamed, their rest edges x %.3f mean (%.3f - %.3f), the others x %.3f" % (
                    int(hit_.sum()), float(ratio[hit_].mean()) if hit_.any() else 1.0, float(ratio[hit_].min()) if hit_.any() else 1.0,
                    float(ratio[hit_].max()) if hit_.any() else 1.0, float(ratio[~hit_].mean()) if (~hit_).any() else 1.0), flush=True)
        bA, bB = blinks[:, [0, 1, 2]].astype(np.int64), blinks[:, [6, 7, 8]].astype(np.int64)

        def velcro_update(P):
            """Hook & Loop: free hooks take hold of the nearest loop of another piece within capture; held ones pulled past
            break let go.  -> (taken, let go)."""
            if not nvh:
                return 0, 0
            took = gone = 0
            held = v_hold[:nvh]
            on = held >= 0
            if on.any():
                dd = np.linalg.norm(P[v_hooks[on]] - P[held[on]], axis=1)
                br = np.flatnonzero(on)[dd > cfg["velcrobreak"]]
                if len(br):
                    held[br] = -1
                    gone = len(br)
            free = np.flatnonzero(held < 0)
            new_rest = []
            if len(free):
                LP = P[v_loops]
                cap2 = cfg["velcrocapture"] ** 2
                for c0 in range(0, len(free), 256):
                    fs = free[c0:c0 + 256]
                    D2 = ((P[v_hooks[fs]][:, None, :] - LP[None, :, :]) ** 2).sum(axis=2)
                    D2[comp_np[v_hooks[fs]][:, None] == comp_np[v_loops][None, :]] = np.inf
                    j = D2.argmin(axis=1)
                    ok = D2[np.arange(len(fs)), j] <= cap2
                    held[fs[ok]] = v_loops[j[ok]]
                    new_rest.extend(fs[ok].tolist())
                    took += int(ok.sum())
            if took or gone:
                vb_arr.assign(held.astype(np.int32))
                if took:
                    vr = vrest.numpy()
                    vr[new_rest] = 1.0e9                    # closes from where the two are now
                    vrest.assign(vr)
            return took, gone

        def button_gap(P):
            """How far (m) the fastened buttonholes are from the range their links hold them in, at most."""
            if not nk:
                return 0.0
            xa = (P[bA] * blinks[:, 3:6, None]).sum(axis=1)
            xb = (P[bB] * blinks[:, 9:12, None]).sum(axis=1)
            nrm = np.cross(P[bA[:, 1]] - P[bA[:, 0]], P[bA[:, 2]] - P[bA[:, 0]])
            nrm = nrm / np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12) * blinks[:, 15:16]
            dd = xb - xa
            sn = (dd * nrm).sum(axis=1)
            fn = np.where(sn < blinks[:, 12], sn - blinks[:, 12], np.where(sn > blinks[:, 13], sn - blinks[:, 13], 0.0))
            return float(np.linalg.norm(dd - nrm * sn[:, None] + nrm * fn[:, None], axis=1).max())

        P = s0.particle_q.numpy()
        before = P.copy()                                   # positions one frame earlier
        grab = np.zeros(0, dtype=np.int32)
        weight = np.zeros(0, dtype=np.float32)
        hard = np.zeros(0, dtype=bool)                      # grabbed points of weight 1: kinematic
        pairs = np.zeros((0, 2), dtype=np.int32)
        pins = target = anchors = np.zeros((0, 3), dtype=np.float32)
        pin_idx = np.zeros(0, dtype=np.int64)               # Pins (.cst): kinematic points, where they are and where they go
        pin_now = pin_tgt = np.zeros((0, 3), dtype=np.float32)
        tacks_np = np.zeros((0, TACKW), dtype=np.float32)
        kseq, sim_time = -1, 0.0

        def set_flags():
            """The kinematic points: frozen ones (flags0), pinned ones and grabbed ones of weight 1."""
            fl = flags0.copy()
            if len(pin_idx):
                fl[pin_idx] &= ~ACTIVE
            if len(grab):
                fl[grab[hard]] &= ~ACTIVE
            model.particle_flags.assign(fl)

        def tack_excess(P):
            """How far (m) the tacks are past their thread lengths, at most (0: none, or all within)."""
            if not len(tacks_np):
                return 0.0
            A = tacks_np[:, 0:3].astype(np.int64)
            xa = (P[A] * tacks_np[:, 3:6, None]).sum(axis=1)
            xb = tacks_np[:, 12:15].astype(np.float64).copy()
            on = tacks_np[:, 6] >= 0
            if on.any():
                B = tacks_np[on, 6:9].astype(np.int64)
                xb[on] = (P[B] * tacks_np[on, 9:12, None]).sum(axis=1)
            return float(max(0.0, (np.linalg.norm(xb - xa, axis=1) - tacks_np[:, 15]).max()))
        frame, cseq, sseq, gate, still, why, reset = 0, -1, -1, 0, 0, None, None
        zmass_on = False
        gravity = True
        pinch_on = False                                    # Pinching Simulation Override applied
        press_frames = 0                                    # frames of Air Pressure since the seams closed
        v_held = 0
        # the moving avatar: its points now, when its keys end; the record of the cloth over time
        anim_end = float(btimes[-1]) if banim is not None else 0.0
        anim_stop = float(d["anim_stop"]) if "anim_stop" in d else 0.0
        anim_done = banim is None
        body_now = None

        def body_at(t):
            j = int(np.searchsorted(btimes, t, side="right"))
            if j <= 0 or j >= len(btimes):
                return banim[0 if j <= 0 else -1]
            u = (t - btimes[j - 1]) / max(btimes[j] - btimes[j - 1], 1e-9)
            return banim[j - 1] * np.float32(1.0 - u) + banim[j] * np.float32(u)
        if banim is not None and bmesh is not None:
            body_now = body_at(0.0).astype(np.float32)
            bmesh.points.assign(body_now); bmesh.velocities.zero_(); bmesh.refit()
            if t_mesh is not None:
                t_mesh.points.assign(body_now); t_mesh.refit()
            print("body animation: %d keys over %.3f s, %d points, moving up to %.4f m%s" % (
                len(btimes), anim_end, banim.shape[1], float(np.linalg.norm(banim - banim[:1], axis=2).max()),
                ", stops at %.3f s" % anim_stop if anim_stop > 0 else ""), flush=True)
        if len(ptimes):
            print("keyed parameters: %s, %d samples over %.3f s" % (", ".join(k for k in PARAMS if keyed[k]), len(ptimes), float(ptimes[-1] - ptimes[0])), flush=True)
        rec = rect = None
        if "record" in d and int(d["record"]):
            rec, rect = open("%s_%d.rec" % (prefix, gen), "wb"), open("%s_%d.rect" % (prefix, gen), "wb")
            rec.write(P.astype(np.float32).tobytes()); rect.write(np.float32(0.0).tobytes())
            rec.flush(); rect.flush()
        g_applied = cfg["gravity"]
        shrink_now = (1.0, 1.0)
        while why is None:
            c = stable(ctl, lambda: (ctl[:8].copy(), ctl[8:8 + int(ctl[2])].copy(), tgt[:int(ctl[2])].copy()))
            now = time.time()
            woke = False
            if c is not None:
                head, idx, tw = c
                target, w = tw[:, :3], tw[:, 3]
                if head[1] != state["beat"]:
                    state["beat"], state["beat_time"] = int(head[1]), now
                if head[3]:
                    why = "quit request"; break
                if head[4] != gen:
                    why = int(head[4]); break
                if not np.array_equal(idx, grab) or not np.array_equal(w, weight):   # the grabbed set changed: its points of
                    hard = w >= 1.0 - 1.0e-6                                           # weight 1 kinematic, the rest on springs
                    grab, weight, pins, anchors = idx, w, P[idx[hard]].copy(), P[idx[~hard]].copy()
                    set_flags()
                    soft = idx[~hard]
                    a = np.zeros(MAXG, dtype=np.int32); a[:len(soft)] = soft
                    kk = np.zeros(MAXG, dtype=np.float32); kk[:len(soft)] = w[~hard] * PULL
                    sidx.assign(a); sk.assign(kk); scount.assign(np.array([len(soft)], dtype=np.int32))
                woke = int(head[0]) != cseq
                cseq = int(head[0])
                if int(head[5]) > state["resets"]:          # Reset 3D Arrangement: points back where they were placed, at rest
                    ri, rp = [], []
                    for k in range(state["resets"] + 1, int(head[5]) + 1):
                        try:
                            with np.load("%s_reset%d.npz" % (prefix, k)) as r:
                                if int(r["gen"]) == gen:    # a request for another model's point numbers is dropped
                                    ri.append(r["idx"].astype(np.int64)); rp.append(r["pos"].astype(np.float32))
                        except OSError:
                            pass
                    state["resets"] = int(head[5])
                    ri = np.concatenate(ri) if ri else np.zeros(0, dtype=np.int64)
                    rp = np.concatenate(rp) if rp else np.zeros((0, 3), dtype=np.float32)
                    ok = (ri >= 0) & (ri < n)
                    ri, rp = ri[ok], rp[ok]
                    if len(ri):
                        moved = float(np.linalg.norm(P[ri] - before[ri], axis=1).max())
                        P[ri] = rp
                        V = s0.particle_qd.numpy()
                        V[ri] = 0.0
                        for s in (s0, s1):
                            s.particle_q.assign(P); s.particle_qd.assign(V)
                        length.fill_(1.0e9)                 # the seams close again from where their points are now
                        blen.fill_(1.0e9)
                        gate, woke = GATE, True             # and gravity waits for them, as for new seams
                        reset = (ri, rp, moved)
            if now - state["beat_time"] > idle:
                why = "no heartbeat for %.0f s" % idle; break
            if int(sew[0]) != sseq:                         # the seams changed
                v = stable(sew, lambda: (int(sew[0]), int(sew[2]), sew[4:4 + 2 * int(sew[1])].copy(),
                                         np.array(swp[:int(sew[1])]) if swp is not None else no_props(int(sew[1])),
                                         np.array(zms[:int(sew[3])]) if zms is not None else np.zeros((0, 2), dtype=np.float32)))
                if v is not None and v[1] == gen:
                    sseq, pairs = v[0], v[2].reshape(-1, 2)
                    ok = (pairs >= 0).all(axis=1) & (pairs < n).all(axis=1)
                    pairs, pp = pairs[ok], v[3][ok]
                    idx = [PROPS.index(k) for k in ("ua", "va", "ia", "ub", "vb", "ib", "an", "bn", "ap", "bp")]
                    bad = (pp[:, idx] >= n).any(axis=1)     # a point number of another mesh: that pair's properties are dropped
                    pp[bad] = no_props(int(bad.sum()))
                    a = np.zeros(MAXP, dtype=np.int32); bb = np.zeros(MAXP, dtype=np.int32)
                    a[:len(pairs)], bb[:len(pairs)] = pairs[:, 0], pairs[:, 1]
                    pa.assign(a); pb.assign(bb); count.assign(np.array([len(pairs)], dtype=np.int32))
                    full = no_props(MAXP); full[:len(pp)] = pp
                    props.assign(full)
                    folds, tens = int((pp[:, PROPS.index("fk")] > 0).sum()), int((pp[:, PROPS.index("tk")] > 0).sum())
                    if folds or tens or (pp[:, PROPS.index("off")] != 0).any():
                        print("seam properties: %d pairs folded (target bends %s degrees), %d with tension springs, %d on a sublayer" % (
                            folds, sorted({round(float(np.degrees(x)), 1) for x in pp[pp[:, PROPS.index("fk")] > 0, PROPS.index("fbend")]}),
                            tens, int((pp[:, PROPS.index("off")] != 0).sum())), flush=True)
                    root = np.arange(n)
                    for x, y in pairs:                      # points sewn together are one point of the welded garment
                        rx, ry = x, y
                        while root[rx] != rx: rx = root[rx]
                        while root[ry] != ry: ry = root[ry]
                        root[max(rx, ry)] = min(rx, ry)
                    for i in range(n):
                        r = i
                        while root[r] != r: r = root[r]
                        root[i] = r
                    weld.assign(root.astype(np.int32))
                    zm = v[4]                               # the zippers' weight (garment_zipper): on top of the cloth's own mass
                    zi = zm[:, 0].astype(np.int64) if len(zm) else np.zeros(0, dtype=np.int64)
                    zok = (zi >= 0) & (zi < n)
                    zadd = np.zeros(n)
                    np.add.at(zadd, zi[zok], zm[zok, 1].astype(np.float64))
                    if zadd.any() or zmass_on:
                        model.particle_mass.assign((base_mass + zadd).astype(np.float32))
                        zmass_on = bool(zadd.any())
                        print("zipper weight: %d points carry %.2f g (at most %.3f g a point)" % (int((zadd > 0).sum()), float(zadd.sum() * 1000), float(zadd.max(initial=0.0) * 1000)), flush=True)
                    length.fill_(1.0e9)
                    blen.fill_(1.0e9)
                    gate, woke = GATE, True
            if cst is not None and int(cst[0]) != kseq:       # pins and tacks changed (garment_pin)
                v = read_cst(cst)
                if v is not None and v[1] == gen:
                    kseq, pi_, pp_, tk_ = v[0], v[2], v[3].astype(np.float32), v[4].astype(np.float32)
                    ok = (pi_ >= 0) & (pi_ < n)
                    pi_, pp_ = pi_[ok], pp_[ok]
                    pi_, first_ = np.unique(pi_, return_index=True)
                    pp_ = pp_[first_]
                    was = {int(i): k for k, i in enumerate(pin_idx)}
                    pin_now = np.array([pin_now[was[int(i)]] if int(i) in was else P[i] for i in pi_], dtype=np.float32).reshape(-1, 3)
                    pin_idx, pin_tgt = pi_.astype(np.int64), pp_
                    set_flags()
                    ti = np.c_[tk_[:, 0:3], np.where(tk_[:, 6:7] >= 0, tk_[:, 6:9], 0)] if len(tk_) else np.zeros((0, 6))
                    tok = (ti >= 0).all(axis=1) & (ti < n).all(axis=1) if len(tk_) else np.zeros(0, dtype=bool)
                    tacks_np = tk_[tok]
                    full = np.zeros((MAXTACK, TACKW), dtype=np.float32); full[:len(tacks_np)] = tacks_np
                    tack_arr.assign(full); tcount.assign(np.array([len(tacks_np)], dtype=np.int32))
                    tlen.fill_(1.0e9)                       # the threads close from where their ends are now
                    woke = True
                    print("pins and tacks: %d points pinned (%d on their way), %d tacks (%d to the avatar), thread %s m" % (
                        len(pin_idx), int((np.linalg.norm(pin_tgt - pin_now, axis=1) > 1e-6).sum()) if len(pin_idx) else 0, len(tacks_np),
                        int((tacks_np[:, 6] < 0).sum()) if len(tacks_np) else 0, sorted({round(float(x), 4) for x in tacks_np[:, 15]})[:6] if len(tacks_np) else []), flush=True)
            pin_moving = bool(len(pin_idx)) and float(np.abs(pin_tgt - pin_now).max(initial=0.0)) > 1e-7
            if woke or len(grab) or pin_moving:
                still = 0
            if still >= RESTFRAMES:                         # nothing moves and nothing changed: leave the GPU alone
                if until_rest:
                    why = "at rest"; break
                if not hdr[8]:
                    hdr[0] += 1; hdr[8] = 1; hdr[0] += 1
                    print("resting at frame %d (seam file %d)" % (frame, sseq), flush=True)
                time.sleep(0.01)
                continue
            t0 = time.perf_counter()
            if len(pin_idx):                                # pins: kinematic, on their way to their targets at MAXSTEP a frame
                step = pin_tgt - pin_now
                dist = np.linalg.norm(step, axis=1, keepdims=True)
                pin_now = (pin_now + step * np.minimum(1.0, MAXSTEP / np.maximum(dist, 1e-9))).astype(np.float32)
                P[pin_idx] = pin_now
                if not len(grab):
                    s0.particle_q.assign(P); s1.particle_q.assign(P)
            if len(grab):
                step = target[hard] - pins
                dist = np.linalg.norm(step, axis=1, keepdims=True)
                pins = pins + step * np.minimum(1.0, MAXSTEP / np.maximum(dist, 1e-9))
                P[grab[hard]] = pins
                s0.particle_q.assign(P); s1.particle_q.assign(P)
                if len(anchors):                            # Advanced Pinch: the springs' anchors follow their targets
                    step = target[~hard] - anchors
                    dist = np.linalg.norm(step, axis=1, keepdims=True)
                    anchors = anchors + step * np.minimum(1.0, MAXSTEP / np.maximum(dist, 1e-9))
                    an = np.zeros((MAXG, 3), dtype=np.float32); an[:len(anchors)] = anchors
                    sanchor.assign(an)
            widest = float(np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1).max()) if len(pairs) else 0.0
            # panels that are not joined yet would fall past the body: no gravity while new seams close
            gate = gate - 1 if gate > 0 and max(widest, button_gap(P)) > CLOSED else 0   # (and the fastened buttons)
            want_pinch = override and len(grab) > 0
            if (gate == 0) != gravity or want_pinch != pinch_on:
                gravity = gate == 0
                if want_pinch != pinch_on:
                    pinch_on = want_pinch
                    damp_live.fill_(pinch_damp if pinch_on else damp)
                    print("pinch override %s at frame %d: air damping %g, gravity x %g, friction x %g" % (
                        "on" if pinch_on else "off", frame, cfg["pinchairdamping"] if pinch_on else cfg["airdamping"],
                        cfg["pinchgravity"] if pinch_on else 1.0, cfg["pinchfriction"] if pinch_on else 1.0), flush=True)
                friction.fill_((cfg["pinchfriction"] if pinch_on else 1.0) if gravity else 0.0)   # and no friction: the closing seams slide the cloth over the body
            t_next = sim_time + cfg["timestep"]
            pv = param_at(t_next) if len(ptimes) else {}
            g_want = cfg["gravity"] * (cfg["pinchgravity"] if pinch_on else 1.0) * pv.get("gravity", 1.0) if gravity else 0.0
            if g_want != g_applied:                         # gravity: the gate, the pinch override and its keys
                model.set_gravity((0.0, g_want, 0.0))
                g_applied = g_want
            if pressured:                                   # Air Pressure fades in once the seams have closed
                press_frames = press_frames + 1 if gate == 0 else 0
                pramp.fill_(min(1.0, press_frames / float(PRESS_RAMP)) * pv.get("pressure", 1.0))
            if "airdamping" in pv and not pinch_on:
                damp_live.fill_(float(np.exp(-max(pv["airdamping"], 0.0) * DT)))
            if poses0 is not None:                          # keyed shrinkage: the triangles' rest shapes scaled
                sh_ = (pv.get("shrinkweft", 1.0), pv.get("shrinkwarp", 1.0))
                if abs(sh_[0] - shrink_now[0]) > 1e-7 or abs(sh_[1] - shrink_now[1]) > 1e-7:
                    model.tri_poses.assign((poses0 / np.array([max(sh_[0], 1e-3), max(sh_[1], 1e-3)])[None, None, :]).astype(np.float32))
                    model.tri_areas.assign((areas0 * sh_[0] * sh_[1]).astype(np.float32))
                    shrink_now = sh_
            if body_now is not None and not anim_done:      # the moving avatar: where it is at the end of this frame
                B_ = body_at(t_next).astype(np.float32)
                bmesh.points.assign(B_)
                bmesh.velocities.assign((B_ - body_now) / np.float32(cfg["timestep"]))
                bmesh.refit()
                if t_mesh is not None:                      # (the trims' spheres meet the same body)
                    t_mesh.points.assign(B_); t_mesh.refit()
                body_now = B_
                if t_next >= anim_end - 1e-9:
                    anim_done = True
                    bmesh.velocities.zero_()                # (its last frame's velocity is used no more)
                    print("body animation ended at frame %d (%.3f s)" % (frame + 1, t_next), flush=True)
            if nw:
                clock.assign(np.array([sim_time], dtype=np.float32))
                if wind_t is not None:                      # keyed controllers: their rows at this time
                    j = int(np.searchsorted(wind_t, sim_time, side="right"))
                    if j <= 0 or j >= len(wind_t):
                        rows_now = wind_k[0 if j <= 0 else -1]
                    else:
                        u = (sim_time - wind_t[j - 1]) / max(wind_t[j] - wind_t[j - 1], 1e-9)
                        rows_now = wind_k[j - 1] * (1.0 - u) + wind_k[j] * u
                    wind_arr.assign(rows_now.astype(np.float32))
            sim_time += cfg["timestep"]
            wp.capture_launch(cap.graph)
            Q = s0.particle_q.numpy()
            ms = (time.perf_counter() - t0) * 1000
            motion = float(np.abs(Q - P).max())
            still = still + 1 if gate == 0 and motion < REST and anim_done else 0
            before, P = P, Q
            if rec is not None:
                rec.write(P.astype(np.float32).tobytes()); rect.write(np.float32(sim_time).tobytes())
                rec.flush(); rect.flush()
            if anim_stop > 0 and sim_time >= anim_stop - 1e-9:
                why = "animation end"
            edge = np.linalg.norm(P[tris] - P[np.roll(tris, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)
            if nvh:
                took, gone = velcro_update(P)
                v_held = int((v_hold[:nvh] >= 0).sum())
                if took or gone:
                    print("hook & loop frame %d: %d hooks took hold, %d let go, %d holding" % (frame + 1, took, gone, v_held), flush=True)
                    still = 0
            frame += 1
            hdr[0] += 1
            pos[:] = P
            hdr[1], hdr[2], hdr[3], hdr[5], hdr[6], hdr[7], hdr[8], hdr[9] = frame, int(ms * 1000), cseq, int(edge.max() * 1000), 1, int(widest * 1e4), 0, sseq
            hdr[10] = state["resets"]
            hdr[11], hdr[12], hdr[13], hdr[14] = kseq, int(tack_excess(P) * 1e4), len(pin_idx), len(tacks_np)
            hdr[15] = v_held
            hdr[0] += 1
            if trace and len(grab):
                print("grab frame %d: %d points grabbed, %d kinematic, control %d" % (frame, len(grab), int(hard.sum()), cseq), flush=True)
            if reset is not None:
                ri, rp, moved = reset
                print("reset %d: %d points of generation %d at frame %d; they had moved %.4f m in the frame before, %.4f m from their targets after this frame" % (
                    state["resets"], len(ri), gen, frame, moved, float(np.linalg.norm(P[ri] - rp, axis=1).max())), flush=True)
                reset = None
            state["frames"] += 1
            state["times"].append(ms)
            if FRAMES and frame >= FRAMES:
                why = "frame limit"
            if frame % EVERY == 0:
                print("generation %d frame %d, last 300 frames %.1f ms median, %d grabbed, %d seam pairs (widest %.4f m), edge max %.2f, y %.3f..%.3f, moved %.1e m (point %d)" % (
                    gen, frame, float(np.median(state["times"][-300:])), len(grab), len(pairs), widest, edge.max(), P[:, 1].min(), P[:, 1].max(), motion,
                    int(np.abs(P - before).max(axis=1).argmax())), flush=True)
            spare = 1.0 / FPS - (time.perf_counter() - t0)   # no faster than the display: the GPU is shared with Houdini
            if spare > 0:
                time.sleep(spare)
        if rec is not None:
            rec.close(); rect.close()
        hdr[0] += 1; hdr[6] = 2; hdr[0] += 1
        return why

    t_start = time.time()
    why = int(ctl[4])
    while not isinstance(why, str):
        t0 = time.perf_counter()
        gen = why
        try:
            why = run(gen)
        except FileNotFoundError:                           # while the pattern is dragged the generations follow each other
            why = int(ctl[4]) if int(ctl[4]) != gen else "no file for generation %d" % gen   # faster than they are built
        gc.collect()
        print("generation %d ended after %.1f s: %s" % (gen, time.perf_counter() - t0, why if isinstance(why, str) else "generation %d wanted" % why), flush=True)
    wall, times = time.time() - t_start, state["times"]
    print("solver ended (%s): %d frames in %.1f s = %.1f frames/s, step median %.1f ms" % (
        why, state["frames"], wall, state["frames"] / max(wall, 1e-9), float(np.median(times)) if times else 0.0), flush=True)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix")
    ap.add_argument("--idle", type=float, default=25.0)
    ap.add_argument("--ke", type=float, default=100.0)   # contact stiffness: at 10 (Newton's example) the cloth sank up to 15 mm into the body (zs_contact.out)
    ap.add_argument("--eps", type=float, default=1.0e-4)  # m/s: slower sliding meets a friction that grows with the speed; at
    # Newton's 1e-2 cloth on the ground crept on at 0.1 mm a frame and never came to rest (zc_ground*.out)
    ap.add_argument("--until-rest", action="store_true")
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--frames", type=int, default=0)       # end after this many frames of a generation (0: no limit)
    ap.add_argument("--every", type=int, default=300)      # a progress line every this many frames
    a = ap.parse_args()
    solve(a.prefix, a.idle, a.ke, a.eps, a.until_rest, a.trace, a.frames, a.every)
    os._exit(0)                                             # skip the interpreter's teardown of Warp and CUDA (2 to 10 s)
