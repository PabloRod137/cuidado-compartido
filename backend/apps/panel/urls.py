"""Rutas de URL para los templates renderizados en el servidor de la
app panel.

Se incluye directamente desde `config.urls` -- un include SEPARADO del
de `urls_api.py`, que se monta bajo `/api/` (el mismo reparto que ya
usa `apps.seguimiento` entre su `urls.py` y su `urls_api.py`).
"""
from django.urls import path

from apps.panel import views

app_name = "panel"

urlpatterns = [
    path(
        "pacientes/<int:pk>/informe/",
        views.InformeView.as_view(),
        name="informe",
    ),
    path(
        "pacientes/<int:pk>/panel/",
        views.PanelAppView.as_view(),
        name="panel-app",
    ),
]
