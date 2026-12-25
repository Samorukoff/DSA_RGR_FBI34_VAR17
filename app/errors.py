class AppError(Exception):
    def __init__(self, status_code, error, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.error = error
        self.detail = detail


def require(condition, detail):
    if not condition:
        raise AppError(422, "VALIDATION_ERROR", detail)


def check_role(role, required_role):
    if role != required_role:
        raise AppError(403, "FORBIDDEN", "Роль не имеет права на это действие")


class TransitionNotAllowed(AppError):
    def __init__(self, state, event):
        super().__init__(409, "TRANSITION_NOT_ALLOWED",
                         f"Действие {event} недопустимо в состоянии {state}")
