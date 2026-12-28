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
 * The story's screens: the scripted "Continue..." scenes (seg000:11771 and
 * the action table at cs:1475), the COMM-room message viewer (seg000:283a),
 * the vision messages (seg000:2ad8, 2bd2), the open desert and the Emperor's
 * ending. The rules behind them are in story.cpp; see
 * notes/research/gameplay-rules.md.
 */

#include "common/config-manager.h"
#include "common/ptr.h"
#include "common/system.h"

#include "graphics/paletteman.h"

#include "dune/amiga.h"
#include "dune/debug.h"
#include "dune/demo.h"
#include "dune/dialogue.h"
#include "dune/harness.h"
#include "dune/intro.h"
#include "dune/palace.h"
#include "dune/resource.h"
#include "dune/scene.h"
#include "dune/music.h"
#include "dune/sky.h"
#include "dune/sprite.h"
#include "dune/text.h"
#include "dune/world.h"

namespace Dune {

namespace {

bool fastCapture() {
	return (isDumpRun() && !dumpEveryMillis()) || isDuneHarnessRun();
}

// A floppy HSQ cast sheet has authored lively and calm animation groups.
// Paul banks his lively and calm poses together; a named actor has separate
// groups. The original ending also runs both slots together on the last card.
class FloppyCreditHead {
public:
    bool load(OSystem *system, Resource &resources, World &world, const char *name,
            int x, int y, int bank, int calm, int budget) {
        Common::Array<byte> data;
        if (!resources.load(name, data))
            return false;
        _sheet.reset(new Sprite(system, data));
        if (_sheet->animationCount() < 2) {
            _sheet.reset();
            return false;
        }
        _x = x;
        _y = y;
        _bank = bank;
        _calm = calm;
        _budget = budget;
        _sheet->setPalette();
        startLively(world);
        return true;
    }

    void tick(World &world) {
        if (!_sheet)
            return;
        // Floppy a486 tests the next record for the terminator before drawing
        // or decrementing the budget. The first idle tick repeats the setup pose.
        if (!_settled && _nextFrame == _length) {
            if (_budget < 0)
                _settled = true;
            else
                startLively(world);
        }
        if (_settled && _budget <= 0) {
            const uint window = world.floppyDisplayRandom(_bank >= 0 ? 0x0f18 : 0x0f38);
            if (window >> 8)
                return;
            select(_bank >= 0 ? _bank : _calm, window & 0x38);
            _budget = 8;
        }
        _frame = _nextFrame < _length ? _nextFrame : 0;
        _nextFrame = _frame + 1;
        --_budget;
    }

    void draw(Graphics::Surface &picture) {
        if (_sheet)
            _sheet->drawAnimationFrame(_animation, _frame, &picture, _x, _y);
    }

private:
    void startLively(World &world) {
        select(_bank >= 0 ? (uint)_bank : (world.floppyDisplayRandom(6) >> 1), _bank >= 0 ? 32 : 0);
    }

    void select(uint group, uint frame) {
        _animation = MIN<uint>(group, _sheet->animationCount() - 1);
        _length = MAX<uint>(1, _sheet->animationFrameCount(_animation));
        _frame = _nextFrame = MIN<uint>(frame, _length - 1);
    }

    Common::ScopedPtr<Sprite> _sheet;
    int _x = 0, _y = 0;
    int _bank = -1, _calm = 4, _budget = 0;
    uint _animation = 0, _frame = 0, _nextFrame = 0, _length = 1;
    bool _settled = false;
};

enum {
	kIdleSpeakerMillis = 250,   ///< 0x32 timer ticks (seg000:2b5e)
	kIdleDreamMillis = 2247,    ///< 0x1c2 ticks: the vision dream (seg000:2b8a)
	kIdleFirstVisionMillis = 4993 ///< 1000 ticks alone in the desert at phase 0x14 (seg000:2bb3)
};

} // namespace

void GameScreen::presentLine(uint speaker, uint character, uint list, byte mask, TalkKind kind, bool roomGreeting) {
	if (!loadDialogue())
		return;
	openTalk(speaker, stagesScannedFigures(speaker));
	_talkKind = kind;
	stageIllnessNames(speaker);
	_conversation->start(character, list, mask, true, true);
	if (roomGreeting)
		_conversation->markRoomGreeting();
	advanceConversation();
}

// ---- Scripted scenes -----------------------------------------------------------

void GameScreen::startScene(uint16 cdOffset, bool holdLine) {
	Common::Array<byte> bytes;
	if (!_world.sceneScript(cdOffset, bytes)) {
		_log.line(Common::String::format("Scene: script %#x not found", cdOffset));
		return;
	}
	_scene = bytes;
	_sceneCursor = 0;
	_sceneActive = true;
	_sceneCompassDrawn = false;
	_sceneBlinkStart = _system->getMillis();
	_sceneContinueLit = false;
	_sceneReturnRoom = _room;
	_cast.clear();
	_sceneKiss = 0;
	_log.line(Common::String::format("Scene: script %#x starts", cdOffset));
	if (holdLine) {
		// Original CS:1771 initializes the script while the triggering line
		// remains visible. Its first shot runs on the next Continue.
		_talkKind = kTalkScene;
		drawTalk();
	} else {
		sceneStep();
	}
}

bool GameScreen::maybeStartScene() {
	if (!_pendingScene || _sceneActive || _mode == kTalk)
		return false;
	const uint16 script = _pendingScene;
	_pendingScene = 0;
	const bool ecologyVictory = script == 0x128f && ConfMan.hasKey("dune_speedrun") &&
			ConfMan.get("dune_speedrun") == "late-ecology";
	if (fastCapture() && !ConfMan.hasKey("dune_scene_scripts") && !ecologyVictory) {
		// Ordinary capture runs skip scenes; fidelity replays opt in.
		_log.line(Common::String::format("Scene: script %#x skipped in a capture run", script));
		return false;
	}
	startScene(script);
	return true;
}

void GameScreen::startSceneOverTalk() {
	// DOS: the line that brings a scripted scene (event 3, or event 12 whose
	// chapter has one) starts it at once, the line still up and " Continue..."
	// as the row; the speaker's other lines are not offered (floppy CS:1b06,
	// called from a9fe, 1408, 150a and 1567; CD 1771). The next press runs
	// the scene's first step.
	if (!_world.dos() || !_pendingScene || _sceneActive || _mode != kTalk || _talkKind != kTalkNormal ||
			_talkBargain || _talkEnded || _pendingWakeUp || _pendingEnding)
		return;
	if (_talkLine + bubbleLines() < _talkLines.size() || _conversation->hasMorePages())
		return;
	if (fastCapture() && !ConfMan.hasKey("dune_scene_scripts"))
		return; // ordinary capture runs skip scenes (maybeStartScene)
	const uint16 script = _pendingScene;
	_pendingScene = 0;
	_conversation->stop();
	_companionResume.valid = false;
	_wakeResume.valid = false;
	// The talk is over: what its close does (endConversation).
	_world.talkEnded(MIN<uint>(_talkWho, World::kFremenChief));
	if (_seatCompanionOnClose) {
		_seatCompanionOnClose = false;
		const int home = _world.addCompanion(_talkWho);
		if (home >= 0 && home < 16) {
			_world.setTravelling(home, false);
			_world.settleCharacter(home);
			_log.line(Common::String::format("Talk: character %d goes home", home));
		}
		_panel.setCompanions(_world.companion(0), _world.companion(1));
	}
	startScene(script, true);
}

void GameScreen::sceneStep() {
	// menu_callback_choice_continue (seg000:171a): the next action byte, a
	// byte offset into the table at cs:1475; 0xff ends the scene.
	stopVoice("scene goes on");
	auto arg = [&]() -> byte { return _sceneCursor < _scene.size() ? _scene[_sceneCursor++] : 0xff; };
	if (_finalPicture == 1) {
		// seg000:14f7: the second FINAL picture follows the first.
		_finalPicture = 2;
		drawRoom();
		dumpScreen(_system, "final-2");
		return;
	}
	while (_sceneActive && _sceneCursor < _scene.size()) {
		const byte op = _scene[_sceneCursor++];
		if (op == 0xff)
			break;
		switch (op) {
		case 0x00:   // action 00 [room, count, cast...]: the shot (sub_113c8)
		case 0x12: { // action 09: the same through a transition (seg000:148d)
			const byte room = arg();
			const byte count = _sceneCursor < _scene.size() ? _scene[_sceneCursor] : 0;
			_cast.clear();
			for (uint i = 0; i < count && _sceneCursor + 1 + i < _scene.size(); ++i)
				_cast.push_back(_scene[_sceneCursor + 1 + i]);
			_sceneCursor += 1 + count;
			_world.setPosition(_world.currentLocation(), room);
			_room = room;
			refreshRooms();
			updateRoomVars();
			_sceneKiss = 0;
			_sceneCompassDrawn = true;
			if (op == 0x12)
				dissolveSceneShot();
			break; // falls into action 02: redraw and step on
		}
		case 0x04: // action 02: redraw, step on
			// The room is drawn with its panel (CD 13db -> 2db1); the talks
			// (13e4) and the kiss's shots (1422, 1442) draw no compass.
			_sceneCompassDrawn = true;
			break;
		case 0x02: { // action 01 [speaker]: the speaker's next topic-7 line (seg000:9761)
			const byte who = arg();
			presentLine(who, who, 7, 0x80, kTalkScene);
			return;
		}
		case 0x06: // action 03 [speaker]: the head, silent; the next line shows it
			arg();
			break;
		case 0x08: // action 04: wait for " Continue..."
			_mode = kRoom;
			drawRoom();
			dumpScreen(_system, "scene-wait");
			return;
		case 0x0a: // action 05 (seg000:1422): the evening comes, CHANKISS sprite 0
			while (_world.timeSlot() < 13)
				_world.advanceTime(1);
			_sceneKiss = 1;
			_mode = kRoom;
			drawRoom();
			return;
		case 0x0c: // action 06: CHANKISS sprite 1
			_sceneKiss = 2;
			_mode = kRoom;
			drawRoom();
			return;
		case 0x0e: // action 07: the prospector's map (spice density) and his line
		case 0x10: // action 08: the density goes, his next line
			presentLine(World::kFremenChief, World::kFremenChief, 7, 0x80, kTalkScene);
			return;
		case 0x14: // action 0a (seg000:14c9): FINAL.HSQ, sprites 0-2 at the origin, then 3 and 4
			_finalPicture = 1;
			_mode = kRoom;
			drawRoom();
			dumpScreen(_system, "final-1");
			return;
		case 0x16: // action 0b (seg000:167c): the end-credits slideshow, then the game is over
			_sceneActive = false;
			_finalPicture = 0;
			_endingText.clear();
			_endingCode = 0;
			endingCreditsSlideshow();
			return;
		default:
			_log.line(Common::String::format("Scene: action byte %#x not built", op));
			break;
		}
	}
	endScene();
}

void GameScreen::endScene() {
	// seg000:11736: back to the room the scene started in.
	stopVoice("scene over");
	_sceneActive = false;
	_cast.clear();
	_sceneKiss = 0;
	if (_conversation)
		_conversation->stop();
	_talkKind = kTalkNormal;
	delete _talkSheet;
	_talkSheet = nullptr;
	_log.line("Scene: over");
	// The scripted scenes save and restore the value the view dissolve
	// compares with (floppy CS:1b06 / 1ad7, CD 1771 / 1742) and bring the
	// room back through the spiral (CS:1370, CD 0faa): no dissolve here.
	_outerTransition = true;
	showRoom(_sceneReturnRoom ? _sceneReturnRoom : _room);
	_outerTransition = false;
}

void GameScreen::showFinal(uint picture) {
	// seg000:14ac draws FINAL.HSQ sprites 0-2 at (0,0); seg000:1517 sprite 3
	// at (0x34, 0) and seg000:1546 sprite 4 at (0x5a, 0x40).
	Common::Array<byte> data;
	if (!_resources.load("FINAL.HSQ", data))
		return;
	Sprite final(_system, data);
	final.setPalette();
	// FINAL.HSQ's portraits use the shared character colours from PERS.HSQ.
	// Keep the ending sheet's background colours, then restore those shared
	// portrait ranges before drawing its frames.
	_panel.applyPalette();
	_surface.fillRect(Common::Rect(0, 0, 320, 152), 0);
	if (_world.amiga()) {
		// The Amiga's FINAL.HSQ: "THE END" (1) over the worm's head (picture
		// 5), as the recording shows it, then "with (in order of
		// Appearance)" (0) at (0x40, 0x34) (code 0x250c).
		if (picture == 1) {
			final.drawFrame(5, _surface.surfacePtr(), 0, 0);
			final.drawFrame(1, _surface.surfacePtr(), 0x5a, 0x40);
		} else {
			final.drawFrame(0, _surface.surfacePtr(), 0x40, 0x34);
		}
	} else if (picture == 1) {
		for (uint16 f = 0; f < 3; ++f)
			final.drawFrame(f, _surface.surfacePtr(), 0, 0);
	} else {
		final.drawFrame(3, _surface.surfacePtr(), 0x34, 0);
		final.drawFrame(4, _surface.surfacePtr(), 0x5a, 0x40);
	}
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	_viewOk = true;
}

void GameScreen::drawKiss() {
	// The draw lists at ds:2290 (sprite 0 at 78,33) and ds:2298 (sprite 1 at 26,4).
	Common::Array<byte> data;
	if (!_sceneKiss || !_resources.load("CHANKISS.HSQ", data))
		return;
	Sprite kiss(_system, data);
	kiss.setPalette();
	if (_sceneKiss == 1)
		kiss.drawFrame(0, _surface.surfacePtr(), 78, 33);
	else
		kiss.drawFrame(1, _surface.surfacePtr(), 26, 4);
}

// ---- The COMM room ---------------------------------------------------------------

void GameScreen::openComm(bool seen) {
	// VIEW NEW MESSAGES (seg000:283a) / Messages already seen (283e). The CD's
	// narrator starts (2848: PZ02A, PZ02B), speaks while the signal frames run
	// (2806: 281c) and is waited for (2814: aba9) before the list is built.
	_mode = kRoom;
	narrate(seen ? 0x2b : 0x2a);
	animateCommReceiver(true);
	waitForNarrator();
	requestPanelFold(); // the list of senders is pushed (CD 289e -> d323)
	_commList = seen ? 1 : 0;
	_world.purgeArrivalVisions();
	drawRoom();
	dumpScreen(_system, "comm-list");
}

void GameScreen::stageVillageSmugglers() {
	if (_desert || _world.placeType() != Location::kVillageMin)
		return;
	const uint16 harvester = _panel.findCommand("a spice-harvester");
	if (harvester != 0xffff)
		_world.setItemWords((uint16)(harvester + 1));
	_world.stageSmugglers(_world.currentLocation()); // seg000:3166
}

void GameScreen::peopleAtCurrentPosition(Common::Array<byte> &people) const {
	if (!_desert) {
		_world.peopleInRoom(people);
		return;
	}
	// In the open desert the original compares the same two position words
	// as in a room, but they now hold longitude and fine latitude.
	const uint16 latitude = ((uint16)_walkFine << 8) | (byte)_walkLat;
	const uint16 with = _state.w(GameState::kPersonsWith);
	people.clear();
	for (uint c = 0; c < World::kCharacters; ++c) {
		const uint record = World::kCharacterTable + c * World::kCharacterSize;
		if (((with & (1 << c)) && !(c == 7 && _world.chaniTaken())) || // 7: Chani
				(_state.w(record) == _walkLng && _state.w(record + 2) == latitude))
			people.push_back((byte)c);
	}
}

void GameScreen::updateRoomVars() {
	// current_room (ds:0b), current_scene (ds:8) and persons_in_room (ds:12),
	// which the dialogue conditions and the story routines read.
	// DOS copies the low byte of position word 4 even in the open desert.
	_state.setB(World::kCurrentRoom, (byte)(_desert ? _walkLng : _room));
	_state.setB(World::kCurrentScene, _desert ? 0xff : _world.placeType());
	uint16 bits = 0;
	Common::Array<byte> people;
	peopleAtCurrentPosition(people);
	for (uint i = 0; i < people.size(); ++i)
		if (people[i] < 16)
			bits |= (uint16)(1 << people[i]);
	_state.setW(GameState::kPersonsInRoom, bits);
	stageVillageSmugglers();
	if (!_desert)
		_world.stageLocationForConditions(_world.currentLocation());
}

bool GameScreen::roomEntryScan(bool always, bool preserveContext) {
	// The room-entry scan (seg000:35b4 via 36ee): the first person here
	// with an eligible topic-4 line says it and the talk opens (93df).
	// Movement uses pending_room_action 5, a COMM redraw 6. On DOS a said
	// line comes again unless it has bit 0x20 (roomScanMask). The native
	// scan may also deliver a queued vision; that part is not implemented.
	// Capture runs skip it (@p always: a story step that needs it, the
	// Water of Life's wake-up).
	if ((fastCapture() && !always && !ConfMan.hasKey("dune_room_scans")) || _sceneActive || !loadDialogue())
		return false;
	syncScreenByte();
	Common::Array<byte> people;
	_world.peopleInRoom(people);
	for (uint i = 0; i < people.size(); ++i) {
		const uint who = people[i];
		const uint group = MIN<uint>(who, World::kFremenChief);
		if (const uint troop = _world.troopForPerson(who))
			if (stagesScannedFigures(who))
				stageTroopForConditions(troop); // the Fremen's lines read their troop
		if (_conversation->hasLine(group, 4, roomScanMask())) {
			_log.line(Common::String::format("Room: character %u speaks on entry", who));
			// From ds:23 = 0x64 (somebody was sent home) no talk follows (CD 359c).
			presentLine(who, group, 4, roomScanMask(), kTalkNormal, _state.b(0x23) < 0x64);
			// advanceConversation commits the chapter on the final segment.
			// The resulting scene (CD 11196/1771) keeps the greeting visible
			// until Continue instead of requesting another TALK command.
			if (_pendingScene && _mode == kTalk && !_talkEnded &&
					(!fastCapture() || ConfMan.hasKey("dune_scene_scripts"))) {
				const uint16 script = _pendingScene;
				_pendingScene = 0;
				startScene(script, true);
			}
			if (!preserveContext)
				_state.setB(0x23, 0);
			return true;
		}
	}
	if (!preserveContext)
		_state.setB(0x23, 0);
	return false;
}

// ---- The CD's flight views and approach clips -----------------------------------------

bool GameScreen::startCdFlightView() {
	static const char *const kClips[4] = { "MNT1.HNM", "MNT2.HNM", "MNT3.HNM", "MNT4.HNM" };
	for (uint i = 0; i < 4; ++i)
		if (_mntData[i].empty() && !_resources.load(kClips[i], _mntData[i]))
			return false;
	delete _flightVideo;
	_flightVideo = new HnmPlayer(_system);
	_mntClip = 0;
	_mntNextFrame = 0;
	_log.line(Common::String::format("Flight view: clip MNT1 at %u ms", _system->getMillis()));
	return _flightVideo->begin(_mntData[0]);
}

void GameScreen::drawCdFlightView(byte terrainAhead) {
	if (!_flightVideo)
		return;
	const uint32 now = _system->getMillis();
	bool stepped = false;
	if (now >= _mntNextFrame) {
		// A flight frame a game-loop pass (travel_pump 4f24): 16 ticks, as
		// measured on the original (captures/cd-flight-long: MNT2 191 frames
		// and MNT3 197 frames in about 15 s each), paced by the clock.
		_mntNextFrame = (!_mntNextFrame || now - _mntNextFrame > 160) ? now + 80 : _mntNextFrame + 80;
		stepped = true;
		const bool more = _flightVideo->step();
		if (!more && _riding) {
			// The worm's clip (vehicle 1) starts again whatever the terrain (4ec6).
			_flightVideo->begin(_dflData);
			_flightVideo->step();
		} else if (!more) {
			// The clip is over: the next one by the terrain ahead (seg000:4ec6).
			const bool rock = terrainAhead >= 8;
			int next;
			if (!rock)
				next = _mntClip == 0 ? 0 : (_mntClip == 1 || _mntClip == 2) ? 3 : 0;
			else
				next = (_mntClip == 0 || _mntClip == 3) ? 1 : 2;
			_mntClip = next;
			_log.line(Common::String::format("Flight view: clip MNT%d at %u ms, after %u frames", next + 1, _system->getMillis(), _flightVideo->frameNumber()));
			_flightVideo->begin(_mntData[next]);
			_flightVideo->step();
		}
	}
	// The flight clips carry no palette: the CD's SKYDN.HSQ record of the hour
	// colours them, as it does the approach clips and the exterior backdrops.
	// ORNYPAN.HSQ's colours, still loaded from the take-off, colour the
	// minimap (20..31; no ONMAP.HSQ on the CD, 439f); the sky's record goes
	// over them, its last 16 colours to 240 for the panel's frame (398c).
	if (_world.dos()) {
		Common::Array<byte> ornypanData;
		if (_resources.load("ORNYPAN.HSQ", ornypanData))
			Sprite(_system, ornypanData).setPalette();
		updateSkyBlend(_system->getMillis());
		setSkyPalette(true);
	} else {
		if (_map)
			_map->applyPalette(); // the minimap's colours first; the sky's record over them
		setVideoSkyPalette();
	}
	_panel.applyPalette();
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
	for (int y = 0; y < 152; ++y)
		memcpy(_surface.getBasePtr(0, y), _flightVideo->screen() + 320 * y, 320);
	if (_riding) {
		// hnm_decode_video_frame's bit 5 (DFL2): worm_view_redraw (4aeb), the
		// worm's back over each decoded frame, one script frame a clip frame.
		Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
		if (stepped)
			wormAnimAdvance();
		wormAnimFrame(view, false);
	}
	if (isDumpRun() && _flightVideo->frameNumber() % 40 == 1) {
		uint lit = 0, pal = 0, lo = 255, hi = 0;
		for (uint i = 0; i < 320 * 152; ++i) {
			const byte c = _flightVideo->screen()[i];
			lit += c != 0;
			if (c) {
				lo = MIN<uint>(lo, c);
				hi = MAX<uint>(hi, c);
			}
		}
		for (uint i = 0; i < 768; ++i)
			pal += _flightVideo->palette()[i];
		_log.line(Common::String::format("Flight view: clip %d frame %u, %u lit pixels, colours %u-%u, palette sum %u",
				_mntClip + 1, _flightVideo->frameNumber(), lit, lo, hi, pal));
	}
	if (isDumpRun() && _flightVideo->frameNumber() % 40 == 1)
		_pendingFlightDump = Common::String::format("cd-flight-mnt%d-%u", _mntClip + 1, _flightVideo->frameNumber());
}

void GameScreen::setVideoSkyPalette() {
	Common::Array<byte> skyData;
	if (_resources.load("SKYDN.HSQ", skyData)) {
		Sprite sky(_system, skyData);
		sky.setPaletteRecord(8 + skyPalette());
	}
}

void GameScreen::stopCdFlightView() {
	delete _flightVideo;
	_flightVideo = nullptr;
	_mntClip = -1;
}

void GameScreen::playArrivalVideo(byte placeType) {
	// travel_arrival_landing_sequence (seg000:488a) on the CD: the approach
	// clip of the place kind to its end (a tap skips it), after which the
	// room keeps its last picture as the backdrop.
	const char *name = World::arrivalVideo(placeType);
	Common::Array<byte> video;
	if (!_resources.load(name, video))
		return;
	if (_world.dos() && _sky.steps)
		setSkyPalette(true); // the old light goes on into the clip (388d)
	else
		setVideoSkyPalette();
	HnmPlayer player(_system);
	const HnmPlayer::Result r = player.play(video, name);
	_log.line(Common::String::format("Travel: %s approach clip (result %d)", name, (int)r));
	if (r == HnmPlayer::kQuit)
		_quitRequested = true;
	_panel.applyPalette();
}

// ---- The open desert ---------------------------------------------------------------

void GameScreen::landInDesert() {
	_desert = true;
	_walking = false;
	if (!_landAtSet) {
		// No landing point given: the landscape around the current place.
		const Location l = _world.location(_world.currentLocation());
		_walkLng = l.longitude;
		_walkLat = l.latitude;
		_walkFine = 0;
	}
	_landAtSet = false;
	_harvesterView = 0;
	_mode = kRoom;
	_menu = kMenuNone;
	_commList = -1;
	_orniFrame = 0;
	updateRoomVars();
	_log.line("Desert: Paul lands in the open desert");
	debugSetScene("desert");
	drawRoom();
	dumpScreen(_system, "desert");
	_idleStart = _system->getMillis();
}

void GameScreen::drawDesert() {
	// The sky over the sand and the landscape around the landing point
	// (desert.cpp). The ornithopter beside Paul is not drawn: TAKE AN
	// ORNITHOPTER stands for its hotspot.
	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
	_panel.applyPalette();
	if (_world.amiga()) {
		// The executable draws DUNES3 pieces here (code 0x5094, not ported):
		// the sky gradient over the time of day's sand colour.
		_surface.fillRect(Common::Rect(0, 0, 320, 78), 1);
		_surface.fillRect(Common::Rect(0, 78, 320, 152), 2);
		amigaSkyPalette(_system, _resources, _state.w(GameState::kGameTime), true);
		amigaSkyGradient(*_surface.surfacePtr());
	} else {
		Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
		if (_world.dos() && !_world.floppy()) {
			drawCdDesert(view);
		} else {
			drawSky(_system, _resources, view, kSkyNarrow, 320, skyPalette(), true);
			setSkyPalette(false); // the hour's light, or the running blend (floppy 3b13)
			_surface.fillRect(Common::Rect(0, 77, 320, 152), 0xbf); // floppy 3AF8: the sand from y 77
			drawLandscape(view, _walkLng, _walkLat, 0, _walkLng, false);
		}
		if (_world.dos())
			drawDesertHarvesters(view);
	}
	const byte black[3] = { 0, 0, 0 };
	_system->getPaletteManager()->setPalette(black, 0, 1);
	_viewOk = true;
}

void GameScreen::drawCdDesert(Graphics::Surface &view) {
	// draw_room_scene's open desert on the CD (37b2 -> 37eb -> 380c): no
	// landscape is built, a painted picture is chosen from the position
	// and drawn under SKYDN's record of the hour. ds:1150 is the place
	// Paul last arrived at or left.
	const Location p = _world.location(_world.currentLocation());
	// ds:1972 and ds:1977: the pictures of that place and their number by
	// its kind (sietch DS0-4, palace DP1 DP0 DP2 DP3, village VILn and
	// DV1-4, fortress DF1-4, Harkonnen palace DH0-3).
	uint base = 0x84, count = 4;
	if (p.type <= Location::kSietchMax) {
		base = 0x3c;
		count = 5;
	} else if (p.type == Location::kPalace) {
		base = 0x72;
	} else if (p.isVillage()) {
		base = 0x7f;
		count = 5;
	} else if (p.isFortress()) {
		base = 0x76;
	}
	// 3820-3845: due north or south of that place (its longitude, any
	// latitude) its picture number is the fine latitude (ds:7).
	uint id;
	if (_walkLng == p.longitude && _walkFine < count) {
		id = base + _walkFine;
		if (id == 0x7f)
			id = 0x7a + MIN<uint>(p.firstName >> 1, 5);
	} else {
		// 384a-388a: by a hash of the position, the green pictures
		// (VG01-VG10) where the place is marked exhausted or one of the
		// four cells around holds sprouts, else the dunes (DN20-DN38).
		bool green = (p.status & 1) != 0;
		const int cell = _world.mapCell(_walkLng, _walkLat);
		const Common::Array<byte> &m = _world.map();
		for (int at = cell - 1; cell >= 0 && at <= cell + 2; ++at)
			if (at >= 0 && (uint)at < m.size() && (m[at] & 0x30) == 0x10)
				green = true;
		const uint16 hash = (uint16)(((((uint)(byte)_walkLat << 8) | _walkFine) ^ _walkLng) + 1);
		id = green ? 0x88 + hash % 10 : 0x42 + hash % 19;
	}
	// The CD's resource table (ds:31ff) names these ids.
	Common::String name;
	if (id >= 0x88)
		name = Common::String::format("VG%02u.HSQ", id - 0x87);
	else if (id >= 0x84)
		name = Common::String::format("DH%u.HSQ", id - 0x84);
	else if (id >= 0x80)
		name = Common::String::format("DV%u.HSQ", id - 0x7f);
	else if (id >= 0x7a)
		name = Common::String::format("VIL%u.HSQ", id - 0x79);
	else if (id >= 0x76)
		name = Common::String::format("DF%u.HSQ", id - 0x75);
	else if (id >= 0x72)
		name = Common::String::format("DP%u.HSQ", id == 0x72 ? 1 : id == 0x73 ? 0 : id - 0x72);
	else if (id >= 0x42)
		name = Common::String::format("DN%u.HSQ", id - 0x42 + 20);
	else
		name = Common::String::format("DS%u.HSQ", id - 0x3c);
	setSkyPalette(true);
	Common::Array<byte> data;
	if (!_resources.load(name.c_str(), data)) {
		_log.line(Common::String::format("Desert: %s missing", name.c_str()));
		return;
	}
	Sprite still(_system, data);
	still.setPalette(); // only the VG pictures carry colours of their own
	still.drawFrame(0, &view, 0, 0);
	const Common::String what = Common::String::format("Desert: picture %s", name.c_str());
	if (what != _lastBackdrop) {
		_lastBackdrop = what;
		_log.line(what);
	}
}

void GameScreen::drawDesertHarvesters(Graphics::Surface &view) {
	// CD 4d06 (floppy 56de), the last draw of the open desert. ds:1150's
	// place, walked south from on its own longitude and row: a parked
	// harvester for as many fine steps as it has spare harvesters (byte
	// 0x14; MOIS.HSQ animation 1 at x = 5 + 4 fine, y 41), and on the
	// first of them, one for each troop mining spice there with a
	// harvester (4ded: occupation 0, equipment 0x80), it works
	// (animation 0, a picture every 0x10 ticks, sound 5).
	_harvesterRect = Common::Rect();
	_state.setB(0xf6, 0);
	// The original starts the sound and the animation when it draws the
	// desert view. The engine draws the same view again for each page of a
	// talk and the like, so only a new view starts them here.
	const uint64 startedAt = _harvesterView;
	_harvesterView = 0;
	const Location p = _world.location(_world.currentLocation());
	if (!p.harvesters || _walkLng != p.longitude || (byte)_walkLat != (byte)p.latitude || _walkFine > p.harvesters)
		return;
	Common::Array<byte> data;
	if (!_resources.load("MOIS.HSQ", data))
		return;
	Sprite harvester(_system, data);
	harvester.setPalette(); // the floppy's sheet carries colours 113-127
	const int x = 5 + 4 * _walkFine, y = 41;
	_state.setB(0xf6, 1);
	harvester.drawAnimationFrame(1, 0, &view, x, y);
	uint mining = 0;
	Common::Array<uint> ids;
	_world.troopsAt(_world.currentLocation(), ids);
	for (uint i = 0; i < ids.size(); ++i) {
		const Troop t = _world.troop(ids[i]);
		if (t.occupation == Troop::kSpiceMining && (t.equipment & 0x80))
			++mining;
	}
	_log.line(Common::String::format("Desert: a harvester at step %u (%u spare, %u mining)%s", _walkFine, p.harvesters, mining,
			_walkFine <= mining ? ", working" : ""));
	Common::Rect rect;
	if (_walkFine > mining || !harvester.animationRect(rect))
		return;
	_harvesterRect = rect;
	_harvesterRect.translate(x, y);
	_harvesterRect.clip(Common::Rect(0, 0, view.w, view.h));
	_harvesterUnder.resize(320 * 152);
	for (int row = 0; row < 152; ++row)
		memcpy(_harvesterUnder.data() + row * 320, view.getBasePtr(0, row), 320);
	_harvesterView = ((uint64)(_world.currentLocation() + 1) << 40) | ((uint64)_walkLng << 24) |
			((uint64)(uint16)_walkLat << 8) | _walkFine;
	if (_harvesterView == startedAt)
		return;
	_harvesterFrame = 0;
	_harvesterNext = _system->getMillis() + 80;
	_log.line("Desert: the harvester's sound starts");
	if (!fastCapture() && _resources.load(_world.floppy() ? "SD5.HSQ" : "SN5.VOC", data)) {
		_harvesterSound.playVOC(data);
	}
}

void GameScreen::updateDesertHarvester(uint32 now) {
	// 4bb9: the saved view back under the harvester, then its next picture.
	if (_harvesterRect.isEmpty() || !_desert || _mode != kRoom || _menu != kMenuNone || _commList >= 0 ||
			(int32)(now - _harvesterNext) < 0)
		return;
	Common::Array<byte> data;
	if (!_resources.load("MOIS.HSQ", data))
		return;
	Sprite harvester(_system, data);
	const uint count = harvester.animationFrameCount(0);
	if (!count)
		return;
	_harvesterNext = now + 80;
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	for (int row = _harvesterRect.top; row < _harvesterRect.bottom; ++row)
		memcpy(view.getBasePtr(_harvesterRect.left, row), _harvesterUnder.data() + row * 320 + _harvesterRect.left,
				_harvesterRect.width());
	harvester.drawAnimationFrame(0, (uint16)(_harvesterFrame++ % count), &view, 5 + 4 * _walkFine, 41);
	_panel.drawHead(_surface); // its top rows lie in the view
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
	_system->updateScreen();
}

// ---- Vision messages ---------------------------------------------------------------

void GameScreen::waitForFirstDream() {
	// 2e8c-2eb9 (CD 2ba1-2bce): the first vision adds 0x3b6 ticks to the last
	// input's time, so the idle count stands at 0x32, and the desert waits,
	// taking no input, until the dream at 0x1c2 (400 ticks, 2 s), with the
	// fine and medium glance on the way (floppy 2e62-2e73, CD 2b77-2b8d).
	_log.line("Vision: the first dream comes in 400 ticks");
	const uint32 start = _system->getMillis();
	beginBlockingInput();
	while (!_quitRequested) {
		const uint32 ticks = 0x32 + (_system->getMillis() - start) * 1000u / 4993u;
		if (ticks >= 0x1c2)
			break;
		if (!_world.amiga() && ticks < 0x96)
			playVisionGlance(false);
		else if (!_world.amiga() && ticks >= 0xfa && ticks < 0x15e)
			playVisionGlance(true);
		else
			waitPanelTransition(5);
	}
	endBlockingInput();
}

void GameScreen::checkIdle(uint32 now, bool pendingFoldCallback) {
	// idle_room_message_check (seg000:2b2a), run while the room waits. A
	// harness run keeps its clock (and so the messages) stopped unless it
	// plays in real time (dune_real_time).
	if ((isDumpRun() && !dumpEveryMillis()) || isDuneFastHarness() || _mode != kRoom || _sceneActive || _commList >= 0 || _ending || _menu != kMenuNone) {
		_idleStart = now;
		return;
	}
	// Floppy d532/d26e-d287 refreshes the idle stamp on every input poll
	// while either mouse button remains down, not just on its initial edge;
	// the DOS CD does too (CD db4c, d87d).
	if (!pendingFoldCallback && _world.dos() && duneMouseButtonsHeld()) {
		_idleStart = now;
		return;
	}
	const uint32 idle = now - _idleStart;
	const byte phase = _state.b(GameState::kPhase);
	// The native chapter-17 trace establishes only the absent-sender fine
	// glance immediately after a panel fold, before the next mouse poll.
	// Leave the first-vision path and other callbacks to the normal loop.
	if (pendingFoldCallback && phase <= 0x14)
		return;
	if (phase < 0x14)
		return;
	if (phase == 0x14) {
		// loc_02ba1: alone in the desert, the first vision.
		if (_desert && !_state.w(GameState::kPersonsWith) && idle >= kIdleFirstVisionMillis) {
			_world.firstVision();
			runPhaseTriggers();
			if (_world.dos())
				waitForFirstDream();
			_idleStart = _system->getMillis();
			presentVision(true);
		}
		return;
	}
	if (!_world.visionCount())
		return;
	uint16 id, location;
	_world.vision(0, id, location);
	const byte sender = id >> 8;
	// seg000:2ad8: the sender in the room delivers it; a troop chief's
	// (sender 0x0f) only at the place the message is about (ds:114e).
	const bool present = sender < 16 && ((_state.w(GameState::kPersonsInRoom) >> sender) & 1) &&
						 (sender != 0x0f || (!_desert && location == _world.placeOffset(_world.currentLocation())));
	// In a battle (ds:2b) an absent sender's dream comes at once, after the
	// same 0x32 ticks as a speaker's words (CD 2b70-2b75, floppy 2e5b-2e60),
	// without a glance.
	const bool battle = _world.dos() && !_world.amiga() && !_world.segaCd() && _state.b(0x2b);
	if (pendingFoldCallback && (present || battle || idle < (0x32u * 4993u + 999u) / 1000u ||
			idle >= (0x96u * 4993u + 999u) / 1000u))
		return;
	if (present && idle >= kIdleSpeakerMillis)
		presentVision(false);
	else if (idle >= kIdleDreamMillis || (!present && battle && idle >= kIdleSpeakerMillis))
		presentVision(true);
	else if (_world.dos() && !_world.amiga() && !_world.segaCd() && !duneDemoActive() && !battle) {
		// Floppy 2e15-2eba, CD 2b77-2b9e: the absent speaker's first and
		// second idle windows repeatedly call VGA effects 0x28 and 0x26.
		// Legacy REC/DEM timing has different mouse semantics; leave it
		// unchanged for now.
		if (idle >= (0x32u * 4993u + 999u) / 1000u && idle < (0x96u * 4993u + 999u) / 1000u)
			playVisionGlance(false);
		else if (idle >= (0xfau * 4993u + 999u) / 1000u && idle < (0x15eu * 4993u + 999u) / 1000u)
			playVisionGlance(true);
	}
}

void GameScreen::presentVision(bool dream) {
	// present_vision_message (seg000:2b00): the fixed block, DIALOGUE
	// character 16 topic 4, with vision_message_type_ds_ea = the id's low
	// byte selecting the sentence and the sender as the speaker; or the dream
	// (seg000:2bd2) over VIS.HSQ.
	if (!_world.visionCount())
		return;
	uint16 id, location;
	_world.vision(0, id, location);
	_world.dequeueVision();
	const bool mosaicEntry = dream && dreamMosaic();
	Common::Array<byte> oldFrame;
	byte oldPalette[256 * 3], newPalette[256 * 3];
	if (mosaicEntry) {
		grabScreen(oldFrame);
		_system->getPaletteManager()->grabPalette(oldPalette, 0, 256);
		_deferDreamPresentation = true;
	}
	const byte sender = id >> 8;
	if (!dream)
		_world.purgeVisions(sender, location); // loc_03542: delivered in person
	_state.setB(World::kVisionType, (byte)id);
	_log.line(Common::String::format("Vision: message %#x (%s)", id, dream ? "dream" : "in person"));
	_visionDream = dream;
	_dreamTroop = 0;
	_dreamPlace = -1;
	// The message's place is staged for the conditions (331e: 2b09 in
	// person, 2c1d in the dream); the dream also names it for the text codes
	// 0x81/0x82 (2c20 -> 2e98: "There are saboteurs here in \x81-\x82!") and
	// leaves the names so. In person the staged place is put back (2b25).
	const int where = _world.placeIndex(location);
	_linePlace = where; // ds:47e6: the message's place
	if (where >= 0) {
		_world.stageLocationForConditions((uint)where);
		if (dream) {
			const Location l = _world.location((uint)where);
			_state.setW(_state.nameTable + 2, l.firstName);
			_state.setW(_state.nameTable + 4, (uint16)(12 + l.lastName));
			_dreamPlace = where;
		}
	}
	if (dream) {
		// 2c23-2c43 (floppy 2eed-2f0d): a report from a Fremen (sender 0x0e
		// or 0x0f) comes from the troop at the message's place, the place
		// record's byte 9 (troop 3 for message 0x0e), whose chief's head
		// speaks it (lip-sync 0x0e, fremen1_troop_ptr).
		if (sender >= World::kFremen && where >= 0) {
			const uint troop = (byte)id == 0x0e ? (uint)World::kProspectorTroop : _world.location((uint)where).troop;
			if (troop)
				_dreamTroop = troop;
		}
		// vision_dream_backdrop (CD 2c9a) sets ds:E8 = 0 and draws it with the
		// clouds; the floppy's (2f54) leaves the head as it is.
		if (!_world.floppy()) {
			_state.setB(GameState::kHeadIndex, 0);
			_panel.setHeadIndex(0);
		}
		_dreamStart = _dreamSeen = _system->getMillis();
		// wait_interruptable (CD 2c60: 0xbb8 ticks; floppy 2f25: 0x7d0), 200.3 Hz.
		_dreamUntil = _dreamStart + (_world.floppy() ? 0x7d0u : 0xbb8u) * 4993u / 1000u;
		_dreamPaletteValid = false;
		_dreamStep = 0xffff;
		_log.line(Common::String::format("Vision: the dream, troop %u, place %d, %u ms", _dreamTroop, _dreamPlace,
				_dreamUntil - _dreamStart));
	}
	presentLine(MIN<uint>(sender, World::kFremenChief), 16, 4, 0, kTalkVision);
	if (mosaicEntry) {
		_deferDreamPresentation = false;
		if (_mode == kTalk && _visionDream && !_quitRequested) {
			_system->getPaletteManager()->grabPalette(newPalette, 0, 256);
			playDreamMosaic(oldFrame, oldPalette, newPalette, true);
			// The original begins its interruptible dream hold after effect 6.
			_dreamStart = _dreamSeen = _system->getMillis();
			_dreamUntil = _dreamStart + (_world.floppy() ? 0x7d0u : 0xbb8u) * 4993u / 1000u;
			dumpScreen(_system, Common::String::format("talk-%u", _talkPage).c_str());
		} else if (_mode == kTalk && !_quitRequested) {
			// An unmatched vision can synchronously start a scene whose first
			// operation opens another conversation. Its drawTalk() ran while
			// presentation was deferred; display that conversation now.
			drawTalk();
		}
	}
	// 2c4a: the dream's line is said once its picture is up (presentLine
	// prepared it, and startPreparedVoice held it back for the mosaic).
	if (_mode == kTalk && !_quitRequested)
		startPreparedVoice();
	if (where >= 0 && !dream)
		_world.stageLocationForConditions(_world.currentLocation());
	_state.setB(World::kVisionType, 0xff);
	_idleStart = _system->getMillis();
}

// ---- The Emperor's ending -------------------------------------------------------------

bool GameScreen::endingMenu() const {
	// The game-over routine (floppy 10e7, CD 0d8e) serves every pending death
	// (2 shot down, 3 the Water of Life, 4 shot on arrival, 6 killed in
	// battle, 7 the Emperor's patience): the caption is COMMAND code + 0xae
	// (CD 0xba, one-based), the head DS:28b5[code] (CD ds:225d), the menu
	// DS:270c (CD ds:20a2, with a fourth row, " WHAT ? ").
	if (!_ending || !_world.dos())
		return false;
	switch (_endingCode) {
	case 2:
	case 3:
	case 4:
	case 6:
	case 7:
		return true;
	default:
		return false;
	}
}

int GameScreen::endingRowAt(int x, int y) const {
	// Native accepted (228,162) while the normal panel's right edge is
	// exclusive. Extend only the game-over menu; other edge coordinates
	// and other rows at x=228 have not been independently measured.
	if (x == 228)
		x = 227;
	int row = -1, arrow = -1;
	return _panel.hitTest(x, y, row, arrow) == Panel::kActionCommand ? row : -1;
}

void GameScreen::playEndingVideo(const char *name) {
	Common::Array<byte> video;
	HnmPlayer player(_system);
	if (!_resources.load(name, video) || !player.begin(video)) {
		headDown("game over");
		return;
	}
	_log.line(Common::String::format("Ending: %s", name));
	// The video's palette chunks set only their own ranges; the panel keeps
	// its colours.
	byte keep[256 * 3], colours[256 * 3];
	_system->getPaletteManager()->grabPalette(keep, 0, 256);
	bool fast = fastCapture() || isDuneFastHarness() || isRecording() ||
			(ConfMan.hasKey("dune_speedrun") && !ConfMan.hasKey("dune_speedrun_watch"));
	uint frames = 0;
	while (!_quitRequested && player.step()) {
		memcpy(colours, keep, sizeof(colours));
		player.mergePalette(colours);
		for (int y = 0; y < 152; ++y)
			memcpy(_surface.getBasePtr(0, y), player.screen() + 320 * y, 320);
		_system->getPaletteManager()->setPalette(colours, 0, 256);
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
		_system->updateScreen();
		if (++frames == 1)
			headDown("game over"); // bp = 181e
		if (fast)
			continue;
		_system->delayMillis(83);
		Common::Event event;
		while (pollDuneEvent(_system, event)) {
			if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
				_quitRequested = true;
			else if (event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_KEYDOWN)
				fast = true; // a tap goes to the last picture
		}
	}
	if (!frames)
		return;
	_endingPicture.resize(320 * 152);
	for (int y = 0; y < 152; ++y)
		memcpy(_endingPicture.data() + 320 * y, _surface.getBasePtr(0, y), 320);
	_endingColours = Common::Array<byte>(colours, sizeof(colours));
	_log.line(Common::String::format("Ending: %s shown, %u frames", name, frames));
}

void GameScreen::playDeathAnimation(bool reverse) {
	Common::Array<byte> sheets[3];
	static const char *const kSheets[3] = { "DEATH1.HSQ", "DEATH2.HSQ", "DEATH3.HSQ" };
	for (uint i = 0; i < 3; ++i)
		if (!_resources.load(kSheets[i], sheets[i]))
			return;
	// The frames' table is DEATH1's last sheet entry (CS:11e2-11f7): a record
	// of 32 bytes a frame, up to five (sprite, x, y) triples ended by 0xffff.
	const Common::Array<byte> &first = sheets[0];
	const uint sheetTable = first.size() >= 2 ? READ_LE_UINT16(first.data()) : 0;
	if (sheetTable + 2 > first.size())
		return;
	const uint tableSize = READ_LE_UINT16(first.data() + sheetTable);
	if (tableSize < 2 || sheetTable + tableSize > first.size())
		return;
	const uint entry = sheetTable + READ_LE_UINT16(first.data() + sheetTable + tableSize - 2);
	if (entry + 4 > first.size())
		return;
	const uint length = MIN<uint>(READ_LE_UINT16(first.data() + entry + 2), first.size() - entry - 4);
	const byte *records = first.data() + entry + 4;

	// The hour's sky (3b13, its panel colours too) and DEATH1's frame 0 at
	// (0, 44) stay behind every frame.
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	drawSky(_system, _resources, view, kSkyNarrow, 320, skyPalette(), true);
	{
		Sprite death(_system, first);
		death.setPalette();
		death.drawFrame(0, &view, 0, 44);
	}
	Common::Array<byte> backdrop(320 * 152);
	for (int y = 0; y < 152; ++y)
		memcpy(backdrop.data() + 320 * y, view.getBasePtr(0, y), 320);

	bool fast = fastCapture() || isDuneFastHarness() || isRecording() ||
			(ConfMan.hasKey("dune_speedrun") && !ConfMan.hasKey("dune_speedrun_watch"));
	// 25 frames of 0x42 ticks of the 200 Hz timer; back from the 24th of them,
	// 0x0a ticks each (CS:120a-1236).
	const uint count = reverse ? 24 : 25;
	_log.line(Common::String::format("Ending: the death animation, %u frames%s", count, reverse ? " backwards" : ""));
	for (uint step = 0; step < count && !_quitRequested; ++step) {
		const uint frame = reverse ? count - 1 - step : step;
		const uint32 start = _system->getMillis();
		for (int y = 0; y < 152; ++y)
			memcpy(view.getBasePtr(0, y), backdrop.data() + 320 * y, 320);
		Sprite sheet(_system, sheets[frame < 5 ? 0 : frame < 11 ? 1 : 2]);
		sheet.setPalette();
		for (uint at = 32 * frame; at + 6 <= length && at < 32 * frame + 30; at += 6) {
			const uint sprite = READ_LE_UINT16(records + at);
			if (sprite == 0xffff)
				break;
			sheet.drawFrame((uint16)sprite, &view, (int16)READ_LE_UINT16(records + at + 2),
					(int16)READ_LE_UINT16(records + at + 4));
		}
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 152);
		_system->updateScreen();
		if (step == 12)
			dumpScreen(_system, reverse ? "death-back" : "death");
		if (fast)
			continue;
		const uint32 hold = (reverse ? 0x0a : 0x42) * 4993 / 1000;
		Common::Event event;
		while (!fast && !_quitRequested && _system->getMillis() - start < hold) {
			while (pollDuneEvent(_system, event)) {
				if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
					_quitRequested = true;
				else if (event.type == Common::EVENT_LBUTTONDOWN || event.type == Common::EVENT_KEYDOWN)
					fast = true; // a tap goes to the last picture
			}
			_system->delayMillis(5);
		}
	}
	if (reverse)
		return;
	_endingPicture.resize(320 * 152);
	for (int y = 0; y < 152; ++y)
		memcpy(_endingPicture.data() + 320 * y, view.getBasePtr(0, y), 320);
	_endingColours.resize(256 * 3);
	_system->getPaletteManager()->grabPalette(_endingColours.data(), 0, 256);
}

void GameScreen::leaveGameOver() {
	// CS:b28d -> 1199 (also RESTART, 1197) and CD b3b0 -> 0e49: a game left
	// by a new one or a saved one runs its picture first; the game's own song
	// comes back with the game.
	stopVoice("game over left");
	if (_world.floppy())
		playDeathAnimation(true);
	else
		playEndingVideo("DEAD2.HNM");
	_endingPicture.clear();
}

void GameScreen::emperorEnding() {
	// pending_room_screen_request 7 (seg000:215f): COMMAND "As Paul Atreides
	// failed to respond to my spice demands..." and the game is over.
	// CD 0d8e: while a sender is on the receiver the ending waits.
	if (_world.dos() && !_world.floppy() && _mode == kTalk && _talkKind == kTalkComm) {
		if (!_endingWaits)
			_log.line("Story: the ending waits for the receiver to close");
		_endingWaits = true;
		return;
	}
	_endingWaits = false;
	_ending = true;
	if (endingMenu()) {
		_menu = kMenuNone;
		_endingHoverRow = -2;
	}
	_log.line(Common::String::format("Story: the ending \"%s...\"", _endingText.c_str()));
	// The game time becomes 0x16c5 (day 365 on the panel, sky record 17)
	// before the plate is drawn (floppy 110e, CD 0dbc). The CD then plays
	// DEAD.HNM with the head going down as its first frame shows (0dc2 ->
	// 0e66 -> 0e6c, bp = 181e); the floppy's has no such call.
	if (endingMenu())
		_state.setW(GameState::kGameTime, 0x16c5);
	if (endingMenu()) {
		stopVoice("game over"); // nothing sounds on into the death
		// The music turns to the death's song (CS:11c7 -> ad2d, CD 0e66 ->
		// ad5e: table entry 0x0d is song 3), if music plays at all. The
		// original fades the old one out first; the engine does not.
		Common::Array<byte> song;
		if (_musicOn && _music && _resources.load("WORMSUIT.HSQ", song) && _music->play(song))
			_log.line("Music: WORMSUIT.HSQ started");
		_endingPicture.clear();
		if (_world.floppy())
			playDeathAnimation(false);
		else
			playEndingVideo("DEAD.HNM");
	} else if (!_world.floppy()) {
		headDown("game over");
	}
	drawEnding();
	if (endingMenu())
		startEndingVoice(); // 0e1f: the caption is said once the plate is drawn
	dumpScreen(_system, "emperor-ending");
	if (_endingText.empty() && !endingMenu() && ConfMan.hasKey("dune_exit_after_ending")) {
		const uint seconds = (uint)MAX(0, ConfMan.getInt("dune_exit_after_ending"));
		const uint32 until = _system->getMillis() + seconds * 1000;
		while (_system->getMillis() < until && !_quitRequested) {
			Common::Event event;
			while (pollDuneEvent(_system, event))
				if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
					_quitRequested = true;
			_system->updateScreen();
			_system->delayMillis(10);
		}
		_log.line("Recording: final credits shown; closing the game for file finalization");
		_quitRequested = true;
	}
}

void GameScreen::drawEnding() {
	_surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
	_panel.applyPalette();
	if (_endingText.empty() && !endingMenu()) {
		// The final credits (seg000:167c): the cast, COMMAND "Paul Atreides"
		// on. (The original shows each over its own scene.)
		// The cast runs from "Paul Atreides" to "Liet Kynes" (COMMAND
		// 0x122-0x12e on the CD); the search is by the last, unique, name.
		const uint16 kynes = _panel.findCommand("Liet Kynes");
		const uint16 first = kynes != 0xffff && kynes >= 12 ? (uint16)(kynes - 12) : 0xffff;
		int y = 20;
		for (uint16 id = first; first != 0xffff && id < first + 13; ++id, y += 11) {
			const Common::String name = _panel.commandString(id);
			_panel.drawText(_surface, name.c_str(), 160 - (int)_panel.textWidth(name.c_str(), false) / 2, y,
					Panel::kLightColour, false);
		}
		debugOverlay(*_surface.surfacePtr());
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
		_system->updateScreen();
		return;
	}
	if (endingMenu()) {
		// The plate: the speaker's window (20,3)-(81,64) with two head
		// frames, the COMMAND caption beside it in ink 240, and the panel
		// menu. Behind it the floppy has the sky record of the ending clock
		// and the dunes, the CD DEAD.HNM's last picture.
		if (_endingPicture.size() == 320 * 152) {
			for (int y = 0; y < 152; ++y)
				memcpy(_surface.getBasePtr(0, y), _endingPicture.data() + 320 * y, 320);
			_system->getPaletteManager()->setPalette(_endingColours.data(), 0, 256);
		} else if (_world.floppy()) {
			// The death animation's files were missing: its still backdrop.
			drawSky(_system, _resources, *_surface.surfacePtr(), kSkyNarrow, 320, skyPalette(), true);
			Common::Array<byte> deathData;
			if (_resources.load("DEATH1.HSQ", deathData)) {
				Sprite death(_system, deathData);
				death.setPalette();
				death.drawFrame(0, _surface.surfacePtr(), 0, 44);
			}
		}
		// Fill 242 and frame 253 for every ending (floppy 113d, CD 0deb).
		_surface.fillRect(Common::Rect(21, 4, 80, 63), 242);
		_surface.frameRect(Common::Rect(20, 3, 81, 64), 253);
		static const char *const kEndingSheets[] = {
			nullptr, nullptr, "HARK.HSQ", "STIL.HSQ", "FEYD.HSQ", nullptr, "BARO.HSQ", "EMPR.HSQ"
		};
		const char *sheetName = kEndingSheets[_endingCode];
		Common::Array<byte> headData;
		if (sheetName && _resources.load(sheetName, headData)) {
			Sprite head(_system, headData);
			head.setPalette();
			const byte black[3] = { 0, 0, 0 };
			_system->getPaletteManager()->setPalette(black, 0, 1);
			// The third frame from the end and the one after it (floppy
			// 1162/1167, CD 0e13/0e18).
			const uint frames = head.frameCount();
			if (frames > 3) {
				head.drawFrame((uint16)(frames - 3), _surface.surfacePtr(), 21, 4);
				head.drawFrame((uint16)(frames - 2), _surface.surfacePtr(), 21, 4);
			}
		}
		// The sheets above wrote their own colours at 240-254; the plate's
		// panel tail is the sky record's (240 is the caption ink), restored
		// as set_sky_palette leaves it.
		{
			byte rgb6[256 * 3];
			if (!_world.floppy()) {
				if (_endingColours.size() == 256 * 3)
					_system->getPaletteManager()->setPalette(_endingColours.data() + 240 * 3, 240, 15);
			} else if (loadSkyRecord(skyPalette(), false, rgb6)) {
				byte tail[15 * 3];
				for (uint i = 0; i < 15 * 3; ++i) {
					const byte v = rgb6[240 * 3 + i];
					tail[i] = (byte)(v << 2 | v >> 4);
				}
				_system->getPaletteManager()->setPalette(tail, 240, 15);
			}
		}
		// 112e passes code + 0xae to the native one-based COMMAND getter;
		// Panel::commandString uses zero-based indexes. Selecting by code
		// also works when the visible text is not English.
		// The CD's table is 0xba + code (0ddc).
		const uint16 captionId = (uint16)(_endingCode + (_world.floppy() ? 0xad : 0xb9));
		if (!_panel.commandString(captionId).empty()) {
			// The caption setter (seg000:9583/caf9) breaks at '\r', wraps at
			// 200 px from x=88 (right edge 288), advances a space by the
			// font width plus 2, and justifies every wrapped line but a
			// paragraph's last: measured on the retained native frame.
			const Common::String text = _panel.commandString(captionId);
			int y = 13;
			uint paraStart = 0;
			for (uint at = 0; at <= text.size(); ++at) {
				if (at != text.size() && text[at] != '\r')
					continue;
				const Common::String para = text.substr(paraStart, at - paraStart);
				paraStart = at + 1;
				Common::Array<Common::String> words;
				for (uint w = 0; w < para.size();) {
					while (w < para.size() && para[w] == ' ')
						++w;
					uint e = w;
					while (e < para.size() && para[e] != ' ')
						++e;
					if (e > w)
						words.push_back(para.substr(w, e - w));
					w = e;
				}
				Common::Array<Common::Array<Common::String>> lines;
				Common::Array<Common::String> line;
				int lineWidth = 0;
				for (uint w = 0; w < words.size(); ++w) {
					const int wordWidth = _panel.textWidth(words[w].c_str(), false);
					const int joined = line.empty() ? wordWidth : lineWidth + 6 + wordWidth;
					if (!line.empty() && joined > 200) {
						lines.push_back(line);
						line.clear();
						lineWidth = 0;
					}
					lineWidth = line.empty() ? wordWidth : lineWidth + 6 + wordWidth;
					line.push_back(words[w]);
				}
				if (!line.empty())
					lines.push_back(line);
				for (uint l = 0; l < lines.size(); ++l, y += 10) {
					int advance = 0;
					for (uint w = 0; w < lines[l].size(); ++w)
						advance += _panel.textWidth(lines[l][w].c_str(), false) + (w ? 6 : 0);
					const bool justify = l + 1 < lines.size();
					const int gaps = lines[l].size() > 1 ? (int)lines[l].size() - 1 : 0;
					const int slack = justify && gaps > 0 ? 200 - advance : 0;
					int x = 88;
					for (uint w = 0; w < lines[l].size(); ++w) {
						_panel.drawText(_surface, lines[l][w].c_str(), x, y, 240, false);
						x += _panel.textWidth(lines[l][w].c_str(), false);
						if (w + 1 < lines[l].size())
							x += 6 + (gaps > 0 ? slack / gaps + ((int)w < slack % gaps ? 1 : 0) : 0);
					}
				}
			}
		}
		RowAction actions[Panel::kCommandRows];
		int arguments[Panel::kCommandRows] = { 0, 0, 0, 0, 0 };
		uint16 commands[Panel::kCommandRows];
		uint count = 0;
		auto add = [&](RowAction action, const char *label) {
			const uint16 rowId = _panel.findCommand(label);
			if (rowId != 0xffff && count < Panel::kCommandRows) {
				actions[count] = action;
				commands[count++] = rowId;
			}
		};
		if (_menu == kMenuLoad) {
			setSaveMenuRows();
		} else if (_menu == kMenuQuit) {
			add(kRowConfirmExit, "YES I WANT TO EXIT GAME");
			add(kRowCancelExit, _panel.findCommand("NO I WISH TO CONTINUE") != 0xffff ? "NO I WISH TO CONTINUE"
					: "NO I DON'T WANT TO FINISH");
			setRows(actions, arguments, commands, count);
		} else {
			add(kRowRestart, "RESTART GAME");
			add(kRowLoadMenu, "LOAD GAME");
			add(kRowExitGame, "EXIT GAME");
			if (!_world.floppy())
				add(kRowWhat, "\" WHAT ? \"");
			setRows(actions, arguments, commands, count);
		}
		const int hoverRow = touchScreen() ? -1 : endingRowAt(_talkPointer.x, _talkPointer.y);
		_endingHoverRow = hoverRow;
		_panel.setLeftPanel(Panel::kLeftBook);
		_panel.setCompanions(_world.companion(0), _world.companion(1));
		const bool exits[4] = { false, false, false, false };
		_panel.setCompassBlank(true);
		_panel.draw(_surface, exits, hoverRow, -1, day());
		_panel.setCompassBlank(false);
		const byte black[3] = { 0, 0, 0 };
		_system->getPaletteManager()->setPalette(black, 0, 1);
		debugOverlay(*_surface.surfacePtr());
		_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
		_system->updateScreen();
		return;
	}
	const uint16 id = _panel.findCommand(_endingText.c_str(), true);
	if (id != 0xffff) {
		Common::String text = _panel.commandString(id);
		for (uint i = 0; i < text.size(); ++i)
			if (text[i] == '\r')
				text.setChar(' ', i);
		Common::Array<Common::String> lines;
		_panel.wrapText(text, 280, false, lines);
		int y = 100 - (int)lines.size() * 5;
		for (uint i = 0; i < lines.size(); ++i, y += 10)
			_panel.drawText(_surface, lines[i].c_str(), 20, y, Panel::kLightColour, false);
	}
	debugOverlay(*_surface.surfacePtr());
	_system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
	_system->updateScreen();
}

// ---- FIND PROSPECTORS ---------------------------------------------------------------

void GameScreen::floppyEndingCreditsSlideshow() {
    // Floppy ending action 0x0b enters from the final battle. Release the
    // night-battle renderer before composing the room plates for the cast.
    _battle = false;
    _log.line("Credits: slideshow (16 scenes)");
    _ending = true;
    _state.setW(GameState::kPersonsInRoom, 0);
    _state.setW(GameState::kPersonsWith, 0);
    Common::Array<byte> song;
    if (_music && _resources.load("WORMSUIT.HSQ", song) && _music->play(song))
        _log.line("Credits: playing WORMSUIT.HSQ");

    // The ending loads a scene and a location record (DX and BX in the
    // original). The cast visits these sets independently of Paul's saved
    // gameplay room, companions and the current owners of the sietches.
    auto drawRoomBackdrop = [&](uint16 locationAndRoom, uint16 appearance) {
        const uint locationIndex = (appearance >> 8) - 1;
        _state.setW(GameState::kLocationAndRoom, locationAndRoom);
        _state.setW(6, appearance); // DS:06, location appearance and one-based slot.
        _state.setB(World::kCurrentScene, (byte)(locationAndRoom >> 8));
        _state.setW(GameState::kCurrentLocation, (uint16)(Location::kTableOffset + locationIndex * Location::kRecordSize));
        _room = (byte)locationAndRoom;
        refreshRooms();
        _mode = kRoom;
        _menu = kMenuNone;
        _palacePlan = false;
        _desert = false;
        _walking = false;
        _commList = -1;
        composeView(false); // The cast portrait is the sole actor in the ending plate.
    };
    // Floppy portrait HSQ sprites per scene (dune-re intro_setup_talking_head IDs
    // 0-6=Leto/Jess/Hawa/Idah/Gurn/Stil/Kyne, 7=Chan, 8=Hara, 0xa=Feyd, 0xb=Empr,
    // 0x2d=Paul). Scene 10 (Baron) uses BACK.HSQ backdrop; scene 15 handled inline.
    // Null = no portrait for that scene (blank castle, credits, Baron backdrop).
    static const char *const kEndingHeads[15] = {
        nullptr,      // 0: castle night (FINAL.HSQ frame 5)
        "PAUL.HSQ",   // 1: Paul Atreides
        "LETO.HSQ",   // 2: Duke Leto
        "JESS.HSQ",   // 3: Jessica
        "GURN.HSQ",   // 4: Gurney
        "IDAH.HSQ",   // 5: Duncan Idaho (room 0x2004; head=3=Idaho)
        "EMPR.HSQ",   // 6: Shaddam IV (Harkonnen palace; head=0x0b=Emperor)
        "HARA.HSQ",   // 7: Harah
        "HAWA.HSQ",   // 8: Thufir Hawat (room 0x2008; head=2=Hawat)
        "STIL.HSQ",   // 9: Stilgar
        "BARO.HSQ",   // 10: Baron Harkonnen (BACK.HSQ stage_26; head=9, dx=0x52)
        "FEYD.HSQ",   // 11: Feyd
        "CHAN.HSQ",   // 12: Chani
        "KYNE.HSQ",   // 13: Liet Kynes
        nullptr,      // 14: production credits scroll
    };
    static const int16 kEndingHeadDx[15] = {
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        0x52, // 10: Baron
        0x3a, // 11: Feyd
        0, 0, 0
    };
    auto drawEndingHead = [&](const char *sheetName, int16 dx, int16 dy) {
        Common::Array<byte> headData;
        if (!sheetName || !_resources.load(sheetName, headData))
            return;
        Sprite head(_system, headData);
        head.setPalette();
        const byte black[3] = { 0, 0, 0 };
        _system->getPaletteManager()->setPalette(black, 0, 1);
        if (!head.drawAnimationFrame(0, 0, _surface.surfacePtr(), dx, dy))
            head.drawFrame(0, _surface.surfacePtr(), dx, dy);
    };

    // The original DOS game rendered to a framebuffer with an 18-row top bar
    // (y=0..17 reserved), so all game content started at screen y=18. Shift the
    // surface content down by this amount before each capture so the resulting
    // PNGs match the original passive-capture layout (confirmed by DES-271).
    static const int16 kFbOffset = 18;
    auto shiftDown = [&]() {
        byte *px = static_cast<byte *>(_surface.getPixels());
        memmove(px + kFbOffset * _surface.pitch, px, (200 - kFbOffset) * (uint)_surface.pitch);
        memset(px, 0, kFbOffset * (uint)_surface.pitch);
    };
    // Caption gold: VGA register (63,55,32) × 4 as used by the original
    // DOS/DOSBox captures (DES-271 passive scene 0 pixel 167,70 = 255,223,130;
    // engine VGA-to-8bit rounds to 252,220,128). Restore this after every
    // backdrop/head palette change so caption text stays gold at kLightColour.
    byte kLightRgb[3] = { 252, 220, 128 };

    const bool playSlides = (!fastCapture() && !ConfMan.hasKey("dune_speedrun")) ||
            ConfMan.hasKey("dune_speedrun_watch");
    auto advanceRequested = [&]() {
        bool advance = false;
        Common::Event event;
        while (pollDuneEvent(_system, event)) {
            if (event.type == Common::EVENT_QUIT || event.type == Common::EVENT_RETURN_TO_LAUNCHER)
                _quitRequested = true;
            else if (event.type == Common::EVENT_KEYDOWN || event.type == Common::EVENT_LBUTTONDOWN ||
                    event.type == Common::EVENT_RBUTTONDOWN)
                advance = true;
        }
        return advance || _quitRequested;
    };
    // DOS transition 0x3a fades in three banks of 85 VGA colours, with 22
    // steps of three DAC levels, synchronized to the VGA refresh.
    auto fade = [&](bool reveal) {
        byte target[256 * 3], current[256 * 3];
        _system->getPaletteManager()->grabPalette(target, 0, 256);
        if (reveal) {
            memset(current, 0, sizeof(current));
            _system->getPaletteManager()->setPalette(current, 0, 255);
            _system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
        }
        const uint32 start = _system->getMillis();
        for (int step = 1; step <= 22 && !_quitRequested; ++step) {
            const int darken = (reveal ? 22 - step : step) * 3;
            for (int bank = 0; bank < 3 && !_quitRequested; ++bank) {
                const int first = bank * 85;
                for (int i = first * 3; i < (first + 85) * 3; ++i)
                    current[i] = MAX(0, (int)target[i] - darken * 4);
                _system->getPaletteManager()->setPalette(current + first * 3, first, 85);
                _system->updateScreen();
                // The floppy VGA driver waits on port 3DAh for each palette bank.
                const uint32 refresh = (step - 1) * 3 + bank + 1;
                const int32 delay = (int32)(start + (refresh * 1000 + 69) / 70 - _system->getMillis());
                if (delay > 0)
                    waitPumping(delay);
            }
        }
        // Fading darkens the VGA output. The next sparse sprite palette still
        // inherits the previous card's colours from the game's palette buffer.
        if (!reveal && !_quitRequested)
            _system->getPaletteManager()->setPalette(target, 0, 255);
    };
    const uint32 holdMillis = 3000; // 600 PIT ticks per original wait.
    for (uint scene = 0; scene < 16 && !_quitRequested; ++scene) {
        bool skipHold = false;
        if (playSlides)
            fade(false);
        _surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
        _panel.applyPalette();
        switch (scene) {
        case 0: {
            Common::Array<byte> data;
            if (_resources.load("FINAL.HSQ", data)) {
                Sprite final(_system, data);
                final.setPalette();
                final.drawFrame(5, _surface.surfacePtr(), 0x40, 0x34 + kFbOffset);
            }
            break;
        }
        case 1: {
            drawSky(_system, _resources, *_surface.surfacePtr(), kSkyNarrow, 320, skyPalette(), true);
            Common::Array<byte> intdsData;
            if (_resources.load("INTDS.HSQ", intdsData)) {
                Sprite intds(_system, intdsData);
                intds.setPalette();
                intds.drawFrame(0, _surface.surfacePtr(), 0, 0x3c);
            }
            shiftDown();
            break;
        }
        case 2:
            drawRoomBackdrop(0x200a, 0x0180);
            shiftDown();
            break;
        case 3:
            drawRoomBackdrop(0x2003, 0x0180);
            shiftDown();
            break;
        case 4:
            drawRoomBackdrop(0x2006, 0x0180);
            shiftDown();
            break;
        case 5:
            // dune-re 0x2004: palace room 4. DES-271 passive-027 confirms location_and_room=2004.
            drawRoomBackdrop(0x2004, 0x0180);
            shiftDown();
            break;
        case 6:
            // dune-re 0x3002: Harkonnen palace room 2. DES-271 passive-032 confirms location_and_room=3002.
            drawRoomBackdrop(0x3002, 0x0280);
            shiftDown();
            break;
        case 7:
            // dune-re 0x703: sietch type 7 (Harah), room 3.
            drawRoomBackdrop(0x0703, 0x1180);
            shiftDown();
            break;
        case 8:
            // dune-re 0x2008: palace room 8. DES-271 passive-042 confirms location_and_room=2008.
            drawRoomBackdrop(0x2008, 0x0180);
            shiftDown();
            break;
        case 9:
            // dune-re 0x802: sietch type 8 (Stilgar), room 2.
            drawRoomBackdrop(0x0802, 0x1080);
            shiftDown();
            break;
        case 10: {
            // Capture-confirmed (DES-271): Baron Harkonnen. Icon list 0165a:
            // panel 0x4004 (frame 4, flipX) at x=0, panel 0x0004 at x=236,
            // panel 0x0003 at x=83. 0x4000 flag in panel id = mirror/flipX.
            Common::Array<byte> backData;
            if (_resources.load("BACK.HSQ", backData)) {
                Sprite back(_system, backData);
                back.setPalette();
                back.drawFrame(4, _surface.surfacePtr(), 0, kFbOffset, true);
                back.drawFrame(4, _surface.surfacePtr(), 236, kFbOffset);
                back.drawFrame(3, _surface.surfacePtr(), 83, kFbOffset);
            }
            break;
        }
        case 11:
            // dune-re 0x3002: Harkonnen palace room 2. DES-271 passive-056 confirms location_and_room=3002.
            drawRoomBackdrop(0x3002, 0x0280);
            shiftDown();
            break;
        case 12:
            // dune-re 0x803: sietch type 8 (Chani), room 3.
            drawRoomBackdrop(0x0803, 0x1080);
            shiftDown();
            break;
        case 13:
            // dune-re 0x1005: sietch type 0x10 (Liet), room 5.
            drawRoomBackdrop(0x1005, 0x3f80);
            shiftDown();
            break;
        case 14: {
            // Both the opening and the winning reel use the same 44 credit sprites.
            // The winning reel is framed at framebuffer row 18, above its caption.
            Common::Array<byte> credData, intdsData;
            if (_resources.load("CREDITS.HSQ", credData) && _resources.load("INTDS.HSQ", intdsData)) {
                Sprite cred(_system, credData), intds(_system, intdsData);
                const uint32 scrollDuration = 1779 * 30;
                auto drawCreditsFrame = [&](uint32 scrollMillis) {
                    _surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
                    Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, kFbOffset, 320, 170));
                    _panel.applyPalette();
                    drawSky(_system, _resources, view, kSkyNarrow, 320, kSkyNight, true);
                    cred.setPalette();
                    intds.drawFrame(0, &view, 0, 60);
                    drawFloppyProductionCredits(cred, view, scrollMillis);
                };
                if (!playSlides) {
                    auto captureScroll = [&](int scroll, const char *name) {
                        drawCreditsFrame(scroll);
                        _surface.fillRect(Common::Rect(0, 170, 320, 200), 0);
                        _system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
                        _system->updateScreen();
                        dumpScreen(_system, name);
                    };
                    // First visible logo, music/art credits and the final legal notice,
                    // sampled 0.48 s, 19.48 s and 53.37 s into the native scroll.
                    captureScroll(480, "ending-slide-14-begin");
                    captureScroll(19480, "ending-slide-14-middle");
                    captureScroll(scrollDuration, "ending-slide-14-end");
                    drawCreditsFrame(19480);
                } else {
                    drawCreditsFrame(0);
                    fade(true);
                    const uint32 start = _system->getMillis();
                    skipHold = true;
                    // Floppy 1a87 checks clip completion after each 600-tick wait.
                    const uint32 holdEnd = ((scrollDuration + holdMillis - 1) / holdMillis) * holdMillis;
                    while (!_quitRequested) {
                        const uint32 elapsed = _system->getMillis() - start;
                        if (elapsed >= holdEnd)
                            break;
                        drawCreditsFrame(MIN(elapsed, scrollDuration));
                        _system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
                        _system->updateScreen();
                        if (advanceRequested())
                            break;
                        _system->delayMillis(16);
                    }
                    // Leave the final scroll position in _surface for the caption draw.
                    drawCreditsFrame(scrollDuration);
                }
            }
            break;
        }
        case 15: {
            Common::Array<byte> data;
            if (_resources.load("FINAL.HSQ", data)) {
                Sprite final(_system, data);
                final.setPalette();
                for (uint16 f = 0; f < 3; ++f)
                    final.drawFrame(f, _surface.surfacePtr(), 0, kFbOffset);
            }
            break;
        }
        default:
            break;
        }

        // Draw HSQ portrait sprite for floppy ending. dune-re intro_setup_talking_head
        // places each head at (0,0); scene 15 uses mirror_dual_head_setup:
        // Chani y+15, Paul x+45 (0x2d).
        Graphics::Surface picture = _surface.surfacePtr()->getSubArea(Common::Rect(0, kFbOffset, 320, 170));
        FloppyCreditHead actor, paul;
        Common::Array<byte> backdrop;
        if (playSlides && ((scene >= 1 && scene <= 13) || scene == 15)) {
            bool animated;
            if (scene == 1 || scene == 15) {
                // char_to_sprite_player selects one of nine ages and a gaunt
                // variant after a long desert walk (ds:f4). Mirror Paul gets
                // four lively ticks, and late-game Chani starts with zero.
                const int bank = 2 * MIN<uint>(_state.w(GameState::kGameTime) >> 6, 8) +
                        (_state.b(0xf4) >= 16 ? 1 : 0);
                animated = scene == 15 && actor.load(_system, _resources, _world, "CHAN.HSQ", 0, 15,
                        -1, _state.b(GameState::kPhase) >= 0xc8 ? 5 : 4, 0);
                if (paul.load(_system, _resources, _world, "PAUL.HSQ", scene == 15 ? 45 : 0, 0, bank, 0, 4))
                    animated = true;
            } else {
                // Floppy 07af sets one word for a cast portrait. A3ac
                // multiplies it by four; a4f1 uses Chani's late calm bank.
                animated = actor.load(_system, _resources, _world, kEndingHeads[scene],
                        kEndingHeadDx[scene], 0, -1, scene == 12 && _state.b(GameState::kPhase) >= 0xc8 ? 5 : 4, 4);
            }
            if (animated) {
                backdrop.resize(picture.h * picture.pitch);
                memcpy(backdrop.data(), picture.getPixels(), backdrop.size());
                actor.draw(picture);
                paul.draw(picture);
            }
        }
        if (backdrop.empty()) {
            if (scene < 15 && kEndingHeads[scene]) {
                drawEndingHead(kEndingHeads[scene], kEndingHeadDx[scene], kFbOffset);
            } else if (scene == 15) {
                drawEndingHead("CHAN.HSQ", 0, 15 + kFbOffset);
                drawEndingHead("PAUL.HSQ", 45, kFbOffset);
            }
        }

        // Restore palette entry 0 (black) and entry 240 (bright gold, confirmed by
        // DES-271 passive palettes: index 240 = VGA (63,55,32) is constant across
        // all 16 scenes, matching the original caption colour (255,223,130)).
        {
            const byte kBlack3[3] = { 0, 0, 0 };
            _system->getPaletteManager()->setPalette(kBlack3, 0, 1);
            _system->getPaletteManager()->setPalette(kLightRgb, 240, 1);
        }
        // Keep the 152-row game area (screen rows 18..169) as the backdrop
        // region; talking heads (Chani's is shifted 15 px) must not spill into
        // the caption band at row 175. Clear rows 170..199 before captioning.
        _surface.fillRect(Common::Rect(0, 170, 320, 200), 0);

        // sequence_action_0b initializes DS:11F8 to 0x114 (c706f8111401 at
        // CS0170:1A49 in the floppy executable), increments once before each
        // caption, and draws at (10, 0x9d) within the framebuffer at y_offset
        // 0x12 — screen y 175. COMMAND1 0-based indices 0x0114..0x0123
        // (DS:11F8 IDs 0x0115..0x0124), confirmed by DES-271 captures
        // (manifest scene.command_index_zero_based 0114..0123).
        const Common::String caption = _panel.commandString((uint16)(0x114 + scene));
        // Original ending_draw_caption uses GENERIC.HSQ glyphs (index = ASCII - 0x20)
        // at (10, 0x9d) in the framebuffer (screen y 175), advancing sprite.width + 2.
        // GENERIC.HSQ palette entries 240..253 are the original gold gradient.
        Common::Array<byte> genericData;
        if (!caption.empty() && _resources.load("GENERIC.HSQ", genericData)) {
            Sprite generic(_system, genericData);
            generic.setPalette();
            // Original gold uses VGA promotion (v << 2) | (v >> 4), while
            // Sprite::setPalette uses (v << 2). Expand entries 240..253.
            byte pal[256 * 3];
            _system->getPaletteManager()->grabPalette(pal, 0, 256);
            for (int i = 240; i <= 253; ++i) {
                for (int c = 0; c < 3; ++c) {
                    const byte v = pal[i * 3 + c] >> 2;
                    pal[i * 3 + c] = (byte)((v << 2) | (v >> 4));
                }
            }
            _system->getPaletteManager()->setPalette(pal + 240 * 3, 240, 14);
            int x = 10;
            for (const char *p = caption.c_str(); *p; ++p) {
                const unsigned char ch = (unsigned char)*p;
                const uint16 glyph = (ch >= 0x20) ? (uint16)(ch - 0x20) : 0;
                if (glyph < generic.frameCount()) {
                    uint16 gw = 0, gh = 0;
                    generic.frameSize(glyph, gw, gh);
                    generic.drawFrame(glyph, _surface.surfacePtr(), x, 175);
                    x += (gw ? gw : 1) + 2;
                } else {
                    x += 8;
                }
            }
        }
        debugOverlay(*_surface.surfacePtr());
        if (playSlides && !skipHold)
            fade(true);
        _system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
        _system->updateScreen();
        dumpScreen(_system, Common::String::format("ending-slide-%02d", scene).c_str());
        // wait_interruptable(0x258) holds each still for 600 PIT ticks.
        // The floppy timer is about 200.3 Hz, so this is approximately 3 s.
        if (playSlides && !skipHold) {
            const bool terminalKey = scene == 15 && !fastCapture() && !ConfMan.hasKey("dune_speedrun") &&
                    !ConfMan.hasKey("dune_exit_after_ending");
            const uint32 start = _system->getMillis();
            uint32 nextTick = 80;
            while (!advanceRequested()) {
                const uint32 elapsed = _system->getMillis() - start;
                if (elapsed >= holdMillis && !terminalKey)
                    break;
                if (!backdrop.empty() && elapsed >= nextTick) {
                    do {
                        actor.tick(_world);
                        paul.tick(_world);
                        nextTick += 80;
                    } while (elapsed >= nextTick);
                    memcpy(picture.getPixels(), backdrop.data(), backdrop.size());
                    actor.draw(picture);
                    paul.draw(picture);
                    _system->copyRectToScreen(picture.getPixels(), picture.pitch, 0, kFbOffset, picture.w, picture.h);
                    _system->updateScreen();
                }
                _system->delayMillis(5);
            }
            if (terminalKey && !_quitRequested) {
                _log.line("Credits: final card dismissed by input");
                _quitRequested = true;
            }
        }
    }
    if (!_quitRequested && ConfMan.hasKey("dune_exit_after_ending")) {
        const uint seconds = (uint)MAX(0, ConfMan.getInt("dune_exit_after_ending"));
        waitPumping(seconds * 1000);
        _log.line("Recording: final credits shown; closing the game for file finalization");
        _quitRequested = true;
    }
}

void GameScreen::endingCreditsSlideshow() {
    if (_world.floppy() && !_world.amiga()) {
        floppyEndingCreditsSlideshow();
        return;
    }

    // Port of dune-re ending.rs sequence_action_0b_ending_credits: clear the
    // scene state, play WORMSUIT, compose the 16 end scenes, caption each,
    // then leave the cast list on screen. Backdrops come from the normal room
    // tables, exterior palette and title sheets the engine already renders.
    _log.line("Credits: slideshow (16 scenes)");
    _ending = true;
    _state.setW(GameState::kPersonsInRoom, 0);
    _state.setW(GameState::kPersonsWith, 0);
    Common::Array<byte> song;
    if (_music && _resources.load("WORMSUIT.HSQ", song))
        _music->play(song);

    auto findPalace = [&]() -> uint { return 0; };
    auto findFortress = [&]() -> uint {
        for (uint i = 0; i < _world.locationCount(); ++i)
            if (_world.location(i).type >= Location::kFortressMin && _world.location(i).type <= Location::kHarkonnenPalace)
                return i;
        return 0;
    };
    auto findSietch = [&]() -> uint {
        for (uint i = 0; i < _world.locationCount(); ++i)
            if (_world.location(i).type <= Location::kSietchMax)
                return i;
        return 0;
    };

    auto drawRoomBackdrop = [&](uint locationIndex, uint room) {
        _world.setPosition(locationIndex, room);
        refreshRooms();
        updateRoomVars();
        _mode = kRoom;
        _menu = kMenuNone;
        _palacePlan = false;
        _desert = false;
        _walking = false;
        _commList = -1;
        drawRoom(-1, -1);
    };

    const uint16 kynes = _panel.findCommand("Liet Kynes");
    const uint16 first = (kynes != 0xffff && kynes >= 12) ? (uint16)(kynes - 12) : 0xffff;

    for (uint scene = 0; scene < 16; ++scene) {
        _surface.fillRect(Common::Rect(0, 0, 320, 200), 0);
        _panel.applyPalette();
        switch (scene) {
        case 0: {
            Common::Array<byte> data;
            if (_resources.load("FINAL.HSQ", data)) {
                Sprite final(_system, data);
                final.setPalette();
                final.drawFrame(5, _surface.surfacePtr(), 0x40, 0x34);
            }
            break;
        }
        case 1: {
            drawSky(_system, _resources, *_surface.surfacePtr(), kSkyNarrow, 320, skyPalette(), true);
            Common::Array<byte> intdsData;
            if (_resources.load("INTDS.HSQ", intdsData)) {
                Sprite intds(_system, intdsData);
                intds.setPalette();
                intds.drawFrame(0, _surface.surfacePtr(), 0, 0x3c);
            }
            break;
        }
        case 2:
            drawRoomBackdrop(findPalace(), 0x0a);
            break;
        case 3:
            drawRoomBackdrop(findPalace(), 3);
            break;
        case 4:
            drawRoomBackdrop(findPalace(), 6);
            break;
        case 5:
            drawRoomBackdrop(findPalace(), 4);
            break;
        case 6:
            drawRoomBackdrop(findFortress(), 2);
            break;
        case 7:
            drawRoomBackdrop(findSietch(), 3);
            break;
        case 8:
            drawRoomBackdrop(findPalace(), 8);
            break;
        case 9:
            drawRoomBackdrop(findSietch(), 2);
            break;
        case 10: {
            Common::Array<byte> backData;
            if (_resources.load("BACK.HSQ", backData)) {
                Sprite back(_system, backData);
                back.setPalette();
                back.drawFrame(4, _surface.surfacePtr(), 0, 0);
                back.drawFrame(4, _surface.surfacePtr(), 236, 0);
                back.drawFrame(3, _surface.surfacePtr(), 83, 0);
            }
            break;
        }
        case 11:
            drawRoomBackdrop(findFortress(), 2);
            break;
        case 12:
            drawRoomBackdrop(findSietch(), 3);
            break;
        case 13:
            drawRoomBackdrop(findSietch(), 5);
            break;
        case 14:
            break;
        case 15: {
            Common::Array<byte> data;
            if (_resources.load("FINAL.HSQ", data)) {
                Sprite final(_system, data);
                final.setPalette();
                for (uint16 f = 0; f < 3; ++f)
                    final.drawFrame(f, _surface.surfacePtr(), 0, 0);
            }
            break;
        }
        default:
            break;
        }

        if (first != 0xffff) {
            const uint16 nameId = (uint16)(first + (scene < 13 ? scene : scene - 13));
            if (nameId < first + 13) {
                const Common::String name = _panel.commandString(nameId);
                if (!name.empty())
                    _panel.drawText(_surface, name.c_str(),
                            160 - (int)_panel.textWidth(name.c_str(), false) / 2,
                            157, Panel::kLightColour, false);
            }
        }
        debugOverlay(*_surface.surfacePtr());
        _system->copyRectToScreen(_surface.getPixels(), _surface.pitch, 0, 0, 320, 200);
        _system->updateScreen();
        if (!fastCapture())
            _system->delayMillis(100);
    }
    drawEnding();
}

void GameScreen::findProspectors() {
	// seg000:5b1e: troop 3, the prospectors: the map centres on them and,
	// when they can be reached, their contact opens as CONTACT FREMEN TROOPS
	// would (seg000:86cc).
	const uint id = 3;
	const Troop t = _world.troop(id);
	if (!t.id || !_map)
		return;
	// The DOS programs centre on the troop's own position, record words 6 and
	// 8 (CD 5b23-5b2d), which a marching troop carries with it.
	if (_world.dos()) {
		const byte *r = _state.vars + World::kTroopTable + (id - 1) * World::kTroopSize;
		_map->centreOnPoint(READ_LE_UINT16(r + 6), (int16)READ_LE_UINT16(r + 8));
		_log.line(Common::String::format("Map: the prospectors are at %u/%d", READ_LE_UINT16(r + 6),
				(int16)READ_LE_UINT16(r + 8)));
	} else if (t.location >= Location::kTableOffset)
		_map->centreOn((t.location - Location::kTableOffset) / Location::kRecordSize);
	drawMapScreen();
	const uint here = Location::kTableOffset + _world.currentLocation() * Location::kRecordSize;
	if (_world.contactRange() <= 1 && ((t.occupation & 0x40) || t.location != here))
		return;
	if (_map->density())
		return;
	if (_world.dos()) {
		// 5b52 -> 86cc: nothing without a rallied troop (ds:28); below a range
		// of 2 it is the first troop of Paul's place, else troop 3 (86ea).
		if (!_state.b(0x28))
			return;
		if (_world.contactRange() < 2)
			contactPaulsTroop();
		else
			contactTroop(id); // 8685
		return;
	}
	_lastContacted = id;
	_recruiting = false;
	openTroop(id, true);
}

void GameScreen::reachTroopsForTest() {
	// The troop fixtures order from the palace; from there the original gives
	// no order to a troop farther than ds:1176 (CD 780a), so Paul gets the reach.
	_state.setW(_world.ds(0x1176), 0x7fff);
}

void GameScreen::storySetup(const Common::String &what) {
	if (!loadDialogue())
		return;
	_log.line(Common::String::format("Story setup: %s", what.c_str()));
	if (what == "vision-idle-input-edges" || what == "vision-idle-battle" || what == "vision-idle-no-queue" || what == "vision-idle-present" || what == "vision-idle-no-line" || what == "vision-idle-no-line-pending-scene" || what == "vision-idle-no-line-immediate-scene" || what == "vision-idle-no-line-immediate-scene-fold") {
		// Regression fixture: a queued dream from a speaker outside this room.
		_world.firstVision();
		_state.setB(GameState::kPhase, 0x58);
		while (_world.visionCount())
			_world.dequeueVision();
		if (what != "vision-idle-no-queue")
			_world.queueVision(what == "vision-idle-no-line" || what == "vision-idle-no-line-pending-scene" || what == "vision-idle-no-line-immediate-scene" || what == "vision-idle-no-line-immediate-scene-fold" ? 0x02ff : 0x0201, 0);
		if (what == "vision-idle-no-line-pending-scene")
			_pendingScene = 0x128f;
		if (what == "vision-idle-no-line-immediate-scene" || what == "vision-idle-no-line-immediate-scene-fold") {
			// Synthetic reentrancy fixture: this real scene begins with a talk.
			_pendingScene = 0x1313;
			if (what == "vision-idle-no-line-immediate-scene") {
				_state.setB(GameState::kHeadIndex, 0);
				_panel.setHeadIndex(0);
			}
		}
		if (what == "vision-idle-present")
			_state.setW(GameState::kPersonsInRoom, _state.w(GameState::kPersonsInRoom) | (1 << 2));
		if (what == "vision-idle-battle")
			_state.setB(0x2b, 1); // constructed: an absent sender's message while Paul is in a battle
		_idleStart = _system->getMillis();
		return;
	}
	if (what == "love-desert") {
		// The love scene where the game has it too, over the open desert with
		// Chani travelling (scripts/check_love_scene.py).
		_state.setW(GameState::kPersonsWith, _state.w(GameState::kPersonsWith) | (1 << 7));
		_world.addCompanion(7);
		setGamePhase(0x48);
		_pendingScene = 0; // started here, not after a line
		landInDesert();
		startScene(0x1313);
		return;
	}
	if (what == "harvester-vision-desert") {
		// Regression fixture for the captured floppy harvester-loss dream.
		// Put Paul outdoors through the normal entry path before presenting it.
		_world.firstVision();
		_state.setB(GameState::kPhase, 0x58);
		while (_world.visionCount())
			_world.dequeueVision();
		showRoom(1);
		walkOut(0xfd);
		_world.queueVision(0x0f06, World::placeOffset(25));
		presentVision(true);
		return;
	}
	if (what == "voice-load") {
		// scripts/check_cd_voices.py: the Duke's line, a save loaded while it
		// is spoken, the line again and a new game while it is spoken.
		saveSlot(2);
		startConversation(0);
		loadSlot(2);
		startConversation(0);
		startNewGame();
		return;
	}
	if (what == "voice-dream") {
		// scripts/check_dos_narrator_voices.py: the harvester-loss dream of
		// the desert (a Fremen's message, group 16), spoken by its sender.
		_world.firstVision();
		_state.setB(GameState::kPhase, 0x58);
		while (_world.visionCount())
			_world.dequeueVision();
		showRoom(1);
		walkOut(0xfd);
		_world.queueVision(0x0f06, World::placeOffset(25));
		presentVision(true);
		return;
	}
	if (what == "voice-worm") {
		// scripts/check_dos_narrator_voices.py: out in the desert, the worm call
		// open (phase 0x4f: CALL A WORM is not greyed).
		_world.firstVision();
		_state.setB(GameState::kPhase, 0x4f);
		while (_world.visionCount())
			_world.dequeueVision();
		showRoom(1);
		walkOut(0xfd);
		return;
	}
	if (what == "voice-message") {
		// scripts/check_cd_voices.py: a Fremen's report about Carthag-Tuek
		// (place 12) delivered in person, whose place name is said after it.
		_world.firstVision();
		_state.setB(GameState::kPhase, 0x58);
		while (_world.visionCount())
			_world.dequeueVision();
		_world.queueVision(0x0f06, World::placeOffset(12));
		presentVision(false);
		return;
	}
	if (what == "harvester-vision-rng" || what == "arrival-vision-rng" || what == "reminder-vision-rng") {
		// Regression fixtures: reproduce captured floppy vision messages and
		// their original masked RNG words, supplied by the test config.
		if (!_world.floppy() || _world.amiga() || _world.segaCd())
			return;
		_world.firstVision();
		_state.setB(GameState::kPhase, 0x58);
		while (_world.visionCount())
			_world.dequeueVision();
		_world.seedRandom();
		const uint16 message = what == "harvester-vision-rng" ? 0x0f06 :
				(what == "arrival-vision-rng" ? 0x0201 : 0x030b);
		_world.queueVision(message, message == 0x0f06 ? World::placeOffset(25) : 0);
		presentVision(true);
		// A final masked call distinguishes the original vision's consumed
		// word(s) from an unadvanced RNG state.
		const uint16 next = _world.lcgRandMasked(0xffff);
		_log.line(Common::String::format("Story setup: %s probe %#x", what.c_str(), next));
		return;
	}
	if (what == "arrival-home-rooms") {
		// Amiga hunk0 3332-33fc, CD 2170-21f9: characters left outside
		// the palace go to their home rooms when Paul lands elsewhere.
		// This checks live arrival behavior after data conversion, including
		// Gurney's room-10 fallback before phase 24, not just table bytes.
		const byte phases[] = { 0x23, 0x24, 0x2e };
		_state.setW(GameState::kPersonsWith, 0);
		for (uint p = 0; p < ARRAYSIZE(phases); ++p) {
			_state.setB(GameState::kPhase, phases[p]);
			_world.setPosition(0, 1);
			for (uint c = 1; c <= 4; c += 3) {
				byte *r = _state.vars + World::kCharacterTable + c * World::kCharacterSize;
				r[0x0f] &= ~0x40;
				_world.settleCharacter(c);
			}
			_world.setPosition(12, 1);
			_world.arrivalShuffle(12);
			const byte jessica = _state.vars[World::kCharacterTable + World::kCharacterSize];
			const byte gurney = _state.vars[World::kCharacterTable + 4 * World::kCharacterSize];
			_log.line(Common::String::format("Arrival home rooms: phase 0x%02x, Gurney room %u, Jessica room %u",
					phases[p], gurney, jessica));
		}
		_world.setPosition(0, 1);
		_world.settleCharacter(4);
		byte *gurney = _state.vars + World::kCharacterTable + 4 * World::kCharacterSize;
		gurney[0x0f] |= 0x40;
		_world.setPosition(12, 1);
		_world.arrivalShuffle(12);
		_log.line(Common::String::format("Arrival home rooms: companion Gurney remains room %u", gurney[0]));
		return;
	}
	if (what == "gathering") {
		setGamePhase(0x0c);
		_pendingScene = 0;
		startScene(0x1321);
		return;
	}
	if (what == "stillsuit") {
		// Phase 2 (Leto has asked for stillsuits), two troops rallied: at
		// Carthag-Tuek the chief (names 0x205) sends Paul east.
		_state.setB(GameState::kPhase, 2);
		if (!_world.troop(1).hired())
			_world.rallyTroop(1);
		if (!_world.troop(3).hired())
			_world.rallyTroop(3);
		travelTo(12);
		for (uint room = 1; room <= 6; ++room) {
			showRoom(room);
			Common::Array<byte> people;
			_world.peopleInRoom(people);
			for (uint i = 0; i < people.size(); ++i)
				if (people[i] == World::kFremenChief) {
					startConversation(World::kFremenChief);
					return;
				}
		}
		return;
	}
	if (what == "voice-stillsuit") {
		// scripts/check_cd_voices.py: the Fremen of Tuono-Tabr (place 15) at
		// phase 3, whose stillsuit page is longer than any of the balloons.
		_state.setB(GameState::kPhase, 3);
		travelTo(15);
		for (uint room = 1; room <= 6; ++room) {
			showRoom(room);
			Common::Array<byte> people;
			_world.peopleInRoom(people);
			if (Common::find(people.begin(), people.end(), (byte)World::kFremen) != people.end()) {
				startConversation(World::kFremen);
				return;
			}
		}
		return;
	}
	if (what == "ecology") {
		prepareEcologyTest(true);
		return;
	}
	if (what == "saboteurs") {
		// Harkonnen saboteurs and harvester worms (World::harvesterEvents,
		// CD seg000:714c / 71bc, floppy 7eb5 / 7f25; the hunt 725f / 7fc3):
		// scripts/check_saboteurs.sh. Phase 0x35, Paul at the palace, no
		// Emperor's demands (ds:bf cleared) so the days can pass.
		auto clickRow = [&](RowAction action) -> bool {
			for (uint i = 0; i < Panel::kCommandRows; ++i) {
				if (_rowActions[i] != action)
					continue;
				_log.line(Common::String::format("Story setup: row %u (%s)%s", i, _panel.commandText(i) ? _panel.commandText(i) : "",
						_panel.rowDisabled(i) ? " is greyed" : ""));
				if (_panel.rowDisabled(i))
					return false;
				Common::Event event;
				event.type = Common::EVENT_LBUTTONDOWN;
				event.mouse = Common::Point(160, 163 + 8 * (int)i);
				handleEvent(event);
				return true;
			}
			_log.line("Story setup: no such row");
			return false;
		};
		auto contact = [&](uint id, const char *when, uint maxLines) {
			openTroop(id, true);
			_log.line(Common::String::format("Story setup: %s, troop %u says \"%s\"", when, id, _troopLine.c_str()));
			for (uint g = 0; g < maxLines && nextTroopLine(); ++g)
				_log.line(Common::String::format("Story setup: %s, troop %u says \"%s\"", when, id, _troopLine.c_str()));
		};
		auto bits = [&](uint id) {
			return READ_LE_UINT16(_state.vars + World::kTroopTable + (id - 1) * World::kTroopSize + 0x10);
		};
		auto speech = [&](uint id) {
			return READ_LE_UINT16(_state.vars + World::kTroopTable + (id - 1) * World::kTroopSize + 0x12);
		};
		_world.firstVision(); // the events and their messages need ds:0a bit 0 (it sets phase 0x15)
		setGamePhase(0x35);
		reachTroopsForTest();
		while (_world.visionCount())
			_world.dequeueVision();
		_state.setB(World::kShipmentFlags, 0);
		_world.setPosition(0, 10);
		uint miner, place;
		if (!_world.prepareSaboteurTest(miner, place)) {
			_log.line("Story setup: no troop the saboteurs can reach");
			return;
		}
		// An orni keeps the worms from the harvester in this part (717a).
		_world.placeTroopForTest(miner, place, Troop::kSpiceMining, 0xc0);
		_log.line(Common::String::format("Story setup: troop %u mines at place %u (region %u), speech %#x", miner, place,
				_world.location(place).firstName, speech(miner)));
		// 1. Periods pass until the saboteurs strike (1 in 8 a day at the troop's slot).
		uint periods = 0;
		for (; periods < 60 * World::kSlotsPerDay && !(bits(miner) & 0x8000); ++periods)
			_world.advanceTime(1);
		_log.line(Common::String::format("Story setup: sabotaged after %u period(s): troop %u occupation %#x bits %#x, place status %#x, %u vision(s)",
				periods, miner, _world.troop(miner).occupation, bits(miner), _world.location(place).status, _world.visionCount()));
		// 2. Paul learns of it: the troop chief's message (vision 0x0f03).
		if (_world.visionCount())
			presentVision(true);
		// 3. Over the map: the troop's lines, then an order it refuses and the greyed MODIFY EQUIPMENT.
		loadDialogue();
		openMap(MapScreen::kFlat, false);
		contact(miner, "sabotaged", 5);
		clickRow(kRowEquipment);
		clickRow(kRowTroopOccupation);
		clickRow(kRowSetOccupation);
		_log.line(Common::String::format("Story setup: after the order, troop %u occupation %#x, answer \"%s\"", miner,
				_world.troop(miner).occupation, _troopLine.c_str()));
		_mode = kMap;
		// 4. The repair: the troop's slot the next day.
		const uint16 stock = _state.w(World::kSpiceStock);
		periods = 0;
		for (; periods < 2 * World::kSlotsPerDay && (bits(miner) & 0x200); ++periods)
			_world.advanceTime(1);
		_log.line(Common::String::format("Story setup: repaired after %u period(s): troop %u occupation %#x bits %#x, stock %u -> %u",
				periods, miner, _world.troop(miner).occupation, bits(miner), stock * 10u, _state.w(World::kSpiceStock) * 10u));
		// The DOS releases can have more introductory lines before the repair news.
		contact(miner, "repaired", _resources.dos() ? 7 : 5);
		_mode = kMap;
		// 5. An army troop at the place hunts the saboteurs down.
		uint hunter = 0;
		for (uint id = 1; id <= World::kTroops && !hunter; ++id) {
			const Troop t = _world.troop(id);
			if (t.id && id != miner && !t.harkonnen() && _world.troopPlace(id) >= 0 && !(speech(id) & 0x40) &&
					(uint)_world.troopPlace(id) != _world.currentLocation())
				hunter = id;
		}
		if (!hunter) {
			_log.line("Story setup: no troop to hunt the saboteurs");
			return;
		}
		_world.placeTroopForTest(hunter, place, Troop::kMilitaryTraining, 0);
		_log.line(Common::String::format("Story setup: troop %u (army %u) trains at place %u", hunter,
				_world.troop(hunter).armySkill, place));
		periods = 0;
		for (; periods < 0x50 && (_world.location(place).status & 0x04); ++periods)
			_world.advanceTime(1);
		_log.line(Common::String::format("Story setup: saboteurs found after %u period(s): place status %#x, troop %u speech %#x, troop %u speech %#x",
				periods, _world.location(place).status, hunter, speech(hunter), miner, speech(miner)));
		contact(hunter, "the hunt", 5);
		_mode = kMap;
		// 6. Rid of them: no more sabotage for 20 days.
		uint struck = 0;
		for (uint p = 0; p < 20 * World::kSlotsPerDay; ++p) {
			const uint16 before = bits(miner);
			WRITE_LE_UINT16(_state.vars + World::kTroopTable + (miner - 1) * World::kTroopSize + 0x10, before & 0x7fff);
			_world.advanceTime(1);
			if (bits(miner) & 0x8000)
				++struck;
		}
		_log.line(Common::String::format("Story setup: after the hunt, %u sabotage(s) in 20 days", struck));
		// 7. Worms: a harvester without an orni and one with, at the
		// first sietch of the wormiest region (chance 0x80: 5 or 12).
		uint field = place;
		for (uint i = 0; i < _world.locationCount(); ++i)
			if (_world.location(i).isSietch() && i != _world.currentLocation() && _world.wormChance(i) > _world.wormChance(field))
				field = i;
		_world.prepareFieldForTest(field);
		_state.vars[World::kTroopTable + (miner - 1) * World::kTroopSize + 0x19] &= 0x80; // the orni stays behind
		_world.placeTroopForTest(miner, field, Troop::kSpiceMining, 0x80);
		_world.placeTroopForTest(hunter, field, Troop::kSpiceMining, 0xc0);
		// This staged event probe runs until every outcome has come up, 160 days
		// at most; keep both test miners working long enough for that.
		if (_resources.dos()) {
			_world.setTroopByteForTest(miner, 0x15, 100);
			_world.setTroopByteForTest(hunter, 0x15, 100);
			_log.line("Story setup: worm-event miners staged with motivation 100");
		}
		_log.line(Common::String::format("Story setup: worms at place %u (region %u, chance %#x a day)", field,
				_world.location(field).firstName, _world.wormChance(field)));
		uint outcomes[5] = { 0, 0, 0, 0, 0 };
		for (uint p = 0; p < 160 * World::kSlotsPerDay; ++p) {
			const uint16 a = bits(miner), b = bits(hunter);
			const byte pop = _state.vars[World::kTroopTable + (miner - 1) * World::kTroopSize + 0x1a];
			const byte kit = _world.troop(miner).equipment;
			_world.advanceTime(1);
			if ((bits(hunter) & 0x4000) && !(b & 0x4000))
				++outcomes[4];
			if (!(bits(miner) & 0x4000) || (a & 0x4000))
				continue;
			if (!(_world.troop(miner).equipment & 0x80) && (kit & 0x80))
				++outcomes[3];
			else if ((bits(miner) & 0x200) && !(a & 0x200))
				++outcomes[2];
			else if (_state.vars[World::kTroopTable + (miner - 1) * World::kTroopSize + 0x1a] < pop)
				++outcomes[1];
			else
				++outcomes[0];
			if (outcomes[3] && outcomes[2] && outcomes[1] && outcomes[0])
				break;
			// The next day's worm is a new one; the harvester comes back.
			contact(miner, "after the worm", 5);
			_mode = kMap;
			WRITE_LE_UINT16(_state.vars + World::kTroopTable + (miner - 1) * World::kTroopSize + 0x10, bits(miner) & 0x0fff);
			WRITE_LE_UINT16(_state.vars + World::kTroopTable + (hunter - 1) * World::kTroopSize + 0x10, bits(hunter) & 0x0fff);
			_state.vars[World::kTroopTable + (miner - 1) * World::kTroopSize + 0x19] |= 0x80;
			_state.vars[World::kTroopTable + (miner - 1) * World::kTroopSize + 0x1a] = MAX<byte>(pop, 20);
		}
		_log.line(Common::String::format("Story setup: worms: %u passed by, %u took men, %u damaged the harvester, %u swallowed it; %u seen by the orni troop",
				outcomes[0], outcomes[1], outcomes[2], outcomes[3], outcomes[4]));
		leaveMap();
		return;
	}
	if (what == "chani" || what == "chani-gurney") {
		chaniSetup(what == "chani-gurney");
		return;
	}
	if (what == "glitch-duke" || what == "glitch-gurney" || what == "glitch-training" || what == "glitch-stock" ||
			what == "glitch-chani" || what == "glitch-chani-load") {
		glitchSetup(what);
		return;
	}
	if (what == "epidemic") {
		epidemicSetup();
		return;
	}
	if (what == "hemispheres") {
		// The north/south quarrel (World::fremenQuarrel, floppy sub_9A58
		// 9A95): two hired troops from both halves at one sietch, Paul at the
		// palace; a day passes, then the chief of the place is contacted and
		// the southern troop is sent home (scripts/check_hemispheres.sh).
		setGamePhase(0x14);
		reachTroopsForTest();
		_world.firstVision(); // the quarrel's message needs the first vision (sub_4BB0, ds:0a bit 0)
		while (_world.visionCount())
			_world.dequeueVision();
		_world.setPosition(0, 10);
		uint north, south, place;
		if (!_world.prepareQuarrelTest(north, south, place)) {
			_log.line("Story setup: no northern and southern troop pair");
			return;
		}
		_log.line(Common::String::format("Story setup: troops %u (north) and %u (south) at place %u", north, south, place));
		_world.advanceTime(World::kSlotsPerDay - _world.timeSlot()); // to the next day's first period
		_log.line(Common::String::format("Story setup: after the day, troop %u occupation %#x speech %#x, troop %u occupation %#x speech %#x, %u vision(s)",
				north, _world.troop(north).occupation, _world.troop(north).dissatisfaction, south,
				_world.troop(south).occupation, _world.troop(south).dissatisfaction, _world.visionCount()));
		loadDialogue();
		openMap(MapScreen::kFlat, false);
		openTroop(north, true);
		for (uint g = 0; g < 3 && nextTroopLine(); ++g)
			; // ASK FOR MORE INFORMATION: "We refuse to work anymore." (condition 513: speech & 0x30)
		leaveMap();
		// In person at the sietch (the chief's list 1: conditions 488/489 read
		// the quarrel bit with the south bit, PHRASE12 248/249).
		_world.setPosition(place, 1);
		showRoom(1);
		talkThrough(World::kFremenChief);
		_world.setPosition(0, 10);
		showRoom(10);
		_world.issueMoveOrder(south, 0);
		_log.line(Common::String::format("Story setup: after the move, troop %u occupation %#x speech %#x", north,
				_world.troop(north).occupation, _world.troop(north).dissatisfaction));
		return;
	}
	if (what == "restock") {
		// The day's smuggler restock alone (scripts/check_smuggler_restock.py):
		// every record visited, with all its goods sold out and every price
		// byte asking for a refill, and a marked word at ds:0.
		_state.setW(GameState::kRandomBits, 0x5678);
		Common::Array<uint> records;
		// The six 17-byte records at ds:10d8.
		for (uint p = 0x10d8; p + 17 <= GameState::kSize && _state.vars[p] < 0x14; p += 17) {
			_state.vars[p + 2] |= 8;
			for (uint i = 0; i < 5; ++i) {
				_state.vars[p + 4 + i] = 0;
				_state.vars[p + 9 + i] |= 0x80;
			}
			records.push_back(p);
		}
		_world.smugglerRestock();
		uint items = 0;
		for (uint k = 0; k < records.size(); ++k)
			for (uint i = 0; i < 5; ++i)
				items += _state.vars[records[k] + 4 + i];
		_log.line(Common::String::format("Story setup: restock: %u records, %u item(s), ds:0 %04x",
				records.size(), items, _state.w(GameState::kRandomBits)));
		return;
	}
	if (what == "smugglers") {
		// The smugglers' trade (scripts/check_smugglers.sh; the original's
		// run: a Spice86 capture of the original, notes/smugglers.md):
		// Tuono-Pyons (place 20, its smugglers' record ds:10e9) at phase
		// 0x2c; talk: "let me see" makes the offer, ARGUE once, then ACCEPT
		// the offer on the table. The item goes into the village's stock and
		// the price on the bill. A day later the smuggler wants his bill
		// paid; Duncan pays it from the stock (action 5, event 9).
		const uint village = 20;
		setGamePhase(0x2c);
		travelTo(village);
		const uint16 record = READ_LE_UINT16(&_state.vars[_world.ds(0x10b4)]);
		_log.line(Common::String::format("Story setup: at place %u (type %#x), smugglers' record %#x, stock %u kg",
				_world.currentLocation(), _world.placeType(), record, _world.spiceStock()));
		auto count = [&](uint item) -> uint {
			return _state.vars[Location::kTableOffset + village * Location::kRecordSize + 0x14 + item];
		};
		// Play a talk to its end; @p choices answer the bargaining menus in turn.
		auto talk = [&](uint who, const Common::Array<byte> &choices) {
			startConversation(who);
			uint next = 0;
			for (uint guard = 0; guard < 80 && inConversation(); ++guard) {
				if (_talkBargain) {
					if (next >= choices.size())
						break; // STOP TALKING at the offer
					// 0: ACCEPT a smuggler's bill (party 1), REFUSE anything else.
					const byte c = choices[next++];
					answerQuestion(c ? c : (_conversation->bargainParty() == 1 ? 1 : 2));
					continue;
				}
				if (!talking())
					break;
				advanceConversation();
			}
			if (inConversation())
				endConversation();
		};
		uint before[5];
		for (uint i = 0; i < 5; ++i)
			before[i] = count(i);
		talk(World::kSmuggler, { 3, 1 }); // ARGUE, then ACCEPT
		for (uint i = 0; i < 5; ++i)
			if (count(i) != before[i])
				_log.line(Common::String::format("Story setup: village item %u count %u -> %u", i, before[i], count(i)));
		if (record >= 0x10d8 && record < 0x1140)
			_log.line(Common::String::format("Story setup: bill %u kg, ds:22 = %u, stock %u kg",
					READ_LE_UINT16(&_state.vars[record + 0x0e]) * 10, _state.b(0x22), _world.spiceStock()));
		// The next day: the sold-out goods may be refilled, and the smuggler
		// wants his bill paid first (condition 441 CD / 438 floppy).
		_world.advanceTime(World::kSlotsPerDay - _world.timeSlot());
		showRoom(1);
		talk(World::kSmuggler, {});
		// Duncan, with enough spice: the bill (his list 2, conditions 198-206).
		if (record >= 0x10d8 && record < 0x1140) {
			const uint16 bill = READ_LE_UINT16(&_state.vars[record + 0x0e]);
			if (_world.spiceStock() / 10 <= bill)
				_state.setW(0xa0, (uint16)(bill + 7));
			_log.line(Common::String::format("Story setup: Duncan, stock %u kg, bill %u kg", _world.spiceStock(), bill * 10));
		}
		talk(3, { 0, 0, 0, 0 }); // REFUSE the Emperor's offer if it comes first, ACCEPT the bill
		if (record >= 0x10d8 && record < 0x1140)
			_log.line(Common::String::format("Story setup: after Duncan, bill %u kg, ds:22 = %u, stock %u kg",
					READ_LE_UINT16(&_state.vars[record + 0x0e]) * 10, _state.b(0x22), _world.spiceStock()));
		// Back at the village with the bill paid: a new offer.
		showRoom(1);
		talk(World::kSmuggler, {});
		return;
	}
	if (what == "raid" || what == "raid-paul" || what == "raid-walk") {
		// The Harkonnen raid (World::harkonnenRaid, CD 1f64 / 2017; the
		// check is scripts/check_raids.sh): phase 0x3c; a hired troop at a
		// sietch a fortress can reach; the day's slot 4 with the roll's bit
		// set; then the battle to its end. With raid-paul Paul stands in
		// the sietch's room 2 and the night battle starts. With raid-walk a
		// second troop stands at a sietch the raid's walk does not reach
		// (CD 2080-2083), north of the first: the raid leaves it alone.
		_world.firstVision(); // the chiefs' messages need the first vision (29f0)
		setGamePhase(0x3c);
		while (_world.visionCount())
			_world.dequeueVision();
		uint id, place;
		if (!_world.prepareSmallRulesTest(id, place)) {
			_log.line("Story setup: no hired troop at a sietch");
			return;
		}
		// The first exposed sietch north of every other exposed one: move the troop there.
		int target = -1;
		for (uint i = 0; i < _world.raidedPlaceCount(); ++i) {
			const Location l = _world.location(i);
			if (!l.isSietch() || l.hidden() || (target >= 0 && _world.location((uint)target).latitude <= l.latitude))
				continue;
			if (_world.raidSource(i) >= 0)
				target = (int)i;
		}
		if (target < 0) {
			_log.line("Story setup: no sietch in reach of a fortress");
			return;
		}
		_world.placeTroopForTest(id, (uint)target, Troop::kSpiceMining, 0);
		_world.troopByteForTest(id, 0x14) = (byte)(_state.w(GameState::kGameTime) >> 4); // no decay in the test
		_log.line(Common::String::format("Story setup: troop %u at sietch %d, raid source %d", id, target, _world.raidSource((uint)target)));
		if (what == "raid-walk") {
			int past = -1;
			for (uint i = _world.raidedPlaceCount(); i < _world.locationCount(); ++i) {
				const Location l = _world.location(i);
				if (l.isSietch() && l.latitude < _world.location(past < 0 ? (uint)target : (uint)past).latitude && _world.raidSource(i) >= 0)
					past = (int)i;
			}
			uint other = 0;
			for (uint t = 1; t <= World::kTroops && !other; ++t)
				if (t != id && t != World::kProspectorTroop && _world.troop(t).id && !_world.troop(t).harkonnen())
					other = t;
			if (past < 0 || !other) {
				_log.line("Story setup: no sietch past the walk north of the target");
				return;
			}
			_world.setLocationStatus((uint)past, (byte)(_world.location((uint)past).status & ~0x80)); // found
			_world.placeTroopForTest(other, (uint)past, Troop::kSpiceMining, 0);
			_log.line(Common::String::format("Story setup: troop %u at sietch %d past the walk, latitude %d, raid source %d (target's latitude %d)",
					other, past, _world.location((uint)past).latitude, _world.raidSource((uint)past), _world.location((uint)target).latitude));
		}
		if (what == "raid-paul") {
			_world.setPosition((uint)target, 2);
			showRoom(2);
		} else {
			_world.setPosition(0, 10);
			showRoom(10);
		}
		// Period by period until the raid (slot 4 of an even day), the roll's
		// bit set and nothing to skip.
		const byte raids = _state.b(0xc4);
		for (uint k = 0; k < 64 && _state.b(0xc4) == raids; ++k) {
			if (_world.timeSlot() == 3) {
				_state.setW(0, (uint16)(_state.w(0) | 0x8000));
				_state.vars[_world.raidSuppressOffset()] = 0;
			}
			passTime(1);
		}
		_log.line(Common::String::format("Story setup: after slot 4, sietch %d status %#x type %#x, ds:c4 %u, ds:2b %u, room %u, battle %d, ds:fd %#x",
				target, _world.location((uint)target).status, _world.location((uint)target).type, _state.b(0xc4), _state.b(0x2b), _room, _battle ? 1 : 0,
				_state.b(0xfd)));
		if (what == "raid-paul") {
			dumpScreen(_system, "raid-paul");
			return;
		}
		for (uint k = 0; k < 64 && (_world.location((uint)target).status & 2); ++k)
			passTime(1);
		_log.line(Common::String::format("Story setup: after the battle, sietch %d status %#x type %#x", target,
				_world.location((uint)target).status, _world.location((uint)target).type));
		return;
	}
	if (what == "captain") {
		// The Harkonnen captain (scripts/check_raids.sh): a defeated
		// Harkonnen troop at a fortress stands in its room 3 (316e); its
		// motivation 0x30, so one OVERPOWER THE PRISONER is not enough
		// (ds:ed 0x30 - 0x29); then at 0x20 it is: his record's flag 0x10,
		// and his lines about the fort he knows (cond 395, 435-438).
		setGamePhase(0x50);
		int fort = -1;
		uint troopId = 0;
		for (uint i = 2; i < _world.locationCount() && fort < 0; ++i) {
			const Location l = _world.location(i);
			if (l.type < Location::kFortressMin || l.type > Location::kFortressMax)
				continue;
			Common::Array<uint> ids;
			_world.troopsAt(i, ids);
			for (uint k = 0; k < ids.size() && !troopId; ++k)
				if (_world.troop(ids[k]).harkonnen())
					troopId = ids[k];
			if (troopId)
				fort = (int)i;
		}
		if (fort < 0) {
			_log.line("Story setup: no Harkonnen troop at a fortress");
			return;
		}
		_world.troopByteForTest(troopId, 0x03) |= 0x20; // defeated
		for (uint attempt = 0; attempt < 2; ++attempt) {
			_world.troopByteForTest(troopId, 0x15) = attempt ? 0x20 : 0x30;
			_world.troopByteForTest(troopId, 0x03) &= ~0x10;
			_world.setPosition((uint)fort, 3);
			showRoom(3);
			_log.line(Common::String::format("Story setup: captain troop %u at fort %d, ds:ed %#x, overpowered %d", troopId, fort,
					_state.b(0xed), _world.captainOverpowered() ? 1 : 0));
			// The DOS releases offer the verb in a companion's menu (floppy
			// CS:9bb6, CD 90bd), so Gurney comes along there; the others still
			// ask the captain.
			uint asked = World::kCaptain;
			if (_world.dos()) {
				asked = 4;
				if (inConversation())
					endConversation(); // the captain's greeting
				_world.setTravelling(asked, true);
				_world.addCompanion(asked);
				showRoom(3);
				if (inConversation())
					endConversation();
			}
			startConversation(asked);
			for (uint g = 0; g < 4 && talking(); ++g)
				advanceConversation();
			bool clicked = false;
			for (uint i = 0; i < Panel::kCommandRows && !clicked; ++i) {
				if (_rowActions[i] != kRowOverpower)
					continue;
				Common::Event event;
				event.type = Common::EVENT_LBUTTONDOWN;
				event.mouse = Common::Point(160, 163 + 8 * (int)i);
				handleEvent(event);
				clicked = true;
			}
			_log.line(Common::String::format("Story setup: OVERPOWER clicked %d, ds:ed %#x, overpowered %d, line \"%s\"", clicked ? 1 : 0,
					_state.b(0xed), _world.captainOverpowered() ? 1 : 0, _talkLastPage.c_str()));
			if (inConversation())
				endConversation();
		}
		talkThrough(World::kCaptain);
		return;
	}
	if (what == "characters") {
		// The characters' moves (scripts/check_raids.sh): CD 2170 on a
		// landing (Gurney left in the desert walks to the nearest place,
		// Duncan waiting in room 1 of a sietch goes into room 2), 1d66 a new
		// day (a record past its place's room count goes to room 1).
		byte *gurney = _state.vars + World::kCharacterTable + 4 * World::kCharacterSize;
		byte *duncan = _state.vars + World::kCharacterTable + 3 * World::kCharacterSize;
		byte *jessica = _state.vars + World::kCharacterTable + 1 * World::kCharacterSize;
		gurney[0x0f] &= 0xbf;
		duncan[0x0f] &= 0xbf;
		jessica[0x0f] &= 0xbf;
		const Location c12 = _world.location(12);
		// Gurney in the desert, two cells east of place 12 (fine 0, row = its latitude).
		_world.settleCharacterInDesert(4, (uint16)(c12.longitude + 0x200), c12.latitude, 0);
		// Duncan in room 1 of place 13; Jessica in room 9 of place 14.
		duncan[0] = 1; duncan[1] = _world.location(13).type; duncan[2] = 0x80; duncan[3] = 14;
		jessica[0] = 9; jessica[1] = _world.location(14).type; jessica[2] = 0x80; jessica[3] = 15;
		travelTo(12);
		_log.line(Common::String::format("Story setup: after landing at 12, Gurney %02x %02x %02x %02x flags %#x, Duncan room %u",
				gurney[0], gurney[1], gurney[2], gurney[3], gurney[0x0f], duncan[0]));
		passTime((uint)(World::kSlotsPerDay - _world.timeSlot()));
		_log.line(Common::String::format("Story setup: a new day, Jessica room %u", jessica[0]));
		return;
	}
	if (what == "troop-rules") {
		// The small-troop merge (6d19) and the skill decay (6d7b): two hired
		// troops at one sietch, one of 150 men; then 64 periods.
		setGamePhase(0x3c);
		reachTroopsForTest();
		uint id, place;
		if (!_world.prepareSmallRulesTest(id, place)) {
			_log.line("Story setup: no hired troop at a sietch");
			return;
		}
		uint other = 0;
		for (uint t = 1; t <= World::kTroops && !other; ++t) {
			const Troop tr = _world.troop(t);
			if (t != id && t != World::kProspectorTroop && tr.id && !tr.harkonnen() && !(tr.occupation & 0x40))
				other = t;
		}
		if (other && !_world.troop(other).hired())
			_world.rallyTroop(other);
		if (!other) {
			_log.line("Story setup: no second hired troop");
			return;
		}
		_world.placeTroopForTest(other, place, Troop::kSpiceMining, 0x40);
		_world.troopByteForTest(id, 0x1a) = 15; // 150 men
		_world.troopByteForTest(id, 0x19) = 0x80;
		_world.troopByteForTest(other, 0x1a) = 100;
		_world.troopByteForTest(id, 0x14) = _world.troopByteForTest(other, 0x14) = (byte)(_state.w(GameState::kGameTime) >> 4);
		// The skills: a miner shows spice (0x2000), army (0x4000) and ecology (0x8000).
		WRITE_LE_UINT16(&_world.troopByteForTest(other, 0x12), (uint16)(READ_LE_UINT16(&_world.troopByteForTest(other, 0x12)) | 0xe000));
		_world.troopByteForTest(other, 0x16) = 20;
		_world.troopByteForTest(other, 0x17) = 20;
		_world.troopByteForTest(other, 0x18) = 20;
		_log.line(Common::String::format("Story setup: troop %u (150 men) and troop %u (1000 men) at place %u", id, other, place));
		passTime(1);
		_log.line(Common::String::format("Story setup: after a period, troop %u occupation %#x men %u, troop %u men %u equipment %#x speech %#x",
				id, _world.troop(id).occupation, _world.troop(id).population, other, _world.troop(other).population,
				_world.troop(other).equipment, READ_LE_UINT16(&_world.troopByteForTest(other, 0x12))));
		loadDialogue();
		openMap(MapScreen::kFlat, false);
		openTroop(other, true);
		_log.line(Common::String::format("Story setup: troop %u says \"%s\"", other, _troopLine.c_str()));
		for (uint g = 0; g < 4 && nextTroopLine(); ++g)
			_log.line(Common::String::format("Story setup: troop %u says \"%s\"", other, _troopLine.c_str()));
		leaveMap();
		const uint16 now = _state.w(GameState::kGameTime);
		passTime((uint)(0x40 - (now & 0x3f)));
		_log.line(Common::String::format("Story setup: at a multiple of 64 periods, troop %u skills spice %u army %u ecology %u",
				other, _world.troopByteForTest(other, 0x16), _world.troopByteForTest(other, 0x17), _world.troopByteForTest(other, 0x18)));
		return;
	}
	if (what == "small-rules") {
		// Queue item 9 (scripts/check_small_rules.sh): the daily decay and
		// the sietch's ring (6e20), the map contact's day (7b89), the troop
		// report's duration phrase (32c7) and the harvester left behind by
		// SPECIALIZE IN ARMY (6abf).
		setGamePhase(0x14);
		reachTroopsForTest();
		_world.setPosition(0, 10);
		uint id, place;
		if (!_world.prepareSmallRulesTest(id, place)) {
			_log.line("Story setup: no hired troop at a sietch");
			return;
		}
		auto report = [&](const char *when) {
			_log.line(Common::String::format("Story setup: %s, troop %u motivation %u occupation %#x speech %#x ring %u", when, id,
					_world.troopByteForTest(id, 0x15), _world.troop(id).occupation, READ_LE_UINT16(&_world.troopByteForTest(id, 0x12)),
					_world.location(place).discoverPhase));
		};
		auto nextDay = [&]() { _world.advanceTime(World::kSlotsPerDay - _world.timeSlot()); };
		_log.line(Common::String::format("Story setup: troop %u at place %u", id, place));
		report("start");
		nextDay();
		report("after a day");
		_world.troopByteForTest(id, 0x15) = 5;
		nextDay();
		report("at 5, after a day");
		// The map contact, closed (Escape): the day in byte 0x14; the next day no decay.
		_world.troopByteForTest(id, 0x03) &= 0x0f;
		_world.troopByteForTest(id, 0x15) = 50;
		WRITE_LE_UINT16(&_world.troopByteForTest(id, 0x12), 0);
		// The saboteurs' news bit (0x8000) and a merge's (word 0x12 0x200) for the close to clear (7b7c).
		WRITE_LE_UINT16(&_world.troopByteForTest(id, 0x10), (uint16)(READ_LE_UINT16(&_world.troopByteForTest(id, 0x10)) | 0x8000));
		WRITE_LE_UINT16(&_world.troopByteForTest(id, 0x12), 0x0200);
		loadDialogue();
		openMap(MapScreen::kFlat, false);
		openTroop(id, true);
		{
			Common::Event event;
			event.type = Common::EVENT_KEYDOWN;
			event.kbd.keycode = Common::KEYCODE_ESCAPE;
			handleEvent(event);
		}
		_log.line(Common::String::format("Story setup: contact closed, byte 0x14 %u, day %u, word 0x10 %#x, word 0x12 %#x", _world.troopByteForTest(id, 0x14),
				(uint)(_state.w(GameState::kGameTime) >> 4) & 0xff, READ_LE_UINT16(&_world.troopByteForTest(id, 0x10)),
				READ_LE_UINT16(&_world.troopByteForTest(id, 0x12))));
		nextDay();
		report("contacted, after a day");
		// The duration phrase: 2, 15, 31 and 0x35 periods since the job began, then stopped.
		static const uint kAges[4] = { 2, 15, 31, 0x35 };
		for (uint k = 0; k <= 4; ++k) {
			WRITE_LE_UINT16(&_world.troopByteForTest(id, 0x0a), (uint16)(_state.w(GameState::kGameTime) - kAges[k < 4 ? k : 0]));
			if (k == 4)
				_world.troopByteForTest(id, 0x03) |= Troop::kStopped;
			stageTroopForConditions(id);
			const Common::String text = _sentences->text(_state.w(_state.nameTable + 10), false, _state);
			_log.line(Common::String::format("Story setup: duration %s: \"%s\" (ds:41 %u, ds:42 %u)",
					k < 4 ? Common::String::format("%u periods", kAges[k]).c_str() : "stopped", text.c_str(), _state.b(0x41), _state.w(0x42)));
		}
		_world.troopByteForTest(id, 0x03) &= 0x0f;
		// SPECIALIZE IN ARMY over the map contact.
		_world.troopByteForTest(id, 0x19) |= 0x80;
		_world.troopByteForTest(id, 0x15) = 90;
		_state.setB(0x0a, (byte)(_state.b(0x0a) | 0x10)); // condition 650: the troops accept to fight
		openTroop(id, true);
		auto clickRow = [&](RowAction action, int argument) -> bool {
			for (uint i = 0; i < Panel::kCommandRows; ++i) {
				if (_rowActions[i] != action || (argument >= 0 && _rowArguments[i] != argument))
					continue;
				Common::Event event;
				event.type = Common::EVENT_LBUTTONDOWN;
				event.mouse = Common::Point(160, 163 + 8 * (int)i);
				handleEvent(event);
				return true;
			}
			_log.line("Story setup: no such row");
			return false;
		};
		clickRow(kRowTroopOccupation, -1);
		clickRow(kRowSetOccupation, Troop::kMilitaryTraining);
		_log.line(Common::String::format("Story setup: after SPECIALIZE IN ARMY, troop %u occupation %#x equipment %#x, answer \"%s\"", id,
				_world.troop(id).occupation, _world.troopByteForTest(id, 0x19), _troopLine.c_str()));
		// The final attack's count (1243, 1269): four troops of 2 500 men
		// train with atomics at places 2-4, then one of them is stopped.
		uint army[4] = { 0, 0, 0, 0 };
		for (uint t = 1, n = 0; t <= World::kTroops && n < 4; ++t)
			if (t != id && t != World::kProspectorTroop && _world.troop(t).id && !_world.troop(t).harkonnen())
				army[n++] = t;
		for (uint k = 0; k < 4; ++k) {
			_world.placeTroopForTest(army[k], 2 + k % 3, Troop::kMilitaryTraining, 0x04);
			_world.troopByteForTest(army[k], 0x03) = Troop::kMilitaryTraining;
			_world.troopByteForTest(army[k], 0x1a) = 250;
		}
		const bool ready = _world.finalAttackReady();
		_world.troopByteForTest(army[0], 0x03) |= Troop::kStopped;
		_log.line(Common::String::format("Story setup: 10000 men with atomics round the palace %d, one troop of them stopped %d", ready ? 1 : 0,
				_world.finalAttackReady() ? 1 : 0));
		_mode = kMap;
		leaveMap();
		return;
	}
	if (what == "hostile-zone" || what == "hostile-zone-gurney") {
		// The Harkonnen-zone warning (scripts/check_hostile_zone.sh): from
		// the palace, a real-time flight to the Harkonnen place whose route
		// enters Harkonnen land (cell stage 0x30) soonest, the same homing
		// steps as flyToward; with Gurney aboard (ds:10, COME WITH ME) the
		// companion's cabin line, else the cockpit's WARNING.
		if (what == "hostile-zone-gurney") {
			_world.addCompanion(4);
			_world.setTravelling(4, true);
		}
		const Location home = _world.location(_world.currentLocation());
		int best = -1;
		uint bestStep = 0xffff;
		for (uint i = 1; i < _world.locationCount(); ++i) {
			if (_world.friendlyPlace(i))
				continue;
			const Location d = _world.location(i);
			uint16 lng = home.longitude;
			int16 lat = home.latitude;
			byte fraction = 0x80, heading = 0;
			for (uint step = 1; step < 200; ++step) {
				byte aim;
				if (World::compassAngle(lng, lat, d.longitude, d.latitude, aim))
					heading = aim;
				_world.travelStep(lng, lat, fraction, heading);
				if (_world.mapCell(lng, lat) == _world.mapCell(d.longitude, d.latitude))
					break;
				if (_world.cellStage(lng, lat) == 0x30) {
					if (step >= 2 && step < bestStep) {
						bestStep = step;
						best = (int)i;
					}
					break;
				}
			}
		}
		if (best < 0) {
			_log.line("Story setup: no route into Harkonnen land");
			return;
		}
		_log.line(Common::String::format("Story setup: flight to place %d, Harkonnen land from step %u", best, bestStep));
		travelTo((uint)best);
		return;
	}
	if (what == "voice-talk") {
		// scripts/check_cd_mouths.py: a talk with character dune_test_person
		// (0 Leto .. 11 the Emperor) in the palace.
		_world.setPosition(0, 10);
		showRoom(10);
		startConversation(ConfMan.hasKey("dune_test_person") ? CLIP(ConfMan.getInt("dune_test_person"), 0, 11) : 0);
		return;
	}
	if (what == "voice-contact" || what == "voice-captive") {
		// scripts/check_cd_mouths.py: contact with troop dune_test_troop (1
		// without the key) over the map. voice-captive: taken prisoner
		// (occupation byte 0x25), so its captor answers, in the Fremen's
		// folder and with his own face (a71f).
		const uint id = ConfMan.hasKey("dune_test_troop") ? CLIP(ConfMan.getInt("dune_test_troop"), 1, 32) : 1;
		setGamePhase(0x14);
		_world.setPosition(0, 10);
		_world.rallyTroop(id);
		if (what == "voice-captive")
			_world.troopByteForTest(id, 3) = 0x25;
		// The prisoner is held at a Harkonnen fortress, where the popup shows
		// the captain (CD 7a6a). dune_test_fortress: the fortress has status
		// bit 8; dune_test_sietch: the place is left a sietch. Both keep the
		// Fremen's head (CD 5d36).
		if (what == "voice-captive" && !ConfMan.hasKey("dune_test_sietch")) {
			byte *place = _state.vars + _world.troop(id).location;
			place[8] = Location::kFortressMin;
			place[10] &= ~(8 | 2);
			if (ConfMan.hasKey("dune_test_fortress"))
				place[10] |= 8;
		}
		openMap(MapScreen::kFlat, false);
		_map->setCaption(false); // no DUNE MAP popup over the head
		openTroop(id, true);
		return;
	}
	if (what == "search-equipment" || what == "voice-orders") {
		// GO & SEARCH FOR EQUIPMENT (scripts/check_search_equipment.sh):
		// every step through the troop popup's rows over the map, as a
		// player's taps. Troop 1 (Carthag-Tuek) in ecology looks for bulbs;
		// troop 2 (Carthag-Harg) in the army for krys knives.
		auto clickRow = [&](RowAction action) -> bool {
			for (uint i = 0; i < Panel::kCommandRows; ++i) {
				if (_rowActions[i] != action)
					continue;
				if (_panel.rowDisabled(i))
					_log.line(Common::String::format("Story setup: row %u (%s) is greyed", i, _panel.commandText(i) ? _panel.commandText(i) : ""));
				Common::Event event;
				event.type = Common::EVENT_LBUTTONDOWN;
				event.mouse = Common::Point(160, 163 + 8 * (int)i);
				handleEvent(event);
				return true;
			}
			_log.line("Story setup: no such row");
			return false;
		};
		auto place = [&](uint index, uint offset) -> byte & {
			return _state.vars[Location::kTableOffset + index * Location::kRecordSize + offset];
		};
		// The item only at the nearest other sietch 16-49 cells away (made
		// known), or nowhere; @p atHome also puts one at the troop's own place.
		auto stock = [&](uint from, uint item, bool anywhere, bool atHome) -> int {
			int best = -1;
			uint bestDistance = 0xffff;
			const Location h = _world.location(from);
			for (uint i = 2; i < _world.locationCount(); ++i) {
				place(i, 0x14 + item) = 0;
				const Location l = _world.location(i);
				if (i == from || !l.isSietch())
					continue;
				const uint d = MAX<uint>((uint)ABS((int16)(uint16)(l.longitude - h.longitude)) >> 8, (uint)ABS(l.latitude - h.latitude));
				// 16 cells or more, so the march does not end within the order's 7 sub-steps.
				if (d >= 16 && d < 50 && d < bestDistance) {
					bestDistance = d;
					best = (int)i;
				}
			}
			if (atHome)
				place(from, 0x14 + item) = 1;
			if (!anywhere || best < 0)
				return -1;
			place((uint)best, 10) &= 0x7f;
			place((uint)best, 0x14 + item) = 1;
			return best;
		};
		auto contact = [&](uint id, const char *when) {
			openTroop(id, true);
			_log.line(Common::String::format("Story setup: %s, troop %u says \"%s\"", when, id, _troopLine.c_str()));
			for (uint g = 0; g < 4 && nextTroopLine(); ++g)
				_log.line(Common::String::format("Story setup: %s, troop %u says \"%s\"", when, id, _troopLine.c_str()));
			_mode = kMap;
		};
		auto order = [&](uint id) {
			const byte before = _world.troop(id).motivation;
			openTroop(id, true);
			clickRow(kRowTroopOccupation);
			clickRow(kRowSearchEquipment);
			const byte motivation = _world.troop(id).motivation;
			_log.line(Common::String::format("Story setup: after the order, troop %u occupation %#x equipment %#x at place %d, motivation %u -> %u, answer \"%s\"",
					id, _world.troop(id).occupation, _world.troop(id).equipment, _world.troopPlace(id), before, motivation, _troopLine.c_str()));
			_mode = kMap;
		};
		// Marches until the troop is home again (at most 24 periods).
		auto march = [&](uint id, int target, bool takeAway) {
			bool turned = false;
			for (uint p = 0; p < 24 && (_world.troop(id).occupation & 0x40); ++p) {
				if (takeAway && target >= 0)
					place((uint)target, 0x14 + (READ_LE_UINT16(_state.vars + World::kTroopTable + (id - 1) * World::kTroopSize + 0x0e) & 0xff)) = 0;
				_world.advanceTime(1);
				const bool back = _world.troopPlace(id) != target;
				if (back && !turned && (_world.troop(id).occupation & 0x40)) {
					turned = true;
					contact(id, "on the way back");
				}
			}
			_log.line(Common::String::format("Story setup: troop %u home at place %d, occupation %#x, equipment %#x", id,
					_world.troopPlace(id), _world.troop(id).occupation, _world.troop(id).equipment));
		};
		setGamePhase(0x14);
		_world.setPosition(0, 10);
		// Both troops within contact range (ds:1174, CD 1176), whatever the
		// marches take them to: a troop too far has no order rows.
		WRITE_LE_UINT16(&_state.vars[_world.ds(0x1176)], 0xff);
		for (uint id = 1; id <= 2; ++id)
			if (!_world.troop(id).hired())
				_world.rallyTroop(id);
		_world.setTroopOccupation(1, Troop::kIrrigation);
		_world.setTroopOccupation(2, Troop::kMilitaryTraining);
		_state.vars[World::kTroopTable + 0 * World::kTroopSize + 0x19] = 0;
		_state.vars[World::kTroopTable + 1 * World::kTroopSize + 0x19] = 0;
		const uint home1 = (uint)MAX(0, _world.troopPlace(1)), home2 = (uint)MAX(0, _world.troopPlace(2));
		_log.line(Common::String::format("Story setup: troop 1 at place %u (occupation %#x), troop 2 at place %u (occupation %#x)",
				home1, _world.troop(1).occupation, home2, _world.troop(2).occupation));
		openMap(MapScreen::kFlat, false);
		if (what == "voice-orders") {
			// scripts/check_cd_voices.py: troop 1's popup stays open for the taps of the script.
			openTroop(1, true);
			return;
		}
		// 1. Below phase 0x10 the row is greyed (seg000:69f6).
		_state.setB(GameState::kPhase, 0x0f);
		openTroop(1, true);
		clickRow(kRowTroopOccupation);
		clickRow(kRowSearchEquipment);
		_log.line(Common::String::format("Story setup: phase 0xf, troop 1 occupation %#x", _world.troop(1).occupation));
		_mode = kMap;
		_state.setB(GameState::kPhase, 0x14);
		// 2. No bulbs anywhere: "I don't think I can find some bulbs ..." (0x0e).
		stock(home1, 6, false, false);
		order(1);
		// 3. Bulbs at the nearest sietch: the march, the pickup, the way back.
		const int target1 = stock(home1, 6, true, false);
		_log.line(Common::String::format("Story setup: bulbs at place %d", target1));
		order(1);
		contact(1, "on the way out");
		march(1, target1, false);
		_log.line(Common::String::format("Story setup: place %d bulbs left %u", target1, target1 >= 0 ? place((uint)target1, 0x1a) : 0));
		// 4. Everything the class needs: "I have all the equipment I need!" (0x0f).
		order(1);
		// 5. Krys at the nearest sietch, gone before troop 2 arrives: back with nothing.
		const int target2 = stock(home2, 2, true, false);
		_log.line(Common::String::format("Story setup: krys at place %d", target2));
		order(2);
		march(2, target2, true);
		// 6. Krys at troop 2's own place: the CD takes them there (0x0c);
		// the floppy only searches elsewhere, and finds none (0x0e).
		stock(home2, 2, false, true);
		order(2);
		leaveMap();
		return;
	}
	if (what == "celimyn") {
		// Celimyn-Tuek (names 0x0c, 0x05): its discovery phase (location
		// byte 0x0b) at new game, whether the flight search would find it
		// just before and at phase 0x58, and the byte after a save and
		// reload with the in-memory byte put back to the original's 0xff
		// (scripts/check_celimyn_tuek.sh, option off and on).
		int place = -1;
		for (uint i = 0; i < _world.locationCount() && place < 0; ++i)
			if (_world.location(i).firstName == 0x0c && _world.location(i).lastName == 0x05)
				place = (int)i;
		if (place < 0) {
			_log.line("Story setup: Celimyn-Tuek not found");
			return;
		}
		const byte phase = _state.b(GameState::kPhase);
		_log.line(Common::String::format("Story setup: Celimyn-Tuek is place %d, status %#x, discovery phase %#x", place,
				_world.location(place).status, _world.location(place).discoverPhase));
		_state.setB(GameState::kPhase, 0x57);
		const bool before = _world.discoverable(place);
		_state.setB(GameState::kPhase, 0x58);
		const bool at = _world.discoverable(place);
		_state.setB(GameState::kPhase, phase);
		_log.line(Common::String::format("Story setup: Celimyn-Tuek findable at phase 0x57 %s, at 0x58 %s",
				before ? "yes" : "no", at ? "yes" : "no"));
		_state.vars[Location::kTableOffset + place * Location::kRecordSize + 11] = 0xff;
		saveSlot(2);
		loadSlot(2);
		_log.line(Common::String::format("Story setup: Celimyn-Tuek after a save with 0xff and a load: discovery phase %#x",
				_world.location(place).discoverPhase));
		return;
	}
	if (what == "letodead") {
		// Right after the Duke's death (phase 0x4c, CD sub_11166), reached
		// here in one step, past the 0x38 at which he leaves: the throne room.
		// As in the original Leto still stands there and is listed; with
		// dune_fix_leto_loop he is gone (scripts/check_leto_loop.sh).
		setGamePhase(0x4c);
		_pendingScene = 0;
		while (_world.visionCount())
			_world.dequeueVision();
		_world.setPosition(0, 10);
		showRoom(10);
		Common::Array<byte> people;
		_world.peopleInRoom(people);
		Common::String list;
		for (uint i = 0; i < people.size(); ++i)
			list += Common::String::format(" %u", people[i]);
		_log.line(Common::String::format("Story setup: the throne room after Leto's death, people:%s", list.c_str()));
		return;
	}
	if (what == "ecology-win") {
		ecologyWinSetup();
		return;
	}
	if (what == "endless-play" || what == "final-battle") {
		endlessPlaySetup(what == "endless-play");
		return;
	}
	if (what == "ending-credits") {
		// Assisted fixture (DES-252): set up final-battle state, then enter the
		// Baron's hall so endingCreditsSlideshow emits all 16 slides.
		// forceRules(true) overrides skipsRules() so showRoom(2) sets the pending
		// scene; dune_scene_scripts must also be set to let maybeStartScene run it.
		endlessPlaySetup(false);
		forceRules(true);
		showRoom(2);
		return;
	}
	if (what == "water-of-life" || what == "voice-water") {
		waterOfLifeSetup();
		return;
	}
	if (what == "comm" || what == "comm-final" || what == "comm-thufir" || what == "shipment" || what == "glitch-spice") {
		_state.setB(GameState::kPhase, 0x14);
		_world.firstVision();
		runPhaseTriggers();
		while (_world.visionCount())
			_world.dequeueVision();
		byte *duncan = _state.vars + World::kCharacterTable + 3 * World::kCharacterSize;
		duncan[0] = 8;
		duncan[1] = Location::kPalace;
		duncan[3] = 1;
		_state.setW(World::kSpiceStock, 200);
		_world.setPosition(0, 8);
		if (what == "comm-final") {
			// Only the Emperor's last answer (variant 0x0c, 24a3) waits.
			_state.setB(0xc8, 0);
			_state.setB(0xc9, 0);
			_world.addSighting(0x0c0b);
		}
		if (what == "comm-thufir") {
			// Thufir Hawat listens too: he has something to say after a
			// message (DIALOGUE list 4, conditions 141-143, ds:23 == 6).
			byte *thufir = _state.vars + World::kCharacterTable + 2 * World::kCharacterSize;
			thufir[0] = 8;
			thufir[1] = Location::kPalace;
			thufir[3] = 1;
		}
		if (what == "glitch-spice") {
			// The Emperor's first demand, already seen: the message the
			// floppy's shipment can be repeated with.
			_world.addSighting(0x020b);
			byte variant = 0;
			_world.viewSighting(_world.sightingCount() - 1, variant);
		}
		showRoom(8);
		if (what == "glitch-spice") {
			_state.setW(World::kSpiceStock, 150);
			_state.setW(World::kDemand, 100);
			_state.setB(World::kShipmentFlags, _state.b(World::kShipmentFlags) | 0x30);
		}
		if (what == "shipment" || what == "glitch-spice") {
			// 100 (x 10 kg) agreed with Duncan and armed (ds:c0, ds:1158):
			// it leaves as Paul next walks into this room.
			_state.setW(World::kAgreed, 100);
			if (!_world.floppy())
				_state.setW(0x1158, 0xffff); // the CD's latch; the floppy has no such word
		}
	}
}

// ---- The Water of Life (scripts/check_water_of_life.sh) --------------------------------

void GameScreen::waterOfLifeSetup() {
	// Stilgar's offer (DIALOGUE 5 list 1, conditions 299-301: a sietch,
	// room 4, ds:0a bit 1 clear), answered three ways: REFUSE, ACCEPT with
	// charisma >= 100 (Paul lives, CD seg000:2ccf / floppy 2f96), then
	// Jessica's lesson (a186: unlimited range), and ACCEPT below 100 (the
	// death, ds:46d9 / floppy ds:4235 = 3). Stilgar travels with Paul.
	_world.firstVision();
	while (_world.visionCount())
		_world.dequeueVision();
	setGamePhase(0x50);
	_pendingScene = 0;
	// Stilgar met (ds:0a bit 4, persons_met ds:0e bit 5), Jessica too.
	_state.vars[World::kPaulEvents] |= 0x10;
	_state.setW(GameState::kPersonsMet, (uint16)(_state.w(GameState::kPersonsMet) | 0x22));
	int sietch = -1;
	for (uint i = 2; i < _world.locationCount() && sietch < 0; ++i) {
		const Location l = _world.location(i);
		if (!l.isSietch())
			continue;
		_world.setPosition(i, 1);
		refreshRooms();
		if (_rooms.size() >= 4)
			sietch = (int)i;
	}
	if (sietch < 0) {
		_log.line("Story setup: no sietch with a room 4");
		return;
	}
	auto events = [&]() { return _state.b(World::kPaulEvents); };
	auto report = [&](const char *when) {
		_log.line(Common::String::format("Story setup: %s: ds:0a %#x, ds:d5 %#x, charisma %u, range %u, day %u period %u",
				when, events(), _state.b(0xd5), _state.b(0x29), _world.contactRange(), _world.day(), _world.timeSlot()));
	};
	Common::String logged;
	auto say = [&](const char *who) {
		if (_mode == kTalk && !_talkLastPage.empty() && _talkLastPage != logged && (logged = _talkLastPage, true))
			_log.line(Common::String::format("Story setup: %s says \"%s\"", who, _talkLastPage.c_str()));
	};
	// Talk to Stilgar until his question, answer it, then to the end.
	auto offer = [&](byte choice) {
		_world.setPosition((uint)sietch, 4);
		showRoom(4);
		startConversation(5);
		for (uint g = 0; g < 20 && _mode == kTalk && !_talkBargain; ++g) {
			say("Stilgar");
			if (_talkEnded)
				break;
			advanceConversation();
		}
		if (!_talkBargain) {
			_log.line("Story setup: Stilgar asks nothing");
			return;
		}
		say("Stilgar");
		answerQuestion(choice);
		for (uint g = 0; g < 20 && _mode == kTalk && !_talkEnded; ++g) {
			say("Stilgar");
			advanceConversation();
		}
		say("Stilgar");
		if (inConversation())
			endConversation();
	};
	_state.setW(GameState::kPersonsWith, (uint16)(_state.w(GameState::kPersonsWith) | 0x20));
	_state.vars[World::kPaulEvents] &= (byte)~0x0a;
	_state.setB(0x29, 120);
	_log.line(Common::String::format("Story setup: Stilgar at place %d room 4 (type %#x)", sietch, _world.placeType()));
	report("start");
	if (ConfMan.hasKey("dune_story_setup") && ConfMan.get("dune_story_setup") == "voice-water") {
		// scripts/check_cd_voices.py: the script's taps talk to him and accept.
		_world.setPosition((uint)sietch, 4);
		showRoom(4);
		return;
	}
	_log.line("Story setup: case 1, REFUSE");
	offer(2);
	report("after REFUSE");
	_log.line("Story setup: case 2, ACCEPT with charisma 120");
	offer(1);
	report("after ACCEPT");
	// Jessica's lesson with ds:d5 = 0xff (her lines 76-78, event 8, a186).
	_state.setW(GameState::kPersonsWith, (uint16)(_state.w(GameState::kPersonsWith) | 0x02));
	showRoom(_world.room());
	startConversation(1);
	for (uint g = 0; g < 20 && _mode == kTalk && !_talkEnded; ++g) {
		say("Jessica");
		advanceConversation();
	}
	say("Jessica");
	if (inConversation())
		endConversation();
	report("after Jessica");
	// A day later ds:d5 has not moved (0 or 0xff stay, seg000:1c62).
	_world.advanceTime(World::kSlotsPerDay);
	report("a day later");
	_log.line("Story setup: case 3, ACCEPT with charisma 50");
	_state.setW(GameState::kPersonsWith, (uint16)(_state.w(GameState::kPersonsWith) & ~0x02));
	_state.vars[World::kPaulEvents] &= (byte)~0x0a;
	_state.setB(0x29, 50);
	offer(1);
	report("after the fatal ACCEPT");
}

// ---- The end-game paths (scripts/check_ecology_win.sh, check_endless_play.sh) ---------

namespace {
Common::String placeLine(World &world, uint index) {
	const Location l = world.location(index);
	return Common::String::format("place %u type %#x status %#x density %u", index, l.type, l.status, l.spiceDensity);
}
} // namespace

void GameScreen::ecologyWinSetup(bool wholePlanetGreen, bool finishPalace) {
	// The vegetation's own route to the end (queue item 3b). Every fort but
	// one is taken; a sietch's vegetation disc is pointed at the last fort,
	// then at the Harkonnen palace. The disc's callback (CD seg000:653a,
	// floppy 72da) takes a Harkonnen place under it through the fortress-won
	// routine (CD 7443, floppy 81a7): the last fort starts the final attack
	// (ds:c2 = 1, 7493 / 81f7) and Thufir says so. The CD spares the palace
	// (6582: cmp di, 138h); the floppy takes it, and the Baron's hall is
	// open: Paul walks in and the game ends.
	firstVisionForSetup();
	speedrunActionPause(true);
	if (_quitRequested)
		return;
	setGamePhase(0x58);
	speedrunActionPause(false);
	if (_quitRequested)
		return;
	_pendingScene = 0;
	int fort = -1, sietch = -1;
	for (uint i = 2; i < _world.locationCount(); ++i) {
		const Location l = _world.location(i);
		if (fort < 0 && l.isFortress())
			fort = (int)i;
		else if (sietch < 0 && l.isSietch() && i != 0)
			sietch = (int)i;
	}
	if (fort < 0 || sietch < 0) {
		_log.line("Story setup: no fort or sietch");
		return;
	}
	speedrunActionPause(true);
	if (_quitRequested)
		return;
	const uint left = _world.takeFortsForTest(fort);
	speedrunActionPause(false);
	if (_quitRequested)
		return;
	_log.line(Common::String::format("Story setup: forts taken but place %d, %u Harkonnen place(s) left, stage %u, %s",
			fort, left, _state.b(0xc2), placeLine(_world, (uint)fort).c_str()));
	speedrunActionPause(true);
	if (_quitRequested)
		return;
	_world.greenOverForTest((uint)sietch, (uint)fort, 2);
	speedrunActionPause(false);
	if (_quitRequested)
		return;
	_log.line(Common::String::format("Story setup: after the vegetation at place %d: stage %u, %s", fort,
			_state.b(0xc2), placeLine(_world, (uint)fort).c_str()));
	// Thufir's advice (DIALOGUE 2 list 1, condition 127: ds:c2 == 1).
	byte *thufir = _state.vars + World::kCharacterTable + 2 * World::kCharacterSize;
	thufir[0] = 10;
	thufir[1] = Location::kPalace;
	thufir[2] = 0x80;
	thufir[3] = 1;
	_state.setB(World::kUnread, 0); // no COMM message waiting ("View the message before anything else.")
	_world.setPosition(0, 10);
	speedrunShowRoom(10, true);
	Common::String logged;
	speedrunActionPause(true);
	if (_quitRequested)
		return;
	startConversation(2);
	speedrunActionPause(false);
	if (_quitRequested)
		return;
	for (uint g = 0; g < 30 && _mode == kTalk && !_talkEnded; ++g) {
		if (_talkLastPage != logged) {
			logged = _talkLastPage;
			_log.line(Common::String::format("Story setup: Thufir says \"%s\"", logged.c_str()));
		}
		speedrunActionPause(true);
		if (_quitRequested)
			return;
		advanceConversation();
		speedrunActionPause(false);
		if (_quitRequested)
			return;
	}
	if (inConversation()) {
		speedrunActionPause(true);
		if (_quitRequested)
			return;
		endConversation();
		speedrunActionPause(false);
	}
	// A day on: no demand from the Emperor once ds:c2 is set (seg000:20ae).
	const uint16 shipments = _state.b(World::kShipments);
	speedrunActionPause(true);
	if (_quitRequested)
		return;
	_world.advanceTime(World::kSlotsPerDay);
	speedrunActionPause(false);
	if (_quitRequested)
		return;
	_log.line(Common::String::format("Story setup: a day later, demands %u -> %u, stage %u", shipments,
			_state.b(World::kShipments), _state.b(0xc2)));
	// The palace under the disc.
	speedrunActionPause(true);
	if (_quitRequested)
		return;
	_world.greenOverForTest((uint)sietch, 1, 2);
	speedrunActionPause(false);
	if (_quitRequested)
		return;
	const bool held = _world.friendlyPlace(1);
	_log.line(Common::String::format("Story setup: after the vegetation at the Harkonnen palace: %s, %s, stage %u",
			placeLine(_world, 1).c_str(), held ? "taken" : "still Harkonnen", _state.b(0xc2)));
	if (wholePlanetGreen) {
		// The normal globe renders sprouting terrain as green. Finish the
		// assisted ecology demonstration only after the vegetation has taken
		// the last fort and palace, so their takeover callbacks still run.
		Common::Array<byte> &planet = _world.map();
		for (uint cell = 0x188; cell < 0xc5f9 && cell < planet.size(); ++cell)
			if ((planet[cell] & 0x0f) < 8)
				planet[cell] = (byte)((planet[cell] & 0xcf) | 0x10);
		_world.computeAreas();
		_log.line("Ecology: all mapped desert terrain is sprouting green");
		speedrunActionPause(true);
		if (_quitRequested)
			return;
		openMap(MapScreen::kGlobe, false);
		speedrunActionPause(false);
		if (_quitRequested)
			return;
		speedrunPause(5000);
	}
	if (!held && finishPalace) {
		// The CD's vegetation cannot take either palace. The watched ecology
		// demonstration finishes with the existing assisted final-battle
		// fixture, leaving the CD ecology rule intact. The regression setup
		// keeps its original fatal-arrival case when finishPalace is false.
		speedrunLog("Ecology: assisted final military attack required for the CD palace");
		endlessPlaySetup(false);
		return;
	}
	// Paul flies in (the arrival rule, seg000:503c) and walks to room 2.
	forceRules(true);
	_world.setPosition(1, 1);
	if (arrivalIsFatal(1)) {
		_log.line("Story setup: Paul is shot at the Harkonnen palace");
		return;
	}
	_log.line("Story setup: Paul lands at the Harkonnen palace");
	speedrunShowRoom(1, true);
	speedrunShowRoom(2, true);
	_log.line(Common::String::format("Story setup: in room 2 of the palace, phase %#x", _state.b(GameState::kPhase)));
}

void GameScreen::epidemicSetup() {
	// The Fremen epidemic (FINDINGS.md "The Fremen epidemic";
	// scripts/check_epidemic.sh): phase 0x5c with three hired troops at two
	// sietches (two at the first), Paul at the palace. The days pass until
	// the picker strikes the first sietch, then the second; the chief's
	// message, the contact lines and greyed rows, Stilgar's line; Chani is
	// brought to each sietch and told to stay; the cures, phase 0x60; a
	// cured troop's contact brings phase 0x64: Chani held in a fortress.
	enum { Stilgar = 5, Chani = 7 };
	auto speech = [&](uint id) {
		return READ_LE_UINT16(_state.vars + World::kTroopTable + (id - 1) * World::kTroopSize + 0x12);
	};
	auto state = [&](const char *when, uint a, uint b, uint c) {
		_log.line(Common::String::format("Story setup: %s: day %u slot %u, phase %#x, ds:f8 %u, ds:f9 %#x, ill place %d; troop %u occ %#x speech %#x, troop %u occ %#x speech %#x, troop %u occ %#x speech %#x",
				when, _world.day(), _world.timeSlot(), _state.b(GameState::kPhase), _state.b(0xf8), _state.b(0xf9), _world.illnessPlace(),
				a, _world.troop(a).occupation, speech(a), b, _world.troop(b).occupation, speech(b), c, _world.troop(c).occupation, speech(c)));
	};
	auto clickRow = [&](RowAction action) -> bool {
		for (uint i = 0; i < Panel::kCommandRows; ++i) {
			if (_rowActions[i] != action)
				continue;
			_log.line(Common::String::format("Story setup: row %u (%s)%s", i, _panel.commandText(i) ? _panel.commandText(i) : "",
					_panel.rowDisabled(i) ? " is greyed" : ""));
			if (_panel.rowDisabled(i))
				return false;
			Common::Event event;
			event.type = Common::EVENT_LBUTTONDOWN;
			event.mouse = Common::Point(160, 163 + 8 * (int)i);
			handleEvent(event);
			return true;
		}
		return false;
	};
	auto contact = [&](uint id, const char *when) {
		openTroop(id, true);
		_log.line(Common::String::format("Story setup: %s, troop %u says \"%s\"", when, id, _troopLine.c_str()));
		for (uint g = 0; g < 6 && nextTroopLine(); ++g)
			_log.line(Common::String::format("Story setup: %s, troop %u says \"%s\"", when, id, _troopLine.c_str()));
	};
	auto closeContact = [&]() {
		Common::Event event;
		event.type = Common::EVENT_KEYDOWN;
		event.kbd.keycode = Common::KEYCODE_ESCAPE;
		handleEvent(event);
		_mode = kRoom;
	};
	auto talkTo = [&](uint who) {
		startConversation(who);
		for (uint guard = 0; talking() && guard < 40; ++guard)
			advanceConversation();
	};
	auto verb = [&](uint who) {
		_talkWho = who;
		_mode = kTalk;
		// The verb follows the state the menu was built with.
		_talkCompanionWasFollowing = (_state.w(GameState::kPersonsWith) >> who) & 1;
		companionVerb();
		for (uint guard = 0; talking() && guard < 40; ++guard)
			advanceConversation();
		endConversation();
	};
	// Periods pass until: 1 one ill place, 2 two, 3 troop a cured, 4 phase 0x60.
	uint a = 0;
	auto done = [&](uint until) -> bool {
		switch (until) {
		case 1: return _state.b(0xf8) >= 1;
		case 2: return _state.b(0xf8) >= 2;
		case 3: return (speech(a) & 0x800) != 0;
		default: return _state.b(GameState::kPhase) >= 0x60;
		}
	};
	auto passUntil = [&](uint maxPeriods, uint until) -> uint {
		uint periods = 0;
		for (; periods < maxPeriods && !done(until); ++periods)
			_world.advanceTime(1);
		applyStory();
		return periods;
	};

	_world.firstVision();
	setGamePhase(0x5c);
	while (_world.visionCount())
		_world.dequeueVision();
	// The contacts below are made from the palace: Paul's powers reach far
	// enough by this chapter (ds:1176).
	_state.setW(_world.ds(0x1176), 0x200);
	// The jump passes chapter 0x48 (floppy 1502-1514), which makes Chani a
	// companion who travels: her record's byte 0x0f gets 0x10 and loses 0x02,
	// and without that she stays behind as Paul flies off.
	byte &chaniFlags = _state.vars[World::kCharacterTable + Chani * World::kCharacterSize + 15];
	chaniFlags = (byte)((chaniFlags | 0x10) & ~2);
	_state.setB(World::kShipmentFlags, 0);
	_world.setPosition(0, 10);
	// Three Fremen troops at two sietches away from the palace, not Tuono-Timin
	// (place 16, which the CD's picker leaves out).
	uint ids[3] = { 0, 0, 0 };
	uint places[2] = { 0, 0 };
	uint found = 0;
	for (uint id = 1; id <= World::kTroops && found < 2; ++id) {
		const Troop t = _world.troop(id);
		const int at = _world.troopPlace(id);
		if (!t.id || t.harkonnen() || at <= 0 || at == 16 || !_world.location((uint)at).isSietch())
			continue;
		if (found == 1 && (uint)at == places[0])
			continue;
		ids[found] = id;
		places[found++] = (uint)at;
	}
	for (uint id = 1; id <= World::kTroops && found == 2 && !ids[2]; ++id) {
		const Troop t = _world.troop(id);
		if (t.id && !t.harkonnen() && id != ids[0] && id != ids[1] && _world.troopPlace(id) >= 0)
			ids[2] = id;
	}
	if (!ids[2]) {
		_log.line("Story setup: no troops for the epidemic");
		return;
	}
	a = ids[0];
	const uint b = ids[2], c = ids[1];
	const uint p = places[0], q = places[1];
	for (uint k = 0; k < 3; ++k)
		if (!_world.troop(ids[k]).hired())
			_world.rallyTroop(ids[k]);
	_world.placeTroopForTest(a, p, Troop::kSpiceMining, 0);
	_world.placeTroopForTest(b, p, Troop::kMilitaryTraining, 0);
	_world.placeTroopForTest(c, q, Troop::kSpiceMining, 0);
	_world.markDiscovered(p);
	_world.markDiscovered(q);
	_world.setLocationStatus(p, _world.location(p).status & 0x7f);
	_world.setLocationStatus(q, _world.location(q).status & 0x7f);
	_log.line(Common::String::format("Story setup: troops %u and %u at place %u, troop %u at place %u; illness from day %u",
			a, b, p, c, q, (uint)_state.w(0x1156) + 1));
	state("start", a, b, c);

	// 1. The first sietch falls ill (1e43): the one with the most working troops.
	uint periods = passUntil(6 * World::kSlotsPerDay, 1);
	state(Common::String::format("first illness after %u period(s)", periods).c_str(), a, b, c);
	_log.line(Common::String::format("Story setup: motivation modifier of troop %u at phase %#x: %u (motivation %u)", a,
			_state.b(GameState::kPhase), _world.motivationModifier(a), _world.troop(a).motivation));
	if (_world.visionCount())
		presentVision(true); // "There is a strange disease here in ..."
	endConversation();
	// 2. A day later it spreads to the next sietch (the phase is still 0x5c).
	periods = passUntil(2 * World::kSlotsPerDay, 2);
	state(Common::String::format("second illness after %u period(s)", periods).c_str(), a, b, c);
	while (_world.visionCount())
		_world.dequeueVision();
	// 3. Over the map: the ill troop's lines, its greyed rows.
	openMap(MapScreen::kFlat, false);
	contact(a, "ill");
	clickRow(kRowTroopOccupation);
	clickRow(kRowEquipment);
	clickRow(kRowMoveTroop);
	closeContact();
	leaveMap();
	// 4. Stilgar names the latest place (94f3 -> 9519): "We have to go to ... to stem the epidemic."
	talkTo(Stilgar);
	endConversation();
	// 5. Chani is brought to the first sietch's room 2 and told to stay.
	_state.setW(GameState::kPersonsWith, _state.w(GameState::kPersonsWith) | (1 << Chani));
	_world.addCompanion(Chani);
	travelTo(p);
	showRoom(2);
	talkTo(Chani);
	verb(Chani); // STAY HERE: "OK Paul! I'm staying here to cure the Fremen..." (action 11: phase 0x5d)
	state("Chani stays", a, b, c);
	showRoom(1); // away from her room, or the cure stands still (ds:12 bit 7)
	updateRoomVars();
	periods = passUntil(3 * World::kSlotsPerDay, 3);
	state(Common::String::format("first cure after %u period(s)", periods).c_str(), a, b, c);
	if (_world.visionCount())
		presentVision(true); // "Paul, I'm so happy! I've managed to cure everybody, here in ..."
	endConversation();
	// 6. The second sietch: COME WITH ME at the first (her first-meeting
	// lines, with their phase action, are left alone: a real game has said
	// them), STAY HERE at the second.
	showRoom(2);
	verb(Chani);
	travelTo(q);
	showRoom(2);
	talkTo(Chani);
	verb(Chani);
	showRoom(1);
	updateRoomVars();
	periods = passUntil(3 * World::kSlotsPerDay, 4);
	state(Common::String::format("second cure after %u period(s)", periods).c_str(), a, b, c);
	while (_world.visionCount())
		_world.dequeueVision();
	const byte *r = _state.vars + World::kCharacterTable + Chani * World::kCharacterSize;
	_log.line(Common::String::format("Story setup: Chani's record %02x %02x %02x %02x", r[0], r[1], r[2], r[3]));
	// 7. A cured troop's contact: phase 0x64, Chani held in a fortress, Feyd-Rautha's message.
	travelTo(0);
	showRoom(1);
	openMap(MapScreen::kFlat, false);
	contact(c, "cured");
	closeContact();
	leaveMap();
	_log.line(Common::String::format("Story setup: after the contact, phase %#x, Chani's record %02x %02x %02x %02x, ds:f2 %#x, troop %u speech %#x",
			_state.b(GameState::kPhase), r[0], r[1], r[2], r[3], _state.w(0xf2), c, speech(c)));
	_log.line(Common::String::format("Story setup: motivation modifier of troop %u at phase %#x: %u (motivation %u)", c,
			_state.b(GameState::kPhase), _world.motivationModifier(c), _world.troop(c).motivation));
	talkTo(Stilgar); // "We all like Chani a lot..."
	endConversation();
}

void GameScreen::glitchSetup(const Common::String &what) {
	// The glitches a player's guide lists for the floppy release (FINDINGS.md
	// "Known glitches of the originals"; scripts/check_known_glitches.py).
	// glitch-duke: the story from Stilgar's chapter (0x2c) on, in the order
	// of dune_glitch_order: "talk" (Gurney, the Baron's message, the Duke,
	// Thufir, the Duke, Duncan) or "smugglers" (a smugglers' village before
	// the Duke has left, where the release lets Paul find one).
	// glitch-gurney: Gurney's STAY HERE at a sietch with a troop training for
	// war, from the phase dune_glitch_phase (hex) on; from 0x5c with Chani
	// travelling with Paul.
	// glitch-training: Gurney already stays there when the troop starts to
	// train, and a period passes (CD 6c46).
	// glitch-chani: the epidemic up to a first cure, Chani with Paul again,
	// Gurney's STAY HERE (phase 0x60); the state there is saved in slot 2 and,
	// with dune_fix_lost_chani, the story is played on to 0x68.
	// glitch-chani-load: slot 2 loaded, and the same from there.
	enum { Leto = 0, Thufir = 2, Duncan = 3, Gurney = 4, Stilgar = 5, Chani = 7, kThrone = 10, kSmugglers = 13 };
	const byte *records = _state.vars + World::kCharacterTable;
	auto state = [&](const char *when) {
		const byte *leto = records, *chani = records + Chani * World::kCharacterSize;
		Common::Array<byte> in;
		peopleAtCurrentPosition(in);
		Common::String list;
		for (uint i = 0; i < in.size(); ++i)
			list += Common::String::format(" %u", in[i]);
		_log.line(Common::String::format("Story setup: %s: phase %#x, Leto's record %02x %02x %02x %02x, Chani's %02x %02x %02x %02x, with Paul %#x, place %u room %u, people:%s, ds:12 %#x",
				when, _state.b(GameState::kPhase), leto[0], leto[1], leto[2], leto[3], chani[0], chani[1], chani[2],
				chani[3], _state.w(GameState::kPersonsWith), _world.currentLocation(), _world.room(), list.c_str(),
				_state.w(GameState::kPersonsInRoom)));
	};
	auto finishTalk = [&](uint who) {
		for (uint guard = 0; talking() && guard < 40; ++guard) {
			if (_talkBargain)
				break;
			Common::String text;
			for (uint i = 0; i < _talkLines.size(); ++i)
				text += _talkLines[i] + " ";
			_log.line(Common::String::format("Story setup: %u says: %s", who, text.c_str()));
			advanceConversation();
		}
		if (inConversation())
			endConversation();
		applyStory();
		while (_world.visionCount())
			_world.dequeueVision();
		_pendingScene = 0;
	};
	auto talkTo = [&](uint who) {
		startConversation(who);
		finishTalk(who);
	};
	// Talk to a person of the palace in his own room.
	auto visit = [&](uint who) {
		if (_world.currentLocation() != 0)
			travelTo(0);
		const byte room = records[who * World::kCharacterSize];
		showRoom(room);
		talkTo(who);
		state(characterName(who));
	};
	auto verb = [&](uint who) {
		startConversation(who);
		companionVerb();
		finishTalk(who);
	};
	auto join = [&](uint who) {
		_world.settleCharacter(who);
		_world.setTravelling(who, true);
		_world.addCompanion(who);
	};

	// Chani after phase 0x60: at the palace, STAY HERE and COME WITH ME
	// there, the cured troop's contact (0x64), her prison, her line (0x68).
	auto restOfStory = [&](uint cured) {
		const byte *chani = records + Chani * World::kCharacterSize;
		travelTo(0);
		showRoom(kThrone);
		state("back at the palace");
		talkTo(Stilgar);
		verb(Chani);
		state("after Chani's STAY HERE");
		verb(Chani);
		state("after Chani's COME WITH ME");
		openMap(MapScreen::kFlat, false);
		openTroop(cured, true);
		for (uint g = 0; g < 8; ++g) {
			_log.line(Common::String::format("Story setup: troop %u says: %s", cured, _troopLine.c_str()));
			if (!nextTroopLine())
				break;
		}
		Common::Event event;
		event.type = Common::EVENT_KEYDOWN;
		event.kbd.keycode = Common::KEYCODE_ESCAPE;
		handleEvent(event);
		_mode = kRoom;
		leaveMap();
		applyStory();
		while (_world.visionCount())
			_world.dequeueVision();
		_pendingScene = 0;
		showRoom(kThrone);
		state("after the cured troop's contact");
		const int fort = (int)chani[3] - 1;
		if (chani[0] != 3 || fort < 2) {
			_log.line("Story setup: Chani is not in a fortress");
			return;
		}
		_world.winFortForTest((uint)fort);
		forceRules(true);
		travelTo((uint)fort);
		forceRules(false);
		showRoom(3);
		state("Chani's prison");
		talkTo(Chani);
		state("after her line");
		verb(Chani);
		state("after her COME WITH ME");
	};

	if (what == "glitch-chani-load") {
		if (!loadSlot(2)) {
			_log.line("Story setup: no save in slot 2");
			return;
		}
		state("loaded");
		uint cured = 0;
		for (uint id = 1; id <= World::kTroops && !cured; ++id)
			if (READ_LE_UINT16(_state.vars + World::kTroopTable + (id - 1) * World::kTroopSize + 0x12) & 0x800)
				cured = id;
		if (cured)
			restOfStory(cured);
		return;
	}

	firstVisionForSetup();
	_state.setB(World::kShipmentFlags, 0);
	_world.setPosition(0, kThrone);
	// A hired troop at a sietch away from the palace, for Gurney to train.
	uint troop = 0;
	for (uint id = 1; id <= World::kTroops && !troop; ++id) {
		const Troop t = _world.troop(id);
		const int at = _world.troopPlace(id);
		if (t.id && !t.harkonnen() && id != World::kProspectorTroop && at > 1 && _world.location((uint)at).isSietch())
			troop = id;
	}
	if (!troop) {
		_log.line("Story setup: no troop for Gurney");
		return;
	}
	const uint sietch = (uint)_world.troopPlace(troop);
	if (!_world.troop(troop).hired())
		_world.rallyTroop(troop);
	_world.markDiscovered(sietch);
	// Stilgar's place (0x2c) is where the Duke speaks of him.
	const Common::String phaseKey = ConfMan.hasKey("dune_glitch_phase") ? ConfMan.get("dune_glitch_phase") : "0x2c";
	const byte start = (byte)strtoul(phaseKey.c_str(), nullptr, 16);
	if (what == "glitch-gurney" && start >= 0x5c && start < 0x60) {
		setGamePhase(0x48); // Chani met: from here on she travels with Paul
		_pendingScene = 0;
	}
	setGamePhase(what == "glitch-gurney" ? start : 0x2c);
	_pendingScene = 0;
	while (_world.visionCount())
		_world.dequeueVision();
	showRoom(kThrone);
	auto gurneyStays = [&](bool trained) {
		join(Gurney);
		_world.placeTroopForTest(troop, sietch, trained ? Troop::kMilitaryTraining : Troop::kSpiceMining, 0);
		travelTo(sietch);
		showRoom(1);
		state("at the sietch");
		verb(Gurney);
		state("after Gurney's STAY HERE");
	};

	if (what == "glitch-training") {
		setGamePhase(0x2e);
		gurneyStays(false);
		_world.placeTroopForTest(troop, sietch, Troop::kMilitaryTraining, 0);
		travelTo(0);
		showRoom(kThrone);
		passTime(1);
		applyStory();
		state("a period after the troop started to train");
		return;
	}

	if (what == "glitch-gurney") {
		if (start >= 0x5c && start < 0x60)
			join(Chani);
		state("before");
		gurneyStays(true);
		if (start < 0x5c || start >= 0x60)
			return;
		travelTo(0);
		showRoom(kThrone);
		state("back at the palace");
		for (uint day = 0; day < 4; ++day)
			passTime(World::kSlotsPerDay);
		applyStory();
		showRoom(kThrone);
		state("four days later");
		verb(Chani); // STAY HERE: the record stays where 11cb put it
		state("after Chani's STAY HERE");
		talkTo(Stilgar);
		return;
	}

	if (what == "glitch-chani") {
		// Two more hired troops at sietches of their own; the one above is
		// Gurney's pupil, out of the epidemic's way until Chani has cured.
		uint ids[2] = { 0, 0 };
		uint places[2] = { 0, 0 };
		uint found = 0;
		for (uint id = 1; id <= World::kTroops && found < 2; ++id) {
			const Troop t = _world.troop(id);
			const int at = _world.troopPlace(id);
			if (!t.id || t.harkonnen() || id == troop || id == World::kProspectorTroop || at <= 1 || at == 16 ||
					(uint)at == sietch || (found && (uint)at == places[0]) || !_world.location((uint)at).isSietch())
				continue;
			ids[found] = id;
			places[found++] = (uint)at;
		}
		if (found < 2) {
			_log.line("Story setup: no troops for the epidemic");
			return;
		}
		_world.placeTroopForTest(troop, sietch, Troop::kSpiceMining, 0);
		for (uint k = 0; k < 2; ++k) {
			if (!_world.troop(ids[k]).hired())
				_world.rallyTroop(ids[k]);
			_world.placeTroopForTest(ids[k], places[k], Troop::kSpiceMining, 0);
			_world.markDiscovered(places[k]);
			_world.setLocationStatus(places[k], _world.location(places[k]).status & 0x7f);
		}
		// Chapter 0x48 makes her a companion who travels (floppy 1502-1514).
		byte &flags = _state.vars[World::kCharacterTable + Chani * World::kCharacterSize + 15];
		flags = (byte)((flags | 0x10) & ~2);
		setGamePhase(0x5c);
		_pendingScene = 0;
		_state.setW(_world.ds(0x1176), 0x200); // the contact below is from the palace
		for (uint period = 0; period < 8 * World::kSlotsPerDay && _state.b(0xf8) < 2; ++period)
			_world.advanceTime(1);
		applyStory();
		while (_world.visionCount())
			_world.dequeueVision();
		_log.line(Common::String::format("Story setup: %u place(s) ill, phase %#x", _state.b(0xf8), _state.b(GameState::kPhase)));
		// Chani to the first ill sietch, until she has cured it.
		uint cured = 0, at = 0;
		for (uint k = 0; k < 2 && !cured; ++k)
			if (READ_LE_UINT16(_state.vars + World::kTroopTable + (ids[k] - 1) * World::kTroopSize + 0x12) & 0x400) {
				cured = ids[k];
				at = places[k];
			}
		if (!cured) {
			_log.line("Story setup: neither sietch fell ill");
			return;
		}
		join(Chani);
		travelTo(at);
		showRoom(2);
		talkTo(Chani);
		verb(Chani);
		showRoom(1);
		updateRoomVars();
		for (uint period = 0; period < 3 * World::kSlotsPerDay &&
				!(READ_LE_UINT16(_state.vars + World::kTroopTable + (cured - 1) * World::kTroopSize + 0x12) & 0x800); ++period)
			_world.advanceTime(1);
		applyStory();
		while (_world.visionCount())
			_world.dequeueVision();
		showRoom(2);
		verb(Chani);
		state("Chani with Paul after her cure");
		gurneyStays(true);
		travelTo(0);
		showRoom(kThrone);
		state("the palace at 0x60");
		saveSlot(2);
		if (_world.fixLostChani())
			restOfStory(cured);
		else {
			talkTo(Stilgar);
			verb(Chani);
			state("after Chani's STAY HERE");
		}
		return;
	}

	if (what == "glitch-stock") {
		// What the game does with a stock as large as the shipment glitch
		// leaves: a harvest over 65535, a new day's sums, the Emperor's next
		// demand, Duncan's report and offers and the results page.
		_state.setB(GameState::kPhase, 0x2c);
		byte *duncan = _state.vars + World::kCharacterTable + Duncan * World::kCharacterSize;
		auto totals = [&](const char *when) {
			_log.line(Common::String::format("Story setup: %s: stock %u, today's production %u, demand %u, agreed %u, days %u",
					when, _state.w(World::kSpiceStock), _state.w(0xa6), _state.w(World::kDemand),
					_state.w(World::kAgreed), _world.day()));
		};
		_world.placeTroopForTest(troop, sietch, Troop::kSpiceMining, 0);
		_state.setW(World::kSpiceStock, 0xffff);
		totals("a full stock");
		const uint16 full = _state.w(World::kSpiceStock);
		for (uint period = 0; period < 64 && _state.w(World::kSpiceStock) == full; ++period)
			passTime(1);
		totals("the first harvest");
		_state.setW(World::kSpiceStock, 65486);
		for (uint day = 0; day < 6; ++day)
			passTime(World::kSlotsPerDay);
		applyStory();
		_pendingScene = 0;
		while (_world.visionCount())
			_world.dequeueVision();
		totals("six days later");
		// The sums of the day the shipment went past zero: 1000 kg counted as
		// spent, 1500 kg in stock the day before.
		_state.setW(World::kSpiceStock, 65486);
		_state.setW(0x1172, 100);
		_state.setW(0x1170, 150);
		_world.advanceTime(World::kSlotsPerDay - _world.timeSlot());
		applyStory();
		totals("the day after the stock went past zero");
		travelTo(0);
		duncan[0] = 8;
		duncan[1] = Location::kPalace;
		duncan[2] = 0x80;
		duncan[3] = 1;
		_state.setB(World::kShipmentFlags, _state.b(World::kShipmentFlags) | 0x30);
		if (!_state.w(World::kDemand))
			_state.setW(World::kDemand, 500);
		showRoom(8);
		startConversation(Duncan);
		for (uint guard = 0; talking() && !_talkBargain && guard < 40; ++guard) {
			Common::String text;
			for (uint i = 0; i < _talkLines.size(); ++i)
				text += _talkLines[i] + " ";
			_log.line(Common::String::format("Story setup: %u says: %s", Duncan, text.c_str()));
			advanceConversation();
		}
		if (_talkBargain) {
			Common::String text;
			for (uint i = 0; i < _talkLines.size(); ++i)
				text += _talkLines[i] + " ";
			_log.line(Common::String::format("Story setup: Duncan offers: %s", text.c_str()));
			dumpScreen(_system, "glitch-offer");
			answerQuestion(1);
			finishTalk(Duncan);
		}
		if (inConversation())
			endConversation();
		totals("after Duncan");
		showRoom(10);
		showRoom(8, true);
		totals("after the shipment");
		if (inConversation())
			endConversation();
		showRoom(8);
		return;
	}

	const bool smugglers = ConfMan.hasKey("dune_glitch_order") && ConfMan.get("dune_glitch_order") == "smugglers";
	state("Stilgar's chapter");
	visit(Leto);   // "I trust Stilgar": 0x2d
	visit(Thufir); // "use Gurney": 0x2e
	gurneyStays(true); // 0x30: the palace, the Baron's message
	const uint village = 20; // Tuono-Pyons
	const Location v = _world.location(village);
	_log.line(Common::String::format("Story setup: the smugglers' village %u: status %#x, findable from phase %#x, at phase %#x %s",
			village, v.status, v.discoverPhase, _state.b(GameState::kPhase),
			_state.b(GameState::kPhase) >= v.discoverPhase ? "findable" : "not findable"));
	if (smugglers) {
		if (_state.b(GameState::kPhase) < v.discoverPhase)
			return;
		travelTo(village);
		startConversation(kSmugglers);
		for (uint guard = 0; talking() && !_talkBargain && guard < 40; ++guard)
			advanceConversation();
		endConversation();
		applyStory();
		state("after the smuggler's offer");
		travelTo(0);
		showRoom(kThrone);
		state("the throne room");
		talkTo(Leto);
		setGamePhase(0x4c); // the Duke's death
		_pendingScene = 0;
		while (_world.visionCount())
			_world.dequeueVision();
		showRoom(kThrone);
		state("the throne room after the Duke's death");
		talkTo(Leto);
		return;
	}
	travelTo(0);
	showRoom(8);
	for (uint i = 0; i < _world.sightingCount(); ++i)
		if ((_world.sighting(i) & 0xff3f) == 0x1409) {
			byte variant = 0;
			const byte person = _world.viewSighting(i, variant);
			_state.setB(0x24, variant);
			_state.setB(0xe9, person);
			presentLine(person, person, 4, 0, kTalkComm);
			finishTalk(person);
		}
	state("the Baron's message");
	visit(Leto);   // "So you've seen the message": 0x32
	visit(Thufir); // "The Duke is losing his temper": 0x34
	visit(Leto);   // "Thufir Hawat is over-prudent": 0x35
	visit(Duncan); // "find ornis ... smugglers": 0x38
	showRoom(kThrone);
	state("the throne room");
	setGamePhase(0x4c);
	_pendingScene = 0;
	while (_world.visionCount())
		_world.dequeueVision();
	showRoom(kThrone);
	state("the throne room after the Duke's death");
}

void GameScreen::chaniSetup(bool gurney) {
	// Chani's story (queue item 7; FINDINGS.md "Chani's kidnapping";
	// scripts/check_chani.sh). The phase callbacks' charisma with its
	// motivation spill (Stilgar 0x2c, Chani 0x48, the worm 0x50: 6f78);
	// phase 0x60 then 0x64 (1f13): Chani held in room 3 of a fortress,
	// Feyd-Rautha's message, every troop's motivation - 40 (at least 10,
	// 6efd); Thufir's and Stilgar's lines; a spy at her fortress ("they had a
	// prisoner", condition 588); the fortress taken (7443): Paul lands, the
	// phase stays; Chani met in room 3: "Oh Paul! I was so scared!"
	// (condition 360, action 12: phase 0x68), COME WITH ME, Stilgar's line.
	// chani-gurney: Gurney's STAY HERE at a sietch with an army troop
	// (floppy condition 287, CD 288, action 12, once) ends the kidnapping without her; and
	// a sietch lost with Stilgar in it (74b6) holds him in room 3.
	enum { Thufir = 2, Gurney = 4, Stilgar = 5, Chani = 7 };
	const byte *cr = _state.vars + World::kCharacterTable + Chani * World::kCharacterSize;
	auto troopWord = [&](uint id, uint offset) {
		return READ_LE_UINT16(_state.vars + World::kTroopTable + (id - 1) * World::kTroopSize + offset);
	};
	auto motivation = [&](const char *when, uint a, uint b) {
		_log.line(Common::String::format("Story setup: %s: phase %#x, charisma %u; troop %u motivation %u modifier %u; troop %u motivation %u modifier %u",
				when, _state.b(GameState::kPhase), _state.b(World::kCharisma), a, _world.troop(a).motivation,
				_world.motivationModifier(a), b, _world.troop(b).motivation, _world.motivationModifier(b)));
	};
	auto chani = [&](const char *when) {
		_log.line(Common::String::format("Story setup: %s: phase %#x, Chani's record %02x %02x %02x %02x, ds:f2 %#x, with Paul %d",
				when, _state.b(GameState::kPhase), cr[0], cr[1], cr[2], cr[3], _state.w(0xf2),
				(_state.w(GameState::kPersonsWith) >> Chani) & 1));
	};
	auto talkTo = [&](uint who) {
		startConversation(who);
		for (uint guard = 0; talking() && guard < 40; ++guard)
			advanceConversation();
		endConversation();
		applyStory();
	};
	auto verb = [&](uint who) {
		// DOS companion verbs use the following state captured on opening
		// the talk; exercise the same initialization as the normal menu.
		if (_world.dos())
			startConversation(who);
		else {
			_talkWho = who;
			_mode = kTalk;
		}
		companionVerb();
		for (uint guard = 0; talking() && guard < 40; ++guard)
			advanceConversation();
		endConversation();
		applyStory();
	};
	auto people = [&](const char *when) {
		Common::Array<byte> in;
		_world.peopleInRoom(in);
		Common::String list;
		for (uint i = 0; i < in.size(); ++i)
			list += Common::String::format(" %u", in[i]);
		_log.line(Common::String::format("Story setup: %s: place %u room %u, people:%s", when, _world.currentLocation(),
				_world.room(), list.c_str()));
	};

	firstVisionForSetup();
	_state.setB(World::kShipmentFlags, 0);
	_world.setPosition(0, 10);
	// Hired troops at sietches away from the palace: a (motivation 80), b
	// (motivation 30, the floor of 10), c the spy or the army troop.
	uint ids[3] = { 0, 0, 0 };
	uint found = 0;
	for (uint id = 1; id <= World::kTroops && found < 3; ++id) {
		const Troop t = _world.troop(id);
		const int at = _world.troopPlace(id);
		if (t.id && !t.harkonnen() && id != World::kProspectorTroop && at > 0 && _world.location((uint)at).isSietch())
			ids[found++] = id;
	}
	if (found < 3) {
		_log.line("Story setup: no troops for Chani's story");
		return;
	}
	const uint a = ids[0], b = ids[1], c = ids[2];
	for (uint k = 0; k < 3; ++k) {
		if (!_world.troop(ids[k]).hired())
			_world.rallyTroop(ids[k]);
		_world.markDiscovered((uint)_world.troopPlace(ids[k]));
	}
	_world.placeTroopForTest(a, (uint)_world.troopPlace(a), Troop::kSpiceMining, 0);
	_world.placeTroopForTest(b, (uint)_world.troopPlace(b), Troop::kSpiceMining, 0);
	_world.setTroopByteForTest(a, 0x15, 80);
	_world.setTroopByteForTest(b, 0x15, 30);
	// 1. The phase callbacks' charisma (110be, 11139, 1117b through 6f78).
	_state.setB(World::kCharisma, 0);
	setGamePhase(0x28);
	motivation("before Stilgar", a, b);
	setGamePhase(0x2c);
	motivation("after Stilgar (phase 0x2c)", a, b);
	setGamePhase(0x44);
	setGamePhase(0x48); // Chani met: the love scene's phase
	motivation("after Chani (phase 0x48)", a, b);
	_log.line(Common::String::format("Story setup: Chani's flags after phase 0x48: %#x (0x10: she follows Paul now and always), ds:1178 %u",
			cr[15], _state.b(0x1178)));
	setGamePhase(0x50); // the first worm ride
	motivation("after the worm (phase 0x50)", a, b);
	_pendingScene = 0;
	_state.setB(World::kCharisma, 60);
	_world.setTroopByteForTest(a, 0x15, 80);
	_world.setTroopByteForTest(b, 0x15, 30);

	// 2. The kidnapping (phase 0x60, the Harkonnen palace; 0x64, 1f13).
	setGamePhase(0x5c);
	setGamePhase(0x60);
	chani("phase 0x60");
	motivation("before the kidnapping", a, b);
	setGamePhase(0x64);
	while (_world.visionCount())
		_world.dequeueVision();
	chani("kidnapped");
	motivation("while Chani is held", a, b);
	const int fort = (int)cr[3] - 1;
	if (cr[0] != 3 || fort < 2 || !_world.location((uint)fort).isFortress()) {
		_log.line("Story setup: Chani is not in a fortress");
		return;
	}
	const uint f = (uint)fort;
	_state.setB(World::kUnread, 0); // Feyd-Rautha's message read (Thufir: "Look at the new message before we continue.")
	talkTo(Thufir);  // "Chani kidnapped by Feyd-Rautha Harkonnen... use espionage troops"
	talkTo(Stilgar); // "We all like Chani a lot..."

	if (gurney) {
		// 3g. Gurney told to stay at a sietch with an army troop (condition
		// 287 on floppy, 288 on CD, ds:66 > 0, action 12 once): the next chapter, 0x68, while
		// Chani is still held.
		const uint p = (uint)_world.troopPlace(c);
		_world.placeTroopForTest(c, p, Troop::kMilitaryTraining, 0);
		_state.setW(GameState::kPersonsWith, _state.w(GameState::kPersonsWith) | (1 << Gurney));
		_world.addCompanion(Gurney);
		travelTo(p);
		showRoom(1);
		verb(Gurney); // STAY HERE: "Good! I'm going to try to teach these Fremen the handling of arms."
		chani("after Gurney's STAY HERE");
		motivation("after Gurney's STAY HERE", a, b);
		talkTo(Stilgar); // "Good to see you with Chani again..."
		// Her line still comes when she is met (360: phase 0x64-0x68): one more chapter.
		_world.winFortForTest(f);
		forceRules(true);
		travelTo(f);
		forceRules(false);
		showRoom(3);
		people("Chani's room");
		talkTo(Chani);
		chani("Chani met after Gurney's skip");
		// 4g. A sietch lost with Stilgar in it (74b6): room 3 of the new fort.
		const uint q = (uint)_world.troopPlace(a);
		byte *sr = _state.vars + World::kCharacterTable + Stilgar * World::kCharacterSize;
		_state.setW(GameState::kPersonsWith, _state.w(GameState::kPersonsWith) & ~(1 << Stilgar));
		sr[0] = 2;
		sr[1] = _world.location(q).type;
		sr[2] = 0x80;
		sr[3] = (byte)(q + 1);
		_world.loseSietchForTest(q);
		_log.line(Common::String::format("Story setup: sietch %u lost: type %#x, Stilgar's record %02x %02x %02x %02x", q,
				_world.location(q).type, sr[0], sr[1], sr[2], sr[3]));
		return;
	}

	// 3. A spy at her fortress (6a45: the nearest hidden fortress within 30
	// cells): "One of my men told me that he was sure they had a prisoner."
	_world.setLocationStatus(f, _world.location(f).status | 0x80);
	int from = -1;
	for (uint i = 2; i < _world.locationCount() && from < 0; ++i) {
		uint dist;
		const Location l = _world.location(i);
		if (l.isSietch() && _world.nearestHiddenHarkonnen(i, dist) == (int)f && dist < 0x1e)
			from = (int)i;
	}
	if (from < 0) {
		_log.line(Common::String::format("Story setup: no sietch sends spies to place %u", f));
		return;
	}
	_world.placeTroopForTest(c, (uint)from, Troop::kMilitaryTraining, 0);
	_world.setTroopByteForTest(c, 0x17, 80); // an army skill that the Harkonnens never catch (72b0)
	_world.markDiscovered((uint)from);
	const bool sent = _world.startEspionage(c);
	_log.line(Common::String::format("Story setup: troop %u at place %d on espionage: %s", c, from, sent ? "marching" : "refused"));
	// It marches, then counts the Harkonnens (72b0: word 0x0c, then bit
	// 0x40 of word 0x10); the prisoner line (588) follows its count (587).
	uint periods = 0;
	for (; periods < 3 * World::kSlotsPerDay && (_world.troopPlace(c) != (int)f || (_world.troop(c).occupation & 0x40) ||
				!(troopWord(c, 0x10) & 0x40)); ++periods)
		_world.advanceTime(1);
	applyStory();
	while (_world.visionCount())
		_world.dequeueVision();
	_log.line(Common::String::format("Story setup: after %u period(s) troop %u is at place %d, occupation %#x, speech %#x", periods, c,
			_world.troopPlace(c), _world.troop(c).occupation, troopWord(c, 0x12)));
	_state.setW(_world.ds(0x1176), 0x200); // the spy is far: Paul's powers by this chapter
	openMap(MapScreen::kFlat, false);
	openTroop(c, true);
	_log.line(Common::String::format("Story setup: the spy says \"%s\"", _troopLine.c_str()));
	for (uint g = 0; g < 8 && nextTroopLine(); ++g)
		_log.line(Common::String::format("Story setup: the spy says \"%s\"", _troopLine.c_str()));
	{
		Common::Event event;
		event.type = Common::EVENT_KEYDOWN;
		event.kbd.keycode = Common::KEYCODE_ESCAPE;
		handleEvent(event);
		_mode = kRoom;
	}
	leaveMap();

	// 4. Paul cannot land there yet (503c: Harkonnens at the place).
	uint harkonnen = 0, attacking = 0;
	_world.countHostiles(f, harkonnen, attacking);
	_log.line(Common::String::format("Story setup: place %u before the battle: %u Harkonnen troop(s), friendly %d: landing is fatal",
			f, harkonnen, _world.friendlyPlace(f) ? 1 : 0));
	// 5. The fortress taken (7443): landing is safe, Chani is still held.
	_world.winFortForTest(f);
	_world.countHostiles(f, harkonnen, attacking);
	_log.line(Common::String::format("Story setup: place %u taken: status %#x, %u Harkonnen troop(s), friendly %d", f,
			_world.location(f).status, harkonnen, _world.friendlyPlace(f) ? 1 : 0));
	chani("the fortress taken");
	motivation("the fortress taken", a, b);
	// 6. Paul flies there and walks to room 3: she is there; her line frees her.
	forceRules(true);
	travelTo(f);
	forceRules(false);
	_log.line(Common::String::format("Story setup: Paul lands at place %u (room %u)", _world.currentLocation(), _world.room()));
	showRoom(2);
	people("room 2");
	showRoom(3);
	people("room 3");
	talkTo(Chani); // "Oh Paul! I was so scared! ..." (360, action 12: phase 0x68)
	chani("Chani met");
	motivation("Chani met", a, b);
	verb(Chani); // COME WITH ME: "Yes Paul, I want to follow you, now and always."
	chani("COME WITH ME");
	talkTo(Stilgar); // "Good to see you with Chani again. The Fremen have recovered their motivation!"
}

void GameScreen::endlessPlaySetup(bool withPaul) {
	// The endless play (queue item 3c). Stilgar's troops attack the palace
	// (ds:c2 = 6). Without Paul the next period's attack callback (CD
	// seg000:739e -> 73a9, floppy 8102 -> 810d) makes the shield fall: ds:c2
	// 7, the world stops (1b5e), and the Baron's hall ends the game. With
	// Paul there, MASSIVE ATTACK (CD 7317, floppy 807b) goes through the
	// fortress-won routine instead (7419 -> 7429 -> 7443): the palace is
	// held, ds:c2 goes back to 1, two days later it becomes a sietch
	// (6e20), room 2 is only a room, and the Baron, Feyd-Rautha and the
	// Emperor stand there as prisoners.
	firstVisionForSetup();
	setGamePhase(0x58);
	_pendingScene = 0;
	const uint left = _world.takeFortsForTest(-1);
	Common::Array<uint> ids;
	_world.finalBattleForTest(4, ids);
	_log.line(Common::String::format("Story setup: %u Harkonnen place(s) left, %u troop(s) attack the palace, stage %u",
			left, ids.size(), _state.b(0xc2)));
	forceRules(true);
	if (!withPaul) {
		_world.advanceTime(1);
		_log.line(Common::String::format("Story setup: a period later, stage %u, %s", _state.b(0xc2), placeLine(_world, 1).c_str()));
		const byte d5 = _state.b(0xd5);
		_world.advanceTime(World::kSlotsPerDay * 2);
		_log.line(Common::String::format("Story setup: two days later, stage %u, %s, troop %u occupation %#x",
				_state.b(0xc2), placeLine(_world, 1).c_str(), ids.empty() ? 0 : ids[0], ids.empty() ? 0 : _world.troop(ids[0]).occupation));
		(void)d5;
		_world.setPosition(1, 1);
		if (arrivalIsFatal(1)) {
			_log.line("Story setup: Paul is shot at the Harkonnen palace");
			return;
		}
		showRoom(1);
		showRoom(2);
		_log.line(Common::String::format("Story setup: in room 2 of the palace, phase %#x", _state.b(GameState::kPhase)));
		return;
	}
	// Paul rides in: the palace is in battle, he joins it (503c: ds:2b).
	_world.setPosition(1, 1);
	if (arrivalIsFatal(1)) {
		_log.line("Story setup: Paul is shot at the Harkonnen palace");
		return;
	}
	_log.line(Common::String::format("Story setup: Paul at the palace, battle %d", _battle ? 1 : 0));
	if (ConfMan.hasKey("dune_setup_save")) {
		// For the original: this state as Log 1 (an engine-written save).
		showRoom(1);
		saveSlot(0);
		_log.line("Story setup: saved to Log 1 before the battle");
		return;
	}
	bool won = false;
	for (uint attempt = 0; attempt < 6 && !won && !_ending; ++attempt) {
		won = _world.massiveAttack(1);
		_log.line(Common::String::format("Story setup: MASSIVE ATTACK %u: %s, stage %u", attempt + 1, won ? "won" : "not won", _state.b(0xc2)));
		if (battleCheck())
			return;
	}
	if (!won)
		return;
	_battle = false;
	_log.line(Common::String::format("Story setup: after the battle: %s, stage %u, friendly %d", placeLine(_world, 1).c_str(),
			_state.b(0xc2), _world.friendlyPlace(1) ? 1 : 0));
	{
		Common::Array<uint> here;
		_world.troopsAt(1, here);
		Common::String occ;
		for (uint i = 0; i < here.size(); ++i)
			occ += Common::String::format(" %u:%#x", here[i], _world.troop(here[i]).occupation);
		_log.line(Common::String::format("Story setup: troops at the palace:%s", occ.c_str()));
	}
	showRoom(1);
	// Two days, periods one by one (seg000:6e20 on a new day, day >= won + 2).
	for (uint p = 0; p < 2 * World::kSlotsPerDay + 1 && _world.location(1).type >= Location::kFortressMin; ++p)
		_world.advanceTime(1);
	_log.line(Common::String::format("Story setup: day %u: %s, stage %u", _world.day(), placeLine(_world, 1).c_str(), _state.b(0xc2)));
	for (uint c = 9; c <= 11; ++c) {
		const byte *r = _state.vars + World::kCharacterTable + c * World::kCharacterSize;
		_log.line(Common::String::format("Story setup: character %u record %02x %02x %02x %02x", c, r[0], r[1], r[2], r[3]));
	}
	// Liet Kynes there too, to ask him along (his topic-5 line: ds:c2 != 0).
	byte *kynes = _state.vars + World::kCharacterTable + 6 * World::kCharacterSize;
	kynes[0] = 2;
	kynes[1] = _world.location(1).type;
	kynes[2] = 0x80;
	kynes[3] = 2;
	_world.setPosition(1, 1);
	showRoom(1);
	showRoom(2);
	Common::Array<byte> people;
	_world.peopleInRoom(people);
	Common::String list;
	for (uint i = 0; i < people.size(); ++i)
		list += Common::String::format(" %u", people[i]);
	_log.line(Common::String::format("Story setup: in room 2 of the palace, phase %#x, people:%s", _state.b(GameState::kPhase), list.c_str()));
	Common::String logged;
	auto talk = [&](uint who, bool come) {
		startConversation(who);
		for (uint g = 0; g < 30 && _mode == kTalk && !_talkEnded; ++g) {
			if (_talkLastPage != logged) {
				logged = _talkLastPage;
				_log.line(Common::String::format("Story setup: %u says \"%s\"", who, logged.c_str()));
			}
			advanceConversation();
		}
		if (come && _mode == kTalk) {
			companionVerb();
			if (_talkLastPage != logged) {
				logged = _talkLastPage;
				_log.line(Common::String::format("Story setup: %u answers \"%s\"", who, logged.c_str()));
			}
			_log.line(Common::String::format("Story setup: COME WITH ME to %u: %s", who,
					((_state.w(GameState::kPersonsWith) >> who) & 1) ? "comes" : "stays"));
		}
		if (inConversation())
			endConversation();
	};
	talk(9, false);  // the Baron
	talk(10, true);  // Feyd-Rautha
	talk(11, true);  // the Emperor
	talk(6, true);   // Liet Kynes
	const uint16 shipments = _state.b(World::kShipments);
	_world.advanceTime(World::kSlotsPerDay);
	_log.line(Common::String::format("Story setup: a day later, demands %u -> %u, stage %u, phase %#x", shipments,
			_state.b(World::kShipments), _state.b(0xc2), _state.b(GameState::kPhase)));
}

void GameScreen::firstVisionForSetup() {
	_world.firstVision();
	while (_world.visionCount())
		_world.dequeueVision();
}

// ---- MODIFY EQUIPMENT ------------------------------------------------------------

namespace {
// troop_icon_equipment_sprites (ds:192f): harvester, orni, krys, laser guns,
// weirding modules, atomics, bulbs.
const uint16 kEquipmentSprites[7] = { 0x63, 0x68, 0x71, 0x72, 0x73, 0x74, 0x77 };
} // namespace

void GameScreen::drawEquipmentPanel(const Common::Rect &area) {
	// seg000:7cbb: the troop's equipment ("Equipment:"), then the place's
	// unused stock (COMMAND "  Sietch:\r(unused eqp.)", seg000:7d56); an item
	// clicked in one row goes to the other (the equipment spinners,
	// seg000:7e97 / 7eb8). A troop carries at most one of each kind.
	for (uint r = 0; r < 2; ++r)
		for (uint k = 0; k < 7; ++k)
			_equipRects[r][k] = Common::Rect();
	const Troop t = _world.troop(_troopId);
	if (!t.id || !_map || t.location < Location::kTableOffset)
		return;
	const uint index = (t.location - Location::kTableOffset) / Location::kRecordSize;
	byte free[7];
	_world.placeFreeEquipment(index, free);
	auto text = [&](const char *prefix, int y) {
		const uint16 id = _panel.findCommand(prefix, true);
		if (id == 0xffff)
			return;
		Common::String line = _panel.commandString(id);
		for (uint i = 0; i < line.size(); ++i)
			if (line[i] == '\r')
				line.setChar(' ', i);
		_panel.drawText(_surface, line.c_str(), area.left + 2, y, Panel::kDarkColour, false);
	};
	text("Equipment:", area.top + 1);
	int x = area.left + 2;
	for (uint k = 0; k < 7; ++k) {
		if (!(t.equipment & (0x80 >> k)))
			continue;
		const int w = (int)_map->onmapWidth(kEquipmentSprites[k]);
		_map->drawOnmap(_surface, kEquipmentSprites[k], x, area.top + 11);
		_equipRects[0][k] = Common::Rect(x, area.top + 11, x + w, area.top + 27);
		x += w + 3;
	}
	text("  Sietch:", area.top + 31);
	x = area.left + 2;
	for (uint k = 0; k < 7; ++k) {
		if (!free[k])
			continue;
		const int w = (int)_map->onmapWidth(kEquipmentSprites[k]);
		_map->drawOnmap(_surface, kEquipmentSprites[k], x, area.top + 41);
		const Common::String n = Common::String::format("%u", free[k]);
		_panel.drawText(_surface, n.c_str(), x, area.top + 56, Panel::kDarkColour, false);
		_equipRects[1][k] = Common::Rect(x, area.top + 41, x + w, area.top + 63);
		x += w + 3;
	}
}

void GameScreen::drawTroopKit(const Common::Rect &popup) {
	// Floppy 8b2f / CD 7e1e: the columns from (popup + 0x80, + 0x2d) down to
	// the popup's bottom, or "none".
	const byte kit = _world.troop(_troopId).equipment;
	const int top = popup.top + 0x2d;
	int x = popup.left + 0x80;
	if (!_map)
		return;
	if (!(kit & 0xfe)) {
		const uint16 none = _panel.findCommand("none");
		if (none != 0xffff)
			_panel.drawText(_surface, _panel.commandString(none).c_str(), x + 0xc, top + 5, 0xf0, false);
		return;
	}
	for (uint k = 0; k < 7; ++k) {
		if (!(kit & (0x80 >> k)))
			continue;
		const int step = _map->drawEquipmentColumn(_surface, k, 1, x, top, popup.bottom);
		_equipRects[0][k] = Common::Rect(x, top, x + step, popup.bottom);
		x += step;
	}
}

void GameScreen::drawEquipmentBoxes(const Common::Rect &popup) {
	// Floppy 8aea (the boxes from the popup's record), 8a1d (their contents);
	// CD 7dd9, 7d0c. A click in the troop's box leaves a thing, one in the
	// place's box takes it (8ba8-8bef).
	for (uint r = 0; r < 2; ++r)
		for (uint k = 0; k < 7; ++k)
			_equipRects[r][k] = Common::Rect();
	const Troop t = _world.troop(_troopId);
	if (!t.id || !_map || t.location < Location::kTableOffset)
		return;
	const Common::Rect own(popup.left + 0x7d, popup.top + 0x2b, popup.right, popup.bottom);
	_surface.fillRect(own, 0xfb);
	_surface.frameRect(own, 0xf5);
	drawTroopKit(popup);
	// The place's box goes under the popup, or above a popup at the bottom.
	int top = popup.bottom + 1;
	if (top >= 0x70)
		top -= 0x6d;
	const Common::Rect place(popup.left + 0x30, top, popup.right, top + 0x28);
	_equipPlaceRect = place;
	_surface.fillRect(place, 0x1e);
	_surface.frameRect(place, 0x19);
	byte free[7];
	_world.placeFreeEquipment((t.location - Location::kTableOffset) / Location::kRecordSize, free);
	bool any = false;
	for (uint k = 0; k < 7; ++k)
		any |= free[k] != 0;
	const uint16 title = _panel.findCommand("Sietch:\r", true); // past its two spaces
	if (title != 0xffff) {
		const Common::String text = _panel.commandString(title);
		Common::String line;
		// With nothing free the line that says so is drawn 5 rows down, and
		// bx is not put back before the title is (floppy 8b69, CD 7e58).
		int y = place.top + 4 + (any ? 0 : 5);
		for (uint i = 0; i <= text.size(); ++i) {
			if (i == text.size() || text[i] == '\r') {
				_panel.drawText(_surface, line.c_str(), place.left + 8, y, 0x19, false);
				line.clear();
				y += 10;
			} else {
				line += text[i];
			}
		}
	}
	int x = place.left + 0x50;
	const int row = place.top + 4;
	for (uint k = 0; k < 7; ++k) {
		if (!free[k])
			continue;
		const int step = _map->drawEquipmentColumn(_surface, k, free[k], x, row, place.bottom);
		_equipRects[1][k] = Common::Rect(x, place.top, x + step, place.bottom);
		x += step;
	}
	const uint16 none = _panel.findCommand("none");
	if (!any && none != 0xffff)
		_panel.drawText(_surface, _panel.commandString(none).c_str(), place.left + 0x5c, row + 5, 0x19, false);
}

bool GameScreen::equipmentTap(int x, int y) {
	for (uint k = 0; k < 7; ++k) {
		if (_equipRects[0][k].contains(x, y) && _world.giveEquipment(_troopId, k)) {
			_log.line(Common::String::format("Equipment: troop %u leaves item %u", _troopId, k));
			return true;
		}
		if (_equipRects[1][k].contains(x, y) && _world.takeEquipment(_troopId, k)) {
			_log.line(Common::String::format("Equipment: troop %u takes item %u", _troopId, k));
			return true;
		}
	}
	return false;
}

// ---- The ecology test (dump tour and regression) -------------------------------------

void GameScreen::prepareEcologyTest(bool showMap) {
	// Natural ecology route (no assisted fixtures): Kynes met (ds:0a bit 5);
	// place 12's troop is rallied, takes bulbs (MODIFY EQUIPMENT), builds
	// its wind trap through the native job (seg000:7711), then irrigates;
	// 120 days of the native daily ecology routine (seg000:63f0/6515) pass,
	// with dated 0x10 (sprouting) cell counts logged along the way.
	_log.line("Ecology route: natural vegetation growth (wind trap + irrigation; no wholePlanetGreen/ecologyWinSetup)");
	_state.setB(World::kPaulEvents, (byte)(_state.b(World::kPaulEvents) | 0x21));
	_state.setB(GameState::kPhase, 0x58);
	_world.resetEcologyLfsr();
	const uint place = 12;
	byte *l = _state.vars + Location::kTableOffset + place * Location::kRecordSize;
	l[10] &= (byte)~0x20; // no wind trap yet: it must be assembled
	l[27] = 0;            // no water yet: the trap provides it
	l[26] = 16;           // bulbs in the place's stock
	Common::Array<uint> ids;
	_world.troopsAt(place, ids);
	uint id = 0;
	for (uint i = 0; i < ids.size() && !id; ++i)
		if (!_world.troop(ids[i]).harkonnen())
			id = ids[i];
	if (!id) {
		_log.line("Ecology test: no Fremen troop at place 12");
		return;
	}
	if (!_world.troop(id).hired())
		_world.rallyTroop(id);
	if (!_world.takeEquipment(id, 6)) {
		_log.line(Common::String::format("Ecology: troop %u could not take bulbs", id));
	}
	_world.setTroopOccupation(id, Troop::kWindTrap);
	_log.line(Common::String::format("Ecology: troop %u builds a wind trap at place %u (equipment %#x)", id, place,
			_world.troop(id).equipment));
	// Native wind-trap assembly (seg000:7711): advance days until the trap
	// is built (status bit 5) or a cap is reached.
	bool built = false;
	for (uint day = 0; day < 120 && !built; ++day) {
		if (day % 7 == 0)
			_world.troopContacted(id);
		_world.advanceTime(World::kSlotsPerDay);
		built = (l[10] & 0x20) != 0;
	}
	if (!built) {
		_log.line(Common::String::format("Ecology: BLOCKED wind trap not built after 120 days (water %u, status %#x)",
				l[27], l[10]));
		return;
	}
	_log.line(Common::String::format("Ecology: wind-trap assembled at place %u (water %u)", place, l[27]));
	if ((_world.troop(id).occupation & 0x0f) != Troop::kIrrigation)
		_world.setTroopOccupation(id, Troop::kIrrigation);
	_log.line(Common::String::format("Ecology: troop %u irrigates place %u (equipment %#x)", id, place,
			_world.troop(id).equipment));
	for (uint day = 0; day < 120; ++day) {
		// A player keeps in touch: a map contact a week (7b89), or the
		// daily decay (6e4e) makes the troop sulk and stop.
		if (day % 7 == 0)
			_world.troopContacted(id);
		_world.advanceTime(World::kSlotsPerDay);
		// Dated growth checkpoint: native count of 0x10 (sprouting) cells.
		if (day % 15 == 14 || day == 0) {
			uint spr = 0;
			for (uint i = 0; i < _world.map().size(); ++i)
				if ((_world.map()[i] & 0x30) == 0x10)
					++spr;
			_log.line(Common::String::format("Ecology checkpoint: day %u, %u sprouting cells (0x10)", day + 1, spr));
		}
	}
	_world.computeAreas();
	uint sprouting = 0, atreides = 0;
	for (uint i = 0; i < _world.map().size(); ++i) {
		const byte st = _world.map()[i] & 0x30;
		sprouting += st == 0x10;
		atreides += st == 0x20;
	}
	_log.line(Common::String::format("Ecology test: %u sprouting cells, %u Atreides cells, place cell %d vs map %d",
			sprouting, atreides, (int)_world.location(place).mapOffset,
			_world.mapCell(_world.location(place).longitude, _world.location(place).latitude)));
	const Location after = _world.location(place);
	_log.line(Common::String::format("Ecology test: water %u, disc radius %u, areas Atreides %u%% Harkonnen %u%%",
			after.water, _state.vars[Location::kTableOffset + place * Location::kRecordSize + 11],
			_state.w(0xa2), _state.w(0xa4)));
	if (showMap) {
		_world.setPosition(place, 1);
		openMap(MapScreen::kFlat, false);
		_map->centreOn(place);
		_map->setCaption(false);
		drawMapScreen();
		dumpScreen(_system, "ecology-map");
	}
}

// ---- The stillsuit chain (dump tour) ---------------------------------------------------

void GameScreen::dumpStillsuit() {
	// Phase 1 (after Gurney): with two troops rallied Leto asks for stillsuits
	// (phase 2); Carthag-Tuek's chief (place 12, names 0x205) sends Paul
	// east (phase 3); at Tuono-Tuek (place 15) troop 5's Fremen talk about
	// their stillsuits and their event 12 opens chapter 4.
	auto phase = [&](const char *what) {
		_log.line(Common::String::format("Stillsuit walk: %s, phase %#x, rallied %u", what,
				_state.b(GameState::kPhase), _state.b(GameState::kFremenTroops)));
	};
	phase("start");
	if (_state.b(GameState::kFremenTroops) < 2)
		_world.rallyTroop(3);
	phase("two troops");
	travelTo(0);
	showRoom(kPalaceFirstRoom);
	talkThrough(0);
	endConversation();
	phase("after Leto");
	travelTo(12);
	for (uint room = 1; room <= 6; ++room) {
		showRoom(room);
		Common::Array<byte> people;
		_world.peopleInRoom(people);
		bool chief = false;
		for (uint i = 0; i < people.size(); ++i)
			chief |= people[i] == World::kFremenChief;
		if (chief) {
			talkThrough(World::kFremenChief);
			dumpScreen(_system, "stillsuit-chief");
			endConversation();
			break;
		}
	}
	phase("after the chief");
	_log.line(Common::String::format("Stillsuit walk: Tuono-Tuek findable %d", _world.discoverable(15)));
	travelTo(15);
	for (uint room = 1; room <= 6; ++room) {
		showRoom(room);
		Common::Array<byte> people;
		_world.peopleInRoom(people);
		bool fremen = false;
		for (uint i = 0; i < people.size(); ++i)
			fremen |= people[i] == World::kFremen;
		if (fremen) {
			startConversation(World::kFremen);
			dumpScreen(_system, "stillsuit-fremen");
			for (uint g = 0; talking() && g < 20; ++g)
				advanceConversation();
			endConversation();
			break;
		}
	}
	applyStory();
	phase("after Tuono-Tuek");
	travelTo(0);
	showRoom(kPalaceFirstRoom);
	talkThrough(0);
	dumpScreen(_system, "stillsuit-leto");
	endConversation();
	phase("end");
}

// ---- The dump tour's story walk ---------------------------------------------------

void GameScreen::dumpStory() {
	if (!loadDialogue())
		return;
	auto runScene = [&](uint16 script, byte phase) {
		_state.setB(GameState::kPhase, phase);
		_world.setPosition(0, kPalaceFirstRoom);
		showRoom(kPalaceFirstRoom);
		startScene(script);
		for (uint guard = 0; _sceneActive && guard < 60; ++guard) {
			dumpScreen(_system, Common::String::format("scene-%x-%u", script, guard).c_str());
			if (_mode == kTalk)
				advanceConversation();
			else
				sceneStep();
		}
	};
	// The COMM room gathering (phase 0x0c), the map lesson, the scenes of
	// dialogue event 3 by phase, and Chani's.
	runScene(0x1321, 0x0c);
	runScene(0x12f8, 0x10);
	runScene(0x134f, 0x14);
	runScene(0x1370, 0x18);
	runScene(0x12db, 0x30);
	runScene(0x1313, 0x48);
	_state.setB(GameState::kPhase, 0x14);

	// Phase 0x14 in the desert: the first vision, the shipments begin.
	landInDesert();
	_world.firstVision();
	runPhaseTriggers();
	presentVision(true);
	dumpScreen(_system, "vision-first");
	for (uint guard = 0; _mode == kTalk && guard < 8; ++guard)
		advanceConversation();

	// The COMM room: the Emperor's demand.
	_world.setPosition(0, 8);
	showRoom(8);
	dumpScreen(_system, "comm-room");
	if (_world.sightingCount()) {
		openComm(false);
		byte variant = 0;
		const uint index = _world.sightingCount() - 1;
		const byte person = _world.viewSighting(index, variant);
		_state.setB(0x24, variant);
		presentLine(person, person, 4, 0, kTalkComm);
		dumpScreen(_system, "comm-message");
		for (uint guard = 0; _mode == kTalk && !_talkEnded && guard < 8; ++guard)
			advanceConversation();
		endConversation();
	}

	// Duncan in the COMM room: the bargaining, ACCEPT, the shipment.
	byte *duncan = _state.vars + World::kCharacterTable + 3 * World::kCharacterSize;
	duncan[0] = 8;
	duncan[1] = Location::kPalace;
	duncan[3] = 1;
	_state.setW(World::kSpiceStock, 200);
	showRoom(8);
	startConversation(3);
	for (uint guard = 0; _mode == kTalk && guard < 20; ++guard) {
		if (_talkBargain) {
			dumpScreen(_system, "duncan-bargain");
			_world.bargainChoice(1);
			_talkBargain = false;
			_talkEnded = false;
			_conversation->resume();
		}
		if (_talkEnded)
			break;
		advanceConversation();
	}
	endConversation(); // back to room 8: the agreed spice goes
	_log.line(Common::String::format("Dump: stock %u, agreed %u, fulfilment %u, days to shipment %u",
			_state.w(World::kSpiceStock), _state.w(World::kAgreed), _state.b(World::kFulfilment),
			_state.b(GameState::kDaysToShipment)));

	// A place's popup on the map (seg000:5ee4): Carthag-Tuek.
	openMap(MapScreen::kFlat, false);
	_map->setCaption(false);
	_map->centreOn(12);
	_map->select(12);
	drawMapScreen();
	dumpScreen(_system, "map-popup");
	_map->select(-1);

	// The ecology route: vegetation round place 12, then the final scene.
	prepareEcologyTest(true);
	_world.setPosition(0, kPalaceFirstRoom);
	showRoom(kPalaceFirstRoom);
	startScene(0x128f);
	for (uint guard = 0; _sceneActive && guard < 80; ++guard) {
		if (_mode == kTalk)
			advanceConversation();
		else
			sceneStep();
		if (guard % 8 == 0 || _finalPicture)
			dumpScreen(_system, Common::String::format("scene-128f-%u", guard).c_str());
	}
	dumpScreen(_system, "final-credits");
	_ending = false;
}

} // namespace Dune
