# Gold Tier AI Employee - Operations Dashboard

**Last Updated:** Auto-generated | **System Version:** 1.0.0

---

## SYSTEM STATUS

| Component | Status | Last Check | Notes |
|-----------|--------|------------|-------|
| Filesystem Watcher | UNKNOWN | - | Run orchestrator.py to start |
| Gmail Watcher | UNKNOWN | - | Requires credentials.json |
| WhatsApp Watcher | UNKNOWN | - | Requires Chrome browser |
| Scheduler | UNKNOWN | - | Run orchestrator.py to start |
| Orchestrator | OFFLINE | - | Start with: python orchestrator.py |

### Active Watchers
- **Drop_Here Monitor:** Watching for new file drops
- **Gmail Monitor:** Polling every 120 seconds for unread emails
- **WhatsApp Monitor:** Watching for unread messages via Chrome
- **Scheduler:** Daily briefing at 08:00 | Email check every 2 hours | Weekly audit Sunday 22:00

### System Health Indicators
- CPU Usage: Monitor via orchestrator logs
- Memory: Monitor via orchestrator logs
- Disk Space: Ensure adequate space in Logs/ and Briefings/
- API Rate Limits: Gmail API quota tracked in Logs/gmail.log

---

## PENDING APPROVALS

| ID | Type | Subject | Received | Priority | Action Required |
|----|------|---------|----------|----------|-----------------|
| - | - | No pending approvals | - | - | - |

> Files awaiting approval are stored in: `Pending_Approval/`
> Approved items move to: `Approved/`
> Rejected items move to: `Rejected/`

### Approval Thresholds (from Company Handbook)
- **Auto-Approve:** Payments under $500 from approved vendors
- **CEO Approval Required:** Payments $500 - $5,000
- **Board Approval Required:** Payments over $5,000
- **Immediate Escalation:** Any unusual or suspicious requests

---

## RECENT ACTIVITY (Last 10 Actions)

| Timestamp | Action Type | Description | Status |
|-----------|-------------|-------------|--------|
| System Start | INIT | System initialized | Complete |
| - | - | Awaiting activity... | - |
| - | - | - | - |
| - | - | - | - |
| - | - | - | - |
| - | - | - | - |
| - | - | - | - |
| - | - | - | - |
| - | - | - | - |
| - | - | - | - |

> Detailed activity logs are stored in:
> - `Logs/filesystem.log` - File system events
> - `Logs/gmail.log` - Email activity
> - `Logs/whatsapp.log` - WhatsApp messages
> - `Logs/scheduler.log` - Scheduled task runs
> - `Logs/orchestrator.log` - Process management
> - `Logs/briefing.log` - Briefing generation

---

## ALERTS

### CRITICAL ALERTS
_No critical alerts at this time._

### WARNING ALERTS
_No warning alerts at this time._

### INFORMATIONAL
- System initialized and ready to start.
- Run `python orchestrator.py` to activate all watchers.
- Ensure `credentials.json` is present for Gmail integration.
- Ensure Chrome is installed for WhatsApp integration.

---

## QUICK STATS

| Metric | Count | Location |
|--------|-------|----------|
| Tasks Needing Action | 0 | Needs_Action/ |
| Items Pending Approval | 0 | Pending_Approval/ |
| Completed Tasks (Total) | 0 | Done/ |
| Active Projects | 0 | Active_Project/ |
| Briefings Generated | 0 | Briefings/ |
| Invoices Processed | 0 | Invoices/ |

---

## FOLDER MAP

```
Golden-Tier-AI-Employee/
├── Needs_Action/          <- New tasks land here
├── Plans/                 <- Strategic plans
├── Done/                  <- Completed tasks
├── Logs/                  <- All system logs
├── Pending_Approval/      <- Awaiting CEO approval
├── Approved/              <- Approved items
├── Rejected/              <- Rejected items
├── Accounting/            <- Financial records
├── Briefings/             <- CEO briefings
├── Invoices/              <- Invoice management
├── Drop_Here/             <- Drop files to create tasks
├── Active_Project/        <- Current active work
├── Social_Media/
│   ├── Facebook/
│   ├── Instagram/
│   └── Twitter/
└── Reports/
    ├── Weekly/
    └── Monthly/
```

---

_This dashboard is updated by the system automatically. For manual refresh, review the log files in Logs/_
