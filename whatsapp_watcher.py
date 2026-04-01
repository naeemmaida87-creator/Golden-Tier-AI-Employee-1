# whatsapp_watcher.py
# Monitors WhatsApp Web for unread messages using Playwright with Chrome.
# Creates WHATSAPP_{timestamp}_{contact}.md in Needs_Action/ for each unread message.
# Saves browser session state to avoid repeated QR code scans.

import os
import sys
import time
import json
import re
from pathlib import Path
from datetime import datetime

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError, Error as PlaywrightError
except ImportError:
    print("ERROR: Playwright not installed.")
    print("Run: pip install playwright && python -m playwright install chromium")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from error_handler import (
    setup_logging,
    graceful_degradation,
    create_critical_alert,
    retry_with_backoff,
    log_system_event
)

# ─── Configuration ─────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"
LOGS_DIR = BASE_DIR / "Logs"
SESSION_DIR = BASE_DIR / os.environ.get("WHATSAPP_SESSION_PATH", "whatsapp_session")

WHATSAPP_URL = "https://web.whatsapp.com"
CHECK_INTERVAL = 30          # Seconds between WhatsApp checks
QR_TIMEOUT = 120_000         # 2 minutes to scan QR code (ms)
PAGE_LOAD_TIMEOUT = 60_000   # 1 minute for page load (ms)
SELECTOR_TIMEOUT = 15_000    # 15 seconds for element waits (ms)
MAX_RETRY_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 10
MAX_MESSAGE_PREVIEW_CHARS = 800

logger = setup_logging("whatsapp_watcher", "whatsapp.log")


# ─── Session Management ─────────────────────────────────────────────────────────

def get_session_storage_path() -> Path:
    """Return the path to the Playwright session storage file."""
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    return SESSION_DIR


# ─── Task File Creation ─────────────────────────────────────────────────────────

def sanitize_contact_name(name: str, max_len: int = 50) -> str:
    """Convert a contact name to a safe filename component."""
    safe = re.sub(r'[^\w\s\-]', '_', name)
    safe = re.sub(r'\s+', '_', safe.strip())
    return safe[:max_len] if safe else "unknown_contact"


@retry_with_backoff(max_retries=3, base_delay=1.0, logger=logger)
def create_whatsapp_task(contact: str, messages: list, unread_count: int) -> Path:
    """
    Create a WHATSAPP task markdown file in Needs_Action/.

    Args:
        contact: The contact name or phone number.
        messages: List of message dicts with keys: text, time, sender.
        unread_count: Number of unread messages from this contact.

    Returns:
        Path to the created task file.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_contact = sanitize_contact_name(contact)
    task_filename = NEEDS_ACTION_DIR / f"WHATSAPP_{timestamp}_{safe_contact}.md"

    # Format messages for display
    message_lines = []
    for msg in messages[:20]:  # Cap at 20 messages per task
        sender = msg.get("sender", contact)
        text = msg.get("text", "")[:MAX_MESSAGE_PREVIEW_CHARS]
        msg_time = msg.get("time", "")
        message_lines.append(f"**[{msg_time}] {sender}:** {text}")

    messages_block = "\n\n".join(message_lines) if message_lines else "[No message content captured]"

    content = f"""# WhatsApp Message Task: {contact}

**Task ID:** WHATSAPP_{timestamp}_{safe_contact}
**Status:** NEW
**Priority:** P2
**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Source:** WhatsApp Watcher

---

## Message Details

| Field | Value |
|-------|-------|
| Contact / Chat Name | {contact} |
| Unread Messages | {unread_count} |
| Captured At | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |
| Platform | WhatsApp Web |

---

## Message Preview

{messages_block}

---

## Action Required

Please review these WhatsApp messages and determine:
1. Does this require a response?
2. Is there an action item embedded in the messages?
3. Does this involve a business matter requiring documentation?
4. Does this need CEO attention or approval?

### Response Guidelines
- Personal contacts: Respond within 4 hours during business hours
- Business/client contacts: Respond within 1-2 hours
- Urgent matters: Escalate immediately

---

## Processing Instructions

1. Review the message(s) above
2. Determine appropriate action
3. If requires approval: move to `Pending_Approval/`
4. If business inquiry: create follow-up task or move to `Active_Project/`
5. When complete: move this file to `Done/`

---

*Task created automatically by whatsapp_watcher.py*
*Open WhatsApp Web to view full conversation with: {contact}*
"""

    NEEDS_ACTION_DIR.mkdir(parents=True, exist_ok=True)
    with open(task_filename, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info(
        "WhatsApp task created: %s | Contact: %s | Unread: %d",
        task_filename.name, contact, unread_count
    )
    log_system_event(
        "WHATSAPP_MESSAGE",
        f"Contact: {contact} | Unread messages: {unread_count}",
        logger
    )
    return task_filename


# ─── WhatsApp Web Interaction ────────────────────────────────────────────────────

class WhatsAppWatcher:
    """Manages the Playwright browser session and WhatsApp Web monitoring."""

    def __init__(self):
        self.browser = None
        self.context = None
        self.page = None
        self.playwright_instance = None
        self._processed_contacts = set()  # Track contacts processed this session

    def start(self) -> bool:
        """
        Launch Chrome browser and navigate to WhatsApp Web.
        Attempts to restore saved session; prompts for QR scan if needed.

        Returns:
            True if WhatsApp Web is ready, False otherwise.
        """
        logger.info("Starting WhatsApp Watcher with Chrome browser...")

        try:
            self.playwright_instance = sync_playwright().start()

            # Use channel='chrome' as required
            launch_args = {
                "channel": "chrome",
                "headless": False,  # WhatsApp Web requires a visible browser
                "args": [
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-blink-features=AutomationControlled"
                ]
            }

            session_path = get_session_storage_path()

            # Launch browser with persistent context (saves session/cookies)
            self.context = self.playwright_instance.chromium.launch_persistent_context(
                user_data_dir=str(session_path),
                channel="chrome",
                headless=False,
                args=launch_args.get("args", []),
                viewport={"width": 1280, "height": 800},
                locale="en-US"
            )

            self.page = self.context.new_page() if not self.context.pages else self.context.pages[0]

            logger.info("Navigating to WhatsApp Web: %s", WHATSAPP_URL)
            self.page.goto(WHATSAPP_URL, timeout=PAGE_LOAD_TIMEOUT, wait_until="domcontentloaded")

            # Check if we need QR scan or if session is restored
            return self._wait_for_ready()

        except PlaywrightError as exc:
            logger.error("Playwright error during startup: %s", str(exc))
            if "Executable doesn't exist" in str(exc) or "chrome" in str(exc).lower():
                logger.error(
                    "Chrome browser not found. Install Google Chrome or run: "
                    "python -m playwright install chromium"
                )
                create_critical_alert(
                    "Chrome Not Found for WhatsApp Watcher",
                    f"Could not launch Chrome: {str(exc)}\nInstall Chrome or run: python -m playwright install chromium",
                    "whatsapp_watcher.py",
                    logger=logger
                )
            return False
        except Exception as exc:
            logger.error("Unexpected error starting WhatsApp Watcher: %s", str(exc))
            return False

    def _wait_for_ready(self) -> bool:
        """
        Wait for WhatsApp Web to be ready (either QR code scanned or session restored).

        Returns:
            True if WhatsApp is ready, False if timed out.
        """
        logger.info("Waiting for WhatsApp Web to load...")

        # Selectors for different WhatsApp Web states
        chat_list_selector = 'div[aria-label="Chat list"]'
        qr_code_selector = 'canvas[aria-label="Scan me!"], div[data-ref]'
        loading_selector = 'div[data-testid="startup-screen"]'

        try:
            # Wait for either chat list (logged in) or QR code (needs scan)
            self.page.wait_for_selector(
                f"{chat_list_selector}, {qr_code_selector}",
                timeout=QR_TIMEOUT
            )

            # Check which state we're in
            if self.page.query_selector(chat_list_selector):
                logger.info("WhatsApp Web: Session restored. Logged in successfully.")
                return True

            if self.page.query_selector(qr_code_selector):
                logger.info("WhatsApp Web: QR code displayed. Waiting for scan (up to 2 minutes)...")
                # Wait for the chat list to appear after QR scan
                self.page.wait_for_selector(chat_list_selector, timeout=QR_TIMEOUT)
                logger.info("WhatsApp Web: QR code scanned. Logged in successfully.")
                return True

            logger.error("WhatsApp Web did not reach ready state.")
            return False

        except PlaywrightTimeoutError:
            logger.error(
                "WhatsApp Web timed out waiting for login. "
                "Please open the browser and scan the QR code manually."
            )
            create_critical_alert(
                "WhatsApp Web Login Timeout",
                "WhatsApp Web did not complete login within the timeout period. "
                "Please open the Chrome window and scan the QR code.",
                "whatsapp_watcher.py",
                logger=logger
            )
            return False

    def get_unread_chats(self) -> list:
        """
        Scan WhatsApp Web chat list and return a list of unread chat entries.

        Returns:
            List of dicts: [{contact, unread_count, preview_text, last_time}]
        """
        unread_chats = []

        try:
            # Locate the chat list pane
            chat_list = self.page.query_selector('div[aria-label="Chat list"]')
            if not chat_list:
                logger.warning("Could not find chat list. WhatsApp Web may have changed layout.")
                return []

            # Find all unread chat indicators
            # WhatsApp marks unread chats with a badge span
            unread_badge_selectors = [
                'span[aria-label$="unread message"]',
                'span[aria-label$="unread messages"]',
                'div[data-testid="icon-unread-count"]',
                'span[data-testid="icon-unread-count"]'
            ]

            chats_with_unread = []
            for selector in unread_badge_selectors:
                badges = self.page.query_selector_all(selector)
                if badges:
                    chats_with_unread.extend(badges)
                    break  # Use first working selector

            if not chats_with_unread:
                logger.info("No unread chats found.")
                return []

            logger.info("Found %d chat(s) with unread indicators.", len(chats_with_unread))

            # For each unread badge, navigate up to find the parent chat row
            seen_contacts = set()
            for badge in chats_with_unread:
                try:
                    # Navigate up to find the chat list item
                    chat_row = badge.evaluate_handle("""
                        (el) => {
                            let node = el;
                            for (let i = 0; i < 10; i++) {
                                if (!node.parentElement) break;
                                node = node.parentElement;
                                if (node.getAttribute('role') === 'listitem' ||
                                    node.getAttribute('data-testid') === 'cell-frame-container') {
                                    return node;
                                }
                            }
                            return node;
                        }
                    """)

                    if not chat_row:
                        continue

                    # Extract contact name
                    contact_name = ""
                    name_selectors = [
                        'span[data-testid="cell-frame-title"]',
                        'span[title]',
                        'div[data-testid="cell-frame-title"]'
                    ]
                    for name_sel in name_selectors:
                        name_el = chat_row.query_selector(name_sel)
                        if name_el:
                            contact_name = (
                                name_el.get_attribute("title") or
                                name_el.inner_text() or ""
                            ).strip()
                            if contact_name:
                                break

                    if not contact_name or contact_name in seen_contacts:
                        continue

                    seen_contacts.add(contact_name)

                    # Extract unread count
                    unread_count = 1
                    badge_text = badge.inner_text().strip()
                    if badge_text.isdigit():
                        unread_count = int(badge_text)
                    elif badge_text.endswith("+"):
                        unread_count = int(badge_text[:-1]) + 1

                    # Extract last message preview
                    preview_text = ""
                    preview_selectors = [
                        'span[data-testid="last-msg-status"] + span',
                        'div[data-testid="cell-frame-secondary"]',
                        'span.zoWT4'
                    ]
                    for prev_sel in preview_selectors:
                        prev_el = chat_row.query_selector(prev_sel)
                        if prev_el:
                            preview_text = prev_el.inner_text().strip()
                            if preview_text:
                                break

                    # Extract timestamp
                    last_time = ""
                    time_selectors = [
                        'div[data-testid="cell-frame-secondary-detail"]',
                        'span.TP4Tso'
                    ]
                    for time_sel in time_selectors:
                        time_el = chat_row.query_selector(time_sel)
                        if time_el:
                            last_time = time_el.inner_text().strip()
                            if last_time:
                                break

                    unread_chats.append({
                        "contact": contact_name,
                        "unread_count": unread_count,
                        "preview_text": preview_text,
                        "last_time": last_time
                    })

                    logger.debug(
                        "Unread chat: %s | Count: %d | Preview: %s",
                        contact_name, unread_count, preview_text[:50]
                    )

                except Exception as exc:
                    logger.debug("Error extracting chat data: %s", str(exc))
                    continue

        except PlaywrightError as exc:
            logger.error("Playwright error while scanning chats: %s", str(exc))
        except Exception as exc:
            logger.error("Unexpected error scanning chats: %s", str(exc))

        return unread_chats

    def open_chat_and_read(self, contact: str) -> list:
        """
        Click on a chat to open it and read recent messages.

        Args:
            contact: The contact name as displayed in the chat list.

        Returns:
            List of message dicts: [{text, time, sender, is_mine}]
        """
        messages = []

        try:
            # Find and click the chat by contact name
            chat_selectors = [
                f'span[title="{contact}"]',
                f'span[title*="{contact}"]'
            ]

            clicked = False
            for selector in chat_selectors:
                el = self.page.query_selector(selector)
                if el:
                    el.click()
                    clicked = True
                    break

            if not clicked:
                logger.warning("Could not find chat for contact: %s", contact)
                return []

            # Wait for messages to load
            self.page.wait_for_selector(
                'div[data-testid="conversation-panel-messages"]',
                timeout=SELECTOR_TIMEOUT
            )

            time.sleep(1)  # Brief wait for messages to render

            # Extract visible messages
            msg_elements = self.page.query_selector_all(
                'div[data-testid="msg-container"], div.message-in, div.message-out'
            )

            for msg_el in msg_elements[-20:]:  # Last 20 messages
                try:
                    # Message text
                    text_el = msg_el.query_selector(
                        'span.selectable-text, span[data-testid="msg-text"]'
                    )
                    text = text_el.inner_text().strip() if text_el else ""

                    # Timestamp
                    time_el = msg_el.query_selector(
                        'span[data-testid="msg-meta"], span.copyable-text'
                    )
                    msg_time = ""
                    if time_el:
                        msg_time = (
                            time_el.get_attribute("data-pre-plain-text") or
                            time_el.inner_text()
                        ).strip()

                    # Sender (for group chats)
                    sender_el = msg_el.query_selector('span[data-testid="author"]')
                    sender = sender_el.inner_text().strip() if sender_el else contact

                    is_mine = "message-out" in (msg_el.get_attribute("class") or "")

                    if text:
                        messages.append({
                            "text": text[:MAX_MESSAGE_PREVIEW_CHARS],
                            "time": msg_time,
                            "sender": "You" if is_mine else sender,
                            "is_mine": is_mine
                        })

                except Exception:
                    continue

        except PlaywrightTimeoutError:
            logger.warning("Timeout while opening chat for: %s", contact)
        except PlaywrightError as exc:
            logger.error("Playwright error reading chat '%s': %s", contact, str(exc))
        except Exception as exc:
            logger.error("Error reading chat '%s': %s", contact, str(exc))

        return messages

    def check_unread_messages(self) -> int:
        """
        Main check cycle: find all unread chats and create task files.

        Returns:
            Number of tasks created.
        """
        tasks_created = 0

        unread_chats = self.get_unread_chats()

        if not unread_chats:
            logger.info("No unread WhatsApp messages found.")
            return 0

        logger.info("Processing %d unread chat(s)...", len(unread_chats))

        for chat in unread_chats:
            contact = chat["contact"]
            unread_count = chat["unread_count"]

            # Skip if already processed recently (within this session)
            session_key = f"{contact}_{datetime.now().strftime('%Y%m%d_%H')}"
            if session_key in self._processed_contacts:
                logger.debug("Skipping recently processed contact: %s", contact)
                continue

            with graceful_degradation(
                f"process WhatsApp chat {contact}",
                logger=logger,
                create_alert=True
            ):
                # Try to read messages; fall back to preview text
                messages = self.open_chat_and_read(contact)

                if not messages and chat.get("preview_text"):
                    messages = [{
                        "text": chat["preview_text"],
                        "time": chat.get("last_time", ""),
                        "sender": contact,
                        "is_mine": False
                    }]

                create_whatsapp_task(contact, messages, unread_count)
                self._processed_contacts.add(session_key)
                tasks_created += 1

        return tasks_created

    def is_page_alive(self) -> bool:
        """Check if the WhatsApp Web page is still responsive."""
        try:
            if not self.page or self.page.is_closed():
                return False
            # Quick check - see if chat list is still present
            return self.page.query_selector('div[aria-label="Chat list"]') is not None
        except Exception:
            return False

    def stop(self) -> None:
        """Clean up browser resources."""
        logger.info("Stopping WhatsApp Watcher...")
        try:
            if self.context:
                self.context.close()
            if self.playwright_instance:
                self.playwright_instance.stop()
        except Exception as exc:
            logger.debug("Error during cleanup: %s", str(exc))
        logger.info("WhatsApp Watcher stopped.")


# ─── Main Loop ────────────────────────────────────────────────────────────────

def run_whatsapp_watcher() -> None:
    """
    Main entry point. Starts Chrome, loads WhatsApp Web, and monitors for unread messages.
    """
    logger.info("=== WhatsApp Watcher Starting ===")
    logger.info("Session storage: %s", SESSION_DIR)
    logger.info("Check interval: %d seconds", CHECK_INTERVAL)
    logger.info("Using channel: chrome")

    watcher = WhatsAppWatcher()
    consecutive_failures = 0
    max_failures = 5

    while True:
        # Start browser if not running
        if not watcher.is_page_alive():
            logger.info("Starting browser and loading WhatsApp Web...")

            # Stop any existing session
            with graceful_degradation("stop existing browser", logger=logger, create_alert=False):
                watcher.stop()

            watcher = WhatsAppWatcher()
            ready = False

            for attempt in range(1, MAX_RETRY_ATTEMPTS + 1):
                logger.info("Browser start attempt %d/%d...", attempt, MAX_RETRY_ATTEMPTS)
                ready = watcher.start()
                if ready:
                    break
                if attempt < MAX_RETRY_ATTEMPTS:
                    logger.warning("Retrying in %d seconds...", RETRY_DELAY_SECONDS)
                    time.sleep(RETRY_DELAY_SECONDS)

            if not ready:
                consecutive_failures += 1
                wait = min(60 * consecutive_failures, 600)
                logger.error(
                    "Failed to start WhatsApp Watcher (%d/%d). Waiting %d seconds...",
                    consecutive_failures, max_failures, wait
                )
                if consecutive_failures >= max_failures:
                    create_critical_alert(
                        "WhatsApp Watcher Cannot Start",
                        f"WhatsApp Watcher has failed to start {consecutive_failures} times. "
                        "Chrome may not be installed or WhatsApp Web is unavailable.",
                        "whatsapp_watcher.py",
                        logger=logger
                    )
                time.sleep(wait)
                continue

        # Check for unread messages
        try:
            tasks_created = watcher.check_unread_messages()
            consecutive_failures = 0
            if tasks_created > 0:
                logger.info("Created %d WhatsApp task file(s).", tasks_created)
        except PlaywrightError as exc:
            consecutive_failures += 1
            logger.error(
                "Playwright error during check (%d/%d): %s",
                consecutive_failures, max_failures, str(exc)
            )
            # Force browser restart on next loop
            with graceful_degradation("browser cleanup after error", logger=logger, create_alert=False):
                watcher.stop()
            watcher = WhatsAppWatcher()

        except KeyboardInterrupt:
            raise

        except Exception as exc:
            consecutive_failures += 1
            logger.error(
                "Unexpected error during check (%d/%d): %s",
                consecutive_failures, max_failures, str(exc)
            )

        logger.info("Next WhatsApp check in %d seconds.", CHECK_INTERVAL)
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    try:
        run_whatsapp_watcher()
    except KeyboardInterrupt:
        logger.info("WhatsApp Watcher stopped by user.")
    except Exception as exc:
        logger.critical("WhatsApp Watcher crashed: %s", str(exc))
        sys.exit(1)
