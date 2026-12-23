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
and runtime RNG were not synchronized. In that historical adapter, condition 1
had no usable native text buffer and the bounded post-commit state differed
by one byte. A later check of the journal cursor fix resolves that bounded
state difference, as described below; later Book text remains unverified.
None of these observations promotes a condition ledger row to verified.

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

With the separately retained historical adapter and its manifest, the focused
engine comparison can be repeated at the recorded revision. It deliberately
reports the historical condition-1 discrepancy. The optional common archive
argument checks its file hash but does not establish its source revision:

```sh
python3 scripts/check_floppy_condition_batch_engine.py \
  --evidence-root "$DUNE_CONDITION_BATCH" --driver-dir "$DUNE_BATCH_DRIVER" \
  --common-archive "$DUNE_COMMON_ARCHIVE"
```

## Condition 1 journal-cursor follow-up

The one differing byte was the low byte of `DS:11ca`: at the captured
post-commit boundary the original cursor was `0x00b1`, while the historical
engine adapter left it at `0x00af`. A new adapter built from the committed
journal-cursor change selected the same action-zero record, matched its first
dialogue flag byte before and after the said-bit change, and matched all
`0x1500` compared data-segment bytes at the captured pre- and post-commit
boundaries. The older adapter fails the same check at `DS:11ca`.

The original captured no usable text buffer for this selected line. At the
native text boundary the buffer contained zeros, `DS:4313` pointed to its start,
and `DS:c6` was `0x80`. An isolated execution of the original instructions
`CS:a801`–`a865` from the captured selector state confirmed that this flag
branches around the text-construction call at `CS:9583`. A counterfactual
with the flag cleared reached that call, which the check stubbed. In engine
source, `runPhaseTriggers` discards the page returned by its conversation;
the standalone adapter does construct a page, and the full production scene
was not compared. Re-executing the original notebook-write instructions from
the captured data-segment state writes the same first notebook word, `33870`,
as the engine adapter. The original code-segment notebook write was replayed,
not directly captured. The complete notebook contents, later Book text, full scene
and unsaved runtime state were not compared. The native observation occurred
during the scripted startup prelude; it is not a complete gameplay or
save/load comparison. Condition 1 therefore remains partial rather than verified.

```sh
python3 scripts/check_floppy_condition1_cursor.py \
  --evidence-root "$DUNE_CONDITION_BATCH" --driver-dir "$DUNE_CURRENT_DRIVER" \
  --common-archive "$DUNE_COMMON_ARCHIVE" --out "$NEW_OUTPUT_DIRECTORY"

python3 scripts/check_floppy_condition1_silent.py \
  --evidence-root "$DUNE_CONDITION_BATCH" --native-code "$DUNE_FLOPPY_CODE" \
  --unicorn-dir "$DUNE_UNICORN_DIR" --out "$ANOTHER_NEW_OUTPUT_DIRECTORY"

python3 scripts/check_floppy_condition1_journal_word.py \
  --evidence-root "$DUNE_CONDITION_BATCH" --native-code "$DUNE_FLOPPY_CODE" \
  --driver-dir "$DUNE_CURRENT_DRIVER" --common-archive "$DUNE_COMMON_ARCHIVE" \
  --unicorn-dir "$DUNE_UNICORN_DIR" --out "$THIRD_NEW_OUTPUT_DIRECTORY"
```

The local red and green results are retained under
`.local/condition1-cursor-red-final2-20261223/` and
`.local/condition1-cursor-green-final2-20261223/`. The green adapter records
revision `c4c1bf59719613c67e1a02df3e9596f730df30e5`, source and object hashes,
and binary SHA-256
`36df309a52c646b3e14b45c0ad7f4911f219d71e0d584bd43e89048d905e1f9d`.
The common archive and included headers were reused rather than independently
rebuilt, so the manifest is not a clean-build attestation and does not
independently attest how the binary was linked. The verifier checks the
retained batch, source revision, objects, archive, inputs and selected bounded
snapshots; it does not compare the unavailable native text or the rest of the
dialogue record.

The isolated native suppression result is
`.local/condition1-silent-branch-final-20261223/result.json`. It validates the
captured flag and buffer, the original code hash and the two exercised paths;
the flag-cleared case is constructed, and no text output from the stubbed
constructor was compared.

The notebook instruction replay and adapter comparison are recorded in
`.local/condition1-journal-word-check-20261223/result.json`. The replay checks
the captured registers, state and original code hash, then verifies its bounded
post-state against the original capture. The single matching word does not
establish full notebook, production-scene or save/load equivalence.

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
