import asyncio
from uuid import uuid4

from app.core.workflow import Actor


class QueueEvents:
    """Wake local subscribers after commit. Supabase remains the source of truth."""

    def __init__(self):
        self._channels = {}

    def snapshot(self, actor: Actor):
        if actor.role in ("customer", "user"):
            key = ("owner", str(actor.id))
        else:
            key = ("store", actor.store_id)
        return self._channels.setdefault(key, (uuid4().hex, asyncio.Event()))

    def notify(self, store_id, owner):
        for key in {("store", store_id), ("owner", str(owner))}:
            current = self._channels.pop(key, None)
            if current:
                current[1].set()

