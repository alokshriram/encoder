import uuid

from pydantic import BaseModel


class StartSessionRequest(BaseModel):
    code_system: str
    entry_point: str


class AnswerRequest(BaseModel):
    answer: str


class OptionResponse(BaseModel):
    answer_text: str
    answer_code: str | None = None


class QuestionResponse(BaseModel):
    question_text: str
    help_text: str | None = None
    options: list[OptionResponse]


class TerminalResult(BaseModel):
    code: str
    description: str


class SessionStateResponse(BaseModel):
    session_id: uuid.UUID
    tree_title: str
    status: str
    step: int
    completed: bool
    question: QuestionResponse | None = None
    terminal_result: TerminalResult | None = None
    history: list[dict] = []
