"""URL routes for the seguimiento app's API (Medicacion/Horario parts),
included under `/api/` by `config.urls`."""
from django.urls import path

from apps.seguimiento import views_api

urlpatterns = [
    path(
        "pacientes/<int:pk>/medicacion/",
        views_api.MedicacionListCreateView.as_view(),
        name="medicacion-list-create",
    ),
    path(
        "medicacion/<int:pk>/",
        views_api.MedicacionDetailView.as_view(),
        name="medicacion-detail",
    ),
    path(
        "horarios/<int:pk>/registrar/",
        views_api.RegistrarTomaView.as_view(),
        name="horario-registrar-toma",
    ),
    path(
        "pacientes/<int:pk>/notas/",
        views_api.NotaListCreateView.as_view(),
        name="nota-list-create",
    ),
    path(
        "notas/<int:pk>/eliminar/",
        views_api.NotaEliminarView.as_view(),
        name="nota-eliminar",
    ),
    path(
        "pacientes/<int:pk>/citas/",
        views_api.CitaListCreateView.as_view(),
        name="cita-list-create",
    ),
    path(
        "citas/<int:pk>/",
        views_api.CitaDetailView.as_view(),
        name="cita-detail",
    ),
]
