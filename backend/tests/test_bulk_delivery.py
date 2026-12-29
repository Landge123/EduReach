import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from tests.test_campaigns_api import (auth_headers, client, campaign_resources,
    recipient_resources, db_session, delivery_session_binding, activate_campaign,
    get_delivery)
from app.modules.campaigns import delivery_service as service
from app.modules.campaigns.reports import apply_receipt


def test_report_identity_and_monotonic_status():
    row = SimpleNamespace(provider_message_id="abc", report_status=None)
    now = datetime.now(timezone.utc)
    def apply(state, rid="abc"):
        return apply_receipt(row, dict(status=state, requestId=rid), now)
    assert not apply("read", "unrelated")
    assert apply("held_for_quality_assessment")
    assert apply("delivered")
    assert not apply("failed")
    assert apply("read")
    assert not apply("submitted")
    assert row.report_due_at is None


def test_pause_resume_cancel(client, auth_headers, db_session, recipient_resources,
                             delivery_session_binding):
    cid = uuid.UUID(recipient_resources["campaign"]["id"])
    campaign = activate_campaign(db_session, cid)
    service.prepare_campaign_deliveries(db_session, campaign)
    row = get_delivery(db_session, cid, recipient_resources["contact_id"])
    def change(status):
        response = client.patch(f"/api/v1/campaigns/{cid}/status", headers=auth_headers,
                                json={"status": status})
        assert response.status_code == 200, response.text
    change("paused")
    assert service.process_delivery(row.id) == "not_claimed"
    change("running")
    change("cancelled")
    db_session.refresh(row)
    assert row.status == "skipped"
    assert service.finalize_campaign(db_session, campaign) == "cancelled"


def test_receipt_hint_and_analytics(client, db_session, auth_headers, recipient_resources,
                                    monkeypatch):
    cid = uuid.UUID(recipient_resources["campaign"]["id"])
    campaign = activate_campaign(db_session, cid)
    service.prepare_campaign_deliveries(db_session, campaign)
    row = get_delivery(db_session, cid, recipient_resources["contact_id"])
    row.provider_message_id = "test-id"
    row.status = "sent"
    row.report_due_at = datetime.now(timezone.utc)
    db_session.commit()
    url = "/api/v1/webhooks/msg91"
    body = {"requestId": "test-id", "status": "read"}
    assert client.post(url, json=body).status_code == 403
    monkeypatch.setattr(service.settings, "REPORT_WEBHOOK_TOKEN", "x" * 40)
    assert client.post(url, json=body, headers={"Authorization": "Bearer " + "x"*40}).status_code == 202
    db_session.refresh(row)
    assert row.report_status is None
    assert apply_receipt(row, dict(requestId="test-id", status="failed",
                         failureReason="131049: held"), datetime.now(timezone.utc))
    db_session.commit()
    data = client.get(f"/api/v1/analytics/campaigns/{cid}", headers=auth_headers).json()
    assert data["receipts"] == {"failed": 1}
    assert data["failure_reasons"] == {"131049: held": 1}
    assert data["sent"] == 1


def test_reconcile_checks_sender_and_request(db_session, recipient_resources,
                                             delivery_session_binding, monkeypatch):
    import httpx
    from app.modules.campaigns import reports
    monkeypatch.setattr(reports, "SessionLocal", delivery_session_binding)
    cid = uuid.UUID(recipient_resources["campaign"]["id"])
    campaign = activate_campaign(db_session, cid)
    service.prepare_campaign_deliveries(db_session, campaign)
    row = get_delivery(db_session, cid, recipient_resources["contact_id"])
    row.provider_message_id = "match"
    row.status = "sent"
    row.sent_at = row.report_due_at = datetime.now(timezone.utc)
    db_session.commit()

    def handler(req):
        assert req.url.params["requestId"] == "match"
        assert req.url.params["endDate"] == str(datetime.now(timezone.utc).date())
        return httpx.Response(200, json={"data": [
            {"requestId": "match", "integratedNumber": "000", "status": "failed"},
            {"requestId": "match", "integratedNumber": "919876543210", "status": "delivered"},
        ]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        assert reports.fetch_report(http, row.id)
    db_session.refresh(row)
    assert row.report_status == "delivered"
    assert row.report_due_at > row.sent_at
