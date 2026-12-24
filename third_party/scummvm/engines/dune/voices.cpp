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

#include "dune/voices.h"

#include "common/endian.h"
#include "common/util.h"

namespace Dune {

static void voiceTakeChosen(VoiceTake &take, byte value) {
	// 8ac3: the value is stored and the entry's bit goes, so later words say nothing.
	take.value = value;
	take.wanted = false;
}

void voiceTakeName(VoiceTake &take, byte code, uint16 id) {
	if (!take.wanted)
		return;
	// 8a3b: ax = the string's id, bh = the text code. The range tests look at
	// al or at the whole word, both unsigned.
	uint16 value = id;
	if (code == 0x8b) {
		voiceTakeChosen(take, (byte)(value - 0x108));
	} else if (code == 0x84) {
		if (value == 0x48)
			voiceTakeChosen(take, 0);
		else if ((byte)(value - 0x49) < 3)
			voiceTakeChosen(take, (byte)(value - 0x49));
		else if ((uint16)(value - 0x18) < 12)
			voiceTakeChosen(take, (byte)(value - 0x18));
	} else if (code == 0x83 || code == 0x8c) {
		if ((byte)(value - 0xe8) < 7)
			voiceTakeChosen(take, (byte)(value - 0xe8));
	} else if (code >= 0x86 && code <= 0x88) {
		if (take.action == 1 && (byte)(value - 0xd1) < 7)
			voiceTakeChosen(take, (byte)(value - 0xd1));
	} else if (code == 0x85) {
		if (take.action == 1)
			voiceTakeChosen(take, value == 0x74 ? 1 : 0);
	} else if (code == 0x89) {
		if ((byte)(value - 0xda) < 8)
			voiceTakeChosen(take, (byte)(value - 0xda));
	}
}

void voiceTakeNumber(VoiceTake &take, byte variable, uint value) {
	if (!take.wanted)
		return;
	// 8acc: by the variable's address; al holds the low byte of the value.
	if (variable == 0xcf) {
		voiceTakeChosen(take, (byte)MIN<uint>((byte)value, 8));
	} else if (variable == 0x55 || variable == 0x61) {
		voiceTakeChosen(take, (byte)MIN<uint>((byte)(value - 1), 4));
	} else if (variable == 0x44 && take.action == 1) {
		voiceTakeChosen(take, (byte)MIN<uint>((byte)(value - 1), 8));
	}
}

void voiceTakePageEnd(VoiceTake &take) {
	if (!take.wanted)
		return;
	take.random = true;
	take.wanted = false;
}

bool voiceBaseTable(const Common::Array<byte> &dialogue, uint16 (&base)[kVoiceGroups]) {
	const uint lists = kVoiceGroups * 8;
	if (dialogue.size() < lists * 2)
		return false;
	// cfb9: walk the list pointers; an empty list moves to the next one, the
	// first entry found gives the group's base, then on to the next group.
	uint list = 0;
	for (uint group = 0; group < kVoiceGroups; ++group) {
		uint offset = 0;
		for (; list < lists; ++list) {
			offset = READ_LE_UINT16(dialogue.data() + list * 2);
			if (offset + 4 > dialogue.size())
				return false;
			if (READ_LE_UINT16(dialogue.data() + offset) != 0xffff)
				break;
		}
		if (list >= lists)
			return false;
		base[group] = (uint16)((READ_BE_UINT16(dialogue.data() + offset + 2) & 0x3ff) - 1);
		list = (list & ~7u) + 8;
	}
	return true;
}

Common::String voiceName(byte letter, uint number, byte take, bool outside) {
	const char folder = (char)('A' + letter);
	Common::String name = Common::String::format("P%c\\P%c%03X%c", folder, folder, number & 0xfff, outside ? 'O' : 'I');
	if (take)
		name += (char)('A' + take);
	return name + ".VOC";
}

void voiceFileNames(const VoiceLine &line, const uint16 (&base)[kVoiceGroups], Common::String &name,
		Common::String &other, byte *face) {
	// a6e6-a710. The speaker is clamped to 14 before the base is looked up, so
	// the chiefs (15) use the Fremen's.
	// The narrator (ab54) is built by a8bc with bx = 0x19 itself: letter Z, no
	// clamp, no base, and the indoor letter only (no other letter to try).
	const bool narrator = line.speaker == kVoiceNarrator;
	const byte speaker = narrator ? (byte)kVoiceNarrator : MIN<byte>(line.speaker, kVoiceFremen);
	uint16 number = line.number;
	if (line.generic)
		number = (uint16)(number - base[kVoiceGenericGroup] + 999);
	else if (!line.intro)
		number = (uint16)(number - base[speaker]);
	if (face)
		*face = speaker == kVoiceFremen && (number & 0xfe) == 0x2c ? (byte)kVoiceCaptain : line.speaker;
	name = voiceName(speaker, number, line.take, line.outside);
	other = narrator ? name : voiceName(speaker, number, line.take, !line.outside);
}

bool voiceOutside(byte visionType, byte placeByte, byte room) {
	return (int8)visionType > 0 || placeByte != 0x80 || room == 1;
}

uint voicePlaceNumber(byte firstName, byte lastName) {
	return 0x2bc + ((byte)(((byte)(firstName - 1) << 4) | lastName));
}

uint voicePromptNumber(uint commandId) {
	return commandId + 0x10a;
}

} // namespace Dune
