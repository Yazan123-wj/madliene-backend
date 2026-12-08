from rest_framework import serializers

from apps.shipping.models import ShippingMethod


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
        ]
