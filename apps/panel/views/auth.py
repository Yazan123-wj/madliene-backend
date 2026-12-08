from django.conf import settings
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, Throttled
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.panel.authentication import PANEL_HEADER
from apps.panel.serializers import user_payload
from apps.panel.sessions import (
    COOKIE_NAME,
    clear_session_cookie,
    create_session,
    end_session,
    extend_session,
    resolve_session,
    set_session_cookie,
)
from apps.panel.throttles import (
    LoginRateThrottle,
    clear_failed_logins,
    is_locked_out,
    record_failed_login,
)
from apps.panel.views.base import PanelView
from config.exceptions import DomainError


def _signed_in(user):
    """What the panel needs to know once someone is signed in."""
    return {"user": user_payload(user), "store": {"currency": settings.DEFAULT_CURRENCY}}


def _refused(detail):
    return DomainError(detail, code="invalid_credentials", status=status.HTTP_401_UNAUTHORIZED)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        if request.headers.get(PANEL_HEADER) != "1":
            raise PermissionDenied("This request did not come from the admin panel.")
        email = str(request.data.get("email", "")).strip().lower()
        password = str(request.data.get("password", ""))
        if not email or not password:
            raise _refused("Enter your email and password.")
        if is_locked_out(email):
            raise Throttled(detail="Too many attempts. Wait a few minutes and try again.")

        user = authenticate(request, username=email, password=password)
        # Customers and staff get the same answer, so the form does not reveal
        # which emails belong to the team.
        if user is None or not user.is_active or not user.is_staff:
            record_failed_login(email)
            raise _refused("That email and password do not match a staff account.")

        clear_failed_logins(email)
        _session, raw_key = create_session(user, request)
        response = Response(_signed_in(user))
        set_session_cookie(response, raw_key)
        return response


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        session = resolve_session(request.COOKIES.get(COOKIE_NAME))
        if session is not None:
            end_session(session)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_session_cookie(response)
        return response


class RefreshView(PanelView):
    def post(self, request):
        extend_session(request.auth)
        return Response(_signed_in(request.user))


class MeView(PanelView):
    def get(self, request):
        return Response(_signed_in(request.user))
