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

#ifndef ENGINES_DUNE_VOICES_H
#define ENGINES_DUNE_VOICES_H

#include "common/array.h"
#include "common/scummsys.h"
#include "common/str.h"

/*
 * The DOS CD's voice files: how a line names its recording (seg000:a6cc,
 * a8bc), which take it is (88b6, 89d3, 8a3b-8b0e), and the other numbers that
 * end up as names (456c, 80df). Plain values in, plain values out: nothing
 * here reads the engine's state.
 */

namespace Dune {

enum {
	kVoiceGroups = 17,       ///< DIALOGUE groups, each with its number base
	kVoiceGenericGroup = 16, ///< messages and the threat's answers (ds:47dc)
	kVoiceFremen = 14,       ///< speakers 14 and 15 share the letter O and base 210
	kVoiceCaptain = 12,
	kVoiceNarrator = 25      ///< letter Z (ab54: bx = 0x19)
};

/**
 * The take the text of a line chose (ds:47e0), for the entries whose first
 * byte has bit 0x10 (ds:47de): the first inserted name or number that says
 * something wins, else a random take 0..3 at the end of the first page.
 */
struct VoiceTake {
	bool wanted = false; ///< the bit is still set
	bool random = false; ///< nothing chose: the caller draws 0..3 once (89d3, e3b7)
	byte action = 0;     ///< the entry's action (byte 0 & 0x0f)
	byte value = 0;
};

/** An inserted name, text code 0x80-0x8F with the 1-based string @p id (8a3b). */
void voiceTakeName(VoiceTake &take, byte code, uint16 id);
/** An inserted number, text codes 0x90-0x9F, from the variable at @p variable (8acc). */
void voiceTakeNumber(VoiceTake &take, byte variable, uint value);
/** The end of a page (89d3). */
void voiceTakePageEnd(VoiceTake &take);

/**
 * The number base of every DIALOGUE group (ds:d7f4, built at cfb9): the first
 * sentence of the group's first list that is not empty, minus one.
 */
bool voiceBaseTable(const Common::Array<byte> &dialogue, uint16 (&base)[kVoiceGroups]);

/** A line as a6cc takes it. */
struct VoiceLine {
	byte speaker = 0;   ///< ds:47c4; 14 and more share one folder
	uint16 number = 0;  ///< the entry's sentence number, 1-based as in the file
	byte take = 0;      ///< page number | ds:47e0: 0 no letter, 1 = B, 2 = C, ...
	bool generic = false; ///< ds:47dc: a line of group 16
	bool intro = false;   ///< ds:227d: the number is used as it is
	bool outside = false; ///< see voiceOutside()
};

/**
 * The file of @p line and the one to try when it does not exist (the other of
 * I and O, a74a). @p face receives the speaker whose face the line takes: the
 * captain's for the two Fremen lines 0x2c and 0x2d (a713).
 */
void voiceFileNames(const VoiceLine &line, const uint16 (&base)[kVoiceGroups], Common::String &name,
		Common::String &other, byte *face = nullptr);

/** P<L>\\P<L><hhh><I or O><take>.VOC (a8bc), L = 'A' + @p letter. */
Common::String voiceName(byte letter, uint number, byte take, bool outside);

/** O for a vision being set up (ds:ea), away from a place (ds:6) or in room 1 (ds:4), else I (a8e1-a8fa). */
bool voiceOutside(byte visionType, byte placeByte, byte room);

/** The number of a place's recorded name (456c): 0x2bc + ((first - 1) << 4 | last), in the Fremen folder. */
uint voicePlaceNumber(byte firstName, byte lastName);
/** The number of a spoken prompt in the Fremen folder (80df): COMMAND id (1-based) + 0x10a. */
uint voicePromptNumber(uint commandId);

} // namespace Dune

#endif // ENGINES_DUNE_VOICES_H
