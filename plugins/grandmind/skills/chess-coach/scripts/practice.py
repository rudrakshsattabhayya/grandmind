#!/usr/bin/env python3
"""Lessons and puzzles for practising on a real board (the GrandMind browser extension) -> work/practice.json

Adds what the coach page doesn't need: for every legal move, the best reply and what it costs, so the
extension can show why a move fails. Also a small PGN per position with comments and coloured arrows,
which Lichess can display itself. Positions already done are reused, so a rerun after editing the
lesson texts takes seconds and needs no engine.

Usage: python practice.py --out work [--depth 12] [--engine PATH]
"""
import argparse, os, sys
import chess, chess.engine, chess.pgn
from lib import account, load, dump, find_engine, line_outcome, san_line, wp
from puzzles import all_moves
from skills import SKILLS, rate
from cycle import load_state, GOAL

def explore(eng, fen, depth):
    """{uci: [san, cp, best reply, reply line, material change over that line]} for every legal move"""
    b = chess.Board(fen); me = b.turn; out = {}
    for u, (cp, pv) in all_moves(eng, b, depth).items():
        san = b.san(pv[0]); b2 = b.copy(); b2.push(pv[0]); rest = pv[1:]
        if not rest and not b2.is_game_over(): rest = eng.analyse(b2, chess.engine.Limit(depth=max(1, depth - 2))).get("pv", [])
        out[u] = [san, cp, rest[0].uci() if rest else None, san_line(b2, rest, 3), line_outcome(b2, rest, me, 8)["gain"] if rest else 0]
    return out

def add_line(node, moves, colour, comment):
    """Add moves below node; the first carries the comment, and each move gets an arrow: G(reen) or R(ed)
    for the player, Y(ellow) for the opponent. Lichess draws these [%cal] marks itself."""
    for k, u in enumerate(moves):
        m = chess.Move.from_uci(u)
        if m not in node.board().legal_moves: break
        node = node.add_variation(m)
        note = f"[%cal {colour if k % 2 == 0 else 'Y'}{u[:4]}]" + (" " + comment if k == 0 and comment else "")
        if hasattr(node, "comments"): node.comments = [note]        # python-chess renamed this
        else: node.comment = note

def tree(fen, good, good_note, bad, bad_note, title):
    g = chess.pgn.Game(); g.setup(chess.Board(fen)); g.headers["Event"] = title; g.headers["Result"] = "*"
    for k in ("Site", "Date", "Round", "White", "Black"): g.headers.pop(k, None)
    add_line(g, good, "G", good_note)
    if bad and bad[0] != (good or [None])[0]: add_line(g, bad, "R", bad_note)
    return str(g)

def cp_of(text):
    """'-4.2', 'mate in 3', 'you get mated in 2' -> centipawns, as in lib.fmt_cp"""
    try: return round(float(text) * 100)
    except ValueError: n = int(text.split()[-1]) if text[-1:].isdigit() else 0; return 10000 - n if text.startswith("mate in") else n - 10000

def line_ucis(fen, first, line):
    """The moves of a san_line that follows `first` (or starts at fen when first is None), as uci."""
    b = chess.Board(fen); out = []
    if first: b.push_uci(first); out.append(first)
    for t in line.replace("...", ". ").split():
        if t.rstrip(".").isdigit(): continue
        try: out.append(b.push_san(t).uci())
        except ValueError: break
    return out

def main(out, depth=12, engine=None):
    P, L = [load(os.path.join(out, n)) if os.path.exists(os.path.join(out, n)) else [] for n in ("puzzles.json", "lessons.json")]
    N = load(os.path.join(out, "narrative.json")) if os.path.exists(os.path.join(out, "narrative.json")) else {}
    S = load(os.path.join(out, "stats.json")); C = load_state(out); texts = N.get("lessons") or {}
    path = os.path.join(out, "practice.json"); old = {x["fen"]: x["moves"] for x in load(path)["items"]} if os.path.exists(path) else {}
    todo = [f for f in dict.fromkeys(x["fen"] for x in L + P) if f not in old]
    if todo:
        with chess.engine.SimpleEngine.popen_uci(find_engine(engine)) as eng:
            eng.configure({"Threads": max(1, os.cpu_count() or 1), "Hash": 128})
            for k, f in enumerate(todo):
                old[f] = explore(eng, f, depth)
                if k % 25 == 24: print(f"{k + 1}/{len(todo)} positions", file=sys.stderr, flush=True)
    items = []
    for l in L:
        mv = {u: list(v) for u, v in old[l["fen"]].items()}; x = texts.get(l["id"], {}); text = x.get("text", l["text"])
        for u, e in ((l["best"], l["eval_best"]), (l["played"], l["eval_played"])): mv[u][1] = cp_of(e)     # the deeper search the lesson text quotes
        top = max(wp(v[1]) for v in mv.values()); best = l["best"]
        ok = [u for u, v in mv.items() if wp(v[1]) >= top - 6 and u != l["played"]]
        if best not in ok: ok.append(best)
        items.append(dict(id=l["id"], kind="lesson", fen=l["fen"], me=l["me"], last=l["last"], moves=mv, ok=ok, sol=best, played=l["played"], title=x.get("title", l["title"]),
                          text=text, label=l["label"], sk=[l["skill"]] if l.get("skill") else [], cycle=l.get("cycle", 1), g=l["g"],
                          pgn=tree(l["fen"], line_ucis(l["fen"], None, l["best_line"]), f"The better move ({l['eval_best']}).",
                                   line_ucis(l["fen"], l["played"], l["reply_line"]), f"Your move in the game ({l['eval_played']}).", x.get("title", l["title"]))))
    for p in P:
        mv = {u: list(v) for u, v in old[p["fen"]].items()}
        for u, (san, cp) in p["legal"].items():         # judge by the same scores as the coach page
            if u in mv: mv[u][1] = cp
        sol = p["sol"][0]; mine = next((u for u, v in mv.items() if f"you played {v[0]} instead" in p["g"]["played"] or f"you played {v[0]}," in p["g"]["played"]), None)
        items.append(dict(id=p["id"], kind="puzzle", fen=p["fen"], me=p["me"], last=p["last"], moves=mv, ok=p["ok"], sol=sol, played=mine, th=p["th"], tag=p["tag"], sk=p.get("sk", []),
                          task=p["task"], why=p["why"], hint=p["hint"], g={k: v for k, v in p["g"].items() if k != "gi"},
                          pgn=tree(p["fen"], line_ucis(p["fen"], None, p["line"]), p["why"], line_ucis(p["fen"], mine, mv[mine][3]) if mine else [], "Your move in the game.", "Practice position")))
    cur = C["cycles"][-1] if C["cycles"] else None; focus = []
    for s in cur["focus"] if cur else []:
        r = rate(cur["baseline"][s]); k = SKILLS[s]
        focus.append(dict(id=s, name=k["name"], now=round(r * k["per"], 1), goal=round(r * k["per"] * GOAL, 1), unit=k["unit"].lstrip("% "), habit=k["habit"]))
    cfg = load(os.path.join(out, "config.json")) if os.path.exists(os.path.join(out, "config.json")) else {}
    G = load(os.path.join(out, "meta.json"))["games"] if os.path.exists(os.path.join(out, "meta.json")) else []
    through = {}            # the newest game analysed for each account: the extension looks for games after these
    for g in G: through[account(g)] = max(through.get(account(g), ""), f"{g['date']} {g['time']}")
    if not G and os.path.exists(path): through = load(path).get("through", {})      # restored from history: meta.json isn't kept
    dump(dict(accounts=[x for x in cfg.get("accounts", []) if ":" in x], formats=cfg.get("formats", []), through=through, version=1, player=S["user"], title=N.get("title", ""), note=(N.get("note") or {}).get("text", ""), updated=S["last"], cycle=cur and cur["n"], focus=focus, items=items), path)
    return items

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="work"); ap.add_argument("--depth", type=int, default=12); ap.add_argument("--engine")
    a = ap.parse_args(); print(len(main(a.out, a.depth, a.engine)), "positions ready for practice on a real board")
