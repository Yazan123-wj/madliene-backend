from django.shortcuts import get_object_or_404
from rest_framework.response import Response

from apps.orders.models import Order
from apps.orders.services import change_order_status, next_statuses
from apps.panel.serializers import (
    OrderWriteSerializer,
    order_detail_payload,
    order_summary_payload,
)
from apps.panel.views.base import PanelView

# The list is searched in the browser, so it is capped to the most recent orders.
ORDER_LIST_LIMIT = 500


def _orders():
    return Order.objects.prefetch_related("items", "payments", "shipments")


class OrderListView(PanelView):
    def get(self, request):
        orders = _orders().order_by("-created_at")[:ORDER_LIST_LIMIT]
        return Response(
            {
                "orders": [order_summary_payload(order) for order in orders],
                "total": Order.objects.count(),
            }
        )


class OrderDetailView(PanelView):
    def _payload(self, order_id):
        order = get_object_or_404(_orders(), pk=order_id)
        return {"order": order_detail_payload(order, next_statuses(order))}

    def get(self, request, order_id):
        return Response(self._payload(order_id))

    def patch(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        serializer = OrderWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        change_order_status(
            order,
            data.get("status", order.status),
            tracking_number=data.get("tracking_number"),
        )
        return Response(self._payload(order_id))
