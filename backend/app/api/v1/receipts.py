from datetime import datetime, timezone
from secrets import compare_digest

from fastapi import APIRouter, Header, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.delivery import Delivery

router = APIRouter()


class Hint(BaseModel):
    requestId: str = Field(min_length=1, max_length=255)


@router.post("/webhooks/msg91", status_code=202)
def request_verification(hint: Hint, authorization: str = Header(default=""),
                         db: Session = Depends(get_db)):
    token = settings.REPORT_WEBHOOK_TOKEN
    if len(token) < 32 or not compare_digest(authorization.encode(), ("Bearer " + token).encode()):
        raise HTTPException(status_code=403, detail="Invalid webhook credentials")
    db.execute(update(Delivery).where(
        Delivery.provider_message_id == hint.requestId,
        Delivery.status == "sent", Delivery.report_due_at.is_not(None)
    ).values(report_due_at=datetime.now(timezone.utc)))
    db.commit()
    return {"accepted": True}
