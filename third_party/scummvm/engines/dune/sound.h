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

#ifndef ENGINES_DUNE_SOUND_H
#define ENGINES_DUNE_SOUND_H

#include "audio/mixer.h"

#include "common/array.h"
#include "common/scummsys.h"

class OSystem;

namespace Dune {

class Resource;
class StartupLog;

/** dune_test_voices (voice_test.cpp): name and load the recording of every page of DIALOGUE, and log the count. */
void checkVoiceFiles(Resource &resources, uint language, StartupLog &log);

/** Small owner for a Dune VOC stream and its mixer handle. */
class Sound {
public:
	 explicit Sound(OSystem *system);
	~Sound();

	/**
	 * Start a decoded Dune VOC resource as an effects stream. No sampled
	 * effect starts while a voice sounds (CD ab15).
	 */
	bool playVOC(const Common::Array<byte> &data);
	/** Play a mono Sound Blaster VOC and release its repeat block after the specified time. */
	bool playLoopedVOC(const Common::Array<byte> &data, uint32 releaseMillis);
	void stop();
	bool isPlaying() const;

private:
	OSystem *_system;
	Common::Array<byte> _vocData;
	Audio::SoundHandle _handle;
};

/**
 * A recording of the DOS CD (PA\PA001I.VOC ...): the 8-bit unsigned samples of
 * its blocks 1 and 2, and the lip codes of its block 5.
 */
struct VoiceClip {
	Common::Array<byte> pcm;
	Common::Array<byte> lips; ///< one code every kSamplesPerLipCode samples, without the ending 0xff
	uint rate = 0;

	enum { kSamplesPerLipCode = 882 };

	bool parse(const Common::Array<byte> &file);
	uint32 millis() const { return rate ? (uint32)((uint64)pcm.size() * 1000 / rate) : 0; }
};

/**
 * The CD's one speech channel, on ScummVM's speech volume. A recording is
 * kept here as long as it sounds. Starting one stops the one before.
 */
class Speech {
public:
	explicit Speech(OSystem *system);
	~Speech();

	/** Whether the mixer can sound anything. */
	bool ready() const;
	/** Stop what sounds and start @p clip, followed without a gap by @p then. */
	bool speak(const VoiceClip &clip, const VoiceClip *then = nullptr);
	void stop();
	/** Until the last sample has been played (or stop()). */
	bool speaking() const;
	/** The lip code of this moment by the mixer's time, -1 when nothing sounds or past the last code. */
	int mouthCode() const;
	/** The mouth stream of part @p part (0 the line, 1 what follows it); empty without one. */
	const Common::Array<byte> &lips(uint part) const { return _parts[part].lips; }
	/**
	 * The part at @p tail milliseconds after the mixer's time, and its step of
	 * 882 samples. The stream has its own length: with @p tail counted from
	 * the sound's end, the steps go on after it. False when nothing was spoken.
	 */
	bool mouthStep(uint &part, uint &step, uint32 tail = 0) const;
	/** Milliseconds heard of what speak() started. */
	uint32 elapsed() const;
	/** Its whole length in milliseconds. */
	uint32 length() const { return _parts[0].millis() + _parts[1].millis(); }

	/** Whether any voice sounds (sampled effects wait for it). */
	static bool sounding(OSystem *system);

private:
	OSystem *_system;
	VoiceClip _parts[2];
	Audio::SoundHandle _handle;
};

} // namespace Dune

#endif // ENGINES_DUNE_SOUND_H
