class ServiceError(Exception):
    """A business rule was violated. The message is safe to show to the user."""


class ValidationError(ServiceError):
    pass


class NotAllowed(ServiceError):
    pass
