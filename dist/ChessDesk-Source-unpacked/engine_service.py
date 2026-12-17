"""A cancellable UCI worker with independent full-strength coaching."""
import os
from pathlib import Path
import queue
import random
import subprocess
import sys
import threading
import chess
import chess.engine
from training import PROFILES, STRONG_OPTIONS, playing_options, choose_mistake, make_review, opportunity_feedback
from brilliant import SHALLOW_NODES, DEEP_NODES, offered_sacrifice, quality_candidate, apply_brilliant


def resource_path(relative):
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / relative


class SearchCancelled(Exception):
    pass


class EngineService:
    def __init__(self, rng=None, review_seconds=.8):
        self.events = queue.Queue()
        self.jobs = queue.Queue()
        self.lock = threading.Lock()
        self.current = None
        self.engine = None
        self.closed = False
        self.cancelled = threading.Event()
        self.rng = rng if rng is not None else random.Random()
        self.review_seconds = review_seconds
        self.thread = threading.Thread(target=self._run, daemon=True, name="Stockfish worker")
        self.thread.start()

    def cancel(self):
        self.cancelled.set()
        with self.lock:
            if self.current is not None:
                try:
                    self.current.stop()
                except chess.engine.EngineTerminatedError:
                    pass

    def search(self, board, seconds, token, difficulty="full", review_ply=None,
               previous_ai=None, reply=True, coach=False, hint=False):
        if difficulty not in PROFILES:
            raise ValueError("Unknown difficulty")
        self.cancel()
        cancelled = threading.Event()
        self.cancelled = cancelled
        self.jobs.put((board.copy(stack=True), seconds, token, cancelled, difficulty,
                       review_ply, previous_ai, reply, coach, hint))

    def close(self):
        self.closed = True
        self.cancel()
        self.jobs.put(None)
        if self.engine:
            self.engine.close()

    def _check(self, cancelled):
        if self.closed or cancelled.is_set():
            raise SearchCancelled()

    def _analyse(self, board, seconds, cancelled, options=None, multipv=1, root_moves=None, limit=None, fresh=False, exact=False):
        self._check(cancelled)
        completed = {}
        try:
            with self.engine.analysis(board, limit or chess.engine.Limit(time=seconds), multipv=multipv,
                                      root_moves=root_moves, options=options or STRONG_OPTIONS,
                                      game=object() if fresh else None,
                                      info=chess.engine.INFO_ALL) as analysis:
                with self.lock:
                    self.current = analysis
                    if cancelled.is_set() or self.closed:
                        analysis.stop()
                for update in analysis:
                    if (exact and "score" in update and update.get("pv") and
                            not update.get("lowerbound") and not update.get("upperbound")):
                        # A node/time limit can interrupt the next aspiration search.
                        # Keep the last complete score and its matching depth/node counts.
                        completed[update.get("multipv", 1)-1] = dict(update)
                best = analysis.wait()
                infos = analysis.multipv
                if exact:
                    infos = [completed.get(i, info) for i, info in enumerate(infos)]
        finally:
            with self.lock:
                self.current = None
        self._check(cancelled)
        return best.move, infos

    def _review(self, board, move, cancelled, best_info=None, brilliant=False):
        if best_info is None:
            _, infos = self._analyse(board, self.review_seconds, cancelled)
            best_info = infos[0]
        after = board.copy(stack=True)
        after.push(move)
        outcome = after.outcome()
        depth = best_info.get("depth", 0)
        if outcome is not None:
            actual = (chess.engine.Cp(0) if outcome.winner is None else
                      chess.engine.MateGiven if outcome.winner == board.turn else chess.engine.Mate(0))
        elif move == best_info["pv"][0]:
            actual = best_info["score"].pov(board.turn)
        else:
            _, infos = self._analyse(board, self.review_seconds, cancelled, root_moves=[move])
            actual = infos[0]["score"].pov(board.turn)
            depth = infos[0].get("depth", 0)
        report = make_review(board, move, best_info, actual, depth)
        if brilliant and outcome is None and quality_candidate(board, report, actual):
            report = self._brilliant_review(board, move, cancelled, report, actual)
        return report

    def _cold_analysis(self, board, move, nodes, cancelled):
        # Old transposition entries must not make the tiny search look deep.
        self._check(cancelled)
        self.engine.configure({"Clear Hash": None})
        _, infos = self._analyse(board, None, cancelled, root_moves=[move],
                                 options={**STRONG_OPTIONS, "Threads": 1},
                                 limit=chess.engine.Limit(nodes=nodes, time=1.5), fresh=True, exact=True)
        return infos[0]

    def _brilliant_review(self, board, move, cancelled, report, actual):
        sacrifice = offered_sacrifice(board, move)
        self._check(cancelled)
        shallow = deep = None
        if sacrifice is None:
            if actual.score(mate_score=100000) < 100:
                return report
            shallow = self._cold_analysis(board, move, SHALLOW_NODES, cancelled)
            low = shallow.get("score")
            if low is None or low.pov(board.turn).is_mate() or low.pov(board.turn).score() > -50:
                return report
            deep = self._cold_analysis(board, move, DEEP_NODES, cancelled)
        alternatives = [m for m in board.legal_moves if m != move]
        _, infos = self._analyse(board, None, cancelled, root_moves=alternatives,
                                 options={**STRONG_OPTIONS, "Threads": 1},
                                 limit=chess.engine.Limit(nodes=DEEP_NODES, time=1.0), fresh=True, exact=True)
        return apply_brilliant(board, report, actual, infos[0], sacrifice, shallow, deep)

    def _play(self, board, seconds, cancelled, profile, coach):
        elo = self.engine.options["UCI_Elo"]
        options = playing_options(profile, elo.min, elo.max)
        move, infos = self._analyse(board, seconds, cancelled, options=options)
        best_info = infos[0] if profile.elo is None else None
        injected = False
        if profile.mistake_rate and self.rng.random() < profile.mistake_rate:
            _, strong = self._analyse(board, self.review_seconds, cancelled)
            best_info = strong[0]
            legal = [m for m in board.legal_moves if m != best_info["pv"][0]]
            if legal:
                pool = self.rng.sample(legal, min(12, len(legal)))
                _, candidates = self._analyse(board, self.review_seconds, cancelled,
                                              multipv=len(pool), root_moves=pool)
                candidate = choose_mistake(board, best_info, candidates, profile, self.rng)
                if candidate:
                    move = candidate
                    injected = True
        info = dict(infos[0])
        info["difficulty"] = profile.key
        info["injected"] = injected
        if coach:
            info["opportunity"] = self._review(board, move, cancelled, best_info)
        return move, info

    def _run(self):
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            self.engine = chess.engine.SimpleEngine.popen_uci(
                str(resource_path("assets/stockfish.exe")), creationflags=flags, timeout=15)
            self.engine.configure({"Threads": max(1, min(8, (os.cpu_count() or 2)//2)),
                                   "Hash": 256, **STRONG_OPTIONS})
            self.events.put(("ready", self.engine.id.get("name", "Stockfish")))
            while not self.closed:
                job = self.jobs.get()
                if job is None:
                    break
                board, seconds, token, cancelled, difficulty, review_ply, previous_ai, reply, coach, hint = job
                try:
                    self._check(cancelled)
                    if hint:
                        move = None
                        if not board.is_game_over():
                            move, _ = self._analyse(board, seconds, cancelled)
                        self._check(cancelled)
                        self.events.put(("hint", token, move))
                    elif review_ply is not None:
                        if not board.move_stack or board.ply() != review_ply:
                            raise ValueError("Review must reference the last played move")
                        self.events.put(("phase", token, "review"))
                        before = board.copy(stack=True)
                        played = before.pop()
                        review = self._review(before, played, cancelled, brilliant=True)
                        review["opportunity"] = opportunity_feedback(previous_ai, review)
                        self._check(cancelled)
                        self.events.put(("review", token, review))
                    if reply and not hint and not board.is_game_over():
                        if coach:
                            self.events.put(("phase", token, "think"))
                        move, info = self._play(board, seconds, cancelled, PROFILES[difficulty], coach)
                        self._check(cancelled)
                        self.events.put(("move", token, move, info))
                    else:
                        self._check(cancelled)
                        self.events.put(("done", token))
                except SearchCancelled:
                    continue
                except Exception as error:
                    if not cancelled.is_set() and not self.closed:
                        self.events.put(("error", token, str(error)))
        except Exception as error:
            if not self.closed:
                self.events.put(("fatal", str(error)))
        finally:
            if self.engine:
                self.engine.close()
