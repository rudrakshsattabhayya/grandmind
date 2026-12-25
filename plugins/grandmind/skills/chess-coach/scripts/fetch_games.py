#!/usr/bin/env python3
"""Download a player's games as one PGN file from the chess.com and Lichess public APIs.

One account or both, filtered by time format, number of games and dates:
  python fetch_games.py --chesscom anna --out games.pgn --max-games 500 --format rapid
  python fetch_games.py --chesscom anna --lichess anna_b --out games.pgn --since 6m --format rapid,blitz
  python fetch_games.py --lichess anna_b --out games.pgn --all --format all

--max-games counts per account, newest first. --since/--until take YYYY-MM, YYYY-MM-DD or an age such
as 90d, 12w, 6m, 1y. With --merge, new games are added to the ones already in --out.
The older form (--site chess.com --user anna) still works.

Needs outbound HTTPS to api.chess.com / lichess.org. If that is blocked in your sandbox,
see references/getting-games.md for the browser and manual routes.
"""
import argparse, calendar, datetime, json, os, re, sys, time, urllib.parse, urllib.request, urllib.error
from lib import FORMATS, parse_tc, site_of

UA = {"User-Agent": "grandmind/1.0 (personal game analysis; +https://github.com/arunprabusiva/grandmind)"}

def get(url, accept=None, tries=4):
    hdr = dict(UA)
    if accept:
        hdr["Accept"] = accept
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=300) as r:
                return r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise SystemExit(f"Not found: {url}\nCheck the username.")
            if e.code != 429:
                raise SystemExit(f"{url} answered {e.code}. See references/getting-games.md for other routes.")
            time.sleep(20 * (k + 1))
        except OSError as e:
            if k == tries - 1:
                raise SystemExit(f"Can't reach {url}: {e}\nSee references/getting-games.md for other routes.")
            time.sleep(2 * (k + 1))
    raise SystemExit(f"Gave up on {url} (rate limited). Try again in a few minutes.")

# ---------- options ----------
def parse_formats(s):
    """'rapid,blitz' or 'all' -> list of formats"""
    if s.strip().lower() == "all":
        return list(FORMATS)
    out = [x.strip().lower() for x in s.split(",") if x.strip()]
    if not out or set(out) - set(FORMATS):
        raise SystemExit(f"Unknown time format '{s}'. Choose from {', '.join(FORMATS)} (comma-separated) or all.")
    return out

def parse_when(s, end=False, today=None):
    """'2026-03', '2026-03-15', '90d', '12w', '6m', '1y' -> date. A month means its first day, or its last with end=True."""
    if not s:
        return None
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    m = re.fullmatch(r"(\d+)\s*([dwmy])", s.strip().lower())
    try:
        if m:
            n = int(m[1])
            if m[2] in "dw":
                return today - datetime.timedelta(days=n * (7 if m[2] == "w" else 1))
            k = today.year * 12 + today.month - 1 - n * (12 if m[2] == "y" else 1); y, mo = k // 12, k % 12 + 1
            return datetime.date(y, mo, min(today.day, calendar.monthrange(y, mo)[1]))
        p = [int(x) for x in s.strip().split("-")]
        if len(p) == 2:
            return datetime.date(p[0], p[1], calendar.monthrange(*p)[1] if end else 1)
        return datetime.date(*p)
    except (ValueError, TypeError, OverflowError, calendar.IllegalMonthError):
        raise SystemExit(f"Can't read the date '{s}'. Use YYYY-MM, YYYY-MM-DD or an age such as 90d, 12w, 6m, 1y.")

# ---------- PGN text ----------
def split_pgn(txt):
    return [p.strip() for p in re.split(r"(?m)^(?=\[Event )", txt.replace("\r\n", "\n")) if p.strip().startswith("[Event ")]

def headers(game):
    return dict(re.findall(r'(?m)^\[(\w+) "(.*)"\]\s*$', game))

def game_key(h):
    link = h.get("Link") or h.get("Site", "")
    return link if link.startswith("http") else "|".join(h.get(k, "") for k in ("UTCDate", "Date", "UTCTime", "White", "Black", "Round"))

def played(h):
    return (h.get("UTCDate") or h.get("Date") or "0000.00.00").replace("-", ".") + " " + (h.get("UTCTime") or "00:00:00")

def select(games, formats, max_games=None, since=None, until=None):
    """The newest `max_games` standard, finished games in these formats and dates, oldest first."""
    keep = []
    for g in games:
        h = headers(g)
        if h.get("Variant", "Standard").lower() not in ("standard", "") or h.get("SetUp") == "1" or "FEN" in h or h.get("Result", "*") == "*":
            continue
        if parse_tc(h.get("TimeControl"), site_of(h))[2] not in formats:
            continue
        d = played(h)
        if (since and d[:10] < since.strftime("%Y.%m.%d")) or (until and d[:10] > until.strftime("%Y.%m.%d")):
            continue
        keep.append((d, g))
    keep.sort(key=lambda x: x[0])
    return [g for _, g in (keep[-max_games:] if max_games else keep)]

def merge(old, new):
    seen = {game_key(headers(g)) for g in old}; out = list(old)
    for g in new:
        k = game_key(headers(g))
        if k not in seen:
            seen.add(k); out.append(g)
    return out

def read_pgn(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return split_pgn(f.read())

def write_pgn(path, games):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n\n".join(games) + "\n")
    os.replace(tmp, path)

# ---------- the two sites ----------
def chesscom(user, formats, max_games=None, since=None, until=None):
    q = urllib.parse.quote(user.lower())
    months = json.loads(get(f"https://api.chess.com/pub/player/{q}/games/archives"))["archives"]
    out = []
    for u in reversed(months):                  # newest month first, so we can stop early
        ym = u[-7:].replace("/", "-")
        if until and ym > until.strftime("%Y-%m"): continue
        if since and ym < since.strftime("%Y-%m"): break
        got = select(split_pgn(get(u + "/pgn")), formats, None, since, until)
        out = got + out
        print(f"chess.com {ym}: {len(got)} games", file=sys.stderr, flush=True)
        if max_games and len(out) >= max_games: break
    return select(out, formats, max_games)

def lichess(user, formats, max_games=None, since=None, until=None):
    q = dict(clocks="true", opening="true", evals="false", moves="true", tags="true", perfType=",".join(formats))
    ms = lambda d: int(datetime.datetime(d.year, d.month, d.day, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    if max_games: q["max"] = max_games
    if since: q["since"] = ms(since)
    if until: q["until"] = ms(until + datetime.timedelta(days=1)) - 1
    txt = get(f"https://lichess.org/api/games/user/{urllib.parse.quote(user)}?{urllib.parse.urlencode(q)}", accept="application/x-chess-pgn")
    return select(split_pgn(txt), formats, max_games, since, until)

SITES = {"chess.com": chesscom, "lichess": lichess}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chesscom", help="chess.com username"); ap.add_argument("--lichess", help="Lichess username")
    ap.add_argument("--site", choices=list(SITES)); ap.add_argument("--user")
    ap.add_argument("--out", default="games.pgn")
    ap.add_argument("--format", default="all", help="bullet, blitz, rapid, classical (comma-separated) or all")
    ap.add_argument("--max-games", "--max", type=int, help="newest N games per account")
    ap.add_argument("--since"); ap.add_argument("--until")
    ap.add_argument("--all", action="store_true", help="every game (the default when no limit is given)")
    ap.add_argument("--merge", action="store_true", help="add to the games already in --out")
    a = ap.parse_args()
    who = [(s, u) for s, u in (("chess.com", a.chesscom), ("lichess", a.lichess), (a.site, a.user)) if s and u]
    if not who:
        ap.error("give --chesscom NAME and/or --lichess NAME")
    fm = parse_formats(a.format); since, until = parse_when(a.since), parse_when(a.until, end=True)
    games = read_pgn(a.out) if a.merge else []
    for site, user in who:
        got = SITES[site](user, fm, a.max_games, since, until)
        print(f"{site} {user}: {len(got)} games", flush=True)
        games = merge(games, got)
    if not games:
        raise SystemExit("No games match. Try a longer timeframe or another time format.")
    write_pgn(a.out, games)
    print(f"Saved {len(games)} games to {a.out}")
