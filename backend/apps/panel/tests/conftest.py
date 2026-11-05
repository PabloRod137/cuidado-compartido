"""Fixtures de pytest compartidas para los tests de apps.panel.

Es un espejo de apps/pacientes/tests/conftest.py y
apps/seguimiento/tests/conftest.py -- las fixtures no se ven entre los
directorios de tests de apps hermanas, así que cada tests/ de cada app
necesita su propia copia.
"""
import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """Un APIClient de DRF para ejercitar las vistas reales de la API,
    pasando por el enrutado de URLs."""
    return APIClient()
