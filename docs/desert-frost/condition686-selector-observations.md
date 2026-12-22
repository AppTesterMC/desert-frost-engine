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

These are **partial selector observations**. The engine adapter does not replay
the same game input or restore the complete original runtime RNG and scene.
The original action value is decoded from dialogue record flags; an original
action callback was not independently traced. The verifier does not compare
original and engine rendered text or pixels. An engine post-state is generated,
but there is no native post-commit snapshot at the same boundary, so persistent
outcome parity is not established. The tested engine binary and linked object
hashes were recorded locally, but the object build's source revision at compile
time was not independently attested. Other states, editions and full campaigns
remain unverified. These observations do not promote the condition ledger.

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
