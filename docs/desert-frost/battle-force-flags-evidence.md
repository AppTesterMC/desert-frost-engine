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
