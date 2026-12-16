"""The show as one set of parameters the user can see and change, and a build
that turns it into a Skybrush show. Runs inside Blender.

    import sys
    sys.path.append(r"<this skill's folder>/scripts")
    import show_config as sc

    cfg = sc.default_config()                 # every parameter, with safe defaults
    cfg["safety"]["distance"] = 2.5           # ...change what the user asks for
    result = sc.describe(cfg)                 # a table to show the user, with derived numbers
    cfg["formations"].append(sc.formation("Heart", points, hold_s=10))
    cfg["lights"].append(sc.light("Heart red", "Heart", [(0, (1, 0, 0))]))
    result = sc.build_show(cfg)               # builds, checks, stores cfg in the scene

    cfg = sc.load()                           # later, in another call: the stored parameters
    cfg["takeoff"]["altitude"] = 8
    result = sc.build_show(cfg, replace=True) # rebuild with the change

The config is plain JSON-friendly data, stored in the scene (so it is saved with
the .blend), and can be written to / read from a .json file for the user to
edit. Coordinates are metres in Skybrush's show frame: origin = show origin,
+X = show orientation ("front"), +Y = left of +X, +Z = up.

  parameters  default_config() derived() describe() problems() compare()
  building    build_show() check() relocate() apply() climb_spacing()
  formations  formation() place() scale() lower() fit_spacing() max_spin() hold_for_turn()
              animated_formation() relief_formation() kinetic_formation() (kinetic.py)
  spectators  spectators() spectators_at() fit_to_spectators() lean()
              look_from_spectators() heading_from_view()
  lights      light() twinkle() COLORS srgb()   (looks.py: designed, moving color)
  takeoff     takeoff_positions() read_positions()
  geography   geo_grid() geo_area() geo_midpoint() geo_distance() geo_to_local() local_to_geo()
  storage     load() load_draft() save_draft() save() write_file() read_file()
"""

import copy
import json
import math

import bpy

import check_show
import formation_points as fp
import looks as lk
import show_tools as st

KEY = st.CONFIG_KEY


# ------------------------------------------------------------------- parameters


def default_config(drones=None):
    """Every parameter the build uses, with defaults. `drones` defaults to the
    server's maximum (64 on the community server)."""
    pre = st.preflight()
    if drones is None:
        drones = pre.get("max_drones") or 64
    return {
        "drones": int(drones),
        "fps": 25,
        "audience": "+X",              # side the spectators stand on: +X, -X, +Y, -Y; "above" = seen from the sky
        "spectators": {                # where exactly they stand (see sc.place, sc.spectators_at)
            "distance": None,          # m from the show origin to the front row, towards the audience side;
                                       #   None = unknown (figures are not sized or tilted for them)
            "eye_height": 1.7,         # m; figures lean so they face this point
            "keep_out": 30.0,          # m; no drone (takeoff spots included) closer to the front row line
            "width_ratio": [0.5, 0.75],  # good figure width as a share of its distance from the front row
            "tilt": True,              # lean flat figures towards the spectators' eyes
        },
        "safety": {
            "distance": 3.0,           # m, drone centre to centre (cover the drone's size too)
            "max_velocity_xy": 10.0,   # m/s
            "max_velocity_up": 2.0,    # m/s
            "max_velocity_down": 2.0,  # m/s
            "max_acceleration": 4.0,   # m/s²
            "max_altitude": 150.0,     # m above the takeoff area
            "min_nav_altitude": 2.5,   # m; no sideways flight below this
        },
        "takeoff": {
            "layout": "grid",          # "grid", "custom" (local x, y) or "geo" (latitude, longitude)
            "rows": None,              # grid: None = as square as possible
            "columns": None,
            "spacing": None,           # grid: m between spots in a row; None = wide enough to climb together
            "row_spacing": None,       # grid: m between rows; None = same as spacing
            "stagger": False,          # grid: shift every second row by half a spacing
            "center": [0.0, 0.0],      # grid: middle of the grid, show frame (m)
            "rotation_deg": 0.0,       # grid: turns the grid counter-clockwise (seen from above) in the show frame;
                                       #   rows run along +X at 0, along +Y at 90 (left-right for an audience on +X/-X)
            "positions": [],           # custom: [[x, y], ...] in m; geo: [[lat, lon], ...]
            "altitude": 6.0,           # m, height of the first hover after takeoff
            "velocity": None,          # m/s average climb; None = from the vertical limit
        },
        "landing": {
            "rth_altitude": 10.0,      # m, hover height above the landing spots before descending
            "rth_velocity": None,      # m/s average; None = from the vertical limit
            "land_velocity": None,     # m/s average; None = min(1.0, from the vertical limit)
        },
        "location": {
            "latitude": None,          # show origin, decimal degrees (north +)
            "longitude": None,         # decimal degrees (east +)
            "heading_deg": 0.0,        # direction of +X in degrees clockwise from North
            "show_type": "OUTDOOR",    # or "INDOOR"
        },
        "formations": [],              # sc.formation(...) entries, in show order
        "lights": [],                  # sc.light(...) entries: Skybrush color ramps
        "looks": [],                   # lk.look(...) entries: designed, moving color (looks.py)
        "base_color": [0.0, 0.0, 0.0], # color of every drone before lights; None = leave white
    }


def derived(cfg):
    """Numbers that follow from the parameters (see SKILL.md for why)."""
    s = cfg["safety"]
    spacing = math.ceil(s["distance"] * 1.45 * 100 - 1e-9) / 100   # rounded up, never below 1.45 x
    # SMOOTH profile peaks at 1.5 x the average; 0.9 leaves a 10% margin
    v_up = round(0.9 * s["max_velocity_up"] / 1.5, 3)
    v_down = round(0.9 * min(s["max_velocity_down"], s["max_velocity_up"]) / 1.5, 3)
    t = cfg["takeoff"]
    land = cfg["landing"]
    return {
        "formation_spacing": spacing,                     # min marker spacing in formations
        "takeoff_velocity": t["velocity"] or v_up,
        "rth_velocity": land["rth_velocity"] or v_down,
        "land_velocity": land["land_velocity"] or min(1.0, v_down),
    }


def formation(name, points, hold_s=10.0, spin_deg_s=0.0, spin_axis="vertical", spin_ramp_s=3.0,
              parts=None):
    """One formation for cfg["formations"]: `points` are 3D points in the show
    frame (from sc.place), exactly one per drone (cfg["drones"]), as the figure
    looks when the drones arrive.

    spin_deg_s: turn the whole figure while it is held, in degrees per second
        (positive = counter-clockwise seen from above / from the audience). A
        rigid turn keeps every distance, so safety spacing still holds.
    spin_axis: "vertical" (a globe turning, a figure turning edge-on and back) or
        "facing" (turning in its own plane, like a wheel facing the audience).
    spin_ramp_s: seconds to speed up and slow down, so the drones are not jerked.
    parts: named groups of point indices, e.g. {"border": [...], "fill": [...]},
        so lights can say markers="border". Re-placing the figure with new parts
        keeps its lights right; lights holding raw index lists would not be."""
    out = {"name": str(name), "points": [[round(float(c), 4) for c in p] for p in points],
           "hold_s": float(hold_s)}
    if parts:
        if not isinstance(parts, dict):
            parts = {str(i): list(p) for i, p in enumerate(parts)}
        out["parts"] = {str(k): [int(i) for i in v] for k, v in parts.items()}
    if spin_deg_s:
        out.update(spin_deg_s=float(spin_deg_s), spin_axis=spin_axis, spin_ramp_s=float(spin_ramp_s))
    return out


def _cloud(f):
    """Every point a formation's drones take while it is held: its points, or
    for an animated one each point on every frame of its track."""
    if f.get("track"):
        return [p for frame in f["track"] for p in frame]
    return f["points"]


def _set_cloud(f, pts):
    """Write back points in the order _cloud gave them. Moving, scaling or
    leaning an animated figure moves its whole track the same way."""
    if f.get("track"):
        n = len(f["track"][0])
        f["track"] = [[[round(float(v), 4) for v in p] for p in pts[i:i + n]] for i in range(0, len(pts), n)]
        f["points"] = [list(p) for p in f["track"][0]]
    else:
        f["points"] = [[round(float(v), 4) for v in p] for p in pts]


def _min_spacing(f):
    """Closest two drones of a formation come while it is held."""
    if f.get("track"):
        return fp.track_min_distance(f["track"])["distance"]
    return fp.min_distance(f["points"])["distance"]


def max_spin(cfg, f):
    """Fastest spin (degrees per second) a formation can have under the safety
    limits, with a 10% margin. The drone farthest from the spin axis moves
    fastest: v = w x R, so big figures can only turn slowly."""
    s = cfg["safety"]
    pts = f["points"]
    c, a = _spin_axis(f, cfg["audience"])
    # each point circles the axis at radius R; over a turn its direction of travel
    # covers every direction square to the axis: fully sideways at some moment,
    # and as steep as the axis allows (none for a vertical axis)
    R = 0.0
    for p in pts:
        r = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
        v = (a[1] * r[2] - a[2] * r[1], a[2] * r[0] - a[0] * r[2], a[0] * r[1] - a[1] * r[0])
        R = max(R, math.dist(v, (0, 0, 0)))
    vxy, vz = R, R * math.sqrt(max(0.0, 1 - a[2] * a[2]))
    if R <= 0:
        return 360.0
    ramp = max(f.get("spin_ramp_s", 3.0), 0.5)
    a_lim = s["max_acceleration"]
    w = 0.9 * min(s["max_velocity_xy"] / vxy if vxy > 1e-9 else math.inf,
                  min(s["max_velocity_up"], s["max_velocity_down"]) / vz if vz > 1e-9 else math.inf)
    while w > 1e-4 and math.hypot(w * w * R, w * R / ramp) > 0.9 * a_lim:   # centripetal + speeding up
        w *= 0.97
    return round(math.degrees(w), 1)


def place(cfg, points, bottom=20.0, over="origin", offset=0.0, size="auto", tilt=None):
    """Put a figure in the sky for this show: 2D points (from the fp placement
    functions) are stood up facing cfg["audience"]; 3D points (fit_cloud) keep
    their shape. Lowest drone at `bottom` metres.

    over: "origin" centres the figure over the show origin (0, 0);
          "takeoff" centres it over the middle of the takeoff spots, which is
          what you want when the origin is a corner pad or the spots are far
          off to one side. Or a point (x, y).
    offset: metres towards (+) or away from (-) the audience.

    When the spectators' distance is known (cfg["spectators"]["distance"]):
    size: "auto" enlarges the figure until the larger of its width and height
          is the middle of spectators.width_ratio times its distance from the
          front row (62% by default: 75 m seen from 120 m), never above the
          ceiling. It only enlarges: points made at the formation spacing
          cannot shrink. A number makes it exactly that many metres wide
          (smaller is checked by problems()). None keeps the size.
    tilt: flat figures lean towards the spectators' eyes, so they are seen
          square-on instead of squashed from below (default: spectators.tilt)."""
    pts = _place(cfg, points, bottom, over, offset)
    spec = spectators(cfg)
    if spec is None or not pts:
        return pts
    flat = len(points[0]) == 2
    width, height, c, dist = _figure_size(cfg, pts)
    k = 1.0
    if size == "auto":
        if max(width, height) > 0:
            lo, hi = _spec(cfg)["width_ratio"]
            k = max(1.0, (lo + hi) / 2 * dist / max(width, height))
            room = cfg["safety"]["max_altitude"] - 2.0 - bottom
            if height > 0 and room > 0:
                k = max(1.0, min(k, room / height))
    elif size and width > 0:
        k = float(size) / width
    if k != 1.0:
        pts = [(c[0] + (x - c[0]) * k, c[1] + (y - c[1]) * k, bottom + (z - bottom) * k) for x, y, z in pts]
    if flat and (_spec(cfg)["tilt"] if tilt is None else tilt):
        pts = _tilt_to(cfg, pts, None)
    return [tuple(round(v, 4) for v in p) for p in pts]


# ------------------------------------------------------------- animated figures

_FACING = {"-Y": (0.0, -1.0), "+Y": (0.0, 1.0), "-X": (-1.0, 0.0), "+X": (1.0, 0.0)}


def _warp(T_clip, speed, ramp_s, fps):
    """Clip time for every show frame of a clip played at `speed` (1 = as
    made), easing in and out over ramp_s seconds so the drones start and end
    at rest, as Skybrush's transitions expect. Speed follows a trapezoid, so
    the hold is T_clip / speed + ramp_s (shorter clips get a shorter ramp)."""
    s = float(speed)
    r = min(float(ramp_s), T_clip / s)
    T = T_clip / s + r
    out = []
    frames = int(math.ceil(T * fps - 1e-9)) + 1
    for k in range(frames):
        t = min(k / fps, T)
        if r <= 0:
            u = s * t
        elif t < r:
            u = s * t * t / (2 * r)
        elif t > T - r:
            v = T - t
            u = T_clip - s * v * v / (2 * r)
        else:
            u = s * (t - r / 2)
        out.append(min(max(u, 0.0), T_clip))
    return out, round((frames - 1) / fps, 4)       # the hold covers every frame of the track


def _resample(clip, clip_fps, times):
    """Positions (numpy, frames x drones x 3) at the given clip times, on a
    smooth (Catmull-Rom) curve through the samples: straight lines between
    them would kink at every sample, which shows as acceleration spikes once
    the clip plays slowly."""
    import numpy as np

    clip = np.asarray(clip, dtype=float)
    last = len(clip) - 1
    x = np.clip(np.asarray(times, dtype=float) * clip_fps, 0, last)
    i = np.clip(np.floor(x).astype(int), 0, max(last - 1, 0))
    w = (x - i)[:, None, None]
    # one sample carried on past each end, so the end pieces curve no harder than the rest
    ext = np.concatenate([2 * clip[:1] - clip[1:2], clip, 2 * clip[-1:] - clip[-2:-1]]) if last else clip[[0, 0, 0]]
    p0, p1, p2, p3 = ext[i], ext[i + 1], ext[np.minimum(i + 2, last + 2)], ext[np.minimum(i + 3, last + 2)]
    return 0.5 * (2 * p1 + (p2 - p0) * w + (2 * p0 - 5 * p1 + 4 * p2 - p3) * w ** 2
                  + (3 * p1 - p0 - 3 * p2 + p3) * w ** 3)


def _smooth(clip, sigma):
    """Gaussian smoothing of a clip (frames x points x 3) along time, sigma in
    samples, ends held."""
    import numpy as np

    if sigma <= 0:
        return clip
    r = int(math.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    padded = np.concatenate([np.repeat(clip[:1], r, axis=0), clip, np.repeat(clip[-1:], r, axis=0)])
    return sum(w * padded[i:i + len(clip)] for i, w in enumerate(k))


def _peaks(track, fps):
    """Fastest sideways, up and down speed and the hardest acceleration of a
    track (frames x drones x 3), measured as the safety check does: from rest
    before the first frame to rest after the last."""
    import numpy as np

    P = np.asarray(track, dtype=float)
    P = np.concatenate([P[:1], P, P[-1:]])
    v = np.diff(P, axis=0) * fps
    a = np.linalg.norm(np.diff(v, axis=0), axis=2) * fps
    return {"velocity_xy": float(np.linalg.norm(v[..., :2], axis=2).max()),
            "velocity_up": max(float(v[..., 2].max()), 0.0) + 0.0,
            "velocity_down": max(float(-v[..., 2].min()), 0.0) + 0.0,
            "acceleration": float(a.max())}


def _too_fast(cfg, peaks, margin=0.9):
    """{limit name: share of the limit} for every peak over margin x the limit."""
    s = cfg["safety"]
    lim = {"velocity_xy": s["max_velocity_xy"], "velocity_up": s["max_velocity_up"],
           "velocity_down": s["max_velocity_down"], "acceleration": s["max_acceleration"]}
    return {k: round(peaks[k] / lim[k], 2) for k in lim if peaks[k] > margin * lim[k] + 1e-9}


def _color_track(C):
    """Colors per frame and drone (array frames x drones x 3, nan = none) as
    stored in a formation: [r, g, b, a] in linear RGB, alpha 0 where the
    source gives no color (the base color shows through)."""
    import numpy as np

    C = np.asarray(C, dtype=float)
    have = ~np.isnan(C).any(axis=2)
    out = np.zeros(C.shape[:2] + (4,))
    out[..., :3] = np.where(have[..., None], np.clip(np.nan_to_num(C), 0.0, 1.0), 0.0)
    out[..., 3] = have
    return np.round(out, 4).tolist()


def _fit_track(cfg, P, clip_fps, facing="-Y", depth=1.0, relief=False, bottom=20.0, over="origin", offset=0.0,
               size="auto", speed="auto", ramp_s=2.0, hold_s=None, tilt=None, smooth_s=None, max_grow=None):
    """Turn a clip (frames x drones x 3, any units, its front towards `facing`)
    into a track for the show: faced to the spectators, scaled so the closest
    two drones ever come is the formation spacing, sized and placed like
    place(), leaned to face the spectators' eyes, and retimed to play within
    the safety limits, easing in and out over ramp_s. relief: the clip is the
    front of a 3D model (it leans by its front, and depth flattens it).
    max_grow: size="auto" spreads the drones at most this many times the
    formation spacing apart.
    Shared by animated_formation and kinetic_formation."""
    import numpy as np

    surface = True if relief else None
    T_clip = (len(P) - 1) / clip_fps

    # face the spectators: turn about the vertical so `facing` points at them
    u = _TOWARD.get(cfg["audience"])
    if u is not None:
        fx, fy = _FACING[facing]
        ang = math.atan2(u[1], u[0]) - math.atan2(fy, fx)
        c, s_ = math.cos(ang), math.sin(ang)
        R = np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]])
        P = P @ R.T
        if surface is not None and depth != 1.0:
            toward = np.array([u[0], u[1], 0.0])
            along = (P - P.reshape(-1, 3).mean(axis=0)) @ toward
            P = P + (float(depth) - 1.0) * along[..., None] * toward

    spacing = derived(cfg)["formation_spacing"]
    closest = fp.track_min_distance(P)
    if not closest["distance"] or closest["distance"] < 1e-6:
        raise ValueError("two of the picked points meet during the clip; use a clip without points that "
                         "touch, or fewer drones")
    k = spacing / closest["distance"] * (1 + 1e-6)
    P = P * k
    warnings = []

    def extent(Q):
        flat = Q.reshape(-1, 3)
        lo, hi = flat.min(axis=0), flat.max(axis=0)
        return lo, hi

    lo, hi = extent(P)
    height = hi[2] - lo[2]
    spec = spectators(cfg)
    if size == "auto" and spec is not None:
        a = _across(cfg)
        flat = P.reshape(-1, 3)
        across = flat[:, 0] * a[0] + flat[:, 1] * a[1]
        width = across.max() - across.min()
        cx, cy = _target(cfg, over, offset)
        dist = _front_distance(cfg, cx, cy)
        lo_r, hi_r = _spec(cfg)["width_ratio"]
        grow = max(1.0, (lo_r + hi_r) / 2 * dist / max(width, height, 1e-6))
        room = cfg["safety"]["max_altitude"] - 2.0 - bottom
        if height > 0 and room > 0:
            grow = max(1.0, min(grow, room / height))
        if max_grow:
            grow = min(grow, float(max_grow))
        P = P * grow
    elif size not in ("auto", None):
        a = _across(cfg) if u is not None else (1.0, 0.0)
        flat = P.reshape(-1, 3)
        across = flat[:, 0] * a[0] + flat[:, 1] * a[1]
        P = P * (float(size) / max(across.max() - across.min(), 1e-6))
    lo, hi = extent(P)
    cx, cy = _target(cfg, over, offset)
    P = P + np.array([cx - (lo[0] + hi[0]) / 2, cy - (lo[1] + hi[1]) / 2, bottom - lo[2]])
    lean_deg = None
    if spec is not None and (_spec(cfg)["tilt"] if tilt is None else tilt):
        cloud = [tuple(map(float, p)) for p in P.reshape(-1, 3)]
        ln = lean(cfg, cloud)
        if ln is not None:                             # a flat clip leans to face the spectators' eyes
            P = np.array(_tilt_to(cfg, cloud, ln["now"])).reshape(P.shape)
        elif surface is not None:                      # so does a 2.5D one, by its front
            P = np.array(_tilt_to(cfg, cloud, None)).reshape(P.shape)
            lean_deg = _ideal_lean(cfg, [tuple(p) for p in P.reshape(-1, 3)])

    fps = cfg["fps"]

    def track_at(sp, last):
        times, hold = _warp(last / clip_fps, sp, ramp_s, fps)
        return _resample(P[:last + 1], clip_fps, times), hold

    def fastest(last):
        sp = 1.0
        for _ in range(200):
            tr, hold = track_at(sp, last)
            if not _too_fast(cfg, _peaks(tr, fps)):
                break
            sp *= 0.95
        return sp, tr, hold

    last = len(P) - 1
    for _ in range(5):                     # a cut clip can allow another speed: settle both
        if speed == "auto":
            sp, tr, hold = fastest(last)
        else:
            sp = float(speed)
            tr, hold = track_at(sp, last)
        if hold_s is None or hold <= hold_s + 1e-6:
            break
        fit = int(math.floor(max(hold_s - ramp_s, 0.5) * sp * clip_fps))
        if fit >= last:
            break
        last = max(2, fit)
    max_speed = sp if speed == "auto" else None
    # the smooth curve between samples can bring two drones a little closer than
    # on the samples themselves: grow the figure (about its middle, keeping its
    # bottom) until the closest they come is the formation spacing again
    tr = np.asarray(tr)
    closest_now = fp.track_min_distance(tr)["distance"]
    if closest_now and closest_now < spacing:
        g = spacing / closest_now * (1 + 1e-4)
        flat = tr.reshape(-1, 3)
        mid = np.array([(flat[:, 0].max() + flat[:, 0].min()) / 2, (flat[:, 1].max() + flat[:, 1].min()) / 2,
                        flat[:, 2].min()])
        tr = mid + (tr - mid) * g
    T_used = last / clip_fps
    if last < len(P) - 1:
        warnings.append(f"uses {T_used:.1f} s of the {T_clip:.1f} s clip, all that fits in hold_s={hold_s:g} at "
                        f"{sp:.2f} x its speed")
    peaks = _peaks(tr, fps)
    if sp < 0.34:
        warnings.append(f"plays at {sp:.2f} x its speed ({T_used:.1f} s of animation take {hold:.0f} s): the figure "
                        f"is {k:.0f} x the source's size and moves as many times faster. Gentle motions read best; "
                        "a shorter or calmer clip, fewer drones (a smaller figure) or a larger speed limit play faster")
    lim = cfg["safety"]
    if sp < 1.0 and peaks["acceleration"] > 0.8 * lim["max_acceleration"] and max(
            peaks["velocity_xy"] / lim["max_velocity_xy"], peaks["velocity_up"] / lim["max_velocity_up"],
            peaks["velocity_down"] / lim["max_velocity_down"]) < 0.6:
        warnings.append("acceleration holds it back while the speeds are well under their limits: that is "
                        "kinks in the motion; more smoothing" +
                        (f" (smooth_s={smooth_s * 2:g})" if smooth_s else "") + " lets it play faster")
    over_limit = _too_fast(cfg, peaks, margin=1.0)
    if over_limit:
        warnings.append("too fast for the safety limits at this speed: " +
                        ", ".join(f"{k_} {v:.0%} of its limit" for k_, v in over_limit.items()) +
                        " (speed='auto' finds the fastest that fits)")

    return {"track": tr, "speed": sp, "max_speed": max_speed, "hold": hold, "scale": k, "last": last,
            "clip_s": T_clip, "used_s": T_used, "peaks": peaks, "warnings": warnings, "lean_deg": lean_deg,
            "toward": u}


def kinetic_formation(cfg, name, design, hold_s=20.0, bottom=20.0, over="origin", offset=0.0, size="auto",
                      speed="auto", ramp_s=3.0, tilt=None, max_grow=2.0):
    """A figure that never stops moving, made from a design in kinetic.py (kn):
    a turning helix or globe, tumbling rings, a tornado, a rolling wave, a
    galaxy, drones streaming round an outline, a pulsing figure. Returns
    (formation, info); append the formation to cfg["formations"].

    design: kn.helix(...), kn.globe(...), ... (made for cfg["drones"] here).
    hold_s: how long it is held, easing in and out over ramp_s.
    speed: "auto" plays it as designed, or slower if the safety limits need
        it (info["speed"] says which); a number forces a speed.
    bottom, over, offset, size, tilt: as place(); size="auto" makes it up to
        62% as big as it is far from the front row (never above the ceiling),
        but spreads the drones at most max_grow times the formation spacing
        apart, so its lines still read as lines. A flat design (wave, a
        galaxy facing them, flow, a 2D pulse) leans to face the spectators'
        eyes; 3D ones stand upright.
    The design's parts (strands, segments, rings...) become the formation's
    parts, for looks and lights with markers=.

    info: speed, hold_s, peaks (m/s, m/s²), width, height, depth (m),
    min_spacing, parts (name: drone count), warnings."""
    import numpy as np

    import kinetic as kn

    n = cfg["drones"]
    fps = cfg["fps"]
    # as much design time as the hold can show at full pace; slower play uses less of it
    P, parts = kn.track(design, n, seconds=max(hold_s, 1.0), fps=fps)
    fit = _fit_track(cfg, P, fps, facing="-Y", bottom=bottom, over=over, offset=offset, size=size,
                     speed=speed, ramp_s=ramp_s, hold_s=hold_s, tilt=tilt, max_grow=max_grow)
    tr = fit["track"]
    f = formation(name, tr[0], hold_s=fit["hold"], parts=parts or None)
    f["track"] = [[[round(float(v), 4) for v in p] for p in frame] for frame in tr]
    f["points"] = [list(p) for p in f["track"][0]]
    f["track_fps"] = fps
    f["source"] = {"kinetic": {k: v for k, v in design.items() if k not in ("points", "loops")},
                   "speed": round(fit["speed"], 3), "ramp_s": ramp_s}
    flat = np.asarray(f["track"]).reshape(-1, 3)
    u = _TOWARD.get(cfg["audience"])
    a = _across(cfg) if u is not None else (1.0, 0.0)
    across = flat[:, 0] * a[0] + flat[:, 1] * a[1]
    deep = flat[:, 0] * -a[1] + flat[:, 1] * a[0]
    warnings = [w for w in fit["warnings"] if not w.startswith(("uses ", "plays at ", "acceleration holds"))]
    if fit["speed"] < 0.5:
        warnings.append(f"plays at {fit['speed']:.2f} x its designed pace: it is big, and moving drones up and "
                        "down is slow (2 m/s); a design that turns about the vertical (helix, globe, tornado), "
                        "a smaller figure (size=) or a longer period plays at its pace")
    info = {"speed": round(fit["speed"], 3), "hold_s": f["hold_s"],
            "peaks": {k_: round(v, 2) for k_, v in fit["peaks"].items()},
            "width": round(float(np.ptp(across)), 1), "height": round(float(np.ptp(flat[:, 2])), 1),
            "depth": round(float(np.ptp(deep)), 1), "bottom": round(float(flat[:, 2].min()), 1),
            "top": round(float(flat[:, 2].max()), 1), "min_spacing": round(_min_spacing(f), 2),
            "parts": {k_: len(v) for k_, v in (parts or {}).items()}, "warnings": warnings}
    return f, info


def animated_formation(cfg, name, source, frames=None, bottom=20.0, over="origin", offset=0.0, size="auto",
                       speed="auto", ramp_s=2.0, facing="-Y", colors=True, step=1, smooth_s=0.1,
                       hold_s=None, relief=True, depth=1.0, tilt=None):
    """A formation that moves: every drone follows one point of a Blender
    animation (a rigged character, shape keys, a simulation, an Alembic cache,
    keyframed empties) while the figure is held. Returns (formation, info);
    append the formation to cfg["formations"] like any other.

    source: a mesh object, an armature (its meshes), a list of objects or a
        collection; see formation_points.animation_tracks.
    frames: (first, last) frame of the clip; default its keyed range.
    relief: True (default) makes it 2.5D: the drones sit on the surface the
        spectators see, each on its own spot of the skin, and nothing goes on
        the back or on parts hidden for most of the clip
        (formation_points.front_tracks). False puts them on the source's
        vertices all round; a source without a surface (keyframed empties)
        always uses its points.
    depth: with relief, how deep the figure is as a share of the source's
        real depth (0.5 flattens a deep model to half).
    tilt: with relief, lean it to face the spectators' eyes (default:
        spectators.tilt). A flat clip leans anyway, like any flat figure.
    One point per drone is picked so that the drones stay as far apart as
    possible over the whole clip. The figure is then scaled so the closest
    they ever come is the formation spacing, and turned so its front (the
    `facing` side of the source, -Y in Blender's front view) faces the
    spectators. A flat clip (all its motion in one plane) leans to face their
    eyes like any flat figure; a 3D one keeps upright.
    bottom, over, offset, size: as place(), measured over the whole clip
        (size="auto" enlarges it to 62% of its distance from the front row,
        never above the ceiling; None keeps the size the spacing gives).
    speed: playback speed, 1 = as animated. "auto" is the fastest the safety
        limits allow, 10% under them, at most 1. A big figure moves as many
        times faster as it is bigger than the source, so it often has to play
        slowly.
    ramp_s: seconds to ease in and out, so the drones start and stop at rest.
        The hold is the clip's length at that speed plus ramp_s.
    hold_s: the longest the figure may be held: only as much of the clip as
        fits in that time at the chosen speed is used (it still eases out at
        the end). For a cyclic animation, which can stop anywhere; a clip
        that must play whole needs a faster speed or a shorter source instead.
    smooth_s: smooths the motion over about this much of the clip's time
        before it is retimed. Kinks (a motion-capture jitter, a hard start in
        a modifier) are sudden jolts for a drone, and a slower playback barely
        softens them; 0 keeps the clip exact.
    colors: also take each drone's color from the source (color attribute,
        else the material's image or color). With relief they are read on
        every frame, so color animated in the source (keyframed material
        colors, a color attribute from Geometry Nodes, an.color_sweep and
        the other color presets) plays in the show. The build plays them
        through a light effect of their own, "<name> colors", so the figure
        needs no lights; lights added in cfg go on top. The colors of the
        first frame also come as parts named by their hex color, for lights
        that change part of the figure.

    info: picked (vertex indices), speed and max_speed, clip_s (seconds of the
    source used) and hold_s,
    peaks (m/s, m/s²), width (as the spectators see it), height and depth
    (towards them), in metres over the whole clip,
    min_spacing, colors ({hex: count}), and warnings."""
    import numpy as np

    surface = None
    if relief:
        try:
            tracks, src = fp.front_tracks(source, frames, step, facing=facing)
            surface = src["surface"]
        except ValueError as e:
            if "no surface" not in str(e):
                raise
    if surface is None:
        tracks, src = fp.animation_tracks(source, frames, step)
    n = cfg["drones"]
    picked = fp.pick_tracks(tracks, n)
    clip_fps = src["fps"] / src["step"]
    P = _smooth(tracks[:, picked].copy(), smooth_s * clip_fps)
    fit = _fit_track(cfg, P, clip_fps, facing=facing, depth=depth, relief=surface is not None, bottom=bottom,
                     over=over, offset=offset, size=size, speed=speed, ramp_s=ramp_s, hold_s=hold_s, tilt=tilt,
                     smooth_s=smooth_s)
    tr, sp, max_speed, hold, k = fit["track"], fit["speed"], fit["max_speed"], fit["hold"], fit["scale"]
    last, T_used, peaks, warnings = fit["last"], fit["used_s"], fit["peaks"], fit["warnings"]
    lean_deg, u = fit["lean_deg"], fit["toward"]
    fps = cfg["fps"]

    parts, color_track, color_count = None, None, {}
    if colors:
        try:
            if surface is not None:
                fl = list(range(src["frames"][0], src["frames"][1] + 1, src["step"]))
                if (src["frames"][1] - src["frames"][0]) % src["step"]:
                    fl.append(src["frames"][1])
                fl = fl[:last + 1]
                probe = sorted({int(j) for j in np.linspace(0, last, min(5, last + 1)).round()})
                C = fp.surface_colors(source, surface, picked, [fl[j] for j in probe])
                if np.nanmax(np.abs(np.nan_to_num(C) - np.nan_to_num(C[:1]))) > 0.01:
                    C = fp.surface_colors(source, surface, picked, fl)
                    times, _hold = _warp(last / clip_fps, sp, ramp_s, fps)
                    idx = np.clip(np.round(np.asarray(times) * clip_fps).astype(int), 0, last)
                    color_track = C[idx]
                else:
                    color_track = C[:1]
            else:
                by_hex = fp.track_colors(source, picked)
                color_track = np.full((1, n, 3), np.nan)
                for h, ix in by_hex.items():
                    color_track[0, ix] = srgb(h)
        except Exception as e:                          # colors are a bonus; the motion stands without them
            warnings.append(f"colors not taken from the source: {e}")
            color_track = None
        if color_track is not None:
            first = color_track[0]
            parts = fp.group_colors({i: tuple(c) for i, c in enumerate(first) if not np.isnan(c).any()}) or None
            color_count = {h: len(ix) for h, ix in (parts or {}).items()}
            missing = int(np.isnan(first).any(axis=1).sum())
            if missing:
                warnings.append(f"{missing} drones have no color in the source; light them separately")
            if len(color_track) > 1:
                color_count["changing over time"] = True

    f = formation(name, tr[0], hold_s=hold, parts=parts)
    if color_track is not None:
        f["color_track"] = _color_track(color_track)
    f["track"] = [[[round(float(v), 4) for v in p] for p in frame] for frame in tr]
    f["points"] = [list(p) for p in f["track"][0]]
    f["track_fps"] = fps
    used = [src["frames"][0], min(src["frames"][1], src["frames"][0] + last * src["step"])]
    f["source"] = {"objects": list(src["objects"]), "frames": used, "step": src["step"],
                   "speed": round(sp, 3), "ramp_s": ramp_s, "facing": facing, "smooth_s": smooth_s}
    if surface is not None:
        f["relief"] = {"objects": list(src["objects"]), "facing": facing, "depth": float(depth),
                       "lean_deg": round(lean_deg or 0.0, 2)}
    flat = np.asarray(f["track"]).reshape(-1, 3)
    lo, hi = flat.min(axis=0), flat.max(axis=0)
    a = _across(cfg) if u is not None else (1.0, 0.0)
    across = flat[:, 0] * a[0] + flat[:, 1] * a[1]
    deep = flat[:, 0] * -a[1] + flat[:, 1] * a[0]
    info = {"picked": picked, "speed": round(sp, 3), "max_speed": None if max_speed is None else round(max_speed, 3),
            "clip_s": round(T_used, 2), "hold_s": hold, "scale": round(float(k), 1),
            "peaks": {k_: round(v, 2) for k_, v in peaks.items()},
            "width": round(float(np.ptp(across)), 1), "height": round(float(hi[2] - lo[2]), 1),
            "depth": round(float(np.ptp(deep)), 1),
            "bottom": round(float(lo[2]), 1), "top": round(float(hi[2]), 1),
            "min_spacing": round(_min_spacing(f), 2), "colors": color_count, "warnings": warnings,
            "relief": surface is not None, "lean": None if lean_deg is None else round(lean_deg, 1)}
    if surface is not None:
        info["visible"] = round(src["visible"] / src["candidates"], 2)
    return f, info


def relief_formation(cfg, name, source, hold_s=10.0, facing="-Y", depth=1.0, bottom=20.0, over="origin",
                     offset=0.0, size="auto", tilt=None, colors=True, samples=20000):
    """A 2.5D figure: a 3D object cut in half, with drones only on the half
    that faces the spectators, where they can see it. Half the drones of a
    full 3D figure give the same size, and the front keeps its depth (a face's
    nose, a car's bonnet), which reads as shape when spectators move and when
    the figure tilts. Returns (formation, info); append the formation to
    cfg["formations"] like any other.

    source: a mesh object, an armature (its meshes), a list of objects or a
        collection, as it is on the current frame.
    facing: the side of the source that faces the spectators ("-Y", Blender's
        front view, by default; "+Y", "-X", "+X").
    depth: how deep the relief is, as a share of the object's real depth (1
        keeps it; 0.5 flattens it to half, which suits very deep objects).
    Surfaces hidden from the front (behind another part, or the far side of
    the object) get no drones: see formation_points.front_surface.
    bottom, over, offset, size: as place() (size="auto" makes it 62% of its
        distance from the front row, never above the ceiling).
    tilt: leans it so its front faces the spectators' eyes, as flat figures
        do (default: spectators.tilt).
    colors: also take each drone's color from the source. The build plays
        them through a light effect of its own, "<name> colors", so the figure
        needs no lights; lights added in cfg go on top. They also come as parts
        named by their hex color, for lights that change part of the figure.

    info: width, height and depth in metres, min_spacing, visible (share of
    the surface the front shows), lean (degrees), colors ({hex: count}) and
    warnings."""
    import numpy as np

    u = _TOWARD.get(cfg["audience"])
    if u is None:
        raise ValueError("a 2.5D figure needs spectators on one side (audience +X, -X, +Y or -Y); "
                         "seen from above, use a flat figure")
    n = cfg["drones"]
    cand, src = fp.front_surface(source, facing, samples=samples, colors=colors)
    if len(cand) < 4 * n:
        raise ValueError(f"only {len(cand)} visible surface points for {n} drones: raise samples=")
    P = np.asarray(cand, dtype=float)
    fx, fy = _FACING[facing]
    ang = math.atan2(u[1], u[0]) - math.atan2(fy, fx)        # turn the front towards the spectators
    c, s_ = math.cos(ang), math.sin(ang)
    P = P @ np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]]).T
    toward = np.array([u[0], u[1], 0.0])
    along = (P - P.mean(axis=0)) @ toward
    P = P + np.outer((float(depth) - 1.0) * along, toward)
    spacing = derived(cfg)["formation_spacing"]
    pts, fi = fp.fit_cloud([tuple(p) for p in P], n, spacing)
    pts = place(cfg, pts, bottom=bottom, over=over, offset=offset, size=size, tilt=False)
    lean_deg = 0.0
    if spectators(cfg) is not None and (_spec(cfg)["tilt"] if tilt is None else tilt):
        pts = _tilt_to(cfg, pts, None)
        lean_deg = _ideal_lean(cfg, pts)
    pts = [tuple(round(v, 4) for v in p) for p in pts]

    warnings, parts, color_count = [], None, {}
    if colors and src["colors"]:
        cols = {k: src["colors"][i] for k, i in enumerate(fi["picked"]) if src["colors"][i] is not None}
        parts = fp.group_colors(cols) or None
        if parts:
            color_count = {h: len(ix) for h, ix in parts.items()}
            missing = n - sum(color_count.values())
            if missing:
                warnings.append(f"{missing} drones have no color in the source; light them separately")
    f = formation(name, pts, hold_s=hold_s, parts=parts)
    if colors and src["colors"]:
        f["color_track"] = _color_track(
            [[src["colors"][i] if src["colors"][i] is not None else (np.nan,) * 3 for i in fi["picked"]]])
    f["relief"] = {"objects": [o.name for o in fp._geometry_objects(source)], "facing": facing,
                   "depth": float(depth), "lean_deg": round(lean_deg, 2)}
    Q = np.asarray(pts)
    a = _across(cfg)
    across = Q[:, 0] * a[0] + Q[:, 1] * a[1]
    deep = Q[:, 0] * u[0] + Q[:, 1] * u[1]
    info = {"width": round(float(np.ptp(across)), 1), "height": round(float(np.ptp(Q[:, 2])), 1),
            "depth": round(float(np.ptp(deep)), 1), "min_spacing": round(_min_spacing(f), 2),
            "visible": round(src["visible"] / src["candidates"], 2), "lean": round(lean_deg, 1),
            "bottom": round(float(Q[:, 2].min()), 1), "top": round(float(Q[:, 2].max()), 1),
            "colors": color_count, "warnings": warnings}
    if info["depth"] < spacing:
        warnings.append(f"only {info['depth']:g} m deep, less than the {spacing} m formation spacing: it reads "
                        "as a flat figure. A deeper object, or depth= above 1, shows more relief")
    return f, info


def silhouette_formation(cfg, name, source, hold_s=10.0, facing="-Y", style="outline_and_fill", border=None,
                         bottom=20.0, over="origin", offset=0.0, size="auto", tilt=None, colors=True):
    """A flat 2D figure from a 3D model: its outline as the front shows it (a
    rider on a horse, a car's profile), drawn with drones like any 2D shape,
    each drone in the color the model shows there. Returns (formation, info).

    style: "outline_and_fill" (a border with a filled inside, default),
        "outline" (drones along the outline only, the crispest with few
        drones) or "fill".
    border: a color for the border drones ("#FFC72C", a name from COLORS),
        instead of the model's own colors there.
    facing, bottom, over, offset, size, tilt: as relief_formation.
    colors: color the drones from the model (played through "<name> colors").

    A flat figure needs more room than a 2.5D one for the same drones: parts
    that overlap in the picture (a rider's leg over the horse) can't hold
    drones on both. It stands still: give it life with lights, or a spin
    about its facing axis."""
    import numpy as np

    n = cfg["drones"]
    spacing = derived(cfg)["formation_spacing"]
    paths, si = fp.silhouette_paths(source, facing)
    if style == "outline_and_fill":
        pts2, parts2, pi = fp.outline_and_fill(paths, n, spacing)
        border_idx = list(parts2[0])
    elif style == "outline":
        pts2, pi = fp.place_on_outline(paths, n, spacing)
        border_idx = list(range(len(pts2)))
    elif style == "fill":
        pts2, pi = fp.place_filled(paths, n, spacing)
        border_idx = []
    else:
        raise ValueError('style must be "outline_and_fill", "outline" or "fill"')
    Q2 = np.asarray(pts2, dtype=float)
    S = np.asarray([q for p in paths for q in p], dtype=float)
    k = float(np.ptp(S, axis=0).max() / max(np.ptp(Q2, axis=0).max(), 1e-9))
    uv = (S.max(axis=0) + S.min(axis=0)) / 2 + (Q2 - (Q2.max(axis=0) + Q2.min(axis=0)) / 2) * k
    pts = place(cfg, [tuple(p) for p in pts2], bottom=bottom, over=over, offset=offset, size=size, tilt=tilt)

    parts, color_count, C = None, {}, None
    if colors:
        C = [c if c is not None else (float("nan"),) * 3 for c in fp.front_colors_at(source, uv, facing)]
        if border is not None:
            for i in border_idx:
                C[i] = srgb(border)
        cols = {i: c for i, c in enumerate(C) if not math.isnan(c[0])}
        parts = fp.group_colors(cols) or None
        color_count = {h: len(ix) for h, ix in (parts or {}).items()}
    f = formation(name, pts, hold_s=hold_s, parts=parts)
    if C is not None:
        f["color_track"] = _color_track([C])
    f["silhouette"] = {"objects": [o.name for o in fp._geometry_objects(source)], "facing": facing,
                       "style": style, "border": border}
    Q = np.asarray(pts)
    a = _across(cfg)
    info = {"width": round(float(np.ptp(Q[:, 0] * a[0] + Q[:, 1] * a[1])), 1),
            "height": round(float(np.ptp(Q[:, 2])), 1), "min_spacing": round(_min_spacing(f), 2),
            "bottom": round(float(Q[:, 2].min()), 1), "top": round(float(Q[:, 2].max()), 1),
            "border": len(border_idx), "loops": si["loops"], "colors": color_count}
    return f, info


# ------------------------------------------------------------------- spectators

_TOWARD = {"+X": (1.0, 0.0), "-X": (-1.0, 0.0), "+Y": (0.0, 1.0), "-Y": (0.0, -1.0)}


def _spec(cfg):
    out = {"distance": None, "eye_height": 1.7, "keep_out": 30.0, "width_ratio": [0.5, 0.75], "tilt": True}
    out.update(cfg.get("spectators") or {})
    return out


def spectators(cfg):
    """Where the spectators are in the show frame, or None when their distance
    is not set (or the show is seen from above, which has no front row): the
    unit direction from the show towards them, the front row's distance from
    the origin, their eye point and the keep-out distance."""
    s = _spec(cfg)
    u = _TOWARD.get(cfg["audience"])
    if u is None or s["distance"] is None:
        return None
    d = float(s["distance"])
    return {"toward": u, "front": d, "eye": (u[0] * d, u[1] * d, float(s["eye_height"])),
            "keep_out": float(s["keep_out"] or 0.0)}


def _front_distance(cfg, x, y):
    """Horizontal metres from (x, y) to the spectators' front row line."""
    s = spectators(cfg)
    return s["front"] - (x * s["toward"][0] + y * s["toward"][1])


def _across(cfg):
    """Horizontal unit vector along the front row (to the spectators' left for
    +X, as the tilt axis)."""
    u = _TOWARD.get(cfg["audience"], (1.0, 0.0))
    return (-u[1], u[0])


def _rotate(points, centre, axis, angle):
    """Rodrigues rotation of 3D points about an axis through centre."""
    ax, ay, az = axis
    c, s = math.cos(angle), math.sin(angle)
    out = []
    for p in points:
        r = (p[0] - centre[0], p[1] - centre[1], p[2] - centre[2])
        dot = ax * r[0] + ay * r[1] + az * r[2]
        cr = (ay * r[2] - az * r[1], az * r[0] - ax * r[2], ax * r[1] - ay * r[0])
        out.append(tuple(centre[i] + r[i] * c + cr[i] * s + (ax, ay, az)[i] * dot * (1 - c) for i in range(3)))
    return out


def _plane_normal(points):
    """Unit normal of a flat figure, or None if the points are not (close to)
    one plane. Needs numpy."""
    import numpy as np

    P = np.asarray(points, dtype=float)
    if len(P) < 3:
        return None
    s, v = np.linalg.svd(P - P.mean(axis=0), full_matrices=False)[1:]
    if s[0] <= 0 or s[2] / math.sqrt(len(P)) > 0.05 or s[1] < 1e-6:
        return None
    return tuple(float(c) for c in v[2])


def lean(cfg, points):
    """How far a flat figure leans towards the spectators now (degrees, top
    towards them is positive), and how far it should: {"now", "ideal"}. The
    ideal lean is the angle at which they look up to its centre. None if the
    figure is not flat or not facing them."""
    spec = spectators(cfg)
    n = _plane_normal(points)
    if spec is None or n is None:
        return None
    u, a = spec["toward"], _across(cfg)
    if abs(n[0] * a[0] + n[1] * a[1]) > 0.1:       # not facing the spectators (edge-on or turned)
        return None
    nu = n[0] * u[0] + n[1] * u[1]
    if nu < 0:
        nu, n = -nu, tuple(-c for c in n)
    now = math.degrees(math.atan2(-n[2], nu))
    return {"now": round(now, 1), "ideal": round(_ideal_lean(cfg, points), 1)}


def _ideal_lean(cfg, points):
    """Degrees the spectators look up to the centre of placed points: the lean
    that makes a figure face their eyes."""
    spec = spectators(cfg)
    xs, ys, zs = [p[0] for p in points], [p[1] for p in points], [p[2] for p in points]
    c = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2)
    dist = _front_distance(cfg, c[0], c[1])
    return math.degrees(math.atan2(c[2] - spec["eye"][2], max(dist, 1.0)))


def _lean_of(cfg, f):
    """lean() for a formation: a flat figure's from its plane, a 2.5D figure's
    as it was leaned (it is not flat, so its plane can't tell)."""
    pts = [tuple(p) for p in _cloud(f)]
    if f.get("relief"):
        if spectators(cfg) is None:
            return None
        return {"now": round(f["relief"]["lean_deg"], 1), "ideal": round(_ideal_lean(cfg, pts), 1)}
    return lean(cfg, pts)


def _set_lean(cfg, f, ln):
    """Lean a formation from ln["now"] to face the spectators' eyes."""
    _set_cloud(f, _tilt_to(cfg, [tuple(p) for p in _cloud(f)], ln["now"]))
    if f.get("relief"):
        f["relief"]["lean_deg"] = round(_ideal_lean(cfg, _cloud(f)), 2)


def _figure_size(cfg, points):
    """Width (along the front row) and height (in the figure's own plane when
    it leans) of placed points, the middle of their footprint (x, y), and the
    horizontal distance from there to the front row. Needs the spectators."""
    a = _across(cfg)
    across = [p[0] * a[0] + p[1] * a[1] for p in points]
    zs = [p[2] for p in points]
    width, height = max(across) - min(across), max(zs) - min(zs)
    ln = lean(cfg, points)
    if ln and abs(ln["now"]) < 80:
        height /= math.cos(math.radians(ln["now"]))
    c = ((max(p[0] for p in points) + min(p[0] for p in points)) / 2,
         (max(p[1] for p in points) + min(p[1] for p in points)) / 2)
    return width, height, c, _front_distance(cfg, *c)


def _tilt_to(cfg, points, now_deg):
    """Lean a flat figure so it faces the spectators' eyes, keeping its bottom
    height. now_deg: its current lean (None = upright)."""
    a = _across(cfg)
    axis = (a[0], a[1], 0.0)
    bottom = min(p[2] for p in points)
    pts = list(points)
    current = math.radians(now_deg or 0.0)
    for _ in range(3):                       # the centre height moves a little as it leans
        xs, ys, zs = [p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts]
        c = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2)
        spec = spectators(cfg)
        want = math.atan2(c[2] - spec["eye"][2], max(_front_distance(cfg, c[0], c[1]), 1.0))
        pts = _rotate(pts, c, axis, want - current)
        current = want
        dz = bottom - min(p[2] for p in pts)
        pts = [(x, y, z + dz) for x, y, z in pts]
    return pts


def fit_to_spectators(cfg, names=None, size=True, tilt=True):
    """Bring formations already in cfg back in line with the spectators: use it
    after their distance changed, or for figures placed before it was known.

    size=True resizes figures whose larger side is outside spectators.width_ratio
        (50-75% of their distance from the front row) to the middle of it: up to
        the ceiling at most, and down only as far as the formation spacing
        allows. Figures inside the range keep their size, so one chosen by hand
        survives (sc.place, by contrast, makes a NEW figure the middle of it).
    tilt=True leans flat figures to face the spectators' eyes.
    A spin too fast for a figure's new size is slowed, with a longer hold so it
    turns as far as before.

    Changes cfg in place (every formation, or those in `names`). Returns what
    changed per formation, plus "_note" when figures grew."""
    if spectators(cfg) is None:
        raise ValueError("set cfg['spectators']['distance'] first (or sc.spectators_at for GPS)")
    out = {}
    lo, hi = _spec(cfg)["width_ratio"]
    spacing = derived(cfg)["formation_spacing"]
    grew = False
    for f in cfg["formations"]:
        if names and f["name"] not in names:
            continue
        pts = [tuple(p) for p in _cloud(f)]
        did, still, held_back = [], "", 0.0
        if size and len(pts) > 1:
            width, height, _c, dist = _figure_size(cfg, pts)
            big, side = max(width, height), "wide" if width >= height else "tall"
            want, k = (lo + hi) / 2 * dist, 1.0
            if 0 < big < lo * dist:
                k = max(1.0, _room_to_grow(cfg, f, want / big))
                if k < want / big - 1e-3:
                    held_back = big * k / dist
            elif dist > 0 and big > hi * dist:
                tightest = spacing / _min_spacing(f) * (1 + 1e-6)
                k = min(1.0, max(want / big, tightest))
            if abs(k - 1.0) > 1e-3:
                _scale(cfg, f, k)
                pts = [tuple(p) for p in _cloud(f)]
                grew = grew or k > 1.0
                did.append(f"{big:.0f} m -> {big * k:.0f} m {side}")
            if dist > 0 and big * k > (hi + 0.01) * dist:
                still = (f"still {big * k / dist * 100:.0f}% of its distance: it cannot be tighter than the "
                         f"{spacing} m formation spacing (sc.describe's advice lists the ways out)")
        if tilt:
            ln = _lean_of(cfg, f)
            if ln is not None and abs(ln["now"] - ln["ideal"]) > 0.5:
                _set_lean(cfg, f, ln)
                did.append(f"lean {ln['now']:.0f}° -> {_lean_of(cfg, f)['now']:.0f}°")
        if f.get("spin_deg_s") and abs(f["spin_deg_s"]) > max_spin(cfg, f):
            # a bigger figure must turn slower: keep the same total turn with a longer hold
            old_w, old_hold = f["spin_deg_s"], f["hold_s"]
            ramp = f.get("spin_ramp_s", 3.0)
            turn = abs(old_w) * max(old_hold - ramp, 0.0)
            new_w = math.copysign(math.floor(max_spin(cfg, f) * 10) / 10, old_w)
            f["spin_deg_s"] = new_w
            f["hold_s"] = round(turn / abs(new_w) + ramp, 2) if new_w else old_hold
            did.append(f"spin {abs(old_w):g} -> {abs(new_w):g}°/s (the limit for its new size), "
                       f"hold {old_hold:g} -> {f['hold_s']:g} s to turn the same {turn:.0f}°")
        zlo, zhi = _sweep(f, cfg["audience"], (0.0, 0.0, 1.0))
        if did and zhi > cfg["safety"]["max_altitude"] - 20:
            did.append(f"top now {zhi:.0f} m (ceiling {cfg['safety']['max_altitude']:g} m)")
        if held_back:
            s = cfg["safety"]
            by = []
            if zhi > s["max_altitude"] - 3.0:
                by.append(f"the {s['max_altitude']:g} m ceiling")
            if zlo < s["min_nav_altitude"] + 3.0:
                by.append(f"the ground (it sweeps down to {zlo:.0f} m as it turns: raise it with "
                          f"sc.lower(cfg, '{f['name']}', -metres) and fit again)")
            still = (f"only {held_back * 100:.0f}% of its distance (aim {lo * 100:.0f}–{hi * 100:.0f}%): "
                     f"held back by {' and '.join(by) or 'the ceiling'}")
        out[f["name"]] = "; ".join(x for x in (", ".join(did) or "unchanged", still) if x)
    if grew:
        out["_note"] = ("bigger figures reach higher, so the climbs between figures get longer and the show "
                        "longer (moving spectators from 122 to 200 m can add half again). Tell the user before "
                        "rebuilding, with the choice to keep the old sizes: fit_to_spectators(cfg, size=False) "
                        "on the unchanged parameters only re-leans. After the rebuild, give old and new length.")
    return out


def _room_to_grow(cfg, f, k):
    """The largest factor up to k by which a formation can grow (about its
    centre, bottom kept) and stay 2 m under the ceiling and clear of the
    ground, counting the circle it sweeps when it spins."""
    s = cfg["safety"]

    def fits(factor):
        g = copy.deepcopy(f)
        _scale(cfg, g, factor)
        zlo, zhi = _sweep(g, cfg["audience"], (0.0, 0.0, 1.0))
        return zhi <= s["max_altitude"] - 2.0 and zlo >= s["min_nav_altitude"] + 2.0 - 1e-3

    if k <= 1.0 or fits(k):
        return k
    lo, hi = 1.0, k
    for _ in range(24):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if fits(mid) else (lo, mid)
    return lo


def spectators_at(cfg, latitude, longitude, turn_show=True):
    """Set the spectators from a GPS point (the middle of the front row). Needs
    the show origin (cfg["location"]).

    turn_show=True turns the show frame until the audience side points at them,
    so figures face them exactly: location.heading_deg changes, cfg["audience"]
    stays (only "above" becomes "+X"). A takeoff grid and figures described
    relative to that side still hold, and turn with the frame; GPS takeoff
    spots stay where they are on the ground.
    turn_show=False keeps the heading and picks the side nearest to them, which
    is only right for figures placed afterwards.
    Returns the distance, bearing and the heading before and after."""
    loc = cfg["location"]
    if loc["latitude"] is None or loc["longitude"] is None:
        raise ValueError("set location.latitude and location.longitude (the show origin) first")
    dist, bearing = geo_distance((loc["latitude"], loc["longitude"]), (latitude, longitude))
    before = loc["heading_deg"]
    cfg.setdefault("spectators", _spec(cfg))
    if turn_show:
        if cfg["audience"] not in _TOWARD:
            cfg["audience"] = "+X"
        # they look back at the show, opposite to the bearing from the origin to them
        loc["heading_deg"] = round(heading_from_view(cfg["audience"], bearing + 180.0), 2)
        cfg["spectators"]["distance"] = round(dist, 1)
        side = 0.0
    else:
        x, y = geo_to_local(cfg, latitude, longitude)
        cfg["audience"] = max(_TOWARD, key=lambda k: x * _TOWARD[k][0] + y * _TOWARD[k][1])
        u = _TOWARD[cfg["audience"]]
        cfg["spectators"]["distance"] = round(x * u[0] + y * u[1], 1)
        side = abs(-x * u[1] + y * u[0])
    out = {"distance": round(dist, 1), "bearing_deg": round(bearing, 1), "audience": cfg["audience"],
           "heading_before": before, "heading_after": loc["heading_deg"]}
    if side > 0.1 * dist:
        out["note"] = (f"the spectators are {side:.0f} m off to the side of the {cfg['audience']} axis, so they "
                       "see figures at an angle; turn_show=True faces the show at them")
    return out


def look_from_spectators(cfg, frame=None, clean=True):
    """The viewport from the middle of the front row, at eye height, in
    perspective: how the spectators will see the figure at `frame`. Falls back
    to the flat side view (show_tools.look_from) when their distance is unknown.
    show_tools.restore_view() puts the user's view back."""
    spec = spectators(cfg)
    if spec is None:
        return st.look_from(cfg["audience"], frame=frame, clean=clean)
    return st.look_from_point(spec["eye"], frame=frame, clean=clean)


def _target(cfg, over, offset):
    """The (x, y) a figure is centred over: see place()."""
    if over == "takeoff":
        spots = takeoff_positions(cfg)
        cx = (max(p[0] for p in spots) + min(p[0] for p in spots)) / 2
        cy = (max(p[1] for p in spots) + min(p[1] for p in spots)) / 2
    elif over == "origin":
        cx = cy = 0.0
    else:
        cx, cy = over
    toward = _TOWARD.get(cfg["audience"], (0.0, 0.0))
    return cx + toward[0] * offset, cy + toward[1] * offset


def _place(cfg, points, bottom, over, offset):
    cx, cy = _target(cfg, over, offset)
    aud = cfg["audience"]
    if aud in ("+Y", "-Y"):
        depth, across = cy, cx
    else:
        depth, across = cx, cy
    if points and len(points[0]) == 3:
        return fp.place_3d(points, bottom=bottom, depth=depth, across=across, audience=aud)
    if aud == "above":
        return [(x + cx, y + cy, z) for x, y, z in fp.to_3d(points, audience="above", bottom=bottom)]
    return fp.to_3d(points, audience=aud, bottom=bottom, depth=depth, across=across)


def _spin_axis(f, audience):
    """Centre and unit axis a formation spins about. "facing": the figure's own
    normal (a wheel), pointing at the spectators so positive is
    counter-clockwise as they see it. "vertical": straight up, or for a figure
    leaning towards the spectators, its own up direction, so it keeps leaning
    the right way after half a turn."""
    pts = f["points"]
    c = tuple((max(p[i] for p in pts) + min(p[i] for p in pts)) / 2 for i in range(3))
    n = _plane_normal(pts) if len(pts) >= 3 else None
    u = _TOWARD.get(audience)
    if f.get("spin_axis", "vertical") == "facing":
        if n is not None:
            toward = (u[0], u[1], 0.0) if u else (0.0, 0.0, 1.0)
            if sum(n[i] * toward[i] for i in range(3)) < 0:
                n = tuple(-x for x in n)
            return c, n
        return c, (u[0], u[1], 0.0) if u else (0.0, 0.0, 1.0)
    if n is not None and abs(n[2]) < 0.9:
        up = tuple((0.0, 0.0, 1.0)[i] - n[2] * n[i] for i in range(3))
        k = math.dist(up, (0, 0, 0))
        return c, tuple(x / k for x in up)
    return c, (0.0, 0.0, 1.0)


def _sweep(f, audience, direction):
    """Lowest and highest reach of a spinning formation along a unit direction
    (every point sweeps a circle about the spin axis); for a still one, of its
    points."""
    pts = _cloud(f)
    w = direction
    if not f.get("spin_deg_s"):
        vals = [sum(p[i] * w[i] for i in range(3)) for p in pts]
        return min(vals), max(vals)
    c, a = _spin_axis(f, audience)
    aw = sum(a[i] * w[i] for i in range(3))
    reach = math.sqrt(max(0.0, 1 - aw * aw))
    lo, hi = math.inf, -math.inf
    for p in pts:
        r = [p[i] - c[i] for i in range(3)]
        ar = sum(a[i] * r[i] for i in range(3))
        q = [c[i] + a[i] * ar for i in range(3)]
        rho = math.dist(r, [a[i] * ar for i in range(3)])
        qw = sum(q[i] * w[i] for i in range(3))
        lo, hi = min(lo, qw - rho * reach), max(hi, qw + rho * reach)
    return lo, hi


def hold_for_turn(spin_deg_s, degrees=180.0, spin_ramp_s=3.0):
    """Hold time (s) for a spinning figure to turn `degrees`: 180 makes a
    symmetric figure (heart, star, ring) end facing the audience again, 360 any
    figure. The ramp at each end turns at half speed, hence + spin_ramp_s."""
    return round(abs(degrees / spin_deg_s) + spin_ramp_s, 2)


def heading_from_view(audience, looks_toward_deg):
    """location.heading_deg from what people say: which compass direction the
    spectators look when they watch (0 = north, 90 = east, 180 = south, 270 =
    west), given which side of the show they stand on (cfg["audience"]).
    "The audience looks west" with the audience on +X gives 90: +X points east,
    towards them."""
    offset = {"+X": 180.0, "-X": 0.0, "+Y": -90.0, "-Y": 90.0}[audience]
    return (looks_toward_deg + offset) % 360.0


def light(name, attach_to, stops, markers=None, formation=None, **options):
    """One light effect for cfg["lights"].

    attach_to: a formation ("Heart"), a transition ("Heart -> Star"), or the
        storyboard's own parts: "Takeoff" (the climb from the ground), "Return
        to home" (the flight back above the grid), "Landing" (the descent).
    stops: [(position 0..1, color), ...]; colors from COLORS or srgb().
    markers: light only part of a figure: indices into that formation's points
        (e.g. from formation_points.stack(..., parts=True)). The drones that fly
        to those markers get the light, for as long as it lasts, also while
        flying on. `formation` says which formation the indices refer to
        (default: the first name in attach_to).
    options: as show_tools.light_effect(): output, fade_s, lead_s, tail_s,
        interpolation, influence, mapping, and LightEffect fields such as
        randomness or blend_mode."""
    spec = {"name": name, "attach_to": attach_to,
            "stops": [[float(p), [float(c) for c in col]] for p, col in stops], **options}
    if markers is not None:
        spec["markers"] = markers if isinstance(markers, str) else [int(i) for i in markers]
        spec["formation"] = formation or attach_to.split(" -> ")[0]
    return spec


def twinkle(cfg, name, attach_to, color, per_second=0.7, dim=0.1, markers=None, formation=None, **options):
    """A twinkling light: every drone pulses between `color` and a dim version of
    it, each at its own random moment, about `per_second` times a second. Built
    from a light effect (TEMPORAL output, full randomness, a ramp of
    bright/dim stops). A color ramp holds 32 stops, which is 15 pulses: over
    a hold longer than 15 / per_second seconds (21 s at 0.7) they come slower.
    Export with light_output_fps of at least 4 x per_second (e.g. 5 for 0.7) or
    the pulses are lost. Returns a spec for cfg["lights"]."""
    first = attach_to.split(" -> ")[0]
    hold = next((f["hold_s"] for f in cfg["formations"] if f["name"] == first), 10.0)
    seconds = hold + options.get("lead_s", 0.0) + options.get("tail_s", 0.0)
    pulses = max(1, min(round(seconds * per_second), (st.RAMP_STOPS - 1) // 2))
    c = srgb(color) if isinstance(color, str) else tuple(color)
    low = tuple(round(x * dim, 4) for x in c[:3])
    stops = []
    for i in range(pulses):
        stops += [(i / pulses, c[:3]), ((i + 0.5) / pulses, low)]
    stops.append((1.0, c[:3]))
    options.setdefault("output", "TEMPORAL")
    options.setdefault("randomness", 1.0)
    return light(name, attach_to, stops, markers=markers, formation=formation, **options)


def fit_spacing(cfg, shrink=False):
    """Scale every formation so its closest two points are exactly the current
    formation spacing apart, keeping the design: same shape, same bottom height,
    same centre. Use it after changing the safety distance. Only enlarges unless
    shrink=True. Changes cfg in place.

    Returns {"scaled": {name: factor}, "too_high": [...]}. A figure that grows
    may end above the ceiling; too_high lists those with the ways out: a lower
    bottom (if that is enough), fewer drones on the figure, or a more compact
    design."""
    sp = derived(cfg)["formation_spacing"]
    out = {}
    for f in cfg["formations"]:
        if len(f["points"]) < 2:
            continue
        k = sp / _min_spacing(f) * (1 + 1e-9)
        if k <= 1.0 and not shrink:
            out[f["name"]] = 1.0
            continue
        _scale(cfg, f, k)
        out[f["name"]] = round(k, 3)
    s = cfg["safety"]
    too_high = []
    for f in cfg["formations"]:
        zs = [p[2] for p in _cloud(f)]
        if zs and max(zs) > s["max_altitude"]:
            over = max(zs) - s["max_altitude"]
            lowest_ok = s["min_nav_altitude"] + 2
            if min(zs) - over >= lowest_ok:
                fix = f"lower it by {over:.1f} m (bottom {min(zs) - over:.1f} m)"
            else:
                fix = (f"it is {max(zs) - min(zs):.0f} m tall, more than fits; put fewer drones on it (the "
                       f"rest in a second element or as unlit spares: fp.underline(..., parts=True)) or "
                       f"use a more compact design (filled instead of outlined)")
            too_high.append({"formation": f["name"], "top": round(max(zs), 1), "fix": fix})
    return {"scaled": out, "too_high": too_high}


def scale(cfg, name, factor):
    """Make a formation `factor` times bigger (or smaller, below 1) about its
    centre, keeping its bottom height. Spacing grows with it, so bigger is always
    safe; smaller is checked by problems(). Parts and lights stay right."""
    _scale(cfg, next(f for f in cfg["formations"] if f["name"] == name), factor)


def _scale(cfg, f, factor):
    pts = _cloud(f)
    cx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2
    cy = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2
    z0 = min(p[2] for p in pts)
    _set_cloud(f, [(cx + (p[0] - cx) * factor, cy + (p[1] - cy) * factor, z0 + (p[2] - z0) * factor)
                   for p in pts])
    _relean(cfg, f)


def lower(cfg, name, metres):
    """Move a formation down (or up, with a negative number) by `metres`. A
    figure leaning towards the spectators is re-leaned for its new height."""
    f = next(f for f in cfg["formations"] if f["name"] == name)
    _set_cloud(f, [(p[0], p[1], p[2] - metres) for p in _cloud(f)])
    _relean(cfg, f)


def _relean(cfg, f):
    """Keep a figure that already leans towards the spectators facing them after
    it moved or changed size (upright figures stay upright)."""
    if spectators(cfg) is None or not _spec(cfg)["tilt"] or len(f["points"]) < 3:
        return
    ln = _lean_of(cfg, f)
    if ln and abs(ln["now"]) > 0.5 and abs(ln["now"] - ln["ideal"]) > 0.5:
        _set_lean(cfg, f, ln)


# ------------------------------------------------------------------------ colors

# Named colors as Skybrush wants them: LINEAR RGB (what the LEDs get). Picked to look
# like their names on a display; converted from sRGB with srgb().
_NAMED = {
    "white": "#FFFFFF", "warm white": "#FFE0B0", "red": "#FF0000", "orange": "#FF7A00",
    "gold": "#FFC000", "yellow": "#FFFF00", "green": "#00FF00", "cyan": "#00FFFF",
    "blue": "#0050FF", "purple": "#8A2BE2", "magenta": "#FF00FF", "pink": "#FF69B4",
    "black": "#000000",
}


def srgb(value):
    """A color as people usually write it, made linear for Skybrush: "#FF69B4",
    (255, 105, 180) or (1.0, 0.41, 0.71) in sRGB, or a name from COLORS."""
    if isinstance(value, str):
        value = _NAMED.get(value.lower().strip(), value)
        h = value.lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    else:
        rgb = [float(c) for c in value[:3]]
        if max(rgb) > 1.0:
            rgb = [c / 255.0 for c in rgb]

    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return tuple(round(lin(c), 4) for c in rgb)


COLORS = {name: srgb(name) for name in _NAMED}


# --------------------------------------------------------------- geo conversion


def _metres_per_degree(lat):
    phi = math.radians(lat)
    m_lat = 111132.92 - 559.82 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi)
    m_lon = 111412.84 * math.cos(phi) - 93.5 * math.cos(3 * phi)
    return m_lat, m_lon


def geo_to_local(cfg, lat, lon):
    """Latitude/longitude to show-frame metres (x, y), using the show origin and
    heading in cfg["location"]. Flat-earth approximation: accurate to a few cm
    over a few hundred metres."""
    loc = cfg["location"]
    if loc["latitude"] is None or loc["longitude"] is None:
        raise ValueError("set location.latitude and location.longitude first")
    m_lat, m_lon = _metres_per_degree(loc["latitude"])
    north = (lat - loc["latitude"]) * m_lat
    east = (lon - loc["longitude"]) * m_lon
    h = math.radians(loc["heading_deg"])
    return (east * math.sin(h) + north * math.cos(h), -east * math.cos(h) + north * math.sin(h))


def local_to_geo(cfg, x, y):
    """Show-frame metres to (latitude, longitude)."""
    loc = cfg["location"]
    if loc["latitude"] is None or loc["longitude"] is None:
        raise ValueError("set location.latitude and location.longitude first")
    m_lat, m_lon = _metres_per_degree(loc["latitude"])
    h = math.radians(loc["heading_deg"])
    east = x * math.sin(h) - y * math.cos(h)
    north = x * math.cos(h) + y * math.sin(h)
    return (loc["latitude"] + north / m_lat, loc["longitude"] + east / m_lon)


def geo_grid(lat, lon, rows, columns, spacing, row_bearing_deg=0.0, column_bearing_deg=90.0,
             row_spacing=None):
    """GPS spots of a grid described on the ground. The first spot is at
    (lat, lon). Spots within a row are `spacing` metres apart and run towards
    `column_bearing_deg`; rows are `row_spacing` metres apart (default: spacing)
    and follow each other towards `row_bearing_deg`. Bearings are compass
    directions, clockwise from North (0 = north, 90 = east). Order: row by row
    from the first spot. Put the result in cfg["takeoff"]["positions"] with
    layout "geo"."""
    m_lat, m_lon = _metres_per_degree(lat)
    rs = row_spacing or spacing
    rb, cb = math.radians(row_bearing_deg), math.radians(column_bearing_deg)
    out = []
    for r in range(rows):
        for c in range(columns):
            north = r * rs * math.cos(rb) + c * spacing * math.cos(cb)
            east = r * rs * math.sin(rb) + c * spacing * math.sin(cb)
            out.append([lat + north / m_lat, lon + east / m_lon])
    return out


def geo_distance(a, b):
    """Metres and compass bearing (degrees) from GPS point a to b: (metres, bearing)."""
    m_lat, m_lon = _metres_per_degree((a[0] + b[0]) / 2)
    north, east = (b[0] - a[0]) * m_lat, (b[1] - a[1]) * m_lon
    return math.hypot(north, east), math.degrees(math.atan2(east, north)) % 360


def geo_midpoint(a, b):
    """The GPS point halfway between a and b (e.g. the middle of a field's edge)."""
    return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]


def geo_area(corner_a, corner_b, depth, n, depth_bearing_deg=None, margin=0.0):
    """n GPS takeoff spots spread evenly over a rectangle on the ground: one edge
    runs from corner_a to corner_b (each (lat, lon)), and the area reaches
    `depth` metres from that edge towards `depth_bearing_deg` (default: to the
    right of a -> b). `margin` keeps spots that far inside the edges. Picks the
    rows x columns that keep the spots as far apart as possible. Returns
    (positions, info) with the spacing in each direction."""
    width, bearing = geo_distance(corner_a, corner_b)
    if depth_bearing_deg is None:
        depth_bearing_deg = (bearing + 90) % 360
    w, dd = width - 2 * margin, depth - 2 * margin
    best = None
    for cols in range(1, n + 1):
        rows = math.ceil(n / cols)
        sx = w / (cols - 1) if cols > 1 else w
        sy = dd / (rows - 1) if rows > 1 else dd
        gap = min(sx if cols > 1 else math.inf, sy if rows > 1 else math.inf)
        if best is None or gap > best[0]:
            best = (gap, rows, cols, sx, sy)
    gap, rows, cols, sx, sy = best
    m_lat, m_lon = _metres_per_degree(corner_a[0])
    b0, bd = math.radians(bearing), math.radians(depth_bearing_deg)
    start_n = margin * math.cos(b0) + margin * math.cos(bd)
    start_e = margin * math.sin(b0) + margin * math.sin(bd)
    out = []
    for r in range(rows):
        for c in range(cols):
            if len(out) == n:
                break
            north = start_n + c * sx * math.cos(b0) + r * sy * math.cos(bd)
            east = start_e + c * sx * math.sin(b0) + r * sy * math.sin(bd)
            out.append([corner_a[0] + north / m_lat, corner_a[1] + east / m_lon])
    return out, {"rows": rows, "columns": cols, "spacing_in_row": round(sx, 2),
                 "row_spacing": round(sy, 2), "width": round(width, 1), "depth": depth}


# ----------------------------------------------------------------- takeoff spots


def read_positions(path):
    """Takeoff spots from a CSV or text file: one spot per line, the last two
    numbers on each line are used (so "name,x,y" and "x,y" and "lat,lon" all
    work). Header lines are skipped. Put the result in
    cfg["takeoff"]["positions"] and set layout to "custom" (metres) or "geo"."""
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            nums = []
            for part in line.replace(";", ",").replace("\t", ",").split(","):
                try:
                    nums.append(float(part))
                except ValueError:
                    pass
            if len(nums) >= 2:
                out.append([nums[-2], nums[-1]])
    return out


def _grid_shape(n):
    cols = math.ceil(math.sqrt(n))
    return math.ceil(n / cols), cols


def takeoff_positions(cfg):
    """Takeoff spots (x, y) in the show frame, one per drone, in drone order."""
    t = cfg["takeoff"]
    n = cfg["drones"]
    if t["layout"] in ("custom", "geo"):
        pts = t["positions"]
        if t["layout"] == "geo":
            pts = [geo_to_local(cfg, lat, lon) for lat, lon in pts]
        if len(pts) != n:
            raise ValueError(f"takeoff.positions has {len(pts)} spots for {n} drones")
        return [(float(x), float(y)) for x, y in pts]
    rows, cols = t["rows"], t["columns"]
    if not rows and not cols:
        rows, cols = _grid_shape(n)
    elif not rows:
        rows = math.ceil(n / cols)
    elif not cols:
        cols = math.ceil(n / rows)
    if rows * cols < n:
        raise ValueError(f"a {rows} x {cols} grid has room for {rows * cols} drones, not {n}")
    d = t["spacing"] or derived(cfg)["formation_spacing"]
    dr = t.get("row_spacing") or d
    h = math.radians(t.get("rotation_deg", t.get("heading_deg", 0.0)))
    cx, cy = t["center"]
    pts = []
    for r in range(rows):
        for c in range(cols):
            if len(pts) == n:
                break
            u = (c - (cols - 1) / 2) * d + (d / 2 if t["stagger"] and r % 2 else 0.0)
            v = (r - (rows - 1) / 2) * dr
            pts.append((cx + u * math.cos(h) - v * math.sin(h), cy + u * math.sin(h) + v * math.cos(h)))
    return pts


def climb_spacing(cfg):
    """The `spacing` to give Skybrush's takeoff, return-to-home and landing.
    Takeoff spots at least the formation spacing apart: the safety distance,
    and all drones climb and descend together. Closer spots: the formation
    spacing, which makes Skybrush send them in layers (3-4 times slower)."""
    spots = takeoff_positions(cfg)
    spacing = derived(cfg)["formation_spacing"]
    gap = fp.min_distance([(x, y, 0.0) for x, y in spots])["distance"] if len(spots) > 1 else spacing
    # distances come back as float32: a grid at exactly 4.35 m measures 4.3499999
    return spacing if gap < spacing - 1e-3 else cfg["safety"]["distance"]


# ---------------------------------------------------------------- show <-> scene


def save(cfg):
    """Store the parameters in the current scene (saved with the .blend) as the
    ones the show was built from. build_show() does this once a build has
    finished and relocate() after a change of location; nothing else should."""
    bpy.context.scene[KEY] = json.dumps(cfg)


def save_draft(cfg):
    """Keep parameters that are not built yet (work in progress over several
    calls) in the current scene, apart from the built ones. build_show() also
    keeps what it is building here, and clears every draft in the file once
    the build has finished."""
    bpy.context.scene[KEY + "_draft"] = json.dumps(cfg)


def load_draft():
    raw = bpy.context.scene.get(KEY + "_draft")
    return json.loads(raw) if raw else None


def load():
    """The parameters the show in the current scene was built from, or None
    (no show built with build_show(), or the last build did not finish: then
    load_draft() has what was being built)."""
    raw = bpy.context.scene.get(KEY)
    return json.loads(raw) if raw else None


def write_file(cfg, path):
    """Write the parameters to a .json file the user can read and edit."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return path


def read_file(path):
    """Read parameters from a .json file, filling anything missing with defaults."""
    with open(path, encoding="utf-8") as f:
        user = json.load(f)
    cfg = default_config(user.get("drones"))
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


def apply(cfg):
    """Write the scene-level parameters into Skybrush: timing, safety limits,
    show type and location. build_show() calls this first. It stores nothing
    and checks nothing: to move a built show on the map, use relocate()."""
    scene = bpy.context.scene
    sk = scene.skybrush
    s = cfg["safety"]
    scene.render.fps = int(cfg["fps"])
    scene.render.fps_base = 1.0
    scene.frame_start = 0
    st.set_limits(safety_distance=s["distance"], max_velocity_xy=s["max_velocity_xy"],
                  max_velocity_z=s["max_velocity_down"], max_acceleration=s["max_acceleration"],
                  max_altitude=s["max_altitude"])
    sc_ = sk.safety_check
    different = abs(s["max_velocity_up"] - s["max_velocity_down"]) > 1e-9
    sc_.velocity_z_warning_different_up = different
    if different:
        sc_.velocity_z_warning_threshold_up = s["max_velocity_up"]
    sc_.min_navigation_altitude = s["min_nav_altitude"]
    loc = cfg["location"]
    sk.settings.show_type = loc["show_type"]
    if loc["latitude"] is not None and loc["longitude"] is not None:
        sk.settings.use_show_origin_and_orientation = True
        sk.settings.latitude_of_show_origin = f"{loc['latitude']:.7f}"
        sk.settings.longitude_of_show_origin = f"{loc['longitude']:.7f}"
        sk.settings.show_orientation = math.radians(loc["heading_deg"])
    else:
        sk.settings.use_show_origin_and_orientation = False


def relocate(cfg):
    """Move a built show on the map without rebuilding it: writes a changed
    cfg["location"] (origin, heading, show type) into Skybrush and into the
    stored parameters. Everything else is in the show frame and moves along.

    Refuses when more than the location differs from what was built, and when
    the takeoff spots are GPS points: those are placed relative to the origin
    and heading, so with new ones they land elsewhere in the show frame and
    the show has to be rebuilt."""
    built = load()
    if built is None:
        raise ValueError("no show built from parameters in this scene: use build_show(cfg)")
    new = json.loads(json.dumps(cfg))
    other = sorted(k for k in set(built) | set(new) if k != "location" and built.get(k) != new.get(k))
    if other:
        raise ValueError(f"more than the location changed ({', '.join(other)}): rebuild with "
                         "build_show(cfg, replace=True)")
    was, loc = built["location"], new["location"]
    moved = [k for k in ("latitude", "longitude", "heading_deg") if was.get(k) != loc.get(k)]
    if moved and new["takeoff"]["layout"] == "geo":
        raise ValueError("the takeoff spots are GPS points, placed relative to the show origin and heading: "
                         f"with a new {' / '.join(moved)} they land elsewhere in the show, so rebuild with "
                         "build_show(cfg, replace=True)")
    apply(new)
    save(new)
    return {"location": loc, "was": was, "changed": moved + (["show_type"] if was.get("show_type") != loc.get("show_type") else [])}


def check(cfg=None, **options):
    """The safety check of the show in the scene (check_show.check_show), with
    the spectators' keep-out from the parameters: cfg, or the stored ones.
    build_show() ends with the same check; run this one after changing a show
    by hand. `options` go to check_show.check_show (step, frame_start, limits).
    Without spectators in the parameters the keep-out is not checked, and the
    result's notes say so."""
    if cfg is None:
        cfg = load()
    spec = spectators(cfg) if cfg else None
    out = check_show.check_show(spectators=spec, **options)
    if spec is None:
        out.setdefault("notes", []).append("no spectator distance in the parameters: nothing checked how close "
                                           "drones come to the spectators")
    return out


def problems(cfg):
    """Things in the parameters that would fail or be unsafe, before building.
    An empty list means go ahead."""
    out = []
    pre = st.preflight()
    n = cfg["drones"]
    if pre.get("max_drones") and n > pre["max_drones"]:
        out.append(f"{n} drones, but the {pre['server_mode']} server allows {pre['max_drones']}")
    s = cfg["safety"]
    spec = spectators(cfg)
    try:
        spots = takeoff_positions(cfg)
        gap = fp.min_distance([(x, y, 0.0) for x, y in spots])["distance"] if len(spots) > 1 else None
        if gap is not None and gap < 1.0:
            out.append(f"two takeoff spots are only {gap:.2f} m apart")
        if spec:
            near = min(_front_distance(cfg, x, y) for x, y in spots)
            if near < spec["keep_out"] - 1e-3:
                out.append(f"the closest takeoff spot is {near:.1f} m from the spectators; keep-out is "
                           f"{spec['keep_out']} m (move the takeoff area back, or ask whether the keep-out "
                           f"can be smaller)")
    except ValueError as e:
        out.append(str(e))
    spacing = derived(cfg)["formation_spacing"]
    names = set()
    for f in cfg["formations"]:
        if f["name"] in names:
            out.append(f"two formations are called {f['name']!r}")
        names.add(f["name"])
        taken = bpy.data.collections.get(f["name"])
        ours = bpy.data.collections.get("Formations")
        if taken is not None and (ours is None or taken.name not in ours.children):
            out.append(f"{f['name']}: a collection of that name already exists in the file (the user's, or a "
                       "source model's), so Skybrush would name the formation differently and its lights "
                       "would not find it; give the formation another name")
        pts = f["points"]
        if len(pts) != n:
            way = (f"give the other {n - len(pts)} a place: a second element (fp.stack, fp.beside) or unlit "
                   f"spares under it (fp.underline(pts, {n - len(pts)}, spacing, parts=True))"
                   if len(pts) < n else f"take {len(pts) - n} off it")
            out.append(f"{f['name']}: {len(pts)} points for {n} drones; every formation needs exactly one "
                       f"point per drone, so {way}")
        track = f.get("track")
        if track and any(len(fr) != len(pts) for fr in track):
            out.append(f"{f['name']}: its track does not have {len(pts)} points on every frame")
            track = None
        if len(pts) > 1:
            m = _min_spacing(f)
            if m < spacing - 1e-3:
                out.append(f"{f['name']}: points {m:.2f} m apart{' at their closest during the motion' if track else ''}, "
                           f"formations need {spacing} m (1.45 x the {s['distance']} m safety distance)")
        if track:
            if f.get("spin_deg_s"):
                out.append(f"{f['name']}: an animated figure cannot also spin; animate the turn in the source")
            over = _too_fast(cfg, _peaks(track, f.get("track_fps", cfg["fps"])), margin=1.0)
            if over:
                out.append(f"{f['name']}: moves faster than the limits allow (" +
                           ", ".join(f"{k} {v:.0%} of its limit" for k, v in over.items()) +
                           "): a bigger figure moves faster; make it again with sc.animated_formation(..., "
                           "speed='auto'), which slows it to fit")
            clip_s = (len(track) - 1) / f.get("track_fps", cfg["fps"])
            if f["hold_s"] < clip_s - 1e-3:
                out.append(f"{f['name']}: held {f['hold_s']:g} s but its motion lasts {clip_s:.2f} s; cut off "
                           f"mid-move, the drones would jerk to a stop. Hold it {clip_s:.2f} s or longer (a "
                           "longer hold keeps the last pose), or make it again from fewer frames")
        if pts and f.get("spin_deg_s") and abs(f["spin_deg_s"]) > max_spin(cfg, f):
            out.append(f"{f['name']}: spinning at {abs(f['spin_deg_s'])}°/s is too fast for the limits; "
                       f"at most {max_spin(cfg, f)}°/s for a figure this size (or make it smaller)")
        if pts:
            # a spinning figure sweeps circles about its axis: check its whole reach
            zlo, zhi = _sweep(f, cfg["audience"], (0.0, 0.0, 1.0))
            turning = " while turning" if f.get("spin_deg_s") else ""
            if zhi > s["max_altitude"] + 1e-3:
                out.append(f"{f['name']}: top at {zhi:.1f} m{turning}, above the {s['max_altitude']} m limit "
                           f"(sc.lower(cfg, '{f['name']}', {math.ceil(zhi - s['max_altitude'])}) if there is room "
                           f"below, otherwise smaller: sc.scale)")
            if zlo < s["min_nav_altitude"] + 2 - 1e-3:
                out.append(f"{f['name']}: lowest drone at {zlo:.1f} m{turning}, too close to the ground "
                           f"(raise it: sc.lower(cfg, '{f['name']}', "
                           f"-{math.ceil(s['min_nav_altitude'] + 2 - zlo)}))")
            if spec:
                u = spec["toward"]
                near = spec["front"] - _sweep(f, cfg["audience"], (u[0], u[1], 0.0))[1]
                if near < spec["keep_out"] - 1e-3:
                    out.append(f"{f['name']}: comes within {near:.1f} m of the spectators{turning}; keep-out is "
                               f"{spec['keep_out']} m (place it further back with offset=-{spec['keep_out'] - near:.0f}, "
                               f"or ask whether the keep-out can be smaller)")
    order = ["Takeoff grid", "Takeoff"] + [f["name"] for f in cfg["formations"]] + ["Return to home", "Landing"]
    allowed = set(order) | {f"{a} -> {b}" for a, b in zip(order, order[1:])}
    for lt in cfg["lights"]:
        if lt["attach_to"] not in allowed:
            out.append(f"light {lt['name']!r} is attached to {lt['attach_to']!r}; possible: a formation, "
                       f"Takeoff, Return to home, Landing, or 'A -> B' for consecutive ones "
                       f"(e.g. '{order[-3]} -> Return to home')")
        if len(lt["stops"]) > st.RAMP_STOPS:
            out.append(f"light {lt['name']!r} has {len(lt['stops'])} color stops; a color ramp holds at most "
                       f"{st.RAMP_STOPS}")
        if "markers" in lt:
            if lt["formation"] not in names:
                out.append(f"light {lt['name']!r}: markers refer to {lt['formation']!r}, which is not a formation")
            elif isinstance(lt["markers"], str):
                fparts = next(f for f in cfg["formations"] if f["name"] == lt["formation"]).get("parts", {})
                if lt["markers"] not in fparts:
                    out.append(f"light {lt['name']!r}: {lt['formation']!r} has no part {lt['markers']!r} "
                               f"(parts: {sorted(fparts)})")
            elif any(i < 0 or i >= n for i in lt["markers"]):
                out.append(f"light {lt['name']!r}: marker index out of range 0..{n - 1}")
    out += lk.problems(cfg)
    return out


def describe(cfg):
    """The parameters as rows to show the user, including what follows from
    them (spacing, speeds, how big the takeoff area is)."""
    d = derived(cfg)
    s, t, loc, land = cfg["safety"], cfg["takeoff"], cfg["location"], cfg["landing"]
    spec = spectators(cfg)
    sp_cfg = _spec(cfg)
    lo_r, hi_r = sp_cfg["width_ratio"]
    advice = []
    if spec:
        who = (f"front row {spec['front']:g} m from the origin on the {cfg['audience']} side, eyes at "
               f"{spec['eye'][2]:g} m; no drone within {spec['keep_out']:g} m of them; figures "
               f"{lo_r * 100:.0f}–{hi_r * 100:.0f}% as big as they are far"
               f"{', leaning to face them' if sp_cfg['tilt'] else ''}")
    elif cfg["audience"] == "above":
        who = ("seen from above (a camera drone): figures lie flat and read from the sky; no front row, so "
               "nothing is sized, leaned or kept away from people")
        advice.append("the show is set to be seen from above, so nothing checks how close drones come to people "
                      "on the ground. If spectators watch from the ground, set cfg['audience'] to their side "
                      "and cfg['spectators']['distance']")
    else:
        who = "distance not set: figures are not sized or leaned for the spectators"
        advice.append("ask how far from the show the spectators stand (front row to the show origin), "
                      "then set cfg['spectators']['distance'] (or sc.spectators_at for a GPS point) and "
                      "run sc.fit_to_spectators(cfg) for figures already placed")
    rows = [
        ["Drones", cfg["drones"]],
        ["Audience side", cfg["audience"]],
        ["Spectators", who],
        ["Safety distance", f"{s['distance']} m (formations spaced {d['formation_spacing']} m)"],
        ["Max speed", f"{s['max_velocity_xy']} m/s sideways, {s['max_velocity_up']} up, {s['max_velocity_down']} down"],
        ["Max acceleration", f"{s['max_acceleration']} m/s²"],
        ["Altitude", f"{s['min_nav_altitude']}–{s['max_altitude']} m"],
    ]
    try:
        spots = takeoff_positions(cfg)
        xs, ys = [p[0] for p in spots], [p[1] for p in spots]
        gap = fp.min_distance([(x, y, 0.0) for x, y in spots])["distance"] if len(spots) > 1 else 0
        if t["layout"] == "grid":
            r, c = (t["rows"], t["columns"]) if t["rows"] and t["columns"] else (None, None)
            shape = f"{r} x {c}" if r else "auto"
            what = (f"grid {shape}, {gap:.2f} m apart{', staggered' if t['stagger'] else ''}, "
                    f"centre {tuple(t['center'])}, turned {t.get('rotation_deg', t.get('heading_deg', 0.0))}°")
        else:
            what = f"{len(spots)} {'GPS' if t['layout'] == 'geo' else 'custom'} spots, closest {gap:.2f} m apart"
        rows.append(["Takeoff spots", what])
        rows.append(["Takeoff area", f"x {min(xs):.1f}..{max(xs):.1f} m, y {min(ys):.1f}..{max(ys):.1f} m "
                                     f"({max(xs) - min(xs):.0f} x {max(ys) - min(ys):.0f} m)"])
        mid = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2)
        if spec:
            rows.append(["Takeoff to spectators", f"closest spot {min(_front_distance(cfg, x, y) for x, y in spots):.1f} m "
                                                  f"from the front row (keep-out {spec['keep_out']:g} m)"])
        if math.hypot(*mid) > 10:
            rows.append(["Takeoff away from origin",
                         f"the takeoff area's middle is at ({mid[0]:.0f}, {mid[1]:.0f}) m, away from the "
                         "show origin; figures placed with sc.place(..., over='origin') fly over the "
                         "origin, over='takeoff' over the pads. Make sure that is what the user wants"])
        if gap and gap < d["formation_spacing"] - 1e-3:
            rows.append(["Takeoff in layers",
                         "spots closer than the formation spacing: takeoff and landing go in layers, "
                         "which makes them 3-4 times longer (48 drones on 3 m spots: 17 s takeoff "
                         "and 38 s landing instead of 5 s and 10 s)"])
        if gap and gap < s["distance"] - 1e-3:
            rows.append(["Takeoff spots close",
                         f"spots are {gap:.2f} m apart, under the {s['distance']} m safety distance. "
                         "Normal for a takeoff grid (Skybrush only checks above "
                         f"{s['min_nav_altitude']} m), but confirm the drones fit side by side"])
    except ValueError as e:
        rows.append(["Takeoff spots", f"PROBLEM: {e}"])
    rows += [
        ["Takeoff", f"to {t['altitude']} m at {d['takeoff_velocity']} m/s average"],
        ["Return / landing", f"hover at {land['rth_altitude']} m, {d['rth_velocity']} m/s, land at {d['land_velocity']} m/s"],
    ]
    if loc["latitude"] is not None:
        rows.append(["Show origin", f"{loc['latitude']:.6f}, {loc['longitude']:.6f}; +X points "
                                    f"{loc['heading_deg']}° from North; {loc['show_type'].lower()}"])
    else:
        rows.append(["Show origin", f"not set (placed on site in Skybrush Live); {loc['show_type'].lower()}"])
    for f in cfg["formations"]:
        pts = _cloud(f)
        if pts:
            span = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
            spin = ""
            if f.get("spin_deg_s"):
                spin = (f", spinning {f['spin_deg_s']:g}°/s ({f.get('spin_axis', 'vertical')}, "
                        f"max {max_spin(cfg, f)}°/s)")
            if f.get("track"):
                pk = _peaks(f["track"], f.get("track_fps", cfg["fps"]))
                src = f.get("source", {})
                spin = (f", animated ({len(f['track'])} frames"
                        f"{', playing at ' + format(src['speed'], 'g') + ' x' if 'speed' in src else ''}; "
                        f"up to {pk['velocity_xy']:.1f} m/s sideways, {pk['velocity_up']:.1f} up, "
                        f"{pk['velocity_down']:.1f} down, {pk['acceleration']:.1f} m/s²; closest "
                        f"{_min_spacing(f):.2f} m)")
            if f.get("relief"):
                u_ = _TOWARD.get(cfg["audience"], (1.0, 0.0))
                deep = [p[0] * u_[0] + p[1] * u_[1] for p in pts]
                spin += f", 2.5D ({max(deep) - min(deep):.0f} m deep, the front of {', '.join(f['relief']['objects'])})"
                if f.get("spin_deg_s") and f.get("spin_axis", "vertical") == "vertical":
                    advice.append(f"{f['name']} is 2.5D (drones on its front only) but turns about the vertical: "
                                  "it shows its hollow back half-way round. spin_axis='facing' turns it like a "
                                  "wheel and keeps the front to the spectators")
            if f.get("color_track"):
                ct = f["color_track"]
                spin += (", its own colors" + (f" changing over {len(ct) / cfg['fps']:.0f} s" if len(ct) > 1 else "")
                         + f" (light '{f['name']} colors')")
            seen = ""
            size = f"{max(span[0], span[1]):.0f} m wide"
            if spec:
                width, height, _c, dist = _figure_size(cfg, pts)
                big, side = max(width, height), "wide" if width >= height else "tall"
                ratio = big / dist if dist > 0 else math.inf
                ln = _lean_of(cfg, f)
                size = f"{width:.0f} m wide, {height:.0f} m tall"
                seen = f", the larger {ratio * 100:.0f}% of its {dist:.0f} m from the spectators"
                if ln:
                    seen += f", seen {ln['ideal']:.0f}° up, leaning {ln['now']:.0f}°"
                    if sp_cfg["tilt"] and abs(ln["now"] - ln["ideal"]) > 3:
                        advice.append(f"{f['name']} leans {ln['now']:.0f}° but faces the spectators at "
                                      f"{ln['ideal']:.0f}°: sc.fit_to_spectators(cfg, ['{f['name']}'], size=False)")
                    if ln["ideal"] > 50:
                        advice.append(f"{f['name']} is seen {ln['ideal']:.0f}° up: necks hurt above ~45°; "
                                      "lower it or move the figures back (offset=-...)")
                if ratio < lo_r - 0.01:
                    advice.append(f"{f['name']} is {big:.0f} m {side}, only {ratio * 100:.0f}% of its "
                                  f"{dist:.0f} m from the spectators (aim {lo_r * 100:.0f}–{hi_r * 100:.0f}%): "
                                  f"sc.fit_to_spectators(cfg, ['{f['name']}']) enlarges it as far as the ceiling "
                                  "allows (and the ground, under a figure that spins), and says what held it back")
                elif ratio > hi_r + 0.01:
                    too = (f"{f['name']} is {big:.0f} m {side}, {ratio * 100:.0f}% of its {dist:.0f} m from the "
                           f"spectators (aim {lo_r * 100:.0f}–{hi_r * 100:.0f}%): too big to take in at once. ")
                    loose = _min_spacing(f) / d["formation_spacing"] if len(f["points"]) > 1 else 1.0
                    if loose > 1.02:
                        advice.append(too + f"sc.fit_to_spectators(cfg, ['{f['name']}']) shrinks it (its points "
                                            f"are {loose:.2f} x the formation spacing apart)")
                    elif f.get("track"):
                        advice.append(too + "Its drones already come as close as the formation spacing during "
                                      "the motion, so the ways out are: a show with fewer drones (then make it again "
                                      f"from the same source), a calmer clip, or moving it {math.ceil(big / hi_r - dist)} m or more "
                                      "further back (offset=)")
                    else:
                        mid_r = (lo_r + hi_r) / 2
                        advice.append(
                            too + "Its points are already at the formation spacing, so the ways out are: put "
                            f"fewer drones on it (about {max(1, int(len(f['points']) * mid_r / ratio))} for an outline) and "
                            "the rest in a second element (fp.stack, fp.beside) or under it as unlit spares "
                            "(fp.underline(..., parts=True), lights with markers=); fill it instead of outlining "
                            f"it (fp.place_filled, fp.outline_and_fill); move it {math.ceil(big / hi_r - dist)} m "
                            "or more further back (offset=); or ask whether the spectators can stand further away")
            rows.append([f"Formation {f['name']}", f"{len(f['points'])} drones, {size}{seen}, "
                                                   f"{min(p[2] for p in pts):.0f}–{max(p[2] for p in pts):.0f} m up, "
                                                   f"held {f['hold_s']:g} s{spin}"])
    for lt in cfg["lights"]:
        rows.append([f"Light {lt['name']}", f"on {lt['attach_to']}"])
    for lk_ in cfg.get("looks") or []:
        part = f", part {lk_['markers']}" if isinstance(lk_.get("markers"), str) else (
            f", {len(lk_['markers'])} drones" if "markers" in lk_ else "")
        rows.append([f"Look {lk_['name']}", f"on {lk_['attach_to']}{part}: " +
                     " + ".join(lk.describe_layer(L) for L in lk_["layers"])])
    advice += _unlit_advice(cfg)
    return {"parameters": rows, "problems": problems(cfg), "advice": advice}


def _unlit_advice(cfg):
    """Parts of the show nothing colors: figures held in the base color, flights
    flown dark."""
    names = [f["name"] for f in cfg["formations"]]
    if not names:
        return []
    lit = {x["attach_to"] for x in cfg["lights"]} | {x["attach_to"] for x in cfg.get("looks") or []}
    out = []
    plain = [f["name"] for f in cfg["formations"] if f["name"] not in lit and not f.get("color_track")]
    if plain:
        out.append(f"no look on {', '.join(plain)}: a figure held in one still color is the most common reason a "
                   "show feels dull. Give each a look with something moving in it (lk.recipe(...); "
                   "references/looks.md)")
    if max(cfg.get("base_color") or [0.0]) < 0.02:
        order = ["Takeoff"] + names
        dark = [f"{a} -> {b}" for a, b in zip(order, order[1:]) if f"{a} -> {b}" not in lit]
        if "Return to home" not in lit and f"{names[-1]} -> Return to home" not in lit:
            dark.append("Return to home")
        dark += [p for p in ("Takeoff", "Landing") if p not in lit]
        if dark:
            out.append(f"these parts fly dark: {', '.join(dark)}. A look on each (lk.trail('comet'), the next "
                       "figure's palette, a warm white for the landing) keeps the show going between figures")
    return out


def compare(old, new):
    """Rows of the parameter sheet that differ between two sets of parameters:
    what to show the user before a rebuild. With them, the new set's problems
    and advice; "new_advice" is the advice the change brought."""
    a, b = describe(old), describe(new)

    def keyed(rows):          # two rows may carry the same name (two lights called "Heart")
        out, seen = {}, {}
        for k, v in rows:
            seen[k] = seen.get(k, 0) + 1
            out[k if seen[k] == 1 else f"{k} ({seen[k]})"] = v
        return out

    ra, rb = keyed(a["parameters"]), keyed(b["parameters"])
    rows = [[k, ra.get(k, "-"), rb.get(k, "-")] for k in dict.fromkeys(list(ra) + list(rb)) if ra.get(k) != rb.get(k)]
    return {"changed": rows, "problems": b["problems"], "advice": b["advice"],
            "new_advice": [x for x in b["advice"] if x not in a["advice"]]}


# ------------------------------------------------------------------------- build


def _spin(coll, f, entry, fps, audience):
    """Keyframe the markers of a formation so the figure turns while it is held.
    Speed ramps up and down over spin_ramp_s (trapezoid), keyed on every frame
    with linear interpolation."""
    import numpy as np
    from mathutils import Matrix, Vector

    pts = [Vector(p) for p in f["points"]]
    c, a = _spin_axis(f, audience)
    centre, axis = Vector(c), Vector(a)
    w = math.radians(f["spin_deg_s"])
    T = (entry.duration - 1) / fps          # last keyed frame is frame_start + duration - 1
    r = min(f.get("spin_ramp_s", 3.0), T / 2)

    def angle(t):          # integral of a trapezoid speed profile
        if r <= 0:
            return w * t
        if t < r:
            return w * t * t / (2 * r)
        if t > T - r:
            u = T - t
            return w * (T - r) - w * u * u / (2 * r)
        return w * (t - r / 2)

    markers = sorted(coll.objects, key=lambda o: o.name)
    # match markers to points by position (create order may differ from point order)
    by_point = []
    for p in pts:
        m = min(markers, key=lambda o: (o.matrix_world.translation - p).length)
        by_point.append((m, p))
    P0 = np.array([tuple(p) for _m, p in by_point], dtype=float)
    c0 = np.array(tuple(centre), dtype=float)
    track = np.empty((entry.duration, len(P0), 3))
    for k in range(entry.duration):
        rot = np.array(Matrix.Rotation(angle(k / fps), 3, axis))
        track[k] = c0 + (P0 - c0) @ rot.T
    _key_track([m for m, _p in by_point], entry.frame_start, track)


def _animate(coll, f, entry, fps):
    """Keyframe the markers of an animated formation along its track, one key
    per frame with linear interpolation. A track made at another frame rate is
    resampled; past its end the figure keeps its last pose."""
    import numpy as np
    from mathutils import Vector

    track = np.asarray(f["track"], dtype=float)
    tfps = f.get("track_fps", fps)
    if tfps != fps:
        T = (len(track) - 1) / tfps
        times = [min(k / fps, T) for k in range(int(math.ceil(T * fps - 1e-9)) + 1)]
        track = _resample(track, tfps, times)
    markers = sorted(coll.objects, key=lambda o: o.name)
    by_point = []                     # match markers to points by position (create order may differ)
    for p in track[0]:
        v = Vector(p)
        by_point.append(min(markers, key=lambda o: (o.matrix_world.translation - v).length))
    _key_track(by_point, entry.frame_start, track[:min(len(track), entry.duration)])


def _key_track(markers, frame_start, track):
    """Keyframe markers[i] at track[k][i] on frame frame_start + k, straight
    lines between keys, written a whole curve at once (inserting a key at a
    time takes minutes for a hundred drones over a few thousand frames)."""
    import numpy as np
    from mathutils import Vector

    track = np.asarray(track, dtype=float)
    K = len(track)
    co = np.empty(2 * K, dtype=np.float32)
    co[0::2] = frame_start + np.arange(K)
    for i, m in enumerate(markers):
        m.animation_data_clear()
        m.location = Vector(track[0, i])
        m.keyframe_insert("location", frame=frame_start)
        curves = {fc.array_index: fc for fc in _fcurves(m.animation_data.action) if fc.data_path == "location"}
        for axis in range(3):
            fc = curves[axis]
            keys = fc.keyframe_points
            keys.add(K - len(keys))
            co[1::2] = track[:, i, axis]
            keys.foreach_set("co", co)
            keys.foreach_set("handle_left", co)
            keys.foreach_set("handle_right", co)
            keys.foreach_set("interpolation", np.ones(K, dtype=np.int32))      # 1 = LINEAR
            fc.update()


COLOR_LEAD_S = 2.0      # a figure's own colors come on this long before its hold, while the drones arrive


def _color_light(f, fps):
    """The light effect that plays a formation's own colors (f["color_track"]):
    an IMAGE effect over its hold, one pixel row per drone (INDEXED_BY_DRONES)
    and one column per frame (TEMPORAL). Skybrush picks pixels without
    interpolation, at int(size x fraction), so rows and columns are written
    where those fractions land."""
    import numpy as np

    scene = bpy.context.scene
    name = f["name"]
    effect = st.light_effect(f"{name} colors", name, [(0.0, (1.0, 1.0, 1.0))], fade_s=1.0, lead_s=COLOR_LEAD_S)
    effect.type = "IMAGE"
    effect.output = "TEMPORAL"
    effect.output_y = "INDEXED_BY_DRONES"
    drones = st.drones()
    N, D = len(drones), effect.duration
    C = np.asarray(f["color_track"], dtype=np.float32)            # frames x points x 4
    entry = scene.skybrush.storyboard.entries[name]
    lead = entry.frame_start - effect.frame_start
    # which point each drone stands on: where they are one frame into the hold
    pts = np.asarray(f["track"][1] if f.get("track") and len(f["track"]) > 1 else f["points"], dtype=float)
    now = scene.frame_current
    scene.frame_set(entry.frame_start + 1)
    pos = np.array([d.matrix_world.translation[:] for d in drones], dtype=float)
    scene.frame_set(now)
    point_of = np.linalg.norm(pos[:, None] - pts[None], axis=2).argmin(axis=1)
    rows = np.clip((N * np.linspace(0.0, 1.0, num=N).astype(np.float32)).astype(int), 0, N - 1)
    fr = np.arange(D)
    cols = np.clip((D * (fr / max(D - 1, 1)).astype(np.float32)).astype(int), 0, D - 1)
    hold_index = np.clip(fr - lead, 0, len(C) - 1)
    img = np.zeros((N, D, 4), dtype=np.float32)
    img[rows[:, None], cols[None, :]] = C[hold_index[None, :], point_of[:, None]]
    image = bpy.data.images.get(f"{name} colors")
    if image is not None and (tuple(image.size) != (D, N) or len(image.pixels) != D * N * 4):
        bpy.data.images.remove(image)          # another size: a new one (scale() keeps the old buffer)
        image = None
    if image is None:
        image = bpy.data.images.new(f"{name} colors", D, N, alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Linear Rec.709"
    image.pixels.foreach_set(img.ravel())
    image.update()
    effect.color_image = image
    return effect


def _fcurves(action):
    """F-curves of an action, on old and new (layered) Blender actions."""
    if hasattr(action, "fcurves") and len(getattr(action, "fcurves", [])):
        return list(action.fcurves)
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out += list(bag.fcurves)
    return out


def _drones_on_markers(formation_name, markers, cfg):
    """The drones standing on these markers of a formation once it is formed."""
    if isinstance(markers, str):
        markers = next(f for f in cfg["formations"] if f["name"] == formation_name)["parts"][markers]
    scene = bpy.context.scene
    entry = scene.skybrush.storyboard.entries[formation_name]
    pts = next(f["points"] for f in cfg["formations"] if f["name"] == formation_name)
    current = scene.frame_current
    scene.frame_set(entry.frame_start + 1)
    drones = st.drones()
    pos = [d.matrix_world.translation.copy() for d in drones]
    scene.frame_set(current)
    out = []
    for i in markers:
        p = pts[i]
        j = min(range(len(drones)), key=lambda k: (pos[k] - type(pos[k])(p)).length)
        out.append(drones[j])
    return out


def build_show(cfg, replace=False):
    """Build the whole show from the parameters, in the current scene:
    takeoff spots, takeoff, every formation, transitions, return to home,
    landing, base color, lights, then the safety check.

    replace=True first removes the show already in the file (all of it; see
    show_tools.remove_show), which is how a changed parameter is applied.
    Raises if the parameters have problems (see problems()) or a step fails.
    While it builds, the parameters are kept as the draft; they become the
    built ones (load()) only when every step has run. So after a failed step:
    cfg = load_draft(), fix the cause, build_show(cfg, replace=True).
    Returns the storyboard, the safety check and anything worth telling the user."""
    issues = problems(cfg)
    if issues:
        raise ValueError("fix these first: " + "; ".join(issues))
    scene = bpy.context.scene
    if st.preflight().get("drones") or len(scene.skybrush.storyboard.entries):
        if not replace:
            raise RuntimeError("a show already exists; pass replace=True to rebuild it (deletes it first)")
        st.remove_show()
    cfg = copy.deepcopy(cfg)
    save_draft(cfg)
    if scene.get(KEY) is not None:
        del scene[KEY]
    try:
        climb = _build(cfg)
    except Exception as e:
        first = str(e.args[0]) if e.args else type(e).__name__
        e.args = (first + " | The build stopped here and left part of a show in the scene. The parameters are "
                  "kept: cfg = sc.load_draft(), fix the cause, then sc.build_show(cfg, replace=True).",) + e.args[1:]
        raise
    save(cfg)
    for s in bpy.data.scenes:           # one show per file: a draft in any scene is now out of date
        if KEY + "_draft" in s.keys():
            del s[KEY + "_draft"]

    safe = cfg["safety"]["distance"]
    spec = spectators(cfg)
    check = check_show.check_show(spectators=spec)
    summary = check_show.storyboard_summary()
    notes = []
    if spec:
        w_sp = check["worst"].get("min_spectator_distance", {})
        notes.append(f"closest any drone gets to the spectators: {w_sp.get('value')} m ({w_sp.get('where')}), "
                     f"keep-out {spec['keep_out']:g} m")
    elif cfg["audience"] == "above":
        notes.append("built to be seen from above: figures lie flat, and nothing checks how close drones come "
                     "to people on the ground")
    else:
        notes.append("the spectators' distance is not set, so figures are not sized or leaned for them and "
                     "nothing checks how close drones come to them")
    if climb != safe:
        notes.append("takeoff spots are closer than the formation spacing, so takeoff and landing go in layers")
    if not check["ok"]:
        notes.append("the safety check found problems: see check.violations and SKILL.md's table of fixes")
    if cfg.get("looks"):
        notes.append(f"export with light_output_fps={lk.light_fps(cfg)} to keep the looks' changes "
                     "(lk.light_fps(cfg))")
    lim = check["limits"]
    w = check["worst"]
    near = []
    for key, limit_key, bigger_is_worse in (
            ("min_distance", "min_distance", False), ("max_altitude", "max_altitude", True),
            ("max_velocity_xy", "max_velocity_xy", True), ("max_velocity_up", "max_velocity_up", True),
            ("max_velocity_down", "max_velocity_down", True), ("max_acceleration", "max_acceleration", True)):
        v, limit = w[key]["value"], lim[limit_key]
        if v is None or not limit:
            continue
        if (0.95 * limit <= v <= limit + 1e-3) if bigger_is_worse else (limit - 1e-3 <= v <= 1.05 * limit):
            near.append(f"{key} {v} against a limit of {limit} ({w[key]['where']})")
    if near:
        notes.append("within 5% of a limit: " + "; ".join(near) + ". Allowed, but tell the user. Skybrush "
                     "plans transitions right up to the limits; for headroom, lower the limits themselves "
                     "(e.g. 10% under what the drones can do) and rebuild.")
    return {"storyboard": summary, "check": {k: check[k] for k in ("ok", "worst", "violations", "notes")},
            "notes": notes}


def _build(cfg):
    """The build steps of build_show(), in the order they must run. Returns the
    spacing used for takeoff, return and landing."""
    apply(cfg)
    scene = bpy.context.scene
    ops = bpy.ops.skybrush
    sb = scene.skybrush.storyboard
    fps = scene.render.fps
    d = derived(cfg)

    # takeoff spots: Skybrush makes a grid, then every drone and the
    # "Takeoff grid" marker moves to its spot. Takeoff, return and landing all
    # start from where the drones stand at the first frame, so they follow.
    spots = takeoff_positions(cfg)
    n = cfg["drones"]
    rows, cols = _grid_shape(n)
    st.step("takeoff grid", lambda: ops.create_takeoff_grid(rows=rows, columns=cols, drones=n, spacing=3.0))
    from sbstudio.plugin.model.formation import ensure_formation_consists_of_points
    drones = st.drones()
    for drone, (x, y) in zip(drones, spots):
        drone.location = (x, y, 0.0)
    ensure_formation_consists_of_points(sb.entries[0].formation, [(x, y, 0.0) for x, y in spots])
    scene.frame_set(0)
    climb = climb_spacing(cfg)

    t = cfg["takeoff"]
    st.step("takeoff", lambda: ops.takeoff(start_frame=0, velocity=d["takeoff_velocity"], altitude=t["altitude"],
                                          use_custom_spacing=True, spacing=climb, altitude_shift=5))
    sb.entries["Takeoff"].transition_velocity_profile = "SMOOTH"

    for f in cfg["formations"]:
        fp.create_formation(f["name"], f["points"])
        st.step("append " + f["name"], lambda: ops.append_formation_to_storyboard())
        entry = sb.entries[-1]
        entry.duration = max(1, round(f["hold_s"] * fps))
        if f.get("track"):
            _animate(bpy.data.collections[f["name"]], f, entry, fps)
        elif f.get("spin_deg_s"):
            _spin(bpy.data.collections[f["name"]], f, entry, fps, cfg["audience"])

    st.step("transitions", lambda: ops.recalculate_transitions(scope="ALL"))
    land = cfg["landing"]
    st.step("return to home", lambda: ops.rth(start_frame=sb.frame_end, velocity=d["rth_velocity"],
                                              altitude=land["rth_altitude"], use_custom_spacing=True,
                                              spacing=climb, altitude_shift=5))
    st.step("land", lambda: ops.land(start_frame=sb.frame_end, velocity=d["land_velocity"],
                                     use_custom_spacing=True, spacing=climb))
    ops.update_frame_range_from_storyboard()
    ops.update_time_markers_from_storyboard()

    if cfg.get("base_color") is not None:
        st.base_color(tuple(cfg["base_color"]))
    for f in cfg["formations"]:
        if f.get("color_track"):
            _color_light(f, fps)
    for lt in cfg["lights"]:
        opts = {k: v for k, v in lt.items() if k not in ("name", "attach_to", "stops", "markers", "formation")}
        if "markers" in lt:
            opts["drones"] = _drones_on_markers(lt["formation"], lt["markers"], cfg)
        st.light_effect(lt["name"], lt["attach_to"], [(p, tuple(c)) for p, c in lt["stops"]], **opts)
    lk.bake(cfg)
    return climb
