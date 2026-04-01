# orchestrator.py
# Master process manager for the Gold Tier AI Employee system.
# Starts all watcher processes, monitors their health, auto-restarts on crash,
# and handles graceful shutdown on SIGINT/SIGTERM.

import os
import sys
import time
import signal
import subprocess
import threading
from pathlib import Path
from datetime import datetime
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
LOGS_DIR = BASE_DIR / "Logs"

PYTHON_EXECUTABLE = sys.executable
HEALTH_CHECK_INTERVAL = 60    # Seconds between health checks
RESTART_DELAY_BASE = 5        # Initial seconds to wait before restarting a crashed process
RESTART_DELAY_MAX = 300       # Maximum seconds to wait before restart (5 minutes)
MAX_RESTART_ATTEMPTS = 10     # Maximum restarts before giving up on a process

logger = setup_logging("orchestrator", "orchestrator.log")

# ─── Process Registry ─────────────────────────────────────────────────────────

MANAGED_PROCESSES = [
    {
        "name": "filesystem_watcher",
        "script": "filesystem_watcher.py",
        "description": "Monitors Drop_Here folder for new files",
        "critical": True,        # Critical processes trigger alerts when they fail
        "restart_on_crash": True
    },
    {
        "name": "gmail_watcher",
        "script": "gmail_watcher.py",
        "description": "Monitors Gmail for unread emails",
        "critical": False,       # May fail legitimately without credentials
        "restart_on_crash": True
    },
    {
        "name": "whatsapp_watcher",
        "script": "whatsapp_watcher.py",
        "description": "Monitors WhatsApp Web for unread messages",
        "critical": False,
        "restart_on_crash": True
    },
    {
        "name": "scheduler",
        "script": "scheduler.py",
        "description": "Manages scheduled tasks and triggers",
        "critical": True,
        "restart_on_crash": True
    }
]


# ─── Process Manager ──────────────────────────────────────────────────────────

class ManagedProcess:
    """
    Represents a single managed subprocess with health tracking and restart logic.
    """

    def __init__(self, config: dict):
        self.name = config["name"]
        self.script = config["script"]
        self.description = config["description"]
        self.critical = config.get("critical", False)
        self.restart_on_crash = config.get("restart_on_crash", True)

        self.process: Optional[subprocess.Popen] = None
        self.start_time: Optional[datetime] = None
        self.restart_count: int = 0
        self.last_restart: Optional[datetime] = None
        self.restart_delay: float = RESTART_DELAY_BASE
        self.is_stopping: bool = False
        self.status: str = "NOT_STARTED"  # NOT_STARTED, RUNNING, CRASHED, STOPPED, GIVING_UP

    def start(self) -> bool:
        """
        Launch the process.

        Returns:
            True if process started successfully, False otherwise.
        """
        script_path = BASE_DIR / self.script

        if not script_path.exists():
            logger.error("Script not found for '%s': %s", self.name, script_path)
            self.status = "STOPPED"
            return False

        try:
            log_file = LOGS_DIR / f"{self.name}_proc.log"
            LOGS_DIR.mkdir(parents=True, exist_ok=True)

            with open(log_file, "a", encoding="utf-8") as log_out:
                self.process = subprocess.Popen(
                    [PYTHON_EXECUTABLE, str(script_path)],
                    stdout=log_out,
                    stderr=subprocess.STDOUT,
                    cwd=str(BASE_DIR),
                    env=os.environ.copy()
                )

            self.start_time = datetime.now()
            self.status = "RUNNING"
            logger.info(
                "Started '%s' (PID: %d) | Script: %s",
                self.name, self.process.pid, self.script
            )
            log_system_event(f"PROCESS_STARTED", f"{self.name} PID={self.process.pid}", logger)
            return True

        except Exception as exc:
            logger.error("Failed to start '%s': %s", self.name, str(exc))
            self.status = "STOPPED"
            return False

    def is_running(self) -> bool:
        """Check if the process is currently alive."""
        if self.process is None:
            return False
        return self.process.poll() is None

    def stop(self, timeout: int = 10) -> None:
        """
        Gracefully stop the process (SIGTERM, then SIGKILL if needed).

        Args:
            timeout: Seconds to wait for graceful shutdown before force-killing.
        """
        self.is_stopping = True
        self.status = "STOPPED"

        if self.process is None or not self.is_running():
            logger.debug("Process '%s' is already stopped.", self.name)
            return

        pid = self.process.pid
        logger.info("Stopping '%s' (PID: %d)...", self.name, pid)

        try:
            self.process.terminate()
            try:
                self.process.wait(timeout=timeout)
                logger.info("Process '%s' (PID: %d) stopped gracefully.", self.name, pid)
            except subprocess.TimeoutExpired:
                logger.warning(
                    "Process '%s' (PID: %d) did not stop in %ds. Force killing...",
                    self.name, pid, timeout
                )
                self.process.kill()
                self.process.wait(timeout=5)
                logger.info("Process '%s' force-killed.", self.name)

        except ProcessLookupError:
            logger.debug("Process '%s' already terminated.", self.name)
        except Exception as exc:
            logger.error("Error stopping '%s': %s", self.name, str(exc))

        log_system_event("PROCESS_STOPPED", f"{self.name} PID={pid}", logger)

    def check_and_restart(self) -> bool:
        """
        Check if the process is still running; restart if it has crashed.

        Returns:
            True if process is healthy or was restarted, False if giving up.
        """
        if self.is_stopping:
            return False

        if self.is_running():
            uptime = (datetime.now() - self.start_time).total_seconds() if self.start_time else 0
            logger.debug(
                "Process '%s' (PID: %d) is healthy. Uptime: %.0fs",
                self.name, self.process.pid, uptime
            )
            return True

        # Process has died
        exit_code = self.process.returncode if self.process else None
        logger.warning(
            "Process '%s' has stopped. Exit code: %s. Restart count: %d/%d",
            self.name, exit_code, self.restart_count, MAX_RESTART_ATTEMPTS
        )
        log_system_event("PROCESS_CRASHED", f"{self.name} exit_code={exit_code}", logger)
        self.status = "CRASHED"

        if not self.restart_on_crash:
            logger.info("Process '%s' is configured not to auto-restart.", self.name)
            self.status = "STOPPED"
            return False

        if self.restart_count >= MAX_RESTART_ATTEMPTS:
            logger.error(
                "Process '%s' has crashed %d times. Giving up on auto-restart.",
                self.name, self.restart_count
            )
            self.status = "GIVING_UP"

            if self.critical:
                create_critical_alert(
                    f"Critical Process '{self.name}' Has Given Up",
                    f"The process '{self.name}' has crashed {self.restart_count} times "
                    f"and will no longer auto-restart. Manual intervention required.\n"
                    f"Script: {self.script}\nLast exit code: {exit_code}",
                    "orchestrator.py",
                    logger=logger
                )
            return False

        # Wait before restarting (exponential backoff)
        logger.info(
            "Waiting %.0f seconds before restarting '%s'...",
            self.restart_delay, self.name
        )
        time.sleep(self.restart_delay)
        self.restart_delay = min(self.restart_delay * 2, RESTART_DELAY_MAX)

        self.restart_count += 1
        self.last_restart = datetime.now()
        logger.info(
            "Restarting '%s' (attempt %d/%d)...",
            self.name, self.restart_count, MAX_RESTART_ATTEMPTS
        )

        success = self.start()
        if success:
            logger.info("Process '%s' restarted successfully.", self.name)
            # Reset restart delay after successful restart (after some uptime)
        else:
            logger.error("Failed to restart '%s'.", self.name)
            if self.critical:
                create_critical_alert(
                    f"Failed to Restart Critical Process '{self.name}'",
                    f"Could not restart '{self.name}' on attempt {self.restart_count}. "
                    "Check logs for details.",
                    "orchestrator.py",
                    logger=logger
                )

        return success

    def get_status_report(self) -> dict:
        """Return a status dict for reporting purposes."""
        uptime = None
        if self.start_time and self.is_running():
            uptime_secs = (datetime.now() - self.start_time).total_seconds()
            hours = int(uptime_secs // 3600)
            minutes = int((uptime_secs % 3600) // 60)
            uptime = f"{hours}h {minutes}m"

        return {
            "name": self.name,
            "status": self.status if not self.is_running() else "RUNNING",
            "pid": self.process.pid if self.process and self.is_running() else None,
            "uptime": uptime,
            "restart_count": self.restart_count,
            "last_restart": self.last_restart.strftime("%Y-%m-%d %H:%M:%S") if self.last_restart else None
        }


# ─── Orchestrator ─────────────────────────────────────────────────────────────

class Orchestrator:
    """
    Manages all AI Employee subprocesses.
    """

    def __init__(self):
        self.processes = [ManagedProcess(config) for config in MANAGED_PROCESSES]
        self._shutdown_event = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None

    def start_all(self) -> None:
        """Start all managed processes."""
        logger.info("=== Orchestrator: Starting All Processes ===")

        for proc in self.processes:
            with graceful_degradation(
                f"start process {proc.name}",
                logger=logger,
                create_alert=proc.critical
            ):
                success = proc.start()
                if not success and proc.critical:
                    logger.error("Critical process '%s' failed to start.", proc.name)
                elif not success:
                    logger.warning("Non-critical process '%s' failed to start.", proc.name)
                # Brief delay between starts to avoid resource spikes
                time.sleep(2)

        running_count = sum(1 for p in self.processes if p.is_running())
        logger.info(
            "Startup complete. %d/%d processes running.",
            running_count, len(self.processes)
        )
        self.log_status_report()

    def stop_all(self) -> None:
        """Stop all managed processes gracefully."""
        logger.info("=== Orchestrator: Stopping All Processes ===")

        # Stop in reverse order
        for proc in reversed(self.processes):
            with graceful_degradation(f"stop process {proc.name}", logger=logger, create_alert=False):
                proc.stop()

        logger.info("All processes stopped.")

    def monitor_loop(self) -> None:
        """
        Background thread that periodically checks all process health
        and triggers restarts if needed.
        """
        logger.info("Health monitor thread started. Checking every %ds.", HEALTH_CHECK_INTERVAL)

        while not self._shutdown_event.is_set():
            # Wait for the interval, but wake up immediately on shutdown
            self._shutdown_event.wait(timeout=HEALTH_CHECK_INTERVAL)

            if self._shutdown_event.is_set():
                break

            logger.debug("Running health check on %d processes...", len(self.processes))

            for proc in self.processes:
                if self._shutdown_event.is_set():
                    break

                with graceful_degradation(
                    f"health check for {proc.name}",
                    logger=logger,
                    create_alert=False
                ):
                    if not proc.is_stopping and proc.status != "GIVING_UP":
                        proc.check_and_restart()

                        # Reset restart delay if process has been stable for a while
                        if proc.is_running() and proc.start_time:
                            uptime = (datetime.now() - proc.start_time).total_seconds()
                            if uptime > 300 and proc.restart_delay > RESTART_DELAY_BASE:
                                proc.restart_delay = RESTART_DELAY_BASE
                                logger.debug(
                                    "Reset restart delay for '%s' (stable for %.0fs).",
                                    proc.name, uptime
                                )

        logger.info("Health monitor thread stopped.")

    def log_status_report(self) -> None:
        """Log a summary of all process statuses."""
        logger.info("--- Process Status Report ---")
        for proc in self.processes:
            report = proc.get_status_report()
            logger.info(
                "  %-25s | %-10s | PID: %-8s | Uptime: %-12s | Restarts: %d",
                report["name"],
                report["status"],
                str(report["pid"] or "N/A"),
                report["uptime"] or "N/A",
                report["restart_count"]
            )
        logger.info("-----------------------------")

    def setup_signal_handlers(self) -> None:
        """Set up OS signal handlers for graceful shutdown."""
        def handle_shutdown(signum, frame):
            sig_name = signal.Signals(signum).name if hasattr(signal, 'Signals') else str(signum)
            logger.info("Received signal %s. Initiating graceful shutdown...", sig_name)
            self._shutdown_event.set()

        signal.signal(signal.SIGINT, handle_shutdown)
        signal.signal(signal.SIGTERM, handle_shutdown)

        # Windows-specific: also handle SIGBREAK (Ctrl+Break)
        if hasattr(signal, 'SIGBREAK'):
            signal.signal(signal.SIGBREAK, handle_shutdown)

    def run(self) -> None:
        """
        Main orchestrator run loop.
        Starts all processes, monitors them, and handles shutdown.
        """
        logger.info("====================================")
        logger.info("  Gold Tier AI Employee Orchestrator")
        logger.info("  Starting up...")
        logger.info("  Base directory: %s", BASE_DIR)
        logger.info("  Python: %s", PYTHON_EXECUTABLE)
        logger.info("  Processes to manage: %d", len(self.processes))
        logger.info("====================================")

        self.setup_signal_handlers()
        log_system_event("ORCHESTRATOR_START", f"Managing {len(self.processes)} processes", logger)

        # Start all processes
        self.start_all()

        # Start health monitor thread
        self._monitor_thread = threading.Thread(
            target=self.monitor_loop,
            name="HealthMonitor",
            daemon=True
        )
        self._monitor_thread.start()

        logger.info("Orchestrator running. Press Ctrl+C to stop.")
        logger.info("Log files are in: %s", LOGS_DIR)

        # Main thread just waits for shutdown signal
        try:
            while not self._shutdown_event.is_set():
                # Periodically log a status summary (every 10 minutes)
                self._shutdown_event.wait(timeout=600)
                if not self._shutdown_event.is_set():
                    self.log_status_report()

        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received.")
            self._shutdown_event.set()

        finally:
            logger.info("Shutting down orchestrator...")
            self._shutdown_event.set()

            # Wait for monitor thread to stop
            if self._monitor_thread and self._monitor_thread.is_alive():
                self._monitor_thread.join(timeout=10)

            # Stop all managed processes
            self.stop_all()

            log_system_event("ORCHESTRATOR_STOP", "Orchestrator shut down cleanly", logger)
            logger.info("=== Orchestrator Stopped ===")


# ─── Entry Point ─────────────────────────────────────────────────────────────

def main() -> None:
    """Main entry point for the orchestrator."""
    orchestrator = Orchestrator()
    try:
        orchestrator.run()
    except Exception as exc:
        logger.critical("Orchestrator encountered fatal error: %s", str(exc))
        create_critical_alert(
            "Orchestrator Fatal Error",
            f"The orchestrator crashed with a fatal error: {str(exc)}\n"
            "All managed processes may have stopped. Manual restart required.",
            "orchestrator.py",
            logger=logger
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
