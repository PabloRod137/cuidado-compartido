"""URL routes for the pacientes app's API, included under `/api/` by
`config.urls`."""
from django.urls import path

from apps.pacientes import views_api

urlpatterns = [
    path("pacientes/", views_api.PacienteCreateView.as_view(), name="paciente-create"),
    path(
        "pacientes/<int:pk>/", views_api.PacienteDetailView.as_view(), name="paciente-detail"
    ),
    path(
        "pacientes/<int:pk>/cuidadores/",
        views_api.PacienteCuidadoresView.as_view(),
        name="paciente-cuidadores",
    ),
    path(
        "pacientes/<int:pk>/autonomia/",
        views_api.PacienteAutonomiaView.as_view(),
        name="paciente-autonomia",
    ),
    path(
        "pacientes/<int:pk>/archivar/",
        views_api.PacienteArchivarView.as_view(),
        name="paciente-archivar",
    ),
    path(
        "relaciones/<int:pk>/revocar/",
        views_api.RelacionRevocarView.as_view(),
        name="relacion-revocar",
    ),
    path(
        "pacientes/<int:pk>/auditoria/",
        views_api.PacienteAuditoriaView.as_view(),
        name="paciente-auditoria",
    ),
]
