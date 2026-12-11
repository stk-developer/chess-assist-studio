# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import sys
import time

import chess

from .automation import set_dpi_awareness
from .branding import CREDIT
from .vision import ScreenGrabber, load_profile


def ascii_board(chars: list[list[str | None]]) -> str:
    rows = []
    for r in range(8):
        cells = []
        for c in range(8):
            ch = chars[r][c]
            cells.append(ch if ch else ".")
        rows.append(f"{8 - r} " + " ".join(cells))
    rows.append("  a b c d e f g h")
    return "\n".join(rows)


def main(argv: list[str]) -> int:
    print(CREDIT)
    set_dpi_awareness()
    if len(argv) < 2:
        print("Kullanım: python -m chessbot.live_probe <profil_adı> [tekrar]")
        return 2
    profile = load_profile(argv[1])
    reps = int(argv[2]) if len(argv) > 2 else 1
    print(f"Profil: {profile.name} ({profile.color_at_bottom} altta) bbox={profile.bbox}")
    grabber = ScreenGrabber()
    try:
        for i in range(reps):
            t0 = time.time()
            screen = grabber.grab()
            read = profile.read_image(screen, grabber.origin)
            print(f"\n--- okuma {i + 1} ({time.time() - t0:.3f}s) "
                  f"geçerli={read.valid} güven={read.mean_conf:.2f} {read.note}")
            print(ascii_board(read.chars))
            low = [(chess.square_name(chess.square(c, 7 - r)), round(float(read.conf[r][c]), 3))
                   for r in range(8) for c in range(8) if read.conf[r][c] < 0.12]
            if low:
                print("düşük güven:", low[:12])
            if reps > 1 and i + 1 < reps:
                time.sleep(0.7)
    finally:
        grabber.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
