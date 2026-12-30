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

/*
 * The data-segment layout comes from madmoose's dune-rust (crates/savegame)
 * and OpenRakis' annotated DNCDPRG_RECENT.ASM: the location records at
 * 0x100 (sub_15274, sub_15344), the character records at 0xfd8 (sub_193DF,
 * sub_19F40), the room tables and their pointer table at DS:0x13c4
 * (sub_13EFE, sub_13F27, _sub_15E4F_calc_SAL_index), and the player's
 * position bytes 4-11.
 */

#include "dune/amiga.h"
#include "dune/world.h"

#include "common/config-manager.h"
#include "common/endian.h"
#include "common/file.h"
#include "common/util.h"

#include "dune/debug.h"
#include "dune/resource.h"
#include "dune/text.h"

namespace Dune {

// The first bytes of the data segment: time 2, throne room (0x200a), the
// position bytes. Identical on both releases.
static const byte kDataSegmentHead[12] = { 0x00, 0x00, 0x02, 0x00, 0x0a, 0x20, 0x80, 0x01, 0x20, 0x00, 0x00, 0x0a };
// The palace room table's first record (the balcony), see palace.h.
static const byte kPalaceTableHead[5] = { 76, 2, 0, 253, 0 };

World::World(GameState &state, Resource &resources, StartupLog &log) :
		_state(state), _resources(resources), _log(log), _palaceTable(0), _pointerTable(0), _shift(0),
		_tablesFound(false), _floppy(false), _harvestRemainder(0) {
	seedRandom();
}

// ---- LZEXE --------------------------------------------------------------------

namespace {

struct LzexeBits {
	const Common::Array<byte> &data;
	uint position;
	uint16 buffer;
	uint count;
	bool ok;

	LzexeBits(const Common::Array<byte> &d, uint start) : data(d), position(start), buffer(0), count(0), ok(true) {
		reload();
	}
	void reload() {
		if (position + 2 > data.size()) {
			ok = false;
			buffer = 0;
		} else {
			buffer = READ_LE_UINT16(data.data() + position);
		}
		position += 2;
		count = 16;
	}
	uint bit() {
		const uint b = buffer & 1;
		if (--count == 0)
			reload();
		else
			buffer >>= 1;
		return b;
	}
	byte next() {
		if (position >= data.size()) {
			ok = false;
			return 0;
		}
		return data[position++];
	}
};

} // namespace

// The scheme of LZEXE 0.91 (Fabrice Bellard, 1989) as documented by
// unlzexe: a bit says literal (1) or match; a second bit picks a short
// match (2-5 bytes, 8-bit distance) or a long one (13-bit distance, length
// in the low bits with an escape for longer runs, the segment marker and
// the end).
bool unpackLzexe(const Common::Array<byte> &packed, Common::Array<byte> &unpacked) {
	unpacked.clear();
	if (packed.size() < 32 || packed[0] != 'M' || packed[1] != 'Z' || memcmp(packed.data() + 28, "LZ91", 4) != 0)
		return false;
	const uint headerParagraphs = READ_LE_UINT16(packed.data() + 8);
	const uint codeSegment = READ_LE_UINT16(packed.data() + 22);
	const uint loader = (headerParagraphs + codeSegment) * 16;
	if (loader + 16 > packed.size())
		return false;
	const uint packedParagraphs = READ_LE_UINT16(packed.data() + loader + 8);
	if (packedParagraphs * 16 > loader)
		return false;
	LzexeBits bits(packed, loader - packedParagraphs * 16);
	unpacked.reserve(loader * 2);
	for (;;) {
		if (!bits.ok)
			return false;
		if (bits.bit()) {
			unpacked.push_back(bits.next());
			continue;
		}
		int length;
		int distance;
		if (!bits.bit()) {
			length = (int)(bits.bit() << 1);
			length |= (int)bits.bit();
			length += 2;
			distance = (int)bits.next() - 256;
		} else {
			const byte low = bits.next();
			const byte high = bits.next();
			distance = (int)(((high & 0xf8) << 5) | low) - 8192;
			length = (high & 7) + 2;
			if (length == 2) {
				length = bits.next();
				if (length == 0)
					break; // end of the stream
				if (length == 1)
					continue; // segment change
				++length;
			}
		}
		if ((int)unpacked.size() + distance < 0)
			return false;
		for (int i = 0; i < length; ++i)
			unpacked.push_back(unpacked[unpacked.size() + distance]);
	}
	return !unpacked.empty();
}

// ---- initial data -------------------------------------------------------------

bool World::readExecutable(const char *name, Common::Array<byte> &image, StartupLog &log) {
	Common::File file;
	if (!file.open(Common::Path(name)))
		return false;
	Common::Array<byte> raw;
	raw.resize(file.size());
	if (file.read(raw.data(), raw.size()) != raw.size())
		return false;
	if (raw.size() >= 32 && memcmp(raw.data() + 28, "LZ91", 4) == 0) {
		if (!unpackLzexe(raw, image)) {
			log.line(Common::String::format("World: %s could not be unpacked (LZEXE)", name));
			return false;
		}
		return true;
	}
	image = raw;
	return true;
}

// Use the same structural checks for the startup warning and for loading.
// A data-segment header by itself also occurs in truncated executables.
bool World::readDosProgram(bool floppy, Common::Array<byte> &image, uint &found, StartupLog &log) {
	if (!readExecutable(programName(floppy), image, log))
		return false;
	for (uint p = 0; p + GameState::kSize <= image.size(); ++p) {
		if (memcmp(image.data() + p, kDataSegmentHead, sizeof(kDataSegmentHead)) != 0)
			continue;
		for (uint palace = 0x1000; palace + sizeof(kPalaceTableHead) <= GameState::kSize; ++palace) {
			if (memcmp(image.data() + p + palace, kPalaceTableHead, sizeof(kPalaceTableHead)) != 0)
				continue;
			for (uint q = palace + 60; q + 2 <= GameState::kSize; ++q) {
				if (READ_LE_UINT16(image.data() + p + q) != palace || q < 0x40)
					continue;
				const uint pointers = q - 2 * Location::kPalace;
				// These two recognized layouts belong to different DOS releases.
				if ((floppy && palace == 0x1225 && pointers == 0x13c4) ||
						(!floppy && palace == 0x1232 && pointers == 0x13d1))
					break;
				found = p;
				return true;
			}
			break; // findTables uses the first palace table too.
		}
	}
	log.line(Common::String::format("World: %s has no recognized initial data for this edition", programName(floppy)));
	return false;
}

bool World::hasProgram(bool floppy, StartupLog &log) {
	Common::Array<byte> image;
	uint found = 0;
	return readDosProgram(floppy, image, found, log);
}

bool World::loadAmigaInitialData() {
	Common::File file;
	if (!file.open(Common::Path("dune"))) {
		_log.line("World: the Amiga executable \"dune\" was not found; starting from an empty state");
		return findTables();
	}
	Common::Array<byte> raw(file.size());
	if (file.read(raw.data(), raw.size()) != raw.size())
		return false;
	Common::Array<byte> code;
	Common::Array<uint32> relocations;
	int delta = 0;
	if (!loadAmigaHunks(raw, code, relocations) ||
			!amigaInitialDataSegment(code, relocations, _state.vars, GameState::kSize, delta)) {
		_log.line("World: the Amiga executable has no data segment we recognise");
		return findTables();
	}
	_amiga = true;
	_floppy = false; // CD layout (amiga.cpp converts to it)
	_code = code;
	_scriptBase = 0;
	_scriptDelta = delta;
	_log.line(Common::String::format("World: initial data from the Amiga executable (%u relocations, scripts at delta %d)",
			relocations.size(), delta));
	return findTables();
}

bool World::loadInitialData() {
	_mapTroopIconData.clear();
	_daySuffixes.clear();
	_shipmentFlight.clear();
	_mouthRects.clear();
	if (_resources.amiga())
		return loadAmigaInitialData();
	if (_segaCdProgram)
		return loadSegaCdData();
	_floppy = _resources.dosFloppy();
	const char *used = programName(_floppy);
	Common::Array<byte> image;
	uint found = 0;
	if (!readDosProgram(_floppy, image, found, _log)) {
		_log.line("World: no valid executable for this DOS edition");
		return false;
	}
	const uint available = MIN<uint>(GameState::kSize, image.size() - found);
	memcpy(_state.vars, image.data() + found, available);
	// The flat map's figure scripts (floppy ds:169b-195e, read by CS:750a and
	// 75c1; CD ds:1672-1935, read by 6770 and 6827) lie beyond
	// GameState::kSize (0x1500): keep the executable's bytes, not the save's.
	// The two blocks differ in the pointers of their three word tables (the CD's
	// are 0x29 lower) and in one byte of an unused record.
	_mapTroopIconBase = _floppy ? 0x169b : 0x1672;
	if (found + _mapTroopIconBase + kMapTroopIconBytes <= image.size()) {
		_mapTroopIconData.resize(kMapTroopIconBytes);
		memcpy(_mapTroopIconData.data(), image.data() + found + _mapTroopIconBase, kMapTroopIconBytes);
	}
	// The results page's endings of the day number (read by floppy CS:bea6, CD
	// bfa7), seven languages' worth; the floppy uses the first three.
	const uint suffixes = found + (_floppy ? 0x2a36 : 0x251a);
	if (suffixes + 7 * 8 <= image.size())
		_daySuffixes.assign(image.begin() + suffixes, image.begin() + suffixes + 7 * 8);
	// The floppy's COMM projector reads consecutive (sprite, x, y)
	// words at DS:15db; the word after the thirtieth position is -1.
	if (_floppy && found + 0x1691 <= image.size() && READ_LE_UINT16(image.data() + found + 0x168f) == 0xffff)
		_shipmentFlight.assign(image.data() + found + 0x15db, image.data() + found + 0x168f);
	// The CD has the same thirty records at DS:15b2 (seg000:263f).
	if (!_floppy && found + 0x1668 <= image.size() && READ_LE_UINT16(image.data() + found + 0x1666) == 0xffff)
		_shipmentFlight.assign(image.data() + found + 0x15b2, image.data() + found + 0x1666);
	// Beyond GameState::kSize: the CD's mouth rectangles (DS:27fa).
	if (!_floppy && found + 0x27fa + 17 * 8 <= image.size())
		_mouthRects.assign(image.data() + found + 0x27fa, image.data() + found + 0x27fa + 17 * 8);
	findSceneScripts(image);
	_log.line(Common::String::format("World: initial data from %s at %u (%u bytes)", used, found, available));
	return findTables();
}

bool World::mouthRect(uint portrait, Common::Rect &rect) const {
	if (portrait * 8 + 8 > _mouthRects.size())
		return false;
	const byte *r = _mouthRects.data() + portrait * 8;
	const uint16 x0 = READ_LE_UINT16(r), y0 = READ_LE_UINT16(r + 2);
	const uint16 x1 = READ_LE_UINT16(r + 4), y1 = READ_LE_UINT16(r + 6);
	if (x0 >= x1 || y0 >= y1 || x1 > 320 || y1 > 200)
		return false; // not the table this program has there
	rect = Common::Rect(x0, y0, x1, y1);
	return true;
}

void World::findSceneScripts(const Common::Array<byte> &image) {
	// The scripted scenes (the "Continue..." sequences, seg000:1707) live in
	// the code segment. The phase-scene handler (seg000:a1f7) loads four of
	// their offsets as immediates: mov bl,[2a]; mov ax,X; cmp bl,14h; jb;
	// mov ax,..; cmp bl,18h; ... The first, 0x12f8 on the CD (0x16c2 on the
	// floppy), is the prospector's map lesson, whose bytes are 0e 10 ff; that
	// fixes where the code segment starts in the image (512 for the CD file,
	// 0 for the unpacked floppy program).
	_scriptDelta = 0;
	_scriptBase = -1;
	static const byte kHead[] = { 0x8a, 0x1e, 0x2a, 0x00, 0xb8 };
	for (uint p = 0; p + 32 <= image.size(); ++p) {
		if (memcmp(image.data() + p, kHead, sizeof(kHead)) || image[p + 7] != 0x80 || image[p + 8] != 0xfb ||
				image[p + 9] != 0x14)
			continue;
		const uint16 x = READ_LE_UINT16(image.data() + p + 5);
		const uint headerSize = image.size() > 0x20 && image[0] == 'M' && image[1] == 'Z' ?
				READ_LE_UINT16(image.data() + 8) * 16u : 0u;
		const uint candidates[2] = { 0, headerSize };
		for (uint c = 0; c < 2; ++c) {
			const uint at = candidates[c] + x;
			if (at + 3 <= image.size() && image[at] == 0x0e && image[at + 1] == 0x10 && image[at + 2] == 0xff) {
				_scriptBase = (int)candidates[c];
				_scriptDelta = (int)x - 0x12f8;
				break;
			}
		}
		if (_scriptBase >= 0)
			break;
	}
	if (_scriptBase < 0) {
		_log.line("World: the scripted scenes were not found in the executable");
		return;
	}
	_code = image;
	_log.line(Common::String::format("World: scripted scenes at code offset delta %d", _scriptDelta));
}

bool World::sceneScript(uint16 cdOffset, Common::Array<byte> &bytes) const {
	bytes.clear();
	if (_scriptBase < 0)
		return false;
	const int at = _scriptBase + cdOffset + _scriptDelta;
	if (at < 0 || (uint)at >= _code.size())
		return false;
	for (uint i = 0; i < 96 && (uint)at + i < _code.size(); ++i)
		bytes.push_back(_code[at + i]);
	return true;
}

uint16 World::phaseSceneScript() const {
	// seg000:a1f7 (dialogue event 3).
	const byte phase = _state.b(GameState::kPhase);
	return phase < 0x14 ? 0x12f8 : phase < 0x18 ? 0x134f : phase < 0x30 ? 0x1370 : 0x12db;
}

bool World::findTables() {
	_tablesFound = false;
	_palaceTable = _pointerTable = 0;
	_shift = 0;
	if (_segaCdProgram) {
		// loadSegaCdData() rebuilt the CD layout: palace table and pointers
		// at the CD's offsets (its room codes are screen numbers, see there).
		_palaceTable = 0x1225;
		_pointerTable = 0x13c4;
		_state.nameTable = (uint16)GameState::kNameTable;
		_tablesFound = true;
		return true;
	}
	for (uint p = 0x1000; p + sizeof(kPalaceTableHead) <= GameState::kSize; ++p) {
		if (memcmp(_state.vars + p, kPalaceTableHead, sizeof(kPalaceTableHead)) == 0) {
			_palaceTable = p;
			break;
		}
	}
	if (!_palaceTable) {
		_log.line("World: palace room table not found in the data segment");
		return false;
	}
	for (uint p = _palaceTable + 60; p + 2 <= GameState::kSize; p += 1) {
		if (READ_LE_UINT16(_state.vars + p) == _palaceTable && p >= 0x40) {
			_pointerTable = p - 2 * Location::kPalace;
			break;
		}
	}
	if (!_pointerTable) {
		_log.line("World: room pointer table not found in the data segment");
		return false;
	}
	_shift = (int)_palaceTable - 0x1225;
	_state.nameTable = (uint16)(GameState::kNameTable + _shift);
	_tablesFound = true;
	_log.line(Common::String::format("World: room tables at %#x, pointers at %#x, layout shift %d", _palaceTable,
			_pointerTable, _shift));
	return true;
}

// ---- locations ----------------------------------------------------------------

uint World::locationCount() const {
	uint count = 0;
	while (count < 80) {
		const uint offset = Location::kTableOffset + count * Location::kRecordSize;
		if (offset + 2 > GameState::kSize || (_state.vars[offset] == 0xff && _state.vars[offset + 1] == 0xff))
			break;
		++count;
	}
	return count;
}

Location World::location(uint index) const {
	Location location;
	memset(&location, 0, sizeof(location));
	const uint o = Location::kTableOffset + index * Location::kRecordSize;
	if (o + Location::kRecordSize > GameState::kSize)
		return location;
	const byte *r = _state.vars + o;
	location.firstName = r[0];
	location.lastName = r[1];
	location.longitude = READ_LE_UINT16(r + 2);
	location.latitude = (int16)READ_LE_UINT16(r + 4);
	location.type = r[8];
	location.troop = r[9];
	location.status = r[10];
	location.discoverPhase = r[11];
	location.spiceField = r[16];
	location.spiceAmount = r[17];
	location.spiceDensity = r[18];
	location.mapOffset = READ_LE_UINT16(r + 6);
	location.harvesters = r[20];
	location.ornithopters = r[21];
	location.knives = r[22];
	location.guns = r[23];
	location.modules = r[24];
	location.atomics = r[25];
	location.bulbs = r[26];
	location.water = r[27];
	return location;
}

void World::setOrnithopters(uint index, int delta) {
	const uint o = Location::kTableOffset + index * Location::kRecordSize + 21;
	if (o < GameState::kSize)
		_state.vars[o] = (byte)CLIP<int>(_state.vars[o] + delta, 0, 255);
}

void World::setLocationStatus(uint index, byte status) {
	const uint o = Location::kTableOffset + index * Location::kRecordSize + 10;
	if (o < GameState::kSize)
		_state.vars[o] = status;
}

Common::String World::locationName(uint index, const SentenceBank &sentences) const {
	const Location l = location(index);
	if (!l.firstName)
		return "";
	// Sietch names pair a first name (COMMAND 0-11) with a second one (12-22);
	// the palaces show "(Atreides)" and "(Harkonnen)". The DOS programs put a
	// space before those two instead of "-" (floppy CS:7050-705a, CD 62b0).
	const char *join = dos() && l.lastName < 3 ? " " : "-";
	return sentences.command(l.firstName - 1) + join + sentences.command(11 + l.lastName);
}

uint World::currentLocation() const {
	const byte plusOne = _state.b(7);
	return plusOne ? plusOne - 1 : 0;
}

byte World::placeType() const {
	return _state.b(GameState::kLocationAndRoom + 1);
}

uint World::room() const {
	return _state.b(GameState::kLocationAndRoom);
}

void World::setPosition(uint locationIndex, uint room) {
	const Location l = location(locationIndex);
	_state.setB(GameState::kLocationAndRoom, (byte)room);
	_state.setB(GameState::kLocationAndRoom + 1, l.type);
	_state.setB(7, (byte)(locationIndex + 1));
	// The original loader also reads this record pointer, not just DS:7.
	_state.setW(GameState::kCurrentLocation, (uint16)(Location::kTableOffset + locationIndex * Location::kRecordSize));
	_state.setB(8, l.type);
	_state.setB(0x0b, (byte)room);
	// The name table words 1 and 2 feed the text codes 0x81 and 0x82
	// ("Welcome to \x81-\x82"): 1-based COMMAND ids.
	_state.setW(nameTableOffset() + 2, l.firstName);
	_state.setW(nameTableOffset() + 4, (uint16)(12 + l.lastName));
}

// ---- rooms --------------------------------------------------------------------

bool World::roomTable(byte placeType, Common::Array<RoomRecord> &rooms) const {
	rooms.clear();
	if (!_tablesFound || placeType >= kPointerTableEntries)
		return false;
	const uint start = READ_LE_UINT16(_state.vars + _pointerTable + 2 * placeType);
	// The tables sit back to back; the next pointer in address order ends
	// this one. The sietch tables overlap on purpose (windows into one list).
	uint end = GameState::kSize;
	for (uint i = 0; i < kPointerTableEntries; ++i) {
		const uint other = READ_LE_UINT16(_state.vars + _pointerTable + 2 * i);
		if (other > start && other < end)
			end = other;
	}
	if (placeType == Location::kPalace)
		end = MIN<uint>(end, start + 12 * 5);
	for (uint p = start; p + 5 <= end && p + 5 <= GameState::kSize; p += 5) {
		RoomRecord record;
		record.code = _state.vars[p];
		for (uint e = 0; e < 4; ++e)
			record.exits[e] = _state.vars[p + 1 + e];
		if (record.code == 0xff)
			break;
		rooms.push_back(record);
	}
	return !rooms.empty();
}

const char *World::salFile(byte placeType) {
	// _sub_15E4F_calc_SAL_index: sietch, palace, village, Harkonnen.
	if (placeType <= Location::kSietchMax)
		return "SIET.SAL";
	if (placeType == Location::kPalace)
		return "PALACE.SAL";
	if (placeType <= Location::kVillageMax)
		return "VILG.SAL";
	return "HARK.SAL";
}

Common::String World::sheetFor(const RoomRecord &room) const {
	// Resource ids 0x13 + slot of the executable's sprite-sheet list. The
	// releases differ where the CD replaced the exteriors by videos: its
	// slot 0 is GENERIC.HSQ (the arrival video's last picture is the
	// backdrop) and POR sits at slot 6, while the floppy draws SIET0, VILG
	// and FORT from slots 6, 8 and 9 and names POR through slot 0 (the
	// palace's codes 1-4). Slot 9 is "libre" on the CD.
	static const char *const kCdSheets[16] = {
		"GENERIC.HSQ", "PROUGE.HSQ", "COMM.HSQ", "EQUI.HSQ", "BALCON.HSQ", "CORR.HSQ", "POR.HSQ", "SIET1.HSQ",
		"XPLAIN9.HSQ", nullptr, "BUNK.HSQ", "FINAL.HSQ", "SERRE.HSQ", "BOTA.HSQ", "PALPLAN.HSQ", "SUN.HSQ"
	};
	static const char *const kFloppySheets[16] = {
		"POR.HSQ", "PROUGE.HSQ", "COMM.HSQ", "EQUI.HSQ", "BALCON.HSQ", "CORR.HSQ", "SIET0.HSQ", "SIET1.HSQ",
		"VILG.HSQ", "FORT.HSQ", "BUNK.HSQ", "FINAL.HSQ", "SERRE.HSQ", "BOTA.HSQ", "PALPLAN.HSQ", "SUN.HSQ"
	};
	if (_amiga) {
		// A village's picture follows its region (code 0x5328: the table
		// at 0x52f4 by the place's first name).
		if (room.sheetSlot() == 15) {
			static const byte kVillageRoom[12] = { 0xf1, 0xf1, 0xf2, 0xf2, 0xf3, 0xf4, 0xf4, 0xf4, 0xf5, 0xf5, 0xf6, 0xf6 };
			const byte region = location(currentLocation()).firstName;
			if (region >= 1 && region <= 12)
				return amigaRoomSheet(kVillageRoom[region - 1]);
		}
		return amigaRoomSheet(room.code);
	}
	const char *name = (_floppy ? kFloppySheets : kCdSheets)[room.sheetSlot()];
	return name ? name : "";
}

RoomRecord World::drawnRoom(const RoomRecord &record, uint room) const {
	RoomRecord drawn = record;
	if (dos() && room == 1 && placeType() == Location::kVillageMin)
		drawn.code = location(currentLocation()).firstName | (floppy() ? 0x80 : 0);
	return drawn;
}

const char *World::arrivalVideo(byte placeType) {
	// RESOURCE_LIST_HNM entries 6-10 in the CD executable: SIET, PALACE,
	// PALACE, FORT, FORT for the five place kinds of sub_15E4F.
	if (placeType <= Location::kSietchMax)
		return "SIET.HNM";
	if (placeType <= Location::kVillageMax)
		return "PALACE.HNM";
	return "FORT.HNM";
}

// ---- characters ---------------------------------------------------------------

Character World::character(uint index) const {
	Character c;
	memset(&c, 0, sizeof(c));
	const uint o = kCharacterTable + index * kCharacterSize;
	if (index >= kCharacters || o + kCharacterSize > GameState::kSize)
		return c;
	c.room = _state.vars[o];
	c.placeType = _state.vars[o + 1];
	c.locationPlusOne = _state.vars[o + 3];
	c.index = _state.vars[o + 14];
	c.flags = _state.vars[o + 15];
	return c;
}

bool World::characterInRoom(uint index) const {
	const uint o = kCharacterTable + index * kCharacterSize;
	if (index >= kCharacters || o + 4 > GameState::kSize)
		return false;
	// loc_136EE compares the record's two first words with ds:4 and ds:6:
	// (room, place type) and (0x80, location + 1). A record with 0xFF as
	// its location is somewhere else (Thufir and Duncan at the start).
	// The Leto loop (dune_fix_leto_loop, off by default): the Duke leaves in
	// the phase 0x38 callback (CD 1127, floppy CS:14ef); his death (phase
	// 0x4c) leaves his record alone. After a jump over 0x38 the original
	// keeps him in the throne room, listed and talking. With the fix he is
	// in no room from his death on.
	if (index == 0 && _fixLetoLoop && _state.b(GameState::kPhase) >= 0x4c)
		return false;
	return _state.vars[o] == _state.b(GameState::kLocationAndRoom) &&
		   _state.vars[o + 1] == _state.b(GameState::kLocationAndRoom + 1) &&
		   _state.vars[o + 2] == _state.b(6) && _state.vars[o + 3] == _state.b(7);
}

void World::peopleInRoom(Common::Array<byte> &people) const {
	people.clear();
	// sal_read_position_markers: persons_in_room ^ persons_travelling_with -
	// the companions (ds:10) stand wherever Paul is.
	const uint16 with = _state.w(GameState::kPersonsWith);
	// The DOS releases clear the places of the captain's and the smuggler's
	// records before every build (floppy CS:33d5-33e1, CD 3131-313d) and set
	// them again from the troops and the place, so a place kept in a save
	// lists neither.
	const bool rebuilt = dos();
	for (uint c = 0; c < kCharacters; ++c)
		if (c != kFremen && c != kFremenChief &&
				((!(rebuilt && (c == kCaptain || c == kSmuggler)) && characterInRoom(c)) ||
						(((with >> c) & 1) && !(c == 7 && chaniTaken())))) // 7: Chani
			people.push_back((byte)c);
	if (dos()) {
		// The classifier (floppy CS:3412, CD seg000:316e), as the floppy was
		// replayed in a held fortress (see roomTroops). Its rows follow the
		// record order: the captain (12) before the Fremen (14) and the
		// chiefs (15).
		Common::Array<uint> chiefs;
		uint fremen = 0, captain = 0;
		roomTroops(chiefs, fremen, captain);
		bool hasCaptain = false, hasSmuggler = false; // listed above only if they follow Paul
		for (uint i = 0; i < people.size(); ++i) {
			hasCaptain |= people[i] == kCaptain;
			hasSmuggler |= people[i] == kSmuggler;
		}
		if (captain && !hasCaptain)
			people.push_back(kCaptain);
		if (placeType() == Location::kVillageMin && !hasSmuggler)
			people.push_back(kSmuggler);
		if (fremen)
			people.push_back(kFremen);
		for (uint k = 0; k < chiefs.size(); ++k)
			people.push_back((byte)(kFremenChief + k));
		return;
	}
	// The Amiga and the Sega CD keep the engine's earlier placement until
	// their own code is read: each Fremen troop of the place stands in room
	// 2, or in room 1 while Paul is in a battle there (ds:2b, at any kind of
	// place): a troop not hired yet through character 14's record, a hired
	// one's chief through 15's. Outside a battle it is kept to the sietches.
	const bool battle = _state.b(0x2b) != 0;
	if ((battle && room() == 1) || (!battle && placeType() <= Location::kSietchMax && room() == 2)) {
		Common::Array<uint> ids;
		troopsAt(currentLocation(), ids);
		bool fremen = false;
		uint chiefs = 0;
		for (uint i = 0; i < ids.size(); ++i) {
			const Troop t = troop(ids[i]);
			if (t.harkonnen())
				continue;
			if (t.hired())
				++chiefs;
			else
				fremen = true;
		}
		if (fremen)
			people.push_back(kFremen);
		// Further chiefs are groups 16, 17, ... (drawn as 15, sub_13D2F).
		for (uint k = 0; k < chiefs; ++k)
			people.push_back((byte)(kFremenChief + k));
	}
	// init_room_persons (seg000:3157): at a village of appearance 0x21 the
	// smuggler (character 13, record ds:10a8) stands in every room.
	if (placeType() == Location::kVillageMin) {
		bool listed = false;
		for (uint i = 0; i < people.size(); ++i)
			listed |= people[i] == kSmuggler;
		if (!listed)
			people.push_back(kSmuggler);
	}
	// seg000:316e: a defeated Harkonnen troop at a fortress stands in its
	// room 3 as the Harkonnen captain, character 12 (record ds:1098).
	if (placeType() >= Location::kFortressMin && placeType() <= Location::kFortressMax && room() == 3 &&
			captainTroop(currentLocation())) {
		bool listed = false;
		for (uint i = 0; i < people.size(); ++i)
			listed |= people[i] == kCaptain;
		if (!listed)
			people.push_back(kCaptain);
	}
}

void World::stageSmugglers(uint index) {
	// seg000:2318 / 235f: the village's smugglers are the record (six of 17
	// bytes from ds:10d8) whose first byte is the place's first name; it
	// becomes ds:10b4, its fields staged for the conditions: ds:1c its flags,
	// ds:1d byte 1, ds:20 its bill (+0e), ds:1f days since the bill (+10),
	// and ds:1e days since the last visit (+3), 1 on the first.
	const byte first = locationByte(index, 0);
	uint p = ds(0x10d8);
	for (uint k = 0; k < 8 && _state.vars[p] != 0xff; ++k, p += 17) {
		if (_state.vars[p] != first)
			continue;
		WRITE_LE_UINT16(&_state.vars[ds(0x10b4)], (uint16)p);
		_state.setB(0x1c, _state.vars[p + 2]);
		const uint16 bill = READ_LE_UINT16(&_state.vars[p + 0x0e]);
		_state.setW(0x20, bill);
		const byte today = (byte)(_state.w(GameState::kGameTime) >> 4);
		_state.setB(0x1f, bill ? (byte)(today - _state.vars[p + 0x10]) : 0);
		_state.setB(0x1d, _state.vars[p + 1]);
		byte since = (byte)(today - _state.vars[p + 3]);
		if (!(_state.vars[p + 2] & 8)) {
			since = 1;
			_state.vars[p + 2] |= 8;
		}
		_state.setB(0x1e, since);
		// No offer yet (ds:9d), no choice (ds:9f), and the offers start
		// after a random item (ds:0's low bits modulo the goods on sale,
		// ds:1141): the item word of placeholder 0x83 (ds:11f1).
		_state.setB(0x9d, 0);
		byte start = (byte)(_state.w(GameState::kRandomBits) & 7);
		const byte goods = var(0x1141);
		while (goods && start >= goods)
			start -= goods;
		_state.setW(_state.nameTable + 6, (uint16)(_itemWords + start));
		_state.setB(0x9f, 0);
		return;
	}
}

void World::buildRoomTroops() {
	if (!dos())
		return;
	classifyRoomTroops(_builtChiefs, _builtFremen, _builtCaptain, _builtProspectorSlot);
	_builtRoom = (int)roomKey();
}

void World::roomTroops(Common::Array<uint> &chiefs, uint &fremen, uint &captain, uint *prospectorSlot) const {
	// The original reads its tables, it does not classify again: GIVE ORDERS
	// takes ds:42b4[ds:42c8] (CS:768f-7698; CD ds:4758[ds:476c], 68f5-68fe)
	// whatever arrived meanwhile.
	uint prospector = 0;
	if (_builtRoom != (int)roomKey()) {
		classifyRoomTroops(chiefs, fremen, captain, prospector);
	} else {
		chiefs = _builtChiefs;
		fremen = _builtFremen;
		captain = _builtCaptain;
		prospector = _builtProspectorSlot;
	}
	if (prospectorSlot)
		*prospectorSlot = prospector;
}

void World::classifyRoomTroops(Common::Array<uint> &chiefs, uint &fremen, uint &captain, uint &prospectorSlot) const {
	// Floppy CS:3412, CD seg000:316e, called for each troop of the place
	// (CS:33f5, CD 3154): a troop with occupation bit 0x20 (beaten or held) stands in room 2, or in room
	// 3 where the place type is 0x28 or more (a fortress); any other
	// Harkonnen troop is skipped; the others stand in room 2, or in room 1
	// while Paul is in a battle (ds:2b). In the current room a Harkonnen
	// troop is the captain (ds:42c4, CD 4768), a troop not hired yet the
	// Fremen (ds:42b2, CD 4756, the last one found) and a hired one a chief
	// (ds:42b4, CD 4758, eight slots).
	chiefs.clear();
	fremen = captain = 0;
	uint slots[8];
	uint count = 0, prospector = 0;
	const bool battle = _state.b(0x2b) != 0;
	const uint here = room();
	const byte type = placeType();
	Common::Array<uint> ids;
	troopsAt(currentLocation(), ids);
	for (uint i = 0; i < ids.size(); ++i) {
		const Troop t = troop(ids[i]);
		uint where = 2;
		if (t.occupation & 0x20) {
			if (type >= Location::kFortressMin)
				where = 3;
		} else if (t.harkonnen()) {
			continue;
		} else if (battle) {
			where = 1;
		}
		if (where != here)
			continue;
		if (t.harkonnen())
			captain = ids[i];
		else if (!t.hired())
			fremen = ids[i];
		else {
			// CS:344e-3456, CD 31aa-31b2: the slot is the counter modulo 8,
			// so a ninth chief takes slot 0 again and the count starts over
			// at 1.
			const uint slot = count & 7;
			slots[slot] = ids[i];
			count = slot + 1;
			if (ids[i] == kProspectorTroop)
				prospector = slot + 1; // ds:42c7 (CS:345c, CD 31b8), kept across a wrap
		}
	}
	for (uint k = 0; k < count; ++k)
		chiefs.push_back(slots[k]);
	prospectorSlot = prospector;
}

uint World::captainTroop(uint index, bool anyRoom) const {
	if (dos() && !anyRoom && index == currentLocation()) {
		Common::Array<uint> chiefs;
		uint fremen = 0, captain = 0;
		roomTroops(chiefs, fremen, captain);
		return captain;
	}
	Common::Array<uint> ids;
	troopsAt(index, ids);
	for (uint i = 0; i < ids.size(); ++i) {
		const Troop t = troop(ids[i]);
		if (t.harkonnen() && (t.occupation & 0x20))
			return ids[i];
	}
	return 0;
}

void World::prepareCaptain() {
	// seg000:932e: the captain names the fort he knows of: the one kept in his
	// record (+0c), or else the nearest hidden fort within 30 cells, which he
	// remembers; that place is staged for the conditions (ds:11ce), and
	// his dialogue event reveals it (speaker 12, event 8).
	const uint id = captainTroop(currentLocation());
	if (!id)
		return;
	uint16 known = READ_LE_UINT16(&troopByte(id, 0x0c));
	if (!known) {
		uint dist;
		const int fort = nearestHiddenHarkonnen(currentLocation(), dist);
		if (fort < 0 || dist >= 0x1e)
			return;
		known = placeOffset((uint)fort);
		WRITE_LE_UINT16(&troopByte(id, 0x0c), known);
	}
	if (known >= Location::kTableOffset)
		stageLocationForConditions((known - Location::kTableOffset) / Location::kRecordSize);
	if (!segaCd() && known >= Location::kTableOffset) {
		// Floppy CS:9e40-9e51, CD seg000:9356-9367: his sentence "There is a
		// fortress not very far \x89, called \x81-\x82." reads the fort's two
		// names (CS:3144, CD 2e98) and name word 9 (ds:120a, CD 11fd): the
		// word "northwards" plus the eighth of the compass the fort lies in,
		// seen from this place (CS:60d4, CD 5323). "northwards" is 0xce in
		// the floppy's COMMAND1 and 0xda in the CD's. The Amiga does the
		// same as the floppy (0ccd2-0ccf2, COMMAND2 0xce). The Sega CD is
		// not read and keeps the old rule.
		const Location fort = location((known - Location::kTableOffset) / Location::kRecordSize);
		const Location here = location(currentLocation());
		byte angle = 0;
		compassAngle(here.longitude, here.latitude, fort.longitude, fort.latitude, angle);
		_state.setW(nameTableOffset() + 18, (uint16)((floppy() ? 0xce : 0xda) + (((byte)(angle + 0x10)) >> 5)));
		_state.setW(nameTableOffset() + 2, fort.firstName);
		_state.setW(nameTableOffset() + 4, (uint16)(12 + fort.lastName));
	}
	_log.line(Common::String::format("Story: the Harkonnen captain (troop %u) knows of place %u", id,
			(known - Location::kTableOffset) / Location::kRecordSize));
}

void World::captainEnters() {
	// seg000:31c9 (init_room_persons, the captain's slot): the record's flag
	// 0x10 mirrors the troop's occupation bit 4 (overpowered), ds:ee (the
	// speakers who threatened him) is cleared and ds:ed is 0xff when he is
	// overpowered, else the troop's motivation.
	const uint id = captainTroop(currentLocation());
	if (!id)
		return;
	// The DOS classifier already placed him (roomTroops).
	if (!dos() && (placeType() < Location::kFortressMin || placeType() > Location::kFortressMax || room() != 3))
		return;
	byte &flags = _state.vars[kCharacterTable + kCaptain * kCharacterSize + 0x0f];
	const byte occ = troopByte(id, 3) & 0x10;
	flags = (byte)((flags & 0xef) | occ);
	_state.setW(0xee, 0);
	_state.setB(0xed, occ ? 0xff : troopByte(id, 0x15));
}

bool World::overpowerCaptain(uint speaker) {
	// seg000:9584 (floppy likewise): the first time for this speaker (ds:ee
	// bit = its record's byte 0x0e), the captain's troop loses 0x29
	// motivation and so does ds:ed; below 0 he is overpowered: the troop's
	// occupation bit 4, his record's flag 0x10 (ds:10a7), which the lines
	// read as ds:18 bit 4.
	const uint id = captainTroop(currentLocation());
	// Every chief speaks through record 15 (floppy CS:a048 reads ds:42f9, CD
	// 9584 ds:47a2).
	if (dos() && speaker > kFremenChief)
		speaker = kFremenChief;
	if (!id || speaker >= 16)
		return false;
	const uint16 bit = (uint16)(1u << (_state.vars[kCharacterTable + speaker * kCharacterSize + 0x0e] & 15));
	if (_state.w(0xee) & bit)
		return false;
	_state.setW(0xee, (uint16)(_state.w(0xee) | bit));
	troopByte(id, 0x15) = (byte)(troopByte(id, 0x15) - 0x29);
	const byte ed = (byte)(_state.b(0xed) - 0x29);
	_state.setB(0xed, ed);
	_log.line(Common::String::format("Story: OVERPOWER THE PRISONER, ds:ed %#x", ed));
	if (!(ed & 0x80))
		return false;
	troopByte(id, 3) |= 0x10;
	_state.vars[kCharacterTable + kCaptain * kCharacterSize + 0x0f] |= 0x10;
	_log.line(Common::String::format("Story: the Harkonnen captain (troop %u) is overpowered", id));
	return true;
}

uint World::contactRange() const {
	const uint o = ds(0x1176);
	return READ_LE_UINT16(&_state.vars[o]);
}

uint World::raiseContactRange() {
	uint16 range = (uint16)contactRange();
	if (_state.b(0x0a) & 2) {
		changeCharisma(0x28); // seg000:6f78, with the troops' motivation
		range = (uint16)(0xffce + 0x14);
	} else if (range == 1) {
		changeCharisma(10);
		range = 10 + 0x14;
	} else {
		range = (uint16)(range + 0x14);
	}
	WRITE_LE_UINT16(&var(0x1176), range);
	_state.setB(0xd5, range >= 100 ? 0 : (byte)(0x80 - (range & 0xff) / 6));
	return range;
}

void World::revealPointedPlace(uint cdOffset) {
	const uint16 pointer = READ_LE_UINT16(&var(cdOffset));
	if (pointer < Location::kTableOffset || (pointer - Location::kTableOffset) % Location::kRecordSize)
		return;
	const uint index = (pointer - Location::kTableOffset) / Location::kRecordSize;
	if (index < locationCount())
		_state.vars[Location::kTableOffset + index * Location::kRecordSize + 10] &= 0x7f;
}

void World::phaseCallback(byte phase, uint16 &cutscene, uint16 &vision) {
	cutscene = vision = 0;
	// The characters' records (0xfd8 + 16 i): room, place type, 0x80, location + 1.
	auto character = [&](uint index) -> byte * { return _state.vars + kCharacterTable + index * kCharacterSize; };
	auto reveal = [&](std::initializer_list<uint> places) {
		for (uint p : places)
			markDiscovered(p);
	};
	// Stilgar (110be), Chani (11139) and the first worm ride (1117b) raise
	// charisma through 6f78, so the troops' motivation moves with it.
	auto charismaStep = [&](byte at, int amount) {
		const uint before = _state.b(kCharisma);
		const int spill = changeCharisma(amount);
		_log.line(Common::String::format("Story: phase %#x: charisma %u -> %u, every troop's motivation %+d (6f78)", at,
				before, _state.b(kCharisma), spill));
	};
	enum { Leto, Jessica, Thufir, Duncan, Gurney, Stilgar, Kynes, Chani, Harah };
	switch (phase) {
	case 0x04: // sub_11011
		--var(0x122a);
		reveal({ 10, 17 });
		break;
	case 0x08: // sub_11027: the passage from room 2 to room 12 opens
		var(0x122e) &= 0x7f;
		break;
	case 0x0c: // sub_1102f: the communication room's doors; the gathering scene
		var(0x124a) &= 0x7f;
		var(0x1247) &= 0x7f;
		WRITE_LE_UINT16(&var(0x121d), 0xffff);
		cutscene = 0x1321;
		break;
	case 0x10: // sub_11045
		character(Leto)[0] = 5;
		character(Jessica)[0] = 9;
		addSighting(0x10b); // seg000:104d: the Emperor's first message
		break;
	case 0x14: // sub_11053
		character(Leto)[0] = 0x0a;
		reveal({ 21, 22, 23 });
		break;
	case 0x1c: // sub_110a4
		var(0x1245) &= 0x7f;
		WRITE_LE_UINT16(&var(0x1217), 0xffff);
		break;
	case 0x20: // sub_110b2: Thufir comes to the palace, and falls into 0x28's place
		character(Thufir)[3] = 1;
		reveal({ 64 });
		break;
	case 0x28: // sub_110b8: Sihaya-Clam on the map
		reveal({ 64 });
		break;
	case 0x2c: // sub_110be: Stilgar met
		WRITE_LE_UINT16(&var(0x1154), _state.w(GameState::kGameTime));
		WRITE_LE_UINT16(character(Gurney), 0x2006);
		WRITE_LE_UINT16(character(Gurney) + 2, 0x0180);
		WRITE_LE_UINT16(character(Thufir), 0x2008);
		WRITE_LE_UINT16(character(Thufir) + 2, 0x0180);
		character(Jessica)[0] = 0x0a;
		WRITE_LE_UINT16(character(Jessica) + 2, 0x0180);
		// "Muad'Dib" (COMMAND id + 1): CD 0x108; the DOS floppy (14a9: ds:120e,
		// 0xfd) and the Amiga number their commands alike, 0xfc. With the
		// CD's id the floppy said "Oh, GAME  PAUSED!".
		WRITE_LE_UINT16(&var(0x1201), floppy() ? 0x00fd : 0x0109);
		charismaStep(0x2c, 0x14); // seg000:6f78 (floppy 7ce0 from 14af), with the motivation spill
		var(0x0a) |= 0x10;
		reveal({ 45, 44, 46, 48, 49 });
		break;
	case 0x30: // sub_11103: "Something terrible has happened in the palace!"
		queueVision(4); // seg000:1103
		addSighting(0x1409); // the Baron's message (variant 0x14)
		break;
	case 0x34: // sub_1110f
		if (character(Jessica)[0] != 8) {
			character(Jessica)[0] = 0x0a;
			WRITE_LE_UINT16(character(Jessica) + 2, 0x0180);
		}
		if (dosFloppy())
			addSighting(0x280a); // floppy 14e9: Feyd's message on entering this chapter
		break;
	case 0x38: // sub_11127: the Duke leaves on his expedition
		character(Leto)[3] = 0xff;
		break;
	case 0x40: // sub_1112d
		character(Harah)[15] |= 2;
		break;
	case 0x44: // sub_11133: Oxtyn-Tabr on the map
		reveal({ 26 });
		break;
	case 0x48: // sub_11139: Chani met
		charismaStep(0x48, 0x0a); // seg000:6f78 (floppy 7ce0 from 1502), with the motivation spill
		cutscene = 0x1313;
		character(Chani)[15] = (byte)((character(Chani)[15] | 0x10) & ~2);
		var(0x1178) = (byte)(_state.b(GameState::kFremenTroops) + 2);
		reveal({ 27, 28, 25, 69 });
		break;
	case 0x4c: // sub_11166: the Duke is killed
		++var(0x1141);
		character(Jessica)[0] = 2;
		WRITE_LE_UINT16(character(Jessica) + 2, 0x0180);
		queueVision(0x105); // seg000:1175
		break;
	case 0x50: // sub_1117b: after riding a worm
		var(0x0a) |= 0x40;
		charismaStep(0x50, 0x28); // seg000:6f78 (floppy 7ce0 from 1549), with the motivation spill
		character(Jessica)[0] = 9;
		break;
	case 0x54: // sub_11188: the greenhouse door
		var(0x1259) &= 0x7f;
		WRITE_LE_UINT16(&var(0x1211), 0xffff);
		break;
	case 0x58: // sub_11196: Liet Kynes met
		var(0x0a) |= 0x20;
		cutscene = 0x12fb;
		reveal({ 63, 60, 61, 67, 65 });
		break;
	case 0x5c: // sub_111b3
		character(Kynes)[0] = 5;
		var(0x11d0) += 0x0c;
		WRITE_LE_UINT16(&var(0x1156), (uint16)((_state.w(GameState::kGameTime) >> 4) + 3));
		++var(0x1141);
		break;
	case 0x60: // sub_111cb: Chani is taken to the Harkonnen palace (called directly when the epidemic ends, 1f0d)
		_state.setB(0xff, 0);
		character(Chani)[0] = 2;
		character(Chani)[1] = location(1).type;
		character(Chani)[2] = 0x80;
		character(Chani)[3] = 2;
		break;
	case 0x64: // CD 11e6: a jmp into 1f13 (floppy 15af -> 222e): Chani held in a Harkonnen fortress
		chaniPrisoner();
		break;
	case 0x68: // a nullsub: Chani's "Oh Paul! I was so scared!" (condition 360, action 12) or any other chapter step
		_log.line(Common::String::format("Story: phase 0x68: the kidnapping is over; the troops' motivation counts in full again (6efd); Chani's record %02x %02x %02x %02x",
				character(Chani)[0], character(Chani)[1], character(Chani)[2], character(Chani)[3]));
		break;
	default: // 0x18, 0x24, 0x3c, 0x6c: nothing
		break;
	}
	_log.line(Common::String::format("Story: phase %#x callback (cutscene %#x, vision %#x)", phase, cutscene, vision));
}

bool World::chaniTaken() const {
	const byte *chani = _state.vars + kCharacterTable + 7 * kCharacterSize;
	// The fix: she is where her travelling bit says, with Paul.
	if (_fixLostChani && (_state.w(GameState::kPersonsWith) & (1 << 7)))
		return false;
	return dos() && _state.b(GameState::kPhase) >= 0x60 && chani[2] == 0x80 && chani[3] == 2 && currentLocation() != 1;
}

void World::settleCharacter(uint index) {
	const uint o = kCharacterTable + index * kCharacterSize;
	// With dune_fix_lost_chani a companion who is told to stay has her bit
	// cleared by now, and her record still says the palace: it has to move.
	if (index >= kCharacters || o + 4 > GameState::kSize || (index == 7 && !_fixLostChani && chaniTaken()))
		return;
	_state.vars[o] = _state.b(GameState::kLocationAndRoom);
	_state.vars[o + 1] = _state.b(GameState::kLocationAndRoom + 1);
	_state.vars[o + 2] = _state.b(6);
	_state.vars[o + 3] = _state.b(7);
}

void World::settleCharacterInDesert(uint index, uint16 longitude, int16 latitude, byte fine) {
	const uint o = kCharacterTable + index * kCharacterSize;
	if (index >= kCharacters)
		return;
	WRITE_LE_UINT16(&_state.vars[o], longitude);
	WRITE_LE_UINT16(&_state.vars[o + 2], (uint16)((fine << 8) | (byte)latitude));
	_log.line(Common::String::format("Characters: character %u stays in the desert at %04x/%d", index, longitude, latitude));
}

void World::arrivalShuffle(uint arrived) {
	// CD 2170-21f9 (floppy 2488-2511, the same code), from the landing
	// (4054): the first nine records, not travelling with Paul (flag 0x40).
	const byte here = (byte)(arrived + 1);
	for (uint c = 0; c < 9; ++c) {
		byte *r = _state.vars + kCharacterTable + c * kCharacterSize;
		if (r[0x0f] & 0x40)
			continue;
		const uint16 bx = READ_LE_UINT16(r + 2);
		// 2184: Duncan (record ds:1008) at the palace goes to its room 4.
		if (c == 3 && bx == 0x180)
			r[0] = 4;
		if ((bx & 0xff) == 0x80) {
			const byte place = (byte)(bx >> 8);
			if (r[0] == 1) {
				// 2199-21da: waiting in room 1 of a sietch or the palace
				// (type below 0x21), not where Paul lands, the place not in
				// battle: one room further in; at the palace the record's
				// own room (ds:144d by byte 0x0e, flag 4 cleared; room 6
				// is room 10 before phase 0x24).
				if (r[1] >= 0x21 || place == here || !place || place > locationCount() ||
						(location((uint)place - 1).status & 2))
					continue;
				++r[0];
				if (place == 1) {
					const byte room = var(0x144d + (r[0x0e] & 0x0f));
					r[0] = room;
					r[0x0f] &= 0xfb;
					if (room == 6 && _state.b(GameState::kPhase) < 0x24)
						r[0] = 10;
				}
			} else if (c >= 5 && place == 1) {
				// 21dc-21ea, 21fa: Stilgar and the later characters wander
				// the palace: a room 2..12, not 3 before phase 0x54, nor 6
				// or 11 before phase 0x24 (rand_iterated stands in).
				byte room;
				for (uint guard = 0; guard < 64; ++guard) {
					room = (byte)(rollRandom(11) + 2);
					const byte phase = _state.b(GameState::kPhase);
					if (phase >= 0x54 || (room != 3 && (phase >= 0x24 || (room != 0x0b && room != 6))))
						break;
				}
				r[0] = room;
			}
			continue;
		}
		// 221d: left in the desert (word 0 the longitude, word 2's low byte
		// the latitude row): the nearest place (5344), its room 1 (40ae);
		// flag 4 when that is where Paul lands.
		const uint16 lng = READ_LE_UINT16(r);
		const int8 lat = (int8)(bx & 0xff);
		uint best = 0, bestDistance = 0xffff;
		for (uint i = 0; i < locationCount(); ++i) {
			const Location l = location(i);
			if (l.hidden())
				continue;
			const uint dl = (uint)ABS((int16)(uint16)(l.longitude - lng)) >> 8;
			const uint dt = (uint)ABS(l.latitude - lat);
			const uint d = (byte)dl >= (byte)dt ? dl : dt;
			if (d < bestDistance) {
				bestDistance = d;
				best = i;
			}
		}
		r[0] = 1;
		r[1] = location(best).type;
		r[2] = 0x80;
		r[3] = (byte)(best + 1);
		if (best + 1 == here)
			r[0x0f] |= 4;
		_log.line(Common::String::format("Characters: character %u walks from the desert to place %u", c, best));
	}
}

void World::dailyRoomFixup() {
	// CD 1d66-1d9e (floppy 20a8-20e1), from the new-day hook (1c5c): each
	// of the twelve records at a place (0x80, place + 1) whose place changed
	// kind, or whose room is past the kind's room count (cs:1d35 / cs:2078),
	// is put in room 1 of the place as it is now.
	static const byte kRooms[0x31] = {
		2, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 4, 4, 4, 4, 4, 5, 2, 2, 2, 2, 2, 3, 3, 4, 4, 4, 4, 4, 4, 4, 4,
		0x0c, 1, 1, 1, 1, 1, 1, 1, 3, 3, 3, 3, 3, 3, 3, 3, 2 };
	for (uint c = 0; c < 12; ++c) {
		byte *r = _state.vars + kCharacterTable + c * kCharacterSize;
		if (r[2] != 0x80 || r[3] == 0xff || !r[3] || r[3] > locationCount())
			continue;
		const byte type = location((uint)r[3] - 1).type;
		if (r[1] == type && (type > 0x30 || r[0] <= kRooms[type]))
			continue;
		_log.line(Common::String::format("Characters: character %u to room 1 of place %u (was room %u of kind %#x)", c, r[3] - 1, r[0], r[1]));
		r[1] = type;
		r[0] = 1;
	}
}

Troop World::troop(uint id) const {
	Troop t;
	memset(&t, 0, sizeof(t));
	if (id < 1 || id > kTroops)
		return t;
	const byte *r = _state.vars + kTroopTable + (id - 1) * kTroopSize;
	t.id = r[0];
	t.next = r[1];
	t.occupation = r[3];
	t.location = READ_LE_UINT16(r + 4);
	t.kind = r[16];
	t.dissatisfaction = r[18];
	t.motivation = r[21];
	t.spiceSkill = r[22];
	t.armySkill = r[23];
	t.ecologySkill = r[24];
	t.equipment = r[25];
	t.population = r[26] * 10u;
	return t;
}

void World::troopsAt(uint locationIndex, Common::Array<uint> &ids) const {
	ids.clear();
	uint id = location(locationIndex).troop;
	while (id >= 1 && id <= kTroops && ids.size() < kTroops) {
		ids.push_back(id);
		id = troop(id).next;
	}
}

uint World::troopForPerson(uint group) const {
	if (group < kFremen)
		return 0;
	if (dos()) {
		// The DOS releases' people are the troops of this room. Callers that ask
		// about a person not standing here (a map contact's portrait) keep
		// the place-wide answer below.
		Common::Array<uint> chiefs;
		uint fremen = 0, captain = 0;
		roomTroops(chiefs, fremen, captain);
		if (group == kFremen && fremen)
			return fremen;
		if (group >= kFremenChief && group - kFremenChief < chiefs.size())
			return chiefs[group - kFremenChief];
	}
	if (group == kFremen)
		return localTroop(false);
	Common::Array<uint> ids;
	troopsAt(currentLocation(), ids);
	uint k = group - kFremenChief;
	for (uint i = 0; i < ids.size(); ++i) {
		const Troop t = troop(ids[i]);
		if (!t.harkonnen() && t.hired() && k-- == 0)
			return ids[i];
	}
	return 0;
}

uint World::localTroop(bool hired) const {
	Common::Array<uint> ids;
	troopsAt(currentLocation(), ids);
	for (uint i = 0; i < ids.size(); ++i) {
		const Troop t = troop(ids[i]);
		if (!t.harkonnen() && t.hired() == hired)
			return ids[i];
	}
	return 0;
}

uint World::rollRandom(uint range) {
	// The executable keeps rolling random bits in the word at ds:0; its
	// generator is not transcribed, a 16-bit Galois LFSR stands in (it is
	// saved with the game, so runs stay reproducible).
	uint16 r = _state.w(GameState::kRandomBits);
	if (!r)
		r = 0xace1;
	r = (uint16)((r >> 1) ^ ((r & 1) ? 0xb400 : 0));
	_state.setW(GameState::kRandomBits, r);
	return range ? r % range : r;
}

uint World::motivationModifier(uint id) const {
	// seg000:6efd.
	const Troop t = troop(id);
	const uint job = t.occupation & 0x0f;
	int m = t.motivation + (_state.b(0xfa) ? 20 : 0);
	if (job == 6) {
		if (t.location == Location::kTableOffset + currentLocation() * Location::kRecordSize)
			m = MIN(m + 30, 100);
	} else if ((job & 0x0e) == 8) {
		m = 100;
	} else {
		m = MIN(m, 100);
	}
	const byte phase = _state.b(GameState::kPhase);
	if (phase >= 0x64 && phase < 0x68)
		m = MAX(m - 40, 10);
	return (uint)m;
}

bool World::troopAgreesToFollow(uint id) const {
	// seg000:95c1. ds:ac is the Harkonnen population sum (bytes, men / 10).
	uint harkonnen = 0;
	for (uint i = 1; i <= kTroops; ++i) {
		const Troop t = troop(i);
		if (t.id && t.harkonnen())
			harkonnen += t.population / 10;
	}
	const uint charisma = _state.b(kCharisma);
	return harkonnen < 1000 || charisma > 100 || (100 - charisma) / 4 <= motivationModifier(id);
}

bool World::rallyTroop(uint id) {
	// troop_rally_troop, seg000:66ce.
	const Troop t = troop(id);
	if (!t.id || t.hired() || t.harkonnen())
		return false;
	_state.setB(GameState::kFremenTroops, (byte)(_state.b(GameState::kFremenTroops) + 1));
	// seg000:66e1: with ds:1178 troops rallied the story moves to phase 0x4c
	// (the Harkonnens strike back: Leto's death).
	if (_state.b(GameState::kFremenTroops) >= var(0x1178) && _state.b(GameState::kPhase) < 0x4c)
		_requestedPhase = 0x4c;
	changeCharisma(1); // seg000:6f78, with the motivation spill
	troopByte(id, 3) = (byte)((t.occupation & 0x20) | Troop::kWaitingForOrders);
	WRITE_LE_UINT16(&troopByte(id, 0x0a), _state.w(GameState::kGameTime));
	WRITE_LE_UINT16(&troopByte(id, 0x0c), 0);
	WRITE_LE_UINT16(&troopByte(id, 0x0e), 0);
	troopByte(id, 0x14) = (byte)(_state.w(GameState::kGameTime) >> 4);
	// seg000:6704: the first troop rallied at a place paints its Atreides disc.
	const int place = troopPlace(id);
	if (place >= 0 && !locationByte((uint)place, 11)) {
		locationByte((uint)place, 11) = 2;
		paintArea((uint)place, 0x20, 2);
	}
	_log.line(Common::String::format("Troops: troop %u rallied (%u men), %u Fremen troops, charisma %u", id,
			t.population, _state.b(GameState::kFremenTroops), _state.b(kCharisma)));
	return true;
}

void World::takeOrderBack(uint id, const byte *record) {
	if (id < 1 || id > kTroops)
		return;
	if (!dos()) {
		restoreTroopRecord(id, record);
		return;
	}
	// 7865 (CD 6acb) with the old job: it clears the quarrel bits 0x30, sets
	// the job's class bit and restarts the clocks, all on top of the word
	// put back.
	troopByte(id, 0x12) = record[0x12];
	troopByte(id, 0x13) = record[0x13];
	setTroopOccupation(id, record[3]);
}

void World::setTroopOccupation(uint id, byte occupation) {
	// seg000:6acb: store the job, clear the stopped bit and restart its clocks.
	if (id < 1 || id > kTroops)
		return;
	const Troop t = troop(id);
	if ((t.occupation & 0x0f) == occupation)
		return;
	if (occupation == Troop::kIrrigation) {
		// seg000:6adc: only at place 62 (record 0x7c8) does ecology without
		// bulbs there become bulb growing.
		const int index = (int)(t.location - Location::kTableOffset) / Location::kRecordSize;
		if (index == kBulbPlace && !location((uint)index).bulbs)
			occupation = Troop::kBulbGrowing;
	}
	// seg000:6aea writes the whole byte: a new job clears the captured (0x20),
	// moving and not-hired bits; 6aed clears the refusals (speech 0x30).
	troopByte(id, 3) = occupation;
	troopByte(id, 0x12) &= 0xcf;
	// seg000:6b06: a job other than waiting shows its skill class in the
	// troop's lines (speech 0x2000 spice, 0x4000 army, 0x8000 ecology).
	if (occupation != Troop::kWaitingForOrders)
		troopByte(id, 0x13) |= (byte)(0x20 << ((occupation & 0x0f) >> 2));
	// Re-derive "working" (bitfield_10 bit 8) and the stopped bit from the
	// job's viability test (seg000:6b96 for mining).
	uint16 bits = READ_LE_UINT16(&troopByte(id, 0x10)) & ~0x100;
	if ((occupation & 0x0f) == Troop::kSpiceMining) {
		const int index = (int)(t.location - Location::kTableOffset) / Location::kRecordSize;
		const Location l = index >= 0 ? location((uint)index) : Location();
		const bool viable = index >= 0 && !(bits & 0x200) && !(READ_LE_UINT16(&troopByte(id, 0x12)) & 0x30) &&
							l.spiceDensity >= 1 && ((l.status ^ 0x40) & 0x41) == 0;
		// 7950-795d: the stopped bit follows the test either way.
		if (viable) {
			bits |= 0x100;
			troopByte(id, 3) &= ~Troop::kStopped;
		} else {
			troopByte(id, 3) |= Troop::kStopped;
		}
	} else if (occupation != Troop::kWaitingForOrders) {
		bits |= 0x100;
	}
	WRITE_LE_UINT16(&troopByte(id, 0x10), bits);
	WRITE_LE_UINT16(&troopByte(id, 0x0a), _state.w(GameState::kGameTime));
	WRITE_LE_UINT16(&troopByte(id, 0x0c), 0);
	WRITE_LE_UINT16(&troopByte(id, 0x0e), 0);
}

uint World::harvestRate(uint id) const {
	// troop_update_harvest_rate, seg000:708a.
	const Troop t = troop(id);
	const int index = (int)(t.location - Location::kTableOffset) / Location::kRecordSize;
	if (index < 0 || (uint)index >= locationCount())
		return 0;
	const Location l = location((uint)index);
	uint product = ((motivationModifier(id) + (t.spiceSkill & 0xf0)) & 0xff) * (t.population / 10);
	if (!(t.equipment & 0x80))
		product >>= 2; // no harvester
	return ((((l.spiceDensity & 0xf0) + 1) * ((product >> 8) & 0xff)) >> 7) & 0x1ff;
}

void World::raiseSpiceSkill(uint id, byte amount) {
	// seg000:6edd: + amount, capped at 0x5f.
	troopByte(id, 0x16) = (byte)MIN<uint>(0x5f, troopByte(id, 0x16) + amount);
}

bool World::spiceMiningViable(uint id, uint index) {
	// troop_location_test_spice_mining_viable (CD seg000:6b96, floppy 7930):
	// not with a damaged harvester (bitfield_10 bit 9), a sulking troop
	// (speech bits 4-5), no density, or a place not prospected-and-unexhausted.
	// The tail (6bb6) makes the stopped bit follow the answer.
	const Location l = location(index);
	const bool viable = !(READ_LE_UINT16(&troopByte(id, 0x10)) & 0x200) && !(READ_LE_UINT16(&troopByte(id, 0x12)) & 0x30) &&
						l.spiceDensity >= 1 && ((l.status ^ 0x40) & 0x41) == 0;
	if (viable)
		troopByte(id, 3) &= ~Troop::kStopped;
	else
		troopByte(id, 3) |= Troop::kStopped;
	return viable;
}

bool World::troopRepairSlot(uint id) const {
	// CD 705c / 715c (floppy 7dc5 / 7ec2): the period whose low nibble is the
	// troop id's, once a day.
	return (_state.w(GameState::kGameTime) & 0x0f) == (_state.vars[kTroopTable + (id - 1) * kTroopSize] & 0x0f);
}

void World::sabotage(uint id, uint index) {
	// CD seg000:71bc (floppy 7f25). From phase 0x35 on (Thufir: "they will
	// surely try to infiltrate saboteurs"), a troop whose speech word has
	// bit 6 - set in the initial data for troops 1, 13, 14, 15, 19 and 20,
	// and cleared only when an army troop finds the saboteurs (7289) - is
	// hit when the rolling word at ds:0, rotated left three times, has its
	// low three bits clear (1 in 8, once a day).
	if (_state.b(GameState::kPhase) < 0x35 || !(READ_LE_UINT16(&troopByte(id, 0x12)) & 0x40))
		return;
	// The main loop stores a fresh rand in ds:0 every pass (CD 1d84e), so
	// the rotated value is gone at once; the engine's rolling word stands in
	// for the fresh value and is not written back (its LFSR would cycle).
	uint16 r = (uint16)rollRandom(0);
	r = (uint16)((r << 3) | (r >> 13));
	if (r & 7)
		return;
	// 71de -> 719c: the harvester is damaged (bitfield_10 bit 9) and the troop
	// stops (sub_17085); 71e1: bit 15 remembers it was done on purpose;
	// 71e6: the place has saboteurs (status bit 2); 71ea: message 3, "There
	// are saboteurs here in -!", from a troop chief (ah = 0x0f).
	WRITE_LE_UINT16(&troopByte(id, 0x10), READ_LE_UINT16(&troopByte(id, 0x10)) | 0x8200);
	troopByte(id, 3) |= Troop::kStopped;
	locationByte(index, 10) |= 0x04;
	queueVision(0x0f03, placeOffset(index));
	_log.line(Common::String::format("World: saboteurs damage troop %u's harvester at place %u (day %u); it stops until repaired",
			id, index, day()));
}

void World::harvesterEvents(uint id, uint index) {
	// troop_location_events_for_spice_mining_troops_with_harvesters, CD
	// seg000:714c (floppy 7eb5): after Paul's first vision (ds:0a bit 0), for
	// a troop with a harvester, once a day at its slot.
	if (!(_state.b(kPaulEvents) & 1) || !(troopByte(id, 0x19) & 0x80) || !troopRepairSlot(id))
		return;
	sabotage(id, index);
	// 7168: rand (e3cc); the chance is the place's region (its first name,
	// byte 0) looked up in ds:1142 + region - 1 (the xlat at ds:1141):
	// 0x0d, 0x0f, 0x32, 0x64, 0x80, 0x28, 0x14, 0x28, 0x23, 0x32, 0x46, 0x80
	// for regions 1-12, so (chance + 1) / 256 a day.
	const byte roll = (byte)(lcgRand() >> 8);
	const byte chance = wormChance(index);
	if (chance < roll)
		return;
	uint16 bits = READ_LE_UINT16(&troopByte(id, 0x10)) | 0x4000; // 7175: a worm came
	WRITE_LE_UINT16(&troopByte(id, 0x10), bits);
	if (troopByte(id, 0x19) & 0x40) {
		// 717a: an orni watching for the worm sign saves men and harvester.
		_log.line(Common::String::format("World: a worm comes near troop %u at place %u; its orni saw the worm sign in time", id, index));
		return;
	}
	switch (roll & 3) {
	case 0:
		_log.line(Common::String::format("World: a worm comes near troop %u at place %u and leaves", id, index));
		break;
	case 1:
		// 718c: men lost (bit 13): 20 fewer, never down to none.
		WRITE_LE_UINT16(&troopByte(id, 0x10), bits | 0x2000);
		if (troopByte(id, 0x1a) > 2)
			troopByte(id, 0x1a) -= 2;
		_log.line(Common::String::format("World: a worm attacks troop %u at place %u: men lost (%u left)", id, index,
				troopByte(id, 0x1a) * 10u));
		break;
	case 2:
		// 719c: the harvester is damaged and the troop stops until repaired.
		WRITE_LE_UINT16(&troopByte(id, 0x10), bits | 0x200);
		troopByte(id, 3) |= Troop::kStopped;
		_log.line(Common::String::format("World: harvester breaks down (a worm attack) for troop %u at place %u (day %u); it stops until repaired",
				id, index, day()));
		break;
	default:
		// 71a4: the worm swallows the harvester (bit 12): the troop loses it,
		// the place counts one fewer; message 6, "A worm has swallowed our
		// harvester here in -!".
		WRITE_LE_UINT16(&troopByte(id, 0x10), bits | 0x1000);
		troopByte(id, 0x19) &= 0x7f;
		--locationByte(index, 20);
		queueVision(0x0f06, placeOffset(index));
		_log.line(Common::String::format("World: a worm swallows troop %u's harvester at place %u", id, index));
		break;
	}
}

void World::mineSpice(uint id, uint index) {
	// callback_troop_location_for_troop_occupation_spice_mining, CD
	// seg000:6fe5 (floppy 7d4e).
	troopNewDay(id, index); // 6fe5 call 6e20
	if (READ_LE_UINT16(&troopByte(id, 0x10)) & 0x200) {
		// 705c: a damaged harvester mines nothing until the troop's daily
		// slot comes round; then it is repaired (7068) and mines at once,
		// without the day's event roll.
		if (!troopRepairSlot(id)) {
			WRITE_LE_UINT16(&troopByte(id, 0x0c), 0);
			troopByte(id, 3) |= Troop::kStopped; // 7074 -> 7085
			return;
		}
		WRITE_LE_UINT16(&troopByte(id, 0x10), READ_LE_UINT16(&troopByte(id, 0x10)) & ~0x200);
		_log.line(Common::String::format("World: troop %u has repaired its harvester at place %u (day %u)", id, index, day()));
		if (!spiceMiningViable(id, index))
			return;
	} else {
		if (!spiceMiningViable(id, index)) {
			// 707b: both accumulators cleared, the troop stops.
			WRITE_LE_UINT16(&troopByte(id, 0x0c), 0);
			WRITE_LE_UINT16(&troopByte(id, 0x0e), 0);
			troopByte(id, 3) |= Troop::kStopped;
			return;
		}
		// 6ff7: the worm and saboteur events (714c). A damaged harvester
		// still mines this period (the call returns to 6ffa).
		harvesterEvents(id, index);
	}
	const Location l = location(index);
	WRITE_LE_UINT16(&troopByte(id, 0x10), READ_LE_UINT16(&troopByte(id, 0x10)) | 0x100); // working
	const uint kg = harvestRate(id);
	WRITE_LE_UINT16(&troopByte(id, 0x0c), (uint16)kg);
	const uint16 total = READ_LE_UINT16(&troopByte(id, 0x0e));
	WRITE_LE_UINT16(&troopByte(id, 0x0e), (uint16)(total + kg));
	if (((total + kg) ^ total) & 0xff80)
		raiseSpiceSkill(id, 1);
	// The stock counts 10 kg batches; the remainder carries over (ds:46e1,
	// outside the saved block).
	const uint carried = kg + _harvestRemainder;
	// "add [a0], ax" (floppy CS:7d93, CD seg000:702a): 16 bits, so a stock the
	// shipment glitch has sent past zero comes round again. The other releases
	// stop at 65535.
	const uint32 newStock = _state.w(kSpiceStock) + carried / 10;
	_state.setW(kSpiceStock, (uint16)(dos() ? newStock : MIN<uint32>(newStock, 0xffff)));
	_harvestRemainder = carried % 10;
	// The place's density drops by (kg + remainder) / field size.
	if (l.spiceAmount) {
		const uint eaten = kg + locationByte(index, 19);
		locationByte(index, 19) = (byte)(eaten % l.spiceAmount);
		const uint drop = eaten / l.spiceAmount;
		locationByte(index, 18) = (byte)(drop >= l.spiceDensity ? 0 : l.spiceDensity - drop);
	}
}

void World::prospect(uint id, uint index) {
	// seg000:70cc.
	const Location l = location(index);
	if (l.status & 0x02)
		return; // a battle suspends the job
	if (!(l.status & 0x40)) {
		const Troop t = troop(id);
		uint16 duration = READ_LE_UINT16(&troopByte(id, 0x0c));
		if (!duration) {
			const uint speed = MAX<uint>(1, t.motivation + t.spiceSkill);
			duration = (uint16)(((uint)l.spiceAmount << 4) / speed);
			WRITE_LE_UINT16(&troopByte(id, 0x0c), duration);
		}
		const uint16 elapsed = (uint16)(_state.w(GameState::kGameTime) - READ_LE_UINT16(&troopByte(id, 0x0a)));
		if (duration > elapsed) {
			// Progress in percent for the troop's panel.
			if (elapsed)
				WRITE_LE_UINT16(&troopByte(id, 0x0e), (uint16)(elapsed * 100u / duration));
			return;
		}
		raiseSpiceSkill(id, 2);
		locationByte(index, 10) |= 0x40;
		_log.line(Common::String::format("Troops: troop %u prospected place %u", id, index));
	}
	WRITE_LE_UINT16(&troopByte(id, 0x0e), 100);
	// CD 7133 (floppy 7e9c): the troop whose popup is up neither marches on
	// nor stops; a period after the popup closes does it.
	if (id == _troopOnScreen)
		return;
	// seg000:9d5f: with destinations left the prospectors march to the next
	// (sub_B072); otherwise the job is done and they wait for new orders.
	if (id == kProspectorTroop && prospectorDestination(0) && issueMoveOrder(id, 0))
		return;
	troopByte(id, 3) |= Troop::kStopped;
}

bool World::dayChangedSinceLastPeriod() const {
	// CD CS:1b46, floppy CS:1e89 compare the day nibble of the saved
	// last processed clock with the current clock, including after a load.
	return ((_state.w(GameState::kGameTime) ^ word(0x1174)) & 0xf0) != 0;
}

void World::runPeriod() {
	// run_events_for_current_time_period, seg000:1b23: the troops' jobs
	// (seg000:6c6f; the table at 6c26 has spice mining and prospecting
	// transcribed so far), then the period's action (seg000:1db3).
	// Once the Harkonnen palace has fallen (ds:c2 >= 7) no troop or
	// time-of-day event runs any more (seg000:1b5e).
	const bool troopEvents = _state.b(kShipmentPaused) < 7;
	const bool newDay = dayChangedSinceLastPeriod();
	// The new-day hook's illness picker (1c5f -> 1e43) runs before the
	// stage-7 gate; Chani's cure (1d9f) after it, before the troops.
	if (newDay) {
		dailyRoomFixup(); // 1c5c -> 1d66
		illnessNewDay();
	}
	if (troopEvents)
		chaniCurePeriod();
	// seg000:1b68-1b6c (floppy CS:1eab-1eaf): the events below stage other
	// places for the conditions. The place that was staged before them is
	// kept and staged again afterwards (see the end of the events): the
	// place Paul is in, or the one a talk staged, a troop's on the map or
	// the fortress the Harkonnen captain tells of. The original keeps name
	// word 6 with it; none of the events here writes that word.
	const uint16 stagedBefore = word(0x11ce);
	// CD seg000:6c6f -> 6c46, before the troops' jobs: at phases 0x2d to
	// 0x2f, with Gurney staying in a place (record byte 2 0x80, byte 3 the
	// place) where a troop trains for war (ds:66), the story goes on to 0x30.
	// The floppy works out the same place (CS:79e0) but has no such test:
	// there only Gurney's STAY HERE answer does it.
	if (troopEvents && _resources.dosCd() && (byte)(_state.b(GameState::kPhase) - 0x2d) < 3 &&
			!(_state.w(GameState::kPersonsWith) & (1 << 4))) { // ds:10, Gurney
		const byte *gurney = _state.vars + kCharacterTable + 4 * kCharacterSize; // Gurney
		if (gurney[2] == 0x80 && gurney[3] && gurney[3] <= locationCount()) {
			stageLocationForConditions(gurney[3] - 1);
			if (_state.b(0x66)) {
				_log.line(Common::String::format("Story: Gurney is where a troop trains (place %u): phase 0x30 (CD 6c46)",
						gurney[3] - 1));
				_requestedPhase = 0x30;
			}
		}
	}
	for (uint id = 1; troopEvents && id < kTroops; ++id) {
		const Troop t = troop(id);
		if (!t.id)
			continue;
		// seg000:6c92-6ceb: a marching troop always travels; one sulking or
		// refusing (speech 0x430) sits out, unless ds:fa clears its 0x30.
		// The floppy (79fa-7a62) has no march test in the 0x430 branch: a
		// sulking troop on the march stops where it is until ds:fa.
		const bool sulking = READ_LE_UINT16(&troopByte(id, 0x12)) & 0x430;
		if ((t.occupation & 0x40) && !(floppy() && sulking)) {
			if (!(t.occupation & 0xa0) || sulking)
				troopTravelStep(id); // seg000:6ced -> 8308
			continue;
		}
		if (sulking) {
			if (!_state.b(0xfa))
				continue;
			troopByte(id, 0x12) &= 0xcf;
			if (READ_LE_UINT16(&troopByte(id, 0x12)) & 0x400)
				continue;
			if (t.occupation & 0x40) {
				if (!(t.occupation & 0xa0))
					troopTravelStep(id); // floppy 7a53 -> 7a00: the walk again
				continue;
			}
		}
		// 6c99: a troop under 20 (x 10 men) may merge into another (6d19).
		if (t.population < 0x14 * 10 && mergeSmallTroop(id))
			continue;
		if (t.occupation & 0xa0)
			continue;
		const int index = (int)(t.location - Location::kTableOffset) / Location::kRecordSize;
		if (index < 0 || (uint)index >= locationCount())
			continue;
		// The new-day routine (troopNewDay, CD 6e20) starts the spice,
		// army and irrigation handlers.
		switch (t.occupation & 0x0f) {
		case Troop::kMilitaryTraining:
			if (!t.harkonnen())
				militaryTraining(id, (uint)index);
			break;
		case Troop::kEspionage:
			if (!t.harkonnen())
				espionageTick(id, (uint)index);
			break;
		case 6:
			if (!t.harkonnen() && !(t.occupation & 0x10))
				attackTick(id, (uint)index);
			break;
		case Troop::kSpiceMining:
			mineSpice(id, (uint)index);
			break;
		case Troop::kProspecting:
			prospect(id, (uint)index);
			break;
		case Troop::kIrrigation:
		case Troop::kWindTrap:
		case Troop::kBulbGrowing:
			if (!t.harkonnen())
				runEcologyJob(id, (uint)index);
			break;
		default:
			break;
		}
		skillDecay(id); // 6cc0: after every job handler
	}
	if (troopEvents && timeSlot() == 4)
		harkonnenRaid(); // actions_time_in_day_4 (CD 1f64, floppy 227c)
	if (troopEvents && timeSlot() == 3) {
		// actions_time_in_day_3 (seg000:20a4): the Emperor's shipments.
		uint16 sighting = 0;
		if (shipmentDay(sighting))
			_emperorEnding = true;
		if (sighting)
			addSighting(sighting);
	}
	if (troopEvents && timeSlot() == 8 && shipmentReminderDue())
		queueVision(0x30b); // actions_time_in_day_8 (seg000:1dda)
	if (troopEvents && timeSlot() == 15 && (rollRandom(2) & 1)) {
		// seg000:1d10: every Harkonnen troop of 1..199 (x 10 men) gains ten men.
		for (uint id = 1; id <= kTroops; ++id) {
			const Troop t = troop(id);
			if (t.id && t.harkonnen() && troopByte(id, 26) >= 1 && troopByte(id, 26) < 200)
				++troopByte(id, 26);
		}
	}
	if (troopEvents && newDay)
		ecologyNewDay(); // seg000:63f0, on the new day
	// seg000:1b85-1b86 (floppy CS:1ec8-1ec9): the place staged before the
	// events is staged again for the conditions (skipped with the rest from
	// stage 7 on, seg000:1b5e). Both DOS releases read so; the Amiga and the
	// Sega CD keep the place Paul is in until their own code is read.
	if (troopEvents) {
		uint staged = currentLocation();
		if (!amiga() && !segaCd() && stagedBefore >= Location::kTableOffset &&
				!((stagedBefore - Location::kTableOffset) % Location::kRecordSize) &&
				(stagedBefore - Location::kTableOffset) / Location::kRecordSize < locationCount())
			staged = (stagedBefore - Location::kTableOffset) / Location::kRecordSize;
		stageLocationForConditions(staged);
	}
	if (newDay) {
		// The new-day hook (CD seg000:1c62, floppy 1fa5) runs before the
		// stage-7 gate: contact_distance_related ds:d5 grows by one a day
		// once it is 1..0xfe (0 stays 0, 0xff wraps to 0 and stays 0xff).
		// Jessica's lesson sets it to 0x80 - range / 6 (seg000:a1bf); above
		// 0x80 she offers the next one (her lines 76-78), which is how the
		// Water of Life's ds:d5 = 0xff reaches her at once.
		const byte d5 = (byte)(_state.b(0xd5) + 1);
		if (d5 >= 2)
			_state.setB(0xd5, d5);
		// New day (seg000:1c46): the Harkonnen production, sum of density / 8
		// over the places that are not Atreides, plus some chance (seg000:1cda,
		// floppy 201d): 5d36 (floppy 6ad6) passes type >= 0x28 without status
		// bit 3, so hidden sietches and held forts do not count.
		uint sum = 0;
		for (uint i = 0; i < locationCount(); ++i) {
			if (!friendlyPlace(i))
				sum += location(i).spiceDensity / 8;
		}
		_state.setW(0xa8, (uint16)(sum + rollRandom(sum / 16 + 1)));
		// Today's production (ds:a6, seg000:1c6e): the stock gained since
		// yesterday plus what was spent today (shipments, smugglers' bills,
		// ds:1172, which starts again at 0); yesterday's stock is ds:1170.
		const uint16 stock = _state.w(kSpiceStock);
		const uint16 spent = word(0x1172);
		setWord(0x1172, 0);
		// The DOS programs add in 16 bits (seg000:1c6e-1c84) before they take
		// yesterday's stock away.
		const uint32 gained = dos() ? (uint16)(spent + stock) : (uint32)spent + stock;
		_state.setW(0xa6, (uint16)(gained >= word(0x1170) ? gained - word(0x1170) : 0));
		setWord(0x1170, stock);
		if (dos()) {
			// What Duncan says about yesterday (floppy CS:1fca-1fdc, CD
			// 1c87-1c99): ds:ae keeps the finished day's figure, ds:b0 what it
			// gained over the day before and ds:b2 what it lost. His lines
			// with conditions 171 and 172 wait for one of the two.
			const uint16 today = _state.w(0xa6), before = _state.w(0xae);
			_state.setW(0xae, today);
			_state.setW(0xb0, today > before ? today - before : 0);
			_state.setW(0xb2, before > today ? before - today : 0);
			updateResultTrends(false); // seg000:1ca0-1ca3
		}
		smugglerRestock(); // seg000:1ca5
		// The spice troops at work, for the logs (the harvest is per period).
		uint miners = 0, rate = 0, idle = 0;
		for (uint id = 1; id < kTroops; ++id) {
			const Troop t = troop(id);
			if (!t.id || !t.hired() || t.harkonnen() || (t.occupation & 0x0f) != Troop::kSpiceMining)
				continue;
			++miners;
			const uint kg = READ_LE_UINT16(&troopByte(id, 0x0c));
			rate += kg;
			if (!kg || (t.occupation & (Troop::kStopped | 0x40)))
				++idle;
		}
		_log.line(Common::String::format("Clock: day %u, spice %u kg; %u miners (%u idle), %u kg a period", day(),
				spiceStock(), miners, idle, rate));
	}
	setWord(0x1174, _state.w(GameState::kGameTime));
}

void World::advanceTime(uint slots) {
	for (uint n = 0; n < slots; ++n) {
		_state.setW(GameState::kGameTime, (uint16)(_state.w(GameState::kGameTime) + 1));
		runPeriod();
	}
}

uint World::day() const {
	return 1 + _state.w(GameState::kGameTime) / kSlotsPerDay;
}

uint World::displayDay() const {
	// get_ingame_day_3_periods_later (seg000:1ad1): the original panels
	// advance the displayed day three periods before the simulation boundary.
	return (uint)((_state.w(GameState::kGameTime) + 3) >> 4) % 365 + 1;
}

uint World::timeSlot() const {
	return _state.w(GameState::kGameTime) % kSlotsPerDay;
}

uint World::spiceStock() const {
	return _state.w(kSpiceStock) * 10u;
}

void World::rollRoomRotation() {
	// CD loc_14FB0 (the end of the landing sequence): ds:0xC5 = rand's al.
	// sal_read_position_markers adds its low nibble to each person's group
	// before taking the slot, so people stand elsewhere after every flight.
	// A comparison run replays the original's bytes, read from its dumps
	// (dune_room_rotations=5,15,132,217: one per landing, in order).
	byte value = (byte)lcgRand();
	if (ConfMan.hasKey("dune_room_rotations")) {
		const Common::String list = ConfMan.get("dune_room_rotations");
		uint index = 0;
		for (const char *p = list.c_str(); *p; ) {
			const char *end = strchr(p, ',');
			if (index++ == _roomRotations) {
				value = (byte)atoi(p);
				break;
			}
			if (!end)
				break;
			p = end + 1;
		}
		++_roomRotations;
	}
	_state.setB(0xc5, value);
	_log.line(Common::String::format("Room rotation: ds:C5 = %u", _state.b(0xc5)));
}

void World::markDiscovered(uint index) {
	// location_mark_discovered, seg000:425b.
	const Location l = location(index);
	if (!l.hidden())
		return;
	locationByte(index, 10) &= ~0x80;
	locationByte(index, 11) = 0;
	if (l.isSietch())
		_state.setB(GameState::kSietchesAvailable, (byte)(_state.b(GameState::kSietchesAvailable) + 1));
	_log.line(Common::String::format("World: place %u discovered", index));
	// Tuono-Harg (first name 3 Tuono, last name 6 Harg: the word 0x0603) moves the story to 0x10.
	if (l.firstName == 3 && l.lastName == 6)
		_requestedPhase = 0x10;
}

bool World::discoverable(uint index) const {
	const Location l = location(index);
	// seg000:4125-4131: any hidden place (villages too) once the story phase
	// reaches its byte 0x0b.
	return l.hidden() && l.discoverPhase != 0xff && l.discoverPhase <= _state.b(GameState::kPhase);
}

void World::applyCelimynTuekFix() {
	// The wiki's save patch (place record 0c 05 .. 03 00 80 ff: type 3, no
	// troop, hidden, discovery phase 0xff) done in memory: byte 0x0b becomes
	// 0x58, so the flight search (floppy sub_6223, 6257: cmp ds:2A, [si+0Bh])
	// finds the sietch from phase 0x58 on.
	if (!_fixCelimynTuek)
		return;
	for (uint i = 0; i < locationCount(); ++i) {
		const Location l = location(i);
		if (l.firstName != 0x0c || l.lastName != 0x05 || !l.hidden() || l.discoverPhase != 0xff)
			continue;
		locationByte(i, 11) = 0x58;
		_log.line(Common::String::format("Option: dune_fix_celimyn_tuek: place %u discovery phase 0xff -> 0x58", i));
	}
}

uint World::rowCells(int latitude) const {
	const uint row = (uint)ABS(latitude);
	if ((row + 1) * 8 > _tablat.size())
		return 0;
	return 2u * READ_BE_UINT16(_tablat.data() + 8 * row + 2);
}

uint World::unitsPerCell(int latitude) const {
	// Built at startup from TABLAT; checked against the floppy's ds:43C7 on all 99 rows.
	const uint cells = rowCells(latitude);
	return cells ? (131072 + cells) / (2 * cells) : 65535;
}

namespace {

/** x86 idiv: the quotient truncated toward zero. */
int truncDiv(int a, int b) {
	const int q = ABS(a) / ABS(b);
	return (a >= 0) == (b > 0) ? q : -q;
}

} // namespace

bool World::compassAngle(uint16 fromLng, int16 fromLat, uint16 toLng, int16 toLat, byte &angle) {
	int bx = (int16)(toLat - fromLat), dx = (int16)(toLng - fromLng);
	if (bx < -0x80 || bx >= 0x80) {
		bx >>= 1;
		dx >>= 1;
	}
	bx = (int16)((bx & 0xff) << 8); // the latitude in the units of a longitude cell (x256)
	const int ax = ABS(bx), cx = ABS(dx);
	if (cx >= ax) {
		if (cx < 1)
			return false;
		const byte al = (byte)truncDiv(0x20 * bx, dx);
		angle = (byte)(dx >= 0 ? al + 0x40 : al + 0xc0);
		return true;
	}
	if (ax < 1)
		return false;
	byte al = (byte)truncDiv(0x20 * dx, bx);
	if (bx >= 0)
		al = (byte)(al - 0x80);
	angle = (byte)-al;
	return true;
}

void World::travelStep(uint16 &longitude, int16 &latitude, byte &fraction, byte &heading) const {
	// 7E19: the heading as a major component of 0x20 and a minor one.
	int cdx, cbx;
	const byte bl = (byte)(heading + 0x20);
	if ((bl & 0x7f) >= 0x40) {
		byte a = (byte)(heading - 0x40);
		cdx = 0x20;
		if (bl & 0x80) {
			cdx = -0x20;
			a = (byte)-(byte)(a - 0x80);
		}
		cbx = (int8)a;
	} else {
		byte a = heading;
		cbx = -0x20;
		if (bl & 0x80) {
			a = (byte)-(byte)(a - 0x80);
			cbx = 0x20;
		}
		cdx = (int8)a;
	}
	// 7E87: both scaled by the units per cell at this latitude.
	const int bp = (int)unitsPerCell(latitude);
	int lngDelta = truncDiv(bp * cdx, 0x20);
	const int latDelta = truncDiv(cbx * bp, 0x20);
	int ax = ABS(latDelta) + fraction;
	if ((ax >> 8) > 1) {
		lngDelta = truncDiv(lngDelta * 256, ax);
		ax = 0x100;
	}
	fraction = (byte)(ax & 0xff);
	int rows = ax >> 8;
	if (latDelta < 0)
		rows = -rows;
	latitude = (int16)(latitude + rows);
	longitude = (uint16)(longitude + lngDelta);
	if ((uint16)(latitude + 0x60) >= 0xc0) {
		heading = (byte)(heading + 0x80);
		longitude = (uint16)(longitude + 0x8000);
	}
}

uint World::cellDistance(uint16 lng0, int16 lat0, uint16 lng1, int16 lat1) const {
	// The engine's own measure, in cells of the first latitude's row: a
	// flight's length, the bot's estimates. The original's rules for the
	// contact, the flight's nearest place and its sightings are below.
	const uint cells = MAX<uint>(1, rowCells(lat0));
	const uint dLng = (uint)ABS((int)(int16)(lng1 - lng0)) * cells / 65536;
	return MAX<uint>(dLng, (uint)ABS(lat1 - lat0));
}

uint World::contactDistance(uint16 lng0, int16 lat0, uint16 lng1, int16 lat1) const {
	// seg000:7c63 and 7c8f (floppy 8974 and 89a0): max(|dlng| / units per cell
	// at the first latitude, |dlat|), the DOS programs dividing by their
	// table (ds:4880, floppy ds:43c7). The other releases keep the exact row.
	if (!dos())
		return cellDistance(lng0, lat0, lng1, lat1);
	return MAX<uint>((uint)ABS((int)(int16)(lng1 - lng0)) / unitsPerCell(lat0), (uint)ABS(lat1 - lat0));
}

uint World::nearestPlaceDistance(uint16 lng0, int16 lat0, uint16 lng1, int16 lat1) const {
	// TOWARDS NEAREST PLACE (CD 50c7 -> 5344, floppy 60f5): the longitude's
	// high byte against the rows, whatever the latitude.
	if (!dos())
		return cellDistance(lng0, lat0, lng1, lat1);
	return MAX<uint>((uint)ABS((int)(int16)(lng1 - lng0)) >> 8, (uint)ABS(lat1 - lat0));
}

int World::sightKey(uint16 longitude, int16 latitude, uint index) const {
	// The flight's scan (CD 4108-4117 with b56c and b53b, floppy 4361-4370):
	// nine rows of nine map cells round the position, each row round its own
	// cell under the longitude; a place is found by its cell. A later cell of
	// the scan wins.
	const Location l = location(index);
	if (!dos())
		return cellDistance(longitude, latitude, l.longitude, l.latitude) <= 4 ? (int)index : -1;
	const int first = MAX<int>(latitude - 4, -98);
	for (int k = 0; k < 9; ++k) {
		const int row = first + k;
		const int cells = (int)rowCells(row), centre = mapCell(longitude, (int16)row);
		if (!cells || centre < 0)
			continue;
		// The row's first cell: longitude 0 is its start.
		const int start = mapCell(0, (int16)row), column = (int)l.mapOffset - start;
		if (column < 0 || column >= cells)
			continue;
		const int east = (column - (centre - start) + 4 + cells) % cells;
		if (east < 9)
			return 9 * k + east;
	}
	return -1;
}

bool World::prepareNewGame() {
	Common::Array<byte> map2;
	_harvestRemainder = 0;
	if (!_resources.load("TABLAT.BIN", _tablat) || !_resources.load("MAP2.HSQ", map2) || map2.size() < 50681) {
		_log.line("World: TABLAT.BIN or MAP2.HSQ missing, spice fields not prepared");
		return false;
	}
	// seg000:0169: a histogram of MAP2's bytes, each count starting at 7.
	uint histogram[256];
	for (uint i = 0; i < 256; ++i)
		histogram[i] = 7;
	for (uint i = 0; i < 50681; ++i)
		++histogram[map2[i]];
	const uint kMapCentre = 0x62fc;
	for (uint i = 0; i < locationCount(); ++i) {
		const Location l = location(i);
		const uint row = (uint)ABS(l.latitude);
		if ((row + 1) * 8 > _tablat.size())
			continue;
		const int rowOffset = READ_BE_UINT16(_tablat.data() + 8 * row);
		const uint cells = 2u * READ_BE_UINT16(_tablat.data() + 8 * row + 2);
		// sub_1b58b: the cell under the longitude, rounded; sub_1b5c5 snaps
		// the longitude to that cell's start.
		const uint32 product = (uint32)l.longitude * cells;
		const uint cell = (product >> 16) + ((product >> 15) & 1);
		const int offset = (int)kMapCentre + (l.latitude < 0 ? -rowOffset : rowOffset) + (int)cell;
		if (offset < 0 || offset >= (int)map2.size() || !cells)
			continue;
		WRITE_LE_UINT16(&locationByte(i, 2), (uint16)((((uint32)cell & 0xffff) << 16) / cells));
		WRITE_LE_UINT16(&locationByte(i, 6), (uint16)offset);
		locationByte(i, 16) = map2[offset];
		locationByte(i, 17) = (byte)(histogram[map2[offset]] >> 4);
	}
	// seg000:01e0: each troop of a place gets the place's record and position,
	// and its region (the place's first-name id) in the low nibble of byte 18,
	// bit 7 for the southern regions.
	for (uint i = 0; i < locationCount(); ++i) {
		const Location l = location(i);
		Common::Array<uint> ids;
		troopsAt(i, ids);
		for (uint k = 0; k < ids.size(); ++k) {
			const uint id = ids[k];
			WRITE_LE_UINT16(&troopByte(id, 4), (uint16)(Location::kTableOffset + i * Location::kRecordSize));
			WRITE_LE_UINT16(&troopByte(id, 6), READ_LE_UINT16(&locationByte(i, 2)));
			WRITE_LE_UINT16(&troopByte(id, 8), (uint16)l.latitude);
			const byte region = l.firstName & 0x0f;
			byte high = troopByte(id, 18) & 0x70;
			if (region > 3)
				high ^= 0x80;
			if (region > 5)
				high ^= 0x80;
			if (region > 9)
				high ^= 0x80;
			troopByte(id, 18) = (byte)(high | region);
		}
	}
	_log.line("World: spice fields and troops prepared (seg000:0169)");
	resetMap(); // a new game's map, the places' cells marked (seg000:01a1)
	return true;
}

} // namespace Dune
