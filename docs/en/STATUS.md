# Project status

To play without starting Spacewar, turn off **Steam integration** under **Settings → Launcher settings**. Restart the launcher if Steam is already connected.

**Local split-screen.** Two-player races and three- or four-player races at the original camera rate can record graphics commands on several threads. With three or four players at 60 FPS, the renderer keeps the [smaller batches](log/performance.md#local-split-screen) that reduced GPU waits on both test systems. The FPS counter shows the average camera update rate per player alongside game and output FPS. Performance depends on the hardware and course.

**Large driver collections.** The game now reserves room for the extra portraits and kart thumbnails at startup. The launcher recognizes all eight numbered DLC drivers and associates loose portraits with their driver and color. Large sets can use smaller selection icons to stay within the menu budget. In grids of four or seven, press Down from the middle column to select the centered last option. Choose **Install → Update build** for the minimap fix and portrait scaling.

**Native cosmetic variants (development).** A full MK8 4.0.1 preparation includes the selector on Windows and Linux. [RomFS mods](GUIDE.md#native-cosmetic-variants) now manages replacements, variants, in-game names and linked assets. The existing order and enable switches still apply. Packaged upgrades from Windows launcher 0.8.0 and Ubuntu 24.04 launcher 0.7.1 preserved saves, settings and existing replacements. Four-player play and audio were confirmed manually on the preceding selector build. [Launcher checks and limits](log/launcher-install.md#native-cosmetic-variants)

**Several drivers in one mod.** A single `romfs/` folder can now offer individual drivers and colors. Under **Use as → Variant**, filter, enable or rename each choice. The selector reads changed names and portraits from supported 4.0.1 menu archives. With both test collections enabled, it registered 238 choices and preserved the original portraits.

The installed mod list supports name search and **Enabled only** together. Filtering keeps each mod’s load order and disables reordering while rows are hidden.

Infinity and Rustendo launches now allow local variants. Both use the same race roster to identify local controllers. A player completed a live Infinity Worldwide race on Windows with controller one assigned to the fourth racer and all four opponents identified as remote. Rustendo has only been tested with a simulated service.

**Game data cleanup.** Full builds now check for redundant `game-data` mirrors after publishing the new installation. Runtime-only updates leave them alone. The [installation log](log/launcher-install.md) describes the checks and test limits.

0.8.1 is the current public release ([notes](../releases/0.8.1.md)). The **Play** page picks **Infinity** or **Rustendo (Experimental)** next to **Start game**, with each server's ping, and the launcher recommends the one that answers faster. **Settings → Video → Graphics quality** offers Original (the default), Medium (75% internal resolution, FSR 1, frame skipping) and Light (50%, bloom off); the window and screen resolution never change. Frame skipping in solo races now skips only views with a player: on an Intel UHD 620 at 1080p it took Mario Kart Stadium from 30.5 to 37.4 FPS, and Medium holds 58 FPS at 97% game speed ([performance log](log/performance.md)). At 1x that GPU cannot hold full game speed: the race advances one step per frame.

The launcher can [browse GameBanana](GUIDE.md#romfs-mods) by category and title, including soundtracks. Downloads stay separate from installed mods. The RomFS importer accepts ZIP, RAR and 7Z files. Collections offer individual folder selection and optional driver variants. Each folder starts disabled and counts toward the 128-mod limit.

Optional Discord Rich Presence shows elapsed time, menu status and human player counts across all PCs in lobbies and races. Races also show the course with its picture and cup icon, the mode and, online, the room. Split-screen players count individually. CPUs are excluded. The count is hidden when the race totals disagree. Cross-PC counts still need a live multiplayer check.

Launcher debug mode offers four profiles for one launch. Manual and crash reports include available hardware details and the requested traces. [How to use it](GUIDE.md#reporting-a-problem). With an updated runtime, **F10** marks up to three incidents per launch. Screenshots require opt-in before launching. Each manual report can omit them, and Support shows the number included in the latest ZIP. Debug mode also logs the first qualifying frame hitch automatically, without an image.

Local split-screen for five to eight players remains experimental. [The VS Race fix](log/controllers.md) keeps the full group through course selection and fixes a crash when quitting from pause in a later race. Prepare the game again to update the game library. A physical controller retest is pending.

The runtime enables the SDL Wii driver for the Wii U Pro Controller and [Wii Remote Plus](log/controllers.md#wii-remote-plus) by default. Both models ignore buttons held at wake and have rumble disabled. With raw HID access, the Wii U Pro recovers stick center on release. On Windows, **Settings → Launcher settings → Pair controller** pairs one new controller at a time. Set `SDL_JOYSTICK_HIDAPI_WII=0` to opt out, for example when using a DolphinBar. [Test coverage](log/controllers.md#wii-u-pro-controller)

A mouse click at the title screen keeps the current player 1 controller. [Controller tests](log/controllers.md)

Home/Guide opens settings by default. Turn off **Home opens settings** under Controls to leave it to the system. Back + Start and F1 still work. Switching from gamepad to keyboard during menu navigation no longer triggers an ImGui key assertion.

F1 preserves the launcher’s 5–8 player and rendering switches, recognizes shared races through eight players and uses both paired Joy-Cons for navigation and calibration. Settings help, values and multiplayer notices follow the launcher language. Crash recovery tracks the mods loaded for the run. [Runtime checks](log/integration.md#settings-controllers-mods-and-presentation)

Development builds offer Resume, Online, Settings, Mods and Quit in F1 and hide Nextendo unless enabled for testing. In the native menu, actionable rows have a white gradient and the selected action has a gold center. A divider marks the start of the list below the category selector. Read-only details have no fill or divider. Mods shows load order and priority for shared files. Back returns to the same mod after reordering. The launcher offers an experimental 5.1 Surround switch, off by default. The original stereo renderer handles both default playback and fallback. F1 also offers Auto. Physical speaker routing remains unverified. Native F1 adds monitor, Vulkan presentation and audio output preferences, a live first-controller readout and reduced menu motion. F1 also offers three mod presets, stick calibration, P1 camera selection and separate game and output frame rates. Restart Game releases the translation threads’ graphics bindings before rebooting. Return to Launcher is available on windowed launcher sessions. Quit to Desktop also closes the launcher. [F1 checks](log/launcher-install.md)

Development builds fix a [launcher startup stall](log/launcher-install.md#concurrent-requests-at-launcher-startup) when the webview requests several files at once. Building the launcher from source now requires Rust 1.98.1 or newer.

0.8.0 translates more tool and game preparation messages, checks for updates in the background and skips repeated reads of hidden logs after jobs finish.

XInput users can add motion from one local DSU server. See the [controller guide](GUIDE.md#controllers).

The Linux development packages reuse the bundled DLC importer even when assembled from a Windows checkout. Import and reinstallation passed on Ubuntu 24.04 under WSL without a system .NET SDK on PATH.

**English** · [Português](../pt-BR/STATUS.md) · Updated 2026-12-18 · Public release 0.8.1 · [0.8.1 release notes](../releases/0.8.1.md)

Since 0.8.0, on Ubuntu 24.04, **Prepare game** can ask the desktop to authorize installing missing packages. Preparation resumes after the checks pass. Desktop authorization still needs a live test.

On Linux without Python 3.12, the 0.8.0 launcher installs its private interpreter without the optional symbolic links that blocked setup in 0.7.1. [#367](https://github.com/Vnnc1/MK8-online/issues/367)

If the installer finds a different AppImage with the same name, it shows the path and leaves the file untouched. Choose another program folder. An identical copy can be reused. [#344](https://github.com/Vnnc1/MK8-online/issues/344)

In 0.8.0, the previous public release, **Start game** played online on Infinity, in **beta**: the launcher signs in with Discord, takes a place on the chosen server (or in its line) and opens the game; **Start offline** stays under the arrow. Nextendo, whose service is offline, is removed; **Rustendo** appears under Online as coming soon. The release also brings optional Discord Rich Presence, DualSense HD Rumble over USB on Windows, DSU motion for XInput controllers (#377), a Home toggle for Steam, the F1 keyboard crash fix (#368), clearer Intel driver, Booster Course Pass and incomplete package errors (#340, #225) and experimental 5–8 player split-screen. Graphics, stability and FPS on older PCs were a main focus: on an Intel UHD 620 laptop, vertex data comes from the GPU cache, compute results stay on the GPU and courses no longer flash corrupted frames at entry. Rustendo, our own server, is in development as a possible alternative; both services are in beta. Play between two homes on Infinity is still being tested. The game remains experimental and is not 100% finished. [Full notes](../releases/0.8.0.md)

0.7.1 brought the animated Mii preview with the game's own animations, recovery from a damaged `config.json` or Mii profile, clear messages for failed preparations, locks and GPUs without Vulkan 1.3 (#312, #321, #326), less memory over long sessions (#206), anisotropic filtering (#311), steadier dynamic resolution and shader compilation on weaker PCs, two controllers with Steam Input (#278), the Nextendo 2618-0006 error on Windows, RomFS mods and CTGP Deluxe fixes. On Linux and the Steam Deck, the package prepares an Ubuntu 24.04 Distrobox by itself and adds a **MK8-online — Play** entry for Steam; this flow is new and still in testing, not yet confirmed on a physical Steam Deck. The game remains experimental and is not 100% finished. [Full notes](../releases/0.7.1.md)

This page is the current summary. Dated investigations, measurements and per-issue evidence are kept in the [technical log](log/README.md). Open work is tracked in the [roadmap](ROADMAP.md).

Launcher setup in 0.7.0 starts with game files. One **Prepare game** action installs any missing tools and builds the game. An extracted 4.0.1 folder can use the default system fonts. **Update build** reuses a verified compatible game library and falls back to full preparation when compatibility cannot be established. Fresh preparation and upgrades from 0.6.5 reached the title screen on Windows and Linux. [Release validation](log/releases.md#070-package-rehearsal-2026-12-04)

The project credits and profile links are at the bottom of **Support**.

In portable mode, **Support** shows the folder to move and flags data stored outside it. On Windows, **Update now** replaces the portable copy's files in place after verifying the ZIP, and puts the previous version back if the new one does not open. **Download portable ZIP** stays for a manual replacement of `Launcher.exe`. [Launcher log](log/launcher-install.md#windows-portable-mode-in-support)

**Play → Saves → Import save** validates an extracted 4.0.1 account save, backs up the selected destination, and replaces the Regular or CTGP save. [Save import guide](GUIDE.md#importing-save-data)

The Game files step offers packages and an already extracted folder as separate choices. It shows the executable, game assets and detected metadata version for the selected folder before preparation. Install has two steps, Game files and Prepare game. Later add-on installs and updates are under Play. After a successful package build, the launcher selects `imports/mk8-4.0.1/extracted` in your data folder for future rebuilds.
**Start game** plays online on Infinity. **Start offline**, from the arrow, plays without it. **Online → Steam** and LAN Play in the game also race friends. **Online → Rustendo** signs in to rustendo.network and plays on our own server, still **experimental**; joining a friend's room from the friends list doesn't work yet. The launcher recommends the server that answers faster from your connection; both stay open.

The 0.7.1 hotfix opens the installed RomFS mods folder on Windows. **Play → Additional Content → RomFS mods** installs mods and manages their names, order and switches. After a crash with active mods, offline startup checks try to isolate the cause. The launcher disables the confirmed set, or the active set if the check is inconclusive, and shows the result.

New CTGP imports preserve cup icon colors, play custom course music directly from the matching stream, and restore localized course names and the console badges for retro tracks. Existing packs can be reimported without replacing their saves. **Video → Frame skipping** works in solo and split-screen races and defaults to Off. The race scheduler now detects sustained alternating delays such as 23/17 ms.

CTGP pack revision 4 uses each custom course's sound bank when available and shares the generic race effects. In the added cups layout, DS Rainbow Road uses the native six-channel music event.

CTGP pack revision 5 restores the seven soundtrack assignments that CTGP 1.1.1 reuses from Mario Kart 8 Deluxe. Existing packs pick up the assignments on reimport.

Online opens on Steam; **Online → Infinity** signs in with Discord and lists the servers, and **Play → Start game** starts on the chosen one (without an account it opens the sign-in). **Start offline** needs no account. A server listing can't send the game to a private or local address unless the server itself is on this computer. Two game instances on one PC raced each other on a local server, directly and through its relay, saw each other under Friends and joined a friend's room from the list and by its code. InfinityMP's official server (South America) has been online since 2026-12-15; play between two homes through it is not yet tested on this branch.

The 3D preview starts when you open the Mii editor. On Linux, if the WebKit page crashes, the launcher reloads once with WebGL off for the rest of that window’s session. Unsaved edits may be lost.

**Mii Profile** uses a dropdown for saved profiles and a confirmation dialog to delete the selected profile. **Settings** separates in-game controls from the launcher color scheme and corner style. First-run defaults are Original 16:9, 10% stick dead zone, 25% rumble intensity, and the original 30 FPS cap in three- and four-player split-screen. The Bloom setting previews N64 Rainbow Road in 16:9.

Game settings use a fixed save bar, a single volume slider and controller diagrams for button icons and gamepad binding. Shared menu buttons follow Player 1’s Xbox or PlayStation controller automatically. You can also select a button family in Controls without changing the bindings. The launcher locks these settings while the game runs and reads the saved values when it closes or the game process changes.

In the packaged Windows 0.7.0 preview, a [synthetic amiibo scan](log/mii.md#amiibo-suit-unlock-and-save-persistence-in-070) unlocked the Mario racing suit and the unlock persisted after restarting the game.

On Bazzite and other OSTree systems with Distrobox, the development package offers the Ubuntu environment even when the launcher can already open on the host. [#330](https://github.com/Vnnc1/MK8-online/issues/330)

## Qualification

`gameplay_verified` and `multiplayer_verified` are both `false`. Qualification needs, together: menu, a full race, restart/save, image, audio, controller and clock speed. Multiplayer needs separate validation on two machines. The milestones below are observations, not a completion percentage.

| Area | Current progress | Next checkpoint |
| --- | --- | --- |
| Launcher | Native window, guided preparation with a fallback Zig download on Windows, installer, updates, uninstall, reports, GitHub and community Discord links, direct use of newly imported game assets, deferred saves for rapid edits to game file paths; English, Brazilian Portuguese, Spanish, including tool-job diagnostics with English fallback for unsupported languages | Upgrades from earlier versions on more PCs |
| In-game menu | Native, Neon, Glacier and Ember with matching notifications and gamepad navigation | Physical-controller retest |
| Diagnostics | Since 0.8.0, the launcher identifies Intel Vulkan access violations when the crash log places the faulting instruction in `igvk64.dll`. Support ZIPs capture launch failure context, recent Vulkan submissions on device loss, and guest thread snapshots from a running game | Reports from affected hardware |
| Solo racing | Full Mushroom Cup with replays and cup progress persisting across a restart; battles, MKTV and Time Trial reached; all 160 courses (48 base, 48 DLC, 64 CTGP) loaded in Time Trial | Full image, audio, controller and restart/save qualification |
| Mii | Creator with numbered options when the 3D preview is unavailable, automatic game-model preparation and retry when reopening a saved profile, transferable `.charinfo` profiles and the game's own Mii renderer (portraits, suits, driver, minimap) | Mii in LAN lobbies, comparison with console resources |
| Multiplayer | Earlier builds only. An online Worldwide VS race completed. Camera distance and ultrawide follow the local driver in Worldwide VS. The account country flag was verified in the pre-race roster. Steam rooms support invites and local LAN tests have run. | A full Steam race between two PCs |
| Graphics | Vulkan runtime with scaled bloom correction for Vancouver Velocity and verified MKTV lighting after VS races; FSR 1, FSR 3.1.6 (run on RX 580), FSR 4 / DLSS (capability-tested only); experimental ultrawide with frame generation. The 0.7.0 preview extends the single-driver camera to local Team VS and all five local battle modes and preserves the original framing in two-player split-screen. On Linux, select FSR 3 or 4 on the FSR page. Settings shows the fallback and the last method reported by the game. | DLSS on RTX, FSR 4 on RDNA 4; more courses and GPUs |
| Camera selector | Normal launches start each local player in Third Person. Open kart stats or pause to change each player's view using the stick or their Camera panel. Physical controller checks cover solo, two-player split-screen, and the sideways Joy-Con shortcut. The rebuilt 4.0.1 guest provides the camera and input hooks. | Physical checks with three or four players and additional track combinations |
| Performance | Around 60 FPS in measured race windows on the test PC | VRAM stability over repeated cups, cold-cache stutters, more hardware |
| Controllers | SDL motion steering and experimental automatic motion reading for a single Bluetooth Switch Pro Controller with Steam Input on Windows | [Controller verification](log/controllers.md#switch-pro-controller-motion-with-steam-input-164) |
| Linux | AppImage/tar.gz tested on Ubuntu 24.04, rendering on Intel Iris Xe, and direct Solo confirmed in Game Mode on a Legion Go with the #232 test AppImage | Full race on a physical Steam Deck ([#232](https://github.com/Vnnc1/MK8-online/issues/232)) |

## 0.6.4 Windows test build

- A custom CTGP menu remains usable after a launcher update while the new Tools environment is absent. Install Tools to restore the merged wrench entry. [CTGP launch details](log/ctgp-dlc.md#launching-a-custom-ctgp-menu-before-tools-setup-259)

The installer on `fix-chore` includes the changes since the public 0.6.3 release. [Changes and manual checks](../releases/0.6.4.md) · [Retest of 49 issues on 0.6.4](log/integration.md#retest-of-49-issues-on-064)

- After 0.6.4: the DLC importer accepts repacked Booster Course Pass dumps (#250 #251 #225 #185), the setup window scrolls and resizes at large display scaling (#253), and the FSR 4 version query names the GPU so RDNA 4 can list 4.1.2 (#248). The Course music option silences tracks and Super Star music (#236). Reconverted base and update dumps are accepted after checking every extracted file (#144). Each release now carries RecompLauncher's `recomplauncher.json` (#207). [New issues after 0.6.4](log/integration.md#new-issues-after-064-248-250253)
- The base-game credits player receives the embedded soundtrack and feeds audio and video to the decoders in timestamp order.
- In 0.7.0, players can turn off damaged Booster Course Pass installations under **Play → Additional Content** so the base game can start while they repair the DLC. [DLC recovery test](log/ctgp-dlc.md#disabling-damaged-booster-course-pass-files) Since 0.8.0, the launcher reports the actual and expected DLC file sizes or flag a SHA-256 mismatch when the sizes agree.
- Fullscreen hides the idle mouse pointer by default. The preference is shared by the launcher and the in-game Video settings. [Fullscreen cursor auto-hide](log/graphics.md#fullscreen-cursor-auto-hide)

## 0.6.3 release

- **0.6.3:** races run at 60 FPS again. Since 0.6.0 the upscaler and frame-generation checks read environment variables on every draw; a 12-racer Grand Prix on an RX 580 spent a third of the render thread there and ran at 27-45 FPS in slow motion (#133). Each option is now read once. 0.6.3 also carries the 0.6.2 fixes below.

- **0.6.2:** on Linux the launcher recognizes the build again (the split-screen and LAN capabilities were read from a Windows DLL, #128); with Steam on Wayland the game uses XWayland so the Steam Controller leaves desktop mode (#131); occlusion results the driver does not return no longer end the game (#127).

- **0.6.1:** Nextendo now has 45 s to refresh the sign-in and fetch the game token; before, on a slow connection the token was never requested and the game closed with code 2 (#125). The log records why and the launcher explains the failure.

## 0.6.0 release

- **Linux in the same tree:** the Linux port ([PR #83](https://github.com/Vnnc1/MK8-online/pull/83)) is now built from the main tree together with Windows. The Linux launcher finds a 64-bit Python 3.12 (#112, #119) and initializes controllers through SDL (#120).
- **Integrated PRs:** Menu themes (#92), camera distance (#107), 60 FPS with 3–4 players (#108), bloom option (#109), Steam entry with 1–2 players (#110), controllers (#75), Vulkan fixes (#102, #104, #105, #106), Mii resources after moving the portable folder (#116), RomFS mods (#117) and documentation (#100).
- **Fixes in this round:** black 3D scene in the first race with an empty cache; browser language in the launcher and the Menu; Simplified and Traditional Chinese (#99); ultrawide kept with frame generation; VRAM exhaustion at high resolution; videos replaceable by mods; Pascal/GTX 10 (#114).
- **Tests:** 140 Rust tests with formatting and Clippy; 196 Python tests in 48 modules of the changed areas; the full flow through the launcher on a clean install (tools, build, DLC, Mii, race).

## Latest local validation

- The launcher checks the metadata version as soon as an extracted game folder is selected. If it does not contain 4.0.1 metadata, preparation directs the user to an updated folder or the base and update packages. [Extracted folder check](log/launcher-install.md#checking-extracted-game-folders-269)
- The launcher and F1 Controls menu share an adjustable 0–50% dead zone for both analog sticks. The default preserves the previous stick response. [Controller log](log/controllers.md#adjustable-stick-dead-zone)
- Clean build with game, update, DLC and keys at once: 26.7 min, DLC imported in about 20 s, race opened from the launcher at 60 FPS.
- RX 580 2048SP: Mario Kart Stadium at 60 FPS with an empty cache; Twisted Mansion at 2x (4K internal) without running out of VRAM in 3 of 3 races (before, 3 of 4 ran out); 32:9 ultrawide with 120 of 120 generated frames.
- Main menu in Simplified Chinese; a RomFS mod serving the menu video.

On Windows, the final display buffer followed the internal resolution on Sunshine Airport with FSR 1 selected (#390). At 4×, Bilinear presented 7680×4320 to a 3840×2160 window. DLSS ghosting remains unverified.

## Open items

- A hard-edged rectangle of light on the floor of dark courses (Twisted Mansion) and kart lights in CTGP.
- The game's dynamic resolution remakes its render targets every frame when the GPU cannot hold 60 FPS. The [Ice Ice Outpost lighting fix](log/graphics.md) covers the observed 720×405 to 1920×1080 range. Water flicker in #374 still needs separate verification.
- Mii preview differs after swapping in another save (the save keeps a copy of the Mii).
- Intel integrated GPUs, a 4K monitor in fullscreen and a real 32:9 monitor need retests with player logs.
- A Steam race between two PCs.

## Benchmarks

Xeon E5-2666 v3 / 16 GB RAM / RX 580 2048SP, race sections of a full Mushroom Cup:

| Track | Average FPS | p95 frame time |
| --- | ---: | ---: |
| Mario Kart Stadium | 59.99 | 17.46 ms |
| Water Park | 59.98 | 17.45 ms |
| Sweet Sweet Canyon | 59.97 | 17.46 ms |
| Thwomp Ruins | 59.99 | 17.33 ms |

These exclude capture windows and do not guarantee 60 FPS in every scene or on other PCs.

## Updating this page

Keep this page short and current: replace outdated lines instead of appending. Put dated detail (reports, logs, measurements, reasoning) in the technical log, one section per topic, newest first. Update the [Portuguese summary](../pt-BR/STATUS.md) in the same change.
