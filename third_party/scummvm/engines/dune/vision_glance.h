/* ScummVM - Graphic Adventure Engine
 *
 * This file is part of the Dune engine.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#ifndef DUNE_VISION_GLANCE_H
#define DUNE_VISION_GLANCE_H

#include <cstdint>

namespace Dune {

// The offsets a mosaic block samples, pass after pass: the driver's tables for
// 2x2, 4x4 and 8x8 blocks (floppy CS:2e57, 2e77, 2eaf; CD 2fb7, 2fd7, 300f,
// the same values), each a pixel's y * 320 + x inside its block.
inline const unsigned *vgaMosaicOffsets(unsigned blockSize, unsigned &count) {
	static const unsigned fine[] = { 0, 0x141, 1, 0x140 };
	static const unsigned medium[] = { 0x141, 0x3c0, 0x283, 2, 0x140, 0x3c2, 0, 0x281,
		3, 0x3c1, 0x142, 0x3c3, 0x282, 1, 0x143, 0x280 };
	static const unsigned coarse[] = { 0x3c3, 0x640, 0x505, 0x284, 0x3c0, 0x644, 0x280, 0x503,
		0x285, 0x643, 0x3c4, 0x645, 0x504, 0x283, 0x3c5, 0x502 };
	count = blockSize == 2 ? 4 : 16;
	return blockSize == 2 ? fine : blockSize == 4 ? medium : coarse;
}

// One raster-ordered part of the VGA driver's mosaic stamp. Source and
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
