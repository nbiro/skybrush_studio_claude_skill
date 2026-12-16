# Designing a show people remember

What professional designers do, turned into choices this skill can make. Most of it is
their experience rather than measurement; take the numbers as starting points.

## The arc

1. **Opening.** Something within the first seconds: the drones lighting up one by
   one as they rise (a look on `"Takeoff"` with `reveal`), a countdown, or the first
   figure forming fast. A small opener, not the logo.
2. **Build.** Figures that say something, alternating with kinetic ones (a helix, a
   globe), each with its own palette. Bolder shapes and quicker flights as it goes.
3. **A calm moment.** One slow scene (aurora colors, a slow breath, a galaxy) so the
   climax has something to rise from. A show at one pace all the way is boring.
4. **Climax and finale.** The figure the show is about (the logo, the couple's names,
   the heart), then a finale: bursts (`lk.recipe("firework")`), glitter, everything
   at its brightest. Hold the last figure longest: people need time to recognise it,
   react and take a photo.
5. **Happy ending.** A lit flight home and a gentle landing (`"Return to home"`,
   `"Landing"` looks in warm white), not a swarm dropping in the dark.

## Pacing

- A scene is its hold plus the flight into it: about 40–60 s each. 6–8 minutes hold
  8–10 scenes; a private show of 4–6 minutes, 5–7.
- **Holds**: 8–15 s for a figure that keeps moving or changing; 15–25 s for the logo
  and the finale. A figure that stands still in one color for 15 s is the most common
  beginner's mistake: give every hold motion (kinetic, animated, a spin) or moving
  light (a look), better both.
- **Flights** are part of the show, not dead time: light them (`trail`, the next
  figure's colors), and plan figures so one becomes the next (a heart that opens into
  a ring, a globe that becomes a planet's rings). Matching the shape and orientation
  of neighbouring figures also keeps the flights short.
- The vertical speed limit makes the climb and the flights between figures at
  different heights long: read the breakdown after the build, and move a figure's
  `bottom` closer to its neighbours' when a flight drags.

## With music

Ask for the tempo (BPM) and the moments that matter (the drop, the chorus, the last
chord). Then:

- `beat_s = 60 / BPM`, and `lk.recipe(..., beat_s=beat_s)` puts the rhythms on the beat.
- Holds and flights in whole bars (4 beats): 8 bars at 120 BPM are 16 s. Land the
  start of each hold on a downbeat: the transitions are planned by Skybrush, so read
  the start frames back (`result["storyboard"]`) and adjust `hold_s` to move the next
  one.
- During a build-up, grow brighter and busier (more glitter, faster chase); on the
  drop, change figure and palette at once. Quiet passages: slow drift, breath, fades.
- Flashes on the hits with `lk.flash(at=[seconds...])`, never more than 3 a second.

## A small fleet (around 100 drones)

- **Outlines, not fills.** 100 drones 4–5 m apart draw a 400–450 m line, a heart or
  star 120–150 m wide, but fill only about 40 m × 40 m. One bold, simple icon per
  scene: a heart, a star, a ring, a short word.
- **Text**: at most 5–7 bold capitals for 100 drones; I, T, L, H read well, S, W and &
  need care.
- **Motion makes up for resolution.** Kinetic figures (`references/kinetic.md`) look as
  good with 100 drones as with 1,000. Alternate them with the icons.
- **Small 3D figures** (a globe, a helix, a cube) read well; detailed 3D models need
  many more drones.
- An icon outline that comes out too big for the spectators' distance: a second
  element (an inner ring, a word underneath), or fewer drones on it with the others
  as unlit spares.

## Mood to palette

| Occasion | Palettes |
|---|---|
| Wedding, anniversary | `champagne`, `pearl`, `rose`, `love`; warm white as the base |
| Festival, national day | `gold`, `fire`, `spectrum`, the flag's colors |
| Christmas, winter | `ice`, `pearl`, `forest` with gold accents |
| Corporate, product | the brand's colors (lifted to full brightness), `glint` on the logo |
| Calm, nature | `aurora`, `ocean`, `night`, `forest` |
| Young audience, party | `neon`, `candy`, `electric`, `tropic` |

## An example: 100 drones, about 9 minutes

| Part | Figure | Look |
|---|---|---|
| Takeoff | | `aurora` flowing sideways, drones lighting one by one |
| Flight | | `comet` trail |
| 1 | `kn.helix(turns=2)`, 24 s | strands cyan and magenta, a glint rising |
| Flight | | `comet` trail |
| 2 | `kn.globe(segments=6)`, 24 s | gold and azure segments, a glint |
| Flight | | `love` gradient: the heart forms in its colors |
| 3 | heart outline breathing (`kn.pulse`), 16 s | `heartbeat` with a chase |
| Flight | | `spark` trail |
| 4 | `kn.tornado()`, 24 s | `electric` flowing down, glitter |
| Flight | | `spark` trail |
| 5 | star outline, 16 s | `firework` |
| Return, landing | | `champagne` by height; warm white breathing |
