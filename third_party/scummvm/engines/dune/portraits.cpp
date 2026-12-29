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

#include "common/array.h"
#include "common/str.h"
#include "common/util.h"

#include "graphics/managed_surface.h"

#include "dune/amiga.h"
#include "dune/debug.h"
#include "dune/dialogue.h"
#include "dune/portraits.h"
#include "dune/resource.h"
#include "dune/sprite.h"
#include "dune/world.h"

namespace Dune {

// In the order of the DIALOGUE groups; the original's resource is person + 2.
static const char *const kCharacterSheets[Dialogue::kCharacters] = {
	"LETO.HSQ", "JESS.HSQ", "HAWA.HSQ", "IDAH.HSQ", "GURN.HSQ", "STIL.HSQ", "KYNE.HSQ", "CHAN.HSQ",
	"HARA.HSQ", "BARO.HSQ", "FEYD.HSQ", "EMPR.HSQ", "HARK.HSQ", "SMUG.HSQ", "FRM1.HSQ", "FRM2.HSQ", nullptr
};
static const char *const kFremenHeads[3] = { "FRM1.HSQ", "FRM2.HSQ", "FRM3.HSQ" };

/** A chief in the last phase (floppy 9c3e-9c43, CD 9143-9148): no troop's face. */
static bool troopFaceGone(uint person, byte phase) {
	return person >= World::kFremenChief && phase == 0xc8;
}

uint portraitVariant(uint person, byte placeName, uint troop, byte phase) {
	if (person == World::kSmuggler)
		return (placeName >> 1) + 1;
	if (!troop || troopFaceGone(person, phase))
		return 0;
	return World::fremenExpression(troop) + 1;
}

const char *portraitSheet(uint person, uint troop, byte phase) {
	if (troop && !troopFaceGone(person, phase))
		return kFremenHeads[World::fremenHead(troop)];
	// Troop chiefs past the first (16, 17, ...) speak as person 15.
	const uint group = MIN<uint>(person, World::kFremenChief);
	return group < Dialogue::kCharacters ? kCharacterSheets[group] : nullptr;
}

uint portraitIndex(uint person, uint troop, byte phase) {
	if (troop && !troopFaceGone(person, phase))
		return World::kFremen + World::fremenHead(troop);
	return MIN<uint>(person, World::kFremenChief);
}

uint mouthFrame(uint portrait, uint variant, uint code) {
	if (!variant)
		return code;
	return code + (portrait == World::kSmuggler ? 5 : 4) * (variant - 1);
}

PortraitSet portraitTalk(uint variant, uint pick, bool cuffed) {
	PortraitSet talk = { variant ? variant - 1 : pick & 3, variant ? 32u : 0u };
	if (cuffed)
		talk.set += 5;
	return talk;
}

uint portraitRest(uint person, uint variant, byte phase, bool cuffed) {
	const uint set = variant ? variant - 1 : (person == 7 && phase >= 0xc8 ? 5 : 4);
	return set + (cuffed ? 5 : 0);
}

namespace {

/** Log one face the game can ask for; false when its sheet has not got it. */
bool checkFace(const Resource &resources, OSystem *system, StartupLog &log, uint person, byte placeName,
		uint troop, byte phase, bool cuffed) {
	const char *name = portraitSheet(person, troop, phase);
	const uint variant = portraitVariant(person, placeName, troop, phase);
	const PortraitSet talk = portraitTalk(variant, 3, cuffed);
	const uint rest = portraitRest(person, variant, phase, cuffed);
	bool found = false;
	Common::Array<byte> data;
	if (name && resources.load(name, data)) {
		Sprite sheet(system, data);
		// The named talk sets are picked at random: the last of them.
		found = sheet.animationFrameCount(talk.set) > talk.first && sheet.animationFrameCount(rest);
		if (variant)
			found = found && sheet.animationFrameCount(rest) >= 8 * portraitIdleStarts(variant);
	}
	log.line(Common::String::format("Sheets: face who=%u place=%u troop=%u phase=%u cuffed=%u sheet=%s talk=%u@%u rest=%u%s",
			person, placeName, troop, phase, cuffed ? 1 : 0, name ? name : "-", talk.set, talk.first, rest,
			found ? "" : " MISSING"));
	return found;
}

} // namespace

void checkPortraitSheets(OSystem *system, const Resource &resources, StartupLog &log) {
	Graphics::ManagedSurface scratch;
	scratch.create(320, 200, Graphics::PixelFormat::createFormatCLUT8());
	// The third Fremen head has no group of its own; PAUL.HSQ is the mirror's.
	Common::Array<const char *> names;
	for (uint i = 0; i < Dialogue::kCharacters; ++i) {
		if (kCharacterSheets[i])
			names.push_back(kCharacterSheets[i]);
	}
	names.push_back(kFremenHeads[2]);
	names.push_back("PAUL.HSQ");
	for (uint i = 0; i < names.size(); ++i) {
		const char *name = names[i];
		Common::Array<byte> data;
		if (!resources.load(name, data)) {
			log.line(Common::String::format("Sheets: %s not found", name));
			continue;
		}
		Sprite sheet(system, data);
		const uint sets = sheet.animationCount();
		uint frames = 0, images = 0, bad = 0;
		for (uint set = 0; set < sets; ++set) {
			for (uint frame = 0; frame < sheet.animationFrameCount(set); ++frame, ++frames) {
				sheet.checkAnimationFrame(set, frame, images, bad);
				sheet.drawAnimationFrame(set, frame, scratch.surfacePtr(), 0, 0);
			}
		}
		log.line(Common::String::format("Sheets: %s groups %u sets %u frames %u images %u bad %u clamped %u",
				name, sheet.animationGroupCount(), sets, frames, images, bad, sheet.clampedReferences()));
	}
	if (amigaRelease())
		return; // the face rules are the DOS programs'
	uint faces = 0, missing = 0;
	auto face = [&](uint person, byte placeName, uint troop, byte phase, bool cuffed) {
		++faces;
		if (!checkFace(resources, system, log, person, placeName, troop, phase, cuffed))
			++missing;
	};
	for (uint person = 0; person < World::kSmuggler; ++person) {
		face(person, 0, 0, 0, false);
		face(person, 0, 0, 0xc8, false);
	}
	face(World::kCaptain, 0, 0, 0, true);
	static const byte kVillageNames[] = { 1, 3, 5, 6, 9, 11 }; // the villages' first names
	for (uint i = 0; i < ARRAYSIZE(kVillageNames); ++i)
		face(World::kSmuggler, kVillageNames[i], 0, 0, false);
	for (uint troop = 1; troop <= 67; ++troop) {
		face(World::kFremenChief - 1, 0, troop, 0, false);
		face(World::kFremenChief, 0, troop, 0, false);
		face(World::kFremenChief, 0, troop, 0xc8, false);
	}
	log.line(Common::String::format("Sheets: faces %u missing %u", faces, missing));
}

} // namespace Dune
