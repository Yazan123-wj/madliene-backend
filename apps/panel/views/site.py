from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response

from apps.panel.media import stored_name
from apps.panel.serializers import BannerOrderSerializer, BannerWriteSerializer, banner_payload
from apps.panel.views.base import PanelView
from apps.promotions.models import Banner
from config.exceptions import DomainError


def _apply(banner, data):
    for field in ("title", "subtitle", "link_url", "is_active"):
        if field in data:
            setattr(banner, field, data[field])
    if "image" in data:
        banner.image = stored_name(data["image"])
    banner.save()
    return banner


def _banners():
    return {"banners": [banner_payload(banner) for banner in Banner.objects.all()]}


class BannerListView(PanelView):
    def get(self, request):
        return Response(_banners())

    def post(self, request):
        serializer = BannerWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        last = Banner.objects.aggregate(last=Max("position"))["last"]
        banner = Banner(position=0 if last is None else last + 1)
        _apply(banner, serializer.validated_data)
        return Response({"banner": banner_payload(banner)}, status=status.HTTP_201_CREATED)


class BannerDetailView(PanelView):
    def patch(self, request, banner_id):
        banner = get_object_or_404(Banner, pk=banner_id)
        serializer = BannerWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        _apply(banner, serializer.validated_data)
        return Response({"banner": banner_payload(banner)})

    def delete(self, request, banner_id):
        get_object_or_404(Banner, pk=banner_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BannerOrderView(PanelView):
    """Saves the order the banners appear in."""

    @transaction.atomic
    def post(self, request):
        serializer = BannerOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data["ids"]
        banners = {banner.id: banner for banner in Banner.objects.select_for_update()}
        if len(set(ids)) != len(ids) or set(ids) != set(banners):
            raise DomainError(
                "The banner list has changed. Reload the page and try again.",
                field="ids",
                code="stale",
                status=409,
            )
        for position, banner_id in enumerate(ids):
            banner = banners[banner_id]
            if banner.position != position:
                banner.position = position
                banner.save(update_fields=["position", "updated_at"])
        return Response(_banners())
