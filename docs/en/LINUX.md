# Linux amd64 · 0.9.0 (experimental)

[Home](../../README.md) · **English** · [Português (Brasil)](../pt-BR/LINUX.md)

Download the [AppImage][appimage] and its [SHA-256 file][checksum] to the same folder. The AppImage includes the launcher, importer and sources for building the game on your PC. The Linux version builds on [mitch030504’s port](https://github.com/Vnnc1/MK8-online/pull/83).

| Requirement | What you need |
| --- | --- |
| CPU and GPU | 64-bit Intel or AMD CPU and a GPU with a Vulkan 1.3 driver |
| System | glibc 2.39 or newer and WebKitGTK 4.1. We build on Ubuntu 24.04 LTS. |
| Older systems | For Ubuntu 22.04, Debian 12 or Mint 21, use Ubuntu 24.04 in [Distrobox](#steam-deck-ubuntu-via-distrobox). |

## Install

Choose the instructions for your system.

- **Ubuntu 24.04** — [Verify and open the AppImage](#launch). If WebKitGTK is missing, install `libwebkit2gtk-4.1-0` first. The launcher can request permission to install build tools later.
- **Steam Deck** — Start in Desktop Mode and follow the [Distrobox instructions](#steam-deck-ubuntu-via-distrobox). The first setup takes about 2 GB and 5–15 minutes.
- **Other distributions** — Check the [libraries for your distribution](#other-distributions-arch-cachyos-fedora), then [launch the AppImage](#launch).

Prefer the [tar.gz archive][tar]? Download its [checksum][tarsum] too and follow the [tar.gz steps](#tarball).

Once the launcher opens, follow [Quick start](../../README.md#quick-start) to prepare your game and Mii. If the installer finds a different AppImage with the same name, choose another program folder. It can reuse an identical copy.

The default data folder is `$XDG_DATA_HOME/MK8-online` or `~/.local/share/MK8-online`. Keep the launcher and data in writable locations. For help, include the distribution, GPU, driver, game mode and [launcher report](GUIDE.md#reporting-a-problem).

### Ubuntu 24.04 packages

**Prepare game** can ask for desktop approval to install missing packages. Preparation resumes after the checks pass. If you cancel, try again when ready. If the prompt is unavailable or APT fails, run the command shown in the error and retry.

For a manual setup or a build from source, install the full list below. Keep your GPU’s Vulkan driver installed.

```sh
sudo apt update
sudo apt install build-essential clang lld llvm cmake pkg-config python3.12-venv curl ca-certificates \
  libarchive-tools zstd file libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev \
  librsvg2-dev libdbus-1-dev libvulkan-dev libshaderc-dev libavcodec-dev libavformat-dev \
  libavutil-dev libswscale-dev libx11-dev libxext-dev libxfixes-dev libxrandr-dev libxcursor-dev \
  libxi-dev libxss-dev libxtst-dev libwayland-dev libxkbcommon-dev libasound2-dev libpulse-dev \
  libpipewire-0.3-dev libdecor-0-dev libudev-dev fonts-dejavu-core
```

If the tools step must build SDL, install CMake and the development packages for your display and audio backends in the build environment. The Ubuntu list above includes these packages. For other distributions, see [SDL's Linux build dependencies](https://wiki.libsdl.org/SDL3/README-linux#build-dependencies).

For the system font fallback, install DejaVu Sans in the environment where you run the game. The package is `fonts-dejavu-core` on Ubuntu and Debian, `ttf-dejavu` on Arch and CachyOS, and `dejavu-sans-fonts` on Fedora.

### Other distributions (Arch, CachyOS, Fedora)

The AppImage and tarball use the WebKitGTK 4.1 library of the environment that runs the launcher. On Fedora, install `webkit2gtk4.1` and `bsdtar` with `sudo dnf install webkit2gtk4.1 bsdtar`. On SteamOS, install `libwebkit2gtk-4.1-0` and `libarchive-tools` with `sudo apt install libwebkit2gtk-4.1-0 libarchive-tools` inside the Ubuntu Distrobox and run the launcher from there. If the AppImage closes immediately, run it in a terminal to see the missing dependency and install command. [Fedora package](https://packages.fedoraproject.org/pkgs/webkitgtk/webkit2gtk4.1/)

The tools step needs a 64-bit **Python 3.12**. The launcher looks for `MK8_PYTHON312`, `python3.12`, a `python3` that is 3.12, and the pyenv, uv and asdf installs. If none is found, as on Debian 13, which ships only Python 3.13, it downloads a private CPython 3.12.16 from python-build-standalone (35 MB), checks its size and SHA-256, and keeps it under `local/` without changing the system. To point at a specific interpreter, start the launcher with `MK8_PYTHON312=/path/to/python3.12`.

Keep that Python installation available because the tools environment links to it. If setup leaves an incomplete environment, retry **Prepare game**. Setup preserves the old environment under `local/python-incomplete-*/` inside the active version directory and creates a fresh one.

On Arch, the equivalent build packages are:

```sh
sudo pacman -S --needed base-devel clang lld llvm cmake ninja pkgconf curl vulkan-headers vulkan-icd-loader   shaderc ffmpeg webkit2gtk-4.1 libx11 libxext libxrandr libxcursor libxi libxss wayland wayland-protocols   libxkbcommon libdecor alsa-lib libpulse pipewire ttf-dejavu
```

The game uses the libraries (FFmpeg, SDL) of the environment it was built in. On immutable systems (SteamOS, Bazzite, Fedora Atomic), build **and start** the launcher inside the same Distrobox; starting it outside fails with `error while loading shared libraries`. Without DejaVu Sans, the game uses a TrueType font that fontconfig points to.

### Steam Deck: Ubuntu via Distrobox

> [!NOTE]
> New in 0.7.1 and **still in testing**: the flow was checked on Linux with stand-ins for Distrobox, not on a physical Steam Deck. The game remains experimental. If something fails, report it with the terminal window's text and the **Support** report.

1. In Desktop Mode, download the AppImage and open it (if it does not open: *Properties → Permissions → Is executable*).
2. Accept creating the Ubuntu 24.04 environment. The terminal window shows the progress (about 2 GB, 5 to 15 minutes, once).
3. In the launcher, choose the game files, **Prepare game** and **Start game**.
4. For Game Mode, in Steam: *Add a Game → Add a Non-Steam Game → MK8-online — Play*.

On Bazzite and other OSTree systems with Distrobox, the AppImage offers the Ubuntu environment even when the launcher can already open on the host. WebKitGTK lets the launcher open, but preparing the game also requires compilers.

Opening the package on an immutable system (SteamOS, Bazzite, Fedora Atomic) with Distrobox, AppRun:

- creates the `mk8-ubuntu` box from `docker.io/library/ubuntu:24.04` on the first open, after asking, with the launcher's libraries, the compilers and the Mesa Vulkan drivers (the same packages as the Ubuntu list above);
- installs missing packages during **Tools** using passwordless sudo inside the container;
- runs the launcher inside it on every open, including from the menu and Steam (`MK8_DISTROBOX` picks another box name, `MK8_NO_DISTROBOX=1` turns this off);
- adds two menu entries when the launcher is installed: **MK8-online** and **MK8-online — Play**, which starts Solo directly.

For Game Mode, in Desktop Mode open Steam → *Add a Game → Add a Non-Steam Game* and pick **MK8-online — Play**. No `launch.sh` is needed: it starts the game in the box with `--play`, keeping the shortcut's identity in Game Mode ([#232](https://github.com/Vnnc1/MK8-online/issues/232), [#267](https://github.com/Vnnc1/MK8-online/pull/267)).

A box created by hand with the old instructions (`distrobox create --name mk8-ubuntu --image docker.io/library/ubuntu:24.04`) is used as it is.

### Launch

Open a terminal in the download folder. If the checksum fails, stop and download both files again.

```sh
sha256sum -c MK8-online-0.9.0-linux-x86_64.AppImage.sha256 &&
chmod +x MK8-online-0.9.0-linux-x86_64.AppImage &&
./MK8-online-0.9.0-linux-x86_64.AppImage
```

Without FUSE:

```sh
./MK8-online-0.9.0-linux-x86_64.AppImage --appimage-extract-and-run
```

[AppImage documentation](https://docs.appimage.org/user-guide/run-appimages.html) · [Linux 0.9.0 source](https://github.com/Vnnc1/MK8-online/tree/v0.9.0)

### Containers with a noexec /tmp

The Fedora 44 image used by the Unraid Steam Headless 2 template can extract the 0.6.3 AppImage and then exit with code 127 because `libwebkit2gtk-4.1.so.0` is missing. Version 0.6.3 also needed `bsdtar` to unpack the launcher. Version 0.9.0 can open without it. From a root shell **inside the Fedora container**, install both packages. Include this command in your derived image if you recreate the container regularly. [Steam Headless template](https://steamheadless.com/docs/installation/deployment/unraid-template/)

```sh
dnf --repo=fedora --repo=updates install -y webkit2gtk4.1 bsdtar
```

From the container desktop, as your usual user, run the following in the download directory. Use a home directory on a filesystem that allows execution.

```sh
sha256sum -c MK8-online-0.9.0-linux-x86_64.AppImage.sha256 &&
chmod +x MK8-online-0.9.0-linux-x86_64.AppImage &&
mkdir -p -m 700 "$HOME/tmp" &&
TMPDIR="$HOME/tmp" APPIMAGE_EXTRACT_AND_RUN=1 ./MK8-online-0.9.0-linux-x86_64.AppImage
```

With those packages installed, the 0.6.3 AppImage opened its setup window and served the launcher interface in Steam Headless 2.44.20261019.1 while `/tmp` remained `noexec`. The test used a virtual display. [Steam Headless verification](https://github.com/PlugNChug/MK8-online/actions/runs/46038695417)

### Tarball

From the download folder, verify and extract the archive on a filesystem that allows writing and execution. Use the same libraries as the AppImage.

```sh
sha256sum -c MK8-online-0.9.0-linux-x86_64.tar.gz.sha256 &&
tar -xzf MK8-online-0.9.0-linux-x86_64.tar.gz &&
./MK8-online/AppRun
```

In the 0.6.3 container test, the tarball and the AppImage with TMPDIR on an executable filesystem both served the launcher and ran its importer in an Ubuntu 24.04 container with a noexec /tmp. The AppImage also opened a desktop window with APPIMAGE_EXTRACT_AND_RUN=1. If startup fails, run the entry point from a terminal and keep its first error line. [Container verification](https://github.com/PlugNChug/MK8-online/actions/runs/46033999648)

[appimage]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.AppImage
[checksum]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.AppImage.sha256
[tar]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.tar.gz
[tarsum]: https://github.com/Vnnc1/MK8-online/releases/download/v0.9.0/MK8-online-0.9.0-linux-x86_64.tar.gz.sha256
