class SearchError(Exception):
    """Search nakam. `user_message` user ko dikhaya ja sakta hai (key ya URL jaisi cheezein is mein nahi hoti)."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


class SearchRetryable(SearchError):
    """Waqti masla (429, 5xx, timeout): thori der baad dobara koshish theek hai."""

    def __init__(self, user_message: str, retry_after: float | None = None) -> None:
        super().__init__(user_message)
        self.retry_after = retry_after


class SearchNotConfigured(SearchError):
    """Settings ghalat/adhoori: worker shuru hi nahi hona chahiye."""
