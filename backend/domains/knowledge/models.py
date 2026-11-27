import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.db import Base, IdMixin, TimestampMixin, in_list

PUBLISHER_TYPES = ("fao", "kalro", "kebs", "kephis", "ministry", "peer_reviewed", "standard", "other")
TRUST_TIERS = ("primary", "secondary", "unrated")
SOURCE_STATUSES = ("draft", "approved", "rejected")


class Source(Base, IdMixin, TimestampMixin):
    """A reference document. Passages that cite it come in a later phase."""

    __tablename__ = "sources"
    publisher: Mapped[str] = mapped_column(String(200))
    publisher_type: Mapped[str] = mapped_column(String(20), default="other")
    title: Mapped[str] = mapped_column(String(400))
    authors: Mapped[str | None] = mapped_column(String(400), nullable=True)
    identifier: Mapped[str | None] = mapped_column(String(200), nullable=True)  # DOI, standard number
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    published_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    retrieved_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    licence_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # reuse terms, checked before ingesting text
    trust_tier: Mapped[str] = mapped_column(String(12), default="unrated")
    language: Mapped[str] = mapped_column(String(8), default="en")
    status: Mapped[str] = mapped_column(String(10), default="draft")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint(in_list("publisher_type", PUBLISHER_TYPES), name="publisher_type"),
        CheckConstraint(in_list("trust_tier", TRUST_TIERS), name="trust_tier"),
        CheckConstraint(in_list("status", SOURCE_STATUSES), name="status"),
    )
