# scheduler.py
# Manages scheduled tasks for the AI Employee system.
# - Daily 8 AM: trigger briefing generation
# - Every 2 hours: trigger email check
# - Sunday 10 PM: trigger weekly audit
# Uses the 'schedule' library for clean, human-readable scheduling.

import os
import sys
import time
import subprocess
import threading
from pathlib import Path
from datetime import datetime

try:
    import schedule
except ImportError:
    print("ERROR: schedule library not installed. Run: pip install schedule")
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
    log_system_event,
    retry_with_backoff
)

# ─── Configuration ─────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
LOGS_DIR = BASE_DIR / "Logs"
BRIEFINGS_DIR = BASE_DIR / "Briefings"
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"
DONE_DIR = BASE_DIR / "Done"
REPORTS_DIR = BASE_DIR / "Reports"

BRIEFING_TIME = os.environ.get("BRIEFING_SCHEDULE_TIME", "08:00")
EMAIL_CHECK_INTERVAL_HOURS = 2
AUDIT_DAY = os.environ.get("AUDIT_SCHEDULE_DAY", "sunday")
AUDIT_TIME = os.environ.get("AUDIT_SCHEDULE_TIME", "22:00")

PYTHON_EXECUTABLE = sys.executable  # Use same Python as current process

logger = setup_logging("scheduler", "scheduler.log")

# Lock to prevent concurrent execution of the same job
_job_locks = {}
_job_lock_mutex = threading.Lock()


# ─── Job Runner Utilities ────────────────────────────────────────────────────────

def acquire_job_lock(job_name: str) -> bool:
    """
    Acquire a lock for a job to prevent concurrent execution.

    Returns:
        True if lock acquired, False if job is already running.
    """
    with _job_lock_mutex:
        if _job_locks.get(job_name, False):
            logger.warning("Job '%s' is already running. Skipping this trigger.", job_name)
            return False
        _job_locks[job_name] = True
        return True


def release_job_lock(job_name: str) -> None:
    """Release the lock for a job."""
    with _job_lock_mutex:
        _job_locks[job_name] = False


def run_script_subprocess(script_name: str, args: list = None, timeout: int = 300) -> bool:
    """
    Run a Python script as a subprocess.

    Args:
        script_name: Script filename (relative to BASE_DIR).
        args: Optional list of command-line arguments.
        timeout: Maximum seconds to wait for the script to complete.

    Returns:
        True if script completed successfully (exit code 0), False otherwise.
    """
    script_path = BASE_DIR / script_name
    cmd = [PYTHON_EXECUTABLE, str(script_path)] + (args or [])

    logger.info("Running script: %s %s", script_name, " ".join(args or []))

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(BASE_DIR)
        )

        if result.returncode == 0:
            logger.info("Script '%s' completed successfully.", script_name)
            if result.stdout:
                logger.debug("Script stdout: %s", result.stdout[:500])
            return True
        else:
            logger.error(
                "Script '%s' exited with code %d. stderr: %s",
                script_name, result.returncode,
                result.stderr[:500] if result.stderr else "(none)"
            )
            return False

    except subprocess.TimeoutExpired:
        logger.error("Script '%s' timed out after %d seconds.", script_name, timeout)
        return False
    except FileNotFoundError:
        logger.error("Script not found: %s", script_path)
        return False
    except Exception as exc:
        logger.error("Error running script '%s': %s", script_name, str(exc))
        return False


def run_in_thread(func):
    """Decorator to run a job function in a background thread."""
    def wrapper(*args, **kwargs):
        thread = threading.Thread(target=func, args=args, kwargs=kwargs, daemon=True)
        thread.start()
    return wrapper


# ─── Scheduled Jobs ─────────────────────────────────────────────────────────────

@run_in_thread
def job_generate_briefing() -> None:
    """
    Trigger the daily CEO briefing generation.
    Runs briefing_generator.py as a subprocess.
    """
    job_name = "generate_briefing"
    if not acquire_job_lock(job_name):
        return

    try:
        logger.info("=== SCHEDULED JOB: CEO Briefing Generation ===")
        log_system_event("BRIEFING_TRIGGERED", "Daily 8 AM briefing generation started", logger)

        start_time = datetime.now()
        success = run_script_subprocess("briefing_generator.py", timeout=120)

        duration = (datetime.now() - start_time).total_seconds()

        if success:
            logger.info("Briefing generation completed in %.1f seconds.", duration)
            log_system_event("BRIEFING_COMPLETE", f"Briefing generated successfully in {duration:.1f}s", logger)
        else:
            logger.error("Briefing generation failed.")
            create_critical_alert(
                "Daily Briefing Generation Failed",
                f"The scheduled CEO briefing at {BRIEFING_TIME} failed to generate. "
                "Check Logs/briefing.log for details.",
                "scheduler.py",
                logger=logger
            )

    except Exception as exc:
        logger.error("Unexpected error in briefing job: %s", str(exc))
    finally:
        release_job_lock(job_name)


@run_in_thread
def job_check_emails() -> None:
    """
    Trigger a one-shot email check cycle.
    Note: gmail_watcher.py normally runs continuously as its own process.
    This scheduler job can trigger an on-demand check via a flag file.
    """
    job_name = "check_emails"
    if not acquire_job_lock(job_name):
        return

    try:
        logger.info("=== SCHEDULED JOB: Email Check Cycle ===")
        log_system_event("EMAIL_CHECK_TRIGGERED", "Scheduled 2-hour email check started", logger)

        # Create a trigger file that gmail_watcher can detect
        trigger_file = BASE_DIR / "Logs" / "email_check_trigger.flag"
        LOGS_DIR.mkdir(parents=True, exist_ok=True)

        with open(trigger_file, "w", encoding="utf-8") as f:
            f.write(f"trigger_time={datetime.now().isoformat()}\n")
            f.write(f"triggered_by=scheduler\n")

        logger.info("Email check trigger created. Gmail watcher will process on next cycle.")
        logger.info(
            "Note: For immediate email check, ensure gmail_watcher.py is running continuously."
        )

        log_system_event("EMAIL_CHECK_TRIGGERED", "Email check trigger file written", logger)

    except Exception as exc:
        logger.error("Unexpected error in email check job: %s", str(exc))
    finally:
        release_job_lock(job_name)


@run_in_thread
def job_weekly_audit() -> None:
    """
    Trigger the weekly audit process.
    Scans Done/, Needs_Action/, and generates a weekly report.
    """
    job_name = "weekly_audit"
    if not acquire_job_lock(job_name):
        return

    try:
        logger.info("=== SCHEDULED JOB: Weekly Audit ===")
        log_system_event("WEEKLY_AUDIT_TRIGGERED", "Sunday 10 PM weekly audit started", logger)

        start_time = datetime.now()
        audit_results = perform_weekly_audit()

        duration = (datetime.now() - start_time).total_seconds()
        logger.info("Weekly audit completed in %.1f seconds.", duration)
        log_system_event("WEEKLY_AUDIT_COMPLETE", f"Audit completed in {duration:.1f}s. Results in Reports/Weekly/", logger)

    except Exception as exc:
        logger.error("Unexpected error in weekly audit job: %s", str(exc))
        create_critical_alert(
            "Weekly Audit Failed",
            f"The Sunday weekly audit encountered an error: {str(exc)}",
            "scheduler.py",
            logger=logger
        )
    finally:
        release_job_lock(job_name)


def perform_weekly_audit() -> dict:
    """
    Conduct the weekly audit: count tasks, check overdue items, generate report.

    Returns:
        Dict with audit statistics.
    """
    logger.info("Performing weekly audit...")

    now = datetime.now()
    week_str = now.strftime("%Y-W%W")
    report_filename = REPORTS_DIR / "Weekly" / f"WEEKLY_AUDIT_{now.strftime('%Y%m%d')}.md"

    # Count files in key directories
    def count_files(directory: Path) -> int:
        try:
            return len([f for f in directory.iterdir() if f.is_file()]) if directory.exists() else 0
        except OSError:
            return 0

    def list_recent_files(directory: Path, days: int = 7) -> list:
        """List files modified in the last N days."""
        import os
        cutoff = time.time() - (days * 86400)
        files = []
        if not directory.exists():
            return files
        try:
            for f in directory.iterdir():
                if f.is_file():
                    try:
                        if f.stat().st_mtime > cutoff:
                            files.append({
                                "name": f.name,
                                "modified": datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                            })
                    except OSError:
                        pass
        except OSError:
            pass
        return sorted(files, key=lambda x: x["modified"], reverse=True)

    stats = {
        "needs_action": count_files(NEEDS_ACTION_DIR),
        "done_this_week": len(list_recent_files(DONE_DIR, 7)),
        "done_total": count_files(DONE_DIR),
        "pending_approval": count_files(BASE_DIR / "Pending_Approval"),
        "briefings_this_week": len(list_recent_files(BRIEFINGS_DIR, 7)),
        "week": week_str,
        "audit_date": now.strftime("%Y-%m-%d %H:%M:%S")
    }

    done_files = list_recent_files(DONE_DIR, 7)
    done_table = "\n".join(
        f"| {f['name'][:60]} | {f['modified']} |"
        for f in done_files[:20]
    ) or "| No completed tasks this week | - |"

    needs_action_files = list_recent_files(NEEDS_ACTION_DIR, 7)
    needs_action_table = "\n".join(
        f"| {f['name'][:60]} | {f['modified']} |"
        for f in needs_action_files[:20]
    ) or "| No pending tasks | - |"

    report_content = f"""# Weekly Audit Report

**Week:** {week_str}
**Generated:** {now.strftime('%Y-%m-%d %H:%M:%S')}
**Generated By:** scheduler.py (Sunday 10 PM audit)

---

## Summary Statistics

| Metric | Count |
|--------|-------|
| Tasks in Needs_Action (current) | {stats['needs_action']} |
| Tasks Completed This Week | {stats['done_this_week']} |
| Tasks Completed (All Time) | {stats['done_total']} |
| Items Pending Approval | {stats['pending_approval']} |
| Briefings Generated This Week | {stats['briefings_this_week']} |

---

## Tasks Completed This Week

| Task File | Completed At |
|-----------|-------------|
{done_table}

---

## Current Pending Tasks

| Task File | Received |
|-----------|---------|
{needs_action_table}

---

## System Health This Week

- Log files reviewed: See Logs/ folder for detailed activity
- Briefings generated: {stats['briefings_this_week']} (target: 1 per day Mon-Fri)
- Email processing: See Logs/gmail.log
- WhatsApp processing: See Logs/whatsapp.log
- Filesystem events: See Logs/filesystem.log

---

## Recommendations

{generate_audit_recommendations(stats)}

---

*Report generated automatically by scheduler.py*
*Next weekly audit: Next Sunday at 22:00*
"""

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "Weekly").mkdir(parents=True, exist_ok=True)

    with open(report_filename, "w", encoding="utf-8") as f:
        f.write(report_content)

    logger.info("Weekly audit report saved: %s", report_filename)
    return stats


def generate_audit_recommendations(stats: dict) -> str:
    """Generate actionable recommendations based on audit statistics."""
    recs = []

    if stats["needs_action"] > 10:
        recs.append(f"- HIGH: {stats['needs_action']} tasks in Needs_Action. Review and process urgently.")
    elif stats["needs_action"] > 5:
        recs.append(f"- MEDIUM: {stats['needs_action']} tasks pending in Needs_Action. Review this week.")

    if stats["pending_approval"] > 5:
        recs.append(f"- {stats['pending_approval']} items awaiting CEO approval. Schedule review time.")

    if stats["done_this_week"] == 0:
        recs.append("- WARNING: No tasks completed this week. Review system status and task pipeline.")

    if stats["briefings_this_week"] < 5:
        recs.append(
            f"- Only {stats['briefings_this_week']}/5 briefings generated this week. "
            "Check briefing_generator.py and scheduler status."
        )

    if not recs:
        recs.append("- System appears to be operating normally. No critical issues detected.")

    return "\n".join(recs)


# ─── Schedule Setup ──────────────────────────────────────────────────────────────

def setup_schedule() -> None:
    """
    Configure all scheduled jobs.
    - Daily 8 AM: briefing generation
    - Every 2 hours: email check trigger
    - Sunday 10 PM: weekly audit
    """
    # Daily briefing at 8 AM
    schedule.every().day.at(BRIEFING_TIME).do(job_generate_briefing)
    logger.info("Scheduled: Daily briefing at %s", BRIEFING_TIME)

    # Email check every 2 hours
    schedule.every(EMAIL_CHECK_INTERVAL_HOURS).hours.do(job_check_emails)
    logger.info("Scheduled: Email check every %d hours", EMAIL_CHECK_INTERVAL_HOURS)

    # Weekly audit on Sunday at 10 PM
    getattr(schedule.every(), AUDIT_DAY.lower()).at(AUDIT_TIME).do(job_weekly_audit)
    logger.info("Scheduled: Weekly audit on %s at %s", AUDIT_DAY.capitalize(), AUDIT_TIME)


def run_scheduler() -> None:
    """
    Main entry point. Sets up schedule and runs the event loop continuously.
    """
    logger.info("=== Scheduler Starting ===")
    logger.info("Base directory: %s", BASE_DIR)
    logger.info("Briefing time: %s", BRIEFING_TIME)
    logger.info("Email check interval: every %d hours", EMAIL_CHECK_INTERVAL_HOURS)
    logger.info("Weekly audit: %s at %s", AUDIT_DAY.capitalize(), AUDIT_TIME)

    setup_schedule()

    logger.info("Scheduler running. %d job(s) scheduled.", len(schedule.jobs))
    logger.info("Next jobs:")
    for job in schedule.jobs:
        logger.info("  - %s | next run: %s", str(job), job.next_run)

    log_system_event("SCHEDULER_STARTED", f"Scheduler active with {len(schedule.jobs)} jobs", logger)

    try:
        while True:
            with graceful_degradation("scheduler tick", logger=logger, create_alert=False):
                schedule.run_pending()
            time.sleep(30)  # Check every 30 seconds for pending jobs

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received. Stopping scheduler...")
    except Exception as exc:
        logger.critical("Scheduler crashed: %s", str(exc))
        create_critical_alert(
            "Scheduler Crashed",
            f"The scheduler process crashed with error: {str(exc)}",
            "scheduler.py",
            logger=logger
        )
        raise
    finally:
        schedule.clear()
        logger.info("=== Scheduler Stopped ===")


if __name__ == "__main__":
    run_scheduler()
