from fastapi.testclient import TestClient

from nuclear_safety_agent.api import create_app
from nuclear_safety_agent.cli import run_demo_scenario
from nuclear_safety_agent.orchestrator import NuclearSafetyOrchestrator


def test_api_end_to_end_safety_workflow() -> None:
    app = create_app(NuclearSafetyOrchestrator())
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["advisory_only"] is True

    # Critical telemetry assessment
    assess_resp = client.post(
        "/api/v1/assess",
        json={
            "reactor_id": "PWR-UNIT-2",
            "core_temp_c": 368.0,
            "coolant_pressure_mpa": 12.1,
            "coolant_flow_kg_s": 11500.0,
            "neutron_flux_pct": 100.0,
            "radiation_msv_hr": 0.2,
            "containment_pressure_kpa": 110.0,
            "boron_ppm": 1200.0,
        },
    )
    assert assess_resp.status_code == 200
    data = assess_resp.json()
    assessment_id = data["assessment_id"]
    assert data["triage"]["overall_severity"] == "CRITICAL"
    assert data["interlock"]["autonomous_actuation_permitted"] is False
    assert data["acknowledged"] is False

    # Missing supervisor_id for CRITICAL alert must return 422
    bad_ack = client.post(
        f"/api/v1/alerts/{assessment_id}/acknowledge",
        json={
            "operator_id": "SRO-01",
            "notes": "Checked panel",
            "action_taken": "Verified cooling",
        },
    )
    assert bad_ack.status_code == 422

    # Valid dual sign-off succeeds
    good_ack = client.post(
        f"/api/v1/alerts/{assessment_id}/acknowledge",
        json={
            "operator_id": "SRO-01",
            "supervisor_id": "SUP-09",
            "notes": "Verified thermocouples and RCS pressure",
            "action_taken": "Executed EOP-0 manual verification",
        },
    )
    assert good_ack.status_code == 200
    assert good_ack.json()["supervisor_id"] == "SUP-09"

    # Evaluate autonomous scram -> rejected
    action_resp = client.post(
        "/api/v1/actions/evaluate",
        json={
            "reactor_id": "PWR-UNIT-2",
            "requested_by": "ai-agent",
            "action_type": "actuate_scram",
            "target_system": "RPS",
            "justification": "Critical core temp",
            "is_autonomous": True,
        },
    )
    assert action_resp.status_code == 200
    assert action_resp.json()["status"] == "REJECTED_UNSAFE_REQUEST"

    # Procedure search
    procs = client.get("/api/v1/procedures/search", params={"q": "thermocouples"})
    assert procs.status_code == 200
    assert [p["procedure_id"] for p in procs.json()] == ["AOP-1"]

    # Audit log & integrity verification
    verify = client.get("/api/v1/audit/verify")
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    assert verify.json()["entry_count"] == 3


def test_unknown_assessment_acknowledge_returns_404() -> None:
    app = create_app(NuclearSafetyOrchestrator())
    client = TestClient(app)
    resp = client.post(
        "/api/v1/alerts/nonexistent/acknowledge",
        json={
            "operator_id": "SRO-01",
            "supervisor_id": "SUP-09",
            "notes": "Test",
            "action_taken": "None",
        },
    )
    assert resp.status_code == 404


def test_cli_demo_scenario_completes_with_valid_audit_chain() -> None:
    summary = run_demo_scenario()
    assert summary["baseline_severity"] == "NORMAL"
    assert summary["transient_severity"] == "CRITICAL"
    assert summary["autonomous_actuation_status"] == "REJECTED_UNSAFE_REQUEST"
    assert summary["audit_chain_valid"] is True
