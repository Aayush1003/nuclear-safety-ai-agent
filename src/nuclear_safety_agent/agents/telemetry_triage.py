from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass

from ..models import (
    AnomalyFinding,
    BarrierStatus,
    DefenseInDepthStatus,
    ReactorTelemetry,
    Severity,
    TriageReport,
    max_severity,
)


@dataclass(frozen=True)
class _ThresholdRule:
    """Declarative safety envelope for a scalar reactor telemetry parameter."""

    parameter: str
    unit: str
    direction: str  # "HIGH" or "LOW"
    warning_limit: float
    critical_limit: float
    emergency_limit: float | None
    rationale: str


# Representative PWR safety envelope rules (deterministic, non-proprietary reference bounds).
_THRESHOLD_RULES: tuple[_ThresholdRule, ...] = (
    _ThresholdRule(
        parameter="core_temp_c",
        unit="°C",
        direction="HIGH",
        warning_limit=335.0,
        critical_limit=360.0,
        emergency_limit=400.0,
        rationale="Elevated core exit temperature challenges fuel cladding thermal margin.",
    ),
    _ThresholdRule(
        parameter="coolant_pressure_mpa",
        unit="MPa",
        direction="LOW",
        warning_limit=14.2,
        critical_limit=12.5,
        emergency_limit=10.5,
        rationale="Primary coolant depressurization reduces subcooling margin and indicates possible LOCA.",
    ),
    _ThresholdRule(
        parameter="coolant_pressure_mpa",
        unit="MPa",
        direction="HIGH",
        warning_limit=16.4,
        critical_limit=17.2,
        emergency_limit=18.0,
        rationale="Primary RCS overpressurization challenges pressure boundary integrity.",
    ),
    _ThresholdRule(
        parameter="coolant_flow_kg_s",
        unit="kg/s",
        direction="LOW",
        warning_limit=15000.0,
        critical_limit=12000.0,
        emergency_limit=9000.0,
        rationale="Reduced primary coolant mass flow impairs decay and core heat removal.",
    ),
    _ThresholdRule(
        parameter="neutron_flux_pct",
        unit="%",
        direction="HIGH",
        warning_limit=104.0,
        critical_limit=109.0,
        emergency_limit=115.0,
        rationale="Overpower neutron flux exceeds licensed steady-state thermal power envelope.",
    ),
    _ThresholdRule(
        parameter="radiation_msv_hr",
        unit="mSv/hr",
        direction="HIGH",
        warning_limit=0.5,
        critical_limit=5.0,
        emergency_limit=50.0,
        rationale="Elevated containment radiation indicates potential fuel pin leakage or boundary breach.",
    ),
    _ThresholdRule(
        parameter="containment_pressure_kpa",
        unit="kPa",
        direction="HIGH",
        warning_limit=115.0,
        critical_limit=150.0,
        emergency_limit=220.0,
        rationale="Rising containment pressure indicates steam or primary coolant energy release inside containment.",
    ),
    _ThresholdRule(
        parameter="boron_ppm",
        unit="ppm",
        direction="LOW",
        warning_limit=900.0,
        critical_limit=600.0,
        emergency_limit=None,
        rationale="Low soluble boron reduces negative reactivity shutdown margin.",
    ),
)


class TelemetryTriageAgent:
    """Evaluates reactor telemetry against static safety envelopes and rate-of-change trends."""

    def __init__(self, history_window: int = 10) -> None:
        self._history: dict[str, deque[ReactorTelemetry]] = defaultdict(
            lambda: deque(maxlen=history_window)
        )

    def evaluate(self, telemetry: ReactorTelemetry) -> TriageReport:
        """Analyze telemetry snapshot and recent trend history to produce a TriageReport."""
        findings: list[AnomalyFinding] = []
        prior_samples = self._history[telemetry.reactor_id]

        for rule in _THRESHOLD_RULES:
            finding = self._evaluate_rule(telemetry, rule)
            if finding is not None:
                findings.append(finding)

        if prior_samples:
            findings.extend(self._evaluate_trends(prior_samples[-1], telemetry))

        # Check inconsistent SCRAM state: scram engaged while neutron flux remains high.
        if telemetry.scram_engaged and telemetry.neutron_flux_pct > 15.0:
            findings.append(
                AnomalyFinding(
                    parameter="neutron_flux_pct",
                    observed_value=telemetry.neutron_flux_pct,
                    threshold="<= 15.0 % post-SCRAM",
                    severity=Severity.EMERGENCY,
                    direction="HIGH",
                    rationale="Reactor trip engaged but neutron flux remains elevated (possible ATWS condition).",
                )
            )

        prior_samples.append(telemetry)

        overall = max_severity(*(f.severity for f in findings))
        barriers = self._assess_barriers(telemetry, findings)
        requires_ack = overall.rank >= Severity.WARNING.rank

        return TriageReport(
            reactor_id=telemetry.reactor_id,
            timestamp=telemetry.timestamp,
            overall_severity=overall,
            findings=findings,
            barriers=barriers,
            requires_human_acknowledgment=requires_ack,
        )

    @staticmethod
    def _evaluate_rule(telemetry: ReactorTelemetry, rule: _ThresholdRule) -> AnomalyFinding | None:
        value = float(getattr(telemetry, rule.parameter))
        is_high = rule.direction == "HIGH"

        def breached(limit: float | None) -> bool:
            if limit is None:
                return False
            return value >= limit if is_high else value <= limit

        if breached(rule.emergency_limit):
            severity = Severity.EMERGENCY
            limit = rule.emergency_limit
        elif breached(rule.critical_limit):
            severity = Severity.CRITICAL
            limit = rule.critical_limit
        elif breached(rule.warning_limit):
            severity = Severity.WARNING
            limit = rule.warning_limit
        else:
            return None

        comparator = ">=" if is_high else "<="
        return AnomalyFinding(
            parameter=rule.parameter,
            observed_value=value,
            threshold=f"{comparator} {limit} {rule.unit}",
            severity=severity,
            direction="HIGH" if is_high else "LOW",
            rationale=rule.rationale,
        )

    @staticmethod
    def _evaluate_trends(
        previous: ReactorTelemetry,
        current: ReactorTelemetry,
    ) -> list[AnomalyFinding]:
        """Detect rapid transients between consecutive samples."""
        dt_seconds = (current.timestamp - previous.timestamp).total_seconds()
        if dt_seconds <= 0:
            return []

        dt_minutes = dt_seconds / 60.0
        trend_findings: list[AnomalyFinding] = []

        temp_rate = (current.core_temp_c - previous.core_temp_c) / dt_minutes
        if temp_rate >= 10.0:
            trend_findings.append(
                AnomalyFinding(
                    parameter="core_temp_c",
                    observed_value=round(temp_rate, 2),
                    threshold=">= +10.0 °C/min",
                    severity=Severity.WARNING if temp_rate < 25.0 else Severity.CRITICAL,
                    direction="RATE_OF_CHANGE",
                    rationale="Rapid core heatup rate detected relative to prior telemetry sample.",
                )
            )

        pressure_drop_rate = (previous.coolant_pressure_mpa - current.coolant_pressure_mpa) / dt_minutes
        if pressure_drop_rate >= 0.5:
            trend_findings.append(
                AnomalyFinding(
                    parameter="coolant_pressure_mpa",
                    observed_value=round(-pressure_drop_rate, 3),
                    threshold="<= -0.5 MPa/min",
                    severity=Severity.WARNING if pressure_drop_rate < 1.5 else Severity.CRITICAL,
                    direction="RATE_OF_CHANGE",
                    rationale="Rapid primary coolant depressurization trend detected.",
                )
            )

        return trend_findings

    @staticmethod
    def _assess_barriers(
        telemetry: ReactorTelemetry,
        findings: list[AnomalyFinding],
    ) -> DefenseInDepthStatus:
        """Classify integrity of the three nuclear fission-product barriers."""
        cladding = BarrierStatus.INTACT
        rcs = BarrierStatus.INTACT
        containment = BarrierStatus.INTACT

        if telemetry.core_temp_c >= 360.0 or telemetry.radiation_msv_hr >= 5.0:
            cladding = BarrierStatus.CHALLENGED
        elif telemetry.core_temp_c >= 335.0 or telemetry.radiation_msv_hr >= 0.5:
            cladding = BarrierStatus.DEGRADED

        if telemetry.coolant_pressure_mpa <= 12.5 or telemetry.coolant_pressure_mpa >= 17.2:
            rcs = BarrierStatus.CHALLENGED
        elif any(
            f.parameter in {"coolant_pressure_mpa", "coolant_flow_kg_s"}
            and f.severity.rank >= Severity.WARNING.rank
            for f in findings
        ):
            rcs = BarrierStatus.DEGRADED

        if telemetry.containment_pressure_kpa >= 150.0 or telemetry.radiation_msv_hr >= 50.0:
            containment = BarrierStatus.CHALLENGED
        elif telemetry.containment_pressure_kpa >= 115.0 or telemetry.radiation_msv_hr >= 5.0:
            containment = BarrierStatus.DEGRADED

        return DefenseInDepthStatus(
            fuel_cladding=cladding,
            rcs_boundary=rcs,
            containment=containment,
        )
