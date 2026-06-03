#!/usr/bin/env python3
"""
LinkedIn Batch Outreach Processor
Reads LinkedIn URLs from the Obsidian queue file, scrapes each profile,
generates personalized drafts, appends results to the output file,
and removes processed URLs from the queue.

Usage:
  python3 linkedin_batch.py [--no-rate-limit]
"""

import anthropic
import json
import re
import sys
import time
import argparse
from datetime import date
from pathlib import Path

# ── Paths (override via env vars) ─────────────────────────────────────────────
import os
VAULT         = Path(os.environ.get("OBSIDIAN_VAULT", str(Path.home() / "Documents/Obsidian Vault")))
QUEUE_FILE    = VAULT / "Networking Outreach/outreach-queue.md"
OUTPUT_FILE   = VAULT / "Networking Outreach/outreach-drafts.md"
RESUME_FILE   = VAULT / "Resume/resume.md"
EXAMPLES_DIR  = VAULT / "Networking Outreach/Examples"
AGENT_DIR     = Path(os.environ.get("LINKEDIN_AGENT_DIR", str(Path.home() / ".claude/scripts")))
USER_NAME     = os.environ.get("LINKEDIN_USER_NAME", "the user")
MODEL         = "claude-sonnet-4-6"
# ──────────────────────────────────────────────────────────────────────────────

sys.path.insert(0, str(AGENT_DIR))
from linkedin_agent import run_agent, check_rate_limit, update_rate_limit

SECTION_MAP = {
    "connect": ["connect note", "connect notes", "connect"],
    "message": ["linkedin message", "linkedin messages", "message", "messages"],
    "email":   ["email", "emails"],
}

FORMAT_SPEC = {
    "connect": "Connect note: ≤300 characters (hard limit). One hook + one soft ask. No fluff.",
    "message": "LinkedIn message: 150–300 words. Conversational. End with one soft question.",
    "email":   "Email: under 200 words. Include a subject line. Professional but human.",
}

FORMAT_LABEL = {
    "connect": "Connect Note",
    "message": "LinkedIn Message",
    "email":   "Email",
}


# ── Queue parsing ─────────────────────────────────────────────────────────────

def parse_queue() -> dict[str, list[str]]:
    text = QUEUE_FILE.read_text()
    result: dict[str, list[str]] = {"connect": [], "message": [], "email": []}
    current = None

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip().lower()
            current = next(
                (fmt for fmt, aliases in SECTION_MAP.items() if any(a in heading for a in aliases)),
                None,
            )
        elif current and stripped.startswith("-"):
            url = stripped.lstrip("-").strip()
            if "linkedin.com/in/" in url:
                result[current].append(url)

    return result


def clear_processed(processed: dict[str, list[str]]):
    text = QUEUE_FILE.read_text()
    for urls in processed.values():
        for url in urls:
            text = re.sub(
                rf"^[ \t]*-[ \t]*{re.escape(url)}[ \t]*\n?", "",
                text, flags=re.MULTILINE,
            )
    QUEUE_FILE.write_text(text)


# ── Draft generation ──────────────────────────────────────────────────────────

def generate_draft(profile: dict, fmt: str, resume: str, examples: str) -> dict:
    client = anthropic.Anthropic()

    prompt = f"""You are drafting a personalized LinkedIn outreach message on behalf of {USER_NAME}.

== CHEN'S RESUME ==
{resume}

== TARGET'S LINKEDIN PROFILE ==
{json.dumps(profile, indent=2)}

== FORMAT REQUIREMENT ==
{FORMAT_SPEC[fmt]}

== EXAMPLE MESSAGES (study tone, opener style, closer) ==
{examples if examples.strip() else "No examples provided — follow tone guidelines."}

== RULES ==
- Never open with "I came across your profile", "I hope this finds you well", or any generic phrase.
- Lead with the strongest 1–2 similarities between Chen and the target.
- Reference something specific from their background.
- One ask maximum. Sound like a person, not a cover letter.
- For emails: write the subject line on the first line as "Subject: ..."

Output EXACTLY this JSON and nothing else:
{{
  "similarities": ["strongest first", "second", "third"],
  "draft": "the full message text",
  "alt_opening": "one alternative opening line using a different angle",
  "char_count": 0
}}

For connect notes set char_count to character count of draft.
For messages/emails set char_count to word count of draft."""

    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )

    text = response.content[0].text
    start, end = text.find("{"), text.rfind("}") + 1
    if start != -1 and end > start:
        data = json.loads(text[start:end])
        if fmt == "connect":
            data["char_count"] = len(data.get("draft", ""))
        return data
    return {"similarities": [], "draft": text, "alt_opening": "", "char_count": 0}


# ── Output formatting ─────────────────────────────────────────────────────────

def format_block(profile: dict, draft: dict, fmt: str, url: str) -> str:
    name     = profile.get("name", url)
    headline = profile.get("headline", "")
    location = profile.get("location", "")
    today    = str(date.today())
    label    = FORMAT_LABEL[fmt]
    count    = draft.get("char_count", 0)
    unit     = "chars" if fmt == "connect" else "words"

    meta = " · ".join(filter(None, [headline, location]))
    similarities = "\n".join(f"- {s}" for s in draft.get("similarities", []))

    draft_text = draft.get("draft", "").replace("\n", "\n> ")
    alt        = draft.get("alt_opening", "")

    return f"""---

## {name} — {label}
*{meta}*
[{url}]({url})
*Generated: {today}*

**Similarities:**
{similarities}

**Draft** *({count} {unit}):*
> {draft_text}

**Alt opening:**
> {alt}

"""


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-rate-limit", action="store_true")
    args = parser.parse_args()

    queue = parse_queue()
    all_items = [(fmt, url) for fmt, urls in queue.items() for url in urls]
    total = len(all_items)

    if total == 0:
        print(f"Queue is empty. Add URLs to:\n  {QUEUE_FILE}")
        return

    print(f"Processing {total} profile(s)...\n")

    resume   = RESUME_FILE.read_text() if RESUME_FILE.exists() else ""
    examples = {
        fmt: (EXAMPLES_DIR / fname).read_text() if (EXAMPLES_DIR / fname).exists() else ""
        for fmt, fname in [("connect", "connect-notes.md"), ("message", "messages.md"), ("email", "emails.md")]
    }

    blocks: list[str] = []
    processed: dict[str, list[str]] = {"connect": [], "message": [], "email": []}

    for i, (fmt, url) in enumerate(all_items):
        print(f"[{i+1}/{total}] {url}")

        if not args.no_rate_limit:
            check_rate_limit()

        print("  → scraping...")
        try:
            profile = run_agent(url, fetch_posts=False)
            update_rate_limit()
        except Exception as e:
            print(f"  ✗ scrape failed: {e}")
            continue

        if not profile or "error" in profile:
            print(f"  ✗ no profile data returned")
            continue

        print(f"  → {profile.get('name', '?')} — generating draft...")
        try:
            draft = generate_draft(profile, fmt, resume, examples[fmt])
        except Exception as e:
            print(f"  ✗ draft failed: {e}")
            continue

        blocks.append(format_block(profile, draft, fmt, url))
        processed[fmt].append(url)
        print(f"  ✓ done")

        if i < total - 1 and not args.no_rate_limit:
            print(f"  ⏳ waiting 3 min before next fetch...")
            time.sleep(180)

    if not blocks:
        print("\nNo drafts generated.")
        return

    header = "# Outreach Drafts\n\n" if not OUTPUT_FILE.exists() or OUTPUT_FILE.stat().st_size == 0 else ""
    with open(OUTPUT_FILE, "a") as f:
        f.write(header + "\n".join(blocks))

    n = sum(len(v) for v in processed.values())
    clear_processed(processed)

    print(f"\n✓ {len(blocks)} draft(s) written to:\n  {OUTPUT_FILE}")
    print(f"✓ {n} URL(s) cleared from queue.")


if __name__ == "__main__":
    main()
