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
 * dune_test_voices: every page of every DIALOGUE entry, named with the
 * engine's own functions, and its recording loaded from DUNE.DAT; and for
 * each sheet, whether its last animation set has a frame for every mouth code
 * those recordings hold.
 */

#include "dune/debug.h"
#include "dune/dialogue.h"
#include "dune/portraits.h"
#include "dune/resource.h"
#include "dune/sound.h"
#include "dune/sprite.h"
#include "dune/text.h"
#include "dune/voices.h"

namespace Dune {

namespace {

struct VoiceCheck {
	Resource &resources;
	StartupLog &log;
	uint16 base[kVoiceGroups] = {};
	uint files = 0, unreadable = 0, streams = 0;
	uint32 codes[kVoiceFremen + 1] = {}; ///< the mouth codes of each face, one bit a code

	VoiceCheck(Resource &r, StartupLog &l) : resources(r), log(l) {}

	/** Whether the page has a recording in @p speaker's folder, read and parsed. */
	bool recorded(VoiceLine line, byte speaker) {
		line.speaker = speaker;
		Common::String name, other;
		byte face = 0;
		voiceFileNames(line, base, name, other, &face);
		Common::Array<byte> data;
		if (!resources.load(name, data)) {
			name = other;
			if (!resources.load(name, data))
				return false;
		}
		++files;
		VoiceClip clip;
		if (!clip.parse(data)) {
			++unreadable;
			log.line(Common::String::format("Voices: %s cannot be read", name.c_str()));
		}
		if (!clip.lips.empty()) {
			++streams;
			for (uint i = 0; i < clip.lips.size(); ++i)
				codes[MIN<uint>(face, kVoiceFremen)] |= 1u << (clip.lips[i] & 31);
		}
		return true;
	}

	/** The mouth sets of the 17 talking sheets against those codes. */
	void checkMouths() {
		static const char *const kSheets[17] = { "LETO", "JESS", "HAWA", "IDAH", "GURN", "STIL", "KYNE", "CHAN",
				"HARA", "BARO", "FEYD", "EMPR", "HARK", "SMUG", "FRM1", "FRM2", "FRM3" };
		uint sheets = 0, missing = 0;
		for (uint portrait = 0; portrait < ARRAYSIZE(kSheets); ++portrait) {
			Common::Array<byte> data;
			if (!resources.load(Common::String::format("%s.HSQ", kSheets[portrait]), data))
				continue;
			++sheets;
			Sprite sheet(nullptr, data);
			const uint sets = sheet.animationCount();
			const uint frames = sets ? sheet.animationFrameCount(sets - 1) : 0;
			// A smuggler has six faces, a Fremen head 15 or 17 (9123).
			const uint variants = portrait == 13 ? 6 : portrait == 14 ? 15 : portrait > 14 ? 17 : 1;
			const uint32 used = codes[MIN<uint>(portrait, kVoiceFremen)];
			uint without = 0, top = 0;
			for (uint code = 0; code < 32; ++code) {
				if (!(used & (1u << code)))
					continue;
				top = code;
				for (uint v = 1; v <= variants; ++v)
					if (mouthFrame(portrait, portrait < 13 ? 0 : v, code) >= frames)
						++without;
			}
			missing += without;
			log.line(Common::String::format("Mouths: %s: %u frame(s), codes up to %u, %u face(s), %u without a frame",
					kSheets[portrait], frames, top, variants, without));
		}
		log.line(Common::String::format("Mouths: %u sheet(s), %u recording(s) with a mouth stream, %u code(s) without a frame",
				sheets, streams, missing));
	}
};

} // namespace

void checkVoiceFiles(Resource &resources, uint language, StartupLog &log) {
	if (!resources.dosCd()) {
		log.line("Voices: this release has none");
		return;
	}
	Dialogue dialogue;
	SentenceBank sentences(resources, log);
	VoiceCheck check(resources, log);
	if (!dialogue.load(resources, log) || !sentences.load(language) ||
			!voiceBaseTable(dialogue.data(), check.base)) {
		log.line("Voices: the dialogue data cannot be loaded");
		return;
	}
	const GameState state;
	uint pages[3] = {}, found[3] = {}; // groups 0-15, group 16 lists 4-5, its others
	for (uint group = 0; group < kVoiceGroups; ++group) {
		for (uint list = 0; list < Dialogue::kListsPerCharacter; ++list) {
			Dialogue::Entry entry;
			uint listPages = 0, listFound = 0;
			for (uint offset = dialogue.listOffset(group, list); offset && dialogue.entryAt(offset, entry); offset += 4) {
				VoiceTake take;
				take.wanted = (entry.flags & 0x10) != 0;
				take.action = entry.action();
				const Common::String text = sentences.text((uint16)((entry.sentence + 1) | SentenceBank::kPhraseFlag),
						dialogue.secondPhraseFile(offset), state, &take);
				uint count = 0;
				bool words = false;
				for (uint i = 0; i <= text.size(); ++i) {
					if (i == text.size() || (byte)text[i] == SentenceBank::kPageBreak) {
						count += words;
						words = false;
					} else {
						words = true;
					}
				}
				for (uint page = 0; page < count; ++page) {
					VoiceLine line;
					line.number = (uint16)(entry.sentence + 1);
					line.generic = group == kVoiceGenericGroup;
					const uint kind = group < kVoiceGenericGroup ? 0 : list == 4 || list == 5 ? 1 : 2;
					// A take chosen by a word (or drawn) has a letter of its own.
					const uint takes = (entry.flags & 0x10) ? 9 : 1;
					Common::String letters, folders;
					for (uint value = 0; value < takes; ++value) {
						line.take = (byte)(page | value);
						bool any = false;
						if (line.generic) {
							// The messages and answers of group 16 are said by their senders.
							for (byte speaker = 0; speaker <= kVoiceFremen; ++speaker) {
								if (!check.recorded(line, speaker))
									continue;
								any = true;
								const char letter = (char)('A' + speaker);
								if (!folders.contains(letter))
									folders += letter;
							}
						} else {
							any = check.recorded(line, (byte)group);
						}
						if (any)
							letters += line.take ? (char)('A' + line.take) : '-';
					}
					++pages[kind];
					++listPages;
					if (!letters.empty()) {
						++found[kind];
						++listFound;
					} else {
						VoiceLine shown = line;
						shown.take = (byte)page;
						shown.speaker = (byte)MIN<uint>(group, kVoiceFremen);
						Common::String name, other;
						voiceFileNames(shown, check.base, name, other);
						log.line(Common::String::format("Voices: no recording for group %u list %u sentence %u page %u (%s)",
								group, list, entry.sentence + 1, page, name.c_str()));
					}
					if (line.generic && !folders.empty())
						log.line(Common::String::format("Voices: group 16 list %u sentence %u page %u in folders %s",
								list, entry.sentence + 1, page, folders.c_str()));
					if (takes > 1)
						log.line(Common::String::format("Voices: group %u list %u sentence %u page %u takes %s",
								group, list, entry.sentence + 1, page, letters.c_str()));
				}
			}
			if (listPages)
				log.line(Common::String::format("Voices: group %u list %u: %u page(s), %u with a recording",
						group, list, listPages, listFound));
		}
	}
	static const char *const kKinds[] = { "groups 0-15", "group 16 lists 4-5", "group 16 other lists" };
	for (uint kind = 0; kind < 3; ++kind)
		log.line(Common::String::format("Voices: %s: %u page(s), %u with a recording, %u without", kKinds[kind],
				pages[kind], found[kind], pages[kind] - found[kind]));
	log.line(Common::String::format("Voices: %u file(s) read, %u unreadable", check.files, check.unreadable));
	check.checkMouths();
}

} // namespace Dune
