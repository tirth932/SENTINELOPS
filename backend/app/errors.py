"""Application errors mapped to a consistent API envelope."""


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class NotFoundError(AppError):
    def __init__(self, message: str = "Not found") -> None:
        super().__init__("not_found", message, 404)


class AuthError(AppError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__("unauthorized", message, 401)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Forbidden") -> None:
        super().__init__("forbidden", message, 403)


class RateLimitError(AppError):
    def __init__(self, message: str = "Too many requests", retry_after: int = 60) -> None:
        super().__init__("rate_limited", message, 429)
        self.retry_after = retry_after


class ConflictError(AppError):
    def __init__(self, message: str = "Conflict", retry_after: int | None = None) -> None:
        super().__init__("conflict", message, 409)
        self.retry_after = retry_after


class UnavailableError(AppError):
    def __init__(self, message: str = "Service unavailable") -> None:
        super().__init__("unavailable", message, 503)
