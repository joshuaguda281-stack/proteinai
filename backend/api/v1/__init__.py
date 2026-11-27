from fastapi import APIRouter

from backend.api.v1 import auth, consumer, dashboard, enquiries, farmers, knowledge, listings, plans, reference, sources

router = APIRouter()
for module in (auth, farmers, reference, sources, listings, enquiries, dashboard, consumer, plans, knowledge):
    router.include_router(module.router)
