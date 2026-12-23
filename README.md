# Skybrush drone shows with Claude

A [Claude Code](https://claude.com/claude-code) skill for designing drone light shows in
Blender with [Skybrush Studio](https://skybrush.io/). You describe the show in plain
words; Claude agrees the plan with you, builds it in Blender, checks it against your
safety limits and shows you what the spectators will see.

> Make me a 5 minute Christmas show. One of the figures has to be a Christmas tree that
> swirls up from the ground in a spiral.

This is an independent project, not affiliated with Skybrush or CollMot Robotics.

## What it does

- **Plans with you.** Asks about the drone count, takeoff spots, safety limits, location
  and spectators, with a default for every question, then proposes a show plan.
- **Designs moving figures.** Turning helixes and globes, 2.5D figures from Blender models
  and animations, text, logos and outlines, sized and leaned for where the spectators stand.
- **Lights every moment.** Palettes, glints, chases, sparkle and firework bursts, on the
  flights, takeoff and landing as well as on the figures.
- **Checks the flight.** Distances, speeds, acceleration, altitude and the spectators'
  keep-out zone, over the whole show.
- **Previews and exports.** A night-time picture or video from the spectators' seats, and
  `.skyc` or CSV files.
- **Changes on request.** "Hold the star longer" or "the crowd is 200 m away" changes the
  show's parameters and rebuilds it.

## Safety

The checks run on the plan in Blender. They don't replace Skybrush's own validation, your
drones' limits, a flight permit or a qualified operator.

The free Skybrush community server plans at most **64 drones**; larger shows that will fly
need a Skybrush licence. [`local_server/`](local_server/README.md) holds an unofficial,
untested stand-in without that limit. **Anything planned or exported through it is for
watching on a screen only. Never fly it.**

## Requirements

- Claude Code
- Blender with the Skybrush Studio add-on, and online access turned on in Blender's
  preferences (System → Network). The skill was written against Skybrush Studio 5.1.0 on
  Blender 5.3; other versions are untested.
- A Blender MCP server that gives Claude the `execute_blender_code` tool, connected to the
  running Blender

## Install

Clone the repository into Claude Code's skills folder, under the skill's name.

Windows (PowerShell):

```powershell
git clone https://github.com/nbiro/skybrush_studio_claude_skill.git "$HOME\.claude\skills\skybrush-drone-show"
```

macOS or Linux:

```bash
git clone https://github.com/nbiro/skybrush_studio_claude_skill.git ~/.claude/skills/skybrush-drone-show
```

Start a new Claude Code session afterwards. To update, run `git pull` in that folder.

## Use

1. Open Blender, start its MCP server, and save any work you have open.
2. Ask Claude for a show, or type `/skybrush-drone-show`.
3. Answer the questions, or accept the defaults, and agree the show plan.

Some things to ask for:

- "A 64-drone show for my sister's wedding, about four minutes, romantic, ending big.
  The guests stand 120 m away."
- "Make the drones form our logo from this SVG and have it turn slowly."
- "Render a night-time video of the show as the audience will see it."
- "Our drones need 4 m between them. Update the show."

Keep one show per `.blend` file, and save shows outside the skill's folder.

## What's in the repository

| Path | Contents |
|---|---|
| [`SKILL.md`](SKILL.md) | The workflow Claude follows, from the first questions to the export |
| [`references/`](references) | Details read when needed: show design, looks, kinetic figures, animation, locations, the Skybrush API |
| [`scripts/`](scripts) | The Python modules that run inside Blender: parameters and build, figures, lights, checks, preview |
| [`local_server/`](local_server/README.md) | The unofficial test server for on-screen previews |
| [`evals/`](evals) | Test requests with grading criteria, for checking the skill after a change |

## Licence

`local_server/` is under the [MIT License](local_server/LICENSE). No licence has been set
for the rest of the repository.
