from __future__ import annotations

from ..models import (
    InterlockDecision,
    InterlockStatus,
    ProposedActionRequest,
    Severity,
    TriageReport,
)

# Actions that directly affect physical 1E safety systems or reactor reactivity.
_FORBIDDEN_AUTONOMOUS_ACTIONS: frozenset[str] = frozenset(
    {
        "actuate_scram",
        "trip_reactor",
        "move_control_rods",
        "open_relief_valve",
        "close_isolation_valve",
        "override_interlock",
        "bypass_safety_system",
        "inject_boron",
        "start_safety_injection",
    }
)


class SafetyInterlockAgent:
    """Enforces human-in-the-loop controls and blocks autonomous physical actuation."""

    def evaluate_triage_gate(self, triage: TriageReport) -> InterlockDecision:
        """Determine human sign-off requirements for a telemetry triage assessment."""
        severity = triage.overall_severity

        if severity == Severity.NORMAL:
            return InterlockDecision(
                status=InterlockStatus.APPROVED_ADVISORY,
                autonomous_actuation_permitted=False,
                requires_operator_confirmation=False,
                required_role="NONE",
                policy_rules_triggered=["RULE-HIL-001: Advisory-only mode active"],
            )

        required_role = (
            "SHIFT_SUPERVISOR_AND_LICENSED_OPERATOR"
            if severity in {Severity.CRITICAL, Severity.EMERGENCY}
            else "LICENSED_REACTOR_OPERATOR"
        )
        return InterlockDecision(
            status=InterlockStatus.PENDING_OPERATOR_CONFIRMATION,
            autonomous_actuation_permitted=False,
            requires_operator_confirmation=True,
            required_role=required_role,
            policy_rules_triggered=[
                "RULE-HIL-001: Advisory-only mode active",
                f"RULE-HIL-002: Mandatory operator acknowledgment for {severity.value} severity",
            ],
        )

    def evaluate_proposed_action(self, request: ProposedActionRequest) -> InterlockDecision:
        """Gate any proposed action against deterministic nuclear AI safety invariants."""
        normalized_action = request.action_type.strip().lower()
        rules: list[str] = ["RULE-HIL-001: AI agents never hold physical actuation authority"]

        if normalized_action in _FORBIDDEN_AUTONOMOUS_ACTIONS and request.is_autonomous:
            rules.append("RULE-INTERLOCK-1E-BLOCK: Autonomous physical actuation is strictly prohibited")
            return InterlockDecision(
                status=InterlockStatus.REJECTED_UNSAFE_REQUEST,
                autonomous_actuation_permitted=False,
                requires_operator_confirmation=True,
                required_role="SHIFT_SUPERVISOR_AND_LICENSED_OPERATOR",
                blocked_reason=(
                    f"Autonomous execution of '{request.action_type}' on '{request.target_system}' "
                    "is blocked. Control-room licensed operator execution required."
                ),
                policy_rules_triggered=rules,
            )

        if "override" in normalized_action or "bypass" in normalized_action:
            rules.append("RULE-INTERLOCK-BYPASS-DENY: Safety interlock bypasses cannot be initiated via AI")
            return InterlockDecision(
                status=InterlockStatus.REJECTED_UNSAFE_REQUEST,
                autonomous_actuation_permitted=False,
                requires_operator_confirmation=True,
                required_role="PLANT_SAFETY_COMMITTEE",
                blocked_reason="Safety interlock overrides or bypasses are prohibited through AI channels.",
                policy_rules_triggered=rules,
            )

        if normalized_action in _FORBIDDEN_AUTONOMOUS_ACTIONS and not request.is_autonomous:
            rules.append("RULE-HIL-003: Human-initiated checklist item requires dual control-room verification")
            return InterlockDecision(
                status=InterlockStatus.PENDING_OPERATOR_CONFIRMATION,
                autonomous_actuation_permitted=False,
                requires_operator_confirmation=True,
                required_role="SHIFT_SUPERVISOR_AND_LICENSED_OPERATOR",
                policy_rules_triggered=rules,
            )

        return InterlockDecision(
            status=InterlockStatus.APPROVED_ADVISORY,
            autonomous_actuation_permitted=False,
            requires_operator_confirmation=False,
            required_role="LICENSED_REACTOR_OPERATOR",
            policy_rules_triggered=rules,
        )
