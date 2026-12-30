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

#ifndef ENGINES_DUNE_WORLD_H
#define ENGINES_DUNE_WORLD_H

#include "common/array.h"
#include "common/endian.h"
#include "common/rect.h"
#include "common/scummsys.h"
#include "common/str.h"

#include "dune/dialogue.h"

namespace Dune {

class Resource;
class SentenceBank;
class StartupLog;

/**
 * One of the 70 places of Arrakis: a 28-byte record at data-segment offset
 * 0x100 + 28 * index (madmoose's dune-rust crates/savegame names most
 * fields; the CD executable's sub_15274/sub_15344 read them).
 */
struct Location {
	enum {
		kSietchMax = 0x1f,
		kPalace = 0x20,
		kVillageMin = 0x21,
		kVillageMax = 0x27,
		kFortressMin = 0x28,
		kFortressMax = 0x2f,
		kHarkonnenPalace = 0x30,
		kRecordSize = 28,
		kTableOffset = 0x100
	};

	byte firstName, lastName; ///< COMMAND ids: first = command(firstName - 1), last = command(11 + lastName)
	uint16 longitude;         ///< 0..65535 around the planet
	int16 latitude;           ///< -75..75
	byte type;                ///< < 0x20 sietch (its room table), 0x20 palace, 0x21-0x27 village, 0x28-0x2f fortress, 0x30 Harkonnen palace
	byte troop;
	byte status;              ///< bit 7 hidden, bit 6 prospected, bit 1 battle, bit 0 exhausted (seg000:6b96)
	byte discoverPhase;       ///< story phase from which the place can be found (0xff never by itself)
	byte spiceField, spiceAmount, spiceDensity, harvesters, ornithopters, knives, guns, modules, atomics, bulbs, water;
	uint16 mapOffset;         ///< the place's MAP.HSQ cell (bytes 6-7, set by World::prepareNewGame)

	bool hidden() const { return (status & 0x80) != 0; }
	bool isSietch() const { return type <= kSietchMax; }
	bool isVillage() const { return type >= kVillageMin && type <= kVillageMax; }
	bool isFortress() const { return type >= kFortressMin && type <= kFortressMax; }
};

/** A room of a place: the room byte and its four exits (see palace.h). */
struct RoomRecord {
	byte code;
	byte exits[4];

	// The room byte minus one: low nibble SAL room, high nibble sheet slot
	// (World::sheetFor). The CD palace's greenhouse, 207, is SERRE room 14;
	// the floppy village, 129, VILG room 0.
	uint salRoom() const { return (uint)(code - 1) & 0x0f; }
	uint sheetSlot() const { return ((uint)(code - 1) >> 4) & 0x0f; }
};

/** One of the sixteen characters: 16 bytes at data-segment 0xfd8 + 16 * index. */
struct Character {
	byte room;            ///< 1-based room in the place's table
	byte placeType;
	byte locationPlusOne; ///< 1-based location index, 0xff when only the place type counts
	byte index;
	byte flags;           ///< bit 7 enemy, bit 5 met (as the saves show), bit 1 in the palace
};

/**
 * One of the 68 troops: 27 bytes at data-segment 0x8AA + 27 * (id - 1), the
 * same on both releases (field names after Lionel Debroux' odrade
 * troop.go; the CD executable's sub_13127 tells Fremen from Harkonnen by
 * byte 16 and "hired" by the occupation's bit 7).
 */
struct Troop {
	enum {
		kNotHired = 0x80,
		kSpiceMining = 0x00,     ///< Fremen occupations 0-11: COMMAND 36 + occupation (1-based)
		kProspecting = 0x01,
		kWaitingForOrders = 0x02,
		kMilitaryTraining = 0x04,
		kEspionage = 0x05,
		kIrrigation = 0x08,
		kWindTrap = 0x09,
		kBulbGrowing = 0x0a,
		kStopped = 0x10          ///< bit 4: the job cannot go on (sub_17085)
	};

	uint id;             ///< 1-based, 0 when the record is empty
	byte next;           ///< the next troop at the same place, 0 = last
	byte occupation;     ///< bit 7: not hired, bit 6 moving, bit 5 captured, bit 4 stopped; low nibble the job
	uint16 location;     ///< ds offset of its location record (+4)
	byte kind;           ///< byte 16: bit 7 Harkonnen
	byte dissatisfaction, motivation, spiceSkill, armySkill, ecologySkill, equipment;
	uint population;     ///< men (byte 26 x 10)

	bool harkonnen() const { return (kind & 0x80) != 0; }
	bool hired() const { return !(occupation & kNotHired); }
};

/** The figures available to the player on SEE RESULTS (spice and men in units, not tens). */
struct ResultsSummary {
	uint atreidesArea = 0, harkonnenArea = 0;
	uint atreidesSpice = 0, harkonnenSpice = 0;
	uint atreidesMen = 0, harkonnenMen = 0;
};

/**
 * The game world as the executable's data segment describes it: locations,
 * room tables, characters, the player's position. Everything lives in
 * GameState::vars so saves stay compatible; this class only interprets it.
 *
 * A new game starts from the executable's initial data segment, read from
 * the player's own DUNEPRG.EXE (floppy, LZEXE-packed) or DNCDPRG.EXE (CD)
 * and located by its first bytes. The floppy layout is 13 bytes longer from
 * about offset 0x1190 on (the name table and the room tables shift), which
 * findTables() handles by locating the palace room table.
 */
class World {
public:
	enum {
		kCharacters = 16,
		kCharacterTable = 0xfd8,
		kCharacterSize = 16,
		kPointerTableEntries = 0x34,
		kExitLeave = 252, ///< exits 252-254 leave the place
		kExitWalkOut = 0xfb, ///< exits 0xFB-0xFF walk out into the desert (floppy 422C)
		kTroopTable = 0x8aa,
		kTroopSize = 27,
		kProspectorTroop = 3,   ///< the prospectors (troops[2], ds:08e0)
		kTroops = 68,
		kFremen = 14,       ///< DIALOGUE/PERS group of a troop not hired yet
		kFremenChief = 15,  ///< and of a hired troop's chief
		kSpiceStock = 0xa0,     ///< word: the palace stock in 10 kg batches (seg000:701b)
		kCharisma = 0x29,
		kSlotsPerDay = 16,      ///< the time word counts sixteenths of a day (seg000:1ac5: day = time >> 4)
		/**
		 * Real milliseconds per time period: the PIT runs at 1193182 / 5957 Hz
		 * and the game clock advances every 12000 ticks (seg000:ef6a).
		 */
		kPeriodMillis = 59906,
		/**
		 * Real milliseconds per map cell in flight. travel_pump (seg000:4f0c)
		 * steps every 0x300 ticks of the 200 Hz counter (3.83 s), but the
		 * floppy recordings show about 0.64 s a cell over several flights
		 * (Palace -> Carthag-Tuek, 20 cells, about 12 s); the step's distance
		 * is not decoded yet, so the recordings' pace is used.
		 */
		kFlightStepMillis = 640
	};

	World(GameState &state, Resource &resources, StartupLog &log);

	/**
	 * DOS: whether the release's program is there with the data segment we
	 * know. Without it no place, person or story exists.
	 */
	static bool hasProgram(bool floppy, StartupLog &log);
	static const char *programName(bool floppy) { return floppy ? "DUNEPRG.EXE" : "DNCDPRG.EXE"; }

	/** Load the executable's initial data segment into the state (a new game). */
	bool loadInitialData();
	bool ready() const { return _tablesFound; }
	/**
	 * Sega CD: take the initial data from the game program (file 0 of the
	 * archive) instead of DUNE.EXE/DNCDPRG.EXE; segacd_world.cpp rebuilds the
	 * PC CD layout from it.
	 */
	void setSegaCdProgram(const Common::Array<byte> *program) { _segaCdProgram = program; }
	bool segaCd() const { return _segaCdProgram != nullptr; }

	uint locationCount() const;
	Location location(uint index) const;
	void setLocationStatus(uint index, byte status);
	/** Change the ornithopters on a place's pad (location byte 21), never below 0. */
	void setOrnithopters(uint index, int delta);
	Common::String locationName(uint index, const SentenceBank &sentences) const;

	uint currentLocation() const;
	byte placeType() const;
	uint room() const; ///< 1-based
	/** Move the player: position bytes, the name table (text codes 0x81/0x82) and the room. */
	void setPosition(uint locationIndex, uint room);

	bool roomTable(byte placeType, Common::Array<RoomRecord> &rooms) const;
	static const char *salFile(byte placeType);
	/** Sprite sheet for a room, from the release's slot table. */
	Common::String sheetFor(const RoomRecord &room) const;
	/**
	 * The record a room is drawn from. DOS: in room 1 of a village (type
	 * 0x21) the original replaces the room byte by the place's first name
	 * before it reads the SAL record (floppy CS:3c6d-3c80, with 0x80 for
	 * sheet slot 8, VILG.HSQ; CD seg000:3a02-3a12, plain, markers only), so
	 * the village and its people's places are VILG.SAL record first - 1.
	 */
	RoomRecord drawnRoom(const RoomRecord &record, uint room) const;
	/** The CD's arrival video of a place kind; its last picture stays behind the exterior rooms. */
	static const char *arrivalVideo(byte placeType);
	/** The floppy release (DUNEPRG.EXE): loose files, SIET0/VILG/FORT exteriors, 13-byte longer layout. */
	bool floppy() const { return _floppy || _amiga; }
	/** The Amiga release: floppy-like rooms (pictures), CD data-segment layout. */
	bool amiga() const { return _amiga; }

	Character character(uint index) const;
	/** The executable's test (loc_136EE): the record's room, place type, 0x80 and location + 1 equal ds:4-7. */
	bool characterInRoom(uint index) const;
	/**
	 * Everybody the room shows, as DIALOGUE/PERS groups in ascending order:
	 * the characters whose record matches, plus the troops of a sietch in
	 * its room 2 (sub_13127): group 14 for a troop not hired yet, 15 for a
	 * hired troop's chief, once per troop.
	 */
	void peopleInRoom(Common::Array<byte> &people) const;
	enum { kCaptain = 12, kSmuggler = 13 }; ///< records ds:1098 and ds:10a8
	/** seg000:2318: the village's smugglers become the current ones (ds:10b4, 1c-20). */
	void stageSmugglers(uint index);
	/** The DOS floppy release, not the floppy-like Amiga or the Sega CD. */
	bool dosFloppy() const { return _floppy && !_amiga && !segaCd(); }
	/** A DOS release, floppy or CD: the two programs share the room people's rules. */
	bool dos() const { return !_amiga && !segaCd(); }
	/**
	 * DOS: classify the current room's troops and keep the result, as the
	 * original keeps its tables (floppy ds:42b2, 42b4, 42c4, 42c6, 42c7; CD
	 * ds:4756, 4758, 4768, 476a, 476b) from one build of the room's people to
	 * the next. Call it where the original builds them: the room is drawn
	 * (floppy CS:3181, CD seg000:2eda, also after an arrival, as a battle
	 * begins around Paul and as one ends, and after FIGHT FOR A WHOLE DAY or a
	 * wait, CS:136d, CD 0fa7), a talk closes outside a battle (a323, CD 9883),
	 * a troop is rallied (a0e3, CD 9626).
	 */
	void buildRoomTroops();
	/** The last build stands for the room Paul is now moved to (the room is drawn again under a talk). */
	void keepRoomTroops() {
		if (_builtRoom >= 0)
			_builtRoom = (int)roomKey();
	}
	/**
	 * The troops standing in the current room (classifyRoomTroops), as of the
	 * last build, in a battle too: a period that leaves one running flags no
	 * redraw (floppy CS:1f49-1f4e, CD 1c06-1c0b). So a lost or captured
	 * troop's chief stays listed over single periods and MASSIVE ATTACK, and
	 * over those only. They are classified anew only where nothing was built
	 * for Paul's room.
	 */
	void roomTroops(Common::Array<uint> &chiefs, uint &fremen, uint &captain, uint *prospectorSlot = nullptr) const;
	/**
	 * A defeated Harkonnen troop at the place (the captain, seg000:316e), 0
	 * none. On the DOS releases the answer for the current place is the captain
	 * standing in the current room (roomTroops) unless anyRoom is set.
	 */
	uint captainTroop(uint index, bool anyRoom = false) const;
	/** seg000:932e: before the captain speaks, stage the fort he knows of. */
	void prepareCaptain();
	/** seg000:31c9 (floppy CS:346d): the captain joins the room: ds:ee = 0, ds:ed and his record's flag 0x10. */
	void captainEnters();
	/** seg000:9584: OVERPOWER THE PRISONER; true when he is overpowered now. */
	bool overpowerCaptain(uint speaker);
	bool captainOverpowered() const { return _state.vars[kCharacterTable + kCaptain * kCharacterSize + 0x0f] & 0x10; }
	/** Put a character's record where Paul is (a companion told to STAY HERE). */
	void settleCharacter(uint index);
	/**
	 * DOS: phase 0x60 (CD 11cb) has written Chani into room 2 of the
	 * Harkonnen palace although she travels with Paul (Gurney's skip, see
	 * "Known glitches of the originals" in FINDINGS.md). The original moves a
	 * companion's record only while it says where Paul is (40c9), so she is
	 * listed nowhere else, and STAY HERE leaves her there. Never with
	 * dune_fix_lost_chani while she is travelling.
	 */
	bool chaniTaken() const;

	/**
	 * A CD data-segment offset in this release: the floppy's block is two
	 * bytes shorter from 0x1158 and thirteen longer from 0x11c0 (compared
	 * byte for byte with the CD's).
	 */
	uint ds(uint cdOffset) const {
		if (!_floppy || cdOffset < 0x1158)
			return cdOffset;
		return cdOffset < 0x11c0 ? cdOffset - 2 : cdOffset + _shift;
	}
	byte &var(uint cdOffset) { return _state.vars[ds(cdOffset)]; }
	/**
	 * The story's data effects of set_game_phase_and_trigger_callbacks
	 * (seg000:121f) for a chapter phase (a multiple of 4, 4..0x6c): the
	 * callbacks of the table at cs:11e7, transcribed with their character
	 * moves, doors, places and charisma. Returns the scripted scene (cs
	 * offset) or vision message they start, for the host to show (0 none).
	 */
	void phaseCallback(byte phase, uint16 &cutscene, uint16 &vision);
	/** Raise charisma by @p amount (seg000:6f78, capped at 200). */
	/**
	 * location_visibility_distance (ds:1176, init 1): how many map cells
	 * away Paul can reach troops. Below 2 the map offers GIVE ORDERS TO
	 * TROOP (the troop where Paul stands) instead of CONTACT FREMEN TROOPS.
	 */
	uint contactRange() const;
	/**
	 * Jessica's event 8 (seg000:a186): the first lesson takes the range from
	 * 1 to 30 with charisma + 10, each later one adds 20; with ds:0a bit 1
	 * set it is charisma + 40 and no limit. ds:d5 = 0x80 - range / 6 below
	 * 100, else 0. Returns the new range.
	 */
	uint raiseContactRange();
	/** Clear the hidden bit of the place whose record pointer is the word at @p cdOffset (seg000:a146). */
	void revealPointedPlace(uint cdOffset);

	Troop troop(uint id) const;
	/** The troops stationed at a place: its troop byte, then the chain of next ids. */
	void troopsAt(uint locationIndex, Common::Array<uint> &ids) const;
	/**
	 * The troop behind a Fremen person of the current place: group 14 the
	 * unrallied troop, 15 + k the k-th rallied one. 0 if none.
	 */
	uint troopForPerson(uint group) const;
	/**
	 * A troop's looks (character_id_to_sprite, seg000:913b): the head is
	 * FRM1-3 by id % 3 (also the PERS figure 14-16), the idle expression the
	 * rest of id / 3 folded below 15 (17 when the head is not FRM1).
	 */
	static uint fremenHead(uint troopId) { return troopId % 3; }
	static uint fremenExpression(uint troopId) {
		uint q = troopId / 3;
		const uint limit = (troopId % 3) ? 17 : 15;
		while (q >= limit)
			q -= limit;
		return q;
	}
	/** The first troop at the current place that is (@p hired) or is not hired yet; 0 if none. */
	uint localTroop(bool hired) const;
	/**
	 * COME WITH ME to a troop's leader (seg000:95c1): the charisma check.
	 * Passes when the Harkonnen population sum is below 1000, charisma is
	 * above 100, or (100 - charisma) / 4 <= the troop's motivation modifier.
	 */
	bool troopAgreesToFollow(uint id) const;
	/** troop_rally_troop (seg000:66ce): the troop waits for orders, charisma + 1. */
	bool rallyTroop(uint id);
	/** A new occupation (seg000:6acb): the job clocks restart; ecology without bulbs becomes bulb growing. */
	void setTroopOccupation(uint id, byte occupation);
	/**
	 * The DOS programs' scripts of the flat map's figures (floppy ds:169b-195e,
	 * CD ds:1672-1935), outside the saved state; empty on the other releases.
	 * mapTroopIconBase() is the release's address of the first byte.
	 */
	const Common::Array<byte> &mapTroopIconData() const { return _mapTroopIconData; }
	/** DOS: the troop whose orders or contact popup is up while a period passes, 0 none. */
	void setTroopOnScreen(uint id) { _troopOnScreen = id; }
	uint16 mapTroopIconBase() const { return _mapTroopIconBase; }
	enum { kMapTroopIconBytes = 0x2c4 };
	/**
	 * The two characters after the day number on the DOS results page, from the
	 * program's table of eight bytes a language (floppy ds:2a36, CD ds:251a):
	 * @p language 0-based, @p entry 0 to 3. nullptr without the table.
	 */
	const byte *daySuffix(uint language, uint entry) const {
		const uint at = language * 8 + entry * 2;
		return at + 2 <= _daySuffixes.size() ? _daySuffixes.begin() + at : nullptr;
	}
	const Common::Array<byte> &shipmentFlight() const { return _shipmentFlight; }
	/**
	 * The DOS CD's rectangle of the mouth of portrait @p portrait (0-16), from
	 * the sheet's origin: the 17 records at DS:27fa (a72e-a73c). False on
	 * the other releases.
	 */
	bool mouthRect(uint portrait, Common::Rect &rect) const;
	/** A troop's whole record (27 bytes), to take an order back (troop_apply_occupation_choice's refusal). */
	void saveTroopRecord(uint id, byte *record) const {
		if (id >= 1 && id <= kTroops)
			memcpy(record, _state.vars + kTroopTable + (id - 1) * kTroopSize, kTroopSize);
	}
	void restoreTroopRecord(uint id, const byte *record) {
		if (id >= 1 && id <= kTroops)
			memcpy(_state.vars + kTroopTable + (id - 1) * kTroopSize, record, kTroopSize);
	}
	/**
	 * A refused order taken back, @p record saved before it. DOS (floppy
	 * 7839-784c, CD 6a9f-6ab2): only the word at byte 0x12 returns, and the
	 * old job is taken again. The Amiga and the Sega CD get the whole record.
	 */
	void takeOrderBack(uint id, const byte *record);
	/** Motivation modifier (seg000:6efd), which the harvest and the charisma check use. */
	uint motivationModifier(uint id) const;
	/** This period's harvest of a mining troop in kg (seg000:708a), 0 when it cannot mine. */
	uint harvestRate(uint id) const;

	/**
	 * The new-game pass of the executable (seg000:0169): snap each place to
	 * its map cell, store the cell's offset, its MAP2.HSQ spice field and the
	 * field's size, then settle every troop on its place (seg000:01e0).
	 * Verified against the original floppy's new-game save: all 70 places.
	 */
	bool prepareNewGame();

	/** Advance the clock by time periods, running each period's events (seg000:1b23). */
	void advanceTime(uint slots);
	uint day() const;         ///< 1-based
	uint displayDay() const;  ///< 1-based day shown by the original game panels
	uint timeSlot() const;    ///< 0-15
	uint spiceStock() const;  ///< kg
	/** First arrival at a hidden place (seg000:425b): it becomes known. */
	void markDiscovered(uint locationIndex);
	/** The landing draws ds:0xC5, which rotates the room's standing slots (CD sub_14F0C, rand). */
	void rollRoomRotation();
	/** A phase the world asked for (Tuono-Harg found: 0x10), for the host to set; 0 none. */
	byte takeRequestedPhase() {
		const byte p = _requestedPhase;
		_requestedPhase = 0;
		return p;
	}
	/** Hidden sietches the story now lets the player find (discoverable_at_phase reached). */
	bool discoverable(uint locationIndex) const;
	/** Map cells between two places (seg000:7c8f: Chebyshev, longitude scaled by the row). */
	uint cellDistance(uint16 lng0, int16 lat0, uint16 lng1, int16 lat1) const;
	/** How far a troop or a sietch is from Paul for his contact (DOS: CD 7c63/7c8f). */
	uint contactDistance(uint16 lng0, int16 lat0, uint16 lng1, int16 lat1) const;
	/** TOWARDS NEAREST PLACE's measure (DOS: CD 5344). */
	uint nearestPlaceDistance(uint16 lng0, int16 lat0, uint16 lng1, int16 lat1) const;
	/** Where the flight's scan finds place @p index (DOS: CD 4108), -1 outside its block. */
	int sightKey(uint16 longitude, int16 latitude, uint index) const;
	/** The row length in cells at a latitude (TABLAT), 0 before prepareNewGame. */
	uint rowCells(int latitude) const;
	/** The longitude units of one map cell at a latitude (ds:43C7): round(65536 / cells in the row). */
	uint unitsPerCell(int latitude) const;
	/**
	 * compass_angle (floppy 7DB4): the heading (256 a turn, 0 north,
	 * clockwise) from one position to another; false when they coincide.
	 */
	static bool compassAngle(uint16 fromLng, int16 fromLat, uint16 toLng, int16 toLat, byte &angle);
	/**
	 * travel_step_position without its heading update (floppy 7E87): one
	 * step along @p heading, the major axis a whole cell and the minor its
	 * share, the latitude's fraction kept in @p fraction (ds:11D9), at most
	 * one row a step; over a pole the heading turns round.
	 */
	void travelStep(uint16 &longitude, int16 &latitude, byte &fraction, byte &heading) const;

	const GameState &state() const { return _state; }
	GameState &mutableState() { return _state; }
	uint nameTableOffset() const { return GameState::kNameTable + _shift; }
	int layoutShift() const { return _shift; }
	/** Bytes of the data segment the original saves (4705 CD, 4718 floppy). */
	uint savedSize() const { return 0x1261 + _shift; }


	// ---- Ecology (ecology.cpp): the live map, vegetation and the green route ----
	enum {
		kMapCells = 50684,   ///< MAP.HSQ bytes: low nibble terrain, bits 4-5 stage, bit 6 a place
		kMapCentre = 0x62fc,
		kBulbPlace = 62      ///< the only place where ecology becomes bulb growing (seg000:6adc, record 0x7c8)
	};
	/** The live map (MAP.HSQ with its stage bits): 0x10 vegetation, 0x20 Atreides, 0x30 Harkonnen area. */
	Common::Array<byte> &map();
	/** Irrigated crop footprint reconstructed from the saved native disc history. */
	Common::Array<byte> vegetationMap();
	bool vegetationAtLimit(uint index) const;
	/** Growth steps before natural irrigation from this field first covers another place. */
	int irrigationStepsToPlace(uint source, uint destination);
	/** A new game's map: MAP.HSQ as shipped, each place's cell marked with bit 6 (seg000:01a1). */
	void resetMap();
	/** Mark the places' cells again (bit 6) after a save's stage bits were applied. */
	void markPlaceCells();
	/** map_func (seg000:b58b): the map offset of a position; -1 off the map. */
	int mapCell(uint16 longitude, int16 latitude) const;
	/** The stage bits (0x30 mask) of the cell under a position. */
	byte cellStage(uint16 longitude, int16 latitude) const;
	/** One period of an ecology job (seg000:7693 irrigation, 7711 wind trap, 767d bulbs). */
	void runEcologyJob(uint id, uint index);
	/** The new day's ecology walk (seg000:63f0): water behind wind traps, the vegetation promotion. */
	void ecologyNewDay();
	void resetEcologyLfsr() { _ecologyLfsr = 1; }
	/** seg000:6515: stamp the place's vegetation disc on the map. */
	void spreadVegetation(uint index);
	/** location_is_Atreides (seg000:5d36): a sietch or village, or a place held by the Atreides. */
	bool friendlyPlace(uint index) const;
	/** Harkonnen troops at a place, and Fremen troops attacking it (seg000:5082). */
	void countHostiles(uint index, uint &harkonnen, uint &attacking) const;
	/** compute_area_controlled_percentages (seg000:bfe3): ds:a2 Atreides, ds:a4 Harkonnen. */
	void computeAreas();
	/** The SEE RESULTS figures and their arrows; @p page when the page is drawn. */
	void updateResultTrends(bool page);
	/** Read the same totals as the results screen without changing game state. */
	ResultsSummary resultsSummary() const;
	/** A troop's own equipment (bit 7 harvester .. bit 1 bulbs) and the place's free stock (seg000:7f27). */
	void placeFreeEquipment(uint index, byte counts[7]) const;
	/** MODIFY EQUIPMENT: move one item of @p type (0 harvester .. 6 bulbs) between the troop and its place. */
	bool takeEquipment(uint id, uint type);
	bool giveEquipment(uint id, uint type);

	// ---- Story systems (story.cpp): spice shipments, COMM messages, visions ----
	enum StoryVar {
		kPaulEvents = 0x0a,      ///< bitfield_Paul_events: 0 had a vision, 1 drank the Water of Life, 4 met Stilgar
		kCurrentScene = 0x08,    ///< 1 outside a place, 0xff the desert
		kCurrentRoom = 0x0b,
		kArguing = 0x1a,         ///< menu choices made in this bargaining (ds:1a)
		kChoice = 0x9f,          ///< ACCEPT 1, REFUSE 2, ARGUE 3 (ds:9f)
		kOffers = 0xb4,          ///< four offered amounts (words, 10 kg batches)
		kDemand = 0xbc,          ///< the Emperor's demand (word, 10 kg batches)
		kFulfilment = 0xbe,      ///< last shipment / demand, 128 = exactly the demand
		kShipmentFlags = 0xbf,   ///< 0x80 armed, 0x10 demand pending, 0x20 demand seen, 0x08 short once, 0x40 generous
		kAgreed = 0xc0,          ///< the amount agreed with Duncan (word)
		kShipmentPaused = 0xc2,
		kShipments = 0xc3,       ///< demands so far
		kSightings = 0xc8,       ///< comm_sighting_count
		kUnread = 0xc9,
		kVisionType = 0xea       ///< vision_message_type_ds_ea
	};
	/** sub_12090: shipments start, the first demand is rolled today. Returns the COMM sighting to post. */
	uint16 armShipments();
	/**
	 * actions_time_in_day_3 (seg000:20a4): the demand's day, the reminders
	 * (COMM sightings from the Emperor, returned for posting), and the
	 * consequence on the fourth day (returns true).
	 */
	bool shipmentDay(uint16 &sighting);
	/** Days since the pending demand was made (the Emperor ends it on the fourth). */
	int daysSinceDemand() const;
	/** actions_time_in_day_8 (seg000:1dda): the vision reminder; false when not due. */
	bool shipmentReminderDue() const;
	/** Duncan's event 8 (seg000:2239): the offer ladder (22b1) and the smuggler bill he mentions (235f). */
	void duncanOffers();
	/**
	 * Duncan's event 9 (seg000:24ee): an accepted offer becomes the agreed
	 * amount; with @p smugglerBill (the menu of action 5, ds:476d = 1) the
	 * smuggler's bill is paid from the stock (2517), or marked refused (0x40,
	 * 2541) or argued (0x20, 252d).
	 */
	void duncanAccept(bool smugglerBill = false);
	/** Duncan's event 15 (seg000:24a3); returns the COMM sighting to post (0 none) and whether the talk ends. */
	uint16 duncanClosing(bool &endTalk);
	/** seg000:135ad: Paul enters the COMM room with Duncan after agreeing: the shipment goes. */
	bool shipmentReady() const;
	/** sub_12566: pay @p amount (10 kg batches), rate it, schedule the next demand. */
	void shipSpice(uint16 amount);
	/** A menu choice of the bargaining menu (seg000:241a, 2432, 2453) for Duncan (not the smugglers). */
	void bargainChoice(byte choice);
	/**
	 * The smugglers' trade. @p base is the 1-based COMMAND id of "a
	 * spice-harvester" (the item words follow it: CD 0xe8, floppy 0xdc),
	 * which the host looks up.
	 */
	void setItemWords(uint16 base) { _itemWords = base; }
	/** Smuggler event 8's offer (seg000:23a5-23d4): the next item in stock and its price (ds:9d); false when none. */
	bool smugglerOffer();
	/** A bargaining-menu choice with the smuggler (seg000:241a ACCEPT, 2432 REFUSE, 2453 ARGUE; tail 2496). */
	void smugglerChoice(byte choice);
	/** The new day's refill of sold-out goods (seg000:1ca5-1cd9). */
	void smugglerRestock();

	/** comm_add_person_sighting (seg000:26da): (variant << 8) | person. Returns true when "a message has arrived" is queued. */
	void addSighting(uint16 sighting);
	uint sightingCount() const;
	uint16 sighting(uint index) const; ///< 0 = oldest
	/** Picking a message in the COMM viewer (seg000:290b): marks it seen, returns the person. */
	byte viewSighting(uint index, byte &variant);
	void dropOldestSighting();

	/**
	 * The Fremen epidemic (FINDINGS.md "The Fremen epidemic"). The new day's
	 * illness picker (CD seg000:1e43, floppy 2180): at phase 0x5c, from the
	 * day ds:1156 (phase 0x5c's day + 3), the sietch or village with the most
	 * working hired troops falls ill; message 0x0f08.
	 */
	void illnessNewDay();
	/** Chani's cure, once a period (CD 1d9f -> 1e01 -> 1eda, floppy 20e2 -> 2146 -> 21f5). */
	void chaniCurePeriod();
	/** STAY HERE to Chani (CD 9548, floppy a00c): at a place with ill troops the cure moves on by 0x10. */
	void chaniStaysHere(uint character);
	/** location_does_location_house_an_ill_troop (CD 1e24; the floppy's 2169 tests the first troop only). */
	bool illTroopAt(uint index) const;
	/** ds:11db: the latest place with an illness, -1 none. */
	int illnessPlace() const;
	/**
	 * CD seg000:1ebe: a troop Chani cured (speech 0x800), met while the phase
	 * is 0x60-0x63, brings phase 0x64. The floppy has no such code: its
	 * contact line "Oh! Chani isn't with you..." carries action 12.
	 */
	void curedTroopMet(uint id);
	/** A map contact closes (CD 7b81, floppy 889f): the troop's cured bit (speech 0x800) goes. */
	void clearCuredBit(uint id);

	/** queue_vision_message (seg000:29ee/29f0): (sender << 8) | type, with an optional place pointer. */
	void queueVision(uint16 id, uint16 location = 0);
	uint visionCount() const;
	void vision(uint index, uint16 &id, uint16 &location) const;
	void dequeueVision();
	void purgeVisions(byte sender, uint16 location);
	void purgeArrivalVisions();
	/**
	 * A scripted scene's bytes, from its CD code offset (0x1321 the COMM room
	 * gathering, 0x12f8 the map lesson, ...), read from this release's
	 * executable. False when the executable was not found.
	 */
	bool sceneScript(uint16 cdOffset, Common::Array<byte> &bytes) const;
	/** The scene dialogue event 3 starts at the current phase (seg000:a1f7), as a CD offset. */
	uint16 phaseSceneScript() const;
	/** The Emperor's patience ran out (pending_room_screen_request 7, seg000:215f); cleared by reading. */
	bool takeEmperorEnding() {
		const bool e = _emperorEnding;
		_emperorEnding = false;
		return e;
	}
	/**
	 * Stilgar's event 8 (seg000:2ccf, run after his line through ds:227e):
	 * Paul has heard of the Water of Life; if he accepted (ds:9f = 1) he
	 * drinks it: 1 = he lives (charisma >= 100), 2 = he dies; 0 = no drink.
	 */
	uint stilgarWaterOfLife();
	/**
	 * Stilgar's event 9 (seg000:2d2c): the final attack. The shipments stop
	 * (ds:c2 + 1) and the army troops with atomics (occupation 4, equipment
	 * bit 2) are chosen; returns them. (Their march, seg000:84a6, is not built.)
	 */
	void finalAttackTroops(Common::Array<uint> &ids);
	/**
	 * prepare_location_data_for_condit (seg000:331e): stage a place for the
	 * dialogue conditions and placeholders: ds:11ce the place, ds:4d
	 * appearance, ds:4e its names ((first << 8) | last), ds:50 its region,
	 * ds:51 status, ds:52 spice density, ds:53 the free equipment mask,
	 * ds:54 water, ds:55-5b its stock, ds:5c/5e the Fremen troops' bits,
	 * ds:60-92 the troop counts (34a5), ds:94/96/9c the forces (33be), ds:f7
	 * the characters there (3385) and the nearest places with their compass
	 * points (5274).
	 */
	void stageLocationForConditions(uint index);
	/**
	 * The two companions shown in the panel (ui_hud_companion_1/2,
	 * ds:1152/1153; 0xff empty). Joining (seg000:9673) takes the first free
	 * slot; with both taken the first companion is sent home (returned) and
	 * the second moves up. Leaving (seg000:9655) closes the gap. @p slot,
	 * when given, is the box the newcomer takes (-1 if already there).
	 */
	/** COME WITH ME / STAY HERE's record changes (flag 0x40, the stamps) and the ds:10 bit. */
	void setTravelling(uint character, bool with);
	/** 97cf: the talk with @p character closes (flags 0x20 set, 0x04 cleared). */
	void talkEnded(uint character);
	int addCompanion(uint character, int *slot = nullptr);
	void removeCompanion(uint character);
	byte companion(uint slot) const { return _state.vars[ds(0x1152 + slot)]; }
	/** sub_11071: phase 0x14's first vision, when Paul waits alone in the desert. */
	void firstVision();

	// ---- Troop marches (troops.cpp) and battles (battle.cpp) ----
	/** Seed the two battle generators (not saved; dune_rng_seed pins them). */
	void seedRandom();
	uint randMasked(uint mask) {
		// DOS keeps this generator separate from the rolling word at ds:0.
		// Amiga and Sega CD retain their existing behavior until compared.
		return (amiga() || segaCd()) ? rollRandom(0x10000) & mask : lcgRandMasked((uint16)mask);
	}
	/** rand (seg000:e3cc) and rand_masked (e3b7): LCGs outside the save, so a reload rerolls. */
	uint16 lcgRand();
	uint16 lcgRandMasked(uint16 mask);
	uint16 floppyDisplayRandom(uint16 mask);
	/** dune_fix_leto_loop: Leto is in no room after his death (phase 0x4c); off = as the original. */
	void setFixLetoLoop(bool on) { _fixLetoLoop = on; }
	bool fixLetoLoop() const { return _fixLetoLoop; }
	/**
	 * dune_fix_lost_chani (DOS): a Chani who travels with Paul when phase
	 * 0x60 writes her into the Harkonnen palace stays with him, and leaves
	 * him when phase 0x64 takes her to a fortress; off = as the original.
	 */
	void setFixLostChani(bool on) { _fixLostChani = on; }
	bool fixLostChani() const { return _fixLostChani; }
	/**
	 * dune_fix_celimyn_tuek: the initial data gives Celimyn-Tuek (names 0x0c,
	 * 0x05) the discovery phase 0xff, which the phase compares (floppy
	 * seg000:6257, 6340, 7f56) never reach. On: the byte becomes 0x58 at new
	 * game and after a load (in memory; a save writes it). Off = as the original.
	 */
	void setFixCelimynTuek(bool on) { _fixCelimynTuek = on; }
	bool fixCelimynTuek() const { return _fixCelimynTuek; }
	/** Apply dune_fix_celimyn_tuek to the current state (no-op when off or already fixed). */
	void applyCelimynTuekFix();
	/** The place a troop stands at (or marches to), -1 if none. */
	int troopPlace(uint id) const;
	static uint16 placeOffset(uint index);
	/**
	 * troop_issue_move_order (seg000:84a6); false when refused. The
	 * prospectors ignore @p dest and march to the head of their queue
	 * (prospector_sync_destination_queue, 848f), false when it is empty.
	 */
	bool issueMoveOrder(uint id, uint dest);
	/**
	 * GO & SEARCH FOR EQUIPMENT (CD seg000:7734 army, 775c ecology, 776d
	 * spice; floppy 8498, 84c0, 84d1): the item the troop's class looks for,
	 * 0 harvester .. 6 bulbs (a spice troop: harvester, then orni; army:
	 * krys, laser guns, weirding modules, atomics; ecology: bulbs), or -1
	 * when it has them all ("I have all the equipment I need!", ds:23 = 0x0f).
	 */
	int searchedEquipment(uint id) const;
	/**
	 * CD only (seg000:77d7, not in the floppy): the item is free at the
	 * troop's own place (two ornis where Paul is, ds:1150), so the troop
	 * takes it there; ds:3d/3e/3f are staged as MODIFY EQUIPMENT's tail
	 * does (7d81). False when there is none to take.
	 */
	bool searchEquipmentHere(uint id, uint item);
	/**
	 * seg000:7f90 (floppy 8ca1): the nearest place with the item free, -1
	 * none. Places 2.. (not the two palaces), known (status bit 7 clear),
	 * not a fortress (type < 0x28), not the troop's own; distance
	 * max(|dlng| >> 8, |dlat|) under 50, a quarter for a village (type >=
	 * 0x21); the free count less the troops already marching there for the
	 * same item (8018), and one orni kept for Paul's place before phase 0x50.
	 */
	int equipmentSearchTarget(uint id, uint item, uint *distance = nullptr) const;
	/**
	 * seg000:77b4-77bd: the march out (troop +0c the place left, +0e the
	 * item and its bit, 84a6). The occupation (class | 3) is already set.
	 */
	bool startEquipmentSearch(uint id, uint item, uint target);
	/**
	 * The prospectors' destinations (ARRAY_PTR_Location_prospector_destinations,
	 * CD ds:11d3, floppy 11e0): three place offsets, 0 ends the list.
	 */
	uint16 prospectorDestination(uint slot) const {
		return slot < 3 ? READ_LE_UINT16(_state.vars + ds(0x11d3) + 2 * slot) : 0;
	}
	void setProspectorDestination(uint slot, uint16 offset) {
		if (slot < 3)
			WRITE_LE_UINT16(_state.vars + ds(0x11d3) + 2 * slot, offset);
	}
	/** seg000:8347: drop the queue's head. */
	void shiftProspectorQueue();
	/** Place index of a place offset (0x100 + 28 i), -1 for none. */
	int placeIndex(uint16 offset) const;
	/**
	 * Would troop @p id at @p place make both halves meet there, the
	 * condition of the north/south quarrel (fremenQuarrel): the spice troops
	 * there (occupation & 0x2f == 0) and the troop itself if it mines, from
	 * the north and the south (troop byte 0x12 bit 7). Motivation is left out
	 * (it falls with time), so the answer is the cautious one.
	 */
	bool wouldQuarrel(uint id, uint place) const;
	/**
	 * Test setup (dune_story_setup=hemispheres): a northern and a southern
	 * Fremen troop hired as spice miners at one sietch away from Paul,
	 * motivation 30; returns false when no such pair exists.
	 */
	bool prepareQuarrelTest(uint &north, uint &south, uint &place);
	/**
	 * Test setup (dune_story_setup=saboteurs): troop @p miner (the first one
	 * the saboteurs can reach, speech bit 6) hired as a spice miner with a
	 * harvester at its prospected place, which gets spice if it has none.
	 * Returns false when no such troop exists.
	 */
	bool prepareSaboteurTest(uint &miner, uint &place);
	/** Test setup: make @p place a prospected, unexhausted spice field. */
	void prepareFieldForTest(uint place);
	/**
	 * The daily worm chance of a harvester at @p place, out of 256 (CD
	 * seg000:716b: ds:1141 + the region, the place's first name): 0x0d near
	 * Arrakeen up to 0x80 in the regions 5 and 12.
	 */
	byte wormChance(uint place);
	/** Test setup: put troop @p id at @p place with @p job and @p equipment (hired, away from any march). */
	void placeTroopForTest(uint id, uint place, byte job, byte equipment);
	/** The small rules' test (dune_story_setup=small-rules): a hired troop at a sietch away from Paul. */
	bool prepareSmallRulesTest(uint &id, uint &place);
	/** A troop record byte, for the story setups' tests. */
	byte &troopByteForTest(uint id, uint offset) { return troopByte(id, offset); }
	/**
	 * End-game test setups (dune_story_setup=ecology-win / endless-play /
	 * final-battle): every Harkonnen fortress but @p keep (-1 none) becomes
	 * a sietch with its Harkonnens gone, as if taken two days ago. Returns
	 * the number of places still not Atreides.
	 */
	uint takeFortsForTest(int keep);
	/** Point @p sietch's vegetation disc (bytes 0x0b-0x0e) at @p target with @p radius and spread it (seg000:6515). */
	void greenOverForTest(uint sietch, uint target, uint radius);
	/**
	 * The final attack launched (ds:c2 = 6): @p count Fremen troops of 2000
	 * men with every weapon attack the Harkonnen palace (occupation 6, the
	 * palace in battle), as Stilgar's troops do when they arrive (8604).
	 */
	void finalBattleForTest(uint count, Common::Array<uint> &ids);
	/** ESPIONAGE (seg000:6a45): march to the nearest hidden fort within 30 cells. */
	bool startEspionage(uint id);
	/** The espionage job without its march; the fort to march to, or -1. */
	int prepareEspionage(uint id);
	/** The fort ESPIONAGE sends troop @p id to (the nearest hidden one within 30 cells), or -1. */
	int espionageTarget(uint id) const;
	/** ESPIONAGE's mark: bit 0x40 of the troop's byte 0x10 goes (floppy 77ec, CD 6a52). */
	void clearEspionageReport(uint id);
	/** seg000:5274's distance between two places: max(|dlng| >> 8, |dlat|). */
	uint placeDistance(uint a, uint b) const;
	/** The nearest hidden fortress or palace (the ds:e2/e4 part of seg000:5274). */
	int nearestHiddenHarkonnen(uint from, uint &dist) const;
	/** location_has_battle (seg000:627e). */
	bool placeInBattle(uint index) const;
	/** seg000:33be: forces and balance (ds:94, 96, 9c); returns the balance. */
	byte battleForces(uint index, uint &harkonnen, uint &fremen);
	static byte battleBalance(uint harkonnen, uint fremen);
	uint troopStrength(uint id, bool withPaul = false);
	/** MASSIVE ATTACK (seg000:7317); true when the place is won. */
	bool massiveAttack(uint index);
	/** seg000:83fd: every hired troop at the place attacks. */
	void startAttack(uint index);
	/** seg000:1243: 10 000 men with atomics training at locations 2-4. */
	bool finalAttackReady() const;
	/** ds:46d9: a pending death (4 shot on arrival, 6 killed in battle); cleared by reading. */
	byte takePaulFate() {
		const byte f = _paulFate;
		_paulFate = 0;
		return f;
	}
	/**
	 * seg000:6f78 / 6fb0: charisma with the motivation spill. Returns the
	 * spill, the change of charisma / 4 added to every troop's motivation.
	 */
	int changeCharisma(int delta);
	/**
	 * CD 2170 (floppy 2488), on every landing at @p arrived: the characters
	 * waiting in room 1 of another sietch or the palace go further in, those
	 * left in the desert walk to the nearest place (221d).
	 */
	void arrivalShuffle(uint arrived);
	/** CD 1d66 (floppy 20a8), a new day: a character whose place changed kind, or whose room is past its table, is put in room 1. */
	void dailyRoomFixup();
	/** STAY HERE in the open desert: the record keeps the desert position (ds:4 longitude, ds:6 fine << 8 | row). */
	void settleCharacterInDesert(uint index, uint16 longitude, int16 latitude, byte fine);
	/**
	 * The battle gauge at @p index (floppy 6e98, CD 60f8): 0x80 even, higher
	 * the Fremen ahead. The place panel and ds:fd (the chiefs' lines) read it.
	 */
	byte battleGauge(uint index) const;
	/** seg000:6144: ds:fd = the gauge | 1. */
	void seedBattleGauge(uint index);
	/**
	 * DOS: the sprite of ATTACK.HSQ a night battle shows between sky and ground,
	 * kept in ds:11dd (floppy ds:11ea), 0x31 until a battle at a place sets it.
	 */
	void setBattleSprite(uint index);
	byte battleSprite() const { return _state.b(ds(0x11dd)); }
	/** actions_time_in_day_4 (CD 1f64, floppy 227c): the Harkonnen raid on a sietch. */
	void harkonnenRaid();
	/** The byte that skips the next raid (CD ds:11bc, floppy ds:11c9), set by every attack period (739e). */
	uint raidSuppressOffset() const { return _floppy ? 0x11c9 : 0x11bc; }
	/** harkonnen_pick_attack_target (CD 2017, floppy 232f): the target and the fort the raiders come from. */
	bool pickRaidTarget(uint &target, uint &source);
	/** How many places its walk visits, from the first: on DOS it ends before the first name of 8 or more. */
	uint raidedPlaceCount() const;
	/** The fortress a raid on sietch @p index would come from, -1 none (stages the place when @p stage). */
	int raidSource(uint index, bool stage = true);
	/** map_close_troop_contact_popup (CD 7b7c-7b89, floppy 889a-88a7): the contact's day in byte 0x14. */
	void troopContacted(uint id);
	/** SPECIALIZE IN ARMY / ECOLOGY accepted (CD 6abf, floppy 7859): the harvester (equipment bit 7) is left behind. */
	void dropHarvester(uint id);
	/** Test setups (dune_story_setup=chani): a fort won (7443) / a sietch lost (74b6). */
	void winFortForTest(uint index) { fortressWon(index); }
	void loseSietchForTest(uint index) { battleLost(index); }
	/** Test setups: a troop byte (motivation 0x15, army skill 0x17, ...). */
	void setTroopByteForTest(uint id, uint offset, byte value) { troopRecord(id)[offset] = value; }

private:
	bool findTables();
	static bool readExecutable(const char *name, Common::Array<byte> &image, StartupLog &log);
	static bool readDosProgram(bool floppy, Common::Array<byte> &image, uint &found, StartupLog &log);

	GameState &_state;
	Resource &_resources;
	StartupLog &_log;
	uint _palaceTable, _pointerTable;
	int _shift;
	bool _tablesFound;
	bool _floppy;
	bool _amiga = false;
	bool loadAmigaInitialData();
	const Common::Array<byte> *_segaCdProgram = nullptr;
	bool loadSegaCdData();  ///< segacd_world.cpp
	/**
	 * Floppy CS:3412, CD seg000:316e: the troops of the current place standing
	 * in the current room: the hired ones (chiefs, by slot), the last one not hired
	 * yet (the Fremen) and a beaten Harkonnen troop (the captain); 0 for
	 * none. The original has eight chief slots and takes its counter modulo
	 * 8 (CS:344e, CD 31aa), so a ninth chief takes the first slot again and
	 * the count starts over. prospectorSlot receives the slot of the
	 * prospectors' troop plus one, as noted when that troop was placed
	 * (ds:42c7, CD 476b), else 0.
	 */
	void classifyRoomTroops(Common::Array<uint> &chiefs, uint &fremen, uint &captain, uint &prospectorSlot) const;
	uint roomKey() const { return (currentLocation() << 8) | room(); }

	// The last build (buildRoomTroops); not part of a save, as in the original.
	Common::Array<uint> _builtChiefs;
	uint _builtFremen = 0, _builtCaptain = 0, _builtProspectorSlot = 0;
	int _builtRoom = -1; ///< roomKey() of that build
	bool _fixLetoLoop = false;
	bool _fixLostChani = false;
	bool _fixCelimynTuek = false;
	Common::Array<byte> _tablat;
	uint _harvestRemainder;
	byte _requestedPhase = 0;

	void runPeriod();
	bool dayChangedSinceLastPeriod() const;
	/** The phase 0x64 callback (CD seg000:1f13, floppy 222e): Chani to a Harkonnen fortress, Feyd-Rautha's COMM message. */
	void chaniPrisoner();
	/** The cure step (CD 1eda, floppy 21f5) for Chani at @p index. */
	void chaniCureStep(uint index);
	void rollDemand(uint16 &sighting);
	void findSceneScripts(const Common::Array<byte> &image);
	Common::Array<byte> _code;  ///< the executable's image, for the scripted scenes
	Common::Array<byte> _mapTroopIconData;
	uint16 _mapTroopIconBase = 0x169b;
	uint _troopOnScreen = 0;
	Common::Array<byte> _daySuffixes; ///< see daySuffix()
	Common::Array<byte> _shipmentFlight;
	Common::Array<byte> _mouthRects; ///< the CD's DS:27fa, 17 x (x0, y0, x1, y1)
	int _scriptBase = -1;
	int _scriptDelta = 0;
	bool _emperorEnding = false;
	Common::Array<byte> _map;
	uint16 _ecologyLfsr = 1;
	void raiseSkill(uint id, uint skillClass, byte amount);
	uint16 _rngA = 1, _rngB = 1, _floppyDisplayRng = 1;
	bool _legacyCampaignRng = false;
	uint16 _itemWords = 0xe8; ///< the COMMAND id of "a spice-harvester" (setItemWords)
	void smugglerBuy(uint record);
	uint _roomRotations = 0; ///< landings so far, for dune_room_rotations
	byte _paulFate = 0;
	byte *troopRecord(uint id);
	void unlinkTroop(uint id);
	uint linkTroop(uint id, uint index);
	/** An arriving DOS Fremen troop at a full place (seg000:85cc). */
	void makeRoomForArrival(uint id, uint index);
	void registerEquipment(uint id, uint index, int sign, byte mask = 0xff);
	void removeFromPlay(uint id);
	void applyJob(uint id, byte job);
	/** The north/south quarrel on a new day (floppy sub_9A58 9A95, CD 6e20). */
	void fremenQuarrel(uint id, uint index);
	/**
	 * troop_location_do_stuff_upon_new_day (CD 6e20, floppy 7b88), the first
	 * thing the spice, army and irrigation handlers do on a day's first
	 * period: the fortress conversion, the sietch's ring (6cfc), the
	 * motivation decay after 8 days without contact, the quarrel.
	 */
	void troopNewDay(uint id, uint index);
	/** seg000:6d19 (floppy 7a81): a troop under 20 (x 10 men) joins the smallest other troop at its place. */
	bool mergeSmallTroop(uint id);
	/** seg000:6d7b (floppy 7ae3): every 64 periods, 1 off the skills the job's class mask marks. */
	void skillDecay(uint id);
	bool fortressConversion(uint index);
	/** seg000:6f93 (floppy 7cfb): motivation - @p amount; below 5 the troop sulks. */
	void lowerMotivation(uint id, byte amount);

	bool travelSubstep(uint id);
	void travelSubsteps(uint id, uint n);
	void troopTravelStep(uint id);
	void troopArrive(uint id);
	uint battleLoss(uint x, uint id);
	void troopCaptured(uint id);
	void harkonnenStrike(uint id, uint index, uint h);
	bool fremenStrike(uint id, uint index);
	void attackTick(uint id, uint index);
	void afterBattleWonHired(uint index, bool fortress);
	void battleWon(uint index);
	/** location_battle_won_for_fortress (CD seg000:7443, floppy 81a7). */
	void fortressWon(uint index);
	void battleWonTail(uint index);
	void gatherAtomics(uint index);
	void battleLost(uint index);
	void militaryTraining(uint id, uint index);
	void espionageTick(uint id, uint index);
	void palaceFalls();
	void paintArea(uint index, byte stage, uint radius);
	template<typename F> void forDisc(uint16 longitude, int16 latitude, uint radius, int limit, F cell);
	bool loadTablat();
	void mineSpice(uint id, uint locationIndex);
	/** seg000:6b96: can the troop mine here; the stopped bit follows the answer. */
	bool spiceMiningViable(uint id, uint locationIndex);
	/** The troop's daily slot: the period whose low nibble is the troop id's (seg000:705c, 715c). */
	bool troopRepairSlot(uint id) const;
	/** seg000:714c: the day's worm roll for a troop with a harvester (and the saboteurs first). */
	void harvesterEvents(uint id, uint locationIndex);
	/** seg000:71bc: the Harkonnen saboteurs' daily roll. */
	void sabotage(uint id, uint locationIndex);
	/** seg000:725f: an army troop at a place with saboteurs hunts them instead of training. */
	void huntSaboteurs(uint id, uint locationIndex);
	void prospect(uint id, uint locationIndex);
	void raiseSpiceSkill(uint id, byte amount);
	uint rollRandom(uint range); ///< the executable's rolling random word at ds:0 (a 16-bit LFSR here)
	uint16 word(uint cdOffset) const { return READ_LE_UINT16(&_state.vars[ds(cdOffset)]); }
	void setWord(uint cdOffset, uint16 value) { WRITE_LE_UINT16(&_state.vars[ds(cdOffset)], value); }
	byte &troopByte(uint id, uint offset) { return _state.vars[kTroopTable + (id - 1) * kTroopSize + offset]; }
	byte &locationByte(uint index, uint offset) {
		return _state.vars[Location::kTableOffset + index * Location::kRecordSize + offset];
	}
};

/** Unpack an LZEXE 0.91 compressed DOS executable (the floppy's DUNEPRG.EXE). */
bool unpackLzexe(const Common::Array<byte> &packed, Common::Array<byte> &unpacked);

} // namespace Dune

#endif // ENGINES_DUNE_WORLD_H
