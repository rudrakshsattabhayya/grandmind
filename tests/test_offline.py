"""Offline tests: no network and no Stockfish. Engine results come from a recorded fixture,
so the same input always gives the same numbers.

    pip install chess
    python -m unittest discover -s tests -v
"""
import contextlib, datetime, io, json, os, shutil, subprocess, sys, tempfile, unittest, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "plugins", "grandmind", "skills", "chess-coach")
SCRIPTS = os.path.join(SKILL, "scripts")
SAMPLE = os.path.join(ROOT, "example", "sample-games.pgn")
EVALS = os.path.join(ROOT, "tests", "fixtures", "sample-evals.jsonl")
sys.path.insert(0, SCRIPTS)

import chess
import coach, cycle, fetch_games as F, history, lib, motifs, skills


class Scoring(unittest.TestCase):
    def test_winning_chances(self):
        self.assertAlmostEqual(lib.wp(0), 50)
        self.assertAlmostEqual(lib.wp(150) + lib.wp(-150), 100)
        self.assertGreater(lib.wp(300), lib.wp(100))
        self.assertEqual(lib.wp(9999), lib.wp(1500))      # mates are capped

    def test_accuracy_range(self):
        self.assertAlmostEqual(lib.acc(0), 100, places=1)
        self.assertEqual(lib.acc(100), 0)

    def test_mate_wording(self):
        self.assertEqual(lib.fmt_cp(9999), "mate in 1")
        self.assertEqual(lib.fmt_cp(9997), "mate in 3")      # the engine counts mates in moves
        self.assertEqual(lib.fmt_cp(-9998), "you get mated in 2")
        self.assertEqual(lib.fmt_cp(150), "+1.5")

    def test_time_controls(self):
        self.assertEqual(lib.parse_tc("600"), (600, 0, "rapid"))
        self.assertEqual(lib.parse_tc("180+2"), (180, 2, "blitz"))
        self.assertEqual(lib.parse_tc("60"), (60, 0, "bullet"))
        self.assertEqual(lib.parse_tc("1/86400")[2], "daily")

    def test_sites_name_formats_differently(self):
        self.assertEqual(lib.parse_tc("300+5", "lichess")[2], "rapid")
        self.assertEqual(lib.parse_tc("300+5", "chess.com")[2], "blitz")
        self.assertEqual(lib.parse_tc("1800+20", "lichess")[2], "classical")
        self.assertEqual(lib.parse_tc("1800+20", "chess.com")[2], "rapid")

    def test_opening_families(self):
        self.assertEqual(lib.opening_family("Sicilian Defense: Najdorf Variation"), "Sicilian Defense")
        self.assertEqual(lib.opening_family("Caro Kann Defense Advance Variation"), "Caro-Kann Defense")


class Tactics(unittest.TestCase):
    def tags(self, fen, move):
        b = chess.Board(fen)
        self.assertTrue(b.is_valid(), fen)
        return motifs.motifs_of_move(b, chess.Move.from_uci(move))

    def test_knight_fork(self):
        self.assertIn("fork", self.tags("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "d5c7"))

    def test_pin(self):
        self.assertIn("pin", self.tags("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", "f1b5"))

    def test_skewer(self):
        self.assertIn("skewer", self.tags("q7/8/8/k7/8/8/8/1R4K1 w - - 0 1", "b1a1"))

    def test_loose_piece(self):
        self.assertIn("free", self.tags("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1", "d1d5"))

    def test_back_rank_mate(self):
        self.assertEqual(self.tags("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "a1a8"), {"backrank"})

    def test_smothered_mate(self):
        self.assertEqual(self.tags("6rk/6pp/8/6N1/8/8/8/6K1 w - - 0 1", "g5f7"), {"smothered"})

    def test_quiet_move_has_no_tactic(self):
        self.assertEqual(motifs.motifs_of_move(chess.Board(), chess.Move.from_uci("e2e4")), set())


class SampleGames(unittest.TestCase):
    """Parse the sample PGN and build the profile from recorded engine results."""

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp()
        cls.games = lib.read_games(SAMPLE, "sampleplayer")       # username case must not matter
        # --estimate prepares the games without starting the engine
        cls.run_script("analyze.py", "--pgn", SAMPLE, "--user", "SamplePlayer", "--estimate")
        shutil.copy(EVALS, os.path.join(cls.out, "evals.jsonl"))
        cls.run_script("player_stats.py")
        cls.stats = lib.load(os.path.join(cls.out, "stats.json"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out)

    @classmethod
    def run_script(cls, name, *args):
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, name), "--out", cls.out, *args],
                           capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if p.returncode:
            raise AssertionError(f"{name} failed:\n{p.stdout}\n{p.stderr}")
        return p.stdout

    def test_every_game_is_read(self):
        self.assertEqual(len(self.games), 40)
        self.assertEqual({g["cat"] for g in self.games}, {"rapid"})
        self.assertTrue(all(len(g["moves"]) == len(g["clk"]) for g in self.games))

    def test_unknown_player_has_no_games(self):
        self.assertEqual(lib.read_games(SAMPLE, "nobody"), [])

    def test_recorded_results_match_the_games(self):
        self.assertEqual(len(lib.load_evals(self.out)), 40)

    def test_profile_numbers(self):
        S = self.stats
        self.assertEqual((S["n_all"], S["n_an"], S["n_moves"]), (40, 40, 1460))
        self.assertAlmostEqual(S["bl_per_game"], 2.1, places=2)
        self.assertEqual(S["blindspots"]["allowed"]["free"], 20)
        self.assertEqual(S["blindspots"]["missed"]["fork"], 6)

    def test_same_input_same_output(self):
        self.run_script("player_stats.py")
        self.assertEqual(lib.load(os.path.join(self.out, "stats.json")), self.stats)

    def test_cycle_page_save_and_restore(self):
        self.run_script("cycle.py", "--today", "2026-06-01")
        state = cycle.load_state(self.out); focus = state["cycles"][0]["focus"]
        self.assertEqual((len(state["cycles"]), len(focus)), (1, 3))
        self.run_script("build_app.py", "--name", "Sample")
        with open(os.path.join(self.out, "coach.html"), encoding="utf-8") as f: html = f.read()
        self.assertIn('"cycle":{"n":1', html); self.assertIn('name="grandmind-coach"', html); self.assertIn(skills.SKILLS[focus[0]]["name"], html)
        lib.dump(dict(accounts=["SamplePlayer"], formats=["rapid"]), os.path.join(self.out, "config.json"))
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d); kept, back = os.path.join(d, "kept"), os.path.join(d, "back")
        history.save(self.out, kept)
        index = lib.load(os.path.join(kept, "index.json"))["files"]
        self.assertTrue(all(x["tags"] and os.path.exists(os.path.join(kept, x["file"])) for x in index))
        self.assertTrue([x for x in index if "cycle-01" in x["tags"] and focus[0] in x["tags"]])
        history.restore(kept, back)
        for n in ("cycles.json", "evals.jsonl", "config.json"):
            with open(os.path.join(self.out, n), "rb") as a, open(os.path.join(back, n), "rb") as b: self.assertEqual(a.read(), b.read(), n)
        with self.assertRaises(SystemExit): history.restore(kept, back)      # never over an existing coach

    def test_checkin_runs(self):
        self.assertTrue(self.run_script("checkin.py").strip())


def pgn(n, date, site="chess.com", white="anna", black="bob", tc="180", result="1-0", extra=""):
    link = f"https://www.chess.com/game/live/{n}" if site == "chess.com" else f"https://lichess.org/g{n}"
    head = f'[Event "x"]\n[Site "{"Chess.com" if site == "chess.com" else link}"]\n[White "{white}"]\n[Black "{black}"]\n[Result "{result}"]\n' \
           f'[UTCDate "{date}"]\n[UTCTime "10:00:{n % 60:02d}"]\n[TimeControl "{tc}"]\n{extra}'
    return head + (f'[Link "{link}"]\n' if site == "chess.com" else "") + f"\n1. e4 e5 2. Nf3 {result}"


class Choosing(unittest.TestCase):
    """The person picks the games: how many, from when, and which time formats."""
    today = datetime.date(2026, 3, 31)

    def test_dates(self):
        w = lambda s, **k: F.parse_when(s, today=self.today, **k).isoformat()
        self.assertEqual(w("30d"), "2026-03-01")
        self.assertEqual(w("1m"), "2026-02-28")          # no 31 February
        self.assertEqual(w("1y"), "2025-03-31")
        self.assertEqual((w("2026-02"), w("2026-02", end=True)), ("2026-02-01", "2026-02-28"))
        for bad in ("soon", "2026-13", "2026-02-31"):
            with self.assertRaises(SystemExit): F.parse_when(bad)

    def test_formats(self):
        self.assertEqual(F.parse_formats("Rapid, blitz"), ["rapid", "blitz"])
        self.assertEqual(F.parse_formats("all"), list(lib.FORMATS))
        with self.assertRaises(SystemExit): F.parse_formats("fast")

    def test_select(self):
        g = [pgn(1, "2026.01.01"), pgn(2, "2026.01.02", tc="600"), pgn(3, "2026.01.03"), pgn(4, "2026.01.04", tc="60"),
             pgn(5, "2026.01.05", result="*"), pgn(6, "2026.01.06", extra='[Variant "Chess960"]\n'), pgn(7, "2026.01.07", tc="1/86400")]
        ids = lambda x: [int(F.headers(t)["Link"].rsplit("/")[-1]) for t in x]
        self.assertEqual(ids(F.select(g[::-1], ["blitz", "rapid"])), [1, 2, 3])
        self.assertEqual(ids(F.select(g, ["blitz", "rapid"], 2)), [2, 3])
        self.assertEqual(ids(F.select(g, ["blitz"], None, datetime.date(2026, 1, 2))), [3])
        self.assertEqual(ids(F.select(g, ["blitz"], None, None, datetime.date(2026, 1, 2))), [1])

    def test_merge_drops_repeats(self):
        a, b = pgn(1, "2026.01.01"), pgn(2, "2026.01.02", site="lichess")
        self.assertEqual(F.merge([a], [a, b, b]), [a, b])

    def test_downloads_stop_early_and_filter(self):
        asked = []
        def get(url, accept=None):
            asked.append(url)
            if url.endswith("archives"): return json.dumps(dict(archives=[f"https://api.chess.com/pub/player/anna/games/2026/{m:02d}" for m in (1, 2, 3)]))
            if "lichess" in url: return pgn(9, "2026.03.09", site="lichess")
            m = int(url.split("/")[-2]); return "\n\n\n".join(pgn(10 * m + k, f"2026.{m:02d}.0{k}", tc="600" if k == 1 else "180") for k in (1, 2, 3))
        real, F.get = F.get, get
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                got = F.chesscom("Anna", ["blitz"], 3)
            self.assertEqual([F.headers(g)["UTCDate"] for g in got], ["2026.02.03", "2026.03.02", "2026.03.03"])
            self.assertFalse([u for u in asked if "/01/" in u])     # January was never needed
            self.assertEqual(len(F.lichess("anna", ["blitz", "rapid"], 5, datetime.date(2026, 3, 1))), 1)
            self.assertIn("perfType=blitz%2Crapid", asked[-1]); self.assertIn("max=5", asked[-1]); self.assertIn("since=1772323200000", asked[-1])
        finally:
            F.get = real

    def test_two_accounts_are_one_player(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d); p = os.path.join(d, "g.pgn")
        # on Lichess "anna" is a stranger: the player is called anna_b there
        F.write_pgn(p, [pgn(1, "2026.01.01"), pgn(2, "2026.01.02", "lichess", "anna", "anna_b"), pgn(3, "2026.01.03", "lichess", "anna", "carl"), pgn(1, "2026.01.01")])
        g = lib.read_games(p, ["chess.com:Anna", "lichess:anna_b"])
        self.assertEqual([(x["site"], x["white"], x["result"]) for x in g], [("chess.com", True, "W"), ("lichess", False, "L")])

    def test_start_asks_instead_of_guessing(self):
        for args, word in ((["--chesscom", "anna"], "which games, which time formats"), (["--chesscom", "anna", "--max-games", "50"], "which time formats"), (["--all", "--format", "all"], "username")):
            p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "coach.py"), "start", "--out", "/nonexistent/x", *args], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2); self.assertIn(word, p.stderr)


class Cycles(unittest.TestCase):
    """The coaching cycle on made-up results, so the right verdict is known."""

    def play(self, n, start=0, cat="blitz", **rates):
        """n games where skill s fails at the given rate, spread evenly: avoid_fork=0.3 fails in 3 of 10 games."""
        for i in range(start, start + n):
            d = datetime.datetime(2026, 1, 1) + datetime.timedelta(hours=i)
            self.G.append(dict(site="chess.com", me="anna", cat=cat, date=d.strftime("%Y.%m.%d"), time=d.strftime("%H:%M:%S")))
            m = {s: [0, 0, 0.0] for s in skills.SKILLS}; k = i - start
            for s, r in rates.items():
                hit = int((k + 1) * r) - int(k * r); m[s.replace("_", "-")] = [hit, 1, 0.3 * hit]
            self.M[len(self.G) - 1] = m

    def setUp(self):
        self.G, self.M, self.state = [], {}, dict(version=1, cycles=[], skills={})

    def go(self, day, **k): return cycle.advance(self.state, self.G, self.M, f"2026-06-{day:02d}", **k)
    def of(self, s): return self.state["skills"][s]["state"]
    def last(self, s): return self.state["cycles"][-2]["result"]["focus"][s]["verdict"]

    def test_focus_is_what_costs_most(self):
        self.play(200, avoid_fork=0.4, avoid_pin=0.1, find_mate=0.3, avoid_skewer=0.01, phase_mid=0.3, punish=0.2)
        self.assertEqual(self.go(1), "opened")
        self.assertEqual(self.state["cycles"][0]["focus"], ["avoid-fork", "find-mate", "phase-mid"])

    def test_waits_for_enough_games_and_is_safe_to_rerun(self):
        self.play(200, avoid_fork=0.4); self.go(1); before = json.dumps(self.state["cycles"][0]["baseline"])
        self.assertEqual(self.go(2), "waiting")
        self.play(49, 200, avoid_fork=0.0); self.assertEqual(self.go(3), "waiting"); self.assertEqual(self.go(3), "waiting")
        self.assertEqual((len(self.state["cycles"]), self.state["cycles"][0]["new_games"]), (1, 49))
        self.assertEqual(json.dumps(self.state["cycles"][0]["baseline"]), before)
        self.play(1, 249, avoid_fork=0.0); self.assertEqual(self.go(4), "judged"); self.assertEqual(self.go(4), "waiting")
        self.assertEqual(len(self.state["cycles"]), 2)

    def test_no_change_is_not_called_progress(self):
        self.play(300, avoid_fork=0.3); self.go(1); self.play(60, 300, avoid_fork=0.28); self.go(2)
        self.assertEqual(self.last("avoid-fork"), "unclear"); self.assertEqual(self.of("avoid-fork"), "learning")

    def test_learn_hold_and_slip(self):
        self.play(300, avoid_fork=0.4); self.go(1)
        self.play(100, 300, avoid_fork=0.3); self.go(2)
        self.assertEqual((self.last("avoid-fork"), self.of("avoid-fork")), ("improved", "improving"))
        self.assertIn("avoid-fork", self.state["cycles"][-1]["focus"])          # confirm it before moving on
        self.play(100, 400, avoid_fork=0.1); self.go(3); self.assertEqual(self.of("avoid-fork"), "learned")
        self.assertNotIn("avoid-fork", self.state["cycles"][-1]["focus"])
        self.play(100, 500, avoid_fork=0.12); self.go(4); self.assertEqual(self.of("avoid-fork"), "learned")     # noise doesn't undo it
        self.play(100, 600, avoid_fork=0.4); self.go(5); self.assertEqual(self.of("avoid-fork"), "slipped")
        self.assertEqual(self.state["cycles"][-1]["focus"][0], "avoid-fork")

    def test_worse(self):
        self.play(300, avoid_fork=0.2); self.go(1); self.play(100, 300, avoid_fork=0.5); self.go(2)
        self.assertEqual(self.last("avoid-fork"), "worse")

    def test_switching_format_is_not_a_change_of_skill(self):
        self.play(200, avoid_fork=0.4); self.play(200, 200, cat="rapid", avoid_fork=0.1); self.go(1)
        self.play(100, 400, cat="rapid", avoid_fork=0.1); self.go(2)
        self.assertEqual(self.last("avoid-fork"), "unclear")


class Package(unittest.TestCase):
    def test_uploads_match_the_skill_folder(self):
        """chess-coach.zip and chess-coach.skill must be rebuilt whenever the skill changes."""
        norm = lambda b: b.replace(b"\r\n", b"\n")
        want = {}
        for d, dirs, files in os.walk(SKILL):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                p = os.path.join(d, f)
                with open(p, "rb") as h:
                    want["chess-coach/" + os.path.relpath(p, SKILL).replace(os.sep, "/")] = norm(h.read())
        for name in ("chess-coach.zip", "chess-coach.skill"):
            with zipfile.ZipFile(os.path.join(ROOT, name)) as z:
                got = {n: norm(z.read(n)) for n in z.namelist() if not n.endswith("/")}
            self.assertEqual(sorted(got), sorted(want), name)
            self.assertEqual([n for n in want if got[n] != want[n]], [], name)

    def test_extension_zip_matches_its_folder(self):
        src = os.path.join(ROOT, "extension"); want = {}
        for d, _, files in os.walk(src):
            for f in files:
                with open(os.path.join(d, f), "rb") as h: want["grandmind-lichess/" + os.path.relpath(os.path.join(d, f), src).replace(os.sep, "/")] = h.read()
        with zipfile.ZipFile(os.path.join(ROOT, "grandmind-lichess-extension.zip")) as z: got = {n: z.read(n) for n in z.namelist()}
        self.assertEqual(sorted(got), sorted(want)); self.assertEqual([n for n in want if got[n] != want[n]], [])

    def test_extension_stays_off_game_pages(self):
        with open(os.path.join(ROOT, "extension", "manifest.json"), encoding="utf-8") as f: m = json.load(f)
        self.assertEqual([c["matches"] for c in m["content_scripts"]], [["https://lichess.org/analysis*"], ["https://*.github.io/*"]])
        self.assertEqual((m["permissions"], m["host_permissions"]), (["storage", "offscreen", "activeTab", "scripting"], ["https://api.chess.com/pub/*", "https://lichess.org/api/games/*"]))

    def test_manifests_agree(self):
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            entry = json.load(f)["plugins"][0]
        with open(os.path.join(ROOT, "plugins", "grandmind", ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            plugin = json.load(f)
        self.assertEqual((entry["name"], entry["version"]), (plugin["name"], plugin["version"]))


if __name__ == "__main__":
    unittest.main()
