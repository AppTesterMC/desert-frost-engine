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

#include "common/system.h"

#include "dune/debug.h"
#include "dune/intro.h"
#include "dune/resource.h"
#include "dune/scene.h"
#include "dune/sprite.h"
#include "dune/vision_glance.h"

namespace Dune {

namespace {

void copyView(const Graphics::Surface &source, Graphics::Surface &dest) {
	for (int y = 0; y < 152; ++y)
		memcpy(dest.getBasePtr(0, y), source.getBasePtr(0, y), 320);
}

// VGA transition 8 copies 150 pairs of scattered pixels per 200 Hz PIT tick.
template <class Present>
void scatterTo(Graphics::Surface &view, const Graphics::Surface &target, Present present) {
	uint16 pos = 1;
	uint count = 0;
	do {
		const int other = pos + 0x7fff;
		*(byte *)view.getBasePtr(pos % 320, pos / 320) = *(const byte *)target.getBasePtr(pos % 320, pos / 320);
		if (other < 320 * 152)
			*(byte *)view.getBasePtr(other % 320, other / 320) = *(const byte *)target.getBasePtr(other % 320, other / 320);
		pos = (pos >> 1) ^ ((pos & 1) ? 0x4400 : 0);
		if (++count % 150 == 0 && !present(5))
			return;
	} while (pos != 1);
	*(byte *)view.getPixels() = *(const byte *)target.getPixels();
}

// VGA transition 6 spends 0x24 PIT ticks at each level, sampling pixels
// from the old picture as the blocks grow and the new picture as they shrink.
template <class Present>
void mosaicTo(Graphics::Surface &view, const Graphics::Surface &old, const Graphics::Surface &target, Present present) {
	static const uint sizes[] = {2, 4, 8, 8, 4, 2};
	assert(view.pitch == 320 && old.pitch == 320 && target.pitch == 320);
	for (uint pass = 0; pass < ARRAYSIZE(sizes); ++pass) {
		const uint size = sizes[pass];
		const Graphics::Surface &src = pass < 3 ? old : target;
		for (uint tick = 0; tick < 36; ++tick) {
			unsigned count;
			const unsigned *offsets = vgaMosaicOffsets(size, count);
			floppyVisionMosaicStamp((byte *)view.getPixels(), (const byte *)src.getPixels(), size,
					offsets[tick % count], (320 / size) * (152 / size));
			if (!present(5))
				return;
		}
	}
	copyView(target, view);
}

} // namespace

void GameScreen::playShipmentJourney() {
	Common::Array<byte> starData, receiverData, voc;
	const Common::Array<byte> &flight = _world.shipmentFlight();
	if (flight.empty() || !_resources.load("STARS.HSQ", starData) || !_resources.load("COMM.HSQ", receiverData)) {
		drawRoom();
		return;
	}
	Sprite stars(_system, starData), receiver(_system, receiverData);
	// The CD's three effects are the floppy's samples under other names
	// (table ds:31ff, floppy ds:3141): 1 the ship, 9 the console, 0x0a the
	// projection.
	const bool cd = !_world.floppy();
	const char *const shipSound = cd ? "SN1.HSQ" : "SD1.HSQ";
	const char *const consoleSound = cd ? "SN9.VOC" : "SD9.HSQ";
	const char *const projectionSound = cd ? "SNA.HSQ" : "SDA.HSQ";
	auto sound = [&](const char *name, uint releaseMillis) {
		if (_resources.load(name, voc)) {
			_log.line(Common::String::format("Shipment: sound %s", name));
			if (releaseMillis)
				_shipmentSound.playLoopedVOC(voc, releaseMillis);
			else
				_shipmentSound.playVOC(voc);
		}
	};

	// Floppy 28e9, CD 25d7. The command panel already lists Duncan, but the ship is
	// projected on the unoccupied room before he stands up to give his report.
	drawRoom(-1, -1, false);
	Graphics::Surface view = _surface.surfacePtr()->getSubArea(Common::Rect(0, 0, 320, 152));
	const Graphics::PixelFormat clut8 = Graphics::PixelFormat::createFormatCLUT8();
	Graphics::ManagedSurface room(320, 152, clut8), projection(320, 152, clut8), sky(320, 152, clut8);
	auto drawPan = [&](Graphics::Surface &target, uint pan) {
		drawFloppyStars(stars, target, pan);
		_panel.drawHeadAbovePanel(target);
	};
	uint32 deadline = _system->getMillis();
	auto present = [&](uint millis, bool interruptible = false) {
		if (_quitRequested)
			return false;
		_system->copyRectToScreen(view.getPixels(), view.pitch, 0, 0, 320, 152);
		_system->updateScreen();
		const uint32 start = deadline;
		deadline += millis;
		const int32 remaining = deadline - _system->getMillis();
		if (waitPumping(remaining > 0 ? (uint32)remaining : 0, interruptible))
			deadline = _system->getMillis();
		recordFrame(_system, deadline - start);
		return !_quitRequested;
	};
	auto signal = [&](uint glow, uint frame) {
		rollCommSignalRows();
		drawCommReceiver(receiver, glow, frame & 3);
		return present(45);
	};
	// The receiver: twenty frames of the incoming signal and thirteen of the
	// connection. The floppy sounds the console at both (2b30, 2aa9); the CD
	// is silent here (2806, 2795).
	_log.line("Shipment: receiver, 20 frames");
	if (!cd)
		sound(consoleSound, 0);
	for (uint frame = 0; frame < 20; ++frame)
		if (!signal(2, frame))
			return;
	dumpScreen(_system, "shipment-receiver");
	_log.line("Shipment: receiver, 13 frames");
	if (!cd)
		sound(consoleSound, 0);
	for (uint frame = 0; frame < 13; ++frame) {
		const uint pulse = frame & 7;
		if (!signal(2 + MIN<uint>(pulse, 8 - pulse), frame))
			return;
	}

	// On the original 12 MIPS floppy machine, 28ef..2900 takes 44 ms to
	// capture the room, open STARS and install its palette.
	if (!present(44))
		return;
	copyView(view, *room.surfacePtr());
	copyView(view, *projection.surfacePtr());
	stars.setPalette();
	stars.drawFrame(0x1b, projection.surfacePtr(), 140, 39);
	_log.line("Shipment: the projection");
	sound(projectionSound, 6000);
	scatterTo(view, *projection.surfacePtr(), present);
	dumpScreen(_system, "shipment-projection");
	if (!present(505, true))
		return;
	drawPan(*sky.surfacePtr(), 24);
	mosaicTo(view, *projection.surfacePtr(), *sky.surfacePtr(), present);
	for (int pan = 23; pan >= 0; --pan) {
		drawPan(view, pan);
		if (!present(60))
			return;
	}
	copyView(view, *sky.surfacePtr());
	if (!present(1000, true))
		return;
	dumpScreen(_system, "shipment-stars");
	// The CD speaks PZ027I.VOC here and waits for it (2619, 2633); the
	// engine plays no voices yet.
	// Loading SD1 and entering its first pose took 11 ms at 12 MIPS.
	if (!present(11))
		return;
	// Floppy 2950 releases the engine loop after the nineteenth 60 ms pose.
	sound(shipSound, 19 * 60);
	_log.line(Common::String::format("Shipment: departure, %u poses", flight.size() / 6));
	for (uint i = 0; i + 6 <= flight.size(); i += 6) {
		const byte *pose = flight.data() + i;
		copyView(*sky.surfacePtr(), view);
		stars.drawFrame(READ_LE_UINT16(pose), &view, READ_LE_INT16(pose + 2), READ_LE_INT16(pose + 4));
		if (!present(60))
			return;
		if (i == 28 * 6)
			dumpScreen(_system, "shipment-departure");
	}
	for (int pan = 1; pan <= 25; ++pan) {
		drawPan(view, pan);
		if (!present(60))
			return;
	}
	// 297a..2990 and 2993..29a3 compose the two return targets from
	// the room and reload the projection. The VGA keeps the last image
	// visible during both passes.
	if (!present(83))
		return;
	copyView(view, *sky.surfacePtr());
	_log.line("Shipment: the way back");
	sound(projectionSound, 6000);
	mosaicTo(view, *sky.surfacePtr(), *projection.surfacePtr(), present);
	if (!present(75))
		return;
	scatterTo(view, *room.surfacePtr(), present);
	sound(consoleSound, 0);
	for (int i = 4; i >= 0; --i) {
		if (!signal(2 + i, i))
			return;
		if (i == 2)
			dumpScreen(_system, "shipment-folding");
	}
	_log.line("Shipment: the receiver folded");
	drawRoom();
}

} // namespace Dune
