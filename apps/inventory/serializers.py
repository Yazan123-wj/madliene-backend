from rest_framework import serializers

from apps.inventory.models import InventoryItem
from apps.inventory.services import available_quantity


class InventorySerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="variant.sku", read_only=True)
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True)
    available_quantity = serializers.SerializerMethodField()

    class Meta:
        model = InventoryItem
        fields = [
            "id",
            "sku",
            "product_name",
            "variant_name",
            "quantity",
            "reserved",
            "available_quantity",
            "updated_at",
        ]

    def get_available_quantity(self, obj):
        return available_quantity(obj.variant)
