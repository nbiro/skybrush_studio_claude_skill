# Skybrush local test server (unofficial)

> [!CAUTION]
> # ⚠️ READ THIS FIRST ⚠️
>
> ## THIS SERVER IS VIBECODED. IT IS UNTESTED. IT IS FOR TESTING ONLY.
>
> ## NEVER USE IT FOR LIVE SHOWS. NEVER FLY ANYTHING IT PRODUCES.
>
> - **Vibecoded.** An AI coding assistant wrote all of it in a single chat session.
>   No human has reviewed it line by line, and nobody has audited it.
> - **Untested.** There is no test suite. It was compared once against one
>   64-drone export from the official server (see [What was checked](#what-was-checked)),
>   and that is all. Every other case is unknown.
> - **Not official.** This is **not** the Skybrush Studio server and has **no
>   connection** to the Skybrush project or CollMot Robotics. They did not write
>   it, check it or endorse it, and they will not support it. Do not report its
>   problems to them.
> - **Not a safety tool.** Its trajectory planning, takeoff and landing planning,
>   collision clearance and exports have **not been validated in any way**. They can be
>   wrong without any warning. The known problems below are only the ones someone
>   happened to notice.
> - **Preview only.** Use its files only to look at a show on a screen:
>   Skybrush Viewer, or Skybrush Live's **simulator**.
>   - **Never** upload them to real drones.
>   - **Never** fly them, not even "just a quick test".
>   - **Never** use them for a live show, a rehearsal with real aircraft, or a permit
>     application.
> - **Real shows go through the official tools.** For anything that will fly, use
>   the official Skybrush Studio server and Skybrush's own validation, and follow your
>   aviation authority's rules.
>
> Drones are aircraft. A wrong trajectory can hurt people. If you are unsure whether
> this applies to you, it does: **do not fly it.**
>
> The software is provided "as is", without warranty of any kind. You use it entirely at
> your own risk.

---

## What it is

[Skybrush Studio for Blender](https://skybrush.io/) designs drone light shows in
Blender. Planning transitions and exporting `.skyc` files go through the Skybrush
Studio server. The free community server handles at most 64 drones.

This is a small local stand-in that answers the same requests, with no drone limit. It
lets you **experiment** with bigger shows on your own machine, and **look** at the
result in a viewer. It is a toy for testing and learning, nothing more.

It answers:

| Endpoint | What it does here |
|---|---|
| `queries/version` | reports `2.43.0+local-test` |
| `queries/limits` | no drone limit, no extra export formats |
| `operations/match-points` | which drone flies to which point: minimum sum of squared distances (Hungarian method) |
| `operations/plan-transition` | how long a straight-line transition takes under the speed and acceleration limits |
| `operations/plan-takeoff`, `operations/decompose` | splits takeoff spots into layers that are far enough apart (greedy) |
| `operations/plan-landing` | lands lower drones first, keeping close neighbours apart in time |
| `operations/render` | `.skyc` and CSV export |

It does **not** offer smart return to home, the validation PDF, the other export
formats, or any other PRO feature.

## Requirements

- Python 3.10 or newer, standard library only. It has only ever been run with
  Python 3.14 on Windows.
- Skybrush Studio for Blender, if you want to use it from Blender. Only the add-on
  version 5.1.0 was looked at.

## Usage

Start the server:

```
python skybrush_local_server.py --port 8765
```

It listens on `127.0.0.1` only. Don't expose it to a network: it has no
authentication.

**From Blender:** in the Skybrush Studio add-on's preferences, set the server to the
custom ("Advanced") mode with the URL `http://localhost:8765`. Planning and export then
go to this server. Switch back to the official server for anything real.

**From Python, inside Blender**, without changing the add-on's settings:

```python
from sbstudio.api.studio import SkybrushStudioAPI
api = SkybrushStudioAPI(url="http://127.0.0.1:8765")
api.get_version()
```

**Checking a `.skyc` file** (rough sanity check, not a safety validation):

```
python check_skyc.py show.skyc 0.25
```

It prints the drone count, duration, closest pair of drones, top speeds, peak
acceleration, highest altitude, and whether every light program decodes.

## How it works

- **Matching:** the assignment with the smallest sum of squared distances. When every
  drone flies a straight line on the same time profile, this keeps any two drones at
  least 1/√2 of the closest spacing at either end apart.
- **Transition time:** the longest move under Skybrush's smooth profile, where peak
  speed is 1.5 × the average and peak acceleration is 6 · distance / duration².
- **Takeoff layers:** greedy grouping. Spots in a group are at least `min_distance`
  apart.
- **Landing:** drones descend straight down, lowest first. A drone touches down only
  `min_distance / velocity + spindown_time` seconds after any closer neighbour that
  landed before it.
- **Trajectories:** the add-on sends sampled positions. They are fitted with cubic
  Bézier segments that stay within 5 cm of every sample and keep the velocity continuous.
  A run where the drone stands still becomes a straight hold segment.
- **Lights:** the add-on's color keyframes are compiled to Skybrush's ledctrl bytecode,
  where durations are counted in 50 Hz ticks.
- **`.skyc` container:** a zip holding `show.json`, `cues.json`, and
  `drones/<name>/trajectory.json` and `lights.json` for each drone. It is modelled on a
  file exported from the official server.

## What was checked

Only this:

- **Against the official server:** one 64-drone show was exported through the official
  community server and through this server, from the same request.
  - The light programs were byte-identical for all 64 drones.
  - The trajectories stayed within 5 cm of the samples and within about 10 cm of the
    official curves.
  - The CSV colors differed by at most one step, on about 1% of rows.
- **Planning endpoints:** they were called with a few layouts and compared with the
  official answers.
  - Matching cost, clearance, transition time and takeoff layers came out the same.
  - Landing came out the same in 9 of 10 random cases. In the tenth, it chose a
    different landing order.
- **100-drone export:** one 100-drone show was exported and read back with
  `check_skyc.py`.

Nothing else has been tested. There are no automated tests. Other shows, other drone
counts, other settings, other add-on versions, edge cases and malformed input are all
untested.

## Known problems

These were found in a quick review and are **not fixed**:

- **Acceleration over the limit.** Fitted trajectories can accelerate harder than the
  show in Blender does (4.7 m/s² against a 4 m/s² limit in the one test). Velocities at
  the Bézier joins are estimated from coarse samples.
- **Unhelpful errors.** Some invalid input gives a generic HTTP 500 instead of a
  readable error: a zero speed or acceleration, or a damaged trajectory.
- **Unverified pyro and yaw data.** They are copied into the `.skyc` exactly as the
  add-on sends them. They were never compared with an official export.
- **Slow matching.** It is pure Python, O(n³). Several hundred drones can take minutes
  per transition, and Blender waits the whole time.
- **Lights may be shifted.** If a trajectory doesn't start at time 0, the light program
  may be shifted. The add-on currently always starts at 0.
- **`check_skyc.py` misreads some files.** It decodes the `WAIT_UNTIL` light
  instruction wrongly, and stops on light programs that use loops.

There are certainly more problems nobody has found.

## License

MIT: see [LICENSE](LICENSE). The licence's "as is" and no-liability terms apply in
full, on top of everything in the disclaimer above.

## Not affiliated

Skybrush, Skybrush Studio, Skybrush Live and Skybrush Viewer belong to their owners.
This project is independent and unofficial, and implements the request format only so
it can be tested against. It contains no code from the Skybrush add-on or server.
