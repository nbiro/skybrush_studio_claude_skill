# Changes that touch every figure

Most changes are one parameter and a rebuild (the table in SKILL.md, section 7). The
three here resize or move every figure, so each has a helper, and something to tell
the user before rebuilding. The pattern is the same: change `cfg`, run the helper,
show `sc.compare(old, cfg)`, then `sc.build_show(cfg, replace=True)`.

## Spectators moved

```python
old = sc.load(); cfg = sc.load()
cfg["spectators"]["distance"] = 200          # their side stays; for a new GPS point: sc.spectators_at
result = sc.fit_to_spectators(cfg)           # per figure, what changed
```

`sc.fit_to_spectators(cfg)` brings every figure (or `names=["Heart"]`) back in line
with where the spectators are now:

- **Size.** A figure whose larger side is under 50% of its distance from the front
  row grows to the middle of the range, about its centre, its bottom staying where it
  is. It stops 2 m under the ceiling, and a spinning one also clear of the ground; the
  result then says what held it back ("only 57% of its distance (aim 50–75%): held
  back by the 150 m ceiling"). A figure over 75% shrinks towards the middle, but only
  as far as the formation spacing allows; one that is still too big says so, and the
  sheet's advice lists the ways out (fewer drones on it, filling it, moving it back).
  A figure inside the range keeps its size, so a size chosen by hand survives.
- **Lean.** Every flat figure is leaned again for the new viewing angle.
- **Spin.** A spin that a bigger figure can't keep is slowed, and its hold lengthened
  so that it turns as far as before.

Bigger figures reach higher, so the climbs between figures get longer and so does the
show: moving the spectators from 122 to 200 m can make it half as long again. Tell the
user before rebuilding, with the choice of keeping the old sizes:
`sc.fit_to_spectators(cfg, size=False)` on the unchanged figures only re-leans them.
After the rebuild, give the old and the new length.

Spectators on **another side**: figures were stood up to face the side they were
placed for, and from the opposite side every one of them reads mirrored. Don't just
change `cfg["audience"]`. Either turn the whole show (`location.heading_deg`, or
`sc.spectators_at` for a GPS point), which keeps every figure as it is, or place the
figures again with `sc.place` after changing the side.

## Another safety distance

```python
cfg["safety"]["distance"] = 4.0
result = sc.fit_spacing(cfg)                 # {"scaled": {name: factor}, "too_high": [...]}
```

- **Larger**: the figures are now too tight, and the sheet lists them.
  `sc.fit_spacing(cfg)` scales each one just enough, keeping its design, its centre
  and its bottom, and a leaning figure keeps facing the spectators. A figure that grew
  may end above the ceiling: every `too_high` entry gives the way out (lower it by so
  much, or fewer drones on it, or a more compact design). A takeoff grid sized
  automatically follows the new spacing; spots the user gave may now be closer than
  the formation spacing, and the sheet then says that takeoff goes in layers.
- **Smaller**: nothing has to change, but figures can now be smaller and the show
  shorter. With the spectators' distance set, run `sc.fit_to_spectators(cfg)`: a
  figure that was over 75% of its distance only because of the spacing shrinks into
  the range, and the others stay. Without it, `sc.fit_spacing(cfg, shrink=True)` makes
  every figure as small as the new spacing allows: ask whether the user wants that.

Afterwards a spin may need slowing or allow more (`sc.max_spin`), and the sheet's
advice says which figures are outside 50–75% of their distance.

## A shorter show

There is no estimate before building. A build takes about 20 s, so build, and show the
user `result["storyboard"]["breakdown"]`. Most of the time is vertical travel at the
vertical speed limit: the climb to the first figure, the way down from the last, the
flights between figures at different heights, and the flight back over the landing
spots when they are off to one side. What saves the most:

- figures lower down (`bottom`), especially the first, and closer to each other in
  height; shorter figures (fewer drones on them and the rest as spares, or a more
  compact design);
- figures over the takeoff area (`over="takeoff"`), the last one at least;
- a faster return: `landing.rth_velocity` is set for a straight descent; when the last
  figure is high or off to the side, the return is partly sideways and can usually go
  1.3 times faster (raise it, rebuild and check);
- takeoff spots at least the formation spacing apart, so that nothing goes in layers;
- only if the drones allow it: a smaller safety distance or a higher vertical speed.

Shorter holds save little. Tell the user which of these change the design.
