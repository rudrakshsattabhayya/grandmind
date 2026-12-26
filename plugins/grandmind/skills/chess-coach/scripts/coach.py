#!/usr/bin/env python3
"""Run the whole coach with one command, and keep the coaching cycle going.

  coach.py start   --out work --chesscom anna --lichess anna_b --max-games 500 --format rapid,blitz --tz 5.5
  coach.py start   --out work --pgn games.pgn --user anna --since 6m --format all
  coach.py refresh --out work            fetch new games, judge the cycle, open the next one, rebuild the page
  coach.py resume  --out work            continue a start or refresh that was interrupted
  coach.py status  --out work            settings, engine progress and the current cycle
  coach.py save    --out work --to DIR   write the coach's memory as tagged files (history.py)
  coach.py restore --out work --from DIR bring it back in a fresh session

The person chooses the scope: how many games per account (--max-games), a timeframe (--since/--until)
or everything (--all), and the time formats (--format). start refuses to guess.
Nothing here runs by itself: games are only fetched when start or refresh is called.
"""
import argparse, os, subprocess, sys, time
from lib import load, dump, parse_accounts
import fetch_games as F
import cycle, history

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda a, n: os.path.join(a.out, n)

ASK = """Ask the person before starting. Missing: {}
  Games:   the last N games per account (--max-games 500), a timeframe (--since 6m, or --since 2026-01 --until 2026-06), or all (--all)
  Formats: bullet, blitz, rapid, classical, a mix (--format rapid,blitz), or all (--format all)"""

def step(a, name, *args):
    t = time.time(); print(f"== {name} {' '.join(args)}", flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, name + ".py"), "--out", a.out, *args])
    if r.returncode:
        raise SystemExit(f"{name} stopped with an error. Fix it, then run: coach.py resume --out {a.out}")
    print(f"   {time.time() - t:.0f}s", flush=True)

def fetch(cfg, limit=None, since=None, until=None):
    got = []
    for site, user in parse_accounts(cfg["accounts"]):
        g = F.SITES[site](user, cfg["formats"], limit, since, until); got += g
        print(f"{site} {user}: {len(g)} games", flush=True)
    return got

def pipeline(a, cfg):
    first = not cycle.load_state(a.out)["cycles"]; e = ["--engine", cfg["engine"]] if cfg.get("engine") else []
    step(a, "analyze", "--pgn", P(a, "games.pgn"), "--user", ",".join(cfg["accounts"]), "--category", ",".join(cfg["formats"]),
         *(["--tz", str(cfg["tz"])] if cfg.get("tz") is not None else []), *(["--nodes", str(cfg["nodes"])] if cfg.get("nodes") else []), *e)
    step(a, "player_stats")
    since = None if first else cycle.load_state(a.out)["cycles"][-1]["last"][:10].replace(".", "-")
    step(a, "cycle", "--min-new", str(cfg["min_new"]))
    n = str(cfg.get("per_theme") or 20)
    step(a, "puzzles", "--per-theme", n, *([] if first else ["--keep", "--since", since]), *e)
    step(a, "lessons", *([] if first else ["--keep"]), *e)
    step(a, "review", *e)
    step(a, "build_app", "--regen", *(["--name", cfg["name"]] if cfg.get("name") else []))
    step(a, "practice", *e)
    print("\n" + cycle.report(cycle.load_state(a.out)))
    print(f"\nNext: write the lesson texts and the coach's note in {P(a, 'narrative.json')} (SKILL.md, step 2), then: build_app.py --out {a.out}")

def start(a):
    scope = a.max_games or a.since or a.until or a.all; missing = [] if scope else ["which games"]
    if not a.format: missing.append("which time formats")
    acc = [f"{s}:{u}" for s, u in (("chess.com", a.chesscom), ("lichess", a.lichess)) if u] + ([a.user] if a.user else [])
    if not acc: missing.insert(0, "a chess.com or Lichess username (or --pgn FILE --user NAME)")
    if missing: print(ASK.format(", ".join(missing)), file=sys.stderr); raise SystemExit(2)
    if a.user and not a.pgn: raise SystemExit("--user goes with --pgn. For downloads use --chesscom and/or --lichess.")
    if a.pgn and (a.chesscom or a.lichess): raise SystemExit("Give either --pgn or usernames to download, not both.")
    if cycle.load_state(a.out)["cycles"]: raise SystemExit(f"{a.out} already holds a coach. Use refresh, or another --out for a new one.")
    fm, since, until = F.parse_formats(a.format), F.parse_when(a.since), F.parse_when(a.until, end=True)
    cfg = dict(accounts=acc, formats=fm, max_games=a.max_games, since=a.since, until=a.until, tz=a.tz, name=a.name, min_new=a.min_new,
               nodes=a.nodes, per_theme=a.per_theme, engine=a.engine, source="pgn" if a.pgn else "download")
    games = F.select(F.read_pgn(a.pgn), fm, a.max_games, since, until) if a.pgn else fetch(cfg, a.max_games, since, until)
    if not games: raise SystemExit("No games match. Ask for a longer timeframe or another time format.")
    os.makedirs(a.out, exist_ok=True); F.write_pgn(P(a, "games.pgn"), F.merge([], games)); dump(cfg, P(a, "config.json"))
    print(f"{len(games)} games to analyse", flush=True)
    if not a.fetch_only: pipeline(a, cfg)

def config(a):
    if not os.path.exists(P(a, "config.json")):
        raise SystemExit(f"No coach in {a.out}. Use start, or restore --from DIR if its memory was saved.")
    return load(P(a, "config.json"))

def refresh(a):
    cfg = config(a); old = F.read_pgn(P(a, "games.pgn"))
    if a.pgn: new = F.select(F.read_pgn(a.pgn), cfg["formats"])
    elif cfg["source"] == "pgn": raise SystemExit("This coach was built from a PGN file. Give the new games with --pgn FILE.")
    else:
        # each account from the day of its own latest game; the overlap is dropped when merging
        last = {}
        for g in old:
            h = F.headers(g); names = {h.get("White", "").lower(), h.get("Black", "").lower()}
            for x in cfg["accounts"]:
                if x.split(":")[0] == F.site_of(h) and x.split(":")[1].lower() in names: last[x] = max(last.get(x, ""), F.played(h)[:10])
        new = []
        for x in cfg["accounts"]:
            new += fetch({**cfg, "accounts": [x]}, since=F.parse_when(last[x].replace(".", "-")) if x in last else F.parse_when(cfg["since"]), limit=None if x in last else cfg["max_games"])
    games = F.merge(old, new); n = len(games) - len(old); print(f"{n} new games", flush=True)
    if not n: print("Nothing new since last time, so nothing was changed."); return
    F.write_pgn(P(a, "games.pgn"), games)
    if not a.fetch_only: pipeline(a, cfg)

def status(a):
    cfg = config(a); print(f"Accounts: {', '.join(cfg['accounts'])}\nFormats: {', '.join(cfg['formats'])}\nGames: {len(F.read_pgn(P(a, 'games.pgn')))}")
    if os.path.exists(P(a, "progress.txt")): print("Engine:", open(P(a, "progress.txt")).read().strip())
    print(cycle.report(cycle.load_state(a.out)))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("start", "refresh", "resume", "status", "save", "restore"):
        q = sp.add_parser(c); q.add_argument("--out", default="work")
        if c in ("start", "refresh"):
            q.add_argument("--pgn", help="a PGN file instead of downloading"); q.add_argument("--fetch-only", action="store_true", help="get the games, analyse later with resume")
        if c == "start":
            q.add_argument("--chesscom"); q.add_argument("--lichess"); q.add_argument("--user", help="the player's name in the --pgn file")
            q.add_argument("--max-games", type=int, help="newest N games per account"); q.add_argument("--since"); q.add_argument("--until"); q.add_argument("--all", action="store_true")
            q.add_argument("--format", help="bullet, blitz, rapid, classical (comma-separated) or all")
            q.add_argument("--tz", type=float, help="UTC offset in hours, e.g. 5.5"); q.add_argument("--name"); q.add_argument("--engine")
            q.add_argument("--min-new", type=int, default=cycle.MIN_NEW, help="new games needed before a cycle is judged")
            q.add_argument("--nodes", type=int); q.add_argument("--per-theme", type=int)
        if c == "save": q.add_argument("--to", required=True)
        if c == "restore": q.add_argument("--from", dest="src", required=True)
    a = ap.parse_args()
    if a.cmd == "resume": pipeline(a, config(a))
    elif a.cmd == "save": print(history.save(a.out, a.to))
    elif a.cmd == "restore": print(history.restore(a.src, a.out))
    else: globals()[a.cmd](a)
