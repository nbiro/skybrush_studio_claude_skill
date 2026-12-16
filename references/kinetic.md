# Kinetic figures

A kinetic figure never stops moving: a double helix turning, a globe of colored
segments revolving, rings tumbling round each other, a tornado, a wave rolling
through a curtain, a galaxy wheeling. They need no model and work for any drone
count, and they are what keeps a small fleet interesting: 100 drones draw a heart
only coarsely, but a turning helix of 100 drones is as good as one of 1,000.
Alternate them with figures that say something (a heart, a logo, a word).

```python
import kinetic as kn
f, info = sc.kinetic_formation(cfg, "Helix", kn.helix(strands=2, turns=2), hold_s=24)
cfg["formations"].append(f)
cfg["looks"].append(lk.look("Helix", "Helix", lk.recipe("parts", palette=["cyan", "magenta"])))
```

`kinetic_formation(cfg, name, design, hold_s=20, bottom=20, over="origin", offset=0,
size="auto", speed="auto", ramp_s=3, tilt=None, max_grow=2)` makes the design for
`cfg["drones"]`, keeps every drone the formation spacing apart at every moment, sizes
and places it for the spectators, and keeps it within the speed limits. It starts and
ends at rest (easing over `ramp_s`), so Skybrush plans the flights in and out as for
any figure.

## Designs

| Design | What the spectators see | Parts |
|---|---|---|
| `kn.helix(strands=2, turns=2, aspect=1.6, period_s=20)` | strands winding round an upright axis, the whole turning: DNA with 2 strands, a rope with 3 or more. More turns pack the windings until they read as stacked rings | `strand 1`… |
| `kn.globe(segments=6, period_s=24)` | a sphere of drones turning like a planet; alternate segment colors show the turn | `segment 1`… |
| `kn.gyro(rings=3, period_s=30)` | nested rings each tumbling about its own axis, like an armillary sphere | `ring 1` (outermost)… |
| `kn.tornado(levels=6, flare=2.2, period_s=20, twist=0.15)` | rings stacked into a funnel, turning, the lower ones faster | `level 1` (lowest)… |
| `kn.wave(waves=1, amplitude=0.1, period_s=16)` | a curtain with a wave rolling through it | `row 1` (bottom)… |
| `kn.galaxy(arms=2, period_s=60, tilt_deg=55)` | spiral arms round a core, wheeling; lying back at a slant | `core`, `arm 1`… |
| `kn.flow(paths, laps_s=90)` | drones streaming round closed outlines (`fp.heart()`, your own loops) | `loop 1`… |
| `kn.pulse(points, amount=0.06, period_s=8)` | any still figure (2D points from `fp`) slowly breathing | the figure's own |

`direction=-1` turns the turning designs the other way. `kn.track(design, n, seconds)`
gives the raw motion, for checking a design without Blender.

## What the limits allow

Drones climb and sink at about 2 m/s but fly sideways at 10, and a figure 60 m across
multiplies every motion of the design. So:

- **Turning about the vertical is fast**: helix, globe and tornado move their drones
  sideways only, and play at their designed pace at any sensible size.
- **Anything that moves drones up and down is slow when big**: tumbling rings, a wave,
  a galaxy facing the spectators, a pulse, drones flowing round an upright outline.
  `info["speed"]` says how fast it plays (1 = as designed); below 0.5 a warning says
  so. The way out is a smaller figure (`size=` in metres), a longer `period_s`, or a
  design that turns about the vertical.
- **A heartbeat is light, not motion**: a 100 m figure can breathe once in about 8 s,
  never beat once a second. Let it breathe slowly (`kn.pulse`) and beat with
  `lk.recipe("heartbeat")` or `lk.flash(at=[...])`.

## Size

`size="auto"` makes the figure up to 62% as big as it is far from the front row (never
above the ceiling), but spreads its drones at most `max_grow` (2) times the formation
spacing apart, so its lines still read as lines: with 100 drones a helix or globe
comes out 45–60 m tall. A larger `max_grow` makes it bigger and sparser; `size=40`
makes it 40 m wide.

## Color

Every design names its parts, so a look can color them apart (`lk.by_part`, or the
`parts` recipe): a globe in alternating segments shows its turning far better than a
globe in one color, and two strands of a helix in two colors read as DNA. Add a glint
(`lk.sweep`) or a gradient by height for depth. On a flight into a kinetic figure,
`by_part` already wears the parts' colors as the drones arrive.

## info

`speed`, `hold_s`, `peaks` (the fastest sideways, up and down speeds, the hardest
acceleration), `width`, `height`, `depth`, `bottom`, `top` (metres),
`min_spacing`, `parts` (name: drone count), `warnings`. Tell the user the size, the
speed and the warnings before building.
