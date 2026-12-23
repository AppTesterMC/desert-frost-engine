# Staged floppy notebook commit controls

An instrumented, synthetic DOS floppy comparison examined the notebook portion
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
