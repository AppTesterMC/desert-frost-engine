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
even when the quantity exceeds stock. The previous engine clamped the amount
to the available stock before computing expenditure and fulfilment. The DOS
floppy implementation now retains the original wraparound arithmetic; other
editions keep their previous behavior pending their own native comparisons.

With an agreed amount of 54, demand of 435 and prior expenditure of 7, the
original and updated floppy engine agree on the following values. Quantities in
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
the retained re-entry attempt was blocked by dialogue. Whether a player can
naturally reduce stock between agreeing and entering COMM remains unverified.
The comparison covers only stock, expenditure and fulfilment; it does not prove
the rest of the shipment, RNG, dialogue or an uninterrupted campaign. Probe
build manifests bind the available fixture and binary hashes, but the output
files were not independently attested at launch. No condition ledger row is
promoted by these controls.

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
