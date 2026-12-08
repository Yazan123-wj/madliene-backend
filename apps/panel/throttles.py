from django.core.cache import cache
from rest_framework.throttling import SimpleRateThrottle

from apps.panel.sessions import client_ip

FAILED_LOGIN_LIMIT = 5
FAILED_LOGIN_WINDOW = 15 * 60


class LoginRateThrottle(SimpleRateThrottle):
    """Caps sign-in attempts from one address."""

    scope = "panel_login"

    def get_cache_key(self, request, view):
        ident = client_ip(request) or self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


def _failure_key(email):
    return f"panel:login-failures:{email}"


def is_locked_out(email):
    return cache.get(_failure_key(email), 0) >= FAILED_LOGIN_LIMIT


def record_failed_login(email):
    key = _failure_key(email)
    if cache.add(key, 1, FAILED_LOGIN_WINDOW):
        return
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, FAILED_LOGIN_WINDOW)


def clear_failed_logins(email):
    cache.delete(_failure_key(email))
