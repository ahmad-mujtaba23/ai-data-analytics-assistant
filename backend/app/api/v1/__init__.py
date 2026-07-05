from fastapi import APIRouter

from app.api.v1 import auth, chat, datasets, export, jobs, metadata, users

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(datasets.router, prefix="/datasets", tags=["datasets"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(metadata.router, prefix="/datasets", tags=["metadata"])
api_router.include_router(chat.router, prefix="/datasets", tags=["chat"])
api_router.include_router(export.router, prefix="/datasets", tags=["export"])