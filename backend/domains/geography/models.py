import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, String, UniqueConstraint, Uuid, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.db import Base, IdMixin, TimestampMixin, in_list

UNIT_DIMENSIONS = ("mass", "volume", "area", "count", "length", "time")


class Currency(Base, TimestampMixin):
    __tablename__ = "currencies"
    code: Mapped[str] = mapped_column(String(3), primary_key=True)  # ISO 4217
    name: Mapped[str] = mapped_column(String(80))
    minor_unit_digits: Mapped[int] = mapped_column(Integer, default=2)


class Country(Base, TimestampMixin):
    __tablename__ = "countries"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)  # ISO 3166-1 alpha-2
    name: Mapped[str] = mapped_column(String(80))
    default_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"))
    default_language: Mapped[str] = mapped_column(String(8), default="en")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class Region(Base, IdMixin, TimestampMixin):
    """Any administrative unit. level 1 = county or equivalent, 2 = sub-county, and so on."""

    __tablename__ = "regions"
    country_code: Mapped[str] = mapped_column(ForeignKey("countries.code"), index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("regions.id"), nullable=True, index=True)
    level: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(120))
    code: Mapped[str] = mapped_column(String(20))
    source_note: Mapped[str | None] = mapped_column(String(400), nullable=True)

    __table_args__ = (UniqueConstraint("country_code", "level", "code"),)


class Unit(Base, TimestampMixin):
    __tablename__ = "units"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    dimension: Mapped[str] = mapped_column(String(10))
    base_unit: Mapped[str] = mapped_column(String(20))
    to_base_factor: Mapped[float] = mapped_column(Float)

    __table_args__ = (CheckConstraint(in_list("dimension", UNIT_DIMENSIONS), name="dimension"),)
