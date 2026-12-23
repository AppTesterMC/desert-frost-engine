# Campaign bot atomic allocation

An assisted floppy seed-1 campaign reached the last attack with 9,150 eligible
men carrying atomics. All atomic equipment was assigned, including to a troop
of 350 at a palace-adjacent sietch, while a 2,250-person training troop at the
same sietch had none. The previous bot could fetch free equipment but did not
transfer already assigned atomics. It stopped without reaching the ending.

The bot now transfers atomics from a smaller to a larger eligible training
troop at the same friendly, peaceful palace-adjacent place, using the existing
equipment operations. It excludes travelling and captured troops and reserved
fetchers. The bot tries to restore the previous holder if the recipient cannot
take the equipment. This changes bot strategy, not the game's combat rules.

The captured failure was reproduced with an identical gameplay-log SHA-256,
`54bdb5dab3f900619e8906c0a69e2c4878fa09690a62422ad34439a9f3973999`.
The retained blocked data-segment snapshot has SHA-256
`ea2cdc0c37c902362aa740977f6108ba28ea937174e86618250f771d5af679e1`.
The snapshot is local test data and is not included in the repository. A
private replay of the actual allocation loop failed before the change and
passed after it. Controls check an ineligible captured recipient, the absence
of a larger recipient, and equipment conservation. To run them with that
retained snapshot and a separately built private probe:

```sh
python3 scripts/build_speedrun_atomics_replay.py \
  --build-root "$DUNE_NATIVE_BUILD" --out-dir "$NEW_PROBE_DIRECTORY"
python3 scripts/check_speedrun_atomics_exchange.py \
  --probe "$NEW_PROBE_DIRECTORY" --snapshot "$BLOCKED_STATE_SNAPSHOT" \
  --data "$DUNE_FLOPPY_DATA" --out "$NEW_TEST_DIRECTORY"
```

The snapshot replay restores the engine data segment, skips the council, and
does not recreate unsaved runtime and random state. It is not original-game
evidence. The full floppy seed-1 assisted campaign subsequently reached the
Emperor's throne room, with 83 battle reloads and two declared setup shortcuts;
its passing result does not establish uninterrupted or player-UI completion.
The assisted CD seed-1 control also reached its ending, with one battle reload
and two declared setup shortcuts.
