# DES-250 floppy command lists and dialogue selection: coverage record

Baseline: `926876c` on `origin/main` ("Show original DOS dates and occupied
slots in Save and Load"). This record separates fixes already in the baseline,
the fix added with this record, gates re-run from a clean build, and branches
that remain explicitly unverified or inaccessible from this workspace.
Recorded board evidence from December 2026 is cited as recorded evidence;
only the gates listed under "Re-run" were executed for this record.

## Fixes in the baseline (recorded December 2026 evidence)

- `8897233` gated room commands, COMM paging and desert companion dialogue.
- `51961dd` resumed Jessica's interrupted multi-page response (Jessica
  chapter 13: 50/50 command lists match, ending phase `0x25`, room 11).
- `42203fc` restored exterior clicks (parked aircraft opens the cockpit,
  empty ground walks inside); chapter 16 matched 25/25 native command lists.
- `0b578d6` gated floppy map takeoff on scene and room (no palace takeoff;
  genuine sietch takeoff allowed; four map strips pixel-identical).
- `286ebe2` disabled empty floppy journal topics until a matching page exists.
- `2c62ed4` restored native room-character hit bounds (7 boundary probes agree).
- `c2f01ff` played the original floppy spice shipment in the COMM room
  (chapter 6: 150 kg deducted once, save fields agree, two 320x152 views exact).
- `926876c` showed original DOS dates and occupied slots in Save and Load
  (floppy Save 1667 to 0 differing pixels, Load 125 to 0; CD Save 1001 to 0,
  Load 179 to 0, against the original executables).

Recorded matrix coverage: 199 original room/command checkpoints, 633 nonempty
command rows. 628 rows had directly comparable enabled/disabled ink (49
disabled); the five village-arrival fade rows were proven by independent
original-input click pairs (smuggler, Stilgar and Harah selections agree).
Constructed-input dialogue parity at build 000409: 3,868 frozen oracle trials
across 698 conditions, zero mismatches, plus 26 trigger and 130 topic outcomes
for conditions 1160316699 to 1160316707. The evidence directories behind these
figures (`notes/temp/des250-choices-20261207/`,
`notes/temp/des33-condition-parity/floppy-callers/`) are not present in the
current workspace, so the figures are carried as recorded evidence, not
re-verified here.

## Fix added with this record

The floppy room table incorrectly listed a Mixer Panel row. The row is a DOS
CD feature (CD `2fa3`); the floppy table has no such row, as the code comment
already stated. `GameScreen::addRoomRows` in
`third_party/scummvm/engines/dune/scene.cpp` now adds the row only when
`!_desert && !_world.floppy()` (`floppy()` covers the DOS floppy and the
floppy-like Amiga, so only the DOS CD shows it). An earlier gate with the same
condition existed only on a divergent local branch and never reached
`origin/main`.

Regression: `tests/regression/floppy-room-commands-mixer.script` stays in the
starting throne room on both DOS releases;
`scripts/check_mixer_panel_gate.py` asserts from the logged room rows that the
floppy throne room lists no Mixer Panel row and the CD throne room lists it.

## Re-run at the baseline plus this fix (clean build, this workspace)

Game data used: DOS floppy `DUNEPRG.EXE` SHA-256
`021e6767485735e643fdb842aa0850f339b2e5114a5142e4d7c8a10d0dc6bea7` and DOS CD
`DNCDPRG.EXE` SHA-256
`5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9`, matching the
hashes pinned in `BUILDING.md`. Build root:
`DUNE_LOCAL_BUILD_ROOT` under the run scratch directory; engine built with
`./scripts/test_dune_scummvm_sdl.sh dump` (exit 0, floppy dump tour completed)
before and after the fix.

- Mixer gate (new): floppy rows `[SEE DUNE MAP] [DUKE LETO ATREIDES]` with no
  Mixer Panel row; CD rows `[SEE DUNE MAP] [Mixer Panel] [DUKE LETO
  ATREIDES]`. All four checks PASS.
- Worm room-command case (`check_original_floppy_room_commands.py worm`):
  `desert`, `after-worm-click` and `after-wait` strips PASS at the original
  SHA-256 hashes, before and after the fix.
- `check_leto_loop.sh`: PASS on floppy and CD, option off and on (4/4).
- `check_room_leave.sh`: PASS on floppy and CD (2/2).

`make verify` reported 37 mismatches against the `golden/` set copied from the
main worktree. That set is not a valid reference here: at least
`story-comm/story-comm-room.png`, `story-scene/scene-shot.png` and
`story-stillsuit/stillsuit-chief-1.png` are byte-identical placeholder files
(SHA-256 `c49b59b091b791ed7c234482be60c9f60b90419e686630dc9562751d3d75e63f`).
The mismatch count therefore measures golden drift, not an engine result.
References must be re-seeded from original captures (references owner); they
must not be seeded from engine output.

## Explicitly unverified or inaccessible branches

- Naturally reached final battle: unverified. The three battle matrix samples
  came from a prepared native save and do not establish normal arrival.
- Arbitrary story states beyond the recorded 199 checkpoints: unverified.
  Normal-input reachability and complete downstream persistent outcomes for
  constructed dialogue conditions remain open (December 2026 note).
- Shipment presentation residuals (receiver effects, some moving samples,
  Duncan's return timing/portrait): open. The chapter checker needs the
  private day-route capture directory (chapter 5 save, chapter 6 script and
  `.ds.bin` frames), which is absent from this workspace; no workspace search
  found it. Owner: references task; regenerate captures before pixel work.
- Room-command cases needing exact-hash private saves are not runnable here.
  Present: save-clock Log 1 (`fc5e1458...`). Absent: save-clock Log 2
  (`bb1c4e91...`; the workspace Log 2 hashes to `a50876a7...` and is a
  different save), exterior/map-flight (`da24ac74...`), book/pages
  (`f10aa928...`), person-hit (`d8f88cf2...`), companions (`68e7f17a...`),
  village (`224cdf96...`), comm (`c2622980...`), Jessica (`47c3f862...` plus
  the chapter 13 script). Only the save-free worm case was re-run.
- Explore takeoff HUD: not reproduced and not runnable here (the exterior
  case save above is absent). The map-takeoff gate `0b578d6` is in the
  baseline. Recorded as unverified, not as fixed.
- Amiga and Sega CD DES-250 gates: not run (no Amiga/Sega CD data in this
  workspace). Shared-path CD checks PASS (Leto loop, room leave, mixer gate);
  `World::floppy()` including the Amiga means the mixer gate also covers the
  Amiga row inventory, which still needs an Amiga-side confirmation run.

## Coordination

The main worktree carries unrelated in-progress changes from the concurrent
DES-252 line (`dialogue.h`, `dune.cpp`, `harness.*`, `scene.*` modifications
and untracked `live_state.*`). Those files were not touched. This work was
done in an isolated worktree from `origin/main` `926876c` and committed
narrowly (one gate, one script, one checker, this record).
