from rest_framework import serializers

from apps.cart.models import Cart, CartItem
from apps.cart.services import cart_subtotal
from apps.products.serializers import ProductImageSerializer


class CartItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True)
    sku = serializers.CharField(source="variant.sku", read_only=True)
    unit_price = serializers.SerializerMethodField()
    line_total = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = [
            "id",
            "variant",
            "product_name",
            "product_slug",
            "variant_name",
            "sku",
            "unit_price",
            "quantity",
            "line_total",
            "image",
        ]

    def get_unit_price(self, obj):
        return f"{obj.variant.effective_price:.2f}"

    def get_line_total(self, obj):
        from config.utils import money

        return f"{money(obj.variant.effective_price * obj.quantity):.2f}"

    def get_image(self, obj):
        image = next(iter(obj.variant.product.images.all()), None)
        if image is None:
            return None
        return ProductImageSerializer(image, context=self.context).data


class AddCartItemSerializer(serializers.Serializer):
    variant_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, default=1)


class UpdateCartItemSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = ["id", "token", "items", "subtotal", "updated_at"]

    def get_subtotal(self, obj):
        return f"{cart_subtotal(obj):.2f}"
