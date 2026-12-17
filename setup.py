"""
Custom build that compiles libMarvinSDK.so and libKine.so,
then places them inside SDK_PYTHON (the marvin_robot package)
so setuptools picks them up as package-data.

Since 2026-12 the package is Tianji's contrlSDK100343. It is for controller
firmware 1003_43 and newer, and older firmware is not supported (see
SDK100343.md). Sources:
  contrlSDK100343/  -> libMarvinSDK.so
  kinematicsSDK/    -> libKine.so
  SDK_PYTHON/       -> fx_robot.py, fx_kine.py
These come from upstream cynthia-you/TJ_FX_ROBOT_CONTRL_SDK master (see
SDK100343.md for the exact commit), plus a small macOS port in contrlSDK100343/
(CMPL_MAC, USE_SINGLE_SOCK). On Linux the libraries are compiled with upstream's
makefile flags and link order. The old contrlSDK/ is kept in the tree for
reference only and is not built.
"""

import os
import re
import subprocess
import glob
import shutil
import sys
from setuptools import setup
from setuptools.command.build_py import build_py

# Use the directory containing this file as root.
# In an isolated build (pixi/uv) this will be the unpacked sdist.
ROOT = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(ROOT, "SDK_PYTHON")
LIB_DIR = os.path.join(ROOT, "lib")

IS_MACOS = sys.platform == "darwin"

if IS_MACOS:
    CXX = os.environ.get("CXX", "clang++")
    CXXFLAGS = ["-Wall", "-w", "-O2", "-fPIC", "-shared", "-std=c++17"]
    LIBS = ["-lpthread"]
    # CMPL_MAC reuses the POSIX code paths; USE_SINGLE_SOCK sends from the
    # bound receive socket so replies are not dropped by the macOS firewall.
    CONTRL_FLAGS = ["-DCMPL_MAC", "-DUSE_SINGLE_SOCK"]
    LIB_EXT = ".dylib"
else:
    CXX = os.environ.get("CXX", "g++")
    # Upstream makefiles: contrlSDK100343/makefile and kinematicsSDK/makefile.
    CXXFLAGS = ["-Wall", "-O2", "-fPIC", "-shared"]
    LIBS = ["-lpthread", "-lrt"]
    CONTRL_FLAGS = ["-DCMPL_LIN"]
    LIB_EXT = ".so"

SYMLINK_DIRS = ("DEMO_C++", "DEMO_PYTHON", "contrlSDK100343", "kinematicsSDK")


def makefile_glob_order(names):
    """Order sources like a ``*.cpp`` shell glob in an en_US locale.

    That is the order upstream's makefiles link them in, and the linked
    library's bytes depend on it.
    """
    return sorted(names, key=lambda n: (re.sub(r"[^0-9a-z]", "", n.lower()), n))


def compile_lib(name, src_dir, extra_flags=None):
    """Compile one shared library into lib/ and copy it into SDK_PYTHON/."""
    src_path = os.path.join(ROOT, src_dir)
    sources = makefile_glob_order(
        os.path.basename(p) for p in glob.glob(os.path.join(src_path, "*.cpp"))
    )
    if not sources:
        raise FileNotFoundError(
            f"no C++ sources in {src_path}\n"
            f"  ROOT={ROOT}\n"
            f"  cwd={os.getcwd()}\n"
            f"  contents={os.listdir(ROOT)}"
        )
    os.makedirs(LIB_DIR, exist_ok=True)
    out = os.path.join(LIB_DIR, name)
    cmd = [CXX] + sources + CXXFLAGS + ["-o", out] + LIBS + (extra_flags or [])
    print(f"  compiling {name} from {src_dir}/ ...")
    subprocess.check_call(cmd, cwd=src_path)

    # Copy .so into the package dir so setuptools includes it
    dest = os.path.join(PKG_DIR, name)
    if os.path.lexists(dest):
        os.remove(dest)
    shutil.copy2(out, dest)


def refresh_symlinks():
    """Symlink lib/*.so into legacy consumer directories (skip in isolated builds)."""
    for dest in SYMLINK_DIRS:
        dest_dir = os.path.join(ROOT, dest)
        if not os.path.isdir(dest_dir):
            continue
        for lib in ("libMarvinSDK" + LIB_EXT, "libKine" + LIB_EXT):
            link = os.path.join(dest_dir, lib)
            target = os.path.join(LIB_DIR, lib)
            if os.path.lexists(link):
                os.remove(link)
            # Use copy in case symlinks aren't supported (isolated builds)
            try:
                os.symlink(target, link)
            except OSError:
                shutil.copy2(target, link)


class BuildAndCopy(build_py):
    """Compile the C++ shared libs before collecting Python packages."""

    def run(self):
        if sys.platform.startswith("linux") or IS_MACOS:
            compile_lib("libMarvinSDK" + LIB_EXT, "contrlSDK100343", extra_flags=CONTRL_FLAGS)
            compile_lib("libKine" + LIB_EXT, "kinematicsSDK")
            refresh_symlinks()
        else:
            print(f"  WARNING: not building the Marvin SDK on {sys.platform}; "
                  "the package installs without libraries and Marvin_Robot() "
                  "will fail. Build on Linux or macOS.")
        super().run()


setup(
    name="marvin_robot",
    version="0.1.0",
    packages=["marvin_robot"],
    package_dir={"marvin_robot": "SDK_PYTHON"},
    # Only the libraries built above (plus upstream's prebuilt libInterfCheck.so
    # for fx_interference.py). Upstream's other prebuilt .so/.dll files in
    # SDK_PYTHON/ are not shipped, so a skipped build cannot fall back to them.
    package_data={"marvin_robot": [
        "libMarvinSDK.so", "libKine.so",
        "libMarvinSDK.dylib", "libKine.dylib",
        "libInterfCheck.so",
    ]},
    cmdclass={"build_py": BuildAndCopy},
)
