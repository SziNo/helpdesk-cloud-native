"""URL routes.

Every API route ends in "/?$": /api/tickets and /api/tickets/ both work, and
no redirect is ever sent (APPEND_SLASH = False). /healthz and /readyz are
answered by core.middleware.HealthCheckMiddleware before routing.
"""

from django.contrib import admin
from django.urls import path, re_path

from accounts.views import LoginView, MeView, RegisterView
from core.views import not_found
from tickets.views import NoteListView, TicketDetailView, TicketListView

ID = r"(?P<ticket_id>[^/]+)"

admin.site.site_header = "Support Desk admin"
admin.site.site_title = "Support Desk admin"

urlpatterns = [
    path("api/admin/", admin.site.urls),
    re_path(r"^api/users/?$", RegisterView.as_view(), name="register"),
    re_path(r"^api/users/login/?$", LoginView.as_view(), name="login"),
    re_path(r"^api/users/me/?$", MeView.as_view(), name="me"),
    re_path(r"^api/tickets/?$", TicketListView.as_view(), name="tickets"),
    re_path(rf"^api/tickets/{ID}/notes/?$", NoteListView.as_view(), name="notes"),
    re_path(rf"^api/tickets/{ID}/?$", TicketDetailView.as_view(), name="ticket"),
    # Any other /api path: JSON 404, also when DEBUG is on (Django's debug 404 page is HTML)
    re_path(r"^api(/.*)?$", not_found),
]

handler400 = "core.views.bad_request"
handler404 = "core.views.not_found"
handler500 = "core.views.server_error"
