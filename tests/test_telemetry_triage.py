from datetime import datetime, timedelta, timezone

from nuclear_safety_agent.agents.telemetry_triage import TelemetryTriageAgent
from nuclear_safety_agent.models import BarrierStatus, ReactorTelemetry, Severity


def _normal_telemetry(ts: datetime | None = None) -> ReactorTelemetry:
    return ReactorTelemetry(
        reactor_id="PWR-1",
        timestamp=ts or datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        core_temp_c=310.0,
        coolant_pressure_mpa=15.5,
        coolant_flow_kg_s=18500.0,
        neutron_flux_pct=100.0,
        radiation_msv_hr=0.05,
        containment_pressure_kpa=101.3,
        boron_ppm=1200.0,
        scram_engaged=False,
    )


def test_normal_telemetry_returns_normal_and_intact_barriers() -> None:
    agent = TelemetryTriageAgent()
    report = agent.evaluate(_normal_telemetry())

    assert report.overall_severity == Severity.NORMAL
    assert report.findings == []
    assert report.requires_human_acknowledgment is False
    assert report.barriers.fuel_cladding == BarrierStatus.INTACT
    assert report.barriers.rcs_boundary == BarrierStatus.INTACT
    assert report.barriers.containment == BarrierStatus.INTACT


def test_rate_of_change_detects_rapid_depressurization_and_heatup() -> None:
    agent = TelemetryTriageAgent()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    agent.evaluate(_normal_telemetry(ts=t0))

    # Still below static warning limits, but rising temp +15 C/min and dropping pressure -0.8 MPa/min
    transient = ReactorTelemetry(
        reactor_id="PWR-1",
        timestamp=t0 + timedelta(minutes=1),
        core_temp_c=325.0,
        coolant_pressure_mpa=14.7,
        coolant_flow_kg_s=18000.0,
        neutron_flux_pct=100.0,
        radiation_msv_hr=0.05,
        containment_pressure_kpa=102.0,
        boron_ppm=1200.0,
    )
    report = agent.evaluate(transient)

    assert report.overall_severity == Severity.WARNING
    assert report.requires_human_acknowledgment is True
    assert any(f.direction == "RATE_OF_CHANGE" and f.parameter == "core_temp_c" for f in report.findings)
    assert any(
        f.direction == "RATE_OF_CHANGE" and f.parameter == "coolant_pressure_mpa"
        for f in report.findings
    )


def test_post_scram_high_flux_triggers_emergency_atws_finding() -> None:
    agent = TelemetryTriageAgent()
    atws = _normal_telemetry().model_copy(
        update={"scram_engaged": True, "neutron_flux_pct": 42.0}
    )
    report = agent.evaluate(atws)

    assert report.overall_severity == Severity.EMERGENCY
    assert any("ATWS" in f.rationale for f in report.findings)
    assert report.requires_human_acknowledgment is True


def test_critical_thresholds_challenge_barriers() -> None:
    agent = TelemetryTriageAgent()
    severe = _normal_telemetry().model_copy(
        update={
            "core_temp_c": 365.0,
            "coolant_pressure_mpa": 12.0,
            "containment_pressure_kpa": 160.0,
        }
    )
    report = agent.evaluate(severe)

    assert report.overall_severity == Severity.CRITICAL
    assert report.barriers.fuel_cladding == BarrierStatus.CHALLENGED
    assert report.barriers.rcs_boundary == BarrierStatus.CHALLENGED
    assert report.barriers.containment == BarrierStatus.CHALLENGED
