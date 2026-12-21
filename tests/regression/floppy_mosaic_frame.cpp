// Render one complete and one partial stamp over a 320x152 indexed view.
#include <array>
#include <cstdio>
#include <cstdlib>

#include "dune/vision_glance.h"

int main(int argc, char **argv) {
	if (argc != 5 && argc != 6)
		return 1;
	const unsigned size = (unsigned)strtoul(argv[1], nullptr, 10);
	const unsigned previous = (unsigned)strtoul(argv[2], nullptr, 10);
	const unsigned current = (unsigned)strtoul(argv[3], nullptr, 10);
	const unsigned blocks = (unsigned)strtoul(argv[4], nullptr, 10);
	const unsigned partialPixels = argc == 6 ? (unsigned)strtoul(argv[5], nullptr, 10) : 0;
	std::array<uint8_t, 320 * 152> source{}, output{};
	if (fread(source.data(), 1, source.size(), stdin) != source.size())
		return 2;
	Dune::floppyVisionMosaicStamp(output.data(), source.data(), size, previous, source.size());
	Dune::floppyVisionMosaicStamp(output.data(), source.data(), size, current, blocks, partialPixels);
	return fwrite(output.data(), 1, output.size(), stdout) == output.size() ? 0 : 3;
}
