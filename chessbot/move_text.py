# made by stk developer
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 stk developer. Attribution terms: see NOTICE.
"""Explain a verified orthodox chess move in the selected language, without guesses."""
from __future__ import annotations

import chess

from .i18n import get_language, normalize_language


_PIECE_NAMES = {
    # Each pair is the moving piece and the captured piece, with needed articles.
    "en": {
        chess.PAWN: ("pawn", "pawn"),
        chess.KNIGHT: ("knight", "knight"),
        chess.BISHOP: ("bishop", "bishop"),
        chess.ROOK: ("rook", "rook"),
        chess.QUEEN: ("queen", "queen"),
        chess.KING: ("king", "king"),
    },
    "tr": {
        chess.PAWN: ("piyonu", "piyonunu"),
        chess.KNIGHT: ("atı", "atını"),
        chess.BISHOP: ("fili", "filini"),
        chess.ROOK: ("kaleyi", "kalesini"),
        chess.QUEEN: ("veziri", "vezirini"),
        chess.KING: ("şahı", "şahını"),
    },
    "de": {
        chess.PAWN: ("den Bauern", "den gegnerischen Bauern"),
        chess.KNIGHT: ("den Springer", "den gegnerischen Springer"),
        chess.BISHOP: ("den Läufer", "den gegnerischen Läufer"),
        chess.ROOK: ("den Turm", "den gegnerischen Turm"),
        chess.QUEEN: ("die Dame", "die gegnerische Dame"),
        chess.KING: ("den König", "den gegnerischen König"),
    },
    "es": {
        chess.PAWN: ("el peón", "el peón rival"),
        chess.KNIGHT: ("el caballo", "el caballo rival"),
        chess.BISHOP: ("el alfil", "el alfil rival"),
        chess.ROOK: ("la torre", "la torre rival"),
        chess.QUEEN: ("la dama", "la dama rival"),
        chess.KING: ("el rey", "el rey rival"),
    },
    "fr": {
        chess.PAWN: ("le pion", "le pion adverse"),
        chess.KNIGHT: ("le cavalier", "le cavalier adverse"),
        chess.BISHOP: ("le fou", "le fou adverse"),
        chess.ROOK: ("la tour", "la tour adverse"),
        chess.QUEEN: ("la dame", "la dame adverse"),
        chess.KING: ("le roi", "le roi adverse"),
    },
    "pt": {
        chess.PAWN: ("o peão", "o peão adversário"),
        chess.KNIGHT: ("o cavalo", "o cavalo adversário"),
        chess.BISHOP: ("o bispo", "o bispo adversário"),
        chess.ROOK: ("a torre", "a torre adversária"),
        chess.QUEEN: ("a rainha", "a rainha adversária"),
        chess.KING: ("o rei", "o rei adversário"),
    },
}
_PROMOTIONS = {
    "en": {
        chess.QUEEN: "queen", chess.ROOK: "rook",
        chess.BISHOP: "bishop", chess.KNIGHT: "knight",
    },
    "tr": {
        chess.QUEEN: "vezire", chess.ROOK: "kaleye",
        chess.BISHOP: "file", chess.KNIGHT: "ata",
    },
    "de": {
        chess.QUEEN: "eine Dame", chess.ROOK: "einen Turm",
        chess.BISHOP: "einen Läufer", chess.KNIGHT: "einen Springer",
    },
    "es": {
        chess.QUEEN: "dama", chess.ROOK: "torre",
        chess.BISHOP: "alfil", chess.KNIGHT: "caballo",
    },
    "fr": {
        chess.QUEEN: "dame", chess.ROOK: "tour",
        chess.BISHOP: "fou", chess.KNIGHT: "cavalier",
    },
    "pt": {
        chess.QUEEN: "rainha", chess.ROOK: "torre",
        chess.BISHOP: "bispo", chess.KNIGHT: "cavalo",
    },
}
_TEXT = {
    "en": {
        "move": "Move the {piece} from {source} to {destination}",
        "promotion": " and promote it to a {piece}",
        "castle": "Castle {side}: king {source} → {destination}, rook {rook_source} → {rook_target}.",
        "kingside": "kingside", "queenside": "queenside",
        "en_passant": "You capture the pawn on {square} en passant.",
        "capture": "You capture the opponent's {piece}.",
        "checkmate": "You checkmate the opponent.",
        "check": "You give check.",
        "stalemate": "Stalemate; the game ends in a draw.",
    },
    "tr": {
        "move": "{source} karesindeki {piece} {destination} karesine oyna",
        "promotion": " ve {piece} terfi ettir",
        "castle": "{side} rok yap: şah {source} → {destination}, kale {rook_source} → {rook_target}.",
        "kingside": "Kısa", "queenside": "Uzun",
        "en_passant": "Geçerken alma ile {square} karesindeki piyonu alırsın.",
        "capture": "Rakibin {piece} alırsın.",
        "checkmate": "Rakibi mat edersin.",
        "check": "Şah çekersin.",
        "stalemate": "Pat olur; oyun berabere biter.",
    },
    "de": {
        "move": "Ziehe {piece} von {source} nach {destination}",
        "promotion": " und wandle ihn in {piece} um",
        "castle": "Rochiere {side}: König {source} → {destination}, Turm {rook_source} → {rook_target}.",
        "kingside": "kurz", "queenside": "lang",
        "en_passant": "Du schlägst den Bauern auf {square} en passant.",
        "capture": "Du schlägst {piece}.",
        "checkmate": "Du setzt den Gegner schachmatt.",
        "check": "Du gibst Schach.",
        "stalemate": "Patt; die Partie endet remis.",
    },
    "es": {
        "move": "Mueve {piece} de {source} a {destination}",
        "promotion": " y promuévelo a {piece}",
        "castle": "Enroca {side}: rey {source} → {destination}, torre {rook_source} → {rook_target}.",
        "kingside": "en el flanco de rey", "queenside": "en el flanco de dama",
        "en_passant": "Capturas al paso el peón de {square}.",
        "capture": "Capturas {piece}.",
        "checkmate": "Das jaque mate al rival.",
        "check": "Das jaque.",
        "stalemate": "Ahogado; la partida termina en tablas.",
    },
    "fr": {
        "move": "Déplace {piece} de {source} à {destination}",
        "promotion": " et promeus-le en {piece}",
        "castle": "Effectue le {side} roque : roi {source} → {destination}, tour {rook_source} → {rook_target}.",
        "kingside": "petit", "queenside": "grand",
        "en_passant": "Tu prends en passant le pion en {square}.",
        "capture": "Tu prends {piece}.",
        "checkmate": "Tu fais échec et mat à l'adversaire.",
        "check": "Tu fais échec.",
        "stalemate": "Pat ; la partie se termine par une nulle.",
    },
    "pt": {
        "move": "Move {piece} de {source} para {destination}",
        "promotion": " e promove-o a {piece}",
        "castle": "Faz o roque {side}: rei {source} → {destination}, torre {rook_source} → {rook_target}.",
        "kingside": "pequeno", "queenside": "grande",
        "en_passant": "Capturas en passant o peão em {square}.",
        "capture": "Capturas {piece}.",
        "checkmate": "Dás xeque-mate ao adversário.",
        "check": "Dás xeque.",
        "stalemate": "Afogamento; a partida termina empatada.",
    },
}


def explain_move(fen: str, uci: str, *, language: str | None = None) -> str:
    """Use the recommendation's own pre-move FEN; omit unverified explanations.

    python-chess validates legality and special moves. En passant captures a pawn
    beside the destination, and a capture alone never proves a net material gain.
    An omitted language follows i18n.get_language(); an explicit language overrides
    that selection. Sentence tables stay independent of the UI catalogs.
    """
    try:
        board = chess.Board(fen)
        move = chess.Move.from_uci(uci)
    except (ValueError, TypeError, AttributeError):
        return ""
    if not board.is_valid() or move not in board.legal_moves:
        return ""

    source = chess.square_name(move.from_square)
    destination = chess.square_name(move.to_square)
    piece = board.piece_at(move.from_square)
    if piece is None:
        return ""

    language = normalize_language(get_language() if language is None else language)
    text = _TEXT[language]
    names = _PIECE_NAMES[language]

    if board.is_castling(move):
        short = board.is_kingside_castling(move)
        rank = "1" if board.turn == chess.WHITE else "8"
        rook_source, rook_target = ("h", "f") if short else ("a", "d")
        instruction = text["castle"].format(
            side=text["kingside" if short else "queenside"],
            source=source, destination=destination,
            rook_source=f"{rook_source}{rank}", rook_target=f"{rook_target}{rank}",
        )
    else:
        instruction = text["move"].format(
            source=source, destination=destination, piece=names[piece.piece_type][0],
        )
        if move.promotion:
            instruction += text["promotion"].format(piece=_PROMOTIONS[language][move.promotion])
        instruction += "."

    details = []
    if board.is_en_passant(move):
        captured_square = move.to_square + (-8 if board.turn == chess.WHITE else 8)
        details.append(text["en_passant"].format(square=chess.square_name(captured_square)))
    elif board.is_capture(move):
        captured = board.piece_at(move.to_square)
        if captured is not None:
            details.append(text["capture"].format(piece=names[captured.piece_type][1]))

    board.push(move)
    if board.is_checkmate():
        details.append(text["checkmate"])
    elif board.is_check():
        details.append(text["check"])
    elif board.is_stalemate():
        details.append(text["stalemate"])
    return " ".join([instruction, *details])
