![Linux](https://img.shields.io/badge/-Linux-grey?logo=linux)
![macOS](https://img.shields.io/badge/-macOS-black?logo=apple)
![Windows](https://img.shields.io/badge/-Windows-red?logo=windows)
![iOS](https://img.shields.io/badge/-iOS-000000?logo=apple)
![Engine licence: GPL-3.0-or-later](https://img.shields.io/badge/engine-GPL--3.0--or--later-blue)

# Desert Frost Spice
**currently only Engine ;)**

<div align="center">

<img src="doc/intro-paul.bmp" alt="Paul's hair on red background during the Dune intro" width="640">

</div>

## Rebuilding Cryo's *Dune* (1992)

Desert Frost is a new native [ScummVM](https://www.scummvm.org/) engine for
Cryo Interactive's *Dune*. Its goal is to make the game portable to modern
systems, including iOS. One build detects and plays all four releases: the
DOS floppy and CD, the **Amiga** and the **Sega CD / Mega CD**.

The project works from legally obtained game data. No copyrighted Dune game
executables, archives, music files, or disc images are redistributed here.

<div align="center">

<img src="doc/dune-intro.gif" alt="Animated reconstruction of the Dune intro: stars, Arrakis and the title" width="640">

<br>
<em>Native ScummVM desktop dump of the reconstructed opening sequence.</em>

</div>

## Playing your own copy

Own the game and just want to play? **[PLAYING.md](PLAYING.md)** says which files
to take from your copy and how to add them on an iPhone, an iPad or a Mac.

## The routes through the game

The story looks like one straight line, but it has shortcuts, optional parts and
more than one way to finish. We drew a map of them.

> [!WARNING]
> **Spoiler alert!** The map gives away the whole story, its endings and what
> happens to the characters. If you haven't finished the game, play it first.

<details>
<summary><b>⚠️ SPOILERS: click here to show the map</b></summary>

<br>

[![Spoilers: map of the routes through Dune, from the opening to the endings](doc/dune-story-map.svg)](doc/dune-story-map.svg)

Click the map to enlarge it. After the opening you can go to war early, leave out
the last part of the story, turn the planet green, or win the palace in a way
that lets the game go on without an ending.

[Read the story map as text](doc/dune-story-map.md).

The map covers the PC floppy and CD editions and was drawn from the conditions in
their dialogue and program code; not every route has been played through in the
original game. `scripts/make_story_map.py` draws it.

</details>

## Building

Short version (details, the macOS scripts, the regression harness and the iOS
package are in **[BUILDING.md](BUILDING.md)**):

```sh
git clone https://github.com/scummvm/scummvm.git && cd scummvm
git checkout 430653b98d75e86d15a293c0aa3b3dbed56b499d   # tested ScummVM commit
cp -R ../desert-frost-engine/third_party/scummvm/engines/dune engines/dune
./configure --disable-all-engines --enable-engine=dune && make -j8
./scummvm --path=/path/to/your/dune-data dune
```

The data directory needs the game's executable next to the data: `DUNE.DAT` +
`DNCDPRG.EXE` for the CD release, the loose `*.HSQ` files + `DUNEPRG.EXE` for
the floppy release. For the Amiga, extract the three disk images with
`scripts/dune_amiga_extract.py`; for the Sega CD, point ScummVM at the folder
with the disc's bin/cue rip. [BUILDING.md](BUILDING.md#game-data) has the
details.

## Current state of the engine

This is a development build, not an end-user release yet. Engine-assisted
checks have reached the ending from new games on DOS floppy, CD and Amiga;
a complete player-input playthrough remains unverified. Sega CD functionality
is more limited (see its row). The table shows what works; the full status is in
[`engines/dune/README.md`](third_party/scummvm/engines/dune/README.md).

| Area | State |
| --- | --- |
| Resources | `DUNE.DAT` archive, loose floppy files, HSQ compression |
| Graphics | 4-bit/8-bit sprite sheets, `.SAL` rooms, sky and sand colours by time of day and day of the week (WAIT FOR EVENING/MORNING with the original's spiral and blend), the vision dream screen, Paul's head on the panel turning away as in the original, the original control panel (with the companions travelling with Paul), font and pointer |
| Intro | CD: the whole opening as the original's script runs it (48 scenes cut to the music), the credits, the eight narrated cards and the arrival; a tap or a key moves on, Escape from a keyboard skips; floppy: all 33 scenes, credits and the narrated prologue |
| World | places, room tables, exits and characters read from the game's executable; palace, sietches, villages and fortresses; characters on the markers the executable assigns |
| Dialogue and book | the original dialogue engine (conditions, actions, talking portraits) and Paul's book |
| Map | the flat map with place and troop icons, original-style labels, troop hit testing and orders, animated marches and arrival; the original DUNE MAP popup, map menu and planet panel, travel (with the CD's flight and arrival videos), and the globe with the game menu |
| Saves | DOS floppy/CD `DUNE21S?.SAV` / `DUNE37S?.SAV` and isolated engine Amiga `DUNEAMS?.SAV` logs; matching legacy engine Amiga saves can be read without moving or rewriting them ([save details](third_party/scummvm/engines/dune/SAVES.md)) |
| Sound | DOS HERAD AdLib music through ScummVM's OPL emulator; on the DOS CD, the recorded voices (the talks, troop orders, dreams, the COMM room, the shipment, the worm call, the flight's cabin and the game over), the mouths moving to them where the original moves them, subtitles, balloons or no text, and the Mixer Panel; Amiga M1/M2/M3 tracker music through Paula with standard music controls. Independent Amiga sound effects and speech are not implemented. |
| iOS | direct touch, the audio-session fix, ad-hoc-signed IPA builds |
| Gameplay | the game clock, flight, hiring Fremen troops (WORK FOR ME) and giving them orders, the prospector lesson and MOVE TROOP with the spice-density popup, GO & SEARCH FOR EQUIPMENT, the palace plan, people standing where the original's per-landing rotation puts them, spice harvest and prospecting, rallying (charisma), the results screen, all following the executable's rules ([gameplay-rules.md](notes/research/gameplay-rules.md)) |
| Story | story phases and their callbacks, Jessica's lessons, the Emperor's spice demands bargained with Duncan in the COMM room, Paul's visions, the scripted scenes, the sietch chiefs' story lines (the stillsuit maker), Stilgar's Water of Life, and corrected floppy/Amiga phrase-bank selection with natural Kynes room-entry greeting and scene progression |
| Ecology and ending | the ecology route (wind traps, bulbs, irrigation, vegetation spreading on the map, fortresses taken, MODIFY EQUIPMENT), the ecology win (vegetation takes the forts; the final attack), the Harkonnen zone, deaths on arrival, the final scene, and playing on after the final battle |
| Desert and flight | walking in the desert with its landscape, the ornithopter cockpit and destination screen, steering in free flight, CHANGE DESTINATION, the Harkonnen-zone warning, the worm call and ride (the original's worm animation over the desert on the floppy, its worm-ride clips on the CD), the flight landscape (seeded row by row as the original, checked against its memory) and sightings of companions |
| War and the ending | troop marches and espionage, fort battles, MASSIVE ATTACK and FIGHT FOR A WHOLE DAY, the Harkonnen captain, worm riding, the smugglers' village and their trade (offers, ARGUE / ACCEPT / REFUSE, bills paid through Duncan), Harkonnen saboteurs and worm attacks on harvesters, the Fremen epidemic cured by Chani, Chani's kidnapping and rescue, the quarrel between north and south troops (as in the original: mixed troops stop working) and the final attack on the Harkonnen palace |
| Amiga | plays on the shared engine: its files, sheets, rooms, 32-colour palettes, copper sky and data segment are converted to the DOS layouts on load. Rooms, dialogue, map, globe, book, mirror, flights and story screens work. The ornithopter cockpit draws the full original dashboard; destination labels, map scrolling and recentering, cancel, and CHANGE DESTINATION resume have desktop checks. The Leto loop and Celimyn-Tuek options are also available. Assisted full-campaign checks also reach the ending; player-only completion remains unverified. Native M1/M2/M3 music plays through Paula with music controls and volume. Not ported yet: the intro (the game opens in the throne room), independent sound effects, and the desert landscape (walks and flights show plain sky over sand) |
| Sega CD / Mega CD | its own host: the disc's index, text, tile screens and initial game data, the original room screens, panel, conversations with portraits, and the map with travel. Not yet: verbs, videos, sound, flight and battles. The Mega CD (Europe) entry is detected but untested |
| Not yet | full command lists per room |

### Run the scripted speedrun bot

The bot runs inside this engine. It does not replay a DOSBox TAS input file or
the original DOS `/REC` and `/DEM` recordings. It follows the route through
engine actions; see the separate `DUNEREC1` input recording format below.

From the repository root, point the launcher at your legally obtained floppy
game files and start a visible fresh-game run:

```sh
scripts/watch_speedrun.sh full --release floppy \
  --data "$HOME/Games/DuneFloppy" --seed 1
```

For the natural floppy ecology campaign through palace capture and the ending:

```sh
scripts/watch_speedrun.sh late-ecology --release floppy \
  --data "$HOME/Games/DuneFloppy" --seed 1
```

The window shows the run; close it to stop. `--pace 100` controls the bot's
display pauses. `--action-pause-before N`, `--action-pause-after N`, and
`--skip-flight-after N` set optional waits in seconds. Add `--music` to enable
game music. The launcher builds the desktop engine if needed and writes its
game log under the local run directory.

To check a fresh floppy route headlessly and get a per-run evidence report:

```sh
DUNE_SPEEDRUN_RELEASES=floppy \
DUNE_DATA_FLOPPY="$HOME/Games/DuneFloppy" \
  scripts/check_speedrun.sh full 1
```

Use `campaign` instead of `full` to begin from the route's declared post-Leto
setup. Use `ecology` or `late-ecology` for floppy ecology checks. The command
prints the retained evidence directory; inspect its `evidence.json` and logs.
These checks are assisted engine-logic coverage, not proof of an uninterrupted
player-input run. They do not reproduce the original DOSBox TAS video.

`scripts/check_speedrun.sh [campaign|full] [seed...]` checks the known PC route
through scripted engine actions (the route is in
[`notes/speedrun/route.md`](notes/speedrun/route.md)). `campaign` starts after
Leto's death; `full` starts a new game. The default checks both DOS releases;
Amiga can be selected explicitly. A passing result is assisted engine-logic
coverage. It does not establish a player-controlled UI run or an uninterrupted
campaign; the evidence report records setup, reloads and other assistance.

On DOS floppy, `scripts/watch_speedrun.sh late-ecology --release floppy` plays
from a new game. Paul meets Liet Kynes, grows bulbs, prepares a wind trap and
wins the forts while a troop irrigates. When its vegetation captures the
Harkonnen palace, Paul enters the Baron's hall for the victory slideshow.
`scripts/check_speedrun.sh late-ecology 1` checks the shipment, crop growth,
palace capture and ending in the game log.

`scripts/watch_speedrun.sh ecology --release floppy --seed 5` plays the fresh
irrigation campaign. Before Paul's first vision, early mining crews work while
existing wind traps collect water across 205 game days. After meeting Liet,
several troops grow the first bulbs together. Paul keeps shipping spice while
crews irrigate the palace approach and additional spent fields. Vegetation can
take the palace at stage zero. `scripts/check_speedrun.sh ecology 5` verifies
its native capture, the Baron's hall, all 16 credits scenes and zero save loads.
The `green` command runs the whole-planet fixture.

The bot still calls campaign actions directly and retries lost battles through
save/load. Seeded campaigns are separate from new-game progression evidence;
results apply to the tested build and do not certify an untested IPA.

The reverse-engineering record, with a source and confidence for each fact, is
in [`FINDINGS.md`](third_party/scummvm/engines/dune/FINDINGS.md).

## Original DOSBox-X input replay

The repository includes `scripts/dosbox_autoplay.py` and a macOS DOSBox-X
input bridge for replaying one timed reference chapter at a time. The English
DOS transcript covers six separate segments through the first spice shipment;
the reconstructed clicks and logged taps are partial engine traces, not full
DOSBox TAS files. See the [replay guide](docs/dosbox-input-replay.md) for
setup, chapter saves, limitations, and the distinction from the engine route
bot.

## Input recording and playback

The engine can record and replay timestamped input for DOS floppy, DOS CD, Amiga
and Sega CD runs. `DUNEREC1` recordings store the game release, build identifier
and relevant startup settings. Press **F12** to finish a recording; **Escape**
aborts playback. This engine format is separate from the original DOS floppy
REC/DEM files and cannot play those native recordings.

Use `scripts/engine_demo.py` with a ScummVM build and legally obtained game data:

```sh
python3 scripts/engine_demo.py rec "$HOME/Movies/dune-run.drec" \
  --engine /path/to/scummvm --data /path/to/dune-data
python3 scripts/engine_demo.py dem "$HOME/Movies/dune-run.drec" \
  --engine /path/to/scummvm --data /path/to/dune-data
```

The recorder was exercised in headless record/replay checks for all four game
releases. Use the same engine build and release data for the closest replay;
time-dependent animation can still differ between captures.

## Live campaign dashboard

Follow a live Dune run or explore available archives on the
[Desert Frost live dashboard](https://desert-frost-engine-livestreaming.vercel.app/live/).
It presents discovered places on an interactive Arrakis globe, campaign events
and timeline plots when the run data provides them.

## Game options

The three story fixes below are **off by default**. Turn them on per game in ScummVM's
**Game Options > Game** tab (desktop and iPhone), or in `scummvm.ini` under the
game's section. ScummVM's command line cannot pass engine-specific settings,
so there is no command-line switch.

Language and audio options are offered for the DOS floppy and CD releases; the
Leto loop and Celimyn-Tuek story options are also available for Amiga (the lost
Chani option is for the DOS releases). A game
entry added to ScummVM by an older build shows the checkboxes only after Dune
has been started once, because ScummVM refreshes the entry's stored options
when the game starts. See [the original option mapping](third_party/scummvm/engines/dune/ORIGINAL-OPTIONS.md).

Amiga uses fixed English resources and plays its native M1/M2/M3 music through
Paula. Its Game tab offers the Amiga music toggle, and Music volume is available;
independent sound effects and speech remain unsupported. DOS language and AdLib
controls are not offered. See [Amiga audio](third_party/scummvm/engines/dune/AMIGA-AUDIO.md).
Controller bindings and Save path use the standard **Keymaps** and **Paths** tabs.
Native Amiga `DUNE10S` saves remain unsupported; see the save details above.

| Option | `scummvm.ini` key | What it does |
| --- | --- | --- |
| Fix the Leto loop | `dune_fix_leto_loop=true` | If the Duke was left in the palace, he is gone from every room after his death (see below) |
| Fix Celimyn-Tuek | `dune_fix_celimyn_tuek=true` | The sietch Celimyn-Tuek can be found from story stage 0x58 on (see below) |
| Fix the lost Chani | `dune_fix_lost_chani=true` | A companion of Paul's can no longer vanish for good (DOS; see below) |

### The Leto loop

**When it happens.** The Duke leaves the palace at one step of the story, which
comes when Duncan speaks of the smugglers. His death later only tells of it. If
the story passes over that step, he stays in the throne room: the game keeps
drawing him, listing him and letting him talk after everyone speaks of his
death. On the floppy release this happens when Paul finds a smugglers' village
and hears an offer there before Duncan has spoken. The CD shows no village that
early. In the usual order the Duke leaves on both releases. By default the
engine keeps the original behaviour.

**How to turn the fix on** (off by default):

- In ScummVM: the Dune game's **Game Options > Game**, tick **Fix the Leto loop**.
  It is the same on desktop and iPhone.
- Or add `dune_fix_leto_loop=true` under the game's section in `scummvm.ini`.

With the fix on, a Duke who was left behind is no longer drawn, listed or
talking after his death. The rest of the story is unchanged, including the
handover to Duncan and the final scene with the Emperor. `scripts/check_leto_loop.sh` checks both
settings.

### Celimyn-Tuek

**The cause.** Each hidden place has a byte for the story stage from which it
can be found. The original's starting data gives the sietch Celimyn-Tuek 0xff,
a stage the story never reaches, so it is never found. By default the engine
keeps that behaviour.

**How to turn the fix on** (off by default): tick **Fix Celimyn-Tuek** in the
game's **Game Options > Game**, or add `dune_fix_celimyn_tuek=true` to
`scummvm.ini`. The byte becomes 0x58 in memory at new game and after a load;
a save file changes only when the game saves. `scripts/check_celimyn_tuek.sh`
checks both settings.

### The lost Chani

**What goes wrong.** On the DOS releases, a rare order of events late in the
story makes Chani vanish while she travels with Paul. She is then in no room,
the story cannot go on as it should, and nothing tells the player. It takes
telling Gurney to stay and train Fremen for the first time at that late point.
By default the engine keeps the original behaviour.

**How to turn the fix on** (off by default): tick **Fix the lost Chani** in the
game's **Game Options > Game**, or add `dune_fix_lost_chani=true` to
`scummvm.ini`.

With the fix on she stays with Paul, and the story that follows can still take
her from him in the usual way. A save in which she has already vanished is
mended too, unless she was told to stay after that. In the usual order of the
story nothing changes. `scripts/check_known_glitches.py` (group `chani`) checks
both settings.

## Screenshots

Captured from the current engine (desktop SDL build) with the original DOS
data; the iOS build draws the same frames.

<div align="center">

| | |
| --- | --- |
| ![Throne room with Duke Leto and Jessica](doc/screen-throne-room.png) | ![Duke Leto talking to Paul](doc/screen-duke-leto.png) |
| Throne room: Duke Leto and Jessica | Dialogue with a talking portrait |
| ![Ornithopter landed at a sietch](doc/screen-sietch-ornithopter.png) | ![The Emperor demands spice in the communication room](doc/screen-emperor-comm.png) |
| Arriving at a sietch (CD release) | The Emperor's spice demand in the COMM room |
| ![Fremen chief talking about the stillsuit maker](doc/screen-stillsuit-chief.png) | ![Paul's book with an encyclopedia page](doc/screen-book.png) |
| A sietch chief and the stillsuit chain | Paul's book |
| ![Troop orders on the map](doc/screen-troop-orders.png) | ![Results screen on the globe](doc/screen-results.png) |
| Giving orders to a Fremen troop | The results screen |

</div>

### Amiga and Sega CD

<div align="center">

| | |
| --- | --- |
| ![Sega CD: a palace room with the Sega CD panel](doc/screen-segacd-panel-walk.png) | ![Sega CD: a sietch outside](doc/screen-segacd-panel-travel.png) |
| Sega CD: a palace room with its own panel | Sega CD: a sietch outside |
| ![Sega CD: arriving at a sietch after travel](doc/screen-segacd-map-travel.png) | ![Sega CD: Duke Leto speaking with his portrait](doc/screen-segacd-talk-leto-2.png) |
| Sega CD: arriving after travel on the map | Sega CD: Duke Leto speaking |
| ![Amiga: the throne room with Duke Leto](doc/screen-amiga-landing.png) | ![Amiga: the flat map](doc/screen-amiga-map-flat.png) |
| Amiga: the throne room | Amiga: the flat map |
| ![Amiga: the book's cover](doc/screen-amiga-book-cover.png) | ![Amiga: a page of the book](doc/screen-amiga-book-page.png) |
| Amiga: Paul's book | Amiga: a page of the book |
| ![Amiga: Paul's bedroom](doc/screen-amiga-bedroom.png) | ![Amiga: Paul in the mirror](doc/screen-amiga-mirror.png) |
| Amiga: Paul's bedroom | Amiga: the mirror |
| ![Amiga: a palace hall with Jessica](doc/screen-amiga-hall.png) | ![Amiga: the palace front with an ornithopter](doc/screen-amiga-palace-front.png) |
| Amiga: a palace hall | Amiga: the palace front |

</div>

## Roadmap

### Soundtrack preservation

Stéphane Picq, the original composer, made the *Dune Spice Opera 2024 remaster*
with Philippe Ulrich. It is available in high-quality formats from
[the official Bandcamp release](https://stphanepicq.bandcamp.com/album/dune-spice-opera-2024-remaster-lp).
The next audio goal is optional support for music the user supplies. It must
respect the release's licensing and keep the original timing and platform
differences. The repository will not bundle the commercial audio.

### Other releases

- **Amiga:** the intro, independent sound effects and speech, and the desert
  landscape for walks and flights. Native M1/M2/M3 music is implemented.
- **Sega CD / Mega CD:** the verbs, the videos, sound, flight and battles; test
  the European Mega CD release.
- **DOS gameplay:** the remaining room commands. The DOS version then serves as the
  reference behaviour for the other ports.


## Contributing

Contributions are very welcome. Useful help includes:

- decoding the remaining executable tables, scene scripts, and story logic;
- testing CD and floppy data sets on desktop, iOS, and other ScummVM targets;
- validating palette, sprite, room, HNM, and audio behaviour against original
  hardware or trusted recordings;
- completing the Amiga and Sega CD ports (see the roadmap);
- helping design a legally safe optional soundtrack import; and
- improving documentation, tests, tooling, and reproducible builds.

Please open an issue before large changes, include the exact release and data
hashes you tested, and never attach copyrighted game data. Start with
[`CONTRIBUTING.md`](CONTRIBUTING.md), the engine's
[`README.md`](third_party/scummvm/engines/dune/README.md) (architecture and
conventions), its [`CREDITS.md`](third_party/scummvm/engines/dune/CREDITS.md),
and the [ScummVM engine proposal](docs/scummvm-engine-proposal.md).

## Project layout

```text
third_party/scummvm/engines/dune/   the ScummVM engine (drop into scummvm/engines/)
scripts/                            build, screenshot, audio and iOS scripts; resource tools
scripts/patches/                    small ScummVM patches for the iOS backend
tests/regression/                   scripted-input scenarios and checkpoint manifest
Makefile                            make verify / init-golden / add-missing-golden / ipa
BUILDING.md                         how to build and test
doc/                                screenshots and README media
docs/                               ScummVM proposal and project notes
notes/research/gameplay-rules.md    game rules recovered from the executable
notes/speedrun/                     the speedrun route and the battle/worm rules
```

## Legal and licensing

- The **engine** (`third_party/scummvm/engines/dune/`) is licensed under the
  **GNU General Public License, version 3 or (at your option) any later
  version**, like ScummVM itself: see
  [`engines/dune/COPYING`](third_party/scummvm/engines/dune/COPYING). It
  contains code derived from GPL and LGPL projects; every source and its
  licence is listed in [`CREDITS.md`](third_party/scummvm/engines/dune/CREDITS.md).
- The build scripts, tools and documentation outside the engine directory
  remain under the [Apache License 2.0](LICENSE) (see [`NOTICE`](NOTICE)).
- The ScummVM patches in `scripts/patches/` modify ScummVM and are GPL-3.0-or-later
  like the code they patch.

*Dune* and its original assets are copyright their respective rights holders.
This is an independent preservation and research project. It is not affiliated
with or endorsed by Cryo Interactive, Virgin, Stéphane Picq, Philippe Ulrich,
or the ScummVM project.
