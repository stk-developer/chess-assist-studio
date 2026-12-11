# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Deterministic engine-mode regressions; no Stockfish process or desktop access."""
from __future__ import annotations

import random
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chess
import chess.engine

from .config import MODE_ORDER, MODES
from .engine import MODE_LIMITS, Stockfish, _exchange_reply, move_features, select_styled


def info(board, move, cp=0, *, mate=None, best=False, **extra):
    """Store scores from White's POV so mirrored fixtures exercise POV conversion."""
    move = chess.Move.from_uci(move) if isinstance(move, str) else move
    relative = chess.engine.Cp(cp) if mate is None else chess.engine.Mate(mate)
    white_score = relative if board.turn == chess.WHITE else -relative
    return {"pv": [move], "score": chess.engine.PovScore(white_score, chess.WHITE),
            "_uci_bestmove": best, **extra}


def mirrored(board, *moves):
    reflected = board.mirror()
    reflected_moves = tuple(
        chess.Move(chess.square_mirror(move.from_square),
                   chess.square_mirror(move.to_square), promotion=move.promotion)
        for move in moves)
    yield board, moves
    yield reflected, reflected_moves


def options(*, threads_max=64, hash_max=4096, multipv_max=256):
    return {
        "Threads": SimpleNamespace(min=1, max=threads_max),
        "Hash": SimpleNamespace(min=1, max=hash_max),
        "MultiPV": SimpleNamespace(min=1, max=multipv_max),
        "UCI_LimitStrength": object(),
        "UCI_Elo": SimpleNamespace(min=1320, max=3190),
        "Skill Level": SimpleNamespace(min=0, max=20),
    }


def stockfish_mock(**kwargs):
    stockfish = Stockfish("unused-test-engine", **kwargs)
    stockfish.options = options()
    stockfish.engine = Mock(options=stockfish.options, id={"name": "Test Stockfish"})
    stockfish.rng = random.Random(777)
    return stockfish


STYLE_FIXTURES = {
    "aggressive": ("7k/8/8/8/8/8/4Q3/K7 w - - 0 1", "e2d2", "e2h5"),
    "defensive": ("4k3/8/8/8/8/8/8/4K2R w K - 0 1", "h1h2", "e1g1"),
    "trader": ("7k/8/8/3p4/4q3/8/4R3/K7 w - - 0 1", "e2b2", "e2e4"),
    "trapper": ("7k/4q3/1r6/8/8/2N5/8/K7 w - - 0 1", "c3a2", "c3d5"),
    "brilliant": ("4r2k/8/8/8/1p6/8/3BN3/4K3 w - - 0 1", "d2c1", "d2c3"),
    "positional": (chess.STARTING_FEN, "a2a3", "g1f3"),
    "endgame": ("7k/8/8/8/8/8/8/4K3 w - - 0 1", "e1f1", "e1d2"),
    "crazy": ("7k/8/8/8/8/8/4Q3/K7 w - - 0 1", "e2d2", "e2h5"),
}


class SelectorTests(unittest.TestCase):
    def test_mode_keys_match_configuration_and_order(self):
        self.assertEqual(set(MODES), set(MODE_LIMITS))
        self.assertEqual(MODE_ORDER, list(MODES))
        self.assertEqual(len(MODE_LIMITS), 12)

    def test_each_style_changes_selection_from_identical_candidate_scores(self):
        for mode, (fen, ordinary, styled) in STYLE_FIXTURES.items():
            board = chess.Board(fen)
            moves = tuple(chess.Move.from_uci(uci) for uci in (ordinary, styled))
            for position, (first, second) in mirrored(board, *moves):
                with self.subTest(mode=mode, turn=position.turn):
                    self.assertTrue(position.is_valid())
                    self.assertIn(first, position.legal_moves)
                    self.assertIn(second, position.legal_moves)
                    candidates = [info(position, first, 0), info(position, second, -10)]
                    self.assertIs(select_styled(position, candidates, "default"), candidates[0])
                    self.assertIs(select_styled(position, candidates, mode, random.Random(17)),
                                  candidates[1])

    def test_all_strong_modes_keep_shortest_win_and_longest_defence(self):
        board = chess.Board()
        moves = tuple(chess.Move.from_uci(uci) for uci in ("e2e4", "d2d4", "g1f3"))
        for position, (first, second, third) in mirrored(board, *moves):
            cases = {
                "winning_mate": [info(position, first, mate=8),
                                 info(position, second, 5000), info(position, third, mate=3)],
                "losing_mate": [info(position, first, mate=-2),
                                info(position, second, mate=-4), info(position, third, mate=-8)],
                "avoid_mate": [info(position, first, mate=-1),
                               info(position, second, mate=-3), info(position, third, -900)],
            }
            for mode in MODE_LIMITS.keys() - {"human"}:
                for name, candidates in cases.items():
                    with self.subTest(mode=mode, case=name, turn=position.turn):
                        selected = select_styled(position, candidates, mode, random.Random(17))
                        self.assertIs(selected, candidates[2])

    def test_brilliant_never_crosses_35_cp_quality_window(self):
        fen, ordinary, sacrifice = STYLE_FIXTURES["brilliant"]
        for position, moves in mirrored(chess.Board(fen), chess.Move.from_uci(ordinary),
                                        chess.Move.from_uci(sacrifice)):
            for loss in (0, 10, 35, 36, 80, 900):
                with self.subTest(loss=loss, turn=position.turn):
                    candidates = [info(position, moves[0], 100),
                                  info(position, moves[1], 100 - loss)]
                    chosen = select_styled(position, candidates, "brilliant", random.Random(17))
                    chosen_cp = chosen["score"].pov(position.turn).score()
                    self.assertLessEqual(100 - chosen_cp, 35)
                    self.assertIs(chosen, candidates[1 if loss <= 35 else 0])

    def test_brilliant_does_not_select_a_bound_only_sacrifice(self):
        fen, ordinary, sacrifice = STYLE_FIXTURES["brilliant"]
        board = chess.Board(fen)
        for bound in ("lowerbound", "upperbound"):
            for sacrifice_cp in (-10, 20):
                with self.subTest(bound=bound, sacrifice_cp=sacrifice_cp):
                    baseline = info(board, ordinary, 0)
                    speculative = info(board, sacrifice, sacrifice_cp, **{bound: True})
                    chosen = select_styled(board, [baseline, speculative], "brilliant")
                    self.assertIs(chosen, baseline)

    def test_default_max_and_bullet_preserve_final_uci_bestmove(self):
        board = chess.Board()
        strongest = info(board, "e2e4", 50)
        final = info(board, "d2d4", 10, best=True)
        for mode in ("default", "max", "bullet"):
            with self.subTest(mode=mode):
                self.assertIs(select_styled(board, [strongest, final], mode), final)

    def test_invalid_or_empty_candidates_cannot_be_selected(self):
        board = chess.Board()
        legal = info(board, "e2e4", 0)
        illegal = info(board, "e2e5", 10000, best=True)
        for mode in MODE_LIMITS:
            with self.subTest(mode=mode):
                self.assertIs(select_styled(board, [{}, {"pv": []}, illegal, legal], mode), legal)
                self.assertEqual(select_styled(board, [{}, illegal], mode), {})


class ExchangeTests(unittest.TestCase):
    def test_legal_exchange_handles_profit_and_both_pin_directions(self):
        cases = (
            ("queen_for_rook_is_profitable", "7k/8/8/3p4/4q3/8/4R3/K7 w - - 0 1",
             "e2e4", 500, 0),
            ("pinned_defender_cannot_recapture", "4r2k/8/8/8/1p6/8/3BN3/4K3 w - - 0 1",
             "d2c3", 330, 330),
            ("pinned_attacker_cannot_capture", "4k3/8/8/8/4p3/8/2B5/K3R3 w - - 0 1",
             "c2d3", 0, 0),
        )
        for name, fen, uci, reply_gain, sacrifice in cases:
            for board, (move,) in mirrored(chess.Board(fen), chess.Move.from_uci(uci)):
                with self.subTest(case=name, turn=board.turn):
                    self.assertTrue(board.is_valid())
                    self.assertIn(move, board.legal_moves)
                    original = board.fen(), list(board.move_stack)
                    self.assertEqual(move_features(board, move)["sacrifice"], sacrifice)
                    self.assertEqual((board.fen(), board.move_stack), original)
                    board.push(move)
                    after = board.fen(), list(board.move_stack)
                    self.assertEqual(_exchange_reply(board, move.to_square), reply_gain)
                    self.assertEqual((board.fen(), board.move_stack), after)


class HumanTests(unittest.TestCase):
    def test_lower_ratings_have_larger_and_more_frequent_errors(self):
        board = chess.Board()
        cps = (100, 90, 75, 40, 0, -50, -100, -200, -350, -550, -800, -1100)
        moves = sorted(board.legal_moves, key=lambda move: move.uci())
        candidates = [info(board, move, cp) for move, cp in zip(moves, cps)]
        means, big_errors = {}, {}
        for elo in (300, 800, 1300):
            rng = random.Random(777)
            losses = [100 - select_styled(board, candidates, "human", rng, elo)
                      ["score"].pov(board.turn).score() for _ in range(1200)]
            means[elo] = sum(losses) / len(losses)
            big_errors[elo] = sum(loss >= 200 for loss in losses)
        self.assertGreater(means[300], means[800] + 70)
        self.assertGreater(means[800], means[1300] + 50)
        self.assertGreater(big_errors[300], big_errors[800])
        self.assertGreater(big_errors[800], big_errors[1300])

    def test_native_human_honours_engine_choice_instead_of_resorting_it(self):
        for board, moves in mirrored(chess.Board(), chess.Move.from_uci("e2e4"),
                                    chess.Move.from_uci("d2d4")):
            strongest = info(board, moves[0], 100)
            native = info(board, moves[1], -300, best=True)
            for elo in (1320, 1500, 2200, 2800, 3200):
                with self.subTest(elo=elo, turn=board.turn):
                    self.assertIs(select_styled(board, [strongest, native], "human",
                                                random.Random(777), elo), native)

    def test_injected_rng_reproduces_low_rating_choices(self):
        board = chess.Board()
        candidates = [info(board, "e2e4", 0), info(board, "d2d4", -100),
                      info(board, "g1f3", -500)]
        sequences = []
        for _ in range(2):
            rng = random.Random(77)
            sequences.append([select_styled(board, candidates, "human", rng, 300)["pv"][0]
                              for _ in range(40)])
        self.assertEqual(*sequences)
        self.assertGreater(len(set(sequences[0])), 1)


class ResourceAndAnalysisTests(unittest.TestCase):
    def test_max_uses_time_only_one_pv_all_available_threads_and_configured_hash(self):
        for cpu_count, threads_max, expected in ((24, 64, 24), (64, 12, 12)):
            with self.subTest(cpus=cpu_count, engine_max=threads_max):
                stockfish = stockfish_mock(threads=3, hash_mb=768, max_time=12.5)
                stockfish.options = options(threads_max=threads_max)
                stockfish.engine.options = stockfish.options
                board = chess.Board()
                stockfish._search = Mock(return_value=[info(board, "e2e4", 30, best=True)])
                with patch("chessbot.engine.chess.engine.SimpleEngine.popen_uci",
                           return_value=stockfish.engine), \
                     patch("chessbot.engine.os.cpu_count", return_value=cpu_count):
                    stockfish.start()
                    self.assertEqual(stockfish.engine.configure.call_args.args[0]["Hash"], 768)
                    analysis = stockfish.analyse(board, "max")
                configured = stockfish.engine.configure.call_args.args[0]
                self.assertEqual(configured["Threads"], expected)
                self.assertFalse(configured["UCI_LimitStrength"])
                self.assertEqual(configured["Skill Level"], 20)
                limit = stockfish._search.call_args.args[1]
                self.assertEqual(limit.time, 12.5)
                self.assertIsNone(limit.depth)
                self.assertEqual(stockfish._search.call_args.args[2], 1)
                self.assertEqual(analysis.move, chess.Move.from_uci("e2e4"))

    def test_max_default_time_and_configurable_time_clamps(self):
        self.assertEqual(Stockfish("unused").max_time, 8.0)
        for requested, expected in ((0, 1), (2.75, 2.75), (100, 60)):
            with self.subTest(time=requested):
                self.assertEqual(Stockfish("unused", max_time=requested).max_time, expected)

    def test_normal_modes_restore_threads_after_max(self):
        for mode in MODE_LIMITS.keys() - {"max"}:
            with self.subTest(mode=mode):
                stockfish = stockfish_mock(threads=3)
                with patch("chessbot.engine.os.cpu_count", return_value=16):
                    stockfish.set_strength("max", 1500)
                    self.assertEqual(stockfish.engine.configure.call_args.args[0]["Threads"], 16)
                    stockfish.set_strength(mode, 1500)
                self.assertEqual(stockfish.engine.configure.call_args.args[0]["Threads"], 3)

    def test_start_bounds_threads_and_hash_to_engine_options(self):
        stockfish = stockfish_mock(threads=100, hash_mb=8192)
        stockfish.engine.options = options(threads_max=6, hash_max=512)
        with patch("chessbot.engine.chess.engine.SimpleEngine.popen_uci",
                   return_value=stockfish.engine):
            stockfish.start()
        self.assertEqual(stockfish.engine.configure.call_args.args[0], {"Threads": 6, "Hash": 512})

    def test_below_native_floor_disables_native_handicap(self):
        stockfish = stockfish_mock()
        stockfish.set_strength("human", 1500)
        self.assertTrue(stockfish.engine.configure.call_args.args[0]["UCI_LimitStrength"])
        for elo in (300, 800, 1319):
            with self.subTest(elo=elo):
                stockfish.set_strength("human", elo)
                configured = stockfish.engine.configure.call_args.args[0]
                self.assertFalse(configured["UCI_LimitStrength"])
                self.assertEqual(configured["Skill Level"], 20)
                self.assertNotIn("UCI_Elo", configured)

    def test_low_human_search_includes_legal_candidates_and_scales_budget(self):
        board = chess.Board()
        stockfish = stockfish_mock()
        stockfish._search = Mock(return_value=[info(board, "e2e4", 0)])
        budgets = []
        for elo in (300, 800, 1319):
            analysis = stockfish.analyse(board, "human", elo)
            _, limit, multipv = stockfish._search.call_args.args
            budgets.append((limit.depth, limit.time))
            self.assertEqual(multipv, board.legal_moves.count())
            self.assertTrue(analysis.info["simulated_low_elo"])
            self.assertEqual(analysis.info["requested_elo"], elo)
        self.assertLess(budgets[0][0], budgets[1][0])
        self.assertLess(budgets[1][0], budgets[2][0])
        self.assertLess(budgets[0][1], budgets[1][1])
        self.assertLess(budgets[1][1], budgets[2][1])

    def test_requested_multipv_is_bounded_by_engine_capability(self):
        board = chess.Board()
        stockfish = stockfish_mock()
        stockfish.options["MultiPV"] = SimpleNamespace(min=1, max=6)
        stockfish._search = Mock(return_value=[info(board, "e2e4", 0)])
        stockfish.analyse(board, "human", 300)
        self.assertEqual(stockfish._search.call_args.args[2], 6)

    def test_restart_reapplies_strength_and_resets_cancellation(self):
        stockfish = stockfish_mock()
        stockfish.set_strength("human", 1800)
        stockfish.close()
        replacement = Mock(options=options(), id={"name": "Replacement"})
        with patch("chessbot.engine.chess.engine.SimpleEngine.popen_uci",
                   return_value=replacement):
            stockfish.start()
        self.assertFalse(stockfish._cancelled.is_set())
        replacement.configure.reset_mock()
        stockfish.set_strength("human", 1800)
        replacement.configure.assert_called_once()
        self.assertEqual(replacement.configure.call_args.args[0]["UCI_Elo"], 1800)
        self.assertTrue(replacement.configure.call_args.args[0]["UCI_LimitStrength"])

    def test_brilliant_reverification_rejects_unsound_or_unverified_alternative(self):
        fen, ordinary, sacrifice = STYLE_FIXTURES["brilliant"]
        board = chess.Board(fen)
        baseline = info(board, ordinary, 0)
        offered = info(board, sacrifice, -10)
        for verified in ([baseline, info(board, sacrifice, -80)], [offered]):
            with self.subTest(verified_roots=[item["pv"][0] for item in verified]):
                stockfish = stockfish_mock()
                stockfish._search = Mock(side_effect=[[baseline, offered], verified])
                analysis = stockfish.analyse(board, "brilliant")
                self.assertEqual(analysis.move, baseline["pv"][0])
                self.assertEqual(stockfish._search.call_count, 2)
                self.assertEqual(set(stockfish._search.call_args.args[3]),
                                 {baseline["pv"][0], offered["pv"][0]})


class AnalysisHandle:
    """Minimal synchronous analysis context; callbacks model cancellation races."""

    def __init__(self, candidates, bestmove, *, on_enter=None):
        self.multipv = candidates
        self.wait = Mock(return_value=chess.engine.BestMove(bestmove, None))
        self.stop = Mock()
        self.on_enter = on_enter
        self.exited = False

    def __enter__(self):
        if self.on_enter is not None:
            self.on_enter()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.exited = True
        self.stop()


class SearchLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.stockfish = stockfish_mock()
        self.board = chess.Board()
        self.candidates = [info(self.board, "e2e4", 100), info(self.board, "d2d4", 0)]
        self.final_move = self.candidates[1]["pv"][0]
        self.handle = AnalysisHandle(self.candidates, self.final_move)
        self.stockfish.engine.analysis.return_value = self.handle

    def test_search_tags_final_bestmove_and_forwards_search_constraints(self):
        limit = chess.engine.Limit(time=0.1)
        roots = [candidate["pv"][0] for candidate in self.candidates]
        actual = self.stockfish._search(self.board, limit, 2, roots)
        self.stockfish.engine.analysis.assert_called_once_with(
            self.board, limit, multipv=2, root_moves=roots)
        self.assertEqual([item["pv"][0] for item in actual if item.get("_uci_bestmove")],
                         [self.final_move])
        self.handle.wait.assert_called_once()
        self.assertTrue(self.handle.exited)
        self.assertIsNone(self.stockfish._active_analysis)

    def test_precancelled_search_never_starts(self):
        self.stockfish.cancel_analysis()
        self.assertEqual(self.stockfish._search(self.board, chess.engine.Limit(time=1), 1), [])
        self.stockfish.engine.analysis.assert_not_called()
        self.assertIsNone(self.stockfish._active_analysis)

    def test_cancel_stops_registered_analysis_before_wait_finishes(self):
        def wait_for_stop():
            self.assertIs(self.stockfish._active_analysis, self.handle)
            self.stockfish.cancel_analysis()
            self.handle.stop.assert_called()
            return chess.engine.BestMove(self.final_move, None)

        self.handle.wait.side_effect = wait_for_stop
        self.stockfish._search(self.board, chess.engine.Limit(time=60), 2)
        self.assertTrue(self.stockfish._cancelled.is_set())
        self.assertTrue(self.handle.exited)
        self.assertIsNone(self.stockfish._active_analysis)

    def test_cancel_between_context_entry_and_handle_registration_is_not_lost(self):
        self.handle.on_enter = self.stockfish.cancel_analysis

        def wait_after_cancel():
            self.handle.stop.assert_called()
            return chess.engine.BestMove(self.final_move, None)

        self.handle.wait.side_effect = wait_after_cancel
        self.stockfish._search(self.board, chess.engine.Limit(time=60), 2)
        self.assertTrue(self.handle.exited)
        self.assertIsNone(self.stockfish._active_analysis)

    def test_search_failure_releases_context_and_active_handle(self):
        self.handle.wait.side_effect = chess.engine.EngineError("fake search failed")
        with self.assertRaisesRegex(chess.engine.EngineError, "fake search failed"):
            self.stockfish._search(self.board, chess.engine.Limit(time=1), 1)
        self.assertTrue(self.handle.exited)
        self.handle.stop.assert_called()
        self.assertIsNone(self.stockfish._active_analysis)


if __name__ == "__main__":
    unittest.main()
