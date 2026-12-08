from rest_framework import viewsets
from rest_framework.permissions import AllowAny

from apps.categories.serializers import CategoryDetailSerializer, CategorySerializer
from apps.categories.services import active_categories


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    lookup_field = "slug"
    pagination_class = None

    def get_queryset(self):
        return active_categories()

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CategoryDetailSerializer
        return CategorySerializer
