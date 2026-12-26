"""The coach's memory as a folder of tagged files, so a fresh session can pick up where the last one stopped.

  DIR/index.json             every file with its tags: look here first
  DIR/index.html             the coach page itself: with GitHub Pages on, this is the player's own website
  DIR/README.md              the same index for people
  DIR/cycles/cycle-01.md     what was worked on, the numbers and the verdict (tags in the front matter)
  DIR/lessons/<lesson>.md    one file per lesson, with its position and engine lines
  DIR/data/                  what `coach.py restore` needs: settings, cycles, games, engine results, puzzles, texts

Use coach.py save / restore. The folder names the player's accounts and mistakes: ask before putting it anywhere public.
"""
import gzip, os, re, shutil
import practice
from lib import load, dump
from skills import SKILLS, rate
from cycle import load_state, shown, GOAL

PLAIN = ["config.json", "cycles.json", "stats.json", "puzzles.json", "lessons.json", "narrative.json", "drills.json", "practice.json"]
PACKED = ["games.pgn", "evals.jsonl"]
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def front(title, tags, **kv):
    return "---\n" + f"title: {title}\n" + "".join(f"{k}: {v}\n" for k, v in kv.items()) + f"tags: [{', '.join(tags)}]\n---\n\n# {title}\n\n"

def save(out, to):
    cfg, C = load(os.path.join(out, "config.json")), load_state(out)
    if not C["cycles"]: raise SystemExit("Nothing to save yet: no cycle has been opened.")
    for d in ("cycles", "lessons", "data"): os.makedirs(os.path.join(to, d), exist_ok=True)
    if os.path.exists(os.path.join(out, "practice.json")): practice.main(out)      # picks up edited lesson texts
    base = [x.split(":")[0] for x in cfg["accounts"] if ":" in x] + cfg["formats"]; index = []
    def write(path, text, tags, about):
        with open(os.path.join(to, path), "w", encoding="utf-8") as f: f.write(text)
        index.append(dict(file=path, tags=tags, about=about))

    for c in C["cycles"]:
        r = c.get("result"); tags = [f"cycle-{c['n']:02d}", "judged" if r else "open", *base, *c["focus"]]
        t = f"Baseline: the {c['base_games']} most recent games.\n\n## Focus\n\n| skill | baseline | goal | meaning |\n|---|---|---|---|\n"
        for s in c["focus"]:
            b = rate(c["baseline"][s]); t += f"| {SKILLS[s]['name']} (`{s}`) | {shown(s, b)} | {shown(s, b * GOAL)} | {SKILLS[s]['unit'].lstrip('% ')} |\n"
        if r:
            t += f"\n## Result, on {r['games']} new games\n\n| skill | before | after | verdict |\n|---|---|---|---|\n"
            for s, x in r["focus"].items():
                t += f"| {SKILLS[s]['name']} (`{s}`) | {shown(s, x['before'])} | {shown(s, x['after'])} | {x['verdict']} |\n"; tags.append(f"{x['verdict']}-{s}")
            if r["slipped"]: t += "\nSlipped back: " + ", ".join(SKILLS[s]["name"] for s in r["slipped"]) + "\n"; tags += [f"slipped-{s}" for s in r["slipped"]]
        write(f"cycles/cycle-{c['n']:02d}.md", front(f"Cycle {c['n']}", tags, opened=c["opened"], closed=c.get("closed") or "open") + t, tags,
              f"Cycle {c['n']}: " + ", ".join(SKILLS[s]["name"] for s in c["focus"]))

    lp, np_ = os.path.join(out, "lessons.json"), os.path.join(out, "narrative.json")
    texts = (load(np_).get("lessons") or {}) if os.path.exists(np_) else {}
    for l in load(lp) if os.path.exists(lp) else []:
        x = texts.get(l["id"], {}); title = x.get("title", l["title"])
        tags = ["lesson", f"cycle-{l.get('cycle', 1):02d}", l["slot"], l["kind"], l["motif"]]
        write(f"lessons/{slug(l['id'])}.md", front(title.replace(":", " -"), tags, game=l["g"]["link"], played=l["g"]["date"]) + f"{x.get('text', l['text'])}\n\n"
              f"- Position: `{l['fen']}`\n- Played: {l['played_san']} ({l['eval_played']}), then {l['reply_line']}\n- Better: {l['best_line']} ({l['eval_best']})\n", tags, title)

    if os.path.exists(os.path.join(out, "coach.html")):
        shutil.copyfile(os.path.join(out, "coach.html"), os.path.join(to, "index.html")); index.append(dict(file="index.html", tags=["page", *base], about="The coach page"))
    about = {"config.json": "Accounts, formats and settings", "cycles.json": "Every cycle, baseline and skill state", "stats.json": "The player's profile",
             "puzzles.json": "All practice puzzles", "lessons.json": "Lessons with engine facts", "narrative.json": "Texts written by the coach", "drills.json": "Custom drills", "practice.json": "Lessons and puzzles for the Lichess extension",
             "games.pgn": "All games", "evals.jsonl": "Engine evaluation of every move"}
    for n in PLAIN + PACKED:
        src = os.path.join(out, n)
        if not os.path.exists(src): continue
        dst = os.path.join("data", n + (".gz" if n in PACKED else ""))
        if n in PACKED:
            with open(src, "rb") as f, open(os.path.join(to, dst), "wb") as raw, gzip.GzipFile("", "wb", mtime=0, fileobj=raw) as z: shutil.copyfileobj(f, z)
        else: shutil.copyfile(src, os.path.join(to, dst))
        index.append(dict(file=dst, tags=["data", n.split(".")[0], *base], about=about[n]))
    dump(dict(version=1, accounts=cfg["accounts"], files=index), os.path.join(to, "index.json"))
    with open(os.path.join(to, "README.md"), "w", encoding="utf-8") as f:
        f.write("# Coaching history\n\nWritten by `coach.py save`; `coach.py restore --from` this folder continues from here. To find something, search the tags in `index.json`.\n\n| file | what | tags |\n|---|---|---|\n"
                + "".join(f"| [{x['file']}]({x['file']}) | {x['about']} | {' '.join('`' + t + '`' for t in x['tags'])} |\n" for x in index))
    return f"Saved {len(index)} files to {to}"

def restore(src, out):
    d = os.path.join(src, "data")
    if not os.path.exists(os.path.join(d, "config.json")): raise SystemExit(f"No saved coach in {src}.")
    if os.path.exists(os.path.join(out, "cycles.json")): raise SystemExit(f"{out} already holds a coach; restore into an empty folder.")
    os.makedirs(out, exist_ok=True); n = 0
    for x in PLAIN + PACKED:
        p = os.path.join(d, x + (".gz" if x in PACKED else ""))
        if not os.path.exists(p): continue
        with (gzip.open if x in PACKED else open)(p, "rb") as f, open(os.path.join(out, x), "wb") as g: shutil.copyfileobj(f, g)
        n += 1
    return f"Restored {n} files to {out}. Next: coach.py refresh --out {out}"
