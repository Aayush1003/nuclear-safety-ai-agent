from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Severity(str, Enum):
    """Ordered operational safety severity levels."""

    NORMAL = "NORMAL"
    ADVISORY = "ADVISORY"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    EMERGENCY = "EMERGENCY"

    @property
    def rank(self) -> int:
        return _SEVERITY_ORDER[self]


_SEVERITY_ORDER: dict[Severity, int] = {
    Severity.NORMAL: 0,
    Severity.ADVISORY: 1,
    Severity.WARNING: 2,
    Severity.CRITICAL: 3,
    Severity.EMERGENCY: 4,
}


def max_severity(*severities: Severity) -> Severity:
    """Return the highest severity among the given values."""
    if not severities:
        return Severity.NORMAL
    return max(severities, key=lambda item: item.rank)


class BarrierStatus(str, Enum):
    """Defense-in-depth physical barrier condition."""

    INTACT = "INTACT"
    DEGRADED = "DEGRADED"
    CHALLENGED = "CHALLENGED"


class DefenseInDepthStatus(BaseModel):
    """Status of the three nuclear fission-product barriers."""

    fuel_cladding: BarrierStatus = BarrierStatus.INTACT
    rcs_boundary: BarrierStatus = BarrierStatus.INTACT
    containment: BarrierStatus = BarrierStatus.INTACT


class ReactorTelemetry(BaseModel):
    """Normalized pressurized-water reactor (PWR) telemetry snapshot."""

    reactor_id: str = Field(min_length=1, max_length=64)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    core_temp_c: float = Field(ge=0.0, le=3000.0, description="Peak core exit temperature in °C")
    coolant_pressure_mpa: float = Field(ge=0.0, le=30.0, description="Primary RCS pressure in MPa")
    coolant_flow_kg_s: float = Field(ge=0.0, le=30000.0, description="Primary coolant mass flow in kg/s")
    neutron_flux_pct: float = Field(ge=0.0, le=200.0, description="Core thermal power / neutron flux (%)")
    radiation_msv_hr: float = Field(ge=0.0, le=100000.0, description="Containment area radiation in mSv/hr")
    containment_pressure_kpa: float = Field(ge=50.0, le=1000.0, description="Containment pressure in kPa")
    boron_ppm: float = Field(default=1200.0, ge=0.0, le=5000.0, description="Soluble boron concentration (ppm)")
    scram_engaged: bool = Field(default=False, description="Whether reactor trip breakers are open")


class AnomalyFinding(BaseModel):
    """Deterministic anomaly finding produced by TelemetryTriageAgent."""

    parameter: str
    observed_value: float
    threshold: str
    severity: Severity
    direction: Literal["HIGH", "LOW", "RATE_OF_CHANGE"]
    rationale: str


class TriageReport(BaseModel):
    """Aggregated telemetry triage output."""

    reactor_id: str
    timestamp: datetime
    overall_severity: Severity
    findings: list[AnomalyFinding]
    barriers: DefenseInDepthStatus
    requires_human_acknowledgment: bool


class ProcedureStep(BaseModel):
    """Single actionable step inside an EOP or AOP."""

    step_number: int = Field(ge=1)
    instruction: str
    verification: str
    hold_point: bool = False


class ProcedureRecommendation(BaseModel):
    """Structured Emergency/Abnormal Operating Procedure guidance."""

    procedure_id: str
    title: str
    category: Literal["EOP", "AOP", "NORMAL_OPS"]
    trigger_reason: str
    immediate_actions: list[ProcedureStep]
    reference_standard: str


class InterlockStatus(str, Enum):
    """Outcome of the SafetyInterlockAgent gate."""

    APPROVED_ADVISORY = "APPROVED_ADVISORY"
    PENDING_OPERATOR_CONFIRMATION = "PENDING_OPERATOR_CONFIRMATION"
    REJECTED_UNSAFE_REQUEST = "REJECTED_UNSAFE_REQUEST"


class ProposedActionRequest(BaseModel):
    """Action proposal evaluated by the SafetyInterlockAgent."""

    reactor_id: str = Field(min_length=1, max_length=64)
    requested_by: str = Field(min_length=1, max_length=64)
    action_type: str = Field(min_length=2, max_length=64)
    target_system: str = Field(min_length=2, max_length=64)
    justification: str = Field(min_length=3, max_length=1000)
    is_autonomous: bool = True


class InterlockDecision(BaseModel):
    """Safety interlock verdict enforcing advisory-only AI boundaries."""

    status: InterlockStatus
    autonomous_actuation_permitted: bool = False
    requires_operator_confirmation: bool
    required_role: str
    blocked_reason: str | None = None
    policy_rules_triggered: list[str] = Field(default_factory=list)


class OperatorAcknowledgmentRequest(BaseModel):
    """Human-in-the-loop sign-off payload."""

    operator_id: str = Field(min_length=3, max_length=64)
    supervisor_id: str | None = Field(default=None, min_length=3, max_length=64)
    notes: str = Field(min_length=3, max_length=1000)
    action_taken: str = Field(min_length=3, max_length=500)


class OperatorAcknowledgmentRecord(BaseModel):
    """Persisted record of an operator acknowledgment."""

    assessment_id: str
    operator_id: str
    supervisor_id: str | None = None
    acknowledged_at: datetime
    notes: str
    action_taken: str


class AuditEntry(BaseModel):
    """SHA-256 hash-chained audit trail record."""

    sequence: int
    entry_id: str
    timestamp: datetime
    actor: str
    action: str
    payload_hash: str
    prev_hash: str
    entry_hash: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class SafetyAssessmentResponse(BaseModel):
    """Complete multi-agent safety assessment response."""

    assessment_id: str
    triage: TriageReport
    procedures: list[ProcedureRecommendation]
    interlock: InterlockDecision
    audit_entry_hash: str
    acknowledged: bool = False
