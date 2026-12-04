from datetime import datetime

from sqlalchemy import Enum, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import AssessmentStatus, RequirementScope


class ComplianceFramework(Base):
    """A recognised framework we measure against, for example NIST AI RMF."""

    __tablename__ = "compliance_frameworks"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[str] = mapped_column(String(60))
    publisher: Mapped[str] = mapped_column(String(120))
    source_url: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text, default=None)


class FrameworkRequirement(Base):
    """One item inside a framework, described in our own words."""

    __tablename__ = "framework_requirements"
    __table_args__ = (
        UniqueConstraint("framework_id", "ref", name="uq_requirement_ref"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    framework_id: Mapped[int] = mapped_column(
        ForeignKey("compliance_frameworks.id"), index=True
    )
    ref: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    scope: Mapped[RequirementScope] = mapped_column(Enum(RequirementScope))


class ComplianceAssessment(Base):
    """Evidence that one requirement is (or is not) met, on one system or bank-wide.

    A requirement with no assessment row is 'not assessed'.
    """

    __tablename__ = "compliance_assessments"
    __table_args__ = (
        UniqueConstraint("requirement_id", "asset_id", name="uq_assessment_target"),
        # Databases treat empty values as all different, so the rule above cannot
        # stop two bank-wide rows. This index applies only when asset_id is empty.
        Index(
            "uq_assessment_org_wide",
            "requirement_id",
            unique=True,
            sqlite_where=text("asset_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("framework_requirements.id"), index=True
    )
    asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_assets.id"), index=True, default=None
    )
    status: Mapped[AssessmentStatus] = mapped_column(
        Enum(AssessmentStatus), index=True
    )
    evidence: Mapped[str] = mapped_column(Text)
    policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("policies.id"), default=None
    )
    assessed_by: Mapped[str] = mapped_column(String(120))
    # Filled in by an approver's login when they sign off 'met' or 'not applicable'.
    decided_by: Mapped[str | None] = mapped_column(String(120), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )
