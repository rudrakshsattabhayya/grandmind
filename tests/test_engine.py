"""End-to-end test with a real Stockfish: sample PGN in, coach.html out. No network.
Skipped when Stockfish isn't installed. It checks structure, not exact evaluations,
because those differ between Stockfish versions."""
import io, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "plugins", "grandmind", "skills", "chess-coach", "scripts")
SAMPLE = os.path.join(ROOT, "example", "sample-games.pgn")
sys.path.insert(0, SCRIPTS)

import chess, chess.engine, chess.pgn
import fetch_games as F, lib

try:
    ENGINE = lib.find_engine()
except SystemExit:
    ENGINE = None


@unittest.skipUnless(ENGINE, "Stockfish is not installed")
class FullRun(unittest.TestCase):
    def test_sample_to_coach_app(self):
        out = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, out)

        def run(name, *args):
            p = subprocess.run([sys.executable, os.path.join(SCRIPTS, name), "--out", out, *args],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, f"{name}\n{p.stdout}\n{p.stderr}")
            return p.stdout

        games = ("--pgn", SAMPLE, "--user", "SamplePlayer")
        run("analyze.py", *games, "--max-games", "10")
        self.assertEqual(len(lib.load_evals(out)), 10)
        run("analyze.py", *games, "--max-games", "15")      # resumes: only 5 new games
        with open(os.path.join(out, "evals.jsonl")) as f:
            self.assertEqual(len(f.readlines()), 15)

        run("player_stats.py")
        run("puzzles.py", "--per-theme", "3")
        run("lessons.py")
        run("review.py")
        run("build_app.py", "--name", "Sample")

        puzzles = lib.load(os.path.join(out, "puzzles.json"))
        self.assertGreater(len(puzzles), 0)
        for z in puzzles:
            board = chess.Board(z["fen"])
            self.assertEqual({m.uci() for m in board.legal_moves}, set(z["legal"]), z["id"])

        with open(os.path.join(out, "coach.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("/*__COACH_DATA__*/null", html)
        self.assertIn("Sample", html)

    def test_mates_are_counted_in_moves(self):
        with chess.engine.SimpleEngine.popen_uci(ENGINE) as e:     # two rooks: 1.Rb7 and 2.Ra8#
            i = e.analyse(chess.Board("6k1/8/8/8/8/8/1R6/R5K1 w - - 0 1"), chess.engine.Limit(depth=12))
        self.assertEqual(lib.fmt_cp(lib.score_cp(i["score"].relative)), "mate in 2")

    def test_coaching_loop(self):
        """start on the older games, then refresh with newer ones: the cycle is judged and nothing is lost."""
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d); out = os.path.join(d, "work")
        games = F.select(F.read_pgn(SAMPLE), list(lib.FORMATS)); old, new = os.path.join(d, "old.pgn"), os.path.join(d, "new.pgn")
        F.write_pgn(old, games[:12]); F.write_pgn(new, games[10:20])     # two games overlap

        def coach(*args):
            p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "coach.py"), args[0], "--out", out, *args[1:]], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, f"{args}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}"); return p.stdout
        read = lambda n: lib.load(os.path.join(out, n))

        coach("start", "--pgn", old, "--user", "SamplePlayer", "--all", "--format", "rapid", "--min-new", "8", "--nodes", "3000", "--per-theme", "2")
        first, lessons, C = read("puzzles.json"), read("lessons.json"), read("cycles.json")
        self.assertEqual(len(C["cycles"]), 1); self.assertTrue(C["cycles"][0]["focus"])
        for s in C["cycles"][0]["focus"]:
            if s != "clock": self.assertTrue([p for p in first if s in p["sk"]], s)

        practice = read("practice.json"); self.assertEqual(len(practice["items"]), len(first) + len(lessons))
        for x in practice["items"]:         # what the Lichess extension relies on
            board = chess.Board(x["fen"]); self.assertEqual({m.uci() for m in board.legal_moves}, set(x["moves"])); self.assertIn(x["sol"], x["ok"]); self.assertNotIn(x["played"], x["ok"])
            for u, (san, cp, reply, line, gain) in x["moves"].items():
                b2 = board.copy(); b2.push_uci(u); self.assertTrue(b2.is_game_over() if reply is None else chess.Move.from_uci(reply) in b2.legal_moves, (x["id"], u))
            self.assertFalse(chess.pgn.read_game(io.StringIO(x["pgn"])).errors); self.assertIn("[%cal G", x["pgn"])

        self.assertIn("Nothing new", coach("refresh", "--pgn", old)); self.assertEqual(len(read("cycles.json")["cycles"]), 1)
        self.assertIn("8 new games", coach("refresh", "--pgn", new)); C = read("cycles.json")
        self.assertEqual((len(C["cycles"]), C["cycles"][0]["result"]["games"]), (2, 8))
        self.assertLessEqual({p["id"] for p in first}, {p["id"] for p in read("puzzles.json")})       # old puzzles can still come back
        self.assertLessEqual({l["id"] for l in lessons}, {l["id"] for l in read("lessons.json")})
        ids = [p["pos"] for p in read("puzzles.json")]; self.assertEqual(len(ids), len(set(ids)))
        with open(os.path.join(out, "coach.html"), encoding="utf-8") as f: self.assertIn('"past":[{"n":1', f.read())


if __name__ == "__main__":
    unittest.main()
