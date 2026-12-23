# Saboteur fixture controls

The engine-only `saboteurs` setup checks an artificial sequence of sabotage,
repair, a hunt, and repeated worm encounters. In the baseline floppy run,
the fixture read at most six troop lines, stopping before the repair message.
It then advanced through a 20-day no-sabotage period and a worm phase; both
test miners reached motivation 4 and stopped working shortly after the worm
phase began. The resulting worm counts were `1, 0, 1, 0, 0` for passing,
men lost, damaged harvester, swallowed harvester, and orni warning.

The staged floppy setup now reads two additional lines after repair and sets
the two worm-phase test miners' motivation to 100. This keeps the probe's
miners working long enough to test the events; it does not change ordinary
gameplay motivation or worm rules. The same seed then produced counts
`1, 2, 2, 4, 6`, respectively. The check still requires the repair dialogue,
order refusal, repair, hunt, and the worm and vision messages; it now also
requires positive counts for every outcome in the worm phase itself.

The CD setup retains its earlier motivation and line limit. In the retained
baseline and candidate runs, 89 selected CD `Story setup`, `World`, `Vision`
and `Troops` log lines matched in order. That is a log control, not a complete
CD state comparison.

```sh
scripts/check_saboteurs.sh
```

Both floppy and CD checks passed on 2026-12-23 with engine SHA-256
`bdd3e8953aade52aeb287b9baa2fe603ec048da95720c7f0e14e25d205e4f5d9`.
The matching staged `story_scene.cpp` SHA-256 was
`b2c52e2476102ab0b3db29dddeaa69819e2d5a54dabcbc24a60963a7b4758cce`.
The baseline and final run directories are retained locally under
`.local/saboteurs-suite-baseline-20261223/` and
`.local/saboteurs-suite-verified-20261223/`. The build reused existing common
objects, and the test requires local game data.

These are constructed engine states and seeded event sequences. They do not
prove original-game worm-event, RNG, dialogue or campaign parity, and they do
not promote any `CONDIT.HSQ` ledger rows.
