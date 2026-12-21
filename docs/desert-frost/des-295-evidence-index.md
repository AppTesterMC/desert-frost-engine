# Dune gameplay and speedrun research index

This index collects starting points for research into Dune gameplay, speedruns,
glitches, random numbers and fidelity. DES-295 maintains it as an interim part
of DES-289. The linked notes contain their own evidence and limitations;
inclusion here does not certify the engine or a complete campaign.

## Reading the evidence

- **Original observation:** a trace, screenshot, recording or experiment from
  an identified original edition. State its starting conditions and limitations.
- **Original-code analysis:** a reading of an original executable or its
  annotations. This is evidence about the code examined, not automatically a
  complete demonstration of the same outcome in another edition or engine.
- **Engine-only test:** evidence that the engine or its bot behaved in a
  particular way. It is not proof of original-game parity or of a full
  player-input campaign.
- **Reported or inferred:** a source's interpretation or a claim that still
  needs an independent reproduction. Preserve uncertainty when citing it.

Record the edition and build, starting state, inputs, outcome, relevant game
state changes, date, and accessible evidence for each new finding. Where the
original and engine have both been tested, identify each result separately.

## Routes and exploits

- [Floppy speedrun route transcription](../../notes/speedrun/route.md) describes
  a five-day DOS run, including battle retries. It is a transcription from a
  recording; consult the note for timing uncertainty. The cited recording and
  contact sheets are not included in this repository.
- [Engine speedrun harness](../../scripts/check_speedrun.sh),
  [evidence checker](../../scripts/check_speedrun_evidence.sh), and
  [evidence parser tests](../../tests/regression/test_speedrun_evidence.py) are
  tools for engine runs. Their presence does not establish a successful run.
  The previously cited seed-30 reports and evidence files were not present in
  this checkout, so uninterrupted player-input completion is **unverified by
  this index**, including for floppy, CD and Amiga.
- Desert-walking shortcut, save/restart step-counter reset, and clock-reset TAS
  claims require separately identified original-game reproductions, editions,
  inputs and outcomes. Do not treat descriptions of those exploits as proof
  that the engine implements or optionally fixes them.

## Battles, RNG and gameplay rules

- [Battle, worm and march research](../../notes/speedrun/battle-worm-spec.md)
  distinguishes CD 3.7 disassembly from inferred details. Its own version
  caveat requires checking floppy code before relying on exact floppy parity.
- [Gameplay rules research](../../notes/research/gameplay-rules.md) records CD
  executable analysis and annotations, including clock, spice and ecology.
  Its use of “verified” refers to the source described there; it does not
  imply end-to-end equivalence across editions.
- [Engine findings](../../third_party/scummvm/engines/dune/FINDINGS.md)
  collects implementation observations and original-code references, including
  random-number routines, desert walking, shipments, ecology and combat.
  Check each section's stated evidence and date rather than assigning a single
  confidence level to the whole document.
- [Masked RNG regression](../../scripts/check_dos_masked_rng.py) and
  [RNG carry regression](../../scripts/check_dos_rng_carry.py) are tests; consult
  their inputs and outputs for their exact scope.

## Conditions and outcome fidelity

The goal is to compare every condition by edition and ID from equivalent
states, including branch selection, resulting dialogue or action, and persistent
game-state changes. A decoded expression or passing predicate test alone is
not sufficient. Track verified, partial and unverified outcomes separately;
do not declare full fidelity or release readiness while cases remain
unverified. The previously listed full-ledger files and associated build and
verification scripts were not found in this repository checkout and are not
available as published evidence here.

## Original comparisons and ecology

- [Floppy on-foot desert view-click check](../../scripts/check_floppy_desert_viewport.sh)
  compares a focused engine replay with retained original observations; it
  requires the separately supplied original save and does not prove a full
  shipment campaign.
- [Floppy panel-fold comparison](../../scripts/check_floppy_panel_fold.py),
  [campaign comparison](../../scripts/check_floppy_panel_fold_campaign.sh),
  [input test](../../scripts/check_floppy_panel_input.sh), and
  [REC/DEM input test](../../scripts/check_floppy_panel_rec_dem.sh) provide
  focused checks. Some comparisons require separately supplied original-game
  captures and saves. They do not prove complete campaign parity.
- [Vision RNG test](../../scripts/check_floppy_vision_rng.sh) and
  [idle input test](../../scripts/check_floppy_vision_input_idle.sh) cover
  specific engine scenarios; see their inputs and logs before drawing broader
  conclusions.
- [Ecology route check](../../scripts/check_ecology_route.sh) and
  [ecology ending check](../../scripts/check_ecology_win.sh) are engine test
  entry points. They do not establish naturally grown maximum planet coverage
  in an uninterrupted original or engine campaign.

## Updating this index

Link repository files using relative paths. For local-only captures, recordings,
game assets or ledgers, describe their availability explicitly; do not present
private filesystem paths as portable repository links. Preserve existing source
notes and distinguish measured results from proposed or unverified behavior.
Coordinate updates with the engineering work in progress.

Last reviewed: 2026-12-21. Coverage and evidence status may change as work
continues.
