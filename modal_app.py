#!/usr/bin/env python3
"""
Modal app for newsletter automation.

Manual run:   modal run modal_app.py --topic "AI in healthcare"
Deploy cron:  modal deploy modal_app.py

Requires two Modal secrets (create in Dashboard before deploying):
  - newsletter-api-keys:    ANTHROPIC_API_KEY, PERPLEXITY_API_KEY, KIE_API_KEY, NEWSLETTER_SHEET_ID
  - newsletter-google-oauth: GOOGLE_CREDENTIALS_JSON, GOOGLE_TOKEN_JSON
"""
import modal
import os
import sys
import json
import concurrent.futures

app = modal.App("newsletter-automation")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install_from_requirements("requirements.txt")
    .pip_install("fastapi[standard]")
    .add_local_dir("tools", remote_path="/app/tools")
    .add_local_dir("config", remote_path="/app/config")
)


@app.function(
    image=image,
    secrets=[
        modal.Secret.from_name("newsletter-api-keys"),
        modal.Secret.from_name("newsletter-google-oauth"),
    ],
    timeout=1800,
    schedule=modal.Cron("0 9 * * 1"),  # Every Monday at 9:00 AM UTC
)
def run_pipeline(topic: str = "") -> dict:
    os.chdir("/app")
    sys.path.insert(0, "/app/tools")

    # Write Google credential files from Modal secrets so tools find them at cwd
    with open("credentials.json", "w") as f:
        f.write(os.environ["GOOGLE_CREDENTIALS_JSON"])
    with open("token.json", "w") as f:
        f.write(os.environ["GOOGLE_TOKEN_JSON"])

    if not topic:
        with open("config/scheduled_topic.json") as f:
            topic = json.load(f)["topic"]

    print(f"Starting pipeline for topic: {topic!r}")

    # ── Step 1: Research ──────────────────────────────────────────────────────
    print("[1/5] Researching...")
    from research import research
    research_data = research(topic)

    # ── Step 2: Generate infographics in parallel ─────────────────────────────
    print("[2/5] Generating 3 infographics in parallel...")
    from generate_infographic import generate_infographic

    image_prompts = research_data.get("image_prompts", [])
    slug_raw = topic.lower().replace(" ", "_")[:30]
    img_dir = f".tmp/newsletters/images/{slug_raw}"
    os.makedirs(img_dir, exist_ok=True)
    img_paths = [f"{img_dir}/image_{i}.png" for i in range(3)]

    def _gen(args):
        i, prompt, path = args
        try:
            generate_infographic(prompt, path)
            return path
        except Exception as e:
            print(f"  Image {i} failed: {e} — skipping")
            return ""

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        infographic_paths = list(executor.map(
            _gen,
            [(i, image_prompts[i] if i < len(image_prompts) else "", img_paths[i])
             for i in range(3)],
        ))

    # ── Step 3: Assemble HTML ─────────────────────────────────────────────────
    print("[3/5] Assembling HTML...")
    from assemble_html import assemble
    result = assemble(topic, research_data, infographic_paths)

    # ── Step 4: Send via Gmail ────────────────────────────────────────────────
    print("[4/5] Sending via Gmail...")
    with open("config/recipients.json") as f:
        recipient_config = json.load(f)
    recipients = recipient_config.get("to", [])

    with open(result["email"], encoding="utf-8") as f:
        html_body = f.read()
    with open(result["plain_text"], encoding="utf-8") as f:
        plain_text = f.read()

    # Preserve index order so CID references in the email HTML stay aligned
    images_bytes = []
    for path in infographic_paths:
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                images_bytes.append(f.read())
        else:
            images_bytes.append(b"")

    subject = result["subject_lines"][0] if result["subject_lines"] else f"Newsletter: {topic}"

    from send_via_gmail import send_newsletter
    send_newsletter(subject, html_body, plain_text, images_bytes, recipients)

    # ── Step 5: Archive to Sheets ─────────────────────────────────────────────
    print("[5/5] Archiving to Sheets...")
    from archive_to_sheets import archive
    archive(
        topic=topic,
        headline=result.get("headline", ""),
        subject_used=subject,
        recipients=recipients,
        preview_path=result.get("preview", ""),
        status="sent",
    )

    print("Pipeline complete.")
    return {"topic": topic, "subject": subject, "slug": result.get("slug", "")}


@app.function(
    image=image,
    secrets=[
        modal.Secret.from_name("newsletter-api-keys"),
        modal.Secret.from_name("newsletter-google-oauth"),
    ],
)
@modal.fastapi_endpoint(method="GET")
def trigger(topic: str = ""):
    """
    HTTP trigger — visit the URL in a browser or bookmark it.
    Pass a topic via ?topic=... or omit to use config/scheduled_topic.json.
    Example: https://<your-url>/trigger?topic=The+future+of+healthcare+AI
    """
    run_pipeline.spawn(topic=topic)
    display_topic = topic or "(from scheduled_topic.json)"
    return {"status": "started", "topic": display_topic}


@app.local_entrypoint()
def main(topic: str = ""):
    """Run the pipeline once, remotely. Omit --topic to use config/scheduled_topic.json."""
    result = run_pipeline.remote(topic=topic)
    print(f"Done: {result}")
