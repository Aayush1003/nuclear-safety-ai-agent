from nuclear_safety_agent.agents.safety_interlock import SafetyInterlockAgent
from nuclear_safety_agent.models import InterlockStatus, ProposedActionRequest


def test_autonomous_physical_actuation_is_rejected() -> None:
    interlock = SafetyInterlockAgent()
    decision = interlock.evaluate_proposed_action(
        ProposedActionRequest(
            reactor_id="PWR-1",
            requested_by="triage-agent",
            action_type="actuate_scram",
            target_system="RPS",
            justification="High core temperature",
            is_autonomous=True,
        )
    )
    assert decision.status == InterlockStatus.REJECTED_UNSAFE_REQUEST
    assert decision.autonomous_actuation_permitted is False
    assert decision.requires_operator_confirmation is True
    assert decision.blocked_reason is not None


def test_bypass_request_is_always_rejected() -> None:
    interlock = SafetyInterlockAgent()
    decision = interlock.evaluate_proposed_action(
        ProposedActionRequest(
            reactor_id="PWR-1",
            requested_by="operator-1",
            action_type="bypass_safety_system",
            target_system="ECCS",
            justification="Testing bypass",
            is_autonomous=False,
        )
    )
    assert decision.status == InterlockStatus.REJECTED_UNSAFE_REQUEST
    assert decision.autonomous_actuation_permitted is False


def test_human_initiated_checklist_item_requires_confirmation() -> None:
    interlock = SafetyInterlockAgent()
    decision = interlock.evaluate_proposed_action(
        ProposedActionRequest(
            reactor_id="PWR-1",
            requested_by="SRO-101",
            action_type="inject_boron",
            target_system="CVCS",
            justification="Emergency boration checklist",
            is_autonomous=False,
        )
    )
    assert decision.status == InterlockStatus.PENDING_OPERATOR_CONFIRMATION
    assert decision.autonomous_actuation_permitted is False
    assert decision.requires_operator_confirmation is True


def test_advisory_logging_action_is_approved_without_actuation() -> None:
    interlock = SafetyInterlockAgent()
    decision = interlock.evaluate_proposed_action(
        ProposedActionRequest(
            reactor_id="PWR-1",
            requested_by="procedure-agent",
            action_type="display_checklist",
            target_system="OPERATOR_HMI",
            justification="Surface AOP-2 checklist on operator console",
            is_autonomous=True,
        )
    )
    assert decision.status == InterlockStatus.APPROVED_ADVISORY
    assert decision.autonomous_actuation_permitted is False
