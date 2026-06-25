# Workflow: Newsletter Automation

## Objective
Given a topic (and optionally audience, tone, recipient override), produce a fully written, visually polished newsletter with AI-generated infographics and deliver it via Gmail. Log the send to Google Sheets.

## Required Inputs
| Input | Required | Default |
|-------|----------|---------|
| `topic` | Yes | — |
| `audience` | No | "general professionals" |
| `tone` | No | "informative and engaging" |
| `recipients` | No | read from `config/recipients.json` |
| `subject_line` | No | present 5 options and ask |

## Config Files
| File | Purpose |
|------|---------|
| `config/newsletter_style.json` | Brand spec: colors, fonts, logo, footer text |
| `config/recipients.json` | Default `to`/`cc`/`bcc` distribution list |

## Tools
| Tool | Purpose |
|------|---------|
| `tools/research.py` | Perplexity sonar-pro → structured research JSON |
| `tools/generate_infographic.py` | Kie.ai Nanobanana Pro → PNG + base64 sidecar |
| `tools/assemble_html.py` | Claude content + branded HTML (preview + email) |
| `tools/send_via_gmail.py` | Gmail API delivery with CID-embedded images |
| `tools/archive_to_sheets.py` | Append log row to Google Sheets |

---

## Steps

### Step 1 — Research
```bash
python tools/research.py "<topic>" > .tmp/newsletters/<slug>_research.json
```
Saves research to `.tmp/newsletters/<slug>_research.json`.

**Check:** Confirm `key_points`, `stats_and_data`, and `image_prompts` are populated.
If thin, retry with a more specific topic or increase `recency_days` (3rd arg, default 30).

---

### Step 2 — Generate Infographics
Use the `image_prompts` from the research JSON (3 items). Run each:
```bash
python tools/generate_infographic.py "<image_prompt_0>" ".tmp/newsletters/images/<slug>/image_0.png"
python tools/generate_infographic.py "<image_prompt_1>" ".tmp/newsletters/images/<slug>/image_1.png"
python tools/generate_infographic.py "<image_prompt_2>" ".tmp/newsletters/images/<slug>/image_2.png"
```
Each call polls Kie.ai until complete (up to 6 min). Writes PNG + `.b64` sidecar.

**Error handling:** If a generation fails, retry once with a more specific/photorealistic prompt. If it fails again, skip — `assemble_html.py` renders gracefully without it.

---

### Step 3 — Assemble HTML
```bash
python tools/assemble_html.py "<topic>" ".tmp/newsletters/<slug>_research.json" \
  ".tmp/newsletters/images/<slug>/image_0.png" \
  ".tmp/newsletters/images/<slug>/image_1.png" \
  ".tmp/newsletters/images/<slug>/image_2.png"
```
Reads brand style from `config/newsletter_style.json`.
Calls Claude to write all content (sections, subject lines, takeaways, CTA, plain text).
Outputs:
- `.tmp/newsletters/<slug>_preview.html` — open in browser to review
- `.tmp/newsletters/<slug>_email.html` — Gmail-ready (cid: image references)
- `.tmp/newsletters/<slug>_content.json` — full content JSON
- `.tmp/newsletters/<slug>_plain.txt` — plain text fallback

**Present to user:** 5 subject line options. Ask which to use. If no response, use option 1.
**Tell user:** Preview file path so they can open it in a browser before sending.

---

### Step 4 — Send via Gmail
Load recipients from `config/recipients.json` (or use the provided override).
```bash
python tools/send_via_gmail.py \
  "<chosen_subject_line>" \
  ".tmp/newsletters/<slug>_email.html" \
  ".tmp/newsletters/<slug>_plain.txt" \
  "<recipient@example.com>" \
  ".tmp/newsletters/images/<slug>"
```
Sends from the authenticated Google account with CID-embedded images.

**First-time OAuth note:** If `token.json` is missing the `gmail.send` scope, the script opens a browser for re-authorization. Happens only once.

---

### Step 5 — Archive to Sheets
```bash
python tools/archive_to_sheets.py \
  "<topic>" \
  "<chosen_subject_line>" \
  "<comma,separated,recipients>" \
  ".tmp/newsletters/<slug>_preview.html" \
  "sent"
```
Appends a log row to the Google Sheet defined by `NEWSLETTER_SHEET_ID` in `.env`.

**First-time setup:** Run `python tools/archive_to_sheets.py --setup` once to write column headers.

---

## Edge Cases

| Issue | Fix |
|-------|-----|
| Perplexity returns thin research | Retry with more specific topic; add `recency_days=90` as 3rd arg |
| Kie.ai generation fails | Retry with more photorealistic prompt; skip if persistent |
| Gmail OAuth fails | Delete `token.json`, re-run any send tool to trigger fresh OAuth |
| JSON parse error from Claude | Check for truncation; increase `max_tokens` in `assemble_html.py` |
| Sheets ID not set | Add `NEWSLETTER_SHEET_ID` to `.env` |

---

## Output Files (`.tmp/newsletters/`)
```
<slug>_research.json             Perplexity research
<slug>_content.json              Full newsletter content + metadata
<slug>_preview.html              Browser preview (data URI images)
<slug>_email.html                Gmail-ready (cid: image references)
<slug>_plain.txt                 Plain text fallback
images/<slug>/image_0.png        AI infographic 0
images/<slug>/image_0.png.b64    Base64 sidecar
images/<slug>/image_1.png
images/<slug>/image_2.png
```

## Setup Checklist (one-time)
1. Add `ANTHROPIC_API_KEY` to `.env`
2. Add `PERPLEXITY_API_KEY` to `.env`
3. Add `KIE_API_KEY` to `.env` (from kie.ai/api-key)
4. Add `NEWSLETTER_SHEET_ID` to `.env` (Google Sheets URL → the long ID in the middle)
5. Fill `config/recipients.json` with default recipient addresses
6. Place `credentials.json` in project root (from Google Cloud Console)
7. Delete `token.json` if it exists; re-run a Google tool to authorize with all scopes
8. Run `python tools/archive_to_sheets.py --setup` to write sheet headers
