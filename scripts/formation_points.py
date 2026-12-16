"""Turn a shape into exactly N drone positions with a guaranteed minimum spacing.

    import sys
    sys.path.append(r"<this skill's folder>/scripts")
    import formation_points as fp

    pts, info = fp.place_on_outline(fp.heart(), n=64, spacing=4.3)   # 2D, metres
    points = fp.to_3d(pts, audience="+X", bottom=20)                 # world (x, y, z)
    fp.create_formation("Heart", points)                             # Skybrush formation

Why this exists: the drone count is fixed by the fleet and the spacing by the
safety distance, so the free variable is the SIZE of the figure. These functions
find the smallest size at which exactly N drones fit on a shape without any two
being closer than `spacing`, and tell you how big that is.

Shapes are 2D "paths": a list of polylines, each a list of (u, v) points, with u
to the viewer's right and v up. A polyline whose last point equals its first is
a closed loop. Units are arbitrary, because the result is rescaled.

  shapes     circle() polygon() star() heart() spiral() text()      (pure Python)
             font_text_paths() curve_paths() svg_paths()            (need Blender)
             silhouette_paths()  the outline of a 3D model seen from its front (needs Blender)
  placing    place_on_outline()  drones along the lines
             place_filled()      drones in a lattice inside closed outlines
             outline_and_fill()  a border of drones with a filled inside
             fit_cloud()         drones on any 3D point cloud (sphere(), mesh_surface(),
                                 front_surface())
  combining  stack() beside() combine() ring_around() underline()
  output     to_3d() place_3d() min_distance() create_formation()
  animation  animation_tracks() pick_tracks() track_min_distance() track_colors()
             front_tracks() surface_colors()     (the 2.5D surface of an animation)
             (need Blender; sc.animated_formation puts them together)
"""

import bisect
import math
import unicodedata

# --------------------------------------------------------------------------- shapes


def circle(segments=360):
    return [[(math.cos(2 * math.pi * i / segments), math.sin(2 * math.pi * i / segments))
             for i in range(segments)] + [(1.0, 0.0)]]


def polygon(sides, rotation=90.0):
    """Regular polygon; a drone is anchored on every corner."""
    pts = [(math.cos(math.radians(rotation) + 2 * math.pi * i / sides),
            math.sin(math.radians(rotation) + 2 * math.pi * i / sides)) for i in range(sides)]
    return [pts + [pts[0]]]


def star(points=5, inner=0.5, rotation=90.0):
    """Star outline; `inner` is the inner radius as a fraction of the outer one."""
    pts = []
    for i in range(points * 2):
        r = 1.0 if i % 2 == 0 else inner
        a = math.radians(rotation) + math.pi * i / points
        pts.append((r * math.cos(a), r * math.sin(a)))
    return [pts + [pts[0]]]


def heart(samples=720):
    pts = []
    for i in range(samples):
        t = 2 * math.pi * i / samples
        pts.append((16 * math.sin(t) ** 3,
                    13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)))
    return [pts + [pts[0]]]


def spiral(turns=3.0, samples=720, inner=0.15):
    pts = []
    for i in range(samples + 1):
        f = i / samples
        r = inner + (1 - inner) * f
        pts.append((r * math.cos(2 * math.pi * turns * f), r * math.sin(2 * math.pi * turns * f)))
    return [pts]


# Single-stroke capital letters on a grid 6 units tall. Stroke letters use far
# fewer drones than the outlines of a real font, which matters for small fleets.
_O = [(1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0)]
_P = [(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)]
_GLYPHS = {
    "A": [[(0, 0), (2, 6), (4, 0)], [(1, 3), (3, 3)]],
    "B": [[(0, 0), (0, 6), (2.5, 6), (3.5, 5), (3.5, 4), (2.5, 3), (0, 3)],
          [(2.5, 3), (4, 2), (4, 1), (3, 0), (0, 0)]],
    "C": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1)]],
    "D": [[(0, 0), (0, 6), (2, 6), (4, 4), (4, 2), (2, 0), (0, 0)]],
    "E": [[(4, 6), (0, 6), (0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "F": [[(4, 6), (0, 6), (0, 0)], [(0, 3), (3, 3)]],
    "G": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (2, 3)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(0, 0), (0, 6)]],
    "J": [[(3, 6), (3, 1), (2, 0), (1, 0), (0, 1)]],
    "K": [[(0, 0), (0, 6)], [(4, 6), (0, 3), (4, 0)]],
    "L": [[(0, 6), (0, 0), (4, 0)]],
    "M": [[(0, 0), (0, 6), (2.5, 2), (5, 6), (5, 0)]],
    "N": [[(0, 0), (0, 6), (4, 0), (4, 6)]],
    "O": [_O],
    "P": [_P],
    "Q": [_O, [(2.5, 1.5), (4.3, -0.3)]],
    "R": [_P, [(2, 3), (4, 0)]],
    "S": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 4), (1, 3), (3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "T": [[(0, 6), (4, 6)], [(2, 6), (2, 0)]],
    "U": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)]],
    "V": [[(0, 6), (2, 0), (4, 6)]],
    "W": [[(0, 6), (1.25, 0), (2.5, 4), (3.75, 0), (5, 6)]],
    "X": [[(0, 0), (4, 6)], [(0, 6), (4, 0)]],
    "Y": [[(0, 6), (2, 3), (4, 6)], [(2, 3), (2, 0)]],
    "Z": [[(0, 6), (4, 6), (0, 0), (4, 0)]],
    "0": [_O],
    "1": [[(0, 4.5), (1.5, 6), (1.5, 0)]],
    "2": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 3.5), (0, 0), (4, 0)]],
    "3": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (1.5, 3)],
          [(3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "4": [[(3, 0), (3, 6), (0, 2), (4, 2)]],
    "5": [[(4, 6), (0, 6), (0, 3.5), (3, 3.5), (4, 2.5), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "6": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2.5), (3, 3.5), (0, 3.5)]],
    "7": [[(0, 6), (4, 6), (1.5, 0)]],
    "8": [[(1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (1, 3)],
          [(1, 3), (0, 2), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (3, 3)]],
    "9": [[(0, 1), (1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 3.5), (1, 2.5), (4, 2.5)]],
    "-": [[(0, 3), (3, 3)]],
    "+": [[(0, 3), (4, 3)], [(2, 1), (2, 5)]],
    "=": [[(0, 2), (3.5, 2)], [(0, 4), (3.5, 4)]],
    "/": [[(0, 0), (3, 6)]],
    "<": [[(3, 5), (0, 3), (3, 1)]],
    ">": [[(0, 5), (3, 3), (0, 1)]],
    "'": [[(0, 6), (0, 4.5)]],
    ".": [[(0, 0)]],
    ":": [[(0, 4)], [(0, 1)]],
    "!": [[(0, 6), (0, 2)], [(0, 0)]],
    "?": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (2, 2.5), (2, 1.7)], [(2, 0)]],
}


class _TextPaths(list):
    """Paths from text(); remembers which characters they draw, and which
    characters of the string were changed or left out."""
    glyphs = 0
    replaced = ()
    skipped = ()


def _without_accent(ch):
    """The plain letter under an accented one (É -> E) if text() can draw it."""
    base = unicodedata.normalize("NFD", ch)[:1]
    return base if base != ch and base in _GLYPHS else None


def text(string, letter_gap=1.8, line_gap=3.0, unknown="error"):
    """Single-stroke text: A-Z, 0-9 and - + = / < > ' . : ! ? ; lower case is
    drawn as capitals, "*" draws a heart, a newline starts a new line.

    unknown: what to do with a character it cannot draw (accented letters,
        other scripts, other signs):
        "error" (default) raises and names them, so that nothing vanishes from
                the user's text unnoticed: ask the user which of the others;
        "plain" draws accented letters without the accent (É as E) and leaves
                out what it still cannot draw;
        "skip"  leaves them all out.
        The result's .replaced and .skipped say what happened, and
        place_on_outline() repeats it in info["warning"]. font_text_paths()
        draws anything the font has, with far more drones."""
    if unknown not in ("error", "plain", "skip"):
        raise ValueError('unknown must be "error", "plain" or "skip"')
    paths, skipped, replaced, owner, chars = [], [], [], [], []
    heart_glyph = [[(2.5 + u * 0.15, 3.2 + v * 0.15) for u, v in heart(120)[0]]]
    lines = string.upper().split("\n")
    for row, line in enumerate(lines):
        x, base = 0.0, -row * (6.0 + line_gap)
        row_paths, row_owner = [], []
        for ch in line:
            if ch == " ":
                x += 3.0
                continue
            glyph = heart_glyph if ch == "*" else _GLYPHS.get(ch)
            if glyph is None:
                plain = _without_accent(ch) if unknown == "plain" else None
                if plain is None:
                    skipped.append(ch)
                    continue
                replaced.append((ch, plain))
                ch, glyph = plain, _GLYPHS[plain]
            width = max(p[0] for stroke in glyph for p in stroke)
            row_paths += [[(x + px, base + py) for px, py in stroke] for stroke in glyph]
            row_owner += [len(chars)] * len(glyph)
            chars.append(ch)
            x += width + letter_gap
        # centre every line on u = 0
        shift = (x - letter_gap) / 2.0
        paths += [[(px - shift, py) for px, py in stroke] for stroke in row_paths]
        owner += row_owner
    if skipped and unknown == "error":
        bad = list(dict.fromkeys(skipped))
        plain = [f"{c} as {_without_accent(c)}" for c in bad if _without_accent(c)]
        raise ValueError(
            f"text() cannot draw {' '.join(bad)} (it has A-Z, 0-9, - + = / < > ' . : ! ? and * for a heart). "
            "Tell the user and let them choose: unknown=\"plain\" draws accented letters without the accent"
            + (f" ({', '.join(plain)})" if plain else "") + ", unknown=\"skip\" leaves these characters out, "
            "and font_text_paths() draws anything the font has but needs far more drones.")
    out = _TextPaths(paths)
    out.glyphs = len(chars)
    out.chars = chars
    out.owner = owner          # character index of every stroke
    out.replaced = list(dict.fromkeys(replaced))
    out.skipped = list(dict.fromkeys(skipped))
    return out


# ------------------------------------------------------------------ outline placement


class _Piece:
    """A stretch of path that gets evenly spaced points; open pieces are anchored
    at both ends, which is what puts a drone on every corner."""

    def __init__(self, pts, closed):
        self.pts, self.closed = pts, closed
        self.cum = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.cum.append(self.cum[-1] + math.dist(a, b))
        self.length = self.cum[-1]

    def at(self, s):
        if self.length <= 0:
            return self.pts[0]
        s = min(max(s, 0.0), self.length)
        i = min(max(bisect.bisect_right(self.cum, s) - 1, 0), len(self.pts) - 2)
        seg = self.cum[i + 1] - self.cum[i]
        f = 0.0 if seg <= 0 else (s - self.cum[i]) / seg
        a, b = self.pts[i], self.pts[i + 1]
        return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))


def _seg_dist(q, a, b):
    ax, ay = a
    bx, by = b[0] - ax, b[1] - ay
    L = bx * bx + by * by
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((q[0] - ax) * bx + (q[1] - ay) * by) / L))
    return math.hypot(q[0] - ax - t * bx, q[1] - ay - t * by)


def _turn(a, b, c):
    """Turning angle at b in degrees."""
    v1, v2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
    n1, n2 = math.hypot(*v1), math.hypot(*v2)
    if n1 == 0 or n2 == 0:
        return 0.0
    cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cos))


def _pieces(paths, corner_angle):
    """Split paths at sharp corners so that corners (star tips, letter joints,
    the tip of a heart) always get a drone."""
    pieces = []
    for path in paths:
        pts = [tuple(map(float, p)) for p in path]
        pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
        if len(pts) == 1:
            pieces.append(_Piece(pts, False))
            continue
        closed = len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-9
        if closed:
            ring = pts[:-1]
            m = len(ring)
            corners = [i for i in range(m) if _turn(ring[i - 1], ring[i], ring[(i + 1) % m]) > corner_angle]
            if not corners:
                pieces.append(_Piece(ring + [ring[0]], True))
                continue
            for a, b in zip(corners, corners[1:] + [corners[0] + m]):
                pieces.append(_Piece([ring[i % m] for i in range(a, b + 1)], False))
        else:
            cuts = [0] + [i for i in range(1, len(pts) - 1)
                          if _turn(pts[i - 1], pts[i], pts[i + 1]) > corner_angle] + [len(pts) - 1]
            for a, b in zip(cuts, cuts[1:]):
                pieces.append(_Piece(pts[a:b + 1], False))
    return pieces


class _Grid:
    def __init__(self, cell):
        self.cell, self.cells, self.pts = cell, {}, []

    def _key(self, p):
        return (math.floor(p[0] / self.cell), math.floor(p[1] / self.cell))

    def near(self, p, r):
        cx, cy = self._key(p)
        rr = r * r
        for a in (cx - 1, cx, cx + 1):
            for b in (cy - 1, cy, cy + 1):
                for q in self.cells.get((a, b), ()):
                    if (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 < rr:
                        return True
        return False

    def add(self, p):
        self.cells.setdefault(self._key(p), []).append(p)
        self.pts.append(p)


def _counts(pieces, d, delta):
    out = []
    for i, pc in enumerate(pieces):
        # the tiny per-piece offset stops equal-length pieces (the two legs of an
        # H) from gaining a point at the same instant, so every count is reachable
        base = int(pc.length / d + i * 1e-4)
        k = max(1, base) if pc.closed else base + 1
        out.append(max(1, k + (delta.get(i, 0) if delta else 0)))
    return out


def _place(pieces, d, delta=None):
    grid = _Grid(d)
    counts = _counts(pieces, d, delta)
    for pc, k in zip(pieces, counts):
        step = pc.length / k if pc.closed else (pc.length / (k - 1) if k > 1 else 0.0)
        r = min(d, step if step > 0 else d) * (1 - 2e-3)
        for j in range(k):
            p = pc.at(j * step)
            if not grid.near(p, r):
                grid.add(p)
    # a skipped point (two branches too close) can leave a hole: fill what fits
    for pc in pieces:
        m = int(pc.length / (d / 16.0))
        for j in range(1, m):
            p = pc.at(j * pc.length / m)
            if not grid.near(p, d):
                grid.add(p)
    return grid.pts, counts


def _min_distance_2d(pts):
    best = math.inf
    for i, a in enumerate(pts):
        for b in pts[i + 1:]:
            d = (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
            if d < best:
                best = d
    return math.sqrt(best)


def _thin(pts, n):
    """Drop points until n remain, each time the one crowding its neighbour most."""
    pts = list(pts)
    while len(pts) > n:
        worst, wi = math.inf, 0
        for i, a in enumerate(pts):
            near = sorted((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 for j, b in enumerate(pts) if j != i)[:2]
            score = sum(near)
            if score < worst:
                worst, wi = score, i
        pts.pop(wi)
    return pts


def _finish(pts, spacing, method, extra=None):
    m = _min_distance_2d(pts) if len(pts) > 1 else 1.0
    scale = spacing / m * (1 + 1e-9)
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    cu, cv = (max(us) + min(us)) / 2.0, (max(vs) + min(vs)) / 2.0
    out = [((p[0] - cu) * scale, (p[1] - cv) * scale) for p in pts]
    info = {"count": len(out), "method": method, "scale": round(scale, 4), "_centre": (cu, cv), "_scale": scale,
            "width": round((max(us) - min(us)) * scale, 2), "height": round((max(vs) - min(vs)) * scale, 2),
            "min_spacing": round(spacing, 3)}
    if extra:
        info.update(extra)
    return out, info


def place_on_outline(paths, n, spacing, exact=True, corner_angle=40.0):
    pts, info = _place_on_outline(paths, n, spacing, exact, corner_angle)
    pieces = len(_pieces(paths, corner_angle))
    info["pieces"] = pieces
    glyphs = getattr(paths, "glyphs", 0)
    if glyphs and getattr(paths, "owner", None):
        # which character every point belongs to: map back to text units, nearest stroke
        cu, cv = info["_centre"]
        k = info["_scale"]
        letters = [[] for _ in range(glyphs)]
        for i, (u, v) in enumerate(pts):
            q = (u / k + cu, v / k + cv)
            best, who = math.inf, 0
            for stroke, g in zip(paths, paths.owner):
                for a, b in zip(stroke, stroke[1:] or stroke):
                    d = _seg_dist(q, a, b)
                    if d < best:
                        best, who = d, g
            letters[who].append(i)
        info["letters"] = letters
        info["chars"] = list(paths.chars)
    if glyphs:
        info["drones_per_glyph"] = round(len(pts) / glyphs, 1)
        if len(pts) / glyphs > 25:
            info["warning"] = (f"{len(pts) / glyphs:.0f} drones per character makes huge single-stroke letters "
                               f"({info['height']:.0f} m tall). Give the text fewer drones and the rest another "
                               "element, or fill a thick character: place_filled(font_text_paths(...))")
        elif len(pts) / glyphs < 10:
            info["warning"] = (f"{len(pts) / glyphs:.1f} drones per character: hard to read below 10. "
                               f"Use about {15 * glyphs} drones for this text, or fewer characters")
    changed = []
    if getattr(paths, "replaced", None):
        changed.append("drawn without their accents: " + ", ".join(f"{a} as {b}" for a, b in paths.replaced))
    if getattr(paths, "skipped", None):
        changed.append("left out, text() cannot draw them: " + " ".join(paths.skipped))
    if changed:
        info["warning"] = "; ".join(changed + ([info["warning"]] if "warning" in info else []))
    if info["method"] != "even" and pieces > 1:
        good = []
        for k in sorted(range(max(2, n - 8), n + 9), key=lambda k: abs(k - n)):
            if k != n and _place_on_outline(paths, k, spacing, True, corner_angle)[1]["method"] == "even":
                good.append(k)
            if len(good) == 4:
                break
        info["hint"] = (f"every corner gets a drone ({pieces} pieces between corners), so not every count "
                        f"spaces evenly; these nearby counts do: {sorted(good)}")
    info.pop("_centre", None)
    info.pop("_scale", None)
    return pts, info


place_on_outline.__doc__ = """Points along the lines of `paths`, no two closer than `spacing`.

    Returns (points, info). Points are 2D (u, v) in metres, centred on (0, 0).
    info["width"] / info["height"] say how big the figure had to become.

    exact=True (default) returns exactly n points. info["method"] says how:
      "even"      evenly spaced along every stroke
      "adjusted"  a few strokes carry one point fewer to hit n, so two strokes of
                  the same length can differ by one drone
      "thinned"   more separate strokes than n drones can cover; simplify the shape
    exact=False keeps every stroke even and returns the largest count that fits
    in n (info["count"], possibly a few short). Use the drones left over for
    something else, e.g. underline().
    Corners sharper than `corner_angle` degrees always get a drone, so a shape
    with many corners (a star has 10) needs a count that suits them;
    info["hint"] says which counts place evenly when the result is not "even"."""


def _place_on_outline(paths, n, spacing, exact=True, corner_angle=40.0):
    n = int(n)
    pieces = _pieces(paths, corner_angle)
    total = sum(p.length for p in pieces)
    if n < 1 or not pieces:
        raise ValueError("need at least one point and one path")
    if total <= 0 or n == 1:
        return _finish([pc.at(0.0) for pc in pieces][:n], spacing, "even")

    d = 2.5 * total / n
    pts, _ = _place(pieces, d)
    guard = 0
    while len(pts) > n and guard < 40:          # more strokes than drones at this size
        d *= 1.25
        pts, _ = _place(pieces, d)
        guard += 1
    if len(pts) > n:
        return _finish(_thin(pts, n), spacing, "thinned")
    if len(pts) == n:
        return _finish(pts, spacing, "even")

    # coarse scan: shrink the spacing (in shape units) until at least n points fit
    hi, below = d, pts
    while len(pts) < n:
        hi, below = d, pts
        d *= 0.98
        pts, _ = _place(pieces, d)
        if d < 1e-6 * total:
            raise ValueError("could not place the points")
    if len(pts) == n:
        return _finish(pts, spacing, "even")
    # fine scan between the last two sizes, largest spacing first
    lo = d
    for i in range(1, 80):
        dd = hi - (hi - lo) * i / 80.0
        cand, _ = _place(pieces, dd)
        if len(cand) == n:
            return _finish(cand, spacing, "even")
        if len(cand) > n:
            lo = dd
            break
        below = cand
    if not exact:
        return _finish(below, spacing, "even", {"short_by": n - len(below)})

    # No size gives exactly n with even spacing everywhere (strokes of equal
    # length gain a point at the same moment). Take the next size up and remove
    # single points, each time from the stroke that stays densest afterwards, so
    # the spacing stays as uniform as it can.
    def gap(i, k):
        pc = pieces[i]
        return pc.length / k if pc.closed else (pc.length / (k - 1) if k > 1 else math.inf)

    delta = {}
    pts, counts = _place(pieces, lo, delta)
    for _ in range(200):
        if len(pts) == n:
            return _finish(pts, spacing, "adjusted")
        if len(pts) > n:
            options = [i for i, k in enumerate(counts) if k > (3 if pieces[i].closed else 2)]
            if not options:
                break
            i = min(options, key=lambda i: gap(i, counts[i] - 1))
            delta[i] = delta.get(i, 0) - 1
        else:
            options = [i for i in range(len(pieces)) if pieces[i].length > 0]
            i = max(options, key=lambda i: gap(i, counts[i] + 1))
            delta[i] = delta.get(i, 0) + 1
        pts, counts = _place(pieces, lo, delta)
    pts, _ = _place(pieces, lo)
    return _finish(_thin(pts, n), spacing, "thinned")


def underline(points, count, spacing, gap=None, parts=False):
    """Add `count` points under a 2D figure, in rows as wide as the figure (one
    row, or several if they don't fit), starting `gap` (default 1.5 x spacing)
    below it. Two uses: a visible line under a figure, and a place for spare
    drones that stay unlit when the figure would be too big with every drone
    on it. parts=True also returns the indices, (points, [figure, rows]), for
    sc.formation(..., parts={"figure": ..., "spare": ...}); lights with
    markers="figure" then leave the spares dark."""
    if count < 1:
        out = list(points)
        return (out, [list(range(len(out))), []]) if parts else out
    us, vs = [p[0] for p in points], [p[1] for p in points]
    centre, width = (max(us) + min(us)) / 2.0, max(us) - min(us)
    per_row = max(1, int(width / spacing + 1e-9) + 1)
    out = list(points)
    v = min(vs) - (1.5 * spacing if gap is None else gap)
    left = count
    while left > 0:
        k = min(per_row, left)
        pitch = max(spacing, width / (k - 1)) if k > 1 else 0.0
        out += [(centre + (i - (k - 1) / 2.0) * pitch, v) for i in range(k)]
        left -= k
        v -= spacing
    return (out, [list(range(len(points))), list(range(len(points), len(out)))]) if parts else out


def ring_around(points, n, spacing, margin=None):
    """n points on a circle around a 2D figure, centred on it, `margin` metres
    (default 1.5 x spacing) outside its farthest point. Raises if n drones would
    be closer than `spacing` on that circle, and says how many fit. Join with
    combine(figure, ring) to get both and their indices."""
    us, vs = [p[0] for p in points], [p[1] for p in points]
    cu, cv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    R = max(math.hypot(u - cu, v - cv) for u, v in points) + (1.5 * spacing if margin is None else margin)
    chord = 2 * R * math.sin(math.pi / n) if n > 1 else math.inf
    if chord < spacing - 1e-6:
        most = int(math.pi / math.asin(min(1.0, spacing / (2 * R))))
        raise ValueError(f"{n} drones on a {R:.1f} m ring are {chord:.2f} m apart; at most {most} fit "
                         f"at {spacing} m (or give a bigger margin)")
    return [(cu + R * math.cos(math.pi / 2 + 2 * math.pi * i / n), cv + R * math.sin(math.pi / 2 + 2 * math.pi * i / n))
            for i in range(n)]


def combine(*elements):
    """Join 2D (or 3D) elements as they are, without moving them, and say which
    points belong to which: (points, [indices of each element]). For parts that
    sit inside each other, like the eyes and mouth inside a face; give the
    indices to sc.light(..., markers=...). Check min_distance() of the result."""
    out, idx = [], []
    for el in elements:
        idx.append(list(range(len(out), len(out) + len(el))))
        out += [tuple(p) for p in el]
    return out, idx


def stack(*elements, gap=None, spacing=None, parts=False):
    """Put several 2D figures one above the other, centred, first on top, with
    `gap` metres between them (default 2 x spacing, or 8 m). Use it to share a
    fleet between elements, e.g. a heart above a word:

        heart, _ = place_on_outline(heart(), 24, SP)
        word, _ = place_on_outline(text("HI"), 40, SP)
        pts = stack(heart, word, spacing=SP)

    Returns one list of 2D points; check min_distance() if gap is small.
    parts=True returns (points, [list of indices of each element]) as well, for
    lighting one element differently: sc.formation(..., parts={"top": indices[0]}) and
    sc.light(..., markers="top")."""
    if gap is None:
        gap = 2 * spacing if spacing else 8.0
    out, top, idx = [], 0.0, []
    for el in elements:
        us, vs = [p[0] for p in el], [p[1] for p in el]
        cu, vmax, vmin = (max(us) + min(us)) / 2.0, max(vs), min(vs)
        idx.append(list(range(len(out), len(out) + len(el))))
        out += [(u - cu, v - vmax + top) for u, v in el]
        top -= (vmax - vmin) + gap
    return (out, idx) if parts else out


# --------------------------------------------------------------------- filled shapes


def place_filled(paths, n, spacing, lattice="hex"):
    """Exactly n points filling the inside of closed outlines, on a regular
    lattice whose nearest-neighbour distance is `spacing`. Holes work (even-odd
    rule), so letters such as O and A from a real font come out right.
    lattice: "hex" (densest, default) or "square" (dot-matrix look).
    Returns (points, info) like place_on_outline. Needs numpy."""
    import numpy as np

    loops = [list(p) for p in paths if len(p) > 2]
    if not loops:
        raise ValueError("place_filled needs closed outlines")
    edges = []
    for p in loops:
        q = p if math.dist(p[0], p[-1]) < 1e-9 else p + [p[0]]
        edges += [(a[0], a[1], b[0], b[1]) for a, b in zip(q, q[1:])]
    E = np.array(edges, dtype=float)
    x1, y1, x2, y2 = E[:, 0], E[:, 1], E[:, 2], E[:, 3]
    u0, u1 = min(x1.min(), x2.min()), max(x1.max(), x2.max())
    v0, v1 = min(y1.min(), y2.min()), max(y1.max(), y2.max())

    def inside(P):
        x, y = P[:, 0][:, None], P[:, 1][:, None]
        cross = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        return (np.sum(cross & (x < xi), axis=1) % 2) == 1

    def edge_distance(P):
        ax, ay = x1[None, :], y1[None, :]
        bx, by = x2[None, :] - ax, y2[None, :] - ay
        px, py = P[:, 0][:, None] - ax, P[:, 1][:, None] - ay
        t = np.clip((px * bx + py * by) / np.maximum(bx * bx + by * by, 1e-300), 0, 1)
        return np.sqrt((px - t * bx) ** 2 + (py - t * by) ** 2).min(axis=1)

    def lattice_points(d, ou, ov):
        dv = d * math.sqrt(3) / 2 if lattice == "hex" else d
        vs = np.arange(v0 - d + ov * dv, v1 + d, dv)
        us = np.arange(u0 - d + ou * d, u1 + d, d)
        U, V = np.meshgrid(us, vs)
        if lattice == "hex":
            U = U + (np.arange(len(vs)) % 2)[:, None] * d / 2.0
        P = np.column_stack([U.ravel(), V.ravel()])
        return P[inside(P)]

    offsets = [(a / 3.0, b / 3.0) for a in range(3) for b in range(3)]
    d = math.sqrt((u1 - u0) * (v1 - v0) / (n * (0.866 if lattice == "hex" else 1.0))) * 1.1
    best = None
    for _ in range(600):
        for ou, ov in offsets:
            P = lattice_points(d, ou, ov)
            if len(P) == n:
                return _finish_fill(P, d, spacing, "even")
            if len(P) > n and (best is None or len(P) < len(best[0])):
                best = (P, d)
        if best is not None and best[1] > d * 1.03:
            break
        d *= 0.995
    if best is None:
        raise ValueError("could not fill the shape")
    P, d = best
    # a few too many: take them off the edge, where it shows least
    keep = np.argsort(-edge_distance(P))[:n]
    return _finish_fill(P[np.sort(keep)], d, spacing, "trimmed")


def outline_and_fill(paths, n, spacing, corner_angle=40.0):
    """A filled shape with a border: drones evenly along the outline AND on a hex
    lattice inside it, together exactly n, everything at least `spacing` apart.
    For "a blue shield with a gold border" and the like.

    Returns (points, parts, info): 2D points centred on (0, 0), parts =
    [border indices, fill indices] for sc.light(..., markers=...), info with
    width/height in metres and how many drones each part got. Needs numpy."""
    import numpy as np

    loops = [[tuple(map(float, q)) for q in p] for p in paths if len(p) > 2]
    if not loops:
        raise ValueError("outline_and_fill needs closed outlines")
    allp = [q for p in loops for q in p]
    u0, v0 = min(q[0] for q in allp), min(q[1] for q in allp)
    size = max(max(q[0] for q in allp) - u0, max(q[1] for q in allp) - v0)
    base = [[((q[0] - u0) / size, (q[1] - v0) / size) for q in p] for p in loops]   # unit-sized

    def build(S, ou, ov):
        scaled = [[(q[0] * S, q[1] * S) for q in p] for p in base]
        border, _ = _place(_pieces(scaled, corner_angle), spacing)
        edges = []
        for p in scaled:
            q = p if math.dist(p[0], p[-1]) < 1e-9 else p + [p[0]]
            edges += [(a[0], a[1], b[0], b[1]) for a, b in zip(q, q[1:])]
        E = np.array(edges)
        x1, y1, x2, y2 = E[:, 0], E[:, 1], E[:, 2], E[:, 3]
        dv = spacing * math.sqrt(3) / 2
        vs = np.arange(-spacing + ov * dv, S + spacing, dv)
        us = np.arange(-spacing + ou * spacing, S + spacing, spacing)
        U, V = np.meshgrid(us, vs)
        U = U + (np.arange(len(vs)) % 2)[:, None] * spacing / 2.0
        P = np.column_stack([U.ravel(), V.ravel()])
        x, y = P[:, 0][:, None], P[:, 1][:, None]
        cross = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        P = P[(np.sum(cross & (x < xi), axis=1) % 2) == 1]
        if len(P) and border:
            B = np.array(border)
            gap = np.sqrt(((P[:, None, :] - B[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
            P = P[gap >= spacing * (1 - 1e-6)]
        return border, P

    offsets = [(a / 3.0, b / 3.0) for a in range(3) for b in range(3)]
    S = spacing * 2
    best = None
    for _ in range(400):
        for ou, ov in offsets:
            border, P = build(S, ou, ov)
            total = len(border) + len(P)
            if total == n:
                best = (border, P, S, "even")
                break
            if total > n and len(border) <= n and (best is None or total < len(best[0]) + len(best[1])):
                best = (border, P, S, "trimmed")
        if best is not None and (best[3] == "even" or S > best[2] * 1.05):
            break
        S *= 1.01
    if best is None:
        raise ValueError("could not fit the border and fill to that count; try more drones or a simpler shape")
    border, P, S, method = best
    extra = len(border) + len(P) - n
    if extra > 0:          # drop the fill points that crowd the border most
        B = np.array(border)
        gap = np.sqrt(((P[:, None, :] - B[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
        P = P[np.sort(np.argsort(-gap)[:len(P) - extra])]
    pts = [tuple(b) for b in border] + [tuple(map(float, p)) for p in P]
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    cu, cv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    pts = [(u - cu, v - cv) for u, v in pts]
    parts = [list(range(len(border))), list(range(len(border), len(pts)))]
    return pts, parts, {"count": len(pts), "border": len(border), "fill": len(pts) - len(border),
                        "method": method, "width": round(max(us) - min(us), 2),
                        "height": round(max(vs) - min(vs), 2), "min_spacing": spacing}


def beside(*elements, gap=None, spacing=None, parts=False):
    """Put 2D elements side by side, left to right, centred vertically, with
    `gap` metres between them (default 2 x spacing, or 8 m): stars on both
    sides of a number, for example. parts=True also returns the indices of
    each element, like stack()."""
    if gap is None:
        gap = 2 * spacing if spacing else 8.0
    out, left, idx = [], 0.0, []
    for el in elements:
        us, vs = [p[0] for p in el], [p[1] for p in el]
        umin, umax, cv = min(us), max(us), (max(vs) + min(vs)) / 2
        idx.append(list(range(len(out), len(out) + len(el))))
        out += [(u - umin + left, v - cv) for u, v in el]
        left += (umax - umin) + gap
    total = left - gap
    out = [(u - total / 2, v) for u, v in out]
    return (out, idx) if parts else out


def _finish_fill(P, d, spacing, method):
    scale = spacing / d * (1 + 1e-9)
    cu, cv = (P[:, 0].max() + P[:, 0].min()) / 2.0, (P[:, 1].max() + P[:, 1].min()) / 2.0
    out = [((float(p[0]) - cu) * scale, (float(p[1]) - cv) * scale) for p in P]
    return out, {"count": len(out), "method": method, "scale": round(scale, 4),
                 "width": round(float(P[:, 0].max() - P[:, 0].min()) * scale, 2),
                 "height": round(float(P[:, 1].max() - P[:, 1].min()) * scale, 2),
                 "min_spacing": round(spacing, 3)}


# ------------------------------------------------------------------------ 3D clouds


def sphere(samples=4000):
    """Candidate points spread over a unit sphere, for fit_cloud()."""
    g = math.pi * (3 - math.sqrt(5))
    out = []
    for i in range(samples):
        z = 1 - 2 * (i + 0.5) / samples
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append((r * math.cos(g * i), r * math.sin(g * i), z))
    return out


def mesh_surface(obj, samples=5000, seed=1):
    """Candidate points spread over the surface of a Blender mesh object (world
    coordinates, modifiers applied), for fit_cloud()."""
    import bpy
    import numpy as np

    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        mw = obj.matrix_world
        co = np.array([(mw @ v.co)[:] for v in me.vertices], dtype=float)
        tri = np.array([t.vertices[:] for t in me.loop_triangles], dtype=int)
    finally:
        ev.to_mesh_clear()
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2.0
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tri), size=samples, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(samples)), rng.random(samples)
    P = (1 - r1)[:, None] * a[pick] + (r1 * (1 - r2))[:, None] * b[pick] + (r1 * r2)[:, None] * c[pick]
    return [tuple(map(float, p)) for p in P]


_FACING_VECTORS = {"-Y": (0.0, -1.0, 0.0), "+Y": (0.0, 1.0, 0.0), "-X": (-1.0, 0.0, 0.0),
                   "+X": (1.0, 0.0, 0.0)}


def _sample_triangles(co, tri, samples, seed):
    """Area-weighted random points on triangles: (triangle index, barycentric
    weights) per sample."""
    import numpy as np

    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2.0
    if area.sum() <= 0:
        raise ValueError("the source's surface has no area")
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tri), size=samples, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(samples)), rng.random(samples)
    return pick, np.stack([1 - r1, r1 * (1 - r2), r1 * r2], axis=1)


def _on_triangles(co, tri, pick, w):
    """Positions of points given by triangle and barycentric weights; co may be
    one frame (V x 3) or many (F x V x 3)."""
    import numpy as np

    co = np.asarray(co, dtype=float)
    t = tri[pick]
    return (w[:, 0:1] * co[..., t[:, 0], :] + w[:, 1:2] * co[..., t[:, 1], :]
            + w[:, 2:3] * co[..., t[:, 2], :])


def _seen_from_front(co, tri, P, facing, min_facing, pick):
    """Which points a viewer far away on the `facing` side sees: nothing in
    between, and their triangle turned towards the viewer by more than
    min_facing (the cosine of the angle; either winding counts)."""
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    d3 = np.asarray(_FACING_VECTORS[facing])
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    nrm = np.cross(b - a, c - a)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]
    square = np.abs(nrm @ d3) >= min_facing
    bvh = BVHTree.FromPolygons([tuple(p) for p in co], [tuple(t) for t in tri], epsilon=0.0)
    d = Vector(d3)
    eps = 1e-4 * float(np.linalg.norm(co.max(axis=0) - co.min(axis=0)) or 1.0)
    return np.array([bool(square[pick[i]]) and bvh.ray_cast(Vector(P[i]) + d * eps, d)[0] is None
                     for i in range(len(P))])


def _color_attribute(me):
    if not me.color_attributes:
        return None
    return me.color_attributes.active_color or me.color_attributes[0]


def _surface_colors(objs, dg, tri_obj, tri_local, pick, w, cache):
    """Linear color of each point (triangle, weights) on the evaluated meshes:
    the color attribute (Geometry Nodes may write and animate one), else the
    image or color on its material's Base Color. None where there is none."""
    out = [None] * len(pick)
    by_obj = {}
    for i, t in enumerate(pick):
        by_obj.setdefault(int(tri_obj[t]), []).append(i)
    for oi, idxs in by_obj.items():
        o = objs[oi]
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            me.calc_loop_triangles()
            attr = _color_attribute(me)
            uvl = me.uv_layers.active
            for i in idxs:
                lt = me.loop_triangles[int(tri_local[pick[i]])]
                rgb = None
                if attr is not None:
                    ids = lt.vertices if attr.domain == "POINT" else lt.loops
                    rgb = tuple(float(sum(w[i, k] * attr.data[ids[k]].color[j] for k in range(3)))
                                for j in range(3))
                else:
                    uv = None
                    if uvl is not None:
                        uv = tuple(sum(w[i, k] * uvl.data[lt.loops[k]].uv[j] for k in range(3)) for j in range(2))
                    mi = lt.material_index
                    mat = o.material_slots[mi].material if mi < len(o.material_slots) else None
                    rgb = _material_color(mat, uv, cache)
                out[i] = rgb
        finally:
            ev.to_mesh_clear()
    return out


def _check_facing(facing):
    if facing not in _FACING_VECTORS:
        raise ValueError("facing must be -Y, +Y, -X or +X")


def front_surface(source, facing="-Y", samples=20000, seed=1, colors=False, min_facing=0.3):
    """Candidate points on the part of an object's surface seen from its front,
    for fit_cloud(): the object cut in half, keeping the half that faces the
    spectators (a 2.5D figure). Hidden surfaces are left out too, such as an arm
    behind the body or the inside of a cup, because a point counts only when
    nothing lies between it and a viewer far away on the `facing` side. So
    are surfaces seen edge-on (a car's roof, seen from its side): they would
    put drones all through the depth without showing anything.

    source: a mesh object, an armature (its meshes), a list of objects or a
        collection, as it is on the current frame (modifiers applied).
    facing: the side of the source that is its front: "-Y" (Blender's front
        view, default), "+Y", "-X" or "+X".
    samples: points spread over the whole surface before the hidden ones go;
        under half remain for a closed shape.
    colors: also give each point's color (linear RGB, None where the source has
        none), from the color attribute, else the image or color on the
        material's Base Color.
    min_facing: how squarely a surface must face the viewer to count: the
        cosine of the largest angle between it and the view (0.3: 73°).

    Returns (points, info): world (x, y, z) points; info["candidates"] (all
    samples), ["visible"] (kept), ["colors"] (a list matching points, or None)."""
    import bpy

    _check_facing(facing)
    objs = _geometry_objects(source)
    scene = _source_scene(objs)
    window = bpy.context.window
    old_scene = window.scene if window else None
    try:
        if window and window.scene != scene:
            window.scene = scene
        dg = bpy.context.evaluated_depsgraph_get()
        co, tri, tri_obj, tri_local = _triangles(objs, dg)
        pick, w = _sample_triangles(co, tri, samples, seed)
        P = _on_triangles(co, tri, pick, w)
        keep = _seen_from_front(co, tri, P, facing, min_facing, pick)
        cols = _surface_colors(objs, dg, tri_obj, tri_local, pick[keep], w[keep], {}) if colors else None
    finally:
        if window and window.scene != old_scene:
            window.scene = old_scene
    return [tuple(map(float, p)) for p in P[keep]], {"candidates": samples, "visible": int(keep.sum()),
                                                      "colors": cols}


def _triangles(objs, dg):
    """World vertices and triangles of the objects' evaluated surfaces, with
    vertices numbered as animation_tracks numbers its points (an object
    without geometry counts as one point). Returns (co, tri, owner object
    index per triangle, its index among that mesh's loop triangles)."""
    import numpy as np

    cos, tris, owners, locals_ = [], [], [], []
    offset = 0
    for oi, o in enumerate(objs):
        ev = o.evaluated_get(dg)
        me = ev.to_mesh() if o.type in _GEOMETRY else None
        try:
            if me is None or not len(me.vertices):
                cos.append(np.array(ev.matrix_world)[:3, 3][None, :])
                offset += 1
                continue
            mw = np.array(ev.matrix_world)
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            cos.append(co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])
            me.calc_loop_triangles()
            t = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
            me.loop_triangles.foreach_get("vertices", t)
            t = t.reshape(-1, 3)
            tris.append(t + offset)
            owners.append(np.full(len(t), oi))
            locals_.append(np.arange(len(t)))
            offset += len(me.vertices)
        finally:
            if me is not None:
                ev.to_mesh_clear()
    if not tris or not sum(len(t) for t in tris):
        raise ValueError("the source has no surface: pass a mesh (or an armature with meshes)")
    return np.concatenate(cos), np.concatenate(tris), np.concatenate(owners), np.concatenate(locals_)


def front_tracks(source, frames=None, step=1, facing="-Y", samples=20000, seed=1, min_facing=0.3,
                 min_visible=0.8, check_frames=8):
    """front_surface() for an animation: points on the surface that faces the
    viewer, each followed through the clip as the surface moves (a point stays
    on its spot of the skin, like a vertex). A point is kept when the front
    shows it on at least min_visible of check_frames frames spread over the
    clip, so parts that turn away or pass behind others for long are left out.
    The point count must stay the same on every frame (see animation_tracks).

    Returns (tracks, info): an array frames x points x 3, as animation_tracks
    gives for vertices, with info as animation_tracks' plus "candidates",
    "visible", and "surface" (what surface_colors needs). Needs numpy."""
    import bpy
    import numpy as np

    _check_facing(facing)
    V, src = animation_tracks(source, frames, step)
    objs = _geometry_objects(source)
    scene = _source_scene(objs)
    window = bpy.context.window
    old_scene = window.scene if window else None
    old_frame = scene.frame_current
    try:
        if window and window.scene != scene:
            window.scene = scene
        scene.frame_set(src["frames"][0])
        _co, tri, tri_obj, tri_local = _triangles(objs, bpy.context.evaluated_depsgraph_get())
    finally:
        scene.frame_set(old_frame)
        if window and window.scene != old_scene:
            window.scene = old_scene
    if len(_co) != V.shape[1]:
        raise ValueError("the surface and the animation have different point counts")
    pick, w = _sample_triangles(V[0], tri, samples, seed)
    seen = np.zeros(samples)
    checks = np.unique(np.linspace(0, len(V) - 1, min(len(V), check_frames)).round().astype(int))
    for f in checks:
        seen += _seen_from_front(V[f], tri, _on_triangles(V[f], tri, pick, w), facing, min_facing, pick)
    keep = seen / len(checks) >= min_visible
    if not keep.any():
        raise ValueError("no part of the surface faces the front for most of the clip: check `facing`")
    pick, w = pick[keep], w[keep]
    info = dict(src, candidates=samples, visible=int(keep.sum()),
                surface={"tri": tri, "tri_obj": tri_obj, "tri_local": tri_local, "pick": pick, "weights": w})
    return _on_triangles(V, tri, pick, w), info


def surface_colors(source, surface, indices, frames):
    """Colors of picked front_tracks points on each of the given frames:
    an array frames x points x 3 (linear RGB; nan where the source has no
    color). A color that changes over the clip (keyframed material colors, a
    color attribute written by Geometry Nodes) changes here too.
    surface: info["surface"] from front_tracks; indices: the picked points."""
    import bpy
    import numpy as np

    objs = _geometry_objects(source)
    scene = _source_scene(objs)
    pick = surface["pick"][list(indices)]
    w = surface["weights"][list(indices)]
    window = bpy.context.window
    old_scene = window.scene if window else None
    old_frame = scene.frame_current
    out, cache = [], {}
    try:
        if window and window.scene != scene:
            window.scene = scene
        for fr in frames:
            scene.frame_set(int(fr))
            cols = _surface_colors(objs, bpy.context.evaluated_depsgraph_get(), surface["tri_obj"],
                                   surface["tri_local"], pick, w, cache)
            out.append([c if c is not None else (np.nan,) * 3 for c in cols])
    finally:
        scene.frame_set(old_frame)
        if window and window.scene != old_scene:
            window.scene = old_scene
    return np.asarray(out, dtype=float)


# ------------------------------------------------------------------ silhouettes

_VIEW_UV = {"-Y": ((1, 0, 0), (0, 0, 1)), "+Y": ((-1, 0, 0), (0, 0, 1)),
            "-X": ((0, -1, 0), (0, 0, 1)), "+X": ((0, 1, 0), (0, 0, 1))}


def view_uv(points, facing="-Y"):
    """World points as (u, v) seen from the `facing` side: u to the viewer's
    right, v up. Needs numpy."""
    import numpy as np

    _check_facing(facing)
    ru, rv = _VIEW_UV[facing]
    P = np.asarray(points, dtype=float)
    return np.stack([P @ np.array(ru, float), P @ np.array(rv, float)], axis=1)


# marching squares: cell index (tl 8, tr 4, br 2, bl 1) -> segments between edge midpoints
_MS = {1: [("l", "b")], 2: [("b", "r")], 3: [("l", "r")], 4: [("t", "r")], 5: [("t", "r"), ("l", "b")],
       6: [("t", "b")], 7: [("l", "t")], 8: [("l", "t")], 9: [("t", "b")], 10: [("l", "t"), ("b", "r")],
       11: [("t", "r")], 12: [("l", "r")], 13: [("b", "r")], 14: [("l", "b")]}


def silhouette_paths(source, facing="-Y", resolution=240, samples=200000, seed=1, smooth=3):
    """The outline of a 3D model as its front shows it (a car's profile, a
    rider on a horse), as closed 2D paths for place_on_outline,
    place_filled or outline_and_fill: a flat 2D figure from a model.

    source: a mesh object, an armature (its meshes), a list of objects or a
        collection, as it is on the current frame.
    facing: the side of the model that faces the spectators ("-Y", Blender's
        front view, by default; "+Y", "-X", "+X").
    resolution: pixels across the larger side when tracing; parts thinner
        than about 1/resolution of the model may break up.
    smooth: how much the traced outline is smoothed (pixel steps).

    Returns (paths, info): paths in model metres, u to the viewer's right and
    v up; info["width"], ["height"], ["loops"]."""
    import bpy
    import numpy as np

    _check_facing(facing)
    objs = _geometry_objects(source)
    scene = _source_scene(objs)
    window = bpy.context.window
    old_scene = window.scene if window else None
    try:
        if window and window.scene != scene:
            window.scene = scene
        dg = bpy.context.evaluated_depsgraph_get()
        co, tri, _o, _l = _triangles(objs, dg)
        pick, w = _sample_triangles(co, tri, samples, seed)
        UV = view_uv(_on_triangles(co, tri, pick, w), facing)
    finally:
        if window and window.scene != old_scene:
            window.scene = old_scene
    lo = UV.min(axis=0)
    px = float(np.ptp(UV, axis=0).max()) / resolution
    ij = ((UV - lo) / px).astype(int) + 2
    nx, ny = ij.max(axis=0) + 3
    mask = np.zeros((ny, nx), dtype=bool)
    mask[ij[:, 1], ij[:, 0]] = True

    def grow(m, keep):                        # 3x3 dilation (keep=False) or erosion (keep=True)
        out = m.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                sh = np.roll(np.roll(m, dy, axis=0), dx, axis=1)
                out = (out & sh) if keep else (out | sh)
        return out

    mask = grow(grow(mask, False), True)      # close the gaps between samples
    m = mask.astype(np.int64)
    idx = m[:-1, :-1] * 8 + m[:-1, 1:] * 4 + m[1:, 1:] * 2 + m[1:, :-1]
    mid = {"t": (1, 0), "r": (2, 1), "b": (1, 2), "l": (0, 1)}    # doubled offsets inside a cell
    nbr = {}
    for (i, j), k in np.ndenumerate(idx):
        for a, b in _MS.get(int(k), ()):
            pa = (2 * j + mid[a][0], 2 * i + mid[a][1])
            pb = (2 * j + mid[b][0], 2 * i + mid[b][1])
            nbr.setdefault(pa, []).append(pb)
            nbr.setdefault(pb, []).append(pa)
    loops, seen = [], set()
    for start in nbr:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [q for q in nbr[cur] if q != prev]
            if not nxt or nxt[0] == start:
                break
            prev, cur = cur, nxt[0]
            if cur in seen:
                break
            seen.add(cur)
            loop.append(cur)
        if len(loop) > 8:
            loops.append(np.array(loop, dtype=float) / 2.0)
    paths, areas = [], []
    for L in loops:
        for _ in range(smooth):                # moving average round the closed loop
            L = (np.roll(L, 1, axis=0) + L + np.roll(L, -1, axis=0)) / 3.0
        L = L[::2] if len(L) > 60 else L
        uv = lo + (L - 2.0 + 0.5) * px
        a = 0.5 * abs(float(np.dot(uv[:, 0], np.roll(uv[:, 1], -1)) - np.dot(uv[:, 1], np.roll(uv[:, 0], -1))))
        paths.append([tuple(map(float, q)) for q in uv] + [tuple(map(float, uv[0]))])
        areas.append(a)
    big = max(areas) if areas else 0.0
    paths = [p for p, a in zip(paths, areas) if a > 0.002 * big]
    size = np.ptp(UV, axis=0)
    return paths, {"width": round(float(size[0]), 3), "height": round(float(size[1]), 3), "loops": len(paths)}


def front_colors_at(source, uv, facing="-Y", samples=20000):
    """The color the front of a model shows at 2D points (u, v), as
    silhouette_paths measures them: linear RGB, or None where it has none.
    Needs Blender."""
    from mathutils.kdtree import KDTree

    pts, info = front_surface(source, facing, samples=samples, colors=True)
    cols = info["colors"] or []
    have = [(p, c) for p, c in zip(view_uv(pts, facing), cols) if c is not None]
    if not have:
        return [None] * len(uv)
    tree = KDTree(len(have))
    for k, (p, _c) in enumerate(have):
        tree.insert((float(p[0]), float(p[1]), 0.0), k)
    tree.balance()
    return [tuple(have[tree.find((float(u), float(v), 0.0))[1]][1]) for u, v in uv]


def fit_cloud(candidates, n, spacing=None):
    """Pick n well-spread points out of many 3D candidates (farthest-point
    sampling; info["picked"] gives which candidates). With `spacing`, the cloud is scaled about its centre so that the
    closest two points are exactly that far apart; without it, the size is kept
    and info["min_spacing"] tells you what you got. Needs numpy."""
    import numpy as np

    C = np.asarray(candidates, dtype=float)
    if len(C) < n:
        raise ValueError(f"only {len(C)} candidates for {n} points")
    centre = C.mean(axis=0)
    idx = [int(np.linalg.norm(C - centre, axis=1).argmax())]
    dist = np.linalg.norm(C - C[idx[0]], axis=1)
    for _ in range(n - 1):
        i = int(dist.argmax())
        idx.append(i)
        dist = np.minimum(dist, np.linalg.norm(C - C[i], axis=1))
    P = C[idx]
    m = min_distance(P)["distance"] if n > 1 else None
    scale = 1.0
    if spacing and m:
        scale = spacing / m * (1 + 1e-9)
        P = centre + (P - centre) * scale
        m = spacing
    size = P.max(axis=0) - P.min(axis=0)
    return [tuple(map(float, p)) for p in P], {
        "count": n, "picked": idx, "scale": round(scale, 4), "min_spacing": None if m is None else round(float(m), 3),
        "size": [round(float(s), 2) for s in size]}


# --------------------------------------------------------------------------- output


def to_3d(points, audience="+X", bottom=20.0, depth=0.0, across=0.0):
    """Stand a 2D figure up in the world so that it reads correctly (not
    mirrored) for people standing on the `audience` side of the show.

    audience: "+X" (default: Skybrush's own QR-code formations face this way,
        +X being the show's "front"), "-X", "+Y", "-Y", or "above" for a figure
        lying flat, seen from the sky with +Y at the top of the picture.
    bottom: altitude in metres of the lowest drone (for "above": of all drones).
    depth: position along the viewing axis; across: sideways shift of the centre.
    """
    us, vs = [p[0] for p in points], [p[1] for p in points]
    cu = (max(us) + min(us)) / 2.0
    v0 = min(vs)
    out = []
    for u, v in points:
        u, v = u - cu, v - v0
        if audience == "+X":
            out.append((depth, across + u, bottom + v))
        elif audience == "-X":
            out.append((depth, across - u, bottom + v))
        elif audience == "-Y":
            out.append((across + u, depth, bottom + v))
        elif audience == "+Y":
            out.append((across - u, depth, bottom + v))
        elif audience == "above":
            out.append((across + u, depth + v - (max(vs) - v0) / 2.0, bottom))
        else:
            raise ValueError("audience must be +X, -X, +Y, -Y or above")
    return out


def place_3d(points, bottom=20.0, depth=0.0, across=0.0, audience="+X"):
    """Put a 3D figure (from fit_cloud, or your own x, y, z points) in the sky:
    centred over (depth, across) like to_3d(), lowest drone at `bottom` metres.
    Its shape and orientation are kept; `audience` only decides which axis is
    depth (+X/-X: x, +Y/-Y: y)."""
    xs, ys, zs = [p[0] for p in points], [p[1] for p in points], [p[2] for p in points]
    cx, cy, z0 = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, min(zs)
    if audience in ("+Y", "-Y"):
        ox, oy = across, depth
    else:
        ox, oy = depth, across
    return [(x - cx + ox, y - cy + oy, z - z0 + bottom) for x, y, z in points]


def min_distance(points):
    """Closest pair in a list of 2D or 3D points: {"distance", "pair"}."""
    pts = [tuple(float(c) for c in p) + (0.0,) * (3 - len(p)) for p in points]
    best, pair = math.inf, None
    try:
        from mathutils import kdtree
        kd = kdtree.KDTree(len(pts))
        for i, p in enumerate(pts):
            kd.insert(p, i)
        kd.balance()
        for i, p in enumerate(pts):
            for _co, j, d in kd.find_n(p, 2):
                if j != i:
                    if d < best:
                        best, pair = d, (i, j)
                    break
    except ImportError:
        for i, a in enumerate(pts):
            for j in range(i + 1, len(pts)):
                d = math.dist(a, pts[j])
                if d < best:
                    best, pair = d, (i, j)
    return {"distance": None if pair is None else best, "pair": pair}


def create_formation(name, points):
    """Create a Skybrush formation holding one marker per point and leave it
    selected in the Formations panel, ready for append_formation_to_storyboard.
    Returns the marker count, the swarm size and the closest marker pair."""
    import bpy
    from sbstudio.plugin.model.formation import ensure_formation_consists_of_points

    scene = bpy.context.scene
    result = bpy.ops.skybrush.create_formation(name=name, contents="EMPTY")
    if "FINISHED" not in result:
        raise RuntimeError(f"create_formation returned {result}")
    coll = scene.skybrush.formations.selected
    ensure_formation_consists_of_points(coll, [tuple(p) for p in points])
    drones = scene.skybrush.settings.drone_collection or bpy.data.collections.get("Drones")
    return {"formation": coll.name, "markers": len(coll.objects),
            "drones": len(drones.objects) if drones else 0,
            "min_spacing": round(min_distance(points)["distance"], 3) if len(points) > 1 else None}


# ------------------------------------------------------ shapes that come from Blender


def curve_paths(objects):
    """2D paths from Blender curve or text objects, or flat meshes: world X to
    the right, world Y up (how Blender's SVG importer and text objects lie).
    Filled shapes give their outlines."""
    import bpy

    depsgraph = bpy.context.evaluated_depsgraph_get()
    paths = []
    for obj in objects:
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        try:
            co = [(obj.matrix_world @ v.co) for v in me.vertices]
            if len(me.polygons):
                use = {}
                for poly in me.polygons:
                    for key in poly.edge_keys:
                        use[key] = use.get(key, 0) + 1
                edges = [k for k, c in use.items() if c == 1]
            else:
                edges = [tuple(e.vertices) for e in me.edges]
            paths += _chain(edges, [(c.x, c.y) for c in co])
        finally:
            ev.to_mesh_clear()
    return paths


def _chain(edges, co):
    link = {}
    for a, b in edges:
        link.setdefault(a, []).append(b)
        link.setdefault(b, []).append(a)
    used, out = set(), []

    def walk(start, nxt):
        path, prev, cur = [start], start, nxt
        used.add(frozenset((start, nxt)))
        while True:
            path.append(cur)
            if cur == start or len(link[cur]) != 2:
                break
            a, b = link[cur]
            step = b if a == prev else a
            if frozenset((cur, step)) in used:
                break
            used.add(frozenset((cur, step)))
            prev, cur = cur, step
        return path

    starts = [v for v in link if len(link[v]) != 2] + list(link)
    for v in starts:
        for w in link[v]:
            if frozenset((v, w)) not in used:
                out.append([co[i] for i in walk(v, w)])
    return out


def font_text_paths(string, font_path=None, resolution=8):
    """Outlines of text set in a real font (Blender's built-in one, or a .ttf /
    .otf file). Use with place_filled() for solid letters or place_on_outline()
    for hollow ones. For small fleets, text() needs far fewer drones."""
    import bpy

    fonts_before = set(bpy.data.fonts)
    curve = bpy.data.curves.new("_sb_text", "FONT")
    obj = bpy.data.objects.new("_sb_text", curve)
    try:
        curve.body = string
        curve.align_x = "CENTER"
        curve.fill_mode = "NONE"
        curve.resolution_u = resolution
        if font_path:
            curve.font = bpy.data.fonts.load(font_path)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        return curve_paths([obj])
    finally:
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)
        for font in list(bpy.data.fonts):      # the built-in font block Blender made for us
            if font not in fonts_before and font.users == 0:
                bpy.data.fonts.remove(font)


def svg_paths(filepath):
    """Outlines of an SVG drawing, using Blender's own SVG importer (no Skybrush
    licence needed). Everything the import creates is removed again."""
    import bpy

    kinds = ("objects", "curves", "collections", "materials")
    before = {k: set(getattr(bpy.data, k)) for k in kinds}
    bpy.ops.import_curve.svg(filepath=filepath)
    new = {k: [d for d in getattr(bpy.data, k) if d not in before[k]] for k in kinds}
    try:
        bpy.context.view_layer.update()
        return curve_paths(new["objects"])
    finally:
        for obj in new["objects"]:
            bpy.data.objects.remove(obj, do_unlink=True)
        for k in ("curves", "collections", "materials"):
            for d in new[k]:
                getattr(bpy.data, k).remove(d)


# ------------------------------------------------------ animations from Blender


_GEOMETRY = ("MESH", "CURVE", "SURFACE", "FONT", "META")


def _geometry_objects(source):
    """The objects whose motion counts, in a fixed order: a collection's
    objects, a list as given, an armature's child meshes, or one object."""
    import bpy

    if isinstance(source, bpy.types.Collection):
        objs = sorted(source.all_objects, key=lambda o: o.name)
    elif isinstance(source, (list, tuple)):
        objs = list(source)
    else:
        objs = [source]
    out = []
    for o in objs:
        if o.type == "ARMATURE":
            kids = sorted((c for c in o.children_recursive if c.type == "MESH"), key=lambda c: c.name)
            if not kids:
                raise ValueError(f"armature {o.name!r} has no mesh under it: pass the mesh it moves")
            out += [k for k in kids if k not in out]
        elif o not in out:
            out.append(o)
    if not out:
        raise ValueError("nothing to sample: pass a mesh object, an armature, a list of objects or a collection")
    return out


def _source_scene(objs):
    import bpy

    current = bpy.context.scene
    if all(o.name in current.objects for o in objs):
        return current
    for s in bpy.data.scenes:
        if all(o.name in s.objects for o in objs):
            return s
    raise ValueError("the source objects are not all in one scene")


def _frame_range(objs, scene):
    """First and last keyed frame of the objects' animation (their armature's
    included), else the scene's frame range."""
    lo, hi = None, None
    for o in objs:
        for holder in (o, o.parent, o.find_armature() if o.type == "MESH" else None):
            ad = getattr(holder, "animation_data", None) if holder else None
            if ad and ad.action:
                a, b = ad.action.frame_range
                lo = a if lo is None else min(lo, a)
                hi = b if hi is None else max(hi, b)
    if lo is None:
        return scene.frame_start, scene.frame_end
    return int(round(lo)), int(round(hi))


def animation_tracks(source, frames=None, step=1):
    """Where every point of an animation is on every frame: the world position
    of each vertex of a mesh (after its armature, shape keys and modifiers,
    which covers rigged characters, Alembic caches and simulations), or the
    origin of each object that has no geometry (keyframed empties).

    source: a mesh object, an armature (its child meshes), a list of objects or
        a collection. A Geometry Nodes result counts if its vertex count stays
        the same on every frame.
    frames: (first, last) frame; default the animation's keyed range.
    step: sample every `step` frames.

    Samples in the scene the source is in (switching the window to it for a
    moment) and puts its frame back. Returns (array frames x points x 3, info)
    with info: frames, fps (the source scene's), step, scene, counts per
    object. Needs numpy."""
    import bpy
    import numpy as np

    objs = _geometry_objects(source)
    scene = _source_scene(objs)
    a, b = frames if frames else _frame_range(objs, scene)
    a, b, step = int(a), int(b), max(1, int(step))
    if b <= a:
        raise ValueError(f"frames {a}..{b}: the animation needs at least two frames")
    window = bpy.context.window
    old_frame = scene.frame_current
    old_scene = window.scene if window else None
    if window and window.scene != scene:
        window.scene = scene
    out, counts = [], None
    try:
        for fr in list(range(a, b + 1, step)) + ([b] if (b - a) % step else []):
            scene.frame_set(fr)
            dg = (bpy.context.evaluated_depsgraph_get() if bpy.context.scene == scene
                  else scene.view_layers[0].depsgraph)
            parts = []
            for o in objs:
                ev = o.evaluated_get(dg)
                mw = np.array(ev.matrix_world)
                me = None
                if o.type in _GEOMETRY:
                    me = ev.to_mesh()
                if me is not None and len(me.vertices):
                    co = np.empty(len(me.vertices) * 3)
                    me.vertices.foreach_get("co", co)
                    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
                else:
                    co = mw[:3, 3][None, :]
                if me is not None:
                    ev.to_mesh_clear()
                parts.append(co)
            now = [len(p) for p in parts]
            if counts is None:
                counts = now
            elif now != counts:
                raise ValueError(f"the point count changes on frame {fr} ({sum(counts)} -> {sum(now)}): drones "
                                 "need points that last the whole clip (realize instances in Geometry Nodes, "
                                 "or bake a fixed set of points)")
            out.append(np.concatenate(parts))
    finally:
        scene.frame_set(old_frame)
        if window and window.scene != old_scene:
            window.scene = old_scene
    return np.array(out), {"frames": [a, b], "fps": scene.render.fps / scene.render.fps_base, "step": step,
                           "scene": scene.name, "objects": {o.name: c for o, c in zip(objs, counts)}}


def pick_tracks(tracks, n, sample_frames=24, max_candidates=20000, seed=1):
    """Indices of n points of an animation (from animation_tracks) that stay
    well apart for the whole clip: farthest-point sampling where the distance
    between two points is the closest they ever come. Points that pass through
    each other (a hand touching the body) are not both picked, so the figure
    can be smaller and slower for the same spacing. Needs numpy."""
    import numpy as np

    T = np.asarray(tracks, dtype=float)
    F, V = T.shape[0], T.shape[1]
    if V < n:
        raise ValueError(f"the animation has {V} points, fewer than the {n} drones: use a denser mesh "
                         "(subdivide) or fewer drones")
    S = T[np.unique(np.linspace(0, F - 1, min(F, sample_frames)).round().astype(int))]
    cand = np.arange(V)
    if V > max_candidates:
        cand = np.sort(np.random.default_rng(seed).choice(V, max_candidates, replace=False))
    C = S[:, cand]                                     # frames x candidates x 3
    centre = C[0].mean(axis=0)
    first = int(np.linalg.norm(C[0] - centre, axis=1).argmax())
    picked = [first]
    dist = np.linalg.norm(C - C[:, first:first + 1], axis=2).min(axis=0)
    for _ in range(n - 1):
        i = int(dist.argmax())
        picked.append(i)
        dist = np.minimum(dist, np.linalg.norm(C - C[:, i:i + 1], axis=2).min(axis=0))
    return [int(cand[i]) for i in picked]


def track_min_distance(tracks):
    """Closest two points come on any frame of tracks (frames x points x 3):
    {"distance", "frame" (index into tracks), "pair"}."""
    best = {"distance": math.inf, "frame": None, "pair": None}
    for k, frame in enumerate(tracks):
        m = min_distance(frame)
        if m["distance"] is not None and m["distance"] < best["distance"]:
            best = {"distance": m["distance"], "frame": k, "pair": m["pair"]}
    return best


def _srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _material_color(mat, uv, cache):
    """Linear color of a material: the image on its Base Color (sampled at uv),
    else that socket's color, else the viewport color."""
    if mat is None:
        return None
    if mat.use_nodes and mat.node_tree:
        for node in mat.node_tree.nodes:
            if node.type not in ("BSDF_PRINCIPLED", "BSDF_DIFFUSE", "EMISSION"):
                continue
            sock = node.inputs.get("Base Color") or node.inputs.get("Color")
            if sock is None:
                continue
            if sock.is_linked:
                src = sock.links[0].from_node
                if src.type == "TEX_IMAGE" and src.image is not None and uv is not None:
                    img = src.image
                    if img.name not in cache:
                        import numpy as np
                        px = np.empty(img.size[0] * img.size[1] * img.channels, dtype=np.float32)
                        img.pixels.foreach_get(px)
                        cache[img.name] = (px.reshape(img.size[1], img.size[0], img.channels),
                                           img.colorspace_settings.name == "sRGB")
                    px, is_srgb = cache[img.name]
                    h, w = px.shape[0], px.shape[1]
                    x = int((uv[0] % 1.0) * (w - 1))
                    y = int((uv[1] % 1.0) * (h - 1))
                    rgb = [float(c) for c in px[y, x, :3]]
                    return tuple(_srgb_to_linear(c) for c in rgb) if is_srgb else tuple(rgb)
                continue
            return tuple(float(c) for c in sock.default_value[:3])
    return tuple(float(c) for c in mat.diffuse_color[:3])


def track_colors(source, indices, max_colors=6):
    """The colors of the picked points of an animation (indices from
    pick_tracks), taken from the mesh: its color attribute, else the image or
    color on its materials' Base Color. Grouped into at most max_colors
    colors, so each can be one light. Returns {"#RRGGBB": [positions in
    indices]} (sRGB hex; sc.srgb turns it back into a light color); points
    without a color (empties) are left out."""
    import bpy
    import numpy as np

    objs = _geometry_objects(source)
    dg = bpy.context.evaluated_depsgraph_get()
    cols, offset, cache = {}, 0, {}
    want = {int(v): k for k, v in enumerate(indices)}
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh() if o.type in _GEOMETRY else None
        if me is None or not len(me.vertices):          # counted as one point, as in animation_tracks
            if me is not None:
                ev.to_mesh_clear()
            offset += 1
            continue
        try:
            nv = len(me.vertices)
            mine = {v - offset: k for v, k in want.items() if offset <= v < offset + nv}
            attr = me.color_attributes.active_color if me.color_attributes else None
            loop_of = {}
            for poly in me.polygons:
                for li in poly.loop_indices:
                    vi = me.loops[li].vertex_index
                    if vi in mine and vi not in loop_of:
                        loop_of[vi] = (li, poly.material_index)
            uvl = me.uv_layers.active
            for vi, k in mine.items():
                c = None
                li, mi = loop_of.get(vi, (None, 0))
                if attr is not None:
                    if attr.domain == "POINT":
                        c = tuple(attr.data[vi].color[:3])
                    elif li is not None:
                        c = tuple(attr.data[li].color[:3])
                if c is None:
                    mat = o.material_slots[mi].material if mi < len(o.material_slots) else None
                    uv = tuple(uvl.data[li].uv) if (uvl is not None and li is not None) else None
                    c = _material_color(mat, uv, cache)
                if c is not None:
                    cols[k] = c
        finally:
            ev.to_mesh_clear()
        offset += nv
    return group_colors(cols, max_colors)


def group_colors(cols, max_colors=6):
    """Group colors into at most max_colors, so each can be one light.
    cols: {key: linear (r, g, b)}. Returns {"#RRGGBB": [keys]} (sRGB hex;
    sc.srgb turns it back into a light color)."""
    import numpy as np

    if not cols:
        return {}
    keys = sorted(cols)
    X = np.array([cols[k] for k in keys])
    centres = X[[0]]
    while len(centres) < min(max_colors, len(X)):          # farthest-first seeds, then a few k-means rounds
        d = np.linalg.norm(X[:, None] - centres[None], axis=2).min(axis=1)
        if d.max() < 0.02:
            break
        centres = np.vstack([centres, X[int(d.argmax())]])
    for _ in range(10):
        lab = np.linalg.norm(X[:, None] - centres[None], axis=2).argmin(axis=1)
        centres = np.array([X[lab == j].mean(axis=0) if (lab == j).any() else centres[j]
                            for j in range(len(centres))])
    lab = np.linalg.norm(X[:, None] - centres[None], axis=2).argmin(axis=1)

    def hx(rgb):
        enc = [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in np.clip(rgb, 0, 1)]
        return "#" + "".join(f"{round(c * 255):02X}" for c in enc)

    out = {}
    for j in range(len(centres)):
        members = [keys[i] for i in range(len(keys)) if lab[i] == j]
        if members:
            out.setdefault(hx(centres[j]), []).extend(members)
    return out
