# Skybrush Studio for Blender: scripting reference

Taken from the add-on itself (Skybrush Studio 5.1.0 on Blender 5.3), its source, and the
official docs (docs.skybrush.io/public/skybrush-studio-for-blender/latest). Items marked
"tested" were run on the free community server. If the user's version differs, list the
operators again rather than trusting this file:

```python
import bpy
result = {n: [p.identifier for p in getattr(bpy.ops.skybrush, n).get_rna_type().properties
              if p.identifier != "rna_type"] for n in dir(bpy.ops.skybrush)}
```

The add-on's source is the final word on behaviour:
`<Blender user scripts>/addons/vendor/skybrush/sbstudio/` (`plugin/operators/*.py`,
`plugin/model/*.py`, `plugin/constants.py`).

## Contents
1. Operators by panel
2. Exporters
3. Scene properties (`scene.skybrush`)
4. StoryboardEntry and LightEffect fields
5. Custom light-effect functions
6. Import file formats
7. What the community server allows, and PRO features
8. Add-on internals the bundled scripts rely on

---

## 1. Operators (`bpy.ops.skybrush.*`)

`★` = asks the Skybrush Studio Server (needs online access; fails with a `RuntimeError`
carrying the server's message).

### Skybrush tab
| Operator | Params (defaults) | Notes |
|---|---|---|
| `setup_scene` | – | "Initialize Add-On": sets viewport shading so drone colors show. Polls true only with a 3D view as `space_data` (use `bpy.context.temp_override(area=..., region=..., space_data=...)`) and only when something needs changing. From a script, calling `sbstudio.plugin.model.led_control.set_expected_3d_viewport_shader_configuration_of_context(context)` does the same and is simpler (tested) |
| `run_all_migrations` | – | Upgrade a file made with an older add-on version |
| `create_drone_group` / `remove_drone_group` | – | Drone Groups panel |
| `add_drones_selected_to_drone_group` | – | Adds the selected drones to the active group |
| `select_drones_from_drone_group` | – | |
| `clear_drone_group` | `drone_group=""` | |
| `move_drone_group_up/down` | – | |

### Formations panel
| Operator | Params (defaults) | Notes |
|---|---|---|
| `create_takeoff_grid` | `rows=8, columns=8, drones=64, empty_slots=0, spacing=3.0, use_advanced_settings=False, use_separate_column_spacing=False, spacing_col=3.0, drones_per_slot_row=1, drones_per_slot_col=1, intra_slot_spacing_row=0.5, intra_slot_spacing_col=0.5` | Creates the collections, the drones and the "Takeoff grid" entry. No server call |
| `takeoff` ★ | `start_frame=0, velocity=1.5, altitude=6, altitude_is_relative=False, use_custom_spacing=False, spacing=3, altitude_shift=5` | `velocity` is the average climb speed; the entry gets a LINEAR profile (constant speed) unless you change it; with SMOOTH the peak is 1.5 × (tested). `spacing` is used as given from a script. If the grid is tighter than `spacing`, the swarm climbs in layers `altitude_shift` apart (tested: 3 m grid, spacing 4.35 → 4 layers) |
| `rth` ★ | `start_frame=0, velocity=4, velocity_z=2, altitude=10, use_custom_spacing=False, spacing=3, altitude_shift=5, use_smart_rth=False, to_aerial_grid=False` | Duration = longest 3D distance / `velocity`; `velocity_z` only for smart RTH (PRO). Layered like takeoff. Start frame is clamped to the end of the storyboard. Run after `recalculate_transitions` |
| `land` ★ | `start_frame=0, velocity=1, altitude=0, use_custom_spacing=False, spacing=3, spindown_time=5` | Straight down, SMOOTH, index-to-index (MANUAL). `spindown_time` separates layers |
| `create_formation` | `name, contents` ∈ `EMPTY, ALL_DRONES, SELECTED_OBJECTS, POSITIONS_OF_SELECTED_OBJECTS` (Object mode) / `POSITIONS_OF_SELECTED_VERTICES` (Edit mode) | Selects the new formation (`scene.skybrush.formations.selected`) |
| `update_formation` | `update_with` (same enum) | Replaces the selected formation's markers |
| `remove_formation` | – | Removes the selected formation and any meshes used only by it |
| `select_formation` / `deselect_formation` | – | |
| `reorder_formation_markers` | `type` ∈ `NAME, SHUFFLE, REVERSE, X, Y, Z, EVERY_2, EVERY_3, EVERY_4, ENSURE_SAFETY_DISTANCE` | Order matters for staggered/manual transitions and for `INDEXED_BY_FORMATION` light effects |
| `get_formation_stats` | – | Shows counts, size, minimum distance in the UI; from a script use `check_show.formation_spacing()` |
| `append_formation_to_storyboard` ★ | – | Appends the *selected* formation. Asks the server how long the transition needs under the scene's velocity limits and `settings.max_acceleration`, and sets the start frame. The entry is added before the server is asked, so a failure leaves it behind |
| `use_selected_vertex_group_for_formation` | – | |
| `add_markers_from_qr_code` | `text, spacing=3, error_correction_level` ∈ `L,M,Q,H` | Into the selected (empty) formation. Lies in the Y–Z plane, readable from +X, centred on the 3D cursor |
| `add_markers_from_static_csv` | `filepath, import_colors=True` | Centred on the 3D cursor |
| `add_markers_from_zipped_csv` | `filepath, update_duration=True, resample_trajectories=True` | Animated |
| `add_markers_from_zipped_dss` (PRO) ★ | same | DSS .path/.path3 |
| `add_markers_from_svg` (PRO) ★ | `filepath, count=100, size=100, angle=0.1745, import_colors=False` | Free alternative: `formation_points.svg_paths()` |

### Storyboard panel
| Operator | Params | Notes |
|---|---|---|
| `create_new_storyboard_entry` | – | Empty entry at the end |
| `remove_storyboard_entry` | – | Removes `storyboard.active_entry_index` and its constraints; the formation collection stays (tested) |
| `move_storyboard_entry_up/down` | – | |
| `set_storyboard_entry_start_frame` / `_end_frame` | – | To the current frame |
| `select_storyboard_entry_for_current_frame` | – | |
| `recalculate_transitions` ★ | `scope` ∈ `ALL, CURRENT_FRAME, TO_SELECTED, FROM_SELECTED, FROM_SELECTED_TO_END` | Also (re)builds the drones' constraints, re-sorts entries and re-syncs attached light effects |
| `create_new_schedule_override_entry` / `remove_schedule_override_entry` | – | Per-marker delays on the active entry |
| `fix_constraint_ordering` | – | Repair tool |
| `update_frame_range_from_storyboard` | – | Sets scene start/end |
| `update_time_markers_from_storyboard` | – | Timeline markers ("at Heart", "Heart ends") |

On the storyboard object: `entries`, `active_entry_index`, `frame_start`, `frame_end`
(last frame of the last entry), `last_entry`, `entries_or_transitions` (names like
`"Heart"` and `"Heart -> Star"`, rebuilt whenever transitions are recalculated).

### LEDs tab
| Operator | Params (defaults) |
|---|---|
| `apply_colors_to_selection` | `primary_color, secondary_color` (RGB), `color` ∈ `PRIMARY, SECONDARY, GRADIENT`, `fade=False`, `gradient_mode` ∈ `DEFAULT, RANDOM, X, Y, Z, DISTANCE` (default `DISTANCE`, from the 3D cursor) |
| `swap_colors_in_led_control_panel` | – |
| `create_light_effect` / `remove_light_effect` / `duplicate_light_effect` | – (remove and duplicate act on `light_effects.active_entry_index`) |
| `move_light_effect_up/down` | – |
| `set_light_effect_start_frame` / `_end_frame` | – |
| `import_light_effects` | `filepath, selection` ∈ `ALL, ENABLED` (.json) |
| `export_light_effects` | `filepath, selection` ∈ `ALL, ENABLED, SELECTED` |
| `invalidate_light_effect_pixel_cache` | – after editing an image's pixels by script |

`apply_colors_to_selection` with `fade=False` writes two keyframes: the color the drone
had, one frame earlier, and the new color at the current frame. Applying twice to the
same drone at the same frame overwrites the first of those and makes the earlier
color fade in from the keyframe before. With `fade=True` it writes one keyframe and the
color fades from the previous keyframe, wherever that is (both tested).

### Pyro tab (PRO for export)
| Operator | Params (defaults) |
|---|---|
| `trigger_pyro_on_selection` | `channel` (pass 1 or higher), `name, duration=30 (visual only), prefire_time=0, yaw=0, pitch=-π/2` (radians) |
| `update_pyro_params_from_selection` | – |

### Safety & Export tab
| Operator | Params |
|---|---|
| `run_full_proximity_check` | – Marks every too-close pair on the current frame (viewport only) |
| `validate_trajectories` ★ | `selected_only=False, frame_range` ∈ `STORYBOARD, RENDER, PREVIEW, AROUND_CURRENT_FRAME`. Results go to the Skybrush Viewer app |
| `refresh_file_formats` ★ | – Unlocks exporters the licence allows |

### Settings / connection
`set_server_url(url)`, `set_gateway_url(url)`, `register_hardware_id()`. These are
licence setup, so leave them to the user.

## 2. Exporters (`bpy.ops.export_scene.*`)

Common params: `filepath, export_selected=False, frame_range` (as above),
`redraw` ∈ `AUTO, ALWAYS, NEVER` (needed for video-texture light effects).

| Operator | Extra params | Community server |
|---|---|---|
| `skybrush` (.skyc) | `output_fps=4, light_output_fps=4, use_pyro_control, use_yaw_control (PRO), export_audio, export_cameras, export_terrain (PRO)` | works (tested) |
| `skybrush_csv` (.zip, one CSV per drone: `Time [msec], x [m], y [m], z [m], Red, Green, Blue`, colors 0–255 linear) | `output_fps` | works (tested); built into 5.1.0 |
| `skybrush_pdf` (validation report) | fps options + `plot_stats, plot_pos, plot_vel, plot_acc, plot_yaw, plot_drift, plot_nn, plot_nnall, plot_indiv` | refused: "You do not have permission to export data to 'plot' format" |
| `skybrush_and_pdf` | union of the two above, samples only once | PDF part refused |
| `kmz` (Google Earth) | `output_fps, export_mode` ∈ `POINT, TRAJECTORY` | without a show location: "KMZ exporter requires a valid show location"; with one: failed with a server-side error ("cannot access local variable 'message'") (both tested) |
| `vviz` (Finale 3D / FWSim) | fps, `time_offset, use_pyro_control, use_yaw_control` | PRO |
| `ddsf` (Depence) | fps, pyro, yaw | PRO |
| `dss_path`, `dss_path3`, `drotek` (`use_rgbw, spacing`), `evsky`, `litebee`, `dac` (`drone_model, gcs_type`) | | PRO |

- Exporters return `{'FINISHED'}` and report "Export successful" even when the server
  refused or failed. The proof is the file, and the reason is in stdout
  ("Operation failed: ...").
- The community server answers some exports with HTTP 500 at random (roughly one in
  three .skyc exports, at any fps), and the identical export works on the next try.
  Retry before changing anything (`show_tools.export_skyc`).
- Sampling visits every `scene fps // output_fps`-th whole frame (25 fps: 5 → every 5
  frames; the default 4 → every 6). When trajectory and light fps differ, the show is
  sampled twice, so export takes longer.
- The scene's safety limits are written into the file as validation parameters, and
  each entry's `purpose` marks the takeoff / show / landing segments.

## 3. Scene properties: `scene.skybrush`

- `settings`: `drone_collection`, `drone_group_collection`, `drone_template`
  (`SPHERE|CONE|SELECTED`), `drone_radius` (0.5), `max_acceleration` (4, used by the
  planner), `show_type` (`OUTDOOR|INDOOR`), `use_show_origin_and_orientation`,
  `latitude_of_show_origin`, `longitude_of_show_origin` (strings: set as plain degrees,
  "47.5012", they read back as "N 47.5012°"), `show_orientation` (the direction of +X
  from North toward East; an angle, so radians from Python, degrees in the UI: set
  `math.radians(135)`), `use_bloom_effect`,
  `emission_strength`, `random_seed`.
- `formations`: `selected` (the Collection the Formations panel acts on; set it to
  pick a formation), `order_overlay_enabled`.
- `storyboard`: see section 1.
- `led_control`: `visualization` (`NONE|MARKERS|MATERIALS`), `marker_size`,
  `primary_color`, `secondary_color`.
- `light_effects`: `entries`, `active_entry_index`, `enabled` (global on/off).
- `pyro_control`: `visualization` (`NONE|MARKERS|PARTICLES|INFO`), `channel`, `name`,
  `duration`, `prefire_time`, `yaw`, `pitch`.
- `safety_check`: `enabled`; thresholds `proximity_warning_threshold` (3),
  `proximity_warning_target` (`ALL|ABOVE_MIN_NAV_ALT`), `min_navigation_altitude`
  (2.5), `altitude_warning_threshold` (150), `velocity_xy_warning_threshold` (10),
  `velocity_z_warning_threshold` (2), `velocity_z_warning_different_up` +
  `velocity_z_warning_threshold_up` (read the result as
  `effective_velocity_z_threshold_up` / `_down`), `acceleration_warning_threshold` (4),
  `yaw_rate_warning_threshold` (30 °/s); each has a `*_warning_enabled` flag. The live
  values (`min_distance`, `max_velocity_xy`, ...) only update for frames visited in
  order, which is why `check_show.py` exists.

Collections (`Drones`, `Formations`, `Templates`, `Drone Groups`, `Terrain`) are found
by name in `bpy.data.collections`, for the whole file. The add-on creates an empty
`Drones` collection on its own and points `settings.drone_collection` at it, so the
collection existing says nothing about a show existing.

Per object: `obj.skybrush.formation_vertex_group` (name of the marker vertex group,
usually "Drones"), `obj.skybrush.pyro_markers` (JSON string). Drone color =
`obj.color` (RGBA, linear, white until keyframed). The drones' motion lives in
constraints whose influence is keyframed on the same object, so never clear a drone's
animation data to reset its colors.

## 4. Entry fields

**StoryboardEntry**: `name`, `is_name_customized`, `formation` (Collection),
`frame_start`, `duration` (≥ 1), `frame_end` (= `frame_start + duration - 1`, settable),
`purpose` (`UNSPECIFIED|TAKEOFF|SHOW|LANDING`; Skybrush Live keeps only SHOW when
adapting a show on site), `transition_type` (`AUTO|MANUAL`), `transition_schedule`
(`SYNCHRONIZED|STAGGERED`), `transition_velocity_profile`
(`LINEAR|SMOOTH|SMOOTH_FROM_LEFT|SMOOTH_FROM_RIGHT`), `pre_delay_per_drone_in_frames`,
`post_delay_per_drone_in_frames`, `schedule_overrides` (items: `enabled, index,
pre_delay, post_delay`), `schedule_overrides_enabled`, `is_locked`.
Transition settings on an entry describe the transition *into* it. A new entry gets
SMOOTH, except the first show entry after a LINEAR takeoff, which gets
SMOOTH_FROM_RIGHT.

**LightEffect**: `name, enabled, frame_start, duration, frame_end, fade_in_duration,
fade_out_duration, influence, type (COLOR_RAMP|IMAGE|FUNCTION), texture
(.color_ramp for ramps; .image for IMAGE), output / output_y (FIRST_COLOR, LAST_COLOR,
INDEXED_BY_DRONES, INDEXED_BY_FORMATION, GRADIENT_XYZ … GRADIENT_ZYX, TEMPORAL,
DISTANCE, LIGHT_PRESET, CUSTOM, CUSTOM_V2), output_mapping_mode(_y) (ORDERED|PROPORTIONAL),
output_function / output_function_y / color_function (a .py path + function name),
preset_id, mesh, target (ALL|INSIDE_MESH|FRONT_SIDE), invert_target, drone_group,
randomness (0–1), blend_mode (NORMAL, MULTIPLY, SCREEN, DARKEN, LIGHTEN, OVERLAY,
SOFT_LIGHT, HARD_LIGHT), storyboard_entry_or_transition_selection`.

- Setting `storyboard_entry_or_transition_selection` to a name from
  `storyboard.entries_or_transitions` snaps the effect to that entry's frames at once.
  It follows the entry the next time transitions are recalculated, keeping any offset
  you gave its start or end (tested). A name that does not exist is ignored silently.
- Setting `frame_start` moves the whole effect (the duration stays); set `frame_end`
  afterwards to stretch it.
- Output meanings: TEMPORAL = all drones move through the ramp over the effect's
  duration; INDEXED_BY_DRONES = spread by drone order; INDEXED_BY_FORMATION = by marker
  order; GRADIENT_* = by coordinates in that axis order (GRADIENT_ZXY = by height);
  DISTANCE = by distance from `mesh`; FIRST/LAST_COLOR = constant.
  `PROPORTIONAL` mapping follows the real coordinate, `ORDERED` the rank.
- IMAGE effects pick pixels with no interpolation, so size images to fit the mapping
  (for example width = frames, height = drones).
- Effects are applied top-down in list order; later effects blend over earlier ones
  according to alpha, `influence` and `blend_mode`. They are sampled into every export.

## 5. Custom light-effect functions (.py files referenced by the effect)

Direct color (`type = FUNCTION`), called once per drone per frame:
```python
def color_function(frame, time_fraction, drone_index, formation_index, position, drone_count):
    return (r, g, b, a)   # 0..1, alpha 1 = replace the base color
```
Legacy output (`output = CUSTOM`), returning a ramp position 0..1:
```python
def color_function(frame, time_fraction, drone_index, formation_index, position, drone_count):
    return 0.5
```
Vectorised output (`output = CUSTOM_V2`, experimental), called once per frame:
```python
import numpy as np
def my_effect(effect, context, frame, *, out):
    t = effect.get_time_fraction_for_frame(frame)
    pos = context.positions.as_array          # (N, 3)
    out[:] = (pos[:, 2] - pos[:, 2].min()) / max(np.ptp(pos[:, 2]), 1e-6)
    # write every element; or `return t` to give all drones the same value
```
`context.num_drones`, `context.mapping` (drone → marker index or None), `context.mask`
(True = not targeted). `effect.frame_start`, `effect.duration`.
Keep functions cheap, because they run on every frame change. These three are from the
docs and were not run here.

## 6. Import formats
- Static CSV: `Name, x_m, y_m, z_m[, Red, Green, Blue]` (linear colors).
- Zipped CSV: one CSV per drone, `Time_msec, x_m, y_m, z_m[, Red, Green, Blue]`.
- Zipped DSS `.path` / `.path3` (PRO).
- SVG through Skybrush (PRO): simple flat vector paths only.
- SVG through Blender (`bpy.ops.import_curve.svg`, no licence needed): what
  `formation_points.svg_paths()` uses. Shapes only; convert text to paths first.

## 7. What the community server allows, and PRO features

The add-on's preference `operation_mode` is `"COMMUNITY"` for the free server (read it
with `bpy.context.preferences.addons["ui_skybrush_studio"].preferences.operation_mode`;
don't print the API key or hardware ID that live next to it).

- **64 drones at most**: "Forbidden: Request contains too many points; maximum allowed
  is 64" from takeoff, append, recalculate, RTH and land (tested with 100).
- Works: transition planning, layered takeoff/RTH/landing, .skyc and CSV export.
- Refused: validation PDF. KMZ: needs a show location, and even then fails with a
  server error.
- Random HTTP 500 on export; retry.
- **PRO-only**: smart RTH, aerial-grid RTH, Skybrush SVG import, DSS import, yaw export,
  terrain export, pyro export formats, third-party exporters.
- Blender ≥ 4.2 needs *Preferences → System → Network → Allow Online Access*, and long
  exports may need a higher network timeout there.

**The local test server** (`local_server/` in this skill) answers the same requests
with no drone limit: version, limits, matching, transition timing, takeoff layers,
landing, and .skyc / CSV export. Everything else (smart RTH, the validation PDF, other
formats) is refused with a readable message. It is unofficial and untested: shows made
with it are for on-screen preview only. `show_tools.server()` reports whether the add-on
talks to it (`test_server`).

Changing drone size after creation: select the drones, set Pivot to Individual Origins
and scale. Drone template and radius only apply when the grid is created.

## 8. Add-on internals the bundled scripts rely on

Not public API, so check them first if a script breaks after an add-on update.

- `sbstudio.plugin.model.formation.ensure_formation_consists_of_points(collection, points)`:
  replaces a formation's markers with empties at world positions.
- `sbstudio.plugin.constants.Collections.find_drone_groups()`: the "Drone Groups"
  collection, created if missing; `show_tools.drone_group()` puts a light's drones in
  a group under it.
- `storyboard.frame_end`, `storyboard.entries_or_transitions`,
  `safety_check.effective_velocity_z_threshold_up/_down`: Python properties on the
  add-on's property groups.
