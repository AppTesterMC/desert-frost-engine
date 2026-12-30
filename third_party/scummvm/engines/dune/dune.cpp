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

#include "common/config-manager.h"
#include "common/events.h"
#include "common/str.h"
#include "common/system.h"
#include "common/textconsole.h"

#include "audio/mixer.h"

#include "engines/advancedDetector.h"
#include "engines/util.h"

#include "dune/amiga.h"
#include "dune/cursor.h"
#include "dune/debug.h"
#include "dune/dune.h"
#include "dune/demo.h"
#include "dune/intro.h"
#include "dune/intro_cd.h"
#include "dune/harness.h"
#include "dune/music.h"
#include "dune/options.h"
#include "dune/palace.h"
#include "dune/portraits.h"
#include "dune/resource.h"
#include "dune/scene.h"
#include "dune/segacd_game.h"
#include "dune/world.h"

namespace Dune {

DuneEngine::DuneEngine(OSystem *syst, const ADGameDescription *gameDescription) :
		Engine(syst), _gameDescription(gameDescription) {
	// The DOS CD's text choice and its Mixer Panel's three sliders.
	ConfMan.registerDefault("dune_speech_balloons", false);
	ConfMan.registerDefault("dune_voice_level", 255);
	ConfMan.registerDefault("dune_music_level", 230);
	ConfMan.registerDefault("dune_music_voice_level", 140);
}

DuneEngine::~DuneEngine() {
}

void DuneEngine::applyGameSettings() {
	// The touch mode may have been chosen, or given back to <default>, in the
	// options of the running game. ScummVM applies the backend's settings
	// before it calls this, so ask once more when the answer is new.
	if (preferDirectTouch())
		_system->applyBackendSettings();
}

// Start a song and note the outcome in the log. The two songs used here are
// placeholders for the original's song selection, which is not decoded yet.
static void startSong(Music &music, Resource &resources, StartupLog &log, const char *name, bool enabled) {
	Common::Array<byte> song;
	if (enabled && resources.load(name, song) && music.play(song)) {
		debugSetAudioStream(Common::String::format("music:%s playing", name));
		log.line(Common::String::format("Music: %s started (%u bytes)", name, song.size()));
	} else {
		debugSetAudioStream(Common::String::format("music:%s not started", name));
		log.line(Common::String::format("Music: %s not started", name));
	}
}

Common::Error DuneEngine::run() {
	StartupLog log;
	DemoSession demo(_system, log);
	const uint demoRelease = _gameDescription->platform == Common::kPlatformSegaCD ? 3 :
		_gameDescription->platform == Common::kPlatformAmiga ? 2 : (_gameDescription->flags & ADGF_CD) ? 1 : 0;
	Common::Error demoError = demo.begin(demoRelease);
	if (demoError.getCode() != Common::kNoError) return demoError;
	setDuneHarnessLog(&log);
	struct HarnessLogGuard {
		~HarnessLogGuard() { setDuneHarnessLog(nullptr); }
	} harnessLogGuard;
	if (_gameDescription->platform == Common::kPlatformSegaCD) {
		// The Sega CD release has its own storage and screens (segacd_*.cpp).
		log.line("Dune startup: version=Sega CD");
		return runSegaCd(_system, log);
	}
	const bool isCD = (_gameDescription->flags & ADGF_CD) != 0;
	const bool isAmiga = _gameDescription->platform == Common::kPlatformAmiga;
	setAmigaRelease(isAmiga);
	log.line(Common::String::format("Dune startup: version=%s", isCD ? "CD" : isAmiga ? "Amiga" : "floppy"));

	// The CD release keeps its files in DUNE.DAT; the floppy release has them
	// loose. The choice is explicit so that a shared search path can never
	// make the floppy target read the CD archive.
	Resource resources(isCD, isAmiga);
	if (!isAmiga) {
		const uint language = ConfMan.hasKey("dune_language") ? ConfMan.getInt("dune_language") : 1;
		if (!resources.setLanguage(language)) {
			log.line(Common::String::format("ERROR: selected text language %u has missing or invalid game files", language));
			return Common::Error(Common::kNoGameDataFoundError,
				"The selected Dune text language is unavailable. Choose an installed language in Game Options > Game.");
		}
		log.line(Common::String::format("Option: text language %u (%s)", language, originalLanguageName(language)));
	}
	// The CD starts without text in English and with it elsewhere (cfa0), or
	// with balloons where their box is ticked: what ScummVM's options show
	// before anyone chose.
	if (isCD)
		ConfMan.registerDefault("subtitles", textByDefault(Common::String()));
	struct SubtitlesDefaultGuard {
		~SubtitlesDefaultGuard() { ConfMan.registerDefault("subtitles", false); } // ScummVM's own
	} subtitlesDefaultGuard;
	syncSoundSettings();

	// Fail early, with a clear message, when the data is not where we look.
	const char *probeName = isCD ? "INTDS.HSQ" : "DUNES.HSQ";
	Common::Array<byte> probe;
	if (!resources.load(probeName, probe)) {
		warning("Dune: unable to load %s from the game data", probeName);
		log.line(Common::String::format("ERROR: unable to load %s", probeName));
		return Common::kNoGameDataFoundError;
	}
	probe.clear();
	// ScummVM recognises the game by its data alone. A copy without the program
	// would play the whole opening and then have no places, people or story.
	if (!isAmiga && !World::hasProgram(!isCD, log)) {
		const char *program = World::programName(!isCD);
		log.line(Common::String::format("ERROR: %s is missing or not a known version", program));
		return Common::Error(Common::kNoGameDataFoundError, Common::String::format(
			"%s is missing or is another version. Copy it from your original game into the same folder as the other files, then start again.", program));
	}

	if (ConfMan.hasKey("dune_test_sheets")) { // developer / regression key
		checkPortraitSheets(_system, resources, log);
		return Common::kNoError;
	}
	if (ConfMan.hasKey("dune_test_voices")) { // developer / regression key
		checkVoiceFiles(resources, ConfMan.hasKey("dune_language") ? ConfMan.getInt("dune_language") : 1, log);
		return Common::kNoError;
	}

	preferDirectTouch(); // Must precede initGraphics(), where the backend reads it.
	initGraphics(320, 200);
	_system->fillScreen(0);
	_system->updateScreen();
	debugBegin(_system);
	debugSetRoom(-1);
	debugSetScene("startup");
	log.line("Graphics initialized: 320x200");
	log.line(Common::String::format("Touch: 2D games mode '%s'", ConfMan.get("touch_mode_2d_games").c_str()));
	if (ConfMan.hasKey("dune_test_touch_options")) // developer / regression key
		checkTouchOptions(*this, log);

	// A silent run must explain itself in the log: on iOS the backend can fail
	// to start its audio queue (mixer not ready), and ScummVM's own volume and
	// mute settings apply on top of the phone's.
	log.line(Common::String::format("Audio: mixer %s, %u Hz, volumes music=%d sfx=%d speech=%d, mute=%s",
			_mixer->isReady() ? "ready" : "NOT READY (no sound this session)", _mixer->getOutputRate(),
			ConfMan.getInt("music_volume"), ConfMan.getInt("sfx_volume"), ConfMan.getInt("speech_volume"),
			ConfMan.getBool("mute") ? "yes" : "no"));
	if (!_mixer->isReady())
		showStatus("Dune: the audio device did not start - no sound");

	Music music(isAmiga);
	const bool musicEnabled = !isDumpRun() && ConfMan.get("music_driver") != "null" &&
		!(ConfMan.hasKey("dune_no_music") && ConfMan.getBool("dune_no_music"));

	// The CD's opening brings its own songs; runs that skip it keep the
	// intro's song under the videos.
	const bool cdOpening = isCD && resources.dosCd() && playsCdOpening();
	if (!isAmiga && !cdOpening)
		startSong(music, resources, log, "WORMINTR.HSQ", musicEnabled);
	bool keepRunning;
	if (isAmiga) {
		// The Amiga intro is not ported yet: the game starts in the throne room.
		log.line("Intro: Amiga intro not ported, starting the game");
		keepRunning = true;
	} else if (cdOpening) {
		_music = &music; // a pause stops its measures, only while it runs
		keepRunning = playCdOpening(_system, resources, log, music, musicEnabled);
		_music = nullptr;
		syncSoundSettings(); // the Mixer Panel's levels again
	} else if (isCD) {
		keepRunning = playCdIntro(_system, resources, log);
	} else {
		// The floppy sequence owns its own music changes (WORMINTR for the
		// intro, WORMSUIT for credits and prologue).
		FloppyIntro intro(_system, resources, log, musicEnabled ? &music : nullptr);
		keepRunning = intro.play();
	}
	if (!keepRunning) {
		debugEnd();
		return Common::kNoError;
	}

	// Original Amiga startup (hunk0:124): M2/ECOLOVE follows the intro.
	startSong(music, resources, log, isAmiga ? "M2.HSQ" : "ARRAKIS.HSQ", musicEnabled);
	showGameCursor(); // The intro runs without a pointer, as in the original.
	GameScreen screen(_system, resources, log);
	_screen = &screen;
	struct ScreenGuard {
		GameScreen *&screen;
		~ScreenGuard() { screen = nullptr; }
	} screenGuard{ _screen };
	// As in the original, the game lands in the throne room; there is no
	// start menu. Saving, loading and options belong to the book.
	screen.setMusic(&music, musicEnabled);
	// Options (Game Options > Game, or scummvm.ini); off = as the original.
	if (ConfMan.hasKey("dune_fix_leto_loop") && ConfMan.getBool("dune_fix_leto_loop")) {
		screen.world().setFixLetoLoop(true);
		log.line("Option: dune_fix_leto_loop on (a Duke left in the palace is gone from his death, phase 0x4c)");
	}
	if (ConfMan.hasKey("dune_fix_celimyn_tuek") && ConfMan.getBool("dune_fix_celimyn_tuek")) {
		screen.world().setFixCelimynTuek(true);
		log.line("Option: dune_fix_celimyn_tuek on (Celimyn-Tuek can be found from phase 0x58)");
	}
	if (ConfMan.hasKey("dune_fix_lost_chani") && ConfMan.getBool("dune_fix_lost_chani")) {
		screen.world().setFixLostChani(true);
		log.line("Option: dune_fix_lost_chani on (a Chani travelling with Paul is not lost at phase 0x60)");
	}
	screen.startNewGame();
	screen.logVoiceSettings();
	duneDemoGameplay();
	log.line("Startup complete: throne room displayed");
	if (ConfMan.hasKey("dune_test_flight")) {
		// Developer key: fly to place <n> in real time and stop (with
		// dune_dump_every the flight view is sampled into the dump folder).
		screen.travelTo((uint)ConfMan.getInt("dune_test_flight"));
		debugEnd();
		return Common::kNoError;
	}
	if (ConfMan.hasKey("dune_speedrun")) {
		// Developer key: the speedrun check (notes/speedrun/route.md). A
		// watched run (dune_speedrun_watch) leaves the game playable after it.
		screen.speedrun(ConfMan.get("dune_speedrun"));
		if (!ConfMan.hasKey("dune_speedrun_watch") || screen.quitRequested() || isRecording() ||
				ConfMan.getBool("dune_exit_after_speedrun")) {
			debugEnd();
			return Common::kNoError;
		}
		ConfMan.removeKey("dune_speedrun", Common::ConfigManager::kApplicationDomain);
	}
	if (ConfMan.hasKey("dune_story_setup"))
		screen.storySetup(ConfMan.get("dune_story_setup")); // developer / regression key
	if (ConfMan.hasKey("dune_test_cockpit"))
		screen.testCockpit(ConfMan.getInt("dune_test_cockpit")); // developer key: the orni cockpit, for a scripted real-time test

	if (isDumpRun() && !ConfMan.hasKey("dune_test_cockpit")) {
		// Screenshot every palace room, then leave.
		for (uint room = 1; room <= kPalaceRoomCount; ++room)
			if (!(palaceRoom(room).code & 0x80))
				screen.showPalaceRoom(room);
		// Then Duke Leto's opening conversation, page by page (talk-<n>).
		screen.showPalaceRoom(kPalaceFirstRoom);
		screen.startConversation(0);
		while (screen.talking())
			screen.advanceConversation();
		screen.stopTalking();
		// And the book: cover, then the first page of all topics.
		screen.openBook();
		screen.bookAction(GameScreen::kBookNext);
		// The map and the globe, then a sietch, a village and a fortress
		// (place-<n>-room-<m>): Carthag-Oxtyn, Arrakeen-Cielago, Arrakeen-Tuono.
		screen.showRoom(9); // the bedroom: LOOK AT MIRROR
		screen.lookInMirror();
		screen.showRoom(kPalaceFirstRoom);
		screen.openMap(MapScreen::kFlat, false);
		screen.openMap(MapScreen::kGlobe, false);
		screen.travelTo(12);
		screen.showRoom(2);
		screen.dumpGameplay();
		screen.travelTo(9);
		screen.travelTo(2);
		screen.showRoom(2);
		screen.showRoom(3);
		// The Harkonnen palace, then the game menu: save to the third log,
		// the load and options lists, the exit question, and the log back.
		screen.travelTo(1);
		screen.openMenu(GameScreen::kMenuSave);
		screen.saveSlot(2);
		screen.openMenu(GameScreen::kMenuLoad);
		screen.openMenu(GameScreen::kMenuOptions);
		screen.openMenu(GameScreen::kMenuQuit);
		screen.loadSlot(2);
		// Last, so it cannot disturb the pictures above: the story systems.
		screen.dumpStillsuit();
		screen.dumpStory();
		screen.dumpDesertWalk();
		screen.dumpCockpit();
		debugEnd();
		return Common::kNoError;
	}

	Common::Event event;
	while (!shouldQuit() && !screen.quitRequested()) {
		const Common::Point cursor = _eventMan->getMousePos();
		debugSetCursor(cursor.x, cursor.y);
		while (screen.pollEvent(event)) {
			if (event.type == Common::EVENT_MOUSEMOVE || event.type == Common::EVENT_LBUTTONDOWN ||
					event.type == Common::EVENT_LBUTTONUP || event.type == Common::EVENT_RBUTTONDOWN ||
					event.type == Common::EVENT_RBUTTONUP)
				debugSetCursor(event.mouse.x, event.mouse.y);
			if (screen.handleEvent(event) || screen.quitRequested()) {
				debugEnd();
				return Common::kNoError;
			}
		}
		screen.update();
		// The backend repaints the mouse pointer only inside updateScreen(),
		// so it has to be called every frame even when nothing of ours has
		// changed; otherwise the pointer freezes between room changes.
		_system->updateScreen();
		screen.waitForNextFrame();
	}

	debugEnd();
	return Common::kNoError;
}

void DuneEngine::syncSoundSettings() {
	Engine::syncSoundSettings();
	const bool mute = ConfMan.hasKey("mute") && ConfMan.getBool("mute");
	const bool musicMute = mute || ConfMan.get("music_driver") == "null" ||
		(ConfMan.hasKey("dune_no_music") && ConfMan.getBool("dune_no_music"));
	_mixer->muteSoundType(Audio::Mixer::kMusicSoundType, musicMute);
	// Audio::EmulatedChip (used by OPL) owns a Plain stream, not a Music
	// stream. Dune has no other Plain streams; apply the user's music
	// volume here as well, so ScummVM's Music volume actually controls it.
	_mixer->muteSoundType(Audio::Mixer::kPlainSoundType, musicMute);
	_mixer->setVolumeForSoundType(Audio::Mixer::kPlainSoundType, ConfMan.getInt("music_volume"));
	const bool noSound = ConfMan.hasKey("dune_no_sound") && ConfMan.getBool("dune_no_sound");
	_mixer->muteSoundType(Audio::Mixer::kSFXSoundType, mute || noSound);
	// The DOS CD: its Mixer Panel's levels scale ScummVM's volumes, the voices
	// and the effects share the first, and the music goes down under a voice.
	const bool cd = (_gameDescription->flags & ADGF_CD) != 0 && _gameDescription->platform == Common::kPlatformDOS;
	auto level = [](const char *key) { return (byte)CLIP<int>(ConfMan.getInt(key), 0, 255); };
	if (cd) {
		const int voices = level("dune_voice_level");
		_mixer->muteSoundType(Audio::Mixer::kSpeechSoundType,
				mute || noSound || (ConfMan.hasKey("speech_mute") && ConfMan.getBool("speech_mute")));
		_mixer->setVolumeForSoundType(Audio::Mixer::kSpeechSoundType, ConfMan.getInt("speech_volume") * voices / 255);
		_mixer->setVolumeForSoundType(Audio::Mixer::kSFXSoundType, ConfMan.getInt("sfx_volume") * voices / 255);
		// The driver never goes below 4 (ade0).
		Music::setLevels(MAX<byte>(4, level("dune_music_level")), MAX<byte>(4, level("dune_music_voice_level")));
	} else {
		Music::setLevels(255, 255);
	}
	if (_screen)
		_screen->settingsChanged();
}

void DuneEngine::pauseEngineIntern(bool pause) {
	// The mixer's pause stops the emulated OPL with its stream; a driver
	// with its own timer would play on, and the opening counts the measures.
	// _music is set while the CD's opening runs, and only then.
	Engine::pauseEngineIntern(pause);
	if (_music)
		_music->setPaused(pause);
}

bool DuneEngine::hasFeature(EngineFeature feature) const {
	// ScummVM's text-and-speech choice in the running game's options too, for
	// the DOS CD, the one release here with voices.
	if (feature == kSupportsSubtitleOptions)
		return _gameDescription->platform == Common::kPlatformDOS && (_gameDescription->flags & ADGF_CD) != 0;
	return feature == kSupportsReturnToLauncher;
}

} // namespace Dune
