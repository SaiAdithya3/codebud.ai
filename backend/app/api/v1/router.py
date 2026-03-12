"""Main v1 API router that aggregates all sub-routers."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.git_providers import router as git_providers_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.github import router as github_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.policies import router as policies_router
from app.api.v1.pull_requests import router as pull_requests_router
from app.api.v1.repositories import router as repositories_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.webhooks import router as webhooks_router

api_v1_router = APIRouter()

api_v1_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_v1_router.include_router(organizations_router, prefix="/organizations", tags=["organizations"])
api_v1_router.include_router(git_providers_router, tags=["git-providers"])
api_v1_router.include_router(github_router, tags=["github"])
api_v1_router.include_router(repositories_router, tags=["repositories"])
api_v1_router.include_router(pull_requests_router, tags=["pull-requests"])
api_v1_router.include_router(reviews_router, tags=["reviews"])
api_v1_router.include_router(webhooks_router, prefix="/webhooks", tags=["webhooks"])
api_v1_router.include_router(policies_router, tags=["policies"])
api_v1_router.include_router(dashboard_router, tags=["dashboard"])
api_v1_router.include_router(knowledge_router, tags=["knowledge"])
