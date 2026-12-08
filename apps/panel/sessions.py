import hashlib
import hmac
import ipaddress
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.panel.models import PanelSession

COOKIE_NAME = "madeliene_panel_session"
# A session ends after this long without the panel being open...
IDLE_LIFETIME = timedelta(hours=12)
# ...and never lasts longer than this, however active it is.
ABSOLUTE_LIFETIME = timedelta(days=7)


def _hash(raw_key):
    return hashlib.sha256(raw_key.encode()).hexdigest()


def client_ip(request):
    """The visitor's address. The panel's own server vouches for it with a shared key."""
    secret = settings.PROXY_SHARED_SECRET
    offered = request.headers.get("X-Panel-Proxy-Key", "")
    candidate = request.headers.get("X-Panel-Client-Ip", "").strip()
    if not (secret and offered and hmac.compare_digest(offered, secret) and candidate):
        candidate = request.META.get("REMOTE_ADDR", "")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def create_session(user, request):
    now = timezone.now()
    PanelSession.objects.filter(expires_at__lt=now).delete()
    raw_key = secrets.token_urlsafe(32)
    session = PanelSession.objects.create(
        user=user,
        key_hash=_hash(raw_key),
        expires_at=now + IDLE_LIFETIME,
        ip_address=client_ip(request),
        user_agent=request.headers.get("User-Agent", "")[:255],
    )
    return session, raw_key


def resolve_session(raw_key):
    if not raw_key:
        return None
    session = (
        PanelSession.objects.select_related("user")
        .filter(key_hash=_hash(raw_key), expires_at__gt=timezone.now())
        .first()
    )
    if session is None:
        return None
    user = session.user
    if not (user.is_active and user.is_staff):
        session.delete()
        return None
    return session


def extend_session(session):
    now = timezone.now()
    session.expires_at = min(now + IDLE_LIFETIME, session.created_at + ABSOLUTE_LIFETIME)
    session.save(update_fields=["expires_at"])
    return session


def end_session(session):
    session.delete()


def set_session_cookie(response, raw_key):
    response.set_cookie(
        COOKIE_NAME,
        raw_key,
        max_age=int(ABSOLUTE_LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.PANEL_COOKIE_SECURE,
        samesite="Lax",
        path="/",
    )


def clear_session_cookie(response):
    response.delete_cookie(COOKIE_NAME, path="/", samesite="Lax")
