import threading
import unittest
from types import SimpleNamespace
import chess
import chess.engine as ce
from engine_service import EngineService


class InterruptedAnalysis:
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def __iter__(self):
        yield {"score": ce.PovScore(ce.Cp(120), chess.WHITE), "pv": [chess.Move.from_uci("d2d4")],
               "depth": 12, "nodes": 60000}
        yield self.multipv[0]
    @property
    def multipv(self):
        return [{"score": ce.PovScore(ce.Cp(170), chess.WHITE), "pv": [chess.Move.from_uci("d2d4")],
                 "lowerbound": True, "depth": 13, "nodes": 100000}]
    def wait(self):
        return SimpleNamespace(move=chess.Move.from_uci("d2d4"))


class EngineScoreTests(unittest.TestCase):
    def test_brilliant_probe_uses_last_complete_score_not_interrupted_bound(self):
        service = EngineService.__new__(EngineService)
        service.closed = False
        service.lock = threading.Lock()
        service.current = None
        service.engine = SimpleNamespace(analysis=lambda *args, **kwargs: InterruptedAnalysis())
        _, infos = service._analyse(chess.Board(), .1, threading.Event(), exact=True)
        self.assertEqual(infos[0]["depth"], 12)
        self.assertEqual(infos[0]["nodes"], 60000)
        self.assertEqual(infos[0]["score"].white().score(), 120)
        self.assertFalse(infos[0].get("lowerbound"))


if __name__ == "__main__":
    unittest.main()
