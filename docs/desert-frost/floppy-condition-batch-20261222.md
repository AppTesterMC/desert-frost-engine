# Floppy condition batch observations

A read-only instrumented English DOS floppy replay used a copied original
executable, save and two retained input scripts. It captured 29 first-seen
true/false branch outcomes across 27 condition IDs. Four selected lines also
reached all three observed dialogue commit checkpoints. The prelaunch and
post-run hashes for the executable, starting save, host, `CONDIT.HSQ`,
`DIALOGUE.HSQ` and input scripts match. This run made no video.

The observed IDs are 1, 27, 85, 141–144, 156, 208–215 and 681–691. These
are observations from one scripted route, not a representative sample of
every outcome for each ID. The observer retains at most the first true and
first false branch per ID, with a total cap of 512 branches; it captures
commit checkpoints only when no earlier selected line is still being
observed. Absence of a checkpoint is not proof that a condition was not used.

A private adapter compiled from the recorded `dialogue.cpp` and `text.cpp`
sources at revision `84f9b91` selected or rejected the same current record in
all 29 captured branch cases. For the already-said selected lines for 681,
686 and 691, the captured text and bounded commit state also matched. The
build manifest records the objects, adapter and common archive hashes; the
common archive and included headers were not independently rebuilt from that
revision. The adapter starts from an injected native selector state, so scene
and runtime RNG were not synchronized. For condition 1, the expected native
text buffer was unavailable and the bounded post-commit state differed by one
byte; its cause and actual text remain unverified. None of these observations
promotes a condition ledger row to verified.

The local evidence root is
`~/Cryogenic-local/.local/condition-batch-native-20261222/`. It contains the
captured memory, trace and `prelaunch.json`/`result.json` hashes, plus the
exploratory adapter output. Original game data, saves, memory snapshots and
compiled binaries are not included in the repository.
The [batch verifier](../../scripts/check_floppy_condition_batch.py) checks
the retained manifests, trace, observer inputs and snapshot hashes:

```sh
python3 scripts/check_floppy_condition_batch.py --evidence-root "$DUNE_CONDITION_BATCH"
```

The process exit was recorded after the run; it is not an independently
monitored prelaunch-to-exit manifest. A verifier pass confirms this retained
original capture, not an engine comparison.

With the separately retained private adapter and its manifest, the focused
engine comparison can be repeated. The optional common archive argument checks
its file hash but does not establish its source revision:

```sh
python3 scripts/check_floppy_condition_batch_engine.py \
  --evidence-root "$DUNE_CONDITION_BATCH" --driver-dir "$DUNE_BATCH_DRIVER" \
  --common-archive "$DUNE_COMMON_ARCHIVE"
```

## Prepare the observer

The [preparation script](../../scripts/prepare_floppy_condition_batch.py)
requires the separately retained native observer source whose SHA-256 is
`4e16ba43d4256c2f3a6b295c453c546b6e6321a5c5aa33974cdf09217e6f44c5`.
It checks that hash and writes a new source file without overwriting an
existing file. The result matched the source used for this capture byte for
byte. Build it within a separate copy of the native host project, using the
same original floppy executable and input scripts; retain the executable,
source, script and starting-save hashes before and after each run.

```sh
python3 scripts/prepare_floppy_condition_batch.py \
  --source "$RETAINED_NATIVE_HOST_SOURCE" --output "$NEW_OBSERVER_SOURCE"
```

The observer is specific to the retained floppy executable and instrumentation
addresses. A match of a predicate or selected line is not full gameplay
parity: compare branch, dialogue or action, persistent state and relevant
runtime context for equivalent states, and track unverified cases separately.
