#!/usr/bin/env python3
"""
Append a newsletter log row to a Google Sheet.
Each row records: Date | Topic | Subject | Recipients | Preview Path | Status

Requires NEWSLETTER_SHEET_ID in .env and Google OAuth with sheets scope.
"""
import os
import sys
import json
from datetime import datetime

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from dotenv import load_dotenv

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/gmail.send",
]

CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"

# Column headers (row 1 of the sheet — create these manually once)
HEADERS = ["Date", "Topic", "Headline", "Subject Used", "Recipients", "Preview Path", "Status", "Notes"]


def _get_sheets_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise FileNotFoundError(
                    f"Missing {CREDENTIALS_FILE}. Download from Google Cloud Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return build("sheets", "v4", credentials=creds)


def archive(
    topic: str,
    headline: str,
    subject_used: str,
    recipients: list[str],
    preview_path: str,
    status: str = "sent",
    notes: str = "",
) -> dict:
    """Append one log row to the newsletter archive sheet."""
    spreadsheet_id = os.environ.get("NEWSLETTER_SHEET_ID")
    if not spreadsheet_id:
        raise ValueError("NEWSLETTER_SHEET_ID not set in .env")

    service = _get_sheets_service()
    sheet = service.spreadsheets()

    row = [
        datetime.now().strftime("%Y-%m-%d %H:%M"),
        topic,
        headline,
        subject_used,
        ", ".join(recipients),
        preview_path,
        status,
        notes,
    ]

    result = sheet.values().append(
        spreadsheetId=spreadsheet_id,
        range="Sheet1!A:H",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": [row]},
    ).execute()

    updated = result.get("updates", {}).get("updatedRange", "unknown range")
    print(f"Archived to Sheets: {updated}")
    return result


def ensure_headers(spreadsheet_id: str) -> None:
    """Write header row if sheet is empty (run once on setup)."""
    service = _get_sheets_service()
    sheet = service.spreadsheets()

    existing = sheet.values().get(
        spreadsheetId=spreadsheet_id,
        range="Sheet1!A1:H1",
    ).execute()

    if not existing.get("values"):
        sheet.values().update(
            spreadsheetId=spreadsheet_id,
            range="Sheet1!A1",
            valueInputOption="USER_ENTERED",
            body={"values": [HEADERS]},
        ).execute()
        print("Headers written to Sheet1.")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--setup":
        sid = os.environ.get("NEWSLETTER_SHEET_ID")
        if not sid:
            print("Set NEWSLETTER_SHEET_ID in .env first.")
            sys.exit(1)
        ensure_headers(sid)
        sys.exit(0)

    if len(sys.argv) < 3:
        print("Usage: python archive_to_sheets.py '<topic>' '<subject>' [recipients_comma_sep] [preview_path] [status] [notes]")
        print("\nTo write headers only: python archive_to_sheets.py --setup")
        sys.exit(1)

    topic = sys.argv[1]
    subject = sys.argv[2]
    recipients = [r.strip() for r in sys.argv[3].split(",")] if len(sys.argv) > 3 else []
    preview = sys.argv[4] if len(sys.argv) > 4 else ""
    status = sys.argv[5] if len(sys.argv) > 5 else "sent"
    notes = sys.argv[6] if len(sys.argv) > 6 else ""

    result = archive(topic, "", subject, recipients, preview, status, notes)
    print(json.dumps(result, indent=2))
