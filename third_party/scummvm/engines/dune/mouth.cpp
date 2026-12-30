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

#include "common/util.h"

#include "graphics/managed_surface.h"
#include "graphics/surface.h"

#include "dune/mouth.h"

namespace Dune {

void VoiceFace::clear() {
	_sheet = nullptr;
	_parts.clear();
	_pixels.clear();
	_drawn.clear();
}

void VoiceFace::paint(const Sprite &sheet, const Common::Array<Sprite::Part> &parts, Common::Rect clip) {
	clip.clip(Common::Rect(kWidth, kHeight));
	if (clip.isEmpty() || parts.empty())
		return;
	if (_pixels.empty()) {
		_pixels.resize(kWidth * kHeight);
		_drawn.resize(kWidth * kHeight);
	}
	// Drawn twice over two different fills: what agrees is the sprites' own.
	Graphics::ManagedSurface on[2];
	for (uint n = 0; n < 2; ++n) {
		on[n].create(clip.width(), clip.height(), Graphics::PixelFormat::createFormatCLUT8());
		on[n].fillRect(Common::Rect(clip.width(), clip.height()), n ? 0xff : 0);
		for (uint i = 0; i < parts.size(); ++i)
			sheet.drawFrame(parts[i].frame, on[n].surfacePtr(), parts[i].x - clip.left, parts[i].y - clip.top);
	}
	for (int y = 0; y < clip.height(); ++y) {
		const byte *a = (const byte *)on[0].getBasePtr(0, y), *b = (const byte *)on[1].getBasePtr(0, y);
		const uint at = (clip.top + y) * kWidth + clip.left;
		for (int x = 0; x < clip.width(); ++x) {
			if (a[x] == b[x]) {
				_pixels[at + x] = a[x];
				_drawn[at + x] = 1;
			}
		}
	}
}

void VoiceFace::compose(Sprite &sheet, uint set, uint frame) {
	clear();
	_sheet = &sheet;
	if (!sheet.animationParts(set, frame, _parts))
		sheet.animationParts(0, 0, _parts); // as drawPortrait falls back
	paint(sheet, _parts, Common::Rect(kWidth, kHeight));
}

bool VoiceFace::redraw(Sprite &sheet, uint set, uint frame, int bottom, Common::Rect &dirty) {
	Common::Array<Sprite::Part> next;
	if (!sheet.animationParts(set, frame, next))
		return false;
	// 9c2d-9d15: the sprites of one picture that the other has not.
	Common::Rect changed;
	bool any = false;
	const auto add = [&](const Common::Array<Sprite::Part> &from, const Common::Array<Sprite::Part> &without) {
		for (uint i = 0; i < from.size(); ++i) {
			bool found = false;
			for (uint k = 0; k < without.size() && !found; ++k)
				found = from[i] == without[k];
			uint16 width = 0, height = 0;
			if (found || !sheet.frameSize(from[i].frame, width, height))
				continue;
			const Common::Rect r(from[i].x, from[i].y, from[i].x + width, from[i].y + height);
			if (!any)
				changed = r;
			else
				changed.extend(r);
			any = true;
		}
	};
	add(_parts, next);
	add(next, _parts);
	if (!any)
		return false;
	changed.bottom = MIN<int>(changed.bottom, MIN<int>(bottom, 0x98)); // 9bda, 9c94
	// All of it lies from the mouth's row down (most of Duncan's movements):
	// nothing is drawn, and Rect::clip() stops on an upside-down rectangle.
	if (changed.bottom <= changed.top)
		return false;
	changed.clip(Common::Rect(kWidth, kHeight));
	if (changed.isEmpty())
		return false;
	// The view is restored there, then the whole new picture drawn inside it.
	for (int y = changed.top; y < changed.bottom && !_drawn.empty(); ++y)
		memset(_drawn.data() + y * kWidth + changed.left, 0, changed.width());
	paint(sheet, next, changed);
	_parts = next;
	dirty = changed;
	return true;
}

bool VoiceFace::mouth(Sprite &sheet, uint frame, const Common::Rect &clip) {
	Common::Array<Sprite::Part> parts;
	const uint sets = sheet.animationCount();
	// Past its set the original reads beyond the sheet: nothing is drawn here.
	if (!sets || !sheet.animationParts(sets - 1, frame, parts))
		return false;
	paint(sheet, parts, clip);
	return true;
}

void VoiceFace::draw(Graphics::Surface &view, int x, int y) const {
	if (_drawn.empty())
		return;
	for (int row = MAX(0, y); row < MIN<int>(kHeight, y + view.h); ++row) {
		byte *to = (byte *)view.getBasePtr(0, row - y);
		for (int col = MAX(0, x); col < MIN<int>(kWidth, x + view.w); ++col)
			if (_drawn[row * kWidth + col])
				to[col - x] = _pixels[row * kWidth + col];
	}
}

} // namespace Dune
