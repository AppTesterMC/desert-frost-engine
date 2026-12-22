# DOS floppy condition 686: selector observations

On 2026-12-22, a read-only instrumented original English DOS floppy replay
captured the data segment at the condition-686 selector entry. The three
observations came from one retained campaign save and scripted input sequence:

| Case | Emulated time | Original result | Engine selector result |
|---|---:|---|---|
| 1 | 79,227 ms | 686 true; sentence 409 | offset 4348; sentence 409; action 0 |
| 2 | 101,847 ms | 686 false; fallback 691, sentence 413 | offset 4368; sentence 413; action 0 |
| 3 | 107,248 ms | 686 true; sentence 409 | offset 4348; sentence 409; action 0 |

The engine adapter loads the captured native state bytes through offset
`0x14ff`, uses the captured dialogue records and selection mask, and invokes
the linked engine dialogue selector. The verifier checks retained capture,
original executable, save, host, input-script and game-resource hashes before
running it. The original snapshots, game data and instrumentation host are
local-only and are not distributed in this repository.

## Dialogue commit observations

A separate instrumented original replay captured the same three cases at
action dispatch and immediately before and after the dialogue commit. The
native path skips the action callback for the selected action 0 in all three
cases. The native expanded text buffer and the engine's expanded text match
byte-for-byte in these cases. The native and engine data-segment bytes from
`0x0000` through `0x14ff` also match immediately before and after the commit;
neither side changes that span at the commit boundary. All three target records
were already marked as said. The second case is the condition-691 fallback,
after condition 686 was rejected.

These are **partial, controlled observations**. The engine adapter starts from
the captured selector state; it does not replay the same game input or restore
the complete original runtime RNG and scene. The native masked RNG changes
during preparation: `0x0002` to `0xcadb`, `0xb5ae` to `0x0117`, and `0x09cc`
to `0xa7dd` in cases 1, 2 and 3. The selector-only adapter does not establish
equivalent RNG progression. No actual resulting save files or rendered pixels
were compared at the boundary. The native replay used a copied original save
but did not record a separate prelaunch manifest for this rerun. The tested
engine binary and linked object hashes were recorded locally, but the object
build's source revision at compile time was not independently attested. Fresh
record cases, other states and editions, and full campaigns remain unverified.
These observations do not promote the condition ledger.

## Reproduce the selector check

Build [the test adapter](../../tests/regression/floppy-condition686-driver.cpp)
against the engine's `dialogue.o`, `text.o` and `common/libcommon.a` using the
same headers and configuration as the build. Then supply the retained evidence
directory, both original input scripts and the resulting driver:

```sh
python3 scripts/check_floppy_condition686.py \
  --evidence-root "$DUNE_686_EVIDENCE" \
  --prelude "$DUNE_686_PRELUDE" --route "$DUNE_686_ROUTE" \
  --driver "$DUNE_686_DRIVER"
```

The [verifier](../../scripts/check_floppy_condition686.py) fails if the bound
artifacts or these three engine selector results differ. Its pass is not a full
gameplay-fidelity verdict.

For the later commit-boundary observations, build
[the boundary adapter](../../tests/regression/floppy-condition686-commit-driver.cpp)
against the same engine objects and configuration, and run:

```sh
python3 scripts/check_floppy_condition686_commit.py \
  --evidence-root "$DUNE_686_COMMIT_EVIDENCE" --driver "$DUNE_686_COMMIT_DRIVER"
```

The [boundary verifier](../../scripts/check_floppy_condition686_commit.py)
checks the retained original traces and snapshots, action path, expanded text
and bounded data-segment bytes. The separately supplied evidence directory
contains game-derived data and must not be added to the repository.
