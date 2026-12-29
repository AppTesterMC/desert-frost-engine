# DES-312 — Multi-state downstream check: b19 conditions and rand_bits word

> **Correction, 2026-12-29:** The analysis below and the original
> `des312-downstream.json` used a parser that skipped the first condition
> directory entry, shifted subsequent IDs, produced an invalid final entry,
> and truncated expressions containing `0xff` in an operand. Its condition
> IDs, sensitivity results, scan classifications and claimed oracle mapping
> must not be used as evidence. Retained raw observer logs and the independently
> recorded gameplay captures are not changed by this correction.
>
> The corrected parser uses the same one-based ID as the original and compares
> all 707 floppy IDs directly against the original evaluator on the retained
> post-protest snapshot. A separate regression tests all IDs across six
> constructed variants of that snapshot. The corrected downstream analysis
> is summarized in `des312-downstream-corrected-summary.json`; its
> said-agnostic simulation can miss reachable branches as well as overestimate
> them, so it is not proof of gameplay reachability or parity. The detailed
> corrected output includes data extracted from game files and must remain
> local. With the owner's assets and retained fixtures, regenerate it with:
>
> ```sh
> python3 scripts/des312_downstream_checks.py --out /tmp/des312-detailed.json
> ```
> The two untracked local tools named in the DES-314 addendum were not fixed
> by this change; their generated claims remain unverified.
> In particular, an inspected local `condition-outcome-ledger-full.json`
> reported 707 verified floppy entries while its aggregate reported zero
> verified. That separate legacy artifact is not a valid fidelity verdict;
> retain it for inspection and regenerate evidence rather than reusing it.

Evidence only. No ledger upgrades, no engine patch. DES-290 stays open;
IDs 193/1/156/216/177 stay partial (board rule). Base: `origin/main`
`82ec203` (PR#1 merged DES-308 `1199eed` + DES-309 `431fb1b`).
Machine-readable evidence: `des312-downstream.json` (same folder),
produced by `scripts/des312_downstream_checks.py`.

## Question

After DES-308/DES-309 the DES-290 route differs from the original only at
DS:00-01 (rand_bits). Two remainders from DES-306:

1. 35 floppy CONDIT expressions read `b[0x19]`
   (`line_spoken_this_conversation`). Normal talks clear it at start
   (floppy `9ef5`); verb/contact/phase scans skip that reset, so a
   leftover value can matter there. Only cond122 (Thufir, matched) and
   the protest path (208/151) had been exercised.
2. 21 expressions read the rand_bits word `w[0x00]`. The original
   refreshes it from `rand()` every game-loop pass (generator state at
   `ds:fc4a`); the engine uses the word itself as generator state, held
   constant between `rollRandom` calls (`world.cpp`). The saved-byte
   difference is by design; downstream branch impact was unproven.

## Method (bounded, identical input SHA per continuation)

- **A. Static scan inventory (code-derived at 82ec203).** Every
  DIALOGUE entry for the 35 + 21 conditions, classified by the scan
  entry points in `dialogue.cpp`/`scene.cpp`/`story_scene.cpp`:
  `Conversation::start(oneList=False)` (normal talk, lists 0–3) clears
  `ds:19`; every `oneList=True` scan (verb 5/6, chief contact list 2,
  troop reaction list 4, room entry/leave list 4, COMM list 4, phase
  triggers char16 list 7, scene lines list 7) does not.
  `finishEntry` (floppy `a8b3`) sets `ds:19 = 0xff` on commit in both.
- **B. Native-oracle predicate toggles.** The original 8086 condition
  routine (unicorn, `floppy_oracle.NativeDOS`, code segment SHA-256
  `bd5bdada…`) cross-checked against a corrected Python evaluator on
  the post-protest snapshot: **706/706 comparable conditions agree**
  (oracle `evaluate(i)` ↔ condition `i−1`; this also resolves
  DES-309's probe numbering — its ids 26/78/207/273/382/386/442/624
  are conditions 25/77/206/272/381/385/441/623). b19 flip-set identical
  Python vs oracle. Predicate sensitivity then swept over 8 retained
  DS snapshots (new game, post-protest, protest-shown, contact ×2,
  shipment talk, Chani room/follow): b19 0↔255, rand_bits low byte
  0–255 (all 21 conditions mask the word below `0x100`, so the saved
  high byte cannot affect any of them).
- **C. Said-agnostic first-match scan simulation** per snapshot
  (speaker staging `ds:18/ds:16` applied; troop figures taken as
  snapshot-resident). Upper bound on reachability: live DIALOGUE
  said-flags are not in DS snapshots.
- **D. Gameplay paired replays** (engine binary SHA-256
  `bb6fbd1b…`, built from the DES-309 branch; `git diff 431fb1b
  82ec203` is empty, so its dune-engine code is the 82ec203 code):
  - **D1 stop** (`check_floppy_duncan_leave_state.py`, input
    `8489d52c…`, seed `7cf53eae…`): **PASS** — condition 208 ×2 both
    sides, saved `ds:19 = 0` both sides.
  - **D1b next** (input `a8d4ebb1…`): **PASS** — condition 208, then
    151 on the next click, saved flag 255 at next-line checkpoint.
  - **D2 contact continuation** (input `768a1a6c…`): engine from the
    patched-route seed (saved `ds:19 = 0`) selects conditions
    492/519, identical to the retained native observer run and to
    DES-309's pre-fix observer run (which entered contact with
    `ds:19 = 255` — same selections). Native observer evaluated
    **no** b19/rand_bits condition in this contact (ids 489–519 +
    phase triggers 134/135 only).
  - Retained native observer logs were mined for actual evaluations
    of the 50 conditions (`DSEVAL` lines): cond142 evaluated twice
    in the protest scan (rng `5F37`/`4D28`, false both times);
    conds 37/38/39 evaluated in the post-protest normal-talk search
    (rng `61E1`, false). Engine selected 208/151 in both paired
    runs, so those evaluations agreed in outcome despite the
    engine's held word (`0x68c0`).

## Structural findings

- b19 conditions live **only in lists 2, 3 and 6**. Lists 4 (room
  entry, room leave, COMM, troop reaction, departure-stays) and 7
  (scene lines, phase triggers for char 16) contain **zero** b19
  conditions — those skip-reset scans cannot diverge via `ds:19`,
  whatever the leftover byte. Phase-trigger conditions are
  {1, 160, 316, 699–707}; none reads b19 or `w[0x00]`.
- The only skip-reset scans that can evaluate a b19 condition are:
  **verb-stay Chani** (cond381, list 6 pos 0) and **chief contact**
  (cond623, list 2 pos 136). Every other b19 entry is reached only
  by normal talk, where evaluation-time `ds:19` is synchronised
  (0 on the first search after `9ef5`/talk-start; `0xff` on later
  searches after a commit — both sides). Predicate flips under a
  toggled byte (e.g. cond25/206/441 flip in all 8 snapshots) are
  therefore unreachable downstream: at evaluation the byte is not
  history-dependent.
- rand_bits sensitivity is state-gated by the other operands
  (e.g. `b[0x18] & 4` staging, troop occupation `b[0x2f]`, phase).
  In the retained snapshots conds 36–39/79/142/267/268… never flip
  on the word alone; conds 31 (bit 2), 271 (bit 4), 381 (bit 3),
  561/578 (bits 0–1) do.

## Simulation flips (layer C, 9 total)

| State | Scan | Variant | Effect |
| --- | --- | --- | --- |
| post-protest-saved | verb-stay (Chani) | b19 toggled 0→255 | selection 392 → **381** |
| chani-follow | verb-stay (Chani) | b19 toggled 255→0 | selection **381 lost** (→ none) |
| chani-follow | verb-stay (Chani) | rand_bits → 0 | selection **381 lost** |
| post-protest-saved, contact-one | verb-come (Leto) | rand_bits → 0 | selection 31 lost |
| protest-shown, contact-restored-map, contact-one | normal (Stilgar) | rand_bits → 0 | selection 271 lost |
| ship-talk1 | normal (Gurney) | rand_bits → 0 | selection **271 → 272** (adjacent lines split only by `w[0x00] & 0x10`) |
| ship-talk1 | normal (Chani) | rand_bits → 0 | selection 271 lost |

No contact-scan, entry/leave, reaction, phase or scene flips in any
retained state. No **gameplay** divergence was observed at 82ec203
(D1/D1b/D2 all pass); the diverged rows below are simulation-proven
selection sensitivity under byte/word histories the two programs
can actually produce, not observed gameplay mismatches.

## Per-condition verdicts

Headlines: `matched` = paired gameplay/observer evidence, same
outcome. `diverged` = first-match selection flips in simulation
under a producible divergent history. `unreachable-with-proof` =
every evaluating scan synchronises the byte (b19 axis), proof by
inventory + start-clear/commit rules. `unexercised` = neither
matched, nor selection-flipping in retained evidence, nor
excluded by proof (predicate-sensitive in some snapshot, or
divergence-capable scan exists). Dual-axis conditions (read both
b19 and `w[0x00]`) take the weaker axis.

| Cond | Reads | Entries (char·list) | Verdict | Basis |
| --- | --- | --- | --- | --- |
| 25 | b19 | Leto·3 | unreachable-with-proof | normal-only; flips 8/8 states as predicate |
| 31 | rng | Leto·5 (verb) | **diverged** | sim verb-come flip ×2 states (bit 2) |
| 36 | rng | Leto/Jessica·7, Thufir/Stilgar·1, Stilgar·7 | unexercised | no flips any state; never observer-evaluated |
| 37 | rng | Jessica/Duncan/Gurney·0 | **matched** | D1b: native eval false @rng 61E1; engine same selection (151) |
| 38 | rng | same | **matched** | D1b, same basis |
| 39 | rng | same | **matched** | D1b, same basis |
| 77 | b19 | Jessica·2 | unreachable-with-proof | normal-only; flips 8/8 |
| 78 | b19 | Jessica·3 | unreachable-with-proof | normal-only |
| 79 | b19+rng | Jessica·3 | unexercised | b19 axis unreachable; rng bit 7 never flips retained (`b[0x08]==0xff` gate) |
| 80 | b19 | Jessica·3 | unreachable-with-proof | normal-only |
| 142 | rng | Thufir·4 | **matched** | D1/D1b: native evals false @5F37/4D28; engine same 208 selection |
| 206 | b19 | Duncan·2 | unreachable-with-proof | normal-only (later-search `0xff` both sides); flips 8/8 |
| 266 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 267 | b19+rng | Gurney/Stilgar/Chani/Harah·3 | unexercised | b19 unreachable; rng bit 3 no retained flips |
| 268 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 269 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 270 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 271 | b19+rng | Gurney/Stilgar/Chani/Harah·3 | **diverged** | sim normal-talk flips ×4 states (bit 4; 271↔272 split) |
| 272 | b19 | Gurney·3 | unreachable-with-proof | normal-only; flips 6/8 |
| 273 | b19 | Gurney/Chani/Harah·3 | unreachable-with-proof | normal-only |
| 274 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 275 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 276 | b19+rng | Gurney·3 | unexercised | b19 unreachable; rng bit 3 no retained flips |
| 277 | b19+rng | Gurney·3 | unexercised | b19 unreachable; rng bit 2 no retained flips |
| 278 | b19 | Gurney·3 | unreachable-with-proof | normal-only |
| 279 | b19 | Gurney/Chani/Harah·3 | unreachable-with-proof | normal-only; flips 2/8 |
| 294 | rng | Stilgar·1 | unexercised | phase `0x2c` gate absent in all snapshots |
| 335 | b19 | Stilgar·3 | unreachable-with-proof | normal-only |
| 336 | b19 | Stilgar·3 | unreachable-with-proof | normal-only |
| 337 | b19 | Stilgar·3 | unreachable-with-proof | normal-only |
| 338 | b19 | Stilgar/Chani/Harah·3 | unreachable-with-proof | normal-only |
| 339 | b19 | Stilgar·3 | unreachable-with-proof | normal-only; flips 1/8 |
| 381 | b19+rng | Chani·3 + Chani·6 (verb-stay) | **diverged** | sim verb-stay flips on b19 (post-protest) and on rng bit 3 (chani-follow); only b19 verb condition |
| 382 | b19 | Chani·3 | unreachable-with-proof | normal-only |
| 383 | b19 | Chani·3 | unreachable-with-proof | normal-only |
| 384 | b19 | Chani·3 | unreachable-with-proof | normal-only |
| 385 | b19 | Chani/Harah·3 | unreachable-with-proof | normal-only; flips 4/8 |
| 386 | b19 | Chani/Harah·3 | unreachable-with-proof | normal-only |
| 387 | b19 | Chani/Harah·3 | unreachable-with-proof | normal-only; flips 1/8 |
| 405 | rng | Harah·2, Harah·6 (verb-stay) | unexercised | phase/pending gates; no retained flips |
| 441 | b19 | smuggler·2 | unreachable-with-proof | normal-only (incl. wrap restart); flips 8/8 |
| 442 | b19 | smuggler·2 | unreachable-with-proof | normal-only |
| 560 | rng | chief·2 (contact) | unexercised | never evaluated retained (first-match stops earlier; occupation gate) |
| 561 | rng | chief·2 | unexercised | predicate true in 2 snapshots but sequencing-unreached in contact sim; never observer-evaluated |
| 578 | rng | chief·2 | unexercised | predicate true in newgame snapshot; pos 91 unreached retained |
| 610 | rng | chief·2 | unexercised | never evaluated retained |
| 611 | rng | chief·2 | unexercised | never evaluated retained |
| 622 | rng | chief·2 | unexercised | never evaluated retained |
| 623 | b19 | chief·2 pos 136 | unexercised | predicate flips 3/8, true in contact-one snapshot; sequencing-unreached in every retained contact (native observer + sim). Priority candidate for a future paired contact run |
| 694 | rng | system·4 | unexercised | `ds:23==3` gate; no retained flips |

Totals (50 unique conditions): matched 4, diverged 3,
unreachable-with-proof 28, unexercised 15.

## Caveats and unobserved scope

- Simulation is said-agnostic and casts verb/normal/scene scans over
  all characters; snapshot troop staging may be stale outside
  contact states. `diverged` therefore means proven
  selection-sensitivity, not a reproduced gameplay mismatch.
- No new original (Spice86/DOSBox-X) run was made; native evidence
  is the retained DES-307/DES-309 observer runs (hashes in JSON).
  Engine paired runs D1/D1b/D2 executed locally (≤300 s timeouts,
  actual runs well under the 180 s/host bound for the continuation
  segments; full logs under `/tmp/des312-runs/`).
- Not exercised here (unchanged from DES-306/307/309): multi-page
  protest; a protest that lets the move proceed; CD/Amiga/SegaCD
  `ds:14`/`ds:19` behaviour (DES-308's DOS rule unverified there);
  CD `2db1` redraw callers, COMM dismissals, vision dream. CD has
  the analogous clear/set pair (`9417`/`a092`) statically, but no
  CD downstream evidence is claimed.
- Found while cross-checking: `scripts/condit_verify.py`
  `Condition.evaluate` indexes `raw_bytes` by the absolute table
  offset and mis-evaluates conditions (666/707 vs native oracle
  before correction; 706/706 comparable after). Not patched here
  (evidence-only scope); flagging for a separate fix — any ledger
  tooling built on that evaluator should be re-checked.
- This run also re-confirms DES-308's route accounting is
  unaffected: no new save-byte differences beyond DS:00-01 were
  produced by D1/D1b/D2 (script PASSes compare selections and the
  saved `ds:19` byte only; full-save parity is not claimed).

## Reproduce

```sh
python3 scripts/des312_downstream_checks.py          # JSON + oracle cross-check (external fixtures)
python3 scripts/check_floppy_duncan_leave_state.py \  # in an 82ec203 tree
  --native-run <retained-native-run> --engine <scummvm> --scenario stop \
  --data <floppy-data> --seed <7cf53eae…/DUNE21S1.SAV> --out <new-dir>
```

## DES-314 addendum (evaluator fix)

The `condit_verify.py` bug flagged above is fixed in this commit:
`Condition.evaluate` now starts at position 0 of the per-condition
slice (was: absolute table offset → False for all 707 conditions).
Fixed evaluator agrees 706/706 comparable with the native 8086 oracle
on the post-protest snapshot (oracle idx = cond + 1; DES-309 probe ids
are cond + 1). Regression: `tests/regression/test_condit_verify_evaluator.py`.
Identical copy-paste bug remains in `scripts/condit_compare.py:98` and
`scripts/condit_outcome_verify.py:115` (out of DES-314 scope): ledger
artifacts built from them (`comparison.json`, floppy 707/707
`verified` in `condition-outcome-ledger-full.json`) must be re-checked
after the same one-line fix; no ledger edits made here.
