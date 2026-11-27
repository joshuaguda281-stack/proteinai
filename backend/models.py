"""Imports every model so Base.metadata knows all tables (used by Alembic and tests)."""
from backend.ai.models import AiRun  # noqa: F401
from backend.domains.catalogue.models import NutritionRecord, ProteinSource, ProteinSourceName  # noqa: F401
from backend.domains.geography.models import Country, Currency, Region, Unit  # noqa: F401
from backend.domains.identity.models import AuditLog, Farm, FarmerProfile, RefreshToken, User  # noqa: F401
from backend.domains.knowledge.models import Source  # noqa: F401
from backend.domains.production.models import ProductionProfile  # noqa: F401
from backend.domains.marketplace.models import Enquiry, EnquiryMessage, Listing  # noqa: F401
from backend.domains.planning.models import FarmPlan, PlanAllocation  # noqa: F401
