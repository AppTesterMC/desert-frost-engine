# Floppy condition witness index

`scripts/dune_condition_witness_manifest.py` indexes retained, historical DOS
floppy selector, text and scene-action evidence by trial. It prints a JSON
report to standard output. It does not modify the condition ledger, game
state, input artifacts or any verification status, and does not promote any
condition to verified.

The original game, historical capture files and generated report are not part
of this tool. Obtain or generate the evidence separately and retain it locally.
Point `--evidence-root` to the directory containing the existing
`floppy-callers` evidence tree. The default is
`notes/temp/des33-condition-parity` in this checkout. `--matrix`, `--native`,
`--effects`, `--engine`, `--phrases`, `--original-code`, `--original-ds` and
`--dialogue` override individual paths; see `--help` for their meanings.

For example, substituting the actual paths and full revision:

```sh
python3 scripts/dune_condition_witness_manifest.py \
  --evidence-root "$HOME/Cryogenic-local/notes/temp/des33-condition-parity" \
  --current-revision FULL_40_CHARACTER_COMMIT > witness-report.json
```

The revision must identify an available commit in the current repository;
`--repo` selects a different repository when needed. The report compares the
recorded revisions with that commit and checks selected original file hashes,
the native case-matrix hash, recorded data-segment and engine revisions, and
per-case record identities. A matching commit does not establish that the
running binary was built from it or that a working tree is clean.

Missing fields, provenance mismatches and case mismatches are reported
separately. An observed text or state difference is labeled by artifact and
comparison. A continuation-leading-space classification describes only the
retained strings; it does not determine whether the difference is harmless in
gameplay. Constructed witnesses, partial or normalized state comparisons,
missing original resource hashes, and missing full-state and RNG equivalence
remain explicit limits. Matching case numbers and hashes do not prove a
natural campaign reaches the state, that visible results match, or that all
persistent state agrees. The report does not replace paired original and
engine gameplay evidence for each condition and edition.

The self-contained regression checks use synthetic data and do not require
private captures or game files:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tests/regression/test_dune_condition_witness_manifest.py
```
