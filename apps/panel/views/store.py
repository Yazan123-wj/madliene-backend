from django.db.models import Count, Max, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response

from apps.orders.models import Order
from apps.panel.serializers import (
    PromotionSerializer,
    ShippingMethodSerializer,
    address_payload,
    customer_payload,
    order_summary_payload,
)
from apps.panel.views.base import PanelView
from apps.promotions.models import Promotion
from apps.shipping.models import ShippingMethod
from apps.users.models import User

CUSTOMER_LIST_LIMIT = 500


class PromotionListView(PanelView):
    def get(self, request):
        promotions = Promotion.objects.all()
        return Response({"promotions": PromotionSerializer(promotions, many=True).data})

    def post(self, request):
        serializer = PromotionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        promotion = serializer.save()
        return Response(
            {"promotion": PromotionSerializer(promotion).data}, status=status.HTTP_201_CREATED
        )


class PromotionDetailView(PanelView):
    def patch(self, request, promotion_id):
        promotion = get_object_or_404(Promotion, pk=promotion_id)
        serializer = PromotionSerializer(promotion, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        promotion = serializer.save()
        return Response({"promotion": PromotionSerializer(promotion).data})

    def delete(self, request, promotion_id):
        get_object_or_404(Promotion, pk=promotion_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShippingMethodListView(PanelView):
    def get(self, request):
        methods = ShippingMethod.objects.all()
        return Response({"methods": ShippingMethodSerializer(methods, many=True).data})

    def post(self, request):
        serializer = ShippingMethodSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        method = serializer.save()
        return Response(
            {"method": ShippingMethodSerializer(method).data}, status=status.HTTP_201_CREATED
        )


class ShippingMethodDetailView(PanelView):
    def patch(self, request, method_id):
        method = get_object_or_404(ShippingMethod, pk=method_id)
        serializer = ShippingMethodSerializer(method, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        method = serializer.save()
        return Response({"method": ShippingMethodSerializer(method).data})

    def delete(self, request, method_id):
        get_object_or_404(ShippingMethod, pk=method_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _customers():
    counted = ~Q(orders__status=Order.Status.CANCELLED)
    return User.objects.filter(is_staff=False).annotate(
        order_count=Count("orders", filter=counted),
        total_spent=Sum("orders__total", filter=counted),
        last_order_at=Max("orders__created_at"),
    )


class CustomerListView(PanelView):
    def get(self, request):
        customers = _customers().order_by("-date_joined")[:CUSTOMER_LIST_LIMIT]
        return Response(
            {
                "customers": [customer_payload(user) for user in customers],
                "total": User.objects.filter(is_staff=False).count(),
            }
        )


class CustomerDetailView(PanelView):
    def get(self, request, customer_id):
        user = get_object_or_404(_customers(), pk=customer_id)
        orders = (
            Order.objects.filter(user=user)
            .prefetch_related("items", "payments", "shipments")
            .order_by("-created_at")[:20]
        )
        return Response(
            {
                "customer": {
                    **customer_payload(user),
                    "addresses": [address_payload(address) for address in user.addresses.all()],
                    "orders": [order_summary_payload(order) for order in orders],
                }
            }
        )
