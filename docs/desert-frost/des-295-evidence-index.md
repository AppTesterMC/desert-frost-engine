# Dune gameplay and speedrun research index

This index collects starting points for research into Dune gameplay, speedruns,
glitches, random numbers and fidelity. It was created under DES-295 as an
interim part of DES-289 (corrected evidence-scoped version at commit 58e350b).
From 2026-12-21 the Pi Coding Engineer (Coding and Dune Research
Documentation Engineer) owns ongoing updates to this index and related
findings under DES-289. The linked notes contain their own evidence and
limitations; inclusion here does not certify the engine or a complete
campaign.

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
- **DES-288 exploit investigation (local commits, not on main):** commits
  8d28af8, df93014 and e2afb51 add an exploit-verification note that is not
  published on `main`. Its 0x3002 ending claim rests on original-code analysis
  in FINDINGS.md, and its desert-exhaustion claim rests on local DOSBox-X
  data-segment memdumps (paths outside this repository, English DOS floppy):
  the step counter at `DS:0x4291` was not reset by save/load within a session
  and accumulates across desert entries, so the reported reset requires a
  full game restart. Treat both claims as reported or inferred here until
  the memdump evidence is published and independently reproduced; do not
  cite them as verified engine or original-game behaviour from this index.
- [Atomic fetch planning](atomic-fetch-reservations.md) (commit dc8f11a)
  documents the engine bot's equipment reservations for final-attack troops,
  staged regression checks, and assisted bot runs. The seed-1 checkpoint is
  English-floppy, engine-only. Fault cases are staged, not natural campaign
  observations or native-original comparisons. Builds #000119–#000121 floppy
  and CD seed-1 runs reached the scripted throne-room ending; all used assisted
  room entry and battle save/reload. It does not establish uninterrupted
  player-input completion or original-game parity.

## Battles, RNG and gameplay rules

- [Battle, worm and march research](../../notes/speedrun/battle-worm-spec.md)
  distinguishes CD 3.7 disassembly from inferred details. Its own version
  caveat requires checking floppy code before relying on exact floppy parity.
- [Gameplay rules research](../../notes/research/gameplay-rules.md) records CD
  executable analysis and annotations, including clock, spice and ecology.
  Its use of "verified" refers to the source described there; it does not
  imply end-to-end equivalence across editions.
- [Engine findings](../../third_party/scummvm/engines/dune/FINDINGS.md)
  collects implementation observations and original-code references, including
  random-number routines, desert walking, shipments, ecology and combat.
  Check each section's stated evidence and date rather than assigning a single
  confidence level to the whole document.
- [Masked RNG regression](../../scripts/check_dos_masked_rng.py) and
  [RNG carry regression](../../scripts/check_dos_rng_carry.py) are tests; consult
  their inputs and outputs for their exact scope.
- **Floppy RNG sequence against engine (commit ef20e20):** The verifier with
  `--driver` checks every captured seed against the linked engine generator;
  12,124 calls matched the recorded sequence. This checks generator outputs,
  not the order or number of engine calls.
  ([FINDINGS.md](../../third_party/scummvm/engines/dune/FINDINGS.md))
- **DOS troop period-loop boundary (commit 5d7e552, English DOS floppy and CD):**
  The engine's period loop uses IDs 1–67, stopping before ID 68. This matches
  the fixed address bound in both examined DOS executables: floppy `CS:79fd`
  loops while pointer is below `0x0fbb`; CD uses the same bounds. Retained
  floppy and CD snapshots confirm ID 67's record and zeroes at the next
  boundary. Other callers, Amiga, or Sega CD may differ.
  ([FINDINGS.md](../../third_party/scummvm/engines/dune/FINDINGS.md))
- **Floppy smuggler restocking RNG (commit 5fd7903, English DOS floppy):**
  Original `CS:1fe9` calls the raw runtime generator once before traversing
  smuggler records and uses the returned word for restock rotations without
  updating the rolling word at `DS:0`. The engine previously called the
  saved-word LFSR instead. The DOS floppy now uses `lcgRand()` here; other
  editions keep their existing behavior pending their own comparisons.
  `scripts/check_floppy_smuggler_restock.py` and
  `tests/regression/dos-smuggler-restock-driver.cpp` cover three seeds and
  eligible, ineligible, and mixed inventories. Constructed direct calls only,
  not a natural day or full-campaign comparison. Changing the generator can
  change previously seeded floppy bot routes; replay compatibility remains
  unverified.
  ([FINDINGS.md](../../third_party/scummvm/engines/dune/FINDINGS.md))
- **Floppy dialogue clock during ordinary conversations (commits 8dc9915,
  d3bb64d, 2026-12-22, English DOS floppy, partial original + engine
  comparison):** The original game's clock advanced from period 103 to 104
  during 65 seconds of Duncan's ordinary stock dialogue; the engine now matches
  this behavior. A second comparison (Duncan's ARGUE/ACCEPT/REFUSE offer held
  16 seconds) also advanced the clock 103→104 on both original and engine.
  Other original captures confirm the timer continues during Jessica's ordinary
  room dialogue. The full chapter-22 replay's final saved clock matched at 104
  and the compared saved block shrank from 18 differing bytes to 7. The engine
  keeps its existing behavior for visions, scripted scenes, the cabin,
  map-based troop contacts, demo playback, and unverified bargaining other than
  Duncan's. Actual host input timing and runtime RNG were not synchronized;
  these are not full-state parity or complete campaign proof. Checks in
  `scripts/check_floppy_dialogue_clock.py` and
  `scripts/check_floppy_bargain_clock.py` require the retained paired captures
  and local engine observer probe; the observer manifest binds the executable
  to source and library hashes but did not capture the Git revision or
  clean/dirty state. See `docs/desert-frost/floppy-dialogue-clock-20261222.md`
  (commit 8dc9915) for the complete notes and the historical ending
  discrepancy; the staged ending case was subsequently addressed in 7f1770f.
- **Gurney military training period fix (commit 12c4172, 2026-12-22, English
  DOS floppy, partial original + engine comparison):** In the observed DOS
  floppy chapter-22 state, Gurney settles at place 22 while troop 4 trains
  there. The native location word `DS:101a = 0x1780` drives the period
  dispatcher at `CS:79e0`–`79f4`; the training callback at `CS:7f67`–`7fba`
  applies the trainer's skill when locations match. Starting from the
  `c22-05-hall` checkpoint, troop 4's training countdown advances from 0 to 1
  at `c22-06-comm`. With the fix, all 27 bytes of troop 4 match the original
  after that period; without it, the engine set the countdown to 9. Two
  synthetic engine-only controls (Gurney word `0x0000` or `0x1700`) retain the
  no-trainer countdown of 9; these are not native-original observations.
  Original checkpoint SHA-256 values, probe binary hashes, and local evidence
  directories are recorded in `docs/floppy-gurney-training.md` (commit
  12c4172). Post-period comparison covers clock and troop 4
  only; CD, Amiga, other Gurney locations, and desert behavior remain
  unverified.
- **Floppy bot campaign regression after Gurney fix (commits 73fb452,
  4e3fdaf, 2026-12-22, engine-only):** A full seed-1 engine-bot regression
  ran 140 battle reloads, reached day 90, sent a short shipment, then ended
  with the Emperor's failure ending. The evidence parser classified it as
  interrupted; it does not establish an uninterrupted or original-game
  campaign. A binary A/B comparison (same floppy resources, seed, and
  configuration; pre- and post-run hashes recorded) confirmed a reproducible
  build-to-build route difference: the older `a03e1e26` binary reached the
  scripted ending on day 102, the `e16e407d` binary repeated the day-90
  Emperor failure. The two binaries differ in more than the Gurney change, so
  the cause of the regression has not been identified. See
  `docs/floppy-gurney-training.md` (commits 73fb452, 4e3fdaf) for the full log and evidence paths.
- **Battle-force flag mismatch and fix (commit 5baabc1, 2026-12-22, English
  DOS floppy and CD staged comparison):** The original floppy force routine at
  `CS:366A` and the CD routine at `CS:33BE` clear `DS:5c` and `DS:5e` and OR
  the two associated troop words for each live Fremen troop in the location
  chain; these fields are read by dialogue conditions. A staged test using four
  combinations of troop speech word and previous `DS:5e` value showed the
  floppy engine baseline left the old flag in place, producing opposite
  condition-296 predicate results in the two crossed cases. A candidate fix
  matched all four original floppy and CD flag outcomes. The CD comparison does
  not interpret its condition 296; condition IDs must not be assumed to have
  the same meaning across editions. The input is a modified copy of a retained
  floppy memory snapshot used for both editions; it is not an original CD
  campaign state. No natural `MASSIVE ATTACK` battle has yet demonstrated a
  later dialogue consuming the corrected flag value. Local evidence is under
  `~/Cryogenic-local/.local/battle-condition-flags-k7__51or/`; original game
  assets, memory snapshots, and compiled binaries are not in the repository.
  See `docs/desert-frost/battle-force-flags-evidence.md` (commit 5baabc1,
  engineering branch) and `tests/regression/battle-force-flags-probe.inc`.
- **Floppy condition 296 after force refresh (constructed, partial):** The
  original floppy force routine and selector instructions were run for four
  troop/stale flag combinations at each of the Stilgar and Chani records.
  An engine dialogue adapter selected or rejected the same target record in
  all eight cases from the original's resulting state. Stale-flag negative
  controls disagree in the four crossed cases. The adapter does not execute
  an engine battle, and native text, action and saved state were not compared.
  See [battle-force evidence](battle-force-flags-evidence.md) and
  [selector check](../../scripts/check_floppy_condition296_selector.py).
- **DOS zero-enemy massive attack (constructed, partial):** The original
  floppy and CD routines execute one troop callback before testing whether
  either force is zero. In four staged cases per edition, the corrected
  engine matched the original's first sietch battle-flag change; the old
  engine failed the fighting-troop cases. CD used floppy-derived memory.
  A separate assisted engine campaign took an empty fortress after the fix,
  but later blocked. Natural battles, complete post-state and other editions
  remain unverified. See [DOS empty-enemy evidence](dos-empty-enemy-battle.md)
  and [the staged comparison](../../scripts/check_dos_zero_enemy_massive.py).
- **DOS zero-friendly-force attack (constructed, partial):** In an isolated
  Harkonnen-strike case, original floppy and CD routines and the corrected
  engine agree on the first captured troop's occupation, population and
  equipment; a training troop is not captured. The old engine fails the
  fighting case. The CD state is floppy-derived, native RNG and the capture
  message are stubbed, and later battle outcomes are not compared. See
  [the follow-up evidence](dos-empty-enemy-battle.md) and
  [its staged check](../../scripts/check_dos_zero_friendly_massive.py).

## Conditions and outcome fidelity

The goal is to compare every condition by edition and ID from equivalent
states, including branch selection, resulting dialogue or action, and persistent
game-state changes. A decoded expression or passing predicate test alone is
not sufficient. Track verified, partial and unverified outcomes separately;
do not declare full fidelity or release readiness while cases remain
unverified. The previously listed full-ledger files and associated build and
verification scripts are not published on `main` and are not available as
published evidence here; a local, gitignored copy under `notes/temp/` exists
in some checkouts and must not be cited as published evidence.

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
- **Condition 686 selector observations (commits fe95809, 7b64227,
  2026-12-22, English DOS floppy, partial controlled):** A read-only
  instrumented original replay captured 3 cases at the condition-686 selector
  entry from one retained campaign save and scripted input sequence. Cases 1
  and 3 selected 686 true (sentence 409); case 2 selected 686 false with
  fallback to condition 691 (sentence 413). A private engine adapter, loading
  the captured native state bytes through offset `0x14ff` and invoking the
  linked engine dialogue selector, matched all three outcomes. A second
  instrumented original replay captured the action-dispatch and dialogue-commit
  boundaries for the same three cases: the native path skipped the action
  callback (action 0 all cases); the native expanded text buffer and engine
  output matched byte-for-byte; native and engine DS bytes `0x0000`–`0x14ff`
  matched immediately before and after the commit in all three cases. The
  native masked RNG changed during selector preparation (three distinct pair
  values), and the selector-only adapter does not establish equivalent RNG
  progression. These observations do not promote any condition ledger row.
  Original snapshots, game data, and instrumentation host are local-only.
  See `docs/desert-frost/condition686-selector-observations.md` (commits
  fe95809, 7b64227),
  `tests/regression/floppy-condition686-driver.cpp`, and
  `tests/regression/floppy-condition686-commit-driver.cpp`.
- **Floppy condition batch: 29 outcomes across 27 IDs (commits 74bcd6b,
  1cb3385, 84f9b91, 029a41b, f3d868f, 2026-12-22, English DOS floppy, partial
  controlled):** A read-only instrumented original replay captured 29
  first-seen true/false branch outcomes across 27 condition IDs from one
  scripted route and copied original save. The observer retains at most the
  first true and first false outcome per ID (512-branch cap) and captures
  commit checkpoints only when no earlier line is still being observed.
  Condition IDs observed: 1, 27, 85, 141–144, 156, 208–215, and 681–691.
  Prelaunch and post-run hashes for the executable, save, host,
  `CONDIT.HSQ`, `DIALOGUE.HSQ`, and input scripts matched. A private engine
  adapter compiled from `dialogue.cpp` and `text.cpp` at revision `84f9b91`
  matched all 29 selector results. For the already-said lines (conditions 681,
  686, 691) the captured text and bounded commit state also matched. For
  condition 1 the expected native text buffer was unavailable and the
  post-commit state differed by 1 byte; cause and actual text remain
  unverified. The adapter starts from an injected native state; scene and
  runtime RNG were not synchronized, and the common archive was not
  independently rebuilt from that revision. None of these observations promotes
  a condition ledger row. Local evidence is under
  `~/Cryogenic-local/.local/condition-batch-native-20261222/`. Commit
  f3d868f verified the condition adapter source provenance. See
  `docs/desert-frost/floppy-condition-batch-20261222.md` (commits 74bcd6b–
  f3d868f), `scripts/check_floppy_condition_batch.py`,
  `scripts/check_floppy_condition_batch_engine.py`, and
  `scripts/prepare_floppy_condition_batch.py`.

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
- [Floppy shipment illness deadline and COMM load verification](floppy-shipment-regression-20261221.md)
  (commits cb24911, b165a52, English DOS floppy) covers the fix that prevents
  the illness deadline at `ds:1156` from being overwritten during spice
  shipments and a staged COMM load-pair check. The floppy gate now fires only
  on explicit room entry; other editions keep their existing gate. Evidence:
  paired chapter-22 replay retained the original `0xffff` deadline and shipped
  540 kg once; a direct-world probe of 20 gate combinations confirmed deadline
  preservation for floppy and CD latch separately; a bot-helper probe from an
  injected COMM checkpoint shipped 540 kg once; a seed-1 smoke test logged
  three shipments before timeout; and a constructed COMM-load save pair caused
  no extra shipment. Input timing, full campaign continuity, complete save
  parity, and all load states remain unverified. Reproduction scripts require
  original game data and reference captures not included in this repository.
- **Floppy conversation state cleared on map return (commit 5020689,
  2026-12-22, English DOS floppy, engine fix):** The engine now clears floppy
  conversation state when exiting the flat map back to COMM, matching the original
  behavior. `scripts/check_floppy_comm_return_state.py` checks this via a
  focused staged scenario. The fix is recorded in
  `docs/desert-frost/floppy-shipment-regression-20261221.md` (commit 5020689,
  engineering branch). Full campaign continuity and all load states remain
  unverified beyond the focused scenario.
- **Emperor failure while speaker mid-line (commits 8dc9915 and 7f1770f,
  2026-12-22, English DOS floppy, staged only):** A
  staged test with an explicitly patched overdue-shipment save triggered the
  Emperor failure ending while Duncan was speaking. On the original, a click at
  (160, 80) left the ending and its menu displayed. Before commit 7f1770f the
  engine restarted instead and drew a different screen. The new implementation
  preserves the menu for the tested click and improves the bounded Emperor
  portrait comparison. This staged case does not establish natural campaign
  reachability or full visual parity. Other death portraits and click edges,
  exact timing and RNG, and original comparisons for other editions remain
  unverified. See [the failure-menu evidence](../floppy-emperor-failure-menu.md)
  and the historical [dialogue-clock note](floppy-dialogue-clock-20261222.md).

## Updating this index

Link repository files using relative paths. For local-only captures, recordings,
game assets or ledgers, describe their availability explicitly; do not present
private filesystem paths as portable repository links. Preserve existing source
notes and distinguish measured results from proposed or unverified behavior.
Coordinate updates with the engineering work in progress.

Last reviewed: 2026-12-22 (DES-297; commits 5020689, 8dc9915, d3bb64d,
fe95809, 73fb452, 7b64227, 4e3fdaf, 12c4172, 5baabc1, 74bcd6b, 1cb3385,
84f9b91, 029a41b, f3d868f reviewed and indexed; prior batch 5fd7903, cb24911,
dc8f11a, b165a52, ef20e20, 5d7e552 from 2026-12-21). DES-289 ownership held
by the Pi Coding Engineer. The linked evidence notes are available in this
repository; their original game data and captured fixtures remain local-only.
The staged ending-menu result was updated for commit 7f1770f. Coverage and
evidence status may change as work continues.
