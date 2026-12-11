from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from .models import (
    AuditEntry,
    InterlockDecision,
    OperatorAcknowledgmentRecord,
    OperatorAcknowledgmentRequest,
    ProcedureRecommendation,
    ProposedActionRequest,
    ReactorTelemetry,
    SafetyAssessmentResponse,
)
from .orchestrator import NuclearSafetyOrchestrator


class HealthResponse(BaseModel):
    status: str
    service: str
    advisory_only: bool


class AuditVerificationResponse(BaseModel):
    valid: bool
    message: str
    entry_count: int


def create_app(orchestrator: NuclearSafetyOrchestrator | None = None) -> FastAPI:
    """Create the FastAPI application wired to a NuclearSafetyOrchestrator."""
    engine = orchestrator or NuclearSafetyOrchestrator()
    app = FastAPI(
        title="Nuclear Safety AI Agent",
        version="0.1.0",
        description=(
            "Advisory-only, deterministic-first multi-agent suite for reactor telemetry triage, "
            "EOP/AOP guidance, human-in-the-loop safety interlocks, and tamper-evident audit logging."
        ),
    )
    app.state.orchestrator = engine

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="nuclear-safety-ai-agent",
            advisory_only=True,
        )

    @app.post("/api/v1/assess", response_model=SafetyAssessmentResponse)
    def assess_telemetry(telemetry: ReactorTelemetry) -> SafetyAssessmentResponse:
        return engine.assess_telemetry(telemetry)

    @app.post("/api/v1/actions/evaluate", response_model=InterlockDecision)
    def evaluate_action(request: ProposedActionRequest) -> InterlockDecision:
        return engine.evaluate_proposed_action(request)

    @app.post("/api/v1/alerts/{assessment_id}/acknowledge", response_model=OperatorAcknowledgmentRecord)
    def acknowledge_alert(
        assessment_id: str,
        payload: OperatorAcknowledgmentRequest,
    ) -> OperatorAcknowledgmentRecord:
        try:
            return engine.acknowledge_alert(assessment_id, payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/v1/procedures/search", response_model=list[ProcedureRecommendation])
    def search_procedures(q: str = Query(default="", max_length=120)) -> list[ProcedureRecommendation]:
        return engine.query_procedures(q)

    @app.get("/api/v1/audit", response_model=list[AuditEntry])
    def list_audit_entries() -> list[AuditEntry]:
        return engine.get_audit_log()

    @app.get("/api/v1/audit/verify", response_model=AuditVerificationResponse)
    def verify_audit() -> AuditVerificationResponse:
        valid, message = engine.verify_audit_integrity()
        return AuditVerificationResponse(
            valid=valid,
            message=message,
            entry_count=len(engine.get_audit_log()),
        )

    return app


app = create_app()
