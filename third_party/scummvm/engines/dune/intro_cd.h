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

#ifndef ENGINES_DUNE_INTRO_CD_H
#define ENGINES_DUNE_INTRO_CD_H

class OSystem;

namespace Dune {

class Music;
class Resource;
class StartupLog;

/**
 * Whether this run shows the DOS CD's opening: dune_cd_opening says so, else
 * every run that is not scripted, a dump or a speedrun, and that does not
 * skip the intro (dune_intro_start, dune_skip_cd_story).
 */
bool playsCdOpening();

/**
 * The DOS CD's start (seg000:0000): the opening cut to its music (0580),
 * which repeats until a key or a click; then the credits (0309), the eight
 * narrated cards (021c) and the arrival at the palace. Escape goes to the
 * throne room at once, past the cards and the arrival.
 * @return false when the player asked to quit
 */
bool playCdOpening(OSystem *system, Resource &resources, StartupLog &log, Music &music, bool musicEnabled);

} // namespace Dune

#endif // ENGINES_DUNE_INTRO_CD_H
