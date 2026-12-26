---
name: chess-coach
description: Build a personal chess coach from a player's own chess.com or Lichess games and keep coaching them. It covers Stockfish analysis of their whole history, a tactical blind-spot profile (forks, pins, loose pieces, mates they miss or walk into), lessons explained in plain words, a daily spaced-repetition trainer built from their own positions, a monthly habit scorecard, and a review of their best games with praise. A free alternative to paid game-review sites. Use it whenever someone wants their chess games analysed or reviewed, asks what they're doing wrong at chess or how to improve their rating, wants to refresh their chess coach after new games, or wants puzzles, drills, a training plan, a progress check or a tutor based on their own games. Also use it when they share a chess.com/Lichess username or a PGN of their games, even if they never say "coach" or "app".
---

# Chess coach (GrandMind)

This skill is part of the GrandMind plugin ("Train your mind like a grandmaster"). Most game-review tools stop at a report. This skill runs a coaching cycle that repeats: find what costs the player games, teach it, let them play, check whether it worked, then pick what's next. It has four parts:
1. **Diagnose.** Analyse the player's entire history, find what loses them games, and profile their tactical blind spots: which tactics they walk into and which they miss.
2. **Train.** Build a daily 10 from positions in their own games, with spaced repetition so missed puzzles return. Add lessons on their most expensive mistakes, explained in plain words.
3. **Re-measure.** Track a monthly habit scorecard (blunders, loose pieces, punished mistakes, accuracy) and write a coach's note on what changed.
4. **Talk.** Answer follow-up questions from their data, and build custom drills on request.

Everything comes from Stockfish and their own games, so every claim has a number behind it. Be honest about weaknesses and generous with praise: people keep training when they feel seen, not judged.

The app (`coach.html`, one self-contained file) has these sections:
- Overview, with the coach's note and a rating chart for each site and format
- This cycle: three focus skills with today's number and a goal, and how earlier cycles went
- Your game: strengths, weaknesses, tactical blind spots, phases, clock and openings
- Lessons
- Training plan
- Practice: Today's 10, theme sets, tactic filters and custom drills
- Progress: the monthly scorecard
- Best games, plus a gallery of proud moments

## What you need from the person
Ask in one go, and only for what they haven't said:
- **Their games:** a chess.com username, a Lichess username, or both (they're treated as one player), or a PGN they attach.
- **Which games:** the last N games per account, a timeframe (such as the last 6 months, or two dates), or everything.
- **Which time formats:** bullet, blitz, rapid, classical, any mix, or all.
- **Their first name** (optional), for the app's title.
- **Their timezone.** Use the session's timezone if you know it. Without it, the time-of-day insight is skipped.

Don't pick the games or formats for them. If they say "you choose", suggest the last 500 games in the format they play most.

## Setup
```bash
pip install chess            # python-chess (add --break-system-packages where needed)
which stockfish || apt-get install -y stockfish     # macOS: brew install stockfish
```
Run the scripts from `scripts/`. They share one working folder (`work/` below). **Keep that folder outside any repository**: it holds the person's games. If Stockfish is installed somewhere unusual, pass `--engine /path/to/stockfish`.

## Step 1: build the coach
```bash
nohup python coach.py start --out work --chesscom USER --lichess USER --max-games 500 --format rapid,blitz --tz 5.5 --name Anna > coach.log 2>&1 &
python coach.py status --out work
```
| the person says | option |
|---|---|
| "my last 300 games" | `--max-games 300` (per account) |
| "the last six months" | `--since 6m` (also `90d`, `12w`, `1y`) |
| "January to March" | `--since 2026-01 --until 2026-03` |
| "everything" | `--all` |
| "only rapid" / "any format" | `--format rapid` / `--format all` |
| gives a PGN file | `--pgn FILE --user NAME` instead of the usernames |

- `start` stops and lists what to ask when the games or formats are missing.
- Engine time is about 5 minutes per 1,000 blitz games on 4 cores, then 3 to 5 minutes for puzzles, lessons and best games. Run it in the background. If it's interrupted, `coach.py resume --out work` continues.
- `--min-new` sets how many new games a cycle needs before it's judged (default 50). For someone who plays every day, 100 gives clearer verdicts.
- If the sandbox blocks the sites, read `references/getting-games.md` for the browser and manual routes. Don't keep retrying from the shell.
- `coach.py` runs `analyze.py`, `player_stats.py`, `cycle.py`, `puzzles.py`, `lessons.py`, `review.py` and `build_app.py`. Each can also be run alone; see its `--help`.

## Step 2: write the coach's voice

This step matters most. Rules drafted `work/narrative.json`; now make it read like a coach who knows this player:
- **Check the cards.** Every number must match `stats.json`. Soften claims from small samples (under about 100 games). Don't say "climbed" if the rating is falling. Make sure opening advice suits their level.
- **Lessons.** Read `work/lessons.json`. For each lesson that has no text in `narrative.json` yet, write a title and 2–3 sentences into `narrative.json` under `"lessons": {"<id>": {"title": ..., "text": ...}}`. Explain the idea a club player would recognise, such as "your queen left the f7 pawn without a defender, so Ng5 hit it twice". Use **only** the moves, lines and evaluations in that lesson's facts. Never invent variations or tactics the engine line doesn't show. If a line is unclear, describe the outcome, such as "you lose the knight", instead of guessing why.
- **Coach's note.** Run `python checkin.py --out work` and rewrite `narrative.json` → `note.text` in 3–4 sentences: what improved, what didn't, and what this cycle works on (`coach.py status`). Praise real progress first. After a refresh, say plainly how the last cycle went: call something an improvement only if the cycle says `improved`, and say "too close to call" when it says `unclear`.

Then rerun `python build_app.py --out work` without `--regen`; an existing narrative is kept. `references/method.md` defines every metric.

## Step 3: deliver
- If you can create artifacts (hosted pages), publish `work/coach.html` as a single-page artifact.
- Otherwise, save it where the person can open it in a browser; it works offline.

Your reply should name their standout strength and their costliest blind spot, with numbers from the data. Describe the app in a sentence, and mention Today's 10. Then offer the two coaching follow-ups below.

## The coach page and Lichess
The `extension/` folder of the GrandMind repository is a Chrome extension that works together with the coach page. The page hands it the lessons; it teaches them on the Lichess analysis board, with live Stockfish verdicts, arrows and a voice, and can analyse the player's new games when they press a button on the page. Progress is shared both ways. `extension/README.md` has the steps to install it.
- It needs the page as a website, not an artifact. `coach.py save --to history` writes `history/index.html` and `history/data/practice.json`; with GitHub Pages on, that is the site. Pages are public: ask first. The artifact still works on its own, and its "Open on Lichess" links open the position.
- After editing lesson texts, run `build_app.py` and then `coach.py save` again, so the site has them.
- The extension's own finds are quick, rule-based notes. A refresh is still what judges a cycle and writes new lessons.
- It never runs during games: help in a game is cheating.

## The next cycle

Games are only fetched when the person asks. When they say something like "refresh my chess coach":
```bash
python coach.py refresh --out work          # with a PGN-based coach: --pgn new-games.pgn
```
It downloads only what's new, analyses it, and compares each focus skill with its baseline:
- **Enough new games** (`--min-new`): each focus skill is judged `improved`, `worse` or `unclear`, and the next cycle opens. A skill that improves twice, or once by a lot, counts as learned. Learned skills are still watched and come back if they slip.
- **Too few:** the numbers and the page update, but nothing is judged and the focus stays.

Earlier puzzles and lessons are kept, so spaced repetition still works. Then do steps 2 and 3 again: write texts for the new lessons, rewrite the coach's note, and update the same artifact.

**Keep the memory.** `cycles.json` and the engine results are what make the next cycle possible, and a cloud session starts empty. Before finishing, save them somewhere lasting:
```bash
python coach.py save    --out work --to DIR      # tagged files; look in DIR/index.json to find one
python coach.py restore --out work --from DIR    # in a fresh session, then refresh
```
The folder names the person's accounts and mistakes. Ask where it should live, and say so if that place is public.

## Keep coaching

**Follow-up questions.** Questions like "why do I lose with Black?", "what goes wrong in my Caro-Kann games?" or "am I better in the morning?" can be answered from `work/meta.json`, `work/stats.json` and the engine data. Load them with the helpers in `lib.py` and `rows.py`; `build_rows(meta, evals)` gives one record per move with phase, drop in winning chances, clock and FEN. Answer with numbers, then offer a drill.

**Custom drills.** When the person asks for practice on something specific, build a drill set. It appears as its own set in Practice after `build_app.py`:
```bash
python drill.py --out work --name "Caro-Kann as White" --opening caro --color white
python drill.py --out work --name "Forks I missed" --motif fork --kind missed
python drill.py --out work --name "Endgames since June" --phase end --since 2026-06
```

**Weekly check-ins.** Offer this once the app is delivered, and set it up only if they say yes. If the session can create scheduled tasks, make a weekly one whose prompt says to:
- restore the saved memory, then run `coach.py refresh`;
- write the new lesson texts and coach's note, and update the same artifact, or save over the same file;
- save the memory again;
- send the person a 3-sentence summary.

If scheduling isn't available, tell them to ask "refresh my chess coach" every week or two.

## Notes
- Practice progress and the spaced-repetition schedule live in the viewer's browser (localStorage), keyed by username.
- Daily and correspondence games, variants and games from custom start positions are skipped.
- You can analyse someone else's public games, for example a coach preparing for a student. Write the text for whoever will use the app.
