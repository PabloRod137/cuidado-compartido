"""Rutas de las plantillas de Django de la app seguimiento.

Se incluyen directamente desde `config.urls` -- un include SEPARADO del
de `urls_api.py`, que se monta bajo `/api/`. No mezclar los dos. La
forma de las rutas sigue el mismo criterio que `apps.pacientes.urls`:
anidadas bajo `/pacientes/<id>/...` para acciones que dependen del
paciente, y planas `/<recurso>/<id>/...` para acciones sobre el propio
sub-objeto (el mismo reparto que ya usa `urls_api.py` entre
`/pacientes/<id>/medicacion/` y `/medicacion/<id>/`).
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
