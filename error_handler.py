# error_handler.py
# Central error handling, retry logic, and logging setup for the AI Employee system.
# Import this module in all other scripts.

import logging
import time
import functools
import traceback
import os
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime
from typing import Callable, Any, Optional, Type

# Base directory for the entire system
BASE_DIR = Path(__file__).parent.resolve()
NEEDS_ACTION_DIR = BASE_DIR / "Needs_Action"
LOGS_DIR = BASE_DIR / "Logs"


def setup_logging(log_name: str, log_file: str, level: str = None) -> logging.Logger:
    """
    Configure and return a named logger that writes to both console and a log file.

    Args:
        log_name: The logger name (usually the script name without extension).
        log_file: The log file name (e.g., 'filesystem.log').
        level: Optional log level string. Falls back to LOG_LEVEL env var, then INFO.

    Returns:
        A configured logging.Logger instance.
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    log_level_str = level or os.environ.get("LOG_LEVEL", "INFO")
    numeric_level = getattr(logging, log_level_str.upper(), logging.INFO)

    logger = logging.getLogger(log_name)
    logger.setLevel(numeric_level)

    # Avoid adding duplicate handlers if logger already configured
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # File handler
    file_handler = logging.FileHandler(
        LOGS_DIR / log_file,
        encoding="utf-8",
        mode="a"
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def retry_with_backoff(
    max_retries: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_factor: float = 2.0,
    exceptions: tuple = (Exception,),
    logger: Optional[logging.Logger] = None
) -> Callable:
    """
    Decorator that retries a function with exponential backoff on failure.

    Args:
        max_retries: Maximum number of retry attempts (default 5).
        base_delay: Initial delay in seconds between retries (default 1.0).
        max_delay: Maximum delay cap in seconds (default 60.0).
        backoff_factor: Multiplier applied to delay after each failure (default 2.0).
        exceptions: Tuple of exception types to catch and retry on.
        logger: Optional logger to use; creates a default one if not provided.

    Returns:
        Decorated function with retry logic.
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            _logger = logger or logging.getLogger(func.__module__)
            delay = base_delay
            last_exception = None

            for attempt in range(1, max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exception = exc
                    if attempt == max_retries:
                        _logger.error(
                            "Function '%s' failed after %d attempts. Last error: %s",
                            func.__name__, max_retries, str(exc)
                        )
                        raise

                    _logger.warning(
                        "Function '%s' attempt %d/%d failed: %s. Retrying in %.1f seconds...",
                        func.__name__, attempt, max_retries, str(exc), delay
                    )
                    time.sleep(delay)
                    delay = min(delay * backoff_factor, max_delay)

            # Should not reach here, but raise last exception as safety
            raise last_exception  # type: ignore

        return wrapper
    return decorator


@contextmanager
def graceful_degradation(
    operation_name: str,
    logger: Optional[logging.Logger] = None,
    fallback_value: Any = None,
    create_alert: bool = True
):
    """
    Context manager that catches exceptions, logs them, and optionally
    creates an alert file in Needs_Action/. Allows the system to continue
    running even when a non-critical operation fails.

    Args:
        operation_name: Human-readable name for the operation (used in logs/alerts).
        logger: Optional logger instance.
        fallback_value: Value to use if the operation fails (yielded as result).
        create_alert: Whether to create an alert file in Needs_Action/ on error.

    Yields:
        A mutable dict with key 'result' that the caller can set.

    Example:
        with graceful_degradation("read config", logger=log) as ctx:
            ctx['result'] = read_config()
        value = ctx.get('result', default_config)
    """
    _logger = logger or logging.getLogger("graceful_degradation")
    ctx = {"result": fallback_value, "error": None}

    try:
        yield ctx
    except Exception as exc:
        ctx["error"] = exc
        _logger.error(
            "Graceful degradation triggered for '%s': %s",
            operation_name,
            str(exc)
        )
        _logger.debug("Traceback: %s", traceback.format_exc())

        if create_alert:
            _create_alert_file(operation_name, exc, _logger)


def _create_alert_file(operation_name: str, exception: Exception, logger: logging.Logger) -> None:
    """
    Creates a markdown alert file in Needs_Action/ describing a critical error.

    Args:
        operation_name: Name of the operation that failed.
        exception: The exception that was raised.
        logger: Logger for recording file creation status.
    """
    try:
        NEEDS_ACTION_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(c if c.isalnum() or c in "._- " else "_" for c in operation_name)
        alert_filename = NEEDS_ACTION_DIR / f"ALERT_{timestamp}_{safe_name[:50]}.md"

        tb = traceback.format_exc()
        content = f"""# SYSTEM ALERT - Critical Error

**Alert Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Status:** NEW
**Priority:** P0 - CRITICAL

---

## Operation Failed

**Operation:** {operation_name}
**Error Type:** {type(exception).__name__}
**Error Message:** {str(exception)}

---

## Traceback

```
{tb}
```

---

## Recommended Actions

1. Review the relevant log file in the Logs/ folder
2. Check if the affected service (Gmail, WhatsApp, Filesystem) is running
3. Verify credentials and configuration in .env file
4. Restart the orchestrator if the issue persists: `python orchestrator.py`
5. Check system resources (disk space, memory, network)

---

*Alert created automatically by error_handler.py*
*Move to Done/ once resolved*
"""
        with open(alert_filename, "w", encoding="utf-8") as f:
            f.write(content)

        logger.info("Alert file created: %s", alert_filename)

    except Exception as file_exc:
        logger.error(
            "Failed to create alert file for '%s': %s",
            operation_name, str(file_exc)
        )


def create_critical_alert(
    title: str,
    message: str,
    source: str,
    logger: Optional[logging.Logger] = None
) -> Path:
    """
    Manually create a critical alert file in Needs_Action/.
    Use this when you want to flag something important without raising an exception.

    Args:
        title: Short title for the alert.
        message: Detailed message describing the issue.
        source: Name of the script or component creating the alert.
        logger: Optional logger.

    Returns:
        Path to the created alert file.
    """
    _logger = logger or logging.getLogger("error_handler")

    try:
        NEEDS_ACTION_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(c if c.isalnum() or c in "._- " else "_" for c in title)
        alert_filename = NEEDS_ACTION_DIR / f"ALERT_{timestamp}_{safe_title[:50]}.md"

        content = f"""# SYSTEM ALERT

**Alert Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Source:** {source}
**Status:** NEW
**Priority:** P0 - CRITICAL

---

## {title}

{message}

---

*Alert created by {source}*
*Move to Done/ once resolved*
"""
        with open(alert_filename, "w", encoding="utf-8") as f:
            f.write(content)

        _logger.warning("Critical alert created: %s", alert_filename.name)
        return alert_filename

    except Exception as exc:
        _logger.error("Failed to create critical alert '%s': %s", title, str(exc))
        raise


def log_system_event(
    event_type: str,
    description: str,
    logger: Optional[logging.Logger] = None
) -> None:
    """
    Log a structured system event. Useful for audit trails and dashboard updates.

    Args:
        event_type: Category of event (e.g., 'TASK_CREATED', 'EMAIL_PROCESSED').
        description: Human-readable description of what happened.
        logger: Optional logger.
    """
    _logger = logger or logging.getLogger("system_events")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _logger.info("[EVENT] %s | %s | %s", timestamp, event_type, description)


if __name__ == "__main__":
    # Self-test for error_handler module
    test_logger = setup_logging("error_handler_test", "test.log")
    test_logger.info("error_handler module loaded and functional")

    # Test retry decorator
    attempt_count = 0

    @retry_with_backoff(max_retries=3, base_delay=0.1, logger=test_logger)
    def flaky_function():
        global attempt_count
        attempt_count += 1
        if attempt_count < 3:
            raise ValueError("Simulated transient error")
        return "Success after retries"

    result = flaky_function()
    test_logger.info("Retry test result: %s (took %d attempts)", result, attempt_count)

    # Test graceful degradation
    with graceful_degradation("test_operation", logger=test_logger, create_alert=False) as ctx:
        raise RuntimeError("Simulated degraded failure")
    test_logger.info("Graceful degradation test passed. Error captured: %s", ctx.get("error"))

    test_logger.info("All error_handler tests passed.")
