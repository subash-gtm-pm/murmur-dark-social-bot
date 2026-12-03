"""Errors the API maps to HTTP status codes."""


class SurveyError(Exception):
    def __init__(self, code: str, message: str, status: int) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


class InvalidToken(SurveyError):
    def __init__(self) -> None:
        super().__init__("invalid_token", "This survey link is not valid.", 403)


class AlreadyResponded(SurveyError):
    def __init__(self) -> None:
        super().__init__("already_responded", "This survey already has an answer.", 409)


class UnknownLead(SurveyError):
    def __init__(self) -> None:
        super().__init__("unknown_lead", "No lead with that id is in the CRM extract.", 404)


class InvalidAnswer(SurveyError):
    def __init__(self) -> None:
        super().__init__("invalid_answer", "The answer needs at least two characters.", 422)


class WarehouseMissing(SurveyError):
    def __init__(self) -> None:
        super().__init__(
            "warehouse_missing",
            "Attribution marts are not built yet. Run make demo.",
            409,
        )
