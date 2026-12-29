"""Verify receipts at MSG91. Never resend from a delivery report."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import logging
import re

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.integrations.messaging.whatsapp.provider_factory import get_whatsapp_provider
from app.models.campaign import Campaign
from app.models.delivery import Delivery

logger = logging.getLogger(__name__)
LOG_URL = "https://control.msg91.com/api/v5/report/logs/p/wa"
STATES = {"submitted": 1, "held_for_quality_assessment": 2, "sent": 3,
          "failed": 4, "delivered": 5, "read": 6}


def apply_receipt(row, item, now):
    if not row.provider_message_id or item.get("requestId") != row.provider_message_id:
        return False
    status = str(item.get("status", "")).lower()
    if status not in STATES or STATES[status] < STATES.get(row.report_status, 0):
        return False
    row.report_status = status
    row.report_reason = None
    if status == "failed":
        reason = str(item.get("failureReason") or "Provider reported failure")
        row.report_reason = re.sub(r"[0-9]{8,}", "[redacted]", reason)[:300]
    if status in {"read", "failed"}:
        row.report_due_at = None
    else:
        interval = 360 if status == "delivered" else 10
        row.report_due_at = now + timedelta(minutes=interval)
    return True


def fetch_report(http, delivery_id):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        row = db.get(Delivery, delivery_id)
        if not row or not row.report_due_at:
            return False
        if not row.sent_at or now - row.sent_at >= timedelta(hours=48):
            row.report_due_at = None
            db.commit()
            return False
        campaign = db.get(Campaign, row.campaign_id)
        provider = get_whatsapp_provider(db, campaign)
        if not hasattr(provider, "config") or not row.provider_message_id:
            row.report_due_at = None
            db.commit()
            return False
        config = provider.config
        request_id = row.provider_message_id

    today = now.date()
    response = http.get(LOG_URL, headers={"authkey": config.authkey, "accept": "application/json"},
                        params={"requestId": request_id, "startDate": str(today - timedelta(days=2)),
                                "endDate": str(today)})
    response.raise_for_status()
    payload = response.json()
    if payload.get("error"):
        raise ValueError("MSG91 rejected the reporting query")
    for item in payload.get("data") or []:
        if item.get("requestId") != request_id:
            continue
        sender = str(item.get("integratedNumber") or "").lstrip("+")
        if sender and sender != config.integrated_number.lstrip("+"):
            continue
        with SessionLocal() as db:
            row = db.get(Delivery, delivery_id, with_for_update=True)
            if row and apply_receipt(row, item, now):
                db.commit()
                if row.report_status in {"failed", "held_for_quality_assessment"}:
                    from app.modules.campaigns.safety import check_campaign
                    check_campaign(db, row.campaign_id)
                return True
    return False


def reconcile_reports():
    now = datetime.now(timezone.utc)
    # Lease rows in a short transaction. Failed lookups become eligible again.
    with SessionLocal() as db:
        rows = db.scalars(select(Delivery).where(
            Delivery.status == "sent", Delivery.report_due_at <= now
        ).order_by(Delivery.report_due_at).limit(settings.REPORT_BATCH_SIZE)
          .with_for_update(skip_locked=True)).all()
        ids = [row.id for row in rows]
        for row in rows:
            row.report_due_at = now + timedelta(minutes=10)
        db.commit()
    if not ids:
        return 0

    with httpx.Client(timeout=10, follow_redirects=False) as http:
        def check(delivery_id):
            try:
                return fetch_report(http, delivery_id)
            except Exception as exc:
                logger.warning("Receipt lookup failed for %s (%s)", delivery_id, type(exc).__name__)
                return False

        with ThreadPoolExecutor(max_workers=4) as pool:
            return sum(pool.map(check, ids))
