"""URL routes for the seguimiento app's server-rendered templates.

Included directly by `config.urls` -- a SEPARATE include from
`urls_api.py`, which is mounted under `/api/`. Do not merge the two.
Route shapes mirror `apps.pacientes.urls`'s conventions: nested under
`/pacientes/<id>/...` for actions keyed by patient, and a flat
`/<recurso>/<id>/...` for actions keyed by the sub-object itself
(mirroring `urls_api.py`'s own split between
`/pacientes/<id>/medicacion/` and `/medicacion/<id>/`).
"""
from django.urls import path

from apps.seguimiento import views

app_name = "seguimiento"

urlpatterns = [
    path(
        "pacientes/<int:pk>/medicacion/nueva/",
        views.MedicacionCreateView.as_view(),
        name="medicacion_crear",
    ),
    path(
        "medicacion/<int:pk>/editar/",
        views.MedicacionUpdateView.as_view(),
        name="medicacion_editar",
    ),
    path(
        "medicacion/<int:pk>/eliminar/",
        views.MedicacionDeleteView.as_view(),
        name="medicacion_eliminar",
    ),
    path(
        "pacientes/<int:pk>/notas/nueva/",
        views.NotaCreateView.as_view(),
        name="nota_crear",
    ),
    path(
        "pacientes/<int:pk>/citas/nueva/",
        views.CitaCreateView.as_view(),
        name="cita_crear",
    ),
    path(
        "citas/<int:pk>/editar/",
        views.CitaUpdateView.as_view(),
        name="cita_editar",
    ),
    path(
        "citas/<int:pk>/eliminar/",
        views.CitaDeleteView.as_view(),
        name="cita_eliminar",
    ),
    path(
        "pacientes/<int:pk>/listas/",
        views.SeguimientoListasView.as_view(),
        name="listas",
    ),
]
