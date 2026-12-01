from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    action: str
    outcome: str
    actor_user_id: int | None
    actor_username: str | None
    actor_role: str | None
    target_type: str | None
    target_id: int | None
    detail: str | None
