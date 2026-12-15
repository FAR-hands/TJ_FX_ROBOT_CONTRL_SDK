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
These are upstream cynthia-you/TJ_FX_ROBOT_CONTRL_SDK master aedc255. The
libraries are compiled with upstream's makefile flags and link order, which
reproduces the hardware-tested dex5 build byte for byte. The old contrlSDK/ is
kept in the tree for reference only and is not built.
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

CXX = os.environ.get("CXX", "g++")
# Upstream makefiles: contrlSDK100343/makefile and kinematicsSDK/makefile.
CXXFLAGS = ["-Wall", "-O2", "-fPIC", "-shared"]
LIBS = ["-lpthread", "-lrt"]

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
        for lib in ("libMarvinSDK.so", "libKine.so"):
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
        if sys.platform.startswith("linux"):
            compile_lib("libMarvinSDK.so", "contrlSDK100343", extra_flags=["-DCMPL_LIN"])
            compile_lib("libKine.so", "kinematicsSDK")
            refresh_symlinks()
        else:
            # Upstream's contrlSDK100343 has no macOS port (no CMPL_MAC), and its
            # fx_robot.py / fx_kine.py load .so (Linux) or .dll (Windows) only.
            print(f"  WARNING: not building the Marvin SDK on {sys.platform}; "
                  "the package installs without libraries and Marvin_Robot() "
                  "will fail. Build on Linux.")
        super().run()


setup(
    name="marvin_robot",
    version="0.1.0",
    packages=["marvin_robot"],
    package_dir={"marvin_robot": "SDK_PYTHON"},
    package_data={"marvin_robot": ["*.so", "*.dylib", "*.dll"]},
    cmdclass={"build_py": BuildAndCopy},
)
