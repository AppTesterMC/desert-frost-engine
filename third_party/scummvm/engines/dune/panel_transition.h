/* ScummVM - Graphic Adventure Engine
 *
 * This file is part of the Dune engine.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#ifndef DUNE_PANEL_TRANSITION_H
#define DUNE_PANEL_TRANSITION_H

#include <cstdint>
#include <cstring>

namespace Dune {

// Render one step of the floppy VGA driver's blocking panel fold (effect
// 0x14, DUNE386 runtime CS:30b3-3211). The three buffers are packed 320x200
// indexed-colour frames. Screen retains the preceding step; oldPanel and
// newPanel must not alias it. frame goes from 17 down to 1.
inline void floppyPanelFoldFrame(uint8_t *screen, const uint8_t *oldPanel,
		const uint8_t *newPanel, unsigned frame) {
	static const uint8_t kSteps[18][2] = {
		{0, 0}, {17, 1}, {7, 1}, {4, 1}, {2, 1}, {3, 2}, {4, 5}, {1, 2}, {1, 5},
		{0, 0}, {1, 5}, {1, 2}, {4, 5}, {3, 2}, {2, 1}, {4, 1}, {7, 1}, {17, 1}
	};
	if (frame < 1 || frame > 17)
		return;
	if (frame == 9) {
		for (int y = 159; y < 199; ++y) {
			uint8_t *row = screen + y * 320 + 92;
			for (int x = 0; x < 136; ++x)
				row[x] = y < 175 || y >= 183 ? 0xfe : ((x + y - 175) & 1 ? 0xf2 : 0x08);
		}
		return;
	}

	const uint8_t *src = frame > 9 ? oldPanel : newPanel;
	int sourceDown = 179 * 320 + 92, destDown = sourceDown;
	int destUp = destDown - 320, sourceUp = destUp;
	std::memcpy(screen + destDown, src + sourceDown, 136);
	destDown += 320;
	sourceDown = destDown;
	int remaining = 20;
	int copy = kSteps[frame][0], skip = kSteps[frame][1];
	while (--remaining >= 0) {
		std::memcpy(screen + destDown, src + sourceDown, 136);
		std::memcpy(screen + destUp, src + sourceUp, 136);
		sourceDown += 136;
		destDown += 136;
		sourceUp += 136;
		destUp += 136;
		if (--copy == 0) {
			remaining -= skip;
			if (remaining <= 0) {
				destDown -= 456;
				destUp += 184;
				break;
			}
			sourceDown -= 320 * skip;
			sourceUp += 320 * skip;
			copy = kSteps[frame][0];
		}
		sourceDown -= 456;
		destDown -= 456;
		sourceUp += 184;
		destUp += 184;
	}

	unsigned count = frame < 9 ? frame : 18 - frame;
	uint16_t a = frame < 9 ? 0xf208 : 0xfefe;
	uint16_t b = frame < 9 ? 0xfefe : 0xf208;
	const auto fill = [screen](int at, uint16_t color) {
		for (int x = 0; x < 136; ++x)
			screen[at + x] = x & 1 ? color >> 8 : color & 0xff;
	};
	while (count--) {
		uint16_t tmp = a; a = b; b = tmp;
		fill(destUp, a); destUp += 136;
		tmp = a; a = b; b = tmp;
		fill(destDown, a); destDown += 136;
		a = (a >> 8) | (a << 8);
		b = (b >> 8) | (b << 8);
		destDown -= 456;
		destUp += 184;
	}
	do {
		fill(destUp, 0xfefe); destUp += 136;
		fill(destDown, 0xfefe); destDown += 136;
		destDown -= 456;
		destUp += 184;
	} while (destDown >= 0xc6c0);
}

inline void finishFloppyPanelFold(uint8_t *screen, const uint8_t *newPanel) {
	for (int y = 159; y < 200; ++y)
		std::memcpy(screen + y * 320 + 92, newPanel + y * 320 + 92, 136);
}

} // namespace Dune

#endif
