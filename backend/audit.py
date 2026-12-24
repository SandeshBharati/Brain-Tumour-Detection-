"""Write audit log entries. The caller commits the session."""

from fastapi import Request
from sqlalchemy.orm import Session

from db_models import AuditLog


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def log_action(
    db: Session,
    request: Request | None,
    action: str,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            ip=client_ip(request) if request else None,
        )
    )
