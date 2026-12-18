from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from app.schemas.workflow import StaffUpdate, Verification


@dataclass(frozen=True)
class Actor:
    id: UUID
    role: str
    store_id: str | None

    def scope(self) -> dict[str, str]:
        if self.role in ("user", "customer"):
            return {"submitted_by": f"eq.{self.id}"}
        if self.role in ("staff", "manager") and self.store_id:
            return {"store_id": f"eq.{self.store_id}"}
        raise PermissionError

    def can_submit(self, store_id: str) -> bool:
        if self.role in ("customer", "user"):
            return True
        return (
            self.role in ("staff", "manager") and self.store_id == store_id
        )


def transition(actor: Actor, row: dict, update: StaffUpdate | Verification) -> dict:
    if actor.role not in ("staff", "manager") or not actor.can_submit(row["store_id"]):
        raise PermissionError
    now = datetime.now(timezone.utc).isoformat()
    changes = {"status": update.status, "updated_at": now}
    if isinstance(update, Verification):
        if actor.role != "manager":
            raise PermissionError
        if row["status"] != "pending_verification":
            raise ValueError
        changes.update(verified_by_manager_id=str(actor.id), verified_at=now,
                       manager_note=update.manager_note or None)
        if update.status == "reopened":
            changes["resolved_at"] = None
    else:
        if row["status"] not in ("open", "in_progress", "reopened"):
            raise ValueError
        changes.update(assigned_staff_id=str(actor.id),
                       resolved_at=now if update.status == "pending_verification" else None)
        if update.staff_note:
            changes["staff_note"] = update.staff_note
            if update.input_mode == "voice" or row.get("input_mode") == "voice":
                changes.update(update.metadata())
        if update.status == "pending_verification":
            changes.update(verified_at=None, verified_by_manager_id=None, manager_note=None)
    return changes

