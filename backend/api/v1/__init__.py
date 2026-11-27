from fastapi import APIRouter

from backend.api.v1 import auth, consumer, dashboard, enquiries, farmers, listings, plans, reference, sources

router = APIRouter()
for module in (auth, farmers, reference, sources, listings, enquiries, dashboard, consumer, plans):
    router.include_router(module.router)
