"""Business errors. The API layer will translate these into HTTP status codes."""


class ServiceError(Exception):
    """Base class for expected business errors."""


class NotFoundError(ServiceError):
    pass


class ConflictError(ServiceError):
    pass


class PermissionDeniedError(ServiceError):
    pass


class WrongPasswordError(ServiceError):
    pass


class InvalidLinkError(ServiceError):
    pass


class EmailError(ServiceError):
    pass
