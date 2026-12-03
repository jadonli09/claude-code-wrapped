---
name: claude-wrapped
description: Build a "Claude Code Wrapped", a Spotify-Wrapped-style tap-through story page of someone's Claude Code usage, from the files Claude Code already keeps on their computer. No export or login needed. Use when someone asks for a Claude Wrapped, a year in review of their Claude Code usage, their total tokens, what their usage would cost at API prices, or a water and energy estimate.
---

# Claude Code Wrapped

Builds one self-contained HTML page of story cards: prompts, busiest month, peak hour, streak, top projects, slash commands, sessions, tool actions, tokens, top models, API-price estimate, water and energy estimate, and a persona. `build.py` (Python 3, standard library only) reads local files and uploads nothing.

## Steps

1. **Build**, from the folder where the output should go:
   ```bash
   python3 <this-skill-folder>/build.py --name "<first name>"
   ```
   It reads `~/.claude` (`history.jsonl`, `stats-cache.json`, `projects/**/*.jsonl`) and writes `data.json` and `dist/index.html`. Use `--claude-dir` if the data lives elsewhere, and ask the person for the name to show, or leave `--name` off.
2. **Read the printed summary.** If it warns about a model with no price, or `prices_as_of` in `factors.json` is more than a few months old, update the price table from Anthropic's pricing page and rebuild.
3. **Check the page.** Open `dist/index.html`. Add `#c7` to the URL to jump to card 7. A card is skipped when its data is missing.
4. **Deliver it.** The file works offline, so it can be opened directly or sent to a phone. If the person wants a link, publish `dist/index.html` as a private artifact. Ask before sharing it wider: it shows project folder names, slash commands and the person's first prompt.

## Accuracy rules

- Prompts, projects, hours and streaks are counted from `history.jsonl`. Sessions, messages and tokens come from `stats-cache.json`, plus any transcripts newer than its `lastComputedDate`.
- Claude Code deletes old transcripts, so the tool breakdown covers only sessions still on disk, and the card says so. If `stats-cache.json` is missing, token totals also cover only those sessions; tell the person.
- The API cost is the measured tokens at list price, with prompt caching priced in. Cache writes are blended between the 5-minute and 1-hour rates using the split seen in recent transcripts. It is an estimate, not a bill.
- The footprint card shows a range on purpose. Anthropic does not publish energy per token; `factors.json` documents the public figures used. Never present the middle value as a measurement.
- Apart from the first prompt (cut to 60 characters), no prompt text goes into the page. Do not add more.

## Changing it

- Cards, copy and colours: `template.html`. Each card is one `add(theme, html, label)` call.
- Prices, energy and water factors, source links: `factors.json`.
- Persona rules: `pick_persona` in `build.py`.
