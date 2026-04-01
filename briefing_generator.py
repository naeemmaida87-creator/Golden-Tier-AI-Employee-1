# briefing_generator.py
# Generates CEO Monday morning briefings by:
# - Reading Business_Goals.md for targets and KPIs
# - Scanning Done/ for files modified in the last 7 days
# - Scanning Needs_Action/ and Pending_Approval/ for current state
# - Populating CEO_Briefing_Template.md structure
# - Saving output to Briefings/BRIEFING_{date}.md

import os
import sys
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from error_handler import (
    setup_logging,
    graceful_degradation,
    create_critical_alert,
    log_system_event
)

# ─── Configuration ─────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
BRIEFINGS_DIR = BASE_DIR / "Briefings"
LOGS_DIR = BASE_DIR / "Logs"
DONE_DIR = BASE_DIR / "Done"
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"
PENDING_APPROVAL_DIR = BASE_DIR / "Pending_Approval"
APPROVED_DIR = BASE_DIR / "Approved"
REPORTS_DIR = BASE_DIR / "Reports"
INVOICES_DIR = BASE_DIR / "Invoices"
ACCOUNTING_DIR = BASE_DIR / "Accounting"

BUSINESS_GOALS_FILE = BASE_DIR / "Business_Goals.md"
TEMPLATE_FILE = BASE_DIR / "CEO_Briefing_Template.md"

logger = setup_logging("briefing_generator", "briefing.log")

DAYS_LOOKBACK = 7  # How many days back to scan for completed tasks


# ─── File Scanning Utilities ───────────────────────────────────────────────────

def get_files_modified_since(directory: Path, days: int = 7) -> list:
    """
    Return a list of files in directory modified within the last N days.

    Args:
        directory: Directory to scan.
        days: Number of days to look back.

    Returns:
        List of dicts: {name, path, modified, size_bytes}
    """
    if not directory.exists():
        return []

    cutoff = datetime.now() - timedelta(days=days)
    files = []

    try:
        for f in directory.iterdir():
            if not f.is_file():
                continue
            try:
                mtime = datetime.fromtimestamp(f.stat().st_mtime)
                if mtime >= cutoff:
                    files.append({
                        "name": f.name,
                        "path": f,
                        "modified": mtime.strftime("%Y-%m-%d %H:%M"),
                        "size_bytes": f.stat().st_size
                    })
            except OSError:
                continue
    except OSError as exc:
        logger.warning("Could not scan directory '%s': %s", directory, str(exc))

    return sorted(files, key=lambda x: x["modified"], reverse=True)


def count_files_in_dir(directory: Path) -> int:
    """Count the number of files in a directory."""
    if not directory.exists():
        return 0
    try:
        return sum(1 for f in directory.iterdir() if f.is_file())
    except OSError:
        return 0


def read_file_content(filepath: Path, max_chars: int = 5000) -> str:
    """Safely read file content, truncating if necessary."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(max_chars)
        if len(content) == max_chars:
            content += "\n\n[...content truncated...]"
        return content
    except OSError as exc:
        return f"[Could not read file: {str(exc)}]"


# ─── Business Goals Parser ─────────────────────────────────────────────────────

def extract_business_goals() -> dict:
    """
    Parse Business_Goals.md to extract key targets and context.

    Returns:
        Dict with extracted goal data.
    """
    goals = {
        "q2_total_target": "$105,000",
        "april_target": "$25,000",
        "may_target": "$35,000",
        "june_target": "$45,000",
        "new_clients_q2": "20",
        "proposal_conversion": "33%",
        "social_followers_gain": "900",
        "raw_content": ""
    }

    with graceful_degradation("read Business_Goals.md", logger=logger, create_alert=False) as ctx:
        if BUSINESS_GOALS_FILE.exists():
            content = read_file_content(BUSINESS_GOALS_FILE)
            goals["raw_content"] = content

            # Extract Q2 total target
            match = re.search(r'\*\*TOTAL\*\*.*?\$([0-9,]+)', content)
            if match:
                goals["q2_total_target"] = f"${match.group(1)}"

            ctx["result"] = goals

    return goals


# ─── Data Collection ─────────────────────────────────────────────────────────

def collect_briefing_data() -> dict:
    """
    Gather all data needed to populate the CEO briefing template.

    Returns:
        Dict with all briefing data fields.
    """
    now = datetime.now()
    week_number = now.isocalendar()[1]
    next_monday = now + timedelta(days=(7 - now.weekday()))

    # Scan key directories
    done_this_week = get_files_modified_since(DONE_DIR, DAYS_LOOKBACK)
    needs_action_all = get_files_modified_since(NEEDS_ACTION_DIR, 30)  # Last 30 days
    new_tasks_this_week = get_files_modified_since(NEEDS_ACTION_DIR, DAYS_LOOKBACK)
    pending_approvals = get_files_modified_since(PENDING_APPROVAL_DIR, 30)
    recent_invoices = get_files_modified_since(INVOICES_DIR, DAYS_LOOKBACK)
    recent_briefings = get_files_modified_since(BRIEFINGS_DIR, DAYS_LOOKBACK)

    # Count all current files
    needs_action_count = count_files_in_dir(NEEDS_ACTION_DIR)
    pending_approval_count = count_files_in_dir(PENDING_APPROVAL_DIR)
    done_total = count_files_in_dir(DONE_DIR)
    invoices_count = count_files_in_dir(INVOICES_DIR)

    # Categorize pending approvals
    payment_approvals = [f for f in pending_approvals if any(kw in f["name"].upper() for kw in ["PAY", "INV", "VENDOR", "PURCHASE"])]
    content_approvals = [f for f in pending_approvals if any(kw in f["name"].upper() for kw in ["SOCIAL", "POST", "EMAIL", "CONTENT"])]
    contract_approvals = [f for f in pending_approvals if any(kw in f["name"].upper() for kw in ["CONTRACT", "AGREE", "LEGAL"])]
    other_approvals = [
        f for f in pending_approvals
        if f not in payment_approvals and f not in content_approvals and f not in contract_approvals
    ]

    # Email tasks from Needs_Action
    email_tasks = [f for f in needs_action_all if f["name"].startswith("EMAIL_")]
    whatsapp_tasks = [f for f in needs_action_all if f["name"].startswith("WHATSAPP_")]
    task_files = [f for f in needs_action_all if f["name"].startswith("TASK_")]
    alert_files = [f for f in needs_action_all if f["name"].startswith("ALERT_")]

    # Determine overall status
    critical_count = len(alert_files)
    if critical_count > 0 or pending_approval_count > 10:
        overall_status = "RED"
    elif needs_action_count > 15 or pending_approval_count > 5:
        overall_status = "YELLOW"
    else:
        overall_status = "GREEN"

    business_goals = extract_business_goals()

    # Format completed tasks table
    done_rows = "\n".join(
        f"| {f['name'][:55]:<55} | {f['modified']} |"
        for f in done_this_week[:15]
    ) or "| No tasks completed in the last 7 days | - |"

    # Format pending approvals table
    pending_rows = "\n".join(
        f"| PEND-{i+1:03d} | File | {f['name'][:40]:<40} | Review needed | Pending CEO decision | {f['modified']} |"
        for i, f in enumerate(pending_approvals[:10])
    ) or "| - | - | No items pending approval | - | - | - |"

    # Format needs action items
    needs_action_rows = "\n".join(
        f"- {f['name']} (received: {f['modified']})"
        for f in new_tasks_this_week[:10]
    ) or "No new tasks in the last 7 days."

    # Alerts section
    alerts_text = ""
    if alert_files:
        alerts_text = "### CRITICAL ALERTS\n"
        for a in alert_files[:5]:
            alerts_text += f"- **{a['name']}** (created: {a['modified']})\n"
    else:
        alerts_text = "No critical alerts at this time."

    # Upcoming milestones from current month context
    current_month = now.strftime("%B")
    next_briefing = next_monday.strftime("%Y-%m-%d") + f" at {os.environ.get('BRIEFING_SCHEDULE_TIME', '08:00')}"

    data = {
        # Header fields
        "BRIEFING_DATE": now.strftime("%Y-%m-%d"),
        "WEEK_NUMBER": f"Week {week_number}, {now.year}",
        "GENERATED_AT": now.strftime("%Y-%m-%d %H:%M:%S"),
        "NEXT_BRIEFING_DATE": next_briefing,

        # Status fields
        "OVERALL_STATUS": overall_status,
        "REVENUE_CURRENT": "Track manually",
        "REVENUE_TARGET": business_goals["april_target"] if now.month == 4
                         else business_goals["may_target"] if now.month == 5
                         else business_goals["june_target"],
        "REVENUE_PERCENTAGE": "Update manually",
        "MONTH": current_month,
        "CRITICAL_ISSUES_COUNT": str(critical_count),
        "PENDING_DECISIONS_COUNT": str(pending_approval_count),

        # Highlights
        "HIGHLIGHT_1": f"{len(done_this_week)} task(s) completed in the last 7 days",
        "HIGHLIGHT_2": f"{len(email_tasks)} email(s) processed and {needs_action_count} task(s) currently in Needs_Action",
        "HIGHLIGHT_3": f"{pending_approval_count} item(s) awaiting CEO approval in Pending_Approval/",

        "EXECUTIVE_SUMMARY_TEXT": (
            f"This is your automated CEO briefing for {now.strftime('%A, %B %d, %Y')}. "
            f"The AI Employee system has been monitoring operations and has identified {needs_action_count} "
            f"items requiring attention. Overall system status is **{overall_status}**. "
            f"There are {pending_approval_count} items awaiting your approval. "
            f"Review the sections below for details on priorities, financials, and action items."
        ),

        # Week ahead priorities
        "TOP_PRIORITY_1": f"Review and action {pending_approval_count} items in Pending_Approval/ folder",
        "DEADLINE_1": now.strftime("%Y-%m-%d"),
        "DEPS_1": "CEO availability",
        "TOP_PRIORITY_2": f"Process {len(email_tasks)} email task(s) in Needs_Action/ folder",
        "DEADLINE_2": (now + timedelta(days=1)).strftime("%Y-%m-%d"),
        "DEPS_2": "None",
        "TOP_PRIORITY_3": f"Review {invoices_count} invoice(s) in Invoices/ folder",
        "DEADLINE_3": (now + timedelta(days=2)).strftime("%Y-%m-%d"),
        "DEPS_3": "Vendor confirmation",
        "TOP_PRIORITY_4": "Review social media content queue and approve posts",
        "DEADLINE_4": (now + timedelta(days=2)).strftime("%Y-%m-%d"),
        "DEPS_4": "None",
        "TOP_PRIORITY_5": "Review Q2 progress against Business_Goals.md targets",
        "DEADLINE_5": (now + timedelta(days=5)).strftime("%Y-%m-%d"),
        "DEPS_5": "Financial data",

        "WEEKDAY_2": "Tuesday", "EVENT_2": "Email review", "TIME_2": "10:00 AM", "PREP_2": "Review Needs_Action/",
        "WEEKDAY_3": "Wednesday", "EVENT_3": "Mid-week check", "TIME_3": "12:00 PM", "PREP_3": "Review Active_Project/",
        "WEEKDAY_4": "Thursday", "EVENT_4": "Invoice review", "TIME_4": "2:00 PM", "PREP_4": "Review Invoices/",
        "WEEKDAY_5": "Friday", "EVENT_5": "Week wrap-up", "TIME_5": "4:00 PM", "PREP_5": "Review Dashboard.md",

        "MILESTONES_DUE": (
            f"Review Business_Goals.md for {current_month} milestones and update status."
        ),

        # Pending decisions
        "DECISION_ID_1": "PEND-001",
        "DECISION_TYPE_1": "Review",
        "DECISION_SUBJECT_1": f"Review all {pending_approval_count} items in Pending_Approval/",
        "DECISION_IMPACT_1": "Operational",
        "RECOMMENDATION_1": "Review and approve/reject each item",
        "DECISION_DEADLINE_1": now.strftime("%Y-%m-%d"),
        "DECISION_ID_2": "-", "DECISION_TYPE_2": "-", "DECISION_SUBJECT_2": "No additional pending decisions",
        "DECISION_IMPACT_2": "-", "RECOMMENDATION_2": "-", "DECISION_DEADLINE_2": "-",
        "DECISION_ID_3": "-", "DECISION_TYPE_3": "-", "DECISION_SUBJECT_3": "-",
        "DECISION_IMPACT_3": "-", "RECOMMENDATION_3": "-", "DECISION_DEADLINE_3": "-",

        "PAYMENT_APPROVALS_COUNT": str(len(payment_approvals)),
        "CONTENT_APPROVALS_COUNT": str(len(content_approvals)),
        "CONTRACT_APPROVALS_COUNT": str(len(contract_approvals)),
        "OTHER_APPROVALS_COUNT": str(len(other_approvals)),
        "TOTAL_PENDING_COUNT": str(pending_approval_count),

        # Financial (placeholder - update with real data)
        "WEEK_REVENUE_TARGET": "Update manually",
        "WEEK_REVENUE_ACTUAL": "Update manually",
        "WEEK_REVENUE_VARIANCE": "Update manually",
        "WEEK_REVENUE_PCT": "Update manually",
        "CURRENT_MONTH": current_month,
        "MONTH_REVENUE_TARGET": business_goals["april_target"] if now.month == 4 else business_goals["may_target"] if now.month == 5 else business_goals["june_target"],
        "MONTH_REVENUE_ACTUAL": "Update manually",
        "MONTH_REVENUE_VARIANCE": "Update manually",
        "MONTH_REVENUE_PCT": "Update manually",
        "Q2_REVENUE_TARGET": "105,000",
        "Q2_REVENUE_ACTUAL": "Update manually",
        "Q2_REVENUE_VARIANCE": "Update manually",
        "Q2_REVENUE_PCT": "Update manually",
        "CASH_BALANCE": "Update manually",
        "AR_OUTSTANDING": "Update manually",
        "UPCOMING_PAYABLES": "Update manually",
        "NET_WORKING_CAPITAL": "Update manually",
        "CASH_RUNWAY": "Update manually",
        "INVOICES_SENT": str(len(recent_invoices)),
        "INVOICES_PENDING": str(invoices_count),
        "INVOICES_OVERDUE": "Check Invoices/ folder",
        "AR_TOTAL": "Update manually",
        "WEEK_EXPENSES": "Update manually",
        "MTD_EXPENSES": "Update manually",
        "BUDGET_REMAINING": "Update manually",
        "BUDGET_VARIANCE": "Update manually",
        "FINANCIAL_NOTES": "Update with actual financial data from accounting system.",

        # Operations
        "COMPLETED_TASKS_LAST_WEEK": f"\n| Task | Completed |\n|------|----------|\n{done_rows}",
        "IN_PROGRESS_TASKS": f"{count_files_in_dir(BASE_DIR / 'Active_Project')} item(s) in Active_Project/ folder.",
        "BLOCKED_ITEMS": "| No blocked items identified | - | - | - |",
        "OVERDUE_ITEMS": "Review Needs_Action/ for items older than 24-48 hours.",

        # Communications
        "EMAILS_RECEIVED": str(len(email_tasks)),
        "EMAILS_ACTION_NEEDED": str(len([f for f in email_tasks if "NEEDS_ACTION" in f["name"].upper() or True])),
        "EMAILS_RESPONDED": "Track manually",
        "AVG_RESPONSE_TIME": "Track via Logs/gmail.log",
        "EMAIL_ESCALATIONS": "0",
        "WHATSAPP_MESSAGES": str(len(whatsapp_tasks)),
        "WHATSAPP_CONTACTS": str(len(set(f["name"].split("_")[2] if len(f["name"].split("_")) > 2 else "Unknown" for f in whatsapp_tasks))),
        "WHATSAPP_ACTION": str(len(whatsapp_tasks)),
        "KEY_COMMS_FOLLOWUP": needs_action_rows,

        # Social media (placeholder)
        "FB_POSTS": "0", "FB_ENGAGEMENT": "0.0", "FB_FOLLOWERS": "0", "FB_CHANGE": "+0",
        "IG_POSTS": "0", "IG_ENGAGEMENT": "0.0", "IG_FOLLOWERS": "0", "IG_CHANGE": "+0",
        "TW_POSTS": "0", "TW_ENGAGEMENT": "0.0", "TW_FOLLOWERS": "0", "TW_CHANGE": "+0",
        "SOCIAL_CONTENT_PENDING": "Check Social_Media/ folder and Pending_Approval/ for content.",
        "SOCIAL_MEDIA_NOTES": "Update with actual social media metrics.",

        # CEO Actions
        "CEO_ACTION_1": f"Review {pending_approval_count} items in Pending_Approval/ folder",
        "CEO_ACTION_2": f"Check {needs_action_count} items in Needs_Action/ folder",
        "CEO_ACTION_3": "Review financial snapshot and update actuals",
        "CEO_WEEK_ACTION_1": "Review Q2 progress against Business_Goals.md",
        "CEO_WEEK_ACTION_2": "Approve social media content calendar for the week",
        "CEO_WEEK_ACTION_3": "Review and respond to client emails flagged in Needs_Action/",
        "CEO_DECISION_1": "Review and action any invoices awaiting payment approval",
        "CEO_DECISION_2": "Review social media content queue for the week",

        # Alerts
        "CRITICAL_ALERTS": alerts_text,
        "WARNING_ALERTS": f"- {needs_action_count} tasks in Needs_Action/ - review and prioritize" if needs_action_count > 5 else "No warnings.",
        "UPCOMING_RISKS": (
            "- Monitor email response times against policy targets\n"
            "- Check that WhatsApp watcher Chrome session is active\n"
            "- Verify Gmail OAuth token validity (refreshes automatically)"
        ),

        # Business goals progress
        "Q2_ON_TRACK": "Update manually",
        "CLIENTS_ACQUIRED": "Update manually",
        "CLIENTS_PCT": "Update manually",
        "CLIENTS_ON_TRACK": "Update manually",
        "FOLLOWERS_GAINED": "0",
        "FOLLOWERS_PCT": "0",
        "FOLLOWERS_ON_TRACK": "TRACKING",
        "CONVERSION_RATE": "Update manually",
        "CONVERSION_ON_TRACK": "TRACKING",
        "TASK_COMPLETION": str(int(len(done_this_week) / max(len(done_this_week) + needs_action_count, 1) * 100)),
        "TASKS_ON_TRACK": "GREEN" if needs_action_count < 10 else "YELLOW",
        "SYSTEM_UPTIME": "Check Logs/orchestrator.log",
        "UPTIME_ON_TRACK": "Check logs"
    }

    return data


# ─── Briefing Generation ──────────────────────────────────────────────────────

def generate_briefing() -> Path:
    """
    Generate the CEO briefing by reading the template and filling in data.

    Returns:
        Path to the generated briefing file.
    """
    logger.info("Starting CEO briefing generation...")

    now = datetime.now()
    briefing_filename = BRIEFINGS_DIR / f"BRIEFING_{now.strftime('%Y%m%d_%H%M%S')}.md"

    # Collect all data
    logger.info("Collecting briefing data...")
    with graceful_degradation("collect briefing data", logger=logger, create_alert=True) as ctx:
        data = collect_briefing_data()
        ctx["result"] = data

    if not data:
        # If data collection failed, create a minimal emergency briefing
        logger.warning("Data collection failed. Generating minimal briefing.")
        data = {
            "BRIEFING_DATE": now.strftime("%Y-%m-%d"),
            "GENERATED_AT": now.strftime("%Y-%m-%d %H:%M:%S"),
            "OVERALL_STATUS": "UNKNOWN",
            "CRITICAL_ISSUES_COUNT": "0",
            "PENDING_DECISIONS_COUNT": "0",
            "EXECUTIVE_SUMMARY_TEXT": "Data collection failed. Please check system logs.",
            "NEXT_BRIEFING_DATE": (now + timedelta(days=7)).strftime("%Y-%m-%d")
        }

    # Load template
    template_content = ""
    if TEMPLATE_FILE.exists():
        with graceful_degradation("read briefing template", logger=logger, create_alert=False) as tmpl_ctx:
            template_content = read_file_content(TEMPLATE_FILE, max_chars=50000)
            tmpl_ctx["result"] = template_content
    else:
        logger.warning("CEO_Briefing_Template.md not found. Using inline template.")
        template_content = generate_fallback_briefing_content(data, now)

    # Replace all template placeholders with actual data
    briefing_content = template_content
    for key, value in data.items():
        placeholder = "{" + key + "}"
        briefing_content = briefing_content.replace(placeholder, str(value))

    # Add generation metadata header
    header = f"""<!-- CEO Briefing - Generated {now.strftime('%Y-%m-%d at %H:%M:%S')} by briefing_generator.py -->
<!-- AI Employee System v1.0 -->

"""
    briefing_content = header + briefing_content

    # Save the briefing
    BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)
    with open(briefing_filename, "w", encoding="utf-8") as f:
        f.write(briefing_content)

    logger.info("CEO briefing saved: %s", briefing_filename)
    log_system_event("BRIEFING_GENERATED", f"Saved to {briefing_filename.name}", logger)

    return briefing_filename


def generate_fallback_briefing_content(data: dict, now: datetime) -> str:
    """Generate a minimal briefing if the template file is missing."""
    return f"""# CEO Briefing - {data.get('BRIEFING_DATE', now.strftime('%Y-%m-%d'))}

**Generated:** {data.get('GENERATED_AT', now.strftime('%Y-%m-%d %H:%M:%S'))}
**Status:** {data.get('OVERALL_STATUS', 'UNKNOWN')}

---

## Executive Summary

{data.get('EXECUTIVE_SUMMARY_TEXT', 'System generated briefing. Review logs for details.')}

---

## Pending Actions

- Critical Issues: {data.get('CRITICAL_ISSUES_COUNT', '0')}
- Items Pending Your Approval: {data.get('PENDING_DECISIONS_COUNT', '0')}

---

*Note: CEO_Briefing_Template.md was not found. Restore the template for full briefings.*
*Next briefing: {data.get('NEXT_BRIEFING_DATE', 'Next scheduled time')}*
"""


# ─── Entry Point ─────────────────────────────────────────────────────────────

def main() -> None:
    """Main entry point for briefing generation."""
    logger.info("=== Briefing Generator Starting ===")

    try:
        briefing_file = generate_briefing()
        logger.info("=== Briefing Generator Complete ===")
        logger.info("Briefing file: %s", briefing_file)
    except Exception as exc:
        logger.error("Briefing generation failed: %s", str(exc))
        create_critical_alert(
            "Briefing Generation Failed",
            f"Could not generate CEO briefing: {str(exc)}\nCheck Logs/briefing.log for details.",
            "briefing_generator.py",
            logger=logger
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
