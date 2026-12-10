"""LLM ki ghaltiyan. `user_message` user ko dikhaya ja sakta hai (is mein koi internal tafseel ya key nahi hoti)."""
from decimal import Decimal


class LLMError(Exception):
    user_message = "The AI service had a problem. Try again later."


class RetryableLLMError(LLMError):
    """Waqti masla (rate limit, server error, timeout): dobara koshish theek hai."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class LLMAuthError(LLMError):
    user_message = "The AI provider rejected the credentials. Check the API key in the server settings."


class LLMRequestError(LLMError):
    """Provider ne request hi qubool nahi ki (400/404...): dobara bhejne se kuch nahi badlega."""

    user_message = "The AI provider could not process the request."


class LLMResponseError(LLMError):
    user_message = "The AI provider returned an unusable answer."


class ProviderNotConfigured(LLMError):
    user_message = "The AI provider is not configured on the server."


class BudgetExceeded(LLMError):
    def __init__(self, spent: Decimal, budget: Decimal) -> None:
        super().__init__(f"budget exceeded: spent {spent} of {budget} USD")
        self.spent, self.budget = spent, budget
        self.user_message = "The task reached its budget limit, so it was stopped."
