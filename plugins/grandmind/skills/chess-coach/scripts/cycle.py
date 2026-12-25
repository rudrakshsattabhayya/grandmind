#!/usr/bin/env python3
"""The coaching cycle: pick what to work on, then check it against the games played since -> work/cycles.json

  cycle.py --out work             measure; judge the open cycle if enough new games were played, then open the next
  cycle.py --out work --show      print the current state without changing anything

A cycle records a baseline and up to three focus skills. After at least --min-new new games, each
focus skill is compared with its baseline: improved, worse, or too close to call. A skill that keeps
improving counts as learned. Learned skills are still watched, and come back if they slip.
Safe to rerun: without enough new games nothing is judged and the focus stays the same.
"""
import argparse, datetime, os
from lib import load, dump, load_evals, account, fmtdate
from rows import build_rows
from skills import SKILLS, measure, total, rate, compare

BASE_GAMES = 400        # the baseline is the most recent games, not years ago
MIN_FAILS, MIN_CHANCES = 5, 20
GOAL = 0.8              # aim for 20% fewer
SURE = 0.9              # how sure to be of the direction before calling it
MIN_NEW = 50            # fewer new games than this and luck decides the verdict

def stamp(g): return f"{g['date']} {g['time']}"

def load_state(out):
    p = os.path.join(out, "cycles.json")
    return load(p) if os.path.exists(p) else dict(version=1, cycles=[], skills={})

def pick_focus(tot, cost, state, last=None):
    """Two tactics and one broader skill: first what slipped, then what is improving but not proven, then what costs most."""
    known = state["skills"]
    def key(s):
        st = known.get(s, {}); repeats = st.get("repeats", 0)
        c = cost[s] * (0.5 ** max(0, repeats - 1))          # two cycles without progress: give another skill a turn
        return ({"slipped": 0, "improving": 1}.get(st.get("state"), 2), -c)
    ok = [s for s in SKILLS if known.get(s, {}).get("state") != "learned"
          and sum(v[0] for v in tot[s].values()) >= MIN_FAILS and sum(v[1] for v in tot[s].values()) >= MIN_CHANCES]
    ok.sort(key=key)
    return [s for s in ok if SKILLS[s]["group"] == "tactic"][:2] + [s for s in ok if SKILLS[s]["group"] == "broad"][:1]

def verdict(c):
    if c is None: return "unclear"
    change = (c["got"] - c["expected"]) / c["expected"] if c["expected"] else (1 if c["got"] else 0)
    if c["better"] >= SURE and change <= -0.1: return "improved"
    if c["better"] <= 1 - SURE and change >= 0.1: return "worse"
    return "unclear"

def judge(cyc, tot_new, state, n_new):
    """Close a cycle: a result for each focus skill, and a check that earlier gains are holding."""
    known = state["skills"]; res = {}
    for s in cyc["focus"]:
        c = compare(cyc["baseline"][s], tot_new[s]); v = verdict(c); st = known.setdefault(s, dict(state="learning", streak=0, repeats=0))
        res[s] = dict(verdict=v, before=c and round(c["expected"], 4), after=c and round(c["got"], 4), chances=c["n"] if c else 0, sure=c and round(max(c["better"], 1 - c["better"]), 3))
        if v == "improved":
            st["streak"] += 1; st["repeats"] = 0
            big = c["better"] >= 0.975 and c["got"] <= 0.7 * c["expected"]
            st["state"] = "learned" if st["streak"] >= 2 or big else "improving"
            st["ref"] = tot_new[s]                       # the level to hold from now on
        else:
            st["repeats"] += 1
            if v == "worse": st.update(state="learning", streak=0)
        st["cycle"] = cyc["n"]
    slipped = []
    for s, st in known.items():
        if s in cyc["focus"] or st["state"] not in ("learned", "improving") or "ref" not in st: continue
        c = compare(st["ref"], tot_new[s])
        if c and c["better"] <= 0.1 and c["got"] >= 1.15 * c["expected"]:
            st.update(state="slipped", streak=0, repeats=0, cycle=cyc["n"]); slipped.append(s)
    cyc["result"] = dict(games=n_new, focus=res, slipped=slipped)
    return cyc["result"]

def advance(state, G, M, today, min_new=MIN_NEW):
    """Move the state forward given all analysed games. Returns what happened: opened / waiting / judged."""
    games = sorted(M, key=lambda i: stamp(G[i])); cycles = state["cycles"]; what = "opened"
    if cycles:
        cur = cycles[-1]; cut = cur["through"]
        new = [i for i in games if stamp(G[i]) > cut.get(account(G[i]), cur["last"])]
        cur["new_games"] = len(new); cur["min_new"] = min_new
        tot_new, _ = total(M, new, G)
        cur["so_far"] = {s: rate(tot_new[s]) for s in cur["focus"]}
        if len(new) < min_new: return "waiting"
        judge(cur, tot_new, state, len(new)); cur["closed"] = today; what = "judged"
    recent = games[-BASE_GAMES:]; tot, cost = total(M, recent, G); through = {}
    for i in games: through[account(G[i])] = stamp(G[i])
    focus = pick_focus(tot, cost, state)
    for s in focus: state["skills"].setdefault(s, dict(state="learning", streak=0, repeats=0))
    cycles.append(dict(n=len(cycles) + 1, opened=today, through=through, last=stamp(G[games[-1]]), games=len(games), base_games=len(recent),
                       focus=focus, baseline=tot, cost={s: round(c, 4) for s, c in cost.items()}, new_games=0, min_new=min_new, so_far={}, result=None))
    return what

def shown(s, r):
    """A rate in the skill's own unit, for text: 12.3"""
    return None if r is None else round(r * SKILLS[s]["per"], 1)

def report(state):
    if not state["cycles"]: return "No cycle yet."
    cur = state["cycles"][-1]; L = []
    if len(state["cycles"]) > 1:
        prev = state["cycles"][-2]; r = prev["result"]; L.append(f"Cycle {prev['n']} judged on {r['games']} new games:")
        for s, x in r["focus"].items():
            L.append(f"  {x['verdict']:9s} {SKILLS[s]['name']}: {shown(s, x['before'])} -> {shown(s, x['after'])} ({SKILLS[s]['unit']}; {x['chances']} chances, {100 * (x['sure'] or 0.5):.0f}% sure of the direction)")
        for s in r["slipped"]: L.append(f"  slipped   {SKILLS[s]['name']}")
    L.append(f"Cycle {cur['n']} (open since {cur['opened']}), baseline {cur['base_games']} games, {cur['new_games']} new games so far, judged at {cur['min_new']}:")
    for s in cur["focus"]:
        b = rate(cur["baseline"][s]); L.append(f"  focus     {SKILLS[s]['name']}: {shown(s, b)} {SKILLS[s]['unit']}; goal {shown(s, b * GOAL)}; costs {100 * cur['cost'][s]:.0f} points per 100 games")
    done = [SKILLS[s]["name"] for s, x in state["skills"].items() if x["state"] == "learned"]
    if done: L.append("Learned, still watched: " + "; ".join(done))
    return "\n".join(L)

def main(out, min_new=MIN_NEW, today=None):
    meta = load(os.path.join(out, "meta.json")); E = load_evals(out, meta); rows, GS = build_rows(meta, E)
    if not GS: raise SystemExit("No analysed games yet: run analyze.py first.")
    state = load_state(out)
    what = advance(state, meta["games"], measure(meta, E, rows, GS), today or datetime.date.today().isoformat(), min_new)
    dump(state, os.path.join(out, "cycles.json"))
    return what, state

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="work"); ap.add_argument("--min-new", type=int, default=MIN_NEW, help="new games needed to judge a cycle")
    ap.add_argument("--today", help="YYYY-MM-DD, for tests"); ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    if a.show: print(report(load_state(a.out)))
    else:
        what, state = main(a.out, a.min_new, a.today); print(f"[{what}]\n{report(state)}")
