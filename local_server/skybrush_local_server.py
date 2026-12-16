"""An unofficial local stand-in for the Skybrush Studio server, for testing shows in Blender.

!!! WARNING: VIBECODED, UNTESTED, FOR TESTING ONLY. NEVER USE IT FOR REAL DRONES. !!!

This file was written by an AI coding assistant in a single session and has not been
reviewed, audited or properly tested. It is not the official Skybrush planner or
validator and has nothing to do with the Skybrush team. Its plans and exports may be
wrong in ways nobody has noticed. Use what it produces only to preview a show on a
screen (Skybrush Viewer, Skybrush Live's simulator). Never upload it to drones, never
fly it, never use it for a live show. See README.md.

It answers the requests the Skybrush Studio for Blender add-on sends, without a drone
limit:
- queries/version, queries/limits
- operations/match-points       which drone flies to which point (Hungarian method)
- operations/plan-transition    how long a transition takes under the speed limits
- operations/plan-takeoff, operations/decompose, operations/plan-landing
- operations/render             .skyc and CSV export
PRO features (smart return to home, validation PDF and the other export formats) are
not offered.

Pure standard library (Python 3.10+). Run:
    python skybrush_local_server.py [--port 8765]
and point the add-on at http://localhost:8765 (Preferences -> Add-ons -> Skybrush
Studio -> server, "Advanced" mode), or call it from Python with
SkybrushStudioAPI(url="http://127.0.0.1:8765").
"""
from __future__ import annotations

import argparse
import base64
import gzip
import io
import json
import math
import struct
import sys
import time
import traceback
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "2.43.0+local-test"
LIGHT_HZ = 50                  # ledctrl bytecode counts durations in 20 ms ticks
FIT_TOLERANCE = 0.05           # metres a fitted trajectory may leave the sampled path
SMOOTH_PEAK_SPEED = 1.5        # peak / average speed of a smoothstep transition
SMOOTH_PEAK_ACC = 6.0          # its peak acceleration is 6 * distance / duration^2


class ApiError(Exception):
    """Answered with HTTP 400 and {"detail": message}; the add-on shows the message."""


# ======================================================================== matching

def hungarian(cost):
    """Minimum-cost assignment for a rectangular cost matrix with rows <= columns:
    assign[row] = column."""
    n, m = len(cost), len(cost[0]) if cost else 0
    if n > m:
        raise ValueError("more rows than columns")
    INF = float("inf")
    u, v = [0.0] * (n + 1), [0.0] * (m + 1)
    p, way = [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, 0
            row = cost[i0 - 1]
            ui0 = u[i0]
            for j in range(1, m + 1):
                if not used[j]:
                    cur = row[j - 1] - ui0 - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    assign = [None] * n
    for j in range(1, m + 1):
        if p[j]:
            assign[p[j] - 1] = j - 1
    return assign


def _sq(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def match(source, target):
    """mapping[target index] = source index, or None for a target no drone takes.
    Minimises the sum of squared distances, which keeps straight-line transitions on a
    common time profile apart."""
    if not source or not target:
        return [None] * len(target)
    if len(source) <= len(target):
        to_target = hungarian([[_sq(a, b) for b in target] for a in source])
        mapping = [None] * len(target)
        for s, t in enumerate(to_target):
            if t is not None:
                mapping[t] = s
        return mapping
    return hungarian([[_sq(a, b) for a in source] for b in target])


def clearance(source, target, mapping):
    """Closest approach of any two drones when every drone flies a straight line from
    its source to its target on the same time profile."""
    pairs = [(source[s], target[t]) for t, s in enumerate(mapping) if s is not None]
    best = math.inf
    for i in range(len(pairs)):
        a0, a1 = pairs[i]
        for j in range(i + 1, len(pairs)):
            b0, b1 = pairs[j]
            d0 = [a0[k] - b0[k] for k in range(3)]
            dd = [(a1[k] - b1[k]) - d0[k] for k in range(3)]
            den = sum(x * x for x in dd)
            u = 0.0 if den == 0 else max(0.0, min(1.0, -sum(d0[k] * dd[k] for k in range(3)) / den))
            best = min(best, math.sqrt(sum((d0[k] + u * dd[k]) ** 2 for k in range(3))))
    return None if best == math.inf else best


def travel_time(a, b, vxy, vz_down, vz_up, acc):
    """Shortest smoothstep straight-line flight from a to b within the limits."""
    dxy = math.hypot(b[0] - a[0], b[1] - a[1])
    dz = b[2] - a[2]
    d = math.dist(a, b)
    if d == 0:
        return 0.0
    return max(SMOOTH_PEAK_SPEED * dxy / vxy,
               SMOOTH_PEAK_SPEED * (dz / vz_up if dz > 0 else -dz / vz_down),
               math.sqrt(SMOOTH_PEAK_ACC * d / acc))


def decompose(points, min_distance, order=None):
    """Greedy split into groups whose members are at least min_distance apart (in the
    horizontal plane), taking the points in the given order: group[i] for every point."""
    groups, members = {}, []
    for i in (range(len(points)) if order is None else order):
        p = points[i]
        for g, ms in enumerate(members):
            if all(math.hypot(p[0] - q[0], p[1] - q[1]) >= min_distance for q in ms):
                ms.append(p)
                groups[i] = g
                break
        else:
            members.append([p])
            groups[i] = len(members) - 1
    return [groups[i] for i in range(len(points))]


# ======================================================================== planning endpoints

def _points(body, key):
    pts = body.get(key)
    if not isinstance(pts, list):
        raise ApiError(f"'{key}' must be a list of points")
    try:
        return [tuple(float(c) for c in p[:3]) for p in pts]
    except Exception:
        raise ApiError(f"'{key}' must be a list of [x, y, z] points") from None


def op_match_points(body):
    source, target = _points(body, "source"), _points(body, "target")
    mapping = match(source, target)
    return {"version": 1, "mapping": mapping, "clearance": clearance(source, target, mapping)}


def op_plan_transition(body):
    source, target = _points(body, "source"), _points(body, "target")
    vxy = float(body["max_velocity_xy"])
    vz = float(body["max_velocity_z"])
    vz_up = float(body.get("max_velocity_z_up") or vz)
    acc = float(body["max_acceleration"])
    mapping = match(source, target)
    durations = [0.0 if s is None else round(travel_time(source[s], target[t], vxy, vz, vz_up, acc), 3)
                 for t, s in enumerate(mapping)]
    return {"version": 1, "start_times": [0.0] * len(target), "durations": durations,
            "mapping": mapping, "clearance": clearance(source, target, mapping)}


def op_plan_takeoff(body):
    return {"version": 1, "groups": decompose(_points(body, "points"), float(body["min_distance"]))}


def op_plan_landing(body):
    """Drones descend straight down; lower ones land first. A drone reaches the last
    min_distance metres above the ground only after every neighbour closer than
    min_distance that landed before it is down and has spun its motors down."""
    points = _points(body, "points")
    velocity = float(body["velocity"])
    target_alt = float(body.get("target_altitude", 0.0))
    spindown = float(body.get("spindown_time", 5.0))
    min_distance = float(body["min_distance"])
    groups = decompose(points, min_distance, sorted(range(len(points)), key=lambda i: (points[i][2], i)))
    durations = [max(0.0, p[2] - target_alt) / velocity for p in points]
    gap = spindown + min_distance / velocity
    landed_at = {}
    for i in sorted(range(len(points)), key=lambda i: (points[i][2], groups[i], i)):
        p = points[i]
        land = durations[i]
        for j, t in landed_at.items():
            if math.hypot(p[0] - points[j][0], p[1] - points[j][1]) < min_distance:
                land = max(land, t + gap)
        landed_at[i] = land
    return {"version": 1,
            "start_times": [round(landed_at[i] - durations[i], 3) for i in range(len(points))],
            "durations": [round(d, 3) for d in durations]}


# ======================================================================== trajectories

def decode_trajectory(traj):
    """[(t, (x, y, z)), ...] from the add-on's trajectory (versions 0, 1 and 2)."""
    version = traj.get("version", 0)
    if version == 2:
        raw = base64.b64decode(traj["points"])
        vals = struct.unpack(f"<{len(raw) // 4}f", raw)
        return [(vals[i], (vals[i + 1], vals[i + 2], vals[i + 3])) for i in range(0, len(vals), 4)]
    if version == 0:
        return [(p[0], tuple(p[1:4])) for p in traj["points"]]
    if version == 1:
        return [(p[0], tuple(p[1])) for p in traj["points"]]
    raise ApiError(f"unknown trajectory version {version}")


def _hermite_controls(p0, v0, p1, v1, dt):
    return ([p0[k] + v0[k] * dt / 3 for k in range(3)], [p1[k] - v1[k] * dt / 3 for k in range(3)])


def _bezier(ctrl, u):
    n = len(ctrl) - 1
    if n == 1:
        return [ctrl[0][k] + (ctrl[1][k] - ctrl[0][k]) * u for k in range(3)]
    w = 1 - u
    if n == 2:
        return [w * w * ctrl[0][k] + 2 * w * u * ctrl[1][k] + u * u * ctrl[2][k] for k in range(3)]
    return [w ** 3 * ctrl[0][k] + 3 * w * w * u * ctrl[1][k] + 3 * w * u * u * ctrl[2][k] + u ** 3 * ctrl[3][k]
            for k in range(3)]


def fit_trajectory(samples, tol=FIT_TOLERANCE):
    """Piecewise cubic Bezier through a subset of the samples, within tol of every sample
    and with continuous velocity. A sample run with no movement (the add-on keeps only
    its two ends) becomes a straight hold segment, entered and left at zero speed.
    Returns [(t, (x, y, z), [control points]), ...]."""
    n = len(samples)
    T = [s[0] for s in samples]
    P = [s[1] for s in samples]
    hold = [P[i] == P[i + 1] for i in range(n - 1)]       # segment i -> i+1 stands still
    V = []
    for i in range(n):
        if (i > 0 and hold[i - 1]) or (i < n - 1 and hold[i]) or i in (0, n - 1):
            V.append((0.0, 0.0, 0.0))
        else:
            h1, h2 = T[i] - T[i - 1], T[i + 1] - T[i]
            V.append(tuple(((P[i + 1][k] - P[i][k]) / h2 * h1 + (P[i][k] - P[i - 1][k]) / h1 * h2) / (h1 + h2)
                           for k in range(3)))

    def fits(i, j):
        dt = T[j] - T[i]
        c1, c2 = _hermite_controls(P[i], V[i], P[j], V[j], dt)
        ctrl = [P[i], c1, c2, P[j]]
        for m in range(i + 1, j):
            if math.dist(_bezier(ctrl, (T[m] - T[i]) / dt), P[m]) > tol:
                return False
        return True

    out = [(T[0], P[0], [])]
    i = 0
    while i < n - 1:
        if hold[i]:
            out.append((T[i + 1], P[i + 1], []))
            i += 1
            continue
        end = i + 1                                       # the moving run ends before a hold
        while end < n - 1 and not hold[end]:
            end += 1
        lo, step = i + 1, 1                               # gallop, then bisect the longest fit
        while lo + step <= end and fits(i, lo + step):
            lo += step
            step *= 2
        hi = min(lo + step, end + 1)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if fits(i, mid):
                lo = mid
            else:
                hi = mid
        j = lo
        c1, c2 = _hermite_controls(P[i], V[i], P[j], V[j], T[j] - T[i])
        out.append((T[j], P[j], [c1, c2]))
        i = j
    return out


def eval_fitted(points, t):
    """Position at time t on a fitted trajectory (times absolute)."""
    if t <= points[0][0]:
        return list(points[0][1])
    for (t0, p0, _), (t1, p1, ctrl) in zip(points, points[1:]):
        if t <= t1:
            u = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return _bezier([p0, *ctrl, p1], u)
    return list(points[-1][1])


# ======================================================================== lights

def _varuint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _ticks(t):
    return int(round(t * LIGHT_HZ))


def compile_lights(keyframes, t0=0.0):
    """ledctrl bytecode from the add-on's light keyframes [[t, [r, g, b], is_fade], ...]:
    is_fade on a keyframe means the color fades into it from the previous one."""
    prog = []                                             # [kind, color, ticks]
    cur = None
    prev_t = t0
    for k, (t, color, is_fade) in enumerate(keyframes):
        color = tuple(int(c) for c in color[:3])
        dt = max(0, _ticks(t) - _ticks(prev_t))
        if not prog:
            if dt:
                prog.append(["sleep", None, dt])
            prog.append(["set", color, 0])
            cur = color
        elif is_fade and color != cur:
            prog.append(["fade", color, dt])
            cur = color
        else:
            if prog[-1][0] in ("set", "sleep"):
                prog[-1][2] += dt
            else:
                prog.append(["sleep", None, dt])
            if color != cur:
                prog.append(["set", color, 0])
                cur = color
        prev_t = t
    out = bytearray()
    for kind, c, d in prog:
        if kind == "sleep":
            out += b"\x02" + _varuint(d)
            continue
        fade = kind == "fade"
        if c == (0, 0, 0):
            out += (b"\x0a" if fade else b"\x06") + _varuint(d)
        elif c == (255, 255, 255):
            out += (b"\x0b" if fade else b"\x07") + _varuint(d)
        elif c[0] == c[1] == c[2]:
            out += (b"\x09" if fade else b"\x05") + bytes([c[0]]) + _varuint(d)
        else:
            out += (b"\x08" if fade else b"\x04") + bytes(c) + _varuint(d)
    out += b"\x00"
    return bytes(out)


def light_color_at(keyframes, t):
    """The color the keyframes give at time t (fades interpolated, then rounded)."""
    if not keyframes or t < keyframes[0][0]:
        return (0, 0, 0)
    prev = keyframes[0]
    for kf in keyframes[1:]:
        if t < kf[0]:
            if kf[2] and kf[0] > prev[0]:
                f = (t - prev[0]) / (kf[0] - prev[0])
                return tuple(round(a + (b - a) * f) for a, b in zip(prev[1], kf[1]))
            return tuple(int(c) for c in prev[1][:3])
        prev = kf
    return tuple(int(c) for c in prev[1][:3])


# ======================================================================== render

def _r(x, nd=3):
    v = round(float(x), nd)
    return 0.0 if v == 0 else v


def _drones(data):
    drones = data.get("swarm", {}).get("drones", [])
    if not drones:
        raise ApiError("the show has no drones")
    out = []
    for d in drones:
        s = d.get("settings", {})
        samples = decode_trajectory(s["trajectory"])
        if not samples:
            raise ApiError(f"{s.get('name')}: empty trajectory")
        lights = (s.get("lights") or {}).get("data") or []
        out.append({"name": s.get("name") or f"Drone {len(out) + 1}", "samples": samples, "lights": lights,
                    "extra": {k: v for k, v in s.items() if k not in ("name", "trajectory", "lights")}})
    return out


def render_skyc(data):
    files = {}
    show_drones = []
    for d in _drones(data):
        fitted = fit_trajectory(d["samples"])
        t0, t1 = fitted[0][0], fitted[-1][0]
        traj = {"version": 1,
                "points": [[_r(t - t0), [_r(c) for c in p], [[_r(c) for c in q] for q in ctrl]]
                           for t, p, ctrl in fitted],
                "takeoffTime": _r(t0), "landingTime": _r(t1)}
        lights = {"version": 1, "data": base64.b64encode(compile_lights(d["lights"], t0)).decode("ascii")}
        base = f"drones/{d['name']}"
        files[f"{base}/trajectory.json"] = traj
        files[f"{base}/lights.json"] = lights
        first, last = fitted[0][1], fitted[-1][1]
        settings = {"trajectory": {"$ref": f"./{base}/trajectory.json#"},
                    "lights": {"$ref": f"./{base}/lights.json#"},
                    "home": [_r(c, 2) for c in first],
                    "landAt": [_r(last[0], 2), _r(last[1], 2), 0.0],
                    "name": d["name"]}
        settings.update(d["extra"])                       # pyro, yawControl: passed through as given
        show_drones.append({"type": "generic", "settings": settings})

    in_settings = data.get("settings", {})
    settings = {}
    cues = in_settings.get("cues")
    if cues and cues.get("items"):
        files["cues.json"] = {"version": cues.get("version", 1),
                              "items": [{"time": c["time"], "name": c["name"]} for c in cues["items"]]}
        settings["cues"] = {"$ref": "./cues.json"}
    if in_settings.get("validation"):
        settings["validation"] = in_settings["validation"]
    meta = {"id": uuid.uuid4().hex, **data.get("meta", {})}
    meta.setdefault("title", "Untitled show")
    show = {"version": 1, "settings": settings, "swarm": {"drones": show_drones},
            "environment": data.get("environment") or {"type": "outdoor"},
            "meta": meta, "media": data.get("media") or {}}

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("show.json", json.dumps(show, indent=2, ensure_ascii=False))
        for name, obj in files.items():
            z.writestr(name, json.dumps(obj, indent=2, ensure_ascii=False))
    return buf.getvalue()


def _num(x):
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def render_csv(data, params):
    fps = float((params or {}).get("fps", 4))
    if fps <= 0:
        raise ApiError("fps must be positive")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for d in _drones(data):
            fitted = fit_trajectory(d["samples"])
            t0, t1 = fitted[0][0], fitted[-1][0]
            rows = ["Time [msec],x [m],y [m],z [m],Red,Green,Blue"]
            k = 0
            while True:
                t = t0 + k / fps
                if t > t1 + 1e-9:
                    break
                p = eval_fitted(fitted, t)
                c = light_color_at(d["lights"], t)
                rows.append(f"{round(k * 1000 / fps)},{_num(p[0])},{_num(p[1])},{_num(p[2])},{c[0]},{c[1]},{c[2]}")
                k += 1
            z.writestr(f"{d['name']}.csv", "\r\n".join(rows) + "\r\n")
    return buf.getvalue()


def op_render(body):
    data = (body.get("input") or {}).get("data")
    if (body.get("input") or {}).get("format") != "json" or not isinstance(data, dict):
        raise ApiError("input must be a show in JSON format")
    out = body.get("output") or {}
    fmt = out.get("format")
    if fmt == "skyc":
        return render_skyc(data)
    if fmt == "csv":
        return render_csv(data, out.get("parameters"))
    raise ApiError(f"the local test server exports only .skyc and CSV, not {fmt!r}")


# ======================================================================== HTTP

GET_ROUTES = {
    "queries/version": lambda: {"version": VERSION},
    "queries/limits": lambda: {"num_drones": None, "features": [], "timeout": None},
}
POST_ROUTES = {
    "operations/match-points": op_match_points,
    "operations/plan-transition": op_plan_transition,
    "operations/plan-takeoff": op_plan_takeoff,
    "operations/decompose": op_plan_takeoff,
    "operations/plan-landing": op_plan_landing,
    "operations/render": op_render,
}


def _route(path, routes):
    path = path.split("?", 1)[0].rstrip("/")
    for key, fn in routes.items():
        if path == "/" + key or path.endswith("/" + key):
            return key, fn
    return None, None


class Handler(BaseHTTPRequestHandler):
    server_version = "SkybrushLocalTest/" + VERSION

    def _send(self, status, payload, content_type="application/json"):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        key, fn = _route(self.path, GET_ROUTES)
        if fn is None:
            return self._send(404, {"detail": f"no such endpoint: {self.path}"})
        self._send(200, fn())

    def do_POST(self):
        key, fn = _route(self.path, POST_ROUTES)
        if fn is None:
            return self._send(404 if not self.path.rstrip("/").endswith("multi-render") else 400,
                              {"detail": f"not supported by the local test server: {self.path}"})
        started = time.time()
        try:
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.headers.get("Content-Encoding", "").lower() == "gzip":
                raw = gzip.decompress(raw)
            body = json.loads(raw.decode("utf-8"))
            result = fn(body)
        except ApiError as ex:
            return self._send(400, {"detail": str(ex)})
        except (KeyError, ValueError, TypeError) as ex:
            traceback.print_exc()
            return self._send(400, {"detail": f"invalid request: {ex!r}"})
        except Exception as ex:
            traceback.print_exc()
            return self._send(500, {"detail": f"local test server error: {ex!r}"})
        if isinstance(result, bytes):
            self._send(200, result, "application/zip")
        else:
            self._send(200, result)
        sys.stderr.write(f"  {key}: {time.time() - started:.2f} s\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    # On Windows, address reuse lets a second server bind the same port silently.
    ThreadingHTTPServer.allow_reuse_address = sys.platform != "win32"
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("=" * 78 + "\n"
          "  WARNING: unofficial, vibecoded, untested Skybrush stand-in server.\n"
          "  FOR TESTING AND ON-SCREEN PREVIEW ONLY. NEVER fly anything it produces,\n"
          "  never upload its files to drones, never use it for a live show.\n"
          + "=" * 78, flush=True)
    print(f"Skybrush local test server {VERSION} on http://{args.host}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
