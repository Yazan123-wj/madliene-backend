from django.db import connection
from django.db.utils import OperationalError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    database = "ok"
    try:
        connection.ensure_connection()
    except OperationalError:
        database = "unavailable"

    status_code = 200 if database == "ok" else 503
    return Response(
        {
            "status": "ok" if database == "ok" else "degraded",
            "database": database,
            "api": "v1",
        },
        status=status_code,
    )
