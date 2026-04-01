# Gold Tier Personal AI Employee

A production-ready, autonomous AI employee system that monitors your communications, manages tasks, generates CEO briefings, and keeps your business operations running smoothly.

---

## Overview

The Gold Tier AI Employee is a Python-based automation system that acts as a tireless virtual employee. It watches your Gmail inbox, WhatsApp messages, and a file drop folder around the clock. Every task, email, and message automatically creates an actionable task file. A built-in scheduler generates daily CEO briefings and weekly audit reports. The orchestrator ensures all components stay running and restarts anything that crashes.

### What It Does

- **Watches your Drop_Here folder** - Drop any file and it instantly becomes a task in Needs_Action/
- **Monitors Gmail** - Every unread email creates a task file with full content preview
- **Monitors WhatsApp Web** - Unread messages become task files via Chrome automation
- **Generates CEO Briefings** - Every morning at 8 AM a full briefing is generated from your business data
- **Weekly Audits** - Every Sunday at 10 PM a full operational audit runs automatically
- **Process Management** - The orchestrator starts all components, monitors health, and auto-restarts crashes
- **Task Loop (Ralph)** - Feed any task to Claude CLI for iterative AI-powered processing

---

## Folder Structure

```
Golden-Tier-AI-Employee/
|
|-- Needs_Action/          New tasks land here (emails, files, WhatsApp, alerts)
|-- Plans/                 Strategic plans and project briefs
|-- Done/                  Completed tasks (archived here)
|-- Logs/                  All system logs (excluded from git)
|-- Pending_Approval/      Items waiting for CEO approval
|-- Approved/              CEO-approved items
|-- Rejected/              Rejected items
|-- Accounting/            Financial records and contracts
|-- Briefings/             Generated CEO briefings
|-- Invoices/              Invoice files for processing
|-- Drop_Here/             Drop any file here to create a task automatically
|-- Active_Project/        Currently active project files
|-- Social_Media/
|   |-- Facebook/
|   |-- Instagram/
|   `-- Twitter/
`-- Reports/
    |-- Weekly/            Weekly audit reports (generated Sunday 10 PM)
    `-- Monthly/           Monthly performance reports
```

### Key Files

| File | Purpose |
|------|---------|
| `orchestrator.py` | Master process manager - START HERE |
| `filesystem_watcher.py` | Monitors Drop_Here/ for new files |
| `gmail_watcher.py` | Monitors Gmail for unread emails |
| `whatsapp_watcher.py` | Monitors WhatsApp Web via Chrome |
| `scheduler.py` | Manages all scheduled tasks |
| `briefing_generator.py` | Generates CEO briefing documents |
| `ralph_loop.py` | Iterative Claude-powered task processor |
| `error_handler.py` | Shared error handling and logging utilities |
| `Dashboard.md` | Live system status overview |
| `Company_Handbook.md` | Business rules and policies |
| `Business_Goals.md` | Q2 2026 targets and KPIs |
| `CEO_Briefing_Template.md` | Template for briefing generation |

---

## Setup Instructions

### Prerequisites

- Python 3.9 or higher
- Google Chrome browser installed
- Gmail account with API access
- Claude CLI installed (for ralph_loop.py)

### Step 1: Install Python Dependencies

```bash
cd "C:\Users\IT ZONE_PC\Documents\Golden-Tier-AI-Employee"
pip install -r requirements.txt
```

### Step 2: Install Playwright Browser

```bash
python -m playwright install chromium
```

Note: The system uses `channel='chrome'` which requires Google Chrome to be installed on your system. Download from https://www.google.com/chrome/

### Step 3: Configure Environment Variables

```bash
# Copy the example file
copy .env.example .env

# Edit .env with your values
notepad .env
```

Required values in `.env`:
- `ANTHROPIC_API_KEY` - Get from https://console.anthropic.com/
- All other values have sensible defaults

### Step 4: Set Up Gmail API

1. Go to https://console.cloud.google.com/
2. Create a new project (or select existing)
3. Navigate to "APIs & Services" > "Library"
4. Search for and enable "Gmail API"
5. Navigate to "APIs & Services" > "Credentials"
6. Click "Create Credentials" > "OAuth client ID"
7. Select "Desktop application" as the application type
8. Give it a name (e.g., "AI Employee")
9. Click "Create" and then "Download JSON"
10. Rename the downloaded file to `credentials.json`
11. Place `credentials.json` in: `C:\Users\IT ZONE_PC\Documents\Golden-Tier-AI-Employee\`

First run of gmail_watcher.py will open a browser window for you to authorize the app. After authorization, a `token.json` file is saved automatically for future runs.

### Step 5: Install Claude CLI (for ralph_loop.py)

```bash
npm install -g @anthropic-ai/claude-code
```

Or follow the official installation guide: https://docs.anthropic.com/en/docs/claude-code

Verify installation:
```bash
claude --version
```

---

## How to Run

### Start Everything (Recommended)

The orchestrator starts all components and keeps them running:

```bash
cd "C:\Users\IT ZONE_PC\Documents\Golden-Tier-AI-Employee"
python orchestrator.py
```

This will:
1. Start filesystem_watcher.py
2. Start gmail_watcher.py
3. Start whatsapp_watcher.py
4. Start scheduler.py
5. Monitor all processes every 60 seconds
6. Auto-restart any process that crashes

Press `Ctrl+C` to stop all processes gracefully.

### Run Individual Components

```bash
# Just the file watcher
python filesystem_watcher.py

# Just email monitoring
python gmail_watcher.py

# Just WhatsApp monitoring
python whatsapp_watcher.py

# Just the scheduler
python scheduler.py

# Generate a briefing immediately
python briefing_generator.py
```

### Process a Specific Task with Claude

```bash
python ralph_loop.py Needs_Action/EMAIL_20260401_120000_invoice.md
```

---

## Configuration via .env

Copy `.env.example` to `.env` and customize:

```env
GMAIL_CREDENTIALS_PATH=credentials.json    # Path to Google OAuth credentials
GMAIL_TOKEN_PATH=token.json               # Where token is saved after auth
WHATSAPP_SESSION_PATH=whatsapp_session    # Browser session storage directory
ANTHROPIC_API_KEY=your_key_here           # Your Anthropic API key
LOG_LEVEL=INFO                            # DEBUG, INFO, WARNING, ERROR
BRIEFING_SCHEDULE_TIME=08:00              # Daily briefing time (HH:MM, 24hr)
EMAIL_CHECK_INTERVAL=120                  # Seconds between email checks
AUDIT_SCHEDULE_DAY=sunday                 # Day of week for weekly audit
AUDIT_SCHEDULE_TIME=22:00                 # Time of weekly audit
```

---

## How ralph_loop.py Works

`ralph_loop.py` is the AI task processor that connects your task files to Claude:

1. **Input:** Pass a task file path as a command-line argument
2. **Read:** It reads the full content of the task markdown file
3. **Prompt:** Builds a structured prompt with task content and system context
4. **Claude Call:** Sends the prompt to the Claude CLI (`claude --print "..."`)
5. **Parse:** Analyzes Claude's response for completion/approval/blocked signals
6. **Act:** Moves the task to Done/ if complete, or Pending_Approval/ if needed
7. **Iterate:** If not complete, waits and tries again (up to 10 times)
8. **Log:** Records all activity to Logs/ralph_loop.log

```bash
# Basic usage
python ralph_loop.py path/to/task.md

# With custom max iterations and delay
python ralph_loop.py Needs_Action/TASK_file.md --max-iterations 5 --delay 10
```

Task completion is determined by:
- Claude's response containing phrases like "task complete", "completed", "done"
- The task file being moved to Done/ folder
- Claude indicating the task needs approval (moves to Pending_Approval/)

---

## Troubleshooting

### Gmail Authentication Issues

**Problem:** `credentials.json not found`
- Solution: Follow Step 4 in Setup Instructions to download credentials from Google Cloud Console

**Problem:** `Token refresh failed`
- Solution: Delete `token.json` and restart gmail_watcher.py. You will be prompted to re-authorize.

**Problem:** `HttpError 403: access denied`
- Solution: Ensure Gmail API is enabled in your Google Cloud project. Check API quotas.

### WhatsApp Issues

**Problem:** `Chrome not found` or `Executable doesn't exist`
- Solution: Install Google Chrome from https://www.google.com/chrome/
- Alternatively run: `python -m playwright install chrome`

**Problem:** QR code not showing / login timeout
- Solution: The Chrome browser window should open automatically. Look for it in the taskbar.
- If it doesn't open: check if Chrome is blocking automation. Disable extensions.

**Problem:** Session expires frequently
- Solution: The session is saved in `whatsapp_session/` folder. Check that this folder exists and has write permissions.

### Orchestrator Issues

**Problem:** Process keeps restarting
- Solution: Check the individual process log file in `Logs/`. The orchestrator creates `Logs/{process_name}_proc.log` for each process.

**Problem:** `GIVING_UP` status for a process
- Solution: The process has crashed 10+ times. Check `Logs/{process_name}_proc.log` for the root cause. Fix the underlying issue and restart the orchestrator.

### ralph_loop Issues

**Problem:** `Claude CLI not found`
- Solution: Install Claude CLI with `npm install -g @anthropic-ai/claude-code`
- Verify with: `claude --version`
- Check PATH: ensure Claude is in your system PATH

**Problem:** Task never moves to Done/
- Solution: Claude's response needs to explicitly mention task completion. Check `Logs/claude_response_*.txt` files to see what Claude is responding. You may need to adjust the task prompt format.

### General Issues

**Problem:** No log files being created
- Solution: Ensure the `Logs/` folder has write permissions. The scripts create it automatically but may fail on restricted systems.

**Problem:** Tasks being duplicated
- Solution: Check that only one instance of each watcher is running. Stop all processes and restart with `python orchestrator.py`.

**Problem:** `ModuleNotFoundError`
- Solution: Run `pip install -r requirements.txt` to ensure all dependencies are installed.

---

## Log Files Reference

| Log File | Contents |
|----------|---------|
| `Logs/orchestrator.log` | Process starts, stops, restarts, health checks |
| `Logs/filesystem.log` | File drop events and task creation |
| `Logs/gmail.log` | Email checks, task creation, API errors |
| `Logs/whatsapp.log` | WhatsApp scan results, message tasks, browser events |
| `Logs/scheduler.log` | Scheduled job triggers and results |
| `Logs/briefing.log` | Briefing generation events and errors |
| `Logs/ralph_loop.log` | Task processing iterations and Claude responses |
| `Logs/{name}_proc.log` | Raw stdout/stderr from each subprocess |

---

## Security Notes

- `credentials.json` and `token.json` contain sensitive OAuth data. NEVER commit them to git.
- The `.gitignore` file excludes all sensitive files by default.
- Store your `ANTHROPIC_API_KEY` only in `.env`, which is also gitignored.
- The WhatsApp session in `whatsapp_session/` contains browser cookies. Keep it secure.
- Review `Company_Handbook.md` payment thresholds before deploying in a live environment.

---

## System Architecture

```
orchestrator.py
     |
     |-- filesystem_watcher.py  (watchdog observer on Drop_Here/)
     |-- gmail_watcher.py       (Gmail API polling loop)
     |-- whatsapp_watcher.py    (Playwright Chrome automation)
     `-- scheduler.py           (schedule library event loop)
              |
              `-- briefing_generator.py  (triggered daily at 8 AM)

ralph_loop.py  (standalone, run manually or via scheduler)
     |
     `-- claude CLI  (subprocess call)

error_handler.py  (imported by all scripts)
```

All scripts write task files to `Needs_Action/` and log to `Logs/`.
Human decisions move files through: `Needs_Action/ -> Pending_Approval/ -> Approved/ or Rejected/ -> Active_Project/ -> Done/`

---

*Gold Tier AI Employee System v1.0.0*
*Built for production use. All operations logged. No emojis in log output.*
