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

#ifndef ENGINES_DUNE_MAP_H
#define ENGINES_DUNE_MAP_H

#include "common/array.h"
#include "common/rect.h"
#include "common/scummsys.h"
#include "common/str.h"

#include "graphics/managed_surface.h"

class OSystem;

namespace Dune {

/** The palette index of a MAP.HSQ terrain value (0-15) on the flat map and the globe. */
byte terrainColour(uint terrain);

class Panel;
class Resource;
class SentenceBank;
class Sprite;
class StartupLog;
class World;
struct Location;

/**
 * The flat map of Arrakis (MAP.HSQ, 50681 bytes of 4-bit terrain in rows of
 * varying length described by TABLAT.BIN) drawn the way the original does
 * it, band by band with horizontal and vertical interpolation: a port of
 * madmoose's dune-rust map_renderer.rs. The view is 312x144 at (4,4) in the
 * 320x152 picture, 36 latitude rows of four pixels each.
 */
class MapRenderer {
public:
	enum {
		kBands = 196,
		kBandBegin = 5,
		kBandEnd = 191,
		kViewX = 4,
		kViewY = 4,
		kViewWidth = 312,
		kViewRows = 36,
		kMapSize = 50681,
		kTablatSize = 792,
		kMapBase = 0x62fc
	};

	MapRenderer(const Common::Array<byte> &map, const Common::Array<byte> &tablat);

	/** Draw the map around (latitude, longitude): latitude -75..75, longitude 0..65535. */
	void draw(Graphics::Surface &view, int16 latitude, uint16 longitude);
	/** Where a place appears in the view for the same window, or false when off-screen. */
	bool project(int16 latitude, uint16 longitude, int16 placeLatitude, uint16 placeLongitude, int &x, int &y,
			bool troopMargin = false) const;
	/** The inverse of project(): the map position under a view pixel. */
	bool unproject(int16 latitude, uint16 longitude, int x, int y, int16 &placeLatitude, uint16 &placeLongitude) const;

	uint16 rowLength(uint16 row) const;
	uint16 rowOffset(uint16 row) const;

private:
	void drawBand(Graphics::Surface &view, uint16 band, uint16 row, uint16 longitude);
	byte mapPixel(uint offset) const;
	void interpolateLine(uint16 row, uint16 longitude, uint16 output);
	void interpolateVertically(uint16 row);
	void postProcess(uint16 row);

	const Common::Array<byte> &_map;
	struct TablatEntry {
		uint16 offset, length;
	};
	TablatEntry _tablat[99];
	byte _buffer[4096];
};

/**
 * The map screens: the flat map with the location icons of ONMAP.HSQ
 * (frames 122 + place kind, +5 for sietches out of reach, as the executable's
 * sub_15DCE draws them) and the globe of FRESK.HSQ with live territory
 * colours in results mode. Only the flat map has place icons and hit boxes.
 */
class MapScreen {
public:
	enum Mode {
		kFlat,
		kGlobe
	};

	MapScreen(OSystem *system, Resource &resources, StartupLog &log, World &world);
	~MapScreen();

	/**
	 * Open the flat map or the globe. @p fromFlatView: the globe opens from
	 * the flat map's planet and takes the flat view's centre (floppy
	 * ds:2144/2146, the zoomed-globe position) instead of Paul's place.
	 */
	bool open(Mode mode, bool selectDestination, bool fromFlatView = false);
	Mode mode() const { return _mode; }
	bool selecting() const { return _selecting; }
	int destination() const { return _destination; }

	void centreOn(uint locationIndex);
	/** The flat map's view centred on a position (CD 5b60, then b6c3). */
	void centreOnPoint(uint16 longitude, int16 latitude);
	/** The flat map's centre button and its opening (floppy CS:68fb): the view round Paul. */
	void centreOnPaul();
	/** The flat view's first row for a centre row. */
	int16 viewTop(int centre) const;
	/** Paul in the open desert (ds:8 = 0xff): his own position (ds:4, ds:6) instead of a place's. */
	void setPaulInDesert(bool desert, uint16 longitude, int16 latitude) {
		_paulInDesert = desert;
		_paulLongitude = longitude;
		_paulLatitude = latitude;
	}
	/** Paul's map position (floppy CS:42d8, CD 407e): the flight's, the open desert's, else his place's. */
	void paulPosition(uint16 &longitude, int16 &latitude) const;
	/**
	 * The globe's centre-on-player (CD seg000:ba9e: the centre button, and
	 * after LOAD GAME): the rotation phase and the tilt of Paul's place,
	 * the tilt limited only to +-98 (no +-32 floor as when the globe opens).
	 */
	void centreOnPlayer();
	/** The globe's rotation phase, 0..397 (floppy ds:4493): 398 * rotation >> 16. */
	uint globePhase() const { return (398u * _rotation) >> 16; }
	int globeTilt() const { return _tilt; }
	/** Set the rotation to the first longitude whose phase is @p phase (mod 398). */
	void setGlobePhase(int phase);
	/**
	 * The globe's rotation frame task (CD seg000:b9ae): the phase + 1 after
	 * every pass, about 1.9 per second on the original. Called with the
	 * time; returns true when the phase moved (the caller redraws).
	 */
	bool creep(uint32 now);
	/** The measured pass time: 6 phases in about 3.12 s (captures/globe-results). */
	static const uint32 kCreepMillis = 520;
	/** Centre on a map position (the desert: the orni cockpit's window, seg000:5b5d). */
	void centreOnPosition(uint16 longitude, int16 latitude);
	/**
	 * map_draw_zoomed_globe's windowed mode (CD seg000:b6c3, floppy
	 * sub_D467/D490): one map row per screen row, one cell per pixel, the
	 * window centred on a position. Terrain: (cell & 0x0F) + 0x10. Density
	 * (the SEE SPICE DENSITY overlay, CD 542f / floppy sub_80B0): MAP2's
	 * spice-field ids through the table of build_spice_density_xlat (CD
	 * 57e5), a pixel drawn only inside its field (vga_draw_landscape).
	 */
	void drawZoomedWindow(Graphics::ManagedSurface &surface, const Common::Rect &window, uint16 longitude, int16 latitude,
			bool density);
	/** The globe's edge in one row of a zoomed window, as the DOS video drivers draw it. */
	static void drawGlobeRim(byte *row, int width, int latitude);
	/** Where a map position falls in a zoomed window centred on (longitude, latitude). */
	bool windowProject(const Common::Rect &window, uint16 longitude, int16 latitude, uint16 pointLongitude,
			int16 pointLatitude, int &x, int &y) const;
	/** The map position under a pixel of a zoomed window. */
	bool windowUnproject(const Common::Rect &window, uint16 longitude, int16 latitude, int x, int y,
			uint16 &pointLongitude, int16 &pointLatitude) const;
	/** The known places' markers (ICONES 0x3A-0x3E, +5 for a far sietch) in a zoomed window. */
	void drawWindowMarkers(Graphics::ManagedSurface &surface, const Common::Rect &window, uint16 longitude,
			int16 latitude, const Panel &panel) const;
	/** The known place whose marker is within 9 pixels of (x, y) in a zoomed window (floppy 5e6d), or -1. */
	int windowHit(const Common::Rect &window, uint16 longitude, int16 latitude, int x, int y) const;
	/** The nearest marker of the window below @p limit, |dx| + |dy| (@p sum) or the larger of the two. */
	int nearestMarker(const Common::Rect &window, uint16 longitude, int16 latitude, int x, int y, int limit,
			bool sum) const;
	/** The zoomed window's latitude clamp (+-(0x56 - height / 2)). */
	static int16 clampWindowLatitude(const Common::Rect &window, int16 latitude);
	/** Where a map position falls in the flat view (rows 0-151); false off the view. */
	bool projectPosition(uint16 longitude, int16 latitude, int &x, int &y) const;
	void scroll(int dx, int dy);
	/**
	 * The globe's arrows: @p deltaPhase rotation phases (the handlers at CD
	 * seg000:b9cc/b9d3 step 0x20, wrapped into 0..397) and @p deltaTilt rows
	 * (b9b9/b9c0 step 8, globe_increment_tilt clamps to +-98).
	 */
	void rotate(int deltaPhase, int deltaTilt);
	/** Place under a view position (0-151 rows), or -1. */
	int hitLocation(int x, int y) const;
	/**
	 * The place a click on the flat map means: on DOS the nearest within 20
	 * points (CS 5e6d), else the one whose icon is hit.
	 */
	int hitPlace(int x, int y) const;
	int nearestPlace(int x, int y, int &distance) const;
	/** A hired troop under the pointer, using the displayed icon bounds, or 0. */
	uint hitTroop(int x, int y) const;
	/** The troop whose icon carries the selection ring (0 = none). */
	void setFocusedTroop(uint id) {
		_focusedTroop = id;
		_ringFocusedTroop = 0; // the next draw spawns its ring afresh
		_ringFar = false;
	}
	/** The contacted troop is out of Paul's reach: the slow ring (floppy ds:193f, CD ds:1916). */
	void setRingFar(bool far) { _ringFar = far; }
	uint focusedTroop() const { return _focusedTroop; }
	/** The troop whose info popup is open (0 = none). */
	void setTroopInfo(uint id) { _troopInfoTroop = id; }
	uint troopInfo() const { return _troopInfoTroop; }
	const Common::Rect &troopInfoRect() const { return _troopInfoPopup; }
	/** The place box, empty when none is drawn. */
	const Common::Rect &placeRect() const { return _placePopup; }
	/** The density panel's box, empty when it is not shown. */
	Common::Rect densityRect() const {
		return _density ? Common::Rect(_densityX, _densityY, _densityX + 170, _densityY + 108) : Common::Rect();
	}
	/** The top row of a troop's figure as it was last drawn, or -1. */
	int troopIconTop(uint id) const {
		for (uint i = 0; i < _troopIcons.size(); ++i)
			if (_troopIcons[i].id == id)
				return _troopIcons[i].top;
		return -1;
	}
	/** Floppy CS:78ce: a 15-tick task; the ring steps on every one, the figures on every fourth. */
	bool tickTroopIcons(uint32 now);
	/**
	 * The figures and the ring alone, over the map of the last full draw; what
	 * was drawn over them since is the caller's to put back. Returns the
	 * rectangle of the figures before and after.
	 */
	Common::Rect redrawTroopIcons(Graphics::ManagedSurface &surface);
	bool hasTroopIcon(uint id) const;
	void select(int locationIndex) { _destination = locationIndex; }
	/** Pick a desert point (arm_pending_travel's desert case): destination -2, its position kept. */
	bool selectPoint(int x, int y);
	/** Pick a desert point by its map position (the cockpit's window). */
	void selectPosition(uint16 longitude, int16 latitude) {
		_pointLongitude = longitude;
		_pointLatitude = latitude;
		_destination = -2;
	}
	/** The centre of the zoomed windows (the flat view's middle row). */
	uint16 centreLongitude() const { return _longitude; }
	int16 centreLatitude() const { return (int16)CLIP<int>(_latitude + 18, -96, 96); }
	uint16 pointLongitude() const { return _pointLongitude; }
	int16 pointLatitude() const { return _pointLatitude; }

	/** SEE SPICE DENSITY: circles sized by each known sietch's density, and the box's title. */
	void setDensity(bool on) { _density = on; if (on) _densityMode = false; }
	/** Toggle the density panel between spice density and troop occupation. */
	void setDensityMode(bool on) { _densityMode = on; }
	bool densityMode() const { return _densityMode; }
	/** Track the density legend swatch under the pointer, or clear its label. */
	bool setDensityHover(int x, int y);
	/**
	 * A troop's route over the density popup (floppy sub_AD0A, drawn while a
	 * move order is picked): the troop's position, then each destination,
	 * joined by dotted lines of colour 0x0C. Empty: no route.
	 */
	void setRoute(const Common::Array<Common::Point> &points) { _route = points; }
	/**
	 * Where the density popup goes and whose marker it shows. From the map
	 * (sub_8087) it is at ds:11ce/11d0 with Paul's ornithopter; over a troop's
	 * popup (sub_A5E5) it is at (0x5c, 0x1e), or (0x5c, 0x0e) under a popup in
	 * the lower half, with the troop (sub_8F62) at @p troopAt (longitude,
	 * latitude) and its route.
	 */
	void setDensityForMap();
	void setDensityForTroop(int x, int y, const Common::Point &troopAt) {
		_densityX = x;
		_densityY = y;
		_densityTroop = true;
		_densityTroopAt = troopAt;
	}
	/** A tap on the density popup's window: the nearest place within 9 pixels, -1 none, -2 outside the window. */
	int densityHit(int x, int y) const;
	/**
	 * The DOS programs' "place under the pointer" in the density panel (floppy
	 * CS:69d0-69ef, CD 5c32-5c4f; ds:46fc), -1 with none: the nearest marker
	 * of the window, |dx| + |dy| below 9, on a touch screen below 20.
	 */
	int densityPlace(int x, int y) const;
	/** The density popup alone (sub_80B0), for screens that draw it over their own panels. */
	void drawDensityOverlay(Graphics::ManagedSurface &surface, const Panel &panel);
	/**
	 * The "DUNE MAP" title popup (map_show_rallied_troops_popup, seg000:5bb0)
	 * greets the map when it opens from the room. A click with either button
	 * dismisses it (seg000:5c76, 5ce4), and the idle handler takes it away
	 * 1000 timer ticks after the view opened (seg000:5c03).
	 */
	void setCaption(bool on) { _caption = on; }
	bool caption() const { return _caption; }
	/** 1000 ticks of the 200.3 Hz timer, in milliseconds. */
	static const uint32 kCaptionMillis = 4993;
	uint32 captionStart() const { return _captionStart; }
	bool density() const { return _density; }
	/**
	 * Write @p value over the first number of a string as the DOS programs do
	 * (floppy CS:dde7, CD e2db): three characters that end where that number
	 * ends, blanks for leading zeros, at most 999. Returns where it ends, or
	 * 0 when the string has no room for it.
	 */
	static uint patchNumber(Common::String &text, uint value);
	/**
	 * The flight (seg000:4f0c): the view follows Paul's position, drawn as
	 * ICONES 0x30 over the trail of past steps (0x2f) with the destination
	 * marked by 0x2e (seg000:49a0, 4a1a). @p active false clears it.
	 */
	void setFlight(bool active, uint16 longitude, int16 latitude, int destination);
	bool loadFlatMap() { return loadFlat(); }
	/** ONMAP.HSQ and the flat map: what a zoomed window needs outside the map screens. */
	bool loadWindowData() { return loadGlobe() && loadFlat(); }
	void addFlightTrail(uint16 longitude, int16 latitude);
	/**
	 * The flight's minimap (travel_minimap_redraw, seg000:49a0): the flat
	 * map around the position in a small framed window, drawn with whatever
	 * palette the flight view has installed (which is why it looks brown in
	 * the original), with the trail and the position.
	 */
	void drawMinimap(Graphics::ManagedSurface &surface, const Common::Rect &box, const Panel &panel);
	/**
	 * SEE RESULTS on the globe: the Harkonnen and Atreides panels of FRESK
	 * slide over the planet by @p pixels (0-100, swift-dune Fresk.swift
	 * renderHousesPanels); the scene writes the figures on them.
	 */
	void setResults(uint pixels) { setResults(pixels, pixels >= 100); }
	/**
	 * @p colours: the results flag (floppy ds:FEF2): the globe in the
	 * ownership colours. SEE RESULTS sets it once the panels are open,
	 * STANDARD VISION clears it once they are shut.
	 */
	void setResults(uint pixels, bool colours) { _results = MIN<uint>(pixels, 100); _resultsColours = colours; }
	uint results() const { return _results; }
	bool resultsColours() const { return _resultsColours; }

	/** Draw the view (rows 0-151) into @p surface and install the palette. */
	void draw(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank *sentences, uint rallied);
	/** The navigation arrows over the panel (dune-rust wasm_map/wasm_globe), drawn with @p panel's icons. */
	void drawPanelExtras(Graphics::ManagedSurface &surface, const Panel &panel) const;
	/** Navigation arrow under a panel position: 0 up, 1 right, 2 down, 3 left, 4 centre, -1 none. */
	int hitArrow(int x, int y) const;

private:
	void seedGlobe(uint16 longitude, int16 latitude);
	bool loadFlat();
	bool loadGlobe();
	bool farSietch(const Location &l) const;
	void drawIcons(Graphics::ManagedSurface &surface);
	void drawTroopIcons(Graphics::ManagedSurface &surface);
	/** A byte of the figures' script block, at the release's own address. */
	byte iconData(uint16 offset) const;
	/** The release's address of the block's byte the floppy has at @p floppyOffset. */
	uint16 iconAddress(uint16 floppyOffset) const;
	uint16 iconScript(uint id, const byte *record) const;
	bool placeOnScreen(const Location &l, int &x, int &y) const;
	/** The DOS flat map's point for a map position (floppy CS:7076); false outside its window. */
	bool pointOnScreen(uint16 longitude, int16 latitude, int &x, int &y) const;
	/** Paul's own sign on the DOS flat map (floppy CS:70b4). */
	void drawPaulSign(Graphics::ManagedSurface &surface, const Panel &panel);
	void drawFlight(Graphics::ManagedSurface &surface, const Panel &panel);
	void drawVegetation(Graphics::ManagedSurface &surface, const Panel &panel);
	void drawLocationPopup(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank *sentences, uint index);
	void drawPlacePanel(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank *sentences, uint index,
			uint kind, int mx, int my);
	void drawTroopInfoPopup(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank *sentences, uint troopId);
public:
	/** The DOS troop box, drawn after the panel. */
	void drawTroopBoxOverPanel(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank *sentences);

private:
	void drawDosTroopBox(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank &sentences, uint troopId);
public:
	/** Draw ONMAP sprite @p sprite at (x, y) (the equipment icons, ds:192f). */
	void drawOnmap(Graphics::ManagedSurface &surface, uint sprite, int x, int y) const;
	uint onmapWidth(uint sprite) const;
	/**
	 * One equipment kind (0 harvesters .. 6 bulbs) as a column of count
	 * pieces between top and bottom (floppy 6f73). Returns the step to the
	 * next column, 0 when nothing was drawn.
	 */
	int drawEquipmentColumn(Graphics::ManagedSurface &surface, uint kind, uint count, int x, int top, int bottom) const;
	/** ONMAP's palette (the map colours, for the flight's minimap). */
	void applyPalette() const;
private:
	void drawInfoBox(Graphics::ManagedSurface &surface, const Panel &panel, const SentenceBank *sentences, uint rallied);
	/** A word the map writes itself: on DOS the chosen language's COMMAND string, else the English. */
	Common::String word(const Panel &panel, const char *english) const;
	/** A word in the log, once: the checks read the words the map drew there. */
	void logWord(const Common::String &text) const;
	mutable Common::Array<Common::String> _loggedWords;

	OSystem *_system;
	Resource &_resources;
	StartupLog &_log;
	World &_world;
	Mode _mode;
	bool _selecting;
	int _destination;

	Common::Array<byte> _mapData, _tablatData, _spiceFields; ///< _spiceFields: MAP2.HSQ
	bool windowRow(int latitude, int &start, int &cells) const;
	void drawRoute(Graphics::ManagedSurface &surface, const Common::Rect &window, int16 centreLatitude);
	MapRenderer *_renderer;
	Sprite *_icons;   ///< ONMAP.HSQ
	Sprite *_fresk;   ///< FRESK.HSQ
	Sprite *_font;    ///< unused placeholder for the box text sheet
	int16 _latitude;
	uint16 _longitude;
	uint16 _rotation;
	int _tilt;
	bool _density;
	bool _densityMode = false;
	int _densityHover = -1;
	int _densityMarker = -1;
	const SentenceBank *_sentences = nullptr;
	Common::Array<Common::Point> _route; ///< (longitude, latitude) pairs, see setRoute
	int _densityX = 75, _densityY = 15;  ///< the popup's place (floppy ds:426c/426e)
	bool _densityTroop = false;
	Common::Point _densityTroopAt;
	bool _caption = true;
	uint32 _captionStart = 0;
	uint16 _pointLongitude = 0;
	int16 _pointLatitude = 0;
	bool _paulInDesert = false;
	uint16 _paulLongitude = 0;
	int16 _paulLatitude = 0;
	bool _flying;
	uint16 _flightLongitude;
	int16 _flightLatitude;
	int _flightDestination;
	uint16 _minimapLongitude = 0; ///< the flight minimap's centre (travel_minimap_setup)
	int16 _minimapLatitude = 0;
	Common::Array<uint32> _trail; ///< (longitude << 16) | (uint16)latitude
	uint _results;
	bool _resultsColours = false;
	uint32 _creepStart = 0;
	struct TroopIcon {
		uint id = 0;
		uint16 script = 0, cursor = 0, sprite = 0;
		int left = 0, top = 0, anchorLeft = 0, anchorTop = 0;
		int pointX = 0, pointY = 0; ///< the troop's position point it was spawned at
		uint16 width = 0, height = 0;
		bool animated = false;
	};
	/** A record for script @p script centred on (x, y), at its first step; false if it cannot be drawn. */
	bool spawnIcon(TroopIcon &icon, uint id, uint16 script, int x, int y);
	/** Start a moving script at a random step (floppy CS:c4b3). */
	void animateIcon(TroopIcon &icon);
	Common::Array<TroopIcon> _troopIcons;
	uint32 _troopIconsAt = 0;
	Graphics::ManagedSurface _iconBase; ///< the flat map without its figures
	byte _troopIconPhase = 0;
	uint16 _iconSeed = 1; ///< local animation phases, independent of gameplay RNG
	Common::Rect _placePopup;
	Common::Rect _troopInfoPopup;
	uint _focusedTroop = 0;
	uint _ringFocusedTroop = 0;
	bool _ringFar = false;
	uint _troopInfoTroop = 0;
	byte _index[320 * 152];
};

} // namespace Dune

#endif // ENGINES_DUNE_MAP_H
