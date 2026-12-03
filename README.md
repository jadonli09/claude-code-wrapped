# Claude Code Wrapped

Your Claude Code usage as tap-through story cards, like Spotify Wrapped. It reads only the files Claude Code already keeps on your computer. No export, no login, nothing uploaded.

![Five sample cards: cover, peak hour, slash commands, API cost and water estimate](assets/cards.png)

*Sample data, not a real person's.*

## Install

### Easiest: paste this into Claude Code

```text
Install the Claude Code Wrapped skill from https://github.com/jadonli09/claude-code-wrapped by cloning it into ~/.claude/skills/claude-wrapped. Read its SKILL.md, then make my Claude Wrapped and open the page.
```

Claude clones the repo, runs the script, checks the page and opens it. It will ask before running the commands. Ask it to publish the page as a private artifact if you want a link to open on your phone.

### Or clone it yourself

```bash
git clone https://github.com/jadonli09/claude-code-wrapped ~/.claude/skills/claude-wrapped
```

Start a new Claude Code session and ask: **"make my Claude Wrapped"**.

## Or run it without Claude

```bash
python3 ~/.claude/skills/claude-wrapped/build.py --name Ada
open dist/index.html
```

Needs Python 3 and nothing else. The page is written to `dist/index.html` in the folder you run it from. Tap the right side for the next card, the left to go back, hold to pause.

## What you get

Up to 15 cards: prompts sent, loudest month, peak hour, longest streak, top project folders, slash commands, sessions and messages, tool actions, total tokens, top models, what it would cost at API prices, a water and energy estimate, and a persona.

## What is measured and what is estimated

| Card | Source |
|---|---|
| Prompts, months, hours, streak, projects, commands | Counted from `~/.claude/history.jsonl` |
| Sessions, messages, tokens, models | Claude Code's `stats-cache.json` plus recent session logs |
| Tool actions | Session logs still on disk. Claude Code deletes old ones, so the breakdown covers recent sessions only |
| API cost | Estimate: your tokens at the list prices in `factors.json`, with prompt caching priced in |
| Water and energy | Rough estimate with a wide range. Anthropic doesn't publish energy per token, so this applies public figures for other models; see `factors.json` |

Prices in `factors.json` are dated. If they are old, update them from Anthropic's pricing page and rebuild.

## Privacy

Everything runs on your computer and the script makes no network requests. The page itself loads two fonts from Google Fonts when online and falls back to system fonts offline.

The page shows your top project folder names, your slash commands and the first 60 characters of your first prompt, so look it over before you share it.

## Changing it

- Cards, copy and colours: `template.html`
- Prices, energy and water factors: `factors.json`
- Persona rules: `pick_persona` in `build.py`

Not affiliated with Anthropic. MIT licence.
