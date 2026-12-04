from fastapi import APIRouter

from app import schemas
from app.api.deps import Runner

router = APIRouter(tags=["providers"])


@router.get("/providers")
async def list_providers(runner: Runner) -> schemas.ProvidersOut:
    return schemas.ProvidersOut(
        default=runner.providers.default,
        providers=[
            schemas.ProviderOut(name=name, model=provider.model, is_fake=name == "fake")
            for name, provider in runner.providers.providers.items()
        ],
    )
