import enum


class DataSensitivity(str, enum.Enum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class LifecycleStage(str, enum.Enum):
    PROPOSED = "proposed"
    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"
    RETIRED = "retired"


class ApprovalStatus(str, enum.Enum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    CONDITIONALLY_APPROVED = "conditionally_approved"
    REJECTED = "rejected"


class UserRole(str, enum.Enum):
    VIEWER = "viewer"
    ANALYST = "analyst"
    APPROVER = "approver"
    ADMIN = "admin"


class AuditAction(str, enum.Enum):
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    USER_CREATED = "user_created"
    ASSET_REGISTERED = "asset_registered"
    ASSET_UPDATED = "asset_updated"
    APPROVAL_RECORDED = "approval_recorded"
    APPROVAL_REFUSED = "approval_refused"
    ACCESS_DENIED = "access_denied"
    POLICY_CREATED = "policy_created"
    POLICY_UPDATED = "policy_updated"
    POLICY_ACTIVATED = "policy_activated"
    POLICY_RETIRED = "policy_retired"
    RESPONSIBILITY_ASSIGNED = "responsibility_assigned"
    RESPONSIBILITY_REMOVED = "responsibility_removed"
    ASSESSMENT_RECORDED = "assessment_recorded"
    ASSESSMENT_SIGNED_OFF = "assessment_signed_off"


class PolicyCategory(str, enum.Enum):
    ACCEPTABLE_USE = "acceptable_use"
    HUMAN_OVERSIGHT = "human_oversight"
    DATA_PROTECTION = "data_protection"
    THIRD_PARTY_AI = "third_party_ai"
    INCIDENT_RESPONSE = "incident_response"
    OTHER = "other"


class PolicyStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class ResponsibilityType(str, enum.Enum):
    """RACI: who answers for it, who does it, who is asked, who is told."""

    ACCOUNTABLE = "accountable"
    RESPONSIBLE = "responsible"
    CONSULTED = "consulted"
    INFORMED = "informed"


class PolicyCategory(str, enum.Enum):
    ACCEPTABLE_USE = "acceptable_use"
    HUMAN_OVERSIGHT = "human_oversight"
    DATA_PROTECTION = "data_protection"
    THIRD_PARTY_AI = "third_party_ai"
    INCIDENT_RESPONSE = "incident_response"
    OTHER = "other"


class PolicyStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    RETIRED = "retired"


class ResponsibilityType(str, enum.Enum):
    """RACI: who answers for it, who does it, who is asked, who is told."""

    ACCOUNTABLE = "accountable"
    RESPONSIBLE = "responsible"
    CONSULTED = "consulted"
    INFORMED = "informed"


class RequirementScope(str, enum.Enum):
    """Is a requirement assessed once for the bank, or on each AI system?"""

    ORGANISATION = "organisation"
    SYSTEM = "system"


class AssessmentStatus(str, enum.Enum):
    """No assessment row at all means 'not assessed'."""

    NOT_MET = "not_met"
    PARTIALLY_MET = "partially_met"
    MET = "met"
    NOT_APPLICABLE = "not_applicable"
