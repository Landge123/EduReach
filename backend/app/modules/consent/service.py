
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.channel import Channel
from app.models.contact import Contact
from app.models.consent import AUTOMATIC_SOURCES, ConsentRecord
from app.schemas.consent import ConsentCreate


def create_consent(
    db: Session,
    consent_data: ConsentCreate,
    user_id,
) -> ConsentRecord:
    contact = db.scalar(
        select(Contact).where(
            Contact.id == consent_data.contact_id,
            Contact.user_id == user_id,
        ).with_for_update()
    )

    if not contact or not contact.is_active:
        raise ValueError("Active contact not found")

    channel = db.scalar(
        select(Channel).where(
            Channel.id == consent_data.channel_id,
            Channel.user_id == user_id,
        )
    )

    if not channel:
        raise ValueError("Channel not found")

    if not channel.is_active:
        raise ValueError("Channel is inactive")

    if consent_data.status != "granted":
        raise ValueError("New consent must have granted status")

    if not consent_data.source.strip() or consent_data.source.strip() in AUTOMATIC_SOURCES:
        raise ValueError("Provide an explicit consent source")

    existing = db.scalar(
        select(ConsentRecord).where(
            ConsentRecord.contact_id == consent_data.contact_id,
            ConsentRecord.channel_id == consent_data.channel_id,
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
            ConsentRecord.source.not_in(AUTOMATIC_SOURCES),
        )
    )

    if existing:
        raise ValueError("Active consent already exists")

    consent = ConsentRecord(
        contact_id=consent_data.contact_id,
        channel_id=consent_data.channel_id,
        status="granted",
        source=consent_data.source.strip(),
        evidence_reference=consent_data.evidence_reference,
        metadata_json=consent_data.metadata_json,
    )

    db.add(consent)
    db.commit()
    db.refresh(consent)

    return consent


def get_contact_consents(
    db: Session,
    contact_id,
    user_id,
) -> list[ConsentRecord]:
    query = (
        select(ConsentRecord)
        .join(Contact, Contact.id == ConsentRecord.contact_id)
        .where(
            ConsentRecord.contact_id == contact_id,
            Contact.user_id == user_id,
        )
        .order_by(ConsentRecord.captured_at.desc())
    )

    return list(db.scalars(query).all())


def revoke_consent(
    db: Session,
    contact_id,
    channel_id,
    user_id,
) -> ConsentRecord:
    consents = db.scalars(
        select(ConsentRecord)
        .join(Contact, Contact.id == ConsentRecord.contact_id)
        .join(Channel, Channel.id == ConsentRecord.channel_id)
        .where(
            ConsentRecord.contact_id == contact_id,
            ConsentRecord.channel_id == channel_id,
            Contact.user_id == user_id,
            Channel.user_id == user_id,
            ConsentRecord.status == "granted",
            ConsentRecord.revoked_at.is_(None),
        )
        .order_by(ConsentRecord.captured_at.desc())
        .with_for_update(of=ConsentRecord)
    ).all()

    if not consents:
        raise ValueError("Active consent not found")

    revoked_at = datetime.now(timezone.utc)

    for consent in consents:
        consent.status = "revoked"
        consent.revoked_at = revoked_at

    db.commit()
    db.refresh(consents[0])

    return consents[0]
