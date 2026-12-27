# GrandMind coach for Lichess

A Chrome extension that connects your coach page to the Lichess board. The page tells it what to teach; it teaches on Lichess, analyses what you play, and reports back.

- **On Lichess:** it judges every move you try, draws the reply that punishes a mistake, gives hints and reads the comments aloud. After you've solved a position, play on and Stockfish comments on whatever you explore.
- **On your coach page:** "Analyse" fetches your new finished games from chess.com and Lichess, finds the mistakes that cost most, and turns each one into a lesson. Puzzles you solve on Lichess count on the page, and the other way round.

## Put your coach page online
The page has to be a website, because an extension can't talk to a Claude artifact. `coach.py save --to history` writes it to `history/index.html`. In your GitHub repository, open **Settings > Pages**, choose **Deploy from a branch**, then `main` and `/ (root)`. After a minute it's at `https://OWNER.github.io/REPO/history/`. Anyone with the link can see it.

**Your own domain:** add a `CNAME` record that points to `OWNER.github.io`, and save the name under **Custom domain** on the same settings page. The coach page is then at `https://YOUR.DOMAIN/history/`.

## Install (Chrome, Edge or Brave on a computer)
1. Download [`grandmind-lichess-extension.zip`](../grandmind-lichess-extension.zip) and unzip it. Keep the folder: Chrome runs the extension from there.
2. Open `chrome://extensions` and switch on **Developer mode** (top right).
3. Click **Load unpacked** and choose the unzipped `grandmind-lichess` folder.
4. Open your coach page and press **Connect** in the corner. If the page has its own domain, click the GrandMind button in the toolbar while you're on it, then **Connect**, and allow the site when Chrome asks. You do this once.

To update, replace the folder's contents, press the reload arrow on `chrome://extensions`, and reload your coach page.

## On the board
**Red** is your move, **orange** their best reply, **green** the better move, **blue** the engine's suggestion while you explore. **Step through it** loads both lines into Lichess's own board, with Lichess's own arrows and comments.

## What it does and doesn't do
- On Lichess it runs only on `lichess.org/analysis`, and only when the page was opened from one of your lessons. It never runs on game pages: help during a game is cheating. While you solve, it hides Lichess's own engine too.
- On github.io, and on your own domain if you allow it, it looks only for a GrandMind coach page, and connects only after you agree.
- New games are analysed only when you press the button. It asks chess.com and Lichess for your public games and sends nothing else anywhere. Stockfish runs on your computer.
- Its comments on new games come from rules and the engine. The written lessons, and the verdict on a coaching cycle, come from your coach in Claude.

Third-party code is in `vendor/`, with its licences: Stockfish is GPL-3.0, chess.js BSD-2-Clause.
