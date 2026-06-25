#!/usr/bin/env python3
"""
assemble_html.py
Claude generates newsletter content from research, then assembles two HTML files:
  - <slug>_preview.html  — browser preview (base64 data URI images)
  - <slug>_email.html    — Gmail-ready (cid: image references)
Reads brand spec from config/newsletter_style.json.
"""
import os
import sys
import json
import base64
import re
import anthropic
from dotenv import load_dotenv

load_dotenv()

STYLE_CONFIG = os.path.join(os.path.dirname(__file__), "..", "config", "newsletter_style.json")


def _load_style() -> dict:
    with open(STYLE_CONFIG) as f:
        return json.load(f)


def _css_font(name: str) -> str:
    return f"'{name}', sans-serif"


def _google_font_url(heading: str, body: str) -> str:
    def enc(n):
        return n.replace(" ", "+")
    return (
        f"https://fonts.googleapis.com/css2?family={enc(heading)}:wght@400;700"
        f"&family={enc(body)}:wght@400;500&display=swap"
    )


def _slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s-]+", "-", text).strip("-")
    return text[:50]


# ─── Content generation ───────────────────────────────────────────────────────

def generate_content(
    topic: str,
    research: dict,
    style: dict,
    audience: str = "general professionals",
    tone: str = "informative and engaging",
) -> dict:
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    prompt = f"""You are a world-class newsletter writer. Using the research below, write a complete newsletter that fits the brand style.

Topic: {topic}
Audience: {audience}
Tone: {tone}

Brand Style:
- Brand name: {style.get("brand_name", "Newsletter")}
- Primary color: {style.get("primary_color")}
- Accent color: {style.get("accent_color")}
- Heading font: {style.get("heading_font")}
- Body font: {style.get("body_font")}

Research:
{json.dumps(research, indent=2)}

Return ONLY a valid JSON object with these exact fields:
{{
  "subject_lines": [
    "Option 1 — curiosity hook",
    "Option 2 — stat or data lead",
    "Option 3 — bold claim",
    "Option 4 — question format",
    "Option 5 — direct value"
  ],
  "preview_text": "1-2 sentences shown in email client before opening",
  "headline": "Newsletter main headline — punchy and specific",
  "intro": "Opening 2-3 sentences that immediately hook the reader",
  "sections": [
    {{
      "title": "Section heading",
      "body": "Full section body — 2-4 paragraphs, specific, draws from research",
      "image_prompt": "Specific, cinematic image description for AI generation: scene, lighting, composition, color palette, style"
    }}
  ],
  "key_takeaways": ["Takeaway 1", "Takeaway 2", "Takeaway 3", "Takeaway 4", "Takeaway 5"],
  "cta": {{
    "text": "1-2 sentence call to action",
    "label": "Button label (2-4 words)"
  }},
  "plain_text": "Full plain-text version of the newsletter, readable without HTML"
}}

Rules:
- sections: exactly 3, each with a distinct angle
- All content must draw from the provided research — no invented facts
- image_prompt must be specific enough to generate a great AI image
- Return ONLY valid JSON"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=8192,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text
    if "```" in raw:
        for part in raw.split("```"):
            stripped = part.strip().lstrip("json").strip()
            if stripped.startswith("{"):
                raw = stripped
                break

    return json.loads(raw.strip())


# ─── HTML rendering ───────────────────────────────────────────────────────────

def _image_src(images: list[bytes], index: int, mode: str) -> str:
    if index >= len(images) or not images[index]:
        return ""
    if mode == "preview":
        b64 = base64.b64encode(images[index]).decode()
        return f"data:image/png;base64,{b64}"
    return f"cid:image_{index}"


def render_html(content: dict, style: dict, images: list[bytes], mode: str = "preview") -> str:
    primary = style["primary_color"]
    accent = style["accent_color"]
    bg = style["background_color"]
    text_color = style["text_color"]
    h_font = style["heading_font"]
    b_font = style["body_font"]
    brand = style.get("brand_name", "Newsletter")
    logo_url = style.get("logo_url", "")
    footer_text = style.get("footer_text", "You received this newsletter.")
    unsub_url = style.get("unsubscribe_url", "#")
    font_url = _google_font_url(h_font, b_font)

    logo_html = (
        f'<img src="{logo_url}" alt="{brand}" style="max-height:48px;margin-bottom:16px;">'
        if logo_url else
        f'<p style="margin:0 0 8px 0;font-family:{_css_font(b_font)};font-size:13px;font-weight:600;'
        f'letter-spacing:3px;text-transform:uppercase;color:rgba(255,255,255,0.6);">{brand}</p>'
    )

    sections_html = ""
    for i, section in enumerate(content.get("sections", [])):
        src = _image_src(images, i, mode)
        img_tag = (
            f'<img src="{src}" alt="{section.get("title","")}" '
            f'style="width:100%;max-width:560px;height:auto;border-radius:8px;'
            f'margin:20px 0;display:block;">'
            if src else ""
        )
        paras = "".join(
            f'<p style="margin:0 0 16px 0;line-height:1.75;font-size:16px;color:{text_color};">'
            f'{p.strip()}</p>'
            for p in section.get("body", "").split("\n\n") if p.strip()
        )
        sections_html += f"""
        <tr>
          <td style="padding:32px 40px 0 40px;">
            <h2 style="margin:0 0 12px 0;font-family:{_css_font(h_font)};font-size:22px;font-weight:700;color:{primary};">{section.get("title","")}</h2>
            {img_tag}
            {paras}
          </td>
        </tr>"""

    takeaways = "".join(
        f'<li style="margin-bottom:10px;line-height:1.65;font-size:15px;color:{text_color};">{t}</li>'
        for t in content.get("key_takeaways", [])
    )

    cta = content.get("cta", {})

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>{content.get("headline","Newsletter")}</title>
  <link href="{font_url}" rel="stylesheet">
  <style>
    body{{margin:0;padding:0;background:{bg};-webkit-text-size-adjust:100%;}}
    table{{border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt;}}
    img{{border:0;outline:none;-ms-interpolation-mode:bicubic;}}
    @media only screen and (max-width:620px){{
      .wrap{{width:100%!important;}}
      .pad{{padding:24px 20px 0 20px!important;}}
      h1{{font-size:26px!important;}}
    }}
  </style>
</head>
<body style="margin:0;padding:0;background:{bg};">
  <!-- Preview text -->
  <div style="display:none;max-height:0;overflow:hidden;">{content.get("preview_text","")}&nbsp;&#847;&nbsp;&#847;&nbsp;&#847;</div>

  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{bg};">
    <tr><td align="center" style="padding:24px 12px;">

      <table class="wrap" role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"
        style="max-width:600px;width:100%;background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">

        <!-- Header -->
        <tr>
          <td style="background:{primary};padding:40px 40px 36px 40px;text-align:center;">
            {logo_html}
            <h1 style="margin:0;font-family:{_css_font(h_font)};font-size:32px;font-weight:700;line-height:1.25;color:#ffffff;">{content.get("headline","")}</h1>
          </td>
        </tr>

        <!-- Intro -->
        <tr>
          <td class="pad" style="padding:32px 40px 0 40px;border-left:4px solid {accent};">
            <p style="margin:0;font-family:{_css_font(b_font)};font-size:17px;line-height:1.75;color:{text_color};">{content.get("intro","")}</p>
          </td>
        </tr>

        <tr><td style="padding:24px 40px 0 40px;"><hr style="border:none;border-top:1px solid #e8e8e8;margin:0;"></td></tr>

        <!-- Sections -->
        {sections_html}

        <tr><td style="padding:32px 40px 0 40px;"><hr style="border:none;border-top:1px solid #e8e8e8;margin:0;"></td></tr>

        <!-- Key Takeaways -->
        <tr>
          <td style="padding:32px 40px 0 40px;">
            <h2 style="margin:0 0 16px 0;font-family:{_css_font(h_font)};font-size:20px;font-weight:700;color:{primary};">Key Takeaways</h2>
            <ul style="margin:0;padding-left:20px;font-family:{_css_font(b_font)};">{takeaways}</ul>
          </td>
        </tr>

        <!-- CTA -->
        <tr>
          <td style="padding:32px 40px 40px 40px;text-align:center;">
            <p style="margin:0 0 24px 0;font-family:{_css_font(b_font)};font-size:15px;line-height:1.6;color:#666;">{cta.get("text","")}</p>
            <a href="#" style="display:inline-block;padding:14px 32px;background:{primary};color:#fff;font-family:{_css_font(b_font)};font-size:15px;font-weight:600;text-decoration:none;border-radius:6px;">{cta.get("label","Read more")}</a>
          </td>
        </tr>

        <!-- Footer -->
        <tr>
          <td style="background:#f0f0f0;padding:20px 40px;text-align:center;">
            <p style="margin:0;font-family:{_css_font(b_font)};font-size:12px;color:#999;line-height:1.5;">
              {footer_text}<br>
              <a href="{unsub_url}" style="color:{accent};text-decoration:underline;">Unsubscribe</a>
            </p>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


# ─── Main assembly function ───────────────────────────────────────────────────

def assemble(
    topic: str,
    research: dict,
    infographic_paths: list[str],
    audience: str = "general professionals",
    tone: str = "informative and engaging",
    output_dir: str = ".tmp/newsletters",
) -> dict:
    """
    Full assembly: generate content, load images, render HTML.
    Returns dict with paths and content for archiving.
    """
    style = _load_style()
    content = generate_content(topic, research, style, audience, tone)
    slug = _slugify(content.get("headline", topic))

    images: list[bytes] = []
    for path in infographic_paths:
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                images.append(f.read())
        else:
            images.append(b"")

    os.makedirs(output_dir, exist_ok=True)

    # Save content JSON
    content_path = os.path.join(output_dir, f"{slug}_content.json")
    with open(content_path, "w") as f:
        json.dump(content, f, indent=2)

    # Save plain text
    plain_path = os.path.join(output_dir, f"{slug}_plain.txt")
    with open(plain_path, "w") as f:
        f.write(content.get("plain_text", ""))

    # Render HTML
    paths = {}
    for mode, suffix in [("preview", "preview"), ("email", "email")]:
        html = render_html(content, style, images, mode=mode)
        path = os.path.join(output_dir, f"{slug}_{suffix}.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        paths[mode] = path
        print(f"Saved {mode} HTML → {path}")

    paths["content"] = content_path
    paths["plain_text"] = plain_path
    paths["slug"] = slug
    paths["subject_lines"] = content.get("subject_lines", [])
    paths["headline"] = content.get("headline", "")
    return paths


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python assemble_html.py '<topic>' '<research.json>' [infographic1.png infographic2.png ...]")
        sys.exit(1)

    topic = sys.argv[1]
    with open(sys.argv[2]) as f:
        research = json.load(f)

    infographics = sys.argv[3:] if len(sys.argv) > 3 else []

    result = assemble(topic, research, infographics)
    print(json.dumps({k: v for k, v in result.items() if k != "subject_lines"}, indent=2))
    print("\nSubject line options:")
    for i, s in enumerate(result.get("subject_lines", []), 1):
        print(f"  {i}. {s}")
