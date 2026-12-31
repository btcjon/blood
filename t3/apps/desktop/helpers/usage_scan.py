#!/usr/bin/env python3
"""Token totals from local agent session logs. Reads usage fields only, never message text.

Prints tab-separated rows:
  U  day  agent  model  input  cached  cache_write  output  micro_dollars
  L  agent  label  used_percent  resets
"""
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time


# USD per million tokens, standard tier, from the vendors' pricing pages on 2026-12-31:
# platform.claude.com/docs/en/about-claude/pricing and developers.openai.com/api/docs/pricing
# (input, cache read, 5 minute cache write, 1 hour cache write, output)
CLAUDE_PRICES = {
    "claude-opus-5-6": (4, 0.20, 5, 8, 20),
    "claude-opus-5-5": (4, 0.20, 5, 8, 20),
    "claude-sonnet-5-6": (2, 0.10, 2.50, 4, 10),
    "claude-sonnet-5-5": (2, 0.10, 2.50, 4, 10),
    "claude-fable-5-2": (8, 0.20, 10, 16, 40),
    "claude-haiku-5-5": (0.10, 0.01, 0.125, 0.20, 0.50),
    "claude-opus-4-8": (5, 0.50, 6.25, 10, 25),
    "claude-sonnet-4-6": (3, 0.30, 3.75, 6, 15),
}
HAIKU_LONG = (0.50, 0.05, 0.625, 1, 2.50)  # prompts over 100K tokens
# (input, cached input, output), and the same above 272K input tokens
CODEX_PRICES = {
    "gpt-6.3-astra": ((8, 0.40, 40), (16, 0.80, 60)),
    "gpt-6.2-sol": ((2, 0.10, 10), (4, 0.20, 15)),
    "gpt-6.1-terra": ((1, 0.05, 5), (2, 0.10, 7.50)),
}


def claude_cost(model, use):
    """Millionths of a dollar, or None when the model has no listed price."""
    name = re.sub(r"-20\d{6}$", "", model)
    price = CLAUDE_PRICES.get(name)
    if not price:
        return None
    fresh = use.get("input_tokens") or 0
    read = use.get("cache_read_input_tokens") or 0
    written = use.get("cache_creation_input_tokens") or 0
    if name == "claude-haiku-5-5" and fresh + read + written > 100000:
        price = HAIKU_LONG
    hour = min((use.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0, written)
    return (fresh * price[0] + read * price[1] + (written - hour) * price[2] + hour * price[3]
            + (use.get("output_tokens") or 0) * price[4])


def codex_cost(model, fresh, cached, output):
    price = CODEX_PRICES.get(model)
    if not price:
        return None
    rate = price[1] if fresh + cached > 272000 else price[0]
    return fresh * rate[0] + cached * rate[1] + output * rate[2]


def claude_limits():
    """Claude Code's own /usage report. It asks the service; no model is called."""
    program = shutil.which("claude")
    for path in ("/opt/homebrew/bin/claude", os.path.expanduser("~/.local/bin/claude"), "/usr/local/bin/claude"):
        if not program and os.path.exists(path):
            program = path
    if not program:
        return []
    try:
        report = subprocess.run([program, "-p", "/usage", "--no-session-persistence"], capture_output=True,
                                text=True, timeout=45, cwd=os.path.expanduser("~")).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = re.findall(r"^Current (.+?): (\d+)% used.*?resets (.+)$", report, re.MULTILINE)
    return [(label[0].upper() + label[1:], used, resets.split(" (")[0]) for label, used, resets in found]


def rows(path, marker):
    try:
        with open(path, "rb") as handle:
            for line in handle:
                if marker in line:
                    try:
                        yield json.loads(line)
                    except ValueError:
                        pass
    except OSError:
        pass


def recent(pattern, since):
    for path in glob.glob(pattern, recursive=True):
        try:
            if os.path.getmtime(path) >= since:
                yield path
        except OSError:
            pass


def local_day(stamp):
    try:
        return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()
    except (ValueError, AttributeError):
        return ""


def local_time(epoch):
    try:
        return datetime.datetime.fromtimestamp(epoch).strftime("%b %d %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return "unknown"


def main():
    home = os.path.expanduser("~")
    since = time.time() - 30 * 86400
    first = datetime.date.fromtimestamp(since).isoformat()
    totals = {}

    def add(day, agent, model, values, cost):
        if day >= first:
            # A model without a listed price keeps -1, shown as "no price".
            slot = totals.setdefault((day, agent, model), [0, 0, 0, 0, 0 if cost is not None else -1])
            for i, value in enumerate(values):
                slot[i] += value or 0
            if cost is not None:
                slot[4] += int(round(cost))

    seen = set()
    claude = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")
    for path in recent(os.path.join(claude, "projects", "**", "*.jsonl"), since):
        for entry in rows(path, b'"usage"'):
            message = entry.get("message")
            if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
                continue
            key = message.get("id"), entry.get("requestId")
            model = message.get("model") or "unknown"
            if key in seen or model.startswith("<"):
                continue
            seen.add(key)
            use = message["usage"]
            add(local_day(entry.get("timestamp")), "claude", model, [
                use.get("input_tokens"), use.get("cache_read_input_tokens"),
                use.get("cache_creation_input_tokens"), use.get("output_tokens")], claude_cost(model, use))

    codex = os.environ.get("CODEX_HOME") or os.path.join(home, ".codex")
    limits, limits_at = {}, ""
    for path in recent(os.path.join(codex, "sessions", "**", "*.jsonl"), since):
        model, previous = "unknown", None
        try:
            handle = open(path, "rb")
        except OSError:
            continue
        with handle:
            for line in handle:
                if b'"turn_context"' not in line and b'"token_count"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                payload = entry.get("payload") or {}
                if entry.get("type") == "turn_context":
                    model = payload.get("model") or model
                    continue
                if payload.get("type") != "token_count":
                    continue
                stamp = entry.get("timestamp") or ""
                # Codex also writes entries with no window; those must not hide a real one.
                reported = payload.get("rate_limits") or {}
                if (reported.get("primary") or reported.get("secondary")) and stamp > limits_at:
                    limits, limits_at = reported, stamp
                info = payload.get("info") or {}
                last = info.get("last_token_usage")
                total = info.get("total_token_usage")
                # The same count is often written twice; only a moved total is new.
                if not last or total == previous:
                    continue
                previous = total
                cached = last.get("cached_input_tokens") or 0
                add(local_day(stamp), "codex", model, [
                    (last.get("input_tokens") or 0) - cached, cached, 0, last.get("output_tokens")],
                    codex_cost(model, (last.get("input_tokens") or 0) - cached, cached, last.get("output_tokens") or 0))

    for (day, agent, model), values in sorted(totals.items()):
        print("\t".join(["U", day, agent, model] + [str(v) for v in values]))
    for name in ("primary", "secondary"):
        window = limits.get(name) if isinstance(limits, dict) else None
        if isinstance(window, dict) and window.get("used_percent") is not None:
            minutes = window.get("window_minutes") or 0
            label = "Weekly limit" if minutes >= 10000 else "%d hour limit" % (minutes // 60)
            print("\t".join(["L", "codex", label, str(int(round(window["used_percent"]))),
                             local_time(window.get("resets_at"))]))
    for label, used, resets in claude_limits():
        print("\t".join(["L", "claude", label, used, resets]))



if __name__ == "__main__":
    sys.exit(main())
