from fastapi import HTTPException, status


class AppError(HTTPException):
    """Base for typed application errors with a stable `error_code` the
    frontend can switch on, instead of parsing free-text `detail` strings."""

    def __init__(self, status_code: int, error_code: str, message: str):
        super().__init__(status_code=status_code, detail={"error_code": error_code, "message": message})


class NotFoundError(AppError):
    def __init__(self, entity: str):
        super().__init__(status.HTTP_404_NOT_FOUND, "NOT_FOUND", f"{entity} not found")


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action"):
        super().__init__(status.HTTP_403_FORBIDDEN, "FORBIDDEN", message)


class ConflictError(AppError):
    def __init__(self, message: str):
        super().__init__(status.HTTP_409_CONFLICT, "CONFLICT", message)


class ValidationAppError(AppError):
    def __init__(self, message: str):
        super().__init__(status.HTTP_422_UNPROCESSABLE_ENTITY, "VALIDATION_ERROR", message)


class PlanLimitReachedError(AppError):
    def __init__(self, message: str = "Your current plan does not allow this action"):
        super().__init__(status.HTTP_402_PAYMENT_REQUIRED, "PLAN_LIMIT_REACHED", message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Invalid or expired credentials"):
        super().__init__(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", message)
