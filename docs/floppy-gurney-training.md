# Floppy Gurney training check

In the observed DOS floppy chapter-22 state, Gurney is settled at place 22
while troop 4 trains there. The native location word at DS:101a is `0x1780`:
the low byte `0x80` identifies a settled location and the high byte is the
place index plus one. The native period dispatcher at 79e0–79f4 derives the
trainer location from that word; the training callback at 7f67–7fba uses the
trainer's skill when the locations match.

Starting from the native `c22-05-hall` checkpoint, troop 4's training countdown
is zero. At `c22-06-comm`, one period later, the original sets it to one.
Before the fix, a private engine probe continuing the identical saved portion
of the initial state set it to nine. With the floppy fix, all 27 bytes of
troop 4 match the original after that period. Synthetic engine-only controls
where the Gurney word is `0x0000` or `0x1700` both retain the no-trainer
countdown of nine. These two controls are not native-original observations.

The original checkpoints are 64 KiB game memory snapshots; only the first
4,718 bytes are copied into the private floppy engine probe. The checker
compares that complete pre-period engine state with the original input and
verifies that each synthetic control changes only the stated word. The
post-period comparison covers the clock and troop 4 record, not all game state,
user input, or unsaved random state. It does not establish parity for CD,
Amiga, other Gurney locations or desert behavior.

The captured native checkpoint SHA-256 values are:

- `c22-05-hall.ds.bin`: `98202bf1ce1b3330c940b8d57c606dc6f3431dbab7b04e5d461cc1a135e4cab5`
- `c22-06-comm.ds.bin`: `adc753d1cac34116ed52abab886d480e4bdf2e2a3d787921294dd89d011542ee`

The tested candidate engine had SHA-256
`1e0b92490ae81461d14cfd98fc9affa9d3cf5708488ffb9e5c204169c2267a21`;
its private probe had SHA-256
`4c3bff695aac5d31205be952a475fbfb31e9d41346569a1c03317a256f157dc9`.
The retained staged `battle.cpp` and the current worktree copy both hash to
`88576662b054fce9d1e7e76d0685920887607e8b96be1fe9eb02b88dadd29e13`.
The historical probe manifest did not capture a Git revision or dirty-state
snapshot, so those cannot be independently established from that manifest.
The local evidence directories were `.local/gurney-period-red-verified-000125`
and `.local/gurney-period-green-000126`; these game-derived artifacts are not
included in the repository.

A subsequent full floppy seed-1 engine-bot regression did **not** finish:
after 140 battle reloads it reached day 90, sent a short shipment, and ended
with the Emperor's failure. The evidence parser classified it as interrupted.
The recorded executable hash after the run was
`e16e407dcba25105f235ea68fe9bf9f8e9009adc6c4cf3d662cf756d5fccd326`;
that run did not independently record a prelaunch binary or source manifest.
Earlier seed-1 assisted evidence reached the ending, but these captures alone
do not establish which change caused the different route. The cause and a
robust bot response remain under investigation. Neither result proves an
uninterrupted or original-game campaign.

A later isolated binary-level A/B used the same floppy resources, seed and
configuration, and recorded pre- and post-run executable and resource hashes.
The older `a03e1e26…` binary reached the scripted ending on day 102; the
`e16e407d…` binary repeated the day-90 Emperor failure. The evidence is in
`.local/gurney-route-ab-7m_qkp7i`. These binaries differ in more than the
Gurney change, so the comparison confirms a reproducible build-to-build
regression without identifying its cause.

## Reproduce the probe

Supply a configured SDL build root, the local floppy game data, and the two
original checkpoint dumps above. The existing build root must be idle. Run
from the repository root; the output directory must not already exist:

```sh
build_root="$HOME/path/to/dune-sdl-build"
game_data="$HOME/path/to/floppy-data"
native_before="$HOME/path/to/c22-05-hall.ds.bin"
native_after="$HOME/path/to/c22-06-comm.ds.bin"
probe="$HOME/path/to/new-gurney-probe"

python3 scripts/build_shipment_world_probe.py \
  --build-root "$build_root" \
  --fixture tests/regression/gurney-training-period-probe.inc \
  --out-dir "$probe"

for case_name in present absent desert; do
  case_dir="$probe/$case_name"
  mkdir -p "$case_dir/saves"
  printf '[scummvm]\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\nsavepath=%s\n' \
    "$case_dir/saves" > "$case_dir/config.ini"
  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy SDL_RENDER_DRIVER=software \
    DUNE_TRAIN_PROBE_DS="$native_before" \
    DUNE_TRAIN_PROBE_BEFORE="$case_dir/before.bin" \
    DUNE_TRAIN_PROBE_OUT="$case_dir/after.bin" \
    DUNE_TRAIN_PROBE_CASE="$case_name" \
    "$probe/scummvm" -c "$case_dir/config.ini" --gfx-mode=surface \
    --no-fullscreen --path="$game_data" dune
done

python3 scripts/check_floppy_gurney_training.py \
  --native-before "$native_before" --native-after "$native_after" \
  --probe "$probe"
```

The native dumps and game data are required separately. The probe is a private
instrumented executable; it is not a distributable game build.
