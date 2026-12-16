"""Read a .skyc back and check the flight it describes: closest pair, speeds,
acceleration, altitude, and that every light program decodes.

    python check_skyc.py show.skyc [time step in seconds, default 0.25]

Vibecoded and untested like the server: a rough sanity check for test files, not a
safety validation. Passing it says nothing about whether a show is safe to fly.
"""
import base64
import json
import math
import sys
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import skybrush_local_server as L

if len(sys.argv) < 2:
    sys.exit(__doc__)
path = sys.argv[1]
dt = float(sys.argv[2]) if len(sys.argv) > 2 else 0.25
z = zipfile.ZipFile(path)
show = json.loads(z.read("show.json"))
drones = show["swarm"]["drones"]


def ref(obj):
    return json.loads(z.read(obj["$ref"][2:].rstrip("#")))


def decode_lights(b):
    i, t, n = 0, 0, 0
    while i < len(b):
        op = b[i]
        i += 1
        if op == 0:
            break
        size = {1: 0, 2: 0, 3: 0, 4: 3, 5: 1, 6: 0, 7: 0, 8: 3, 9: 1, 10: 0, 11: 0}[op]
        i += size
        if op != 1:
            d, s = 0, 0
            while True:
                x = b[i]
                i += 1
                d |= (x & 0x7F) << s
                s += 7
                if not x & 0x80:
                    break
            t += d
        n += 1
    return n, t / L.LIGHT_HZ


trajs, light_info = [], []
for d in drones:
    tj = ref(d["settings"]["trajectory"])
    t0 = tj.get("takeoffTime", 0.0)
    trajs.append([(p[0] + t0, p[1], p[2]) for p in tj["points"]])
    light_info.append(decode_lights(base64.b64decode(ref(d["settings"]["lights"])["data"])))
end = max(t[-1][0] for t in trajs)
steps = int(end / dt)
prev = prev_v = None
worst = {"min_dist": (1e9, None), "vxy": 0, "up": 0, "down": 0, "acc": 0, "zmax": 0}
for k in range(steps + 1):
    t = k * dt
    P = [L.eval_fitted(tr, t) for tr in trajs]
    worst["zmax"] = max(worst["zmax"], max(p[2] for p in P))
    air = [i for i, p in enumerate(P) if p[2] > 2.5]          # above the minimum navigation altitude
    for a in range(len(air)):
        pa = P[air[a]]
        for b in air[a + 1:]:
            d = math.dist(pa, P[b])
            if d < worst["min_dist"][0]:
                worst["min_dist"] = (d, round(t, 2))
    if prev is not None:
        V = [[(p[i] - q[i]) / dt for i in range(3)] for p, q in zip(P, prev)]
        worst["vxy"] = max(worst["vxy"], max(math.hypot(v[0], v[1]) for v in V))
        worst["up"] = max(worst["up"], max(v[2] for v in V))
        worst["down"] = max(worst["down"], max(-v[2] for v in V))
        if prev_v is not None:
            worst["acc"] = max(worst["acc"], max(math.dist(a, b) / dt for a, b in zip(V, prev_v)))
        prev_v = V
    prev = P
print(f"{len(drones)} drones, {end:.1f} s, title {show['meta'].get('title')!r}, "
      f"segments {show['meta'].get('segments')}")
print("validation", show["settings"].get("validation"))
print({k: (round(v[0], 3), v[1]) if isinstance(v, tuple) else round(v, 2) for k, v in worst.items()})
lens = [x[1] for x in light_info]
print(f"light programs: {min(x[0] for x in light_info)}..{max(x[0] for x in light_info)} instructions, "
      f"length {min(lens):.2f}..{max(lens):.2f} s")
