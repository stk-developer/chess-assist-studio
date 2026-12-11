# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import chess

KEY_TO_CHAR = {
    "wp": "P", "wn": "N", "wb": "B", "wr": "R", "wq": "Q", "wk": "K",
    "bp": "p", "bn": "n", "bb": "b", "br": "r", "bq": "q", "bk": "k",
}


def key_for_piece(piece: chess.Piece) -> str:
    return ("w" if piece.color == chess.WHITE else "b") + piece.symbol().lower()


def char_for_piece(piece: chess.Piece) -> str:
    return piece.symbol()


def start_placement() -> list[list[str | None]]:
    return placement_from_board(chess.Board())


def placement_from_board(board: chess.Board) -> list[list[str | None]]:
    arr: list[list[str | None]] = [[None] * 8 for _ in range(8)]
    for sq, piece in board.piece_map().items():
        r = 7 - chess.square_rank(sq)
        c = chess.square_file(sq)
        arr[r][c] = piece.symbol()
    return arr


def placement_to_fen(arr: list[list[str | None]], turn: str = "w") -> str:
    rows: list[str] = []
    for r in range(8):
        empty = 0
        parts: list[str] = []
        for c in range(8):
            ch = arr[r][c]
            if ch is None:
                empty += 1
            else:
                if empty:
                    parts.append(str(empty))
                    empty = 0
                parts.append(ch)
        if empty:
            parts.append(str(empty))
        rows.append("".join(parts))
    return "/".join(rows) + f" {turn} - - 0 1"


def placement_is_plausible(arr: list[list[str | None]]) -> tuple[bool, str]:
    if (not isinstance(arr, (list, tuple)) or len(arr) != 8 or
            any(not isinstance(row, (list, tuple)) or len(row) != 8 for row in arr)):
        return False, "tahta 8×8 olmalı"
    counts = {"w": 0, "b": 0}
    kings = {"w": 0, "b": 0}
    total = 0
    for r in range(8):
        for c in range(8):
            ch = arr[r][c]
            if ch is None:
                continue
            if not isinstance(ch, str) or ch not in "PNBRQKpnbrqk" or len(ch) != 1:
                return False, "bilinmeyen taş"
            total += 1
            side = "w" if ch.isupper() else "b"
            counts[side] += 1
            lower = ch.lower()
            if lower == "k":
                kings[side] += 1
            if lower == "p" and r in (0, 7):
                return False, "piyon 1/8. sırada"
    if kings["w"] != 1 or kings["b"] != 1:
        return False, "şah sayısı hatalı"
    if counts["w"] > 16 or counts["b"] > 16:
        return False, "taş sayısı fazla"
    if total > 32:
        return False, "toplam taş fazla"
    return True, ""


def placement_diff(a: list[list[str | None]], b: list[list[str | None]]) -> list[tuple[int, int]]:
    out = []
    for r in range(8):
        for c in range(8):
            if a[r][c] != b[r][c]:
                out.append((r, c))
    return out
