from django.core.exceptions import ValidationError
from django.db import models


class ShippingMethod(models.Model):
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_days_min = models.PositiveIntegerField(default=1)
    estimated_days_max = models.PositiveIntegerField(default=5)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["price", "name"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.price < 0:
            raise ValidationError({"price": "Shipping price cannot be negative."})
        if self.estimated_days_max < self.estimated_days_min:
            raise ValidationError(
                {"estimated_days_max": "The maximum delivery estimate must be at least the minimum."}
            )


class Shipment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"

    order = models.ForeignKey("orders.Order", related_name="shipments", on_delete=models.CASCADE)
    method = models.ForeignKey(
        ShippingMethod,
        null=True,
        blank=True,
        related_name="shipments",
        on_delete=models.SET_NULL,
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    tracking_number = models.CharField(max_length=120, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Shipment for {self.order_id}"
