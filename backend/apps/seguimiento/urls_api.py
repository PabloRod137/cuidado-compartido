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
]
