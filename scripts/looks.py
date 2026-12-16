"""Looks: designed, moving color for a drone show. Runs inside Blender.

    import looks as lk
    cfg["looks"].append(lk.look("Heart glow", "Heart", [
        lk.gradient("rose", along="up", drift_s=10),     # a palette across the figure, drifting
        lk.sweep("white", along=60, every_s=6),            # a glint passing over it
        lk.sparkle(per_second=0.1),                        # glitter
    ], lead_s=2))

A look is a stack of layers on one part of the storyboard: a formation's hold
("Heart"), a flight between two parts ("Heart -> Star"), "Takeoff", "Return
to home" or "Landing". build_show works out every drone's color on every
frame from where the drone is as the spectators see it, and plays the
result through one Skybrush light effect named after the look (an image: one
row per drone, one column per frame). Lights (show_config.light) and a
figure's own colors lie underneath; looks are made after them, in cfg order,
so a later look lies on top of an earlier one.

Layers, bottom to top. Color layers paint over what is below them:
  solid()     one color
  by_part()   every part of the figure its own color (strands, segments, rings...)
  gradient()  a palette spread across the figure, still or drifting
  noise()     a palette in soft, slowly changing patches (aurora, water)
  fire()      flickering flames rising through the figure
  cycle()     every drone through the palette's colors together, or in a wave
  sweep()     a band of light passing over the figure (a glint)
  wipe()      a new color sweeping across, once
  ripple()    rings spreading from a point
  chase()     comets running along the outline
  sparkle()   brief random flashes on single drones (glitter)
  flash()     every drone flashing at given moments (beats, accents)
  burst()     a firework: drones igniting outwards, burning white-gold-red, dying out
  trail()     color by how fast each drone flies (for transitions)
Brightness layers dim or brighten what is below them:
  twinkle()   each drone dipping at its own moments, like stars
  breathe()   the whole figure (or a wave through it) growing dim and bright
  reveal()    drones lighting up one after another: the figure draws itself
  vanish()    drones going dark one after another
  dim()       a fixed brightness
A look made only of brightness layers darkens what lies under it (a twinkle
over a figure's own colors).

Directions, `along=`, as the spectators see the figure: "right" (left to
right), "left", "up", "down", an angle in degrees (0 = to the right, 90 =
up), "radial" (centre outwards), "in" (edges inwards), "around" (clockwise
from the top), "outline" (the order of the formation's points: along the
outline for place_on_outline figures), "random".

Times (`start_s`, `at_s`, `at`) are seconds from the start of the part the
look is on: a lead (lead_s) runs at negative times.

Colors are written as people write them: '#RRGGBB', a name from PALETTES'
colors (COLORS), or (r, g, b) in 0..1 sRGB. Palettes are a name from
PALETTES or a list of colors.

  look()         one look for cfg["looks"]
  recipe()       a ready-made look's layers (RECIPES: glow, glint, shimmer, chase, heartbeat,
                 aurora, fire, ocean, rainbow, parts, reveal, firework, comet, spark)
  bake()         make every look's light effect (build_show calls it)
  problems()     what in cfg["looks"] would fail
  light_fps()    the light_output_fps an export needs to keep the looks' fastest changes
  PALETTES, COLORS, palette_preview()
"""

import math

import numpy as np

# ---------------------------------------------------------------------- palettes

COLORS = {
    "white": "#FFFFFF", "warm white": "#FFE2B8", "cool white": "#DDEBFF",
    "red": "#FF0000", "crimson": "#FF0030", "rose": "#FF2E6E", "pink": "#FF5AB4",
    "magenta": "#FF00D8", "violet": "#9B30FF", "purple": "#7A00FF", "indigo": "#4A30FF",
    "blue": "#1A5CFF", "azure": "#0090FF", "sky": "#40C8FF", "cyan": "#00FFFF",
    "teal": "#00FFB0", "mint": "#60FFC0", "green": "#00FF20", "lime": "#90FF00",
    "yellow": "#FFEE00", "gold": "#FFB800", "amber": "#FF9000", "orange": "#FF5A00",
    "ember": "#FF2A00", "black": "#000000",
}

# Palettes for LEDs at night: saturated, bright hues that stay clean when
# mixed. Greys and browns don't exist in the sky (they read as dim white or
# dim orange), and pure blue is the dimmest LED color, so blues lean towards
# azure or carry a white or cyan partner. Listed from the first stop to the last.
PALETTES = {
    # warm
    "fire": ["#7A0500", "#FF1E00", "#FF5A00", "#FFA000", "#FFE48A"],
    "sunset": ["#6A00FF", "#FF2E8A", "#FF5A00", "#FFB800"],
    "gold": ["#FF7A00", "#FFB800", "#FFE07A", "#FFF6DC"],
    "rose": ["#FF0040", "#FF2E8A", "#FF8AC8", "#FFE6F2"],
    "love": ["#C8002A", "#FF0040", "#FF5AB4", "#FFFFFF"],
    "amber": ["#FF3A00", "#FF9000", "#FFD27A"],
    # cool
    "ocean": ["#0050FF", "#0090FF", "#00E0FF", "#C8FFFF"],
    "ice": ["#2A6AFF", "#40C8FF", "#BDEBFF", "#FFFFFF"],
    "aurora": ["#00FF6A", "#00FFC8", "#00A0FF", "#7A2CFF"],
    "night": ["#2A3CFF", "#6A1CFF", "#00A0FF"],
    "galaxy": ["#3A2CFF", "#8A00FF", "#FF00C8", "#FFC8F0"],
    "forest": ["#00C830", "#60FF00", "#C8FF40", "#FFE600"],
    # contrasts
    "neon": ["#FF00C8", "#7A00FF", "#00E5FF"],
    "candy": ["#FF4FD8", "#9A5BFF", "#4FD8FF", "#FFFFFF"],
    "royal": ["#4A3CFF", "#9B30FF", "#FFB800"],
    "tropic": ["#00FFB0", "#FFEE00", "#FF2E8A"],
    "electric": ["#0058FF", "#00FFFF", "#FFFFFF"],
    "spectrum": ["#FF0000", "#FF8000", "#FFEE00", "#00FF20", "#00FFFF", "#0040FF", "#9B30FF", "#FF00D8"],
    # light
    "pearl": ["#FFE2B8", "#FFFFFF", "#DDEBFF"],
    "champagne": ["#FFB800", "#FFE2B8", "#FFFFFF"],
    # for trail() (slow to fast) and burst() (ignition to burnt out)
    "comet": ["#0A0630", "#2A50FF", "#80E0FF", "#FFFFFF"],
    "spark": ["#200500", "#FF3A00", "#FFB800", "#FFFFFF"],
    "firework": ["#FFFFFF", "#FFF0B0", "#FFB000", "#FF4A00", "#8A1000", "#000000"],
    "willow": ["#FFFFFF", "#FFE2B8", "#FFB800", "#C86A00", "#000000"],
    "peony": ["#FFFFFF", "#FF8AC8", "#FF0040", "#6A0030", "#000000"],
}


def _rgb(color):
    """sRGB 0..1 from '#RRGGBB', a COLORS name, or (r, g, b) in 0..1 (or 0..255)."""
    if isinstance(color, str):
        h = COLORS.get(color.lower().strip(), color).lstrip("#")
        if len(h) != 6:
            raise ValueError(f"unknown color {color!r}: use '#RRGGBB' or one of {sorted(COLORS)}")
        return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])
    c = np.array([float(x) for x in list(color)[:3]])
    return c / 255.0 if c.max() > 1.0 else c


def palette(p):
    """Colors of a palette (a PALETTES name or a list of colors), as an array
    of sRGB rows in 0..1."""
    if isinstance(p, str):
        if p.lower() in PALETTES:
            p = PALETTES[p.lower()]
        else:
            p = [p]
    return np.array([_rgb(c) for c in p])


def _linear(srgb):
    c = np.clip(srgb, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _ramp(pal, f, cyclic=False, hard=False):
    """Colors (sRGB) at positions f (any shape) along a palette. cyclic wraps f
    and blends the last color back into the first."""
    cols = np.asarray(pal, dtype=float)
    f = np.asarray(f, dtype=float)
    if len(cols) == 1:
        return np.broadcast_to(cols[0], f.shape + (3,)).copy()
    if cyclic:
        cols = np.vstack([cols, cols[:1]])
        f = np.mod(f, 1.0)
    else:
        f = np.clip(f, 0.0, 1.0)
    k = len(cols) - 1
    if hard:
        idx = np.minimum((f * (k + (0 if cyclic else 1))).astype(int), k - (1 if cyclic else 0))
        return cols[idx]
    x = f * k
    i = np.minimum(np.floor(x).astype(int), k - 1)
    w = (x - i)[..., None]
    w = w * w * (3 - 2 * w)                       # smoothstep: no visible joints between stops
    return cols[i] * (1 - w) + cols[i + 1] * w


def palette_preview():
    """{name: [hex, ...]} of every palette, to show the user the choice."""
    return {k: list(v) for k, v in PALETTES.items()}


# ------------------------------------------------------------------------ layers

_COLOR_LAYERS = {"solid", "gradient", "noise", "fire", "cycle", "sweep", "wipe", "ripple", "chase", "sparkle",
                 "flash", "burst", "trail", "by_part"}
_GAIN_LAYERS = {"twinkle", "breathe", "reveal", "vanish", "dim"}


def _col(c):
    return c if isinstance(c, str) else [float(x) for x in c]


def _pal(p):
    """A palette as stored: a PALETTES name, or a list of colors. A single
    color (a name, '#RRGGBB' or one (r, g, b)) becomes a list of one."""
    if isinstance(p, str):
        return p if p.lower() in PALETTES else [p]
    p = list(p)
    if p and isinstance(p[0], (int, float)):
        return [_col(p)]
    return [_col(c) for c in p]


def by_part(colors=None, palette="spectrum"):
    """Every part of the figure in a color of its own: the parts its formation
    names (a kinetic design's strands, segments, rings or arms; fp parts; a
    model's colors). colors: {part: color}, or a list given to the parts in
    turn (["gold", "violet"] alternates them: a turning globe in alternating
    segments shows its turn far better than one color); without colors the
    palette is spread over the parts. Drones in no part keep the layers
    beneath. On a flight, the parts of the formation it flies to."""
    if isinstance(colors, dict):
        cols = {str(k): _col(v) for k, v in colors.items()}
    elif colors is not None:
        cols = [_col(c) for c in colors]
    else:
        cols = None
    return {"kind": "by_part", "colors": cols, "palette": _pal(palette)}


def solid(color):
    """One color everywhere."""
    return {"kind": "solid", "color": _col(color)}


def gradient(palette="ocean", along="up", drift_s=None, repeat=1.0, hard=False):
    """The palette spread across the figure along a direction (see the module
    docstring), first color at the start. drift_s: seconds for the colors to
    flow once across the figure (negative: the other way); the palette then
    wraps round, so it flows without a seam. repeat: how many times the
    palette fits across. hard: bands with sharp edges instead of blends."""
    return {"kind": "gradient", "palette": _pal(palette), "along": along, "drift_s": drift_s,
            "repeat": float(repeat), "hard": bool(hard)}


def noise(palette="aurora", scale=1.0, drift_s=12.0, along="up", seed=1):
    """The palette in soft patches that drift and change shape: an aurora,
    water, a nebula. scale: patches across the figure (1 = about two).
    drift_s: seconds for the pattern to travel once across the figure."""
    return {"kind": "noise", "palette": _pal(palette), "scale": float(scale), "drift_s": drift_s,
            "along": along, "seed": int(seed)}


def fire(palette="fire", speed=1.0, height=0.8, seed=2):
    """Flames: hot at the bottom, darker red tongues licking upwards, every
    drone flickering a little. speed: how fast the flames rise (1 = about
    one figure height in 3 s). height: how far up the hot colors reach (0..1)."""
    return {"kind": "fire", "palette": _pal(palette), "speed": float(speed), "height": float(height),
            "seed": int(seed)}


def cycle(palette="neon", every_s=3.0, fade_s=1.0, along=None, spread=0.0, start_s=0.0):
    """Every drone through the palette's colors, one color every `every_s`
    seconds with fade_s crossfades. With `along` and spread (0..1), the
    change travels across the figure as a wave instead of happening at once."""
    return {"kind": "cycle", "palette": _pal(palette), "every_s": float(every_s), "fade_s": float(fade_s),
            "along": along, "spread": float(spread), "start_s": float(start_s)}


def sweep(color="white", along="right", every_s=5.0, width=0.18, pause=0.4, start_s=0.0, count=None):
    """A soft band of `color` passing over the figure along a direction, one
    pass every `every_s` seconds; `pause` is the share of that time it is
    away. width: the band's share of the figure. count: passes (None = for
    the whole look)."""
    return {"kind": "sweep", "color": _col(color), "along": along, "every_s": float(every_s),
            "width": float(width), "pause": float(pause), "start_s": float(start_s), "count": count}


def wipe(color="white", at_s=0.0, duration_s=2.0, along="right", edge=0.15):
    """A new color (or a palette, spread along the same direction) sweeping
    across the figure once, from at_s over duration_s, and staying. Before the
    edge passes, the layers below show."""
    return {"kind": "wipe", "palette": _pal(color), "at_s": float(at_s), "duration_s": float(duration_s),
            "along": along, "edge": float(edge)}


def ripple(color="white", center="center", every_s=3.0, width=0.14, start_s=0.0, count=None):
    """Rings of `color` spreading from a point of the figure ("center",
    "bottom", "top", "left", "right", or (u, v) in 0..1 across and up), one
    every `every_s` seconds, fading as they grow."""
    return {"kind": "ripple", "color": _col(color), "center": center, "every_s": float(every_s),
            "width": float(width), "start_s": float(start_s), "count": count}


def chase(color="white", along="outline", laps_s=6.0, tail=0.25, heads=1, palette=None):
    """Comets running along the figure: `heads` of them, evenly spaced, one lap
    every `laps_s` seconds (negative: the other way), each with a fading tail
    `tail` of the lap long. With a palette, the tail runs through its colors
    from the last (at the head) to the first."""
    return {"kind": "chase", "color": _col(color), "along": along, "laps_s": float(laps_s),
            "tail": float(tail), "heads": int(heads), "palette": None if palette is None else _pal(palette)}


def sparkle(color="white", per_second=0.12, flash_s=0.3, seed=3):
    """Glitter: single drones flashing `color` at random moments, each about
    `per_second` times a second (0.1 on 100 drones: ten flashes a second
    across the figure), each flash fading over flash_s. Use it as an accent
    (a finale, a figure's high point): glitter everywhere all the time looks
    cheap."""
    return {"kind": "sparkle", "color": _col(color), "per_second": float(per_second), "flash_s": float(flash_s),
            "seed": int(seed)}


def flash(color="white", at=None, every_s=None, start_s=0.0, decay_s=0.6, along=None, travel_s=0.0):
    """Every drone flashing `color` and fading back over decay_s: at the
    moments in `at` (seconds, e.g. beats of the music) or every `every_s`
    seconds from start_s. With `along` and travel_s, the flash travels
    across the figure in that time instead of hitting everywhere at once.
    Flashes come at most 3 a second (problems() refuses faster): faster
    flashing of a whole figure can set off seizures in people with
    photosensitive epilepsy."""
    return {"kind": "flash", "color": _col(color), "at": None if at is None else [float(t) for t in at],
            "every_s": every_s, "start_s": float(start_s), "decay_s": float(decay_s), "along": along,
            "travel_s": float(travel_s)}


def burst(palette="firework", at_s=0.0, spread_s=0.8, life_s=2.5, along="radial", every_s=None, count=None):
    """A firework: the drones ignite one after another from the centre outwards
    (`along`, over spread_s seconds), each burning through the palette (white,
    gold, orange, red, out) over life_s, from at_s; every_s repeats it (count
    times, or for the whole look). Best on a figure that opens outwards (a
    globe, a ring, a starburst) or during a flight that spreads the drones."""
    return {"kind": "burst", "palette": _pal(palette), "at_s": float(at_s), "spread_s": float(spread_s),
            "life_s": float(life_s), "along": along, "every_s": every_s, "count": count}


def trail(palette="comet", top_speed=None):
    """Color by speed: a drone standing still shows the palette's first color
    and one flying at top_speed (m/s; default: the fastest in this part) its
    last. On a transition, the drones that travel furthest light up like
    comets."""
    return {"kind": "trail", "palette": _pal(palette), "top_speed": top_speed}


def twinkle(depth=0.6, per_second=0.4, seed=4):
    """Each drone dipping in brightness at its own moments, like stars:
    `depth` is how far it dips (0..1), `per_second` how often."""
    return {"kind": "twinkle", "depth": float(depth), "per_second": float(per_second), "seed": int(seed)}


def breathe(low=0.4, every_s=4.0, along=None, waves=1.0):
    """Brightness rising and falling between `low` and full, once every
    `every_s` seconds (a bar of the music suits it); with `along`, a wave of
    it running across the figure (`waves` crests at a time). Keep `low`
    above about 0.3: a figure that goes fully dark stops reading as one."""
    return {"kind": "breathe", "low": float(low), "every_s": float(every_s), "along": along,
            "waves": float(waves)}


def reveal(order="outline", duration_s=3.0, start_s=0.0, soft_s=0.4):
    """Drones lighting up one after another in `order` (any direction, as for
    along), from start_s over duration_s, each fading in over soft_s: the
    figure draws itself. Dark before."""
    return {"kind": "reveal", "order": order, "duration_s": float(duration_s), "start_s": float(start_s),
            "soft_s": float(soft_s)}


def vanish(order="outline", duration_s=3.0, at_s=None, soft_s=0.4):
    """Drones going dark one after another in `order`, from at_s over
    duration_s (default: ending with the part)."""
    return {"kind": "vanish", "order": order, "duration_s": float(duration_s), "at_s": at_s,
            "soft_s": float(soft_s)}


def dim(level=0.5):
    """A fixed brightness, 0..1 as it looks (0.5 looks half as bright)."""
    return {"kind": "dim", "level": float(level)}


def look(name, attach_to, layers, markers=None, formation=None, lead_s=0.0, tail_s=0.0, fade_s=1.0,
         blend=None, influence=1.0):
    """One look for cfg["looks"].

    attach_to: a formation ("Heart"), a flight between two consecutive parts
        ("Heart -> Star"), "Takeoff" (the climb from the ground), "Return to
        home" (the flight back above the grid) or "Landing" (the descent).
    layers: the layer functions above, bottom to top.
    markers / formation: only the drones on part of a formation (a part name
        from its parts, or point indices), as for show_config.light.
    lead_s / tail_s: start earlier / end later than the part, e.g. to light
        a figure while its drones arrive. fade_s: fade in and out.
    blend: how it lies on what is underneath: "NORMAL" (default), "SCREEN"
        (only brightens), "MULTIPLY" (only darkens; the default for a look of
        brightness layers alone), or any Skybrush blend mode."""
    spec = {"name": str(name), "attach_to": str(attach_to), "layers": list(layers),
            "lead_s": float(lead_s), "tail_s": float(tail_s), "fade_s": float(fade_s),
            "influence": float(influence)}
    if blend:
        spec["blend"] = blend
    if markers is not None:
        spec["markers"] = markers if isinstance(markers, str) else [int(i) for i in markers]
        spec["formation"] = formation or attach_to.split(" -> ")[0]
    return spec


# ----------------------------------------------------------------------- recipes

def _recipe_layers(name, pal, beat):
    b = beat or 1.0
    if name == "glow":
        return [gradient(pal or "sunset", "up", drift_s=8 * b), breathe(0.6, every_s=4 * b)]
    if name == "glint":
        return [gradient(pal or "gold", "up"), sweep("white", 60, every_s=4 * b, width=0.12)]
    if name == "shimmer":
        return [gradient(pal or "champagne", "right"), twinkle(0.5, per_second=0.6), sparkle(per_second=0.04)]
    if name == "chase":
        return [solid(palette(pal or "ice")[0].tolist()), chase(palette=pal or "ice", heads=2, laps_s=8 * b, tail=0.15)]
    if name == "heartbeat":
        return [gradient(pal or "love", "up", drift_s=6 * b), flash("white", every_s=2 * b, decay_s=0.45)]
    if name == "aurora":
        return [noise(pal or "aurora", drift_s=10 * b, along="right"), breathe(0.55, every_s=6 * b, along="right")]
    if name == "fire":
        return [fire(pal or "fire"), sparkle("gold", per_second=0.04)]
    if name == "ocean":
        return [gradient(pal or "ocean", "right", drift_s=6 * b, repeat=2), breathe(0.5, every_s=4 * b, along="right")]
    if name == "rainbow":
        return [gradient(pal or "spectrum", "around", drift_s=10 * b)]
    if name == "parts":
        cols = palette(pal or "royal")
        return [by_part([cols[0].tolist(), cols[-1].tolist()]), sweep("white", "right", every_s=5 * b, width=0.12)]
    if name == "reveal":
        return [gradient(pal or "sunset", "up"), reveal("outline", 4 * b)]
    if name == "firework":
        return [gradient(pal or "gold", "radial"), burst("firework", at_s=1.0, every_s=4 * b),
                sparkle(per_second=0.08)]
    if name == "comet":
        return [trail(pal or "comet")]
    if name == "spark":
        return [trail(pal or "spark")]
    raise ValueError(f"unknown recipe {name!r}: one of {sorted(RECIPES)}")


RECIPES = {
    "glow": "the palette rising slowly through the figure, breathing (any figure; default sunset)",
    "glint": "metallic: a palette by height with a white glint sweeping across every 4 s (logos, emblems; gold)",
    "shimmer": "soft twinkling over a palette, the odd glitter (elegant holds, weddings; champagne)",
    "chase": "comets running round the outline over a base color (outline figures, rings; ice)",
    "heartbeat": "a palette flowing upwards, the whole figure flashing white on the beat (hearts; love)",
    "aurora": "soft patches drifting sideways, a slow wave of brightness (calm, night skies; aurora)",
    "fire": "flames flickering upwards with sparks (fire, energy, phoenix; fire)",
    "ocean": "bands of blue rolling across, a wave of brightness following (water, waves; ocean)",
    "rainbow": "the spectrum turning round the figure (celebration, pride, children)",
    "parts": "a kinetic figure's parts in two alternating colors, a white glint passing (helix, globe, rings; royal)",
    "reveal": "the figure drawing itself along its outline in a palette by height (an entrance; sunset)",
    "firework": "a gold figure bursting into firework colors every 4 s, with glitter (finales; gold)",
    "comet": "for flights: slow drones deep blue, fast ones white, like comets (comet)",
    "spark": "for flights: slow drones ember red, fast ones white-gold, like sparks (spark)",
}


def recipe(name, palette=None, beat_s=None):
    """A ready-made look: the layers of one of RECIPES, in the given palette
    (or its own). beat_s: the music's beat (60 / BPM): every rhythm in it
    (flashes, breaths, glints, drift) becomes a whole number of beats, as at
    120 BPM (beat_s=0.5) the defaults are. Use it as it is, or add layers:
    lk.look("Heart", "Heart", lk.recipe("heartbeat") + [lk.sparkle()])."""
    beat = None if beat_s is None else float(beat_s) / 0.5
    return _recipe_layers(name, palette, beat)


# ------------------------------------------------------------------- evaluation


def _smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


class _Context:
    """What the layers know about a look's drones: where each one is on every
    frame as the spectators see it, its place in the formation, a random
    number of its own, how fast it flies."""

    def __init__(self, positions, right, up, t, part_s, order, mask, fps, seed):
        self.positions = positions       # frames x drones x 3, show frame (m)
        self.uv = np.stack([positions @ right, positions @ up], axis=2)   # metres right and up, as seen
        uv = self.uv
        self.t = t                       # frames: seconds from the part's start
        self.part_s = part_s             # the part's length in seconds
        self.mask = mask                 # drones the look is on
        self.fps = fps
        self.rng = np.random.default_rng(seed)
        self.rand = np.random.default_rng(seed + 7919).random(uv.shape[1])
        on = uv[:, mask] if mask.any() else uv
        flat = on.reshape(-1, 2)
        self.lo, self.hi = flat.min(axis=0), flat.max(axis=0)
        self.centre = (self.lo + self.hi) / 2
        self.size = float(max(self.hi[0] - self.lo[0], self.hi[1] - self.lo[1], 1e-6))
        n = uv.shape[1]
        self.order = np.linspace(0.0, 1.0, n) if order is None else np.asarray(order, dtype=float)
        self.part_names, self.part_of = [], np.full(n, -1)      # the formation's parts, set by bake
        self._speed = None

    @property
    def speed(self):
        if self._speed is None:
            d = np.linalg.norm(np.diff(self.positions, axis=0), axis=2) * self.fps
            self._speed = np.vstack([d[:1], d]) if len(d) else np.zeros(self.uv.shape[:2])
        return self._speed

    def fraction(self, along, static=False):
        """0..1 for every drone on every frame along a direction, measured over
        the look's drones on all its frames (frames x drones), or for every
        drone where it is at the part's start (static=True: drones)."""
        uv = self.uv
        if static:
            k = int(np.clip(np.searchsorted(self.t, 0.0), 0, len(self.t) - 1))
            uv = uv[k:k + 1]
        if along in (None, "none"):
            out = np.zeros(uv.shape[:2])
        elif along == "outline":
            out = np.broadcast_to(self.order, uv.shape[:2]).copy()
        elif along == "random":
            out = np.broadcast_to(self.rand, uv.shape[:2]).copy()
        elif along in ("radial", "in", "out", "center", "centre", "edges"):
            r = np.linalg.norm(uv - self.centre, axis=2)
            rmax = max(float(np.linalg.norm(self.uv[:, self.mask] - self.centre, axis=2).max())
                       if self.mask.any() else 1.0, 1e-6)
            out = r / rmax
            if along in ("in", "edges"):
                out = 1.0 - out
        elif along == "around":
            d = uv - self.centre
            out = np.mod((np.pi / 2 - np.arctan2(d[..., 1], d[..., 0])) / (2 * np.pi), 1.0)
        else:
            deg = {"right": 0.0, "up": 90.0, "left": 180.0, "down": 270.0}.get(along, along)
            try:
                a = math.radians(float(deg))
            except (TypeError, ValueError):
                raise ValueError(f"unknown direction {along!r}: right, left, up, down, an angle, radial, in, "
                                 "around, outline or random")
            direction = np.array([math.cos(a), math.sin(a)])
            proj = uv @ direction
            allp = self.uv[:, self.mask] @ direction if self.mask.any() else self.uv @ direction
            lo, hi = float(allp.min()), float(allp.max())
            out = (proj - lo) / max(hi - lo, 1e-6)
        return out[0] if static else out


def _paint(rgb, alpha, color, a):
    """Lay color (sRGB, ... x 3) with coverage a over (rgb, alpha) in place."""
    a = np.clip(a, 0.0, 1.0)[..., None]
    rgb *= (1 - a)
    rgb += np.asarray(color) * a
    alpha[...] = alpha + a[..., 0] * (1 - alpha)


def _layer(ctx, L, shape):
    """(color sRGB frames x drones x 3, coverage frames x drones) for a color
    layer, or (None, gain frames x drones) for a brightness layer."""
    k = L["kind"]
    t = ctx.t[:, None]
    D, N = shape
    ones = np.ones(shape)
    if k == "solid":
        return np.broadcast_to(_rgb(L["color"]), shape + (3,)), ones
    if k == "by_part":
        names = ctx.part_names
        rgb, cov = np.zeros((N, 3)), np.zeros(N)
        cols = L["colors"]
        for j, pn in enumerate(names):
            if isinstance(cols, dict):
                if pn not in cols:
                    continue
                c = _rgb(cols[pn])
            elif cols:
                c = _rgb(cols[j % len(cols)])
            else:
                c = _ramp(palette(L["palette"]), np.array([j / max(len(names) - 1, 1)]))[0]
            on = ctx.part_of == j
            rgb[on], cov[on] = c, 1.0
        return np.broadcast_to(rgb, shape + (3,)), np.broadcast_to(cov, shape)
    if k == "gradient":
        f = ctx.fraction(L["along"]) * L["repeat"]
        cyclic = bool(L["drift_s"]) or L["repeat"] != 1.0
        if L["drift_s"]:
            f = f - t / L["drift_s"]
        return _ramp(palette(L["palette"]), f, cyclic=cyclic, hard=L["hard"]), ones
    if k in ("noise", "fire"):
        rng = np.random.default_rng(L["seed"])
        uv = (ctx.uv - ctx.centre) / ctx.size                 # about -0.5..0.5 across the figure
        if k == "noise":
            deg = {"right": 0.0, "up": 90.0, "left": 180.0, "down": 270.0}.get(L["along"], L["along"])
            a = math.radians(float(deg)) if isinstance(deg, (int, float)) else math.pi / 2
            vel = np.array([math.cos(a), math.sin(a)]) / L["drift_s"] if L["drift_s"] else np.zeros(2)
            kmag, waves, morph = 2 * math.pi * 1.1 * L["scale"], 5, 0.08
        else:
            vel = np.array([0.0, 0.33 * L["speed"]])
            kmag, waves, morph = 2 * math.pi * 1.6, 6, 0.6 * L["speed"]
        n = np.zeros(shape)
        for _ in range(waves):
            th = rng.uniform(0, 2 * math.pi)
            kk = kmag * rng.uniform(0.6, 1.5) * np.array([math.cos(th), math.sin(th)])
            om = morph * rng.uniform(-1, 1) * 2 * math.pi
            n += np.sin((uv - vel * t[..., None]) @ kk + om * t + rng.uniform(0, 2 * math.pi))
        n /= math.sqrt(waves / 2)                              # about -1..1
        if k == "noise":
            return _ramp(palette(L["palette"]), 0.5 + 0.4 * n), ones
        v = ctx.fraction("up")
        flick = 0.12 * np.sin(2 * math.pi * (3.0 * L["speed"] * (1 + ctx.rand) * t + 6 * ctx.rand))
        f = 1.0 - v / max(L["height"], 0.05) * 0.85 + 0.28 * n + flick
        return _ramp(palette(L["palette"]), f), ones
    if k == "cycle":
        x = (t - L["start_s"]) / L["every_s"] + L["spread"] * (ctx.fraction(L["along"]) if L["along"] else 0.0)
        whole = np.floor(x)
        fade = min(max(L["fade_s"] / L["every_s"], 1e-3), 1.0)
        frac = _smoothstep((x - whole - (1 - fade)) / fade)
        pal = palette(L["palette"])
        pos = (whole + frac) / len(pal)
        return _ramp(pal, pos, cyclic=True), ones
    if k == "sweep":
        f = ctx.fraction(L["along"])
        w, pause = max(L["width"], 1e-3), min(max(L["pause"], 0.0), 0.95)
        x = (t - L["start_s"]) / L["every_s"]
        phase = np.mod(x, 1.0) / (1.0 - pause)
        centre = phase * (1 + 2 * w) - w
        a = np.clip(1 - np.abs(f - centre) / w, 0, 1) ** 2
        a = a * (x >= 0) * (phase <= 1.0)
        if L["count"] is not None:
            a = a * (x < L["count"])
        return np.broadcast_to(_rgb(L["color"]), shape + (3,)), a
    if k == "wipe":
        f = ctx.fraction(L["along"])
        e = max(L["edge"], 1e-3)
        front = np.clip((t - L["at_s"]) / max(L["duration_s"], 1e-3), 0, 1) * (1 + e)
        a = _smoothstep((front - f) / e)
        return _ramp(palette(L["palette"]), f), a
    if k == "ripple":
        c = L["center"]
        named = {"center": (0.5, 0.5), "centre": (0.5, 0.5), "bottom": (0.5, 0.0), "top": (0.5, 1.0),
                 "left": (0.0, 0.5), "right": (1.0, 0.5)}
        fu, fv = named.get(c, c) if isinstance(c, str) else c
        p = ctx.lo + (ctx.hi - ctx.lo) * np.array([fu, fv])
        r = np.linalg.norm(ctx.uv - p, axis=2)
        on = ctx.uv[:, ctx.mask] if ctx.mask.any() else ctx.uv
        r = r / max(float(np.linalg.norm(on - p, axis=2).max()), 1e-6)
        w = max(L["width"], 1e-3)
        x = (t - L["start_s"]) / L["every_s"]
        rr = np.mod(x, 1.0) * (1 + 2 * w) - w
        a = np.clip(1 - np.abs(r - rr) / w, 0, 1) ** 2 * (1 - 0.6 * np.clip(rr, 0, 1)) * (x >= 0)
        if L["count"] is not None:
            a = a * (x < L["count"])
        return np.broadcast_to(_rgb(L["color"]), shape + (3,)), a
    if k == "chase":
        f = ctx.fraction(L["along"])
        tail = max(L["tail"], 1e-3)
        a = np.zeros(shape)
        d_best = np.ones(shape)
        for j in range(max(1, L["heads"])):
            head = np.mod(t / L["laps_s"] + j / max(1, L["heads"]), 1.0)
            d = np.mod(head - f, 1.0) if L["laps_s"] > 0 else np.mod(f - head, 1.0)
            aj = np.clip(1 - d / tail, 0, 1) ** 1.5
            better = aj > a
            a = np.where(better, aj, a)
            d_best = np.where(better, d, d_best)
        if L["palette"] is not None:
            col = _ramp(palette(L["palette"]), 1 - d_best / tail)
        else:
            col = np.broadcast_to(_rgb(L["color"]), shape + (3,))
        return col, a
    if k == "sparkle":
        rng = np.random.default_rng(L["seed"])
        T0, T1 = float(ctx.t[0]), float(ctx.t[-1])
        a = np.zeros(shape)
        flash_s = max(L["flash_s"], 2.0 / ctx.fps)
        for i in range(N):
            count = rng.poisson(L["per_second"] * (T1 - T0 + flash_s))
            for te in rng.uniform(T0 - flash_s, T1, count):
                dt = ctx.t - te
                s = np.where(dt < 0, 0.0, np.where(dt < 0.06, dt / 0.06, np.exp(-3.0 * (dt - 0.06) / flash_s)))
                s[dt > flash_s] = 0.0
                np.maximum(a[:, i], s, out=a[:, i])
        return np.broadcast_to(_rgb(L["color"]), shape + (3,)), a
    if k == "flash":
        if L["at"] is not None:
            times = np.asarray(L["at"], dtype=float)
        elif L["every_s"]:
            times = np.arange(L["start_s"], float(ctx.t[-1]) + 1e-9, float(L["every_s"]))
        else:
            times = np.array([L["start_s"]])
        delay = ctx.fraction(L["along"]) * L["travel_s"] if L["along"] else 0.0
        a = np.zeros(shape)
        decay = max(L["decay_s"], 1e-3)
        for te in times:
            dt = t - te - delay
            s = np.where(dt < 0, 0.0, np.exp(-3.0 * dt / decay))
            np.maximum(a, s, out=a)
        return np.broadcast_to(_rgb(L["color"]), shape + (3,)), a
    if k == "burst":
        f = ctx.fraction(L["along"], static=True)
        if L["every_s"]:
            starts = np.arange(L["at_s"], float(ctx.t[-1]) + 1e-9, float(L["every_s"]))
            if L["count"] is not None:
                starts = starts[:int(L["count"])]
        else:
            starts = np.array([L["at_s"]])
        age = np.full(shape, np.inf)
        for st0 in starts:
            a_ = t - (st0 + f[None, :] * L["spread_s"])
            age = np.where((a_ >= 0) & (a_ < age), a_, age)
        live = age <= L["life_s"]
        x = np.where(live, age / max(L["life_s"], 1e-3), 1.0)
        return _ramp(palette(L["palette"]), x), live.astype(float)
    if k == "trail":
        sp = ctx.speed
        top = L["top_speed"] or max(float(np.percentile(sp[:, ctx.mask] if ctx.mask.any() else sp, 99)), 0.5)
        return _ramp(palette(L["palette"]), sp / top), ones
    # brightness layers: perceived brightness 0..1
    if k == "dim":
        return None, np.full(shape, L["level"])
    if k == "twinkle":
        rng = np.random.default_rng(L["seed"])
        rate = L["per_second"] * rng.uniform(0.7, 1.3, N)
        ph = rng.uniform(0, 1, N)
        s = (0.5 + 0.5 * np.cos(2 * math.pi * (rate * t + ph))) ** 6
        return None, 1.0 - L["depth"] * s
    if k == "breathe":
        f = ctx.fraction(L["along"]) * L["waves"] if L["along"] else 0.0
        s = 0.5 + 0.5 * np.cos(2 * math.pi * (t / L["every_s"] - f))
        return None, L["low"] + (1 - L["low"]) * s * ones
    if k in ("reveal", "vanish"):
        f = ctx.fraction(L["order"], static=True)
        if k == "reveal":
            start = L["start_s"]
        else:
            start = L["at_s"] if L["at_s"] is not None else ctx.part_s - L["duration_s"] - L["soft_s"]
        ts = start + f * L["duration_s"]
        on = _smoothstep((t - ts) / max(L["soft_s"], 1e-3))
        return None, on if k == "reveal" else 1.0 - on
    raise ValueError(f"unknown layer {k!r}")


def _evaluate(ctx, layers):
    """RGBA (linear, frames x drones x 4) of a stack of layers, and whether it
    is made of brightness layers alone."""
    D, N = ctx.uv.shape[:2]
    shape = (D, N)
    rgb = np.zeros(shape + (3,))
    alpha = np.zeros(shape)
    gain_only = all(L["kind"] in _GAIN_LAYERS for L in layers)
    gain_total = np.ones(shape)
    lin = None
    for L in layers:
        col, a = _layer(ctx, L, shape)
        if col is None:
            g = np.clip(a, 0.0, 1.0) ** 2.2                   # as seen -> light output
            if gain_only:
                gain_total *= g
            else:
                if lin is None:
                    lin = _linear(rgb)
                lin *= g[..., None]
            continue
        if lin is not None:                                    # paint over what was dimmed
            a3 = np.clip(a, 0, 1)[..., None]
            lin = lin * (1 - a3) + _linear(np.asarray(col)) * a3
            alpha[...] = alpha + a3[..., 0] * (1 - alpha)
        else:
            _paint(rgb, alpha, col, a)
    out = np.zeros(shape + (4,), dtype=np.float32)
    if gain_only:
        out[..., :3] = gain_total[..., None]
        out[..., 3] = 1.0
    else:
        out[..., :3] = lin if lin is not None else _linear(rgb)
        out[..., 3] = alpha
    out[:, ~ctx.mask] = 0.0
    return out, gain_only


# ---------------------------------------------------------------------- baking


def problems(cfg):
    """What in cfg["looks"] would fail when built."""
    out = []
    names = [f["name"] for f in cfg["formations"]]
    order = ["Takeoff grid", "Takeoff"] + names + ["Return to home", "Landing"]
    allowed = set(order) | {f"{a} -> {b}" for a, b in zip(order, order[1:])}
    seen = set()
    for lk in cfg.get("looks") or []:
        nm = lk.get("name")
        if nm in seen:
            out.append(f"two looks are called {nm!r}")
        seen.add(nm)
        if lk["attach_to"] not in allowed:
            out.append(f"look {nm!r} is on {lk['attach_to']!r}; possible: a formation, Takeoff, Return to home, "
                       f"Landing, or 'A -> B' for consecutive ones (e.g. '{order[2]} -> {order[3]}')")
        if not lk["layers"]:
            out.append(f"look {nm!r} has no layers")
        kinds = [L.get("kind") for L in lk["layers"]]
        for kd in kinds:
            if kd not in _COLOR_LAYERS | _GAIN_LAYERS:
                out.append(f"look {nm!r}: unknown layer {kd!r}")
        first_color = next((i for i, kd in enumerate(kinds) if kd in _COLOR_LAYERS), None)
        if first_color is not None and any(kd in _GAIN_LAYERS for kd in kinds[:first_color]):
            out.append(f"look {nm!r}: brightness layers before its first color layer dim nothing; put them "
                       "after a color layer, or in a look of their own (which then darkens what lies under it)")
        for L in lk["layers"]:
            try:
                for key in ("palette",):
                    if L.get(key) is not None:
                        palette(L[key])
                for key in ("color",):
                    if L.get(key) is not None:
                        _rgb(L[key])
            except ValueError as e:
                out.append(f"look {nm!r}: {e}")
            if L.get("kind") == "by_part":
                fname = next((e for e in reversed(lk["attach_to"].split(" -> ")) if e in names), None)
                fparts = next((f.get("parts") or {} for f in cfg["formations"] if f["name"] == fname), {})
                if not fparts:
                    out.append(f"look {nm!r}: by_part on {lk['attach_to']!r}, but "
                               + (f"{fname!r} names no parts" if fname else "there is no formation there"))
                elif isinstance(L["colors"], dict):
                    unknown = sorted(set(L["colors"]) - set(fparts))
                    if unknown:
                        out.append(f"look {nm!r}: by_part names {unknown}, not parts of {fname!r} "
                                   f"(its parts: {sorted(fparts)})")
                for c in (L["colors"].values() if isinstance(L["colors"], dict) else L["colors"] or []):
                    try:
                        _rgb(c)
                    except ValueError as e:
                        out.append(f"look {nm!r}: {e}")
            for key in ("every_s", "laps_s", "drift_s", "duration_s", "life_s"):
                if key in L and L[key] is not None and float(L[key]) == 0.0:
                    out.append(f"look {nm!r}: {L['kind']} with {key}=0")
            if L.get("kind") == "flash":
                gaps = []
                if L.get("every_s"):
                    gaps.append(float(L["every_s"]))
                if L.get("at"):
                    at = sorted(L["at"])
                    gaps += [b - a for a, b in zip(at, at[1:])]
                if gaps and min(gaps) < 1 / 3 - 1e-6:
                    out.append(f"look {nm!r}: flashes {min(gaps):.2f} s apart; whole figures flashing faster than "
                               "3 times a second can set off seizures in people with photosensitive epilepsy. "
                               "Space them at least 0.33 s apart (every other beat of fast music), or use "
                               "sparkle, where drones flash at random")
        if "markers" in lk:
            if lk["formation"] not in names:
                out.append(f"look {nm!r}: markers refer to {lk['formation']!r}, which is not a formation")
            elif isinstance(lk["markers"], str):
                parts = next(f for f in cfg["formations"] if f["name"] == lk["formation"]).get("parts", {})
                if lk["markers"] not in parts:
                    out.append(f"look {nm!r}: {lk['formation']!r} has no part {lk['markers']!r} "
                               f"(parts: {sorted(parts)})")
    return out


def describe_layer(L):
    """A layer in a few words, for the parameter sheet."""
    k = L["kind"]
    pal = L.get("palette")
    pal = pal if isinstance(pal, str) else (f"{len(pal)} colors" if pal else "")
    col = L.get("color") if isinstance(L.get("color"), str) else "a color"
    if k == "solid":
        return f"solid {col}"
    if k == "by_part":
        c = L["colors"]
        if isinstance(c, dict):
            return "parts: " + ", ".join(f"{p} {v if isinstance(v, str) else 'a color'}" for p, v in c.items())
        return "parts in turn: " + (", ".join(v if isinstance(v, str) else "a color" for v in c) if c else pal)
    if k == "gradient":
        return f"{pal} {L['along']}" + (f", flowing every {abs(L['drift_s']):g} s" if L["drift_s"] else "")
    if k == "noise":
        return f"{pal} patches" + (f", drifting {L['along']} every {L['drift_s']:g} s" if L["drift_s"] else "")
    if k == "fire":
        return "fire"
    if k == "cycle":
        return f"cycling {pal} every {L['every_s']:g} s"
    if k == "sweep":
        return f"{col} sweep {L['along']} every {L['every_s']:g} s"
    if k == "wipe":
        return f"wipe to {pal} {L['along']} at {L['at_s']:g} s"
    if k == "ripple":
        return f"{col} ripples from {L['center']} every {L['every_s']:g} s"
    if k == "chase":
        return f"{L['heads']} {col} comet(s) along {L['along']}, a lap every {abs(L['laps_s']):g} s"
    if k == "sparkle":
        return f"{col} sparkle"
    if k == "burst":
        return f"{pal} burst at {L['at_s']:g} s" + (f", every {L['every_s']:g} s" if L["every_s"] else "")
    if k == "flash":
        when = f"{len(L['at'])} moments" if L["at"] is not None else (
            f"every {L['every_s']:g} s" if L["every_s"] else f"at {L['start_s']:g} s")
        return f"{col} flash {when}"
    if k == "trail":
        return f"{pal} by speed"
    if k == "twinkle":
        return "twinkle"
    if k == "breathe":
        return f"breathing every {L['every_s']:g} s"
    if k == "reveal":
        return f"drawn by {L['order']} over {L['duration_s']:g} s"
    if k == "vanish":
        return f"going dark by {L['order']}"
    if k == "dim":
        return f"at {L['level']:.0%} brightness"
    return k


def light_fps(cfg):
    """The light_output_fps an export needs so the looks' fastest changes
    survive: 25 when a look sparkles, flashes, chases or ripples quickly, else 5."""
    fast = False
    for lk in cfg.get("looks") or []:
        for L in lk["layers"]:
            kd = L["kind"]
            if kd in ("sparkle", "flash", "burst"):
                fast = True
            elif kd == "chase" and abs(L["laps_s"]) / max(L["tail"], 1e-3) < 20:
                fast = True
            elif kd in ("ripple", "sweep") and L["every_s"] * L["width"] < 1.0:
                fast = True
            elif kd == "twinkle" and L["per_second"] > 1.0:
                fast = True
    return 25 if fast else 5


def _view_axes(cfg):
    """Unit vectors (right, up) of the spectators' view in the show frame."""
    toward = {"+X": (1.0, 0.0), "-X": (-1.0, 0.0), "+Y": (0.0, 1.0), "-Y": (0.0, -1.0)}.get(cfg["audience"])
    if toward is None:                                        # seen from above: +Y at the top of the picture
        return np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])
    return np.array([-toward[1], toward[0], 0.0]), np.array([0.0, 0.0, 1.0])


def _part_order(cfg, attach_to, drones, scene):
    """The formation the look is about (the destination of a flight, else its
    source) and the point of it every drone flies to; (None, None) when there
    is none (takeoff, landing)."""
    names = {f["name"]: f for f in cfg["formations"]}
    ends = attach_to.split(" -> ")
    name = next((e for e in reversed(ends) if e in names), None)
    if name is None:
        return None, None
    f = names[name]
    entry = scene.skybrush.storyboard.entries[name]
    pts = np.asarray(f["track"][1] if f.get("track") and len(f["track"]) > 1 else f["points"], dtype=float)
    now = scene.frame_current
    scene.frame_set(entry.frame_start + 1)
    pos = np.array([d.matrix_world.translation[:] for d in drones], dtype=float)
    scene.frame_set(now)
    return f, np.linalg.norm(pos[:, None] - pts[None], axis=2).argmin(axis=1)


def bake(cfg):
    """Make the light effect of every look in cfg["looks"] in the current
    scene, after the show and its lights are built (build_show calls this).
    Returns {look name: {"frames", "drones"}}."""
    import bpy

    import show_config as sc
    import show_tools as st

    looks = cfg.get("looks") or []
    if not looks:
        return {}
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    drones = st.drones()
    N = len(drones)
    effects = scene.skybrush.light_effects.entries
    plans = []
    for lk in looks:
        # adding an effect can move the list in memory: keep its index, never the object
        st.light_effect(lk["name"], lk["attach_to"], [(0.0, (1.0, 1.0, 1.0))], fade_s=lk["fade_s"],
                        lead_s=lk["lead_s"], tail_s=lk["tail_s"], influence=lk.get("influence", 1.0))
        at = len(effects) - 1
        first, last = effects[at].frame_start, effects[at].frame_end
        part_start = first + round(lk["lead_s"] * fps)
        part_end = last - round(lk["tail_s"] * fps)
        mask = np.ones(N, dtype=bool)
        if "markers" in lk:
            on = {d.name for d in sc._drones_on_markers(lk["formation"], lk["markers"], cfg)}
            mask = np.array([d.name in on for d in drones])
        f, idx = _part_order(cfg, lk["attach_to"], drones, scene)
        order = None if idx is None else idx / max(len(f["points"]) - 1, 1)
        part_names = list((f or {}).get("parts") or {})
        part_of = np.full(N, -1)
        if idx is not None:
            for j, pn in enumerate(part_names):
                part_of[np.isin(idx, f["parts"][pn])] = j
        plans.append((lk, at, first, last, part_start, part_end, mask, (order, part_names, part_of)))

    # where every drone is on every frame any look needs: one pass through the show,
    # reading positions about 6 times a second (straight lines between are close
    # enough for color), with Skybrush's own lights and safety check off meanwhile
    frames = sorted({fr for p in plans for fr in range(p[2], p[3] + 1)})
    index = {fr: i for i, fr in enumerate(frames)}
    step = max(1, int(round(fps / 6.25)))
    keys = np.array(sorted({fr - fr % step for fr in frames} | {fr - fr % step + step for fr in frames}))
    K = np.zeros((len(keys), N, 3))
    sk = scene.skybrush
    saved = (sk.safety_check.enabled, sk.light_effects.enabled, scene.frame_current)
    try:
        sk.safety_check.enabled = False
        sk.light_effects.enabled = False
        for i, fr in enumerate(keys):
            scene.frame_set(int(fr))
            K[i] = [d.matrix_world.translation[:] for d in drones]
    finally:
        sk.safety_check.enabled, sk.light_effects.enabled = saved[0], saved[1]
        scene.frame_set(saved[2])
    fr_ = np.asarray(frames)
    j = np.clip(np.searchsorted(keys, fr_, side="right") - 1, 0, len(keys) - 2)
    w = ((fr_ - keys[j]) / np.maximum(keys[j + 1] - keys[j], 1))[:, None, None]
    P = (K[j] * (1 - w) + K[j + 1] * w).astype(np.float32)
    right, up = _view_axes(cfg)

    out = {}
    for lk, at, first, last, part_start, part_end, mask, (order, part_names, part_of) in plans:
        fr = np.arange(first, last + 1)
        Pk = P[[index[f] for f in fr]].astype(float)
        ctx = _Context(Pk, right, up, (fr - part_start) / fps, (part_end - part_start) / fps, order, mask, fps,
                       seed=sum(map(ord, lk["name"])))
        ctx.part_names, ctx.part_of = part_names, part_of
        rgba, gain_only = _evaluate(ctx, lk["layers"])
        effect = effects[at]
        effect.type = "IMAGE"
        effect.output = "TEMPORAL"
        effect.output_y = "INDEXED_BY_DRONES"
        effect.blend_mode = lk.get("blend") or ("MULTIPLY" if gain_only else "NORMAL")
        _write_image(effect, lk["name"], rgba)
        out[lk["name"]] = {"frames": [int(first), int(last)], "drones": int(mask.sum())}
    return out


def _write_image(effect, name, rgba):
    """Put frames x drones x 4 colors into the effect's image, where Skybrush
    reads them: column int(width x time fraction), row int(height x drone
    fraction), no interpolation."""
    import bpy

    D, N = rgba.shape[:2]
    rows = np.clip((N * np.linspace(0.0, 1.0, num=N).astype(np.float32)).astype(int), 0, N - 1)
    fr = np.arange(D)
    cols = np.clip((D * (fr / max(D - 1, 1)).astype(np.float32)).astype(int), 0, D - 1)
    img = np.zeros((N, D, 4), dtype=np.float32)
    img[rows[:, None], cols[None, :]] = np.transpose(rgba, (1, 0, 2))
    label = f"Look {name}"
    image = bpy.data.images.get(label)
    if image is not None and (tuple(image.size) != (D, N)):
        bpy.data.images.remove(image)
        image = None
    if image is None:
        image = bpy.data.images.new(label, D, N, alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Linear Rec.709"
    image.pixels.foreach_set(img.ravel())
    image.update()
    effect.color_image = image
