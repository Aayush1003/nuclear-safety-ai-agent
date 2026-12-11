from datetime import datetime, timezone

from nuclear_safety_agent.agents.procedure_advisor import ProcedureAdvisorAgent
from nuclear_safety_agent.models import (
    AnomalyFinding,
    DefenseInDepthStatus,
    Severity,
    TriageReport,
)


def test_normal_triage_maps_to_norm_01() -> None:
    advisor = ProcedureAdvisorAgent()
    triage = TriageReport(
        reactor_id="PWR-1",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        overall_severity=Severity.NORMAL,
        findings=[],
        barriers=DefenseInDepthStatus(),
        requires_human_acknowledgment=False,
    )
    recs = advisor.recommend(triage)
    assert [r.procedure_id for r in recs] == ["NORM-01"]


def test_critical_loca_and_temp_maps_to_eop_and_aops() -> None:
    advisor = ProcedureAdvisorAgent()
    triage = TriageReport(
        reactor_id="PWR-1",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        overall_severity=Severity.CRITICAL,
        findings=[
            AnomalyFinding(
                parameter="coolant_pressure_mpa",
                observed_value=11.8,
                threshold="<= 12.5 MPa",
                severity=Severity.CRITICAL,
                direction="LOW",
                rationale="Depressurization",
            ),
            AnomalyFinding(
                parameter="core_temp_c",
                observed_value=362.0,
                threshold=">= 360.0 °C",
                severity=Severity.CRITICAL,
                direction="HIGH",
                rationale="High core temp",
            ),
        ],
        barriers=DefenseInDepthStatus(),
        requires_human_acknowledgment=True,
    )
    recs = advisor.recommend(triage)
    assert [r.procedure_id for r in recs] == ["EOP-0", "AOP-2", "AOP-1"]


def test_procedure_search_returns_relevant_matches() -> None:
    advisor = ProcedureAdvisorAgent()
    all_procs = advisor.search("")
    assert len(all_procs) == 6

    boration_matches = advisor.search("boration")
    assert [p.procedure_id for p in boration_matches] == ["AOP-4"]
