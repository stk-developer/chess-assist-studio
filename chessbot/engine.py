# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
from __future__ import annotations

import math
import os
import random
import threading
from dataclasses import dataclass

import chess
import chess.engine

VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
    None: 0,
}

# depth, time (s), number of PV lines, style selection window in centipawns
MODE_LIMITS: dict[str, dict] = {
    "default":    {"depth": 18, "time": 1.2, "multipv": 1, "window": 0},
    "aggressive": {"depth": 17, "time": 1.0, "multipv": 5, "window": 120},
    "defensive":  {"depth": 17, "time": 1.0, "multipv": 5, "window": 80},
    "trader":     {"depth": 16, "time": 0.9, "multipv": 5, "window": 100},
    "human":      {"depth": 11, "time": 0.4, "multipv": 4, "window": 120},
    "crazy":      {"depth": 14, "time": 0.7, "multipv": 8, "window": 240},
    "trapper":    {"depth": 16, "time": 0.9, "multipv": 8, "window": 150},
    "brilliant":  {"depth": 22, "time": 3.0, "multipv": 12, "window": 35},
    "max":        {"depth": None, "time": 8.0, "multipv": 1, "window": 0},
    "positional": {"depth": 18, "time": 1.4, "multipv": 8, "window": 60},
    "endgame":    {"depth": 20, "time": 1.8, "multipv": 8, "window": 60},
    "bullet":     {"depth": None, "time": 0.15, "multipv": 1, "window": 0},
}


class EngineError(RuntimeError):
    pass


@dataclass
class Analysis:
    move: chess.Move | None
    pv: list[chess.Move]
    pv_san: list[str]
    score_cp: int | None
    score_text: str
    info: dict


def _cp(info: dict, board: chess.Board) -> int:
    score = info.get("score")
    if score is None:
        return -10**9
    return int(score.pov(board.turn).score(mate_score=100000))


def _score_text(info: dict, board: chess.Board) -> str:
    score = info.get("score")
    if score is None:
        return "?"
    pov = score.pov(board.turn)
    if pov.is_mate():
        n = pov.mate()
        return f"M{n}" if n and n > 0 else f"-M{abs(n or 0)}"
    cp = pov.score()
    if cp is None:
        return "?"
    return f"{cp / 100:+.2f}"


def _exchange_reply(board: chess.Board, target: int, remaining: int = 12) -> int:
    """Conservative static exchange using the least valuable *legal* recapture.

    Pinned attackers and illegal king recaptures are excluded by python-chess.
    This is a style feature; Stockfish's evaluation remains the quality check.
    """
    if remaining <= 0:
        return 0
    captures = list(board.generate_legal_captures(to_mask=chess.BB_SQUARES[target]))
    if not captures:
        return 0
    move = min(captures, key=lambda m: VALUES[board.piece_type_at(m.from_square)])
    gain = VALUES[board.piece_type_at(target)]
    if move.promotion:
        gain += VALUES[move.promotion] - VALUES[chess.PAWN]
    board.push(move)
    result = max(0, gain - _exchange_reply(board, target, remaining - 1))
    board.pop()
    return result


def move_features(board: chess.Board, move: chess.Move) -> dict:
    """Board features after a candidate move, used by the personality scoring."""
    mover = board.turn
    captured = board.piece_at(move.to_square)
    ep = board.is_en_passant(move)
    captured_value = 0
    if ep:
        captured_value = VALUES[chess.PAWN]
    elif captured is not None and captured.color != mover:
        captured_value = VALUES[captured.piece_type]

    after = board.copy(stack=False)
    after.push(move)
    piece = after.piece_at(move.to_square)
    enemy = after.turn

    attacked_enemy = 0
    attacked_undefended = 0
    fork_value = 0
    if piece is not None:
        for sq in after.attacks(move.to_square):
            target = after.piece_at(sq)
            if target is not None and target.color == enemy:
                attacked_enemy += 1
                if not after.is_attacked_by(enemy, sq):
                    attacked_undefended += 1
                    fork_value += VALUES[target.piece_type]

    king_pressure = 0
    enemy_king = after.king(enemy)
    if enemy_king is not None:
        zone = list(chess.SquareSet(chess.BB_KING_ATTACKS[enemy_king])) + [enemy_king]
        king_pressure = sum(1 for sq in zone if after.is_attacked_by(mover, sq))

    our_king_pressure = 0
    our_king = after.king(mover)
    if our_king is not None:
        zone = list(chess.SquareSet(chess.BB_KING_ATTACKS[our_king])) + [our_king]
        our_king_pressure = sum(1 for sq in zone if after.is_attacked_by(enemy, sq))

    pawn_push = 0
    if board.piece_type_at(move.from_square) == chess.PAWN:
        pawn_push = abs(chess.square_rank(move.to_square) - chess.square_rank(move.from_square))

    exchange = captured_value
    if move.promotion:
        exchange += VALUES[move.promotion] - VALUES[chess.PAWN]
    hanging = _exchange_reply(after, move.to_square)
    exchange -= hanging
    center = sum(len(after.attackers(mover, sq)) for sq in (chess.D4, chess.E4, chess.D5, chess.E5))
    mobility = sum(len(after.attacks(sq) & ~after.occupied_co[mover])
                   for sq in after.piece_map() if after.color_at(sq) == mover)
    development = (board.piece_type_at(move.from_square) in (chess.KNIGHT, chess.BISHOP)
                   and chess.square_rank(move.from_square) == (0 if mover else 7)
                   and chess.square_rank(move.to_square) != (0 if mover else 7))
    passed_progress = 0
    for square in after.pieces(chess.PAWN, mover):
        file, rank = chess.square_file(square), chess.square_rank(square)
        blockers = [enemy_pawn for enemy_pawn in after.pieces(chess.PAWN, enemy)
                    if abs(chess.square_file(enemy_pawn) - file) <= 1 and
                    ((chess.square_rank(enemy_pawn) > rank) if mover else
                     (chess.square_rank(enemy_pawn) < rank))]
        if not blockers:
            progress = rank if mover else 7 - rank
            passed_progress += progress * progress
    non_pawn_material = sum(VALUES[p.piece_type] for p in after.piece_map().values()
                            if p.piece_type not in (chess.PAWN, chess.KING))
    king_activity = 0
    if non_pawn_material <= 2600 and our_king is not None:
        king_activity = 7 - min(chess.square_distance(our_king, sq)
                                for sq in (chess.D4, chess.E4, chess.D5, chess.E5))

    return {
        "captured_value": captured_value,
        "is_capture": bool(captured_value),
        "check": after.is_check(),
        "attacked_enemy": attacked_enemy,
        "attacked_undefended": attacked_undefended,
        "fork_value": fork_value,
        "king_pressure": king_pressure,
        "our_king_pressure": our_king_pressure,
        "hanging": hanging,
        "castle": board.is_castling(move) if board.turn == mover else False,
        "pawn_push": pawn_push,
        "sacrifice": max(0, -exchange),
        "center": center,
        "mobility": mobility,
        "development": development,
        "passed_progress": passed_progress,
        "king_activity": king_activity,
        "promotion": move.promotion is not None,
    }


def style_bonus(feat: dict, style: str, rng: random.Random) -> float:
    if style == "aggressive":
        return (
            0.10 * feat["captured_value"]
            + 35 * feat["check"]
            + 4 * feat["attacked_enemy"]
            + 3 * feat["king_pressure"]
            + 4 * feat["pawn_push"]
            + 0.12 * feat["hanging"]          # sacrifice is on-brand
        )
    if style == "defensive":
        return (
            45 * feat["castle"]
            - 0.35 * feat["hanging"]
            - 4 * feat["our_king_pressure"]
            + 5 * feat["check"]
        )
    if style == "trader":
        return (
            0.30 * feat["captured_value"]
            + (18 if feat["is_capture"] else 0)
            + (12 if feat["is_capture"] and feat["hanging"] == 0 else 0)
        )
    if style == "trapper":
        return (
            50 * feat["attacked_undefended"]
            + (20 if feat["attacked_undefended"] >= 2 else 0)
            + 0.08 * feat["fork_value"]
            + 3 * feat["king_pressure"]
            + 6 * feat["check"]
            + 0.05 * feat["captured_value"]
        )
    if style == "crazy":
        return (
            rng.uniform(-140, 140)
            + 0.08 * feat["captured_value"]
            + 10 * feat["check"]
            + rng.uniform(0, 30) * feat["attacked_enemy"]
        )
    if style == "human":
        return rng.uniform(-25, 25)
    if style == "brilliant":
        return (0.45 * min(900, feat["sacrifice"]) + 25 * feat["check"]
                + 18 * max(0, feat["attacked_enemy"] - 1)
                + 0.04 * feat["fork_value"] + 2 * feat["king_pressure"])
    if style == "positional":
        return (12 * feat["center"] + 1.5 * feat["mobility"] + 32 * feat["development"]
                + 25 * feat["castle"] - 0.25 * feat["hanging"] - 3 * feat["our_king_pressure"])
    if style == "endgame":
        return (7 * feat["passed_progress"] + 22 * feat["king_activity"]
                + 100 * feat["promotion"] - 0.25 * feat["hanging"])
    return 0.0


def select_styled(board: chess.Board, infos: list[dict], mode: str,
                  rng: random.Random | None = None, human_elo: int = 1500) -> dict:
    rng = rng or random.Random()
    infos = [i for i in infos if i.get("pv") and i["pv"][0] in board.legal_moves]
    if not infos:
        return {}
    ranked = sorted(infos, key=lambda i: _cp(i, board), reverse=True)
    top_cp = _cp(ranked[0], board)
    if mode == "human":
        return _select_human(board, ranked, human_elo, rng)
    if mode not in MODE_LIMITS or MODE_LIMITS[mode]["window"] == 0:
        return next((i for i in ranked if i.get("_uci_bestmove")), ranked[0])
    # Never style away a forced mate for us, nor a lost position's best defence.
    if top_cp >= 90000 or top_cp <= -90000:
        return ranked[0]

    window = MODE_LIMITS[mode]["window"]
    pool = [i for i in ranked if _cp(i, board) >= top_cp - window]
    if mode == "brilliant":
        pool = [i for i in pool if not i.get("lowerbound") and not i.get("upperbound")]
    if not pool:
        return ranked[0]

    if mode == "crazy":
        pool = pool[:6]
        best = None
        best_utility = -1e18
        for info in pool:
            utility = _cp(info, board) + style_bonus(move_features(board, info["pv"][0]), mode, rng)
            if utility > best_utility:
                best_utility, best = utility, info
        return best or ranked[0]

    best = pool[0]
    best_utility = _cp(best, board) + style_bonus(move_features(board, best["pv"][0]), mode, rng)
    for info in pool[1:]:
        utility = _cp(info, board) + style_bonus(move_features(board, info["pv"][0]), mode, rng)
        if utility > best_utility:
            best_utility, best = utility, info
    return best


def _select_human(board, ranked, elo, rng):
    """Approximate weaker play below native Elo; this is not a calibrated rating."""
    elo = max(300, min(3200, int(elo)))
    if elo >= 1320:
        native_choice = next((i for i in ranked if i.get("_uci_bestmove")), None)
        if native_choice is not None:
            # Stockfish's native weakening chooses its own bestmove. Re-sorting
            # MultiPV scores must not replace that deliberate weaker decision.
            return native_choice
    best = _cp(ranked[0], board)
    if len(ranked) == 1 or elo >= 2800 or best <= -90000:
        return ranked[0]
    # An elementary player can overlook a forced mate. Stronger Human settings
    # retain it. Other styles always retain the best engine mate score.
    if best >= 90000 and elo >= 1800:
        return ranked[0]
    skill = max(0.0, min(1.0, (elo - 300) / 1020))
    mistake_rate = (0.80 - 0.60 * skill) if elo < 1320 else max(0.01, 0.16 * (2800 - elo) / 1480)
    mistakes = [info for info in ranked if _cp(info, board) <= best - 70]
    if mistakes and rng.random() < mistake_rate:
        # Aim for progressively smaller mistakes; include legal weak moves that
        # a four-line MultiPV shortlist would never expose at 300 Elo.
        target_loss = rng.uniform(150, 1000) * (1 - 0.70 * skill)
        losses = [best - _cp(info, board) for info in mistakes]
        weights = [math.exp(-min(700, abs(loss - target_loss) / max(60, target_loss * 0.5)))
                   for loss in losses]
        return rng.choices(mistakes, weights=weights, k=1)[0]
    window = (260 - 170 * skill) if elo < 1320 else max(8, 90 * (2800 - elo) / 1480)
    pool = [info for info in ranked if _cp(info, board) >= best - window]
    temperature = max(8, window / 2)
    weights = [math.exp((_cp(info, board) - best) / temperature) for info in pool]
    return rng.choices(pool, weights=weights, k=1)[0]


class Stockfish:
    """Worker-owned UCI configuration/search, with thread-safe stop from the GUI."""

    def __init__(self, path: str, threads: int = 4, hash_mb: int = 512, max_time: float = 8.0):
        self.path = path
        self.threads = threads
        self.hash_mb = hash_mb
        self.max_time = max(1.0, min(60.0, float(max_time)))
        self.engine: chess.engine.SimpleEngine | None = None
        self.options: dict = {}
        self.version = "?"
        self._last_strength: tuple | None = None
        self._analysis_lock = threading.Lock()
        self._active_analysis = None
        self._cancelled = threading.Event()
        self.rng = random.Random()

    def _spin(self, name: str, value: int, default_min=0, default_max=1024) -> int:
        option = self.options.get(name)
        lo = getattr(option, "min", None)
        hi = getattr(option, "max", None)
        return int(max(default_min if lo is None else lo,
                       min(default_max if hi is None else hi, value)))

    def start(self) -> str:
        try:
            self.engine = chess.engine.SimpleEngine.popen_uci(self.path, timeout=20)
        except Exception as e:
            raise EngineError(f"Motor başlatılamadı: {e}") from e
        self.options = dict(self.engine.options)
        self._last_strength = None
        self._cancelled.clear()
        self.version = str(self.engine.id.get("name", "Stockfish"))
        cfg = {}
        if "Threads" in self.options:
            cfg["Threads"] = self._spin("Threads", self.threads, 1)
        if "Hash" in self.options:
            cfg["Hash"] = self._spin("Hash", self.hash_mb, 1, 33554432)
        if cfg:
            self.engine.configure(cfg)
        return self.version

    def set_strength(self, mode: str, human_elo: int) -> None:
        if not self.engine:
            return
        key = (mode, human_elo if mode == "human" else None)
        if self._last_strength == key:
            return
        opts = {}
        if "Threads" in self.options:
            threads = (os.cpu_count() or self.threads) if mode == "max" else self.threads
            opts["Threads"] = self._spin("Threads", threads, 1)
        if mode == "human":
            human_elo = max(300, min(3200, int(human_elo)))
            elo_floor = self._spin("UCI_Elo", -1, 1320, 3190)
            native_elo = "UCI_Elo" in self.options and human_elo >= elo_floor
            if "UCI_LimitStrength" in self.options:
                opts["UCI_LimitStrength"] = native_elo
            if native_elo:
                opts["UCI_Elo"] = self._spin("UCI_Elo", human_elo, 1320, 3190)
            if "Skill Level" in self.options:
                # Below the native floor, evaluate legal moves at full skill and
                # weaken explicitly in _select_human instead of clamping to1320.
                skill = 20 if "UCI_Elo" in self.options else int((human_elo - 300) * 20 / 2500)
                opts["Skill Level"] = self._spin("Skill Level", skill, 0, 20)
        else:
            if "UCI_LimitStrength" in self.options:
                opts["UCI_LimitStrength"] = False
            if "Skill Level" in self.options:
                opts["Skill Level"] = self._spin("Skill Level", 20, 0, 20)
        if opts:
            self.engine.configure(opts)
        self._last_strength = key

    def analyse(self, board: chess.Board, mode: str, human_elo: int = 1500) -> Analysis:
        if not self.engine:
            raise EngineError("Motor açık değil.")
        mode = mode if mode in MODE_LIMITS else "default"
        cfg = dict(MODE_LIMITS[mode])
        if mode == "human":
            human_elo = max(300, min(3200, int(human_elo)))
            if human_elo < 1320:
                progress = (human_elo - 300) / 1020
                cfg.update(depth=2 + round(5 * progress), time=0.12 + 0.25 * progress,
                           multipv=board.legal_moves.count())
            else:
                progress = (human_elo - 1320) / 1880
                cfg.update(depth=9 + round(11 * progress), time=0.4 + 1.1 * progress, multipv=8)
        elif mode == "max":
            cfg["time"] = self.max_time
        self.set_strength(mode, human_elo)
        limit = chess.engine.Limit(depth=cfg["depth"], time=cfg["time"])
        multipv = self._spin("MultiPV", max(1, int(cfg["multipv"])), 1, 256)
        try:
            infos = self._search(board, limit, multipv)
        except chess.engine.EngineError as e:
            raise EngineError(f"Analiz hatası: {e}") from e
        chosen = select_styled(board, infos, mode, self.rng, human_elo)
        if not chosen:
            return Analysis(None, [], [], None, "?", {})
        if mode == "brilliant" and not self._cancelled.is_set():
            baseline = select_styled(board, infos, "default")
            # Recheck an alternative against the best line at single-root-pair
            # focus. If the search does not verify both, retain the baseline.
            if chosen["pv"][0] != baseline["pv"][0]:
                roots = [baseline["pv"][0], chosen["pv"][0]]
                verified = self._search(board, chess.engine.Limit(depth=24, time=1.0), 2, roots)
                verified = [i for i in verified if i.get("pv") and i["pv"][0] in roots]
                if len({i["pv"][0] for i in verified}) == 2:
                    chosen = select_styled(board, verified, mode, self.rng)
                else:
                    chosen = baseline
        chosen = dict(chosen)
        chosen["mode"] = mode
        chosen["requested_elo"] = human_elo if mode == "human" else None
        chosen["simulated_low_elo"] = mode == "human" and human_elo < 1320
        chosen["analysis_time_limit"] = cfg["time"]
        chosen["analysis_multipv"] = multipv
        if mode == "brilliant":
            feat = move_features(board, chosen["pv"][0])
            chosen["style_reason"] = ("Brilliant: motorun onayladığı fedalı aday seçildi."
                                      if feat["sacrifice"] else
                                      "Brilliant: uygun feda yok; güçlü taktik/normal hamle seçildi.")
        elif mode == "max":
            chosen["style_reason"] = f"Max: tam güç, tüm CPU iş parçacıkları, {self.max_time:g} sn, tek ana varyant."
        elif mode == "human":
            chosen["style_reason"] = (f"Human {human_elo}: sığ analiz ve kontrollü hata seçimi."
                                      if human_elo < 1320 else f"Human {human_elo}: Elo sınırı ve insan tarzı seçim.")
        move = chosen["pv"][0]
        pv = list(chosen.get("pv", []))[:8]
        san: list[str] = []
        tmp = board.copy(stack=False)
        for m in pv:
            try:
                san.append(tmp.san(m))
                tmp.push(m)
            except Exception:
                break
        return Analysis(
            move=move,
            pv=pv,
            pv_san=san,
            score_cp=_cp(chosen, board),
            score_text=_score_text(chosen, board),
            info=chosen,
        )

    def _search(self, board, limit, multipv, roots=None):
        if self._cancelled.is_set():
            return []
        with self.engine.analysis(board, limit, multipv=multipv, root_moves=roots) as result:
            with self._analysis_lock:
                self._active_analysis = result
                if self._cancelled.is_set():
                    result.stop()
            try:
                bestmove = result.wait().move
                return [dict(info, _uci_bestmove=bool(info.get("pv") and info["pv"][0] == bestmove))
                        for info in result.multipv]
            finally:
                with self._analysis_lock:
                    self._active_analysis = None

    def cancel_analysis(self) -> None:
        """SimpleAnalysisResult.stop is thread-safe; keep GUI stop responsive."""
        self._cancelled.set()
        with self._analysis_lock:
            if self._active_analysis is not None:
                try:
                    self._active_analysis.stop()
                except (chess.engine.EngineError, RuntimeError):
                    # The process/event loop may have exited during GUI shutdown.
                    pass

    def close(self) -> None:
        self.cancel_analysis()
        try:
            if self.engine:
                self.engine.quit()
        except Exception:
            pass
        finally:
            self.engine = None
