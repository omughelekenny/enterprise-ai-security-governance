"""Reference frameworks for compliance mapping.

Requirement wording is our own short summary, never the standards' text.
Safe to run again: anything that already exists is skipped.
"""
from sqlalchemy import select

from src.database.database import Base, SessionLocal, engine
from src.models import ComplianceFramework, FrameworkRequirement, RequirementScope

ORG = RequirementScope.ORGANISATION
SYS = RequirementScope.SYSTEM

FRAMEWORKS = [
    dict(
        code="nist-ai-rmf",
        name="NIST AI Risk Management Framework",
        version="1.0 (NIST AI 100-1, January 2023)",
        publisher="NIST",
        source_url="https://www.nist.gov/itl/ai-risk-management-framework",
        notes=(
            "AI RMF 1.0 was still the current version when this was loaded (December "
            "2026). NIST has said a revision is under way but has published no draft. "
            "Loaded at category level: 6 Govern, 5 Map, 4 Measure, 4 Manage. Wording is "
            "ours; check it against the NIST document."
        ),
        requirements=[
            ("GOVERN 1", "Policies and processes for AI risk", "The bank has written policies, processes and procedures for managing AI risk, and they are actually followed.", ORG),
            ("GOVERN 2", "Accountability structures", "People and teams responsible for AI risk are named, empowered and trained.", ORG),
            ("GOVERN 3", "Diverse people and human oversight roles", "People with different backgrounds take part in AI risk work, and roles for human oversight of AI are clearly defined.", ORG),
            ("GOVERN 4", "A culture that talks about AI risk", "Teams think about AI risk, talk about it openly, and share what they learn.", ORG),
            ("GOVERN 5", "Listening to affected people", "There are ways to hear from people who build, use or are affected by AI systems, and to act on what they say.", ORG),
            ("GOVERN 6", "Third-party and supply chain AI risk", "Policies cover risks and benefits from outside AI, software and data, including plans for when those fail.", ORG),
            ("MAP 1", "Context is understood", "The system's purpose, users, legal setting and expectations are understood and written down.", SYS),
            ("MAP 2", "The system is categorised", "The kind of AI task, the methods used and the system's limits are defined and documented.", SYS),
            ("MAP 3", "Capabilities, benefits and costs", "What the system can do, how it is meant to be used, and its benefits and costs are understood, including human oversight.", SYS),
            ("MAP 4", "Risks and benefits of every component", "Risks and benefits are mapped for each part of the system, including third-party software and data.", SYS),
            ("MAP 5", "Impacts are characterised", "The likelihood and size of impacts on people, groups and society are assessed.", SYS),
            ("MEASURE 1", "Methods and metrics", "Suitable methods and metrics for AI risk are chosen and used, with independent review where it matters.", SYS),
            ("MEASURE 2", "Trustworthiness is evaluated", "The system is tested for being valid, reliable, safe, secure, fair, explainable and respectful of privacy.", SYS),
            ("MEASURE 3", "Risks are tracked over time", "There are ways to follow known AI risks and to spot new ones as the system runs.", SYS),
            ("MEASURE 4", "Feedback on measurement", "Feedback on how well the measuring works is collected and used to improve it.", SYS),
            ("MANAGE 1", "Risks are prioritised and answered", "Risks found by mapping and measuring are ranked and responded to.", SYS),
            ("MANAGE 2", "Maximise benefits, reduce harm", "Plans exist to get the benefits and limit negative impacts, including ways to override or switch the system off.", SYS),
            ("MANAGE 3", "Third-party risks are managed", "Risks and benefits from outside AI models and data are monitored and managed.", SYS),
            ("MANAGE 4", "Treatment, response and communication", "Risk treatments, incident response, recovery and communication plans are documented and checked regularly.", SYS),
        ],
    ),
    dict(
        code="iso-42001",
        name="ISO/IEC 42001:2023 (Annex A control objectives)",
        version="2023",
        publisher="ISO/IEC",
        source_url="https://www.iso.org/standard/81230.html",
        notes=(
            "The standard's text is paid and copyrighted, so this holds only our own short "
            "wording of the nine Annex A control objectives. It is not an official copy. "
            "Certification is a separate audit; this is a self-assessment."
        ),
        requirements=[
            ("A.2", "Policies related to AI", "The organisation has an AI policy and keeps it reviewed and aligned with its other policies.", ORG),
            ("A.3", "Internal organization", "Roles and responsibilities for AI are defined, and there is a way to raise concerns.", ORG),
            ("A.4", "Resources for AI systems", "The data, tools, computing and people an AI system depends on are identified and documented.", SYS),
            ("A.5", "Assessing impacts of AI systems", "The effects of the system on individuals, groups and society are assessed and documented.", SYS),
            ("A.6", "AI system life cycle", "Responsible design, development, testing, deployment, operation and logging are in place across the system's life.", SYS),
            ("A.7", "Data for AI systems", "Data used by the system is managed for quality, origin and preparation.", SYS),
            ("A.8", "Information for interested parties", "Users and others get the information they need, can report problems, and are told about incidents.", SYS),
            ("A.9", "Use of AI systems", "The system is used responsibly and as intended, with defined objectives and processes.", SYS),
            ("A.10", "Third-party and customer relationships", "Responsibilities are shared clearly with suppliers, partners and customers, and outside AI is checked.", SYS),
        ],
    ),
    dict(
        code="owasp-llm",
        name="OWASP Top 10 for LLM Applications",
        version="2026 (published 4 August 2026)",
        publisher="OWASP GenAI Security Project",
        source_url="https://github.com/GenAI-Security-Project/GenAI-LLM-Top10",
        notes=(
            "The 2025 edition numbered some risks differently (for example LLM05 was "
            "Improper Output Handling), so always cite the year with the ID. Wording is "
            "ours. The OWASP project text is licensed CC BY-SA 4.0."
        ),
        requirements=[
            ("LLM01:2026", "Prompt Injection", "Crafted input, or content the model reads, changes its behaviour in ways nobody intended.", SYS),
            ("LLM02:2026", "Sensitive Information Disclosure", "The model or its context reveals personal, confidential or proprietary data it should not.", SYS),
            ("LLM03:2026", "Excessive Agency", "The system can take more actions, with more permission or freedom, than its task needs.", SYS),
            ("LLM04:2026", "Supply Chain", "Compromised models, data, libraries or services bring weaknesses into the system.", SYS),
            ("LLM05:2026", "Data and Model Poisoning", "Tampered training, fine-tuning or reference data changes how the model behaves.", SYS),
            ("LLM06:2026", "Unbounded Consumption", "Nothing limits how much the system can be made to compute or spend, causing outages or cost spikes.", SYS),
            ("LLM07:2026", "Misinformation", "The model produces false or misleading output that people rely on.", SYS),
            ("LLM08:2026", "Hidden Context Exposure", "Hidden instructions, policies, tool details or guard logic can be extracted and abused.", SYS),
            ("LLM09:2026", "Vector and Embedding Weaknesses", "Weak handling of retrieval data and embeddings exposes information or steers answers.", SYS),
            ("LLM10:2026", "Improper Output Handling", "Model output is passed on or shown without checking, which opens attacks downstream.", SYS),
        ],
    ),
]


def seed() -> None:
    Base.metadata.create_all(engine)
    new_frameworks = new_requirements = 0
    with SessionLocal() as db:
        for spec in FRAMEWORKS:
            fields = dict(spec)
            requirements = fields.pop("requirements")
            framework = db.scalar(
                select(ComplianceFramework).where(ComplianceFramework.code == fields["code"])
            )
            if framework is None:
                framework = ComplianceFramework(**fields)
                db.add(framework)
                db.flush()
                new_frameworks += 1
            for ref, title, description, scope in requirements:
                exists = db.scalar(
                    select(FrameworkRequirement).where(
                        FrameworkRequirement.framework_id == framework.id,
                        FrameworkRequirement.ref == ref,
                    )
                )
                if exists is None:
                    db.add(
                        FrameworkRequirement(
                            framework_id=framework.id, ref=ref, title=title,
                            description=description, scope=scope,
                        )
                    )
                    new_requirements += 1
        db.commit()
    print(f"Compliance seed: {new_frameworks} frameworks, {new_requirements} requirements added")


if __name__ == "__main__":
    seed()
