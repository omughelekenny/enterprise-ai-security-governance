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
