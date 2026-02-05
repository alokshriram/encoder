"""Validation engine for medical codes."""

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.codes.repository import CodeRepository
from app.domains.validation.schemas import (
    ValidateCodeRequest,
    ValidateCodeResponse,
    ValidationContext,
    ValidationIssue,
)


class ValidationEngine:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = CodeRepository(session)

    async def validate_code(
        self, request: ValidateCodeRequest
    ) -> ValidateCodeResponse:
        """Validate a single code against demographic context."""
        issues: list[ValidationIssue] = []

        # Look up the code
        medical_code, code_set = await self.repo.get_medical_code_by_system(
            request.code_system, request.code, request.version
        )

        if not code_set:
            raise HTTPException(
                status_code=404,
                detail=f"Code system '{request.code_system}' or version not found",
            )

        if not medical_code:
            issues.append(
                ValidationIssue(
                    code="CODE_NOT_FOUND",
                    severity="error",
                    message=f"Code '{request.code}' not found in {request.code_system}",
                )
            )
            return ValidateCodeResponse(
                code=request.code,
                valid=False,
                issues=issues,
            )

        # Check billable
        if not medical_code.is_billable:
            issues.append(
                ValidationIssue(
                    code="NOT_BILLABLE",
                    severity="error",
                    message=f"Code '{request.code}' is a category code and not billable. Use a more specific code.",
                )
            )

        ctx = request.context

        # Check age range
        if ctx.patient_age is not None:
            if (
                medical_code.age_min is not None
                and ctx.patient_age < medical_code.age_min
            ):
                issues.append(
                    ValidationIssue(
                        code="AGE_BELOW_MIN",
                        severity="error",
                        message=f"Patient age {ctx.patient_age} is below minimum age {medical_code.age_min} for code {request.code}",
                    )
                )
            if (
                medical_code.age_max is not None
                and ctx.patient_age > medical_code.age_max
            ):
                issues.append(
                    ValidationIssue(
                        code="AGE_ABOVE_MAX",
                        severity="error",
                        message=f"Patient age {ctx.patient_age} is above maximum age {medical_code.age_max} for code {request.code}",
                    )
                )

        # Check sex restriction
        if (
            ctx.patient_sex is not None
            and medical_code.sex_restriction is not None
        ):
            if ctx.patient_sex.upper() != medical_code.sex_restriction.upper():
                issues.append(
                    ValidationIssue(
                        code="SEX_MISMATCH",
                        severity="error",
                        message=f"Code {request.code} is restricted to sex '{medical_code.sex_restriction}' but patient sex is '{ctx.patient_sex}'",
                    )
                )

        has_errors = any(i.severity == "error" for i in issues)
        return ValidateCodeResponse(
            code=request.code,
            valid=not has_errors,
            issues=issues,
        )
