# gmail_watcher.py
# Monitors Gmail for unread emails using the Gmail API.
# Creates EMAIL_{timestamp}_{subject}.md in Needs_Action/ for each unread email.
# Handles OAuth2 authentication and token refresh automatically.

import os
import sys
import time
import base64
import json
import re
from pathlib import Path
from datetime import datetime

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
except ImportError:
    print("ERROR: Google API libraries not installed.")
    print("Run: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional; env vars may be set directly

from error_handler import (
    setup_logging,
    graceful_degradation,
    create_critical_alert,
    retry_with_backoff,
    log_system_event
)

# ─── Configuration ────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"
LOGS_DIR = BASE_DIR / "Logs"

CREDENTIALS_PATH = BASE_DIR / os.environ.get("GMAIL_CREDENTIALS_PATH", "credentials.json")
TOKEN_PATH = BASE_DIR / os.environ.get("GMAIL_TOKEN_PATH", "token.json")
CHECK_INTERVAL = int(os.environ.get("EMAIL_CHECK_INTERVAL", "120"))  # seconds

# Gmail API scope (read and modify to mark as read)
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify"
]

MAX_RESULTS = 50           # Max emails to fetch per check
MAX_BODY_PREVIEW_CHARS = 1500  # Characters of body text to include in task file

logger = setup_logging("gmail_watcher", "gmail.log")


# ─── Authentication ────────────────────────────────────────────────────────────

def get_gmail_service():
    """
    Authenticate with Gmail API and return a service object.
    Handles first-time OAuth flow and automatic token refresh.

    Returns:
        Google Gmail API service object, or None on failure.
    """
    creds = None

    if not CREDENTIALS_PATH.exists():
        msg = (
            f"credentials.json not found at: {CREDENTIALS_PATH}\n"
            "To set up Gmail API:\n"
            "1. Go to https://console.cloud.google.com/\n"
            "2. Create a project and enable the Gmail API\n"
            "3. Create OAuth 2.0 credentials (Desktop application)\n"
            "4. Download as credentials.json and place in the base directory\n"
            f"   Expected location: {CREDENTIALS_PATH}"
        )
        logger.error(msg)
        create_critical_alert(
            "Gmail Credentials Missing",
            msg,
            "gmail_watcher.py",
            logger=logger
        )
        return None

    # Load existing token if available
    if TOKEN_PATH.exists():
        with graceful_degradation("load existing Gmail token", logger=logger, create_alert=False) as ctx:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    # Refresh or re-authorize
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                logger.info("Refreshing Gmail OAuth token...")
                creds.refresh(Request())
                logger.info("Gmail OAuth token refreshed successfully.")
            except Exception as exc:
                logger.warning("Token refresh failed (%s). Re-authorizing...", str(exc))
                creds = None

        if not creds or not creds.valid:
            try:
                logger.info("Starting Gmail OAuth authorization flow...")
                flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
                creds = flow.run_local_server(port=0)
                logger.info("Gmail OAuth authorization completed.")
            except Exception as exc:
                logger.error("Gmail OAuth authorization failed: %s", str(exc))
                create_critical_alert(
                    "Gmail Authorization Failed",
                    f"Could not complete OAuth authorization: {str(exc)}",
                    "gmail_watcher.py",
                    logger=logger
                )
                return None

        # Save the token for future runs
        try:
            with open(TOKEN_PATH, "w", encoding="utf-8") as token_file:
                token_file.write(creds.to_json())
            logger.info("Gmail token saved to: %s", TOKEN_PATH)
        except OSError as exc:
            logger.warning("Could not save Gmail token: %s", str(exc))

    try:
        service = build("gmail", "v1", credentials=creds)
        logger.info("Gmail API service initialized successfully.")
        return service
    except Exception as exc:
        logger.error("Failed to build Gmail API service: %s", str(exc))
        return None


# ─── Email Processing ──────────────────────────────────────────────────────────

def decode_body(payload: dict) -> str:
    """
    Recursively decode the email body from the Gmail API payload.

    Args:
        payload: The Gmail message payload dict.

    Returns:
        Decoded plain text body string.
    """
    body_text = ""

    if payload.get("body", {}).get("data"):
        raw = payload["body"]["data"]
        try:
            decoded = base64.urlsafe_b64decode(raw + "==").decode("utf-8", errors="replace")
            body_text += decoded
        except Exception:
            body_text += "[Could not decode message body]"

    # Recurse into multipart payloads
    for part in payload.get("parts", []):
        mime_type = part.get("mimeType", "")
        if mime_type == "text/plain":
            data = part.get("body", {}).get("data", "")
            if data:
                try:
                    decoded = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
                    body_text += decoded
                except Exception:
                    body_text += "[Could not decode message part]"
        elif mime_type.startswith("multipart/"):
            body_text += decode_body(part)

    return body_text.strip()


def extract_header(headers: list, name: str) -> str:
    """Extract a specific header value from the Gmail headers list."""
    for header in headers:
        if header.get("name", "").lower() == name.lower():
            return header.get("value", "")
    return ""


def sanitize_for_filename(text: str, max_len: int = 60) -> str:
    """Convert text to a safe filename component."""
    # Remove characters not safe for filenames
    safe = re.sub(r'[^\w\s\-]', '_', text)
    safe = re.sub(r'\s+', '_', safe.strip())
    return safe[:max_len] if safe else "no_subject"


@retry_with_backoff(max_retries=3, base_delay=2.0, logger=logger)
def create_email_task(email_data: dict) -> Path:
    """
    Create an EMAIL task markdown file in Needs_Action/.

    Args:
        email_data: Dict with keys: message_id, thread_id, from_, to_, subject,
                    date, body_preview, labels.

    Returns:
        Path to the created task file.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_subject = sanitize_for_filename(email_data.get("subject", "no_subject"))
    task_filename = NEEDS_ACTION_DIR / f"EMAIL_{timestamp}_{safe_subject}.md"

    body_preview = email_data.get("body_preview", "")
    if len(body_preview) > MAX_BODY_PREVIEW_CHARS:
        body_preview = body_preview[:MAX_BODY_PREVIEW_CHARS] + "\n\n... [body truncated - see original email]"

    # Determine priority based on keywords
    subject_lower = email_data.get("subject", "").lower()
    body_lower = body_preview.lower()
    priority = "P2"
    if any(kw in subject_lower or kw in body_lower for kw in ["urgent", "asap", "critical", "emergency"]):
        priority = "P1"
    if any(kw in subject_lower or kw in body_lower for kw in ["legal", "lawsuit", "terminate", "breach"]):
        priority = "P0"

    content = f"""# Email Task: {email_data.get('subject', 'No Subject')}

**Task ID:** EMAIL_{timestamp}_{safe_subject}
**Status:** NEW
**Priority:** {priority}
**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Source:** Gmail Watcher

---

## Email Details

| Field | Value |
|-------|-------|
| From | {email_data.get('from_', 'Unknown')} |
| To | {email_data.get('to_', 'Unknown')} |
| Subject | {email_data.get('subject', 'No Subject')} |
| Date Received | {email_data.get('date', 'Unknown')} |
| Date Logged | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |
| Gmail Thread ID | `{email_data.get('thread_id', 'Unknown')}` |
| Gmail Message ID | `{email_data.get('message_id', 'Unknown')}` |
| Labels | {', '.join(email_data.get('labels', [])) or 'None'} |

---

## Email Body Preview

```
{body_preview if body_preview else '[No body content found]'}
```

---

## Action Required

Please review this email and determine:
1. Does it require a response? If so, draft a reply within policy timeframes (see Company_Handbook.md)
2. Does it require CEO approval? (legal matters, payments over $500, contracts)
3. Does it contain an invoice? If so, move to Invoices/ folder
4. Is it urgent/critical? If so, escalate immediately per escalation protocol

### Email Response Guidelines (from Company_Handbook.md)
- **CRITICAL emails:** Respond within 1 hour | Escalate immediately
- **HIGH priority:** Respond within 4 hours
- **NORMAL:** Respond within 24 hours

---

## Processing Instructions

1. Review the email content above
2. Determine appropriate action and priority
3. If approval needed: move to `Pending_Approval/`
4. If invoice: file in `Invoices/`
5. If requires legal review: mark P0 and escalate
6. When complete: move this file to `Done/`

---

*Task created automatically by gmail_watcher.py*
*Original email available in Gmail with Thread ID: {email_data.get('thread_id', 'Unknown')}*
"""

    NEEDS_ACTION_DIR.mkdir(parents=True, exist_ok=True)
    with open(task_filename, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info(
        "Email task created: %s | From: %s | Subject: %s",
        task_filename.name,
        email_data.get("from_", "Unknown"),
        email_data.get("subject", "No Subject")
    )
    log_system_event("EMAIL_RECEIVED", f"From: {email_data.get('from_', 'Unknown')} | Subject: {email_data.get('subject', '')}", logger)

    return task_filename


def get_unread_emails(service) -> list:
    """
    Fetch all unread emails from the Gmail inbox.

    Args:
        service: Authenticated Gmail API service object.

    Returns:
        List of dicts, each containing email data fields.
    """
    emails = []

    try:
        # Get list of unread message IDs
        results = service.users().messages().list(
            userId="me",
            labelIds=["INBOX", "UNREAD"],
            maxResults=MAX_RESULTS
        ).execute()

        messages = results.get("messages", [])

        if not messages:
            logger.info("No unread emails found.")
            return []

        logger.info("Found %d unread email(s).", len(messages))

        for msg_ref in messages:
            msg_id = msg_ref["id"]

            with graceful_degradation(f"fetch email {msg_id}", logger=logger, create_alert=False) as ctx:
                # Fetch full message
                message = service.users().messages().get(
                    userId="me",
                    id=msg_id,
                    format="full"
                ).execute()

                headers = message.get("payload", {}).get("headers", [])
                body_text = decode_body(message.get("payload", {}))
                label_ids = message.get("labelIds", [])

                email_data = {
                    "message_id": msg_id,
                    "thread_id": message.get("threadId", ""),
                    "from_": extract_header(headers, "From"),
                    "to_": extract_header(headers, "To"),
                    "subject": extract_header(headers, "Subject") or "No Subject",
                    "date": extract_header(headers, "Date"),
                    "body_preview": body_text,
                    "labels": label_ids
                }

                ctx["result"] = email_data
                emails.append(email_data)

    except HttpError as exc:
        logger.error("Gmail API HTTP error while fetching emails: %s", str(exc))
        if exc.resp.status in [401, 403]:
            create_critical_alert(
                "Gmail API Authentication Error",
                f"Gmail API returned auth error {exc.resp.status}. Token may need refresh.",
                "gmail_watcher.py",
                logger=logger
            )

    except Exception as exc:
        logger.error("Unexpected error fetching emails: %s", str(exc))

    return emails


@retry_with_backoff(max_retries=2, base_delay=1.0, logger=logger, exceptions=(HttpError,))
def mark_email_processed(service, message_id: str) -> None:
    """
    Remove the UNREAD label from an email to mark it as processed.
    This prevents the same email from being picked up on the next check.

    Args:
        service: Authenticated Gmail API service object.
        message_id: The Gmail message ID to mark as read.
    """
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": ["UNREAD"]}
    ).execute()
    logger.debug("Marked email %s as read.", message_id)


def check_emails_once(service) -> int:
    """
    Run one email check cycle: fetch unread emails and create task files.

    Args:
        service: Authenticated Gmail API service object.

    Returns:
        Number of emails processed.
    """
    logger.info("Checking for unread emails...")
    emails = get_unread_emails(service)
    processed_count = 0

    for email_data in emails:
        with graceful_degradation(
            f"process email {email_data.get('message_id', 'unknown')}",
            logger=logger,
            create_alert=True
        ):
            create_email_task(email_data)

            # Mark as read to avoid duplicate processing
            with graceful_degradation(
                f"mark email read {email_data.get('message_id', 'unknown')}",
                logger=logger,
                create_alert=False
            ):
                mark_email_processed(service, email_data["message_id"])

            processed_count += 1

    if processed_count > 0:
        logger.info("Processed %d email(s) this cycle.", processed_count)
    else:
        logger.info("No new emails to process.")

    return processed_count


def run_gmail_watcher() -> None:
    """
    Main entry point. Authenticates with Gmail and runs the check loop continuously.
    """
    logger.info("=== Gmail Watcher Starting ===")
    logger.info("Credentials path: %s", CREDENTIALS_PATH)
    logger.info("Token path: %s", TOKEN_PATH)
    logger.info("Check interval: %d seconds", CHECK_INTERVAL)

    service = None
    consecutive_failures = 0
    max_consecutive_failures = 5

    while True:
        # (Re)authenticate if needed
        if service is None:
            logger.info("Authenticating with Gmail API...")
            with graceful_degradation("Gmail authentication", logger=logger, create_alert=True) as auth_ctx:
                service = get_gmail_service()
                auth_ctx["result"] = service

            if service is None:
                consecutive_failures += 1
                wait = min(60 * consecutive_failures, 600)
                logger.error(
                    "Gmail authentication failed (%d/%d). Waiting %d seconds before retry...",
                    consecutive_failures, max_consecutive_failures, wait
                )
                if consecutive_failures >= max_consecutive_failures:
                    create_critical_alert(
                        "Gmail Watcher Authentication Repeatedly Failing",
                        f"Failed to authenticate {consecutive_failures} times in a row. Manual intervention required.",
                        "gmail_watcher.py",
                        logger=logger
                    )
                time.sleep(wait)
                continue

        # Check emails
        try:
            check_emails_once(service)
            consecutive_failures = 0
        except HttpError as exc:
            consecutive_failures += 1
            logger.error("Gmail API error during check (attempt %d): %s", consecutive_failures, str(exc))
            if exc.resp.status in [401, 403]:
                logger.info("Auth error - will re-authenticate on next cycle.")
                service = None  # Force re-auth
        except Exception as exc:
            consecutive_failures += 1
            logger.error("Error during email check (attempt %d): %s", consecutive_failures, str(exc))
            if consecutive_failures >= max_consecutive_failures:
                create_critical_alert(
                    "Gmail Watcher Repeated Failures",
                    f"Gmail watcher has failed {consecutive_failures} consecutive checks. Last error: {str(exc)}",
                    "gmail_watcher.py",
                    logger=logger
                )

        logger.info("Next email check in %d seconds.", CHECK_INTERVAL)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    try:
        run_gmail_watcher()
    except KeyboardInterrupt:
        logger.info("Gmail watcher stopped by user.")
    except Exception as exc:
        logger.critical("Gmail watcher crashed: %s", str(exc))
        sys.exit(1)
