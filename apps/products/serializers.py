from rest_framework import serializers

from apps.inventory.services import available_quantity
from apps.products.models import Product, ProductImage, ProductVariant


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "position"]


class ProductVariantSerializer(serializers.ModelSerializer):
    price = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = ["id", "sku", "name", "price", "is_active", "available_quantity"]

    def get_price(self, obj):
        return f"{obj.effective_price:.2f}"

    def get_available_quantity(self, obj):
        return available_quantity(obj)


class ProductListSerializer(serializers.ModelSerializer):
    category = serializers.SlugRelatedField(read_only=True, slug_field="slug")
    primary_image = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "price",
            "compare_at_price",
            "category",
            "primary_image",
        ]

    def get_primary_image(self, obj):
        image = next(iter(obj.images.all()), None)
        if image is None:
            return None
        return ProductImageSerializer(image, context=self.context).data


class ProductDetailSerializer(ProductListSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    variants = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = [
            *ProductListSerializer.Meta.fields,
            "description",
            "images",
            "variants",
        ]

    def get_variants(self, obj):
        variants = [variant for variant in obj.variants.all() if variant.is_active]
        return ProductVariantSerializer(variants, many=True, context=self.context).data
