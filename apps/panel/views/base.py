from rest_framework.views import APIView

from apps.panel.authentication import IsPanelStaff, PanelSessionAuthentication


class PanelView(APIView):
    """Every panel endpoint needs a signed-in staff member."""

    authentication_classes = [PanelSessionAuthentication]
    permission_classes = [IsPanelStaff]
