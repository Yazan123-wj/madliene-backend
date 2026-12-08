from apps.shipping.models import ShippingMethod


def active_shipping_methods():
    return ShippingMethod.objects.filter(is_active=True)
