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

#include "graphics/managed_surface.h"

#include "dune/debug.h"
#include "dune/dialogue.h"
#include "dune/portraits.h"
#include "dune/resource.h"
#include "dune/sprite.h"

namespace Dune {

// In the order of the DIALOGUE groups; the original's resource is person + 2.
const char *const kCharacterSheets[Dialogue::kCharacters] = {
	"LETO.HSQ", "JESS.HSQ", "HAWA.HSQ", "IDAH.HSQ", "GURN.HSQ", "STIL.HSQ", "KYNE.HSQ", "CHAN.HSQ",
	"HARA.HSQ", "BARO.HSQ", "FEYD.HSQ", "EMPR.HSQ", "HARK.HSQ", "SMUG.HSQ", "FRM1.HSQ", "FRM2.HSQ", nullptr
};
void checkPortraitSheets(OSystem *system, const Resource &resources, StartupLog &log) {
	Graphics::ManagedSurface scratch;
	scratch.create(320, 200, Graphics::PixelFormat::createFormatCLUT8());
	// The third Fremen head has no group of its own; PAUL.HSQ is the mirror's.
	Common::Array<const char *> names;
	for (uint i = 0; i < Dialogue::kCharacters; ++i) {
		if (kCharacterSheets[i])
			names.push_back(kCharacterSheets[i]);
	}
	names.push_back("FRM3.HSQ");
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
}

} // namespace Dune
