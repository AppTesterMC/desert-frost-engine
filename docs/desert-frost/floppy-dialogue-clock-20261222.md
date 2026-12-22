# Floppy dialogue clock observations

## Original and engine comparison

An English DOS floppy comparison loaded the same original save and replayed
the same input script on the original and the engine. During Duncan's ordinary
stock dialogue, both hosts remained on the same line for the measured interval.
The original advanced from game period 103 to 104 during 65 seconds of
emulated time. The previous engine remained at 103 because it reset the clock
while talking. With the new engine behavior, the clock and the observed
processed-period marker and three location bytes match at both checkpoints.

A separate comparison held Duncan's ARGUE/ACCEPT/REFUSE offer for 16 seconds.
The original and updated engine advanced from 103 to 104; the earlier engine
did not. Other original captures show the timer countdown continuing during
Jessica's ordinary room dialogue. This supports ordinary room conversations;
it does not establish all character conversations or editions. The engine
keeps its existing behavior for visions, scripted scenes, the cabin, map-based
troop contacts, demo playback, and unverified bargaining other than Duncan's.

The full chapter-22 replay used identical input-script bytes and the same
starting save. Its final saved clock matched at 104, and the compared saved
block differed in seven bytes rather than the earlier 18. Actual host input
timing and runtime RNG were not synchronized. These observations are not
full-state parity, complete campaign proof, or a verification of any entire
condition table. The original game data and recordings remain local.

## Focused checks

`scripts/build_ch22_clock_probe.py` links a private read-only engine observer
against an already built SDL tree. The observer records the clock and saved
state at scripted checkpoints without changing game state. Retained paired
captures can be checked with:

```sh
python3 scripts/check_floppy_dialogue_clock.py --run "$DIALOGUE_PAIR" --engine-probe "$CLOCK_PROBE" --require-engine-state
python3 scripts/check_floppy_bargain_clock.py --run "$OFFER_PAIR" --engine-probe "$CLOCK_PROBE"
```

The tests cover the particular retained inputs and original images, not every
conversation. A short existing REC/DEM control also passed; a long demo clock
comparison remains unverified.
The retained observer manifest binds the executable to source and library
hashes; it did not capture the Git revision or clean/dirty status at build
time, so those cannot be independently established from that manifest.

## Open ending discrepancy

An explicitly patched overdue-shipment save caused the original and engine to
enter the Emperor failure ending while Duncan was speaking. A click at
(160, 80) left the original ending and its menu displayed, but restarted the
engine. `scripts/check_floppy_dialogue_ending_staged.py` records this expected
failure for the retained pair. The engine also renders a different ending
screen. This is a staged safety and behavior comparison, not proof of natural
campaign reachability or complete ending parity; the ending discrepancy remains
open.
