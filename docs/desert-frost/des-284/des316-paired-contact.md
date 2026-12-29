# DES-316 — Paired contact run for cond623 and simulation-diverged 31/271/381

Evidence only. No ledger upgrades, no engine patch. DES-290 stays open.
Base: `origin/main` `82ec203` (PR#1 merged DES-308 `1199eed` + DES-309
`431fb1b`). Machine-readable evidence: `des316-paired.json` (same folder),
produced by `scripts/des316_paired_evidence.py` from the retained run logs.

## Question

From DES-312 (`des312-downstream.json`): cond623 (chief contact, list2
pos136) was predicate-sensitive but sequencing-unreached in every retained
contact (native observer evaluated only ids 489–519), and conds 31
(verb-come Leto, rng bit2), 271 (normal talk bit4, incl. 271↔272 split),
381 (Chani verb-stay) were simulation-diverged — selection sensitivity
proven in simulation, no gameplay divergence observed at 82ec203. This
task reaches those evaluations/selections in bounded paired gameplay:
original (Spice86 observer, DSEVAL/DSBRANCH) vs current engine, identical
input SHA per continuation, ≤180 s/host.

## Method

- **Engine**: DES-309-branch build `bb6fbd1b…` (dune code identical to
  82ec203, per DES-312). The retained binary no longer gets a dummy-video
  renderer under the current Homebrew sdl2-compat symlink
  (`SDL_BlitSurface failed` / renderer errors); runs used a copy relinked
  to Cellar SDL2 2.32.10 (`install_name_tool -change` + codesign, the repo
  script's own fix), sha256 recorded per run. Code bytes unchanged.
- **Seeds**: contact/chani pairs start from the DES-309-route save pair
  (native `3d8da860…` / engine `7cf53eae…`); unpacked saves differ in
  exactly 2 bytes (DS:00-01 rand_bits word). Leto pair starts from a new
  game on both hosts. Ship pair uses one identical seed file on both
  hosts (`b3d79d41…`, chapter-17 route start).
- **Continuations** (identical `input.script` SHA both hosts; native runs
  prepend the standard new-game prelude, engine boots via
  `dune_floppy_start=99`): `contact` 5e86b483… (load → map contact →
  14× ASK FOR MORE INFORMATION), `leto` f181eeb8… (throne talk → 3× verb
  row), `chani` 8af10941… (load → room page2 → talk Chani → verb rows),
  `ship` 13a7b15b… (chapter-17 route to talk1 checkpoint + STOP/re-talk
  suffix). Actuals: contact 59.2 s / 60.5 s, leto 18.2 s / 14.6 s,
  chani 37.9 s / 36.8 s, ship 69.4 s / 71.0 s (native/engine).
- Engine-side evaluations are inferred from first-match walk-through
  (Dialogue entry offsets + said state from prior selections in the same
  run); the engine logs selections, not evaluations. Native-side
  evaluations are explicit (DSEVAL + DSBRANCH dx/ip).

## Contact-deep walk (cond623 + chief rng conditions)

Native and engine selections per ASK click (identical until click 26):

| Click | Native | Engine |
| --- | --- | --- |
| contact | 492 | 492 |
| ask-02 | 519 | 519 |
| ask-03 | 530 | 530 |
| ask-04 | 559 | 559 |
| ask-05 | **579** | **624** |
| ask-06 | 624 | 519 (cycle restarts) |
| ask-07… | 519, 530, 559, 579, 624 … | 530, 559, 624 … |

Native evaluations in the walk: conds 560/561/578 false (dx=0000) at
clicks 26/41/56 (rng 65CC/A498/4537); conds 610/611/622/**623** false
(dx=0000) at clicks 29/44/56 (rng 293D/76A9/4537); cond624 selected true
at each of those clicks. Engine walk-through passes the same entries
(560/561/578 before its click-26 selection of 624; 610/611/622/623 in
each later cycle) and never selects any of them. **cond623 reached and
evaluated on both sides: false/false, cond624 selected both sides —
matched.** Same for 560/561/578/610/611/622 in this context (561 is
snapshot-true in contact-one per DES-312, but false at walk-eval time on
both sides once troop-report actions have run).

**Divergence found (not a DES-316 target): cond579.** Native selects
cond579 (sentence 307) at walk clicks 26 and 41 (dx=FFFF), false at
click 56; engine evaluates it false at every equivalent walk, selecting
624 one click earlier and shifting the whole cycle (native 5-cycle
519/530/559/579/624 vs engine 4-cycle 519/530/559/624). All selections
before 579 match. 579 reads neither b19 nor the rand_bits word (DES-312
inventory); its operands are troop-staging bytes at scan time, which
checkpoint DS dumps do not capture (staging is transient; dumps are
post-scan). Mechanism unidentified here — reported for a fix task.

## Leto verb-come (cond31)

Three verb-row clicks in the throne-room Leto talk (list5 scan each):

| Click | Native | Engine |
| --- | --- | --- |
| verb1 | cond31 dx=0000 → cond32 s34 | cond32 s34 |
| verb2 | cond31 dx=0000 → cond32 s34 (dx=0004, taken) | cond1 s36 |
| verb3 | cond31 dx=0000, cond32 dx=0000 → cond1 s36 | cond1 s36 |

cond31 evaluated false on both sides at all three scans (native explicit
×3, rng 956F/4445/407B; engine walk-through entry 414 passed ×3):
**matched**. Note the native observer word has bit2 set at verb1/verb2
while cond31 is still false there, so the observer-sampled word is not
the ds:00 word the condition reads (or b[0x1b] state differs from the
snapshot model) — outcome evidence only, no operand claim.

**Divergence found (not a DES-316 target): cond32 at verb2.** cond32 is
`(b[0x1b] & 3) == 3`. Both sides select it at verb1; native re-selects it
at verb2, engine advances to cond1. Engine `companionVerb` increments
b[0x1b] after `presentVerb` (scene.cpp at 82ec203 code), so engine
b[0x1b] at the verb2 scan is verb1's value +1 (out of the ==3 class
unless it wrapped through 4 values). Reported for a fix task.

## Chani talk + verb-stay (cond381, cond271 normal context)

Post-protest room pair; selections identical at every click:
372 (talk1), 382 (talk2), talk ends (talk3), 386 (restarted search),
393 (verb-stay list6). Native evaluations: cond381 false in both normal
searches and in the verb-stay scan; cond271 false in both normal
searches. Engine walk-through agrees (cond271/381 entries passed;
386/393 selected). **cond381 matched (evaluated false/false in normal
and verb-stay scans, never selected). cond271 matched in this Chani
normal-talk context (evaluated false/false).**

## Ship Gurney re-talk (cond271 selection context) — still-unreached

DES-312 simulation predicted cond271 first-match on a fresh Gurney
search from the talk1 snapshot (bit4 decides 271 vs 272). Gameplay
attempt: replay the retained chapter-17 route (identical seed + script
to talk1 checkpoint) then STOP TALKING + re-talk Gurney. The attempt
broke before the suffix on both hosts: our runs selected cond426 at the
demand segment (retained Dec capture: cond421) and then diverged —
native produced no further selections (clicks during COMM animation
timing; first native attempt also crashed the observer host at the
demand click, unhandled interrupt 0xF at 40272 ms, clean retry
completed 45/45 steps), engine reached the hall with different persons
(Jessica row; hall clicks talked to Jessica). Retained paired Dec route
evidence (same seed/script): both sides select 170/173/176/183 in the
Gurney conversation, then argument lines 185/189/190/193 divert the
walk into the bargain menu; cond271/272 are never evaluated (search
offset never reaches the list3 pos5 entries, and b19=ff after the first
commit blocks 271 anyway). A fresh re-talk is the only sequencing path
the simulation supports, and it was not reached in bounded paired
gameplay here. **cond271 ship/Gurney selection context: still-unreached
with sequencing proof attempt** (above + retained-capture walk ranges).

## Per-condition verdicts

| Cond | Verdict | Basis |
| --- | --- | --- |
| 623 | matched | evaluated false/false in contact walk ×3 cycles; 624 selected both |
| 560 | matched | evaluated false/false ×3 |
| 561 | matched | evaluated false/false ×3 (walk-evolved state) |
| 578 | matched | evaluated false/false ×3 |
| 610 | matched | evaluated false/false ×3 |
| 611 | matched | evaluated false/false ×3 |
| 622 | matched | evaluated false/false ×3 |
| 31 | matched | verb-come scans ×3 false/false, never selected |
| 271 | matched (Chani context) / still-unreached (ship Gurney) | false/false normal Chani; ship re-talk unreached, proof attempt above |
| 381 | matched | normal ×2 + verb-stay false/false, never selected |
| 579 | **diverged** (found in passing) | native selects ×2, engine never; cycle shift |
| 32 | **diverged** (found in passing, verb2 only) | native re-selects, engine advances |

No condition/ledger upgrades. DES-290 stays open; the two divergences
above are reported for fix tasks (579 troop-staging operands; 32/verb2
b[0x1b] sequencing), not patched here.

## Caveats

- Engine evaluations are walk-through inferences, not direct logs.
- Native observer `rng=` is hook-sampled at scan time and demonstrably
  is not always the ds:00 word the predicate reads (cond31/bit2 above);
  verdicts rest on branch outcomes + selections, not operand reconstruction.
- Checkpoint DS dumps are post-scan states; troop/speaker staging during
  scans is transient and not captured — do not reuse snapshot operand
  values to explain 579/623 eval outcomes.
- Ship route is timing-fragile (COMM animation vs fixed script waits;
  observer ips differences vs the retained capture). First native ship
  attempt crashed the host (interrupt 0xF); retry was clean. Ship
  verdict is still-unreached, not matched/diverged.
- Contact/chani seeds differ only in DS:00-01 by construction (route
  pair); leto is new-game both sides; ship seed identical both sides.
  RNG/timing otherwise unsynchronised, as in DES-312 paired runs.

## Reproduce

```sh
python3 /tmp/des316/run_paired.py contact   # or leto | chani | ship
python3 scripts/des316_paired_evidence.py   # JSON from retained logs
```

Run logs, frames and checkpoint dumps retained under `/tmp/des316/runs/`
(hashes in `des316-paired.json`); exploratory UI-mapping run under
`/tmp/des316/e1`, `/tmp/des316/e2`.
