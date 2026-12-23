# Staged DOS battle-force flag comparison

The original floppy force routine at CS:366A and the CD routine at CS:33BE
clear `ds:5c` and `ds:5e` and OR the two associated troop words for each live
Fremen troop in the location chain. These fields are read by dialogue
conditions. In a retained original floppy table, condition 296 tests bit
`0x0400` of `ds:5e`; condition IDs must not be assumed to have the same
meaning in another edition.

A private test staged one Fremen troop using each combination of speech word
`0` or `0x0400` and previous `ds:5e` value `0` or `0x0400`. In both original
DOS routines the resulting flag follows the troop word. The floppy engine baseline
left the old flag in place, giving opposite floppy condition-296 predicate
results in the two crossed cases. A private candidate matched all four
original floppy and CD flag outcomes. The CD comparison does not interpret its
condition 296. The input is a modified copy of a retained floppy memory
snapshot, including for the CD control; it is not an original CD campaign
state.
The probe copies the saved-state portion of the snapshot into the engine; the
native routine also has access to the rest of the captured memory. This is not
a claim that all unsaved runtime context was matched.

The local evidence and provenance are under
`~/Cryogenic-local/.local/battle-condition-flags-k7__51or/`. Original game
assets, memory snapshots, instrumented executables and output files are not
included in this repository. `fixture.inc`, `native.py`, `native-cd.py`,
`native.txt`, `native-cd.txt`, `engine.txt`, `engine-fixed.txt`,
`engine-fixed-cd.txt` and the private probe manifests preserve the observed
test. The reusable fixture
[`battle-force-flags-probe.inc`](../../tests/regression/battle-force-flags-probe.inc)
adds an input-path check to the retained fixture; it has not been rebuilt since
that change.

Once an isolated SDL build and local original evidence are available, build a
private probe with `scripts/build_shipment_world_probe.py --fixture
tests/regression/battle-force-flags-probe.inc` and run it separately with DOS
floppy and CD data, setting `DUNE_BATTLE_FLAG_DS` to the captured memory image
and `DUNE_BATTLE_FLAG_OUT` to distinct output files. The helper requires an
idle SDL build root and copies the archive before changing it. It does not
change the production binary. The verifier then recomputes the original
routines using Unicorn, checks the pinned input hashes and compares each row:
It checks output values but does not authenticate the engine output's origin;
check the private probe binary and fixture manifests separately.

```sh
python3 scripts/check_original_battle_flags.py \
  --floppy-code PATH_TO_FLOPPY_CODE_SEGMENT \
  --cd-exe PATH_TO_DNCDPRG_EXE \
  --native-ram PATH_TO_ORIGINAL_DS_SNAPSHOT \
  --floppy-condit PATH_TO_DECODED_FLOPPY_CONDIT \
  --floppy-output PATH_TO_FLOPPY_ENGINE_OUTPUT \
  --cd-output PATH_TO_CD_ENGINE_OUTPUT \
  --unicorn-dir PATH_TO_UNICORN_PACKAGE
```

The four-row probe compares the final flag words and the decoded floppy
condition-296 bit test. It does not execute the original condition evaluator,
compare CD condition 296, or validate multiple troops, captured troops,
other editions, complete persistent state or visual presentation. Original
`MASSIVE ATTACK` calls the force routine, but no paired natural battle has yet
shown a later dialogue consuming the changed flag. Those remain separate
evidence gates.

## Staged floppy massive-attack caller

The original floppy caller was also run from CS:807B to CS:80C6 using the
four staged flag cases. A private engine fixture called `massiveAttack` on
the corresponding staged state. The original, baseline engine and private
candidate each report `speech`, prior `ds:5e`, resulting `ds:5c`, resulting
`ds:5e`, Harkonnen strength and Fremen strength. The baseline disagrees in
both crossed cases; the private DOS-guarded candidate matches the original
on all four rows. The candidate guards the flag writes with
`!amiga() && !segaCd()`.

The tested candidate's `battle.cpp` is now the implementation in this
repository. Its source SHA-256 is
`2363bc3ad3038f09a4946dfa5bb2846bd58933e51e01e0b5f5a83b659c66df82`.
The guard also applies to any DOS demo that might be registered in the future;
no DOS demo is currently registered by the engine's detector and demo behavior
has not been compared with an original.

## Floppy condition-296 selector after the force refresh

On the retained English floppy data, condition 296 occurs in a Stilgar line
about diseases and a Chani line about working. The original force routine was
run on the four constructed troop-flag and stale-flag combinations described
above. From its resulting memory, the original dialogue-selector instructions
were then executed through the branch for each of those two records. A private
engine dialogue adapter given the same refreshed state selected or rejected the
target record in all eight cases. In a negative control the adapter was given
the stale flag instead: the four crossed cases disagreed with the original
branch, as expected. The selected engine records had the expected sentence and
action identifiers; original text construction and action execution were not
compared.

The reproducible check is
[`check_floppy_condition296_selector.py`](../../scripts/check_floppy_condition296_selector.py).
It requires the separately retained original code and memory snapshot, decoded
floppy resources, the pinned private engine adapter, and Unicorn:

```sh
python3 scripts/check_floppy_condition296_selector.py \
  --floppy-code "$DUNE_FLOPPY_CODE" --native-ram "$DUNE_BATTLE_FLAG_DS" \
  --driver "$DUNE_CONDITION_DRIVER" --resources "$DUNE_DECODED_RESOURCES" \
  --unicorn-dir "$DUNE_UNICORN_DIR" --out "$NEW_OUTPUT_DIRECTORY"
```

Results are retained locally under
`~/Cryogenic-local/.local/condition296-selector-golden-20261223/`. The adapter
was compiled from revision `c4c1bf59719613c67e1a02df3e9596f730df30e5`, whose
dialogue and text sources match the integration revision used for this check;
its common archive and headers were not independently rebuilt. The engine
selector consumes the original force routine's output, not a separately run
engine battle. These are constructed states, not proof that the relevant
dialogue follows a natural battle, nor a comparison of the original text,
action callback, saved state or other editions. Condition 296 remains partial.

The compared state has no Harkonnen troop and a Fremen troop that is not
attacking. It tests the caller's flag refresh, not an actual fighting round,
dialogue selection, a full campaign or complete persistent state. The
guarded candidate's CD caller, DOS demo, Amiga and Sega CD remain unverified.
An initial private probe rebuilt a retained scene with current headers. A
subsequent private A/B rebuilt both the baseline and candidate `battle.cpp`
and the fixture-instrumented scene from the recorded integration revision,
and reproduced the same four rows. Both links used an identical retained
archive for all other members; those members were checked unchanged but were
not independently rebuilt from that revision. This is not a clean full
production build.

The run, original checkpoint and local hash records are retained under
`~/Cryogenic-local/.local/battle-condition-flags-k7__51or/`. The private
`verify-massive-guard.py` checks the recorded binary, fixture, saved-state
input, original code and output hashes and verifies the battle and scene
objects within the recorded archive. These checks detect changes to the
recorded files; a local manifest is not independent proof of their origin.
The source-bound A/B has separate build and run manifests in its
`source-bound/` directory, checked by `verify-source-bound.py` alongside the
retained original checkpoint.
