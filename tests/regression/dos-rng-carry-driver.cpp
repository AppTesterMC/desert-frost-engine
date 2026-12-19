// Exercise the linked engine's two runtime RNGs for every possible seed.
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
    if (argc != 3 || (std::strcmp(argv[1], "masked") && std::strcmp(argv[1], "raw")) ||
        (std::strcmp(argv[2], "dos") && std::strcmp(argv[2], "amiga") && std::strcmp(argv[2], "segacd")))
        return 2;
    ConfMan.setInt("dune_rng_seed", 1, Common::ConfigManager::kTransientDomain);
    Dune::GameState state;
    Dune::Resource resource(false);
    Dune::StartupLog log;
    Dune::World world(state, resource, log);
    Common::Array<byte> segaProgram;
    if (!std::strcmp(argv[2], "amiga")) world._amiga = true;
    if (!std::strcmp(argv[2], "segacd")) world._segaCdProgram = &segaProgram;
    const bool masked = !std::strcmp(argv[1], "masked");
    for (unsigned seed = 0; seed <= 0xffff; ++seed) {
        world._rngA = world._rngB = seed;
        unsigned value = masked ? world.lcgRandMasked(0xffff) : world.lcgRand();
        std::printf("%04x %04x\n", value, masked ? world._rngB : world._rngA);
    }
}
