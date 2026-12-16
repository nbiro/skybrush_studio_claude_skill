"""Safety check for a Skybrush Studio drone show. Runs inside Blender.

    import sys
    sys.path.append(r"<this skill's folder>/scripts")
    import check_show
    result = check_show.check_show()          # a JSON-friendly dict

Why this exists: Skybrush's Safety Check panel draws its warnings into the 3D
viewport, where a script cannot read them, and its speed numbers only exist for
frames that were visited in order. This steps through the whole storyboard,
measures the same things on every frame (closest pair of drones, altitude,
horizontal / upward / downward speed, acceleration) and reports each problem by
storyboard segment, so you know which entry or transition to fix.

Limits come from the scene's Safety Check panel (scene.skybrush.safety_check)
unless you pass your own. A value within 0.001 of a limit is not a violation.
Yaw rate is not checked.

Also here: formation_spacing(), storyboard_summary().
"""

import math
import time

import bpy
import numpy as np
from mathutils import kdtree

_TOL = 1e-3


def _drone_collection(scene):
    """The collection Skybrush treats as the swarm: the Swarm panel's setting,
    falling back to the conventional name."""
    return scene.skybrush.settings.drone_collection or bpy.data.collections.get("Drones")


def _segments(scene):
    """[(first_frame, last_frame, label)] for entries and the transitions between
    them. An entry's last frame is frame_start + duration - 1."""
    entries = sorted(scene.skybrush.storyboard.entries, key=lambda e: e.frame_start)
    segs, prev = [], None
    for e in entries:
        first, last = e.frame_start, e.frame_start + e.duration - 1
        if prev is not None and first - prev[1] > 1:
            segs.append((prev[1] + 1, first - 1, f"{prev[2]} -> {e.name}"))
        segs.append((first, last, e.name))
        prev = (first, last, e.name)
    return segs


def _where(segs, frame):
    for first, last, label in segs:
        if first <= frame <= last:
            return label
    return "outside the storyboard"


def _closest_pair(points, indices):
    """(distance, (i, j), how many of `indices` have a neighbour closer than
    each one's nearest) using a KD-tree, so it stays fast for large swarms."""
    n = len(indices)
    if n < 2:
        return math.inf, None, []
    kd = kdtree.KDTree(n)
    for k, i in enumerate(indices):
        kd.insert(points[i], k)
    kd.balance()
    best, pair, nearest = math.inf, None, []
    for k, i in enumerate(indices):
        for _co, idx, dist in kd.find_n(points[i], 2):
            if idx != k:
                nearest.append(dist)
                if dist < best:
                    best, pair = dist, (i, indices[idx])
                break
    return best, pair, nearest


class _Tracker:
    """Collects one violation type, split by storyboard segment."""

    def __init__(self, bigger_is_worse=True):
        self.bigger = bigger_is_worse
        self.frames = 0
        self.max_drones = 0
        self.segments = {}

    def add(self, where, frame, step, value, who, drones):
        self.frames += 1
        self.max_drones = max(self.max_drones, drones)
        s = self.segments.get(where)
        if s is None:
            s = self.segments[where] = {
                "where": where, "first_frame": frame, "last_frame": frame, "frame_count": 0,
                "longest_run_frames": 0, "_run": 0, "_last": None,
                "worst_value": value, "worst_frame": frame, "who": who,
            }
        s["frame_count"] += 1
        s["_run"] = s["_run"] + 1 if s["_last"] == frame - step else 1
        s["_last"] = frame
        s["longest_run_frames"] = max(s["longest_run_frames"], s["_run"])
        s["last_frame"] = frame
        if (value > s["worst_value"]) if self.bigger else (value < s["worst_value"]):
            s["worst_value"], s["worst_frame"], s["who"] = value, frame, who

    def result(self):
        segs = []
        for s in self.segments.values():
            segs.append({k: (round(v, 3) if isinstance(v, float) else v)
                         for k, v in s.items() if not k.startswith("_")})
        return {"frame_count": self.frames, "max_drones_at_once": self.max_drones, "segments": segs}


def check_show(
    step=1,
    frame_start=None,
    frame_end=None,
    *,
    min_distance=None,
    max_altitude=None,
    max_velocity_xy=None,
    max_velocity_up=None,
    max_velocity_down=None,
    max_acceleration=None,
    min_nav_altitude=None,
    proximity_target=None,
    spectators=None,
):
    """Sample the show and report safety problems.

    spectators: {"toward": (ux, uy), "front": metres, "keep_out": metres}
        (show_config.spectators(cfg)) also checks that no drone comes closer
        than keep_out to the spectators' front row line, at any time.

    step: sample every `step` frames. Keep 1 for the final check; larger steps
        underestimate peak speed/acceleration and can miss short close passes.
    frame_start / frame_end: default to the whole storyboard.
    The keyword limits override the scene's Safety Check settings.
    proximity_target: "ABOVE_MIN_NAV_ALT" (default, like the panel) ignores
        drones below the minimum navigation altitude, e.g. sitting in the
        takeoff grid; "ALL" checks every drone.
    """
    scene = bpy.context.scene
    sk = scene.skybrush
    sc = sk.safety_check

    def pick(value, attr):
        return round(float(getattr(sc, attr)), 4) if value is None else float(value)

    lim = {
        "min_distance": pick(min_distance, "proximity_warning_threshold"),
        "max_altitude": pick(max_altitude, "altitude_warning_threshold"),
        "max_velocity_xy": pick(max_velocity_xy, "velocity_xy_warning_threshold"),
        "max_velocity_up": float(max_velocity_up) if max_velocity_up is not None else round(float(
            getattr(sc, "effective_velocity_z_threshold_up", sc.velocity_z_warning_threshold)), 4),
        "max_velocity_down": float(max_velocity_down) if max_velocity_down is not None else round(float(
            getattr(sc, "effective_velocity_z_threshold_down", sc.velocity_z_warning_threshold)), 4),
        "max_acceleration": pick(max_acceleration, "acceleration_warning_threshold"),
        "min_nav_altitude": pick(min_nav_altitude, "min_navigation_altitude"),
    }
    target = proximity_target or sc.proximity_warning_target

    coll = _drone_collection(scene)
    drones = list(coll.objects) if coll else []
    if not drones:
        return {"ok": False, "error": "No drones found. Create the takeoff grid first."}
    names = [d.name for d in drones]
    n = len(drones)

    segs = _segments(scene)
    if frame_start is None:
        frame_start = segs[0][0] if segs else scene.frame_start
    if frame_end is None:
        frame_end = segs[-1][1] if segs else scene.frame_end
    step = max(1, int(step))
    fps = scene.render.fps / scene.render.fps_base
    dt = step / fps

    worst = {
        "min_distance": [math.inf, None, None],
        "max_altitude": [-math.inf, None, None],
        "max_velocity_xy": [0.0, None, None],
        "max_velocity_up": [0.0, None, None],
        "max_velocity_down": [0.0, None, None],
        "max_acceleration": [0.0, None, None],
    }
    viol = {
        "proximity": _Tracker(bigger_is_worse=False),
        "altitude": _Tracker(),
        "velocity_xy": _Tracker(),
        "velocity_up": _Tracker(),
        "velocity_down": _Tracker(),
        "acceleration": _Tracker(),
        "horizontal_below_min_nav_altitude": _Tracker(),
        "spectator_keep_out": _Tracker(bigger_is_worse=False),
    }
    if spectators:
        lim["spectator_keep_out"] = float(spectators["keep_out"])
        worst["min_spectator_distance"] = [math.inf, None, None]
        toward = np.array([spectators["toward"][0], spectators["toward"][1]], dtype=float)
        front = float(spectators["front"])

    def peak(key, array, frame):
        i = int(array.argmax())
        value = float(array[i])
        if value > worst[key][0]:
            worst[key] = [value, frame, names[i]]
        return value, names[i]

    # Skybrush's own per-frame safety check and light effects are not needed to
    # read positions, and they make every frame change slower. Switch them off
    # while sampling and put them back afterwards.
    le = sk.light_effects
    saved = (sc.enabled, le.enabled, scene.frame_current)
    started = time.perf_counter()
    prev_pos = prev_vel = None
    try:
        sc.enabled = False
        le.enabled = False
        for frame in range(frame_start, frame_end + 1, step):
            scene.frame_set(frame)
            pos = np.array([d.matrix_world.translation[:] for d in drones], dtype=float)
            where = _where(segs, frame)

            # closest pair
            if target == "ALL":
                idx = list(range(n))
            else:
                idx = [i for i in range(n) if pos[i, 2] >= lim["min_nav_altitude"]]
            dist, pair, nearest = _closest_pair(pos, idx)
            if dist < worst["min_distance"][0]:
                worst["min_distance"] = [dist, frame, [names[pair[0]], names[pair[1]]]]
            if dist < lim["min_distance"] - _TOL:
                close = sum(1 for d in nearest if d < lim["min_distance"] - _TOL)
                viol["proximity"].add(where, frame, step, dist, [names[pair[0]], names[pair[1]]], close)

            if spectators:
                gap = front - pos[:, :2] @ toward
                i = int(gap.argmin())
                if gap[i] < worst["min_spectator_distance"][0]:
                    worst["min_spectator_distance"] = [float(gap[i]), frame, names[i]]
                if gap[i] < lim["spectator_keep_out"] - _TOL:
                    viol["spectator_keep_out"].add(where, frame, step, float(gap[i]), names[i],
                                                   int((gap < lim["spectator_keep_out"] - _TOL).sum()))

            # altitude
            alt, who = peak("max_altitude", pos[:, 2], frame)
            if alt > lim["max_altitude"] + _TOL:
                viol["altitude"].add(where, frame, step, alt, who, int((pos[:, 2] > lim["max_altitude"] + _TOL).sum()))

            if prev_pos is not None:
                vel = (pos - prev_pos) / dt
                vxy = np.hypot(vel[:, 0], vel[:, 1])
                for key, arr, limit in (
                    ("velocity_xy", vxy, lim["max_velocity_xy"]),
                    ("velocity_up", vel[:, 2], lim["max_velocity_up"]),
                    ("velocity_down", -vel[:, 2], lim["max_velocity_down"]),
                ):
                    value, who = peak("max_" + key, arr, frame)
                    if value > limit + _TOL:
                        viol[key].add(where, frame, step, value, who, int((arr > limit + _TOL).sum()))

                # same rule as the panel: any sideways motion below the minimum
                # navigation altitude
                low = (vxy > 1e-2) & (pos[:, 2] < lim["min_nav_altitude"])
                if low.any():
                    i = int(np.where(low, vxy, -1.0).argmax())
                    viol["horizontal_below_min_nav_altitude"].add(
                        where, frame, step, float(vxy[i]), names[i], int(low.sum()))

                if prev_vel is not None:
                    acc = np.linalg.norm(vel - prev_vel, axis=1) / dt
                    value, who = peak("max_acceleration", acc, frame)
                    if value > lim["max_acceleration"] + _TOL:
                        viol["acceleration"].add(where, frame, step, value, who,
                                                 int((acc > lim["max_acceleration"] + _TOL).sum()))
                prev_vel = vel
            prev_pos = pos
    finally:
        sc.enabled, le.enabled = saved[0], saved[1]
        scene.frame_set(saved[2])

    violations = {k: t.result() for k, t in viol.items() if t.frames}

    notes = []
    if step > 1:
        notes.append(f"Sampled every {step} frames: peaks are underestimated and short events can be "
                     "missed. Run with step=1 before calling the show safe.")
    acc = violations.get("acceleration")
    if acc and all(s["longest_run_frames"] <= 2 for s in acc["segments"]):
        w = max(acc["segments"], key=lambda s: s["worst_value"])
        notes.append(
            f"Acceleration: only spikes of 1-2 frames. The worst is a {w['worst_value'] * dt:.2f} m/s "
            f"jump in velocity at frame {w['worst_frame']} ({w['where']}). That is a kink where two "
            "velocity profiles meet (LINEAR or SMOOTH_FROM_* next to another), not sustained "
            "acceleration. Use SMOOTH on both sides to remove it.")
    if "proximity" in violations:
        notes.append(
            "Proximity in a transition does not depend on how long the transition lasts. "
            "Fix it with spacing: the planner keeps drones about 0.7 x the smallest spacing of the "
            "two formations apart.")

    def fmt(key):
        value, frame, who = worst[key]
        if value in (math.inf, -math.inf):
            return {"value": None, "frame": None, "who": None, "where": None}
        return {"value": round(value, 3), "frame": frame, "who": who, "where": _where(segs, frame)}

    return {
        "ok": not violations,
        "drones": n,
        "frames": [frame_start, frame_end],
        "step": step,
        "fps": fps,
        "seconds": round(time.perf_counter() - started, 1),
        "limits": lim,
        "proximity_target": target,
        "worst": {k: fmt(k) for k in worst},
        "violations": violations,
        "notes": notes,
    }


def formation_spacing(formation, frame=None):
    """Smallest distance between two markers of a formation (a collection or its
    name), and the marker count. The transition planner keeps drones roughly
    0.7 x this far apart, so compare it with safety distance / 0.7.
    Only objects are counted (empties or mesh origins), not vertex-group markers."""
    scene = bpy.context.scene
    coll = bpy.data.collections[formation] if isinstance(formation, str) else formation
    if frame is not None:
        scene.frame_set(frame)
    pts = [o.matrix_world.translation[:] for o in coll.objects]
    dist, pair, _ = _closest_pair(pts, list(range(len(pts))))
    return {
        "formation": coll.name,
        "markers": len(pts),
        "min_spacing": None if pair is None else round(dist, 3),
        "between": None if pair is None else [coll.objects[pair[0]].name, coll.objects[pair[1]].name],
    }


def storyboard_summary():
    """The storyboard as rows, for showing the user or checking your own work."""
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    rows = []
    for e in scene.skybrush.storyboard.entries:
        last = e.frame_start + e.duration - 1
        rows.append({
            "name": e.name,
            "start_frame": e.frame_start, "last_frame": last,
            "start_s": round(e.frame_start / fps, 2), "hold_s": round(e.duration / fps, 2),
            "purpose": e.purpose,
            "transition_in": f"{e.transition_type}/{e.transition_velocity_profile}/{e.transition_schedule}",
            "markers": len(e.formation.objects) if e.formation else None,
            "locked": e.is_locked,
        })
    # where the time goes: every hold and every flight between parts, in order
    breakdown = []
    for prev, cur in zip(rows, rows[1:]):
        if prev["last_frame"] > prev["start_frame"]:
            breakdown.append([f"{prev['name']} (held)", round((prev["last_frame"] + 1 - prev["start_frame"]) / fps, 1)])
        breakdown.append([f"{prev['name']} -> {cur['name']}", round((cur["start_frame"] - prev["last_frame"] - 1) / fps, 1)])
    return {"fps": fps, "entries": rows, "breakdown": breakdown,
            "total_s": round((rows[-1]["last_frame"] - rows[0]["start_frame"]) / fps, 1) if rows else 0,
            "how_to_read": "Takeoff grid = drones on the ground at the start; Takeoff = hovering at takeoff "
                           "altitude; Return to home = hovering over the landing spots; Landing = on the ground"}
