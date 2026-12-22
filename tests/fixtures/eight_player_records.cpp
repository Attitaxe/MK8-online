#include "mk8dx8p.cpp"
#include <cassert>

namespace mk8_8p {
bool logging() { return false; }
void log_line(const char*) {}
}

// Supply the menu configuration and observe the arguments passed to the original race setup.
static int32_t config[0x1fa4 / 4 + 1];
static unsigned locals;
extern "C" uint64_t mk8_8p_call(uint64_t addr, const uint64_t x[8], int nx, const uint64_t*, int, uint64_t*, int original) {
    if (original) {
        assert(addr == mk8dx::Base() + 0x869180 && nx == 4 && x[2] == 1 && x[3] == 0);
        locals = x[1];
        return 0;
    }
    assert(addr == mk8dx::Base() + 0x8bf0b0 && nx == 1 && *reinterpret_cast<int*>(x[0]) == 3);
    static uint8_t* menu[0x30 / 8 + 1];
    menu[0x30 / 8] = reinterpret_cast<uint8_t*>(config);
    return reinterpret_cast<uintptr_t>(menu);
}

int main() {
    RaceCfgSetupHook::s_addr = mk8dx::Base() + 0x869180;
    for (unsigned seats = 0; seats <= 9; ++seats) {
        config[0x1fa4 / 4] = seats;
        mk8_8p::Cpu cpu{};
        cpu.x[1] = 4;
        cpu.x[2] = 1;
        cpu.x[30] = mk8dx::Base() + 0x4fa264;
        RaceCfgSetupHook::Thunk(&cpu);
        assert(locals == (seats >= 5 && seats <= 8 ? seats : 4));
        cpu.x[30] = mk8dx::Base() + 0x4d99c0; // Explicitly selecting four players still wins.
        RaceCfgSetupHook::Thunk(&cpu);
        assert(locals == 4);

        cpu.x[8] = seats;
        cpu.x[19] = 0x1234;
        RaceRecordCountHook::Thunk(&cpu);
        assert(cpu.x[8] == (seats <= 4 ? seats : 4));
        assert(cpu.x[19] == 0x1234);
    }
}
