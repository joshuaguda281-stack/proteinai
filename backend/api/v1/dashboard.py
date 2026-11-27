"""One dashboard endpoint that adapts to the signed-in user's role."""
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.ai.models import AiRun
from backend.api.deps import current_user
from backend.api.v1.enquiries import conversations_for
from backend.core.db import get_db, utcnow
from backend.domains.identity.models import Farm, FarmerProfile, User
from backend.domains.marketplace.models import Listing

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    conversations = conversations_for(db, user)
    since = utcnow() - timedelta(days=30)
    analyses = db.scalar(select(func.count()).select_from(AiRun).where(AiRun.user_id == user.id, AiRun.capability_id == "protein.identify", AiRun.created_at >= since))
    out = {
        "user": {"display_name": user.display_name, "role": user.role},
        "analyses_30d": analyses,
        "enquiries": {"total": len(conversations), "awaiting_reply": sum(1 for c in conversations if c["awaiting_reply"])},
        "recent_conversations": conversations[:5],
    }
    if user.role in ("farmer", "admin"):
        profile = db.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id))
        listings = list(db.scalars(select(Listing).where(Listing.farmer_profile_id == profile.id))) if profile else []
        out["farmer"] = {
            "farms": db.scalar(select(func.count()).select_from(Farm).where(Farm.farmer_profile_id == profile.id)) if profile else 0,
            "listings": {"active": sum(1 for l in listings if l.status == "active"), "total": len(listings)},
            "verified_status": profile.verified_status if profile else "unverified",
        }
    return out
