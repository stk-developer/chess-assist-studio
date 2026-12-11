# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import time

import chess

from .boardutil import (
    placement_diff, placement_from_board, placement_is_plausible,
    placement_to_fen, start_placement,
)


class Obs:
    UNCHANGED = "unchanged"
    MOVED = "moved"
    STARTED = "started"
    NEW_GAME = "new_game"
    RECOVERED = "recovered"
    WAITING = "waiting"
    NEED_SYNC = "need_sync"
    DESYNC = "desync"
    INVALID = "invalid"
    GAME_OVER = "game_over"


class Observation:
    __slots__ = ("status", "move", "mover", "message", "diff", "moves")

    def __init__(self, status: str, move: chess.Move | None = None,
                 mover: chess.Color | None = None, message: str = "", diff: int = 0,
                 moves: tuple[chess.Move, ...] = ()):
        self.status = status
        self.move = move
        self.mover = mover
        self.message = message
        self.diff = diff
        self.moves = moves or ((move,) if move else ())

    def __repr__(self) -> str:
        return f"Observation({self.status}, move={self.move}, mover={self.mover}, diff={self.diff})"


class GameTracker:
    """Keep the last legal state through noise and recover skipped plies exactly.

    A stationary midgame placement cannot in general reveal whose turn it is.
    Both legal turns are retained until an observed move distinguishes them.
    Recovery is bounded; an incomplete or ambiguous search never commits a state.
    python-chess keeps castling, en-passant and move counters when history exists.
    """

    def __init__(self, our_color: chess.Color = chess.WHITE, low_conf: float = 0.085,
                 recovery_depth: int = 3):
        self.our_color = our_color
        self.low_conf = low_conf
        self.recovery_depth = max(1, min(3, recovery_depth))
        self.board: chess.Board | None = None
        self._seeds: list[chess.Board] = []
        self._failed_key = None
        self._lost_reads = 0

    def reset(self) -> None:
        self.board = None
        self._seeds = []
        self._failed_key = None
        self._lost_reads = 0

    @property
    def turn(self) -> chess.Color | None:
        return self.board.turn if self.board is not None else None

    @property
    def is_our_turn(self) -> bool:
        return self.board is not None and self.board.turn == self.our_color

    def restore(self, fen: str) -> bool:
        """Resume a previously verified state; the next observation still must match."""
        try:
            board = chess.Board(fen)
            if not board.is_valid():
                return False
        except ValueError:
            return False
        self.board = board
        self._seeds = []
        self._failed_key = None
        self._lost_reads = 0
        return True

    def sync_manual(self, placement: list[list[str | None]], our_turn: bool) -> tuple[bool, str]:
        ok, note = placement_is_plausible(placement)
        if not ok:
            return False, f"Okunan dizilim geçersiz: {note}"
        turn = self.our_color if our_turn else not self.our_color
        # Preserve known rights/counters when only the chosen turn needs correction.
        if self.board is not None and placement == placement_from_board(self.board):
            board = self.board.copy()
            if board.turn != turn:
                board.turn = turn
                board.ep_square = None
                board.clear_stack()
        elif placement == start_placement():
            board = chess.Board()
            board.turn = turn
        else:
            board = chess.Board(placement_to_fen(placement, "w" if turn else "b"))
        if not board.is_valid():
            return False, "Sıra/pozisyon doğrulanamadı; diğer sıra seçeneğini dene."
        self.board = board
        self._seeds = []
        self._failed_key = None
        self._lost_reads = 0
        return True, f"Senkron: {'senin' if our_turn else 'rakibin'} sırası, {board.fen()}"

    @staticmethod
    def _different(board: chess.Board, target: dict[int, chess.Piece]) -> set[int]:
        pieces = board.piece_map()
        return {sq for sq in pieces.keys() | target.keys() if pieces.get(sq) != target.get(sq)}

    def _paths(self, roots: list[chess.Board], target: chess.Board, depth: int):
        """Return final states and whether every viable branch was examined."""
        target_pieces = target.piece_map()
        matches: dict[str, tuple[chess.Board, tuple[chess.Move, ...]]] = {}
        deadline = time.monotonic() + 0.16
        visited = 0
        complete = True

        def search(board, remaining, path):
            nonlocal visited, complete
            visited += 1
            if visited > 16000 or (visited % 64 == 0 and time.monotonic() > deadline):
                complete = False
                return
            different = self._different(board, target_pieces)
            if not remaining:
                if not different:
                    # Different move orders can lead to identical move permissions
                    # but different draw counters. That does not make turn unknown.
                    state_key = " ".join(board.fen().split()[:4])
                    existing = matches.get(state_key)
                    if existing is None or board.halfmove_clock < existing[0].halfmove_clock:
                        matches[state_key] = (board.copy(), path)
                return
            if len(different) > remaining * 4:
                return
            moves = list(board.legal_moves)
            if remaining == 1:
                # Every legal orthodox move changes both its source and destination.
                moves = [m for m in moves if m.from_square in different and m.to_square in different]
            moves.sort(key=lambda m: (m.from_square not in different,
                                     m.to_square not in different, m.uci()))
            for move in moves:
                board.push(move)
                search(board, remaining - 1, path + (move,))
                board.pop()
                if not complete or len(matches) > 1:
                    return

        for root in roots:
            search(root.copy(), depth, ())
            if not complete or len(matches) > 1:
                break
        return list(matches.values()), complete

    def _recover(self, roots, target, *, unknown_rights=False):
        """An observed single move wins; skipped multi-ply states must agree.

        Adjacent stable samples use the direct-move assumption. Arbitrarily many
        unseen reversible moves cannot be distinguished from a screenshot alone.
        When a direct move does not fit, compare *all* remaining search depths.
        """
        matches, complete = self._paths(roots, target, 1)
        if unknown_rights and not matches and complete:
            matches = self._observed_special(roots, target)
        if matches or not complete:
            return matches, complete
        combined = {}
        for depth in range(2, self.recovery_depth + 1):
            matches, complete = self._paths(roots, target, depth)
            if not complete:
                return [], False
            for board, path in matches:
                key = " ".join(board.fen().split()[:4])
                previous = combined.get(key)
                if previous is None or board.halfmove_clock < previous[0].halfmove_clock:
                    combined[key] = (board, path)
            if len(combined) > 1:
                break
        return list(combined.values()), True

    @staticmethod
    def _observed_special(roots, target):
        """An actual castle/ep image proves that one consumed right, no others."""
        matches = {}
        for root in roots:
            variants = []
            for square in (chess.A1, chess.H1, chess.A8, chess.H8):
                if root.piece_at(square) == chess.Piece(chess.ROOK, root.turn):
                    candidate = root.copy()
                    candidate.castling_rights = chess.BB_SQUARES[square]
                    variants.append((candidate, "castle"))
            rank = 5 if root.turn == chess.WHITE else 2
            for file in range(8):
                candidate = root.copy()
                candidate.ep_square = chess.square(file, rank)
                if candidate.is_valid():
                    variants.append((candidate, "ep"))
            for candidate, kind in variants:
                moves = (candidate.generate_castling_moves() if kind == "castle"
                         else candidate.generate_legal_ep())
                for move in list(moves):
                    after = candidate.copy()
                    after.push(move)
                    if after.board_fen() == target.board_fen():
                        key = " ".join(after.fen().split()[:4])
                        matches.setdefault(key, (after, (move,)))
        return list(matches.values())

    def _commit(self, after: chess.Board, moves: tuple[chess.Move, ...], *, recovered=False,
                diff=0, message="") -> Observation:
        self.board = after
        self._seeds = []
        self._failed_key = None
        self._lost_reads = 0
        status = Obs.RECOVERED if recovered else Obs.MOVED
        if after.is_game_over():
            status = Obs.GAME_OVER
        return Observation(status, move=moves[-1], mover=not after.turn,
                           moves=moves, diff=diff, message=message)

    def _bootstrap(self, placement, target):
        if not self._seeds:
            # Starting just after the opening move should work without waiting
            # for another move. Preserve the full opening history when provable.
            matches, complete = self._recover([chess.Board()], target)
            if complete and len(matches) == 1:
                after, moves = matches[0]
                return self._commit(after, moves, recovered=True,
                                    message="Açılış hamleleri tanındı; sıra otomatik belirlendi.")
        if self._seeds:
            matches, complete = self._recover(self._seeds, target, unknown_rights=True)
            if complete and len(matches) == 1:
                after, moves = matches[0]
                return self._commit(after, moves, recovered=True,
                                    message="Sıra, gözlenen yasal hamleden otomatik belirlendi.")
        if not self._seeds or all(b.board_fen() != target.board_fen() for b in self._seeds):
            candidates = []
            for turn in (chess.WHITE, chess.BLACK):
                candidate = target.copy()
                candidate.turn = turn
                if candidate.is_valid():
                    candidates.append(candidate)
            if len(candidates) == 1:
                self.board = candidates[0]
                self._seeds = []
                return Observation(Obs.STARTED,
                                   message="Şah tehdidinden hamle sırası otomatik belirlendi.")
            if candidates:
                self._seeds = candidates
        return Observation(Obs.WAITING,
                           message="Sıra otomatik belirleniyor; ilk yasal hamle bekleniyor.")

    def _reacquire(self, target):
        """A long capture gap needs a fresh observed move, never a guessed turn."""
        self._lost_reads += 1
        if self._lost_reads < 3:
            return None
        if self._seeds and self._seeds[0].board_fen() != target.board_fen():
            matches, complete = self._recover(self._seeds, target, unknown_rights=True)
            if complete and len(matches) == 1:
                after, moves = matches[0]
                return self._commit(after, moves, recovered=True,
                                    message="Uzun görüntü kesintisinden sonra sıra yasal hamleyle yeniden kuruldu.")
        if not self._seeds or self._seeds[0].board_fen() != target.board_fen():
            candidates = []
            for turn in (chess.WHITE, chess.BLACK):
                candidate = target.copy()
                candidate.turn = turn
                if candidate.is_valid():
                    candidates.append(candidate)
            self._seeds = candidates
        return None

    def observe(self, placement: list[list[str | None]], conf=None) -> Observation:
        plausible, note = placement_is_plausible(placement)
        if not plausible:
            return Observation(Obs.INVALID, message=note)
        is_start = placement == start_placement()
        if is_start and self.board is None:
            self.reset()
            self.board = chess.Board()
            return Observation(Obs.STARTED, message="Başlangıç dizilimi algılandı; sıra takibi otomatik.")
        target = chess.Board(placement_to_fen(placement))
        if self.board is None:
            # Do not repeatedly search an identical bootstrap image.
            if self._seeds and self._seeds[0].board_fen() == target.board_fen():
                return Observation(Obs.WAITING,
                                   message="Sırayı belirlemek için ilk yasal hamle bekleniyor.")
            return self._bootstrap(placement, target)
        current = placement_from_board(self.board)
        if placement == current:
            self._seeds = []
            self._lost_reads = 0
            return Observation(Obs.UNCHANGED)

        key = (self.board.fen(), target.board_fen())
        if key != self._failed_key:
            matches, complete = self._recover([self.board], target)
            if matches and complete and len(matches) == 1:
                after, moves = matches[0]
                return self._commit(after, moves, recovered=len(moves) > 1,
                                    message=(f"Kaçırılan {len(moves)} yarım hamle otomatik eşleştirildi."
                                             if len(moves) > 1 else ""))
            if is_start and complete and not matches:
                self.reset()
                self.board = chess.Board()
                return Observation(Obs.NEW_GAME, message="Yeni başlangıç dizilimi algılandı.")
            if complete:
                self._failed_key = key

        # Only tolerate unrelated, low-confidence squares. Never invent where the
        # moving piece landed (e.g. f2-f3 when the screenshot actually shows f2-f4).
        if conf is not None:
            approx = []
            for move in self.board.legal_moves:
                after = self.board.copy()
                after.push(move)
                expected = placement_from_board(after)
                different = placement_diff(placement, expected)
                decisive = set(placement_diff(current, expected))
                if (0 < len(different) <= 2 and not decisive.intersection(different)
                        and all(float(conf[r][c]) < self.low_conf for r, c in different)):
                    approx.append((after, move, len(different)))
            if len(approx) == 1:
                after, move, diff = approx[0]
                return self._commit(after, (move,), diff=diff,
                                    message=f"Hamle doğrulandı; {diff} ilgisiz düşük güvenli kare korundu.")
            different = placement_diff(placement, current)
            if (len(different) <= 2 and
                    all(float(conf[r][c]) < self.low_conf for r, c in different)):
                return Observation(Obs.WAITING,
                                   message="Görüntü netleşiyor; son doğrulanmış sıra korunuyor.")
        recovered = self._reacquire(target)
        if recovered is not None:
            return recovered
        return Observation(Obs.DESYNC,
                           message="Son yasal konum korunuyor; temiz görüntüyle otomatik eşleşme bekleniyor.")
