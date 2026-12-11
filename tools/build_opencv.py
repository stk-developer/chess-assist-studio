# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
# Python 3.13 / Windows x64: compile the release's IPP-free OpenCV image modules.
"""Build a private OpenCV package without changing the installed Python packages."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build" / "release" / "opencv"
SOURCE_ARCHIVE = ROOT / "build/release/sources/opencv_python-5.1.0.95.tar.gz"
SOURCE_SHA256 = "3d4a901a458e9503c92610f237850cfc970c66b3f1cc94f45f2942715280ebab"
TOOLCHAIN_NAME = "llvm-mingw-20261202-ucrt-x86_64"
TOOLCHAIN_SHA256 = "89853ceeae5863c9e69b13576d0da910b586aff5b250a3a4c2951cd71b497158"
TOOLCHAIN_URL = ("https://github.com/mstorsjo/llvm-mingw/releases/download/20261202/" +
                 TOOLCHAIN_NAME + ".zip")
TOOLS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Temp/opencode/chess-opencv-tools"
INSTALL = WORK / "install"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def relocate_loader() -> dict[str, str]:
    """Remove CMake's absolute installation paths from the Python loader."""
    python_directory = f"python-{sys.version_info.major}.{sys.version_info.minor}"
    configurations = {
        "cv2/config.py": "# Static OpenCV: no additional compiler DLL directories.\n"
                         "BINARIES_PATHS = [] + BINARIES_PATHS\n",
        f"cv2/config-{sys.version_info.major}.{sys.version_info.minor}.py":
            "PYTHON_EXTENSIONS_PATHS = [\n"
            f"    os.path.join(LOADER_DIR, {python_directory!r})\n"
            "] + PYTHON_EXTENSIONS_PATHS\n",
    }
    hashes = {}
    for relative, content in configurations.items():
        path = INSTALL / relative
        if not path.is_file():
            raise RuntimeError("OpenCV's installed Python loader is missing: " + relative)
        if path.read_text("utf-8") != content:
            path.write_text(content, "utf-8")
        hashes[relative] = digest(path)
    return hashes


def prepare_toolchain() -> Path:
    compiler = TOOLS / TOOLCHAIN_NAME / "bin/x86_64-w64-mingw32-clang++.exe"
    if compiler.is_file():
        return compiler.parent
    TOOLS.mkdir(parents=True, exist_ok=True)
    archive = TOOLS / (TOOLCHAIN_NAME + ".zip")
    if not archive.is_file() or digest(archive) != TOOLCHAIN_SHA256:
        partial = archive.with_suffix(".partial")
        print("Downloading the portable LLVM compiler.", flush=True)
        with requests.get(TOOLCHAIN_URL, stream=True, timeout=(15, 60)) as response:
            response.raise_for_status()
            with partial.open("wb") as stream:
                for chunk in response.iter_content(1024 * 1024):
                    stream.write(chunk)
        if digest(partial) != TOOLCHAIN_SHA256:
            raise RuntimeError("Portable compiler SHA-256 mismatch.")
        partial.replace(archive)
    with zipfile.ZipFile(archive) as package:
        package.extractall(TOOLS)
    if not compiler.is_file():
        raise RuntimeError("Portable LLVM compiler was not found after extraction.")
    return compiler.parent


def build() -> Path:
    if sys.platform != "win32":
        raise RuntimeError("The release OpenCV recipe requires Windows x64.")
    marker = INSTALL / "OPENCV-BUILD.json"
    if marker.exists():
        record = json.loads(marker.read_text("utf-8"))
        extension = INSTALL / record["extension"]
        if extension.is_file() and digest(extension) == record["extension_sha256"]:
            record["relocatable_python_loader"] = True
            record["loader_files_sha256"] = relocate_loader()
            marker.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
            return INSTALL
    if not SOURCE_ARCHIVE.is_file() or digest(SOURCE_ARCHIVE) != SOURCE_SHA256:
        raise RuntimeError("Download the pinned OpenCV source archive before compiling it.")
    compiler_bin = prepare_toolchain()
    build_tools = TOOLS / "python-tools"
    cmake = build_tools / "cmake/data/bin/cmake.exe"
    ninja = build_tools / "bin/ninja.exe"
    if not cmake.is_file() or not ninja.is_file():
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                        "--target", str(build_tools), "cmake==4.5.1", "ninja==1.13.2"], check=True)
    source_root = WORK / "source"
    source = source_root / "opencv_python-5.1.0.95/opencv"
    if not (source / "CMakeLists.txt").is_file():
        source_root.mkdir(parents=True, exist_ok=True)
        with tarfile.open(SOURCE_ARCHIVE, "r:gz") as archive:
            archive.extractall(source_root, filter="data")
    # LLVM libc++ requires the standard header declaring std::back_inserter.
    # The exact one-line compatibility patch ships in packaging/.
    binding = source / "modules/python/src2/cv2.cpp"
    binding_text = binding.read_text("utf-8")
    if "#include <iterator>" not in binding_text:
        anchor = '#include "cv2.hpp"'
        if binding_text.count(anchor) != 1:
            raise RuntimeError("The pinned OpenCV binding source changed unexpectedly.")
        binding.write_text(binding_text.replace(anchor, anchor + "\n#include <iterator>"), "utf-8")
    import numpy
    python_root = Path(sys.base_prefix)
    python_library = python_root / "libs" / ("python" + str(sys.version_info.major) +
                                           str(sys.version_info.minor) + ".lib")
    environment = os.environ.copy()
    environment["PATH"] = str(compiler_bin) + os.pathsep + environment.get("PATH", "")
    binary = WORK / "cmake"
    flags = [
        "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        "-DCMAKE_MAKE_PROGRAM=" + ninja.as_posix(),
        "-DCMAKE_C_COMPILER=" + (compiler_bin / "x86_64-w64-mingw32-clang.exe").as_posix(),
        "-DCMAKE_CXX_COMPILER=" + (compiler_bin / "x86_64-w64-mingw32-clang++.exe").as_posix(),
        "-DCMAKE_INSTALL_PREFIX=" + INSTALL.as_posix(),
        "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
        "-DCMAKE_CXX_FLAGS=-static", "-DCMAKE_SHARED_LINKER_FLAGS=-static",
        "-DCMAKE_MODULE_LINKER_FLAGS=-static",
        "-DBUILD_LIST=core,imgproc,imgcodecs,python3", "-DBUILD_SHARED_LIBS=OFF",
        "-DBUILD_TESTS=OFF", "-DBUILD_PERF_TESTS=OFF", "-DBUILD_EXAMPLES=OFF",
        "-DBUILD_opencv_apps=OFF", "-DBUILD_JAVA=OFF", "-DBUILD_opencv_python2=OFF",
        "-DBUILD_opencv_python3=ON", "-DOPENCV_PYTHON3_INSTALL_PATH=" + INSTALL.as_posix(),
        "-DPYTHON3_EXECUTABLE=" + Path(sys.executable).as_posix(),
        "-DPYTHON_DEFAULT_EXECUTABLE=" + Path(sys.executable).as_posix(),
        "-DPYTHON3_LIMITED_API=OFF",
        "-DPYTHON3_INCLUDE_DIR=" + (python_root / "include").as_posix(),
        "-DPYTHON3_LIBRARY=" + python_library.as_posix(),
        "-DPYTHON3_NUMPY_INCLUDE_DIRS=" + Path(numpy.get_include()).as_posix(),
        "-DPYTHON3_PACKAGES_PATH=" + INSTALL.as_posix(),
        "-DWITH_IPP=OFF", "-DBUILD_IPP_IW=OFF", "-DWITH_ITT=OFF", "-DWITH_OPENCL=OFF",
        "-DWITH_TBB=OFF", "-DWITH_OPENMP=OFF", "-DWITH_LAPACK=OFF", "-DWITH_EIGEN=OFF",
        "-DBUILD_CLAPACK=OFF", "-DBUILD_ITT=OFF",
        "-DWITH_FFMPEG=OFF", "-DWITH_MSMF=OFF", "-DWITH_DSHOW=OFF", "-DWITH_WIN32UI=OFF",
        "-DWITH_OPENEXR=OFF", "-DWITH_TIFF=OFF", "-DWITH_WEBP=OFF", "-DWITH_AVIF=OFF",
        "-DWITH_JPEGXL=OFF", "-DWITH_JASPER=OFF", "-DWITH_OPENJPEG=OFF",
        "-DWITH_PROTOBUF=OFF", "-DWITH_FLATBUFFERS=OFF", "-DWITH_VTK=OFF",
        "-DBUILD_ZLIB=ON", "-DBUILD_PNG=ON", "-DBUILD_JPEG=ON", "-DWITH_PNG=ON",
        "-DWITH_JPEG=ON", "-DCPU_BASELINE=SSE2", "-DCPU_DISPATCH=",
        "-DWITH_HARFBUZZ=ON", "-DBUILD_HARFBUZZ=ON", "-DWITH_UNIFONT=OFF",
        "-DWITH_ITALICFONT=OFF", "-DENABLE_LIBJPEG_TURBO_SIMD=OFF",
        "-DOPENCV_ENABLE_NONFREE=OFF", "-DOPENCV_GENERATE_PKGCONFIG=OFF",
    ]
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "configure-command.json").write_text(json.dumps(flags, indent=2) + "\n", "utf-8")
    subprocess.run([str(cmake), "-S", str(source), "-B", str(binary), *flags],
                   env=environment, check=True)
    subprocess.run([str(cmake), "--build", str(binary), "--parallel", str(min(os.cpu_count() or 2, 8))],
                   env=environment, check=True)
    subprocess.run([str(cmake), "--install", str(binary)], env=environment, check=True)
    extensions = list(INSTALL.rglob("cv2*.pyd"))
    if len(extensions) != 1:
        raise RuntimeError("Expected exactly one compiled OpenCV Python extension.")
    extension = extensions[0]
    loader_hashes = relocate_loader()
    environment["PYTHONPATH"] = str(INSTALL)
    subprocess.run([sys.executable, "-c",
                    "import cv2,pathlib,os; "
                    "assert pathlib.Path(cv2.__file__).is_relative_to(pathlib.Path(os.environ['PYTHONPATH'])); "
                    "info=cv2.getBuildInformation(); print(info); "
                    "assert 'ippicv' not in info.lower(); assert 'ippiw' not in info.lower(); "
                    "assert 'ipphal' not in info.lower(); "
                    "import re; assert re.search(r'^\\s*Intel IPP:\\s+NO\\s*$',info,re.M); "
                    "import numpy as np; image=np.zeros((16,16,3),np.uint8); "
                    "assert cv2.imencode('.png',image)[0]; "
                    "assert cv2.GaussianBlur(image,(3,3),0).shape==image.shape; "
                    "cv2.putText(image,'e4',(0,12),cv2.FONT_HERSHEY_SIMPLEX,0.3,(0,255,0),1)"],
                   env={**environment, "PATH": str(Path(environment.get("SystemRoot", r"C:\Windows")) / "System32")},
                   cwd=WORK, check=True)
    record = {"opencv_version": "5.1.0", "source_archive": SOURCE_ARCHIVE.name,
              "source_sha256": SOURCE_SHA256, "toolchain_url": TOOLCHAIN_URL,
              "source_patch": "packaging/opencv-llvm-iterator.patch",
              "source_patch_sha256": digest(ROOT / "packaging/opencv-llvm-iterator.patch"),
              "toolchain_sha256": TOOLCHAIN_SHA256, "cmake": "4.5.1", "ninja": "1.13.2",
              "flags": [flag.replace(TOOLS.as_posix(), "<BUILD_TOOLS>")
                        .replace(ROOT.as_posix(), "<SOURCE_ROOT>")
                        .replace(python_root.as_posix(), "<PYTHON_ROOT>")
                        for flag in flags],
              "extension": extension.relative_to(INSTALL).as_posix(),
              "relocatable_python_loader": True, "loader_files_sha256": loader_hashes,
              "extension_sha256": digest(extension), "intel_ipp": False, "ffmpeg": False}
    marker.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
    print("Verified IPP-free OpenCV:", INSTALL, flush=True)
    return INSTALL


if __name__ == "__main__":
    build()
