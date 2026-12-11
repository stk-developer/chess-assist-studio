# Python 3.13 / Windows x64: native_sources.py, pinned release source inventory.
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Read the bounded native-source manifest without contacting the network.

``records()`` returns fresh dictionaries suitable for build_windows.download_source.
It does not inspect installed packages, discover newer versions, download files,
or write metadata. The checked-in JSON also documents provenance, build recipes,
already mirrored sources, and the limits of this inventory.

Run ``python tools/native_sources.py --verify-cache`` to hash every listed file
in build/release/sources. Without that option, print the download records as JSON.
Neither operation makes network requests or extracts/executes upstream sources.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "packaging" / "native-sources.json"
MAX_MANIFEST_BYTES = 512 * 1024
MAX_RECORDS = 128
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024


def records() -> list[dict]:
    """Return the checked-in, validated source inputs; perform no network I/O.

    Each result has component, version, filename, url, sha256, size and a
    build_recipe. Additional provenance fields are preserved for release notices.
    Hashes pin bytes fetched during inventory preparation; their individual
    provenance distinguishes published checksums from locally measured digests.
    """
    if MANIFEST.stat().st_size > MAX_MANIFEST_BYTES:
        raise ValueError("Native source manifest exceeds its size bound.")
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("Unsupported native source manifest schema.")
    if payload.get("target") != "windows-x64-cpython-3.13.0":
        raise ValueError("Native sources are pinned to Windows x64 / CPython 3.13.0.")
    entries = payload.get("records")
    if not isinstance(entries, list) or not 0 < len(entries) <= MAX_RECORDS:
        raise ValueError("Native source record count is outside its bound.")

    filenames: set[str] = set()
    total_bytes = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Native source record must be an object.")
        for field in ("component", "version", "filename", "url", "sha256"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"Native source record is missing {field}.")
        filename = entry["filename"]
        # Explicitly reject both Windows and POSIX separators, drive/ADS syntax,
        # trailing dots and control characters, even when read on another OS.
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", filename)
                or filename.endswith(".") or len(filename) > 180):
            raise ValueError("Unsafe native source filename: " + filename)
        if filename.casefold() in filenames:
            raise ValueError("Duplicate native source filename: " + filename)
        filenames.add(filename.casefold())
        if not re.fullmatch(r"[a-f0-9]{64}", entry["sha256"]):
            raise ValueError("Invalid native source SHA-256: " + filename)
        url = urlsplit(entry["url"])
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.password is not None or url.fragment or url.port not in (None, 443)):
            raise ValueError("Native source URL must use HTTPS: " + filename)
        size = entry.get("size")
        if type(size) is not int or not 0 < size <= MAX_FILE_BYTES:
            raise ValueError("Native source size is outside its bound: " + filename)
        total_bytes += size
        if not isinstance(entry.get("build_recipe"), dict) or not entry["build_recipe"]:
            raise ValueError("Native source build recipe is missing: " + filename)
    if total_bytes > MAX_TOTAL_BYTES:
        raise ValueError("Native source collection exceeds its total size bound.")
    return entries


def verify_cache(directory: Path) -> tuple[int, int]:
    """Check local file sizes and SHA-256 digests; never fetch a missing file."""
    entries = records()
    for entry in entries:
        path = directory / entry["filename"]
        if not path.is_file():
            raise ValueError("Missing native source: " + str(path))
        if path.stat().st_size != entry["size"]:
            raise ValueError("Native source size mismatch: " + str(path))
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != entry["sha256"]:
            raise ValueError("Native source SHA-256 mismatch: " + str(path))
    return len(entries), sum(entry["size"] for entry in entries)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-cache", action="store_true",
                        help="Verify cached files without downloading anything.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "build" / "release" / "sources")
    args = parser.parse_args()
    try:
        if args.verify_cache:
            count, size = verify_cache(args.cache_dir)
            print(f"Verified {count} native source inputs ({size:,} bytes); no network access.")
        else:
            print(json.dumps(records(), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Native source inventory: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
