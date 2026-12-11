from __future__ import annotations

from ..models import (
    ProcedureRecommendation,
    ProcedureStep,
    Severity,
    TriageReport,
)


class ProcedureAdvisorAgent:
    """Deterministic EOP/AOP procedure advisor grounded in curated operating procedures."""

    def __init__(self) -> None:
        self._catalog: dict[str, ProcedureRecommendation] = self._build_catalog()

    def recommend(self, triage: TriageReport) -> list[ProcedureRecommendation]:
        """Select applicable procedures based on triage severity and anomalous parameters."""
        if triage.overall_severity == Severity.NORMAL:
            return [self._catalog["NORM-01"]]

        selected_ids: list[str] = []
        params = {finding.parameter for finding in triage.findings}

        if triage.overall_severity in {Severity.CRITICAL, Severity.EMERGENCY}:
            selected_ids.append("EOP-0")

        if "coolant_pressure_mpa" in params or "coolant_flow_kg_s" in params:
            selected_ids.append("AOP-2")

        if "core_temp_c" in params:
            selected_ids.append("AOP-1")

        if "radiation_msv_hr" in params or "containment_pressure_kpa" in params:
            selected_ids.append("AOP-3")

        if "neutron_flux_pct" in params or "boron_ppm" in params:
            selected_ids.append("AOP-4")

        # Preserve insertion order while deduplicating.
        unique_ids = list(dict.fromkeys(selected_ids))
        if not unique_ids:
            unique_ids.append("AOP-1")

        return [self._catalog[proc_id] for proc_id in unique_ids]

    def search(self, query: str) -> list[ProcedureRecommendation]:
        """Search the deterministic procedure catalog by ID, title, or step keywords."""
        normalized = query.strip().lower()
        if not normalized:
            return list(self._catalog.values())

        tokens = [token for token in normalized.split() if token]
        matches: list[ProcedureRecommendation] = []
        for proc in self._catalog.values():
            haystack = " ".join(
                [
                    proc.procedure_id,
                    proc.title,
                    proc.category,
                    proc.trigger_reason,
                    proc.reference_standard,
                    *(step.instruction for step in proc.immediate_actions),
                    *(step.verification for step in proc.immediate_actions),
                ]
            ).lower()
            if all(token in haystack for token in tokens):
                matches.append(proc)
        return matches

    @staticmethod
    def _build_catalog() -> dict[str, ProcedureRecommendation]:
        procedures = [
            ProcedureRecommendation(
                procedure_id="NORM-01",
                title="Steady-State Power Operations Monitoring",
                category="NORMAL_OPS",
                trigger_reason="All monitored reactor parameters within normal operating bands.",
                reference_standard="IAEA SSR-2/2 / Standard Technical Specifications",
                immediate_actions=[
                    ProcedureStep(
                        step_number=1,
                        instruction="Continue routine shift log verification of core thermal margin and RCS chemistry.",
                        verification="Core temp < 335 °C, RCS pressure 14.2-16.4 MPa, radiation < 0.5 mSv/hr.",
                        hold_point=False,
                    ),
                ],
            ),
            ProcedureRecommendation(
                procedure_id="EOP-0",
                title="Reactor Trip / Safety Injection Verification",
                category="EOP",
                trigger_reason="CRITICAL or EMERGENCY threshold breach requiring immediate trip verification.",
                reference_standard="NRC NUREG-0800 / Westinghouse E-0 Reference Structure",
                immediate_actions=[
                    ProcedureStep(
                        step_number=1,
                        instruction="Verify reactor trip: confirm all control rod bottom lights illuminated and neutron flux decreasing.",
                        verification="Reactor trip breakers open; startup rate negative.",
                        hold_point=True,
                    ),
                    ProcedureStep(
                        step_number=2,
                        instruction="Verify turbine trip and main generator output breakers open.",
                        verification="Turbine stop valves closed.",
                        hold_point=False,
                    ),
                    ProcedureStep(
                        step_number=3,
                        instruction="Verify safety injection and auxiliary feedwater flow status per critical safety function trees.",
                        verification="SI pumps running if RCS pressure < setpoint; SG levels trending toward target.",
                        hold_point=True,
                    ),
                ],
            ),
            ProcedureRecommendation(
                procedure_id="AOP-1",
                title="Elevated Core Exit Temperature Response",
                category="AOP",
                trigger_reason="Core exit temperature approaching or exceeding thermal margin limit.",
                reference_standard="IAEA NS-G-2.15 / Core Cooling Critical Safety Function",
                immediate_actions=[
                    ProcedureStep(
                        step_number=1,
                        instruction="Cross-check core exit thermocouples (CETs) across independent instrument channels.",
                        verification="Confirm anomaly is not a single-channel sensor drift.",
                        hold_point=False,
                    ),
                    ProcedureStep(
                        step_number=2,
                        instruction="Verify primary coolant pump operation and secondary heat sink availability.",
                        verification="RCS loop flow and steam generator pressure stable.",
                        hold_point=True,
                    ),
                ],
            ),
            ProcedureRecommendation(
                procedure_id="AOP-2",
                title="Primary Coolant Pressure or Flow Degradation (LOCA Triage)",
                category="AOP",
                trigger_reason="Abnormal primary RCS pressure, rapid depressurization, or low coolant mass flow.",
                reference_standard="NRC 10 CFR 50 Appendix K / EOP E-1 Reference",
                immediate_actions=[
                    ProcedureStep(
                        step_number=1,
                        instruction="Check pressurizer level, RCS subcooling margin, and charging/letdown flow balance.",
                        verification="Subcooling margin calculated from RCS pressure and CET temperature.",
                        hold_point=True,
                    ),
                    ProcedureStep(
                        step_number=2,
                        instruction="Monitor containment sump level, humidity, and pressure for primary-to-containment leakage.",
                        verification="Containment sump rate and pressure trend logged.",
                        hold_point=False,
                    ),
                ],
            ),
            ProcedureRecommendation(
                procedure_id="AOP-3",
                title="Containment Pressure or Area Radiation Excursion",
                category="AOP",
                trigger_reason="Containment pressure or radiation dose rate exceeds warning envelope.",
                reference_standard="IAEA GSR Part 7 / Containment Integrity Monitoring",
                immediate_actions=[
                    ProcedureStep(
                        step_number=1,
                        instruction="Verify containment ventilation isolation dampers and radiation monitor channel health.",
                        verification="Containment isolation Phase A/B status confirmed by licensed operator.",
                        hold_point=True,
                    ),
                    ProcedureStep(
                        step_number=2,
                        instruction="Alert Radiation Protection and Shift Manager; initiate area access hold.",
                        verification="Shift Manager acknowledgment recorded in safety audit log.",
                        hold_point=True,
                    ),
                ],
            ),
            ProcedureRecommendation(
                procedure_id="AOP-4",
                title="Reactivity / Neutron Flux Excursion Response",
                category="AOP",
                trigger_reason="Elevated neutron flux overpower, low soluble boron, or post-trip ATWS indicator.",
                reference_standard="NRC NUREG-0737 / Reactivity Control Function",
                immediate_actions=[
                    ProcedureStep(
                        step_number=1,
                        instruction="Verify control bank insertion limits and boration system standby readiness.",
                        verification="Boron concentration and rod positions verified against Technical Specifications.",
                        hold_point=True,
                    ),
                    ProcedureStep(
                        step_number=2,
                        instruction="If SCRAM breakers are open and flux remains > 15%, enter ATWS emergency contingency with Shift Supervisor.",
                        verification="Emergency boration initiation confirmed manually by control room crew.",
                        hold_point=True,
                    ),
                ],
            ),
        ]
        return {proc.procedure_id: proc for proc in procedures}
