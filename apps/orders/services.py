import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.inventory.models import InventoryItem
from apps.orders.models import Order, OrderItem
from apps.payments.models import Payment
from apps.promotions.models import Promotion
from apps.promotions.services import quote_discount
from apps.shipping.models import Shipment, ShippingMethod
from config.exceptions import DomainError
from config.utils import money


# What an order may move to next. Shipped stock has left the kitchen, so a
# shipped order can only be completed, and cancelled or delivered orders are final.
NEXT_STATUSES = {
    Order.Status.PENDING: [Order.Status.PAID, Order.Status.PROCESSING, Order.Status.CANCELLED],
    Order.Status.PAID: [Order.Status.PROCESSING, Order.Status.SHIPPED, Order.Status.CANCELLED],
    Order.Status.PROCESSING: [Order.Status.PAID, Order.Status.SHIPPED, Order.Status.CANCELLED],
    Order.Status.SHIPPED: [Order.Status.DELIVERED],
    Order.Status.DELIVERED: [],
    Order.Status.CANCELLED: [],
}

# While an order is in one of these, its stock is held but still on the shelf.
HOLDING_STATUSES = {Order.Status.PENDING, Order.Status.PAID, Order.Status.PROCESSING}


def next_statuses(order):
    return list(NEXT_STATUSES.get(order.status, []))


@transaction.atomic
def change_order_status(order, new_status, *, tracking_number=None):
    """Moves an order along and keeps stock, shipment and payment in step with it."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if new_status == order.status:
        if tracking_number is not None:
            _update_shipment(order, tracking_number=tracking_number)
        return order
    if new_status not in NEXT_STATUSES.get(order.status, []):
        raise DomainError(
            f"A {order.get_status_display().lower()} order cannot be marked "
            f"{Order.Status(new_status).label.lower()}.",
            field="status",
            code="invalid_transition",
            status=409,
        )

    leaving_hold = order.status in HOLDING_STATUSES and new_status not in HOLDING_STATUSES
    if leaving_hold:
        items = [item for item in order.items.all() if item.variant_id]
        stock = {
            row.variant_id: row
            for row in InventoryItem.objects.select_for_update().filter(
                variant_id__in=[item.variant_id for item in items]
            )
        }
        for item in items:
            row = stock.get(item.variant_id)
            if row is None:
                continue
            row.reserved = max(row.reserved - item.quantity, 0)
            if new_status == Order.Status.SHIPPED:
                row.quantity = max(row.quantity - item.quantity, 0)
            row.save(update_fields=["quantity", "reserved", "updated_at"])

    if new_status == Order.Status.PAID:
        order.payments.filter(status=Payment.Status.PENDING).update(
            status=Payment.Status.CAPTURED, updated_at=timezone.now()
        )
    if new_status == Order.Status.SHIPPED:
        _update_shipment(
            order,
            status=Shipment.Status.SHIPPED,
            shipped_at=timezone.now(),
            tracking_number=tracking_number,
        )
    elif new_status == Order.Status.DELIVERED:
        _update_shipment(order, status=Shipment.Status.DELIVERED, tracking_number=tracking_number)

    order.status = new_status
    order.save(update_fields=["status", "updated_at"])
    return order


def _update_shipment(order, *, status=None, shipped_at=None, tracking_number=None):
    shipment = order.shipments.order_by("-created_at").first()
    if shipment is None:
        return
    fields = ["updated_at"]
    if status is not None:
        shipment.status = status
        fields.append("status")
    if shipped_at is not None:
        shipment.shipped_at = shipped_at
        fields.append("shipped_at")
    if tracking_number is not None:
        shipment.tracking_number = tracking_number.strip()
        fields.append("tracking_number")
    shipment.save(update_fields=fields)


def generate_order_number():
    for _ in range(5):
        number = f"M{timezone.now():%y%m%d}-{secrets.token_hex(3).upper()}"
        if not Order.objects.filter(number=number).exists():
            return number
    raise DomainError(
        "Could not allocate an order number.",
        code="server_error",
        status=500,
    )


@transaction.atomic
def create_order_from_cart(*, cart, email, shipping_method_id, address, promotion_code="", user=None):
    account = user if getattr(user, "is_authenticated", False) else None
    resolved_email = (email or (account.email if account else "")).strip().lower()
    if not resolved_email:
        raise DomainError("An email address is required.", field="email")

    items = list(cart.items.select_related("variant__product"))
    if not items:
        raise DomainError("Your cart is empty.", code="empty_cart")

    method = ShippingMethod.objects.filter(pk=shipping_method_id, is_active=True).first()
    if method is None:
        raise DomainError(
            "Choose a valid shipping method.",
            field="shipping_method_id",
            code="invalid",
        )

    inventory_rows = {
        row.variant_id: row
        for row in InventoryItem.objects.select_for_update().filter(
            variant_id__in=[item.variant_id for item in items]
        )
    }

    subtotal = money(0)
    lines = []
    for item in items:
        variant = item.variant
        if not variant.is_active or not variant.product.is_active:
            raise DomainError(
                f"{variant.product.name} is no longer available.",
                code="unavailable",
            )
        stock = inventory_rows.get(variant.id)
        available = 0 if stock is None else max(stock.quantity - stock.reserved, 0)
        if item.quantity > available:
            raise DomainError(
                f"Only {available} of {variant.product.name} ({variant.name}) are available.",
                field="quantity",
                code="insufficient_stock",
            )
        unit_price = money(variant.effective_price)
        subtotal += money(unit_price * item.quantity)
        lines.append((item, variant, unit_price, stock))

    code = promotion_code.strip()
    promotion = None
    discount = money(0)
    if code:
        promotion = Promotion.objects.select_for_update().filter(code__iexact=code).first()
        discount = quote_discount(promotion, subtotal)

    shipping_total = money(method.price)
    total = money(max(subtotal - discount, 0) + shipping_total)

    order = Order.objects.create(
        user=account,
        number=generate_order_number(),
        email=resolved_email,
        currency=settings.DEFAULT_CURRENCY,
        subtotal=subtotal,
        discount_total=discount,
        shipping_total=shipping_total,
        total=total,
        shipping_method_name=method.name,
        shipping_address=address,
        promotion_code=promotion.code if promotion else "",
    )

    for item, variant, unit_price, stock in lines:
        OrderItem.objects.create(
            order=order,
            variant=variant,
            product_name=variant.product.name,
            variant_name=variant.name,
            sku=variant.sku,
            unit_price=unit_price,
            quantity=item.quantity,
        )
        stock.reserved += item.quantity
        stock.save(update_fields=["reserved", "updated_at"])

    if promotion is not None:
        promotion.times_used += 1
        promotion.save(update_fields=["times_used", "updated_at"])

    Payment.objects.create(
        order=order,
        provider=settings.PAYMENT_GATEWAY_PROVIDER,
        amount=total,
        currency=order.currency,
        status=Payment.Status.PENDING,
    )
    Shipment.objects.create(
        order=order,
        method=method,
        status=Shipment.Status.PENDING,
    )
    cart.items.all().delete()
    return order
