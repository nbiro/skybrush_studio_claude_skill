# Spinning figures

`sc.formation(..., spin_deg_s=..., spin_axis=..., spin_ramp_s=3)` turns a whole figure
about its centre while it is held. The turn is rigid: every distance between drones
stays as it is, so the formation spacing still holds. The speed builds up and dies
down over `spin_ramp_s` seconds at each end, so during a hold the figure turns
`spin_deg_s × (hold_s − spin_ramp_s)` degrees. Positive is counter-clockwise, seen
from above (`"vertical"`) or by the spectators (`"facing"`).

```python
f = sc.formation("Heart", sc.place(cfg, pts, bottom=30), spin_deg_s=1, spin_axis="vertical")
w = min(12, sc.max_spin(cfg, f))                          # asked for 12°/s; the figure may allow less
f.update(spin_deg_s=w, hold_s=sc.hold_for_turn(w, 180))   # half a turn: a heart looks right again
cfg["formations"].append(f)
```

## Which axis

- `"facing"`: in its own plane, like a wheel facing the spectators. The figure stays
  readable all the way round.
- `"vertical"`: about its upright axis, like a globe. This is the one for 3D figures.
  A flat figure goes edge-on, where it is only a line, and shows its back, mirrored,
  for half of the turn: fine for a heart or a star, which look the same mirrored, wrong
  for text. A figure that leans towards the spectators turns about its own up
  direction, so it still leans the right way after half a turn.
- A figure that looks the same all the way round (a plain, evenly lit ring) shows
  nothing when it turns in its own plane: turn it about the vertical, or light it
  unevenly (a gradient, or one part in another color).
- If "spinning" could mean either, explain the two and ask. If you can't ask, use
  `"facing"`, unless the figure looks the same all the way round.

## How far

The figure slows to a stop at its last angle, so end on a view that looks right:

- about the vertical: half a turn (180°) for a figure that looks the same mirrored
  (heart, star, ring, smiley), a full turn for anything else;
- in its own plane: a full turn, or one repeat of a figure that repeats itself (a
  5-point star looks the same every 72°).

`sc.hold_for_turn(spin_deg_s, degrees)` gives the hold that turns exactly that far.
When that makes the show too long, turn less and tell the user that the figure then
ends turned.

## How fast

The drones farthest from the axis move fastest, so big figures turn slowly.
`sc.max_spin(cfg, f)` gives the fastest spin for a formation with its `spin_axis`,
10% under the speed and acceleration limits:

- in its own plane the outer drones go up and down, so the vertical speed limit
  counts: an 88 m figure gets about 2°/s with a 2 m/s limit;
- about the vertical they only move sideways: a 25 m globe gets 27°/s, a 62 m one 15°/s;
- a flat figure that leans turns about its own tilted axis, so the vertical limit
  counts for it as well: a 90 m heart leaning 32° gets about 4°/s.

The sheet refuses a faster spin and names the limit; the formation's row reads
"spinning 12°/s (vertical, max 15.2°/s)". Slow turns take long (180° at 2°/s is a
minute and a half), and a smaller figure turns faster: fewer drones on it, the rest
as spares (SKILL.md, "Spare drones").

## Room

A turning figure sweeps a circle about its axis. In its own plane the circle is as
wide as the figure's diagonal, so it reaches higher and lower than the figure does
when still; about the vertical, a flat figure swings half its width towards the
spectators. The sheet checks the sweep against the ceiling, the ground and the
keep-out, and says how far to raise the figure (`sc.lower(cfg, name, -metres)`) or to
move it back (`offset=` in `sc.place`).

## After a change, and in the review

- `sc.fit_to_spectators` slows a spin that a resized figure can no longer keep and
  lengthens the hold so that it turns as far as before; its result says so. `sc.scale`
  does not: the sheet refuses the spin if the bigger figure is now too fast.
- Safety check: `velocity` or `acceleration` violations in a spinning figure's own
  segment mean a lower `spin_deg_s` or a longer `spin_ramp_s`; `spectator_keep_out`
  means moving it back.
- Look at it at `frame=e.frame_start + 1`, before it has turned, and again mid-hold
  (`sc.look_from_spectators`, SKILL.md section 6).
- The spin is keyframed on the formation's markers and made again on every rebuild.
  Other motion (a dancing figure, wings flapping, a flag waving) comes from an
  animation: `references/animation.md`.
