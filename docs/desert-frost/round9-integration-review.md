# Round 9 integration review

Round 9 (`9591c75`) was reviewed against main `fa5a2a5`. The integration
preserves the later main changes and excludes the unrelated commit `208deda`.

The campaign bot now avoids waiting for stopped DOS troops, uses safe contact
travel, and can bring a larger troop to exchange atomics near the palace. It
checks DOS troop slots and incoming Fremen before dispatching into a place
where an arrival could evict a captured Fremen. A constructed check covers a
free Fremen slot alongside a Harkonnen, a competing incoming troop, the actual
arrival, and retention of the captured troop. This is engine behavior testing,
not an original-game replay or proof of every possible arrival ordering.

The watched-speedrun launcher opts into player CD speech settings when sound
is enabled. Simulator test helpers preserve existing output, container data,
and settings; a container reset must be requested explicitly. The simulator
builder rejects unowned build roots and stale patch markers. These safeguards
were tested with mocked or local filesystem cases; the revised helper was not
run on a physical iOS device. `--keep-running` is unavailable while settings
are restored after a test.

## Verification scope

- The merged baseline built and `check_all.sh -j 3 --no-full` passed with
  skips. Picture comparisons used the current local references; they are not
  independent proof of fidelity against the original.
- After the bot fixes, all 24 campaign runs for floppy and CD seeds 1–12
  reached the ending. Both full-story seed 1 runs reached the ending. These
  are assisted engine runs; the campaign setups and save/reload retries are
  recorded in their logs. They do not prove uninterrupted player-UI completion.
- The arrival fixture passed on floppy and CD; the captive remained present
  and captured after the reserved troop reached the place. The fixture checks
  the competing-arrival guard directly; it does not exercise every dispatch
  path or establish original-game equivalence.
- Simulator filesystem safety regressions and CD voice-start checks passed.
  The original game's repeated-shipment glitch was read from its code but has
  not been independently replayed in the original. The engine's constructed
  checks demonstrate its current behavior only.

The broader condition-by-condition gameplay-fidelity and release gates remain
open. No release or live stream is implied by this integration.
