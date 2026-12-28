"""Contacts of the cloth solver process (garment_link.py; Newton environment only: it imports Warp).

Newton 1.8.0's SolverStyle3D (newton/_src/solvers/style3d/collision/collision.py) evaluates the cloth's contacts in
Collision.accumulate_contact_force once per nonlinear iteration and multiplies their Hessian in
Collision.hessian_multiply inside the PCG solve.  garment_link replaces both with the kernels here; Newton's broad
phase (Collision.frame_begin: the BVH candidate lists broad_phase_vf / _ee / _ef) is kept.

Why own kernels (research/garment_probes/zj_self_jitter.out):
  - Newton's cloth-against-cloth kernels exclude only primitives that share a point index.  velvet's panels are not
    welded: a seam is a pair of points of two panels pulled together (garment_link seam_force), so the triangles and
    edges on both sides of a seam were contacts of each other and pushed the seam open by the collision thickness
    while the seam spring pulled it shut.  Here two points sewn together count as one point (`weld`: the smallest
    point number of the sewn group), and a contact between primitives that share a welded point is skipped.
  - Newton puts only the diagonal blocks of a contact's Hessian into the solve, so each side of a vertex-face or
    edge-edge contact moves as if the other were fixed: in a stack of layers both moved apart the whole depth, the
    contact let go, gravity brought them back, and the cloth never came to rest.  Here every contact is also written
    to a list and contact_mul adds its off-diagonal blocks (k w_i w_j A) to the matrix product, so a contact is solved
    as one spring between its points (as the seam springs are).
  - Per point collision thickness (a side, Garment Pattern's Collision Thickness per panel): the thickness of a
    contact is the sum of its two sides' thicknesses.
  - A vertex-face contact is with the closest point of the face (Newton's triangle_closest_point: inside, on an edge
    or a corner), so a vertex at a fold or a seam of another layer, beside both faces, still keeps its distance: with
    the point projected on the face's plane such a vertex was in no contact, crept toward the fold, caught, dropped
    2 mm and came back in a 13 frame cycle for good (zj_self_jitter.out).  It pushes to the side the vertex was on at
    the start of the substep (x_prev), so a vertex that went through a face in one substep is brought back instead of
    being pushed out on the wrong side.
  - Cloth-to-cloth friction (MD's fabric Friction between layers, docs/md_comparison.md row 602): mu = the sqrt of
    the two sides' fabric Friction (the face's and edge's lerped at the contact), on vertex-face and edge-edge contacts
    that press (depth > 0).  Not a Coulomb force regularized at a slip speed (that kept a dropped garment moving
    0.6 - 2.6 mm a frame for good, zj_self_jitter.out) but a damper on the tangential slip of the substep: a force
    -D u_t and Hessian D (I - n n^T), D = mu k depth / max(|u_t|, |v_t| dt, eps dt), capped at FRICTION_CAP, so a
    slip within eps dt is held still (no stick-slip, no jitter) and a faster one meets about mu times the normal force;
    |v_t| dt (the slip speed at the substep's start) keeps a sliding point sliding instead of stopping each substep.
    That memory fades out below SLIP_MEMORY (the solver's rest speed, 1.2 mm/s): kept at every speed, a point of a
    crumpled pile whose layers lie near their friction's slope crept on at 0.7 - 1 mm/s (Coulomb's force is the same
    at every sliding speed) and the starter dropped from 30 cm with Cloth Against Cloth rested within 1,500 frames in
    1 of 5 runs (test_sim_fabric self).  Faded out below the rest speed and with the cap at 1e5 instead of 1e4 N/m
    (at 1e4 it rested in 1 of 3; the cap alone at 1e6, 4 of 7): 4 of 4 rested after 282 - 439 frames (5 of 5 with
    the cap at 1e6, 247 - 810), and gently dropped 183 - 1,024 frames (4 of 4); the slick square of
    test_fold_bond_fabric friction still slides 64 mm in 20 frames (it passes the rest speed in its first substeps).
    Faded out below STRIBECK (10 mm/s) instead, that square never started.
    Measured (a 15 cm square resting on a 30 cm one on a 20 degree slope, tests/test_fold_bond_fabric.py friction):
    Friction 0.05 slides 64 mm in 20 frames (g (sin - mu cos): 72 mm), 0.3 and 0.8 hold to 0.0 mm and rest.
    With edge-edge contacts left frictionless only about 2/3 of mu acted (crossing edges carry part of the load).
  - A vertex over the inside of a face (within the reach) takes no contact with the edges and corners of the faces
    beside it: those contacts' normals lean, and their Hessian in the margin tied the layers sideways, so even with
    friction 0 the upper square crept 5 mm/s instead of sliding.
  - Edge through face (ef_untangle, Newton's untangling): Newton pushes with k x 2 thickness while the edge is through
    and with nothing once it is out; in a fold that switched on and off every few frames.  Here the push grows from 0
    with how far the edge is through, its off-diagonal blocks are in the solve, an edge and a face one pattern edge
    apart (a fold of one panel: the bending's to open) are not untangled, and the vertex-face and edge-edge contacts
    between the points of a tangle are left out while it lasts (they held the tangle on its wrong side).
  - Points of one panel that are closer than the contact's reach ((1 + MARGIN) x its thickness) in the flat pattern
    are the cloth itself, not a contact: a 4 mm a side thickness on a 10 mm grid (8 mm a contact, more than the
    7.1 mm from a point to the diagonal of the next square) pushed the panel apart within itself: the upper square of
    test_sim_fabric layers rested 219 mm wide instead of 200.
  - Contacts near their thickness: layers resting on each other sit at the contact's edge, where its stiffness came
    and went between iterations.  The Hessian is in the solve from (1 + HOLD) x the thickness on (no force until the
    thickness), and motion toward each other within the thickness is damped (DAMPING x the stiffness).  From
    (1 + MARGIN) on (the first version) a layer falling 1 mm onto another hovered in that band, slowed by the Hessian
    but with no normal force, so no friction held it: with Friction 0.8 it slid 15 cm; from (1 + HOLD) on it rests
    after 36 frames, 7 mm from where it landed.  Damped
    from the reach on, a layer hovered: on a fine mesh the stiffness is mostly the stretch's, the damping let the upper
    layer sink slower than the 1.2 mm/s at which the cloth counts as at rest, and it rested 1.9 mm (4 mm thickness)
    and 0.3 mm (1.5 mm) above its thickness (test_sim_fabric layers).
  - Body and ground: a point deep inside that is not moving further in is pushed out at PUSH_SPEED at most (see
    body_contact).
  Measured (zj_self_jitter.out, the starter garment dropped on the ground, Cloth Against Cloth on): before, the
  largest point motion stayed 5 - 7 mm a frame and the cloth never rested; with all of the above it rests.
  - Body and ground friction with a static and a kinetic coefficient (MD's Avatar Static / Kinetic Friction).
    Newton's body-particle contact (vbd/rigid_vbd_kernels.py evaluate_body_particle_contact) has one Coulomb
    coefficient sqrt(soft_contact_mu * shape_material_mu), regularized below friction_epsilon (m/s) by a linear ramp.
    Here the coefficient goes from the static one at rest to the kinetic one with the slip speed v:
    mu(v) = mu_k + (mu_s - mu_k) exp(-(v / STRIBECK)^2), each mixed with the fabric's Friction as Newton mixes them
    (sqrt(fabric * avatar)); the normal force, damping and regularization are Newton's.
    Newton's friction acts only on the slip within the substep (x - x_prev), which is 0 at the first nonlinear
    iteration: on a 20 degree slope with static friction 0.6 the cloth crept 1.7 mm/s for good and never rested.  At
    that iteration the contact decides from the other forces on the point (`pull`: inertia, stretch, bending, seams
    and pinch): if their tangential part is within the static limit, it sticks (the regularized friction's
    stiffness); else kinetic friction acts against it; a point that slid in the last substep gets kinetic friction
    against its velocity.  While new seams close (no gravity yet) there is no friction (`on` = 0): held back by
    friction, the seam over test_drape's ellipsoid pulled the cloth through it."""
import warp as wp
from newton._src.geometry.kernels import triangle_closest_point

MARGIN = 0.5                        # a contact's reach: (1 + MARGIN) x its thickness (the pattern-near and over-a-face tests)
HOLD = 0.1                          # ... and from (1 + HOLD) x the thickness on for the contacts' Hessian and friction
DAMPING = 1.0                       # cloth contacts resist the layers' motion toward each other with DAMPING x their stiffness
PUSH_SPEED = 1.0                    # m/s: the fastest a contact pushes a point out of the body or the ground
LAYER_COS = 0.8                     # Layer: two panels lie in layers where their fronts are within 37 degrees (overlapping); at
                                    # a seam or a fold, where they meet at an angle, the contact keeps the side as without layers.
                                    # At 60 degrees two T-shirts (tests/test_layers_state.py multi) crept on, 0.3 mm per 500 frames
                                    # (with the edges' contacts also pushed along the layers; at 37 one run rested)
VIN = 0.01                          # m/s: a point moving into the body this fast or faster is pushed out with the whole depth
STRIBECK = 0.01                     # m/s: the slip speed at which friction has gone most of the way from static to kinetic
FRICTION_CAP = 1.0e5                # N/m: the stiffest the cloth-against-cloth friction damper gets
SLIP_MEMORY = 1.2e-3                # m/s: a slip slower than this (garment_link's rest speed) is not kept from the substep before


@wp.func
def _tri_normal(a: wp.vec3, b: wp.vec3, c: wp.vec3):
    n = wp.cross(b - a, c - a)
    ln = wp.length(n)
    return wp.vec3(0.0) if ln < 1.0e-12 else n / ln


@wp.func
def _bary(a: wp.vec3, b: wp.vec3, c: wp.vec3, p: wp.vec3):
    v0 = a - c
    v1 = b - c
    v2 = p - c
    d00 = wp.dot(v0, v0)
    d01 = wp.dot(v0, v1)
    d02 = wp.dot(v0, v2)
    d11 = wp.dot(v1, v1)
    d12 = wp.dot(v1, v2)
    den = d00 * d11 - d01 * d01
    inv = 0.0 if wp.abs(den) < 1.0e-12 else 1.0 / den
    u = (d11 * d02 - d01 * d12) * inv
    v = (d00 * d12 - d01 * d02) * inv
    return wp.vec3(u, v, 1.0 - u - v)


@wp.func
def _coulomb_scale(u: float, eps: float):
    # Newton's _regularized_coulomb_scale: 1/u above eps, a linear ramp with matching value and slope below
    if u > eps and u > 0.0:
        return 1.0 / u
    if eps > 0.0:
        return (-u / eps + 2.0) / eps
    return 0.0


@wp.func
def _record(cnt: wp.array(dtype=wp.int32), cmax: int, cidx: wp.array2d(dtype=wp.int32), cw: wp.array2d(dtype=float),
            ca: wp.array(dtype=wp.mat33), i0: int, i1: int, i2: int, i3: int, i4: int, w: wp.vec4, w4: float, A: wp.mat33):
    # a contact between up to 5 points whose Hessian is A (w_i w_j) for points i, j: contact_mul adds its
    # off-diagonal blocks to the solve (the diagonal ones are in the contact Hessian diagonal)
    slot = wp.atomic_add(cnt, 0, 1)
    if slot < cmax:
        cidx[slot, 0] = i0
        cidx[slot, 1] = i1
        cidx[slot, 2] = i2
        cidx[slot, 3] = i3
        cidx[slot, 4] = i4
        for j in range(4):
            cw[slot, j] = w[j]
        cw[slot, 4] = w4
        ca[slot] = A


@wp.kernel
def body_contact(dt: float, q_prev: wp.array(dtype=wp.vec3), q: wp.array(dtype=wp.vec3), ke: float, kd: float,
                 mu_sp: wp.array(dtype=float), mu_kp: wp.array(dtype=float), eps: float, radius: wp.array(dtype=float),
                 c_particle: wp.array(dtype=int), c_count: wp.array(dtype=int), c_max: int, c_shape: wp.array(dtype=int),
                 c_body_pos: wp.array(dtype=wp.vec3), c_body_vel: wp.array(dtype=wp.vec3), c_normal: wp.array(dtype=wp.vec3),
                 shape_margin: wp.array(dtype=float), shape_body: wp.array(dtype=int), body_q: wp.array(dtype=wp.transform),
                 pull: wp.array(dtype=wp.vec3), qd: wp.array(dtype=wp.vec3), on: wp.array(dtype=float),
                 rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
    t = wp.tid()
    if t >= wp.min(c_max, c_count[0]):
        return
    p = c_particle[t]
    mu_s = mu_sp[p]                                   # the point's fabric Friction mixed with the avatar's (Fabric List)
    mu_k = mu_kp[p]
    s = c_shape[t]
    b = shape_body[s]
    X = wp.transform_identity()
    if b >= 0:
        X = body_q[b]
    bx = wp.transform_point(X, c_body_pos[t])
    n = c_normal[t]
    margin = shape_margin[s] if shape_margin.shape[0] > 0 else 0.0
    dist = wp.dot(n, q[p] - bx)
    depth = radius[p] + margin - dist
    if depth <= 0.0:
        return
    # A point deep inside (a panel placed through the body or below the ground) is pushed out at no more than
    # PUSH_SPEED: the contact's spring pulls toward the surface moved at most PUSH_SPEED dt from where the point was at
    # the start of the substep.  Pushed out at once, it left with the whole depth in one substep as its velocity (a
    # starter garment 0.3 m below the ground flew 9 m up: zj_self_jitter.out).  A point moving in (cloth falling onto
    # the body) gets the whole depth, blended in over its first VIN m/s inward: limited always, 13 - 14 points of
    # test_drape's ellipsoid sank through; limited only within the Skin Offset's surface, closing seams pulled the
    # starter through test_sew_gizmo's flat body (100 - 145 points inside); switched by the direction it moved, the
    # garment on that body swung 0.1 mm a frame for good (research/garment_probes/zj_self_jitter.out)
    vin = wp.clamp(-wp.dot(n, qd[p] - wp.transform_vector(X, c_body_vel[t])) / VIN, 0.0, 1.0)
    depth = depth - (1.0 - vin) * wp.max(0.0, radius[p] + margin - wp.dot(n, q_prev[p] - bx) - PUSH_SPEED * dt)
    if depth <= 0.0:
        return
    fn = ke * depth
    f = n * fn
    H = ke * wp.outer(n, n)
    u = (q[p] - q_prev[p]) - wp.transform_vector(X, c_body_vel[t]) * dt
    if wp.dot(n, u) < 0.0:
        D = (kd / dt) * wp.outer(n, n)
        H = H + D
        f = f - D * u
    if on[0] == 0.0:
        wp.atomic_add(rhs, p, f)
        wp.atomic_add(hd, p, H)
        return
    ut = u - n * wp.dot(n, u)
    un = wp.length(ut)
    T = wp.identity(3, float) - wp.outer(n, n)
    if un > 0.0:
        r = un / dt / STRIBECK
        mu = mu_k + (mu_s - mu_k) * wp.exp(-r * r)
        sc = mu * fn * _coulomb_scale(un, eps * dt)
        f = f - sc * ut
        H = H + sc * T
    else:
        # No slip yet: the first nonlinear iteration of a substep starts every point where it was (q = q_prev), so
        # Newton's form (friction only once there is slip; its VBD solver iterates each point to convergence) left
        # that iteration without friction, and the few iterations after it never took the slide back: a point held by
        # static friction 0.52 crept 1.7 mm/s down a 20 degree slope (tan 0.36) and never rested (tests/
        # test_sim_fabric.py).  Here the pull along the surface (pull: the other forces on the point, without
        # contacts) decides as Coulomb's law does: within the static cone the point sticks (the ramp's stiffness at no
        # slip holds it), past it kinetic friction acts against the pull.  A point that slid in the last substep
        # (faster than STRIBECK, fully from 2 x STRIBECK) gets kinetic friction against that velocity instead.  As a
        # switch at STRIBECK, or without it, the starter on test_sew_gizmo's flat body swung 0.1 mm a frame for good
        # or test_drape's ellipsoid never rested (zj_self_jitter.out).
        pt = pull[p] - n * wp.dot(n, pull[p])
        lp = wp.length(pt)
        vt = qd[p] - wp.transform_vector(X, c_body_vel[t])
        vt = vt - n * wp.dot(n, vt)
        lv = wp.length(vt)
        slide = wp.clamp(lv / STRIBECK - 1.0, 0.0, 1.0)
        if slide > 0.0:
            f = f - vt * (slide * mu_k * fn / lv)
        if lp <= mu_s * fn:
            H = H + (1.0 - slide) * mu_s * fn * _coulomb_scale(0.0, eps * dt) * T
        else:
            f = f - pt * ((1.0 - slide) * mu_k * fn / lp)
    wp.atomic_add(rhs, p, f)
    wp.atomic_add(hd, p, H)


@wp.func
def _pattern_near(x: wp.vec3, a: wp.vec3, b: wp.vec3, c: wp.vec3, reach: float):
    # the pattern point x within reach of the pattern triangle abc (degenerate triangles: of its corners)
    n = wp.cross(b - a, c - a)
    if wp.length(n) > 1.0e-12:
        cp, w, feature = triangle_closest_point(a, b, c, x)
        return wp.length(x - cp) < reach
    return wp.min(wp.min(wp.length(x - a), wp.length(x - b)), wp.length(x - c)) < reach


@wp.func
def _slip_friction(ru: wp.vec3, rv: wp.vec3, nn: wp.vec3, limit: float, eps_dt: float, dt: float):
    # Friction between layers: against the slip ru of one side over the other in this substep, a damper
    # D = mu fn / max(slip, slip of the substep before, eps dt) held to FRICTION_CAP; below the regularization it
    # sticks.  The slip speed rv the substep started with is part of it: with the slip of this substep alone, every
    # substep began stuck (no slip yet at the first iteration) and a layer on a slope steeper than its friction never
    # slid.  Returns the force on the first side and the tangential block for the contact's matrix (contact_mul
    # solves it between both sides: the jitter of the earlier Coulomb friction came from each side moving as if the
    # other were fixed)
    ut = ru - nn * wp.dot(nn, ru)
    vt = rv - nn * wp.dot(nn, rv)
    # the slip kept from the substep before fades in from SLIP_MEMORY to twice it: a point slower than the rest speed
    # starts its substep stuck again, so a pile's layers near their friction's slope stop instead of creeping on
    mem = wp.length(vt) * dt * wp.clamp(wp.length(vt) / SLIP_MEMORY - 1.0, 0.0, 1.0)
    D = wp.min(limit / wp.max(wp.max(wp.length(ut), mem), eps_dt), FRICTION_CAP)
    return -ut * D, D * (wp.identity(3, float) - wp.outer(nn, nn))


@wp.func
def _grouped(i: int, j: int, grp: wp.array(dtype=wp.int32), mode: int):
    # points i and j may touch: neither is of a deactivated panel (group -1: other cloth passes through it), and with
    # Cloth Against Cloth off (mode 1) only points of different groups (another layer, a frozen panel, another
    # garment) collide
    if grp[i] < 0 or grp[j] < 0:
        return False
    if mode == 1 and grp[i] == grp[j]:
        return False
    return True


@wp.func
def _layered(i: int, j: int, lay: wp.array(dtype=wp.int32), pn: wp.array(dtype=wp.vec3)):
    # points i and j are of different layers lying over each other: their front normals within 60 degrees
    if lay[i] == lay[j]:
        return False
    a = pn[i]
    b = pn[j]
    la = wp.length(a)
    lb = wp.length(b)
    if la < 1.0e-20 or lb < 1.0e-20:
        return False
    return wp.dot(a, b) > LAYER_COS * la * lb


@wp.func
def _pair_k(stiff: float, x: float, y: float):
    # the contact stiffness of two sides with diagonals x and y: in series; a frozen side (diagonal 0: it does not
    # move) leaves the other's, as two equal sides would give (with the series form a frozen layer took no contact)
    if x > 0.0 and y > 0.0:
        return stiff * x * y / (x + y)
    return stiff * (x + y) * 0.5


@wp.func
def _vf_usable(v: int, a: int, b: int, c: int, q: wp.array(dtype=wp.vec3), weld: wp.array(dtype=wp.int32),
               tangled: wp.array(dtype=wp.int32), rad: wp.array(dtype=float), uvp: wp.array(dtype=wp.vec3),
               comp: wp.array(dtype=wp.int32), grp: wp.array(dtype=wp.int32), mode: int):
    # a vertex-face pair that can be a contact: not a corner of the face in the welded garment, not both in a tangle
    # (ef_untangle alone moves it apart), a face with an area, and not as close in the flat pattern (the cloth itself)
    if not _grouped(v, a, grp, mode):
        return False
    wv = weld[v]
    if weld[a] == wv or weld[b] == wv or weld[c] == wv:
        return False
    if tangled[v] != 0 and (tangled[a] != 0 or tangled[b] != 0 or tangled[c] != 0):
        return False
    if wp.length(_tri_normal(q[a], q[b], q[c])) == 0.0:
        return False
    cp, w, feature = triangle_closest_point(q[a], q[b], q[c], q[v])
    th = rad[v] + w[0] * rad[a] + w[1] * rad[b] + w[2] * rad[c]
    if comp[v] == comp[a] and _pattern_near(uvp[v], uvp[a], uvp[b], uvp[c], th * (1.0 + MARGIN)):
        return False
    return True


@wp.kernel
def vf_contact(q: wp.array(dtype=wp.vec3), q_prev: wp.array(dtype=wp.vec3), tri: wp.array2d(dtype=int), bp: wp.array2d(dtype=int),
               weld: wp.array(dtype=wp.int32), rad: wp.array(dtype=float), diag: wp.array(dtype=float), stiff: float,
               tangled: wp.array(dtype=wp.int32), cnt: wp.array(dtype=wp.int32), cmax: int, cidx: wp.array2d(dtype=wp.int32),
               cw: wp.array2d(dtype=float), ca: wp.array(dtype=wp.mat33), uvp: wp.array(dtype=wp.vec3), comp: wp.array(dtype=wp.int32),
               fric: wp.array(dtype=float), on: wp.array(dtype=float), eps_dt: float, qd: wp.array(dtype=wp.vec3), dt: float,
               grp: wp.array(dtype=wp.int32), mode: int, lay: wp.array(dtype=wp.int32), tsign: wp.array(dtype=float),
               pn: wp.array(dtype=wp.vec3), rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
    v = wp.tid()
    x = q[v]
    wv = weld[v]
    # Over the inside of a face of a layer, the vertex's contacts with that layer's edges and corners (the faces
    # beside it, whose closest point is their shared edge) are left out: their direction leans along the layer by as
    # much as the vertex is off the edge, and their stiffness (in the solve from (1 + MARGIN) x the thickness) tied
    # the vertex to the layer along it - a frictionless square on a 20 degree slope crept 5 mm/s over the cloth
    # under it instead of sliding.  Beside a fold or a seam (over no face) the edges still hold it
    over = int(0)
    for i in range(bp[0, v]):
        f = bp[i + 1, v]
        a = tri[f, 0]
        b = tri[f, 1]
        c = tri[f, 2]
        if over == 0 and _vf_usable(v, a, b, c, q, weld, tangled, rad, uvp, comp, grp, mode):
            cp, w, feature = triangle_closest_point(q[a], q[b], q[c], x)
            th = rad[v] + w[0] * rad[a] + w[1] * rad[b] + w[2] * rad[c]
            if w[0] > 0.0 and w[1] > 0.0 and w[2] > 0.0 and wp.length(x - cp) < th * (1.0 + MARGIN):
                over = 1
    for i in range(bp[0, v]):
        f = bp[i + 1, v]
        a = tri[f, 0]
        b = tri[f, 1]
        c = tri[f, 2]
        if not _vf_usable(v, a, b, c, q, weld, tangled, rad, uvp, comp, grp, mode):
            continue
        n = _tri_normal(q[a], q[b], q[c])
        cp, w, feature = triangle_closest_point(q[a], q[b], q[c], x)   # Newton's: the face, one of its edges or corners
        dvec = x - cp
        th = rad[v] + w[0] * rad[a] + w[1] * rad[b] + w[2] * rad[c]
        if wp.length(dvec) >= th * (1.0 + MARGIN):
            continue
        inside = w[0] > 0.0 and w[1] > 0.0 and w[2] > 0.0
        if over != 0 and not inside:
            continue
        pvec = q_prev[v] - (w[0] * q_prev[a] + w[1] * q_prev[b] + w[2] * q_prev[c])
        nn = wp.vec3(0.0)
        if inside and _layered(v, a, lay, pn):
            # Layer (MD's Use Layer): over a face of another layer lying over it the vertex goes to the outer side (the
            # front, the pattern's ccw normal times tsign) of a lower layer and to the inner side of a higher one,
            # whichever side it is on now: a layer that started inside the one below it is pushed through to its outside
            nn = n * tsign[f]
            if lay[v] < lay[a]:
                nn = -nn
        elif inside:                                        # over the face: pushed out to the side it was on before
            d = wp.dot(dvec, n)
            dp = wp.dot(pvec, n)
            side = wp.sign(dp) if wp.abs(dp) > 1.0e-9 else (wp.sign(d) if wp.abs(d) > 1.0e-9 else 1.0)
            nn = n * side
        elif wp.dot(pvec, dvec) < 0.0 and wp.length(pvec) > 1.0e-9:
            nn = wp.normalize(pvec)                         # past an edge or corner in this substep: back the way it came
        elif wp.length(dvec) > 1.0e-9:
            nn = wp.normalize(dvec)                         # beside an edge or corner: away from it
        else:
            continue
        depth = th - wp.dot(dvec, nn)
        if depth <= -th * HOLD or (depth <= 0.0 and not inside):
            continue                                        # (an edge or corner only once within the thickness: see above)
        depth = wp.max(depth, 0.0)
        fs = (diag[a] + diag[b] + diag[c]) / 3.0
        vs = diag[v]
        k = _pair_k(stiff, vs, fs)
        if k <= 0.0:
            continue                                        # both sides frozen
        force = nn * (k * depth)
        A = k * wp.outer(nn, nn)
        un = wp.dot((x - q_prev[v]) - (w[0] * (q[a] - q_prev[a]) + w[1] * (q[b] - q_prev[b]) + w[2] * (q[c] - q_prev[c])), nn)
        if un < 0.0 and DAMPING > 0.0 and depth > 0.0:         # approaching in this substep: damped
            force = force - nn * (DAMPING * k * un)
            A = A * (1.0 + DAMPING)
        mu = wp.sqrt(wp.max(fric[v], 0.0) * wp.max(w[0] * fric[a] + w[1] * fric[b] + w[2] * fric[c], 0.0))
        if depth > 0.0 and mu > 0.0 and on[0] != 0.0:
            # friction between layers: the fabrics' Friction mixed as sqrt(a x b) (_slip_friction)
            df, dA = _slip_friction((x - q_prev[v]) - (w[0] * (q[a] - q_prev[a]) + w[1] * (q[b] - q_prev[b]) + w[2] * (q[c] - q_prev[c])),
                                    qd[v] - (w[0] * qd[a] + w[1] * qd[b] + w[2] * qd[c]), nn, mu * k * depth, eps_dt, dt)
            force = force + df
            A = A + dA
        wp.atomic_add(rhs, v, force)
        wp.atomic_sub(rhs, a, force * w[0])
        wp.atomic_sub(rhs, b, force * w[1])
        wp.atomic_sub(rhs, c, force * w[2])
        wp.atomic_add(hd, v, A)
        wp.atomic_add(hd, a, A * (w[0] * w[0]))
        wp.atomic_add(hd, b, A * (w[1] * w[1]))
        wp.atomic_add(hd, c, A * (w[2] * w[2]))
        _record(cnt, cmax, cidx, cw, ca, v, a, b, c, v, wp.vec4(1.0, -w[0], -w[1], -w[2]), 0.0, A)


@wp.kernel
def ee_contact(q: wp.array(dtype=wp.vec3), q_prev: wp.array(dtype=wp.vec3), edges: wp.array2d(dtype=int), bp: wp.array2d(dtype=int),
               weld: wp.array(dtype=wp.int32), rad: wp.array(dtype=float), diag: wp.array(dtype=float), stiff: float,
               tangled: wp.array(dtype=wp.int32), cnt: wp.array(dtype=wp.int32), cmax: int, cidx: wp.array2d(dtype=wp.int32), cw: wp.array2d(dtype=float),
               ca: wp.array(dtype=wp.mat33), uvp: wp.array(dtype=wp.vec3), comp: wp.array(dtype=wp.int32),
               fric: wp.array(dtype=float), on: wp.array(dtype=float), eps_dt: float, qd: wp.array(dtype=wp.vec3), dt: float,
               grp: wp.array(dtype=wp.int32), mode: int,
               rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
    e = wp.tid()
    a0 = edges[e, 2]
    a1 = edges[e, 3]
    o0 = edges[e, 0]
    o1 = edges[e, 1]
    wa0 = weld[a0]
    wa1 = weld[a1]
    x0 = q[a0]
    x1 = q[a1]
    len0 = wp.length(x0 - x1)
    k0 = (diag[a0] + diag[a1]) / 2.0
    for i in range(bp[0, e]):
        g = bp[i + 1, e]
        b0 = edges[g, 2]
        b1 = edges[g, 3]
        wb0 = weld[b0]
        wb1 = weld[b1]
        if wb0 == wa0 or wb0 == wa1 or wb1 == wa0 or wb1 == wa1:
            continue                                        # edges that share a point of the welded garment
        if (tangled[a0] != 0 or tangled[a1] != 0) and (tangled[b0] != 0 or tangled[b1] != 0):
            continue
        if not _grouped(a0, b0, grp, mode):
            continue
        x2 = q[b0]
        x3 = q[b1]
        st = wp.closest_point_edge_edge(x0, x1, x2, x3, 1.0e-5)
        s = st[0]
        t = st[1]
        if s <= 0.0 or s >= 1.0 or t <= 0.0 or t >= 1.0:
            continue
        c1 = wp.lerp(x0, x1, s)
        c2 = wp.lerp(x2, x3, t)
        dvec = c1 - c2
        dist = wp.length(dvec)
        th = (1.0 - s) * rad[a0] + s * rad[a1] + (1.0 - t) * rad[b0] + t * rad[b1]
        half = (len0 + wp.length(x2 - x3)) * 0.25           # Newton: edges of neighbouring triangles keep less apart
        ob0 = weld[edges[g, 0]]
        ob1 = weld[edges[g, 1]]
        if weld[o0] == wb0 or weld[o0] == wb1 or weld[o1] == wb0 or weld[o1] == wb1 or ob0 == wa0 or ob0 == wa1 or ob1 == wa0 or ob1 == wa1:
            th = wp.min(th, half)
        if dist >= th * (1.0 + MARGIN):
            continue
        if comp[a0] == comp[b0] and wp.length(wp.lerp(uvp[a0], uvp[a1], s) - wp.lerp(uvp[b0], uvp[b1], t)) < th * (1.0 + MARGIN):
            continue                                        # as close in the flat pattern: the cloth itself
        pvec = wp.lerp(q_prev[a0], q_prev[a1], s) - wp.lerp(q_prev[b0], q_prev[b1], t)
        nn = wp.vec3(0.0)
        # (Layer: no direction between edges.  Edges of two layers lying over each other cross everywhere in
        # projection; pushed along the lower's normals the pairs at two T-shirts' necklines never came to rest, and the
        # faces' contacts (vf_contact) already put the layers in order)
        if wp.dot(pvec, dvec) < 0.0 and wp.length(pvec) > 1.0e-9:
            nn = wp.normalize(pvec)                         # they crossed in this substep: back to the side they came from
        elif dist > 1.0e-9:
            nn = dvec / dist
        else:
            continue
        depth = th - wp.dot(dvec, nn)
        if depth <= -th * HOLD:
            continue
        depth = wp.max(depth, 0.0)
        k1 = (diag[b0] + diag[b1]) / 2.0
        k = _pair_k(stiff, k0, k1)
        if k <= 0.0:
            continue
        force = nn * (k * depth)
        A = k * wp.outer(nn, nn)
        un = wp.dot(wp.lerp(x0 - q_prev[a0], x1 - q_prev[a1], s) - wp.lerp(x2 - q_prev[b0], x3 - q_prev[b1], t), nn)
        if un < 0.0 and DAMPING > 0.0 and depth > 0.0:
            force = force - nn * (DAMPING * k * un)
            A = A * (1.0 + DAMPING)
        mu = wp.sqrt(wp.max(wp.lerp(fric[a0], fric[a1], s), 0.0) * wp.max(wp.lerp(fric[b0], fric[b1], t), 0.0))
        if depth > 0.0 and mu > 0.0 and on[0] != 0.0:
            # friction as vf_contact's: crossing edges of two resting layers carry part of the weight (a third of it
            # on test grids), and without it a layer slid at two thirds of its friction
            df, dA = _slip_friction(wp.lerp(x0 - q_prev[a0], x1 - q_prev[a1], s) - wp.lerp(x2 - q_prev[b0], x3 - q_prev[b1], t),
                                    wp.lerp(qd[a0], qd[a1], s) - wp.lerp(qd[b0], qd[b1], t), nn, mu * k * depth, eps_dt, dt)
            force = force + df
            A = A + dA
        wp.atomic_add(rhs, a0, force * (1.0 - s))
        wp.atomic_add(rhs, a1, force * s)
        wp.atomic_sub(rhs, b0, force * (1.0 - t))
        wp.atomic_sub(rhs, b1, force * t)
        wp.atomic_add(hd, a0, A * ((1.0 - s) * (1.0 - s)))
        wp.atomic_add(hd, a1, A * (s * s))
        wp.atomic_add(hd, b0, A * ((1.0 - t) * (1.0 - t)))
        wp.atomic_add(hd, b1, A * (t * t))
        _record(cnt, cmax, cidx, cw, ca, a0, a1, b0, b1, a0, wp.vec4(1.0 - s, s, t - 1.0, -t), 0.0, A)


@wp.func
def _near(i: int, j: int, uvp: wp.array(dtype=wp.vec3), comp: wp.array(dtype=wp.int32), reach: wp.array(dtype=float)):
    return comp[i] == comp[j] and wp.length(uvp[i] - uvp[j]) <= reach[i]


@wp.func
def _gradient(R: wp.vec3, E: wp.vec3, N: wp.vec3):
    # Volino & Magnenat-Thalmann 2006 (Newton's intersection_gradient_vector)
    en = wp.dot(E, N)
    if wp.abs(en) > 1.0e-6:
        return R - 2.0 * N * wp.dot(E, R) / en
    return R


@wp.kernel
def ef_untangle(q: wp.array(dtype=wp.vec3), tri: wp.array2d(dtype=int), edges: wp.array2d(dtype=int), bp: wp.array2d(dtype=int),
                weld: wp.array(dtype=wp.int32), rad: wp.array(dtype=float), diag: wp.array(dtype=float), stiff: float,
                cnt: wp.array(dtype=wp.int32), cmax: int, cidx: wp.array2d(dtype=wp.int32), cw: wp.array2d(dtype=float),
                ca: wp.array(dtype=wp.mat33), uvp: wp.array(dtype=wp.vec3), comp: wp.array(dtype=wp.int32), reach: wp.array(dtype=float),
                grp: wp.array(dtype=wp.int32), mode: int,
                tangled: wp.array(dtype=wp.int32), rhs: wp.array(dtype=wp.vec3), hd: wp.array(dtype=wp.mat33)):
    # Newton's solve_untangling_kernel (an edge through a face is pushed out along the gradient of the intersection
    # contour) with faces that share a point of the welded garment with the edge skipped and per point thickness
    e = wp.tid()
    a = edges[e, 2]
    b = edges[e, 3]
    v0 = q[a]
    v1 = q[b]
    if wp.length(v0 - v1) < 5.0e-4:
        return
    wa = weld[a]
    wb = weld[b]
    E = wp.normalize(v0 - v1)
    N2 = wp.vec3(0.0)
    N3 = wp.vec3(0.0)
    if edges[e, 0] >= 0:
        N2 = _tri_normal(v0, v1, q[edges[e, 0]])
    if edges[e, 1] >= 0:
        N3 = _tri_normal(v0, v1, q[edges[e, 1]])
    k0 = (diag[a] + diag[b]) / 2.0
    f0 = wp.vec3(0.0)
    f1 = wp.vec3(0.0)
    h0 = wp.mat33(0.0)
    h1 = wp.mat33(0.0)
    hit = int(0)
    for i in range(bp[0, e]):
        fid = bp[i + 1, e]
        c0 = tri[fid, 0]
        c1 = tri[fid, 1]
        c2 = tri[fid, 2]
        w0 = weld[c0]
        w1 = weld[c1]
        w2 = weld[c2]
        if w0 == wa or w0 == wb or w1 == wa or w1 == wb or w2 == wa or w2 == wb:
            continue
        if not _grouped(a, c0, grp, mode):
            continue
        if _near(a, c0, uvp, comp, reach) or _near(a, c1, uvp, comp, reach) or _near(a, c2, uvp, comp, reach) or _near(b, c0, uvp, comp, reach) or _near(b, c1, uvp, comp, reach) or _near(b, c2, uvp, comp, reach):
            continue                                        # one edge apart in the pattern: a fold, the bending's to keep open
        x0 = q[c0]
        x1 = q[c1]
        x2 = q[c2]
        fn = wp.cross(x1 - x0, x2 - x1)
        if wp.length(fn) < 1.0e-8:
            continue
        fn = wp.normalize(fn)
        d1 = wp.dot(fn, v0 - x0)
        d2 = wp.dot(fn, v1 - x0)
        if d1 * d2 >= 0.0:
            continue
        d1 = wp.abs(d1)
        d2 = wp.abs(d2)
        hp = (v0 * d2 + v1 * d1) / (d2 + d1)
        bc = _bary(x0, x1, x2, hp)
        if bc[0] <= 0.0 or bc[1] <= 0.0 or bc[2] <= 0.0:
            continue
        G = wp.vec3(0.0)
        if edges[e, 0] >= 0:
            R = wp.cross(fn, N2)
            R = wp.vec3(0.0) if wp.length(R) < 1.0e-6 else wp.normalize(R)
            if wp.dot(wp.cross(E, R), wp.cross(E, q[edges[e, 0]] - hp)) < 0.0:
                R = -R
            G = G + _gradient(R, E, fn)
        if edges[e, 1] >= 0:
            R = wp.cross(fn, N3)
            R = wp.vec3(0.0) if wp.length(R) < 1.0e-6 else wp.normalize(R)
            if wp.dot(wp.cross(E, R), wp.cross(E, q[edges[e, 1]] - hp)) < 0.0:
                R = -R
            G = G + _gradient(R, E, fn)
        if wp.length(G) < 1.0e-12:
            continue
        G = wp.normalize(G)
        k1 = (diag[c0] + diag[c1] + diag[c2]) / 3.0
        k = _pair_k(stiff, k0, k1)
        if k <= 0.0:
            continue
        # Newton pushes with k * 2 thickness as long as the edge goes through the face and with nothing once it is out: in
        # a fold that force switched on and off every few frames and the cloth never came to rest (zj_self_jitter.out).
        # Here it grows from 0 with how far the edge is through (the nearer end's distance from the face's plane) and
        # with how far inside the face it goes through, so it is continuous
        kk = k
        force = G * (kk * wp.min(d1, d2))
        H = kk * wp.outer(G, G)
        eb0 = d2 / (d1 + d2)
        eb1 = d1 / (d1 + d2)
        f0 = f0 + force * eb0
        f1 = f1 + force * eb1
        h0 = h0 + H * (eb0 * eb0)
        h1 = h1 + H * (eb1 * eb1)
        _record(cnt, cmax, cidx, cw, ca, a, b, c0, c1, c2, wp.vec4(eb0, eb1, -bc[0], -bc[1]), -bc[2], H)
        wp.atomic_sub(rhs, c0, force * bc[0])
        wp.atomic_sub(rhs, c1, force * bc[1])
        wp.atomic_sub(rhs, c2, force * bc[2])
        wp.atomic_add(hd, c0, H * (bc[0] * bc[0]))
        wp.atomic_add(hd, c1, H * (bc[1] * bc[1]))
        wp.atomic_add(hd, c2, H * (bc[2] * bc[2]))
        hit = 1
        tangled[c0] = 1
        tangled[c1] = 1
        tangled[c2] = 1
    if hit != 0:
        tangled[a] = 1
        tangled[b] = 1
        wp.atomic_add(rhs, a, f0)
        wp.atomic_add(rhs, b, f1)
        wp.atomic_add(hd, a, h0)
        wp.atomic_add(hd, b, h1)


@wp.kernel
def contact_mul(x: wp.array(dtype=wp.vec3), cnt: wp.array(dtype=wp.int32), cmax: int, cidx: wp.array2d(dtype=wp.int32),
                cw: wp.array2d(dtype=float), ca: wp.array(dtype=wp.mat33), hx: wp.array(dtype=wp.vec3)):
    # the off-diagonal blocks A w_i w_j of the recorded contacts, times x (the diagonal ones are in hd)
    c = wp.tid()
    if c >= wp.min(cnt[0], cmax):
        return
    A = ca[c]
    for i in range(5):
        if cw[c, i] != 0.0:
            y = wp.vec3(0.0)
            for j in range(5):
                if j != i:
                    y = y + (A * x[cidx[c, j]]) * cw[c, j]
            wp.atomic_add(hx, cidx[c, i], y * cw[c, i])


@wp.kernel
def point_normals(q: wp.array(dtype=wp.vec3), tri: wp.array2d(dtype=int), tsign: wp.array(dtype=float), pn: wp.array(dtype=wp.vec3)):
    # Layer: each point's front normal (the outer side of its panel), the area-weighted sum of its triangles'; ee_contact
    # normalizes it (zeroed before)
    f = wp.tid()
    a = tri[f, 0]
    b = tri[f, 1]
    c = tri[f, 2]
    n = wp.cross(q[b] - q[a], q[c] - q[a]) * tsign[f]
    wp.atomic_add(pn, a, n)
    wp.atomic_add(pn, b, n)
    wp.atomic_add(pn, c, n)


@wp.kernel
def air_damping(qd: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), active: int, factor: float):
    i = wp.tid()
    if (flags[i] & active) != 0:
        qd[i] = qd[i] * factor
