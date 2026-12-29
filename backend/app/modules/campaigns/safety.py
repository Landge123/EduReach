"""Stop new dispatch after a window of adverse outcomes."""
import logging
from sqlalchemy import select, func
from app.core.config import settings
from app.models.campaign import Campaign
from app.models.delivery import Delivery

logger = logging.getLogger(__name__)
ADVERSE = {"unknown", "failed", "held_for_quality_assessment"}


def assess_window(states):
    if len(states) < settings.FAILURE_WINDOW:
        return None
    bad = sum(state in ADVERSE for state in states)
    if bad * 100 < settings.FAILURE_PERCENT * len(states):
        return None
    return f"Automatically paused. {bad} of {len(states)} recent outcomes failed, were uncertain or held. Review receipts before resuming."


def check_campaign(db, campaign_id):
    campaign = db.scalar(select(Campaign).where(
        Campaign.id == campaign_id, Campaign.status == "running"
    ).with_for_update().execution_options(populate_existing=True))
    if not campaign:
        return False
    states = db.scalars(select(func.coalesce(Delivery.report_status, Delivery.status)).where(
        Delivery.campaign_id == campaign_id,
        Delivery.status.in_(("sent", "failed", "unknown")),
        Delivery.updated_at >= campaign.updated_at,
    ).order_by(Delivery.updated_at.desc()).limit(settings.FAILURE_WINDOW)).all()
    reason = assess_window(states)
    if not reason or not db.scalar(select(Delivery.id).where(
        Delivery.campaign_id == campaign_id, Delivery.status == "pending"
    ).limit(1)):
        return False
    campaign.status = "paused"
    campaign.pause_reason = reason
    db.commit()
    logger.error("Campaign %s %s", campaign_id, reason)
    return True
