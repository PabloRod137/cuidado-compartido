"""Rutas de URL para la API de la app panel, incluidas bajo `/api/`
desde `config.urls`."""
from django.urls import path

from apps.panel import views_api

urlpatterns = [
    path(
        "pacientes/<int:pk>/panel/",
        views_api.PanelDiaView.as_view(),
        name="panel-dia",
    ),
]
