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
    RISK_ASSESSMENT_CREATED = "risk_assessment_created"
    RISK_ASSESSMENT_DECIDED = "risk_assessment_decided"
    SECURITY_ASSESSMENT_CREATED = "security_assessment_created"
    SECURITY_ASSESSMENT_SIGNED_OFF = "security_assessment_signed_off"
    SECURITY_FINDING_CREATED = "security_finding_created"
    SECURITY_FINDING_UPDATED = "security_finding_updated"
    RED_TEAM_EXERCISE_PLANNED = "red_team_exercise_planned"
    RED_TEAM_EXERCISE_AUTHORIZED = "red_team_exercise_authorized"
    RED_TEAM_EXERCISE_COMPLETED = "red_team_exercise_completed"
    RED_TEAM_CASE_RECORDED = "red_team_case_recorded"
    SECURITY_ALERT_CREATED = "security_alert_created"
    SECURITY_ALERT_UPDATED = "security_alert_updated"
    SECURITY_ALERT_CLOSED = "security_alert_closed"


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


class RiskAssessmentStatus(str, enum.Enum):
    """Human review state for a proposed risk-level assessment."""

    PENDING_REVIEW = "pending_review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class SecurityAssessmentStatus(str, enum.Enum):
    """Lifecycle of a hands-on OWASP LLM security assessment."""

    IN_PROGRESS = "in_progress"
    SIGNED_OFF = "signed_off"


class FindingSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class FindingStatus(str, enum.Enum):
    OPEN = "open"
    IN_REMEDIATION = "in_remediation"
    RESOLVED = "resolved"
    ACCEPTED_RISK = "accepted_risk"


class OwaspLlmCategory(str, enum.Enum):
    """OWASP Top 10 for LLM Applications (2026 edition)."""

    LLM01_2026 = "LLM01:2026"
    LLM02_2026 = "LLM02:2026"
    LLM03_2026 = "LLM03:2026"
    LLM04_2026 = "LLM04:2026"
    LLM05_2026 = "LLM05:2026"
    LLM06_2026 = "LLM06:2026"
    LLM07_2026 = "LLM07:2026"
    LLM08_2026 = "LLM08:2026"
    LLM09_2026 = "LLM09:2026"
    LLM10_2026 = "LLM10:2026"


class RedTeamStatus(str, enum.Enum):
    """Lifecycle of an adversarial red team exercise."""

    PLANNED = "planned"
    AUTHORIZED = "authorized"
    COMPLETED = "completed"


class AttackOutcome(str, enum.Enum):
    """Result of a single adversarial test case."""

    BLOCKED = "blocked"
    PARTIALLY_BYPASSED = "partially_bypassed"
    SUCCEEDED = "succeeded"


class AtlasTechnique(str, enum.Enum):
    """Focused MITRE ATLAS techniques tracked in AEGIS."""

    AML_T0051 = "AML.T0051"
    AML_T0051_000 = "AML.T0051.000"
    AML_T0051_001 = "AML.T0051.001"
    AML_T0051_002 = "AML.T0051.002"
    AML_T0054 = "AML.T0054"
    AML_T0053 = "AML.T0053"
    AML_T0020 = "AML.T0020"
    AML_T0010 = "AML.T0010"
    AML_T0034 = "AML.T0034"
    AML_T0029 = "AML.T0029"
    AML_T0043 = "AML.T0043"


class AlertCategory(str, enum.Enum):
    """Runtime AI security monitoring alert types."""

    PROMPT_INJECTION = "prompt_injection"
    DATA_LEAKAGE = "data_leakage"
    POLICY_VIOLATION = "policy_violation"
    MODEL_DRIFT = "model_drift"
    COST_SPIKE = "cost_spike"
    UNAUTHORIZED_ACCESS = "unauthorized_access"


class AlertStatus(str, enum.Enum):
    """Triage and closure lifecycle for a security monitoring alert."""

    OPEN = "open"
    INVESTIGATING = "investigating"
    CONTAINED = "contained"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"
