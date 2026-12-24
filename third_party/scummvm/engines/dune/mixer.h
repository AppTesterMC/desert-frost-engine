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

#ifndef DUNE_MIXER_H
#define DUNE_MIXER_H

#include "common/rect.h"
#include "common/scummsys.h"

#include "graphics/surface.h"

class OSystem;

namespace Dune {

class Resource;
class Sound;
struct GameState;

/**
 * The DOS CD's Mixer Panel (CD seg000:a3f0-a6a0): its picture (MIXR.HSQ at
 * ds:2886), where it takes a tap, and the settings it shows. What a tap
 * does to the game (the text language, the text mode, leaving the panel) is
 * GameScreen's.
 */
namespace Mixer {

/** The three volume sliders, left to right (records at ds:288e, 2896, 289e). */
enum Slider { kVoices, kMusic, kMusicDuringVoices, kSliderCount };

enum {
	kLanguages = 7,  ///< list rows 0-6 (ds:28cf gives the language of each)
	kModes = 3       ///< 0 Subtitles, 1 Balloons, 2 No Subtitles (list rows 10-12)
};

enum HitKind {
	kOutside,   ///< not on the panel: it closes
	kNothing,   ///< on the panel, on nothing
	kVoiceTest,
	kLanguage,  ///< value: the original's language index (ds:ceeb), dune_language - 1
	kMode,      ///< value: the mode (ds:28e7)
	kSlider     ///< value: the Slider
};

struct Hit {
	HitKind kind;
	uint value;
};

/** What a tap at this screen position hits, with room for a finger. */
Hit hitTest(int x, int y);

/** The level a slider takes when the finger is at this screen row: 255 down to 3, in steps of 4. */
byte sliderLevel(int y);

/** The setting a slider writes (dune_voice_level, dune_music_level, dune_music_voice_level). */
const char *sliderKey(Slider slider);
/** The slider's level, 0 to 255; 255, 230 and 140 until the player moves it. */
byte level(Slider slider);

/** Whether ScummVM's settings let a voice be heard at all. */
bool voicesCanSound();

/**
 * The developer key dune_cd_voice_mode's mode, 0 to 2; -1 when it is unset or
 * "player", which gives a scripted run the player's own settings and voices.
 */
int forcedMode();

/** Store the player's text mode in ScummVM's settings of this game. */
void storeMode(byte mode);

/** Draw the panel over the view, with the marks of @p language and @p mode. */
void draw(OSystem *system, Resource &resources, Graphics::Surface *view, uint language, byte mode);

/**
 * VOICE TEST (CD a553): PF\PF004, the indoor (I) or the outdoor (O) take.
 * The one place to change when the voices have their own channel.
 */
bool playVoiceTest(Resource &resources, Sound &sound, const GameState &state);

} // namespace Mixer

} // namespace Dune

#endif // DUNE_MIXER_H
