from django.contrib import admin

from apps.inquiries.models import Inquiry


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ["full_name", "kind", "email", "status", "created_at"]
    list_filter = ["kind", "status"]
    search_fields = ["full_name", "email", "company", "message"]
    readonly_fields = ["created_at", "updated_at"]
