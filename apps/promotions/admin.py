from django.contrib import admin

from apps.promotions.models import Banner, Promotion


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "discount_type", "discount_value", "is_active", "times_used"]
    list_filter = ["is_active", "discount_type"]
    search_fields = ["code", "name"]
    readonly_fields = ["times_used", "created_at", "updated_at"]


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ["title", "position", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["title"]
