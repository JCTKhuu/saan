from fastapi import APIRouter

from saan.api import documents, policies

router = APIRouter(prefix="/api")
router.include_router(documents.router)
router.include_router(policies.router)
