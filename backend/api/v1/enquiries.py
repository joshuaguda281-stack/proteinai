"""Enquiries: a consumer contacts the farmer behind a listing. Messages go through the platform.

Neither side sees the other's email or phone. Only participants can read a conversation.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.deps import current_user
from backend.core.db import get_db, utcnow
from backend.core.ratelimit import limiter
from backend.core.validation import clean_text
from backend.domains.identity.models import FarmerProfile, User
from backend.domains.identity.service import audit
from backend.domains.marketplace.models import Enquiry, EnquiryMessage, Listing

router = APIRouter(tags=["marketplace"])
MAX_MESSAGE = 1000


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)


def _throttle(user: User):
    wait = limiter.check(f"enq:{user.id}", per_min=5, per_day=100)
    if wait:
        raise HTTPException(status_code=429, detail="You are sending messages too quickly. Please wait a moment.", headers={"Retry-After": str(wait)})


def _farmer_user(db: Session, listing: Listing) -> User:
    return db.get(User, db.get(FarmerProfile, listing.farmer_profile_id).user_id)


def _participant(db: Session, user: User, enquiry_id: uuid.UUID) -> tuple[Enquiry, Listing, User, User]:
    """The enquiry, its listing, the consumer and the farmer. Anyone else gets a plain 404."""
    enquiry = db.get(Enquiry, enquiry_id)
    if enquiry is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    listing = db.get(Listing, enquiry.listing_id)
    consumer, farmer = db.get(User, enquiry.consumer_user_id), _farmer_user(db, listing)
    if user.id not in (consumer.id, farmer.id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return enquiry, listing, consumer, farmer


def _clean(body: str) -> str:
    text = clean_text(body, field="Message", max_chars=MAX_MESSAGE)
    if not text:
        raise HTTPException(status_code=400, detail="Please write a message.")
    return text


def _add_message(db: Session, enquiry: Enquiry, sender: User, text: str) -> EnquiryMessage:
    message = EnquiryMessage(enquiry_id=enquiry.id, sender_user_id=sender.id, body=text)
    db.add(message)
    enquiry.last_message_at = utcnow()
    enquiry.status = "open"
    db.flush()
    return message


def _message_out(message: EnquiryMessage, me: User, names: dict) -> dict:
    return {"id": str(message.id), "from_me": message.sender_user_id == me.id, "sender_name": names[message.sender_user_id],
            "body": message.body, "sent_at": message.created_at.isoformat()}


def _summary(db: Session, enquiry: Enquiry, listing: Listing, consumer: User, farmer: User, me: User) -> dict:
    last = db.scalar(select(EnquiryMessage).where(EnquiryMessage.enquiry_id == enquiry.id).order_by(EnquiryMessage.created_at.desc()))
    other = farmer if me.id == consumer.id else consumer
    return {
        "id": str(enquiry.id), "status": enquiry.status, "role": "consumer" if me.id == consumer.id else "farmer",
        "listing": {"id": str(listing.id), "title": listing.title, "lot_code": listing.lot_code},
        "other_party": other.display_name,
        "last_message": {"body": last.body[:140], "from_me": last.sender_user_id == me.id, "at": last.created_at.isoformat()} if last else None,
        "awaiting_reply": bool(last and last.sender_user_id != me.id),  # the last word belongs to the other person
    }


def conversations_for(db: Session, me: User) -> list[dict]:
    mine_as_consumer = select(Enquiry).where(Enquiry.consumer_user_id == me.id)
    profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == me.id))
    rows = list(db.scalars(mine_as_consumer))
    if profile:
        rows += list(db.scalars(select(Enquiry).join(Listing, Enquiry.listing_id == Listing.id).where(Listing.farmer_profile_id == profile.id)))
    rows.sort(key=lambda e: e.last_message_at or e.created_at, reverse=True)
    out = []
    for enquiry in rows:
        listing = db.get(Listing, enquiry.listing_id)
        out.append(_summary(db, enquiry, listing, db.get(User, enquiry.consumer_user_id), _farmer_user(db, listing), me))
    return out


@router.post("/listings/{listing_id}/enquiries", status_code=201)
def start_enquiry(listing_id: uuid.UUID, body: MessageIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _throttle(user)
    listing = db.get(Listing, listing_id)
    if listing is None or listing.status == "withdrawn":
        raise HTTPException(status_code=404, detail="Listing not found.")
    farmer = _farmer_user(db, listing)
    if farmer.id == user.id:
        raise HTTPException(status_code=400, detail="This is your own listing.")
    text = _clean(body.message)
    enquiry = db.scalar(select(Enquiry).where(Enquiry.listing_id == listing.id, Enquiry.consumer_user_id == user.id))
    if enquiry is None:  # one conversation per person per listing; further messages join it
        enquiry = Enquiry(listing_id=listing.id, consumer_user_id=user.id, status="open")
        db.add(enquiry)
        db.flush()
        audit(db, "enquiry.started", actor_id=user.id, entity_type="listing", entity_id=listing.id)
    _add_message(db, enquiry, user, text)
    db.commit()
    return _summary(db, enquiry, listing, user, farmer, user)


@router.get("/enquiries")
def my_conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return conversations_for(db, user)


@router.get("/enquiries/{enquiry_id}")
def get_conversation(enquiry_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    enquiry, listing, consumer, farmer = _participant(db, user, enquiry_id)
    messages = db.scalars(select(EnquiryMessage).where(EnquiryMessage.enquiry_id == enquiry.id).order_by(EnquiryMessage.created_at)).all()
    names = {consumer.id: consumer.display_name, farmer.id: farmer.display_name}
    return {**_summary(db, enquiry, listing, consumer, farmer, user), "messages": [_message_out(m, user, names) for m in messages]}


@router.post("/enquiries/{enquiry_id}/messages", status_code=201)
def reply(enquiry_id: uuid.UUID, body: MessageIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _throttle(user)
    enquiry, listing, consumer, farmer = _participant(db, user, enquiry_id)
    message = _add_message(db, enquiry, user, _clean(body.message))
    db.commit()
    return _message_out(message, user, {consumer.id: consumer.display_name, farmer.id: farmer.display_name})
