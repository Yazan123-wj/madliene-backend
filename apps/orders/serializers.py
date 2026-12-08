from rest_framework import serializers

from apps.orders.models import Order, OrderItem


class ShippingAddressSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200)
    line1 = serializers.CharField(max_length=255)
    line2 = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=120)
    region = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    postal_code = serializers.CharField(max_length=32)
    country = serializers.CharField(min_length=2, max_length=2)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")


class CheckoutSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    shipping_method_id = serializers.IntegerField()
    promotion_code = serializers.CharField(required=False, allow_blank=True, default="")
    shipping_address = ShippingAddressSerializer()

    def validate(self, attrs):
        request = self.context.get("request")
        if not attrs.get("email") and (request is None or not request.user.is_authenticated):
            raise serializers.ValidationError({"email": "An email address is required."})
        return attrs


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_name",
            "variant_name",
            "sku",
            "unit_price",
            "quantity",
            "line_total",
        ]

    def get_line_total(self, obj):
        from config.utils import money

        return f"{money(obj.unit_price * obj.quantity):.2f}"


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "email",
            "status",
            "currency",
            "subtotal",
            "discount_total",
            "shipping_total",
            "total",
            "shipping_method_name",
            "shipping_address",
            "promotion_code",
            "items",
            "created_at",
        ]
