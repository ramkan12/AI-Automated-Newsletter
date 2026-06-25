#!/usr/bin/env python3
"""Send a newsletter via Gmail API using existing Google OAuth credentials."""
import os
import sys
import json
import base64
import re
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from dotenv import load_dotenv

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
]

CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"


def _get_gmail_service():
    """Load or refresh Gmail OAuth credentials and return a service object."""
    creds = None

    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise FileNotFoundError(
                    f"Missing {CREDENTIALS_FILE}. Download it from Google Cloud Console "
                    "(APIs & Services → Credentials → OAuth 2.0 Client IDs)."
                )
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def _build_mime_message(
    subject: str,
    html_body: str,
    plain_text: str,
    images: list[bytes],
    sender: str,
    recipient: str,
) -> MIMEMultipart:
    """
    Build a multipart/related MIME message with CID-embedded images.
    The html_body should contain <img src="cid:image_N"> references.
    """
    # Outer wrapper: multipart/mixed (allows future plain text attachment)
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    if sender:
        msg["From"] = sender
    msg["To"] = recipient

    # Alternative: HTML + plain text
    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(plain_text, "plain", "utf-8"))

    # Related: HTML with embedded images
    related = MIMEMultipart("related")
    related.attach(MIMEText(html_body, "html", "utf-8"))

    for i, img_bytes in enumerate(images):
        img_part = MIMEImage(img_bytes, "png")
        img_part.add_header("Content-ID", f"<image_{i}>")
        img_part.add_header("Content-Disposition", "inline", filename=f"image_{i}.png")
        related.attach(img_part)

    alt.attach(related)
    msg.attach(alt)
    return msg


def send_newsletter(
    subject: str,
    html_email_body: str,
    plain_text: str,
    images: list[bytes],
    recipients: list[str] | str,
) -> list[dict]:
    """
    Send the newsletter via Gmail to one or more recipients.
    Each recipient gets their own email (not a group send).
    """
    if isinstance(recipients, str):
        recipients = [r.strip() for r in recipients.split(",") if r.strip()]

    service = _get_gmail_service()

    results = []
    for recipient in recipients:
        mime_msg = _build_mime_message(subject, html_email_body, plain_text, images, "", recipient)
        raw = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode()
        result = service.users().messages().send(userId="me", body={"raw": raw}).execute()
        print(f"Sent → {recipient}  (id: {result['id']})")
        results.append(result)

    return results


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print(
            "Usage: python send_via_gmail.py '<subject>' '<email_html_file>' '<plain_text_file>' '<recipient1,recipient2,...>' [images_dir]"
        )
        sys.exit(1)

    subject = sys.argv[1]

    with open(sys.argv[2], encoding="utf-8") as f:
        html_body = f.read()

    with open(sys.argv[3], encoding="utf-8") as f:
        plain_text = f.read()

    recipients_arg = sys.argv[4]

    images = []
    if len(sys.argv) > 5 and os.path.isdir(sys.argv[5]):
        for i in range(10):
            p = os.path.join(sys.argv[5], f"image_{i}.png")
            if os.path.exists(p):
                with open(p, "rb") as f:
                    images.append(f.read())

    results = send_newsletter(subject, html_body, plain_text, images, recipients_arg)
    print(json.dumps(results, indent=2))
