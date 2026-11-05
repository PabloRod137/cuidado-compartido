"""URL configuration for the Cuidado Compartido project."""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, reverse_lazy
from django.views.generic.base import RedirectView

urlpatterns = [
    # La raiz no tiene pagina propia, solo redirige a "Mis pacientes":
    # si no has iniciado sesion, esa vista ya te manda a login por su
    # cuenta (LoginRequiredMixin), asi que no hace falta duplicar esa
    # logica aqui.
    path(
        "",
        RedirectView.as_view(url=reverse_lazy("pacientes:mis-pacientes")),
        name="home",
    ),
    path("admin/", admin.site.urls),
    # Each app adds its own include line here under /api/ as its own
    # task wires it in -- do not collapse these into one include.
    path("api/", include("apps.pacientes.urls_api")),
    path("api/", include("apps.seguimiento.urls_api")),
    path("api/", include("apps.panel.urls_api")),
    # Server-rendered templates ("formularios validados") -- a SEPARATE
    # surface from the /api/ DRF endpoints above and from the React
    # panel. Django's built-in LoginView/LogoutView use our own
    # pacientes/login.html rather than the registration/ defaults.
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="pacientes/login.html"),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(next_page="login"), name="logout"),
    path("pacientes/", include("apps.pacientes.urls")),
    # apps.seguimiento.urls and apps.panel.urls define their own full
    # path shapes (including the "pacientes/<id>/..." segment where
    # relevant), so both are included at the root rather than nested
    # under another prefix.
    path("", include("apps.seguimiento.urls")),
    path("", include("apps.panel.urls")),
]
