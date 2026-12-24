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

#ifndef ENGINES_DUNE_MOUTH_H
#define ENGINES_DUNE_MOUTH_H

#include "common/array.h"
#include "common/rect.h"

#include "dune/sprite.h"

namespace Graphics {
struct Surface;
}

namespace Dune {

/*
 * The DOS CD's face while a line is spoken (FINDINGS "The CD's mouths"). The
 * original draws over what is on the screen: an idle movement only where the
 * sprites changed (99be, 9bb1, 9c2d) and the mouth's frame on top (9de3).
 * VoiceFace holds that picture, apart from the view behind it.
 */
class VoiceFace {
public:
	void clear();
	/** A whole picture of @p sheet is held. */
	bool holds(const Sprite *sheet) const { return _sheet && _sheet == sheet; }
	/** The first picture of a face (ds:4540 empty): the whole frame @p frame of set @p set. */
	void compose(Sprite &sheet, uint set, uint frame);
	/**
	 * The next idle picture: the rectangle round the sprites that differ from
	 * the last one is drawn again, above row @p bottom only (9c79). False, and
	 * nothing is changed, when that leaves nothing to draw; else @p dirty is
	 * the rectangle drawn.
	 */
	bool redraw(Sprite &sheet, uint set, uint frame, int bottom, Common::Rect &dirty);
	/**
	 * A mouth picture: frame @p frame of the sheet's last animation set over
	 * what is held, inside @p clip. False when the set has no such frame.
	 */
	bool mouth(Sprite &sheet, uint frame, const Common::Rect &clip);
	/** The held picture over @p view, its (x, y) at the view's corner. */
	void draw(Graphics::Surface &view, int x = 0, int y = 0) const;

private:
	enum { kWidth = 320, kHeight = 200 };
	void paint(const Sprite &sheet, const Common::Array<Sprite::Part> &parts, Common::Rect clip);

	const Sprite *_sheet = nullptr; ///< of the picture composed
	Common::Array<Sprite::Part> _parts; ///< the last frame drawn (ds:4540)
	Common::Array<byte> _pixels, _drawn;
};

} // namespace Dune

#endif // ENGINES_DUNE_MOUTH_H
