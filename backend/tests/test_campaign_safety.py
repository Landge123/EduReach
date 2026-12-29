import uuid


from app.modules.campaigns.safety import assess_window, check_campaign
from app.modules.campaigns.service import update_campaign_status
from app.models.delivery import Delivery
from tests.test_campaigns_api import (auth_headers, client, campaign_resources, db_session,
                                     recipient_resources, activate_campaign)


def test_window_threshold():
    assert not assess_window(["failed"] * 4)
    assert not assess_window(["failed"] * 4 + ["delivered"] * 16)
    assert assess_window(["failed"] * 3 + ["unknown", "held_for_quality_assessment"] + ["sent"] * 15)
    assert not assess_window(["delivered"] * 20)


def test_pause_is_persistent_and_resume_resets_window(db_session, recipient_resources, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "FAILURE_WINDOW", 1)
    cid = uuid.UUID(recipient_resources["campaign"]["id"])
    campaign = activate_campaign(db_session, cid)
    from app.models.contact import Contact
    other = Contact(user_id=campaign.created_by, full_name="Pending", phone_number="+918100000010")
    db_session.add(other)
    db_session.flush()
    db_session.add(Delivery(campaign_id=cid, contact_id=other.id, status="pending"))
    db_session.add(Delivery(campaign_id=cid, contact_id=recipient_resources["contact_id"],
                            status="sent", report_status="failed"))
    db_session.commit()
    assert check_campaign(db_session, cid)
    db_session.refresh(campaign)
    assert campaign.status == "paused" and campaign.pause_reason
    assert not check_campaign(db_session, cid)
    update_campaign_status(db_session, campaign, "running")
    assert not campaign.pause_reason
    assert not check_campaign(db_session, cid)
