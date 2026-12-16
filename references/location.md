# Coordinates and files

Read this when the user gives GPS coordinates for anything (the show origin, takeoff
spots, where the spectators stand), a file of takeoff spots, or when a built show has
to move on the map. Variables as in SKILL.md's loader.

## Contents
1. The show origin and the heading
2. Spectators at a GPS point
3. GPS takeoff spots
4. Takeoff spots from a file
5. Moving a built show on the map
6. What went into the exported file

## 1. The show origin and the heading

```python
cfg["location"].update(latitude=47.4979, longitude=19.0402, heading_deg=90.0)
```

- `latitude` / `longitude`: the show origin in decimal degrees (north and east are
  positive), the point every show coordinate is measured from. Google Maps gives the
  coordinates of a spot on right-click. Without an origin the show is placed on site in
  Skybrush Live, and nothing else in this file works.
- `heading_deg`: the compass direction of +X, clockwise from North (0 north, 90 east).
  People rarely know it. Ask which way the **spectators look** while they watch, then
  `cfg["location"]["heading_deg"] = sc.heading_from_view(cfg["audience"], 270)`
  (270: they look west; 0 north, 90 east, 180 south). With a GPS point for the
  spectators, `sc.spectators_at` sets it for you (section 2).
- Don't mix up the two angles: `location.heading_deg` places the whole show on the map;
  `takeoff.rotation_deg` turns a grid within the show frame (counter-clockwise seen
  from above).
- `show_type`: `"OUTDOOR"` or `"INDOOR"`.

The sheet's "Show origin" row shows what is set.

## 2. Spectators at a GPS point

```python
r = sc.spectators_at(cfg, 47.4990, 19.0415)      # the middle of the front row
# {"distance": 156.7, "bearing_deg": 38.7, "audience": "+X", "heading_before": 90.0, "heading_after": 38.69}
```

- Needs the show origin. It sets `spectators.distance` and turns the show frame until
  the `audience` side points at them: `location.heading_deg` changes, `cfg["audience"]`
  stays (only `"above"` becomes `"+X"`). Whatever was described relative to that side
  still holds ("the grid 20 m in front of the origin, towards the audience").
- A takeoff grid and the figures are in show coordinates, so they turn with the frame.
  GPS takeoff spots stay where they are on the ground.
- `r` holds `distance`, `bearing_deg` (from the origin to them), `heading_before`,
  `heading_after` and `audience`. Tell the user the distance: it sizes the figures.
- `turn_show=False` keeps the heading, for a show that has to line up with something
  else, and picks the side nearest to them. That is only right for figures placed
  afterwards, and `r["note"]` says so when they stand well off that side's axis and
  will see the figures at an angle.
- When figures were placed before the spectators moved: `references/changes.md`.

## 3. GPS takeoff spots

They need the show origin, because spots are converted relative to it; "the origin is
the first spot" is a fine answer. Set `cfg["takeoff"]["layout"] = "geo"` and
`cfg["takeoff"]["positions"]`, one spot per drone:

- **Single spots**: `[[lat, lon], ...]`, or from a file (section 4).
- **A grid described on the ground** ("7 × 7, 5 m apart, first spot at 47.4979,
  19.0402, rows towards north, columns towards east"):

  ```python
  cfg["takeoff"]["positions"] = sc.geo_grid(47.4979, 19.0402, rows=7, columns=7, spacing=5,
                                            row_bearing_deg=0, column_bearing_deg=90)
  ```

  `spacing` is between spots in a row, which runs towards `column_bearing_deg`;
  `row_spacing` (default: the same) is between rows, which follow each other towards
  `row_bearing_deg`. Bearings are compass degrees, 0 = north.
- **An area**, given by the two corners of one edge and a depth ("the lawn's front
  corners are A and B, it goes 25 m back, to the south"):

  ```python
  positions, info = sc.geo_area(A, B, depth=25, n=56, depth_bearing_deg=180)
  ```

  spreads the spots as far apart as the area allows. `info` gives the rows, columns
  and the spacing in each direction; `margin=` keeps spots off the edges; without
  `depth_bearing_deg` the area lies to the right of A → B.

Helpers: `sc.geo_midpoint(A, B)` (the middle of an edge, e.g. as the show origin),
`sc.geo_distance(A, B)` (metres and compass bearing from A to B),
`sc.geo_to_local(cfg, lat, lon)` and `sc.local_to_geo(cfg, x, y)` for single points.

GPS spots are often away from the origin. The sheet then has a "Takeoff away from
origin" row, and figures fly over the origin unless placed with `over="takeoff"`: ask
which the user wants. The rules for spacing are the same as for any spots (SKILL.md,
"Takeoff spots").

## 4. Takeoff spots from a file

```python
cfg["takeoff"]["positions"] = sc.read_positions(r"<folder>/spots.csv")
cfg["takeoff"]["layout"] = "custom"       # metres in the show frame; "geo" for latitude, longitude
```

`read_positions` takes the last two numbers of each line, so `name,x,y`, `x,y` and
`lat,lon` all work (commas, semicolons or tabs; header lines are skipped). There must
be one spot per drone: when the file has a different number, ask which one is right.

## 5. Moving a built show on the map

```python
cfg = sc.load()
cfg["location"].update(latitude=47.5012, longitude=19.0466, heading_deg=135.0)
result = sc.relocate(cfg)                 # {"location", "was", "changed"}; nothing is rebuilt
```

Everything else is in the show frame and moves along. `relocate` refuses, and says
why, in two cases; both need `sc.build_show(cfg, replace=True)` instead:

- something other than the location differs from what was built;
- the takeoff spots are GPS points and the origin or heading changed: the spots stay
  on the ground, so they are somewhere else in the show frame.

A new GPS point for the spectators changes the heading and their distance, and the
distance resizes figures: that is a rebuild too (`references/changes.md`).

## 6. What went into the exported file

`st.read_skyc(path)["location"]` gives the origin and heading inside the .skyc, which
is what Skybrush Live places the show by. Read them back to the user after exporting.
