# Moving figures

Every figure of a show is designed as a short Blender animation, a model with motion
and colors, and `sc.animated_formation` turns it into a formation that moves while it
is held. The model can be built for the occasion, imported, a rigged character, shape
keys, a simulation, an Alembic cache, Geometry Nodes, or keyframed empties.

```python
src = bpy.data.collections["Car model"]             # or an object, an armature, a list of objects
f, info = sc.animated_formation(cfg, "Car", src, frames=(1, 301), hold_s=16)
cfg["formations"].append(f)
result = {k: v for k, v in info.items() if k != "picked"}
```

## Designing a figure

1. **A design scene** per figure: `st.new_scene("Design Car")`, then back to the show
   scene before building. The design stays in the file for later changes.
2. **The model**, facing −Y (Blender's front view), a few metres big, built from
   simple shapes, extruded text (`bpy.data.curves.new(type="FONT")`, `extrude`), an
   imported SVG given depth, or a file. What reads in the sky: a strong silhouette,
   parts in distinct colors, and depth on the front (wheels standing out from the
   body, a nose on a face). Fine detail under ~1/20 of the figure is lost between the
   drones. Put the parts in a collection called "<Figure> model".
3. **Motion**: presets (below), or keyframes, an armature or shape keys for anything
   else. A motion reads when part of the figure moves against the rest (wheels
   rolling, a wing beating, an arm waving) or the whole turns enough to show its
   depth. Keep it cyclic, so the clip ends where it began.
4. **Colors**: the materials' Base Color (or an image texture, or a color
   attribute). The color presets below change them over time; keyframed material
   colors work too. All of it plays in the show.
5. **Turn it into drones**: `sc.animated_formation(cfg, name, model, frames=an.clip(model,
   seconds), hold_s=...)`. Report `info`'s size, speed, hold and colors to the user.

### Presets

`an` (animations.py) puts motion and changing colors on any model: one object, a list
or a collection. Combine them freely; each is cyclic and starts at rest. Motion goes
on a rig, an empty at the model's base its parts are parented to, so the model moves
as one.

| Call | What it does | Default pace |
|---|---|---|
| `an.turn(model, degrees, seconds)` | turns about the vertical, side to side: shows the depth | 10° each way, 12 s |
| `an.sway(model, degrees, seconds)` | rocks side to side about its base, in the spectators' view | 4°, 14 s |
| `an.bob(model, height, seconds)` | floats up and down | 5% of its height, 8 s |
| `an.breathe(model, amount, seconds)` | grows and shrinks from its base | 5%, 10 s |
| `an.spin_parts(parts, axis, turns_per_second)` | turns parts round their own centre and local axis (wheels, a propeller, a sun's rays) | one turn in 40 s |
| `an.ripple(obj, amplitude, wavelength, seconds)` | a wave running through the surface (needs a dense mesh) | |
| `an.color_sweep(model, colors, axis, seconds)` | bands of colors sliding across it | 4 s a round |
| `an.color_pulse(model, colors, seconds)` | all of it fading between colors | 2 s |
| `an.shine(model, color, axis, seconds)` | a band of light passing over its own colors, a glint | 4 s |
| `an.clip(model, seconds)` | the frames for `animated_formation` | |

Pick the clip length as a whole number of each cycle (turn 12 s and a 6 s shine fit
in 12 s); a part turning once in 40 s simply turns a third of the way in 12 s. The
color presets replace the colors of the objects they are put on with a color
attribute (shine keeps the materials' colors under its band), so put them on the
parts that should change.

**Pace.** The sky version is about 25 times the size of a model a few metres long, so
every motion runs 25 times faster there, while drones move at most ~2 m/s up or down
and ~10 m/s sideways. The defaults are paced for that: a car 4.4 m long, 100 drones,
spectators 150 m away, turning, rolling its wheels and shining, plays at 0.74 of its
designed speed. When `info["speed"]` comes out well below 1, lengthen the presets'
`seconds` or lower their amount, rather than letting the figure crawl. Colors have no
such limit, but they play at the figure's speed too.

It is one entry of the show like any other: transitions, lights on parts, the sheet,
the build and the safety check all work as for a still figure. Skybrush flies the
drones to the first pose and away from the last one.

## Getting an animation

Ask where it comes from (SKILL.md's interview has the question). Three answers:

- **In the file already**: ask which object, and which frames if the timeline holds
  more than one move.
- **A file**: import it into a scene of its own, so the show scene stays clean.
  `animated_formation` samples the source in whatever scene it is in.

  ```python
  show = scn
  src_scene = st.new_scene("Source")             # switches to it
  bpy.ops.import_scene.fbx(filepath=r"<folder>/dance.fbx")   # Mixamo and most rigs
  # bpy.ops.wm.alembic_import(filepath=r"<folder>/cloth.abc")  # caches from Houdini, Maya, C4D
  bpy.context.window.scene = show
  ```

  Mixamo: download FBX with skin; "In Place", where a clip offers it, keeps a walk
  or run from travelling. A BVH (motion capture) brings bones only; it needs a mesh
  bound to them.
  The user downloads it: Claude doesn't fetch animations. Common sources: Mixamo
  (rigged characters and motions, free with an Adobe account), Sketchfab and asset
  packs (animals, birds, machines; check each model's licence before a public show),
  their own work from Blender, Maya, Houdini or Cinema 4D.
- **Nothing yet**: make one in Blender ("Made in Blender" below), or model something
  simple for the occasion with shape keys, an armature or Geometry Nodes.
- **Which object**: an armature stands for its meshes, and the drones go on their
  vertices. A Geometry Nodes result works when its vertex count is the same on every
  frame; instances must be realized. Objects without geometry (empties) count by
  their origin, one point each.

## What happens to it

1. **Sampled**: points spread over the surface the spectators see (`relief=True`,
   the default), each followed on its spot of the skin on every frame of `frames`
   (default: the keyed range), with armature, shape keys and modifiers applied. A
   point counts when the front shows it on at least 80% of the clip: the back, the
   inside, and parts that turn away or pass behind others for long get no drones.
   `relief=False`, and a source without a surface (empties), use the vertices all
   round. `step=2` samples every other frame for long or heavy clips.
2. **Picked**: one point per drone, chosen to stay as far apart as possible over the
   whole clip. Points that pass through each other, such as a hand touching the body,
   are not both picked.
3. **Turned**: about the vertical, so that the source's `facing` side ("-Y", the side
   Blender's front view shows) faces the spectators. A character modelled facing +X
   needs `facing="+X"`. Seen from above, nothing turns.
4. **Sized**: scaled so that the closest two drones ever come is the formation
   spacing (`info["scale"]`: often 20–30 × a human-sized character), then enlarged
   for the spectators like `sc.place` does, measured over the whole clip: 62% of
   its distance, never above the ceiling. `size=None` keeps the smallest size;
   `size=60` makes it 60 m wide. It leans to face the spectators' eyes (a 2.5D figure
   by its front, a flat clip by its plane; `tilt=False` keeps it upright).
   `depth=0.5` flattens a deep model to half its depth.
5. **Placed**: `bottom`, `over` and `offset` as in `sc.place`, also over the whole clip.
6. **Smoothed** over `smooth_s` (0.1 s of the clip). Kinks, such as motion-capture
   jitter or a modifier's hard start, are jolts a drone can't fly, and playing slower
   barely softens them: on a waving flag, smoothing let it play three times faster.
   `smooth_s=0` keeps the clip exact; more smooths away detail.
7. **Timed**: `speed="auto"` plays it as fast as the safety limits allow, 10% under
   them and at most as animated. It eases in and out over `ramp_s` (2 s), so the
   drones start and stop at rest the way transitions leave them. The hold is the
   clip's length at that speed plus `ramp_s`. `hold_s=20` caps it: only as much of
   the clip as fits in 20 s is used, which suits a cyclic animation that can stop
   anywhere.
8. **Colored** (`colors=True`): each drone's color from the source: its color
   attribute, else the image or color on its material's Base Color. With `relief`,
   on every frame, so colors that change in the design change in the show, timed with
   the motion. The build plays them through a light effect of their own, "<name>
   colors" (an image: one row per drone, one column per frame), coming on 2 s before
   the hold. The first frame's colors also come as parts named by hex, for lights that
   change part of the figure. `info["colors"]` counts drones per color and says when
   they change over time.

## Made in Blender

`animations.py` (`an`) builds a few cyclic animations in a scene of its own
("Source"), with a material per color, so the drones take the colors:

```python
import animations as an
src = an.flag(["#CE2939", "#FFFFFF", "#477050"], stripes="horizontal")
f, info = sc.animated_formation(cfg, "Flag", src["object"], frames=src["frames"], hold_s=20)
```

| Call | What it is | With 48 drones, spectators 150 m away, default limits |
|---|---|---|
| `an.flag(colors, stripes="vertical")` | A flag waving from its pole on the spectators' left; stripes left to right or (`"horizontal"`) top to bottom | 94 m wide, plays at 0.12 ×: a ripple every 8 s |
| `an.heartbeat(color)` | A heart beating "lub-dub" | plays at 0.1 ×: a beat every 10 s |
| `an.wave(colors)` | A ribbon with a wave running along it, left to right | 109 m long, plays at 0.06 × |
| `an.bird(color)` | A bird seen from the front, flapping | 105 m wide, plays at 0.02 ×: one flap takes about a minute |

Every one has its size and speed parameters in its docstring (`waves`, `amplitude`,
`swell`, `angle`, `seconds`). Their sources are a few metres big and move once a
second; `animated_formation` makes them sky-sized and slows them to the limits, as for
any animation. Big motions crawl: the bird's wingtips sweep tens of metres, so it is
the slowest; a smaller `angle` flaps faster. Use `hold_s=` to keep the hold short.
They are ordinary Blender animations (keyframes, or a Geometry Nodes ripple), so the
user can open the Source scene and change them. `an.remove(src["made"])` deletes one
again, and the Source scene once it is empty.

For anything else (a logo that breathes, a figure that waves an arm), build the
motion in Blender the same way: shape keys or keyframes for a few poses, an armature
for limbs, Geometry Nodes for ripples. Facing −Y, a few metres big.

## Speed: tell the user

A figure 25 times the size of the source moves 25 times faster, so most clips play
slowly: `info["speed"]` is the factor, and `info["warnings"]` says it in words below
0.34 ("2.0 s of animation take 9 s"). Before building, tell the user the speed, the
hold and the size. What plays faster:

- calmer motion: swaying, waving, breathing, a slow turn, wings flapping, a flag in
  the wind. Fast dance moves, kicks and jumps crawl;
- a smaller figure: `size=None`, or a show with fewer drones (fewer points spread
  wider on the same body, so less scale is needed). More drones need not help;
- higher limits, if the drones and the permit allow (`cfg["safety"]`);
- a little more smoothing (`smooth_s=0.2`) when the sheet's acceleration is near
  its limit while the speeds are well under theirs: that is kinks, not motion;
- a shorter piece of the clip (`frames=`, or `hold_s=` for a cyclic one), which
  doesn't change the speed but keeps the hold reasonable.

A walk or run that travels makes the figure cross the sky: its whole path is sized
and kept out of the keep-out. Use an in-place clip for a figure that stays put.

## Changes

- Moving, resizing and leaning (`sc.lower`, `sc.scale`, `sc.fit_to_spectators`,
  `sc.fit_spacing`) move the whole motion with the figure. A bigger figure moves
  faster: the sheet refuses one past the limits and says so. Make it again with
  `sc.animated_formation(..., speed="auto")` and replace its entry.
- Another speed, frame range, facing, source, motion or colors: change the design,
  make it again with the new arguments, replace the entry in `cfg["formations"]` and
  rebuild. Its own colors come along; lights on its color parts carry over when the
  colors stay the same.
- A longer hold (the formation's `hold_s` in `cfg`) keeps the last pose still after
  the motion. A shorter one would
  cut the motion mid-move, and the sheet refuses it.
- An animated figure cannot also spin: animate the turn in the source instead.

## What the sheet and the review show

- The formation row gives the size over the whole clip, the playback speed, the
  fastest sideways, up and down speeds, the hardest acceleration, and the closest the
  drones come during the motion.
- `problems` refuses a motion past a limit, points closer than the formation spacing
  at any moment, any pose above the ceiling, near the ground or in the keep-out,
  and a hold shorter than the motion.
- Look at it at the start, the middle and the end of its hold
  (`sc.look_from_spectators(cfg, frame=...)`, SKILL.md section 6): a figure that
  reads well at rest can turn into a blob in a pose where limbs overlap.

## Storage

The motion is stored in the parameters, one position per drone per frame, and colors
that change likewise: about 250 KB for 40 drones and 9 s of motion. The parameters stay self-contained, so the source can change
or go without changing the show. `f["source"]` records the objects, frames, speed
and facing used, to make it again the same way.
