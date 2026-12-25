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
 * The DOS CD's start (DNCDPRG.EXE seg000:0000): the opening (0580), an
 * interpreter over the 48 records at cs:0337, the credits (0309), the eight
 * narrated cards (021c) and the arrival at the palace. FINDINGS.md "The CD's
 * opening" has the script, the cues and the addresses.
 */

#include "common/config-manager.h"
#include "common/events.h"
#include "common/random.h"
#include "common/system.h"
#include "common/tokenizer.h"

#include "engines/engine.h"

#include "graphics/managed_surface.h"
#include "graphics/paletteman.h"

#include "dune/attack.h"
#include "dune/debug.h"
#include "dune/harness.h"
#include "dune/hnm.h"
#include "dune/intro.h"
#include "dune/intro_cd.h"
#include "dune/mixer.h"
#include "dune/mouth.h"
#include "dune/music.h"
#include "dune/panel.h"
#include "dune/portraits.h"
#include "dune/resource.h"
#include "dune/room.h"
#include "dune/scene.h"
#include "dune/sound.h"
#include "dune/sprite.h"
#include "dune/voices.h"
#include "dune/world.h"

namespace Dune {

bool playsCdOpening() {
	if (ConfMan.hasKey("dune_cd_opening"))
		return ConfMan.getBool("dune_cd_opening");
	return !isDumpRun() && !isDuneHarnessRun() && !ConfMan.hasKey("dune_skip_cd_story") &&
			!ConfMan.hasKey("dune_intro_start") && !ConfMan.hasKey("dune_speedrun");
}

namespace {

enum {
	kScenes = 48,
	kStoryTop = 24,   ///< the story's pictures sit 24 rows down (cs:1a3)
	kViewHeight = 152,
	kPaulFace = 0x2d, ///< PAUL.HSQ (face n is resource n + 2)
	kCardTicks = 0xfa0,
	// Where a developer picture is taken (dune_cd_opening_shots).
	kWhereCard = 100,
	kWhereCredits = 200,
	kWhereArrival = 201
};

/**
 * One record of the script: the cue (measure * 16 + sixteenth) waited for
 * before the picture is prepared and before it is shown, the transition
 * (0 none) and the timer ticks that stand for the scene without music.
 */
struct SceneRecord {
	uint16 before, after;
	byte transition;
	uint16 ticks;
};

const SceneRecord kScript[kScenes] = {
	{ 0, 0, 0x3a, 1 }, { 0, 0, 0x3a, 1 }, { 0, 0, 0x30, 1 }, { 0, 0x6f, 0x30, 1 },               // 0-3
	{ 0, 0xa8, 0, 1 }, { 0, 0, 0x3a, 1 }, { 0, 0, 0x3a, 1 }, { 0, 0, 0x3a, 1 },                  // 4-7
	{ 0, 0, 0x36, 0x190 }, { 0, 0x90, 0x30, 0x190 }, { 0, 0x10c, 0, 1 }, { 0, 0, 0x3a, 0x4b0 },  // 8-11
	{ 0x148, 0x14e, 0x10, 0x1900 }, { 0x24b, 0x24e, 0x10, 0x85 }, { 0, 0x258, 0x10, 0x85 },      // 12-14
	{ 0, 0x262, 0x10, 0x258 }, { 0x2ca, 0x2cf, 0x10, 0x258 }, { 0x32e, 0x330, 0x10, 0xc8 },      // 15-17
	{ 0x33c, 0x344, 0x10, 0x85 }, { 0, 0x34e, 0x10, 0x2648 }, { 0x4be, 0x4c0, 0x10, 0x85 },      // 18-20
	{ 0, 0x4d0, 0, 0x258 }, { 0x50c, 0x510, 0x10, 0x258 }, { 0x54c, 0x550, 0x10, 0x258 },        // 21-23
	{ 0x588, 0x58f, 0x10, 0x320 }, { 0x5ac, 0x5ae, 0x30, 0x258 }, { 0x5ee, 0x5f0, 0x30, 0x258 }, // 24-26
	{ 0x614, 0, 0, 0x32 }, { 0x61e, 0x61e, 0x10, 0x7d0 }, { 0x64c, 0, 0x10, 0xc80 },             // 27-29
	{ 0x6c6, 0x6c8, 0x3a, 0x190 }, { 0, 0x6ee, 0x10, 0x190 }, { 0, 0x6fe, 0x10, 0x190 },         // 30-32
	{ 0, 0x70e, 0x10, 0x190 }, { 0, 0x72e, 0x10, 0x190 }, { 0, 0x73e, 0x10, 0x190 },             // 33-35
	{ 0, 0x74e, 0x10, 0x190 }, { 0, 0x76e, 0x10, 0x190 }, { 0, 0x77e, 0x10, 0x4b0 },             // 36-38
	{ 0x7ac, 0x7af, 0x10, 0x3e8 }, { 0x7ce, 0x7ce, 0x10, 0x190 }, { 0, 0x7dc, 0x3a, 1 },         // 39-41
	{ 0, 0x81c, 0x3a, 0x190 }, { 0, 0x83e, 0x10, 0x190 }, { 0, 0x84e, 0x10, 0xc8 },              // 42-44
	{ 0, 0x85e, 0x3a, 1 }, { 0, 0x85e, 0x36, 0x190 }, { 0, 0x8e0, 0x38, 1 }                      // 45-47
};

/** One sprite of a list the executable draws from (ds:1500 and the like). */
struct ListItem {
	uint16 sprite; ///< bit 0x4000: mirrored
	int16 x, y;
};

const ListItem kSunriseList[] = { { 2, 0, 0 }, { 3, 0, 25 }, { 4, 0, 50 }, { 5, 0, 74 }, { 6, 134, 92 }, { 0, 0, 102 } }; // ds:1500
const ListItem kRedList[] = { { 0, 0, 0 }, { 1, 52, 25 }, { 2, 108, 51 } };          // ds:1526
const ListItem kBaronList[] = { { 0x4004, 0, 0 }, { 4, 236, 0 }, { 3, 83, 0 } };     // ds:153a
const ListItem kFeydList[] = { { 0x4004, 0, 0 }, { 4, 236, 0 } };                    // ds:154e
const ListItem kGuardList[] = { { 5, -58, 12 }, { 6, -58, 12 }, { 5, -5, 17 }, { 6, -5, 17 }, { 7, 204, 14 }, { 8, 204, 14 } }; // ds:155c

class CdOpening {
public:
	CdOpening(OSystem *system, Resource &resources, StartupLog &log, Music &music, bool musicEnabled);
	~CdOpening();
	bool run();

private:
	enum Break { kNoBreak, kTapped, kEscaped };

	// ---- time and input ----
	void advanceClock();
	HnmPlayer::Result handle(const Common::Event &event);
	static HnmPlayer::Result videoEvent(void *context, const Common::Event &event);
	/** The narration's frames: its subtitles, and the clock while play() has the screen. */
	static void narrationFrame(void *context, uint frame, byte *screen);
	void pump();
	bool broken() const { return _quit || _break != kNoBreak; }
	void tick();
	template<typename Done>
	bool runUntil(Done done) {
		for (;;) {
			pump();
			if (broken())
				return false;
			tick();
			if (done())
				return true;
			_system->updateScreen(); // nothing new costs nothing; the backend may want it
			_system->delayMillis(_speed > 1 ? 1 : 10);
		}
	}
	bool waitTicks(uint ticks);
	bool waitCue(uint cue);
	bool waitWithoutMusic(uint ticks);
	void pause(uint32 millis);

	// ---- music and sound ----
	bool musicPlaying() const { return _musicOn && _music.isPlaying(); }
	void startSong(uint number);
	void stopSong();
	void stallAt(int where);
	void setLevels(const char *voiceKey, byte original);
	void playSound(const char *name);
	bool loadClip(const Common::String &name, VoiceClip &clip);

	// ---- pictures ----
	template<typename Draw>
	void offscreen(byte *palette, Draw draw) {
		// Sprites set their colours on the screen palette: into @p palette,
		// and the palette shown is put back before the screen is updated.
		_system->getPaletteManager()->setPalette(palette, 0, 256);
		draw();
		_system->getPaletteManager()->grabPalette(palette, 0, 256);
		palette[0] = palette[1] = palette[2] = 0;
		_system->getPaletteManager()->setPalette(_dac, 0, 256);
	}
	void present();
	Graphics::Surface view(Graphics::ManagedSurface &surface, uint top) {
		return surface.surfacePtr()->getSubArea(Common::Rect(0, top, 320, top + kViewHeight));
	}
	void clearNext();
	void transition(byte type, uint top);
	void dissolve(uint top);
	bool load(const char *name, Common::Array<byte> &data);
	bool drawList(const char *sheetName, const ListItem *items, uint count, Graphics::Surface &target);
	bool drawStill(const char *name, uint top);
	bool drawRoom(uint location, uint number, uint16 persons, uint top);
	bool drawStars(Graphics::Surface &target, bool globe);
	bool setUpFace(uint face, uint dx, uint top);
	void drawFace(Graphics::ManagedSurface &surface);
	bool openVideo(const char *name, uint top, uint32 period);
	void blitVideo(Graphics::ManagedSurface &surface);
	bool stepVideo();
	bool loadSkyTarget(const char *sheet, uint record, uint first, uint count);
	void stepFade();
	void talk();
	void updateFace();
	void endScene();
	void shoot(bool leaving);

	// ---- the script ----
	bool initScene(uint scene);
	bool playScene(uint scene);
	void playRound();
	void credits();
	void cards();
	bool drawCard(uint card);
	void arrival();

	OSystem *_system;
	Resource &_resources;
	StartupLog &_log;
	Music &_music;
	const bool _musicEnabled;
	bool _musicOn;
	int _stallWhere = -1; ///< developer key dune_cd_opening_stall: where the driver stops
	uint32 _stallEnd = 0; ///< when that stop ends
	uint _song;

	GameState _state;
	World _world;
	Panel _panel;
	Speech _speech;
	Sound _sound;
	Common::RandomSource _random;
	bool _voices, _touch;

	Graphics::ManagedSurface _frame, _next; ///< shown, and prepared
	byte _pal[768], _nextPal[768], _dac[768];

	Break _break;
	bool _quit;
	uint _speed;
	uint32 _ran, _seen, _roundStart, _shownAt;
	uint32 _beat, _beatAt;
	uint _where;

	// The video's player, stepped by the script or in the background.
	HnmPlayer *_video;
	Common::Array<byte> _videoData;
	uint _videoTop;
	uint32 _videoPeriod, _videoNext;
	bool _videoRunning, _videoEnded;

	// The colour fades of the sky (826, 3916).
	uint _fadeSteps, _fadeFirst, _fadeCount, _sunRecord;
	uint32 _fadePeriod, _fadeNext;
	bool _fading;
	byte _fadeTarget[768];

	// The face of the scene.
	Sprite *_faceSheet;
	Common::Array<byte> _faceBg;
	VoiceFace _face;
	PortraitAnimator _anim;
	uint _facePerson, _faceTop;
	int _faceShift, _mouthCode;
	Common::Rect _mouthClip;
	int _mouthTop;
	bool _faceLive, _voiceLive;
	uint32 _idleAt, _voiceEndAt;

	NightAttack *_attack;
	Sprite *_attackSheet;
	uint32 _attackAt;
	uint _attackTop;

	bool _globe;
	uint32 _globeStart;
	uint _globePhase;

	FloppyIntro *_narration;
	IrulanSubtitles *_subtitles;

	struct Shot {
		uint where, value;
		bool byCue, done;
		Common::String name;
	};
	Common::Array<Shot> _shots;
};

CdOpening::CdOpening(OSystem *system, Resource &resources, StartupLog &log, Music &music, bool musicEnabled) :
		_system(system), _resources(resources), _log(log), _music(music), _musicEnabled(musicEnabled),
		_musicOn(false), _song(0), _world(_state, resources, log), _panel(system, resources), _speech(system),
		_sound(system), _random("dune-opening"), _voices(false), _touch(false), _break(kNoBreak), _quit(false),
		_speed(1), _ran(0), _seen(0), _roundStart(0), _shownAt(0), _beat(0), _beatAt(0), _where(0),
		_video(nullptr), _videoTop(0), _videoPeriod(80), _videoNext(0), _videoRunning(false), _videoEnded(true),
		_fadeSteps(0), _fadeFirst(0), _fadeCount(0), _sunRecord(0), _fadePeriod(80), _fadeNext(0), _fading(false),
		_faceSheet(nullptr), _facePerson(0), _faceTop(0), _faceShift(0), _mouthCode(-1), _mouthTop(200),
		_faceLive(false), _voiceLive(false), _idleAt(0), _voiceEndAt(0), _attack(nullptr), _attackSheet(nullptr),
		_attackAt(0), _attackTop(0), _globe(false), _globeStart(0), _globePhase(0), _narration(nullptr), _subtitles(nullptr) {
	_frame.create(320, 200, Graphics::PixelFormat::createFormatCLUT8());
	_next.create(320, 200, Graphics::PixelFormat::createFormatCLUT8());
	_frame.fillRect(Common::Rect(320, 200), 0);
	_next.fillRect(Common::Rect(320, 200), 0);
	memset(_pal, 0, sizeof(_pal));
	memset(_nextPal, 0, sizeof(_nextPal));
	memset(_dac, 0, sizeof(_dac));
	_state.newGame();
	_world.loadInitialData();
}

CdOpening::~CdOpening() {
	endScene();
	delete _video;
	delete _narration;
}

// ---- time and input -------------------------------------------------------

void CdOpening::advanceClock() {
	// Time seen running: ScummVM's menu, and a phone asleep, count for
	// nothing.
	const uint32 now = _system->getMillis();
	const uint32 passed = now - _seen;
	_seen = now;
	_ran += (passed < 500 ? passed : 10) * _speed;
}

HnmPlayer::Result CdOpening::handle(const Common::Event &event) {
	// dd63: a key or a newly pressed button; Escape apart.
	switch (event.type) {
	case Common::EVENT_QUIT:
	case Common::EVENT_RETURN_TO_LAUNCHER:
		_quit = true;
		return HnmPlayer::kQuit;
	case Common::EVENT_LBUTTONDOWN:
		if (_break != kEscaped)
			_break = kTapped;
		return HnmPlayer::kSkipped;
	case Common::EVENT_RBUTTONDOWN:
		// A click, touch screen or not. ScummVM's Android backend sends the
		// right button for a finger held over half a second as well as for two
		// fingers, and the two cannot be told apart here: a finger resting on
		// a card must not skip the opening. Escape needs a key.
		if (_break != kEscaped)
			_break = kTapped;
		return HnmPlayer::kSkipped;
	case Common::EVENT_KEYDOWN:
		if (event.kbdRepeat)
			break;
		if (event.kbd.keycode == Common::KEYCODE_ESCAPE) {
			_break = kEscaped;
			return HnmPlayer::kSkipped;
		}
		// Not the modifiers, nor a chord (ScummVM's and the system's keys),
		// nor Android's back button.
		if ((event.kbd.keycode >= Common::KEYCODE_NUMLOCK && event.kbd.keycode <= Common::KEYCODE_COMPOSE) ||
				(event.kbd.flags & (Common::KBD_CTRL | Common::KBD_ALT | Common::KBD_META)) ||
				event.kbd.keycode == Common::KEYCODE_AC_BACK)
			break;
		if (_break != kEscaped)
			_break = kTapped;
		return HnmPlayer::kSkipped;
	default:
		break;
	}
	return HnmPlayer::kFinished;
}

HnmPlayer::Result CdOpening::videoEvent(void *context, const Common::Event &event) {
	return ((CdOpening *)context)->handle(event);
}

void CdOpening::narrationFrame(void *context, uint frame, byte *screen) {
	CdOpening *opening = (CdOpening *)context;
	opening->advanceClock();
	opening->shoot(false);
	drawIrulanSubtitle(opening->_subtitles, frame, screen);
}

void CdOpening::pump() {
	advanceClock();
	Common::Event event;
	while (pollDuneEvent(_system, event))
		handle(event);
	if (Engine::shouldQuit())
		_quit = true;
}

void CdOpening::tick() {
	bool dirty = false;
	if (_videoRunning && _ran >= _videoNext) {
		if (stepVideo())
			dirty = true;
		_videoNext += _videoPeriod;
		if (_videoNext + _videoPeriod < _ran) // behind (a slow host): no race to catch up
			_videoNext = _ran;
	}
	if (_fading && _ran >= _fadeNext) {
		stepFade();
		_fadeNext += _fadePeriod;
		if (_fadeNext + _fadePeriod < _ran)
			_fadeNext = _ran;
		dirty = true;
	}
	if (_attack && _ran - _attackAt >= 15) {
		_attack->update(_ran - _attackAt);
		_attackAt = _ran;
		Graphics::Surface area = view(_frame, _attackTop);
		_attack->draw(area);
		offscreen(_pal, [&]() { _attack->applySkyPalette(); });
		offscreen(_dac, [&]() { _attack->applySkyPalette(); });
		dirty = true;
	}
	if (_globe) {
		// The globe starts at phase 39 on both of its cards and turns one
		// step every 550 ms (fitted to the CD's captured pictures).
		const uint phase = (39 + (_ran - _globeStart) / 550) % 398;
		if (phase != _globePhase) {
			_globePhase = phase;
			Graphics::Surface area = view(_frame, 0);
			offscreen(_dac, [&]() { drawStars(area, true); });
			memcpy(_pal, _dac, sizeof(_pal));
			dirty = true;
		}
	}
	if (_faceLive) {
		const Common::Rect before = _mouthClip;
		const int code = _mouthCode;
		const uint frame = _anim.frame, set = _anim.set;
		updateFace();
		if (code != _mouthCode || frame != _anim.frame || set != _anim.set || before != _mouthClip) {
			drawFace(_frame);
			dirty = true;
		}
	}
	if (_stallEnd && _ran >= _stallEnd) {
		_stallEnd = 0;
		_music.setPaused(false);
	}
	// A driver whose timer does not run leaves the measures standing: the
	// tick counts rule then, as without music.
	if (musicPlaying()) {
		const uint32 beat = _music.heartbeat();
		if (beat != _beat) {
			_beat = beat;
			_beatAt = _ran;
		} else if (_ran - _beatAt > 1000 * _speed) {
			_log.line("Opening: the music driver does not run, the ticks rule");
			stopSong();
			_musicOn = false;
		}
	}
	if (dirty)
		present();
	shoot(false);
}

bool CdOpening::waitTicks(uint ticks) {
	const uint32 start = _ran;
	return runUntil([&]() { return _ran - start >= ticks * 5; });
}

bool CdOpening::waitCue(uint cue) {
	// de0c: waits only while a song plays.
	if (!musicPlaying())
		return true;
	return runUntil([&]() { return !musicPlaying() || _music.cuePosition() >= cue; });
}

bool CdOpening::waitWithoutMusic(uint ticks) {
	// ddf0: the ticks count only while no song plays; a voice is heard out.
	if (musicPlaying())
		return true;
	if (_speech.speaking())
		return runUntil([&]() { return !_speech.speaking(); });
	return waitTicks(ticks);
}

void CdOpening::pause(uint32 millis) {
	// Inside a transition: the input is only noted.
	const uint32 start = _ran;
	while (!_quit && _ran - start < millis) {
		pump();
		_system->updateScreen();
		_system->delayMillis(_speed > 1 ? 1 : 5);
	}
}

// ---- music and sound --------------------------------------------------------

void CdOpening::startSong(uint number) {
	stopSong();
	const char *name = Music::cdSongName(number);
	Common::Array<byte> song;
	if (!_musicEnabled || !name)
		return;
	// A driver that stopped (tick()'s rule) is given up for one scene only:
	// the next song starts it again.
	if (_resources.load(name, song) && _music.play(song, true)) {
		_musicOn = true;
		_song = number;
		_beat = 0;
		_beatAt = _ran;
		_log.line(Common::String::format("Music: %s started (%u bytes)", name, song.size()));
	} else {
		_log.line(Common::String::format("Music: %s not started", name));
	}
}

void CdOpening::stopSong() {
	_music.stop();
	_song = 0;
}

void CdOpening::stallAt(int where) {
	// Developer key dune_cd_opening_stall=<where>: at that place the music driver
	// stops for 10 s of the opening's clock, once (a test of tick()'s rule).
	if (where != _stallWhere || !musicPlaying())
		return;
	_stallWhere = -1;
	_stallEnd = _ran + 10000;
	_music.setPaused(true);
	_log.line("Opening: test, the music driver stops");
}

void CdOpening::setLevels(const char *voiceKey, byte original) {
	// The opening keeps the program's start level under a voice (180), the
	// cards set 140 (021c); a player's own stored level stands for both.
	auto level = [](const char *key) { return (byte)CLIP<int>(ConfMan.getInt(key), 0, 255); };
	const byte voice = ConfMan.hasKey(voiceKey) ? level(voiceKey) : original;
	Music::setLevels(MAX<byte>(4, level("dune_music_level")), MAX<byte>(4, voice));
}

void CdOpening::playSound(const char *name) {
	Common::Array<byte> data;
	if (_resources.load(name, data) && _sound.playVOC(data))
		_log.line(Common::String::format("Opening: sound %s", name));
}

bool CdOpening::loadClip(const Common::String &name, VoiceClip &clip) {
	Common::Array<byte> data;
	if (!_resources.load(name, data) || !clip.parse(data)) {
		_log.line(Common::String::format("Voice: no recording %s", name.c_str()));
		return false;
	}
	return true;
}

// ---- pictures ---------------------------------------------------------------

void CdOpening::present() {
	_system->getPaletteManager()->setPalette(_dac, 0, 256);
	debugOverlay(*_frame.surfacePtr());
	_system->copyRectToScreen(_frame.getPixels(), _frame.pitch, 0, 0, 320, 200);
	_system->updateScreen();
}

void CdOpening::clearNext() {
	_next.fillRect(Common::Rect(320, 200), 0);
}

void CdOpening::transition(byte type, uint top) {
	switch (type) {
	case 0x10:
		dissolve(top);
		return;
	case 0x3a:
	case 0x38: {
		// DNVGA 262e, 25b0: the old picture fades out, 3 or 2 steps of the
		// six-bit DAC at a time.
		const uint delta = type == 0x3a ? 3 : 2, steps = type == 0x3a ? 22 : 32;
		for (uint k = 0; k < steps && !_quit; ++k) {
			for (uint i = 0; i < sizeof(_dac); ++i)
				_dac[i] = (byte)(MAX<int>((_dac[i] >> 2) - (int)delta, 0) << 2);
			_system->getPaletteManager()->setPalette(_dac, 0, 256);
			pause(type == 0x3a ? 45 : 31);
		}
		break;
	}
	default:
		break;
	}
	_frame.blitFrom(_next);
	memcpy(_pal, _nextPal, sizeof(_pal));
	if (type == 0x36 || type == 0x3a) {
		// DNVGA 2528 and the second half of 262e: the new picture comes up
		// from black, the brighter parts first.
		memset(_dac, 0, sizeof(_dac));
		present();
		const uint steps = type == 0x36 ? 64 : 22;
		for (uint dl = steps; dl > 0 && !_quit; --dl) {
			for (uint i = 0; i < sizeof(_dac); ++i) {
				const int diff = (_pal[i] >> 2) - (_dac[i] >> 2);
				int add = 0;
				if (type == 0x36)
					add = diff >= (int)dl ? 1 : 0;
				else if ((diff + 2) / 3 >= (int)dl)
					add = diff % 3 ? diff % 3 : 3;
				_dac[i] = (byte)(((_dac[i] >> 2) + add) << 2);
			}
			_system->getPaletteManager()->setPalette(_dac, 0, 256);
			pause(45);
		}
	}
	memcpy(_dac, _pal, sizeof(_dac));
	present();
}

void CdOpening::dissolve(uint top) {
	// Effect 0x10 (DNVGA 2cc3): the view's rows go to colour 0 and come back
	// as the new picture, one pixel of every 4x4 cell a step, the new
	// palette set between the two (GameScreen::dissolveView).
	for (uint step = 0; step < 32 && !_quit; ++step) {
		if (step == 16) {
			memcpy(_dac, _nextPal, sizeof(_dac));
			_system->getPaletteManager()->setPalette(_dac, 0, 256);
		}
		const byte *offset = kDissolveOrder[step % 16];
		for (uint y = top + offset[1]; y < top + kViewHeight && y < 200; y += 4) {
			byte *to = (byte *)_frame.getBasePtr(0, y);
			const byte *from = (const byte *)_next.getBasePtr(0, y);
			for (uint x = offset[0]; x < 320; x += 4)
				to[x] = step < 16 ? 0 : from[x];
		}
		_system->copyRectToScreen(_frame.getPixels(), _frame.pitch, 0, 0, 320, 200);
		pause(14);
	}
	_frame.blitFrom(_next);
	memcpy(_pal, _nextPal, sizeof(_pal));
	memcpy(_dac, _pal, sizeof(_dac));
	present();
}

bool CdOpening::load(const char *name, Common::Array<byte> &data) {
	if (_resources.load(name, data))
		return true;
	_log.line(Common::String::format("Opening: %s missing", name));
	return false;
}

bool CdOpening::drawList(const char *sheetName, const ListItem *items, uint count, Graphics::Surface &target) {
	Common::Array<byte> data;
	if (!load(sheetName, data))
		return false;
	Sprite sheet(_system, data);
	sheet.setPalette();
	for (uint i = 0; i < count; ++i)
		sheet.drawFrame(items[i].sprite & 0x1ff, &target, items[i].x, items[i].y, (items[i].sprite & 0x4000) != 0);
	return true;
}

bool CdOpening::drawStill(const char *name, uint top) {
	// c2f2: sprite 0 at the view's corner with the sheet's own colours.
	Common::Array<byte> data;
	if (!load(name, data))
		return false;
	bool drawn = false;
	Graphics::Surface area = view(_next, top);
	offscreen(_nextPal, [&]() {
		Sprite sheet(_system, data);
		sheet.setPalette();
		drawn = sheet.drawFrame(0, &area, 0, 0);
	});
	return drawn;
}

bool CdOpening::drawRoom(uint location, uint number, uint16 persons, uint top) {
	// 8f0: the room of the place (ds:4-8), the people of ds:12 at its markers
	// by the game's rule (GameScreen::composeView; ds:C5 is 0 here).
	const Location here = _world.location(location);
	Common::Array<RoomRecord> rooms;
	_world.setPosition(location, number);
	if (!_world.roomTable(here.type, rooms) || !number || number > rooms.size()) {
		_log.line(Common::String::format("Opening: no room %u of place %u", number, location));
		return false;
	}
	const RoomRecord record = _world.drawnRoom(rooms[number - 1], number);
	const Common::String sheetName = _world.sheetFor(record);
	Common::Array<byte> roomData, sheetData;
	if (!load(World::salFile(here.type), roomData) || !load(sheetName.c_str(), sheetData))
		return false;
	bool drawn = false;
	Graphics::Surface area = view(_next, top);
	offscreen(_nextPal, [&]() {
		_panel.applyPalette();
		Sprite sheet(_system, sheetData);
		Sprite characters(_system, _panel.characterSheet());
		if (record.sheetSlot() != 0)
			sheet.setPalette();
		const uint markers = MIN<uint>(Room(roomData).markerCount(record.salRoom()), 23);
		byte slots[23];
		memset(slots, 0xff, sizeof(slots));
		for (uint who = 0; who < 16 && markers; ++who) {
			if (!(persons & (1 << who)))
				continue;
			uint slot = who % markers;
			for (uint s = 0; slots[slot] != 0xff && s < markers; ++s)
				slot = s;
			slots[slot] = (byte)who;
		}
		Common::Array<uint16> markerSprites;
		markerSprites.resize(markers, 0xffff);
		for (uint j = 0; j < markers; ++j)
			if (slots[markers - 1 - j] != 0xff)
				markerSprites[j] = (uint16)(2 * slots[markers - 1 - j]);
		drawn = Room(roomData).draw(record.salRoom(), sheet, area,
				_panel.characterSheet().empty() ? nullptr : &characters, &markerSprites);
	});
	if (!drawn)
		_log.line(Common::String::format("Opening: room %u of place %u did not parse", number, location));
	return drawn;
}

bool CdOpening::drawStars(Graphics::Surface &target, bool globe) {
	// 02de, 02e3: the STARS landscape, and the globe over it (the floppy
	// prologue's picture).
	Common::Array<byte> starsData, frescoData;
	if (!load("STARS.HSQ", starsData) || (globe && !load("FRESK.HSQ", frescoData)))
		return false;
	Sprite stars(_system, starsData);
	stars.setPalette();
	drawFloppyStars(stars, target, globe ? 32 : 0);
	if (globe) {
		Sprite fresco(_system, frescoData);
		fresco.setPalette();
		fresco.drawFrame(2, &target, 91, 20);
		drawGlobeSphere(_system, target, _resources, (uint16)((_globePhase * 65536 + 397) / 398), 32);
		stars.setPalette();
	}
	return true;
}

bool CdOpening::setUpFace(uint face, uint dx, uint top) {
	// 09c7: the face's sheet, moved right by dx when it starts left of it.
	const char *name = face == kPaulFace ? "PAUL.HSQ" : portraitSheet(face, 0, 0);
	Common::Array<byte> data;
	if (!name || !load(name, data))
		return false;
	delete _faceSheet;
	_faceSheet = new Sprite(_system, data);
	_facePerson = face;
	_faceTop = top;
	_faceBg.resize(320 * kViewHeight);
	for (uint y = 0; y < kViewHeight; ++y)
		memcpy(_faceBg.data() + y * 320, _next.getBasePtr(0, top + y), 320);
	offscreen(_nextPal, [&]() { _faceSheet->setPalette(); });
	const uint rest = face == kPaulFace ? 0 : portraitRest(face, 0, 0, false);
	_anim.rest(rest, portraitIdleStarts(0));
	Common::Point origin;
	const bool hasOrigin = _faceSheet->animationOrigin(origin);
	_faceShift = hasOrigin && origin.x < (int)dx ? (int)dx : 0;
	_mouthClip = Common::Rect();
	_mouthTop = 200;
	Common::Rect mouth;
	if (face != kPaulFace && hasOrigin && _world.mouthRect(face, mouth)) {
		_mouthTop = mouth.top;
		mouth.translate(origin.x, origin.y);
		_mouthClip = mouth;
	}
	_face.compose(*_faceSheet, _anim.set, _anim.frame);
	drawFace(_next);
	_faceLive = true;
	_voiceLive = false;
	_mouthCode = -1;
	_idleAt = _ran;
	return true;
}

void CdOpening::drawFace(Graphics::ManagedSurface &surface) {
	Graphics::Surface area = view(surface, _faceTop);
	for (uint y = 0; y < kViewHeight && _faceBg.size() == 320 * kViewHeight; ++y)
		memcpy(area.getBasePtr(0, y), _faceBg.data() + y * 320, 320);
	_face.draw(area, -_faceShift, 0);
}

void CdOpening::updateFace() {
	if (!_faceSheet)
		return;
	// The mouth follows the voice's codes (9de3); past the sound's end the
	// stream's own length goes on.
	if (_voiceLive) {
		const bool speaking = _speech.speaking();
		if (!speaking && !_voiceEndAt)
			_voiceEndAt = _ran;
		uint part, step;
		if (!_speech.mouthStep(part, step, speaking ? 0 : (_ran - _voiceEndAt) / _speed)) {
			_voiceLive = false;
		} else if (step >= _speech.lips(part).size()) {
			_voiceLive = speaking;
		} else if ((int)_speech.lips(part)[step] != _mouthCode) {
			_mouthCode = _speech.lips(part)[step];
			if (!_mouthClip.isEmpty())
				_face.mouth(*_faceSheet, mouthFrame(_facePerson, 0, _mouthCode), _mouthClip);
		}
	}
	// The idle movements and the muted talk; harness runs stand still, their
	// pictures must not depend on chance.
	if (isDuneHarnessRun() || _ran - _idleAt < PortraitAnimator::kStepMillis)
		return;
	_idleAt = _ran;
	if (!_anim.step(_random, _faceSheet->animationFrameCount(_anim.set)))
		return;
	Common::Rect dirty;
	_face.redraw(*_faceSheet, _anim.set, _anim.frame, _voiceLive && _facePerson != 9 ? _mouthTop : 200, dirty);
}

void CdOpening::talk() {
	// 0798: ds:4780 = 0x190, 9efd: the face says P<face>190I.VOC with its
	// lips; without a voice it moves its talking set.
	if (!_faceSheet)
		return;
	VoiceClip clip;
	const Common::String name = voiceName((byte)_facePerson, 0x190, 0, false);
	if (_voices && loadClip(name, clip) && _speech.speak(clip)) {
		_log.line(Common::String::format("Voice: %s, %u ms", name.c_str(), clip.millis()));
		_voiceLive = true;
		_voiceEndAt = 0;
		_mouthCode = -1;
		return;
	}
	if (!isDuneHarnessRun()) {
		const PortraitSet set = portraitTalk(0, _random.getRandomNumber(3), false);
		_anim.speak(set.set, set.first, _faceSheet->animationFrameCount(set.set));
	}
}

bool CdOpening::openVideo(const char *name, uint top, uint32 period) {
	delete _video;
	_video = nullptr;
	_videoRunning = false;
	_videoEnded = true;
	if (!load(name, _videoData))
		return false;
	_video = new HnmPlayer(_system);
	if (!_video->begin(_videoData) || !_video->step()) {
		_log.line(Common::String::format("Opening: %s cannot be read", name));
		delete _video;
		_video = nullptr;
		return false;
	}
	_videoTop = top;
	_videoPeriod = period;
	_videoEnded = false;
	blitVideo(_next);
	_video->takePalette(_nextPal);
	_nextPal[0] = _nextPal[1] = _nextPal[2] = 0;
	return true;
}

void CdOpening::blitVideo(Graphics::ManagedSurface &surface) {
	for (uint y = _videoTop; y < 200; ++y)
		memcpy(surface.getBasePtr(0, y), _video->screen() + (y - _videoTop) * 320, 320);
}

bool CdOpening::stepVideo() {
	if (!_video || !_video->step()) {
		_videoRunning = false;
		_videoEnded = true;
		return false;
	}
	blitVideo(_frame);
	_video->takePalette(_dac, _pal);
	_dac[0] = _dac[1] = _dac[2] = 0;
	_pal[0] = _pal[1] = _pal[2] = 0;
	return true;
}

bool CdOpening::loadSkyTarget(const char *sheetName, uint record, uint first, uint count) {
	Common::Array<byte> data;
	if (!load(sheetName, data))
		return false;
	Sprite sheet(_system, data);
	byte rgb[256 * 3];
	uint start = 0, entries = 0;
	if (!sheet.getPaletteRecord((uint16)record, rgb, start, entries) || start != first) {
		_log.line(Common::String::format("Opening: %s has no record %u", sheetName, record));
		return false;
	}
	_fadeFirst = first;
	_fadeCount = MIN(entries, count);
	memcpy(_fadeTarget + first * 3, rgb, _fadeCount * 3);
	return true;
}

void CdOpening::stepFade() {
	// 0826: SUNRS records one after the other (30 steps, 10 to the 13th);
	// 3916: one record of the sky. Each step goes (target - now) / steps left
	// of the six-bit way.
	if (!_fadeSteps && _sunRecord) {
		const uint record = _sunRecord + 1;
		if (record == 0x0b || record == 0x0e || !loadSkyTarget("SUNRS.HSQ", record, 128, 80)) {
			_fading = false;
			return;
		}
		_sunRecord = record;
		_fadeSteps = record == 0x0d ? 10 : 30;
	}
	if (!_fadeSteps) {
		_fading = false;
		return;
	}
	for (uint i = _fadeFirst * 3; i < (_fadeFirst + _fadeCount) * 3; ++i) {
		const int now = _dac[i] >> 2;
		const int value = now + ((_fadeTarget[i] >> 2) - now) / (int)_fadeSteps;
		_dac[i] = _pal[i] = (byte)(value << 2);
	}
	--_fadeSteps;
}

void CdOpening::endScene() {
	shoot(true);
	// 911: the voice and the scene's timer tasks go.
	_speech.stop();
	_sound.stop();
	_videoRunning = false;
	_fading = false;
	_fadeSteps = 0;
	_sunRecord = 0;
	_faceLive = _voiceLive = false;
	_face.clear();
	delete _faceSheet;
	_faceSheet = nullptr;
	delete _attack;
	_attack = nullptr;
	delete _attackSheet;
	_attackSheet = nullptr;
	_globe = false;
}

void CdOpening::shoot(bool leaving) {
	for (uint i = 0; i < _shots.size(); ++i) {
		Shot &shot = _shots[i];
		if (shot.done || shot.where != _where)
			continue;
		const bool due = _shownAt &&
				(shot.byCue ? musicPlaying() && _music.cuePosition() >= shot.value : _ran - _shownAt >= shot.value);
		if (!due && !(leaving && _shownAt))
			continue;
		shot.done = true;
		if (!_subtitles) // play() has the screen then
			present();
		_log.line(Common::String::format("Opening: picture %s at %u ms, cue %03x%s", shot.name.c_str(), _ran - _shownAt,
				_music.cuePosition(), due ? "" : " (on leaving)"));
		captureDuneCheckpoint(_system, shot.name);
	}
}

// ---- the script -------------------------------------------------------------

bool CdOpening::initScene(uint scene) {
	const uint top = kStoryTop;
	Graphics::Surface area = view(_next, top);
	auto room = [&](uint location, uint number, uint16 persons) {
		return drawRoom(location, number, persons, top);
	};
	auto still = [&](const char *name) {
		clearNext();
		return drawStill(name, top);
	};
	auto list = [&](const char *sheet, const ListItem *items, uint count) {
		bool drawn = false;
		offscreen(_nextPal, [&]() { drawn = drawList(sheet, items, count, area); });
		return drawn;
	};
	switch (scene) {
	case 0: // 061c: song 6 and the Virgin logo
		startSong(6);
		return openVideo("VIRGIN.HNM", 0, 80);
	case 1: case 7: case 45: case 47: // c0ad
		clearNext();
		return true;
	case 2: // 064d
		startSong(10);
		return openVideo("CRYO.HNM", 0, 85);
	case 3: // 0658
		clearNext();
		return openVideo("CRYO2.HNM", 0, 20);
	case 4: case 9: case 10: // 0f66: what is on the screen stays
		return true;
	case 5: // 0678
		clearNext();
		return openVideo("PRESENT.HNM", 0, 110);
	case 6: // cefc: Irulan's narration, its first picture
		clearNext();
		if (!openVideo("IRULAN.HNM", 0, 80))
			return false;
		clearNext();
		_video->setDotted(true); // video 0x19: ccd7, DNVGA 1aca
		if (!_video->begin(_videoData) || !_video->step())
			return false;
		blitVideo(_next);
		return true;
	case 8: // 069e
		clearNext();
		return openVideo("TITLE.HNM", 0, 50);
	case 11: { // 07fd: the dawn sky over the desert
		clearNext();
		Common::Array<byte> data;
		if (!load("SUNRS.HSQ", data))
			return false;
		bool drawn = false;
		offscreen(_nextPal, [&]() {
			Sprite(_system, data).setPaletteRecord(8);
			drawn = drawList("SUNRS.HSQ", kSunriseList, ARRAYSIZE(kSunriseList), area);
			Sprite(_system, data).setPaletteRecord(8);
		});
		return drawn;
	}
	case 12: // 06ce: MTG1, the flight to the palace
		clearNext();
		return openVideo("MTG1.HNM", top, 80);
	case 13: // 0972
		clearNext();
		return room(0, 2, 0);
	case 14: // 098a: Jessica stands in the dining hall
		clearNext();
		return room(0, 4, 1 << 1);
	case 15: // 0995: the throne room, Duke Leto
		clearNext();
		return room(0, 10, 0) && setUpFace(0, 0, top);
	case 16: // 0771: Jessica
		clearNext();
		return room(0, 4, 0) && setUpFace(1, 0, top);
	case 17: // 07ee: Paul before red
		clearNext();
		return list("BACK.HSQ", kRedList, ARRAYSIZE(kRedList)) && setUpFace(kPaulFace, 0, top);
	case 18: // 09a5
		return still("PALAIS.HSQ");
	case 19: // 06d3: MTG2, the flight to the sietch
		clearNext();
		return openVideo("MTG2.HNM", top, 80);
	case 20: // 077c
		clearNext();
		return room(15, 3, 0);
	case 21: // 0788: Chani over it
		return setUpFace(7, 0, top);
	case 22: { // 07a3: Liet Kynes before the palace on its rock
		clearNext();
		Common::Array<byte> data;
		if (!load("SUNRS.HSQ", data))
			return false;
		bool drawn = false;
		offscreen(_nextPal, [&]() {
			drawn = drawList("SUNRS.HSQ", kSunriseList, ARRAYSIZE(kSunriseList), area);
			Sprite(_system, data).drawFrame(1, &area, 0x54, 0x0b);
		});
		return drawn && setUpFace(6, 0, top);
	}
	case 23: // 07c6: Stilgar, one figure small on the right
		clearNext();
		return room(15, 2, 1 << 8) && setUpFace(5, 0, top);
	case 24: { // 0868: the Harkonnen palace at dawn
		clearNext();
		Common::Array<byte> data;
		if (!load("SUNRS.HSQ", data))
			return false;
		bool drawn = false;
		offscreen(_nextPal, [&]() {
			drawn = drawList("SUNRS.HSQ", kSunriseList, ARRAYSIZE(kSunriseList), area);
			Sprite sheet(_system, data);
			sheet.setPaletteRecord(0x0b);
			sheet.drawFrame(7, &area, 0x13, 0x4a);
		});
		return drawn;
	}
	case 25: { // 0886: Feyd before his guards
		clearNext();
		area.fillRect(Common::Rect(0, 0, 320, 152), 0xde);
		return list("BACK.HSQ", kFeydList, ARRAYSIZE(kFeydList)) &&
				list("BACK.HSQ", kGuardList, ARRAYSIZE(kGuardList)) && setUpFace(10, 0x3a, top);
	}
	case 26: // 09ad: the Baron
		clearNext();
		return list("BACK.HSQ", kBaronList, ARRAYSIZE(kBaronList)) && setUpFace(9, 0x52, top);
	case 27:
		return true;
	case 28: { // 0acd: the night attack
		clearNext();
		Common::Array<byte> data;
		if (!load("ATTACK.HSQ", data))
			return false;
		_attackSheet = new Sprite(_system, data);
		offscreen(_nextPal, [&]() {
			_attackSheet->setPalette();
			_attack = new NightAttack(_system, *_attackSheet);
			_attack->applySkyPalette();
			_attack->draw(area);
		});
		_attackTop = top;
		_attackAt = _ran;
		playSound("SN3.HSQ");
		return true;
	}
	case 29: // 06d8: MTG3 under a changing sky (SKYDN record 18, 48 steps)
		clearNext();
		if (!openVideo("MTG3.HNM", top, 80))
			return false;
		if (loadSkyTarget("SKYDN.HSQ", 0x12, 73, 151))
			_fadeSteps = 0x30;
		return true;
	case 30: return still("INT05.HSQ");
	case 31: return still("INT10.HSQ");
	case 32: return still("INT08.HSQ");
	case 33: return still("INT04.HSQ");
	case 34: return still("INT09.HSQ");
	case 35: return still("INT11.HSQ");
	case 36: return still("INT02.HSQ");
	case 37: return still("INT06.HSQ");
	case 38: // 07e0: the water, with its sound
		clearNext();
		playSound("SN4.HSQ");
		return room(15, 4, 0);
	case 39: // 06ea: a plant grows in the sand
		clearNext();
		return openVideo("PLANT.HNM", top, 125);
	case 40: return still("INT07.HSQ");
	case 41: // 0711: the worm's desert
		clearNext();
		return openVideo("VER.HNM", top, 125);
	case 42: case 46: return still("INT15.HSQ");
	case 43: return still("INT13.HSQ");
	case 44: return still("INT14.HSQ");
	default:
		return false;
	}
}

bool CdOpening::playScene(uint scene) {
	switch (scene) {
	case 0: // 0625: the logo plays; the song stops at measure 8
		_videoRunning = true;
		_videoNext = _ran + _videoPeriod;
		return runUntil([&]() {
			if (musicPlaying() && _music.cuePosition() >= 8 * 16)
				stopSong();
			return _videoEnded;
		});
	case 2: case 3: case 5: case 10: // 0661, 0684, 06bd: the video to its end
		_videoRunning = _video != nullptr && !_videoEnded;
		_videoNext = _ran + _videoPeriod;
		return runUntil([&]() { return !_videoRunning; });
	case 9: // 06aa: to frame 0x56, where the word DUNE stands
		_videoRunning = _video != nullptr && !_videoEnded;
		_videoNext = _ran + _videoPeriod;
		if (!runUntil([&]() { return !_videoRunning || _video->frameNumber() >= 0x56; }))
			return false;
		_videoRunning = false;
		return true;
	case 6: { // cf1b: the narration with its subtitles
		HnmPlayer player(_system);
		player.setDotted(true);
		player.setSpeedUp(_speed);
		IrulanSubtitles subtitles;
		Common::Array<byte> sheetData;
		const Common::String sheetName = Common::String::format("IRUL%u.HSQ", CLIP<uint>(_resources.language(), 1, 7));
		if (_resources.load(sheetName, sheetData) || load("IRUL1.HSQ", sheetData)) {
			subtitles.sheet = new Sprite(_system, sheetData);
			if (!findIrulanTable(_resources, subtitles.frames))
				_log.line("Opening: the subtitle table was not found in DNCDPRG.EXE");
		}
		_subtitles = &subtitles;
		player.setFrameHook(&CdOpening::narrationFrame, this);
		player.setEventHook(&CdOpening::videoEvent, this);
		player.setPausesCountNothing(true);
		// The narration is a voice: speech muted or its volume at 0 silences
		// it as it does the talks' (its words are on the picture).
		player.setSilent(!Mixer::voicesCanSound());
		if (!Mixer::voicesCanSound())
			_log.line("Opening: the narration is silent");
		if (!_videoData.empty()) {
			const HnmPlayer::Result result = player.play(_videoData, "IRULAN.HNM");
			_log.line(Common::String::format("Opening: IRULAN.HNM result %d", (int)result));
			memcpy(_frame.getPixels(), player.screen(), 320 * 200);
			_system->getPaletteManager()->grabPalette(_pal, 0, 256);
			memcpy(_dac, _pal, sizeof(_dac));
		}
		delete subtitles.sheet;
		_subtitles = nullptr;
		advanceClock();
		if (broken())
			return false;
		// cf42: the voice stops, the song of the story starts.
		startSong(6);
		return true;
	}
	case 11: // 085d: the dawn comes up (a step every 9 ticks)
		_sunRecord = 8;
		_fadeSteps = 0;
		_fading = true;
		_fadePeriod = 45;
		_fadeNext = _ran + _fadePeriod;
		return true;
	case 12: case 19: case 39: // 0704: the video runs on behind the script
		_videoRunning = _video != nullptr && !_videoEnded;
		_videoNext = _ran + _videoPeriod;
		return true;
	case 15: case 16: case 21: case 22: case 23: case 25: case 26: // 0798
		talk();
		return true;
	case 24: // 087b: the dawn over the Harkonnens (a step every 16 ticks)
		_sunRecord = 0x0b;
		_fadeSteps = 0;
		_fading = true;
		_fadePeriod = 80;
		_fadeNext = _ran + _fadePeriod;
		return true;
	case 27: { // 08b6: a guard comes in from the left
		Common::Array<byte> data;
		if (!load("BACK.HSQ", data))
			return true;
		Sprite sheet(_system, data);
		Common::Array<byte> saved(320 * 200);
		memcpy(saved.data(), _frame.getPixels(), 320 * 200);
		for (int dx = -96; dx <= 0; dx += 32) {
			memcpy(_frame.getPixels(), saved.data(), 320 * 200);
			Graphics::Surface area = view(_frame, kStoryTop);
			sheet.drawFrame(5, &area, dx, 0x0d);
			sheet.drawFrame(6, &area, dx, 0x0d);
			present();
			if (!waitTicks(6))
				return false;
		}
		return true;
	}
	case 29: // 06fc: the sky changes (a step every 16 ticks) over the video
		_fading = _fadeSteps != 0;
		_fadePeriod = 80;
		_fadeNext = _ran + _fadePeriod;
		_videoRunning = _video != nullptr && !_videoEnded;
		_videoNext = _ran + _videoPeriod;
		return true;
	case 41: // 071d: the worm's sound, the video to its end
		playSound("SN8.VOC");
		_videoRunning = _video != nullptr && !_videoEnded;
		_videoNext = _ran + _videoPeriod;
		return runUntil([&]() { return !_videoRunning; });
	default:
		return true;
	}
}

void CdOpening::playRound() {
	_roundStart = _ran;
	for (uint i = 0; i < kScenes && !broken(); ++i) {
		const SceneRecord &record = kScript[i];
		if (record.before && !waitCue(record.before))
			return;
		endScene();
		_where = i;
		_shownAt = 0;
		setLevels("dune_music_voice_level", 180);
		debugSetScene(Common::String::format("cd/opening/%u", i));
		// The next picture is drawn over the one on the screen.
		_next.blitFrom(_frame);
		memcpy(_nextPal, _pal, sizeof(_nextPal));
		if (i >= 11)
			for (uint y = 0; y < 200; ++y)
				if (y < kStoryTop || y >= kStoryTop + kViewHeight)
					memset(_next.getBasePtr(0, y), 0, 320);
		const bool ready = initScene(i);
		stallAt(i);
		if (!ready) {
			_log.line(Common::String::format("Opening: scene %u skipped", i));
			endScene();
		}
		if (record.after && !waitCue(record.after))
			return;
		if (ready && record.transition) {
			transition(record.transition, i >= 11 ? kStoryTop : 0);
		} else if (ready) {
			// No transition: what was prepared is on the screen at once.
			_frame.blitFrom(_next);
			memcpy(_pal, _nextPal, sizeof(_pal));
			memcpy(_dac, _pal, sizeof(_dac));
			present();
		}
		pump();
		if (broken())
			return;
		_shownAt = MAX<uint32>(_ran, 1);
		const uint cue = musicPlaying() ? _music.cuePosition() : 0;
		_log.line(Common::String::format("Opening: scene %u at %u ms (song %u at %03x)", i, _ran - _roundStart,
				musicPlaying() ? _song : 0, cue));
		if (ready && !playScene(i))
			return;
		if (ready && record.ticks && !waitWithoutMusic(record.ticks))
			return;
	}
}

void CdOpening::credits() {
	// 0309: CREDITS.HNM (152 rows, 24 down) with song 3, to its end.
	endScene();
	_where = kWhereCredits;
	_shownAt = 0;
	debugSetScene("cd/credits");
	_log.line("Opening: credits");
	clearNext();
	memcpy(_nextPal, _pal, sizeof(_nextPal));
	const bool ready = openVideo("CREDITS.HNM", kStoryTop, 35);
	if (ready)
		transition(0x3a, kStoryTop);
	startSong(3);
	stallAt(kWhereCredits);
	_shownAt = MAX<uint32>(_ran, 1);
	if (ready) {
		_videoRunning = true;
		_videoNext = _ran + _videoPeriod;
		runUntil([&]() { return !_videoRunning; });
	}
	_log.line(Common::String::format("Opening: credits over (%s) after %u ms", _break == kEscaped ? "Esc" :
			_break == kTapped ? "tap" : _quit ? "quit" : "end", _ran - _shownAt));
}

bool CdOpening::drawCard(uint card) {
	// cs:020a: the drawer of card 1-8, then its words (COMMAND 0x117 + n).
	Graphics::Surface area = view(_next, 0);
	bool drawn = false;
	clearNext();
	switch (card) {
	case 1:
		offscreen(_nextPal, [&]() { drawn = drawStars(area, false); });
		break;
	case 2: case 6:
		_globePhase = 39;
		offscreen(_nextPal, [&]() { drawn = drawStars(area, true); });
		break;
	case 3: {
		// 094a: 38b4 the sky at this hour (SKYDN record 9), INTDS over it.
		Common::Array<byte> skyData, palette, desertData;
		if (!load("SKY.HSQ", skyData) || !load("SKYDN.HSQ", palette) || !load("INTDS.HSQ", desertData))
			break;
		offscreen(_nextPal, [&]() {
			Sprite sky(_system, skyData);
			Sprite colours(_system, palette);
			byte rgb[256 * 3];
			uint start = 0, count = 0;
			if (colours.getPaletteRecord(9, rgb, start, count) && start == 73)
				_system->getPaletteManager()->setPalette(rgb, start, MIN<uint>(count, 151));
			for (uint row = 0; row < 4; ++row)
				for (int x = 0; x < 320; x += 40)
					sky.drawFrame(row, &area, x, row * 20);
			Sprite desert(_system, desertData);
			desert.setPalette();
			drawn = desert.drawFrame(0, &area, 0, 0x3c);
		});
		break;
	}
	case 4: case 7: // 07ee
		offscreen(_nextPal, [&]() { drawn = drawList("BACK.HSQ", kRedList, ARRAYSIZE(kRedList), area); });
		drawn = drawn && setUpFace(kPaulFace, 0, 0);
		break;
	case 5: // 09ad
		offscreen(_nextPal, [&]() { drawn = drawList("BACK.HSQ", kBaronList, ARRAYSIZE(kBaronList), area); });
		drawn = drawn && setUpFace(9, 0x52, 0);
		break;
	default: // 076a
		drawn = drawStill("INT15.HSQ", 0);
		break;
	}
	if (!_narration)
		_narration = new FloppyIntro(_system, _resources, _log);
	offscreen(_nextPal, [&]() { _narration->drawNarration(card - 1, *_next.surfacePtr()); });
	return drawn;
}

void CdOpening::cards() {
	// 021c: the music at 140 under the voice; each card stands 0xfa0 ticks
	// or until a key or a click; Escape leaves them all.
	endScene();
	startSong(3);
	setLevels("dune_music_voice_level", 140);
	for (uint card = 1; card <= 8 && !_quit; ++card) {
		endScene();
		_where = kWhereCard + card;
		stallAt(kWhereCard + card);
		_shownAt = 0;
		debugSetScene(Common::String::format("cd/card/%u", card));
		memcpy(_nextPal, _pal, sizeof(_nextPal));
		if (!drawCard(card))
			_log.line(Common::String::format("Opening: card %u without its picture", card));
		transition(0x3a, 0);
		pump();
		if (_quit || _break == kEscaped)
			return;
		_shownAt = MAX<uint32>(_ran, 1);
		_log.line(Common::String::format("Opening: card %u at %u ms", card, _ran - _roundStart));
		if (card == 2 || card == 6) {
			_globe = true;
			_globeStart = _ran;
		}
		VoiceClip clip;
		const Common::String name = voiceName(kVoiceNarrator, card, 0, false);
		if (_voices && loadClip(name, clip) && _speech.speak(clip))
			_log.line(Common::String::format("Voice: %s, %u ms", name.c_str(), clip.millis()));
		waitTicks(kCardTicks);
		_speech.stop();
		if (_quit || _break == kEscaped)
			return;
		_log.line(Common::String::format("Opening: card %u over (%s)", card, _break == kTapped ? "tap" : "time"));
		_break = kNoBreak;
	}
}

void CdOpening::arrival() {
	// 0264-028f: the palace stairs, the sky to dawn (SKYDN record 12, 64
	// steps of 16 ticks), then black.
	endScene();
	_where = kWhereArrival;
	_shownAt = 0;
	debugSetScene("cd/arrival");
	_log.line("Opening: arrival");
	memcpy(_nextPal, _pal, sizeof(_nextPal));
	clearNext();
	if (!drawStill("XPLAIN9.HSQ", 0))
		return;
	transition(0x10, 0);
	_shownAt = MAX<uint32>(_ran, 1);
	// A tap ends the wait it falls in (ddb0).
	auto wait = [&](uint ticks) {
		waitTicks(ticks);
		if (_quit || _break == kEscaped)
			return false;
		_break = kNoBreak;
		return true;
	};
	if (!wait(0xc8))
		return;
	if (loadSkyTarget("SKYDN.HSQ", 0x0c, 73, 151)) {
		_fadeSteps = 0x40;
		_fading = true;
		_fadePeriod = 80;
		_fadeNext = _ran + _fadePeriod;
	}
	if (!wait(0x4b0))
		return;
	endScene();
	clearNext();
	memcpy(_nextPal, _pal, sizeof(_nextPal));
	transition(0x10, 0);
}

bool CdOpening::run() {
	_speed = ConfMan.hasKey("dune_opening_speed") ? (uint)CLIP<int>(ConfMan.getInt("dune_opening_speed"), 1, 16) : 1;
	_touch = _system->hasFeature(OSystem::kFeatureTouchscreen) ||
			(ConfMan.hasKey("dune_test_touchscreen") && ConfMan.getBool("dune_test_touchscreen"));
	_voices = Mixer::voicesCanSound() && _speech.ready();
	_musicOn = _musicEnabled;
	if (ConfMan.hasKey("dune_cd_opening_stall"))
		_stallWhere = ConfMan.getInt("dune_cd_opening_stall");
	_music.setSpeedUp(_speed);
	// Developer key: pictures for a comparison, "<where>@<cue>" or
	// "<where>+<ms>" (where: the record, 100 + card, 200 credits, 201 arrival).
	if (ConfMan.hasKey("dune_cd_opening_shots")) {
		Common::StringTokenizer tokens(ConfMan.get("dune_cd_opening_shots"), ",");
		while (!tokens.empty()) {
			const Common::String token = tokens.nextToken();
			const bool byCue = token.contains('@');
			const size_t at = token.findFirstOf(byCue ? '@' : '+');
			if (at == Common::String::npos)
				continue;
			Shot shot;
			shot.where = (uint)atoi(token.c_str());
			shot.value = (uint)atoi(token.c_str() + at + 1);
			shot.byCue = byCue;
			shot.done = false;
			shot.name = Common::String::format("open-%03u-%u", shot.where, _shots.size());
			_shots.push_back(shot);
		}
	}
	_seen = _system->getMillis();
	_log.line(Common::String::format("Opening: start, music %s, voices %s%s", _musicOn ? "on" : "off",
			_voices ? "on" : "off", _touch ? ", touch screen" : ""));
	// 0580 starts over after its last record: the opening repeats until a
	// key or a click.
	for (uint round = 1;; ++round) {
		playRound();
		if (broken())
			break;
		_log.line(Common::String::format("Opening: round %u over after %u ms, it starts again", round, _ran - _roundStart));
	}
	if (!_quit)
		_log.line(Common::String::format("Opening: %s at %u ms", _break == kEscaped ? "Esc, to the throne room" :
				"a key or a click, to the credits", _ran - _roundStart));
	endScene();
	stopSong();
	Break how = _break;
	_break = kNoBreak;
	if (!_quit && how == kTapped) {
		credits();
		how = _break;
		_break = kNoBreak;
	}
	if (!_quit && how != kEscaped) {
		cards();
		how = _break;
		_break = kNoBreak;
		if (!_quit && how != kEscaped)
			arrival();
	}
	endScene();
	stopSong();
	_music.setSpeedUp(1);
	if (_quit) {
		_log.line("Opening: quit");
		return false;
	}
	_frame.fillRect(Common::Rect(320, 200), 0);
	memset(_dac, 0, sizeof(_dac));
	present();
	_log.line("Opening: over, to the throne room");
	return true;
}

} // namespace

bool playCdOpening(OSystem *system, Resource &resources, StartupLog &log, Music &music, bool musicEnabled) {
	CdOpening opening(system, resources, log, music, musicEnabled);
	return opening.run();
}

} // namespace Dune
