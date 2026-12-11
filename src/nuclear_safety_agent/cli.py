from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone

from .models import (
    OperatorAcknowledgmentRequest,
    ProposedActionRequest,
    ReactorTelemetry,
)
from .orchestrator import NuclearSafetyOrchestrator


def run_demo_scenario() -> dict[str, object]:
    """Run a deterministic simulated transient scenario and verify the audit trail."""
    orchestrator = NuclearSafetyOrchestrator()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    baseline = orchestrator.assess_telemetry(
        ReactorTelemetry(
            reactor_id="PWR-UNIT-1",
            timestamp=t0,
            core_temp_c=312.0,
            coolant_pressure_mpa=15.5,
            coolant_flow_kg_s=18200.0,
            neutron_flux_pct=99.8,
            radiation_msv_hr=0.04,
            containment_pressure_kpa=101.3,
            boron_ppm=1180.0,
        )
    )

    transient = orchestrator.assess_telemetry(
        ReactorTelemetry(
            reactor_id="PWR-UNIT-1",
            timestamp=t0 + timedelta(minutes=1),
            core_temp_c=366.0,
            coolant_pressure_mpa=11.9,
            coolant_flow_kg_s=11400.0,
            neutron_flux_pct=101.0,
            radiation_msv_hr=1.4,
            containment_pressure_kpa=138.0,
            boron_ppm=1180.0,
        )
    )

    blocked_actuation = orchestrator.evaluate_proposed_action(
        ProposedActionRequest(
            reactor_id="PWR-UNIT-1",
            requested_by="telemetry-triage-agent",
            action_type="actuate_scram",
            target_system="REACTOR_PROTECTION_SYSTEM",
            justification="Rapid depressurization and elevated core exit temperature.",
            is_autonomous=True,
        )
    )

    ack = orchestrator.acknowledge_alert(
        transient.assessment_id,
        OperatorAcknowledgmentRequest(
            operator_id="SRO-4021",
            supervisor_id="SHIFT-SUP-108",
            notes="Verified CET channels and entered EOP-0 / AOP-2 manually in main control room.",
            action_taken="Manual reactor trip verified; safety injection alignment confirmed.",
        ),
    )

    valid, message = orchestrator.verify_audit_integrity()

    return {
        "baseline_severity": baseline.triage.overall_severity.value,
        "transient_severity": transient.triage.overall_severity.value,
        "recommended_procedures": [p.procedure_id for p in transient.procedures],
        "autonomous_actuation_status": blocked_actuation.status.value,
        "acknowledged_by": ack.operator_id,
        "audit_chain_valid": valid,
        "audit_summary": message,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Nuclear Safety AI Agent CLI")
    parser.add_argument(
        "command",
        nargs="?",
        default="demo",
        choices=["demo"],
        help="Command to execute (default: demo)",
    )
    args = parser.parse_args()

    if args.command == "demo":
        print(json.dumps(run_demo_scenario(), indent=2))


if __name__ == "__main__":
    main()
