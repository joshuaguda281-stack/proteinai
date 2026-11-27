import uuid

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.db import PROVENANCE_VALUES, Base, IdMixin, TimestampMixin, in_list

PROTEIN_CATEGORIES = ("insect", "legume", "plant_protein", "fungi", "algae", "emerging", "other")
CONTENT_STATUSES = ("draft", "reviewed", "approved")


class ProteinSource(Base, IdMixin, TimestampMixin):
    """A kind of alternative protein. The seed list is a starting point, not a complete database."""

    __tablename__ = "protein_sources"
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    category: Mapped[str] = mapped_column(String(20))
    common_name: Mapped[str] = mapped_column(String(160))
    scientific_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_user_defined: Mapped[bool] = mapped_column(Boolean, default=False)
    provenance: Mapped[str] = mapped_column(String(20), default="ai_generated")
    status: Mapped[str] = mapped_column(String(10), default="draft")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint(in_list("category", PROTEIN_CATEGORIES), name="category"),
        CheckConstraint(in_list("provenance", PROVENANCE_VALUES), name="provenance"),
        CheckConstraint(in_list("status", CONTENT_STATUSES), name="status"),
    )


class ProteinSourceName(Base, IdMixin, TimestampMixin):
    """Local and translated names, for example Kiswahili or community names."""

    __tablename__ = "protein_source_names"
    protein_source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("protein_sources.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(160))
    region_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("regions.id"), nullable=True)


NUTRITION_BASES = ("fresh_weight", "dry_matter", "as_sold", "unspecified")


class NutritionRecord(Base, IdMixin, TimestampMixin):
    """Nutrition per 100 g of a protein source.

    A `verified` record must cite a source (enforced by the database). A record written by the AI is an estimate:
    provenance `ai_generated`, shown as a range, never as a measured value.
    """

    __tablename__ = "nutrition_records"
    protein_source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("protein_sources.id", ondelete="CASCADE"), index=True)
    per_quantity_g: Mapped[float] = mapped_column(Float, default=100.0)
    basis: Mapped[str] = mapped_column(String(14), default="unspecified")  # protein % differs a lot between fresh and dry weight
    protein_g_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    protein_g_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_kcal_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_kcal_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat_g_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat_g_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbohydrate_g_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    carbohydrate_g_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    fibre_g_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    fibre_g_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # key nutrients, amino acid notes, benefits, cautions
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sources.id"), nullable=True)
    method_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(10), nullable=True)
    provenance: Mapped[str] = mapped_column(String(20), default="ai_generated")
    status: Mapped[str] = mapped_column(String(10), default="draft")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint(in_list("basis", NUTRITION_BASES), name="basis"),
        CheckConstraint(in_list("provenance", PROVENANCE_VALUES), name="provenance"),
        CheckConstraint(in_list("status", CONTENT_STATUSES), name="status"),
        CheckConstraint("provenance != 'verified' OR source_id IS NOT NULL", name="verified_needs_source"),
        CheckConstraint("protein_g_low IS NULL OR protein_g_high IS NULL OR protein_g_low <= protein_g_high", name="protein_range"),
        CheckConstraint("protein_g_low IS NULL OR (protein_g_low >= 0 AND protein_g_low <= 100)", name="protein_bounds"),
    )
