// Test adapter: exercise the linked World implementation for every RNG seed.
#define FORBIDDEN_SYMBOL_ALLOW_ALL
#include <cstdio>
#include <cstring>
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
int main(int argc, char **argv) {
    if (argc > 2 || (argc == 2 && std::strcmp(argv[1], "amiga") && std::strcmp(argv[1], "segacd")))
        return 2;
    ConfMan.setInt("dune_rng_seed", 1, Common::ConfigManager::kTransientDomain);
    Dune::GameState state;
    Dune::Resource resource(false);
    Dune::StartupLog log;
    Dune::World world(state, resource, log);
    Common::Array<byte> segaProgram;
    if (argc == 2 && !std::strcmp(argv[1], "amiga")) world._amiga = true;
    if (argc == 2 && !std::strcmp(argv[1], "segacd")) world._segaCdProgram = &segaProgram;
    for (unsigned seed = 0; seed <= 0xffff; ++seed) {
        world._rngB = seed;
        state.setW(Dune::GameState::kRandomBits, seed);
        unsigned value = world.randMasked(0x3f);
        std::printf("%04x %04x %04x\n", value, world._rngB, state.w(Dune::GameState::kRandomBits));
    }
}
