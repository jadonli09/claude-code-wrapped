#!/usr/bin/env python3
"""Claude Wrapped for Claude Code: build a tap-through story page from local data.

Reads only files Claude Code already keeps on this computer (default ~/.claude):
  history.jsonl      every prompt you typed, with time and project folder
  stats-cache.json   lifetime token, session and message totals
  projects/**.jsonl  recent session transcripts (token usage and tool calls)

Writes data.json and dist/index.html in the current folder (or under --out).
Standard library only. Nothing is sent anywhere.
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN_KEYS = {
    "input": ("inputTokens", "input_tokens"),
    "output": ("outputTokens", "output_tokens"),
    "cache_read": ("cacheReadInputTokens", "cache_read_input_tokens"),
    "cache_write": ("cacheCreationInputTokens", "cache_creation_input_tokens"),
}
TOOL_GROUPS = [
    (r"^(bash|bashoutput|killshell|repl)$", "Ran commands"),
    (r"^(read|glob|grep|ls|notebookread)$", "Read and searched files"),
    (r"^(edit|write|multiedit|notebookedit)$", "Wrote and edited files"),
    (r"^(websearch|webfetch)$", "Searched and read the web"),
    (r"^(task.*|todo.*|agent|workflow|sendmessage)$", "Planned and delegated"),
    (r"^(skill|toolsearch)$", "Loaded skills and tools"),
]


def tool_label(name):
    low = (name or "").lower()
    for pat, label in TOOL_GROUPS:
        if re.match(pat, low):
            return label
    m = re.match(r"^mcp__(.+?)__", name or "")
    if m:
        if "chrome" in low or "browser" in low or "playwright" in low:
            return "Drove a browser"
        server = re.sub(r"^(claude_ai_|plugin_)", "", m.group(1)).replace("_", " ").replace("-", " ").strip()
        return "Used " + (server[:1].upper() + server[1:])
    return "Other tools"


def longest_streak(days):
    best = run = 0
    best_end = prev = None
    for d in sorted(days):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        if run > best:
            best, best_end = run, d
        prev = d
    return best, best_end


def load_prompts(claude_dir):
    """Aggregate history.jsonl: one row per prompt the person typed."""
    path = os.path.join(claude_dir, "history.jsonl")
    if not os.path.exists(path):
        return None
    by_day, by_hour, by_wday, by_month = (collections.Counter() for _ in range(4))
    projects, commands = collections.Counter(), collections.Counter()
    words = please = thanks = longest = n = 0
    first = None
    home = os.path.expanduser("~")
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            ts, text = r.get("timestamp"), (r.get("display") or "").strip()
            if not isinstance(ts, (int, float)) or not text:
                continue
            t = dt.datetime.fromtimestamp(ts / 1000)
            n += 1
            by_day[t.date()] += 1
            by_hour[t.hour] += 1
            by_wday[t.weekday()] += 1
            by_month[t.strftime("%Y-%m")] += 1
            proj = (r.get("project") or "").rstrip("/")
            projects["Home folder" if proj == home else os.path.basename(proj) or "Unknown"] += 1
            cmd = re.match(r"^/([A-Za-z][\w:-]*)(?=\s|$)", text)
            if cmd:
                commands["/" + cmd.group(1)] += 1
                continue
            if first is None or ts < first[0]:
                first = (ts, text)
            wc = len(text.split())
            words += wc
            longest = max(longest, wc)
            low = text.lower()
            please += len(re.findall(r"\b(?:please|pls|plz)\b", low))
            thanks += len(re.findall(r"\b(?:thanks|thank you|thx|ty)\b", low))
    if not by_day:
        return None
    streak, streak_end = longest_streak(by_day)
    busy_day, busy_n = max(by_day.items(), key=lambda kv: kv[1])
    lo, hi = min(by_day), max(by_day)
    return {
        "prompts": n,
        "first_day": lo.isoformat(),
        "last_day": hi.isoformat(),
        "active_days": len(by_day),
        "span_days": (hi - lo).days + 1,
        "days": [by_day.get(lo + dt.timedelta(days=i), 0) for i in range((hi - lo).days + 1)],
        "streak": streak,
        "streak_end": streak_end.isoformat(),
        "busiest_day": {"date": busy_day.isoformat(), "prompts": busy_n},
        "by_hour": [by_hour.get(h, 0) for h in range(24)],
        "by_weekday": [by_wday.get(d, 0) for d in range(7)],
        "by_month": sorted(by_month.items()),
        "projects": projects.most_common(5),
        "project_count": len(projects),
        "commands": commands.most_common(8),
        "command_count": sum(commands.values()),
        "words": words,
        "longest_prompt_words": longest,
        "please": please,
        "thanks": thanks,
        "first_prompt": {"date": dt.datetime.fromtimestamp(first[0] / 1000).date().isoformat(),
                         "text": first[1][:60] + ("…" if len(first[1]) > 60 else "")} if first else None,
    }


def scan_transcripts(claude_dir):
    """Read every transcript still on disk. One count per API response and per tool call."""
    best, tools_seen = {}, {}
    for r, _, fs in os.walk(os.path.join(claude_dir, "projects")):
        for f in fs:
            if not f.endswith(".jsonl"):
                continue
            try:
                fh = open(os.path.join(r, f), errors="replace")
            except OSError:
                continue
            with fh:
                for line in fh:
                    if '"assistant"' not in line:
                        continue
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(d, dict) or d.get("type") != "assistant":
                        continue
                    m = d.get("message")
                    if not isinstance(m, dict):
                        continue
                    for b in m.get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id"):
                            tools_seen[b["id"]] = b.get("name")
                    usage = m.get("usage")
                    if not isinstance(usage, dict):
                        continue
                    u = {k: usage.get(v[1]) or 0 for k, v in TOKEN_KEYS.items()}
                    cc = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
                    u["w1h"] = cc.get("ephemeral_1h_input_tokens") or 0
                    u["w5m"] = cc.get("ephemeral_5m_input_tokens") or 0
                    key = (m.get("id"), d.get("requestId"))
                    if key not in best or u["output"] >= best[key][0]["output"]:
                        best[key] = (u, m.get("model") or "unknown", (d.get("timestamp") or "")[:10])
    tools = collections.Counter(tool_label(n) for n in tools_seen.values())
    tools.pop("Other tools", None)
    return list(best.values()), tools


def pretty_model(mid):
    m = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{6,})?$", mid)
    if not m:
        return mid
    fam, major, minor = m.groups()
    return f"{fam.capitalize()} {major}" + (f".{minor}" if minor else "")


def load_code(claude_dir):
    stats_path = os.path.join(claude_dir, "stats-cache.json")
    models, stats, cutoff = {}, {}, None
    if os.path.exists(stats_path):
        stats = json.load(open(stats_path))
        cutoff = stats.get("lastComputedDate")
        for mid, u in (stats.get("modelUsage") or {}).items():
            models[mid] = {k: u.get(v[0]) or 0 for k, v in TOKEN_KEYS.items()}
    responses, tools = scan_transcripts(claude_dir)
    days = sorted({day for _, _, day in responses if day})
    w1h = sum(u["w1h"] for u, _, _ in responses)
    w5m = sum(u["w5m"] for u, _, _ in responses)
    for u, mid, day in responses:
        if cutoff and day <= cutoff:
            continue  # already inside the stats cache
        agg = models.setdefault(mid, dict.fromkeys(TOKEN_KEYS, 0))
        for k in TOKEN_KEYS:
            agg[k] += u[k]
    models = {m: u for m, u in models.items() if sum(u.values()) > 0 and m.startswith("claude")}
    if not models:
        return None
    totals = {k: sum(u[k] for u in models.values()) for k in TOKEN_KEYS}
    daily = stats.get("dailyActivity") or []
    busiest = max(daily, key=lambda d: d.get("messageCount", 0)) if daily else None
    ls = stats.get("longestSession") or {}
    ranked = sorted(models.items(), key=lambda kv: -sum(kv[1].values()))
    return {
        "models": [{"id": m, "name": pretty_model(m), "tokens": sum(u.values()), **u} for m, u in ranked],
        "totals": totals,
        "total_tokens": sum(totals.values()),
        "sessions": stats.get("totalSessions"),
        "messages": stats.get("totalMessages") or len(responses) * 2,
        "tool_calls": sum(d.get("toolCallCount", 0) for d in daily) or sum(tools.values()) or None,
        "active_days": len(daily) or len(days),
        "first_day": (stats.get("firstSessionDate") or (days[0] if days else ""))[:10],
        "last_day": max([cutoff or ""] + days[-1:]),
        "busiest_day": {"date": busiest["date"], "messages": busiest["messageCount"]} if busiest else None,
        "longest_session": {"hours": round(ls["duration"] / 3.6e6, 1), "messages": ls.get("messageCount"),
                            "date": ls.get("timestamp", "")[:10]} if ls.get("duration") else None,
        "tools": tools.most_common(6),
        "tools_since": days[0] if days else None,
        "cache_1h_share": round(w1h / (w1h + w5m), 4) if (w1h + w5m) else None,
        "complete": bool(stats),
    }


def estimate_cost(code, factors):
    """List-price API cost of the measured tokens, with prompt caching priced in."""
    prices = factors["prices_usd_per_mtok"]
    keys = sorted((k for k in prices if not k.startswith("_")), key=len, reverse=True)
    share = code.get("cache_1h_share")
    share_known = share is not None
    share = share if share_known else 0.0
    write_mult = factors["cache_write_5m_multiplier"] * (1 - share) + factors["cache_write_1h_multiplier"] * share
    rows, unknown, no_cache = [], [], 0.0
    for m in code["models"]:
        key = next((k for k in keys if m["id"].startswith(k)), None)
        if not key:
            key = "_fallback"
            unknown.append(m["name"])
        p = prices[key]
        cost = (m["input"] * p["input"] + m["output"] * p["output"]
                + m["cache_write"] * p["input"] * write_mult + m["cache_read"] * p["cache_read"]) / 1e6
        no_cache += ((m["input"] + m["cache_write"] + m["cache_read"]) * p["input"] + m["output"] * p["output"]) / 1e6
        rows.append({"name": m["name"], "usd": round(cost, 2)})
    rows.sort(key=lambda r: -r["usd"])
    return {"total_usd": round(sum(r["usd"] for r in rows), 2), "by_model": rows, "unknown_models": unknown,
            "without_caching_usd": round(no_cache, 2), "priced_on": factors["prices_as_of"],
            "cache_write_multiplier": round(write_mult, 3), "cache_1h_share": share if share_known else None}


def estimate_footprint(code, factors):
    """Very rough energy and water range for the measured tokens."""
    f, t = factors["footprint"], code["totals"]
    requests = code["messages"] // 2
    mid_wh = (t["output"] * f["wh_per_1k_output_tokens"]
              + (t["input"] + t["cache_write"]) * f["wh_per_1k_input_tokens"]) / 1000
    high_wh = mid_wh + t["cache_read"] * f["wh_per_1k_input_tokens"] * f["cache_read_energy_fraction_high"] / 1000
    low_wh = min(requests * f["wh_per_median_prompt"], mid_wh)
    out = {k: {"kwh": round(wh / 1000, 1), "water_l": round(wh / 1000 * f["water_l_per_kwh"], 1)}
           for k, wh in (("low", low_wh), ("mid", mid_wh), ("high", high_wh))}
    out["compare"] = {k: f[k] for k in ("shower_l", "burger_l", "home_kwh_per_day")}
    return out


def pick_persona(prompts, code):
    hours = (prompts or {}).get("by_hour") or [1] * 24
    tot = sum(hours) or 1
    night = (sum(hours[21:]) + sum(hours[:4])) / tot
    morning = sum(hours[5:10]) / tot
    when = "Midnight" if night >= 0.33 else "Sunrise" if morning >= 0.33 else "All-Day"
    tokens = (code or {}).get("total_tokens", 0)
    projects = (prompts or {}).get("project_count", 0)
    if tokens >= 5e9:
        what, line = "Builder", "You don't chat with Claude so much as run a workshop with it."
    elif projects >= 15:
        what, line = "Tinkerer", "A new folder, a new idea. You start more things than most people finish."
    elif tokens >= 5e8:
        what, line = "Shipper", "Steady sessions, real output. You show up and get it done."
    else:
        what, line = "Explorer", "You're still finding out what this thing can do."
    return {"title": f"The {when} {what}", "line": line}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--claude-dir", default=os.path.expanduser("~/.claude"), help="Claude Code data folder")
    ap.add_argument("--name", default="", help="first name to show on the cover")
    ap.add_argument("--out", default=os.getcwd(), help="where to write data.json and dist/index.html")
    a = ap.parse_args()
    if not os.path.isdir(a.claude_dir):
        sys.exit(f"No Claude Code data folder at {a.claude_dir}")

    factors = json.load(open(os.path.join(HERE, "factors.json")))
    prompts = load_prompts(a.claude_dir)
    code = load_code(a.claude_dir)
    if not prompts and not code:
        sys.exit(f"Nothing to wrap: no prompt history or usage stats in {a.claude_dir}")

    data = {"generated": dt.date.today().isoformat(), "name": a.name, "prompts": prompts, "code": code,
            "sources": factors["sources"], "persona": pick_persona(prompts, code)}
    if code:
        data["cost"] = estimate_cost(code, factors)
        data["footprint"] = estimate_footprint(code, factors)

    os.makedirs(os.path.join(a.out, "dist"), exist_ok=True)
    json.dump(data, open(os.path.join(a.out, "data.json"), "w"), ensure_ascii=False, indent=1)
    tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    marker = "/*__DATA__*/null"
    if marker not in tpl:
        sys.exit("template.html is missing the data marker")
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    dest = os.path.join(a.out, "dist", "index.html")
    open(dest, "w", encoding="utf-8").write(tpl.replace(marker, blob))
    print(f"Wrote {dest}")
    if prompts:
        print(f"  prompts: {prompts['prompts']:,} across {prompts['project_count']} projects, "
              f"{prompts['first_day']} to {prompts['last_day']}")
    if code:
        c = data["cost"]
        print(f"  tokens: {code['total_tokens']:,} across {len(code['models'])} models")
        print(f"  API list price: about ${c['total_usd']:,.0f} (cache writes at {c['cache_write_multiplier']}x input)")
        if c["unknown_models"]:
            print(f"  WARNING: no price for {', '.join(c['unknown_models'])}; used the fallback. Update factors.json.")
        if not code["complete"]:
            print("  NOTE: stats-cache.json is missing, so totals cover only transcripts still on disk.")
        fp = data["footprint"]
        print(f"  footprint: {fp['low']['water_l']} to {fp['high']['water_l']} L water (rough)")


if __name__ == "__main__":
    main()
