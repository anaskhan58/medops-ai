"""Domain exceptions. Services raise these; one handler in main.py maps them to HTTP."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class PermissionDeniedError(DomainError):
    """Authenticated, but this role may not perform the action."""

    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class BusinessRuleError(DomainError):
    status_code = 422


class ServiceUnavailableError(DomainError):
    """A dependency (e.g. the LLM server) is down or timed out."""

    status_code = 503
