"""Build and checksum the x86-64 Linux AppImage and tarball."""
import argparse
import gzip
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile

from downloads import fetch
from launcher_payload import LINUX_PAYLOAD
import linux_packages
from package_guard import ForbiddenArtifact, audit_archive, audit_tree
from recomplauncher import write as write_recomplauncher
from release import DIST, ROOT, TARGET, TAURI, VERSION, sha256, workspace_version

PAYLOAD = TARGET / "portable" / LINUX_PAYLOAD

TOOL_URL = "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
TOOL_SHA256 = "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
RUNTIME_URL = "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64"
RUNTIME_SHA256 = "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"
RUNTIME_LICENSE_URL = "https://raw.githubusercontent.com/AppImage/type2-runtime/dd6cebedcbddde9c82f89b011e8e1d40b6e43868/LICENSE"
RUNTIME_LICENSE_SHA256 = "aa154fc9070614bbe7921f89db11efd1dba7a1f3a41685958110e2230f9c0ca1"

APP_RUN = r"""#!/bin/sh
set -eu
entry=$(readlink -f -- "$0")
MK8_PACKAGE_ROOT=$(dirname -- "$entry")
export MK8_PACKAGE_ROOT
launcher="$MK8_PACKAGE_ROOT/usr/bin/Launcher"
# Opened from a file manager there is no terminal to read: the reason also goes to a dialog when one is available
# (kdialog on KDE and the Steam Deck desktop, zenity on GNOME, else a notification).
explain() {
    printf '%s\n' "$@" >&2
    [ -t 2 ] || [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && return 0
    text=$(printf '%s\n' "$@")
    if command -v kdialog >/dev/null 2>&1; then kdialog --title MK8-online --error "$text" || true
    elif command -v zenity >/dev/null 2>&1; then zenity --error --title=MK8-online --text="$text" || true
    elif command -v notify-send >/dev/null 2>&1; then notify-send MK8-online "$text" || true
    fi
}
# Immutable systems (SteamOS, Bazzite, Fedora Atomic) lack the launcher's libraries and the compilers that
# prepare the game. With Distrobox (built into SteamOS 3.5+), the launcher runs in an Ubuntu 24.04 box in the
# user's home, created once on request; the system partition is never changed.
box=${MK8_DISTROBOX:-mk8-ubuntu}
packages='@PACKAGES@'
prepare_box() {
    printf '%s\n' "MK8-online: creating the Ubuntu 24.04 environment \"$box\" (Distrobox)..."
    distrobox create --yes --name "$box" --image docker.io/library/ubuntu:24.04 --additional-packages "$packages"
    printf '%s\n' 'Installing the libraries and compilers (5 to 15 minutes, about 2 GB)...'
    distrobox enter --name "$box" -- true
}
if [ "${1:-}" = --mk8-prepare-box ]; then
    if prepare_box; then printf '%s\n' 'Ready.'; sleep 2; exit 0; fi
    printf '%s\n' 'The preparation failed. Press Enter to close.'
    read -r _ || true
    exit 1
fi
in_container() { [ -e /run/.containerenv ] || [ -e /.dockerenv ] || [ -n "${CONTAINER_ID:-}" ]; }
box_exists() { distrobox list 2>/dev/null | grep -q "| *$box *|"; }
confirm() {
    if command -v kdialog >/dev/null 2>&1; then kdialog --title MK8-online --yesno "$1"
    elif command -v zenity >/dev/null 2>&1; then zenity --question --title=MK8-online --width=420 --text="$1"
    else return 2
    fi
}
# The box is prepared where its progress can be read: this terminal, or a terminal window of its own.
build_box() {
    if [ -t 0 ] && [ -t 2 ]; then prepare_box; return; fi
    if command -v konsole >/dev/null 2>&1; then konsole --separate -e "$entry" --mk8-prepare-box || true
    elif command -v gnome-terminal >/dev/null 2>&1; then gnome-terminal --wait -- "$entry" --mk8-prepare-box || true
    elif command -v xterm >/dev/null 2>&1; then xterm -e "$entry" --mk8-prepare-box || true
    else prepare_box
    fi
    box_exists
}
libraries=""
if command -v ldd >/dev/null 2>&1; then libraries=$(LC_ALL=C ldd "$launcher" 2>&1 || true); fi
missing=false
case "$libraries" in *GLIBC_*"not found"*|*"=> not found"*) missing=true ;; esac
if ! in_container && [ "${MK8_NO_DISTROBOX:-}" != 1 ] && command -v distrobox >/dev/null 2>&1 \
        && { $missing || box_exists; }; then
    if ! box_exists; then
        question="This system does not include the libraries MK8-online needs. It can create an Ubuntu 24.04 environment (Distrobox) in your home folder, without changing the system: about 2 GB and 5 to 15 minutes, once. Create it now?"
        if [ -t 0 ] && [ -t 2 ]; then
            printf '%s [y/N] ' "$question" >&2
            read -r answer || answer=
            case "$answer" in [yYsS]*) ;; *) exit 1 ;; esac
        else
            set +e; confirm "$question"; asked=$?; set -e
            [ "$asked" = 2 ] && { explain "$question" "Run this program from a terminal to answer."; exit 1; }
            [ "$asked" = 0 ] || exit 1
        fi
        build_box || { explain 'The Ubuntu environment could not be prepared. Open MK8-online again to retry, or see docs/en/LINUX.md.'; exit 1; }
    fi
    # (#232) The AppImage runs inside the box without FUSE; the shortcut keeps its arguments (--play for Steam).
    if [ -n "${APPIMAGE:-}" ]; then
        exec distrobox enter --name "$box" -- "$APPIMAGE" --appimage-extract-and-run "$@"
    fi
    exec distrobox enter --name "$box" -- "$entry" "$@"
fi
case "$libraries" in
    *GLIBC_*"not found"*)
        explain \
            'MK8-online needs glibc 2.39 or newer (Ubuntu 24.04, Debian 13, Fedora 40, current Arch or CachyOS).' \
            'This system is older. Install Distrobox and open MK8-online again: it prepares an Ubuntu 24.04 environment by itself (docs/en/LINUX.md).'
        exit 127
        ;;
    *"libwebkit2gtk-4.1.so.0 => not found"*)
        explain \
            'MK8-online needs WebKitGTK 4.1 in the environment where it runs.' \
            'Fedora: sudo dnf install webkit2gtk4.1 bsdtar' \
            'Ubuntu/Debian: sudo apt install libwebkit2gtk-4.1-0 libarchive-tools' \
            'SteamOS and other immutable systems: with Distrobox installed, MK8-online prepares its environment by itself.'
        exit 127
        ;;
esac
exec "$launcher" "$@"
""".replace("@PACKAGES@", " ".join(linux_packages.UBUNTU + linux_packages.BOX_EXTRA))

DESKTOP = """[Desktop Entry]
Type=Application
Name=MK8-online
Comment=Prepare and run MK8 Deluxe locally
Exec=AppRun
Icon=io.github.mk8online.launcher
Categories=Game;
Terminal=false
"""


def write_marker(app, kind, version):
    marker = {"format": kind, "arch": "x86_64", "version": version}
    if kind == "tar.gz":
        marker["entries"] = sorted(
            path.relative_to(app).as_posix() for path in app.rglob("*")
            if path != app / ".mk8-package.json"
        )
    (app / ".mk8-package.json").write_text(json.dumps(marker) + "\n", encoding="utf-8")


def stage(app, launcher):
    binary = app / "usr/bin/Launcher"
    binary.parent.mkdir(parents=True)
    shutil.copyfile(launcher, binary)
    binary.chmod(0o755)
    (app / "AppRun").write_text(APP_RUN, encoding="utf-8")
    (app / "AppRun").chmod(0o755)
    (app / "io.github.mk8online.launcher.desktop").write_text(DESKTOP, encoding="utf-8")
    shutil.copyfile(ROOT / "apps/launcher/icons/icon.png", app / "io.github.mk8online.launcher.png")
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE")


def tarball(app, asset):
    def portable(info):
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        info.mtime = 0
        return info

    with asset.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            archive.add(app, arcname="MK8-online", filter=portable)


def appimage(app, asset):
    tools = TARGET / "package-tools"
    tools.mkdir(parents=True, exist_ok=True)
    tool = fetch(TOOL_URL, tools / "appimagetool-1.9.1.AppImage", sha256=TOOL_SHA256)
    tool.chmod(0o755)
    runtime = fetch(RUNTIME_URL, tools / "appimage-runtime-20251108", sha256=RUNTIME_SHA256)
    license_file = fetch(RUNTIME_LICENSE_URL, tools / "AppImage-Type2-MIT.txt", sha256=RUNTIME_LICENSE_SHA256)
    shutil.copyfile(license_file, app / "AppImage-Type2-MIT.txt")
    subprocess.run([tool, "--appimage-extract-and-run", "--no-appstream", "--runtime-file", runtime,
                    "--mksquashfs-opt=-processors", "--mksquashfs-opt=4", app, asset],
                   check=True, env=dict(os.environ, ARCH="x86_64"))
    asset.chmod(0o755)


def audit_release(app):
    """Fail before publishing a package that carries an AMD FidelityFX artifact."""
    try:
        audit_tree(app)
        if not PAYLOAD.is_file():
            raise ForbiddenArtifact(f"embedded source payload not found: {PAYLOAD}")
        audit_archive(PAYLOAD)
    except ForbiddenArtifact as error:
        raise SystemExit(f"Release blocked: {error}") from error
    print(f"AMD FidelityFX artifact check passed: {app} and {PAYLOAD}", flush=True)


def build(tag=None, skip_package=False):
    if sys.platform != "linux" or platform.machine() != "x86_64":
        raise SystemExit("Build Linux x86-64 packages on Linux x86-64.")
    if not shutil.which("file"):
        raise SystemExit("Install file to build the AppImage.")
    version = workspace_version()
    if (not VERSION.fullmatch(version) or json.loads(TAURI.read_text(encoding="utf-8"))["version"] != version
            or (tag and tag != f"v{version}")):
        raise SystemExit("Cargo.toml, tauri.conf.json and the release tag must agree.")
    if not skip_package:
        subprocess.run([sys.executable, ROOT / "scripts/package-launcher.py"], cwd=ROOT, check=True)
    launcher = TARGET / "portable/Launcher"
    if not launcher.is_file():
        raise SystemExit(f"Packaged launcher is missing: {launcher}")
    DIST.mkdir(parents=True, exist_ok=True)
    basename = f"MK8-online-{version}-linux-x86_64"
    with tempfile.TemporaryDirectory(prefix="mk8-linux-", dir=DIST) as scratch:
        scratch = Path(scratch)
        app = scratch / "MK8-online.AppDir"
        stage(app, launcher)
        write_recomplauncher(app, version)  # (#207) the AppImage's /recomplauncher.json
        audit_release(app)
        archive = scratch / f"{basename}.tar.gz"
        image = scratch / f"{basename}.AppImage"
        write_marker(app, "tar.gz", version)
        tarball(app, archive)
        write_marker(app, "appimage", version)
        appimage(app, image)
        for asset in (archive, image):
            checksum = asset.with_name(f"{asset.name}.sha256")
            checksum.write_text(f"{sha256(asset)}  {asset.name}\n", encoding="ascii")
            asset.replace(DIST / asset.name)
            checksum.replace(DIST / checksum.name)
            print(DIST / asset.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag")
    parser.add_argument("--skip-package", action="store_true")
    parser.add_argument("--audit", type=Path, metavar="PATH",
                        help="check a directory, zip or tar for AMD FidelityFX artifacts and exit")
    args = parser.parse_args()
    if args.audit:
        try:
            if args.audit.is_dir():
                audit_tree(args.audit)
            else:
                audit_archive(args.audit)
        except ForbiddenArtifact as error:
            raise SystemExit(f"Release blocked: {error}") from error
        print(f"AMD FidelityFX artifact check passed: {args.audit}")
    else:
        build(args.tag, args.skip_package)
