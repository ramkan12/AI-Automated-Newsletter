# Newsletter Automation

Automated newsletter pipeline built on the WAT framework (Workflows, Agents, Tools). Give Claude a topic — it researches, writes, designs, generates AI infographics, and delivers a polished HTML email to your recipient list via Gmail. Zero manual steps.

## How it works

```
Topic → Research → Content + Style → AI Images → HTML Email → Gmail Delivery
```

| Step | Tool | Service |
|------|------|---------|
| Research | `tools/research.py` | Perplexity sonar-pro |
| AI Infographics | `tools/generate_infographic.py` | Kie.ai Nanobanana Pro |
| Content + HTML | `tools/assemble_html.py` | Claude (Anthropic) |
| Email Delivery | `tools/send_via_gmail.py` | Gmail API |
| Archive Log | `tools/archive_to_sheets.py` | Google Sheets |

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Add API keys to `.env`
```
ANTHROPIC_API_KEY=        # console.anthropic.com
PERPLEXITY_API_KEY=       # perplexity.ai
KIE_API_KEY=              # kie.ai/api-key
NEWSLETTER_SHEET_ID=      # Google Sheets URL → the ID between /d/ and /edit
```

### 3. Google OAuth (Gmail + Sheets)
- Download `credentials.json` from Google Cloud Console (APIs & Services → Credentials → OAuth 2.0 Client ID → Desktop app)
- Place it in the project root
- Enable the **Gmail API** and **Google Sheets API** in your Cloud project
- Add yourself as a test user under APIs & Services → OAuth consent screen → Audience → Test users
- On first run, a browser window will open to authorize — approve it and `token.json` is saved automatically

### 4. Configure recipients
Edit `config/recipients.json`:
```json
{
  "to": ["you@gmail.com", "reader@gmail.com"],
  "cc": [],
  "bcc": []
}
```

### 5. Configure brand style
Edit `config/newsletter_style.json` to set your brand name, colors, fonts, and logo URL. Claude uses this as the visual anchor for every newsletter.

### 6. Set up the archive sheet (optional)
```bash
python tools/archive_to_sheets.py --setup
```
This writes column headers to your Google Sheet.

## Usage

Just tell Claude a topic in conversation and it runs the full pipeline. You'll be shown 5 subject line options and a browser preview before sending.

To run steps manually:
```bash
# 1. Research
python tools/research.py "your topic" > .tmp/research.json

# 2. Generate infographics (one per image prompt from research)
python tools/generate_infographic.py "image prompt" ".tmp/image_0.png"

# 3. Assemble HTML
python tools/assemble_html.py "your topic" .tmp/research.json .tmp/image_0.png

# 4. Send
python tools/send_via_gmail.py "Subject line" ".tmp/slug_email.html" ".tmp/slug_plain.txt" "recipient@gmail.com" ".tmp/images/"

# 5. Archive
python tools/archive_to_sheets.py "topic" "subject" "recipient@gmail.com" ".tmp/slug_preview.html"
```

## Project structure

```
config/
  newsletter_style.json   Brand spec: colors, fonts, logo
  recipients.json         Default distribution list

tools/
  research.py             Perplexity API → structured research JSON
  generate_infographic.py Kie.ai Nanobanana Pro → PNG infographics
  assemble_html.py        Claude → newsletter content + branded HTML
  send_via_gmail.py       Gmail API delivery with embedded images
  archive_to_sheets.py    Google Sheets newsletter log

workflows/
  newsletter_automation.md  Master SOP with edge cases

.tmp/newsletters/           Generated outputs (gitignored, regenerated each run)
```

## Automated scheduling with Modal

The pipeline runs on a cloud schedule via [Modal](https://modal.com) — no server required, billed only for the seconds it actually runs (~$0.01–0.02 per newsletter).

### How it's deployed

`modal_app.py` wraps the full pipeline in a single Modal function with:
- **Weekly cron** — runs every Monday at 9:00 AM UTC automatically
- **Web trigger** — fire a run from any browser without opening a terminal

### One-time Modal setup

**1. Install Modal and authenticate**
```bash
pip install modal
modal token new
```

**2. Generate Google OAuth token** (opens browser once)
```bash
python tools/archive_to_sheets.py --setup
```

**3. Create two secrets in the [Modal Dashboard](https://modal.com/secrets)**

Secret `newsletter-api-keys`:
| Key | Source |
|-----|--------|
| `ANTHROPIC_API_KEY` | from `.env` |
| `PERPLEXITY_API_KEY` | from `.env` |
| `KIE_API_KEY` | from `.env` |
| `NEWSLETTER_SHEET_ID` | from `.env` |

Secret `newsletter-google-oauth`:
| Key | Source |
|-----|--------|
| `GOOGLE_CREDENTIALS_JSON` | paste contents of `credentials.json` |
| `GOOGLE_TOKEN_JSON` | paste contents of `token.json` |

**4. Deploy**
```bash
modal deploy modal_app.py
```

### Triggering a run

**From the browser** — bookmark this URL and edit the topic in the address bar:
```
https://ramkan12--newsletter-automation-trigger.modal.run?topic=The future of healthcare AI
```
Returns `{"status":"started","topic":"..."}` immediately; pipeline runs in the background.

**From the terminal** — blocks until complete, shows live logs:
```bash
modal run modal_app.py --topic "The future of healthcare AI"
```

**Changing the weekly topic** — edit `config/scheduled_topic.json`, then redeploy:
```bash
modal deploy modal_app.py
```

**View logs and run history:** [Modal Dashboard](https://modal.com/apps/ramkan12/main/deployed/newsletter-automation)

### Token refresh
Google refresh tokens stay valid as long as the app runs at least once every 6 months. If a token ever expires, re-run `python tools/archive_to_sheets.py --setup`, copy the new `token.json` contents into the `GOOGLE_TOKEN_JSON` secret in the Modal Dashboard, and redeploy.

---

## Architecture

Built on the **WAT framework** — Workflows define the process, the Agent (Claude) orchestrates, and Tools execute deterministically. Probabilistic AI handles writing and reasoning; deterministic Python scripts handle API calls, file I/O, and delivery. This separation keeps each step reliable and debuggable independently.
