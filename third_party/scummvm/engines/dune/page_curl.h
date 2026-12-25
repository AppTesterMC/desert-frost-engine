/* ScummVM - Graphic Adventure Engine
 *
 * This file is part of the Dune engine.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#ifndef DUNE_PAGE_CURL_H
#define DUNE_PAGE_CURL_H

#include <cstdint>
#include <cstring>

namespace Dune {

// The DOS VGA drivers' page curl, effect 0x0e (floppy DUNEVGA file
// 2871-2a66, CD DNVGA 29d1, the same code): the 152-row view peels over along
// a diagonal, showing its back, and uncovers the next page; going back, the
// previous page rolls in the other way. Views are packed 320x152 indexed.
enum { kPageCurlSteps = 58 };

/** The fold line's place at step 0..57: 144 down to -312 forward, up again back. */
inline int pageCurlPosition(unsigned step, bool forward) {
	return forward ? 144 - 8 * (int)step : -312 + 8 * (int)step;
}

/**
 * The page the flap shows the back of: the old page going forward, the new one
 * going back, with 8 rows at the bottom moved 54 pixels (2885-289a, processed
 * from the right so the first columns take the value twice moved).
 */
inline void pageCurlBack(uint8_t *turned, const uint8_t *page) {
	std::memcpy(turned, page, 320 * 152);
	for (int y = 144; y < 152; ++y)
		for (int x = 193; x >= 126; --x)
			turned[y * 320 + x] = turned[y * 320 + x + 54];
}

/** One step: the strip the flap has left takes the new page, then the flap is drawn. */
inline void pageCurlStep(uint8_t *screen, const uint8_t *turned, const uint8_t *newView, int s, bool forward) {
	const int c = 319 + s;
	for (int y = 0; y < 152; ++y) {
		for (int x = 0; x < 320; ++x) {
			bool uncovered;
			if (forward)
				uncovered = x + y >= c + 1 && x + y <= c + 8;
			else
				uncovered = (s > 0 && y >= s - 8 && y < s && x >= 160 + s) ||
						(s >= -160 && x >= 160 + s && x <= 167 + s && y >= (s > 0 ? s : 0));
			if (uncovered)
				screen[y * 320 + x] = newView[y * 320 + x];
		}
	}
	const int left = 168 + s > 0 ? 168 + s : 0;
	for (int y = s > 0 ? s : 0; y < 152; ++y) {
		for (int x = left; x < 320 && x + y <= c; ++x) {
			// Reflected across the fold; the page's two back colours are lighter.
			uint8_t value = turned[(c - x) * 320 + (c - y)];
			if (value == 0x60 || value == 0x61)
				value += 2;
			screen[y * 320 + x] = value;
		}
	}
}

} // namespace Dune

#endif
