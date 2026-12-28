# DOS floppy chapter-18 Feyd message

The DOS floppy's chapter transition at `CS:14D7` moves Jessica unless she is
in room 8, then both branches reach `CS:14E9`, load `0x280a`, and jump to the
COMM message writer. The CD, Amiga and Sega CD are outside this observation.
The floppy engine now queues that message when chapter phase `0x34` begins.

A retained original player-created starting save and its original input trace
select condition 116, then condition 24's reminder to view the message. The
original opens Feyd's variant 40 message, then scans the room and selects
Thufir's condition 142 line. On the prior engine the message was missing:
condition 24 was skipped and the same inputs did not reach the original final
save. The repaired engine follows those observed selections and writes the
same values for clock, room, phase, Jessica's room, COMM count, unread count,
message list, Feyd's variant byte and the selected dialogue record.

The scripted check supplies the original's captured random word at the final
COMM room scan. An additional run of the same original starting save and input
sequence reached the same condition-142 line without injecting that word, but
its prior random-call history was not shown equal to the original. The
comparison covers this one route and these fields; it does not establish full
save, all-condition, all-edition or pixel-perfect fidelity. The tested engine
was built incrementally, not from a clean build.

The chapter-18 starting save already has Feyd's variant 40, so it does not
exercise a change of the sender's latest-variant byte. That separate writer
case is covered below.

The original save fixtures and game data are not included. With the retained
original start and final saves available, run:

```sh
python3 scripts/check_floppy_feyd_comm.py \
  --engine /path/to/scummvm --data /path/to/floppy-data \
  --start-save /path/to/original-start/DUNE21S1.SAV \
  --native-final-save /path/to/original-final/DUNE21S1.SAV \
  --out /path/to/a/new/evidence-directory
```

The check validates the exact fixture hashes and will not reuse an existing
output directory. To include it in `check_all.sh`, set both
`DUNE_FEYD_START_SAVE` and `DUNE_FEYD_FINAL_SAVE` to those fixture paths. If
they are absent the suite reports this check as skipped. `--fail-on-skip`
turns a reported skip into a nonzero suite result; it is not a comprehensive
condition-parity verdict.

## Post-cure message writer

The original floppy writer updates the sender's latest-variant byte before
checking for duplicates (`CS:29E0`–`29F6`). A retained original execution from
a **patched post-cure save** selects condition 504, action 12, advances the
phase from `0x60` to `0x64`, queues message `0x2b0a`, and changes Feyd's
latest variant from 40 to 43. The previous engine queued the message but left
the byte at 40. The floppy writer now updates it before the duplicate check.
The CD, Amiga and Sega CD writer paths are unchanged by this fix.

The original writer routine was also run in an emulator with a constructed
duplicate state: the message was already in the queue, while the latest
variant remained 40. It changed the variant to 43 without adding a duplicate.
Engine replays of the staged fresh and constructed duplicate states now match
these selected queue, unread-count, phase and variant outcomes. The duplicate
case is not an original full-game replay, and neither case proves the entire
save or all post-cure branches match. The engine tested was incremental.

The staged save and floppy game data are not included. With the retained save,
run the two checks in a new output directory:

```sh
python3 scripts/check_floppy_comm_variant.py \
  --engine /path/to/scummvm --data /path/to/floppy-data \
  --save /path/to/staged-post-cure/DUNE21S1.SAV \
  --out /path/to/a/new/evidence-directory
```

The script validates the fixture hash, replays the input through the game,
and checks its saved state. It constructs the duplicate fixture from a copy
and preserves both runs' logs and saves in the output directory. Set
`DUNE_POSTCURE_SAVE` to the fixture to include the check in `check_all.sh`;
otherwise the suite reports it as skipped.

## Assisted campaign controls

Seed-1 campaign runs on the prior and repaired incremental binaries both
logged a `BLOCKED` battle-ending event before later reaching the ending, on
both floppy and CD. The strict classifier therefore fails all four runs; they
are not completion evidence. The two CD logs were byte-identical. On floppy,
the repaired log also records the newly queued Feyd message. These controls
do not establish uninterrupted gameplay or parity in other editions.
