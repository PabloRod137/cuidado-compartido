"""URL routes for the pacientes app's server-rendered templates.

Included directly by `config.urls` (mounted at `/pacientes/`) -- a
SEPARATE include from `urls_api.py`, which is mounted under `/api/`.
Do not merge the two.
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
]
