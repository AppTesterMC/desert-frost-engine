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
 * The DOS CD's voices in the talks and in the troop popup, the three ways it
 * shows the words (ds:28E7) and the mouths that move with the voices. The
 * file names are voices.cpp's, the channel is Speech (sound.cpp), the face's
 * picture VoiceFace (mouth.cpp).
 */

#include "common/config-manager.h"
#include "common/system.h"

#include "dune/debug.h"
#include "dune/harness.h"
#include "dune/resource.h"
#include "dune/scene.h"
#include "dune/sprite.h"
#include "dune/text.h"

namespace Dune {

static bool voiceFlag(const char *key) {
	return ConfMan.hasKey(key) && ConfMan.getBool(key);
}

/**
 * A run that the checks drive: without dune_cd_voice_mode it sounds and looks
 * as before the voices. With "player" there it takes the player's settings.
 */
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
	if (!_resources.dosCd() || !_speech.ready() || !Mixer::voicesCanSound())
		return false;
	return ConfMan.hasKey("dune_cd_voice_mode") || !isScriptedRun();
}

byte GameScreen::defaultVoiceMode() const {
	// One rule for the talks, the dreams and the Mixer Panel's marks.
	const int forced = Mixer::forcedMode();
	if (forced >= 0)
		return (byte)forced;
	if (!_resources.dosCd() || (isScriptedRun() && !ConfMan.hasKey("dune_cd_voice_mode")))
		return 0;
	const byte balloons = voiceFlag("dune_speech_balloons") ? 1 : 0;
	if (!voicesOn())
		return balloons; // never no text without a voice
	// The player's own choice of ScummVM's "subtitles"; a registered default is none.
	if (ConfMan.hasKey("subtitles"))
		return ConfMan.getBool("subtitles") ? balloons : 2;
	// The balloons box of the game's options, ticked, is a choice too.
	if (balloons)
		return 1;
	// cfa0: the original starts without text in its two English languages.
	const int language = ConfMan.hasKey("dune_language") ? ConfMan.getInt("dune_language") : 1;
	return language == 1 || language == 4 ? 2 : 0;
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
	if (_voiceActive) // else the face the line is drawn with keeps its mouth
		stopVoice("another voice");
	if (!_speech.speak(clip, then))
		return false;
	_voiceActive = true;
	_voiceOwner = _mode;
	_voiceRan = 0;
	_mouthTailAt = 0;
	_voiceSeen = _system->getMillis();
	_voiceFirstMillis = clip.millis();
	_log.line(Common::String::format("Voice: %s, %u ms%s%s", name.c_str(), clip.millis(),
			then ? ", then " : "", then ? thenName.c_str() : ""));
	return true;
}

void GameScreen::stopVoice(const char *why) {
	_voicePrepared = false;
	_faceStart = false;
	_mouthLive = false; // the last mouth stays (a7a5)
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
	const bool sounding = _speech.speaking() && _voiceRan < _speech.length() + 10000;
	if (!sounding && !_mouthTailAt)
		_mouthTailAt = MAX<uint32>(_voiceRan, 1);
	stepMouth();
	// The mouth's stream has its own length: where it is the longer one the
	// voice is not over before its end (a7c2 runs by the timer).
	if (sounding || (_mouthLive && mouthRunning()))
		return;
	_log.line("Voice: over");
	_speech.stop();
	_voiceActive = false;
	_mouthLive = false;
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
	// picture (2c4a), whatever ds:EA holds. The receiver's announcer goes
	// through narrate(). The cabin's lines in flight go through the same routine.
	// A COMM message's line (96f1, normal numbering) is spoken like any other.
	return voicesOn() && _mode == kTalk &&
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
	if (!loadVoice(line, _nextClip, _nextName, &_nextFace))
		return;
	_lineHasVoice = _voicePrepared = _faceStart = true;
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

void GameScreen::prepareCabinVoice(uint speaker) {
	// flyoverLine() kept the line's number and take; the speaker is aboard.
	_lineHasVoice = false;
	_lastVoiceValid = false;
	_placeNumber = 0;
	if (!talkLineVoiced())
		return;
	_lastVoice = _cabinVoice;
	_lastVoice.speaker = (byte)MIN<uint>(speaker, World::kFremenChief);
	_lastVoice.outside = voiceOutsideNow();
	_lastVoiceValid = true;
	if (!loadVoice(_lastVoice, _nextClip, _nextName, &_nextFace))
		return;
	_nextPlaceClip = VoiceClip();
	_lineHasVoice = _voicePrepared = _faceStart = true;
}

void GameScreen::prepareTroopVoice() {
	stopVoice("next line");
	if (!voicesOn() || (int8)_state.b(0xea) > 0 || !_conversation)
		return;
	_popupVoiced = false; // the popup's head is drawn anew
	if (loadVoice(conversationVoice(World::kFremenChief), _nextClip, _nextName, &_nextFace)) {
		_nextPlaceClip = VoiceClip();
		_voicePrepared = _faceStart = true;
	}
}

void GameScreen::preparePromptVoice(uint commandId) {
	// 80df: the line number is the command's id + 0x10a, in the Fremen folder.
	stopVoice("next line");
	_popupVoiced = false;
	if (!voicesOn())
		return;
	VoiceLine line;
	line.speaker = World::kFremen;
	line.number = (uint16)voicePromptNumber(commandId);
	line.intro = true;
	line.outside = voiceOutsideNow();
	if (loadVoice(line, _nextClip, _nextName, &_nextFace)) {
		_nextPlaceClip = VoiceClip();
		_voicePrepared = _faceStart = true;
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
	if (!loadVoice(_lastVoice, _nextClip, _nextName, &_nextFace))
		return;
	_lineHasVoice = _voicePrepared = _faceStart = true;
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
		if (_faceStart) { // no draw of the talk has set the face up
			beginVoiceFace();
			drawTalk();
		}
	} else if (_mode == kTroop && _troopFromMap && _faceStart) {
		beginPopupMouth();
	}
	_faceStart = false;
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
	stopVoice("game over");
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
	stopVoice("WHAT ?");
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
	setPanelRows(rows);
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

/*
 * The mouths (FINDINGS "The CD's mouths"): the code of the moment comes from
 * the recording's block 5, its picture is a frame of the last animation set of
 * the speaker's sheet (9de3).
 */

void GameScreen::forgetVoiceFace() {
	_faceVoiced = _faceStart = false;
	_mouthLive = false;
	_mouthFace = nullptr;
	_voiceFace.clear();
	_faceSheet = nullptr;
	delete _captainFace;
	_captainFace = nullptr;
}

void GameScreen::beginVoiceFace() {
	_faceStart = false;
	if (!_talkSheet)
		return;
	// A dream is spoken with a still face: ds:EA holds the message's id
	// through 9ef1 (2bf7 to 2c7a), and then 9908 starts no animation (9936)
	// and 9de3 draws no mouth (9e39).
	if (_visionDream) {
		_faceVoiced = false;
		_talkAnimating = false;
		return;
	}
	Sprite *sheet = _talkSheet;
	uint person = _talkWho, variant = _talkVariant, restSet = talkRestSet();
	uint troop = _visionDream && _dreamTroop ? _dreamTroop : _world.troopForPerson(person);
	const byte phase = _state.b(GameState::kPhase);
	if (_nextFace == kVoiceCaptain && person != World::kCaptain) {
		// a71f: the Fremen's lines 0x2c and 0x2d are the captain's who holds them.
		if (!_captainFace) {
			Common::Array<byte> data;
			if (_resources.load("HARK.HSQ", data))
				_captainFace = new Sprite(_system, data);
		}
		if (_captainFace) {
			sheet = _captainFace;
			person = World::kCaptain;
			variant = troop = 0;
			restSet = portraitRest(person, 0, phase, _world.captainOverpowered());
		}
	}
	const bool held = _faceVoiced && _voiceFace.holds(sheet) && _faceVariant == variant && _faceRestSet == restSet;
	_faceVoiced = true;
	_faceSheet = sheet;
	_facePerson = person;
	_faceVariant = variant;
	_faceRestSet = restSet;
	_talkAnimating = false;
	_talkFace.rest(restSet, portraitIdleStarts(variant));
	_talkStart = _system->getMillis();
	const uint frames = sheet->animationFrameCount(restSet);
	// 9f24-9f2c: an idle movement starts at once. Not in harness and dump
	// runs, whose pictures must not depend on chance.
	if (!isDuneHarnessRun() && !isDumpRun()) {
		_talkFace.move(_idleRandom);
		_talkFace.step(_idleRandom, frames);
	}

	const uint portrait = portraitIndex(person, troop, phase);
	Common::Rect mouth;
	Common::Point origin;
	if (!_world.mouthRect(portrait, mouth) || !sheet->animationOrigin(origin))
		mouth = Common::Rect();
	_faceMouthTop = mouth.isEmpty() ? 200 : mouth.top; // 9c94: not moved by the origin
	mouth.translate(origin.x, origin.y);
	Common::Rect dirty;
	if (!held)
		_voiceFace.compose(*sheet, restSet, _talkFace.frame);
	else
		_voiceFace.redraw(*sheet, restSet, _talkFace.frame, person == 9 || person == World::kCaptain ? 200 : _faceMouthTop,
				dirty);
	beginMouth(_voiceFace, *sheet, portrait, variant, mouth);
	// Developer key (scripts/check_cd_mouths.py): one idle picture, this frame
	// of the rest set, after the mouth has been drawn, as while the voice sounds.
	if (ConfMan.hasKey("dune_test_face_idle")) {
		const uint frame = (uint)MAX(0, ConfMan.getInt("dune_test_face_idle"));
		const int bottom = person == 9 || person == World::kCaptain ? 200 : _faceMouthTop;
		if (_voiceFace.redraw(*sheet, restSet, frame, bottom, dirty))
			_log.line(Common::String::format("Mouth: idle frame %u of set %u drawn in %d,%d,%d,%d", frame, restSet,
					dirty.left, dirty.top, dirty.right, dirty.bottom));
		else
			_log.line(Common::String::format("Mouth: idle frame %u of set %u draws nothing above row %d", frame, restSet,
					bottom));
	}
}

void GameScreen::beginPopupMouth() {
	_faceStart = false;
	// The popup's mouth goes on the head the popup shows (9e75 reads ds:47c4,
	// which 7a6a set to the captain's for a prisoner).
	const bool captain = _nextFace == kVoiceCaptain || popupShowsPrisoner();
	const uint head = captain ? 3 : World::fremenHead(_troopId);
	static const char *const kHeads[4] = { "FRM1.HSQ", "FRM2.HSQ", "FRM3.HSQ", "HARK.HSQ" };
	Common::Array<byte> data;
	if (!_resources.load(kHeads[head], data))
		return;
	_mouthFace = nullptr;
	delete _popupSheet;
	_popupSheet = new Sprite(_system, data);
	_popupFace.clear();
	_popupVoiced = true;
	_popupTroop = _troopId;
	_popupHead = head;
	// 9e75: in the popup the whole head box is the clip, and the captain has no variant.
	beginMouth(_popupFace, *_popupSheet, captain ? World::kCaptain : World::kFremen + head,
			captain ? 0 : World::fremenExpression(_troopId) + 1, Common::Rect(320, 200));
	drawTroopHead(_popupBox);
	_system->copyRectToScreen(_surface.getBasePtr(_popupBox.left, _popupBox.top), _surface.pitch, _popupBox.left,
			_popupBox.top, _popupBox.width(), _popupBox.height());
	_system->updateScreen();
}

void GameScreen::beginMouth(VoiceFace &face, Sprite &sheet, uint portrait, uint variant, const Common::Rect &clip) {
	_mouthFace = &face;
	_mouthSheet = &sheet;
	_mouthPortrait = portrait;
	_mouthVariant = variant;
	_mouthClip = clip;
	_mouthPart = 0;
	_mouthCode = -1; // a740
	const Common::Array<byte> *const parts[2] = { &_nextClip.lips, &_nextPlaceClip.lips };
	const uint total = parts[0]->size() + parts[1]->size();
	_log.line(Common::String::format("Mouth: portrait %u, variant %u, %u code(s)", portrait, variant, total));
	// Capture runs take no pictures by the clock: the face is as the voice
	// leaves it, or (developer key) as after one step of the stream.
	const bool step = ConfMan.hasKey("dune_test_mouth_step");
	const bool atOnce = step || capturesAtOnce();
	_mouthLive = !atOnce && !parts[0]->empty();
	if (!atOnce) {
		if (!parts[0]->empty())
			drawMouth((*parts[0])[0], 0);
		return;
	}
	if (!total)
		return;
	const uint last = step ? MIN<uint>((uint)MAX(0, ConfMan.getInt("dune_test_mouth_step")), total - 1) : total - 1;
	for (uint s = 0; s <= last; ++s) {
		const uint part = s < parts[0]->size() ? 0 : 1;
		const uint at = part ? s - parts[0]->size() : s;
		const uint code = (*parts[part])[at];
		if (at && (int)code == _mouthCode)
			continue;
		_mouthCode = code;
		face.mouth(sheet, mouthFrame(portrait, variant, code), clip);
	}
	_log.line(Common::String::format("Mouth: shown as after step %u of %u (code %d)", last, total, _mouthCode));
}

void GameScreen::drawMouth(uint code, uint step) {
	_mouthCode = (int)code;
	// A talk can be left with its sheet while the voice still sounds.
	if (!_mouthFace || !_mouthSheet ||
			(_mouthSheet != _talkSheet && _mouthSheet != _captainFace && _mouthSheet != _popupSheet))
		return;
	const uint frame = mouthFrame(_mouthPortrait, _mouthVariant, code);
	const bool drawn = !_mouthClip.isEmpty() && _mouthFace->mouth(*_mouthSheet, frame, _mouthClip);
	if (isDuneHarnessRun())
		_log.line(Common::String::format("Mouth: code %u, frame %u, step %u%s", code, frame, step, drawn ? "" : " (none)"));
}

void GameScreen::stepMouth() {
	if (!_mouthLive || !_mouthFace)
		return;
	uint part, step;
	if (!_speech.mouthStep(part, step, _mouthTailAt ? _voiceRan - _mouthTailAt : 0))
		return;
	const Common::Array<byte> &lips = _speech.lips(part);
	if (step >= lips.size()) {
		if (part == 1 || _speech.lips(1).empty()) {
			// 0xff: the task goes, the last mouth stays.
			_mouthLive = false;
			_log.line(Common::String::format("Mouth: over at code %d", _mouthCode));
		}
		return;
	}
	if (part != _mouthPart) {
		_mouthPart = part;
		_mouthCode = -1;
	}
	// Late steps are skipped: only the newest is drawn, and only a change.
	if (lips[step] == _mouthCode)
		return;
	drawMouth(lips[step], step);
	if (_mouthFace == &_voiceFace) {
		showFace(_mouthClip);
	} else if (_mode == kTroop && _troopFromMap && _popupVoiced && _popupTroop == _troopId) {
		drawTroopHead(_popupBox);
		_system->copyRectToScreen(_surface.getBasePtr(_popupBox.left, _popupBox.top), _surface.pitch, _popupBox.left,
				_popupBox.top, _popupBox.width(), _popupBox.height());
		_system->updateScreen();
	}
}

bool GameScreen::mouthRunning() const {
	if (!_voiceActive)
		return false;
	uint part, step;
	if (!_speech.mouthStep(part, step, _mouthTailAt ? _voiceRan - _mouthTailAt : 0))
		return false;
	const Common::Array<byte> &lips = _speech.lips(part);
	if (lips.empty())
		return _speech.speaking(); // a7ce: no stream, the sound's end
	return step < lips.size() || (part == 0 && !_speech.lips(1).empty());
}

void GameScreen::showFace(Common::Rect area) {
	area.clip(Common::Rect(320, 152));
	if (_mode != kTalk || _talkEnded || !_faceVoiced || area.isEmpty() || _talkBackdrop.size() != 320 * 200)
		return;
	// The figure again over its view; the panel's rows stay as they are.
	Common::Array<byte> panel(320 * 48);
	for (uint y = 0; y < 48; ++y)
		memcpy(panel.data() + y * 320, _surface.getBasePtr(0, 152 + y), 320);
	for (uint y = 0; y < 152; ++y)
		memcpy(_surface.getBasePtr(0, y), _talkBackdrop.data() + y * 320, 320);
	drawTalkFigure();
	for (uint y = 0; y < 48; ++y)
		memcpy(_surface.getBasePtr(0, 152 + y), panel.data() + y * 320, 320);
	_panel.drawHead(_surface); // Paul's head: its top rows lie in the view
	debugOverlay(*_surface.surfacePtr());
	_system->copyRectToScreen(_surface.getBasePtr(area.left, area.top), _surface.pitch, area.left, area.top,
			area.width(), area.height());
	_system->updateScreen();
}

} // namespace Dune
