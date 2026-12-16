"""Kinetic figures: formations that never stop moving, made for any number of
drones without a model. A turning double helix, a globe of segments, nested
rings tumbling like a gyroscope, a tornado of rings, a wave rolling through
a curtain, a turning galaxy, drones flowing round an outline, a figure that
pulses. Pure Python and numpy (no Blender needed to make the track).

    import kinetic as kn
    f, info = sc.kinetic_formation(cfg, "Helix", kn.helix(strands=2), hold_s=30)
    cfg["formations"].append(f)

Each function below returns a design (a small dict of its parameters);
show_config.kinetic_formation makes it for the show's drones, sizes it for
the spectators, keeps every drone the formation spacing apart and within
the speed limits (slowing it if it must), and stores the motion like any
moving figure. track() makes the raw motion, in design units.

Motion within the limits: drones climb and sink at only ~2 m/s but fly
sideways at ~10 m/s, so the designs that turn about the vertical (helix,
globe, tornado) can turn briskly even when big, while anything that moves
drones up and down (tumbling rings, a wave, a pulse, a galaxy turning in
its own plane) plays slower the bigger it is. info["speed"] says how fast
it plays (1 = as designed).

Every design names its parts (strands, segments, rings, arms...; no drone
is in two), so looks can color them apart with lk.by_part: a globe of
segments in alternating colors shows its turning far better than one
color.

  helix()   strands winding round a vertical axis, turning (DNA)
  globe()   a sphere of drones turning about the vertical, in segments
  gyro()    nested rings, each tumbling about its own axis
  tornado() stacked rings widening upwards, turning, the lower ones faster
  wave()    a curtain of drones with waves rolling through it
  galaxy()  spiral arms round a bright core, turning
  flow()    drones streaming round closed outlines (fp shapes)
  pulse()   any still figure swelling and settling, like a heartbeat or breath
  track()   the motion of a design: (positions frames x n x 3, parts)
"""

import math

import numpy as np

TAU = 2 * math.pi


def helix(strands=2, turns=2.0, aspect=1.6, period_s=20.0, direction=1):
    """Strands winding `turns` times round a vertical axis, the whole turning
    about it, one turn every period_s seconds (direction -1: the other way).
    aspect: height / width. Seen from the side the strands cross and uncross
    as it turns: DNA with 2 strands and about 2 turns, a twisting rope with 3
    or more. More turns pack the windings closer, until they read as stacked
    rings. Parts: "strand 1", "strand 2"..."""
    return {"kind": "helix", "strands": int(strands), "turns": float(turns), "aspect": float(aspect),
            "period_s": float(period_s), "direction": 1 if direction >= 0 else -1}


def globe(segments=6, period_s=24.0, direction=1):
    """A sphere of drones turning about the vertical, one turn every period_s.
    Parts: "segment 1".."segment N" (slices like an orange's, by longitude,
    turning with the sphere: color them alternately to show the turn)."""
    return {"kind": "globe", "segments": int(segments), "period_s": float(period_s),
            "direction": 1 if direction >= 0 else -1}


def gyro(rings=3, period_s=30.0):
    """Nested rings round one centre, each tumbling about its own axis at its
    own pace, like a gyroscope or an armillary sphere. They sit on spheres of
    different sizes, so they never meet however they turn. period_s: the
    slowest ring's tumble. Parts: "ring 1" (outermost).."ring N"."""
    return {"kind": "gyro", "rings": int(rings), "period_s": float(period_s)}


def tornado(levels=6, flare=2.2, period_s=20.0, twist=0.15):
    """Horizontal rings stacked upwards, each wider than the one below (flare:
    top radius / bottom radius), all turning about the vertical, the lower
    ones faster, so the funnel twists. period_s: the top ring's turn. twist:
    how much faster the bottom ring turns (0.15 = 15%). Seen from the front
    the rings are flat ellipses streaming sideways. Parts: "level 1" (lowest)
    .."level N"."""
    return {"kind": "tornado", "levels": int(levels), "flare": float(flare), "period_s": float(period_s),
            "twist": float(twist)}


def wave(waves=1.0, amplitude=0.1, period_s=16.0, aspect=1.6, direction="right"):
    """A curtain of drones facing the spectators with waves rolling through
    it: every column rises and falls, the crest travelling across ("right" or
    "left"). waves: crests across the curtain. amplitude: as a share of its
    height. Parts: "row 1" (bottom).."row N"."""
    return {"kind": "wave", "waves": float(waves), "amplitude": float(amplitude), "period_s": float(period_s),
            "aspect": float(aspect), "direction": direction}


def galaxy(arms=2, period_s=60.0, core=0.15, tilt_deg=55.0, direction=1):
    """Spiral arms round a bright core, turning in its own plane, one turn every
    period_s. tilt_deg leans its top away from the spectators: 55 shows it
    as a galaxy is usually pictured, at a slant, and lets it turn about three
    times faster than facing them (0), where its drones must climb and sink.
    core: share of the drones in the core. Parts: "core", "arm 1".."arm N"."""
    return {"kind": "galaxy", "arms": int(arms), "period_s": float(period_s), "core": float(core),
            "tilt_deg": float(tilt_deg), "direction": 1 if direction >= 0 else -1}


def flow(paths, laps_s=90.0, rounding=2):
    """Drones streaming round closed outlines (formation_points shapes: fp.heart(),
    fp.circle(), your own loops in (u, v)), the outline itself standing still:
    each lap takes laps_s seconds (negative: the other way). Sharp corners are
    rounded off (`rounding` passes), because drones taking a sharp corner
    bunch up. Parts: "loop 1".."loop N"."""
    loops = []
    for p in paths:
        q = [tuple(map(float, xy)) for xy in p]
        if len(q) < 3 or math.dist(q[0], q[-1]) > 1e-6 * max(1.0, max(abs(c) for xy in q for c in xy)):
            continue                                      # only closed loops can flow
        loops.append([list(xy) for xy in q])
    if not loops:
        raise ValueError("flow needs closed loops (the first point repeated at the end)")
    return {"kind": "flow", "loops": loops, "laps_s": float(laps_s), "rounding": int(rounding)}


def pulse(points, amount=0.06, period_s=8.0, beat=False):
    """A still figure (2D (u, v) points from fp, or 3D points) swelling by
    `amount` and settling back, once every period_s seconds: a slow breath,
    or with beat=True a heartbeat's double beat. Drones climb and sink at only
    2 m/s, so a figure 100 m tall breathes once in about 8 s at most; a fast
    heartbeat is for small figures, or is better given by light (lk.flash,
    lk.breathe) on a figure that breathes slowly."""
    pts = [[float(c) for c in p] for p in points]
    return {"kind": "pulse", "points": pts, "amount": float(amount), "period_s": float(period_s),
            "beat": bool(beat)}


# ------------------------------------------------------------------------ tracks


def _split(n, weights):
    """n drones shared out by weights (each at least 1)."""
    w = np.asarray(weights, dtype=float)
    raw = n * w / w.sum()
    k = np.maximum(1, np.floor(raw).astype(int))
    while k.sum() > n:
        k[np.argmax(k)] -= 1
    order = np.argsort(-(raw - np.floor(raw)))
    i = 0
    while k.sum() < n:
        k[order[i % len(k)]] += 1
        i += 1
    return [int(x) for x in k]


def _fib_sphere(n):
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    r = np.sqrt(np.maximum(0.0, 1 - z * z))
    th = math.pi * (3 - math.sqrt(5)) * i
    return np.stack([r * np.cos(th), r * np.sin(th), z], axis=1)


def _rot(axis, angle):
    a = np.asarray(axis, dtype=float)
    a = a / np.linalg.norm(a)
    x, y, z = a
    c, s = math.cos(angle), math.sin(angle)
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def _resample_loop(loop, rounding):
    """A closed loop resampled evenly, with corners rounded (Chaikin)."""
    P = np.asarray(loop, dtype=float)[:-1]
    for _ in range(max(0, rounding)):
        Q = np.roll(P, -1, axis=0)
        P = np.vstack([0.75 * P + 0.25 * Q, 0.25 * P + 0.75 * Q]).reshape(2, -1, 2).transpose(1, 0, 2).reshape(-1, 2)
    P = np.vstack([P, P[:1]])
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    return P, s


def _at_arclength(P, s, x):
    x = np.mod(x, s[-1])
    i = np.clip(np.searchsorted(s, x, side="right") - 1, 0, len(s) - 2)
    w = ((x - s[i]) / np.maximum(s[i + 1] - s[i], 1e-12))[..., None]
    return P[i] * (1 - w) + P[i + 1] * w


def track(design, n, seconds, fps=25.0):
    """The motion of a design for n drones over `seconds`: positions (frames x
    n x 3, design units: x to the spectators' right, -y towards them, z up)
    and parts {name: [indices]}."""
    k = design["kind"]
    T = max(float(seconds), 1.0 / fps)
    times = np.arange(int(math.ceil(T * fps)) + 1) / fps
    D = len(times)
    parts = {}

    if k == "helix":
        s_ = max(1, design["strands"])
        counts = _split(n, [1] * s_)
        A, turns = design["aspect"], max(0.25, design["turns"])
        m = max(counts)
        # the radius at which a strand of `turns` turns, drones 1.15 apart along it, is 2 R A tall
        L = 1.15 * max(m - 1, 1)
        R = L / (turns * math.sqrt((TAU) ** 2 + (2 * A / turns) ** 2))
        H = 2 * R * A
        gap = H / turns / s_                   # between neighbouring windings: keep them apart
        if gap < 1.3:
            H = 1.3 * turns * s_
            R = math.sqrt(max((L / turns) ** 2 - (H / turns) ** 2, 1e-6)) / TAU
        w = design["direction"] * TAU / design["period_s"]
        P = np.zeros((D, n, 3))
        i0 = 0
        for j, c in enumerate(counts):
            z = np.linspace(0, H, c) if c > 1 else np.array([H / 2])
            th = TAU * turns * z / H + TAU * j / s_
            ang = th[None, :] + w * times[:, None]
            P[:, i0:i0 + c, 0] = R * np.cos(ang)
            P[:, i0:i0 + c, 1] = R * np.sin(ang)
            P[:, i0:i0 + c, 2] = z[None, :]
            parts[f"strand {j + 1}"] = list(range(i0, i0 + c))
            i0 += c
        return P, parts

    if k == "globe":
        S = _fib_sphere(n)
        w = design["direction"] * TAU / design["period_s"]
        lon = np.mod(np.arctan2(S[:, 1], S[:, 0]), TAU)
        seg = np.minimum((lon / TAU * design["segments"]).astype(int), design["segments"] - 1)
        for j in range(design["segments"]):
            parts[f"segment {j + 1}"] = [int(i) for i in np.where(seg == j)[0]]
        ang = w * times
        c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
        P = np.stack([c * S[:, 0] - s * S[:, 1], s * S[:, 0] + c * S[:, 1],
                      np.broadcast_to(S[:, 2], (D, n))], axis=2)
        return P, parts

    if k == "gyro":
        r_ = max(1, design["rings"])
        # ring j on a sphere of radius R_j, 1.5 apart; drones 1.2 apart along each
        Rs = np.array([1.5 * (r_ - j) + 1.0 for j in range(r_)])
        counts = _split(n, Rs)
        Rs = np.array([max(Rs[j], 1.2 * counts[j] / TAU) for j in range(r_)])
        for j in range(1, r_):                             # keep them nested after widening
            Rs[j] = min(Rs[j], Rs[j - 1] - 1.5)
        if Rs[-1] < 0.6:
            Rs = Rs + (0.6 - Rs[-1])
        P = np.zeros((D, n, 3))
        i0 = 0
        for j, c in enumerate(counts):
            a = np.linspace(0, TAU, c, endpoint=False)
            ring = np.stack([np.cos(a), np.zeros(c), np.sin(a)], axis=1) * Rs[j]   # facing the spectators
            tilt = _rot([0, 0, 1], j * math.pi / r_)       # each ring turned about the vertical
            ring = ring @ tilt.T
            axis = tilt @ np.array([0.0, 0.0, 1.0]) if j % 2 == 0 else tilt @ np.array([1.0, 0.0, 0.0])
            period = design["period_s"] * (1.0 - 0.18 * j) * (1 if j % 2 == 0 else -1)
            for f_, t in enumerate(times):
                P[f_, i0:i0 + c] = ring @ _rot(axis, TAU * t / period).T
            parts[f"ring {j + 1}"] = list(range(i0, i0 + c))
            i0 += c
        return P, parts

    if k == "tornado":
        L = max(2, design["levels"])
        gap = 1.3                                          # rings this far apart vertically: never closer
        r0 = 1.0
        radii = r0 * (1 + (design["flare"] - 1) * np.arange(L) / (L - 1))
        counts = _split(n, radii)
        radii = np.maximum(radii, 1.2 * np.array(counts) / TAU)
        P = np.zeros((D, n, 3))
        i0 = 0
        for j, c in enumerate(counts):
            a = np.linspace(0, TAU, c, endpoint=False) + j * 0.7
            period = design["period_s"] / (1 + design["twist"] * (L - 1 - j) / (L - 1))
            ang = a[None, :] + TAU * times[:, None] / period
            P[:, i0:i0 + c, 0] = radii[j] * np.cos(ang)
            P[:, i0:i0 + c, 1] = radii[j] * np.sin(ang)
            P[:, i0:i0 + c, 2] = j * gap
            parts[f"level {j + 1}"] = list(range(i0, i0 + c))
            i0 += c
        return P, parts

    if k == "wave":
        A = design["aspect"]
        rows = max(2, int(round(math.sqrt(n / A))))
        cols = int(math.ceil(n / rows))
        while rows * cols - n >= cols and rows > 2:        # no empty row at the top
            rows -= 1
            cols = int(math.ceil(n / rows))
        xs, zs = [], []
        for i in range(n):
            r, c = divmod(i, cols)
            xs.append(c - (cols - 1) / 2)
            zs.append(float(r))
            parts.setdefault(f"row {r + 1}", []).append(i)
        xs, zs = np.array(xs), np.array(zs)
        width = max(cols - 1, 1)
        amp = design["amplitude"] * max(rows - 1, 1)
        sgn = -1.0 if design["direction"] == "left" else 1.0
        phase = TAU * (design["waves"] * xs[None, :] / width * sgn - times[:, None] / design["period_s"])
        P = np.zeros((D, n, 3))
        P[..., 0] = xs[None, :]
        P[..., 2] = zs[None, :] + amp * np.sin(phase)
        return P, parts

    if k == "galaxy":
        arms = max(1, design["arms"])
        n_core = max(1, int(round(n * design["core"])))
        counts = [n_core] + _split(n - n_core, [1] * arms)
        pts = []
        core_r = 1.0 + 0.55 * math.sqrt(n_core)
        a = np.arange(n_core) * math.pi * (3 - math.sqrt(5))
        r = core_r * np.sqrt((np.arange(n_core) + 0.5) / n_core)
        pts.append(np.stack([r * np.cos(a), r * np.sin(a)], axis=1))
        parts["core"] = list(range(n_core))
        i0 = n_core
        for j, c in enumerate(counts[1:]):
            # a logarithmic spiral from the core outwards, drones ~1.25 apart along it
            b = 0.2                                        # each turn 3.5 x wider: the arms wind round
            th0 = TAU * j / arms
            out, th, rr = [], 0.0, core_r + 1.4
            for _ in range(c):
                out.append((rr * math.cos(th + th0), rr * math.sin(th + th0)))
                dth = 1.25 / (rr * math.sqrt(1 + b * b))
                th += dth
                rr = (core_r + 1.4) * math.exp(b * th)
            pts.append(np.array(out))
            parts[f"arm {j + 1}"] = list(range(i0, i0 + c))
            i0 += c
        Q = np.vstack(pts)                                 # in its own plane (x right, z up)
        w = design["direction"] * TAU / design["period_s"]
        ang = w * times
        c, s = np.cos(ang)[:, None], np.sin(ang)[:, None]
        X, Z = c * Q[:, 0] - s * Q[:, 1], s * Q[:, 0] + c * Q[:, 1]
        tl = math.radians(design["tilt_deg"])
        P = np.stack([X, Z * math.sin(tl), Z * math.cos(tl)], axis=2)   # top leans away (+y)
        return P, parts

    if k == "flow":
        loops = [_resample_loop(lp, design["rounding"]) for lp in design["loops"]]
        lengths = [s[-1] for _P, s in loops]
        counts = _split(n, lengths)
        P = np.zeros((D, n, 3))
        i0 = 0
        for j, ((Q, s), c) in enumerate(zip(loops, counts)):
            x0 = np.arange(c) * s[-1] / c
            x = x0[None, :] + s[-1] * times[:, None] / design["laps_s"]
            uv = _at_arclength(Q, s, x)
            P[:, i0:i0 + c, 0] = uv[..., 0]
            P[:, i0:i0 + c, 2] = uv[..., 1]
            parts[f"loop {j + 1}"] = list(range(i0, i0 + c))
            i0 += c
        return P, parts

    if k == "pulse":
        pts = np.asarray(design["points"], dtype=float)
        if len(pts) != n:
            raise ValueError(f"pulse: {len(pts)} points for {n} drones")
        if pts.shape[1] == 2:
            pts = np.stack([pts[:, 0], np.zeros(len(pts)), pts[:, 1]], axis=1)
        c = (pts.min(axis=0) + pts.max(axis=0)) / 2
        x = np.mod(times / design["period_s"], 1.0)
        if design["beat"]:
            s = np.exp(-((x - 0.12) / 0.07) ** 2) + 0.6 * np.exp(-((x - 0.36) / 0.07) ** 2)
        else:
            s = 0.5 - 0.5 * np.cos(TAU * x)
        g = 1 + design["amount"] * s
        P = c + (pts[None] - c) * g[:, None, None]
        return P, parts

    raise ValueError(f"unknown kinetic design {k!r}")
