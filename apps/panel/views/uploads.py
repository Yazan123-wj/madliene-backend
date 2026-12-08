from django.conf import settings
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.panel.authentication import (
    PanelSessionAuthentication,
    UploadTicketAuthentication,
    issue_upload_ticket,
)
from apps.panel.media import store_upload
from apps.panel.views.base import PanelView
from config.exceptions import DomainError


class UploadTicketView(PanelView):
    """Hands the browser a short-lived pass to send a file straight to the API.

    The panel's own server has a small request limit, so photos skip it when the
    API has a public address. Without one the panel uploads through its server.
    """

    def post(self, request):
        origin = settings.PUBLIC_API_ORIGIN.rstrip("/")
        return Response(
            {
                "url": f"{origin}/api/v1/admin/uploads/" if origin else None,
                "token": issue_upload_ticket(request.user),
            }
        )


class UploadView(PanelView):
    authentication_classes = [UploadTicketAuthentication, PanelSessionAuthentication]
    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            raise DomainError("Choose a photo to upload.", field="file", code="required")
        return Response({"url": store_upload(upload)}, status=status.HTTP_201_CREATED)
