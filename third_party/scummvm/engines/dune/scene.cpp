/* ScummVM - Graphic Adventure Engine
 *
 * ScummVM is the legal property of its developers, whose names
 * are too numerous to list here. Please refer to the COPYRIGHT
 * file distributed with this source distribution.
 *
 * This file is part of the Dune engine.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#include "common/config-manager.h"
#include "common/algorithm.h"
#include "common/file.h"
#include "common/events.h"
#include "common/random.h"
#include "common/str.h"
#include "common/system.h"
#include "common/textconsole.h"
#include "common/util.h"

#include "engines/engine.h"

#include "graphics/font.h"
#include "graphics/fontman.h"
#include "graphics/cursorman.h"
#include "graphics/paletteman.h"

#include "dune/amiga.h"
#include "dune/book.h"
#include "dune/debug.h"
#include "dune/demo.h"
#include "dune/dialogue.h"
#include "dune/harness.h"
#include "dune/hnm.h"
#include "dune/intro.h"
#include "dune/music.h"
#include "dune/palace.h"
#include "dune/panel_transition.h"
#include "dune/portraits.h"
#include "dune/resource.h"
#include "dune/room.h"
#include "dune/saves.h"
#include "dune/scene.h"
#include "dune/sky.h"
#include "dune/attack.h"
#include "dune/sound.h"
#include "dune/sprite.h"
#include "dune/text.h"
#include "dune/world.h"
#include "dune/vision_glance.h"
#include "dune/page_curl.h"

namespace Dune {

namespace {

// Dump and harness runs capture pictures as fast as possible: no real-time
// clock, no flight or panel animations (as intro_scenes.cpp).
bool isFastCapture() {
	// The speedrun check runs as fast as a capture, unless it is watched
	// (dune_speedrun_watch: real-time flights and animations, pauses).
	// dune_real_time keeps a harness run (checkpoints, scripted input) at
	// the original's speed: the fidelity report's timed CD flight.
	return (isDumpRun() && !dumpEveryMillis()) || isDuneFastHarness() ||
		   (ConfMan.hasKey("dune_speedrun") && !ConfMan.hasKey("dune_speedrun_watch"));
}

// The capture runs also skip some rules (deaths, the ending, desert
// landings) so their pictures stay put; the speedrun check keeps them all.
bool g_rulesForced = false; ///< a story setup that checks a death or the ending (GameScreen::forceRules)

bool skipsRules() {
	return isFastCapture() && !ConfMan.hasKey("dune_speedrun") && !g_rulesForced;
}

} // namespace

void GameScreen::forceRules(bool on) {
	g_rulesForced = on;
}

bool GameScreen::capturesAtOnce() const {
	return isFastCapture();
}

namespace {

// GLOBDATA is the original globe outline stream plus two 64x100 lookup
// tables, not a flat bitmap. This is the recovered vga_globe_setup path from
// dune-re, kept here so SEE DUNE MAP renders the actual resource data.
enum GlobeSection { kFarNorth, kNearNorth, kNearSouth, kFarSouth };
struct GlobeSectionLatitude { GlobeSection section; byte latitude; };

} // namespace

byte globeCellColour(byte cell, bool results) {
	// The VGA driver's two pixel paths, chosen by the byte pair vga_globe_init
	// patches from the results flag (floppy DUNEVGA 1D24, CD DNVGA 1E4A).
	const byte terrain = cell & 0x0f, stage = cell & 0x30;
	if (results) {
		// SEE RESULTS (DUNEVGA 1DA3, DNVGA 1EC9): neutral 0x10 + t, Atreides
		// (sprouting 0x10 or land 0x20) 0x20 + t, Harkonnen 0x30 + t; FRESK's
		// 0x24-0x2f are the reds, 0x34-0x3f the blues.
		if (!stage)
			return 0x10 + terrain;
		return stage == 0x30 ? 0x30 + terrain : 0x20 + terrain;
	}
	// STANDARD VISION (DUNEVGA 1D26, DNVGA 1E4C): sprouting sand (stage 0x10,
	// terrain under 8) is drawn 12 higher, on FRESK's greens at 0x20-0x23.
	if (stage == 0x10 && terrain < 8)
		return 0x10 + terrain + 12;
	return 0x10 + terrain;
}

namespace {

bool drawRecoveredGlobe(Graphics::Surface &surface, const Common::Array<byte> &globdata,
		const Common::Array<byte> &map, const Common::Array<byte> &tablat, uint16 rotation, int tilt, bool results = false) {
	// A faithful transcription of madmoose's GlobeRenderer (dune-rust
	// globe_renderer.rs), itself from the original's globe routine.
	// GLOBDATA: an outline stream (per row: ~length, then one latitude byte
	// per column) followed at 3290 by two 64x100 tables, one row per column:
	// map row selector (x2) and a signed cell offset. TABLAT.BIN: 99 rows of
	// big-endian map row start and length. MAP.HSQ holds the pixel rows from
	// 0x62FC, wrapping around each row.
	static const uint kMapStart = 0x62fc;
	static const uint kTableStart = 3290;
	static const uint kRows = 99;
	static const uint kTiltEntries = 4 * kRows - 4;
	if (globdata.size() < kTableStart + 64 * 200 || map.size() <= kMapStart || tablat.size() < kRows * 8)
		return false;

	struct RotationEntry { int rowStart; int rowLength; uint32 fixed; };
	RotationEntry rotationTable[kRows];
	for (uint i = 0; i < kRows; ++i) {
		rotationTable[i].rowStart = (int16)((tablat[i * 8] << 8) | tablat[i * 8 + 1]);
		rotationTable[i].rowLength = (tablat[i * 8 + 2] << 8) | tablat[i * 8 + 3];
		rotationTable[i].fixed = 0;
	}
	uint32 dxax = 398u * rotation;
	dxax &= ~0xffffu;
	rotationTable[0].fixed = dxax;
	dxax += 0x8000;
	const uint32 bx0 = dxax / 398;
	for (uint i = 1; i < kRows; ++i)
		rotationTable[i].fixed = 2 * bx0 * (uint32)rotationTable[i].rowLength;

	GlobeSectionLatitude tiltTable[kTiltEntries];
	uint tiltCount = 0;
	for (int i = 1; i <= 98; ++i) tiltTable[tiltCount++] = { kFarSouth, (byte)i };
	for (int i = 98; i >= 0; --i) tiltTable[tiltCount++] = { kNearSouth, (byte)i };
	for (int i = 1; i <= 98; ++i) tiltTable[tiltCount++] = { kNearNorth, (byte)i };
	for (int i = 98; i >= 2; --i) tiltTable[tiltCount++] = { kFarNorth, (byte)i };
	if (tiltCount != kTiltEntries)
		return false;
	// globe_increment_tilt (CD seg000:ba15) keeps the tilt within +-98.
	tilt = CLIP(tilt, -98, 98);

	auto mapColour = [&](int offset) -> byte {
		const int address = (int)kMapStart + offset;
		if (address < 0 || address >= (int)map.size())
			return 0;
		const byte cell = map[address];
		if (amigaRelease())
			return terrainColour(cell & 0x0f); // the Amiga's ONMAP ramp (map.cpp); no ownership ramps
		return globeCellColour(cell, results);
	};

	const int centerX = 159, centerY = 79;
	for (uint half = 0; half < 2; ++half) {
		uint position = 0;
		int y = 0;
		while (position < globdata.size()) {
			const int8 marker = (int8)globdata[position++];
			if (marker >= 0)
				return false;
			const int lineLength = (byte)(~marker);
			if (!lineLength)
				break;
			for (int x = 0; x < lineLength; ++x) {
				if (position >= globdata.size())
					return false;
				const int n = half == 0 ? (int8)globdata[position++] : -(int)(int8)globdata[position++];
				const int lookup = n + 196 + tilt;
				if (lookup < 0 || lookup >= (int)kTiltEntries)
					continue;
				const GlobeSectionLatitude selected = tiltTable[lookup];
				const uint tableOffset = kTableStart + (uint)x * 200 + selected.latitude;
				const uint rowIndex = globdata[tableOffset] / 2;
				if (rowIndex >= kRows)
					continue;
				int ax = (int8)globdata[tableOffset + 100];
				int rowStart = rotationTable[rowIndex].rowStart;
				int cx = rotationTable[rowIndex].rowLength;
				int dx = (int)(int16)(rotationTable[rowIndex].fixed >> 16);
				switch (selected.section) {
				case kFarNorth: ax = cx - ax; rowStart = -rowStart; break;
				case kNearNorth: rowStart = -rowStart; break;
				case kNearSouth: break;
				case kFarSouth: ax = cx - ax; break;
				}
				cx *= 2;
				const int py = half == 0 ? centerY - y : centerY + y;
				int bp = dx - ax;
				if (bp < 0)
					bp += cx;
				bp += rowStart;
				dx += ax;
				if (centerX - x >= 0 && centerX - x < surface.w && py >= 0 && py < surface.h)
					*(byte *)surface.getBasePtr(centerX - x, py) = mapColour(bp);
				bp = dx - cx;
				if (bp < 0)
					bp += cx;
				bp += rowStart;
				if (centerX + x + 1 >= 0 && centerX + x + 1 < surface.w && py >= 0 && py < surface.h)
					*(byte *)surface.getBasePtr(centerX + x + 1, py) = mapColour(bp);
			}
			++y;
		}
	}
	return true;
}

// Floppy CS:B9F1-BB0A: invert the globe lookup for the single player marker.
bool projectGlobePlayer(const Common::Array<byte> &globdata,
		const Common::Array<byte> &tablat, uint16 rotationIndex, int tilt,
		uint16 longitude, int latitude, int &x, int &y) {
	const uint table = 3290;
	const uint latitudeRow = ABS(latitude);
	if (latitudeRow >= 99 || globdata.size() < table + 64 * 200 || tablat.size() < 99 * 8)
		return false;
	const uint half = (tablat[latitudeRow * 8 + 2] << 8) | tablat[latitudeRow * 8 + 3];
	const uint32 unit = (((uint32)rotationIndex << 16) + 0x8000) / 398;
	const uint rowRotation = latitudeRow == 0 ? rotationIndex : (2 * unit * half) >> 16;
	int delta = (int)(((uint32)(2 * half) * longitude + 0x8000) >> 16) - rowRotation;
	bool negative = delta < 0;
	delta = ABS(delta);
	if (delta >= (int)half) {
		delta = 2 * half - delta;
		negative = !negative;
	}
	const bool far = delta >= (int)(half / 2);
	if (far)
		delta = 2 * (half / 2) - delta;

	// BA55..BA7F: scan the same 64 column blocks, retaining the found
	// latitude position when moving to the next block.
	uint offset = table, remaining = 100, column = 0, previousRemaining = 100;
	bool selected = false;
	while (offset < table + 64 * 200) {
		bool found = false;
		while (remaining) {
			const byte v = globdata[offset++];
			--remaining;
			if (v == latitudeRow * 2) {
				found = true;
				break;
			}
		}
		if (!found) {
			remaining = previousRemaining;
			selected = true;
			break;
		}
		++remaining;
		if (delta <= globdata[offset + 99]) {
			selected = true;
			break;
		}
		previousRemaining = remaining;
		++column;
		offset += 199;
	}
	if (!selected)
		return false;
	uint16 lookup = (uint16)(100 - remaining);
	if (far)
		lookup = (byte)-lookup;
	if (latitude < 0)
		lookup |= 0xff00;

	// BA8F..BAAD: inverse search of DS:8702..8802, a128-word subset of
	// the196-word tilt table atDS:86BE. Formula matches B92C and all196
	// words of explore08/09 original DS snapshots.
	auto tiltEntry = [&](int index) -> uint16 {
		const int n = tilt + 98 - index;
		if (n > 98)
			return (byte)(n - 197);
		if (n >= 0)
			return (uint16)n;
		if (n >= -98)
			return 0xff00 | (uint16)-n;
		return 0xff00 | (byte)(-197 - n);
	};
	int tableIndex = -1;
	for (int i = 34; i < 162; ++i) {
		if (tiltEntry(i) == lookup) {
			tableIndex = i;
			break;
		}
	}
	if (tableIndex < 0)
		return false;
	const int vertical = tableIndex - 98;
	const bool south = vertical < 0;
	const uint target = ABS(vertical);

	// BAAF..BAE3: find the outline row whose column sample is closest,
	// accepting an unsigned error of at most2, as the original does.
	uint stream = 0, best = 255, bestRow = 0;
	for (uint row = 0; row < 54; ++row) {
		const uint width = (byte)~globdata[stream++];
		if (!width || width <= column)
			break;
		const uint difference = (byte)(globdata[stream + column] - target);
		stream += width;
		if (difference < best) {
			best = difference;
			bestRow = row;
			if (!difference)
				break;
		}
	}
	if (best > 2)
		return false;
	x = 160 + (negative ? -(int)column : (int)column);
	y = 79 + (south ? (int)bestRow : -(int)bestRow);
	return true;
}

} // namespace

namespace {

// dune_globe_dump=<dir> (scripts/check_globe_results.sh): every globe draw
// writes the sampler's palette indices before the panels and Paul's arrow
// (globe-NNN.idx, rows 0-151), the live map (globe-NNN.map) and the phase,
// the tilt and the mode (globe-NNN.txt), for scripts/globe_ref.py.
void dumpGlobeState(const Graphics::Surface &surface, const Common::Array<byte> &map, uint16 rotation, int tilt, bool results) {
	static uint counter = 0;
	const Common::Path dir(ConfMan.get("dune_globe_dump"));
	const Common::String name = Common::String::format("globe-%03u", counter++);
	Common::DumpFile idx;
	if (idx.open(dir.appendComponent(name + ".idx"), true)) {
		for (int y = 0; y < 152 && y < surface.h; ++y)
			idx.write(surface.getBasePtr(0, y), 320);
		idx.close();
	}
	Common::DumpFile mapFile;
	if (mapFile.open(dir.appendComponent(name + ".map"), true)) {
		mapFile.write(map.data(), map.size());
		mapFile.close();
	}
	Common::DumpFile info;
	if (info.open(dir.appendComponent(name + ".txt"), true)) {
		info.writeString(Common::String::format("phase %u tilt %d %s\n", (398u * rotation) >> 16, tilt,
				results ? "results" : "standard"));
		info.close();
	}
}

} // namespace

bool drawDuneGlobe(OSystem *system, Graphics::Surface &surface, Resource &resources,
		const Common::Array<byte> &mapData, uint16 rotation, int tilt, uint results, const Location &player,
		bool resultsColours) {
	Common::Array<byte> globeData, tablatData, freskData;
	if (!resources.load("GLOBDATA.HSQ", globeData)
			|| !resources.load("TABLAT.BIN", tablatData) || !resources.load("FRESK.HSQ", freskData))
		return false;
	Sprite fresk(system, freskData);
	byte planet[16 * 3];
	Common::Array<byte> onmapData;
	const bool amigaPlanet = amigaRelease() && resources.load("ONMAP.HSQ", onmapData);
	if (amigaPlanet) {
		// The Amiga's FRESK has its own colours at 16-31; the planet wears the
		// map's (ONMAP), as the recording's globe shows.
		Sprite(system, onmapData).setPalette();
		system->getPaletteManager()->grabPalette(planet, 16, 16);
	}
	if (!fresk.setPalette())
		return false;
	if (amigaPlanet) {
		system->getPaletteManager()->setPalette(planet, 16, 16);
		amigaMirrorUiColours(system);
	}
	// Floppy CS:B749 fills with F1, draws the ring and globe, then B77D
	// draws the sliding house panels. Never erase rectangles over the sphere.
	surface.fillRect(Common::Rect(0, 0, 320, 152), 0xf1);
	fresk.drawFrame(2, &surface, 91, 20);
	// The recovered sampler's tilt convention is opposite to DS:297C;
	// retain its existing convention for the prologue's separate caller.
	// The colours follow the results flag (floppy ds:FEF2), which flips after
	// the panels have slid open (CS:B86A) and before they slide shut (B860).
	const bool ok = drawRecoveredGlobe(surface, globeData, mapData, tablatData, rotation, -tilt, resultsColours);
	if (ok && ConfMan.hasKey("dune_globe_dump"))
		dumpGlobeState(surface, mapData, rotation, tilt, resultsColours);
	// Open, the panels rest at -96 and 310 and leave a strip at each side
	// (floppy CS:b77d in steps of 16, CD b87e); elsewhere 112.
	const int full = resources.amiga() || resources.segaCd() ? 112 : 96;
	const int slide = (int)MIN<uint>(results, 100) * full / 100;
	fresk.drawFrame(0, &surface, -slide, 0);
	fresk.drawFrame(1, &surface, 214 + slide, 0);
	int playerX, playerY;
	Common::Array<byte> iconData;
	if (ok && projectGlobePlayer(globeData, tablatData, (uint16)((398u * rotation) >> 16), tilt,
			player.longitude, player.latitude, playerX, playerY) && resources.load("ICONES.HSQ", iconData)) {
		// Floppy CS:BB0B: the player's arrow, with its bottom at the projection.
		Sprite icons(system, iconData);
		icons.drawFrame(0x36, &surface, playerX, playerY - 16);
	}
	uint lit = 0;
	for (int y = 20; y < 140; ++y)
		for (int x = 100; x < 220; ++x)
			if (*(const byte *)surface.getBasePtr(x, y))
				++lit;
	debug(1, "Dune: globe %s, %u pixels in the ring", ok ? "drawn" : "FAILED", lit);
	return ok;
}

bool drawGlobeSphere(OSystem *system, Graphics::Surface &surface, Resource &resources, uint16 rotation, int tilt) {
	Common::Array<byte> mapData, globeData, tablatData;
	if (!resources.load("MAP.HSQ", mapData) || !resources.load("GLOBDATA.HSQ", globeData)
			|| !resources.load("TABLAT.BIN", tablatData))
		return false;
	(void)system;
	return drawRecoveredGlobe(surface, globeData, mapData, tablatData, rotation, tilt);
}

GameScreen::GameScreen(OSystem *system, Resource &resources, StartupLog &log) :
		_system(system), _resources(resources), _log(log), _panel(system, resources), _shipmentSound(system),
		_harvesterSound(system), _mode(kRoom),
		_room(kPalaceFirstRoom), _viewOk(false), _world(_state, resources, log), _sentences(nullptr),
		_dialogue(nullptr), _conditions(nullptr), _conversation(nullptr), _book(nullptr), _map(nullptr),
		_saves(nullptr), _menu(kMenuNone), _menuStatus(0xffff), _music(nullptr), _musicOn(false), _amigaMusic(2), _musicOrder(0),
		_quitRequested(false), _troopId(0), _troopFromMap(false), _troopChoosing(false), _recruiting(false), _troopFromRoom(false),
		_hireTroop(0),
		_clockStart(0), _talkWho(0), _talkVariant(0), _talkEnded(false), _talkRecruit(0), _talkRecruitOk(false), _talkSheet(nullptr), _talkLine(0), _talkPage(0), _talkAnimation(0), _talkFrame(0), _talkStart(0),
		_talkFirstFrame(0), _talkIdleSeen(false), _mirrorStep(0), _idleRandom("dune-portrait"),
		_talkAnimating(false) {
	_surface.create(320, 200, Graphics::PixelFormat::createFormatCLUT8());
	memset(_backdropPalette, 0, sizeof(_backdropPalette));
	for (uint i = 0; i < Panel::kCommandRows; ++i) {
		_rowActions[i] = kRowNone;
		_rowArguments[i] = 0;
	}
}

GameScreen::~GameScreen() {
	stopVoice("game closed");
	endNightBattle();
	delete _talkSheet;
	delete _lingerSheet;
	delete _captainFace;
	delete _popupSheet;
	delete _saves;
	delete _map;
	delete _book;
	delete _conversation;
	delete _conditions;
	delete _dialogue;
	delete _sentences;
	_surface.free();
}

// ---- Text helpers -----------------------------------------------------------

void GameScreen::drawSceneText(const char *text, int y, uint32 colour) {
	const Graphics::Font *font = FontMan.getFontByUsage(Graphics::FontManager::kGUIFont);
	if (!font)
		font = FontMan.getFontByUsage(Graphics::FontManager::kBigGUIFont);
	if (font)
		font->drawString(&_surface, text, 0, y, 320, colour, Graphics::kTextAlignCenter);
}

// ---- The world ----------------------------------------------------------------

void GameScreen::startNewGame() {
	stopVoice("new game");
	_sceneActive = false;
	_pendingScene = 0;
	_endingWaits = false;
	_cast.clear();
	_finalPicture = 0;
	_desert = false;
	_walking = false;
	_commList = -1;
	_commSender = 0;
	_troopEquipment = false;
	_troopScene = 0;
	_state.newGame();
	_world.loadInitialData();
	_panel.setHeadIndex(_state.b(GameState::kHeadIndex));
	_world.prepareNewGame();
	_world.applyCelimynTuekFix(); // dune_fix_celimyn_tuek (off = as the original)
	if (_world.dos()) {
		if (_dialogue)
			_dialogue->load(_resources, _log);
		_state.setB(0xfc, 1);
	}
	// The executable runs the phase triggers twice at startup (seg000:00b9, 00bc).
	// Their lines stay said: the DOS dialogue is loaded before them.
	runPhaseTriggers();
	runPhaseTriggers();
	if (!_world.dos()) {
		// Keep the other editions' existing startup ordering.
		_state.setB(0xfc, 1);
		if (_dialogue)
			_dialogue->load(_resources, _log);
	}
	_menu = kMenuNone;
	_clockStart = 0;
	_hireTroop = 0;
	_roomRowSkip = 0; // a new game starts on the first page of room rows
	_keepRowSkip = _talkRowSkipKept = _talkFromRow = false;
	dropPortrait();
	_keepPortrait = false;
	_world.setPosition(_world.currentLocation(), kPalaceFirstRoom);
	headFold("the room view"); // ui_enter_room_view (CD 1860, floppy 1bb4)
	_viewSky = -1; // nothing to compare the first view with
	showRoom(kPalaceFirstRoom);
	if (_world.dos() && !_world.floppy())
		_log.line(Common::String::format("Text: language %u, mode %u at the start", _resources.language(), _voiceMode));
}

uint GameScreen::day() const {
	// get_ingame_day_3_periods_later (seg000:1ad1) mod 365, plus one (seg000:1a6b).
	_panel.setTimeOfDay(_world.timeSlot());
	return (uint)((_state.w(GameState::kGameTime) + 3) >> 4) % 365 + 1;
}

uint GameScreen::skyPaletteFor(uint16 gameTime) {
	// sky_palette_id_for_time (CD 395f, floppy 3bed): the table at CD ds:2280
	// (floppy ds:28d6) by the period of the day, plus four records per day
	// of the week: al = time & 0x0f, ah = (time >> 2) & 0x1c. The offset
	// table's entries 8-39 are the 32 records (sunrise, day, sunset, night
	// for days 0-7). Checked against the DAC of the captures: floppy
	// evening/e39 (time 0x0c: 10), go-search se-03 (0x25: 17), CD cd-dream
	// cdd-3 (0x08: 9).
	static const byte kTable[16] = { 8, 8, 9, 9, 9, 9, 9, 9, 9, 9, 9, 10, 10, 11, 11, 11 };
	return (uint)(kTable[gameTime & 0x0f] + ((gameTime >> 2) & 0x1c)) - 8;
}

uint GameScreen::skyPalette() const {
	return skyPaletteFor(_state.w(GameState::kGameTime));
}

bool GameScreen::loadSkyRecord(uint record, bool skyDn, byte *rgb6) {
	// open_sky_or_skydn_palette (CD 3971: resource 0x28 + ds:22e3; floppy
	// 3bff: 0x28): the record's colours, 6-bit, into the sky's ranges.
	Common::Array<byte> data;
	if (!_resources.load(skyDn ? "SKYDN.HSQ" : "SKY.HSQ", data) || data.size() < 2)
		return false;
	const uint32 table = READ_LE_UINT16(data.data());
	const uint entry = 8 + record;
	if (table + 2 * entry + 2 > data.size())
		return false;
	const uint32 position = table + READ_LE_UINT16(data.data() + table + 2 * entry);
	if (position + 6 > data.size() || READ_LE_UINT16(data.data() + position) != 0)
		return false;
	const uint count = data[position + 5];
	const byte *rgb = data.data() + position + 6;
	if (position + 6 + 3 * count > data.size())
		return false;
	// CD 398c-39b4 (floppy 3c16-3c35): 151 colours at 73 (SKYDN) or 80 at
	// 128 (SKY), then the next 16 (CD 0x30 bytes; floppy 15, 0x2d) at 240.
	const uint first = skyDn ? 73 : 128, main = skyDn ? 151 : 80;
	const uint tail = MIN<uint>(_world.floppy() ? 15 : 16, count > main ? count - main : 0);
	for (uint i = 0; i < MIN(main, count) * 3; ++i)
		rgb6[first * 3 + i] = rgb[i] & 0x3f;
	for (uint i = 0; i < tail * 3; ++i)
		rgb6[240 * 3 + i] = rgb[main * 3 + i] & 0x3f;
	return true;
}

void GameScreen::writeSkyLight() {
	const uint first = _sky.skyDn ? 73 : 128, main = _sky.skyDn ? 151 : 80;
	const uint tail = _world.floppy() ? 15 : 16;
	byte rgb[256 * 3];
	for (uint i = 0; i < 256 * 3; ++i)
		rgb[i] = (byte)(_sky.live[i] << 2 | _sky.live[i] >> 4);
	_system->getPaletteManager()->setPalette(rgb + first * 3, first, main);
	_system->getPaletteManager()->setPalette(rgb + 240 * 3, 240, tail);
}

void GameScreen::setSkyPalette(bool skyDn) {
	// set_sky_palette (CD 388d, floppy 3b13): ds:46df = 1; with a blend
	// running toward this record the live colours stay (38a2 re-aims it to
	// another record with 0x30 steps left); else the record is written.
	_sky.active = true;
	const int record = (int)skyPalette();
	if (_sky.steps && _sky.skyDn == skyDn) {
		if (_sky.record != record) {
			_sky.steps = 0x30;
			_sky.record = record;
			loadSkyRecord((uint)record, skyDn, _sky.target);
		}
	} else {
		_sky.steps = 0;
		_sky.skyDn = skyDn;
		_sky.record = record;
		loadSkyRecord((uint)record, skyDn, _sky.live);
		memcpy(_sky.target, _sky.live, sizeof(_sky.target));
	}
	writeSkyLight();
}

void GameScreen::skyPeriodChanged(bool blend) {
	// run_events_for_current_time_period's sky refresh (CD 38e1 from 1b43,
	// floppy 3b7b): only while an outdoor view is up, when the hour's record
	// differs from the one shown: the record becomes the target, 0x40 steps,
	// and the step task (CD 3916, floppy 3bb1) every 0x10 ticks.
	if (!_sky.active || _sky.record < 0)
		return;
	const int record = (int)skyPalette();
	if (record == _sky.record)
		return;
	_sky.record = record;
	loadSkyRecord((uint)record, _sky.skyDn, _sky.target);
	if (!blend) {
		// Capture runs keep their pictures independent of time.
		memcpy(_sky.live, _sky.target, sizeof(_sky.live));
		_sky.steps = 0;
		return;
	}
	if (!_sky.steps)
		_sky.next = _system->getMillis() + kSkyStepMillis;
	_sky.steps = 0x40;
	_log.line(Common::String::format("Sky: blending to record %u", (uint)record + 8));
}

void GameScreen::waitForNextFrame() {
	if (!_world.floppy() || !_sky.active) {
		_system->delayMillis(10);
		return;
	}
	const uint32 now = _system->getMillis();
	uint32 delay = duneInputDelay(now, 10);
	if (_sky.steps)
		delay = (uint32)CLIP<int32>((int32)(_sky.next - now), 0, (int32)delay);
	if (delay)
		_system->delayMillis(delay);
	// The floppy's frame-task dispatcher presents a due palette change
	// before the next room interaction can sample the screen.
	if (_sky.steps)
		updateSkyBlend(_system->getMillis());
}

void GameScreen::updateSkyBlend(uint32 now) {
	// The step task (CD 3916 / floppy 3bb1): vga_fade_step with the steps
	// left, then one less; it stops when the view is left (ds:46df = 0,
	// ui_teardown_room_view CD 18de) or at 0.
	if (!_sky.steps)
		return;
	if ((_mode != kRoom && _mode != kTalk && !(_skyInFlight && _world.dos())) || (_world.dos() && !_sky.active)) {
		_sky.steps = 0; // a room without a sky left ds:46df clear
		return;
	}
	bool stepped = false;
	while (_sky.steps && (int32)(now - _sky.next) >= 0) {
		for (uint i = 0; i < 256 * 3; ++i) {
			const int live = _sky.live[i], target = _sky.target[i];
			_sky.live[i] = (byte)(live + (target - live) / (int)_sky.steps);
		}
		--_sky.steps;
		_sky.next += kSkyStepMillis;
		stepped = true;
	}
	if (!stepped || _skyInFlight)
		return;
	if (_mode == kRoom) {
		writeSkyLight();
		_system->updateScreen();
	} else if (_world.dos() && _mode == kTalk && !_visionDream && !_cabinView) {
		// The step task writes the DAC under a talk too; the view is drawn
		// again so that the portrait's own colours stay on top.
		drawTalk();
	} else {
		return;
	}
	if (!_sky.steps)
		_log.line(Common::String::format("Sky: record %u reached", (uint)_sky.record + 8));
}

uint32 GameScreen::roomSpiralMillis(uint steps, uint refreshRemainder) const {
	if (!_world.floppy())
		return steps * kSpiralStepMillis;
	// Elapsed time since the first retrace after driver entry. One clear
	// grid precedes it. STOSB then clears two grids in the same retrace
	// window; MOVSB reveals one. Step 131 is the final retrace.
	if (steps < 2)
		return 0;
	const uint retraces = steps <= 65 ? (steps - 2) / 2 : 32 + steps - 66;
	return (refreshRemainder + retraces * 1000 + 69) / 70;
}

void GameScreen::spiralPresent(uint32 actionTime) {
	// vga_transition 0x2a (segvga 2eea, from ui_present_room_screen at CD
	// 0fac / the floppy's WAIT verbs): the old picture of the 152-row view
	// goes to black, one pixel of every 8x8 block per step through a spiral
	// (walked backwards), then the new palette is set and the new picture
	// comes back through the spiral forwards; a step every 3 PIT counts.
	static const uint16 kSpiral[65] = {
		0x08c0, 0x08c1, 0x08c2, 0x08c3, 0x08c4, 0x08c5, 0x08c6, 0x08c7, 0x0787, 0x0647, 0x0507, 0x03c7,
		0x0287, 0x0147, 0x0007, 0x0006, 0x0005, 0x0004, 0x0003, 0x0002, 0x0001, 0x0000, 0x0140, 0x0140,
		0x0280, 0x03c0, 0x0500, 0x0640, 0x0780, 0x0781, 0x0782, 0x0783, 0x0784, 0x0785, 0x0786, 0x0646,
		0x0506, 0x03c6, 0x0286, 0x0146, 0x0145, 0x0144, 0x0143, 0x0142, 0x0141, 0x0281, 0x03c1, 0x0501,
		0x0641, 0x0642, 0x0643, 0x0644, 0x0645, 0x0505, 0x03c5, 0x0285, 0x0284, 0x0283, 0x0282, 0x03c2,
		0x0502, 0x0503, 0x0504, 0x03c4, 0x03c3
	};
	byte oldPalette[256 * 3], newPalette[256 * 3];
	Common::Array<byte> screen(320 * 152);
	for (int y = 0; y < 152; ++y)
		memcpy(screen.data() + y * 320, _surface.getBasePtr(0, y), 320);
	_system->getPaletteManager()->grabPalette(oldPalette, 0, 256);
	const bool animate = !isFastCapture() && !_quitRequested;
	_holdPresent = animate;
	_outerTransition = true;
	drawRoom(); // the new picture and palette, shown at the end
	_outerTransition = false;
	_holdPresent = false;
	if (!animate)
		return;
	_system->getPaletteManager()->grabPalette(newPalette, 0, 256);
	_system->getPaletteManager()->setPalette(oldPalette, 0, 256);
	const bool floppy = _world.floppy();
	// At 12 MIPS the original WAIT handler reaches the VGA driver in
	// 53 ms (floppy 135b to display driver 2d71). Include the time
	// already used for the turn simulation and scene composition.
	const uint32 now = _system->getMillis();
	const uint32 ready = actionTime + kFloppyWaitPrepareMillis;
	if (floppy && (int32)(ready - now) > 0)
		waitPumping(ready - now);
	const uint32 start = _system->getMillis();
	// The first pair follows the initial clear at the next VGA retrace.
	const uint32 refreshPhase = ((start % 1000) * 70) % 1000;
	// Keep the fractional time to retrace until the final rounding. A
	// millisecond backend must never present before the nominal VGA edge.
	const uint32 refreshRemainder = (1000 - refreshPhase) % 1000;
	uint stepCount = 0;
	for (uint pass = 0; pass < 2; ++pass) {
		if (pass == 1)
			_system->getPaletteManager()->setPalette(newPalette, 0, 256);
		for (uint i = 0; i < ARRAYSIZE(kSpiral); ++i) {
			const uint offset = kSpiral[pass ? i : ARRAYSIZE(kSpiral) - 1 - i];
			for (uint group = 0; group < 152 / 8; ++group)
				for (uint column = 0; column < 40; ++column) {
					const uint at = offset + group * 0xa00 + column * 8;
					if (at < screen.size())
						screen[at] = pass ? *(const byte *)_surface.getBasePtr(at % 320, at / 320) : 0;
				}
			++stepCount;
			const uint32 due = start + roomSpiralMillis(stepCount, refreshRemainder);
			const uint32 now = _system->getMillis();
			if (floppy && (int32)(due - now) > 0)
				waitPumping(due - now);
			_system->copyRectToScreen(screen.data(), 320, 0, 0, 320, 152);
			_system->updateScreen();
			const uint32 presented = _system->getMillis();
			if (!floppy && (int32)(due - presented) > 0)
				waitPumping(due - presented);
		}
	}
	if (floppy) {
		const uint32 due = start + roomSpiralMillis(stepCount + 1, refreshRemainder), now = _system->getMillis();
		if ((int32)(due - now) > 0)
			waitPumping(due - now);
	}
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	_system->updateScreen();
}

bool GameScreen::viewDrawsSky(uint room) const {
	// The draws that reach set_sky_palette (floppy CS:3b13, CD seg000:388d):
	// the desert (floppy 3a9b-3ae8, CD 37dc-37f1), a place's room 1 whatever
	// its type (floppy 3c6d-3c90, CD 39ec-3a1d), the palace balcony (0x2005)
	// and room 0x1005. Every other room leaves the flag clear.
	if (_desert)
		return true;
	const uint at = (uint)(_world.placeType() << 8) | room;
	return room == 1 || at == 0x2005 || at == 0x1005;
}

bool GameScreen::noteViewSky() {
	// True when the present about to be shown dissolves. The night attack's
	// present (ds:2b: floppy 3093-30ae, CD 2dda-2df8) clears ds:423b and
	// leaves the value to compare with alone.
	if (!_world.dos() || _mode != kRoom || _finalPicture || _ending || _state.b(0x2b))
		return false;
	const int sky = viewDrawsSky(_room) ? 1 : 0;
	const int before = _viewSky;
	_viewSky = sky;
	// Inside another transition (the spiral, a mosaic, the panel fold) the
	// original finds both segments equal and shows nothing of its own
	// (floppy 30e9-30f0, CD 2e36-2e3d).
	if (before < 0 || before == sky || _holdPresent || _outerTransition || _quitRequested)
		return false;
	// Capture runs keep their pictures and times, but for the walk out of a
	// floppy sietch, which has its own capture to match.
	return !isFastCapture() || isRecording() || (_walkSietchExit && isDuneHarnessRun());
}

void GameScreen::dissolveSceneShot() {
	// Action 9's shot comes in through the view dissolve whatever its sky
	// (floppy 1835-183a, CD 148d-1495: al = 0x10); action 0 cuts.
	if (!_world.dos() || (isFastCapture() && !isRecording()) || _quitRequested)
		return;
	byte oldPalette[256 * 3];
	_system->getPaletteManager()->grabPalette(oldPalette, 0, 256);
	_mode = kRoom;
	_holdPresent = true;
	drawRoom();
	_holdPresent = false;
	_log.line("View: dissolve for the scene's next shot");
	dissolveView(oldPalette);
}

void GameScreen::dissolveView(const byte *oldPalette) {
	// Effect 0x10 (floppy segvga 2c63, 2c4a and 2c82; the CD driver's 2dc3 is
	// the same code): the 152 view rows go to colour 0 and come back as the
	// new picture, one pixel of every 4x4 cell a step, 16 steps each way, the
	// new palette set between the two. The panel changes at the end (the
	// caller copies the whole back buffer).
	byte newPalette[256 * 3];
	Common::Array<byte> screen(320 * 152);
	Graphics::Surface *shown = _system->lockScreen();
	for (int y = 0; y < 152; ++y)
		memcpy(screen.data() + y * 320, shown->getBasePtr(0, y), 320);
	_system->unlockScreen();
	_system->getPaletteManager()->grabPalette(newPalette, 0, 256);
	_system->getPaletteManager()->setPalette(oldPalette, 0, 256);

	// A walk's click handler prepares the new view before the first VGA write
	// (about 55 ms on the measured floppy). Each sweep then starts on retrace
	// at 70 Hz. The original writes its 80 by 38 pixels in raster order; the
	// STOSB loop takes about 1.03 ms and the MOVSB loop about 1.28 ms. The
	// steps go by the clock: a slow host drops frames, not time.
	const uint32 start = _walkClick ? _walkClick : _system->getMillis();
	const uint lead = _walkClick ? 55 : 0;
	const uint pixels = 80 * 38;
	const bool recording = isRecording();
	uint written = 0;
	beginBlockingInput();
	recordFrame(_system, lead);
	while (!_quitRequested) {
		const uint elapsed = _system->getMillis() - start;
		const uint us = (CLIP<uint32>(elapsed, lead, lead + 500) - lead) * 1000;
		const uint step = MIN<uint>(us * 70 / 1000000, 32);
		const uint sinceSweep = us - step * 1000000 / 70;
		const uint sweepTime = step < 16 ? 1030 : 1280;
		const uint end = step == 32 ? 32 * pixels :
				step * pixels + MIN<uint>(sinceSweep, sweepTime) * pixels / sweepTime;
		if (written < end) {
			while (written < end) {
				const uint grid = written / pixels, i = written % pixels;
				if (written == 16 * pixels)
					_system->getPaletteManager()->setPalette(newPalette, 0, 256);
				const byte *offset = kDissolveOrder[grid % 16];
				const uint x = (i % 80) * 4 + offset[0], y = (i / 80) * 4 + offset[1];
				screen[y * 320 + x] = grid < 16 ? 0 : *(const byte *)_surface.getBasePtr(x, y);
				++written;
				// A delayed host refresh can cover several VGA retraces.
				// Keep every completed sweep in the recorded movie.
				if (recording && written % pixels == 0) {
					_system->copyRectToScreen(screen.data(), 320, 0, 0, 320, 152);
					recordFrame(_system, (grid + 1) * 1000 / 70 - grid * 1000 / 70);
				}
			}
			_system->copyRectToScreen(screen.data(), 320, 0, 0, 320, 152);
			_system->updateScreen();
		}
		if (step == 32)
			break;
		const uint next = elapsed < lead ? lead : lead + (step + 1) * 1000 / 70;
		const uint delay = elapsed >= lead && sinceSweep < sweepTime ? 1 : CLIP<int>((int)next - (int)elapsed, 1, 4);
		waitPanelTransition(delay);
	}
	endBlockingInput();
	_system->getPaletteManager()->setPalette(newPalette, 0, 256);
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	_system->updateScreen();
}

void GameScreen::passTime(uint slots) {
	// Floppy CS:1ed3-1f12, CD seg000:1b90-1bcf: the end of a period draws the
	// room again only where ds:4297 (CD 473b) is set: a hired troop arrived in
	// Paul's place while the room's rows were up and he stood in room 2, or in
	// room 1 while ds:2b is set (CS:90c5-90f3, CD 83c9-83f7), the battle round
	// him ended (CS:1f55, CD 1c12) or began (CS:2321, CD 2009), or the place
	// under him changed (CS:7b49, CD 6de1). Only then are the people built
	// again (CS:1eee -> 3065 -> 315a, CD 1ba9 -> 2db1 -> 2eb2) and the rows
	// shown from their first page (CS:31a2, CD 2efb). Nothing else a period
	// does to a troop does either, and no arrival does while a talk or the map
	// is up.
	const bool battleWas = _state.b(0x2b) != 0;
	const uint roomWas = _world.room();
	bool arrived = false;
	auto hiredHere = [&](Common::Array<uint> &hired) {
		Common::Array<uint> ids;
		_world.troopsAt(_world.currentLocation(), ids);
		for (uint i = 0; i < ids.size(); ++i) {
			const Troop t = _world.troop(ids[i]);
			if (!t.harkonnen() && t.hired())
				hired.push_back(ids[i]);
		}
	};
	const bool rowsUp = _world.dos() && _mode == kRoom && !_desert && !_sceneActive && !_palacePlan &&
			_commList < 0 && _world.room() == (battleWas ? 1u : 2u);
	Common::Array<uint> before;
	if (rowsUp)
		hiredHere(before);
	const uint place = _world.currentLocation();
	const byte type = _world.placeType();
	_world.setTroopOnScreen(_world.dos() && _mode == kTroop ? _troopId : 0);
	_world.advanceTime(slots);
	// A period can move the story (CD 6c46, prospecting's 0x10): the DOS
	// programs set the phase at once (121f).
	if (_world.dos())
		if (const byte phase = _world.takeRequestedPhase())
			setGamePhase(phase);
	_world.setTroopOnScreen(0);
	if (isDuneHarnessRun())
		_log.line(Common::String::format("Clock: time %#x", _state.w(GameState::kGameTime)));
	if (rowsUp) {
		Common::Array<uint> after;
		hiredHere(after);
		for (uint i = 0; i < after.size() && !arrived; ++i)
			arrived = Common::find(before.begin(), before.end(), after[i]) == before.end();
	}
	// Floppy CS:7b49, CD seg000:6de1: the fortress Paul is in turning sietch
	// flags a redraw whatever room he is in and with no room menu needed
	// (CS:1eec-1ef1 -> 1f15, CD 1ba9-1bae -> 1bd2). It reads the sietch's
	// rooms and builds the people. Out in the desert ds:06 is no place
	// (CS:7b43); the engine keeps the last one there.
	const bool turned = _world.dos() && !_desert && _world.currentLocation() == place && _world.placeType() != type;
	if (turned) {
		_room = _world.room(); // a sietch has no room 3: Paul is in room 2
		refreshRooms();
	}
	if (arrived || turned)
		buildPeopleOnRedraw();
	_clockStart = _system->getMillis();
	// The periods' sky refresh (CD 38e1 from 1b43): a blend in play, at once
	// in capture runs, whose pictures must not depend on time (the WAIT
	// verbs blend in them too: the fidelity report times them).
	skyPeriodChanged(!isFastCapture() || _waitingBlend);
	if (_world.takeEmperorEnding()) {
		_endingText = "As Paul Atreides failed";
		_endingCode = 7; // pending_room_screen_request 7: the Emperor's patience (seg000:215f)
		emperorEnding();
		return;
	}
	if (battleCheck())
		return;
	if (_mode == kRoom && !_holdRedraw) {
		// The engine draws after every period (the day counter, and the sky
		// when the hour turned); on the DOS releases the page of rows stays
		// unless the original draws the room again.
		_keepRowSkip = _world.dos() && !arrived && !turned && battleWas == (_state.b(0x2b) != 0) &&
				place == _world.currentLocation() && roomWas == _world.room();
		_keepPortrait = _keepRowSkip;
		drawRoom();
	}
}

void GameScreen::buildPeopleOnRedraw() {
	if (!_world.dos())
		return;
	// The original's redraw closes an open talk (CS:3065 -> 315a -> cd7a, CD
	// 2db1 -> 2eb2 -> d338, and cd06, CD d2bd, for a fortress turned sietch:
	// the talk menu's close is CS:a278, CD 97cf). The engine leaves the talk
	// open instead, so the speaker keeps his slot until it closes, and the
	// close builds the people.
	if (_mode == kTalk) {
		_world.keepRoomTroops();
		_buildAtTalkClose = true;
		return;
	}
	_world.buildRoomTroops();
	_world.captainEnters();
}

bool GameScreen::rebuildAfterPeriods() {
	// The periods of these verbs draw nothing themselves (CS:139f, CD 0fd9,
	// sets ds:4236, CD 46da, which the period's end reads at 1f02 and 1f1f,
	// CD 1bbf and 1bdc). Out in the desert, the only place with the wait verbs
	// (31a2 -> 324e), the classifier returns at once (CS:33e4-33eb, CD
	// 3140-3147).
	if (!_world.dos() || _mode != kRoom || _desert || _ending || _quitRequested)
		return false;
	_roomRowSkip = 0;
	_world.buildRoomTroops();
	_world.captainEnters();
	return true;
}

bool GameScreen::battleCheck() {
	// night_attack_period_step (seg000:1bec): a death pending in the battle
	// (ds:46d9 = 6, COMMAND 0xc0) ends the game; a battle over clears ds:2b.
	if (_world.takePaulFate() == 6) {
		_battle = false;
		// COMMAND 0xc0 on the CD: two records after "You know what?..."
		// (0xbe); found by its neighbour, as the floppy's numbering differs.
		const uint16 shot = _panel.findCommand("You know what?", true);
		const Common::String text = shot != 0xffff ? _panel.commandString(shot + 2) : Common::String();
		_log.line(Common::String::format("Battle: Paul dies in the battle (\"%s\")", text.c_str()));
		_endingText = text.size() > 12 ? text.substr(0, 12) : text;
		_endingCode = 6; // ds:46d9 = 6: Paul killed in the battle
		emperorEnding();
		return true;
	}
	// Each period of a battle sets its picture again (floppy 1f2f-1f3a); the
	// period a raid begins in does not (2318-2328).
	if (_battle && _world.dos() && _world.placeInBattle(_world.currentLocation()))
		_world.setBattleSprite(_world.currentLocation());
	if (!_battle && _state.b(0x2b) && !_desert && _world.placeInBattle(_world.currentLocation())) {
		// A Harkonnen raid on the sietch where Paul is (CD 2000-2010, floppy
		// 2318-2328): he is moved to its room 1, and the night battle begins.
		_battle = true;
		_room = _world.room();
		refreshRooms();
		// Floppy CS:2321, CD seg000:2009, flags a redraw (1eec -> 315a, CD
		// 1ba9 -> 2eb2): the room's people are built with ds:2b set, so its
		// troops stand in room 1.
		buildPeopleOnRedraw();
		_log.line(Common::String::format("Battle: the Harkonnens attack place %u with Paul there", _world.currentLocation()));
	}
	if (_battle && !_world.placeInBattle(_world.currentLocation())) {
		_battle = false;
		_state.setB(0x2b, 0);
		// Floppy CS:1f49-1f55, CD seg000:1c06-1c12: the room is drawn again,
		// which builds its people, a captive captain's state with them
		// (CS:346d-348e, CD 31c9-31ea).
		buildPeopleOnRedraw();
		_log.line(Common::String::format("Battle: the battle at place %u is over", _world.currentLocation()));
	}
	return false;
}

void GameScreen::rideWormTo(int destination, bool avoidUnsafe) {
	// map_confirm_travel_and_close (seg000:4703) in travel mode 2: calling a
	// worm ends a battle; the first ride is phase 0x50 (ds:0a bit 6,
	// charisma + 40); no ornithopter is taken and no Harkonnen zone is
	// checked on the way (seg000:4182 only runs for the ornithopter).
	_battle = false;
	_state.setB(0x2b, 0);
	_riding = true;
	setGamePhase(0x50);
	_log.line(Common::String::format("Travel: riding a worm to %d", destination));
	// The departure (CD 47a0, floppy 4faf): the head goes, the worm comes.
	wormRideSetup();
	if (destination != (int)_world.currentLocation() || _desert) {
		headForDeparture();
		leaveCompanionsBehind();
		wormDeparture();
	}
	if (destination == -2)
		travelToward(_map->pointLongitude(), _map->pointLatitude());
	else
		travelTo((uint)destination, avoidUnsafe);
	_riding = false;
}

void GameScreen::refreshRooms() {
	if (!_world.roomTable(_world.placeType(), _rooms)) {
		_rooms.clear();
		_log.line(Common::String::format("Rooms: no table for place type %#x", _world.placeType()));
	}
}

const RoomRecord *GameScreen::currentRoom() const {
	return _room >= 1 && _room <= _rooms.size() ? &_rooms[_room - 1] : nullptr;
}

void GameScreen::settleRoom(RoomSettle kind) {
	// The room screen's draw clears ds:14, the persons talked to since the last
	// one (floppy 30bb, CD 2e05). The close of a talk does not.
	if (kind != kSettleTravel)
		_state.setW(GameState::kPersonsTalkingTo, 0);
	// floppy 384f-388b, CD 35ad-35eb: ds:1a is cleared, then set to 1 unless a
	// full redraw armed ds:47a6 (floppy 306e, CD 2dba) or this is a flight
	// step. Amiga and Sega CD settle code is not mapped.
	if (_world.dos())
		_state.setB(World::kArguing, kind == kSettleMove ? 1 : 0);
}

void GameScreen::showRoom(uint number, bool shipmentEntry) {
	stopVoice("room");
	applyStory();
	_palacePlan = false;
	_mode = kRoom;
	_menu = kMenuNone;
	_desert = false;
	_walking = false;
	_commList = -1;
	_commSender = 0; // ds:47a9, cleared by every move (CD 3f32)
	_world.setPosition(_world.currentLocation(), number);
	_room = number;
	// Floppy CS:a278, CD seg000:97cf: the close of a talk with a companion who
	// still follows, and of any talk during a battle, does not build the
	// room's people again, so the captain keeps the list of who threatened
	// him (ds:ee).
	if (!_roomPeopleKept) {
		_world.buildRoomTroops(); // floppy CS:3181, or a323 as a talk closes (CD 2eda, 9883)
		_world.captainEnters(); // 31c9
	}
	_roomPeopleKept = false;
	_buildAtTalkClose = false;
	// CD 2f5d-2f83 (floppy 3204-322a): building the COMM room's rows writes
	// its picture into the room record (ds:1248): PALACE.SAL #5, or #6 while
	// a message is unread (the console shows its signal).
	if (_world.dos() && _world.placeType() == Location::kPalace && number == 8 && _world.sightingCount())
		_state.setB(_world.ds(0x1248), _state.b(0xc9) ? 0x27 : 0x26);
	refreshRooms();
	updateRoomVars();
	if (_world.placeType() == Location::kHarkonnenPalace && number == 2 && !skipsRules() &&
			_state.b(GameState::kPhase) < 0xc8) {
		// sub_14057: location_and_room 0x3002, the Baron's hall: phase 0xc8
		// and the final scene (cs:128f, seg000:16fc).
		_log.line("Story: Paul enters the Baron's hall, the end");
		_state.setB(GameState::kPhase, 0xc8);
		_pendingScene = 0x128f;
	}
	// The DOS entry scan is skipped on a redraw (floppy 384f, CD 35ad). Only normal movement
	// supplies an entry here; direct-load and other entry paths remain unverified.
	const bool shipment = (!_world.dos() || shipmentEntry) && _world.shipmentReady();
	if (shipment) {
		_world.shipSpice(_state.w(World::kAgreed));
		if (_world.dos())
			settleRoom(kSettleRedraw); // the report returns by a full redraw (CD 2555 -> 2db1)
	}
	debugSetRoom((int)number);
	const bool palace = _world.placeType() == Location::kPalace;
	if (palace && number >= 1 && number <= kPalaceRoomCount)
		debugSetScene(Common::String::format("palace/%s", palaceRoom(number).label));
	else
		debugSetScene(Common::String::format("place-%u/room-%u", _world.currentLocation(), number));
	_voiceMode = defaultVoiceMode(); // 1877: the room view restores ds:28E7
	_panel.setHeadIndex(_state.b(GameState::kHeadIndex));
	if (shipment && _world.dos() && !isFastCapture())
		playShipmentJourney();
	else
		drawRoom();
	headUp("room"); // draw_room_game_screen / ui_present_room_screen (CD 2db1, 189a; floppy 30ae, 1c05)
	// Dump names: the palace keeps "room-<n>" (the regression goldens), other places carry their index.
	dumpScreen(_system, (palace ? Common::String::format("room-%u", _room)
							   : Common::String::format("place-%u-room-%u", _world.currentLocation(), _room)).c_str());
	_idleStart = _system->getMillis();
	maybeStartScene();
}

void GameScreen::travelToward(uint16 longitude, int16 latitude) {
	const uint from = _world.currentLocation();
	_log.line(Common::String::format("Travel: toward the desert at %u/%d", longitude, latitude));
	const bool fromDesert = _desert;
	if (fromDesert && !_riding)
		leaveCompanionsBehind();
	_desert = false;
	_walking = false;
	headForDeparture();
	_headTravel = true;
	if (!fromDesert && !_riding) {
		leaveCompanionsBehind();
		if (_world.room() != 1 && parkedOrnis())
			_world.setPosition(from, 1);
		_room = _world.room();
		refreshRooms();
		animateOrni(+1);
		_world.setOrnithopters(from, -1);
	}
	settleRoom(kSettleTravel);
	const uint arrived = flyToward(longitude, latitude, -1);
	_headTravel = false; // the arrival clears ds:11C9
	if (arrived == kDesertLanding) {
		_walkLng = longitude; // the landscape around the landing point
		_walkLat = latitude;
		_walkFine = 0;
		_landAtSet = true;
		landInDesert();
		return;
	}
	if (arrived == kShotDown) {
		_endingText = "Ah ah! One day";
		_endingCode = 2; // ds:46d9 = 2: the ornithopter is shot down
		emperorEnding();
		return;
	}
	if (arrivalIsFatal(arrived))
		return;
	_world.markDiscovered(arrived);
	_world.arrivalShuffle(arrived); // 4054 -> 2170
	_world.setPosition(arrived, 1);
	_world.rollRoomRotation();
	_room = 1;
	refreshRooms();
	if (!_riding) {
		_world.setOrnithopters(arrived, +1);
		animateOrni(-1);
	}
	_panel.setLeftPanel(Panel::kLeftBook);
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	settleRoom(kSettleMove);
	showRoom(1);
	// A travel arrival reaches the room-entry scan too (seg000:35b4).
	if (_mode == kRoom)
		roomEntryScan();
}

void GameScreen::travelTo(uint locationIndex, bool avoidUnsafe) {
	_log.line(Common::String::format("Travel: to place %u (type %#x)", locationIndex, _world.location(locationIndex).type));
	const uint from = _world.currentLocation();
	const bool fromDesert = _desert;
	if (fromDesert && !_riding)
		leaveCompanionsBehind();
	_desert = false;
	_walking = false;
	if (from != locationIndex || fromDesert)
		headForDeparture();
	_headTravel = true;
	if (from != locationIndex && !fromDesert && !_riding) {
		leaveCompanionsBehind();
		// play_travel_departure_transition: Paul's orni takes off from the pad
		// (seen from the place's first room), then leaves it (map_confirm_travel).
		if (_world.room() != 1 && parkedOrnis())
			_world.setPosition(from, 1);
		_room = _world.room();
		refreshRooms();
		animateOrni(+1);
		_world.setOrnithopters(from, -1);
	}
	settleRoom(kSettleTravel);
	const uint arrived = flyTo(locationIndex, avoidUnsafe);
	_headTravel = false; // the arrival clears ds:11C9
	if (arrived == kShotDown) {
		_endingText = "Ah ah! One day";
		_endingCode = 2; // ds:46d9 = 2: the ornithopter is shot down
		emperorEnding();
		return;
	}
	if (arrivalIsFatal(arrived))
		return;
	_world.markDiscovered(arrived);
	_world.arrivalShuffle(arrived); // 4054 -> 2170
	_world.setPosition(arrived, 1);
	if (from != arrived || fromDesert) {
		// travel_finish_at_destination parks it on the destination's pad, and
		// the arrival lands it (travel_arrival_landing_sequence): on the CD
		// the place's approach clip (SIET, PALACE, FORT) plays to its end.
		_world.rollRoomRotation();
		if (!_riding)
			_world.setOrnithopters(arrived, +1);
		_room = 1;
		refreshRooms();
		if (_riding)
			_log.line("Travel: the worm stops at the place");
		else if (!_world.floppy()) {
			// The CD's landing is the approach clip (travel_arrival_landing_sequence,
			// 488a, called from the scene reload at 2dfb when ds:4732 bit 0 is set).
			// SKIP TO DESTINATION (4ffb) jumps to loc_4fc3, past the ds:4732 store at
			// loc_4fb0: no clip and no landing animation, the room is drawn at once.
			if (!isFastCapture() && _flightSkipped)
				_log.line("Travel: skipped to the destination, no approach clip");
			else if (!isFastCapture()) {
				// 4894-48e3: SIET (a sietch), PALACE (the palace), FORT (a
				// fortress); a village or the Harkonnen palace has no clip.
				const byte type = _world.location(arrived).type;
				if (type <= Location::kPalace || (type >= Location::kFortressMin && type <= Location::kFortressMax)) {
					playArrivalVideo(type);
					// CD seg000:48d1: the clip over, the value to compare
					// with is taken down by one, so the view over the clip's
					// last picture differs from it and dissolves.
					if (_viewSky >= 0)
						_viewSky = (_viewSky - 1) & 0xff;
				}
			}
		} else
			animateOrni(-1);
	}
	_panel.setLeftPanel(Panel::kLeftBook);
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	settleRoom(kSettleMove);
	showRoom(1);
	// A travel arrival reaches the room-entry scan too (seg000:35b4).
	if (_mode == kRoom)
		roomEntryScan();
}

void GameScreen::leaveCompanionsBehind() {
	// Floppy CS:4f5b -> 432f, CD 474b -> 40d5: as Paul sets out (not while
	// already travelling: 4f47 tests ds:11d6), by ornithopter or worm, from a
	// place or from the open desert, ds:23 = 7 and the people here are asked
	// for a line (condition 85, "I'm staying here"); then every follower
	// (record byte 0x0f bit 6) who does not travel (bit 1) leaves him
	// (4340-4352, CD 40e6-40f8). One left in the desert is taken to the
	// nearest place's room 1 at the next arrival (CD 221d).
	if (!_world.dos())
		return;
	Common::Array<uint> leaving;
	for (uint c = 0; c < World::kCharacters; ++c)
		if ((_state.b(World::kCharacterTable + c * World::kCharacterSize + 15) & 0x42) == 0x42)
			leaving.push_back(c);
	if (leaving.empty()) {
		// 40d5 sets ds:23 = 7 and the scan's end clears it (36e8) at every
		// departure, so an arrival's room scan never sees a map contact's code.
		_state.setB(0x23, 0);
		return;
	}
	_state.setB(0x23, 7);
	Common::Array<byte> people;
	_world.peopleInRoom(people);
	for (uint i = 0; i < people.size() && loadDialogue(); ++i) {
		const uint who = people[i];
		bool leaves = false;
		for (uint k = 0; k < leaving.size(); ++k)
			leaves |= leaving[k] == who;
		if (!leaves || !_conversation->hasLine(who, 4, 0x20))
			continue;
		// The cockpit or the map gives the view back to the room, the line
		// comes up and the flight takes it away again: nothing waits for a
		// click. It stays up about as long as the floppy takes to fold the
		// talk's rows in (cce4, 19 steps).
		_mode = kRoom;
		_menu = kMenuNone;
		_panel.setLeftPanel(Panel::kLeftBook);
		drawRoom();
		presentLine(who, who, 4, 0x20, kTalkNormal);
		dumpScreen(_system, "departure-stays");
		if (_mode == kTalk) {
			if (!isRecording() && !isDumpRun() && !isDuneFastHarness()) {
				if (_voiceActive)
					waitForVoice(kDepartureLineMillis, true); // the line is said to its end
				else
					waitPumping(kDepartureLineMillis, true);
			}
			stopVoice("talk over");
			_world.talkEnded(who);
			_conversation->stop();
			delete _talkSheet;
			_talkSheet = nullptr;
			_talkLines.clear();
			_talkAnimating = false;
			_mode = kRoom;
		}
		break;
	}
	_state.setB(0x23, 0);
	for (uint k = 0; k < leaving.size(); ++k) {
		_world.setTravelling(leaving[k], false);
		_world.settleCharacter(leaving[k]);
		if (_desert) // the record keeps the desert position (ds:4, ds:6)
			_world.settleCharacterInDesert(leaving[k], _walkLng, _walkLat, _walkFine);
		_world.removeCompanion(leaving[k]);
		_log.line(Common::String::format("Travel: character %u stays behind", leaving[k]));
	}
	_panel.setCompanions(_world.companion(0), _world.companion(1));
}

void GameScreen::setRows(const RowAction *actions, const int *arguments, const uint16 *commands, uint count) {
	uint16 rows[Panel::kCommandRows];
	for (uint i = 0; i < Panel::kCommandRows; ++i) {
		_rowActions[i] = i < count ? actions[i] : kRowNone;
		_rowArguments[i] = i < count ? arguments[i] : 0;
		rows[i] = i < count ? commands[i] : 0xffff;
		_rowCommands[i] = rows[i] == 0xffff ? rows[i] : rows[i] & ~Panel::kCommandHighlight;
	}
	setPanelRows(rows);
}

void GameScreen::composeView(bool includeOccupants) {
	for (uint p = 0; p < ARRAYSIZE(_personPos); ++p)
		_personPos[p] = Common::Point(-1, -1); // only a drawn room places people
	if (_finalPicture) {
		showFinal(_finalPicture);
		return;
	}
	// A room draw clears ds:46df (CD 2e05, floppy likewise); a view with a
	// sky sets it again (set_sky_palette).
	_sky.active = false;
	if (kNightBattleView && _battle && !_desert) {
		drawNightBattle();
		return;
	}
	endNightBattle();
	if (_desert) {
		if (_walking)
			drawWalkView();
		else
			drawDesert();
		// The love scene's two shots lie over whatever view is up, the desert
		// too (actions 05 and 06, floppy and CD). The lines between them have
		// the plain desert behind the speaker. The Amiga draws as before.
		if (_sceneKiss && _mode != kTalk && _world.dos())
			drawKiss();
		return;
	}
	_harvesterView = 0; // out of the desert
	const RoomRecord *record = currentRoom();
	const byte placeType = _world.placeType();
	const bool palace = placeType == Location::kPalace;
	const bool floppy = _world.floppy();
	RoomRecord drawn;
	if (record) {
		drawn = _world.drawnRoom(*record, _room); // the village's region (floppy 3c6d)
		record = &drawn;
	}

	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);

	// Palette order matters: interface ranges first, then the room sheet,
	// which also owns 240-255 and so tints the panel.
	_panel.applyPalette();
	bool ok = record != nullptr;
	Common::Array<byte> roomData, sheetData;
	Common::String sheetName;
	uint salRoom = 0;
	if (ok) {
		salRoom = record->salRoom();
		sheetName = _world.sheetFor(*record);
		ok = _resources.load(World::salFile(placeType), roomData) && _resources.load(sheetName, sheetData);
		if (!ok)
			_log.line(Common::String::format("Room: %s or %s missing", World::salFile(placeType), sheetName.c_str()));
	} else {
		_log.line(Common::String::format("Room: no record %u in the table of place type %#x", _room, placeType));
	}
	if (ok) {
		// Rooms that look outside: the palace balcony and stairs (SAL rooms
		// 10 and 11) and every other place's entrance (SAL room 0). The
		// floppy draws them from their sheets under SKY.HSQ (the intro's
		// palace and sietch scenes); the CD's records hold only the
		// character markers and the last picture of the arrival video stays
		// behind them (SIET, PALACE, FORT). The light is the hour's
		// (setSkyPalette).
		// An exterior is the palace balcony or front, or a room drawn from
		// an exterior sheet: the floppy's SIET0, VILG and FORT (slots 6, 8,
		// 9; the Harkonnen palace is FORT's room 4), the CD's GENERIC (0).
		const uint slot = record->sheetSlot();
		// The Amiga's are its slots 6 (SIET0), 9 (FORT), 15 (VILG1-6) and the
		// Harkonnen palace's front, HARKO room 6 (code 0xb7).
		const bool outdoors = palace ? (salRoom == 10 || salRoom == 11)
									 : _world.amiga() ? (slot == 6 || slot == 9 || slot == 15 || record->code == 0xb7)
									 : (floppy ? (slot == 6 || slot == 8 || slot == 9) : slot == 0);
		// The window in Liet's room (0x1005) reveals SKY.HSQ behind the SAL.
		const bool lietWindow = floppy && !_world.amiga() && placeType == 0x10 && _room == 5;
		const bool video = !floppy && outdoors && !(palace && salRoom == 10);
		if (video) {
			// CD draw_outdoor_backdrop (380c): the place kind's still under
			// SKYDN.HSQ, whose record also colours the panel (240-255). The
			// arrival video's last picture stands in if the still is missing.
			if (!drawBackdropStill(placeType) && !drawVideoBackdrop(placeType))
				_log.line(Common::String::format("Room: %s backdrop missing", World::arrivalVideo(placeType)));
		} else if (outdoors && _world.amiga()) {
			// The Amiga pictures hold the whole view; the sky is their colour
			// 1, repainted below. A sietch or fortress entrance stands in
			// the open desert (code 0x534a): sky over sand (colour 2).
			if (!palace && placeType != Location::kHarkonnenPalace && !(placeType >= Location::kVillageMin && placeType <= Location::kVillageMax)) {
				_surface.fillRect(Common::Rect(0, 0, 320, 78), 1);
				_surface.fillRect(Common::Rect(0, 78, 320, 152), 2);
			}
		} else if (outdoors || lietWindow) {
			if (palace && salRoom == 11)
				drawSky(_system, _resources, *_surface.surfacePtr(), kSkyLarge, 200, skyPalette(), true);
			else
				drawSky(_system, _resources, *_surface.surfacePtr(), kSkyNarrow, 320, skyPalette(), true);
			// The CD's rooms 0x2005 (the balcony) and 0x1005 draw SKY.HSQ's
			// tiles (loc_139EC): the balcony under SKYDN (ds:22e3 = 1), 0x1005
			// under SKY (13A18); the floppy always SKY.
			setSkyPalette(!floppy && ((uint)(placeType << 8) | _room) != 0x1005);
			if (!palace && !lietWindow) {
				_surface.fillRect(Common::Rect(0, 77, 320, 152), 0xbf); // floppy 3AF8
				const bool landscape = floppy && _room == 1 &&
						(placeType <= Location::kSietchMax ||
						 (placeType >= Location::kFortressMin && placeType <= Location::kFortressMax));
				if (landscape) {
					// floppy 3C5C: a sietch's or fortress's entrance stands in the
					// desert landscape at its own position (desert.cpp), keyed by
					// location_and_room.
					const Location here = _world.location(_world.currentLocation());
					Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
					drawLandscape(view, here.longitude, here.latitude, 0, (uint16)((placeType << 8) | _room), true);
				}
			}
		}

		Sprite sheet(_system, sheetData);
		Sprite characters(_system, _panel.characterSheet());
		// The characters stand at the room's markers as the executable
		// places them (sub_13D83 / sub_13DF4 / sub_13D2F): each person, in
		// ascending group order, takes slot (group + ds:0xC5) mod markers or
		// else the first free slot; the markers then read the slots from the
		// last one down. PERS frames 2 x group and the next (Room::draw);
		// groups from 15 on (the troop chiefs) are all drawn as 15. ds:0xC5
		// is 0 at the start and a new random byte after each landing
		// (World::rollRoomRotation).
		Common::Array<uint16> markerSprites;
		{
			Common::Array<byte> people;
			_world.peopleInRoom(people);
			const uint markers = MIN<uint>(Room(roomData).markerCount(salRoom), 23);
			byte slots[23];
			memset(slots, 0xff, sizeof(slots));
			const uint rotation = _state.b(0xc5) & 0x0f;
			if (_sceneActive && !_cast.empty()) {
				// A scripted scene places its cast itself (scene action 00:
				// sal_read_position_markers copies the list verbatim).
				for (uint i = 0; i < markers && i < _cast.size(); ++i)
					slots[i] = _cast[i];
				people.clear();
			}
			for (uint i = 0; i < people.size() && markers; ++i) {
				// Floppy CS:4014-401C removes travelling persons from the
				// room's standing sprites; they occupy the companion slots.
				if (people[i] < 16 && (_state.w(GameState::kPersonsWith) & (1 << people[i])))
					continue;
				// A follower who says he will stay has no marker while the
				// talk is open: the room is built again as it closes (a319).
				if (_mode == kTalk && _world.dos() && _talkCompanionWasFollowing && people[i] == _talkWho)
					continue;
				uint slot = (people[i] + rotation) % markers;
				if (slots[slot] != 0xff) {
					for (slot = 0; slot < markers && slots[slot] != 0xff; ++slot) {
					}
					if (slot >= markers)
						continue;
				}
				slots[slot] = people[i];
			}
			markerSprites.resize(markers, 0xffff);
			Common::Array<Common::Point> positions;
			Room(roomData).markerPositions(salRoom, positions);
			for (uint p = 0; p < ARRAYSIZE(_personPos); ++p)
				_personPos[p] = Common::Point(-1, -1);
			Common::String standing;
			for (uint j = 0; j < markers; ++j) {
				const byte who = slots[markers - 1 - j];
				if (who != 0xff) {
					standing += Common::String::format(" %u@%u", who, j);
					// A Fremen stands as PERS 14-16 by its troop (seg000:913b).
					const uint troop = _world.troopForPerson(who);
					const uint figure = troop ? World::kFremen + World::fremenHead(troop) : MIN<uint>(who, World::kFremenChief);
					markerSprites[j] = (uint16)(2 * figure);
					if (who < ARRAYSIZE(_personPos) && j < positions.size()) {
						_personPos[who] = positions[j];
						_personFrame[who] = markerSprites[j];
					}
				}
			}
			// person@marker, logged when it changes (check_room_rotation.sh).
			const bool cast = _sceneActive && !_cast.empty();
			standing = Common::String::format("Room people: place %u room %u (%u markers, rotation %u%s):",
					_world.currentLocation(), salRoom, markers, rotation, cast ? ", scene cast" : "") + standing;
			if (standing != _lastStanding) {
				_lastStanding = standing;
				_log.line(standing);
			}
		}

		// The exterior sheets (SIET0, VILG, FORT, BALCON) carry no palette of
		// their own and take the sky's colours; PERS's went in first through
		// the panel, so nothing here disturbs the sky.
		// The CD's draw_SAL does not open sheet 0, GENERIC (3b68), so its
		// colours (240-254 among them) leave the sky's panel tail alone; the
		// floppy's opens every sheet (3dde).
		if ((floppy || slot != 0) && !sheet.setPalette())
			_log.line(Common::String::format("Room: %s has a broken palette chunk", sheetName.c_str()));
		if (outdoors && _world.amiga())
			amigaSkyPalette(_system, _resources, _state.w(GameState::kGameTime),
					!palace && placeType != Location::kHarkonnenPalace && !(placeType >= Location::kVillageMin && placeType <= Location::kVillageMax));
		if (floppy && palace && outdoors && salRoom == 10 && !_world.amiga())
			// The intro's palace scenes, matched against the recording, put
			// BALCON frame 2 under the pieces the SAL record places.
			sheet.drawFrame(2, _surface.surfacePtr(), 0, 0);
		ok = Room(roomData).draw(salRoom, sheet, *_surface.surfacePtr(),
				includeOccupants && !_panel.characterSheet().empty() ? &characters : nullptr, &markerSprites);
		// draw_ornis_loop (seg000:3a32): the ornithopters parked on the pad
		// of the place's first room, in the room's own colours. The DOS
		// releases leave them out of the empty room they zoom for a talk
		// (floppy 3d97 sets ds:42fb bit 7 first, 3cb9 then skips them; CD
		// 3b28, 3a4a).
		const bool zoomSource = !includeOccupants && _mode == kTalk && _world.dos();
		if (ok && _room == 1 && _orniFrame != 0xff && !zoomSource)
			drawParkedOrnis(*_surface.surfacePtr(), 0);
		if (ok && _sceneKiss)
			drawKiss();
		if (ok && outdoors && _world.amiga())
			amigaSkyGradient(*_surface.surfacePtr());
		if (!ok)
			_log.line(Common::String::format("Room: %s #%u did not parse", World::salFile(placeType), salRoom));
	}

	// Colour 0 is the black behind the view and the command box; several
	// room sheets set it to something else.
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	if (_world.amiga())
		amigaMirrorUiColours(_system);

	_viewOk = ok;
}

void GameScreen::drawNightBattle() {
	// The room draw in a battle (CD 2dd3-2df8, floppy 308c): ds:46df = 0 and
	// stage_28_night_attack_start (CD 0acd, floppy 0c51): ATTACK.HSQ (its
	// colours 0, 128-183 and 240-254, the panel's green), sprite 2 tiled
	// from the top and 3 from y 81, the kept backdrop sprite at (0, 76)
	// (505f-5075) and sprite 1 at (0, 134); the particle task every
	// 3 ticks (0b10). The attack's sound (SN3, 0b1e) is not played.
	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
	_panel.applyPalette();
	// The DOS programs draw the sprite they kept (ds:11dd), which a loaded
	// game still holds; the Amiga goes by the place's kind, as before.
	const byte type = _world.placeType();
	const uint16 backdrop = _world.dos() ? _world.battleSprite()
			: type < Location::kPalace ? 0x2f
			: (type == Location::kHarkonnenPalace || type < Location::kFortressMin) ? 0x30 : 0x33;
	if (!_nightAttack) {
		if (!_resources.load("ATTACK.HSQ", _attackData)) {
			_log.line("Battle: ATTACK.HSQ missing");
			_viewOk = false;
			return;
		}
		_attackSheet = new Sprite(_system, _attackData);
		_attackSheet->setPalette();
		_nightAttack = new NightAttack(_system, *_attackSheet);
		_attackLast = _system->getMillis();
		// 0b1c-0b1e: sound effect 3 (SN3.HSQ on the CD, SD3.HSQ on the floppy).
		Common::Array<byte> voc;
		if (!isFastCapture() && _resources.load(_world.floppy() ? "SD3.HSQ" : "SN3.HSQ", voc)) {
			delete _attackSound;
			_attackSound = new Sound(_system);
			_attackSound->playVOC(voc);
		}
		_log.line(Common::String::format("Battle: the night battle at place %u", _world.currentLocation()));
		_battleBackdrop = 0;
	}
	// The Amiga keeps the one it began the battle with.
	if (backdrop != _battleBackdrop && (_world.dos() || !_battleBackdrop)) {
		_log.line(Common::String::format("Battle: backdrop %#x", backdrop));
		_battleBackdrop = backdrop;
	}
	_nightAttack->setBackdrop(_battleBackdrop);
	_attackSheet->setPalette();
	_nightAttack->applySkyPalette();
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	_nightAttack->draw(view);
	_viewOk = true;
}

void GameScreen::endNightBattle() {
	// loc_00b21 (CD 0b21, floppy 0ca5): the particle task goes.
	delete _nightAttack;
	_nightAttack = nullptr;
	delete _attackSound;
	_attackSound = nullptr;
	delete _attackSheet;
	_attackSheet = nullptr;
	_attackData.clear();
}

void GameScreen::updateNightBattle(uint32 now) {
	// night_attack_frame_task (CD 0b45): a step every 3 ticks, drawn at once.
	if (!_nightAttack || !_battle || _mode != kRoom || _menu != kMenuNone)
		return;
	const uint32 elapsed = now - _attackLast;
	if (elapsed < 15)
		return;
	_attackLast = now;
	_nightAttack->update(elapsed);
	_nightAttack->applySkyPalette();
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	_nightAttack->draw(view);
	_panel.drawHead(_surface); // its top rows lie in the view
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
	_system->updateScreen();
}

bool GameScreen::drawVideoBackdrop(byte placeType) {
	const char *name = World::arrivalVideo(placeType);
	if (_backdropName != name) {
		Common::Array<byte> video;
		_backdrop.clear();
		_backdropName = name;
		if (_resources.load(name, video)) {
			HnmPlayer player(_system);
			_backdrop.resize(320 * 200);
			if (!player.lastFrame(video, _backdrop.data(), _backdropPalette))
				_backdrop.clear();
			else
				_log.line(Common::String::format("Room: %s decoded for the backdrop", name));
		}
	}
	if (_backdrop.empty())
		return false;
	// The arrival videos carry no palette of their own (their first chunk is
	// a frame index): they play under the sky palette of the CD's SKYDN.HSQ,
	// whose records cover 73-239, the range the frames use, at the hour of the clock.
	setSkyPalette(true);
	for (int y = 0; y < 152; ++y)
		memcpy(_surface.getBasePtr(0, y), _backdrop.data() + y * 320, 320);
	return true;
}

bool GameScreen::drawBackdropStill(byte placeType) {
	// draw_outdoor_backdrop (CD 380c, from draw_room_scene 3a02 for a
	// place's first room): ds:22e3 = 1 and set_sky_palette (SKYDN.HSQ),
	// then sprite 0 of resource room1_backdrop_base[kind] + 0 (ds:1972: 0x3c
	// DS0 sietch, 0x72 DP1 palace, 0x7f village, 0x76 DF1 fortress, 0x84 DH0
	// Harkonnen palace); a village's 0x7f becomes 0x7a + first name / 2
	// (VIL1-VIL6, 383b-3845). The pictures carry no palette: the sky's
	// record colours them (DP1 under record 9 matches cd-speedrun-day1 sp-03).
	Common::String name;
	if (placeType <= Location::kSietchMax)
		name = "DS0.HSQ";
	else if (placeType == Location::kPalace)
		name = "DP1.HSQ";
	else if (placeType <= Location::kVillageMax)
		name = Common::String::format("VIL%u.HSQ", MIN<uint>(_world.location(_world.currentLocation()).firstName >> 1, 5) + 1);
	else if (placeType <= Location::kFortressMax)
		name = "DF1.HSQ";
	else
		name = "DH0.HSQ";
	Common::Array<byte> data;
	if (!_resources.load(name.c_str(), data))
		return false;
	setSkyPalette(true);
	const Common::String what = Common::String::format("Room: backdrop %s under SKYDN record %d", name.c_str(), _sky.record + 8);
	if (what != _lastBackdrop) {
		_lastBackdrop = what;
		_log.line(what);
	}
	Sprite still(_system, data);
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	if (!still.drawFrame(0, &view, 0, 0))
		return false;
	return true;
}

// COMMANDx names of the characters, in DIALOGUE.HSQ order.
static const char *const kCharacterCommands[World::kCharacters] = {
	"DUKE LETO ATREIDES", "JESSICA", "Thufir HAWAT", "Duncan IDAHO", "Gurney HALLECK", "STILGAR, Fremen leader",
	"KYNES, planetary ecologist", "CHANI", "HARAH", "BARON VLADIMIR HARKONNEN", "FEYD-RAUTHA HARKONNEN",
	"EMPEROR SHADDAM IV", "Harkonnen Captain", "Smuggler", "Fremen", "Fremen Chief"
};

const char *GameScreen::characterName(uint who) {
	// The chiefs by slot (COMMAND1 0x7d-0x84).
	static const char *const kChiefs[] = { "Fremen Chief", "2nd Fremen Chief", "3rd Fremen Chief", "4th Fremen Chief",
			"5th Fremen Chief", "6th Fremen Chief", "7th Fremen Chief", "8th Fremen Chief" };
	if (who < World::kFremenChief)
		return kCharacterCommands[who];
	if (who - World::kFremenChief < ARRAYSIZE(kChiefs))
		return kChiefs[who - World::kFremenChief];
	return nullptr;
}

void GameScreen::addRoomRows(RowAction *actions, int *arguments, uint16 *commands, bool *greyed, uint &count,
		bool canLeave) {
	auto add = [&](RowAction action, int argument, const char *text, bool grey = false) {
		const uint16 id = text ? _panel.findCommand(text) : 0xffff;
		if (count < kMaxRoomRows && id != 0xffff) {
			actions[count] = action;
			arguments[count] = argument;
			commands[count] = id;
			greyed[count] = grey;
			++count;
		}
	};
	if (_sceneActive) {
		// A scripted scene between its lines: " Continue..." (menu ds:1fba).
		add(kRowContinue, 0, " Continue...");
		return;
	}
	if (_commList >= 0) {
		// The COMM message list (seg000:2864): the senders, newest first,
		// of the new or the seen messages, then "  Cancel" (seg000:29d4).
		for (int i = (int)_world.sightingCount() - 1; i >= 0; --i) {
			const uint16 message = _world.sighting((uint)i);
			if (((message & 0x80) != 0) == (_commList == 1))
				add(kRowCommPick, i, characterName(message & 0x3f));
		}
		add(kRowCommCancel, 0, "  Cancel");
		return;
	}
	const byte phase = _state.b(GameState::kPhase);
	const bool palace = _world.placeType() == Location::kPalace;
	add(kRowMap, 0, "SEE DUNE MAP");
	if (_desert) {
		// Outside a place (seg000:2faa): CALL A WORM (greyed before phase
		// 0x4f), WAIT FOR EVENING before period 11, else
		// WAIT FOR MORNING. The way back is the ornithopter parked beside
		// Paul (its hotspot, person 0x2f, gives TAKE AN ORNITHOPTER).
		add(kRowWorm, 0, "CALL A WORM", phase < 0x4f);
		if (_world.timeSlot() < 11)
			add(kRowWait, 0, "WAIT FOR EVENING");
		else
			add(kRowWait, 1, "WAIT FOR MORNING");
		// On foot (walked out of a place) there is no ornithopter to take.
		if (!_walking)
			add(kRowOrnithopter, 0, "TAKE AN ORNITHOPTER");
	} else if (_battle && _room == 1) {
		// build_room_command_records (CD 2f1d, floppy 31c4) in a battle
		// (ds:2b): no ornithopter, the two ways to fight and the worm; then,
		// as in every room, the CD's Mixer Panel (2fa3) and the people
		// (floppy 3334; captures/endgame/endless-play ep-0: the four Fremen
		// chiefs after CALL A WORM, paged by " Others...").
		add(kRowMassiveAttack, 0, "MASSIVE ATTACK");
		add(kRowFightDay, 0, "FIGHT FOR A WHOLE DAY");
		add(kRowWorm, 0, "CALL A WORM", phase < 0x4f);
		if (!kNightBattleView)
			return;
	} else if (_room == 1) {
		// The first room: TAKE AN ORNITHOPTER, greyed without one here.
		add(kRowOrnithopter, 0, "TAKE AN ORNITHOPTER", parkedOrnis() == 0);
	} else if (palace && _room == 8 && _world.sightingCount()) {
		// The COMM room: VIEW NEW MESSAGES (greyed with none unread) and
		// "Messages already seen" (greyed while none was read).
		const uint unread = _state.b(World::kUnread);
		add(kRowCommNew, 0, "VIEW NEW MESSAGES", unread == 0);
		add(kRowCommSeen, 0, "Messages already seen", unread >= _world.sightingCount());
	} else if (palace && _room == 9) {
		add(kRowMirror, 0, "LOOK AT MIRROR");
	}
	// The CD's room verbs end with Mixer Panel (CD 2fa3, ds:21f4: after the
	// ornithopter, messages, mirror or the battle's rows, before the people;
	// in the open desert too, 2faa -> 2fd5). The floppy's table has no such
	// row there.
	if (!_desert || (_world.dos() && !_world.floppy()))
		add(kRowMixer, 0, "Mixer Panel");
	// build_persons_in_room_records: the people present.
	Common::Array<byte> people;
	peopleAtCurrentPosition(people);
	// Floppy CS:334D/3353 (CD 30a9-30b2) scans residents first, then
	// companions. Their travelling bits are the engine's source for the
	// original flag 0x40.
	const uint16 with = _state.w(GameState::kPersonsWith);
	// Floppy CS:3386-33c2, CD seg000:30e2-311e, name the chiefs after the
	// first "2nd Fremen Chief" to "8th Fremen Chief" (characterName; COMMAND
	// ids floppy 0x7e-0x84, CD 0x88-0x8e) and, from phase 5, replace the label
	// of the chief of troop record ds:08e0 with "Prospector Chief" (floppy
	// 0x85, CD 0x8f). The Amiga and the Sega CD are not read.
	const bool dos = _world.dos();
	// The label goes to the slot noted when the prospectors were placed
	// (ds:42c7, CS:33a9-33be; CD 476b, 30fe-311a), whichever troop holds it
	// after a wrap.
	uint prospectorSlot = 0;
	if (dos) {
		Common::Array<uint> chiefs;
		uint fremen = 0, captain = 0;
		_world.roomTroops(chiefs, fremen, captain, &prospectorSlot);
	}
	for (uint pass = 0; pass < 2; ++pass)
		for (uint i = 0; i < people.size(); ++i) {
			const bool companion = people[i] < 16 && (with & (1 << people[i]));
			if (companion != (pass != 0))
				continue;
			const char *name = characterName(people[i]);
			if (dos && phase >= 5 && people[i] >= World::kFremenChief &&
					people[i] - World::kFremenChief + 1u == prospectorSlot)
				name = "Prospector Chief";
			add(kRowTalk, people[i], name);
		}
}

void GameScreen::roomNav(bool exits[4], bool &canLeave) {
	// rebuild_and_draw_room_nav_panel (floppy seg000:329F): inside a place
	// (not a village) the room's exits light the arrows (0x01-0x7F and
	// 0xFB-0xFF; 0x80-0xFA are doors still shut), room 1 shows box 34 and
	// only the Atreides palace shows the red dot; the desert and villages
	// show box 35 with all four arrows.
	canLeave = false;
	for (uint d = 0; d < 4; ++d)
		exits[d] = false;
	// In a battle (ds:2b) the compass box is blank, talks included (floppy
	// 329f -> 32be, CD 2ffb -> 301a): no exit is lit.
	if (kNightBattleView && _battle && !_desert) {
		_panel.setNavMode(Panel::kNavBlank);
		return;
	}
	const RoomRecord *record = currentRoom();
	if (_desert || _world.placeType() == Location::kVillageMin) {
		for (uint d = 0; d < 4; ++d)
			exits[d] = true;
		canLeave = true;
		_panel.setNavMode(Panel::kNavDesert);
		return;
	}
	if (record)
		for (uint d = 0; d < 4; ++d) {
			const byte e = record->exits[d];
			exits[d] = e != 0 && (e < 0x80 || e >= 0xfb);
			if (e >= 0xfb)
				canLeave = true;
		}
	if (_room == 1)
		_panel.setNavMode(Panel::kNavFront);
	else
		_panel.setNavMode(Panel::kNavRoom, _world.currentLocation() == 0);
}

void GameScreen::drawPalacePlan() {
	// ui_draw_palace_plan (CD seg000:18ee): the window ds:143c (160,0 -
	// 320,116) filled with colour 0xf1 and framed by four rings (loc_15b6e:
	// ds:1444 grown one pixel per ring, colours 0xf7, 0xf5, 0xf3, 0xf1),
	// then PALPLAN.HSQ's frames from the list at ds:120b (frame, x, y words
	// up to 0xffff: the plan at 182,12 and its labels), then the marks
	// (sub_11948).
	_surface.fillRect(Common::Rect(160, 0, 320, 116), 0xf1);
	for (int k = 0; k < 4; ++k)
		_surface.frameRect(Common::Rect(163 - k, 3 - k, 317 + k, 113 + k), (uint32)(0xf7 - 2 * k));
	Common::Array<byte> data;
	if (!_resources.load("PALPLAN.HSQ", data)) {
		_log.line("Palace plan: PALPLAN.HSQ missing");
		return;
	}
	Sprite plan(_system, data);
	const byte *v = _state.vars;
	uint list = _world.ds(0x120b);
	for (uint guard = 0; guard < 16 && list + 6 <= GameState::kSize; ++guard, list += 6) {
		const uint16 frame = READ_LE_UINT16(v + list);
		if (frame == 0xffff)
			break;
		plan.drawFrame(frame, _surface.surfacePtr(), (int16)READ_LE_UINT16(v + list + 2), (int16)READ_LE_UINT16(v + list + 4));
	}
	// sub_11948: per room, the characters of this place standing there
	// (records at 0xfd8, byte 3 = location + 1 against ds:7), in two rows by
	// the record's flag 0x40 (byte 15); sub_1127C leaves Gurney (id 4, byte
	// 14) out while the phase is 0x15-0x1f. Paul's room (ds:4) gets the red
	// mark.
	byte counts[36];
	memset(counts, 0, sizeof(counts));
	for (uint i = 0; i < 16; ++i) {
		const byte *c = v + World::kCharacterTable + i * World::kCharacterSize;
		if (c[3] != v[7])
			continue;
		const byte phase = _state.b(GameState::kPhase);
		if (c[14] == 4 && phase >= 0x15 && phase < 0x20)
			continue;
		const byte room = (byte)(c[0] - 1);
		const uint index = room + ((c[15] & 0x40) ? 12u : 0u);
		if (index < 24)
			counts[index]++;
	}
	if (v[4] <= 12)
		counts[0x17 + v[4]] = 1;
	// Rooms 2-12 (the first room, the front, is not on the plan): their
	// offsets from the plan's origin (ds:120d/120f) at ds:1426, x and y bytes.
	const int originX = (int16)READ_LE_UINT16(v + _world.ds(0x120b) + 2);
	const int originY = (int16)READ_LE_UINT16(v + _world.ds(0x120b) + 4);
	const uint offsets = _world.ds(0x1426);
	for (uint r = 1; r < 12; ++r) {
		const int x = originX + v[offsets + 2 * (r - 1)] + 3;
		const int y = originY + v[offsets + 2 * (r - 1) + 1] + 2;
		// sub_119df: up to five marks (frame 2), four pixels apart.
		for (uint k = 0; k < MIN<uint>(counts[r], 5); ++k)
			plan.drawFrame(2, _surface.surfacePtr(), x + 4 * (int)k, y);
		for (uint k = 0; k < MIN<uint>(counts[r + 12], 5); ++k)
			plan.drawFrame(2, _surface.surfacePtr(), x + 4 * (int)k, y + 7);
		if (counts[r + 24])
			plan.drawFrame(1, _surface.surfacePtr(), x + 9, y + 3);
	}
}

void GameScreen::drawRoom(int pressedRow, int pressedArrow, bool includeOccupants) {
	byte oldPalette[256 * 3];
	_system->getPaletteManager()->grabPalette(oldPalette, 0, 256);
	composeView(includeOccupants);
	const RoomRecord *record = currentRoom();

	// A portrait left by a talk goes when the program draws the room again.
	// Pressed controls, " Others..." and the engine's own redraws keep it.
	if (!_keepPortrait && pressedRow < 0 && pressedArrow < 0)
		dropPortrait();
	_keepPortrait = false;
	if (_lingerSheet && (_desert || (_battle && !_lingerUnseen) || _sceneActive || _lingerPlace != _world.currentLocation() ||
			_lingerRoom != _room))
		dropPortrait();
	if (_lingerSheet && !_lingerUnseen) {
		if (_lingerVoiced) {
			(_faceSheet == _captainFace && _captainFace ? _captainFace : _lingerSheet)->setPalette();
			const byte black[3] = { 0, 0, 0 };
			_system->getPaletteManager()->setPalette(black, 0, 1);
			_voiceFace.draw(*_surface.surfacePtr());
		} else {
			drawPortrait(*_lingerSheet, _lingerAnimation, _lingerFrame);
		}
	}

	bool exits[4] = { false, false, false, false };
	bool canLeave = false;
	roomNav(exits, canLeave); // bit 7 marks a door still hidden: the story opens it (seg000:1027)

	if (pressedRow < 0 && pressedArrow < 0)
		_log.line(Common::String::format("Room %u of place %u (type %#x, %s #%u): %s", _room,
				_world.currentLocation(), _world.placeType(), World::salFile(_world.placeType()),
				record ? _world.drawnRoom(*record, _room).salRoom() : 0, _viewOk ? "drawn" : "FAILED"));

	// The command box (build_room_command_records, seg000:2efb, then the
	// people present). Commands are resolved by text because CD and floppy
	// number them differently.
	RowAction all[kMaxRoomRows];
	int allArguments[kMaxRoomRows];
	uint16 allCommands[kMaxRoomRows];
	bool allGreyed[kMaxRoomRows];
	uint total = 0;
	if (_palacePlan) {
		// The plan's menu (ds:2012): "Done" alone.
		all[0] = kRowPlanDone;
		allArguments[0] = 0;
		allCommands[0] = _panel.findCommand("Done", true);
		allGreyed[0] = false;
		total = allCommands[0] != 0xffff ? 1 : 0;
	} else {
		addRoomRows(all, allArguments, allCommands, allGreyed, total, canLeave);
	}
	// redraw_active_command_menu (CD d36d-d410): five rows from the menu's
	// skip; the fifth becomes " Others..." (COMMAND 0xa0) when more records
	// follow or the menu is scrolled, and after the last record a scrolled
	// menu shows " Others..." too (d3ef). The rebuild resets the skip (the
	// first byte of the buffer, CD 2efd); the row itself turns the page
	// (d423, four records) or rewinds (d429).
	if (!_keepRowSkip && pressedRow < 0 && pressedArrow < 0)
		_roomRowSkip = 0;
	_keepRowSkip = false;
	if (_roomRowSkip >= total)
		_roomRowSkip = 0;
	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows];
	uint16 commands[Panel::kCommandRows];
	bool greyed[Panel::kCommandRows];
	uint count = 0;
	const uint16 others = _panel.findCommand("Others...", true);
	for (uint i = _roomRowSkip; count < Panel::kCommandRows; ++i) {
		const bool more = i + 1 < total || _roomRowSkip;
		if (i >= total || (count == Panel::kCommandRows - 1 && more)) {
			if ((i < total || _roomRowSkip) && others != 0xffff) {
				actions[count] = kRowOthers;
				arguments[count] = i < total ? 1 : 0; // 1: the next page, 0: back to the first
				commands[count] = others;
				greyed[count] = false;
				++count;
			}
			break;
		}
		actions[count] = all[i];
		arguments[count] = allArguments[i];
		commands[count] = allCommands[i];
		greyed[count] = allGreyed[i];
		++count;
	}
	setRows(actions, arguments, commands, count);
	Common::String rowsLine = "Room rows:";
	for (uint i = 0; i < count; ++i) {
		if (greyed[i])
			_panel.setRowDisabled(i, true);
		const char *text = _panel.commandText(i);
		rowsLine += Common::String::format(" [%s%s]", text ? text : "?", greyed[i] ? " greyed" : "");
	}
	if (rowsLine != _lastRoomRows) {
		_lastRoomRows = rowsLine;
		_log.line(rowsLine);
	}
	const bool sceneKeeps = _sceneActive && !sceneCompassDark();
	if (sceneCompassDark() || (_desert && !_walking && !sceneKeeps) || (kNightBattleView && _battle))
		for (uint d = 0; d < 4; ++d)
			exits[d] = false;
	_panel.setLeftPanel(Panel::kLeftBook);
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	// In a battle (ds:2b) the compass box is blank (floppy 329f -> 32be).
	if (sceneCompassDark() || (kNightBattleView && _battle))
		_panel.setNavMode(Panel::kNavBlank);
	if (_sceneActive && _sceneContinueLit && _rowActions[0] == kRowContinue && pressedRow < 0)
		pressedRow = 0;
	_panel.draw(_surface, exits, pressedRow, pressedArrow, day());
	if (_commList >= 0 && _world.dos()) {
		Common::Array<byte> bytes;
		if (_resources.load("COMM.HSQ", bytes)) {
			Sprite console(_system, bytes);
			drawCommReceiver(console, 1, 3); // the incoming call's settled display
		}
	}
	if (_palacePlan)
		drawPalacePlan();

	debugSetRoom((int)_room);
	debugOverlay(*_surface.surfacePtr());
	const bool dissolve = noteViewSky();
	if (_holdPresent || dissolve)
		_foldRequested = false; // that effect shows the panel
	if (_holdPresent)
		return; // spiralPresent shows it
	if (dissolve) {
		_log.line(Common::String::format("View: dissolve %s", _viewSky == 1 ? "into the open" : "indoors"));
		dissolveView(oldPalette);
		return;
	}
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	presentPanel();
}

void GameScreen::restoreRowPage() {
	// The palace plan (CD 193e, menu ds:2012) and the message list (CD 2898,
	// ds:1fc2) are menus pushed over the room's rows. Closing one (CD 19fc;
	// 29d4) draws the picture again but not the records, so the page of rows
	// (ds:2599, CD 1f0f) is the one they were opened from.
	if (_world.dos()) {
		_roomRowSkip = _menuRowSkip;
		_keepRowSkip = true;
	}
}

void GameScreen::drawCommReceiver(Sprite &console, uint glow, uint panelFrame) {
	// Floppy DS:14CD. The second side panel mirrors the first.
	Graphics::Surface *view = _surface.surfacePtr();
	console.drawFrame(0x12, view, 156, 100);
	console.drawFrame(0x0b + glow, view, 100, 86);
	for (uint row = 0; row < ARRAYSIZE(_commSignalRows); ++row)
		console.drawFrame(0x17 + _commSignalRows[row], view, 163, 103 + 3 * row);
	console.drawFrame(0x13 + panelFrame, view, 84, 92);
	console.drawFrame(0x13 + panelFrame, view, 221, 92, true);
}

void GameScreen::rollCommSignalRows() {
	uint previous = 15;
	for (uint row = 0; row < ARRAYSIZE(_commSignalRows); ++row) {
		uint sprite;
		do {
			sprite = _world.floppyDisplayRandom(15);
		} while (sprite == previous);
		_commSignalRows[row] = sprite;
		previous = sprite;
	}
}

void GameScreen::animateCommReceiver(bool incoming) {
	if (!_world.dos())
		return;
	Common::Array<byte> bytes;
	if (!_resources.load("COMM.HSQ", bytes))
		return;
	Sprite console(_system, bytes);
	const uint frames = incoming ? 20 : 13;
	_log.line(Common::String::format("COMM: %s, %u frames", incoming ? "incoming signal" : "connecting", frames));
	uint32 due = _system->getMillis();
	// The floppy sounds the console as each begins (2b30, 2aa9); the CD's
	// two loops are silent (281c, 2795).
	Common::Array<byte> voc;
	if (_world.floppy() && _resources.load("SD9.HSQ", voc)) {
		_log.line("COMM: sound SD9.HSQ");
		_shipmentSound.playVOC(voc);
	}
	for (uint frame = 0; frame < frames; ++frame) {
		// Floppy 2add-2b11. DL enters each burst as 0x0f; the next row
		// rejects the previous sparkle before picking its sprite.
		rollCommSignalRows();
		const uint step = frame & 7;
		const uint glow = incoming ? 2 : 2 + MIN<uint>(step, 8 - step);
		drawCommReceiver(console, glow, frame & 3);
		// Nine 200 Hz DOS timer ticks a frame.
		if (!isFastCapture()) {
			const Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
			presentByClock(view, 45, due);
		} else {
			_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
			_system->updateScreen();
			recordFrame(_system, 45);
		}
		if (frame == 4)
			dumpScreen(_system, incoming ? "comm-incoming-signal" : "comm-connecting");
	}
}

void GameScreen::panelAction(Panel::Action action, int row, int arrow) {
	if (action == Panel::kActionNone)
		return;
	if (action == Panel::kActionHead) {
		openMap(MapScreen::kGlobe, false);
		return;
	}
	if (action == Panel::kActionPlan) {
		// seg000:18ee: a second click closes it (the handler checks for its
		// own menu, bp = 2012h); only in the palace, not its first room.
		if (_world.currentLocation() != 0 || _room == 1 || _desert)
			return;
		_palacePlan = !_palacePlan;
		_log.line(_palacePlan ? "Palace plan: open" : "Palace plan: closed");
		if (_palacePlan)
			_menuRowSkip = _roomRowSkip;
		else
			restoreRowPage();
		requestPanelFold(); // its menu is pushed (1c8c) and popped (1c3f)
		drawRoom();
		return;
	}
	if (action == Panel::kActionCommand) {
		if (row < 0 || row >= (int)Panel::kCommandRows)
			return;
		const char *text = _panel.commandText(row);
		_log.line(Common::String::format("Command selected: %s", text ? text : "(none)"));
		switch (_rowActions[row]) {
		case kRowMap:
			openMap(MapScreen::kFlat, false);
			return;
		case kRowTalk:
			// openTalk notes the page of rows this talk is opened from;
			// endConversation decides whether the room returns to it.
			_talkFromRow = true;
			startConversation((uint)_rowArguments[row]);
			_talkFromRow = false;
			return;
		case kRowMirror:
			openMirror();
			return;
		case kRowPlanDone:
			_palacePlan = false;
			_log.line("Palace plan: closed");
			restoreRowPage();
			requestPanelFold();
			drawRoom();
			return;
		case kRowMixer:
			openMixer();
			return;
		case kRowOrnithopter:
			openCockpit(false);
			return;
		case kRowWorm:
			// CD seg000:42d1, floppy 4b08: worm_ride_setup, then the
			// destination map without the cockpit (map_ornithopter_mode 0:
			// the view stays behind the window's border, CD 43a9-43c9).
			wormRideSetup();
			_wormBackdrop.resize(320 * 152);
			for (int y = 0; y < 152; ++y)
				memcpy(_wormBackdrop.data() + y * 320, _surface.getBasePtr(0, y), 320);
			_system->getPaletteManager()->grabPalette(_wormBackdropPalette, 0, 256);
			_wormMap = true;
			openCockpit(false);
			if (!_cockpit) {
				_wormMap = false;
				_riding = false;
			} else if (_wormMap) {
				narrate(0x2bc); // 4340: PZ2BC, as the worm's window opens
			}
			return;
		case kRowMassiveAttack:
			// menu_callback_choice_massive_attack (CD 7317-7396): the denser
			// fire while the rounds run, then 20 rounds of the sky flash
			// forced to 0x0b or 0x11 (rand_masked 0x201) with a wait of
			// 0x28 ticks, + 2 when the high byte is set.
			if (_nightAttack)
				_nightAttack->setMassive(true);
			_world.massiveAttack(_world.currentLocation());
			if (_nightAttack && !isFastCapture()) {
				for (uint k = 0; k < 20 && !_quitRequested; ++k) {
					const uint16 r = _world.lcgRandMasked(0x201);
					_nightAttack->setSkyFlashTimer((r & 1) ? 0x11 : 0x0b);
					const uint32 until = _system->getMillis() + (0x28 + (r >> 8)) * 5;
					while (_system->getMillis() < until && !_quitRequested) {
						updateNightBattle(_system->getMillis());
						Common::Event event;
						while (pollDuneEvent(_system, event))
							if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
								_quitRequested = true;
						_system->delayMillis(5);
					}
				}
			}
			if (_nightAttack)
				_nightAttack->setMassive(false);
			dumpScreen(_system, "battle-massive");
			if (!battleCheck()) {
				// The attack draws no room (CD 7317-7391): the page stays
				// while the battle goes on.
				_keepRowSkip = _world.dos() && _state.b(0x2b);
				drawRoom();
			}
			return;
		case kRowFightDay:
			// seg000:0fc5: up to 16 periods, until the battle is over.
			for (uint n = 0; n < 16 && _battle && _mode == kRoom; ++n)
				passTime(1);
			// Floppy CS:139d, CD seg000:0fd7: the room is drawn again (CS:136d,
			// CD 0fa7 -> 189a), from the first page of its rows and with its
			// people built, so a troop the battle took is off the list. A
			// battle that ended built them (battleCheck).
			if (_battle)
				rebuildAfterPeriods();
			if (_world.dos() && _mode == kRoom)
				drawRoom();
			return;
		case kRowContinue:
			sceneStep();
			return;
		case kRowOthers:
			// " Others..." (CD d45d): the next four records, or page one.
			_roomRowSkip = _rowArguments[row] ? _roomRowSkip + 4 : 0;
			_keepRowSkip = true;
			_keepPortrait = true;
			drawRoom();
			return;
		case kRowCommNew:
		case kRowCommSeen:
			_menuRowSkip = _roomRowSkip;
			openComm(_rowActions[row] == kRowCommSeen);
			return;
		case kRowCommPick: {
			// seg000:290b: the sender's face and message (their topic-4 line,
			// its variant in ds:24).
			byte variant = 0;
			const byte person = _world.viewSighting((uint)_rowArguments[row], variant);
			// 2956-2970: another sender's message is announced by the narrator
			// (PZ<sender + 0x1a>), who speaks while the receiver connects (296c
			// calls 28a1: the frames of 2795, then the wait aba9 at 28aa).
			if (_world.dos() && person != _commSender)
				narrate(0x1a + person);
			_commSender = person;
			animateCommReceiver(false);
			waitForNarrator();
			if (_world.dos() && !isFastCapture())
				revealCommSender(person);
			_state.setB(0x24, variant);
			_state.setB(0xe9, person);
			_commList = -1;
			_log.line(Common::String::format("COMM: message from person %u, variant %u", person, variant));
			presentLine(person, person, 4, 0, kTalkComm);
			return;
		}
		case kRowCommCancel:
			narrate(0x29); // 29d4: PZ029
			requestPanelFold(); // CD 29e5-29e8 (floppy 2cd6-2cdb): d316, d280
			_commList = -1;
			restoreRowPage();
			drawRoom();
			waitForNarrator(); // 29eb: jmp aba9
			return;
		case kRowWait: {
			const uint32 actionTime = _system->getMillis();
			// WAIT FOR EVENING (seg000:0f48): to period 12 of today; WAIT FOR
			// MORNING (0f67): to period 0 of the next day. At phase 0x14 the
			// wait also counts as 1000 idle ticks (seg000:0f8e): the first
			// vision comes at once in the desert.
			// The light (floppy the same code): before dawn (EVENING from
			// periods 0-1, MORNING from 11-12) the record of time + 2 is set
			// first (0fb2); a running blend ends (390a); the periods pass,
			// each arming the blend (38e1); the view comes back through
			// transition 0x2a (0fac, the spiral) in the old light, which then
			// blends to the new over 0x40 steps (captures/evening: the spiral
			// by 1.5 s, the blend from 2.5 s to about 6.75 s).
			const uint16 time = _state.w(GameState::kGameTime);
			const uint slot = time & 0x0f;
			const bool morning = _rowArguments[row] != 0;
			if (morning ? slot < 11 : slot >= 12)
				return;
			if (morning ? slot < 13 : slot < 2) {
				const uint preset = skyPaletteFor((uint16)(time + 2));
				if (_sky.steps) {
					_sky.record = (int)preset;
					loadSkyRecord(preset, _sky.skyDn, _sky.target);
				} else if (_sky.active) {
					_sky.record = (int)preset;
					loadSkyRecord(preset, _sky.skyDn, _sky.live);
					memcpy(_sky.target, _sky.live, sizeof(_sky.target));
					writeSkyLight();
				}
			}
			if (_sky.steps) {
				memcpy(_sky.live, _sky.target, sizeof(_sky.live));
				_sky.steps = 0;
			}
			const uint slots = morning ? World::kSlotsPerDay - slot : 12 - slot;
			_waitingBlend = !isDumpRun();
			const Mode before = _mode;
			const bool ending = _ending;
			_holdRedraw = true; // passTime must not draw: the spiral does
			passTime(slots);
			_holdRedraw = false;
			_waitingBlend = false;
			if (_mode != before || _ending != ending || _quitRequested)
				return; // the ending, or a battle
			if (_state.b(GameState::kPhase) == 0x14)
				_idleStart = _system->getMillis() - 5000;
			rebuildAfterPeriods(); // floppy CS:136d; the spiral draws
			if (_world.dos())
				settleRoom(kSettleRedraw); // WAIT: CD 0fac -> 189a -> 2db1
			spiralPresent(actionTime);
			// The frame tasks do not run during a transition: the blend's
			// first due step runs as soon as the spiral returns. The DOS
			// dispatcher calls the overdue task once, not once per missed
			// interval. The remaining steps keep the normal sky cadence.
			if (_sky.steps) {
				if (_world.floppy()) {
					const uint32 resumeAt = isFastCapture() ? actionTime + kFloppyWaitPrepareMillis + roomSpiralMillis(131) : _system->getMillis();
					// Floppy d3d8-d3f2 calls the overdue task once and retains
					// the elapsed PIT ticks modulo its 16-tick period.
					const uint32 phaseStart = actionTime - actionTime % (kSkyStepMillis / 16);
					_sky.next = resumeAt - (resumeAt - phaseStart) % kSkyStepMillis;
				} else
					_sky.next = _system->getMillis() + (isFastCapture() ? roomSpiralMillis(130) : 0) + kSkyStepMillis;
			}
			return;
		}
		default:
			if (text)
				showStatus(Common::String::format("Dune: %s", text).c_str());
			return;
		}
	}
	if (action == Panel::kActionBook) {
		openBook();
		return;
	}
	if (kNightBattleView && _battle && action >= Panel::kActionUp && action <= Panel::kActionLeft) {
		// The compass is blank in a battle: its five elements do nothing
		// (floppy handlers at ds:23b0, all bare RET at 133d; CD ds:1d1e,
		// RET at seg000:0f66). Arrows, arrow keys and taps on the view do
		// not move Paul until the battle is over.
		_log.line("Battle: the compass does nothing");
		return;
	}

	if (_desert) {
		// ui_click_move_room in the desert (floppy 418B): each arrow is a step.
		if (_walking && action >= Panel::kActionUp && action <= Panel::kActionLeft)
			desertStep((uint)(action - Panel::kActionUp) + 1, true);
		return;
	}
	const RoomRecord *record = currentRoom();
	if (!record)
		return;
	const byte exit = record->exits[action - Panel::kActionUp];
	if (!exit || (exit < World::kExitWalkOut && (exit & 0x80)))
		return;
	if (exit >= World::kExitWalkOut) {
		// 0xFB-0xFF: Paul walks out into the desert (floppy 422C).
		walkOut(exit);
		return;
	}
	enterRoom(exit & 0x7f, row, arrow);
}

bool GameScreen::roomLeaveScan(uint room) {
	// ui_click_move_room 3faa-3fc2 (floppy likewise): ds:0c = the room Paul
	// heads for, pending_room_action 1, the interrupt gate armed; the scan
	// (run_room_leave_dialogue_scan 36d3 -> npc_auto_dialogue 3520) lets the
	// first person here whose topic-4 line holds say it ("Where are you
	// going so fast? I have to talk to you!", "DON'T USE THIS DOOR! ...",
	// a sietch's "No, no wait! ..."). A line whose event drops the gate
	// (event 2) stops the move and the talk stays open; otherwise the move
	// goes on. Capture runs skip it, as the entry scan (roomEntryScan),
	// unless dune_room_scans is set (scripts/check_room_leave.sh).
	if (((isFastCapture() || isDumpRun() || isDuneHarnessRun()) && !ConfMan.hasKey("dune_room_scans")) || _sceneActive ||
			!loadDialogue())
		return true;
	syncScreenByte();
	_state.setB(0x0c, (byte)room);
	_state.setB(0x23, 1);
	Common::Array<byte> people;
	_world.peopleInRoom(people);
	for (uint i = 0; i < people.size(); ++i) {
		const uint who = people[i];
		const uint group = MIN<uint>(who, World::kFremenChief);
		if (const uint troop = _world.troopForPerson(who))
			if (stagesScannedFigures(who))
				stageTroopForConditions(troop);
		// A follower who cannot travel (flags 0x40 and 0x02) is dropped at
		// every departure, so outside the palace he is only there from a
		// save of an engine that took him along on a worm from the desert:
		// his "stay here" line would hold Paul in that room for good.
		if (who < World::kCharacters && _world.placeType() != Location::kPalace && _world.dos() &&
				(_state.b(World::kCharacterTable + who * World::kCharacterSize + 15) & 0x42) == 0x42)
			continue;
		if (!_conversation->hasLine(group, 4, roomScanMask()))
			continue;
		_log.line(Common::String::format("Room: character %u speaks as Paul leaves for room %u", who, room));
		_conversation->armGate();
		// The line is picked before the speaker counts as met (35a6 marks
		// him afterwards): Leto's line tests "not met yet" (w[0e] bit 0).
		const uint16 met = _state.w(GameState::kPersonsMet);
		openTalk(who, stagesScannedFigures(who));
		_talkKind = kTalkNormal;
		_conversation->start(group, 4, roomScanMask(), true, true);
		_conversation->markRoomGreeting();
		_state.setW(GameState::kPersonsMet, met);
		advanceConversation();
		if (who < 16)
			_state.setW(GameState::kPersonsMet, (uint16)(_state.w(GameState::kPersonsMet) | (1 << who)));
		_conversation->finishPending(); // the line's event (2 drops the gate)
		_state.setB(0x23, 0);
		if (!_conversation->gateHeld()) {
			_log.line("Room: the move is interrupted");
			// Floppy A8B3 commits the protest (ds:19 = 0xff), then 9EEA-9EF5
			// installs the speaker's normal talk and clears it again. Only that
			// write: restarting the conversation here would drop the protest's
			// unshown pages (advanceConversation installs it on the next click).
			if (_world.dosFloppy())
				_state.setB(0x19, 0);
			return false;
		}
		waitForVoice(0, false); // CD 3fc5: the move waits for the voice (abd5)
		endConversation();
		return true;
	}
	_state.setB(0x23, 0);
	return true;
}

void GameScreen::enterRoom(uint room, int row, int arrow) {
	const uint32 clickTime = _system->getMillis();
	const bool sietchExit = _world.floppy() && !_world.amiga() && _world.placeType() <= Location::kSietchMax &&
			_room != 1 && room == 1;
	// The dissolve of a walk from a sky into none, or back, takes the
	// pressed control's interval.
	const bool dissolve = _world.dos() && !_state.b(0x2b) && _viewSky >= 0 &&
			_viewSky != (viewDrawsSky(room) ? 1 : 0) &&
			(!isFastCapture() || isRecording() || (sietchExit && isDuneHarnessRun()));
	if (row >= 0 || arrow >= 0) {
		drawRoom(row, arrow);
		if (!dissolve)
			_system->delayMillis(120);
	}
	if (!roomLeaveScan(room))
		return;
	// Amiga hunk0:57fc..5820: only entering from exterior room 1
	// selects a new song. Flights, maps and other rooms keep it running.
	if (_world.amiga() && _room == 1 && room != 1 && _world.placeType() <= 0x20) {
		const byte song = _world.placeType() == 0x20 ? 2 : 3;
		if (song != _amigaMusic) {
			_amigaMusic = song;
			if (_musicOn)
				playCurrentMusic();
		}
	}
	// ui_click_move_room (seg000:3f27): ds:26 cleared; the first move inside
	// a place marks it visited (status bit 4), counts a sietch (ds:25) and
	// flags the first entry (ds:26 = 0xff); ds:0c the new room; then
	// pending_room_action 5 for the entry lines (seg000:3fca).
	_state.setB(0x26, 0);
	// Walking in from the landing view (room 1) writes "last entering into a
	// place" (floppy 41d3-41e2, CD 3f72-3f81).
	if (_room == 1)
		autoSave(2);
	byte &status = _state.vars[Location::kTableOffset + _world.currentLocation() * Location::kRecordSize + 10];
	if (!(status & 0x10)) {
		status |= 0x10;
		if (_world.placeType() < 0x20)
			_state.setB(0x25, (byte)(_state.b(0x25) + 1));
		_state.setB(0x26, 0xff);
		autoSave(3); // "last entering new sietch" (floppy 4200-4208, CD 3f9f-3fa7)
	}
	_state.setB(0x0c, (byte)room);
	_state.setB(0x23, 5);
	// Floppy CS:4229 jumps into the present itself (42b1 -> 3073).
	if (dissolve && _world.floppy())
		_walkClick = clickTime;
	_walkSietchExit = sietchExit;
	if (room != _room)
		settleRoom(kSettleMove);
	showRoom(room, room != _room);
	_walkClick = 0;
	_walkSietchExit = false;
	if (_mode == kRoom)
		roomEntryScan();
}

// ---- The map and the globe --------------------------------------------------

void GameScreen::openMap(MapScreen::Mode mode, bool selectDestination, bool fromFlatView) {
	stopVoice("map");
	_cockpit = false;
	loadDialogue(); // the sentences: place names and the box text
	if (!_map)
		_map = new MapScreen(_system, _resources, _log, _world);
	syncMapPaul();
	_harvesterView = 0; // back from the map, the desert is drawn anew
	if (!_map->open(mode, selectDestination, fromFlatView)) {
		showStatus("Dune: map data missing");
		return;
	}
	_mode = kMap;
	if (_map) {
		_map->setFocusedTroop(0);
		_map->setTroopInfo(0);
	}
	_voiceMode = 1; // ui_show_globe_map_view forces voice_subtitle_mode 1 (5a1a)
	debugSetScene(mode == MapScreen::kFlat ? "map/flat" : "map/globe");
	drawMapScreen();
	headUp(mode == MapScreen::kFlat ? "map" : "globe"); // CD 5a1a / b8c6, floppy 67e0 / b7e6
	dumpScreen(_system, mode == MapScreen::kFlat ? (selectDestination ? "map-select" : "map-flat") : "map-globe");
}

void GameScreen::syncMapPaul() {
	_map->setPaulInDesert(_desert, _walkLng, _walkLat);
}

void GameScreen::drawMapScreen() {
	if (_cockpit) {
		drawCockpit();
		return;
	}
	_map->setDensityForMap();
	syncMapPaul();
	// The troop box stages its troop's figures for its words, and with them
	// for the dialogue conditions (floppy CS:8617, CD 78f4).
	if (_world.dos() && _map->mode() == MapScreen::kFlat && _map->troopInfo()) {
		stageTroopForConditions(_map->troopInfo());
		// The box names the job by the words twelve on from the orders'
		// (floppy CS:861d, CD 78f7: add 0xc to the staged word): "Awaiting
		// orders" where the orders have none.
		_state.setW(_state.nameTable + 8, (uint16)(_state.w(_state.nameTable + 8) + 12));
	}
	_map->draw(_surface, _panel, _sentences, _state.b(GameState::kFremenTroops));
	if (_map->mode() == MapScreen::kGlobe && _map->results() >= 100)
		drawResults();

	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows];
	uint16 commands[Panel::kCommandRows];
	bool greyed[Panel::kCommandRows];
	uint count = 0;
	auto add = [&](RowAction action, int argument, const char *text, bool prefix = false, bool grey = false) {
		const uint16 id = _panel.findCommand(text, prefix);
		if (count < Panel::kCommandRows && id != 0xffff) {
			actions[count] = action;
			arguments[count] = argument;
			commands[count] = id;
			greyed[count] = grey;
			++count;
		}
	};
	// The DOS place panel brings its own menu (floppy CS:6d50-6dab, CD
	// 5fb0-600e): outdoors the worm ride once Paul can call one; indoors the
	// ornithopter from a sietch or the first two rooms, to another place.
	RowAction placeRow = kRowStatus;
	if (_world.dos() && _map->mode() == MapScreen::kFlat && !_map->selecting() && _map->destination() >= 0) {
		if (_desert || _state.b(World::kCurrentScene) == 0xff) {
			if (_state.b(World::kPaulEvents) & 0x40)
				placeRow = kRowWormTravel;
		} else if (_map->destination() != (int)_world.currentLocation() &&
				(_world.room() <= 2 || _world.placeType() < Location::kPalace)) {
			placeRow = kRowFly;
		}
	}
	if (placeRow == kRowWormTravel) {
		add(kRowWormTravel, _map->destination(), "GO THERE RIDING A WORM");
		add(kRowPlaceCancel, 0, "Cancel", true);
	} else if (placeRow == kRowFly) {
		// Greyed when the place has no ornithopter free (floppy 6d78-6d94).
		add(kRowFly, _map->destination(), "GO THERE FLYING AN ORNI", false, parkedOrnis() == 0 || !freeOrnis());
		add(kRowPlaceCancel, 0, "Cancel", true);
	} else if (_map->mode() == MapScreen::kFlat) {
		// map_setup_main_menu (seg000:878c), menu_map_main (ds:20f2): EXIT
		// MAPS, the contact slot, SEE SPICE DENSITY, TAKE AN ORNITHOPTER and
		// FIND PROSPECTORS. Within a contact range under 2 cells (ds:1176) the
		// slot is GIVE ORDERS TO TROOP, greyed unless a troop is where Paul
		// stands; beyond it CONTACT FREMEN TROOPS, greyed without rallied
		// troops. The density is greyed and the prospectors hidden before
		// phase 5; the ornithopter is greyed without one parked here.
		const byte phase = _state.b(GameState::kPhase);
		add(kRowExitMap, 0, "EXIT MAPS");
		if (_map->selecting() && _movingTroop) {
			if (_map->destination() >= 0)
				add(kRowMoveDone, _map->destination(), "Done", true); // "  Done" on the CD, "Done" on the floppy
		} else if (_map->selecting() && (_map->destination() >= 0 || _map->destination() == -2)) {
			if (_riding)
				add(kRowWormTravel, _map->destination(), "GO THERE RIDING A WORM");
			else
				add(kRowFly, _map->destination(), "GO THERE FLYING AN ORNI");
		} else if (!_world.dos() && !_map->selecting() && _map->destination() >= 0 &&
				(_state.b(World::kPaulEvents) & 0x40) &&
				((_resources.amiga() || _resources.segaCd()) || _state.b(World::kCurrentScene) == 0xff)) {
			add(kRowWormTravel, _map->destination(), "GO THERE RIDING A WORM");
		}
		if (_world.contactRange() < 2)
			add(kRowOrders, 0, "GIVE ORDERS TO TROOP", false, !hiredTroopAt(_world.currentLocation()));
		else
			add(kRowContact, 0, "CONTACT FREMEN TROOPS", false, _state.b(GameState::kFremenTroops) == 0);
		// The row keeps its name while the overlay is up (it toggles it, as
		// the panel's close box does).
		add(kRowDensity, 0, "SEE SPICE DENSITY", false, phase < 5);
		// Floppy CS:948f-94ba (DOS CD seg000:8795-87c3) also checks the
		// active scene before counting equipment. Palace and village rooms
		// from 3 up have no map takeoff.
		const byte scene = _state.b(World::kCurrentScene);
		const bool noTakeoff = _world.dos() &&
				(scene == 0xff || (scene >= Location::kPalace && _state.b(World::kCurrentRoom) >= 3));
		add(kRowOrnithopter, 0, "TAKE AN ORNITHOPTER", false, noTakeoff || parkedOrnis() == 0);
		if (phase >= 5)
			add(kRowProspectors, 0, "FIND PROSPECTORS"); // seg000:5b1e
	} else if (_menu == kMenuNone) {
		// Floppy DUNEPRG: DS:269c; CS:b840 patches the results row.
		// EXIT GLOBE's CS:bb80 handler returns to the flat map.
		add(kRowFlatMap, 0, "EXIT GLOBE");
		add(kRowResults, 0, _map->results() ? "STANDARD VISION" : "SEE RESULTS");
		if (!_world.floppy() && !_world.segaCd()) {
			// DNCDPRG lists load before save and opens the quit confirmation directly.
			add(kRowLoadMenu, 0, "LOAD GAME");
			add(kRowSaveMenu, 0, "SAVE GAME");
			add(kRowExitGame, 0, "EXIT GAME");
		} else {
			add(kRowSaveMenu, 0, "SAVE GAME");
			add(kRowLoadMenu, 0, "LOAD GAME");
			add(kRowOptionsMenu, 0, _panel.findCommand("OPTIONS & QUIT GAME") != 0xffff ? "OPTIONS & QUIT GAME" : "EXIT GAME");
		}
	} else if (_menu == kMenuSave || _menu == kMenuLoad) {
		// Shared with the mirror's save/load menus below.
	} else if (_menu == kMenuOptions) {
		// Floppy DS:26bc. CD-style opens DS:26d4 (CS:ac52).
		add(kRowMusic, 0, "MUSIC OFF");
		add(kRowMusic, 1, "MUSIC ON (GAME RELATIVE)");
		add(kRowMusicOrderMenu, 0, "MUSIC ON (CD-STYLE)");
		add(kRowExitGame, 0, "EXIT GAME");
		add(kRowMenuBack, 0, "Cancel", true);
	} else if (_menu == kMenuMusicOrder) {
		add(kRowMusicOrder, 1, "STANDARD ORDER");
		add(kRowMusicOrder, 3, "SHUFFLE");
		add(kRowMenuBack, kMenuOptions, "Cancel", true);
	} else {
		add(kRowConfirmExit, 0, "YES I WANT TO EXIT GAME");
		add(kRowCancelExit, 0, _panel.findCommand("NO I WISH TO CONTINUE") != 0xffff ? "NO I WISH TO CONTINUE"
																				  : "NO I DON'T WANT TO FINISH");
	}
	setRows(actions, arguments, commands, count);
	for (uint i = 0; i < count; ++i)
		if (greyed[i])
			_panel.setRowDisabled(i, true);
	if (_map->mode() == MapScreen::kGlobe && (_menu == kMenuSave || _menu == kMenuLoad))
		setSaveMenuRows();
	_panel.setLeftPanel(Panel::kLeftGlobe);
	const bool exits[4] = { false, false, false, false };
	const int selectedRow = _menu == kMenuOptions ? (!_musicOn ? 0 : (_musicOrder & 1) ? 2 : 1)
			: _menu == kMenuMusicOrder ? ((_musicOrder & 2) ? 1 : 0) : -1;
	_panel.draw(_surface, exits, selectedRow, -1, day());
	_map->drawPanelExtras(_surface, _panel);
	_map->drawTroopBoxOverPanel(_surface, _panel, _sentences);
	debugOverlay(*_surface.surfacePtr());
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	presentPanel();
}

void GameScreen::mapTap(int x, int y) {
	if (_mode != kMap || !_map)
		return;
	if (_cockpit) {
		cockpitTap(x, y);
		return;
	}
	if (_world.dos() && !_map->selecting() &&
			(_map->placeRect().contains(x, y) || _map->troopInfoRect().contains(x, y)))
		return; // a click inside a box stays with it (CD 5c7c-5c8f -> 7e97)
	// The SPICE DENSITY panel likewise (CD 5c89 -> 5923), its close box and
	// footer being handled before this: no place behind it is picked.
	if (_world.dos() && _map->densityRect().contains(x, y)) {
		// A place drawn in its map: the panel closes and the flat map is
		// centred on it (CD 5923-5941, floppy CS:66cb-66ef).
		const int place = _map->selecting() ? -1 : _map->densityPlace(x, y);
		if (place >= 0) {
			_log.line(Common::String::format("Map: place %d picked in the density panel", place));
			_map->setDensity(false);
			_map->centreOn((uint)place);
			drawMapScreen();
		}
		return;
	}
	if (!_map->selecting()) {
		const uint troop = _map->hitTroop(x, y);
		if (troop) {
			// Floppy CS:9426-944a: remote contact needs range >= 2;
			// otherwise only the troop at Paul's current place can answer.
			if (_world.contactRange() < 2 && _world.troopPlace(troop) != (int)_world.currentLocation())
				return;
			_log.line(Common::String::format("Map: troop %u selected by icon", troop));
			contactTroop(troop);
			return;
		}
	}
	const int hit = _map->hitPlace(x, y);
	if (hit < 0) {
		// A desert point: the flight goes that way, and whatever the
		// companions spot on the way can be visited (seg000:4944).
		if (_map->selecting() && _map->selectPoint(x, y)) {
			_log.line(Common::String::format("Map: desert point %u/%d selected", _map->pointLongitude(), _map->pointLatitude()));
			drawMapScreen();
		} else if (!_map->selecting()) {
			// A tap on empty map space closes the open popups (seg000:5c76),
			// on DOS the density panel too (58fa).
			if (_world.dos())
				_map->setDensity(false);
			_map->setTroopInfo(0);
			if (_map->destination() >= 0) {
				_map->select(-1);
			}
			drawMapScreen();
		}
		return;
	}
	_map->setTroopInfo(0);
	if (_world.dos() && !_map->selecting() && hit == _map->destination()) {
		_map->select(-1); // a second click closes the panel (floppy CS:6a5f-6a68)
		drawMapScreen();
		return;
	}
	_map->select(hit);
	_log.line(Common::String::format("Map: place %u (%s) selected", hit,
			_sentences ? _world.locationName((uint)hit, *_sentences).c_str() : "?"));
	drawMapScreen();
	dumpScreen(_system, "map-selected");
}

void GameScreen::syncScreenByte() {
	// DOS ds:fb is negative while the map, the globe or a troop's orders are on
	// screen; 17 talk conditions of the floppy and 21 of the CD read it. The map
	// and the way back negate it (floppy 1bc2, CD 186e); GIVE ORDERS in a room,
	// which the original shows over the map, inverts it (floppy 67bb, CD 5a10)
	// and so leaves the number one higher. In the cockpit and in flight it is
	// positive; what opens over a screen (the book, the mixer) leaves it alone.
	if (!_world.dos() || _mode == kBook || _mode == kMixer)
		return;
	const bool map = _mode == kTroop || (_mode == kMap && !_cockpit && !_flying);
	const byte screen = _state.b(0xfb);
	if (map != (screen >= 0x80))
		_state.setB(0xfb, _mode == kTroop ? (byte)~screen : (byte)-screen);
}

void GameScreen::leaveMap() {
	stopVoice("map left");
	if (_map) {
		_map->setFocusedTroop(0);
		_map->setTroopInfo(0);
	}
	_cockpit = false;
	_panel.setLeftPanel(Panel::kLeftBook);
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	_menu = kMenuNone;
	_menuStatus = 0xffff;
	if (_desert && _world.dos())
		showDesert(); // EXIT MAPS outdoors leaves Paul where he stands
	else
		showRoom(_world.room());
}

// ---- Flight, results, troops ------------------------------------------------------

bool GameScreen::hiredTroopAt(uint location) const {
	Common::Array<uint> ids;
	_world.troopsAt(location, ids);
	for (uint i = 0; i < ids.size(); ++i)
		if (!_world.troop(ids[i]).harkonnen() && _world.troop(ids[i]).hired())
			return true;
	return false;
}

void GameScreen::mapRightClick(int x, int y) {
	// The flat map's right button (floppy CS:6a84-6abd, CD 5ce4-5d1a). With
	// the place box or the density panel up it does nothing; inside the troop
	// box it closes that; on empty map the box stays.
	if (_map->destination() >= 0 || _map->density())
		return;
	const uint shown = _map->troopInfo();
	if (shown && _map->troopInfoRect().contains(x, y)) {
		_map->setTroopInfo(0);
		drawMapScreen();
		return;
	}
	const uint troop = _map->hitTroop(x, y);
	if (!troop)
		return;
	_map->setTroopInfo(0);
	if (troop != shown) {
		// 85e2 (CD 78bc): only nearer than the contact range (the menu's
		// own test lets the range itself answer).
		const byte *r = _state.vars + World::kTroopTable + (troop - 1) * World::kTroopSize;
		uint16 longitude;
		int16 latitude;
		_map->paulPosition(longitude, latitude);
		if (_world.contactDistance(longitude, latitude, READ_LE_UINT16(r + 6), (int16)READ_LE_UINT16(r + 8)) <
				_world.contactRange()) {
			_log.line(Common::String::format("Map: troop %u's box", troop));
			_map->setTroopInfo(troop);
		}
	}
	drawMapScreen();
}

bool GameScreen::troopInView(uint id) const {
	if (!_map)
		return false;
	if (!_world.mapTroopIconData().empty())
		return _map->hasTroopIcon(id);
	const byte *r = _state.vars + World::kTroopTable + (id - 1) * World::kTroopSize;
	uint16 lng = READ_LE_UINT16(r + 6);
	int16 lat = (int16)READ_LE_UINT16(r + 8);
	if (!(r[3] & 0x40) && _world.troopPlace(id) >= 0) {
		const Location l = _world.location((uint)_world.troopPlace(id));
		lng = l.longitude;
		lat = l.latitude;
	}
	int x, y;
	return _map->projectPosition(lng, lat, x, y) && x >= 4 && x < 316 && y >= 4 && y < 148;
}

uint GameScreen::nextRalliedTroop(uint after) const {
	for (uint step = 1; step <= World::kTroops; ++step) {
		const uint id = (after + step - 1) % World::kTroops + 1;
		const Troop t = _world.troop(id);
		if (!t.harkonnen() && t.hired())
			return id;
	}
	return 0;
}

uint GameScreen::parkedOrnis() const {
	const Location l = _world.location(_world.currentLocation());
	const uint count = l.ornithopters + (l.type == Location::kPalace && !l.ornithopters ? 1 : 0);
	return MIN<uint>(count, 3);
}

bool GameScreen::freeOrnis() const {
	byte counts[7];
	_world.placeFreeEquipment(_world.currentLocation(), counts);
	const Location l = _world.location(_world.currentLocation());
	// The palace's pad keeps one ornithopter (parkedOrnis).
	return counts[1] || (l.type == Location::kPalace && !l.ornithopters);
}

void GameScreen::drawOrni(Graphics::Surface &target, int x, int y, uint frame) {
	// sub_13aa9: the body (ORNYTK 0), the hub (1) at +(6,30), the legs
	// (2 + clamp(frame - 15, 0, 5)) at +(4,50), the wings (8 + min(frame, 14))
	// at +(-81,-3). The sheet's palette chunk sets 80-96, its brown body and
	// green canopy (without it the outlines take the room's yellows).
	Common::Array<byte> data;
	if (!_resources.load("ORNYTK.HSQ", data))
		return;
	Sprite orni(_system, data);
	orni.setPalette();
	orni.drawFrame(0, &target, x, y);
	orni.drawFrame(1, &target, x + 6, y + 30);
	orni.drawFrame((uint16)(2 + CLIP<int>((int)frame - 15, 0, 5)), &target, x + 4, y + 50);
	// The Amiga's wing frames are cut to their size; code 0x547a adds this
	// table's shift to the DOS position.
	static const byte kAmigaWingShift[15] = { 0x8e, 0x8e, 0x8e, 0x89, 0x87, 0x81, 0x79, 0x6e, 0x5f, 0x50, 0x3f, 0x2b, 0x1d, 0x0d, 0x00 };
	const int wingX = x - 81 + (_world.amiga() ? kAmigaWingShift[MIN<uint>(frame, 14)] : 0);
	orni.drawFrame((uint16)(8 + MIN<uint>(frame, 14)), &target, wingX, y - 3);
}

Common::Point GameScreen::orniPad() const {
	if (_world.placeType() < Location::kPalace)
		return Common::Point(0x95, 0x39);
	return Common::Point(_world.floppy() ? 0xb5 : 0xca, 0x49); // floppy sub_5BD4 / CD seg000:3a95
}

void GameScreen::drawParkedOrnis(Graphics::Surface &target, uint skip) {
	// get_orni_position (CD seg000:3a95, floppy sub_5BD4): the pad at
	// (149, 57) for a sietch; elsewhere (202, 73) on the CD but (181, 73) on
	// the floppy (0xB5; the palace front's orni sat 21 px too far right).
	// Each further orni 70 to the right, 10 lower. The Amiga (code 0x5406,
	// 0x53c6) parks at (0xb5, 0x49) too and spaces the ornis 50 apart.
	const Common::Point pad = orniPad();
	int x = pad.x, y = pad.y;
	const int step = _world.amiga() ? 0x32 : 0x46;
	const uint count = parkedOrnis();
	for (uint i = 0; i < count; ++i, x += step, y += 0x0a)
		if (i >= skip)
			drawOrni(target, x, y, 0);
}

void GameScreen::animateOrni(int step) {
	// orni_anim_loop / orni_anim_draw_frame (seg000:47fb, 4821): a frame per
	// 0x14 ticks (100 ms); past frame 14 the craft climbs away, 5 pixels a
	// frame sideways and (frame - 14)^2 / 2 up. Landing runs it backwards.
	if (_world.room() != 1 || !parkedOrnis())
		return;
	_orniFrame = 0xff;
	composeView();
	_orniFrame = 0;
	Graphics::ManagedSurface clean;
	clean.create(320, 152, Graphics::PixelFormat::createFormatCLUT8());
	clean.blitFrom(*_surface.surfacePtr(), Common::Rect(0, 0, 320, 152), Common::Point(0, 0));
	const Common::Point pad = orniPad();
	const bool fast = isFastCapture();
	for (int frame = step > 0 ? 1 : 0x1f; frame >= 0 && frame <= 0x21; frame += step) {
		_surface.blitFrom(clean, Common::Rect(0, 0, 320, 152), Common::Point(0, 0));
		int x = pad.x, y = pad.y;
		if (frame > 14) {
			x -= 5 * (frame - 14) * (step > 0 ? 1 : 1);
			y -= (frame - 14) * (frame - 14) / 2;
		}
		drawOrni(*_surface.surfacePtr(), x, y, (uint)frame);
		// The other ornis stay parked (the step-first draw_ornis entry).
		drawParkedOrnis(*_surface.surfacePtr(), 1);
		_panel.drawHead(_surface); // its top rows lie in the view
		if (fast) {
			if (frame == 20) {
				_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
				dumpScreen(_system, step > 0 ? "orni-takeoff" : "orni-landing");
			}
			continue;
		}
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
		_system->updateScreen();
		if (isRecording())
			recordFrame(_system, 100); // a recorded run keeps the frame's time
		else
			waitPumping(100);
	}
	clean.free();
}

bool GameScreen::waitPumping(uint32 millis, bool interruptible) {
	// Time-stamped checkpoints must be serviced during an animation.
	// Only the DOS waits which accept a fresh input may finish early.
	const uint32 until = _system->getMillis() + millis;
	do {
		Common::Event event;
		while (pollDuneEvent(_system, event)) {
			if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER) {
				_quitRequested = true;
				return false;
			}
			if (interruptible && (event.type == Common::EVENT_KEYDOWN || event.type == Common::EVENT_LBUTTONDOWN ||
					event.type == Common::EVENT_RBUTTONDOWN || event.type == Common::EVENT_MBUTTONDOWN))
				return true;
		}
		const uint32 now = _system->getMillis();
		if ((int32)(until - now) <= 0)
			break;
		_system->delayMillis(MIN<uint32>(until - now, 5));
	} while (true);
	return false;
}

bool GameScreen::pollEvent(Common::Event &event) {
	if (!_panelDeferredInput.empty()) {
		event = _panelDeferredInput[0];
		_panelDeferredInput.remove_at(0);
		if (event.type == Common::EVENT_LBUTTONUP || event.type == Common::EVENT_RBUTTONUP)
			_log.line("Panel: deferred mouse release delivered");
		return true;
	}
	return pollDuneEvent(_system, event);
}

void GameScreen::beginBlockingInput() {
	if (_blockingInputDepth++ != 0)
		return;
	// The native floppy mouse routine compares the current button state with
	// the state it last sampled. A complete press/release between polls is
	// not a new click. Old DUNEREC1 files may omit releases; preserve their
	// existing playback behavior. New recordings store the sampled result.
	_panelCoalesceMouse = !duneDemoPlayback();
	_panelStartButtons = duneMouseButtonBits();
	_panelSawMouse = false;
}

void GameScreen::endBlockingInput() {
	if (!_blockingInputDepth || --_blockingInputDepth != 0)
		return;
	if (!_panelCoalesceMouse || !_panelSawMouse || _quitRequested)
		return;
	Common::Event event = _panelLastMouseEvent;
	// The current position survives even if a click began and ended while the
	// game was unable to poll it.
	event.type = Common::EVENT_MOUSEMOVE;
	recordDuneDemo(event);
	_panelDeferredInput.push_back(event);
	const byte current = duneMouseButtonBits();
	const byte changed = _panelStartButtons ^ current;
	if (changed & 1) {
		event.type = current & 1 ? Common::EVENT_LBUTTONDOWN : Common::EVENT_LBUTTONUP;
		recordDuneDemo(event);
		_panelDeferredInput.push_back(event);
	}
	if (changed & 2) {
		event.type = current & 2 ? Common::EVENT_RBUTTONDOWN : Common::EVENT_RBUTTONUP;
		recordDuneDemo(event);
		_panelDeferredInput.push_back(event);
	}
}

bool GameScreen::waitPanelTransition(uint32 millis) {
	const uint32 until = _system->getMillis() + millis;
	do {
		Common::Event event;
		while (pollDuneEvent(_system, event, !(_blockingInputDepth && _panelCoalesceMouse))) {
			if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER) {
				_quitRequested = true;
				return false;
			}
			if (_blockingInputDepth && _panelCoalesceMouse &&
					(event.type == Common::EVENT_MOUSEMOVE || event.type == Common::EVENT_LBUTTONDOWN ||
					 event.type == Common::EVENT_LBUTTONUP || event.type == Common::EVENT_RBUTTONDOWN ||
					 event.type == Common::EVENT_RBUTTONUP)) {
				_panelLastMouseEvent = event;
				_panelSawMouse = true;
				continue;
			}
			_panelDeferredInput.push_back(event);
		}
		const uint32 now = _system->getMillis();
		if ((int32)(until - now) <= 0)
			break;
		_system->delayMillis(MIN<uint32>(until - now, 5));
	} while (true);
	return true;
}

bool GameScreen::panelFoldAllowed() const {
	// Capture runs keep their pictures and times.
	return _world.dos() && !_world.amiga() && !_world.segaCd() && !isFastCapture() && !isDumpRun() &&
			!_quitRequested;
}

void GameScreen::requestPanelFold() {
	if (_foldRequested || !panelFoldAllowed())
		return;
	grabScreen(_foldFrame); // the picture the fold starts from
	_foldRequested = true;
}

bool GameScreen::panelRowsChanged() const {
	for (uint i = 0; i < ARRAYSIZE(_rowCommands); ++i)
		if (_rowCommands[i] != _screenCommands[i])
			return true;
	return false;
}

void GameScreen::presentPanel(PanelOwner owner) {
	// The caller has copied the whole new frame to the screen and shows it
	// here.
	for (uint i = 0; i < ARRAYSIZE(_rowCommands); ++i)
		_screenCommands[i] = _rowCommands[i];
	_screenOwner = owner;
	if (!_foldRequested) {
		_system->updateScreen();
		return;
	}
	_foldRequested = false;
	playPanelFold(_foldFrame);
}

void GameScreen::playPanelFold(const Common::Array<byte> &oldFrame) {
	const bool floppy = _world.floppy();
	const char *release = floppy ? "floppy" : "CD";
	_log.line(Common::String::format("Panel: %s fold begins", release));
	beginBlockingInput();
	Common::Array<byte> newFrame(320 * 200), visible(oldFrame);
	for (uint y = 0; y < 200; ++y)
		memcpy(newFrame.data() + y * 320, _surface.getBasePtr(0, y), 320);
	// The new view is composed, but the old command panel remains visible
	// while the VGA driver folds it into the new one.
	_system->copyRectToScreen(newFrame.data(), 320, 0, 0, 320, 159);
	_system->copyRectToScreen(oldFrame.data() + 159 * 320, 320, 0, 159, 320, 41);
	// Floppy CCA3-CCE3 (CD d239, d23d) draws two side-hand steps with a
	// ten-PIT-tick wait between them. The pending fold closes them first and
	// opens them afterward (CCE4-CD02, CD d287-d2b9).
	const auto showHands = [this](uint step) {
		_panel.drawTransitionHands(_surface, step);
		_system->copyRectToScreen(_surface.getBasePtr(0, 152), _surface.pitch, 0, 152, 92, 48);
		_system->copyRectToScreen(_surface.getBasePtr(228, 152), _surface.pitch, 228, 152, 92, 48);
		_system->updateScreen();
	};
	const auto waitHands = [this]() {
		const uint32 due = _system->getMillis() + 50;
		recordFrame(_system, 50);
		const uint32 now = _system->getMillis();
		waitPanelTransition((int32)(due - now) > 0 ? due - now : 0);
	};
	showHands(1);
	waitHands();
	showHands(2);
	const uint32 start = _system->getMillis();
	for (uint n = 0; n < 17 && !_quitRequested; ++n) {
		floppyPanelFoldFrame(visible.data(), oldFrame.data(), newFrame.data(), 17 - n);
		_system->copyRectToScreen(visible.data() + 159 * 320 + 92, 320, 92, 159, 136, 41);
		_system->updateScreen();
		// Floppy effect 0x14 waits at least five PIT ticks and then the VGA
		// retrace per step (the captured 70 Hz driver uses two retraces); the
		// CD draws one frame a call (effect 0x18) and waits until six ticks
		// have gone since before it (d292-d2b4).
		const auto at = [floppy](uint steps) -> uint32 {
			return floppy ? steps * 2000 / 70 : steps * 6 * 4993 / 1000;
		};
		const uint32 due = start + at(n + 1);
		recordFrame(_system, at(n + 1) - at(n));
		const uint32 now = _system->getMillis();
		waitPanelTransition((int32)(due - now) > 0 ? due - now : 0);
	}
	finishFloppyPanelFold(visible.data(), newFrame.data());
	_system->copyRectToScreen(visible.data() + 159 * 320 + 92, 320, 92, 159, 136, 41);
	_system->updateScreen();
	if (!_quitRequested) {
		showHands(1);
		waitHands();
	}
	// Restore the composed date, companion and compass contents, not only
	// the open hand sprites (the second native hand step redraws them).
	for (uint y = 152; y < 200; ++y) {
		memcpy(_surface.getBasePtr(0, y), newFrame.data() + y * 320, 92);
		memcpy(_surface.getBasePtr(228, y), newFrame.data() + y * 320 + 228, 92);
	}
	_system->copyRectToScreen(_surface.getBasePtr(0, 152), _surface.pitch, 0, 152, 92, 48);
	_system->copyRectToScreen(_surface.getBasePtr(228, 152), _surface.pitch, 228, 152, 92, 48);
	_system->updateScreen();
	endBlockingInput();
	_log.line(Common::String::format("Panel: %s fold ends", release));
}

void GameScreen::playVisionGlance(bool medium) {
	const char *release = _world.floppy() ? "floppy" : "CD";
	_log.line(Common::String::format("Vision: %s %s glance begins", release, medium ? "medium" : "fine"));
	Common::Array<byte> source(320 * 152), visible(320 * 152);
	for (uint y = 0; y < 152; ++y)
		memcpy(source.data() + y * 320, _surface.getBasePtr(0, y), 320);
	visible = source;
	const bool cursorVisible = CursorMan.isVisible();
	CursorMan.showMouse(false);
	recordFrame(_system, 1); // the movie shows where the effect starts and ends
	beginBlockingInput();
	for (uint pass = 0; pass < 4 && !_quitRequested; ++pass) {
		const unsigned size = medium && (pass == 1 || pass == 2) ? 4 : 2;
		unsigned count;
		const unsigned *offsets = vgaMosaicOffsets(size, count);
		const unsigned blocks = (320 / size) * (152 / size);
		// A stamp takes about 6.2/6.6 ms on the measured 12 MIPS DOSBox-X
		// capture. Original hardware speeds can change the raster boundary.
		const unsigned stampMicros = size == 2 ? 6200 : 6630;
		const Common::Array<byte> initial(visible);
		const uint32 start = _system->getMillis();
		uint32 lastRecorded = start;
		while (!_quitRequested) {
			const uint32 elapsed = _system->getMillis() - start;
			if (elapsed >= 180)
				break;
			const unsigned micros = elapsed * 1000;
			const unsigned stamp = micros / stampMicros;
			const unsigned partial = (micros % stampMicros) * blocks / stampMicros;
			if (stamp)
				floppyVisionMosaicStamp(visible.data(), source.data(), size, offsets[(stamp - 1) % count], blocks);
			else
				visible = initial;
			floppyVisionMosaicStamp(visible.data(), source.data(), size, offsets[stamp % count], partial);
			_system->copyRectToScreen(visible.data(), 320, 0, 0, 320, 152);
			_system->updateScreen();
			// Bound the optional BMP recorder to roughly 30 Hz instead of
			// writing one file for every input poll. Include elapsed I/O time
			// in the next frame's duration when storage is slow.
			const uint32 recordingNow = _system->getMillis();
			if (isRecording() && recordingNow - lastRecorded >= 33) {
				recordFrame(_system, recordingNow - lastRecorded);
				lastRecorded = recordingNow;
			}
			waitPanelTransition(5);
		}
		const uint32 recordingEnd = _system->getMillis();
		if (isRecording() && recordingEnd != lastRecorded)
			recordFrame(_system, recordingEnd - lastRecorded);
		// The native raster routine completes its current stamp before
		// returning to the caller, even when the pass timer has expired.
		if (!_quitRequested)
			floppyVisionMosaicStamp(visible.data(), source.data(), size, offsets[(179000 / stampMicros) % count], blocks);
	}
	_system->copyRectToScreen(source.data(), 320, 0, 0, 320, 152);
	CursorMan.showMouse(cursorVisible);
	_system->updateScreen();
	recordFrame(_system, 1);
	endBlockingInput();
	_log.line(Common::String::format("Vision: %s glance ends", release));
}

bool GameScreen::dreamMosaic() const {
	// Effect 6 at a dream's two ends, on both DOS releases.
	return _world.dos() && !_world.amiga() && !_world.segaCd() && !duneDemoActive() &&
			!isDuneFastHarness() && !(isDumpRun() && !dumpEveryMillis());
}

void GameScreen::grabScreen(Common::Array<byte> &frame) {
	frame.resize(320 * 200);
	Graphics::Surface *shown = _system->lockScreen();
	for (int y = 0; y < 200; ++y)
		memcpy(frame.data() + y * 320, shown->getBasePtr(0, y), 320);
	_system->unlockScreen();
}

void GameScreen::playDreamMosaic(const Common::Array<byte> &oldFrame, const byte *oldPalette, const byte *newPalette,
		bool entry) {
	// Driver effect 6 (floppy segvga 2cf3, CD 2e53): 2x2, 4x4 and 8x8 blocks
	// of the old picture, the new palette, then 8x8, 4x4 and 2x2 blocks of the
	// new one, 0x24 ticks each. The dream comes so (CD 2c92, floppy 2f4c) and
	// goes so (CD 2c8a, floppy 2f44).
	const Common::String what = Common::String::format("Vision: %s dream %s ",
			_world.floppy() ? "floppy" : "CD", entry ? "entry" : "exit");
	_log.line(what + "begins");
	Common::Array<byte> target(320 * 200), visible(320 * 152);
	for (uint y = 0; y < 200; ++y)
		memcpy(target.data() + y * 320, _surface.getBasePtr(0, y), 320);
	memcpy(visible.data(), oldFrame.data(), 320 * 152);
	const bool cursorVisible = CursorMan.isVisible();
	CursorMan.showMouse(false);
	_system->getPaletteManager()->setPalette(oldPalette, 0, 256);
	_system->copyRectToScreen(oldFrame.data(), 320, 0, 0, 320, 200);
	_system->updateScreen();
	recordFrame(_system, 1); // the movie shows where the effect starts and ends
	static const uint sizes[] = { 2, 4, 8, 8, 4, 2 };
	beginBlockingInput();
	for (uint pass = 0; pass < ARRAYSIZE(sizes) && !_quitRequested; ++pass) {
		const uint size = sizes[pass];
		unsigned count;
		const unsigned *offsets = vgaMosaicOffsets(size, count);
		const unsigned blocks = (320 / size) * (152 / size);
		const unsigned pixelsPerBlock = size * size;
		// The driver runs each pass for 36 PIT ticks. Raster throughput is
		// host-dependent; these stamp durations approximate a DOS capture.
		const unsigned stampMicros = size == 2 ? 6200 : size == 4 ? 6630 : 5000;
		const byte *source = pass < 3 ? oldFrame.data() : target.data();
		if (pass == 3) {
			// The native transition keeps the old panel's indices on screen
			// while applying the dream palette at the source/target switch.
			_system->getPaletteManager()->setPalette(newPalette, 0, 256);
		}
		const Common::Array<byte> initial(visible);
		const uint32 start = _system->getMillis();
		uint32 lastRecorded = start;
		while (!_quitRequested) {
			const uint32 elapsed = _system->getMillis() - start;
			if (elapsed >= 180)
				break;
			const unsigned micros = elapsed * 1000;
			const unsigned stamp = micros / stampMicros;
			const unsigned pixelCount = (micros % stampMicros) * blocks * pixelsPerBlock / stampMicros;
			const unsigned fullBlocks = pixelCount / pixelsPerBlock;
			const unsigned granularity = size == 2 ? 2 : 4;
			const unsigned partialPixels = (pixelCount % pixelsPerBlock) / granularity * granularity;
			if (stamp)
				floppyVisionMosaicStamp(visible.data(), source, size, offsets[(stamp - 1) % count], blocks);
			else
				visible = initial;
			floppyVisionMosaicStamp(visible.data(), source, size, offsets[stamp % count], fullBlocks, partialPixels);
			_system->copyRectToScreen(visible.data(), 320, 0, 0, 320, 152);
			_system->updateScreen();
			const uint32 recordingNow = _system->getMillis();
			if (isRecording() && recordingNow - lastRecorded >= 33) {
				recordFrame(_system, recordingNow - lastRecorded);
				lastRecorded = recordingNow;
			}
			waitPanelTransition(5);
		}
		const uint32 recordingEnd = _system->getMillis();
		if (isRecording() && recordingEnd != lastRecorded)
			recordFrame(_system, recordingEnd - lastRecorded);
		if (!_quitRequested)
			floppyVisionMosaicStamp(visible.data(), source, size, offsets[(179000 / stampMicros) % count], blocks);
	}
	_system->getPaletteManager()->setPalette(newPalette, 0, 256);
	_system->copyRectToScreen(target.data(), 320, 0, 0, 320, 200);
	CursorMan.showMouse(cursorVisible);
	_system->updateScreen();
	recordFrame(_system, 1);
	endBlockingInput();
	_log.line(what + "ends");
}

void GameScreen::setHead(uint index, bool step) {
	// ui_hud_head_redraw (CD 17be, floppy 1b53): the head's rect restored,
	// the frame drawn; then wait_a_bit(8) between the steps.
	_state.setB(GameState::kHeadIndex, (byte)index);
	_panel.setHeadIndex(index);
	_panel.redrawHead(_surface);
	_system->copyRectToScreen(_surface.getBasePtr(Panel::kHeadX, Panel::kHeadY), _surface.pitch, Panel::kHeadX,
			Panel::kHeadY, Panel::kHeadWidth, Panel::kHeadHeight);
	_system->updateScreen();
	if (!step || isFastCapture())
		return;
	if (isRecording())
		recordFrame(_system, kHeadStepMillis);
	else
		_system->delayMillis(kHeadStepMillis);
}

void GameScreen::headUp(const char *why) {
	// CD 17e6 / floppy 1b64: not while travelling, then up to 10.
	uint index = _state.b(GameState::kHeadIndex);
	if (_headTravel || index >= Panel::kHeadFacing)
		return;
	_log.line(Common::String::format("Head: up from %u (%s)", index, why));
	if (isFastCapture()) {
		setHead(Panel::kHeadFacing, false);
		return;
	}
	while (index < Panel::kHeadFacing)
		setHead(++index, true);
}

void GameScreen::headDown(const char *why) {
	// CD 181e / floppy 1b82: down to 0 (frame 16, turned away).
	uint index = _state.b(GameState::kHeadIndex);
	if (!index)
		return;
	_log.line(Common::String::format("Head: down from %u (%s)", index, why));
	if (isFastCapture()) {
		setHead(0, false);
		return;
	}
	while (index)
		setHead(--index, true);
}

void GameScreen::headFold(const char *why) {
	// CD 1843 / floppy 1b98 (ui_enter_room_view): 9, a wait, 8.
	if (!_state.b(GameState::kHeadIndex))
		return;
	_log.line(Common::String::format("Head: folded (%s)", why));
	setHead(9, true);
	setHead(8, false);
}

void GameScreen::headForDeparture() {
	// Floppy: map_confirm_travel lowers the head for every travel (4f55),
	// and the departure again (4fc7, 5019). CD: only an ornithopter travel
	// ((ds:11C9 & 3) == 1, 4745; again at the cockpit take-off, 47db);
	// another departure sets ds:E8 = 0 at once and draws it (47ad).
	if (_world.floppy() || !_riding) {
		headDown("travel");
	} else if (_state.b(GameState::kHeadIndex)) {
		_log.line("Head: turned away at once (a worm ride)");
		setHead(0, false);
	}
}

void GameScreen::lineHeadDown() {
	// CD 9fd8-9fec: a line with a talking head (lip-sync id < 0x10) outside
	// the map and globe (ds:46EB == 0) goes through 11803, which lowers the
	// head unless voices speak (ds:28E7 != 0); menu_npc_actions_cleanup
	// (97cf) raises it at the talk's end. The floppy has no such call.
	if (_world.floppy() || _voiceMode != 0 || !_talkSheet || _visionDream || _cabinView || _mode != kTalk)
		return;
	headDown("a character's line");
}

void GameScreen::openMirror() {
	// menu_callback_choice_palace_look_at_mirror (seg000:0ea6): the game
	// clock stops and the mirror still comes up.
	stopVoice("mirror");
	headDown("mirror"); // CD 0eac, floppy 1279
	_mode = kMirror;
	_menu = kMenuNone;
	_menuStatus = 0xffff;
	_log.line("Mirror: Paul looks at himself");
	// Paul's face changes with the clock (CD 917a, floppy 9c7a): min(time >> 6,
	// 8) x 2, plus 1 once ds:f4 (the desert walks' count, desert.cpp) reaches
	// 0x10: the weathered face. It is a set of its own, as a variant (ds:4327).
	const uint expression = MIN<uint>((uint)(_state.w(GameState::kGameTime) >> 6), 8u) * 2 +
							(_state.b(0xf4) >= 0x10 ? 1 : 0);
	_mirrorPaul.rest(expression, portraitIdleStarts(1));
	const byte phase = _state.b(GameState::kPhase);
	_mirrorChani.rest(portraitRest(7, 0, phase, false), portraitIdleStarts(0));
	// On opening each speaks one set through (floppy 12ea-131c, a39c): Paul his
	// own from frame 32, Chani one of her talking sets. Real time only.
	if (_world.dos() && !isDumpRun() && !isDuneHarnessRun()) {
		Common::Array<byte> data;
		if (_resources.load("PAUL.HSQ", data))
			_mirrorPaul.speak(expression, 32, Sprite(_system, data).animationFrameCount(expression));
		if (mirrorWithChani() && _resources.load("CHAN.HSQ", data)) {
			const uint set = _idleRandom.getRandomNumber(3);
			_mirrorChani.speak(set, 0, Sprite(_system, data).animationFrameCount(set));
			_log.line(Common::String::format("Mirror: Chani speaks set %u beside Paul", set));
		}
		_mirrorStep = _system->getMillis();
	}
	drawMirror();
	dumpScreen(_system, "mirror");
}

bool GameScreen::mirrorWithChani() const {
	return _world.dos() && (_state.w(GameState::kPersonsWith) & (1 << 7));
}

void GameScreen::drawMirrorPicture() {
	// callback_transition_look_at_mirror (seg000:0ed0): MIRROR.HSQ's
	// reflected bedroom (frames 0 and 1), the face or faces, then the gilt
	// frame (2).
	_surface.fillRect(Common::Rect(0, 0, 320, 152), 0);
	Common::Array<byte> data, paul;
	if (_world.amiga()) {
		// The Amiga's mirror picture has no palette: it is the bedroom's (POR).
		Common::Array<byte> bedroom;
		if (_resources.load("POR.HSQ", bedroom))
			Sprite(_system, bedroom).setPalette();
	}
	if (!_resources.load("MIRROR.HSQ", data))
		return;
	Sprite mirror(_system, data);
	mirror.setPalette();
	// The reflected bedroom is two frames: 0 (colours 129-141, the walls,
	// door and shelves) and 1 (144-158); the recording shows both. The
	// Amiga's picture is frame 1 alone.
	if (!_world.amiga())
		mirror.drawFrame(0, _surface.surfacePtr(), 0, 0);
	mirror.drawFrame(1, _surface.surfacePtr(), 0, 0);
	// DOS (floppy 12df-131c and 7a6, CD 0f08-0f45): Paul where his sheet puts
	// him; with Chani she stands there, 15 rows lower, drawn first, and Paul
	// 45 to the right.
	const bool chani = mirrorWithChani();
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	if (chani && _resources.load("CHAN.HSQ", paul)) {
		Sprite face(_system, paul);
		face.setPalette();
		face.drawAnimationFrame(_mirrorChani.set, _mirrorChani.frame, &view, 0, 15);
	}
	if (_resources.load("PAUL.HSQ", paul)) {
		Sprite face(_system, paul);
		face.setPalette();
		if (_world.amiga()) {
			// The Amiga's picture includes the gilt frame: Paul, where he
			// talks from (measured on the recording), shows inside it.
			const Common::Rect glass(12, 12, 306, 138);
			Graphics::Surface inside = _surface.surfacePtr()->getSubArea(glass);
			if (!face.drawAnimationFrame(_mirrorPaul.set, 0, &inside, -glass.left, -glass.top))
				face.drawAnimationFrame(0, 0, &inside, -glass.left, -glass.top);
		} else if (!face.drawAnimationFrame(_mirrorPaul.set, _mirrorPaul.frame, &view, chani ? 45 : 0, 0)) {
			face.drawAnimationFrame(0, 0, &view, chani ? 45 : 0, 0);
		}
	}
	mirror.setPalette();
	mirror.drawFrame(2, _surface.surfacePtr(), 0, 0);
}

void GameScreen::updateMirror(uint32 now) {
	if (!_world.dos() || isDumpRun() || isDuneHarnessRun() || now - _mirrorStep < PortraitAnimator::kStepMillis)
		return;
	_mirrorStep = now;
	Common::Array<byte> data;
	if (!_resources.load("PAUL.HSQ", data))
		return;
	bool moved = _mirrorPaul.step(_idleRandom, Sprite(_system, data).animationFrameCount(_mirrorPaul.set));
	if (mirrorWithChani() && _resources.load("CHAN.HSQ", data))
		moved = _mirrorChani.step(_idleRandom, Sprite(_system, data).animationFrameCount(_mirrorChani.set)) || moved;
	if (!moved)
		return;
	drawMirrorPicture();
	_panel.applyPalette();
	// The folded head reaches up into the view's last rows.
	_panel.drawHeadAbovePanel(*_surface.surfacePtr());
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
	_system->updateScreen();
}

void GameScreen::drawMirror() {
	// The mirror's picture; the menu is RESTART / LOAD / SAVE / EXIT GAME and
	// Look away (ds:1d1e).
	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
	drawMirrorPicture();
	_panel.applyPalette();
	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows] = { 0, 0, 0, 0, 0 };
	uint16 commands[Panel::kCommandRows];
	uint count = 0;
	auto add = [&](RowAction action, const char *text) {
		const uint16 id = _panel.findCommand(text);
		if (count < Panel::kCommandRows && id != 0xffff) {
			actions[count] = action;
			commands[count++] = id;
		}
	};
	if (_menu == kMenuNone) {
		add(kRowRestart, "RESTART GAME");
		add(kRowLoadMenu, "LOAD GAME");
		add(kRowSaveMenu, "SAVE GAME");
		add(kRowExitGame, "EXIT GAME");
		add(kRowMirrorAway, "Look away from the mirror");
	} else if (_menu == kMenuQuit) {
		add(kRowConfirmExit, "YES I WANT TO EXIT GAME");
		add(kRowCancelExit, _panel.findCommand("NO I WISH TO CONTINUE") != 0xffff ? "NO I WISH TO CONTINUE"
																				  : "NO I DON'T WANT TO FINISH");
	}
	setRows(actions, arguments, commands, count);
	if (_menu == kMenuSave || _menu == kMenuLoad)
		setSaveMenuRows();
	_panel.setLeftPanel(Panel::kLeftBook);
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	const bool exits[4] = { false, false, false, false };
	_panel.setCompassBlank(true); // the mirror's compass screen is dark
	_panel.draw(_surface, exits, -1, -1, day());
	_panel.setCompassBlank(false);
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	presentPanel();
}

uint GameScreen::flyTo(uint locationIndex, bool avoidUnsafe) {
	const Location l = _world.location(locationIndex);
	return flyToward(l.longitude, l.latitude, (int)locationIndex, avoidUnsafe);
}

uint GameScreen::flyToward(uint16 targetLongitude, int16 targetLatitude, int target, bool avoidUnsafe) {
	// Set until any return below, for syncScreenByte.
	struct Flying {
		explicit Flying(bool &flag) : _flag(flag), _before(flag) { flag = true; }
		~Flying() { _flag = _before; }
		bool &_flag;
		const bool _before;
	} flying(_flying);
	// The ornithopter flight as the executable runs it (travel_pump,
	// seg000:4f0c): a step of one map cell every 0x300 PIT ticks (3.83 s),
	// one time period every 16 steps (seg000:4b3b), the view following Paul's
	// position with its trail. A tap skips to the destination (SKIP TO
	// DESTINATION, seg000:4ffb). A companion may sight a place on the way
	// (seg000:40f9, showSighting).
	const uint from = _world.currentLocation();
	int destination = target;
	_flightSkipped = false;
	if ((int)from == destination)
		return from;
	Location a = _world.location(from), b = a;
	b.longitude = targetLongitude;
	b.latitude = targetLatitude;
	uint16 lng = a.longitude;
	int16 lat = a.latitude;
	const int startCell = _world.mapCell(a.longitude, a.latitude);
	uint total = _world.cellDistance(a.longitude, a.latitude, b.longitude, b.latitude);
	uint step = 0;
	_lastProbeStep = 0xffff;
	const uint32 kTurnRepeatMillis = 250; // 0x32 ticks between repeats of a held turn
	const bool watchTelemetryFast = ConfMan.hasKey("dune_speedrun_watch") && (
		(ConfMan.hasKey("dune_speedrun_skip_flight_after") &&
		 ConfMan.getInt("dune_speedrun_skip_flight_after") == 0) ||
		ConfMan.hasKey("dune_speedrun_no_pauses"));
	bool skipping = isFastCapture() || watchTelemetryFast;
	if (!skipping) {
		if (!_map)
			_map = new MapScreen(_system, _resources, _log, _world);
		if (!_map->open(MapScreen::kFlat, false))
			skipping = true;
		loadDialogue();
	}
	_mode = kMap;
	// ds:46df stays set in flight: a running sky blend goes on over it and
	// into the arrival (DOS only: updateSkyBlend).
	struct InFlight {
		bool &flag;
		InFlight(bool &f) : flag(f) { flag = true; }
		~InFlight() { flag = false; }
	} inFlight(_skyInFlight);
	// The floppy draws the flight as the desert view; the CD plays its MNT
	// videos (not yet), so it keeps the flat map with the trail.
	Common::Array<byte> dunesData;
	Sprite *dunes = nullptr; // set when the floppy's landscape is drawn (DUNES.HSQ)
	Common::Array<byte> ornypanData;
	Sprite *ornypan = nullptr; // its palette colours the minimap (checked against the original's flight)
	if (_resources.load("ORNYPAN.HSQ", ornypanData))
		ornypan = new Sprite(_system, ornypanData);
	if (!skipping && _resources.load("DUNES.HSQ", dunesData))
		dunes = new Sprite(_system, dunesData);
	// The route (travel_step_position, floppy 7E87 in IDA numbering; see
	// World::travelStep): a heading of 256 units a turn, re-aimed from the
	// current position at the destination before every step while homing
	// (7E4C). A free flight (a desert point picked in the cockpit) keeps its
	// heading, can be steered, and never lands (seg000:4944, on the floppy
	// 51c7: ds:11cb, whatever the vehicle): it flies on until BACK TO
	// STARTING POINT, TOWARDS NEAREST PLACE, CHANGE DESTINATION or a
	// sighting. A worm ride is the same. The dump runs keep the old landing.
	// Checked step by step against the original's memory in a palace ->
	// Carthag-Tuek flight (Spice86 memory dumps).
	uint16 destLng = targetLongitude;
	int16 destLat = targetLatitude;
	byte fraction = 0x80; // travel_step_accum at take-off
	bool freeFlight = target < 0 && !isFastCapture() && (!_riding || _world.dos());
	bool fixedHeading = false; // ds:11D5: set by steering
	byte heading = 0;
	World::compassAngle(lng, lat, destLng, destLat, heading);
	auto routeStep = [&](uint16 &stepLng, int16 &stepLat, byte &stepFraction, uint16 fromLng, int16 fromLat) {
		// 7E4C: homing re-aims from where the ornithopter is (ds:4/ds:6, even
		// during the look-ahead); a fixed heading only gets the polar guard.
		if (freeFlight || fixedHeading) {
			if (stepLat < -0x4d || stepLat > 0x4d) {
				const byte ah = (byte)((byte)(heading - 0x40) ^ (byte)((uint16)stepLat >> 8));
				if (!(ah & 0x80))
					heading = (byte)((heading & 0x80) | 0x40);
			}
		} else {
			byte aim;
			if (World::compassAngle(fromLng, fromLat, destLng, destLat, aim))
				heading = aim;
		}
		_world.travelStep(stepLng, stepLat, stepFraction, heading);
	};
	uint hostileSteps = 0;
	_lastFlightRows.clear();
	// The flight's verbs (build_room_command_records, floppy 327B): homing
	// SKIP TO DESTINATION (greyed while the hostile-zone count runs) and
	// CHANGE DESTINATION; free BACK TO STARTING POINT, TOWARDS NEAREST PLACE
	// from phase 0x32, CHANGE DESTINATION.
	enum FlightVerb { kVerbSkip, kVerbChange, kVerbBack, kVerbNearest };
	FlightVerb verbs[Panel::kCommandRows];
	uint verbCount = 0;
	auto setFlightRows = [&]() {
		static const char *const kVerbText[4] = { "SKIP TO DESTINATION", "CHANGE DESTINATION", "BACK TO STARTING POINT",
												  "TOWARDS NEAREST PLACE" };
		verbCount = 0;
		if (freeFlight) {
			verbs[verbCount++] = kVerbBack;
			if (_state.b(GameState::kPhase) >= 0x32)
				verbs[verbCount++] = kVerbNearest;
		} else {
			verbs[verbCount++] = kVerbSkip;
		}
		verbs[verbCount++] = kVerbChange;
		RowAction actions[Panel::kCommandRows];
		int arguments[Panel::kCommandRows];
		uint16 commands[Panel::kCommandRows];
		for (uint i = 0; i < verbCount; ++i) {
			actions[i] = kRowNone;
			arguments[i] = 0;
			commands[i] = _panel.findCommand(kVerbText[verbs[i]]);
		}
		setRows(actions, arguments, commands, verbCount);
		Common::String rowsLine = "Flight rows:";
		for (uint i = 0; i < verbCount; ++i)
			rowsLine += Common::String::format(" [%s]", kVerbText[verbs[i]]);
		if (rowsLine != _lastFlightRows) {
			_lastFlightRows = rowsLine;
			_log.line(rowsLine);
		}
		if (!freeFlight && hostileSteps)
			_panel.setRowDisabled(0, true);
		// rebuild_and_draw_room_nav_panel in travel (floppy 516F): the steering
		// arrows in a free flight, the dark screen while homing.
		_panel.setNavMode(freeFlight ? Panel::kNavFlight : Panel::kNavBlank);
	};
	// The landscape (floppy 4F63): its rows follow the route five steps ahead.
	const uint32 kLandFrameMillis = 80; // a frame per 16 ticks (the frame task at 546D)
	const uint stepFrames = _riding ? 16 : 8; // frames a travel step (ds:4286)
	uint landFrames = 0; // landscape frames since the rows were laid out
	auto startLandscape = [&]() {
		// 76CA: five groups of rows, each seeded one register step further on
		// (the fraction kept).
		uint16 longitudes[5];
		int16 latitudes[5];
		uint16 aheadLng = lng;
		int16 aheadLat = lat;
		byte aheadFraction = fraction;
		for (uint k = 0; k < 5; ++k) {
			longitudes[k] = aheadLng;
			latitudes[k] = aheadLat;
			routeStep(aheadLng, aheadLat, aheadFraction, lng, lat);
		}
		flightLandscapeStart(longitudes, latitudes);
		// The step counter (ds:4286) is 0 after the take-off: the first frame
		// already brings a step, then one every 8 frames (reloaded with 7;
		// the worm's every 16, reloaded with 0xf: 5cf6-5d08).
		_flightTicks = stepFrames - 1;
		_wormToggle = false;
		landFrames = 0;
	};
	auto reseedLandscape = [&]() {
		// 7AC2: five register steps ahead (the fraction kept, the heading
		// re-aimed from here), seed = longitude ^ latitude there.
		uint16 aheadLng = lng;
		int16 aheadLat = lat;
		byte aheadFraction = fraction;
		for (uint k = 0; k < 5; ++k)
			routeStep(aheadLng, aheadLat, aheadFraction, lng, lat);
		flightLandscapeReseed(aheadLng, aheadLat);
	};
	const uint32 flightStart = _system->getMillis();
	uint32 lastTimedDump = 0;
	const bool cdView = !skipping && !dunes && !_world.floppy() && (_riding ? startCdWormView() : startCdFlightView());
	auto present = [&]() {
		if (cdView) {
			// travel_probe_terrain_ahead (CD 4e8e-4ec4): the map bytes six and
			// seven steps ahead, averaged whole ((a + b) >> 1, stage bits
			// included), then the low nibble tested (>= 8 rock, 4ed0).
			uint16 aLng = lng;
			int16 aLat = lat;
			byte aFraction = fraction;
			const byte keepHeading = heading;
			for (uint k = 0; k < 6; ++k)
				routeStep(aLng, aLat, aFraction, lng, lat);
			uint16 bLng = aLng;
			int16 bLat = aLat;
			routeStep(bLng, bLat, aFraction, lng, lat);
			heading = keepHeading;
			const int c6 = _world.mapCell(aLng, aLat), c7 = _world.mapCell(bLng, bLat);
			const Common::Array<byte> &m = _world.map();
			const uint b6 = c6 >= 0 ? m[c6] : 0, b7 = c7 >= 0 ? m[c7] : 0;
			const byte terrainAhead = (byte)(((b6 + b7) >> 1) & 0x0f);
			if (step != _lastProbeStep) {
				_lastProbeStep = step;
				_log.line(Common::String::format("Flight: step %u at %u ms at %04x/%d, terrain ahead %x (bytes %02x %02x)", step, _system->getMillis(), (uint)lng, (int)lat, terrainAhead, b6, b7));
			}
			drawCdFlightView(terrainAhead);
			_map->drawMinimap(_surface, Common::Rect(202, 3, 318, 61), _panel);
			setFlightRows();
			_panel.setLeftPanel(Panel::kLeftBook);
			_panel.setCompanions(_world.companion(0), _world.companion(1));
			const bool exits[4] = { false, false, false, false };
			_panel.draw(_surface, exits, -1, -1, day());
			_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
			_system->updateScreen();
			if (!_pendingFlightDump.empty()) {
				dumpScreen(_system, _pendingFlightDump.c_str());
				_pendingFlightDump.clear();
			}
			return;
		}
		if (!dunes) {
			drawMapScreen();
			return;
		}
		Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
		_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
		_panel.applyPalette();
		// ONMAP's palette, then ORNYPAN's (the cockpit's sheet, still
		// installed from the take-off: the minimap's terrain 0x14-0x1D in its
		// browns, and the trail's colours), then the sky's.
		_map->applyPalette();
		if (ornypan)
			ornypan->setPalette();
		if (_world.amiga()) {
			// DUNES3 is not ported: the Amiga's sky over its sand colour.
			view.fillRect(Common::Rect(0, 0, 320, 78), 1);
			amigaSkyPalette(_system, _resources, _state.w(GameState::kGameTime), true);
		} else {
			drawSky(_system, _resources, view, kSkyNarrow, 320, skyPalette(), true);
			if (_world.dos()) {
				updateSkyBlend(_system->getMillis());
				setSkyPalette(false); // the hour's light, or the running blend (floppy 3b13)
			}
		}
		const uint32 nowMillis = _system->getMillis();
		// A frame every 16 ticks (546D); the eighth frame since the last step
		// makes the next one due (the counter at ds:4286), so rows and steps
		// keep the original's order: the step's row is drawn with the old seed.
		bool ticked = false;
		while (nowMillis - _flightFrameAt >= kLandFrameMillis && _flightTicks < stepFrames) {
			// The worm (floppy 54b0): the objects move and a row comes in
			// every second frame (ror [2937], 0x5555); its back every frame.
			_wormToggle = !_wormToggle;
			if (!_riding || _wormToggle)
				_flightLandscape.advance();
			if (_riding)
				wormAnimAdvance();
			_flightFrameAt += kLandFrameMillis;
			++_flightTicks;
			++landFrames;
			ticked = true;
		}
		if (nowMillis - _flightFrameAt >= 8 * kLandFrameMillis)
			_flightFrameAt = nowMillis - kLandFrameMillis; // after a pause, no rush of frames
		if (_world.amiga()) {
			view.fillRect(Common::Rect(0, 78, 320, 152), 2);
			amigaSkyGradient(view);
			amigaMirrorUiColours(_system);
		} else {
			_flightLandscape.draw(view, dunesData, _riding ? FlightLandscape::kWormHeight : FlightLandscape::kOrniHeight);
		}
		if (_riding)
			wormAnimFrame(view, false); // 5744: the worm's back over the landscape
		_map->drawMinimap(_surface, Common::Rect(202, 3, 318, 61), _panel);
		setFlightRows();
		_panel.setLeftPanel(Panel::kLeftBook);
		_panel.setCompanions(_world.companion(0), _world.companion(1));
		const bool exits[4] = { false, false, false, false };
		_panel.draw(_surface, exits, -1, -1, day());
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
		_system->updateScreen();
		// dune_dump_every samples the real-time flight too (flight-rt-<ms>),
		// and names each landscape frame by its number since the rows were laid
		// out (flight-frame-<n>), to set beside the original's.
		if (dumpEveryMillis() && ticked)
			dumpScreen(_system, Common::String::format("flight-frame-%03u", landFrames).c_str());
		if (dumpEveryMillis() && _system->getMillis() - lastTimedDump >= dumpEveryMillis()) {
			lastTimedDump = _system->getMillis();
			dumpScreen(_system, Common::String::format("flight-rt-%06u", lastTimedDump - flightStart).c_str());
		}
	};
	uint32 next = _system->getMillis();
	// travel_pump (CD 4f27-4f31): a step every 0x300 ticks of the 200.3 Hz
	// counter on the CD (captures/cd-flight-long: palace -> Carthag-Tuek,
	// 22 steps, about 84 s); the floppy's recordings keep 0.64 s a cell.
	const uint32 stepMillis = _world.floppy() ? (uint32)World::kFlightStepMillis : kCdFlightStepMillis;
	uint periods = 0;
	if (skipping && isDumpRun() && !isDuneHarnessRun()) {
		// Dump runs fly instantly; picture the view once ("flight").
		if (!_map)
			_map = new MapScreen(_system, _resources, _log, _world);
		if (_map->open(MapScreen::kFlat, false) && _resources.load("DUNES.HSQ", dunesData)) {
			loadDialogue();
			dunes = new Sprite(_system, dunesData);
			_map->addFlightTrail(a.longitude, a.latitude);
			_map->setFlight(true, (uint16)(a.longitude + (int16)(b.longitude - a.longitude) / 3),
					(int16)(a.latitude + (b.latitude - a.latitude) / 3), destination);
			startLandscape();
			for (uint n = 0; n < 20; ++n)
				_flightLandscape.advance(); // the frame below shows the rows in flight
			_flightTicks = 0;
			Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
			_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
			_panel.applyPalette();
			_map->applyPalette();
			if (_world.amiga()) {
				view.fillRect(Common::Rect(0, 0, 320, 78), 1);
				amigaSkyPalette(_system, _resources, _state.w(GameState::kGameTime), true);
				view.fillRect(Common::Rect(0, 78, 320, 152), 2);
				amigaSkyGradient(view);
				amigaMirrorUiColours(_system);
			} else {
				drawSky(_system, _resources, view, kSkyNarrow, 320, skyPalette(), true);
				_flightLandscape.draw(view, dunesData, _riding ? FlightLandscape::kWormHeight : FlightLandscape::kOrniHeight);
			}
			_map->drawMinimap(_surface, Common::Rect(202, 3, 318, 61), _panel);
			uint16 commands[Panel::kCommandRows] = { _panel.findCommand("SKIP TO DESTINATION"), _panel.findCommand("CHANGE DESTINATION") };
			RowAction actions[Panel::kCommandRows] = { kRowNone, kRowNone };
			int arguments[Panel::kCommandRows] = { 0, 0 };
			setRows(actions, arguments, commands, 2);
			_panel.setRowDisabled(1, true);
			const bool exits[4] = { false, false, false, false };
			_panel.draw(_surface, exits, -1, -1, day());
			_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
			_system->updateScreen();
			dumpScreen(_system, "flight");
			_map->setFlight(false, 0, 0, -1);
			delete dunes;
			dunes = nullptr;
		}
	}
	// CHANGE DESTINATION (floppy 51FD): the cockpit again over the flight; a
	// pick re-aims the flight under way, Cancel carries on.
	auto changeDestination = [&]() {
		_flightLng = (uint16)lng;
		_flightLat = (int16)lat;
		openCockpit(true);
		while (_cockpit && !_quitRequested) {
			Common::Event event;
			while (_cockpit && pollDuneEvent(_system, event)) {
				hoverInLoop(event);
				if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER) {
					_quitRequested = true;
				} else if (event.type == Common::EVENT_KEYDOWN && event.kbd.keycode == Common::KEYCODE_ESCAPE) {
					cockpitCancel();
				} else if (event.type == Common::EVENT_MOUSEMOVE) {
					cockpitHover(event.mouse.x, event.mouse.y);
					drawCockpit();
				} else if (event.type == Common::EVENT_LBUTTONDOWN) {
					cockpitHover(event.mouse.x, event.mouse.y);
					const int arrow = cockpitArrow(event.mouse.x, event.mouse.y);
					int row, arrowHit;
					if (arrow >= 0) {
						static const int dx[5] = { 0, 1, 0, -1, 0 }, dy[5] = { -1, 0, 1, 0, 0 };
						if (arrow == 4)
							_map->centreOnPosition(_flightLng, _flightLat);
						else
							_map->scroll(dx[arrow], dy[arrow]);
						drawMapScreen();
					} else if (_panel.hitTest(event.mouse.x, event.mouse.y, row, arrowHit) == Panel::kActionCommand && row == 0) {
						cockpitCancel();
					} else if (event.mouse.y < 152) {
						cockpitTap(event.mouse.x, event.mouse.y);
					}
				}
			}
			updateCockpit(_system->getMillis());
			_system->delayMillis(10);
		}
		_cockpit = false;
		_mode = kMap;
		if (_changeTarget >= 0) {
			destination = _changeTarget;
			const Location d = _world.location((uint)destination);
			destLng = d.longitude;
			destLat = d.latitude;
			freeFlight = false;
		} else if (_changeTarget == -2) {
			destination = -1;
			destLng = _changeLongitude;
			destLat = _changeLatitude;
			freeFlight = !_riding || _world.dos();
			World::compassAngle(lng, lat, destLng, destLat, heading);
			fraction = 0x80;
		}
		_changeTarget = -1;
		next = _system->getMillis() + stepMillis;
		_flightFrameAt = _system->getMillis();
	};
	auto aimAt = [&](uint place) {
		destination = (int)place;
		const Location d = _world.location(place);
		destLng = d.longitude;
		destLat = d.latitude;
		freeFlight = false;
		fixedHeading = false;
	};
	// The pump's arrival test (floppy 5D1A): the cell under the ornithopter
	// is the destination's.
	auto arrived = [&]() { return _world.mapCell(lng, lat) == _world.mapCell(destLng, destLat); };
	// The steering arrows (ui_nav_panel_flight, floppy ds:2404): press and
	// hold turns 4 units every 50 ticks; the middle one resumes the flight.
	const Common::Rect kTurnLeft(258, 172, 267, 183), kResume(270, 170, 280, 183), kTurnRight(283, 172, 292, 183);
	int turning = 0;
	uint32 nextTurn = 0;
	uint cap = 4 * total + 64;
	bool noSafeLandingReported = false;
	const uint skipFlightAfter = ConfMan.hasKey("dune_speedrun")
			? (uint)MIN(2147483, MAX(0, ConfMan.getInt("dune_speedrun_skip_flight_after"))) : 0;
	const uint32 flightStarted = _system->getMillis();
	auto stepDue = [&]() { return dunes ? _flightTicks >= stepFrames : _system->getMillis() >= next; };
	for (;;) {
		if (skipFlightAfter && !freeFlight && !hostileSteps && !skipping &&
				_system->getMillis() - flightStarted >= skipFlightAfter * 1000u) {
			skipping = true;
			_log.line(Common::String::format("Flight: automatically skipping after %u second(s)", skipFlightAfter));
		}
		if (!freeFlight && arrived())
			break;
		if (!freeFlight && step >= cap) {
			_log.line("Flight: route step limit reached; setting the destination");
			lng = destLng; // a route that cannot close in: the destination
			lat = destLat;
			break;
		}
		if (!skipping && step > 0) {
			// The take-off already took the first step (floppy 4F63).
			// Recording can skip waits for a bounded flight. In free flight a
			// person must have time to steer, and the game clock must not race.
			bool recordPoll = isRecording();
			while ((!stepDue() || recordPoll) && !skipping && !_quitRequested) {
				recordPoll = false;
				if (skipFlightAfter && !freeFlight && !hostileSteps &&
						_system->getMillis() - flightStarted >= skipFlightAfter * 1000u) {
					skipping = true;
					_log.line(Common::String::format("Flight: automatically skipping after %u second(s)", skipFlightAfter));
					break;
				}
				Common::Event event;
				while (pollDuneEvent(_system, event)) {
					hoverInLoop(event);
					if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER) {
						_quitRequested = true;
					} else if (event.type == Common::EVENT_LBUTTONUP) {
						turning = 0;
					} else if (event.type == Common::EVENT_LBUTTONDOWN) {
						int row, arrow;
						const Common::Point at(event.mouse.x, event.mouse.y);
						if (freeFlight && (kTurnLeft.contains(at) || kTurnRight.contains(at))) {
							turning = kTurnLeft.contains(at) ? -4 : 4;
							nextTurn = _system->getMillis();
						} else if (freeFlight && kResume.contains(at)) {
							// RESUME FLIGHT (floppy 5CE5): nothing is paused here.
						} else if (_panel.hitTest(event.mouse.x, event.mouse.y, row, arrow) == Panel::kActionCommand &&
								   row >= 0 && row < (int)verbCount) {
							switch (verbs[row]) {
							case kVerbSkip:
								if (!hostileSteps)
									skipping = true;
								break;
							case kVerbChange:
								changeDestination();
								break;
							case kVerbBack:
								_log.line("Flight: BACK TO STARTING POINT");
								aimAt(from);
								break;
							case kVerbNearest: {
								uint best = from, bestDistance = 0xffff;
								for (uint i = 0; i < _world.locationCount(); ++i) {
									const Location c = _world.location(i);
									const uint d = _world.nearestPlaceDistance((uint16)lng, (int16)lat, c.longitude, c.latitude);
									if (!c.hidden() && d < bestDistance) {
										bestDistance = d;
										best = i;
									}
								}
								_log.line(Common::String::format("Flight: TOWARDS NEAREST PLACE, place %u", best));
								aimAt(best);
								break;
							}
							}
						} else if (!freeFlight && event.mouse.y < 152) {
							skipping = true; // a tap on the view skips, as SKIP TO DESTINATION
						}
					}
				}
				if (turning && freeFlight && _system->getMillis() >= nextTurn) {
					// adjust_travel_heading (floppy 5ECA): +-4 of 256, fixed-heading
					// mode, the fraction back to 0x80.
					heading = (byte)(heading + turning);
					_log.line(Common::String::format("Flight: steering, heading %u", heading));
					fixedHeading = true;
					fraction = 0x80;
					_flightLandscape.pan(turning < 0 ? -1 : 1); // the floppy pans the view 4 px a turn
					nextTurn = _system->getMillis() + kTurnRepeatMillis;
				}
				if (isRecording() && !freeFlight)
					break;
				if (dunes || cdView)
					present();
				_system->delayMillis(dunes ? 40 : 10); // the CD's clips keep their 80 ms frames
			}
			next += stepMillis;
		}
		if (_quitRequested)
			break;
		++step;
		if (step > 1)
			_flightTicks = 0;
		{
			const uint16 fromLng = lng;
			const int16 fromLat = lat;
			routeStep(lng, lat, fraction, fromLng, fromLat);
		}
		if (dunes) {
			if (step == 1)
				startLandscape(); // 4F63: the rows are laid out after the first step
			else
				reseedLandscape();
		}
		if (step % 16 == 0) {
			_world.advanceTime(1);
			++periods;
			// The period's events arm the sky's blend in flight too (floppy
			// 3b7b, CD 38e1), skipped steps included.
			if (_world.dos())
				skyPeriodChanged(!isFastCapture());
			if (avoidUnsafe && destination >= 0 &&
					(!_world.friendlyPlace((uint)destination) || _world.placeInBattle((uint)destination))) {
				int safe = -1;
				if (_world.friendlyPlace(from) && !_world.placeInBattle(from)) {
					safe = (int)from;
				} else {
					uint best = 0xffff;
					for (uint i = 0; i < _world.locationCount(); ++i) {
						const Location l = _world.location(i);
						if (l.hidden() || !_world.friendlyPlace(i) || _world.placeInBattle(i))
							continue;
						const uint distance = _world.cellDistance(lng, lat, l.longitude, l.latitude);
						if (distance < best) {
							best = distance;
							safe = (int)i;
						}
					}
				}
				if (safe >= 0) {
					const Location refuge = _world.location((uint)safe);
					const uint remaining = _world.cellDistance(lng, lat, refuge.longitude, refuge.latitude);
					cap = step + 4 * remaining + 64;
					_log.line(Common::String::format("Speedrun: gathering place %d became unsafe; redirecting to %d", destination, safe));
					aimAt((uint)safe);
					noSafeLandingReported = false;
				} else if (!noSafeLandingReported) {
					_log.line("Speedrun: gathering place became unsafe, but no known safe landing is available");
					noSafeLandingReported = true;
				}
			}
		}
		// travel_route_hostile_zone_check (seg000:4182): flying to a place
		// that is not the Atreides', every step over Harkonnen land (cell
		// stage 0x30) takes 0x20 from the accumulator; the first warns
		// (ENTERING HARKONNEN ZONE, and SKIP TO DESTINATION stops), the
		// eighth in a row brings the ornithopter down (room screen 2).
		if (!isFastCapture() && !_riding) {
			const bool safe = destination >= 0 && _world.friendlyPlace((uint)destination);
			if (!safe && _world.cellStage((uint16)lng, (int16)lat) == 0x30) {
				if (!hostileSteps) {
					skipping = false;
					if (!dunes)
						present();
					if (askHostileZone()) {
						if (ConfMan.hasKey("dune_speedrun"))
							aimAt(from); // the bot picks its starting point in the cockpit
						else
							changeDestination();
					}
					next = _system->getMillis() + stepMillis;
					_flightFrameAt = _system->getMillis();
				}
				if (++hostileSteps >= 8) {
					_log.line("Flight: shot down over Harkonnen land");
					if (_map)
						_map->setFlight(false, 0, 0, -1);
					delete dunes;
					delete ornypan;
					return kShotDown;
				}
			} else {
				hostileSteps = 0;
			}
		}
		if (!skipping) {
			_map->addFlightTrail((uint16)lng, (int16)lat);
			_map->setFlight(true, (uint16)lng, (int16)lat, freeFlight ? (int)from : destination);
			present();
			recordFrame(_system, stepMillis); // a recorded run: one frame a cell
		}
		if (freeFlight && step > 1 && _world.mapCell(lng, lat) == startCell) {
			// The route crossed the starting cell, the free flight's destination.
			destination = (int)from;
			break;
		}
		// travel_scan_nearby_location (floppy 4353): with someone travelling
		// with Paul (ds:10), a findable place in the 9x9 block round him and
		// within 135 degrees of the heading; the last one found. It is marked
		// discovered, the flight homes on it at once, and the companion says
		// so in the cabin (3924). The speedrun bot finds places itself.
		if (!skipping && _state.w(GameState::kPersonsWith) && !ConfMan.hasKey("dune_speedrun")) {
			int sighted = -1, sightedAt = -1;
			byte sightedBearing = 0;
			for (uint i = 0; i < _world.locationCount(); ++i) {
				if ((int)i == destination || !_world.discoverable(i))
					continue;
				const Location sl = _world.location(i);
				const int at = _world.sightKey((uint16)lng, (int16)lat, i);
				if (at < 0)
					continue;
				byte angle = heading;
				World::compassAngle(lng, lat, sl.longitude, sl.latitude, angle);
				const byte bearing = (byte)(angle - heading);
				if ((byte)(bearing + 0x60) >= 0xc0)
					continue;
				if (at < sightedAt)
					continue;
				sighted = (int)i;
				sightedAt = at;
				sightedBearing = bearing;
			}
			if (sighted >= 0) {
				_world.markDiscovered((uint)sighted);
				aimAt((uint)sighted);
				showSighting((uint)sighted, sightedBearing);
				next = _system->getMillis() + stepMillis;
				_flightFrameAt = _system->getMillis();
			}
		}
	}
	// travel_arrival_landing_sequence (CD 4894-48c6) for a sietch or the
	// palace: the minimap goes (489d), and the flight clips run on over sand
	// (terrain forced to 0, so the loop comes back to MNT1) until MNT1 plays
	// its frame 0x3c (sietch) or 0x16 (palace); the approach clip takes over
	// from there (playArrivalVideo). A skipped flight has no run-in (F1).
	if (cdView && !skipping && !_quitRequested && destination >= 0 && !_riding) {
		const byte type = _world.location((uint)destination).type;
		if (type <= Location::kPalace && _flightVideo) {
			const uint handoff = type == Location::kPalace ? 0x16 : 0x3c;
			uint lastFrame = _flightVideo->frameNumber();
			for (uint guard = 0; guard < 20000 && !_quitRequested; ++guard) {
				drawCdFlightView(0);
				const uint frame = _flightVideo->frameNumber();
				if (frame != lastFrame && _mntClip == 0 && frame == handoff)
					break;
				lastFrame = frame;
				setFlightRows();
				const bool exits[4] = { false, false, false, false };
				_panel.draw(_surface, exits, -1, -1, day());
				_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
				_system->updateScreen();
				Common::Event event;
				while (pollDuneEvent(_system, event))
					if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
						_quitRequested = true;
				_system->delayMillis(10);
			}
			_log.line(Common::String::format("Travel: the sand loop runs in to MNT1 frame %#x", handoff));
		}
	}
	if (_map)
		_map->setFlight(false, 0, 0, -1);
	delete dunes;
	delete ornypan;
	stopCdFlightView();
	// SKIP TO DESTINATION (or a tap on the view); the hostile-zone warning clears
	// `skipping`, and the original's pump then arms the clip as on a normal arrival.
	_flightSkipped = skipping;
	_clockStart = _system->getMillis();
	if (destination < 0) {
		// A flight to a point of the desert lands there (current_scene
		// 0xff); the dump and harness runs keep the old nearest-place end.
		if (!skipsRules()) {
			_log.line(Common::String::format("Flight: place %u -> the desert, %u cells", from, total));
			return kDesertLanding;
		}
		uint best = from, bestDistance = 0xffff;
		for (uint i = 0; i < _world.locationCount(); ++i) {
			const Location c = _world.location(i);
			if (c.hidden())
				continue;
			const uint d = _world.cellDistance((uint16)lng, (int16)lat, c.longitude, c.latitude);
			if (d < bestDistance) {
				bestDistance = d;
				best = i;
			}
		}
		destination = (int)best;
	}
	_log.line(Common::String::format("Flight: place %u -> %d, %u cells, %u steps, %u period(s)", from, destination, total, step, periods));
	return (uint)destination;
}

bool GameScreen::askHostileZone() {
	// pending_room_action 4, armed by travel_route_hostile_zone_check (CD
	// 4182-41ae, floppy 43d6-4402) and shown by the travel dispatch (CD
	// 35e9, floppy 3889); the flight pump waits (ds:11ca) until a row is
	// taken. The same code in both releases:
	// - a companion aboard (ds:1152): the ORNYCAB cabin, the companion's
	//   head and the fly-over line (block 16 list 4, ds:23 = 4: "Watch out!
	//   We are entering the Harkonnen zone...! We'd better get out of here
	//   fast!"), then the menu (CD 3572, floppy 3818);
	// - nobody aboard (CD 3637, floppy 38d7): the cockpit (map_screen_draw_base,
	//   CD 439f / floppy 4bce: the sky, ORNYPAN) with COMMAND "  ****  WARNING
	//   ****\r\rENTERING HARKONNEN ZONE" (CD 0xbf, floppy 0xb3) at (0x66,
	//   0x4e) in colour 0x200c, and the same menu.
	// The menu (CD ds:1f9e, floppy ds:2620): CHANGE DESTINATION (CD 497a,
	// floppy 51fd: the cockpit over the flight) and IGNORE WARNING (the
	// flight goes on); the CD adds " WHAT ? ", greyed with nobody aboard
	// (3662), lit for a companion (357c).
	// Returns true for CHANGE DESTINATION.
	if (ConfMan.hasKey("dune_speedrun")) {
		_log.line("Speedrun: CHANGE DESTINATION, back to the starting point");
		return true; // the bot never flies on into Harkonnen land
	}
	const int speaker = flyoverSpeaker();
	if (speaker == -2)
		return false; // CD 3613 / floppy 38b3: slot 0 empty, nothing is shown
	const uint16 change = _panel.findCommand("CHANGE DESTINATION"), ignore = _panel.findCommand("IGNORE WARNING");
	if (change == 0xffff || ignore == 0xffff)
		return false;
	const bool cd = !_world.floppy();
	const uint16 what = cd ? _panel.findCommand("\" WHAT ? \"") : 0xffff;
	Common::String line;
	if (speaker >= 0) {
		if (!flyoverLine(4, line))
			return false; // no line matched: no menu (CD 3628, floppy 38c8)
		_log.line(Common::String::format("Flight: entering the Harkonnen zone; companion %d: %s", speaker, line.c_str()));
		openTalk((uint)speaker);
		_cabinView = true;
		_cabinWarning = true;
		_talkLastPage = line;
		prepareCabinVoice((uint)speaker);
		layoutTalkPage();
		startTalkAnimation();
		drawTalk();
		startPreparedVoice();
	} else {
		_log.line("Flight: entering the Harkonnen zone (nobody aboard)");
		_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
		_panel.applyPalette();
		if (_map)
			_map->applyPalette();
		Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
		if (_world.amiga())
			amigaDesertView(_system, _resources, view, _state.w(GameState::kGameTime));
		else
			drawSky(_system, _resources, view, kSkyNarrow, 320, skyPalette(), true);
		setSkyPalette(false);
		Common::Array<byte> ornypanData;
		if (_resources.load("ORNYPAN.HSQ", ornypanData)) {
			Sprite ornypan(_system, ornypanData);
			ornypan.setPalette();
			ornypan.drawFrame(0, &view, 0, 19);
			ornypan.drawFrame(1, &view, 10, 43);
		}
		const uint16 warning = _panel.findCommand("****  WARNING", true);
		if (warning != 0xffff) {
			// font_draw_string (CD d1c5): '\r' goes back to x and 10 rows
			// down; colour word 0x200c: ink 0x0c, the glyph cells' clear
			// pixels in 0x20.
			const Common::String text = _panel.commandString(warning);
			int x = 0x66, y = 0x4e;
			for (uint i = 0; i < text.size(); ++i) {
				if (text[i] == '\r') {
					x = 0x66;
					y += 10;
					continue;
				}
				const char glyph[2] = { text[i], 0 };
				const int w = _panel.textWidth(glyph, false);
				_surface.fillRect(Common::Rect(x, y, x + w, y + 9), 0x20);
				_panel.drawText(_surface, glyph, x, y, 0x0c, false);
				x += w;
			}
		}
		RowAction actions[Panel::kCommandRows] = { kRowNone, kRowNone, kRowNone };
		int arguments[Panel::kCommandRows] = { 0, 0, 0 };
		uint16 commands[Panel::kCommandRows] = { change, ignore, what };
		setRows(actions, arguments, commands, what != 0xffff ? 3 : 2);
		if (what != 0xffff)
			_panel.setRowDisabled(2, true);
		_panel.setNavMode(Panel::kNavBlank);
		_panel.setLeftPanel(Panel::kLeftBook);
		_panel.setCompanions(_world.companion(0), _world.companion(1));
		const bool exits[4] = { false, false, false, false };
		_panel.draw(_surface, exits, -1, -1, day());
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
		_system->updateScreen();
	}
	{
		Common::String rows;
		for (uint i = 0; i < Panel::kCommandRows; ++i)
			if (const char *t = _panel.commandText(i))
				rows += Common::String::format("%s%s%s", rows.empty() ? "" : " / ", t, _panel.rowDisabled(i) ? " (greyed)" : "");
		_log.line("Flight: warning rows " + rows);
	}
	dumpScreen(_system, "flight-hostile");
	bool changing = false;
	for (bool done = false; !done && !_quitRequested;) {
		Common::Event event;
		while (pollDuneEvent(_system, event)) {
			hoverInLoop(event);
			if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER) {
				_quitRequested = true;
				break;
			}
			int row, arrow;
			if (event.type != Common::EVENT_LBUTTONDOWN ||
					_panel.hitTest(event.mouse.x, event.mouse.y, row, arrow) != Panel::kActionCommand)
				continue;
			if (row == 0 || row == 1) {
				changing = row == 0;
				done = true;
				break;
			}
			if (row == 2 && speaker >= 0 && what != 0xffff) {
				repeatLineVoice(); // " WHAT ? " (9ed5): the line again
				layoutTalkPage();
				drawTalk();
				startPreparedVoice();
			}
		}
		if (done)
			break;
		if (speaker >= 0)
			update();
		_system->delayMillis(10);
	}
	if (speaker >= 0) {
		_cabinView = false;
		_cabinWarning = false;
		_talkAnimating = false;
		_mode = kMap;
	}
	_log.line(changing ? "Flight: CHANGE DESTINATION at the warning" : "Flight: IGNORE WARNING");
	return changing;
}

bool GameScreen::arrivalIsFatal(uint place) {
	// location_related_to_dying_if_arriving_at_fortress (seg000:503c): at a
	// place in battle, or not the Atreides', Fremen attacking it start the
	// night battle (not built: Paul arrives); otherwise any Harkonnen troop
	// there means room screen 4, "he was immediately shot".
	// 503c-5041: every arrival clears ds:fd and ds:2b first (a battle Paul
	// flew away from, or a raid while he was leaving, ends for him here).
	_state.setB(0xfd, 0);
	_state.setB(0x2b, 0);
	_battle = false;
	if (place >= _world.locationCount() || skipsRules())
		return false;
	const Location l = _world.location(place);
	if (!(l.status & 2) && _world.friendlyPlace(place))
		return false;
	uint harkonnen = 0, attacking = 0;
	_world.countHostiles(place, harkonnen, attacking);
	if (attacking || (l.status & 2)) {
		_battle = true;
		_state.setB(0x2b, 1); // 5058
		_world.seedBattleGauge(place); // 505c -> 6144: ds:fd
		if (_world.dos())
			_world.setBattleSprite(place); // 505f-5075
		_log.line(Common::String::format("Arrival: place %u is in battle, Paul joins it", place));
		return false;
	}
	if (!harkonnen)
		return false;
	_log.line(Common::String::format("Arrival: %u Harkonnen troop(s) at place %u, Paul is shot", harkonnen, place));
	_endingText = "You know what?";
	_endingCode = 4; // pending_room_screen_request 4: Paul is shot on arrival
	emperorEnding();
	return true;
}

void GameScreen::drawInfoBox(const Common::Array<Common::String> &lines) {
	// The map's box (COMMAND "DUNE  MAP"): light fill, dark frame and text.
	const Common::Rect box(6, 6, 216, 12 + 11 * (int)MIN<uint>(lines.size(), 5));
	_surface.fillRect(box, Panel::kLightColour);
	_surface.frameRect(box, Panel::kDarkColour);
	for (uint i = 0; i < lines.size() && i < 5; ++i)
		_panel.drawText(_surface, lines[i].c_str(), 12, 9 + 11 * (int)i, Panel::kDarkColour, false);
}

void GameScreen::resultsTitles(uint day, uint charisma, Common::String &dayTitle, Common::String &charismaTitle) {
	if (!_world.dos()) {
		const char *suffix = (day % 10 == 1 && day % 100 != 11) ? "st" : (day % 10 == 2 && day % 100 != 12) ? "nd" :
							 (day % 10 == 3 && day % 100 != 13) ? "rd" : "th";
		dayTitle = Common::String::format("%u%s day on DUNE", day, suffix);
		charismaTitle = Common::String::format("CHARISMA = %u", charisma);
		return;
	}
	// Both titles are the chosen language's COMMAND strings (floppy CS:bcf9-bd13,
	// strings 0xb6 and 0xb7; CD bdfa-be11, 0xc2 and 0xc3; counted from 1) with
	// the number written over the one in the text (dde7).
	const uint first = _world.floppy() ? 0xb6 : 0xc2;
	dayTitle = _panel.commandString((uint16)(first - 1));
	charismaTitle = _panel.commandString((uint16)first);
	MapScreen::patchNumber(charismaTitle, charisma);
	const uint end = MapScreen::patchNumber(dayTitle, day);
	if (end && end + 1 < dayTitle.size()) {
		// The two characters after the day (floppy CS:bea6-bee1, CD bfa7-bfe2):
		// the units digit picks the language's entry, the first one from 4 on
		// and in the teens. French keeps its "er" for the first day alone.
		const char tens = dayTitle[end - 2];
		const uint units = dayTitle[end - 1] - '0';
		uint entry = tens != '1' && units < 4 ? units : 0;
		const uint language = _resources.language() - 1;
		if (language == 1 && entry == 1 && tens != ' ')
			entry = 0;
		const byte *suffix = _world.daySuffix(language, entry);
		if (suffix) {
			dayTitle.setChar((char)suffix[0], end);
			dayTitle.setChar((char)suffix[1], end + 1);
		}
	}
	// The DOS printer writes '@' for a byte from 0x80 on (floppy CS:cc29, CD d1c5).
	for (uint i = 0; i < dayTitle.size(); ++i)
		if ((byte)dayTitle[i] >= 0x80)
			dayTitle.setChar('@', i);
	_log.line("Results: " + dayTitle + " | " + charismaTitle);
}

void GameScreen::drawResults() {
	// The SEE RESULTS overlay as the executable lays it out (floppy CS:bcba-be24,
	// CD seg000:bdbb-bed6; text records at ds:2494, floppy 29b0, gauges at
	// ds:24ee, floppy 2a0a): the day and charisma on top in the large font, the
	// house emblems, then for each pair Harkonnen (colour 0x3f) and Atreides
	// (0x25, floppy 0x26) - the controlled areas, the spice production (x10 kg)
	// and the number of men - as figures, ICONES gauge bars (0x37 / 0x38, cap
	// 0x39, height <= 30) and over each the arrow of its change.
	const bool dos = _world.dos();
	if (dos)
		_world.updateResultTrends(true);
	uint harkonnenArea = 0, atreidesArea = 0, cells = 0;
	if (ensureSaves()) {
		const Common::Array<byte> &map = _saves->map();
		// seg000:bfe3: (cell & 0x30) == 0x30 Harkonnen, any other stage Atreides.
		for (uint i = 0; i + 0x187 < map.size(); ++i, ++cells) {
			const byte stage = map[i] & 0x30;
			if (stage == 0x30)
				++harkonnenArea;
			else if (stage)
				++atreidesArea;
		}
	}
	uint areaH = cells ? (harkonnenArea * 100 + cells / 2) / cells : 0;
	uint areaA = cells ? (atreidesArea * 100 + cells / 2) / cells + 1 : 0;
	// Men: ds:ac the Harkonnen troops, ds:aa the rallied ones (bytes = men / 10).
	uint menH = 0, menA = 0;
	for (uint id = 1; id <= World::kTroops; ++id) {
		const Troop t = _world.troop(id);
		if (!t.id)
			continue;
		if (t.harkonnen())
			menH += t.population / 10;
		else if (!(t.occupation & 0xa0))
			menA += t.population / 10;
	}
	const uint spiceH = _state.w(0xa8), spiceA = _state.w(0xa6);
	if (dos) {
		areaH = _state.w(0xa4);
		areaA = _state.w(0xa2);
		menH = _state.w(0xac);
		menA = _state.w(0xaa);
	}

	// The DOS day changes at midnight (floppy CS:1e19, CD 1ad1).
	const uint dayNumber = dos ? ((uint16)(_state.w(GameState::kGameTime) + 3) >> 4) + 1u : _world.day();
	// Half the charisma byte (floppy CS:BD06-BD0B: mov al,[29h]; shr ax,1;
	// the originals show 42 for ds:29 = 84, captures/globe-results).
	const uint charisma = _state.b(World::kCharisma) / 2u;
	Common::String dayTitle, charismaTitle;
	resultsTitles(dayNumber, charisma, dayTitle, charismaTitle);
	struct Text {
		int x, y;
		byte colour;
		Common::String text;
	};
	const bool floppy = dos && _world.floppy();
	const byte kHarkonnen = 0x3f, kAtreides = floppy ? 0x26 : 0x25, kTitle = 0xfd, kLabel = floppy ? 0x07 : 0xfb;
	const Text texts[] = {
		{ 16, 6, kTitle, dayTitle },
		{ 216, 6, kTitle, charismaTitle },
		{ 20, 69, kHarkonnen, Common::String::format("%3u%%", areaH) },
		{ 48, 69, kAtreides, Common::String::format("%3u%%", areaA) },
		{ 8, 80, kLabel, _panel.commandString(_panel.findCommand("CONTROLLED AREAS")) },
		{ 240, 60, kHarkonnen, Common::String::format("%5u0", spiceH) },
		{ 272, 60, kAtreides, Common::String::format("%5u0", spiceA) },
		{ 236, 71, kLabel, _panel.commandString(_panel.findCommand("SPICE PRODUCTION")) },
		{ 240, 131, kHarkonnen, Common::String::format("%5u0", menH) },
		{ 272, 131, kAtreides, Common::String::format("%5u0", menA) },
		{ 236, 142, kLabel, _panel.commandString(_panel.findCommand("NUMBER OF MEN", true)) },
		{ 35, 125, kAtreides, _panel.commandString(_panel.findCommand("ATREIDES")) },
		// The floppy's string is HARKONNEN, the CD's HARKONNENS.
		{ 35, 139, kHarkonnen, _panel.findCommand("HARKONNENS") != 0xffff ? _panel.commandString(_panel.findCommand("HARKONNENS"))
				: Common::String(floppy ? "HARKONNEN" : "HARKONNENS") }
	};
	// The two titles are in the large font (floppy CS:bd13).
	for (uint i = 0; i < ARRAYSIZE(texts); ++i) {
		const bool small = !dos || i >= 2;
		// A DOS string's carriage return starts the next line under its first
		// (floppy CS:cc35-cc4f: 7 rows down in the small font, 10 in the large):
		// the German captions are two lines.
		uint start = 0;
		int y = texts[i].y;
		for (uint k = 0; k <= texts[i].text.size(); ++k) {
			if (k < texts[i].text.size() && !(dos && texts[i].text[k] == '\r'))
				continue;
			const Common::String line = texts[i].text.substr(start, k - start);
			if (!line.empty())
				_panel.drawText(_surface, line.c_str(), texts[i].x, y, texts[i].colour, small);
			start = k + 1;
			y += small ? 7 : 10;
		}
	}
	Common::Array<byte> fresk;
	if (dos && _resources.load("FRESK.HSQ", fresk)) {
		// The house emblems (floppy ds:2a22, CD 2506).
		Sprite emblems(_system, fresk);
		emblems.drawFrame(3, _surface.surfacePtr(), 11, 124);
		emblems.drawFrame(4, _surface.surfacePtr(), 11, 136);
	}
	const int anchors[6][2] = { { 26, 62 }, { 54, 62 }, { 252, 54 }, { 280, 54 }, { 252, 125 }, { 280, 125 } };
	const uint targets[6] = { areaH / 2 + 1, areaA / 2 + 1, (spiceH >> 4) + 1, (spiceA >> 4) + 1, (menH >> 8) + 1,
							  (menA >> 8) + 1 };
	for (uint g = 0; g < 6; ++g) {
		const int height = (int)MIN<uint>(targets[g], 30);
		for (int v = 1; v <= height; ++v)
			_panel.drawIcon(_surface, (uint16)((g & 1) ? 0x38 : 0x37), anchors[g][0], anchors[g][1] - v);
		_panel.drawIcon(_surface, 0x39, anchors[g][0], anchors[g][1] - height - 10);
		// Small-font glyph 1 up, 2 down or 3 level (floppy CS:bdaa-bdc9).
		const char arrow[2] = { dos ? (char)_world.var(0x116a + g) : '\0', 0 };
		if (arrow[0] >= 1 && arrow[0] <= 3)
			_panel.drawText(_surface, arrow, anchors[g][0] + 4, anchors[g][1] - height - 10,
					(g & 1) ? kAtreides : kHarkonnen, true);
	}
}

void GameScreen::openTroop(uint troopId, bool fromMap) {
	stopVoice("troop orders");
	_popupVoiced = false;
	_troopEquipment = false;
	_troopId = troopId;
	_troopFromMap = fromMap;
	_troopChoosing = false;
	_mode = kTroop;
	syncScreenByte();
	_log.line(Common::String::format("Troops: orders for troop %u", troopId));
	_contactMenu = kContactFull;
	_contactTop = -1;
	if (fromMap && _world.dos()) {
		// The menu (CD 780a, floppy 8532): too far first, then captured (but
		// not freed, 0x22), then marching. ds:4c is 0xff for a troop out of
		// reach (CD 7c17), which its chief's lines read ("TOO FAR TO BE
		// CONTACTED"), and its ring is the slow one (7c24).
		const byte occupation = _world.troop(troopId).occupation;
		const bool far = troopOutOfReach(troopId);
		if (far || ((occupation & 0x20) && occupation != 0x22))
			_contactMenu = kContactFar;
		else if (occupation & 0x40)
			_contactMenu = kContactMarching;
		_state.setB(0x4c, far ? 0xff : 0);
		if (_map) {
			_map->setRingFar(far);
			_contactTop = _map->troopIconTop(troopId);
		}
		_log.line(Common::String::format("Troops: contact with troop %u%s", troopId,
				far ? ", too far" : _contactMenu == kContactFar ? ", captured" : ""));
	}
	if (fromMap) {
		// map_setup_troop_contact_popup: the chief's contact lines (DIALOGUE
		// character 15, list 2) over the troop's staged figures.
		loadDialogue();
		stageTroopForConditions(troopId);
		const uint16 priorTalking = _state.w(GameState::kPersonsTalkingTo);
		const uint16 priorMet = _state.w(GameState::kPersonsMet);
		_conversation->start(World::kFremenChief, 2, 0x80, true);
		// Floppy map contact scans the chief's list without setting the
		// normal in-room speaker or met bits (CS:891b -> a1cd).
		if (_world.dosFloppy()) {
			_state.setW(GameState::kPersonsTalkingTo, priorTalking);
			_state.setW(GameState::kPersonsMet, priorMet);
		}
		nextTroopLine();
	}
	drawTroop();
	dumpScreen(_system, "troop");
}

void GameScreen::stageTroopForConditions(uint troopId) {
	// troop_prepare_troop_data_for_condit, seg000:31f6: the troop's figures
	// at ds:2c-4b and the name-table words the lines' placeholders read
	// (0x81/0x82 the place, 0x84 the job, 0x85 how long, 0x86-0x88 the skills).
	const Troop t = _world.troop(troopId);
	const byte *r = _state.vars + World::kTroopTable + (troopId - 1) * World::kTroopSize;
	uint16 harvest = (uint16)_world.harvestRate(troopId);
	if (_world.dosFloppy()) {
		// CS:3541/7df3: staging is not read-only. Mining updates the
		// accumulated average, the current rate and its change flags; other
		// occupations return zero and clear the two rate-change flags.
		const uint offset = World::kTroopTable + (troopId - 1) * World::kTroopSize;
		uint16 flags = READ_LE_UINT16(r + 0x10);
		if (t.occupation == Troop::kSpiceMining) {
			const uint16 elapsed = (uint16)(_state.w(GameState::kGameTime) - READ_LE_UINT16(r + 0x0a));
			const uint16 total = READ_LE_UINT16(r + 0x0e);
			uint16 average = 0;
			if (elapsed) {
				average = total / elapsed;
				if ((uint16)((total % elapsed) << 1) > elapsed)
					++average;
			}
			_state.setW(0x4a, average);
			const uint16 previous = READ_LE_UINT16(r + 0x0c);
			_state.setW(offset + 0x0c, harvest);
			if (previous != harvest)
				flags = (uint16)((flags & ~0x0c) | (previous < harvest ? 0x08 : 0x04));
		} else {
			harvest = 0;
			flags &= ~0x0c;
		}
		_state.setW(offset + 0x10, flags);
	}
	_state.setW(0x2c, t.location);
	_state.setB(0x2e, (byte)t.id);
	_state.setB(0x30, t.occupation);
	_state.setB(0x2f, t.occupation & 0x0f);
	_state.setW(0x32, READ_LE_UINT16(r + 0x10));
	_state.setW(0x34, READ_LE_UINT16(r + 0x12));
	_state.setB(0x31, r[0x12] & 0x0f);
	_state.setB(0x36, (byte)_world.motivationModifier(troopId));
	_state.setB(0x37, r[0x16 + MIN<uint>(2, (t.occupation & 0x0c) >> 2)]);
	_state.setB(0x38, t.spiceSkill);
	_state.setB(0x39, t.armySkill);
	_state.setB(0x3a, t.ecologySkill);
	_state.setB(0x3b, t.equipment);
	_state.setB(0x3c, (byte)(t.population / 10));
	_state.setB(0x40, (byte)((_state.w(GameState::kGameTime) >> 4) - r[0x14]));
	_state.setW(0x44, READ_LE_UINT16(r + 0x0c));
	_state.setW(0x46, READ_LE_UINT16(r + 0x0e));
	_state.setW(0x48, harvest);
	const uint16 names = _state.nameTable;
	const int index = (int)(t.location - Location::kTableOffset) / Location::kRecordSize;
	if (index >= 0 && (uint)index < _world.locationCount())
		_world.stageLocationForConditions((uint)index); // 31f6 ends with the troop's place
	if (index >= 0 && (uint)index < _world.locationCount()) {
		const Location l = _world.location((uint)index);
		_state.setW(names + 2, l.firstName);
		_state.setW(names + 4, (uint16)(12 + l.lastName));
	}
	// The CD's ids are 0x18 + job, 112-116 and 0xd1 + rank; the floppy
	// numbers its COMMAND records differently, so the bases are found by text
	// (1-based ids, as the name table holds them).
	const uint16 jobs = (uint16)(_panel.findCommand("Spice Mining") + 1);
	const uint16 durations = (uint16)(_panel.findCommand("for a very short time") + 1);
	const uint16 ranks = (uint16)(_panel.findCommand("On trial") + 1);
	_state.setW(names + 8, (uint16)(jobs + (t.occupation & 0x0f)));
	// 0x83 (subst_id_03, 326e): the item a searching troop wants, COMMAND
	// 0xe8 + troop +0e's low byte on the CD ("a spice-harvester" .. "some
	// bulbs"; 0xdc on the floppy).
	const uint16 items = (uint16)(_panel.findCommand("a spice-harvester") + 1);
	_state.setW(names + 6, (uint16)(items + (_world.dosFloppy() ? r[0x0e] : MIN<uint>(6, r[0x0e]))));
	if (_world.dosFloppy())
		_state.setW(names + 20, READ_LE_UINT16(r + 0x12) & 0x0f);
	// The duration phrase (CD 32c7, floppy 356b; the same code): the
	// periods since the job began (word 0x0a) at ds:42, the days at ds:41;
	// a stopped troop "but our job is finished", else below 3 periods "for a
	// very short time", below 16 "for a few hours", below 32 "for 1 day",
	// then "for 12 days" with the days written over its number (d03c finds
	// the digits, e2e3 writes three right-aligned characters ending there;
	// the COMMAND record stays patched).
	const uint periods = (uint16)(_state.w(GameState::kGameTime) - READ_LE_UINT16(r + 0x0a));
	_state.setW(0x42, (uint16)periods);
	_state.setB(0x41, (byte)(periods >> 4));
	const uint step = (t.occupation & Troop::kStopped) ? 4 : periods < 3 ? 0 : periods < 0x10 ? 1 : periods < 0x20 ? 2 : 3;
	if (step == 3 && loadDialogue())
		_sentences->patchCommandNumber((uint)(durations - 1 + 3), periods >> 4);
	_state.setW(names + 10, (uint16)(durations + step));
	_state.setW(names + 12, (uint16)(ranks + MIN<uint>(5, t.spiceSkill >> 4)));
	_state.setW(names + 14, (uint16)(ranks + MIN<uint>(5, t.armySkill >> 4)));
	_state.setW(names + 16, (uint16)(ranks + MIN<uint>(5, t.ecologySkill >> 4)));
}

void GameScreen::troopSceneStep() {
	// The scripted scene over the troop popup (CD 12f8 on the prospectors'
	// SPECIALIZE IN SPICE): action 07 raises the spice-density overlay and
	// speaks the next line of character 15's list 7 ("Here, take this map of
	// the planet."), action 08 drops it and speaks the next ("You can update
	// this map..."); the end gives the order menu back.
	Common::Array<byte> bytes;
	if (!_troopScene || !_world.sceneScript(_troopScene, bytes) || _troopSceneCursor >= bytes.size() ||
			bytes[_troopSceneCursor] == 0xff) {
		_troopScene = 0;
		if (_map)
			_map->setDensity(false);
		drawTroop();
		return;
	}
	const byte op = bytes[_troopSceneCursor++];
	if (op == 0x0e || op == 0x10) {
		if (_map)
			_map->setDensity(op == 0x0e);
		stageTroopForConditions(_troopId);
		_conversation->start(World::kFremenChief, 7, 0x80, true, true);
		Common::String page;
		bool newSentence;
		if (_conversation->next(page, newSentence)) {
			_troopLine = page;
			prepareTroopVoice(); // 13bf
		}
		_log.line(Common::String::format("Scene: troop lesson action %#x", op));
	} else {
		_log.line(Common::String::format("Scene: troop lesson action %#x not built", op));
	}
	drawTroop();
	dumpScreen(_system, Common::String::format("troop-lesson-%u", _troopSceneCursor).c_str());
}

void GameScreen::startTroopPick() {
	// seg000:8064 (floppy 8d7a): the caption (COMMAND 0x4a, "Show me where
	// you want me to go...", or 0x4b for the prospectors, who copy their
	// queue to the working one), the density popup, and the pick menu.
	_troopChoosing = false;
	_troopPicking = true;
	_pickLineBefore = _troopLine;
	_pickCount = 0;
	_pickQueue[0] = _pickQueue[1] = _pickQueue[2] = 0;
	const uint16 show = _panel.findCommand("Show me where", true);
	uint16 caption = show;
	if (_troopId == World::kProspectorTroop) {
		// The count is the first empty slot of the four words (repne scasw), at most 3.
		for (uint k = 0; k < 3 && _world.prospectorDestination(k); ++k)
			_pickQueue[_pickCount++] = _world.prospectorDestination(k);
		if (show != 0xffff)
			caption = (uint16)(show + 1);
	}
	_troopLine = caption != 0xffff ? _panel.commandString(caption) : Common::String();
	if (caption != 0xffff)
		preparePromptVoice(caption + 1u); // 80df: PO15E, PO15F
	_log.line(Common::String::format("Troops: troop %u picks a destination (command %#x \"%s\", %u queued)", _troopId,
			caption, _troopLine.c_str(), _pickCount));
	if (_map)
		_map->setDensity(true);
	drawTroop();
	dumpScreen(_system, "troop-pick");
}

bool GameScreen::dropGoneTroop() {
	// A period may take the troop whose popup is up out of the game (CD 66b1:
	// place 0xfbc, occupation 0xa0, its figure removed; the popup stays). The
	// original's order handlers test nothing and would write a job into that
	// record (6aea); the engine closes the contact instead. A captured troop
	// is still hired: its orders are the original's.
	if (!_world.dos() || !_troopFromMap || _world.troop(_troopId).hired())
		return false;
	_log.line(Common::String::format("Troops: troop %u is gone, no order", _troopId));
	_troopScene = 0;
	leaveContact(false);
	return true;
}

void GameScreen::troopPickTap(int x, int y) {
	// mouse_handler_move_troop_pick (seg000:81ec): the nearest marker within
	// 9 pixels on the popup's window; move_troop_validate_pick (8256).
	if (!_map || dropGoneTroop())
		return;
	int hit;
	if (_world.dos()) {
		// CD 81ec (floppy 8ee8): a click outside the panel cancels the pick;
		// in it the close box cancels, the footer toggles the panel's mode,
		// and a marker is taken by the "place under the pointer" test.
		const Common::Rect panel = _map->densityRect();
		if (!panel.contains(x, y) && _contactRect.contains(x, y))
			return; // the popup takes its own clicks: the pick goes on waiting
		if (!panel.contains(x, y) || Common::Rect(panel.left, panel.top, panel.left + 10, panel.top + 10).contains(x, y)) {
			endTroopPick(-1);
			return;
		}
		if (y >= panel.top + 7 + 0x59) {
			_map->setDensityMode(!_map->densityMode());
			drawTroop();
			return;
		}
		hit = _map->densityPlace(x, y);
	} else
		hit = _map->densityHit(x, y);
	if (hit < 0)
		return;
	if (_troopId != World::kProspectorTroop) {
		endTroopPick(hit);
		return;
	}
	// The prospectors take a sietch or an Atreides-held place (status bit 3).
	const Location l = _world.location((uint)hit);
	if (!l.isSietch() && !(l.status & 0x08)) {
		_log.line(Common::String::format("Troops: the prospectors cannot prospect place %d", hit));
		return;
	}
	if (_pickCount >= 3) {
		_pickCount = 0;
		_pickQueue[0] = _pickQueue[1] = _pickQueue[2] = 0;
	}
	_pickQueue[_pickCount++] = World::placeOffset((uint)hit);
	_log.line(Common::String::format("Troops: prospector destination %u = place %d (status %#x)", _pickCount, hit, l.status));
	drawTroop();
	dumpScreen(_system, Common::String::format("troop-pick-%u", _pickCount).c_str());
	if (_pickCount < 3)
		return;
	_system->delayMillis(isFastCapture() ? 0 : 250); // sub_FD63(0x32): a beat before the order
	endTroopPick(-3);
}

void GameScreen::endTroopPick(int dest) {
	// The teardown (move_troop_teardown, 82b7), then for a pick (-3 the
	// prospectors' queue) the done path (seg000:8214): the acknowledgement
	// through list 4 with ds:23 = 0x0b (0x10 when the troop is already
	// there), then troop_issue_move_order and the map's main menu.
	_troopPicking = false;
	if (_map) {
		_map->setDensity(false);
		_map->setRoute(Common::Array<Common::Point>());
	}
	if (dest == -3) {
		for (uint k = 0; k < 3; ++k)
			_world.setProspectorDestination(k, _pickQueue[k]);
		dest = _world.placeIndex(_pickQueue[0]);
		if (dest < 0)
			dest = -1; // an empty head cancels
	}
	if (dest < 0) {
		stopVoice("pick cancelled");
		_troopLine = _pickLineBefore;
		drawTroop();
		return;
	}
	if (!troopMoveReaction((uint)dest)) {
		// Event 2 drops the gate: no march now. The prospectors keep their
		// queue (already stored) and leave once this place is prospected.
		_log.line(Common::String::format("Troops: troop %u stays for now (\"%s\")", _troopId, _troopLine.c_str()));
		drawTroop();
		return;
	}
	// A paired original-game harness can align the saved random word at the
	// movement boundary without pretending the preceding RNG histories match.
	if (isDuneHarnessRun() && ConfMan.hasKey("dune_test_move_rng")) {
		const uint16 rng = (uint16)ConfMan.getInt("dune_test_move_rng");
		_state.setW(GameState::kRandomBits, rng);
		_log.line(Common::String::format("Harness: troop movement random word %#x", rng));
	}
	if (_world.issueMoveOrder(_troopId, (uint)dest))
		_log.line(Common::String::format("Troops: troop %u answers \"%s\"", _troopId, _troopLine.c_str()));
	drawTroop(!(_world.dosFloppy() && _troopFromMap));
	dumpScreen(_system, "troop-moving");
	// On the floppy a successful map pick pops the contact after the march
	// begins (8f36-8f39 -> 887f). This clears its news and records the day
	// of contact; a refused move remains in the popup above.
	if (_world.dosFloppy() && _troopFromMap)
		closeContact();
	if (_map) _map->setFocusedTroop(0);
	_mode = kMap;
	keepVoiceOnMap();
	drawMapScreen();
}

bool GameScreen::troopMoveReaction(uint dest) {
	// floppy 8fd6 (CD 82da): the troop staged as if it stood at the
	// destination, with its names, then one line of the chief's list 4.
	byte *r = _state.vars + World::kTroopTable + (_troopId - 1) * World::kTroopSize;
	const uint16 before = READ_LE_UINT16(r + 4);
	const bool same = _world.troopPlace(_troopId) == (int)dest;
	const bool stage = !_world.dosFloppy() || !same || _troopId == World::kProspectorTroop;
	if (!same)
		WRITE_LE_UINT16(r + 4, World::placeOffset(dest));
	// Floppy 8fd6-8ff6 skips staging for a non-prospector already at the
	// destination. Prospectors still take the normal destination path.
	if (stage)
		stageTroopForConditions(_troopId);
	WRITE_LE_UINT16(r + 4, before);
	const byte context = same && !(_world.dosFloppy() && _troopId == World::kProspectorTroop) ? 0x10 : 0x0b;
	_state.setB(0x23, context);
	const uint16 priorTalking = _state.w(GameState::kPersonsTalkingTo);
	const uint16 priorMet = _state.w(GameState::kPersonsMet);
	_conversation->start(World::kFremenChief, 4, 0x20, true, true); // 7bbe -> 96f1 -> 9f8b: sentence mask 0x20
	if (_world.dosFloppy() && _troopFromMap) {
		_state.setW(GameState::kPersonsTalkingTo, priorTalking);
		_state.setW(GameState::kPersonsMet, priorMet);
	}
	_conversation->armGate();
	Common::String page;
	bool newSentence;
	if (_conversation->next(page, newSentence)) {
		_troopLine = page;
		prepareTroopVoice(); // 7bd6
	}
	const bool held = _conversation->gateHeld();
	_log.line(Common::String::format("Troops: troop %u answers (ds:23 = %#x) \"%s\"%s", _troopId, context,
			_troopLine.c_str(), held ? "" : " (refuses)"));
	return held;
}

bool GameScreen::orderTroopJob(byte job) {
	// floppy 7823-784f (CD 6a89): the job (nothing when the troop has it),
	// then the chief's answer (ds:23 = 0x0a); an event there refuses, and the
	// order is taken back.
	if ((_world.troop(_troopId).occupation & 0x0f) == job)
		return true;
	byte before[World::kTroopSize];
	_world.saveTroopRecord(_troopId, before);
	_world.setTroopOccupation(_troopId, job);
	if (!troopReaction(0x0a)) {
		_world.takeOrderBack(_troopId, before);
		_log.line(Common::String::format("Troops: troop %u refuses the order", _troopId));
		return false;
	}
	if ((_world.troop(_troopId).occupation & 0x0f) >> 2) {
		// 6ab8-6abf (floppy 7852-7859): an accepted job of the army or
		// ecology classes (occupation >> 2 not 0) leaves the harvester
		// behind: equipment bit 7 goes, and nothing takes it back.
		_world.dropHarvester(_troopId);
	}
	return true;
}

void GameScreen::orderEspionage() {
	// floppy 77df-7802 (CD 6a45-6a68): the job class | 1 through the usual
	// order, whose refusal does not stop the rest; then the march to the
	// fort, about which the chief answers again, as at MOVE TROOP's end. A
	// refusal there leaves the troop the plain job of its class (785f, job &
	// 0xfc); an acceptance shuts the popup (946a) and marches (91a2).
	const int target = _world.espionageTarget(_troopId);
	if (target < 0) {
		drawTroop();
		return;
	}
	orderTroopJob((byte)((_world.troop(_troopId).occupation & 0x0c) | 1));
	_world.clearEspionageReport(_troopId);
	if (!troopMoveReaction((uint)target)) {
		_world.setTroopOccupation(_troopId, _world.troop(_troopId).occupation & 0xfc);
		drawTroop();
		dumpScreen(_system, "troop-espionage");
		return;
	}
	if (_world.issueMoveOrder(_troopId, (uint)target))
		_log.line(Common::String::format("Troops: troop %u goes spying", _troopId));
	drawTroop();
	dumpScreen(_system, "troop-espionage");
	closeTroopForMarch();
}

bool GameScreen::troopReaction(byte action) {
	// troop_present_reaction_line (CD 7bb9, floppy 88d4): the troop's
	// figures staged (31f6), ds:23 = the reaction, one line of the chief's
	// list 4 into the popup. The gate (a1c4/a1e2) tells whether the line's
	// event refused the order.
	if (!loadDialogue())
		return true;
	stageTroopForConditions(_troopId);
	_state.setB(0x23, action);
	const uint16 priorTalking = _state.w(GameState::kPersonsTalkingTo);
	const uint16 priorMet = _state.w(GameState::kPersonsMet);
	_conversation->start(World::kFremenChief, 4, 0x20, true, true); // 7bbe -> 96f1 -> 9f8b: sentence mask 0x20
	if (_world.dosFloppy() && _troopFromMap) {
		_state.setW(GameState::kPersonsTalkingTo, priorTalking);
		_state.setW(GameState::kPersonsMet, priorMet);
	}
	_conversation->armGate();
	Common::String page;
	bool newSentence;
	if (_conversation->next(page, newSentence)) {
		_troopLine = page;
		prepareTroopVoice(); // 7bd6
	}
	const bool held = _conversation->gateHeld();
	_log.line(Common::String::format("Troops: troop %u answers (ds:23 = %#x) \"%s\"%s", _troopId, action, _troopLine.c_str(),
			held ? "" : " (refuses)"));
	return held;
}

void GameScreen::searchForEquipment() {
	// GO & SEARCH FOR EQUIPMENT (CD 7734 army, 775c ecology, 776d spice;
	// floppy 8498, 84c0, 84d1): the item the class lacks; all of them, the
	// answer 0x0f "I have all the equipment I need!". The item's name goes
	// to subst_id_0c (ds:1203, floppy 1210: placeholder 0x8c).
	_troopChoosing = false;
	const int item = _world.searchedEquipment(_troopId);
	_log.line(Common::String::format("Troops: troop %u searches for equipment: item %d", _troopId, item));
	if (item < 0) {
		troopReaction(0x0f);
		drawTroop();
		dumpScreen(_system, "troop-search");
		return;
	}
	const uint16 items = (uint16)(_panel.findCommand("a spice-harvester") + 1);
	_state.setW(_state.nameTable + 24, (uint16)(items + (uint)item));
	// CD 7789 -> 77d7 -> 7d81: the item free at the troop's own place is
	// taken there, with MODIFY EQUIPMENT's answer (ds:23 = 0x0c). The floppy
	// (84ed) goes straight to the search.
	if (!_world.floppy() && _world.searchEquipmentHere(_troopId, (uint)item)) {
		troopReaction(0x0c);
		drawTroop();
		dumpScreen(_system, "troop-search");
		return;
	}
	// 7f90 (floppy 8ca1): the nearest known place with one free; none, the
	// answer 0x0e "I don't think I can find ... available in all of the
	// places around here."
	uint distance = 0;
	const int target = _world.equipmentSearchTarget(_troopId, (uint)item, &distance);
	if (target < 0) {
		_log.line(Common::String::format("Troops: troop %u finds no place with item %d within reach", _troopId, item));
		troopReaction(0x0e);
		drawTroop();
		dumpScreen(_system, "troop-search");
		return;
	}
	_log.line(Common::String::format("Troops: troop %u picks place %d for item %d (distance %u)", _troopId, target, item, distance));
	// 6a33 -> troop_apply_occupation_choice (6a89): occupation (class) | 3
	// and the answer 0x0a; an event there refuses and the job is taken back.
	const byte before = _world.troop(_troopId).occupation;
	byte record[World::kTroopSize];
	_world.saveTroopRecord(_troopId, record);
	const byte job = (byte)((before & 0x0c) | 3);
	if ((before & 0x0f) != job) {
		_world.setTroopOccupation(_troopId, job);
		if (!troopReaction(0x0a)) {
			_world.takeOrderBack(_troopId, record);
			_log.line(Common::String::format("Troops: troop %u refuses the search", _troopId));
			drawTroop();
			dumpScreen(_system, "troop-search");
			return;
		}
		// 6ab8-6abf: a troop leaving the spice class leaves its harvester.
		if (job & 0x0c)
			_state.vars[World::kTroopTable + (_troopId - 1) * World::kTroopSize + 0x19] &= 0x7f;
	}
	// 77b4-77c5: the march (84a6), then NO MORE ORDERS (8770): the map.
	const int from = _world.troopPlace(_troopId);
	_world.startEquipmentSearch(_troopId, (uint)item, (uint)target);
	if (from >= 0) {
		Common::Array<uint> left;
		_world.troopsAt((uint)from, left);
		_log.line(Common::String::format("Troops: %u troop(s) left at place %d, hired troop where Paul is: %s", left.size(), from,
				hiredTroopAt(_world.currentLocation()) ? "yes" : "no"));
	}
	drawTroop();
	dumpScreen(_system, "troop-search");
	closeTroopForMarch();
}

void GameScreen::closeTroopForMarch() {
	// A troop sent off leaves the popup for the map's own menu (floppy
	// CS:946a, CD 8770). The orders the room opened end there too (CD 877a
	// zeroes ds:46f3): the next contact from the map is the map's own.
	if (!_troopFromMap)
		return;
	_troopFromRoom = false;
	if (_map)
		_map->setFocusedTroop(0);
	_mode = kMap;
	keepVoiceOnMap(); // 8770 stops no voice
	drawMapScreen();
}

bool GameScreen::troopOutOfReach(uint troopId) const {
	// CD 7c63 (floppy 8974): from Paul (407e) to the troop's own position
	// (record words 6 and 8), against ds:1176 (floppy ds:1174).
	if (!_world.dos() || !_map || troopId < 1 || troopId > World::kTroops)
		return false;
	const byte *r = _state.vars + World::kTroopTable + (troopId - 1) * World::kTroopSize;
	uint16 longitude;
	int16 latitude;
	_map->paulPosition(longitude, latitude);
	return _world.contactDistance(longitude, latitude, READ_LE_UINT16(r + 6), (int16)READ_LE_UINT16(r + 8)) >
			_world.contactRange();
}

void GameScreen::contactTroop(uint troopId) {
	// CD 8685: the contact before is closed (7b58) and so are the other
	// popups, then the ring (697c), the menu (780a) and the popup (7c02).
	if (_mode == kTroop && _troopFromMap)
		closeContact();
	if (_map) {
		_map->setTroopInfo(0);
		if (_world.dos()) {
			_map->select(-1);
			_map->setDensity(false);
		}
		_map->setFocusedTroop(troopId);
	}
	// 86a0-86a3 (floppy 939c-939f): after the boxes, nothing for a troop that
	// is not hired.
	if (_world.dos() && (troopId < 1 || troopId > World::kTroops || !_world.troop(troopId).hired())) {
		if (_map)
			_map->setFocusedTroop(0);
		if (_mode == kMap)
			drawMapScreen();
		return;
	}
	_troopPicking = false;
	_lastContacted = troopId;
	_recruiting = false;
	openTroop(troopId, true);
}

void GameScreen::contactPaulsTroop() {
	// CD 86b9-86ca (floppy 93b3-93c4): with a contact range below 2 the map
	// centres on Paul and the first troop of his place is contacted.
	if (!_map)
		return;
	const uint first = _world.location(_world.currentLocation()).troop;
	_map->centreOnPaul();
	drawMapScreen();
	contactTroop(first);
}

void GameScreen::contactFigure(uint troopId) {
	// CD 872c (floppy 9426): below a contact range of 2 only a troop whose
	// place is Paul's answers. The troop already contacted: the popup is
	// refreshed (7c02), which says the chief's next line, as ASK FOR MORE
	// INFORMATION does (7bfe falls into 7c02).
	if (_world.contactRange() < 2 && _world.troopPlace(troopId) != (int)_world.currentLocation())
		return;
	if (_mode == kTroop && _troopFromMap && troopId == _troopId) {
		if (_world.dos()) {
			const bool far = troopOutOfReach(troopId);
			_state.setB(0x4c, far ? 0xff : 0);
			if (_map && far)
				_map->setRingFar(true);
		}
		stageTroopForConditions(troopId);
		nextTroopLine();
		drawTroop();
		return;
	}
	contactTroop(troopId);
}

uint GameScreen::nextTroopInView(uint after) const {
	for (uint step = 1; step < World::kTroops; ++step) {
		const uint id = (after + step - 1) % World::kTroops + 1;
		if (id == after)
			continue;
		const Troop t = _world.troop(id);
		if (!t.harkonnen() && t.hired() && troopInView(id))
			return id;
	}
	return 0;
}

void GameScreen::contactNextTroop(uint after) {
	const uint id = nextTroopInView(after);
	if (id)
		contactFigure(id);
}

void GameScreen::closeContact() {
	// map_close_troop_contact_popup (CD 7b58, floppy 887f): a troop Chani
	// cured brings phase 0x64 (CD 7b79 -> 1ebe; the floppy's line action 12
	// has already asked for it), then the cured bit goes with the contact's
	// other marks (7b81; not built).
	if (_world.dos())
		_state.setB(0x4c, 0); // 7b65
	_world.curedTroopMet(_troopId);
	_world.clearCuredBit(_troopId);
	_world.troopContacted(_troopId); // 7b89: the day of the contact (the daily decay's clock)
	applyStory();
}

void GameScreen::leaveContact(bool toRoom) {
	closeContact();
	_troopPicking = false;
	_troopEquipment = false;
	_troopChoosing = false;
	if (toRoom) {
		_troopFromRoom = false;
		leaveMap();
		return;
	}
	if (_map) {
		_map->setFocusedTroop(0);
		if (_world.dos()) {
			_map->setDensity(false);
			_map->setRoute(Common::Array<Common::Point>());
		}
	}
	_mode = kMap;
	drawMapScreen();
}

void GameScreen::contactMapTap(int x, int y) {
	// The flat map's left button under a popup (CD 5c76, floppy 6a14): a
	// click inside the popup stays with it; a hired troop's figure changes
	// the contact; else it is the map's own click, which closes the popup
	// (and, from the room's orders, returns there: CD 8763) before a place's
	// box opens (5fb0).
	if (!_map || _contactRect.contains(x, y))
		return;
	const uint troop = _map->hitTroop(x, y);
	if (troop) {
		contactFigure(troop);
		return;
	}
	if (_map->hitPlace(x, y) >= 0) {
		_troopFromRoom = false; // 5fb3 -> 7b36 -> 8770
		leaveContact(false);
		mapTap(x, y);
		return;
	}
	leaveContact(_troopFromRoom);
}

void GameScreen::equipmentDone() {
	// seg000:7d68: the job's viability is re-checked with the new kit.
	_troopEquipment = false;
	if ((_world.troop(_troopId).occupation & 0x0f) == Troop::kIrrigation)
		_state.vars[World::kTroopTable + (_troopId - 1) * World::kTroopSize + 3] &= (byte)~Troop::kStopped;
	stageTroopForConditions(_troopId);
	if (_world.dos()) {
		// Floppy 8a92-8ad0: what was added and removed, then the chief's
		// answer (ds:23 = 0x0c).
		const byte after = _world.troop(_troopId).equipment;
		const byte changed = _equipBefore ^ after;
		const bool orni = (after & changed & 0x40) && _world.troopPlace(_troopId) == (int)_world.currentLocation();
		_state.setB(0x3d, after & changed);
		_state.setB(0x3e, _equipBefore & changed);
		_state.setB(0x3f, orni ? 0x40 : 0);
		troopReaction(0x0c);
	}
	drawTroop();
}

bool GameScreen::nextTroopLine() {
	Common::String page;
	bool newSentence;
	if (_world.dos())
		_conversation->armGate(); // to see the line's event 7
	if (!_conversation->next(page, newSentence)) {
		// ASK FOR MORE INFORMATION starts the list over.
		stageTroopForConditions(_troopId);
		const uint16 priorTalking = _state.w(GameState::kPersonsTalkingTo);
		const uint16 priorMet = _state.w(GameState::kPersonsMet);
		_conversation->start(World::kFremenChief, 2, 0x80, true);
		if (_world.dosFloppy() && _troopFromMap) {
			_state.setW(GameState::kPersonsTalkingTo, priorTalking);
			_state.setW(GameState::kPersonsMet, priorMet);
		}
		if (!_conversation->next(page, newSentence))
			return false;
	}
	_troopLine = page;
	prepareTroopVoice(); // 7c37
	if (_world.dos() && _conversation->gateShowsKit())
		_troopKitLine = page;
	// A contact line's action 12 moves the story at once (the floppy's
	// "Oh! Chani isn't with you..." brings phase 0x64 while it shows).
	if (_pendingPhase) {
		const byte phase = _pendingPhase;
		_pendingPhase = 0;
		setGamePhase(phase);
	}
	return true;
}

bool GameScreen::popupShowsPrisoner() const {
	// The CD shows the captain's head for a captured troop by its state (CD
	// 7a6a: occupation bit 0x20 at troop byte 3), voice or none, only where
	// its place (troop word +4) has a battle (7a77: bit 2 of record byte 10) or
	// is not Atreides (5d36, carry: a sietch or village, type below 0x28, or a
	// place with mask 8 of byte 10; 7a80 jb keeps the Fremen's head).
	if (!_world.dos() || _world.floppy())
		return false;
	const Troop troop = _world.troop(_troopId);
	if (!(troop.occupation & 0x20))
		return false;
	if (troop.location < Location::kTableOffset || troop.location + Location::kRecordSize > GameState::kSize)
		return true;
	const byte *place = _state.vars + troop.location;
	return (place[10] & 2) || (place[8] >= Location::kFortressMin && !(place[10] & 8));
}

const Common::Array<byte> *GameScreen::headSheet(uint head) {
	// The mouth redraws the head up to 25 times a second and the popup is
	// drawn again often: the last sheet stays unpacked.
	static const char *const kHeads[4] = { "FRM1.HSQ", "FRM2.HSQ", "FRM3.HSQ", "HARK.HSQ" };
	if ((int)head != _headSheetIndex) {
		_headSheetIndex = -1;
		if (!_resources.load(kHeads[head], _headSheet))
			return nullptr;
		_headSheetIndex = (int)head;
	}
	return &_headSheet;
}

void GameScreen::showPopupHead() {
	drawTroopHead(_popupBox);
	// The ring's step puts the popup back from its last full draw: the head
	// there has to have this mouth too.
	if (_troopFrame.w == 320)
		_troopFrame.blitFrom(_surface, _popupBox, Common::Point(_popupBox.left, _popupBox.top));
	_system->copyRectToScreen(_surface.getBasePtr(_popupBox.left, _popupBox.top), _surface.pitch, _popupBox.left,
			_popupBox.top, _popupBox.width(), _popupBox.height());
	_system->updateScreen();
}

void GameScreen::drawTroopHead(const Common::Rect &head) {
	// The head box record's fill (floppy ds:1924-1925 f5 06, CD 18f3 f5 e4).
	const byte headFill = _world.dosFloppy() ? 0x06 : 0xe4;
	_surface.fillRect(head, headFill);
	_surface.frameRect(head, 0xf5);
	// talking_head_popup_anchor_table (ds:22b9): the head's point that lands on
	// the box origin; the fourth is the captain's (CD 7a82-7ac1).
	static const int16 kAnchors[4][2] = { { 0x48, 0x3d }, { 0x54, 0x1d }, { 0x38, 0x1a }, { 0x2f, 0x08 } };
	// A voice's head keeps its mouth; the captain speaks two of the lines.
	const bool voiced = _popupVoiced && _popupTroop == _troopId;
	// A period can capture the troop while its line is spoken: the head follows
	// the state at once (1f5b), and a Fremen's mouth does not go on it.
	const bool captured = popupShowsPrisoner();
	const bool mouth = voiced && (!captured || _popupHead == 3);
	const uint headIndex = captured ? 3 : mouth ? _popupHead : World::fremenHead(_troopId);
	const Common::Array<byte> *sheet = headSheet(headIndex);
	if (!sheet)
		return;
	// The head: the portrait drawn offscreen, the 59x59 square from its anchor.
	Sprite portrait(_system, *sheet);
	portrait.setPalette();
	Graphics::ManagedSurface off;
	off.create(320, 152, Graphics::PixelFormat::createFormatCLUT8());
	off.fillRect(Common::Rect(0, 0, 320, 152), headFill);
	// The set of the variant; the captain's head is his first (7a8e: bp = 0).
	const uint set = headIndex == 3 ? 0 : World::fremenExpression(_troopId);
	if (!portrait.drawAnimationFrame(set, 0, off.surfacePtr(), 0, 0) &&
			!portrait.drawAnimationFrame(0, 0, off.surfacePtr(), 0, 0))
		portrait.drawFrame(0, off.surfacePtr(), 0, 0);
	if (mouth)
		_popupFace.draw(*off.surfacePtr());
	// loc_09d94 subtracts the anchor: the portrait from the anchor point on shows in the box.
	const int ax = CLIP<int>(kAnchors[headIndex][0], 0, 320 - 59), ay = CLIP<int>(kAnchors[headIndex][1], 0, 152 - 59);
	_surface.blitFrom(off, Common::Rect(ax, ay, ax + 59, ay + 59), Common::Point(head.left + 1, head.top + 1));
	off.free();
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
}

void GameScreen::stepTroopPopupMap() {
	// The popup, its head's sheet and the panel stay as the last full draw
	// left them; only the figures move under them. _troopFrame is that draw.
	Common::Rect dirty = _map->redrawTroopIcons(_surface);
	_panel.drawHead(_surface); // Paul's head stands over the map's lower edge
	Common::Rect over[3];
	over[0] = _contactRect;
	over[1] = _map->densityRect();
	if (_troopEquipment)
		over[2] = _equipPlaceRect;
	for (uint i = 0; i < 3; ++i) {
		over[i].clip(Common::Rect(0, 0, 320, 152));
		if (!over[i].isEmpty())
			_surface.blitFrom(_troopFrame, over[i], Common::Point(over[i].left, over[i].top));
	}
	if (dirty.isEmpty())
		return;
	_system->copyRectToScreen(_surface.getBasePtr(dirty.left, dirty.top), _surface.pitch, dirty.left, dirty.top,
			dirty.width(), dirty.height());
	_system->updateScreen();
}

void GameScreen::drawTroop(bool stageForConditions) {
	// An ordinary DOS popup draw stages its troop's figures (floppy
	// 8918-891b). A successful floppy move closes it without staging again.
	if (_world.dos() && stageForConditions)
		stageTroopForConditions(_troopId);
	const Troop t = _world.troop(_troopId);
	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows];
	uint16 commands[Panel::kCommandRows];
	bool disabled[Panel::kCommandRows] = { false, false, false, false, false };
	uint count = 0;
	auto add = [&](RowAction action, int argument, const char *text, bool greyed = false, bool prefix = false) {
		const uint16 id = _panel.findCommand(text, prefix);
		if (count < Panel::kCommandRows && id != 0xffff) {
			actions[count] = action;
			arguments[count] = argument;
			commands[count] = id;
			disabled[count] = greyed;
			++count;
		}
	};
	const uint job = t.occupation & 0x0f;
	(void)job;
	if (_troopFromMap && _map) {
		// sub_A5E5: over a troop's popup the density popup is at (0x5c, 0x1e)
		// with the troop's marker (sub_8F62: its place, or its position on
		// the march) and its route (sub_AD0A: from its position through its
		// destinations).
		Common::Array<Common::Point> route;
		const byte *r = _state.vars + World::kTroopTable + (_troopId - 1) * World::kTroopSize;
		const Common::Point position((int16)READ_LE_UINT16(r + 6), (int16)READ_LE_UINT16(r + 8));
		Common::Point marker = position;
		if (!(r[3] & 0x40) && _world.troopPlace(_troopId) >= 0) {
			const Location l = _world.location((uint)_world.troopPlace(_troopId));
			marker = Common::Point((int16)l.longitude, l.latitude);
		}
		// Keep the contact panel clear of the troop marker, as in
		// sub_A5E5. When the troop is in the upper half, the panel moves down
		// and the density window moves up to (0x5c, 0x0e).
		int popupTop = 5;
		int densityTop = 0x1e;
		int troopX, troopY;
		// DOS: by the figure's top row when the contact opened (CD 79ee: at
		// or below row 0x4c the popup is at the top).
		if (_contactTop >= 0 ? _contactTop < 0x4c
				: _map->projectPosition((uint16)marker.x, (int16)marker.y, troopX, troopY) && troopY < 76) {
			popupTop = 0x50;
			densityTop = 0x0e;
		}
		_map->setDensityForTroop(0x5c, densityTop, marker);
		{
			route.push_back(position);
			if (_troopId == World::kProspectorTroop) {
				// The prospectors' line runs through the working queue (ds:4274),
				// which outside a pick holds the stored one.
				uint16 queue[3];
				uint count = 0;
				for (uint k = 0; k < 3; ++k) {
					queue[k] = _troopPicking ? _pickQueue[k] : _world.prospectorDestination(k);
					if (queue[k] && count == k)
						++count;
				}
				for (uint k = 0; k < count; ++k) {
					const int p = _world.placeIndex(queue[k]);
					if (p >= 0)
						route.push_back(Common::Point((int16)_world.location((uint)p).longitude, _world.location((uint)p).latitude));
				}
			} else if (_world.troopPlace(_troopId) >= 0) {
				const Location l = _world.location((uint)_world.troopPlace(_troopId));
				route.push_back(Common::Point((int16)l.longitude, l.latitude));
			}
		}
		_map->setRoute(route);
		// The density popup goes over the troop panel (sub_ACC0 draws the
		// panel, then sub_80B0 the popup), so the map is drawn without it.
		const bool overlay = _map->density(), occupation = _map->densityMode();
		_map->setDensity(false);
		syncMapPaul();
		_map->draw(_surface, _panel, _sentences, _state.b(GameState::kFremenTroops));
		_map->setDensity(overlay);
		_map->setDensityMode(occupation);
		// map_draw_troop_contact_popup (seg000:79ee): the panel at the top
		// (the troop's icon is below it), a 61x61 head box (frame
		// 0xf5) at +(4,3) and the line at +(0x49,3) in a 153x63 area, all on
		// the popup fill 0xfb.
		// DOS: the popup is ds:1912 (5 to 232, 67 rows) with a frame in 0xf5.
		const bool dos = !_world.amiga() && !_world.segaCd();
		const Common::Rect panel(dos ? 5 : 6, popupTop, dos ? 232 : 6 + 0x49 + 153 + 4, popupTop + 0x43);
		_contactRect = panel;
		_surface.fillRect(panel, 0xfb);
		if (dos)
			_surface.frameRect(panel, 0xf5);
		_popupBox = Common::Rect(panel.left + 4, panel.top + 3, panel.left + 4 + 0x3d, panel.top + 3 + 0x3d);
		drawTroopHead(_popupBox);
		if (_troopEquipment) {
			if (dos) {
				drawContactLine(panel.left + 0x49, panel.top + 3, 63);
				drawEquipmentBoxes(panel);
			} else {
				drawEquipmentPanel(Common::Rect(panel.left + 0x49, panel.top + 3, panel.left + 0x49 + 153, panel.top + 3 + 63));
			}
			RowAction a[1] = { kRowEquipDone };
			int g[1] = { 0 };
			uint16 c[1] = { _panel.findCommand("Done", true) }; // "  Done" on the CD, "Done" on the floppy
			setRows(a, g, c, c[0] != 0xffff ? 1 : 0);
			_panel.setLeftPanel(Panel::kLeftGlobe);
			const bool noExits[4] = { false, false, false, false };
			_panel.draw(_surface, noExits, -1, -1, day());
			if (_map)
				_map->drawPanelExtras(_surface, _panel);
			_troopFrame.copyFrom(*_surface.surfacePtr());
			// MODIFY EQUIPMENT pushes a menu, which folds in (floppy cd61, CD d323).
			if (panelRowsChanged())
				requestPanelFold();
			_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
			presentPanel(kPanelTroop);
			startPreparedVoice(); // the report's line is spoken too (7c37)
			return;
		}
		if (dos) {
			drawContactLine(panel.left + 0x49, panel.top + 3, overlay ? 0x19 : 63);
			// Floppy 8951: every popup line with that event draws the kit.
			if (!overlay && !_troopLine.empty() && _troopLine == _troopKitLine)
				drawTroopKit(panel);
		} else {
			Common::Array<Common::String> lines;
			_panel.wrapText(_troopLine, 153 - 8, false, lines);
			const int lineHeight = 10;
			// sub_ACC0: while a move is picked the text area is 0x19 high (two lines).
			const uint maxLines = overlay ? 2 : 6;
			const int area = overlay ? 0x19 : 63;
			int y = panel.top + 3 + (area - (int)MIN<uint>(lines.size(), maxLines) * lineHeight) / 2;
			const int textX = panel.left + 0x49 + 4;
			const int textWidth = 153 - 8;
			for (uint i = 0; i < lines.size() && i < maxLines; ++i, y += lineHeight) {
				Common::Array<Common::String> words;
				Common::String word;
				for (uint k = 0; k <= lines[i].size(); ++k) {
					if (k == lines[i].size() || lines[i][k] == ' ') {
						if (!word.empty())
							words.push_back(word);
						word.clear();
					} else {
						word += lines[i][k];
					}
				}
				int used = 0;
				for (uint k = 0; k < words.size(); ++k)
					used += _panel.textWidth(words[k].c_str(), false);
				const int gaps = (int)words.size() - 1;
				const int space = i + 1 < MIN<uint>(lines.size(), maxLines) && gaps > 0
						? MAX(3, (textWidth - used) / gaps) : _panel.textWidth(" ", false) + 1;
				int x = textX;
				for (uint k = 0; k < words.size(); ++k) {
					_panel.drawText(_surface, words[k].c_str(), x, y, Panel::kDarkColour, false);
					x += _panel.textWidth(words[k].c_str(), false) + space;
				}
			}
		}
		if (overlay)
			_map->drawDensityOverlay(_surface, _panel);

		// menu_map_troop_dialog: the contact verbs (greyed when they cannot apply).
		if (_troopPicking) {
			if (_troopId == World::kProspectorTroop) {
				// menu_map_move_prospectors (sub_AC8D): ADD A DESTINATION is
				// greyed unless the working queue holds one or two places.
				add(kRowPickAdd, 0, "ADD A DESTINATION", _pickCount < 1 || _pickCount > 2);
				add(kRowPickNew, 0, "GIVE NEW DESTINATIONS");
				add(kRowPickDone, 0, "Done", false, true);
				add(kRowPickCancel, 0, "Cancel", false, true);
			} else {
				add(kRowPickCancel, 0, "Cancel", false, true); // menu_multiple_cancel
			}
		} else if (_troopScene) {
			// The prospector's lesson (menu_prospector_troop_after_specializing_in_spice): " Continue...".
			add(kRowContinue, 0, " Continue...");
		} else if (!_troopChoosing && _contactMenu != kContactFull) {
			// The two short menus (floppy ds:2788 and 27b0, CD ds:2122 and
			// 214a). CHANGE DESTINATION is MOVE TROOP's own handler (8064).
			if (_contactMenu == kContactMarching)
				add(kRowMoveTroop, 0, "CHANGE DESTINATION");
			add(kRowNextTroop, 0, "NEXT TROOP");
			if (_contactMenu == kContactMarching)
				add(kRowContactCancel, 0, "Cancel", false, true);
			else
				add(kRowFarDone, 0, "NO MORE ORDERS");
		} else if (!_troopChoosing) {
			add(kRowAskMore, 0, "ASK FOR MORE INFORMATION");
			// The contact menu's greys (CD 7847-78bb on ds:210c, floppy
			// 856d-85e1 on ds:2772): the occupation, equipment and move rows
			// start greyed. An ill troop (speech 0x400) keeps all three. Else
			// the occupation opens unless the troop prospects (job 1); a
			// waiting troop (job 2) gets SELECT TROOP OCCUPATION and nothing
			// more; MOVE TROOP opens from phase 5; MODIFY EQUIPMENT from
			// phase 4, not while repairing (bitfield_10 bit 9), at a place
			// held (status bit 3) or not a fortress (type < 0x28), and with
			// something free there (7f27) or carried (byte 0x19).
			const byte *r = _state.vars + World::kTroopTable + (_troopId - 1) * World::kTroopSize;
			const bool ill = (READ_LE_UINT16(r + 0x12) & 0x400) != 0;
			const bool waiting = !ill && job == Troop::kWaitingForOrders;
			const byte phase = _state.b(GameState::kPhase);
			bool equipment = false;
			const int place = _world.troopPlace(_troopId);
			if (!ill && !waiting && phase >= 4 && !(READ_LE_UINT16(r + 0x10) & 0x200) && place >= 0) {
				const Location l = _world.location((uint)place);
				if ((l.status & 8) || l.type < Location::kFortressMin) {
					byte free[7];
					_world.placeFreeEquipment((uint)place, free);
					byte any = r[0x19];
					for (uint k = 0; k < 7; ++k)
						any |= free[k];
					equipment = any != 0;
				}
			}
			add(kRowTroopOccupation, 0, waiting ? "SELECT TROOP OCCUPATION" : "CHANGE TROOP OCCUPATION",
					ill || job == Troop::kProspecting);
			add(kRowEquipment, 0, "MODIFY EQUIPMENT", !equipment);
			add(kRowMoveTroop, 0, "MOVE TROOP", ill || waiting || phase < 5);
			// The fifth row (CD 782d, floppy 8553): CUT CONTACT on a map visit,
			// NO MORE ORDERS when the room's GIVE ORDERS TO TROOP opened the
			// map (map_view_reentry_count, CD ds:46f3, bumped at 5a06); it
			// then returns to the room (8763).
			add(kRowTroopDone, 0, _troopFromRoom ? "NO MORE ORDERS" : "CUT CONTACT");
		}
	} else {
		composeView();
	}
	if (_troopChoosing) {
		if (job == Troop::kWaitingForOrders) {
			// seg000:6a71-6a87: a waiting troop first takes a speciality;
			// ecology is greyed until Kynes has been met.
			add(kRowSetOccupation, Troop::kSpiceMining, "SPECIALIZE IN SPICE");
			add(kRowSetOccupation, Troop::kMilitaryTraining, "SPECIALIZE IN ARMY");
			// ECOLOGY needs bitfield_Paul_events bit 5, Kynes met (seg000:69b3).
			add(kRowSetOccupation, Troop::kIrrigation, "SPECIALIZE IN ECOLOGY", !(_state.b(World::kPaulEvents) & 0x20));
		} else {
			// The class menus (seg000:69b3, floppy 774d): GO & SEARCH FOR
			// EQUIPMENT heads all three and is greyed below phase 0x10
			// (69f6-6a02); SPECIALIZE IN ECOLOGY (entry 0x77) is greyed until
			// Kynes has been met, ds:0a bit 5 (6a07-6a23).
			const bool noSearch = _state.b(GameState::kPhase) < 0x10;
			const bool noEcology = !(_state.b(World::kPaulEvents) & 0x20);
			switch (job & 0x0c) {
			case 0:
				// menu_map_troop_change_troop_occupation_for_spice_troop
				// (ds:216e, floppy 27d4): the search (776d), army, ecology.
				add(kRowSearchEquipment, 0, "GO & SEARCH FOR EQUIPMENT", noSearch);
				add(kRowSetOccupation, Troop::kMilitaryTraining, "SPECIALIZE IN ARMY");
				add(kRowSetOccupation, Troop::kIrrigation, "SPECIALIZE IN ECOLOGY", noEcology);
				break;
			case 4: {
				// menu ds:2182 (floppy 27e8) for an army troop; on espionage
				// the troop can attack instead (ds:219a).
				if (job == Troop::kEspionage) {
					// DOS: ATTACK is the ordinary job order with job 6 for
					// this troop alone (floppy 77c9, CD 6a2f: (occupation &
					// 0x0c) | 2, then 7823 / 6a89): the chief answers and may
					// refuse, and the popup stays. Not the Amiga's or the
					// Sega CD's, whose row orders the place to attack.
					if (_world.dos())
						add(kRowSetOccupation, (job & 0x0c) | 2, "ATTACK");
					else
						add(kRowAttack, 0, "ATTACK");
					break;
				}
				const int here = _world.troopPlace(_troopId);
				uint dist = 0xffff;
				if (here >= 0)
					_world.nearestHiddenHarkonnen((uint)here, dist);
				add(kRowSearchEquipment, 0, "GO & SEARCH FOR EQUIPMENT", noSearch); // 7734
				add(kRowEspionage, 0, "ESPIONAGE", dist >= 0x1e); // ds:e2 < 0x1e (69db)
				add(kRowSetOccupation, Troop::kSpiceMining, "SPECIALIZE IN SPICE");
				add(kRowSetOccupation, Troop::kIrrigation, "SPECIALIZE IN ECOLOGY", noEcology);
				break;
			}
			default:
				// menu_map_troop_change_troop_occupation_for_ecology_troop
				// (ds:21a6, floppy 280c): the search (775c), ASSEMBLY
				// WIND-TRAP (job | 1, seg000:6a2b), or another speciality.
				add(kRowSearchEquipment, 0, "GO & SEARCH FOR EQUIPMENT", noSearch);
				add(kRowSetOccupation, (job & 0x0c) | 1, "ASSEMBLY WIND-TRAP");
				add(kRowSetOccupation, Troop::kSpiceMining, "SPECIALIZE IN SPICE");
				add(kRowSetOccupation, Troop::kMilitaryTraining, "SPECIALIZE IN ARMY");
				break;
			}
		}
		add(kRowTroopDone, 0, "Cancel", false, true);
	} else if (!_troopFromMap) {
		add(kRowTroopOccupation, 0, "CHANGE TROOP OCCUPATION");
		add(kRowTroopDone, 0, "NO MORE ORDERS");
	}
	setRows(actions, arguments, commands, count);
	Common::String rowsLine = Common::String::format("Troop rows (troop %u):", _troopId);
	for (uint i = 0; i < count; ++i) {
		_panel.setRowDisabled(i, disabled[i]);
		const char *text = _panel.commandText(i);
		rowsLine += Common::String::format(" [%s%s]", text ? text : "?", disabled[i] ? " greyed" : "");
	}
	if (rowsLine != _lastTroopRows) {
		_lastTroopRows = rowsLine;
		_log.line(rowsLine);
	}
	_panel.setLeftPanel(_troopFromMap ? Panel::kLeftGlobe : Panel::kLeftBook);
	const bool exits[4] = { false, false, false, false };
	// The DOS popup over the map lies over the head at the top of the panel
	// too: keep what the popup drew there.
	Graphics::ManagedSurface popup;
	const bool overPanel = _troopFromMap && _world.dos() && !_contactRect.isEmpty();
	if (overPanel) {
		popup.create(_contactRect.width(), _contactRect.height(), _surface.format);
		popup.blitFrom(_surface, _contactRect, Common::Point(0, 0));
	}
	_panel.draw(_surface, exits, -1, -1, day());
	if (_troopFromMap && _map)
		_map->drawPanelExtras(_surface, _panel);
	if (overPanel)
		_surface.blitFrom(popup, Common::Point(_contactRect.left, _contactRect.top));
	debugOverlay(*_surface.surfacePtr());
	_troopFrame.copyFrom(*_surface.surfacePtr());
	// A menu pushed over the room's, the talk's or the troop's (floppy
	// cd61, CD d323).
	if (panelRowsChanged())
		requestPanelFold();
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	presentPanel(kPanelTroop);
	startPreparedVoice();
}
void GameScreen::talkThrough(uint character) {
	startConversation(character);
	uint guard = 0;
	while (talking() && guard++ < 40)
		advanceConversation();
	if (inConversation())
		endConversation();
}

void GameScreen::dumpGameplay() {
	// The walkthrough's first steps: the Duke, then Jessica (who names
	// Carthag-Tuek), then Gurney there. The tour arrives from a sietch, so it
	// flies home first: the palace room numbers mean other rooms elsewhere.
	travelTo(0);
	showRoom(kPalaceFirstRoom);
	talkThrough(0);
	showRoom(4);
	talkThrough(1);
	_log.line(Common::String::format("Dump: phase %#x after Leto and Jessica", _state.b(GameState::kPhase)));
	travelTo(12);
	showRoom(2);
	talkThrough(4);
	_log.line(Common::String::format("Dump: phase %#x after Gurney", _state.b(GameState::kPhase)));
	travelTo(12);
	showRoom(2); // the Fremen of troop 1 stand in the first cave
	Common::Array<byte> people;
	_world.peopleInRoom(people);
	_log.line(Common::String::format("Dump: %u person(s) in the cave", people.size()));
	startConversation(World::kFremen);
	while (inConversation() && !_talkEnded)
		advanceConversation();
	// WORK FOR ME: the check, the Fremen's answer, the troop follows.
	workForMe();
	dumpScreen(_system, "troop-recruit");
	while (talking() || _talkRecruit)
		advanceConversation();
	if (inConversation())
		endConversation();
	showRoom(2); // now the chief
	dumpScreen(_system, "sietch-chief");
	const uint id = _world.localTroop(true);
	if (id) {
		startConversation(World::kFremenChief);
		dumpScreen(_system, "chief-talk");
		endConversation();
		openMap(MapScreen::kFlat, false);
		openTroop(id, true); // "troop": the contact popup
		_troopChoosing = true;
		drawTroop();
		dumpScreen(_system, "troop-occupations"); // SPECIALIZE IN ...
		_world.setTroopOccupation(id, Troop::kSpiceMining);
		_troopChoosing = false;
		stageTroopForConditions(id);
		_conversation->start(World::kFremenChief, 2, 0x80, true);
		nextTroopLine();
		drawTroop();
		dumpScreen(_system, "troop-ordered");
		leaveMap();
	}
	passTime(World::kSlotsPerDay); // a day of mining
	if (id) {
		openMap(MapScreen::kFlat, false);
		openTroop(id, true);
		dumpScreen(_system, "troop-after-a-day");
		leaveMap();
	}
	openMap(MapScreen::kFlat, false);
	_map->setDensity(true);
	drawMapScreen();
	dumpScreen(_system, "map-density");
	openMap(MapScreen::kGlobe, false);
	_map->setResults(100);
	drawMapScreen();
	dumpScreen(_system, "results");
	_map->setResults(0);
	leaveMap();
	// Evening at the palace balcony: the sky follows the clock.
	travelTo(0);
	passTime((World::kSlotsPerDay + 11 - _world.timeSlot()) % World::kSlotsPerDay);
	showRoom(5);
	dumpScreen(_system, "evening-balcony");
}
// ---- The game menu: saving, loading, options -----------------------------------

void GameScreen::openMenu(Menu menu) {
	// Floppy CS:b171/b183 push DS:26e4/26f4 over the current screen.
	// Mirror DS:2728 uses those same handlers; CS:cd2b pops back to it.
	if (_mode != kMirror && (_mode != kMap || !_map || _map->mode() != MapScreen::kGlobe)) {
		openMap(MapScreen::kGlobe, false);
		if (_mode != kMap)
			return;
	}
	_menu = menu;
	_menuStatus = 0xffff;
	if (menu == kMenuSave || menu == kMenuLoad)
		ensureSaves();
	static const char *const kNames[] = { "menu-globe", "menu-save", "menu-load", "menu-options", "menu-quit", "menu-music-order" };
	const char *name = _mode == kMirror && menu == kMenuNone ? "menu-mirror" : kNames[menu];
	_log.line(Common::String::format("Menu: %s", name));
	if (_mode == kMirror)
		drawMirror();
	else
		drawMapScreen();
	dumpScreen(_system, name);
}

void GameScreen::setSaveMenuRows() {
	// Floppy DS:26e4/26f4: two manual logs for Save, four entries for Load.
	static const char *const kSlots[SaveGame::kSlots] = {
		"Log 1:", "Log 2:", "LAST ENTERING INTO A PLACE", "LAST ENTERING NEW SIETCH"
	};
	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows];
	uint16 commands[Panel::kCommandRows];
	int times[SaveGame::kSlots];
	const uint slotCount = _menu == kMenuSave ? 2 : SaveGame::kSlots;
	for (uint slot = 0; slot < slotCount; ++slot) {
		actions[slot] = _menu == kMenuSave ? kRowSaveSlot : kRowLoadSlot;
		arguments[slot] = slot;
		commands[slot] = _panel.findCommand(kSlots[slot], true);
		times[slot] = _saves ? _saves->slotTime(slot) : -1;
		if (!_world.amiga() && _menu == kMenuSave && times[slot] >= 0)
			commands[slot] |= Panel::kCommandHighlight;
	}
	actions[slotCount] = kRowMenuBack;
	arguments[slotCount] = 0;
	commands[slotCount] = _panel.findCommand("Cancel", true);
	setRows(actions, arguments, commands, slotCount + 1);
	for (uint slot = 0; slot < 2; ++slot)
		_panel.setRowText(slot, slotLabel(slot, times[slot], _panel.commandString(commands[slot] & ~Panel::kCommandHighlight)));
	if (_menu == kMenuLoad)
		for (uint slot = 0; slot < slotCount; ++slot)
			_panel.setRowDisabled(slot, times[slot] < 0); // CS:b1f4: missing logs have flag 0x4000.
	if (_menu == kMenuSave && _menuStatus != 0xffff)
		// CS:b251-b259 draws the status in row CX=4; Cancel stays in row 2.
		_panel.setRowText(4, _panel.commandString(_menuStatus));
}

bool GameScreen::ensureSaves() {
	if (_saves)
		return true;
	if (!loadDialogue())
		return false;
	_saves = new SaveGame(_world, *_dialogue, _resources, _log);
	return true;
}

Common::String GameScreen::slotLabel(uint slot, int time, Common::String label) const {
	if (_world.amiga()) {
		if (time < 0)
			return Common::String::format("Log %u: (empty)", slot + 1);
		const uint hour = (uint)time % 24;
		return Common::String::format("Log %u: DAY %2u / %2u.00 %s", slot + 1, (uint)time / 24,
				hour % 12 ? hour % 12 : 12, hour < 12 ? "a.m." : "p.m.");
	}

	// Floppy b1b2..b1ef, CD b2cd..b30e: patch the second number in the
	// localized command and copy the ten characters for this clock period.
	if (time < 0)
		return label;
	uint end = 0;
	for (uint number = 0; number < 2; ++number) {
		while (end < label.size() && !Common::isDigit(label[end]))
			++end;
		while (end < label.size() && Common::isDigit(label[end]))
			++end;
	}
	const Common::String times = _panel.commandString(_panel.findCommand("4.30 a.m.", true));
	const uint start = (time & 15) * 10;
	if (end >= 3 && end + 13 <= label.size() && start + 10 <= times.size()) {
		const uint day = MIN<uint>(((uint16)(time + 3) >> 4) + 1, 999);
		label.replace(end - 3, 3, Common::String::format("%3u", day));
		label.replace(end + 3, 10, times.substr(start, 10));
	}
	return label;
}

bool GameScreen::saveSlot(uint slot) {
	if (!ensureSaves() || slot >= SaveGame::kSlots)
		return false;
	const SaveGame::Desert desert = { _walkLng, _walkLat, _walkFine };
	const bool ok = _saves->save(slot, _desert ? &desert : nullptr);
	_menu = kMenuSave;
	_menuStatus = _panel.findCommand(ok ? "SAVE SUCCESSFUL" : "*** SAVE ERROR", true);
	if (_mode == kMap)
		drawMapScreen();
	else if (_mode == kMirror)
		drawMirror();
	dumpScreen(_system, ok ? "menu-saved" : "menu-save-error");
	if (ok && (_mode == kMap || _mode == kMirror)) {
		// CS:b25c-b268 waits 0x12c timer ticks, then pops only on success.
		if (!isFastCapture())
			_system->delayMillis(1500);
		openMenu(kMenuNone);
	}
	return ok;
}

void GameScreen::completeCdJournal() {
	// The CD marks a line said as it records it, so in a save of the original
	// (or of this engine) every said line that the book records is already in
	// the journal, and nothing is added. An engine save from before the journal
	// was saved has none (cursor 0xaa), or only what an original save it came
	// from had: add the lines its said flags name. The old book also showed
	// every true encyclopedia paragraph, so with no journal at all those come
	// first, as they did there.
	const bool none = _state.notebook.empty();
	const uint saved = _state.notebook.size();
	for (uint n = 0; n < Dialogue::kCharacters; ++n) {
		const uint c = (n + 16) % Dialogue::kCharacters;
		for (uint list = 0; list < Dialogue::kListsPerCharacter; ++list) {
			Dialogue::Entry entry;
			for (uint offset = _dialogue->listOffset(c, list); _dialogue->entryAt(offset, entry); offset += 4) {
				const uint16 word = (uint16)((c << 11) | (entry.offset / 4));
				if (!(entry.flags2 & 0x0c) ||
						Common::find(_state.notebook.begin(), _state.notebook.end(), word) != _state.notebook.end())
					continue;
				if (entry.said() || (none && c == 16 && list == 7 && _conditions->evaluate(entry.condition, _state)))
					_state.notebook.push_back(word);
			}
		}
	}
	_state.setW(0x11bd, (uint16)(0xaa + 2 * _state.notebook.size()));
	if (_state.notebook.size() != saved)
		_log.line(Common::String::format("Saves: %u line(s) of an older save added to the CD journal",
				_state.notebook.size() - saved));
}

void GameScreen::autoSave(uint slot) {
	// The DOS logs only. The speedrun bot keeps its own checkpoints in slot 2.
	if (!_world.dos() || ConfMan.hasKey("dune_speedrun") || !ensureSaves())
		return;
	const SaveGame::Desert desert = { _walkLng, _walkLat, _walkFine };
	_saves->save(slot, _desert ? &desert : nullptr);
}

bool GameScreen::loadSlot(uint slot) {
	if (!ensureSaves() || slot >= SaveGame::kSlots)
		return false;
	// CS:b2aa/b2da preserves DS:00fb: a globe load stays on the globe;
	// the room/mirror branch (CS:b2f5) rebuilds the room.
	const bool fromGlobe = _menu == kMenuLoad && _mode == kMap && _map && _map->mode() == MapScreen::kGlobe;
	const byte screenByte = _state.b(0xfb);
	stopVoice("load");
	_placeNumber = 0;
	if (!_saves->load(slot)) {
		_menuStatus = _panel.findCommand("*** SAVE ERROR", true);
		if (_mode == kMap)
			drawMapScreen();
		else if (_mode == kMirror)
			drawMirror();
		return false;
	}
	_endingWaits = false;
	_commSender = 0;
	if (_world.dos())
		_state.setB(0xfb, screenByte); // floppy b2aa and b2db
	// An empty native journal is valid, so only reconstruct an older engine
	// save when the user explicitly enables the recovery option.
	const bool recoverLegacy = _resources.dosFloppy() && _state.notebook.empty() &&
			ConfMan.hasKey("dune_recover_legacy_journal") && ConfMan.getBool("dune_recover_legacy_journal");
	if (recoverLegacy)
		_log.line("Saves: recovering an empty floppy journal from said flags");
	// Other editions retain their existing reconstruction until their formats
	// are compared. Recovery is an approximation, not the original chronology.
	if (_resources.dosCd()) {
		completeCdJournal();
	} else if (!_resources.dosFloppy() || recoverLegacy) {
		_state.notebook.clear();
		if (recoverLegacy) {
			const uint opening = _dialogue->listOffset(16, 7);
			for (uint n = 0; n < 2; ++n) {
				Dialogue::Entry entry;
				if (_dialogue->entryAt(opening + n * 4, entry) && entry.said() && (entry.flags2 & 0x1c))
					_state.notebook.push_back((uint16)((16 << 11) | (entry.offset / 4)));
			}
		}
		for (uint c = 0; c < Dialogue::kCharacters; ++c)
			for (uint list = 0; list < Dialogue::kListsPerCharacter; ++list) {
				uint offset = _dialogue->listOffset(c, list);
				Dialogue::Entry entry;
				while (_dialogue->entryAt(offset, entry)) {
					const uint16 word = (uint16)((c << 11) | (entry.offset / 4));
					if (entry.said() && (recoverLegacy ? (entry.flags2 & 0x1c) : ((entry.flags2 >> 2) & 0x0f)) &&
							(!recoverLegacy || Common::find(_state.notebook.begin(), _state.notebook.end(), word) == _state.notebook.end()))
						_state.notebook.push_back(word);
					offset += 4;
				}
			}
		if (recoverLegacy)
			_state.setW(0x11ca, (uint16)(0xaf + 2 * _state.notebook.size()));
	}
	if (_conversation)
		_conversation->stop();
	stopBookCredits();
	_battle = _state.b(0x2b) != 0; // Paul in a battle (ds:2b) is saved with the data segment
	// _viewSky stays: ds:423c (CD ds:46e0) is not part of a save. The first view
	// presented after a load is compared with the one seen before it, and a sky
	// dissolves in over an indoor view, or the reverse.
	_troopScene = 0; // a lesson over the old game's popup does not come along
	_roomRowSkip = 0; // a loaded game starts on the first page of room rows
	_keepRowSkip = _talkRowSkipKept = _talkFromRow = false;
	dropPortrait();
	_keepPortrait = false;
	_mode = kRoom;
	if (_world.dos())
		restoreSavedDesert();
	// A load from the globe goes back to the globe and presents no room (floppy
	// b2e0 jumps to the map at b99d): the room built here compares with nothing.
	const int seenSky = _viewSky;
	if (fromGlobe)
		_viewSky = -1;
	leaveMap();
	if (fromGlobe) {
		_viewSky = seenSky;
		// CD menu_callback_choice_globe_load_game (seg000:b3b0, loc_1B412;
		// floppy CS:B2E2-B2EC): SEE RESULTS opens by
		// itself, then the globe centres on Paul (ba9e), tilt within +-98.
		openMenu(kMenuNone);
		if (_mode == kMap && _map) {
			_map->setResults(100);
			_map->centreOnPlayer();
			drawMapScreen();
		}
	}
	return true;
}

void GameScreen::playCurrentMusic() {
	if (!_music)
		return;
	const Common::String name = _world.amiga() ? Common::String::format("M%u.HSQ", _amigaMusic) : "ARRAKIS.HSQ";
	Common::Array<byte> song;
	const bool playing = _resources.load(name, song) && _music->play(song);
	_log.line(Common::String::format("Music: %s %s", name.c_str(), playing ? "started" : "not started"));
	debugSetAudioStream(Common::String::format("music:%s %s", name.c_str(), playing ? "playing" : "not started"));
}

void GameScreen::toggleMusic() {
	_musicOn = !_musicOn;
	// The game menu and launcher checkbox describe the same setting. A
	// launcher-disabled song must become audible when MUSIC ON is chosen,
	// while ScummVM's global mute and volume still take precedence.
	ConfMan.setBool("dune_no_music", !_musicOn);
	if (g_engine)
		g_engine->syncSoundSettings();
	if (_music) {
		if (_musicOn) {
			playCurrentMusic();
		} else {
			_music->stop();
		}
	}
	_log.line(Common::String::format("Options: music %s", _musicOn ? "on" : "off"));
}

// ---- Conversations ----------------------------------------------------------

// The dialogue character numbers are the DIALOGUE.HSQ group order, identified
// from the lines themselves (0 Leto, 1 Jessica, 2 Thufir, 3 Duncan, 4 Gurney,
// 5 Stilgar, 6 Liet, 7 Chani, 8 Harah, 9 the Baron, 10 Feyd, 11 the Emperor,
// 12 a Harkonnen prisoner, 13 the smuggler, 14-15 Fremen, 16 messages). The
// sheet and the face of each are chosen in portraits.cpp.
bool GameScreen::loadDialogue() {
	if (_conversation)
		return true;
	_sentences = new SentenceBank(_resources, _log);
	_dialogue = new Dialogue();
	_conditions = new Conditions();
	const bool ok = _sentences->load() && _dialogue->load(_resources, _log) && _conditions->load(_resources, _log);
	if (!ok) {
		delete _sentences;
		delete _dialogue;
		delete _conditions;
		_sentences = nullptr;
		_dialogue = nullptr;
		_conditions = nullptr;
		return false;
	}
	_conversation = new Conversation(*_sentences, *_dialogue, *_conditions, _state, _log);
	if (ConfMan.hasKey("dune_rng_seed"))
		_voiceRandom.setSeed((uint32)ConfMan.getInt("dune_rng_seed"));
	_conversation->setVoiceRandom(&_voiceRandom);
	_conversation->setEventHandler(&GameScreen::storyEvent, this);
	return true;
}

void GameScreen::workForMe() {
	// seg000:95c1: the charisma check decides; the Fremen answer with their
	// topic-5 line, and a pass rallies the troop.
	// The DOS releases rally the troop behind the Fremen of this room (ds:42b2,
	// CD 4756).
	const uint troop = _world.dos() ? _world.troopForPerson(World::kFremen) : _world.localTroop(false);
	if (!troop)
		return;
	const bool resumeGreeting = _world.dos() && _conversation->endedRoomGreeting();
	_talkRecruitOk = _world.troopAgreesToFollow(troop);
	_state.setB(0x23, _talkRecruitOk ? 0 : 2); // pending_room_action: the check's outcome for the conditions
	_talkRecruit = troop;
	_log.line(Common::String::format("Troops: WORK FOR ME to troop %u: %s", troop, _talkRecruitOk ? "yes" : "no"));
	// Like the companion verbs, the DOS recruitment answer leaves the Fremen's
	// normal topic cursor where it was (floppy ds:4311, CD ds:47ba: CS:a07e-
	// a10f and seg000:95c1-9652 do not write it): the next click goes on with
	// it (in a held fortress the freed slaves then say "Me and my men are so
	// grateful to you for having freed us.").
	Conversation::Position interrupted;
	if (_world.dos() && _talkKind == kTalkNormal && !resumeGreeting && !_companionResume.valid)
		interrupted = _conversation->interruptedTopic();
	presentVerb(5);
	// Floppy CS:A0A8 presents the answer, A0B4 checks its gate, and A0DD
	// rallies the troop before returning to input. A10C installs the chief's
	// verbs while the same speaker and acceptance balloon remain visible (CD
	// 95eb, 95f7, 9620, 964f).
	_talkRecruit = 0;
	if (!_conversation->gateHeld()) {
		_log.line(Common::String::format("Troops: troop %u refused", troop));
		// A refusal only returns (floppy CS:a0b7, CD 95fa): the topic is where
		// it was.
		if (interrupted.valid)
			_companionResume = interrupted;
		return;
	}
	// The rally first (floppy CS:a0dd, CD 9620), then the room records (a0e0,
	// CD 9623), then the prospectors' bonus (a0e7-a0f1, CD 962a-9634); the
	// slot of the rallied troop comes last (a0f6-a106, CD 9639-9649).
	const bool rallied = _world.rallyTroop(troop);
	// Floppy CS:a0dd-a0e3, CD 9620-9626, build the room records again at once
	// (31a2 and 3337, CD 2efb and 3093): the new chief takes a slot, and the
	// room is on its first page of rows when this talk closes.
	if (_world.dos()) {
		_world.buildRoomTroops();
		_world.captainEnters();
	}
	// Floppy CS:a0e7-a0f1, CD seg000:962a-9634, Amiga 0d034-0d042: the
	// prospectors' motivation, and the one staged for the conditions
	// (ds:36), gain 0x18. A byte each, without a limit. The Sega CD is not
	// checked, so it is left out.
	if (rallied && troop == World::kProspectorTroop && !_world.segaCd()) {
		byte &motivation = _state.vars[World::kTroopTable + (troop - 1) * World::kTroopSize + 0x15];
		motivation = (byte)(motivation + 0x18);
		_state.setB(0x36, (byte)(_state.b(0x36) + 0x18));
		_log.line(Common::String::format("Troops: the prospectors' motivation is now %#x", motivation));
	}
	_talkRowSkipKept = false;
	if (interrupted.valid)
		_companionResume = interrupted;
	if (resumeGreeting) {
		// Resume the Fremen's normal topic after the recruitment answer;
		// the menu already addresses the chief of the newly rallied troop.
		_companionResume = Conversation::Position();
		_companionResume.character = World::kFremen;
		_companionResume.valid = true;
	}
	for (uint who = World::kFremenChief; who < World::kFremenChief + 8; ++who) {
		if (_world.troopForPerson(who) != troop)
			continue;
		_talkWho = who; // menu identity; keep the current portrait and answer
		updateRoomVars();
		_talkOverpower = overpowerVerb(); // floppy CS:a10c, CD 964f, build the verbs again
		drawTalk();
		break;
	}
}

void GameScreen::companionVerb() {
	// COME WITH ME / STAY HERE (seg000:95e2, 9533): the speaker's topic
	// 5 or 6 line, then the travelling bit (ds:10).
	const uint16 bit = (uint16)(1 << _talkWho);
	// Both DOS releases and the Amiga act on the verb the menu was built with
	// and go on with the topic afterwards (CD 90f7-910e); the verb leaves the
	// speaker's topic where it was (floppy ds:4311, CD ds:47ba: seg000:9533-
	// 956c and 95e2-961a do not write it). The Sega CD keeps the engine's
	// earlier rule.
	const bool menuVerb = _world.floppy() || _world.dos();
	const bool with = menuVerb ? _talkCompanionWasFollowing : (_state.w(GameState::kPersonsWith) & bit) != 0;
	if (menuVerb && _talkKind == kTalkNormal && !_companionResume.valid)
		_companionResume = _conversation->interruptedTopic();
	presentVerb(with ? 6 : 5);
	if (menuVerb)
		_state.setB(0x1b, (byte)(_state.b(0x1b) + 1));
	// The move happens unless the answer carried the refusal (event 2).
	if (_conversation->gateHeld()) {
		if (with) {
			_world.setTravelling(_talkWho, false);
			_world.settleCharacter(_talkWho);
			if (_desert) // the record keeps the desert position (ds:4, ds:6)
				_world.settleCharacterInDesert(_talkWho, _walkLng, _walkLat, _walkFine);
			_world.removeCompanion(_talkWho);
			_world.chaniStaysHere(_talkWho); // CD 9548, floppy a00c: the epidemic's cure
		} else {
			_world.setTravelling(_talkWho, true);
			// Floppy A0C5 (CD 9608) marks the traveller now; the close of the
			// talk seats them (floppy A278/A2CB, CD 97cf/9825).
			if (_world.dos() && _talkKind == kTalkNormal) {
				_seatCompanionOnClose = true;
				return;
			}
			// seg000:9673: two at most; a third sends the first home (9556).
			const int home = joinCompanion(_talkWho);
			if (home >= 0 && (uint)home < 16) {
				_world.setTravelling((uint)home, false);
				_world.settleCharacter((uint)home);
				_log.line(Common::String::format("Talk: character %d goes home", home));
			}
		}
	} else {
		_log.line(Common::String::format("Talk: character %u refuses", _talkWho));
	}
}

void GameScreen::answerQuestion(byte choice) {
	// seg000:241a/2432/2453: the choice (ds:9f), then the dialogue goes on
	// (loc_19472). Action 4 is the ACCEPT / REFUSE question of any speaker
	// (Stilgar's final attack, the Water of Life); only Duncan's is the
	// spice bargaining with its offer ladder.
	if (_conversation->bargainParty() == 0 && _talkWho == 3) {
		_world.bargainChoice(choice);
	} else if (_talkWho == World::kSmuggler) {
		_world.smugglerChoice(choice); // 241a / 2432 / 2453 with speaker 13
	} else {
		_state.setB(World::kChoice, choice);
		_state.setB(World::kArguing, (byte)(_state.b(World::kArguing) + 1));
	}
	_log.line(Common::String::format("Talk: choice %d", choice));
	_talkBargain = false;
	_talkEnded = false;
	_conversation->resume();
	advanceConversation();
}

void GameScreen::startConversation(uint character) {
	if (!loadDialogue()) {
		showStatus("Dune: dialogue data missing");
		return;
	}
	if (character == 2 && _state.b(0xc2) == 4 && _world.finalAttackReady()) {
		// seg000:9f40 -> 1243: any line of Thufir at stage 4 with 10 000 men
		// and atomics round the palace moves the final attack to stage 5.
		_state.setB(0xc2, 5);
		_log.line("Story: enough men round the palace, final attack stage 5");
	}
	if (character == World::kCaptain && _world.dos()) {
		// TALK TO the captain stages his troop (ds:42c4) first (floppy
		// 9e18-9e1c, CD 932e-9332), then names the fort he will give away.
		Common::Array<uint> chiefs;
		uint fremen = 0, captain = 0;
		_world.roomTroops(chiefs, fremen, captain);
		if (captain)
			stageTroopForConditions(captain);
	}
	if (character == World::kCaptain)
		_world.prepareCaptain();
	if (character >= World::kFremenChief)
		_world.curedTroopMet(_world.troopForPerson(character)); // CD 93a2 -> 1ebe
	stageIllnessNames(character);
	// The captain's fort was named for his sentence; the place Paul stands in
	// is named again when the talk closes.
	if (character == World::kCaptain && _world.dos())
		_illnessNamesStaged = true;
	openTalk(character);
	_conversation->start(MIN<uint>(character, World::kFremenChief));
	advanceConversation();
}

bool GameScreen::stagesScannedFigures(uint character) const {
	// The DOS scans (floppy a1a5-a1b0 and a215-a220, CD seg000:96f1-96fc and
	// 9761-976c) stage a troop's figures for the Fremen only, character
	// 0x0e. A chief's lines are tested and spoken there with the figures
	// staged last. The Amiga and the Sega CD keep staging every speaker's.
	return !_world.dos() || MIN<uint>(character, World::kFremenChief) != World::kFremenChief;
}

void GameScreen::openTalk(uint character, bool stageFigures) {
	stopVoice("another talk");
	_lineHasVoice = false;
	_lastVoiceValid = false;
	_seatCompanionOnClose = false;
	_companionResume.valid = false;
	delete _talkSheet;
	_talkSheet = nullptr;
	dropPortrait(); // the new talk's picture
	forgetVoiceFace();
	_talkZoomed = false;
	// A Fremen's head is FRM1-3 by its troop (seg000:913b).
	const uint troop = _visionDream && _dreamTroop ? _dreamTroop : _world.troopForPerson(character);
	const byte phase = _state.b(GameState::kPhase);
	// The DOS programs' face and its variant (ds:4327); the Amiga keeps the
	// troop's head with its own set and nothing else.
	const char *sheetName = portraitSheet(character, troop, _world.dos() ? phase : 0);
	_talkVariant = _world.dos() ? portraitVariant(character,
			_world.location(_world.currentLocation()).firstName, troop, phase) :
			troop ? World::fremenExpression(troop) + 1 : 0;
	if (troop && (stageFigures || _visionDream))
		stageTroopForConditions(troop); // the Fremen's lines read their troop's figures
	Common::Array<byte> sheet;
	if (sheetName && _resources.load(sheetName, sheet))
		_talkSheet = new Sprite(_system, sheet);
	else
		_log.line(Common::String::format("Conversation: no portrait sheet for character %u", character));
	if (_mode != kTalk)
		_talkOpening = true;
	_mode = kTalk;
	syncScreenByte();
	_talkWho = character;
	_talkFace.frame = 0; // until a line is spoken
	_talkCompanionWasFollowing = character < 16 && (_state.w(GameState::kPersonsWith) & (1 << character));
	_talkOverpower = overpowerVerb(); // the verbs are chosen once, when the menu is built (floppy CS:9ee7, CD 9409)
	// Only a talk opened from a room row can return to its page of rows; a
	// click on someone in the view, a greeting or a scene's line never does.
	_talkRowSkipKept = _talkFromRow && _world.dos();
	_talkFromRow = false;
	_talkRowSkip = _roomRowSkip;
	_talkRowPlace = _world.currentLocation();
	_talkRowRoom = _world.room();
	_talkEnded = false;
	_talkRecruit = 0;
	_talkLines.clear();
	_talkLine = 0;
	_talkBargain = false;
	_talkKind = kTalkNormal;
	// The floppy forgets its zoom as the talk menu closes (a308 clears ds:42fb
	// bit 7). Only a talk reads _talkZoom and each begins here, so forgetting
	// it now does the same, however the last one was left.
	_talkZoom = Common::Point(-1, -1);
	_insetPlace = -1;
	debugSetScene(Common::String::format("talk/%u", character));
}
void GameScreen::applyStory() {
	if (_pendingPhase) {
		const byte phase = _pendingPhase;
		_pendingPhase = 0;
		setGamePhase(phase);
	}
	if (_pendingTriggers) {
		_pendingTriggers = false;
		runPhaseTriggers();
	}
	if (const byte phase = _world.takeRequestedPhase())
		setGamePhase(phase);
	_state.notebookSlot = -1; // the triggers of the last line have run
}

void GameScreen::advanceConversation() {
	if (_mode != kTalk || !_conversation || _talkBargain)
		return; // with the bargaining menu up only its answer goes on (answerQuestion)
	if (_pendingWakeUp) {
		updateVoice();
		if (!_voiceActive || isFastCapture())
			waterOfLifeWakeUp(); // else when Stilgar's voice is over (2ccf)
		return;
	}
	// A chapter queued by the final resource page waits until that page's
	// last wrapped segment is visible, even when it spans several balloons.
	if (_talkLine + bubbleLines() >= _talkLines.size())
		applyStory();
	if (!_talkEnded && _talkLine + bubbleLines() < _talkLines.size()) {
		// The rest of a page that did not fit the balloon.
		_talkLine += bubbleLines();
	} else {
		Common::String page;
		bool newSentence = false;
		bool more = !_talkEnded && _conversation->next(page, newSentence);
		if (!more && !_talkEnded && _companionResume.valid && !_conversation->paused()) {
			_conversation->resumeAt(_companionResume);
			_companionResume.valid = false;
			more = _conversation->next(page, newSentence);
		}
		if (!more && !_talkEnded && _wakeResume.valid && !_conversation->paused()) {
			// The wake-up line said, the talk goes on where Stilgar's
			// answer left it (the original's next line: "I don't know what
			// the Water of Life has done to you...").
			_conversation->resumeAt(_wakeResume);
			_wakeResume.valid = false;
			more = _conversation->next(page, newSentence);
		}
		if (!more && !_talkEnded && !_pendingScene && _talkKind == kTalkNormal &&
				_conversation->endedRoomGreeting()) {
			// CD 35a6 installs the speaker's normal dialogue after their room
			// greeting. Duncan's shipment acknowledgement is in that dialogue.
			_conversation->start(MIN<uint>(_talkWho, World::kFremenChief));
			more = _conversation->next(page, newSentence);
		}
		if (!more) {
			if (!_talkEnded && _conversation->paused()) {
				// Events 4 / 5: the bargaining menu (ds:1ffe) under the room.
				_talkBargain = true;
				_talkEnded = true;
				_talkLines.clear();
				drawTalk();
				dumpScreen(_system, "bargain");
				return;
			}
			if (_talkKind == kTalkScene && !_talkEnded) {
				sceneStep();
				return;
			}
			if (_talkKind == kTalkVision) {
				_talkKind = kTalkNormal;
				_visionDream = false;
				endConversation();
				return;
			}
			if (_pendingScene && _talkKind == kTalkNormal) {
				// Event 3 ended the talk: the scripted scene takes over.
				endConversation();
				return;
			}
			// Out of lines: the verbs stay, over the room (the video's 5:00).
			stopVoice("no more lines");
			_talkEnded = true;
			_talkLines.clear();
			drawTalk();
			dumpScreen(_system, Common::String::format("talk-%u", ++_talkPage).c_str());
			return;
		}
		_talkLastPage = page;
		prepareLineVoice(); // before the layout: it shows no text with a voice
		layoutTalkPage();
	}
	// Actions 4 / 5 (seg000:a244 / a248) run when the line's last segment
	// is drawn (sub_1A03F after sub_188D2) and open the bargaining menu
	// (ds:1ffe, sub_1D323) at once: ARGUE / ACCEPT / REFUSE come up with
	// the question, the line stays (Spice86: the smuggler's offer, Duncan's
	// "the totality of our stocks", checked 2026-09-29).
	if (_conversation->paused() && _talkLine + bubbleLines() >= _talkLines.size()) {
		_talkBargain = true;
		dumpScreen(_system, "bargain");
	}
	lineHeadDown();
	startTalkAnimation();
	drawTalk();
	startPreparedVoice(); // a0d3: after the line is drawn
	// Floppy A866-A8B3 / CD A03F: the line's event takes effect as its
	// final visible segment is presented. A queued chapter must not wait
	// for another TALK (Kynes's bulb line already puts the game at 0x5c).
	if (_talkLine + bubbleLines() >= _talkLines.size()) {
		const byte phase = _state.b(GameState::kPhase);
		applyStory();
		// The callbacks of phases 8, 0x1c and 0x54 open a door and draw the
		// compass again under the line (CD 102c, 10af, 1193; floppy 13f2,
		// 1476, 155c). The other door callbacks leave the compass alone.
		const byte now = _state.b(GameState::kPhase);
		if (_world.dos() && _mode == kTalk && now != phase && (now == 0x08 || now == 0x1c || now == 0x54))
			drawTalk();
	}
	++_talkPage;
	if (!_deferDreamPresentation)
		dumpScreen(_system, Common::String::format("talk-%u", _talkPage).c_str());
	startSceneOverTalk();
}

void GameScreen::talkMore() {
	// DOS TALK TO ME (floppy CS:9f3f, CD seg000:9472): with no line left in
	// the speaker's lists the talk closes (9f83-9f8a -> cd2b, CD 94b9-94c0 ->
	// d2e2). The smuggler starts his list again (Conversation::next).
	const bool closes = _world.dos() && _talkKind == kTalkNormal && !_visionDream && !_pendingWakeUp;
	if (_talkEnded && (!closes || _talkWho == World::kSmuggler)) {
		_talkEnded = false;
		_conversation->start(MIN<uint>(_talkWho, World::kFremenChief));
	}
	if (!_talkEnded)
		advanceConversation();
	if (closes && _mode == kTalk && _talkKind == kTalkNormal && _talkEnded && !_talkBargain)
		endConversation();
}

void GameScreen::waterOfLifeWakeUp() {
	// callback_event_dialogue_line_08_Stilgar_drink_Water_of_Life (CD
	// seg000:2ccf, floppy 2f96), after Stilgar's "Drink it if that's your
	// will." and its voice (1abcc/1abd5, else 600 ticks): transitions 0x38
	// and 0x36 round a 1000-tick wait (Paul passes out; the engine draws no
	// transitions, the room simply comes back), three periods pass (0fd9,
	// done in World::stilgarWaterOfLife), then ds:23 = 0x11 and the room
	// scan (jmp 35ad): Stilgar's topic-4 line of condition 344,
	// "Ah, he is coming to. ... unconscious for three hours."
	_pendingWakeUp = false;
	if (_conversation) {
		_wakeResume = _conversation->position();
		_conversation->stop();
	}
	_talkLines.clear();
	_talkEnded = false;
	_talkBargain = false;
	_talkKind = kTalkNormal;
	_mode = kRoom;
	_state.setW(GameState::kPersonsTalkingTo, 0);
	// Transition 0x38, 1000 ticks (5 s), transition 0x36: the screen goes
	// black while Paul is out (seen on Spice86, captures/endgame/water-of-life).
	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	_system->updateScreen();
	dumpScreen(_system, "wol-unconscious");
	if (!isFastCapture())
		_system->delayMillis(5000);
	_log.line(Common::String::format("Story: Paul comes to after the Water of Life (day %u, period %u)", _world.day(), _world.timeSlot()));
	showRoom(_world.room());
	_state.setB(0x23, 0x11);
	if (_mode == kRoom && !roomEntryScan(true)) {
		_log.line("Story: no one speaks as Paul comes to");
		_wakeResume.valid = false;
	}
}

namespace {

// The floppy balloon's left and right margins (ds:42db and ds:42dd, set at
// a77a-a780): the box starts at the speaker's own x and the portrait is drawn
// over the left margin.
constexpr int kFloppyBalloonLeftMargin = 40;

struct Balloon { int top, width, height; };
static const Balloon kBalloons[] = { { 14, 192, 72 }, { 16, 200, 86 }, { 8, 208, 97 } };

struct SubtitleLine {
	Common::Array<Common::String> words;
	int advance, pad;
};

static void layoutSubtitleLines(const Panel &panel, const Common::String &text, int budget, bool dosRules,
		Common::Array<SubtitleLine> &lines, int indent = 0) {
	Common::Array<Common::String> words;
	auto commit = [&](int remaining) {
		SubtitleLine l;
		l.words = words;
		const int n = (int)words.size();
		const int leftover = MAX(remaining, 0);
		l.advance = n > 1 ? leftover / (n - 1) + 6 : leftover + 6;
		l.pad = n > 1 ? leftover % (n - 1) : 0;
		lines.push_back(l);
		words.clear();
	};
	// DOS: the last line and a line ended by a carriage return take plain gaps
	// before the 0x1e test (floppy 9a38 and 99f9, test 99ad; CD 8e7b and 8e3c,
	// test 8df0). Other releases are not checked and keep the old order.
	auto plainGaps = [&]() {
		lines.back().advance = 6;
		lines.back().pad = 0;
	};
	int remaining = budget - indent;
	Common::String word;
	for (uint i = 0; i <= text.size(); ++i) {
		const char c = i < text.size() ? text[i] : ' ';
		if (c != ' ' && c != '\r' && c != '\n') {
			word += c;
			continue;
		}
		if (!word.empty()) {
			const int need = panel.textWidth(word.c_str(), false) + 6;
			if (remaining - need >= 0) {
				remaining -= need;
				words.push_back(word);
			} else if (remaining - need + 6 >= 0) {
				words.push_back(word);
				commit(remaining - need + 6);
				remaining = budget;
			} else if (!words.empty()) {
				// At 8e5d the original restores the final word's unused trailing gap.
				commit(remaining + 6);
				remaining = budget - need;
				words.push_back(word);
			} else {
				words.push_back(word);
				commit(0);
				remaining = budget;
			}
			word.clear();
		}
		// DOS: a carriage return commits its line even with no word on it
		// (floppy 99f6 -> 9a5b -> 9a84-9a86; CD 8e39 -> 8e9e -> 8eca-8ecc).
		// The empty line takes its row and counts in the box's height.
		if (c == '\r' && (dosRules || !words.empty())) {
			commit(remaining);
			if (dosRules)
				plainGaps();
			remaining = budget;
		}
	}
	if (!words.empty())
		commit(remaining);
	if (dosRules && !lines.empty())
		plainGaps();
	bool justify = true;
	for (uint i = 0; i < lines.size(); ++i)
		if (lines[i].advance >= 0x1e)
			justify = false;
	for (uint i = 0; i < lines.size(); ++i) {
		if (!justify || (!dosRules && i + 1 == lines.size())) {
			lines[i].advance = 6;
			lines[i].pad = 0;
		}
	}
}

} // namespace

void layoutBookText(const Panel &panel, const Common::String &text, int width, int indent, Common::Array<BookLine> &lines) {
	Common::Array<SubtitleLine> set;
	layoutSubtitleLines(panel, text, width, true, set, indent);
	lines.clear();
	for (uint i = 0; i < set.size(); ++i)
		lines.push_back(BookLine{set[i].words, set[i].advance, set[i].pad});
}

bool GameScreen::usesFloppyBalloon() const {
	// The floppy's vision talk takes a talk's balloon too: the speaker's
	// origin, the descriptor choice and the margins (floppy CS:9947-99ab).
	return _world.floppy() && !_world.amiga() && (!_visionDream || _world.dosFloppy());
}

bool GameScreen::usesDescriptorBalloon() const {
	// The DOS CD's balloon in mode 1 (CD 8d62-8f7f, 91ce): the same three
	// descriptors, margins and layout as the floppy's, the left edge taken
	// from the speaker's table (ds:22a8) and the rectangles at ds:2224. The
	// CD's dream keeps its own box.
	return usesFloppyBalloon() || (_world.dos() && !_world.floppy() && !_visionDream);
}

void GameScreen::layoutTalkPage() {
	_talkLine = 0;
	_talkLines.clear();
	_lineForm = lineForm();
	if (_lineForm == kFormNone)
		return; // the voice alone; a click goes on
	if (_lineForm == kFormStrip) {
		_panel.wrapText(_talkLastPage, 176, false, _talkLines);
		return;
	}
	if (_visionDream && !usesFloppyBalloon()) {
		// Floppy saboteur dream: the window runs from (152,17) through (316,101).
		_talkBox = Common::Rect(152, 17, 317, 102);
		_panel.wrapText(_talkLastPage, _talkBox.width() - 6, false, _talkLines, true);
		return;
	}

	// The box without a descriptor of the release's own (the CD with the voice
	// off, the Sega CD) keeps clear of the speaker's mouth. Measure against
	// the actual window before choosing its height and paging the text.
	static const int16 kMouthRight[] = { 99, 105, 140, 101, 104, 114, 109, 114, 101, 113, 126, 120, 84, 86, 119, 137, 100 };
	const uint troop = _world.troopForPerson(_talkWho);
	const uint head = troop ? 14 + World::fremenHead(troop) : MIN<uint>(_talkWho, 16);
	// Per-head x in floppy DS:28FE, stored into all three descriptors
	// (9cc3-9ccf): the balloon's left edge and its tiles start there (9ada).
	static const byte kBalloonX[] = { 96, 90, 116, 96, 100, 104, 126, 104, 106, 112, 124, 96, 80, 80, 114, 116, 90 };
	const bool native = usesDescriptorBalloon();
	bool promoted = false;
	for (uint i = 0; i < ARRAYSIZE(kBalloons); ++i) {
		const Balloon &box = kBalloons[i];
		const int left = native ? kBalloonX[head] : MAX<int>(80, kMouthRight[head] + 24);
		const int right = (native ? kBalloonX[head] : 104) + box.width;
		_talkBox = Common::Rect(left, box.top, MIN<int>(320, right), box.top + box.height);
		_talkLines.clear();
		if (native) {
			Common::Array<SubtitleLine> lines;
			// DOS measures the logical descriptor width before clipping its padding at the screen edge.
			layoutSubtitleLines(_panel, _talkLastPage, box.width - 40 - 16, true, lines);
			_talkGaps.clear();
			for (uint j = 0; j < lines.size(); ++j) {
				Common::String line;
				for (uint k = 0; k < lines[j].words.size(); ++k)
					line += (k ? " " : "") + lines[j].words[k];
				_talkLines.push_back(line);
				_talkGaps.push_back(WordSpacing{lines[j].advance, lines[j].pad});
			}
		} else {
			_panel.wrapText(_talkLastPage, _talkBox.width() - 24, false, _talkLines, true);
		}
		const int height = (int)_talkLines.size() * 10 + 32;
		if (native) {
			// Floppy 998d-99aa: after finding a fit, roll once. When the
			// bit is set rewrap in the next descriptor and return directly.
			if (promoted || i + 1 == ARRAYSIZE(kBalloons))
				break;
			if (height < _talkBox.height()) {
				// The CD's roll is rand_masked (CD 8dd3, e3b7 with bx = 1): the battles' generator.
				promoted = (usesFloppyBalloon() ? _world.floppyDisplayRandom(1) : _world.lcgRandMasked(1)) != 0;
				if (!promoted)
					break;
			}
		} else if (height <= _talkBox.height()) {
			break;
		}
	}
	if (_visionDream)
		_log.line(Common::String::format("Vision: the balloon from (%d, %d) to (%d, %d), %u lines",
				_talkBox.left, _talkBox.top, _talkBox.right, _talkBox.bottom, _talkLines.size()));
	else if (native && !usesFloppyBalloon())
		_log.line(Common::String::format("Balloon: CD box (%d, %d) to (%d, %d), %u lines, speaker %u",
				_talkBox.left, _talkBox.top, _talkBox.right, _talkBox.bottom, _talkLines.size(), head));
}

void GameScreen::drawContactLine(int x, int y, int height) {
	// The DOS popup's line goes through the balloons' layout and drawing
	// (99d3, CD 8e16) with margins of 0 left, 5 right, 0 top and 1 bottom in
	// its 153-pixel area (floppy 8768-8777, CD 7a41-7a53), justified, centred
	// and in ink 0xf0.
	Common::Array<SubtitleLine> lines;
	layoutSubtitleLines(_panel, _troopLine, 153 - 5, true, lines);
	y += MAX(0, height - 1 - (int)lines.size() * 10) / 2;
	for (uint i = 0; i < lines.size(); ++i, y += 10) {
		int pen = x, pad = lines[i].pad;
		for (uint w = 0; w < lines[i].words.size(); ++w) {
			const char *word = lines[i].words[w].c_str();
			_panel.drawText(_surface, word, pen, y, 0xf0, false);
			pen += _panel.textWidth(word, false) + lines[i].advance + (pad-- > 0 ? 1 : 0);
		}
	}
}

uint GameScreen::bubbleLines() const {
	// The CD's strip holds the whole page, with a voice or without (a line with
	// no recording, or speech muted): one click is one page, and no second
	// click shows the same strip again.
	if (_lineForm == kFormStrip && (_lineHasVoice || (_world.dos() && !_world.floppy())))
		return _talkLines.size();
	// DOS floppy (CS:9947-99ab, then the first draw at 96ea-970e): when no
	// balloon holds the page, the tallest is used with no vertical margins and
	// every line of the page is drawn at once, so a page is not split for its
	// height. A German page of ten lines goes in one balloon.
	if (usesFloppyBalloon() && _world.dosFloppy())
		return _talkLines.size();
	// The DOS CD's balloon does the same (8dbe-8dca clears the vertical
	// margins, 8b66-8b78 draws every line), so no page of it is split: a second
	// half would be shown without the mouth, under the same recording.
	if (_lineForm == kFormBalloon && _world.dos() && !_world.floppy() && usesDescriptorBalloon())
		return _talkLines.size();
	// The tallest of the three balloons (97 rows) holds eight 10-row lines.
	return 8;
}

void GameScreen::storyEvent(void *context, byte event, bool wasSaid, uint speaker) {
	GameScreen *screen = (GameScreen *)context;
	GameState &state = screen->_state;
	// Events 3, 8, 9 and 15 run every time their line is spoken (sub_1A03F
	// calls the handler before it looks at the said bit); 11 and 12 once.
	if (wasSaid && event != 3 && event != 8 && event != 9 && event != 15)
		return;
	switch (event) {
	case 8:
		// 0xA125, by speaker (ds:47c4). Jessica (1) trains Paul's mind: the
		// contact range grows (seg000:a186).
		if (speaker == 1) {
			const uint range = screen->_world.raiseContactRange();
			screen->_log.line(Common::String::format("Story: contact range -> %u cells", range));
		} else if (speaker == 3) {
			// Duncan puts his offers for the Emperor's shipment (seg000:2239).
			screen->_world.duncanOffers();
		} else if (speaker == 5) {
			// Stilgar: the Water of Life (seg000:2ccf, armed through ds:227e).
			const uint drink = screen->_world.stilgarWaterOfLife();
			if (drink == 2) {
				screen->_pendingEnding = "Paul Atreides died as he tried";
				screen->_pendingEndingCode = 3; // pending_room_screen_request 3: the Water of Life
			}
			else if (drink == 1) {
				// After the line: 2d1e, ds:23 = 0x11, the room scan. The floppy
				// waits 600 ticks (0x258 at 200 Hz, 2fa8), the CD its voice.
				screen->_pendingWakeUp = true;
				screen->_wakeUpAt = screen->_system->getMillis() + 3000;
			}
		} else if (speaker == 12) {
			// Character 12 shows the hidden place whose pointer is at ds:11ce.
			screen->_world.revealPointedPlace(0x11ce);
		} else if (speaker == 13) {
			// callback_event_dialogue_line_08_Smugglers (seg000:2388): the
			// village chapter (phase 0x3c), then the trade is set up: ds:9e a
			// roll of 0-3, the smugglers' record (ds:10b4) + 3 today's date,
			// no argument yet; then the offer (23a5-23d4): the next item in
			// stock and its price (ds:9d).
			screen->setGamePhase(0x3c);
			state.setB(0x9e, (byte)(screen->_world.lcgRandMasked(3)));
			const uint16 smugglers = READ_LE_UINT16(&state.vars[screen->_world.ds(0x10b4)]);
			if (smugglers >= World::kCharacterTable && smugglers + 3 < GameState::kSize)
				state.vars[smugglers + 3] = (byte)(state.w(GameState::kGameTime) >> 4);
			state.setB(World::kArguing, 0);
			if (screen->_panel.findCommand("a spice-harvester") != 0xffff)
				screen->_world.setItemWords((uint16)(screen->_panel.findCommand("a spice-harvester") + 1));
			screen->_world.smugglerOffer();
		} else {
			// Every speaker with an event 8 is handled above (1 Jessica,
			// 3 Duncan seg000:2239, 5 Stilgar seg000:2ccf, 12 the captain,
			// 13 the smugglers seg000:2388); anything else is logged.
			screen->_log.line(Common::String::format("Story: event 8 of speaker %u not implemented", speaker));
		}
		break;
	case 9:  // 0xA157: 3 -> seg000:24ee, 5 -> 2d2c, 13 -> 2419
	case 15: // 0xA172: 1 -> ds:f5 + 1, 3 -> seg000:24a3
		if (event == 15 && speaker == 1) {
			state.setB(0xf5, (byte)(state.b(0xf5) + 1));
			break;
		}
		if (event == 9 && speaker == 5) {
			Common::Array<uint> ids;
			screen->_world.finalAttackTroops(ids); // seg000:2d2c
			break;
		}
		if (event == 9 && speaker == 3) {
			// seg000:24ee; ds:476d: the menu was about a smuggler's bill (action 5).
			screen->_world.duncanAccept(screen->_conversation && screen->_conversation->bargainParty() == 1);
			break;
		}
		if (event == 15 && speaker == 3) {
			// seg000:24a3: the bargaining is over; the Emperor answers by COMM.
			bool endTalk = false;
			const uint16 sighting = screen->_world.duncanClosing(endTalk);
			if (sighting)
				screen->_world.addSighting(sighting);
			if (endTalk && screen->_conversation)
				screen->_conversation->endAfterLine();
			break;
		}
		screen->_log.line(Common::String::format("Story: event %u of speaker %u not implemented", event, speaker));
		break;
	case 3: {
		// 0xA1F7: the phase's scripted scene (sub_11771) takes over after this line.
		screen->_pendingScene = screen->_world.phaseSceneScript();
		screen->_log.line(Common::String::format("Story: scripted scene %#x (phase %#x)", screen->_pendingScene,
				state.b(GameState::kPhase)));
		if (screen->_conversation)
			screen->_conversation->endAfterLine();
		break;
	}
	case 11:
		// 0xA219: phase + 1, the triggers, and Duncan comes at phase 1 (seg000:100b).
		state.setB(GameState::kPhase, (byte)(state.b(GameState::kPhase) + 1));
		state.setB(0xff, 0);
		screen->_log.line(Common::String::format("Story: phase -> %#x", state.b(GameState::kPhase)));
		if (state.b(GameState::kPhase) == 1)
			state.vars[World::kCharacterTable + 3 * World::kCharacterSize + 3] = 1;
		screen->_pendingTriggers = true;
		break;
	case 12:
		// 0xA235: the next chapter.
		screen->_pendingPhase = (byte)((state.b(GameState::kPhase) & 0xfc) + 4);
		break;
	case 13:
		// CD 0xA28E (callback_event_dialogue_line_0d): a Fremen's line also
		// queues the place's name (prepareLineVoice); then, unless in a
		// balloon (ds:28e7 == 1) or the line's place (ds:47e6) is Paul's,
		// a window on the map round that place (drawPlaceInset); the dream
		// draws it itself. The floppy's event 13 (a9ce) only sets ds:42ce
		// to 600 (0x258) (confirmed floppy-only; not built, CD path only).
		if (!screen->_world.floppy() && screen->_linePlace >= 0 && (uint)screen->_linePlace != screen->_world.currentLocation()) {
			screen->_insetPlace = screen->_linePlace;
			screen->_log.line(Common::String::format("Talk: action 13, the map window on place %d", screen->_linePlace));
		}
		break;
	default:
		break;
	}
}

void GameScreen::setGamePhase(byte phase) {
	if (phase <= _state.b(GameState::kPhase))
		return;
	_state.setB(GameState::kPhase, phase);
	_state.setB(0xff, 0);
	_log.line(Common::String::format("Story: chapter -> phase %#x", phase));
	runPhaseTriggers();
	if (phase <= 0x6c && !(phase & 3)) {
		uint16 cutscene, vision;
		_world.phaseCallback(phase, cutscene, vision);
		if (cutscene)
			_pendingScene = cutscene;
		if (vision)
			_log.line(Common::String::format("Story: vision / message %#x not shown yet", vision));
	}
	refreshRooms();
}

void GameScreen::runPhaseTriggers() {
	// present_game_phase_trigger_line (seg000:96b5): DIALOGUE slot 135, the
	// first entry whose condition holds, mask 0x80; its line is not shown,
	// its event fires. A separate conversation keeps the current one intact.
	if (!loadDialogue())
		return;
	Conversation triggers(*_sentences, *_dialogue, *_conditions, _state, _log);
	triggers.setEventHandler(&GameScreen::storyEvent, this);
	triggers.start(16, 7, 0x80, true, true);
	Common::String page;
	bool newSentence;
	if (triggers.next(page, newSentence))
		triggers.finishPending(); // only the selected entry's event fires
}

void GameScreen::presentVerb(uint list) {
	// A verb presents one list of the speaker (seg000:95e2: topic 5 for COME
	// WITH ME / WORK FOR ME, 6 for STAY HERE) with the auto mask 0x20.
	_talkEnded = false;
	_talkLines.clear();
	_talkLine = 0;
	// One answer line (seg000:9f8b -> 9f9e: the first whose condition holds);
	// its action counts before the gate is read (95f7), and ds:23 is then
	// cleared (95f2).
	stageIllnessNames(_talkWho);
	_conversation->start(MIN<uint>(_talkWho, World::kFremenChief), list, 0x20, true, true);
	_conversation->armGate(); // arm_dialogue_interrupt_gate
	advanceConversation();
	_conversation->finishPending();
	_state.setB(0x23, 0);
}
void GameScreen::stageIllnessNames(uint speaker) {
	if (speaker >= 9 || _state.b(GameState::kPhase) >= 0x64)
		return;
	const int ill = _world.illnessPlace();
	if (ill < 0)
		return;
	const Location l = _world.location((uint)ill);
	_state.setW(_state.nameTable + 2, l.firstName);
	_state.setW(_state.nameTable + 4, (uint16)(12 + l.lastName));
	_illnessNamesStaged = true;
	_linePlace = ill; // ds:47e6 (9519)
	_log.line(Common::String::format("Talk: speaker %u, the ill place %d named (9519)", speaker, ill));
}

void GameScreen::endConversation() {
	_companionResume.valid = false;
	const bool scanCommRoom = _talkKind == kTalkComm && _world.dos();
	// STOP TALKING.
	if (_pendingWakeUp) {
		// Paul cannot walk away from the Water of Life: he passes out first.
		waterOfLifeWakeUp();
		return;
	}
	_wakeResume.valid = false;
	stopVoice("talk over"); // 97cf calls a7a5 first
	const bool foldPanel = _mode == kTalk && _talkKind == kTalkNormal && !_desert && !_sceneActive &&
			!_pendingEnding && !_holdPresent && panelFoldAllowed();
	Common::Array<byte> oldFrame;
	bool foldViewed = false;
	if (foldPanel) {
		oldFrame.resize(320 * 200);
		for (uint y = 0; y < 200; ++y)
			memcpy(oldFrame.data() + y * 320, _surface.getBasePtr(0, y), 320);
	}
	if (_mode == kTalk && _talkKind == kTalkNormal && _conversation)
		_world.talkEnded(MIN<uint>(_talkWho, World::kFremenChief)); // 2997 -> 97cf
	if (_mode == kTalk && _talkKind == kTalkComm && _world.dos()) {
		// " Viewed" (CD 2999-29c7, floppy 2c8f-2cc0): the count of unread
		// messages is noted (ds:eb = ds:c9), the sender's record is marked as
		// after any talk (97cf), and the console closes.
		_state.setB(0xeb, _state.b(0xc9));
		_world.talkEnded(_talkWho);
		// 28e1: a message of variant 0x0c (the Emperor's last answer) ends
		// the game; the ending waits for the receiver to close (215f, 0d8e).
		if (_state.b(0x24) == 0x0c && !_pendingEnding) {
			_pendingEnding = "As Paul Atreides failed";
			_pendingEndingCode = 7;
		}
		_state.setB(0x24, 0);
		_log.line(Common::String::format("COMM: viewed, person %u, unread %u, record flags %02x", _talkWho, _state.b(0xc9),
				_talkWho < World::kCharacters ? _state.vars[World::kCharacterTable + _talkWho * World::kCharacterSize + 15] : 0));
		closeCommSender(_talkWho, !isFastCapture());
		// 2902: the receiver is empty, so the next message is announced again,
		// whoever sends it.
		_commSender = 0;
		// CD 29c1-29d1 (floppy 2c9f-2cdb): the panel folds from " Viewed" into
		// the room's rows, unless somebody speaks up (ds:47a7), whose talk
		// folds it instead.
		if (!_desert && !_sceneActive && !_holdPresent && panelFoldAllowed()) {
			grabScreen(oldFrame);
			foldViewed = true;
		}
	}
	if (_seatCompanionOnClose) {
		_seatCompanionOnClose = false;
		const int home = joinCompanion(_talkWho);
		if (home >= 0 && home < 16) {
			_world.setTravelling(home, false);
			_world.settleCharacter(home);
			if (_desert)
				_world.settleCharacterInDesert(home, _walkLng, _walkLat, _walkFine);
			_log.line(Common::String::format("Talk: character %d goes home", home));
			// Floppy A156-A15B stores evicted ID + 0x64 as the reaction
			// context; A332 calls the scan and waits 100 timer ticks.
			_state.setB(0x23, (byte)(100 + home));
			if (roomEntryScan(true)) {
				// The scan replaces the now-finished talk. Do not tear down a
				// scene it started synchronously, or a different active mode.
				if (_mode != kTalk || _talkKind != kTalkNormal || _sceneActive) {
					_state.setB(0x23, 0);
					return;
				}
				_conversation->finishPending();
				waitForVoice(499, false);
			}
			_state.setB(0x23, 0);
		}
	}
	// Floppy CS:a278-a2cb, CD 97cf-982b: after a talk with a companion who
	// still follows the balloon goes (9875, CD 8c8a) and nothing draws the
	// view again, unless it was zoomed on him or Paul is in a battle (a2e0,
	// CD 9840) or travelling (ds:11d6).
	const bool portraitStays = _mode == kTalk && _talkKind == kTalkNormal && _world.dos() && !_desert &&
			!_sceneActive && !_talkZoomed && !_state.b(0x2b) && _talkWho < 16 &&
			(_state.w(GameState::kPersonsWith) & (1 << _talkWho)) && _talkSheet;
	// In a battle (ds:2b) the close puts the view back without the portrait
	// (floppy CS:a2e0, CD 9840) and draws no room: the speaker's area and the
	// view stay the talk's hit areas all the same (CS:9f28 and 9efb).
	const bool unseenStays = _mode == kTalk && _talkKind == kTalkNormal && _world.dos() && !_desert &&
			!_sceneActive && _state.b(0x2b) && _talkSheet;
	if (portraitStays || unseenStays) {
		dropPortrait();
		_lingerUnseen = unseenStays;
		_lingerSheet = _talkSheet;
		_lingerWho = _talkWho;
		_lingerAnimation = talkRestSet();
		_lingerFrame = _talkFace.frame;
		_lingerVoiced = _faceVoiced; // the voice's last mouth stays on the screen
		_lingerPlace = _world.currentLocation();
		_lingerRoom = _room;
	} else {
		delete _talkSheet;
	}
	_talkSheet = nullptr;
	_talkLines.clear();
	_talkAnimating = false;
	_faceVoiced = _faceStart = false;
	_talkEnded = false;
	_talkRecruit = 0;
	_talkBargain = false;
	_talkKind = kTalkNormal;
	_visionDream = false;
	if (_conversation)
		_conversation->stop();
	_mode = kRoom;
	_log.line("Conversation: over");
	// Floppy CS:a278, CD seg000:97cf, the talk menu's close callback. After a
	// talk with someone standing in the room (the view was zoomed on the
	// speaker, ds:42fb bit 7, CD 47a4) and after a companion who no longer
	// follows, the room's people and records are built again from the first
	// page (a319 -> 31a2 clears the skip ds:2599, 3334 runs the classifier;
	// CD 9879 -> 2efb, 1f0f, 3090). They are left as they were after a
	// companion who still follows (a2c5 -> a130, CD 9825 -> 9673) and during
	// a battle (ds:2b: the view does not zoom there, a2d1 skips a319; CD
	// 9831).
	const bool follows = _talkWho < 16 && (_state.w(GameState::kPersonsWith) & (1 << _talkWho));
	const bool peopleKept = _world.dos() && !_buildAtTalkClose &&
			(_state.b(0x2b) || (_talkCompanionWasFollowing && follows));
	if (_talkRowSkipKept) {
		_talkRowSkipKept = false;
		if (peopleKept && _talkRowPlace == _world.currentLocation() && _talkRowRoom == _world.room()) {
			_roomRowSkip = _talkRowSkip;
			_keepRowSkip = true;
		}
	}
	if (_illnessNamesStaged) {
		_illnessNamesStaged = false;
		if (!_desert) {
			const Location here = _world.location(_world.currentLocation());
			_state.setW(_state.nameTable + 2, here.firstName);
			_state.setW(_state.nameTable + 4, (uint16)(12 + here.lastName));
		}
	}
	if (_pendingEnding) {
		// pending_room_screen_request 3: Paul died drinking the Water of Life.
		_endingText = _pendingEnding;
		_endingCode = _pendingEndingCode;
		_pendingEnding = nullptr;
		_pendingEndingCode = 0;
		emperorEnding();
		return;
	}
	if (_endingWaits) {
		emperorEnding(); // CD 0d8e again, now that the receiver is closed
		return;
	}
	if (_desert) {
		// Talking to a traveller does not take Paul back to the place he left.
		applyStory();
		updateRoomVars();
		_voiceMode = defaultVoiceMode();
		debugSetScene("desert");
		drawRoom();
		headUp("room");
		_idleStart = _system->getMillis();
		maybeStartScene();
		return;
	}
	// The room is drawn again, and init_room_persons stages a village's
	// smugglers again: no offer, a new first item (seg000:3166, 2318).
	stageVillageSmugglers();
	// After a COMM message the DOS releases draw the room and then enter it
	// once more without the redraw flag (floppy CS:2cc0 -> 3105 -> 384f, CD
	// seg000:29c7 -> 2dd3 -> 35ad), so a shipment that is still agreed goes
	// out again. The CD's shipment has disarmed ds:1158; the floppy's has not
	// ("Known glitches of the originals" in FINDINGS.md).
	const bool shipAfterMessage = scanCommRoom && !_sceneActive && _world.shipmentReady();
	// The shipment has its own blocking sequence and is not yet a tested
	// caller of this fold. Preserve its existing presentation until compared.
	const bool revealFold = !shipAfterMessage && ((foldPanel && !_world.shipmentReady()) || foldViewed);
	if (revealFold)
		_holdPresent = true;
	_roomPeopleKept = peopleKept;
	_keepPortrait = _lingerSheet != nullptr;
	showRoom(_world.room(), shipAfterMessage);
	_keepPortrait = false;
	if (scanCommRoom && _mode == kRoom && !_sceneActive && !_state.b(_world.ds(0x11c9))) {
		// CD 35ad/35d0 (floppy 384f/3866) redraws and scans present
		// characters after a COMM message, with pending room action 6.
		// Keep the action context that the original retains after the scan.
		_state.setB(0x23, 6);
		// The original's word at ds:0 changes with its main-loop RNG. A
		// harness may supply a captured word at this boundary to compare
		// scan behavior without claiming matching prior RNG histories.
		if (isDuneHarnessRun() && ConfMan.hasKey("dune_test_comm_scan_rng")) {
			const uint16 rng = (uint16)ConfMan.getInt("dune_test_comm_scan_rng");
			_state.setW(GameState::kRandomBits, rng);
			_log.line(Common::String::format("Harness: COMM scan random word %#x context %u sender %u flag %u",
					rng, _state.b(0x23), _state.b(0xe9), _state.b(0xdb)));
		}
		// Optional read-only test observation immediately before the selector.
		// No seed or game state is changed by this probe.
		if (isDuneHarnessRun() && ConfMan.hasKey("dune_test_comm_scan_probe") &&
				ConfMan.getBool("dune_test_comm_scan_probe"))
			_log.line(Common::String::format("Harness: COMM scan operands w00=%04x b23=%u be9=%u bdb=%u",
					_state.w(GameState::kRandomBits), _state.b(0x23), _state.b(0xe9), _state.b(0xdb)));
		roomEntryScan(false, true);
	}
	if (revealFold)
		_holdPresent = false;
	if (revealFold && _mode == kRoom && !_sceneActive && !_quitRequested) {
		beginBlockingInput();
		for (uint i = 0; i < ARRAYSIZE(_rowCommands); ++i)
			_screenCommands[i] = _rowCommands[i];
		_screenOwner = kPanelOther;
		playPanelFold(oldFrame);
		if (!_quitRequested && !duneDemoActive())
			checkIdle(_system->getMillis(), true);
		endBlockingInput();
	} else if (revealFold) {
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
		_system->updateScreen();
	}
}
int GameScreen::personAt(int x, int y) const {
	const Common::Array<byte> &sheet = _panel.characterSheet();
	if (sheet.empty())
		return -1;
	Sprite characters(_system, sheet);
	for (uint who = 0; who < ARRAYSIZE(_personPos); ++who) {
		Common::Point origin = _personPos[who];
		if (origin.x < 0)
			continue;
		uint16 w = 32, h = 80;
		if (_world.dos()) {
			// CS:9d75-9d93 (floppy) and CD 9285-92a9 accept offsets 1..32
			// and 1..80 from the person's anchor, independently of sprite
			// dimensions. The Amiga and the Sega CD use the frame's size.
			++origin.x;
			++origin.y;
		} else if (!characters.frameSize(_personFrame[who], w, h)) {
			continue;
		}
		if (Common::Rect(origin.x, origin.y, origin.x + w, origin.y + h).contains(x, y))
			return (int)who;
	}
	return -1;
}

bool GameScreen::talkCuffed() const {
	// Floppy 9c92-9cad, CD 91a0-91b2: ds:f0 = 0x0a while the speaker is the
	// overpowered captain. It moves the talking and the rest animation five on
	// (floppy a3f2, a509; CD 995e, 9aa2), to HARK.HSQ's set with cuffed hands.
	return _talkWho == World::kCaptain && _world.captainOverpowered() && _world.dos();
}

void GameScreen::startTalkAnimation() {
	// With a voice no talking set is played (9f0f-9f1c): beginVoiceFace()
	// sets the face up as the line is drawn.
	if (_voicePrepared && _faceStart) {
		_talkAnimating = false;
		_talkIdleSeen = false;
		return;
	}
	_faceVoiced = false;
	// One of the sheet's talking animations per page (the last one is the
	// lip-sync set), at the resources' 12 fps. Harness and dump runs keep
	// the rest pose so their frames stay deterministic.
	if (_visionDream && _world.floppy() && !_world.amiga() && !_world.segaCd() &&
			(_talkWho == 2 || _talkWho == 3) && _talkSheet) {
		// Floppy a3e3-a3f0 uses the shared masked RNG for the observed
		// Thufir and Duncan visions. Other speakers need original traces.
		_world.floppyDisplayRandom(6);
	}
	const uint talking = _talkSheet && _talkSheet->animationCount() > 1 ?
			MIN<uint>(4, _talkSheet->animationCount() - 1) : 0;
	_talkAnimating = talking > 0 && !isDumpRun() && !isDuneHarnessRun();
	const uint pick = talking ? _talkPage % talking : 0;
	PortraitSet talk = { pick, 0 };
	if (_world.dos())
		talk = portraitTalk(_talkVariant, pick, talkCuffed());
	_talkAnimation = talk.set;
	_talkFirstFrame = talk.first;
	_talkFrame = 0;
	_talkFace.rest(talkRestSet(), portraitIdleStarts(_talkVariant));
	_talkIdleSeen = false;
	_talkStart = _system->getMillis();
}

int GameScreen::joinCompanion(uint character) {
	int slot = -1;
	const int home = _world.addCompanion(character, &slot);
	// Not in capture runs, whose pictures must not depend on time.
	if (slot >= 0 && _world.dos() && !isFastCapture()) {
		_panel.companionJoined(slot);
		_blinkStepAt = _system->getMillis();
		_log.line(Common::String::format("Panel: companion box %d blinks", slot));
	}
	return home;
}

void GameScreen::updateCompanionBlink(uint32 now) {
	// The task counts whatever is on the screen (floppy CS:d1e8 only skips
	// the drawing); the boxes are redrawn where the panel shows them.
	if (!_panel.blinking() || now - _blinkStepAt < Panel::kBlinkStepMillis)
		return;
	// The original's task counts on while a picture is being brought up; the
	// engine, blocked there, makes up the steps it missed.
	while (_panel.blinking() && now - _blinkStepAt >= Panel::kBlinkStepMillis) {
		_blinkStepAt += Panel::kBlinkStepMillis;
		_panel.stepBlink();
	}
	_log.line(Common::String::format("Panel: companion boxes' counters %02x %02x", _panel.blinkCounter(0),
			_panel.blinkCounter(1)));
	if (_mode != kRoom && _mode != kTalk && !(_mode == kMap && _map && _map->mode() == MapScreen::kFlat))
		return;
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	const Common::Rect boxes = _panel.drawCompanions(_surface);
	if (boxes.isEmpty())
		return;
	_system->copyRectToScreen(_surface.getBasePtr(boxes.left, boxes.top), _surface.pitch, boxes.left, boxes.top,
			boxes.width(), boxes.height());
	_system->updateScreen();
}

uint GameScreen::talkRestSet() const {
	// The Amiga keeps the set it drew before: the troop's, else the first.
	if (!_world.dos())
		return _talkVariant ? _talkVariant - 1 : 0;
	return portraitRest(_talkWho, _talkVariant, _state.b(GameState::kPhase), talkCuffed());
}

void GameScreen::updatePortraitIdle(uint32 now) {
	// Never in harness or dump runs, whose pictures must not depend on time.
	if (!_world.dos() || _visionDream || isDumpRun() || isDuneHarnessRun() ||
			now - _talkStart < PortraitAnimator::kStepMillis)
		return;
	_talkStart = now;
	if (_faceVoiced) {
		// 9c79-9cc5: while the voice sounds nothing is drawn again from the
		// mouth's row down, but for the Baron (9) and the captain (12).
		if (!_faceSheet || !_talkFace.step(_idleRandom, _faceSheet->animationFrameCount(_faceRestSet)))
			return;
		Common::Rect dirty;
		const bool limited = mouthRunning() && _facePerson != 9 && _facePerson != World::kCaptain;
		if (!_voiceFace.redraw(*_faceSheet, _faceRestSet, _talkFace.frame, limited ? _faceMouthTop : 200, dirty))
			return;
		if (!_talkIdleSeen)
			_log.line(Common::String::format("Talk: idle movement of set %u frame %u, rows %d-%d%s", _faceRestSet,
					_talkFace.frame, dirty.top, dirty.bottom, limited ? " above the mouth" : ""));
		_talkIdleSeen = true;
		showFace(dirty);
		return;
	}
	if (!_talkFace.step(_idleRandom, _talkSheet->animationFrameCount(talkRestSet())))
		return;
	if (!_talkIdleSeen) // once a page: the check's witness, not a line a second
		_log.line(Common::String::format("Talk: idle movement of set %u from frame %u", _talkFace.set, _talkFace.frame));
	_talkIdleSeen = true;
	drawTalk();
}

void GameScreen::update() {
	// The original's timer still advances the time word while its game-over
	// menu blocks the main world task. Keep the plate stable and do not call
	// passTime here: no harvest, battles, scene callbacks or redraws run.
	// A retained 70-second original idle shows one tick; the initial timer
	// phase and continuous RNG behavior are not yet matched.
	if (endingMenu()) {
		updateVoice(); // the caption's voice ends here too
		uint periods = takeDuneHarnessPeriods();
		const uint32 now = _system->getMillis();
		if (!_clockStart)
			_clockStart = now;
		else if (!isFastCapture() && now - _clockStart >= World::kPeriodMillis) {
			const uint32 elapsed = (now - _clockStart) / World::kPeriodMillis;
			periods += elapsed;
			_clockStart += elapsed * World::kPeriodMillis;
		}
		if (periods) {
			const uint16 time = (uint16)(_state.w(GameState::kGameTime) + periods);
			_state.setW(GameState::kGameTime, time);
			_log.line(Common::String::format("Ending: clock-only time %#x (+%u)", time, periods));
		}
		return;
	}
	// The clock runs in real time as the executable's does: a period per
	// 12000 ticks of its 200.3 Hz timer (seg000:ef6a). The observed floppy
	// normal room conversations keep their countdown running; do not infer the
	// same for scripted scenes, visions, game menus or other editions.
	// Never in dump or harness runs, whose pictures must not depend on time.
	if (const uint periods = takeDuneHarnessPeriods()) {
		_log.line(Common::String::format("Harness: %u periods pass", periods));
		if (_mode == kMixer)
			closeMixer("time passes"); // what it brings must not lie under the panel
		for (uint n = 0; n < periods && !_quitRequested && !endingMenu(); ++n)
			passTime(1);
		if (endingMenu())
			return;
		if (_mode == kRoom) {
			_keepRowSkip = _keepPortrait = _world.dos(); // passTime has started again where the original does
			drawRoom();
		} else if (_mode == kMap)
			drawMapScreen();
		else if (_mode == kTroop && _troopFromMap)
			drawTroop();
	}
	updateVoice();
	// seg000:2ccf: after Stilgar's voice, or 600 ticks without one.
	if (_pendingWakeUp && _mode == kTalk &&
			(isFastCapture() || (_lineHasVoice ? !_voiceActive : _system->getMillis() >= _wakeUpAt)))
		waterOfLifeWakeUp();
	updateSkyBlend(_system->getMillis());
	if (!isFastCapture())
		updateNightBattle(_system->getMillis());
	if (!isFastCapture())
		updateDesertHarvester(_system->getMillis());
	if (!isFastCapture()) {
		uint32 now = _system->getMillis();
		updateCompanionBlink(now);
		if (_sceneActive && !_world.floppy() && (_mode == kRoom || _mode == kTalk) && _rowActions[0] == kRowContinue) {
			// CD 1771 installs the 176b callback every 100 PIT ticks; d515
			// reads its toggle instead of the mouse to highlight Continue.
			const bool lit = ((now - _sceneBlinkStart) / 499) % 2 == 0;
			if (lit != _sceneContinueLit) {
				_sceneContinueLit = lit;
				bool exits[4] = { false, false, false, false };
				bool canLeave = false;
				if (!sceneCompassDark())
					roomNav(exits, canLeave);
				_panel.draw(_surface, exits, lit ? 0 : -1, -1, day());
				_system->copyRectToScreen(_surface.getBasePtr(0, 152), _surface.pitch, 0, 152, 320, 48);
				_system->updateScreen();
			}
		}
		// The original's Duncan stock offer also runs the timer with its
		// ARGUE/ACCEPT/REFUSE menu open; other bargaining is unverified.
		// The DOS CD's timer pausers are the floppy's five (CD 0ea6, 177e, 2c5d,
		// aeec, b2aa): a room talk is not one of them, so the clock runs in it,
		// a Fremen chief's too (a contact from the map is a popup, not a talk).
		const bool floppyRoomTalk = _world.dos() &&
				_mode == kTalk && _talkKind == kTalkNormal && (!_talkBargain || _talkWho == 3) && !_pendingWakeUp &&
				!_cockpit && !_cabinView && !_sceneActive && !_visionDream && !_ending &&
				_menu == kMenuNone && !duneDemoActive();
		// The DOS programs' timer counts the period down while their stop byte
		// is 0 (floppy ds:2c74, CD ds:2788): it runs with the map, a troop's
		// popup and the map's boxes up, and stands during a "Continue..." scene
		// (floppy CS:1b13, CD 177e) and the SAVE and LOAD GAME lists (b18f,
		// b2aa). A countdown that stands keeps what it had counted.
		const bool stopped = _world.dos() &&
				(_sceneActive || _troopScene || _menu == kMenuSave || _menu == kMenuLoad);
		const bool runs = !stopped && (_mode == kRoom || _mode == kMap || floppyRoomTalk ||
				(_world.dos() && _mode == kTroop));
		if (!_clockStart)
			_clockStart = now;
		else if (!runs)
			_clockStart = _world.dos() ? MIN<uint32>(now, _clockStart + (now - _clockLast)) : now;
		else if (now - _clockStart >= World::kPeriodMillis) {
			const Mode before = _mode;
			const bool wasEnding = _ending, wasBattle = _battle;
			passTime(1);
			if (endingMenu())
				return;
			if ((floppyRoomTalk || before == kTroop) &&
					(_quitRequested || _mode != before || _ending != wasEnding || _battle != wasBattle))
				return;
			// What the period changed shows under the popups too (CS 1f5b).
			if (_world.dos() && _mode == kMap)
				drawMapScreen();
			else if (_world.dos() && _mode == kTroop)
				drawTroop();
		}
		_clockLast = now;
		checkIdle(now);
		if (endingMenu())
			return;
		now = _system->getMillis(); // the floppy glance can block for several ticks
		updateCockpit(now);
		if ((_mode == kMap || (_mode == kTroop && _troopFromMap)) && _map &&
				_map->mode() == MapScreen::kFlat && !_cockpit && !isDumpRun() && _map->tickTroopIcons(now)) {
			if (_mode == kTroop && _world.dos())
				stepTroopPopupMap(); // the ring steps every 75 ms: nothing else is redrawn
			else if (_mode == kTroop)
				drawTroop(); // keep the contact/density windows over the animated map
			else
				drawMapScreen();
		}
		// The globe's rotation task (CD seg000:b9ae) turns it one phase a
		// pass while it is up, in both visions. Never in dump or harness
		// runs (isFastCapture above; nor a real-time harness), whose
		// pictures must not depend on time.
		if (_mode == kMap && _map && _map->mode() == MapScreen::kGlobe && !_cockpit && !isDuneHarnessRun() &&
				!isDumpRun() && _map->creep(now))
			drawMapScreen();
		// The DUNE MAP popup goes 1000 ticks after the view opened (seg000:5c03).
		if (_mode == kMap && _map && _map->caption() && now - _map->captionStart() >= MapScreen::kCaptionMillis) {
			_map->setCaption(false);
			drawMapScreen();
		}
	}
	if (_mode == kBook && _bookCredits) {
		// 1779 pixels: the last line's gap over, the task ends (CS:0b70).
		const int scroll = (int)MIN<uint32>((_system->getMillis() - _bookCreditsStart) / 30, 1779);
		if (scroll != _bookCreditsScroll) {
			_bookCreditsScroll = scroll;
			drawBookCredits();
			_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
			_system->updateScreen();
		}
	}
	if (_mode == kTalk && _visionDream && !isFastCapture()) {
		const uint32 now = _system->getMillis();
		// The hold is time the game ran. A phone that put the game aside, or
		// ScummVM's own menu, must not end the dream unheard and unread.
		if (now - _dreamSeen > 100) {
			const uint32 away = now - _dreamSeen - 100;
			_dreamStart += away;
			_dreamUntil += away;
		}
		_dreamSeen = now;
		if (now >= _dreamUntil) {
			endDream();
			return;
		}
		applyDreamPalette(now, false);
	}
	if (_mode == kMirror) {
		updateMirror(_system->getMillis());
		return;
	}
	if (_mode != kTalk || !_talkSheet)
		return;
	if (!_talkAnimating) {
		updatePortraitIdle(_system->getMillis());
		return;
	}
	const uint32 elapsed = _system->getMillis() - _talkStart;
	const uint count = _talkSheet->animationFrameCount(_talkAnimation);
	const uint frame = elapsed * 12 / 1000;
	if (_talkFirstFrame + frame >= count) {
		_talkAnimating = false;
		_talkFrame = 0;
		_talkStart = _system->getMillis();
	} else if (frame == _talkFrame) {
		return;
	} else {
		_talkFrame = frame;
	}
	drawTalk();
}

void GameScreen::drawPortrait(Sprite &sheet, uint animation, uint frame) {
	sheet.setPalette();
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	if (_world.amiga())
		amigaMirrorUiColours(_system);
	if (!sheet.drawAnimationFrame(animation, frame, _surface.surfacePtr(), 0, 0) &&
			!sheet.drawAnimationFrame(0, 0, _surface.surfacePtr(), 0, 0))
		sheet.drawFrame(0, _surface.surfacePtr(), 0, 0);
}

void GameScreen::dropPortrait() {
	delete _lingerSheet;
	_lingerSheet = nullptr;
	_lingerUnseen = false;
	_lingerVoiced = false;
}

void GameScreen::drawTalkFigure() {
	// The CD's strip (mode 0 or 2 with a voice) is no balloon, whatever the descriptors.
	const bool descriptorBalloon = usesDescriptorBalloon() && (usesFloppyBalloon() || _lineForm == kFormBalloon);
	if (descriptorBalloon && _talkLine < _talkLines.size()) {
		const uint count = MIN<uint>(bubbleLines(), _talkLines.size() - _talkLine);
		// DOS uses the portrait palette's ink 240 in voice-mode balloons; the
		// CD's balloon is in ink 0 (capture bal-leto-1).
		drawBubble(_talkLines, _talkLine, count, _talkBox, _world.floppy() ? 240 : 0, kFloppyBalloonLeftMargin);
	}
	if (_faceVoiced && _faceSheet) {
		// The voice's face: the picture held, its mouth as drawn last.
		_faceSheet->setPalette();
		const byte black[3] = { 0, 0, 0 };
		_system->getPaletteManager()->setPalette(black, 0, 1);
		_voiceFace.draw(*_surface.surfacePtr());
	} else if (_talkSheet) {
		drawPortrait(*_talkSheet, _talkAnimating ? _talkAnimation : talkRestSet(),
				_talkAnimating ? _talkFirstFrame + _talkFrame : _talkFace.frame);
	}
	if (_lineForm != kFormBalloon) {
		// The DOS CD lays out the page itself: a carriage return ends a line
		// (8e39). The Sega CD keeps the lines joined, as before.
		Common::String text;
		if (_world.segaCd()) {
			for (uint i = 0; i < _talkLines.size(); ++i)
				text += (i ? " " : "") + _talkLines[i];
		} else if (!_talkLines.empty()) {
			text = _talkLastPage;
		}
		drawDreamSubtitle(text, !_world.segaCd());
		const int place = _visionDream ? _dreamPlace : _insetPlace;
		if (place >= 0)
			drawPlaceInset((uint)place);
	} else if (!descriptorBalloon && _talkLine < _talkLines.size()) {
		const uint count = MIN<uint>(bubbleLines(), _talkLines.size() - _talkLine);
		drawBubble(_talkLines, _talkLine, count, _talkBox, _visionDream ? 240 : 0, _visionDream ? 3 : 12);
	}
}

void GameScreen::drawTalk() {
	if (_visionDream) {
		// vision_dream_backdrop (CD 2c9a, floppy 2f54): VIS.HSQ over the view
		// with its palette (0, 128-191, 240-254) kept: the CD's clouds are one
		// picture (sprite 0), the floppy's five layers (sprites 0-4).
		_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
		_panel.applyPalette();
		if (!_world.floppy() && _dreamPlace >= 0) {
			if (!_map)
				_map = new MapScreen(_system, _resources, _log, _world);
			_map->loadWindowData();
			_map->applyPalette(); // the inset's map colours (action 13)
		}
		Common::Array<byte> data;
		if (_resources.load("VIS.HSQ", data)) {
			Sprite vis(_system, data);
			vis.setPalette();
			const uint layers = _world.floppy() ? MIN<uint>(5, vis.frameCount()) : 1;
			for (uint i = 0; i < layers; ++i)
				vis.drawFrame(i, _surface.surfacePtr(), 0, 0);
		}
		if (!_dreamPaletteValid) {
			_system->getPaletteManager()->grabPalette(_dreamPalette, 128, 64);
			_dreamPaletteValid = true;
		}
		applyDreamPalette(_system->getMillis(), true);
		const byte black[3] = { 0, 0, 0 };
		_system->getPaletteManager()->setPalette(black, 0, 1);
	} else if (_cabinView) {
		drawCabin();
	} else {
		// DOS zooms the empty room around an ordinary speaker's standing
		// position. The CD uses the same backdrop during scripted speeches.
		const bool emptyBackdrop = !_talkEnded &&
				((_talkKind == kTalkNormal && !_world.amiga()) || (_talkKind == kTalkScene && !_world.floppy()));
		composeView(!emptyBackdrop);
		// Floppy 3d68, CD 3af9, takes the people out only to zoom, and returns
		// at 3d90 (3b21) for a speaker without a marker (a follower): the room
		// stays as it is behind the portrait. In a battle it jumps at once to
		// c335 (c43e), which only shows the view (3d6d-3d6f). The engine's
		// battle and desert views are the same with or without people, so they
		// are not redrawn. The CD's scripted speeches keep the empty room.
		if (emptyBackdrop && _world.dos() && _talkKind == kTalkNormal && !_battle && !_desert && _talkZoom.x < 0 &&
				(_talkWho >= ARRAYSIZE(_personPos) || _personPos[_talkWho].x < 0))
			composeView(true);
	}
	if (!_talkEnded) {
		// While a line is spoken the view zooms twice onto the speaker (the
		// room pixel-doubled, as the recording shows), the portrait comes up
		// on the left and the line sits in a balloon.
		// zoom_room_to_dialogue_speaker (CD 3af9-3b55, floppy 3d80-3dc4, the
		// same code): the speaker's anchor (the character part's position
		// recorded as the room is drawn, CD ds:47f8/47fa) clamped to 0xf0 and
		// 0x71 is the top-left of an 80x38 window, zoomed 4x (vga_zoom,
		// bp = 6) over the view; no anchor, no zoom (3b21).
		Common::Point p = _talkWho < ARRAYSIZE(_personPos) ? _personPos[_talkWho] : Common::Point(-1, -1);
		if (_talkKind == kTalkComm && !_world.amiga()) {
			// A COMM message zooms round the sender's face in the console.
			// The enlarged room is without the face (the captures of day
			// three show none behind the portrait).
			const Common::Point face = commFacePosition(_talkWho);
			if (face.x >= 0)
				p = face;
		}
		// Floppy 3d68 zooms once a talk (3d72: bit 7 of ds:42fb, set at 3d97,
		// cleared as the menu closes), so the picture stays when an accepted
		// recruitment turns the menu to the new chief (a0f6-a10c). The CD's
		// code reads the same (3b03, ds:47a4), but its captures of day one
		// show the view enlarged again on the new chief.
		if (_world.dosFloppy()) {
			if (_talkZoom.x >= 0)
				p = _talkZoom;
			else if (p.x >= 0 && p.y >= 0)
				_talkZoom = p;
		}
		if (!_visionDream && !_cabinView && p.x >= 0 && p.y >= 0)
			_talkZoomed = true;
		if (!_visionDream && !_cabinView && _world.amiga()) {
		// The Amiga's zoom is not traced (no capture): the engine's earlier
		// 2x round the speaker stays there.
		const Common::Point q = p.x >= 0 ? p : Common::Point(160, 60);
		const int x0 = CLIP<int>(q.x + 12 - 80, 0, 160), y0 = CLIP<int>(q.y + 20 - 38, 0, 76);
		Graphics::ManagedSurface copy;
		copy.create(320, 152, Graphics::PixelFormat::createFormatCLUT8());
		copy.blitFrom(*_surface.surfacePtr(), Common::Rect(0, 0, 320, 152), Common::Point(0, 0));
		for (int y = 0; y < 152; ++y) {
			const byte *src = (const byte *)copy.getBasePtr(x0, y0 + y / 2);
			byte *dst = (byte *)_surface.getBasePtr(0, y);
			for (int x = 0; x < 320; ++x)
				dst[x] = src[x / 2];
		}
		copy.free();
		} else if (!_visionDream && !_cabinView && p.x >= 0 && p.y >= 0) {
		const int x0 = MIN<int>(p.x, 0xf0), y0 = MIN<int>(p.y, 0x71);
		const Common::String zoom = Common::String::format("Talk: zoom on person %u, anchor (%d, %d), window (%d, %d)", _talkWho, p.x, p.y, x0, y0);
		if (zoom != _lastZoom) {
			_lastZoom = zoom;
			_log.line(zoom);
		}
		Graphics::ManagedSurface copy;
		copy.create(320, 152, Graphics::PixelFormat::createFormatCLUT8());
		copy.blitFrom(*_surface.surfacePtr(), Common::Rect(0, 0, 320, 152), Common::Point(0, 0));
		for (int y = 0; y < 152; ++y) {
			const byte *src = (const byte *)copy.getBasePtr(x0, MIN<int>(y0 + y / 4, 151));
			byte *dst = (byte *)_surface.getBasePtr(0, y);
			for (int x = 0; x < 320; ++x)
				dst[x] = src[x / 4];
		}
		copy.free();
		}
		if (_faceStart && _voicePrepared)
			beginVoiceFace();
		if (_faceVoiced) {
			// For the mouth's later pictures: the view under the figure.
			_talkBackdrop.resize(320 * 200);
			for (uint y = 0; y < 200; ++y)
				memcpy(_talkBackdrop.data() + y * 320, _surface.getBasePtr(0, y), 320);
		}
		drawTalkFigure();
	}
	setTalkRows();
	applySpeechRow();
	// The recordings keep the room's exits lit while someone talks; a
	// scripted scene's lines show the compass dark (sceneCompassDark()).
	bool exits[4] = { false, false, false, false };
	bool canLeave = false;
	roomNav(exits, canLeave);
	if (sceneCompassDark())
		_panel.setNavMode(Panel::kNavBlank);
	if (_cabinView) {
		// menu_go_towards_this_place (floppy ds:2618, CD ds:1f92): GO TOWARDS
		// THIS PLACE, and " WHAT ? " on the CD; the flight already homes on
		// the place, so the compass is dark. The Harkonnen-zone warning's
		// menu (floppy ds:2620, CD ds:1f9e): CHANGE DESTINATION, IGNORE
		// WARNING, and on the CD " WHAT ? ", lit while a companion speaks
		// (CD 357c).
		RowAction actions[Panel::kCommandRows] = { kRowNone, kRowNone, kRowNone };
		int arguments[Panel::kCommandRows] = { 0, 0, 0 };
		uint16 commands[Panel::kCommandRows];
		uint count = 0;
		if (_cabinWarning) {
			commands[count++] = _panel.findCommand("CHANGE DESTINATION");
			commands[count++] = _panel.findCommand("IGNORE WARNING");
		} else {
			commands[count++] = _panel.findCommand("GO TOWARDS THIS PLACE");
		}
		if (!_world.floppy() && _panel.findCommand("\" WHAT ? \"") != 0xffff)
			commands[count++] = _panel.findCommand("\" WHAT ? \"");
		setRows(actions, arguments, commands, count);
		for (uint d = 0; d < 4; ++d)
			exits[d] = false;
		_panel.setNavMode(Panel::kNavBlank);
	}
	_panel.setLeftPanel(Panel::kLeftBook);
	_panel.setCompanions(_world.companion(0), _world.companion(1));
	for (uint d = 0; d < 4; ++d)
		_talkExits[d] = exits[d];
	_panel.draw(_surface, exits, highlightedTalkRow(), -1, day());
	debugOverlay(*_surface.surfacePtr());
	_dreamClean.clear();
	if (_visionDream && _world.dos() && !isFastCapture()) {
		_dreamClean.resize(320 * 148);
		for (int y = 0; y < 148; ++y)
			memcpy(_dreamClean.data() + y * 320, _surface.getBasePtr(0, y), 320);
	}
	if (_deferDreamPresentation)
		return;
	// A talk folds its menu in when it opens (floppy 9bb6-9c13, then 9fa4
	// -> cce4; CD 90bd) and when a later line changes the verbs (a bargain,
	// a rally: aa41, 6a78). A scene's and a dream's lines do not.
	const bool ordinary = (_talkKind == kTalkNormal || _talkKind == kTalkComm) && !_sceneActive && !_visionDream;
	if (ordinary && (_talkOpening || (_screenOwner == kPanelTalk && panelRowsChanged())))
		requestPanelFold();
	_talkOpening = false;
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	presentDreamWave();
	presentPanel(kPanelTalk);
}

bool GameScreen::touchScreen() const {
	if (ConfMan.hasKey("dune_touchscreen") && ConfMan.getBool("dune_touchscreen"))
		return true;
	return _system->hasFeature(OSystem::kFeatureTouchscreen);
}

bool GameScreen::sceneCompassDark() const {
	// The DOS programs draw the compass dark only when the scene draws a room
	// with its panel, so the line it starts over (floppy CS:1b06), a talk
	// that is its first step and the kiss's shots leave it as it was. The
	// Amiga and the Sega CD blank it for the whole scene, as before.
	return _sceneActive && (_sceneCompassDrawn || !_world.dos());
}

int GameScreen::highlightedTalkRow() const {
	if (_sceneActive && _rowActions[0] == kRowContinue)
		return _sceneContinueLit ? 0 : -1;
	if (_world.amiga())
		return -1;
	// A DOS release's mouse lights Panel::hoverRow(), which the pointer sets;
	// here only a touch screen lights the tapped row. The Sega CD keeps the
	// row under the pointer of its talks, as before.
	if (_world.dos() && !touchScreen())
		return -1;
	int row, arrow;
	_panel.hitTest(_talkPointer.x, _talkPointer.y, row, arrow);
	return row;
}

int GameScreen::mouseHoverRow() const {
	if (!commandRowsLight())
		return -1;
	// The pointer of the last event polled: a flight or a video reads events
	// too, and _talkPointer keeps only those handleEvent() saw.
	const Common::Point pointer = duneMousePosition();
	return _panel.enabledRowAt(pointer.x, pointer.y);
}

void GameScreen::hoverInLoop(const Common::Event &event) {
	if (event.type != Common::EVENT_MOUSEMOVE && event.type != Common::EVENT_LBUTTONDOWN)
		return;
	hoverCommandRow(event.mouse.x, event.mouse.y);
	_system->updateScreen();
}

bool GameScreen::commandRowsLight() const {
	// Every row menu of the command box lights under the pointer (floppy
	// cff3-d04f, CD d5b1-d60a): rooms, talks, the book, the menus, the map's,
	// the troop's, a flight's and the night battle's. A game over keeps its own
	// row (endingRowAt); during a CD scene the " Continue..." row blinks in the
	// pointer's place (CD d515); a dream has no rows.
	return _world.dos() && !touchScreen() && !_ending && !(_sceneActive && !_world.floppy()) && !_visionDream &&
			!_deferDreamPresentation;
}

void GameScreen::setPanelRows(const uint16 *rows) {
	if (_panel.setCommandRows(rows, Panel::kCommandRows))
		_panel.setHoverRow(mouseHoverRow());
}

void GameScreen::hoverCommandRow(int x, int y) {
	if (!commandRowsLight())
		return;
	const int row = _panel.enabledRowAt(x, y);
	const int previous = _panel.hoverRow();
	if (row == previous)
		return;
	// The row left goes back to its own state and the row entered is lit
	// (floppy d01f-d04f: the old row is drawn as it is, the new one with
	// the lit bit); a greyed or empty row lights nothing.
	_panel.setHoverRow(row);
	for (int changed : { previous, row }) {
		if (changed < 0)
			continue;
		_panel.drawCommandRow(_surface, (uint)changed);
		const int top = Panel::commandRowTop((uint)changed);
		_system->copyRectToScreen(_surface.getBasePtr(92, top), _surface.pitch, 92, top, 136, 8);
	}
	// No present here: the main loop calls updateScreen() every frame, and an
	// extra present in the middle of a spiral moved its frames (evening e00).
	if (row >= 0)
		_log.line(Common::String::format("Command: row %d lit under the pointer", row));
}

void GameScreen::endDream() {
	// 2c66-2c8f (floppy 2f2b-2f49): the shimmer stops, ds:ea = 0xff, the CD
	// sets ds:E8 = 10 at once, and the room comes back by itself
	// (ui_present_room_screen, al = 6).
	_log.line("Vision: the dream ends, back to the room");
	if (!_world.floppy()) {
		_state.setB(GameState::kHeadIndex, Panel::kHeadFacing);
		_panel.setHeadIndex(Panel::kHeadFacing);
	}
	const bool mosaic = dreamMosaic() && !_quitRequested;
	Common::Array<byte> oldFrame;
	byte oldPalette[256 * 3], newPalette[256 * 3];
	if (mosaic) {
		grabScreen(oldFrame);
		_system->getPaletteManager()->grabPalette(oldPalette, 0, 256);
		_holdPresent = true;
	}
	_dreamPaletteValid = false;
	_dreamClean.clear();
	// The room's present is the drawer of effect 6: no dissolve of its own.
	_outerTransition = true;
	endConversation();
	_outerTransition = false;
	if (!mosaic)
		return;
	_holdPresent = false;
	_system->getPaletteManager()->grabPalette(newPalette, 0, 256);
	playDreamMosaic(oldFrame, oldPalette, newPalette, false);
}

void GameScreen::presentDreamWave() {
	// Video effect 0x0a on (8,0)-(312,148) every 6 ticks (CD 2cc7 with the
	// rectangle at ds:1478, floppy 2f8e/ds:1485; DNVGA 3500, DUNEVGA 3356):
	// 116 rows of one wave, each copied from the picture shifted right by the
	// driver's table (DNVGA 3487, DUNEVGA 32dd; runs of shift and rows), the
	// wave starting a row lower at each step, in a period of the 148 rows.
	static const int8 kWave[][2] = {
		{ 1, 9 }, { 2, 7 }, { 3, 6 }, { 4, 6 }, { 5, 9 }, { 4, 7 }, { 3, 6 }, { 2, 5 }, { 1, 4 }, { 0, 3 },
		{ -1, 3 }, { -2, 4 }, { -3, 5 }, { -4, 6 }, { -5, 9 }, { -4, 6 }, { -3, 6 }, { -2, 7 }, { -1, 8 } };
	if (_dreamClean.size() != 320 * 148)
		return;
	Common::Array<byte> view(_dreamClean);
	uint row = _dreamStep % 148;
	for (uint run = 0; run < ARRAYSIZE(kWave); ++run)
		for (int n = 0; n < kWave[run][1]; ++n, row = (row + 1) % 148)
			memcpy(view.data() + row * 320 + 8 + kWave[run][0], _dreamClean.data() + row * 320 + 8, 304);
	_system->copyRectToScreen(view.data(), 320, 0, 0, 320, 148);
}

void GameScreen::applyDreamPalette(uint32 now, bool force) {
	// The shimmer (effect 0x0a every 6 ticks): colour 128 + i shows VIS's
	// 128 + (i + step) mod 64 (measured on Spice86, captures/cd-dream).
	if (!_dreamPaletteValid)
		return;
	const uint step = isFastCapture() ? 0 : (uint)(((now - _dreamStart) * 1000u / 4993u) / 6u);
	if (step == _dreamStep && !force)
		return;
	_dreamStep = step;
	byte rotated[64 * 3];
	for (uint i = 0; i < 64; ++i)
		memcpy(rotated + 3 * i, _dreamPalette + 3 * ((i + step) % 64), 3);
	_system->getPaletteManager()->setPalette(rotated, 128, 64);
	if (!force) {
		presentDreamWave();
		_system->updateScreen();
	}
}

void GameScreen::drawDreamSubtitle(const Common::String &text, bool dosRules) {
	// voice_subtitle_mode 0 (subtitle_setup_layout, CD 8d62): the strip
	// ds:223c, 320 wide with 16-pixel side pads, justified (flags 1), the
	// 9-row font in colour 15 with a one-pixel outline, placed
	// so that it ends at y 0x92 (loc_09025): the last line's top at y 136.
	// layout_subtitle_lines (8e16): each word takes its width and a 6-pixel
	// gap from the 288-pixel budget; a line's leftover spreads over its gaps
	// (commit_line: leftover / gaps + 6, the remainder one pixel each from
	// the first gap). On the DOS CD (dosRules) the last line and a line ended
	// by a carriage return keep plain 6-pixel gaps before the test, and no
	// line is justified when any would need gaps of 0x1e or more (8df0); the
	// Sega CD keeps its old order.
	// The original's colours 15 (63,63,63) and 8 (14,10,12) are taken by
	// their nearest match in the palette on screen. The engine's text
	// origin sits one pixel left of the original's pen (captures/cd-dream,
	// cd-speedrun-day1 sp-20: the ink from x 16).
	Common::Array<SubtitleLine> lines;
	layoutSubtitleLines(_panel, text, 320 - 16 - 16, dosRules, lines);

	// The speaking portrait outlines the glyphs with its palette entry 240.
	// The vision uses its own palette and outline colour.
	const byte ink = 15, outline = _visionDream ? 8 : 240;
	const int count = (int)lines.size();
	static const int8 kAround[4][2] = { { -1, 0 }, { 1, 0 }, { 0, -1 }, { 0, 1 } };
	for (int i = 0; i < count; ++i) {
		int pad = lines[i].pad;
		int x = 16;
		const int y = 136 - 10 * (count - 1 - i);
		for (uint w = 0; w < lines[i].words.size(); ++w) {
			if (w) {
				int advance = lines[i].advance;
				if (pad > 0) {
					++advance;
					--pad;
				}
				x += advance;
			}
			const char *t = lines[i].words[w].c_str();
			for (uint k = 0; k < 4; ++k)
				_panel.drawText(_surface, t, x + kAround[k][0], y + kAround[k][1], outline, false);
			_panel.drawText(_surface, t, x, y, ink, false);
			x += _panel.textWidth(t, false);
		}
	}
}

void GameScreen::drawPlaceInset(uint place) {
	// callback_event_dialogue_line_0d (CD seg000:a28e): unless the line is in
	// a balloon (ds:28E7 == 1) or the place is Paul's, a window on the map
	// round the line's place (ds:47E6): PALPLAN.HSQ sprite 7 at 168,23, the
	// map 176,32 to 288,88 centred on the place (5b55, map_draw_zoomed_globe),
	// its markers (5dce), ICONES 0x36 over the place (62fe).
	if (_voiceMode == 1 || place == _world.currentLocation() || _desert)
		return;
	if (!_map)
		_map = new MapScreen(_system, _resources, _log, _world);
	// Drawn with the talk's figure, so at every change of the mouth: kept.
	if (!_planSheet.empty() || _resources.load("PALPLAN.HSQ", _planSheet))
		Sprite(_system, _planSheet).drawFrame(7, _surface.surfacePtr(), 168, 23);
	syncMapPaul();
	const Common::Rect window(176, 32, 288, 88);
	const Location l = _world.location(place);
	_map->drawZoomedWindow(_surface, window, l.longitude, l.latitude, false);
	_map->drawWindowMarkers(_surface, window, l.longitude, l.latitude, _panel);
	int x, y;
	uint16 w, h;
	if (_map->windowProject(window, l.longitude, l.latitude, l.longitude, l.latitude, x, y) && _panel.iconSize(0x36, w, h))
		_panel.drawIcon(_surface, 0x36, x, y - (int)h);
}

void GameScreen::drawBubble(const Common::Array<Common::String> &lines, uint first, uint count, const Common::Rect &box,
		byte ink, int pad) {
	// The balloon is ICONES 0x1c (33x29) tiled over the rect; the text is
	// justified as layout_subtitle_lines does (the spare width shared out
	// between the words, the last line of a paragraph left alone) and
	// centred vertically.
	const bool floppyBalloon = usesDescriptorBalloon();
	if (_world.amiga()) {
		// The Amiga's balloon is a plain box in colour 16 (0xa9b in every
		// character sheet) with the text in colour 29 (dark red), as the
		// recording shows.
		_surface.fillRect(box, 16);
		ink = 29;
	} else {
		Graphics::Surface area = _surface.surfacePtr()->getSubArea(box);
		Graphics::ManagedSurface tiles;
		tiles.create(box.width(), box.height(), Graphics::PixelFormat::createFormatCLUT8());
		for (int y = 0; y < box.height(); y += 29)
			for (int x = 0; x < box.width(); x += 33)
				_panel.drawIcon(tiles, 0x1c, x, y);
		area.copyRectToSurface(*tiles.surfacePtr(), 0, 0, Common::Rect(0, 0, box.width(), box.height()));
		tiles.free();
	}
	const int lineHeight = 10;
	// Centred; a page taller than the balloon starts at its top (CS:9763-9767
	// clamps the spare height at zero).
	int y = box.top + MAX(0, (box.height() - (int)count * lineHeight) / 2);
	for (uint i = first; i < first + count && i < lines.size(); ++i, y += lineHeight) {
		Common::String line = lines[i];
		const bool paragraphEnd = !line.empty() && line.lastChar() == '\x01';
		if (paragraphEnd)
			line.deleteLastChar();
		Common::Array<Common::String> words;
		Common::String word;
		for (uint k = 0; k <= line.size(); ++k) {
			if (k == line.size() || line[k] == ' ') {
				if (!word.empty())
					words.push_back(word);
				word.clear();
			} else {
				word += line[k];
			}
		}
		int space = _panel.textWidth(" ", false) + 1;
		uint remainder = 0;
		if (floppyBalloon) {
			space = _talkGaps[i].advance;
			remainder = _talkGaps[i].remainder;
		} else if (i + 1 < lines.size() && !paragraphEnd && words.size() > 1) {
			int used = 0;
			for (uint k = 0; k < words.size(); ++k)
				used += _panel.textWidth(words[k].c_str(), false);
			space = MAX(3, (box.width() - 2 * pad - used) / (int)(words.size() - 1));
		}
		int x = box.left + pad;
		for (uint k = 0; k < words.size(); ++k) {
			_panel.drawText(_surface, words[k].c_str(), x, y, ink, false);
			x += _panel.textWidth(words[k].c_str(), false) + space;
			if (k < remainder)
				++x;
		}
	}
}

bool GameScreen::overpowerVerb() const {
	// Floppy CS:9bb6-9bd0, CD seg000:90bd-90d7, read when the talk's menu is
	// built (floppy from 9ee7 as the talk opens and from a10c after an
	// accepted recruitment, nowhere else; CD from 9409 and 964f): the speaker
	// is not the captain, the captain stands in the room (ds:12 bit 12) and
	// is not overpowered (ds:10a7 bit 4).
	return _world.dos() && _talkWho != World::kCaptain && !_world.captainOverpowered() &&
			(_state.w(GameState::kPersonsInRoom) & (1 << World::kCaptain));
}

void GameScreen::setTalkRows() {
	// setup_npc_dialogue_menu: " TALK TO ME ", the speaker's verb, STOP TALKING.
	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows];
	uint16 commands[Panel::kCommandRows];
	uint count = 0;
	auto add = [&](RowAction action, const char *text, int argument = 0) {
		const uint16 id = _panel.findCommand(text);
		if (count < Panel::kCommandRows && id != 0xffff) {
			actions[count] = action;
			arguments[count] = argument;
			commands[count] = id;
			++count;
		}
	};
	if (_talkBargain) {
		// menu ds:1ffe: ARGUE (seg000:2453), ACCEPT (241a), REFUSE (2432), WHAT ?
		add(kRowBargain, "ARGUE", 3);
		add(kRowBargain, "ACCEPT", 1);
		add(kRowBargain, "REFUSE", 2);
		add(kRowWhat, "\" WHAT ? \"");
		setRows(actions, arguments, commands, count);
		return;
	}
	if (_visionDream) {
		// The dream blanks the verbs (CD 2c52-2c5a, floppy 2f17-2f1f).
		setRows(actions, arguments, commands, 0);
		return;
	}
	if (_talkKind == kTalkScene || _talkKind == kTalkVision) {
		// menu ds:1fae: " Continue..." and WHAT ?
		add(kRowContinue, " Continue...");
		add(kRowWhat, "\" WHAT ? \"");
		setRows(actions, arguments, commands, count);
		return;
	}
	if (_talkKind == kTalkComm) {
		// menu ds:1ff2: " Viewed" and WHAT ?
		add(kRowViewed, " Viewed");
		add(kRowWhat, "\" WHAT ? \"");
		setRows(actions, arguments, commands, count);
		return;
	}
	add(kRowTalkMore, "\" TALK TO ME \"");
	// Floppy CS:9bb6-9bd0, CD seg000:90bd-90d7: while the Harkonnen captain
	// stands in the room and is not overpowered, every other speaker's verb is
	// " OVERPOWER THE PRISONER " (COMMAND id floppy 0x92, callback a048; CD
	// 0x9c, 9584); the captain himself keeps the companion verb. The original
	// builds this menu when the talk opens, so the verb stays after the threat
	// has succeeded (overpowerVerb). The Amiga and the Sega CD are not read
	// and keep the verb in the captain's own menu.
	const bool dos = _world.dos();
	if (dos && _talkOverpower) {
		add(kRowOverpower, "\" OVERPOWER THE PRISONER \"");
	} else if (_talkWho == World::kFremen) {
		// Floppy CS:9be0-9bed, CD seg000:90e7-90f4, select the next COMMAND
		// entry when Paul's met-Stilgar flag is set; both commands use the
		// same callback.
		const bool ralliedVerb = _world.dos() && (_state.b(World::kPaulEvents) & 0x10);
		add(kRowWorkForMe, ralliedVerb ? "\" RALLY ME \"" : "\" WORK FOR ME \"");
	} else if (_talkWho >= World::kFremenChief)
		add(kRowGiveOrders, "GIVE ORDERS TO TROOP");
	else if (!dos && _talkWho == World::kCaptain && !_world.captainOverpowered() &&
			_world.captainTroop(_world.currentLocation()))
		add(kRowOverpower, "\" OVERPOWER THE PRISONER \"");
	else if (_talkWho < World::kFremen && _talkWho != 0) { // not the Duke in the palace
		const bool staying = _world.floppy() || _world.dos() ? _talkCompanionWasFollowing :
				(_state.w(GameState::kPersonsWith) & (1 << _talkWho)) != 0;
		add(kRowCompanion, staying ? "\" STAY HERE \"" : "\" COME WITH ME \"");
	} else if (_talkWho == 0)
		add(kRowCompanion, "\" COME WITH ME \"");
	// The CD's menu_NPC_actions (setup_npc_dialogue_menu, 90bd-9118) keeps
	// " WHAT ? " (the last line again, 9ed5) before STOP TALKING; the
	// floppy's has no such record (its COMMAND1 has no " WHAT ? ").
	add(kRowWhat, "\" WHAT ? \"");
	add(kRowStopTalking, "STOP TALKING");
	setRows(actions, arguments, commands, count);
}
// ---- The book ---------------------------------------------------------------

void GameScreen::openBook() {
	stopVoice("book");
	if (!loadDialogue()) {
		showStatus("Dune: dialogue data missing");
		return;
	}
	if (!_book)
		_book = new Book(_system, _resources, _log, _panel, *_sentences, *_dialogue, *_conditions, _state);
	if (!_book->open()) {
		showStatus("Dune: BOOK.HSQ missing");
		return;
	}
	headDown("book"); // THE BOOK (CD aee1, floppy ae77)
	_mode = kBook;
	_bookPastEnd = false;
	_bookCredits = false;
	debugSetScene("book/cover");
	_log.line("Book: opened");
	drawBook();
	dumpScreen(_system, "book-cover");
}

void GameScreen::bookAction(BookAction action, int row) {
	if (_mode != kBook || !_book)
		return;
	const bool cover = _book->onCover();
	const uint page = _book->page();
	bool forward = true;
	switch (action) {
	case kBookTopic:
		// Inside the book a topic first turns back to the cover.
		stopBookCredits(); // CS:af28
		if (!cover) {
			_book->showCover();
			turnBookPage(false);
		}
		_book->setTopic((uint)row);
		_bookPastEnd = false;
		break;
	case kBookNext: {
		if (_bookPastEnd)
			return; // nothing lies past the end (ds:c6 bit 2)
		const bool credits = _book->nextPage();
		if (credits || (_world.dos() && !_world.amiga() && !cover && _book->page() == page)) {
			// One more turn (floppy afbe-afc8, CD b011-b01b): the CD curls
			// over the same page and plays its credits, the floppy curls to
			// the credits picture and rolls them.
			_bookPastEnd = true;
			const bool floppyCredits = _world.floppy() && !_world.amiga();
			if (floppyCredits)
				startBookCredits();
			turnBookPage(true);
			if (floppyCredits)
				_bookCreditsStart = _system->getMillis(); // the roll waits out the curl
			if (credits)
				playBookVideo("CREDITS.HNM");
			return;
		}
		break;
	}
	case kBookPrevious:
		forward = false;
		if (_bookPastEnd) {
			_bookPastEnd = false; // back to the last page (af80-af87)
			stopBookCredits();
			break;
		}
		_book->previousPage();
		if (_book->onCover() == cover && _book->page() == page)
			return; // the cover, or a book without one: nothing before it
		break;
	}
	debugSetScene(Common::String::format("book/topic-%u/page-%u", _book->topic(), _book->page() + 1));
	turnBookPage(forward);
	dumpScreen(_system, Common::String::format("book-topic-%u-page-%u", _book->topic(), _book->page() + 1).c_str());
}

void GameScreen::turnBookPage(bool forward) {
	if (!_world.dos() || _world.amiga() || _world.segaCd() || (isFastCapture() && !isRecording()) || _quitRequested) {
		drawBook();
		return;
	}
	Common::Array<byte> screen;
	grabScreen(screen);
	beginBlockingInput();
	// The open book on the panel flips: ICONES 10 and 11 at (27, 158), ten
	// ticks each, the other way round going back.
	for (uint i = 0; i < 2 && !_quitRequested; ++i) {
		_panel.drawIcon(_surface, forward == (i == 0) ? 10 : 11, 27, 158);
		_system->copyRectToScreen(_surface.getBasePtr(27, 158), _surface.pitch, 27, 158, 31, 29);
		_system->updateScreen();
		recordFrame(_system, 50);
		waitPanelTransition(10 * 4993 / 1000);
	}
	_system->copyRectToScreen(screen.data() + 158 * 320 + 27, 320, 27, 158, 31, 29);
	composeBook(); // the new page, not shown yet
	const char *effect = _world.floppy() ? "SD2.HSQ" : "SN2.HSQ";
	_log.line(Common::String::format("Book: the page turns %s (%s)", forward ? "forward" : "back", effect));
	Common::Array<byte> sound;
	if (_resources.load(effect, sound))
		_pageSound.playVOC(sound);

	Common::Array<byte> view(screen.data(), 320 * 152), target(320 * 152), turned(320 * 152);
	for (uint y = 0; y < 152; ++y)
		memcpy(target.data() + y * 320, _surface.getBasePtr(0, y), 320);
	pageCurlBack(turned.data(), forward ? view.data() : target.data());
	// One step each retrace; the steps go by the clock.
	const uint32 start = _system->getMillis();
	uint done = 0;
	while (done < kPageCurlSteps && !_quitRequested) {
		const uint due = MIN<uint>((_system->getMillis() - start) * 70 / 1000 + 1, kPageCurlSteps);
		bool drawn = false;
		while (done < due) {
			pageCurlStep(view.data(), turned.data(), target.data(), pageCurlPosition(done, forward), forward);
			drawn = true;
			++done;
			if (isRecording()) {
				_system->copyRectToScreen(view.data(), 320, 0, 0, 320, 152);
				recordFrame(_system, done * 1000 / 70 - (done - 1) * 1000 / 70);
			}
		}
		if (drawn) {
			_system->copyRectToScreen(view.data(), 320, 0, 0, 320, 152);
			_system->updateScreen();
		}
		waitPanelTransition(2);
	}
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	_system->updateScreen();
	recordFrame(_system, 1); // the new page, for check_dos_book_turn.py
	endBlockingInput();
}

void GameScreen::playBookVideo(const char *name) {
	// seg000:b1ee-b233: the video takes the screen, then the panel and the
	// page are drawn again. A tap or click ends it.
	Common::Array<byte> video;
	if (!_resources.load(name, video)) {
		_log.line(Common::String::format("Book: %s missing", name));
		return;
	}
	byte palette[256 * 3];
	_system->getPaletteManager()->grabPalette(palette, 0, 256);
	const bool music = _music && _music->isPlaying();
	if (music)
		_music->stop();
	HnmPlayer player(_system);
	const HnmPlayer::Result r = player.play(video, name, isFastCapture() ? 40 : -1);
	_log.line(Common::String::format("Book: %s played (result %d)", name, (int)r));
	_system->getPaletteManager()->setPalette(palette, 0, 256);
	if (music)
		playCurrentMusic();
	if (r == HnmPlayer::kQuit) {
		_quitRequested = true;
		return;
	}
	debugSetScene(Common::String::format("book/topic-%u/page-%u", _book->topic(), _book->page() + 1));
	drawBook();
}

void GameScreen::clickCdBook(int x, int y) {
	int row, arrow;
	const Panel::Action action = _panel.hitTest(x, y, row, arrow);
	// seg000:d6fe: a record holds x0 < x < x1, y0 < y <= y1; the first one wins.
	const auto in = [x, y](int x0, int y0, int x1, int y1) { return x > x0 && x < x1 && y > y0 && y <= y1; };
	// The panel's book record (24,155)-(69,176) is off while the book is open
	// (af26 copies table ds:1c56 over records 0-3; d75a puts it back), so
	// the two halves below turn over their whole height.
	if (action == Panel::kActionCommand && row >= 0) {
		if (row < (int)_book->topicCount())
			bookAction(kBookTopic, row);
		else
			closeBook();
	} else if (in(21, 161, 42, 186)) {
		bookAction(kBookPrevious); // the open book's left page (afc7)
	} else if (in(43, 161, 63, 186)) {
		bookAction(kBookNext); // its right page (afb5)
	} else if (in(0, 154, 92, 200) || in(255, 162, 295, 192)) {
		closeBook(); // the rest of the book's block, and the compass frame
	} else if (y < Panel::kTop) {
		if (_book->clip() && in(0, 4, 40, 46))
			playBookVideo(_book->clip()); // the film strip (record ds:1c28)
		else
			// Not in the original, where the page itself takes no click: the
			// engine keeps its finger-sized halves of the page for turning.
			bookAction(x < 160 ? kBookPrevious : kBookNext);
	}
}

void GameScreen::startBookCredits() {
	// Floppy CS:0a1f: behind the book the hour's sky and INTDS's sunset are
	// drawn, CREDITS is loaded, song 3 starts if the music plays at all, and a
	// task (0b06, every 6 ticks, 30 ms) rolls the credits up a pixel at a time.
	_bookCredits = true;
	_bookCreditsStart = _system->getMillis();
	_bookCreditsScroll = 0;
	Common::Array<byte> song;
	const bool playing = _musicOn && _music && _resources.load("WORMSUIT.HSQ", song) && _music->play(song);
	_log.line(Common::String::format("Book: the credits roll, WORMSUIT.HSQ %s", playing ? "started" : "not started"));
}

void GameScreen::stopBookCredits() {
	// Turning back (CS:af82-af8a), a topic (af28) and closing (b123) stop the
	// task; the game's own song comes back.
	if (!_bookCredits)
		return;
	_bookCredits = false;
	_log.line("Book: the credits stop");
	if (_musicOn)
		playCurrentMusic();
}

void GameScreen::drawBookCredits() {
	Common::Array<byte> creditsData, intdsData;
	if (!_resources.load("CREDITS.HSQ", creditsData) || !_resources.load("INTDS.HSQ", intdsData))
		return;
	Sprite credits(_system, creditsData), intds(_system, intdsData);
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	// CS:0810: the sky (3b13, its panel colours too), then each sheet's own.
	drawSky(_system, _resources, view, kSkyNarrow, 320, skyPalette(), true);
	intds.setPalette();
	credits.setPalette();
	intds.drawFrame(0, &view, 0, 60);
	// One pixel every 30 ms of the roll.
	drawFloppyProductionCredits(credits, view, (uint32)_bookCreditsScroll * 30);
}

void GameScreen::closeBook() {
	stopBookCredits();
	_panel.setBookOpen(false);
	_mode = kRoom;
	_log.line("Book: closed");
	if (_desert && _world.dos())
		showDesert();
	else
		showRoom(_world.room());
}

void GameScreen::drawBook() {
	composeBook();
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	_system->updateScreen();
}

void GameScreen::composeBook() {
	_book->draw(_surface);
	// The command box lists the topics; the chosen one shows pressed.
	uint16 rows[Panel::kCommandRows];
	for (uint i = 0; i < Panel::kCommandRows; ++i)
		rows[i] = _book->rowCommand(i);
	setPanelRows(rows);
	const bool floppyBook = _world.floppy() && !_world.amiga();
	const bool dosBook = floppyBook || _resources.dosCd();
	if (dosBook) {
		// Floppy CS:ae96-aebb, CD af00-af25, grey the topics that have no page.
		for (uint i = 1; i < _book->topicCount(); ++i)
			_panel.setRowDisabled(i, !_book->topicAvailable(i));
	}
	const bool cd = _resources.dosCd();
	_panel.setBookOpen(true, cd);
	if (cd) // the compass box holds its frame alone (record ds:1e60, ICONES 33)
		_panel.setNavMode(Panel::kNavRoom, false);
	const bool exits[4] = { false, false, false, false };
	_panel.draw(_surface, exits, _book->onCover() && !dosBook ? -1 : (int)_book->topic(), -1, day());
	if (_bookCredits)
		drawBookCredits();
	debugOverlay(*_surface.surfacePtr());
}

bool GameScreen::handleEvent(const Common::Event &event) {
	syncScreenByte();
	_foldRequested = false; // a fold asked for by an action that presented nothing
	if (duneDemoPlayback() && ConfMan.hasKey("dune_trace_demo_input") && ConfMan.getBool("dune_trace_demo_input") &&
			(event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_LBUTTONUP ||
			 event.type == Common::EVENT_RBUTTONDOWN || event.type == Common::EVENT_RBUTTONUP))
		_log.line(Common::String::format("DEM delivered mouse: type %u at %d,%d", (uint)event.type,
				event.mouse.x, event.mouse.y));
	if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
		return true;
	// The Water of Life waits for Stilgar's voice; no click goes past it (abd5).
	if (_mode == kTalk && _pendingWakeUp && _voiceActive && event.type != Common::EVENT_MOUSEMOVE)
		return false;
	// Floppy d532/d26e-d287 also re-arms the room's idle timer on mouse
	// button changes, including release; the DOS CD does the same (CD
	// db4c-db66, d87d-d897). Keep the Amiga and the Sega CD unchanged until
	// their input loops have been compared.
	const bool dosMouseEdge = _world.dos() &&
			(event.type == Common::EVENT_LBUTTONUP || event.type == Common::EVENT_RBUTTONDOWN ||
			 event.type == Common::EVENT_RBUTTONUP);
	if (event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_KEYDOWN || dosMouseEdge)
		_idleStart = _system->getMillis();
	if (event.type == Common::EVENT_MOUSEMOVE || event.type == Common::EVENT_LBUTTONDOWN ||
			event.type == Common::EVENT_RBUTTONDOWN) {
		const int previousRow = _mode == kTalk && !endingMenu() ? highlightedTalkRow() : -1;
		_talkPointer = event.mouse;
		if (event.type == Common::EVENT_MOUSEMOVE && _mode == kTalk && !endingMenu() && previousRow != highlightedTalkRow())
			drawTalk();
		if (event.type != Common::EVENT_RBUTTONDOWN)
			hoverCommandRow(event.mouse.x, event.mouse.y);
	}
	if (_ending) {
		if (endingMenu()) {
			// The floppy game-over menu (DS:270c): only a tap on a row acts;
			// a tap elsewhere leaves the plate up (the retained staged pair:
			// a click at (160,80) keeps it displayed). The lit row follows
			// the pointer, as the task menu redraws it (cecc).
			const int hover = touchScreen() ? -1 : endingRowAt(_talkPointer.x, _talkPointer.y);
			if (event.type == Common::EVENT_MOUSEMOVE) {
				if (hover != _endingHoverRow) {
					_endingHoverRow = hover;
					drawEnding();
				}
				return false;
			}
			if (event.type == Common::EVENT_LBUTTONDOWN) {
				const int row = endingRowAt(event.mouse.x, event.mouse.y);
				if (row >= 0) {
					_endingHoverRow = touchScreen() ? -1 : row;
					switch (_rowActions[row]) {
					case kRowRestart:
						_log.line("Ending: RESTART GAME");
						leaveGameOver();
						_ending = false;
						_endingCode = 0;
						_menu = kMenuNone;
						startNewGame();
						if (_musicOn)
							playCurrentMusic();
						break;
					case kRowLoadMenu:
						_log.line("Ending: LOAD GAME");
						_menu = kMenuLoad;
						_menuStatus = 0xffff;
						ensureSaves();
						drawEnding();
						break;
					case kRowExitGame:
						_log.line("Ending: EXIT GAME");
						_menu = kMenuQuit;
						drawEnding();
						break;
					case kRowLoadSlot:
						_log.line(Common::String::format("Ending: load slot %u", (uint)_rowArguments[row]));
						if (ensureSaves() && (uint)_rowArguments[row] < SaveGame::kSlots &&
								_saves->slotTime((uint)_rowArguments[row]) >= 0)
							leaveGameOver();
						if (loadSlot((uint)_rowArguments[row])) {
							_ending = false;
							_endingCode = 0;
							_menu = kMenuNone;
							_clockStart = 0;
							if (_musicOn)
								playCurrentMusic();
						} else {
							drawEnding();
						}
						break;
					case kRowMenuBack:
					case kRowCancelExit:
						// cd2b pops back to the game-over menu (DS:270c).
						_menu = kMenuNone;
						drawEnding();
						break;
					case kRowWhat:
						_log.line("Ending: WHAT ?");
						speakEndingCaption(); // 9ed5 -> 9efd
						break;
					case kRowConfirmExit:
						_log.line("Ending: exit confirmed");
						_quitRequested = true;
						break;
					default:
						break;
					}
				} else if (hover != _endingHoverRow) {
					_endingHoverRow = hover;
					drawEnding();
				}
				return false;
			}
			return false;
		}
		// The Emperor's ending: a tap starts a new game.
		if (event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_KEYDOWN) {
			_ending = false;
			startNewGame();
		}
		return false;
	}
	if (_mode == kMixer) {
		mixerEvent(event);
		return false;
	}
	// While a scripted scene runs (CD ds:4774, floppy ds:42d0) the DOS
	// programs give a click anywhere to the scene, on the panel too, and
	// dispatch no record there: no compass, head or book (CD d89b-d8ab,
	// floppy d288-d29b). Only the CD's " WHAT ? " row, under a talk, still
	// says the line again (CD 1707-1717).
	const bool dosScene = _sceneActive && _world.dos();
	if (_mode == kRoom && _sceneActive && event.type == Common::EVENT_LBUTTONDOWN && (event.mouse.y < 152 || dosScene)) {
		sceneStep(); // a tap on the shot is " Continue..."
		return false;
	}

	if (_mode == kMap && _map) {
		if (_cockpit && (event.type == Common::EVENT_MOUSEMOVE || event.type == Common::EVENT_LBUTTONDOWN)) {
			cockpitHover(event.mouse.x, event.mouse.y);
			if (event.type == Common::EVENT_MOUSEMOVE) {
				drawCockpit();
				return false;
			}
		}
		if (!_cockpit && _map->mode() == MapScreen::kFlat && _map->density() &&
				event.type == Common::EVENT_MOUSEMOVE) {
			if (_map->setDensityHover(event.mouse.x, event.mouse.y))
				drawMapScreen();
			return false;
		}
		if ((event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_RBUTTONDOWN) && _map->caption()) {
			// Either button dismisses the DUNE MAP popup (seg000:5c76, 5ce4).
			_map->setCaption(false);
			if (event.type == Common::EVENT_RBUTTONDOWN)
				drawMapScreen();
		}
		if (!_cockpit && event.type == Common::EVENT_RBUTTONDOWN && _map->mode() == MapScreen::kFlat && event.mouse.y < 152 &&
				_world.dos()) {
			mapRightClick(event.mouse.x, event.mouse.y);
			return false;
		}
		if (!_cockpit && event.type == Common::EVENT_RBUTTONDOWN && _map->mode() == MapScreen::kFlat && event.mouse.y < 152) {
			const uint troop = _map->hitTroop(event.mouse.x, event.mouse.y);
			if (troop) {
				if (_map->troopInfo() == troop)
					_map->setTroopInfo(0);
				else {
					_map->setTroopInfo(0);
					_map->select(-1);
					_map->setTroopInfo(troop);
				}
			} else if (_map->troopInfo() && _map->troopInfoRect().contains(event.mouse.x, event.mouse.y)) {
				_map->setTroopInfo(0);
			} else {
				_map->setTroopInfo(0);
			}
			drawMapScreen();
			return false;
		}
		if (event.type == Common::EVENT_LBUTTONDOWN) {
			const int arrow = _cockpit ? cockpitArrow(event.mouse.x, event.mouse.y) : _map->hitArrow(event.mouse.x, event.mouse.y);
			if (arrow >= 0) {
				static const int dx[5] = { 0, 1, 0, -1, 0 }, dy[5] = { -1, 0, 1, 0, 0 };
				if (arrow == 4 && _map->mode() == MapScreen::kGlobe)
					_map->centreOnPlayer(); // sprite 53, CD seg000:ba9e
				else if (arrow == 4 && _world.dos())
					_map->centreOnPaul(); // floppy CS:68fb
				else if (arrow == 4)
					_map->centreOn(_world.currentLocation());
				else if (_map->mode() == MapScreen::kFlat)
					_map->scroll(dx[arrow], dy[arrow]);
				else
					// The right arrow adds 0x20 phases (CD b9d3), the left one
					// takes them (b9cc); the up arrow adds 8 to the tilt (b9b9),
					// the down one takes 8 (b9c0).
					_map->rotate(dx[arrow] * 0x20, -dy[arrow] * 8);
				drawMapScreen();
				return false;
			}
			int row, arrowHit;
			const Panel::Action action = _panel.hitTest(event.mouse.x, event.mouse.y, row, arrowHit);
			if (action == Panel::kActionCommand && row >= 0 && row < (int)Panel::kCommandRows) {
				_log.line(Common::String::format("Map command: %s", _panel.commandText(row) ? _panel.commandText(row) : "(none)"));
				switch (_rowActions[row]) {
				case kRowExitMap:
					_riding = false;
					if (_movingTroop) {
						_movingTroop = 0;
						openMap(MapScreen::kFlat, false);
						_map->setCaption(false); // back in the map view: no popup (only 5a1a raises it)
						drawMapScreen();
						break;
					}
					if (_world.dos() && !_battle) {
						// The observed floppy EXIT MAPS room return runs CS:306e,
						// clears the speaker at 30bd, then clears the bargaining
						// count at 3858 (CD 2db1, 2e07, 35b6). In particular this is after a globe load,
						// not during the load while the globe remains open.
						settleRoom(kSettleRedraw);
					}
					leaveMap();
					break;
				case kRowWormTravel:
					rideWormTo(_rowArguments[row]);
					break;
				case kRowPlaceCancel:
					_map->select(-1);
					drawMapScreen();
					break;
				case kRowMoveDone: {
					// seg000:8214: the troop acknowledges and marches.
					const uint id = _movingTroop;
					_movingTroop = 0;
					if (_world.issueMoveOrder(id, (uint)_rowArguments[row]))
						dumpScreen(_system, "troop-moving");
					openMap(MapScreen::kFlat, false);
					_map->setCaption(false); // back in the map view: no popup (only 5a1a raises it)
					drawMapScreen();
					break;
				}
				case kRowFly:
					if (_rowArguments[row] == -2)
						travelToward(_map->pointLongitude(), _map->pointLatitude());
					else
						travelTo((uint)_rowArguments[row]);
					break;
				case kRowResults: {
					// The panels slide over the planet (0.8 s in swift-dune).
					// The globe keeps its colours while they move: SEE RESULTS
					// (CS:B86A) sets the flag after the slide, STANDARD VISION
					// (CS:B860) clears it after the panels are shut.
					const bool open = !_map->results();
					const uint32 start = _system->getMillis();
					for (uint pixels = 0; !isFastCapture() && pixels < 100;) {
						pixels = MIN<uint>(100, (_system->getMillis() - start) * 100 / 800);
						_map->setResults(open ? pixels : 100 - pixels, !open);
						drawMapScreen();
						_system->delayMillis(15);
					}
					_map->setResults(open ? 100 : 0, open);
					drawMapScreen();
					if (open)
						dumpScreen(_system, "results");
					break;
				}
				case kRowDensity:
					// SEE SPICE DENSITY first closes the place panel and the
					// troop box (floppy CS:61ca: 6d19, 8705; CD 5419, 541c).
					if (_world.dos() && !_map->density()) {
						if (!_map->selecting())
							_map->select(-1);
						_map->setTroopInfo(0);
					}
					_map->setDensity(!_map->density());
					drawMapScreen();
					if (_map->density())
						dumpScreen(_system, "map-density");
					break;
				case kRowOrders: {
					if (_world.dos()) {
						contactPaulsTroop();
						break;
					}
					// The selected place's hired troop, or the one where Paul is.
					uint id = 0;
					Common::Array<uint> ids;
					_world.troopsAt(_map->destination() >= 0 ? (uint)_map->destination() : _world.currentLocation(), ids);
					for (uint i = 0; i < ids.size() && !id; ++i)
						if (!_world.troop(ids[i]).harkonnen() && _world.troop(ids[i]).hired())
							id = ids[i];
					if (id) {
						const uint last = _lastContacted;
						contactTroop(id);
						if (!_world.dos())
							_lastContacted = last;
					} else
						showStatus(Common::String::format("Dune: %s", _panel.commandString(_panel.findCommand("no troops")).c_str())
										   .c_str());
					break;
				}
				case kRowFlatMap:
					openMap(MapScreen::kFlat, false);
					// ui_transition_to_map_interface (CD 5a3d, from EXIT GLOBE
					// bc81) raises no DUNE MAP popup: only the room's way in
					// does (5a1a -> 5bb0).
					_map->setCaption(false);
					drawMapScreen();
					break;
				case kRowOrnithopter:
					// seg000:42e9: the orni cockpit, choosing a destination.
					openCockpit(false);
					break;
				case kRowCockpitCancel:
					cockpitCancel();
					break;
				case kRowProspectors:
					findProspectors();
					break;
				case kRowContact: {
					// seg000:86cc: the last troop contacted while it still has
					// an icon on the map (86ea-86f3), else the lowest number
					// that has one (86f5 -> 86fa); the map does not move.
					// Releases whose icon scripts are not loaded retain the
					// projected-position check.
					uint id = _lastContacted && troopInView(_lastContacted) ? _lastContacted : 0;
					if (!id && _world.dos())
						id = nextTroopInView(0);
					// The Amiga and the Sega CD go on from the last one.
					for (uint step = 1; !id && !_world.dos() && step <= World::kTroops; ++step) {
						const uint next = (_lastContacted + step - 1) % World::kTroops + 1;
						const Troop t = _world.troop(next);
						if (!t.harkonnen() && t.hired() && troopInView(next))
							id = next;
					}
					if (id)
						contactTroop(id);
					break;
				}
				case kRowSaveMenu:
					openMenu(kMenuSave);
					break;
				case kRowLoadMenu:
					requestPanelFold();
					openMenu(kMenuLoad);
					break;
				case kRowOptionsMenu:
					openMenu(kMenuOptions);
					break;
				case kRowMenuBack:
					requestPanelFold();
					openMenu((Menu)_rowArguments[row]);
					break;
				case kRowSaveSlot:
					saveSlot((uint)_rowArguments[row]);
					break;
				case kRowLoadSlot:
					loadSlot((uint)_rowArguments[row]);
					break;
				case kRowMusic:
					if (_rowArguments[row])
						_musicOrder = 0; // CS:ac42: game-relative selection clears DS:33fe.
					if (_musicOn != (_rowArguments[row] != 0))
						toggleMusic();
					requestPanelFold();
					openMenu(kMenuNone); // CS:ac4c/ae48 pop Options.
					break;
				case kRowMusicOrderMenu:
					openMenu(kMenuMusicOrder);
					break;
				case kRowMusicOrder:
					_musicOrder = (byte)_rowArguments[row]; // CS:ac64/ac6b: shuffle=3, standard=1.
					if (!_musicOn)
						toggleMusic();
					requestPanelFold();
					openMenu(kMenuNone); // CS:ac85/ac88 pop the order menu and Options.
					break;
				case kRowRestart:
					startNewGame();
					break;
				case kRowExitGame:
					openMenu(kMenuQuit);
					break;
				case kRowConfirmExit:
					_log.line("Options: exit confirmed");
					_quitRequested = true;
					break;
				case kRowCancelExit:
					requestPanelFold();
					openMenu(!_world.floppy() && !_world.segaCd() ? kMenuNone : kMenuOptions);
					break;
				case kRowNone:
					break;
				default:
					if (_panel.commandText(row))
						showStatus(Common::String::format("Dune: %s", _panel.commandText(row)).c_str());
					break;
				}
				return false;
			}
			if (!_cockpit && _world.dos() && _map->mode() == MapScreen::kFlat && !_map->selecting() &&
					_panel.deadRowAt(event.mouse.x, event.mouse.y)) {
				// A greyed or empty row is no hit area (CD d6b7): the click is
				// the map's and closes the place box, the troop box and the
				// density panel (5cca-5cd0).
				if (_map->destination() >= 0 || _map->troopInfo() || _map->density()) {
					_map->select(-1);
					_map->setTroopInfo(0);
					_map->setDensity(false);
					drawMapScreen();
				}
				return false;
			}
			if (!_cockpit && _map->mode() == MapScreen::kFlat &&
					Common::Rect(22, 161, 68, 196).contains(event.mouse.x, event.mouse.y)) {
				// The planet in the flat map's left panel (ICONES 0x0d, drawn by
				// drawPanelExtras) opens the globe and its game menu; Paul's
				// head does too. The globe starts from the flat view's centre
				// (ds:2144/2146), scrolled or not.
				openMap(MapScreen::kGlobe, false, true);
				return false;
			}
			if (action == Panel::kActionHead || action == Panel::kActionBook) {
				// Paul's head and the book close the globe as they open it.
				if (_cockpit) {
					// The floppy cockpit accepts its Cancel row; clicking
					// the head or book leaves the destination map open.
					if (_world.floppy() && !_world.amiga())
						return false;
					cockpitCancel();
				} else {
					leaveMap();
				}
				return false;
			}
			if (_map->density() && _map->mode() == MapScreen::kFlat &&
					Common::Rect(75, 15, 85, 25).contains(event.mouse.x, event.mouse.y)) {
				// The SPICE DENSITY panel's close box (ONMAP 0x8D's corner).
				_map->setDensity(false);
				drawMapScreen();
				return false;
			}
			if (_map->density() && _map->mode() == MapScreen::kFlat &&
					Common::Rect(75, 111, 245, 121).contains(event.mouse.x, event.mouse.y)) {
				// The panel's footer toggles between spice density and troop occupation.
				_map->setDensityMode(!_map->densityMode());
				drawMapScreen();
				return false;
			}
			if (event.mouse.y < 152)
				mapTap(event.mouse.x, event.mouse.y);
		} else if (event.type == Common::EVENT_KEYDOWN && event.kbd.keycode == Common::KEYCODE_ESCAPE) {
			if (_menu != kMenuNone)
				openMenu(kMenuNone);
			else if (_cockpit)
				cockpitCancel();
			else
				leaveMap();
		}
		return false;
	}
	if (_mode == kBook) {
		if (event.type == Common::EVENT_LBUTTONDOWN && _resources.dosCd()) {
			clickCdBook(event.mouse.x, event.mouse.y);
		} else if (event.type == Common::EVENT_LBUTTONDOWN) {
			int row, arrow;
			const Panel::Action action = _panel.hitTest(event.mouse.x, event.mouse.y, row, arrow);
			// The box where the compass stands closes the book too (the
			// original's explore capture: a click at (275,176), then the room).
			const bool exitBox = event.mouse.y >= 152 && event.mouse.x >= 236;
			// The open book's two pages on the panel turn back and on (floppy
			// records ds:24b8, 24c6: (21,161)-(42,186) and (43,161)-(63,186);
			// CS:af74, af62); the rest of its block, (0,154)-(92,200), closes
			// it (b116). The closed book's record is off, as on the CD.
			const bool floppyBook = _world.dos() && _world.floppy();
			const Common::Point at(event.mouse.x, event.mouse.y);
			if (floppyBook && Common::Rect(22, 162, 42, 187).contains(at))
				bookAction(kBookPrevious);
			else if (floppyBook && Common::Rect(44, 162, 63, 187).contains(at))
				bookAction(kBookNext);
			else if (action == Panel::kActionBook || exitBox || (floppyBook && Common::Rect(1, 155, 92, 200).contains(at)))
				closeBook();
			else if (action == Panel::kActionCommand && row >= 0)
				bookAction(kBookTopic, row);
			else if (event.mouse.y < 152)
				bookAction(event.mouse.x < 160 ? kBookPrevious : kBookNext);
		} else if (event.type == Common::EVENT_KEYDOWN) {
			if (event.kbd.keycode == Common::KEYCODE_ESCAPE)
				closeBook();
			else if (event.kbd.keycode == Common::KEYCODE_LEFT)
				bookAction(kBookPrevious);
			else
				bookAction(kBookNext);
		}
		return false;
	}
	if (_mode == kTroop) {
		if (event.type == Common::EVENT_LBUTTONDOWN && _troopPicking && event.mouse.y < 152) {
			troopPickTap(event.mouse.x, event.mouse.y);
			return false;
		}
		if (event.type == Common::EVENT_LBUTTONDOWN && _troopEquipment && event.mouse.y < 152) {
			if (dropGoneTroop())
				return false;
			if (equipmentTap(event.mouse.x, event.mouse.y)) {
				drawTroop();
				return false;
			}
			// DOS: outside the popup and the place's box the click closes
			// the boxes as Done does (CD 5ca5 -> d2e2).
			if (!_world.dos() || !_troopFromMap || _contactRect.contains(event.mouse.x, event.mouse.y) ||
					_equipPlaceRect.contains(event.mouse.x, event.mouse.y))
				return false;
			equipmentDone();
			return false;
		}
		if (event.type == Common::EVENT_LBUTTONDOWN && _troopEquipment && _world.dos() && _troopFromMap &&
				_panel.deadRowAt(event.mouse.x, event.mouse.y)) {
			equipmentDone(); // CD 5c76 -> 5ca5 -> d2e2
			return false;
		}
		if (event.type == Common::EVENT_LBUTTONDOWN && _world.dos() && _troopFromMap && !_troopScene &&
				event.mouse.y < 152) {
			contactMapTap(event.mouse.x, event.mouse.y);
			return false;
		}
		bool greyedClick = false;
		if (event.type == Common::EVENT_LBUTTONDOWN) {
			int row, arrow;
			const Panel::Action action = _panel.hitTest(event.mouse.x, event.mouse.y, row, arrow);
			const int hit = _panel.greyedRowAt(event.mouse.x, event.mouse.y);
			if (action == Panel::kActionNone && (hit >= 0 || (_world.dos() && _panel.deadRowAt(event.mouse.x, event.mouse.y))) &&
					_troopFromMap && (_world.dos() || !_troopChoosing) && !_troopEquipment && !_troopPicking && !_troopScene) {
				// A greyed or empty row is no hit area (CD d6b7), so the
				// click is the flat map's and closes the contact, as CUT
				// CONTACT does (captures: an ill troop's CHANGE TROOP
				// OCCUPATION, and the CD's MOVE TROOP greyed).
				greyedClick = true;
				_log.line(Common::String::format("Troop command: %s: the contact closes",
						hit >= 0 ? _panel.commandText(hit) : "an empty row"));
			}
		}
		if (event.type == Common::EVENT_LBUTTONDOWN && !greyedClick) {
			int row, arrow;
			const Panel::Action action = _panel.hitTest(event.mouse.x, event.mouse.y, row, arrow);
			if (action != Panel::kActionCommand || row < 0 || row >= (int)Panel::kCommandRows)
				return false;
			_log.line(Common::String::format("Troop command: %s", _panel.commandText(row) ? _panel.commandText(row) : "(none)"));
			const RowAction chosen = _rowActions[row];
			if (chosen != kRowAskMore && chosen != kRowNextTroop && chosen != kRowFarDone &&
					chosen != kRowContactCancel && chosen != kRowTroopDone && dropGoneTroop())
				return false;
			switch (chosen) {
			case kRowTroopTalk:
				_mode = kRoom;
				startConversation(World::kFremenChief);
				return false;
			case kRowAskMore:
				nextTroopLine();
				drawTroop();
				return false;
			case kRowTroopOccupation:
				_troopChoosing = true;
				drawTroop();
				return false;
			case kRowEquipment:
				_troopEquipment = true; // seg000:7cbb
				_equipBefore = _world.troop(_troopId).equipment;
				// DOS: up to three contact lines on to the report with
				// "Equipment:" (floppy 89dd-89ff).
				if (_world.dos()) {
					for (uint i = 0; i < 3 && _troopLine != _troopKitLine; ++i)
						nextTroopLine();
				}
				drawTroop();
				dumpScreen(_system, "troop-equipment");
				return false;
			case kRowEquipDone:
				equipmentDone();
				return false;
			case kRowNextTroop:
				contactNextTroop(_troopId);
				return false;
			case kRowFarDone:
				// CD 8770: back to the map's own menu, from the room's orders too.
				_troopFromRoom = false;
				leaveContact(false);
				return false;
			case kRowContactCancel:
				// CD d2e2 -> 8751: the contact closes, the map stays.
				leaveContact(false);
				return false;
			case kRowComeWithMe:
				_recruiting = false;
				if (_world.troopAgreesToFollow(_troopId)) {
					_world.rallyTroop(_troopId);
					_log.line(Common::String::format("Troops: troop %u follows Paul", _troopId));
					drawTroop();
					dumpScreen(_system, "troop-rallied");
				} else {
					_log.line(Common::String::format("Troops: troop %u refuses (charisma %u)", _troopId,
							_state.b(World::kCharisma)));
					showStatus("Dune: the Fremen refuse to follow you yet");
					showRoom(_world.room());
				}
				return false;
			case kRowStopTalking:
				_recruiting = false;
				showRoom(_world.room());
				return false;
			case kRowMoveTroop:
				startTroopPick();
				return false;
			case kRowPickCancel:
				endTroopPick(-1);
				return false;
			case kRowPickAdd:
				return false; // seg000:8dc7 (floppy): a bare return, the next pick appends
			case kRowPickNew:
				// sub_ACA9 then loc_AE52: the queue emptied, the popup redrawn.
				_pickCount = 0;
				_pickQueue[0] = _pickQueue[1] = _pickQueue[2] = 0;
				drawTroop();
				return false;
			case kRowPickDone:
				endTroopPick(-3);
				return false;
			case kRowEspionage:
				_troopChoosing = false;
				if (_world.dos()) {
					orderEspionage();
					return false;
				}
				if (_world.startEspionage(_troopId))
					_log.line(Common::String::format("Troops: troop %u goes spying", _troopId));
				drawTroop();
				dumpScreen(_system, "troop-espionage");
				return false;
			case kRowAttack: {
				_troopChoosing = false;
				const int here = _world.troopPlace(_troopId);
				if (here >= 0)
					_world.startAttack((uint)here);
				drawTroop();
				dumpScreen(_system, "troop-attack");
				return false;
			}
			case kRowSearchEquipment:
				searchForEquipment();
				return false;
			case kRowSetOccupation: {
				// troop_apply_occupation_choice (CD 6a89): the job (SPECIALIZE IN
				// SPICE makes the prospectors prospect, CD 6a76), then the troop's
				// answer: one line of its list 4 with pending_room_action 0x0A
				// (CD 7bbe). A line whose event drops the gate refuses, and the
				// order is taken back.
				byte job = (byte)_rowArguments[row];
				if (job == Troop::kSpiceMining && _troopId == World::kProspectorTroop)
					job = Troop::kProspecting;
				if ((_world.troop(_troopId).occupation & 0x0f) == job) {
					// 6a91 (floppy 782b): the job it already has: the menu
					// closes, no answer.
					_troopChoosing = false;
					drawTroop();
					return false;
				}
				_log.line(Common::String::format("Troops: troop %u now %s", _troopId, _panel.commandText(row)));
				_troopChoosing = false;
				if (!_troopFromMap) {
					_world.setTroopOccupation(_troopId, job);
				} else {
					orderTroopJob(job);
					if (_pendingScene == 0x12f8) {
						// The prospectors' answer (event 3) below phase 0x14: the map lesson, in the popup.
						_troopScene = _pendingScene;
						_pendingScene = 0;
						_troopSceneCursor = 0;
					}
				}
				drawTroop();
				dumpScreen(_system, "troop-ordered");
				return false;
			}
			case kRowContinue:
				troopSceneStep();
				return false;
			case kRowTroopDone:
				if (_troopChoosing) {
					_troopChoosing = false;
					drawTroop();
					return false;
				}
				break;
			default:
				return false;
			}
		} else if (!greyedClick && !(event.type == Common::EVENT_KEYDOWN && event.kbd.keycode == Common::KEYCODE_ESCAPE)) {
			return false;
		}
		// A "Continue..." scene is left only at its end: the clock stands while
		// it runs (floppy CS:1b13, CD 177e) and goes again when it is over
		// (CD b2be). Escape does not leave it.
		if (_troopScene && _world.dos())
			return false;
		if (_troopFromMap) {
			leaveContact(_troopFromRoom);
		} else {
			_troopFromRoom = false;
			leaveMap();
		}
		return false;
	}
	if (_mode == kMirror) {
		int row = -1, arrow = -1;
		if (event.type == Common::EVENT_LBUTTONDOWN &&
				_panel.hitTest(event.mouse.x, event.mouse.y, row, arrow) == Panel::kActionCommand && row >= 0) {
			_log.line(Common::String::format("Mirror command: %s", _panel.commandText(row) ? _panel.commandText(row) : "(none)"));
			switch (_rowActions[row]) {
			case kRowRestart:
				// RESTART GAME (CD 0e47, floppy 1197) lowers the head only through
				// the game-over menu's DEAD2.HNM (0e6c) or the mirror's zoom out
				// (floppy 124a); the mirror has lowered it already, and the new
				// game's first room raises it from 0.
				startNewGame();
				break;
			case kRowLoadMenu:
				requestPanelFold(); // b183 pushes the list (cd61); SAVE's does not
				openMenu(kMenuLoad);
				break;
			case kRowSaveMenu:
				openMenu(kMenuSave);
				break;
			case kRowSaveSlot:
				saveSlot((uint)_rowArguments[row]);
				break;
			case kRowLoadSlot:
				loadSlot((uint)_rowArguments[row]);
				break;
			case kRowMenuBack:
			case kRowCancelExit:
				openMenu(kMenuNone);
				break;
			case kRowExitGame:
				openMenu(kMenuQuit);
				break;
			case kRowConfirmExit:
				_log.line("Options: exit confirmed");
				_quitRequested = true;
				break;
			case kRowMirrorAway:
				if (_world.dos())
					settleRoom(kSettleRedraw); // CD 0eca -> 189a -> 2db1
				showRoom(_world.room());
				break;
			default:
				break;
			}
		} else if (event.type == Common::EVENT_KEYDOWN && event.kbd.keycode == Common::KEYCODE_ESCAPE) {
			if (_menu != kMenuNone)
				openMenu(kMenuNone);
			else
				showRoom(_world.room());
		}
		return false;
	}
	if (_mode == kTalk && _visionDream &&
			(event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_KEYDOWN)) {
		// wait_interruptable (CD ddb0, floppy d779): a click or a key ends the dream.
		_log.line("Tap: the dream ends early");
		endDream();
		return false;
	}
	if (_mode == kTalk) {
		int row = -1, arrow = -1;
		const Panel::Action action = event.type == Common::EVENT_LBUTTONDOWN ?
				_panel.hitTest(event.mouse.x, event.mouse.y, row, arrow) : Panel::kActionNone;
		if (kNightBattleView && _battle && action >= Panel::kActionUp && action <= Panel::kActionLeft &&
				event.mouse.y >= 152) {
			// A battle's blank compass (see panelAction): the talk goes on.
			// (A tap on the view, y < 152, is a page: it is not a compass click.)
			_log.line("Battle: the compass does nothing (the talk goes on)");
			return false;
		}
		if (action >= Panel::kActionUp && action <= Panel::kActionLeft && event.mouse.y >= 152 &&
				!_talkBargain && _talkKind == kTalkNormal && !_visionDream && !dosScene) {
			// A compass arrow ends the talk and walks on, even while a line
			// is up (checked on Spice86: Carthag-Harg's chief, "My troop is
			// settled...", then the down arrow leads to the exterior).
			_log.line("Tap: compass during a talk: the talk ends");
			endConversation();
			if (_mode == kRoom)
				panelAction(action, row, arrow);
			return false;
		}
		if (action == Panel::kActionCommand && row >= 0 && row < (int)Panel::kCommandRows) {
			_log.line(Common::String::format("Talk command: %s", _panel.commandText(row) ? _panel.commandText(row) : "(none)"));
			switch (_rowActions[row]) {
			case kRowTalkMore:
				talkMore();
				break;
			case kRowStopTalking:
				endConversation();
				break;
			case kRowBargain:
				answerQuestion((byte)_rowArguments[row]);
				break;
			case kRowWhat:
				// " WHAT ? " (seg000:9ed5): the last line again.
				if (!_talkLastPage.empty()) {
					repeatLineVoice();
					layoutTalkPage();
					const bool ended = _talkEnded;
					_talkEnded = false;
					drawTalk();
					_talkEnded = ended;
					startPreparedVoice();
				}
				break;
			case kRowContinue:
				advanceConversation();
				break;
			case kRowViewed:
				endConversation();
				break;
			case kRowWorkForMe:
				workForMe();
				break;
			case kRowOverpower:
				// seg000:9584: the threat, then block 0x85 (character 16's
				// list 5, the auto mask 0x20): "We were enough to handcuff
				// him..." (ds:ed above 0x80) or "I can't overpower him alone.
				// I am going to need some help."
				// Like the other verbs' answers, the DOS releases' (floppy
				// CS:a078 -> a1bf -> a79b, CD 95b4 -> 970b -> 9f8b) leaves the
				// speaker's topic where it was; the next click goes on with
				// it. The CD also counts ds:47dc for this line, which numbers
				// its voice (a6f1: voiceGeneric()).
				if (_world.dos() && _talkKind == kTalkNormal && !_companionResume.valid)
					_companionResume = _conversation->interruptedTopic();
				_world.overpowerCaptain(_talkWho);
				_conversation->start(16, 5, 0x20, true, true);
				_talkEnded = false;
				advanceConversation();
				break;
			case kRowGiveOrders: {
				// seg000:5a03: the map opens on the troop behind this chief. On
				// the DOS releases that is the troop in his slot of the last
				// build (CS:768f-7698, ds:42b4[ds:42c8]; CD 68f5-68fe), not the
				// k-th hired troop of the place as it stands now.
				if (const uint troop = _world.troopForPerson(_talkWho)) {
					// The talk is left for the map; leaving the map builds
					// the room records again (floppy CS:5e64 -> 315a -> 31a2,
					// CD 2eb2 -> 2efb).
					_talkRowSkipKept = false;
					delete _talkSheet;
					_talkSheet = nullptr;
					_recruiting = false;
					openMap(MapScreen::kFlat, false);
					// The detour bumps map_view_reentry_count: no DUNE MAP popup (seg000:5a03).
					_map->setCaption(false);
					_troopFromRoom = true; // before the menu is drawn: its fifth row
					if (_world.dos())
						contactTroop(troop); // 5a17 -> 8685: the ring, then the menu
					else
						openTroop(troop, true);
				}
				break;
			}
			case kRowCompanion:
				companionVerb();
				break;
			default:
				break;
			}
			return false;
		}
		if ((event.type == Common::EVENT_LBUTTONDOWN && (event.mouse.y < 152 || dosScene)) ||
				(event.type == Common::EVENT_KEYDOWN && event.kbd.keycode != Common::KEYCODE_ESCAPE)) {
			_log.line(Common::String::format("Tap: conversation page %u", _talkPage));
			// In the original a click after the last line closes the talk and
			// the room's rows come back (checked on Spice86: Leto's three
			// pages, a WORK FOR ME answer); the verbs are offered only while a
			// line is up. The bargain menu, COMM messages and scenes keep theirs.
			const bool closes = !_talkBargain && _talkKind == kTalkNormal && !_visionDream;
			// DOS, under a COMM message: the view is the only hit area and is
			// the " Viewed" row (floppy CS:9efb -> 2c89, CD 941d -> 2993). No
			// message has a page break; a text the engine splits over more
			// than one balloon is shown to its end first.
			const bool viewed = _world.dos() && !_talkBargain && _talkKind == kTalkComm &&
					(_talkEnded || (_talkLine + bubbleLines() >= _talkLines.size() && !_conversation->hasMorePages()));
			if (_talkBargain)
				; // the bargaining menu waits for its answer (a view click does nothing)
			else if (viewed) {
				_log.line("COMM: the message is closed by a click in the view");
				endConversation();
			}
			else if (!_talkEnded)
				advanceConversation();
			else if (closes)
				endConversation();
			// The line just shown may have opened the bargain menu (events 4/5).
			if (closes && !_talkBargain && _mode == kTalk && _talkEnded)
				endConversation();
		} else if (event.type == Common::EVENT_KEYDOWN) {
			endConversation();
		}
		return false;
	}

	if (event.type == Common::EVENT_KEYDOWN && !dosScene) { // the arrow keys are the compass
		switch (event.kbd.keycode) {
		case Common::KEYCODE_UP:
			panelAction(Panel::kActionUp, -1, -1);
			break;
		case Common::KEYCODE_RIGHT:
			panelAction(Panel::kActionRight, -1, -1);
			break;
		case Common::KEYCODE_DOWN:
			panelAction(Panel::kActionDown, -1, -1);
			break;
		case Common::KEYCODE_LEFT:
			panelAction(Panel::kActionLeft, -1, -1);
			break;
		default:
			break;
		}
	} else if (event.type == Common::EVENT_LBUTTONDOWN && event.mouse.y < 152 && _desert && _walking &&
			_world.floppy() && !_world.amiga() && !_world.segaCd() && !_sceneActive && _menu == kMenuNone && _commList < 0) {
		// In the original on-foot desert scene the compass arrows, not a
		// scenery click, move Paul. Native checks at the left, right and
		// center of the palace desert leave his location unchanged.
		_log.line(Common::String::format("Tap: walking desert view at (%d, %d) -> nothing", event.mouse.x, event.mouse.y));
	} else if (event.type == Common::EVENT_LBUTTONDOWN && event.mouse.y < 152 && !_desert && !_sceneActive &&
			_menu == kMenuNone && _commList < 0) {
		if (_lingerSheet) {
			Common::Rect bust;
			if (_lingerSheet->animationRect(bust) && event.mouse.x > bust.left && event.mouse.x < bust.right &&
					event.mouse.y > bust.top && event.mouse.y <= bust.bottom) {
				// The portrait is still its owner's hit area (floppy 9f28,
				// CD 945b): the talk opens again, over the rows as they are.
				_log.line(Common::String::format("Tap: room %u portrait at (%d, %d) -> %s", _room, event.mouse.x,
						event.mouse.y, characterName(_lingerWho)));
				_talkFromRow = true;
				startConversation(_lingerWho);
				_talkFromRow = false;
				return false;
			}
			// The rest of the view draws the room again, from the first page
			// of its rows, before the click is taken (floppy 9efb -> 3065,
			// CD 9447-9450 -> 2db1).
			_log.line(Common::String::format("Tap: room %u: the room is drawn again", _room));
			dropPortrait();
			stageVillageSmugglers();
			showRoom(_world.room());
			if (_mode != kRoom || _sceneActive)
				return false;
		}
		// People take precedence over the parked ornithopter and the
		// outdoor entrance. Inside a room a click on empty scenery is inert.
		const int who = personAt(event.mouse.x, event.mouse.y);
		// characterName has no name past the eighth chief, and the releases
		// that do not wrap the slots can stand a ninth.
		const char *name = who >= 0 ? characterName((uint)who) : "nothing";
		_log.line(Common::String::format("Tap: room %u view at (%d, %d) -> %s", _room, event.mouse.x, event.mouse.y,
				name ? name : "a further Fremen Chief"));
		if (who >= 0) {
			startConversation((uint)who);
		} else if (_world.dos() && _room == 1 && !_state.b(_world.ds(0x11c9))) {
			// The first parked orni registers a 78-by-60 hit area at its
			// pad (floppy 9d95-9daf, CD 92ab-92c5). A miss enters via the
			// usual UP exit except in the smugglers' den (floppy 9d4d-9d68,
			// CD 9263-927e). The CD also skips both while ds:11c9 is set
			// (CD 921e), as the floppy does with ds:11d6 (9d08).
			const Common::Point pad = orniPad();
			const Common::Rect aircraft(pad.x + 13, pad.y + 8, pad.x + 91, pad.y + 68);
			if (_orniFrame != 0xff && parkedOrnis() && aircraft.contains(event.mouse))
				openCockpit(false);
			else if (!_battle && _state.b(8) != Location::kVillageMin)
				panelAction(Panel::kActionUp, -1, -1);
		}
	} else if (event.type == Common::EVENT_LBUTTONDOWN) {
		int row, arrow;
		const Panel::Action action = _panel.hitTest(event.mouse.x, event.mouse.y, row, arrow);
		// Taps are logged with what they hit: on a device this is the only
		// way to tell a touch-mapping problem from a hit-zone problem.
		static const char *const names[] = { "nothing", "up", "right", "down", "left", "book", "command", "head", "plan" };
		_log.line(Common::String::format("Tap: room %u at (%d, %d) -> %s%s%s", _room, event.mouse.x, event.mouse.y, names[action],
				action == Panel::kActionCommand && row >= 0 && _panel.commandText(row) ? " " : "",
				action == Panel::kActionCommand && row >= 0 && _panel.commandText(row) ? _panel.commandText(row) : ""));
		panelAction(action, row, arrow);
	}

	return false;
}

} // namespace Dune
