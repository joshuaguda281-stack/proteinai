"""Farm plans: how a farm's land is divided between enterprises, and what each one is expected to cost and earn."""
import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.db import PROVENANCE_VALUES, Base, IdMixin, TimestampMixin, in_list

PLAN_STATUSES = ("draft", "active")
ALLOCATION_KINDS = ("enterprise", "reserve")


class FarmPlan(Base, IdMixin, TimestampMixin):
    __tablename__ = "farm_plans"
    farmer_profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmer_profiles.id", ondelete="CASCADE"), index=True)
    farm_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("farms.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(160))
    total_area_centi: Mapped[int] = mapped_column(Integer)  # hundredths of the area unit, so splits are exact
    area_unit: Mapped[str] = mapped_column(ForeignKey("units.code"))
    reserve_percent: Mapped[float] = mapped_column(Float, default=10.0)
    goals: Mapped[str | None] = mapped_column(Text, nullable=True)
    conditions: Mapped[dict] = mapped_column(JSON, default=dict)  # water, labour, budget as the farmer described them
    status: Mapped[str] = mapped_column(String(10), default="draft")

    __table_args__ = (
        CheckConstraint(in_list("status", PLAN_STATUSES), name="status"),
        CheckConstraint("total_area_centi > 0", name="area_positive"),
        CheckConstraint("reserve_percent >= 0 AND reserve_percent < 100", name="reserve_range"),
    )


class PlanAllocation(Base, IdMixin, TimestampMixin):
    __tablename__ = "plan_allocations"
    farm_plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farm_plans.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="enterprise")
    protein_source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("protein_sources.id"), nullable=True)
    label: Mapped[str] = mapped_column(String(160))
    position: Mapped[int] = mapped_column(Integer, default=0)
    area_centi: Mapped[int] = mapped_column(Integer)  # computed by the allocator, never typed in or written by the AI
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    ai_notes: Mapped[dict] = mapped_column(JSON, default=dict)  # why, considerations, things to check, risks (AI suggestions)
    assumptions: Mapped[dict] = mapped_column(JSON, default=dict)  # the farmer's own cost lines, yield and price
    provenance: Mapped[str] = mapped_column(String(20), default="computed")

    __table_args__ = (
        CheckConstraint(in_list("kind", ALLOCATION_KINDS), name="kind"),
        CheckConstraint(in_list("provenance", PROVENANCE_VALUES), name="provenance"),
        CheckConstraint("area_centi >= 0", name="area_non_negative"),
    )
