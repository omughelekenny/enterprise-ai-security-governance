# AEGIS AI GOVERNANCE

### Enterprise AI Security, Risk & Governance Platform

**Tagline:** Intelligence. Security. Accountability.

AEGIS is an enterprise-focused AI governance and security platform designed to help organizations identify, assess, monitor, and manage risks associated with artificial intelligence systems.

## Project Vision

To provide organizations with a unified platform for AI asset management, risk assessment, security assurance, governance, and continuous monitoring—built around one core rule: **AI advises, a named human decides**.

## Core Capabilities

All 9 core capabilities are implemented and backed by 219 automated tests:

1. **Enterprise AI Asset Inventory** — Register and track AI systems, models, owners, data sensitivity, lifecycle stages, and human approval status.
2. **AI Risk Assessment and Intelligence** — Automated 0–100 risk scoring across inherent, governance, compliance, and live operational security signals, paired with human-approved risk level changes.
3. **AI Governance and Policy Management** — Policy lifecycle management (`draft`, `active`, `retired`), asset coverage mapping, and RACI accountability assignments.
4. **AI Security Assessment** — Hands-on OWASP Top 10 for LLM Applications assessments, finding tracking, and approver sign-off.
5. **AI Red Team Assessment Management** — Approver-authorized adversarial testing exercises mapped to MITRE ATLAS techniques.
6. **AI Security Monitoring** — Runtime AI security alert logging, triage workflows, and approver-gated closure for critical alerts.
7. **Compliance and Control Management** — Framework requirement tracking and control assessments across NIST AI RMF, ISO/IEC 42001, OWASP LLM Top 10, and MITRE ATLAS.
8. **Local AI-Powered Risk Advisory** — On-premises Ollama integration for structured AI risk advisories without sending sensitive data to external APIs.
9. **Executive Security Dashboard** — Role-aware Streamlit dashboard covering all governance, risk, compliance, security, red teaming, monitoring, and immutable audit log workflows.

## Technology Stack

- **Backend:** Python 3, FastAPI, SQLAlchemy, SQLite
- **Frontend:** Streamlit
- **Local AI:** Ollama
- **Testing:** Pytest (219 automated tests)

## Quickstart

    # 1. Activate virtual environment
    source .venv/bin/activate

    # 2. Seed demo data (Meridian Trust Bank)
    python -m src.database.seed
    python -m src.database.seed_governance
    python -m src.database.seed_compliance
    python -m src.database.seed_atlas
    python -m src.database.seed_security_ops

    # 3. Start the FastAPI backend
    uvicorn src.main:app --reload

    # 4. In a second terminal, start the Streamlit dashboard
    streamlit run src/dashboard/app.py

Run the full test suite:

    pytest -q

## Governance References

- NIST AI Risk Management Framework (AI RMF)
- ISO/IEC 42001
- OWASP Top 10 for LLM Applications
- MITRE ATLAS

## Architecture Philosophy

- Security by design
- Human accountability
- Evidence-based assurance
- Least privilege (role-based access control + immutable audit log)
- Continuous risk assessment

## Development Status

Core platform complete (Milestones 01–16).

## Disclaimer

AEGIS is an independently developed prototype. It does not claim regulatory certification or compliance.
