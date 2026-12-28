# DOS floppy failure menu: bounded evidence

The tests use a synthetic overdue-shipment save; they are not a complete campaign or evidence that every failure ending matches the original. No player saves or video were used. The retained test binary was built from the source hashes listed below in an isolated worktree.

## Observed behavior

An original floppy run accepted a restart click at (228,162) and ignored (91,162). It retained the failure screen after a click at (160,80), offered a load list with Cancel, returned from the exit confirmation on NO, and stopped on YES. The candidate reproduces those tested actions, including loading the staged Log 1. Its use of x=228 for other menu rows is an extrapolation; their original edges have not been independently measured.

When the ending was triggered from a room, the earlier candidate drew that room over the failure screen in the same update. The new guard leaves the ending in control while still allowing its menu input. Returning through restart or load resumes normal world-period processing in the staged engine controls.

The original was also observed for 70 seconds on the failure menu. Its framebuffer stayed identical; the raw time word advanced from `0x16c5` to `0x16c6` and the timer-pending byte changed from 0 to 1. Its RNG bytes and runtime scratch also changed. The candidate similarly advances its raw clock without running the world-period task or redrawing the screen. The exact initial timer phase, original RNG advancement, and other runtime scratch are not modeled or claimed equivalent. The first-tick agreement in this one 70-second observation does not establish exact timing parity.

The native floppy selection passes the ending code plus `0xae` to a one-based COMMAND getter. The candidate uses the corresponding zero-based index, code plus `0xad`, rather than searching for a potentially localized caption. English, French and German resources and the staged code-7 screen were checked. A private probe forced code 6 at the staged failure trigger and exercised the renderer with a French prefix and with an empty legacy text; those frames matched. This is a synthetic rendering check, not a real battle-death transition or proof of native code-6 portrait fidelity.

## Remaining visual and story limits

The candidate uses frame 0 of `DEATH1.HSQ` at (0,44), based on visual correspondence; the original's file-open path was not traced. On one retained original failure frame, the mean per-channel absolute RGB difference in y=64–151, excluding the pointer rectangle at x=145–184 and y=65–99, improved from 48.15 with the prior INTDS candidate to 3.20 with DEATH1. Filling the observed code-7 portrait window with palette index 242 before drawing the sprite reduced that window's differences from 1,550 pixels over a six-level RGB tolerance to none out of 3,721 pixels; the maximum channel difference was 3. These are bounded screenshot measurements, not full-frame or pixel-perfect parity. Exact palette state, animation, other ending portraits and codes, non-English original behavior, unknown click boundaries, exact timer phase, and natural end-to-end gameplay remain to be verified.

## Reproduction and provenance

The tested candidate binary SHA-256 is `e30ffa26ae0c7866e5be87d4686f5f7f79de884c061602b13898e9e3b668d1dd`. The candidate source SHA-256s at test time are `3aa9f7da9019ab0721ecfce7a06f04c842e5e64206f240dcedacd573d6093f98` for `scene.cpp`, `63eeb4f1fcc8254f778ef04f0313aca64c0a6683a5f003a7cdcbf7376ae59c71` for `scene.h`, and `ffa8b265d1d573fa09f9ff81c66547628c1ff0b6f24348c5e0759ecc6ee69b56` for `story_scene.cpp`. The synthetic probe has its own source and binary hashes in `.local/dfe-des298-build/ending-code6-probe-v5/provenance.json`.

A synthetic CD-engine ending control also checks that the floppy-specific change does not clear an existing LOAD-menu state or suppress a requested harness period. The prior candidate failed both checks; the revised candidate preserved the menu and advanced the time word from 2 to 3. A second staged CD probe opens a Leto conversation before forcing an ending and moving the pointer: it verifies that the pre-existing non-floppy talk-redraw path is preserved. These are not original-CD or natural-credits comparisons, and do not claim that the old CD redraw behavior is itself faithful.

The game data, native executable, emulator host and staged saves are local external fixtures and are not distributed with this repository. From the parent workspace, verify the retained artifacts with:

```sh
python3 .local/dfe-des298-20261222/scripts/check_floppy_ending_controls.py \
  --suite .local/des298-suite-hover-final \
  --returns .local/des298-suite-returns-hover-final \
  --probe-suite .local/des298-suite-code6-hover-final \
  --binary .local/dfe-des298-build/ending-candidate-retained-e30ffa26 \
  --probe-binary .local/dfe-des298-build/ending-code6-probe-v5/scummvm \
  --native .local/des298-native-ending-followup-5gl985jv/boundaries \
  --native-idle .local/des298-native-idle-20261222 \
  --native-host "$HOME/Dune-DOS-reference/autoplay/bin/DuneAutoplay.dll"

python3 .local/dfe-des298-20261222/scripts/check_floppy_ending_portrait.py \
  --run .local/des298-suite-hover-final/boundary \
  --native .local/des298-native-ending-46qbpruq/outside \
  --binary .local/dfe-des298-build/ending-candidate-retained-e30ffa26

python3 .local/dfe-des298-20261222/scripts/check_floppy_ending_edition_scope.py \
  --red-probe .local/dfe-des298-build/ending-edition-probe-red \
  --green-probe .local/dfe-des298-build/ending-edition-probe-final \
  --red-run .local/des298-edition-probe-run-red \
  --green-run .local/des298-edition-probe-run-final \
  --hover-red-probe .local/dfe-des298-build/ending-hover-probe-red \
  --hover-green-probe .local/dfe-des298-build/ending-hover-probe-green \
  --hover-red-run .local/des298-hover-probe-run-red \
  --hover-green-run .local/des298-hover-probe-run-green \
  --data data/DUNE.DAT \
  --source .local/dfe-des298-20261222/third_party/scummvm/engines/dune
```

The engine controls bind the retained executable, actual prelaunch config, input script and staged seed to recorded hashes. The native boundary and idle checks bind the available original executable, seed, host and scripts. These are runner-recorded artifact checks; they do not prove an original file-write trace or source identity from the binary. Earlier staged runs and the overwritten-build provenance warning remain preserved separately.

## Natural-save wait: ending palette regression

An original campaign save with an unanswered demand also reaches the Emperor
failure menu after Paul walks into the desert and uses the ordinary wait
commands. The save is an original mid-campaign starting point, not a complete
start-to-finish campaign comparison. No save bytes or time values were patched
for this replay. The original shows the blue failure sky; the engine at
`33e9ac7` reached the ending but rendered its sky red. The engine's log shows
the previous desert sky blend completing after the ending was drawn. A private
probe that cancels that blend on entry to the floppy menu matched the original
in the measured sky region; it was not integrated into the engine.

The original was still in its ending transition at checkpoint `wait-6` and
showed the menu at `wait-7`. The faster engine had the menu at `wait-6`, so
the next identical click opened EXIT; the tests do not establish equal
transition timing or compare the full screen. Other ending codes and editions
are not covered. The original save, game assets and retained original capture
are external fixtures and are not included.

To replay the inputs with an engine binary and compare the resulting sky with
the retained native capture:

```sh
python3 scripts/replay_floppy_failure_natural.py \
  --engine /path/to/scummvm --data /path/to/floppy-data \
  --seed /path/to/original-campaign/DUNE21S1.SAV --out /path/to/new-run

python3 scripts/check_floppy_failure_natural_palette.py \
  --native-run /path/to/retained-original-run --engine-run /path/to/new-run \
  --engine /path/to/scummvm
```

The second command is expected to **fail on `33e9ac7`**. It checks hashes,
the recorded input, the original's ending clock, the engine ending event and
the mean RGB differences in a 20-by-40-pixel sky region. It is not part of
the default suite while the production discrepancy remains open.
