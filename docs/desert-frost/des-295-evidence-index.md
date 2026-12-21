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
- [Atomic fetch planning](atomic-fetch-reservations.md) documents the engine
  bot's equipment reservations, staged regression checks, assisted-run
  evidence and remaining limits. It does not establish original-game parity.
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

- [Floppy condition witness index](condition-witness-manifest.md) and
  [witness manifest script](../../scripts/dune_condition_witness_manifest.py)
  (commit 92c4d64) index retained historical DOS floppy selector, text and
  scene-action evidence by trial. The script prints a JSON report without
  modifying the parity ledger or any verification status. The evidence root,
  game files, and generated report are local-only and not part of this
  repository; supply `--evidence-root` with the local path. Constructed
  witnesses, partial or normalised state comparisons, missing original resource
  hashes, and missing full-state and RNG equivalence are explicit limits.
  Matching case numbers and hashes do not prove a natural campaign reaches the
  state or that all persistent state agrees. The self-contained regression
  checks do not require private files:
  `python3 tests/regression/test_dune_condition_witness_manifest.py`.
- **Condition 427 (English DOS floppy, partial, local-only evidence):** after
  a 1.5-times shipment, original and engine loaded identical copies of the
  original post-shipment save. Both selected condition 427 at physical offset
  3100. The native dialogue record encodes action 0; no separate native action
  callback was traced. Screenshots visually show the same acknowledgment, but
  the automated verifier does not compare the full displayed text. The
  selected said-bit record, message records and checked shipment fields match.
  Runner-recorded prelaunch and postrun manifests bind the retained reply
  artifacts and support save freshness; they are not a DOS-level file-write
  trace. The earlier dispatch lacks a retained prelaunch manifest. The original
  saved pending room action `DS:0x23` as 6, the engine as 5, and their unpacked
  DS portions differ at eight bytes. The engine binary source revision and
  dirty state were not captured at copy time. The preceding dispatch runs
  differed by one game period and 10 kg of stock; the reply comparison used
  the shared original post-shipment save. This is one true outcome, not
  full condition parity: other outcomes, editions, input and RNG timing,
  resource continuity and full persistent-state equivalence remain unverified.
- **Condition 426 (English DOS floppy, partial, local-only evidence):** after
  a double-demand shipment, both programs loaded the same original
  post-shipment save and selected condition 426 at offset 3096. The native
  record encodes action 0 without a traced action callback, and screenshots
  visually show the corresponding acknowledgment; displayed text was not
  compared automatically. The same-input original continuation selected
  condition 143 true and did not reach a successful save, while the engine
  returned to the room and saved. A **separate** original replay with an extra
  click selected condition 143 false and saved; it was not a dismissal of the
  interruption or an identical-input comparison. Further separate attempts
  also selected 143 false. Checked save fields and the selected said bit match
  in the saved continuations, but those continuations use different inputs;
  the original saved `DS:0x23` as 6 and the engine as 5, with eight differing
  DS bytes. The reasons and full parity are unverified. Runner-recorded
  manifests support freshness without a DOS file-write trace; source revision,
  input and RNG timing, other outcomes and editions remain unverified. The
  earlier dispatch runs also differed by one period and 10 kg of stock.

## Original comparisons and ecology

- [Floppy on-foot desert view-click check](../../scripts/check_floppy_desert_viewport.sh)
  compares a focused engine replay with retained original observations; it
  requires the separately supplied original save and does not prove a full
  shipment campaign. Original observation (commit dbcc5a9, English DOS floppy,
  one on-foot scene after the eighth shipment): sampled view-panel clicks at
  coordinates (159,69), (25,69), (285,69) and (175,100) left location fields
  unchanged; compass UP then entered the palace. These are sampled points in
  one scene only, not proof for every view position, landing, worm, or
  edition. The original host generates physical press/release events; the
  engine harness uses its legacy momentary click for this comparison.
- [Floppy panel-fold comparison](../../scripts/check_floppy_panel_fold.py),
  [campaign comparison](../../scripts/check_floppy_panel_fold_campaign.sh),
  [input test](../../scripts/check_floppy_panel_input.sh), and
  [REC/DEM input test](../../scripts/check_floppy_panel_rec_dem.sh) provide
  focused checks. Some comparisons require separately supplied original-game
  captures and saves. They do not prove complete campaign parity.
- [Vision glance check](../../scripts/check_floppy_vision_glance.sh),
  [mosaic comparison](../../scripts/check_floppy_vision_mosaic.py),
  [Vision RNG test](../../scripts/check_floppy_vision_rng.sh), and
  [idle input test](../../scripts/check_floppy_vision_input_idle.sh) cover
  vision-related engine scenarios; see their inputs and logs before drawing
  broader conclusions. Original observation (commit 9fc8192, English DOS
  floppy, one chapter-17 scene): an absent vision sender caused repeated
  raster-ordered 2-by-2 mosaic stamps before the dream; a later window used
  2-by-2 and 4-by-4 stamps. Fifteen retained fine-mosaic screenshots agree
  with the reconstructed stamp geometry outside the cursor region, with two
  pixels uncertain in one capture taken while the original was writing a
  block. The 4-by-4 geometry has synthetic coverage only, with no direct
  native-frame match. The pacing figure (approximately 6.2/6.6 ms) reflects
  one 12 MIPS DOSBox-X capture, not a constant. REC/DEM sessions retain their
  prior timing; night-battle behavior and fully matched long-campaign timing
  remain unverified.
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

Last reviewed: 2026-12-21 (DES-296 follow-up). Coverage and evidence status
may change as work continues.
