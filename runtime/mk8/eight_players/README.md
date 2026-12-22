# 5–8 player split screen (issue #261): port of mk8dx-8p

**Experimental, opt-in.**

`mk8dx8p.cpp` is the mod [mk8dx-8p](https://github.com/LorenzoMorelli/mk8dx-8p) by LorenzoMorelli, commit
`87856f9b5ce6e8043a61af39b4c78acd628694a1` (2026-12-04), file `src/program/main.cpp`
(SHA-256 `fe3b5c15fee5dcd4a45d350fa8d33b8462564fa633a7c25d91cd5b91b0a07297`). On the Switch it is an exlaunch
`subsdk9` for MK8 Deluxe 4.0.1 (main BID `158C0C7399AABD7BF83795C2EF3484C7`, the MK8-online profile). Every
instruction word it checks matches the 4.0.1 main MK8-online imports.

## How it runs here

| Switch (exlaunch) | MK8-online |
|---|---|
| inline hook at an address | `mk8_8p_inline(c, addr)` compiled into the game code at that address; the callback sees the guest registers (`InlineCtx`) |
| trampoline / replace hook on a function | `if (mk8_8p_entry(c, addr)) return;` at the function's first instruction; arguments and result go through the guest registers, `Orig()` calls the original function |
| instruction word written with `RandomAccessPatcher` | the word is written to guest memory; the game code at that address switches on it and runs the matching translation |
| `mk8dx::Fn<>(off)(...)`, vtable calls | guest calls (`mk8_8p::GuestFn`, `glue.c`) |
| `nn::fs` on the SD card | `mk8dx-8p/p58.bin` in the runtime's data folder (selections of players 5–8) |

- `lib.hpp`, `lib/nx/kernel/svc.h`, `shim.cpp`: the exlaunch and Horizon APIs the mod uses.
- `glue.c`: the site table, guest calls, the `MK8_EIGHT_PLAYERS` switch and the boot call (from main's rtld init, before
  the game's constructors, like the mod's `subsdk9`).
- `sites.json`, `eight_players_sites.inc`: every hook site and patched word, recorded by running the mod's own install
  routine (`exl_main`) against the decompressed main (`tools/eight_players_sites.py`). The generator emits these sites
  (`toolchain/eight_players_gen.py`); `toolchain/eight_players.py` merges them into the units being compiled.

Changes to the mod's source are marked `MK8-online:`:
- `mk8dx::Fn` returns a guest call; the six vtable calls and five function-pointer calls through game memory too;
- `__builtin_return_address(0)` / `__builtin_frame_address(0)` are the guest caller's `x30` / `x29`;
- the NVN viewport/scissor hooks (logging only) leave the game's function slots unchanged (they are host functions here);
- the VS course picker keeps the selected local player count across races. The quit snapshot holds up to four records.
- the AArch64 crash report (`ExcDiagHook`) and `exl_exception_entry` are not compiled for this host.

The release options of the mod's `scripts/build.sh` are fixed in `lib.hpp`.

## Use

Enable **Experimental → 5–8 player local split-screen** and restart the game, or set `MK8_EIGHT_PLAYERS=1` before launch.
With the option off (the default), every site runs the original instruction. Set `MK8_TRACE_8P=1` to log mod activity.

The option enables parallel Vulkan draw recording by default (three workers). DLSS, FSR and GPU conditional rendering
disable it. Set `MK8_PARALLEL_RECORD=0` to isolate recording during tests. Parallel command translation is a separate
experiment. It requires both `MK8_PX_RUN=1` and `MK8_PAR_EXEC` of at least 2 and can fall back to serial translation.

## Licence

mk8dx-8p's own files are licensed under the GNU General Public License version 2 **or (at your option) any later
version**. Upstream commit [`ac56b4789a`](https://github.com/LorenzoMorelli/mk8dx-8p/commit/ac56b4789a) applies this to
all earlier commits, including `87856f9b`. This is compatible with MK8-online's GPL-3.0-or-later, and the combined
program is distributed under GPL-3.0-or-later. `LICENSE-mk8dx-8p` is the GPL-2.0 text that upstream ships.

Only the mod's `src/program/main.cpp` is vendored. Upstream's exlaunch-derived files stay GPL-2.0-only
([`fece237891`](https://github.com/LorenzoMorelli/mk8dx-8p/commit/fece237891)), and none of them are copied here.
`lib.hpp`, `shim.cpp` and `lib/nx/kernel/svc.h` are MK8-online stand-ins. The author has also given permission to include
the port in MK8-online releases. See the [third-party notices](../../../docs/en/THIRD_PARTY.md).
