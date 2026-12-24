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
 * The DOS CD's voices in the talks and in the troop popup, and the three
 * ways it shows the words (ds:28E7). The file names are voices.cpp's, the
 * channel is Speech (sound.cpp).
 */

#include "common/config-manager.h"
#include "common/system.h"

#include "dune/debug.h"
#include "dune/resource.h"
#include "dune/scene.h"
#include "dune/text.h"

namespace Dune {

static bool voiceFlag(const char *key) {
	return ConfMan.hasKey(key) && ConfMan.getBool(key);
}

/** A run that the checks drive: without dune_cd_voice_mode it sounds and looks as before the voices. */
static bool isScriptedRun() {
	if (ConfMan.hasKey("dune_input") || ConfMan.hasKey("dune_speedrun"))
		return true;
	const Common::ConfigManager::Domain *domains[] = {
		ConfMan.getActiveDomain(),
		ConfMan.getDomain(Common::ConfigManager::kTransientDomain),
		ConfMan.getDomain(Common::ConfigManager::kApplicationDomain)
	};
	for (const Common::ConfigManager::Domain *domain : domains) {
		if (!domain)
			continue;
		for (Common::ConfigManager::Domain::const_iterator i = domain->begin(); i != domain->end(); ++i)
			if (i->_key.hasPrefixIgnoreCase("dune_test_"))
				return true;
	}
	return false;
}

bool GameScreen::voicesOn() const {
	if (!_resources.dosCd() || !_speech.ready())
		return false;
	if (voiceFlag("mute") || voiceFlag("speech_mute") || voiceFlag("dune_no_sound"))
		return false;
	return ConfMan.hasKey("dune_cd_voice_mode") || !isScriptedRun();
}

byte GameScreen::defaultVoiceMode() const {
	if (ConfMan.hasKey("dune_cd_voice_mode"))
		return (byte)CLIP<int>(ConfMan.getInt("dune_cd_voice_mode"), 0, 2);
	if (!_resources.dosCd() || isScriptedRun())
		return 0;
	const byte balloons = voiceFlag("dune_speech_balloons") ? 1 : 0;
	if (!voicesOn())
		return balloons; // never no text without a voice
	// The player's own choice of ScummVM's "subtitles"; a registered default is none.
	if (ConfMan.hasKey("subtitles"))
		return ConfMan.getBool("subtitles") ? balloons : 2;
	// cfa0: the original starts without text in its two English languages.
	const int language = ConfMan.hasKey("dune_language") ? ConfMan.getInt("dune_language") : 1;
	return language == 1 || language == 4 ? 2 : balloons;
}

void GameScreen::logVoiceSettings() const {
	if (_resources.dosCd())
		_log.line(Common::String::format("Voice: voices %s, text mode %u", voicesOn() ? "on" : "off", defaultVoiceMode()));
}

void GameScreen::settingsChanged() {
	// The line on screen keeps its form; the map keeps its balloons (5a1a).
	if (_mode != kMap && _mode != kTroop)
		_voiceMode = defaultVoiceMode();
}

GameScreen::LineForm GameScreen::lineForm() const {
	// 8d62: mode 1 is the balloon for every line, a dream's too.
	if (_world.floppy() || (!_visionDream && _cabinView) || _voiceMode == 1)
		return kFormBalloon;
	if (!_world.dos() || _voiceMode != 2)
		return kFormStrip;
	// No text (88da), but ds:46D9: a game that is over shows its words.
	const bool over = _ending || _pendingEnding;
	// a0f1: the lines marked so (the Fremen's figures) keep their balloon.
	if (!_visionDream && _mode == kTalk && _talkKind != kTalkComm && _conversation && _conversation->lineForcesBalloon())
		return kFormBalloon;
	// A line without a recording shows its words at the foot.
	if (!_lineHasVoice)
		return over ? kFormBalloon : kFormStrip;
	return over ? kFormBalloon : kFormNone;
}

bool GameScreen::voiceBase() {
	if (!_voiceBaseState)
		_voiceBaseState = loadDialogue() && voiceBaseTable(_dialogue->data(), _voiceBaseTable) ? 1 : -1;
	return _voiceBaseState > 0;
}

bool GameScreen::voiceOutsideNow() const {
	// The desert has no place byte of its own here (ds:6 stays 0x80 on the walk).
	// A vision's line is spoken once ds:EA is 0xff again (2b1a).
	// A dream keeps the message's id in ds:EA until its wait ends (2bf7, 2c7a);
	// a message in person has 0xff there when its line is said (2b1a).
	const byte vision = _visionDream || _talkKind != kTalkVision ? _state.b(0xea) : 0xff;
	return _desert || voiceOutside(vision, _state.b(6), _state.b(4));
}

VoiceLine GameScreen::conversationVoice(byte speaker) const {
	VoiceLine line;
	line.speaker = speaker;
	line.number = _conversation->voiceNumber();
	line.take = _conversation->voiceTake();
	line.generic = _conversation->voiceGeneric();
	line.outside = voiceOutsideNow();
	return line;
}

bool GameScreen::loadVoice(const VoiceLine &line, VoiceClip &clip, Common::String &name, byte *face) {
	if (!voiceBase())
		return false;
	Common::String other;
	voiceFileNames(line, _voiceBaseTable, name, other, face);
	Common::Array<byte> data;
	if (!_resources.load(name, data)) {
		if (!_resources.load(other, data)) {
			_log.line(Common::String::format("Voice: no recording %s", name.c_str()));
			return false;
		}
		name = other;
	}
	if (!clip.parse(data)) {
		_log.line(Common::String::format("Voice: %s cannot be read", name.c_str()));
		return false;
	}
	return true;
}

bool GameScreen::speak(const VoiceClip &clip, const Common::String &name, const VoiceClip *then,
		const Common::String &thenName) {
	stopVoice("another voice");
	if (!_speech.speak(clip, then))
		return false;
	_voiceActive = true;
	_voiceOwner = _mode;
	_voiceRan = 0;
	_voiceSeen = _system->getMillis();
	_voiceFirstMillis = clip.millis();
	_log.line(Common::String::format("Voice: %s, %u ms%s%s", name.c_str(), clip.millis(),
			then ? ", then " : "", then ? thenName.c_str() : ""));
	return true;
}

void GameScreen::stopVoice(const char *why) {
	_voicePrepared = false;
	if (_voiceActive && _speech.speaking())
		_log.line(Common::String::format("Voice: stopped (%s) at %u of %u ms", why, _speech.elapsed(), _speech.length()));
	_speech.stop();
	_voiceActive = false;
	_speechRow = false; // the next draw of the menu reads as before
}

void GameScreen::updateVoice() {
	if (!_voiceActive)
		return;
	const uint32 now = _system->getMillis();
	_voiceRan += MIN<uint32>(now - _voiceSeen, 100); // time seen running, not time asleep
	_voiceSeen = now;
	if (_mode != _voiceOwner) {
		stopVoice("screen left");
		return;
	}
	// A mixer that never finishes must not hold the game.
	if (_speech.speaking() && _voiceRan < _speech.length() + 10000)
		return;
	_log.line("Voice: over");
	_speech.stop();
	_voiceActive = false;
	if (_speechRow) {
		_speechRow = false;
		redrawTalkRows();
	}
}

void GameScreen::waitForVoice(uint32 minimum, bool interruptible) {
	const uint32 start = _system->getMillis();
	while (!_quitRequested) {
		updateVoice();
		if (!_voiceActive && _system->getMillis() - start >= minimum)
			break;
		if (waitPumping(10, interruptible))
			break;
		_system->updateScreen();
	}
}

bool GameScreen::talkLineVoiced() const {
	// a0aa-a0d3: not on the map or globe, a speaker below 16, ds:EA not
	// positive; a message delivered in person is spoken by its own routine
	// once ds:EA is 0xff (2b1a, 9ef1). A dream is spoken by 9ef1 after its
	// picture (2c4a), whatever ds:EA holds. The flight and the receiver have
	// voices of their own to come.
	// A COMM message's line (96f1, normal numbering) is spoken like any other.
	return voicesOn() && _mode == kTalk && !_cabinView &&
			(_visionDream || _talkKind == kTalkVision || (int8)_state.b(0xea) <= 0) && _conversation;
}

void GameScreen::prepareLineVoice() {
	stopVoice("next line");
	_lineHasVoice = false;
	_lastVoiceValid = false;
	_placeNumber = 0;
	if (!talkLineVoiced())
		return;
	const byte speaker = (byte)MIN<uint>(_talkWho, World::kFremenChief);
	const VoiceLine line = conversationVoice(speaker);
	_lastVoice = line;
	_lastVoiceValid = true;
	// a28e: a Fremen's line with event 13 has the place's name said after it.
	// The event runs with the line's last page.
	if (_conversation->lineAction() == 13 && speaker >= World::kFremen && _linePlace >= 0 &&
			!_conversation->hasMorePages()) {
		const Location l = _world.location((uint)_linePlace);
		_placeNumber = voicePlaceNumber(l.firstName, l.lastName);
	}
	if (!loadVoice(line, _nextClip, _nextName))
		return;
	_lineHasVoice = _voicePrepared = true;
	_nextPlaceClip = VoiceClip();
	_nextPlaceName.clear();
	if (_placeNumber) {
		VoiceLine place = line;
		place.number = (uint16)_placeNumber;
		place.generic = false;
		place.intro = true; // the number is the file's own
		place.speaker = World::kFremen;
		place.take = _conversation->voiceTakeValue();
		if (!loadVoice(place, _nextPlaceClip, _nextPlaceName))
			_nextPlaceClip = VoiceClip();
	}
}

void GameScreen::prepareTroopVoice() {
	stopVoice("next line");
	if (!voicesOn() || (int8)_state.b(0xea) > 0 || !_conversation)
		return;
	if (loadVoice(conversationVoice(World::kFremenChief), _nextClip, _nextName)) {
		_nextPlaceClip = VoiceClip();
		_voicePrepared = true;
	}
}

void GameScreen::preparePromptVoice(uint commandId) {
	// 80df: the line number is the command's id + 0x10a, in the Fremen folder.
	stopVoice("next line");
	if (!voicesOn())
		return;
	VoiceLine line;
	line.speaker = World::kFremen;
	line.number = (uint16)voicePromptNumber(commandId);
	line.intro = true;
	line.outside = voiceOutsideNow();
	if (loadVoice(line, _nextClip, _nextName)) {
		_nextPlaceClip = VoiceClip();
		_voicePrepared = true;
	}
}

void GameScreen::repeatLineVoice() {
	// 9ed5: the same file and take again; I or O as it is now. A place name
	// not yet reached is still to come.
	const bool nameWaits = _placeNumber && _voiceActive && _speech.elapsed() < _voiceFirstMillis;
	stopVoice("WHAT ?");
	_lineHasVoice = false;
	if (!_lastVoiceValid || !talkLineVoiced())
		return;
	_lastVoice.outside = voiceOutsideNow();
	if (!loadVoice(_lastVoice, _nextClip, _nextName))
		return;
	_lineHasVoice = _voicePrepared = true;
	if (!nameWaits)
		_nextPlaceClip = VoiceClip();
}

void GameScreen::startPreparedVoice() {
	// A dream's picture is still coming (presentVision starts its voice after it).
	if (!_voicePrepared || _deferDreamPresentation)
		return;
	_voicePrepared = false;
	const bool place = !_nextPlaceClip.pcm.empty();
	// speak() stops nothing here: the line before was stopped when this one was prepared.
	if (!speak(_nextClip, _nextName, place ? &_nextPlaceClip : nullptr, _nextPlaceName))
		return;
	if (_mode == kTalk) {
		_speechRow = true;
		showSpeechRow();
	}
}

/** The portrait that says each game-over request 0-7 (CD ds:225d), -1 for none. */
static int endingPortrait(byte request) {
	static const int kPortraits[8] = { -1, -1, 12, 5, 10, -1, 9, 11 };
	return request < 8 ? kPortraits[request] : -1;
}

void GameScreen::startEndingVoice() {
	// 0e1f (9efd with bx = -1): the file is P<portrait>FFF<I or O><take>, its
	// number 0xfff is not a sentence. Each call takes the other take: none,
	// then B, for the whole run (a6d1 changes itself).
	const int portrait = endingPortrait(_endingCode);
	if (portrait < 0 || !voicesOn() || _world.floppy())
		return;
	stopVoice("WHAT ?");
	VoiceLine line;
	line.speaker = (byte)portrait;
	line.number = 0xfff;
	line.intro = true;
	line.take = _endingVoiceTake ? 1 : 0;
	_endingVoiceTake = !_endingVoiceTake;
	line.outside = voiceOutsideNow();
	VoiceClip clip;
	Common::String name;
	if (loadVoice(line, clip, name))
		speak(clip, name);
}

void GameScreen::speakEndingCaption() {
	// 9ed5: " WHAT ? " says the caption again, with the other take (ds:47c4 is
	// still -1, so the same routine runs as at the first showing).
	if (!_ending)
		return;
	startEndingVoice();
}

void GameScreen::narrate(uint number) {
	// ab45 (CD only, the sound device found): the narrator's PZ<number>I, the
	// folder Z, always the indoor letter, no lip stream and no other letter.
	if (!voicesOn())
		return;
	VoiceLine line;
	line.speaker = (byte)kVoiceNarrator;
	line.number = (uint16)number;
	line.intro = true;
	VoiceClip clip;
	Common::String name;
	if (loadVoice(line, clip, name))
		speak(clip, name);
}

void GameScreen::waitForNarrator() {
	// aba9: the narrator's file is read to its end, or 1000 ticks (4993 ms)
	// pass; the file itself is not cut off here (the next voice cuts it).
	const uint32 start = _system->getMillis();
	while (!_quitRequested) {
		updateVoice();
		if (!_voiceActive || _system->getMillis() - start >= 4993)
			break;
		if (waitPumping(10, false))
			break;
		_system->updateScreen();
	}
}

void GameScreen::applySpeechRow() {
	// d617: the talk menu's first row (ds:1f7e) has command 0x90 while a
	// voice runs. The row does the same, and the menu does not fold for it:
	// _rowCommands keeps the row as it was.
	if (!_speechRow || _rowActions[0] != kRowTalkMore)
		return;
	const uint16 speaking = _panel.findCommand(">>>>", true);
	if (speaking == 0xffff)
		return;
	uint16 rows[Panel::kCommandRows];
	for (uint i = 0; i < Panel::kCommandRows; ++i)
		rows[i] = i ? _rowCommands[i] : speaking;
	_panel.setCommandRows(rows, Panel::kCommandRows);
}

void GameScreen::showSpeechRow() {
	applySpeechRow();
	if (!_speechRow)
		return;
	_panel.draw(_surface, _talkExits, highlightedTalkRow(), -1, day());
	debugOverlay(*_surface.surfacePtr());
	_system->copyRectToScreen(_surface.getBasePtr(0, 152), _surface.pitch, 0, 152, 320, 48);
	_system->updateScreen();
}

void GameScreen::redrawTalkRows() {
	if (_mode != kTalk)
		return;
	setTalkRows();
	_panel.draw(_surface, _talkExits, highlightedTalkRow(), -1, day());
	debugOverlay(*_surface.surfacePtr());
	_system->copyRectToScreen(_surface.getBasePtr(0, 152), _surface.pitch, 0, 152, 320, 48);
	_system->updateScreen();
}

} // namespace Dune
