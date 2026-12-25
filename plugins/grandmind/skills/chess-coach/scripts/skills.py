"""The skills a coaching cycle can work on, and how each is measured from a set of games.

Every skill is a count of failures over a count of chances to fail, so two sets of games can be
compared fairly however many games are in them. Counts are kept per time format, because people
blunder more in blitz: see compare(), which never mistakes a change of format for a change of skill.
"""
import math
from rows import allowed_tags, is_chance, chance_tags

FAMILY = {"free": "free", "fork": "fork", "pin": "pin", "skewer": "skewer", "discovered": "discovered",
          "double_check": "discovered", "mate": "mate", "backrank": "mate", "smothered": "mate"}

# id: name, unit shown to the player, the habit that fixes it. `per` scales the rate for display.
_T = {"free": ("loose pieces", "Before you let go of a piece, ask: is everything I own defended, and what did my move stop defending?"),
      "fork": ("forks", "Look for one enemy move that hits two of your pieces, especially knight checks and queen checks."),
      "pin": ("pins", "Look along the lines to your king and queen before you put a piece on them."),
      "skewer": ("skewers", "Don't line up your king or queen with another piece on an open line."),
      "discovered": ("discovered attacks", "When an enemy piece blocks its own bishop, rook or queen, ask what happens when it moves away with a threat."),
      "mate": ("checkmates", "Count the safe squares around your king, and give it an escape square before you attack.")}
_F = {"free": "After each enemy move, ask what it stopped defending. Take what is loose.",
      "fork": "Look for two undefended or valuable pieces a knight, queen or pawn could hit at once.",
      "pin": "Look for enemy pieces standing in front of their king, then aim a bishop, rook or queen at them.",
      "skewer": "Look for a king or queen with another piece behind it on the same line.",
      "discovered": "When your bishop, rook or queen is blocked by your own piece, look for a move of that piece that makes a threat.",
      "mate": "When their king is short of squares, look at every check before anything else."}

SKILLS = {}
for _k, (_n, _h) in _T.items():
    SKILLS["avoid-" + _k] = dict(name=f"Stop walking into {_n}", short=_n, group="tactic", kind="allowed", motif=_k, per=100,
                                 unit=f"of every 100 games had a blunder that ran into {_n}", habit=_h)
    if _k == "free": SKILLS["avoid-free"].update(name="Stop leaving pieces loose", unit="of every 100 games had a blunder that left a piece to be taken")
    SKILLS["find-" + _k] = dict(name=f"Spot {_n} for you", short=f"missed {_n}", group="tactic", kind="missed", motif=_k, per=100,
                                unit=f"% of the chances for {_n} were missed", habit=_F[_k])
for _k, _n, _w, _h in [
        ("open", "Safer openings", "first 10 moves", "Develop, castle, and check every capture before you make it."),
        ("mid", "Calmer middlegames", "level middlegames", "When the position is level, spend your time here: checks, captures, threats, for both sides."),
        ("end", "Cleaner endgames", "level endgames", "Bring your king in, and before every pawn move count what happens if they push theirs.")]:
    SKILLS["phase-" + _k] = dict(name=_n, short=_n.lower(), group="broad", kind="phase", phase=_k, per=100,
                                 unit=f"blunders per 100 moves in {_w}", habit=_h)
SKILLS["punish"] = dict(name="Punish their mistakes", short="punishing mistakes", group="broad", kind="punish", per=100,
                        unit="% of your opponents' blunders went unpunished", habit="A surprising move is often a mistake. Look at captures and checks before your own plan.")
SKILLS["convert"] = dict(name="Win won games", short="winning won games", group="broad", kind="convert", per=100,
                         unit="% of clearly winning games were not won", habit="When you are well ahead, trade pieces, defend everything and keep it simple.")
SKILLS["clock"] = dict(name="Keep time for the end", short="the clock", group="broad", kind="clock", per=100,
                       unit="of every 100 games were lost on time", habit="Play the moves you know quickly, so there is time left when it gets sharp.")

def row_skills(r, g, ev):
    """Skills this move failed at."""
    out = set()
    fam = lambda tags: {FAMILY[t] for t in tags if t in FAMILY}
    if r["drop"] >= 20:
        out |= {"avoid-" + t for t in fam(allowed_tags(r, g, ev))}
        if 20 <= r["before"] <= 80: out.add("phase-" + r["ph"])
    if is_chance(r, g, ev) and r["drop"] >= 15:
        out |= {"find-" + t for t in fam(chance_tags(r, g, ev))}
        if r["before"] - r["prev"] >= 20: out.add("punish")
    if r["before"] >= 85 and r["drop"] >= 15: out.add("convert")
    return out

def measure(meta, E, rows, GS):
    """Per game: {gi: {skill: [failures, chances, winning chances lost (in games)]}}. Also sets r['sk'] on each row."""
    G = meta["games"]; M = {}
    for gi, gs in GS.items():
        g = G[gi]; m = M[gi] = {s: [0, 0, 0.0] for s in SKILLS}
        for k in FAMILY.values(): m["avoid-" + k][1] = 1
        m["clock"][1] = 1
        if g["result"] == "L" and g["end"] == "time":
            m["clock"][0] = 1
        if gs["maxwp"] >= 90:
            m["convert"][1] = 1; m["convert"][0] = int(g["result"] != "W")
            if g["result"] != "W": m["convert"][2] = 1.0 if g["result"] == "L" else 0.5
    for r in rows:
        g = G[r["gi"]]; ev = E[r["gi"]]["ev"]; m = M[r["gi"]]; r["sk"] = sk = row_skills(r, g, ev); loss = r["drop"] / 100
        if g["result"] == "L" and g["end"] == "time": m["clock"][2] = r["after"] / 100       # what was thrown away when the flag fell
        if 20 <= r["before"] <= 80: m["phase-" + r["ph"]][1] += 1
        if is_chance(r, g, ev):
            if r["before"] - r["prev"] >= 20: m["punish"][1] += 1
            for t in {FAMILY[t] for t in chance_tags(r, g, ev) if t in FAMILY}: m["find-" + t][1] += 1
        for s in sk:
            if s == "convert": continue
            if s.startswith("avoid-"): m[s][0] = 1
            else: m[s][0] += 1
            m[s][2] += loss
    return M

def total(M, games, G):
    """{skill: {format: [failures, chances]}, ...} and the cost per game of each skill, over a set of games."""
    out = {s: {} for s in SKILLS}; cost = {s: 0.0 for s in SKILLS}
    for gi in games:
        for s, (k, n, c) in M[gi].items():
            cost[s] += c
            if n:
                t = out[s].setdefault(G[gi]["cat"], [0, 0]); t[0] += k; t[1] += n
    return out, {s: c / max(1, len(games)) for s, c in cost.items()}

def rate(t):
    """Overall failure rate of one skill's {format: [failures, chances]}, or None."""
    n = sum(v[1] for v in t.values())
    return sum(v[0] for v in t.values()) / n if n else None

def compare(old, new):
    """Is the failure rate lower in `new` than in `old`, format by format?
    Returns dict(expected, got, n, better): `expected` is the old rate reweighted to the new mix of
    formats, `better` the probability that the true rate went down (0..1). None without enough data."""
    n = sum(v[1] for v in new.values()); ok, on = sum(v[0] for v in old.values()), sum(v[1] for v in old.values())
    if not n or not on: return None
    exp = var = 0.0
    for f, (_, nn) in new.items():
        k0, n0 = old.get(f, (0, 0))
        if n0 < 10: k0, n0 = ok, on                 # too little of this format before: use the overall rate
        p = (k0 + 0.5) / (n0 + 1); w = nn / n
        exp += w * (k0 / n0); var += w * w * p * (1 - p) / n0
    k = sum(v[0] for v in new.values()); q = (k + 0.5) / (n + 1); var += q * (1 - q) / n
    z = (exp - k / n) / math.sqrt(var)
    return dict(expected=exp, got=k / n, n=n, better=0.5 * (1 + math.erf(z / math.sqrt(2))))
