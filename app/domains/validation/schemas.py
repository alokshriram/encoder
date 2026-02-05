from pydantic import BaseModel


class ValidationContext(BaseModel):
    patient_age: int | None = None
    patient_sex: str | None = None  # "M" or "F"


class ValidateCodeRequest(BaseModel):
    code: str
    code_system: str = "ICD10CM"
    version: str | None = None
    context: ValidationContext = ValidationContext()


class ValidationIssue(BaseModel):
    code: str
    severity: str  # error, warning, info
    message: str


class ValidateCodeResponse(BaseModel):
    code: str
    valid: bool
    issues: list[ValidationIssue]
