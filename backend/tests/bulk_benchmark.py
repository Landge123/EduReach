"""Explicit-only load test. Run through scripts/run_tests.py on disposable services."""
import time
import os
import uuid
import pytest
from sqlalchemy import text
from tests.test_campaigns_api import (client, auth_headers, campaign_resources,
                                     recipient_resources, activate_campaign, SuccessfulMSG91Client)
from app.modules.campaigns import delivery_service as svc


@pytest.fixture
def db_session():
    assert svc.settings.APP_ENV == "testing" and svc.engine.url.database == "edureach_test"
    with svc.SessionLocal() as db:
        yield db


def test_bulk(db_session, recipient_resources, monkeypatch):
    cid = uuid.UUID(recipient_resources["campaign"]["id"])
    campaign = activate_campaign(db_session, cid)
    start = time.monotonic()
    db_session.execute(text("""
        WITH people AS (
          INSERT INTO contacts (id,user_id,phone_number,is_active,created_at,updated_at,custom_fields)
          SELECT gen_random_uuid(),:owner,'+918'||lpad(n::text,9,'0'),true,now(),now(),'{}'
          FROM generate_series(1,99999) n RETURNING id
        ), members AS (
          INSERT INTO contact_list_members (id,contact_id,contact_list_id,added_at)
          SELECT gen_random_uuid(),id,:list_id,now() FROM people
        )
        INSERT INTO consent_records (id,contact_id,channel_id,status,source,evidence_reference,captured_at,metadata_json)
        SELECT gen_random_uuid(),id,:channel,'granted','simulation','test',now(),'{}' FROM people
    """), dict(owner=campaign.created_by, list_id=campaign.contact_list_id, channel=campaign.channel_id))
    db_session.commit()
    assert svc.prepare_campaign_deliveries(db_session, campaign) == 100000
    print("100k seeded and frozen in", time.monotonic()-start)
    calls = []
    class Fake(SuccessfulMSG91Client):
        async def send_template(self, request):
            calls.append(str(request))
            return await super().send_template(request)
    monkeypatch.setattr(svc, "MSG91Client", Fake)
    monkeypatch.setattr(svc.settings, "SEND_RATE_PER_SECOND", 50)
    monkeypatch.setattr(svc.settings, "DELIVERY_BATCH_SIZE", 100)
    batches = int(os.getenv("SIMULATED_BATCHES", "2"))
    assert 1 <= batches <= 100
    for _ in range(batches):
        outcome = svc.run_campaign_delivery(cid)
        assert outcome["continue"] and outcome["results"]["sent"] == 100
    assert len(set(calls)) == len(calls) == 100 * batches
    print(len(calls), "unique simulated sends, total seconds", time.monotonic()-start)
