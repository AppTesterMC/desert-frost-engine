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

#ifndef ENGINES_DUNE_SCENE_H
#define ENGINES_DUNE_SCENE_H

#include "common/array.h"
#include "common/events.h"
#include "common/random.h"
#include "common/scummsys.h"
#include "common/str.h"
#include "common/system.h"

#include "graphics/managed_surface.h"

#include "dune/dialogue.h"
#include "dune/hnm.h"
#include "dune/map.h"
#include "dune/mixer.h"
#include "dune/mouth.h"
#include "dune/panel.h"
#include "dune/portraits.h"
#include "dune/sound.h"
#include "dune/voices.h"
#include "dune/world.h"

class OSystem;
namespace Dune {

class Book;
class Music;
class Resource;
class SaveGame;
class SentenceBank;
class NightAttack;
class Sprite;
class StartupLog;

/**
 * The globe's colour for a map cell (bits 0-3 terrain, 4-5 stage): the VGA
 * driver's STANDARD VISION or SEE RESULTS path (floppy DUNEVGA 1D26/1DA3,
 * CD DNVGA 1E4C/1EC9; notes/globe-results.md).
 */
byte globeCellColour(byte cell, bool results);
/** Render the map screen: FRESK frame and the MAP/GLOBDATA globe. */
bool drawDuneGlobe(OSystem *system, Graphics::Surface &surface, Resource &resources,
		const Common::Array<byte> &map, uint16 rotation, int tilt, uint results, const Location &player,
		bool resultsColours);
/**
 * Render only the globe, centred at (159, 79), with whatever palette is in
 * place: the prologue draws it over the star field, whose palette entries
 * 16-45 (the sun's yellows) give the planet its flat golden look.
 */
bool drawGlobeSphere(OSystem *system, Graphics::Surface &surface, Resource &resources, uint16 rotation, int tilt);

/** The original floppy landscape shared by the intro, the ornithopter and worm travel. */
class FlightLandscape {
public:
	enum { kFarDepth = 40, kOrniHeight = 0x48, kWormHeight = 0x1e };
	void clear() { _objects.clear(); }
	void reseed(uint16 seed, byte terrain) { _seed = seed; _terrain = terrain; }
	void addRow(uint depth);
	void advance();
	void pan(int direction);
	void draw(Graphics::Surface &view, const Common::Array<byte> &dunes, uint height) const;

private:
	struct Object {
		int16 z;
		int16 x;
		uint16 sprite;
	};
	Common::Array<Object> _objects;
	uint16 _seed = 0;
	byte _terrain = 0;
};

/**
 * What the player sees after the intro: the places of Arrakis walked room
 * by room through the control panel (the palace, the sietches, villages
 * and fortresses of the World), the characters found there and their
 * conversations, the flat map and the globe, and the book.
 *
 * Everything is composed into one 320x200 8-bit surface and copied to the
 * screen in a single call; the view occupies rows 0-151 and the Panel the
 * rest. There is no start menu, as in the original: the game lands in the
 * throne room.
 */
class GameScreen {
public:
	GameScreen(OSystem *system, Resource &resources, StartupLog &log);
	~GameScreen();

	/** A new game: the executable's initial data, then the throne room. */
	void startNewGame();
	/** Show a room of the current place (1-based in its room table; also used by dump runs). */
	void showRoom(uint number, bool shipmentEntry = false);
	/** How the original settles the room screen (CD 35ad). */
	enum RoomSettle {
		kSettleMove,   ///< a room move or a travel arrival
		kSettleRedraw, ///< a full redraw (CD 2db1)
		kSettleTravel  ///< a flight step
	};
	/** Rewrite the saved bytes ds:14 and ds:1a as the settle does. */
	void settleRoom(RoomSettle kind);
	/** Kept for the palace dumps: the palace rooms are numbered as in palace.h. */
	void showPalaceRoom(uint number) { showRoom(number); }
	/** Fly to a place and land in its entrance. */
	void travelTo(uint locationIndex, bool avoidUnsafe = false);
	/** The flat map (optionally choosing a destination) or the globe. */
	void openMap(MapScreen::Mode mode, bool selectDestination, bool fromFlatView = false);
	bool inMap() const { return _mode == kMap; }
	/** Tap the map at a view position (dump runs pick destinations this way). */
	void mapTap(int x, int y);

	/** Talk to a character (DIALOGUE.HSQ group number: 0 Duke Leto, 1 Jessica, ...). */
	void startConversation(uint character);
	/** Next page or line of the conversation; ends it when nothing is left. */
	void advanceConversation();
	bool inConversation() const { return _mode == kTalk; }
	/** A line is on screen (false once only the verbs remain). */
	bool talking() const { return _mode == kTalk && !_talkEnded; }
	/** LOOK AT MIRROR (dump runs). */
	void lookInMirror() { openMirror(); }
	/** STOP TALKING. */
	void stopTalking() { endConversation(); }

	// ---- The DOS CD's voices (scene_voice.cpp) ----
	/**
	 * Whether a voice can sound: the DOS CD, the mixer ready, none of
	 * ScummVM's mute, speech_mute and dune_no_sound, and not a test run that
	 * names no dune_cd_voice_mode.
	 */
	bool voicesOn() const;
	/** ScummVM's settings changed: the next line follows them (ds:28e8). */
	void settingsChanged();
	/** At the start: what the settings give (voices, ds:28e8). */
	void logVoiceSettings() const;
	/** A line's recording, named and read; false when there is none (logged). */
	bool loadVoice(const VoiceLine &line, VoiceClip &clip, Common::String &name, byte *face = nullptr);
	/** Speak @p clip, then @p then, for the screen that is up: leaving it stops the voice. */
	bool speak(const VoiceClip &clip, const Common::String &name, const VoiceClip *then = nullptr,
			const Common::String &thenName = Common::String());
	void stopVoice(const char *why);
	/** A voice is sounding. */
	bool voiceSounding() const { return _speech.speaking(); }
	/** The lip code of this moment (block 5), -1 when none. */
	int mouthCode() const { return _speech.mouthCode(); }

	enum BookAction {
		kBookTopic,
		kBookNext,
		kBookPrevious
	};

	/** The book behind the panel's icon: cover, then the pages of the chosen topic. */
	void openBook();
	void bookAction(BookAction action, int row = 0);
	bool inBook() const { return _mode == kBook; }

	/** The game menu lives in the globe's command box (swift-dune Fresk.swift). */
	enum Menu {
		kMenuNone,    ///< EXIT GLOBE, SEE MAP OF THIS AREA, SAVE GAME, LOAD GAME, OPTIONS & QUIT GAME
		kMenuSave,    ///< the two manual logs and Cancel
		kMenuLoad,
		kMenuOptions, ///< three music choices, EXIT GAME, Cancel
		kMenuQuit,    ///< YES I WANT TO EXIT GAME / NO I DON'T WANT TO FINISH
		kMenuMusicOrder ///< STANDARD ORDER / SHUFFLE / Cancel
	};
	void openMenu(Menu menu);
	/** Write or read one of the original's four save files (SaveGame). */
	bool saveSlot(uint slot);
	bool loadSlot(uint slot);
	/** The original's own saves (slots 2 and 3), without a menu or a message. */
	void autoSave(uint slot);
	/** The music the options row switches; the song restarts when it is turned back on. */
	void setMusic(Music *music, bool playing) { _music = music; _musicOn = playing; }
	/** EXIT GAME was confirmed: the engine returns to the launcher. */
	bool quitRequested() const { return _quitRequested; }
	/** Days on Dune, from the game clock (sixteen slots a day). */
	uint day() const;
	/**
	 * Dump runs: the sietch's Fremen, talking to them (the troop is hired),
	 * the chief's orders and a new occupation, a day passing, the spice
	 * density and the results (troop, troop-ordered, map-density, results).
	 */
	void dumpGameplay();
	/** Dump runs: the scripted scenes, the first vision, the COMM room and Duncan's bargaining (story_scene.cpp). */
	void dumpStory();
	void dumpStillsuit();
	/** Dump runs: the walk out of the palace into the desert (desert.cpp). */
	void dumpDesertWalk();
	/** Dump runs: the orni cockpit's destination screen, then a flight from it (cockpit.cpp). */
	void dumpCockpit();
	/**
	 * Developer key dune_test_cockpit (a scripted real-time test): 1 the palace
	 * front and TAKE AN ORNITHOPTER; 2 Gurney aboard on a free flight toward
	 * the nearest hidden place, made findable, for the sighting.
	 */
	void testCockpit(int mode);
	/**
	 * Developer key dune_story_setup (the story regression scenario): "comm"
	 * = after the first vision, in the COMM room with Duncan and 2000 kg in
	 * stock; "gathering" = the COMM room gathering scene (phase 0x0c).
	 */
	void storySetup(const Common::String &what);
	void prepareEcologyTest(bool showMap);
	/** Dump runs: a whole conversation with a character present. */
	void talkThrough(uint character);
	/** COME WITH ME / STAY HERE to the person Paul talks to (seg000:95e2, 9533). */
	void companionVerb();
	/** " WORK FOR ME " to the Fremen of an unrallied troop (seg000:95c1). */
	void workForMe();
	/** An ACCEPT (1) / REFUSE (2) / ARGUE (3) answer to the question on screen. */
	void answerQuestion(byte choice);
	/** The speedrun check (dune_speedrun=campaign|full): logs each route milestone. */
	void speedrun(const Common::String &part);

	/** Once per frame: drives the talking animation. */
	void update();
	void waitForNextFrame();

	/** @return true when the engine should return to the launcher */
	bool handleEvent(const Common::Event &event);
	/** Deliver input held while an original-style blocking transition ran. */
	bool pollEvent(Common::Event &event);

	World &world() { return _world; }

private:
	enum Mode {
		kRoom,
		kMap,
		kTalk,
		kBook,
		kTroop, ///< a troop's orders: its figures in a box over the room or the map
		kMixer, ///< the CD's Mixer Panel over a room, with the music commands (mixer.cpp)
		kMirror ///< the palace bedroom's mirror: Paul's reflection and the game menu
	};

	enum {
		kParagraphWidth = 126, ///< Text width inside the command box.
		kHeadStepMillis = 40   ///< the head's frame step: wait_a_bit(8), 8 ticks of 5 ms
	};

	/** What a command row does in the current screen. */
	enum RowAction {
		kRowNone,
		kRowMap,        ///< SEE DUNE MAP
		kRowTalk,       ///< a character (rowArgument = character)
		kRowOrnithopter,///< TAKE AN ORNITHOPTER: pick a destination on the map
		kRowExitMap,    ///< EXIT MAPS / EXIT GLOBE
		kRowFly,        ///< GO THERE FLYING AN ORNI
		kRowFlatMap,    ///< SEE MAP OF THIS AREA (from the globe)
		kRowSaveMenu,   ///< SAVE GAME
		kRowLoadMenu,   ///< LOAD GAME
		kRowOptionsMenu,///< OPTIONS & QUIT GAME
		kRowMenuBack,   ///< Cancel to the game menu on the globe or mirror
		kRowSaveSlot,   ///< a log (rowArgument = slot)
		kRowLoadSlot,
		kRowMusic,      ///< MUSIC OFF / MUSIC ON
		kRowMusicOrderMenu, ///< MUSIC ON (CD-STYLE)
		kRowMusicOrder, ///< STANDARD ORDER / SHUFFLE
		kRowRestart,    ///< RESTART GAME
		kRowExitGame,   ///< EXIT GAME (asks first)
		kRowConfirmExit,
		kRowCancelExit,
		kRowResults,    ///< SEE RESULTS / STANDARD VISION on the globe
		kRowDensity,    ///< SEE SPICE DENSITY / STANDARD VISION on the map
		kRowOrders,     ///< GIVE ORDERS TO TROOP (map)
		kRowContact,    ///< CONTACT FREMEN TROOPS (map): the next rallied troop
		kRowTroopTalk,  ///< " TALK TO ME " (troop chief)
		kRowTroopOccupation, ///< CHANGE TROOP OCCUPATION
		kRowSetOccupation,   ///< an occupation (rowArgument)
		kRowTroopDone,  ///< NO MORE ORDERS / Cancel
		kRowNextTroop,  ///< NEXT TROOP (CD 86fa)
		kRowFarDone,    ///< NO MORE ORDERS of a troop that takes none (CD 8770)
		kRowContactCancel, ///< Cancel under a marching troop's menu (CD d2e2)
		kRowComeWithMe, ///< " COME WITH ME " to an unrallied troop's leader
		kRowStopTalking,
		kRowTalkMore,   ///< " TALK TO ME "
		kRowWorkForMe,  ///< " WORK FOR ME " (an unrallied troop's Fremen)
		kRowOverpower,  ///< " OVERPOWER THE PRISONER " (the Harkonnen captain, CD 9584)
		kRowGiveOrders, ///< GIVE ORDERS TO TROOP (a rallied troop's chief)
		kRowCompanion,  ///< " COME WITH ME " / " STAY HERE " (characters)
		kRowAskMore,    ///< ASK FOR MORE INFORMATION (troop contact)
		kRowMirror,     ///< LOOK AT MIRROR (palace bedroom)
		kRowMixer,      ///< Mixer Panel (CD rooms)
		kRowOthers,     ///< "  Others...": the next page of rows, or the first (CD d45d)
		kRowMirrorAway, ///< Look away from the mirror
		kRowBargain,    ///< ARGUE / ACCEPT / REFUSE (rowArgument = the ds:9f value)
		kRowWhat,       ///< " WHAT ? ": the line again
		kRowContinue,   ///< " Continue..." (scripted scenes)
		kRowViewed,     ///< " Viewed" (a COMM message)
		kRowCommNew,    ///< VIEW NEW MESSAGES
		kRowCommSeen,   ///< Messages already seen
		kRowCommPick,   ///< a sender in the COMM list (rowArgument = the message index)
		kRowCommCancel, ///< "  Cancel" under the COMM list
		kRowWait,       ///< WAIT FOR EVENING / WAIT FOR MORNING (the desert)
		kRowWorm,       ///< CALL A WORM (seg000:42d1): the map, choosing where the worm goes
		kRowWormTravel, ///< GO THERE RIDING A WORM (seg000:50ea)
		kRowMassiveAttack, ///< MASSIVE ATTACK (seg000:7317)
		kRowFightDay,   ///< FIGHT FOR A WHOLE DAY (seg000:0fc5)
		kRowEspionage,  ///< ESPIONAGE (seg000:6a45)
		kRowAttack,     ///< Amiga and Sega CD: ATTACK for a troop on espionage (DOS uses kRowSetOccupation)
		kRowSearchEquipment, ///< GO & SEARCH FOR EQUIPMENT (seg000:7734 / 775c / 776d)
		kRowMoveTroop,  ///< MOVE TROOP (seg000:8064): the map, choosing where
		kRowMoveDone,   ///< "  Done" once the troop's destination is chosen (seg000:8214)
		kRowPickCancel, ///< Cancel while a move order is picked (loc_0824d)
		kRowPickAdd,    ///< ADD A DESTINATION (the prospectors; the next pick appends)
		kRowPickNew,    ///< GIVE NEW DESTINATIONS (clears the working queue)
		kRowPickDone,   ///< Done (the prospectors' queue as it stands)
		kRowProspectors,///< FIND PROSPECTORS (map)
		kRowEquipment,  ///< MODIFY EQUIPMENT (troop contact)
		kRowEquipDone,  ///< "  Done" under the equipment panel
		kRowCockpitCancel, ///< "  Cancel" on the orni cockpit (menu_multiple_cancel)
		kRowPlanDone,   ///< "Done" under the palace plan (menu ds:2012)
		kRowPlaceCancel, ///< Cancel under GO THERE: the place panel closes (floppy CS:6d31)
		kRowStatus      ///< anything not implemented: shows its name
	};

	void composeView(bool includeOccupants = true);
	bool drawVideoBackdrop(byte placeType);
	bool drawBackdropStill(byte placeType);
	Common::String _lastBackdrop; ///< logged when it changes
	void drawRoom(int pressedRow = -1, int pressedArrow = -1, bool includeOccupants = true);
	/** The navigation panel's layout and lit exits for the room (floppy seg000:329F). */
	void roomNav(bool exits[4], bool &canLeave);
	void refreshRooms();
	const RoomRecord *currentRoom() const;
	void setRows(const RowAction *actions, const int *arguments, const uint16 *commands, uint count);
	void drawSceneText(const char *text, int y, uint32 colour);
	void panelAction(Panel::Action action, int row, int arrow);
	void drawMapScreen();
	/** Tell the map where Paul stands, for its "you are here" sign and its sietch markers. */
	void syncMapPaul();
	void leaveMap();
	/** Bring ds:fb in step with the screen: at each event, and before talk conditions are tested. */
	void syncScreenByte();
	/** Fly to a place; returns where the flight ended (a sietch found on the way may be chosen). */
	uint flyTo(uint locationIndex, bool avoidUnsafe = false);
	/** Fly toward a map position (a place, or the desert when @p target < 0). */
	uint flyToward(uint16 targetLongitude, int16 targetLatitude, int target, bool avoidUnsafe = false);
	/** Fly toward a desert point picked on the map, then land at the nearest known place. */
	void travelToward(uint16 longitude, int16 latitude);
	/** Ornithopters parked on the place's pad (location byte 21; Paul's at the palace). */
	uint parkedOrnis() const;
	bool freeOrnis() const;

	// ---- The story's screens (story_scene.cpp) ----
	enum TalkKind {
		kTalkNormal,
		kTalkScene,  ///< a line of a scripted scene: " Continue..." / WHAT ?
		kTalkComm,   ///< a COMM message: " Viewed" / WHAT ?
		kTalkVision  ///< a vision message (the sender speaks, or the dream)
	};
	void openTalk(uint character, bool stageFigures = true);
	/** TALK TO ME: the speaker's next line; DOS closes the talk when there is none. */
	void talkMore();
	/** DOS: start the scene the line now up has brought, over that line. */
	void startSceneOverTalk();
	/** DOS: the companions who stay behind leave Paul as he sets out (floppy CS:432f, CD 40d5). */
	void leaveCompanionsBehind();
	/** Whether a scan or script stages @p character's troop (seg000:96f1). */
	bool stagesScannedFigures(uint character) const;
	/** Present @p character's list @p list, one line, with @p speaker's portrait. */
	void presentLine(uint speaker, uint character, uint list, byte mask, TalkKind kind, bool roomGreeting = false);
	/**
	 * The said mask of the room scans. A line is skipped only when it was said,
	 * does not repeat and has a bit of the mask: the DOS programs force 0x20
	 * for every line a scan presents (floppy a79b, CD 9f8b); TALK uses 0x80.
	 * The Amiga and the Sega CD keep 0x80 here.
	 */
	byte roomScanMask() const { return _world.dos() ? 0x20 : 0x80; }
	/** Start the script at @p cdOffset; @p holdLine keeps its triggering line until Continue. */
	void startScene(uint16 cdOffset, bool holdLine = false);
	void sceneStep();
	void endScene();
	bool maybeStartScene();
	void openComm(bool seen);
	void animateCommReceiver(bool incoming);
	/** The sender's face in the console: COMM.HSQ sprite 0x1e + sender (CD 28b5, floppy 2bbe). */
	Common::Point commFacePosition(uint sender) const;
	void drawCommFace(uint sender);
	void revealCommSender(uint sender);
	void closeCommSender(uint sender, bool animate);
	/**
	 * One step of an effect that goes by the clock: @view is shown until
	 * @millis after @due; a slow host drops pictures, not time.
	 */
	bool presentByClock(const Graphics::Surface &view, uint millis, uint32 &due, bool interruptible = false);
	void rollCommSignalRows();
	void playShipmentJourney();
	void drawCommReceiver(Sprite &console, uint glow, uint panelFrame);
	/** init_room_persons at a village (seg000:3166): stage its smugglers (seg000:2318). */
	void stageVillageSmugglers();
	void peopleAtCurrentPosition(Common::Array<byte> &people) const;
	void updateRoomVars();
	/** room_person_present_auto_dialogue over the people here (seg000:35b4); true when one speaks. */
	bool roomEntryScan(bool always = false, bool preserveContext = false);
	void landInDesert();
	/** Draw the desert again (the map or the book closes over it). */
	void showDesert();
	/** After a DOS load: take up the desert position a save holds. */
	void restoreSavedDesert();
	void drawDesert();
	/** The CD's open desert: a painted picture for the position (CD 380c). */
	void drawCdDesert(Graphics::Surface &view);
	/** The last place's harvesters standing in the desert (CD 4d06, floppy 56de). */
	void drawDesertHarvesters(Graphics::Surface &view);
	/** The working harvester's next picture (the frame task at CD 4bb9). */
	void updateDesertHarvester(uint32 now);
	Common::Array<byte> _harvesterUnder; ///< the desert view under the working harvester
	Common::Rect _harvesterRect;         ///< its area in the view; empty when none works
	uint _harvesterFrame = 0;
	uint32 _harvesterNext = 0;
	uint64 _harvesterView = 0;           ///< the place and step the working harvester was started at; 0 once left
	// ---- The walk out into the desert (desert.cpp, notes/desert-walk-spec.md) ----
	/** Leave the place on foot through exit @p exit (0xFB-0xFF; floppy 422C). */
	void walkOut(byte exit);
	/** One arrow in the desert (1 north, 2 east, 3 south, 4 west; floppy 424F). */
	void desertStep(uint direction, bool counted);
	/** The sun's glare and the faint (floppy 39C2). */
	void thirstCheck();
	/** desert_collapse_cutscene (CD 0e77): DEAD3.HNM with the slow dissolve. */
	void desertCollapse();
	void drawWalkView();
	/** The landscape of build_landscape / project_and_draw (floppy 57FA, 5A8D) into @p view. */
	void drawLandscape(Graphics::Surface &view, uint16 longitude, int16 latitude, byte fine, uint16 key, bool inPlace);
	FlightLandscape _flightLandscape;
	uint32 _flightFrameAt = 0;
	uint _flightTicks = 0; ///< landscape frames since the last step (ds:4286)
	void flightLandscapeStart(const uint16 *longitudes, const int16 *latitudes);
	void flightLandscapeReseed(uint16 longitude, int16 latitude);
	bool _walking = false;  ///< Paul walked out on foot (no ornithopter beside him)
	uint16 _walkLng = 0;    ///< ds:4 in the desert: the longitude
	int16 _walkLat = 0;     ///< ds:6 low byte: the latitude row
	byte _walkFine = 0;     ///< ds:6 high byte: 1/256 of a row
	byte _walkSteps = 0;    ///< the step counter (floppy ds:4291)
	int _walkFrom = -1;     ///< last_location_ptr: the place walked out of
	// ---- The orni cockpit's destination screen (cockpit.cpp, notes/orni-cockpit-spec.md) ----
	void openCockpit(bool changing);
	void drawCockpit();
	void cockpitHover(int x, int y);
	int cockpitArrow(int x, int y) const;
	void cockpitTap(int x, int y);
	void cockpitCancel();
	void updateCockpit(uint32 now);
	bool cockpitPlayer(int &x, int &y) const;
	bool _cockpit = false;          ///< the map is shown in the cockpit's window
	bool _flying = false;           ///< flyToward runs: kMap is the flight, not the map
	bool _cockpitChanging = false;  ///< opened by CHANGE DESTINATION during a flight
	uint32 _cockpitStart = 0;
	uint32 _cockpitDrawn = 0;
	Common::Point _cockpitPointer = Common::Point(-1, -1);
	Common::String _cockpitLabel;
	// A companion sights a place (notes/orni-flight-spec.md 7): the cabin, the line, GO TOWARDS THIS PLACE.
	bool _cabinView = false;
	int _linePlace = -1;  ///< ds:47e6: the place a line names (a message, the ill place)
	int _insetPlace = -1; ///< the map window of action 13 on that place (CD a28e)
	bool _cabinWarning = false;     ///< the cabin shows the Harkonnen-zone warning's rows, not GO TOWARDS THIS PLACE
	void drawCabin();
	void showSighting(uint place, byte relativeBearing);
	/** travel_pick_speaking_companion (CD 366f, floppy 3908): the companion, -1 nobody aboard, -2 no line (slot 0 empty). */
	int flyoverSpeaker() const;
	/** The fly-over line (CD 96d8, floppy a195): block 16, list 4, the first line whose condition holds with ds:23 = @p action. */
	bool flyoverLine(byte action, Common::String &line);
	uint16 _flightLng = 0;          ///< the flight's position when CHANGE DESTINATION opens the cockpit
	int16 _flightLat = 0;
	int _changeTarget = -1;         ///< CHANGE DESTINATION's pick: a place, -2 a desert point, -1 none
	uint16 _changeLongitude = 0;
	int16 _changeLatitude = 0;
	bool _landAtSet = false; ///< travelToward set the landing point for landInDesert()
	void drawKiss();
	void checkIdle(uint32 now, bool pendingFoldCallback = false);
	void presentVision(bool dream);
	void emperorEnding();
	/**
	 * The DOS game-over screen (floppy 10e7, CD 0d8e): a speaker's window, a
	 * caption and RESTART / LOAD / EXIT, on the CD also " WHAT ? ".
	 */
	bool endingMenu() const;
	/**
	 * The CD's DEAD.HNM (at the death) or DEAD2.HNM (at RESTART) in the game
	 * area (e6c -> c8fb), Paul's head going down once its first frame shows.
	 * The last picture stays behind the game-over window.
	 */
	void playEndingVideo(const char *name);
	/**
	 * The floppy's death animation (CS:11d0): 25 frames of DEATH1-3 as the
	 * game is lost, backwards as the player leaves the game over. The last
	 * picture stays behind the game-over window.
	 */
	void playDeathAnimation(bool reverse);
	/** RESTART or LOAD from the game over: the floppy's animation backwards, the CD's DEAD2.HNM. */
	void leaveGameOver();
	/** " WHAT ? " on the game over (9ed5): the caption's voice again, with the other take. */
	void speakEndingCaption();
	/** The caption's voice when the game-over plate is up (0e1f, 9efd with bx = -1). */
	void startEndingVoice();
	int endingRowAt(int x, int y) const;
	void endingCreditsSlideshow();
	void floppyEndingCreditsSlideshow();
	void waterOfLifeWakeUp();
	void waterOfLifeSetup();
	void ecologyWinSetup(bool wholePlanetGreen = false, bool finishPalace = false);
	void firstVisionForSetup();
	void endlessPlaySetup(bool withPaul);
	void epidemicSetup();  ///< dune_story_setup=epidemic (scripts/check_epidemic.sh)
	void chaniSetup(bool gurney); ///< dune_story_setup=chani / chani-gurney (scripts/check_chani.sh)
	void glitchSetup(const Common::String &what); ///< dune_story_setup=glitch-* (scripts/check_known_glitches.py)
	/** Story setups that check a death or the ending keep those rules in a capture run. */
	static void forceRules(bool on);
	void drawEnding();
	void findProspectors();
	static const char *characterName(uint who);
	void addRoomRows(RowAction *actions, int *arguments, uint16 *commands, bool *greyed, uint &count, bool canLeave);
	enum {
		kDesertLanding = 0xffff, ///< flyToward's answer for a landing in the open desert
		kShotDown = 0xfffe       ///< ... for an ornithopter shot down over Harkonnen land
	};
	/** pending_room_action 4 (CD 35e9/3637, floppy 3889/38d7): true for CHANGE DESTINATION, false for IGNORE WARNING. */
	bool askHostileZone();
	// The CD's flight view (travel_select_flight_video, seg000:4ec6): MNT1
	// sand, MNT2 sand to rock, MNT3 rock, MNT4 rock to sand, switched at the
	// clips' ends by the terrain ahead; and the approach clip on arrival.
	HnmPlayer *_flightVideo = nullptr;
	Common::Array<byte> _mntData[4];
	// The worm ride (worm.cpp): VER.BIN's view rect, sprite lists and frame
	// script (CD 4285 over cs:015f, floppy cs:44d9), DFL2.HNM on the CD.
	struct WormPiece {
		uint16 sprite;
		int16 dx, dy;
	};
	struct WormAnim {
		Common::Rect rect;
		Common::Array<Common::Array<WormPiece> > lists;
		Common::Array<byte> script;
		uint cursor = 0;
		bool loaded = false;
	} _wormAnim;
	Common::Array<byte> _dflData;
	bool _wormMap = false;          ///< the destination map was opened by CALL A WORM (no cockpit)
	Common::Array<byte> _wormBackdrop; ///< the view under the worm's map (320 x 152)
	byte _wormBackdropPalette[256 * 3];
	bool _wormToggle = false;       ///< floppy: ror [2937], the landscape moves every second frame
	bool wormAnimLoad();
	void wormRideSetup();
	/** One frame of the VER.BIN script over @p view; @p advance moves the script on. */
	void wormAnimFrame(Graphics::Surface &view, bool advance);
	void wormAnimAdvance();
	void wormDeparture();
	bool startCdWormView();
	void dottedColumnsPresent(const byte *pixels, const byte *palette);
	int _mntClip = -1;
	/** The last flight ended by SKIP TO DESTINATION (CD 4ffb jumps to loc_4fc3, past
	 *  "ds:4732 = ds:11C9 & 1" at loc_4fb0): the scene reload (2dfb) then skips 488a. */
	bool _flightSkipped = false;
	Common::String _pendingFlightDump; ///< dump runs: a flight frame to write once on screen
	uint32 _mntNextFrame = 0;
	Common::String _lastFlightRows; ///< the flight's verbs as last logged
	bool _skyInFlight = false;      ///< a flight is up: the sky's blend goes on over it
	bool startCdFlightView();
	void drawCdFlightView(byte terrainAhead);
	void stopCdFlightView();
	void setVideoSkyPalette();
	void playArrivalVideo(byte placeType);
	bool arrivalIsFatal(uint place);
	/** ds:2b: Paul stands in a battle (the night-attack screen, seg000:503c). */
	bool _battle = false;
	/** The worm carries Paul on the next journey (travel mode 2, seg000:4795). */
	bool _riding = false;
	/** The troop whose destination the map is choosing (MOVE TROOP), 0 none. */
	uint _movingTroop = 0;
	/** seg000:1bec after time passed: the battle may be over, or Paul dead. */
	bool battleCheck();
	/**
	 * DOS: the original draws the room again (a fortress turns sietch,
	 * a battle begins or ends, a troop arrives), which builds its people.
	 * With a talk open the build waits for the talk to close.
	 */
	void buildPeopleOnRedraw();
	/**
	 * DOS: after WAIT FOR EVENING / MORNING or FIGHT FOR A WHOLE DAY the
	 * original draws the room again (floppy CS:136d -> 3065 -> 315a, CD
	 * seg000:0fa7 -> 2db1 -> 2eb2), from the first page of its rows (31a2,
	 * CD 2efb) and with its people built (3334, CD 3090). False
	 * where there is nothing to build: in the open desert, after an ending,
	 * in the other releases.
	 */
	bool rebuildAfterPeriods();
	/** A worm journey (seg000:4703, travel mode 2). */
	void rideWormTo(int destination, bool avoidUnsafe = false);
	void speedrunRideWormTo(int destination, bool avoidUnsafe = false);
	void speedrunShowRoom(uint room, bool wait = false);
	void speedrunEnterRoom(uint room, bool wait = false);
	void speedrunStartConversation(uint character);
	void speedrunLog(const Common::String &what);
	void speedrunPause(uint millis, bool scaleToPace = true);
	void speedrunActionPause(bool before);
	void speedrunWaitRoom();
	void speedrunMouseClick(int x, int y, const char *what);
	bool speedrunAlive();
	void speedrunCampaignSetup();
	bool speedrunIndependentAttack(uint fort, int target, Common::Array<uint> &army);
	void speedrunCampaign(bool attackPalace = true);
	void speedrunEcologyCampaign(bool conquerForts);
	void speedrunFinalAttack();
	bool speedrunFight(uint place);
	void speedrunEquip(uint place, uint reservedAtomics = 0);
	bool speedrunEquipment(uint id, uint equipment, bool take);
	void speedrunConverse();
	bool speedrunMeet(uint who);
	bool speedrunCompanion(uint who, bool come);
	void speedrunWait();
	void speedrunEndlessTour();
	void speedrunTalkHere(Common::Array<uint> &newTroops);
	void speedrunVisitPlace(uint place, Common::Array<uint> &newTroops);
	void speedrunCompanions(const uint *want, uint count);
	void speedrunStory();
	bool speedrunReadNewMessages();
	void speedrunShipment();
	void speedrunSpice();
	void speedrunSpiceFields(const Common::Array<uint> &troops);
	bool _speedrunShipping = false;
	void speedrunTravel(uint place, bool avoidUnsafe = false);
	void speedrunGarrison(const Common::Array<uint> *busy = nullptr);
	void speedrunKeepInTouch();
	/** Walk into a room of the place (seg000:3f27): the entry lines may speak. */
	void enterRoom(uint room, int row = -1, int arrow = -1);
	/** The room-leave scan (CD 3faa-3fc2, 36d3): false when a person's line stops the move. */
	bool roomLeaveScan(uint room);
	bool _speedrunRecruited = false;
	int speedrunSpot(uint from, uint16 lng, int16 lat);
	bool speedrunExplore();
	/**
	 * Orders as a player gives them: the troop popup (the chief's GIVE ORDERS
	 * TO TROOP in his sietch, else the map's contact), then its rows, clicked
	 * where they stand. job < 0 keeps the occupation; harvester takes one
	 * lying free where the troop stands (MODIFY EQUIPMENT); moveTo >= 0 is a
	 * MOVE TROOP pick, -1 the prospectors' queue (queue, count).
	 */
	void speedrunOrders(uint id, int job, bool harvester, int moveTo, const uint *queue = nullptr, uint count = 0,
			bool requireFreeArrival = false);
	bool speedrunSafeUpgradeDestination(uint place) const;
	bool speedrunClickRow(RowAction action, int argument, const char *what);
	bool speedrunOpenOrders(uint id);
	bool speedrunInReach(uint id) const;
	bool speedrunCanReach(uint id) const;
	bool speedrunReach(uint id);
	void speedrunByPlace(Common::Array<uint> &ids) const;
	void speedrunCloseOrders();
	/** True the first time a key is seen (the route does each thing once, until something changes). */
	bool speedrunOnce(const Common::String &key);
	Common::Array<Common::String> _speedrunDone;
	uint _speedrunRoundVisits = 0;
	void showFinal(uint picture);
	uint _finalPicture = 0;         ///< the final scene's FINAL.HSQ picture on screen (1, 2), 0 none
	TalkKind _talkKind = kTalkNormal;
	bool _talkBargain = false;      ///< the bargaining menu is up (events 4, 5)
	Common::String _talkLastPage;   ///< for WHAT ?
	Common::Array<byte> _scene;     ///< the running scripted scene's bytes
	uint _sceneCursor = 0;
	bool _sceneActive = false;
	bool _sceneCompassDrawn = false;    ///< the scene has drawn a room with its panel
	uint32 _sceneBlinkStart = 0;
	bool _sceneContinueLit = false;
	/** World::addCompanion for a companion who joins in play: his box blinks (DOS). */
	int joinCompanion(uint character);
	void updateCompanionBlink(uint32 now);
	uint32 _blinkStepAt = 0;
	/**
	 * The palace plan (ui_draw_palace_plan, CD seg000:18ee): a floor plan of
	 * the Atreides palace over the view, from the red dot in the compass box.
	 */
	bool _palacePlan = false;
	void drawPalacePlan();
	uint16 _pendingScene = 0;
	uint _sceneReturnRoom = 0;
	Common::Array<byte> _cast;      ///< the scene's explicit cast (slot -> person, 0xff empty)
	uint _sceneKiss = 0;            ///< CHANKISS over the shot: 1 sprite 0 (scene byte 0x0a), 2 sprite 1 (0x0c)
	byte _commSignalRows[4] = {};
	int _commList = -1;             ///< the COMM list on the panel: 0 new, 1 seen, -1 none
	bool _desert = false;           ///< Paul stands in the open desert (current_scene 0xff)
	bool _visionDream = false;
	bool _deferDreamPresentation = false;
	/**
	 * The dream (present_vision_dream, CD seg000:2bd2 / floppy 2eba): the
	 * troop whose chief speaks a report (2c23-2c43: the place record's byte 9,
	 * troop 3 for message 0x0e; lip-sync 0x0e), the place (ds:47E6), when it
	 * began and when it ends by itself (wait_interruptable: CD 0xbb8 ticks,
	 * floppy 0x7d0), and the shimmer: VIS's colours 128-191 rotated one step
	 * every 6 ticks (frame task CD 2cc7 / floppy 2f8e, effect 0x0a).
	 */
	uint _dreamTroop = 0;
	int _dreamPlace = -1;
	uint32 _dreamStart = 0;
	uint32 _dreamUntil = 0;
	uint32 _dreamSeen = 0;   ///< when the hold was last looked at (time asleep does not count)
	byte _dreamPalette[64 * 3];
	bool _dreamPaletteValid = false;
	uint _dreamStep = 0xffff;
	Common::Array<byte> _dreamClean; ///< the dream's view (rows 0-147) as composed, for its wave
	void presentDreamWave();
	void endDream();
	void applyDreamPalette(uint32 now, bool force);
	void drawDreamSubtitle(const Common::String &text, bool dosRules);
	void drawPlaceInset(uint place);
	bool _ending = false;           ///< an ending text is up
	Common::String _endingText = "As Paul Atreides failed"; ///< the ending's COMMAND, found by its start
	byte _endingCode = 0;         ///< pending_room_screen_request of the death ending (2, 3, 4, 6, 7)
	int _endingHoverRow = -2;     ///< panel row lit on the game-over screen, or -1
	const char *_pendingEnding = nullptr; ///< an ending waiting for the talk to close
	bool _endingWaits = false;    ///< CD 0d8e: an ending waiting for the COMM receiver to close
	Common::Array<byte> _endingPicture; ///< behind the game over: DEAD.HNM's or the death animation's last picture (320x152)
	Common::Array<byte> _endingColours; ///< and the palette it was shown with
	byte _pendingEndingCode = 0;  ///< pending_room_screen_request behind _pendingEnding
	bool _pendingWakeUp = false; ///< Paul drank the Water of Life: he comes to after Stilgar's line (seg000:2d1e)
	uint32 _wakeUpAt = 0;        ///< when, in real play (the line's 600 ticks)
	Conversation::Position _wakeResume; ///< the talk the wake-up line interrupted, to go on after it
	Conversation::Position _companionResume;
	bool _talkCompanionWasFollowing = false; ///< the verb installed when entering this NPC's menu
	bool _seatCompanionOnClose = false; ///< DOS seats a newly following companion on talk close
	uint32 _idleStart = 0;
	bool _troopEquipment = false;   ///< the MODIFY EQUIPMENT panel is up (seg000:7cbb)
	Common::Rect _equipRects[2][7]; ///< hit zones: the troop's items, the place's free ones
	void drawEquipmentPanel(const Common::Rect &area);
	/** DOS: what the troop carries, beside "Equipment:" in the popup's report. */
	void drawTroopKit(const Common::Rect &popup);
	/** DOS MODIFY EQUIPMENT: the troop's box and the place's box. */
	void drawEquipmentBoxes(const Common::Rect &popup);
	/** "Done" under MODIFY EQUIPMENT (floppy 8a92, CD 7d68). */
	void equipmentDone();
	bool equipmentTap(int x, int y);
	/** A rallied Fremen troop stationed at @p location. */
	bool hiredTroopAt(uint location) const;
	/** The next rallied Fremen troop id after @p after, cycling (0 none). */
	Common::String _lastTroopRows; ///< logged when they change
	Common::String _lastZoom;      ///< the talk zoom, logged when it changes
	/** DOS floppy: the speaker's anchor this talk zoomed on first (ds:42fb bit 7); (-1, -1) before that. */
	Common::Point _talkZoom = Common::Point(-1, -1);
	Common::String _lastRoomRows;  ///< the room menu, logged when it changes
	bool troopInView(uint id) const; ///< the troop's icon would be in the flat map's view
	uint nextRalliedTroop(uint after) const;
	/** The contact popup's menu, chosen when the contact opens (CD 780a, floppy 8532). */
	enum ContactMenu {
		kContactFull,
		kContactFar,     ///< NEXT TROOP, NO MORE ORDERS: too far, or captured
		kContactMarching ///< CHANGE DESTINATION, NEXT TROOP, Cancel
	};
	ContactMenu _contactMenu = kContactFull;
	int _contactTop = -1;            ///< the contact popup's top row
	Common::Rect _contactRect;       ///< the contact popup as last drawn
	Common::Rect _equipPlaceRect;    ///< the place's box of MODIFY EQUIPMENT
	/** The last troop CONTACT FREMEN TROOPS reached (data_01955), 0 none. */
	uint _lastContacted = 0;
	/** draw_orni (seg000:3aa9): ORNYTK parts at a pad slot, @p frame 0 parked .. 0x21 gone. */
	void drawOrni(Graphics::Surface &target, int x, int y, uint frame);
	Common::Point orniPad() const;
	void drawParkedOrnis(Graphics::Surface &target, uint skip);
	/** orni_anim_loop (seg000:47fb): take-off (+1) or landing (-1) over the current room. */
	void animateOrni(int step);
	/**
	 * Paul's head on the panel (ds:E8, GameState::kHeadIndex: ICONES 0x10 +
	 * index, 10 faces the player), one frame every 8 ticks (40 ms):
	 * ui_hud_head_animate_up (CD seg000:17e6, floppy 1b64), blocked while
	 * travelling (CD ds:11C9, floppy ds:11D6); animate_down (CD 181e, floppy
	 * 1b82); the fold to 9 then 8 (CD 1843, floppy 1b98). Capture runs set
	 * the last frame at once, so a harness run always ends on it.
	 */
	void headUp(const char *why);
	void headDown(const char *why);
	void headFold(const char *why);
	void setHead(uint index, bool step);
	/** The head at a departure (CD 4745 / 47ad, floppy 4f55 / 4fc7 / 5019). */
	void headForDeparture();
	/** CD only: a character's line lowers the head in text mode (9fec -> 11803). */
	void lineHeadDown();
	bool _headTravel = false; ///< ds:11C9 (CD) / ds:11D6 (floppy) set: the head cannot come up
	/**
	 * The CD's voice_subtitle_mode (ds:28E7): 0 text in the strip at the
	 * foot, 1 a balloon, 2 no text. The globe/map view forces 1 (5a1a); the
	 * room view restores the player's choice (ds:28E8, 1877), which
	 * defaultVoiceMode() takes from the settings (the original's start: 2
	 * with digital voices in English, cfa0).
	 */
	byte _voiceMode = 0;
	byte defaultVoiceMode() const;
	/** How the line on screen shows its words; chosen when it is laid out. */
	enum LineForm { kFormStrip, kFormBalloon, kFormNone };
	LineForm lineForm() const;
	LineForm _lineForm = kFormBalloon;
	bool voiceBase();
	bool voiceOutsideNow() const;
	VoiceLine conversationVoice(byte speaker) const;
	/** The page on screen is a line of a talk that the CD speaks. */
	bool talkLineVoiced() const;
	void prepareLineVoice();   ///< the conversation's new page, before it is laid out
	void prepareTroopVoice();  ///< the troop popup's new line, before drawTroop()
	void preparePromptVoice(uint commandId); ///< "Show me where ..." (80df)
	void repeatLineVoice();    ///< " WHAT ? " (9ed5), before the line is laid out again
	void prepareCabinVoice(uint speaker); ///< the flight's line, before the cabin is drawn
	void startPreparedVoice(); ///< after the line is drawn (a0d3)
	/** The voice goes on over the map: a march ordered from the popup (8243 jumps to the map). */
	void keepVoiceOnMap() { _voiceOwner = kMap; }
	void updateVoice();        ///< the end of a voice, and a screen left behind
	/** Hold the screen until the voice is over (abd5), at least @p minimum ms. */
	void waitForVoice(uint32 minimum, bool interruptible);
	/** The narrator's file PZ<number>I (ab45): the COMM room's and the worm's words. */
	void narrate(uint number);
	/** The wait of aba9: the narrator's file to its end, at most 1000 ticks. */
	void waitForNarrator();
	/** The talk menu's first row reads ">>>>  TALK TO ME  <<<<" while a voice sounds (d617). */
	void applySpeechRow();  ///< the row's words only, for a draw that follows
	void showSpeechRow();   ///< applySpeechRow(), and the panel drawn
	void redrawTalkRows();
	Speech _speech{g_system};
	Common::RandomSource _voiceRandom{"dune-voice"}; ///< the takes (89d3); the game's generator is not touched
	uint16 _voiceBaseTable[kVoiceGroups] = {};
	int _voiceBaseState = 0;    ///< 0 not built yet, 1 built, -1 no data
	VoiceLine _cabinVoice;      ///< the flyover line flyoverLine() picked
	VoiceLine _lastVoice;       ///< the line " WHAT ? " says again
	bool _lastVoiceValid = false;
	byte _commSender = 0;       ///< ds:47a9, the sender on the COMM receiver (28a1), 0 once it has closed (2902)
	bool _endingVoiceTake = false; ///< the game-over caption's take (a6d1): none, then B, alternately
	VoiceClip _nextClip, _nextPlaceClip; ///< prepared, not yet started
	Common::String _nextName, _nextPlaceName;
	uint _placeNumber = 0;      ///< ds:dc30: the place name after the line (a28e)
	bool _voicePrepared = false;
	bool _lineHasVoice = false; ///< the line on screen has its recording
	bool _voiceActive = false;  ///< started and not yet seen to end
	bool _speechRow = false;
	uint32 _voiceRan = 0, _voiceSeen = 0, _voiceFirstMillis = 0;
	Mode _voiceOwner = kRoom;
	bool _talkExits[4] = { false, false, false, false };

	// The CD's face while a line is spoken (FINDINGS "The CD's mouths").
	/** Capture runs: the mouth does not follow the clock. */
	bool capturesAtOnce() const;
	/** The talk's face for the voice that is about to start (9f1c, a75c). */
	void beginVoiceFace();
	/** The troop popup's head for it (9e75). */
	void beginPopupMouth();
	/** The first code, or in capture runs the codes up to the last, on @p face. */
	void beginMouth(VoiceFace &face, Sprite &sheet, uint portrait, uint variant, const Common::Rect &clip);
	void drawMouth(uint code, uint step);
	void stepMouth();          ///< the code of this moment (a7c2)
	bool mouthRunning() const; ///< ds:dc2b: the stream, or a recording without one, is not over
	/** The talk's figure drawn again over its view, and @p area shown. */
	void showFace(Common::Rect area);
	/** The speaker, his words and the place window over the view. */
	void drawTalkFigure();
	/** The DOS troop popup's head box. */
	/** DOS CD: the popup's head is the captain's, for a prisoner (CD 7a6a). */
	bool popupShowsPrisoner() const;
	void drawTroopHead(const Common::Rect &head);
	/** The head sheet of the popup, FRM1-3 or HARK; null when it is missing. */
	const Common::Array<byte> *headSheet(uint head);
	/** The head box again with its mouth, on the screen and in _troopFrame. */
	void showPopupHead();
	Common::Array<byte> _headSheet; ///< the last sheet headSheet() unpacked
	int _headSheetIndex = -1;
	Common::Array<byte> _planSheet; ///< PALPLAN.HSQ, for the talk's place window
	void forgetVoiceFace();    ///< another face comes: nothing of this one stays

	VoiceFace _voiceFace;      ///< the talk's face as its voice has left it
	VoiceFace _popupFace;      ///< the popup head's mouth, over its rest frame
	bool _faceVoiced = false;  ///< the talk shows _voiceFace, not a talking set
	bool _faceStart = false;   ///< a prepared voice whose face is not set up yet
	byte _nextFace = 0;        ///< its face (a6cc puts the captain's there for two lines)
	Sprite *_captainFace = nullptr; ///< HARK.HSQ for those lines
	Sprite *_faceSheet = nullptr;   ///< the sheet _voiceFace is of: _talkSheet or _captainFace
	uint _faceRestSet = 0, _facePerson = 0, _faceVariant = 0;
	int _faceMouthTop = 200;   ///< the row idle redraws stop at while the mouth moves (9c94)
	Common::Array<byte> _talkBackdrop; ///< the view under a voiced talk's figure
	VoiceFace *_mouthFace = nullptr; ///< where the codes are drawn now
	Sprite *_mouthSheet = nullptr;
	Common::Rect _mouthClip;   ///< the speaker's rectangle (ds:dc28), or all of the popup's head
	uint _mouthPortrait = 0, _mouthVariant = 0, _mouthPart = 0;
	int _mouthCode = -1;       ///< ds:dc2a
	bool _mouthLive = false;   ///< the stream is still followed by the clock
	uint32 _mouthTailAt = 0;   ///< _voiceRan when the sound ended, 0 while it sounds
	Sprite *_popupSheet = nullptr; ///< the popup head's sheet while a mouth is on it
	uint _popupTroop = 0, _popupHead = 0;
	bool _popupVoiced = false;
	Common::Rect _popupBox;    ///< the head box as last drawn
	void openMirror();
	void drawMirror();
	/** The mirror's picture, the view's rows only. */
	void drawMirrorPicture();
	/** ds:10 bit 7: Chani is travelling and stands beside Paul (DOS). */
	bool mirrorWithChani() const;
	/** The DOS programs move both faces in the mirror; real time only. */
	void updateMirror(uint32 now);
	// ---- The CD's Mixer Panel (mixer.cpp) ----
	void openMixer();
	void closeMixer(const char *why);
	/** The panel over the room's picture, the music commands under it. */
	void drawCdMusicMenu();
	void cdMusicCommand(int row);
	void mixerEvent(const Common::Event &event);
	void setMixerLanguage(uint language);
	void setMixerMode(byte mode);
	void setMixerLevel(Mixer::Slider slider, byte level);
	void playVoiceTest(); ///< a553: the panel's VOICE TEST
	int _mixerDrag = -1; ///< the slider the finger holds
	void drawResults();
	/** The two titles of the results page: the day and the charisma. */
	void resultsTitles(uint day, uint charisma, Common::String &dayTitle, Common::String &charismaTitle);
	void openTroop(uint troopId, bool fromMap);
	/** A troop contacted from the map (CD 8685, floppy 9381). */
	void contactTroop(uint troopId);
	/** CD 86b9: with a contact range below 2, the first troop of Paul's place. */
	void contactPaulsTroop();
	/** A click on a troop's figure (CD 872c, floppy 9426): open, change or refresh the contact. */
	void contactFigure(uint troopId);
	/** NEXT TROOP (CD 86fa, floppy 93f4): the next troop by number that has a figure on the map. */
	void contactNextTroop(uint after);
	/** The next troop after @p after with a figure in view (0 = none but @p after). */
	uint nextTroopInView(uint after) const;
	/** The marks a closing contact leaves (CD 7b58, floppy 887f). */
	void closeContact();
	/** Close the contact over the map; back to the room when @p toRoom. */
	void leaveContact(bool toRoom);
	/** A click on the flat map while a troop's popup is open over it. */
	void contactMapTap(int x, int y);
	/** The right button on the DOS flat map: the troop box (floppy 6a84). */
	void mapRightClick(int x, int y);
	/** Paul's distance to the troop's position is greater than the contact range (CD 7c63). */
	bool troopOutOfReach(uint troopId) const;
	void reachTroopsForTest(); ///< story setups: every troop in contact range
	void drawTroop(bool stageForConditions = true);
	void drawInfoBox(const Common::Array<Common::String> &lines);
	/** The sky record for a time (sky_palette_id_for_time: CD 395f, floppy 3bed), minus the table's 8. */
	static uint skyPaletteFor(uint16 gameTime);
	uint skyPalette() const;
	/**
	 * The time-of-day light (the sky's 80 colours and the panel's tail, CD
	 * 388d-39e1, floppy 3b13-3c55): set_sky_palette writes the record of the
	 * hour, or leaves a running blend alone; each period that changes the
	 * record while an outdoor view is up arms the blend (38e1 / 3b7b): 0x40
	 * steps, one every 0x10 ticks, each moving the live colours by
	 * (target - live) / steps left. The CD's rooms read SKYDN.HSQ (151
	 * colours at 73, 16 at 240) unless ds:22e3 = 0 (room 0x1005 only); the
	 * floppy SKY.HSQ (80 at 128, 15 at 240).
	 */
	struct SkyLight {
		int record = -1;       ///< current_sky_palette (CD ds:46d6, floppy 4232), minus 8
		bool active = false;   ///< ds:46df / floppy 423b: an outdoor view is up
		bool skyDn = false;    ///< ds:22e3: the record comes from SKYDN.HSQ
		uint steps = 0;        ///< ds:46d7 / floppy 4233: blend steps left
		uint32 next = 0;       ///< when the next step is due
		byte live[256 * 3];    ///< 6-bit DAC values of the sky's ranges
		byte target[256 * 3];
	};
	SkyLight _sky;
	bool loadSkyRecord(uint record, bool skyDn, byte *rgb6);
	void writeSkyLight();
	void setSkyPalette(bool skyDn);
	void skyPeriodChanged(bool blend);
	void updateSkyBlend(uint32 now);
	void spiralPresent(uint32 actionTime);
	uint32 roomSpiralMillis(uint steps, uint refreshRemainder = 0) const;
	/**
	 * The view dissolve (floppy CS:30bb-30f7, CD seg000:2e05-2e44): every
	 * present of a room compares "this view drew a sky" (ds:423b, CD 46df)
	 * with the value of the present before it (ds:423c, CD 46e0); where they
	 * differ the new view comes through driver effect 0x10.
	 */
	bool viewDrawsSky(uint room) const;
	bool noteViewSky();
	void dissolveSceneShot();
	void dissolveView(const byte *oldPalette);
	int _viewSky = -1;           ///< ds:423c / CD 46e0; -1 before the first present
	bool _outerTransition = false; ///< the present is the drawer of another transition
	uint32 _walkClick = 0;       ///< the click that walks into the room being presented
	bool _walkSietchExit = false; ///< the floppy walk out of a sietch (dissolves in harness runs too)
	bool waitPumping(uint32 millis, bool interruptible = false);
	void beginBlockingInput();
	void endBlockingInput();
	bool waitPanelTransition(uint32 millis);
	/**
	 * The command panel's fold (floppy CS:cce4-cd02, CD seg000:d280-d2bc):
	 * an action that changes the panel's menu asks for it (ds:fed6, CD dce6,
	 * set by the menu push and pop), and the next present of the panel folds
	 * the old one into the new: the hands close, seventeen steps, the hands
	 * open.
	 */
	bool panelFoldAllowed() const;
	void requestPanelFold();
	enum PanelOwner { kPanelOther, kPanelTalk, kPanelTroop };
	void presentPanel(PanelOwner owner = kPanelOther);
	bool panelRowsChanged() const;
	void playPanelFold(const Common::Array<byte> &oldFrame);
	bool _foldRequested = false;
	Common::Array<byte> _foldFrame;
	uint16 _rowCommands[Panel::kCommandRows] = {};    ///< the rows last set
	uint16 _screenCommands[Panel::kCommandRows] = {}; ///< the rows last presented
	PanelOwner _screenOwner = kPanelOther;
	bool _talkOpening = false; ///< the talk's first present is still to come
	void playVisionGlance(bool medium);
	void waitForFirstDream();
	bool dreamMosaic() const;
	void grabScreen(Common::Array<byte> &frame);
	/**
	 * A turn of the book's page (floppy CS:b132-b16e and afd6-afe6, CD
	 * seg000:b1af-b036): the panel's little book flips a page, the page's
	 * sound, then driver effect 0x0e curls the old page over to the new one.
	 * The book is already at the new page.
	 */
	void turnBookPage(bool forward);
	void composeBook();
	bool _bookPastEnd = false; ///< ds:c6 bit 2: turned past the last page
	/** The floppy's credits behind the book (CS:0a1f, task 0b06). */
	void startBookCredits();
	void stopBookCredits();
	void drawBookCredits();
	bool _bookCredits = false;
	uint32 _bookCreditsStart = 0;
	int _bookCreditsScroll = 0; ///< the last scroll shown, in pixels
	void playDreamMosaic(const Common::Array<byte> &oldFrame, const byte *oldPalette, const byte *newPalette, bool entry);
	Common::Array<Common::Event> _panelDeferredInput;
	Common::Event _panelLastMouseEvent;
	uint _blockingInputDepth = 0;
	byte _panelStartButtons = 0;
	bool _panelSawMouse = false;
	bool _panelCoalesceMouse = false;
	uint _lastProbeStep = 0xffff; ///< the CD flight's probe, logged once a step
	bool _waitingBlend = false; ///< the WAIT verbs blend even in a capture run
	bool _holdPresent = false;  ///< drawRoom composes without showing
	bool _holdRedraw = false;   ///< passTime leaves the view to its caller
	enum { kMaxRoomRows = 32 };
	/** The night battle view in a battle (ds:2b, CD 2dd3; F4). */
	static const bool kNightBattleView = true;
	uint _roomRowSkip = 0;      ///< the room menu's skip (records), paged by " Others..."
	bool _keepRowSkip = false;  ///< the next drawRoom keeps the page
	uint _menuRowSkip = 0;      ///< the page the palace plan or the message list was opened from
	void restoreRowPage();      ///< DOS: that menu closes: back to its page
	bool _talkFromRow = false;  ///< set around a room row's startConversation, for openTalk
	bool _roomPeopleKept = false; ///< DOS: the room shown next keeps its people as built (talk close, CS:a278, CD 97cf)
	bool _buildAtTalkClose = false; ///< DOS: the original drew the room again under this talk; its close builds the people
	bool _talkOverpower = false; ///< DOS: this talk's verb is " OVERPOWER THE PRISONER " (set when the menu is built)
	bool overpowerVerb() const;
	bool _talkRowSkipKept = false; ///< DOS: this talk was opened from a room row (see endConversation)
	uint _talkRowSkip = 0;      ///< the page of room rows that talk was opened from,
	uint _talkRowPlace = 0;     ///< the place and
	uint _talkRowRoom = 0;      ///< the room it was opened in
	/**
	 * DOS: after a talk with a companion who still follows the program draws
	 * nothing again (floppy CS:a2c5 -> a130, CD 9825 -> 9673): his portrait
	 * stays on the view until a picture is drawn over it, and stays his hit
	 * area (floppy 9f28, CD 945b).
	 */
	Sprite *_lingerSheet = nullptr;
	uint _lingerWho = 0;
	uint _lingerAnimation = 0;  ///< the sheet's rest animation
	uint _lingerFrame = 0;      ///< the frame the silent face was left on
	uint _lingerPlace = 0, _lingerRoom = 0;
	bool _keepPortrait = false; ///< the next drawRoom keeps that portrait
	bool _lingerUnseen = false; ///< a talk in a battle: the hit areas stay, the portrait is gone
	bool _lingerVoiced = false; ///< the portrait left is _voiceFace, its mouth as the voice left it
	bool _talkZoomed = false;   ///< the view was zoomed on this talk's speaker (ds:42fb bit 7, CD 47a4)
	void dropPortrait();
	/** Draw a talking head's sheet over the view, with its colours. */
	void drawPortrait(Sprite &sheet, uint animation, uint frame);
	/** The night battle (CD 0acd / floppy 0c51, drawn for every room while ds:2b is set, CD 2dd3). */
	NightAttack *_nightAttack = nullptr;
	class Sound *_attackSound = nullptr; ///< SN3 (CD) / SD3 (floppy): the night battle (CD 0b1c)
	Sprite *_attackSheet = nullptr;
	Common::Array<byte> _attackData;
	uint32 _attackLast = 0;
	uint16 _battleBackdrop = 0; ///< the sprite last logged
	void drawNightBattle();
	void endNightBattle();
	void updateNightBattle(uint32 now);
	enum {
		kCdFlightStepMillis = 3834, ///< 0x300 ticks: the CD's travel step (travel_pump 4f2e)
		kSkyStepMillis = 80,   ///< 0x10 ticks of the 200.3 Hz timer (CD 3901, floppy 3b9e)
		kFloppyWaitPrepareMillis = 54, ///< ceil of the original 53.320 ms WAIT preparation at 12 MIPS
		kSpiralStepMillis = 11, ///< transition 0x2a's step (segvga 2572: 3 counts after the previous stamp, 2-3 ticks; fitted to captures/evening)
		kDepartureLineMillis = 650 ///< a companion's "I'm staying here" before the flight takes the view
	};
	void passTime(uint slots);
	bool ensureSaves();
	void setSaveMenuRows();
	Common::String slotLabel(uint slot, int time, Common::String label) const;
	void toggleMusic();
	void playCurrentMusic();

	bool loadDialogue();
	void closeBook();
	void drawBook();
	/** DOS CD: a click in the open book, by the original's records. */
	void clickCdBook(int x, int y);
	void playBookVideo(const char *name);
	void endConversation();
	/** The captain's hands are cuffed (ds:f0): HARK.HSQ's second sets. */
	bool talkCuffed() const;
	/** The set of the face while the speaker is silent, and its idle movement. */
	uint talkRestSet() const;
	void updatePortraitIdle(uint32 now);
	void startTalkAnimation();
	int highlightedTalkRow() const;
	/** A scripted scene's compass is dark by now. */
	bool sceneCompassDark() const;
	/**
	 * A touch screen has no pointer: a finger leaves no row lit (the talk's
	 * tap highlight is kept). A mouse lights the command row it points at.
	 * The developer key dune_touchscreen=1 makes the engine act as a touch
	 * screen (for the checks).
	 */
	bool touchScreen() const;
	/** The mouse lights the command row under (x, y) in a room or a talk; one row redraw per change. */
	void hoverCommandRow(int x, int y);
	/** The row the mouse pointer lights in this mode (-1 none). */
	int mouseHoverRow() const;
	bool commandRowsLight() const;
	/** The loops of a flight read their own events: light the row for them too. */
	void hoverInLoop(const Common::Event &event);
	/** Set the command rows; a new set lights the row under the last mouse position again. */
	void setPanelRows(const uint16 *rows);
	void drawTalk();
	void setTalkRows();
	bool usesDialogueStrip() const;
	bool usesFloppyBalloon() const;
	/** A talk's balloon laid out by the DOS descriptors: the floppy's, and the CD's in mode 1 (not a dream). */
	bool usesDescriptorBalloon() const;
	void layoutTalkPage();
	/** The DOS troop popup's line, in its area from (x, y). */
	void drawContactLine(int x, int y, int height);
	void drawBubble(const Common::Array<Common::String> &lines, uint first, uint count, const Common::Rect &box, byte ink, int pad = 12);
	uint bubbleLines() const;

	void presentVerb(uint list);
	/**
	 * present_first_matching_dialogue_line's seeds (CD 94f3 -> 9519, floppy
	 * 9fdd): before phase 0x64, a speaker below 9 has the latest ill place
	 * (ds:11db) named for the text codes 0x81/0x82 ("We have to go to ... to
	 * stem the epidemic."). The room menu names the current place again
	 * (2ecd), which endConversation stands for.
	 */
	void stageIllnessNames(uint speaker);
	bool _illnessNamesStaged = false;
	/** set_game_phase_and_trigger_callbacks (seg000:121f). */
	void setGamePhase(byte phase);
	void applyStory();
	/** run_game_phase_triggers (seg000:b17a): the first matching line of DIALOGUE 16 list 7 fires its event. */
	void runPhaseTriggers();
	/** DOS CD, after a load: the lines an older engine save's journal lacks. */
	void completeCdJournal();
	static void storyEvent(void *context, byte event, bool wasSaid, uint speaker);
	void stageTroopForConditions(uint troopId);
	/**
	 * One line of the troop's answer list (character 15, list 4) with
	 * pending_room_action @p action (troop_present_reaction_line, CD 7bb9):
	 * the line goes to the popup; false when its event dropped the gate.
	 */
	bool troopReaction(byte action);
	/** GO & SEARCH FOR EQUIPMENT for the open troop (CD seg000:7734-77d4, floppy 8498-852f). */
	void searchForEquipment();
	/** Back to the map after an order that sends the troop off. */
	void closeTroopForMarch();
	bool nextTroopLine();
	void troopSceneStep();
	uint16 _troopScene = 0;      ///< a scripted scene running over the troop popup (the prospector's lesson)
	uint _troopSceneCursor = 0;
	/**
	 * MOVE TROOP over the troop popup (seg000:8064): the density popup is up,
	 * the caption asks where to go and a tap on the popup's window picks a
	 * place. The prospectors fill a working queue of three (ds:4274, count
	 * ds:4294) first.
	 */
	bool _troopPicking = false;
	uint16 _pickQueue[3] = { 0, 0, 0 };
	uint _pickCount = 0;
	Common::String _pickLineBefore;
	void startTroopPick();
	void troopPickTap(int x, int y);
	/** A step of the figures and the ring under a DOS troop popup. */
	void stepTroopPopupMap();
	Graphics::ManagedSurface _troopFrame; ///< the popup's last full draw
	/** True, and the contact closed, when the popup's troop has left the game. */
	bool dropGoneTroop();
	void endTroopPick(int dest);
	/** The job order (floppy 7823, CD 6a89) for the popup's troop, with the chief's answer; false when refused. */
	bool orderTroopJob(byte job);
	/**
	 * The chief's answer to a destination (floppy 8fd6, CD 82da; ds:23 = 0x0b,
	 * 0x10 when the troop is already there); false when he refuses.
	 */
	bool troopMoveReaction(uint dest);
	/** DOS ESPIONAGE (floppy 77df, CD 6a45). */
	void orderEspionage();

	OSystem *_system;
	Resource &_resources;
	StartupLog &_log;
	mutable Panel _panel;
	Sound _pageSound{_system}; ///< SN2 (CD) / SD2 (floppy): a page turns
	Sound _shipmentSound; // the final receiver beep continues as Duncan opens his report
	Sound _harvesterSound; ///< SN5 (CD) / SD5 (floppy): a working harvester in view
	Graphics::ManagedSurface _surface;
	Mode _mode;
	uint _room;    ///< Current room, 1-based in the place's table.
	bool _viewOk;  ///< The last composeView() found its resources.

	GameState _state;
	World _world;
	Common::Array<RoomRecord> _rooms; ///< The current place's room table.
	SentenceBank *_sentences;
	Dialogue *_dialogue;
	Conditions *_conditions;
	Conversation *_conversation;
	Book *_book;
	MapScreen *_map;
	SaveGame *_saves;
	Menu _menu;
	uint16 _menuStatus; ///< COMMAND id shown on the last row after a save (0xffff: none).
	Music *_music;
	bool _musicOn;
	byte _amigaMusic; ///< Original resource choice: M2 at startup, M3 inside sietches.
	byte _musicOrder; ///< Original ds:33fe menu selection: 0 game relative, 1 standard, 3 shuffle.
	bool _quitRequested;

	uint _troopId;       ///< the troop whose orders are shown
	bool _troopFromMap;
	bool _troopChoosing; ///< the occupation list instead of the orders
	bool _recruiting;    ///< COME WITH ME / STOP TALKING for an unrallied troop's leader
	bool _troopFromRoom; ///< the contact came from a chief in the room: NO MORE ORDERS returns there
	uint _hireTroop;     ///< troop to hire when the conversation with the Fremen ends
	uint32 _clockStart;  ///< real time of the last clock slot
	uint32 _clockLast = 0;            ///< the last update that looked at the clock
	byte _pendingPhase = 0;       ///< a chapter a spoken line asked for (applied between lines)
	bool _pendingTriggers = false;
	uint _orniFrame = 0; ///< orni_anim_frame: 0 parked, 0xff hidden (during take-off)

	// The CD's exterior backdrop: the last picture of the place's arrival video.
	Common::String _backdropName;
	Common::String _lastStanding; ///< the last "Room people:" log line
	Common::Array<byte> _backdrop;
	byte _backdropPalette[256 * 3];

	RowAction _rowActions[Panel::kCommandRows];
	int _rowArguments[Panel::kCommandRows];

	Sprite *_talkSheet;
	Common::Array<Common::String> _talkLines;
	Common::Rect _talkBox;
	struct WordSpacing {
		int advance, remainder;
	};
	Common::Array<WordSpacing> _talkGaps;
	Common::Point _talkPointer = Common::Point(-1, -1);
	uint _talkWho;       ///< the DIALOGUE group Paul talks to
	uint _talkVariant;   ///< ds:4327: 0 a named face, v the set v - 1 (portraits.h)
	bool _talkEnded;     ///< the lines are out: only the verbs remain (the room unzoomed)
	uint _talkRecruit;   ///< troop whose WORK FOR ME answer is being shown (0: none)
	bool _talkRecruitOk;
	Common::Point _personPos[24]; ///< top-left of each person's marker in the current room (-1: absent)
	uint16 _personFrame[24];      ///< the PERS frame each person stands as (for taps on them)
	/** The person whose figure is under a view position, or -1. */
	int personAt(int x, int y) const;
	Common::String _troopLine;    ///< the troop contact popup's current line
	Common::String _troopKitLine; ///< the line whose event shows the kit (action 7)
	byte _equipBefore = 0;        ///< the kit when MODIFY EQUIPMENT opened (ds:3d)
	uint _talkLine;      ///< First line of _talkLines on screen.
	uint _talkPage;      ///< Pages shown so far (dump names, animation choice).
	uint _talkAnimation;
	uint _talkFrame;
	uint32 _talkStart;
	bool _talkAnimating;
	uint _talkFirstFrame;                 ///< of the talking set
	PortraitAnimator _talkFace;           ///< the silent face's idle movement
	bool _talkIdleSeen;                   ///< one has played in this page (logged once)
	PortraitAnimator _mirrorPaul, _mirrorChani;
	uint32 _mirrorStep;                   ///< when the mirror's faces last stepped
	Common::RandomSource _idleRandom;     ///< its own numbers: the game's generator is not touched
};

} // namespace Dune

#endif // ENGINES_DUNE_SCENE_H
