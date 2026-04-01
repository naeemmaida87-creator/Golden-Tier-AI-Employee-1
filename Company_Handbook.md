# Company Handbook - Gold Tier AI Employee Operations

**Version:** 1.0.0 | **Effective Date:** 2026-03-31 | **Owner:** CEO

---

## SECTION 1: EMAIL POLICY

### 1.1 Response Time Standards

| Priority Level | Criteria | Response Time | Escalation Time |
|---------------|----------|---------------|-----------------|
| CRITICAL | Client emergencies, system outages, legal matters | Within 1 hour | Immediate CEO notification |
| HIGH | Client requests, vendor issues, team blockers | Within 4 hours | Escalate if no response in 2 hours |
| NORMAL | General inquiries, non-urgent updates | Within 24 hours | Escalate if no response in 8 hours |
| LOW | Newsletters, FYI emails, marketing | Within 48 hours | No escalation required |

### 1.2 Email Tone Guidelines

**Professional Standards:**
- Always use a professional, courteous tone
- Address recipients by their preferred name/title
- Keep emails concise - ideally under 200 words for standard communications
- Use bullet points for multiple items or action lists
- Always include a clear subject line that reflects the email content

**Prohibited in Emails:**
- Casual slang or informal language in client communications
- Sharing confidential business information without explicit authorization
- Making commitments or promises without CEO approval (above $500 value)
- Sending attachments larger than 10MB without prior notification
- Responding to legal or compliance matters without legal review

**Tone by Recipient Type:**
- **Clients:** Warm, professional, solution-oriented. Use "we" language.
- **Vendors:** Direct, professional, detail-oriented. Include reference numbers.
- **Internal Team:** Collaborative, clear, action-focused.
- **Legal/Compliance:** Formal, factual, measured. No assumptions.
- **Media/Press:** Neutral, factual. Redirect to designated spokesperson.

### 1.3 Email Escalation Protocol

**When to Escalate Immediately:**
1. Any email containing legal threats or notices
2. Any email from regulatory bodies (IRS, SEC, etc.)
3. Client threatening to terminate contract
4. Complaint involving amounts over $1,000
5. Any request for personally identifiable information (PII)
6. Phishing or suspicious email content

**Escalation Steps:**
1. Mark email as HIGH PRIORITY in system
2. Create task in `Needs_Action/` with prefix `URGENT_`
3. Move task to `Pending_Approval/` immediately
4. Log escalation in `Logs/gmail.log`
5. Alert CEO via briefing system

### 1.4 Email Filing Rules
- Client emails: Archive in `Active_Project/` by client name
- Invoices: Forward to `Invoices/` folder
- Contracts: Move to `Accounting/` with date prefix
- Spam/Junk: Delete after 30 days
- All emails: Log in daily briefing summary

---

## SECTION 2: PAYMENT AND FINANCIAL POLICY

### 2.1 Payment Approval Thresholds

| Amount Range | Approval Required | Timeline | Documentation |
|-------------|-------------------|----------|---------------|
| Under $100 | Auto-approve (approved vendors only) | Same day | Receipt required |
| $100 - $499 | Operations Manager | 24 hours | Invoice + PO required |
| $500 - $4,999 | CEO Approval | 48 hours | Invoice + PO + Contract |
| $5,000 - $24,999 | CEO + CFO Approval | 72 hours | Full documentation |
| $25,000+ | Board Approval | 7 business days | Board resolution required |

### 2.2 Approved Vendor Rules

**To be on the Approved Vendor List, a vendor must:**
- Have a signed vendor agreement on file
- Have provided valid W-9 or equivalent tax documentation
- Have been verified via at least two business references
- Have no outstanding disputes or unresolved issues
- Have been active on the approved list for at least 30 days

**Approved Vendor Payment Process:**
1. Verify invoice matches Purchase Order (PO)
2. Confirm delivery/service completion
3. Route for appropriate approval based on amount
4. Process payment within agreed terms (typically Net-30)
5. File in `Accounting/` with payment confirmation

**New/Unapproved Vendors:**
- Cannot receive payment without CEO approval regardless of amount
- Must complete vendor onboarding before first payment
- All documentation reviewed by Operations before approval
- Added to approved list only after first successful transaction

### 2.3 Invoice Handling

**Invoice Receipt Process:**
1. Log invoice in `Invoices/` folder immediately upon receipt
2. Verify invoice contains: vendor name, address, invoice number, date, itemized services, total amount, payment terms
3. Match against PO or service agreement
4. Create task in `Needs_Action/` for processing
5. Route to appropriate approver based on amount

**Invoice Naming Convention:**
`INV_{YYYY-MM-DD}_{VendorName}_{Amount}_{InvoiceNumber}.pdf`

**Payment Terms:**
- Standard: Net-30 from invoice date
- Early payment discount: Capture if 2%/10 or better
- Late payment: Escalate to CEO if approaching due date without approval

### 2.4 Financial Reporting Requirements
- Weekly: Expense summary report in `Reports/Weekly/`
- Monthly: Full P&L summary in `Reports/Monthly/`
- Quarterly: Budget vs. actual review
- All financial documents retained for minimum 7 years

---

## SECTION 3: SOCIAL MEDIA POLICY

### 3.1 Platform-Specific Posting Guidelines

#### Facebook (`Social_Media/Facebook/`)
- **Post Frequency:** 1-2 times per day maximum
- **Best Posting Times:** 9:00 AM - 11:00 AM and 1:00 PM - 3:00 PM local time
- **Content Types Allowed:** Company updates, product launches, blog shares, customer stories, events
- **Content Types Prohibited:** Political opinions, religious content, unverified statistics, competitor mentions
- **Character Limit:** 63,206 (keep posts under 250 for best engagement)
- **Image Requirements:** 1200x630 pixels for shared links; 1080x1080 for square posts
- **Hashtags:** Maximum 3 per post; use brand hashtags consistently
- **Approval Required:** All posts must be reviewed before publishing

#### Instagram (`Social_Media/Instagram/`)
- **Post Frequency:** 1 post per day; up to 5 Stories per day
- **Best Posting Times:** 11:00 AM - 1:00 PM and 7:00 PM - 9:00 PM local time
- **Content Types Allowed:** High-quality visuals, behind-the-scenes, product highlights, team content
- **Content Types Prohibited:** Low-quality images, text-heavy graphics, stock photos without modification
- **Caption Length:** Keep under 150 characters; hide hashtags in first comment
- **Hashtags:** 10-15 per post; mix of broad and niche tags
- **Image Requirements:** Minimum 1080x1080 pixels; maintain consistent brand filter/style
- **Video:** Maximum 60 seconds for feed; 15 seconds for Stories

#### Twitter/X (`Social_Media/Twitter/`)
- **Post Frequency:** 3-5 tweets per day
- **Best Posting Times:** 8:00 AM - 10:00 AM and 12:00 PM - 1:00 PM local time
- **Content Types Allowed:** Industry news, quick updates, engagement posts, thread deep-dives
- **Content Types Prohibited:** Controversial opinions, replies to negative users without approval, political content
- **Character Limit:** 280 characters (keep under 240 to allow for retweets)
- **Hashtags:** Maximum 2 per tweet; only relevant trending hashtags
- **Thread Rules:** Tag as 1/X, 2/X etc.; max 10 tweets per thread
- **Engagement:** Reply to mentions within 4 hours during business hours

### 3.2 Content Approval Process

**All content must go through this approval process before publishing:**

1. Draft content created and saved to appropriate `Social_Media/` subfolder
2. Content reviewed against brand guidelines
3. Legal/compliance check for regulated industries
4. Move to `Pending_Approval/` for CEO review
5. CEO approves or rejects with feedback
6. Approved content moved to `Approved/` and scheduled
7. Posted content logged with timestamp and performance notes

**Expedited Approval (for time-sensitive content):**
- Breaking news responses: 1-hour approval window
- Crisis communications: CEO only, immediate review
- Event day posts: Pre-approved batch before event

### 3.3 Response Protocols

**Comment/Message Response Guidelines:**
- **Positive comments:** Like and reply with gratitude within 4 hours
- **Questions:** Provide accurate answer or direct to appropriate resource within 2 hours
- **Complaints:** Acknowledge publicly, offer to resolve privately within 1 hour
- **Negative reviews:** Respond professionally, never argue. Escalate if defamatory.
- **Spam/bots:** Block and report. Do not engage.
- **Crisis/PR situation:** Do NOT respond without CEO approval. Remove if violating terms.

**Escalation for Social Media Issues:**
1. Screenshot and document the issue
2. Create task in `Needs_Action/` with prefix `SOCIAL_CRISIS_`
3. Move immediately to `Pending_Approval/`
4. Do not delete original post unless CEO directs
5. Draft response options for CEO review

### 3.4 Brand Voice and Messaging

**Core Brand Values (reflect in all posts):**
- Professional yet approachable
- Solution-focused and helpful
- Transparent and authentic
- Industry-knowledgeable and credible

**Messaging Do's:**
- Use active voice
- Highlight customer benefits, not just features
- Include clear calls-to-action
- Use data and facts to support claims
- Maintain consistent brand hashtags

**Messaging Don'ts:**
- Never make unsubstantiated claims
- Never share pricing without approval
- Never respond defensively to criticism
- Never post about competitors negatively
- Never share internal company information

### 3.5 Social Media Content Calendar
- Plan content minimum 1 week in advance
- Store content calendar in `Plans/` folder
- Review and update calendar every Monday morning
- Track performance metrics weekly in `Reports/Weekly/`

---

## SECTION 4: DATA AND CONFIDENTIALITY POLICY

### 4.1 Data Classification
- **Confidential:** Financial data, client PII, contracts, pricing
- **Internal:** Team communications, plans, strategies
- **Public:** Approved marketing materials, published content

### 4.2 Data Handling Rules
- Confidential data never shared externally without CEO sign-off
- All client data stored securely; no third-party sharing without consent
- Passwords and credentials stored only in approved password manager
- API keys stored in `.env` file, never hardcoded or shared
- Credentials files (credentials.json, token.json) excluded from version control

---

## SECTION 5: TASK AND PROJECT MANAGEMENT

### 5.1 Task Workflow
```
Drop_Here/ -> Needs_Action/ -> Pending_Approval/ -> Approved/ -> Active_Project/ -> Done/
                                                   -> Rejected/
```

### 5.2 Task Priority Levels
- **P0 - Critical:** System down, client emergency, legal issue
- **P1 - High:** Client requests, revenue-impacting items
- **P2 - Normal:** Standard business operations
- **P3 - Low:** Improvements, nice-to-haves, research

### 5.3 Daily Operations Checklist
- [ ] Review Dashboard.md for overnight alerts
- [ ] Process Needs_Action/ tasks by priority
- [ ] Review and action Pending_Approval/ items
- [ ] Check Social Media mentions and respond
- [ ] Review financial items in Invoices/
- [ ] Update Active_Project/ status
- [ ] Review CEO Briefing (generated at 8 AM)

---

_Handbook maintained by AI Employee System. Updates require CEO approval._
_Last reviewed: 2026-03-31_
