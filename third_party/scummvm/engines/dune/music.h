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

#ifndef ENGINES_DUNE_MUSIC_H
#define ENGINES_DUNE_MUSIC_H

#include "audio/mixer.h"
#include "common/array.h"
#include "common/mutex.h"
#include "common/scummsys.h"

namespace OPL {
class OPL;
}

namespace Dune {

/**
 * Player for Cryo's HERAD music (Remi Herbulot's AdLib sequencer), as stored
 * in the AdLib song files of Dune (ARRAKIS.HSQ, WORMINTR.HSQ, ...).
 *
 * A song has up to nine MIDI-like tracks, one per OPL2 voice, and a bank of
 * 40-byte instruments with velocity/aftertouch/slide "macros". The sequencer
 * runs at 200 Hz. The Amiga backend instead plays its native FLT4 modules
 * through the separate Paula sequencer (amiga_music.cpp).
 *
 * The HERAD playback logic follows AdPlug's HERAD player by
 * Stas'M (LGPL 2.1 or later), reduced to the version 1 / OPL2 subset that
 * Dune uses.
 */
class Music {
public:
	Music(bool amiga = false);
	~Music();

	/**
	 * Start a decoded HERAD song, or native FLT4 for the Amiga backend. With
	 * @p once the song repeats its loop as often as its header says (0x30)
	 * and stops at its end, as in the DOS CD's opening; else it starts over.
	 */
	bool play(const Common::Array<byte> &data, bool once = false);
	void stop();
	bool isPlaying() const { return _playing && !_ended; }

	/**
	 * Where the song stands (CD ds:dbce and ds:dbd0), as the opening's cues
	 * count it: measure * 16 + sixteenth, the first measure being 1. The
	 * sequencer's own count, so it holds with every driver, with the sound
	 * muted and while the engine is paused.
	 */
	uint cuePosition();
	/** Timer calls since play(): when they stand still, the driver is not running. */
	uint32 heartbeat();
	/** ScummVM's pause: hold the sequencer (a driver's timer may run on). */
	void setPaused(bool paused);
	/** Developer key (dune_opening_speed): the sequencer runs @p times as fast. */
	void setSpeedUp(uint times);
	/** The file of the DOS CD's song @p number (ds:dbcb, 1-based), or null. */
	static const char *cdSongName(uint number);

	/**
	 * The DOS CD's music level (the driver's 0 to 255) at rest and while a
	 * voice sounds (CD ade0 / aded, DNADL 224). The driver takes away
	 * ((255 - level) >> 2)^2 / 63 steps of 0.75 dB from every operator, one
	 * step every 2 ticks on the way down and every 8 on the way up. 255, 255
	 * (the start) leaves the song as it is.
	 */
	static void setLevels(byte rest, byte voice);
	/** The steps of 0.75 dB of a driver level. */
	static int attenuation(byte level) { return ((255 - level) >> 2) * ((255 - level) >> 2) / 63; }

private:
	enum {
		kVoices = 9,
		kInstrumentSize = 40,
		kBendCenter = 0x40,
		kMeasureTicks = 96
	};

	enum NoteState {
		kNoteOff,
		kNoteOn,
		kNoteUpdate
	};

	struct Track {
		uint32 start, size; // Event data within _data
		uint32 position;
		uint32 counter;
		uint32 ticks;
	};

	struct Channel {
		byte program;
		byte note;
		bool keyOn;
		byte bend;
		byte slideDuration;
	};

	void onTimer();
	/** One 200 Hz step of the sequencer (_mutex held). */
	void tick();
	void rewind();
	void processEvents();
	void executeCommand(uint t);
	uint32 readTicks(Track &track);

	const byte *instrument(uint index) const { return _data.data() + _instrumentOffset + index * kInstrumentSize; }
	void noteOn(uint c, byte note, byte velocity);
	void noteOff(uint c, byte note);
	void aftertouch(uint c, byte value);
	void playNote(uint c, byte note, NoteState state);
	void changeProgram(uint c, uint index);
	void macroOutput(uint c, bool carrier, int8 sensitivity, byte level);
	void macroFeedback(uint c, int8 sensitivity, byte level);
	void macroSlide(uint c);
	/** An operator's level register: kept, and written less the duck's steps. */
	void writeLevel(byte reg, byte value);
	void rampLevel();

	const bool _amiga;
	Audio::SoundHandle _amigaHandle;
	OPL::OPL *_opl;
	Common::Mutex _mutex;
	bool _playing;

	Common::Array<byte> _data;
	uint32 _instrumentOffset;
	uint _instrumentCount;
	uint16 _loopStart, _loopEnd, _speed;
	int32 _time;
	uint32 _tickPosition, _totalTicks, _loopPosition;
	bool _songEnd;
	bool _once, _ended, _paused;
	uint _loopCount, _loopTimes;
	uint32 _beats;
	uint _speedUp;

	Common::Array<Track> _tracks;
	Common::Array<Track> _loopTracks;
	Channel _channels[kVoices];

	enum { kLevelRegisters = 0x16 };
	byte _levels[kLevelRegisters]; ///< 0x40 + slot as the song set it
	int _attenuation;
	uint _rampTicks;
	static int s_restAttenuation, s_voiceAttenuation;
};

} // namespace Dune

#endif // ENGINES_DUNE_MUSIC_H
