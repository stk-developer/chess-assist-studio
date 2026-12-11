# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
# Python 3.13 / Windows x64: build an EXE folder, notices and release ZIPs.
"""Run after installing requirements-build.txt; see BUILDING.md."""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
import hashlib
import importlib.metadata as metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import requests
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "release"
DIST = ROOT / "dist"
RELEASES = DIST / "releases"
APP = DIST / "ChessAssistStudio"
QT_MODULES = ("qtbase", "qtsvg", "qtimageformats", "qttranslations")


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def version() -> str:
    tree = ast.parse((ROOT / "chessbot" / "branding.py").read_text("utf-8"))
    for item in tree.body:
        if isinstance(item, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "VERSION" for target in item.targets):
            return ast.literal_eval(item.value)
    raise RuntimeError("Application VERSION was not found.")


def installed_packages() -> list[metadata.Distribution]:
    selected = []
    for line in (ROOT / "requirements-build.txt").read_text("utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        requirement = Requirement(line)
        distribution = metadata.distribution(requirement.name)
        if distribution.version not in requirement.specifier:
            raise RuntimeError(f"Install requirements-build.txt: {requirement.name} "
                               f"is {distribution.version}, expected {requirement.specifier}.")
        selected.append(distribution)
    return selected


def source_record(distribution: metadata.Distribution) -> dict:
    name = canonicalize_name(distribution.metadata["Name"])
    cache = BUILD / "metadata" / f"{name}-{distribution.version}.json"
    if cache.exists():
        return json.loads(cache.read_text("utf-8"))
    response = requests.get(f"https://pypi.org/pypi/{name}/{distribution.version}/json",
                            timeout=(15, 45))
    response.raise_for_status()
    payload = response.json()
    archives = [{"filename": item["filename"], "url": item["url"],
                 "sha256": item["digests"]["sha256"], "size": item["size"]}
                for item in payload["urls"] if item["packagetype"] == "sdist"]
    license_name = (distribution.metadata.get("License-Expression") or
                    distribution.metadata.get("License") or "See bundled license text")
    if "\n" in license_name or len(license_name) > 180:
        license_name = "See bundled license text"
    record = {"name": name, "version": distribution.version, "license": license_name,
              "source_archives": archives, "project_urls": payload["info"].get("project_urls") or {}}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
    return record


def check_frozen_inventory(distributions: list[metadata.Distribution]) -> None:
    """Do not silently omit optional libraries discovered by PyInstaller."""
    inventory = BUILD / "pyinstaller" / "ChessAssistStudio" / "Analysis-00.toc"
    if not inventory.is_file():
        raise RuntimeError("PyInstaller's module inventory is missing.")
    analysis = ast.literal_eval(inventory.read_text("utf-8"))
    module_roots = set()

    def inspect(item):
        if not isinstance(item, (tuple, list)):
            return
        if (len(item) >= 3 and isinstance(item[0], str) and
                isinstance(item[1], str) and item[2] in ("PYMODULE", "PYSOURCE")):
            module_roots.add(item[0].split(".")[0])
        for child in item:
            if isinstance(child, (tuple, list)):
                inspect(child)

    inspect(analysis)
    module_distributions = metadata.packages_distributions()
    pinned = {canonicalize_name(item.metadata["Name"]) for item in distributions}
    actual = {canonicalize_name(name) for module in module_roots
              for name in module_distributions.get(module, [])}
    missing = sorted(actual - pinned)
    if missing:
        raise RuntimeError("Pin and license these additional frozen packages: " + ", ".join(missing))


def qt_sources() -> list[dict]:
    qt_version = metadata.version("PyQt6-Qt6")
    series = ".".join(qt_version.split(".")[:2])
    records = []
    for module in QT_MODULES:
        filename = f"{module}-everywhere-src-{qt_version}.tar.xz"
        url = f"https://download.qt.io/archive/qt/{series}/{qt_version}/submodules/{filename}"
        response = requests.get(url + ".sha256", timeout=(15, 45))
        response.raise_for_status()
        digest = response.text.split()[0].lower()
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise RuntimeError("Invalid official Qt SHA-256: " + filename)
        records.append({"filename": filename, "url": url, "sha256": digest})
    return records


def download_source(record: dict) -> Path:
    filename = record["filename"]
    if Path(filename).name != filename:
        raise RuntimeError("Unsafe archive filename from metadata.")
    target = BUILD / "sources" / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and sha256(target) == record["sha256"]:
        return target
    partial = target.with_suffix(target.suffix + ".partial")
    with requests.get(record["url"], timeout=(15, 60), stream=True) as response:
        response.raise_for_status()
        with partial.open("wb") as stream:
            for chunk in response.iter_content(1024 * 1024):
                stream.write(chunk)
    if sha256(partial) != record["sha256"]:
        partial.unlink(missing_ok=True)
        raise RuntimeError("Source SHA-256 mismatch: " + filename)
    partial.replace(target)
    print("Verified source:", filename, flush=True)
    return target


def copy_licenses(distributions: list[metadata.Distribution]) -> None:
    for distribution in distributions:
        name = canonicalize_name(distribution.metadata["Name"])
        for entry in distribution.files or []:
            relative = Path(str(entry))
            if ".." in relative.parts:
                continue
            if not any(word in relative.name.lower() for word in ("license", "copying", "notice", "authors")):
                continue
            source = Path(distribution.locate_file(entry))
            if source.is_file():
                target = APP / "licenses" / f"{name}-{distribution.version}" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.exists():
        raise RuntimeError("CPython LICENSE.txt is missing.")
    target = APP / "licenses" / f"Python-{platform.python_version()}" / "LICENSE.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(python_license, target)
    # Qt's wheel notice alone does not contain the Qt modules' full license texts.
    for archive in (BUILD / "sources").glob("qt*-everywhere-src-*.tar.xz"):
        with tarfile.open(archive, "r:xz") as source:
            for entry in source.getmembers():
                relative = Path(entry.name)
                if not entry.isfile() or ".." in relative.parts:
                    continue
                if "LICENSES" not in relative.parts and relative.name not in ("LICENSE", "LICENSE.txt"):
                    continue
                target = APP / "licenses" / "Qt" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                content = source.extractfile(entry)
                if content is not None:
                    with content, target.open("wb") as stream:
                        shutil.copyfileobj(content, stream)


def write_notices(records: list[dict], qt_archives: list[dict], native_archives: list[dict]) -> None:
    tag = "v" + version()
    lines = ["# Third-party licenses and corresponding source", "", "made by stk developer", "",
             f"This inventory accompanies Chess Assist Studio {tag} for Windows x64.",
             "Application code: GPL-3.0-only plus the reasonable attribution term in NOTICE.",
             "Dependencies retain their original copyright and license terms.", "",
             "Full installed dependency license texts are in the adjacent `licenses/` folder.",
             "The inventory includes runtime components and tools used to build this release.", "",
             "## Corresponding source", "",
             f"Application source: https://github.com/stk-developer/chess-assist-studio/tree/{tag}",
             f"Release source archives: https://github.com/stk-developer/chess-assist-studio/releases/tag/{tag}", "",
             "The release's third-party-sources ZIP mirrors the exact upstream archives below.",
             "Every source input is verified against its pinned SHA-256 before packaging.",
             "NATIVE-SOURCES.json distinguishes published checksums from locally measured content pins.",
             "The application source ZIP includes BUILDING.md, the PyInstaller specification,",
             "the exact dependency pins, and scripts for rebuilding against modified libraries.",
             "OpenCV has a one-line standard <iterator> header compatibility patch for LLVM libc++.",
             "The patch is included in application source at packaging/opencv-llvm-iterator.patch.",
             "Other upstream dependency sources are unmodified by this project.", "",
             "Qt DLLs and plugins are dynamically loaded from `_internal/PyQt6/Qt6/`.",
             "You may replace them with compatible modified builds, or rebuild the application.",
             "pynput source is mirrored as well; replace/install the modified package and rebuild.",
             "OpenCV is rebuilt from the pinned source with tools/build_opencv.py.",
             "The core, imgproc, imgcodecs, geometry/flann dependencies and Python bindings are included.",
             "Intel IPP, video backends and optional external fonts are disabled.",
             "The installed Python loader uses relative paths so the ZIP is portable.",
             "The exact compiler, source hash and configuration are in OPENCV-BUILD.json.",
             "OpenCV's unused FFmpeg video DLL is excluded; still-image processing remains included.",
             "Qt's optional Mesa software renderer opengl32sw.dll is excluded.",
             "Stockfish is not bundled. It is downloaded separately from its official release.", "",
             "CPython " + platform.python_version() + ": https://www.python.org/ftp/python/" +
             platform.python_version() + "/Python-" + platform.python_version() + ".tar.xz", ""]
    for record in sorted(records, key=lambda item: item["name"]):
        lines += [f"## {record['name']} {record['version']}", "", f"License: {record['license']}", ""]
        for archive in record["source_archives"]:
            lines += [f"Source: {archive['url']}", f"SHA-256: `{archive['sha256']}`", ""]
        if not record["source_archives"]:
            lines += ["Upstream source is listed with the Qt archives below.", ""]
    lines += ["## Qt source modules", ""]
    for archive in qt_archives:
        lines += [f"Source: {archive['url']}", f"SHA-256: `{archive['sha256']}`", ""]
    lines += ["## Native library sources and build recipes", ""]
    for archive in native_archives:
        lines += [f"### {archive['component']} {archive.get('version', '')}", "",
                  f"Source: {archive['url']}", f"SHA-256: `{archive['sha256']}`", ""]
        if archive.get("build_recipe"):
            lines += ["Build recipe: " + str(archive["build_recipe"]), ""]
    (APP / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines), "utf-8")


def make_archive(target: Path, files: list[tuple[Path, str]], compress=True) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED,
                         compresslevel=6 if compress else None) as archive:
        for source, destination in sorted(files, key=lambda item: item[1]):
            archive.write(source, destination)
    with zipfile.ZipFile(target) as archive:
        problem = archive.testzip()
        if problem:
            raise RuntimeError("Corrupt ZIP entry: " + problem)
    print("Created:", target.name, "SHA-256:", sha256(target), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-build", action="store_true", help="Repackage an existing EXE folder.")
    args = parser.parse_args()
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        parser.error("Build this release on 64-bit Windows.")
    BUILD.mkdir(parents=True, exist_ok=True)
    distributions = installed_packages()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        records = list(pool.map(source_record, distributions))
    qt_archives = qt_sources()
    from native_sources import records as native_records
    native_archives = native_records()
    archives = [item for record in records for item in record["source_archives"]] + qt_archives + native_archives
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download_source, archives))
    from build_opencv import build as build_opencv
    custom_opencv = build_opencv()
    if not args.skip_build:
        environment = os.environ.copy()
        environment["CHESS_ASSIST_OPENCV_DIR"] = str(custom_opencv)
        environment["PYTHONPATH"] = os.pathsep.join(
            [str(custom_opencv), str(ROOT), environment.get("PYTHONPATH", "")])
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                        "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
                        str(ROOT / "packaging" / "ChessAssistStudio.spec")], cwd=ROOT,
                       env=environment, check=True)
    if not (APP / "ChessAssistStudio.exe").is_file():
        raise RuntimeError("The built Windows EXE was not found.")
    check_frozen_inventory(distributions)
    opencv_build = json.loads((custom_opencv / "OPENCV-BUILD.json").read_text("utf-8"))
    extensions = list((APP / "_internal").rglob("cv2*.pyd"))
    if len(extensions) != 1 or sha256(extensions[0]) != opencv_build["extension_sha256"]:
        raise RuntimeError("The EXE folder must contain the verified IPP-free OpenCV extension.")
    if not opencv_build.get("relocatable_python_loader"):
        raise RuntimeError("OpenCV's Python loader must use portable relative paths.")
    for relative, expected in opencv_build["loader_files_sha256"].items():
        if sha256(APP / "_internal" / relative) != expected:
            raise RuntimeError("The frozen OpenCV loader differs from the portable build: " + relative)
    from build_opencv import TOOLS as opencv_tools
    opencv_build["flags"] = [flag.replace(opencv_tools.as_posix(), "<BUILD_TOOLS>")
                             .replace(ROOT.as_posix(), "<SOURCE_ROOT>")
                             .replace(Path(sys.base_prefix).as_posix(), "<PYTHON_ROOT>")
                             for flag in opencv_build["flags"]]
    (APP / "OPENCV-BUILD.json").write_text(json.dumps(opencv_build, indent=2) + "\n", "utf-8")
    shutil.copy2(ROOT / "packaging/native-sources.json", APP / "NATIVE-SOURCES.json")
    for name in ("LICENSE", "NOTICE", "AUTHORS.md", "BUILDING.md", "requirements-build.txt"):
        shutil.copy2(ROOT / name, APP / name)
    shutil.copy2(ROOT / "packaging" / "WINDOWS-README.txt", APP / "README.txt")
    copy_licenses(distributions)
    from release_licenses import collect_extra_licenses
    collect_extra_licenses(APP, BUILD / "sources")
    write_notices(records, qt_archives, native_archives)
    from PyQt6.QtCore import QT_VERSION_STR, PYQT_VERSION_STR, qVersion
    inventory = {"application_version": version(), "python_version": platform.python_version(),
                 "architecture": "windows-x64", "packages": records, "qt_sources": qt_archives,
                 "qt_versions": {"runtime": qVersion(), "pyqt": PYQT_VERSION_STR,
                                 "pyqt_compile_time_qt": QT_VERSION_STR},
                 "native_sources": native_archives, "opencv_build": opencv_build,
                 "native_files": sorted(path.relative_to(APP).as_posix() for path in APP.rglob("*")
                                        if path.suffix.lower() in (".dll", ".pyd"))}
    (APP / "BUILD-INFO.json").write_text(json.dumps(inventory, indent=2) + "\n", "utf-8")
    forbidden = {"config.json", "run.log"}
    for path in APP.rglob("*"):
        relative = path.relative_to(APP)
        if path.name in forbidden or relative.parts[0] in ("profiles", "engines", "logs"):
            raise RuntimeError("Private runtime content entered the bundle: " + str(relative))
        if path.name.lower().startswith("opencv_videoio_ffmpeg"):
            raise RuntimeError("Unused FFmpeg runtime was not excluded.")
        if path.name.lower() == "opengl32sw.dll":
            raise RuntimeError("Optional Mesa software renderer was not excluded.")
    prefix = "Chess-Assist-Studio-v" + version()
    make_archive(RELEASES / (prefix + "-windows-x64.zip"),
                 [(path, "ChessAssistStudio/" + path.relative_to(APP).as_posix())
                  for path in APP.rglob("*") if path.is_file()])
    source_files = [(BUILD / "sources" / record["filename"], record["filename"]) for record in archives]
    source_files += [(APP / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
                     (APP / "BUILD-INFO.json", "BUILD-INFO.json"),
                     (APP / "NATIVE-SOURCES.json", "NATIVE-SOURCES.json"),
                     (APP / "OPENCV-BUILD.json", "OPENCV-BUILD.json"),
                     (ROOT / "packaging/opencv-llvm-iterator.patch", "opencv-llvm-iterator.patch"),
                     (ROOT / "tools/build_opencv.py", "build_opencv.py")]
    make_archive(RELEASES / (prefix + "-third-party-sources.zip"), source_files, compress=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
