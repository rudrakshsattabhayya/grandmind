# GrandMind coach for Lichess

A Chrome extension that teaches the lessons and puzzles from your own games on the Lichess analysis board. It judges every move you try, draws the reply that punishes a mistake, gives hints, and reads the comments aloud.

## Install (Chrome, Edge or Brave on a computer)
1. Download [`grandmind-lichess-extension.zip`](../grandmind-lichess-extension.zip) and unzip it. Keep the folder: Chrome runs the extension from there.
2. Open `chrome://extensions` and switch on **Developer mode** (top right).
3. Click **Load unpacked** and choose the unzipped `grandmind-lichess` folder.
4. Pin GrandMind from the puzzle-piece menu, click it, and enter the GitHub repository where your coach saved your history, as `owner/repo`. You can also choose a `practice.json` file.

To update, replace the folder's contents and press the reload arrow on `chrome://extensions`.

## Use
Click the GrandMind button and start **Today's 10** or a lesson, or use the "Open on Lichess" buttons on your coach page.
- **Red** is your move, **orange** their best reply, **green** the better move.
- **Step through it** loads both lines into Lichess's own board, with Lichess's own arrows and comments.
- After your coach is refreshed, click **Check for new lessons**.

## What it does and doesn't do
- It runs only on `lichess.org/analysis`, and only when the page was opened from one of your lessons. It never runs on game pages: help during a game is cheating.
- While you solve, it hides Lichess's engine so the answer isn't given away.
- It downloads your lesson file from GitHub and sends nothing anywhere. Your progress stays in your browser, separate from the coach page's.
