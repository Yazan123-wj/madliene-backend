from django.conf import settings


def gateway_is_configured() -> bool:
    return bool(settings.PAYMENT_GATEWAY_PUBLIC_KEY and settings.PAYMENT_GATEWAY_SECRET_KEY)


def public_payment_config():
    """Public gateway status. Secret credentials are never returned."""
    return {
        "provider": settings.PAYMENT_GATEWAY_PROVIDER,
        "configured": gateway_is_configured(),
        "currency": settings.DEFAULT_CURRENCY,
    }
