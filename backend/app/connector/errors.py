"""
Custom exception hierarchy for the Botpress connector.

Maps HTTP status codes to typed exceptions with sanitized error messages
that never expose secrets like encryption keys or internal stack traces.
"""


class BotpressConnectorError(Exception):
    """Base exception for all Botpress connector errors."""

    def __init__(self, message: str = "An error occurred with the Botpress connector"):
        self._message = message
        super().__init__(message)

    @property
    def safe_message(self) -> str:
        """Return a user-friendly error string without secrets."""
        return self._message


class BotpressConnectionError(BotpressConnectorError):
    """Network or DNS failure — cannot reach Botpress."""

    def __init__(self, message: str = "Cannot reach Botpress. Check your network connection."):
        super().__init__(message)


class BotpressAuthError(BotpressConnectorError):
    """401 / 403 — authentication or authorization failure."""

    def __init__(self, message: str = "Authentication failed. Check your encryption key and user ID."):
        super().__init__(message)


class BotpressNotFoundError(BotpressConnectorError):
    """404 — bad webhook ID or resource not found."""

    def __init__(self, message: str = "Bot not found. Verify your Webhook ID is correct."):
        super().__init__(message)


class BotpressRateLimitError(BotpressConnectorError):
    """429 — rate limited by Botpress."""

    def __init__(self, message: str = "Rate limited by Botpress. Please wait before retrying."):
        super().__init__(message)


class BotpressServerError(BotpressConnectorError):
    """5xx — Botpress service error."""

    def __init__(self, message: str = "Botpress service error. Try again later."):
        super().__init__(message)


class BotpressTimeoutError(BotpressConnectorError):
    """Bot did not respond within the timeout period."""

    def __init__(self, message: str = "Bot did not respond within the timeout period."):
        super().__init__(message)


def map_http_status_to_error(status_code: int, detail: str = "") -> BotpressConnectorError:
    """
    Map an HTTP status code to the appropriate BotpressConnectorError subclass.

    Args:
        status_code: The HTTP response status code.
        detail: Optional detail string (sanitized — do NOT pass secrets).

    Returns:
        An instance of the appropriate exception type.
    """
    if status_code in (401, 403):
        return BotpressAuthError()
    elif status_code == 404:
        return BotpressNotFoundError()
    elif status_code == 429:
        return BotpressRateLimitError()
    elif 500 <= status_code < 600:
        return BotpressServerError()
    else:
        safe_detail = f"Unexpected HTTP {status_code}"
        if detail and len(detail) < 200:
            safe_detail += f": {detail}"
        return BotpressConnectorError(safe_detail)
