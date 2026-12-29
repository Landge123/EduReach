import phonenumbers
from phonenumbers import NumberParseException

from sqlalchemy import select, update, func
from app.models.consent import ConsentRecord
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.contact import Contact
from app.models.channel import Channel
from app.schemas.contact import ContactCreate, ContactUpdate


def normalize_phone_number(phone: str | None) -> str | None:
    if phone is None:
        return None

    phone = phone.strip()

    if not phone:
        return None

    try:
        parsed = phonenumbers.parse(phone, "IN")
    except NumberParseException:
        raise ValueError("Invalid phone number")

    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Invalid phone number")

    return phonenumbers.format_number(
        parsed,
        phonenumbers.PhoneNumberFormat.E164,
    )


def record_new_opt_ins(db, contacts, user_id, channel_id, *, upload_id=None):
    """Record the operator's confirmation only for newly inserted phone contacts."""
    if not channel_id:
        return
    channel = db.scalar(select(Channel.id).where(
        Channel.id == channel_id, Channel.user_id == user_id,
        Channel.is_active.is_(True), func.lower(Channel.channel_type) == "whatsapp",
    ))
    if not channel:
        raise ValueError("Select an active WhatsApp channel in this workspace")
    db.add_all([
        ConsentRecord(
            contact_id=contact.id, channel_id=channel, status="granted",
            source="workspace_confirmed_opt_in",
            evidence_reference=f"import:{upload_id}" if upload_id else f"contact:{contact.id}",
            metadata_json={"recorded_by": str(user_id)},
        )
        for contact in contacts if contact.phone_number and contact.is_active
    ])


def create_contact(
    db: Session,
    contact_data: ContactCreate,
    user_id,
) -> Contact:
    phone = normalize_phone_number(contact_data.phone_number)

    contact = Contact(
        user_id=user_id,
        full_name=contact_data.full_name,
        phone_number=phone,
        email=str(contact_data.email).lower() if contact_data.email else None,
        custom_fields=contact_data.custom_fields,
    )

    try:
        db.add(contact)
        db.flush()
        record_new_opt_ins(db, [contact], user_id, contact_data.whatsapp_opt_in_channel_id)
        db.commit()
        db.refresh(contact)
        return contact
    except ValueError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise ValueError(
            "A contact with this phone number already exists in your workspace"
        )


def get_contact(
    db: Session,
    contact_id,
    user_id,
) -> Contact | None:
    return db.scalar(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.user_id == user_id,
        )
    )


def get_contacts(
    db: Session,
    user_id,
    skip: int = 0,
    limit: int = 50,
    search: str | None = None,
) -> list[Contact]:
    query = select(Contact).where(
        Contact.user_id == user_id,
    )

    if search:
        term = f"%{search.strip()}%"
        query = query.where(
            Contact.full_name.ilike(term)
            | Contact.phone_number.ilike(term)
            | Contact.email.ilike(term)
        )

    query = query.order_by(Contact.created_at.desc())
    query = query.offset(skip).limit(limit)

    return list(db.scalars(query).all())


def update_contact(
    db: Session,
    contact: Contact,
    update_data: ContactUpdate,
) -> Contact:
    updates = update_data.model_dump(exclude_unset=True)

    if "phone_number" in updates:
        updates["phone_number"] = normalize_phone_number(
            updates["phone_number"]
        )

        # A replacement phone number must not inherit the previous opt-in.
        db.refresh(contact, with_for_update=True)
        if updates["phone_number"] != contact.phone_number:
            db.execute(
                update(ConsentRecord)
                .where(
                    ConsentRecord.contact_id == contact.id,
                    ConsentRecord.status == "granted",
                    ConsentRecord.revoked_at.is_(None),
                )
                .values(status="revoked", revoked_at=func.now())
            )

    if "email" in updates and updates["email"] is not None:
        updates["email"] = str(updates["email"]).lower()

    for field, value in updates.items():
        setattr(contact, field, value)

    try:
        db.commit()
        db.refresh(contact)
        return contact
    except IntegrityError:
        db.rollback()
        raise ValueError(
            "A contact with this phone number already exists in your workspace"
        )


def delete_contact(db: Session, contact: Contact) -> None:
    contact.is_active = False
    db.commit()
