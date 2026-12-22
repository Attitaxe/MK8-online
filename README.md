<div align="center">

<img src="docs/tag-ratone-tend.png" alt="RatOne" width="160">

# MK8-online

**English** · [Português (Brasil)](README.pt-BR.md) · [Español](README.es.md)

</div>

Play **Mario Kart 8 Deluxe 4.0.1** natively on Windows or Linux. The launcher uses static recompilation to build a PC executable from your own game files. You can race solo, share a screen or play online.

> **Bring your own copy.** The project includes no game files, console keys, saves or recompiled game code.

## Download

**[Public test 0.9.0][release]** · [Release notes](docs/releases/0.9.0.md) · [All releases](https://github.com/Vnnc1/MK8-online/releases)

| System | Choose a download |
| --- | --- |
| Windows x64 | [Installer][setup] · [Portable ZIP][portable] |
| Linux amd64 | [AppImage][appimage] · [tar.gz][tar] |

On **Windows**, run the installer. For portable mode, extract the ZIP to a writable folder and open `Launcher.exe`. Keep `portable.txt` beside it.

Linux support is experimental. Follow the [Linux setup guide](docs/en/LINUX.md) or the [Steam Deck instructions](docs/en/LINUX.md#steam-deck-ubuntu-via-distrobox).

<details>
<summary><strong>Already installed? Update without losing your saves</strong></summary>

Keep your data folder. In an installed copy, choose **Support → Update now**. For a Windows portable copy running 0.8.1 or earlier, choose **Download portable ZIP**, close the game and launcher, and replace only `Launcher.exe`.

After updating, open **Install → Update build** if prompted. Keep `imports/mk8-4.0.1/extracted` and `dlc` in your data folder. Back up your original files and keys separately. [Update and backup guide](docs/en/GUIDE.md#updating-portable-mode-and-uninstalling)

</details>

## Quick start

- A GPU and driver with **Vulkan 1.3 or newer**. On Windows, you’ll also need WebView2.
- About **28 GiB free**, plus space for tools and caches. An SSD speeds up the first build.
- Internet access for the initial downloads.

1. Open **Install → Game files**. Choose **Game packages** and select your base game, the **4.0.1 update** and `prod.keys` from your console. If you have an extracted copy with the update applied, choose [Already extracted folder](docs/en/GUIDE.md#install-and-play) instead.
2. Select **Prepare game**. The launcher downloads the tools and builds the game locally. Allow about 30 minutes. If it stops, **Try again** reuses completed steps.
3. In **Mii profile**, [create a Mii or import a `.charinfo` file](docs/en/GUIDE.md#mii). Wait for the profile to finish preparing.
4. Open **Play**. For a first race without an account, click the arrow next to **Start game** and choose **Start offline**.

## Play with friends

- **Split-screen** — Start offline and choose **Multiplayer** in the game. [Connect controllers](docs/en/GUIDE.md#controllers) or enable [experimental 5–8 player mode](docs/en/GUIDE.md#graphics).
- **Online** — On **Play**, choose [Infinity](docs/en/GUIDE.md#infinity-account) or [Rustendo](docs/en/GUIDE.md#rustendo-account) (experimental), then **Start game**. Sign in when prompted.
- **Steam or LAN** — Open **Online → Steam** to invite friends. The [room guide](docs/en/GUIDE.md#steam-rooms-with-friends) also explains how to open LAN Play in the game.

## Make it yours

| I want to… | Where to go |
| --- | --- |
| [Import a save](docs/en/GUIDE.md#importing-save-data) | Play → Saves → Import save |
| [Adjust graphics](docs/en/GUIDE.md#graphics), audio or controls | [F1 → Settings](docs/en/GUIDE.md#in-game-menu-and-settings) in the game |
| Add [Booster Course Pass](docs/en/GUIDE.md#booster-course-pass-dlc), [CTGP Deluxe](docs/en/GUIDE.md#ctgp-deluxe-course-pack) (offline only) or [mods](docs/en/GUIDE.md#romfs-mods) | Play → Additional content |
| Turn off [Discord activity](docs/en/GUIDE.md#discord-rich-presence) | Settings → Launcher settings |

<details>
<summary><strong>What’s new in 0.9.0?</strong></summary>

- **RomFS mods → Browse GameBanana** lets you find and install ZIP, RAR and 7Z mods. Choose [Use as → Variant](docs/en/GUIDE.md#native-cosmetic-variants) to keep the original driver or part alongside the mod. In the game, select the driver or press **X** on the part. Remote players see the original. Variants support up to four local players and are unavailable in CTGP.
- **Split-screen** adapts rendering to the number of players. The [5–8 player VS fix](docs/en/log/controllers.md) prevents a crash when quitting after a course change. Finish the game build update to apply it.
- To play without opening Spacewar, turn off **Steam integration** in **Settings → Launcher settings**. Restart the launcher if Steam is connected.

</details>

## Get help

Start with the [user guide](docs/en/GUIDE.md), [troubleshooting](docs/en/GUIDE.md#troubleshooting) or [Discord](https://discord.gg/Ge6uuhhd7s). This is a public test. First-use shader stutters and growing video memory use between courses are [known issues](docs/en/STATUS.md).

**If the game freezes, leave it open.** Choose **Support → Create report** in the launcher. Check the ZIP for personal information and screenshots. [Open an issue](https://github.com/Vnnc1/MK8-online/issues/new) with the steps to reproduce the problem and attach the reviewed ZIP. [How to capture a recurring problem with F10](docs/en/GUIDE.md#reporting-a-problem)

## Contributing

[Build from source or send a change](CONTRIBUTING.md) · [Roadmap](docs/en/ROADMAP.md) · [Support the project on Ko-fi](https://ko-fi.com/vnnic)

## Credits and license

[**RatOne**](https://github.com/Vnnc1) created and maintains MK8-online. The project builds on SMM2Recomp (GPLv3) and LASRecomp (MIT). The Mii editor uses [FFL.js](https://github.com/ariankordi/FFL.js) (AGPL-3.0). The Windows installer includes FFmpeg (LGPL 2.1). Each release provides its source code.

[GPL-3.0-or-later](LICENSE) covers the project code. Contributors retain credit and ownership of their work. [Third-party components](docs/en/THIRD_PARTY.md) keep their [own licenses](docs/licenses).

This independent project has no affiliation with or endorsement from Nintendo or Valve. The license grants no rights to Nintendo’s code, assets or trademarks. Mario Kart and other names belong to their respective owners.

[release]: https://github.com/Vnnc1/MK8-online/releases/tag/v0.9.0
[setup]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-setup.exe
[portable]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-windows-x64-portable.zip
[appimage]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.AppImage
[tar]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.tar.gz
