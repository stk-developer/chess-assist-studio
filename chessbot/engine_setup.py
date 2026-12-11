# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

import requests

GITHUB_API = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"
UA = {"User-Agent": "chess-assist/1.0 (+local)"}
ASSET_PREFS = ("x86-64-avx2", "x86-64-bmi2", "x86-64-modern", "x86-64")


def probe_engine(path: str | Path) -> dict | None:
    """Start UCI once and return {'name': ..., 'options': [...]} or None."""
    try:
        import chess.engine

        eng = chess.engine.SimpleEngine.popen_uci(str(path), timeout=20)
        try:
            return {"name": str(eng.id.get("name", "Stockfish")), "options": list(eng.options.keys())}
        finally:
            eng.quit()
    except Exception:
        return None


def find_local_engine(engines_dir: Path) -> Path | None:
    """Newest/largest local binary. Cheap: compatibility is proven at engine start."""
    hits: list[Path] = []
    for pat in ("stockfish*.exe", "sf*.exe"):
        hits.extend(p for p in engines_dir.glob(pat) if p.is_file() and p.stat().st_size > 1_000_000)
    if hits:
        return sorted(hits, key=lambda p: p.stat().st_size, reverse=True)[0]
    found = shutil.which("stockfish")
    return Path(found) if found else None


def _windows_assets() -> list[dict]:
    r = requests.get(GITHUB_API, headers=UA, timeout=25)
    r.raise_for_status()
    data = r.json()
    assets = [a for a in data.get("assets", [])
              if a.get("name", "").lower().endswith(".zip") and "windows" in a.get("name", "").lower()]
    ranked: list[dict] = []
    for pref in ASSET_PREFS:
        for a in assets:
            if pref in a["name"].lower() and a not in ranked:
                ranked.append(a)
    for a in assets:
        if a not in ranked:
            ranked.append(a)
    return ranked


def _pick_exe(pkg: Path, asset_name: str) -> list[Path]:
    exes = [p for p in pkg.rglob("*.exe") if p.stat().st_size > 1_000_000]
    if not exes:
        return []
    token = next((t for t in ASSET_PREFS if t in asset_name.lower()), "")
    exes.sort(key=lambda p: (token not in p.name.lower(), -p.stat().st_size))
    return exes


def download_latest_stockfish(engines_dir: Path, log=print, cancelled=lambda: False) -> Path:
    """Fetch the newest official Windows build, verify UCI, keep it in engines/."""
    engines_dir.mkdir(parents=True, exist_ok=True)
    if cancelled():
        raise InterruptedError("Motor indirme iptal edildi.")
    try:
        assets = _windows_assets()
    except Exception as e:
        raise RuntimeError(f"GitHub sürüm listesi alınamadı: {e}") from e
    if not assets:
        raise RuntimeError("Resmi sürümde Windows Stockfish zip'i bulunamadı.")

    errors: list[str] = []
    for asset in assets[:3]:
        if cancelled():
            raise InterruptedError("Motor indirme iptal edildi.")
        name = asset["name"]
        try:
            log(f"Stockfish indiriliyor: {name} (~{asset.get('size', 0) / 1048576:.0f} MB)")
            r = requests.get(asset["browser_download_url"], headers=UA, timeout=(10, 10), stream=True)
            r.raise_for_status()
            buf = io.BytesIO()
            total = int(r.headers.get("content-length") or 0)
            got = 0
            last_pct = -10
            for chunk in r.iter_content(1 << 16):
                if cancelled():
                    r.close()
                    raise InterruptedError("Motor indirme iptal edildi.")
                buf.write(chunk)
                got += len(chunk)
                if total:
                    pct = int(got * 100 / total)
                    if pct >= last_pct + 10:
                        log(f"  %{pct}")
                        last_pct = pct
            buf.seek(0)
            pkg = engines_dir / "_pkg"
            if pkg.exists():
                shutil.rmtree(pkg, ignore_errors=True)
            pkg.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(buf) as z:
                z.extractall(pkg)

            exes = _pick_exe(pkg, name)
            if not exes:
                raise RuntimeError("Zip içinde Stockfish exe bulunamadı.")
            for exe in exes:
                if cancelled():
                    raise InterruptedError("Motor indirme iptal edildi.")
                info = probe_engine(exe)
                if info:
                    target = engines_dir / exe.name
                    shutil.move(str(exe), target)
                    shutil.rmtree(pkg, ignore_errors=True)
                    log(f"Motor hazır: {target.name} — {info['name']}")
                    return target
                log(f"  {exe.name} bu CPU'da çalışmadı, sıradaki deneniyor.")
            raise RuntimeError("İndirilen exe'lerin hiçbiri UCI başlatamadı (CPU uyumsuzluğu olabilir).")
        except InterruptedError:
            raise
        except Exception as e:
            errors.append(f"{name}: {e}")
            log(f"Hata: {e}")
    raise RuntimeError("Stockfish kurulamadı. " + " | ".join(errors))
