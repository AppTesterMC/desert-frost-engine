# DES-313: main-health fixes and golden verdicts

Base: `origin/main` 82ec203. No engine game logic changed, and no DES-290 ledger entry changed.

## Speedrun failures

| Failure | Cause | Fix (`speedrun.cpp`) |
| --- | --- | --- |
| CD seed 12: 15 fortresses left at day 111 | Bot planning. Every soldier was captured or under 500 men while the rest mined, so no fort could be attacked. | After 32 rounds with no attack possible, all but three mining troops go back to training. |
| Seed 1, floppy and CD: ending reached but `BLOCKED` | Bot handling, not the log classifier. A raid lost on the way left Paul's death pending; it fired during the troop march and the bot rode on before rewinding. | The bot rewinds at once, as for a failed attack. |

## The 20 `verify` mismatches

All 20 were stale goldens. "Original" means a DOS capture with its memory or palette dump; numbers are differing pixels of 64,000.

| Checkpoints | Engine vs original | Old golden vs original | Reference under `Dune-DOS-reference` or `Cryogenic-local/notes` |
| --- | --- | --- | --- |
| `intro-worm`, `intro-flight` | 0 | 33347, 5100 | `captures/intro/frames/f000466.png`, `f001542.png` |
| `intro-chani-zoom`, `intro-feyd` | 0 | 35616, 31360 | `temp/des33-chani-original-20261120`, `temp/des33-feyd-original-20261120` (`native/`) |
| `prologue-stars`, `prologue-desert` | 0 | 2461, 1349 | `temp/des41-historic-dec07/native-stars`, `des-253-original-references/floppy-prologue-captions` |
| `story-emperor`, `story-duncan-offer`, `story-bargain`, `story-accepted` | 111 to 215 | 26000 or more | `des-253-original-references/floppy-comm/captures` (bargain equals the offer frame) |
| `floppy-leto-1..3` | 151 to 1506 (cursor, mouth, row highlight) | 13812 to 17052 | `captures/floppy` |
| `cd-leto-1..3` | 1451 on `leto-1` (voiced, no text) | 4708 | `captures/cd-regression-original`; subtitle outline and justification checked by eye on `captures/cd-speedrun-day1/sp-21-leto-b.png` |
| `stillsuit-chief-1..3` | 2860 to 5802 (another story state) | about 30000 | `captures/explore/frames/f001622.png`, backdrop and portrait |
| `intro-credits` | text overlap 1.0 with a 2 px scroll offset | different lines on screen | `captures/intro/frames/f001777.png`, `f001778.png` |

Limits: `cd-leto-2/3` rest on the shared backdrop of `leto-1` and the eye check of the subtitle style, not on a same-line original frame.

The three COMM checkpoints after the Emperor's message also captured the map because `story-comm.script` still clicked a ` Viewed` row that a view click now closes (aa1911a). The script is updated.

The 20 goldens were replaced in the untracked `golden/` folder. The previous files are in `Cryogenic-local/golden-backup-des313/`. A checkout older than this change will report mismatches against the new goldens.

## Fixtures

`check_all.sh` now defaults the four fixture variables from `$DUNE_FIXTURE_ROOT` (default `~/Cryogenic-local/fixtures/desert-frost`) when the SHA-256 values match.

## Check run

`check_all.sh` (48 checks, full speedrun included, at 75dee1d): 47 passed or skipped by design, 1 failed. `floppy_panel_fold_campaign` got no chapter-16 variables because the checksum list contained its own hash; the list is now fixed and the defaults load. The check itself is still flaky (below).

## Open

- `floppy_panel_fold_campaign`: the integrated replay passed 2 of 7 finished runs (usually `missing or out-of-order Panel: floppy fold begins`, once a frame mismatch at 420 ms), and one further run hung. Its 14-frame pixel comparison passed. Reported by DES-311; not fixed here.
- A battle lost at Paul's departure place during a flight leaves his death pending until a later period. Whether the original ends the game at once or not at all is untraced.
