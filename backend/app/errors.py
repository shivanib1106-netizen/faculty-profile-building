"""Consistent JSON error type used by every route and service."""


class ApiError(Exception):
    def __init__(self, message, status_code=400, details=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details

    def to_dict(self):
        payload = {"success": False, "message": self.message}
        if self.details:
            payload["details"] = self.details
        return payload


class ValidationError(ApiError):
    def __init__(self, message, details=None):
        super().__init__(message, 422, details)


class NotFoundError(ApiError):
    def __init__(self, message="Resource not found."):
        super().__init__(message, 404)


class ConflictError(ApiError):
    def __init__(self, message="The request conflicts with the current state."):
        super().__init__(message, 409)


class ForbiddenError(ApiError):
    def __init__(self, message="You are not authorized to perform this action."):
        super().__init__(message, 403)
