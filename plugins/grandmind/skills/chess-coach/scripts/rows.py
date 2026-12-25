"""Turn engine evals into one record per move the player made (shared by the later steps)."""
import statistics as st
import chess
from lib import wp, acc, phase, BLUNDER, MISTAKE
from motifs import motifs_of_move

MATES = {"backrank", "smothered", "mate"}

def allowed_tags(r, g, ev):
    """Tactics in the opponent's best reply to this move."""
    if not r["reply"]: return set()
    b = chess.Board(r["fen"]); b.push(chess.Move.from_uci(r["mv"])); m = chess.Move.from_uci(r["reply"])
    t = motifs_of_move(b, m) if m in b.legal_moves else set()
    if ev[r["ply"] + 1] * (1 if g["white"] else -1) <= -9000 and not t & MATES: t.add("mate")
    return t

def lost_mate(r, g, ev):
    sgn = 1 if g["white"] else -1
    return ev[r["ply"]] * sgn >= 9990 and ev[r["ply"] + 1] * sgn < 9000

def is_chance(r, g, ev):
    """The opponent just blundered, or a short forced mate has just appeared (or was just let go)."""
    sgn = 1 if g["white"] else -1; ply = r["ply"]
    return (r["before"] - r["prev"] >= 20 and r["before"] >= 60) or lost_mate(r, g, ev) or \
        (ev[ply] * sgn >= 9990 and (ply < 2 or ev[ply - 2] * sgn < 9990))

def chance_tags(r, g, ev):
    """Tactics in the player's best move."""
    if not r["best"]: return set()
    b = chess.Board(r["fen"]); m = chess.Move.from_uci(r["best"])
    t = motifs_of_move(b, m) if m in b.legal_moves else set()
    if ev[r["ply"]] * (1 if g["white"] else -1) >= 9990 and not t & MATES: t.add("mate")
    return t

def build_rows(meta, E):
    G = meta["games"]; rows = []; gstats = {}
    for i, g in enumerate(G):
        if i not in E or not g.get("analyse", True):
            continue
        d = E[i]; mw = g["white"]; ev = d["ev"]; b = chess.Board()
        gs = dict(accs=[], bl=0, mi=0, maxwp=50.0, minwp=50.0, first_bl=None)
        for ply, mv in enumerate(g["moves"]):
            mine = (b.turn == chess.WHITE) == mw
            if mine:
                before = wp(ev[ply]) if mw else 100 - wp(ev[ply])
                after = wp(ev[ply + 1]) if mw else 100 - wp(ev[ply + 1])
                prev = ((wp(ev[ply - 1]) if mw else 100 - wp(ev[ply - 1])) if ply > 0 else 50.0)
                drop = max(0.0, before - after)
                clk = g["clk"][ply] if ply < len(g["clk"]) else None
                pclk = g["clk"][ply - 2] if ply >= 2 and ply - 2 < len(g["clk"]) else None
                rows.append(dict(gi=i, ply=ply, ph=phase(b, ply), drop=drop, before=before, after=after, prev=prev,
                                 clk=clk, think=(pclk - clk) if (clk is not None and pclk is not None) else None,
                                 best=d["best"][ply], mv=mv, fen=b.fen(),
                                 reply=d["best"][ply + 1] if ply + 1 < len(d["best"]) else None))
                gs["accs"].append(acc(drop))
                if drop >= BLUNDER:
                    gs["bl"] += 1
                    if gs["first_bl"] is None:
                        gs["first_bl"] = ply
                elif drop >= MISTAKE:
                    gs["mi"] += 1
                gs["maxwp"] = max(gs["maxwp"], after); gs["minwp"] = min(gs["minwp"], after)
            b.push(chess.Move.from_uci(mv))
        gs["acc"] = round(st.mean(gs["accs"]), 1) if gs["accs"] else None
        del gs["accs"]
        gstats[i] = gs
    return rows, gstats
