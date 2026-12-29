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

#include "audio/audiostream.h"
#include "audio/decoders/voc.h"
#include "audio/decoders/raw.h"

#include "common/endian.h"
#include "common/memstream.h"
#include "common/system.h"

#include "dune/debug.h"
#include "dune/sound.h"

namespace Dune {

Sound::Sound(OSystem *system) : _system(system) {
}

Sound::~Sound() {
	stop();
}

bool Sound::playVOC(const Common::Array<byte> &data) {
	stop();
	if (data.empty() || Speech::sounding(_system))
		return false;

	// VocStream reads from the source stream while it is playing, so retain
	// the backing bytes for the lifetime of this Sound object.
	_vocData = data;
	Common::SeekableReadStream *source = new Common::MemoryReadStream(_vocData.data(), _vocData.size());
	Audio::SeekableAudioStream *stream = Audio::makeVOCStream(source, Audio::FLAG_UNSIGNED, DisposeAfterUse::YES);
	if (!stream)
		return false;

	_system->getMixer()->playStream(Audio::Mixer::kSFXSoundType, &_handle, stream);
	debugSetAudioStream("sfx:VOC playing");
	return true;
}

bool Sound::playLoopedVOC(const Common::Array<byte> &data, uint32 releaseMillis) {
	// SD1 switches sample rate after the repeat end; the ordinary VOC
	// decoder requires a single rate. Reproduce the Sound Blaster's held
	// unsigned samples on a uniform 40-microsecond output clock.
	stop();
	if (Speech::sounding(_system) || data.size() < 26 || memcmp(data.data(), "Creative Voice File\x1a", 20) != 0)
		return false;
	const uint outputRate = 25000;
	uint repeatStart = 0;
	bool inRepeat = false;
	uint pos = READ_LE_UINT16(data.data() + 20);
	while (pos < data.size() && data[pos] != 0) {
		if (data.size() - pos < 4)
			return false;
		const byte type = data[pos];
		const uint size = READ_LE_UINT24(data.data() + pos + 1);
		pos += 4;
		if (size > data.size() - pos)
			return false;
		const byte *block = data.data() + pos;
		if (type == 1) {
			if (size < 2 || block[1] != 0)
				return false;
			const uint period = 256 - block[0];
			const uint samples = ((size - 2) * period + 39) / 40;
			const uint start = _vocData.size();
			_vocData.resize(start + samples);
			for (uint i = 0; i < samples; ++i)
				_vocData[start + i] = block[2 + i * 40 / period];
		} else if (type == 6) {
			if (inRepeat || size != 2 || READ_LE_UINT16(block) != 0xffff)
				return false;
			repeatStart = _vocData.size();
			inRepeat = true;
		} else if (type == 7) {
			if (!inRepeat || size != 0 || _vocData.size() == repeatStart)
				return false;
			const uint period = _vocData.size() - repeatStart;
			while (_vocData.size() < releaseMillis * (outputRate / 1000)) {
				const uint end = _vocData.size();
				_vocData.resize(end + period);
				memcpy(_vocData.data() + end, _vocData.data() + repeatStart, period);
			}
			inRepeat = false;
		} else {
			return false;
		}
		pos += size;
	}
	if (_vocData.empty() || inRepeat)
		return false;
	Audio::AudioStream *stream = Audio::makeRawStream(_vocData.data(), _vocData.size(), outputRate,
			Audio::FLAG_UNSIGNED, DisposeAfterUse::NO);
	_system->getMixer()->playStream(Audio::Mixer::kSFXSoundType, &_handle, stream);
	return true;
}

void Sound::stop() {
	if (_system)
		_system->getMixer()->stopHandle(_handle);
	_vocData.clear();
	debugSetAudioStream("sfx:VOC stopped");
}

bool Sound::isPlaying() const {
	return _system && _system->getMixer()->isSoundHandleActive(_handle);
}

bool VoiceClip::parse(const Common::Array<byte> &file) {
	pcm.clear();
	lips.clear();
	rate = 0;
	if (file.size() < 26 || memcmp(file.data(), "Creative Voice File\x1a", 20) != 0)
		return false;
	uint pos = READ_LE_UINT16(file.data() + 20);
	while (pos + 4 <= file.size() && file[pos] != 0) {
		const byte type = file[pos];
		const uint size = MIN<uint>(READ_LE_UINT24(file.data() + pos + 1), file.size() - pos - 4);
		const byte *block = file.data() + pos + 4;
		pos += 4 + size;
		if (type == 5) {
			// Two bytes, then the codes of the mouth up to 0xff.
			for (uint i = 2; i < size && block[i] != 0xff; ++i)
				lips.push_back(block[i]);
		} else if (type == 1 || type == 2) {
			uint from = 0;
			if (type == 1) {
				// Time constant and codec; the voices are all 8-bit PCM.
				if (size < 2 || block[1] != 0)
					return false;
				rate = 1000000 / (256 - block[0]);
				from = 2;
			}
			const uint start = pcm.size();
			pcm.resize(start + size - from);
			if (size > from)
				memcpy(pcm.data() + start, block + from, size - from);
		}
	}
	return rate != 0 && !pcm.empty();
}

Speech::Speech(OSystem *system) : _system(system) {
}

Speech::~Speech() {
	stop();
}

bool Speech::ready() const {
	return _system && _system->getMixer()->isReady();
}

bool Speech::sounding(OSystem *system) {
	return system && system->getMixer()->hasActiveChannelOfType(Audio::Mixer::kSpeechSoundType);
}

bool Speech::speak(const VoiceClip &clip, const VoiceClip *then) {
	stop();
	if (!ready() || clip.pcm.empty() || !clip.rate)
		return false;
	_parts[0] = clip;
	// One stream, so the second follows without a gap; the game's have one rate.
	if (then && then->rate == clip.rate)
		_parts[1] = *then;
	Audio::QueuingAudioStream *stream = Audio::makeQueuingAudioStream(clip.rate, false);
	for (VoiceClip &part : _parts)
		if (!part.pcm.empty())
			stream->queueBuffer(part.pcm.data(), part.pcm.size(), DisposeAfterUse::NO, Audio::FLAG_UNSIGNED);
	stream->finish();
	_system->getMixer()->playStream(Audio::Mixer::kSpeechSoundType, &_handle, stream);
	debugSetAudioStream("speech: voice playing");
	return true;
}

void Speech::stop() {
	// The stream reads our buffers: it goes first.
	if (_system)
		_system->getMixer()->stopHandle(_handle);
	_parts[0] = VoiceClip();
	_parts[1] = VoiceClip();
}

bool Speech::speaking() const {
	return _system && !_parts[0].pcm.empty() && _system->getMixer()->isSoundHandleActive(_handle);
}

uint32 Speech::elapsed() const {
	return speaking() ? _system->getMixer()->getSoundElapsedTime(_handle) : 0;
}

bool Speech::mouthStep(uint &part, uint &step, uint32 tail) const {
	if (_parts[0].pcm.empty())
		return false;
	// speaking() may have ended: then the whole sound has been heard.
	const uint32 heard = speaking() ? elapsed() : length();
	uint64 sample = (uint64)(heard + tail) * _parts[0].rate / 1000;
	part = 0;
	if (!_parts[1].pcm.empty() && sample >= _parts[0].pcm.size()) {
		sample -= _parts[0].pcm.size();
		part = 1;
	}
	step = (uint)(sample / VoiceClip::kSamplesPerLipCode);
	return true;
}

int Speech::mouthCode() const {
	uint part, step;
	if (!speaking() || !mouthStep(part, step) || step >= _parts[part].lips.size())
		return -1;
	return _parts[part].lips[step];
}

} // namespace Dune
