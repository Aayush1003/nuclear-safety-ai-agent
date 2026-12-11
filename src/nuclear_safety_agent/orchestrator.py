from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .models import (
    AuditEntry,
    InterlockDecision,
    OperatorAcknowledgmentRecord,
    OperatorAcknowledgmentRequest,
    ProcedureRecommendation,
    ProposedActionRequest,
    ReactorTelemetry,
    SafetyAssessmentResponse,
    Severity,
)
from .agents.audit_trail import AuditTrailAgent
from .agents.procedure_advisor import ProcedureAdvisorAgent
from .agents.safety_interlock import SafetyInterlockAgent
from .agents.telemetry_triage import TelemetryTriageAgent


class NuclearSafetyOrchestrator:
    """Coordinates telemetry triage, procedure advice, safety interlocks, and audit logging."""

    def __init__(self, audit_log_path: Path | None = None) -> None:
        self.triage_agent = TelemetryTriageAgent()
        self.procedure_agent = ProcedureAdvisorAgent()
        self.interlock_agent = SafetyInterlockAgent()
        self.audit_agent = AuditTrailAgent(log_path=audit_log_path)
        self._assessments: dict[str, SafetyAssessmentResponse] = {}
        self._acknowledgments: dict[str, OperatorAcknowledgmentRecord] = {}

    def assess_telemetry(self, telemetry: ReactorTelemetry) -> SafetyAssessmentResponse:
        """Run the full multi-agent safety pipeline for a reactor telemetry snapshot."""
        assessment_id = uuid4().hex[:12]
        triage = self.triage_agent.evaluate(telemetry)
        procedures = self.procedure_agent.recommend(triage)
        interlock = self.interlock_agent.evaluate_triage_gate(triage)

        audit_entry = self.audit_agent.record(
            actor="nuclear-safety-orchestrator",
            action="TELEMETRY_ASSESSMENT",
            payload={
                "assessment_id": assessment_id,
                "telemetry": telemetry.model_dump(mode="json"),
                "overall_severity": triage.overall_severity.value,
                "procedure_ids": [p.procedure_id for p in procedures],
                "interlock_status": interlock.status.value,
            },
            metadata={
                "reactor_id": telemetry.reactor_id,
                "severity": triage.overall_severity.value,
            },
        )

        response = SafetyAssessmentResponse(
            assessment_id=assessment_id,
            triage=triage,
            procedures=procedures,
            interlock=interlock,
            audit_entry_hash=audit_entry.entry_hash,
            acknowledged=not triage.requires_human_acknowledgment,
        )
        self._assessments[assessment_id] = response
        return response

    def evaluate_proposed_action(self, request: ProposedActionRequest) -> InterlockDecision:
        """Evaluate a proposed control action against safety interlock policy and log it."""
        decision = self.interlock_agent.evaluate_proposed_action(request)
        self.audit_agent.record(
            actor=request.requested_by,
            action="PROPOSED_ACTION_EVALUATED",
            payload={
                "request": request.model_dump(mode="json"),
                "decision": decision.model_dump(mode="json"),
            },
            metadata={
                "reactor_id": request.reactor_id,
                "interlock_status": decision.status.value,
            },
        )
        return decision

    def acknowledge_alert(
        self,
        assessment_id: str,
        ack_request: OperatorAcknowledgmentRequest,
    ) -> OperatorAcknowledgmentRecord:
        """Record mandatory human-in-the-loop operator sign-off for an assessment."""
        assessment = self._assessments.get(assessment_id)
        if assessment is None:
            raise KeyError(f"Unknown assessment_id: {assessment_id}")

        if (
            assessment.triage.overall_severity in {Severity.CRITICAL, Severity.EMERGENCY}
            and not ack_request.supervisor_id
        ):
            raise ValueError(
                f"supervisor_id is required to acknowledge {assessment.triage.overall_severity.value} assessments."
            )

        record = OperatorAcknowledgmentRecord(
            assessment_id=assessment_id,
            operator_id=ack_request.operator_id,
            supervisor_id=ack_request.supervisor_id,
            acknowledged_at=datetime.now(timezone.utc),
            notes=ack_request.notes,
            action_taken=ack_request.action_taken,
        )
        self._acknowledgments[assessment_id] = record
        assessment.acknowledged = True

        self.audit_agent.record(
            actor=ack_request.operator_id,
            action="OPERATOR_ACKNOWLEDGMENT",
            payload=record.model_dump(mode="json"),
            metadata={
                "assessment_id": assessment_id,
                "reactor_id": assessment.triage.reactor_id,
                "supervisor_id": ack_request.supervisor_id,
            },
        )
        return record

    def query_procedures(self, query: str = "") -> list[ProcedureRecommendation]:
        """Search deterministic EOP/AOP procedures."""
        return self.procedure_agent.search(query)

    def get_assessment(self, assessment_id: str) -> SafetyAssessmentResponse | None:
        return self._assessments.get(assessment_id)

    def get_audit_log(self) -> list[AuditEntry]:
        return self.audit_agent.list_entries()

    def verify_audit_integrity(self) -> tuple[bool, str]:
        return self.audit_agent.verify_chain()
