# Building a show step by step

`show_config.build_show()` does all of this for you. Read this file when you need to
go beyond it: editing one part of an existing show, a show the user made by hand, an
animated formation, or debugging a failed build. Variables as in SKILL.md's loader,
plus the numbers from the parameters:

```python
import math
cfg = sc.load()                                    # or the dict you are working on
d = sc.derived(cfg)
SAFE, SPACING = cfg["safety"]["distance"], d["formation_spacing"]
FPS = scn.render.fps
ops, sb = bpy.ops.skybrush, scn.skybrush.storyboard
```

A show made outside this skill has no stored parameters (`sc.load()` is `None`). Make
a set that matches it, so that the helpers work with its own limits:

```python
cfg = sc.default_config(len(st.drones()))
lim = st.preflight()["limits"]
cfg["safety"].update(distance=lim["safety_distance"], max_velocity_xy=lim["max_velocity_xy"],
                     max_velocity_up=lim["max_velocity_z"], max_velocity_down=lim["max_velocity_z"],
                     max_acceleration=lim["max_acceleration"], max_altitude=lim["max_altitude"],
                     min_nav_altitude=lim["min_nav_altitude"])
```

## Contents
1. The pipeline and the order it must run in
2. Why each step is written this way
3. When a step fails
4. Editing a finished show
5. Timing and transition options
6. Keyframed colors
7. Other ways to get markers

## 1. The pipeline

```python
sc.apply(cfg)                                     # fps, limits, location into Skybrush

# Takeoff grid: collections, drones, the "Takeoff grid" entry. The layout passed here
# does not matter; the drones are moved to their real spots right after.
n = cfg["drones"]
cols = math.ceil(n ** 0.5)
st.step("grid", lambda: ops.create_takeoff_grid(rows=math.ceil(n / cols), columns=cols,
                                                drones=n, spacing=3.0))
from sbstudio.plugin.model.formation import ensure_formation_consists_of_points
spots = sc.takeoff_positions(cfg)
for drone, (x, y) in zip(st.drones(), spots):
    drone.location = (x, y, 0.0)
ensure_formation_consists_of_points(sb.entries[0].formation, [(x, y, 0.0) for x, y in spots])
scn.frame_set(0)

# Takeoff. CLIMB is the distance drones keep while climbing and descending: the safety
# distance, or the formation spacing when the spots are closer together than that,
# which makes Skybrush send them up in layers.
CLIMB = sc.climb_spacing(cfg)
st.step("takeoff", lambda: ops.takeoff(start_frame=0, velocity=d["takeoff_velocity"],
                                       altitude=cfg["takeoff"]["altitude"],
                                       use_custom_spacing=True, spacing=CLIMB, altitude_shift=5))
sb.entries["Takeoff"].transition_velocity_profile = "SMOOTH"   # before appending anything

# Formations: create, append, set how long each holds. `points`: 3D, one per drone,
# at least SPACING apart (e.g. from sc.place).
fp.create_formation("Heart", points)
st.step("append Heart", lambda: ops.append_formation_to_storyboard())
sb.entries[-1].duration = 10 * FPS

# Plan every transition BEFORE return-to-home.
st.step("transitions", lambda: ops.recalculate_transitions(scope="ALL"))

# Return to home, then land, each from the end of the storyboard.
st.step("rth", lambda: ops.rth(start_frame=sb.frame_end, velocity=d["rth_velocity"],
                               altitude=cfg["landing"]["rth_altitude"],
                               use_custom_spacing=True, spacing=CLIMB, altitude_shift=5))
st.step("land", lambda: ops.land(start_frame=sb.frame_end, velocity=d["land_velocity"],
                                 use_custom_spacing=True, spacing=CLIMB))
ops.update_frame_range_from_storyboard()
ops.update_time_markers_from_storyboard()

# Colors, then the safety check (with the spectators' keep-out when cfg has them).
st.base_color((0.0, 0.0, 0.0))                    # every drone dark until a light says otherwise
st.light_effect("Heart red", "Heart", [(0, sc.COLORS["red"])])
result = sc.check(cfg)
```

Takeoff, return-to-home and landing all start from where the drones stand at the
first frame, so moving the drones (and the "Takeoff grid" markers) to custom spots
before takeoff is enough: they take off there and land back on the same set of spots.

## 2. Why it is written this way

- **Transitions before return-to-home.** RTH measures the distance from where the
  drones are at its start frame. Without planned transitions they are still at
  takeoff height, RTH thinks the trip is short, and the drones later drop at 25+ m/s.
- **Formation spacing = 1.45 × the safety distance.** The planner only keeps drones
  about 0.7 × the smallest marker spacing apart during a transition. Measured: 3 m
  spacing gave 2.28 m in transitions, 4.35 m gave 3.08 m. A longer transition does not
  help; the paths stay the same.
- **Speeds = limit / 1.5.** Takeoff, RTH and landing take an average speed; with the
  SMOOTH profile the peak is 1.5 × that (2.25 m/s measured for 1.5). RTH uses
  `velocity` for the whole 3D distance (`velocity_z` only matters for smart RTH).
- **Takeoff profile.** Skybrush's default is a LINEAR takeoff flowing into a
  SMOOTH_FROM_RIGHT first transition: a velocity jump of up to 1.5 m/s in one frame,
  reported as an acceleration spike. SMOOTH on the Takeoff entry before appending the
  first formation makes the drones pause at takeoff height instead, and the next
  entry then gets SMOOTH by itself.
- **Script defaults.** Operators run from a script use their plain defaults
  (`start_frame=0`, `spacing=3`), not what the UI popup would fill in. Always pass
  `start_frame` and `spacing`.
- **Where drones land.** RTH picks the safest assignment, so a drone does not return
  to its own spot, only to one of the spots; per-drone homing needs smart RTH (PRO).
  Skybrush drones land by themselves when the trajectory ends, but the landing entry
  makes the preview end on the ground.

## 3. When a step fails

Server errors arrive as a `RuntimeError` from the operator call, carrying the server's
message ("Request contains too many points; maximum allowed is 64" and so on). Some
operators add their storyboard entry *before* asking the server, so a failure can leave
a half-made entry behind. Read `check_show.storyboard_summary()`, remove what should
not be there (`st.remove_entries(...)`), fix the cause and redo that step.

When it was `sc.build_show` that stopped, rebuilding is simpler. It keeps the
parameters it was building as the draft, and `sc.load()` returns nothing until a build
has finished: `cfg = sc.load_draft()`, fix the cause, `sc.build_show(cfg, replace=True)`.

## 4. Editing a finished show

- **Through the parameters** (preferred): `cfg = sc.load()`, change it,
  `sc.build_show(cfg, replace=True)`. Everything is rebuilt, including lights from
  `cfg["lights"]`; hand-made changes (keyframed colors, moved markers) are lost, so say
  so before rebuilding a show the user has touched.
- **Location only**: `sc.relocate(cfg)` writes a new origin, heading or show type into
  Skybrush and the stored parameters without a rebuild (`references/location.md`).
- **By hand**: don't just recalculate everything after RTH and landing exist when
  formations changed: the RTH matching can change while the landing stays
  index-to-index, and drones then cross on the way down. Remove the two entries with
  `st.remove_entries("Landing", "Return to home")` and redo the transition, RTH and
  land steps. Moving entries in time without touching formations is fine with a plain
  `recalculate_transitions`.

## 5. Timing and transitions

- `append_formation_to_storyboard` asks the server how long the transition needs under
  the current limits and sets the start frame. Expect 15–75 s; tall figures take
  longest because of the vertical speed limit (takeoff to a heart 20–100 m up: 72 s).
- An entry's last frame is `frame_start + duration - 1` (`entry.frame_end`);
  `sb.frame_end` is the last frame of the storyboard. Entries must not overlap.
- To move an entry, shift it and everything after it by the same amount, then
  `recalculate_transitions` and check again. A shorter transition means higher speeds.
- Per entry (the transition *into* it): `transition_type` (`AUTO` / `MANUAL`),
  `transition_velocity_profile` (`SMOOTH`, `LINEAR`, `SMOOTH_FROM_LEFT`,
  `SMOOTH_FROM_RIGHT`), `transition_schedule` (`SYNCHRONIZED` / `STAGGERED` with
  per-drone delays), `schedule_overrides`, `is_locked`. Staggered transitions follow
  the marker order (`ops.reorder_formation_markers(type="ENSURE_SAFETY_DISTANCE")`);
  documented by Skybrush, not tested here.
- Music: one .mp3 strip in the Video Sequence Editor can go into the .skyc
  (`export_audio=True`). Frame = seconds × fps.

## 6. Keyframed colors

Light effects (SKILL.md) are better almost always: they move with the storyboard and
are rebuilt from the parameters. Keyframes are for one-off, per-drone control:

```python
scn.frame_set(sb.entries["Heart"].frame_start)
st.select_where(lambda p: p.z > 60)
ops.apply_colors_to_selection(primary_color=(1, 1, 1), color="PRIMARY", fade=False)
```

Two traps: color each drone **once per frame** (coloring all red and then the top
white at the same frame makes the top fade in red over the whole flight before it),
and `fade=True` fades from the previous keyframe however far back it is. Keyframes are
not stored in the parameters and are lost on a rebuild.

## 7. Other ways to get markers

- **Animated formations**: `sc.animated_formation` makes them from an animation
  (`references/animation.md`); `build_show` keyframes the marker empties along the
  stored motion. Skybrush can also take an animated mesh directly
  (`ops.create_formation(name=..., contents="SELECTED_OBJECTS")` with its marker
  vertices in a vertex group named `Drones`); the drones follow the markers for as
  long as the storyboard entry lasts.
- **QR code**: `ops.add_markers_from_qr_code(text=..., spacing=SPACING)` fills the
  selected empty formation, centred on the 3D cursor (set `scn.cursor.location`
  first). Needs far more than 64 drones.
- **Files**: static CSV (`Name,x,y,z[,R,G,B]`), zipped per-drone CSV animations.
  Append the empty formation to the storyboard before generating markers into it.
