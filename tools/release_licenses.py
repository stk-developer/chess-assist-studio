# Python 3.13 / Windows x64; tools/release_licenses.py; release notice collection.
# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Supplement a staged Windows package with complete third-party notices.

Integration in tools/build_windows.py, after its existing copy_licenses call
and before creating the Windows ZIP::

    from release_licenses import collect_extra_licenses
    collected = collect_extra_licenses(APP, BUILD / "sources")

Run from the same Python environment used by PyInstaller. ``source_dir`` must
contain the already downloaded, verified ``qt*-everywhere-src-*.tar.xz`` files.
The helper performs no network access and does not build anything. It returns
the sorted destination Paths, including its JSON provenance index.

Qt archive paths are preserved under ``licenses/Qt/<archive-root>/``. This
includes COPYING*, LICENSE*, NOTICE*, AUTHORS*, entire LICENSES directories,
qt_attribution.json, and every LicenseFile referenced by that metadata (also
lists and references to parent directories within the same archive root).
Qt 6.12.1 has literal newlines inside some JSON strings; those are accepted
while the original attribution files are copied without any transformation.
Archive links are resolved only to regular files inside the same source tree.
Missing references, invalid metadata, unsafe paths, and changed input hashes
raise an exception instead of silently dropping notices.

The complete installed Pillow and cryptography wheel license directories are
copied byte for byte, retaining combined dependency notices and files whose
names do not contain "license". Checked-in inputs in ``packaging/legal/`` add
PyGetWindow 0.0.9's upstream BSD notice, Expat 2.6.3's COPYING, MouseInfo 0.1.3's
author/GPL-3.0-or-later notice, and OpenSSL 3.0.15 / 4.0.3 LICENSE and AUTHORS.
The project's unmodified LICENSE supplies MouseInfo's complete GPLv3 text.
PROVENANCE.json records notice URLs, versions, source evidence, and SHA-256s;
update those version-specific inputs when upgrading the release dependencies.
Compiler runtime inputs preserve the LLVM 23.1.7 generic and component-specific
libc++, libc++abi, libunwind, and compiler-rt licenses (commit 6532c21545b74e8d)
and the MinGW-w64 15.0.0alpha runtime/winpthreads notices from the official
llvm-mingw-20261202-ucrt-x86_64 toolchain. They are checked in and hash-pinned;
the build never downloads notices or depends on the original toolchain path.

For the custom OpenCV 5.1 build, source is read from the adjacent
``source_dir.parent/opencv/source/opencv_python-5.1.0.95/opencv`` directory,
falling back to the cached opencv_python-5.1.0.95.tar.gz. The selected modules
are core, imgproc, imgcodecs, python, geometry, and flann; bundled HarfBuzz,
libpng, zlib, libjpeg-turbo, and the default Rubik font are included. The
stale ``licenses/opencv-python-5.1.0.95/`` wheel notice tree is replaced with
these rebuilt-source notices, including source-header attributions, and a
scope note listing disabled components. This is the only replaced notice
directory; replacement is staged and restored on a failed directory swap.

Only ``app_dir/licenses/`` is written. Identical existing files are retained;
different existing notices outside that OpenCV directory cause FileExistsError.
``EXTRA_LICENSES.json`` is regenerated deterministically with each collected
file's hash and origin. This helper supplies notices, not dependency sources.

For a separate staging directory::

    python -B tools/release_licenses.py --app-dir STAGING --source-dir build/release/sources
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
import posixpath
import re
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
LEGAL_INPUTS = ROOT / "packaging" / "legal"
Plan = dict[PurePosixPath, tuple[bytes, dict]]
OPENCV_NOTICES = PurePosixPath("licenses/opencv-python-5.1.0.95")
OPENCV_MODULES = ("core", "imgproc", "imgcodecs", "python", "geometry", "flann")
OPENCV_LIBRARIES = ("harfbuzz", "libpng", "zlib", "libjpeg-turbo", "dlpack")


def _relative_path(value: str) -> PurePosixPath:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    if (not path.parts or path.is_absolute() or ".." in path.parts
            or any(":" in part or "\x00" in part for part in path.parts)):
        raise ValueError(f"Unsafe notice path: {value!r}")
    return path


def _reference_path(parent: PurePosixPath, reference: str) -> PurePosixPath:
    reference = reference.replace("\\", "/")
    if not reference or reference.startswith("/") or ":" in reference:
        raise ValueError(f"Unsafe license reference: {reference!r}")
    target = _relative_path(posixpath.normpath(str(parent / reference)))
    if target.parts[0] != parent.parts[0]:
        raise ValueError(f"License reference leaves its source tree: {reference!r}")
    return target


def _license_references(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "LicenseFile":
                references = child if isinstance(child, list) else [child]
                for reference in references:
                    if not isinstance(reference, str) or not reference.strip():
                        raise ValueError(f"Invalid LicenseFile value: {reference!r}")
                    yield reference
            else:
                yield from _license_references(child)
    elif isinstance(value, list):
        for child in value:
            yield from _license_references(child)


def _include(plan: Plan, relative: PurePosixPath, payload: bytes, origin: dict) -> None:
    if relative.parts[0] != "licenses":
        raise ValueError(f"Notice destination is outside licenses/: {relative}")
    if relative in plan and plan[relative] != (payload, origin):
        raise ValueError(f"Conflicting notice inputs: {relative}")
    plan[relative] = payload, origin


def _qt_notices(source_dir: Path, plan: Plan) -> None:
    archives = sorted(source_dir.glob("qt*-everywhere-src-*.tar.xz"))
    if not archives:
        raise FileNotFoundError(f"No verified Qt source archives in {source_dir}")
    for archive_path in archives:
        regular: set[PurePosixPath] = set()
        links: dict[PurePosixPath, PurePosixPath] = {}
        wanted: set[PurePosixPath] = set()
        # Two streaming passes avoid repeatedly decompressing an archive when
        # LicenseFile points backwards, or to a name such as MIT_LICENSE.txt.
        with tarfile.open(archive_path, "r|xz") as archive:
            for member in archive:
                if member.isdir():
                    continue
                path = _relative_path(member.name)
                if path in regular or path in links:
                    raise ValueError(f"Duplicate Qt archive member: {member.name}")
                if member.isfile():
                    regular.add(path)
                elif member.issym():
                    links[path] = _reference_path(path.parent, member.linkname)
                elif member.islnk():
                    target = _relative_path(member.linkname)
                    if target.parts[0] != path.parts[0]:
                        raise ValueError(f"Hard link leaves Qt source tree: {member.name}")
                    links[path] = target
                else:
                    raise ValueError(f"Unsupported Qt archive member: {member.name}")
                name = path.name.casefold()
                if (name.startswith(("copying", "license", "notice", "authors"))
                        or any(part.casefold() == "licenses" for part in path.parts)
                        or name == "qt_attribution.json"):
                    wanted.add(path)
                if name == "qt_attribution.json":
                    if not member.isfile():
                        raise ValueError(f"Attribution metadata must be a file: {member.name}")
                    stream = archive.extractfile(member)
                    assert stream is not None
                    with stream:
                        document = json.loads(stream.read(), strict=False)
                    for reference in _license_references(document):
                        wanted.add(_reference_path(path.parent, reference))

        def resolve(path: PurePosixPath) -> PurePosixPath:
            visited = set()
            while path in links:
                if path in visited:
                    raise ValueError(f"Cyclic Qt license link: {path}")
                visited.add(path)
                path = links[path]
            if path not in regular:
                raise FileNotFoundError(f"{archive_path.name}: missing license file {path}")
            return path

        targets: dict[PurePosixPath, list[PurePosixPath]] = {}
        for path in sorted(wanted):
            targets.setdefault(resolve(path), []).append(path)
        with tarfile.open(archive_path, "r|xz") as archive:
            for member in archive:
                if not member.isfile():
                    continue
                path = _relative_path(member.name)
                if path not in targets:
                    continue
                stream = archive.extractfile(member)
                assert stream is not None
                with stream:
                    payload = stream.read()
                for destination in targets.pop(path):
                    _include(plan, PurePosixPath("licenses/Qt") / destination, payload,
                             {"kind": "qt-source", "archive": archive_path.name,
                              "member": str(destination), "resolved_member": str(path)})
        if targets:
            raise RuntimeError(f"Qt archive changed during collection: {archive_path}")


def _wheel_notices(name: str, plan: Plan) -> None:
    distribution = metadata.distribution(name)
    found = False
    for entry in distribution.files or []:
        path = _relative_path(str(entry)) if ".." not in Path(str(entry)).parts else None
        if path is None:
            continue
        info = next((i for i, part in enumerate(path.parts)
                     if part.casefold().endswith(".dist-info")), None)
        legal_directory = (info is not None and
                           any(part.casefold() in ("licenses", "licences")
                               for part in path.parts[info + 1:-1]))
        if not legal_directory and not path.name.casefold().startswith(
                ("license", "copying", "notice", "authors")):
            continue
        source = Path(distribution.locate_file(entry))
        if source.is_file():
            _include(plan, PurePosixPath("licenses") / f"{name}-{distribution.version}" / path,
                     source.read_bytes(), {"kind": "installed-wheel", "distribution": name,
                                           "version": distribution.version, "member": str(path)})
            found = True
    if not found:
        raise FileNotFoundError(f"No installed license documents for {name}")


def _opencv_notices(source_dir: Path, plan: Plan) -> None:
    version = "opencv_python-5.1.0.95"
    source_root = source_dir.parent / "opencv" / "source" / version / "opencv"
    selected: dict[PurePosixPath, bytes] = {}
    headers: dict[str, list[tuple[str, bytes]]] = {}
    required = {"LICENSE", "COPYRIGHT", "3rdparty/harfbuzz/COPYING",
                "3rdparty/dlpack/LICENSE",
                "3rdparty/libpng/LICENSE", "3rdparty/zlib/LICENSE",
                "3rdparty/libjpeg-turbo/LICENSE.md", "3rdparty/libjpeg-turbo/README.ijg",
                "modules/core/3rdparty/SoftFloat/COPYING.txt",
                "modules/imgproc/fonts/Rubik_OFL.txt"}

    def inspect(relative: PurePosixPath, payload: bytes) -> None:
        parts, name = relative.parts, relative.name.casefold()
        enabled = (len(parts) == 1 or
                   len(parts) > 2 and parts[0] == "modules" and parts[1] in OPENCV_MODULES or
                   len(parts) > 2 and parts[0] == "3rdparty" and parts[1] in OPENCV_LIBRARIES or
                   str(relative) == "doc/LICENSE_BSD.txt")
        if not enabled:
            return
        if (name.startswith(("license", "copying", "notice", "copyright", "authors"))
                or "attribution" in name or name.endswith("_ofl.txt") or name == "readme.ijg"):
            selected[relative] = payload
        # Some built-module notices (notably FLANN) exist only in source
        # comments. Preserve their verbatim text, including end-of-file licenses.
        if (len(parts) > 2 and parts[0] in ("modules", "3rdparty")
                and not any(part in ("test", "perf", "samples", "doc", "misc") for part in parts)
                and relative.suffix.casefold() in (".c", ".h", ".cpp", ".hpp", ".cc")):
            comments = re.findall(rb"/\*.*?\*/|(?:^[ \t]*//[^\r\n]*(?:\r?\n|$))+",
                                  payload, flags=re.DOTALL | re.MULTILINE)
            notices = [comment for comment in comments if re.search(
                rb"copyright|redistribution and use|permission is hereby|software license|SPDX-License",
                comment, flags=re.IGNORECASE)]
            if notices:
                group = "/".join(parts[:2])
                headers.setdefault(group, []).extend((str(relative), notice) for notice in notices)

    if source_root.is_dir():
        origin = {"kind": "rebuilt-opencv-source",
                  "tree": source_root.relative_to(source_dir.parent).as_posix()}
        wrapper_license = (source_root.parent / "LICENSE.txt").read_bytes()
        candidates = list(source_root.iterdir())
        for module in OPENCV_MODULES:
            candidates.extend((source_root / "modules" / module).rglob("*"))
        for library in OPENCV_LIBRARIES:
            candidates.extend((source_root / "3rdparty" / library).rglob("*"))
        candidates.append(source_root / "doc" / "LICENSE_BSD.txt")
        for path in sorted(set(candidates)):
            if path.is_file():
                inspect(_relative_path(path.relative_to(source_root).as_posix()), path.read_bytes())
    else:
        archive_path = source_dir / f"{version}.tar.gz"
        origin = {"kind": "rebuilt-opencv-source", "archive": archive_path.name}
        prefix = version + "/opencv/"
        with tarfile.open(archive_path, "r|gz") as archive:
            for member in archive:
                if member.isfile() and member.name == version + "/LICENSE.txt":
                    stream = archive.extractfile(member)
                    assert stream is not None
                    with stream:
                        wrapper_license = stream.read()
                elif member.isfile() and member.name.startswith(prefix):
                    relative = _relative_path(member.name[len(prefix):])
                    stream = archive.extractfile(member)
                    assert stream is not None
                    with stream:
                        inspect(relative, stream.read())
    missing = required - {str(path) for path in selected}
    if missing or not headers.get("modules/flann"):
        raise FileNotFoundError(f"Incomplete rebuilt OpenCV license sources: {sorted(missing)}; "
                                f"FLANN header notices found: {bool(headers.get('modules/flann'))}")
    _include(plan, OPENCV_NOTICES / "LICENSE.txt", wrapper_license,
             {**origin, "member": "../LICENSE.txt", "component": "opencv-python wrapper"})
    for relative, payload in sorted(selected.items()):
        _include(plan, OPENCV_NOTICES / "opencv" / relative, payload,
                 {**origin, "member": str(relative)})
    for group, notices in sorted(headers.items()):
        sections = [b"Verbatim source comment notices for rebuilt OpenCV.\n"]
        for member, notice in notices:
            sections.extend([b"\n--- " + member.encode("utf-8") + b" ---\n", notice, b"\n"])
        _include(plan, OPENCV_NOTICES / "opencv" / group / "SOURCE_NOTICES.txt",
                 b"".join(sections), {**origin, "source_group": group})


def _replace_opencv(app_dir: Path, plan: Plan) -> list[Path]:
    destination = _destination(app_dir, OPENCV_NOTICES)
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=destination.parent, prefix=".opencv-notices-"))
    backup = staging / "previous"
    current = staging / "current"
    collected = []
    try:
        for relative, (payload, _) in sorted(plan.items()):
            if relative.is_relative_to(OPENCV_NOTICES):
                staged = current.joinpath(*relative.relative_to(OPENCV_NOTICES).parts)
                _write(staged, payload)
                collected.append(_destination(app_dir, relative))
        if destination.exists():
            destination.rename(backup)
        try:
            current.rename(destination)
        except BaseException:
            if backup.exists():
                backup.rename(destination)
            raise
    finally:
        # Retain a recoverable backup if both the swap and rollback failed.
        if not backup.exists() or destination.exists():
            shutil.rmtree(staging)
    return collected


def _pinned_notices(plan: Plan) -> None:
    provenance = (LEGAL_INPUTS / "PROVENANCE.json").read_bytes()
    manifest = json.loads(provenance)
    for record in manifest["files"]:
        path = _relative_path(record["input"])
        payload = LEGAL_INPUTS.joinpath(*path.parts).read_bytes()
        if hashlib.sha256(payload).hexdigest() != record["sha256"]:
            raise ValueError(f"Changed legal input: {path}; verify its upstream provenance")
        _include(plan, _relative_path(record["destination"]), payload,
                 {"kind": "checked-in-notice", **record})
    _include(plan, PurePosixPath("licenses/EXTRA_LICENSE_INPUTS.json"), provenance,
             {"kind": "checked-in-provenance", "member": "packaging/legal/PROVENANCE.json"})
    gpl = (ROOT / "LICENSE").read_bytes()
    if b"GNU GENERAL PUBLIC LICENSE" not in gpl[:200] or b"Version 3" not in gpl[:200]:
        raise ValueError("Project LICENSE must contain the unmodified GNU GPL version 3")
    _include(plan, PurePosixPath("licenses/mouseinfo-0.1.3/COPYING"), gpl,
             {"kind": "project-license-copy", "member": "LICENSE",
              "upstream": "https://www.gnu.org/licenses/gpl-3.0.txt"})


def _destination(app_dir: Path, relative: PurePosixPath) -> Path:
    destination = app_dir.joinpath(*relative.parts)
    if not destination.resolve().is_relative_to(app_dir / "licenses"):
        raise ValueError(f"Notice destination escapes licenses/: {destination}")
    return destination


def _write(destination: Path, payload: bytes) -> None:
    if destination.is_file() and destination.read_bytes() == payload:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Keep interrupted collection from leaving a partial legal notice.
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".notice-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def collect_extra_licenses(app_dir: Path, source_dir: Path) -> list[Path]:
    """Collect notices offline; return all destination paths in sorted order.

    All inputs and existing-file conflicts are checked before writing notices.
    The rebuilt OpenCV notice tree and EXTRA_LICENSES.json may replace content.
    """
    app_dir, source_dir = Path(app_dir).resolve(), Path(source_dir).resolve()
    plan: Plan = {}
    _pinned_notices(plan)
    for name in ("pillow", "cryptography"):
        _wheel_notices(name, plan)
    _qt_notices(source_dir, plan)
    _opencv_notices(source_dir, plan)
    records = []
    for relative, (payload, origin) in sorted(plan.items()):
        destination = _destination(app_dir, relative)
        if (not relative.is_relative_to(OPENCV_NOTICES) and destination.exists()
                and (not destination.is_file() or destination.read_bytes() != payload)):
            raise FileExistsError(f"Existing notice differs from verified input: {destination}")
        records.append({"path": str(relative), "sha256": hashlib.sha256(payload).hexdigest(),
                        "origin": origin})
    index = PurePosixPath("licenses/EXTRA_LICENSES.json")
    plan[index] = ((json.dumps({"schema_version": 1, "files": records}, indent=2,
                               ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"), {})
    destinations = _replace_opencv(app_dir, plan)
    for relative, (payload, _) in sorted(plan.items()):
        if relative.is_relative_to(OPENCV_NOTICES):
            continue
        destination = _destination(app_dir, relative)
        _write(destination, payload)
        destinations.append(destination)
    return sorted(destinations)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, required=True)
    parser.add_argument("--source-dir", type=Path, required=True)
    arguments = parser.parse_args()
    collected = collect_extra_licenses(arguments.app_dir, arguments.source_dir)
    print(f"Collected {len(collected)} notice/provenance files in {arguments.app_dir / 'licenses'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
