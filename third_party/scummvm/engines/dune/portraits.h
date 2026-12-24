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

/** The character sheets in the order of the DIALOGUE groups (group 16 has none). */
extern const char *const kCharacterSheets[];

/**
 * Developer key dune_test_sheets (scripts/check_portrait_sheets.py): walk
 * every character sheet, every animation set and every frame, and log the
 * images that are no sprite of the sheet.
 */
void checkPortraitSheets(OSystem *system, const Resource &resources, StartupLog &log);

} // namespace Dune

#endif // ENGINES_DUNE_PORTRAITS_H
