from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from apps.inquiries.models import Inquiry
from apps.orders.models import Order
from apps.panel.media import media_url
from apps.promotions.models import Promotion
from apps.shipping.models import ShippingMethod
from config.utils import money

LOW_STOCK_AT = 3


def _money(value):
    return f"{money(value):.2f}"


def user_payload(user):
    return {
        "id": user.id,
        "email": user.email,
        "name": user.get_full_name(),
        "role": "ADMIN" if user.is_staff else "CUSTOMER",
    }


# --- Categories -----------------------------------------------------------


def category_payload(category, product_counts):
    children = sorted(category.children.all(), key=lambda child: child.name.lower())
    return {
        "id": category.id,
        "name": category.name,
        "slug": category.slug,
        "description": category.description,
        "image": media_url(category.image),
        "is_active": category.is_active,
        "product_count": product_counts.get(category.id, 0),
        "children": [
            {
                "id": child.id,
                "name": child.name,
                "slug": child.slug,
                "is_active": child.is_active,
                "product_count": product_counts.get(child.id, 0),
            }
            for child in children
        ],
    }


class CategoryChildWriteSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(max_length=120, trim_whitespace=True)


class CategoryWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, trim_whitespace=True)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    image = serializers.CharField(required=False, allow_blank=True, max_length=500)
    is_active = serializers.BooleanField(required=False)
    children = CategoryChildWriteSerializer(many=True, required=False)

    def validate_children(self, value):
        names = [child["name"].lower() for child in value]
        if len(names) != len(set(names)):
            raise serializers.ValidationError("Two types have the same name.")
        return value


# --- Products -------------------------------------------------------------


def variant_payload(variant):
    inventory = getattr(variant, "inventory", None)
    quantity = inventory.quantity if inventory else 0
    reserved = inventory.reserved if inventory else 0
    return {
        "id": variant.id,
        "sku": variant.sku,
        "name": variant.name,
        "price": None if variant.price is None else _money(variant.price),
        "effective_price": _money(variant.effective_price),
        "is_active": variant.is_active,
        "quantity": quantity,
        "reserved": reserved,
        "available": max(quantity - reserved, 0),
    }


def product_payload(product):
    category = product.category
    parent = category.parent if category.parent_id else None
    images = [media_url(image.image) for image in product.images.all() if image.image]
    return {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "description": product.description,
        "price": _money(product.price),
        "compare_at_price": None
        if product.compare_at_price is None
        else _money(product.compare_at_price),
        "is_active": product.is_active,
        "category_id": parent.id if parent else category.id,
        "category_name": parent.name if parent else category.name,
        "type_id": category.id if parent else None,
        "type_name": category.name if parent else None,
        "image": images[0] if images else "",
        "images": images,
        "variants": [variant_payload(variant) for variant in product.variants.all()],
        "created_at": product.created_at,
        "updated_at": product.updated_at,
    }


class VariantWriteSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(max_length=120, trim_whitespace=True)
    sku = serializers.CharField(required=False, allow_blank=True, max_length=64, trim_whitespace=True)
    price = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0.01")
    )
    is_active = serializers.BooleanField(required=False, default=True)
    quantity = serializers.IntegerField(required=False, min_value=0, max_value=1_000_000)


class ProductWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, trim_whitespace=True)
    category_id = serializers.IntegerField()
    type_id = serializers.IntegerField(required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, max_length=8000)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    compare_at_price = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0.01")
    )
    is_active = serializers.BooleanField(required=False)
    images = serializers.ListField(
        child=serializers.CharField(max_length=500), required=False, max_length=12
    )
    variants = VariantWriteSerializer(many=True, required=False)

    def validate(self, attrs):
        compare = attrs.get("compare_at_price")
        price = attrs.get("price")
        if compare is not None and price is not None and compare <= price:
            raise serializers.ValidationError(
                {"compare_at_price": "The original price must be higher than the price."}
            )
        variants = attrs.get("variants")
        if variants is not None:
            if not variants:
                raise serializers.ValidationError({"variants": "Add at least one size."})
            names = [variant["name"].lower() for variant in variants]
            if len(names) != len(set(names)):
                raise serializers.ValidationError({"variants": "Two sizes have the same name."})
            skus = [variant["sku"].lower() for variant in variants if variant.get("sku")]
            if len(skus) != len(set(skus)):
                raise serializers.ValidationError({"variants": "Two sizes have the same SKU."})
        return attrs


# --- Inventory ------------------------------------------------------------


def inventory_payload(item):
    variant = item.variant
    product = variant.product
    image = next(iter(product.images.all()), None)
    available = max(item.quantity - item.reserved, 0)
    return {
        "id": item.id,
        "variant_id": variant.id,
        "product_id": product.id,
        "product_name": product.name,
        "variant_name": variant.name,
        "sku": variant.sku,
        "image": media_url(image.image) if image else "",
        "is_active": bool(variant.is_active and product.is_active),
        "quantity": item.quantity,
        "reserved": item.reserved,
        "available": available,
        "low": available <= LOW_STOCK_AT,
        "updated_at": item.updated_at,
    }


class InventoryWriteSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=0, max_value=1_000_000)


# --- Orders ---------------------------------------------------------------


def _latest(related):
    rows = list(related.all())
    return max(rows, key=lambda row: row.created_at) if rows else None


def order_summary_payload(order):
    address = order.shipping_address if isinstance(order.shipping_address, dict) else {}
    payment = _latest(order.payments)
    shipment = _latest(order.shipments)
    items = list(order.items.all())
    return {
        "id": order.id,
        "number": order.number,
        "email": order.email,
        "customer_name": address.get("full_name", ""),
        "status": order.status,
        "currency": order.currency,
        "total": _money(order.total),
        "item_count": sum(item.quantity for item in items),
        "payment_status": payment.status if payment else None,
        "shipment_status": shipment.status if shipment else None,
        "created_at": order.created_at,
    }


def order_detail_payload(order, next_statuses):
    payment = _latest(order.payments)
    shipment = _latest(order.shipments)
    return {
        **order_summary_payload(order),
        "user_id": order.user_id,
        "subtotal": _money(order.subtotal),
        "discount_total": _money(order.discount_total),
        "shipping_total": _money(order.shipping_total),
        "shipping_method_name": order.shipping_method_name,
        "shipping_address": order.shipping_address,
        "promotion_code": order.promotion_code,
        "tracking_number": shipment.tracking_number if shipment else "",
        "shipped_at": shipment.shipped_at if shipment else None,
        "payment_provider": payment.provider if payment else "",
        "items": [
            {
                "id": item.id,
                "product_name": item.product_name,
                "variant_name": item.variant_name,
                "sku": item.sku,
                "unit_price": _money(item.unit_price),
                "quantity": item.quantity,
                "line_total": _money(item.unit_price * item.quantity),
            }
            for item in order.items.all()
        ],
        "next_statuses": next_statuses,
        "updated_at": order.updated_at,
    }


class OrderWriteSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.Status.choices, required=False)
    tracking_number = serializers.CharField(
        required=False, allow_blank=True, max_length=120, trim_whitespace=True
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Nothing to update.")
        return attrs


# --- Promotions -----------------------------------------------------------


def promotion_state(promotion, now=None):
    now = now or timezone.now()
    if not promotion.is_active:
        return "off"
    if promotion.ends_at and promotion.ends_at < now:
        return "expired"
    if promotion.usage_limit is not None and promotion.times_used >= promotion.usage_limit:
        return "used_up"
    if promotion.starts_at and promotion.starts_at > now:
        return "scheduled"
    return "live"


class PromotionSerializer(serializers.ModelSerializer):
    state = serializers.SerializerMethodField()

    class Meta:
        model = Promotion
        fields = [
            "id",
            "name",
            "code",
            "description",
            "discount_type",
            "discount_value",
            "minimum_subtotal",
            "starts_at",
            "ends_at",
            "is_active",
            "usage_limit",
            "times_used",
            "state",
            "created_at",
        ]
        read_only_fields = ["id", "times_used", "state", "created_at"]
        extra_kwargs = {
            "name": {"trim_whitespace": True},
            "discount_value": {"min_value": Decimal("0.01")},
            "minimum_subtotal": {"min_value": Decimal("0")},
        }

    def get_state(self, obj):
        return promotion_state(obj)

    def validate_code(self, value):
        code = "".join(value.split()).upper()
        if not code:
            raise serializers.ValidationError("Add a code.")
        clash = Promotion.objects.filter(code__iexact=code)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("Another discount already uses this code.")
        return code

    def validate(self, attrs):
        def current(field):
            if field in attrs:
                return attrs[field]
            return getattr(self.instance, field, None)

        discount_type = current("discount_type")
        value = current("discount_value")
        if discount_type == Promotion.DiscountType.PERCENT and value is not None and value > 100:
            raise serializers.ValidationError(
                {"discount_value": "A percent discount cannot be more than 100."}
            )
        starts_at = current("starts_at")
        ends_at = current("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            raise serializers.ValidationError({"ends_at": "The end must be after the start."})
        return attrs


# --- Delivery -------------------------------------------------------------


class ShippingMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShippingMethod
        fields = [
            "id",
            "name",
            "description",
            "price",
            "estimated_days_min",
            "estimated_days_max",
            "is_active",
        ]
        read_only_fields = ["id"]
        extra_kwargs = {
            "name": {"trim_whitespace": True},
            "price": {"min_value": Decimal("0")},
            "estimated_days_min": {"max_value": 365},
            "estimated_days_max": {"max_value": 365},
        }

    def validate(self, attrs):
        def current(field):
            if field in attrs:
                return attrs[field]
            return getattr(self.instance, field, None)

        low = current("estimated_days_min")
        high = current("estimated_days_max")
        if low is not None and high is not None and high < low:
            raise serializers.ValidationError(
                {"estimated_days_max": "The longest estimate must be at least the shortest."}
            )
        return attrs


# --- Banners --------------------------------------------------------------


def banner_payload(banner):
    return {
        "id": banner.id,
        "title": banner.title,
        "subtitle": banner.subtitle,
        "image": media_url(banner.image),
        "link_url": banner.link_url,
        "position": banner.position,
        "is_active": banner.is_active,
    }


class BannerWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=160, trim_whitespace=True)
    subtitle = serializers.CharField(required=False, allow_blank=True, max_length=255)
    image = serializers.CharField(required=False, allow_blank=True, max_length=500)
    link_url = serializers.CharField(required=False, allow_blank=True, max_length=255)
    is_active = serializers.BooleanField(required=False)

    def validate_link_url(self, value):
        link = value.strip()
        if link and not link.startswith(("/", "https://", "http://")):
            raise serializers.ValidationError(
                "Start the link with / for a page on the site, or with https://."
            )
        if link.startswith("//"):
            raise serializers.ValidationError("Start the link with a single /.")
        return link


class BannerOrderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=200)


# --- Customers ------------------------------------------------------------


def customer_payload(user):
    return {
        "id": user.id,
        "email": user.email,
        "name": f"{user.first_name} {user.last_name}".strip(),
        "phone": user.phone,
        "is_active": user.is_active,
        "date_joined": user.date_joined,
        "order_count": getattr(user, "order_count", 0),
        "total_spent": _money(getattr(user, "total_spent", None) or 0),
        "last_order_at": getattr(user, "last_order_at", None),
    }


def address_payload(address):
    return {
        "id": address.id,
        "full_name": address.full_name,
        "line1": address.line1,
        "line2": address.line2,
        "city": address.city,
        "region": address.region,
        "postal_code": address.postal_code,
        "country": address.country,
        "phone": address.phone,
        "is_default": address.is_default,
    }


# --- Inquiries ------------------------------------------------------------


class InquiryStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Inquiry.Status.choices)
