#!/usr/bin/env python3
"""Pick the most instructive moments for "Lessons from your games" -> work/lessons.json

First one lesson for each focus skill of the open cycle (cycles.json), then one example for each tactic the player most often walks into, and for each they most often
miss, taken from recent games in positions that were still playable. Every lesson carries
engine facts (the move played, the refutation line, the better move and its line, evals) and a
plain default text. Claude then rewrites each lesson's text in narrative.json, using only these
facts (see SKILL.md, step 5).

With --keep, lessons from earlier cycles stay and only the new cycle's are added.

Usage: python lessons.py --out work [--allowed 3] [--missed 2] [--depth 16] [--keep]
"""
import argparse, collections, os, sys
import chess, chess.engine
from lib import *
from rows import build_rows
from motifs import LABEL, SINGULAR
from rows import allowed_tags, chance_tags
from skills import SKILLS, FAMILY, row_skills

LABEL = {**LABEL, "mate": "Checkmates", "free": "Loose pieces"}

def main(a):
    meta = load(os.path.join(a.out, "meta.json")); E = load_evals(a.out, meta); G = meta["games"]
    S = load(os.path.join(a.out, "stats.json"))
    rows, _ = build_rows(meta, E)
    eng = chess.engine.SimpleEngine.popen_uci(find_engine(a.engine)); eng.configure({"Threads": max(1, os.cpu_count() or 1), "Hash": 128})
    cnts = {}
    for kind in ("allowed", "missed"):
        c = cnts[kind] = collections.Counter()
        for k, v in S["blindspots"][kind].items():
            if k in FAMILY: c[FAMILY[k]] += v
    allowed = [k for k, _ in cnts["allowed"].most_common(a.allowed)]; missed = [k for k, _ in cnts["missed"].most_common(a.missed)]
    cpath = os.path.join(a.out, "cycles.json"); cyc = load(cpath)["cycles"][-1] if os.path.exists(cpath) else dict(n=1, focus=[])
    recent = sorted(rows, key=lambda r: gdt(G[r["gi"]]), reverse=True)
    path = os.path.join(a.out, "lessons.json"); lessons = load(path) if a.keep and os.path.exists(path) else []
    used = {l["id"].rsplit("-", 2)[1] for l in lessons}; done = {(l.get("cycle"), l.get("slot")) for l in lessons}

    def facts(r, kind, motif, slot, skill=None):
        g = G[r["gi"]]; b = chess.Board(r["fen"]); me = b.turn
        best = eng.analyse(b, chess.engine.Limit(depth=a.depth))
        bpv = best.get("pv", []); bcp = score_cp(best["score"].relative)
        pm = chess.Move.from_uci(r["mv"]); b2 = b.copy(); b2.push(pm)
        ref = eng.analyse(b2, chess.engine.Limit(depth=a.depth)); rpv = ref.get("pv", []); rcp = -score_cp(ref["score"].relative)
        if not bpv or not rpv: return None
        o_ref = line_outcome(b2, rpv, me, 8); o_best = line_outcome(b, bpv, me, 10)
        res = "you get mated" if o_ref["matedme"] or rcp <= -9000 else (f"you {loss_words(o_ref['gain'])}" if loss_words(o_ref["gain"]) else "your position falls apart")
        gain = "it forces mate" if o_best["mate"] else (f"it {gain_words(o_best['gain'])}" if gain_words(o_best["gain"]) else "it keeps you on top" if bcp >= 100 else "it keeps you in the game")
        cnt = cnts[kind][motif]
        lid = f"{slot}-{short_id(g)}-{r['ply']}"      # tied to the position, so text written for it can never land on another one
        played_san = b.san(pm); best_san = b.san(bpv[0])
        if kind == "allowed":
            title = f"{LABEL[motif]}: walked into {cnt} times"
            text = (f"You played {played_san}, which allowed {SINGULAR[motif]}. After {san_line(b2, rpv, 4)}, {res}. "
                    f"{best_san} was the move ({fmt_cp(bcp)}).")
        else:
            title = f"{LABEL[motif]}: missed {cnt} times"
            text = (f"Your opponent's last move left {SINGULAR[motif]} on the board. {san_line(b, bpv, 4)}: {gain}. "
                    f"In the game you played {played_san} ({fmt_cp(rcp)}).")
        if skill and SKILLS[skill]["group"] == "broad": title = f"{SKILLS[skill]['name']}: {SINGULAR[motif]}"
        return dict(id=lid, slot=slot, skill=skill, cycle=cyc["n"], kind=kind, motif=motif, label=LABEL[motif], count=cnt, title=title, text=text,
                    fen=r["fen"], me="w" if me else "b", last=g["moves"][r["ply"] - 1] if r["ply"] else None,
                    played=r["mv"], played_san=played_san, best=bpv[0].uci(), best_san=best_san, best_line=san_line(b, bpv, 6),
                    eval_best=fmt_cp(bcp), eval_played=fmt_cp(rcp), fen_after=b2.fen(), reply=rpv[0].uci(),
                    reply_line=san_line(b2, rpv, 6), outcome=res, gain=gain,
                    g=dict(opp=g["opp"], date=fmtdate(g["date"]), no=b.fullmove_number, link=g["link"]))

    def candidates(kind, motif, skill):
        """(row, motif) pairs, newest game first: clean examples in positions that were still playable."""
        for r in recent:
            if short_id(G[r["gi"]]) in used or r["drop"] < 15: continue
            g, ev = G[r["gi"]], E[r["gi"]]["ev"]
            if skill and skill not in row_skills(r, g, ev): continue
            if kind == "allowed":
                lo, hi = (85, 100) if skill == "convert" else (35, 85)
                if not (r["drop"] >= 25 and lo <= r["before"] <= hi and r["reply"]): continue
                tags = allowed_tags(r, g, ev)
            else:
                if not (r["before"] - r["prev"] >= 20 and r["before"] >= 70 and r["best"]): continue
                tags = chance_tags(r, g, ev)
            fam = {FAMILY[t] for t in tags if t in FAMILY}
            # the motif is present, and (unless it IS the lesson) no plain loose-piece grab muddies it
            if motif and (motif not in fam or (motif != "free" and "free" in fam)): continue
            if not fam: continue
            yield r, motif or sorted(fam, key=lambda m: (m == "free", -cnts[kind][m]))[0]

    slots = []      # (slot, kind, motif, skill)
    for s in cyc["focus"]:
        k = SKILLS[s]
        if k["group"] == "tactic": slots.append((s, k["kind"], k["motif"], s))
        elif s != "clock": slots.append((s, "missed" if s == "punish" else "allowed", None, s))
    for kind, motifs, pre in (("allowed", allowed, "avoid-"), ("missed", missed, "find-")):
        slots += [(pre + m, kind, m, None) for m in motifs if pre + m not in cyc["focus"]]
    for slot, kind, motif, skill in slots:
        if (cyc["n"], slot) in done or (a.keep and not skill and any(l.get("slot") == slot for l in lessons)): continue
        for r, m in candidates(kind, motif, skill):
            f = facts(r, kind, m, slot, skill)
            if f:
                lessons.append(f); used.add(short_id(G[r["gi"]])); print(f"lesson: {f['title']} ({f['g']['date']})", file=sys.stderr, flush=True); break
    eng.quit()
    dump(lessons, path)
    print(f"{len(lessons)} lessons saved to lessons.json")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="work"); ap.add_argument("--allowed", type=int, default=3)
    ap.add_argument("--missed", type=int, default=2); ap.add_argument("--depth", type=int, default=16); ap.add_argument("--engine")
    ap.add_argument("--keep", action="store_true", help="keep the lessons of earlier cycles")
    main(ap.parse_args())
