from fastapi import APIRouter

from app.core.dependencies import DbSession
from app.domains.validation.engine import ValidationEngine
from app.domains.validation.schemas import ValidateCodeRequest, ValidateCodeResponse

router = APIRouter(prefix="/api/v1/validate", tags=["validation"])


@router.post("/code", response_model=ValidateCodeResponse)
async def validate_code(request: ValidateCodeRequest, session: DbSession):
    engine = ValidationEngine(session)
    return await engine.validate_code(request)
