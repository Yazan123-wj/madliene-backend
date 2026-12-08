from django.contrib import admin

from apps.shipping.models import Shipment, ShippingMethod


@admin.register(ShippingMethod)
class ShippingMethodAdmin(admin.ModelAdmin):
    list_display = ["name", "price", "estimated_days_min", "estimated_days_max", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name"]


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ["order", "method", "status", "tracking_number", "shipped_at"]
    list_filter = ["status"]
    search_fields = ["order__number", "tracking_number"]
    autocomplete_fields = ["order", "method"]
