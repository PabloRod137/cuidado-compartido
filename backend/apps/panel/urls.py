"""URL routes for the panel app's server-rendered templates.

Included directly by `config.urls` -- a SEPARATE include from
`urls_api.py`, which is mounted under `/api/` (same split
`apps.seguimiento` already uses between `urls.py` and `urls_api.py`).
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
