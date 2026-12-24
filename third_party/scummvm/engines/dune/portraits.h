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

#ifndef ENGINES_DUNE_PORTRAITS_H
#define ENGINES_DUNE_PORTRAITS_H

#include "common/scummsys.h"

class OSystem;

namespace Dune {

class Resource;
class StartupLog;

/*
 * Which face a speaker has and which of its animation sets are played: the
 * DOS programs' rules (FINDINGS "Portraits"). The Amiga keeps what it drew
 * before and does not use the set rules.
 */

/** The animation set of a face and the first of its frames that is played. */
struct PortraitSet {
	uint set;
	uint first;
};

/**
 * ds:4327, CD ds:47d0 (floppy 9c1e-9c74, CD 9123-9178). 0 for a named face;
 * v for set v - 1: a smuggler by the first name of the village he is met in,
 * a Fremen or a chief by his troop's number. In the last phase (ds:2a 0xc8)
 * a chief has none.
 */
uint portraitVariant(uint person, byte placeName, uint troop, byte phase);

/** The character sheet of a speaker; @p troop is 0 for everybody but the Fremen. */
const char *portraitSheet(uint person, uint troop, byte phase);

/**
 * While the line is spoken (floppy a3e3-a418, CD 994f-9981): a face with a
 * variant plays its own set from frame 32 on; a named face one of the sets
 * 0-3 (@p pick), five on while the captain's hands are cuffed.
 */
PortraitSet portraitTalk(uint variant, uint pick, bool cuffed);

/**
 * While the speaker is silent (floppy a4e2-a505, CD 9a7b-9aa5): a face with a
 * variant keeps its own set (frames 0-31); a named face has set 4, five on
 * while cuffed, and Chani set 5 from phase 0xc8 on.
 */
uint portraitRest(uint person, uint variant, byte phase, bool cuffed);

/** The idle movement starts on a multiple of 8 below this (floppy a4e5/a4ee: masks 0x18, 0x38). */
inline uint portraitIdleStarts(uint variant) { return variant ? 4 : 8; }

/**
 * Developer key dune_test_sheets (scripts/check_portrait_sheets.py): walk
 * every character sheet, every animation set and every frame, and every face
 * the rules above can ask for, and log what is missing.
 */
void checkPortraitSheets(OSystem *system, const Resource &resources, StartupLog &log);

} // namespace Dune

#endif // ENGINES_DUNE_PORTRAITS_H
