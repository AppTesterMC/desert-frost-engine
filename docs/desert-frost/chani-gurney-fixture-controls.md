# Chani and Gurney fixture controls

The engine-only `chani-gurney` setup constructs a kidnapping state and invokes
Gurney's companion verb. On the DOS floppy, that verb uses the following state
captured when a conversation opens. The setup previously bypassed conversation
initialization, so it selected COME WITH ME instead of STAY HERE and its
expected phase sequence failed. The fixture now opens the floppy conversation
before invoking the verb. This is a change to the staged test setup; it does
not establish an original-game dialogue or campaign fix.

With the same staged input, the baseline engine selected Gurney's list 5 and
remained at phase `0x64`. The candidate selected list 6, produced his training
line and advanced to `0x68`; the later Chani line advanced to `0x6c`. The
engine logged condition 287 for the floppy training line and condition 288 for
the CD line. The check asserts each edition's ID instead of labeling both 288.
Those IDs are observations of the engine fixture and have not been independently
compared with the original game on these states.

The retained baseline and candidate focused logs are under
`.local/chani-gurney-red-20261223/` and
`.local/chani-gurney-candidate-20261223/`. Their executable SHA-256 values were
`bd7e4d37251da1ddc799e1362aebaa5dfeab3eecf890b014530bd1fd3edc7fce` and
`a13eae5bb3a2b3cfb103f1afc3156aeba109f5e60946d53a82dc31a0c3981687`;
the test script hash was recorded before both launches. These builds reused
common objects and are not independently rebuilt attestations.

The existing check runs both the regular kidnapping fixture and this alternate
Gurney fixture for DOS floppy and CD:

```sh
scripts/check_chani.sh
```

It requires local game data and an SDL build. The fixture uses constructed
state and direct setup calls; it is not evidence that a player can reach this
state naturally, that other editions behave alike, or that the associated
original `CONDIT.HSQ` outcomes and persistent state have full parity.

On 2026-12-23 all four cases passed with the updated check and engine SHA-256
`63ebbd24f95bb9fdadeb421a1a893e39052101c87a01cd4fb48f5511a521ab12`.
The matching staged `story_scene.cpp` SHA-256 was
`2ca3745baef06e7964a7d66afcfa6d08286d40db4dc92346263de20d56dfc723`.
The run directories are retained under `.local/chani-suite-final-20261223/`.
