"""Rutas de las plantillas (server-rendered) de la app pacientes.

Se incluyen directamente desde `config.urls` (montadas en `/pacientes/`)
-- un include SEPARADO del de `urls_api.py`, que va bajo `/api/`. No hay
que mezclar los dos.
"""
from django.urls import path

from apps.pacientes import views

app_name = "pacientes"

urlpatterns = [
    path("", views.MisPacientesView.as_view(), name="mis-pacientes"),
    path("nuevo/", views.PacienteCreateView.as_view(), name="paciente-create"),
    path(
        "<int:pk>/cuidadores/nuevo/",
        views.CuidadorInviteView.as_view(),
        name="cuidador-create",
    ),
    path("<int:pk>/autonomia/", views.AutonomiaUpdateView.as_view(), name="autonomia"),
    path("<int:pk>/auditoria/", views.AuditoriaListView.as_view(), name="auditoria"),
    path("<int:pk>/cuidadores/", views.CuidadoresListView.as_view(), name="cuidadores"),
    path(
        "relaciones/<int:pk>/revocar/",
        views.CuidadorRevocarView.as_view(),
        name="relacion-revocar",
    ),
    path(
        "<int:pk>/archivar/",
        views.PacienteArchivarToggleView.as_view(),
        name="paciente-archivar",
    ),
    path(
        "relaciones/<int:pk>/ascender/",
        views.CuidadorAscenderView.as_view(),
        name="relacion-ascender",
    ),
]
