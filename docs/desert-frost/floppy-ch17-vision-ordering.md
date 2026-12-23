# Floppy chapter-17 vision ordering

In a retained original English-floppy observation, the host sent a mouse press
at 106110 ms and its release at 106200 ms. The original entered the panel
fold at 106264 ms and a fine vision glance at 106806 ms; its input routine
processed the release at 107533 ms. At checkpoint 17, 109580 ms, the retained
frame shows the sietch room. The timestamps are from the instrumented emulator
at its configured 12 MIPS and are not universal DOS hardware timing.

A current engine run using the retained chapter-17 script and the same
chapter-16 starting-save hash also shows the room at checkpoint 17. Its log
records a panel fold, the button release during the fold, a fine glance, and
the deferred release. The vision dialogue using condition 684 occurs after
checkpoint 17. An earlier engine candidate showed the vision before that
checkpoint. This is one run, not a determinism or performance claim.

The engine script uses explicit down and up events; the original host script
uses a click with scheduled edges, and their earlier inputs are not all matched.
The room screenshots differ in character placement and were not claimed as a
pixel comparison. Exact release timing, full saved state, the later action and
all outcomes of condition 684 remain unverified. The engine executable came
from a reused build, not a clean-build attestation. The original runner's
metadata does not establish a source-to-binary attestation.

The retained inputs and output ordering can be checked without game assets:

```sh
python3 scripts/check_floppy_ch17_transition_evidence.py \
  --original "$RETAINED_NATIVE_RUN" --engine "$RETAINED_ENGINE_RUN" \
  --out "$NEW_OUTPUT_DIRECTORY"
```

The current engine run is retained locally at
`.local/ch17-current-vision-v2-20261223`; the verifier output is at
`.local/ch17-transition-order-check-20261223`. A synthetic log with the dream
inserted before checkpoint 17 fails the verifier, even after its recorded hash
is updated. This checks event ordering, not the authenticity of arbitrary
engine logs or complete gameplay parity.
