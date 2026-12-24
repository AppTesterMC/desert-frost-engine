# DOS massive attack with no enemy strength

The original DOS floppy massive-attack routine at `CS:807B` executes its
troop callbacks once before checking the two force totals. The DOS CD routine
at `CS:7317` uses the same order. Before this correction, the engine skipped
the callbacks when either force was already zero. A fighting troop could
therefore remain in a battle against an empty position instead of taking it.

A constructed sietch state was run through the original floppy and CD code
and a private engine probe. With a fighting troop and no Harkonnen strength,
the original cleared the battle flag; the old engine left it set. With a
training troop, both kept it set. The test covers a troop population of 100
and a synthetic zero-population control. The engine seed is fixed; the
original's first random result is stubbed to zero. The corrected engine
matches the first original state change in all four cases for each DOS
edition. The CD execution uses a modified floppy-derived memory snapshot,
not an original CD save.

In a separate assisted seed-2 engine campaign using experimental bot strategy,
the old battle loop repeatedly attacked empty fort 8; with the correction it
took that fort. The run later stopped at another raid. This is not a completed
campaign, a natural original-game replay, or proof of the complete battle
post-state. Amiga and Sega CD are unchanged and were not compared here.
Two additional assisted floppy campaign smoke runs on the fixed main-based
probe reached the scripted ending: seed 1 on day 34 and seed 2 on day 116.
The seed-2 log matched the previously retained main run byte for byte; neither
run establishes natural UI completion or full original parity. Local results
are in `~/Cryogenic-local/.local/zero-enemy-campaign-smoke-seed1-20261223/`
and `~/Cryogenic-local/.local/zero-enemy-campaign-smoke-seed2-20261223/`.

The staged output can be reproduced with a separate, idle SDL build and the
retained original resources. Build the private probe without changing the
production binary:

```sh
python3 scripts/build_shipment_world_probe.py \
  --build-root "$DUNE_SDL_BUILD_ROOT" --out-dir "$NEW_PROBE_DIRECTORY" \
  --fixture tests/regression/zero-enemy-massive-probe.inc
```

Run the probe separately with floppy and CD data, using distinct output and
save directories. `DUNE_NATIVE_DS` is the separately retained original memory
snapshot; do not overwrite existing evidence:

```sh
DUNE_ZERO_FORCE_DS="$DUNE_NATIVE_DS" DUNE_ZERO_FORCE_OUT="$FLOPPY_OUTPUT" \
  "$NEW_PROBE_DIRECTORY/scummvm" --config="$FLOPPY_CONFIG" \
  --path="$DUNE_FLOPPY_DATA" dune:dune
DUNE_ZERO_FORCE_DS="$DUNE_NATIVE_DS" DUNE_ZERO_FORCE_OUT="$CD_OUTPUT" \
  "$NEW_PROBE_DIRECTORY/scummvm" --config="$CD_CONFIG" \
  --path="$DUNE_CD_DATA" dune:dune
```

The configurations must start a game, skip the intro, and select the intended
edition. The fixture fixes the engine RNG seed. Compare both outputs against
the pinned original executables with Unicorn:

```sh
python3 scripts/check_dos_zero_enemy_massive.py \
  --floppy-code "$DUNE_FLOPPY_CODE" --cd-exe "$DUNE_CD_EXE" \
  --native-ram "$DUNE_NATIVE_DS" --floppy-output "$FLOPPY_OUTPUT" \
  --cd-output "$CD_OUTPUT" --unicorn-dir "$DUNE_UNICORN_DIR"
```

The verifier authenticates original inputs but does not establish the engine
output's provenance; retain and check the probe build manifest separately.
The local red and green outputs and build manifests are in
`~/Cryogenic-local/.local/zero-enemy-massive-*20261223/`. The private A/B
replaced the battle object while retaining the other build objects; it is not
a clean-build attestation. Full state, all random outcomes, and behavior with
enemy strength present but no friendly strength require further comparison.

## Enemy strength present, friendly strength zero

A separate constructed state has a Harkonnen troop and a zero-population
Fremen troop in the same sietch. When the Fremen troop is fighting and the
Harkonnens strike, both original DOS routines reach the capture callback; the
old engine skipped it and the corrected engine captures the troop. A training
troop is a control and is not captured in these isolated steps. The first
force totals and the troop's occupation, population and equipment at capture
match for the sampled states in both DOS editions.

The original's first random result was stubbed to select a Harkonnen strike,
its masked result was stubbed to zero, and its capture-message callback was
stubbed. The engine fixture uses an assisted-campaign seed whose first strike
selects the same side and whose masked result is zero. The original stops
immediately after the capture callback; the engine output is written after the
complete attack. The checker therefore does not compare the battle flag for
the fighting case, post-capture consequences, all RNG outcomes, or natural
gameplay. CD again uses floppy-derived memory. The old-engine negative control
fails this comparison; the corrected engine passes.

Build the private probe as above, substituting
`tests/regression/zero-friendly-massive-probe.inc` for the fixture. The engine
configuration must include `dune_speedrun=campaign` for the fixture's seeded
RNG mode. Capture separate floppy and CD outputs, then run:

```sh
python3 scripts/check_dos_zero_friendly_massive.py \
  --floppy-code "$DUNE_FLOPPY_CODE" --cd-exe "$DUNE_CD_EXE" \
  --native-ram "$DUNE_NATIVE_DS" --floppy-output "$FLOPPY_OUTPUT" \
  --cd-output "$CD_OUTPUT" --unicorn-dir "$DUNE_UNICORN_DIR"
```

Probe outputs and their build records are retained under
`~/Cryogenic-local/.local/zero-friendly-*20261224/`. The private comparison
reuses other build objects and is not a clean-build attestation.
