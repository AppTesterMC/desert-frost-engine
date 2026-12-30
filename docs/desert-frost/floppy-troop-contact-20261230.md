# Floppy troop-contact state comparison

This is a focused DOS floppy investigation, not a verdict on all condition
outcomes. The original executable and game data used for the checks are not
included in this repository. The native code segment was identified by SHA-256
`bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba`.

## Findings

- The floppy map contact scans the chief's list without initializing a normal
  conversation's met and talking masks. The same applies to the observed
  map-order reaction. The engine now preserves those masks around list setup;
  effects of the selected line itself still run.
- Floppy troop staging also updates the mining average, stored rate and
  rate-change flags. Non-mining occupations clear those two flags. Name-table
  substitutions use the original's raw item byte and low skill nibble.
- The native MOVE TROOP dispatch skips staging when an ordinary troop is
  ordered to its current place, and uses reaction context `0x10`. A prospector
  takes the staging path even at the same place and uses `0x0b`.

## Evidence and limits

The principal matched-input map contact selected floppy conditions 492 and
519 in both programs. Before the fix its saved body differed in five
non-random bytes; after the fix it matched all 22,051 bytes except the two
bytes of the unsynchronized random state. A second contact with the chief's
met bit initially clear also matched apart from those bytes. The paired
same-place movement replay selected condition 654 on both sides and likewise
matched the saved body apart from the unsynchronized random state.

Separate constructed staging cases exercised mining-rate increase, decrease,
zero elapsed time, and non-mining flag clearing. The native movement-dispatch
instruction check covers ordinary same-place, ordinary different-place, and
prospector same-place branches; its intercepted callees do not prove the full
movement outcomes. The floppy map regression and floppy and CD order,
small-rule and raid regressions were also exercised. Seed 1 reached assisted
campaign and full-story endings on both DOS editions with reloads; this is not
an uninterrupted or player-interface playthrough. These checks do not prove
room-origin order reactions,
every staging caller, all RNG-dependent lines, every input state, or CD
contact parity. Native save-file writes were observed in the replay but not
traced instruction by instruction.

## Accepted move and contact close

One further constructed floppy map contact orders troop 1 from place 12 to
place 16. Both the original and the engine select condition 662 and the same
"OK!" line. An instruction trace of the original shows the move beginning at
`CS:8f36`, followed by the contact-close path at `CS:887f`; `CS:88a7` writes
the contact day after clearing the news bits. The engine now closes the map
contact after an accepted move, and does not restage the moving troop merely
to draw the departing popup. A refused same-place move still leaves the popup
open.

For this one matched-input case, the original and engine agree on the saved
contact bits and day and on the checked staged occupation, flags, elapsed-day
and harvest fields. Before the fix the engine retained day 1 while the
original wrote day 6, and it restaged three fields after starting the march.
That first comparison left differences in the RNG word and two troop-position
bytes. The original's movement routine rotates the saved word at `DS:0`
(floppy `CS:9352`/`9377`, CD `CS:8656`/`867b`) and uses the rounded width of
the current latitude's map cells. The engine now follows those DOS rules; a
latitude-dominant step with a longitude remainder smaller than a cell applies
that remainder without rotating the word (floppy `CS:9367`).

Three further constructed floppy replays align the saved RNG word immediately
before movement: one destination is longitude-dominant, one is
latitude-dominant, and one tests a sub-cell longitude remainder. The first
takes the word from the original's trace and sets it in the engine harness;
the others set it in both programs. In each,
the complete unpacked saves agree except for the RNG word after later
rendering. The comparisons do not prove parity for other moves, troops,
editions, later RNG histories or naturally reached states. In particular,
the CD routine was read but not replayed for these cases. The separate
same-place refusal replay still agrees apart from its unsynchronized RNG word.

To check retained paired runs and their hashes using locally supplied game
artifacts, substitute the actual paths:

```sh
python3 scripts/check_floppy_march_contact.py \
  --native /path/to/native-run --engine /path/to/engine-run \
  --native-seed /path/to/native-start.sav --engine-seed /path/to/engine-start.sav \
  --native-host /path/to/DuneAutoplay.dll --native-prelude /path/to/prelude.script \
  --engine-binary /path/to/scummvm
```

`scripts/check_floppy_march_rng.py` checks the aligned movement case using the
same local artifacts and a native instruction trace; pass `--scenario latitude`
or `--scenario remainder` for the other cases. Its `dune_test_move_rng` setting
is applied only during a checkpointing harness run and is not used in ordinary
gameplay.

Changing the movement RNG altered the full-story bot's route: floppy seed 1
then sent two short shipments and lost. The bot now considers Duncan's larger
legal offers in the full floppy route, as it already did in ecology, to gain
time between demands when the extra spice is worth it. Assisted full-story
checks for floppy seeds 1 and 2 reached their endings after this adjustment;
they used reloads and do not establish uninterrupted player-controlled play.

Retained replay bundles, saved states and logs are local test artifacts. Given
the prelaunch-based contact artifacts, the contact parity script's `--help`
describes the inputs for independently checking the first two selected records
and the saved body. The engine result must record an explicit zero
process exit code; a comparison result must also record `passed: true`. The
separate paired replay bundles use a different schema and are not inputs to
this checker. The native movement dispatch can be checked with a local Unicorn
installation and an authorized code segment and data-segment capture:

```sh
python3 scripts/check_floppy_move_original.py \
  --floppy-code /path/to/floppy-code-segment.bin \
  --data-segment /path/to/captured-data-segment.bin
```

The test uses the supplied capture as input and does not include or create a
game image. Do not mark the conditions globally verified on these cases alone.
