"""Root URL routing for TechZone backend."""

from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest, HttpResponseRedirect
from django.urls import include, path
from django.views.decorators.http import require_safe
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response


@require_safe
def frontend_redirect(request: HttpRequest) -> HttpResponseRedirect:
    """Send visitors at the backend root to the TechZone interface."""
    return HttpResponseRedirect(settings.FRONTEND_URL)


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request: Request) -> Response:
    """Return service health status for readiness checks."""
    return Response({"status": "ok", "service": "techzone-backend"})


urlpatterns = [
    path("", frontend_redirect, name="frontend-redirect"),
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/products/", include("apps.products.urls")),
    path("api/orders/", include("apps.orders.urls")),
    path("api/tickets/", include("apps.tickets.urls")),
    path("api/documents/", include("apps.knowledge.urls")),
    path("api/chat/", include("apps.chat.urls")),
    path("api/analytics/", include("apps.analytics.urls")),
]
