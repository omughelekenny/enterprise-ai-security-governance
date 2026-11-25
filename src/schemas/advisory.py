from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.models.enums import RiskLevel

ADVISORY_NOTICE = (
    "AI-generated advice. Advisory only: risk acceptance, approval and risk "
    "classification remain decisions for authorised humans."
)


class AdvisoryContent(BaseModel):
    """The shape we demand from the model. Anything else is rejected."""

    model_config = ConfigDict(extra="ignore")

    summary: str = Field(min_length=10, max_length=1200)
    risk_observations: list[str] = Field(min_length=1, max_length=8)
    recommended_mitigations: list[str] = Field(min_length=1, max_length=8)
    suggested_risk_level: RiskLevel

    @field_validator("risk_observations", "recommended_mitigations", mode="before")
    @classmethod
    def clean_items(cls, value):
        if not isinstance(value, list):
            raise ValueError("must be a list")
        cleaned = [str(item).strip()[:400] for item in value if str(item).strip()]
        return cleaned[:5]

    @field_validator("suggested_risk_level", mode="before")
    @classmethod
    def normalise_level(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class AdvisoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    source: str
    generator: str
    prompt_version: str
    fallback_reason: str | None
    summary: str
    risk_observations: list[str]
    recommended_mitigations: list[str]
    suggested_risk_level: RiskLevel
    asset_risk_level_at_generation: RiskLevel
    generated_at: datetime
    notice: str = ADVISORY_NOTICE
