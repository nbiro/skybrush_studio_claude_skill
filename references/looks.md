# Looks: designed, moving color

A look is the color of one part of the show (a figure, a flight, takeoff, landing),
built from layers like an image editor's: a color layer at the bottom (a palette
flowing through the figure), more on top (a glint sweeping across, comets running
round the outline, glitter), and brightness layers that dim or reveal it (a twinkle,
a breath, the figure drawing itself). `lk.bake` (called by `sc.build_show`) works out
every drone's color on every frame from where the drones are as the spectators see
them, and writes it into one Skybrush light effect per look, tied to its part of the
storyboard.

```python
import looks as lk
cfg["looks"] += [
    lk.look("Heart", "Heart", lk.recipe("heartbeat"), lead_s=2),
    lk.look("To star", "Heart -> Star", [lk.trail("comet")]),
    lk.look("Star", "Star", [lk.gradient("sunset", "radial"), lk.ripple("white", every_s=3),
                             lk.reveal("outline", 3)]),
]
```

`sc.describe(cfg)` lists every look in words; `sc.problems(cfg)` names what would fail
(an unknown palette, a part that doesn't exist, flashes too fast).

## Color on drone LEDs

- **Saturated hues at full brightness.** An LED only adds light: navy, maroon, brown,
  olive and grey come out as dim versions of blue, red, orange, green and white, not as
  darker colors. Below about 30% a channel reads as "dim", not as a shade.
- **Blue is the weakest.** Pure blue carries about 7% of white's brightness (red 21%,
  green 72%), and small blue points look fuzzy. Use azure or sky, or a blue with some
  white in it; next to white or yellow a pure blue reads as a hole. The palettes here
  are already lifted.
- **White is the most used color**, and the brightest: keep full white for peaks
  (glints, sparkle, the moment of a burst). Warm white and gold make the elegant base.
- **One dominant hue and one accent per scene, three colors at most**, and a palette of
  its own for each scene, so each scene has its own key and the change of key is
  itself a moment.
- **Darkness is a tool, used on purpose**: unlit spares, a blackout just before a
  surprise. Drones flying dark between figures is the old, dull way: light every
  flight unless the dark is the point.
- Colors are written as people write them (`"#FFB800"`, a `lk.COLORS` name,
  `(r, g, b)` in 0..1); the looks convert to the LEDs' linear values.

## Palettes

`lk.PALETTES` (`lk.palette_preview()` lists their colors for the user):

| Mood | Palettes |
|---|---|
| Warm, festive | `fire`, `sunset`, `gold`, `amber`, `champagne` |
| Romantic | `love`, `rose`, `pearl`, `champagne` |
| Calm, night | `ocean`, `ice`, `aurora`, `night` |
| Magical, cosmic | `galaxy`, `aurora`, `royal` |
| Energetic, young | `neon`, `electric`, `candy`, `tropic`, `spectrum` |
| Nature | `forest`, `ocean`, `aurora` |
| For flights (`trail`) | `comet` (blue to white), `spark` (ember to white-gold) |
| For bursts (`burst`) | `firework`, `willow`, `peony` |

A palette can also be a list of colors: brand colors, a sports team's.

## Layers

Color layers paint over what is beneath them:

| Layer | What it does | Main settings |
|---|---|---|
| `solid(color)` | one color | |
| `by_part(colors)` | each part of the figure its own color; a list alternates over the parts | `{part: color}` or a list; else a palette |
| `gradient(palette, along)` | a palette spread across the figure, still or flowing | `drift_s` (one pass, negative reverses), `repeat`, `hard` |
| `noise(palette)` | soft patches slowly changing, like aurora or water | `scale`, `drift_s`, `along` |
| `fire(palette)` | flames flickering upwards | `speed`, `height` |
| `cycle(palette)` | everyone through the colors together, or in a wave | `every_s`, `fade_s`, `along`, `spread` |
| `sweep(color, along)` | a band of light passing over, a glint | `every_s`, `width`, `pause`, `count` |
| `wipe(color, at_s)` | a new color sweeping across once | `duration_s`, `along`, `edge` |
| `ripple(color)` | rings spreading from a point | `center`, `every_s`, `width` |
| `chase(color)` | comets running along the outline | `laps_s`, `tail`, `heads`, `palette` |
| `sparkle(color)` | single drones flashing at random, glitter | `per_second` (per drone), `flash_s` |
| `flash(color)` | the whole figure flashing at given moments | `at=[s...]` or `every_s`, `decay_s`, `along`+`travel_s` |
| `burst(palette)` | a firework: drones igniting outwards, burning white, gold, red, out | `at_s`, `spread_s`, `life_s`, `every_s` |
| `trail(palette)` | color by flying speed: slow deep, fast white (for flights) | `top_speed` |

Brightness layers multiply what is beneath them:

| Layer | What it does | Main settings |
|---|---|---|
| `twinkle(depth)` | each drone dipping at its own moments, like stars | `per_second` |
| `breathe(low)` | dim and bright, or a wave of it across the figure | `every_s`, `along`, `waves` |
| `reveal(order, duration_s)` | drones lighting up one after another: the figure draws itself | `start_s`, `soft_s` |
| `vanish(order, duration_s)` | drones going dark one after another | `at_s`, `soft_s` |
| `dim(level)` | a fixed brightness | |

**Directions** (`along`, `order`) as the spectators see the figure: `"right"`,
`"left"`, `"up"`, `"down"`, an angle in degrees (0 right, 90 up), `"radial"` (centre
outwards), `"in"`, `"around"` (clockwise from the top), `"outline"` (the order of the
formation's points: along the outline for `place_on_outline` figures), `"random"`.

**Times** (`start_s`, `at_s`, `at`) count from the start of the part the look is on;
with `lead_s` the look starts earlier, at negative times.

## Recipes

`lk.recipe(name, palette=None, beat_s=None)` gives the layers of a ready-made look, to
use as they are or add to (`lk.recipe("glint") + [lk.sparkle()]`). `beat_s` (60 / BPM)
turns every rhythm in it into whole beats.

| Recipe | Look | For |
|---|---|---|
| `glow` | a palette rising slowly, breathing | any figure |
| `glint` | metallic: palette by height, a white glint every 4 s | logos, emblems, trophies |
| `shimmer` | soft twinkle with the odd glitter | elegant holds, weddings |
| `chase` | comets round the outline over a base color | rings, outlines, text |
| `heartbeat` | a palette flowing up, flashing white on the beat | hearts |
| `aurora` | soft drifting patches, a slow wave of brightness | calm moments, night |
| `fire` | flames with sparks | fire, energy, a phoenix |
| `ocean` | bands of blue rolling across | water, waves |
| `rainbow` | the spectrum turning round the figure | celebrations, children |
| `parts` | two colors alternating over the parts, a glint passing | kinetic figures |
| `reveal` | the figure drawing itself in a palette | an entrance |
| `firework` | a gold figure bursting into firework colors | the finale |
| `comet`, `spark` | color by speed | flights |

## Timing that reads from 100–300 m

- A color change or fade: 0.5–2 s. A chase or wipe across a figure: 1–3 s. A glint:
  every 3–6 s. A breath: 2–6 s, a bar or two of the music. A gradient flowing through
  the figure: one pass in 6–12 s.
- Glitter: each flash 0.1–0.3 s, 5–15% of the drones lit at a time (`per_second`
  0.05–0.15). Glitter everywhere all the time looks cheap: keep it for high points.
- **Flashes of a whole figure come at most 3 times a second** (`problems()` refuses
  faster): faster flashing can set off seizures in people with photosensitive
  epilepsy. Sparkle is safer: its drones flash at random, not together.
- With music, give rhythms in beats: `beat_s=60/BPM` on recipes, `flash(at=[...])` on
  the hits.

## Where looks go

- **Every hold gets one**, with something moving in it: a figure in one steady color
  is the "flat, static image" spectators lose interest in.
- **Every flight gets one**: `trail("comet")` or `trail("spark")`, the next figure's
  palette (`gradient` on the flight), or a chase. On a flight, `along` and `"outline"`
  follow the drones as they fly; `by_part` uses the parts of the formation they fly to.
- **Takeoff and landing**: `"Takeoff"` is the climb from the ground, `"Return to home"`
  the flight back above the grid, `"Landing"` the descent. A takeoff that lights up
  one drone at a time (`reveal("random", 4)`) is an opening in itself.
- **Arrivals**: `lead_s=2` lights a figure while its drones are still arriving, so it
  forms in its own colors.
- **Part of a figure**: `markers="heart"` puts a look on the drones of one part (as
  for `sc.light`); `by_part` colors all parts at once.

Later looks lie over earlier ones, and looks over `cfg["lights"]` and a figure's own
colors. A look of brightness layers only darkens what is under it (a twinkle over a
figure's own colors); `blend="SCREEN"` only brightens (a glint over them).

## Export

Looks change faster than the default 5 light samples a second keep: export with
`light_output_fps=lk.light_fps(cfg)` (25 when something sparkles, flashes or chases
quickly; the build's notes say so).

## Checking

`st.colors_at(frame)` counts the colors on a frame; `pv.sheet(cfg, path)` draws the
show as the spectators see it at night (SKILL.md, section 6).
