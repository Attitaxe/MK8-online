# Open work and roadmap

**English** · [Português](../pt-BR/ROADMAP.md) · [Status summary](STATUS.md)

MK8-online is **experimental**: it reaches the menu, completes races and has run two multiplayer instances on one machine, but it has known defects. Nothing here is qualified (`gameplay_verified=false`). Technical detail and evidence for each item are in the [status summary](STATUS.md) and the dated [technical log](log/README.md).

Legend: **[blocker]** prevents normal use · **[visible]** gets in the way but can be tested · **[validation]** works in testing, still needs proof in real use · **[next]** planned after this release.

## 0.9.0 release

- **[validation] Network variants.** A live Infinity Worldwide race with variants passed on Windows. Check a live Rustendo race and extend Windows–Linux coverage. Up to four local players can use the [selector](GUIDE.md#native-cosmetic-variants).
- **[validation] Controllers and split-screen.** Repeat the two-course pause and quit sequence with five to eight physical controllers. The [six-player regression](log/controllers.md) passed with scripted inputs on both platforms.
- **[validation] Performance.** Compare per-player refresh and race speed on more GPUs. [Parallel command recording](log/performance.md#local-split-screen) depends on player count and camera target.
- **[validation] Online flow.** Check sign-in, room discovery and returning to offline play on both services. In 0.9.0, **Start offline** remains under the arrow next to **Start game**.

## 0.8.1 release

- **[validation] Rustendo between homes.** Sign-in and play from the launcher work; a friend's room doesn't reach the game yet.
- **[validation] Graphics presets on other weak GPUs.** Measured on an Intel UHD 620 only; confirm Medium and Light on other integrated and older GPUs.
- **[validation] 5.1 audio** on real surround setups.
- **[visible] Full game speed at 1x on weak GPUs.** The race advances one step per frame, so a GPU that can't draw 60 FPS slows the race. Frame skipping draws the scene every other frame, but a skipped frame still waits for the GPU; Medium is the answer today.
- **[next] Cheaper end of frame.** Screen-wide copies at the end of each frame cost ~1.3 ms each on the UHD 620; check which ones the game never reads.

## 0.8.0 release

- **[validation] Infinity between two homes.** Infinity is available on **Play**. Two instances on one PC raced on a local server, directly and through its relay. Still needed: a race between two homes through the official server, Room ID and friends across homes, the relay over the internet and Linux.
- **[validation] DualSense HD Rumble over USB and DSU motion** (#377). Confirm on physical controllers outside the authors' setups.
- **[validation] 5–8 player split-screen.** Scripted inputs reached an eight-player race; physical controllers are still pending.
- **[visible] Dolphin Shoals shader pauses.** The first build of the water shaders can pause the race for 2–5 s on a cold cache.
- **[visible] Slow exit after the window closes.** The game can keep rendering for several seconds while it waits for the GPU and saves the pipeline cache.
- **[next] Online service.** Both servers stay: Infinity (official server in São Paulo, Brazil) and Rustendo, our own server in Germany, still experimental. The launcher recommends the one that answers faster from each player's connection.
- **[next] Weaker PCs and player settings.** Keep cutting CPU and GPU cost on 2-core CPUs, integrated graphics and older GPUs, and give players more graphics and performance settings to tune for their own PC.
- **[next] Vulkan 1.2.** Support for GPUs and drivers that only offer Vulkan 1.2 is in progress; 0.8.0 still needs Vulkan 1.3. Other compatibility and portability work (hardware, drivers, systems) will be reviewed over time.

## 0.7.1 release

- **[validation] Steam Deck and immutable Linux.** The package prepares the Ubuntu 24.04 Distrobox by itself and adds the **MK8-online — Play** entry; tested on Linux with stand-ins for Distrobox. Still needed: real Distrobox and Podman, a physical Steam Deck (setup, a race, Game Mode) and the build time with 6 compilers on the Deck.
- **[validation] Vulkan 1.3 warning** (#326). Confirm with a reporter that the warning shows before the preparation and goes away after a driver update.

- **[validation] 0.7.1 fixes.** Still to check in real use: a race on a Maxwell GPU (#157, #234, #246), a reporter's DLC package (#257) and a fresh Debian 13 setup (#258, #298).
- **[validation] Controllers with Steam open.** 0.7.1 drops Steam's virtual copy of a controller that Windows also lists (#278). Still awaiting confirmation from the #291 and #296 reporters (Pro Controller).
- **[visible] Rumble rattles on the purple drift** (#241). Proposal: hold the peak and limit the send rate on controllers with regular motors. Needs a virtual-pad measurement and a physical Xbox controller.
- **[visible] Missing 3D Mii in lobbies** (#301). Waiting for the reporter's report.

## 0.7.0 release candidate

- **Launcher setup.** Start with game files, then use one action to install missing tools and prepare the game. Packaged upgrades from 0.6.5 rebuilt an incompatible game library on Windows and Linux. The Windows package also reused a compatible library in a runtime-only update.
- **Portable mode.** Show which folder to move, flag external data, and offer a verified Windows portable ZIP from Support. [Portable mode guide](GUIDE.md#updating-portable-mode-and-uninstalling)
- **Save import.** Import compatible 4.0.1 account saves into Regular or CTGP with an automatic backup. [Save import guide](GUIDE.md#importing-save-data)
- **Camera coverage.** [PR #240](https://github.com/Vnnc1/MK8-online/pull/240) is integrated into 0.7.0. The Windows preview preserves Battle HUD proportions and the original framing in a two-player battle. Online Battle and three- and four-player framing checks remain open.
- **First person.** The per-player selector starts every player in Third Person. Kart selection and pause passed in two-player split-screen, and independent camera switching passed with three players at both 30 and 60 FPS.

## After 0.5.0

- Validate on a physical Steam Deck: Desktop Mode preparation, a full race, audio, controls and save reload. The amd64 AppImage and Ubuntu dependency list are in the [Linux guide](LINUX.md).
- Repeat the solo-without-DLC run on the reporter's RTX 4090, validate DLSS and FSR 4 on matching GPUs, and record connection, results and reconnection between two PCs on Infinity and Steam.
- Track cold-cache stutters and the cube-map warning on the identified courses. [0.5.0 status](STATUS.md) · [Release notes](../releases/0.5.0.md)

## Ultrawide and native menu — experimental delivery

- **Implemented and reviewed in the isolated candidate:** Original/Stretch/Ultrawide option in the launcher and in game; solo cameras validated between 16:9 and 32:9, proportional HUD at the edges, transitions and class banner. Opt-in native menu, private derived resources, persistence and CTGP integration. Included in 0.4.0.
- **Automated verification done:** native/browser regressions, Rust/format/Clippy, host/guest build with consumers checked, and independent review. The new candidate ran Stadium through Water Park and persisted a Settings preference across two real processes. Human qualification of audio/controls/clock and reload of new progress is still pending; manual evidence from the earlier combination does not replace this retest. Keep the 16:9 fallback on paths without demonstrated support.
- **Time Trial extension:** the opening close-up was reproduced in 16:9 and included with its own identity/mode/flag; native regressions and rebuild done, with close-up/race/Settings exercised at 21:9 and 32:9. Keep the fallback on other unknown paths; full qualification pending.
- **Future validation:** every course/effect, paint equivalence, MKTV/replays, Battle, team VS, other online modes and split-screen; another GPU and a physical ultrawide monitor. Frame generation keeps the wide camera since 0.6.0 (Vulkan interpolates the final image); a retest on a real 32:9 monitor is still pending. Do not extrapolate one race's evidence to every mode.
- **Driving camera distance** is available. The 75% to 150% setting acts on the local driving camera in Time Trials, Grand Prix, local VS with or without teams, and all five local battle modes, as well as online Worldwide VS, after the close-up and keeps the field of view. Visual tests covered wall approaches, rear view, boost, water, glider, anti-gravity and rescue on the courses listed in the technical log. A separate first-person preview adds per-player character and vehicle modes in kart selection and pause. The preview now uses the game’s assist panel artwork, sound and right-stick input. The previous layout was verified manually in solo and two-player split-screen. The revised inputs and the remaining controller layouts need a physical retest.
- **Motion:** extend motion-steering testing to other controllers after physical validation of the Switch Pro Controller and Joy-Con.
- **Multiplayer deferred by the maintainer:** the laptop has the game but lacks a separate Steam account. Require compatible versions/DLC/CTGP, two accounts, a full race with results and reconnection on two PCs, with sanitized logs. Does not block the experimental solo release.
- **Motion steering and HD Rumble:** in a race, the driver confirmed motion steering and gliding with the Switch Pro Controller over Bluetooth. Two sideways Joy-Cons also steered independently by motion in the same race. Physical tests covered side separation, frequency changes and stopping vibration.

## Priorities after experimental 0.4.0

0.3.0 brought CTGP to the 4.0.1 profile (64 courses / 16 extra cups), the default redesign, optional DLC, Miis and the accepted `fix-chore` PRs. 0.4.0 adds Windows portability, controllers, graphics improvements and save fixes. See the [bilingual notes](../releases/0.4.0.md). This does not mean full compatibility; the original CTGP plugin is not executed.

- **[blocker]** Fix Steam DLL discovery when an incompatible local copy hides another installed one. Validate the SteamUser and SteamFriends interfaces on the setups from issues #69–71.
- **[blocker]** Correctly renew the authenticated session on Steam reconnection to the same room (#32), keeping anti-replay protection, and validate rejoin/race between two PCs.
- **[blocker]** Investigate SDL/Vulkan startup failure despite a passing preflight (#5) and memory crashes on Intel/AMD integrated GPUs (#11/#17).
- **[visible]** Retest graphics defects #8/#26 and performance profiles #7; shader pauses still exist. More CTGP courses, GPUs and three/four players need coverage.
- **[validation]** Upgrade 0.3.0 → 0.4.0, game rebuild, saves/restart, Mii parts, DLC and local libraries on testers' machines. Full race, audio/controls/clock and multiplayer remain globally unqualified.

The per-version entries below are historical; the current review of all issues is in the status documents.

- **0.1.7 preparation:** private Python 3.12 x64 downloaded automatically, with repair of incompatible/incomplete environments and backup. Installations on other machines still need follow-up.
- **0.1.8 preparation (testing):** cache recovery, Python/pip isolation, process coordination and handling of locked files/unavailable drives. Vulkan loader included. Still needs validation on the reporters' machines with real antivirus/devices; does not change gameplay qualification.
- **0.2.0 re-release:** setup approved by the user on 2026-11-13, with verified Mii library download, Python preparation without PowerShell and Mii conversion progress shown on the Play screen. GameSir via USB receiver confirmed with Steam connected after disabling Steam Input for Spacewar and restarting game and launcher. Other controllers and installations still need follow-up; this does not qualify a multiplayer race.

## 1. Multiplayer

- **[validation — 0.2.0]** The public interface uses Steam rooms, friend invites and experimental automatic entry into the LAN lobby. A Steam host and two games over local transport on the same PC were exercised. A guest from another account/PC and full races between two machines still need confirmation; AppID 480 and a local `steam_api64.dll` remain requirements. LAN/relay/P2P below remain API-only development paths.
- **[validation]** A communication error appeared once with two instances on the same machine (not reproduced on repeat). If it appears between two machines, test with `MK8_ASYNC_SUBMIT=0` and send reports from both PCs.
- **[validation]** Race between **two machines** over direct LAN (UDP 47820 open on the host's firewall). Transport and procedure exist; needs repeating with two real PCs.
- **[validation]** Internet room through the HTTPS/UDP **public relay** (`mk8-relay`). Only tested on loopback so far; NAT, latency and MTU not measured.
- Verified on 2026-11-08 with the then-current build: loopback relay and direct LAN with two games in the same race, 60 FPS, no communication error. VS race and Battle work. Menu videos fixed.
- **[visible]** In the LAN lobby, the second player's name appears mirrored.
- **[visible]** Split-screen: after the controller applet, two-player character selection ignores both players' buttons, although the game reads and receives both controllers (diagnostics in `toolchain/split_screen.py`).
- **[validation]** More than four real games (up to 12), with network loss/latency and reconnection.

## 2. Image

- **[visible]** The bloom halo of the stadium sign disappears in about 1 of every 4 frames (secondary bloom chain parameters).
- **[visible]** Coloured dots, shadows and general image fidelity.
- Fixed: scene brightness flicker at 30 Hz (environment cube map read through a reused texture ID).
- Fixed: blown-out exposure (shader-generated BC3 specular reflection at race start written to an invalid view; `toolchain/bc_render.py`). 7 of 7 GPs clean.

## 3. Performance (current priority: VRAM)

- **[visible]** Video memory grows when switching courses. Command lists that outlived their buffers/pools were fixed; some large old images still belong to textures the game never finalizes. The candidate with 128 MiB VMA blocks ran four courses and returned to cup selection, at ~60 FPS in measured sections with a 1,648 MiB reserved peak on heap 0. Still to isolate the effect of smaller blocks and check stabilization over repeated cups/courses; active memory dropped in the menu, but the reservation remained.
- **[validation]** Direct release of pool images remains opt-in (`MK8_RELEASE_POOL_TEXTURES=1`). The possible FPS regression in the Thwomp Ruins GP did not recur in the partial Time Trial, which had no compute dispatches in the measured section; the specific dependency is not yet identified.
- **[visible]** First use of effects: with the bounded wait (default, 4 ms per frame) an effect may be missing for a few frames instead of freezing the screen; the disk cache fixes it on later races.
- **[visible]** Smaller 25–45 ms spikes when entering new areas (shader prefetch) and in command translation.
- Improved: 32-submission ring, command translation on its own thread and bounded shader wait. Full GP: 59.99 FPS, p95 17.3 ms, p99 17.6 ms, worst frame 38 ms (at the start of that day: 57.9 FPS, p95 21.2 ms, 160–370 ms spikes). The game runs at 99.7% of real speed.
- Fixed: crash (`c0000005`) at race start when comparing samplers copied by the game.
- **[validation]** Stable 60 FPS and correct game speed: MK8 advances one step per frame, so below 60 FPS the game runs in slow motion.

## 4. Race qualification

- **[validation]** Audio, physical controller, restart/save, clock and image verified together in a full race.
- **[validation — 0.2.0]** Mii creator with thumbnails, game-body preview and resource preparation for the original renderer: portraits, Mii Suits, driver and minimap observed locally. Still to qualify every part, the LAN lobby, comparison with console resources and a full race. The AFL library is downloaded from the Internet Archive with verified hashes or selected locally by the user, and is not included in GitHub/the installer.

## 5. Launcher and distribution

- Included in setup 0.1.6: English and PT-BR in the launcher and installer, with selection and persistent preference. The READMEs follow both languages.
- **[validation]** Before making the repository public, review authorship name/email and committer in Git history. The 2026-11-08 review found these personal metadata in the 21 reachable commits; the content scan found no credentials with the patterns used. History was not rewritten.
- **[validation]** Update through **Update now** against a really published release (unit tests cover version, asset and SHA-256).
- Single instance: two launcher windows would compete for the same data folder.
- Closing the window does not interrupt a running preparation or game.
- XCI/XCZ import, DLC and other game versions are out of scope until the current path is qualified.

## How to help

1. Install from the latest release's `setup.exe` and prepare with files from **your** console.
2. When you hit a problem: **Support → Generate report**. Open an issue with the `.zip`, what you did and what you expected.
3. To test multiplayer on two machines, follow **Multiplayer → How to test on two machines** and send reports from both PCs.
