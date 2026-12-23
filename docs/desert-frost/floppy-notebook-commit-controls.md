# Staged floppy notebook commit controls

Before the cursor fix, an instrumented, synthetic DOS floppy comparison examined the notebook portion
of one dialogue commit. It used the captured condition-1 selector state and a
private engine dialogue adapter; it did not replay a complete conversation or
save and reload a game. The original code segment was checked against SHA-256
`bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba`.

| Modified third-byte topic bits | Already said | Original append | Engine vector append | Original pointer | Engine raw pointer |
| --- | --- | --- | --- | --- | --- |
| `0x00` | No | No | No | `0x00af` to `0x00af` | `0x00af` |
| `0x04` | No | Yes | Yes | `0x00af` to `0x00b1` | `0x00af` |
| `0x10` | No | Yes | Yes | `0x00af` to `0x00b1` | `0x00af` |
| `0x20` | No | No | Yes | `0x00af` to `0x00af` | `0x00af` |
| `0x04` | Yes | No | No | `0x00af` to `0x00af` | `0x00af` |
| `0x00` | Yes | No | No | `0x00af` to `0x00af` | `0x00af` |

The original branch was executed from floppy `CS:A885` to `CS:A8B3`; the
engine adapter called its dialogue commit using the altered record. For the
two cases where both appended, the native notebook word was `33870` in each;
the retained result JSON records the engine count but not its notebook word.
The adapter exposes the engine vector and raw state, whereas the native
routine writes into its own code-segment buffer. The different raw pointer is
therefore a measured representation difference, not by itself proof of a
player-visible or save/load bug. The `0x20` case is constructed; a separate
scan of the decoded English floppy dialogue corpus found no record with that
bit as its only topic bit. Other original editions, actual gameplay reachability,
book display order, save/load, runtime RNG, and other persistent state remain
unverified. Do not promote any condition ledger row from these controls alone.

The local experiment is
`.local/condition-batch-native-20261222/notebook-controls.py`; its retained
results and staged states are in the sibling `notebook-controls-v2` directory.
The original data, decoded resources, executable, and captured states are not
distributed with this repository. The retained script, result JSON, private
adapter, and input snapshot have SHA-256 values respectively:

- `a6718d5bc56c914c7ca7865830c683a751683207b8c4ee63d59610f1d6413764`
- `29c55e3116992063192a72d577dd750f516d2e83bb24655aa2bce8cf914bf17d`
- `10a76715441bad9a4f86a485193f2b1d2fe7957709eba7bcdeb9129b800cadc5`
- `9580279d9a3eee4b87a98d43eee374044c51f293b35311f6d7fe88e81d1e5f40`

These are hashes of retained files, not a contemporaneous independent
attestation of the run. The adapter's separate build provenance records the
compiled dialogue and text sources, but not a clean rebuild of all common
objects. A repeat on 2026-12-23 using the same inputs, code and adapter produced
byte-identical result JSON in `notebook-controls-v4-independent`; it is a rerun
of the same harness, not an independent implementation. A useful next test is
a native and engine same-input save/load pair that opens the Book and compares
the recorded entries and persistent state.

## Save block and retained engine baseline

The original floppy save sequence at `CS:B34F` copies the complete `0xa2`-byte
block at `CS:00AF`; the load sequence at `CS:B39B` copies the same number of
bytes back. The isolated native-instruction check below exercised synthetic
cursor values corresponding to 0, 15, 80 and 81 words. Each copy preserved
all 162 bytes, including nonzero tail bytes. The two isolated sequences do not
inspect the cursor; these controls do not establish the journal's reachable
capacity or behavior after overflowing it. A modified code-segment input was
rejected by the SHA-256 check.

```sh
python3 scripts/check_floppy_journal_native_copy.py \
  --code PATH_TO_ORIGINAL_FLOPPY_CODE_SEGMENT \
  --unicorn-dir PATH_TO_UNICORN_PACKAGE
```

A separate engine-only menu-driven baseline on 2026-12-23 wrote a fresh floppy
save and loaded and rewrote an original floppy save and an older engine save.
The fresh and older-engine saves contained no journal words and cursor
`0x00af`. A retained early original save contains four words and cursor
`0x00b7`; the original and engine samples have different game times and were
not generated from identical states or inputs. The 15-word original save's
journal bytes and cursor survived the engine load/save cycle, but this alone
does not establish the Book's contents or order in the engine. The baseline
used the retained engine binary with SHA-256
`e30ffa26ae0c7866e5be87d4686f5f7f79de884c061602b13898e9e3b668d1dd`;
its hash was recorded after the run. The private runner and results are under
`notes/temp/des33-condition-parity/floppy-callers/` as
`save-replay-baseline-audit.py` and `save-replay-baseline20261223.json`.
The output saves and original inputs are local-only. These checks do not bind
all source files to a clean build or establish full save-state parity.

An earlier candidate recorded original journal words and reached 130 matching
topic outcomes in a constructed Book probe. Its previously reported save/load
result names a binary whose present hash differs from that report, so it is not
evidence for the currently retained binary. A newer candidate uses the saved
cursor to restore journal words in order, preserves the untouched block tail,
and scopes its startup and Book changes to DOS floppy. It still needs natural
campaign, original Book rendering and runtime-state comparisons.

## Engine controls for the journal change

On 2026-12-23, a private build with SHA-256
`19688b416b8e8a9c48e7a5b63a68f7089d77c2e9fd401dc17989a69567734b81`
passed menu-driven floppy load/save controls for 0, 15, 80 and 81 staged
journal words, preserving the complete 162-byte block and cursor. Three
invalid cursors were rejected without rewriting the input saves. An engine
CD save/load smoke test passed; it was not compared with the original CD.
The engine Book adapter matched the retained original structural results for
26 staged notification triggers and 130 topic outcomes. This was not a pixel
comparison or a full Book interaction.

A retained older engine save produced an empty journal with recovery disabled
and four reconstructed words with recovery enabled. The latter also left a
15-word original save's full journal block unchanged. The fresh engine sample
contained the same four words as a retained early original sample, but their
input states and times differed. The final control results are local-only under
`.local/journal-save-controls-final-20261223/`,
`.local/journal-legacy-final-20261223/`, and
`notes/temp/des33-condition-parity/floppy-callers/`. The isolated Book output
is `.local/book-candidate-final-20261223.json`. The build staged matching
`book.cpp`, `scene.cpp` and `saves.cpp`; the rest of the build was reused and
is not an independently rebuilt clean source tree.

The reusable engine checks require a locally installed floppy release, a
retained original save, and the menu input script used to load that save:

```sh
python3 scripts/check_floppy_journal_save_roundtrip.py \
  --binary PATH_TO_ENGINE --data PATH_TO_FLOPPY_DATA \
  --original-save PATH_TO_ORIGINAL_SAVE --load-script PATH_TO_MENU_SCRIPT \
  --out NEW_OUTPUT_DIRECTORY

python3 scripts/check_floppy_legacy_journal.py \
  --binary PATH_TO_ENGINE --data PATH_TO_FLOPPY_DATA \
  --legacy-save PATH_TO_RETAINED_LEGACY_SAVE --load-script PATH_TO_MENU_SCRIPT \
  --out NEW_OUTPUT_DIRECTORY
```

These are staged checks rather than complete original-game round trips. Neither
a native full-state continuation nor every potential consumer of the journal
pointer has been compared. Amiga and Sega CD,
duplicate recovery aliases, restart-after-load, original overflow behavior,
and the final release gates remain unverified.

## In-memory cursor and topic-bit follow-up

The floppy dialogue commit now tests bits `0x1c` and advances the in-memory
journal cursor by two bytes on each newly recorded entry. When explicitly
recovering a legacy empty journal, the engine also adjusts the cursor to match
the reconstructed entries. Other editions retain their existing topic mask.

A repeat of the six constructed controls above matched the native routine's
selected cursor, entry count and entry word in each case. The `0x20` input is
synthetic: the earlier English floppy corpus scan found no record with that as
its only topic bit. An engine-only fresh-game fixture produced two journal
entries and cursor `0x00b3`. A synthetic CD-mode before/after comparison using
floppy-derived data was unchanged; it does not establish original CD parity.
The native adapter stubs other behavior and these checks do not establish
natural gameplay reachability, complete state parity or original Book rendering.
No condition ledger rows are promoted by these tests.

The reusable comparison requires the locally supplied original code segment,
snapshot, decoded resources, a compatible engine dialogue adapter and Unicorn:

```sh
python3 scripts/check_floppy_notebook_commit.py \
  --native-code PATH_TO_FLOPPY_CODE_SEGMENT \
  --snapshot PATH_TO_CAPTURED_STATE --resource-dir PATH_TO_DECODED_RESOURCES \
  --driver PATH_TO_ENGINE_ADAPTER --out NEW_OUTPUT_DIRECTORY \
  --unicorn-dir PATH_TO_UNICORN_PACKAGE
```

The retained result is `.local/notebook-commit-tracked-v2-20261223/result.json`.
The adapter records source provenance but reuses common build objects; it is
not a clean independent build, and the adapter itself is currently local-only.
The newer engine build, SHA-256
`155ba0640f5df15baec27ae74060eb92166d2988a3acb1d277d0d96a6dfb827c`,
also passed the seven staged save/load and invalid-cursor controls and the
default-versus-opt-in legacy recovery check described above. Results and
outputs are retained locally under `.local/journal-save-controls-cursor-20261223/`
and `.local/journal-legacy-cursor-20261223/`. A native full-state continuation
and comparisons of other editions remain necessary.

## Older engine saves

Some older engine saves marked dialogue as said without serializing the
journal. An empty original journal and an empty journal in such a save cannot
reliably be distinguished from their saved bytes alone. By default the engine
therefore retains the saved floppy journal as-is. To attempt recovery for a
known older engine save, set `dune_recover_legacy_journal=true` in the
ScummVM configuration, load that save and save it again, then remove the option.
Recovery is attempted only when the loaded journal is empty. It reconstructs
entries from said flags and preserves the first two opening entries when
available; the remaining order is an approximation, not the original chronology.
Keep a backup before using it. Saves with more than 81 entries are refused
rather than silently truncating the journal; original overflow behavior remains
unverified.
