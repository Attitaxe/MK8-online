# User guide

[Home](../../README.md) · **English** · [Português (Brasil)](../pt-BR/GUIDE.md)

New here? [Download the launcher](../../README.md#download) or start with the [Linux instructions](LINUX.md). This guide also covers features in `fix-chore` that came after the 0.8.1 public test. See the [technical status](STATUS.md) for what’s been tested.

- **Get started** — [Requirements](#requirements) · [Install and play](#install-and-play) · [Mii](#mii) · [Saves](#importing-save-data) · [Updates and portable mode](#updating-portable-mode-and-uninstalling)
- **Settings** — [Graphics](#graphics) · [Controllers](#controllers) · [F1 menu and audio](#in-game-menu-and-settings) · [Discord](#discord-rich-presence)
- **Multiplayer** — [Choose a server](#which-server-to-use) · [Infinity](#infinity-account) · [Rustendo](#rustendo-account) · [Steam and LAN](#steam-rooms-with-friends)
- **Extra content** — [DLC](#booster-course-pass-dlc) · [CTGP Deluxe](#ctgp-deluxe-course-pack) · [Mods](#romfs-mods) · [Variants](#native-cosmetic-variants) · [Fonts](#console-fonts)
- **Help** — [Troubleshooting](#troubleshooting) · [Report a problem](#reporting-a-problem)

## Requirements

- **Windows x64** with WebView2. The launcher installs its own private **Python 3.12 x64**.
- **Linux amd64 (experimental)** with the libraries in the [Linux guide](LINUX.md). The launcher can download a private Python 3.12 if needed.
- A GPU and driver exposing **Vulkan 1.3 or newer**. No general minimum CPU/GPU specification has been qualified.
- Your own base game, the **4.0.1 update** and `prod.keys` from your console, or a supported extracted game folder.
- About **28 GiB free** for extraction and preparation (including a 4 GiB safety reserve), plus room for tools and caches. An SSD is recommended.
- Internet for the first tool download (about 0.4 GiB) and for updates.
- **For Miis:** the creator downloads `AFLResHigh_2_3.dat` on first use (see [Mii](#mii)).
- **For Steam rooms:** Steam signed in, plus a compatible 64-bit Steamworks DLL from a game you have installed (see [Steam rooms](#steam-rooms-with-friends)). No Valve file is bundled.

## Install and play

1. On Windows, [download the installer](../../README.md#download) and choose the application and data folders. Installation is per user and needs no administrator rights. For other packages, follow the [portable ZIP](#updating-portable-mode-and-uninstalling) or [Linux](LINUX.md) instructions.
2. In **Install → Game files**, select the base game and the 4.0.1 update. The launcher finds keys next to the game, or you can select your own. You can also add an optional Booster Course Pass NSP/NSZ here.
3. Choose **Prepare game**. The launcher downloads missing tools, builds the game and imports any selected DLC. A clean build takes around 30 minutes. If preparation stops, **Try again** reuses finished work.
4. In **Mii profile**, [create or import a Mii](#mii) and wait for the models to finish preparing.
5. For a local game, open **Play** and choose **Start offline** from the arrow next to **Start game**. For online play, choose [Infinity](#infinity-account) or [Rustendo](#rustendo-account), then **Start game**. Sign in under **Online** if prompted.

**Stop game** asks the game to close normally. The launcher opens on **Play** next time if the build is current.

**Already extracted folder.** Select the parent folder containing `exefs`, `romfs` and `control.nacp` (or `control/control.nacp`). The launcher displays what it finds for the executable, `romfs/Course` and the version read from `control.nacp` before you build. Extract the game with the 4.0.1 update applied. The launcher uses system fonts when no console font folder is configured.

**Game packages.** Select the base game and the 4.0.1 update, plus `prod.keys` if the launcher needs them. The launcher extracts the files during preparation. Direct NSP/NSZ import accepts two verified variants of the base program. The active profile is 4.0.1 AArch64; other game versions and XCI/XCZ import are not validated.

**Data folder.** Windows installations default to `%LOCALAPPDATA%\MK8-online`. Updates and uninstallation preserve it. See [portable storage](#updating-portable-mode-and-uninstalling) and [Linux storage](LINUX.md#install) for other packages.

**Language:** the launcher and installer offer English, Português (Brasil) and Español (**Language / Idioma**). The game's language is set separately, in **Play → Language**.

**Install → Prepare game → Tools** shows tool progress and logs and lets you install tools separately. On Windows, CPython comes from the pinned official NuGet package. The launcher verifies the archive and dependency hashes and tries a second source if the pinned Zig download fails on Windows. Keep your antivirus enabled.

## Discord Rich Presence

Discord Rich Presence is on by default: while you play, Discord shows **Playing MK8 Online** with the project icon, the game title and elapsed time. To hide it, turn off **Discord Rich Presence** under **Settings → Launcher settings**. Changes apply the next time you start the game. Open Discord desktop and allow activity sharing. If the switch is unavailable, `MK8_DISCORD_APP_ID` was set to `0` or to an invalid value.

## Updating, portable mode and uninstalling

**Updating:** use **Support → Update now** for an installed copy. Your data folder and saves are kept. Updating the launcher does not update the game: the game is rebuilt from your files by each launcher version. Until you choose **Update build** under **Prepare game**, only **Install** and **Support** stay open and the game does not start. The update installs any missing tools and updates the runtime. A compatible game library is reused. The launcher does a full preparation when the library or its build receipt is missing or incompatible. A full preparation records compatibility for later updates.

**Direct play:** `Launcher.exe --play` starts an already prepared solo game without the launcher window. Add `--data-dir "D:\MK8\data"` to select existing data. It still validates files, Vulkan and resource locks, but does not install tools or build the game. Errors return a nonzero exit code. Steam rooms still need the launcher.

**Start with the Windows Portable ZIP.** Extract `MK8-online-<version>-windows-x64-portable.zip` (`MK8-online-<version>-portable.zip` through 0.6.4) to a writable folder before opening `Launcher.exe`. The included `portable.txt` enables portable mode. On first launch, it creates `portable/` beside the executable for the launcher files, tools, and game data. Saves and settings live in `portable/data/` by default. Open the launcher from the same extracted folder each time. A separate installed copy keeps its own data.

**Update a Windows portable copy.** Keep `portable.txt` and `portable/` in place. The folder contains your saves, settings and builds.

- **Through 0.8.1** — Choose **Support → Download portable ZIP** or [download the new ZIP](https://github.com/Vnnc1/MK8-online/releases). Close the game and launcher and replace only `Launcher.exe` with the copy from the new ZIP.
- **When Update now is available** — In **Support**, choose **Update now**. The launcher verifies the ZIP against the release checksum, replaces its files and reopens. It restores the previous launcher if the new one fails to open.

After either update, choose **Update build** if prompted.

**Move or back up a portable copy.** Open the launcher once before moving it. In **Support → Portable mode**, choose **Open portable folder**. Close the game and launcher, then copy or move the whole folder, including `Launcher.exe`, `portable.txt`, and `portable/`. Restart from the new location to repair internal paths and the Python environment. The launcher keeps the previous metadata in `portable/.relocation-backups/`. Update any desktop or Steam shortcuts to point to the new executable. Files selected outside `portable/` stay at their original paths. If you use `--data-dir` outside the portable folder, back up that folder separately and keep the shortcut pointed to it.

**Disk usage on Windows.** On `fix-chore`, a fresh import of the base game and 4.0.1 update stores the playable assets once, in `portable/data/imports/mk8-4.0.1/extracted/romfs` when using the default portable data folder. One NTFS installation used **12.83 GiB on disk** after preparation. Adding the file sizes by path gave **12.93 GiB**. This includes the launcher, tools and build caches, with the source packages stored elsewhere and no DLC installed. Allow the 28 GiB of free space listed above for extraction and preparation.

**Existing installations.** You can keep playing without reimporting. Older installs can show a RomFS under both `imports` and `game-data`. In our previous measurement, those paths shared 11.31 GiB of game assets through NTFS hard links. Keep both folders. When copying an older install to another drive, use a tool that preserves hard links to avoid duplicating the assets.

After an update, completing **Install → Prepare game → Tools** removes recognized obsolete tool versions once the active tools pass verification. Keep the active tools for repairs and rebuilds.

**Uninstalling:** run **Uninstall.exe** next to **Launcher.exe**. By default it keeps saves, Miis, settings and the prepared game; select the same data folder when reinstalling to use them again. Full removal shows the data location and asks for confirmation.

## Importing save data

Close the game and open **Play → Saves → Import save**. Choose the extracted Mario Kart 8 Deluxe 4.0.1 account save folder that directly contains `userdata.dat`. For a ZIP backup, extract it first. Choose **Regular game** or **CTGP Deluxe**, then confirm. The launcher copies the validated progress file and any supported ghost index, ghost files and MKTV replays in that folder. The existing save for the selected mode is replaced as a set.

In **Play → Saves**, **Open active saves** opens the live data used by the game. **Open import backups** opens the snapshots saved before an import replaces an existing save in the chosen mode.

If that mode already has a save, the launcher shows the backup location under `save-backups` in the data folder. To restore a compatible backup, import that folder into the same mode. For manual recovery, close the game and launcher, move the current `save_0` aside and copy the backup in as `save_0`. Use `user-no-mii/save` for Regular or `user-no-mii/save-ctgp` for CTGP.

Imports accept the 4.0.1 save format. An emulator can write a different format when it runs an older game version. Before exporting from a game running 4.0.1, check that it shows the progress you want to import.

## Mii

1. Open **Mii profile** and wait for the first library download. The creator fetches `AFLResHigh_2_3.dat` from an Internet Archive copy of the former Miitomo CDN, checks the ZIP and library by size and SHA-256, and caches it in your data folder for offline use. To use a file you already have, expand **Use a local file**, then **Browse** and **Use**.
2. Type a name (1–10 characters) and choose **Create Mii**. Go through the tabs and pick options; each button previews your Mii with that option. **Body** has type, height, build and favourite colour.
3. Choose **Save Mii**. The launcher prepares the in-game Mii models the first time; **Play** shows progress and unlocks when it finishes.

To move a Mii between builds or PCs, select it under **Mii profile**, save any edits and choose **Export .charinfo**. In the other launcher, choose **Import Switch Mii (.charinfo)** and open the saved file. The imported Mii becomes active. If it already exists, select it in your list.

Solo and Steam rooms use the active Mii. You can keep several Miis and switch between them at the top of the screen. **Mii profile** in the in-game **F1** menu brings this screen forward. Without the library, options stay numbered and faces are not drawn.

If the 3D preview is unavailable, you can still edit and save using the numbered options. On Linux, if the WebKit page crashes, the launcher reloads once with WebGL off for that session. Unsaved edits may be lost. If the game was open while preparing the Mii, close the game and reopen **Mii profile** to retry.

To read your own amiibo `.bin` files, open the game's **amiibo** screen and choose **Scan amiibo (F2)**. Pick one file or a folder. Racing Suits unlocked in this menu are stored in the game's save.

## Graphics

Open **Settings → In-game settings → Image**. Original 16:9 is the default. Select Menu theme, Aspect ratio or Bloom for an in-game screenshot.

**Internal resolution** controls how many pixels the game draws. At 2×, it renders at 3840×2160 even in a 1080p window. Check the last session in Settings to see the input and output sizes.

**Upscaling:** choose a lower internal resolution such as **75%**, then a method:

| Method | Availability |
| --- | --- |
| Bilinear, FSR 1 | Built in |
| FSR 3.1.6 | Optional component |
| FSR 4.1.2 | Optional component, compatible RDNA 4 GPUs |
| DLSS Super Resolution | Optional component, compatible RTX GPUs |

Optional components are downloaded from the vendor after you accept their terms in the launcher. The panel shows the method and dimensions reported by the game; actual input dimensions can be rounded to fit the game's render targets. If a provider is rejected, the game falls back to built-in scaling. In game, **F1 → Settings → Graphics** lists the same methods; reopen the game through the launcher to load a different temporal provider.

On Linux, the temporal upscalers and FSR 3 frame generation are built on your PC from the vendor SDK on the launcher's **FSR** page after you accept the license. Open that page from the sidebar or the link below the upscaler in Video settings, then select **Upscaling → Version**. To test temporal upscaling by itself, turn **Frame generation** off and restart the game.

**Aspect ratio:** Original 16:9, Stretch, or **Ultrawide (experimental)**. On Windows, Ultrawide shows more of the course between 16:9 and 32:9 and keeps the HUD proportional. With one local driver, it supports Time Trial, Grand Prix, local VS with or without teams, all five local battle modes and online Worldwide VS. Spectating, split-screen and replays keep their 16:9 framing. Click **Save settings** before starting the game.

**Driving camera distance:** 75% to 150% (100% is the original). It moves the forward and rear driving cameras in those same races. The opening close-up keeps its original distance.

**5–8 player local split-screen** is off by default. Enable it under **Experimental**, save and restart the game. Choose the player count in Multiplayer. This setting affects local play only.

On `fix-chore`, run **Prepare game** again if your build predates the [5–8 player VS fix](log/controllers.md). This keeps players five through eight registered between races and fixes a crash when quitting from pause after a course change.

**60 FPS in 3–8 player split-screen** controls how often each view updates. With the default setting off, each view targets 30 FPS. Races with five to eight players alternate between views 1–4 and 5–8. Enabling 60 FPS targets an update for every view on every frame and increases GPU load. Adaptive frame skipping can still reduce that rate under load.

With 60 FPS enabled, three- and four-player races automatically submit work every 300 draws so the GPU can start earlier. The 5–8 player mode already uses these batches. Leave the experimental option off for automatic selection. Enabling it forces batching even in menus and solo play.

**Graphics quality:** at the top of Video. **Original** is the game as it is (the default). **Medium** draws the game at 75% of the screen and **Light** at 50%, enlarged with AMD FSR 1; the window, fullscreen and the screen's resolution stay as they are. In 0.8.1, which drew fewer pixels at 75%, Medium took a race on an Intel UHD 620 from 38 to 57 FPS; smaller shadows or Bloom off changed nothing there. Both enable adaptive frame skipping. When the PC falls behind, each camera may update half as often to help maintain game speed. Light also turns Bloom off. Karts, items and the HUD are drawn as always. Changing one of those options by hand shows **Custom**. Click **Save settings** before starting the game.

**Bloom:** on by default. Turning it off removes the glow around bright surfaces while the lights themselves stay lit.

**Frame generation (experimental, off by default):** interpolates one image between rendered frames. This increases the output rate without speeding up the simulation. It needs a high-refresh display and GPU headroom, and does not remove shader stutters.

**FPS counter:** shows game FPS, output FPS and milliseconds per game frame.

Turn on **F1 → Settings → Interface → Show FPS** before starting a race. **Per player** shows the average camera updates per second across occupied views and the target. For example, **30.0 / 60 Hz** means about 30 updates per second per camera with a target of 60. Generated frames do not count. During local multiplayer F1 opens the regular pause menu. Advanced also shows the rate when available, or a dash without a recent sample. Rebuild the game if your previous build predates this counter. The Support log estimates game speed from frame times.

## Controllers

SDL-compatible controllers, the keyboard and Switch controllers are supported. Steam Input can stay enabled for Spacewar when playing solo or in a Steam room; an idle virtual Steam controller leaves the player slot free for a physical controller detected through Windows GameInput.

**Wii controllers on Windows (development builds).** Press the controller’s red **SYNC** button, then choose **Settings → Launcher settings → Pair controller**. Rumble is disabled on Wii Remote and Wii U Pro Controller. Release any buttons held during reconnection before pressing them again. Hold the [Wii Remote Plus](log/controllers.md#wii-remote-plus) sideways with the D-pad on the left. Press **2** to confirm and **1** to go back.

Under **Controls → Stick dead zone**, choose 0–50% to ignore small movements near the center of both sticks. The setting applies to all controllers and defaults to 10%. You can change it in the launcher or in the F1 menu during play.

**Choosing player 1:** at the title screen, press a button on the controller you want. A mouse click keeps the current player 1 controller. If player 1 has no controller, a click selects the keyboard. Press a key such as **K** or tap the touchscreen to choose the keyboard explicitly. Press **SL** or **SR** for a sideways Joy-Con. With one left and one right Joy-Con, a face button selects the pair; with several halves connected, hold **L** on the left half and **R** on the right half you want to pair, then release both. Return to the title to choose again.

**Adding players:** on the way to character selection, **Controller assignment** highlights the first empty slot. Press **L + R** on a controller, **SL + SR** on a sideways Joy-Con, or **Enter** on an available keyboard to join. **Cancel**, **Esc** or P1's Back button cancels; when everyone has joined, P1 confirms with **OK**. With five to eight players, the screen opens on the first visit from the title even when every controller is already connected: P1 stays, and the other players join again in the order they press **L + R**. Return to the title to choose the order again.

**Reassigning:** at character selection with two to four local players, press **+** on P1's controller (or the mapped Start key, or click **−/+**) to open the controller menu. Select a row to assign a spare controller or swap two players, then **Apply**.

**Keyboard Splitter on Windows:** MK8-online has one native keyboard slot. If a key moves two players, open the controller menu at character selection and choose **Clear all**. Press the mapped **L + R** on each of the two virtual controllers, in player order, then choose **Apply**. This removes the native keyboard assignment, so only the virtual controllers send input to those players.

**Splitting a pair of Joy-Cons:** in the controller menu, select the player who will receive a half and hold **SL + SR** on that Joy-Con. **Apply** splits the pair and **Cancel** keeps it. Each half then controls its own player. A Pro Controller and the keyboard can be mixed with Joy-Cons in any order.

**Disconnects:** in a local split-screen race, a disconnected player's controls go neutral and others keep racing. An identifiable controller returns to its slot on reconnect.

In an active solo race, if the only assigned controller disconnects, you can reconnect it wirelessly or connect a different controller to take over Player 1. This also works when USB and Bluetooth report different device identities. Explicit player assignments and paired Joy-Cons retain their reservations.

**HD Rumble** works on the original Switch Pro Controller, individual Joy-Cons and one identifiable pair of official Bluetooth Joy-Cons. Windows also has an optional USB mode for DualSense controllers. Other controllers use standard SDL rumble.

The analog stick dead zone defaults to 10%. **Rumble intensity** defaults to 25% for standard rumble and Nintendo controllers, and 50% for DualSense HD over USB. A saved slider value applies to all players, including when you change modes. Set it to 0% to mute all controllers. Earlier On and Off selections carry over to 100% and 0%.

**DualSense HD Rumble over USB (Windows)**

DualSense HD Rumble is off by default. The launcher downloads the library only after you enable it.

1. Connect the DualSense with a USB data cable. Keep its playback device enabled in Windows. Leave your usual speakers or headphones selected for game audio.
2. In **Settings → In-game settings → Controls**, turn on **DualSense HD Rumble (USB)**, save and start the game. If you enable it in **F1 → Controls** during play and see **Pending**, close the menu to save. Choose **F1 → Quit → Return to Launcher**, then start the game again. **Restart Game** stays in the same process and leaves setup pending.
3. On the first enabled start, the launcher downloads [RenHDrum 0.8.0](THIRD_PARTY.md) from GitHub (about 1 MB) and verifies its size and SHA-256. It reuses the verified copy offline and across game rebuilds. The launcher can stay open.

**Pending** and **Setup failed** both keep standard rumble at its usual 25% default. **On** means the launcher verified RenHDrum for this session. The default then becomes 50% for DualSense USB HD. A saved slider value, including 0%, always takes priority. If setup fails, leave the option selected, quit to desktop and start the game through the launcher with internet access to retry. Once the library is loaded, switch HD off and on in F1 to compare both modes during the same session. Turning it off leaves the cache in place.

If you only feel standard rumble, check that the cable carries data, Windows exposes the controller's four-channel 48 kHz audio device and a remapper or Steam Input is not hiding the physical controller. Check **Rumble intensity** and look for `[RenHDrum] DualSense USB ready` in `game.log`. If the launcher option is disabled, update the Windows game build. Bluetooth uses standard rumble. This mode sends vibration to the grips only and leaves the controller speaker and adaptive triggers alone.

**Motion steering:** connect a controller that exposes a gyroscope and accelerometer to SDL. In the race pause menu, press **Y** to enable **Tilt Controls**, then hold the controller like a steering wheel.

For an XInput controller with a local Cemuhook/DSU server, keep your existing button mapping. Close the launcher, set `MK8_DSU=1:0` in its environment and reopen it. This pairs player 1 with server slot 0 at `127.0.0.1:26760`. The format is `player:slot[:port]` with one player from 1–4 and one slot from 0–3. Enable **Tilt Controls** as above. Native SDL sensors and Steam motion take priority. Remove the variable and restart to disable DSU.

On Windows, the game can read motion from one Bluetooth Switch Pro Controller while Steam Input handles its buttons and sticks. The motion reader starts automatically. If the controller disconnects, reconnect it through Bluetooth to resume steering. If motion is unavailable with your setup, you can select **Disable Steam Input** in the game's **Properties → Controller** in Steam and restart to use the native controller. [Steam Input report #164](https://github.com/Vnnc1/MK8-online/issues/164)

## In-game menu and settings

Native is the default in-game menu theme. Neon pairs violet with teal, Glacier uses ice blue, and Ember pairs copper with burgundy. All three use the game’s panels and cursors. In-game notices follow the selected colors.

Open the menu with **Home/Guide**, **Back + Start**, **F1** or the wrench. If Home should stay with the system (on Steam it opens Steam's own menu, for example to quit the game), turn off **Controls → Home opens settings**; Back + Start still opens the menu. In **Settings → Interface → Menu theme**, use left and right to try the colors. The shoulder buttons (L/R or LB/RB) switch sections. B goes back one level. You can also choose a theme under **Settings → Video** in the launcher.

**Resume** returns directly to the game. **Online** shows the current session and launcher shortcuts when available. **Settings** groups options under Quick settings, Display, Graphics, Audio, Controls, Gameplay, Interface and Advanced. Changes save automatically. Some settings take effect on restart. In **Quit**, choose **Restart Game** to restart in place. If the launcher is open, **Return to Launcher** closes just the game and **Quit to Desktop** closes both windows.

**Mods → Mod presets** saves order and enabled states in three local slots. Choose a slot, optionally enter a preset name and confirm **Save current setup**. A preset always includes the full list, even during a search. **Load preset** requires the same installed mod folder IDs. Adding or removing a mod prevents loading and leaves the current setup intact. Presets contain no mod files.

**F1 → Mods** lists installed mods in load order. Search by name, author or category. Open a mod and select its name to enable or disable it. Press left or right on **Load order** to move it in the full list, even when searching. When two enabled mods replace the same file, the later one wins. Save your progress and return to the list. For ordinary replacements, confirm **Restart the game to apply**. If you see **Variant changes**, close the game and reopen it from the launcher to refresh the selector. This also applies to presets that change variants. Variants are excluded from shared-file conflicts. Install or remove mods in **Play → Additional content** in the launcher.

The main menu's **Info** button opens a local **How to Play** window covering controls, drifting, items, assists and modes. Close it with **Back to game** or Esc.

In the launcher, **In-game settings** covers video, audio, button icons, and input bindings. Select a binding and press the new input on the corresponding device. **Launcher settings** lets you change the color scheme or enable **Rounded corners**. In-game settings share `user-no-mii/mk8d.ini` with the F1 menu. **Play → Language** offers separate choices for Spanish (Spain), Spanish (Latin America), and Portuguese (Portugal). **Save settings** applies changes on the next start. **Reload from game** reads values saved by the F1 menu. Settings cannot be saved while the game or a preparation is using the data.

To rebind a key, open **Settings → In-game settings → Controls** in the launcher and select a binding. On `fix-chore`, **Tab** moves between buttons and **Esc** cancels. Choose **Bind Tab** to assign that key.

In native **F1 → Settings**, choose the monitor and presentation mode under **Display** and the output under **Audio**. Close the game and reopen it from the launcher to apply these preferences and **Graphics → Anisotropic filtering**. Monitor numbers follow SDL enumeration and can change on reconnection. Audio devices with identical names share an entry. If a selected output is unavailable, the game tries the system default. Automatic presentation prefers Mailbox. VSync uses FIFO. Immediate can tear. Unsupported explicit modes fall back to FIFO. `LARECOMP_VK_PRESENT` takes precedence.

- In the launcher, **Settings → In-game settings → Audio → Movie audio** enables the soundtrack in the base game’s credits.
- **Audio → Course music** — Turn this off to mute track and Super Star music while keeping sound effects.
- **Audio → Audio Output** — Stereo is the default. The experimental 5.1 mode falls back to stereo when six channels are unavailable. **Auto** requests 5.1 if SDL reports at least six channels. Reopen the game from the launcher to apply your choice.
- **Advanced → Frame skipping** — Turn this on to reuse previously drawn views when a solo or split-screen race falls behind. It’s off by default.

To change the camera for one player, open kart stats or pause, then tilt that player’s right stick left or right. Choose third person (default) or first person from the vehicle or character. Click the player’s camera panel or press the stick on a sideways Joy-Con to cycle through views.

Under **Controls → Calibrate sticks**, release both sticks on the first gamepad and select **Start**. A paired set of Joy-Cons counts as one gamepad. After half a second the game samples peak radial drift for two seconds, rounds up and adds one percentage point. Select **Apply** to set the shared dead zone for all gamepads. Retry if the result exceeds 50% or there were too few samples.

**Gameplay → P1 camera** shares the first player's pause-menu view for this session. **Advanced** shows rendered FPS, mean frame time and output FPS including generated frames. An active provider takes priority over built-in 120 FPS interpolation. When the provider cannot report its output, **Submitted frames** shows how many frames the game sent to it. These readings refresh once per second with the menu open and do not measure simulation speed.

**Controls → Controller test** shows buttons, triggers and sticks on the first SDL gamepad. Inputs still navigate the menu. **Interface → Reduce menu motion** skips F1 page slides and selection pulses.

**Display → Auto-hide cursor** is on by default. In fullscreen, the pointer hides after two seconds of inactivity. Mouse activity, opening the F1 menu, or leaving fullscreen restores it.

## Infinity account

**Online → Infinity** signs you in with Discord. Online opens on Steam: the launcher contacts Infinity only once you choose it or have an account. InfinityMP runs the official server, in São Paulo, Brazil. Report problems in the [project issues](https://github.com/Vnnc1/MK8-online/issues) and say whether you played over a direct connection or the relay.

1. Choose **Sign in with Discord** and finish in your browser. Check that the page shows the same code as the launcher.
2. Accept the rules. Signing in adds you to the Infinity Discord server, and your Discord account must be at least 7 days old.
3. Choose a gamertag if this is your first Infinity game.

After you sign in, the launcher selects the first official server with a free place and returns to **Play**, which shows the server under **Start game**. **Start game** takes your place there, or puts you in line when it is full (the button then reads **Leave the line**), and starts the game; then choose **Online Play** in the game. **Start offline**, from the arrow, needs no account.

> [!NOTE]
> If something fails online, use **Start offline** and report the problem in the [project issues](https://github.com/Vnnc1/MK8-online/issues).

To play on another server, choose **Change server**, then **Use this server**. The official servers come first; open **Community servers** for the ones other people run. The launcher remembers your choice until you sign in again.

In an Infinity session, choose **F1 → Online → Open Infinity** to see who is on the server, the rooms anyone can join with the course being raced, your own room with its Room ID, and your friends. A room for friends is listed only for who is in it. To join a race or a friend, use **Online Play** in the game. A server older than DeluxeKartMP 0.3.0 does not list its rooms there.

In a Rustendo session, **F1 → Online** shows your player name. Choose **Open Rustendo** to check your friends. Rustendo does not list rooms here.

You can only play online while you are in the Discord server. Every Infinity game on this computer shares the account, so **Sign out of Infinity** signs out of all of them. It is saved encrypted for your Windows user, or in a file only your user can read on Linux.

## Rustendo account

Rustendo is our own online server, still **experimental**: expect bugs and disconnects. Its server is in Falkenstein, Germany. You need an account at [rustendo.network](https://rustendo.network) with a confirmed email.

1. Open **Online → Rustendo** and choose **Sign in to Rustendo**. The sign-in opens in your browser; if you closed it, choose **Open the browser again**.
2. Once you are signed in, choose **Play on Rustendo**.

Your Rustendo friends show up in the game, but joining a friend's room from the friends list doesn't work yet. **Sign out of Rustendo** forgets the account on this computer. It is saved encrypted for your Windows user, or in a file only your user can read on Linux.

## Which server to use

Both servers stay open, and you can use either. The launcher measures in the background how fast each game server answers from your connection (Infinity in São Paulo, Brazil; Rustendo in Falkenstein, Germany) and recommends one: in **Online**, in the notice the first time a new launcher version opens, and as a notification when the recommendation changes. In general, players in South America do better on Infinity, and players in Europe on Rustendo; North America has no server of its own yet. A race connects the players directly, so the distance between players matters most in a race; the server's distance matters when finding and joining rooms.

The measurement only opens a connection to each game server; it sends no data about you. The launcher measures again every 30 minutes while it is open.

## Steam rooms with friends

On `fix-chore`, you can play without opening Spacewar. Turn off **Settings → Launcher settings → Steam integration**. If Steam is already connected, restart the launcher. Turn integration back on to use Steam rooms.

Each player needs their own prepared game (same 4.0.1 version and DLC setting, with CTGP Deluxe off), a Mii and Steam open. Open **Online → Steam** for invites and rooms. Steam shows the launcher as **Spacewar** (AppID 480, Steam's test app). The launcher lists marked MK8-online rooms from friends as their Steam presence becomes available. Choose **Join** or accept an invite to connect to that Steam room before its host appears in the game's LAN list.

1. As host, choose **Online → Steam → Create room**, then **Invite** next to a friend under **Steam friends**, or use **Invite through Steam**. The host's game opens and creates the LAN room.
2. **Friend:** accept the invite in the launcher (**Accept**), in Steam chat, or with **Join** under the friend's room, and choose **one or two local players**. The game opens the LAN room list and joins; with two players, the second one registers and picks a Mii first.
3. Everyone picks a character and kart; the host sets the rules.

If automatic entry stops, continue by hand: at the main menu hold **L + R** and click the **left stick** to reveal **LAN Play**. The host uses **Create Room**; guests pick the host's room in **Lobby**.

**Steam DLL:** the launcher tries the configured DLL, the data folder and the executable folder, then searches installed Steam libraries, moving to the next candidate if one cannot initialize the required interfaces. If it still reports a missing `SteamAPI_SteamFriends_v017`, set `MK8_STEAM_DLL` to the full path of a compatible `steam_api64.dll` (`libsteam_api.so` on Linux) and restart the launcher.

**Known limits:** a friend whose launcher is closed will see Steam try to open Spacewar; open the launcher and use **Join** instead. A full race between two PCs is not yet qualified, and only two players have been tested (the game supports up to 12 on LAN).

## Booster Course Pass DLC

Import it during preparation (**Game files**) or later in **Play → Additional content → Booster Course Pass**: select the Booster Course Pass v65536 NSP or NSZ (title `0100152000023001`) and, if needed, your keys, then **Import DLC NSP/NSZ…**. The importer verifies NCA hashes, the CNMT and the extracted files. A failed reinstall keeps the previous installation.

In **Play → Additional content → Booster Course Pass**, use the switch after the launcher verifies the installation. New imports start disabled. If verification fails, turn the DLC off to play the base game while you repair the import. Your files and saves stay in place. **Reinstall or select another NSP/NSZ** lets you pick a new package. The launcher replaces files after validation.

## CTGP Deluxe course pack

CTGP Deluxe 1.1.1 targets MK8 3.0.3. MK8-online adapts its course resources to 4.0.1 without running the original plugin. Compatibility is incomplete: track-specific bugs, graphical defects and performance drops remain.

1. Download CTGP Deluxe from [ctgpdx.com](https://www.ctgpdx.com/download) (personal use) and extract it.
2. **Play → Additional content → CTGP Deluxe**: choose the extracted folder (the one with `atmosphere/`) and click **Import CTGP…**. On the same disk as the data folder it takes seconds and no extra space (hard links). Choose where the courses go:
   - **16 new cups (default)** — all 64 courses on two more cup pages (L/R), with their own names, images, music and icons.
   - **Replace the base game's cups** — 48 courses, +16 with the DLC.
   - **Replace the DLC's cups** — 48 courses next to the 48 originals; needs the Booster Course Pass.
3. In **Play → Additional content → CTGP Deluxe**, turn on the switch after the launcher verifies the import. A new import starts disabled. Turn it off to play the original game. With CTGP on, the game uses its own saves, created once as a copy of yours.

When CTGP Deluxe is enabled, **Start game** opens offline and keeps your DLC setting. CTGP's own menus and random button are unavailable. Time Trial staff ghosts are the original course's. MK8-online does not distribute CTGP.

If you imported the pack before 0.7.1, choose the same extracted CTGP folder with **Import again…** to refresh the cup colors, course music, localized names and console labels. Your CTGP save is kept.

## RomFS mods

**Using 0.8.1?** Open **Play → Additional content → RomFS mods**. Choose **Install from ZIP**, name the mod and select the file. You can also use **Open mods folder** to install it manually under `<mod name>/romfs/`. Enable the mod before starting the game.

**On `fix-chore`**, you can also browse GameBanana, install RAR and 7Z files and use [native variants](#native-cosmetic-variants).

**Browse GameBanana** opens the public MK8 Deluxe catalog from **Play → Additional content → RomFS mods**. Opening it contacts GameBanana for listings and previews. Searches send the title and filters. You can still use local mods offline.

1. Choose **Mods → Skins → Characters** and a driver, **Courses** for track mods, or **Sounds & music → Soundtrack** for music. Categories come from GameBanana and keep their original names. Use the category menu in a narrow window.
2. Search within the current category, sort the results or change pages. **Search by track name** fills the title search. It can miss uploads that omit the name or use a different spelling.
3. Open a listing and check **View on GameBanana** for requirements and author instructions. Choose **Download** next to the file you want. **Open downloads** shows the `gamebanana/` directory inside the launcher data folder.
4. After downloading a ZIP, RAR or 7Z, choose **Install from file**, review the suggested name or select folders and confirm. Downloading alone leaves the installed list unchanged.

The launcher downloads ZIP, RAR and 7Z files up to 4 GiB with completed, clean GameBanana checks. It verifies size and checksum and keeps at least 4 GiB free. These checks cannot guarantee safety or compatibility. Use trusted authors and check that the mod supports RomFS on 4.0.1. An identical download is reused. If a different file has the same name, move it aside before retrying.

Use mods for MK8 Deluxe 4.0.1. In **Play → Additional content → RomFS mods**, choose **Install from file**, select a ZIP, RAR or 7Z and name the mod. Use an unencrypted, single-volume archive. It can contain a `romfs/` folder or loose asset folders such as `Driver/`, `Audio/`, or `Model/`, including inside a wrapper folder. New mods start disabled. RAR and 7Z require the system archive reader. If it is unavailable, use a ZIP or install manually. **Open mods folder** also supports manual installs in `<mod name>/romfs/`.

When an archive contains several `romfs/` folders, **Choose mods from this pack** replaces the name field. Filter by folder or section and use **Select visible** to add the matches to your selection. The picker counts checked folders hidden by the filter. **Install** includes them and **Clear selection** clears them too. Each folder gets its own switch. The picker adds a number to repeated names and shows how many of the 128 slots remain. Disabled mods use slots too.

You can search installed mods and reopen GameBanana to cancel a download while the game is running. Close the game before installing or editing mods. Use **Clear filters** to see the full load order before moving a mod.

On builds with the native selector, leave **Use drivers as variants** checked to offer compatible driver replacements alongside the originals. Clear it to use those folders as ordinary replacements. Enable the mods you want after installation. A collection with a single `romfs/` folder installs as one mod. Choose its drivers after installation under **Use as → Variant**.

The importer looks for portrait PNGs next to each driver’s `romfs/` folder. For a single model, it can match `tc_Chara_…^l.png` (selection), `tc_MapChara_…^l.png` (minimap) and `tc_edChara_…^l.png` (results), including numbered colors. Matching PNGs in `romfs/UI/` take priority over embedded portraits. Each missing portrait uses a generic icon. The original files stay intact. If the full set exceeds the menu budget, the launcher tries 96- and then 64-pixel selection thumbnails. If it still cannot fit, disable some variants.

Use **Search installed mods** to find a mod by name. Select **Enabled only** to narrow the results to active mods. The numbers still show the full load order. Clear the filters to reorder mods if any rows are hidden.

Use the table to enable, rename, delete or reorder mods. Changes take effect at the next launch. Mods lower in the list take priority when they replace the same file. When a crash leaves a mod report, the launcher automatically tries to reproduce it through the title screen in an offline test profile. It disables the mod or combination it isolates and shows the result with **Open log**. If the startup check cannot isolate the crash, the message lists all the active mods it disabled for recovery. Crashes during a race or online may need the original scenario to reproduce.

Enabled mods load with **Start game** and **Start offline**. Online, use only cosmetic mods.

Only RomFS files are loaded: ExeFS patches, IPS patches, cheats and executable plugins are not supported. A mod set to **Replacement** that changes the menu layout (`UI/cmn/common.sarc` or `menu.sarc`) turns off the launcher's native Menu entry while it is on. Agree on any manually installed mods with your Steam friends. Use the importer above for CTGP Deluxe.

### Native cosmetic variants

On development builds with selector support, a character or vehicle skin can share its original slot and stats. Prepare MK8 Deluxe 4.0.1 once with a compatible launcher. If your game library predates the selector, choose **Install → Update build** for a full preparation. Existing replacements keep their behavior until you change **Use as**. You can then change packs and restart the game without compiling it again.

1. Open **Play → Additional content → RomFS mods**. Install a trusted ZIP, RAR or 7Z, or use an existing folder. New imports start disabled. The **Enabled** switch and load order are independent of **Use as**.
2. Select the button under **Use as** to inspect the pack. **Replacement** applies its files across the game. Choose **Variant** for a supported driver, kart, tire or glider. Under **Drivers in this pack**, select drivers or colors and edit their names. **Select visible** and **Clear visible** apply only to filtered rows. Unavailable rows explain what is missing. Save and enable the pack.
3. For a separate pack of names, portraits, voices, vehicle colors or part thumbnails, configure the driver first. On the separate pack choose **Add-on**, select the target variant and check the assets you want. Enable both packs. An add-on has no selector entry of its own.
4. Use **Start game** or **Start offline**. Select the original driver to see the choices or press **X** on the original kart, tire or glider. **L/R** switch driver pages. Pick the original to return to the stock appearance. Base unlocks still apply.

The selector compares the pack’s menu archives with your 4.0.1 files. It uses changed names and portraits for compatible models and colors while keeping the original menus and other drivers intact. Each driver can have a different portrait for selection, the minimap and results. Linked add-ons take priority for the assets you select.

A name you enter for a driver takes priority. Clear it to restore the suggested name. The launcher checks your language, then English. If the pack supplies no changed name, a collection uses the pack name and the original driver or color. A single model shared across slots keeps one pack name unless you give the choices different names.

Keep the original filenames for DLC drivers. The selector recognizes `Driver/DrvChr01.szs` through `Driver/DrvChr08.szs` and the corresponding numbered suit and voice files. For example, a mod with `Driver/DrvChr08.szs` appears under Pauline.

Disable a mod to hide its choices. Switch back to **Replacement** to apply all its files globally. The launcher remembers the variant settings and keeps links when you rename a mod. Keep unrelated replacements in a different folder because the selector reserves the entire pack. Existing `variant.json` files still work.

If an older setup reports a duplicate variant ID, leave only one of the conflicting variants enabled and check its add-ons before playing. Renaming a folder preserves its ID.

The selector supports up to four local players. In a network race, each PC applies variants only to its own players. The game sends the original driver and part IDs. Other players see your base driver and parts even if they have the same packs. They don't need to install yours. **Replacement** mods still apply globally on the PC that runs them. Infinity and Rustendo support is experimental.

The selector stays off for CTGP, 5–8 player mode, launches that skip mods and conflicting menu layouts. Marked packs stay out of global replacements on this runtime even when the selector is off. Mii outfits are unsupported. If preparation fails, check the marker and disable the affected pack. Cosmetic preferences are separate from game saves.

## Console fonts

By default, dialogs use substitute fonts (Segoe UI before Arial on Windows). To use fonts dumped from your own Switch:

1. With homebrew working, put the `.nro` from [SharedFontDumper releases](https://github.com/simontime/SharedFontDumper/releases) under `switch/` on the SD card and launch it from the Homebrew Menu. Press **A** to extract individual TTF files, then **+** to exit.
2. Copy the SD card's `fonts` folder to your PC.
3. In **Play → Additional content → Game fonts**, use **Import Font Folder**. `FontStandard.ttf` or `nintendo_udsg-r_std_003.ttf/.bfttf` is required; regional/button fonts are optional.

The **Use imported fonts** switch selects the console fonts. Turn it off to use the system font and keep the imported files. Changes apply on the next launch. Combined `shared_font.bin` dumps and firmware archives are not accepted.

## Reporting a problem

Under **Support → Debug mode**, choose a profile before starting the game. **General** logs thread state during prolonged waits. **Performance** also logs video memory and texture usage. **Graphics** adds render target details during long shader waits. **Controls** counts controller reads and records which buttons Player 2 used in each interval.

Debug mode can affect performance. It applies to one launch. Choose **Disabled** to cancel. If the launcher asks for an update to use **F10**, prepare the game again once. Switching profiles requires no rebuild. Keep at least 4.25 GiB free.

1. To include a game window screenshot, check the option before playing. It defaults to off. Capturing an image may briefly pause the game and can show player names without redaction.
2. Press **F10** as soon as you notice the problem. The timeline includes up to 30 seconds of prior history (limited to 4,096 frames) and the following five seconds. The optional image shows the next presented frame. If the game stops presenting frames, use the launcher's hang report.
3. Keep playing for five seconds. Further presses during that interval are ignored. You can mark up to three incidents per launch.
4. Create the report before closing the launcher or starting another game. If you enabled screenshots, you can omit them from this ZIP without changing the next launch. Support shows the image count for the latest ZIP. Review it before sharing. It includes the profile used and hardware information. Debug mode does not record video, audio or input sequences, or upload the report automatically.

With the updated runtime, the first qualifying gap between frames over 100 ms and under two seconds on a course automatically creates `hitch.log`. The detector waits five seconds after course entry or a pause of at least two seconds. It skips the menu identified as Gu_Menu and active manual captures. This log uses the same timeline without an image and leaves all three F10 slots available. Use F10 for visual problems that do not affect frame timing.

In **Support → Create report**, create a diagnostic ZIP and attach it to an [issue](https://github.com/Vnnc1/MK8-online/issues) with your CPU/GPU, launcher version, what you did and what happened. For multiplayer, attach reports from **both** PCs. Reports include game, build, tool and DLC logs; personal paths and account names are redacted, and saves and keys are excluded. Review attachments before sharing. Never post ROMs, console keys or private files.

The **Support** tab can also prepare a GitHub issue draft for you to review and publish yourself; nothing is uploaded automatically.

If the game freezes, leave its window open and switch back to the launcher with **Alt+Tab**. Select **Support → Create report** before closing the game. The launcher requests a snapshot of the running game's guest threads and creates the ZIP even if the snapshot times out. Startup errors can include the failed stage and the executable and working directory involved. On Vulkan device loss, `game.log` includes a summary of up to 64 recent submission attempts.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Build stopped with the RomFS `MAX_PATH` message | Install 0.5.0 or later, keep the same data folder and retry **Install → Prepare game**. Completed work is reused. |
| Game exits unexpectedly | The launcher shows the last fatal runtime message and saves a diagnostic ZIP under **Support**. Attach it to an issue. |
| The launcher opens to a blank window on Ubuntu | Development builds include a [startup fix](STATUS.md) that requires no game rebuild. |
| A fix from a new version does not appear | Choose **Update build** under **Install → Prepare game**. Most runtime fixes need a rebuild. |
| Stutter the first time an effect appears | Expected with a cold shader cache; the disk cache helps on later races. |
| Steam friends list is empty or `SteamAPI_SteamFriends_v017` is missing | See [Steam DLL](#steam-rooms-with-friends). |
| Controller does not respond | Include its model and connection type with the report from **Support**. |
| Linux: **Tools** says Python 3.12 was not found | Since 0.7.1 the launcher downloads a private Python 3.12 when the system has none. If the error still appears, check the connection, or set `MK8_PYTHON312` to a Python 3.12 path and reopen the launcher. The launcher also checks uv installs in `UV_PYTHON_INSTALL_DIR` or `XDG_DATA_HOME/uv/python`. |
