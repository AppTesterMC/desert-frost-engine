# Atomic fetch planning

At final-attack preparation, the engine bot reserves available atomics for
eligible larger troops before equipping other troops. Generic pickup may still
take unreserved atomics and other equipment. Reservations are reconsidered if a
troop is captured, its destination changes, the place becomes unsafe, its
coordinates do not change, or the stock no longer covers the claims. Stock is
reconciled before same-period arrivals, with larger troops favored when stock
shrinks. Failed destinations have a 16-planning-period cooldown. Likewise,
16 periods without observed coordinate movement is a bot heuristic for a
stalled fetcher, not an original-game rule or proof that a troop cannot move.
For floppy-format editions, known speech and illness pause flags `0x430`
reset the no-movement counter while a troop is paused; other invalid or unsafe
destination checks still apply.
The enclosing plan has an existing 96-period bound; successful recovery is not
guaranteed.

A carrier outside palace-adjacent locations tries friendly, non-battle
locations 2–4. A refused return is logged as a retry rather than a successful
march, with retries every four planning periods. The bot rediscovers an eligible
carrier after capture and release. The prospector has a special destination
queue: its effective queue head overrides an ordinary move-order destination.
The bot inspects this queue without replacing it. It orders a return only when
the effective destination is an eligible palace-adjacent location; otherwise it
leaves the queue intact and retries. An empty or different queue may leave that
atomic unavailable for the final attack. The engine allows and has given the
prospector atomics in an observed bot run; whether the floppy original allows
this remains unverified.

Moving atomic carriers are observed using their current order destination,
which is not their physical position. The planner enrolls carriers already
moving as well as those dispatched during planning. If an order destination
becomes unsafe or a carrier has 16 unpaused periods without coordinate
movement, the bot tries a different friendly, non-battle location 2–4 using
the normal move-order API. Order attempts have a four-period cooldown. Both
numbers are bot heuristics, not original-game rules; a redirect does not prove
travel will resume. If only the existing destination is safe, the bot keeps
that order and reports a retry instead of presenting a repeated no-op order as
recovery. Moving prospectors retain their destination queues and are redirected
only when the effective queue head is itself an eligible different target.

## Evidence and limits

The retained seed-1 engine checkpoint was captured during an assisted floppy
campaign, SHA-256
`1b0fda0faf29f97046d11ea40d84afe9e52bf9cbc08282aedfadd3a77f7e8e85`.
Private replay probes restore its engine state and execute the real bot
allocation loop, but skip earlier setup and do not restore unsaved RNG. The
fault cases are deliberately staged and are not natural campaign observations
or native-original comparisons.

The staged checks cover the captured reservation race; surplus atomics and
other equipment; captured, stale, and stalled fetchers; replanning to another
place; stock shrinking when multiple fetchers arrive; refused returns, later
recovery, alternate destinations and capture/release. Additional staged
prospector cases cover empty, non-palace and safe palace-adjacent queue heads.
The old probe sent a prospecting troop to queue place 10 while logging place 2;
the new control leaves that queue intact and reports a retry. The safe queue
control actually moves to and logs place 4. These checks do not establish
behavior for every possible queue, travel delay, world event, or edition.

Additional synthetic controls for build #000121 freeze a carrier after
dispatch, make its destination unsafe, retain only the original safe
destination, and stage carriers that are already moving or captured and then
released. A separate control retains pause bit `0x400` for 20 periods before
clearing it; the troop then resumes travel in that test. Sole-fetcher tests
show a coordinate freeze releasing its reservation while leaving it moving,
followed by pickup after the staged freeze is removed; a known-pause control
retains the reservation. These tests deliberately alter state and do not
establish that a natural stall recovers or that a native game matches them.
The engine binary tested by these controls had SHA-256
`a03e1e2615e2e2a319367f6049ee8ae7480cfcb8e7b652a89cf3e65996f25697`.
The corresponding `speedrun.cpp` source SHA-256 was
`5e52d49f84963c9d3c672cc2132afcf34d7b00aca7866b5fe6326a2cf5035078`.

The engine bot's floppy seed-1 runs with builds #000119 and #000120 reached
their scripted Emperor's throne-room ending on day 102 and exited successfully.
Build #000120's SHA-256 was
`1a7c6970cbeed527eeaed1927e85a972ab4b7c90f69b86e87911b358dd1a93f3`.
Its run configuration SHA-256 was
`ef12468a4be80fc995d27afb8415bde89c94f5fe464f42f33eceb2e60dace388`,
and the completed game log SHA-256 was
`ba6229d9087abc85402adfccc1f8c11d635fbcd5f7c48f9ba176f547594a486f`.
The bot used assisted room entry and battle save/reload: this is not an
uninterrupted campaign or original-game parity evidence. A separate CD seed-1
run on the same #000120 binary reached the bot's throne-room ending on day 97
and exited successfully; it also used assisted room entry and save/reload.
Its configuration SHA-256 was
`a8d7629d8333611cc5eff0a0d948f76b8329781c7260a961363168babee25d82`, and its
game-log SHA-256 was
`5723b1ad0b573734dcd6075f5546fda39e5bad35a7b8e4fca8ee57b1d029e470`.
The floppy seed-1 run with #000121 also exited successfully at the scripted
throne-room ending on day 102 09:00. Its configuration SHA-256 was
`2fde11b2f985455eabcf8e39a7e3ce91575408e29900d3260d02a0bbea889aaf`;
its game-log SHA-256 matched the #000120 floppy log above. It used the same
assisted room entry and battle save/reload; the synthetic watchdog scenarios
remain separate from the full run. The #000121 CD seed-1 run also exited
successfully at the scripted throne-room ending on day 97 03:00. Its
configuration SHA-256 was
`185508780289d8e185ac167a3dab2978505effa117f6ec207262d05af35a910f`, and its
game-log SHA-256 matched the #000120 CD log above. Independent evidence checks
reported zero direct order fallbacks for both #000121 runs; both remain
assisted runs interrupted by battle save/reload.
No Amiga or other-edition full campaign has been established by these checks.
Later build results should be recorded with their actual binary hashes and
logs rather than inferred from these runs.

The local evidence directories are `.local/atomics-capture-probe-20261221`,
`.local/atomics-prospector-red-check-000119`,
`.local/atomics-prospector-green-check-000120`,
`.local/atomics-suite-fixed-000120`,
`.local/atomics-watchdog-suite-v2-000121`,
`.local/atomics-final-bot-seed1-qgk_yicq`,
`.local/atomics-final120-bot-seed1-fnka2uip`,
`.local/atomics-final121-bot-seed1-st25tz36`,
`.local/atomics-cd-watchdog-seed1-496xjs_m`, and
`.local/atomics-cd-final-seed1-8qtdgoa8`. These local artifacts and the game data
are not included in the repository. The replay builder and check scripts in
`scripts/build_speedrun_atomics_replay.py` and
`scripts/check_speedrun_atomics_*.py` require a matching local SDL build and
captured checkpoint; they validate the checkpoint and private binary hashes.
