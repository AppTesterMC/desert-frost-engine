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
#include "common/scummsys.h"
#include "common/tokenizer.h"

#include "engines/engine.h"
#include "graphics/cursorman.h"

#include "dune/cursor.h"
#include "dune/debug.h"

namespace Dune {

namespace {

const uint kCursorSize = 16;
const uint kHotspotX = 0, kHotspotY = 0;

// Verbatim from DNCDPRG.EXE, DS:0x2588 (mask) and DS:0x25A8 (image).
const uint16 kArrowMask[kCursorSize] = {
	0x3fff, 0x1fff, 0x0fff, 0x07ff, 0x03ff, 0x01ff, 0x00ff, 0x007f,
	0x003f, 0x003f, 0x01ff, 0x10ff, 0x30ff, 0xf87f, 0xf87f, 0xfc7f
};
const uint16 kArrowImage[kCursorSize] = {
	0x0000, 0x4000, 0x6000, 0x7000, 0x7800, 0x7c00, 0x7e00, 0x7f00,
	0x7f80, 0x7c00, 0x6c00, 0x4600, 0x0600, 0x0300, 0x0300, 0x0000
};

enum {
	kTransparent = 0,
	kBlack = 1,
	kWhite = 2
};

} // namespace

void showGameCursor() {
	byte pixels[kCursorSize * kCursorSize];
	for (uint y = 0; y < kCursorSize; ++y) {
		for (uint x = 0; x < kCursorSize; ++x) {
			const uint16 bit = 0x8000 >> x;
			byte &pixel = pixels[y * kCursorSize + x];
			if (kArrowImage[y] & bit)
				pixel = kWhite;
			else
				pixel = (kArrowMask[y] & bit) ? kTransparent : kBlack;
		}
	}

	const byte palette[3 * 3] = { 0, 0, 0, 0, 0, 0, 255, 255, 255 };
	CursorMan.replaceCursor(pixels, kCursorSize, kCursorSize, kHotspotX, kHotspotY, kTransparent);
	CursorMan.replaceCursorPalette(palette, 0, 3);
	CursorMan.showMouse(true);
}

void hideGameCursor() {
	CursorMan.showMouse(false);
}

bool preferDirectTouch() {
	// The same key is read by the iOS and Android backends; their words for
	// "a tap clicks under the finger" differ.
	const char *const key = "touch_mode_2d_games";
#ifdef __ANDROID__
	const char *const direct = "mouse";
#else
	const char *const direct = "direct";
#endif
	const Common::String before = ConfMan.get(key);
	// Only the engine writes this key in the transient domain, which is read
	// before the game's own: drop the last answer before deciding again.
	ConfMan.getDomain(Common::ConfigManager::kTransientDomain)->erase(key);
	const Common::String &game = ConfMan.getActiveDomainName();
	const Common::String &global = Common::ConfigManager::kApplicationDomain;
	const bool chosen = (!game.empty() && ConfMan.hasKey(key, game)) ||
		(ConfMan.hasKey(key, global) && ConfMan.get(key, global) != "touchpad");
	if (!chosen)
		ConfMan.set(key, direct, Common::ConfigManager::kTransientDomain);
	return ConfMan.get(key) != before;
}

void checkTouchOptions(Engine &engine, StartupLog &log) {
	const char *const key = "touch_mode_2d_games";
	const Common::String &game = ConfMan.getActiveDomainName();
	Common::StringTokenizer words(ConfMan.get("dune_test_touch_options"), ",");
	while (!words.empty()) {
		const Common::String word = words.nextToken();
		if (word == "default")
			ConfMan.removeKey(key, game);
		else
			ConfMan.set(key, word, game);
		engine.applyGameSettings();
		log.line(Common::String::format("Touch: options '%s', 2D games mode '%s'", word.c_str(), ConfMan.get(key).c_str()));
	}
}

} // namespace Dune
