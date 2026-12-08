import logging

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class DomainError(Exception):
    """A predictable business-rule failure that the API can return as JSON."""

    def __init__(self, detail, *, field=None, code="invalid", status=400):
        super().__init__(detail)
        self.detail = detail
        self.field = field
        self.code = code
        self.status = status


def _normalize(data, field=None):
    if isinstance(data, dict):
        errors = []
        for key, value in data.items():
            if key in {"non_field_errors", "detail"}:
                errors.extend(_normalize(value, field))
            else:
                nested_field = f"{field}.{key}" if field else key
                errors.extend(_normalize(value, nested_field))
        return errors

    if isinstance(data, list):
        errors = []
        for item in data:
            errors.extend(_normalize(item, field))
        return errors

    code = getattr(data, "code", "error")
    return [{"field": field, "code": str(code), "detail": str(data)}]


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        return Response(
            {
                "success": False,
                "errors": [
                    {"field": exc.field, "code": exc.code, "detail": exc.detail}
                ],
            },
            status=exc.status,
        )

    response = exception_handler(exc, context)
    if response is None:
        if settings.DEBUG:
            return None
        logger.exception("Unhandled API error")
        return Response(
            {
                "success": False,
                "errors": [
                    {
                        "field": None,
                        "code": "server_error",
                        "detail": "An unexpected error occurred.",
                    }
                ],
            },
            status=500,
        )

    response.data = {"success": False, "errors": _normalize(response.data)}
    return response
