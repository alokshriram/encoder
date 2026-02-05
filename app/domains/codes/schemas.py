import uuid
from datetime import date, datetime

from pydantic import BaseModel


class CodeSystemResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None = None

    model_config = {"from_attributes": True}


class CodeSetResponse(BaseModel):
    id: uuid.UUID
    version: str
    effective_date: date | None = None
    is_active: bool

    model_config = {"from_attributes": True}


class MedicalCodeResponse(BaseModel):
    id: uuid.UUID
    code: str
    description: str
    short_description: str | None = None
    is_billable: bool
    category: str | None = None
    clinical_flags: dict | None = None
    code_system: str | None = None
    version: str | None = None

    model_config = {"from_attributes": True}


class CodeVersionsResponse(BaseModel):
    code_system: str
    versions: list[CodeSetResponse]


class SearchResultItem(BaseModel):
    id: str
    code: str
    description: str
    is_billable: bool
    category: str | None = None
    score: float = 1.0


class SearchResponse(BaseModel):
    query: str
    system: str
    results: list[SearchResultItem]
    total: int
    limit: int
    offset: int


class AutocompleteItem(BaseModel):
    code: str
    description: str
    is_billable: bool


class AutocompleteResponse(BaseModel):
    query: str
    suggestions: list[AutocompleteItem]


class RelationshipItem(BaseModel):
    relationship_type: str
    target_code: str
    description: str | None = None

    model_config = {"from_attributes": True}


class RelatedCodesResponse(BaseModel):
    code: str
    code_system: str
    relationships: list[RelationshipItem]


class HierarchyItem(BaseModel):
    code: str
    title: str
    level: str
    parent_code: str | None = None

    model_config = {"from_attributes": True}


class HierarchyResponse(BaseModel):
    code_system: str
    parent: str | None = None
    items: list[HierarchyItem]
