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
#include "common/system.h"
#include "common/util.h"

#include "engines/engine.h"

#include "dune/book.h"
#include "dune/debug.h"
#include "dune/harness.h"
#include "dune/mixer.h"
#include "dune/resource.h"
#include "dune/scene.h"
#include "dune/sprite.h"
#include "dune/text.h"

namespace Dune {
namespace Mixer {

namespace {

// The panel's rectangle (ds:2886): its origin, and the area that keeps a tap
// (a576; d6fe takes strictly inside). Everything below is relative to the
// origin, as the original makes the pointer (a453).
const int kLeft = 40, kTop = 1, kRight = 250, kBottom = 144;

// The sliders' records: x (ds:2890, 2898, 28a0), the track's top (0x22) and
// the settings behind them (ds:288e 255, 2896 230, 289e 140: 021c writes the
// last one at every start over the 180 in the program).
const int kSliderX[kSliderCount] = { 12, 50, 88 };
const int kSliderY = 34;
const char *const kSliderKeys[kSliderCount] = { "dune_voice_level", "dune_music_level", "dune_music_voice_level" };
const byte kSliderDefaults[kSliderCount] = { 255, 230, 140 };

// The balance knobs (ds:28a6, 28ae, 28b6): x, y 0x67, and the values they
// start with, 120 being the middle. ScummVM's mixer has no balance for a
// kind of sound, so they are drawn and stay.
const int kBalanceX[3] = { 17, 55, 93 };
const int kBalanceY = 103;
const byte kBalances[3] = { 100, 120, 140 };

// The list (ds:28c7): rows of 7 pixels from (134, 39). ds:28cf gives the
// language of a row, ds:28dc the row of a language.
const int kListX = 134, kListY = 39, kRowHeight = 7;
const byte kRowLanguage[kLanguages] = { 0, 3, 1, 2, 4, 5, 6 };
const byte kLanguageRow[kLanguages] = { 0, 2, 3, 1, 4, 5, 6 };
const int kModeRow = 10;

// MIXR.HSQ: the panel, a slider's track and knob, 25 balance knobs, then a
// lit and a dark picture of each language and, from language number 8, of
// each mode (a436-a444).
enum {
	kFramePanel = 0,
	kFrameTrack = 1,
	kFrameKnob = 2,
	kFrameBalance = 3,
	kFrameMarks = 28
};

} // namespace

Hit hitTest(int x, int y) {
	Hit hit = { kOutside, 0 };
	if (x <= kLeft || x >= kRight || y <= kTop || y >= kBottom)
		return hit;
	const int px = x - kLeft, py = y - kTop;
	hit.kind = kNothing;

	// The list is 7 pixels a row: a tap in it takes the nearest one. The
	// three rows between the languages and the modes are empty (rows 7-9);
	// a tap in the outer two goes to the row beside it, the middle one stays
	// empty. The frame round the list counts for its first and last row.
	if (px >= 128 && px < 206 && py >= kListY - kRowHeight && py < kListY + 14 * kRowHeight) {
		int row = py < kListY ? 0 : (py - kListY) / kRowHeight;
		row = MIN(row, kModeRow + kModes - 1);
		if (row == kLanguages)
			row = kLanguages - 1;
		else if (row == kModeRow - 1)
			row = kModeRow;
		if (row < kLanguages) {
			hit.kind = kLanguage;
			hit.value = kRowLanguage[row];
		} else if (row >= kModeRow) {
			hit.kind = kMode;
			hit.value = (uint)(row - kModeRow);
		}
		return hit;
	}

	// A slider: anywhere near its column (the original takes only the knob
	// itself, 22 x 5, a685).
	if (py >= kSliderY - 8 && py < kBalanceY - 1) {
		for (uint i = 0; i < kSliderCount; ++i) {
			const int centre = kSliderX[i] + 11;
			if (px >= centre - 17 && px < centre + 17) {
				hit.kind = kSlider;
				hit.value = i;
			}
		}
		return hit;
	}

	// VOICE TEST (ds:28bf: 31,122 - 90,132), a few rows larger.
	if (px > 28 && px < 93 && py > 116)
		hit.kind = kVoiceTest;
	return hit;
}

byte sliderLevel(int y) {
	// a61a-a62f: the knob's top stands at 34 + (255 - level) / 4; the finger
	// is in its middle.
	const int step = CLIP(y - kTop - kSliderY - 2, 0, 63);
	return (byte)(255 - 4 * step);
}

const char *sliderKey(Slider slider) {
	return kSliderKeys[slider];
}

byte level(Slider slider) {
	if (!ConfMan.hasKey(kSliderKeys[slider]))
		return kSliderDefaults[slider];
	return (byte)CLIP<int>(ConfMan.getInt(kSliderKeys[slider]), 0, 255);
}

bool voicesCanSound() {
	static const char *const keys[] = { "mute", "speech_mute", "dune_no_sound" };
	for (uint i = 0; i < ARRAYSIZE(keys); ++i)
		if (ConfMan.hasKey(keys[i]) && ConfMan.getBool(keys[i]))
			return false;
	// ScummVM's Speech volume slider at zero is as silent as its mute: with no
	// text as the mode, a line would be neither heard nor read.
	return !ConfMan.hasKey("speech_volume") || ConfMan.getInt("speech_volume") > 0;
}

int forcedMode() {
	if (!ConfMan.hasKey("dune_cd_voice_mode") || ConfMan.get("dune_cd_voice_mode") == "player")
		return -1;
	return CLIP<int>(ConfMan.getInt("dune_cd_voice_mode"), 0, 2);
}

void storeMode(byte mode) {
	// ScummVM's own two settings for text and speech, and the balloons.
	ConfMan.setBool("subtitles", mode != 2);
	if (mode == 2)
		ConfMan.setBool("speech_mute", false); // "Speech only": a voice and no text
	else
		ConfMan.setBool("dune_speech_balloons", mode == 1);
	// A run that forces the mode (developer key) follows the player too.
	if (forcedMode() >= 0)
		ConfMan.setInt("dune_cd_voice_mode", mode);
}

void draw(OSystem *system, Resource &resources, Graphics::Surface *view, uint language, byte mode) {
	Common::Array<byte> data;
	if (!resources.load("MIXR.HSQ", data))
		return;
	Sprite sheet(system, data);
	sheet.setPalette();
	// a3f0: the panel, the sliders (a4c6), the balance knobs (a47d), then the
	// language's mark (a42c) and the mode's (a44c).
	sheet.drawFrame(kFramePanel, view, kLeft, kTop);
	for (uint i = 0; i < kSliderCount; ++i) {
		const int x = kLeft + kSliderX[i], y = kTop + kSliderY;
		sheet.drawFrame(kFrameTrack, view, x, y);
		sheet.drawFrame(kFrameKnob, view, x, y + ((255 - level((Slider)i)) >> 2));
	}
	for (uint i = 0; i < ARRAYSIZE(kBalances); ++i)
		sheet.drawFrame(kFrameBalance + kBalances[i] / 10, view, kLeft + kBalanceX[i], kTop + kBalanceY);
	if (language < kLanguages)
		sheet.drawFrame(kFrameMarks + 2 * language, view, kLeft + kListX, kTop + kListY + kLanguageRow[language] * kRowHeight);
	if (mode < kModes)
		sheet.drawFrame(kFrameMarks + 2 * (8 + mode), view, kLeft + kListX, kTop + kListY + (kModeRow + mode) * kRowHeight);
}

} // namespace Mixer

// ---- The panel in the game --------------------------------------------------

void GameScreen::openMixer() {
	if (!_resources.dosCd()) {
		// The drawn panel is the DOS CD's: elsewhere the row opens the music
		// commands over the picture of MIXR.HSQ, as it did.
		_mode = kMixer;
		_menu = kMenuOptions;
		drawCdMusicMenu();
		return;
	}
	stopVoice("panel");
	_menuRowSkip = _roomRowSkip;
	_mode = kMixer;
	_menu = kMenuOptions;
	_mixerDrag = -1;
	_log.line(Common::String::format("Mixer: open (language %u, mode %u, levels %u %u %u)", _resources.language(),
			_voiceMode, Mixer::level(Mixer::kVoices), Mixer::level(Mixer::kMusic),
			Mixer::level(Mixer::kMusicDuringVoices)));
	requestPanelFold(); // its menu is pushed (d32f)
	drawCdMusicMenu();
}

void GameScreen::playVoiceTest() {
	// a553: PF\PF004, indoors or outdoors (a8e1-a8fa), on the speech channel
	// with the music down under it (a564). No mouth. The original then waits
	// for the file's end (aba9); here a tap goes on, and closing the panel
	// stops it.
	bool plays = false;
	if (voicesOn()) {
		VoiceLine line;
		line.speaker = 5; // PF
		line.number = 4;
		line.intro = true; // the number is the file's own
		line.outside = voiceOutsideNow();
		VoiceClip clip;
		Common::String name;
		plays = loadVoice(line, clip, name) && speak(clip, name);
	}
	_log.line(Common::String::format("Mixer: voice test %s", plays ? "plays" : "is silent"));
}

void GameScreen::closeMixer(const char *why) {
	if (!_resources.dosCd()) {
		_menu = kMenuNone;
		_mode = kRoom;
		drawRoom();
		return;
	}
	stopVoice("panel closed");
	_log.line(Common::String::format("Mixer: closed (%s)", why));
	_mixerDrag = -1;
	_menu = kMenuNone;
	_mode = kRoom;
	ConfMan.flushToDisk();
	_voiceMode = defaultVoiceMode(); // a541: ds:28e7 becomes the default
	// The menu is popped: the room's records and a portrait under the panel
	// are as they were (a550).
	restoreRowPage();
	_keepPortrait = true;
	requestPanelFold();
	drawRoom();
}

// The panel over the room's picture and the CD's music commands under it
// (DNCDPRG DS:201a). The room behind stays as it was drawn, as in the
// original, with its exits lit on the compass.
void GameScreen::drawCdMusicMenu() {
	const bool panel = _resources.dosCd();
	if (!panel) {
		composeView();
		Common::Array<byte> data;
		if (_resources.load("MIXR.HSQ", data)) {
			Sprite sheet(_system, data);
			sheet.setPalette();
			sheet.drawFrame(0, _surface.surfacePtr(), 40, 1);
		}
	}
	RowAction actions[Panel::kCommandRows];
	int arguments[Panel::kCommandRows];
	uint16 commands[Panel::kCommandRows];
	uint count = 0;
	auto add = [&](RowAction action, int argument, const char *label, bool prefix = false) {
		const uint16 id = _panel.findCommand(label, prefix);
		if (id != 0xffff && count < Panel::kCommandRows) {
			actions[count] = action;
			arguments[count] = argument;
			commands[count++] = id;
		}
	};
	if (_menu == kMenuMusicOrder) {
		add(kRowMusicOrder, 1, "STANDARD ORDER");
		add(kRowMusicOrder, 3, "SHUFFLE");
		add(kRowMenuBack, 0, "Cancel", true);
	} else if (_menu == kMenuQuit) {
		add(kRowConfirmExit, 0, "YES I WANT TO EXIT GAME");
		add(kRowCancelExit, 0, "NO I WISH TO CONTINUE");
	} else {
		add(kRowMusic, 0, "MUSIC OFF");
		add(kRowMusic, 1, "MUSIC ON (GAME RELATIVE)");
		add(kRowMusicOrderMenu, 0, "MUSIC ON (CD-STYLE)");
		add(kRowExitGame, 0, "EXIT GAME");
		add(kRowMenuBack, 0, "Done", true);
	}
	setRows(actions, arguments, commands, count);
	bool exits[4] = { false, false, false, false };
	bool canLeave = false;
	if (panel)
		roomNav(exits, canLeave);
	if (_sceneActive || (_desert && !_walking) || (kNightBattleView && _battle)) // as drawRoom
		for (uint d = 0; d < 4; ++d)
			exits[d] = false;
	const int selected = _menu == kMenuOptions ? (!_musicOn ? 0 : (_musicOrder & 1) ? 2 : 1) : -1;
	_panel.draw(_surface, exits, selected, -1, day());
	// Over the command box's top, Paul's head included.
	if (panel)
		Mixer::draw(_system, _resources, _surface.surfacePtr(), _resources.language() - 1, _voiceMode);
	debugOverlay(*_surface.surfacePtr());
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	presentPanel();
}

void GameScreen::cdMusicCommand(int row) {
	switch (_rowActions[row]) {
	case kRowMusic:
	case kRowMusicOrder:
		_musicOrder = _rowActions[row] == kRowMusicOrder ? (byte)_rowArguments[row] : 0;
		if (_musicOn != (_rowArguments[row] != 0))
			toggleMusic();
		break;
	case kRowMusicOrderMenu:
		_menu = kMenuMusicOrder;
		drawCdMusicMenu();
		return;
	case kRowExitGame:
		_menu = kMenuQuit;
		drawCdMusicMenu();
		return;
	case kRowConfirmExit:
		_quitRequested = true;
		return;
	case kRowCancelExit:
	case kRowMenuBack:
		if (_menu != kMenuOptions) {
			_menu = kMenuOptions;
			drawCdMusicMenu();
			return;
		}
		break;
	default:
		return;
	}
	closeMixer(_rowActions[row] == kRowMenuBack ? "Done" : "a music row");
}

void GameScreen::mixerEvent(const Common::Event &event) {
	if (!_resources.dosCd()) {
		// No drawn panel, no hit zones: the rows and Escape only.
		int row = -1, arrow = -1;
		if (event.type == Common::EVENT_LBUTTONDOWN &&
				_panel.hitTest(event.mouse.x, event.mouse.y, row, arrow) == Panel::kActionCommand && row >= 0)
			cdMusicCommand(row);
		else if (event.type == Common::EVENT_KEYDOWN && event.kbd.keycode == Common::KEYCODE_ESCAPE)
			closeMixer("Escape");
		return;
	}
	if (event.type == Common::EVENT_MOUSEMOVE) {
		// A drag that started on a slider keeps it, wherever the finger goes.
		if (_mixerDrag >= 0 && (duneMouseButtonBits() & 1))
			setMixerLevel((Mixer::Slider)_mixerDrag, Mixer::sliderLevel(event.mouse.y));
		return;
	}
	if (event.type == Common::EVENT_LBUTTONUP) {
		if (_mixerDrag >= 0) {
			_mixerDrag = -1;
			ConfMan.flushToDisk();
		}
		return;
	}
	if (event.type == Common::EVENT_KEYDOWN) {
		Panel::Action walk = Panel::kActionNone;
		switch (event.kbd.keycode) {
		case Common::KEYCODE_ESCAPE:
			closeMixer("Escape");
			return;
		case Common::KEYCODE_UP:
			walk = Panel::kActionUp;
			break;
		case Common::KEYCODE_RIGHT:
			walk = Panel::kActionRight;
			break;
		case Common::KEYCODE_DOWN:
			walk = Panel::kActionDown;
			break;
		case Common::KEYCODE_LEFT:
			walk = Panel::kActionLeft;
			break;
		default:
			return;
		}
		closeMixer("compass");
		panelAction(walk, -1, -1);
		return;
	}
	if (event.type != Common::EVENT_LBUTTONDOWN)
		return;
	_mixerDrag = -1;
	const Mixer::Hit hit = Mixer::hitTest(event.mouse.x, event.mouse.y);
	switch (hit.kind) {
	case Mixer::kOutside: {
		int row = -1, arrow = -1;
		const Panel::Action action = _panel.hitTest(event.mouse.x, event.mouse.y, row, arrow);
		if (action == Panel::kActionCommand && row >= 0) {
			cdMusicCommand(row);
			return;
		}
		// Anywhere else closes. The compass, the book, Paul's head and the
		// palace plan's dot, under the panel's frame, then do their own work.
		const bool control = event.mouse.y >= 152 && action != Panel::kActionNone;
		closeMixer(control ? "a control" : "outside");
		if (control)
			panelAction(action, row, arrow);
		return;
	}
	case Mixer::kVoiceTest:
		playVoiceTest();
		break;
	case Mixer::kLanguage:
		setMixerLanguage(hit.value);
		break;
	case Mixer::kMode:
		setMixerMode((byte)hit.value);
		break;
	case Mixer::kSlider:
		_mixerDrag = (int)hit.value;
		setMixerLevel((Mixer::Slider)hit.value, Mixer::sliderLevel(event.mouse.y));
		ConfMan.flushToDisk();
		break;
	default:
		_log.line(Common::String::format("Mixer: tap at (%d, %d): nothing", event.mouse.x, event.mouse.y));
		break;
	}
}

void GameScreen::setMixerLanguage(uint language) {
	// a5ca-a5db: another language loads its texts at once (cfe4); "no
	// subtitles" becomes "subtitles" (28e7 &= 0xfd).
	const uint wanted = language + 1; // dune_language
	if (wanted == _resources.language())
		return;
	if (!_resources.setLanguage(wanted)) {
		_log.line(Common::String::format("Mixer: language %u has no files", wanted));
		return;
	}
	// Everything that keeps texts: the command words and the font, the
	// sentences (the book and the map read them from there) and the book.
	_panel.loadText();
	if (_sentences)
		_sentences->load();
	delete _book;
	_book = nullptr;
	ConfMan.setInt("dune_language", (int)wanted);
	// The mode in use stays, "no text" become the strip. It is stored: with no
	// choice stored, an English game would start without text again.
	Mixer::storeMode(_voiceMode == 2 ? 0 : _voiceMode);
	ConfMan.flushToDisk();
	g_engine->syncSoundSettings();
	_voiceMode = defaultVoiceMode();
	_log.line(Common::String::format("Mixer: language %u, mode %u", wanted, _voiceMode));
	drawCdMusicMenu();
}

void GameScreen::setMixerMode(byte mode) {
	Mixer::storeMode(mode);
	ConfMan.flushToDisk();
	g_engine->syncSoundSettings();
	_voiceMode = defaultVoiceMode(); // at once (a5c5); never 2 while nothing can be heard
	_log.line(Common::String::format("Mixer: mode %u chosen, %u in use", mode, _voiceMode));
	drawCdMusicMenu();
}

void GameScreen::setMixerLevel(Mixer::Slider slider, byte level) {
	if (ConfMan.hasKey(Mixer::sliderKey(slider)) && Mixer::level(slider) == level)
		return;
	ConfMan.setInt(Mixer::sliderKey(slider), level);
	g_engine->syncSoundSettings();
	_log.line(Common::String::format("Mixer: %s = %u", Mixer::sliderKey(slider), level));
	drawCdMusicMenu();
}

} // namespace Dune
