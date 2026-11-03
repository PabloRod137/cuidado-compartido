"""URL routes for the panel app's API, included under `/api/` by
`config.urls`."""
from django.urls import path

from apps.panel import views_api

urlpatterns = [
    path(
        "pacientes/<int:pk>/panel/",
        views_api.PanelDiaView.as_view(),
        name="panel-dia",
    ),
]
