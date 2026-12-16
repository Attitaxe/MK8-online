"""The Ubuntu 24.04 packages the Linux launcher and the game's preparation need, in one place.

Used by AppRun (Steam Deck Distrobox) and setup-linux.py. docs/*/LINUX.md lists the same set.
"""
import os
from pathlib import Path
import shutil
import subprocess

UBUNTU = (
    # build tools, Python 3.12 venv, downloads and archives
    "build-essential", "clang", "lld", "llvm", "cmake", "pkg-config", "python3.12-venv", "curl", "ca-certificates",
    "libarchive-tools", "zstd", "file",
    # the launcher window
    "libwebkit2gtk-4.1-dev", "libgtk-3-dev", "libayatana-appindicator3-dev", "librsvg2-dev", "libdbus-1-dev",
    # the game: Vulkan, shaders, video, SDL's display and audio back ends, fonts
    "libvulkan-dev", "libshaderc-dev", "libavcodec-dev", "libavformat-dev", "libavutil-dev", "libswscale-dev",
    "libx11-dev", "libxext-dev", "libxfixes-dev", "libxrandr-dev", "libxcursor-dev", "libxi-dev", "libxss-dev",
    "libxtst-dev", "libwayland-dev", "libxkbcommon-dev", "libasound2-dev", "libpulse-dev", "libpipewire-0.3-dev",
    "libdecor-0-dev", "libudev-dev", "fonts-dejavu-core",
)
# Only inside a box: the GPU's Vulkan driver (a host system has its own) and the Nextendo keyring client.
BOX_EXTRA = ("mesa-vulkan-drivers", "libsecret-1-0")


def ubuntu_like():
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        return False
    fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    ids = {fields.get("ID", "").strip('"'), *fields.get("ID_LIKE", "").strip('"').split()}
    return bool(ids & {"ubuntu", "debian"})


def missing(packages=UBUNTU):
    """The packages dpkg does not report as installed (all of them when dpkg is unavailable)."""
    if not shutil.which("dpkg-query"):
        return list(packages)
    result = subprocess.run(["dpkg-query", "-W", "-f=${Package} ${db:Status-Status}\n", *packages],
                            capture_output=True, text=True)
    installed = {line.split()[0] for line in result.stdout.splitlines() if line.endswith(" installed")}
    return [name for name in packages if name not in installed]


def passwordless_sudo():
    return bool(shutil.which("sudo")) and subprocess.run(
        ["sudo", "-n", "true"], stdin=subprocess.DEVNULL, capture_output=True).returncode == 0


def install(packages):
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    subprocess.run(["sudo", "-n", "apt-get", "update"], check=True, env=env, stdin=subprocess.DEVNULL)
    subprocess.run(["sudo", "-n", "apt-get", "install", "-y", *packages], check=True, env=env,
                   stdin=subprocess.DEVNULL)


def desktop_install(packages):
    """Ask the desktop agent to authorize apt only. Never prompt on the launcher's stdin."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    try:
        result = subprocess.run(
            ["/usr/bin/pkexec", "--disable-internal-agent", "/usr/bin/apt-get",
             "install", "-y", "--no-remove", *packages], stdin=subprocess.DEVNULL)
    except OSError:
        return False
    if result.returncode == 126:
        raise ValueError("Instalação de pacotes cancelada. Tente preparar o jogo novamente.")
    return result.returncode == 0
