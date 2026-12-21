// Expose the linked engine's floppy restock routine to the native comparator.
#define FORBIDDEN_SYMBOL_ALLOW_ALL
#include <cstdio>
#include "common/array.h"
#include "common/str.h"
#include "common/config-manager.h"
#include "dune/debug.h"
#include "dune/resource.h"
#define private public
#include "dune/world.h"
#undef private

namespace Dune {
StartupLog::StartupLog() : _file(nullptr) {}
StartupLog::~StartupLog() {}
void StartupLog::line(const Common::String &) {}
}

int main() {
	ConfMan.setInt("dune_rng_seed", 1, Common::ConfigManager::kTransientDomain);
	Dune::GameState state;
	Dune::Resource resource(false);
	Dune::StartupLog log;
	Dune::World world(state, resource, log);
	if (std::fread(state.vars, 1, Dune::GameState::kSize, stdin) != Dune::GameState::kSize)
		return 2;
	unsigned char seed[2];
	if (std::fread(seed, 1, 2, stdin) != 2)
		return 2;
	world._rngA = seed[0] | (seed[1] << 8);
	world.smugglerRestock();
	seed[0] = world._rngA & 255;
	seed[1] = world._rngA >> 8;
	return std::fwrite(state.vars, 1, Dune::GameState::kSize, stdout) != Dune::GameState::kSize ||
	       std::fwrite(seed, 1, 2, stdout) != 2;
}
