"""Import a focused set of MITRE ATLAS techniques from MITRE's official data file.

Names and maturity ratings come from the official file, never from memory.
The 'why it matters' wording is ours. Safe to run again: it refreshes what it imported.
"""
import sys
from urllib.parse import urljoin

import httpx
import yaml
from sqlalchemy import select

from src.database.database import Base, SessionLocal, engine
from src.models import ComplianceFramework, FrameworkRequirement, RequirementScope

ATLAS_URL = (
    "https://raw.githubusercontent.com/mitre-atlas/atlas-data/main/dist/ATLAS-latest.yaml"
)

NOTES = (
    "Imported from MITRE's official atlas-data repository (dist/ATLAS-latest.yaml). A focused "
    "set of techniques relevant to Meridian Trust Bank's AI systems, not the whole matrix. "
    "'Met' here means a control exists against the technique, not that the risk is gone. "
    "ATLAS is a MITRE project and its data is published by MITRE. Run seed_atlas again to "
    "refresh names and maturity ratings after a new release."
)

# ATLAS technique ID -> why it matters for a bank's AI systems (our own words).
CHOSEN = {
    "AML.T0051": "Attackers get a language model to follow their instructions instead of the system's, directly or through content it reads.",
    "AML.T0051.000": "The attacker types the malicious instructions straight into the chat or prompt box.",
    "AML.T0051.001": "The malicious instructions are hidden in content the system retrieves, such as documents, emails or web pages.",
    "AML.T0051.002": "Planted instructions stay dormant until a later event or condition triggers them.",
    "AML.T0054": "The attacker talks the model past its safety rules so it does things it was set up to refuse.",
    "AML.T0053": "A manipulated AI agent calls tools or actions it should not, such as moving data or changing records.",
    "AML.T0020": "Attackers corrupt the data a model learns from, so it behaves wrongly or carries a hidden weakness.",
    "AML.T0010": "A compromised model, dataset or software package enters the system through its supply chain.",
    "AML.T0034": "Attackers drive up the system's usage so it burns through compute budget or money.",
    "AML.T0029": "Attackers overload the AI service so genuine customers and staff cannot use it.",
    "AML.T0043": "Attackers craft inputs designed to make a model give wrong answers.",
}


def fetch() -> dict:
    url = ATLAS_URL
    for _ in range(5):
        try:
            response = httpx.get(url, timeout=90.0, follow_redirects=True)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            sys.exit(
                f"Could not download {url} ({type(exc).__name__}). "
                "Check the VM's internet access and try again."
            )
        text = response.text
        target = text.strip()
        # A repository 'latest' link can arrive as a one-line text file naming the next file.
        if "\n" not in target and len(target) < 200 and target.endswith(".yaml"):
            url = urljoin(url, target)
            print(f"Pointer to {target}. Following it...")
            continue
        print(f"Downloaded {url}. Reading it can take up to a minute...")
        return yaml.safe_load(text)
    sys.exit("Followed 5 pointers without reaching the data. Send me a screenshot.")


def main() -> None:
    data = fetch()
    techniques = data.get("techniques") if isinstance(data, dict) else None
    if (
        not techniques
        and isinstance(data, dict)
        and isinstance(data.get("matrices"), list)
        and data["matrices"]
    ):
        techniques = data["matrices"][0].get("techniques")  # MITRE's older layout
    if isinstance(techniques, list):
        techniques = {t.get("id"): t for t in techniques if isinstance(t, dict)}
    if not isinstance(techniques, dict) or not techniques:
        if isinstance(data, dict):
            shape = "top-level keys: " + ", ".join(str(k) for k in list(data)[:15])
        else:
            shape = f"a {type(data).__name__} starting with: {str(data)[:120]!r}"
        sys.exit(
            "The ATLAS file has an unexpected shape (no 'techniques' map). "
            f"I found {shape}. Stop here and send me a screenshot."
        )
    version = str(
        (data.get("collection") or {}).get("version") or data.get("version") or "unknown"
    )
    print(f"ATLAS content release {version}: {len(techniques)} techniques in the file")

    Base.metadata.create_all(engine)
    added = refreshed = 0
    missing = []
    with SessionLocal() as db:
        fields = dict(
            name="MITRE ATLAS",
            version=f"{version} (content release)",
            publisher="MITRE",
            source_url="https://atlas.mitre.org/",
            notes=NOTES,
        )
        framework = db.scalar(
            select(ComplianceFramework).where(ComplianceFramework.code == "mitre-atlas")
        )
        if framework is None:
            framework = ComplianceFramework(code="mitre-atlas", **fields)
            db.add(framework)
            db.flush()
        else:
            for key, value in fields.items():
                setattr(framework, key, value)

        for technique_id, why in CHOSEN.items():
            technique = techniques.get(technique_id)
            if not isinstance(technique, dict) or not technique.get("name"):
                missing.append(technique_id)
                continue
            title = str(technique["name"])
            if "." in technique_id:  # a sub-technique: show it with its parent's name
                parent = techniques.get(technique_id.rsplit(".", 1)[0])
                if isinstance(parent, dict) and parent.get("name"):
                    title = f"{parent['name']}: {title}"
            title = title[:200]
            maturity = technique.get("maturity")
            description = why + (f" (ATLAS maturity rating: {maturity}.)" if maturity else "")
            row = db.scalar(
                select(FrameworkRequirement).where(
                    FrameworkRequirement.framework_id == framework.id,
                    FrameworkRequirement.ref == technique_id,
                )
            )
            if row is None:
                db.add(
                    FrameworkRequirement(
                        framework_id=framework.id, ref=technique_id, title=title,
                        description=description, scope=RequirementScope.SYSTEM,
                    )
                )
                added += 1
            else:
                row.title = title
                row.description = description
                refreshed += 1
            print(f"  {technique_id:<15} {title}  [{maturity or 'no maturity listed'}]")
        db.commit()

    print(f"ATLAS import (release {version}): {added} added, {refreshed} refreshed")
    if missing:
        print("Not found in this release, skipped:", ", ".join(missing))


if __name__ == "__main__":
    main()
