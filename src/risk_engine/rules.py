from src.models import AIAsset, DataSensitivity, LifecycleStage, RiskLevel
from src.schemas.advisory import AdvisoryContent

RULES_ENGINE_VERSION = "rules-engine-v1"
LLM_MARKERS = ("llama", "gpt", "claude", "mistral", "gemma", "qwen", "phi", "gemini")
SENSITIVITY_POINTS = {
    DataSensitivity.PUBLIC: 0,
    DataSensitivity.INTERNAL: 1,
    DataSensitivity.CONFIDENTIAL: 2,
    DataSensitivity.RESTRICTED: 3,
}


def _level(score: int) -> RiskLevel:
    if score >= 6:
        return RiskLevel.CRITICAL
    if score >= 4:
        return RiskLevel.HIGH
    if score >= 2:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def rules_based_assessment(asset: AIAsset) -> AdvisoryContent:
    score = SENSITIVITY_POINTS[asset.data_sensitivity]
    observations: list[str] = []
    mitigations: list[str] = []

    if asset.data_sensitivity in (DataSensitivity.CONFIDENTIAL, DataSensitivity.RESTRICTED):
        observations.append(
            f"Processes {asset.data_sensitivity.value} data, so a leak or misuse "
            "has serious customer and regulatory impact."
        )
        mitigations.append(
            "Apply data minimisation, strict access control and logging of all inputs and outputs."
        )

    if asset.deployment_environment == "public-cloud":
        score += 2
        observations.append(
            "Runs in a public cloud, adding third-party data exposure and shared-responsibility risk."
        )
        mitigations.append(
            "Confirm vendor contract, data residency and encryption terms before wider use."
        )
    elif asset.deployment_environment == "hybrid":
        score += 1
        observations.append("Hybrid deployment widens the attack surface between environments.")
        mitigations.append("Review segmentation and trust boundaries between environments.")

    if asset.lifecycle_stage == LifecycleStage.PRODUCTION:
        score += 1
        observations.append("Already in production, so any weakness is live.")
        mitigations.append("Schedule periodic reassessment and monitor for drift and incidents.")

    if any(marker in asset.model_name.lower() for marker in LLM_MARKERS):
        score += 1
        observations.append(
            "Language model behaviour is probabilistic: prompt injection, hallucination "
            "and data leakage are realistic risks."
        )
        mitigations.append(
            "Add prompt-injection testing, output filtering and human review of high-impact answers."
        )

    if not observations:
        observations.append("No elevated risk factors found in the recorded attributes.")
        mitigations.append("Keep the record current and reassess if scope or data changes.")

    level = _level(score)
    return AdvisoryContent(
        summary=(
            f"Rules-based baseline for {asset.name}: {level.value} risk from "
            f"{asset.data_sensitivity.value} data, {asset.deployment_environment} "
            f"deployment and {asset.lifecycle_stage.value} stage."
        ),
        risk_observations=observations,
        recommended_mitigations=mitigations,
        suggested_risk_level=level,
    )
