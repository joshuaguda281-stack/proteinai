from sqlalchemy import CheckConstraint, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.db import PROVENANCE_VALUES, Base, IdMixin, TimestampMixin, in_list
from backend.domains.catalogue.models import CONTENT_STATUSES, PROTEIN_CATEGORIES


class ProductionProfile(Base, IdMixin, TimestampMixin):
    """How a kind of protein is produced. Data, so a new production system needs no new code.

    Starter profiles carry structure only. Target numbers stay empty until a reviewer adds them from sources.
    """

    __tablename__ = "production_profiles"
    slug: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), default="draft")
    provenance: Mapped[str] = mapped_column(String(20), default="ai_generated")
    definition: Mapped[dict] = mapped_column(JSON, default=dict)
    source_ids: Mapped[list] = mapped_column(JSON, default=list)

    __table_args__ = (
        UniqueConstraint("slug", "version"),
        CheckConstraint(in_list("category", PROTEIN_CATEGORIES), name="category"),
        CheckConstraint(in_list("provenance", PROVENANCE_VALUES), name="provenance"),
        CheckConstraint(in_list("status", CONTENT_STATUSES), name="status"),
    )
