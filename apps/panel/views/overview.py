from django.db.models import Count, F
from rest_framework.response import Response

from apps.inquiries.models import Inquiry
from apps.inventory.models import InventoryItem
from apps.orders.models import Order
from apps.orders.services import HOLDING_STATUSES
from apps.panel.serializers import LOW_STOCK_AT, order_summary_payload
from apps.panel.views.base import PanelView
from apps.products.models import Product


def low_stock_rows():
    return (
        InventoryItem.objects.filter(variant__is_active=True, variant__product__is_active=True)
        .annotate(left=F("quantity") - F("reserved"))
        .filter(left__lte=LOW_STOCK_AT)
        .select_related("variant__product")
        .order_by("left", "variant__product__name")
    )


class OverviewView(PanelView):
    def get(self, request):
        low_stock = low_stock_rows()
        hidden = Product.objects.filter(is_active=False).order_by("-updated_at")
        recent = (
            Order.objects.prefetch_related("items", "payments", "shipments")
            .filter(status__in=HOLDING_STATUSES)
            .order_by("-created_at")[:5]
        )
        open_inquiries = Inquiry.objects.exclude(status=Inquiry.Status.CLOSED)
        by_kind = dict(open_inquiries.values_list("kind").annotate(total=Count("id")))
        return Response(
            {
                "stats": {
                    "openOrders": Order.objects.filter(status__in=HOLDING_STATUSES).count(),
                    "liveProducts": Product.objects.filter(
                        is_active=True, category__is_active=True
                    ).count(),
                    "hiddenProducts": hidden.count(),
                    "lowStock": low_stock.count(),
                    "openInquiries": sum(by_kind.values()),
                    "openEventInquiries": by_kind.get(Inquiry.Kind.EVENT, 0),
                    "openBusinessInquiries": by_kind.get(Inquiry.Kind.BUSINESS, 0),
                    "openFranchiseInquiries": by_kind.get(Inquiry.Kind.FRANCHISE, 0),
                },
                "low_stock": [
                    {
                        "id": row.id,
                        "product_id": row.variant.product_id,
                        "product_name": row.variant.product.name,
                        "variant_name": row.variant.name,
                        "available": max(row.quantity - row.reserved, 0),
                    }
                    for row in low_stock[:6]
                ],
                "hidden_products": [
                    {"id": product.id, "name": product.name} for product in hidden[:6]
                ],
                "recent_orders": [order_summary_payload(order) for order in recent],
            }
        )
