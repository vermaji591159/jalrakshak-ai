"""
JalRakshak GeoShield — Notification Outbox Provider Abstraction (Phase 8)

Strictly local, simulated notification outbox tracking draft -> review (approved/rejected)
-> simulated_delivered lifecycle. External emergency dispatch (SMS/WhatsApp/email/push)
is permanently disabled in this local build.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
from typing import Any, Dict, List, Literal, Optional, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from ..core.settings import get_settings

OutboxStatus = Literal["draft", "approved", "rejected", "simulated_delivered"]


class OutboxRecord(BaseModel):
    """Persisted local draft & simulated delivery tracking record."""

    draft_id: str
    location_id: str
    hazard: str
    audience: str
    language: Literal["en", "hi"]
    subject: str
    body: str
    data_mode: str
    status: OutboxStatus = "draft"
    delivery_channel: Literal["local_outbox_simulated"] = "local_outbox_simulated"
    is_simulated: bool = True
    external_dispatch_enabled: bool = False
    is_official_warning: bool = False
    requires_human_approval: bool = True
    ai_provider_used: str
    translation_provider_used: Optional[str] = None
    translation_mode: Optional[str] = None
    grounding_indicators: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    created_at: str
    reviewed_at: Optional[str] = None
    reviewer_name: Optional[str] = None
    review_note: Optional[str] = None
    simulated_delivered_at: Optional[str] = None


@runtime_checkable
class NotificationProvider(Protocol):
    """Domain protocol for alert/advisory notification providers."""

    provider_name: str
    supports_external_dispatch: bool

    def enqueue(self, record: OutboxRecord) -> OutboxRecord:
        ...

    def list_outbox(self, location_id: Optional[str] = None) -> List[OutboxRecord]:
        ...

    def get(self, draft_id: str) -> Optional[OutboxRecord]:
        ...

    def review(
        self,
        draft_id: str,
        decision: Literal["approved", "rejected"],
        reviewer_name: str,
        note: Optional[str] = None,
    ) -> OutboxRecord:
        ...

    def simulate_delivery(self, draft_id: str) -> OutboxRecord:
        ...


class LocalOutboxNotificationProvider:
    """Thread-safe JSON-persisted local outbox. NEVER sends real external messages."""

    provider_name: str = "local_outbox_simulated"
    supports_external_dispatch: bool = False

    def __init__(self, outbox_path: Optional[Path] = None):
        self._outbox_path = outbox_path
        self._lock = threading.Lock()

    def _path(self) -> Path:
        if self._outbox_path is not None:
            return self._outbox_path
        return get_settings().data_dir / "geoshield" / "local_notification_outbox.json"

    def _read_all_unlocked(self) -> List[OutboxRecord]:
        path = self._path()
        if not path.exists():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Local notification outbox unreadable ({exc}).") from exc
        if not isinstance(raw, list):
            raise RuntimeError("Local notification outbox file must contain a JSON array.")
        return [OutboxRecord.model_validate(item) for item in raw]

    def _write_all_unlocked(self, records: List[OutboxRecord]) -> None:
        path = self._path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps([r.model_dump() for r in records], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, path)

    def enqueue(self, record: OutboxRecord) -> OutboxRecord:
        # Enforce local simulated guardrails regardless of caller input.
        safe_record = record.model_copy(
            update={
                "status": "draft",
                "delivery_channel": "local_outbox_simulated",
                "is_simulated": True,
                "external_dispatch_enabled": False,
                "is_official_warning": False,
                "requires_human_approval": True,
            }
        )
        with self._lock:
            records = self._read_all_unlocked()
            records = [r for r in records if r.draft_id != safe_record.draft_id]
            records.insert(0, safe_record)
            self._write_all_unlocked(records)
        return safe_record

    def list_outbox(self, location_id: Optional[str] = None) -> List[OutboxRecord]:
        with self._lock:
            records = self._read_all_unlocked()
        if location_id and location_id.strip():
            clean = location_id.strip().lower().replace("district-", "")
            return [r for r in records if r.location_id.lower() == clean]
        return records

    def get(self, draft_id: str) -> Optional[OutboxRecord]:
        with self._lock:
            records = self._read_all_unlocked()
        return next((r for r in records if r.draft_id == draft_id), None)

    def review(
        self,
        draft_id: str,
        decision: Literal["approved", "rejected"],
        reviewer_name: str,
        note: Optional[str] = None,
    ) -> OutboxRecord:
        clean_reviewer = reviewer_name.strip() if isinstance(reviewer_name, str) else ""
        if not clean_reviewer:
            raise ValueError("reviewer_name is required for human review.")
        with self._lock:
            records = self._read_all_unlocked()
            for idx, rec in enumerate(records):
                if rec.draft_id == draft_id:
                    if rec.status == "simulated_delivered":
                        raise ValueError(
                            f"Draft '{draft_id}' has already been recorded as simulated_delivered and cannot be re-reviewed."
                        )
                    updated = rec.model_copy(
                        update={
                            "status": decision,
                            "reviewer_name": clean_reviewer,
                            "review_note": note.strip() if isinstance(note, str) and note.strip() else None,
                            "reviewed_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                    records[idx] = updated
                    self._write_all_unlocked(records)
                    return updated
        raise KeyError(f"Outbox draft '{draft_id}' not found.")

    def simulate_delivery(self, draft_id: str) -> OutboxRecord:
        with self._lock:
            records = self._read_all_unlocked()
            for idx, rec in enumerate(records):
                if rec.draft_id == draft_id:
                    if rec.status != "approved":
                        raise ValueError(
                            f"Draft '{draft_id}' must be human-approved before simulated delivery (current status: '{rec.status}')."
                        )
                    updated = rec.model_copy(
                        update={
                            "status": "simulated_delivered",
                            "delivery_channel": "local_outbox_simulated",
                            "is_simulated": True,
                            "external_dispatch_enabled": False,
                            "is_official_warning": False,
                            "simulated_delivered_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                    records[idx] = updated
                    self._write_all_unlocked(records)
                    return updated
        raise KeyError(f"Outbox draft '{draft_id}' not found.")


def get_notification_provider(outbox_path: Optional[Path] = None) -> NotificationProvider:
    """Returns default local simulated outbox provider (external dispatch disabled)."""
    return LocalOutboxNotificationProvider(outbox_path=outbox_path)
