# AEGIS DEVELOPMENT TRACKER

Project: EASG-001
Product: AEGIS AI Governance

## Milestone 01: Infrastructure

- [x] Ubuntu Server verified
- [x] Python verified
- [x] Git verified
- [x] Ollama verified
- [x] Python pip installed

## Milestone 02: Development Environment

- [x] Project directory created
- [x] Python virtual environment created
- [x] Virtual environment activated

## Milestone 03: Product Foundation

- [x] Product identity established
- [ ] Project architecture documented
- [ ] Dependencies installed
- [ ] Git repository initialized

## Milestone 04: AI Asset Inventory

- [ ] Database design
- [ ] AI asset registration API
- [ ] Asset classification
- [ ] Asset listing and retrieval
- [ ] Automated tests

## Milestone 05: AI Risk Intelligence

- [ ] Risk assessment engine
- [ ] Risk scoring
- [ ] Ollama integration
- [ ] Risk recommendations
- [ ] Human approval workflow

## Current Development Stage

Product foundation and architecture.

## Next Action

Prepare application dependencies and implement
the AI Asset Inventory module.

## Milestone 06: AI Asset Inventory API (complete)

- [x] Asset registration, listing, filtering, update and summary endpoints
- [x] Human approval workflow with named approver and notes
- [x] Meridian Trust Bank seed data and 16 automated tests

## Milestone 07: Ollama risk advisor (complete)

- [x] Local Llama 3.2 risk observations and mitigations via Ollama
- [x] Advice stored separately from human decisions; never changes risk level or approval
- [x] Prompt-injection hardening, strict output validation, owner data excluded from prompts
- [x] Independent assessment: human risk level withheld from the prompt (no anchoring)
- [x] One retry on malformed output; rules-engine fallback if Ollama is down or output stays invalid
- [x] Rejections logged by field and error type, never the model's text
- [x] Prompt version recorded on every advisory (currently advisor-v4)
- [x] 28 automated tests passing

## Next: Milestone 08 - Executive dashboard (Streamlit)

## Milestone 08: Executive dashboard (in progress)

- [x] Streamlit dashboard reads live data from the API
- [x] Summary cards and inventory table
- [x] Friendly error when the API is unreachable
- [x] Approval queue (decision form goes through the API rules; errors shown at top)
- [x] AI vs human risk comparison
- [x] Advisor panel

## Milestone 09a: Authentication (complete)

- [x] Users table with roles: viewer, analyst, approver, admin
- [x] Passwords stored as salted scrypt hashes, never in plain text
- [x] Login returns a session token; only a hash of the token is stored
- [x] Sessions expire after 8 hours and can be ended with logout
- [x] Account locks for 15 minutes after 5 wrong passwords
- [x] Same error for wrong password and unknown user
- [x] Only admins can create users
- [x] 44 automated tests passing

## Next: Milestone 09b - protect every endpoint by role, take the approver from the login, add an audit log

## Milestone 09b: Role enforcement and audit log (complete)

- [x] Every endpoint except /health requires a login
- [x] Viewers read; analysts register and update; approvers record decisions; admins manage users and read the audit log
- [x] Separation of duties: admin cannot approve
- [x] Approver name comes from the login; approved_by removed from the approval request
- [x] Append-only audit log: logins, failed logins, logouts, user creation, registrations, updates, approvals, refused approvals, access denied
- [x] A mistyped password in the username box is never written to the log
- [x] Admin-only read endpoint GET /audit-log (no edit or delete endpoint)
- [x] 75 automated tests passing

## Next: Milestone 09c - dashboard login screen (the dashboard cannot reach the API until then)

## Milestone 09c: Dashboard login screen (complete)

- [x] Sign-in screen; nothing is shown until the API accepts a login
- [x] Only the session token is kept, never the password; expired sessions return to sign-in
- [x] Sidebar shows who is signed in and their role, with Sign out that ends the session in the API
- [x] Approval form has no name box; decisions are recorded under the logged-in approver
- [x] Role-aware screens: only approvers see the decision form, only analysts and approvers can request AI advice
- [x] Admin-only Audit log tab (read only, filter by action)
- [x] Tested by hand as analyst, approver and admin; approval confirmed in the audit log

## Next: Milestone 10 - AI Governance module (policies and responsibilities)

## Milestone 10: AI Governance module (complete)

- [x] Policies with a draft, active and retired lifecycle; only an approver can activate or retire, with written notes
- [x] Activator's name and time come from the login, never from the request
- [x] A policy must apply to all AI systems or to named systems before it can be activated
- [x] Editing an active policy's text, category or scope resets it to draft and raises the version
- [x] RACI responsibilities on AI systems and policies; one accountable person per target
- [x] Governance gaps report: no accountable person, no active policy, overdue reviews (plain rules, no AI)
- [x] Every governance action is audited, including refused decisions
- [x] Five fictional Meridian Trust Bank policies and starting responsibilities (seed data)
- [x] Governance tab in the dashboard with role-aware controls
- [x] 123 automated tests passing

Known limits: seeded policies are loaded directly, so they have no audit rows; policy version history is not kept (only the audit log shows that a change happened); the dashboard has no automated tests; second approver for high-impact policies is future work.

## Next: Milestone 11 - Compliance mapping (NIST AI RMF, ISO/IEC 42001, OWASP LLM Top 10, MITRE ATLAS)

## Milestone 11: Compliance mapping (complete)

A self-assessment against recognised frameworks. It is not a certification or an audit.

- [x] Four reference frameworks loaded: NIST AI RMF 1.0 (19 categories), ISO/IEC 42001 Annex A (9 control objectives), OWASP Top 10 for LLM Applications 2026 (10 risks), MITRE ATLAS release 2026.11 (11 techniques)
- [x] ATLAS names and maturity ratings imported from MITRE's official data file; sub-techniques shown with their parent technique's name
- [x] Requirement wording is our own short summary, never copied standard text
- [x] Each requirement is assessed once for the whole bank, or once per AI system
- [x] Statuses: met, partially met, not met, not applicable; no record means "not assessed"
- [x] Only an approver can mark a requirement met or not applicable; an analyst attempt is refused and audited
- [x] Evidence is required (10 characters minimum); only an ACTIVE policy can back a "met" claim, and a refusal is audited
- [x] An analyst's edit of a signed-off assessment clears the sign-off
- [x] Assessor and approver names come from the login, never from the request
- [x] Coverage report by framework and by AI system (plain counting, no AI); "% met" leaves out not-applicable items
- [x] Compliance tab in the dashboard: coverage overview, requirement matrix, role-aware assess and sign-off form
- [x] New audit actions: assessment_recorded, assessment_signed_off
- [x] 154 automated tests passing
- [x] Housekeeping: removed duplicate enum classes and a duplicated Milestone 07 section

Known limits: this is a self-assessment, not a certification; the wording of the requirements is ours and should be checked against the official documents; NIST is loaded at category level and ISO at Annex A objective level only; per-system requirements count once per AI system, so totals change as the inventory grows; the seed scripts load reference data directly, so they have no audit rows; only the current assessment is kept (the audit log shows that changes happened, not the old values); refreshing ATLAS needs internet access; the dashboard has no automated tests.

## Next: Milestone 12 - AI Risk Intelligence

## Milestone 12: AI Risk Intelligence (complete)

Plain-rules risk scoring that pulls together what AEGIS already knows about each AI system. Scores advise only; a named approver decides every rating change.

- [x] Deterministic 0 to 100 risk score per AI system (engine risk-intel-v1): inherent risk (45), governance gaps (25), compliance posture (30)
- [x] Every point is explained as a named factor, so nobody has to guess where a score came from
- [x] Drift check compares the computed level against the human rating and the latest Ollama advice without changing the human rating
- [x] Portfolio risk summary sorted highest score first, plus per-system factor breakdown
- [x] Human-reviewed risk assessments: analysts submit a score snapshot and proposed rating with rationale; approvers accept or reject with notes
- [x] Separation of duties: only analysts can submit proposals, only approvers can decide, and admin cannot decide
- [x] Accepting a rating change on an already-approved system resets its approval back to pending review
- [x] Every proposal, decision, and refused decision is written to the audit log (risk_assessment_created, risk_assessment_decided, approval_refused)
- [x] Risk intelligence tab in the dashboard with portfolio ranking, factor breakdown, and role-aware proposal and review forms
- [x] 175 automated tests passing

Known limits: scoring weights are fixed in code for now rather than configurable per bank policy; score history is only saved when an analyst submits a formal assessment (not on a daily schedule); the dashboard has no automated tests.

## Next: Milestone 13 - Security Assessment (OWASP LLM based)

## Milestone 13: Security Assessment (OWASP LLM based) (complete)

Hands-on security testing for AI systems mapped to the OWASP Top 10 for LLM Applications (2026 edition). Analysts log and track findings; only an approver can accept risk or sign off an assessment.

- [x] Security assessments and findings tables (security_assessments, security_findings)
- [x] Findings map directly to OWASP LLM 2026 categories (LLM01:2026 through LLM10:2026) with severity, test evidence and recommended fix
- [x] Only analysts can start an assessment or add findings; all logged-in roles can read assessments, findings and the security summary
- [x] Only approvers can mark a finding as accepted risk (with written notes) or sign off an assessment; admins cannot approve
- [x] Sign-off is blocked and audited if any critical finding is still open or in remediation
- [x] Signed-off assessments are locked so findings cannot be added or changed afterward
- [x] Reopening an accepted-risk finding clears the old risk acceptance
- [x] New audit actions: security_assessment_created, security_assessment_signed_off, security_finding_created, security_finding_updated
- [x] Security tab in the dashboard (src/dashboard/security_tab.py) with summary metrics, OWASP breakdown and role-aware forms
- [x] 191 automated tests passing

Known limits: assessments do not have a built-in re-open workflow (start a new assessment for a fresh round of testing); findings are not automatically linked into the risk scoring engine yet; the dashboard has no automated tests.

## Next: Milestone 14 - AI Red Teaming records

## Milestone 14: AI Red Teaming records (complete)

Planned adversarial testing for AI systems mapped to MITRE ATLAS techniques. An approver must authorize an exercise before any test cases can be logged.

- [x] Red team exercises and test cases tables (red_team_exercises, red_team_cases)
- [x] Test cases map to focused MITRE ATLAS techniques (AML.T0051 through AML.T0043) with attack summary, observed result, outcome, severity and recommended fix
- [x] Only analysts can plan an exercise or record test cases; all logged-in roles can read exercises, test cases and the red team summary
- [x] Only approvers can authorize a planned exercise or mark an authorized exercise completed (both with written notes); admins cannot approve
- [x] Strict authorization gate: test cases are blocked until an approver authorizes the exercise, and completed exercises are locked against new cases
- [x] Refused authorization or completion attempts are written to the audit log
- [x] New audit actions: red_team_exercise_planned, red_team_exercise_authorized, red_team_exercise_completed, red_team_case_recorded
- [x] Red teaming tab in the dashboard (src/dashboard/red_team_tab.py) with summary metrics, bypassed ATLAS breakdown and role-aware forms
- [x] 206 automated tests passing

Known limits: red team test cases are recorded manually after testing rather than run automatically against Ollama; completed exercises cannot be reopened (plan a new exercise for another round); bypassed cases are not automatically linked into the risk scoring engine yet; the dashboard has no automated tests.

## Milestone 15: AI Security Monitoring (complete)

Runtime AI security alert tracking and triage across deployed AI systems. Analysts log and triage alerts; closing a critical alert requires an approver with written notes.

- [x] Security alerts table (security_alerts) tracking category, severity, status, detection source, details, triage notes and closure record
- [x] Six alert categories: prompt_injection, data_leakage, policy_violation, model_drift, cost_spike, unauthorized_access
- [x] Only analysts can log new alerts; all logged-in roles can read alerts and the monitoring summary
- [x] Analysts and approvers can triage alerts (open, investigating, contained, resolved, false_positive)
- [x] Closing any alert requires written closing notes; closing a critical alert requires the approver role (analysts and admins are blocked and audited)
- [x] Reopening a closed alert clears the old closure record
- [x] New audit actions: security_alert_created, security_alert_updated, security_alert_closed
- [x] Monitoring tab in the dashboard (src/dashboard/monitoring_tab.py) with summary metrics, active category breakdown and role-aware triage forms
- [x] 218 automated tests passing

Known limits: alerts are logged manually via the API or dashboard rather than ingested automatically from an external SIEM or WAF; open alerts are not automatically linked into the risk scoring engine yet; the dashboard has no automated tests.

## Next: Milestone 16 - Unified risk scoring, demo seed data and README polish

## Milestone 16: Unified Risk Scoring, Demo Seed Data & README Polish (complete)

Connected live security operations directly into the risk scoring engine, added idempotent demo data for Milestones 13–15, and updated project documentation for reviewers.

- [x] Unified risk scoring in src/risk_engine/scoring.py now pulls open OWASP findings (up to +10), bypassed MITRE ATLAS red team cases (up to +10), and active monitoring alerts (up to +10) into the 0–100 risk score
- [x] Added "security" dimension to RiskFactor in src/schemas/risk.py
- [x] Added tests/test_unified_risk.py verifying operational security signals raise the score and drop back off when resolved/closed
- [x] Added idempotent demo seed script src/database/seed_security_ops.py for Security, Red Teaming, and Monitoring tabs
- [x] Updated README.md with completed capabilities, quickstart commands, and test count
- [x] 219 automated tests passing

## Milestone 17: Splunk forwarding (complete)

- [x] HEC forwarder in src/core/splunk.py: background queue, batching, short timeout
- [x] Audit-log entries and security alerts forwarded to Splunk only after the commit succeeds; rolled-back changes are never sent
- [x] A Splunk problem can never break a request: the sender and both database hooks swallow errors and log the error type only
- [x] Fixed list of fields, text clipped to 500 characters; no passwords, tokens or session data
- [x] Off by default; needs a URL and a token; the token is a SecretStr in the git-ignored .env, and .env.example documents the settings
- [x] Tests can never reach Splunk, even with a real token in .env
- [x] Checked live: a failed login in Aegis appeared in Splunk under index=aegis, sourcetype=aegis:audit
- [x] 240 automated tests passing

Known limits: in-memory queue (events not yet sent are lost if Aegis stops abruptly); no retry for failed sends; TLS verification is off in the lab (self-signed certificate); one-way only; seed data is not forwarded.

## Next: Documentation (architecture diagram, demo script) and Executive Dashboard upgrade
