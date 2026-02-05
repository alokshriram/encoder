from fastapi import FastAPI
from sqlalchemy import text

from app.core.config import settings
from app.core.dependencies import DbSession
from app.domains.codes.router import router as codes_router
from app.domains.guided_coding.router import router as guided_coding_router
from app.domains.validation.router import router as validation_router

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready(session: DbSession) -> dict[str, str]:
    await session.execute(text("SELECT 1"))
    return {"status": "ready"}


app.include_router(codes_router)
app.include_router(guided_coding_router)
app.include_router(validation_router)
