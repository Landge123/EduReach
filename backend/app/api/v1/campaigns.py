
from uuid import UUID
from hashlib import sha256
from app.models.delivery import Delivery
from app.models.provider_account import ProviderAccount
from app.models.channel import Channel
from app.api.v1.provider_accounts import account_templates
from app.core.config import settings
from typing import Literal
from sqlalchemy import select
from app.models.campaign import Campaign

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user

from datetime import datetime, timezone
from app.workers.tasks import send_campaign
from app.modules.campaigns.delivery_service import freeze_audience

from app.modules.campaigns.service import (
    create_campaign,
    get_campaign,
    get_campaigns,
    update_campaign_status,
    schedule_campaign,
)

from app.modules.campaigns.eligibility import (
    get_campaign_recipient_eligibility,
)

from app.schemas.campaign import (
    CampaignCreate,
    CampaignResponse,
    CampaignSchedule,
    CampaignRecipientEligibilityResponse,
)


router = APIRouter(
    prefix="/campaigns",
    tags=["Campaigns"],
    dependencies=[Depends(get_current_user)],
)


class CampaignStatusUpdate(BaseModel):
    status: Literal[
        "scheduled",
        "running",
        "completed",
        "failed",
        "cancelled",
        "paused",
    ]


@router.post(
    "/",
    response_model=CampaignResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_new_campaign(
    campaign_data: CampaignCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        return create_campaign(
            db,
            campaign_data,
            current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get("/", response_model=list[CampaignResponse])
def list_campaigns(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return get_campaigns(
        db,
        current_user.id,
        skip,
        limit,
    )


@router.get("/{campaign_id}", response_model=CampaignResponse)
def read_campaign(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = get_campaign(
        db,
        campaign_id,
        current_user.id,
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    return campaign


@router.patch(
    "/{campaign_id}/status",
    response_model=CampaignResponse,
)
def change_campaign_status(
    campaign_id: UUID,
    status_data: CampaignStatusUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = db.scalar(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.created_by == current_user.id,
        ).with_for_update()
        .execution_options(populate_existing=True)
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    try:
        return update_campaign_status(
            db,
            campaign,
            status_data.status,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.patch(
    "/{campaign_id}/schedule",
    response_model=CampaignResponse,
)
def schedule_existing_campaign(
    campaign_id: UUID,
    schedule_data: CampaignSchedule,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = db.scalar(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.created_by == current_user.id,
        ).with_for_update()
        .execution_options(populate_existing=True)
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    try:
        return schedule_campaign(
            db,
            campaign,
            schedule_data,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/{campaign_id}/recipients/preview",
    response_model=CampaignRecipientEligibilityResponse,
)
def preview_campaign_recipients(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = get_campaign(
        db,
        campaign_id,
        current_user.id,
    )

    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    return get_campaign_recipient_eligibility(
        db, campaign, frozen_only=campaign.audience_frozen,
    )


@router.post("/{campaign_id}/dispatch-now")
def dispatch_campaign_now(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = db.scalar(
        select(Campaign)
        .where(
            Campaign.id == campaign_id,
            Campaign.created_by == current_user.id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if campaign is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    if campaign.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft campaigns can be sent immediately.",
        )

    eligibility = get_campaign_recipient_eligibility(db, campaign)
    if eligibility.get("eligible_count", 0) <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign has no eligible recipients. Review recipient eligibility before sending.",
        )

    now = datetime.now(timezone.utc)
    campaign.status = "running"
    campaign.updated_at = now

    try:
        freeze_audience(db, campaign, eligibility["eligible"])
        db.commit()
        db.refresh(campaign)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to activate campaign for immediate dispatch.",
        )

    try:
        send_campaign.delay(str(campaign.id))
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "Immediate campaign dispatch enqueue failed",
            extra={"campaign_id": str(campaign.id)},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Campaign was activated but could not be queued. "
                "Automatic reconciliation will retry dispatch."
            ),
        )

    return {
        "message": "Campaign queued for immediate dispatch.",
        "campaign_id": str(campaign.id),
        "status": campaign.status,
        "eligible_count": eligibility["eligible_count"],
    }


@router.post("/{campaign_id}/dispatch")
def dispatch_campaign(
    campaign_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    campaign = db.scalar(
        select(Campaign)
        .where(
            Campaign.id == campaign_id,
            Campaign.created_by == current_user.id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if campaign is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found",
        )

    if campaign.status != "scheduled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only scheduled campaigns can be dispatched.",
        )

    if campaign.scheduled_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign has no scheduled time.",
        )

    now = datetime.now(timezone.utc)
    scheduled_at = campaign.scheduled_at

    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

    if scheduled_at > now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign is not due yet.",
        )

    campaign.status = "running"
    campaign.updated_at = now

    try:
        freeze_audience(db, campaign)
        db.commit()
        db.refresh(campaign)
    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to update campaign status.",
        )

    try:
        task = send_campaign.delay(str(campaign.id))

    except Exception:
        # Leave campaign running. The periodic reconciliation task
        # will attempt to enqueue it again.
        import logging

        logging.getLogger(__name__).exception(
            "Campaign dispatch enqueue failed",
            extra={"campaign_id": str(campaign.id)},
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Campaign was activated but could not be queued. "
                "Automatic reconciliation will retry dispatch."
            ),
        )

    return {
        "campaign_id": str(campaign.id),
        "status": "queued",
        "task_id": task.id,
        "message": "Campaign delivery has been queued.",
    }


class RetryRequest(BaseModel):
    revision: str
    template_name: str
    template_language: str
    confirm: Literal[True]


def _retry_plan(db, campaign_id, user_id, *, lock=False):
    query = select(Campaign).where(Campaign.id == campaign_id, Campaign.created_by == user_id)
    campaign = db.scalar(query.with_for_update() if lock else query)
    if not campaign:
        raise HTTPException(404, "Campaign not found.")
    if campaign.status != "failed" or not campaign.audience_frozen:
        raise HTTPException(409, "Refresh campaigns. Only failed, previously dispatched campaigns can be retried.")
    account = db.scalar(select(ProviderAccount).join(Channel).where(
        ProviderAccount.id == campaign.provider_account_id, ProviderAccount.user_id == user_id,
        Channel.id == campaign.channel_id, Channel.user_id == user_id, Channel.is_active.is_(True),
    ))
    if not account:
        raise HTTPException(409, "Check the sender account and active channel.")
    deliveries = select(Delivery).where(Delivery.campaign_id == campaign.id).order_by(Delivery.id)
    records = db.scalars(deliveries.with_for_update() if lock else deliveries).all()
    if not records:
        raise HTTPException(409, "There are no delivery attempts to retry. Check the list and consent, then open Analytics to create a new draft.")
    eligible = get_campaign_recipient_eligibility(db, campaign, frozen_only=True)
    phones = {item["contact_id"]: item["phone_number"] for item in eligible["eligible"]}
    # Only definite rejections. Never retry accepted, uncertain or reported messages.
    rejected = [d for d in records if d.status == "failed"
                and d.provider_message_id is None and d.sent_at is None
                and not d.provider_response and not d.report_status
                and d.error_message in {f"MSG91 returned HTTP {code}." for code in (400, 401, 403, 404, 422)}
                and d.attempt_count < settings.DELIVERY_MAX_ATTEMPTS]
    targets = [d for d in rejected if str(d.contact_id) in phones]
    if not targets:
        raise HTTPException(409, "No safe retries. Check delivery analytics, consent and attempt limits.")
    options = account_templates(account)
    if len(rejected) != len(records) or campaign.template_components:
        options = [t for t in options if t["name"] == campaign.template_name
                   and t["language"] == campaign.template_language]
    if not options:
        raise HTTPException(409, "No matching approved template for this sender.")
    revision = sha256(str(campaign.updated_at).encode())
    for d in targets:
        revision.update(f"{d.id}:{d.attempt_count}:{phones[str(d.contact_id)]}".encode())
    return campaign, targets, {
        "count": len(targets), "revision": revision.hexdigest(), "templates": options,
        "errors": sorted({d.error_message for d in targets}),
    }


@router.get("/{campaign_id}/retry-preview")
def retry_preview(campaign_id: UUID, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    return _retry_plan(db, campaign_id, current_user.id)[2]


@router.post("/{campaign_id}/retry-failed")
def retry_failed(campaign_id: UUID, payload: RetryRequest, db: Session = Depends(get_db),
                 current_user=Depends(get_current_user)):
    campaign, targets, plan = _retry_plan(db, campaign_id, current_user.id, lock=True)
    if plan["revision"] != payload.revision:
        raise HTTPException(409, "Recipients or campaign changed. Review the retry again.")
    if {"name": payload.template_name, "language": payload.template_language} not in plan["templates"]:
        raise HTTPException(409, "Choose an approved template and language.")
    campaign.template_name = payload.template_name
    campaign.template_language = payload.template_language
    campaign.status = "running"
    campaign.updated_at = datetime.now(timezone.utc)
    campaign.pause_reason = None
    for delivery in targets:
        delivery.status = "pending"
        delivery.error_message = None
        delivery.next_attempt_at = None
    db.commit()
    try:
        send_campaign.delay(str(campaign_id))
    except Exception:
        return {"message": "Retry saved. Automatic reconciliation will queue it. Do not resubmit."}
    return {"message": f"Queued {len(targets)} previously rejected deliveries. Check analytics for outcomes."}
