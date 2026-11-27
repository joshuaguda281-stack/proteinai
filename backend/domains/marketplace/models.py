"""Listings and enquiries. Discovery and farmer-consumer enquiries only: no payments, orders or commissions."""
import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.db import PROVENANCE_VALUES, Base, IdMixin, TimestampMixin, in_list

LISTING_STATUSES = ("active", "sold_out", "withdrawn")
ENQUIRY_STATUSES = ("open", "closed")


class Listing(Base, IdMixin, TimestampMixin):
    """An advert by a farmer. The price is whatever the farmer typed, so it is labelled farmer-submitted."""

    __tablename__ = "listings"
    farmer_profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), index=True)
    farm_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("farms.id", ondelete="SET NULL"), nullable=True)
    protein_source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("protein_sources.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    quantity_unit: Mapped[str | None] = mapped_column(ForeignKey("units.code"), nullable=True)
    price_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)  # integer minor units, never floats
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), default="KES")
    price_unit: Mapped[str | None] = mapped_column(ForeignKey("units.code"), nullable=True)
    region_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("regions.id"), nullable=True, index=True)
    harvested_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    lot_code: Mapped[str] = mapped_column(String(40), unique=True)  # links a listing to its origin
    status: Mapped[str] = mapped_column(String(12), default="active")
    provenance: Mapped[str] = mapped_column(String(20), default="user_submitted")

    __table_args__ = (
        CheckConstraint(in_list("status", LISTING_STATUSES), name="status"),
        CheckConstraint(in_list("provenance", PROVENANCE_VALUES), name="provenance"),
        CheckConstraint("quantity_value IS NULL OR quantity_value > 0", name="quantity_positive"),
        CheckConstraint("price_minor IS NULL OR price_minor >= 0", name="price_non_negative"),
    )


class Enquiry(Base, IdMixin, TimestampMixin):
    """One conversation between a consumer and the farmer who owns the listing."""

    __tablename__ = "enquiries"
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    consumer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8), default="open")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("listing_id", "consumer_user_id"),
        CheckConstraint(in_list("status", ENQUIRY_STATUSES), name="status"),
    )


class EnquiryMessage(Base, IdMixin, TimestampMixin):
    """Messages go through the platform, so neither side's email or phone is shared unless the farmer opts in."""

    __tablename__ = "enquiry_messages"
    enquiry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("enquiries.id", ondelete="CASCADE"), index=True)
    sender_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
