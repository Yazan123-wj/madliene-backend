from rest_framework import viewsets
from rest_framework.permissions import IsAdminUser

from apps.inventory.models import InventoryItem
from apps.inventory.serializers import InventorySerializer


class InventoryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdminUser]
    serializer_class = InventorySerializer
    queryset = InventoryItem.objects.select_related("variant__product")
