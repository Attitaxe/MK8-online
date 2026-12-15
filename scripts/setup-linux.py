"""Prepare the Linux tool environment and check native build dependencies."""
import importlib.util
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from downloads import fetch
import linux_packages

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(os.environ.get("MK8_NATIVE_TOOLS") or ROOT / "local/native-tools")
VMA_PACKAGE = "mingw-w64-ucrt-x86_64-vulkan-memory-allocator-3.4.0-1-any.pkg.tar.zst"
VMA_SHA256 = "44c81162337915afecda3185f66fd98268a54454580b2717080c9dfef57fe781"
PACKAGES = ("sdl3", "vulkan", "shaderc", "libavformat", "libavcodec", "libavutil", "libswscale")


def pkg_config_env():
    env = dict(os.environ)
    fallback = str(TOOLS / "linux-sdk/lib/pkgconfig")
    env["PKG_CONFIG_PATH"] = os.pathsep.join(filter(None, (fallback, env.get("PKG_CONFIG_PATH"))))
    return env


def sdk_ready(vma=False):
    env = pkg_config_env()
    if subprocess.run(["pkg-config", "--atleast-version=3.4.18", "sdl3"], env=env).returncode:
        return False
    # Match the pkg-config include precedence and compiler used by toolchain/host.py.
    import shlex
    cflags = shlex.split(subprocess.check_output(["pkg-config", "--cflags", *PACKAGES], env=env, text=True))
    include = TOOLS / "deps/linux/include"
    source = """
#include <vulkan/vulkan.h>
void check() {
    VkPhysicalDeviceShaderFloat8FeaturesEXT fp8{};
    VkPhysicalDeviceCooperativeMatrixFeaturesKHR matrix{};
    VkPhysicalDeviceCooperativeMatrixMaintenance1FeaturesEXT maintenance{};
    VkPhysicalDeviceShaderImageAtomicInt64FeaturesEXT atomics{};
    VkPhysicalDeviceComputeShaderDerivativesFeaturesKHR derivatives{};
    VkPhysicalDeviceExtendedDynamicState3FeaturesEXT dynamic_state{};
    VkSwapchainLatencyCreateInfoNV latency{};
}
"""
    if vma:
        if not (include / "vk_mem_alloc.h").is_file():
            return False
        source += '#include "vk_mem_alloc.h"\n'
    # (the host's architecture, as toolchain/native.py builds the game code: x86-64 or AArch64, #309)
    arm = platform.machine().lower() in ("aarch64", "arm64")
    target = ["--target=aarch64-linux-gnu", "-march=armv8-a"] if arm else ["--target=x86_64-linux-gnu", "-march=x86-64-v2"]
    return subprocess.run(["clang++", *target,
                           *cflags, "-I", include, "-std=c++17", "-fsyntax-only", "-x", "c++", "-"],
                          input=source, text=True).returncode == 0


def dependency_problem():
    required = ("clang", "clang++", "ld.lld", "llvm-ar", "pkg-config", "curl", "tar")
    missing = [name for name in required if not shutil.which(name)]
    if missing:
        return "Ferramentas Linux ausentes: " + ", ".join(missing)
    if subprocess.run(["pkg-config", "--print-errors", "--exists", *PACKAGES[1:]], env=pkg_config_env()).returncode:
        return "Bibliotecas de desenvolvimento ausentes (pkg-config)."
    if importlib.util.find_spec("ensurepip") is None and not venv_works(ROOT / "local/python/bin/python"):
        return "Python 3.12 sem suporte a venv (ensurepip)."
    return None


def check_dependencies(install=False):
    """Only explicit preparation may install packages. The launcher's --check stays read-only."""
    problem = dependency_problem()
    if not problem:
        return
    absent = linux_packages.missing() if linux_packages.ubuntu_like() else []
    if install and absent:
        print("Instalando os pacotes do Ubuntu que faltam: " + " ".join(absent), flush=True)
        if linux_packages.passwordless_sudo():
            linux_packages.install(absent)
        elif not linux_packages.desktop_install(absent):
            raise ValueError(problem + " Instale com: sudo apt update && sudo apt install " + " ".join(absent))
        importlib.invalidate_caches()
        return check_dependencies()
    if absent:
        problem += " Instale com: sudo apt install " + " ".join(absent)
    raise ValueError(problem)


def setup_vma():
    archive = TOOLS / VMA_PACKAGE
    TOOLS.mkdir(parents=True, exist_ok=True)
    fetch("https://repo.msys2.org/mingw/ucrt64/" + VMA_PACKAGE, archive, sha256=VMA_SHA256)
    include = TOOLS / "deps/linux/include"
    include.mkdir(parents=True, exist_ok=True)
    header = subprocess.check_output(["tar", "-xOf", archive, "ucrt64/include/vma/vk_mem_alloc.h"])
    pending = include / "vk_mem_alloc.h.pending"
    pending.write_bytes(header)
    pending.replace(include / "vk_mem_alloc.h")


def venv_works(python, version=(3, 12)):
    if not python.is_file():
        return False
    probe = ("import encodings, pip, struct, sys; "
             f"sys.exit(not (sys.version_info[:2] == {tuple(version)!r} and struct.calcsize('P') == 8 "
             "and sys.prefix != sys.base_prefix))")
    try:
        return subprocess.run([python, "-I", "-c", probe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def ensure_venv(env, base=None, version=(3, 12)):
    """Reuse a working venv and preserve incomplete environments for recovery."""
    python = env / "bin/python"
    if venv_works(python, version):
        return python
    if env.exists() or env.is_symlink():
        backup = Path(tempfile.mkdtemp(prefix="python-incomplete-", dir=env.parent)) / env.name
        env.rename(backup)
        print(f"Ambiente Python anterior preservado em {backup}", flush=True)
    subprocess.run([base or sys.executable, "-I", "-m", "venv", "--symlinks", env], check=True)
    if not venv_works(python, version):
        raise ValueError(f"O ambiente Python em {env} não inicia ({base or sys.executable}). "
                         "Use outro Python 3.12 (MK8_PYTHON312) e rode a preparação de novo.")
    return python


def main():
    if "--check" in sys.argv:
        check_dependencies()
        if not sdk_ready(vma=True):
            raise ValueError("SDL, cabeçalhos Vulkan ou VMA ausentes ou incompatíveis.")
        return
    if shutil.disk_usage(ROOT).free < 4 * 1024**3 + 256 * 1024**2:
        raise ValueError("Ferramentas Linux requerem espaço além da reserva de 4 GiB.")
    check_dependencies(install=True)
    if not sdk_ready():
        result = subprocess.run([sys.executable, ROOT / "scripts/setup-linux-sdk.py"])
        if result.returncode:
            # The launcher uses the last Python exception in the log as the setup error.
            raise SystemExit(result.returncode)
    setup_vma()
    if not sdk_ready(vma=True):
        raise ValueError("SDL, cabeçalhos Vulkan ou VMA ausentes ou incompatíveis.")
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Instale Python 3.12 x64 com suporte a venv.")
    python = ensure_venv(ROOT / "local/python")
    for requirements in ("upstream/smm2recomp/recomp/tools/requirements-gen.txt", "toolchain/requirements-host.txt"):
        subprocess.run([python, "-I", "-m", "pip", "--isolated", "install", "--only-binary=:all:",
                        "--require-hashes", "-r", ROOT / requirements], check=True)
    tool = ROOT / "tools/mk8-import"
    if not all((tool / name).is_file() for name in ("dotnet/dotnet", "mk8-import.dll", "build-sha256.txt")):
        subprocess.run([python, ROOT / "scripts/setup-import-tool.py"], check=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "toolchain"))
    from messages import configure
    configure()
    main()
