# Original DOSBox-X input replay

This repository includes a small input runner for the original DOS floppy game.
It sends keyboard and mouse events to DOSBox-X and reads game memory only for
state waits and checkpoints. It does not patch the game, load saves, record
video, stream, or publish dashboard telemetry.

## The input references

The examples are under [`examples/dosbox-inputs`](../examples/dosbox-inputs/):

- `English-DOS-timed-segments.txt` is a six-chapter reference for the original
  DOS floppy version. Its chapters use separate elapsed-time clocks. Chapter 1
  starts fresh; chapters 2 through 6 begin from the preceding chapter's save.
  The file ends after the first spice shipment and is not a complete TAS route.
  Run one chapter per DOSBox-X session; do not concatenate or replay the entire
  file as one route. The runner's `--chapter N` selects a single section.
- `English-reconstructed-clicks.txt` is a partial trace from an engine session.
  Many clicks are inferred; the trace has no timing, key presses, or complete
  input history. It is not a DOSBox-X replay.
- `English-logged-taps.txt` contains only taps logged by that engine session.
  It is also incomplete and is not a DOSBox-X replay.

Both partial engine traces are preserved as research material, not presented
as runnable full-game scripts.

## Build the macOS DOSBox-X bridge

The current native bridge is macOS-specific. It uses Apple's dynamic library
interposition and a Unix-domain socket; the build helper assumes Apple Silicon
Homebrew SDL2 at `/opt/homebrew/include/SDL2`. There is no Windows bridge in
this repository.

Build it with:

```sh
bridge=$(scripts/build_dosbox_input_bridge.sh)
```

Create a separate run directory and launch DOSBox-X from a terminal with the
bridge environment set. Use your own DOSBox-X configuration and legally
obtained floppy game files:

```sh
run="$HOME/Movies/Dune/dosbox-chapter-1"
mkdir -p "$run"
export DUNE_DOSBOX_CONTROL="$run/control.sock"
export DYLD_INSERT_LIBRARIES="$bridge"
/opt/homebrew/bin/dosbox-x -conf "/path/to/your/dosbox-x.conf"
```

Start the game in the English floppy configuration and leave this DOSBox-X
process running. Chapter 1 starts fresh. Chapters 2 through 6 contain menu
clicks intended to load the preceding chapter's save, so that save must be in
the expected slot. In another terminal, set the same run path and start exactly
one chapter:

```sh
run="$HOME/Movies/Dune/dosbox-chapter-1"
python3 scripts/dosbox_autoplay.py \
  examples/dosbox-inputs/English-DOS-timed-segments.txt \
  "$run/checkpoints" \
  --control "$run/control.sock" \
  --milestones "$run/milestones.txt" \
  --release floppy \
  --action-pause 0 \
  --chapter 1
```

The runner sends `QUIT` when the selected section completes, so DOSBox-X closes
at the chapter boundary. For the next chapter, start a new DOSBox-X session
with the save from the previous chapter available, choose a new run directory and
milestones file, then pass the next `--chapter` number. The timings are
reference timings from Spice86; the runner uses host wall-clock waits and adds
short mouse and key press durations. Emulator speed, game state, and input
response can affect whether the clicks land as expected. The recorded chapter
references contain no automated checkpoints, so inspect gameplay and the
milestones log to determine how far a run got.

To run a standalone script rather than a section from the combined reference,
pass its path and omit `--chapter`:

```sh
python3 scripts/dosbox_autoplay.py chapter.txt "$HOME/Movies/Dune/run" \
  --control "/path/to/control.sock" \
  --milestones "$HOME/Movies/Dune/run.milestones.txt" \
  --release floppy
```

The command supports explicit `wait`, `waitstate`, `waitds`, `click`, `move`,
`key`, `type`, `checkpoint`, and flight-state operations. State reads are
read-only. `scripts/dosbox_route.py` contains the parser and validation shared
by the runner.

## Engine route bot is a different tool

The ScummVM engine bot runs game actions through the engine. It does not replay
the text traces above. On the current public `main`, use the supported natural
floppy ecology route or the existing endless tour:

```sh
scripts/replay_floppy_route.sh late-ecology \
  --data "$HOME/Games/DuneFloppy" --seed 1
scripts/replay_floppy_route.sh endless \
  --data "$HOME/Games/DuneFloppy" --seed 1
```

This wrapper keeps logs and saves under `$HOME/Movies/Dune/engine-runs` by default;
it creates no MP4, RTMP stream, or dashboard feed. The corresponding visible
launcher is `scripts/watch_speedrun.sh`.

The `tas-ecology-endless` engine route exists only in some local development
work and is not implemented in the engine source on the current public
`main`. The wrapper fails closed for that route instead of silently running a
different campaign. Pass `--engine /path/to/compatible/scummvm` only when that
binary was built with the requested route. The public source currently supports
`late-ecology`, `ecology`, and `endless-tour`; the `endless` wrapper name maps
to `endless-tour`.
