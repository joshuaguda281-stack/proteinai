from fastapi import APIRouter

from backend.api.v1 import auth, consumer, dashboard, enquiries, farmers, listings, reference, sources

router = APIRouter()
for module in (auth, farmers, reference, sources, listings, enquiries, dashboard, consumer):
    router.include_router(module.router)
