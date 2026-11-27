import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.db import Base, IdMixin, TimestampMixin, in_list

ROLES = ("consumer", "farmer", "reviewer", "admin")
SELF_REGISTER_ROLES = ("consumer", "farmer")  # reviewer and admin are never self-assigned
VERIFICATION_STATUSES = ("unverified", "pending", "verified")


class User(Base, IdMixin, TimestampMixin):
    __tablename__ = "users"
    auth_provider: Mapped[str] = mapped_column(String(20), default="local")  # local now, cognito later
    auth_subject: Mapped[str] = mapped_column(String(128))  # the provider's id for this user
    email: Mapped[str | None] = mapped_column(String(254), unique=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)  # null for Cognito users
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(10), default="consumer")
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")
    country_code: Mapped[str | None] = mapped_column(ForeignKey("countries.code"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    farmer_profile: Mapped["FarmerProfile | None"] = relationship(
        back_populates="user", uselist=False, foreign_keys="FarmerProfile.user_id"
    )

    __table_args__ = (
        UniqueConstraint("auth_provider", "auth_subject"),
        CheckConstraint(in_list("role", ROLES), name="role"),
    )


class RefreshToken(Base, IdMixin, TimestampMixin):
    """Only a hash of the token is stored. Tokens rotate on use and belong to a family."""

    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(200), nullable=True)


class AuditLog(Base, IdMixin):
    """Append-only record of security-relevant actions. Never holds secrets."""

    __tablename__ = "audit_log"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(16), nullable=True)


class FarmerProfile(Base, IdMixin, TimestampMixin):
    __tablename__ = "farmer_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    farm_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    public_contact_ok: Mapped[bool] = mapped_column(Boolean, default=False)  # contact details stay hidden unless true
    verified_status: Mapped[str] = mapped_column(String(12), default="unverified")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="farmer_profile", foreign_keys=[user_id])
    farms: Mapped[list["Farm"]] = relationship(back_populates="farmer_profile", cascade="all, delete-orphan")

    __table_args__ = (CheckConstraint(in_list("verified_status", VERIFICATION_STATUSES), name="verified_status"),)


class Farm(Base, IdMixin, TimestampMixin):
    __tablename__ = "farms"
    farmer_profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    region_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("regions.id"), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_unit: Mapped[str | None] = mapped_column(ForeignKey("units.code"), nullable=True)
    water_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    power_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    connectivity: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    farmer_profile: Mapped[FarmerProfile] = relationship(back_populates="farms")

    __table_args__ = (
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="latitude"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="longitude"),
        CheckConstraint("area_value IS NULL OR area_value > 0", name="area_positive"),
    )
