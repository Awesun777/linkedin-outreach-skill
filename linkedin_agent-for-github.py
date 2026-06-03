#!/usr/bin/env python3
"""
LinkedIn Chrome Agent
Browses LinkedIn using your existing Chrome session via AppleScript + DOM extraction.
No computer use API needed — works exactly like a browser extension.

Usage:
  python3 linkedin_agent.py <linkedin-url> [--posts] [--no-rate-limit]

Output: JSON to stdout, progress to stderr
"""

import anthropic
import json
import time
import subprocess
import sys
import argparse
from pathlib import Path
from datetime import date

# ── Config ────────────────────────────────────────────────────────────────────
MIN_SECONDS  = 180
MAX_PER_DAY  = 20
RATE_FILE    = Path.home() / ".claude/scripts/.linkedin_rate.json"
JS_TMP       = "/tmp/li_exec.js"
MODEL        = "claude-sonnet-4-6"
# ──────────────────────────────────────────────────────────────────────────────


# ── Rate limiting ─────────────────────────────────────────────────────────────

def _load_rate() -> dict:
    if RATE_FILE.exists():
        try:
            return json.loads(RATE_FILE.read_text())
        except Exception:
            pass
    return {"last_fetch": 0, "daily": {"date": "", "count": 0}}


def _save_rate(data: dict):
    RATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    RATE_FILE.write_text(json.dumps(data))


def check_rate_limit(skip: bool = False):
    if skip:
        return
    data = _load_rate()
    elapsed = time.time() - data.get("last_fetch", 0)
    if elapsed < MIN_SECONDS:
        wait = int(MIN_SECONDS - elapsed)
        sys.stderr.write(f"[rate-limit] Wait {wait}s before next fetch.\n")
        sys.exit(1)
    today = str(date.today())
    daily = data.get("daily", {"date": "", "count": 0})
    if daily.get("date") == today and daily.get("count", 0) >= MAX_PER_DAY:
        sys.stderr.write(f"[rate-limit] Daily cap of {MAX_PER_DAY} profiles reached.\n")
        sys.exit(1)


def update_rate_limit():
    data = _load_rate()
    today = str(date.today())
    daily = data.get("daily", {"date": "", "count": 0})
    if daily.get("date") != today:
        daily = {"date": today, "count": 0}
    daily["count"] += 1
    data["last_fetch"] = time.time()
    data["daily"] = daily
    _save_rate(data)


# ── Chrome control via AppleScript ───────────────────────────────────────────

def _run_js(js: str) -> str:
    """Execute JS in the active Chrome tab via a temp file to avoid escaping issues."""
    Path(JS_TMP).write_text(js)
    script = f'''tell application "Google Chrome"
    set jsCode to do shell script "cat {JS_TMP}"
    set result to execute active tab of front window javascript jsCode
    return result as string
end tell'''
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return result.stdout.strip()


def navigate(url: str):
    script = f'''tell application "Google Chrome"
    activate
    if (count of windows) = 0 then make new window
    set URL of active tab of front window to "{url}"
end tell'''
    subprocess.run(["osascript", "-e", script], capture_output=True)


def wait_for_load(timeout: int = 10):
    for _ in range(timeout * 2):
        if _run_js("document.readyState") == "complete":
            return
        time.sleep(0.5)


def _key(code: str):
    subprocess.run(["osascript", "-e", f'tell application "System Events" to {code}'], capture_output=True)


def scroll_through_page():
    """Scroll using OS-level Page Down keystrokes so LinkedIn's custom container actually scrolls."""
    sys.stderr.write("[chrome] Scrolling through profile...\n")
    subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to activate'], capture_output=True)
    time.sleep(0.5)
    # Click center of page to ensure keyboard focus lands in the scroll container
    subprocess.run(["cliclick", "c:756,450"], capture_output=True)
    time.sleep(0.3)
    for _ in range(15):
        _key("key code 121")  # Page Down
        time.sleep(0.8)
    time.sleep(1.5)
    _key("key code 115 using command down")  # Cmd+Home → scroll back to top
    time.sleep(0.5)


def expand_collapsed():
    """Click all 'see more' / 'show more' buttons to expand truncated sections."""
    js = """(function() {
    var clicked = 0;
    document.querySelectorAll('button, span').forEach(function(el) {
        var t = (el.innerText || '').trim().toLowerCase();
        if (t === 'see more' || t === '…see more' || t === 'show more') {
            el.click();
            clicked++;
        }
    });
    return clicked;
})();"""
    count = _run_js(js)
    sys.stderr.write(f"[chrome] Expanded {count} collapsed section(s).\n")
    time.sleep(0.5)


def get_page_text() -> str:
    return _run_js("document.body.innerText")


def get_current_url() -> str:
    return _run_js("window.location.href")


def get_posts_text() -> str:
    """Navigate to the activity page and extract recent post text."""
    base = get_current_url().rstrip("/")
    if "/in/" not in base:
        return ""
    activity_url = base + "/recent-activity/all/"
    sys.stderr.write(f"[chrome] Fetching posts from {activity_url}\n")
    navigate(activity_url)
    time.sleep(3)
    wait_for_load()
    subprocess.run(["cliclick", "c:756,450"], capture_output=True)
    time.sleep(0.3)
    for _ in range(8):
        _key("key code 121")  # Page Down
        time.sleep(0.8)
    time.sleep(1)
    return _run_js("document.body.innerText")


# ── Claude parsing ────────────────────────────────────────────────────────────

def parse_profile(page_text: str, posts_text: str = "") -> dict:
    client = anthropic.Anthropic()

    posts_block = (
        f"\n\n== RECENT ACTIVITY ==\n{posts_text[:3000]}" if posts_text else ""
    )

    prompt = f"""Extract structured LinkedIn profile data from the raw page text below.

Output EXACTLY this JSON and nothing else:
{{
  "name": "...",
  "headline": "...",
  "location": "...",
  "about": "...",
  "experience": [
    {{"title": "...", "company": "...", "dates": "..."}}
  ],
  "education": [
    {{"school": "...", "degree": "..."}}
  ],
  "skills": ["..."],
  "posts": ["first 400 chars of each recent post, up to 5 — empty list if none"]
}}

== PAGE TEXT ==
{page_text[:8000]}{posts_block}"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )

    text = response.content[0].text
    start = text.find("{")
    end = text.rfind("}") + 1
    if start != -1 and end > start:
        return json.loads(text[start:end])
    sys.stderr.write("[agent] Could not parse JSON from Claude response.\n")
    return {}


# ── Agent ─────────────────────────────────────────────────────────────────────

def run_agent(url: str, fetch_posts: bool) -> dict:
    sys.stderr.write(f"[agent] Navigating to {url}\n")
    navigate(url)
    time.sleep(4)
    wait_for_load()

    scroll_through_page()
    expand_collapsed()
    time.sleep(1)

    sys.stderr.write("[agent] Extracting profile text...\n")
    page_text = get_page_text()

    posts_text = get_posts_text() if fetch_posts else ""

    sys.stderr.write("[agent] Parsing with Claude...\n")
    return parse_profile(page_text, posts_text)


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="LinkedIn Chrome Agent")
    parser.add_argument("url", help="LinkedIn profile URL")
    parser.add_argument("--posts", action="store_true", help="Also fetch recent posts")
    parser.add_argument("--no-rate-limit", action="store_true", help="Skip rate limit check")
    args = parser.parse_args()

    check_rate_limit(skip=args.no_rate_limit)
    update_rate_limit()

    try:
        data = run_agent(args.url, fetch_posts=args.posts)
        print(json.dumps(data, indent=2, ensure_ascii=False))
    except Exception as e:
        sys.stderr.write(f"[error] {e}\n")
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
