from pathlib import Path

from nuclear_safety_agent.agents.audit_trail import AuditTrailAgent


def test_hash_chain_verifies_and_detects_tampering(tmp_path: Path) -> None:
    log_file = tmp_path / "audit.jsonl"
    agent = AuditTrailAgent(log_path=log_file)

    agent.record(actor="agent-1", action="ASSESS", payload={"temp": 310})
    agent.record(actor="operator-1", action="ACK", payload={"ok": True})

    valid, msg = agent.verify_chain()
    assert valid is True
    assert "2 audit entries" in msg

    # Reload from disk and verify persistence integrity
    reloaded = AuditTrailAgent(log_path=log_file)
    assert len(reloaded.list_entries()) == 2
    assert reloaded.verify_chain()[0] is True

    # Simulate in-memory tampering on first entry
    reloaded._entries[0].payload_hash = "f" * 64
    tampered_valid, tampered_msg = reloaded.verify_chain()
    assert tampered_valid is False
    assert "Tampered entry_hash" in tampered_msg
