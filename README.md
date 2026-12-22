<div align="center">

<img src="docs/tag-ratone-tend.png" alt="RatOne — creator and maintainer of MK8-online" width="560">

# MK8-online

### Prepare once. Race natively. Connect with friends.

**Created and maintained by [RatOne](https://github.com/Vnnc1)**

**English** · [Português (Brasil)](README.pt-BR.md)

![Release](https://img.shields.io/badge/Release-0.8.1-ef795d)
![Status](https://img.shields.io/badge/Status-Public_test-e6a23c)
![Platforms](https://img.shields.io/badge/Windows_x64-Linux_amd64_%28experimental%29-0078D6)
![Graphics](https://img.shields.io/badge/Graphics-Vulkan-AC162C)
[![License](https://img.shields.io/badge/License-GPL--3.0--or--later-blue)](LICENSE)
[![Discord](https://img.shields.io/badge/Discord-Join-5865F2?logo=discord&logoColor=white)](https://discord.gg/Ge6uuhhd7s)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/vnnic)

[Download](https://github.com/Vnnc1/MK8-online/releases) · [User guide](docs/en/GUIDE.md) · [Status](docs/en/STATUS.md) · [Roadmap](docs/en/ROADMAP.md) · [Report an issue](https://github.com/Vnnc1/MK8-online/issues) · [Discord](https://discord.gg/Ge6uuhhd7s) · [Support on Ko-fi](https://ko-fi.com/vnnic)

</div>

MK8-online is an experimental static recompilation of **Mario Kart 8 Deluxe 4.0.1** for Windows x64 and Linux amd64. The game's AArch64 executable is translated to C and compiled on your PC. A Vulkan runtime supplies graphics, audio, input and system services. A Rust/Tauri launcher handles preparation, builds, updates, Miis and online play.

> [!IMPORTANT]
> Bring your own game files and console keys. This repository and its releases contain no ROMs, game assets, keys, saves or recompiled game code. The game is compiled locally from your own files.

## Features

- **Native build:** the game runs as a native Windows or Linux executable, with no emulator.
- **Guided launcher:** installation, game build, updates, uninstall and diagnostic reports, in English, Brazilian Portuguese and Spanish. Tool jobs inherit the selected launcher language; unsupported languages fall back to English.
- Optional Discord Rich Presence shows elapsed time, menu status and human player counts across all PCs in lobbies and races. Races also show the course with its picture and cup icon, the mode and, online, the room. Split-screen players count individually. CPUs are excluded.
- **Mii creator:** your Mii appears in game portraits, suits, the driver and the minimap. In the preview, the body plays the game's own animations and shows the chosen height and build. The 3D preview starts when you open the Mii editor. On Linux, if the WebKit page crashes, the launcher reloads once with WebGL off for the rest of that window’s session. Unsaved edits may be lost.
- For **online multiplayer**, choose **Infinity** or **Rustendo (Experimental)** on the **Play** page, then select **Start game**. The launcher recommends the server that responds faster. The arrow next to **Start game** offers **Start offline**. You can also play with friends through **Online → Steam** or LAN Play in the game. To play without starting Spacewar, turn off **Steam integration** under **Settings → Launcher settings**. Restart the launcher if Steam is already connected.
- **Graphics:** internal resolution scaling with FSR 1/3/4 and DLSS, anisotropic filtering up to 16x, plus experimental ultrawide and frame generation. Camera distance and ultrawide framing also work in local Team VS, all five local battle modes and online Worldwide VS with one local driver. Lighting now follows the game's internal resolution changes on Ice Ice Outpost. The scaled bloom correction also covers the tree lights in Vancouver Velocity. MKTV also keeps its theater lighting after returning from VS races. On Linux, select FSR 3 or 4 on the FSR page. Settings shows the fallback and the last method reported by the game.
- **Camera selector:** Each local player starts in Third Person. Open kart stats or pause and tilt the right stick left or right to select Third Person, First Person (Vehicle), or First Person (Character). On a sideways Joy-Con, press the stick to advance to the next view. Clicking a player's Camera panel also advances that player's view.
- **Split-screen** automatically [adapts rendering](docs/en/log/performance.md#local-split-screen) to the number of local players and the 60 FPS setting. To see each camera’s average update rate and target, enable **Interface → Show FPS** before the race.
- **Frame skipping** reuses rendered views when a solo or split-screen race falls behind. It can detect alternating slow and fast frames, such as 23 ms and 17 ms. Turn it on under **F1 → Settings → Advanced**. It defaults to Off.
- **Native F1:** choose a monitor, presentation mode and audio device. In the launcher, turn on the experimental 5.1 Surround switch under Settings → Audio. The original stereo renderer is the default and the fallback if six channels are unavailable. F1 also offers Auto, which requests 5.1 when SDL reports at least six channels. Close the game and reopen it from the launcher to apply these preferences, anisotropic filtering or mod variant changes. Interface also offers reduced menu motion.
- **Fullscreen:** the idle mouse pointer hides by default. Change this under F1 → Settings → Display.
- **Course music:** turn it off in Audio settings to mute track and Super Star music while keeping sound effects.
- **Controllers:** SDL gamepads, keyboard, Switch Pro Controller and Joy-Cons, with HD Rumble, motion steering and local split-screen. On Windows, press the red SYNC button on a new Wii Remote or Wii U Pro Controller, then choose **Settings → Launcher settings → Pair controller**. Rumble is disabled on both models. Release any buttons held during reconnection before pressing them again. For a [Wii Remote Plus](docs/en/log/controllers.md#wii-remote-plus), hold it sideways with the D-pad on the left. Use 2 to confirm and 1 to go back. Shared menu buttons follow Player 1’s Xbox or PlayStation controller automatically. You can also select a button family in Controls without changing the bindings. Clicking the title screen keeps the controller assigned to player 1. See the [controller guide](docs/en/GUIDE.md#controllers) for motion steering with Steam Input on Windows. The in-game settings menu offers four native themes and L/R section switching. Native F1 actions have a white gradient that turns gold at the center on selection. The category selector is taller than the options below it. F1 includes stick calibration, a Player 1 camera selector, frame rates and three mod presets. Open **F1 → Mods** to toggle installed RomFS mods, change their order and see which takes priority for shared files. **F1 → Quit** can restart the game, return to an open launcher or close both windows. Home/Guide opens settings by default. Turn off **Home opens settings** under Controls to leave it to the system. Back + Start and F1 still work. Switching from gamepad to keyboard during menu navigation no longer triggers an ImGui key assertion.
- **Extra content:** optional Booster Course Pass DLC and an experimental CTGP Deluxe course pack, both from your own files, plus RomFS mods you install yourself (textures, models, music). The launcher defaults to 16 additional CTGP cups with localized course names and console labels.
- **DSU:** XInput users can add motion from one local DSU server. See the [controller guide](docs/en/GUIDE.md#controllers).

Since 0.8.0, the launcher reports the actual and expected DLC file sizes or flag a SHA-256 mismatch when the sizes agree.

## Download

| Platform | Package |
| --- | --- |
| Windows x64 | [Installer](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-setup.exe) · [Portable ZIP](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-windows-x64-portable.zip) |
| Linux amd64 (experimental) | [AppImage](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.AppImage) · [tar.gz](https://github.com/Vnnc1/MK8-online/releases/download/v0.8.1/MK8-online-0.8.1-linux-x86_64.tar.gz) · [Linux guide](docs/en/LINUX.md) |

[Public release 0.8.1](https://github.com/Vnnc1/MK8-online/releases/tag/v0.8.1) · [0.8.1 release notes](docs/releases/0.8.1.md) · [All releases](https://github.com/Vnnc1/MK8-online/releases)

Since 0.8.0, on Ubuntu 24.04, **Prepare game** can ask the desktop to authorize installing missing packages. Preparation resumes after the checks pass.

On Linux without Python 3.12, the 0.8.0 launcher installs its private interpreter without the optional symbolic links that blocked setup in 0.7.1.

**Development builds** fix an intermittent startup problem that could leave the launcher blank or unresponsive, especially on Ubuntu. This fix requires no game rebuild.

If the installer finds a different AppImage with the same name, it shows the path and leaves the file untouched. Choose another program folder. An identical copy can be reused.

**Steam Deck (new, in testing):** in Desktop Mode, open the AppImage and accept creating the Ubuntu environment; it prepares everything itself and adds a **MK8-online — Play** entry to add to Steam for Game Mode. [Step by step](docs/en/LINUX.md#steam-deck-ubuntu-via-distrobox)

On Bazzite and other OSTree systems with Distrobox, the development package offers the Ubuntu environment even when the launcher can already open on the host.

## Requirements

- Windows x64 with WebView2, or Linux amd64 ([details](docs/en/LINUX.md))
- A GPU and driver with **Vulkan 1.3** or newer
- Your own base game, **4.0.1 update** and `prod.keys`
- About **28 GiB** of free disk space (SSD recommended) and an internet connection for the first setup
  - After a successful full build, the launcher checks older `game-data` mirrors and removes verified duplicates. Hard links can make folder totals overstate disk usage. Keep the active folder even if another one looks newer.

## Quick start

The launcher saves your package and key paths automatically in **Game files**.

1. Run the installer and choose the application and data folders. No administrator rights are needed.
2. In **Install → Game files**, choose **Game packages** to extract your base game and 4.0.1 update with your console keys, or **Already extracted folder** to use a folder the launcher checks for the executable, assets and 4.0.1 metadata.
3. Choose **Prepare game**. It downloads any missing tools and builds the game in one operation. The first build takes around 30 minutes. A new package import also serves as the game's playable asset folder.
4. Create a Mii or import a saved `.charinfo` in **Mii profile**. **Start game** uses the server you selected on **Play**. Sign in under **Online → Infinity** or **Online → Rustendo**. For local play, select **Start offline** from the arrow. Opening a saved profile with the parts library installed prepares missing game models automatically. If the game was running during Mii model preparation, close it and reopen **Mii profile** to retry. If the 3D preview is unavailable, you can still edit and save using the numbered options.

If you select an already extracted game folder, use one with the 4.0.1 update applied. The launcher checks its `control.nacp` before preparing the build.

After a successful package build, the launcher selects `imports/mk8-4.0.1/extracted` in your data folder for future rebuilds. Keep that folder. You can remove local copies of the base and update packages if you have backups. Installed DLC is reused separately from `dlc`. Keep the DLC package and keys backed up for a fresh import or repair.

If you prepared the game before the [5–8 player VS Race fix](docs/en/log/controllers.md), run **Prepare game** again to update the game library. The fix keeps players five through eight registered between races and prevents a crash when quitting from pause.

Under **Settings → In-game settings → Controls**, adjust the stick dead zone and rumble intensity or select a binding and press the new input.
In the keyboard dialog, **Tab** moves between buttons and **Esc** cancels. Choose **Bind Tab** to assign that key. Play uses your last saved settings and offers a link to review any edits.
Under **Image**, preview bloom on N64 Rainbow Road or enable 60 FPS for three to eight local players. 0.8.0 also offers **Experimental → 5–8 player local split-screen**. Save the setting and restart the game. This mode enables parallel draw recording by default on compatible configurations. See the [graphics guide](docs/en/GUIDE.md#graphics).
With 60 FPS enabled, three- and four-player races automatically send smaller batches of work to the GPU. You can leave the experimental submission option off.
Launcher game settings include short descriptions, lock while the game runs, and refresh from the game when it closes. To delete a saved Mii, select it in **Mii Profile** and confirm using the trash button.

Bring existing 4.0.1 progress over with **Play → Saves → Import save**. Choose the regular game or CTGP Deluxe. [Save import guide](docs/en/GUIDE.md#importing-save-data)

Use **Play → Additional Content** to import and enable Booster Course Pass or CTGP Deluxe, import console fonts, or install and manage RomFS mods. In **RomFS mods → Browse GameBanana**, search by title, browse categories and download files. Choose **Install from file** for ZIP, RAR or 7Z mods. For collections, select the folders to install. Search installed mods by name or select **Enabled only**. [Mod guide](docs/en/GUIDE.md#romfs-mods)

On this development branch, prepare the game once. To apply the latest selector and minimap fixes to an existing build, choose **Install → Update build**. Open **Play → Additional content → RomFS mods**. Under **Use as**, choose [Variant](docs/en/GUIDE.md#native-cosmetic-variants) to keep a driver or part alongside the original. The selector recognizes all eight numbered DLC drivers. When several drivers share one mod, choose which ones to show and edit their names under **Drivers in this pack**. The selector reads matching portraits from PNGs and the pack’s menu archives. Use **Add-on** for separate artwork or voice packs. Enable the packs and restart the game to apply changes.

In multiplayer, your variants stay on your PC. Other players receive the original driver and part IDs. Infinity and Rustendo support is experimental.

The Linux packages include the Booster Course Pass importer and its .NET runtime. If an earlier development build asks for the .NET 10 SDK during import, open the corrected launcher with your existing data folder and retry.

Reimport an existing CTGP Deluxe pack to pick up the 0.7.1 course audio fixes, including the assigned soundtracks for courses that reuse the original game's music. Your CTGP save stays in place.
After a mod-related startup crash, the launcher checks which mods reproduce the crash and shows what it disabled. [RomFS mod recovery](docs/en/GUIDE.md#romfs-mods)
CTGP Deluxe works offline only.

If an installed Booster Course Pass fails verification, turn it off under **Play → Additional Content** to play the base game while you repair the import.

**Settings → Audio → Movie audio** enables the soundtrack embedded in the base-game credits.

**Using the Windows Portable ZIP?** Extract it into a writable folder and open `Launcher.exe`. Under **Support → Portable mode**, you can find the folder to move and see where your saves live. [Portable mode guide](docs/en/GUIDE.md#updating-portable-mode-and-uninstalling)

**Upgrading?** Use **Support → Update now** for an installed copy or **Download portable ZIP** for a Windows portable copy. Keep your data folder, then run **Update the build** if the launcher asks. It reuses a compatible game library or runs a full build automatically. If the wrench entry is missing with a custom CTGP menu, open **Install → Prepare game → Tools**. The [user guide](docs/en/GUIDE.md) covers graphics, controllers, online play, DLC, CTGP, portable mode and troubleshooting.

**Internal resolution.** At 2×, the game renders at 3840×2160 even in a 1080p window. The last session in Settings shows the input and output sizes of the final display pass.

## Project status

MK8-online is a **public test**. It reaches the menu and completes full cups, and online races have been played, but it has known defects and is **not qualified**: `gameplay_verified` and `multiplayer_verified` remain `false`. On the reference PC (RX 580), measured race sections hold around 60 FPS. First-use shader stutters and VRAM growth between courses are still open.

[Current status](docs/en/STATUS.md) · [Roadmap](docs/en/ROADMAP.md)

## Contributing

The project credits are at the bottom of **Support**.

Review the ZIP before sharing it. Since 0.8.0, reports include CTGP and FSR installation logs when available. On Linux, Python 3 can create the report if `bsdtar` is missing.

Enabling F10 screenshots affects one game session. When you create a report, you can leave its screenshots out of the ZIP. Support shows how many images the latest ZIP contains.

To investigate a recurring problem, choose a profile under **Support → Debug mode** before starting the game. It applies to one launch. On supported builds, press **F10** when you see the problem and wait five seconds before creating the report. Debug mode also logs the first qualifying frame hitch automatically, without an image.

Attach a diagnostic ZIP from **Support → Create report** when reporting a bug. If the game freezes, leave it open while creating the ZIP so the launcher can request a thread snapshot ([how to report](docs/en/GUIDE.md#reporting-a-problem)). To build from source or send changes, read [CONTRIBUTING.md](CONTRIBUTING.md). AI agents should also follow [AGENTS.md](AGENTS.md).

Since 0.8.0, the launcher identifies Intel Vulkan access violations when the crash log places the faulting instruction in `igvk64.dll`.

## Credits and license

**MK8-online is created and maintained by RatOne.** The translation and runtime foundation comes from **SMM2Recomp** and **LASRecomp**, with additional credited work from other projects and contributors. Upstream authors keep credit and ownership of their contributions. The Mii creator draws faces with [FFL.js](https://github.com/ariankordi/FFL.js) (AGPL-3.0). See [third-party sources and licenses](docs/en/THIRD_PARTY.md) and [docs/licenses](docs/licenses).

Project code is licensed under **[GPL-3.0-or-later](LICENSE)**. Dependencies keep their own licenses: the SMM2Recomp snapshot includes GPLv3, LASRecomp includes MIT notices, and the setup carries FFmpeg (LGPL 2.1), with its source attached to each release. The license grants no rights to Nintendo's game code, assets or trademarks.

MK8-online is an independent community project. It is not affiliated with or endorsed by Nintendo or Valve. Mario Kart and related names belong to their respective owners.
