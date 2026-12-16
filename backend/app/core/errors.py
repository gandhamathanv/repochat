"""Typed errors with stable codes and client-safe messages.
Non-2xx HTTP responses always use the body ``{"error": {"code": ..., "message": ...}}``."""


class AppError(Exception):
    code = "internal_error"
    status_code = 500
    safe_message = "Something went wrong."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.safe_message)
        self.message = message or self.safe_message


class NotFoundError(AppError):
    code = "not_found"
    status_code = 404
    safe_message = "Not found."


class FileNotFoundInRepoError(NotFoundError):
    code = "file_not_found"
    safe_message = "File not found."


class RepoNotReadyError(AppError):
    code = "repo_not_ready"
    status_code = 409
    safe_message = "This repository is still being indexed."


class InvalidInputError(AppError):
    code = "invalid_input"
    status_code = 422
    safe_message = "The request is invalid."


class IngestError(AppError):
    """Raised inside ingest jobs; the message is stored on the repo row and shown to the user."""

    code = "ingest_failed"
    status_code = 422
    safe_message = "The repository could not be ingested."


class LLMError(AppError):
    """Provider failure mapped to a stable code and a message that is safe to show clients."""

    code = "llm_error"
    status_code = 502
    safe_message = "The language model request failed."


class LLMTimeoutError(LLMError):
    code = "llm_timeout"
    safe_message = "The language model took too long to respond."


class LLMRateLimitError(LLMError):
    """429 / quota. ``retry_after`` (seconds) comes from the provider when it sends one;
    ``daily`` marks a per-day quota so the router can cool the model down until the daily reset."""

    code = "llm_rate_limited"
    status_code = 429
    safe_message = "The language model is busy. Please try again shortly."

    def __init__(
        self, message: str | None = None, *, retry_after: float | None = None, daily: bool = False
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.daily = daily


class LLMUnavailableError(LLMError):
    code = "llm_unavailable"
    status_code = 503
    safe_message = "The language model is currently unavailable."


class LLMBadRequestError(LLMError):
    code = "llm_bad_request"
    status_code = 400
    safe_message = "The request could not be processed by the language model."
