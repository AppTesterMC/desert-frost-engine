/* ScummVM - Graphic Adventure Engine
 *
 * This file is part of the Dune engine.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#ifndef DUNE_VISION_GLANCE_H
#define DUNE_VISION_GLANCE_H

#include <cstdint>

namespace Dune {

// One raster-ordered part of the floppy VGA driver's mosaic stamp. Source and
// destination are separate packed 320x152 indexed-colour views. The sample
// offset names a pixel within a 2x2, 4x4 or 8x8 block, and blocks is the number of
// whole blocks written from the top left. partialPixels optionally writes
// the row-major prefix of the following block; the remainder stays as it was.
// DUNE386 runtime CS:2ece-2f79; the original's in-progress stamp can be
// visible while it overwrites the preceding one.
inline void floppyVisionMosaicStamp(uint8_t *destination, const uint8_t *source,
		unsigned blockSize, unsigned sampleOffset, unsigned blocks, unsigned partialPixels = 0) {
	if ((blockSize != 2 && blockSize != 4 && blockSize != 8) || sampleOffset / 320 >= blockSize ||
			sampleOffset % 320 >= blockSize)
		return;
	const unsigned columns = 320 / blockSize, rows = 152 / blockSize;
	const unsigned total = columns * rows;
	if (blocks > total)
		blocks = total;
	for (unsigned n = 0; n < blocks; ++n) {
		const unsigned x = (n % columns) * blockSize;
		const unsigned y = (n / columns) * blockSize;
		const unsigned base = y * 320 + x;
		const uint8_t color = source[base + sampleOffset];
		for (unsigned dy = 0; dy < blockSize; ++dy)
			for (unsigned dx = 0; dx < blockSize; ++dx)
				destination[base + dy * 320 + dx] = color;
	}
	if (blocks < total && partialPixels) {
		const unsigned x = (blocks % columns) * blockSize;
		const unsigned y = (blocks / columns) * blockSize;
		const unsigned base = y * 320 + x;
		const uint8_t color = source[base + sampleOffset];
		if (partialPixels > blockSize * blockSize)
			partialPixels = blockSize * blockSize;
		for (unsigned n = 0; n < partialPixels; ++n)
			destination[base + (n / blockSize) * 320 + n % blockSize] = color;
	}
}

} // namespace Dune

#endif
