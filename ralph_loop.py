# ralph_loop.py
# Iterative task execution loop for the AI Employee system.
# Takes a task file path as a command-line argument, calls the Claude CLI
# to work on the task, and checks if the task has been moved to Done/.
# Iterates up to MAX_ITERATIONS times until the task is marked complete.

import os
import sys
import subprocess
import shutil
import time
import argparse
from pathlib import Path
from datetime import datetime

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
DONE_DIR = BASE_DIR / "Done"
LOGS_DIR = BASE_DIR / "Logs"
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"

MAX_ITERATIONS = 10
ITERATION_DELAY = 5        # Seconds between iterations
CLAUDE_TIMEOUT = 300       # Seconds max for a single Claude call (5 minutes)

CLAUDE_COMMAND = "claude"  # The Claude CLI command

logger = setup_logging("ralph_loop", "ralph_loop.log")


# ─── Task File Utilities ───────────────────────────────────────────────────────

def read_task_file(task_path: Path) -> str:
    """Read the content of a task file."""
    try:
        with open(task_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as exc:
        logger.error("Could not read task file '%s': %s", task_path, str(exc))
        return ""


def update_task_status(task_path: Path, status: str, notes: str = "") -> None:
    """
    Update the Status field in a task markdown file.

    Args:
        task_path: Path to the task file.
        status: New status string (e.g., IN_PROGRESS, COMPLETE, FAILED).
        notes: Optional notes to append.
    """
    try:
        content = read_task_file(task_path)
        if not content:
            return

        # Replace status line
        import re
        new_content = re.sub(
            r'\*\*Status:\*\*\s+\S+',
            f'**Status:** {status}',
            content
        )

        # Append iteration notes if provided
        if notes:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            iteration_note = f"\n\n---\n\n## Iteration Log\n\n**{timestamp}** - {notes}\n"
            if "## Iteration Log" in new_content:
                # Append to existing log
                new_content += f"\n**{timestamp}** - {notes}\n"
            else:
                new_content += iteration_note

        with open(task_path, "w", encoding="utf-8") as f:
            f.write(new_content)

    except OSError as exc:
        logger.error("Could not update task file '%s': %s", task_path, str(exc))


def is_task_in_done_folder(task_path: Path) -> bool:
    """
    Check if the task file (or a copy of it) has been moved to the Done/ folder.

    Checks:
    1. The file's parent directory is Done/
    2. A file with the same name exists in Done/

    Args:
        task_path: Original path of the task file.

    Returns:
        True if the task appears to be completed.
    """
    # Check if the file itself is now in Done/
    if task_path.parent.resolve() == DONE_DIR.resolve():
        return True

    # Check if a copy/moved version exists in Done/
    done_path = DONE_DIR / task_path.name
    if done_path.exists():
        logger.info("Task found in Done/ folder: %s", done_path.name)
        return True

    # Check if the original task file no longer exists (moved away)
    if not task_path.exists():
        # Verify it's in Done/ specifically
        if done_path.exists():
            return True
        logger.warning(
            "Task file '%s' no longer exists but is not in Done/. "
            "It may have been moved to another folder.",
            task_path.name
        )
        # Treat missing file as completed (conservative assumption)
        return True

    return False


def move_task_to_done(task_path: Path) -> Path:
    """
    Move a task file to the Done/ directory.

    Args:
        task_path: Source path of the task file.

    Returns:
        New path in Done/.
    """
    DONE_DIR.mkdir(parents=True, exist_ok=True)
    destination = DONE_DIR / task_path.name

    # Handle name conflicts
    if destination.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stem = task_path.stem
        suffix = task_path.suffix
        destination = DONE_DIR / f"{stem}_{timestamp}{suffix}"

    shutil.move(str(task_path), str(destination))
    logger.info("Task moved to Done/: %s", destination.name)
    return destination


# ─── Claude CLI Integration ────────────────────────────────────────────────────

def build_claude_prompt(task_content: str, task_path: Path, iteration: int) -> str:
    """
    Build the prompt to send to Claude for working on a task.

    Args:
        task_content: Full content of the task file.
        task_path: Path to the task file.
        iteration: Current iteration number.

    Returns:
        Formatted prompt string.
    """
    prompt = f"""You are a Gold Tier AI Employee working on a business task.
Your job is to process this task completely and thoroughly.

TASK FILE: {task_path.name}
ITERATION: {iteration}/{MAX_ITERATIONS}
BASE DIRECTORY: {BASE_DIR}

TASK CONTENT:
---
{task_content}
---

INSTRUCTIONS:
1. Read the task content above carefully
2. Determine what action needs to be taken based on the task type and content
3. Execute the appropriate action:
   - If it's an email task: draft a response or determine required action
   - If it's a file task: process and categorize the file
   - If it's a WhatsApp task: draft a response or log the required action
   - If it's an alert: investigate and suggest resolution steps
4. After completing the work:
   - If the task is COMPLETE: move the task file to {DONE_DIR}
     Command to move: use the mv/move command or indicate the task is done
   - If the task needs HUMAN APPROVAL: move it to {BASE_DIR / 'Pending_Approval'}
   - If the task is BLOCKED: update the Status field and add blocking reason

COMPLETION CRITERIA:
- Task is complete when all action items in the task file have been addressed
- Move the completed task file to: {DONE_DIR}
- If you cannot complete the task, explain why and what is needed

Reference files for context:
- Company policies: {BASE_DIR / 'Company_Handbook.md'}
- Business goals: {BASE_DIR / 'Business_Goals.md'}
- Dashboard: {BASE_DIR / 'Dashboard.md'}

Please work on this task now and indicate when complete."""

    return prompt


def call_claude_cli(prompt: str, task_path: Path) -> tuple:
    """
    Call the Claude CLI with the task prompt.

    Args:
        prompt: The prompt to send to Claude.
        task_path: Path to the task file (passed as context).

    Returns:
        Tuple of (success: bool, output: str, exit_code: int)
    """
    # Try different ways to call Claude CLI
    claude_commands = [
        CLAUDE_COMMAND,
        "claude",
        os.path.join(os.path.expanduser("~"), ".npm", "bin", "claude"),
        os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "npm", "claude"),
        os.path.join(os.path.expanduser("~"), "AppData", "Local", "npm", "claude")
    ]

    # Write prompt to a temp file for claude to read
    prompt_file = BASE_DIR / "Logs" / f"ralph_prompt_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with open(prompt_file, "w", encoding="utf-8") as f:
            f.write(prompt)

        # Try each possible claude command location
        for cmd in claude_commands:
            try:
                if not shutil.which(cmd) and not Path(cmd).exists():
                    continue

                logger.info("Calling Claude CLI: %s", cmd)

                result = subprocess.run(
                    [cmd, "--print", prompt],
                    capture_output=True,
                    text=True,
                    timeout=CLAUDE_TIMEOUT,
                    cwd=str(BASE_DIR),
                    env=os.environ.copy()
                )

                output = result.stdout.strip()
                if result.stderr:
                    logger.debug("Claude stderr: %s", result.stderr[:500])

                if result.returncode == 0 and output:
                    logger.info("Claude CLI responded successfully (%d chars)", len(output))
                    return True, output, result.returncode

                logger.warning(
                    "Claude CLI returned code %d. Output: %s",
                    result.returncode, output[:200] if output else "(empty)"
                )

            except FileNotFoundError:
                continue
            except subprocess.TimeoutExpired:
                logger.error("Claude CLI timed out after %d seconds.", CLAUDE_TIMEOUT)
                return False, "Claude CLI timed out", -1
            except Exception as exc:
                logger.warning("Error with claude command '%s': %s", cmd, str(exc))
                continue

        # If we get here, no claude command worked
        logger.error("Claude CLI not found. Tried: %s", ", ".join(claude_commands[:3]))
        logger.info("Install Claude CLI: https://docs.anthropic.com/en/docs/claude-code")
        return False, "Claude CLI not found or not installed", -1

    finally:
        # Clean up temp prompt file
        with graceful_degradation("cleanup prompt file", logger=logger, create_alert=False):
            if prompt_file.exists():
                prompt_file.unlink()


def parse_claude_response(response: str, task_path: Path) -> dict:
    """
    Parse Claude's response to determine what actions were taken.

    Args:
        response: Claude's text response.
        task_path: The task file being processed.

    Returns:
        Dict with keys: completed (bool), needs_approval (bool), blocked (bool), notes (str)
    """
    response_lower = response.lower()

    # Check for completion signals
    completed_signals = [
        "task complete", "task is complete", "completed successfully",
        "moved to done", "task done", "finished", "task has been completed",
        "i have completed", "action complete"
    ]

    approval_signals = [
        "needs approval", "requires approval", "pending approval",
        "moved to pending_approval", "awaiting ceo", "requires ceo review",
        "needs ceo decision"
    ]

    blocked_signals = [
        "blocked", "cannot complete", "unable to complete",
        "missing information", "requires human", "need more information"
    ]

    completed = any(signal in response_lower for signal in completed_signals)
    needs_approval = any(signal in response_lower for signal in approval_signals)
    blocked = any(signal in response_lower for signal in blocked_signals)

    # Extract a brief summary (first 200 chars of response)
    notes = response[:200].replace("\n", " ").strip()

    return {
        "completed": completed or needs_approval,  # Approval-needed is also a "completed" state
        "needs_approval": needs_approval,
        "blocked": blocked,
        "notes": notes,
        "full_response": response
    }


# ─── Main Loop ────────────────────────────────────────────────────────────────

def run_ralph_loop(task_file_path: str, max_iterations: int = None, iteration_delay: float = None) -> dict:
    """
    Main execution loop for processing a task with Claude.

    Args:
        task_file_path: Path to the task markdown file to process.
        max_iterations: Override for MAX_ITERATIONS module constant.
        iteration_delay: Override for ITERATION_DELAY module constant.

    Returns:
        Dict with result: {success, iterations, final_status, task_path}
    """
    _max_iterations = max_iterations if max_iterations is not None else MAX_ITERATIONS
    _iteration_delay = iteration_delay if iteration_delay is not None else ITERATION_DELAY

    task_path = Path(task_file_path).resolve()

    logger.info("=== Ralph Loop Starting ===")
    logger.info("Task file: %s", task_path)
    logger.info("Max iterations: %d", _max_iterations)

    # Validate task file exists
    if not task_path.exists():
        logger.error("Task file does not exist: %s", task_path)
        return {"success": False, "iterations": 0, "final_status": "FILE_NOT_FOUND", "task_path": task_path}

    log_system_event("RALPH_LOOP_START", f"Processing task: {task_path.name}", logger)

    # Main iteration loop
    for iteration in range(1, _max_iterations + 1):
        logger.info("--- Iteration %d/%d ---", iteration, _max_iterations)

        # Check if task was already completed (perhaps by a previous iteration)
        if is_task_in_done_folder(task_path):
            logger.info("Task is already in Done/ folder. Loop complete.")
            log_system_event("RALPH_LOOP_COMPLETE", f"Task completed after {iteration-1} iterations", logger)
            return {
                "success": True,
                "iterations": iteration - 1,
                "final_status": "COMPLETED",
                "task_path": task_path
            }

        # Read current task content
        task_content = read_task_file(task_path)
        if not task_content:
            logger.error("Could not read task file on iteration %d. Stopping.", iteration)
            break

        # Update task status to IN_PROGRESS
        update_task_status(task_path, "IN_PROGRESS", f"Ralph loop iteration {iteration} started")

        # Build and send prompt to Claude
        logger.info("Sending task to Claude CLI (iteration %d)...", iteration)
        prompt = build_claude_prompt(task_content, task_path, iteration)

        claude_success, claude_output, exit_code = call_claude_cli(prompt, task_path)

        if not claude_success:
            logger.warning("Claude CLI call failed on iteration %d.", iteration)

            if iteration == _max_iterations:
                update_task_status(
                    task_path,
                    "FAILED",
                    f"Ralph loop exhausted {_max_iterations} iterations. Claude CLI unavailable."
                )
                logger.error("Max iterations reached. Task not completed.")
                break

            # Log the failure and try again after delay
            update_task_status(
                task_path,
                "RETRY",
                f"Claude CLI failed on iteration {iteration}. Will retry."
            )
            logger.info("Waiting %d seconds before retry...", _iteration_delay * 2)
            time.sleep(_iteration_delay * 2)
            continue

        # Log Claude's response
        logger.info("Claude responded (%d chars). Parsing response...", len(claude_output))
        logger.debug("Claude response preview: %s", claude_output[:300])

        # Save Claude's full response to logs
        response_log = LOGS_DIR / f"claude_response_{task_path.stem}_{iteration}.txt"
        with graceful_degradation("save claude response", logger=logger, create_alert=False):
            with open(response_log, "w", encoding="utf-8") as f:
                f.write(f"Iteration: {iteration}\n")
                f.write(f"Task: {task_path.name}\n")
                f.write(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("=" * 60 + "\n")
                f.write(claude_output)

        # Parse response to determine next action
        parse_result = parse_claude_response(claude_output, task_path)

        if parse_result["needs_approval"]:
            logger.info("Task requires approval. Moving to Pending_Approval/...")
            pending_dir = BASE_DIR / "Pending_Approval"
            pending_dir.mkdir(parents=True, exist_ok=True)
            destination = pending_dir / task_path.name

            with graceful_degradation("move task to pending approval", logger=logger, create_alert=True):
                shutil.move(str(task_path), str(destination))
                logger.info("Task moved to Pending_Approval/: %s", destination.name)
                log_system_event("TASK_NEEDS_APPROVAL", f"{task_path.name} moved to Pending_Approval/", logger)

            return {
                "success": True,
                "iterations": iteration,
                "final_status": "PENDING_APPROVAL",
                "task_path": destination
            }

        if parse_result["completed"]:
            logger.info("Task marked as completed by Claude. Moving to Done/...")
            update_task_status(task_path, "COMPLETE", parse_result["notes"])

            with graceful_degradation("move task to done", logger=logger, create_alert=True):
                done_path = move_task_to_done(task_path)
                logger.info("Task completed and moved to Done/: %s", done_path.name)
                log_system_event("TASK_COMPLETED", f"{task_path.name} completed after {iteration} iterations", logger)

            return {
                "success": True,
                "iterations": iteration,
                "final_status": "COMPLETED",
                "task_path": done_path
            }

        if parse_result["blocked"]:
            logger.warning("Task is blocked. Updating status...")
            update_task_status(
                task_path,
                "BLOCKED",
                f"Iteration {iteration}: {parse_result['notes']}"
            )

            if iteration >= 3:
                # After 3 blocked iterations, escalate
                logger.warning("Task has been blocked for %d iterations. Escalating...", iteration)
                create_critical_alert(
                    f"Task Blocked: {task_path.name}",
                    f"Task '{task_path.name}' has been blocked for {iteration} iterations.\n"
                    f"Last Claude note: {parse_result['notes']}\n"
                    f"Manual review required.",
                    "ralph_loop.py",
                    logger=logger
                )

        # Check Done/ folder one more time before next iteration
        if is_task_in_done_folder(task_path):
            logger.info("Task found in Done/ folder after iteration %d.", iteration)
            return {
                "success": True,
                "iterations": iteration,
                "final_status": "COMPLETED",
                "task_path": DONE_DIR / task_path.name
            }

        if iteration < _max_iterations:
            logger.info("Iteration %d complete. Waiting %d seconds...", iteration, _iteration_delay)
            time.sleep(_iteration_delay)

    # Exhausted all iterations
    logger.error("Ralph loop exhausted all %d iterations without completing task: %s", _max_iterations, task_path.name)

    if task_path.exists():
        update_task_status(
            task_path,
            "MAX_ITERATIONS_REACHED",
            f"Ralph loop ran {_max_iterations} iterations without completing. Manual review required."
        )

    create_critical_alert(
        f"Task Not Completed After {_max_iterations} Iterations",
        f"Task '{task_path.name}' was not completed after {_max_iterations} iterations.\n"
        "Manual review and intervention required.\n"
        f"Task file location: {task_path}",
        "ralph_loop.py",
        logger=logger
    )

    log_system_event("RALPH_LOOP_FAILED", f"Task {task_path.name} not completed after {_max_iterations} iterations", logger)

    return {
        "success": False,
        "iterations": _max_iterations,
        "final_status": "MAX_ITERATIONS_REACHED",
        "task_path": task_path
    }


# ─── Entry Point ─────────────────────────────────────────────────────────────

def main() -> None:
    """Parse arguments and run the ralph loop."""
    parser = argparse.ArgumentParser(
        description="Ralph Loop - Iterative AI task processor using Claude CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ralph_loop.py Needs_Action/TASK_20260401_120000_document.md
  python ralph_loop.py "C:/Users/IT ZONE_PC/Documents/Golden-Tier-AI-Employee/Needs_Action/EMAIL_20260401_120000_invoice.md"

The script will:
  1. Read the task file
  2. Send it to Claude CLI for processing
  3. Check if the task was moved to Done/ folder
  4. If not, iterate again (max 10 times)
  5. Log all progress to Logs/ralph_loop.log
        """
    )

    parser.add_argument(
        "task_file",
        help="Path to the task markdown file to process (relative or absolute)"
    )

    parser.add_argument(
        "--max-iterations",
        type=int,
        default=MAX_ITERATIONS,
        help=f"Maximum number of iterations (default: {MAX_ITERATIONS})"
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=ITERATION_DELAY,
        help=f"Seconds to wait between iterations (default: {ITERATION_DELAY})"
    )

    args = parser.parse_args()

    # Override module-level settings with CLI args
    # We reassign them as local aliases passed into run_ralph_loop
    effective_max_iterations = args.max_iterations
    effective_delay = args.delay

    # Resolve the task file path
    task_path = Path(args.task_file)
    if not task_path.is_absolute():
        task_path = BASE_DIR / task_path

    if not task_path.exists():
        logger.error("Task file not found: %s", task_path)
        print(f"ERROR: Task file not found: {task_path}")
        sys.exit(1)

    logger.info("Starting Ralph Loop for task: %s", task_path.name)

    result = run_ralph_loop(str(task_path), max_iterations=effective_max_iterations, iteration_delay=effective_delay)

    print(f"\nRalph Loop Result:")
    print(f"  Success: {result['success']}")
    print(f"  Iterations: {result['iterations']}")
    print(f"  Final Status: {result['final_status']}")
    print(f"  Task Path: {result['task_path']}")

    sys.exit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
