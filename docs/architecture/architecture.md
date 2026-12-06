# Aegis AI Governance: Architecture

Aegis is a FastAPI service with a Streamlit dashboard. The API makes every rule; the dashboard only shows and asks. A local language model gives advice, and named people make every decision.

```mermaid
flowchart TB
    staff["Staff<br/>viewer, analyst, approver, admin"]
    dash["Streamlit dashboard<br/>127.0.0.1:8501"]
    frameworks["NIST AI RMF, ISO/IEC 42001,<br/>OWASP LLM Top 10, MITRE ATLAS"]
    ollama["Ollama llama3.2:3b<br/>local, 127.0.0.1:11434"]
    db[("SQLite database<br/>via SQLAlchemy")]
    hec["Splunk HTTP Event Collector"]
    splunk[("Splunk index: aegis")]

    staff --> dash
    dash -->|"login token on every call"| auth

    subgraph aegis["Aegis API (FastAPI, 127.0.0.1:8000)"]
        auth["Login and role checks"]
        inv["AI asset inventory,<br/>approvals, AI advisor"]
        gov["Governance:<br/>policies and RACI"]
        comp["Compliance mapping"]
        risk["Risk intelligence"]
        sec["Security assessments"]
        red["Red teaming"]
        mon["Monitoring alerts"]
        audit["Audit log (append only)"]
        auth --> inv & gov & comp & risk & sec & red & mon
    end

    aegis --> db
    frameworks --> comp
    inv -.->|"advice only"| ollama
    audit -->|"after commit"| hec
    mon -->|"after commit"| hec
    hec --> splunk
```

## How a request flows

1. A person signs in on the dashboard. The API checks the password and gives back a session token. Only a hash of the token is stored.
2. Every later call carries the token. The API looks up the person and checks their role before doing anything.
3. The module applies its rules. For example, only an approver can sign off, and only an active policy can back a "met" claim.
4. The change and its audit log entry are saved in one commit.
5. Only after the commit succeeds, the audit entry (and any security alert) is queued and sent to Splunk in the background.

## Rules built into the design

- The AI advises and a named human decides. The model's output is stored separately and never changes a risk rating or an approval.
- Names come from the login. Approvers, assessors and policy owners are never typed into a form.
- An admin manages users and reads the audit log, but cannot approve.
- These steps need an approver with written notes: approving an AI system, activating or retiring a policy, signing off a compliance requirement, and closing a critical security alert.
- The audit log is append only. Rows cannot be edited or deleted, and refused actions are logged too.
- Splunk can never break Aegis. Events leave only after a successful commit, through a background queue, and failures are logged without any secrets.
- The compliance mapping is a self-assessment. It does not claim any certification.

## Components

- Dashboard: Streamlit on 127.0.0.1:8501
- API: FastAPI on 127.0.0.1:8000
- Storage: SQLite with SQLAlchemy 2.0, a local file that git ignores
- AI advisor: Ollama with llama3.2:3b on 127.0.0.1:11434
- SIEM: Splunk HEC, set up in .env
- Tests: pytest, 240 passing
