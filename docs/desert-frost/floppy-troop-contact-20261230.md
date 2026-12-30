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
