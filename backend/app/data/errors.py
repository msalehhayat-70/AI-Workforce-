class DataError(Exception):
    """File analysis ke qabil nahi. `user_message` user ko seedha dikhaya ja sakta hai (is mein file ka content nahi hota)."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message
