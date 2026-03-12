"""Custom exception classes for the application."""

from fastapi import HTTPException, status


class CodeBudException(Exception):
    """Base exception for all CodeBud errors."""

    def __init__(self, message: str, code: str = "INTERNAL_ERROR") -> None:
        self.message = message
        self.code = code
        super().__init__(message)


class NotFoundError(CodeBudException):
    """Raised when a requested resource is not found."""

    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} not found: {identifier}",
            code="NOT_FOUND",
        )


class AuthenticationError(CodeBudException):
    """Raised when authentication fails."""

    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message=message, code="AUTH_ERROR")


class AuthorizationError(CodeBudException):
    """Raised when the user lacks permission."""

    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__(message=message, code="FORBIDDEN")


class ProviderError(CodeBudException):
    """Raised when an AI provider call fails."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(
            message=f"Provider '{provider}' error: {message}",
            code="PROVIDER_ERROR",
        )


class IndexingError(CodeBudException):
    """Raised when repository indexing fails."""

    def __init__(self, repo: str, message: str) -> None:
        super().__init__(
            message=f"Indexing failed for '{repo}': {message}",
            code="INDEXING_ERROR",
        )


class WebhookValidationError(CodeBudException):
    """Raised when webhook signature validation fails."""

    def __init__(self) -> None:
        super().__init__(
            message="Invalid webhook signature",
            code="WEBHOOK_INVALID",
        )
