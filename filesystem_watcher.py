# filesystem_watcher.py
# Monitors the Drop_Here/ folder using the watchdog library.
# When a file is dropped, creates a TASK_{timestamp}_{filename}.md in Needs_Action/.
# Runs continuously until interrupted.

import os
import sys
import time
import shutil
from pathlib import Path
from datetime import datetime

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileCreatedEvent, FileMovedEvent
except ImportError:
    print("ERROR: watchdog library not installed. Run: pip install watchdog")
    sys.exit(1)

from error_handler import setup_logging, graceful_degradation, create_critical_alert, retry_with_backoff

# Directory configuration
BASE_DIR = Path(__file__).parent.resolve()
DROP_HERE_DIR = BASE_DIR / "Drop_Here"
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"
LOGS_DIR = BASE_DIR / "Logs"

# Logging
logger = setup_logging("filesystem_watcher", "filesystem.log")

# Files to ignore (temp files, system files, etc.)
IGNORED_EXTENSIONS = {".tmp", ".part", ".crdownload", ".download", ".swp", ".lock"}
IGNORED_PREFIXES = {".", "~", "__"}
MAX_PREVIEW_BYTES = 1024  # 1 KB preview for text files


def is_ignored_file(filename: str) -> bool:
    """Return True if the file should be ignored (temp, hidden, or system file)."""
    name = Path(filename).name
    if any(name.startswith(prefix) for prefix in IGNORED_PREFIXES):
        return True
    if Path(filename).suffix.lower() in IGNORED_EXTENSIONS:
        return True
    return False


def read_file_preview(filepath: Path) -> str:
    """
    Attempt to read a text preview of the file.
    Returns a preview string or a description for binary files.
    """
    try:
        size = filepath.stat().st_size
        size_str = f"{size:,} bytes"

        # Try reading as UTF-8 text
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(MAX_PREVIEW_BYTES)

        if len(content) >= MAX_PREVIEW_BYTES:
            content = content[:MAX_PREVIEW_BYTES] + "\n... [preview truncated]"

        return f"File Size: {size_str}\n\n{content}"

    except (UnicodeDecodeError, PermissionError):
        try:
            size = filepath.stat().st_size
            return f"Binary file - Size: {size:,} bytes. Preview not available."
        except OSError:
            return "Could not read file preview."
    except OSError as exc:
        return f"Could not read file: {str(exc)}"


@retry_with_backoff(max_retries=3, base_delay=1.0, logger=logger)
def create_task_file(source_filepath: Path) -> Path:
    """
    Create a TASK markdown file in Needs_Action/ for the dropped file.

    Args:
        source_filepath: Path to the file that was dropped in Drop_Here/.

    Returns:
        Path to the created task file.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_filename = "".join(
        c if c.isalnum() or c in "._- " else "_"
        for c in source_filepath.name
    )[:80]

    task_filename = NEEDS_ACTION_DIR / f"TASK_{timestamp}_{safe_filename}.md"
    preview = read_file_preview(source_filepath)

    try:
        file_stat = source_filepath.stat()
        file_size = f"{file_stat.st_size:,} bytes"
        file_modified = datetime.fromtimestamp(file_stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        file_size = "Unknown"
        file_modified = "Unknown"

    content = f"""# Task: Review Dropped File

**Task ID:** TASK_{timestamp}_{safe_filename}
**Status:** NEW
**Priority:** P2
**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Source:** Filesystem Watcher (Drop_Here monitor)

---

## File Information

| Field | Value |
|-------|-------|
| Original Filename | `{source_filepath.name}` |
| File Extension | `{source_filepath.suffix.lower() or 'none'}` |
| File Size | {file_size} |
| Date Received | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |
| Last Modified | {file_modified} |
| Original Location | `{source_filepath}` |

---

## Content Preview

```
{preview}
```

---

## Action Required

Please review this file and determine:
1. What action needs to be taken
2. Which department or process it relates to
3. Whether it requires CEO approval (per Company_Handbook.md thresholds)
4. Whether it should be moved to a specific folder (Accounting/, Invoices/, etc.)

---

## Processing Instructions

- **If Invoice:** Move to `Invoices/` folder and process per payment policy
- **If Contract:** Move to `Accounting/` folder, route for approval
- **If Social Media Content:** Move to appropriate `Social_Media/` subfolder
- **If Report:** Move to `Reports/` folder
- **If requires approval:** Move to `Pending_Approval/`
- **When complete:** Move this task file to `Done/`

---

*Task created automatically by filesystem_watcher.py*
*Source file is in Drop_Here/ pending processing*
"""

    NEEDS_ACTION_DIR.mkdir(parents=True, exist_ok=True)
    with open(task_filename, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info(
        "Task created: %s | Source: %s | Size: %s",
        task_filename.name, source_filepath.name, file_size
    )
    return task_filename


class DropHereHandler(FileSystemEventHandler):
    """
    Watchdog event handler for the Drop_Here directory.
    Triggers task creation when new files are detected.
    """

    def __init__(self):
        super().__init__()
        self._processing = set()  # Track files currently being processed

    def on_created(self, event: FileCreatedEvent) -> None:
        """Called when a file or directory is created in Drop_Here."""
        if event.is_directory:
            logger.debug("Directory created in Drop_Here (ignored): %s", event.src_path)
            return

        filepath = Path(event.src_path)

        if is_ignored_file(filepath.name):
            logger.debug("Ignored file detected: %s", filepath.name)
            return

        if str(filepath) in self._processing:
            logger.debug("File already being processed: %s", filepath.name)
            return

        self._processing.add(str(filepath))
        logger.info("New file detected in Drop_Here: %s", filepath.name)

        # Brief wait to ensure file write is complete
        time.sleep(0.5)

        with graceful_degradation(
            f"create task for {filepath.name}",
            logger=logger,
            create_alert=True
        ):
            # Wait for file to become accessible (handles slow file copies)
            max_wait = 10
            waited = 0
            while waited < max_wait:
                try:
                    filepath.stat()
                    break
                except OSError:
                    time.sleep(0.5)
                    waited += 0.5

            task_file = create_task_file(filepath)
            logger.info("Successfully created task: %s", task_file.name)

        self._processing.discard(str(filepath))

    def on_moved(self, event: FileMovedEvent) -> None:
        """Called when a file is moved into Drop_Here."""
        if event.is_directory:
            return

        dest_path = Path(event.dest_path)
        # Only process if the destination is in Drop_Here
        if DROP_HERE_DIR in dest_path.parents or dest_path.parent == DROP_HERE_DIR:
            if not is_ignored_file(dest_path.name):
                logger.info("File moved into Drop_Here: %s", dest_path.name)
                self.on_created(type('FakeEvent', (), {
                    'src_path': str(dest_path),
                    'is_directory': False
                })())


def process_existing_files() -> None:
    """
    Process any files that were dropped while the watcher was not running.
    Runs once at startup.
    """
    logger.info("Checking Drop_Here for existing files...")
    existing_files = [
        f for f in DROP_HERE_DIR.iterdir()
        if f.is_file() and not is_ignored_file(f.name)
    ]

    if not existing_files:
        logger.info("No existing files found in Drop_Here.")
        return

    logger.info("Found %d existing file(s) in Drop_Here to process.", len(existing_files))

    for filepath in existing_files:
        with graceful_degradation(
            f"process existing file {filepath.name}",
            logger=logger,
            create_alert=True
        ):
            task_file = create_task_file(filepath)
            logger.info("Created task for existing file: %s -> %s", filepath.name, task_file.name)


def run_filesystem_watcher() -> None:
    """
    Main entry point. Sets up the watchdog observer and runs it continuously.
    """
    logger.info("=== Filesystem Watcher Starting ===")
    logger.info("Base directory: %s", BASE_DIR)
    logger.info("Monitoring: %s", DROP_HERE_DIR)
    logger.info("Tasks will be created in: %s", NEEDS_ACTION_DIR)

    # Ensure required directories exist
    DROP_HERE_DIR.mkdir(parents=True, exist_ok=True)
    NEEDS_ACTION_DIR.mkdir(parents=True, exist_ok=True)

    # Process files dropped while watcher was offline
    with graceful_degradation("process existing files at startup", logger=logger, create_alert=False):
        process_existing_files()

    # Set up watchdog observer
    event_handler = DropHereHandler()
    observer = Observer()
    observer.schedule(event_handler, str(DROP_HERE_DIR), recursive=False)

    try:
        observer.start()
        logger.info("Watchdog observer started. Watching Drop_Here for new files...")
        logger.info("Press Ctrl+C to stop.")

        while True:
            time.sleep(1)
            if not observer.is_alive():
                logger.error("Watchdog observer thread died unexpectedly. Restarting...")
                observer.stop()
                observer = Observer()
                observer.schedule(event_handler, str(DROP_HERE_DIR), recursive=False)
                observer.start()
                logger.info("Watchdog observer restarted.")

    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received. Stopping filesystem watcher...")
    except Exception as exc:
        logger.error("Unexpected error in filesystem watcher: %s", str(exc))
        create_critical_alert(
            "Filesystem Watcher Crashed",
            f"The filesystem watcher encountered an unrecoverable error: {str(exc)}",
            "filesystem_watcher.py",
            logger=logger
        )
        raise
    finally:
        observer.stop()
        observer.join()
        logger.info("=== Filesystem Watcher Stopped ===")


if __name__ == "__main__":
    run_filesystem_watcher()
