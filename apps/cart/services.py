import uuid
from django.db import transaction

from apps.cart.models import Cart, CartItem
from apps.inventory.services import available_quantity
from apps.products.models import ProductVariant
from config.exceptions import DomainError
from config.utils import money


def _cart_queryset():
    return Cart.objects.prefetch_related(
        "items__variant__product__images",
        "items__variant__inventory",
        "items__variant__product",
    )


def load_cart(cart_id):
    return _cart_queryset().get(pk=cart_id)


def get_cart(request, *, create=False):
    user = request.user if request.user.is_authenticated else None
    if user is not None:
        cart, _created = Cart.objects.get_or_create(user=user)
        return load_cart(cart.pk)

    raw_token = request.headers.get("X-Cart-Token", "").strip()
    if raw_token:
        try:
            token = uuid.UUID(raw_token)
        except ValueError:
            token = None
        if token is not None:
            cart = Cart.objects.filter(token=token, user__isnull=True).first()
            if cart is not None:
                return load_cart(cart.pk)

    if create:
        cart = Cart.objects.create()
        return load_cart(cart.pk)
    return None


def attach_guest_cart(user, raw_token):
    if not raw_token:
        return None
    try:
        token = uuid.UUID(str(raw_token).strip())
    except ValueError:
        return None

    guest = Cart.objects.filter(token=token, user__isnull=True).first()
    if guest is None:
        return None

    with transaction.atomic():
        user_cart, _created = Cart.objects.get_or_create(user=user)
        for item in guest.items.select_related("variant"):
            existing = user_cart.items.filter(variant=item.variant).first()
            if existing:
                existing.quantity += item.quantity
                existing.save(update_fields=["quantity", "updated_at"])
            else:
                item.cart = user_cart
                item.save(update_fields=["cart", "updated_at"])
        guest.delete()
    return user_cart


def _active_variant(variant_id):
    variant = (
        ProductVariant.objects.select_related("product", "inventory")
        .filter(pk=variant_id, is_active=True, product__is_active=True)
        .first()
    )
    if variant is None:
        raise DomainError(
            "That product option is not available.",
            field="variant_id",
            code="not_found",
            status=404,
        )
    return variant


def add_item(cart, variant_id, quantity):
    variant = _active_variant(variant_id)
    with transaction.atomic():
        item = CartItem.objects.select_for_update().filter(cart=cart, variant=variant).first()
        new_quantity = quantity if item is None else item.quantity + quantity
        if new_quantity > available_quantity(variant):
            raise DomainError(
                "Not enough stock is available.",
                field="quantity",
                code="insufficient_stock",
            )
        if item is None:
            CartItem.objects.create(cart=cart, variant=variant, quantity=new_quantity)
        else:
            item.quantity = new_quantity
            item.save(update_fields=["quantity", "updated_at"])
        cart.save(update_fields=["updated_at"])
    return load_cart(cart.pk)


def update_item(cart, item_id, quantity):
    item = CartItem.objects.select_related("variant").filter(cart=cart, pk=item_id).first()
    if item is None:
        raise DomainError("That cart item was not found.", field="item_id", code="not_found", status=404)
    variant = _active_variant(item.variant_id)
    if quantity > available_quantity(variant):
        raise DomainError(
            "Not enough stock is available.",
            field="quantity",
            code="insufficient_stock",
        )
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    cart.save(update_fields=["updated_at"])
    return load_cart(cart.pk)


def remove_item(cart, item_id):
    deleted, _ = CartItem.objects.filter(cart=cart, pk=item_id).delete()
    if not deleted:
        raise DomainError("That cart item was not found.", field="item_id", code="not_found", status=404)
    cart.save(update_fields=["updated_at"])
    return load_cart(cart.pk)


def cart_subtotal(cart):
    total = money(0)
    for item in cart.items.all():
        total += money(item.variant.effective_price * item.quantity)
    return total
