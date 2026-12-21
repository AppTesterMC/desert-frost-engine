// Feed two 320x200 indexed frames on stdin; emit every native fold step.
#include <array>
#include <cstdio>

#include "dune/panel_transition.h"

int main() {
	std::array<uint8_t, 320 * 200> oldPanel{}, newPanel{}, screen{};
	if (fread(oldPanel.data(), 1, oldPanel.size(), stdin) != oldPanel.size() ||
			fread(newPanel.data(), 1, newPanel.size(), stdin) != newPanel.size())
		return 1;
	screen = oldPanel;
	for (unsigned frame = 17; frame; --frame) {
		Dune::floppyPanelFoldFrame(screen.data(), oldPanel.data(), newPanel.data(), frame);
		if (fwrite(screen.data(), 1, screen.size(), stdout) != screen.size())
			return 2;
	}
	Dune::finishFloppyPanelFold(screen.data(), newPanel.data());
	return fwrite(screen.data(), 1, screen.size(), stdout) == screen.size() ? 0 : 2;
}
