# DOS floppy shipment and illness regression

The floppy's original shipment gate checks the agreed amount, Duncan's
presence and room 8. Its `ds:1156` is the Fremen illness deadline; unlike the
CD latch, accepting or sending a shipment must not overwrite it. A restored
floppy implementation checks shipments only on an explicit movement into a
room. Other editions keep their existing gate.

## Evidence and limits

- The pre-fix engine sent the staged in-COMM offer on a redraw. The fixed
  candidate waits until the player leaves and returns, then sends 540 kg once.
  The original reference and engine use the same staged input save and script;
  the original save differs from a natural save by Duncan's room byte. The
  native checkpoints record room, stock and spent amounts. Input release and
  hidden RNG timing are not established equal.
- A separate paired chapter-22 replay shipped 540 kg once and retained the
  original `0xffff` illness deadline. The comparison checks the deadline,
  stock, agreement and spent fields; other saved bytes differ, including clock
  and RNG. It does not establish full save parity.
- A staged direct-world probe compared 20 gate combinations for each of the
  floppy and CD against original DOS instructions. For an illness deadline of
  9, the original and fixed floppy world code preserve that value through
  acceptance and debit, start no sickness on day 8 and start sickness on day
  9. CD latch checks match separately. This constructed CPU/world comparison
  is not an uninterrupted campaign.
- A controlled bot-helper probe injects the original pre-shipment in-COMM RAM
  checkpoint. It moves to the walkway and returns, shipping 540 kg once. It
  invokes the room helpers directly; it does not execute the complete bot
  caller, start from an engine-produced save or prove natural campaign parity.
- A separate seed-1 full floppy bot smoke test ran for its 180-second bound and
  logged three nonzero shipments. It timed out before campaign completion; the
  observed shipments used assisted hall-to-COMM movement and did not exercise
  the staged in-COMM bot branch.
- Loading one original post-shipment COMM save into the original and candidate
  caused no extra shipment. Both games blocked the two scripted departures
  while Duncan waited for the Emperor. These observations do not test a
  successful second physical re-entry or every load-to-COMM state. A search of
  454 retained native-labelled saves found no matching outside-COMM state
  with Duncan inside and the agreement still nonzero.
- A separate constructed save copied the original's pre-shipment COMM
  checkpoint into both hosts. After direct load and waiting, neither shipped;
  room, stock, agreement, spent spice, illness date and game time matched in
  the two menu saves. Their complete saved blocks differed in six bytes.
  `scripts/check_floppy_comm_load_pair.py` checks this retained pair. The
  input is constructed, host input timing and runtime RNG are not matched,
  and native save freshness is inferred from the changed slot and completed
  script, not a DOS file-write trace. This is one load state, not all loads.
- In that constructed load case, the original retained speaker mask 8 and
  bargaining count 1 while the globe was open, then cleared both when exiting
  the flat map to COMM. The engine used to retain both in its next menu save.
  The original trace reached floppy CS:306e and CS:384f; the non-battle path
  clears the speaker at 30bd and the bargaining count at 3858. The engine's
  floppy non-battle EXIT MAPS path now clears both at that return. The focused
  `scripts/check_floppy_comm_return_state.py` failed on the earlier engine and
  passed after the change; the candidate produced no shipment on the redraw.
  Four other saved-block bytes still differ, including unsynchronized RNG.
  This is one constructed input and room, not proof for every map exit, load,
  battle, other edition, or complete saved state.

## Agreed shipment larger than stock

In a staged floppy comparison, the original's `CS:2836` subtracts the agreed
16-bit quantity from stock and adds the same quantity to today's expenditure,
even when the quantity exceeds stock. Commit `5653e56` reproduced that
arithmetic in the engine. A later staged replay found an engine path that could
invoke it a second time and wrap stock. The current engine deliberately clamps
the shipped amount to available stock and logs the mismatch, including for
old or externally modified saves. This is a protective divergence for
short-stock calls; native behavior in that state remains as measured below.

With an agreed amount of 54, demand of 435 and prior expenditure of 7, the
original and the `5653e56` floppy engine gave the following values. Quantities in
this table are raw game units, each representing 10 kg.

| Starting stock | Ending stock | Today's expenditure | Fulfilment byte |
| --- | --- | --- | --- |
| 0 | 65482 | 61 | 15 |
| 20 | 65502 | 61 | 15 |
| 54 | 0 | 61 | 15 |
| 125 | 71 | 61 | 15 |

The original was executed from `CS:2878` to `CS:28C5`, with the unrelated
character-settle call stubbed and the previous-short flag cleared. The engine
probe uses a modified copy of the same captured memory and suppresses that
character side effect. The original and engine snapshots do not establish
equivalent unsaved runtime context. A synthetic CD engine control produced the
same outputs before and after the change; it used the floppy memory snapshot
and is not a comparison with the original CD.

The original can retain a nonzero agreement after a completed shipment, but
the retained re-entry attempt was blocked by dialogue. Whether an original
player can naturally reduce stock between agreeing and entering COMM remains
unverified. Do not treat the engine's protective clamp as native parity.
The comparison covers only stock, expenditure and fulfilment; it does not prove
the rest of the shipment, RNG, dialogue or an uninterrupted campaign. Probe
build manifests bind the available fixture and binary hashes, but the output
files were not independently attested at launch. No condition ledger row is
promoted by these controls.

## Indoor worm escape and stock safeguard

An independent staged floppy save and normal engine clicks reproduced a
second shipment after an unintended worm journey from the COMM map. On the
affected build both shipments were 10,780 kg and the resulting saved stock was
raw `0xfbe8` (64,488); an earlier clamping build shipped the 300 kg remaining
and saved zero. The initial save was patched, and the original game was not run
through this complete route.

In the original DOS floppy code at `CS:6d5c` and DOS CD code at `CS:5fbc`,
the map destination branch compares `DS:08` with `0xff`; the worm choice
branch is reached for the desert and then tests the earlier worm-riding flag
at `DS:0a`. The examined floppy code-segment SHA-256 is
`bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba`;
the CD executable SHA-256 is
`5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9`.
An isolated native-instruction check exercised desert with and without the
worm flag and two indoor states in both releases; the unrelated parked
ornithopter query was stubbed. This is not an original end-to-end route test.
The DOS engine's normal destination popup now requires that desert state;
ongoing worm-ride destination selection is separate. Amiga and Sega CD retain
their earlier popup behavior pending native checks. The independent stock
guard applies when a shipment exceeds available stock, including imported
saves; it does not by itself prove every route that could repeat a shipment
has been blocked.

The regression runner takes the privately retained staged save and copies it
into a new directory; it checks the first shipment, the blocked COMM exit and
the attempted indoor worm selection, then saves and checks that one shipment
left zero stock. The separate desert control offered and started worm travel.
The focused indoor control failed on the prior build and passed on the fixed
build. The corrected save replay, desert replay and normal staged COMM
re-entry evidence are retained respectively under
`.local/shipment-map-save-green-final-20261223/`,
`.local/shipment-desert-green-final-20261223/`, and
`.local/shipment-reentry-guard-20261223/`. These are engine runs from staged
inputs, not native end-to-end comparisons.

```sh
python3 scripts/check_floppy_shipment_map_escape.py \
  --engine PATH_TO_ENGINE --game-data PATH_TO_FLOPPY_DATA \
  --seed PATH_TO_STAGED_SAVE --out NEW_OUTPUT_DIRECTORY

python3 scripts/check_floppy_shipment_map_escape.py \
  --engine PATH_TO_ENGINE --game-data PATH_TO_FLOPPY_DATA \
  --seed PATH_TO_STAGED_SAVE --scenario desert --out NEW_OUTPUT_DIRECTORY

python3 scripts/check_dos_worm_popup_original.py \
  --floppy-code PATH_TO_FLOPPY_CODE_SEGMENT --cd-exe PATH_TO_DOS_CD_EXE \
  --unicorn-dir PATH_TO_UNICORN_PACKAGE

python3 scripts/check_floppy_shipment_guard.py \
  --floppy-output PATH_TO_FLOPPY_PROBE_OUTPUT --floppy-log PATH_TO_FLOPPY_PROBE_LOG \
  --cd-baseline PATH_TO_BASELINE_CD_OUTPUT --cd-output PATH_TO_CANDIDATE_CD_OUTPUT
```

The `scripts/check_floppy_shipment_guard.py` verifier checks probe output for
four staged stock levels and a synthetic CD control. Build the probe using
`scripts/build_shipment_world_probe.py` with fixture
`tests/regression/floppy-shipment-shortage-probe.inc`; its original checkpoint
and game data are local-only. The floppy cases produced ending stock 0, 0, 0,
and 71 for starting stocks 0, 20, 54, and 125 respectively, with agreement 54;
the guard logged both short cases. The synthetic CD output matched the earlier
engine output. The private evidence is retained under
`.local/shipment-guard-probe-20261223/`. The older
`check_floppy_shipment_shortage.py` documents the historical `5653e56`
comparison and intentionally expects the now-removed underflow behavior; use
that revision to reproduce that historical test. These checks do not establish a complete natural
campaign, full save-state parity, or original CD shipment arithmetic.

The private outputs and builds are retained under
`.local/shortage-world-baseline-v2-20261223/` and
`.local/shortage-world-candidate-20261223/`. The verifier needs separately
supplied original code and memory, the two probe binaries and manifests, their
floppy and CD output files, the candidate archive and separately compiled story
object, and Unicorn. The independently recompiled object matched the
candidate archive's `story.o` byte-for-byte; the local post-run manifest binds
the retained files but was written after execution. Run
`python3 scripts/check_floppy_shipment_shortage.py --help` for the required
paths. It checks the candidate story source, object and fixture; the local
manifests are not tamper-proof or launch-time attestations.

## Reproducing the checks

The checks require user-supplied original game data and original reference
captures. They do not redistribute those files. Supply the original reference
directories and an SDL executable built from the candidate source:

```sh
python3 scripts/check_floppy_shipment_reentry.py --engine "$ENGINE" --game-data "$FLOPPY_DATA" --native-reference "$COMM_REFERENCE" --out-root "$RESULTS"
python3 scripts/check_floppy_shipment_deadline_pair.py --seed "$CH22_SEED" --native-run "$CH22_NATIVE" --engine-run "$CH22_ENGINE"
```

Build the private world probe only while the SDL build root is idle:

```sh
python3 scripts/build_shipment_world_probe.py --build-root "$SDL_ROOT" --out-dir "$PROBE_DIR"
```

The builder records hashes of the staged source, library, engine, fixture and
instrumented executable. Run that executable once with floppy data and once
with CD data, each time setting `DUNE_SHIPMENT_PROBE_DS` to the same original
RAM checkpoint and `DUNE_SHIPMENT_PROBE_OUT` to a separate text output. Skip
the intros. Compare both outputs with the supplied original instruction streams
and Unicorn using `scripts/check_shipment_world_probe.py --help`. The staged
bot probe uses the same builder with
`--fixture tests/regression/shipment-bot-comm-probe.inc` and is checked with
`scripts/check_shipment_bot_comm_probe.py --help`.

The current local evidence includes the private probe manifests and outputs,
paired re-entry captures, the completed chapter-22 candidate replay, and the
bounded bot log. These retain executable and input hashes; they are not a
claim of exhaustive condition or edition coverage.

## Duncan's blocked departure and the spoken-line flag

From a retained original save after a shipment, identical player inputs made
Duncan's condition-208 protest interrupt two attempts to leave COMM in both
the original floppy and the engine. The original saved `ds:19` as 0; engine
`5e9c9ae` saved 255. An original-instruction observer separately recorded the
protest committing the line and then a normal-talk initializer clearing that
byte before the next input. The original also retained Duncan's speaker mask,
which the tested engine did not; that separate discrepancy is not checked by
the test below.

An isolated experimental engine started the normal conversation immediately
after the blocked departure. It saved the flag as 0, and a separate next-click
replay selected the same condition-151 response and saved 255 in both games.
Engine-only new-game Leto departure checks passed for floppy and CD. The probe
is **not integrated**: the room-leave code is being changed separately, and
other speakers, multi-page lines, original CD behavior and full save parity
remain unverified. Timing and random state were not synchronized.

With the retained original observer capture, original starting save and game
data supplied separately, reproduce the saved-flag check with a new output
directory:

```sh
python3 scripts/check_floppy_duncan_leave_state.py \
  --native-run /path/to/retained-original-run --engine /path/to/scummvm \
  --data /path/to/floppy-data --seed /path/to/original/DUNE21S1.SAV \
  --out /path/to/new-output
```

The check is expected to **fail on `5e9c9ae`**. It compares the two observed
condition-208 selections and the saved `ds:19` value; it is not part of the
default suite while the production discrepancy remains open.

For the separate continuation that advances to Duncan's next line, use
`--scenario next` and supply that scenario's retained original observer run
and a different new output directory. That check compares condition 151 and
the later saved flag as well as the initial protest.

A second original-versus-engine check starts a new game and attempts to leave
Leto. Both select condition 28, action 2; after stopping the talk and saving,
the original retains `ds:19 = 0`, the earlier engine retains 255 and the
private probe retains 0. The original clock was 3 and the engine clock was 2;
this comparison does not establish timing or full-save parity. The original
observer capture and initial save-slot directory are local external fixtures:

```sh
python3 scripts/check_floppy_leto_leave_state.py \
  --native-run /path/to/retained-original-run --engine /path/to/scummvm \
  --data /path/to/floppy-data --seed-dir /path/to/initial-save-slots \
  --out /path/to/new-output
```

The saved slots establish the initial save-menu context; the scripted play
starts a new game rather than loading them. This standalone check also fails
on `5e9c9ae` and does not establish behavior for multi-page lines or other
editions.
