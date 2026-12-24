# DOS floppy room people, chiefs and the captain: review evidence

The DES-250 changes list the troops of a place by the original's room
classifier, name the chiefs, move the captain's threat to the other speakers'
menus and keep the page of room rows across some talks. A review of those
changes against the English DOS floppy executable found the defects listed
below, in them or exposed by them. This note records what each correction
rests on. The
rules themselves are described in
[the engine findings](../../third_party/scummvm/engines/dune/FINDINGS.md),
section "Floppy room people: chiefs, forts and the captain".

No statement here covers real-time pacing, a natural campaign, complete
save-state parity or another release. The corrections were made for the DOS
floppy. The DOS CD has the same code for these rules and was given them
afterwards; see "The DOS CD" below. The Amiga and Sega CD keep their earlier
behaviour.

## Evidence classes used

- **Original replay:** the original executable replayed on an emulator from a
  save, with pictures and memory snapshots at scripted checkpoints. The
  fortress save was written by the original from an engine-assisted setup; the
  captain is staged in a copy of it, so that state is constructed.
- **Original routine run by itself:** the people builder `CS:3334`, with its
  classifier `CS:33cb-3499`, and for the chiefs' slots also the lookup
  `CS:768f-7698` and the arrival of a troop `CS:9053`, for a battle's end
  `CS:1f2f`, and for the end of a whole day of fighting and of a wait
  `CS:138b` and `136d`, executed in a CPU emulator on the data segment kept in a save.
  Callees that only draw, stage or set the battle gauge return at once. This
  is not the game: no input, talk or clock is involved. The CD's counterparts
  in `seg000` were run the same way on the CD states (`--release cd`).
- **Original code reading:** a disassembly read without running it.
- **Engine check:** `scripts/check_floppy_room_people.py`, which loads a
  hash-checked save, applies the case's staging patch and walks there with
  ordinary clicks in the fast-capture harness.

## Corrections and what they rest on

| Correction | Original evidence | Engine check |
| --- | --- | --- |
| The first page of room rows returns after a talk with someone standing in the room; a later page stays only after a companion who still follows, and during a battle | Replay captures: the skip byte `ds:2599` is `0x10` during Harah's and Duncan's talks and 0 after them; code `CS:a278` | `page` |
| A chief's orders go to the troop of his own slot | Memory of the fortress replay: slots of room 2 hold troops 1 and 15, room 3 troop 2, and troop 30 after the rally; code `CS:67b1`, `7685`. The click was not replayed | `held-fort-orders`, `held-fort-rally-orders` |
| A captain's or smuggler's record kept in a save lists him once | Routine run by itself on an unmodified village save and on the staged captain state with his record in place; code `CS:33d5-33e1` | `village`, `captain-record` |
| The chiefs' slots last until the room's people are built again: a troop arriving during a talk does not take the chief's orders | Routine run by itself: builder, lookup `768f-7698`, arrival `9053`, builder again, under the talk's and the room's menu; code `CS:315a`, `a323`, `a0e3`, `90c5-90f3`, `1eee-1f12`; clock during a talk: the captain replay's memory. The game was not run for the arrival | `chiefs-period`, `chiefs-arrival`, `chiefs-arrival-closed`, `chiefs-arrival-room` |
| In a battle too the slots last until the room's people are built again. The builds there are the room's drawing (entry, landing, load), an arrival under room 1's rows, a raid that begins around Paul, a rally, the battle's end and the draw at `CS:136d` that ends a whole day of fighting; a talk's close is not one | Routine run by itself: arrival `9053` in room 1 with `ds:2b` set, under the talk's and the room's menu, and the end of a raid `2312-232b` followed by the builder; code `CS:90e4-90f1`, `2318-2328`, `a2d1`, `1f49-1f4e`. The game was not run | `battle-arrival`, `battle-arrival-kept`, `battle-arrival-room`, `battle-raid`, `battle-landing` |
| The end of a battle builds the captain's state with the room's people. It shows in no battle of the game: Paul stands in room 1 there, and no captive does | Routine run by itself: `1f2f` with its recount, then the builder, with Paul in the captain's room and in room 1; code `CS:1f49-1f55`, `346d-348e`, `3417-3423` | `captain-battle-end`, on a state the original cannot make |
| A whole day of fighting ends by building the room's people again, from the first page. The wait verbs end the same way, out in the desert, where no troop is listed | Routine run by itself: `138b` with its periods and drawing left out, one troop marked captured, to the builder's return, and `136d` the same way out in the desert; code `CS:131f-136d`, `139f`, `1f02`, `324e`, `33e4-33eb`. The game was not run | `fight-day` |
| Nine chiefs: the slot counter wraps | Routine run by itself with eight and nine hired troops in one room; code `CS:344e` | `chiefs-eight`, `chiefs-nine` |
| The fifth to the eighth chief have their names wherever one is asked for; a tap on one logged a null pointer | Row ids `CS:3386-33c2`; the builder run by itself on the tapped state lists the eight. Undefined behaviour in the C formatter, not a rule of the original | `chiefs-tap` |
| The fortress Paul is in turning sietch builds the sietch's people and reads its rooms | Routine run by itself: the conversion `CS:7b90-7baf` with Paul in room 3, then the builder; code `CS:7b49`, `1eec-1ef1`. The redraw itself was not run | `fort-turns`, `fort-turns-follower`; `fort-turns-talk` guards the talk that the engine leaves open |
| A battle that begins or ends under a talk builds the people when the talk closes, so the orders stay the speaker's troop's. The original's redraw closes the talk; keeping it open is the engine's choice, as for a fortress turning sietch | Code `CS:1eee-1f12`, `3065`, `315a`, `cd7a`, `9c0a-9c1b`, `a278`. Read, not run | `battle-end-talk`, `battle-raid-talk` |
| Each speaker's threat counts once | Memory of the captain replay: `ds:ee` still `0x0002` after Jessica's talk closed; code `CS:a054`, `a2c5`. The second request was not replayed | `captain-twice` |
| The menu's verb is chosen when the talk opens | Picture of the captain replay after the second helper's success; code `CS:9bb6` called from `9ee7` and `a10c` only. The second click was not replayed | `captain-twice` |
| The place staged before a period's events is staged again after them | Captain replay in which the clock stepped during his talk: pictures and memory (`ds:11db` unchanged, name word 9 `0xd4` then `0xd1`); code floppy `CS:1eaf`, `1ec8`; CD `seg000:1b6c`, `1b85` (read only) | `captain-period` |
| A threat's answer and a refused recruitment leave the speaker's topic | Three replays, the first two from staged saves: the topic cursor `ds:4311` is the same before and after the Fremen's threat (`0xdd0b`), a refused RALLY ME (`0xdd0b`) and a refused WORK FOR ME (`0xdcef`), and the talk goes on from there; code `CS:a078`, `a0b7` | `captain-fremen` (the refusal has no check) |
| The campaign bot finds a captain from the battle room and follows the room's Fremen and chiefs | None needed: harness code. Read, not run; no regression campaign meets a captain | None |

Each engine check fails on the earlier state of the changes and passes after
the correction. `village` also passes on the engine as it was before DES-250.
Of the four chief-slot checks only `chiefs-arrival` fails on the earlier
state; the other three guard the control without an arrival and the two
places where the room is built again. Of the five battle checks
`battle-arrival` and `battle-arrival-kept` fail on the earlier state; the other
three guard builds that an engine keeping its tables in a battle must make.

Each battle case above and `chiefs-tap` has a `cd-` twin on a constructed CD
save. Of those only `cd-fight-day` fails without the whole-day build on the CD;
the others guard rules the CD already had when they were written.

## The original's routine on states of the engine

A temporary build of this branch saved its state each time it listed the rows
of a room, over the regression checks that visit rooms, the cases above and
campaign seeds 1 to 6 on both DOS releases. `CS:3334` was then run on each floppy state, and the
people it lists were compared with the rows of the engine. The state-saving
build is not part of the branch.

- Of 6,859 distinct floppy states with a room menu, 6,857 agree, in the rows
  and in their order.
- The other two are no differences in the rule. In one the COMM message list
  was open, whose rows are senders. In the other the option
  `dune_fix_leto_loop` was on, which removes Leto on purpose.
- The engine leaves the records of travelling companions behind. In 6,764 of
  the states they were first moved to Paul and marked as travelling, as the
  original keeps them.

The states come from the engine. This tests which people a state lists, not
whether play in the original would reach that state.

## The DOS CD

The CD's addresses, the numbers that differ, what was run and what was
only read are in the engine findings, "The DOS CD has the same room rules".
None of it was replayed in the CD program. The CD routines for the chiefs'
lookup, the arrival of a troop, a raid, a battle's end, a fortress turning
sietch, a whole day of fighting and the redraw of a wait were run by
themselves on the states of the floppy's cases. The original's CD builder
(`seg000:3090`), run on 11,481 CD states of an engine that classifies anew at
every draw, lists the same rows as the engine on all of them; before the
change it listed other people in 165 of 5,782.

## Reproduce

The saves, the original's code segment and the emulator package stay local.

```sh
python3 scripts/check_floppy_room_people.py CASE \
  --engine PATH_TO_ENGINE --game-data PATH_TO_FLOPPY_DATA \
  --saves FOLDER_WITH_DUNE21S1_SAV --out NEW_OUTPUT_DIRECTORY

python3 scripts/check_floppy_room_people_original.py \
  --floppy-code PATH_TO_FLOPPY_CODE_SEGMENT --fort-save PATH_TO_FORTRESS_SAVE \
  --village-save PATH_TO_VILLAGE_SAVE --unicorn-dir PATH_TO_UNICORN_PACKAGE

python3 scripts/check_floppy_room_people_original.py --release cd \
  --cd-program PATH_TO_DNCDPRG_EXE --cd-start PATH_TO_CD_ENGINE_START_SAVE \
  --fort-save PATH_TO_FORTRESS_SAVE --village-save PATH_TO_VILLAGE_SAVE \
  --unicorn-dir PATH_TO_UNICORN_PACKAGE
```

`CASE` is one of `prospector`, `held-fort`, `held-fort-rally`,
`held-fort-orders`, `held-fort-rally-orders`, `captain`, `captain-record`,
`captain-twice`, `captain-period`, `captain-fremen`, `chiefs-eight`,
`chiefs-nine`, `chiefs-tap`, `chiefs-period`, `chiefs-arrival`, `chiefs-arrival-closed`,
`chiefs-arrival-room`, `battle-arrival`, `battle-arrival-kept`,
`battle-arrival-room`, `battle-raid`, `battle-landing`, `captain-battle-end`,
`fight-day`, `battle-end-talk`, `battle-raid-talk`,
`page`, `village`, `fort-turns`, `fort-turns-talk` and
`fort-turns-follower`. The `cd-*` cases also need `--cd-start`, a
`DUNE37S1.SAV` the CD engine wrote at a game's start, and the CD data as
`--game-data`. The
fortress save has SHA-256
`a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447`, the
village save `5655720ddeedaaaf1f74673e6dc3265853e307222ebc5770e61ba0dd87f51004`
and the code segment
`bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba`.

## Not established

- Any CD behaviour as a replay of the CD program. The CD rules rest on its
  code, on its builder run by itself and on engine runs.
- A natural beaten captain, a sietch or palace holding troops under the
  classifier, and nine hired troops brought into one room by play.
- The arrival of a troop during a talk or in an open room was not played in
  the original. A troop lost or captured while Paul stays in a room keeps its
  chief listed, by the code of both, only over single periods and MASSIVE
  ATTACK, with no check; a whole day of fighting draws the room at its end
  (`CS:136d`). The close of a talk in a battle (`CS:a2d1`) was read, not run.
- After a talk in a battle, a click in the view outside the rows draws the
  room again in the original (`CS:9efb-9f22 -> 3065`), which builds its
  people; the engine does not. Read, not run; open.
- The engine's blank compass takes clicks during a battle, so Paul can leave
  room 1 there, which the original does not allow. Not changed here.
- A period of the clock that ends while a later page of room rows shows keeps
  the page unless the original builds its rows again (engine findings, "The
  page of rows over a period and over a menu"). The code was read; the original
  was not replayed for it.
- The room entry scan stages a troop for every chief where the floppy stages
  one for the Fremen only (`CS:a1a5-a1b0`), and a travelling companion's
  record does not move with Paul. Both predate these changes.
