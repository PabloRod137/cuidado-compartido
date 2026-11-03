"""URL configuration for the Cuidado Compartido project."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # Each app adds its own include line here under /api/ as its own
    # task wires it in -- do not collapse these into one include.
    path("api/", include("apps.pacientes.urls_api")),
    path("api/", include("apps.seguimiento.urls_api")),
    path("api/", include("apps.panel.urls_api")),
]
