# Findings and decisions

What we know about Dune's data and executable, how we know it, and why the
engine is built the way it is. Each entry says how sure we are:

- **verified**: decoded byte-exact against the game data, or confirmed against
  a recording of the original or on the device;
- **reference**: taken from another project's reverse engineering and consistent
  with our output;
- **measured / guessed**: eyeballed from a recording or inferred; replace when
  the real source is decoded.

Executable offsets refer to the CD executable `DNCDPRG.EXE` (78,700 bytes, not
packed, header 0x200 bytes). `DS:xxxx` is an offset in its data segment, whose
linear base in the OpenRakis listing is 0x1F4B0, so file offset =
0x1F4B0 + xxxx - 0x10000 + 0x200.

## Files and compression

**`DUNE.DAT`** (CD) — verified. 16-bit entry count, then 25-byte entries:
16-byte zero-padded name, 32-bit size, 32-bit offset, one unused byte. 2,547
files: 2,288 VOC, 186 HSQ, 37 HNM, 10 AGD, 10 M32, 6 LOP, 5 BIN, 4 SAL. The
floppy release has the same files loose, a few under other names (font:
`DUNECHAR.HSQ` instead of `DNCHAR.BIN`).

**HSQ compression** — verified. 6-byte header: unpacked size (16 bit), a zero
byte, packed size (16 bit, includes the header), and a salt byte that makes the
header bytes sum to 0xAB; that checksum is how a compressed file is recognised.
The body is an LZ77 bit stream: control bits are read from 16-bit little-endian
words, LSB first. `1` = literal byte. `01` = long match: a 16-bit word holding
a 13-bit negative offset and a 3-bit length; length 0 means "read another byte
as the length", and that byte being 0 ends the stream. `00` = short match: two
more bits of length and one byte of negative offset. Lengths are stored minus 2.

**Resource names in the executable** — verified. A table of 239 names starts at
file offset 0x119AD (`LIM1.HSQ` first). The game refers to resources by index
into it; sprite sheet index 0x13 is `GENERIC.HSQ`, then `PROUGE`, `COMM`,
`EQUI`, `BALCON`, `CORR`, `POR`, `SIET1`, ...

## Sprite sheets (`*.HSQ`)

Verified, and cross-checked with dune-rust's blitter.

- Word 0 = size of the palette chunk. The chunk holds blocks of (first colour,
  count, count x RGB) ended by FF FF. Components are 6-bit VGA values; the
  original promotes them with `v << 2` (so the maximum component is 252, not
  255). Keep this exact promotion: in particular, `BALCON.HSQ` has no palette
  and inherits the active `SKY.HSQ` record.
- An offset table follows. It has no length field: entry 0 is both the offset
  of sprite 0 and the size of the table. Offsets are relative to the table.
- Sprite header: width in bits 0-8 and RLE flag in bit 15 of the first word;
  then height and a palette offset byte.
- Palette offset 254 or 255 marks an **8-bit** sprite (255: colour 0 is
  transparent). Otherwise pixels are **4-bit**, two per byte, low nibble first,
  rows padded to a multiple of four pixels; nibble 0 is transparent and the
  offset is added to the others.
- RLE is per row and never crosses a row: a command byte with bit 7 set repeats
  the next byte `257 - command` times, otherwise `command + 1` literal bytes
  follow. Pixels past the row width are dropped.
- Room sprites can be drawn mirrored, upside down, or shrunk by one of eight
  fixed factors (0x100, 0x120, 0x140, 0x160, 0x180, 0x1C0, 0x200, 0x280 as 8.8
  fixed point source steps). This is what makes distant guards small.

Bugs this replaced (kept here because they are easy to reintroduce): ScummVM's
`setPalette` takes RGB **triplets**, not 4-byte entries; the offset table has no
length prefix (off-by-one on every sprite); HSQ sheet entries are separate
sprites, not animation frames.

The floppy intro's worm card uses a global palette: draw the SKY background
first, then install SHAI's ranges before drawing frame 44 or an animated pose.
The same palette must be captured before the fade starts; otherwise the worm
or a character card becomes a black/stale-palette silhouette. `COMMAND1.HSQ`
is also release-specific: the text records are stable but their indices are
not (CD: `SEE DUNE MAP` 151 / `DUKE LETO ATREIDES` 119; floppy: 141 / 109),
so the panel resolves the first commands by decoded text.

Two empty rows inside the Atreides hawk (POR sprite 18) are in the data and
visible in the original; they are not a decoder defect.

## Rooms (`*.SAL`)

Reference (dune-rust `room_sheet.rs`, from the disassembly of `sub_13B59`),
consistent with the recording of the original.

A table of 16-bit room offsets, then per room a marker count and commands until
FF FF. Command word:

- bit 15 clear: **sprite or marker**. Bits 0-8 = sprite + 1 (1 = a character
  marker), bit 9 = x + 256, bits 10-12 = scale, bit 13 = flip y, bit 14 = flip
  x; then x, y and a palette offset (0 = use the sprite's own).
- bits 15 set, 14 clear: **polygon**. Low byte = colour, bit 8 = reverse the
  horizontal gradient, bits 9-13 seed a Galois LFSR (mask = those bits | 2). Two
  signed bytes give horizontal and vertical gradients (x 16, 8.8 fixed point),
  then a start point and the right side's vertices up to the one flagged 0x4000,
  then (unless that vertex is also flagged 0x8000) the left side's vertices up to
  the one flagged 0x8000. Each pixel is `(noise & 3) + (colour >> 8) - 1`: that
  is the grain on floors and walls.
- bits 15 and 14 set: **line**, colour in the low byte, two points (raw
  words). The room draw passes the pattern 0xffff (CD 13bdb), so room lines
  are solid; only the map's move route is dotted (0x5555, CD 81c5). Both go
  through the original's line routine (`drawVgaLine`, segvga 1a07; see "The
  small troop rules").

Markers are top-left positions for standing characters: Duke Leto (PERS sprite
0) at the throne room's last marker (186, 53) lands exactly where the recording
shows him — verified.

## Sky

Verified on the CD data; palette numbers are reference (swift-dune).
`SKY.HSQ` has eight 40-pixel-wide gradient tiles: sprites 0-3 (20, 20, 20, 18
rows; the "narrow" sky) and 4-7 (30, 30, 30, 28 rows; the "large" sky), stacked
and repeated across the view. They use colours 128-222. Offset table entries
8-40 are not sprites but 33 **palette records** for that range: a zero word, a
size word (287), first colour (128), count (95), then RGB triplets. `SUNRS.HSQ`
carries six such records (128, 80 colours) after its eight sprites. The
record for a time is decoded (2026-09-29, see "The light of the hour" below):
table[period] + 4 per day of the week, not swift-dune's fixed 1/3/6/16.

Rooms with an outside view get the sky first and the room on top: PALACE.SAL
room 10 (balcony; narrow sky, full width) and room 11 (palace front; large sky,
200 pixels wide). The sky follows the game clock (below).

The CD has a second file, `SKYDN.HSQ`, with the same 33 records but for
colours 73-239 (167 entries; its eight "tiles" are 4x1 stubs). Its arrival
videos (SIET, PALACE, FORT .HNM) carry no palette at all — their first chunk is
a frame index — and their 320x152 frames use exactly that range, so the CD
plays them, and keeps their last picture as the exterior backdrop, under a
SKYDN record (dune-rust's room front-end does the same). The engine uses
record 1 (day) for those backdrops and SKY.HSQ everywhere else.

The exterior rooms differ between the releases (verified by parsing both sets
of `.SAL` files): the floppy's PALACE.SAL rooms 10-11, SIET.SAL room 0,
VILG.SAL and HARK.SAL rooms 0-4 hold the sprites and polygons of the view
(SIET0.HSQ is one 156x123 rock arch with palette offset 194, i.e. colours from
the sky's own range; VILG.HSQ and FORT.HSQ carry the buildings), while the
CD's hold only the character markers: there the last picture of the arrival
video stays on screen as the backdrop (`HnmPlayer::lastFrame`). The CD
executable's `RESOURCE_LIST_HNM` entries 6-10 are SIET, PALACE, PALACE, FORT,
FORT, one per place kind of `sub_15E4F` (sietch, palace, village, fortress,
Harkonnen palace); the palace front (room 11) takes PALACE.HNM too. The intro's
palace scenes put BALCON frame 2 under the floppy rooms' pieces, as matched
against the recording; the game rooms do the same.

## Locations and exits

Verified against our earlier by-eye pairing of rooms and sheets (all twelve
agreed) — see `palace.h` for the record layout. Summary: a location is
`(place type << 8) | room`; `DS:0x13C4` holds per place type a pointer to 5-byte
records `room byte, up, right, down, left`. `sub_13EFE` does the lookup,
`sub_13F27` moves (BP = direction 1-4), `sub_15E4F` picks the `.SAL` file from
the place type (< 0x20 sietch, 0x20 palace, 0x21-0x27 village, 0x28-0x2F
Harkonnen, >= 0x30 other). The same table describes sietches and villages, so
adding them is mostly data.

Open questions: exits with bit 7 (doors; conditions unknown) and exits 252-254
(leave the place: ornithopter, map, worm?).

**The room byte** is a full byte: `code - 1` has the `.SAL` room in its low
nibble and the sprite sheet slot in its high nibble; the slot indexes the
executable's sheet list from resource id 0x13 on. The lists differ (verified
from the CD's resource table at data-segment 0x31FF and from every floppy room
code resolving to an existing file):

| Slot | CD | Floppy |
| --- | --- | --- |
| 0 | GENERIC (no backdrop: the arrival video's) | POR |
| 1-5 | PROUGE, COMM, EQUI, BALCON, CORR | same |
| 6 | POR | SIET0 |
| 7 | SIET1 | SIET1 |
| 8 | XPLAIN9 | VILG |
| 9 | "libre" (unused) | FORT |
| A-F | BUNK, FINAL, SERRE, BOTA, PALPLAN, SUN | same |

So the CD palace codes 97-100 (slot 6) and the floppy's 1-4 (slot 0) both
mean POR rooms 0-3, the CD greenhouse 207 is SERRE room 14, the floppy village
129 is VILG room 0 and its fortress 145 FORT room 0 (`World::sheetFor`).

**A village's byte is replaced before it is used** (`World::drawnRoom`). In
room 1 of a place of type 0x21, `draw_room_scene` takes the first byte of the
place record (ds:114e, the first name: 1, 3, 5, 6, 9 or 11) instead of the
table's byte: floppy CS:3c6d-3c80 ORs in 0x80, so the sheet is VILG.HSQ and
the record VILG.SAL first name - 1; the CD, 3a02-3a12, takes it as it is, slot
0, after drawing the VIL still, so there the record gives only the places of
the people. VILG.SAL has full records 0, 2, 4, 5, 8 and 10, with 4, 3, 3, 4, 4
and 3 markers, on both releases; the others are empty. The engine drew record
0 in every village, so five of the six looked wrong and their people stood on
record 0's markers. Read in both programs; the floppy picture compared with
the original's (smugglers-trade t-00-village, view 61.03% before, 0.00% after).
No CD village was compared with a capture. The Amiga picks its own picture by
the first name (code 0x5328).

**The world** (`world.cpp`) is the executable's initial data segment, read
from the player's own DNCDPRG.EXE (raw, at file offset 63152) or DUNEPRG.EXE
(LZEXE 0.91 packed, "LZ91" at offset 28, unpacked after UNLZEXE's algorithm)
and found by its first bytes `00 00 02 00 0a 20 80 01 20 00 00 0a`. Both
releases need their executable in the game folder for a new game. The floppy
layout is 13 bytes longer from about offset 0x1190 on (name table 0x11F8, the
palace room table 0x1232 instead of 0x1225, pointer table 0x13D1 instead of
0x13C4); the tables are located by searching for the palace records.

Data-segment offsets (dune-rust `crates/savegame`, the CD disassembly): 0x00
random bits, 0x02 game time, 0x04 room / 0x05 place type, 0x07 location + 1,
0x0e persons met, 0x10 companion, 0x12 in room, 0x14 talking to, 0x27 sietches,
0x28 troops, 0x29 charisma, 0x2a phase, 0xcf days to the shipment, 0xe8 head,
0xea message; the name table at 0x11EB (words: first name id, 12 + last name);
the sixteen characters at 0xFD8 + 16 i (room, place type, 0x80, location + 1
or 0xFF, ..., index at +14, flags at +15: 0x80 enemy, 0x20 met, 0x02 palace);
the seventy locations at 0x100 + 28 i: first-name id (COMMAND first - 1),
last-name id (COMMAND 11 + last), longitude u16, latitude i16, screen position,
type, troop, status (0x80 unknown to the player, 0x40 known, 0x10 palace),
discover phase, spice field / density, equipment counts, water. The palace is
location 0 (type 0x20, longitude 0x1915, latitude -4), the Harkonnen palace
location 1 (type 0x30). Room tables: `pointer table[type]` → 5-byte records;
sietch types 0x00-0x10 are windows ten bytes apart into one shared list
(0x11-0x1F alias 0x01-0x0F), villages share one record, fortresses three.

**Who stands where** (decoded from the CD executable, 2026-09-23). A
character is in the room when its record's first two words equal ds:4 and
ds:6 — (room, place type) and (0x80, location + 1) — as `loc_136EE` tests;
records with 0xFF as location are elsewhere. `sub_13D83` then fills a buffer
of as many slots as the room has markers (its first byte): each person, in
ascending group order, goes to slot `(group + (ds:0xC5 & 15)) mod markers`, or
to the first free slot; `_sub_13B59_draw_SAL` hands the slots to the markers
from the last one down, and `sub_13D2F` draws PERS frames 2 x group and the
next one (groups from 15 on as 15; see "Both frames of a standing person"
below). ds:0xC5 (CD `byte_1F575`) is 0 at the start, so Duke Leto
(group 0) lands on the throne room's last marker, which the recording
confirms. The end of every landing draws a new one: CD `loc_14FB0` in
`sub_14F0C` stores `rand`'s al (`sub_1E3CC`, floppy seg000:e3cc) there, so
people stand elsewhere after each flight. The floppy dumps of the speedrun
show 0 in the palace, 5 at Carthag-Tuek, 15 at Carthag-Harg (the unhired
Fremen, group 14, lands in slot 9, which is marker 0 at (139,25)), 132 at
Carthag-Timin and 217 back at the palace; walking into the desert keeps it.
Before 2026-09-28 the engine read ds:0xC7, which is always 0.
`World::rollRoomRotation` draws it after both landing paths, and
`scripts/check_room_rotation.sh` checks each room's layout against the rule.

**Both frames of a standing person** (2026-12-23). Figure n is PERS frames 2n
and 2n + 1: the second is drawn right after the first at the same position,
with the same flip, scale and palette offset (floppy `CS:3fd8-3fe0`, CD
`3d74-3d7c`, Amiga `0x56a0-0x56ae`). Most second frames are empty 4x3 stubs.
On the DOS sheets frame 33 holds the head and hands of figure 16, the third
Fremen (a troop whose id modulo 3 is 2, hired or not), and on the floppy
sheet frame 21 the face and hands of figure 10. The Amiga sheet has pixels in
frames 1, 5, 7, 9, 25 and 33; frame 33 completes figure 16. The engine drew
only frame 2n, so that Fremen stood without head and hands. It now draws both
on those three releases; a tap on a person still measures frame 2n. Three
original captures equal the engine's view afterwards and lack these pixels in
the engine before: the floppy's day-2 room (129 pixels;
`day-route-v2/ch02/c2-t5-room`, the case `standing-figure` of
`scripts/check_floppy_people_drawing.py`), the CD's `sp-10-harg-inside` (129;
reached with `dune_rng_seed=18`, which draws the capture's room rotation) and
the Amiga's throne room, where Duke Leto's frame 1 adds his red collar (11;
`amiga-explore/explore-01-throne-room`, compared to within the captures'
colour rounding). The Sega CD engine draws its rooms by other code, which
this does not touch.
A compass arrow during a talk ends it and walks on, even while a line is up
(Spice86, captures/harg-probe: Carthag-Harg's chief says "My troop is settled
in Carthag-Harg, awaiting your orders.", then the down arrow shows the
exterior). The engine ignored it until 2026-09-29; the bargain, COMM
messages, scenes and visions keep their own handling. At a sietch
(`sub_13127`) the troops of the place stand in room 2: a troop not hired yet
through group 14 ("Fremen"), each hired troop's chief as groups 15, 16, ...
("Fremen Chief", "2nd Fremen Chief", ...).

**Troops** (layout from Lionel Debroux' odrade `troop.go`, values checked in
both executables, which are identical here): 68 records of 27 bytes at
data-segment 0x8AA — id, next troop at the same place, position, occupation
(bit 7 = not hired; Fremen 0 spice mining, 2 waiting, 4 military training, 5
espionage, 8 irrigation, 9 wind-trap, 10 bulbs; Harkonnen 0x0C-0x0F and
0x1F; the names are COMMAND 24 + occupation), 4-17 coordinates and flags
(byte 16 bit 7 = Harkonnen), 18 dissatisfaction, 19 speech, 21 motivation,
22-24 spice / army / ecology skills, 25 equipment bits (0x02 bulbs, 0x04
atomics, 0x08 weirding modules, 0x10 laser guns, 0x20 krys knives, 0x40
ornithopter, 0x80 harvester), 26 men / 10. A location's troop byte is its
first troop. Initially troops 1-26 are the Fremen of the sietches, none hired;
27-67 the Harkonnen garrisons.

**Gameplay rules.** The clock, flight, spice, rallying, occupations,
discovery, shipments, Harkonnen growth and the results screen were recovered
from madmoose's dune-chani annotations and the disassembly on 2026-09-23; the
full notes with addresses are in `notes/research/gameplay-rules.md` (repo
root). What the engine implements from them:

- Clock: one period per 59.9 s of real time (a 200.3 Hz timer, 12000 ticks),
  16 periods a day, stopped outside rooms and the map; each period runs the
  troops' jobs (seg000:1b23).
- New game: each place snapped to its map cell with its MAP2 spice field and
  the field's size, each troop settled on its place (seg000:0169 / 01e0) —
  checked against the original floppy's new-game save, all 70 places equal.
- Flight: one map cell per 3.83 s, a period every 16 cells, a tap skips to the
  destination; passing within four cells of a sietch the story lets the
  player find offers GO TOWARDS THIS PLACE / RESUME FLIGHT; a hidden place is
  discovered by arriving there. The view is the flat map with ICONES 0x30 /
  0x2f / 0x2e (position, trail, destination); the MNT videos (CD) and the
  cockpit (floppy) are not shown yet.
- Rallying: the Fremen of an unrallied troop talk, then COME WITH ME runs the
  charisma check; the troop waits for orders, charisma + 1. SPECIALIZE IN
  SPICE / ARMY / ECOLOGY, then the class's jobs.
- Spice mining and prospecting per period with the executable's formulas;
  mining needs a prospected place (status bit 6, which is "prospected", not
  "known"). The stock counts 10 kg batches.
- Harkonnen troops grow at period 15; their production is recomputed each
  new day. SEE RESULTS slides the house panels open over the original's stats
  layout and gauges.

Not transcribed yet: military training,
espionage, attacks and battles, ecology jobs, troop movement, skill decay,
the motivation boost of charisma steps, smugglers, the spice shipments, the
Harkonnen raids and the story-phase callbacks.

## Control panel

Verified (layout matches the recording). Hot-zone table at file offset 0x111A0;
geometry and sprite numbers are in `panel.h`. `ICONES.HSQ` carries no palette:
colours 1-15 and 224-239 come from `PERS.HSQ`, 240-255 from the current room
sheet, which is why the panel is sand-coloured in the palace halls and blue-grey
in the equipment room.

Font (`DNCHAR.BIN` / `DUNECHAR.HSQ`) — verified: 256 glyph widths, then 9 rows
of one byte per glyph, MSB left.

`COMMAND1.HSQ` — decoded: an offset table and 333 FF-terminated strings (place
names, troop occupations, status texts with embedded numeric placeholders).

**The compass box.** Floppy CS:d135-d14d (CD d741-d759) fills ds:2974 (CD
ds:2458), (254,162)-(296,193) with the right and bottom edges outside, with
colour 0xf0. The engine filled one column and one row more, which took five
pixels of the box's round corners in every picture, the globe's too. The
Amiga keeps its own. Run: `scripts/check_dos_panel.py`.

**The day window.** Floppy CS:1d7c-1de2 (CD 1a34-1a9a): the sun (ICONES 0x4a)
and the moon (0x4b) stand at the period's pair of the table ds:2508 (CD
ds:1e7e; a zero x is no sprite) and are clipped to ds:2588 (CD ds:1efe), x 6
to 29 and y 181 to 189. The day, ((time + 3) >> 4) mod 365, plus 1, is in the
small font (colours 0xf1fa) at y 190, three figures with blanks (4 wide) for
the leading zeros (dd9c), from x 11 for 100 and more, 9 for 10 to 99 and 7
below 10. The engine did not clip (a low sun hung 30 pixels over the rim in
every room) and centred the number at y 189. Both are built on the DOS
releases; the Amiga keeps its own. Run: `scripts/check_dos_panel.py` (floppy
and CD).

**The boxes of the two companions** (floppy `CS:d157-d183`, CD
`seg000:d763-d78f`, Amiga `103fe-10438`, the same steps): both boxes are drawn
empty (ICONES `0x40`), then drawn again with `0x41` + the person in
ds:1152/1153, where `0xff` gives the empty box once more. A face is transparent
around the head, so the box shows behind it. The engine drew only one of the
two pictures, and the space behind a companion's face was black on every
screen. Now both boxes equal the original's in all 15 captures of the staged
captain replay (`scripts/check_floppy_people_drawing.py companion-boxes`
compares two of them). The CD and the Amiga were read, not compared with a
capture.

**A new companion blinks.** The routine that seats one (floppy `CS:a130-a16f`,
CD `seg000:9673-96b2`, reached from the talk only) writes 0x10 to the counter
of the box he takes, ds:2882 + slot (CD ds:2222 + slot). A task (floppy
`CS:d1ab`, CD `seg000:d7b7`) takes one off both counters every 64 ticks
(0.32 s) and draws a box empty while its counter is odd: eight blinks in about
five seconds. The counters are not saved. `Panel` keeps them on DOS;
`GameScreen::joinCompanion` sets them, and capture runs, whose pictures must
not depend on time, do not blink. Seen in the originals' memory: sp-06 (09),
ch-4-room of the Chani rescue (07), where the engine run in real time holds 07
too and leaves the box empty (panel 3.04% to 1.73%).
`check_floppy_people_drawing.py new-companion` follows the sixteen steps; the
CD was read, not compared.

**Decisions:** tapping the view walks (side thirds turn, centre goes forward)
and the compass zones are grown by 3 pixels, because the original's 11-pixel
arrows are too small for a finger. The room name occupies the first command row
because ScummVM's OSD lags by one message on iOS. The panel now reads real
`COMMAND1.HSQ` records; the throne room exposes `SEE DUNE MAP` and `DUKE LETO
ATREIDES`, while their full map/dialogue actions remain pending. Text uses the
brightest interface colour until the original's text colours are decoded.

## Mouse pointer and touch

Verified (bitmap read from the executable). The arrow is stored at `DS:0x2584`
in the DOS mouse driver's cursor layout: hotspot x, y (0, 0), sixteen 16-bit
AND-mask rows, sixteen image rows, MSB leftmost; `_sub_1DBEC_draw_mouse` draws
it and `_word_21A32_mouse_cursor_image_addr` points at the current shape, which
the game swaps in places (other shapes not located yet).

**Decisions:** the pointer goes through ScummVM's `CursorMan` with its own
three-colour palette, so the backend draws and moves it and room palettes cannot
recolour it. On phones ScummVM defaults 2D games to *touchpad* mode (drag moves
the pointer, a tap clicks wherever the pointer is); with no visible pointer that
made taps land in the wrong place on the device. The engine therefore sets
`touch_mode_2d_games` in the transient domain (`direct`; `mouse` on Android,
which does not know `direct`) before `initGraphics()` and again when the running
game's options close, unless the user has chosen a mode: any mode stored for
this game, or one other than `touchpad` stored for all games. `touchpad` in the
general options is ScummVM's default, written back by every OK there. The intro
runs without a pointer, as the original does. `scripts/check_touch_mode.py`
checks the rule on the desktop.

**The setting alone does not reach the iOS app.** Its backend reads the key when
the graphics surface is made, at app start, in the launcher (`ios-graphics.cpp`
`initSurface`), before the engine runs. `scripts/patches/0002-ios7-dune-touch-mode.patch`
reads it again when the game's video mode is loaded and, if its value has
changed, in `applyBackendSettings()`. It also gives `<default>` in the game's
options a tag of its own; ScummVM stored it as `touchpad`, which then counted as
a choice for the game. Seen on the iOS 16.4 simulator with
`scripts/ios_touch/first-start.steps`: without the patch the first tap of a
fresh install goes to the unseen pointer, with it the tap lands on the row.
Android reads the key at surface creation and in `engineInit()`, also before the
engine runs, and needs the same change in its own backend. That is not written:
this project has no Android build to try it on.

**Bug to remember:** ScummVM backends repaint the pointer only inside
`updateScreen()`. The first pointer build called it only when a room was
redrawn, so on the device the arrow froze between room changes and felt broken
in both touch modes. The main loop now calls `updateScreen()` every frame; any
future loop that waits for input with the pointer visible must do the same.
Taps are written to `dune-ios.log` with their position and what they hit, to
separate touch-mapping problems from hit-zone problems.

## HNM video (first generation)

Verified byte-exact on all 37 CD videos and on the floppy `LOGO.HNM`.

- 16-bit-length chunks. The first holds the initial palette (same block format
  as sprite sheets, count 0 = 256, a lone "colour 0, count 1" block is skipped)
  and a frame offset table we do not need.
- Other chunks: optional tagged blocks `sd` (sound), `pl` (palette), `pt`, `kl`,
  `mm` (ignored), then one frame. Frame header: width bits 0-8, bit 9 =
  HSQ-packed, bit 10 = full frame (no x/y prefix), bit 15 = per-row 8-bit RLE
  (same scheme as sprites); height; mode (0xFF = colour 0 transparent). Width or
  height 0 = hold the picture.
- Pictures exactly 160 pixels wide are shown pixel-doubled (the CD's speech and
  cutscene videos, the logo backdrop); this is decided per frame.
- `sd` payloads concatenate to a Creative VOC file: 8-bit unsigned, 11,111 Hz,
  about 919 bytes per frame, so about 12 frames per second.

**Decisions:** audio paces the video (frame n is due when the audio queued
before it has played); silent videos run at 83 ms per frame, which is a guess.
The opening times its silent videos from the captures of the original (see
"The DOS CD's opening"). Video ids from 0x19 on, IRULAN among them, are not
doubled: the driver writes each of their 160 pixels once, at every other
column and row (CD `ccd7`, DNVGA entry 17 at `1aca`).
The "AD" codec that VAG's `hnm1dump` also handles is not implemented because no
file we have uses it. `PRT.HNM` (floppy) is not in this format; unknown.

## Music (HERAD)

Reference (AdPlug's HERAD player), output verified by capturing the mixer.

The plain `.HSQ` songs (`ARRAKIS`, `WORMINTR`, `MORNING`, ...) are HERAD version
1 for OPL2: header word 0 = offset of the 40-byte instrument records, word 1 =
0x32, up to 21 track offsets, loop start/end/count at 0x2C-0x31, speed at 0x32.
Tracks are MIDI-like (variable-length deltas; note on/off, program change,
aftertouch, pitch bend), one per OPL voice, played at 200 Hz. Instruments carry
"macros" that map velocity and aftertouch to operator levels and feedback, plus
transpose and pitch slides.

**Decisions:** AdLib was chosen because ScummVM's OPL emulator works everywhere,
including iOS; `.AGD` (AdLib Gold / OPL3) and `.M32` (MT-32) are unused. The
DOS CD's opening plays the original's songs (see "The DOS CD's opening"); the
floppy's and the game's own are still a placeholder (ARRAKIS afterwards).

**The position in a song.** A sixteenth is 6 events' ticks and a measure 96:
the CD keeps the measure at ds:dbce and counts 0x60 down at ds:dbd0, and a
cue is `measure * 16 + (0x60 - ds:dbd0) / 6`, measures from 1. The song
number is at ds:dbcb: 1 SEKENCE, 2 WATER, 3 WORMSUIT, 4 WORMINTR, 5 WARSONG,
6 MORNING, 7 SIETCHM, 8 BAGDAD, 9 ARRAKIS, 10 CRYOMUS. The 200 Hz step gives
the original's tempo (MORNING: 7.6 sixteenths a second in the captures).

## Intro

**CD** — the start is a script of 48 scenes, the credits, eight cards and the
arrival: see "The DOS CD's opening".

**Floppy** — the original has no intro videos apart from `LOGO.HNM`; the
executable composes everything from sprite sheets. `SEKENCE.HSQ` is a HERAD
song (its `HERAD` header and the floppy resource table say so), not a script.
The scene order, durations, transitions, sprite numbers and positions come
from swift-dune's scene code (reuse permitted by its author, 2026-09-22) and
were checked scene by scene against the recording
`RPReplay_Final1789852776.mov` (floppy release, logo to first map screen).
The port plays the whole sequence — 33 intro scenes from the Cryo logo to the
night flight, the credit roll, the nine narrated prologue cards — and lands
in the throne room. `intro.h` carries the timeline with the recording's
timestamps; `intro_scenes.cpp` holds one method per scene. Facts learned on
the way:

- Intro pictures are 320x152 at y=24; the prologue draws them at y=0 with the
  narration in rows 152-199: up to three lines of 9 px ending at row 189,
  x from 12, justified except the last line, colour 25 (STARS.HSQ entry 25,
  the orange d89028). The recording is stretched about 1.075 vertically, so
  SAL and swift-dune geometry is trusted over pixel measurements from it.
- The narration is COMMAND1 records 267-274 on floppy and 279-286 on CD; the
  engine finds the block by its first sentence ("In these times" / "En ces
  temps") instead of a fixed number.
- `INT02..INT15.HSQ` are CD-only stills; the floppy prologue ends with the
  night desert (DUNES under the night sky) and the palace stairs at dawn
  (SKY.HSQ record 8+3 blended towards 8+16).
- The prologue globe is drawn with the STARS palette in place: the map's
  colours 16-45 are the sun's yellows and browns there, so the planet looks
  flat gold, unlike on the map screen (whose palette is in `ONMAP.HSQ`).
- The globe renderer is dune-rust's: rotation 398*r rounded to a row table
  offset, tilt added to the lookup, centre (159,79); the colours are the VGA
  driver's two paths (see "SEE RESULTS: the globe's colours"). A wrong tilt
  sign produced a striped half-black ball.
- `DUNECHAR.HSQ`/`DNCHAR.BIN` (2304 bytes) = 256 widths + 128 ASCII glyphs of
  9 rows + the same 128 glyphs as a 7-row small set at 1408 (widths capped
  at 6). The panel uses the small set.
- Room markers index PERS.HSQ frames: Leto 0, Jessica 2, Thufir 4, Duncan 6,
  Gurney 8, Stilgar 10, Liet 12, Chani 14, Harah 16 (each odd frame is the
  second part of the figure before it, see "Both frames of a standing person").
  The throne room's Leto stands at marker 8.
- `DUNES.HSQ` and `DUNES2.HSQ` carry no palette: the desert scenes colour
  them from the sky palette (128-222) and paint the ground with colour 190.
- SIET.SAL rooms: SIET0 (0), SIET1 (1-12), BOTA (13); the water basin is
  room 12. PALACE.SAL: 10 balcony and 11 stairs are marker-only rooms drawn
  over BALCON frame 2.
- Night attack: the original's simulation (seeds 0x01d2/0x0273/0x7302, LCG
  primes 0x0e56d/0xcbd1, 14978 µs ticks, sky flash towards palette records
  53-55) is ported from Attack.swift/dune-rust in `attack.cpp`.
- Timings where swift-dune and the recording differ: the night flight lasts
  about 22 s in the recording (swift-dune: 60 s) and the port follows the
  recording; the credits keep swift-dune's 54 s.
- The worm call: SHAI.HSQ's animation tail is a stream of (sprite, x, y)
  triples separated by restore rectangles; 44 groups, each one frame at
  12 fps (about 3.7 s), then the empty desert holds and the scene fades at
  5.5 s, as the recording shows. Doubling the groups (swift-dune) makes the
  worm surface twice. Frames 0-5 are 4-11 px sand puffs on the horizon,
  drawn white here: which palette record colours them is not decoded.
- The first half is now one transcription of swift-dune's Intro.swift steps
  (LogoSwap, Presents, Stars planetsPan, DuneTitle, WormCall, Background +
  Character, Sunrise, the Chani/Liet steps) on the scene runner, which
  freezes the picture during transitions as swift-dune's Intro node does.
  Durations from the recording where they differ: Cryo logo 2.4 s (swift
  1.28), stars fade 2 s then still until 6.5 s, pan and growth 2.8 s, zoom
  into the planet 0.5 s; title pixelate 1 s, dunes still until 4 s, scroll
  4-7 s, letters 7.5-8.5 s, 15 s in all; worm puffs 3.5 s then the worm at
  12 fps, 8 s in all; Paul 5 s; sunrise palettes 2.5 s each; Chani close-up
  1.75 s, zoom-out and animation 6 s, Liet 3.5 s, Chani 4 s, Paul in the
  desert 4 s with a 1 s fade; the sietch fades in over 1 s.
- After LOGO.HNM the original shows the Cryo logo box (CRYO.HSQ 0-4 at
  113,15) for 1.28 s, flips it out horizontally in 0.3 s, flips in the
  Virgin Games logo (5 at 98,13; 6 at 98,118) and fades it after 4 s
  (recording 2.5-8 s; swift-dune LogoSwap.swift).
- Chani's close-up (68.75-70.5 s) cuts in hard from the sunrise, holds one
  frozen frame, zooms out in 0.25 s and only then animates; Chani, Liet and
  Chani again are hard cuts. A tap during the intro skips to the narrated
  prologue; one during the prologue skips to the throne room.

**Decisions:** every scene renders into a 320x152 view at 40 fps through one
runner (`FloppyIntro::runScene`) with the original's transitions (palette
fade, 4x4 dissolve); on dump and harness runs each scene renders one
representative frame instead so the check stays fast and deterministic.
`dune_floppy_start=<n>` skips scenes during development. The placeholder start
menu was removed (2026-09-22): the game lands in the throne room as the
original does, and the harness checks that landing.

## Dialogue and the book

Recovered from the CD executable (OpenRakis' `DNCDPRG_RECENT.ASM`), with
release-specific phrase banks verified below, and checked with Python
before the port was written. Implemented in `text.cpp`, `dialogue.cpp`,
`book.cpp` and the talk/book modes of `scene.cpp`.

- **Sentences.** `COMMANDx.HSQ` (commands, names, menu words) and
  `PHRASEx1/x2.HSQ` (dialogue lines; x = language) are offset tables of
  0xFF-terminated strings. Ids are 1-based; bit 11 selects the phrase files
  (`sub_1CF70` decrements first, then tests the bit). Which phrase file a
  dialogue entry uses depends on its position: the CD switches at Liet
  Kynes (zero-based character 6, `DIALOGUE+0x60`); DOS floppy and Amiga
  switch at Chani (character 7, `DIALOGUE+0x70`).
- **Codes inside strings** (`sub_18944`): 0x0D line break; 0xFE page break;
  0x80 hi lo another sentence; 0x81-0x8F a sentence whose id sits in the
  name table at data-segment word 0x11EB + 2n (sietch first/last name,
  Paul's Fremen name...); 0x91 n / 0x92 n a byte/word variable as a number
  (the phrases append a literal 0, so spice is shown in tens of kg);
  0xA0-0xCF literal; 0xD0-0xEF layout codes carrying 2/4/1 extra bytes;
  0xF0+ end of a nested sentence.
- **DIALOGUE.HSQ** is 17 characters x 8 lists of four-byte entries ending in
  0xFFFF: byte 0 = said (bit 7), repeatable (bit 6), mask bits (4-5),
  action (0-3); byte 1 + the top two bits of byte 2 = condition; bits 2-5 of
  byte 2 = book topic (floppy: 1 politics, 2 Paul on Dune, 3 spice, 4 the
  Fremen; DOS CD, bits 2-3 only: 1 Paul Atreides, 2 spice, 3 the Fremen);
  the low two bits of byte 2 + byte 3 = sentence number. Characters in
  group order: Leto, Jessica, Thufir, Duncan, Gurney, Stilgar, Liet, Chani,
  Harah, the Baron, Feyd, the Emperor, a Harkonnen prisoner, the smuggler,
  two Fremen, and 16 = messages/the book's encyclopedia (list 7). The said
  flags mutate the table, which is why saves carry it (4600 bytes).
- **CONDIT.HSQ** (`sub_1A396`, dune-rust `crates/condit`): 707 expressions
  over the first 256 bytes of the data segment: operand, then (operator,
  operand) pairs to 0xFF; operators with bit 7 bind tighter and are resolved
  afterwards from the oldest on. Comparisons give 0xFFFF; `<`/`>` are
  unsigned, `<=`/`>=` signed. Variables seen: 0x2A story phase, 0x28 Fremen
  troops working for us, 0x0E/0x10/0x12/0x14 character bitmasks (met, with
  Paul, in the room, talking to), 0xFC a constant true (gates every
  self-introduction, the "Nothing to say" fallbacks and the book's first
  paragraphs), 0xEA the pending message number.
- **A conversation** (`loc_19472`, `sub_19F9E`, `sub_1A03F`): selecting a
  character sets the met/talking-to bits and starts at list 0; the first
  entry whose condition holds and which is not (said, non-repeatable, in the
  mask) is shown page by page; then its action runs and it is marked said;
  the search continues after it, and when a list ends the next one follows
  while the list number is not a multiple of four. Actions: 6 ends the
  conversation after the line, 11 story phase + 1, 12 next chapter
  (phase & ~3) + 4, 14 counter 0xC2 + 1 (each once); 1/2/7 set the answer
  flag 0x47A5, 3 a scripted scene, 4/5 the bargaining menu (Duncan and
  the Emperor's spice / a smuggler: ARGUE, ACCEPT, REFUSE, WHAT ?; the talk
  waits for the choice), 13 the map, 8/9/15 speaker effects, 10 an extra
  portrait set: `a25b` looks the line's number up in the table `ds:197c` and
  arms a set that `9ab4` plays, with or without a sound driver. It is not the
  lips of a voice, which come from the recording itself ("The mouths" below).
  The engine does nothing with action 10. Event 8 (seg000:a125, disassembled from the raw
  bytes after the table at cs:a107) switches on the speaker ds:47c4:
  Jessica (1) raises Paul's contact range ds:1176 (1 -> 30 with charisma
  + 10, then + 20 per line; ds:0a bit 1 set: charisma + 40 and no limit;
  ds:d5 = 0x80 - range / 6 below 100, else 0); Duncan (3) seg000:2239,
  Stilgar (5) arms the Water of Life scene (ds:227e = 0x2ccf), character 12
  clears the hidden bit of the place ds:11ce points at, the smugglers (13)
  seg000:2388. Event 9: Duncan 24ee, Stilgar 2d2c, smugglers 2419. Event
  15: Jessica ds:f5 + 1, Duncan 24a3. Events 3, 8, 9 and 15 run each time
  their line is spoken (sub_1A03F calls them before it tests the said bit).
  Leto at phase 0 therefore says: "I'm the Duke Leto Atreides, your
  father.", "My son, we must mine the spice as soon as possible...",
  "We've spotted three troops of Fremen around the palace..." and stops.
- **Portraits.** The character sheets' animation header places the bust at
  (0,0) of the view, 148-256 px wide. The sheet of speaker n is resource
  n + 2. Which of its sets play depends on the face's variant, below.
- **The image-group table** after the animation header has size / 2 entries
  and every one is a group: a set's byte b is group b - 2, taken as
  `word[(b - 2) * 2]` with no upper bound (floppy `a597-a5be`, read; b = 1
  is the prefix of a 16-bit index). Every DOS portrait sheet refers to its
  last group (SMUG's body in set 5, FRM2's and FRM3's set 16, PAUL's sets
  16-17). The engine counted one less and drew the group before. It counts
  them all on the DOS floppy and CD (2026-12-24). The Amiga keeps the old
  count, which looks wrong there too: its code takes the same word with no
  bound (hunk 0 `d692` and `d7f8`, read), and its sheets' sets name their
  last group (the sheet walk on the Amiga data counts 2-6 clamped
  references on nine of them). Not changed, and not compared with an Amiga
  picture. `scripts/check_portrait_sheets.py`
  walks every set and frame of the 18 sheets on a release (floppy: 144
  sets, 6365 frames; CD: 181 sets, 7066 frames, no image outside its
  sheet), and damaged copies of the floppy sheets.
- **Faces and their sets** (floppy `9c1e-9c74`, CD `9123-9178`; playing
  `a3e3-a418` and `a4b0-a534`, CD `994f-9981` and `9a1d-9a7a`; read). The
  variant is ds:4327 (CD ds:47d0).
  - A smuggler (speaker 13): the first name of the current village >> 1,
    plus 1. A Fremen (14) or a chief (always speaker 15, ds:42c8 picking
    which): his troop's head FRM1-3 by id % 3 and (id / 3 mod 15, or 17 for
    FRM2 and FRM3) plus 1. In phase 0xc8 a chief has variant 0 and, as
    speaker 15, FRM2's sheet. Everybody else: 0.
  - Variant v > 0: set v - 1 only. Speaking plays it from frame 32 on;
    silent is its frames 0-31.
  - Variant 0: speaking takes one of sets 0-3 at random (ds:0 & 6); silent is
    set 4, Chani's set 5 from phase 0xc8. The captain's cuffed hands move
    both five sets on.
  - A silent face moves: every 16 ticks, one time in sixteen (rng & 0xf18
    with a variant, & 0xf38 without), 8 frames of the silent set from the
    low byte (a multiple of 8), and it keeps the last one.
  - On the CD, the sets after these serve the voices (`9ab4-9b07`, only with
    a voice playing; not traced to the engine. What the engine moves with a
    voice is in "The mouths").
- **The mirror** (floppy `129d-12dc` and `12df-131c` with `7a6`, CD
  `0edb-0f45`; read). MIRROR sprites 0 and 1, the portrait or portraits,
  then sprite 2, the gilt frame, over them. Paul's sheet is shifted by
  nothing while Chani does not travel (ds:10 bit 7). When she does, she is
  drawn first, 15 rows lower, and he 45 columns to the right. As it opens
  each plays a set to its end: Paul his own set (the variant's) from frame
  32, Chani one of sets 0-3; after that both move as silent faces do. The
  stream is drawn until its 0xff whatever the budget ds:4325 says
  (`a47e-a4a1`), so Paul's opening is 32 frames, not the 4 that ds:42e3 = 1
  would suggest. The engine drew Paul 86 to the right and no Chani; it now
  follows this on both DOS releases, the movement in real time only.
  `explore-21-mirror` is 0.00 % in the view (before: 44.45 %).
  `scripts/check_mirror.py` composes both pictures from the game files; with
  Chani the state is constructed (ds:10 patched into a save the engine
  wrote) and no original picture of it was compared.
- **In the engine** (`portraits.cpp`, DOS floppy and CD, 2026-12-24): these
  rules; before, every smuggler wore the first face, a Fremen or chief spoke
  with another troop's set, and a named face rested on set 0. The engine
  takes the named talking set by page, not by the random word, plays one
  pass of the talking set, and draws its idle movement from its own random
  numbers, in real time only. The smuggler's face in the first village
  Paul trades in equals the original's but for the mouth
  (`smugglers-trade/t-01-hello`). The Amiga keeps what it drew.
  `scripts/check_portrait_sheets.py` checks the 234 faces the rules can ask
  for and a real-time idle movement (floppy).
- **The book** shows the journal: the lines heard that carry a topic, by
  topic (`sub_1A03F` records character << 11 | entry index), under "And the
  Duke said to Paul:" (COMMAND 230 + character, floppy; 242 + character, DOS
  CD). The Amiga and Sega CD books still add the encyclopedia paragraphs of
  character 16 list 7 whose conditions hold, and set them in our layout
  (9-row font, 14 lines, ink colour 94). BOOK.HSQ: cover 0-2, parchment tile
  3 (33x29), ornament 4, drop capitals A D E L O P S T U (5-13), film strip
  faces 14-25. The DOS CD is described below.

**Decisions:** the dialogue text is wrapped to the command box's five rows
and continued with a tap when longer, since the original's justified
layout routine (`sub_18B11`) is only partly read; harness and dump runs
draw the rest pose so frames stay deterministic; the intro line is said
once per character because it is not repeatable in the data.

### The DOS CD's book and journal (2026-12-24)

Read in DNCDPRG.EXE (seg000 offsets). "Seen" means compared with the
original's captures (captures/cd-explore) or saves; the rest was read only.

- **Rows** (aed6, af26; menu ds:2032): ALL TOPICS (COMMAND 226, zero-based),
  Paul on Dune, spice, the Fremen (228-230), Close book (227, b18b). Rows
  without a page are grey (af00). Seen.
- **Recording** (a05e-a08d): after a line's action, an entry with topic bits
  0x0c that was not said before is written as `character << 11 | entry index`
  at cs:[ds:11bd], a zero word after it (a087). Actions 11 and 12 (a219, a235)
  first call b17a, which records the first true line of character 16 list 7.
  The floppy's mask is 0x1c. The CD's journal holds exactly the said entries
  with these bits, each once (checked on 12 saves of the original). A new game
  starts with 0x8456 and 0x8457 (entries 4442 and 4446), cursor 0xae.
- **Saves** (b454, b4a0): the 0xa2 bytes of the body after the map bits are the
  journal (cs:aa); the cursor ds:11bd is in the data segment. The book stops at
  the zero word, what follows in cs is program code. An older engine save of
  the CD has cursor 0xaa, or only the journal of an original save it came
  from: the engine adds the said lines that are missing, and with no journal
  at all the true encyclopedia paragraphs, which it used to show.
- **Page** (b039-b103): one journal line a page, header and sentence set as a
  balloon (8e16) between x 60 and 270 (descriptor ds:2265), 10 rows a line. A
  speaker's header ends in a carriage return, which stays (88f1 and 8944 copy
  it, b13d-b140 overwrite only the terminator with a space), so the header
  stands on its own line (read; no capture has such a page),
  centred in rows 10-142, colour 100; the first letter is a capital from the
  sheet if it is one of ADELOPSTU (d0ff; the pen moves by cs:d0da: 33, 30,
  28, 33, 25, 24, 24, 23, 31); the ornament halfway to row 140; the line's
  number in the journal at (306, 3), small font, colour 83; after the first
  line its topic (COMMAND 258 + topic) at (250, 139). Only the sentence's first
  page. Seen: the first page; no capture has a later one or a topic title.
- **Panel** (18ba, records ds:1b8e): the companions' boxes are off, the compass
  box holds ICONES 33 alone. Seen.
- **Clicks** (d6b7: first record wins, x0 < x < x1, y0 < y <= y1): (21,
  161)-(42, 186) the page before (afc7), (43, 161)-(63, 186) the next (afb5),
  each over its whole height; the rest of (0, 154)-(92, 200) and the compass
  frame (255, 162)-(295, 192) close. The panel's book record (24, 155)-(69,
  176) is off while the book is open: opening copies table ds:1c56 over
  records 0-3 (af26, d7ad, d795), which gives record 3 (ds:1b10) no flags,
  and a record without flags is skipped; closing copies ds:1c36 back (d75a).
  The floppy's memory in the explore captures shows the same: the record has
  flags 0x80 in the room and 0 with the book open. The page itself takes no
  click; the engine also turns by its halves, for fingers.
- **Turning** (afb5-b02c): the cover opens at the page last seen (ds:11bf, a
  journal address, saved); a topic row shows its first line and does nothing
  without one; before the first matching line comes the cover (b024); past the
  last one the CD plays video 0x14, CREDITS.HNM, behind the panel
  (b006-b01e), and "previous" returns. The engine plays it in front until it
  ends or is tapped away (read only). The floppy instead rolls the production
  credits over the sky and the dunes (see "A page of the book"). Every turn shows the panel's two pictures and the page
  curl (see "The transitions between pictures").
- **Film strip** (b103-b122, b254, b1ee): the journal words 8456, 8457, 8459,
  0884, 1939, 845c, 2199, 2a3a, 845d, 3a79, 8461, 08ae (ds:2426) have BOOK
  frame 14 + k (28x12) three times at (6, 5), (6, 17), (6, 29), and the record
  (0, 4)-(40, 46) (ds:1c28) plays IRULAN, SEQA, SEQL, SEQM, SEQP, SEQG, SEQJ,
  SEQK, SEQI, SEQD, SEQN or SEQR.HNM with its sound until it ends or a key or
  click. The strip was seen; what it plays was read only. b1ee draws no
  subtitle.
- A debug key in b270 (cee8 == 0x2f) fills the journal with the ten clip words.

### The words in a floppy balloon

- **The line layout** (floppy `CS:99d3`, CD `8e16`, the same code). Each
  word takes its width and a 6-pixel gap; a line's leftover is shared among
  its gaps (advance and remainder). A carriage return ends a line: floppy
  `99f6` commits it, then `99f9-99fe` sets its gap to 6 with remainder 0.
  The end of the page (`9a31`) does the same for the last line (`9a38`,
  `9a3d`). The CD does this at `8e39-8e41` and `8e74-8e80`. Only then does
  the test run (`99ad` on the floppy, `8df0` on the CD): a line with words
  and an advance of 0x1e or more clears the justify bit, and no line is
  justified. The last line and the carriage-return lines therefore never
  switch justification off for the page.
- **Evidence.** The captain's greeting (the floppy capture cp-10-greeting,
  `scripts/check_floppy_balloon_text.py short-last-line`): the original's
  first two lines end at x 262 and the last at 136; before the fix the engine
  ended the first two at 247. Leto's greeting in a new game (the floppy
  capture explore-16-leto-1.png, `check_floppy_balloon_text.py greeting`):
  the original's first line ends at x 278; before the fix the engine ended it
  at 266.
- **A line break with no word before it makes an empty line** (floppy
  `99f6 -> 9a5b -> 9a84-9a86`; CD `8e39 -> 8e9e -> 8eca-8ecc`). The record has
  no words, takes a row and is counted in dh, so it also counts for the box's
  height. The engine had dropped it. The troop's report on the map (PHRASE12,
  22 and 32, phrases 259 to 265) is laid out with such lines. Duke Leto's
  "Gurney Halleck has disappeared!" page has one (the floppy capture
  c13-06-jcome, `check_floppy_balloon_text.py empty-line`): replayed from the
  day route's save, the engine's view differs from the capture only at Leto's
  mouth.
- **Run.** `scripts/check_floppy_balloon_layout.py` runs the original's
  `99d3` and `99ad` in the emulator and `layoutSubtitleLines`, compiled from
  `scene.cpp`, on the pages of PHRASE11 to PHRASE32 at the widths 136, 144,
  152 (balloons) and 148 (troop popup): words per line and gaps are the same
  in all 10888 page and width states, 101 of them with an empty line. Before
  the empty lines were kept, those 101 differed. This includes the two pages
  once listed here as unexplained (PHRASE11 phrase 14, PHRASE22 phrase 221).
  Codes that expand to names and numbers were given made-up words. The 51
  pages with a 0x06 are left out: the original draws what follows in its
  small font (the thoughts in brackets, c2-17-f6), and the engine does not.
- **Built.** `layoutSubtitleLines` takes `dosRules`: the DOS floppy balloons
  and the DOS CD strip apply the rule above before the test. The Sega CD
  keeps the old order (not checked). `drawTalk` gives the CD strip the page
  itself, so its carriage returns end lines as they do in the original; the
  Sega CD still gets the joined lines. The four pictures that change in
  `dune_regress.py verify` (floppy-leto-1, floppy-leto-3, the CD's
  scene-jessica and stillsuit-chief-2) have their first lines justified
  again; no other picture changes.
- **Not established.** The Amiga is not touched (it lays out without this
  function). The CD's justification is read from its code and has no CD
  capture of a short last line here.

- **The troop popup's line** (floppy `8745-878b` for the popup, `98bb-98db`
  and `9b7c-9b8a` for the line; CD `7a1e-7a64`). The popup over the map is
  ds:1912 (5 to 232, 67 rows) with a frame in colour 0xf5. Its line goes
  through the balloons' layout and drawing with the descriptor at ds:289c:
  x + 0x49, y + 3, 153 by 63, margins 0 left, 5 right, 0 top and 1 bottom,
  justified, centred, in colour 0xf0. So the lines a carriage return ends are
  not justified and empty lines take rows. The engine had wrapped it on its
  own: every line but the last justified, 4 columns further right, a lighter
  ink, no frame, and the popup 1 column right and 3 wider. The DOS releases
  now use the original's layout; the Amiga and the Sega CD keep theirs.
  The head box (61 square at x + 4, y + 3) takes its colours from its record
  (floppy ds:191c, CD 18f3): frame 0xf5 and fill 6 on the floppy, fill 0xe4
  on the CD (read; the floppy value also in the chapter 9 captures). The
  engine had filled both with 0xe4 (2026-12-24,
  `check_map_place_panel.py`).
  `check_floppy_balloon_text.py troop-report` and `troop-line` compare the
  text with the captures c8-10-ask2 and c8-10-ask1. In the whole popup the
  differences left are the chief's eyes and mouth. The word "none" or the
  icons beside "Equipment:" come with the line's event 7 (next section) and
  are drawn since 2026-12-24. The CD popup was run, not compared with a
  capture.

- **Where the box stands** (floppy `9cc3-9ccf`, `9ada-9b30`). The speaker's x
  in the table at ds:28fe is stored into all three descriptors at ds:2884. The
  box and its ICONES 0x1c tiles start at that x, the right edge is clipped at
  320, and the margins are 40 left, 16 right, 16 top and 16 bottom
  (`a77a-a78c`). The portrait is drawn over the left margin, so no room shows
  between the speaker and the box. The engine had started the box 28 columns
  further right; the words and the tile phase were already right and have not
  moved. Compared over the whole view (rows 0-151, six bits a channel) with
  explore-16-leto-1, cp-10-greeting, cp-13-row1, cp-16-chani and c2-17-f1 to
  f7: the differences left are mouths, eyes, the mouse pointer, the random
  choice of the box's size (another random seed matches it) and one line of
  c2-17-f6, "(... Could he be the One?...)", which the original draws in its
  small font (control code 0x06 in the phrase; the engine ignores it).
  `scripts/check_floppy_balloon_text.py` compares a strip at each box's left
  edge with the original's. The CD's voice-off balloon was not touched.

- **Letters below the space** (floppy `9a99-9a9d` for the width, `97e0-97e2`
  for the drawing; CD `8ee3-8eeb`). The DOS renderer counts and draws every
  byte from 0x15 as a glyph (the CD from 9). The German text keeps its letters
  with umlauts and its sharp s there (0x15, 0x16, 0x19 to 0x1b, 0x1e and 0x1f
  in PHRASE31 and PHRASE32 of both releases; the English and French phrases
  have none). The engine had dropped them ("Wste" for "Wueste" with its
  umlaut). Run: `check_floppy_balloon_text.py german-letters` and a German
  replay of the troop's report on the floppy; no German capture of the
  original was made, and the CD was read, not run.
- **How many lines a balloon takes** (floppy `CS:9947-99ab`). The three
  descriptors at ds:2884 are tried in order; a page fits a balloon when its
  lines times 10 plus the top and bottom margins (ds:42df, ds:42e1) is less
  than the balloon's height. The talk setup stores the margins before the
  text is drawn (`a77a-a78c`, reached through `a750`, which a talk click
  calls at `9f3f`): 40 left, 16 right, 16 top and 16 bottom, so the test is
  the engine's lines times 10 plus 32. A random bit (`998d`) may promote a
  fitting page to the next balloon. When no balloon holds the page, the
  tallest (97 rows) is used with its vertical margins cleared (`997b-9980`),
  until the next setup stores 16 again. The paths for ds:4247, ds:431b = -1,
  ds:c6 and ds:28d5 (`98bb-992d`) take a descriptor of their own and skip
  this test. The first draw (`96ea-970e`) then lays out and draws every line
  of the page; its vertical centring (`9758-9776`) takes the spare height and
  clamps it at zero. So on
  the DOS floppy a page is not split for its height, and the engine's
  `bubbleLines` returns the page's own line count there (eight lines stay for
  the other releases, which share the function).
- **Evidence.** The Fremen's stillsuit page (Tuono-Tabr, phase 3, Log 3 of the
  original save) is nine lines. The original's capture c2-17-f3.png shows
  all nine in one balloon; the engine before this change showed eight and
  sent "at your neck." to a second balloon. With the change the nine text
  rows of the engine's first balloon have the same rows and right edges as
  the capture (`scripts/check_floppy_balloon_text.py nine-lines`). The
  synthetic nine-line page of `scripts/check_floppy_dialogue_paging.py`
  shows its first and last lines on the first click. The original's memory
  beside that capture (c2-17-f3.ds.bin) holds top and bottom margins of 0;
  beside the other balloons of the same talk (c2-17-f1, f2, f4 to f6) it
  holds 16 and 16, and the six-line page of c2-17-f5 is in the tallest
  balloon. The original's own `a750` and `96e3`, run in the emulator on the
  pages of the plain English phrases of PHRASE11 (eight random seeds each),
  put every six-line page in the tallest balloon with margins of 16.
- **A balloon still open** (ds:42f5 set on entry) does not split a page
  either. Each drawn line takes 10 from ds:42e4 (`984d`), which is therefore
  0 after a whole page, so `9701-9705` never keeps the old balloon: `9875`
  closes it and `96e3` starts again with the whole text.
- **The vision talk is a balloon too** on the DOS floppy: the speaker's x
  (`9cc3`, the table at ds:28FE), the three descriptors with their random
  step up and the margins above. The engine drew a box of its own,
  (152,17)-(317,102), with the words 159 wide; it now takes the talk's path,
  and for the saboteurs' chief the balloon is (116,16)-(316,102) with the
  text from x 156, 144 wide. The original bends each frame with the dream
  wave; with that wave taken off the engine's frame, the balloon (x 160-311,
  y 17-100) matched sabm-1-message and sabm-2-later pixel for pixel (449 and
  456 pixels differed before). `check_floppy_balloon_text.py dream` reads the
  balloon from the log. The CD keeps its subtitle strip.
- **Small letters inside a sentence.** Dialogue code 0x06 selects the 7-row
  font and 0x08 the 9-row one, for measuring (floppy `9abf-9ad5`, CD
  `8f0d-8f23`) and for drawing (floppy `97e8-9810`, CD `8bf6-8c17`); the glyphs
  are top-aligned in the 10-row line. The font holds until the next code or
  until a line is said again (floppy `a792` selects the large one). Only
  asides use them: "(Could he be the One?)" and the like, 12 sentences of
  PHRASE11 and 5 of PHRASE12 on the floppy, three of which return with 0x08.
  `SentenceBank` keeps the codes on DOS and starts every small word with one.
  Compared: ch09 c09-01 and `check_floppy_balloon_text.py small-thought` (the
  four rows of the original's balloon). The CD was read, not compared.
- **The other codes below 0x15.** The floppy takes one as an ink colour
  (`9801-9806`). The CD draws every byte but space, 0x0d, the font switches
  0x06 and 0x08 and the colour swap 0x01 (`8bee-8c41`; widths `8edb-8f13`
  count 0x09 and above). Its languages 5 and 6 write their accented letters,
  the inverted marks and the degree sign there (0x09-0x14 in COMMAND and
  PHRASE, glyphs in DNCHAR.BIN), so the DOS CD keeps every byte from 0x09;
  the engine had dropped them ("lleg a Dune" for "llego a Dune" with its
  accent). COMMAND3 entry 49 (a German troop line) has an 0x09 too and draws
  it. Run: `check_cd_book.py letters` (Spanish).
- **Not established.** The measuring font is not reset between the two
  layout passes (`995d`, `99a7`), so a page that ends small and is stepped up
  to the next balloon is measured partly small in the original; read, not
  run, and not reproduced. The German ten-line page is laid out whole, but no
  capture of it was made.

## The story systems

`story.cpp` (World) and `story_scene.cpp` (GameScreen) carry the Emperor's
spice shipments bargained with Duncan, the COMM room's messages, the vision
queue, Paul's first vision in the open desert, Stilgar's Water of Life and
the scripted " Continue..." scenes. The rules, from the executable read with
capstone (the OpenRakis listing drops some instructions), are in
`notes/research/gameplay-rules.md`. The scene scripts are read from the
player's executable: the phase-scene handler's immediates (seg000:a1f7) and
the map lesson's bytes (0e 10 ff) locate them on both releases.

**Decisions:** the ornithopter parked in the desert and the scenes'
transitions are not drawn (the shipment journey and the COMM receiver are,
see "The shipment journey" and "The COMM room"); the scenes skip themselves
in dump and harness runs unless started directly (`dune_story_setup`, the
story regression scenarios). The desert offers TAKE AN ORNITHOPTER as a row,
standing for the parked ornithopter's hotspot. The final attack chooses its
troops but does not march them: troop movement is not built.

## The CD intro, flights and approach clips

The CD's opening has its own section ("The DOS CD's opening"). Irulan's
narration in it (seg000:cefc: IRULAN.HNM) takes the subtitles of IRULn.HSQ,
n = the language, 1 English: a sprite sheet of 29 lines drawn centred at row
190 from the first to the second frame of each pair in the table at ds:35a8
(seg000:cf4b).

In the game the CD flies over the MNT clips (travel_select_flight_video,
seg000:4ec6): MNT1 sand, MNT2 sand to rock, MNT3 rock, MNT4 rock to sand, the
next chosen at each clip's end from the terrain six cells ahead (low nibble
>= 8 is rock); the arrival plays the place's approach clip (SIET, PALACE,
FORT; travel_arrival_landing_sequence, seg000:488a). None of these videos has
a palette: the SKYDN.HSQ record of the hour colours them (its last 16 colours
at 240, the panel's frame), and ORNYPAN.HSQ's 20..31 colour the minimap; the
CD loads no ONMAP.HSQ here (`drawCdFlightView`, `playArrivalVideo`). The original also waits
for MNT1 to come round before the approach clip; built 2026-09-30 (see "The
CD flight's clips").

## Location staging and room-entry lines

The dialogue conditions read a location block (ds:4c-0x9c, ds:f7, ds:ca-e6)
that `prepare_location_data_for_condit` (seg000:331e) stages: the place's
names word, status, density, water, stock, free-equipment mask, troop counts,
forces and nearest places with compass points. The engine stages it on room
entry, per period and with each troop (`World::stageLocationForConditions`).
A room move marks the place visited (status bit 4, ds:25, ds:26) and, with
pending_room_action 5, the first person with a topic-4 line says it
(`roomEntryScan`, seg000:35b4); travel arrivals scan too. The scan before
leaving a room (ds:23 = 1, seg000:36d3) is described under "The room-leave
scan"; which troop's figures a scan stages is under "Whose figures a scan
stages".

## The ecology route and the end

`ecology.cpp` holds the live map (MAP.HSQ with its stage bits, shared by the
map renderer and the saves), the wind trap, bulb and irrigation jobs, the
vegetation discs that turn the land Atreides and take fortresses, the daily
growth, and MODIFY EQUIPMENT. The flights check the Harkonnen zone, arrival
at a hostile place kills Paul, and the Baron's hall (room 2 of the Harkonnen
palace) plays the final scene with FINAL.HSQ and the cast. Rules and sources
in `notes/research/gameplay-rules.md`, "Ecology".

**Decisions:** the ending is the same for both routes, as the binary and the
dune2k players say (the details and the floppy's palace takeover: "The
end-game paths"). Not built at the time: troop marches (GO & SEARCH FOR EQUIPMENT, built
2026-09-29, see its section; the final attack's march), battles and the night attack, so the palace garrison
cannot yet be removed in play and the green route ends at the arrival rule
unless the garrison is gone; the SEE RESULTS globe colours (built 2026-09-29); the credits'
portrait scenes (the cast is listed on black). The wait before the final
scene's pictures is a " Continue..." instead of timed fades.

## Troops at war, worms and the final attack (2026-09-25)

Implemented in `troops.cpp`, `battle.cpp` and `scene.cpp` from the CD 3.7 disassembly; the full spec with formulas is `notes/speedrun/battle-worm-spec.md`.

- **Random numbers.** Battles use the executable's two LCGs (`e3cc`: $s \leftarrow 0\mathrm{xcbd1}\,s+1$; `e3b7`: $0\mathrm{xe56d}$), seeded from the clock and not saved, so reloading a log rerolls a battle, which the speedrun relies on. `dune_rng_seed` pins them for checks.
- **Marches** (`84a6`, `8308`, `8604`, `8357`): 7 sub-steps at the order, then 4 a period (8 with an ornithopter); arrival within 7 cells. Arriving at a hostile place makes every hired troop there attack (`83fd`); a marching troop always travels, even one refusing to work (`6c92`-`6ceb`).
- **Strength** (`342d`, checked against the disassembly): $S=\min(255,\lfloor bM/256\rfloor)$ with $b=\lfloor \min(255,2m+a)\,p/16\rfloor$ and $M=1+2k+4l+8w+16t$. The balance (`33d9`) saturates: at half the Harkonnen strength it is 4 of 256.
- **Battles**: one roll per attacking troop per period (`739e`); MASSIVE ATTACK is one roll repeated up to 16 times with no time passing (`7317`); Paul's presence adds 30 motivation, and losing with him there kills him (COMMAND after "You know what?", 2 records on). A won fort gives its whole equipment row as free stock, its Harkonnens become recruitable freed Fremen (slots below 8), and it becomes a sietch two days later (`6e20`).
- **Harkonnen captain**: a defeated Harkonnen troop at a fort stands in room 3 as character 12 (`316e`); before he speaks he stages the nearest hidden fort within 30 (`932e`), measured as $\max(\lvert\Delta\mathrm{lng}\rvert \gg 8,\lvert\Delta\mathrm{lat}\rvert)$ (`5274`), not in row cells.
- **Worms**: CALL A WORM (greyed before phase 0x4f), GO THERE RIDING A WORM once `ds:0a` bit 6 is set; the first ride is phase 0x50 (+40 charisma); no ornithopter is taken and no Harkonnen zone is checked (`4182` runs for the ornithopter only).
- **Final attack** (`ds:c2`), all from the dialogue data: 1 when the last fort falls; Thufir's COME WITH ME answer (topic 5, action 0x0e) 2; his STAY HERE answer (topic 6) 3; Gurney's entry line with Jessica, Thufir, Gurney, Stilgar and Chani in the room (`w[12] & 0xb6`) starts the council scene cs:12db, whose Thufir line makes it 4; any Thufir line with 10 000 men and atomics training at locations 2-4 makes 5 (`1243`); Stilgar's question, ACCEPT, action 9 marches them and makes 6; the palace falls on the first attack period with no roll (`73a9`, 7).
- **Engine corrections found on the way**: a new job writes the whole occupation byte (`6aea`, it clears captured/moving/not hired) and shows its skill class in the troop's lines (`6b06`); the per-job troop counts are `dx + 1 + job` for both sides (`34d9`-`3504`, `ds:66` counts military training); a verb's answer is one line whose action counts before the gate is read (`95e2`-`95f7`); rallying the `ds:1178`-th troop opens phase 0x4c (`66e1`); a flight spots any findable hidden place (villages too) and only with someone travelling with Paul (`40f9`, `4101`); a village of appearance 0x21 has the smuggler in every room (`3157`) and its record is staged (`2318`); the smugglers' event 8 opens phase 0x3c (`2388`); walking into a room sets `ds:23 = 5` for the entry lines (`3f27`).

## The navigation panel, outdoor colours and the desert walk

The details, with addresses, are in `notes/desert-walk-spec.md`. They were
checked against a DOSBox-X recording of a desert walk in the floppy
release.

- **Navigation panel** (floppy `329F`). Inside a room it shows box 33 with its
  lit exits; the red dot appears only in the Atreides palace. Room 1 shows box
  34. The desert and villages show box 35 with all four arrows. Scripted scenes
  blank the box with colour 240. Exits 0x80..0xFA are doors the story has not
  opened yet: they are never lit.
- **Outdoor panel colours** (floppy `3B13`). A SKY.HSQ record holds 95
  colours: 80 for the sky (128..207) and 15 for the panel (240..254). That is
  why the panel turns blue-grey, orange or purple outdoors with the time of day.
- **Walking out** (floppy `422C`, `B4CC`). An exit 0xFB..0xFF leaves the place
  on foot. Each arrow then moves 1/256 of a latitude row north or south, or one
  longitude unit east or west, so on foot Paul can only walk back into the
  place he left. He arrives in room 1 when the fine latitude is 0 on the place's
  cell and longitude. The sun's glare (SUN.HSQ) shows at steps 20, 36 and 52.
  At step 68 Paul faints: five periods pass and he wakes in the palace
  (room 10) or the sietch (room 2), with `ds:E7` raised. There is no TAKE AN
  ORNITHOPTER on foot.
- **Landscape** (floppy `57FA`, `5A8D`). Up to 29 rows of DUNES3 dunes and
  rocks are placed by an LCG seeded from the position
  ($\mathit{seed}_{n+1} = 58733\,\mathit{seed}_n + 1 \bmod 2^{16}$) and
  projected with $T[z] \approx \lfloor 256/z \rfloor$. The place's building
  (DUNES2) appears at depth $\mathit{fine}+1$.
- **Where the landscape is drawn.** It is used for the walk and for a landing
  in the open desert. Sietch and fortress entrances are drawn over it at the
  place's own position (floppy `3C5C`). The sand fill starts at y 77, colour
  191.
- **Not yet done:**
  - the decay of `ds:F4` when time passes.
- **Harvesters** are drawn over the landscape: see "Harvesters in the desert".
- **The CD's desert** is not this landscape: see "The CD's open desert" below.

## The ornithopter: cockpit, steering and sightings

Details are in `notes/orni-cockpit-spec.md` and `notes/orni-flight-spec.md`. They were checked against the DOSBox-X captures `duneprg_003.png` to `duneprg_005.png`.

- **Destination screen** (CD `430b`). TAKE AN ORNITHOPTER opens the cockpit instead of the full-screen map:
  - ORNYPAN 0 and 1, then the flat map in the window (81,45)–(241,134), then ORNYPAN 2's green grid on top;
  - "SELECT DESTINATION ON MAP" typed out one glyph per 0x18 ticks (the capture's "0" is the O of ON);
  - the blinking ICONES 0x4c ornithopter, the orange scroll pad, and a single Cancel row.

  The DOS releases print it in colour 0x61 and the name under the pointer in 0xfe, at pen (0x55, 0x22), 4 lower in the cockpit (CD 45e8-45fe and 4670-468a, floppy 4e04-4e17 and 4e89-4ea3). What 0x61 shows follows the DAC: the floppy has ONMAP.HSQ loaded (227,0,0), the CD the sky record of the view (215,109,97 by day). The CD opens ORNYPAN.HSQ and not ONMAP.HSQ for this window, so ORNYPAN's 20..31 colour its map, here and in the worm's window (439f; captures/worm-ride-cd cdw-02, cdw-12; 2026-12-24). The panel below the worm's window keeps the hour's 240..255 on both.

  A tap in the window takes off at once; the GO THERE step is gone. Cancel returns to the pad or to the desert. CHANGE DESTINATION reopens the same screen during a flight and re-aims the flight.
- **Route** (IDA `sub_7E87`, seg000 `5FB7`; `World::travelStep`, `compassAngle`, `unitsPerCell`). It was checked step by step against the original's memory.
  - Before every step, a homing flight re-aims from the current position (`7E4C`, `7DB4`).
  - The heading splits into a major component of 0x20 and the in-octant remainder (`7E19`). Both are scaled by the units per cell at the latitude: round(65536 / cells in the TABLAT row), which matches ds:43C7 on all 99 rows.
  - The latitude's fraction (ds:11D9) starts at 0x80. A step moves at most one row.
  - A flight arrives when its map cell is the destination's.
- **Free flight** (floppy `51C7`). A desert point picked in the cockpit sets a fixed heading, and the flight never lands there.
  - The rows are BACK TO STARTING POINT, TOWARDS NEAREST PLACE (from phase 0x32) and CHANGE DESTINATION.
  - The compass shows the steering arrows ICONES 42/43/44. A press turns the heading by 4 units, and so does every 50 ticks of holding. The fraction resets to 0x80 and the landscape pans 4 px.

  A homing flight shows SKIP TO DESTINATION and CHANGE DESTINATION over a dark compass. The check runs (dump and fast capture) still land at the point.
  - A worm ride to a point is a free flight too: 4944 (floppy 51c7) sets ds:11cb with no vehicle test, and 4709-4711 give the worm's travel mode 8 bit 1, so rows (2fd7-301d) and compass treat it as flying. The engine gave it the place rows, a dark compass and a landing until 2026-12-24 (`scripts/check_dos_worm_flight.py`, captures/worm-ride-cd cdw-12-t12).
- **Flight landscape** (IDA `76CA`, `7AC2`, `7833`). The desert walk's object engine is used with DUNES.HSQ and perspective height 0x48. The original's memory was dumped every 80 ms of a palace → Carthag-Tuek flight on Spice86, and this model reproduces:
  - its object ring (ds:1989) row by row;
  - its seed (ds:20E3) at every step;
  - its screen: 1 % of landscape pixels differ, which is the mouse cursor.

  In detail:
  - The take-off takes the first step. The rows are then laid out in 5 groups of 8 (z 1–40). Group g is seeded lng ^ lat (the latitude as a word) at the position g register-steps ahead.
  - Every 80 ms a frame: the objects move one step nearer and a row of 4 comes in at $z=40$.
  - The first frame already brings a step, then every 8th frame. The step's row still uses the old seed.
  - After a step, the seed is lng ^ lat five register-steps ahead, with the heading re-aimed from the new position. The picker comes from that cell's map byte, so the dunes and rocks are the terrain the route is about to cross.
  - `scripts/check_flight_landscape.sh` compares the engine's seeds with the original's (`tests/regression/flight-seeds-floppy.txt`).
- **Sightings** (floppy `4353`, `3924`). The check needs someone travelling with Paul (ds:10). A findable place counts when it is in the 9×9 block and within 135° of the heading; the last one found wins. It is marked discovered and the flight homes on it at once. The companion then speaks PHRASE12 0x1A0 in the ORNYCAB cabin, with the place's kind and side substituted. The single row is GO TOWARDS THIS PLACE. The old GO TOWARDS / RESUME FLIGHT choice is gone.
- **Globe access.** The planet at the bottom left of the flat map opens the globe and its game menu, as in the original. The box's top edge under Paul's head (92..229 x 152..159) also opens the globe, on the map. In a room the DOS CD original does nothing there: a click at (160, 155) one second after EXIT MAPS (captures/cd-regression-original, autoplay.log at 27000 ms; the next picture, cd-globe.png, is the throne room unchanged). The engine still opens the globe from that edge in a room, which is a known difference kept on purpose, a quick way to the game menu on a phone; the floppy's room case has no capture and was not read. A click on the head itself, in the view, does nothing, as in the original (the widened zone round the head was dropped on 2026-09-28).
- **Save files** read raw. A save begins with the game time, so a time such as 0x0178 writes `78 01`, a valid zlib header, and `openForLoading()` returned an empty stream. The speedrun check found this after the route timing changed.
- **Not yet done:**
  - the zoomed-globe renderer (`b6c3`) that draws the cockpit window and the minimap at a finer scale;
  - hover labels in the cockpit;
  - the take-off blink of the chosen label;
  - the CD's two-way side split and its " WHAT ? " row.

## The zoomed map window, the spice-density overlay and the save slots

These were checked pixel by pixel against the original on Spice86. Both programs loaded the same save and made the same clicks.

- **The zoomed window** (map_draw_zoomed_globe, windowed mode: CD `b6c3`, floppy `sub_D467`/`sub_D490`). One map row per screen row, one cell per pixel.
  - Each row is centred on the column `longitude × cells >> 16` of the centre.
  - The top row is `latitude − (h − 1) / 2`; the latitude is clamped to ±(0x56 − h/2).
  - Terrain pixels are `(cell & 0x0F) + 0x10`.
  - Place markers are ICONES 0x3A + kind; a sietch beyond the contact range (ds:1176) takes +5. Paul is ICONES 0x4C at (x − 13, y − h).

  It draws three screens:
  - the ornithopter cockpit's window: 99% of pixels match, with a click resolving to the nearest marker within 9 px;
  - the flight minimap: (204,4)–(316,60) in a four-ring border, with the trail (ICONES 0x2F), destination (0x2E) and position (0x30). It recentres when the position leaves x 0xD6–0x131, y 0x0A–0x35. ORNYPAN's palette stays installed through the flight and colours it. It matches within 28 of 7,936 pixels;
  - the SEE SPICE DENSITY overlay.
- **The spice-density overlay** (floppy `sub_80B0`, CD `542f`). It matches in 99.98% of pixels.
  - The panel is ONMAP 0x8D (170 × 108) at (75,15), with the window at +(5,7), 160 × 89, centred on the map's position.
  - The window shows MAP2.HSQ's spice-field ids through build_spice_density_xlat: backdrop 0x70; a known place's field is 0x75, or 0x50 + density/16 once prospected.
  - A pixel shows only where it equals its right and lower neighbours (vga_draw_landscape), so the fields show outlines. The last row is backdrop.
  - Over it: the markers, Paul, and an 80 × 40 dotted box (colour 0xFB, pattern 0x5555, starting with a gap) round the view's centre.
  - The legend reads "SPICE DENSITY", "−", the shades 0x50–0x5F in 3 × 5 squares, and "+".
  - The row keeps its name and toggles the overlay; the panel's close box also closes it.
- **Save slots.** The original's Log 1 is DUNE21S1.SAV, Log 2 is S2, and the two "last entering" logs are S3 and S4. The engine used S0–S3.
  - The DOS programs write the last two themselves, on a step through a door (floppy `41d3-4208`, CD `3f72-3fa7`; save routine `b269` / `b389`): S3 when `ds:0b` is 1, Paul standing in the landing view, and S4 on the first step inside a place whose status bit 0x10 is not yet set, after setting it. Both hold the room the step starts from. The engine writes them at the same two points (not in a speedrun bot run, which keeps checkpoints in slot 2); on a phone they are what is left when the system ends the app. `scripts/check_autosaves.py` walks from a new game to Carthag-Tuek and in, and loads "LAST ENTERING NEW SIETCH".
- **Still to do:** the curved edges of the window near the poles (map_globe_edge_insets).

## The prospectors: the map lesson and MOVE TROOP

Built from the floppy disassembly (`sub_A5E5`, `sub_ACC0`, `sub_AD0A`, `sub_AE22`, `sub_9D05`, `sub_B05B`) and the CD decompile (`8064`–`84a6`). The lesson and the pick screen were compared with the speedrun video, which is the CD release. Spice86 draws this popup as noise, so there is no pixel capture of the original. `scripts/check_prospector_lesson.sh` replays it from the original's chapter 3 saves.

- **The lesson.** SPECIALIZE IN SPICE for the Carthag-Timin prospectors (troop 3) answers with a list-4 line whose action is 3. Below phase 0x14 that runs scene `0x12f8` (bytes `0e 10 ff`) over the troop popup, one step per " Continue...":
  - action 0x0E raises the density popup and speaks list 7's next line ("Here, take this map of the planet");
  - action 0x10 drops the popup and speaks the next line;
  - 0xFF gives the orders menu back.
- **The popup over a troop.** Over a troop's contact popup, the density popup is at ds:426C = (0x5C, 0x1E), and at (0x5C, 0x0E) when the contact popup is in the lower half. It is drawn after the contact panel, so the text keeps a two-line area (0x19 high).
  - Instead of Paul's ornithopter it shows the troop: ICONES 0x36 at $(x, y-h)$, where the troop stands or, while marching, where it is.
  - It shows the troop's route: dotted lines, colour 0x0C, pattern 0x5555, clipped to the window. They run from the troop's position through its destination, or through the prospectors' queue.
- **MOVE TROOP** (floppy `8d7a`, CD `8064`) keeps the contact popup and raises the density popup.
  - Captions: COMMAND 0x4A, "Show me where you want me to go..."; for the prospectors, the next one, "Show me 3 sietchs where you want me to go next...". The engine's command table is 0-based, so these are the ASM's 0x4A/0x4B minus one.
  - A tap picks the nearest marker within 9 px on the popup's window.
  - Any other troop goes straight to the done path. Its menu is only Cancel.
- **The prospectors' queue.** The queue is ARRAY_PTR_Location_prospector_destinations: CD ds:11D3, floppy ds:11E0. It holds three place offsets, and the fourth word, 0, ends the list.
  - MOVE TROOP copies the queue to a working copy (ds:4274, with its count at ds:4294).
  - The menu is ADD A DESTINATION (greyed unless the count is 1 or 2), GIVE NEW DESTINATIONS (empties the working copy), Done and Cancel. ADD itself does nothing; the next pick appends.
  - A pick must be a sietch (appearance < 0x20) or a place with status bit 3. A fourth pick starts the list over.
  - The third pick commits after a 0x32-tick beat.
- **The done path** (`8214`):
  - The prospectors store the working copy; an empty head cancels.
  - The acknowledgement is list 4, with ds:23 = 0x0B, or 0x10 when the troop is already there. It is spoken with the destination staged as the troop's place.
  - A line with event 2 drops the gate, and no march starts. For the prospectors at work, this is "As soon as we finish prospection here, we'll leave for …". Otherwise the order issues and the map's main menu returns.
- **Marching on.**
  - `troop_issue_move_order` sends the prospectors to their queue's head, first dropping heads already reached.
  - On arrival the head is dropped (`8357`).
  - When a place is prospected, or already was (status bit 6), the prospectors march to the next head (`9d5f`). With none left they stop and report.
- **Harness.** A `periods N` step passes N game periods. The clock is otherwise stopped in harness runs.

### The recruitment bonus (2026-12-23)

When the prospectors (troop 3, record `ds:08e0`) are hired by WORK FOR ME,
the original adds `0x18` to the troop's motivation (record byte `0x15`, so
`ds:08f5`) and to `ds:36`, the value staged for the conditions. The code is
`CS:a0e7-a0f5` (`cmp si,08e0h; jne a0f6; add byte [si+15h],18h; add byte
[36h],18h`), after the successful rally at `CS:a0dd`, the only call of the
rally routine (`CS:7468`). The same bytes are in the CD program (seg000:962a-9634,
DNCDPRG.EXE offset 0x982a) and the Amiga program (0d034-0d042, the record
compared with 0x1b1e2). Only the floppy was replayed.

Established: the original chapter-2 save (DUNE21S1.SAV) played through the
chapter-3 clicks gives, in the original's dumps, motivation `0x10` and `ds:36`
`0x10` at Timin's room entry (`c3-12-timin-in`), and `0x28` for both after the
recruitment (`c3-13-timin-work`). The troop and place tables of `c3-13` equal
those of `c3-14-timin-room`. The engine had `0x10`; the bonus was the only
difference in the troop table. Why it matters: prospecting lasts
`(spice << 4) / (motivation + skill)` (floppy `CS:7e53`, CD seg000:70ea), so
with skill 14 a prospecting run takes 30 against 54 units.

The engine adds the bonus in `GameScreen::workForMe`, after a successful
`rallyTroop` for troop 3, and not in `rallyTroop`, which the story setups and
the speedrun bot also call. Both additions are 8-bit and have no limit. The engine leaves out the Sega CD
program, which was not checked.
`scripts/check_dos_recruit_and_range_rules.py prospectors-motivation` replays
the chapter-3 clicks from the chapter-2 save and compares the saved tables
with `c3-13`.

Not established: the Amiga and the CD were not replayed (the code is the
same); whether the bonus can come a second time (the troop is hired once).

## GO & SEARCH FOR EQUIPMENT (2026-09-29)

Traced in the CD 3.7 executable (capstone on `DNCDPRG.EXE`; the dune-chani names) and in the floppy image (`DUNEPRG.unpacked.bin`, offsets as in the image). Built in `troops.cpp` (`searchedEquipment`, `searchEquipmentHere`, `equipmentSearchTarget`, `startEquipmentSearch`, the `troopArrive` branch) and `scene.cpp` (`searchForEquipment`, `troopReaction`, the class menus). Checked by `scripts/check_search_equipment.sh` and the fidelity scenario `search-equipment`.

- **The row.** It is not only the ecology troop's order: it heads all three class menus of CHANGE TROOP OCCUPATION (`menu_map_troop_dialog_change_troop_occupation`, CD `69b3`, floppy `774d`):
  - spice troop ds:216e (floppy 27d4): GO & SEARCH FOR EQUIPMENT, SPECIALIZE IN ARMY, SPECIALIZE IN ECOLOGY, Cancel;
  - army troop ds:2182 (floppy 27e8): GO & SEARCH, ESPIONAGE (greyed while ds:e2 >= 0x1e), SPECIALIZE IN SPICE, SPECIALIZE IN ECOLOGY, Cancel; on espionage ds:219a (ATTACK, Cancel) instead (ATTACK is the job 6 order of this one troop, see "MODIFY EQUIPMENT and ESPIONAGE on the map");
  - ecology troop ds:21a6 (floppy 280c): GO & SEARCH, ASSEMBLY WIND-TRAP, SPECIALIZE IN SPICE, SPECIALIZE IN ARMY, Cancel.
  - The first entry is greyed below phase 0x10 (`69f6`-`6a02`, floppy `7790`-`779c`), in every class; every SPECIALIZE IN ECOLOGY (entry 0x77) is greyed until Kynes is met, ds:0a bit 5 (`6a07`-`6a23`).
  - The engine's spice menu had "Spice Mining" / "Spice Prospecting" rows, which the original does not have; it now has the original's rows. The army menu's greying arguments were swapped (ESPIONAGE and ECOLOGY were never greyed); fixed.
- **What is looked for** (the three handlers, CD `776d` spice, `7734` army, `775c` ecology; floppy `84d1`, `8498`, `84c0`): the first item the class lacks, in this order. Item numbers are the equipment bit's position (troop byte 0x19, bit 7 = item 0):
  - spice: a harvester (0), then an orni (1);
  - army: krys knives (2), laser guns (3), weirding modules (4), atomics (5);
  - ecology: bulbs (6).
  - With all of them the troop answers with ds:23 = 0x0F, "I have all the equipment I need!" (list 4, condition 685), and nothing else happens.
  - The item's name goes to subst_id_0c (CD ds:1203 = 0xE8 + item, floppy ds:1210 = 0xDC + item: "a spice-harvester", "an orni", "some krys", "several laser-guns", "weirding modules", "atomics weapons", "some bulbs"), the placeholder 0x8C.
- **CD only: taken at home** (`77d7`, then `7d81`). The CD first looks at the troop's own place: if the free count there (`7f27`: the place's stock at +0x14..+0x1a less what its troops hold) reaches 1, or 2 for an orni at Paul's place (ds:1150), the troop simply takes it: its bit is set, ds:3d/3e/3f are staged as MODIFY EQUIPMENT's tail does (added, removed, 0x40 for an orni taken where Paul is), and it answers with ds:23 = 0x0C ("Glad to have some Krys knifes. My men will appreciate it.", "I'm sure that we'll do a better job with this harvester!"). The floppy has no such step (`84e4` goes straight to the search).
- **Where it goes** (`7f90`, floppy `8ca1`): the nearest place, over the location records from 0x138 (the two palaces are never searched) to the 0xFFFF end, that is:
  - known (status bit 7 clear), not a fortress (type < 0x28), not the troop's own place;
  - closer than 50: $d=\max(\lvert\Delta\mathrm{lng}\rvert \gg 8,\ \lvert\Delta\mathrm{lat}\rvert)$, compared by low bytes; a village (type >= 0x21) counts $d/4$;
  - with the item free there (`7f2a` into ds:4c60), less one for each troop already marching there for the same item (`8018`: moving, occupation bits 0-1 = 3, +04 the place, +0c not the place, +0e's low byte the item), and less one orni at Paul's place before phase 0x50 (`804c`);
  - ties keep the first place in table order.
  - None: ds:23 = 0x0E, "I don't think I can find some bulbs available in all of the places around here." (condition 684), no march.
- **The order** (`77a9`-`77c5`, floppy `8504`-`8520`):
  - `6a33` (floppy `77cd`) sets the occupation to class | 3 (3, 7 or 0x0B) through `troop_apply_occupation_choice` (`6a89`): the reaction line ds:23 = 0x0A ("OK!", condition 666; troop 5 before phase 0x2c refuses: "I don't want to move my troop. I was born here, you know.", 632; also the fortress-turning, sick and repairing refusals). A refusal takes the job back (see "A refused order" below) and stops here. Accepted in the army or ecology class, the troop drops its harvester bit (`6abf`).
  - Troop +0e = item | bit << 8, +0c = the place left, then `troop_issue_move_order` (`84a6`) to the target; then NO MORE ORDERS (`8770`): the map's main menu.
  - The prospectors (troop 3) are sent to their queue's head by `84a6` instead (`848f`), or nowhere when it is empty: an original quirk kept.
  - A new MOVE TROOP while searching clears bits 0-1 (`84b8`-`84c4`): the search is dropped.
- **The march** is the ordinary one (`8308`, `8604`): 7 sub-steps at the order, then 4 a period (8 with an orni), arrival when the gap is under 7 cells (the longitude gap in cell units of the row).
- **No motivation cost.** In `84a6` (floppy `91a2`) the defence check, the refusal to march into a place under attack and the motivation cost ($-3$, `6f93`) all sit behind `cmp byte [si+3], 6` (`84d2`, floppy `91ce`): they are for a troop whose occupation byte is exactly 6 (attacking). The engine applied the cost and the refusal to every march; fixed in `World::issueMoveOrder`. Confirmed on Spice86: troop 1's motivation stays 29 through the whole search.
- **At the place** (`8357` → `83a7` → `841f`, floppy `9053` → `90a3` → `911b`), when it is friendly and not under attack (otherwise it arrives as any troop and may fight):
  - the free count there (`7f27`; the arriving troop is not linked) decides: one left, the place's count drops by one, the troop's bit is set and +0f (the bit) is cleared;
  - either way +04 = +0c: the troop turns back at once, still marching, and the rest of that period's sub-steps are lost. It never stops at the searched place.
- **Home again** (`844d`, floppy `9149`): bits 0-1 are cleared, so the class's first job restarts (0 spice mining, 4 military training, 8 irrigation; `6ad4`), and the troop is linked and its items counted at its place as on any arrival (`83bc`).
- **What the troop says.** No message is queued on the return. Over the map (list 2, sentence mask 0x20):
  - going out, "My troop is going to - to search for some bulbs." (condition 504: bits 0-1 = 3 and ds:2c != ds:44);
  - coming back with it, "My troop is going back to - with some bulbs." (505: ds:2c == ds:44, ds:46's high byte 0);
  - coming back without, CD "My troop is going back to -. You asked us to find some krys. We didn't find any." (506), floppy "... We didn't find some krys available.".
  - ds:44/46 are troop +0c/+0e, staged by `31f6`, which also stages placeholder 0x83 = 0xE8 + +0e's low byte (the engine now stages it too).
- **Reaction lines repeat.** `troop_present_reaction_line` (`7bb9`/`7bbe`) presents through `96f1` → `9f8b`, which forces the sentence mask to 0x20; list 4's entries have no bit 5, so a said line is never skipped. The engine used mask 0x80 for list 4 (MOVE TROOP's acknowledgement and SPECIALIZE IN ...), so a second "OK!" never showed and the popup kept the previous line; all three now use 0x20.
- **The original, on Spice86** (a Spice86 capture of the original, floppy, from the chapter 12 saves: day 3, phase 0x15; the fidelity scenario `search-equipment` with `tests/fidelity/saves/day3-ch12`):
  - Carthag-Tuek's troop 1 (spice mining, no equipment), GIVE ORDERS TO TROOP, CHANGE TROOP OCCUPATION: the menu is GO & SEARCH FOR EQUIPMENT, SPECIALIZE IN ARMY, SPECIALIZE IN ECOLOGY (greyed, Kynes not met), Cancel.
  - GO & SEARCH at game time 0x25: occupation 0x43, +04 = place 15 (troop 5's sietch, 12 cells east, one free harvester), +0c = 0x250 (Carthag-Tuek), +0e = 0x8000; the map's main menu returns, with GIVE ORDERS TO TROOP greyed (no troop left where Paul is).
  - Home by game time 0x2b (about 6 periods): occupation 0, equipment 0x80; place 15's harvester count 1 → 0, Carthag-Tuek's 0 → 1; motivation 29 throughout.
  - The engine's run of the same script takes the same place and item and comes back with the harvester (`Troops:` lines). The scenario scores 77.6 %; the losses are the outdoor palette at the palace front and the sietch exterior (58 % and 12 %, unrelated to this order) and the map's icons (88 %: the original draws the marching troop's icon).
- **Engine decision:** ds:1150 (the place Paul is at or last left) is not kept by the engine in memory; `currentLocation()` (ds:7) stands for it in the orni rules (`77e6`, `804c`). A DOS save writes it from there ("A save made in the open desert").
- **Not done:** the same harvester drop (`6abf`) on a plain SPECIALIZE IN ARMY / ECOLOGY is still not transcribed in the engine's `kRowSetOccupation`.

## The smugglers' trade (2026-09-29)

Traced on 2026-09-29 in the CD 3.7 executable (OpenRakis' `asm/cd/DNCDPRG_RECENT.ASM`, `sub_1xxxx` = seg000:xxxx) and in the floppy image (`notes/temp/dune_scummvm_engine_20260916/results/DUNEPRG.unpacked.bin`, capstone 16-bit, offsets as in the image). The dialogue data was read with `scripts/dune_dialogue_dump.py` (CD `data/DUNE.DAT`; floppy `data/floppy/*.HSQ`). The trade was captured on the original floppy under Spice86.

### Addresses

In this block the floppy code is the CD's moved by +0x318. The data segment is the same up to ds:1156. From ds:1158 the floppy's block is two bytes shorter, and from ds:11c0 it is thirteen bytes longer (`World::ds`).

| What | CD | Floppy |
| --- | --- | --- |
| Stage the village's smugglers (`init_room_persons` → at a place of appearance 0x21) | `2318` | `2630` |
| Copy a record's fields for the conditions | `235f` | `2677` |
| Smuggler event 8: phase 0x3c, the roll, the date, the next offer | `2388` (the offer `23a5`-`23d4`) | `26a0` (`26bd`-`26ec`) |
| ARGUE's price cut | `23d5` | `26ed` |
| The purchase | `23e6` | `26fe` |
| Smuggler event 9 (a bare `retn`) | `2419` | `2731` |
| Menu ACCEPT / REFUSE / ARGUE | `241a` / `2432` / `2453` | `2732` / `274a` / `276b` |
| Common tail: ds:9f, ds:1a + 1, the walk goes on | `2496` → `loc_19472` | `27ae` → `9f3f` |
| Duncan's event 8 (offers, then the bill to present) | `2239` (bill pick `2253`) | `2551` (`256b`) |
| Duncan's event 9 (agreed offer, or the bill paid) | `24ee` (pay `2517`, flags `252d`/`2541`) | `2806` (`2829`, `283f`/`2853`) |
| Dialogue actions 4 / 5 (the bargaining menu; party ds:476d = 0 / 1) | `a244` / `a248` | `aa2d` / `aa31` |
| The talk walk: at the end of the lists, speaker 13 starts again | `194b9` | `9f83` |
| New day: stock refill | `1ca5`-`1cd9` (in `sub_11C46`) | `1fe9`-`201c` |

| Variable | CD | Floppy |
| --- | --- | --- |
| The six smuggler records, 17 bytes each, 0xff after the last | ds:10d8 | ds:10d8 |
| The current record | ds:10b4 | ds:10b4 |
| The number of goods on sale | ds:1141 | ds:1141 |
| The item's word (placeholder 0x83, subst_id_03) | ds:11f1 = 0xE8 + item | ds:11fe = 0xDC + item |
| The region's word (Duncan's bill line) | ds:11f7 | ds:1204 |
| Spice spent today | ds:1172 | ds:1170 |
| Stock at the start of today | ds:1170 | ds:116e |
| The place where Paul is | ds:114e | ds:114e |
| The speaker | ds:47c4 | ds:431b |
| The bargaining party (0 Duncan's own offer, 1 a smuggler's bill) | ds:476d | ds:42c9 |
| The walk's sentence mask | ds:47c2 | ds:4319 |

#### The record (ds:10d8 + 17·k)

| Byte | Meaning |
| --- | --- |
| +00 | the village's first name (the place's byte 0; all six villages are "-Pyons", place byte 1 = 0x10) |
| +01 | haggling tolerance (0: "I never haggle") |
| +02 | flags: 0x08 visited once; 0x20 bill argued, 0x40 bill refused (Duncan's menu); both cleared by a new purchase |
| +03 | the day of the last offer (event 8) |
| +04..+08 | stock of goods 0-4: harvester, orni, krys knives, laser guns, weirding modules |
| +09..+0D | the price of goods 0-4: $(b \mathbin{\&} 0x7F) \times 2$ batches of 10 kg; bit 7 = restocked when sold out |
| +0E | the unpaid bill (word, batches of 10 kg) |
| +10 | the day of the last purchase |

The initial records (identical in every floppy dump before any trade; region numbers from the place's first name):

| Record | Region | +01 | Stock H O K L W | Price in kg (R = restocked) |
| --- | --- | --- | --- | --- |
| 10d8 | 1 | 0 | 1 2 0 2 2 | 600 R, 1500 R, 200, 800 R, 2500 R |
| 10e9 | 3 (Tuono) | 1 | 1 2 0 2 1 | 600 R, 1500 R, 200, 800 R, 2000 R |
| 10fa | 5 (Oxtyn) | 3 | 1 1 0 0 1 | 1000 R, 1980 R, 200, 800, 2000 R |
| 110b | 6 | 2 | 0 2 3 2 2 | 800, 1600 R, 300 R, 1000 R, 2500 R |
| 111c | 9 | 3 | 2 1 0 0 1 | 1000 R, 1600 R, 200, 800, 2200 R |
| 112d | 11 | 6 | 1 1 2 1 0 | 1200 R, 1800 R, 200 R, 800 R, 2000 |

ds:1141 is 3 at the start: only harvesters, ornis and krys knives are on sale. The Duke's death (phase 0x4c, `sub_11166`) adds laser guns, and phase 0x5c (`sub_111b3`) adds weirding modules. The engine already does both increments (`world.cpp`).

### The rules

```text
stage (2318), on every room draw at a place of appearance 0x21 (init_room_persons 3166):
    rec = the record whose +00 == place byte 0;  ds:10b4 = rec
    ds:1c = rec+02; ds:20 = bill; ds:1f = bill ? today - rec+10 : 0; ds:1d = rec+01
    ds:1e = rec+02 & 8 ? today - rec+03 : 1;  rec+02 |= 8
    ds:9d = 0 (no offer);  ds:9f = 0
    item word = base + ((ds:0 & 7) mod ds:1141)        # ds:0 = the rolling random word

smuggler event 8 (2388), "Well, let me see if I have something for you...":
    phase 0x3c;  ds:9e = rand & 3;  rec+03 = today;  ds:1a = 0
    i = item - base; up to two wraps: i = i + 1 (mod ds:1141) until rec+04+i != 0
    if found: item word = base + i;  ds:9d = (rec+09+i & 0x7f) * 2      # else ds:9d stays 0

menu (speaker 13; any other speaker just sets ds:9f = 1/2/3):
    ACCEPT: rec+02 &= 0x9f;  p = ds:9d, ds:9d = 0;  ds:20 += p;  bill += p
            if bill == p: ds:22 += 1 (one more smuggler with a bill)
            rec+10 = today;  rec+04+i -= 1;  (ds:114e)+0x14+i += 1     # into the village's own stock
            ds:9f = 1
    REFUSE: if rand & 7 == 0: ds:9e |= 0x10, ds:9f = 3                 # "Eh! ... losing money!"
            else ds:9d = 0, ds:9f = 2                                 # he looks for something else
    ARGUE:  r = rand & 3
            if r == 0: ds:9e |= 0x10                                  # "Eh! ... losing money!", same price
            else: ds:9e = (ds:9e + 1) & 3
                  if (r & 1) + ds:1a - rec+01 >= 0: ds:9d = 0         # "Forget it!" (or "I never haggle")
                  else: ds:9d -= ds:9d >> 3                           # the price cut
            ds:9f = 3
    then ds:1a += 1 and the talk goes on after the line that opened the menu.

new day (1ca5): r = one timer-random word
    for each record while +00 < 0x14, if visited (+02 & 8):
        for i = 4 .. 0: if stock[i] == 0 and price[i] & 0x80: r = rol(r, 2); stock[i] = r & 3

Duncan (character 3, list 2), event 8 (2239): the offers, then the bill:
    ds:20 = 0; ds:9f = stock ? 3 : 0; ds:1a = 0
    rec = the record with a bill and no 0x60 flag whose purchase is the oldest (today - +10 largest),
          else the next record after ds:113f that has a bill (ds:113f = it); none: no bill
    stage rec (235f); region word ds:11f7 = rec+00
Duncan event 9 (24ee), after his answer line:
    party 0: ACCEPT/0 = the Emperor's offer agreed (engine duncanAccept)
    party 1: choice < 2: stock ds:a0 -= bill, spent today += bill, bill = 0, ds:22 -= 1
             choice 2:   rec+02 = rec+02 & 0x9f | 0x40      (refused)
             choice 3:   rec+02 = rec+02 & 0x9f | 0x20      (argued: "you have more important things")
```

The price cut is $p \leftarrow p - \lfloor p/8 \rfloor$. From 600 kg: 530, 470, 420 kg.

With tolerance $t$ (+01) and $a$ menu choices already made in this offer (ds:1a), an ARGUE that is not the 1-in-4 "Eh!" lowers the price only while $(r \mathbin{\&} 1) + a < t$. A tolerance-1 smuggler therefore cuts at most once, on the first ARGUE with an even roll. A tolerance-0 smuggler never cuts: every ARGUE ends the talk with "I never haggle over the price" (condition 454 CD / 451 floppy, action 6).

Payment is never taken at the village. Every purchase is on credit. The bill is paid only through Duncan, from the palace stock.

#### The talk walk

When the lists run out, the walk (`194b9`) starts again, but only for speaker 13. It goes back to his list 0 with the sentence mask 0x20 (`ds:47c2`). His first line (flags 0x20) then stays said, while all his other lines are repeatable. So the talk runs until a line with action 6 ends it. Otherwise it keeps coming back to "let me see" (`ds:9d == 0`), the offer (`ds:1a == 0`), a price line (`ds:9e` 0-3) or "Eh!" (`ds:9e & 0x10`). After a menu choice the walk goes on after the line that opened the menu (`loc_19472`: `ds:47ba`, the saved position).

The item's name comes from placeholder 0x83 (subst_id_03, the same word a searching troop's lines use). On the floppy the price is printed by `0x91 0x9d` "0 kgs" (byte ds:9d, then a literal 0). The CD lines carry no price: none of the CD code reads ds:9d except the conditions.

#### Smuggler lines (character 13, list 2; CD condition, floppy condition)

| # | Condition | Action | Line (CD / floppy) |
| --- | --- | --- | --- |
| 1 | 1 / 1, once (flag 0x20) | – | "Here you are, the best place on Dune to buy all kinds of equipment..." |
| 2 | 440 / 437: at Oxtyn-Pyons (ds:4e = 0x510), phase > 0x47 | – | "another village on the Fish's Tail" |
| 3 | 441 / 438: bill, 1-2 days old | 6 end | "I prefer that you pay my last bill before I deal with you again." |
| 4 | 442 / 439: bill, 3+ days old | – | "I don't want to do business with you..." |
| 5 | 443 / 440: the same, ds:e2 < 0x32 | – | "...no problems getting paid by the Harkonnens." |
| 6 | 442 / 439 | 6 end | "Don't waste my time!" (so line 7 is never reached) |
| 7 | 444 / 441: the same, ds:1e < 5 | – | "...I will give you another chance." |
| 8 | 445 / 442: ds:19 = 0, visited today | – | "It seems I see you very often, these days." |
| 9 | 446 / 443: ds:19 = 0, 6+ days | – | "Good to see you, it's been many days." |
| 10 | 447 / 444: ds:9d = 0 | 8 | "Well, let me see if I have something for you." |
| 11 | 447 / 444 | 6 end | "I have nothing to trade at the moment..." |
| 12 | 448 / 445: offer, ds:1a = 0 | 4 menu | "I have [item] for trade. (floppy: You can have it for N kgs of spice.)" |
| 13-16 | 449-452 / 446-449: ds:9e = 0..3 | 4 menu | the four price lines |
| 17 | 453 / 450: ds:9e & 0x10 | 4 menu | "Eh! [item] of the highest quality! At this price, I'm losing money!" |
| 18 | 454 / 451: ARGUE, tolerance 0 | 6 end | "I never haggle over the price." |
| 19-21 | 455-457 / 452-454: ACCEPT, ds:1a < 2, < 4, else | 6 end | "You've got a deal..." / "OK! So, it's always possible..." / "You're a tough guy..." + "It's yours now. Send someone to pick it up..." |
| 22 | 458 / 455: ARGUE with ds:9d = 0 | 8 | "Forget it! Do I have something else for you?" |

Duncan's bill lines (character 3, list 2; CD 198-206, floppy the same numbers):

- "Ah, one moment, I have received some kind of bill" (ds:22, action 8 → `2239`).
- "A smuggler from the [region] region is claiming a payment of N kgs" (flags & 0x60 = 0). Variants: 0x20 "I've already told you about it...", 0x40 "are you still refusing to pay...".
- "we only have N kgs in stock... We can't pay him right now." (stock < bill).
- "Do you want me to send N kgs to this smuggler?" (bill ≤ stock, action 5: the menu with party 1).
- "OK that'll be done." / "I hope he'll wait." / "I understand that you have more important things to think about now." (ds:9f = 1/2/3, action 9 → `24ee`).
- Also Duncan's "I've been told about another village in the east, south of [place]" (condition 169) needs ds:22 = 0.

#### Moving between villages and days

The smugglers never move: each record belongs to one village for the whole game (+00). What changes over the days is:

- the stock, refilled on each new day for goods marked with price bit 7 that are sold out, once the village has been visited;
- the goods on sale (ds:1141, at phases 0x4c and 0x5c);
- the lines, through the bill's age (ds:1f) and the days since the last offer (ds:1e).

The item offered first cycles from a random start (ds:0 at the room draw), and each new offer takes the next item in stock.

### The original, captured (floppy, Spice86)

the maintainer's Spice86 captures of the original. `dsx.py` prints the trade variables from a checkpoint's `.ds.bin`.

- **`run1-village`** (`village-save.script`): day-route-v1 chapter 15's Log 1 (Ergsun-Timin, day 4, phase 0x2c), the flight to Tuono-Pyons, saved in Log 2 → `saves-village/`.
- **`run-e`** (`trade-e.script`), from `saves-village` Log 2, day 5 slot 0. Stock 22 (220 kg). Record 10e9, tolerance 1, ds:1141 = 3.
  - **Offer.** "let me see" makes the offer: harvester, ds:9d = 60 (600 kg), ds:9e = 3. Then "I have a spice-harvester for trade. You can have it for 600 kgs of spice."
  - **ARGUE → "Forget it!"** ds:9d = 0, so the next offer is picked in the same line: orni, 150 (1500 kg).
  - **ARGUE on the orni → "Forget it!"** The harvester is offered again, ds:9e = 0.
  - **ARGUE on the harvester → the cut.** "Hmm... I don't like to haggle over the price but I'll cut the price down to 530 kgs of spice": ds:9d = 53, ds:9e = 1, ds:1a = 1.
  - **ACCEPT.** "Ok! So... it's always possible to come to an agreement" (ds:1a = 2), then "It's yours now...". The record becomes `03 01 08 04 00 02 00 02 01 9e cb 0a a8 e4 35 00 04`:
    - the harvester stock is 0;
    - the bill is 0x35 (53);
    - the purchase day is 4.
  - **After ACCEPT.** ds:20 = 53 and ds:22 = 1. Tuono-Pyons' place +0x14 (harvesters) goes 0 → 1. The stock ds:a0 is unchanged (22).
  - **STOP TALKING.** The room redraw restages the record: ds:1e = 0, ds:9d = 0 and ds:9f = 0.
  - Saved in Log 1 → `saves-after-trade/`.
- **`run3-accept`** (`trade-b.script`): ARGUE → "Forget it!" → orni 1500 kg → ACCEPT. Bill 150, the orni count 1 → 2. A view click after the talk ended starts a new talk: "let me see" → the harvester again, the same day, with a bill open (ds:1f = 0).
- **`revisit-50` / `revisit-70`** (`revisit.script`): `saves-after-trade` Log 1 with the game time **patched** (`dune_save_patch.py --set 2=50,00` / `70,00`):
  - day 6 (ds:1f = 1): "Well... I prefer that you pay my last bill before I deal with you again." (end);
  - day 8 (ds:1f = 3): "I don't want to do business with you...", "I'm sorry... getting paid by the Harkonnens..." (ds:e2 = 0x2e), "Don't waste my time!" (end).
- **Duncan, `probe-duncan-bill` and `duncan-accept` / `-refuse` / `-argue`** (`duncan-*.script`): day-route-v1 chapter 19's Log 1 (COMM room, day 6, stock 41), **patched**:
  - Duncan moved to the COMM room (ds:1008 = 8);
  - record 10e9 given a bill of 53 dated day 4, ds:22 = 1;
  - for the menu runs, the stock set to 60 (`saves-duncan-bill-paid`).
  - The run in the COMM room:
    - Others... → Duncan: his stock and Emperor lines. REFUSE the Emperor offer, then "Ah... one moment... bill" (event 8: ds:20 = 53, ds:1f = 1, region word 3).
    - "A smuggler from the Tuono region is claiming a payment of 530 kgs of spice."
    - Stock 41: "the problem is that we only have 410 kgs in stock. And he wants 530 kgs. We can't pay him right now.", then "I understand that you have more important things..." (ds:9f = 3 from `2239`, party 0: no change).
    - Stock 60: "Our stocks of spice are currently 600 kgs. Do you want me to send 530 kgs to this smuggler?", the menu with party ds:42c9 = 1. Then:
      - ACCEPT: stock 60 → 7, ds:1170 (floppy spent today) 0 → 53, bill 0, ds:22 0;
      - REFUSE: record flags 0x08 → 0x48;
      - ARGUE: 0x08 → 0x28.
- Not captured: the CD (no CD save near a village) and the day-change refill (a village can't wait for a new day).

### Built (2026-09-29)

- **`world.cpp`**:
  - `stageSmugglers` also clears the offer and the choice (ds:9d, ds:9f) and sets the first item word from ds:0.
  - The new day refills the goods (`smugglerRestock`).
  - The new day computes today's production as the original does, with the spice spent today (ds:1172). It clears that counter and keeps yesterday's stock through `word()`/`setWord()`. The floppy's yesterday's stock had been written to its spent-today word.
  - Duncan's report on yesterday (2026-12-24, DOS releases). After ds:a6 the new day keeps three more words (floppy 1fca-1fdc, CD 1c87-1c99): ds:ae = the finished day's production and, against the ds:ae of the day before, ds:b0 = the gain or 0 and ds:b2 = the loss or 0. Two lines of Duncan's second list (26) wait for them: the entries with condition 172 (ds:b0 not 0: "Yesterday, we had produced ... better than the day before.") and 173 (ds:b2 not 0: "Yesterday, we only produced ..."), which the floppy prints with ds:ae, ds:b0 and ds:b2 and the CD says without figures. The engine set ds:a6 only, so he never said them. `scripts/check_dos_spice_report.py` hears both on floppy and CD and reads the three words from a save.
- **`story.cpp`**: `smugglerOffer` (`23a5`), `smugglerChoice` (`241a`/`2432`/`2453`/`2496`) and `smugglerBuy` (`23e6`); `duncanAccept(smugglerBill)` pays, refuses or puts off the bill (`2517`-`2541`).
- **`scene.cpp` / `story_scene.cpp`**:
  - speaker 13's event 8 makes the offer;
  - the bargaining menu with speaker 13 goes to `smugglerChoice`;
  - Duncan's event 9 passes the party (`Conversation::bargainParty`);
  - STOP TALKING restages a village's smugglers (`stageVillageSmugglers`, as the original's room redraw does).
  - The item words' base is the COMMAND id of "a spice-harvester" (`World::setItemWords`).
- **`dialogue.cpp`**: `findEntry` starts speaker 13's talk again at list 0 with the mask 0x20 (`194b9`), once per search.
- **`speedrun.cpp`**: the bot stops talking at a smuggler's offer: a REFUSE now only brings the next offer. The route buys nothing. Buying harvesters for spice output was not added; the bill would have to be paid from the stock the Emperor wants.
- **Checks.**
  - `scripts/check_smugglers.sh` runs `dune_story_setup=smugglers` on the floppy and the CD. The steps: the offer, ARGUE (forget it / cut / "Eh!"), ACCEPT (the village's count +1, bill = price), the next day's "pay my last bill", Duncan paying the bill, then a new offer.
  - The fidelity scenario `smugglers-trade` (`tests/fidelity/smugglers-trade.script`, saves `tests/fidelity/saves/smugglers-village`, the original `captures/smugglers/run-e`). It scores low:
    - the engine's first item and rolls come from other random words;
    - it was 38.2 % while the engine showed the menu one click late; with the menu fixed (below) it is 44.4 %. All clicks now stay in step with the original up to ACCEPT, and those checkpoints score 50-54 %. The cap is the village exterior itself: 51 % before any talk. After ACCEPT the rolls part ways.
- **The bargaining menu comes with its line** (fixed 2026-09-29, every action 4/5 question: the smugglers, Duncan's shipment and bill, Stilgar's Water of Life and final attack).
  - In the original, `sub_1A03F` runs a line's action when its last segment is drawn (after `sub_188D2`; table cs:A107). Actions 4/5 (`a244`/`a248`, floppy `aa2d`/`aa31`) then open menu ds:1ffe (`sub_1D323`) at once, so ARGUE / ACCEPT / REFUSE appear with the question and the line stays up.
  - A view click at the menu changes nothing (Spice86: `captures/menu-click`, the smuggler's offer and Duncan's offer, two clicks each: only the cursor and the mouth move).
  - The engine opened the menu one click later, over the room. `advanceConversation` now raises the menu (`_talkBargain`) with the page that commits the action, the balloon's last part. A view click at the menu does nothing, and nothing but the answer moves the talk on.
  - Goldens replaced after comparison with the original's `captures/chapters/day-route-v1/ch12/c12-04-offer` (Duncan's offer with the menu) and `captures/menu-click/duncan`: `story-comm/story-duncan-offer`, `story-comm/story-bargain`.
- **Not done:** the CD's lines were not captured on the original.

## The end-game paths (2026-09-29)

Queue item 3, traced in the CD 3.7 executable (capstone on `DNCDPRG.EXE`, `scripts/dune_disasm.py`; the dune-chani names) and in the floppy image (`DUNEPRG.unpacked.bin`, offsets as in the image), with the dialogue data (`scripts/dune_dialogue_dump.py`). Checked on Spice86 where a save could reach it (a patched save, `scripts/dune_save_patch.py`).

### The Water of Life

- **The offer.** Stilgar's list 1 in a sietch's room 4 (the reservoir): condition 299 (CD numbering; the floppy's is one lower) `current_scene < 0x20 & room == 4 & (ds:0a & 2) == 0` asks "The Water of Life extends consciousness ... Do you want to try?" with action 4, so ARGUE / ACCEPT / REFUSE come up with the line (ds:9f = 3 / 1 / 2). Condition 300 (`ds:9f > 1`, ARGUE or REFUSE) answers "You are wise..."; 301 (`ds:9f == 1`) "Your decision frightens me... Drink it if that's your will." Both answers carry event 8.
- **Event 8** (`callback_event_dialogue_line_08_Stilgar_drink_Water_of_Life`, CD `seg000:2ccf`, floppy `2f96`):
  - always sets ds:0a bit 3 ("has heard of it"; Jessica's lines 92-94 read it);
  - with ds:9f != 1 that is all;
  - with ACCEPT it waits for the voice (CD `1abcc`/`1abd5`) or, without a voice, 600 ticks (`0x258`);
  - charisma (ds:29) below 100: pending_room_screen_request = 3 (CD ds:46d9, floppy ds:4235), the ending "Paul Atreides died as he tried to drink the Water of Life";
  - 100 or more: ds:0a bit 1 (has drunk), ds:d5 = 0xff, transition 0x38, 1000 ticks, transition 0x36 (on Spice86 the screen is black), three periods pass (`0fd9`, cx = 3), ds:23 = 0x11 and the room scan (`jmp 35ad`). The scan finds Stilgar's topic-4 line of condition 344 (`ds:23 == 0x11`): "Ah, he is coming to. You gave us such a fright, Muad'Dib! You've been unconscious for three hours." (floppy: "Aaah, here he goes again! ... unconscious three hours."). The talk then goes on where the answer left it: "I don't know what the Water of Life has done to you..." (condition 62, `ds:0a & 2`).
- **What it gives.** ds:d5 (`contact_distance_related_ds_d5`) above 0x80 opens Jessica's lines 76-78 ("Believe me Paul! I can sense that your powers have increased."), whose event 8 is her lesson (CD `a186`, floppy `a967`). With ds:0a bit 1 the lesson gives charisma + 40 (through `6f78`, the troops' motivation moving with it) and the contact range (ds:1176) 0xffce + 0x14 = 0xffe2: the whole planet ("You are now able to contact Fremens on the entire planet."). ds:d5 becomes 0 (range >= 100).
- **ds:d5 on a new day** (CD `1c62`, floppy `1fa5`, before the stage-7 gate): `d5 + 1` is stored when it is 2 or more, so 0 stays 0, 0xff stays 0xff, and a lesson's 0x80 - range / 6 climbs a step a day until Jessica offers the next lesson. The engine never grew it, so Jessica never offered a second lesson.
- **Engine changes.** `World::runPeriod` grows ds:d5 on the new day; `raiseContactRange` uses `changeCharisma` (6f78); Stilgar's event 8 with drink 1 arms `_pendingWakeUp`: after Stilgar's voice, or after the line's 600 ticks without one (at once in capture runs) `GameScreen::waterOfLifeWakeUp` blacks the screen (5 s in real play), shows the room, sets ds:23 = 0x11 and runs the room scan (`roomEntryScan(true)`, which capture runs otherwise skip); after the wake-up line the talk goes on from the interrupted walk (`Conversation::position` / `resumeAt`). Closing the talk before the wake-up runs it first.
- **Not the same yet.** The transitions 0x38 / 0x36 are a plain black screen. (ARGUE / ACCEPT / REFUSE now come with the question line, as in the original: see "The smugglers' trade".)
- **Checks.** `scripts/check_water_of_life.sh` (dune_story_setup=water-of-life: REFUSE, ACCEPT at charisma 120 with Jessica's lesson after it, ACCEPT at 50) and the fidelity scenario `water-of-life` (a patched chapter 20 save, original captured in captures/endgame/water-of-life: ds:0a 0x51 -> 0x5b, ds:d5 0x7e -> 0xff, game time 88 -> 91).

### The ecology win

- **No separate ending.** The only ending is phase 0xc8 (`game_phase_set_to_c8_game_ending`, CD `16fc`, floppy `1aa4`), reached by entering the Harkonnen palace's room 2, the Baron's hall (location_and_room 0x3002, CD `4072`, floppy `42cc`). The other endings are deaths (pending_room_screen_request 3 the Water of Life, 4 shot on arrival, 6 a lost battle, 7 the Emperor's patience). Greening is a second way to the same place.
- **What the vegetation takes.** The daily disc of an irrigated sietch (`6515`/`653a`, floppy `72b5`/`72da`) passes over place cells (map bit 0x40): the place's spice density (+0x12) becomes 0, and a place that is not Atreides (`5d36`: type >= 0x28 without status bit 3) loses its hidden bit and goes through the fortress-won routine itself (CD `7443`, floppy `81a7`), the same as a won battle: the land round it Atreides (radius 5), held (status bit 3) until the day after tomorrow (+0x0b), charisma + 4 (`6f78`), every troop's motivation + 1 (`6f56`), the hired troops back from the battle (`75af`), its Harkonnens freed as Fremen up to slot 8 (`75ea`) or gone, perhaps one captive raider (`762a`).
- **The release difference.** The CD skips locations 0 and 1 (`6582: cmp di, 138h; jb`), so its vegetation never takes the Harkonnen palace. The floppy has no such test (`7313`-`7326`): the vegetation takes the Harkonnen palace like a fort. Its garrison is freed or leaves, it is held, Paul lands safely (`503c` finds no Harkonnen), and walking into room 2 ends the game, with no final attack. The palace stays type 0x30 (the conversion `6e20` runs only for a troop stationed there), so room 2 stays the Baron's hall. So on the floppy the wiki's "vegetation reaching the palace makes them abandon it" is true, and the ending follows at once; on the CD it is not.
- **The final attack's start** (`7493`-`74ac`, floppy `81f7`-`8211`, after both battles and vegetation): `accumulate_harkonnen_spice_production` (`1cda`) also counts the places not Atreides (dl); with at most one left, ds:c2 is SET to 1 whatever it was, Jessica's and Thufir's record byte 0x0f bit 1 ("in the palace") goes (ds:ff7, ds:1007), and `765e` adds the planet's atomics beyond ten (the sum of every place's byte 0x19, in a byte) to this place. So the last fort, by battle or by vegetation, starts the chain Thufir -> council -> 10 000 men -> Stilgar (see "Troops at war"): Thufir's "We're almost ready for the final attack." (condition 127, ds:c2 == 1). ds:c2 != 0 stops the Emperor's demands (`20ae`) and the shipment reminders (`1df0`).
- **The final battle's conditions**, against the wiki: 1000 or more (x 10 men) in hired troops of occupation 4 (military training) with the atomics bit (troop byte 0x19 bit 2) at locations 2-4 (`1243`/`1258`/`1269`), counted on any Thufir line at stage 4 (`9f48`); the whole occupation byte must be 4 (`cmp byte [si+3], 4`, CD `1269`, floppy `1633`), so a troop stopped in its training (0x14) does not count, as it had in the engine (DOS releases; `scripts/check_small_rules.sh`); the council needs Jessica, Thufir, Gurney, Stilgar and Chani in the room (`w[0x12] & 0xb6 == 0xb6`, condition 131). No skill level and no other weapon is tested.
- **What else the greening does:** it kills the spice under it (a place's density 0; `1cda`'s Harkonnen production sums density / 8 over the places not Atreides), and sprouting cells turn into tufts (`65b6`). Charisma + 4 and motivation + 1 come with each place taken.
- **Engine changes.** `World::fortressWon` is the one routine for battles and the vegetation (the separate `fortressTaken` is gone: it skipped `75af`, `762a`, used `addCharisma` and kept Harkonnens past slot 8); `spreadVegetation` takes the Harkonnen palace on the floppy (`World::floppy()`, which includes the Amiga: not checked there); `battleWonTail` sets ds:c2 = 1 unconditionally (the engine had `!ds:c2`) and runs `gatherAtomics` (`765e`); `battleWon` is `7429` (message 7 is now sender 0x0f, 0x0f07, as `71b2` sends it; the palace's message 0x0f0a too, and a chief's message is delivered in person only at its place, `2ad8`).
- **Checks.** `scripts/check_ecology_win.sh` (dune_story_setup=ecology-win: the last fort falls to a disc, stage 0 -> 1, Thufir's line, no demand; then the palace: floppy taken and the Baron's hall ends the game, CD spared and Paul shot). No original capture: the discs take days of irrigation to reach a place, and a patched disc is only picked up by the irrigation job's own step.

### Playing on after the final battle

- **The normal end.** Stilgar's ACCEPT (action 9, `2d2c`, floppy `2fec`) makes ds:c2 6 and marches the atomics troops at locations 2-4. An attacking troop's period callback (`739e`, floppy `8102`) at the palace (`cmp di, 11ch`) goes to `73a9` (floppy `810d`), with no roll: ds:c2 + 1 (7), the hired troops there train, the Harkonnens there are removed, every Harkonnen cell (0x30) turns Atreides, and message 0x0f0a "The shield is down, the Harkonnen troops here have surrendered!" (a chief tells it at the palace, else a dream). From stage 7 no troop, vegetation, Chani cure or time-of-day event runs (`1b5e`, floppy `1ea1`); the new-day hook still does. The palace is not held, keeps type 0x30, never becomes a sietch; room 2 ends the game.
- **The wiki's trick.** Paul arrives while the palace is in battle (`503c`: status bit 1 or attacking Fremen there; ds:2b = 1) and chooses MASSIVE ATTACK (`7317`, floppy `807b`). Its rounds call `7419` / `7516` directly, not `739e`, so a won battle goes `7429` -> the fortress path `7443`: the palace is held until day + 2, and with no Harkonnen place left ds:c2 is set back to 1 (checked on Spice86: 6 -> 1, status 0x0a, byte 0x0b = 2, the troops at occupation 4, charisma 4 -> 8). The world goes on. Two days later a troop there converts it (`6e20`: type & 7 = 0, ds:27 + 1, `6dbb` moves the characters whose record says (0x80, palace + 1) to the new type: the Baron, Feyd-Rautha and the Emperor, characters 9-11, whose records start at (room 2, 0x30, 0x80, 2)). Room 2 is then 0x0002, not 0x3002: no ending.
- **The prisoners.** In room 2 they talk with their lists 3/4 (ds:24 is the COMM message's place, so their message lines do not come up): "I've nothing to say." / "I've nothing to tell you."; COME WITH ME gets their list 5 "Who do you think you are?" (action 2: they refuse).
- **Kynes as a companion.** His list 5 has condition 94 (`ds:c2 != 0`) "OK!" before his refusal ("All of my life has been devoted to this old Fremen dream..."), so he follows from the last fort on, not only after the battle.
- **The rest.** ds:c2 = 1 again means no demand from the Emperor (`20ae`) and Thufir back at "We're almost ready for the final attack." (a new COME WITH ME to him would raise it to 2). A fighting troop left in occupation 6 at the palace (the prospectors, whom `75af` skips) would still hit `73a9` later: ds:c2 + 1 and the shield message, but not the freeze unless it reaches 7.
- **Engine changes.** `battleWonTail` (above) makes ds:c2 1 after the palace's MASSIVE ATTACK; `palaceFalls` sets occupation 4 on the hired troops only and removes only unhired Harkonnens (`7399`, `764d`); `runPeriod` skips the vegetation, the period's actions and the place staging at stage 7 as well; ds:2b is kept with `_battle` (written on arrival and when the battle ends, read back after a load), so a save made in a battle offers MASSIVE ATTACK after loading, as in the original. The palace-as-sietch, its prisoners and Kynes needed no new code: they follow from the data once the palace converts.
- **Checks.** `scripts/check_endless_play.sh` (dune_story_setup=final-battle: stage 7, the world stops, the Baron's hall ends it; =endless-play: MASSIVE ATTACK, stage 6 -> 1, a sietch two days later, room 2 no ending, the prisoners, Kynes, no demand) and the fidelity scenario `endless-play` (an engine-written save, captured in captures/endgame/endless-play; the data match, the pictures do not: the original shows the night battle, which the engine does not draw).
- **Not built / seen on the way.** The night battle view (known gap). On the floppy, Kynes's topic-5 "OK!" shows as "Stop it, now!" and his other lines look like other characters' (sentence 110 / 295): the floppy's phrase-file split for characters from 6 on may be off; to check.

## The DOS game over (2026-12-24)

Read in the code of both releases; the CD's screen has no capture of the
original to compare.

- **Routines.** CD `0d8e-0e3b` (called from the main loop, `d848`, while
  ds:46d9 != 0); floppy `10e7-118d` (ds:4235). The endings are the deaths
  and the Emperor's: codes 2, 3, 4, 6 and 7.
- **The receiver (CD only).** `0d8e` returns while ds:47a9 != 0 (a COMM
  sender is on the receiver), so the ending waits for it to close. The
  floppy's routine has no such test.
- **Order.** ds:2 = 0x16c5 (`0dbc`, floppy `110e`). CD: `0e66` plays
  DEAD.HNM (25 frames, 320x152, no sound of its own) through `c8fb` with
  bp = `181e`, Paul's head going down once the first frame shows. Floppy:
  `11c7` -> `11d0` draws the death over the hour's sky (`3b13`, which also
  gives the panel its blue; the CD keeps the panel's colours) and DEATH1's
  frame 0 at (0,44): 25 frames of up to five sprites from DEATH1, 2 or 3, the
  table being DEATH1's last entry, 0x42 ticks of 5 ms each (`1239`, effect
  0x30, a plain copy). The last one, sand with Paul's ring, stays behind the
  plate.
- **The bright sky (not built).** Before all that the sky fades three times
  towards a bright record: CD `0db3` calls `0d45` (record 0x28, only if the
  menu byte ds:fb is clear), floppy `1105` calls `109e`. Read only.
- **The death song.** Both turn the music to WORMSUIT (floppy `ab1a`, entry
  0x0d of ds:3330 is song 3; CD `0e66` -> `ad5e`), after a fade of the old
  one, if ds:33fe lets music play. The engine starts it without the fade and
  brings the game's own song back with the new or loaded game.
- **The plate.** Window record ds:2254 (CD) / ds:28ac: (20,3)-(81,64), frame
  253, fill 242, both for every code (`0deb`, floppy `113d`). Head sheet by
  code from ds:225d (floppy ds:28b5): HARK, STIL, FEYD, BARO, EMPR for codes
  2, 3, 4, 6, 7. At (21,4) the third frame from the end and the one after it
  (`0e13`, `0e18`; floppy `1162`, `1167`). Caption: COMMAND 0xba + code
  (CD, one-based; `0ddc`), 0xae + code (floppy, `112e`). The CD also speaks
  it (`9efd` at `0e1f`, a voice P?\P?FFF?.VOC by the head).
- **The menu.** CD ds:20a2, four rows: RESTART GAME (`0e47`), LOAD GAME
  (`b29e`), EXIT GAME (`0e3e`, confirm ds:20b6) and " WHAT ? " (`9ed5`,
  the caption spoken again). Floppy ds:270c: the first three.
- **The way out.** CD: ds:46d9 stays 0x80 after the plate, so `0e47`
  (RESTART) always plays DEAD2.HNM before the new game, and LOAD GAME does too
  (`b3b0` jumps to `0e49` while ds:46d9 is set, then comes back to the load).
  Floppy: `1197` (RESTART) and `b28d` (LOAD GAME) go through `1199`, which
  runs `11d0` backwards, 24 frames from the 24th to the first, 0x0a ticks
  each.
- **The engine.** `endingMenu`, `emperorEnding`, `playEndingVideo` and
  `drawEnding` (story_scene.cpp). The plate lies over DEAD.HNM's last
  picture (no instruction between the video and the window draws another
  background). A tap during a video goes to its last picture. On the CD the
  caption is spoken and " WHAT ? " says it again (see "The game over" under
  "The CD's voices"). A tap during the floppy's animation goes to its last
  picture. The Amiga and the Sega CD keep their screens.
- **Check.** `scripts/check_dos_game_over.py ENGINE OUT`.

## The shipment journey (2026-12-24)

- **Gate.** Walking into room 8 with an agreed amount and Duncan there: CD
  `35c8-35de` (ds:0b == 8, ds:c0 & ds:1158, ds:12 & 8) calls `2566`; floppy
  `3880` calls `2878`. A redraw does not run it.
- **Steps** (times in 5 ms ticks; CD `25d7-26a3`, floppy `28e9-29a6`): the
  closed console with twenty frames of the incoming signal (`2806`) and
  thirteen of the connection (`2795`), 9 ticks each; transition 8 to the
  projection (STARS.HSQ sprite 0x1b at (140,39)); 100 ticks; transition 6 to
  the stars with pan 24 and pans 23-0, 12 ticks each; 200 ticks; thirty
  poses of the ship (records sprite, x, y at ds:15b2, floppy ds:15db, the
  same 180 bytes, ended by 0xffff), 12 ticks each; 25 frames panning back;
  transition 6 to the projection, transition 8 to the room; five folding
  frames (`2773`, floppy `2a7f`).
- **Sounds.** CD table ds:31ff, floppy ds:3141: the projection SNA.HSQ
  (floppy SDA), the ship SN1.HSQ (SD1), the console SN9.VOC (SD9); the pairs
  hold the same samples. The floppy sounds the console at the start of both
  receiver loops (`2b30`, `2aa9`) and on the way back; the CD only on the
  way back.
- **The voice (CD).** The narrator says PZ027I before the departure (`2619`)
  and the CD waits for it (`2633`, `aba9`); see "The narrator on the shipment
  and the worm".
- **The engine.** `GameScreen::playShipmentJourney` (shipment.cpp) on both
  DOS releases; the floppy had no sound before the first twenty frames.
- **Check.** `scripts/check_dos_shipment_journey.py ENGINE OUT`
  (`dune_story_setup=shipment`).

## The COMM room (2026-12-24)

- **The room's picture follows the messages.** Building the rows of palace
  room 8 (CD `2f5d-2f83`, floppy `3204-322a`), with at least one message
  listed (ds:c8), writes the room record's code (ds:1248, floppy ds:1255):
  0x26 (PALACE.SAL #5), 0x27 (#6, the console shows its signal) while one is
  unread (ds:c9), 0x28 with a sender on the receiver (ds:47a9, floppy
  ds:4300). The captures of day three show #6 before the list is opened.
  The engine writes 0x26 or 0x27 as it enters the room.
- **The receiver.** VIEW NEW MESSAGES: twenty frames of the incoming signal
  (CD `2806`, floppy `2b17`), nine ticks each. Picking a sender: thirteen
  frames of the connection (`2795`, `2aa1`), then transition 8 with sound
  0x0a to the sender's face: COMM.HSQ sprite 0x1e + person at the bytes of
  ds:225d + 2 * person (floppy ds:28b5), x then y (`28a1-28de`,
  `2bad-2be7`). The message zooms round that point; the enlarged room is
  without the face. A spoken message moves the mouth on that face.
- **Closing** (`28e1-2907`, `2bea-2c10`): a message of variant 0x0c (ds:24,
  the Emperor's answer to nothing sent) first ends the game with code 7
  (`215f`); then transition 8 to the room, sound 9 and five folding frames,
  counter 4..0 (`2773`, `2a7f`). Each folding frame draws the four random
  signal rows from the stream that also flips the balloon's coin (floppy
  `998d`).
- **Sounds.** The floppy sounds the console (SD9) as the incoming and the
  connecting frames begin; the CD's two loops are silent. Both sound the
  face (SDA / SNA) and the closing (SD9 / SN9).
- **The voices (CD).** PZ02AI or BI at the list, PZ0xxI at the pick and PZ029
  at the cancel, with the waits for the last two; see "The narrator in the COMM
  room".
- **The engine.** Both DOS releases; the CD had no animation, face or sound.
  Capture runs skip the transitions and waits and still draw the folding
  rows' random numbers. The Amiga and the Sega CD are unchanged.
- **Timing.** The receiver, the dots and the shipment journey go by the clock
  (`presentByClock`): a step already over is not shown. Waiting the whole
  step after each screen update made the sender's appearance twice as long,
  and a tap made where the original takes it was lost in the panel fold.

### After a message (" Viewed")

- **Order** (CD `2999-29c7`, floppy `2c8f-2cc0`): ds:eb = ds:c9; the
  sender's record byte 15 gets bit 0x20 and loses 0x04 (`97cf`, floppy
  `a278`); the face is drawn again and the console closes (`28b5`, `28e1`);
  ds:24 = 0; ds:23 = 6; the rows are rebuilt and the room drawn (`2eb2`,
  `2dd3`), which runs the room's entry scan (`35ad`).
- **The unprompted line.** DIALOGUE list 4 has lines with ds:23 == 6 and
  the sender in ds:e9 (conditions 141-143, Thufir): he says one after a new
  message, whoever else is there. The scan uses the DOS mask 0x20.
- **The engine** scanned after a message on the floppy only, and tested the
  floppy's travel byte (ds:11d6, CD ds:11c9).
- **Check.** `scripts/check_dos_comm_room.py ENGINE OUT` covers this and the
  receiver on both releases (`dune_story_setup=comm`, `comm-thufir`,
  `comm-final`).

## The palace plan

The red dot in the compass box of the Atreides palace opens a floor plan of the palace over the view (`ui_draw_palace_plan`, CD `seg000:18ee`, `sub_118EE` in `DNCDPRG_RECENT.ASM`). It works from day 1 and needs no story event. It was checked against the original floppy on Spice86: `captures/palace-plan` and `captures/palace-plan-people`, and the fidelity scenarios `palace-plan` and `palace-plan-people`.

- **The hotspot** is UI element ds:1CBC of the room navigation panel: rect (269,173)–(280,181), sprite 0x24 (the dot), handler 0x18EE. It only works in the Atreides palace (ds:4 high byte 0x20), and not in its first room, where the dot isn't drawn. The engine checks it before the arrows, whose widened touch zones reach over it.
- **Toggling.** The handler closes the plan when its own menu is up (bp = 0x2012), so a second click on the dot closes it. So does the plan's only row, Done (menu ds:2012). The engine also closes it when the room changes.
- **The window** is ds:143C, (160,0)–(320,116), filled with colour 0xF1. Four rings frame it (`loc_15B6E`): ds:1444 = (164,4)–(316,112) grown by one pixel per ring, in colours 0xF7, 0xF5, 0xF3, 0xF1. Then come `PALPLAN.HSQ`'s frames from the list at ds:120B, made of (frame, x, y) words up to 0xFFFF: the plan (frame 0 at 182,12) and frames 3, 4 and 5 at (266,65), (238,65) and (193,65).
- **The marks** (`sub_11948`) show where the people of this place stand:
  - It counts the 16 character records (0xFD8 + 16 i) whose byte 3, location + 1, equals ds:7. Each is counted in the room of byte 0.
  - There are two rows: the second is for records with flag 0x40 in byte 15.
  - Gurney (id 4 in byte 14) is left out while the phase is 0x15–0x1F (`sub_1127C`), which is his disappearance.
  - Each row shows up to five frame-2 marks, 4 px apart. The first row is at the room's offset + (3,2), the second 7 px lower. Paul's room (ds:4) gets frame 1, the red mark, at + (12,5).
  - The room offsets for rooms 2–12 are at ds:1426 (x and y bytes). The front, room 1, is not on the plan.
- **Data.** The engine reads these tables from the executable's initial data segment through `World::ds`, so the floppy (+13 above 0x11C0) and CD layouts both work.
- **Result:** 99.9% of pixels match the original with the plan open (throne room, Paul's room). The chapter 13 save's plan in room 11 matches too; that checkpoint's remaining difference is Jessica's figure in the room view, which the engine draws cut off.

## The Leto loop (an original bug, fixed as an option)

- **The bug.** After Jessica's "The Duke is dead" (phase 0x4c) the throne room can still list DUKE LETO ATREIDES, and he talks ("Keep on going Paul!", speedrun video 2105-2115 s and 6265-6295 s).
- **The cause.** It does not happen in every game. The Duke leaves in the phase 0x38 callback (CD `seg000:1127`, floppy `CS:14ef`), which writes 0xff into byte 3 of his record (ds:FD8, room 10, the palace, 0x80, place 0 + 1). The death callback (CD `sub_11166`; `phaseCallback(0x4c)` in `world.cpp`) adds one to ds:1141, moves Jessica (room 2, 0x80, place 0 + 1) and queues vision 0x105; it leaves his record alone. A callback runs only for the phase that is set (CD `121f`, floppy `15e9`), so a story that passes over 0x38 keeps the record. The presence test (`loc_136EE`: the record's two words against ds:4 and ds:6) then still finds him, and so do the command rows, the room's figures and the persons-in-room bits.
- **When it happens.** In the usual order Duncan's line about the smugglers (condition 168, phases 0x35-0x3a, action 12) brings 0x38. On the floppy the village of Tuono-Pyons can be found from phase 0x28 (location byte 0x0b), so Paul can hear the smuggler's offer first; it brings 0x3c (floppy `26a0`), and 0x38 is never set. The CD's data has 0x38 for that village and no village earlier, so the CD cannot do this. The speedrun recording's route (`notes/speedrun/route.md`) visits the smugglers before the Duke's death and finds him in the throne room after it. See "Known glitches of the originals".
- **The engine.** By default it keeps the bug where the release has it: the village bytes come from each release's own data, and `World::characterInRoom` is the same test.
- **The option.** `dune_fix_leto_loop`, shown in Options > Engine and read from `scummvm.ini`, makes `characterInRoom(0)` false from phase 0x4c on. Leto then leaves every room, row, figure and presence test, and the story flags set at his death are unchanged. Scripted scenes place their own cast and are not affected.
- **Checks.** `scripts/check_leto_loop.sh` goes straight to the throne room after his death (`dune_story_setup=letodead`, a jump over 0x38) on both releases: with the option off he is listed and talks, with it on he is gone. `scripts/check_known_glitches.py` (group duke) plays the story from 0x2c in both orders.

## Known glitches of the originals (2026-12-25)

The list comes from a player's guide to the floppy release (https://www.speedrun.com/dune1992/guides/kyybu), which says the CD release corrects most of them. Each was read in both programs and both sets of dialogue data, then played in the engine from story setups. Neither original program was run for this. As elsewhere, a bug of the original is the engine's behaviour by default.

| Glitch | DOS floppy | DOS CD | Engine | Option |
| --- | --- | --- | --- | --- |
| One agreement, many shipments | yes: every COMM message viewed ships again, the stock wraps past zero | no: ships once | as each release | none |
| The Duke stays after his death | yes: smugglers heard before Duncan speaks of them | no: no village that early | as each release | `dune_fix_leto_loop` |
| Gurney's training moves the story on | yes, from any chapter | yes, the same; the CD also has its own 0x30 check | as each release | none |
| Chani lost and the game stuck (Gurney at 0x5c-0x5f) | yes | yes | as each release | `dune_fix_lost_chani` |
| Playing on after the final battle | yes | yes | built ("Playing on after the final battle") | none |

The Amiga and the Sega CD keep their earlier behaviour: the stock is still limited to what there is, and nothing is shipped after a message.

### One agreement, many shipments

- **The gate.** Floppy `CS:384f-3883`, CD `seg000:35ad-35e3`: not travelling, not a redraw (ds:42fd), room 8, an amount agreed (ds:c0; the CD also wants ds:1158), Duncan in the room. The floppy calls `2878`, the CD `2566`.
- **The difference.** The CD's shipment clears ds:1158 (`25d7`); accepting an offer sets it (`2510`). The floppy has no such word. ds:c0 is cleared on both only when Duncan closes the business with "the answer has just come" (CD `24a3`, floppy `27bb`, action 15), his second line after the shipment.
- **The way in.** STOP TALKING after "The spice has been shipped" leaves ds:c0 set. Duncan's condition 208 keeps Paul in the room, but after any COMM message, new or already seen, the room is drawn and then entered again without the redraw flag (floppy `2c8f-2cc0` -> `308c` -> `384f`, CD `2999-29c7` -> `35ad`). The floppy therefore ships the same amount again, any number of times.
- **The stock.** `sub [a0], ax` with no test (floppy `2836`, CD `2524`): 500 kg left and 1000 kg shipped leaves 654 860 kg. The harvest adds in 16 bits (CD `702a`, floppy `7d93`) and so does the day's production before yesterday's stock is taken off (CD `1c6e-1c84`), so a stock past 655 350 kg comes round to zero again.
- **What shows such a stock.** Duncan's report, his offers and the smugglers' bill compare and print 16-bit words; condition 177 doubles the stock in 16 bits, as the engine's conditions do. The results page shows production, not stock.
- **Engine changes.** `endConversation` lets the shipment run after a DOS COMM message (`showRoom` with the entry flag); `World::shipSpice` limits the amount to the stock only off DOS; the harvest and the day's production wrap on DOS.

### The Duke who stays

See "The Leto loop". The guide's first way (Gurney trains Fremen, and Paul does not go back to the palace before the next big event) is this one when that event is the smugglers: Gurney's line brings 0x30, the smuggler's offer 0x3c. Gurney alone does not keep the Duke: from 0x34-0x37 his line sets 0x38 itself and the callback runs.

### Gurney's training moves the story on

- **The line.** STAY HERE at a place with a troop in military training: condition 287 on the floppy, 288 on the CD, both only `b[0x66]` (the training troops there), action 12, said once a game. Neither release guards it by the chapter. Action 12 sets `(phase & 0xfc) + 4` and calls the phase setter (CD `a235-a241`, floppy `aa2a`), so the next chapter's callback runs.
- **The CD's own check.** Each period below stage 7 the CD (`6c6f` -> `6c46`) sets 0x30 when the phase is 0x2d-0x2f, Gurney is not with Paul and the place he stays in has a training troop. The floppy works out the same place (`79e0`) and tests nothing. So on the CD a game whose line was used earlier still gets the Baron's message; on the floppy it has to go on by a smugglers' offer or by a troop chief's "two more sietches" line (condition 456 on the floppy, 459 on the CD, action 12, once).

| Phase when he stays | Phase after | What follows |
| --- | --- | --- |
| 0x2c-0x2f | 0x30 | the usual order: the palace, the Baron's message |
| 0x30-0x33 | 0x34 | Jessica moves |
| 0x34-0x37 | 0x38 | the Duke leaves, without Duncan's line |
| 0x40-0x43 | 0x44 | as Stilgar's "I'd like you to meet somebody" |
| 0x44-0x47 | 0x48 | the love scene (0x1313) without having met Chani |
| 0x54-0x57 | 0x58 | Kynes's scene (0x12fb) |
| 0x58-0x5b | 0x5c | as Kynes's bulbs: the epidemic |
| 0x5c-0x5f | 0x60 | Chani is taken although she travels with Paul (below) |
| 0x64-0x67 | 0x68 | the kidnapping is over while she is still held (see "Gurney's skip") |
| 0x68-0x6b | 0x6c | nothing; no ending |

The guide's other claims were not borne out: at 0x40 the Baron's message is long past (it comes with 0x30), and after the rescue Gurney's line does not start the end.

- **Chani lost.** The 0x60 callback (CD `11cb`, floppy `1594`) writes her record into room 2 of the Harkonnen palace. A companion's record moves with Paul only while it says where Paul is (CD `40c3`/`40c9`, floppy `431d`/`4323`), and the room lists people by their records (CD `30a7-30b2` through `36ee`). So she keeps her travelling bit and her portrait but is in no room, and STAY HERE leaves the record where it is (CD `9556`): she is gone. Stilgar then says he does not remember where they left her.
- **Can the game still be won?** The war council needs `w[0x12] & 0xb6 == 0xb6` (condition 131), Chani's bit among them, so not by the final attack. She comes back only through phase 0x64, which moves her to a fortress: the troop chief's "two more sietches" line if it is still unsaid, the one line found without a chapter in its condition that could be left. A cured troop (the CD's other way to 0x64) needs Chani's cure, which cannot happen once she is gone unless it happened before. On the floppy the vegetation can still take the Harkonnen palace and end the game (see "The ecology win"); that combination was read, not run. Nothing tells the player.
- **Engine changes.** The engine does not move a companion's record and lists companions wherever Paul is, so it kept Chani in the room and in ds:12 and the game could be won. `World::chaniTaken` (DOS, phase 0x60 or later, her record in the Harkonnen palace, Paul elsewhere) now keeps her out of the room, and `settleCharacter` leaves her record alone. The CD's 0x30 check is new as well. Still unlike the original: CD `3db4` draws the figures from ds:12 xor ds:10, so it may draw her standing in the room although no row lists her; read, not run, and not built.
- **The option.** `dune_fix_lost_chani` (DOS, off by default). `chaniTaken` is false while her travelling bit (`w[0x10] & 0x80`) is set, so she is listed and STAY HERE moves her record to where Paul is. If she still travels when phase 0x64 writes her into a fortress (`chaniPrisoner`), her bit is cleared there and she can be freed as usual. A save made in the lost state keeps her bit and is mended by loading it with the option on; one made after STAY HERE in the lost state has neither the bit nor a place for her and is not.
- **The rest of the story with the option** (played on both releases from an epidemic with one place cured, `dune_story_setup=glitch-chani`, the contact range set so that the palace reaches the troop): the cured troop's contact brings 0x64 (floppy: line 504 "Oh! Chani isn't with you..." has action 12, although she is beside Paul; CD: `1ebe`), she leaves for a fortress, and her line there brings 0x68. Without a cured troop (Gurney's line before the first cure), 0x64 can only come from the chief's "two more sietches" line (456/459: troop 5) if its action is still unused; else she stays with Paul and the story stays at 0x60, where the war council still finds her. These two cases are read, not run.

### Playing on after the final battle

The guide's steps (launch the attack, ride in by worm, MASSIVE ATTACK, stay out of the palace for two days, then walk into the sietch it has become) are the ones built and checked by `scripts/check_endless_play.sh`; see "Playing on after the final battle".

### Check

`scripts/check_known_glitches.py ENGINE OUTPUT_DIR` runs both releases: the shipment repeated and closed properly, a stock near 65535, the Duke in both orders, Gurney's line from each phase above and the CD's own check. Developer keys: `dune_story_setup=glitch-spice`, `glitch-stock`, `glitch-duke` (with `dune_glitch_order=smugglers`), `glitch-gurney` (with `dune_glitch_phase=0x5c` and so on) `glitch-training`, and `glitch-chani` / `glitch-chani-load` for the option.

## Northern and southern Fremen quarrel (2026-09-28)

The Dune wiki says tribes from both hemispheres in one sietch "quarrel and refuse to work". The original does this:
- **The hemisphere.** At game start each troop's byte 0x12 gets its region in the low nibble and bit 7 for the south (floppy `seg000:01e0`). The same byte holds bit 4 (quarrel) and bit 5 (sulk).
- **When.** The new-day routine (floppy `sub_9A58`, tail 9A95–9AB8; CD 6e20) runs on the first period of a day (ds:423A). It is called at the start of the spice, army and irrigation handlers (9C1E, 9E28, A2C7). It only acts for the troop at the head of its place's chain.
- **The test.** It skips Paul's place (ds:114E) and places of type 0x21 or more. Callback 7BEA (CD 6e82) walks the place's troops whose motivation (byte 0x15) is below 0x28 and whose occupation & 0x2F is 0, setting side bit 1 for the north and 2 for the south.
- **The penalty.** If both sides are there, callback 7C10 (CD 6ea8) takes every such troop: `sub_9CBE` sets occupation bit 4 (stopped: no work), and byte 0x12 gets bit 4. Then `sub_4BB0` with ax 0x302 queues Duncan's message "Nothing coming from ... I wonder what's going on there!" (CD 6e77).
- **What it shows.** The dispatcher (`sub_98B0`, CD 6c92) skips a troop whose word 0x12 has 0x430. The chief's lines read that word: 0x90 both "Life is impossible here! We came from the south...", 0x10 alone "It's difficult to understand Fremen from the south...", 0x20 the sulk line, 0xA0 "Some men even talk about going back to the south...". On contact: "We refuse to work anymore." (CD condition 513, floppy 511).
- **The release.** Moving a troop out (`troop_issue_move_order`, floppy `sub_B072` at B096 calling `sub_9AF7`; CD 6ebf/6ecb) re-applies the job of every troop left behind that has bit 4. That goes through `sub_973E` (CD 6ad4), which clears bits 4–5 (`and byte [si+12h], 0CFh`, floppy 9759). The quarrel starts again the next day if both sides are still there and still below motivation 0x28.
- **The engine.** `World::fremenQuarrel` (troops.cpp), called from `runPeriod` at time slot 0 for miners, trainers and irrigators. `applyJob` clears bits 4–5 and `issueMoveOrder` releases the troops left behind. The speedrun bot asks `World::wouldQuarrel` before sending miners or soldiers to a place.
- **The rest of the routine** (the sietch's ring and the daily motivation decay) was built on 2026-09-30; see "The small troop rules". The floppy addresses above are IDA's numbering; in the unpacked image the routine is at 7b88.
- **Check.** `scripts/check_hemispheres.sh` puts a northern and a southern troop at one sietch (`dune_story_setup=hemispheres`) on both releases. It checks that both quarrel the next day, that message 0x302 is queued, the contact and in-person lines, and that both work again after the southern troop leaves.

## Celimyn-Tuek (an original bug, fixed as an option)

- **The bug (wiki).** The sietch Celimyn-Tuek can never be found. The wiki's save patch looks for the place record `0C 05`, then 6 bytes, then `03 00 80 FF F7 04 00`, and changes FF to 58.
- **The field.** The record is the location record at ds:0x100 (28 bytes): names 0x0C (Celimyn) and 0x05 (Tuek), then longitude, latitude and map cell, type 3, troop 0, status 0x80 (hidden), and byte 0x0B = 0xFF. Byte 0x0B is the discovery phase: the flight search (floppy `sub_6223` at 6257), `sub_6305` (6340) and `sub_7EF5` (7F56) all do `mov al, ds:2Ah; cmp al, [si+0Bh]; jb skip`. A hidden place is found only once the story phase ds:2A has reached that byte; CD 4125–4131 is `World::discoverable`. Finding a place clears the byte (`sub_637F`: `mov byte [di+0Bh], 0`; CD 425b).
- **Why FF blocks it.** The phase never reaches 0xFF, so the compare always skips the sietch. With 0x58 it can be found from phase 0x58 on, as the other late sietches are.
- **The option.** `dune_fix_celimyn_tuek` (Options > Engine, `scummvm.ini`), off by default. `World::applyCelimynTuekFix` sets the byte to 0x58 in memory after new-game setup and after a save is loaded, only while the sietch is still hidden with 0xFF. A save writes the patched byte only because the game writes its state.
- **Check.** `scripts/check_celimyn_tuek.sh` runs `dune_story_setup=celimyn` on both releases:
  - with the option off: 0xFF, never findable, and still 0xFF after a reload;
  - with it on: 0x58, findable at phase 0x58 but not 0x57, and 0x58 again after reloading a save written with 0xFF.

## Test scripts: comments, traces and real time

- **Comments.** The harness (`harness.cpp`) and the Spice86 host both strip a `#` that follows whitespace, so every `click` and `wait` carries what it hits or waits for: `click left 160 171      # row 2: DUKE LETO ATREIDES`.
- **Traces.** In harness runs the engine logs "Script line N: <step>" before each step. The lines after it say what the step did:
  - taps name their row ("Tap: room 10 at (160, 171) -> command DUKE LETO ATREIDES", "Troop command: …");
  - dialogue lines show their first words.

  `scripts/dune_script_trace.py SCRIPT [--saves DIR] [--prelude MS] [--data cd] [--config k=v]` runs a script and prints the log grouped by script line.
- **Check scripts' data paths.** A new `scripts/check_*.sh` takes its game data from `"${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"` and `"${DUNE_DATA_CD:-$repo_root/data}"`, as `check_flight_landscape.sh` does, so a clean checkout can point them elsewhere.
- **`periods N`** passes N game periods. The harness's clock is stopped, so a march or prospection needs it.
- **`dune_real_time`** keeps a harness run at the original's speed (`isDuneFastHarness`): intros, flights and the clock. The fidelity report's CD flight scenarios use it.
- **The CD intro's ESC.** ESC ends the whole opening, the credits and the cards, as in the original: ESC at 8.0 s, the throne room at 8.2 s (Spice86, `captures/cd-flight`). A click or another key ends the opening and the credits begin (see "The DOS CD's opening"). Runs that skip the opening (harness runs, `dune_skip_cd_story`, `dune_intro_start`) still play the videos alone, where a click skips one video; `dune_cd_opening=1` asks for the whole opening.
- **The CD's Mixer Panel row.** CD rooms end their verbs with Mixer Panel (CD `sub_4DCB`, `loc_4E73`): after the ornithopter, messages or mirror, and before the people. So in the CD throne room Leto is row 3. The panel is built; see "The DOS CD's Mixer Panel".

## The speedrun check

`scripts/check_speedrun.sh [campaign|full] [seeds]` runs the engine's bot (`speedrun.cpp`, developer key `dune_speedrun`) on the floppy and CD data. It plays through the same actions as the menu rows and logs each route step. A shortcut the bot had to take is logged `FORCED`.

- **campaign** starts after Leto's death with one day of the route's preparation forced. From the first worm ride on, it plays the route's war without shortcuts on both releases: espionage, marches, massive attacks with reloads, the captains, and the war council.
- **full** plays from a new game with no shortcut (2026-09-28). The user's route:
  - Until Stilgar joins (phase 0x2c), each troop goes to SPICE MINING the moment it agrees to WORK FOR ME, with a free harvester if one is there. The prospectors are sent to the three richest unprospected sietches. Miners move to richer fields, and on to new ones when theirs is spent.
  - After Stilgar, new troops train for the army; the earlier miners stay on spice.

  With this route every shipment is 100% up to demand 5 (7650 kg, day 28). Both releases reach the worm phase on day 30 and take 5 forts by day 42.
- **Watchable route (2026-09-28).** The bot now plays like a player to watch (`scripts/watch_speedrun.sh full`):
  - A place, a room or a talk is done once until something changes: the phase, the party, charisma, the troops there, the unread messages. When nothing is new anywhere, everything is looked at again.
  - Companions talk once a chapter, plus once in each palace room where their lines matter. The COMM room's messages come before its talks (Thufir: "View the message before anything else").
  - Orders go through the troop popup's rows (`speedrunOrders`): the chief's GIVE ORDERS TO TROOP in his sietch, or the map's contact; then SELECT/CHANGE TROOP OCCUPATION, MODIFY EQUIPMENT and MOVE TROOP with a pick on the density popup. A missing row or a refusal falls back to the direct write, which is logged.
  - The war council waits for the next day while its place is still a fort (a fort becomes a sietch overnight, `sub_9A58`; Jessica refuses it before then).
- **What still stops it:**
  - The Emperor keeps demanding through the war; shipments pause only when the Harkonnen palace alone is left.
  - A short shipment right after another short one sets the fulfilment to 0, and the Emperor strikes (floppy `sub_4748`; the engine matches it).
  - The demand grows by about 1500 kg each time; by demand 7 it is 13730 kg. The 8 miners' output falls as their fields thin, from about 90 kg a period to about 25.
  - Only 2 harvesters (×4 output, `seg000:708a`) were found lying free all game. Buying from the smugglers is built (see "The smugglers' trade"); the bot does not buy.

**How robust it is.** The check's default is seed 1. The bot's path changes
with any change to the rules, and it does not win every seed. With the bot's
change for freed troops (see "The nearest fort across the longitude seam"), the
full game on seeds 1-6 (floppy and CD) wins 9 of 12 runs: CD seeds 3, 5 and 6
stop on a lost battle. The same runs won 6 of 12 before that change, and 4 of
12 on the engine from before the longitude change, where CD seed 1 also failed.
A failure on another seed is therefore not by itself an engine fault.

## Harkonnen saboteurs and harvester worms (2026-09-29)

The wiki says saboteurs stop production and the troop takes no orders "for a few days". The original has one daily event roll for every harvester, with saboteurs and worms, and the damage lasts one day. The CD and floppy code is the same; the floppy is the CD address + 0xd69 here.

### Addresses

| What | CD seg000 | Floppy |
| --- | --- | --- |
| Spice mining, one period | `6fe5` | `7d4e` |
| Damaged harvester: wait for the slot, repair (`7068`) | `705c` | `7dc5` |
| Harvest rate | `708a` | `7df3` |
| The daily event roll (worms) | `714c` | `7eb5` |
| Damage: bitfield_10 bit 9, the troop stops (`7085`) | `719c` | `7f05` |
| Harvester swallowed | `71a4` | `7f0d` |
| Message to the vision queue (ah = 0x0f) | `71b2` -> `29f0` | `7f1b` -> `2ce0` |
| Saboteurs | `71bc` | `7f25` |
| Army training | `71ef` | `7f58` |
| Army troop hunting saboteurs | `725f` | `7fc3` |
| Saboteurs found (callback `7289`) | `727d` | |
| Troop menu greys (MODIFY EQUIPMENT: `7888`) | `7847` | |
| Vision dream: stages the message's place and its names | `2bd2` (`2c1d`, `2c20` -> `2e98`) | |

### When

- **The roll.** It runs from the spice-mining period of a troop that can mine (`6b96`). It needs all of these:
  - Paul's first vision (ds:0a bit 0);
  - a harvester (troop byte 0x19 bit 7);
  - the troop's daily slot: game time & 0x0f == troop id & 0x0f (`715c`).
- **Saboteurs first** (`71bc`). They need all of these:
  - phase 0x35 or later: the phase of Thufir's line "I am worried about these Harkonnens... they will surely try to infiltrate saboteurs" (character 2, list 1, condition 119);
  - the troop's speech word bit 6. It comes from the initial data, for troops 1, 13, 14, 15, 19 and 20, and the game-start setup keeps it (`01e0` masks byte 0x12 with 0x70);
  - the word at ds:0 rotated left three times having its low three bits clear. The main loop stores a fresh `rand` there every pass (`1d84e`), so the chance is $1/8$ a day.
- **Nothing else counts.** No Harkonnen proximity, no espionage. An espionage troop (job 5) never touches speech bit 6 or the place's status bit 2. The only code that clears them is the hunt (`7289`).
- **Then a worm** (`7168`). The high byte of `rand` (`e3cc`), $r$, is compared with the place's region chance $c$ = ds:1141 + the region (the place's first name, byte 0; the xlat). The event comes when $r \le c$, so $P = (c+1)/256$ a day.

| Region | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| $c$ | 0x0d | 0x0f | 0x32 | 0x64 | 0x80 | 0x28 | 0x14 | 0x28 | 0x23 | 0x32 | 0x46 | 0x80 |

  The condition staging (`331e`) reads the same table by the place's second name byte into ds:50 ("Worms aren't rare in this area", condition 638).

### What it does

- **Saboteurs.**
  - bitfield_10 (troop word 0x10) gets 0x200 (damaged) and 0x8000 (on purpose);
  - the occupation gets its stopped bit 0x10;
  - the place's status gets bit 2 (saboteurs here);
  - message 3 is queued with the place.
  - The troop still mines that period: the call returns to `6ffa`.
- **A worm.** bitfield_10 gets 0x4000. An ornithopter (equipment bit 6) sees the worm sign in time, and nothing more happens. Otherwise, by $r \mathbin{\&} 3$:
  - 0: nothing;
  - 1: men lost (0x2000), population byte − 2 (20 men), unless that would leave none;
  - 2: the harvester is damaged (0x200 and the stopped bit), as with the saboteurs;
  - 3: the harvester is swallowed (0x1000). Equipment bit 7 goes, the place's harvester count (byte 0x14) drops by one, and message 6 is queued.
- **How long.**
  - A damaged harvester mines nothing. Word 0x0c is 0 and the troop stays stopped, until the troop's slot comes round the next day, 16 periods later (`705c`).
  - It is then repaired and mines at once (`7068`), without that day's roll.
  - "A few days" only comes from new strikes: while the troop keeps speech bit 6, the saboteurs can strike again any day.
- **Orders while damaged.**
  - A new occupation is refused: list 4 with ds:23 = 0x0a, condition 633 (w[0x32] & 0x200), action 2: "We have to repair our equipment before doing anything else!"
  - MODIFY EQUIPMENT stays greyed (`7888`).
  - MOVE TROOP is taken: its answer has ds:23 = 0x0b.
  - The map's troop info popup says "Repairing" (COMMAND 0x3F, `178e9`, 1-based; index 0x3E in the CD's table). The engine builds that popup (see "Troop popup ids" below).
- **The event bits** 0x8000, 0x4000, 0x2000 and 0x1000 stay until the next map contact closes (7b7c keeps only 0x3f0; checked on Spice86 2026-09-30, see "Closing a map contact"), so the troop talks about them until then. The CD's army training clears bit 9 (`71f2`); the floppy's does not (`7f58`).
- **The hunt** (`725f`).
  - An army troop (job 4) at a place with status bit 2 does not train. It counts word 0x0e down instead: high byte 0xff, low byte from $\mathtt{0x40} - 	ext{army skill}$, one a period.
  - When the count goes negative (`727d`):
    - the place's bit 2 goes;
    - every troop there with speech bit 6 loses it (`7289`), so the saboteurs are gone for good;
    - if any did, the hunter gets speech bit 8.

### How Paul learns

- **Messages** (DIALOGUE character 16, list 4, from the troop chief, sender 0x0f):
  - 3 (condition 689): "There are saboteurs here in \x81-\x82!";
  - 6 (692): "A worm has swallowed our harvester here in \x81-\x82!".

  In person they come only at that place. Elsewhere they come as the dream, which stages the message's place and its names (`2bd2`: `331e`, `2e98`). It shows "... in Carthag-Tuek!", not the current place.
- **The troop's contact lines** (character 15, list 2):

  | Condition | Line |
  | --- | --- |
  | 516 (w[0x32] & 0x8200, action 6: the list ends there) | "We're repairing... Damn these saboters... Please, Muad'Dib, do something!" |
  | 517 | "We're repairing our equipment. It's going to take us the whole day!" |
  | 519 | "All our equipment has been mysteriously damaged..." |
  | 575 (after the repair) | "Our equipment has been damaged, intentionally. We've repaired it, but what a waste of time!" |
  | 549-555 | The worm lines: "A worm has come...", "The worm attacked the harvester... We're making repairs now.", "This gigantic worm... swallowed the harvester.", "All of this could have been avoided with an orni...". |
  | 577 (the hunter; job 4, the place's bit 2 clear, speech 0x100) | "Saboteurs have been discovered. You'll have no problems here now!" |

- **Gurney** (character 5, list 2, condition 330): "I just had a look at the damaged equipment. No doubt, it was done intentionally..."

### Built

- **`World::mineSpice`, `harvesterEvents`, `sabotage` (world.cpp); `huntSaboteurs` (battle.cpp).**
  - They log "World: saboteurs damage troop ...", "World: a worm comes near / attacks / swallows ...", "World: harvester breaks down (a worm attack) ...", "World: troop N has repaired its harvester ...", and "World: troop N hunts / found the saboteurs ...".
  - The saboteurs' ds:0 roll uses the engine's rolling word (`rollRandom`). The rotation is not written back: the original's value is replaced at once, and writing it back makes the LFSR cycle, so the saboteurs never came.
- **The troop menu.** MODIFY EQUIPMENT is greyed while bitfield_10 bit 9 is set. The menu's other greys (`7847`–`78b8`) are still not transcribed.
- **Vision messages.**
  - The dream stages the message's place and names it. In person the staged place is put back (`2b25`).
  - A harness run shows idle messages when it plays in real time (dune_real_time). The fast harness keeps them off.
- **Checks.**
  - `scripts/check_saboteurs.sh` (`dune_story_setup=saboteurs`, seed 7) covers, on both releases: the strike, message 0x0f03, the lines, the greyed row, the refused order, the repair a day later, the hunt, and the four worm outcomes and the orni.
  - Fidelity scenarios:
    - `saboteurs-contact`: the chief's lines, the greyed row and the refusal, on a patched chapter 20 save;
    - `saboteurs-message`: the dream, on the same save with the queue patched.
  - The original is captured in `captures/saboteurs/`.
- **The speedrun bot.**
  - It does not ask a repairing troop for a new job or equipment; it asks again after the repair.
  - Short of 10 000 men with atomics, it sends its biggest troop without atomics to fetch those lying free elsewhere.
- **Not built.**
  - The map's troop info popup's other statuses: the CD's COMMAND 0x3D (spice mining, "Average/Current kgs/h"), 0x43 and 0x3E, the floppy's 0x33, 0x39 and 0x34 (1-based). The engine shows only "Repairing" and "Inactive".
  - The dream's screen: the chief's portrait over the VIS clouds; the engine draws its text box over black, with " Continue...".
  - The prospectors' "prospection is finished" message (0x0f0e, `7144`).
  - The fifth contact row: the original's CUT CONTACT against the engine's NO MORE ORDERS.

## The Fremen epidemic (2026-09-29)

The 1992 demo only announces an "epidemic among the Fremens" (its script ends at phase 0x54; its PHRASES.DAT has no line about it). The release plays it on both the floppy and the CD, between Liet Kynes's bulb (phase 0x5c) and Chani's kidnapping (0x60, 0x64). The illness strikes the sietches with the most working troops, one a day, until Chani starts curing. Chani is the only cure: nothing else clears the illness, and no item or time limit ends it. The Water of Life plays no part.

Phase 0x64 is not the illness itself. Its callback runs after the epidemic, when a cured troop tells Paul that Chani has vanished. The engine had it as "the illness (not yet)".

### Addresses

The floppy addresses in this section were found by their bytes; the CD + 0xd69 rule of the troop code does not hold this early in the code.

| What | CD seg000 | Floppy |
| --- | --- | --- |
| Phase 0x5c callback: ds:1156 = day + 3 (`sub_111B3`) | `11b3` | `157c` |
| New-day hook -> the illness picker | `1c5f` -> `1e43` | `1fa2` -> `2180` |
| Picker: count the working troops (`cmp [si+3], 8; adc dx, 0`) | `1ea1` | `21d8` |
| Picker: a troop falls ill (0x400) and stops (`7085`) | `1ea9` | `21e0` |
| Message 8 (sender 0x0f) | `1e9c` -> `71b2` | `21d3` -> `7f1b` |
| Period step: Chani not in Paul's room | `1d9f` | `20e2` |
| Chani at an ill place in phase 0x5d? (room 2) | `1e01` | `2146` |
| Does a place house an ill troop? | `1e24` (every troop) | `2169` (the first troop only) |
| The cure step, + 8 | `1eda` | `21f5` |
| A troop cured: 0x400 -> 0x800 | `1eb1` | `21e8` |
| Chani's message 0x709 | `1eec` -> `29f0` | `2207` -> `2ce0` |
| No ill place left: phase 0x60 (`sub_111CB`, called directly) | `1f0d` -> `11cb` | `2228` -> `1594` |
| STAY HERE to Chani: the cure + 0x10 | `9548` | `a00c` |
| A cured troop met at phase 0x60-0x63: phase 0x64 | `1ebe` (from `7b79`, `93a2`) | none (dialogue action 12) |
| Contact close: event bits cleared, among them "cured" | `7b7c` | `889a` |
| Phase 0x64 entry: a `jmp` in the callback table | `11e6` -> `1f13` | `15af` -> `222e` |
| Speaker < 9 before phase 0x64: the ill place named | `9519` | `9fdd` |
| Troop menu: an ill troop's rows greyed | `7857` | `857d` |
| Period loop: an ill troop does nothing | `6c92`, `6ce4` | `7a00`, `7a4c` |
| Motivation − 40 in phases 0x64-0x67 | `6f31` | `7c99` |
| Harkonnen raids skip ill sietches | `2034` | `234c` |

Data: ds:f8 counts the ill places, ds:f9 is Chani's cure progress (a byte), ds:11db is the latest ill place (floppy ds:11e8), ds:1156 is the picker's first day, and ds:f2 holds Chani's prison names. In troop speech word 0x12, bit 0x400 is "ill" and bit 0x800 "cured by Chani".

### How it starts

- **Phase 0x5c.** Liet Kynes's bulb line (character 6, condition 351, in room 2, action 12) moves the story from 0x58 to 0x5c. The 0x5c callback stamps ds:1156 = today + 3.
- **The picker** (`1e43`) runs at every new day. It needs all of these:
  - today ≥ ds:1156;
  - the phase is exactly 0x5c;
  - Paul is not at place 62 (Sihaya-Tuek, ds:114e ≠ 0x7c8).
- **The place.** Of the places of type below 0x28 (sietches, the palace, villages) that are not hidden, it takes the one with the most hired troops at work. A troop counts when its occupation byte is below 8: not moving, stopped or captured. The first place wins a tie. The CD leaves out place 16 (Tuono-Timin, ds:2c0); the floppy does not. With no working troop anywhere, nothing happens.
- **What it does.** ds:11db = the place, ds:f8 + 1. Every hired troop there gets speech bit 0x400 and the stopped bit, and message 0x0f08 is queued with the place.
- **It spreads.** The phase stays 0x5c, and the ill troops (stopped, so above 8) no longer count. So the next day the picker strikes the next busiest place, and so on each day, until Chani's STAY HERE line moves the phase to 0x5d.

### What the illness does

- **No work.** The period loop skips a troop with speech bits 0x430 (`6c92`). ds:fa clears only 0x30, and an ill troop is skipped again (`6ce4`). So it mines, trains, spies and irrigates nothing, and the palace's production drops.
- **No orders.** Over the map, CHANGE TROOP OCCUPATION, MODIFY EQUIPMENT and MOVE TROOP are greyed (`7857`). A click on a greyed row closes the contact, as CUT CONTACT does (a Spice86 capture of the original). The refusal "We are too sick to do anything." (list 4, condition 629) answers an order given some other way.
- **Nothing else.** Motivation, population and equipment are left alone: no one dies and no one leaves. The line "I am sad to report F deaths among our people." belongs to battles (word 0x10 bit 0x400).
- **Harkonnen raids** pick no sietch with an ill troop (`2034`). The engine does not build the raids yet.

### Who says what

| Speaker | Condition (CD / floppy) | Line |
| --- | --- | --- |
| Troop chief, message 8 | 694 / 688 | "There is a strange disease here in \x81-\x82. We're all ill... very ill." (CD action 13) |
| Troop chief, contact | 514 / 512 (w[0x34] & 0x400, action 6) | "Everybody is ill here. We need help." |
| Stilgar, Chani (list 0) | 293 / 292: b[0xf9] == 0, b[0xf8] > 0, not at an ill place | "We have to go to \x81-\x82 to stem the epidemic." (CD action 13) |
| Stilgar | 297 / 296 (at an ill place) | "In the matter of diseases, Chani is far more qualified than I am." |
| Chani (list 1) | 365 / 362 (at an ill place, not room 2; action 6) | "Let's go and see these Fremen!" |
| Chani | 366 / 363 (room 2 of an ill place) | "Strange disease we have here, very strange. I wouldn't be surprised if the Harkonnens were behind all this. But I'm sure I can cure this disease. All I need is time." |
| Chani | 367 / 364 (travelling with Paul) | "Strange indeed." |
| Chani | 297 / 296 | "I'm working on it now. But, please Paul, don't stay here or I won't get anywhere." |
| Chani, STAY HERE (list 6) | 366 / 363 (action 11: phase + 1) | "OK Paul! I'm staying here to cure the Fremen. I guess that it will take me at least a couple of days." |
| Chani, COME WITH ME (list 5) | 394 / 391 (ill place, b[0xf9] > 0; action 2) | "No Paul! I have to stay here to cure these Fremen." |
| Chani, message 9 | 695 / 689 | "Paul, I'm so happy! I've managed to cure everybody, here in \x81-\x82." |
| Troop chief | 507 / 510 (0x800; the CD also phase 0x60-0x64) | "Chani has cured all of us, \x93" |

The \x81-\x82 names are staged at every line of a speaker below 9 before phase 0x64 (`9519`): they name ds:11db, the latest ill place. Chani's message 9 in a dream therefore names the next ill place when one is left, not the cured one. Action 13 (`a28e`) zooms the globe on a place elsewhere; the engine logs it and does not build it.

### Chani's cure

- **What she needs.**
  - Phase 0x5d, set only by her STAY HERE answer in room 2 of an ill place (condition 366, action 11, the first time only).
  - Her record at a place (byte 2 = 0x80) that has an ill troop (`1e24`).
  - Paul not in her room. Each period `1d9f` skips the step while persons_in_room has her bit (7). Her line says it too: "don't stay here or I won't get anywhere".
- **How long.**
  - ds:f9 grows by 8 a period (`1eda`), and STAY HERE adds 0x10 (`9548`). From 0 that is $(\mathtt{0x100} - \mathtt{0x10}) / 8 = 30$ periods, nearly two days.
  - Each period she is moved to room 2 of her place (`1e01`).
  - While ds:f9 > 0 she refuses to come along.
- **The recovery** (ds:f9 wraps to 0).
  - Every troop at her place loses 0x400 and gets 0x800.
  - Her message 0x709 is queued, and ds:f8 − 1.
  - ds:11db = the first place with an ill troop left. Paul must bring her there and tell her to stay. The phase is already 0x5d, so her STAY HERE adds 0x10 again.
  - The stopped bit stays. A spice troop's viability check clears it the next period; an army troop trains with it.
- **The end.** With no ill place left, `11cb` is called directly: phase 0x60 and ds:ff = 0, with no phase triggers. Chani goes to room 2 of the Harkonnen palace (place 1). Stilgar: "Let's go and see Chani." / "I don't remember where we left her. Maybe you can try to contact Fremen." (condition 320).

### Phase 0x64: Chani has vanished

- **How it comes.**
  - **CD:** `1ebe` runs when a map contact closes (`7b79`) and before an in-person troop chief's lines (`93a2`). With the troop's 0x800 and phase 0x60-0x63, it calls `121f` with 0x64: the phase triggers, then the callback.
  - **Floppy:** no such code. The contact line "Oh! Chani isn't with you... She vanished! Nobody has seen her." (condition 504) carries action 12, the next chapter. On the CD the same line (507) has no action.
  - **Both:** closing the contact clears the troop's 0x800, along with word 0x12's 0x1200 and word 0x10's bits outside 0x3f0 (`7b7c` / `889a`). Built 2026-09-30 (see "Closing a map contact").
- **The callback** (the table's entry for 0x64 is the byte 0xe9 at `11e6`: with the next word, the first entry, it forms `jmp 1f13`).
  - It takes the Harkonnen fortress with the largest latitude word above −100 (type ≥ 0x28 without status bit 3, `5d36`) where no Fremen troop is attacking (occupation exactly 6, `5098`).
  - The scan goes on while the next record's first name is below 8.
  - Chani goes to its room 3 (her record = 03, type, 80, place + 1), and ds:f2 = (first name << 8) | last name.
  - Feyd-Rautha's COMM message 0x2b0a follows ("Ahh, your little darling is in my hands. I don't think you will see her again soon, little pup!"), with "A message has arrived in the palace" (0x201).
  - **CD:** the scan starts at place 2. With no candidate, Chani goes to place 0, the Atreides palace.
  - **Floppy:** the scan starts at place 0. With no candidate, she stays where she is (still the COMM message).
- **The original, captured.** Spice86, floppy, the patched chapter 20 save. Right after "Oh! Chani isn't with you...":
  - ds:2a = 0x64;
  - Chani's record 03 2d 80 06 (place 5, Arrakeen-Harg, room 3);
  - ds:f2 = 0x0106 (Arrakeen-Harg);
  - the COMM list gains 0x2b0a;
  - vision 0x201 is queued;
  - the contact's close clears 0x800.

  The engine gives the same place and values.
- **For the next queue item (Chani's kidnapping, not built here).**
  - In phases 0x64-0x67 every troop's motivation counts 40 less, at least 10 (`6f31`). Stilgar: "We all like Chani a lot. I'm sure her disappearance will have a bad effect on the motivation of the Fremen troops."
  - Thufir (condition 126) suggests espionage. A spy at her fortress says "One of my men told me that he was sure they had a prisoner." (condition 588, w[0x4e] == w[0xf2]).
  - Found in her room, Chani's "Oh Paul! I was so scared!..." (condition 360) has action 12, which brings phase 0x68.
  - The dialogue data also lets Gurney's STAY HERE answer at a sietch with army troops ("Good! I'm going to try to teach these Fremen...", condition 288, action 12, once) move any phase to the next chapter. The first time at 0x5c or 0x5d, it would skip the rest of the epidemic.

### Built

- **World** (story.cpp):
  - `illnessNewDay` (the picker, in `runPeriod` at slot 0, before the stage-7 gate);
  - `chaniCurePeriod` and `chaniCureStep`: the period step, the cure, phase 0x60 through `phaseCallback(0x60)`;
  - `chaniStaysHere` (STAY HERE);
  - `illTroopAt` (the CD's chain or the floppy's first troop);
  - `curedTroopMet` (CD only) and `clearCuredBit`;
  - `chaniPrisoner`, the 0x64 callback, in both release variants.
- **GameScreen:**
  - the contact's close runs `curedTroopMet` and `clearCuredBit`, then the story;
  - a contact line's action 12 applies at once (`nextTroopLine`);
  - `startConversation` runs `curedTroopMet` for a troop chief;
  - `stageIllnessNames` runs in `startConversation`, `presentVerb` and `presentLine`, and the current place's names come back when the talk ends;
  - the troop menu greys the three rows of an ill troop;
  - a click on a greyed contact row closes the contact.
- **Log lines:**
  - "World: epidemic at place ...";
  - "World: Chani stays at place ... (cure ...)";
  - "World: Chani has cured the troops at place ...";
  - "World: the epidemic is over; Chani is taken to the Harkonnen palace (phase 0x60)";
  - "World: troop N, cured by Chani, is met at phase ...: phase 0x64";
  - "World: Chani is held at place N, room 3";
  - "Talk: speaker N, the ill place N named (9519)";
  - "Troop command: ... is greyed: the contact closes".
- **Checks:**
  - `scripts/check_epidemic.sh` (`dune_story_setup=epidemic`, both releases). It covers two sietches falling ill on two days, the message, the contact lines, the three greyed rows, Stilgar's line, Chani's talk and STAY HERE (phase 0x5d), the 30-period cure, message 0x709, the second sietch, phase 0x60, the cured troop's contact (CD `1ebe`, floppy action 12), Chani's prison, Feyd-Rautha's message and the motivation − 40.
  - Fidelity scenarios `epidemic-contact` and `epidemic-cured` use patched chapter 20 saves. The original is in `captures/epidemic/`.
- **Not built:**
  - action 13's globe zoom;
  - the Harkonnen raids;
  - the other bits the contact's close clears;
  - the troop menu's other greys (the original's cured troop also has MODIFY EQUIPMENT greyed).

## Chani's kidnapping and rescue (2026-09-29)

Queue item 7, traced in the CD 3.7 executable (OpenRakis' asm/cd/DNCDPRG_RECENT.ASM, capstone on `DNCDPRG.EXE`) and in the floppy image (`DUNEPRG.unpacked.bin`, addresses found by their bytes), with the dialogue data. Checked on Spice86 with a patched save (`scripts/dune_save_patch.py`). The demo's "Chani gonna be kidnapped by Feyd-Rautha" is phases 0x60 and 0x64 (see "The Fremen epidemic"); this section follows her from there.

### Addresses

| What | CD seg000 | Floppy |
| --- | --- | --- |
| Phase 0x64: her prison (room 3 of a fortress, ds:f2, COMM 0x2b0a) | `1f13` | `222e` |
| Motivation − 40 in phases 0x64-0x67, at least 10 | `6f31` (in `6efd`) | `7c99` |
| Dialogue action 12: (phase & 0xfc) + 4, once | `a235` -> `121f` | `aa1e` |
| Phase 0x68 and 0x6c callbacks: nullsubs | table `11e7` | |
| The speaker's flags into ds:18, the time since its stamp into ds:16 | `94f3` (from `9f9e`) | `9fb7` |
| COME WITH ME: flag 0x40, stamp word 8, ds:10 bit | `9603`-`9616` | |
| STAY HERE: flag 0x40 cleared, stamp word 0x0a, ds:10 bit cleared | `9556` | |
| The talk's close: flags + 0x20, − 0x04; the HUD follows flag 0x40 | `2997` -> `97cf`, `9825` | |
| Gurney, Stilgar and Chani staying at a staged place (ds:f7) | `3385` | |
| A sietch lost: the first nine characters there held in room 3 | `74d3`-`74e8` | `821a`, `823a` |
| Charisma with the motivation spill | `6f78` | `7ce0` |

### How she is held

- `1f13` puts her record at (room 3, the fortress's type, 0x80, place + 1) and ds:f2 = the fortress's names; Feyd-Rautha's COMM message 0x2b0a follows. The fortress is the one with the largest latitude word over −100 that is not Atreides and has no attacking troop (see "The Fremen epidemic").
- Nothing else moves her. The only code that reads her record directly is the cure step (`1d9f`), ds:f7 (`3385`) and `1f13`. The character-table loops (`1d66` daily, `2170` the room changes, `6dbb` a fortress turned sietch, `74b6` a sietch lost) treat her like the others: a fortress that becomes a sietch two days after its capture moves her to room 2 of the new sietch (`6dbb`).
- The fortress's room table (`cs:1d35`, three rooms for types 0x28-0x2f) keeps room 3.

### What Paul learns, and from whom

| Speaker | Condition (CD / floppy) | Line |
| --- | --- | --- |
| Feyd-Rautha, COMM | message 0x2b0a | "Ahh, your little darling is in my hands. I don't think you will see her again soon, little pup!" |
| Thufir | 126 / 126 (phase 0x64) | "Chani kidnapped by Feyd-Rautha Harkonnen. That's not good. I wonder where Chani is now, probably not in the Harkonnen palace. My guess is that she is in one of these Harkonnen fortresses. Why don't you use espionage troops to try to locate her?" |
| Stilgar | 126 / 126 | "We all like Chani a lot. I'm sure her disappearance will have a bad effect on the motivation of the Fremen troops." |
| Any troop chief | 625 / 623 (phase 0x64, a roll of 1 in 8) | "We're all sad about Chani. Where can she be now?" |
| A troop at her fortress | 512 / 510 (ds:f7 bit 7) | "Chani is here." |
| A spy at her fortress | 588 / 586 (occupation exactly 5, w[0x4e] == w[0xf2]) | "One of my men told me that he was sure they had a prisoner." |

- The spy's line comes after its count ("We've seen N Harkonnen troops.", 587): before that, lines 583 and 585 end the list. ESPIONAGE (`6a45`) marches to the nearest hidden fortress within 30 cells (ds:e2/e4), so a spy reaches her fortress only while it is hidden and near one of Paul's sietches.
- "Chani is here." needs no spy: any troop at her fortress says it, from `3385`'s ds:f7, when the contact is not at Paul's place.
- Paul still cannot land there while Harkonnens hold it (`503c`: he is shot).

### How she is freed

- **Taking the fortress** (`7443`, by battle or by the vegetation) does not touch her record or the phase. It makes the landing safe (`503c`), nothing more. The motivation stays − 40.
- **Meeting her.** In room 3, TALK walks her list 0 first. Its condition 360 (CD; floppy 357) is phase 0x64-0x68: "Oh Paul! I was so scared! I'm so glad you're able to deliver me from these Harkonnen thugs." (floppy "Oh Paul! I was scared to death... I'm so happy you've been able to deliver me from these Harkonnens."). The line is said once; its action 12 moves the phase to (phase & 0xfc) + 4 = 0x68, and `121f` runs the phase triggers and the 0x68 callback, a nullsub.
- **The morale.** `6efd` subtracts 40 only in phases 0x64-0x67, so 0x68 ends it: every troop's motivation counts in full again. No charisma comes with it. Stilgar at phase 0x68 (321 / 319): "Good to see you with Chani again. The Fremen have recovered their motivation!"
- **The motivation rule.** With $m$ the troop's motivation (+ 20 with ds:fa; + 30, at most 100, for an attacking troop at Paul's place; 100 for the ecology jobs 8 and 9; else at most 100), phases 0x64-0x67 give $\max(m-40,10)$ (a signed compare after the subtraction). An attacking troop elsewhere keeps its unclamped $m$. It weighs in battles (`342d`), the chiefs' consent (`95c1`), and the contact lines (ds:36).
- **The original, captured** (Spice86, floppy, `captures/chani/rescue`, the patched chapter 20 save): ds:2a 0x64 -> 0x68 at her line; ds:18 = 0x30 (her flags) through the talk; COME WITH ME sets her flag 0x40 and ds:10 bit 7 (0x20 -> 0xa0); the talk's close puts her on the HUD (ds:1153 = 7).

### Gurney's skip (condition 288)

Gurney's STAY HERE answer at a place with a training troop (CD 288 / floppy 287, `b[0x66]`: ds:66 counts military training) is "Good! I'm going to try to teach these Fremen the handling of arms." with action 12, once. It moves any phase to the next chapter the first time it is said:
- at 0x64-0x67 it ends the kidnapping without Chani: phase 0x68, the motivation back, Stilgar's "Good to see you with Chani again" while she is still in room 3. Her line then still comes when she is met (360 accepts 0x68) and brings 0x6c (a nullsub);
- at 0x5c-0x5f it would skip the rest of the epidemic; at 0x60-0x63 it would bring the kidnapping itself (`1f13`).

Most players say it early (the first time Gurney stays at a sietch with an army troop), so it rarely lands in these chapters. The engine follows the data.

### Her other roles

- **The love scene** (phase 0x48, `11139`, floppy `1502`). Her night line in the desert (condition 372, action 12) brings phase 0x48: charisma + 10 through `6f78` (so every troop's motivation + 2 or + 3), the scene 0x1313, her flags + 0x10 ("follows Paul now and always") and − 0x02, ds:1178 = the Fremen troops + 2 (two more rallies bring Leto's death, phase 0x4c), four places revealed.
- **The kiss over the desert** (actions 05 and 06 of scene 0x1313; 05 is `seg000:1422`). CHANKISS sprite 0 at (78,33) and sprite 1 at (26,4) lie over whatever view is up; captures `chapters/ch11` c11-40-c5, c6, c8, c9 show them over the night desert. The engine drew them over rooms only and does so over the desert too since 2026-12-24 (DOS floppy and CD). The lines between the shots have the plain night desert behind the speaker (c11-40-c7), so no kiss is drawn under a talk. The silhouettes then equal the captures' (2640 pixels of sprite 0 and 13118 of sprite 1, at most 0.64 % different); the landscape behind them still differs, and the engine reaches the shots some clicks later than the original. `scripts/check_love_scene.py` (setup `love-desert`, a constructed state).
- **Following Paul.** Her COME WITH ME answers read her flags through ds:18: before the love scene "Follow you? Okay but I don't want to travel far from this place." (368), after it "Yes Paul, I want to follow you, now and always." (395); STAY HERE likewise (368 / 395). The epidemic's refusals come first (394).
- **Her lines by phase** (CD numbers): 373 (0x48, at the place where they met, names 0x0503), 374 (0x4e "Ask Stilgar!"), 375 (0x4f the worm), 318 (0x50 Thufir and the worm), 376-380 (0x54-0x57 her father), 349 (0x58 meeting Kynes), 293 and 365-367 (the epidemic), 360 (0x64-0x68 the rescue), 241, 134 and 135 (the final attack), 104 (0xc8 the end).
- **Healing the sick:** "The Fremen epidemic".

### Found on the way

- **ds:18 and ds:16 were never staged.** `94f3` stages the speaker's record flags (byte 15) into ds:18 and the time since its stamp into ds:16 before every line search; 53 conditions read b[0x18], among them Gurney's introduction (231, flag 0x20: not yet talked), the companions' lines (0x40: with Paul), Chani's before and after the love scene (0x10), and Gurney's espionage hint (266, w[0x16] > 0x10). The engine left ds:18 at its initial 0, so after the love scene Chani still answered COME WITH ME with "Follow you? Okay but I don't want to travel far..." and could say her first-meeting line (368, action 11: phase + 1) again.
- **Flag 0x40 was never kept.** COME WITH ME and STAY HERE changed only ds:10; the original's talk menu (`9825`), the HUD and ds:18 read the record's flag 0x40. The talk's close (`97cf`) also sets flag 0x20 and clears 0x04.
- **The floppy's "Muad'Dib".** Phase 0x2c wrote the CD's COMMAND id 0x109 into ds:1201; the floppy (`14a9`, ds:120e) writes 0xfd, so a floppy game from a new start said "Oh, GAME  PAUSED!" for "Muad'Dib".
- **A sietch lost** (`74b6`, floppy `821a`): the first nine characters staying there go to room 3 of the new fortress, as Chani does in `1f13`. The engine left them in their room of the old type, so they were absent.

### Not built / seen on the way

- `2170` / `221d`: characters left in the desert walk to the nearest place and set flag 0x04 when it is Paul's ("If this was a race, I won!", conditions 37-40). The engine does not move them.
- `1d66` (daily): a character whose place changed type, or whose room is past the type's room count, goes to room 1.
- The Harkonnen raids (`1f64`/`2017`, `1fcb`): a sietch taken by a raid also holds its characters.

### Built

- `World::changeCharisma` returns the spill; the phase callbacks 0x2c, 0x48 and 0x50 use it and log "Story: phase N: charisma A -> B, every troop's motivation +S (6f78)".
- The daily Harkonnen production (`1cda`, floppy `201d`) counts the places that are not Atreides (`friendlyPlace`, `5d36`): no hidden sietch, no held fortress.
- `Conversation::findEntry` stages ds:18 and ds:16 (`94f3`); `World::setTravelling` (COME WITH ME / STAY HERE, the companion sent home) and `World::talkEnded` (`97cf`).
- Phase 0x2c's "Muad'Dib" id follows the release; `battleLost` holds the characters in room 3 ("Battle: character N is held in room 3 of place P").
- The 0x68 callback logs "Story: phase 0x68: the kidnapping is over; ...".
- **The speedrun bot** (the fixes above changed its runs from Stilgar's spill on). Two bot bugs came up and are fixed: after its last known fort fell with only hidden ones left, the bot kept the last attack group "busy" for good, so no troop was free and no spy went out (the CD full run stalled on day 46 and the Emperor ended it on day 97); and it held the war council at place 2 while that was still a fort (no troop training there to convert it), where Jessica refuses to stay ("Oh no Paul! I don't like this place"), when place 4 was already a sietch. It also logs "war: N known fort(s), M hidden, ..." every 16 rounds.
- **Checks.** `scripts/check_chani.sh` (`dune_story_setup=chani` and `chani-gurney`, both releases): the spill at 0x2c, 0x48 and 0x50; the prison and ds:f2; − 40 with the floor of 10; Thufir, Stilgar, the spy's "Chani is here." and "prisoner"; the fortress taken (still 0x64, still − 40); Chani in room 3; her line and phase 0x68; COME WITH ME "now and always"; Stilgar at 0x68; Gurney's skip; Stilgar held in a lost sietch. The fidelity scenario `chani-rescue` plays the rescue on the patched chapter 20 save, with the original in `captures/chani/rescue`.

## SKIP TO DESTINATION on the CD: no approach clip (2026-09-29)

Queue item F1. The diagnosis, with the Spice86 memory dumps, is in notes/f1-cd-speedrun-desync.md.

| What | CD seg000 |
| --- | --- |
| The approach clip, the CD's landing (SIET, PALACE, FORT) | `travel_arrival_landing_sequence`, `488a` |
| Called by the scene reload only when ds:4732 bit 0 is set | `2dfb` in `2db1` |
| The pump's normal arrival arms it: ds:4732 = ds:11C9 & 1 | `loc_4fb0` in `travel_pump` (`4f0c`) |
| SKIP TO DESTINATION: closes the flight video, fast-forwards, jumps to `loc_4fc3` | `4ffb` |

- A flight that runs to its end lands with the clip. A skipped one jumps past the ds:4732 store, so the room is drawn at once, with no clip and no landing animation. Measured on Spice86: ds:11C9 = 5 before the skip, ds:4732 stays 0, and the exterior is on screen 250 ms after the click.
- **Built.** `GameScreen::flyToward` records `_flightSkipped`: false at the top, `skipping` after `stopCdFlightView()`. The hostile-zone warning clears `skipping`, as the original hands the flight back to the pump, whose arrival arms the clip. `travelTo`'s CD branch plays `playArrivalVideo` only after a flight that was not skipped, and never falls through to the floppy's `animateOrni(-1)`, so capture runs no longer dump a CD "orni-landing" frame. The log says "Travel: skipped to the destination, no approach clip".
- **Checks.** `scripts/check_cd_flight_skip.sh` runs two real-time CD flights (the first hop of `cd-speedrun-day1`). Skipped: no clip, and the next click is the exterior's up arrow into the sietch. Left to finish: "SIET.HNM approach clip (result 0)". Fidelity `cd-speedrun-day1` rose from 25.0 to 65.3 %: sp-05 0.8 to 94.3, sp-19 6.9 to 96.3. The rest of the gap is the CD talk layout (F1b), the exterior panel colours (F1c) and the sky (F3).

## Paul's head on the panel (2026-09-29)

Queue item F8. The head above the command box is ICONES 0x10 + ds:E8 at 150,137, drawn over the hinge (ICONES 15 at 126,148). E8 runs from 0 to 10, and 10 (frame 26) faces the player. The routines are the same on both releases; their callers differ.

| Routine | CD seg000 | Floppy |
| --- | --- | --- |
| Draw the hinge and the head | `1797` | `1b2c` |
| Redraw: the rect ds:1E6E (150,137 to 170,160) restored, then `1797` | `17be` | `1b53` |
| Up: one frame every 8 ticks to 10, nothing while travelling | `17e6` (ds:11C9) | `1b64` (ds:11D6) |
| Down: one frame every 8 ticks to 0 | `181e` | `1b82` |
| Fold: 9, a wait, 8 (only when not 0) | `1843` | `1b98` |
| The line wrapper: skipped when ds:28E7 != 0; sets ds:CE66 while it runs | `1803` | none |

| Event | CD | Floppy |
| --- | --- | --- |
| LOOK AT MIRROR (down) | `0eac` | `1279` |
| RESTART GAME from the game-over menu (ds:46D9 set: DEAD2.HNM, down as its first frame shows); from the mirror the head is already down | `0e47` -> `0e6c` | `1197`: the mirror's zoom out (`11a7` -> `1239`), then `124a` |
| Game over (DEAD.HNM, down as its first frame shows) | `0dc2` -> `0e66` | none |
| Paul collapses in the desert (DEAD3.HNM, five frames with the head redrawn, then down; not built in the engine) | `3757` -> `0e77` -> `0ea3` | |
| THE BOOK (down) | `aee1` (ui element 03) | `ae77` |
| Travel confirmed (down) | `4745`, only when (ds:11C9 & 3) == 1: the ornithopter | `4f55`, every travel |
| The departure transition | `47ad`: ds:E8 = 0 at once when not leaving from the cockpit (the worm); `47db`: down for the cockpit's take-off | `4fc7`, `5019`: down in both cases |
| A character's line (lip-sync id < 0x10, ds:46EB == 0) | `9fec` -> `1803` (down) | none |
| ui_enter_room_view at the start (fold) | `1868` | `1bbc` |
| Up | ui_present_room_screen `18b7`, draw_room_game_screen `2df8`, `2e7a`, the globe/map view `5a3a`, menu_npc_actions_cleanup `9895`, the globe element `b8e7` | `1c05`, `30ae`, `3126`, `67e0`, `b7e6` |
| The dream | `2c9a`: ds:E8 = 0 with the backdrop; `2c7f`: ds:E8 = 10 before the room | nothing: the head stays up |

- **The voice mode.** `cfa0` sets ds:28E8 (the default) to 2 when DNCDPRG finds digital voices and the language is 0 or 3; otherwise it stays 0 (text). The room view copies it into ds:28E7 (`1877`); the globe/map view forces 1 (`5a1a`). So the CD lowers the head for a character's line in text mode, and not with voices or over the map.
- **The originals, captured.** Floppy, captures/explore (ds:E8 in the memory dumps): 10 in the rooms, the talks, the map and the globe; 0 in the book, the mirror and its menus, the take-off and the flight (ds:11D6 = 5); 10 again at the exterior. CD, captures/cd-speedrun-day1: every character's line shows the head turned away, and it faces the player again after the talk. The floppy's dream (captures/saboteurs/message-memdump) keeps ds:E8 = 10.
- **Built.** `Panel` draws ICONES 0x10 + its head index last and keeps what lies under it; `Panel::redrawHead` steps it in place. `GameScreen::headUp`, `headDown`, `headFold` and `setHead` keep ds:E8 (`GameState::kHeadIndex`, so it is saved) and step 40 ms a frame; capture runs set the last frame at once, so a harness run always ends on it. `headForDeparture` follows the release; `_headTravel` keeps the head from coming up between the departure and the arrival; `lineHeadDown` is the CD's `1803`; the CD's game over lowers it. RESTART needs no call of its own: the mirror has lowered the head, and the new game's first room raises it from 0. `_voiceMode` models ds:28E7: it comes from the player's choice (see "The CD's voices"); a scripted run without the key `dune_cd_voice_mode` (0 to 2) keeps 0 and has no voices. The take-off animation draws the head over the view.
- **Check.** `scripts/check_head.sh`: real-time runs on both releases, and on the CD with `dune_cd_voice_mode=2` (the mirror, the room after it, the palace front, the cockpit, the take-off, the flight, the exterior, Gurney's first line), the head read from the pictures; capture runs of the same script must end on the same frames.
- **Goldens.** `cd/cd-leto-1..3` were replaced (the head turned away while Leto speaks, as the CD capture sp-20 to sp-22 shows). The other checkpoints whose head changed (`story-scene/scene-*`, `story-stillsuit/*`) stay within the tolerance and keep their goldens: no capture of those moments exists.

## The vision dream (2026-09-29)

Queue item F5. When Paul idles in a room with a message queued (0x1c2 ticks, CD `2b8a`, floppy `2e75`) and the sender is not there, the message comes as a dream. The two releases share the idea, not the code: the floppy's routine is not the CD's shifted by a constant.

### Floppy idle glance and chapter-17 input timing (2026-12-21)

The original floppy does more than wait for the dream threshold. After the
in-room sender check and outside a night attack, `2e45`-`2e89` selects VGA
effect `0x28` for idle ticks `0x32` through `0x95`, and `0x26` for ticks
`0xfa` through `0x15d`; it starts the dream at `0x1c2`. The intervening
windows do not select either glance. These ranges are original instruction
evidence, not a claim that every room or queued message has been tested.

In one instrumented English floppy chapter-17 replay at a 12 MIPS emulator
setting, a left press and release were sent at 106110 and 106200 ms. The
original entered the pending panel effect `0x14` at 106264 ms, entered the
fine idle-glance effect `0x28` at 106806 ms, and processed the release at
107533 ms. The original still showed the room at the 109580 ms checkpoint.
A separate replay's frame at 1000 ms after the preceding checkpoint had
12160 of 12160 aligned 2-by-2 blocks uniform in the 320-by-152 game view;
the 200, 500 and 1500 ms frames did not. The original driver code and call
sites tie this to the fine mosaic, not a generic conversation delay.

A second full chapter-17 replay captured both `0x28` and `0x26` entering
from the idle check, and 11 calls to the shared panel-fold handler during
loading, conversations, travel and troop orders. The panel effect is
therefore not specific to this one dialogue. This trace is still limited to
one English floppy route and emulator configuration.

The engine renders the blocking panel fold and defers input received during
it (on both DOS releases and at more menus since 2026-12-24, see "The
transitions between pictures"). For the observed open-hand state, the two side sprites close in two
steps before the fold and reopen afterward, with the original ten-tick wait
between each pair of steps. Other starting hand states and some fold callers
are not ported. Fourteen captured original frames match the fold renderer pixel for
pixel in the panel region, and a chapter-17 replay matches several original
fold steps after conversion to six-bit VGA colours. The replay confirms that
a release received during the fold is delivered afterward. A subsequent
original floppy test found that, when the same button was down at fold entry,
a second click during the fold was not delivered, whether it ended during
the fold or remained held until afterward. A fresh click after the fold opened
the map. In a separate test starting with the button up, a new press begun
during the fold and held afterward opened the map. The
engine now compares the last sampled and current left/right button states
across the blocking transition. This replaces the earlier FIFO replay of
every mouse edge, which was incorrect for that observed case. New engine REC
files store the sampled result, while existing DUNEREC1 playback retains its
previous event interpretation. Long-held input still does not refresh the
vision idle timer in REC/DEM as it does in ordinary floppy play; that separate
compatibility gap remains open.
`scripts/check_floppy_panel_fold_campaign.sh` reruns the chapter replay when
given the retained original frames and the matching chapter-16 saves through
`DUNE_ORIGINAL_PANEL_FRAMES` and `DUNE_CHAPTER16_SAVES`.

On macOS this real-time replay uses a test-only timer preload to reduce sleep
coalescing. The check requires a main-thread policy handshake and five startup
samples of a 5 ms sleep, rejecting a missing helper or a sample over 20 ms.
Those startup samples do not establish timing throughout the replay. The
comparison still accepts bounded progressing fold steps, rather than proving
that each frame appears at the original's exact time.

At the time of this trace the engine presented the dream too early at this
checkpoint and had no idle glances; both glances are built now (see "Floppy
idle vision glances"). Their interaction with the pending panel transition
needs separate original-versus-engine tests; neither a fixed delay nor this
single trace proves full vision timing parity. The local observation
and its limits are recorded in
`notes/temp/des33-condition-parity/observed-routes/ch17-vision-dec11/transition-observation-20261221.md`.

| Step | CD seg000 (`present_vision_dream`, `2bd2`) | Floppy (`2eba`) |
| --- | --- | --- |
| Stage the place for the conditions and the names 0x81/0x82 | `2bf1`, `2c1d` -> `331e`, `2e98` | `2ec8`, `2ee7` -> `35ca`, `3144` |
| A Fremen report goes to the place's troop (byte 9 of the place record; troop 3 for message 0x0e), lip-sync 0x0e | `2c23`-`2c43` | `2eed`-`2f0d` |
| Transition 6 into the backdrop | `2c92` -> `2c9a` | `2f4c` -> `2f54` |
| The backdrop | `2c9a`: ds:E8 = 0, VIS.HSQ sprite 0 | `2f54`: VIS.HSQ sprites 0-4 (five layers); the head untouched |
| The line (DIALOGUE character 16, list 4) | `96d8` | `a195` |
| The voice | `2c4a` -> `9ef1`: the line's voc with lip-sync when a voice file exists (`a6cc`, `a75c`) | none |
| Dequeue | `2a34` | `2d24` |
| Blank verbs | `2c52`-`2c5a` | `2f17`-`2f1f` |
| The shimmer: a frame task every 6 ticks, effect 0x0a | `2cc7` | `2f8e` |
| The wait (a click or a key ends it) | 0xbb8 ticks (`ddb0`) | 0x7d0 ticks (`d779`) |
| Back: ds:EA = 0xff, the room presented (al = 6) | `2c7a`-`2c8c`, ds:E8 = 10 first | `2f3f`-`2f46` |

- **The shimmer** is a palette rotation: colour 128 + i shows VIS's colour 128 + ((i + step) mod 64), one step every 6 ticks. Measured from the DAC dumps on both releases.
- **The waves.** The same effect 0x0a also moves rows over the rectangle (8,0)-(312,148) (ds:1478 on the CD, ds:1485 on the floppy; DNVGA 3500 with the table at 3487, DUNEVGA 3356 with 32dd; both read). The table is 116 signed bytes, a wave of five pixels each way (runs of shift by rows: 1x9 2x7 3x6 4x6 5x9 4x7 3x6 2x5 1x4 0x3 -1x3 -2x4 -3x5 -4x6 -5x9 -4x6 -3x6 -2x7 -1x8). At each step the wave starts one row lower, in a period of the 148 rows (about 4.4 s): the row it left is put back and each row of the wave is copied from the clean picture, shifted right by its entry. Sky, speaker, balloon or subtitle and map window all move. With the wave taken out, the map window and the speaker's face differ from the captures by under 0.2 per cent (cd-dream cdd-1-dream at phase 117, the floppy's sabm-1-message at 135). The engine did not draw it until 2026-12-24 (`scripts/check_dos_dream_wave.py`); capture runs without real time still show the flat picture. The pixels at the two sides of the rectangle are not kept as the original leaves them.
- **The floppy's line** is in the talk balloon (ICONES 0x1c tiles, blue under VIS's palette) at 152,17 to 316,101, in colour 240, which VIS's palette makes light.
- **The CD's line.** In text mode (ds:28E7 = 0) it sits at the foot of the view: the 9-row font, white with a dark one-pixel outline, from x 15, the last line's top at y 136.
- **The CD's map window.** The line carries dialogue action 13 (`callback_event_dialogue_line_0d`, `a28e`). Unless the words stand in a balloon (ds:28E7 == 1) or the place is Paul's own, it draws PALPLAN.HSQ sprite 7 at 168,23, the map window 176,32 to 288,88 centred on the place (`5b55`, `map_draw_zoomed_globe`), the markers (`5dce`) and ICONES 0x36 over the place (`62fe`). The floppy's capture has no window.
- **Evidence.** The floppy dream is built to match its capture (captures/saboteurs/message; message-memdump adds the memory: ds:E8 = 10, speaker 0x0e). The CD dream is built from the code above (and madmoose's annotations and ports), not from a capture, as the user asked. A CD capture had been taken before that change of plan (captures/cd-dream: a patched day-1 CD save, tests/fidelity/saves/cd-dream; series/ holds one frame a second). It shows the same screen: the dream about 3 s after the load, for 16 s, ds:E8 = 0, ds:47C4 = 0x0e, ds:28E7 = 0, then the palace front with ds:E8 = 10.
- **What was wrong.** The engine drew VIS sprite 0 alone (on the floppy a sparse layer, so the clouds came out mostly black), deleted the portrait, showed " Continue..." and waited for a click. It also spoke the report through the troop at Paul's place, not the one at the message's place.
- **Built.** `presentVision` keeps the portrait (`_dreamTroop` from the place record), sets the CD's ds:E8 = 0 and times the dream. `drawTalk` draws the release's backdrop, the floppy's balloon or the CD's subtitle, and the CD's map window (`drawPlaceInset`, only for the dream so far). The verbs are blank. `update` rotates the palette, waves the rows (`presentDreamWave`) and ends the dream; a click or a key ends it early (`endDream`). The mosaic into and out of the dream (transition 6) is built on both releases; see "The transitions between pictures". The dream's voice is in "The CD's voices" (Dreams).
- **Checks.** `scripts/check_dream.sh` (both releases, real time: the troop, the portrait, clouds not black, blank verbs, the head, the end by itself). Fidelity `saboteurs-message` (floppy) and the new `cd-dream`. `scripts/dune_fidelity.py` now also copies a scenario's CD saves (DUNE37Sn.SAV).

## The light of the hour and WAIT FOR EVENING (2026-09-29)

Queue items F2 (the evening fade), F3 (the exterior colours by time of day)
and F1c (the CD exterior's panel colours). One cause for F3 and F1c, and the
fade for F2.

### Addresses

| What | CD (seg000) | Floppy |
| --- | --- | --- |
| sky_palette_id_for_time | 395c / 395f, table ds:2280 | 3bea, table ds:28d6 |
| open_sky_or_skydn_palette | 3971 (resource 0x28 + ds:22e3) | 3bff (0x28) |
| write live / fade target | 398c / 39b9 | 3c16 / 3c36 |
| set_sky_palette | 388d | 3b13 |
| the periods' sky refresh | 38e1 (from 1b43) | 3b7b |
| the blend's step task | 3916, every 0x10 ticks | 3bb1 |
| drain a running blend | 390a | (the same loop) |
| WAIT FOR EVENING / MORNING | 0f48 / 0f67, preset 0fb2 | the same code |
| present with transition 0x2a | 189a (al = 0x2a), c108 | the same |
| draw_outdoor_backdrop (CD only) | 380c, bases ds:1972 | none |
| draw_SAL skips sheet 0 (CD only) | 3b68 | 3dde opens every sheet |

### The record

`sky_palette_id_for_time` puts the period of the day (time & 15) through the
table 8, 8, 9 x 9, 10, 10, 11 x 3 and adds (time >> 2) & 0x1c, four records
per day of the week: sunrise, day, sunset and night of days 0-7, the offset
table's entries 8-39. With $t$ the game time:

$$
\mathit{record} = T[t \bmod 16] + 4 \left( \left\lfloor t / 16 \right\rfloor \bmod 8 \right)
$$

Checked against the DAC of the captures: floppy evening/desert (time 3: 9),
evening/e39 (0x0c: 10), go-search se-02/se-03 (0x24, 0x25: 17); CD cd-dream
cdd-3 (8: 9). The engine used swift-dune's fixed 1, 3, 6, 16 (records 9,
11, 14, 24): right only for the day of day 0. SwiftDune's "min(day, 5)"
does not appear in the code.

### The ranges

The floppy writes SKY.HSQ's first 80 colours at 128 and the next 15 at 240
(the panel). The CD reads SKYDN.HSQ when ds:22e3 = 1 (every room but 0x1005:
loc_139EC sets it, 13A18 clears it) and writes 151 colours at 73 and the next
16 at 240; with ds:22e3 = 0, 80 at 128 and 16 at 240.

### The CD's exteriors

A place's first room on the CD is not the arrival video's last picture:
`draw_outdoor_backdrop` (380c) sets ds:22e3 = 1, calls set_sky_palette and
draws sprite 0 of resource room1_backdrop_base[kind] (ds:1972: 0x3c DS0
sietch, 0x72 DP1 palace, 0x7f village, 0x76 DF1 fortress, 0x84 DH0 Harkonnen
palace; a village's 0x7f becomes 0x7a + first name / 2, VIL1-VIL6). The
stills carry no palette. Then `draw_SAL` does not open sheet 0 (GENERIC, 3b68),
so the sky record's tail stays on the panel: blue by day. The engine drew the
PALACE.HNM picture (its sky a flat violet) and re-applied GENERIC's colours
(the yellow panel of F1c). DP1.HSQ under record 9 matches cd-speedrun-day1
sp-03 pixel for pixel. A village's VILG.SAL record, which gives the places of
its people, follows the first name too (above, "The room byte").

### The blend

`set_sky_palette` (388d) sets ds:46df (an outdoor view is up) and, unless a
blend runs toward the same record, writes the record. Each period passed
(1b23 -> 38e1) while ds:46df is set, when the record changes: the record
becomes the target (ds:46d6), ds:46d7 = 0x40 and the step task every 0x10
ticks, each step moving the live colours by (target - live) / steps left,
truncated. A room draw clears ds:46df (2e05, 08f0, ui_teardown_room_view
18de), so the blend stops when the view is left.

A flight keeps ds:46df: the periods that pass in it, skipped steps too, arm
the blend, and the arrival's set_sky_palette leaves the colours that are
already blending, so the place appears in the old light (ds:4233 still 0x12
to 0x13 in the captures of c5-02, c5-19, c13-02; the engine switched at once
until 2026-12-24, `scripts/check_dos_flight_sky.py`). The CD flight was read,
not compared with a capture of a period passing in it. The step task writes
the DAC under a talk too (captures/chapters ch05 c5-20-g1, 2.5 s after
c5-19, shows the finished light), and a room without a sky ends the blend
(c11-03-room2: ds:4233 = 0). The engine's arrival after SKIP TO DESTINATION
comes about a second sooner than the original's, so its blend is that much
further along at the same moment (c5-19, c11-02, c13-02). At ch08
c8-18-sihaya-clam the original is already done: its record had changed
before the flight's periods (inferred from the game times 33 and 41 for a
flight of 7 periods), so the engine is still a little behind the day there.

WAIT FOR EVENING (0f48) goes to period 12 of today, WAIT FOR MORNING (0f67)
to period 0 of the next day (only from period 11). Before dawn (EVENING from
periods 0-1, MORNING from 11-12) the record of time + 2 is set first (0fb2).
A running blend is drained (390a), the periods pass (each arming the blend),
and the view comes back through transition 0x2a (the spiral, segvga 2eea):
one pixel of each 8x8 block per step goes black through a 65-entry spiral
walked backwards, the new palette is set, and the new picture comes back
through the spiral forwards. The palette is still the old light (the blend
is armed, not stepped); the frame tasks do not run during the transition,
so the blend's 64 steps start after it. With the truncated step the first
visible change comes some 17 steps in. Measured (captures/evening, one
checkpoint every 500 ms): the spiral by 1.5 s, the first change at 3.0 s,
the evening reached at about 6.75 s.

A direct instruction trace through the English floppy WAIT FOR EVENING command
at 12 million emulated instructions per second reproduced all 40 historical
VGA frames in the evening capture. From the WAIT handler at 0170:135b, the
VGA driver entered at 53.320 ms, switched from clearing to revealing at
512.543 ms and returned at 1441.111 ms. It cleared one 8-by-8 lattice
position first and then cleared pairs each refresh. It revealed one position
per refresh at 70 Hz. The sky task at 0170:3bb1 ran at 1441.282 ms and
1516.967 ms. The original task dispatcher executes an overdue callback once
when control returns from the transition. Native state byte 0x4233 contains
the remaining number of palette steps. The runnable engine input for this
comparison is [floppy-evening.script](../../../../tests/regression/floppy-evening.script).

### Built

- `GameScreen::skyPaletteFor` (the record), `loadSkyRecord` (the ranges),
  `setSkyPalette` (388d), `skyPeriodChanged` (38e1, at once in capture runs
  except for the WAIT verbs), `updateSkyBlend` (3916), `spiralPresent`
  (transition 0x2a, paced at 11 ms a step, fitted to the capture), the WAIT
  verbs as 0f48/0f67; `drawBackdropStill` (380c) for the CD's first rooms and
  `drawCdDesert` for its open desert; the CD's draw_SAL leaves sheet 0's
  palette alone.
- The Amiga keeps its own table (`amigaSkyRecord`, the same rule).
- Checks: the comparison scene `evening` (captures/evening, real time) and
  `scripts/check_dos_flight_sky.py`.
- Not built: the engine's cockpit on the CD still draws SKY.HSQ.

### The CD's open desert (2026-12-24)

`draw_room_scene` (37b2) with ds:8 = 0xff and no flight goes 37eb -> 380c: no
landscape is built, a painted picture fills the view under SKYDN's record of
the hour. P = ds:1150, the place last arrived at or left.

- On P's longitude (any latitude) the picture number is the fine latitude
  (ds:7): P's kind gives the base (ds:1972: 0x3c DS0, 0x72 DP1, 0x7f
  village, 0x76 DF1, 0x84 DH0) and the count (ds:1977: 5, 4, 5, 4, 4). The
  village's number 0 is 0x7a + first name / 2 (VILn), 1-4 are DV1-DV4; the
  palace's are DP1, DP0, DP2, DP3.
- Elsewhere (384a-388a): with $h = ((lat \cdot 256 + fine) \oplus lng) + 1$
  in 16 bits, VG01-VG10 (0x88 + h mod 10) when P's status has bit 0 or one of
  the four map cells from the one before Paul's (407e, b58b) holds sprouts
  ((b & 0x30) == 0x10), else DN20-DN38 (0x42 + h mod 19).
- The VG pictures carry colours 17-31 and 224-239 of their own.
- No ornithopter is drawn and no people stand there; the rows end with Mixer
  Panel (2faa-2fd5 -> 2fa3).
- `scripts/check_cd_desert.py`; captures/worm-ride-cd cdw-01-desert (DP0)
  matches the engine in the view. The other pictures and the VG branch come
  from the code and were not compared.
- The horizon routine after the still (4e12) draws nothing on the CD: it
  works out a sprite number (ds:196a from ds:196d by the place's kind) that
  no other code reads, the leftover of the floppy's building in the
  landscape (586b).

### Harvesters in the desert (2026-12-24)

The last draw of the open desert on both releases: CD 4d06 after the still,
floppy 56de after the landscape. The counts come from 4e12/4ded (floppy
586b/5846). Paul on the longitude and row of ds:1150's place, at fine
latitude f (south of it):

- nothing unless the place has spare harvesters (byte 0x14) and f is at most
  their number;
- else a parked harvester, MOIS.HSQ (resource 0x31) animation 1 at
  (5 + 4f, 41);
- and when f is also at most the number of troops there with occupation 0 and
  equipment 0x80, it works: animation 0, a picture every 0x10 ticks, and
  sound 5 (SD5 / SN5). ds:f6 is 1 while a harvester is drawn.
- The floppy's MOIS.HSQ carries colours 113-127; the CD's has none (it uses
  96-110 of the sky record).
- The sound and the animation start when the view is drawn. The engine draws
  the same view again for each page of a talk and the like, which restarted
  both every time; only a new view (another place or step, a landing, the way
  back from the map) starts them now. Where the original draws the view again
  by itself was not traced.
- `scripts/check_dos_desert_harvesters.py` (a constructed save, both
  releases, with a talk at the first step). No capture of the original shows a
  harvester: read, not compared.

## The map contact's rows and view (2026-09-29)

Queue item F6. The same code in both releases.

### Addresses

| What | CD (seg000) | Floppy |
| --- | --- | --- |
| CONTACT FREMEN TROOPS | 86cc | (by bytes, not needed) |
| contact at Paul's place (short range) | 86b9 | |
| NEXT TROOP / the next troop with an icon | 86fa | |
| open the contact, patch the fifth row | 780d-783b (782d) | 8553 |
| the greys | 7847-78bb, menu ds:210c | 856d-85e1, menu ds:2772 |
| free equipment at the place | 7f27 | 8c38 |
| GIVE ORDERS TO TROOP from the room | 5a03 (inc ds:46f3) | |
| the DUNE MAP popup | 5a1a -> 5bb0 (first visit), dismissed at 5c03 | |
| EXIT GLOBE | bc81 -> 5a3d (no popup) | |
| " Others..." paging | d36d-d410, d423, d429, d45d | |

### The rows

The contact menu is ASK FOR MORE INFORMATION, CHANGE TROOP OCCUPATION,
MODIFY EQUIPMENT, MOVE TROOP and a fifth row. The fifth is patched when the
contact opens (782d: `mov ax,52h; cmp [46f3],1; adc ax,0`): CUT CONTACT (0x53
CD, 0x49 floppy) on a map visit, NO MORE ORDERS when the room's GIVE ORDERS
TO TROOP opened the map (5a03 bumps ds:46f3; that close returns to the room).
A march that ESPIONAGE or the search for equipment orders there closes the
popup through 8770 (`6a65`/`6a6b`, `77c5`; floppy `946a`) and zeroes the count
(877a), so the next contact from the map is an ordinary one. The engine had
kept it, and that contact offered NO MORE ORDERS and left the map for the room
(`scripts/check_troop_orders.py`, "room march"). MOVE TROOP is different: its
"Done" (`8214-8243`, floppy `8f31-8f3f`) goes straight to the map's menu
(`878c`, floppy `9486`), past 8770, so the count stays and the next contact
from the map still offers NO MORE ORDERS. The engine does the same; this is
not a fault to repair.
The static record holds NO MORE ORDERS on the CD and CUT CONTACT on the
floppy, which is why a memory dump alone suggests the releases differ.

The greys: the occupation, equipment and move rows start greyed. An ill troop
(word 0x12 bit 0x400) keeps all three. Otherwise the occupation opens unless
the troop prospects (job 1); a waiting troop (job 2) gets SELECT TROOP
OCCUPATION and nothing more; MOVE TROOP opens from phase 5; MODIFY EQUIPMENT
opens from phase 4, not while the troop repairs (word 0x10 bit 0x200), at a
place held (status bit 3) or not a fortress (type below 0x28), and only with
something free there (7f27) or carried (byte 0x19).

### The view

CONTACT FREMEN TROOPS does not move the map. It resumes the last troop
contacted while that troop still has an icon on the map, else takes the
next troop by id that has one (86fa). Only the short-range case (ds:1176
below 2) centres on Paul and contacts the troop at his place (86b9). The
engine centred the map on the troop, so the contact showed another part of
the planet. That was the "late-game terrain" of the saboteurs and epidemic
contacts. The engine has no troop icons yet: a troop whose place (or march
position) lies in the view stands in for "has an icon". (The DOS releases have
their figures since the sections on the floppy and the CD below; the stand-in
is only for the Amiga and the Sega CD.)

The DUNE MAP popup ("Map to command rallied troops") comes only on the way
in from the room (5a1a, first visit). EXIT GLOBE (5a3d) and the return from a
move order do not raise it.

### " Others..."

A command menu shows five rows from its skip byte. The fifth becomes
" Others..." (COMMAND 0xa0) when more records follow or the menu is
scrolled. After the last record, a scrolled menu still shows " Others...".
The row turns the page by four records (d423) or rewinds (d429). A rebuild
resets the skip. Built for the room menu (the endless-play battle shows it:
four Fremen chiefs after CALL A WORM).

### Built

- `drawTroop`: the greys, the fifth row by the way in (`_troopFromRoom`, set
  before the menu is drawn), a log line of the rows.
- `kRowContact`: no recentring, a troop in view (`troopInView`).
- No DUNE MAP popup after EXIT GLOBE or a move order.
- `drawRoom`: the " Others..." paging (`kRowOthers`, `_roomRowSkip`).
- Check `scripts/check_contact_rows.sh` (the ill troop's and the repairing
  troop's rows, floppy).
- Not built: the map's troop icons (6827/68d2); the CD run of the check (the
  saves are floppy).

## The CD flight's clips (2026-09-30)

Queue item F7. Only the order of the clips and screens has to match the
original (the user, 2026-09-28).

### Addresses (CD)

| What | seg000 |
| --- | --- |
| travel_pump: a flight frame a pass, a step every 0x300 ticks | 4f0c-4f31 |
| travel_probe_terrain_ahead | 4e8e-4ec4 |
| travel_select_flight_video | 4ec6-4f03 |
| travel_arrival_landing_sequence | 488a-48e3 |

### The rules

- **The pace.** The CD takes a travel step every 0x300 ticks (4f2e,
  3.83 s). The floppy's recordings show 0.64 s a cell, which the engine had
  used for both releases. Palace to Carthag-Tuek is 22 steps, about 84 s on
  the CD. The flight clips advance one frame a game-loop pass: 16 ticks,
  measured on the capture (MNT2 191 frames and MNT3 197 frames in about
  15 s each).
- **The probe.** After each step, the map bytes six and seven steps ahead
  are averaged whole, `(a + b) >> 1`, with the stage bits included. The low
  nibble 8 or more is rock. The engine averaged the low nibbles of the
  current cell and the one six steps ahead.
- **The choice at a clip's loop point.** On rock: MNT2 (sand to rock) from
  MNT1 or MNT4, else MNT3. On sand: MNT1 from MNT1, MNT4 (rock to sand) from
  MNT2 or MNT3, else MNT1.
- **The arrival.** A sietch (SIET) or the palace (PALACE): the minimap goes
  (489d). The clips run on over sand until MNT1 plays frame 0x3c (sietch) or
  0x16 (palace), then the approach clip plays. A fortress plays FORT.HNM. A
  village or the Harkonnen palace has no clip. SKIP TO DESTINATION has no
  run-in and no clip (F1).

The original's sequence on palace to Carthag-Tuek (captures/cd-flight-long,
the clip id at ds:dc00 read every second): take-off, MNT1, MNT2, MNT4, MNT2,
MNT3, MNT4, MNT1, SIET, the exterior. The engine's positions now match the
capture's step by step (ds:4/ds:6), and so does the sequence. The switch
times are within a few seconds of the capture.

### Built

- `kCdFlightStepMillis` (3834 ms) for the CD's steps.
- The probe of bytes 6 and 7.
- The clip frames at 80 ms, paced by the clock.
- The sand run-in before SIET or PALACE; no approach clip for a village or
  the Harkonnen palace.
- The blocking take-off and the spiral now let a harness script's
  checkpoints fall at their time (`waitPumping`), so the take-off shows in
  cd-flight-timed at 2-3 s, as in the original.
- `scripts/check_cd_flight_skip.sh` checks the unskipped flight's clip
  sequence against the original's (`DUNE_HARNESS_SECONDS` lengthens the
  harness's time limit).

## The CD talk screen and " WHAT ? " (2026-09-30)

Queue items F1b and F1d.

- **The zoom, both releases** (CD 3af9-3b55, floppy 3d80-3dc4, the same
  code). The speaker's anchor is the SAL character part's position, recorded
  as the room is drawn (CD ds:47f8/47fa). Clamped to 0xf0 and 0x71, it is the
  top-left of an 80x38 window that vga_zoom scales 4x (bp = 6) over the
  view. With no anchor there is no zoom (3b21). The engine had a 2x zoom
  round a guessed centre. The floppy's Leto window (186, 53) now equals the
  capture's (explore-16). On the floppy the window is chosen once a talk; see
  "The floppy zooms once a talk" below, also for what the CD's captures show.
- **The CD's text mode** (voice_subtitle_mode 0, subtitle_setup_layout 8d62)
  has no balloon. The line sits in the strip ds:223c at the foot of the view
  (it ends at y 0x92, loc_09025), with 16-pixel side pads, in colour 15 with
  an outline from portrait palette entry 240. The dream uses entry 8.
  layout_subtitle_lines (8e16) gives each word its width plus a 6-pixel gap
  from the 288-pixel budget. When the next word wraps, 8e5d restores the
  last word's unused trailing gap before commit_line distributes the space
  among the gaps between words.
  The last line and each line ended by a carriage return take 6-pixel gaps
  first (8e39-8e41, 8e74-8e80), and then nothing is justified when any line
  would still need gaps of 0x1e or more (8df0). The dream uses the same strip.
  The Sega CD keeps the old order and is not checked (see "The words in a
  floppy balloon").
- **" WHAT ? "** (F1d): the CD's menu_NPC_actions (setup_npc_dialogue_menu
  90bd-9118) is " TALK TO ME ", the speaker's verb, " WHAT ? " (the last line
  again, 9ed5) and STOP TALKING. The floppy's COMMAND1 has no " WHAT ? ".
- **The room rotation** of cd-speedrun-day1: ds:C5 is random at each
  landing. The original's were read back from its zoom windows: Carthag-Tuek
  8, Carthag-Harg 6, Carthag-Timin 2 and the palace 7, now set in the
  scenario (`dune_room_rotations`).

## The night battle view (2026-09-30)

Queue item F4 (built last, the user's order).

### Addresses

| What | CD (seg000) | Floppy |
| --- | --- | --- |
| location_arrival_hostility_check (ds:2b, backdrop) | 503c-5075 | |
| the room draw in a battle | 2dd3-2df8 | 308c-30ab |
| stage_28_night_attack_start | 0acd-0b1e | 0c51-0ca2 |
| its teardown | 0b21-0b44 | 0ca5-0cc1 |
| the particle task | 0b45 | 0cc2 |
| the menu in a battle | 2f1d-2f3b, then 2fa3 | 31c4-31e2 |
| the compass in a battle | | 329f -> 32be |

### What the original does

While Paul is in a battle (ds:2b, set by 5058 on arrival at a place in
battle, or at a place not the Atreides' with Fremen attacking it), every
room draw goes the night-attack way (2dd3). It clears ds:46df (no sky
light) and draws ATTACK.HSQ (colours 0, 128-183 and 240-254, so the panel
turns green): sprite 2 tiled from the top, sprite 3 from y 81, the backdrop
at (0, 76) and sprite 1 at (0, 134). The backdrop is a kept byte, CD
ds:11dd, floppy ds:11ea, 0x31 in both executables (the intro's night attack
draws it). It is patched by the place's kind at 505f-5075 (floppy
`5e1e-5e37`): 0x2f for a sietch, 0x30 for the palace, a village or the
Harkonnen palace, and for a fortress 0x33 on the CD but 0x31 + (type & 3)
on the floppy. Only the arrival (floppy `4288`) and each period of a battle
(floppy `1f2f-1f3a`) write it; the start of a raid does not (`2318-2328`),
and a loaded game holds what was saved (read; `endgame/endless-play`
ep-0-room shows 0x31). The engine keeps the byte so since 2026-12-24 (DOS
floppy and CD; the Amiga goes by the kind, as before):
`scripts/check_night_battle.py` on staged saves of both releases; ep-0-room's
view 4.17 % before, 0.87 % after (the particles). The particle task runs
every 3 ticks (0b10), and SN3 plays (0b1e).
The compass box is blank (floppy 329f).

The first room's menu is SEE DUNE MAP, MASSIVE ATTACK, FIGHT FOR A WHOLE
DAY and CALL A WORM (greyed before phase 0x4f). As in every room, the CD's
Mixer Panel (2fa3) and the people follow. With more than five records the
fifth row is " Others..." (captures/endgame/endless-play ep-0: the four
Fremen chiefs on the next page).

### Built

- `drawNightBattle` / `updateNightBattle` / `endNightBattle` (scene.cpp),
  with the engine's `NightAttack` simulation (the intro's) and
  `NightAttack::setBackdrop`. The menu goes on to the people, and the
  compass is blank.
- The simulation runs in real play only. Capture runs draw its first state.
- The place's Fremen troops stand in room 1 during a battle, at any kind
  of place (classify, 3187), so the menu lists their chiefs.
- Check `scripts/check_night_battle.sh`: the view, its backdrop, and the
  menu's two pages.
- Not built: the attack's sound (SN3.VOC, looped); MASSIVE ATTACK's denser
  pattern (the simulation's `massive` flag, set by the original's
  set_massive_attack); the troop icons the task also moves (0afb -> 5ba0).

## Harkonnen raids, merges, skill decay, the captain and the gauge (2026-09-30)

Queue item 10 (the wiki-audit gaps), the rules. The code is the same in both
releases unless stated.

### Addresses

| What | CD (seg000) | Floppy (unpacked image) |
| --- | --- | --- |
| actions_time_in_day_4, the raid | 1f64-2014 | 227c-232c |
| harkonnen_pick_attack_target | 2017-208f | 232f-23a7 |
| the byte that skips a raid | ds:11bc | ds:11c9 |
| the troop walk (merge, handler, skill decay) | 6c92-6cfa | 7a00-7a62 |
| the small-troop merge | 6d19-6d7a | 7a81 |
| the skill decay | 6d7b-6dba | 7ae3 |
| the captain's set-up | 31c9-31f5 | (likewise) |
| OVERPOWER THE PRISONER | 9584-95be | (likewise) |
| the battle gauge | 60f8-6143, 6144 | (likewise) |

### The raids

- **When.** A raid can come on slot 4 of the day. Before phase 0x3c it also
  needs 0x70 periods (7 days) past ds:1154, the stamp that phase 0x2c
  (Stilgar) writes. The day must be even (time & 0x10 clear). The skip byte
  must be clear; it is always cleared here, and every period of a Fremen
  attack sets it (739e). ds:0 is rotated left and the raid needs the bit
  rotated out (one time in two).
- **The target.** It is a sietch (type below 0x20), neither hidden nor in
  battle (status 0x82), and without an ill troop (1e24; the floppy's 2169
  tests the first troop only).
  - It needs Fremen troops other than the prospectors (ds:60 - ds:63).
  - It needs a fortress within 30: the nearest hidden one (ds:e2/e4), else
    the nearest known one (ds:dc/de). That fortress is not the Harkonnen
    palace, and holds Harkonnen troops but no attacking Fremen.
  - Of those sietches, the northernmost wins (the first of equals, starting
    from latitude 100).
  - The walk does not cover the table. It goes on while the next record's
    first name is below 8 (`2080`-`2083`, floppy `2398`-`239b`), as Chani's
    captor is sought (`1f3a`), so it ends at index 44: places 44 to 69 are
    never raided. The engine had walked all 70, and in the campaign bot's
    runs its first raid was on sietch 47. The DOS releases now stop where
    the original does (`World::raidedPlaceCount`); the Amiga's and the Sega
    CD's walks were not read and are unchanged. Read on both DOS releases;
    the original was not run. Check `scripts/check_raids.sh` (raid-walk).
    The campaign bot's constructed raids (`raid-safety-*`) had used place 54
    and now use place 18.
- **The raid.**
  - ds:c4 + 1. Twice, the first Harkonnen troop of the fortress gets
    occupation 0x8d, a move order, loses its hidden bit and lands at once
    (8357; with bit 7 it keeps that occupation).
  - The sietch is put in battle (status 2) and its troops defend it (83fd:
    occupation 6, the prospectors stop).
  - The characters staying there go to its room 1 (140ae).
  - A troop chief tells "The Harkonnens are attacking -!" (message 0x0c),
    or the prospectors' warning (0x0d) when they are there.
  - When Paul is there: room 1, ds:0b, ds:2b = 1 (the night battle) and the
    gauge (6144).
- **The outcome** is the usual battle (739e): a lost sietch becomes a
  fortress (74b6), its characters held in room 3. Every landing clears ds:2b
  and ds:fd first (503c).

### A ninth friendly troop at a place

- **The rule** (floppy `92c8-92ff`, CD `85cc-8603`), called by an arrival only
  (floppy `90bf`, CD `83c3`). A troop without the Harkonnen bit (+0x10 bit 7)
  that the link gave a slot above 8 is unlinked. The first troop of the
  place's list without that bit and with occupation bit 0x20 (held or freed
  people who do not work for Paul yet) leaves the game (floppy `744b`, CD
  `66b1`: unlinked, place word 0xfbc, occupation 0xa0, population 0, the
  equipment byte kept). The arriving troop is linked again and takes the free
  slot. The other links (after a battle, `75f9`) do not do this.
- **The engine** had removed the first troop with the Harkonnen bit instead,
  in every link, and left the arriving troop in slot 9. The DOS releases now
  follow the original (`World::makeRoomForArrival`); a removed troop gets
  0xfbc and keeps its equipment byte. The Amiga and the Sega CD are
  unchanged.
- **The place word.** 0xfbc is past the places (inside the last troop's
  record) and only `66b1` writes it. The engine had written 0, which would
  make the original read the start of its data segment as a place. The loops
  over the troop table that were read (floppy `2059`, `73d9`, `79fd`, `7cbf`,
  `7d37`, `bf50`) pass over a removed troop before they use its place word,
  so no effect of 0 is known; this was not tried in the original, and the
  code that reaches a troop by its number was not all read. Saves the engine
  wrote earlier keep their 0.
- **Run.** `scripts/check_floppy_ninth_troop.py` runs `921b` and `92c8` in the
  emulator on a constructed state and compares the chain, slots, place words
  and the removed troop with the save the engine writes after the arrival.
  The CD code was read, not run.
- **The campaign bot.** With the rule, `check_speedrun.sh campaign` blocked on
  the CD with seed 1: arrivals at its gathering places removed troops freed
  after their capture, and the army ran short. Where a place holds more than
  eight Fremen troops, counting those bound for it and a gathering about to
  march, the bot now gives its freed troops SPECIALIZE IN ARMY.
  **The campaign bot** with seeds 1-12 on both DOS releases now finishes all
  24 runs, measured at commit 4bd0fd6, with the raid walk stopped at index 44
  and main's bot safeguards. Before the raid walk was bounded, CD seed 8 and
  floppy seeds 5 and 9 did not finish on the round-4 engine before main was
  merged; that list did not hold for the merged head. Any change in the bot's
  orders or in the random rolls changes its whole run, so failing seeds move
  from one change to the next. The last fortress falls between day 40 and day 77.
  The call-back is for the DOS releases only, as the rule is: it first ran on
  the Amiga too and changed its runs (seeds 1, 3, 4 and 6 ended differently).
  `check_amiga_campaign_bot.py` pins the ending of seed 4 as the engine before
  played it.

### The troop walk

- **The merge.** A troop under 20 (× 10 men) is merged before its handler
  runs, if its occupation has none of the bits 0xe3, it lacks bitfield bit 7,
  and it is not the prospectors.
  - It merges into the troop at its place with the fewest men that still
    fits in a byte (the last of equals), counting only Fremen troops that
    are not 0xa0 and not the prospectors.
  - That troop gets the men and both troops' equipment, and speech word
    0x200: "A small troop has merged with us." (condition 528).
  - The small troop leaves the game (66b1).
- **The skill decay** runs after every handler, when the clock word is a
  multiple of 64. The mask is 0xc000 rotated left by the job class and
  masked with the speech word: bit 15 is ecology, 14 army, 13 spice. So a
  spice troop can lose a point of army and of ecology, an army troop only
  of ecology, and an ecology troop nothing. The wiki's "the other classes"
  is only true for spice.
- **The floppy's walk** (7a41) has no march test in the 0x430 branch: a
  troop that sulks, quarrels or is ill stops on the march until ds:fa is
  set. The CD's walk (6cd3) keeps it marching.

### The Harkonnen captain

- **Entering room 3** (31c9): his record's flag 0x10 (ds:10a7) mirrors his
  troop's occupation bit 4. ds:ee is cleared. ds:ed is 0xff when he is
  overpowered, else his troop's motivation.
- **His talk menu** (90c0) offers " OVERPOWER THE PRISONER " while he is not
  overpowered. This reading was wrong for both DOS releases and is corrected:
  see "The captain's threat is a companion's verb" below. The Amiga and the
  Sega CD still follow it; their code was not read.
- **The verb** (9584) acts once per speaker (the ds:ee bit): 0x29 comes off
  his motivation and off ds:ed. Below 0 he is overpowered: occupation bit 4
  and ds:10a7 bit 4, which his lines read as ds:18 bit 4.
- **Then block 0x85** is presented (character 16's list 5): "We were enough
  to handcuff him..." or "I can't overpower him alone...". His lines then
  tell of the fort he knows (cond 395, 435-438).
- **He is then shown with cuffed hands** (2026-12-23). When the speaker is
  character 12 and `ds:10a7` bit 4 is set, `ds:f0` is `0x0a`, else 0 (floppy
  `CS:9c92-9cad`, CD `91a0-91b2`). It is added to the offset of the talking
  animation and of the rest animation (floppy `a3f2`, `a509`; CD `995e`,
  `9aa2`), which moves both five animations on in `HARK.HSQ`: 0-4 use the
  sword sprites, 5-9 the cuffed arms (sprite 5), on the floppy and CD sheets.
  The engine played the sword set. It now takes the second set on the DOS
  floppy and CD. The floppy's hands equal the staged replay's (`cp-20` to
  `cp-24`; `check_floppy_people_drawing.py cuffed-captain`). The CD rests on
  its code and sheet: the CD engine was run on the staged captain
  (`dune_story_setup=captain`) and shows the cuffed hands, but no original CD
  picture of him was compared. The Amiga sheet also has the two sets; its
  code was not read and the Amiga is unchanged.

### The battle gauge

The gauge is 60f8 (floppy 6e98, callback 6ef5), over the place's chain:

- the Harkonnens' men H;
- for the Fremen fighting there (occupation 6), their men F, the Harkonnens
  they killed (word 0x0c) and their own losses (word 0x0e).

Each side's share still standing is men × 256 / (men + losses). The gauge
is 0x80 + 128 × (Fremen share − Harkonnen share) / the larger share, as a
byte. The division is a signed `idiv` of $256 D$ for the difference $D$ of
the shares, but a negative $D$ is extended with ones below (`cwd` and two
`xchg`, floppy `6ed8`-`6edd`, CD `6138`-`613d`), so the dividend is
$256 D + 255$; the quotient is truncated toward zero and halved with `sar`.
In a nearly even battle that is 0x7f or 0x81 one way and not the other. The
engine had two copies, `battleGauge` for ds:fd and `battleBalance` for the
place panel, both without the 255; `World::battleGauge` now serves both.
Run: `scripts/check_battle_gauge.py` (the original's two routines and the
engine's function on the same 4000 made-up chains; 1129 differed before,
none after). The rounding is for the DOS releases: the Amiga's and the Sega
CD's routines were not read, so they keep the plain division (the same check
builds the function for them). For the same reason their density window keeps
Paul's mark on the place he left while he flies or walks the desert
(`scripts/check_map_position_releases.py`). ds:fd = gauge | 1 is set when Paul lands in a battle (505c) or is in
a raided sietch (2010). The chiefs' contact lines read it (conditions
600-602: "we have nearly routed the Harkonnens", "very close", "severe
losses").

### Built

- `World::harkonnenRaid`, `pickRaidTarget`, `raidSource`,
  `raidSuppressOffset`, `mergeSmallTroop`, `skillDecay`, `captainEnters`,
  `overpowerCaptain`, `battleGauge` and `seedBattleGauge`.
- The row `kRowOverpower`, the night battle picked up in `battleCheck`, and
  the floppy's walk difference.
- A test key `dune_no_raids` for the epidemic check's setup.
- **Found on the way:**
  - The skip byte was written at the CD's offset on the floppy too.
  - `linkTroop` could link a troop twice. A raider that the move order had
    already landed was linked again and looped the chain; that fort then
    counted every Harkonnen troop in the game.
- **The bot adapts as a player would:**
  - It keeps its soldiers out of reach of a fortress that could beat them.
  - Its miners prefer fields out of reach.
  - It keeps in touch with every troop weekly.
  - Soldiers march to a raided sietch.
  - It gathers away from raid reach, and walks into a fort that its raiders
    left empty.
  - It puts the prospectors back to work after a battle.
  - It turns soldiers into miners when the spice runs short, and parks the
    council's allies in room 2 (see below).
  - With all that it takes longer: day 87 (floppy) and day 95 (CD), against
    62 before.
- Check `scripts/check_raids.sh` (raid, raid-paul, troop-rules, captain,
  characters) on both releases.
- **Not built** (the place panel's "Battle:", water and equipment lines are
  built since 2026-12-24, see "The place panel on the flat map"):
  - the map's troop icons (6827, 68d2: the icon scripts at ds:1672-1935,
    about 800 lines in dune-re's troop_icons.rs);
  - the density panel's TROOP OCCUPATION overlay (ds:4722, 563e/57b5): built. The panel's footer toggles between spice density and troop occupation; fields are coloured by the class mix of troops at or travelling to each place (0x55 spice, 0xaa military, 0xff ecology, mixed shades), with the title "TROOP OCCUPATION"; hovering a place shows its name and per-class counts, as in the original floppy.

## The characters, the room scans and the desert collapse (2026-09-30)

Queue leftovers.

### The room-leave scan

- **The scan** (CD ui_click_move_room 3faa-3fc2, run_room_leave_dialogue_
  scan 36d3, npc_auto_dialogue 3520). A move sets ds:0c to the room Paul
  heads for, pending_room_action 1, and arms the interrupt gate.
  - The first person in the room whose topic-4 line holds says it. The line
    is picked before that person counts as met (35a6 marks them afterwards).
  - A line with event 2 stops the move: Leto's "Where are you going so
    fast? I have to talk to you!" (room 4, Leto not met), Jessica's "DON'T
    USE THIS DOOR!", a sietch's "No, no wait!".
  - Other lines (Duncan's "Hey, that's not the way to the communication
    room!") let the move go on. The engine then closes their talk.
- **Capture runs** skip the scan, as they skip the entry scan, unless
  `dune_room_scans` is set. Check `scripts/check_room_leave.sh`.

### Which said lines come again (2026-12-24)

- **The rule.** A DIALOGUE entry is skipped only when it was said (byte 0
  bit 7), does not repeat (bit 6 clear) and has a bit of the walk's mask.
  TALK uses 0x80 (CD `93df`). Every line a room scan presents goes through
  `96f1` -> `9f8b` (floppy `a1a5` -> `a79b`), which forces **0x20**: entry,
  leaving, departure and the redraw after a COMM message. So a said line
  without bits 0x60 comes again whenever its condition holds. The engine
  used 0x80 and never offered it again. The Amiga and the Sega CD keep 0x80.
- **Seen in the original.** Floppy, `captures/chapters/day-route-v2/ch11`,
  `c11-21-inside`: entry 3408 (byte 0 = 0x00, condition 467, the welcome of
  a chief who is not recruited yet) has been said since chapter 5 (bit 7 set
  in the DIALOGUE block of that data segment, ds:cfe9), it is the only
  entry of the list whose condition holds, and the chief says it on entry.
  No capture shows a said line that stays away against the rule.
- **Which lines.** In list 4, 105 of 156 floppy entries and 110 of 161 CD
  entries have neither bit. Floppy entry numbers (conditions on ds bytes):
  - Leaving a room (ds:23 = 1): 400 (Leto, not while he is met), 736-756
    (Jessica: phases 8, below 36, below 88, by room), 1844 (phases 35-43),
    2392 (towards room 5 below phase 92), 2896 (phase 58, not following),
    3412 (a chief not recruited, towards a room above 3), 4292 (a recruited
    chief's). All but 400 carry event 2, so Paul is stopped each time, as
    long as the condition holds; each condition is one play changes (talking
    moves the phase, WORK FOR ME recruits, the follower can be left), or the
    move is one of several (the exit outside stays open).
  - Entering (ds:23 = 5): 404 (Leto, ds:0d = 5 and ds:10 & 0x180), 724
    (Jessica at place 0x2005), 728 (phase 6, room 2), 2888 (phases 60-63),
    3408 (b[36] > 35 on the first move inside the place).
  - Setting out with a follower who does not travel (ds:23 = 7, condition
    85): 732, 1076, 2400, 2664, 2892 (the CD also has one for person 3).
  - After a COMM message (ds:23 = 6): 1080-1088 (ds:e9 names the sender).
  - Reactions to being sent home or to a story step (ds:23 = 17 or 100 and
    up): one or two per person 1-8.
  - Persons 9 and 10 (ds:24 = 20 and 40), the chiefs' map and troop answers
    (15: ds:23 = 10-16) and the flight comments (16: ds:ea, ds:23 = 3).
- **The departure clears ds:23.** `474b` calls `40d5` at every departure:
  ds:23 = 7, the scan `36d3`, which ends with ds:23 = 0 (`36e8`). The engine
  set it only when somebody stayed behind, so an arrival's entry scan could
  still see a map contact's code and repeat a chief's troop answer.
- Check `scripts/check_dos_room_line_again.py ENGINE OUT` (entry 728 on two
  visits to the equipment room, and the follower cases below under
  "Companions who stay behind").

### Whose figures a scan stages

- **The rule** (floppy `a1a5-a1b0` and `a215-a220`, CD `96f1-96fc` and
  `9761-976c`). The entry and leave scans and the scripted lines stage a
  troop's figures (floppy `349a`, CD `31f6`: ds:2c-4b and the name words)
  only for character 0x0e, the Fremen (ds:42b2, CD 4756). A chief's lines
  are tested and spoken there with the figures staged last. TALK TO stages
  the troop first: the captain's (floppy `9e18`, CD `932e`), the Fremen's
  (`9e5d`, CD `9373`) or the chosen chief's (`9e81-9e8c`, CD `9397-93a5`).
  The other callers of `349a` are the troop popup's draw (`891b`, every
  time), its reaction line (`88d5`), the move order with the destination as
  the troop's place (`8feb`) and a box over a troop on the map (`861a`).
- **The engine** had staged every chief's own figures in both scans, and the
  popup opened from a room staged nothing. The DOS releases now follow the
  rule above, the popup stages on every draw and TALK TO the captain stages
  his troop. The box over a troop on the map is not built, so hovering there
  stages nothing. The Amiga and the Sega CD are unchanged.
- **No line changes with the game's own dialogue.** At room entry (ds:23 = 5
  or 6) the only topic-4 line of a chief tests b[0xe7], in the floppy's and
  the CD's DIALOGUE.HSQ, and no character but the Fremen and the chiefs
  tests ds:2c-4b at all (read with `scripts/dune_dialogue_dump.py`). The
  difference is in the figures that stay staged, and are saved.
- **Run.** `check_floppy_room_people.py held-fort-figures` walks past the
  chiefs of the held fortress and saves: ds:2c-4b are as loaded; in room 3
  they are the Fremen's. The original's code was read, not run.

### The characters on a landing and a new day

- **On a landing** (CD 2170, floppy 2488, from 4054), the first nine
  records, those not travelling with Paul:
  - Duncan at the palace goes to its room 4.
  - A character waiting in room 1 of another sietch or the palace, not in
    battle, goes one room further in. At the palace it goes to its own room
    (ds:144d by the record's byte 0x0e; room 6 counts as 10 before phase
    0x24).
  - Stilgar and the later characters wander the palace rooms 2-12 (not 3
    before phase 0x54, nor 6 or 11 before phase 0x24). The engine's random
    generator stands in for rand_iterated.
  - A character left in the desert walks to the nearest place's room 1
    (221d: 5344, 40ae), with flag 4 if that is where Paul lands.
- **In the desert**, STAY HERE now keeps the desert position in the record
  (ds:4 the longitude, ds:6 fine << 8 | row).
- **A new day** (CD 1d66, floppy 20a8, from 1c5c): a record whose place
  changed kind, or whose room is past the kind's room count (cs:1d35), goes
  to room 1.
- **The bot:**
  - It parks the council's allies in room 2, since room 1 empties on every
    landing elsewhere.
  - It reads a character's record again after landing: Stilgar wanders.
  - Check `scripts/check_raids.sh` (characters).

### The desert collapse (CD)

After 0x37 unrested steps the CD plays desert_collapse_cutscene (3757 ->
0e77): DEAD3.HNM's first frame, then its five other frames, each revealed
by transition 0x3c. That transition is the slow dissolve (segvga 2a10): a
15-bit LFSR walks the game area, 80 pixels a tick. Then the head goes down.
The WORMSUIT score is not built. The floppy has no cutscene: after 0x37
unrested steps it runs the 3a06 path instead - a text line
(sub_3097 with ds:15cf = 5, ds:15d1 = 1), sub_326F with cx = 5, then a
message (sub_DEBF, bp = 0xBFA3, al = 0x34), ds:0E7 is incremented, and Paul
faints (ds:11c7 is the unrest counter). Confirmed floppy-only; the engine
skips desertCollapse() on floppy, matching the absence of DEAD3.HNM.

### The night battle: sound and MASSIVE ATTACK

- The battle's start plays sound effect 3 (CD 0b1c: SN3.HSQ; the floppy's
  SD3.HSQ).
- **MASSIVE ATTACK** (7317-7396):
  - It sets the simulation's massive flag, whose fire is denser.
  - After the rounds, 20 rounds of rand_masked(0x201) force the sky flash
    to 0x0b or 0x11, with a wait of 0x28 ticks, 2 more when the high byte
    is set. The ticks are taken as 5 ms each, an assumption.

### Action 13 in person (CD)

The CD's action 13 (a28e) draws the map window on the line's place (ds:47e6)
whenever it is not Paul's place and the words are not in a balloon (ds:28E7 == 1).

- The line's place is a vision message's place when a chief delivers it in
  person, and the ill place for "We have to go to - to stem the epidemic".
- The dream already drew the window. The floppy's event 13 (a9ce) only sets
  ds:42ce to 600 (0x258): a threshold for the shared timer test
  (ds:42cc - ds:42ca >= ds:42ce) that fires sub_E611 / sub_E61E; it draws no
  map window. Confirmed floppy-only; the engine does not build it (CD path
  only).

### Closing a map contact

Closing a map contact (CD 7b7c-7b89, floppy 889a-88a7) runs every time: the
ds:4c test always reads 0, since 7b65 has just cleared it. It does three
things:

- word 0x10 keeps only 0x3f0;
- word 0x12 loses 0x1a00;
- byte 0x14 = the day.

Checked on Spice86 (floppy, the saboteurs' patched save, captures/contact-
close): troop 1's word 0x10 went 0x8300 -> 0x0300 and its byte 0x14 went
1 -> 5. The saboteurs section's "the event bits stay" is wrong for the
contact's close.

## The small troop rules (2026-09-30)

Queue item 9. The same code in both releases.

### Addresses

| What | CD (seg000) | Floppy (unpacked image) |
| --- | --- | --- |
| troop_location_do_stuff_upon_new_day | 6e20-6e81 | 7b88-7be9 |
| the sietch's ring | 6cfc | 7a64 |
| lower motivation (sulk below 5) | 6f93 | 7cfb |
| charisma loss (spill through 6f93) | 6fb0 | 7d18 |
| the contact's day (byte 0x14) | 7b86-7b89 | 88a4-88a7 |
| the duration phrase | 32c7-330f | 356b-35bb |
| the number written into it | d03c, e2e3 | ca9f, ddef |
| SPECIALIZE IN ARMY / ECOLOGY | 6a83/6a87 -> 6a89-6ac3 | 781d/7821 -> 7823-785d |
| the line routine | segvga 1a07 / 1adc | (DUNEVGA) |

### The rules

- **The new-day routine** is the first thing the spice (6fe5), army (71ef)
  and irrigation (76cb, once vegetation has started) handlers do. It acts
  on a day's first period (ds:46de).
  - A fortress still held two days after its fall turns sietch. Until then
    the rest of the routine is skipped.
  - **The ring (6cfc).** At a sietch (type below 0x20) that is not being
    irrigated (status bit 0), byte 0x0b grows by one a day, up to 12. It
    grows once for each working troop there, since every troop's handler
    runs the routine. The disc of that radius becomes Atreides land (644e:
    stage 0x20; vegetation cells keep theirs). The first rally set it to 2.
  - **The decay.** A troop more than 8 days past its byte 0x14 loses 1
    motivation (6f93). Byte 0x14 is the day it rallied (6701) or the day of
    its last map contact (7b89). Below 5 the motivation is 4, the troop
    stops (occupation bit 4) and sulks (speech word 0x20).
  - Then the north/south quarrel (see its section).
- **A charisma loss (6fb0)** goes no lower than 1. Its spill lowers every
  active troop through 6f93, so a troop can sulk from it. The engine had
  used a plain clip.
- **The duration phrase (32c7)** counts the periods since the job began
  (word 0x0a) into ds:42, and the days into ds:41.
  - A stopped troop says "but our job is finished".
  - Otherwise: below 3 periods "for a very short time", below 16 "for a
    few hours", below 32 "for 1 day".
  - From 32 periods on it is "for 12 days", with the days written over the
    number: three right-aligned characters ending after the digits, so 3
    days reads "for  3 days". The COMMAND record stays patched.
  - The engine's thresholds had been 4, 16 and 96, with no number.
- **SPECIALIZE IN ARMY / ECOLOGY.**
  - Choosing the troop's own job closes the menu with no answer (6a91).
  - Otherwise the job is applied and the troop answers (list 4, ds:23 =
    0x0a). A refusal restores the old job and speech word.
  - Accepted, a job of class 1 or 2 (occupation >> 2 not 0) clears
    equipment bit 7 (6abf). The harvester stays in the place's stock as
    free equipment.
- **Lines.** The line routine takes a 16-bit pattern that rotates left a bit
  each step, drawing where the rotated-out bit is set, with each pixel
  clipped to a rectangle.
  - A horizontal or vertical line runs from its left or top end and draws
    both ends.
  - Any other line takes max(|dx|, |dy|) steps with the error seeded at half
    the major delta, and never draws its start pixel.
  - Only two callers exist. The room draw passes 0xffff, clipped to the
    game area. The map's move route (81c5) passes 0x5555 in colour 0x0c,
    clipped to the map window. So "dithered lines" is the route only.
  - The engine had drawn rooms with ScummVM's line and the route with its
    own Bresenham. Both use `drawVgaLine` now.

### Built

- `World::troopNewDay`, `fortressConversion` (split out of
  `militaryTraining`), `lowerMotivation`, `troopContacted` and
  `dropHarvester`.
- `changeCharisma`'s loss path.
- `SentenceBank::patchCommandNumber`, and the duration phrase in
  `stageTroopForConditions`.
- `drawVgaLine` (room.cpp), used by the room renderer and
  `MapScreen::drawRoute`.
- Check `scripts/check_small_rules.sh` (`dune_story_setup=small-rules`),
  2/2.
- Not built: the route's map-seam case (81a3-81be).

## The Harkonnen-zone warning and the companion's fly-over lines (2026-09-30)

Queue item 8.

### Addresses

| What | CD (seg000) | Floppy |
| --- | --- | --- |
| travel_route_hostile_zone_check | 4182-41c5 | 43d6-4419 |
| the travel dispatch (companion aboard) | 35e9-3636 | 3889-38d6 |
| the warning with nobody aboard | 3637-366c | 38d7-3905 |
| the menu for pending_room_action 3 / 4 | 3551-3592 | 37f7-3834 |
| travel_pick_speaking_companion | 366f | 3908 |
| the ORNYCAB cabin | 368b | 3924 |
| the fly-over line (block 16 list 4) | 96d8 | a195 |
| the sighting scan | 40f9 | 4353 |
| the warning menu record | ds:1f9e | ds:2620 |
| CHANGE DESTINATION | 497a | 51fd |

### What the original does

The two releases run the same code. On each step of an ornithopter
flight, the check (4182) looks at the destination and the terrain. A
destination that is Atreides (5d36: a sietch, a village, or a place with
status bit 3) resets the accumulator ds:4726. Otherwise a step over a cell
of stage 0x30 takes 0x20 from ds:4726. The first such step arms
pending_room_action 4. SKIP TO DESTINATION stays greyed while the count
runs. When the accumulator wraps to 0, on the eighth step in a row, the
ornithopter is shot down (ds:46d9 = 2). The check also runs inside the
SKIP TO DESTINATION fast-forward (CD 4ffb, floppy 5de3), so the warning
stops the skip.

The flight pump then waits (ds:11ca) until a row is taken:

- **A companion aboard** (ds:1152). The ORNYCAB cabin comes up with the
  companion's head. The companion is the first slot when the second is
  empty or bit 7 of ds:0 is set, else the second slot; the engine had
  this the wrong way round. The line is the first in block 16 list 4 whose
  condition holds with ds:23 = 4. That is "Watch out! We are entering the
  Harkonnen zone...! We'd better get out of here fast!" (CD condition 703;
  floppy 697, with "... fast!"). The sentence mask is 0x20 (9f8b), so a line
  already said is never skipped.
- **Nobody aboard.** The cockpit is drawn (map_screen_draw_base: the sky and
  ORNYPAN). COMMAND 0xbf on the CD (0xb3 on the floppy), "  ****  WARNING
  ****\r\rENTERING HARKONNEN ZONE", goes at (0x66, 0x4e) in colour word
  0x200c.
- **The menu.** CHANGE DESTINATION opens the cockpit over the flight, and
  its Cancel carries on. IGNORE WARNING flies on. The CD's record also has
  " WHAT ? ": greyed with nobody aboard (3662), lit for a companion (357c).
  The floppy's record has only the two rows. There is no BACK TO STARTING
  POINT, which the engine used to offer.

**The sighting lines** come from the same block, with ds:23 = 3. The scan
stages the place's kind in name slot 4 and its side in slot 5.

- **The floppy** has three sides, from bearing + 0x60: below 0x58 "on the
  left", below 0x68 "ahead", else "on the right" (COMMAND 0xc2-0xc4). It
  says "Wait a minute, I'm not sure... I think I've just seen [4] [5]."
  when bit 3 of ds:0 is set (condition 695). Otherwise it says "It looks
  like [4], there [5]." (condition 696).
- **The CD** has two sides: below 0x60 "on the left" (0xce), else "on the
  right" (0xd0), with ds:e1 = 1. The "Wait a minute" line is the right
  side's (condition 701) and "It looks like" the left side's (702).
- **The menu** is GO TOWARDS THIS PLACE. The CD's (ds:1f92) adds " WHAT ? ".

### Built

- `askHostileZone` (scene.cpp) returns CHANGE DESTINATION or IGNORE
  WARNING. With a companion it shows the cabin, the line and the rows
  (`_cabinWarning`). With nobody aboard it draws the cockpit with the
  warning text. That text had never drawn: the lookup searched for the
  record's leading spaces.
- `flyoverSpeaker` and `flyoverLine` (cockpit.cpp) are shared with
  `showSighting`, which now takes its line from the dialogue with its
  release's sides.
- The speedrun bot still turns back to its starting point. That is the
  CHANGE DESTINATION pick a player would make.
- Check `scripts/check_hostile_zone.sh`: floppy and CD, nobody aboard and
  Gurney aboard, run in real time from `dune_story_setup=hostile-zone[-gurney]`.
  It checks the rows, the greyed " WHAT ? ", the text in the window, the
  companion's line, CHANGE DESTINATION -> Cancel, and IGNORE WARNING ->
  shot down.

## A fort turned sietch moves its people (2026-09-28)

A captured fort becomes a sietch on a new day (floppy `sub_9A58`, 9A6C–9A7E): its type byte becomes `type & 7`, and ds:27 is incremented. It then calls `sub_99F3`, which the engine had skipped.
- **Characters.** The routine walks the 12 character records at ds:FD8. A record whose second word is (0x80, place + 1), from `sub_61D8`, takes the new type byte, and its room becomes 1 or 2.
- **Paul.** If Paul is there, ds:4, ds:0B and ds:8 change the same way.
- **Why it matters.** Presence is a byte-for-byte test against ds:4–7 (`loc_136EE`). Without the fix-up, a character left there with STAY HERE keeps the fort's type byte (0x28), while Paul's position has the sietch's (0x00), so the character is absent. That is why the war council never started for Thufir at place 2 in the full speedrun run: persons in room was 0xb2, without Thufir's bit.
- **The troops.** The routine's troop callback (bp 7B77, at 9A4C) also clears flag 0x20 in the troop's word +10h and sets 0x1000 in +12h; the engine had only done the second.

With `battle.cpp`'s conversion completed, `check_speedrun.sh full` passes on floppy with no FORCED step (19 forts, the end on day 58). The CD run still stops at the palace for want of atomics: its atomics troops are captured.

Since then the rules have moved the bot's run again. Measured at commit
4bd0fd6, the full speedrun with seeds 1-6 finishes 5 of 12 runs: CD seeds 4, 5
and 6 and floppy seeds 4 and 5. CD seeds 1, 2 and 3 and floppy seeds 1, 2, 3
and 6 do not, so `check_speedrun.sh full`, which uses seed 1, fails on both
releases. This came with the raid rule (places 44 to 69 are never raided, see
"The raids"): a run parts from the one before at the first raid on such a
place. The failures are in the bot's planning. Floppy seeds 1, 2 and 3 and CD
seeds 2 and 3 lose the army against a strong fort and the Emperor goes unpaid;
CD seed 1 and floppy seed 6 cannot win a raid at the gathering site. A follower
without her travel bits stays behind in the desert too, so before Chani's desert
talk the bot stands one step east of a place's harvesters.

**Speedrun CD campaign, seed 1 (2026-09-29).** It failed at stage 4 with 953 (x 10) men with atomics at locations 2-4: two troops with atomics stood at place 55 in occupation 0x22 (freed after a capture, apologizing: `75af`), and a troop in that state does not march. The end-game rules are not what changed the run: a build with each of them switched back (ds:d5, the lesson's charisma, the ds:c2 reset, the atomics gift, the message senders, the captive's counter, ds:2b) gives the same bot log line for line. The run parts from the Sep 28 pass on day 6 (troop 16's army skill 36, not 35), from changes to the troops and the landing's room rotation roll made before the end-game work (a 01:53 engine without them ends on day 30 with 12 forts). The bot now gives such troops a new job before gathering the atomics troops. A job writes the whole occupation byte (`6aea`), which frees them, as CHANGE TROOP OCCUPATION does for a player. The run then ends on day 43 with 14 forts.

## Map and globe

`MAP.HSQ` is a 50681-byte picture whose low nibbles are the terrain and whose
bits 4-5 flag spice fields; the flat map draws it in 4-pixel bands over 36
rows with `TABLAT.BIN`'s per-row offsets and lengths and a 16.16 rotation,
interpolating vertically with error accumulators (dune-rust
`map_renderer.rs`, `tablat.rs`; `map.cpp` is a port). Colours are
`(b >> 4 & 0xf) + 0x10` under ONMAP.HSQ's palette. Places project as in
`sub_1B647`: `x = cx + ((Δlongitude · 2 · rowLength) >> 16)`,
`y = (latitude - viewLatitude) + cy`, four times larger on the globe (centre
160, 76). ONMAP frames 122-127 are the sietch, Atreides palace, village,
fortress, Harkonnen palace and far-sietch icons, 58-70 the green troop
ornithopters, 141 the 170x108 blue frame; the panel's arrows are ICONES 37-41
and 49-53. The DUNE MAP title popup (`map_show_rallied_troops_popup`,
seg000:5bb0) is the panel record ds:194a, (10,10)-(190,64) filled 0xfb in a
one-pixel 0xf5 frame, with phrase 0xe2 at the corner + (10, 8), 10-pixel
lines, centred by its own spaces; the rallied-troop count ds:28 overwrites
the phrase's first number as a three-character right-aligned field
(seg000:d03c, e2e3, capped 999). It shows when the map opens from the room
(not on the GIVE ORDERS detour, which bumps map_view_reentry_count), and
either mouse button or 1000 timer ticks (5 s, seg000:5c03) take it away.
The map menu (`map_setup_main_menu` seg000:878c, record ds:20f2) is EXIT
MAPS; GIVE ORDERS TO TROOP while the contact range ds:1176 is under 2
(greyed without a troop where Paul stands), else CONTACT FREMEN TROOPS
(greyed without rallied troops); SEE SPICE DENSITY (greyed before phase 5);
TAKE AN ORNITHOPTER (greyed without one parked here); FIND PROSPECTORS (only
from phase 5). The left panel on the flat map is ICONES 6 (the eye frame
around a transparent oval) with ICONES 0x0d, the planet, at (22,161): the
frieze record ds:1ae6 with the map variant ds:1c66
(`ui_set_and_draw_frieze_sides_map`, seg000:d792). The globe is `drawDuneGlobe` over the
FRESK frame, with the game menu in the command box: EXIT GLOBE, SEE RESULTS
(STANDARD VISION while the results are up: the menu push, floppy CS:B840 /
CD seg000:b941, patches row 2 from the results flag), SAVE GAME, LOAD GAME,
OPTIONS & QUIT GAME. Hot zones
from the CD executable at 0x111A0: the book (24, 155)-(69, 176), the five
command rows 92..228 x 159 + 8 i, Paul's head on the box's top edge.

**The flat map's frame.** Floppy CS:6907-692a (CD 5b69-5b8c) draws four
outlines round the map's rectangle ds:423f = (4,4)-(316,148), from the inside
out: colour 0xfc next to the map, then 0xfa, 0xf8 and 0xf6, the outermost.
The engine drew them the other way round on the DOS releases until
2026-12-24; the flight's minimap already had them right. The Amiga and the
Sega CD keep the frame they had. Run: `scripts/check_map_place_panel.py`
(floppy and CD).

**Paul on the flat map.** Paul's position (floppy CS:42d8, CD 407e) is ds:4
and ds:6, in the open desert and in flight, or the place's (ds:114e) while
the byte of ds:6 is 0x80. The map opens and its centre button lands round it
(CS:68fb, into ds:2144/2146), and after the places and before the troops
CS:70b4-70d8 (CD 6314-6338) draws "you are here": ICONES 0x4c at (x - 13,
y - its height, 10), if (x, y) lies in the map's window, clipped to the
window. The height is subtracted from the low byte of y alone (70d0), so a
point in the top nine rows draws nothing (read, not run). The density window
uses the same routine (6309). The engine drew no sign on the flat map, and
opened the map outdoors round the place last left. DOS releases only; while
the engine's CD flight keeps the flat map up, the flight's own mark stands
for Paul. Run: `scripts/check_map_place_panel.py` (palace, sietch, desert and
the window's edges).

**Far sietches.** The routine that draws the places of the map and of its
small windows (floppy CS:6bb5-6bcb, CD 5e15-5e2b) gives a sietch (type below
0x20) the frame five further on, ONMAP 127 on the map and ICONES 0x3f in a
window, when its distance from Paul is greater than the contact range (floppy
ds:1174, CD ds:1176); at the range itself it is near. The distance (89a0, CD
7c8f) is max(|longitude difference| / ds:43C7 of Paul's latitude, |rows|),
from the position of CS:42d8, so from where he stands in the desert. The
engine drew every sietch near on the map, and in the windows marked a sietch
at the range itself far, from the last place and with a distance that could
be one cell larger (the palace and the sietch beside it: 19 for 18). DOS
releases only.
Run: `scripts/check_map_place_panel.py`.

The original holds the map view's centre row within 75 rows of the equator
(floppy CS:b5c0-b5f2); see "Small things of the flat map" (2026-12-25).

**SEE RESULTS: the globe's colours (built 2026-09-29).** Research, addresses
and captures: `notes/globe-results.md`. The VGA driver draws each globe pixel
from the live map cell through one of two paths, chosen by the results flag
(floppy ds:FEF2, CD ds:DD02; `vga_globe_init` patches NOP NOP or a jump at
DUNEVGA 1D24 / DNVGA 1E4A). SEE RESULTS (DUNEVGA 1DA3, DNVGA 1EC9): stage 0
`0x10 + t`, stage 0x10/0x20 (Atreides) `0x20 + t` (FRESK's reds), stage 0x30
(Harkonnen) `0x30 + t` (the blues); no place, owner or troop is read.
STANDARD VISION (DUNEVGA 1D26, DNVGA 1E4C): `0x10 + t`, but sprouting sand
(stage 0x10, t < 8) 12 higher, on FRESK's greens 0x20-0x23. The engine:
`globeCellColour` (scene.cpp). The colours change after the panels slide open
and before they slide shut. Orientation (map.cpp): the globe seeds from the
flat view's centre when it opens from the flat map's planet (ds:2144/2146),
else from Paul's place, phase = 398 * longitude >> 16, tilt = latitude with at
least +-32 (CS:B974); LOAD GAME from the globe opens SEE RESULTS and centres
on Paul with the tilt only within +-98 (`centreOnPlayer`, CD seg000:ba9e;
also the centre arrow); the arrows step 0x20 phases and 8 tilt rows (right
and up add); the globe creeps one phase a pass, about every 520 ms, in real
play only (never in dump or harness runs, whose pictures must not depend on
time). The results screen's charisma is half the byte (CS:BD0B `shr ax,1`).
Checked pixel for pixel against the original at three story stages and with
greening (`scripts/check_globe_results.sh`, `scripts/globe_ref.py`).

**The SEE RESULTS page and the globe's panel (2026-12-24).**

- On the globe the compass box holds ICONES 41 (the yellow square) at
  (266,171), the planet at the left has the turning arrows 49-52 and the
  centre button 53, and there are no companion boxes (element records floppy
  ds:2458, CD ds:1dc6).
- The side panels (FRESK 0 and 1) rest 96 pixels out, at x -96 and 310,
  so a strip of each stays on screen (floppy CS:b77d in steps of 16, CD b87e).
- Page: floppy CS:bcba-be24, CD bdbb-bed6. The day, ((time + 3) >> 4) + 1
  (floppy 1e19, CD 1ad1), and CHARISMA are in the large font, with the numbers
  padded to three places; the rest is small. FRESK 3 and 4 are the house
  emblems at (11,124) and (11,136). Text records floppy ds:299e/29b0, CD
  2482/2494. The house is HARKONNEN in the floppy's strings, HARKONNENS in the
  CD's. Atreides ink is 0x26 on the floppy and 0x25 on the CD, the captions
  0x07 and 0xfb.
- **The titles are the chosen language's words.** COMMAND strings, counted
  from 1: floppy 0xb6 ("  2nd day on DUNE") and 0xb7 ("CHARISMA = 129"),
  CD 0xc2 and 0xc3 (floppy bcf9-bd13, CD bdfa-be11). dde7 writes the number
  over the first one in the text: three characters that end where it ends,
  blanks for leading zeros, at most 999. The two characters after the day
  come from a table of eight bytes a language (floppy bea6-bee1, ds:2a36; CD
  bfa7-bfe2, ds:251a; the language is ds:f331, CD ds:ceeb, counted from 0):
  the units digit picks the entry, entry 0 from 4 on and in the teens, and in
  French entry 1 ("er") is the first day's alone. The entries: English
  th st nd rd; French "e-grave blank", "er" (floppy byte 0x8a, CD '}'); German
  ". "; the CD's fourth bank is English and its last three have glyph 0x14 (a
  raised ring). The printer writes '@' for a byte from 0x80 on (floppy cc29,
  CD d1c5), and the floppy's '@' is a blank, so the French floppy shows
  "2  jour sur DUNE" (read; no French floppy picture to compare with).
- A carriage return in a string starts the next line under its first, 7 rows
  down in the small font (cc35-cc4f): the German captions are two lines.
- Over each gauge is an arrow: small-font glyph 1 up, 2 down, 3 level at
  (x + 4, top - 10). The figures and arrows are saved game data: floppy
  ds:115a the time of the page's last drawing, ds:115c-1167 the six previous
  figures, ds:1168-116d the arrows (each CD address is 2 higher). CS:be25 (CD
  bf26) compares, in the order a4, a2, a8, a6, ac, aa: a changed figure takes
  up or down; an unchanged one takes level only when ds:115a is not the
  current time & 0xfff0. It runs when the page is drawn (floppy bdd6-bde2,
  which first stores that time, so unchanged figures keep their arrows) and
  at the new day (floppy 1fe6, CD 1ca3).
- Before that comparison, CS:bf2d (CD c02e) takes the percentages (bee2, each
  rounded, the Atreides' plus 1), raises ds:a6 to today's production so far
  and counts the men of each side from the troop records (captured troops for
  neither) into ds:aa and ds:ac.
- Engine: `World::updateResultTrends`, `GameScreen::drawResults`,
  `MapScreen::drawPanelExtras`; DOS releases only (the Amiga keeps its page).
  Run: globe-results-ch14, -ch20, -shipped-s2 and explore against the floppy
  captures (0.00 % of the view differs outside the planet), and
  `scripts/check_results_page.py` on floppy and CD. The CD page was compared
  with no capture; its addresses and colours are read from the code. The
  check also opens the page and the map in every language (three floppy,
  seven CD) and compares the text in the engine's log with the strings of the
  data.
- **The map's own words** are COMMAND strings too, counted from 1, floppy and
  CD: the density window's captions 0x5b and 0x5e, CD 0x65 and 0x68, drawn at
  the box's x + 6 with their own two blanks (63f0-6444, CD 563e-568f);
  "no troops" 0x5c, CD 0x66 (64cd-64d8, CD 571a-5725); "none" 0x5f, CD 0x69
  (8b72, CD 7e61); the troop popup's string (below).

**Open:** what gfx vtable function 9 does for the frieze flag 0x40 (the
recording rules out a black fill); FIND PROSPECTORS (seg000:5b1e).

**The place panel on the flat map (2026-12-24).**

- Click: floppy CS:6a55-6a68. A place within 20 pixels opens its panel; a
  second click on the same place, or a click elsewhere, closes it. SEE SPICE
  DENSITY closes it and the troop box before it opens its window (floppy
  61ca, CD 5419-541c; read).
- Menu (floppy 6d50-6dab, CD 5fb0-600b): none for Paul's own place outdoors
  of the desert, except the panel. Otherwise, out of the desert, GO THERE
  FLYING AN ORNI and Cancel from room 1 or 2 or a place of type below 0x20,
  greyed without a free ornithopter; in the desert (ds:8 = 0xff) GO THERE
  RIDING A WORM and Cancel once ds:0a has bit 0x40. The menu takes the map
  menu's place.
- Box: 106 wide; 88, 60 or 30 high (table floppy ds:11dd, CD 11d0). x =
  marker + 15, less 130 from 210 on; y = marker - height/2 within [4, 148 -
  height]. Fill 0x10, frame 0x0a on the floppy and 0xf8 on the CD
  (bytes 8 and 9 of the box record, floppy ds:1691, CD 1668).
  Colour 16 is black on the floppy and dark brown (6-bit 14,8,8) on the CD: no
  palette of the map carries entries 16-19; they are what the CD's first
  video, VIRGIN.HNM, loaded (its chunk for colours 1-32: (14,8,8), (11,8,9),
  (6,3,3), (51,38,37)), in all the DAC dumps (`.pal`) of the CD runs but two
  of a long flight. Those runs skipped the intro; what a CD player who watches
  it all has there was not captured (read: CRYO.HNM and TITLE.HNM write
  colour 16 too). The engine sets the four with the map's palette
  (`MapScreen::applyPalette`, DOS CD only; black there until 2026-12-25).
- Class (floppy 6ff2, CD 6252): 1 (60 high) for a place in battle (status
  bit 1, or a Harkonnen fort with attacking Fremen); else 2 (30) for a
  Harkonnen fort, a sietch or village not visited and the palaces; else a
  sietch or a taken fort 0 (88), a village 1.
- Lines: the kind at (12,4) and the name at (4,13), with a space before the
  last names below 3, "(Atreides)" and "(Harkonnen)" (floppy 7050-705a, CD
  62b0-62ba). Class 0 with ds:0a bit 0x20: "water:" in the small font, then
  the place's byte 0x1b as drops (ONMAP 0x75) or, without status bit 0x20,
  "No wind-trap". Then "Equipment:" and "none", or one column a kind (ONMAP
  0x63, 0x68, 0x71, 0x72, 0x73, 0x74, 0x77) with a piece per unit, closed up
  to fit. In a battle, "Battle:" and the gauge ONMAP 0x8e + (balance + 15) / 32
  at (51,31), the balance from floppy 6e98-6ee3
  (`World::battleGauge`, see "The battle gauge").
- Place markers sit where troop icons do (CS:7069 -> b544), not on their map
  cell: the engine had drawn them a pixel left and two low.
- Engine: `MapScreen::drawPlacePanel`, `GameScreen::drawMapScreen` (DOS only).
  Run: `scripts/check_map_place_panel.py` (floppy and CD); map-popup against
  the floppy captures, where the panel matches pixel for pixel. The water,
  equipment columns and battle gauge are read, not compared with a capture;
  the CD panel is read, not compared.

## MODIFY EQUIPMENT and ESPIONAGE on the map (2026-12-24)

Floppy addresses, CD in brackets. Run with `scripts/check_troop_orders.py`
(floppy, CD) and against the floppy chapter 9 captures; the CD was run, not
compared with a picture.

- **The kit in a report.** A dialogue line's event 7 (`a9bd`, byte 42fc =
  0x80) makes the popup draw what the troop carries (`8951`, `8b2f` [7e1e]):
  one column a kind from the popup's x + 0x80, y + 0x2d, ONMAP sprites of
  ds:1958, or "none".
- **Opening** (`89cc`-`89ff`). Unless the report shows, up to three contact
  lines are said to reach it. A troop whose conditions give another report
  keeps that line, and the boxes go over it.
- **The boxes** (`8aea`, `8a1d` [7dd9, 7d0c]). The popup is ds:1912
  (5,5)-(232,72). The troop's box is (130,48)-(232,72), fill 0xfb, frame
  0xf5. The place's box is (53,73)-(232,113), fill 0x1e, frame 0x19, with
  "Sietch: (unused eqp.)" and the free stock from x 133; under a popup at
  the bottom of the screen it stands above it. With nothing free the box says
  "none" 5 rows lower than the columns start, and the title stands 5 rows
  lower too: `8b4e` adds 5 to bx for that line (`8b69` [7e58]) and bx is not
  put back before the title is drawn (`8a5c`-`8a6a` [7d4b-7d59]). A click on a column of the
  place's box takes the thing if the troop lacks it, one in the troop's box
  leaves it (`8ba8`-`8bef`; the columns' x ranges are ds:47a7 and ds:47c3).
- **Done** (`8a92`-`8ad0` [7dbd]): ds:3d = what was added, ds:3e = what was
  removed, ds:3f = 0x40 for an orni taken where Paul is, then the chief's
  line with ds:23 = 0x0c. ds:3d-3f are written only here, so a later answer
  can still thank Paul for the orni (read; seen in the engine's CD run).
- **ESPIONAGE** (`77df`-`7802` [6a45-6a68]) asks the chief twice. First the
  job class | 1 through the usual order `7823` [6a89], with the answer
  ds:23 = 0x0a; a refusal takes the job back but does not stop the rest. Then
  bit 0x40 of the troop's byte 0x10 is cleared and `8fd6` [82da], MOVE TROOP's
  end, asks about the march to the fort in ds:e4: the chief answers with
  ds:23 = 0x0b (0x10 if the troop stands there), staged with the fort as the
  troop's place. A refusal there gives the troop the plain job of its class
  (`785f` [6ac5]: job & 0xfc) and the popup stays; an acceptance shuts the
  popup (`946a` [8770]) and marches (`91a2` [84a6]). He refuses the march with
  a spying troop already on its way there (condition 661, CD 665: ds:2f = 5,
  ds:85 > 0, ds:51 bit 0x80) among others (too many troops, the CD's "final
  attack is imminent"). The CD has no line for the first answer of a spying
  job ("OK!" there needs ds:2f != 5), so its popup keeps the text it shows.
  `World::startEspionage` still serves the automated players and the talk of
  the last chapters. Run: `scripts/check_troop_orders.py`, floppy and CD, one
  case whose second answer accepts and one whose second answer refuses.
- **ATTACK** (`77c9` [6a2f]) is the one row of a spying troop's menu (floppy
  ds:2800, CD ds:219a; job 5) and is never greyed. It takes the class of the
  troop's job and adds 2 ((occupation & 0x0c) | 2, so 6) and ends in the usual
  job order `7823` [6a89] for this one troop: the job is set, the chief
  answers with ds:23 = 0x0a and may refuse, an accepted order takes the
  harvester (the army class), and only the sub-menu closes (`cd2b` [d2e2]):
  the popup stays. The other troops of the place keep their jobs. An earlier
  note here took `7805` [6a6b] ("ATTACK closes it too") for this row; no menu
  and no caller leads to that routine. The DOS releases now list ATTACK as a
  job row; the Amiga and the Sega CD keep theirs, which orders every hired
  troop of the place to attack. Run: `scripts/check_troop_orders.py`, floppy
  and CD (the chief's answer in the log, the job 6 and the second troop's
  job in the save).
- **A refused order** (`7823`-`784f` [6a89-6ab5], the job rows, ESPIONAGE's
  first answer and the equipment search). When the chief's line refuses, the
  original puts back the word at byte 0x12 of the troop's record as it was
  before the order and calls `7865` [6acb] with the old occupation byte. That
  takes the job again: the quarrel bits 0x30 of byte 0x12 go, the job's class
  bit is set, bit 0x100 of word 0x10 and the stopped bit follow the job's
  viability test (`79af`, `7950`), and the clocks restart (word 0x0a = now,
  0x0c and 0x0e = 0). The harvester is not touched; it goes only with an
  accepted army or ecology job (`7852`-`7859`). The engine put the whole
  record back; the DOS releases now do the above (`World::takeOrderBack`),
  the Amiga and the Sega CD still restore the record. Run:
  `scripts/check_troop_orders.py`, floppy and CD (a repairing troop that
  refuses SPECIALIZE IN ARMY, and the same troop without the damage).

## Save files

The original's four logs are `DUNE21S<n>.SAV` (floppy) and `DUNE37S<n>.SAV`
(CD): a header of game time (u16), RLE marker word (low byte 0xF7) and length
- 2, then RLE with `marker, count, value` runs (verified on the five floppy
saves shipped with the data; dune-rust `crates/savegame`). The body is the map
picture's flag bits four to a byte (0x317F bytes), 0xC6 (floppy) or 0xA2 (CD)
bytes of the executable's own variables, DIALOGUE.HSQ with its said flags and
the data segment (4718 / 4705 bytes): 22051 bytes on the floppy. `saves.cpp`
writes and reads the same layout into ScummVM's save directory (and reads DOS
saves left in the game folder), so logs stay exchangeable with the DOS game.
The engine's own block is kept from the last load and otherwise zero. On the
DOS releases it holds the book's journal (cs:aa), read and written in the
original's order; the Amiga and Sega CD rebuild theirs from the said flags on
load (by character, not in the order heard). On the floppy COMMAND 259-264 are the log rows ("Log 1: DAY  0 / 12.00
a.m."), SAVE SUCCESSFUL and SAVE ERROR, 172-175 and 254-258 the exit and
music options; the CD numbers them 271-276, 184-187 and 266-270 (with
SHUFFLE), has no "OPTIONS & QUIT GAME" (its entry 181 is a placeholder) and
says "NO I WISH TO CONTINUE". Rows are looked up by text, never by number.

**Decision:** the clock is read as 24 units a day starting at midnight for the
day counter and the log rows; the original's reading of the time word
(`sub_138B4`'s callers) is not decoded, so this is a placeholder.

### A save made in the open desert (2026-12-24)

- **The original's data** (read from the floppy's code; seen in the data
  segment of the chapter-11 log, which the original wrote in the desert).
  Outdoors ds:4 is the longitude, ds:6's low byte the latitude row and its
  high byte 1/256 of a row, ds:8 and ds:9 0xff, ds:0b the longitude's low byte
  and ds:114e 0; walking out is CS:422c-42c1, and every record with flag 0x40
  moves with Paul (CS:431d-432e). In a place ds:6's low byte is 0x80 (the test
  at CS:31b2 and 42e0), ds:9 the place's number + 1, and ds:1150 keeps the
  place Paul is at or last left (CS:4282; not touched on walking out).
- **No ornithopter outdoors.** A flight to a desert point never lands (CS:51c7)
  and the files have no field for one, so the desert after a load is the walk:
  the compass steps, no TAKE AN ORNITHOPTER (the capture ch12-00-room).
- **The map and the book** leave Paul where he is; EXIT MAPS draws the desert
  again (ch12-00-room, after the globe's load).
- **Engine.** In memory the engine keeps the words of the place last left while
  Paul is outdoors. A DOS save writes the original's words from that
  (`SaveGame::writeDosPosition`, and ds:1150 in every DOS save), a DOS load
  turns them back (`GameScreen::restoreSavedDesert`), and EXIT MAPS and the
  closing book draw the desert instead of the place. Before, the original's log
  loaded to a black view, the engine's own put Paul in front of the last place,
  and EXIT MAPS or the book outdoors did the same. Earlier engine logs made
  outdoors keep ds:6's low byte 0x80 and still load in front of the place. The
  steps walked (ds:4291, outside the saved data) start again from 0. A desert
  reached by worm ride, where the engine offers TAKE AN ORNITHOPTER, loads as a
  walk. The Amiga and the Sega CD are unchanged.
- **Checked** with `scripts/check_desert_save.py` on the floppy and the CD
  (engine-made logs, with one constructed palace-front state) and with the
  chapter-11 log: loaded and saved again, its data segment differs in two
  words, by the original's own rule. Loading opens the results page, and
  drawing it raises ds:a6 to today's production so far (stock ds:a0 + spent
  today ds:1170 - yesterday's stock ds:116e, floppy bf2d-bf45) when that is at
  least ds:a6, and keeps the figure in ds:1162 (be25): 12 becomes 13 in this
  log. The original was not run with a log the engine wrote.
- **Not built:** the original's compass shows a red centre in the desert which
  the engine does not (chapter 12, c12-41-back; the harvester in that picture
  is drawn, "Harvesters in the desert").

## Game behaviour notes (from the community)

From xcomcmdr's r/dune post and its comments (OpenRakis maintainer), to guide
the game-logic work:

- Three assembly routines serve as pseudo-random generators. Randomised: where
  characters stand in a room, part of each battle's outcome (with Fremen morale,
  expertise, numbers and equipment against the Harkonnens), worm attacks and
  their outcome, saboteur attacks, the pattern of green lights when watching a
  battle (animation data in `BAGDAD.HSQ`), how much spice the Emperor demands
  and how long between demands.
- The Amiga release was recently disassembled; its file structures and content
  are very close or identical to the PC floppy release, and its clean 68000 code
  decompiles well in Ghidra. The save-game format (troops, locations, sietches,
  game state) was worked out that way. This makes the Amiga a realistic port
  target and its code a good aid for the DOS logic.

## Other releases

**Amiga** — decoded; see "Amiga release" below.

**Sega Mega CD** — supported as a separate release: see the next section.

**One build for all four (2026-09-28).** The Amiga and Sega CD work (done on
a branch on 2026-09-25) is merged into the current engine: the same desktop
and iOS build detects the DOS floppy, the DOS CD, the Amiga and the Sega CD.
Only the platform hooks were carried over; the game logic is the current
one. Since the branch, the shared code gained screens the Amiga had never
seen: the desert walk, the cockpit and the cabin now draw the Amiga's sky
gradient over its sand (`amigaDesertView`, DUNES3 is not ported), and the
globe's ownership colours (SEE RESULTS) are DOS palette ramps, so the Amiga
globe keeps its ONMAP terrain colours there. The flat map's latitude fix
(terrain 18 rows north of the places) applies to the Amiga and the Sega CD
too, and a click on Paul's head is inert on every release (the globe opens
from the box's edge under it). `scripts/check_other_releases.sh` runs the
Amiga and Sega CD scenarios (`tests/regression/other-releases.json`) and
skips a release whose data is missing.

## Sega CD / Mega CD release

*Dune* on the Sega CD (Cryo / Virgin, USA T-70065 built 1994-08-30, Europe
1994-04). No public reverse engineering of this release was found (OpenRakis,
the dune2k forum, Sega Retro and romhacking.net searched on 2026-09-25), so
everything here was worked out from the disc. The research tools are in
`Cryogenic/scripts/`: `segacd_iso.py` (disc reader and extractor),
`m68k_dis.py` (capstone 68000 disassembler), `segacd_img.py` (tile screens),
`segacd_sprites.py` (sprite banks), `segacd_ds_align.py` and
`segacd_ds_convert.py` (the data-segment conversion). Sub-CPU addresses below
are in the game program (file 0, loaded at 0x7000).

### Disc and storage

**Tracks** — verified. Track 1 is MODE1/2352 data (541,369,248 bytes in the
Redump rip); track 2 is a 6-second audio track. All game data, speech
included, is on track 1: the game does not stream CD audio for music or
speech.

**ISO 9660** — verified. Four files: `ABS.TXT`, `BIB.TXT`, `CPY.TXT`
(Sega's sample-disc placeholders) and `DUNE.DAT`, 471,040,000 bytes (230,000
sectors) from disc sector 21.

**Boot area** — verified. Sector 0: `SEGADISCSYSTEM`, the IP at 0x200 (0x600
bytes) and the SP at 0x800 (0x2800 bytes, `MAIN DUNESP`, loaded at sub-CPU
0x6000). The SP's init (0x6cd0) writes index entry 0 = (sector 0, 0x1ec44
bytes), loads file 0 to 0x7000 (PRG-RAM) and file 1 to 0xc0000 (word RAM),
and jumps to 0xa69e.

**Index** — verified. `DUNE.DAT` has no header and no names. The index is
part of file 0: 0x202d2-0x25444 (file offset 0x192d2), 3,475 entries of six
bytes, big-endian, a 24-bit sector relative to `DUNE.DAT` and a 24-bit byte
size. The SP's reader (0x6032) multiplies the file number by 6 and adds 0x15,
the sector where `DUNE.DAT` starts. Files start on sector boundaries, back to
back without gaps.

**The European disc** — verified for storage only. Same size and file count,
but another program: file 0 is 0x1ecc6 bytes, the index at 0x20354-0x254c6,
and file 0 differs from offset 0xdf0 on. The engine reads the layout from the
SP's code when it has the track image (`clr.w (a0)+` / `move.l #size0,(a0)`;
`lea index.l,a0` followed by the multiply by 6; `move.l #end,$c(a6)`) and
otherwise tries the known revisions, keeping the one whose index tiles
`DUNE.DAT`. Everything else below was checked on the USA disc only.

**No compression** — verified. No file has an HSQ header; the text, map and
table files are byte-identical to the PC's unpacked ones.

### What the files are

"Verified" rows were decoded; the others are guesses from headers and sizes.

| Files | What | Confidence |
| --- | --- | --- |
| 0 | the game program (sub CPU): code, the PC-style data segment at 0x90c8, the index | verified |
| 1 | the main-CPU program (17 KB): copies itself to 0xff0000; a VDP and input driver | verified (loader), guessed (role) |
| 2 | `TABLAT.BIN` | verified (identical) |
| 3, 1857 | `MAP.HSQ`, `MAP2.HSQ` (unpacked) | verified (identical) |
| 7 | `CONDIT.HSQ` with one condition added | verified |
| 8 | `DIALOGUE.HSQ`, 291 bytes changed near its end | verified |
| 9, 10 | `DNCHAR.BIN`, `DNCHAR2.BIN` (the font) | verified (identical) |
| 12-17 | `COMMAND1`-`6`: English, French, German, English, Italian, Spanish | verified |
| 18-29 | `PHRASE11`-`62`, same languages, two parts each | verified |
| 1859 | `GLOBDATA.HSQ` | verified (identical) |
| 11, 43 | language screens (three planes: the choice, then each flag alone) | verified |
| 30 | a dialogue frame (text box and portrait frame) | verified |
| 38, 44-61, 1613-1615, 1627-1677 | desert views, the planet, intro backdrops | verified (drawn) |
| 1678-1743 | room screens (see Rooms) | verified |
| 1744-1809 | their second layers (room screen + 66) | verified |
| 1728 | the title logo, revealed over 27 planes | verified (drawn) |
| 1853 | blue text-box frames and a sand pattern | verified (drawn) |
| 1854 | the Atreides / Harkonnen balance panels | verified (drawn) |
| 1910 | the ending: Jessica and Paul; "THE END" | verified (drawn) |
| 1911-1925 | the end credits' cards | verified (drawn) |
| 1782-1850 | talking portraits: Leto, Paul, Jessica, Stilgar, Kynes, Chani, Harah, the Harkonnens, Fremen chiefs and troops | verified (frames drawn) |
| 1716-1718 | full-body figures that stand in rooms, at several depth scales | verified (frames drawn) |
| 1616 | the ornithopter and its dust | verified (frames drawn) |
| 1620, 1719, 1724, 1738, 1743, 1852, 1855 | small sprite sets: map icons, buttons, labels | verified (parsed) |
| 1860-1908, 1928 | bitmap sets of 60 x 60 pictures (see Bitmap sets); 1928 holds the map dialogue's portraits (Harkonnen captain, Stilgar, Feyd-Rautha, the Baron, the Emperor); the others probably the globe's frames | verified (1928 drawn), guessed (globe) |
| 1735, 1856, 1858 | bitmap sets: 1858 the map screen's items (ornithopter, troop icons, the 168 x 104 viewport frame, the gauntlet pointer, worm frames) | verified (drawn) |
| 1929 | a byte-coded script (0xf7 opcodes), loaded into RAM with the data files | guessed |
| 62-70 | 30 frames of 39 tiles each, an animation (five files identical) | guessed |
| 39 and 3,077 others | `Megative Voice File` headers: speech and sound samples | guessed |
| 31-37, 40-42, 71, 72, 1607-1612, 1926, 1927, 3465-3474 | large streams (0.2 to 12 MB), most starting with CRAM words: video | guessed |

The program loads files through a few routines, which sorts them by kind:
0x1c66e takes full screens (30, 38, 44, 47, 1615, 1647, 1677, 1687, 1728,
1734, 1737, 1742, 1853, 1854, 1910, 1911, 1925); 0x1f27a the big streams (31,
33, 37, 41, 42, 1608, 1927); 0x1dcd0 sounds; 0x1c3ba sprite sets; 0x6806 reads
data files into RAM (2-8, 1859, 1929).

### Tile screens

**Format** — verified on all 175 files that have it (`segacd_gfx.cpp`).
Big-endian:

| Offset | Content |
| --- | --- |
| +0 | word: offset T of the tile block |
| +2 | 64 words: CRAM, four lines of 16 colours, `0000 BBB0 GGG0 RRR0` |
| +0x82 | word L: length of the plane list that starts here (2, 4, 6 for 1, 2, 3 planes; 54 in the title logo) |
| +0x84 | (when L is above 2) each further plane's offset from 0x82 |
| plane | byte width, byte height (in tiles), then width x height VDP name-table words |
| +T | word: tile count, then 32 bytes per 8 x 8 tile, 4 bits per pixel, high nibble first |

Name-table words are the VDP's: priority 0x8000, palette line 0x6000,
vertical flip 0x1000, horizontal flip 0x0800, tile 0x07ff. Colour 0 of each
line is transparent; the backdrop is colour 0 of line 0. Rooms are 40 x 21
tiles (320 x 168), full screens 40 x 25. The file size always equals
T + 2 + 32 x count, the check the engine uses.

**Colours** — measured. The engine scales the 3-bit levels linearly
(level x 255 / 7). The VDP's real output is not linear; if pictures look dark
on the device, this is the place to change.

### Rooms

**Room tables** — verified. The Sega CD keeps the PC's room tables: per place
type, 5-byte records of a room code and four exits, with the same exit
numbers, the same 252-254 "leave" values and the same bit 7 for doors the
story opens. The pointer table (0x8394, 0x34 entries of 32-bit addresses) and
the tables (0x8230-0x8393) sit in the program's constants, except the
palace's, which is in the data segment as on the PC.

**The room code is a screen number** — verified. The interior routine
(0x10204) draws screen 1678 + code (`addi.w #$68e`) and places characters from
a marker table at 0x39b08. Screens from 1678 on get a second layer 66 files
later (0x1016c, `addi.w #$42`); earlier ones get 1614. Palace codes 0x00-0x0c
are screens 1678-1690 (the throne room is code 0), the sietch rock 0x0d is
1691 and the caves 0x0e-0x19 are 1692-1703; villages use 0x1b-0x20,
fortresses 0x21-0x23, the Harkonnen palace 0x24 and 0x25 (the Emperor's
court, with the Baron, Feyd-Rautha and the Emperor drawn into the picture).

**Exteriors** — verified from the code, not implemented. The routine at
0xfd9c picks the outdoor screen: a sietch's own view 1627 + n (n from the
location), and for the open desert 1632 + hash mod 19, or 1667 + hash mod 10
once the place is green, with hash = ((ds:6 << 8) xor ds:4) + 1.

### Sprite banks

**Format** — verified for the frame layout (`segacd_sprites.py`); the
portraits' second tile block is not decoded.

| Offset | Content |
| --- | --- |
| +0 | word: offset T of the tile block |
| +2 | word: offset F of the frame table |
| +4 | (banks with a palette) word 1, two unknown words, 15 CRAM colours (colour 0 transparent), 0xffff |
| F | words: frame offsets relative to F (the first gives the count) |
| frame | one word: the frame's size, (width - 1) << 8 or (height - 1), measured on the pieces; then 4-byte pieces: x in pixels; y in tiles in the high nibble and the VDP sprite size, (width - 1) << 2 or (height - 1), in the low one; the VDP attribute word |
| +T | word: tile count, then the tiles; a piece's tiles are column-major, as the VDP's sprites |

Palette-less banks (1719, 1724, 1738, 1743, 1852) parse to their exact size.
The portrait banks have about 7 KB after the counted tiles: more tiles
(the eye and mouth frames of the talking animation, loaded per frame).
Frames carry no position, so where the head, eyes and mouth sit on the body
comes from elsewhere (the program's tables, not found yet).

### Bitmap sets

**Format** — verified on 1928 (`segacd_bitmaps.py`). Word 0 is the offset
(2) of a table of words; the first entry also gives the table's length.
Each entry, relative to the table, points to a bitmap: word width, word
height, then the pixels, 4 bits each, high nibble first, in columns one byte
(two pixels) wide: byte (x / 2) x height + y. That is the Sega CD's word-RAM
"dot image" order, drawn by the graphics ASIC, not the VDP. No palette is
stored with them.

### Panel

**Verified** (found from the code at sub-CPU 0xab56, which loads file 5 to
0x3a844 and then draws file 30; compared with the longplay's frames):

- file 30, a tile screen of 29 x 7 cells, is the panel's right part: the
  command box and the direction pad's frame, drawn from x = 88 on the lower
  56 lines;
- file 5 is a set of tile blocks: word 0 = 2, a table of word offsets
  relative to the table, and per block a byte width, a byte height (tiles)
  and the tiles, **column-major**. Block 0 is the left part (the book, the day
  box, two companion slots; 88 x 56); 1 the map's left part (a globe between
  two figures); 3-5 the open "STORY" book; 7-15 the companions' 16 x 16
  faces; 16, 17 the sun and the moon; 19-34 the direction pad for every exit
  mask (19 + mask: bit 0 up, 1 right, 2 down, 3 left; open exits lavender,
  closed ones blue) with a red centre; 35-47 an incomplete set without it;
  36 and 48 the map's pad; 49 the flight's.
- Geometry (measured on the tiles): pad at (256, 184), 40 x 32; command box
  (96, 176)-(231, 215), five rows of 8 lines; day box (8, 200), 24 x 16;
  face slots (40, 200) and (64, 200).
- Colours: the panel uses VDP palette line 0 and every room screen's CRAM
  line 0 is its place's tint (bronze palace, violet desert); pads and faces
  use line 1 (file 30's). The map's blue tint is taken from file 1853's
  line 0 (a guess that matches the recording).
- The command text is the PC font's small set (`DNCHAR.BIN`, identical on the
  disc): the recording's rows are 8 lines apart in that font. File 1738 is
  a second font (91 glyphs, ASCII 32-122 with e-acute, a-acute, c-cedilla,
  e-grave in the slots of `[ \ ] ^`), 8 x 16 with a vertical gradient; where
  the game uses it is not known yet.
- Which pad has the red centre is guessed: a room with a way out of the
  place (a 252-254 exit); the recording's palace room without one shows
  pad 39. Faces 7-15 are taken as characters 0-8 in DIALOGUE order, also a
  guess from the pictures.

### Dialogue

**Measured** from the longplay (`notes/segacd-gameplay/longplay/`): the
character's portrait fills the left of the view over a close-up backdrop
(the room screen + 66 files, which are exactly these close-ups); the line
is in a box at (160, 16)-(311, 127), black text, justified, on a colour that
depends on the place (palace orange, sietch beige, village blue, fortress
pale, remote messages magenta); the command box shows `>>>> TALK <<<<` over
the verbs (" COME WITH ME ", " WHAT ? ", STOP TALKING). The conversations
themselves are the PC's (DIALOGUE, CONDIT, PHRASE from the disc, driven by
the engine's `Conversation`).

**Portrait banks** — identified by masked template matching of every
bank's frames against the longplay's close-ups
(`scripts/segacd_portrait_match.py`, OpenCV): 1782 Leto, 1783 Jessica, 1784
Thufir, 1786 Gurney, 1789 Chani, 1791 the Baron, 1793 the Emperor, 1794 the
Harkonnen captain, 1795-1800 smugglers, 1806 Stilgar, 1833-1849 Fremen
chiefs' bodies. 1801-1815 are heads (Fremen, chiefs) whose palettes differ
from their banks' CRAM, so they did not match; Duncan, Kynes, Harah and
Feyd-Rautha were not identified. Frames have no position: each portrait is a
rest pose of several frames whose placement was measured
(`scripts/segacd_portrait_pose.py`, table `kPortraits` in `segacd_game.cpp`);
the program's own placement and animation tables are not found yet.

### Map

**Measured.** The Sega CD's map is a zoomed flat map: the same terrain
(`MAP.HSQ`), about twice the PC's scale, in two main sand tones (yellow
231,230,98 and tan 229,197,130) inside a blue frame, with rock, palace and
troop icons (bitmap set 1858), a tooltip box and the map panel (block 1 and
pad 48; rows EXIT MAPS, CONTACT FREMEN TROOPS, SEE SPICE DENSITY, TAKE AN
ORNITHOPTER, FIND PROSPECTORS). The engine renders it with the PC's
`MapRenderer` from the world's live map, zooms twice and thresholds the 16
shades into the Sega CD's tones (the thresholds are guessed); the places are
drawn as placeholder markers. There is no separate globe screen in the
longplay.

**Bitmap sets** in word-RAM order (see below) hold the map's pieces: 1858 the
map items (ornithopter, troop icons, the 168 x 104 viewport frame, the
gauntlet pointer, worm frames), 1928 the map dialogue's 60 x 60 portraits,
1860-1908 probably more of them.

### Data segment

**Where** — verified. The program keeps the PC's data segment at 0x90c8
(file 0 offset 0x20c8), recognisable by its first bytes, the PC's
`00 00 02 00 0a 20 80 01 20 00 00 0a` stored big-endian.

**How it differs** — verified by aligning it with `DNCDPRG.EXE`'s
(`segacd_ds_align.py`: byte agreement allowing for swapped words):

- words are big-endian: the position words (ds:2-7), the locations'
  longitude, latitude and map offset (+2, +4, +6), the troops' +16 and +18,
  the characters' first two words, the name table (ds:11eb) and a few
  variables;
- the 68000 needs words on even addresses, so records of odd length gained a
  pad byte at their end: troops 27 to 28 bytes (68 records), smugglers 17 to 18
  (6 records). Everything after the troop table is 0x44 bytes later;
- after the smugglers the variables were reordered: the PC's pointer at
  0x113f and its word at 0x1156 are gone and a 120-byte table of 0xff was
  added. That part is mapped variable by variable (`segacd_world.cpp`,
  `kRegions`);
- values changed on purpose: Arrakeen starts with one ornithopter
  (location 0, byte 21), two location statuses are 0x80 instead of 0xa0, two
  troop bytes differ, and the characters' +4 word holds an index (0, 6, 12, ...)
  instead of a PC data pointer.

After conversion 78 bytes of 0x0000-0x1260 differ from the PC CD's initial
data, all listed above or PC-only constants the engine does not read
(0x11bd-0x1221, left zero).

**Decision: convert to the PC layout once, at a new game.** The whole engine
(`World`, dialogue conditions, saves) reads the data segment by PC CD
offsets, so rebuilding that layout lets the Sega CD share all of it. Saves
are therefore the engine's PC-format saves, not the Sega CD's backup-RAM ones.

### Text

**Verified.** COMMAND and PHRASE are the PC's format (little-endian offset
tables, strings ended by 0xff, the same inline codes) and mostly
byte-identical to the PC CD's. COMMAND1 differs only in entry 275
(`* NO BACK-UP RAM AVAILABLE *` instead of ` *** SAVE ERROR `). The USA disc
has all six languages; which one the US game uses is not known yet (the
engine uses 1, English). Location names come out as the shared
`World::locationName` gives them (the palace is "Carthag-(Atreides)"): that is
the same on the PC and agrees with dune-rust's and odrade's tables.

### Presentation

**Measured** from the Let's Play part 24 video (`notes/segacd-gameplay/route.md`):
the picture is 320 x 224, the room view the upper 168 lines and the panel the
lower 56. The panel holds the day counter under a sun or moon, two companion
portraits, the command list (white capitals) and a direction pad; its frame is
violet outdoors, bronze in the palace and ivory in battle. Dialogue shows a
full-screen close-up portrait with the line in a box. The map is its own
screen with a globe at the left and a red and yellow pad at the right.

The panel's pieces are in files 5 and 30 (see Panel).

### Decisions

- **Detection**: `DUNE.DAT` (471,040,000 bytes; md5 of the first 5,000 bytes
  per revision) or the Redump-named data track. A raw MODE1/2352 `.bin` and a
  2048-byte `.iso` or `.img` both work: `SegaCdArchive` finds `DUNE.DAT`
  through the image's ISO 9660 directory, so users need not extract anything.
- **One engine**: the release branches once, in `DuneEngine::run()`
  (`platform == kPlatformSegaCD`), into `runSegaCd()`. The shared code gained
  two small hooks: `Resource::setSegaCd()` (the PC names served from the disc)
  and `World::setSegaCdProgram()` (the initial data from the program).
- **Screen size**: 320 x 224, the Sega CD's own, rather than squeezing rooms
  into the PC's 152-line view.

### Open questions and next steps

1. The command verbs in conversations (COME WITH ME, WHAT ?), the panel's
   pressed states and the pointer shapes (file 4, four 32 x 32 pointers).
2. The program's portrait placement and talking-animation tables; the heads
   of banks 1801-1815; Duncan, Kynes, Harah and Feyd-Rautha.
3. The room figures (1716-1718) and the marker table at 0x39b08.
4. The video format of the large streams; the intro and the endings (1910
   holds the ending's stills).
5. The `Megative Voice File` sample format; the music.
6. The map's icons (1858) and menus, the ornithopter flight (the cockpit
   view with the minimap), battles, worms.
7. The exterior selection (0xfd9c) for sietches and the open desert.
8. The endings: the longplay (US, 7 h) shows only the military victory
   (the Emperor, the Baron and Feyd exiled, "Long live the Emperor Paul
   Atreides and Chani his Empress", THE END, credits); the "secret ending"
   clip stops before its ending, so the secret ending is still unseen.

## Platform and workflow decisions

- **ScummVM engine rather than DOSBox or the C# hybrid**: `README_PLAN.MD`. The
  DOSBox variant is parked (the sideloaded app failed with registration error 181).
- **Desktop first**: every change is checked on the SDL build with screenshot
  dumps before a device build, because a device round trip needs the user
  (sideloading, AirDrop of logs).
- **Device facts**: iPhone 14 Pro, iOS 16.4.1. `devicectl` can never pair
  (CoreDevice needs iOS 17). `pymobiledevice3` reads the syslog over USB but
  cannot install an ad-hoc-signed IPA or open the app container (the sideloading
  tool registers the app as a System app). The IPA is served over HTTP with an
  install link; logs come back by AirDrop.
- **Audio on iOS**: ScummVM's iOS backend sets no audio session category, so
  the app runs as SoloAmbient and the phone's ring/silent switch mutes it
  entirely; and a single failed `AudioQueueStart` (seen once in a device log as
  "Error starting the AudioQueue!") marks the mixer not ready for the whole
  session. Either makes music *and* speech vanish with no change in the engine,
  which is what happened on 2026-09-20 while the desktop build, checked by
  capturing its audio output, was fine. **Decision:**
  `scripts/patches/0001-ios7-audio-session-playback.patch` asks for the Playback
  session (heard regardless of the switch, like a media player) and retries the
  queue start; the engine logs the mixer state and ScummVM's volume and mute
  settings at startup so a silent run can be diagnosed from `dune-ios.log`.
- **Log file**: `dune-ios.log` in the save directory is the only window into a
  device run, so every stage writes a line and the file is flushed per line.

## Amiga release

The Amiga release (Cryo/Virgin 1992, three disks, English, executable version
"1.0" by its save name `dune10s0.sav`) is played by converting its data into
the DOS layouts at load time (`amiga.cpp`, `amiga_gfx.cpp`); decoders and game
logic stay shared. Addresses "code 0x...." are offsets in the first hunk of the
68000 executable `dune` (disassembled with capstone,
`notes/amiga-port/tools/dis_game.py`). Evidence tools are in
`notes/amiga-port/tools/`.

**Sources.** The three images `Dune 1 (Cryo + Virgin) A/B/C.adf` (original,
copy-protected) and the TOSEC set in `Dune_Amiga_EN.zip` (cracked disk 1 plus
the same disks 2 and 3). The data files are identical in all of them; the
executables differ only in two bytes of the protection check (file offsets
72813 and 76109, `beq` patched to `bra`).

**Disks** — verified. Disk 1 has a small OFS file system (`dune`, `dir.0`,
`dir.1`, `disk_to_hd`, `tiroir`); disks 2 and 3 have an empty one. The game
data sits in raw sectors. `dir.0` is 103 big-endian records of 14 bytes:
unpacked size, stored size (u32 each), first sector on disk 1, 2 and 3 (u16,
0 = absent). A sector is a 16-bit checksum (sum of the following 255
big-endian words) and 510 data bytes; a file fills consecutive sectors. The
names are not on the disks: they are the tables `disk_fic`, `disk2`, `disk3`
of the installer `disk_to_hd`, which ships with its symbol table
(`read_disk`, `read_secteur_510`, ...). There is no HNM, VOC or HERAD file:
`m1-m3.hsq` are the music, `.sam` files replace `.sal`. **Decision:** the
engine reads loose files as that installer writes them (lower-case names and
`dune`); `scripts/dune_amiga_extract.py` writes the same from the ADFs with
the Python standard library. Detection: `dune` (first 5000 bytes, 137264
bytes) and `dunechar.hsq`.

**Files** — verified. HSQ is the DOS format, with one extension: the third
header byte holds bits 16-19 of the unpacked size (high nibble) and of the
packed size (low nibble), so the music files can exceed 64 KB (`m1.hsq`: 0x21
for 0x244ce and 0x18ae0). `map.hsq`, `map2.hsq`,
`tablat.bin`, `globdata.hsq` are byte-identical to DOS. `command2.hsq`,
`phrase21.hsq`, `phrase22.hsq` are the English text in the DOS layout (the
Amiga numbers English "2"), an earlier wording ("I am the Duke Leto
Atreides, your father.") with some different indices (COMMAND "Paul
Atreides" is 0xfc, CD 0x108). `dialogue.hsq` and `condit.hsq` are the DOS
layout with small content differences. `m1-m3.hsq` unpack to sound banks
(titles WORMSIGN, ECOLOVE, FREMENS; named instruments, wave tables and
samples) for the executable's own Paula replayer, not decoded.

**Sprite sheets** — verified. The DOS structure with big-endian words;
palette blocks hold 12-bit colour words (`0RGB`); the sprite header is
width word, palette offset, height; 4-bit pixels have the left pixel in the
high nibble. The palette offset and the RLE are the DOS ones (blitter at code
0x14b46, RLE unpacking at 0x13d52). Other entries:

- **Pictures**: first word 0, second word a size, then an HSQ body (no
  header) of 30400 bytes: 320x152, five interleaved bitplanes (per row plane
  0 to 4, 40 bytes each). The intro sheets `cryo`, `death`, `sun`,
  `ornycab` have the body without the two words; `mirror.hsq` is only a
  picture. Rooms are these pictures plus sprites: there are no polygons.
- **Palette records** (`sky`, `sunrs`, `attack`, `balcon`): zero, size 0x6c,
  54 colours (see the sky below).
- **Animation blocks**: the DOS layout with big-endian words.
- **Planar sprites** (`back`, `back1`, `credits`, `fresk`, `orny`, `ornytk`,
  `shai`, `shai1`, `shai2`, `stars`, `stars1`, `ver`), drawn by the blitter
  at code 0x15238 when `ds:14a9` is set: a word (bit 15 compressed, width),
  a word (bit 8 colours 16-31, height), four bitplanes one after the other,
  rows of `((width + 31) / 16) * 2` bytes. The compression (code 0x13dd0, two
  jump tables into 127 copies and 128 fills): 0 ends, 1-127 copies `128 - n`
  bytes, 128-255 repeats the next byte `129 - (n & 0x7f)` times. The sheets
  were found by which decoding ends exactly at every sprite's end.

**Decision:** every sheet is converted to the DOS layout on load: colours to
6-bit VGA (`v * 63 / 15`), header and nibbles swapped, planar sprites to
8-bit RLE sprites with palette byte 255. Pictures do not fit the 16-bit
offsets: they become an 8-byte stub (palette byte 253, a 32-bit offset) with
the 8-bit pixels after the sheet; `Sprite::getFrameInfo()` follows the stub.
On the Amiga colour 0 is a real colour, so `setPalette()` applies a (0, 1)
block there.

**Rooms (`.SAM`)** — verified. The `.SAL` stream with big-endian words and
no polygons or lines: marker count, then 5-byte commands (command word,
`y << 8 | x`, palette byte) until FFFF. An interior room's first command draws
the picture at (0, 0). The room byte of the room tables picks the sheet as on
DOS, file `0x13 + slot` (`por prouge comm equi balcon corr siet0 sas dunes2
fort bunk harko serre bota`), except slot 14 = `siet1`-`siet12` by SAL room
and slot 15 = `vilg1`-`vilg6` (code 0x5546); a village's picture follows its
region (code 0x5328, table `f1 f1 f2 f2 f3 f4 f4 f4 f5 f5 f6 f6` by the
place's first name). The room bytes differ from DOS (sietch rooms `e2-ed`
for `72-7d`, village `f1` for `81`, Harkonnen palace `b7/b8` for `95/a8`).

**Palettes, sky, panel** — verified. Five bitplanes; the copper switches to
a second 32-colour palette at line 152 for the panel. The engine keeps view
colours 0-31 and panel colours 32-63 (`icone.hsq` gets 32 added to its
palette offsets). Colour 1 of the exterior pictures is the sky: the copper
list (built at code 0x13782) repaints it every three lines from 26 gradient
entries, the last from line 75 down (`amigaSkyGradient`). A time-of-day
record (code 0x5296): words 0-13 are colours 2-15 (the landscape, kept for
the palace and villages, `ds:1582`), 14-27 colours 33-46 (the panel tint),
28-53 the gradient, bottom band first. The record is
`table[time & 15] + ((time >> 2) & 0x1c)`, table
`08 08 09 09 09 09 09 09 09 09 09 0a 0a 0b 0b 0b` (code 0x5254): sunrise,
day, sunset, night, four records for each day of the week. Colours 47-63 are
fixed interface colours (as POR.HSQ sets them); the shared drawing code's
DOS interface indices 224-255 are filled from the Amiga's
(`amigaMirrorUiColours`). The talk balloon is a plain box in colour 16 with
text in colour 29 (measured on the recording).

**Ornithopter** — verified (code 0x5406, 0x5420). Pad (0x95, 0x39) at a
sietch, (0xb5, 0x49) elsewhere (DOS 0xca); further ornis 50 pixels apart (DOS
70); the cropped wing frames are shifted by the table at code 0x5498.

**Data segment** — verified. It lies in the first hunk from 0x1a900 (the
CD's first bytes, big-endian). The layout is the CD's with the port's rules:
16-bit fields big-endian; pointers into the data segment (dune-chani's
`ofs16`) are 32-bit relocated addresses; records with words padded to an even
size (Troop 27 to 28, Smuggler 17 to 18); RoomPerson's handler is a 16-bit
index. A walk over dune-chani's CD field types predicts every Amiga offset
(two anchors: CD 0x11eb = Amiga 0x12e8, CD 0x1225 = 0x1322) and leaves only
content differences (version 1.0 data, room bytes, COMMAND ids, interface
lists). **Decision:** `amigaInitialDataSegment` converts to the CD layout
(table `amiga_ds_table.h`, generated by `notes/amiga-port/tools/build_conv.py`).
The runtime variables at CD 0x113e-0x11ea take the CD's initial values
(sentinels and pointers the shared logic expects). The world runs with the CD
layout and CD save format, the presentation follows the floppy
(`World::floppy()` is true, `World::amiga()` selects the Amiga details). The
scripted scenes are the CD's bytes, 0xed3 further (found by the map lesson
`0e 10 ff 00 02 03 05 07`).

**Other screens** — measured on the recording unless stated.
- The flat map and the globe: the Amiga's ONMAP keeps its sand ramp at 21-29
  (20 is a dark blue), so terrain value `t` shows as `clip(t + 17, 21, 29)`
  where DOS uses `t + 16` (`terrainColour`); the executable's table is not
  located. The globe wears ONMAP's colours 16-31 inside FRESK's frame
  (FRESK's own 16-31 are other colours).
- The mirror: `mirror.hsq` includes the gilt frame; Paul's portrait is drawn
  at its talking position, clipped to the glass (12, 12)-(306, 138).
- The ending (code 0x239a, 0x23f2, 0x250c): picture 1 is FINAL frame 5 (the
  worm's head) with "THE END" (frame 1) at (0x5a, 0x40); picture 2 is frame
  0 ("with / (in order of Appearance)") at (0x40, 0x34).
- The book: BOOK.HSQ holds an ornament (0), the drop capitals (1-9) and the
  cover (13) and page (14) as pictures.
- The telepathic messages are on black (there is no VIS.HSQ).

**Not ported yet.** The intro (the game starts in the throne room; the
recording also starts there, at the mirror), music and sound (Paula), the
desert landscape of code 0x5094 (a flat sand colour, colour 2 of the
time-of-day record, stands in), the talk background's coarser zoom, the
copy-protection check (not needed).


## Amiga cockpit dashboard and destination controls (2026-09-30)

The Amiga's `ORNYPAN` sheet differs from the DOS sheet. Hunk 0 `5e18`
loads resource `2a`; `5e20-5e22` selects frame 3 through the full-picture
decoder `1a7fc`. That frame is the complete 320 by 152 dashboard, including
its opaque sky and black pixels. Frames 0 and 1 are 16 by 1 palette
placeholders. Drawing those DOS frame indices omitted the dashboard. The
engine now draws frame 3 and retains the frame 2 window overlay, which the
original draws at `5d5e-5d6c` through the icon list at `1bf22`.

Destination hover follows hunk 0 `604a/60ba` (CD `4586/45de`, floppy
`4d9f/4df7`): a visible marker shows its kind and place name, other map
points show DESERT with a compass direction near the principal bearings,
and leaving the window restores the SELECT DESTINATION caption (`6164`).
Hover uses the same location hit test as a destination click, including
inside the nested CHANGE DESTINATION screen during flight.

The Amiga cursor classifier at `11356-113dc`, using rectangle `1bf06`,
recognizes scroll bands beside the map: up to 50 pixels horizontally and
25 pixels vertically, restricted to the view above row 155. `102ca`
dispatches these directional cursor clicks to the ordinary navigation
arrows (`e612/e61a/e622/e62a`). The engine now accepts taps in these bands
as well as the existing lower navigation pad. Held-button repeat timing
is not covered by this change.

`scripts/check_cockpit.sh` drives actual mouse and keyboard events after
placing Paul in the palace cockpit. Its 14 assertions cover the dashboard
structure, named and desert hover, caption restoration, the inert current
palace, map-edge and navigation-pad scrolling, recentring, Cancel and ESC,
the direct destination click, takeoff/arrival and sietch entry, plus a
real-time CHANGE DESTINATION/hover/Cancel/resume/skip sequence. The shared
hover and destination interaction was also checked on DOS floppy and CD.
Animation timing, palette fidelity and the destination-label blink remain
separate work.


## Amiga arrival home-room conversion (2026-09-30)

The Amiga arrival shuffle (hunk 0 `3332–33fc`, corresponding to CD
`2170–21f9`) reads the nine character home-room bytes at hunk 0 `1beae`.
The lookup at `33a0` uses A6 minus `0xd3e`; A6 is hunk 0 plus `1cbec`.
With the saved-state base at hunk 0 `1a900`, the table is at Amiga state
`15ae`, matching CD `ds:144d`. Its bytes are
`0a 09 08 04 06 05 05 09 02` in both executables and in captured Amiga RAM.

The conversion previously stopped before this table, leaving room zero
for characters returned home. Gurney's phase `2e` conversation then became
unreachable. The explicitly traced byte run `{0x144d, 0x15ae, 9, 0}` now
restores the table; the generator preserves it without extending generic
conversion past its established boundary. Existing arrival logic retains
Gurney's room-6 to room-10 substitution before phase `24` and skips followers.

`check_amiga_arrival.sh` covers the phase `23`, `24`, and `2e` room assignments
and preservation of a following companion. The corrected Amiga campaign bot
reaches the Emperor throne-room ending at phase `c8` and final attack stage 7.
This is assisted engine-logic coverage: the observed run uses 33 direct troop
order fallbacks plus battle save/reload retries. Completion entirely through
player controls remains unverified; absence of a `FORCED` log marker alone
must not be presented as proof of an unassisted run.

## DOS floppy map troop sprites and contact (2026-09-30)

The native floppy routines are verified against the unpacked executable. The
older annotated disassembly's labels in this block are displaced by `0x1ed0`;
addresses below are actual code offsets, not those labels.

- `CS:74af-74f0` walks visible places' troop chains, then moving troops. Hidden
  troops are excluded. Unhired Fremen show a question mark only at visited places.
- `CS:750a-75c0` selects the native script by occupation, stopped/captured state,
  carried harvester/ornithopter equipment, battle status and slot. Soldiers and
  Harkonnen have slot-dependent variants. ONMAP frame **0 is valid** (stopped
  miners), although zero inside a multi-frame script terminates its loop.
- `CS:75c1-7607` chooses moving sprites from the dominant destination-minus-GPS
  direction and the occupation class. `CS:7608-766a` positions stationary icons
  with signed slot offsets and moving icons at their GPS position.
- `CS:b544-b57f` projects that position using signed longitude displacement,
  keeping fractional pixels through the multiply. `CS:7069-7091` admits place
  markers inside `(4,4)-(316,148)`; marching icons have the wider `(-16,-16)` to
  `(328,160)` anchor limit, then clip to the map window.
- `CS:c4b3-c52f` spawns the first sprite, centres its rectangle and chooses an
  animation cursor. `CS:78ce-7923` steps ordinary icons every fourth 15-tick task
  (about 300 ms). The engine uses a separate animation seed; opening the map
  cannot alter the gameplay random generator. Full-map redraw preserves each
  icon's script cursor and relative movement, including under contact popups.
- `CS:c71b-c73e` draws by unsigned right-plus-bottom depth, with later insertion
  winning equal-depth ties. `CS:76e0-7715` tests strict rectangle interiors in
  reverse insertion order and rejects unhired troops. `CS:9426-944a` allows
  remote contact only when range is at least two; otherwise the troop must be
  at Paul's current place. Icon clicks now open the same real contact/orders
  UI as the command row, including for marching troops.

The native script block is `DS:169b-195e`. It is beyond the saved game state's
`0x1500` bytes and is cached separately from the user's executable. It must not
be obtained from save-state bytes or embedded as asset data in the engine.
The DOS CD has the same block at `DS:1672-1935` (see "The troops on the flat
map of the DOS CD" below); the Amiga has its own layout and draws no figures.

Validation uses the original chapter-20 map: four visible troops (8, 3, 1, 2)
with exact native icon bounds, direct contact, MOVE TROOP to Carthag-Harg, a
north-facing march and arrival after one period. Additional labelled save
fixtures exercise hidden/unhired/local-range guards and equipment, battle,
army, ecology and Harkonnen variants. `scripts/check_map_troops.sh` drives real
pointer input and checks the live animation task. The local fidelity save is
required; it and the screenshots are not distributed as engine source.

Known limits: original and engine animation phases are independent. The existing
march simulation takes a slightly different intermediate longitude (two screen
pixels on the checked route); the icon displays the actual engine GPS, and the
arrival and stationed position agree. The selected-troop highlight ring is now
drawn over the selected troop (floppy CS:697c); animation timing fidelity remains
separate work.


## Liet Kynes phrase banks and room-entry introduction

Verified on 2026-09-30 against the original DOS floppy, CD and Amiga
executables. Liet Kynes belongs to the first phrase bank on DOS floppy and
Amiga, and to the second bank on CD. Sharing the CD boundary caused missing
greetings and unrelated equipment dialogue in the other releases.

| Release | Original bank selector | Dialogue base and second-bank boundary |
| --- | --- | --- |
| DOS floppy 2.1 | CS:CA45/CA75 | Loaded at ds:CFE9 by CS:0F9A. CS:CA78 compares the current entry (ds:42D8) with ds:D059, the pointer at `DIALOGUE+0x70`. |
| DOS CD 3.7 | CS:CF70/D00F | Compares the current entry with the pointer at `DIALOGUE+0x60`, before Liet's lists. |
| Amiga | Hunk 0:FB16–FB5C | FB28 loads base 3D86, FB2E adds the word at offset 70, FB36 compares the current entry. Phrase bank pointers are A6+ED8 and A6+EDC. |

The Amiga initializer at hunk 0:1708–1738 loads resource 0x59 (`dialogue`)
at 3D86, resource 0x60 (`phrase21`) through A6+ED8, and resource 0x61
(`phrase22`) through A6+EDC. The resource indexes match the original
installer's filename table. Its native banks contain 446 and 434 entries;
Liet's greeting is first-bank sentence 441 (zero-based). DOS floppy's banks
contain 444 and 434 entries; the greeting is first-bank sentence 439.
The CD greeting is second-bank sentence 13. Sega CD routing is unchanged.

The floppy reference route continues an unmodified chapter save through the
palace greenhouse, Chani's father dialogue and flight to Sihaya-Tuek. A
native save taken at phase 0x55, place 62, exterior room 1 is then loaded
unchanged into both the original and engine. UP reaches hall 3; UP again
enters Liet's room 2. His entry line (record 2396, condition 354, action 12)
advances to phase 0x58 immediately and displays Continue. Ten Continue inputs
play the original introduction, after which talking to Liet explains the
planet and bulbs. The bulb line advances to phase 0x5C; UP reaches botanical
room 5 with Liet. LEFT reaches reservoir room 4.

The chapter action must commit as the final visible segment is presented,
not on an extra TALK input (floppy A866–A8B3, CD A03F/A235). The phase-0x58
callback starts the scene at floppy CS:155F/1B06 or CD CS:1196/1771.
These routines initialize the scene without replacing the triggering
portrait and greeting. The next Continue displays the first scripted shot.
`startScene` therefore supports holding that line, and room-entry scenes use
it. The optional regression key `dune_scene_scripts` keeps scripted scenes
active in capture runs; ordinary capture runs retain their existing skip.
No story phase is forced by this option.

`scripts/check_kynes_dialogue.sh` replays this path with a private native
arrival save supplied through `DUNE_KYNES_SAVE`. The save is not distributed;
without it the test explicitly reports SKIP. It checks the greeting and
phase 0x58 before Continue, the complete introduction, correct ecological
speech, phase 0x5C on the bulb line, and the botanical-room navigation. It
must fail against the earlier binary. A separate synthetic test privately
expands the final bulb-text page beyond three balloons while keeping the
native save and original dialogue action. Phase 0x58 must survive the early
balloons and advance to 0x5C after paging through the text. This catches an
unconditional pre-paging commit as well as the original delayed commit.
The derived text bank is not shipped or used for fidelity screenshots.
Amiga's bank selection is established by its original code and decoded
resources; this DOS replay does not claim an original Amiga Kynes playthrough.

On a device: meet Liet with Chani and Stilgar, confirm the greeting opens
with Continue, finish the introduction, ask about his ecology research,
then enter the bulb garden. Confirm the correct text, portrait, chapter
advance and room exits. CD's existing Kynes dialogue must remain unchanged.

## The worm call and ride

Traced on 2026-10-01 in the CD 3.7 executable (OpenRakis' `DNCDPRG_RECENT.ASM`, capstone on `DNCDPRG.EXE`, madmoose's dune-re `worm_ride.rs`) and in the floppy image (`DUNEPRG.unpacked.bin`, addresses found by their bytes). Captured on Spice86: floppy `captures/worm-ride` (route v3 chapter 13's end save), CD `captures/worm-ride-cd` (a patched day-1 CD save with phase 0x4f).

| Step | CD | Floppy |
|---|---|---|
| CALL A WORM verb | 42d1 | 4b08 |
| worm_ride_setup | 4285: loads VER.BIN (resource 0xbe) over cs:015f once; ds:11c9 = 8, vehicle ds:487e = 1 (DFL2.HNM), no cockpit (ds:473e = 0), script cursor ds:aa6e, VER.HSQ (0x39) and its palette | 4ae7: ds:11d6 = 8, cursor ds:a5b5, VER.HSQ (0x39); VER.BIN is VERBIN.HSQ, loaded to cs:44d9 at start-up (0f20) |
| Destination map | map_screen_draw_base without the cockpit (43a9-43c9): the view stays, four rings round the window (0xfc inside to 0xf6 outside), the caption strip (77,33)-(245,41) in 0xf5; "Cancel" | the same |
| Departure | 47a0: phase 0x50, head index 0 at once, transition 0x10 (dotted columns) to VER.HNM's first frame (4913, then set_sky_palette 388d), VER.HNM to its end (491c) with SN8.VOC, the loop ended at frame 0x0b | 4faf: phase 0x50, head down (1b82), 50c8: SHAI.HSQ (0x37) with SHAI2's frames, the desert (sprite 0x2c at 0,0x4a) under the hour's sky palette (3b13), then 0x2c frames from the list in SHAI sprite 0x2d, 0x19 ticks each (5122/5158), SD8 (voc 8) |
| Ride view | DFL2.HNM looped (4ec6: a vehicle below 2 plays its own clip), each decoded frame through worm_view_redraw (4aeb: VER.HSQ, worm_anim_step 4d6c, worm_anim_draw_list 4da0, the minimap rect restored) | the flight landscape (54b0): ds:20ED = 0x1e (the orni's 0x48), the objects move and a row comes in every second frame (`ror [2937]`, 0x5555), the VER script every frame (5744/577a); a travel step every 16 frames (0xf reload) |
| Step time | 0x300 ticks, as the ornithopter | 16 frames |
| Arrival | no approach clip: ds:4732 = ds:11c9 & 1 (4fb6), 1 only for the ornithopter | no landing animation |

Travel mode ds:11c9 (CD) / ds:11d6 (floppy) after the confirm: & 3 = 1 the ornithopter, 2 the worm. VER.BIN is identical in both releases (1532 bytes: view (0,9)-(318,152), 39 sprite lists, a 477-byte script of 238 frames); VER.HSQ differs. The floppy has no DFL2.HNM, VER.HNM or SN8.VOC.

Built in `worm.cpp`, `cockpit.cpp` (the map without the cockpit), `scene.cpp` (flight hooks) and `story_scene.cpp` (the DFL2 view). Checked by `scripts/check_worm_ride.sh` and the fidelity scenarios `worm-ride` and `cd-worm-ride`.

Not built: a companion's sighting during a ride shows the ornithopter cabin (the original redraws the worm view, 36cb); the SN8 loop end at frame 0x0b (the VOC plays once).

## Floppy Fremen recruitment verb

In the original DOS floppy menu setup, `CS:9bdb` selects the Fremen branch.
It loads command ID `0x8c` and at `CS:9be6` tests bit `0x10` of Paul's event
byte at `DS:000a`. When set, it advances the command ID to `0x8d`; both use
the same recruitment callback. The English command bank names those entries
`WORK FOR ME` and `RALLY ME`, respectively. This is an event flag, rather
than a direct comparison with the story phase.

The DOS CD has the same test (`seg000:90ed-90f4`, ids `0x96` and `0x97`), and
the engine offers `" RALLY ME "` on it too (`check_floppy_room_people.py
cd-held-fort-rally`; the CD was not replayed).

The original was observed in the chapter-17 sietch with phase `0x2e` and the
flag set. A second run from a copied save with only that flag cleared remained
at phase `0x2e` and displayed `WORK FOR ME`. The engine's focused check accepts
the same chapter-16 save and offers `--clear-rally-flag` for this constructed
control. It does not certify other phases or editions.

## DOS foot arrival and character locations

The DOS floppy and CD executables call the character-arrival routine when
Paul enters a place on foot, at floppy `CS:42ae` and CD `CS:4054`. The engine
now invokes its existing arrival shuffle for DOS walking arrivals as well as
flights. The Amiga walking path remains unchanged pending its own comparison.

In a retained French floppy shipment save, Paul walked out of the palace and
back without advancing the game period. The original returned Duncan from room
8 to room 4; the earlier engine left him in room 8. The focused replay now
matches all 21 selected shipment and location fields in the original save.
It uses an original save supplied separately and does not establish whole-save
or CD runtime parity. The later ninth demand amount and spice stock in the full
multi-day comparison still differ.

## DOS shipment random generator

The original DOS masked random routine uses a runtime seed separate from the
saved rolling word at `DS:0000`: floppy `CS:deac` uses `DS:fc48`, and CD
`CS:e3b7` uses `DS:d824`. Shipment demand and scheduling call that masked
generator. The engine now uses its corresponding runtime generator on DOS;
the existing Amiga and Sega CD behavior is unchanged pending comparison.

With independently captured native instruction bytes, the linked engine and
original routines agree for all 65,536 seeds with mask `0x3f`, including the
output, next runtime seed, and unchanged saved random word. A further 150
constructed floppy due-day demand cases match demand, counter and both random
words. The Amiga and Sega CD checks verify only that the previous fallback was
preserved. These tests do not establish original parity for those editions,
the full CD shipment sequence, or matching random call order throughout a game.
An original floppy chapter replay from the same save and player inputs also
matches the 1,080 kg first shipment, selected final state and two departure
checkpoints. That chapter does not exercise a later randomly generated demand.
The original increments the low product word without carrying into the high
word. The engine now does the same on DOS for both runtime generators: before
the change, masked seed `0x139b` returned `0x9200` instead of `0x9100`, and
unmasked seed `0x92cf` returned `0xe200` instead of `0xe100`. The full-width
outputs and next seeds now match the captured floppy and CD routines for all
65,536 seeds for each generator. The unchanged Amiga and Sega CD behavior was
checked against its earlier calculation, not against original code. The
floppy and CD synthetic raid, final-battle and endless-play checks passed;
these do not prove complete campaign or original battle parity.

`scripts/check_dos_masked_rng.py` requires Unicorn, a separately supplied
original full memory capture, and the linked test drivers. On macOS, after
building the candidate SDL engine and its objects, the drivers can be built
and checked as follows. Set `build_root` to its `build-sdl-dune` directory,
`source_root` to the corresponding staged `scummvm` source, and `capture` to
the original memory image. The test checks the captured instruction hashes;
no original executable or capture is distributed here.

```sh
set -- "$build_root/engines/dune/world.o" "$build_root/engines/dune/troops.o" \
  "$build_root/engines/dune/dialogue.o"
g++ -std=c++11 -DHAVE_CONFIG_H -I "$build_root" -I "$source_root" \
  -I "$source_root/engines" tests/regression/dos-masked-rng-driver.cpp \
  "$@" "$build_root/common/libcommon.a" -Wl,-dead_strip -o "$build_root/rng-driver"
g++ -std=c++11 -DHAVE_CONFIG_H -I "$build_root" -I "$source_root" \
  -I "$source_root/engines" tests/regression/dos-demand-driver.cpp \
  "$@" "$build_root/engines/dune/story.o" "$build_root/common/libcommon.a" \
  -Wl,-dead_strip -o "$build_root/demand-driver"
python3 scripts/check_dos_masked_rng.py --edition floppy --compat-controls \
  --driver "$build_root/rng-driver" --demand-driver "$build_root/demand-driver" \
  --native-memory "$capture"
```

Use `--edition cd` and a CD memory capture to check the CD masked routine;
omit `--demand-driver`, since the due-day control currently covers floppy only.
For the full-width carry regression, build `tests/regression/dos-rng-carry-driver.cpp`
with the same objects as `rng-driver`, then run `scripts/check_dos_rng_carry.py`
with the same `--driver`, `--native-memory` and `--edition` options. Add
`--all-seeds --compat-controls` to compare all seeds and verify that the
non-DOS calculations have not changed.

## Floppy vision and gameplay RNG

The original floppy uses the same masked runtime RNG for gameplay and for
dialogue descriptor selection. In a retained original replay, a Fremen's
harvester-loss vision selected condition 686 at period 812. Immediately after
its text was prepared, `CS:9990` called `CS:deac` with mask 1 and seed `0x0002`,
advancing the word to `0xcadb`. A later shipment demand used that same word.

The earlier engine presented the same English vision for the same place and
seed without advancing the word, because dream layout bypassed the descriptor
selection. DOS floppy dreams now perform the original fit check and its RNG
call while retaining their existing on-screen box. The condition-686 control
matches the observed RNG advance; its before and after engine screenshots are
identical. The original and engine controls use an injected vision and seed on
the engine side, so they do not prove that the two full campaigns reach the
same worm event or RNG history. Other messages and long text remain to be
compared against original execution.

In the same original run, the later condition-681 and condition-691 visions
each made an additional masked call from `CS:a3ed` with mask 6 after their
descriptor call. For condition 681, seed `0x4640` became `0x2941` after the
descriptor and `0xb5ae` after the animation selection; for condition 691,
seed `0xb5ae` became `0x0117` and then `0x09cc`. With the same injected
messages and seeds, the previous engine stopped after the descriptor call.
The engine now consumes one additional masked value for the observed Thufir
and Duncan dream speakers. The captured condition-686 Fremen vision does not
make that extra call and remains a negative control.

These are paired, controlled observations, not proof of full animation or
campaign RNG parity. Other speakers, multi-page messages and subsequent
animation restarts still require original execution comparisons. The engine
picks a face's sets by the original's rules ("Faces and their sets"), but not
a named face's random talking set.

Run `scripts/check_floppy_vision_rng.sh` with installed floppy data to exercise
the game screen, conditions 686, 681 and 691, and their next RNG results. The
test uses developer `dune_story_setup` fixtures; the previous build passes
the Fremen control and fails the two named-speaker checks.

In a retained floppy replay, dismissing the condition-686 harvester-loss dream
while Paul was walking outside the palace returned to the desert, with the
wait command available. An older engine replay instead returned to the palace
exterior. A controlled current-engine fixture that walks out, injects the
same message, dismisses it and selects the wait command now stays outdoors.
Run `scripts/check_floppy_vision_desert.sh` with installed floppy data for
that control. Deliberately clearing desert state on dream exit makes the test
fail. The fixture injects the vision: it is not an uninterrupted comparison
of the historical campaign, and does not establish parity for other vision
types or locations.

In a separate chapter-17 floppy replay, an English original and the engine
both reached the Habbanya-Timin recruitment and Gurney's training dialogue.
At a checkpoint 3.5 seconds after the click closing the dialogue, the
original still showed the room while the engine showed the queued palace
vision. In an
instrumented engine run the room was ready 28 ms after its click and the
dream appeared after 2,248 ms of idle time. The original trace instead reset
its idle timestamp 1,423 ms after recognizing that click. Floppy input code
`CS:d532-d54f` builds current-button and change flags, and `CS:d26a-d287`
resets the timer for nonzero input; the observed `0x04` is a left-button
release. A second original replay logged the host sending the release 90 ms
after the press; the game processed it another 1,333 ms later. The original
replay host sends press and release events, whereas the engine's established
scripted `click` sends only a press. The engine harness also accepts explicit
`button-down left X Y` and `button-up left X Y` steps, separated by a `wait`,
so subsequent comparisons can represent both edges. A replay sending the
relevant press and release 90 ms apart still showed the dream early before
and after the release-edge and held-state fixes. The engine replay substitutes
a measured time for one original state wait and its earlier clicks still use
the old harness model. Why the original processes the release late, whether
fully matched physical inputs still differ, and final-save parity remain
unverified. Do not add a fixed delay to all visions based on this evidence.

For DOS floppy, the engine now re-arms the idle timer when it processes a
left or right mouse release, or a right press. The existing left-press and
keyboard behavior is unchanged. `scripts/check_floppy_vision_input_idle.sh`
exercises a queued dream and a one-second held press; pass `right` to test the
other mouse button or `right-press` to test that press separately. The prior
engine showed the dream before the first checkpoint, while the changed engine
waits until after it. This controlled edge test does not reconstruct the
native delay. Ordinary
floppy gameplay now also refreshes the idle timer while either mouse button
is held; explicit harness edges model a held button, while existing scripted
`click` steps remain momentary. Pass `held-left`, `held-right` or `held-both`
to the check for these cases, or `legacy-click` for the compatibility control.
REC and DEM sessions retain their prior held-button behavior because older
recordings can contain a press without its release; reconciling those
recordings with held-input fidelity remains open. Delayed processing during
blocking transitions and the other editions also remain unverified.

## On-foot desert clicks after a shipment

Starting from a retained floppy save after the eighth shipment, the original
was walked out of the palace. After ten seconds outside, a click at (159, 69)
left the saved location fields unchanged; clicking the compass UP then entered
the palace. The same center click stayed outside after WAIT FOR MORNING. In a
separate original run, (25, 69), (285, 69), and (175, 100) also left the
location unchanged before compass UP entered the palace. These are sampled
points in one on-foot scene, not proof for every view position, landing, worm,
or edition. The original host generates physical press/release events; the
engine harness uses its legacy momentary click for this comparison.

The engine previously treated those view clicks as compass UP. It now ignores
view clicks while walking in the DOS floppy desert; actual compass arrows are
unchanged. `scripts/check_floppy_desert_viewport.sh` requires the retained
ninth-demand Log 1 through `DUNE_NINTH_DEMAND_SAVES`, verifies its hash, and
replays the center and three additional clicks followed by compass UP. The
previous build enters early and fails this check. This is not a full shipment
campaign comparison, and the behavior of other editions remains unverified.

## Floppy idle vision glances

In the recorded chapter-17 floppy scene, an absent vision sender causes the
room view to undergo repeated raster-ordered 2-by-2 mosaic stamps before the
dream; a later window uses 2-by-2 and 4-by-4 stamps. The source and destination
views were the same room image in that capture. The DOS driver offsets and
fifteen retained fine-mosaic screenshots agree with the reconstructed stamp
geometry outside the mouse cursor, apart from two pixels in one capture taken
while the original was writing a block. The per-frame raster boundaries were
inferred from those same screenshots and do not independently prove timing;
the 4-by-4 geometry has synthetic coverage but no direct native-frame match.

Ordinary DOS gameplay, floppy and CD, renders the fine and medium glances in
the idle windows and restores the room view. Its approximately 6.2/6.6 ms
stamp pacing reflects a particular 12 MIPS DOSBox-X capture, not a measured
constant for every host. The test `scripts/check_floppy_vision_glance.sh`
checks both effects, view restoration, an in-room sender, and an empty queue;
`scripts/check_floppy_vision_mosaic.py` compares the retained original frames.
The chapter-17 replay now also checks that the first glance finishes before
the release delayed by the panel fold is delivered; the standalone input check
exercises a short click and a held press during a glance. These checks do not
prove every mouse, keyboard, battle, or callback combination. The prior build
fails the missing-glance check. Existing REC/DEM sessions
deliberately retain their prior timing and do not yet render these glances;
night-battle behavior and fully matched long-campaign timing remain unverified.

**The first vision's dream (2026-12-24).** At phase 0x14, alone in the desert,
1000 ticks without input bring the first vision (floppy 2e8c-2ea9, CD
2ba1-2bbe). It adds 0x3b6 to the last input's time, so the idle count stands
at 0x32, and loops on the idle check, taking no input, until the dream at
0x1c2: 400 ticks, about 2 s, with the two glance windows on the way
(2eaf-2eb9, CD 2bc4-2bce). The engine showed the dream at once; both DOS
releases wait now (`waitForFirstDream`, `scripts/check_dos_first_vision.py`).
Both DOS releases glance here: the CD's driver code and tables are the
floppy's (see "The transitions between pictures").

## Floppy room scan after a COMM reply

After the original floppy viewed a two-times shipment reply, it redrew the
COMM room and selected Thufir's automatic line at physical record 1088,
condition 143, sentence 181 one-based. The prior engine redrew the room without
scanning the people there. In a separate one-and-a-half-times reply, the
original evaluated that same condition false and stayed in the room. A fresh
original post-read save retained pending room action `ds:23 = 6`; the previous
engine saved 5. The native selection reads `ds:23`, `ds:e9`, `ds:db` and the
low bits of the changing word at `ds:0`. The observed original words differed
between runs, so the two shipment amounts alone do not determine the line.

The original's retained floppy code uses selector mask `0x20` for this scan;
the observed line's flags were `0x80`. The COMM-close path now stages action 6
and runs the floppy scan with that mask while preserving callback changes to
the context. Other scan callers and editions retain their existing behavior.
The native trace does not itself record the mask. A separately captured code
segment from an executable with the same file hash contains the matching
instructions; it is not a full memory capture from the exact reply run.

`scripts/check_floppy_comm_reply_scan.sh` uses the two retained original
post-shipment saves and injects each observed native random word *only at the
test harness scan boundary*. It verifies the selected or absent line and
the other condition operands; inverted low-bit cases are constructed controls.
The old `0x80` mask misses the observed line even with the native word. The
separate `scripts/check_floppy_comm_reply_state.py` compares eight selected
fields in a fresh 1.5-times post-read save, including action 6 and the message
and said bits. These controls do not establish equal natural input timing,
hidden RNG state, all persistent fields, or every room/callback. In
particular, the executable advances its unsaved RNG and refreshes `ds:0` while
polling for input; the engine's full polling and RNG sequence is not yet
matched. The native nonzero `ds:11d6` path clears `ds:23`; the engine's new
scan skips that case and does not implement that clear. The native scan can
deliver a queued vision, which the engine's room scan does not yet do, and its
person enumeration can differ outside the tested palace room. Cancellation,
other callbacks and editions also need original-runtime comparisons.

A harness-only read-only COMM scan probe records `ds:0`, `ds:23`, `ds:e9`
and `ds:db` without setting the random word. In two saved-state replays with
engine seed 1, the 2-times case saw `0xaba1` and did not select condition 143;
the 1.5-times case saw `0x86d8` and selected it. Probe-on and probe-off
transcripts and checkpoint images matched in those tests. The retained native
cases saw `0x5bb8` and `0xebe5`, respectively, and took the opposite branches.
Their hidden seeds and input timing were not matched, so these observations do
not isolate the cause or establish natural RNG parity. Run
`python3 scripts/check_floppy_comm_scan_probe.py --help` for the required local inputs.
Logging may itself affect wall-clock scheduling; matching the observed outputs
does not prove full-state equivalence.

A later native 2-times reply replay observed 12,124 calls to the floppy
generator during 404 ms of emulated time, all returning to the `D231` write
site. The recorded adjacent generator seeds and rolling words agree, and the
last computed word matches the subsequent condition-143 selector. The writer
and generator bytes agree with a separate runtime snapshot from the same EXE.
`scripts/check_floppy_comm_poll_trace.py` checks these retained local artifacts;
its `--help` lists the required files. Individual stores were not directly
traced, and the observed call rate is specific to this run. The trace did not
establish input-poll scheduling or match the earlier native run's hidden seed.
With `--driver`, the verifier also checks every captured seed against the
linked engine generator: all 12,124 calls matched the recorded sequence.
Build the driver from `tests/regression/dos-rng-carry-driver.cpp` as described
above. This checks generator outputs, not the order or number of engine calls.

## Floppy smuggler restocking RNG

Floppy `CS:1fe9` calls the raw runtime generator once before traversing the
smuggler records. It uses the returned word for the restock rotations; it does
not update the rolling word at `DS:0`. The engine previously called its
saved-word LFSR instead. The DOS floppy now uses `lcgRand()` here.

The DOS CD does the same: `seg000:1ca6` calls `e3cc`, the raw generator on
`ds:d826`, before the identical loop at `1cab-1cd9`, so it uses `lcgRand()`
too and leaves `ds:0` alone. Run: `scripts/check_smuggler_restock.py`, floppy
and CD (fails on the CD before). The CD routine was read, not run in an
emulator. The Amiga and the Sega CD keep their behaviour.

`scripts/check_floppy_smuggler_restock.py` compares the original instructions
with the linked `tests/regression/dos-smuggler-restock-driver.cpp`. The driver
can be built like the RNG driver above with `story.o` added to the linked
objects. The check requires a separately supplied original code segment and
Unicorn. Three seeds and eligible, ineligible and mixed inventories yielded
differences before the fix and matched afterward across the compared `0x1500`
state bytes and runtime seed. These are constructed direct calls, not a
natural day or full-campaign comparison. Changing the generator can change
previously seeded floppy bot routes; replay compatibility remains unverified.

## DOS troop period-loop boundary

The engine's period loop uses IDs 1 through 67, stopping before ID 68. This
matches the fixed address bound in both examined DOS executables: floppy
`CS:79fd` starts at `DS:08aa`, adds `0x1b` per record and loops while the
pointer is below `0x0fbb` at `CS:7a34`; CD `CS:6c8f` and `CS:6cc3` use the
same bounds. ID 67 starts at `0x0fa0`; ID 68 would start at `0x0fbb` and is
not processed by these loops. Retained floppy and CD snapshots show ID 67's
record and zeroes at the next boundary. This does not establish that other
callers, Amiga or Sega CD use the same bound.

## Floppy full-party companion departure

In the retained chapter-22 floppy replay, Duncan accepts COME WITH ME while
both companion seats are occupied. The original marks him travelling during
his answer, then on STOP TALKING removes the first seated companion, Stilgar,
and selects condition 344 for his temporary "I'm staying here" reaction. The
floppy code stores the evicted character ID plus `0x64` at `ds:23` (A156-A15B)
and invokes the reaction scan and 100-tick wait (A332-A33E). The previous
engine removed Stilgar while Duncan's answer was still open and missed the
reaction. The floppy engine now seats the new companion on close, then scans
with the departure context; the other editions retain their existing handling.

`scripts/check_floppy_full_party_departure.py` replays the observed sequence
from a hash-checked, locally supplied original save. It failed before the
change and passed afterward, checking the event order and selected sentence.
In a longer replay, the selected dialogue record and sampled party, phase,
room, shipment and countdown fields matched the retained original save. The
unpacked saves still differed in 20 bytes, including game time and random
state. The observed picture timing, other party arrangements, input timing,
full campaign and other editions are not established by this comparison.

## Near-palace vision timing observation

Using the same engine-origin period-689 autosave outside the Harkonnen palace,
the original floppy and the engine both had a vision for message `0x0f07` at
the front of the queue. In the retained original, the palace-entry checkpoint
was captured while the driver was already executing dream-entry effect `0x06`;
the vision became visible at the next checkpoint. The engine had already
displayed the dream at the palace-entry checkpoint. The native probe reproduced
both retained original screenshot hashes, but this is not an original campaign
from a new game or a complete credits comparison.

In this particular 10 MIPS emulator run, the native input loop sampled the
physical mouse release about 451 ms after the host sent it. A separate SDL
log watcher, aligned at the preceding map checkpoint, placed the engine's
glances and dream about 430–445 ms earlier than the native events. The SDL
watcher's scheduling error has no measured strict upper bound, and the old
native capture's exact click-hold configuration was not recorded. The delayed
release may explain some of the difference but has not been proven to be the
only cause. Original input sampling and full natural RNG timing still need
paired implementation and testing.

## Floppy dream-entry mosaic

In a retained near-palace floppy run, effect `0x06` used six successive
mosaic passes: 2-by-2, 4-by-4 and 8-by-8 blocks of the outgoing view, then
8-by-8, 4-by-4 and 2-by-2 blocks of the incoming dream. The captured palette
changed at the midpoint. The panel changed colour with that palette before
its dream contents appeared. The driver loops for 36 PIT ticks per pass;
the actual raster progress within a pass depends on the emulator and host.

The engine approximates this sequence for DOS dreams on both releases, at
their start and at their end, using 180 ms per pass and fitted stamp rates. Its input handling continues to pump
events during the transition; a complete click within it is coalesced and
quit is serviced. Existing REC/DEM, fast-harness and single-dump paths retain
their earlier presentation. `scripts/check_floppy_dream_entry.sh` and
`scripts/check_floppy_dream_entry_input.sh` exercise the engine presentation
and input paths. `scripts/check_floppy_dream_mosaic.py` compares four retained
original 8-by-8 frames outside the cursor region: their geometry matched with
partial-block boundaries fitted from those same frames. It does not establish
the timing of other runs or the complete integrated palette and display.

A synthetic unmatched dream followed immediately by scene `0x1313` exposed a
presentation bug in this implementation: the scene opened Chani's conversation
while dream drawing was deferred, leaving the previous room visible. The engine
now redraws a replacement conversation after deferral ends. The `immediate`
and `immediate-fold` cases of `scripts/check_floppy_vision_no_line.sh` check
the actual displayed dialogue and the existing fold control. The staged state
tests the engine path; natural reachability in the original is not established.

In a controlled replay from an engine-origin autosave, both original and
engine reached the palace victory sequence and Gurney's first line. Their
sampled pictures and timing still differed. Cursor visibility in the native
dream, precise input sampling, other scenes and editions, and a complete
natural campaign remain unverified. These observations do not establish
endgame or condition-table parity.

## Floppy room people: chiefs, forts and the captain

The rules below were read and replayed on the DOS floppy. The DOS CD has the
same code for most of them and the engine now gives it the same rules; see
"The DOS CD has the same room rules" at the end of this section, which also
says what differs and what was only read. The Amiga and the Sega CD keep
their earlier behaviour.

The DOS floppy builds the people rows of a room at `CS:3334`. Its troop
classifier at `CS:3412` gives each hired troop of the place a chief slot
(`ds:42b4`, eight slots, counter `ds:42c6`). `CS:3386-33a1` names the first
`Fremen Chief` (COMMAND1 `0x7d`) and the following ones `2nd Fremen Chief` to
`8th Fremen Chief` (`0x7e-0x84`). `CS:33a2-33c2` then replaces the label of the
chief whose troop record is `ds:08e0` (troop 3, the prospectors; its slot is
remembered in `ds:42c7`) with `0x85`, `Prospector Chief`, once the story phase
is at least 5.

The original was replayed on Spice86 from the retained chapter-16 Log 1
(phase `0x2e`, Stilgar and Harah following): after a flight to Carthag-Timin
and one step inside, the panel read `SEE DUNE MAP / Prospector Chief /
STILGAR, Fremen leader / HARAH`, and the chief answered "We are the spice
prospecters." The engine listed him as `Fremen Chief`, and dropped the rows of
a fifth and later chief. `scripts/check_floppy_room_people.py prospector`
replays the same save with ordinary clicks in the fast harness. The DOS CD
has the same code at `seg000:30e2-311e` (labels `0x87-0x8f`). The CD was not
replayed; the engine follows its code. The Amiga and Sega CD rows are
unchanged.

A place with five or more hired troops was not replayed in the game. The
original's builder was instead run by itself, in a CPU emulator, on the data
segment of the held-fortress save with more hired troops linked into the
fortress (`scripts/check_floppy_room_people_original.py`). With eight chiefs
in room 2, the prospectors fifth, it writes `Fremen Chief`, `2nd`, `3rd`,
`4th Fremen Chief`, `Prospector Chief`, `6th`, `7th`, `8th Fremen Chief`.
The counter is taken modulo 8 before each store (`CS:344e`), so a ninth
hired troop takes the first slot again and the count starts over: with nine
the builder writes one `Fremen Chief`, and he stands for the ninth troop.
The prospectors' label stays on the slot number noted when their troop was
placed (`ds:42c7`). The engine listed the first eight and dropped the rest;
it now keeps the same slots and count. `check_floppy_room_people.py
chiefs-eight` and `chiefs-nine` walk those constructed saves and ask each
chief for his troop's orders. This is the routine on a data segment, not the
game: whether a player can bring nine hired troops into one room was not
played.

### Where the troops of a place stand

`CS:3412` is called for every troop in the place's chain (`CS:33f5`), at any
kind of place. A troop with occupation bit `0x20` (beaten, held or freed)
stands in room 2, or in room 3 where the place type is `0x28` or more (a
fortress). Any other Harkonnen troop is skipped. The remaining troops stand in
room 2, or in room 1 while Paul is in a battle (`ds:2b`). In the current room a
Harkonnen troop is the captain (character 12, `ds:42c4`), a troop not hired yet
is the Fremen (character 14, `ds:42b2`, the last one found) and a hired troop
takes a chief slot. `CS:398c` then lists the sixteen character records in
order, so the captain's row precedes the Fremen's and the chiefs'.

The engine had listed troops only in a sietch's room 2 or in a battle's room
1, so nobody stood in a fortress Paul had just taken. The original was
replayed from a retained original save made at the front of the held
Arrakeen-Timin fortress (type `0x2b`, day 38). Room 2 listed `Fremen Chief`
and `2nd Fremen Chief` (troops 1 and 15; "We've won the battle, Muad'Dib.").
Room 3 listed `Fremen` (troop 30, occupation `0xa0`: "We've been compelled to
work for the Harkonnens for so many years...", with `" RALLY ME "`) and
`Fremen Chief` (troop 2, occupation `0x22`: "These Harkonnens... they caught
us."). `scripts/check_floppy_room_people.py held-fort` walks the same save
with ordinary clicks.

That save's setup was engine-assisted: Jessica's and Chani's records do not
stand with Paul, so the original does not list them while the engine, which
reads the travelling bits (`ds:10`), does. The check therefore compares the
troop rows only. Palaces, villages, sietches holding a beaten Harkonnen troop
and a place with more than one unhired troop were not replayed. The DOS CD
classifier (`seg000:316e-31f5`) is the same code; the Amiga and Sega CD keep
their earlier placement.

The classifier also writes Paul's place into the record of each person it
finds: the captain's, the Fremen's and the chiefs' (`CS:3491-3496`), and the
smuggler's at a village of type `0x21` (`CS:3401-3405`). It clears those
places before every build (`CS:33d5-33e1`), so each is listed once, but a
save made in such a room carries the place. The engine, which already lists
the records standing where Paul is, listed the smuggler and the captain a
second time from the classifier after such a save was loaded, with two
figures in the room. On the DOS floppy the captain's and the smuggler's
records are no longer read for this. `check_floppy_room_people.py village`
loads an unmodified original save made in a smugglers' village;
`captain-record` puts the captain's record where the original's memory had
it in his room (`03 2b 80 04`) and repeats the whole captain walk. The
original's builder, run on both, writes one row each.

A chief's GIVE ORDERS TO TROOP (`CS:67b1`) opens the orders of the troop in
the slot of the chief spoken to (`CS:7685` reads `ds:42b4[ds:42c8]`). In
the held fortress the two chiefs of room 2 therefore command troops 1 and
15, and the chief of room 3 troop 2. The engine counted the hired troops of
the whole place, which no longer agreed with the chiefs of one room: the
first chief of room 2 opened troop 2's orders. It now takes the troop of
the chief's own slot on the DOS floppy. `scripts/check_floppy_room_people.py
held-fort-orders` covers room 2 and `held-fort-rally-orders` the troop just
rallied in room 3 (the original's memory after that rally holds its slot,
`CS:a0f6-a106`); the click on the verb was not replayed in the original.

### The slots last until the room's people are built again

The original fills the chief slots, the Fremen (`ds:42b2`) and the captain
(`ds:42c4`) only when it classifies the room, and reads them afterwards:
`GIVE ORDERS` takes `ds:42b4[ds:42c8]` (`CS:768f-7698`), the chief's head is
read the same way (`CS:9c45-9c4c`). The builder runs when the room is drawn
(`CS:315a`, `3181`), when a talk closes and builds it again (`CS:a319-a323`)
and after a rally (`CS:a0e0-a0e3`). The other writers are a contact on the
map, which puts the contacted troop in slot 0 (`CS:87c3-87c7`), and the
writes of the spoken slot `ds:42c8` (`CS:3fc4`, `9e7e`, `a106`).

- **The clock goes on while a talk is open.** The timer interrupt
  (`CS:e919-e930`) steps `ds:2` unless `ds:2c74` is set. That byte is raised
  by `CS:b19e` (called from `1273`, `1b13`, `2f22`, `ae82` and `b18f`) and
  set by the pause loop (`CS:d862`); none of these opens or runs a talk (read
  from the code). In the retained captain replay `ds:2` goes from 616 to 617
  between two snapshots with the talk menu up and `ds:2c74` 0, and the slots
  stay as they were.
- **A period moves the troops, not the tables.** The rows, the slots and the
  standing figures stay those of the last build until the room is drawn again.
  The period handler draws it only where `ds:4297` is set (`CS:1eee-1f12`, to
  `3065` and `315a`): a hired troop arriving in Paul's place while the room's
  menu (`ds:2598`) is up and he stands in room 2, or room 1 in a battle
  (`CS:90c5-90f3`); the end of a battle (`CS:1f55`); a raid that moves Paul
  (`CS:2321`); and a change of the place under him (`CS:7b49`). The verbs that
  pass several periods draw it at their end (`CS:136d`, below). A troop that
  leaves, is merged away or is captured sets nothing, so his chief stays listed
  over single periods and MASSIVE ATTACK (`CS:807b -> 1ed0`, which draws only
  where the battle ends), and over those only.
- **A raid builds the list around Paul.** `CS:2318-2328` (CD `seg000:2000-2013`)
  moves him to room 1 of the sietch, flags the redraw and sets `ds:2b`, so the
  build that follows puts the sietch's troops in room 1.
- **A taken fortress turns sietch under Paul.** Two days after it fell
  (`CS:7b90-7baf`, CD `seg000:6e28-6e47`) `7b23` (CD `6dbb`) moves him to
  room 1 or 2 where he is there, and sets bit 7 of `ds:4297` (`7b49`, CD
  `6de1`). With that bit the period's end asks for no room menu and no room
  number (`CS:1eec-1ef1 -> 1f15`, CD `1ba9-1bae -> 1bd2`): the room is drawn
  and its people are built. Two cases go elsewhere: with `ds:fb` negative
  another screen is redrawn instead (`CS:1f2c`, CD `1be9`), and while the
  loop that passes several periods holds `ds:4236` (CD `ds:46da`) it draws
  the room itself at its end (CD `0fc5-0fd7`, `0fd9-100a`). By the code the redraw first
  pops the open menus (`CS:cd06`, CD `d2bd`), a talk's with them; that was
  not run.
- **A battle's periods keep the tables too.** `CS:1f2f` recounts the battle
  (`5dfb`) and flags a redraw only when that leaves `ds:2b` clear
  (`1f49-1f4e`).
- **The verbs that pass several periods draw the room at their end.** FIGHT
  FOR A WHOLE DAY (`CS:138b`) passes single periods until `ds:2b` clears or 16
  have passed; WAIT FOR EVENING and MORNING (`131f-136a`) pass theirs in one
  call. `139f` sets `ds:4236`, so no period's end of theirs draws the room
  (`1f02`, `1f1f`). Both go on to `136d`, which draws it (`1be8 -> 3065 ->
  315a`) from the first page of its rows (`31a2`) and builds its people
  (`3334`), in a battle that goes on too. The wait verbs are rows of the open
  desert only (`31a2 -> 324e`, `ds:6` not `0x80`), where the classifier returns
  at once (`33e4-33eb`): their draw lists no troop, and a place's people are
  built when Paul is back in it. `check_floppy_room_people_original.py` runs
  `138b` and `136d` with the periods and the drawing left out. The engine had
  built nothing after a whole day, so a troop captured in it kept a chief's
  row, and GIVE ORDERS from that row opened its orders. It now builds them
  after the verb (`check_floppy_room_people.py fight-day`). The original shows
  that draw through transition `0x2a`; the engine's whole day draws at once
  (read, not changed). The DOS CD has the same code (FIGHT `0fc5-0fd7`, the
  waits `0f48-0fa4`, `0fd9` setting `ds:46da`, the draw `0fa7 -> 2db1`) and is
  given the same build (`cd-fight-day`, which fails without it).
- **The redraw closes an open talk; the engine keeps it.** Where a period's
  end draws the room under a talk because a battle ended (`CS:1f55`) or a raid
  moved Paul (`2321`), it goes `1eee -> 1f09-1f12` to `3065` and `315a`, which
  sets the room's menu (`ds:2598`, priority `0xff`) through `cd7a`. That runs
  the close of every menu above it, and the talk menu (priority `0xfc`, pushed
  at `9c0a-9c1b`) closes with `CS:a278`. A fortress turning sietch pops the
  menus with `cd06` (`1f26`). So the original ends the talk there (read, not
  run). Leaving it open is the engine's choice, the same in all three cases: the
  speaker keeps his slot, GIVE ORDERS goes to the troop Paul is talking to,
  and the people are built as the talk closes, after a companion's too. It had
  built them under the talk as a battle began or ended, so the speaker's slot
  could stand for another troop, whose orders then opened
  (`check_floppy_room_people.py battle-end-talk`, `battle-raid-talk`).
- **The end of a battle and the captain.** The build flagged there is the
  whole builder, the captain's state included (`CS:346d-348e`: `ds:ee`
  cleared, `ds:ed` and his record's flag set from his troop). It finds a
  captain only in his own room. In a battle Paul stands in room 1 (a raid
  moves him there; the compass box is blank, `CS:329f`, and the handlers of
  its elements at `ds:23b0` only return), while a captive stands in room 2 or
  3 (`CS:3417-3423`). So the game's battles end with `ds:ee` as it was.
- **An arrival during a talk builds nothing.** The talk menu (`ds:2608`) is
  up, so `CS:90db-90de` flags no redraw. The talk's close builds the people
  again where it did so before (`CS:a278`, above), and a ninth chief then
  takes the first slot. In a battle the close builds nothing (`CS:a2d1`), so
  the last build stays.

`CS:2c89-2cbd`, which also leads to `315a`, closes a message screen with its
talk; the period handler does not come through it.

`scripts/check_floppy_room_people_original.py` runs these routines by
themselves on the eight-chief data segment with troop 26 due at the fortress:
the builder, the lookup `768f-7698` (troop 1), the arrival routine `CS:9053`,
which links troop 26 at the end of the chain (the lookup still gives troop 1;
`ds:4297` is set under the room's menu and not under the talk's), and the
builder again (one chief, troop 26). It also runs `CS:1f2f` on the captain's
data with the battle flag set: a battle that goes on leaves `ds:4297` clear,
one that ends sets it, and the builder after it clears `ds:ee` with Paul put
in room 3 and leaves it with Paul in room 1. The arrival is also run in a
battle with Paul in room 1, with the same results, and the end of a raid
(`CS:2312-232b`) on the eight-chief data, after which the builder lists the
eight in room 1. With `--release cd` it runs the CD's routines the same way.

The engine worked the slots out anew at every use. The arrival during the
first chief's talk then gave troop 26 slot 0, and `GIVE ORDERS` opened its
orders instead of troop 1's. On the DOS floppy the engine now keeps the last
classification and reads it for the rows, the figures, the portrait and the
verbs. It builds it where the room is drawn (entry, load, leaving the map, a
talk that closes and builds the room again), after a rally, after a period in
which a hired troop arrives while the rows show (room 2, or room 1 in a
battle), as a raid begins around Paul, when the fortress he is in turns
sietch, at the end of a battle, the captain's state with it, and at the end of
FIGHT FOR A WHOLE DAY (the draw at `CS:136d`). It classifies at each use only
in a room nothing was built for. The DOS CD does the same; the Amiga and the
Sega CD are unchanged.
`check_floppy_room_people.py chiefs-period`, `chiefs-arrival`,
`chiefs-arrival-closed` and `chiefs-arrival-room` walk the constructed states;
`chiefs-arrival` fails on the engine as it was.

The engine had gone on classifying at every use while Paul was in a battle,
so a ninth troop arriving during a chief's talk there took his orders too.
`battle-arrival` and `battle-arrival-kept` fail on that engine.
`battle-arrival-room`, `battle-raid` and `battle-landing` guard the places
where the list is now built in a battle; the earlier engine passes them.

The engine had built the room's people at a battle's end without the
captain's state. `check_floppy_room_people.py captain-battle-end` covers it
on a state the original cannot make (Paul in room 3 with a battle to end).
The engine can still reach that room in a battle, because its blank compass
takes clicks (seen on the same save with Paul at the front).

When the fortress turns sietch the engine also reads the sietch's rooms: it
had kept the fortress's room table, so that room 2 showed another picture and
a Paul standing in room 3 stayed in a room 3 of the sietch. With the kept
classification the old chiefs alone stayed listed until Paul left the room.
During a talk the engine leaves the talk open, keeps the speaker's slot, and
builds the people as it closes, after a companion's too.
`check_floppy_room_people.py fort-turns`, `fort-turns-talk` and
`fort-turns-follower` (and the same with `cd-`) walk the held fortress with
its byte `0x0b` set to 39; the original's conversion and builder were run by
themselves on it (`check_floppy_room_people_original.py`).

Not established: the game itself was not run for any of this; that a lost or
captured troop's chief stays listed over single periods and MASSIVE ATTACK
rests on the code and has no check; the story events that pass periods through
`139f` (`CS:17da`, `2fdb`, `3a12`) were not compared; the redraw
after a conversion or at a battle's end was not run, and what it does to an
open talk rests on the code. By a reading of its code, the engine's talk with a
contacted troop on the map still takes its troop from the room's chiefs
where there are any, not from the slot the original writes (`CS:87c3`).

### After the freed slaves rally

In the same held fortress the original was asked `" RALLY ME "` in room 3.
The Fremen answered "These Harkonnens have despised us and treated us badly
for too long...", troop 30's occupation went from `0xa0` to `0x22` and the
menu became the chief's. The next click on the view went on with the Fremen's
interrupted topic: "Me and my men are so grateful to you for having freed us."
After STOP TALKING the room listed `Fremen Chief` and `2nd Fremen Chief`.
The recruitment callback (`CS:a07e-a10f`) never touches the dialogue cursor,
as with COME WITH ME. The engine had closed the conversation on that click
unless it had begun as a room greeting; it now keeps the interrupted topic
for an accepted recruitment. `scripts/check_floppy_room_people.py
held-fort-rally` replays the sequence. A refusal only returns (`CS:a0b7`)
and leaves the cursor alike, so the engine keeps the topic after it too.
Two replays of the original show it: a refused RALLY ME in the same room
(`ds:4311` stays `0xdd0b`, then the next line follows), and at Tuono-Tabr in
phase 3 a refused WORK FOR ME (`0xdcef`), after which the interrupted line
starts again from its first balloon.

### The floppy zooms once a talk

`CS:3d68` draws the talk's background. Outside a battle it returns at once
while bit 7 of `ds:42fb` is set (`3d72`); otherwise it takes the speaker's
recorded anchor, sets the bit (`3d97`) and zooms. The talk menu's close
callback clears the bit (`CS:a278`: `a2b8 -> a2e9 -> a308`), also for a
speaker who has just agreed to follow. While `ds:11d6` is nonzero (travel)
the callback leaves by another way (`a292-a2a9`) and keeps the bit; no zoomed
talk was looked for there. So the zoomed room is drawn once and stays, also
when an accepted recruitment turns the menu to the chief of the new troop
(`a0f6-a10c`). In the fortress replay the pixels in x 230-319, y 112-149 were the same before
RALLY ME, after it and on the next line (`fr-11` to `fr-13`), and at
Habbanya-Timin before and after (`palace-route/ch17`, `c17-07` and `c17-08`).
The engine chose the window anew for every picture and moved it to the new
chief's anchor. On the DOS floppy it now keeps the first one it zoomed on
(`check_floppy_people_drawing.py recruit-zoom`). It forgets it as the next
talk opens rather than at the close, which is the same to the player, as
nothing else reads it.
The CD's routine (`seg000:3af9`) reads the same instruction by instruction,
and so do the recruitment (`95c1-9652`) and the talk menu's close callback
(`97cf`, bit `ds:47a4`). Its captures do not show the same picture. In
`sp-07-tuek-troop-works` and `sp-11-harg-troop-works` of the CD's day one,
after `" WORK FOR ME "` is accepted the view is enlarged on the new chief's
anchor, not the old one: with the floppy's rule the engine differed from them
in 27 % and 57 % of the view, without it only in the moving mouth. So the CD
keeps choosing the window anew. What draws the room again there was not
found: nothing that `95c1` calls directly reaches `2db1`. The Amiga and the
Sega CD were left as they were.

The same routine decides who is seen behind the portrait. It draws the empty
room only on its way to that zoom. In a battle (`ds:2b`) it jumps at once to
`CS:c335` (`3d68-3d6f`). That is also the last step of the zoom (`3dc4`): it
copies the view's rectangle (`ds:147d`) from the buffer at `ds:fe11` to the
one at `ds:fe09`. So in a battle nothing is redrawn without people and
nothing is zoomed. No battle talk was replayed in the original; the engine
shows its night view unzoomed behind the portrait.
`check_floppy_talk_backdrop_original.py` runs `3d68` and the close callback
by themselves and shows these paths.

For a speaker without a marker (`3d8e-3d90`), as a follower is, `3d68`
returns, and the room stays on screen as it was, its people and ornithopters
drawn. The captured originals show it: the chief and the captain stand
beside Jessica's and Chani's portraits (`cp-13`, `cp-14`, `cp-17` of the
staged captain replay), and at the palace front the room is not zoomed while
Gurney or Harah talks, also after `" STAY HERE "`, when the speaker still
has no marker (`chapters/ch05`, `c5-20` to `c5-24`). The engine drew the
empty room behind every ordinary speaker. On the DOS floppy it now empties
it only when it zooms, and a follower who says he will stay is not drawn
until the talk closes (`check_floppy_people_drawing.py follower-talk`).

The DOS CD does the same, because `3af9` returns at `3b21` for a speaker
without a marker before it draws anything (read, floppy and CD compared
instruction by instruction). No CD capture shows a follower talking; the
pictures of the CD's day one and flight that have a talk are unchanged by
this. `check_cd_follower_talk.py follower-talk` walks to Gurney at Carthag-Tuek and checks
that the Fremen chief stays beside him. The CD's scripted speeches keep the
empty room, and the Amiga and the Sega CD are unchanged.

The empty room that is zoomed has no parked ornithopters either: `3d97` sets
bit 7 of `ds:42fb` before the room is drawn again, and `3cb9` skips them while
bit 7 or bit 0 is set (CD `3b28`, `3a4a`, `ds:47a4`; read, both). It can be
seen. A companion told to stay at the front of a sietch takes a place in the
room, and in the engine's walk from a new CD game Gurney's window there
(anchor 77,95) holds the craft's nose, which showed at the right edge of the
zoomed view. The DOS releases now leave the parked ornithopters out of that
picture (`check_cd_follower_talk.py front-zoom`, run on the CD only). No
capture of the original shows such a talk, so the pixels were not compared.

### A follower's portrait stays after the talk

The talk's close (`CS:a278`, CD `seg000:97cf`) takes the balloon away
(`9875`, CD `8c8a`), which copies its rectangle back from the buffer with the
room and draws the head's current frame again. Outside travel (`ds:11d6`, CD
`11c9`), with the view not zoomed (`ds:42fb` bit 7, CD `47a4`) and no battle,
a speaker who still follows Paul then ends at `a130` (CD `9673`), which only
handles the companion boxes. So the portrait stays on the picture of the room
(`cp-15-view`, `cp-18-view`, `cp-19-page1`). In a battle it is taken away
(`a2e0`, CD `9840`); what it leaves behind is under "After a talk in a
battle" below.

- **The head goes on moving.** `a537` is not called, so the timer task `a454`
  stays; the memory of `cp-15-view` has `ds:4328` `0xd0` and the task's frame
  pointer set.
- **It stays a hit area.** The balloon's entry (`ds:2282`) is off, the
  portrait's (`ds:2290`, the rectangle of the sheet's animation header, copied
  at `9ce4`) and the view's (`ds:229e`) stay on (read from the memory of
  `cp-15-view` and `cp-18-view`). A click on the portrait opens its owner's
  talk again (`9f28`, CD `945b`). A click on the rest of the view draws the
  room again before the click is taken (`9efb -> 3065 -> 9cff`, CD `9447 ->
  2db1 -> 9215`), with its people and the first page of rows.
- **What takes it away** is whatever draws the view: the room drawing
  (`3065`, CD `2db1`: a view click, a period where `ds:4297` is set, WAIT),
  another room, the map and the other screens, a new talk that zooms. A page
  turned with " Others..." and a period that draws no room leave it.

The engine redrew the room without the portrait. On the DOS releases it now
keeps the head's sheet and draws its rest frame over the room until the
original would draw the view again, and takes the two clicks. Its own redraws
(pressed rows, " Others...", the period's day counter) keep it. Against the
original, `cp-19-page1` differs in no pixel of the view and `cp-15-view` only
under the pointer. `check_floppy_people_drawing.py follower-talk` compares
those pictures and `follower-portrait` walks the clicks and a period; both
fail on the engine as it was.

Not built: the idle movement of the head that stays (in `cp-18-view` eyes
and mouth have moved on; since 2026-12-24 the engine moves a silent face while
its talk is open, "Faces and their sets", and after the close leaves it on the
frame it showed), the pointer's shape
over the portrait, and the strip of a wider portrait that the original leaves
beside a narrower follower who talks next (by its code; not replayed). The
two clicks and the period were read in the original, not replayed. The DOS CD
has the same code; no CD picture of this was compared.

### The captain's threat is a companion's verb

The floppy talk menu is set up at `CS:9bb6`. For any speaker other than the
captain (record byte `0x0e` not 12), while the captain stands in the room
(`ds:12` bit 12) and is not overpowered (`ds:10a7` bit 4), the middle verb is
COMMAND1 `0x92`, `" OVERPOWER THE PRISONER "`, with callback `CS:a048`. This
test comes before the chief's GIVE ORDERS TO TROOP and the Fremen's
recruitment verb. The captain's own menu falls through to `" COME WITH ME "`.
The callback sets the speaker's bit in `ds:ee` (every chief speaks through
record 15) and, the first time, takes `0x29` from the troop's motivation and
from `ds:ed`; a negative result sets occupation bit `0x10` and `ds:10a7` bit
4. The DOS CD has the same code at `seg000:90bd-90d7` and `9584-95be`.

The engine had put the verb in the captain's own menu, where only one
threat was ever possible, so a captain with motivation `0x29` or more could
not be overpowered at all.

No retained original save holds a captain, so one was staged: in a copy of
the held-fortress save, Harkonnen troop 31 (occupation `0xa0`, motivation
`0x46`) was linked into the place's chain and Jessica's and Chani's records
were put with Paul. This is a constructed state. The original executable,
replayed from it, greeted Paul in room 3 ("Come closer, you miserable rat,
and I'm going to chop you.") with the captain's menu reading `" TALK TO ME
" / " COME WITH ME " / STOP TALKING`. The room listed `Harkonnen Captain /
Fremen / Fremen Chief / Others...`, then `JESSICA / CHANI / Others...`.
Jessica's menu offered `" OVERPOWER THE PRISONER "`; she answered "I can't
overpower him alone. I need help." (`ds:ed` `0x1d`, `ds:ee` `0x0002`).
`scripts/check_floppy_room_people.py captain` applies the same patch to the
hash-checked save and repeats the clicks. The staged `captain` story setup
used by `scripts/check_raids.sh` now brings Gurney along on both DOS releases.
A chief or a Fremen as the speaker, and a natural arrival at a beaten
captain, were not replayed.

Each speaker's threat counts once: `CS:a054` tests the speaker's bit in
`ds:ee` before anything is taken. The list is cleared only where the room's
people are built (`CS:347f`, a rally's build included), which the close of a talk with a companion
who still follows does not do (see the next section); in the replay `ds:ee`
was still `0x0002` after Jessica's talk had closed. The engine cleared it
after every talk, so one companion asked twice overpowered the captain
alone. It now keeps the list wherever the original keeps the room's
people. The threat's answer is presented like the other verbs' answers
(`CS:a078 -> a1bf -> a79b`) and leaves the speaker's topic where it was;
the engine closed the talk after it and now goes on with the topic.
`check_floppy_room_people.py captain-twice` asks Jessica twice and
`captain-fremen` lets the freed slaves make the threat; neither sequence
was replayed in the original.

### Which page of room rows returns after a talk

The page of the room menu is its skip byte `ds:2599`. It is cleared only
when the room records are built again (`CS:31a2`). Every talk closes
through the talk menu's close callback, `CS:a278`:

- The view was zoomed on a speaker who stands in the room (`ds:42fb` bit 7,
  set at `CS:3d97`, never during a battle): `a2e9 -> a319` builds the
  records again and the room is on its first page.
- Not zoomed, and the speaker still follows Paul (record flag `0x40`,
  `a2c5`): `jmp a130`. Nothing is rebuilt and the page stays.
- Not zoomed, and the speaker does not follow: `a2ce`, then `a319`, unless
  Paul is in a battle (`ds:2b`), where the page also stays.

An accepted recruitment builds the records at once (`CS:a0dd-a0e3`), and so
does leaving the troop map after GIVE ORDERS TO TROOP (`CS:5e64 -> 315a`).

Replays of the original show both outcomes. In the staged fortress replay
the companions stood on the second page (`JESSICA / CHANI / Others...`).
After Jessica's talk closed, by a click on the view, the second page was
still shown (`ds:42fb` 0, `ds:2599` still `0x10`) and a click on its second
row opened Chani. In the retained captures `palace-route/ch18` (Harah,
opened from the second page of the COMM room) and `smugglers/duncan-argue`
(Duncan, in a patched save) the speaker stands in the room (`ds:42fb`
`0x80`) and `ds:2599` is 0 after the talk: the first page.

The engine went back to the first page after every talk. On the DOS floppy
it now notes the page when a talk is opened from a room row and returns to
it by the rule above; a talk opened in any other way never does. The DOS CD's
close callback (`seg000:97cf`) has the same branches and follows the same rule.
`scripts/check_floppy_room_people.py page` replays the Duncan save: the
second page returns after Chani's talk and the first after Duncan's. Three
branches rest on the code only: the page kept during a battle, an accepted
STAY HERE, and a talk closed while no line is showing (`CS:9f1b`).

### The page of rows over a period and over a menu

The period handler draws the room again (`CS:3065`, CD `seg000:2db1`), and
with it the rows from their first page (`31a2`, CD `2efb`), only where
`ds:4297` (CD `473b`) is set (`CS:1ed3-1f12`, CD `1b90-1bcf`): the arrival,
the two battle cases and the change of place listed under "The slots last
until the room's people are built again". The builder of the records has
three other callers: the room drawing (`3177`), a rally (`a0e0`, CD `9623`),
the close of a talk that builds the room again (`a319`, CD `9879`), and a
landing (`43c5`, CD `4171`). The palace plan (CD `18ee`, menu `ds:2012`) and
the message list (CD `2898`, `ds:1fc2`) are menus pushed over the room's
rows; closing one (CD `19fc`, `29d4`) draws the picture again and leaves the
records. MASSIVE ATTACK (CD `7317-7391`) draws no room. WAIT and FIGHT ONE
DAY do (CD `0fa7 -> 189a -> 2db1`).

The engine drew the room after every period and every closed menu, which set
the page back to the first. On the DOS releases it now keeps the page unless
the original starts again, counts an arrival in room 1 of a battle as one,
and draws the room after FIGHT ONE DAY. `check_floppy_room_people.py
page-period` holds the second page over a period and over the palace plan and
fails on the engine as it was; `page-arrival` checks that an arrival still
brings the first page back. Only the code was read in the original; the
message list, MASSIVE ATTACK, FIGHT ONE DAY and the battle cases have no
check. The CD's music menu was not traced and still returns to the first page.

The change of place is a held fortress turning sietch in a period (above, "A
taken fortress turns sietch under Paul"). `check_floppy_room_people.py
page-conversion` and `conversion-room` walk staged states of the fortress save:
the rows start from their first page again, and Paul stands in room 2 where he
was in room 3. The code was read; the game was not run.

In the fortress replay Chani's answer was "This Harkonnen is really mad.";
her threat brought `ds:ed` to `0xf4`, `ds:ee` to `0x0082`, `ds:10a7` to
`0x30` and the troop's occupation to `0xb0`, and she said "We were enough
to handcuff him... he's yours now: you can question him." `Others...` then
led back to the first page. The original's picture after her success still
shows `" OVERPOWER THE PRISONER "` in her open menu: the verbs are chosen
when the menu is built, as the talk opens (`CS:9bb6`, called from `9ee7`,
and from `a10c` after an accepted recruitment). The engine chose the verb
again at every redraw, so the row turned into `" STAY HERE "` and a second
click there asked her to stay. It now keeps the verb chosen when the talk
opened; a second click repeats the handcuff line (`captain-twice`; that
second click was not replayed in the original). No other release was
replayed.

### The beaten captain names his fort and its direction

The captain's sentence 146 is "There is a fortress not very far `\x89`,
called `\x81`-`\x82`." When the talk with him opens, floppy `CS:9e18-9e51`
finds the nearest hidden fortress (`ds:e2`, `ds:e4`), or the one his troop
remembers (troop word `0x0c`), computes its compass eighth from Paul's
place (`CS:60d4`), stages that place for the conditions (`CS:35ca`), writes
its two names to name words 1 and 2 (`CS:3144`) and writes COMMAND1 `0xce`
("northwards") plus the eighth to name word 9, `ds:120a`.

The engine staged only the conditions, so the sentence kept the names of
the place Paul stood in. It also built name word 9 from `0xda`, the CD's
"northwards"; on the floppy `0xda` is a book topic and `0xdd` is "an orni".
The same wrong base was used for the nearest findable sietch (`CS:60bf`),
which the chiefs' sentence 345 reads. Both now use `0xce` on the DOS
floppy and on the Amiga (see the last paragraph of this section). Before, the staged replay printed "not very far an orni, called
Arrakeen-Ti..."; now it prints "not very far westwards, called
Arrakeen-Tabr."

In the original replay the word was `0xd4` (westwards) when his talk
opened and `0xd1` (south-eastwards) one game-time step later, and the
pictures read "south-eastwards, called Arrakeen-Tabr.", "There are 3 troops
there." and "It's a heavily defended fortress." The step explains it. The
period's events stage other places, so the time step keeps the place that
was staged before them and stages it again afterwards (`CS:1eaf` and
`1ec8-1ec9`; the DOS CD likewise, `seg000:1b6c` and `1b85-1b86`). Here that
place is the captain's fortress, and staging it writes name word 9 from the
eighth of its own nearest findable sietch (`CS:60bf-60c2`). Which of the two
directions a player sees depends on when the clock steps.

The engine staged the place Paul stands in after every period. A period
ending during the captain's talk therefore made him describe the fortress
Paul was in ("southwards", "There are 0 troops there.", "The fortress is not
well armed."), and his fort was not revealed. On both DOS releases the time
step now stages again the place staged before its events; the Amiga and the
Sega CD keep the earlier behaviour until their code is read. In nearly
every state that place is where Paul stands; it differs during a troop's
talk on the map and during the captain's. `check_floppy_room_people.py
captain-period` lets one period pass after his talk opens and reads the
three lines of the original's pictures. The CD was not run for this, and
sentence 345 itself was not replayed in either program.

The Amiga program has the same staging: `addi.w #$ce,d0` at 0cce0 in its
captain routine (0ccba-0ccf2) and `addi.w #$ce,d0` at 079ce in its
nearest-place pass, with COMMAND2 "northwards" at 0xce. The engine now takes
the captain's name block of `World::prepareCaptain` and the `0xce` base on
the Amiga too, so a staged Amiga captain says "There is a fortress not very
far westwards, called ..." where it said "an orni" before. The code was read
and the word the code computes was checked; the Amiga's pictures were not
compared with the original. The DOS CD stages the same words with the base
`0xda` (`seg000:9356-9367`). The engine had not written them on the CD, so the
direction left in name word 9 was that of the nearest findable sietch, seen
from the captain's fort; on the captain of the `captain` story setup (troop 41
at place 2) it said "south-eastwards" and now says "northwards" (the fort he
knows there is the one he stands in). On the captain staged in the held
fortress the CD says "westwards" (`cd-captain`), as the floppy does. The CD's
captain was not replayed in the original. The place-name rule that
re-names the place on the talk's close (`scene.cpp`) holds for both DOS
releases; its Amiga code was not read. `scripts/check_dos_recruit_and_range_rules.py
captain-amiga-direction` runs the staged Amiga save (SHA-256 checked) through
the captain's clicks.

### The nearest fort across the longitude seam

The beaten captain's fort is the nearest hidden fortress to the place where
he was beaten, or the one his troop remembers. The original's search (floppy
`CS:604a-6064`; CD `5299-52a0` and Amiga `07926-0792e` have the same 16-bit
code) takes the longitude difference as a 16-bit value (`mov cx,[si+2]; sub
cx,dx; jns; neg cx`), then keeps the high byte of that absolute value
(`mov cl,ch; xor ch,ch`), and the larger of it and the latitude difference
counts. The longitude goes round the planet, so a fort across the seam is a
short way off.

The engine took `ABS()` of the plain int difference, so such a fort was
counted at its unwrapped distance. On a staged save (the held-fortress save,
place 35 current, the captain knowing Tsympo-Clam, troop 31's remembered place
word `0x0c` = place 35), the original's arithmetic gives distance 14 for the
fort at place 31, and sentence 146 with the reveal follows. The engine gave
distance 32 and said "In this area, there are no fortresses that you don't
know yet" (sentence 145). The original's result comes from an 8086 interpreter
run of CS:6025 on captured memory, which reproduces the captures at
checkpoints cp-19 and cp-21; the original program was not run on this save.
Over saves the reviewers had, 45, 36 and 31 of 350 slot results differed
(new game, day-38 save, chapter-18 save), and the nearest findable sietch,
used by sentences 345 and 346, differed at places 26, 27 and 69. None of the
retained raid saves changed a decision.

The engine now takes the difference as an `int16` before `ABS()`, as
`battle.cpp` already did. Other searches over longitude differences were read
and not changed: `story_scene.cpp` (the stock search) and `world.cpp` (the
nearest place, and `cellDistance`) already cast the difference to `int16`;
`troops.cpp` (the march step) and `map.cpp` (facing) use a signed 16-bit
difference. The comparison with the original was made by reading their code,
not by running each search.

`scripts/check_dos_recruit_and_range_rules.py captain-seam` stages the save
from the held-fortress save (SHA-256 checked) with the same bytes as the
state above and walks to the captain. Not established: the CD and the Amiga
searches were not replayed; the staged state is constructed, not one that the
original reached in play.

The same staging feeds the raids: `World::raidSource` and `pickRaidTarget`
read the nearest forts (`ds:dc/de`, `ds:e2/e4`), so a fort across the seam can
now be the one that raids a sietch, and the campaign bot, which asks
`raidSource` where its soldiers and miners are safe, takes other paths.

**The campaign bot after this change.** `scripts/check_speedrun.sh campaign`
then failed on the CD with seed 1 (5 forts left on day 118). A build with only
this line put back gave the bot log of the engine from before the change, line
for line. The raids are the original's rule; the bot was at fault. It never
gave a new job to a troop freed after its capture (occupation `0x22`, `75af`),
so its army ran short and, after a lost defence, stayed empty. When no free
army is strong enough for the weakest fort, it now gives those troops SPECIALIZE
IN ARMY in their popup. Measured with seeds 1-12 on the floppy and the CD (24
runs): a `BLOCKED` line in 5 runs on the engine from before this line's change,
7 with it and the old bot, 1 with the new bot (CD seed 2, which still ends the
campaign after a reload). The full game, seeds 1-6 (12 runs), stays fragile:
see the note under "The speedrun check".

### The DOS CD has the same room rules

The CD's code was compared with the floppy's instruction by instruction. These
rules are the same apart from data addresses and the numbers below:

| Rule | Floppy `CS` | CD `seg000` |
|---|---|---|
| Builder of a room's people | `3334` | `3090` |
| Captain's and smuggler's records cleared first | `33d5` | `3131` |
| Classifier of a troop, slot counter, prospectors' slot | `3412-3499` | `316e-31f5` |
| Names of the chiefs' rows | `3386-33c2` | `30e2-311e` |
| Troop behind a chief | `768f-7698` | `68f5-68fe` |
| Arrival of a troop flags a redraw | `90c5-90f3` | `83c9-83f7` |
| End of a battle flags a redraw | `1f49-1f55` | `1c06-1c12` |
| A raid begins the battle around Paul | `2318-232b` | `2000-2013` |
| A whole day of fighting and a wait draw the room at their end | `131f-136d`, `138b-139d`, `139f` | `0f48-0fa7`, `0fc5-0fd7`, `0fd9` |
| A fortress turns sietch under Paul | `7b90-7baf`, `7b49` | `6e28-6e47`, `6de1` |
| WORK FOR ME: refusal, rally, new room records | `a0b7`, `a0dd-a10c` | `95fa`, `9620-964f` |
| Threat | `a048` | `9584-95be` |
| Verb of the other speakers, chosen when the talk opens | `9bb6-9bf5`, from `9ee7` | `90bd-90fc`, from `9409` |
| `" RALLY ME "` once Paul has met Stilgar | `9be6-9bed` | `90ed-90f4` |
| Close of a talk, page of rows | `a278`, `31a2` (`ds:2599`) | `97cf`, `2efb` (`ds:1f0f`) |
| Captain's sentence | `9e40-9e51` | `9356-9367` |

The numbers:

- A person row's `COMMAND` id is the character plus `0x78`; the floppy adds
  `0x6e` (`3375`, CD `30d1`). So Harah, the captain, the smuggler and the
  Fremen are `0x80`, `0x84`, `0x85` and `0x86` (floppy `0x76`, `0x7a-0x7c`),
  the chiefs `0x87` (first) to `0x8e` (eighth) and the prospectors' chief
  `0x8f` (floppy `0x7d-0x85`).
- The verbs' ids are `0x9c` (threat), `0x93` (GIVE ORDERS) and `0x96` (WORK
  FOR ME; `0x97` RALLY ME); the floppy has `0x92`, `0x89` and `0x8c`
  (`0x8d`).
- The captain's direction words start at `0xda`; the floppy's at `0xce`.

The engine looks the rows and verbs up by their text, so only the last number
is in the code.

The verb answers leave the talk's topic cursor alone as on the floppy: `TALK
TO ME` reads and writes `ds:47ba` (`9486-94a5`), and `95c1-9652` and
`9584-95be` do not write it, nor does the line walk they call (`9f9e`, which
keeps its place in `ds:477c`). The engine now goes on with the topic after an
accepted or refused recruitment and after a threat, and after COME WITH ME and
STAY HERE, whose callbacks (`9533-956c`, `95e2-961a`) do not write it either.
The CD also counts
`ds:47dc` for the threat's line (`95b7`); its readers number the line's voice
(`a6f1`); the engine's voice takes that numbering from the line's group, 16.

What the engine did on the CD before: it listed at most four chiefs in a
sietch, listed troops in a battle that the original does not show, left a taken
fortress empty (with the troops held in its room 3), could open another
troop's orders, put the threat in the captain's own menu, where one threat was
all there was, cleared the list of threats after every talk, named the wrong
direction for the captain's fort, returned to the first page of rows after
every talk, ended the talk after a threat, a recruitment, COME WITH ME or
STAY HERE, and offered `" WORK FOR ME "` where Paul had met Stilgar.

**What was run (none of it in the original program).**

- The original's CD builder (`seg000:3090`), run by itself in a CPU emulator on
  states the engine saved in campaign seeds 1-12, scenes and the palace plan
  left out, travelling companions' records first moved to Paul. With a
  temporary build that classified anew at every draw, all 11,481 CD states list
  the same rows in the same order, and the floppy's builder all 6,113 states of
  seeds 1-6. With the build kept between redraws, as the engine and the
  original keep it, 32 CD and 8 floppy states differ from a fresh
  classification, all in a sietch's room 2; they were not traced one by one.
  Before this change the CD builder listed other people in 165 of 5,782 states
  of the engine (another set of states, which also held the check scripts').
- The CD engine on a constructed fortress (a temporary story setup, not in the
  repository): two chiefs in room 2, each with his own troop's orders; in room 3
  the captain, the Fremen and, on the next page, the held chief; a companion's
  threat counted once, the Fremen's then overpowered him and the Fremen's topic
  went on; the captain named a direction; WORK FOR ME turned the menu to GIVE
  ORDERS and the topic went on; the companions' page stayed after a companion's
  talk.
- `scripts/check_raids.sh` (the captain case on both releases) and the other
  `check_*.sh` scripts, the floppy's focused checks, `dune_regress.py verify`
  (no picture changed against the engine before), the campaign bot with seeds
  1-12 on the CD and 1-6 on the floppy, and the full game with seeds 1-6 on the
  CD. The bot reached the same day, charisma and troop count in every run as
  the engine before; seeds 3, 5 and 6 of the full game stop on both. Not run:
  the floppy checks for the COMM reply scan, the desert viewport and the panel
  fold campaign (they need retained original saves and frames), the IPA
  preflight and `check_map_troops.sh` (no fixture save; it skips itself).

The checks for this section on the CD are the `cd-*` cases of
`scripts/check_floppy_room_people.py` (twenty-two walks of the CD engine on
constructed CD saves, with the CD's own scripts in
`tests/regression/cd-room-people-*.script`) and
`scripts/check_floppy_room_people_original.py --release cd` (the original CD
routines on the same states). The arrival with room 2 shown and the end of a
battle are walked by `cd-chiefs-arrival-room` and `cd-captain-battle-end`; the
latter's state, a battle with Paul in room 3, is one the game does not make.
The floppy's battle cases and `chiefs-tap` have `cd-` twins (`cd-battle-*`,
`cd-fight-day`, `cd-chiefs-tap`). The arrival in a battle, the raid, a whole
day of fighting and the redraw of a wait were also run in the original's CD
routines, by themselves.

**Only read:** the close of a talk while travelling, and in the original the
close of a talk during a battle (`cd-battle-arrival-kept` walks the engine's).
No CD picture of any of these rooms was compared with the original.

**The floppy's other talk rules** are on the CD too (2026-12-24), where the CD
code reads the same. Besides `" RALLY ME "` and the topic after COME WITH ME
and STAY HERE (above), with which both count `ds:1b`:

| Rule | Floppy `CS` | CD `seg000` |
|---|---|---|
| A new follower is seated when the talk closes | `a0c5`, `a278` | `9608`, `97cf`, `9825` |
| No zoom and the people kept for a speaker without a marker (ordinary speakers only) | `3d68-3d97` | `3af9-3b28` |
| No spice shipment on a redraw | `384f` | `35ad` |
| Bargaining count and listener cleared on the return to the room | `3065-30bd` | `2db1-2e07` |
| Lines of the start-up phase triggers stay said | | original CD new-game save |

The recruitment goes through the same routine as COME WITH ME and counts
`ds:1b` too (`CS:a0ab`, CD `95ee`); the engine does not count it, on either
release. Nothing can tell the difference: the only lines that read the counter
are in lists 5 and 6 of characters 0, 2 and 4 (dialogue dumps of both
releases), a new talk and TALK TO ME clear it (`CS:9f47`, CD `947a`), and no
other instruction that names its address was found in either program.

**Not switched on the CD**: the zoom drawn once a talk (`3af9`, `3b03`,
ds:47a4; see "The floppy zooms once a talk" above, where the captures of the
CD's day one show another picture). The rule is still floppy only.

One difference stays: the shipment's test of the agreed amount also takes
ds:1158 on the CD (`35cf-35d6`; floppy `3871-3876` tests ds:c0 alone).
`scripts/check_cd_talk_rules.py` runs the engine on the original CD program's
new-game save: `startup` compares the said bits of the two book lines (the
engine had loaded the dialogue again after the triggers and cleared them);
`verbs` patches the save into a sietch and reads `" RALLY ME "`, the topic
after COME WITH ME and the room behind the follower. The verbs' expectations
rest on the code, which was read; no CD talk was replayed in the original.
The floppy balloons' line count stays floppy only; the CD completes its own
old journals in its own way ("The DOS CD's book and journal"). The `dosFloppy()` tests in `story.cpp` (the
shipments' random draws and replies) were not reviewed.

**People travelling with Paul and their records** (read, not built,
2026-12-24). The original's room rows list only the records that match Paul's
place (floppy `335d`, then followers with flag 0x40, `33c4`), and its standing
figures are ds:12 XOR ds:10 (`4014-401c`). That works because it rewrites
every follower's record as Paul moves: floppy `431d-432e` writes the new room
and place into the records with flag 0x40, called from the arrival (`42b1`)
and the change of room (`5529`). The engine does not rewrite them as it goes
(only a save made in the open desert gets the new position); it lists a
traveller by his ds:10 bit instead (`World::peopleInRoom`). Listing only
matching records without that rewrite would drop companions' rows, so both
rules are left. A difference was seen only on the patched rescue save, where
Stilgar travels and his record stayed at the palace.

## The compass in a battle (2026-12-23)

- **The rule.** While Paul is in a battle (ds:2b != 0) the original's compass
  box is blank, in a talk too, and none of its elements moves him. All four
  releases have the same routine: it tests the battle flag first and then
  copies the blank list of five elements, whose handlers are a bare return.

  | Release | Test of the flag | Blank list | Handler |
  |---|---|---|---|
  | DOS floppy | CS:329F, to 32BE | ds:23B0 | 133D |
  | DOS CD | seg000:2FFB, to 301A | ds:1D1E | seg000:0F66 |
  | Amiga | hunk 0 45F0, to 4618 | 1CECE | 1BEC |
  | Sega CD (USA) | sub-CPU F0AC, to F0D8 | 7EF2 | AA4E |

  The rects are (262,168)-(263,169), (258,172)-(266,182), (270,170)-(279,182),
  (283,172)-(291,182) and (266,186)-(291,191): the last four lie over the
  arrows. This was read from the programs, not replayed in them.
- **Keys and taps.** The original's way from an arrow key to a compass press
  was not found (the floppy's keyboard interrupt, CS:E9A0, keeps key states in
  a table at ds:F2C8). In the engine the arrow keys and taps on the view stand
  for the compass arrows, so in a battle they do nothing either.
- **The fault before.** The box was blank, but its arrows still took clicks: a
  left-arrow click walked Paul out of a battle into the desert, the arrow keys
  took him there and back, and in a talk the arrows were lit and ended it.
- **Engine.** `roomNav` lights no exit in a battle, in rooms and in talks.
  `panelAction` ignores the four arrows, whether they come from a click, a key
  or a tap on the view. During a talk a click on the box does nothing and the
  talk goes on; a tap on the view still turns the page. The battle's rows
  (MASSIVE ATTACK, FIGHT FOR A WHOLE DAY, CALL A WORM), the people, the map,
  the book and the options are as before, and the compass works again when the
  battle is over.
- **Checks.** `scripts/check_floppy_battle_compass.py` loads the held-fort save
  with ds:2b set to 1, a state no original play makes. The expectations come
  from the code above, the engine's log and the pictures (the box is one
  colour, or has its arrows). `front` and `talk` fail on the engine before the
  change and pass after it; `over` passes on both.
- **Automated players.** `speedrunEnterRoom` does not use the compass in a
  battle; without an arrow to press it changes the room directly, which it logs
  as "assisted room entry". `speedrunFight` shows room 3 directly to speak to a
  captain. The original has no such way out of room 1, so these are aids of the
  bot, not moves of a player. The floppy campaign with seed 1 ends the same
  before and after the change (15 forts, 79 reloads).
- **Not checked.** No battle was run on the Amiga or the Sega CD, and no talk in
  a battle on the CD.

**A door a line opens** (2026-12-24). The line's event takes effect as the
line is shown (floppy `A866-A8B3`, CD `A03F`). Three phase callbacks open a
door and jump to the compass redraw (CD `2FFB`, floppy `329F`): phase 8 (CD
`102C`, floppy `13F2`, the passage to room 12), phase 0x1c (CD `10AF`, floppy
`1476`) and phase 0x54 (CD `1193`, floppy `155C`, the greenhouse). So
Jessica's "There is a hidden door on the left" (entry 522, action 12) lights
the left arrow under the balloon (capture ch03 c3-27-feel2). Phase 0xc opens
the communication room's doors without a redraw, and the compass stays as it
was (c3-31-talkj). The engine drew the talk before it applied the event, so a
capture run kept the old compass until the next step (a running game redrew it
with the talking animation). On DOS a talk is now drawn again after those
three phases. Phase 8 is compared with the capture
(`check_floppy_people_drawing.py hidden-door`, from a patched save); 0x1c and
0x54 are read, not run.

## How a DOS talk ends (2026-12-24)

The rules below are for the DOS floppy and CD. They were read in both
programs, which were not run for them. `scripts/check_talk_rules.py` walks each
one in the engine (the cases and their `cd-` twins); all of them fail on the
engine as it was. The Amiga and the Sega CD keep their behaviour.

### TALK TO ME with no line left

TALK TO ME (`CS:9f3f`, CD `seg000:9472`) walks the speaker's lists on from
where the talk stands. When there is no further line, only speaker 13, the
smuggler, starts again (`9f83-9f8a`, CD `94b9-94be`); for everybody else the
talk closes as STOP TALKING closes it (`cd2b`, CD `d2e2`). The engine kept the
speaker up and started his list again on the next TALK TO ME.

### A click under a message of the communication room

The view is the only hit area under a message, and its handler is the
" Viewed" row's (`CS:9efb -> 2c89` while `ds:4300` is set, CD `941d -> 2993`,
`ds:47a9`). No sentence of a message has a page break in either release's
dialogue file, and nothing that pages a longer message was found. The engine
shows the rest of a text that does not fit one balloon first, then takes the
click as " Viewed". It answered the click as a page turn and left the message
screen with its rows.

### A line that brings a scene

A scene is started by the line that brings it (`CS:1b06`, CD `1771`, called
from the chapter callbacks at `1408`, `150a` and `1567` and from dialogue
action 3, `a9fe`): the line stays up, " Continue..." is the row and the
speaker's other lines are not offered. The engine waited for one more press on
TALK TO ME. The routine draws no panel, so the compass stays as the talk had it
(`c3-31-talkj` of the chapter captures).

It stays so through the scene until a step draws a room with its panel: a shot
(action 00, or 09 through its transition) or action 02 (CD `13db -> 2db1`).
A talk (`13e4`) and the kiss's two shots (`1422`, `1442`, which draw the view
through `37b2`) draw no compass. The gathering scene starts with a shot, so it
goes dark at once; the love scene starts with Chani's line, and the compass is
lit under it and both kisses and dark from the next line on (`chapters/ch11`,
c11-40-c4 to c11-40-c7). The engine had blanked it from the first step. The
routines of actions 07 and 08 were not read; their scene has had its shots by
then. The Amiga and the Sega CD blank it for the whole scene, as before. Run:
`scripts/check_love_scene.py`, floppy and CD.

Lit or dark, the compass does nothing while the scene runs (`ds:4774`, floppy
`ds:42d0`): a click goes to the scene wherever it lands (CD `d89b-d8ab`, floppy
`d288-d29b`), so no compass, head, book or row record is dispatched. The CD
alone looks first whether it is on " WHAT ? " under a talk (`1707-1717`). The
engine had taken the panel's taps and the arrow keys in a scene: under the
first kiss the down arrow walked Paul a step while the scene went on. On the
DOS releases every click now continues the scene and the arrow keys do
nothing; the Amiga and the Sega CD are unchanged.

### After a talk in a battle

In a battle (`ds:2b`) the close takes the portrait off the view (`a2e0`, CD
`9840`) and draws no room. It switches off the balloon's area only, so the
portrait's (`9f28`) and the view's (`9efb`) stay, as after a companion's talk:
a click where the portrait was opens the talk again, any other click on the
view draws the room, which builds its people (`9efb -> 3065`), and then
counts. This rests on the code; that the portrait's area is still hit there is
inferred: of the routines that switch areas off (`a346`, `a389`, `9875`), the
close in a battle runs only the balloon's.

### Companions who stay behind

Two bits of a character's record byte `0x0f` matter as Paul sets out from a
place by ornithopter or worm (`CS:4f5b -> 432f`, CD `474b -> 40d5`; not when he
is already travelling, `4f47` tests `ds:11d6`): `0x40` follows him, `0x02` does
not travel. With `ds:23` set to 7 the people here are asked for a line
(condition 85, "I'm staying here"), and every character with both bits then
leaves him (`4340-4352`, CD `40e6-40f8`). Leto, Jessica, Thufir and Duncan
hold bit `0x02` from the start, Harah from chapter 0x40; Chani loses it at
chapter 0x48, and Jessica and Thufir when the final attack begins (`8206`,
CD `74a2`). Duncan has no such line.

The line waits for no click: it is up while the talk's rows fold in (`cce4`,
about 0.6 s on the floppy) and the flight then takes the view. The engine
shows it for 650 ms. The routine also runs when a worm is called from the open
desert (`4709-4730` skips it only while Paul is already travelling). The
followers' records move with Paul (`40c3`), so one left there keeps that
position, and the next arrival walks a record that is not travelling to the
nearest place (floppy `4279 -> 2488`, `2506-2535`; CD `221d`), where Paul can
find him again, after a walk out the place they walked out of. The engine does
the same. It had kept him with Paul, which could carry Jessica to a sietch where
her "Wait Paul, I want to stay here." (entry 756, room 3, mask 0x20) held Paul
for good. A save made that way still loads, so outside the palace the engine's
leave scan passes over a follower who cannot travel. On foot they follow Paul.
Checks: `scripts/check_talk_rules.py desert-departure` and `cd-desert-departure`
(a constructed state, both releases), `scripts/check_dos_room_line_again.py`.

## DOS CD: rules the floppy already has (2026-12-24)

- **Gurney's army training (CD 6c71-6c83, 7203-7210; floppy 79dd-79f4, 7f67).** The word at ds:101a (CD ds:101a, floppy the same) counts as Gurney's place only when its low byte is 0x80; the high byte is the place plus one, and the result is kept at ds:473c (CD) or ds:4298 (floppy). A troop in military training at that place trains toward a mean of 160 and gets bit 0x08 of byte 0x11. The CD's code is the floppy's, instruction for instruction. The engine used the low byte alone on the CD, so a trainer never counted there. Now `World::militaryTraining` uses the word test on both DOS releases (`dos()`); the Amiga and the Sega CD keep the old test. Run: `scripts/check_cd_gurney_training.py` on the CD, with the CD's new-game save patched (Gurney and troop 1 at place 12, the clock at the last slot of day 1, and the clock run in real time): the trainer's bit is set in the engine after the change and was missing before it. The floppy's test is the same expression on that release, which was read, not run; the floppy's own check (`scripts/check_floppy_gurney_training.py`) needs a private probe that this tree does not hold.
- **The clock goes on while a room talk is open (CD).** The CD timer (`seg000:ef84-ef9b`) steps `ds:2` unless the byte `ds:2788` is set. The byte is raised by `seg000:b2b9` from the same five places as the floppy's `b19e` (CD `0ea6`, `177e`, `2c5d`, `aeec`, `b2aa`: the mirror, the scene, the dream, the book and the menu) and cleared by `b2be`. The pause box, two centred lines that wait for a key, also stops the clock and puts the byte back when it closes (CD `de8c-de8e`, `defd-defe`; floppy `d862`, `d8d8`). No talk calls any of these, so on the CD too the clock runs with a talk up, as the floppy's does. The engine restarted its period at every talk on the CD (`floppyRoomTalk` was floppy only); now `GameScreen::update` uses `dos()`, and the mirror, scene, dream, book and menu still pause as before. Run: `scripts/check_cd_talk_clock.py` on the CD's new game: the Duke's talk is kept up for 130 s and the time word must be at least 4 in the save (it was 2 before the change). The floppy's rule is the same expression on that release (read, and the floppy path is unchanged by the edit).
- **A Fremen chief's talk after a contact from the map (both DOS releases).** The expression also left out a chief's talk once `_troopFromMap` was set, to keep the clock still in a contact from the map. A contact is the troop popup, not a talk, and the flag is set by every `openTroop` (the contact and GIVE ORDERS TO TROOP alike) and never cleared, so after the first contact every later talk with a chief stopped the clock. The clause is gone. Run: `scripts/check_cd_talk_clock.py` on the CD, and on the floppy with `--game-data`: a troop is contacted with CONTACT FREMEN TROOPS, the contact closed, the chief in the sietch talked to for 75 s, and the time word of the saves before and after the talk must differ (it did not move on either release before the change).
- **Room taps on the DOS CD: the parked ornithopter, the UP exit and the people's box.** The CD's tap code in a room is the floppy's, with the same tests: the first parked orni's 78 x 60 area at its pad (CD `92ab-92c5`, floppy `9d95-9daf`), the UP exit when the tap misses it in room 1 above y 152 and not in the smugglers' den (CD `9263-927e` jumps to `3f15`, floppy `9d4d-9d68` to `4179`), and the gate `ds:11c9` (CD, `921e`) or `ds:11d6` (floppy, `9d08`) that skips the whole room tap while it is set. The people's box is 32 x 80 from the anchor plus (1, 1) on both (CD `9285-92a9`, floppy `9d6f-9d93`), whatever the sprite's size. The engine had the orni and the exit on the floppy only (`_world.dos()` now) and sized the CD's box by the frame; the Amiga and the Sega CD keep theirs. The palace front's pad is (202, 73) on the CD and (181, 73) on the floppy, as before. Run: `scripts/check_cd_room_taps.py` on the CD's new game: the tap at (250, 110) opens the cockpit ("Cockpit: select destination"), the tap at (100, 60) takes Paul into room 2, and the tap at (216, 123), 30 px right of and 70 px below the Duke's anchor (186, 53), answers with the Duke; before the change the three taps logged "-> nothing". The gate `ds:11c9` is checked for the orni and the exit only; the CD also skips the people's taps under it (CD `921e`), which the engine does not (not changed here).
- **Steering bands beside the cockpit window (DOS CD).** The CD's cursor routine (`seg000:dc74-dcdc`) is the floppy's (`d631-d69c`): inside the window's vertical range a pointer for the left arrow when the point is up to 49 px left of the window, and for the right arrow up to 49 px right; inside its horizontal range a pointer for the up arrow when the point is up to 24 px above and for the down arrow up to 24 px below. A click on a band goes through the CD's dispatch (`seg000:d694`, which picks the nav arrow from the cursor id in `ds:2582`), as the floppy's does (`d093`). The engine's `cockpitArrow` gave the bands to the floppy and the Amiga only; it now gives them to the DOS CD too (`dos()`), and the Sega CD still has none. Run: `scripts/check_cd_cockpit_bands.py` on the CD with the developer key `dune_test_cockpit=1`: a click 30 px left of the window (81-241 x 45-134) and then 10 px above it each scroll the map; the window's pixels changed in both cases after the change and did not before. The cursor routine first reads `ds:4723` (`dc77`, the floppy's `ds:427f` at `d634`) and leaves the bands out while it is set. That is so only while the button holds the frame in the small 140 x 24 map (set at `597d`, moved at `59c1-5a00`, cleared at the release, `599f-59a1`; floppy `672d`, `6751`, `6771`), so it never applies to a click on a band and the engine leaves it out.
- **The idle timer on the DOS CD: release and held button (CD `db4c-db66`, `d87d-d897`).** The floppy restamps the room's idle time on a button change, release included (`d532-d54f` change flags, `d26a-d284` restamp), and refreshes it on every poll while a button is held (`d26e-d287`). The CD's change flags (`db4c`) and restamp (`d87d`, `d893-d897` stores the clock in `ds:dc5a`) are the same, so the engine now uses `dos()` for both (`scene.cpp` `dosMouseEdge`, `story_scene.cpp` `checkIdle`). The Amiga and the Sega CD keep theirs. Run: `DUNE_DATA_FLOPPY=<CD folder> sh scripts/check_floppy_vision_input_idle.sh left` (and `held-left`, `right`): a queued dream from an absent sender must start after the release (the threshold is 2247 ms). On the CD before the change the dream came at about 2.7 s, before the checkpoint at 2.9 s, and failed; after it the dream comes after the release and the check passes. The floppy's runs are unchanged by the edit (same expression) and were not repeated here.
- **TAKE AN ORNITHOPTER on the DOS CD's flat map (CD `8795-87c3`, floppy `948f-94bd`).** Both greys the row when `ds:08` is `0xff` (the desert), or when `ds:08` is 0x20 or more (a palace or village) and `ds:0b` (the room) is 3 or more. The CD's tests are the floppy's; the engine had them on the floppy only, so the throne room's map (room 10 of the palace) offered a takeoff the original refuses. Now `dos()` decides, and the Amiga and the Sega CD keep theirs. Run: `scripts/check_cd_map_takeoff.py` on the CD's new game, the map opened from the throne room, compared with the original's picture `cd-regression-original/cd-after-touch.png` on the row only (96-224 x 183-191, at VGA's 6-bit colours, since the engine's palette differs by one unit in 8 bits): 564 of 3072 bytes differed before the change and none after. The rest of that picture (its map colours and the signs' places) is another job and was not compared.
- **Troop popup ids (map.cpp, both DOS releases).** The original's popup asks for 1-based COMMAND ids and the engine's table is 0-based, so every id it passed was one too high. The CD's popup (seg000:7919-7983) asks for 0x3A "Settled in" or 0x3B "Going to" for a moving troop, then the job line (0x3C, the template), and the status 0x3F "Repairing" (bit 0x200 of word 0x10) or 0x40 "Inactive" (bit 0x100 clear, or speech bits 0x30). The floppy's popup (863f-86da) asks for 0x30, 0x31, 0x35 and 0x36. The CD's table in DUNE.DAT, 0-based: Settled in 0x39, Going to 0x3A, template 0x3B, Repairing 0x3E, Inactive 0x3F, Captured 0x40. The floppy's COMMAND1.HSQ: Settled in 0x2F, Going to 0x30, template 0x31, Repairing 0x34, Inactive 0x35, Captured 0x36. The engine now uses these 0-based indices on the two DOS releases; the Amiga and the Sega CD keep theirs (not checked). Run: `scripts/check_troop_popup_ids.py` reads the strings from the data and the ids from map.cpp (it fails on the old source and passes now). No picture of the popup was found in the captures, so the emulator was not run for it.
- **The popup's job and men are one string** (floppy 8672-8675, 0x32; CD 794c-794f, 0x3c): "\x84\r\x91<0 men  Motiv. \x916%", the job's name, a new line 7 rows down, ds:3c (the men in tens) followed by "0", and ds:36. The engine takes the words between the two numbers from it and draws the two lines, on the two DOS releases; it had drawn one English line that ran past the box. It prints the troop record's motivation where the original prints ds:36, the figure 6efd derives from it (read, not run; not changed). The CD's troop figures are not on the engine's flat map, so this popup was run on the floppy only.

## Which screen is up: `ds:fb` (2026-12-24)

- **The byte.** `ds:fb` is negative (0x80-0xff) while the map, the globe or a
  troop's orders are on screen, and positive in a room, the cockpit and the
  flight. SEE DUNE MAP and the way back negate it (floppy `CS:1bc2`, then `jns` to
  the room or `67c5`, the map; CD `seg000:186e`). GIVE ORDERS in a room opens the
  map with the orders over it and inverts the byte (floppy `67bb`, CD `5a10`), so
  each of them leaves the number one higher. The original's captures of chapters
  1, 2 and 8 show both: 1, 0xff, 1 for the map and 1, 0xfe, 2, 0xfd, 3 for orders.
  A load keeps the byte of the screen it was made from (floppy `b2aa`, `b2db`).
- **Who reads it.** Besides the code, 17 talk conditions on the floppy: 530-536 and
  624 need the map, 537-543, 621 and 622 a room. 21 on the CD: 532-538 and 626
  need the map; 539-545, 600-602, 607, 623 and 624 a room. A troop's report ends in
  "Equipment:" and a row of dashes with the first group and before it with the
  second. "There is a sietch not far from here", " very near" and, on the CD, four
  lines of a chief in a battle ("we have nearly routed the Harkonnens already",
  "the battle has been very close", "our troops are suffering severe losses" and
  "My men are highly motivated") need a room.
- **The engine** never wrote the byte, and a new game starts with it negative. So a
  troop gave the map's report in a room, with an empty equipment list, the chiefs
  never told Paul of a hidden sietch nearby ("Would you like me to repeat what I
  said" came instead), and the other lines that need a room could not be spoken
  either. The DOS releases now keep it as the original does. The number behind the sign was not compared with the original
  over a whole game. The Amiga and the Sega CD are unchanged and were not looked at.
- **Run:** `check_floppy_balloon_text.py room-report` (a save made on the globe; the
  balloon equals the original's capture c2-07-talk4 in every pixel, and the hint
  "There is a sietch not far from here eastwards" is the original's text at
  c2-09-talk6), `map-report` and `cd-map-report` (a new game; the same troop on the
  map, then in the room). All three fail on the engine before. The CD's battle lines
  were found in the conditions; no walk hears them yet.

## The transitions between pictures (2026-12-24)

Built for the DOS floppy and CD. The game code and the video drivers were read
for both; the original was not run for this section. Both drivers have the
same code for every effect below but the panel fold's step. The Amiga and the
Sega CD keep their behaviour.

| Effect | Driver | Floppy | CD |
| --- | --- | --- | --- |
| 0x06, six mosaic passes | DUNEVGA 2cf3, DNVGA 2e53 | dream: `2f4c`, `2f46` | dream: `2c92`, `2c8a` |
| 0x0e, page curl | 2871, 29d1 | book: `afe6` | book: `b036` |
| 0x10, 4x4 to black and back | 2b63, 2cc3 | view: `30bb-30f7` | view: `2e05-2e44` |
| 0x26 and 0x28, glances | 2d27 and 2d3f, 2e87 and 2e9f | idle: `2e15-2e89` | idle: `2b2a-2b9e` |
| Panel fold | D2 0x14, one call | `cce4-cd02` | D2 0x18, a step a call: `d280-d2bc` |

### Into the open and indoors (effect 0x10)

At every present of a room the original compares "this view drew a sky"
(floppy ds:423b, CD ds:46df) with the value of the present before (ds:423c,
ds:46e0) and shows the view through effect 0x10 where they differ: 16
retraces to black, the palette, 16 back. The draws that set the flag (floppy
`3b13`, CD `388d`) are the desert, any place's room 1, the palace balcony and
room 0x1005 (floppy `3c5c-3c90`, CD `39ec-3a20`). The present of a night attack
(ds:2b) clears the flag and compares nothing (`3093-30ae`, CD `2dda-2df8`).
Inside another transition nothing extra is shown (`30e9-30f0`, CD
`2e36-2e3d`). A scene keeps the flag over itself (floppy `1ad7`/`1b1c`, CD
`1742`/`1787`). The CD's arrival video takes the compared value down by one
(`48d1`), which forces the effect. A village has one room, so no walk there
dissolves. The value compared with is not saved: a load from the globe goes
back to the map (floppy `b2e0` -> `b99d`), and leaving the map compares the
loaded view with the one seen before the load. Scene action 9 (floppy `1835-183a`, CD `148d-1495`) uses effect
0x10 whatever the sky, and so does the engine; only the script at cs:128f
uses it, for its second shot of room 2.
`scripts/check_dos_view_dissolve.py`.

### The dream (effect 0x06)

2x2, 4x4 and 8x8 blocks of the old picture, the new palette, 8x8, 4x4 and 2x2
blocks of the new one, each pass at least 36 ticks. It brings the dream and
takes it away again, on both releases. The new picture holds the dream's line
(floppy `2f54` -> `a195`, CD `2c9a` -> `96d8`), so the line comes through the
effect and leaves through it; only the voice and the lips start afterwards.
The engine does the same. `scripts/check_dos_dream_mosaic.py`.

### The idle glances (effects 0x28 and 0x26)

While an absent sender's message waits: 0x28 from 0x32 to 0x95 idle ticks,
0x26 from 0xfa to 0x15d, the dream at 0x1c2, on both releases. In a battle
(ds:2b) there is no glance and the dream comes at 0x32 (floppy `2e5b-2e60`, CD
`2b70-2b75`): the check runs while the room's menu is current, which it is in
a battle too (read only; the engine's state for the check is constructed).
`scripts/check_dos_vision_glance.py`.

### The panel fold

A push or a pop of the command panel's menu sets ds:fed6 (CD dce6): floppy
`2cb8`, `2cd6`, `6a78`, `9c13`, `cd2b`, `cd61`, `cd6f`; CD `d31d`, called from
`29c1`, `29e5`, `5cda`, `911a`, `d2e2`, `d323` and `d32f`. The next draw of
the panel folds: the hands close (two steps, ten ticks apart), 17 frames fold
the old menu into the new one (floppy: two retraces each; CD: six ticks each),
the hands open. The CD asks for nothing while a video is open, and a full
transition or a room present drops the request.

The engine folds when a talk opens, closes or changes its verbs, when a
troop's menus open, at the ornithopter's cockpit (also the worm's) and its
Cancel, at LOAD GAME, the game menu's Cancels and the "NO" of EXIT GAME, at
the palace plan and its Done, and in the communication room when the list of
senders opens (CD `289e` -> `d323`), at its Cancel (CD `29e5-29e8`, floppy
`2cd6-2cdb`) and after " Viewed" unless somebody speaks up (CD `29c1-29d1`,
floppy `2c9f-2cdb`). SAVE GAME's push asks for none (`b171`). Not traced to
the engine, and without a fold there: the other cabin menus of a flight, the
push of the options and exit menus, and the remaining callers.
`scripts/check_dos_panel_fold.py`.

### A page of the book

At every change of page the open book on the panel flips: ICONES 10 and 11 at
(27,158), ten ticks each, the other way round going back (floppy `b132-b16e`,
CD `b1af-b1eb`). Then the running sound stops, effect 2 plays (SD2 / SN2) and
effect 0x0e curls the page: 58 steps of 8 pixels, one a retrace. A turn
forward shows the back of the old page on the flap, a turn back that of the
new one. From the cover it goes forward, to the cover back; a topic chosen
inside the book goes back to the cover and forward again; past the last page
it turns once more, and nothing turns after that. The engine keeps its own
division into pages and the taps on the halves of a page, which turn the same
way. `scripts/check_dos_book_turn.py`.

On the floppy the turn past the last page is different (`afb3-afd1`): it sets
the past-the-end bit, draws into the next picture the hour's sky and sheet
0x2d (INTDS) at row 60 with CREDITS loaded (`0a1f` -> `0a13`, `0810`), starts
WORMSUIT if music plays and adds a task (`0b06`, every 6 ticks, 30 ms) that
rolls the production credits up a pixel at a time, then curls: the last page
uncovers the credits. A topic or a turn back stops them. The engine does the
same on the floppy.

The book's block of the panel: the two pages (21,161)-(42,186) and
(43,161)-(63,186) turn back and on (floppy `af74`, `af62`; CD `afc7`,
`afb5`), and the rest of (0,154)-(92,200) closes the book (floppy `b116`, CD
`b18b`).

## The CD's voices (2026-12-24)

Read from DNCDPRG.EXE and DUNE.DAT. The engine side is `voices.cpp` (the names,
plain values only), `scene_voice.cpp` (when a line is spoken and how its words
are shown) and `Speech` in `sound.cpp` (the channel). The floppy, the Amiga and
the Sega CD have no voices and were not changed.

### The file of a line

- **Name** (`a6cc-a75b`, `a8bc-a90a`): `P<L>\P<L><hhh><I or O><take>.VOC`.
  `<L>` is `A` plus the speaker, at most 14 (the chiefs, 15, use the Fremen's
  folder). `<hhh>` is the sentence's number, counted from one, less the base of
  that speaker's group; a line of group 16 (the messages among them)
  is its number less group 16's base plus 999, in the sender's folder.
- **Bases** (`cfb9-cfe2`, at start): for each of the 17 groups, the number of
  the first entry of its first list that is not empty, less one. From the CD's
  DIALOGUE: 0, 49, 136, 201, 286, 381, 0, 20, 94, 139, 146, 155, 173, 186,
  210, 242, 437.
- **Indoors or outdoors** (`a8e1-a8fa`): `O` when ds:EA is positive, the place
  byte ds:6 is not 0x80 or the room is 1, else `I`. When the file is missing
  the other letter is tried (`a74a`).
- **Take** (`88b6`, `8944-89e3`, `8a3b-8b0e`): no letter for 0, else B, C, D
  and on. Page k of a sentence has take k. An entry with bit 0x10 in its third
  byte takes the letter from the word or number put into the sentence (the text
  codes 0x83 to 0x8c and the variables 0xcf, 0x55, 0x61 and 0x44), and when
  nothing does, one of four at random. " WHAT ? " says the same take again.
- **Count**, with the developer key `dune_test_voices`: 999 of the 1001 pages
  of the groups 0 to 15 have a recording (the Emperor's sentences 156 and 157
  have none), all 19 pages of the lists 4 and 5 of group 16 have one in their
  senders' folders, and 1307 files were read.

### Playing

- **The line** (`9f9e`, `a03f-a0ef`): the voice starts after the line is drawn
  (`9efd` at `a0d3`, the lip task `a75c-a811`), for every page (`947f-94f1`).
  It is spoken on the room screen for a speaker below 16 while ds:EA is not
  positive; a message delivered in person is spoken by `2b00-2b29` once ds:EA
  is 0xff. The next click stops it (`a7a5`) and starts the next one; nothing
  goes on when a voice ends.
- **While it sounds** the talk menu's first row reads ">>>> TALK TO ME <<<<"
  (command 0x90 for 0x9f, `d617-d621`) and no sampled effect is started
  (`ab15-ab18`). An effect that is already sounding is not stopped.
- **The place's name** (`a28e-a29d`, `a789-a7a3`, `456c-4585`): a line with
  action 13 by a speaker of 14 or 15 queues PO number
  0x2bc + ((((first name - 1) << 4) | second name) & 0xff), which is played
  when the sentence ends.
- **The troop popup**: its lines are spoken in the Fremen's folder, and the two
  prompts of the move order (`80df`) as PO number COMMAND id + 0x10a.
- **The Water of Life** (`abcc`, `abd5`): Paul passes out when Stilgar's voice
  has ended, or after 600 ticks without one.
- The engine also lets an eviction's goodbye, a follower's line as Paul leaves
  and the line that stops Paul at a door be heard to their end before it goes
  on (the original waits at `abd5`; the engine's three places were not traced
  to its callers).

### Dreams (`2bd2-2cb5`)

- A dream's line is the message's group 16 line (list 4). `2c4a` calls `9ef1`
  with al = 1 after the transition (`2c92`, whose effect 6 draws the line at
  `2caa` with ds:EA > 0, so it is not spoken there): the sender's folder (for
  the chiefs, 15, the Fremen's), the generic number (n = number + 562) and
  the outside letter from ds:EA, which still holds the message's id here
  (`2bf7`, cleared to 0xff at `2c7a`). The voice goes on until a click or
  a key (`ddb0`, 0xbb8 ticks, about 15 s) ends the dream, and `endDream`
  stops the voice with the talk. The engine counts the hold as time it ran:
  a phone that put the game aside (or ScummVM's menu) does not end the dream,
  whose words would then be neither heard nor read (check:
  `check_dos_narrator_voices.py --only dream-asleep`). The dream's place name follows its line
  when the line has action 13 (for place 25 there is no file).
- The face is still while the dream speaks. ds:EA is the message's id until
  `2c7a`, and with a positive ds:EA no portrait animation is started (`9908`,
  the test at `9936`) and the mouth routine returns before it draws (`9de3`,
  `9e39-9e3e`). The engine does the same with a recording. Without one it keeps
  the talking set it drew before the voices, which by the same test the
  original does not play either (read; left as it was).
- The text follows the mode as the draw test does (`8d62`): the strip at the
  foot in mode 0, the balloon (rectangle ds:2224, the blue of the dream's
  palette) in mode 1, nothing in mode 2 with a voice. The engine had kept the
  strip for dreams in mode 1 (no balloon); that was not what `8d62` does.
- Check: `scripts/check_dos_narrator_voices.py`, cases `dream` and `dream-text`.

### The game over (`0d8e-0e74`)

- The request is the old ds:46D9 (2, 3, 4, 6 or 7); the caption is COMMAND
  0xBA + request (`0ddc`), the speaker's portrait is `xlatb` of ds:225D = F2 FF
  0C 05 0A FF 09 0B (captain 12, Stilgar 5, Feyd 10, Baron 9, Emperor 11; the
  requests 0, 1 and 5 have none, `0df8` jumps past the voice).
- `0ddc-0e1f`: ds:47C4 = 0xFFFF, the caption, the head, then `9efd` at `0e1f`
  after the DEAD.HNM plate (`0e6c`). With bx = -1 the file is
  P<portrait letter>FFF<I or O><take>: the number 0xFFF is not a sentence, and
  each call (the first one, and " WHAT ? " at `9ed5`, which runs `9efd` again)
  takes the other take, none then B, for the whole run (`a6d1` changes
  itself). In the engine the take is `_endingVoiceTake`.
- The engine says the caption's voice in `startEndingVoice` (after
  `drawEnding`) and `speakEndingCaption` (" WHAT ? "); the voice files are PF,
  PJ, PK, PL, PM, and the outside letter follows `voiceOutsideNow`.
- Check: `scripts/check_dos_narrator_voices.py`, case `game-over` (the Water of
  Life, ending 3: PFFFFI, then PFFFFIB after " WHAT ? ").

### The narrator in the COMM room (`283a-29da`, `aba9`)

- The narrator's file is `PZ<hhh>I` (`ab45`, `ab4f`, `ab54`: bx = 0x19, letter
  Z, the indoor letter forced, no lip stream and no other letter to try). Each
  call stops the one before (`a7a5`).
- VIEW NEW MESSAGES (`283a`) says PZ02A, messages already seen (`283e`) PZ02B.
  The file starts (`2848`), the 20 signal frames run while it plays (`2806`,
  `281c`), `aba9` waits for it (`2814`), and only then the list of senders is
  built (`285c`).
- A message picked from another sender than ds:47A9 (`2956`) says PZ(0x1a +
  sender) (PZ020 to PZ028 for senders 6 to 14; the senders 0 to 5 have no file,
  so no voice and the scene goes on). Then `28a1` sets ds:47A9 = sender, runs
  the 13 connection frames (`2795`) while the file plays, calls `aba9` (the
  wait: the file read to its end, or 1000 ticks, 4993 ms),
  and only then the transition 8 shows the sender's face (`28ad`), and the
  message's line is said by the normal line routine (`96f1`).
- The picked message from the same sender as ds:47A9 is not announced again
  (`2958-295c`), but ds:47A9 holds a sender only while the receiver shows one:
  `28e1` puts it back to 0 (`2902`) when the message is closed (" Viewed",
  `29b5`; a click in the view, `9424` to `2999`), and a move does so too
  (`3f32`). So every message picked from the list is announced, the same
  sender's next one too. ds:47A9 is not a `GameState` byte in the engine: it is
  `GameScreen::_commSender`, 0 at start, after a message is closed, on a move,
  a new game and a load.
- Cancel (`29d4`) says PZ029, puts the room back and then waits for the file
  (`29eb`: `jmp aba9`).
- Engine: `narrate()` and `waitForNarrator()` in `scene_voice.cpp`; the message's
  own line is spoken like any other line (`talkLineVoiced` no longer excludes
  the COMM room).
- Check: `scripts/check_dos_narrator_voices.py`, cases `comm` and `comm-cancel`.
  The "no recording" case (a sender of 0 to 5) is not covered by a case yet.
  `comm` picks the Emperor a second time and wants PZ025 again.

### The narrator on the shipment and the worm (`2619-2633`, `42d7-4340`, `450e-4569`)

- **Which way opens the worm window:** CALL A WORM only. Its row (desert
  rows, `2faa`) jumps to `42d7` (`jmp 4305`), which sets up the map (`4305`
  to `433d`) and then says PZ2BC (`4340`, `ab4f` with ax = 0x2bc). The
  ornithopter's cockpit does not reach these lines.
- **Which click handler reaches 450e:** the destination handler the window
  installs (table ds:1AC8, set at `4311`), that is `cockpitTap` in the engine
  (map_mouse_lmb_select_destination). A tap on the current place is inert.
  A valid place (`450e-4534`) says its place name (`456c`, the number
  0x2bc + ((first - 1) << 4 | last), as the travel name), the mark flashes
  nine times (not built in the engine), then the wait `aba9`, then the ride.
  A tap in the desert (no place) says nothing.
- **Shipment** (`2619-2633`): PZ027I after the stars and the projection, then
  200 ticks (`262d`, interruptible), then `aba9`, then the departure's sound
  and poses. The engine's shipment waits the same way.
- Check: `scripts/check_dos_narrator_voices.py`, cases `shipment` and `worm`
  (the place 11, Carthag-Timin, says PZ2D0 and the ride waits for it).
- Not covered: a place without a PZ file (the rule says the places 0 and 1 have
  none for the worm's name): no case yet.

### The three ways to show the words

- ds:28E7 is the mode of the screen, ds:28E8 the player's: 0 subtitles in the
  strip at the foot, 1 balloons, 2 no text. The draw test (`88da`) leaves out
  the text when the mode is 2 or more and ds:46D9 is 0 (`8888`). ds:46D9 is set
  only by the game's endings (2 to 7), so an ending shows its words in mode 2.
  A line of an entry with bit 0x10 in its third byte has a balloon in mode 2
  (`a0f1-a104`). The room view copies ds:28E8 into ds:28E7, the map forces 1.
  Pages go on by clicks in every mode.
- **The first start** (`cfa0`): no text in the languages 0 and 3, subtitles in
  the others.
- **The engine's rule** (`GameScreen::defaultVoiceMode`), used by the talks and
  marked by the Mixer Panel. In order:
  1. the developer key `dune_cd_voice_mode` 0 to 2;
  2. a scripted run (`dune_input`, `dune_speedrun`, any `dune_test_` key)
     without that key has mode 0 and no voices, so that the older checks and
     pictures stay as they were; the value `player` gives such a run the
     player's rule;
  3. without a voice (speech muted, ScummVM's speech volume at zero, mute,
     no mixer): balloons with `dune_speech_balloons`, else the strip. The text
     is never hidden. The Mixer Panel's own voice slider at zero is the
     original's control and keeps the mode;
  4. ScummVM's `subtitles` once it is stored: off is no text, on is the strip,
     or balloons with `dune_speech_balloons`;
  5. else a ticked balloons box (it counts as a choice);
  6. else the original's first start: no text in English and American.
  The panel writes `subtitles` and `dune_speech_balloons`, and
  `dune_cd_voice_mode` too where that key holds 0 to 2.

### Volumes

ScummVM's speech and sound volumes are scaled by `dune_voice_level` (255) and
its music by the AdLib levels `dune_music_level` (230) and, under a voice,
`dune_music_voice_level` (140, the value the start writes to ds:289E at
`021c`). The driver takes ((255 - level) >> 2) squared over 63 steps of
0.75 dB from every note's total level, one step every 2 ticks on the way down
(`ade0`) and every 8 ticks on the way back (`aded`), at 200 ticks a second.
With the defaults that is 0 steps and 12 steps, 9 dB; a recording of the
mixer's output showed 8.9 dB.

The case `heard` of `scripts/check_cd_mixer_panel.py` records the mixer's
output with each slider at both ends.

### Where the engine differs, and what is missing

- A line without a recording (the Emperor's two sentences, or a file that
  cannot be read) shows its words at the foot in mode 2. The original shows
  nothing there. This difference is deliberate.
- A queued place name is dropped when its sentence is cut off. The original
  keeps it in ds:DC30 until `a789` takes it (read, not run).
- **The CD's balloon in mode 1** (read from DNCDPRG.EXE, 2026-12-25; the
  captures bal-leto-1, bal-leto-2 and bal-jessica-1 agree). The talk's line
  goes into the same three descriptors as the floppy's, at ds:2224, ds:222C
  and ds:2234, each (left, top, width, height): (x, 14, 192, 72), (x, 16, 200,
  86) and (x, 8, 208, 97), with x = ds:22A8[speaker] (ds:47C4, the table is
  the floppy's kBalloonX word for word; Leto 96, Jessica 90). The margins are
  left 40 (ds:4784, set at `9f6a`), right 16, top 16 and bottom 16 (`9f76-9f7c`),
  so the text is `width - 56` wide, justified and centred as the floppy's
  (`8e16`, `8d8a-8dcd`, `8f28`). The box is fitted by `8da5`: the lines times
  10 plus 32 must be less than the height; a box that fits may roll rand_masked
  (`e3b7` with bx = 1, the battle generator) to the next one. The right edge is
  clipped at 320 (`8f73`). Ink 0 on the CD, as the capture shows. A page that
  fits none of the three is not split: `8dbe-8dca` takes the tallest with its
  vertical margins cleared, and the draw (`8b66-8b78`) lays out every line. So
  `bubbleLines` returns the whole page for the CD's balloon too (the
  stillsuit page of Tuono-Tabr is nine lines; with eight, its last line came on
  a second click, under the same recording and without its mouth). The engine
  does this in `usesDescriptorBalloon` and logs `Balloon: CD box`. Not done: a
  dream keeps its own box; the troop's Fremen head uses the same index as the
  floppy, not checked on the CD. **The arrow under the balloon:** no code in
  `8d8a-8f7f` draws one, and none shows in the three captures under the box;
  the only arrows of the talk are the compass's (read, not built).
  **Check:** `scripts/check_cd_voices.py --only balloon` (Leto's box, the
  three descriptors, mode 0 and mode 2 without a balloon) and `--only tall`
  (the nine-line page, setup `voice-stillsuit`).
- The opening's faces and cards speak too (see "The DOS CD's opening").
- **The cabin in flight.** The sighting and the warning go through `96d8`,
  which counts ds:47dc and ends in the talk's line routine (`9f8b` -> `a0aa` ->
  `9efd`): a line of group 16 in the speaker's folder, with the mouth, said
  again by " WHAT ? " (read; not heard on the original). The engine speaks
  them (`prepareCabinVoice`).
- **Check:** `scripts/check_cd_voices.py` (its parts are listed at its top).

### The mouths

Read from DNCDPRG.EXE (`9123-9179`, `91a0-920e`, `99be`, `9c79-9cc5`,
`9de3-9e75`, `9efd-9f2c`, `a72e-a73c`, `a7c2-a811`) and DUNE.DAT. The engine
side is `scene_voice.cpp` (when) and `VoiceFace` in `mouth.cpp` (the picture).

- **The codes.** A recording's VOC block of type 5 holds, after two bytes, one
  mouth code (0 to 17) for each step, ended by 0xff. A step is 882 samples of
  the voice (39.7 ms at 22222 Hz): the program times `FREQ.HSQ` once at its
  start and keeps the 32nd part (`ds:2882`). Code 0 is drawn as the voice
  starts. Late steps are passed over, only the newest is drawn, and only when
  it differs from the last one (`ds:dc2a`, 0xff at each new recording, `a740`).
  At 0xff the task goes and `ds:dc2b` is cleared (`a7a5`): the last mouth stays
  on the face. The stream is not as long as the sound.
- **The picture** (`9de3`) is a frame of the last animation set of the
  speaker's sheet (`ds:47d2`), drawn at the sheet's origin and clipped to the
  speaker's rectangle, one of 17 at `ds:27fa` (x0, y0, x1, y1; `a72e-a73c`).
  Portraits 0 to 12 are the speakers, 13 the smugglers, 14 to 16 the heads
  FRM1-3 (troop number modulo 3). With the face's variant v (`ds:47d0`, 0 for a
  named person) code c is frame c, or c + 4 (v - 1), and for a smuggler
  c + 5 (v - 1).
- **Frames in the mouth sets**: LETO 14, JESS 13, HAWA 10, IDAH 13, GURN 14,
  STIL 13, KYNE 14, CHAN 17, HARA 16, BARO 12, FEYD 17, EMPR 20, HARK 11,
  SMUG 30 (6 faces), FRM1 60 (15), FRM2 and FRM3 68 (17). Every code of the
  2172 recordings with a stream has a frame.
- **The captain.** The Fremen's lines 0x2c and 0x2d (`PO02C?`, `PO02D?`) are
  spoken by the captain who holds them: `ds:47c4` becomes 12, so his portrait,
  rectangle and frames are used (`a6cc`, `a71f`). Their codes go up to 8, which
  fits HARK's 11 frames. All other Fremen recordings use codes 0 to 3.
- **The troop popup and the flat map** (`9e75`, `ds:46eb` bit 7): the frame is
  clipped to the 59x59 head box only, at the head's anchor (`ds:22b9`); the
  smugglers' term and, for the captain, the variant are left out.
- **The face during a voice** (`9efd-9f2c`): no talking set. The rest set keeps
  its idle movements (`99be`: one at once, then a 1 in 16 chance every 16
  ticks). An idle picture draws again only the rectangle round the sprites
  that changed (`9c2d-9d15`), down to row 0x98 at most and, while `ds:dc2b` is
  set and the speaker is not the Baron (9) or the captain (12), only above the
  mouth rectangle's top (`9c79-9cc5`; the table's row, not moved by the
  sheet's origin). A recording without a stream keeps this face with its mouth
  still; without a recording the talking sets play.
- **Against the original's captures** the mouth rectangle equals a frame the
  sheet composes, point for point: `cd-leto-1` (LETO, code 2),
  `cd-menu-save` and `probe-0022s` of `cd-flight-long` (code 12),
  `explore-27-hall` (2), `explore-28-jessica` (3, the picture shows the Duke),
  `sp-20` to `sp-22` of `cd-speedrun-day1` (3, 2, 5), `sp-07` (FRM2, 2) and
  `sp-11` (FRM3, 2). No capture shows a mouth in motion, so the timing has not
  been compared on screen.

Where the engine differs:

- A recording that is longer than its mouth stream keeps the talk row
  ">>>> TALK TO ME <<<<" until the sound ends; the original clears `ds:dc2b`
  at the stream's end.
- A dream's face does not move with its recording, as in the original (see
  "Dreams").
- **The popup's head for a captured troop** (CD `7a6a`, read 2026-12-25). The
  original tests the troop's occupation byte (troop byte 3, bit 0x20 captured):
  if it is set, the head is HARK (`7a82`, head 12 of the sheets), voice or
  none; otherwise the Fremen's head (`7a96`). The engine did this only while
  the captain's line had a voice; it now takes HARK by the state
  (`drawTroopHead`, CD only). The place test (`7a72-7a80`, `5d36`): the troop's
  place record (its word at +4) with bit 2 of byte 10 (a battle) gives HARK;
  else `5d36` returns carry for an Atreides place (byte 8 below 0x28, or mask
  0x08 set in byte 10) and `7a80 jb` then keeps the Fremen's head. So HARK
  outside a battle only at a Harkonnen fortress. The original's picture of a
  captured troop at a sietch shows the Fremen (`check_map_troops.py`,
  `e-07-contact-freed`). Not read on the floppy (its counterpart was not found).
  **Check:** `scripts/check_cd_mouths.py --only popup` (the cases
  `captive-silent`, speech muted: the rest face of HARK; `captive-fort` and
  `captive-sietch`: the Fremen's head; the setup puts the prisoner at a
  fortress unless `dune_test_sietch` is set).
- A code past the end of a sheet's set draws nothing (no recording has one).
- Test runs take no pictures by the clock. A fast-capture run shows the face as
  after the last code; `dune_test_mouth_step=N` as after step N of the line
  (on the clock's own run too); `dune_test_face_idle=F` draws one idle picture,
  frame F of the rest set, after the mouth. Harness and dump runs have no idle
  movement by chance. `dune_story_setup=voice-talk` (with `dune_test_person`),
  `voice-contact` and `voice-captive` (with `dune_test_troop`) open a voiced
  talk or popup.
- **Check:** `scripts/check_cd_mouths.py`. It composes the expected faces from
  the game files itself.

## The DOS CD's Mixer Panel (2026-12-24)

Offsets are in the CD's seg000 and data segment. The floppy has no such panel.

### The original

- **The verb.** ds:21f4 holds {string 0x9e, `a3f0`}: COMMAND's "Mixer Panel" (these ids count from 1).
- **Opening (`a3f0`).** `d95e` installs the mouse handlers at ds:1ad6 (move `0f66`, press `a576`, release `a5aa`, drag `a5df`). MIXR.HSQ (sheet 0x55) frame 0 is drawn at ds:2886 = (40, 1), then the sliders (`a4c6`), the balance knobs (`a47d`), the language mark (`a42c`) and the mode mark (`a44c`); `ac3a` sets up the rows below. The room's picture stays behind the panel.
- **Closing (`a541`).** ds:28e8 = ds:28e7: the mode chosen becomes the default. The rectangle under the panel is restored.
- **MIXR.HSQ.** Frame 0 is the panel with every label; 1 a slider's track (21x69); 2 its knob (22x5); 3 to 27 the balance knob; 28 to 41 the lit and dark language names (28 + 2 * ds:ceeb, then one more for dark); 44 to 49 the three modes (28 + 2 * (8 + mode)). It has no palette.
- **A press (`a576`).** Outside (40, 1)-(250, 144) it closes the panel (`d2e2`). Inside, relative to the panel: the rectangle (31, 122)-(90, 132) is VOICE TEST (`a553`); (134, 39)-(200, 130) is the list (`a5b0`); else a slider's knob (`a672`, 22x5) or a balance knob (`a69f`, 13x11) starts a drag.
- **The list (`a5b0`).** Row = (y - 39) / 7, looked up in ds:28cf = `00 03 01 02 04 05 06 07 07 07 08 09 0A`. Rows 0 to 6 are the languages American, English, French, German, Italian, Spanish and Fremen (ds:ceeb = 0, 3, 1, 2, 4, 5, 6); rows 7 to 9 are nothing; rows 10 to 12 are Subtitles, Balloons and No Subtitles (ds:28e7 = 0, 1, 2).
- **A language (`a5ca`).** The one in use: nothing. Another: ds:28e7 &= 0xfd (No Subtitles becomes Subtitles), ds:ceeb = it, `cfe4` loads its texts at once, and the panel is drawn again.
- **Sliders.** Records at ds:288e (voices, x 12), ds:2896 (music, x 50) and ds:289e (music during voices, x 88): value, drawn flag, x, y. The track is at y 0x22, the knob at 0x22 + ((~value) >> 2). A drag (`a61a`) stores ~(p * 4) for the 64 places p. The first values are 255, 230 and 140 (the data holds 180 for the third; `021c` writes 140 at every start).
- **Balance.** Records at ds:28a6, ds:28ae and ds:28b6 (x 17, 55, 93; y 0x67): frame = value / 10 + 3, centre 120, moved in steps of 10.
- **What the drivers allow (ds:dbc8).** Bit 1 voices, 4 their volume, 8 their balance (DNSBP reports 0xf); 0x100 music, 0x400 its volume, 0x800 its balance (DNADP and DNADG report 0xf00, DNADL and DNMID 0x500). The usual run line (`ADP220 SBP2227`) loads DNADP and DNSBP, so all three balance knobs are there and move. A driver without a volume leaves its slider drawn but fixed (`a4d9`, `a4f7`).

### The engine

- **Where.** `mixer.h`, `mixer.cpp` (the picture, the hit zones and `GameScreen`'s part, VOICE TEST included). The picture matches `captures/cd-explore/explore-16-leto-1.png` to `explore-19`.
- **Settings, saved at once.** A language: `dune_language` = ds:ceeb + 1; the panel's words, the sentence banks and the book are loaded again. A language whose files are missing does nothing. A mode: `subtitles` (false for No Subtitles only), `dune_speech_balloons` (Subtitles, Balloons), `speech_mute` = false with No Subtitles. A slider: `dune_voice_level`, `dune_music_level`, `dune_music_voice_level` (0 to 255), then `syncSoundSettings`, where the speech channel and the music read them.
- **The mode in use.** `GameScreen::defaultVoiceMode`, the one rule of the talks (see "The three ways to show the words"). No Subtitles is in use only when voices can sound (not `dune_no_sound`, not muted speech, not a speech volume of zero).
- **VOICE TEST** (`a553`, `a564`). PF\PF004, indoors or outdoors, on the speech channel, so the music goes down under it; no mouth. The original then waits for the file's end (`a573`: `jmp aba9`); the engine takes taps at once, and closing the panel stops the voice. A voice already sounding when the panel opens is stopped.
- **Fingers.** The list's rows are 7 lines high: a tap in the list takes the nearest row, and a tap anywhere on a slider's column (35 pixels wide) sets it and starts a drag. A drag needs the button held: a phone's plain swipe sends only pointer moves, a tap sets the level as well.
- **Ways out.** Done, a press outside, Escape, the compass (which also walks), the book, a head or the plan dot, a game period passing, a load and an ending. Each of them, and a restart, a new game and the launcher, stops a voice and brings the music back. That the original lets the command rows, the book, the heads and the compass act through the panel is read in part only (`d820`, `d6b7`, `d694`); the compass is seen in `explore-20`.
- **Left out.** The balance knobs are drawn in the middle and do not move: ScummVM's mixer has no balance for a sound type, and the music's OPL stream has no channel to set. The game's clock stands while the panel is open, as with the engine's other menus; the original's clock pausers read so far (`0ea6`, `177e`, `2c5d`, `aeec`, `b2aa`) do not name the panel.
- **Check.** `scripts/check_cd_mixer_panel.py`.

## The command row under the pointer (2026-12-25)

The original inverts the command row under the mouse pointer: a light bar with dark letters. Every picture taken with the pointer over a row shows it (`captures/cd-explore/explore-03-book-politics`: TOPIC: PAUL ON DUNE, pointer at 160,171; `explore-05`: ALL TOPICS; `explore-16-leto-1`: MUSIC ON (GAME RELATIVE) in the options; `explore-45-fremen-1` and `explore-46-fremen-2`: Cancel lit under the pointer, normal once it has left). The inversion is drawn from the pointer alone: a row lit by the menu itself (a topic, a chosen destination, STANDARD ORDER) stays lit, and only the pointer's lit row changes with the pointer.

### The original (floppy; the CD's routines are the same in shape, not traced line by line)

- **The rows.** Floppy ds:21e8, one record of 14 bytes per row (rows 0 to 4): the words x0, y0, x1, y1 (92, 159 + 8 r, 228, 167 + 8 r for row r), then the flags word (byte +8 = 0x80 when the row has text, set by `cecc` for each row that exists; the count of rows is ds:fed8, set by `cdf2-ce2f`), a word 0x1b, and the click handler (CS ce85, ce80, ce7b, ce76, ce71 for rows 0 to 4; each sets cx = row and calls ce96, which takes the row's action from the menu list). Read in the floppy's data dumps (`captures/floppy/floppy-menu-save.ds.bin` at 21e8).
- **The hit test (`cffb-d01d`).** Only for the command box (y >= 152, the branch of `cff3`; `bp` other than 0x2608). Row r < ds:fed8 is under the pointer when x0 <= x < x1 and y0 < y <= y1, so the zone of row 0 is y 160 to 167. Otherwise cl = 0xff (none).
- **The change (`d01f-d04f`).** ds:fed7 holds the row last pointed at (0xff none). When it changes: `d59b` calls the hover hook (`lcall [0x3445]`); the old row is drawn as it is (`ce96`, `cecc`, with its own state); the new row is drawn with the lit bit forced (`or ah,0x80`, `d044-d04c`). Nothing changes when the pointer stays on the same row, so the row is redrawn only when the pointer enters or leaves it.
- **The colours (`cecc`, `cf07-cf1c`).** Bit 0x4000 of a row's item word = greyed: its ink is 0xf5 and no bar is drawn, whatever the lit bit says. Otherwise bit 0x8000 = lit: the bar takes the light colour and the letters the dark one (drawn with the swap at `cf18`); the stored lit bit is the menu's own (set by `cd7c`/`cdaf`, `cdd5` with cl = row; cleared by the menu build, `cdb7-cdc8`, and by `cd7a`/`cd61` with cl = 0xff).
- **Consequences.** A greyed row never inverts (so SPICE and THE FREMEN in the book do not, `explore-04`, `explore-11`). An empty row (no text, beyond ds:fed8) never does (`explore-13`, `explore-25`). Leaving a row returns it to its stored state (`explore-46`). The view, the book's cover and the empty box light nothing.
- **Captures.** `explore-35` and `explore-50` (a pointer move with no click, off a row the menu had lit) keep the menu's lit row: the stored bit, not the pointer. No capture shows a row lit by the pointer alone after the menu was rebuilt under a stationary pointer.

### The engine

- **`Panel::hoverRow()`** is the pointer's row. `Panel::draw` and `Panel::drawCommandRow` light it as well as `pressedRow` and the stored bit (`rowPressed`); a greyed or empty row never does. `GameScreen::setPanelRows` lights the row under the last mouse position again when `Panel::setCommandRows` reports a new set of records (a click that rebuilds a talk's menu, the book's topics): the original draws the row under the pointer when it builds the menu (explore-16-leto-1: COME WITH ME, pointer on it after the click). The pointer is that of the last mouse event any loop read (`duneMousePosition`): one moved during a flight or a video counts (capture c12-52-landed, SEE DUNE MAP lit after the flight). The music commands under the CD's Mixer Panel light the same way (capture explore-54-evening: MUSIC ON (CD-STYLE) under the pointer, beside the lit current choice).
- **`GameScreen::hoverCommandRow(x, y)`** runs on a mouse move or a button press (not the right button) wherever the command box lists rows: rooms, talks, the book, the mirror's menu, the Mixer Panel's music rows, the map and its boxes, a troop's orders, a flight's menus, the night battle and the floppy's " Continue..." row. A game over lights its own row (`endingRowAt`); a CD scene's Continue row blinks in the pointer's place (`d515`); a dream has no rows. The pointer and the taps use the original's zone (`Panel::commandRowAt`). It redraws the row left and the row entered (one 136 x 8 band each) and copies them to the screen; the main loop presents them on its next frame. No full redraw, and no extra present (an extra one moved the evening's spiral, `evening` e00).
- **A touch screen** (`OSystem::kFeatureTouchscreen`, or the developer key `dune_touchscreen=1` for the checks) keeps the talk's tap highlight (`highlightedTalkRow`) and lights no row under a move. The Amiga and the Sega CD are unchanged.
- **Check.** `scripts/check_dos_command_hover.py`: the book's rows on the floppy (mouse and touch), with the log lines `Command: row N lit under the pointer`. The CD's book and the other modes are checked by the audit only (`audit.py`, the captures), not by this script.

## The DOS CD's opening (built 2026-12-25)

Offsets are in DNCDPRG.EXE's seg000 and data segment. Read from the code and
compared with pictures of the original run untouched on Spice86.

### The start (0000)

`0580` (the opening), `0309` (the credits), `021c` (the cards and the
arrival), then the throne room.

### The script (cs:0337)

48 records of six words: a cue waited for before the scene is prepared, the
routine that prepares it, a cue waited for before it is shown, a transition
(0xffff none, else `c108`'s number), the routine that plays it (carry: the
player broke off), and timer ticks of 1/200 s. `de0c` waits for a cue only
while a song plays; `ddf0` counts the ticks only while none plays (and hears a
voice out first). So the music times the scenes, and without music the ticks
do. After the last record the script starts again at `0580`: nothing touched,
the opening repeats for ever.

| Scenes | Cue (after) | What |
| --- | --- | --- |
| 0 | - | song 6, VIRGIN.HNM; the song stops at measure 8 |
| 1-5 | -, -, 6f, a8, - | black; song 10 (CRYOMUS) and CRYO.HNM; CRYO2.HNM held; PRESENT.HNM |
| 6-7 | - | IRULAN.HNM with its subtitles, then song 6 (`cf42`); black |
| 8-10 | -, 90, 10c | TITLE.HNM: to frame 0x56 (the word DUNE), later to its end |
| 11 | - | the dawn over the desert (`07fd`; SUNRS records 8 to 11, a step every 9 ticks) |
| 12 | 14e | MTG1.HNM, the flight to the palace |
| 13-16 | 24e, 258, 262, 2cf | the dining hall with Jessica; the next room; the throne room and the Duke's face; Jessica's face |
| 17-18 | 330, 344 | Paul before red (BACK.HSQ); PALAIS.HSQ |
| 19-23 | 34e, 4c0, 4d0, 510, 550 | MTG2.HNM; the sietch; Chani; Kynes before his palace; Stilgar |
| 24-27 | 58f, 5ae, 5f0, (614) | dawn over the Harkonnens; Feyd and his guards; the Baron; a guard comes in |
| 28-29 | 61e, (64c) | the night attack (ATTACK.HSQ, SN3); MTG3.HNM under a changing sky |
| 30-38 | 6c8 to 77e | stills INT05, 10, 08, 04, 09, 11, 02, 06; the water (SN4) |
| 39-44 | 7af to 84e | PLANT.HNM; INT07; VER.HNM (SN8); INT15, INT13, INT14 |
| 45-47 | 85e, 85e, 8e0 | black; INT15 once more; black |

- The videos of scenes 0 to 10 stand at the screen's top; the story from
  scene 11 sits 24 rows down (152 rows). Milliseconds a frame: VIRGIN 80,
  CRYO 85, CRYO2 20, PRESENT 110, TITLE 50, MTG 80, VER and PLANT 125,
  CREDITS 35 (fitted to the captures).
- Transitions: 0x30 a cut; 0x10 the 4x4 dissolve; 0x3a fade out and in, 3
  steps of the six-bit DAC at a time; 0x36 up from black; 0x38 down to black.
- The faces (`0798`: ds:4780 = 0x190, `9efd`) say `P<face>190I.VOC`
  (the Duke PA, Jessica PB, Stilgar PF, Kynes PG, Chani PH, the Baron PJ,
  Feyd PK) with the mouth following its codes.

### The player (`dd63`)

A key or a click ends the opening and the credits begin; another ends the
credits and the cards begin. Esc leaves everything: `0309` and `021c` jump
to `0292`, the landing, past the arrival's pictures. The engine takes a tap
as a click, and so the right button on a touch screen too. ScummVM's Android
backend sends the right button for a finger held over half a second as well
as for two fingers, and the two cannot be told apart, so no touch input is Esc.

### The credits (0309)

CREDITS.HNM (resource 0x14, 3324 frames, 24 rows down) with song 3, to its
end.

### The cards (021c)

ds:289e = 0x8c (the music under the voice 140), ds:28e7 = 1. Card n of 8: the
drawer at cs:020a + 2n, the words COMMAND 0x117 + n at the foot, whatever the
text mode, and the narrator's PZ00n (`ab4f`). A card stands 0xfa0 ticks
(20 s) or until a tap (`ddb0`). The drawers: the stars; the stars and the
globe (cards 2 and 6; phase 39 at each, a step every 550 ms); the desert at
noon (SKY, SKYDN record 9, INTDS); Paul before red (4 and 7); the Baron;
INT15.

After card 8: XPLAIN9.HSQ (resource 0x1b) by a dissolve, 0xc8 ticks, the sky
turns to SKYDN record 12 (64 steps of 16 ticks), 0x4b0 ticks, a dissolve to
black, then `0292` and the landing.

### The engine

- `intro_cd.cpp`. The stand-in made of the floppy's scenes is gone. A scene
  whose file is missing or cannot be read is passed over (its cue is still
  waited for).
- Runs of the harness and those with `dune_skip_cd_story`, `dune_intro_start`
  or `dune_speedrun` do not play it (they play the videos alone, as before);
  `dune_cd_opening=1` or `0` overrides.
- The songs the opening plays once end by their loop count (header word 0x30):
  WORMSUIT 2, MORNING 1, CRYOMUS 1. Only SEKENCE has 0, and it has no loop.
- A song whose driver does not run (no timer tick for 1000 x speed ms of the
  opening's clock) is given up for its scene, and the ticks rule holds there;
  the next song starts the driver again. A driver that never returns costs
  that wait in every scene with a song.
- Developer keys: `dune_opening_speed=N` (the clock and the music N times as
  fast), `dune_test_touchscreen=1`, `dune_cd_opening_stall=<where>` (the driver
  stops for 10 s there, once), `dune_cd_opening_shots=<where>@<cue>` or
  `<where>+<ms>,...` (where: the scene 0-47, 100 + card, 200 the credits, 201
  the arrival; pictures go to `dune_checkpoint_dir`).
- A ScummVM pause (its menu) stops the opening's song, and the IRULAN
  narration's clock counts no pause (`HnmPlayer::setPausesCountNothing`).
  Both are for the opening only: the floppy's and the game's music and
  videos keep the timing they had (the video catches up after a stall).
- The opening keeps the music at 180 under a voice and the cards at 140,
  unless the player has set `dune_music_voice_level`.
- Difference kept: the original leaves a repeated opening running at full
  speed; the engine sleeps between pictures.
- **Check:** `scripts/check_cd_opening.py` (its parts are listed at its top).

### Compared with the original

Pictures taken at the same music position: the stills, rooms and cards are
equal but for moving mouths and faces; the videos show the video's own frames,
where the two runs' pictures differ it is by a frame or so (checked for MTG2
and CREDITS against the decoded frames). Differences by chance: the night
attack's flashes and particles, VIRGIN's spinning mark, the dawn's steps.

## The troops on the flat map of the DOS CD (2026-12-25)

The CD's program draws the figures with the floppy's instructions at other
addresses (read line by line in both):

| What | Floppy | CD |
| --- | --- | --- |
| walk: visible places' chains, then marching troops | 74af | 6715 |
| one troop: position, script, spawn | 74f1 | 6757 |
| script by state / by march direction | 750a / 75c1 | 6770 / 6827 |
| position (slot offset from the marker, or GPS) | 7608 | 686e |
| spawn, random first step of a moving script | c4b3 | c5cf |
| flat map redraw, plain / with a popup troop | 6840 / 6b0d | 5a9a / 5d90 |
| script block | ds:169b-195e | ds:1672-1935 |

The two blocks are 0x2c4 bytes and differ in the 48 pointers of the three word
tables (the CD's are 0x29 lower) and in one byte of an unused record. Every
constant in the code is 0x29 lower too. The engine copies the release's block
from its executable and shifts the constants (`MapScreen::iconAddress`).

Run: the original CD's pictures of 2026-12-25 (a day-1 save with two hired
troops and one that is not, and a day-25 save with 23 figures, `ds:3cbe` beside
every picture). The engine's icon list equals the original's in both: the same
troops in the same order with the same scripts and rectangles; a moving
figure's first step is random in both.

### The ring round the contacted troop

Floppy CS:7716, CD 697c (called when a contact opens and when the map is
redrawn under a troop's popup). The ring is one more record of the icon list
with flag 0x40: script ds:1926 (CD ds:18fd), frames ONMAP 0x85-0x8c (19 x 19),
a random first step, centred on the point the troop's figure is spawned at
(the marker and slot offset, or the GPS position), not on the rectangle the
figure has walked to. The animation task (floppy CS:78ce, CD 6b34) runs every
15 ticks of the 200 Hz timer: three calls of four step the ring alone, the
fourth every moving record.

The engine used 0x18fd on the floppy too (inside the direction table: a 17x15
frame and table bytes as steps), stepped the ring every 300 ms and centred it
on the figure's present rectangle. The floppy's `troops-01-icon-contact` and
the CD's `c-09-contact1` differ from the engine only in the pointer and the
ring's phase.

A step of the engine redraws the figures and the ring over the map of the
last full draw and puts Paul's head, the popup and the other boxes back
(`GameScreen::stepTroopPopupMap`). It drew the whole popup each time, the
head's sheet included: 2.4 ms a step on the build computer (unoptimised
build), now 0.3 ms. The two pictures were compared byte for byte over some
190 steps on both releases (contact, far contact, destination pick,
equipment) with temporary code, and were equal.

### Clicks on the map and the contact popup's menus (2026-12-25)

Read in the CD (seg000) and floppy code and compared with pictures of the
original CD (passes over day 1 and day 25 saves).

| What | CD | floppy |
|---|---|---|
| Left button on the map | 5c76 | 6a14 |
| Figure hit test (last record first, strictly inside, hired only) | 6946 | 76e0 |
| Click on a figure | 872c | 9426 |
| Open a contact | 8685 | 9381 |
| Choose the menu | 780a | 8532 |
| Popup, staging and far check | 7c02 | 8918 |
| NEXT TROOP / NO MORE ORDERS | 86fa / 8770 | 93f4 / 946a |
| Place hit test | 5e6d | 6c0d |

- A period does not touch the contact: the menu stays as chosen, and 66b1,
  which takes a troop out of the game (place 0xfbc, occupation 0xa0), only
  removes its figure (CD 66b6-66bb -> c58a). The order handlers (ASK 7bed,
  occupation 69b3 -> 6a89, equipment 7cbb, move 8064) take the troop of
  ds:1954 and test neither capture nor removal. 6aea writes the whole
  occupation byte, so a new job frees a captured troop, and would put one
  that left the game back with no place. The engine follows that for a
  captured troop; for a troop that is gone, an order closes the contact and
  writes nothing (`GameScreen::dropGoneTroop`, the engine's own rule; ASK and
  NEXT TROOP go on).
- A click on the figure of the troop already contacted refreshes the popup, as
  ASK FOR MORE INFORMATION does (CD 7bfe falls into 7c02): the next line.
- The menu is chosen once, when the contact opens. Too far (distance from Paul
  greater than the range) or captured (occupation bit 0x20, but not 0x22): NEXT
  TROOP, NO MORE ORDERS. Marching (bit 0x40): CHANGE DESTINATION, NEXT TROOP,
  Cancel. Else the five rows.
- Too far: ds:4c = 0xff, which the chief's lines read ("TOO FAR TO BE
  CONTACTED (Paul's powers too low)"), and the ring runs the slow script
  ds:1916 (floppy ds:193f) until the map under the popup changes.
- NEXT TROOP goes to the next troop number that has a figure on the map,
  wrapping; CONTACT FREMEN TROOPS to the last one contacted if it has a figure,
  else to the lowest number that has one (86cc). The map does not move.
- NO MORE ORDERS of the far menu and Cancel of the marching one stay on the
  map.
- The popup is at row 5 when the figure's top row is 0x4c or more, else at 0x50
  (CD 79ee), and covers the head at the top of the panel.
- FIND PROSPECTORS (CD 5b52 jmp 86cc, 86f3 jmp 8685) and the room's GIVE
  ORDERS TO TROOP (5a17 jmp 8685) open the contact as a click on a figure does:
  the other boxes close and the ring is drawn (86a9 -> 697c).
- The common routine closes the boxes and then does nothing for a troop that
  is not hired (CD 86a0-86a3 -> 6912, occupation 0x80 or more; floppy
  939c-939f).
- FIND PROSPECTORS centres the map on troop 3's own position, record words 6
  and 8, marching or not (CD 5b23-5b2d). With a contact range below 2 it goes
  on only when troop 3 is in Paul's place and not marching (5b34-5b48). Then
  86cc: nothing without a rallied troop (ds:28); below a range of 2 the map
  centres on Paul and the first troop of his place's chain is contacted, hired
  or not, which the common routine then decides (86b9-86ca; floppy
  93b3-93c4); GIVE ORDERS TO TROOP on the map takes the same way.
- Over an open contact a click inside the popup does nothing; a hired figure
  changes the contact; a place closes it and opens the place's box; anything
  else closes it (from the room's orders, back to the room).
- A greyed or empty command row is no hit area (CD d6b7), so the click reaches
  the map's handler: it closes the contact, the place box, the troop box and the
  density panel, and under MODIFY EQUIPMENT it is Done (5ca5 -> d2e2).
- A click inside the SPICE DENSITY panel stays with it (CD 5c7c-5c92 jumps to
  5923; its close box and footer are the panel's). No place behind it is picked.
  A click on a place drawn in the panel's map closes the panel and centres the
  flat map on that place (CD 5933-5941 -> 5b55, 8850; floppy CS:66cb-66ef).
  The place is the one under the pointer, ds:46fc (floppy ds:4258): the nearest
  of the panel's markers with |dx| + |dy| below 9 (CD 5c32-5c4f, floppy
  CS:69d0-69ef); with none, nothing happens. On a touch screen the engine takes
  20, the reach of a place on the map (not from the original).
- A place is hit by the nearest of them, |dx| + |dy| below 20, among those of
  appearance below 0x31 (5e6d). The engine wanted the click on the icon.
- A destination is picked in a small window, not on the flat map: a troop's in
  the density panel (CD 81ec, floppy 8ee8), Paul's in the cockpit's window (CD
  450e/4586, floppy 4d4e/4d9f). Both take the nearest marker with
  |dx| + |dy| below 9, of any appearance; the engine took the larger of the two
  below 10, which a touch screen keeps in the cockpit (in the panel it has 20;
  not from the original). Under a troop's pick a click outside the panel and
  outside the popup cancels it, as its close box does, and its footer toggles
  the mode (81f3 -> d2e2, 5944); the engine ignored all three. A click in the
  popup does nothing (the original's pass at (145,28): it goes on waiting). Not built: the original's drag of
  the panel by its header. The flat map's own icon test with a destination
  wanted (`MapScreen::hitPlace`) is not reached on DOS.
- The distance (CD 7c63 and 7c8f, floppy 8974 and 89a0) divides the longitude
  difference by ds:4880 (floppy ds:43C7). That rule is the contact's alone
  (`World::contactDistance`): the CD calls 7c8f only from 5e1e and 7c63, 7c63
  from 780a, 78bf and 7c0e.
- A flight has no length of its own in the original: it steps until the map
  cell under Paul is the destination's. TOWARDS NEAREST PLACE (CD 50c7 ->
  5344, floppy 60f5) takes, over the places not hidden, max(|dlng| >> 8,
  |dlat|), the first of equals (`World::nearestPlaceDistance`). The sighting
  on the way is no distance either: a block of nine rows of nine map cells
  round Paul, each row round its own cell under the longitude (CD 4108-4117
  with b56c and b53b, floppy 4361-4370), a place found by its cell (409a), the
  later of the scan winning (`World::sightKey`). The engine's own estimates
  (a flight's cell count in the log, the bot's routes, the cockpit's test
  fixture) keep `World::cellDistance`, cells of the exact row length.

The density panel's sky and orange edge are the video driver's: it ends the
rows of a zoomed window 70 rows or more from the equator at the globe's edge
(DNVGA 2296 with the table at 2284, DUNEVGA 2170 with 215e): inset by 2, 4, 6,
8, 11, 14, 16, 19, 22, 25, 28, 32, 36, 41, 47, 54, 65, 75 on each side, colour
0 outside, then colours 0x1c, 0x19, 0x18, 0x17 inwards (two with an inset
below 4). Both landscape routines use it (CD 22eb and 2341, floppy 21c5 and
2209), so the other zoomed windows have it too (`MapScreen::drawGlobeRim`,
DOS only; read for those, compared for the density panel).

### The right button's troop box (2026-12-25)

Floppy CS:6a84 and 85e2-8704, CD 5ce4 and 78bc-79db.

- Nothing happens with the place box or the density panel up. Inside the box
  the right button closes it; on empty map it stays.
- On a hired figure the box of another troop closes. It opens for this one if
  the troop's distance is below the contact range (the menu's own test lets the
  range itself answer), and the shown troop's own figure only closes it.
- 106 x 100, at the figure's left + 15 (from column 210, 130 back) and its top
  - 50, held in rows 4 to 48; it covers the head at the top of the panel.
- "Settled in" or "Going to" and the place; a captured troop (bit 0x20) then
  "Captured", or "Freed Prisoner" (0x22); else the job, men and motivation,
  the job named by the words 0xc on from the orders' (CD 78f7: "Awaiting
  orders"); but for occupation 2 the skill word of the job's class, and unless
  marching one line: Repairing, Inactive, the kilograms, Covered Area or the
  losses. Then "Equipment:" and the icons, or "none".

### The clock under the popups (2026-12-25)

Floppy CS:e900 counts ds:4237 down from 12000 only while the stop byte ds:2c74
is 0; CD ef70, ds:2788. The byte is set by GAME PAUSED (floppy d84f, CD de7b),
by the SAVE and LOAD GAME lists (floppy b18f, CD b2aa), by "Continue..." scenes
(floppy 1b13, CD 177e) and by a few waits, not by the map, a troop's orders or
contact popup, the troop box or the place box (read; captures: a contact popup
held 28 s passes a period, floppy-map-troops troops-05 to 06). A stopped count
is kept. A period with a popup up is an ordinary one, after which the boxes and
the map are drawn again (1f5b). One exception: a prospectors' job that ends in
that period leaves the popup's troop without its next march or its stop (floppy
7e9c, CD 7133).

A "Continue..." scene, the prospectors' lesson among them, is left only at its
end (CD b2be lowers the stop byte there). Escape, which the engine offers as
Cancel, closed the popup in the lesson and left the count stopped for good; in
the DOS releases it now does nothing until the lesson is over.

The engine stood still under a troop's popup and started the period over
afterwards, and ran under the save lists and the scenes. DOS releases only.
Not read: the floppy's waits at 1273 and ae82 (CD 0ea6, aeec), and whether the
book or the mixer stop the count; there the engine still stands (it now keeps
what it had counted). The CD also waits while ds:dc2b is set (ef70), probably
sound playback; not reproduced.

### Small things of the flat map (2026-12-25)

- The centre row of the view is held within 75 rows of the equator and the
  view starts 18 rows above it (floppy CS:b5c0-b5f2, CD b6c3-b6f5), so rows
  58 to 75 and -75 to -58 come to the middle. The engine held the first row.
  The cockpit's and the flight's centring are unchanged (not read).
- Places are clipped to the map's window, as the figures are.
- The caption DUNE MAP is printed with pen 0xf0 (floppy CS:697d, CD 5bdf).
- Motivation in the troop box is ds:36, the derived value (CD 6efd), through
  the box's own sentence.
- A figure is 15 points; on a touch screen only, a tap beside one reaches the
  nearest hired troop within 20 points (the distance that reaches a place),
  unless a place is nearer. With a mouse the original's test is the only one
  (not from the original; OSystem::kFeatureTouchscreen).

Run: `scripts/check_map_troops.py` (figures, menus, box and clock on both
releases; `--original` replays the original CD's passes).
## Room settle: ds:14 and ds:1a (DES-308)

| Rule | Floppy | CD |
| --- | --- | --- |
| Talk start ORs the speaker bit into ds:14 | `9ed1` | `93f3` |
| Room-screen draw clears ds:14; closing a talk does not | `30bb` | `2e05` |
| Settle clears ds:1a, then adds 1 unless a full redraw armed the flag | `384f`-`3866`, flag ds:42fd | `35ad`-`35c4`, flag ds:47a6 |
| A flight step clears ds:1a | `3889` | `35e9` |
| Full redraw arms the flag (consumed by the next settle) | `306e` | `2dba` |

Ported for DOS: room move and travel arrival (ds:1a = 1); EXIT MAPS, the shipment report, WAIT and LOOK AWAY from the mirror (ds:1a = 0). Not ported: the other callers of CD `2db1` (continue sequences, time-period redraw, globe room-area click), the COMM message dismissals (`28f5`, `29da`) and the vision dream. Amiga and Sega CD settle code is not mapped.

Paired replay of the DES-290 route (input SHA `d22c8797...`): ds:14 `00` to `08` and ds:1a `01` to `00`, both equal to the original; 14 of 14 selections still match; no other save byte changes.

ds:0 (rand_bits), audited and left as is: the original stores a fresh `rand()` result there on every game-loop pass (floppy `d22e`, CD `d84b`) and keeps the generator state elsewhere (floppy ds:fc4a). The engine uses ds:0 itself as its generator state, so stepping it per frame would make seeded runs depend on frame count.

## Blocked departure: ds:19 ends clear (DES-309)

Floppy only. A person who stops Paul at a door commits the protest (`9688` zeroes ds:430d, `a8b3` sets ds:19 = 0xff); about 5 ms later the normal-talk initializer (`9eea`-`9ef5`) clears ds:19 again, before any input. STOP TALKING writes nothing, so a save keeps 0. In an ordinary talk the order is clear then set, and it ends 0xff. `GameScreen::roomLeaveScan` writes that clear when the gate drops. It does not restart the conversation: the protest's remaining pages stay, and the normal dialogue is installed on the next click as before.

Original observed: Duncan (condition 208, twice, then condition 151) and Leto (condition 28). Not observed: a multi-page protest, a protest that lets the move go on, CD, Amiga and Sega CD; those keep their behaviour. Checkers (opt-in, retained original captures needed): `scripts/check_floppy_duncan_leave_state.py`, `scripts/check_floppy_leto_leave_state.py`.

## DOS troop movement and the saved random word

The floppy's movement step (`CS:9300`) and the CD's corresponding step
(`CS:8604`) use the rounded longitude width for the troop's current latitude.
When a secondary-axis step is considered they rotate the saved word at
`DS:0` left and use its outgoing high bit (floppy `9352`/`9377`, CD
`8656`/`867b`). In the latitude-dominant case where the longitude gap is less
than one cell, the original applies the remaining longitude directly without
rotating that word (floppy `9367`, CD `866b`). The engine had used its
separate LCG and truncated the width instead.

Three constructed floppy replays with the movement-boundary random word
aligned cover a longitude-dominant move, a latitude-dominant move and the
sub-cell remainder. The original and engine saved bodies match apart from
`DS:0` after later rendering. The first takes the random word from the
original trace; the other two set it in both programs. These are bounded
examples, not proof for every state, later RNG history or the CD gameplay
path. See `docs/desert-frost/floppy-troop-contact-20261230.md` and the
opt-in `scripts/check_floppy_march_rng.py`.
