from fastapi import APIRouter, Depends
from app.api.v1 import documents, health, jobs, remediation
from app.core.security import verify_api_key

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)

protected_deps = [Depends(verify_api_key)]
api_router.include_router(documents.router, dependencies=protected_deps)
api_router.include_router(jobs.router, dependencies=protected_deps)
api_router.include_router(remediation.router, dependencies=protected_deps)
