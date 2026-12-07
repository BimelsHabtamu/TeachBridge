import json
import logging

from django.contrib import admin
from django.http import HttpResponse
from django.urls import path, include
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Django-level 500 handler (outside DRF scope — e.g. middleware failures).
# DRF's EXCEPTION_HANDLER covers all DRF views; this covers everything else.
# ---------------------------------------------------------------------------

def handler500(request, *args, **kwargs):
    """
    Return a JSON 500 response instead of Django's HTML error page.
    Safe for both API and non-API requests.
    """
    logger.error("Unhandled server error for request: %s %s", request.method, request.path)
    body = json.dumps({"error": "An unexpected error occurred. Please try again later."})
    return HttpResponse(body, status=500, content_type="application/json")


urlpatterns = [
    path('admin/', admin.site.urls),

    # JWT auth — inspectors obtain and refresh tokens here
    path('api/auth/token/', TokenObtainPairView.as_view(), name='token-obtain'),
    path('api/auth/token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),

    # API endpoints
    path('api/', include('api.urls')),
]
