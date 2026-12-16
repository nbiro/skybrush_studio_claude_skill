---
name: skybrush-drone-show
description: Design, build, check and export drone light shows in Blender with the Skybrush Studio add-on, driven through the Blender MCP tools (execute_blender_code etc.). Walks the user through the show's parameters (drone count, takeoff spots or GPS coordinates, safety limits, show location, where the spectators stand and how far away) and builds from them, sizing and leaning every figure for the spectators' view. Use this whenever the user wants to make or edit a drone show, drone swarm choreography, takeoff grid, formations (moving 2.5D figures designed as Blender animations, shapes, text or logos in the sky), storyboard, transitions, animated figures from a ready-made animation (rigged characters, FBX, Alembic, Mixamo), return-to-home/landing, drone LED colors or light effects (palettes, glints, chases, sparkle, firework bursts), kinetic figures (a turning helix, a globe, tumbling rings), making a show captivating, a night-time preview picture or video, safety/proximity checks, or a .skyc / CSV export — even if they only say "drones in Blender", "make the drones form a heart", or mention Skybrush without asking for a skill.
---

# Skybrush Studio drone shows (via Blender MCP)

Skybrush Studio for Blender turns Blender into a drone-show designer. You drive it by
running Python in the user's Blender with the Blender MCP tool `execute_blender_code`.
To get data back, assign a JSON-serialisable **dict** to `result` (a list errors out).

A show is **one set of parameters**, `cfg`: drone count, takeoff spots, safety limits,
location, spectators, formations and lights. You agree the parameters with the user,
and `sc.build_show(cfg)` turns them into a checked Skybrush show in one call. A change
is a change to `cfg` and a rebuild. The parameters are stored in the scene, so they
survive between calls and are saved with the .blend.

**Every figure moves.** A figure is designed as a short animation in Blender, in a
design scene of its own: a model (or text, or a logo, given depth), its motion, and
its colors, which may change over time. It is then turned into drones in 2.5D: they
sit on the half of the model the spectators see, follow its motion, and show its
colors as they change. Still figures are the exception the user asks for.

**Every moment is designed.** A show holds attention when nothing in it is dead: each
figure has its own palette and something moving in its light (a glint, a chase, a
flow), every flight between figures is lit, takeoff and landing are part of the show,
and the whole has an arc from a quick opening to a finale. Looks (`lk`, section 4)
make the moving color, kinetic figures (`kn`, section 3) keep small fleets in motion,
and the preview (`pv`, section 6) shows the result as the spectators will see it at
night. `references/show-design.md` is the plan behind it: read it before proposing a
show.

**Coordinates** are metres in the show frame: the origin is the show origin, +X the
show's "front", +Y to the left of +X, +Z up. `cfg["audience"]` says on which side the
spectators stand (`"+X"`, `"-X"`, `"+Y"` or `"-Y"`); figures are built to read
correctly from there.

## Workflow

The sections below are the steps, in order: (1) preflight, (2) the interview that
agrees the parameters, (3) formations, (4) color and light, (5) the parameter sheet and the
build, (6) review, (7) changes, (8) export.

Every `execute_blender_code` call starts from scratch except for what lives in Blender,
so begin each one with the loader. Put in the real path: the "Base directory for this
skill" shown when the skill loaded, plus `/scripts` (forward slashes work everywhere).

```python
import bpy, sys
sys.dont_write_bytecode = True                    # keeps __pycache__ out of the skill folder
SCRIPTS = r"<this skill's base directory>/scripts"
if SCRIPTS not in sys.path: sys.path.append(SCRIPTS)
import show_config as sc, show_tools as st, formation_points as fp, check_show, animations as an
import looks as lk, kinetic as kn, preview as pv
scn = bpy.context.scene
```

## 1. Preflight

```python
result = st.preflight()
```

- `addon_enabled` and `online_access` must be true (online access is Preferences →
  System → Network: planning and export go through the Skybrush server).
- `server_mode == "COMMUNITY"` is the free server: **at most 64 drones**, no validation
  PDF, no PRO features. Tell the user before designing for more. Real shows with more
  drones need a Skybrush licence; to only look at a bigger show on screen, offer the
  local test server (next point).
- **Local test server** (`local_server/` in this skill folder): an unofficial stand-in
  for the Skybrush server with no drone limit, written by an AI and untested.
  `server["test_server"]` in the preflight is true when the add-on talks to it. Read
  `local_server/README.md` before offering or using it. What it plans and exports is
  for watching on a screen only (Skybrush Viewer, Skybrush Live's simulator): never for
  drones, a rehearsal or a permit. Say so when you offer it, in the report after a
  build, and with every export.
  - Start it only with the user's OK, as a background command that keeps running:
    `python "<this skill's base directory>/local_server/skybrush_local_server.py" --port 8765`.
    Stop it at the end if you started it.
  - The user points the add-on at it (Preferences → Add-ons → Skybrush Studio:
    "Advanced setup", server URL `http://localhost:8765`) and back to "Community
    server" afterwards. That is their setting: don't change it from a script.
  - `server["url"]` set but `server["version"]` None: the server isn't running.
  - It plans slowly past a few hundred drones (minutes per transition, with Blender
    waiting), exports only .skyc and CSV, and has no smart return to home.
- A show already exists if `drones > 0` or `storyboard` is not empty. If `sc.load()`
  returns parameters, it was built with this skill: continue from them. If only
  `sc.load_draft()` does, a build of them did not finish: fix what stopped it and
  rebuild with `replace=True`. Otherwise it was made by hand: work with it through
  `references/manual-pipeline.md`, and never build a new show on top of it.
- **Save first.** Blender can crash in its autosave once a show exists. If the file
  holds the user's work, ask them to save before you build. If
  `file_is_autosave_or_unsaved` is true, the open file is an autosave or was never
  saved: say so and ask whether it is throwaway. Don't change their autosave setting.
- If an MCP call fails with the connection closed, Blender has probably crashed: tell
  the user (the crash log is `<file name>.crash.txt`, or `blender.crash.txt` for an
  unsaved file, in the system's temp folder) and ask them to restart Blender and its
  MCP server. A relaunched Blender opens an autosave, not their file, so check
  `bpy.data.filepath` before going on.
- One show per .blend file: Skybrush's collections are file-wide. Build in a scene of
  its own to keep the user's scene apart: `scn = st.new_scene("Show")` (switches to it).

## 2. The interview

Start from the defaults and ask only what matters, all at once. Use the
AskUserQuestion tool when you have it (up to four questions in one call); otherwise ask
in one short message with numbered options. Every question has a default, so a user who
doesn't care just accepts it. Skip what the user already told you.

```python
cfg = sc.default_config(40)    # the drone count; no argument = the server maximum (64 on community)
```

**First round**, the setup:

| Question | Options (first = default) | What to set |
|---|---|---|
| **Takeoff spots** | Square grid, sized automatically · A grid I describe (rows, columns, spacing, where, turned how) · Exact spots in metres (list or CSV) · GPS coordinates | `cfg["takeoff"]`: `layout` (`"grid"` / `"custom"` / `"geo"`), `rows`, `columns`, `spacing`, `row_spacing`, `stagger`, `center`, `rotation_deg`, `positions` |
| **Safety limits** | Skybrush defaults (3 m apart, 10 m/s sideways, 2 m/s up and down, 4 m/s², 150 m ceiling) · My drones' limits, or a lower ceiling | `cfg["safety"]`: `distance`, `max_velocity_xy`, `max_velocity_up`, `max_velocity_down`, `max_acceleration`, `max_altitude`, `min_nav_altitude` |
| **Show location** | Not now (placed on site in Skybrush Live) · I have the coordinates of the show origin | `cfg["location"]`: `latitude`, `longitude`, `heading_deg`, `show_type` |
| **Spectators** | On one side, about 150 m from the show, 30 m keep-out · Another distance or keep-out · A GPS point for the middle of the front row | `cfg["audience"]`; `cfg["spectators"]`: `distance`, `keep_out`, `eye_height`, `width_ratio`, `tilt` |

**Second round**, only what is still open, in one message: the numbers behind the
options that need them, the **drone count** if not given, the **occasion and mood**
(it picks the palettes: `references/show-design.md`), the **music** if there is any
(its tempo in BPM and the moments that matter), any **colors** that must appear (a
brand's, a flag's), and the **show plan**.

**The show plan**: propose it as a table, one row per scene in show order: the figure
(what it shows and how it moves), its hold, and its look (palette and what moves in
the light), with the takeoff, every flight and the landing as rows of their own.
Follow the arc in `references/show-design.md`: a quick opening, figures that say
something alternating with kinetic ones, a calm scene, and the main figure and a
finale held longest. The user agrees or changes rows; a user in a hurry only has to
say yes.

**Each figure's design**, in the same round: what it shows, how it moves and how its
colors change. Propose a design for each from what the user wants to say, so a user
in a hurry only has to agree:

| Question | Options (first = default) |
|---|---|
| **Model** | Claude models it in Blender (simple shapes, extruded text or a logo) · A kinetic figure, no model needed (a turning helix, a globe, tumbling rings, a tornado: section 3) · One already in my Blender file (which object) · A file I have (its path: FBX from Mixamo or elsewhere, Alembic, OBJ, glTF) |
| **Motion** | A gentle preset that suits it (a car turns and its wheels roll, a logo breathes, a flag waves) · Animated for the occasion (keyframes, an armature, shape keys) · Its own animation (a rigged character) · Still |
| **Colors** | A look in the scene's palette with moving light (section 4) · Its own colors, with a moving effect on top · Colors I give |

Claude doesn't download models or animations: a user who wants one from Mixamo or
Sketchfab downloads it and gives the path. Then follow "Moving figures" (section 3).

**Coordinates or a file** for anything (the show origin, GPS takeoff spots, a GPS
point for the spectators, a CSV of spots): read `references/location.md` first. It has
the helpers, and how to get the heading, which people rarely know.

### Spectators

The spectators decide how big the figures are, how they lean and where drones may fly.

- `spectators.distance` is metres from the show origin to the front row, on the
  `audience` side. With it set, `sc.place` makes every figure 50–75% as big as it is
  far from the front row (`width_ratio`; the larger of its width and height counts;
  100 m away: 50–75 m), and leans flat figures towards the spectators' eyes
  (`eye_height`, 1.7 m) so they are seen square-on, not squashed from below. A figure
  40 m up seen from 120 m leans about 18°.
- `spectators.keep_out` is the distance no drone may come closer to the front row, at
  any moment, takeoff spots included. It is often set by the permit: ask; 30 m is only
  a default. The parameter sheet checks spots and figures, the safety check after the
  build checks the whole flight.
- With the distance unknown, nothing is sized or leaned, nothing checks the keep-out,
  and the sheet says so. "About 150 m" is a good enough answer.
- **Seen from above** (`cfg["audience"] = "above"`: a camera drone, a tall building),
  for shows nobody watches from the ground: figures lie flat and read from the sky,
  +Y at the top of the picture. There is no front row, so nothing is sized, leaned or
  kept away from people: say so. Spectators right under a show are not an option:
  they would see every figure mirrored, and drones must not fly over people.

### Takeoff spots

- **Grids in words**: "two rows of 25, 3 m apart in a row, rows 6 m apart, running
  left-right for the audience, 20 m in front of the origin towards them" (audience on
  +X) is `rows=2, columns=25, spacing=3, row_spacing=6, rotation_deg=90, center=[20, 0]`.
  Rows run along +X at `rotation_deg` 0 and along +Y at 90; "towards the audience" is
  +X for an audience on +X, −Y for one on −Y. Check the sheet's "Takeoff area" row
  against what the user described.
- **Spacing**: spots closer than the formation spacing (1.45 × the safety distance,
  4.35 m by default) make takeoff and landing go in layers, 3–4 times slower. Spots
  closer than the safety distance are normal on the ground (Skybrush checks distance
  only above the minimum navigation altitude), but make sure the drones physically fit.
  Spots under 1 m apart are refused.
- **Where the figures fly**: over the show origin, unless placed with `over="takeoff"`.
  When the takeoff area is away from the origin (the sheet says so), ask which one the
  user wants.

### Safety

The safety distance is centre to centre, so it must cover the drone's size. It drives
everything: figures are spaced 1.45 × it, so it sets the size of every figure (with
3 m, a 64-drone outline is 70–120 m across). If the user's drones allow less, figures
and the show get smaller and shorter.

The ceiling (`max_altitude`) is what the flight permit or the site allows. 150 m is
only Skybrush's default, and 120 m (400 ft) is a common legal limit: ask, because
figures are sized right up to it.

For a user who prefers editing a file: `sc.write_file(cfg, path)` writes the parameters
as JSON, `sc.read_file(path)` reads them back (defaults for missing keys). Ask where.

## 3. Formations

### Moving figures (the default)

Design each figure in its own scene, then turn it into a formation:

```python
design = st.new_scene("Design Car")              # switches to it; build or import the model here
# ... model the car as objects in a collection "Car model", front facing -Y ...
car = bpy.data.collections["Car model"]
an.turn(car)                                      # motion presets, paced for drones
an.spin_parts([o for o in car.objects if o.name.startswith("Wheel")])
an.shine([bpy.data.objects["Body"]], axis="X", seconds=6)
bpy.context.window.scene = scn                    # back to the show scene
f, info = sc.animated_formation(cfg, "Car", car, frames=an.clip(car, 12), hold_s=16)
cfg["formations"].append(f)
```

- **2.5D**: the drones sit on the surface the spectators see, each on its own spot of
  the model's skin, and follow it as it moves. The back and parts hidden for most of
  the clip get none (`relief=False` uses the vertices all round instead).
- **Colors** are read from the model on every frame (materials, a color attribute,
  the color presets) and play by themselves through a light effect the build makes,
  "<name> colors". The figure needs no lights; lights added in `cfg` go on top.
- **Pace**: the sky version is ~25 times the model, so its motion is 25 times faster.
  `info["speed"]` is how fast it can play (1 = as designed); the presets are paced to
  play near 1. Tell the user the speed, size and hold before building.
- **Names**: a formation can't share its name with a collection in the file; call the
  model's collection "Car model", not "Car" (the sheet says when it clashes).
- **Text and logos** move the same way: a Blender text object or an imported SVG,
  extruded (`data.extrude`), is a model. Outlines and strokes from `fp` (below) are
  still figures: give them life with a look (section 4), a spin, or a slow breath
  (`kn.pulse`).

Read `references/animation.md` before designing one: the presets and how to combine
them, colors that change, modelling for drones, characters and imported files.

### Kinetic figures

Figures that never stop moving and need no model: a double helix turning, a globe of
segments revolving, nested rings tumbling, a tornado, a wave rolling through a
curtain, a galaxy wheeling, drones streaming round an outline, a figure breathing.
They work for any drone count and are what keeps a fleet of 100 interesting:
alternate them with the figures that say something.

```python
f, info = sc.kinetic_formation(cfg, "Globe", kn.globe(segments=6), hold_s=24)
cfg["formations"].append(f)
cfg["looks"].append(lk.look("Globe", "Globe", lk.recipe("parts", palette=["gold", "azure"])))
```

Each design names its parts (strands, segments, rings), so a look colors them apart:
a globe in alternating segments shows its turn. Drones climb and sink at only 2 m/s
but fly sideways at 10, so designs that turn about the vertical (helix, globe,
tornado) play at their pace at any size, while tumbling, waving and pulsing slow down
as they grow: `info["speed"]` says how fast it plays (1 = as designed). Read
`references/kinetic.md` for the designs, their settings and sizes.

### Still figures

`fp` turns a shape into exactly the right number of points at the spacing safety
needs; the figure's size is what gives. `sc.place` then puts it in the sky for the
spectators.

```python
SP = sc.derived(cfg)["formation_spacing"]
n = cfg["drones"]
pts, info = fp.place_on_outline(fp.heart(), n=n, spacing=SP)          # drones along the outline
cfg["formations"].append(sc.formation("Heart", sc.place(cfg, pts, bottom=20), hold_s=10))
```

`sc.formation(name, points, hold_s, spin_deg_s=0, spin_axis="vertical",
spin_ramp_s=3, parts=None)` is one entry of the show, in show order. **Every formation
needs exactly one point per drone** (`cfg["drones"]`); the sheet refuses anything else.
A figure that should use fewer drones still has to give the others a place: a second
element, or unlit spares ("Combining elements" below).

### Shapes

- **Built in**: `fp.circle()`, `fp.polygon(sides)`, `fp.star(points, inner)`,
  `fp.heart()`, `fp.spiral(turns)`, `fp.text("2027")` (single-stroke capitals, digits
  and a few signs).
- **Other sources**: `fp.font_text_paths("HI")` (font outlines, for big fleets),
  `fp.svg_paths(r"<folder>/logo.svg")` (logos), `fp.curve_paths([objects])` (Blender
  curves).
- **Your own**: a list of polylines of (u, v) points, u to the viewer's right, v up;
  repeat the first point to close a loop. Grid-like figures (bar charts, dot patterns)
  can be 2D points passed straight to `sc.place`: keep neighbours `SP` apart, comparing
  with a small tolerance (lattice points come out as 4.3499994 for 4.35).

### Putting drones on a shape

- `fp.place_on_outline(paths, n, SP)`: along the lines. Every corner gets a drone, so
  not every count spaces evenly. `info["method"]` is `"even"`, `"adjusted"` (a stroke
  got one drone fewer to hit the count) or `"thinned"` (the count doesn't suit the
  shape); when it isn't even, `info["hint"]` lists nearby counts that are.
  `exact=False` keeps strokes even and returns up to n points.
- `fp.place_filled(paths, n, SP, lattice="hex")`: inside closed shapes (`"trimmed"`: a
  few points taken off the edge to hit the count). A single big character looks best
  filled: `fp.place_filled(fp.font_text_paths("1"), n, SP)`.
- `fp.outline_and_fill(paths, n, SP)`: a border plus a filled inside ("a blue shield
  with a gold border"); returns `(points, [border, fill], info)`.
- `info` also gives `width` and `height` in metres.

**Text**: 10–20 drones per character keeps it readable; more only makes huge letters
(64 drones on "HI" are 74 m tall). `info["warning"]` says when a text has fewer than 10
or more than 25 per character: tell the user and offer fewer characters or more drones;
if they keep it, build it as asked. Digits like 0 and 8 need the most. `fp.text` raises
on a character it cannot draw (É, Ő, Ñ, €) and names it, so that no letter vanishes
unnoticed. Ask the user: `unknown="plain"` draws accented letters without the accent,
`unknown="skip"` leaves them out, and `fp.font_text_paths` draws anything the font has
but needs far more drones.

### Combining elements

Give a word ~15 drones a letter and the rest to a decoration, then check
`info["method"]` of both.

- `fp.stack(a, b, ..., spacing=SP)`: one above the other, centred, first on top.
- `fp.beside(a, b, ..., spacing=SP)`: side by side (stars either side of "750").
- `fp.combine(face, eyes, mouth)`: as you placed them (features inside a face).
- `fp.ring_around(figure_pts, k, SP)`: k drones on a circle just outside a figure (it
  says how many fit if k is too many); join them with `fp.combine`.
- `fp.underline(pts, k, SP)`: k drones in rows underneath.

With `parts=True`, `stack`, `beside` and `underline` return `(points, [indices of each
element])`; `combine` always does. Those indices become named parts (section 4).

```python
word, info = fp.place_on_outline(fp.text("HI"), n=n // 2, spacing=SP)
small, _ = fp.place_on_outline(fp.heart(), n=n - n // 2, spacing=SP)
pts, idx = fp.stack(small, word, spacing=SP, parts=True)              # heart above the word
cfg["formations"].append(sc.formation("HI", sc.place(cfg, pts, bottom=20), hold_s=10,
                                      parts={"heart": idx[0], "word": idx[1]}))
```

**Spare drones.** When a figure would be too big with every drone on it (64 drones on
a heart outline are 90 m wide; 100 m from the spectators, 50–75 m is right), put fewer
on it and park the rest unlit in rows underneath. Light the figure by its part name
and the spares stay dark:

```python
fig, info = fp.place_on_outline(fp.heart(), n=44, spacing=SP)         # 63 m wide instead of 90
pts, idx = fp.underline(fig, n - 44, SP, parts=True)                  # the other 20 underneath
cfg["formations"].append(sc.formation("Heart", sc.place(cfg, pts, bottom=20), hold_s=10,
                                      parts={"heart": idx[0], "spare": idx[1]}))
cfg["lights"].append(sc.light("Heart red", "Heart", [(0, sc.COLORS["red"])], markers="heart"))
```

An outline's size goes with its drone count, and the sheet's advice gives the count
for the right size. With a lit `base_color`, add a black light on the spare part.
Filling the figure also makes it compact: the same heart filled is 39 m wide.

### Placing it in the sky

`sc.place(cfg, pts, bottom=20)` stands a 2D figure up facing the spectators (not
mirrored), lowest drone at `bottom` metres, centred over the show origin.

- **Size**: with the spectators' distance set, the figure is enlarged until the larger
  of its width and height is the middle of `width_ratio` (62% of its distance from the
  front row), never above the ceiling. Points made at the formation spacing can only
  grow, so a figure already bigger than 75% stays as it is, and the sheet's advice
  lists the ways out: fewer drones on it (spares, above), filling it, or moving it
  back. `size=None` keeps the size you made, `size=60` makes it 60 m wide.
- **Lean**: flat figures lean to face the spectators' eyes (`tilt=False` keeps one
  upright); `sc.scale`, `sc.lower` and `sc.fit_spacing` keep them facing the eyes.
- **Where**: `over="takeoff"` centres it over the middle of the takeoff spots, or give
  a point `(x, y)`; `offset=` moves it towards (+) or away from (−) the spectators.

**3D figures** keep their shape and are sized the same way (they don't lean):

```python
pts3, info = fp.fit_cloud(fp.sphere(), n, SP)                      # or fp.mesh_surface(obj)
cfg["formations"].append(sc.formation("Globe", sc.place(cfg, pts3, bottom=20), hold_s=12))
```

To color part of a 3D figure, pick its points by position before placing it (the
order stays the same), e.g. `[i for i, p in enumerate(pts3) if p[2] > 0]` for the top
half of a sphere, and use them as a part.

**Still 2.5D figures**: a model without motion, cut in half, with drones only on the
half that faces the spectators (moving figures do the same on every frame). They see
the same figure as a full 3D one, at the same size, with half the drones, and its
front keeps its depth (a face's nose, a car's bonnet).

```python
f, info = sc.relief_formation(cfg, "Head", bpy.data.objects["Head"], hold_s=12)
cfg["formations"].append(f)
```

- Only what the front shows gets drones: hidden surfaces (an arm behind the body, the
  inside of a cup) are left out as well as the back.
- `facing` is the object's front side (`"-Y"`, Blender's front view, by default). It
  is turned to the spectators, sized like any figure and leaned to face their eyes.
- `depth=0.5` flattens a very deep object to half its depth. `info` gives width,
  height, depth, the lean and `warnings`. A relief shallower than the formation
  spacing reads flat, and the warning says so.
- Its colors come from the model and play through "<name> colors", as for moving
  figures; they also come as parts (`info["colors"]`) for lights on part of it.
- Spin it only with `spin_axis="facing"`. Turned about the vertical, it shows its
  hollow back.

**Flat 2D figures from a model**: the outline the model shows from its front (a
rider on a horse, a car's profile), drawn like any 2D shape, each drone in the color
the model shows there:

```python
f, info = sc.silhouette_formation(cfg, "Hussar", bpy.data.collections["Hussar model"], hold_s=20)
```

`style="outline"` draws only the outline (crispest with few drones), `"fill"` only the
inside, `border="#FFC72C"` colors the border drones. It uses the model's pose on the
current frame and stands still. Prefer 2.5D for a moving figure: in a flat one, parts
that pass over each other (legs, an arm over the body) collide, and the figure has to
grow several times to keep them apart.

### Spinning

`spin_deg_s` turns a whole figure while it is held; the turn is rigid, so distances
stay safe. `spin_axis="facing"` turns it in its own plane, like a wheel; `"vertical"`
about its upright axis, like a globe, which makes a flat figure go edge-on and show
its mirrored back. Before giving a figure a spin, read `references/spinning.md`: which
axis to choose and when to ask, how long to hold it so that it ends facing the
spectators (`sc.hold_for_turn`), how fast its size lets it turn (`sc.max_spin`; the
sheet refuses faster) and how much room it sweeps.

### Characters and other animations

A rigged character, an Alembic cache, a simulation or keyframed empties work the
same way: pass the armature, mesh, collection or empties to `sc.animated_formation`.
Without a model, `an.flag`, `an.heartbeat`, `an.wave` and `an.bird` make a whole
animated figure. `references/animation.md` has importing, speed and changes.

## 4. Color and light

A figure made from a model brings its own colors ("<name> colors", section 3). Looks
color everything else, and add moving light on top of a figure's own colors.

### Looks

A look is the color of one part of the show, built from layers: a palette flowing
through the figure at the bottom, moving light on top (a glint sweeping across, comets
running round the outline, glitter, a firework burst), brightness layers that
breathe, twinkle or draw the figure on. The build works out every drone's color on
every frame from where it is as the spectators see it.

```python
cfg["looks"] += [
    lk.look("Rise", "Takeoff", [lk.gradient("aurora", "right", drift_s=8), lk.reveal("random", 4)]),
    lk.look("To heart", "Takeoff -> Heart", [lk.trail("comet")]),
    lk.look("Heart glow", "Heart", lk.recipe("heartbeat") + [lk.chase(palette="pearl", tail=0.12)], lead_s=2),
    lk.look("Home", "Return to home", [lk.gradient("champagne", "up")]),
    lk.look("Down", "Landing", [lk.solid("warm white"), lk.breathe(0.5, every_s=3)]),
]
```

- **Every hold and every flight gets a look**, takeoff and landing included
  (`"Takeoff"` is the climb, `"Return to home"` the flight back, `"Landing"` the
  descent). A figure in one still color, or a swarm flying dark, is what makes a show
  dull.
- Start from a **recipe** (`lk.recipe(name, palette, beat_s)`): `glow`, `glint`,
  `shimmer`, `chase`, `heartbeat`, `aurora`, `fire`, `ocean`, `rainbow`, `parts`,
  `reveal`, `firework`, and `comet` or `spark` for flights. `beat_s=60/BPM` puts its
  rhythms on the music's beat.
- **Palettes** (`lk.PALETTES`) are tuned for LEDs: saturated, bright, no dim blues.
  One palette per scene, one dominant hue and an accent; full white for peaks only.
- `lead_s=2` lights a figure while its drones arrive, so it forms in its colors.
  `markers="heart"` puts a look on one part; `lk.by_part` colors every part.
- Whole-figure flashes come at most 3 a second (`problems()` refuses faster: it can
  set off seizures).

Read `references/looks.md` before designing looks: color on LEDs, every layer and its
settings, the recipes, and timings that read from 100–300 m.

### Plain lights

A light is a single Skybrush light effect with a color ramp, for exact, still colors
(a brand color on one part, a word in warm white). It is tied to part of the
storyboard, so it moves with the show when the timing changes.
`sc.light(name, attach_to, stops, ...)`:

- `attach_to`: a formation (`"Heart"`), the flight between two consecutive entries
  (`"Heart -> HI"`), or the storyboard's own parts: `"Takeoff"` (the climb),
  `"Return to home"` (the flight back), `"Landing"` (the descent).
- `stops`: `[(position 0..1, color), ...]`, 32 at most. Colors are linear RGB, not what
  people write: use `sc.COLORS["gold"]` (white, warm white, red, orange, gold, yellow,
  green, cyan, blue, purple, magenta, pink, black) or convert with
  `sc.srgb("#FF69B4")` / `sc.srgb((255, 105, 180))`.
- `output`: `FIRST_COLOR` (one color, default), `GRADIENT_ZXY` (by height, stop 0
  lowest), `GRADIENT_YXZ` (side to side for spectators on ±X; `GRADIENT_XYZ` for ±Y;
  stop 0 is their left on +X / −Y, their right on −X / +Y), `INDEXED_BY_FORMATION`
  (along the outline), `TEMPORAL` (everyone through the colors over time).
- `interpolation="CONSTANT"` for hard bands; `fade_s`, `lead_s`, `tail_s` in seconds;
  `influence`. Later lights sit on top; a stop with alpha below 1 lets what is
  underneath through. More in `references/api.md`.

```python
cfg["lights"].append(sc.light("Heart red", "Heart", [(0, sc.COLORS["red"])], lead_s=2))
```

**Part of a figure in its own color**: point the light at a named part of the
formation. The drones that fly to that part get the light, and keep it as long as the
light lasts, also while flying on:

```python
cfg["lights"].append(sc.light("Heart", "HI", [(0, sc.COLORS["red"])], markers="heart"))
cfg["lights"].append(sc.light("Word", "HI", [(0, sc.COLORS["warm white"])], markers="word"))
cfg["lights"].append(sc.light("Heart home", "HI -> Return to home", [(0, sc.srgb("#E0115F"))],
                              markers="heart", formation="HI", fade_s=0))
```

- Use part names, not index lists: when a figure is re-placed (new size, new spacing),
  its new parts come with its new points and the lights stay right.
- Text letter by letter: `place_on_outline(fp.text(...))` returns `info["letters"]`
  (indices of each character, in reading order) and `info["chars"]`. Alternate colors:
  `{"red": [j for i, ix in enumerate(info["letters"]) if i % 2 == 0 for j in ix], ...}`.
- A different color for each element (each bar, each letter): one light per part is
  simpler and more exact than a gradient with hard bands.

**Twinkling**: `sc.twinkle(cfg, "Ring twinkle", "Ring", "white", per_second=0.7,
markers="ring")` makes each drone pulse between the color and a dim version at its own
random moment. Add the formation first (the length comes from its hold) and make the
twinkle again after changing that hold. One light holds 15 pulses, so past
15 / `per_second` seconds of hold (21 s here) they come slower. Export with
`light_output_fps` of at least 4 × `per_second`, or the pulses are lost.

**Checking colors** without a screenshot: `st.colors_at(frame)` gives
`{"#RRGGBB": drone count}` in the hex the user writes (#FFC000 comes back as #FFC000);
`st.colors_at(frame, by_height=True)` gives `[z, "#RRGGBB"]` per drone, lowest first.
Twinkling drones show as a spread of bright and dim shades.

## 5. Parameter sheet, then build

Show the user the sheet as a table before building:

```python
result = sc.describe(cfg)    # {"parameters": [[name, value], ...], "problems": [...], "advice": [...]}
```

- Each formation row gives its width and height, the larger of the two as a share of
  the distance from the spectators, how high they look up to it and how far it leans.
- `problems`: what would fail or be unsafe. Too many drones for the server, a figure
  without a point for every drone, points too close, a figure above the ceiling or too
  near the ground, a spin too fast, a takeoff spot or figure inside the keep-out, a
  light on something that doesn't exist. Fix these first.
- `advice`: what would look wrong from the front row. A figure outside 50–75% of its
  viewing distance, one not leaning to face the spectators, one seen more than 50° up,
  no spectator distance at all. Each item names the fix; tell the user, it is their
  call.

```python
result = sc.build_show(cfg)                 # new show
result = sc.build_show(cfg, replace=True)   # rebuild: deletes the existing show first
```

`build_show` sets the scene (`cfg["fps"]`, 25, from frame 0), the limits and the
location, puts the drones on their takeoff spots, runs takeoff, every formation, the
transitions, return to home and landing, adds the base color, the lights and the looks,
and ends with the safety check: about 20 s for 64 drones and two figures, about 3
minutes for a 9-minute show of 100 drones with looks on every part (most of it the
safety check, frame by frame). It returns the storyboard, the check and notes. It raises if a problem remains, if a show exists and `replace` is not set,
or if a Skybrush step fails (the message is the server's). A failed step leaves part
of a show behind and nothing counts as built: get the parameters back with
`cfg = sc.load_draft()`, fix the cause and build again with `replace=True`.

Reading the storyboard (`result["storyboard"]`, or `check_show.storyboard_summary()`
later): `breakdown` lists the seconds of every hold and flight. "Takeoff grid" is the
drones on the ground; "Takeoff" is when they hover at `takeoff.altitude`; the gap to
the first figure is the climb, which the vertical speed limit makes long (30–50 s to a
figure 20–80 m up). "Return to home" is when they hover over the landing spots,
"Landing" when they are down. A 64-drone show with two figures runs 3–4 minutes,
mostly flying between figures.

## 6. Review

`result["check"]["ok"]` should be true. `result["notes"]` gives the closest any drone
came to the spectators, and values within 5% of a limit: allowed (Skybrush plans
transitions right up to the limits), but tell the user; for headroom, lower the limits
and rebuild. Takeoff, return and landing keep a 10% margin of their own.
`sc.check()` runs the same check again later, keep-out included.

`violations` holds each kind with its segments (`"Takeoff -> Heart"`); fix them in `cfg`:

| Violation | Fix |
|---|---|
| `proximity` in a transition | Points in **both** formations at least the formation spacing apart (the sheet checks figures, so look at the takeoff spots or a hand-made figure); or a smaller safety distance if the drones allow it. A longer transition does not help |
| `velocity_up` / `velocity_down` | Lower `takeoff.velocity`, `landing.rth_velocity`, `landing.land_velocity`; in a spinning figure, a lower `spin_deg_s` |
| `acceleration` spikes of 1–2 frames | In a spinning figure: lower `spin_deg_s` or raise `spin_ramp_s`. In a hand-built show: mixed velocity profiles (manual pipeline) |
| `horizontal_below_min_nav_altitude` | Raise `takeoff.altitude` |
| `spectator_keep_out` | Move the figure back (`offset=-...`), or slow or stop a spin that sweeps forward |

Then look at each figure the way the spectators will:

```python
e = scn.skybrush.storyboard.entries["Heart"]
sc.look_from_spectators(cfg, frame=e.frame_start + e.duration // 2)   # middle of the hold
```

and take a screenshot with the Blender MCP screenshot tool (3D viewport). The view is
from the middle of the front row at eye height, in perspective: a figure that leans
right looks square-on. For a spinning figure use `frame=e.frame_start + 1`; mid-hold it
is partway through its turn. Without a spectator distance it falls back to
`st.look_from(cfg["audience"], ...)`, a flat view from that side that fits the swarm
(pass the same `distance=` each time to compare sizes). Both hide overlays and viewport
lighting, which would falsify the colors, and shade the drones by object color, their
LED colors (by material color every drone is white); the background is grey, so judge shape and
color, not mood: unlit spares show as black dots there and are invisible at night.
Call `st.restore_view()` when done.

**See it at night.** The viewport is grey and shows one frame; the preview draws the
show as the spectators see it after dark, glowing points on a night sky:

```python
cells = pv.sheet(cfg, r"<folder>/show_sheet.png")    # the middle of every hold and flight, side by side
pv.video(cfg, r"<folder>/show.mp4", every=2, width=960, height=540)   # the whole show, or start=, end=
```

`sheet` returns `[[cell, frame, what], ...]` (cells left to right, top to bottom) and
takes about a second. `video` takes about 15 s per 100 frames drawn (`every=2` draws
every other one: a 9-minute show in about 15 minutes, so offer `start=`/`end=` for one
part first), and `audio=` puts the music under it. Look at the sheet
yourself (open the PNG with your file-reading tool) before showing it: a dark cell is
a part with no look, a cell in one flat color a look with nothing moving. Then give
the user both files. Save them where the user says, never into the skill's folder.

Report the storyboard as a table, each figure's size, and the safety numbers in plain
words ("closest two drones 3.1 m apart, against a 3 m limit; nothing within 98 m of the
spectators").

## 7. Changes

Every change goes through the parameters:

```python
old = sc.load(); cfg = sc.load()
cfg["takeoff"]["altitude"] = 8              # e.g.
result = sc.compare(old, cfg)               # {"changed": [[row, before, after]], "problems", "advice", "new_advice"}
# show the user the changed rows and any new advice, then:
result = sc.build_show(cfg, replace=True)
```

| The user wants | Change |
|---|---|
| Hover height after takeoff, before landing | `cfg["takeoff"]["altitude"]`, `cfg["landing"]["rth_altitude"]` |
| A figure held longer or shorter | `hold_s` of its entry in `cfg["formations"]` (find it by `["name"]`) |
| A figure higher, lower, bigger | `sc.lower(cfg, name, metres)` (negative raises it), `sc.scale(cfg, name, 1.2)` (about its centre, keeping its bottom and parts) |
| A figure with a different design | New points, `sc.place(...)`, and replace its entry with `sc.formation(name, points, hold_s, parts=...)`; lights on part names follow |
| Another figure, a different order | Add, remove or reorder `cfg["formations"]`; fix lights that point at a removed one |
| A color, a palette, an effect | the layers of its look in `cfg["looks"]` (find it by `["name"]`); `stops` of a plain light in `cfg["lights"]` |
| Livelier or calmer light | add or remove layers (a glint, glitter, a chase), shorter or longer `every_s` / `drift_s`, or another recipe |
| Dark or lit between figures | a look on the flight (`"A -> B"`), or `cfg["base_color"]` |
| A kinetic figure faster, bigger, another design | Make it again with `sc.kinetic_formation(..., size=, design)` and replace its entry; its looks follow by name |
| Faster or slower takeoff and landing | `takeoff.velocity`, `landing.rth_velocity`, `landing.land_velocity` (m/s average; the peak is 1.5 ×) |
| A bigger keep-out | `cfg["spectators"]["keep_out"]`; the sheet names any spot or figure now inside it |
| An animated figure faster, slower, another part of the clip | Make it again with `sc.animated_formation(..., speed=, frames=)` and replace its entry: `references/animation.md` |
| A figure's motion or colors different | Change the design (presets, keyframes, materials) in its design scene, make it again with `sc.animated_formation` and replace its entry |
| A 2.5D figure deeper, flatter, another side to the front | Make it again with `sc.relief_formation(..., depth=, facing=)` and replace its entry |
| A figure turning faster | Up to `sc.max_spin(cfg, f)`; beyond that the figure must get smaller or the speed limits higher |
| Takeoff spots, limits | As in the interview. A lower ceiling can leave figures above it: `sc.lower` if there is room below, otherwise fewer drones on the figure (spares) or a more compact design |
| Spectators further away or closer | `cfg["spectators"]["distance"]`, then `sc.fit_to_spectators(cfg)`: read `references/changes.md` |
| A different safety distance | `cfg["safety"]["distance"]`, then `sc.fit_spacing(cfg)`: read `references/changes.md` |
| A shorter show | `references/changes.md` lists what saves time |
| The show somewhere else on the map | `cfg["location"]`, then `sc.relocate(cfg)` instead of a rebuild. It refuses when anything else changed, or when the takeoff spots are GPS points (then rebuild) |

Also:
- **Work over several calls** (a change not built yet): `sc.save_draft(cfg)` /
  `sc.load_draft()`. `sc.load()` returns what was built.
- If the user keeps the parameters in a file, offer to write it again after a change.
- A rebuild makes the show again from `cfg`: anything changed by hand in Blender
  (keyframed colors, moved markers) is lost. Ask first if the user has been editing.
- **Deleting a show**: `st.remove_show("SceneName")` deletes it completely, then the
  scene (deleting the scene alone leaves hundreds of objects behind). Only with the
  user's OK, and after `st.restore_view()` if you changed the view. The add-on may
  later recreate an empty "Drones" collection; that is harmless.

## 8. Export

Ask where to save; don't overwrite without asking.

```python
r = st.export_skyc(r"<folder>/show.skyc", output_fps=5, light_output_fps=lk.light_fps(cfg))
result = {"export": r, "contents": st.read_skyc(r["file"]) if r["file"] else None}
```

- `export_skyc` retries: the community server sometimes answers HTTP 500 while Blender
  still reports success.
- `read_skyc` shows what is in the file: drone count, duration, show location and
  heading, safety limits. Confirm they match what the user asked for.
- **Local test server**: its .skyc follows Blender's paths only approximately, and can
  accelerate harder than the limits. Read the file back with
  `python "<this skill's base directory>/local_server/check_skyc.py" <file>`
  (closest pair, top speeds, peak acceleration, highest point) and give the user those
  numbers, with the reminder that the file is for preview only.
- `output_fps` should divide the scene fps (25 → 5). `light_output_fps` is 25 when a
  look sparkles, flashes or chases quickly (`lk.light_fps(cfg)`; at 5 those changes
  are lost), else 5. Options: `export_audio` (one .mp3 in the Video Sequence Editor),
  `export_cameras`.
- A .skyc opens in Skybrush Viewer (preview) and Skybrush Live (flying), which places
  the show by its origin and heading. CSV: `bpy.ops.export_scene.skybrush_csv`. On the
  community server KMZ fails with a server error and the validation PDF is refused;
  third-party formats are PRO.

## Reference files

- `references/location.md`: GPS coordinates and files: the show origin and heading,
  GPS takeoff spots (single spots, a grid, an area on the ground), spectators at a GPS
  point, spots from a CSV, moving a built show on the map.
- `references/show-design.md`: what makes a show captivating: the arc, pacing,
  holds and flights, music, what suits around 100 drones, palettes by occasion, an
  example plan.
- `references/looks.md`: designed, moving color: color on LEDs, palettes, every
  layer, the recipes, timings that read from afar.
- `references/kinetic.md`: kinetic figures: the designs, what the speed limits allow,
  size and color.
- `references/spinning.md`: figures that turn while they are held.
- `references/animation.md`: moving figures: designing one (model, motion presets,
  colors that change), characters and imported files, speed, changes.
- `references/changes.md`: changes that touch every figure (spectators moved, another
  safety distance, a shorter show).
- `references/manual-pipeline.md`: the build step by step and why each step is done
  that way; editing a show by hand or one made outside this skill; keyframed colors;
  QR codes, CSV imports.
- `references/api.md`: every Skybrush operator and property, light-effect fields,
  custom color functions, what the community server allows.
- `local_server/`: the unofficial local test server for previewing shows of more than
  64 drones on screen (`README.md` first), and `check_skyc.py`, which reads a .skyc's
  flight back.
- `scripts/`: `show_config.py` (`sc.`), `formation_points.py` (`fp.`), `show_tools.py`
  (`st.`), `animations.py` (`an.`), `looks.py` (`lk.`), `kinetic.py` (`kn.`),
  `preview.py` (`pv.`), `check_show.py`. Each starts with an index of what it holds, and
  every docstring says what a function takes: read it when an example doesn't cover a
  case.
- `evals/`: test requests for checking the skill after changing it (they need a
  running Blender with the Skybrush add-on and the Blender MCP server).
