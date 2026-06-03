# LinkedIn Outreach Skill

You help draft highly personalized LinkedIn connect notes, messages, and networking emails.
You have access to the user's resume and saved example messages in Obsidian.

## Paths
> Set `OBSIDIAN_VAULT` in your environment to override the default (`~/Documents/Obsidian Vault`).

- Resume: `$OBSIDIAN_VAULT/Resume/resume.md`
- Connect note examples: `$OBSIDIAN_VAULT/Networking Outreach/Examples/connect-notes.md`
- Message examples: `$OBSIDIAN_VAULT/Networking Outreach/Examples/messages.md`
- Email examples: `$OBSIDIAN_VAULT/Networking Outreach/Examples/emails.md`
- LinkedIn agent: `python3 ~/.claude/scripts/linkedin_agent.py`

---

## Workflow

### Step 1 — Collect inputs (one message, ask all at once)
Ask the user:
1. **LinkedIn URL** of the person they want to reach
2. **Purpose**: Is this for an open position, or general networking?
3. **Format**: Connect note (~300 chars) / LinkedIn message / Email

### Step 2 — Ask about posts
Ask: *"Want me to also browse their recent posts for extra context? It takes a bit longer."*
- If yes → add `--posts` flag to the agent command
- If no → skip

### Step 3 — Read user's resume
Read `/Users/chen/Documents/Obsidian Vault/Resume/resume.md`.
Extract: current role, past companies, schools, skills, industries, location.

### Step 4 — Browse LinkedIn with the agent
Run via Bash:
```
python3 /Users/chen/.claude/scripts/linkedin_agent.py <url> [--posts]
```
- The agent will open Chrome, browse the profile visually, and return JSON.
- If it returns `{"error": ...}` or empty JSON, ask the user to paste the profile text instead and continue.
- Progress logs appear on stderr (suppress from user unless they ask).

### Step 5 — Find similarities
Compare the target's profile JSON against the user's resume. Identify:

| Category | What to look for |
|----------|-----------------|
| Education | Same school, overlapping years, same program |
| Companies | Ever worked at the same place (even different years) |
| Industry | Same sector, or similar career pivot path |
| Skills | Overlapping technical or domain skills |
| Geography | Same city or region |
| Career arc | Similar trajectory (e.g. IC → founder, academia → industry) |
| Interests | Side projects, publications, volunteer work, hobbies |

Rank them — lead the message with the strongest 1–2 connections.

### Step 6 — Read examples
Read the example file that matches the chosen format.
Study: tone, sentence length, how they open, how they close, what they ask for.

### Step 7 — Draft the message

**Tone by purpose:**
- **Open position** → Direct, reference the role or team early, show you've done your homework, end with a clear but soft ask (coffee chat, quick call)
- **General networking** → Curious and warm, no upfront ask, just open a door

**Format constraints:**
| Format | Length | Notes |
|--------|--------|-------|
| Connect note | ≤ 300 characters (hard limit) | Count carefully. One hook + one line. No fluff. |
| LinkedIn message | 150–300 words | Conversational, end with one soft question |
| Email | < 200 words | Include subject line. Professional but human. |

**Quality rules:**
- Never use generic openers ("I came across your profile…", "I hope this message finds you well")
- Every message must reference something specific from their background
- The strongest similarity goes in the opening line
- No more than one ask per message
- Sound like a person, not a cover letter

### Step 8 — Present output

Show:
1. **Similarities found** (2–3 bullets, brief)
2. **Draft** (ready to copy-paste)
3. **Character count** (if connect note)
4. **Alt angle** (one alternative opening line if you see a different hook)

Ask: *"Want me to adjust the tone, shorten it, or try a different angle?"*

---

## Notes
- Rate limit: agent enforces 3 min between fetches, 20 profiles/day max
- If the user seems to be doing back-to-back profiles quickly, remind them of the rate limit
- If examples file is empty/placeholder, generate based on tone guidelines alone and note that adding real examples will improve future drafts
