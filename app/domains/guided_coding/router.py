import uuid

from fastapi import APIRouter

from app.core.dependencies import DbSession
from app.domains.guided_coding.engine import GuidedCodingEngine
from app.domains.guided_coding.schemas import (
    AnswerRequest,
    SessionStateResponse,
    StartSessionRequest,
)

router = APIRouter(prefix="/api/v1/coding", tags=["guided_coding"])


@router.post("/sessions", response_model=SessionStateResponse)
async def start_session(request: StartSessionRequest, session: DbSession):
    engine = GuidedCodingEngine(session)
    return await engine.start_session(request.code_system, request.entry_point)


@router.get("/sessions/{session_id}", response_model=SessionStateResponse)
async def get_session(session_id: uuid.UUID, session: DbSession):
    engine = GuidedCodingEngine(session)
    return await engine.get_session(session_id)


@router.post(
    "/sessions/{session_id}/answer", response_model=SessionStateResponse
)
async def submit_answer(
    session_id: uuid.UUID, request: AnswerRequest, session: DbSession
):
    engine = GuidedCodingEngine(session)
    return await engine.answer(session_id, request.answer)


@router.post(
    "/sessions/{session_id}/back", response_model=SessionStateResponse
)
async def go_back(session_id: uuid.UUID, session: DbSession):
    engine = GuidedCodingEngine(session)
    return await engine.go_back(session_id)


@router.delete("/sessions/{session_id}", status_code=204)
async def abandon_session(session_id: uuid.UUID, session: DbSession):
    engine = GuidedCodingEngine(session)
    await engine.abandon_session(session_id)
