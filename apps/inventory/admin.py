from django.contrib import admin

from apps.inventory.models import InventoryItem


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ["variant", "quantity", "reserved", "updated_at"]
    search_fields = ["variant__sku", "variant__product__name"]
    autocomplete_fields = ["variant"]
