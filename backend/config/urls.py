"""Configuración de URLs del proyecto Cuidado Compartido."""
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
    # Cada app añade aquí su propia línea de include bajo /api/ a medida
    # que se va integrando -- no conviene juntarlas en un solo include.
    path("api/", include("apps.pacientes.urls_api")),
    path("api/", include("apps.seguimiento.urls_api")),
    path("api/", include("apps.panel.urls_api")),
    # Plantillas renderizadas por el servidor ("formularios validados")
    # -- una superficie SEPARADA de los endpoints DRF de /api/ de arriba
    # y del panel de React. El LoginView/LogoutView propios de Django
    # usan nuestro pacientes/login.html en vez de las plantillas por
    # defecto de registration/.
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="pacientes/login.html"),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(next_page="login"), name="logout"),
    path("pacientes/", include("apps.pacientes.urls")),
    # apps.seguimiento.urls y apps.panel.urls ya definen su propia forma
    # completa de ruta (incluido el segmento "pacientes/<id>/..." donde
    # corresponde), así que ambas se incluyen en la raíz en vez de
    # anidarlas bajo otro prefijo.
    path("", include("apps.seguimiento.urls")),
    path("", include("apps.panel.urls")),
]
