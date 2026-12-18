// Test adapter: exercise the linked shipment demand calculation.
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
    unsigned seed, count, fulfilment;
    while (std::scanf("%u %u %u", &seed, &count, &fulfilment) == 3) {
        world._rngB = seed;
        state.setW(Dune::GameState::kRandomBits, 0x1234);
        state.setB(0xc3, count);
        state.setB(0xbe, fulfilment);
        state.setB(0xbf, 0x80);
        uint16 sighting = 0;
        world.rollDemand(sighting);
        std::printf("%u %u %u %u\n", state.w(0xbc), state.b(0xc3), world._rngB,
                    state.w(Dune::GameState::kRandomBits));
    }
}
