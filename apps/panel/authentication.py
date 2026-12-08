from django.core import signing
from rest_framework import authentication, exceptions
from rest_framework.permissions import BasePermission

from apps.panel.sessions import COOKIE_NAME, resolve_session
from apps.users.models import User

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Scripts on another site cannot add this header, so a request that changes
# data and carries it was made by the panel itself.
PANEL_HEADER = "X-Panel-Request"

UPLOAD_SALT = "panel.upload-ticket"
UPLOAD_TICKET_LIFETIME = 300


class PanelSessionAuthentication(authentication.BaseAuthentication):
    """Signs a staff member in from the panel's HttpOnly session cookie."""

    def authenticate(self, request):
        session = resolve_session(request.COOKIES.get(COOKIE_NAME))
        if session is None:
            return None
        if request.method not in SAFE_METHODS and request.headers.get(PANEL_HEADER) != "1":
            raise exceptions.PermissionDenied("This request did not come from the admin panel.")
        return (session.user, session)

    def authenticate_header(self, request):
        return "Session"


def issue_upload_ticket(user):
    return signing.TimestampSigner(salt=UPLOAD_SALT).sign(str(user.pk))


class UploadTicketAuthentication(authentication.BaseAuthentication):
    """Lets the browser send a file straight to the API with a short-lived pass."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("latin-1")
        scheme, _, ticket = header.partition(" ")
        if scheme != self.keyword or not ticket:
            return None
        try:
            user_id = signing.TimestampSigner(salt=UPLOAD_SALT).unsign(
                ticket.strip(), max_age=UPLOAD_TICKET_LIFETIME
            )
        except signing.BadSignature as exc:
            raise exceptions.AuthenticationFailed("This upload pass has expired.") from exc
        user = User.objects.filter(pk=user_id, is_active=True, is_staff=True).first()
        if user is None:
            raise exceptions.AuthenticationFailed("This upload pass is not valid.")
        return (user, None)

    def authenticate_header(self, request):
        return self.keyword


class IsPanelStaff(BasePermission):
    message = "The admin panel is for staff only."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.is_staff)
