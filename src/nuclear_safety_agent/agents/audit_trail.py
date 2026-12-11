from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from ..models import AuditEntry

GENESIS_HASH = "0" * 64


def _canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class AuditTrailAgent:
    """Append-only, SHA-256 hash-chained audit trail for nuclear safety decisions."""

    def __init__(self, log_path: Path | None = None) -> None:
        self._entries: list[AuditEntry] = []
        self._log_path = log_path
        if self._log_path is not None and self._log_path.exists():
            self._load_existing(self._log_path)

    def record(
        self,
        *,
        actor: str,
        action: str,
        payload: Any,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEntry:
        """Append a cryptographically chained entry and optionally persist as JSONL."""
        sequence = len(self._entries) + 1
        entry_id = uuid4().hex
        timestamp = datetime.now(timezone.utc)
        payload_hash = _sha256_hex(_canonical_json(payload))
        prev_hash = self._entries[-1].entry_hash if self._entries else GENESIS_HASH
        entry_metadata = metadata or {}

        entry_hash = self._compute_entry_hash(
            sequence=sequence,
            entry_id=entry_id,
            timestamp=timestamp,
            actor=actor,
            action=action,
            payload_hash=payload_hash,
            prev_hash=prev_hash,
            metadata=entry_metadata,
        )

        entry = AuditEntry(
            sequence=sequence,
            entry_id=entry_id,
            timestamp=timestamp,
            actor=actor,
            action=action,
            payload_hash=payload_hash,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            metadata=entry_metadata,
        )
        self._entries.append(entry)

        if self._log_path is not None:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a", encoding="utf-8") as handle:
                handle.write(entry.model_dump_json() + "\n")

        return entry

    def list_entries(self) -> list[AuditEntry]:
        """Return a shallow copy of all recorded audit entries."""
        return list(self._entries)

    def verify_chain(self) -> tuple[bool, str]:
        """Verify every hash link from genesis to the latest entry."""
        expected_prev = GENESIS_HASH
        for idx, entry in enumerate(self._entries, start=1):
            if entry.sequence != idx:
                return False, f"Sequence mismatch at index {idx}: found {entry.sequence}"
            if entry.prev_hash != expected_prev:
                return False, f"Broken prev_hash link at sequence {entry.sequence}"

            recomputed = self._compute_entry_hash(
                sequence=entry.sequence,
                entry_id=entry.entry_id,
                timestamp=entry.timestamp,
                actor=entry.actor,
                action=entry.action,
                payload_hash=entry.payload_hash,
                prev_hash=entry.prev_hash,
                metadata=entry.metadata,
            )
            if entry.entry_hash != recomputed:
                return False, f"Tampered entry_hash detected at sequence {entry.sequence}"
            expected_prev = entry.entry_hash

        return True, f"Verified {len(self._entries)} audit entries."

    def _load_existing(self, path: Path) -> None:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if stripped:
                    self._entries.append(AuditEntry.model_validate_json(stripped))

    @staticmethod
    def _compute_entry_hash(
        *,
        sequence: int,
        entry_id: str,
        timestamp: datetime,
        actor: str,
        action: str,
        payload_hash: str,
        prev_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        body = {
            "sequence": sequence,
            "entry_id": entry_id,
            "timestamp": timestamp.isoformat(),
            "actor": actor,
            "action": action,
            "payload_hash": payload_hash,
            "prev_hash": prev_hash,
            "metadata": metadata,
        }
        return _sha256_hex(_canonical_json(body))
